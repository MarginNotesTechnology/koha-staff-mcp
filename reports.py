"""Local allowlist for private Koha saved report service (26.11 baseline).

Never accepts SQL, arbitrary paths, cookies or arbitrary result fields from tools.
Only explicitly approved, aggregate reports are supported. The administrator must
review report SQL before approval and keep it unchanged.
"""
import json
import logging
from pathlib import Path
from datetime import timedelta
import re
from urllib.parse import urlsplit

import httpx

from report_builder import BuilderError, build_report, date_bounds, recipe_key

log = logging.getLogger("httpx")
log.disabled = True
logging.getLogger("httpcore").disabled = True

PATH = "/cgi-bin/koha/svc/report"
MAX_ROWS = 20
MAX_BYTES = 128 * 1024
NUMERIC_FIELDS = frozenset({"count", "checkout_count", "overdue_count", "hold_count",
                            "item_count", "patron_count", "renewal_count", "total_count"})
SAFE_FIELDS = NUMERIC_FIELDS | {"branch", "month", "title", "item_type"}
CODE = re.compile(r"[A-Za-z0-9_-]{1,32}\Z")
SESSION = re.compile(r"[A-Za-z0-9._~-]{1,256}\Z")
LABEL = re.compile(r"[A-Za-z0-9 _-]{1,40}\|branches\Z")


class ReportError(Exception):
    """An intentionally sanitized, user-facing saved-report error."""


def validated_origin(value):
    try:
        if not isinstance(value, str) or any(c.isspace() or ord(c) < 32 for c in value):
            raise ValueError
        parts = urlsplit(value)
        port = parts.port
        if (parts.scheme != "https" or not parts.hostname or parts.username is not None
                or parts.password is not None or parts.path not in ("", "/")
                or parts.query or parts.fragment or any(c in value for c in ("\\", "?", "#"))
                or port == 0):
            raise ValueError
        return value.rstrip("/")
    except (ValueError, TypeError):
        raise ReportError("Saved reports require the approved HTTPS staff-interface origin.") from None


def load_config(path):
    if not path:
        return {}
    try:
        with Path(path).open("rb") as file:
            payload = file.read(MAX_BYTES + 1)
        if len(payload) > MAX_BYTES:
            raise ValueError
        document = json.loads(payload)
        if not isinstance(document, dict) or set(document) != {"reports"}:
            raise ValueError
        approved = document["reports"]
        if not isinstance(approved, dict) or len(approved) > 100:
            raise ValueError
        result = {}
        for key, definition in approved.items():
            if not re.fullmatch(r"[1-9][0-9]{0,8}", key) or not isinstance(definition, dict):
                raise ValueError
            if not {"columns", "parameters"} <= set(definition) or set(definition) - {"columns", "parameters", "recipe", "catalog_titles", "item_types"}:
                raise ValueError
            columns = definition["columns"]
            if (not isinstance(columns, list) or not columns or len(columns) > len(SAFE_FIELDS)
                    or not all(isinstance(c, str) and c in SAFE_FIELDS for c in columns)
                    or len(set(columns)) != len(columns) or not set(columns) & NUMERIC_FIELDS):
                raise ValueError
            params = definition["parameters"]
            if not isinstance(params, dict) or set(params) - {"branch", "start", "end"}:
                raise ValueError
            if "branch" in params:
                branch_param = params["branch"]
                if (not isinstance(branch_param, dict) or set(branch_param) != {"name", "allowed"}
                        or not isinstance(branch_param["name"], str)
                        or not LABEL.fullmatch(branch_param["name"])):
                    raise ValueError
                allowed = branch_param["allowed"]
                if (not isinstance(allowed, list) or not allowed or len(allowed) > 100
                        or not all(isinstance(v, str) and CODE.fullmatch(v) for v in allowed)
                        or len(set(allowed)) != len(allowed)):
                    raise ValueError
            if bool("start" in params) != bool("end" in params):
                raise ValueError
            for param, label in (("start", "Start date|date"), ("end", "End date|date")):
                if param in params and params[param] != {"name": label}:
                    raise ValueError
            if "month" in columns and "start" not in params:
                raise ValueError
            if "title" in columns and (definition.get("catalog_titles") is not True or "recipe" not in definition):
                raise ValueError
            item_types = definition.get("item_types", {})
            if "item_type" in columns:
                if not isinstance(item_types, dict) or not item_types or len(item_types) > 100:
                    raise ValueError
                if not all(isinstance(code, str) and CODE.fullmatch(code)
                           and isinstance(label, str) and 1 <= len(label) <= 80
                           and all(ord(c) >= 32 for c in label) for code, label in item_types.items()):
                    raise ValueError
            elif item_types:
                raise ValueError
            recipe = definition.get("recipe")
            if recipe is not None:
                if not isinstance(recipe, str):
                    raise ValueError
                parts = recipe.split(":")
                if len(parts) not in (2, 3):
                    raise ValueError
                metric, grouping = parts[:2]
                top = int(parts[2]) if len(parts) == 3 else 10
                draft = build_report(metric, grouping, "2027-01-01", "2027-02-01", "A", top)
                if draft["recipe"] != recipe or list(columns) != draft["columns"] or set(params) != {"branch", "start", "end"}:
                    raise ValueError
                if any(previous.get("recipe") == recipe for previous in result.values()):
                    raise ValueError
            result[int(key)] = {"columns": tuple(columns), "parameters": params,
                                "recipe": recipe, "item_types": item_types}
        return result
    except (OSError, ValueError, TypeError, KeyError, AttributeError, RecursionError, BuilderError):
        raise ReportError("Report configuration is invalid; review approved aggregate report IDs, columns and parameters.") from None


class Reports:
    def __init__(self, origin, session, config_path, transport=None):
        self.origin = validated_origin(origin)
        self.session = session
        self.config = load_config(config_path)
        if session and (not isinstance(session, str) or not SESSION.fullmatch(session)):
            raise ReportError("The staff report session is invalid.")
        self.client = httpx.AsyncClient(transport=transport, timeout=20, follow_redirects=False,
                                       trust_env=False)

    def find_recipe(self, metric, grouping, top=10):
        try:
            key = recipe_key(metric, grouping, top)
        except BuilderError as error:
            raise ReportError(str(error)) from None
        return next((rid for rid, d in self.config.items() if d.get("recipe") == key), None)

    async def close(self):
        await self.client.aclose()

    async def run(self, report_id: int, parameters: dict, branches: dict):
        if type(report_id) is not int or report_id not in self.config:
            raise ReportError("That saved report is not approved.")
        if not self.session:
            raise ReportError("A valid staff report session is required; ask your administrator.")
        definition = self.config[report_id]
        configured = definition["parameters"]
        if not isinstance(parameters, dict) or set(parameters) != set(configured):
            raise ReportError("Provide exactly the approved report parameters.")
        if not isinstance(branches, dict):
            raise ReportError("Library names could not be verified.")
        params = [("id", str(report_id)), ("annotated", "1")]
        if "branch" in configured:
            value = parameters["branch"]
            if (not isinstance(value, str) or value not in configured["branch"]["allowed"]
                    or value not in branches):
                raise ReportError("Choose an approved library branch.")
            params.extend([("param_names", configured["branch"]["name"]), ("sql_params", value)])
        if "start" in configured:
            try:
                first, last = date_bounds(parameters["start"], parameters["end"])
            except BuilderError as error:
                raise ReportError(str(error)) from None
            for param in ("start", "end"):
                params.extend([("param_names", configured[param]["name"]),
                               ("sql_params", parameters[param])])
        try:
            async with self.client.stream("GET", self.origin + PATH, params=params,
                        headers={"Cookie": "CGISESSID=" + self.session,
                                 "Accept": "application/json"}) as response:
                self.client.cookies.clear()
                if response.status_code == 401:
                    raise ReportError("The report session expired or is not authorized. Ask your administrator to renew it.")
                if response.status_code == 403:
                    raise ReportError("The report is restricted or cannot run in the foreground.")
                if response.status_code == 429:
                    raise ReportError("Koha is limiting report runs. Try again later.")
                if response.status_code != 200:
                    raise ReportError("Koha could not run the approved report.")
                body = bytearray()
                async for chunk in response.aiter_bytes():
                    body.extend(chunk)
                    if len(body) > MAX_BYTES:
                        raise ReportError("The report response was too large.")
                rows = json.loads(body)
        except (httpx.HTTPError, ValueError, TypeError, RecursionError):
            raise ReportError("The approved report could not be read.") from None
        columns = definition["columns"]
        row_cap = MAX_ROWS
        if definition.get("recipe", "") and definition["recipe"].startswith("checkouts:title:"):
            row_cap = min(row_cap, int(definition["recipe"].split(":")[-1]))
        if not isinstance(rows, list) or len(rows) > row_cap:
            raise ReportError("The report response was invalid or exceeded the row limit.")
        output = []
        for row in rows:
            if not isinstance(row, dict) or set(row) != set(columns):
                raise ReportError("Report output did not match the approved aggregate columns.")
            clean = {}
            for col in columns:
                value = row[col]
                if col == "branch":
                    if (not isinstance(value, str) or value not in branches
                            or not isinstance(branches[value], str)
                            or not 1 <= len(branches[value]) <= 120):
                        raise ReportError("The report contains an unverified library branch.")
                    if "branch" in configured and value != parameters["branch"]:
                        raise ReportError("The report unexpectedly included another library branch.")
                    clean["branch"] = branches[value]
                elif col == "month":
                    if (not isinstance(value, str) or not re.fullmatch(r"[0-9]{4}-(0[1-9]|1[0-2])", value)
                            or not first.strftime("%Y-%m") <= value <= (last - timedelta(days=1)).strftime("%Y-%m")):
                        raise ReportError("The report contains an invalid or out-of-range month.")
                    clean[col] = value
                elif col == "item_type":
                    if not isinstance(value, str) or value not in definition["item_types"]:
                        raise ReportError("The report contains an unapproved item type.")
                    clean[col] = definition["item_types"][value]
                elif col == "title":
                    # Approved catalogue-title recipes only; never a raw free-text report.
                    if (not isinstance(value, str) or not 1 <= len(value) <= 200
                            or any(ord(c) < 32 or ord(c) == 127 for c in value)
                            or "@" in value or re.search(r"\b[0-9]{3}[- .][0-9]{3}[- .][0-9]{4}\b", value)):
                        raise ReportError("The report contains an invalid catalogue title.")
                    clean[col] = value
                else:
                    # SQL drivers may return counts as decimal strings. Do not
                    # accept arbitrary text, signs, floats, booleans, or nested data.
                    if isinstance(value, str) and re.fullmatch(r"0|[1-9][0-9]{0,7}", value):
                        value = int(value)
                    if type(value) is not int or not 0 <= value < 100_000_000:
                        raise ReportError("The report must return only approved numeric aggregates.")
                    clean[col] = value
            if {"checkout_count", "renewal_count", "total_count"} <= clean.keys():
                if clean["checkout_count"] + clean["renewal_count"] != clean["total_count"]:
                    raise ReportError("The circulation total does not equal checkouts plus renewals.")
            output.append(clean)
        return output

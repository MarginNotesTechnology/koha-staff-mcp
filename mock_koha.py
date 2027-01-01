"""Entirely synthetic, local HTTP fixture. No request can reach the network."""
from __future__ import annotations

import json
import re
from copy import deepcopy
from urllib.parse import parse_qs

import httpx

ORIGIN = "https://koha.example.invalid"
CLIENT_ID = "fixture-id"
CLIENT_SECRET = "fixture-secret"
TOKEN = "fixture-token"
SESSION = "fixture-session"

LIBRARIES = [
    {"library_id": "A", "name": "Willow Creek Library"},
    {"library_id": "B", "name": "Pine Hollow Library"},
]
BIBLIOS = [
    {"biblio_id": 1, "title": "The Library Lantern", "subtitle": "A woodland mystery",
     "author": "Alex Example", "isbn": "9780000000002", "publisher": "Demo Press",
     "uniform_title": "The Library Lantern", "series_title": "Woodland Tales", "collection_title": "Woodland Tales", "collection_volume": "Book 1",
     "abstract": "A fictional mystery about a forgotten lantern."},
    {"biblio_id": 2, "title": "Beneath the Pine Trees", "subtitle": "A nature guide",
     "author": "Robin Sample", "isbn": "9780000000003", "publisher": "Demo Press",
     "uniform_title": "Beneath the Pine Trees", "series_title": "Woodland Tales", "collection_title": "Woodland Tales", "collection_volume": "Volume 2",
     "abstract": "A fictional guide to pine forests."},
    {"biblio_id": 3, "title": "The Owl at Dawn", "author": "Alex Example",
     "series_title": "Woodland Tales", "collection_title": "Different Collection", "collection_volume": "3",
     "isbn":"9780000000004", "publisher":"Demo Press"},
    {"biblio_id": 4, "title": "Lantern Adventures", "author": "Alex Example",
     "series_title": "Woodland Tales Junior", "collection_title":"Woodland Tales Junior", "collection_volume":"1"},
    {"biblio_id":5,"title":"The Clocktower Secret","author":"Avery Reed"},
    {"biblio_id":6,"title":"Fog over Lantern Bay","author":"Reed, Avery"},
]
PATRONS = [
    {"patron_id": 1, "cardnumber": "10001", "firstname": "Casey", "surname": "Fictional",
     "library_id": "A", "date_of_birth": "PRIVATE-BIRTH-SENTINEL", "address": "PRIVATE-ADDRESS-SENTINEL",
     "email": "private-sentinel@example.invalid", "phone": "PRIVATE-PHONE-SENTINEL",
     "notes": "PRIVATE-NOTE-SENTINEL", "password": "PRIVATE-PASSWORD-SENTINEL"},
]
ITEM_BASE = {
    "not_for_loan_status": 0, "effective_not_for_loan_status": 0,
    "lost_status": 0, "damaged_status": 0, "withdrawn": 0, "restricted_status": 0,
    "transfer": None, "recall": None, "in_bundle": False, "effective_bookable": False,
    "bookable": False, "internal_notes": "PRIVATE-NOTE-SENTINEL",
}
ITEMS = [
    dict(ITEM_BASE, item_id=1, biblio_id=1, external_id="DEMO-001", callnumber="FIC EXA",
         home_library_id="A", holding_library_id="A", checked_out_date="2020-01-01"),
    dict(ITEM_BASE, item_id=2, biblio_id=1, external_id="DEMO-002", callnumber="FIC EXA",
         home_library_id="B", holding_library_id="B", checked_out_date=None),
    dict(ITEM_BASE, item_id=3, biblio_id=2, external_id="DEMO-003", callnumber="500 SAM",
         home_library_id="A", holding_library_id="A", checked_out_date="2026-01-01"),
    dict(ITEM_BASE, item_id=4, biblio_id=3, external_id="DEMO-004", callnumber="FIC EXA",
         home_library_id="B", holding_library_id="B", checked_out_date=None),
    dict(ITEM_BASE, item_id=5, biblio_id=5, external_id="DEMO-005",home_library_id="A",holding_library_id="A",checked_out_date=None),
    dict(ITEM_BASE, item_id=6, biblio_id=6, external_id="DEMO-006",home_library_id="B",holding_library_id="B",checked_out_date=None),
]
CHECKOUTS = [
    {"checkout_id": 10, "patron_id": 1, "item_id": 1, "library_id": "A",
     "due_date": "2020-01-10T12:00:00Z", "checkin_date": None,
     "checkout_date": "2020-01-01T12:00:00Z", "renewals_count": 2,
     "note": "PRIVATE-CHECKOUT-NOTE-SENTINEL"},
    {"checkout_id": 11, "patron_id": 1, "item_id": 3, "library_id": "A",
     "due_date": "2099-12-31T12:00:00Z", "checkin_date": None,
     "checkout_date": "2026-01-01T12:00:00Z", "renewals_count": 0,
     "note": "PRIVATE-CHECKOUT-NOTE-SENTINEL"},
]
HOLDS = [
    {"hold_id": 20, "patron_id": 1, "biblio_id": 1, "item_id": 1,
     "pickup_library_id": "B", "status": "W", "priority": 0, "waiting_date": "2026-01-01",
     "expiration_date": "2099-12-31", "suspended": False, "hold_date": "2026-01-01",
     "notes": "PRIVATE-HOLD-NOTE-SENTINEL"},
]


def find(rows, key, value):
    return next((deepcopy(row) for row in rows if str(row.get(key)) == str(value)), None)


def item_expanded(row):
    if row is None:
        return None
    row = deepcopy(row)
    row["checkout"] = find(CHECKOUTS, "item_id", row["item_id"])
    row["first_hold"] = find(HOLDS, "item_id", row["item_id"])
    row["home_library"] = find(LIBRARIES, "library_id", row["home_library_id"])
    row["holding_library"] = find(LIBRARIES, "library_id", row["holding_library_id"])
    row["biblio"] = find(BIBLIOS, "biblio_id", row["biblio_id"])
    return row


def checkout_expanded(row):
    row = deepcopy(row)
    row["item"] = item_expanded(find(ITEMS, "item_id", row["item_id"]))
    row["library"] = find(LIBRARIES, "library_id", row["library_id"])
    return row


def hold_expanded(row):
    row = deepcopy(row)
    row["biblio"] = find(BIBLIOS, "biblio_id", row["biblio_id"])
    row["pickup_library"] = find(LIBRARIES, "library_id", row["pickup_library_id"])
    return row


def field_value(row, key):
    parts = key.split(".")
    if parts[0] in ("me", "biblioitem"):
        parts.pop(0)
    value = row
    for part in parts:
        if not isinstance(value, dict):
            return None
        value = value.get(part)
    return value


def compare(value, expression):
    if not isinstance(expression, dict):
        return str(value) == str(expression) if value is not None and expression is not None else value is expression
    results = []
    for op, target in expression.items():
        if op == "-like":
            # Parse the LIKE pattern as data, never as a regular expression.
            pattern = str(target)
            out = []
            i = 0
            while i < len(pattern):
                ch = pattern[i]
                if ch == "\\" and i + 1 < len(pattern):
                    i += 1
                    out.append(re.escape(pattern[i]))
                elif ch == "%":
                    out.append(".*")
                elif ch == "_":
                    out.append(".")
                else:
                    out.append(re.escape(ch))
                i += 1
            results.append(value is not None and re.fullmatch("".join(out), str(value), flags=re.I | re.S) is not None)
        elif op in ("=", "-eq"):
            results.append(compare(value, target))
        elif op in ("!=", "-not"):
            results.append(not compare(value, target))
        elif op == "-in":
            results.append(any(compare(value, v) for v in target))
        elif op == "<":
            results.append(value is not None and str(value) < str(target))
        elif op == "<=":
            results.append(value is not None and str(value) <= str(target))
        elif op == ">":
            results.append(value is not None and str(value) > str(target))
        elif op == ">=":
            results.append(value is not None and str(value) >= str(target))
        else:
            raise ValueError("unsupported fixture comparison")
    return all(results)


def match(row, condition):
    if isinstance(condition, list):
        return any(match(row, part) for part in condition)
    if not isinstance(condition, dict):
        raise ValueError("unsupported fixture query")
    for key, expression in condition.items():
        if key == "-and":
            if not all(match(row, part) for part in expression):
                return False
        elif key == "-or":
            if not any(match(row, part) for part in expression):
                return False
        elif not compare(field_value(row, key), expression):
            return False
    return True


def page(rows, request):
    query = request.url.params
    if "q" in query:
        condition = json.loads(query["q"])
        rows = [row for row in rows if match(row, condition)]
    for field in ("patron_id", "item_id", "library_id", "pickup_library_id", "cardnumber"):
        if field in query:
            rows = [row for row in rows if compare(row.get(field), query[field])]
    if query.get("checked_in") == "true" or query.get("old") == "true":
        raise ValueError("history requests prohibited in fixture")
    if query.get("overdue") == "true" or query.get("overdues") == "true":
        rows = [row for row in rows if str(row.get("due_date", "")) < "2027"]
    if query.get("_order_by"):
        field = query["_order_by"].lstrip("+-")
        rows.sort(key=lambda row: str(field_value(row, field)), reverse=query["_order_by"].startswith("-"))
    limit = int(query.get("_per_page", 20))
    current = int(query.get("_page", 1))
    return rows[(current - 1) * limit: current * limit]


def response(value, status=200):
    return httpx.Response(status, json=value)


def handler(request):
    path = request.url.path
    if request.method == "POST" and path == "/api/v1/oauth/token":
        data = parse_qs(request.content.decode())
        if request.headers.get("Cookie") or request.headers.get("Authorization"):
            return response({"error": "unexpected fixture credentials"}, 400)
        if data.get("grant_type") != ["client_credentials"] or data.get("client_id") != [CLIENT_ID] or data.get("client_secret") != [CLIENT_SECRET]:
            return response({"error": "invalid fixture credentials"}, 401)
        return response({"access_token": TOKEN, "token_type": "bearer", "expires_in": 3600})
    if request.method != "GET":
        return response({"error": "fixture forbids mutation"}, 405)
    if path == "/cgi-bin/koha/svc/report":
        if request.headers.get("Authorization") or request.headers.get("Cookie") != f"CGISESSID={SESSION}":
            return response({"error": "fixture session invalid"}, 401)
        p = request.url.params
        names=p.get_list("param_names")
        values=p.get_list("sql_params")
        params=dict(zip(names,values))
        branch=params.get("Branch|branches")
        rid=p.get("id")
        if p.get("annotated")!="1" or len(names)!=len(values) or branch not in ("A","B"):
            return response({"error":"fixture report not approved"},400)
        if rid=="101" and names==["Branch|branches"]:
            return response([{"branch":branch,"count":12 if branch=="A" else 8}])
        if rid not in ("102","103","104","105") or set(names)!={"Branch|branches","Start date|date","End date|date"}:
            return response({"error":"fixture report not approved"},400)
        start=params["Start date|date"]
        end=params["End date|date"]
        # Fixed synthetic counts by date/branch, for demonstrating the approved recipe route only.
        number=120 if start.startswith("2027-01") else 90
        if branch=="B": number//=2
        if rid=="102": return response([{"month":start[:7],"checkout_count":number,"renewal_count":20,"total_count":number+20}])
        if rid=="103": return response([{"title":"The Library Lantern","checkout_count":15},{"title":"The Clocktower Secret","checkout_count":10}])
        if rid=="104": return response([{"item_type":"BK","checkout_count":number,"renewal_count":20,"total_count":number+20}])
        return response([{"checkout_count":number,"renewal_count":20,"total_count":number+20}])
    if not path.startswith("/api/v1/") or request.headers.get("Authorization") != f"Bearer {TOKEN}" or request.headers.get("Cookie"):
        return response({"error": "fixture OAuth credentials invalid"}, 401)
    route = path.removeprefix("/api/v1/")
    try:
        if route == "libraries":
            return response(page(deepcopy(LIBRARIES), request))
        if route == "biblios":
            return response(page(deepcopy(BIBLIOS), request))
        if route == "patrons":
            return response(page(deepcopy(PATRONS), request))
        if route == "checkouts":
            return response(page([checkout_expanded(c) for c in CHECKOUTS], request))
        if route == "holds":
            return response(page([hold_expanded(h) for h in HOLDS], request))
        if route == "items":
            return response(page([item_expanded(i) for i in ITEMS], request))
        if m := re.fullmatch(r"biblios/(\d+)/items", route):
            return response(page([item_expanded(i) for i in ITEMS if str(i["biblio_id"]) == m[1]], request))
        if m := re.fullmatch(r"items/(\d+)", route):
            row = item_expanded(find(ITEMS, "item_id", m[1]))
            return response(row) if row else response({"error": "not found"}, 404)
        if m := re.fullmatch(r"biblios/(\d+)", route):
            row = find(BIBLIOS, "biblio_id", m[1])
            return response(row) if row else response({"error": "not found"}, 404)
        if m := re.fullmatch(r"checkouts/(\d+)/allows_renewal", route):
            if m[1] == "10":
                return response({"allows_renewal": False, "error": "on_reserve", "max_renewals": 3,
                                 "current_renewals": 2, "unseen_renewals": 0})
            if m[1] == "11":
                return response({"allows_renewal": True, "error": None, "max_renewals": 3,
                                 "current_renewals": 0, "unseen_renewals": 0})
        if m := re.fullmatch(r"checkouts/(\d+)", route):
            row = find(CHECKOUTS, "checkout_id", m[1])
            return response(checkout_expanded(row)) if row else response({"error": "not found"}, 404)
        if m := re.fullmatch(r"patrons/(\d+)/account", route):
            if m[1] == "1":
                return response({"balance": 2.50, "outstanding_debits": {"total": 2.50, "lines": [
                    {"amount": 2.50, "description": "PRIVATE-ACCOUNT-NOTE-SENTINEL", "old_checkout_id": 999999}]},
                    "outstanding_credits": {"total": 0, "lines": []}})
        if m := re.fullmatch(r"patrons/(\d+)/overdues_count", route):
            return response(1) if m[1] == "1" else response({"error": "not found"}, 404)
    except (ValueError, TypeError, KeyError):
        return response({"error": "fixture query unsupported"}, 400)
    return response({"error": "fixture endpoint unavailable"}, 404)


def transport():
    """Use this transport instead of a live network client in demo mode."""
    return httpx.MockTransport(handler)

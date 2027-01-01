"""Fixed SELECT drafts for manual librarian review, never transmitted or executed."""
from datetime import date
import re

METRICS = ("circulation", "checkouts", "renewals", "checkout_vs_renewal")
GROUPINGS = ("total", "month", "item_type", "title")
BRANCH = re.compile(r"[A-Za-z0-9_-]{1,32}\Z")
ISO_DATE = re.compile(r"[0-9]{4}-[0-9]{2}-[0-9]{2}\Z")


class BuilderError(Exception):
    pass


def date_bounds(start, end):
    try:
        if not isinstance(start, str) or not isinstance(end, str) or not ISO_DATE.fullmatch(start) or not ISO_DATE.fullmatch(end):
            raise ValueError
        first, last = date.fromisoformat(start), date.fromisoformat(end)
        if not 1 <= (last - first).days <= 366:
            raise ValueError
        return first, last
    except ValueError:
        raise BuilderError("Supply a valid start and end date (YYYY-MM-DD), with end exclusive and at most 366 days.") from None


def recipe_key(metric, grouping, top=10):
    if metric not in METRICS or grouping not in GROUPINGS:
        raise BuilderError("Select a supported circulation metric and grouping.")
    if type(top) is not int or not 1 <= top <= 20:
        raise BuilderError("Top must be an integer from 1 to 20.")
    if grouping == "title":
        if metric != "checkouts":
            raise BuilderError("Top title reports use checkouts only.")
        return f"{metric}:{grouping}:{top}"
    return f"{metric}:{grouping}"


def build_report(metric: str, grouping: str, start: str, end: str, branch: str, top: int = 10):
    """Return SQL draft and typed runtime parameters, not a request to Koha."""
    key = recipe_key(metric, grouping, top)
    date_bounds(start, end)
    if not isinstance(branch, str) or not BRANCH.fullmatch(branch):
        raise BuilderError("Select a known branch code.")
    filters = [
        "s.datetime >= <<Start date|date>>",
        "s.datetime < <<End date|date>>",
        "s.branch = <<Branch|branches>>",
    ]
    groups = {
        "total": ([], "", "", ""),
        "month": (["month"], "DATE_FORMAT(s.datetime, '%Y-%m') AS month, ", "", "GROUP BY DATE_FORMAT(s.datetime, '%Y-%m')\nORDER BY month"),
        "item_type": (["item_type"], "s.itemtype AS item_type, ", "", "GROUP BY s.itemtype\nORDER BY item_type"),
        "title": (["title"], "b.title AS title, ", " JOIN items i ON i.itemnumber = s.itemnumber JOIN biblio b ON b.biblionumber = i.biblionumber", f"GROUP BY b.title\nORDER BY checkout_count DESC, title\nLIMIT {top}"),
    }
    columns, projection, joins, suffix = groups[grouping]
    if grouping == "item_type":
        filters.append("s.itemtype IS NOT NULL")
    if grouping == "title":
        filters.extend(["b.title IS NOT NULL", "b.title <> ''"])
    if metric == "checkouts":
        filters.append("s.type = 'issue'")
        measures, measure_sql = ["checkout_count"], "COUNT(*) AS checkout_count"
    elif metric == "renewals":
        filters.append("s.type = 'renew'")
        measures, measure_sql = ["renewal_count"], "COUNT(*) AS renewal_count"
    else:
        filters.append("s.type IN ('issue', 'renew')")
        measures = ["checkout_count", "renewal_count", "total_count"]
        measure_sql = ("COALESCE(SUM(CASE WHEN s.type = 'issue' THEN 1 ELSE 0 END), 0) AS checkout_count, "
                       "COALESCE(SUM(CASE WHEN s.type = 'renew' THEN 1 ELSE 0 END), 0) AS renewal_count, "
                       "COUNT(*) AS total_count")
    sql = "SELECT " + projection + measure_sql + "\nFROM statistics s" + joins + "\nWHERE " + "\n  AND ".join(filters)
    if suffix:
        sql += "\n" + suffix
    return {
        "recipe": key, "sql_draft": sql, "columns": columns + measures,
        "parameters": {"branch": branch, "start": start, "end": end},
        "status": "draft_only",
        "notes": ["Manual administrator review/save required; this tool cannot execute or create SQL.",
                  "Counts are transactions at the circulation branch, not unique items/patrons; end date is excluded.",
                  "Top-title results group current catalog title strings; historical deleted items/records may be missing.",
                  "Item-type results use the transaction-time statistics.itemtype, excluding null types."],
    }

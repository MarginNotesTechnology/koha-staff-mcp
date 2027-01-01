-- ADMIN REVIEW ONLY. Save each SELECT separately in Koha Guided Reports.
-- IDs below are mock examples, not production IDs. Runtime dates are start-inclusive/end-exclusive.
-- Never execute SQL via MCP. Only administrator-reviewed aggregate report IDs may be configured.

-- Mock ID 102: circulation:month
SELECT DATE_FORMAT(s.datetime, '%Y-%m') AS month, COALESCE(SUM(CASE WHEN s.type = 'issue' THEN 1 ELSE 0 END), 0) AS checkout_count, COALESCE(SUM(CASE WHEN s.type = 'renew' THEN 1 ELSE 0 END), 0) AS renewal_count, COUNT(*) AS total_count
FROM statistics s
WHERE s.datetime >= <<Start date|date>>
  AND s.datetime < <<End date|date>>
  AND s.branch = <<Branch|branches>>
  AND s.type IN ('issue', 'renew')
GROUP BY DATE_FORMAT(s.datetime, '%Y-%m')
ORDER BY month;

-- Mock ID 103: checkouts:title
SELECT b.title AS title, COUNT(*) AS checkout_count
FROM statistics s JOIN items i ON i.itemnumber = s.itemnumber JOIN biblio b ON b.biblionumber = i.biblionumber
WHERE s.datetime >= <<Start date|date>>
  AND s.datetime < <<End date|date>>
  AND s.branch = <<Branch|branches>>
  AND b.title IS NOT NULL
  AND b.title <> ''
  AND s.type = 'issue'
GROUP BY b.title
ORDER BY checkout_count DESC, title
LIMIT 10;

-- Mock ID 104: circulation:item_type
SELECT s.itemtype AS item_type, COALESCE(SUM(CASE WHEN s.type = 'issue' THEN 1 ELSE 0 END), 0) AS checkout_count, COALESCE(SUM(CASE WHEN s.type = 'renew' THEN 1 ELSE 0 END), 0) AS renewal_count, COUNT(*) AS total_count
FROM statistics s
WHERE s.datetime >= <<Start date|date>>
  AND s.datetime < <<End date|date>>
  AND s.branch = <<Branch|branches>>
  AND s.itemtype IS NOT NULL
  AND s.type IN ('issue', 'renew')
GROUP BY s.itemtype
ORDER BY item_type;

-- Mock ID 105: checkout_vs_renewal:total
SELECT COALESCE(SUM(CASE WHEN s.type = 'issue' THEN 1 ELSE 0 END), 0) AS checkout_count, COALESCE(SUM(CASE WHEN s.type = 'renew' THEN 1 ELSE 0 END), 0) AS renewal_count, COUNT(*) AS total_count
FROM statistics s
WHERE s.datetime >= <<Start date|date>>
  AND s.datetime < <<End date|date>>
  AND s.branch = <<Branch|branches>>
  AND s.type IN ('issue', 'renew');

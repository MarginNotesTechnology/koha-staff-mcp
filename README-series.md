# Independent series bibliographies

The tool matches named series against the operator's local, allowlisted JSON bibliography first. The provided `series-authority.demo.json` is entirely fictional and is only for mock testing. A real curator may maintain their own separate manifest with its own sources, titles, authors, ordered volume identifiers and ISBNs (only actual source-supplied ISBNs). No library system credentials are used by this module.

Optional live lookup uses public Wikidata data, licensed CC0, and is disabled by default. To enable it, the operator must supply a descriptive User-Agent with real operator contact, per Wikimedia policy. Only the public series title is sent to the title search API; the optional public author is used locally to narrow candidates. The query service receives validated Wikidata entity IDs within a fixed SPARQL template. No user-provided query, endpoint, SQL, URL, credentials or patron record is sent. Do not use a patron's name, card number, private search history, or any other personal information as input. Use only the public bibliographic series title and public author. Calls are serialized and separated by at least one second per process-wide reused instance. Requests use short timeouts, explicit fixed destinations and no redirects, with capped response sizes and result counts.

`await SeriesAuthority(manifest_path=..., allow_remote=False).lookup("The Lantern Bay Mysteries", "Avery Reed")` returns a dictionary with source, coverage, truncation, status and members. ISBNs are returned only when a source supplies a checksum-valid identifier without competing alternatives, not independently validated by a publisher. Order is derived from available numeric ordinals; incomplete/conflicting ordinals are not authoritative.

A bibliography is independent of Koha: crossmatch against genuine holdings by verified source identifier or exact normalized title AND author. Keep missing books visible as "not found in catalog" rather than claim unavailable, not owned, or discarded. Show ambiguous matches as needing review, and distinguish a failed Koha lookup from no matching holdings. Wikidata claims are community-maintained and incomplete. Use a verified publisher or curated bibliography when completeness is required; the tool cannot guarantee it has found every book.

## Reviewed documentation

- [Wikibase API (wbsearchentities)](https://www.mediawiki.org/wiki/Wikibase/API)
- [Wikidata Query Service API](https://www.wikidata.org/wiki/Wikidata:SPARQL_query_service/API)
- [Wikidata SPARQL examples, including qualifier syntax](https://www.wikidata.org/wiki/Wikidata:SPARQL_query_service/queries/examples)
- [Wikidata books data model and ISBN properties](https://www.wikidata.org/wiki/Wikidata:WikiProject_Books)
- [Wikimedia User-Agent policy](https://foundation.wikimedia.org/wiki/Policy:Wikimedia_Foundation_User-Agent_Policy/en)
- [Wikidata reuse](https://www.wikidata.org/wiki/Wikidata:Reuse)

Mock-only tests: `python -m unittest -v test_series_authority`. No live Wikidata service calls were made. Confirm real provider behavior and data quality before deployment.

# Margin Notes | Koha MCP for library staff

A fresh Python Model Context Protocol server for **authorized library staff** using a bundled local Ollama/Qwen3 client over stdio. It connects either to a fictional, fully offline Koha fixture (default) or to a specifically authorized Koha staff HTTPS origin. It does not provide a network listener, run SQL supplied by a model, or perform circulation or patron edits.

**Status:** tested against the official MCP Python SDK 2.4.1 and synthetic Koha fixtures. Koha **26.11** is the documentation baseline, not a claim about your installation. No real Koha instance, credentials, staff session, vendor-specific configuration or patron records were used. Do not enable live mode until your provider confirms compatibility and permissions.

## Quick start: entirely offline demo

Python 3.11+ (tested on Python 3.12). Extract the ZIP, open a terminal in the project directory:

    python3 -m venv .venv
    .venv/bin/python -m pip install -r requirements.txt
    .venv/bin/python -m unittest discover -v

On Windows use `.venv\Scripts\python.exe` instead of `.venv/bin/python`.

Install and start the local open-source model using [README-local-ai.md](README-local-ai.md). Then launch the included natural-language terminal client:

    .venv/bin/python local_chat.py

The default mock mode needs no Koha credentials or cloud AI account.

Try these staff queries:

- “Find the Library Lantern by Alex.” (keyword search)
- “Show books catalogued in the Woodland Tales series, then check the available copies at Pine Hollow Library.”
- “Where can I find copies of bibliographic record 1 at Pine Hollow Library?”
- “Tell me the item status for barcode DEMO-001.”
- “Show overdue checkouts at Willow Creek Library.”
- “Show holds at Pine Hollow Library.”
- “Can checkout 10 be renewed? Why not?”
- “Look up the fictional patron card 10001; show current loans, overdues, holds and total balance.”
- “Run approved saved report 101 for Willow Creek Library.”
- “Show books from the Lantern Bay Mysteries series by Avery Reed, including any titles not held by our library.”
- “Show January 2027 circulation at Willow Creek Library.”
- “What were the ten most checked-out titles in January 2027?”
- “Compare January circulation with December at Willow Creek Library, separating checkouts and renewals.”

All demo names, cards, branches, biblios, checkouts and balances are fictional. Any real-looking data in the mock is invented. Mock mode does not open network connections or use real environment credentials.

## Tools and behavior

| Tool | Purpose |
|---|---|
| list_branches | Branch names for subsequent filters |
| search_catalog | Keyword, title, author or ISBN search |
| list_series | Paginated series catalog membership with explicit volume metadata when verified |
| check_availability | Copy status and estimated availability, optionally by holding branch |
| item_status | Exact barcode, current copy status, no patron identifiers |
| list_overdues | Current overdue checkouts, optionally by checkout branch |
| list_holds | Current active holds, optionally by pickup branch |
| check_renewal | Koha's current renewal eligibility, mapped to plain English |
| patron_overview | Exact card lookup, current checkouts, overdue subset, active holds and total account balance |
| run_approved_report | Only locally allowlisted saved aggregate reports and typed parameters |
| draft_circulation_report | Reviewable fixed SELECT draft for administrator to save manually; never executes |
| circulation_report | Run a configured approved circulation recipe by dates and branch |
| compare_circulation | Two periods via the same approved recipe, with total differences when meaningful |

Search results are bounded; choose a page (1–1000) and limit (1–20, default 10). Patron lists are independently paged; the overdue list is filtered separately. Tool responses are not total counts. Dates are interpreted as timezone-aware ISO/RFC3339 timestamps; ambiguous checkout timestamps are not claimed overdue. Branch names replace codes; unmapped branch IDs return “Unknown branch”. The catalogue filter searches title, subtitle, author, uniform title, series title, abstract, publisher and ISBN. Every keyword term must match at least one field. This is not full MARC/search engine indexing, subject search, relevance ranking or book cover image search.

### Series lookup
Use `list_series(series_title="The Lantern Bay Mysteries", author="Avery Reed", source="auto", page=1, limit=10)` to resolve series members independently of Koha series metadata. Mock mode includes a curated fictional authority with titles that have no series field in Koha and a title not in the catalog. Matching requires exact normalized title and author or checksum-validated source ISBN with matching title, and reports unmatched, ambiguous, multiple editions and truncated searches separately. In live mode set KOHA_SERIES_MANIFEST to an administrator-reviewed local bibliography manifest (see series-authority.demo.json solely as a fictional format example). Optional public Wikidata lookup requires KOHA_SERIES_REMOTE=true and KOHA_SERIES_USER_AGENT with real operator contact; sends only public series/author metadata to fixed public endpoints, never Koha keys, patron records or circulation data. Default off. Sources and ordinals may be incomplete or disputed; never claim a complete published series without a verified authority. See README-series.md for source details. Source=auto attempts the authority first then falls back to catalog metadata; source=authority or source=catalog selects one. Authority matching is bounded to ten titles per page, up to 50 source entries, at most two pages of Koha records per title. Use returned IDs for branch availability.

For local-only lookup use `list_series(series_title="Woodland Tales", page=1, limit=10, match="exact", source="catalog")`. Exact matches the catalog's series-title field using Koha's database matching behavior; switch to `match="contains"` for variants, broader text and punctuation differences. Each page returns records, page and limit, a next-page indicator and coverage/order warnings. One extra bounded list request probes for another page only if the current page is full; page 1000 returns unknown continuation if full. No raw MARC records or notes are retrieved or returned.

The official Koha 26.11 [Biblio API mapping](https://raw.githubusercontent.com/Koha-Community/Koha/v26.11.00/Koha/Biblio.pm) verifies `series_title`; the [Biblioitem mapping](https://raw.githubusercontent.com/Koha-Community/Koha/v26.11.00/Koha/Biblioitem.pm) verifies `collection_title` and `collection_volume`. Volume numbers are returned only if the matching record's collection title equals its series title (ignoring case/outer whitespace) and the collection volume is an unambiguous positive integer or simple label like Book 2. This deliberately does not infer from a generic serial issue, title, publication year or record ID; missing/ambiguous numbering returns null. The result is sorted by bibliographic record ID for stable pagination, not a canonical reading order. Consult a trusted bibliography for a complete published series; the local catalog can omit titles, catalog series under other names or have multiple editions of one title. Use `check_availability` by each returned bibliographic ID and named branch for current holdings/availability. The series tool does not fan out item calls for an unbounded number of books.

Availability is an estimate rather than a borrowing guarantee. A lost/damaged/withdrawn/restricted/non-loan status, hold, checkout, transfer, recall or bundle is a blocker; missing required status information or bookability yields Unknown. Local rules and booking calendars can still prevent borrowing. Renewal is a separate Koha decision based on a **checkout ID**, not an item ID; obtain it from current checkout, overdue or checked-out item-status results. The code never performs the renewal or guesses an unrecognized denial reason.

## Live setup: do this only with your Koha administrator

1. Confirm the Koha version, vendor, HTTPS staff origin, test system and privacy policy. Validate fields/routes and results with fake records in staging before using any real patron data.
2. Enable Koha system preference `RESTOAuth2ClientCredentials`. Create a dedicated staff API account and generate an OAuth client ID/secret on the patron record under More → Manage API keys. Do not use an administrator account.
3. Export `KOHA_MODE=live`, `KOHA_URL` (HTTPS origin only, no path), `KOHA_CLIENT_ID` and `KOHA_CLIENT_SECRET` as environment variables inherited by the MCP process. Use an administrator-approved secret manager/launcher to supply them; don't put actual credentials in this repository, shell history, shared JSON, screenshots or chat.
4. Default live patron lookup is blocked. Set `KOHA_ENABLE_PATRON_TOOLS=true` only after explicit privacy and vendor approval. Current loans/holds can constitute protected reading data even without a name or card echo. The bundled client runs against loopback-only local Ollama with cloud features disabled by the operator. Still protect terminal scrollback, process memory and OS/runtime logs; do not enable debug logging. Branch-wide overdue/hold tools contain current circulation records without patron identifiers; account permissions and local usage policy must restrict access.
5. If reports are needed, create a **separate** authorized staff login session, set `KOHA_REPORT_SESSION` to its CGISESSID value (never the password or full cookie), and set `KOHA_REPORT_CONFIG` to an absolute path of a reviewed local configuration. If no report config and session are provided, the report tool refuses to run. Never supply cookie or password to the model. Session expiry/IP binding may require your administrator to issue a new session.

After staging verification and environment configuration, explicitly launch the local runner in authorized live mode:

    .venv/bin/python local_chat.py --live

The model is fixed to the local Qwen model; see README-local-ai.md.

### Exact required permissions and routes (Koha 26.11)

These permission labels come from the upstream OpenAPI specification. Some are broad Koha staff permissions even though this MCP only permits read routes. Have your provider restrict the dedicated service accounts beyond the application when feasible.

| REST GET route | Required Koha permission |
|---|---|
| /api/v1/libraries, /api/v1/biblios (including series lookup), /api/v1/biblios/{id}/items, /api/v1/items | catalogue: 1 |
| /api/v1/patrons | borrowers: list_borrowers |
| /api/v1/checkouts | circulate: circulate_remaining_permissions (alternative: manage_bookings, not needed) |
| /api/v1/checkouts/{id}/allows_renewal | circulate: circulate_remaining_permissions |
| /api/v1/holds | reserveforothers: place_holds |
| /api/v1/patrons/{id}/account | borrowers: edit_borrowers AND updatecharges: remaining_permissions |
| /cgi-bin/koha/svc/report | Separate staff session with catalogue: 1 |

The only REST POST is /api/v1/oauth/token, the documented OAuth client credentials token exchange. No mutation routes are exposed. The current checkout endpoint defaults to current records; historical flags checked_in and old, returned checkouts and renewal history endpoints are disallowed. For reports, upstream svc/report requires private staff session authentication, not REST OAuth.

### Approved reports

Edit a private copy of reports.example.json. Approve only known saved IDs whose SQL your administrator has reviewed as strictly aggregate, non-identifying SELECT reports and locked against modification. The example ID 101 and branch codes A/B are fictional. Never use arbitrary SQL, free-text parameters, personal or granular per-patron values, account history, circulation history linked to individuals or notes. For a branch parameter, use the exact Koha report placeholder name (such as Branch|branches) and allowed branch codes. Branch **names** are accepted by the MCP and mapped to configured codes. Only the configured branch and typed ISO start/end date parameters are accepted, with date intervals at most 366 days. Approved numeric aggregate aliases remain allowlisted. Specific vetted recipe schemas additionally permit month (YYYY-MM in requested range), approved item-type codes mapped to labels, and short catalog title labels only in an explicitly approved top-title recipe. Every reported title must also match an existing catalog title in one bounded verification lookup; unverified labels fail closed. Koha must return exactly the approved column set; invalid types, extra fields, wrong branch or oversized results are rejected as a whole. Limit reports to at most 20 rows.

### Build and run circulation reports (V1)

Staff may request reports in plain English. The local model maps the request onto fixed enumerated recipe arguments. The report-builder tool **drafts** SQL for administrative review; the MCP never executes SQL text or creates, edits or saves a report in Koha. An administrator saves the reviewed draft as a Koha guided report using the exact runtime placeholders, then explicitly approves its ID and recipe in the protected local report config. Once approved, staff use the normal circulation_report tool. The same approved recipe can be used for comparisons with two date intervals.

- Metrics: circulation (issue + renew transactions), checkouts (issue only), renewals (renew only), checkout_vs_renewal (separate counts plus total).
- Groupings: total, month, item_type, title (checkouts only).
- Supply branch name and start/end ISO dates; start inclusive, end exclusive, maximum 366 days; top title count 1–20 and must match the configured approved recipe.
- Example: metric=circulation, grouping=month, start=2027-01-01, end=2027-02-01, branch=Willow Creek Library.
- Date-range comparisons use the same configured recipe twice and return comparable rows and numeric differences for single-total results.
- Included report-templates.example.sql and reports.example.json demonstrate fixed recipes with fictional Koha saved IDs 102–105. These are never assumed to exist on a real system; configure actual IDs locally. The demo top-title report is fixed at ten titles. Need a different top cap or metric/grouping? Draft that recipe and have the administrator explicitly approve its saved report ID.

Counts are transaction counts from Koha statistics, not unique patrons/items. Issue vs renew filters distinguish checkout and renewal events. Branch is transaction location. Item-type grouping uses the transaction-time statistics.itemtype, excluding null values. Top-title results group current catalog title strings after joining current item and bibliographic records; deleted historical items/records can be absent, and identical titles may combine. No individual circulation events, borrower IDs, notes, patron-level or checkout-history rows are returned. Aggregate reporting is not individual reading-history access.

Sources: [Koha 26.11 statistics schema](https://perldoc.koha-community.org/Koha/Schema/Result/Statistic.html), [Koha guided reports documentation](https://koha-community.org/manual/26.11/en/html/reports.html), and the previously linked svc/report implementation.

A report's ID and output alias alone cannot prove the SQL remains safe, or that a number really is an aggregate. The administrator must vet the SQL and keep it unchanged; the MCP cannot prove this behind the service. The Koha report service can update last-run metadata, operational logs and cache on execution. OAuth and session authentication also operate on server state. No library record mutation is authorized, but report execution cannot promise zero internal server operational side effects.

## Security design

- Separate HTTPS clients for REST OAuth and staff session report access; only exact method/path allowlists, no redirects, no ambient proxies, verified TLS, bounded response bodies, safe request parameters, no arbitrary destination URLs.
- Allowlisted projections only. Birth dates, addresses, emails, phone numbers, patron names/card numbers, notes, historical checkouts and raw account lines are never projected. Embedded patron data is discarded. The card input is not echoed. Current title/due date/hold details are still sensitive. No semantic filter can prove a maliciously entered catalogue title or branch name is not itself private data; administrators must curate source records.
- Credentials are environment-only in live mode; no passwords used for reports. Authorization tokens are memory-only, cached and refreshed under a lock, one retry on 401. Logs and SDK tracing middleware are disabled. Changes to local/client logging outside the server can still expose data. Do not enable tracing or save real records in debugging.
- Every Koha response is inert data; the server interprets only predefined fields, never executes report or catalogue text as code or instructions. Untrusted text may still be presented as data to the local model; the model must not follow embedded instructions. Sanitized errors avoid upstream bodies and URLs.
- No free-form SQL, write tools, history endpoints, HTTP server, third-party credentials or public deployment. No OpenAI API key required.
- The Python process and configuration must be protected from local modification. A service account with broader Koha permissions could be used outside this MCP; this code does not restrict other applications.

## Verification and limitations

Run the included unittest suite. Tests cover exact routes and methods, history denial, auth/retry, redirects, report approval and schemas, malicious extra fields, all thirteen tools through official SDK stdio and synthetic status/renewal/balance behavior. Fixture records contain deliberate synthetic private values to test field minimization. Actual local Ollama inference has not been run; the fake-model integration tests exercise the SDK and tool loop, and nothing has been tested against real Koha, your hosting provider, real patron data or report permissions. Currency is the library's own accounting currency; report counts reflect its saved SQL. Full live interoperability, record visibility/branch policy, pagination, timezone, rate limits, OAuth permissions and actual report semantics require authorized staging verification.

References:

- [Official MCP SDK 2.4.1](https://pypi.org/project/mcp/2.4.1/) and [run docs](https://github.com/modelcontextprotocol/python-sdk/blob/main/docs/run/index.md), [client docs](https://github.com/modelcontextprotocol/python-sdk/blob/main/docs/client/index.md), [disable tracing example](https://raw.githubusercontent.com/modelcontextprotocol/python-sdk/v2.4.1/docs_src/opentelemetry/tutorial002.py)
- [Koha 26.11 REST API](https://api.koha-community.org/26.11.html), [JSON response filtering](https://api.koha-community.org/#section/Filtering-responses), [Koha report service manual](https://koha-community.org/manual/26.11/en/html/webservices.html#json-reports-services)
- Tagged upstream [Biblio field mappings](https://raw.githubusercontent.com/Koha-Community/Koha/v26.11.00/Koha/Biblio.pm), [Biblio query mappings](https://raw.githubusercontent.com/Koha-Community/Koha/v26.11.00/Koha/Biblios.pm), [checkouts controller](https://github.com/Koha-Community/Koha/blob/26.11.x/Koha/REST/V1/Checkouts.pm), [holds controller](https://github.com/Koha-Community/Koha/blob/26.11.x/Koha/REST/V1/Holds.pm), [account controller](https://github.com/Koha-Community/Koha/blob/26.11.x/Koha/REST/V1/Patrons/Account.pm), [renewal rules](https://github.com/Koha-Community/Koha/blob/26.11.x/C4/Circulation.pm), [report source](https://github.com/Koha-Community/Koha/blob/26.11.x/svc/report), [staff authentication](https://github.com/Koha-Community/Koha/blob/26.11.x/C4/Auth.pm).

License decision and ownership review pending; no open-source license has been selected.

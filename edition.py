"""Fixed staff-only local runner profile."""
EDITION="staff"
TOOLS=frozenset(("list_branches","search_catalog","list_series","check_availability","item_status","list_overdues","list_holds","check_renewal","patron_overview","run_approved_report","draft_circulation_report","circulation_report","compare_circulation"))
MODE_VAR="KOHA_MODE"
LIVE_MODE="live"
ENV_VARS=("KOHA_URL","KOHA_CLIENT_ID","KOHA_CLIENT_SECRET","KOHA_REPORT_CONFIG","KOHA_REPORT_SESSION","KOHA_ENABLE_PATRON_TOOLS","KOHA_SERIES_MANIFEST","KOHA_SERIES_REMOTE","KOHA_SERIES_USER_AGENT")

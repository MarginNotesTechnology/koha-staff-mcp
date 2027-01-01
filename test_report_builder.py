import json
from pathlib import Path
import tempfile
import unittest
import httpx

from report_builder import BuilderError, build_report, date_bounds, recipe_key
from reports import Reports, ReportError

CONFIG = Path(__file__).with_name("reports.example.json")
BRANCHES = {"A": "Demo Main", "B": "Demo West"}
PARAMS = {"branch": "A", "start": "2027-01-01", "end": "2027-02-01"}


class DraftTests(unittest.TestCase):
    def test_monthly_draft_fixed_inclusive_exclusive(self):
        d = build_report("circulation", "month", "2027-01-01", "2027-02-01", "A")
        self.assertEqual(d["status"], "draft_only")
        self.assertTrue(d["sql_draft"].startswith("SELECT "))
        self.assertIn("s.datetime >= <<Start date|date>>", d["sql_draft"])
        self.assertIn("s.datetime < <<End date|date>>", d["sql_draft"])
        self.assertIn("s.type IN ('issue', 'renew')", d["sql_draft"])
        self.assertNotIn("2027-01-01", d["sql_draft"])
        self.assertNotIn("borrowernumber", d["sql_draft"])
        self.assertEqual(d["parameters"], PARAMS)
    def test_title_draft(self):
        d=build_report("checkouts","title","2027-01-01","2027-02-01","A",10)
        self.assertEqual(d["recipe"],"checkouts:title:10")
        self.assertIn("JOIN items i ON i.itemnumber = s.itemnumber",d["sql_draft"])
        self.assertIn("s.type = 'issue'",d["sql_draft"])
        self.assertTrue(d["sql_draft"].endswith("LIMIT 10"))
    def test_invalid_dates_and_injection(self):
        for first,last in [("2027-01-01","2027-01-01"),("2027-02-30","2027-03-01"),("2027-01-01","2029-01-01"),("2027-01-01' OR 1=1","2027-02-01")]:
            with self.assertRaises(BuilderError):
                date_bounds(first,last)
        for metric,group,top in [("sql=DROP","month",10),("renewals","title",10),("checkouts","title",21)]:
            with self.assertRaises(BuilderError):
                recipe_key(metric,group,top)
        with self.assertRaises(BuilderError):
            build_report("circulation","month","2027-01-01","2027-02-01","A' --")


class ApprovedRecipeTests(unittest.IsolatedAsyncioTestCase):
    def service(self, handler, config=CONFIG):
        return Reports("https://koha.example.invalid","fake-session",config,
                       transport=httpx.MockTransport(handler))

    async def test_recipe_resolution_exact(self):
        reports=self.service(lambda r:self.fail("no HTTP"))
        try:
            self.assertEqual(reports.find_recipe("circulation","month"),102)
            self.assertEqual(reports.find_recipe("checkouts","title",10),103)
            self.assertIsNone(reports.find_recipe("checkouts","title",5))
            self.assertIsNone(reports.find_recipe("renewals","total"))
        finally:
            await reports.close()

    async def test_monthly_params_exact_and_month_output(self):
        def handle(req):
            self.assertEqual(req.url.params.get_list("param_names"),["Branch|branches","Start date|date","End date|date"])
            self.assertEqual(req.url.params.get_list("sql_params"),["A","2027-01-01","2027-02-01"])
            return httpx.Response(200,json=[{"month":"2027-01","checkout_count":3,"renewal_count":2,"total_count":5}])
        reports=self.service(handle)
        try:
            result=await reports.run(102,PARAMS,BRANCHES)
            self.assertEqual(result[0]["month"],"2027-01")
            self.assertEqual(result[0]["total_count"],5)
        finally: await reports.close()

    async def test_bad_dates_no_network(self):
        reports=self.service(lambda r:self.fail("no HTTP"))
        try:
            with self.assertRaises(ReportError):
                await reports.run(102,PARAMS|{"start":"2028-01-01"},BRANCHES)
        finally: await reports.close()

    async def test_out_of_range_month_and_forbidden_column(self):
        for response in [{"month":"2027-02","checkout_count":3,"renewal_count":2,"total_count":5},
                         {"month":"2027-01","checkout_count":3,"renewal_count":2,"total_count":5,"notes":"private"}]:
            reports=self.service(lambda r:httpx.Response(200,json=[response]))
            try:
                with self.assertRaises(ReportError):
                    await reports.run(102,PARAMS,BRANCHES)
            finally: await reports.close()

    async def test_title_only_reviewed_and_sanitized(self):
        reports=self.service(lambda r:httpx.Response(200,json=[{"title":"Synthetic Book","checkout_count":12}]))
        try:
            self.assertEqual(await reports.run(103,PARAMS,BRANCHES),[{"title":"Synthetic Book","checkout_count":12}])
        finally: await reports.close()
        reports=self.service(lambda r:httpx.Response(200,json=[{"title":"private@example.invalid","checkout_count":12}]))
        try:
            with self.assertRaises(ReportError):
                await reports.run(103,PARAMS,BRANCHES)
        finally: await reports.close()

    async def test_itemtype_label_and_unknown_code(self):
        for code,expected in [("BK","Books"),("UNKNOWN",None)]:
            reports=self.service(lambda r:httpx.Response(200,json=[{"item_type":code,"checkout_count":5,"renewal_count":2,"total_count":7}]))
            try:
                if expected:
                    self.assertEqual((await reports.run(104,PARAMS,BRANCHES))[0]["item_type"],expected)
                else:
                    with self.assertRaises(ReportError):
                        await reports.run(104,PARAMS,BRANCHES)
            finally: await reports.close()

    async def test_recipe_config_cannot_enable_unrelated_title(self):
        config=json.loads(CONFIG.read_text())
        config["reports"]["103"]["recipe"]="circulation:month"
        with tempfile.TemporaryDirectory() as directory:
            path=Path(directory)/"bad.json"; path.write_text(json.dumps(config))
            with self.assertRaises(ReportError):
                self.service(lambda r:self.fail("no HTTP"),path)

import unittest
import tempfile
import json
from pathlib import Path

import httpx

from reports import Reports, ReportError, MAX_BYTES, MAX_ROWS

CONFIG = Path(__file__).with_name("reports.example.json")
BRANCHES = {"A": "Demo Main Library", "B": "Demo West Library"}


class ReportTests(unittest.IsolatedAsyncioTestCase):
    async def run_report(self, handler, **kwargs):
        reports = Reports("https://koha.example.invalid", "demo-session", CONFIG,
                          transport=httpx.MockTransport(handler))
        try:
            return await reports.run(kwargs.get("report_id", 101),
                                     kwargs.get("parameters", {"branch": "A"}), BRANCHES)
        finally:
            await reports.close()

    async def test_exact_cookie_method_path_and_params(self):
        def handler(req):
            self.assertEqual(req.method, "GET")
            self.assertEqual(req.url.path, "/cgi-bin/koha/svc/report")
            self.assertEqual(req.url.params["id"], "101")
            self.assertEqual(req.url.params["annotated"], "1")
            self.assertEqual(req.url.params["param_names"], "Branch|branches")
            self.assertEqual(req.url.params["sql_params"], "A")
            self.assertEqual(req.headers["Cookie"], "CGISESSID=demo-session")
            self.assertNotIn("Authorization", req.headers)
            return httpx.Response(200, json=[{"branch": "A", "count": "12"}])
        self.assertEqual(await self.run_report(handler), [{"branch": "Demo Main Library", "count": 12}])

    async def test_unknown_report_blocked_without_http(self):
        with self.assertRaisesRegex(ReportError, "not approved"):
            await self.run_report(lambda r: self.fail("unexpected request"), report_id=666)

    async def test_free_sql_parameter_blocked(self):
        for params in ({"sql": "SELECT * FROM borrowers"}, {"branch": "A", "sql": "SELECT 1"},
                       {"branch": "A' OR 1=1"}, {"branch": ["A"]}, {}):
            with self.subTest(params=params), self.assertRaises(ReportError):
                await self.run_report(lambda r: self.fail("unexpected request"), parameters=params)

    async def test_unexpected_sensitive_column_fails(self):
        for key in ("email", "notes", "birth_date", "checkout_history"):
            with self.subTest(key=key), self.assertRaisesRegex(ReportError, "columns"):
                await self.run_report(lambda r: httpx.Response(200, json=[{"branch":"A","count":3,key:"private"}]))

    async def test_arbitrary_text_or_nested_value_fails(self):
        for value in ("secret detail", {"email": "test@example.invalid"}, True, -1, 1.5):
            with self.subTest(value=value), self.assertRaisesRegex(ReportError, "numeric"):
                await self.run_report(lambda r: httpx.Response(200, json=[{"branch":"A","count":value}]))

    async def test_cross_branch_output_blocked(self):
        with self.assertRaisesRegex(ReportError, "another library"):
            await self.run_report(lambda r: httpx.Response(200, json=[{"branch":"B","count":3}]))

    async def test_redirect_not_followed(self):
        calls=[]
        def handler(req):
            calls.append(req)
            return httpx.Response(302, headers={"Location":"https://outside.example.invalid/"})
        with self.assertRaises(ReportError):
            await self.run_report(handler)
        self.assertEqual(len(calls), 1)

    async def test_error_details_sanitized(self):
        for status in (401, 403, 429, 500):
            with self.subTest(status=status), self.assertRaises(ReportError) as error:
                await self.run_report(lambda r: httpx.Response(status, text="PRIVATE-KEY"))
            self.assertNotIn("PRIVATE-KEY", str(error.exception))

    async def test_response_limit(self):
        for response in (httpx.Response(200, content=b"x"*(MAX_BYTES+1)),
                         httpx.Response(200, json=[{"branch":"A","count":1}]*(MAX_ROWS+1)),
                         httpx.Response(200,json={"error":"secret"})):
            with self.assertRaises(ReportError):
                await self.run_report(lambda r: response)

    async def test_no_session_no_http(self):
        reports = Reports("https://koha.example.invalid", "", CONFIG,
                          transport=httpx.MockTransport(lambda r: self.fail("unexpected request")))
        try:
            with self.assertRaisesRegex(ReportError, "session"):
                await reports.run(101, {"branch":"A"}, BRANCHES)
        finally:
            await reports.close()

    async def test_config_rejects_sensitive_fields(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory)/"bad.json"
            path.write_text(json.dumps({"reports":{"101":{"columns":["count","birth_date"],"parameters":{}}}}))
            with self.assertRaises(ReportError):
                Reports("https://koha.example.invalid", "demo-session", path)

    async def test_invalid_origin(self):
        for origin in ("http://example.invalid","https://test@example.invalid","https://example.invalid/path",
                       "https://example.invalid?x=y"):
            with self.assertRaises(ReportError):
                Reports(origin, "demo-session", CONFIG)

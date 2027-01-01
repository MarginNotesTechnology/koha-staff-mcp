import asyncio,json,os,sys,unittest
from pathlib import Path
import httpx
from mcp import Client,StdioServerParameters
from koha_client import KohaClient,KohaError,route,https_origin
from mock_koha import transport,ORIGIN,CLIENT_ID,CLIENT_SECRET
ROOT=Path(__file__).resolve().parent

class GateTests(unittest.TestCase):
    def test_methods(self):
        for method in ("POST","PUT","PATCH","DELETE","HEAD"):
            for path in ("biblios","checkouts/10/allows_renewal","patrons/1/account"):
                with self.assertRaises(KohaError): route(method,path,{},())
    def test_history_blocked(self):
        for path in ("old_checkouts","patrons/1/checkouts","checkouts/10/renewals","checkouts/10","holds/1","../oauth/token","https://example.invalid/"):
            with self.assertRaises(KohaError): route("GET",path,{},())
        for path,p in [("checkouts",{"checked_in":True}),("holds",{"old":True})]:
            with self.assertRaises(KohaError): route("GET",path,p,())
        with self.assertRaises(KohaError): route("GET","checkouts",{},("renewals",))
    def test_origin(self):
        for s in ("http://localhost","http://evil.invalid","https://key:secret@example.invalid","https://example.invalid/path","https://example.invalid#"):
            with self.assertRaises(KohaError): https_origin(s)
    def test_auth_route(self):
        route("POST","oauth/token",{},())
        with self.assertRaises(KohaError):route("GET","oauth/token",{},())
class HTTPTests(unittest.IsolatedAsyncioTestCase):
    async def test_retry_and_redaction(self):
        seen=[]
        def handle(request):
            seen.append((request.method,request.url.path))
            if request.method=="POST":return httpx.Response(200,json={"access_token":"test","expires_in":30})
            return httpx.Response(401,json={"error":"PRIVATE-SECRET"})
        c=KohaClient(ORIGIN,CLIENT_ID,CLIENT_SECRET,httpx.MockTransport(handle))
        try:
            with self.assertRaisesRegex(KohaError,"authentication failed") as e: await c.get("biblios")
            self.assertNotIn("PRIVATE",str(e.exception))
            self.assertEqual([x[0] for x in seen],["POST","GET","POST","GET"])
        finally: await c.close()
    async def test_redirect_not_followed(self):
        seen=[]
        def handle(r):
            seen.append(r.url.host);return httpx.Response(302,headers={"Location":"https://evil.invalid"})
        c=KohaClient(ORIGIN,CLIENT_ID,CLIENT_SECRET,httpx.MockTransport(handle))
        try:
            with self.assertRaises(KohaError): await c.get("biblios")
            self.assertEqual(seen,["koha.example.invalid"])
        finally: await c.close()
from functools import wraps
def with_mock_client(fn):
    @wraps(fn)
    async def wrapped(self):
        async with Client(StdioServerParameters(command=sys.executable,args=[str(ROOT/"server.py")],env={"KOHA_MODE":"mock"})) as self.client:
            await fn(self)
    return wrapped

class MCPIntegration(unittest.IsolatedAsyncioTestCase):
    async def call(self,name,args={}):
        result=await self.client.call_tool(name,args)
        self.assertFalse(result.is_error,str(result.content))
        self.assertNotIn("PRIVATE-",str(result.content))
        value=result.structured_content
        if value is None: return json.loads(result.content[0].text)
        return value.get("result",value)
    @with_mock_client
    async def test_tools(self):
        tools=(await self.client.list_tools()).tools
        self.assertEqual(len(tools),13)
        self.assertTrue(all(t.annotations.read_only_hint and not t.annotations.destructive_hint for t in tools))
    @with_mock_client
    async def test_catalog(self):
        rows=await self.call("search_catalog",{"query":"lantern Alex"})
        self.assertEqual(rows[0]["biblio_id"],1)
    @with_mock_client
    async def test_branches(self):
        self.assertIn("Pine Hollow Library",await self.call("list_branches"))
    @with_mock_client
    async def test_availability_and_item(self):
        rows=await self.call("check_availability",{"biblio_id":1,"branch":"Pine Hollow Library"})
        self.assertEqual(len(rows),1)
        self.assertEqual(rows[0]["status"],"Appears available")
        row=await self.call("item_status",{"barcode":"DEMO-001"})
        self.assertEqual(row["status"],"Unavailable")
        self.assertIn("Checked out",row["reasons"])
    @with_mock_client
    async def test_overdues(self):
        rows=await self.call("list_overdues",{"branch":"Willow Creek Library"})
        self.assertEqual([r["checkout_id"] for r in rows],[10])
    @with_mock_client
    async def test_holds(self):
        rows=await self.call("list_holds",{"branch":"Pine Hollow Library"})
        self.assertEqual(rows[0]["status"],"Waiting for pickup")
    @with_mock_client
    async def test_renewal(self):
        self.assertFalse((await self.call("check_renewal",{"checkout_id":10}))["can_renew"])
        self.assertTrue((await self.call("check_renewal",{"checkout_id":11}))["can_renew"])
    @with_mock_client
    async def test_patron(self):
        p=await self.call("patron_overview",{"card_number":"10001"})
        self.assertEqual(len(p["current_checkouts"]),2)
        self.assertEqual(len(p["overdues"]),1)
        self.assertEqual(p["balance"],"2.50")
        raw=json.dumps(p)
        for secret in ("10001","Casey","PRIVATE-","email","address","birth","phone","notes","history"):
            self.assertNotIn(secret,raw)
    @with_mock_client
    async def test_report(self):
        rows=await self.call("run_approved_report",{"report_id":101,"parameters":{"branch":"Willow Creek Library"}})
        self.assertEqual(rows,[{"branch":"Willow Creek Library","count":12}])
        denied=await self.client.call_tool("run_approved_report",{"report_id":102,"parameters":{}})
        self.assertTrue(denied.is_error)
        injection=await self.client.call_tool("run_approved_report",{"report_id":101,"parameters":{"sql":"SELECT *"}})
        self.assertTrue(injection.is_error)
    @with_mock_client
    async def test_series_exact_pagination_and_volume(self):
        first=await self.call("list_series",{"series_title":"Woodland Tales","limit":2,"source":"catalog"})
        self.assertEqual([r["biblio_id"] for r in first["records"]],[1,2])
        self.assertEqual([r["catalogued_volume"] for r in first["records"]],[1,2])
        self.assertTrue(first["has_more"])
        self.assertEqual(first["next_page"],2)
        later=await self.call("list_series",{"series_title":"Woodland Tales","limit":2,"page":2,"source":"catalog"})
        self.assertEqual([r["biblio_id"] for r in later["records"]],[3])
        self.assertIsNone(later["records"][0]["catalogued_volume"])
        self.assertFalse(later["has_more"])
        self.assertEqual(later["next_page"],None)
        self.assertIn("Catalog records only",later["coverage"])
        status=await self.call("check_availability",{"biblio_id":3,"branch":"Pine Hollow Library"})
        self.assertEqual(status[0]["status"],"Appears available")

    @with_mock_client
    async def test_series_contains_and_empty(self):
        rows=await self.call("list_series",{"series_title":"Woodland Tales","match":"contains","source":"catalog"})
        self.assertEqual([r["biblio_id"] for r in rows["records"]],[1,2,3,4])
        result=await self.call("list_series",{"series_title":"Missing fictional series"})
        self.assertEqual(result["records"],[])
        self.assertFalse(result["has_more"])
        invalid=await self.client.call_tool("list_series",{"series_title":"Woodland Tales","match":"raw","source":"catalog"})
        self.assertTrue(invalid.is_error)

    @with_mock_client
    async def test_series_authority_without_local_metadata(self):
        result=await self.call("list_series",{"series_title":"The Lantern Bay Mysteries","author":"Avery Reed","source":"authority","limit":2})
        self.assertEqual([r["ordinal"] for r in result["records"]],["1","2"])
        self.assertEqual([r["match_status"] for r in result["records"]],["matched","matched"])
        self.assertEqual([r["catalog_records"][0]["biblio_id"] for r in result["records"]],[5,6])
        self.assertTrue(result["has_more"])
        next_page=await self.call("list_series",{"series_title":"The Lantern Bay Mysteries","author":"Avery Reed","source":"authority","limit":2,"page":2})
        self.assertEqual(next_page["records"][0]["match_status"],"not_found")
        self.assertEqual(next_page["records"][0]["catalog_records"],[])
        self.assertFalse(next_page["has_more"])

    @with_mock_client
    async def test_structured_report_builder_and_run(self):
        args={"metric":"circulation","grouping":"month","start":"2027-01-01","end":"2027-02-01","branch":"Willow Creek Library"}
        draft=await self.call("draft_circulation_report",args)
        self.assertEqual(draft["status"],"draft_only")
        self.assertIn("FROM statistics s",draft["sql_draft"])
        self.assertIn("<<Start date|date>>",draft["sql_draft"])
        result=await self.call("circulation_report",args)
        self.assertEqual(result["report_id"],102)
        self.assertEqual(result["rows"][0]["total_count"],140)
        title=await self.call("circulation_report",args|{"metric":"checkouts","grouping":"title"})
        self.assertEqual(title["report_id"],103)
        self.assertEqual(title["rows"][0]["title"],"The Library Lantern")
        group=await self.call("circulation_report",args|{"grouping":"item_type"})
        self.assertEqual(group["rows"][0]["item_type"],"Books")

    @with_mock_client
    async def test_period_comparison(self):
        args={"metric":"checkout_vs_renewal","grouping":"total","start":"2027-01-01","end":"2027-02-01",
              "comparison_start":"2026-12-01","comparison_end":"2027-01-01","branch":"Willow Creek Library"}
        result=await self.call("compare_circulation",args)
        self.assertEqual(result["difference_period_minus_comparison"]["checkout_count"],30)
        self.assertEqual(result["difference_period_minus_comparison"]["renewal_count"],0)
        invalid=await self.client.call_tool("circulation_report",{"metric":"SELECT * FROM borrowers","grouping":"total","start":"2027-01-01","end":"2027-02-01","branch":"Willow Creek Library"})
        self.assertTrue(invalid.is_error)

    @with_mock_client
    async def test_invalid(self):
        for n,a in [("check_renewal",{"checkout_id":0}),("search_catalog",{"query":"x","limit":500}),("patron_overview",{"card_number":"no such card"})]:
            r=await self.client.call_tool(n,a);self.assertTrue(r.is_error)

class SeriesQueryTests(unittest.IsolatedAsyncioTestCase):
    async def test_exact_upstream_query_and_no_n_plus_one(self):
        from server import StaffService,create_server
        calls=[]
        fixture=transport()
        def wrapped(request):
            if request.method=="GET":
                calls.append((request.url.path,json.loads(request.url.params["q"]),request.url.params["_page"],request.url.params["_per_page"]))
            return fixture.handle_request(request)
        api=KohaClient(ORIGIN,CLIENT_ID,CLIENT_SECRET,httpx.MockTransport(wrapped))
        async with Client(create_server(StaffService(api,None))) as client:
            result=await client.call_tool("list_series",{"series_title":"Woodland Tales","limit":2,"source":"catalog"})
            self.assertFalse(result.is_error)
        self.assertEqual(calls,[("/api/v1/biblios",{"series_title":"Woodland Tales"},"1","2"),
                                ("/api/v1/biblios",{"series_title":"Woodland Tales"},"2","2")])

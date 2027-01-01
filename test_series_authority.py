import unittest
from pathlib import Path
import httpx
from series_authority import SeriesAuthority, SEARCH_URL, QUERY_URL, _query

FIXTURE = Path(__file__).with_name("series-authority.demo.json")
AGENT = "MarginNotesSeries/1.0 (https://example.invalid/operator)"

def row(series="Q12", work="Q13", title="Published Book", author="Public Author", ordinal="2", isbn="9780306406157"):
    return {k:{"value":v} for k,v in {
        "series": "http://www.wikidata.org/entity/" + series,
        "seriesLabel":"Public Series",
        "work":"http://www.wikidata.org/entity/" + work,
        "workLabel":title,"authorLabel":author,"ordinal":ordinal,"isbn13":isbn}.items()}

class Tests(unittest.IsolatedAsyncioTestCase):
    async def test_demo_and_limit(self):
        authority=SeriesAuthority(FIXTURE)
        r=await authority.lookup("Lantern Bay Mysteries","Avery Reed")
        self.assertEqual(r["status"],"found")
        self.assertEqual(r["coverage"],"demo_only")
        self.assertEqual([m["ordinal"] for m in r["members"]],["1","2","3"])
        self.assertEqual(r["members"][2]["title"],"The Lighthouse Cipher")
        self.assertIsNone(r["members"][0]["isbn"])
        self.assertTrue((await authority.lookup("Woodland Tales",limit=1))["truncated"])

    async def test_local_only(self):
        r=await SeriesAuthority(FIXTURE).lookup("Unknown")
        self.assertEqual(r["status"],"unsupported")

    async def test_invalid_inputs(self):
        a=SeriesAuthority()
        self.assertEqual((await a.lookup("x"*201))["status"],"unsupported")
        self.assertEqual((await a.lookup("Title",limit=101))["status"],"unsupported")
        self.assertEqual((await a.lookup("Title",limit=True))["status"],"unsupported")

    async def test_remote(self):
        calls=[]
        async def mock(req):
            calls.append(req)
            self.assertEqual(req.method,"GET")
            self.assertEqual(req.headers["user-agent"],AGENT)
            if req.url.host=="www.wikidata.org":
                self.assertEqual(req.url.params["search"],"Public Series")
                self.assertEqual(req.url.params["action"],"wbsearchentities")
                return httpx.Response(200,json={"search":[{"id":"Q12","label":"Public Series"},
                                                           {"id":"Q12 } DROP ALL","label":"Public Series"}]})
            self.assertEqual(req.url.host,"query.wikidata.org")
            self.assertIn("VALUES ?series { wd:Q12 }",req.url.params["query"])
            self.assertNotIn("DROP ALL",req.url.params["query"])
            return httpx.Response(200,json={"results":{"bindings":[row(),row(),row(work="Q14",title="Next Book",ordinal="3",isbn="invalid")]}})
        a=SeriesAuthority(allow_remote=True,user_agent=AGENT,transport=httpx.MockTransport(mock))
        r=await a.lookup("Public Series","Public Author")
        self.assertEqual(r["coverage"],"incomplete")
        self.assertEqual(len(r["members"]),2)
        self.assertEqual(r["members"][0]["isbn"],"9780306406157")
        self.assertIsNone(r["members"][1]["isbn"])
        self.assertEqual(len(calls),2)

    async def test_redirect_and_sanitized_error(self):
        requests=[]
        async def mock(req):
            requests.append(req)
            return httpx.Response(302,headers={"Location":"https://evil.example/private"},text="SECRET")
        a=SeriesAuthority(allow_remote=True,user_agent=AGENT,transport=httpx.MockTransport(mock))
        r=await a.lookup("Public Series")
        self.assertEqual(r["status"],"unavailable")
        self.assertNotIn("SECRET",str(r))
        self.assertEqual(len(requests),1)

    async def test_ambiguous(self):
        async def mock(req):
            if req.url.host=="www.wikidata.org":
                return httpx.Response(200,json={"search":[{"label":"Public Series","id":"Q12"},{"label":"Public Series","id":"Q34"}]})
            return httpx.Response(200,json={"results":{"bindings":[row(),row(series="Q34",work="Q35")]}})
        a=SeriesAuthority(allow_remote=True,user_agent=AGENT,transport=httpx.MockTransport(mock))
        r=await a.lookup("Public Series")
        self.assertEqual(r["status"],"ambiguous")
        self.assertEqual(r["members"],[])

    async def test_not_found(self):
        async def mock(req):
            return httpx.Response(200,json={"search":[]})
        a=SeriesAuthority(allow_remote=True,user_agent=AGENT,transport=httpx.MockTransport(mock))
        self.assertEqual((await a.lookup("Unknown"))["status"],"not_found")

    def test_remote_contact_required(self):
        with self.assertRaises(ValueError):
            SeriesAuthority(allow_remote=True)
        with self.assertRaises(ValueError):
            _query(["Q12 } DROP ALL"])

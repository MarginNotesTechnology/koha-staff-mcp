import unittest
from series_match import record_match, match_series_member
from server import query_params,like,biblio

class IdentityTests(unittest.TestCase):
    def test_exact_title_and_author(self):
        member={"title":"The Library Lantern","author":"Alex Example"}
        self.assertTrue(record_match(member,{"title":"The Library Lantern /","author":"Example, Alex"}))
        self.assertFalse(record_match(member,{"title":"The Library Lantern II","author":"Alex Example"}))
        self.assertFalse(record_match(member,{"title":"The Library Lantern","author":"Different Author"}))
    def test_isbn_requires_title(self):
        member={"title":"The Library Lantern","authors":["Alex Example"],"isbns":["9780000000002"]}
        self.assertTrue(record_match(member,{"title":"The Library Lantern","isbn":"978-0-000000-00-2"}))
        self.assertFalse(record_match(member,{"title":"Different Title","isbn":"9780000000002"}))
        self.assertFalse(record_match(member,{"title":"The Library Lantern","author":"Wrong Person","isbn":"9780000000002"}))

class MatchTests(unittest.IsolatedAsyncioTestCase):
    async def test_unknown_and_ambiguous(self):
        class Fake:
            def __init__(self,rows): self.rows=rows
            async def get(self,path,params):
                self.params=params
                return self.rows
        member={"title":"The Owl at Dawn","author":"Alex Example"}
        notfound=await match_series_member(Fake([]),member,query_params,like,biblio)
        self.assertEqual(notfound["match_status"],"not_found")
        ambiguous=await match_series_member(Fake([{"title":"The Owl at Dawn","author":"Unknown Author"}]),member,query_params,like,biblio)
        self.assertEqual(ambiguous["match_status"],"ambiguous_unverified")
        editions=await match_series_member(Fake([{"biblio_id":1,"title":"The Owl at Dawn","author":"Alex Example"},{"biblio_id":2,"title":"The Owl at Dawn","author":"Alex Example"}]),member,query_params,like,biblio)
        self.assertEqual(editions["match_status"],"multiple_matching_editions")
    async def test_truncation_never_claims_not_found(self):
        class Fake:
            async def get(self,path,params):return [{"title":"The Owl at Dawn","author":"Other"}]*20
        result=await match_series_member(Fake(),{"title":"The Owl at Dawn","author":"Alex Example"},query_params,like,biblio)
        self.assertEqual(result["match_status"],"incomplete_catalog_search")
        self.assertTrue(result["matches_truncated"])

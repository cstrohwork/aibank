import unittest
from npx_browser_response import exact_search_response

class BrowserResponseContract(unittest.TestCase):
    origin="http://127.0.0.1:8000"
    def test_exact_nvidia_search_rejects_prior_async_lookup(self):
        base=self.origin+"/api/npx/v1/search?"
        prior=base+"kind=investor&q=NVIDIA&limit=20"
        target=base+"q=NVIDIA&limit=20&kind=security"
        # Old broad predicate selects the earlier investor response.
        self.assertEqual(next(x for x in (prior,target) if "/api/npx/v1/search?" in x),prior)
        self.assertEqual(next(x for x in (prior,target) if exact_search_response(x,self.origin,"security","NVIDIA")),target)
        for url in (base+"kind=topic&q=NVIDIA&limit=20",base+"kind=security&q=NVDA&limit=20",base+"kind=security&q=NVIDIA&q=NVDA&limit=20",
                    base+"kind=security&q=NVIDIA&limit=21",base+"kind=security&q=NVIDIA&limit=20&extra=x",
                    "http://other.example/api/npx/v1/search?kind=security&q=NVIDIA&limit=20",
                    self.origin+"/api/npx/v1/search-more?kind=security&q=NVIDIA&limit=20"):
            self.assertFalse(exact_search_response(url,self.origin,"security","NVIDIA"),url)
        self.assertFalse(exact_search_response(target,self.origin,"security","NVIDIA",method="POST"))
    def test_url_encoded_literal(self):
        self.assertTrue(exact_search_response(self.origin+"/api/npx/v1/search?kind=security&q=Keurig+Dr+Pepper&limit=20",self.origin,"security","Keurig Dr Pepper"))

if __name__=="__main__":unittest.main()

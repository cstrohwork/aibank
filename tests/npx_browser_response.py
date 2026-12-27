"""Exact response predicates for asynchronous browser acceptance checks."""
from urllib.parse import urlsplit, parse_qs

def exact_search_response(url, origin, kind, query, limit=20, method="GET"):
    """Reject other entity lookups, origins, duplicate params and partial paths."""
    u=urlsplit(url);o=urlsplit(origin)
    return (method=="GET" and (u.scheme,u.netloc)==(o.scheme,o.netloc)
            and u.path=="/api/npx/v1/search" and not u.fragment
            and parse_qs(u.query,keep_blank_values=True)=={
                "kind":[kind],"q":[query],"limit":[str(limit)]})

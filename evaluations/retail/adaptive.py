"""Bounded merchant navigation and estimates from observed cards only."""

import re
from hashlib import sha256
from urllib.parse import parse_qs, urlencode, urljoin, urlsplit

from . import souschef
from .waitrose import ERRORS, MAX_PAGES, MAX_SEARCHES, failure, pence

CARD_LIMIT = 18


def words(text):
    return set(re.findall(r"[a-z]{3,}", text.lower()))


class Navigation(souschef.Cards):
    """Derive possible next requests from merchant links, never a model-supplied URL."""

    def __init__(self, brief, term, path, page):
        super().__init__(collection=path != "/search")
        self.path, self.term, self.page = path, term, page
        self.keywords = words(brief.product)
        self.shelves = {}
        self.has_next = False
        self.canonical = []

    def handle_starttag(self, tag, attrs):
        super().handle_starttag(tag, attrs)
        if tag not in ("a", "link"):
            return
        a = dict(attrs)
        href = a.get("href")
        if not href:
            return
        url = urljoin(souschef.SITE, href)
        if tag == "link" and a.get("rel") == "canonical":
            self.canonical.append(url)
        u = urlsplit(url)
        if u.scheme != "https" or u.netloc != "www.souschef.co.uk" or u.fragment:
            return
        if tag == "a" and not u.query and re.fullmatch(r"/collections/[a-z0-9-]{1,80}", u.path):
            slug = u.path.split("/")[-1]
            overlap = len(words(slug) & self.keywords)
            if overlap:
                self.shelves[u.path] = overlap
        if u.path == self.path:
            expected = {"page": [str(self.page + 1)]}
            if not self.collection:
                expected["q"] = [self.term]
            if parse_qs(u.query, keep_blank_values=True) == expected:
                self.has_next = True

    def read(self, html, url):
        if self.collection:
            self.feed(html)
            if self.canonical != [url] or not self.rows:
                raise ValueError("Unexpected collection")
        else:
            souschef.listings(html, self.term, cards=self)
        return dict(list(self.rows.items())[:CARD_LIMIT])


def estimate(events, pages, checks):
    """Describe the visible sample. No independence or random-rank assumption."""
    seen = {sku for event in events for sku in event["ids"]}
    pool = {sku for event in events for sku in event.get("candidates", [])}
    inspected = {sku for sku, page in pages.items() if page.get("digest")}
    supported = {sku for sku in inspected if not checks[sku]}
    unresolved = (pool - inspected) | {
        sku
        for sku in pool & inspected
        if pages[sku]["issues"] and pages[sku]["stock"] != "OutOfStock"
    }
    return {
        "distinct": len(seen),
        "screened_in": len(pool),
        "checked": len(pool & inspected),
        "inspection_fraction": len(pool & inspected) / len(pool) if pool else None,
        "unresolved": sorted(unresolved),
        "supported": sorted(supported),
        "withheld": sum(e.get("withheld", 0) for e in events),
        "failed": sum("error" in e for e in events),
        "market_recall": None,
    }


class Session(souschef.Session):
    adaptive = True

    def __init__(self, brief, **readers):
        super().__init__(**readers)
        self.brief = brief
        self.routes = {}
        self.visited = set()

    def _offer(self, term, path, page):
        route = (term, path, page)
        if route not in self.visited and route not in self.routes.values():
            self.routes[f"route-{len(self.routes) + 1}"] = route

    def _request(self, query):
        if query.startswith("route-"):
            term, path, page = self.routes[query]
        else:
            term, path, page = query.strip().casefold(), "/search", 1
        route = (term, path, page)
        if route in self.visited:
            raise ValueError("Duplicate")
        if path == "/search":
            url = souschef.search_url(term)
            if page > 1:
                url = souschef.SITE + "/search?" + urlencode({"page": page, "q": term})
        else:
            url = souschef.SITE + path + (f"?page={page}" if page > 1 else "")
        self.visited.add(route)
        return Navigation(self.brief, term, path, page), url

    def _plausible(self, row):
        return (not row["size"] or row["size"] == f"{self.brief.grams}g") and pence(
            row["price"][1:]
        ) <= self.brief.ceiling_pence

    def search_products(self, query: str) -> dict:
        """Read one page using short plain terms or an offered route code. Each page costs one search."""
        if len(self.searches) >= MAX_SEARCHES:
            return {"error": "Search limit reached"}
        event = {"query": query[:60], "ids": []}
        self.searches.append(event)
        try:
            nav, url = self._request(query)
        except (KeyError, ValueError):
            event["error"] = "Use a new search term or an offered route code"
            return event
        event.update(source=nav.path, page=nav.page, term=nav.term)
        try:
            html = self.search_reader(url)
            rows = nav.read(html, url)
            event["digest"] = sha256(html.encode()).hexdigest()
            self._remember(nav)
            for path in sorted(nav.shelves, key=lambda p: -nav.shelves[p])[:4]:
                self._offer("", path, 1)
            if nav.has_next:
                self._offer(nav.term, nav.path, nav.page + 1)
            return self._merge(event, rows, len(nav.rows) - len(rows))
        except ERRORS as exc:
            event["error"] = failure(exc)
            return event

    def _remember(self, nav):
        """Baseline discards cards outside the first batch."""

    def _merge(self, event, rows, withheld):
        if any(self.hits.get(k, v) != v for k, v in rows.items()):
            raise ValueError("Inconsistent search cards")
        plausible = [k for k in rows if self._plausible(rows[k])]
        fresh = [k for k in rows if k not in self.hits]
        new = [k for k in plausible if k not in self.hits]
        self.hits.update(rows)
        routes = {
            k: {"source": term or path.split("/")[-1], "page": page}
            for k, (term, path, page) in self.routes.items()
            if (term, path, page) not in self.visited
        }
        event.update(
            ids=list(rows),
            candidates=plausible,
            added=len(fresh),
            overlap=len(rows) - len(fresh),
            new_candidates=len(new),
            withheld=withheld,
            routes=routes,
        )
        return {
            "results": [
                {key: v for key, v in rows[k].items() if key not in ("url", "variant")}
                for k in fresh
            ],
            "new_candidates": new,
            "unread_candidates": [
                k for k, v in self.hits.items() if k not in self.pages and self._plausible(v)
            ],
            "overlap": event["overlap"],
            "withheld": event["withheld"],
            "routes": routes,
            "remaining_searches": MAX_SEARCHES - len(self.searches),
            "remaining_reads": MAX_PAGES - len(self.pages),
        }

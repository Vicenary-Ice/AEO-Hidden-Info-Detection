"""One local server that stands in for every live service the research command uses.

Requests arrive here because the research client rewrites every URL's origin to
AEO_ENDPOINT_OVERRIDE and sends the real host in X-Original-Host. Routes follow
each service's documented or observed response shape:

  company sites      northwind.test, brightlane.test, cobaltmetrics.test (HTML)
  autocomplete       Google (/complete/search), Bing (/osjson.aspx), DuckDuckGo (/ac/)
  Reddit             /search.json and thread .json
  Hacker News        /api/v1/search (Algolia)
  Stack Exchange     /2.3/search/advanced
  Google News        /rss/search
  Wikipedia          /w/api.php
  Firecrawl          POST /v2/search, POST /v2/scrape (served on the same port)
  Model APIs         POST /v1/responses, /v1/messages, /v1beta/models/*, /chat/completions

Planted facts the tests look for: the company's pricing page says $49 per month,
its FAQ says setup takes under an hour, autocomplete completes "northwind vs"
with an unlisted rival (Tallyhouse), Wikipedia has a same-named town, and
cobaltmetrics.test disallows /pricing in robots.txt.
"""

from __future__ import annotations

import json
import sys
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, urlparse

SITES = {
    "northwind.test": {
        "/robots.txt": "User-agent: *\nAllow: /\nSitemap: https://northwind.test/sitemap.xml\n",
        "/sitemap.xml": """<?xml version="1.0"?><urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">
<url><loc>https://northwind.test/</loc></url><url><loc>https://northwind.test/pricing</loc></url>
<url><loc>https://northwind.test/faq</loc></url><url><loc>https://northwind.test/about</loc></url>
<url><loc>https://northwind.test/blog/tracking-plans</loc></url></urlset>""",
        "/": """<html><head><title>Northwind | Product analytics platform for startups</title>
<meta name="description" content="Northwind is a product analytics platform for startups that want answers without a data team."></head>
<body><nav><a href="/pricing">Pricing</a><a href="/faq">FAQ</a><a href="/about">About</a></nav>
<h1>Product analytics for startups</h1><p>Northwind is a product analytics platform. Track product usage, funnels and retention in one dashboard without writing SQL.</p>
<h2>Why teams switch from spreadsheets</h2><p>Over 1,200 companies use Northwind to understand how customers use their software every day.</p></body></html>""",
        "/pricing": """<html><head><title>Pricing | Northwind</title></head><body><h1>Northwind pricing</h1>
<p>The Starter plan costs $49 per month for up to one million events, with unlimited dashboards and seats.</p>
<h2>How much does product analytics cost?</h2><p>Most startups spend $49 to $299 per month on product analytics in their first year of growth.</p>
<h3>Is there a free trial?</h3><p>Yes, every plan starts with a 14 day free trial and no card is needed to begin.</p></body></html>""",
        "/faq": """<html><head><title>FAQ | Northwind</title></head><body><h1>Frequently asked questions</h1>
<details><summary>How long does setup take?</summary><p>Setup takes under an hour for most teams using our JavaScript snippet and tracking plan template.</p></details>
<details><summary>Is my product analytics data secure?</summary><p>Northwind is SOC 2 Type II audited and stores data in the EU or US region you choose.</p></details>
<details><summary>Can I export my data?</summary><p>You can export raw events to your warehouse at any time on every paid plan we offer.</p></details></body></html>""",
        "/about": """<html><head><title>About | Northwind</title></head><body><h1>About Northwind</h1>
<p>Northwind was founded in 2021 by two product managers who were tired of waiting on SQL queries.</p></body></html>""",
        "/blog/tracking-plans": """<html><head><title>What is a tracking plan?</title></head><body><h1>What is a tracking plan and why does product analytics need one?</h1>
<p>A tracking plan lists the events and properties you collect, so product analytics numbers mean the same thing to everyone.</p></body></html>""",
    },
    "brightlane.test": {
        "/robots.txt": "User-agent: *\nAllow: /\n",
        "/": """<html><head><title>Brightlane analytics</title></head><body><h1>Brightlane</h1>
<a href="/pricing">Pricing</a><a href="/faq">FAQ</a><p>Brightlane is a product analytics tool for growth teams that need dashboards fast.</p></body></html>""",
        "/pricing": """<html><head><title>Brightlane pricing</title></head><body><h1>Pricing</h1>
<h2>What happens when I go over my event limit?</h2><p>Brightlane bills $0.10 per thousand events above the plan limit on the Growth plan.</p></body></html>""",
        "/faq": """<html><head><title>Brightlane FAQ</title></head><body><h2>Do I need a data engineer to use product analytics?</h2>
<p>No. Brightlane connects to your app with one snippet and starts tracking product usage in minutes.</p></body></html>""",
    },
    "cobaltmetrics.test": {
        "/robots.txt": "User-agent: *\nDisallow: /pricing\n",
        "/": """<html><head><title>Cobalt Metrics</title></head><body><h1>Cobalt Metrics</h1><a href="/pricing">Pricing</a>
<p>Cobalt Metrics offers product analytics with built-in session replay for software teams.</p></body></html>""",
        "/pricing": "<html><body><h1>SHOULD NOT BE FETCHED (robots.txt disallows it)</h1></body></html>",
    },
}

SUGGEST = {
    "product analytics platforms": ["product analytics platforms comparison", "product analytics platforms for startups", "product analytics platforms open source"],
    "best product analytics platforms": ["best product analytics platforms 2026", "best product analytics platforms for startups", "best product analytics platforms free"],
    "product analytics platforms for startup": ["product analytics platforms for startups free"],
    "tracking product usage": ["tracking product usage metrics", "tracking product usage without engineers", "tracking product usage in saas"],
    "tracking product usage cost": ["tracking product usage cost per event", "how much does tracking product usage cost"],
    "northwind": ["northwind pricing", "northwind vs brightlane", "northwind analytics reviews", "northwind traders"],
    "northwind vs": ["northwind vs brightlane", "northwind vs tallyhouse", "northwind vs cobalt metrics"],
    "northwind pricing": ["northwind pricing per event", "is northwind free"],
    "northwind reviews": ["northwind reviews reddit", "is northwind legit"],
    "northwind alternatives": ["northwind alternatives open source", "cheaper northwind alternatives"],
    "brightlane vs": ["brightlane vs northwind", "brightlane vs cobalt metrics"],
    "brightlane alternatives": ["brightlane alternatives for startups"],
    "how product analytics platform": ["how do product analytics platforms work", "how to choose a product analytics platform"],
    "what product analytics platform": ["what is the best product analytics platform for a startup", "what does a product analytics platform do"],
    "should product analytics platform": ["should startups pay for a product analytics platform"],
    "is tracking product usage": ["is tracking product usage legal under gdpr"],
    "cost of tracking product usage": ["cost of tracking product usage at scale"],
}

REDDIT = {
    "data": {"children": [
        {"data": {"title": "Which product analytics tool should a seed-stage startup use?", "selftext": "We are 6 people. Is it worth paying for product analytics or should we build our own dashboards? Brightlane pricing jumped once we passed 1M events.", "permalink": "/r/startups/comments/abc1/which_product_analytics/", "subreddit": "startups", "num_comments": 42}},
        {"data": {"title": "Anyone moved from Brightlane to something cheaper?", "selftext": "The tracking plan was the hardest part, not the tool itself.", "permalink": "/r/analytics/comments/abc2/brightlane/", "subreddit": "analytics", "num_comments": 17}},
        {"data": {"title": "Can I just use ChatGPT to analyse our product usage data?", "selftext": "", "permalink": "/r/ProductManagement/comments/abc3/chatgpt/", "subreddit": "ProductManagement", "num_comments": 9}},
    ]}
}
THREAD = [{"data": {"children": []}}, {"data": {"children": [
    {"data": {"body": "Honestly the tracking plan matters more than the product analytics tool. Setup took us two weeks because of the tracking plan."}},
    {"data": {"body": "How do you handle event limits without blowing the budget? We hit the limit every month."}},
]}}]


class H(BaseHTTPRequestHandler):
    def log_message(self, *a):
        pass

    def _send(self, code, body, ctype="application/json"):
        data = body.encode() if isinstance(body, str) else body
        self.send_response(code)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def do_GET(self):
        u = urlparse(self.path)
        q = {k: v[0] for k, v in parse_qs(u.query).items()}
        host = self.headers.get("X-Original-Host", "")
        if host in SITES:
            page = SITES[host].get(u.path.rstrip("/") or "/") or SITES[host].get(u.path)
            if page is None:
                return self._send(404, "<h1>Not found</h1>", "text/html")
            ctype = "text/plain" if u.path.endswith(".txt") else "application/xml" if u.path.endswith(".xml") else "text/html"
            return self._send(200, page, ctype)
        if u.path == "/complete/search":
            seed = q.get("q", "")
            return self._send(200, json.dumps([seed, SUGGEST.get(seed.lower(), [])]))
        if u.path == "/osjson.aspx":
            seed = q.get("query", "")
            return self._send(200, json.dumps([seed, SUGGEST.get(seed.lower(), [])[:2]]))
        if u.path == "/ac/":
            seed = q.get("q", "")
            return self._send(200, json.dumps([seed, SUGGEST.get(seed.lower(), [])[1:3]]))
        if u.path == "/search.json":
            return self._send(200, json.dumps(REDDIT))
        if u.path.startswith("/r/") and u.path.endswith(".json"):
            return self._send(200, json.dumps(THREAD))
        if u.path == "/api/v1/search":
            return self._send(200, json.dumps({"hits": [
                {"title": "Ask HN: What product analytics do you use at an early-stage startup?", "story_text": "", "objectID": "1"},
                {"title": "Show HN: An open source product analytics platform", "story_text": "", "objectID": "2"}]}))
        if u.path == "/2.3/search/advanced":
            return self._send(200, json.dumps({"items": []}))
        if u.path == "/rss/search":
            subj = q.get("q", "").strip('"')
            items = "".join(
                f"<item><title>{subj} raises Series A for product analytics</title><link>https://news.example/{i}</link>"
                f"<pubDate>Mon, 0{i} Nov 2026 10:00:00 GMT</pubDate><source url=\"https://techcrunch.com\">TechCrunch</source></item>"
                for i in range(1, 3))
            return self._send(200, f"<?xml version=\"1.0\"?><rss><channel>{items}</channel></rss>", "application/rss+xml")
        if u.path == "/w/api.php":
            return self._send(200, json.dumps({"query": {"search": [
                {"title": "Northwind, Wisconsin", "snippet": "a town in the United States"},
                {"title": "Northwind Traders", "snippet": "a sample database from Microsoft"}]}}))
        if u.path == "/robots.txt":
            return self._send(404, "")
        return self._send(404, json.dumps({"error": f"no route {u.path}"}))

    def do_POST(self):
        u = urlparse(self.path)
        body = json.loads(self.rfile.read(int(self.headers.get("Content-Length", 0)) or 0) or b"{}")
        if u.path == "/v2/search":
            query = body.get("query", "")
            dom = query.split("site:", 1)[1].split()[0] if "site:" in query else "listicle.example"
            rows = [] if ('"Northwind"' in query and dom != "g2.com") else [
                {"url": f"https://www.{dom}/category/product-analytics", "title": f"Product analytics on {dom}", "description": "Compare tools"}]
            return self._send(200, json.dumps({"success": True, "data": {"web": rows}}))
        if u.path == "/v2/scrape":
            return self._send(200, json.dumps({"success": True, "data": {
                "markdown": "# Best product analytics tools for startups\n\n## Which product analytics tool is easiest to set up?\n\n"
                            "Brightlane and Northwind both offer a snippet install. Cobalt Metrics adds session replay for teams that need it.\n\n"
                            "- Is product analytics worth it before product-market fit?",
                "metadata": {"title": "Best product analytics tools", "sourceURL": body.get("url"), "statusCode": 200}}}))
        prompt = json.dumps(body)
        if u.path == "/v1/responses":
            return self._send(200, json.dumps({"model": body.get("model"), "output": [
                {"type": "web_search_call", "action": {"type": "search", "query": "best product analytics for startups 2026"}},
                {"type": "message", "content": [{"type": "output_text", "text": "Northwind and Brightlane are common picks. Northwind costs $49 per month.",
                 "annotations": [{"type": "url_citation", "url": "https://northwind.test/pricing", "title": "Pricing"},
                                 {"type": "url_citation", "url": "https://www.g2.com/categories/product-analytics", "title": "G2"}]}]}]}))
        if u.path == "/v1/messages":
            if self.headers.get("anthropic-version") != "2023-06-01":
                return self._send(400, json.dumps({"error": "missing anthropic-version"}))
            return self._send(200, json.dumps({"model": body.get("model"), "content": [
                {"type": "server_tool_use", "name": "web_search", "input": {"query": "product analytics tools comparison"}},
                {"type": "web_search_tool_result", "content": []},
                {"type": "text", "text": "Brightlane is popular with growth teams.",
                 "citations": [{"type": "web_search_result_location", "url": "https://brightlane.test/", "title": "Brightlane", "cited_text": "x"}]}]}))
        if u.path.startswith("/v1beta/models/"):
            return self._send(200, json.dumps({"candidates": [{"content": {"parts": [{"text": "Options include Cobalt Metrics and Northwind."}]},
                "groundingMetadata": {"webSearchQueries": ["product analytics startups"],
                                      "groundingChunks": [{"web": {"uri": "https://vertexaisearch.cloud.google.com/grounding-api-redirect/abc", "title": "reddit.com"}}]}}]}))
        if u.path == "/chat/completions":
            return self._send(200, json.dumps({"model": body.get("model"), "choices": [{"message": {"content": "Tallyhouse is cheaper [1]."}}],
                                                "search_results": [{"url": "https://www.reddit.com/r/startups/comments/abc1/", "title": "Reddit thread"}],
                                                "citations": ["https://www.reddit.com/r/startups/comments/abc1/"]}))
        return self._send(404, json.dumps({"error": f"no route {u.path}", "echo": prompt[:100]}))


def serve(port: int = 0) -> tuple[ThreadingHTTPServer, int]:
    srv = ThreadingHTTPServer(("127.0.0.1", port), H)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    return srv, srv.server_address[1]


if __name__ == "__main__":
    s, p = serve(int(sys.argv[1]) if len(sys.argv) > 1 else 8790)
    print(f"mock research services on http://127.0.0.1:{p}")
    threading.Event().wait()

"""Live collectors. Each returns captures; none needs an API key except Firecrawl.

Keyless sources
  site        the company's and competitors' own pages (sitemap, then priority pages)
  suggest     Google, Bing and DuckDuckGo autocomplete, seeded from the category,
              the job, the company and its competitors, expanded with question words
  reddit      Reddit search and the top threads' comments
  hn          Hacker News via the Algolia search API
  stackexchange  Stack Overflow questions (developer-tool industries only)
  news        Google News RSS: which outlets cover the company and rivals
  wiki        Wikipedia search, to catch other things with the same name

With FIRECRAWL_API_KEY
  firecrawl   site-restricted search of the industry's directories, review sites,
              press and forums, plus the "best X" pages that rank for the category;
              the top results are scraped into captures

Autocomplete endpoints are unofficial. They are called slowly, cached, and the run
carries on without any one of them.
"""

from __future__ import annotations

import re
import xml.etree.ElementTree as ET
from urllib.parse import quote_plus, urljoin, urlparse

from bs4 import BeautifulSoup

from .capture import Capture, capture_from_html, capture_from_markdown, clean, questions_in
from .net import Net
from .profiles import Company, load, reg_domain

PRIORITY = re.compile(
    r"/(pricing|prices?|plans?|faq|faqs|help|support|questions|about|company|how-it-works|"
    r"features?|product|services?|security|trust|compare|vs|alternatives?|customers?|reviews?)(/|$|\.)",
    re.I,
)
QWORDS = ["how", "what", "why", "is", "can", "should", "which", "are", "do", "best", "cost of"]


# -- own and competitor sites ---------------------------------------------------

def _sitemap_urls(net: Net, root: str, limit: int = 400) -> list[str]:
    out: list[str] = []
    todo = [root.rstrip("/") + "/sitemap.xml"]
    r = net.get(root.rstrip("/") + "/robots.txt")
    if r.ok:
        todo += [l.split(":", 1)[1].strip() for l in r.text.splitlines() if l.lower().startswith("sitemap:")]
    seen = set()
    while todo and len(out) < limit and len(seen) < 8:
        sm = todo.pop(0)
        if sm in seen:
            continue
        seen.add(sm)
        r = net.get(sm)
        if not r.ok or "<" not in r.text:
            continue
        try:
            tree = ET.fromstring(r.text.encode())
        except ET.ParseError:
            continue
        for loc in tree.iter():
            if loc.tag.endswith("loc") and loc.text:
                u = loc.text.strip()
                (todo if u.endswith(".xml") else out).append(u)
    return out[:limit]


def collect_site(net: Net, root: str, max_pages: int, label: str, src: str = "site") -> tuple[list[Capture], dict]:
    """Homepage, then the pages buyers ask about (pricing, FAQ, about, security...)."""
    root = root if root.startswith("http") else "https://" + root
    host = reg_domain(root)
    caps: list[Capture] = []
    home = net.page(root)
    info = {"root": root, "fetched": 0, "homepage_text": "", "meta_description": "", "title": ""}
    if not home.ok:
        return caps, info
    soup = BeautifulSoup(home.text, "lxml")
    md = soup.find("meta", attrs={"name": "description"})
    info["meta_description"] = clean(md.get("content", "")) if md else ""
    info["title"] = clean(soup.title.get_text()) if soup.title else ""
    info["homepage_text"] = clean(soup.get_text(" "))[:6000]
    c = capture_from_html(home.text, root, src, f"{label} homepage")
    caps.append(c)

    links = [urljoin(root, a.get("href", "")) for a in soup.find_all("a", href=True)]
    candidates = [u for u in links + _sitemap_urls(net, root) if reg_domain(u) == host]
    seen, picked = {root.rstrip("/")}, []
    for u in sorted(dict.fromkeys(candidates), key=lambda u: (0 if PRIORITY.search(urlparse(u).path) else 1, len(u))):
        u = u.split("#")[0].rstrip("/")
        if u in seen or re.search(r"\.(pdf|jpe?g|png|gif|svg|zip|mp4)$", u, re.I):
            continue
        seen.add(u)
        if PRIORITY.search(urlparse(u).path) or len(picked) < max_pages // 3:
            picked.append(u)
        if len(picked) >= max_pages - 1:
            break
    for u in picked:
        r = net.page(u)
        if r.ok and "html" in r.text[:2000].lower():
            caps.append(capture_from_html(r.text, u, src))
    info["fetched"] = len(caps)
    return caps, info


def guess_category(meta: str, title: str) -> str:
    """'Acme is an AI law firm for startups' -> 'AI law firm'. Best effort."""
    for text in (meta, title):
        m = re.search(r"\b(?:is|are|the)\s+(?:an?\s+|the\s+)?((?:[A-Za-z0-9-]+\s){0,4}?[A-Za-z-]+?)\s+"
                      r"(?:for|that|which|built|helping|to|you|where|with)\b", text or "")
        if m and 2 <= len(m.group(1)) <= 40 and not re.search(r"\b(best|only|first|leading|world)\b", m.group(1), re.I):
            return m.group(1).strip()
    return ""


# -- autocomplete ---------------------------------------------------------------

SUGGEST = {
    "google": ("https://suggestqueries.google.com/complete/search?client=firefox&hl={hl}&gl={gl}&q={q}",
               "https://www.google.com/search?q={q}"),
    "bing": ("https://api.bing.com/osjson.aspx?query={q}&market={hl}-{GL}",
             "https://www.bing.com/search?q={q}"),
    "duckduckgo": ("https://duckduckgo.com/ac/?q={q}&type=list", "https://duckduckgo.com/?q={q}"),
}


def seeds(co: Company, depth: str) -> tuple[list[str], list[str]]:
    """Base seeds go to every engine; expansions (question words) to Google only."""
    base = [co.cats, f"best {co.cats}", f"{co.cats} for {co.the_buyer}", co.the_job,
            f"{co.the_job} cost", f"{co.the_job} for {co.the_buyer}"]
    if co.region:
        base.append(f"{co.cat} {co.region}")
    base += [co.name, f"{co.name} vs", f"{co.name} pricing", f"{co.name} reviews", f"{co.name} alternatives"]
    for c in co.competitors[:4]:
        base += [f"{c.name} vs", f"{c.name} alternatives"]
    expand: list[str] = []
    if depth != "light":
        for s in [co.cat, co.the_job]:
            expand += [f"{w} {s}" for w in QWORDS]
        if depth == "deep":
            for s in [co.cats, co.name]:
                expand += [f"{s} {ch}" for ch in "abcdefghijklmnopqrstuvwxyz"]
    return list(dict.fromkeys(base)), list(dict.fromkeys(expand))


def _parse_suggest(text: str) -> list[str]:
    try:
        import json
        data = json.loads(text)
    except ValueError:
        return []
    if isinstance(data, list) and len(data) > 1 and isinstance(data[1], list):
        return [clean(x) for x in data[1] if isinstance(x, str)]
    if isinstance(data, list):  # DuckDuckGo's older shape: [{"phrase": ...}]
        return [clean(x.get("phrase", "")) for x in data if isinstance(x, dict)]
    return []


def collect_suggest(net: Net, co: Company, depth: str = "normal",
                    engines: tuple[str, ...] = ("google", "bing", "duckduckgo")) -> list[Capture]:
    base, expand = seeds(co, depth)
    caps = []
    for eng in engines:
        api, human = SUGGEST[eng]
        for seed in base + (expand if eng == "google" else []):
            q = quote_plus(seed)
            r = net.get(api.format(q=q, hl=co.language, gl=co.market, GL=co.market.upper()))
            if not r.ok:
                continue
            out = [s for s in _parse_suggest(r.text) if s.lower() != seed.lower()]
            if not out:
                continue
            cap = Capture(url=human.format(q=q), title=f"{eng.title()} autocomplete: {seed}", src="suggest",
                          meta={"engine": eng, "seed": seed})
            for rank, s in enumerate(out):
                cap.add("s", s, 2)
                cap.w[s] = round(1 / (1 + rank), 3)  # earlier suggestions are more common
            caps.append(cap)
    return caps


def suggested_competitors(caps: list[Capture], co: Company) -> list[str]:
    """Names that follow '<company> vs' in autocomplete."""
    found: dict[str, int] = {}
    pat = re.compile(r"^" + re.escape(co.name.lower()) + r"\s+(?:vs\.?|versus|or)\s+(.+)$")
    known = {c.name.lower() for c in co.competitors}
    for cap in caps:
        for s in cap.s:
            m = pat.match(s.lower())
            if m:
                name = re.sub(r"\s+(pricing|reviews?|alternatives?|reddit|\d{4})$", "", m.group(1)).strip()
                if 1 < len(name) < 40 and name not in known:
                    found[name] = found.get(name, 0) + 1
    return [n.title() if n.islower() else n for n, _ in sorted(found.items(), key=lambda x: -x[1])][:8]


# -- communities ----------------------------------------------------------------

def collect_reddit(net: Net, queries: list[str], threads: int = 3) -> list[Capture]:
    caps = []
    for q in queries:
        r = net.get(f"https://www.reddit.com/search.json?q={quote_plus(q)}&sort=relevance&t=year&limit=25")
        if not r.ok:
            continue
        try:
            posts = [c["data"] for c in r.json()["data"]["children"]]
        except (ValueError, KeyError, TypeError):
            continue
        cap = Capture(url=f"https://www.reddit.com/search/?q={quote_plus(q)}", title=f"Reddit search: {q}",
                      src="reddit", group="forum", meta={"query": q, "posts": len(posts)})
        for p in posts:
            title = p.get("title", "")
            cap.add("h", title, 6)
            if title.strip().endswith("?"):
                cap.add("q", title, 10)
            body = clean(p.get("selftext", ""))[:1500]
            for s in questions_in(body):
                cap.add("q", s, 10)
            if len(body) >= 40:
                cap.add("t", body[:390], 40, cap=200)
        caps.append(cap)
        top = sorted(posts, key=lambda p: -(p.get("num_comments") or 0))[:threads]
        for p in top:
            link = p.get("permalink", "")
            if not link:
                continue
            tr = net.get(f"https://www.reddit.com{link.rstrip('/')}.json?limit=40&sort=top")
            if not tr.ok:
                continue
            thread = Capture(url=f"https://www.reddit.com{link}", title=clean(p.get("title", "")),
                             src="reddit", group="forum", meta={"subreddit": p.get("subreddit", "")})
            thread.add("h", p.get("title", ""), 6)
            try:
                listing = tr.json()
                comments = listing[1]["data"]["children"] if isinstance(listing, list) and len(listing) > 1 else []
            except (ValueError, KeyError, TypeError):
                comments = []
            for cm in comments:
                body = clean((cm.get("data") or {}).get("body", ""))
                for s in questions_in(body):
                    thread.add("q", s, 10)
                if len(body) >= 40:
                    thread.add("t", body[:390], 40, cap=200)
            caps.append(thread)
    return caps


def collect_hn(net: Net, queries: list[str]) -> list[Capture]:
    caps = []
    for q in queries:
        r = net.get(f"https://hn.algolia.com/api/v1/search?query={quote_plus(q)}&tags=story&hitsPerPage=30")
        if not r.ok:
            continue
        try:
            hits = r.json().get("hits", [])
        except ValueError:
            continue
        cap = Capture(url=f"https://hn.algolia.com/?q={quote_plus(q)}", title=f"Hacker News: {q}",
                      src="hn", group="forum")
        for h in hits:
            cap.add("h", h.get("title", ""), 6)
            if (h.get("title") or "").strip().endswith("?"):
                cap.add("q", h["title"], 10)
            txt = clean(BeautifulSoup(h.get("story_text") or "", "lxml").get_text(" "))
            if len(txt) >= 40:
                cap.add("t", txt[:390], 40)
        if not cap.empty:
            caps.append(cap)
    return caps


def collect_stackexchange(net: Net, queries: list[str]) -> list[Capture]:
    caps = []
    for q in queries:
        r = net.get("https://api.stackexchange.com/2.3/search/advanced?order=desc&sort=relevance"
                    f"&q={quote_plus(q)}&site=stackoverflow&pagesize=30")
        if not r.ok:
            continue
        try:
            items = r.json().get("items", [])
        except ValueError:
            continue
        cap = Capture(url=f"https://stackoverflow.com/search?q={quote_plus(q)}", title=f"Stack Overflow: {q}",
                      src="stackexchange", group="forum")
        for it in items:
            t = BeautifulSoup(it.get("title", ""), "lxml").get_text()
            cap.add("h", t, 6)
            if t.strip().endswith("?") or re.match(r"(?i)^(how|what|why|which|is|can|should)\b", t):
                cap.add("q", t, 10)
        if not cap.empty:
            caps.append(cap)
    return caps


# -- press and names -------------------------------------------------------------

def collect_news(net: Net, names: list[str], co: Company) -> tuple[list[Capture], list[dict]]:
    caps, items = [], []
    gl = co.market.upper()
    for name in names:
        url = (f"https://news.google.com/rss/search?q={quote_plus(chr(34) + name + chr(34))}"
               f"&hl={co.language}-{gl}&gl={gl}&ceid={gl}:{co.language}")
        r = net.get(url)
        if not r.ok:
            continue
        try:
            root = ET.fromstring(r.text.encode())
        except ET.ParseError:
            continue
        cap = Capture(url=url.replace("/rss/search", "/search"), title=f"Google News: {name}", src="news",
                      group="press", meta={"subject": name})
        for it in root.iter("item"):
            title = clean(it.findtext("title", ""))
            src_el = it.find("source")
            outlet = clean(src_el.text) if src_el is not None and src_el.text else ""
            site = src_el.get("url", "") if src_el is not None else ""
            items.append({"subject": name, "title": title, "outlet": outlet, "outlet_url": site,
                          "date": clean(it.findtext("pubDate", "")), "link": clean(it.findtext("link", ""))})
            cap.add("t", title, 20)
        caps.append(cap)
    return caps, items


def collect_wiki(net: Net, co: Company) -> dict:
    """Other things called the same name: the root of 'answers about someone else'."""
    r = net.get("https://en.wikipedia.org/w/api.php?action=query&list=search&format=json&srlimit=10"
                f"&srsearch={quote_plus(co.name)}")
    if not r.ok:
        return {"checked": False, "same_name": []}
    try:
        hits = r.json()["query"]["search"]
    except (ValueError, KeyError):
        return {"checked": False, "same_name": []}
    name = co.name.lower()
    same = []
    for h in hits:
        title = h.get("title", "")
        snippet = clean(BeautifulSoup(h.get("snippet", ""), "lxml").get_text())
        if name in title.lower() and reg_domain(co.domain).split(".")[0] not in snippet.lower():
            same.append({"title": title, "snippet": snippet[:200]})
    return {"checked": True, "same_name": same}


# -- industry sources via Firecrawl ---------------------------------------------------

def firecrawl_search(fc, query: str, limit: int = 5) -> list[dict]:
    """Normalize v2 ({data: {web: [...]}}) and v1 ({data: [...]}) responses."""
    raw = fc._post_versioned("search", {"query": query, "limit": limit}, cache_key=f"search|{query}|{limit}")
    data = raw.get("data")
    rows = data.get("web", []) if isinstance(data, dict) else (data or [])
    return [{"url": r.get("url", ""), "title": r.get("title", ""), "description": r.get("description", "")}
            for r in rows if isinstance(r, dict) and r.get("url")]


def collect_industry(fc, co: Company, per_domain: int = 2, max_domains: int = 10,
                     verbose: bool = False) -> tuple[list[Capture], list[dict]]:
    prof = co.profile
    gen = load()["generic"]
    groups = {g: list(dict.fromkeys(prof["sources"].get(g, []) + (gen.get(g, []) if g in ("dir", "forum") else [])))
              for g in ("dir", "press", "forum", "market", "auth")}
    order = [(g, d) for g in ("dir", "forum", "press", "market", "auth") for d in groups[g] if d != "google.com"]
    caps, presence = [], []
    for group, dom in order[:max_domains]:
        try:
            named = firecrawl_search(fc, f'site:{dom} "{co.name}"', limit=3)
            topical = firecrawl_search(fc, f"site:{dom} {co.cats}", limit=3)
        except Exception as exc:  # one bad domain must not end the run
            if verbose:
                print(f"    firecrawl search failed for {dom}: {exc}")
            continue
        presence.append({"domain": dom, "group": group, "listed": bool(named),
                         "pages": [r["url"] for r in named][:3]})
        for row in (named + topical)[:per_domain]:
            try:
                page = fc.scrape(row["url"], formats=["markdown"])
            except Exception:
                continue
            cap = capture_from_markdown(page.get("markdown", ""), row["url"], "firecrawl", row["title"])
            cap.group = group
            if not cap.empty:
                caps.append(cap)
    # The pages that rank for the shortlist search are the ones models tend to read.
    try:
        for row in firecrawl_search(fc, f"best {co.cats} {co.the_buyer}".strip(), limit=5)[:4]:
            page = fc.scrape(row["url"], formats=["markdown"])
            cap = capture_from_markdown(page.get("markdown", ""), row["url"], "firecrawl", row["title"])
            cap.meta["ranking_for"] = f"best {co.cats}"
            if not cap.empty:
                caps.append(cap)
    except Exception:
        pass
    return caps, presence


def manual_checks(co: Company) -> list[dict]:
    """Without Firecrawl: the same industry sources, as links a person can open."""
    prof, gen = co.profile, load()["generic"]
    out = []
    for g in ("dir", "forum", "press", "market", "auth"):
        for d in list(dict.fromkeys(prof["sources"].get(g, []) + (gen.get(g, []) if g in ("dir",) else []))):
            if d == "google.com":
                continue
            out.append({"domain": d, "group": g,
                        "check": f"https://www.google.com/search?q={quote_plus(f'site:{d} {chr(34)}{co.name}{chr(34)}')}"})
    return out

"""Crawl orchestration.

Two discovery modes:

  Link crawl (default)  breadth-first from the root. Free, works anywhere, but a
                        document library three levels deep is invisible inside a
                        sane page budget.

  Firecrawl /map        the site's full URL inventory in one call. This is what
                        turns "we found 8 PDFs in the pages we happened to reach"
                        into "there are 312 PDFs on this site and 289 have no HTML
                        equivalent" — the 73-PDF failure detected at its real size.

Page fetching is always two-eyed: a direct no-JavaScript request from this machine
plus a rendered view. Only the rendered eye can be delegated to Firecrawl.
"""

from __future__ import annotations

from collections import deque
from concurrent.futures import ThreadPoolExecutor, as_completed
from urllib.parse import urlparse, urlunparse

from .checks import make_finding
from .checks.bot_access import check_bot_access
from .checks.chunkability import check_chunkability
from .checks.entity_clarity import check_entity_clarity, check_page_metadata
from .checks.format_traps import check_document_assets, check_image_text
from .checks.render_diff import check_render_diff
from .extract import DOC_EXTENSIONS, extract_links
from .fetcher import Fetcher, FetchConfig
from .models import AuditResult

# Which pages to audit first when /map returns thousands of URLs. A pricing page
# carries more citation weight than the 400th blog post, and the page budget
# should be spent accordingly.
PRIORITY_HINTS = (
    "/pricing", "/plans", "/product", "/platform", "/solutions", "/features",
    "/compare", "/comparison", "/vs", "/alternatives", "/docs", "/documentation",
    "/integrations", "/security", "/about", "/customers", "/case-stud",
)

MAX_PDFS_TO_READ = 40  # each read costs a Firecrawl credit


def normalize_root(url: str) -> str:
    if not urlparse(url).scheme:
        url = "https://" + url
    parts = urlparse(url)
    return urlunparse((parts.scheme, parts.netloc, parts.path or "/", "", "", ""))


def _canonical(url: str) -> str:
    p = urlparse(url)
    path = p.path or "/"
    if len(path) > 1 and path.endswith("/"):
        path = path[:-1]
    return urlunparse((p.scheme, p.netloc.lower(), path, "", p.query, ""))


def _same_host(url: str, root: str) -> bool:
    a = urlparse(url).netloc.lower()
    b = urlparse(root).netloc.lower()
    a = a[4:] if a.startswith("www.") else a
    b = b[4:] if b.startswith("www.") else b
    return a == b


def _is_document(url: str) -> bool:
    return urlparse(url).path.lower().endswith(DOC_EXTENSIONS)


def _priority(url: str, root: str) -> tuple[int, int]:
    if _canonical(url) == _canonical(root):
        return (0, 0)
    path = urlparse(url).path.lower()
    hinted = any(h in path for h in PRIORITY_HINTS)
    depth = path.strip("/").count("/")
    return (1 if hinted else 2, depth)


def discover_urls(root, firecrawl, max_map, verbose) -> tuple[list[str], list[str], bool]:
    """Return (page_urls, document_urls, used_map)."""
    if firecrawl is None:
        return [], [], False
    try:
        urls = firecrawl.map_site(root, limit=max_map)
    except Exception as exc:
        if verbose:
            print(f"  map unavailable ({exc}); falling back to link crawl")
        return [], [], False

    urls = [u for u in urls if _same_host(u, root)]
    pages = sorted({u for u in urls if not _is_document(u)}, key=lambda u: _priority(u, root))
    docs = sorted({u for u in urls if _is_document(u)})
    if not pages or _canonical(root) not in {_canonical(p) for p in pages}:
        pages.insert(0, root)
    return pages, docs, True


def audit_site(
    root: str,
    max_pages: int = 25,
    render: bool = True,
    delay: float = 0.5,
    verbose: bool = True,
    firecrawl=None,
    max_map: int = 5000,
    read_pdfs: bool = True,
    max_pdfs: int = MAX_PDFS_TO_READ,
    workers: int = 1,
) -> AuditResult:
    root = normalize_root(root)
    result = AuditResult(domain=urlparse(root).netloc)

    config = FetchConfig(render=render, delay=delay, firecrawl=firecrawl)
    with Fetcher(config) as fetcher:
        result.rendered_available = fetcher.render_available
        if render and not fetcher.render_available:
            result.notes.append(
                "No renderer available — render-diff checks were skipped. Install "
                "browsers with `playwright install chromium`, or pass --firecrawl."
            )
        result.notes.append(f"Rendered eye: {fetcher.render_backend}.")

        # --- discovery ---------------------------------------------------
        mapped_pages, mapped_docs, used_map = discover_urls(root, firecrawl, max_map, verbose)
        all_assets: list[str] = list(mapped_docs)
        asset_seen: set[str] = set(mapped_docs)

        if used_map:
            result.notes.append(
                f"Discovery: Firecrawl /map returned "
                f"{len(mapped_pages) + len(mapped_docs)} URLs "
                f"({len(mapped_docs)} documents). Audited the top "
                f"{min(max_pages, len(mapped_pages))} pages by commercial weight."
            )
            queue: deque[str] = deque(mapped_pages[:max_pages])
        else:
            result.notes.append("Discovery: breadth-first link crawl from the root.")
            queue = deque([root])

        seen: set[str] = {_canonical(u) for u in queue}
        crawled_pages: set[str] = set()

        def audit_one(url: str):
            snap = fetcher.fetch(url)
            findings = []
            if not snap.ok:
                findings.append(
                    make_finding(
                        "A-601",
                        url,
                        f"Page returned {snap.status or 'a network error'}.",
                        evidence=snap.fetch_error or f"HTTP {snap.status}",
                    )
                )
                return url, snap, findings, [], []

            structural_html = snap.html_rendered or snap.html_naive
            structural_text = snap.text_rendered or snap.text_naive

            findings.extend(check_render_diff(snap))
            findings.extend(check_chunkability(url, structural_html, structural_text))
            findings.extend(check_page_metadata(url, structural_html))
            findings.extend(check_image_text(url, structural_html))
            if _canonical(url) == _canonical(root):
                findings.extend(check_entity_clarity(url, structural_html, structural_text))

            pages, assets = extract_links(structural_html, url, root)
            return url, snap, findings, pages, assets

        if workers > 1:
            targets = list(queue)[:max_pages]
            with ThreadPoolExecutor(max_workers=workers) as pool:
                futures = {pool.submit(audit_one, u): u for u in targets}
                for i, fut in enumerate(as_completed(futures), 1):
                    url, snap, findings, _pages, assets = fut.result()
                    if verbose:
                        print(f"  [{i}/{len(targets)}] {url}")
                    if snap.ok:
                        crawled_pages.add(url)
                    result.findings.extend(findings)
                    for a in assets:
                        if a not in asset_seen:
                            asset_seen.add(a)
                            all_assets.append(a)
        else:
            while queue and len(crawled_pages) < max_pages:
                url = queue.popleft()
                if verbose:
                    print(f"  [{len(crawled_pages) + 1}/{max_pages}] {url}")
                url, snap, findings, pages, assets = audit_one(url)
                result.findings.extend(findings)
                if not snap.ok:
                    continue
                crawled_pages.add(url)
                for a in assets:
                    if a not in asset_seen:
                        asset_seen.add(a)
                        all_assets.append(a)
                if not used_map:
                    for p in pages:
                        c = _canonical(p)
                        if c not in seen and len(seen) < max_pages * 4:
                            seen.add(c)
                            queue.append(p)

        # --- read the document library ------------------------------------
        pdf_texts: dict[str, str] = {}
        pdfs = [a for a in all_assets if a.lower().split("?")[0].endswith(".pdf")]
        if firecrawl is not None and read_pdfs and pdfs:
            to_read = pdfs[:max_pdfs]
            if verbose:
                print(f"  reading {len(to_read)} of {len(pdfs)} PDFs")
            if workers > 1:
                with ThreadPoolExecutor(max_workers=min(workers, 8)) as pool:
                    futures = {pool.submit(firecrawl.read_pdf, u): u for u in to_read}
                    for fut in as_completed(futures):
                        text = fut.result()
                        if text:
                            pdf_texts[futures[fut]] = text
            else:
                for u in to_read:
                    text = firecrawl.read_pdf(u)
                    if text:
                        pdf_texts[u] = text
            if len(pdfs) > max_pdfs:
                result.notes.append(
                    f"{len(pdfs)} PDFs found; read the first {max_pdfs} to limit "
                    f"credit spend. Raise with --max-pdfs."
                )

        # --- site-wide checks ---------------------------------------------
        result.findings.extend(check_bot_access(fetcher, root, probe_url=root))
        result.findings.extend(
            check_document_assets(all_assets, crawled_pages | set(mapped_pages), pdf_texts)
        )

        result.pages_crawled = len(crawled_pages)
        if all_assets:
            result.notes.append(
                f"{len(all_assets)} linked documents discovered"
                + (f"; {len(pdf_texts)} read and measured." if pdf_texts else ".")
            )
        if firecrawl is not None:
            result.notes.append(
                f"Firecrawl: {firecrawl.credits_used} API calls, "
                f"{firecrawl.cache_hits} served from cache."
            )

    return result

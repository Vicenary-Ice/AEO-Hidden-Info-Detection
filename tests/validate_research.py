"""End-to-end check of `research` and `answers` against tests/mock_research.py.

Asserts what a user relies on, not implementation details:
  - prompts come from collected material, and every one names its sources
  - all four buyer stages are covered, and prompts naming the company are flagged
  - the company's own facts are read ($49/month, under an hour, founded 2021)
  - robots.txt is obeyed (cobaltmetrics.test/pricing is never fetched)
  - autocomplete surfaces an unlisted competitor; Wikipedia surfaces a name collision
  - with Firecrawl, industry directories are searched and presence is recorded
  - with model keys, each engine's answer, sources and searches are parsed into the
    web tool's import shape; without keys, a paste pack is written
  - when Node is available, the web tool's prompt builder agrees with Python's

Run:  python tests/validate_research.py
"""

from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "tests"))

import mock_research  # noqa: E402

FAILS: list[str] = []


def check(cond: bool, what: str) -> None:
    print(f"  [{'ok' if cond else 'FAIL'}] {what}")
    if not cond:
        FAILS.append(what)


def main() -> int:
    srv, port = mock_research.serve()
    origin = f"http://127.0.0.1:{port}"
    out = Path(tempfile.mkdtemp(prefix="aeo-research-"))
    env = {**os.environ, "AEO_ENDPOINT_OVERRIDE": origin, "FIRECRAWL_BASE_URL": origin,
           "FIRECRAWL_API_KEY": "fc-test", "PYTHONPATH": str(ROOT)}
    for k in ("OPENAI_API_KEY", "ANTHROPIC_API_KEY", "GEMINI_API_KEY", "GOOGLE_API_KEY", "PERPLEXITY_API_KEY"):
        env.pop(k, None)

    print("\nresearch (keyless sources + Firecrawl)")
    cmd = [sys.executable, "-m", "aeoaudit.cli", "research", "https://northwind.test", "--name", "Northwind",
           "--competitor", "Brightlane=brightlane.test", "--competitor", "Cobalt Metrics=cobaltmetrics.test",
           "--job", "tracking product usage", "--buyer", "startup", "--firecrawl", "--no-cache", "-o", str(out), "-q"]
    r = subprocess.run(cmd, cwd=out, env=env, capture_output=True, text=True, timeout=300)
    check(r.returncode == 0, f"research exits 0 ({r.stderr.strip()[-300:]})")
    d = out / "northwind-test-research"
    b = json.loads((d / "research.json").read_text())
    prompts = b["prompts"]

    check(b["industry"]["key"] == "saas", f"industry detected from the site ({b['industry']['key']})")
    check(b["setup"]["cat"] == "product analytics platform", f"category read from the meta description ({b['setup']['cat']!r})")
    check(len(prompts) >= 15, f"at least 15 prompts picked ({len(prompts)})")
    check(all(p["src"] and p["origin"] == "scraped" for p in prompts), "every prompt carries its sources")
    stages = {p["stage"] for p in prompts}
    check(stages == {"P", "E", "C", "V"}, f"all four stages covered ({sorted(stages)})")
    check(any(p["branded"] for p in prompts) and all(("northwind" in p["text"].lower()) == p["branded"] for p in prompts),
          "prompts naming the company are flagged, and only those")
    kinds = {s["kind"] for p in prompts for s in p["src"]}
    check({"suggest", "forum"} <= kinds and ({"own", "rival"} & kinds),
          f"prompts draw on autocomplete, forums and company sites ({sorted(kinds)})")
    texts = " | ".join(p["text"].lower() for p in prompts)
    check("which product analytics tool should a seed-stage startup use?" in texts, "a Reddit thread title became a prompt")
    facts = b["facts"]
    check(any("$49" in f["value"] for f in facts["price"]), "own price read ($49 per month)")
    check(any("under an hour" in f["value"] for f in facts["time"]), "own setup time read (under an hour)")
    check(any(f["value"].endswith("2021") for f in facts["founded"]), "founding year read (2021)")
    urls = {c["url"] for c in b["captures"]}
    check(not any("cobaltmetrics.test/pricing" in u for u in urls), "robots.txt obeyed on a competitor")
    check("Tallyhouse" in b["suggested_competitors"], f"unlisted competitor found ({b['suggested_competitors']})")
    check(len(b["same_name"]["same_name"]) == 2, "name collisions found on Wikipedia")
    check(any(n["outlet"] == "TechCrunch" for n in b["news"]), "press outlets read from Google News")
    g2 = [p for p in b["presence"] if p["domain"] == "g2.com"]
    check(bool(g2) and g2[0]["listed"] and any(not p["listed"] for p in b["presence"]),
          "directory presence recorded per site (listed on g2.com, absent elsewhere)")
    check(not b["checks"], "no manual-check list when Firecrawl ran")
    check((d / "prompts.csv").exists() and (d / "research.md").exists(), "CSV and summary written")

    print("\nresearch without Firecrawl")
    env2 = {k: v for k, v in env.items() if k != "FIRECRAWL_API_KEY"}
    r = subprocess.run(cmd[:-5] + ["--no-cache", "-o", str(out / "nofc"), "-q"], cwd=out, env=env2,
                       capture_output=True, text=True, timeout=300)
    b2 = json.loads((out / "nofc" / "northwind-test-research" / "research.json").read_text())
    check(r.returncode == 0 and b2["checks"] and not b2["presence"], "industry sources become links to check by hand")

    print("\nanswers without keys")
    r = subprocess.run([sys.executable, "-m", "aeoaudit.cli", "answers", str(d / "prompts.json"), "--limit", "3", "-q"],
                       cwd=out, env=env, capture_output=True, text=True, timeout=120)
    pack = (d / "paste-pack.md").read_text() if (d / "paste-pack.md").exists() else ""
    check(r.returncode == 0 and json.loads((d / "answers.json").read_text()) == [], "no keys: no answers, no calls")
    check("## ChatGPT" in pack and "chatgpt.com/?q=" in pack and "## Perplexity" in pack, "paste pack written for every engine")

    print("\nanswers with keys (mock APIs)")
    (d / "paste-pack.md").unlink()
    env3 = {**env, "OPENAI_API_KEY": "sk-test", "ANTHROPIC_API_KEY": "ak-test", "GEMINI_API_KEY": "g-test",
            "PERPLEXITY_API_KEY": "p-test"}
    r = subprocess.run([sys.executable, "-m", "aeoaudit.cli", "answers", str(d / "prompts.json"), "--limit", "2",
                        "--rounds", "2", "-q"], cwd=out, env=env3, capture_output=True, text=True, timeout=120)
    ans = json.loads((d / "answers.json").read_text())
    by = {a["model"]: a for a in ans}
    check(len(ans) == 16, f"2 prompts x 2 rounds x 4 engines = 16 answers ({len(ans)})")
    check("northwind.test/pricing" in by["ChatGPT"]["answer"] and "2026" in by["ChatGPT"]["searches"],
          "OpenAI: citations and searches parsed")
    check("brightlane.test" in by["Claude"]["answer"] and by["Claude"]["searches"], "Anthropic: citations and searches parsed")
    check("reddit.com" in by["Gemini"]["answer"] and by["Gemini"]["searches"], "Gemini: grounding chunks and queries parsed")
    check("reddit.com/r/startups" in by["Perplexity"]["answer"], "Perplexity: search results parsed")
    check(all(a["via"] == "api" and a["prompt"] in {p["id"] for p in prompts} for a in ans),
          "answers keyed to prompt IDs and labelled as API answers")
    check(not (d / "paste-pack.md").exists(), "no paste pack when every engine has a key")

    print("\nweb tool profiles match the research command's")
    r = subprocess.run([sys.executable, str(ROOT / "scripts" / "sync_web_profiles.py"), "--check"],
                       capture_output=True, text=True)
    check(r.returncode == 0, "web/index.html carries the same industry profiles as industries.json")
    r = subprocess.run([sys.executable, str(ROOT / "scripts" / "gen_industry_docs.py"), "--check"],
                       capture_output=True, text=True)
    check(r.returncode == 0, "knowledge/industries pages are current")

    print("\nweb tool (headless browser): import and the same prompt builder")
    try:
        from playwright.sync_api import sync_playwright
    except ImportError:
        sync_playwright = None
    if sync_playwright is None:
        print("  (playwright not installed: skipped)")
    else:
        with sync_playwright() as pw:
            try:
                browser = pw.chromium.launch()
            except Exception:
                exe = shutil.which("google-chrome") or shutil.which("chromium")
                browser = pw.chromium.launch(executable_path=exe) if exe else None
            if browser is None:
                print("  (no Chromium available: skipped)")
            else:
                page = browser.new_page()
                errors: list[str] = []
                page.on("pageerror", lambda e: errors.append(str(e)))
                page.goto((ROOT / "web" / "index.html").as_uri())
                page.wait_for_timeout(500)
                n = page.evaluate("b => window.__aeo.load(b)", b)
                check(n == len(prompts), f"research.json imports with its prompts ({n})")
                web = page.evaluate(f"() => window.__aeo.pick(window.__aeo.research().G, {len(prompts)}).map(p => p.text)")
                py = {p["text"] for p in prompts}
                same = len(py & set(web)) / max(len(py), 1)
                check(same >= 0.9, f"web tool builds the same prompts from the same captures ({same:.0%} overlap)")
                check(not errors, f"no page errors ({errors[:2]})")
                browser.close()

    srv.shutdown()
    print(f"\n{'All checks passed.' if not FAILS else str(len(FAILS)) + ' checks failed.'}\n")
    return 1 if FAILS else 0


if __name__ == "__main__":
    raise SystemExit(main())

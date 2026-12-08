"""Copy the industry profiles from aeoaudit/research/industries.json into web/index.html.

The web tool runs without a server, so it carries its own copy of the profiles.
This keeps that copy identical to the one the research command uses.

    python scripts/sync_web_profiles.py          # rewrite web/index.html
    python scripts/sync_web_profiles.py --check  # exit 1 if they differ (for CI)
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "aeoaudit" / "research" / "industries.json"
WEB = ROOT / "web" / "index.html"
START, END = "const GENERIC=", "const BASE=["


def js_block(data: dict) -> str:
    ind = {}
    for key, p in data["industries"].items():
        ind[key] = {
            "n": p["name"], "kw": p["keywords"], "cat": p["category"], "job": p["job"], "buyer": p["buyer"],
            "roles": p["roles"], "g": p["sources"], "rev": p["review_site"], "metric": p["metric"],
            "proof": [p["proof_page"]["title"], p["proof_page"]["what"]], "trust": p["trust_questions"],
            "comp": p["compliance"], "x": [[x["stage"], x["text"], x["tags"]] for x in p["extra_prompts"]],
        }
    dump = lambda o: json.dumps(o, ensure_ascii=False, separators=(",", ":"))  # noqa: E731
    lines = [f"const GENERIC={dump(data['generic'])};", "const P=(o)=>o;", "const IND={"]
    lines += [f"{k}:P({dump(v)})," for k, v in ind.items()]
    lines[-1] = lines[-1].rstrip(",")
    lines.append("};")
    return "\n".join(lines) + "\n"


def main() -> int:
    html = WEB.read_text(encoding="utf-8")
    a, b = html.index(START), html.index(END)
    new = html[:a] + js_block(json.loads(DATA.read_text(encoding="utf-8"))) + html[b:]
    if "--check" in sys.argv:
        if new != html:
            print("web/index.html profiles differ from industries.json: run scripts/sync_web_profiles.py")
            return 1
        print("web/index.html profiles match industries.json")
        return 0
    WEB.write_text(new, encoding="utf-8")
    print("web/index.html updated from industries.json")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

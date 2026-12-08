"""Run the prompts through AI models with web search on, where an API key is set.

Each engine returns the answer text, the URLs it cited and the searches it ran,
in the shape the web tool imports (prompt, model, round, answer, searches).
Engines without a key are skipped; `paste_pack` writes their prompts as links and
text so the run can be finished by hand in the consumer apps.

API answers are not identical to consumer-app answers: no personalisation, and
sometimes a different search setup. Every answer is labelled `via: "api"` so the
analysis can keep the two apart. The knowledge base (method/collecting-answers.md)
covers when that difference matters.

Model names change often. Defaults below can be overridden per engine with
AEO_OPENAI_MODEL, AEO_ANTHROPIC_MODEL, AEO_GEMINI_MODEL and AEO_PERPLEXITY_MODEL.
"""

from __future__ import annotations

import os
from dataclasses import dataclass
from datetime import datetime, timezone
from urllib.parse import quote

from .net import Net


@dataclass
class Answer:
    text: str
    sources: list[dict]
    searches: list[str]
    model: str
    error: str = ""


class Engine:
    label = ""
    key_env: tuple[str, ...] = ()
    model_env = ""
    default_model = ""
    app_url = ""

    def __init__(self, net: Net):
        self.net = net
        self.key = next((os.environ[k] for k in self.key_env if os.environ.get(k)), "")
        self.model = os.environ.get(self.model_env) or self.default_model

    @property
    def available(self) -> bool:
        return bool(self.key)

    def ask(self, prompt: str) -> Answer:  # pragma: no cover - overridden
        raise NotImplementedError


class OpenAIEngine(Engine):
    label, key_env, model_env, default_model = "ChatGPT", ("OPENAI_API_KEY",), "AEO_OPENAI_MODEL", "gpt-5.5"
    app_url = "https://chatgpt.com/?q="

    def ask(self, prompt: str) -> Answer:
        r = self.net.post("https://api.openai.com/v1/responses",
                          {"model": self.model, "input": prompt, "tools": [{"type": "web_search"}]},
                          headers={"Authorization": f"Bearer {self.key}"}, cache=False, timeout=180)
        if not r.ok:
            return Answer("", [], [], self.model, f"HTTP {r.status} {r.text[:200]}")
        d = r.json()
        text, sources, searches = [], [], []
        for item in d.get("output", []):
            if item.get("type") == "web_search_call":
                act = item.get("action") or {}
                searches += [q for q in (act.get("queries") or [act.get("query")]) if q]
            if item.get("type") == "message":
                for part in item.get("content", []):
                    if part.get("type") in ("output_text", "text"):
                        text.append(part.get("text", ""))
                        for a in part.get("annotations", []):
                            if a.get("type") == "url_citation" and a.get("url"):
                                sources.append({"url": a["url"], "title": a.get("title", "")})
        return Answer("\n".join(text).strip(), sources, searches, d.get("model", self.model))


class AnthropicEngine(Engine):
    label, key_env, model_env, default_model = "Claude", ("ANTHROPIC_API_KEY",), "AEO_ANTHROPIC_MODEL", "claude-sonnet-5-5"
    app_url = "https://claude.ai/new?q="

    def ask(self, prompt: str) -> Answer:
        r = self.net.post("https://api.anthropic.com/v1/messages",
                          {"model": self.model, "max_tokens": 4096,
                           "messages": [{"role": "user", "content": prompt}],
                           "tools": [{"type": "web_search_20250305", "name": "web_search", "max_uses": 5}]},
                          headers={"x-api-key": self.key, "anthropic-version": "2023-06-01"},
                          cache=False, timeout=180)
        if not r.ok:
            return Answer("", [], [], self.model, f"HTTP {r.status} {r.text[:200]}")
        d = r.json()
        text, sources, searches = [], [], []
        for block in d.get("content", []):
            if block.get("type") == "server_tool_use" and block.get("name") == "web_search":
                q = (block.get("input") or {}).get("query")
                if q:
                    searches.append(q)
            if block.get("type") == "text":
                text.append(block.get("text", ""))
                for c in block.get("citations") or []:
                    if c.get("url"):
                        sources.append({"url": c["url"], "title": c.get("title", "")})
        return Answer("".join(text).strip(), sources, searches, d.get("model", self.model))


class GeminiEngine(Engine):
    label, key_env, model_env, default_model = "Gemini", ("GEMINI_API_KEY", "GOOGLE_API_KEY"), "AEO_GEMINI_MODEL", "gemini-2.5-flash"
    app_url = "https://gemini.google.com/app"

    def ask(self, prompt: str) -> Answer:
        r = self.net.post(
            f"https://generativelanguage.googleapis.com/v1beta/models/{quote(self.model)}:generateContent",
            {"contents": [{"parts": [{"text": prompt}]}], "tools": [{"google_search": {}}]},
            headers={"x-goog-api-key": self.key}, cache=False, timeout=180)
        if not r.ok:
            return Answer("", [], [], self.model, f"HTTP {r.status} {r.text[:200]}")
        d = r.json()
        cand = (d.get("candidates") or [{}])[0]
        text = "".join(p.get("text", "") for p in (cand.get("content") or {}).get("parts", []))
        gm = cand.get("groundingMetadata") or {}
        sources = [{"url": c["web"].get("uri", ""), "title": c["web"].get("title", "")}
                   for c in gm.get("groundingChunks", []) if c.get("web")]
        # Gemini cites through Google redirect links; the title carries the real domain.
        return Answer(text.strip(), sources, list(gm.get("webSearchQueries", [])), self.model)


class PerplexityEngine(Engine):
    label, key_env, model_env, default_model = "Perplexity", ("PERPLEXITY_API_KEY",), "AEO_PERPLEXITY_MODEL", "sonar"
    app_url = "https://www.perplexity.ai/search?q="

    def ask(self, prompt: str) -> Answer:
        r = self.net.post("https://api.perplexity.ai/chat/completions",
                          {"model": self.model, "messages": [{"role": "user", "content": prompt}]},
                          headers={"Authorization": f"Bearer {self.key}"}, cache=False, timeout=180)
        if not r.ok:
            return Answer("", [], [], self.model, f"HTTP {r.status} {r.text[:200]}")
        d = r.json()
        text = ((d.get("choices") or [{}])[0].get("message") or {}).get("content", "")
        results = d.get("search_results") or []
        sources = [{"url": s.get("url", ""), "title": s.get("title", "")} for s in results if s.get("url")]
        if not sources:
            sources = [{"url": u, "title": ""} for u in d.get("citations") or []]
        return Answer(text.strip(), sources, [], d.get("model", self.model))


ENGINES = [OpenAIEngine, AnthropicEngine, GeminiEngine, PerplexityEngine]


def answer_text(a: Answer) -> str:
    """Answer plus a numbered source list: what a person pastes from the app."""
    seen, lines = set(), []
    for s in a.sources:
        u = s["url"]
        if u and u not in seen:
            seen.add(u)
            title = f" {s['title']}" if s.get("title") else ""
            lines.append(f"[{len(lines) + 1}] {u}{title}")
    return a.text + ("\n\nSources:\n" + "\n".join(lines) if lines else "")


def run(net: Net, prompts: list[dict], rounds: int, only: list[str] | None = None,
        verbose: bool = True) -> tuple[list[dict], list[str], list[str]]:
    engines = [E(net) for E in ENGINES]
    if only:
        engines = [e for e in engines if e.label.lower() in {o.lower() for o in only}]
    live = [e for e in engines if e.available]
    missing = [e.label for e in engines if not e.available]
    out, errors = [], []
    total = len(live) * len(prompts) * rounds
    done = 0
    for rnd in range(1, rounds + 1):
        for p in prompts:
            for e in live:
                done += 1
                a = e.ask(p["text"])
                if verbose:
                    status = f"{len(a.sources)} sources" if not a.error else a.error[:60]
                    print(f"  [{done}/{total}] {e.label:<10} r{rnd} {p['id']:<8} {status}")
                if a.error:
                    errors.append(f"{e.label} {p['id']} r{rnd}: {a.error}")
                    continue
                out.append({"prompt": p["id"], "model": e.label, "round": rnd, "answer": answer_text(a),
                            "searches": "|".join(a.searches), "engine_model": a.model, "via": "api",
                            "at": datetime.now(timezone.utc).isoformat(timespec="seconds")})
    return out, missing, errors


def paste_pack(prompts: list[dict], labels: list[str], rounds: int) -> str:
    apps = {E.label: E.app_url for E in ENGINES}
    lines = ["# Paste pack", "",
             "For the assistants without an API key. For every prompt: open a new chat with web search on and "
             "memory off (a temporary chat works), paste the prompt as written, then copy the whole answer and "
             "its list of sources into the web tool's Run step. Do all prompts once before starting round 2.", ""]
    for label in labels:
        lines += [f"## {label}", ""]
        base = apps.get(label, "")
        for p in prompts:
            link = base + quote(p["text"]) if base.endswith("=") else base
            lines.append(f"- **{p['id']}** {p['text']}  \n  {link}")
        lines += ["", f"Rounds to run: {rounds}.", ""]
    return "\n".join(lines)

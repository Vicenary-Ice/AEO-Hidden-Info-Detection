"""Data model for the machine-visibility audit.

Every check emits Findings. Findings are the atomic unit: one issue, on one URL,
with the evidence that proves it. The schema is deliberately stable because it is
the seed of the effect-size library — every audit ever run should be replayable
and comparable.
"""

from __future__ import annotations

import json
from dataclasses import dataclass, field, asdict
from datetime import datetime, timezone
from enum import Enum
from typing import Any


class Severity(str, Enum):
    """How badly this breaks AI citability."""

    BLOCKING = "blocking"      # content cannot be seen or used by AI systems at all
    DEGRADING = "degrading"    # content is visible but handicapped in retrieval
    INFO = "info"              # worth knowing, not costing citations today


SEVERITY_RANK = {Severity.BLOCKING: 0, Severity.DEGRADING: 1, Severity.INFO: 2}


class Stage(int, Enum):
    """Citation-funnel stage the failure occurs at.

    A fix aimed at the wrong stage is wasted spend, so every finding is stamped
    with the stage it belongs to.
    """

    EXISTENCE = 0      # the answer isn't written anywhere
    ACCESS = 1         # AI systems cannot fetch or parse it
    RETRIEVAL = 2      # fetched, but never surfaces for the model's own queries
    SELECTION = 3      # retrieved, but loses head-to-head
    REPRESENTATION = 4 # cited, but described wrongly
    RANKING = 5        # mentioned, but not recommended


STAGE_LABELS = {
    Stage.EXISTENCE: "Existence",
    Stage.ACCESS: "Access",
    Stage.RETRIEVAL: "Retrieval",
    Stage.SELECTION: "Selection",
    Stage.REPRESENTATION: "Representation",
    Stage.RANKING: "Ranking",
}


@dataclass
class Finding:
    """One diagnosed problem, with the evidence that proves it."""

    code: str                     # stable issue code, see taxonomy.py
    title: str
    severity: Severity
    stage: Stage
    url: str | None               # None for site-wide findings
    summary: str                  # one line, plain English
    evidence: str = ""            # the raw proof: quoted text, status code, counts
    fix: str = ""                 # what to actually do
    confidence: float = 1.0       # 1.0 = deterministic proof, <1.0 = inference
    effort: str = "unknown"       # hours | days | weeks | months
    data: dict[str, Any] = field(default_factory=dict)  # machine-readable extras

    def to_dict(self) -> dict[str, Any]:
        d = asdict(self)
        d["severity"] = self.severity.value
        d["stage"] = int(self.stage)
        d["stage_label"] = STAGE_LABELS[self.stage]
        return d


@dataclass
class PageSnapshot:
    """What each of the two eyes saw for a single URL."""

    url: str
    status: int | None = None
    fetch_error: str | None = None
    html_naive: str = ""
    html_rendered: str = ""
    text_naive: str = ""
    text_rendered: str = ""
    title: str = ""
    content_type: str = ""
    rendered: bool = False        # whether the rendered eye actually ran
    links: list[str] = field(default_factory=list)
    assets: list[str] = field(default_factory=list)  # linked PDFs / docs

    @property
    def ok(self) -> bool:
        return self.status is not None and 200 <= self.status < 300


@dataclass
class AuditResult:
    """A complete audit run for one site."""

    domain: str
    started_at: str = field(
        default_factory=lambda: datetime.now(timezone.utc).isoformat()
    )
    pages_crawled: int = 0
    rendered_available: bool = False
    findings: list[Finding] = field(default_factory=list)
    notes: list[str] = field(default_factory=list)

    def add(self, finding: Finding) -> None:
        self.findings.append(finding)

    def sorted_findings(self) -> list[Finding]:
        return sorted(
            self.findings,
            key=lambda f: (SEVERITY_RANK[f.severity], int(f.stage), f.code, f.url or ""),
        )

    def counts(self) -> dict[str, int]:
        out = {s.value: 0 for s in Severity}
        for f in self.findings:
            out[f.severity.value] += 1
        return out

    def affected_urls(self) -> int:
        return len({f.url for f in self.findings if f.url})

    def grouped(self) -> list[tuple[str, list[Finding]]]:
        """Findings grouped by issue code, most severe first."""
        buckets: dict[str, list[Finding]] = {}
        for f in self.sorted_findings():
            buckets.setdefault(f.code, []).append(f)
        return sorted(
            buckets.items(),
            key=lambda kv: (SEVERITY_RANK[kv[1][0].severity], -len(kv[1])),
        )

    def to_dict(self) -> dict[str, Any]:
        return {
            "domain": self.domain,
            "started_at": self.started_at,
            "pages_crawled": self.pages_crawled,
            "rendered_available": self.rendered_available,
            "counts": self.counts(),
            "affected_urls": self.affected_urls(),
            "notes": self.notes,
            "findings": [f.to_dict() for f in self.sorted_findings()],
        }

    def to_json(self, indent: int = 2) -> str:
        return json.dumps(self.to_dict(), indent=indent)

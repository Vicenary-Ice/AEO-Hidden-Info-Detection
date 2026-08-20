"""Detection checks. Each check is a pure function from evidence to Findings."""

from __future__ import annotations

from typing import Any

from ..models import Finding
from ..taxonomy import issue


def make_finding(
    code: str,
    url: str | None,
    summary: str,
    evidence: str = "",
    confidence: float = 1.0,
    data: dict[str, Any] | None = None,
    fix: str | None = None,
) -> Finding:
    """Build a Finding from the taxonomy so severity/stage/fix stay canonical."""
    spec = issue(code)
    return Finding(
        code=code,
        title=spec["title"],
        severity=spec["severity"],
        stage=spec["stage"],
        url=url,
        summary=summary,
        evidence=evidence,
        fix=fix or spec["fix"],
        confidence=confidence,
        effort=spec["effort"],
        data=data or {},
    )

"""Report generation.

The report is the product. Everything upstream exists to produce one page that a
marketing lead reads and says "nobody has ever shown me this."

Design intent: an instrument readout, not a marketing dashboard. Evidence is set
in monospace and presented raw, because the persuasive thing is the machine's
own output, not our interpretation of it.
"""

from __future__ import annotations

import html as html_escape
from datetime import datetime

from jinja2 import Template

from .models import AuditResult, Severity, STAGE_LABELS

SEVERITY_COPY = {
    Severity.BLOCKING: ("Blocking", "Content cannot be seen or used by AI systems."),
    Severity.DEGRADING: ("Degrading", "Visible, but handicapped in retrieval."),
    Severity.INFO: ("Note", "Worth knowing. Not costing citations today."),
}

TEMPLATE = Template(
    r"""<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Machine-visibility report — {{ r.domain }}</title>
<style>
  :root {
    --paper:#FBFBF9; --ink:#171717; --muted:#656565;
    --rule:#DEDEDA; --rule-strong:#AFAFAA; --evidence:#F3F3F0;
    --blocking:#8E3028;
    --mono: ui-monospace, SFMono-Regular, "SF Mono", Menlo, Consolas, monospace;
    --sans: system-ui, -apple-system, BlinkMacSystemFont, "Segoe UI", sans-serif;
  }
  * { box-sizing:border-box; }
  body {
    margin:0; background:var(--paper); color:var(--ink);
    font-family:var(--sans); font-size:15px; line-height:1.65;
    -webkit-font-smoothing:antialiased;
  }
  .wrap { max-width:820px; margin:0 auto; padding:72px 32px 112px; }

  /* masthead */
  .masthead { border-bottom:1px solid var(--ink); padding-bottom:24px; }
  .eyebrow {
    font-size:11px; font-weight:650; letter-spacing:.12em; text-transform:uppercase;
    color:var(--muted); margin:0 0 20px;
  }
  h1 {
    font-size:clamp(30px,5vw,44px); font-weight:650;
    letter-spacing:-.035em; line-height:1.08; margin:0 0 18px;
  }
  h1 .domain { display:block; font-weight:450;
    font-size:clamp(18px,3vw,24px); letter-spacing:-.015em; color:var(--muted);
    margin-top:8px; overflow-wrap:anywhere; }
  .meta { font-size:12px; color:var(--muted); display:flex; flex-wrap:wrap; gap:6px 20px; }

  /* verdict */
  .verdict { display:grid; grid-template-columns:repeat(4,1fr);
    gap:24px; padding:28px 0; border-bottom:1px solid var(--rule); }
  .stat { min-width:0; }
  .stat .n { font-size:30px; font-weight:620; letter-spacing:-.035em; line-height:1; }
  .stat .l { font-size:11px; font-weight:550; letter-spacing:.06em;
    text-transform:uppercase; color:var(--muted); margin-top:9px; }
  .stat.blocking .n { color:var(--blocking); }

  .lede { font-size:17px; line-height:1.7; margin:36px 0 8px; max-width:70ch; }
  .lede strong { font-weight:650; }

  /* section heads */
  h2 { font-size:14px; font-weight:650; letter-spacing:.01em;
    color:var(--ink); margin:64px 0 0; padding-bottom:12px;
    border-bottom:1px solid var(--rule-strong); }

  /* findings */
  .finding { margin:0; padding:28px 0 34px; border-bottom:1px solid var(--rule); }
  .f-head { padding:0; }
  .f-tags { display:flex; flex-wrap:wrap; gap:3px 0; align-items:baseline;
    font-size:11.5px; line-height:1.45; color:var(--muted); margin-bottom:12px; }
  .tag { color:inherit; }
  .tag + .tag::before { content:"·"; color:var(--rule-strong); margin:0 8px; }
  .tag.sev { color:var(--ink); font-weight:650; }
  .blocking .tag.sev { color:var(--blocking); }
  .degrading .tag.sev { font-weight:650; }
  .info .tag.sev { font-weight:550; }
  .f-title { font-size:20px; font-weight:650; line-height:1.3;
    letter-spacing:-.015em; margin:0 0 5px; max-width:70ch; }
  .f-count { font-size:12px; color:var(--muted); margin:0; }
  .f-body { padding:18px 0 0; }
  .f-summary { font-size:15px; margin:0 0 20px; max-width:70ch; }

  /* source evidence */
  .readout { background:var(--evidence); border-left:2px solid var(--rule-strong);
    color:var(--ink); padding:14px 16px; font-family:var(--mono);
    font-size:12.5px; line-height:1.65; white-space:pre-wrap; word-break:break-word;
    overflow-x:auto; }
  .readout .rl { display:block; font-family:var(--mono); font-size:10px;
    font-weight:600; letter-spacing:.08em; text-transform:uppercase;
    color:var(--muted); margin-bottom:8px; }
  .readout + .readout { margin-top:10px; }

  .why, .fix { font-size:14.5px; margin:20px 0 0; max-width:70ch; }
  .why b, .fix b { font-size:11px; letter-spacing:.08em; text-transform:uppercase;
    color:var(--muted); display:block; margin-bottom:5px; font-weight:650; }

  .urls { margin:20px 0 0; font-size:12.5px; color:var(--muted); }
  .urls ul { padding-left:20px; }
  .urls li { margin:4px 0; word-break:break-all; }
  .urls summary { cursor:pointer; color:var(--ink); font-weight:550; }

  .clean { padding:28px 0; margin-top:24px; border-bottom:1px solid var(--rule); }
  footer { margin-top:72px; padding-top:20px; border-top:1px solid var(--rule-strong);
    font-size:11.5px; line-height:1.65; color:var(--muted); max-width:70ch; }

  @media (max-width:600px) {
    .wrap { padding:44px 20px 72px; }
    .verdict { grid-template-columns:repeat(2,1fr); gap:24px 20px; }
    h2 { margin-top:52px; }
    .finding { padding:24px 0 30px; }
    .readout { margin-left:-20px; margin-right:-20px; padding-left:18px; }
  }

  @media print {
    :root { --paper:#FFFFFF; --evidence:#F5F5F3; }
    @page { margin:18mm 17mm 20mm; }
    body { background:#FFFFFF; font-size:10.5pt; line-height:1.55; }
    .wrap { max-width:none; padding:0; }
    .masthead { padding-bottom:16pt; }
    h1 { font-size:28pt; }
    .verdict { padding:18pt 0; }
    h2 { margin-top:32pt; break-after:avoid; }
    .finding { padding:18pt 0 22pt; break-inside:avoid; }
    .readout { overflow:visible; }
    details.urls:not([open]) > *:not(summary) { display:block; }
    details.urls summary { list-style:none; }
    details.urls summary::-webkit-details-marker { display:none; }
    footer { margin-top:40pt; }
  }
</style>
</head>
<body>
<div class="wrap">

  <div class="masthead">
    <p class="eyebrow">Machine-visibility report</p>
    <h1>What AI systems can<br>actually see<span class="domain">{{ r.domain }}</span></h1>
    <div class="meta">
      <span>{{ generated }}</span>
      <span>{{ r.pages_crawled }} pages crawled</span>
      <span>renderer: {{ "chromium" if r.rendered_available else "unavailable" }}</span>
    </div>
  </div>

  <div class="verdict">
    <div class="stat blocking"><div class="n">{{ counts.blocking }}</div><div class="l">Blocking</div></div>
    <div class="stat degrading"><div class="n">{{ counts.degrading }}</div><div class="l">Degrading</div></div>
    <div class="stat"><div class="n">{{ counts.info }}</div><div class="l">Notes</div></div>
    <div class="stat"><div class="n">{{ r.affected_urls() }}</div><div class="l">URLs affected</div></div>
  </div>

  <p class="lede">
  {%- if counts.blocking -%}
  {{ counts.blocking }} blocking issue{{ "s" if counts.blocking != 1 }} mean{{ "" if counts.blocking != 1 else "s" }}
  content on this site is <strong>unreachable or unreadable</strong> to AI systems — not ranked
  poorly, not seen at all. Fix these before writing a single new page.
  {%- elif counts.degrading -%}
  Nothing is outright blocked. {{ counts.degrading }} issue{{ "s" if counts.degrading != 1 }}
  <strong>handicap retrieval</strong>: the content is reachable, but shaped so that models
  struggle to pull a citable passage out of it.
  {%- else -%}
  No blocking or degrading issues found in the crawled sample. Machine access is healthy;
  any visibility problem lives further down the funnel, in content quality or third-party corroboration.
  {%- endif -%}
  </p>

  {% for group in groups %}
    {% if loop.first or group.severity != groups[loop.index0 - 1].severity %}
      <h2>{{ group.sev_label }} — {{ group.sev_blurb }}</h2>
    {% endif %}
    <div class="finding {{ group.severity }}">
      <div class="f-head">
        <div class="f-tags">
          <span class="tag sev">{{ group.sev_label }}</span>
          <span class="tag">Stage {{ group.stage }} · {{ group.stage_label }}</span>
          <span class="tag">{{ group.code }}</span>
          <span class="tag">Fix: {{ group.effort }}</span>
          {% if group.confidence < 1.0 %}<span class="tag">Confidence {{ "%.0f"|format(group.confidence * 100) }}%</span>{% endif %}
        </div>
        <p class="f-title">{{ group.title }}</p>
        <p class="f-count">{{ group.count }} occurrence{{ "s" if group.count != 1 }}</p>
      </div>
      <div class="f-body">
        <p class="f-summary">{{ group.summary }}</p>
        {% for ev in group.evidence %}
        <div class="readout"><span class="rl">{{ ev.label }}</span>{{ ev.text }}</div>
        {% endfor %}
        <p class="why"><b>Why this blocks citation</b>{{ group.why }}</p>
        <p class="fix"><b>Fix</b>{{ group.fix }}</p>
        {% if group.urls|length > 1 %}
        <details class="urls"><summary>{{ group.urls|length }} affected URLs</summary>
          <ul>{% for u in group.urls %}<li>{{ u }}</li>{% endfor %}</ul>
        </details>
        {% endif %}
      </div>
    </div>
  {% endfor %}

  {% if not groups %}
    <div class="clean">No issues detected in the crawled sample.</div>
  {% endif %}

  <footer>
    Stages refer to the citation funnel: 0 existence, 1 access, 2 retrieval, 3 selection,
    4 representation, 5 ranking. A fix aimed at the wrong stage is wasted spend, so each
    finding is stamped with the stage it belongs to. This report covers stages 1 and 2 —
    whether AI systems can reach your content and pull a usable passage from it. It does not
    measure whether you are currently cited.
    {% for note in r.notes %}<br>{{ note }}{% endfor %}
  </footer>

</div>
</body>
</html>"""
)


def _evidence_blocks(findings, limit: int = 2) -> list[dict]:
    blocks = []
    for f in findings[:limit]:
        if not f.evidence:
            continue
        label = f.url if f.url else "site-wide"
        if len(label) > 78:
            label = label[:75] + "…"
        blocks.append({"label": label, "text": f.evidence})
    return blocks


def build_html(result: AuditResult) -> str:
    from .taxonomy import issue

    groups = []
    for code, findings in result.grouped():
        head = findings[0]
        spec = issue(code)
        groups.append(
            {
                "code": code,
                "title": head.title,
                "severity": head.severity.value,
                "sev_label": SEVERITY_COPY[head.severity][0],
                "sev_blurb": SEVERITY_COPY[head.severity][1],
                "stage": int(head.stage),
                "stage_label": STAGE_LABELS[head.stage],
                "summary": head.summary,
                "why": spec["why"],
                "fix": head.fix,
                "effort": head.effort,
                "confidence": head.confidence,
                "count": len(findings),
                "evidence": _evidence_blocks(findings),
                "urls": [f.url for f in findings if f.url],
            }
        )

    return TEMPLATE.render(
        r=result,
        counts=result.counts(),
        groups=groups,
        generated=datetime.fromisoformat(result.started_at).strftime("%d %b %Y, %H:%M UTC"),
    )


def print_summary(result: AuditResult) -> None:
    """Terminal summary — the fast read."""
    c = result.counts()
    print()
    print(f"  {result.domain}  ·  {result.pages_crawled} pages crawled")
    print(f"  {'─' * 62}")
    print(f"  {c['blocking']} blocking   {c['degrading']} degrading   {c['info']} notes"
          f"   ({result.affected_urls()} URLs affected)")
    print()
    for code, findings in result.grouped():
        head = findings[0]
        mark = {"blocking": "⛔", "degrading": "⚠ ", "info": "· "}[head.severity.value]
        print(f"  {mark} [{code}] {head.title}  ({len(findings)}×, stage "
              f"{int(head.stage)} {STAGE_LABELS[head.stage].lower()})")
    print()

"""Output formatters: terminal, JSON, Markdown, CSV, SARIF 2.1.0, GitHub Actions, and interactive HTML."""

from __future__ import annotations

import csv
import html
import io
import json

from .models import AuditReport


def format_terminal(report: AuditReport, max_issues: int = 50) -> str:
    counts = report.counts_by_severity
    lines = [
        "=" * 72,
        f"  tr-en-lqa-guard v2.0  |  {report.direction.upper()}  |  STATUS: {report.status}  |  SCORE: {report.quality_score}/100",
        "=" * 72,
        (
            f"  Segments: {report.segments_checked} (clean: {report.clean_segments}, pass rate: {report.pass_rate}%)"
            f"  |  Words: {report.total_source_words}  |  Glossary: {report.glossary_terms}"
        ),
        (
            f"  Issues  : {len(report.issues)} "
            f"(critical={counts['critical']}, major={counts['major']}, minor={counts['minor']})"
        ),
    ]
    if not report.issues:
        lines.append("\n  No issues detected. Translation set is clean.")
        lines.append("=" * 72)
        return "\n".join(lines)

    lines.append("\n  Top rules:")
    for rule, count in list(report.counts_by_rule.items())[:8]:
        lines.append(f"    - {rule}: {count}")

    lines.append("\n  Findings:")
    for issue in report.issues[:max_issues]:
        tag = issue.severity.value.upper().ljust(8)
        lines.append(f"    [{tag}] {issue.segment_id} ({issue.rule}): {issue.message}")
        if issue.suggestion:
            lines.append(f"               -> {issue.suggestion}")

    remaining = len(report.issues) - max_issues
    if remaining > 0:
        lines.append(f"\n    ... and {remaining} more issue(s). Use --format json, csv, or html for full output.")
    lines.append("=" * 72)
    return "\n".join(lines)


def format_json(report: AuditReport) -> str:
    return json.dumps(report.to_dict(), ensure_ascii=False, indent=2)


def format_markdown(report: AuditReport) -> str:
    counts = report.counts_by_severity
    lines = [
        f"# LQA Audit Report ({report.direction.upper()})",
        "",
        (
            f"**Status:** `{report.status}` | **MQM Quality Score:** **{report.quality_score} / 100** "
            f"| **Clean Pass Rate:** **{report.pass_rate}%**"
        ),
        "",
        "| Metric | Value |",
        "|---|---|",
        f"| Segments checked | {report.segments_checked} ({report.clean_segments} clean) |",
        f"| Source words | {report.total_source_words} |",
        f"| Glossary terms | {report.glossary_terms} |",
        f"| Critical / Major / Minor | {counts['critical']} / {counts['major']} / {counts['minor']} |",
        f"| Total penalty | {report.total_penalty} |",
        "",
    ]
    if not report.issues:
        lines.append("No issues detected.")
        return "\n".join(lines)

    lines.extend([
        "## Findings",
        "",
        "| Severity | Segment | Rule | Category | Message | Suggestion |",
        "|---|---|---|---|---|---|",
    ])
    for i in report.issues:
        msg = i.message.replace("|", "\\|")
        sug = i.suggestion.replace("|", "\\|")
        lines.append(
            f"| `{i.severity.value}` | `{i.segment_id}` | `{i.rule}` | {i.category} | {msg} | {sug} |"
        )
    return "\n".join(lines)


def format_csv(report: AuditReport) -> str:
    buf = io.StringIO()
    writer = csv.writer(buf)
    writer.writerow(
        ["segment_id", "severity", "rule", "category", "message", "source_excerpt", "target_excerpt", "suggestion"]
    )
    for i in report.issues:
        writer.writerow(
            [
                i.segment_id,
                i.severity.value,
                i.rule,
                i.category,
                i.message,
                i.source_excerpt,
                i.target_excerpt,
                i.suggestion,
            ]
        )
    return buf.getvalue()


def format_github_annotations(report: AuditReport, file_label: str = "") -> str:
    """Emit native GitHub Actions workflow annotations (`::error` / `::warning` / `::notice`)."""
    lines: list[str] = []
    for i in report.issues:
        level = {"critical": "error", "major": "warning", "minor": "notice", "info": "notice"}[
            i.severity.value
        ]
        title = f"[{i.rule}] {i.segment_id}"
        msg = i.message
        if i.suggestion:
            msg = f"{msg} | Fix: {i.suggestion}"
        msg = msg.replace("%", "%25").replace("\r", "%0D").replace("\n", "%0A")
        file_part = f"file={file_label}," if file_label else ""
        lines.append(f"::{level} {file_part}title={title}::{msg}")
    return "\n".join(lines)


def format_sarif(report: AuditReport, file_uri: str = "localization-input") -> str:
    """Emit SARIF 2.1.0 JSON compatible with GitHub Code Scanning."""
    rules_map: dict[str, dict] = {}
    results: list[dict] = []
    for i in report.issues:
        level = {"critical": "error", "major": "warning", "minor": "note", "info": "note"}[
            i.severity.value
        ]
        if i.rule not in rules_map:
            rules_map[i.rule] = {
                "id": i.rule,
                "shortDescription": {"text": f"{i.category}: {i.rule}"},
                "defaultConfiguration": {"level": level},
            }
        text = f"[{i.segment_id}] {i.message}"
        if i.suggestion:
            text += f" Suggestion: {i.suggestion}"
        results.append(
            {
                "ruleId": i.rule,
                "level": level,
                "message": {"text": text},
                "locations": [
                    {
                        "physicalLocation": {
                            "artifactLocation": {"uri": file_uri},
                            "region": {"startLine": 1},
                        }
                    }
                ],
                "properties": {
                    "segment_id": i.segment_id,
                    "category": i.category,
                    "source_excerpt": i.source_excerpt,
                    "target_excerpt": i.target_excerpt,
                },
            }
        )

    sarif = {
        "$schema": "https://json.schemastore.org/sarif-2.1.0.json",
        "version": "2.1.0",
        "runs": [
            {
                "tool": {
                    "driver": {
                        "name": "tr-en-lqa-guard",
                        "version": "2.0.0",
                        "informationUri": "https://github.com/mert-filinta-dev/tr-en-lqa-guard",
                        "rules": list(rules_map.values()),
                    }
                },
                "results": results,
            }
        ],
    }
    return json.dumps(sarif, ensure_ascii=False, indent=2)


def format_html(report: AuditReport, title: str = "tr-en-lqa-guard Audit Report") -> str:
    """Render a zero-dependency, offline interactive HTML audit dashboard."""
    counts = report.counts_by_severity
    payload = json.dumps(report.to_dict(), ensure_ascii=False).replace("</", "<\\/")
    badge_color = {"PASS": "#10b981", "WARN": "#f59e0b", "FAIL": "#ef4444"}[report.status]
    safe_title = html.escape(title)

    cat_bars = ""
    total_issues = max(len(report.issues), 1)
    for cat, cnt in report.counts_by_category.items():
        pct = round((cnt / total_issues) * 100)
        cat_bars += (
            f'<div class="bar-row"><span class="bar-label">{html.escape(cat)}</span>'
            f'<div class="bar-track"><div class="bar-fill" style="width:{pct}%"></div></div>'
            f'<span class="bar-val">{cnt}</span></div>'
        )
    if not cat_bars:
        cat_bars = '<p class="muted">No issues found across categories.</p>'

    return f"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8" />
<meta name="viewport" content="width=device-width,initial-scale=1" />
<title>{safe_title}</title>
<style>
  :root {{
    --bg: #0b1120; --card: #111827; --border: #1f2937; --text: #f3f4f6;
    --muted: #9ca3af; --accent: #22d3ee; --crit: #ef4444; --maj: #f59e0b; --min: #38bdf8;
  }}
  * {{ box-sizing: border-box; }}
  body {{ margin: 0; font-family: system-ui, -apple-system, Segoe UI, sans-serif; background: var(--bg); color: var(--text); padding: 28px; }}
  .wrap {{ max-width: 1120px; margin: 0 auto; }}
  header {{ display: flex; flex-wrap: wrap; justify-content: space-between; align-items: center; gap: 12px; margin-bottom: 24px; }}
  h1 {{ margin: 0; font-size: 22px; letter-spacing: -0.02em; }}
  .status-pill {{ background: {badge_color}; color: #fff; padding: 6px 14px; border-radius: 999px; font-weight: 700; font-size: 13px; }}
  .grid {{ display: grid; grid-template-columns: repeat(auto-fit, minmax(170px, 1fr)); gap: 14px; margin-bottom: 20px; }}
  .kpi {{ background: var(--card); border: 1px solid var(--border); border-radius: 12px; padding: 16px; }}
  .kpi .lbl {{ color: var(--muted); font-size: 12px; text-transform: uppercase; letter-spacing: 0.05em; }}
  .kpi .val {{ font-size: 28px; font-weight: 800; margin-top: 6px; }}
  .panel {{ background: var(--card); border: 1px solid var(--border); border-radius: 12px; padding: 18px; margin-bottom: 18px; }}
  .bar-row {{ display: flex; align-items: center; gap: 12px; margin: 8px 0; font-size: 13px; }}
  .bar-label {{ width: 130px; color: var(--muted); }}
  .bar-track {{ flex: 1; height: 8px; background: #1f2937; border-radius: 99px; overflow: hidden; }}
  .bar-fill {{ height: 100%; background: linear-gradient(90deg, var(--accent), #6366f1); }}
  .bar-val {{ width: 32px; text-align: right; font-weight: 600; }}
  .controls {{ display: flex; flex-wrap: wrap; gap: 10px; align-items: center; margin-bottom: 16px; }}
  .pill {{ background: #1f2937; color: var(--text); border: 1px solid #374151; border-radius: 999px; padding: 6px 12px; font-size: 12px; cursor: pointer; }}
  .pill.active {{ background: var(--accent); color: #0b1120; border-color: var(--accent); font-weight: 700; }}
  input[type="search"] {{ flex: 1; min-width: 220px; background: #0f172a; border: 1px solid #374151; border-radius: 8px; padding: 8px 12px; color: var(--text); }}
  .btn {{ background: #1e293b; color: var(--text); border: 1px solid #334155; border-radius: 8px; padding: 8px 12px; font-size: 12px; cursor: pointer; }}
  .card {{ background: #0f172a; border: 1px solid var(--border); border-left: 4px solid var(--min); border-radius: 10px; padding: 14px; margin-bottom: 10px; }}
  .card.critical {{ border-left-color: var(--crit); }}
  .card.major {{ border-left-color: var(--maj); }}
  .meta {{ display: flex; flex-wrap: wrap; gap: 8px; align-items: center; margin-bottom: 8px; font-size: 12px; }}
  .tag {{ padding: 2px 8px; border-radius: 6px; font-weight: 700; text-transform: uppercase; font-size: 10px; background: #1f2937; }}
  .tag.critical {{ background: rgba(239,68,68,.2); color: #fca5a5; }}
  .tag.major {{ background: rgba(245,158,11,.2); color: #fcd34d; }}
  .tag.minor {{ background: rgba(56,189,248,.2); color: #7dd3fc; }}
  .pair {{ display: grid; grid-template-columns: 1fr 1fr; gap: 10px; margin-top: 8px; font-family: ui-monospace, SFMono-Regular, Consolas, monospace; font-size: 12px; }}
  .pair div {{ background: #111827; padding: 8px 10px; border-radius: 6px; border: 1px solid var(--border); word-break: break-word; }}
  .sug {{ margin-top: 8px; font-size: 12px; color: var(--accent); }}
  .muted {{ color: var(--muted); }}
  @media (max-width: 720px) {{ .pair {{ grid-template-columns: 1fr; }} }}
</style>
</head>
<body>
<div class="wrap">
  <header>
    <div>
      <h1>{safe_title}</h1>
      <div class="muted" style="font-size:13px;margin-top:4px;">Direction: {report.direction.upper()} &middot; Zero-dependency MQM-style LQA Report</div>
    </div>
    <span class="status-pill">{report.status} &middot; {report.quality_score}/100</span>
  </header>

  <section class="grid">
    <div class="kpi"><div class="lbl">MQM Score</div><div class="val">{report.quality_score}</div></div>
    <div class="kpi"><div class="lbl">Pass Rate</div><div class="val">{report.pass_rate}%</div></div>
    <div class="kpi"><div class="lbl">Segments</div><div class="val">{report.segments_checked}</div></div>
    <div class="kpi"><div class="lbl">Critical</div><div class="val" style="color:var(--crit)">{counts['critical']}</div></div>
    <div class="kpi"><div class="lbl">Major</div><div class="val" style="color:var(--maj)">{counts['major']}</div></div>
    <div class="kpi"><div class="lbl">Minor</div><div class="val" style="color:var(--min)">{counts['minor']}</div></div>
  </section>

  <section class="panel">
    <h2 style="margin:0 0 12px;font-size:15px;">Issues by Category</h2>
    {cat_bars}
  </section>

  <section class="panel">
    <div class="controls">
      <button class="pill active" data-sev="all">All ({len(report.issues)})</button>
      <button class="pill" data-sev="critical">Critical ({counts['critical']})</button>
      <button class="pill" data-sev="major">Major ({counts['major']})</button>
      <button class="pill" data-sev="minor">Minor ({counts['minor']})</button>
      <input type="search" id="search" placeholder="Search segment ID, rule, message, or text..." />
      <button class="btn" id="dlJson">Export JSON</button>
      <button class="btn" id="dlCsv">Export CSV</button>
    </div>
    <div id="list"></div>
  </section>
</div>
<script>
const REPORT = {payload};
let activeSev = "all";
const listEl = document.getElementById("list");
const searchEl = document.getElementById("search");
function esc(s) {{
  return String(s || "").replace(/[&<>"]/g, c => ({{"&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;"}}[c]));
}}
function render() {{
  const q = searchEl.value.trim().toLowerCase();
  const items = REPORT.issues.filter(i => {{
    if (activeSev !== "all" && i.severity !== activeSev) return false;
    if (!q) return true;
    return [i.segment_id, i.rule, i.category, i.message, i.source_excerpt, i.target_excerpt, i.suggestion].join(" ").toLowerCase().includes(q);
  }});
  if (!items.length) {{
    listEl.innerHTML = '<p class="muted">No matching findings.</p>';
    return;
  }}
  listEl.innerHTML = items.map(i => `
    <div class="card ${{esc(i.severity)}}">
      <div class="meta">
        <span class="tag ${{esc(i.severity)}}">${{esc(i.severity)}}</span>
        <strong>${{esc(i.segment_id)}}</strong>
        <span class="muted">${{esc(i.rule)}} &middot; ${{esc(i.category)}}</span>
      </div>
      <div>${{esc(i.message)}}</div>
      <div class="pair">
        <div><span class="muted">SRC:</span> ${{esc(i.source_excerpt)}}</div>
        <div><span class="muted">TGT:</span> ${{esc(i.target_excerpt)}}</div>
      </div>
      ${{i.suggestion ? `<div class="sug">&#8594; ${{esc(i.suggestion)}}</div>` : ""}}
    </div>
  `).join("");
}}
document.querySelectorAll(".pill").forEach(btn => btn.addEventListener("click", () => {{
  document.querySelectorAll(".pill").forEach(b => b.classList.remove("active"));
  btn.classList.add("active");
  activeSev = btn.dataset.sev;
  render();
}}));
searchEl.addEventListener("input", render);
function download(name, content, type) {{
  const a = document.createElement("a");
  a.href = URL.createObjectURL(new Blob([content], {{ type }}));
  a.download = name;
  a.click();
}}
document.getElementById("dlJson").onclick = () => download("lqa-report.json", JSON.stringify(REPORT, null, 2), "application/json");
document.getElementById("dlCsv").onclick = () => {{
  const cols = ["segment_id","severity","rule","category","message","source_excerpt","target_excerpt","suggestion"];
  const rows = [cols.join(",")].concat(REPORT.issues.map(i => cols.map(c => `"${{String(i[c]||"").replace(/"/g,'""')}}"`).join(",")));
  download("lqa-report.csv", rows.join("\\n"), "text/csv");
}};
render();
</script>
</body>
</html>
"""

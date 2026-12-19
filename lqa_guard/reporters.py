"""Output formatters for terminal, JSON, Markdown, and CSV reports."""

from __future__ import annotations

import csv
import io
import json

from .models import AuditReport


def format_terminal(report: AuditReport, max_issues: int = 50) -> str:
    counts = report.counts_by_severity
    lines = [
        "=" * 68,
        f"  tr-en-lqa-guard  |  {report.direction.upper()}  |  STATUS: {report.status}  |  SCORE: {report.quality_score}/100",
        "=" * 68,
        (
            f"  Segments: {report.segments_checked}  |  Source words: {report.total_source_words}"
            f"  |  Glossary terms: {report.glossary_terms}"
        ),
        (
            f"  Issues  : {len(report.issues)} "
            f"(critical={counts['critical']}, major={counts['major']}, minor={counts['minor']})"
        ),
    ]
    if not report.issues:
        lines.append("\n  No issues detected. Translation set is clean.")
        lines.append("=" * 68)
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
        lines.append(f"\n    ... and {remaining} more issue(s). Use --format json or --format csv for full output.")
    lines.append("=" * 68)
    return "\n".join(lines)


def format_json(report: AuditReport) -> str:
    return json.dumps(report.to_dict(), ensure_ascii=False, indent=2)


def format_markdown(report: AuditReport) -> str:
    counts = report.counts_by_severity
    lines = [
        f"# LQA Audit Report ({report.direction.upper()})",
        "",
        f"**Status:** `{report.status}` | **MQM Quality Score:** **{report.quality_score} / 100**",
        "",
        "| Metric | Value |",
        "|---|---|",
        f"| Segments checked | {report.segments_checked} |",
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

"""Command-line interface for tr-en-lqa-guard."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from .auditor import audit_file, audit_segments
from .models import AuditReport, Segment
from .parsers import load_glossary
from .reporters import format_csv, format_json, format_markdown, format_terminal

SAMPLE_GLOSSARY = {
    "terms": [
        {"source": "wallet", "preferred": ["cüzdan"], "forbidden": ["cuzdan"]},
        {"source": "withdrawal", "preferred": ["çekim", "para çekme"], "forbidden": ["cekim"]},
        {"source": "deposit", "preferred": ["yatırım", "para yatırma"], "forbidden": ["depozito"]},
        {"source": "two-factor authentication", "preferred": ["iki adımlı doğrulama", "2FA"], "forbidden": []},
        {"source": "customer support", "preferred": ["müşteri desteği", "destek ekibi"], "forbidden": []},
    ]
}


def _render(report: AuditReport, fmt: str) -> str:
    if fmt == "json":
        return format_json(report)
    if fmt == "md":
        return format_markdown(report)
    if fmt == "csv":
        return format_csv(report)
    return format_terminal(report)


def _compute_exit_code(report: AuditReport, fail_on: str | None, min_score: float | None) -> int:
    counts = report.counts_by_severity
    if fail_on == "critical" and counts["critical"] > 0:
        return 1
    if fail_on == "major" and (counts["critical"] > 0 or counts["major"] > 0):
        return 1
    if fail_on == "minor" and (counts["critical"] > 0 or counts["major"] > 0 or counts["minor"] > 0):
        return 1
    if min_score is not None and report.quality_score < min_score:
        return 1
    return 0


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="lqa-guard",
        description="Zero-dependency Turkish <-> English Localization QA & AI Output Auditor.",
    )
    sub = parser.add_subparsers(dest="command", required=True)

    p_audit = sub.add_parser("audit", help="Audit a localization file (.json, .jsonl, .csv, .tsv, .po).")
    p_audit.add_argument("input", help="Source/bilingual file path (or source i18n JSON when --target is set).")
    p_audit.add_argument("--target", help="Optional target i18n JSON file path for split en.json/tr.json audits.")
    p_audit.add_argument("--direction", choices=["en-tr", "tr-en"], default="en-tr")
    p_audit.add_argument("--glossary", help="Optional JSON/CSV/TSV glossary file.")
    p_audit.add_argument("--format", choices=["text", "json", "md", "csv"], default="text")
    p_audit.add_argument("--output", help="Optional file path to save the rendered report.")
    p_audit.add_argument("--fail-on", choices=["critical", "major", "minor"], default=None)
    p_audit.add_argument("--min-score", type=float, default=None)

    p_pair = sub.add_parser("check-pair", help="Audit a single source/target string pair.")
    p_pair.add_argument("--source", required=True)
    p_pair.add_argument("--target", required=True)
    p_pair.add_argument("--direction", choices=["en-tr", "tr-en"], default="en-tr")
    p_pair.add_argument("--glossary", help="Optional JSON/CSV/TSV glossary file.")
    p_pair.add_argument("--format", choices=["text", "json", "md", "csv"], default="text")
    p_pair.add_argument("--fail-on", choices=["critical", "major", "minor"], default=None)
    p_pair.add_argument("--min-score", type=float, default=None)

    p_init = sub.add_parser("init-glossary", help="Write a starter EN->TR glossary JSON file.")
    p_init.add_argument("output", nargs="?", default="glossary_en_tr.json")

    return parser


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)

    if args.command == "init-glossary":
        out = Path(args.output)
        out.write_text(json.dumps(SAMPLE_GLOSSARY, ensure_ascii=False, indent=2), encoding="utf-8")
        print(f"Wrote starter glossary to {out}")
        return 0

    if args.command == "check-pair":
        gloss = load_glossary(args.glossary) if args.glossary else None
        report = audit_segments(
            [Segment(segment_id="pair-0001", source=args.source, target=args.target)],
            direction=args.direction,
            glossary=gloss,
        )
        print(_render(report, args.format))
        return _compute_exit_code(report, args.fail_on, args.min_score)

    report = audit_file(
        args.input,
        target_path=args.target,
        direction=args.direction,
        glossary_path=args.glossary,
    )
    rendered = _render(report, args.format)
    if args.output:
        Path(args.output).write_text(rendered, encoding="utf-8")
        print(f"Report written to {args.output} ({report.status}, score={report.quality_score}/100)")
    else:
        print(rendered)
    return _compute_exit_code(report, args.fail_on, args.min_score)


if __name__ == "__main__":
    sys.exit(main())

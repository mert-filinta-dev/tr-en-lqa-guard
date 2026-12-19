"""Command-line interface for tr-en-lqa-guard v2.0."""

from __future__ import annotations

import argparse
import csv
import json
import sys
from pathlib import Path

from .auditor import audit_file, audit_segments
from .autofix import autofix_text
from .config import AuditConfig, discover_config
from .models import AuditReport, Segment
from .parsers import load_glossary
from .reporters import (
    format_csv,
    format_github_annotations,
    format_html,
    format_json,
    format_markdown,
    format_sarif,
    format_terminal,
)
from .web import serve_ui

SAMPLE_GLOSSARY = {
    "terms": [
        {"source": "wallet", "preferred": ["cüzdan"], "forbidden": ["cuzdan"]},
        {"source": "withdrawal", "preferred": ["çekim", "para çekme"], "forbidden": ["cekim"]},
        {"source": "deposit", "preferred": ["yatırım", "para yatırma"], "forbidden": ["depozito"]},
        {"source": "two-factor authentication", "preferred": ["iki adımlı doğrulama", "2FA"], "forbidden": []},
        {"source": "customer support", "preferred": ["müşteri desteği", "destek ekibi"], "forbidden": []},
    ]
}

SAMPLE_CONFIG = {
    "direction": "en-tr",
    "disabled_rules": [],
    "allowlist_terms": ["dashboard", "login"],
    "severity_overrides": {},
    "max_expansion_ratio": 2.3,
    "min_length_ratio": 0.35,
    "enable_calque_checks": True,
    "min_score": 85.0,
    "fail_on": "critical",
    "glossary": "examples/crypto_glossary.json",
}


def _render(report: AuditReport, fmt: str, file_label: str = "") -> str:
    if fmt == "json":
        return format_json(report)
    if fmt == "md":
        return format_markdown(report)
    if fmt == "csv":
        return format_csv(report)
    if fmt == "html":
        return format_html(report)
    if fmt == "sarif":
        return format_sarif(report, file_uri=file_label or "localization-input")
    if fmt == "github":
        return format_github_annotations(report, file_label=file_label)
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


def _load_config(config_arg: str | None, input_path: str | None = None) -> AuditConfig | None:
    if config_arg:
        return AuditConfig.from_file(config_arg)
    start_dir = Path(input_path).parent if input_path else None
    found = discover_config(start_dir)
    return AuditConfig.from_file(found) if found else None


def _run_fix_file(
    input_path: Path,
    output_path: Path | None,
    direction: str,
    dry_run: bool,
    allowlist: set[str] | None,
) -> int:
    ext = input_path.suffix.lower()
    changed_count = 0
    rule_hits: dict[str, int] = {}

    def record(res) -> None:
        nonlocal changed_count
        if res.changed:
            changed_count += 1
            for r in res.applied:
                rule_hits[r] = rule_hits.get(r, 0) + 1

    if ext == ".jsonl":
        out_lines: list[str] = []
        for raw_line in input_path.read_text(encoding="utf-8-sig").splitlines():
            if not raw_line.strip():
                out_lines.append(raw_line)
                continue
            obj = json.loads(raw_line)
            src_key = "source" if "source" in obj else ("en" if "en" in obj else "src")
            tgt_key = "target" if "target" in obj else ("tr" if "tr" in obj else "tgt")
            if src_key in obj and tgt_key in obj:
                res = autofix_text(str(obj[src_key]), str(obj[tgt_key]), direction=direction, allowlist=allowlist)
                record(res)
                obj[tgt_key] = res.fixed
            out_lines.append(json.dumps(obj, ensure_ascii=False))
        rendered = "\n".join(out_lines) + "\n"
    elif ext in {".csv", ".tsv"}:
        delim = "\t" if ext == ".tsv" else ","
        with input_path.open("r", encoding="utf-8-sig", newline="") as f:
            reader = csv.DictReader(f, delimiter=delim)
            fieldnames = list(reader.fieldnames or [])
            rows = list(reader)
        for row in rows:
            src_key = "source" if "source" in row else ("en" if "en" in row else "src")
            tgt_key = "target" if "target" in row else ("tr" if "tr" in row else "tgt")
            if src_key in row and tgt_key in row:
                res = autofix_text(row[src_key], row[tgt_key], direction=direction, allowlist=allowlist)
                record(res)
                row[tgt_key] = res.fixed
        out_s = io.StringIO()
        writer = csv.DictWriter(out_s, fieldnames=fieldnames, delimiter=delim)
        writer.writeheader()
        writer.writerows(rows)
        rendered = out_s.getvalue()
    elif ext == ".json":
        data = json.loads(input_path.read_text(encoding="utf-8-sig"))
        items = data.get("segments") if isinstance(data, dict) and isinstance(data.get("segments"), list) else (
            data if isinstance(data, list) else None
        )
        if items is None:
            raise ValueError("`fix` supports .jsonl, .csv, .tsv, or list/segments .json files.")
        for obj in items:
            if not isinstance(obj, dict):
                continue
            src_key = "source" if "source" in obj else ("en" if "en" in obj else "src")
            tgt_key = "target" if "target" in obj else ("tr" if "tr" in obj else "tgt")
            if src_key in obj and tgt_key in obj:
                res = autofix_text(str(obj[src_key]), str(obj[tgt_key]), direction=direction, allowlist=allowlist)
                record(res)
                obj[tgt_key] = res.fixed
        rendered = json.dumps(data, ensure_ascii=False, indent=2) + "\n"
    else:
        raise ValueError(f"Unsupported format for auto-fix: {ext} (expected .jsonl, .json, .csv, .tsv)")

    summary = {"file": str(input_path), "dry_run": dry_run, "segments_fixed": changed_count, "rules_applied": rule_hits}
    if not dry_run:
        dest = output_path or input_path
        dest.write_text(rendered, encoding="utf-8")
        summary["output"] = str(dest)
    print(json.dumps(summary, ensure_ascii=False, indent=2))
    return 0


import io  # noqa: E402


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="lqa-guard",
        description="Zero-dependency Turkish <-> English Localization QA & AI Output Auditor (v2.0).",
    )
    sub = parser.add_subparsers(dest="command", required=True)

    p_audit = sub.add_parser("audit", help="Audit a localization file (.json, .jsonl, .csv, .tsv, .po, .xml, .strings).")
    p_audit.add_argument("input", help="Source/bilingual file path (or source file when --target is set).")
    p_audit.add_argument("--target", help="Target file path for split .json, Android .xml, or iOS .strings audits.")
    p_audit.add_argument("--direction", choices=["en-tr", "tr-en"], default=None)
    p_audit.add_argument("--glossary", help="Optional JSON/CSV/TSV glossary file.")
    p_audit.add_argument("--config", help="Optional .lqa-guard.json policy file (auto-discovered if present).")
    p_audit.add_argument("--format", choices=["text", "json", "md", "csv", "html", "sarif", "github"], default="text")
    p_audit.add_argument("--output", help="Optional file path to save the rendered report.")
    p_audit.add_argument("--fail-on", choices=["critical", "major", "minor"], default=None)
    p_audit.add_argument("--min-score", type=float, default=None)

    p_fix = sub.add_parser("fix", help="Safely auto-fix mechanical LQA issues (diacritics, combining dots, TR numbers/percent, spacing).")
    p_fix.add_argument("input", help="Localization file (.jsonl, .json, .csv, .tsv).")
    p_fix.add_argument("--output", help="Optional output file path (defaults to in-place overwrite unless --dry-run).")
    p_fix.add_argument("--direction", choices=["en-tr", "tr-en"], default="en-tr")
    p_fix.add_argument("--config", help="Optional .lqa-guard.json policy file.")
    p_fix.add_argument("--dry-run", action="store_true", help="Report what would be fixed without writing changes.")

    p_pair = sub.add_parser("check-pair", help="Audit a single source/target string pair.")
    p_pair.add_argument("--source", required=True)
    p_pair.add_argument("--target", required=True)
    p_pair.add_argument("--direction", choices=["en-tr", "tr-en"], default="en-tr")
    p_pair.add_argument("--glossary", help="Optional JSON/CSV/TSV glossary file.")
    p_pair.add_argument("--config", help="Optional .lqa-guard.json policy file.")
    p_pair.add_argument("--format", choices=["text", "json", "md", "csv", "html", "sarif", "github"], default="text")
    p_pair.add_argument("--fail-on", choices=["critical", "major", "minor"], default=None)
    p_pair.add_argument("--min-score", type=float, default=None)

    p_init = sub.add_parser("init-glossary", help="Write a starter EN->TR glossary JSON file.")
    p_init.add_argument("output", nargs="?", default="glossary_en_tr.json")

    p_cfg = sub.add_parser("init-config", help="Write a starter .lqa-guard.json policy file.")
    p_cfg.add_argument("output", nargs="?", default=".lqa-guard.json")

    p_ui = sub.add_parser("ui", help="Launch the interactive local web studio UI in your browser.")
    p_ui.add_argument("--host", default="127.0.0.1")
    p_ui.add_argument("--port", type=int, default=8765)
    p_ui.add_argument("--no-browser", action="store_true", help="Do not auto-open the browser.")

    return parser


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)

    if args.command == "ui":
        serve_ui(host=args.host, port=args.port, open_browser=not args.no_browser)
        return 0

    if args.command == "init-glossary":
        out = Path(args.output)
        out.write_text(json.dumps(SAMPLE_GLOSSARY, ensure_ascii=False, indent=2), encoding="utf-8")
        print(f"Wrote starter glossary to {out}")
        return 0

    if args.command == "init-config":
        out = Path(args.output)
        out.write_text(json.dumps(SAMPLE_CONFIG, ensure_ascii=False, indent=2), encoding="utf-8")
        print(f"Wrote starter config to {out}")
        return 0

    if args.command == "fix":
        cfg = _load_config(args.config, args.input)
        return _run_fix_file(
            Path(args.input),
            Path(args.output) if args.output else None,
            args.direction,
            args.dry_run,
            cfg.allowlist_terms if cfg else None,
        )

    if args.command == "check-pair":
        cfg = _load_config(args.config)
        gloss = load_glossary(args.glossary) if args.glossary else None
        report = audit_segments(
            [Segment(segment_id="pair-0001", source=args.source, target=args.target)],
            direction=args.direction,
            glossary=gloss,
            config=cfg,
        )
        print(_render(report, args.format, file_label="inline-pair"))
        fail_on = args.fail_on or (cfg.fail_on if cfg else None)
        min_score = args.min_score if args.min_score is not None else (cfg.min_score if cfg else None)
        return _compute_exit_code(report, fail_on, min_score)

    cfg = _load_config(args.config, args.input)
    direction = args.direction or (cfg.direction if cfg else "en-tr")
    report = audit_file(
        args.input,
        target_path=args.target,
        direction=direction,
        glossary_path=args.glossary,
        config=cfg,
    )
    rendered = _render(report, args.format, file_label=args.input)
    if args.output:
        Path(args.output).write_text(rendered, encoding="utf-8")
        print(f"Report written to {args.output} ({report.status}, score={report.quality_score}/100, pass_rate={report.pass_rate}%)")
    else:
        print(rendered)
    fail_on = args.fail_on or (cfg.fail_on if cfg else None)
    min_score = args.min_score if args.min_score is not None else (cfg.min_score if cfg else None)
    return _compute_exit_code(report, fail_on, min_score)


if __name__ == "__main__":
    sys.exit(main())

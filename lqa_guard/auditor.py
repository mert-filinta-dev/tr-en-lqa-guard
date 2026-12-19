"""Audit orchestrator connecting parsers, configs, and checks."""

from __future__ import annotations

from pathlib import Path
from typing import Any

from .checks import (
    check_consistency,
    check_empty_target,
    check_glossary,
    check_length_and_ui_bounds,
    check_newlines,
    check_numbers_and_currency,
    check_placeholders,
    check_spacing_and_punctuation,
    check_tags_and_entities,
    check_turkish_quality,
    check_urls_and_emails,
)
from .config import AuditConfig
from .models import AuditReport, Issue, Segment
from .parsers import load_glossary, load_segments


def _apply_policy(
    raw_issues: list[Issue],
    disabled: set[str],
    overrides: dict[str, Any],
) -> list[Issue]:
    filtered: list[Issue] = []
    for issue in raw_issues:
        if issue.rule in disabled:
            continue
        if issue.rule in overrides:
            filtered.append(
                Issue(
                    segment_id=issue.segment_id,
                    rule=issue.rule,
                    severity=overrides[issue.rule],
                    category=issue.category,
                    message=issue.message,
                    source_excerpt=issue.source_excerpt,
                    target_excerpt=issue.target_excerpt,
                    suggestion=issue.suggestion,
                )
            )
        else:
            filtered.append(issue)
    return filtered


def audit_segments(
    segments: list[Segment],
    direction: str = "en-tr",
    glossary: dict[str, dict[str, Any]] | None = None,
    config: AuditConfig | None = None,
) -> AuditReport:
    """Run all deterministic LQA checks across a list of segments."""
    cfg = config or AuditConfig(direction=direction)
    eff_direction = direction or cfg.direction
    if eff_direction not in {"en-tr", "tr-en"}:
        raise ValueError(f"Invalid direction '{eff_direction}'. Expected 'en-tr' or 'tr-en'.")

    gloss = glossary or {}
    issues: list[Issue] = []
    dirty_ids: set[str] = set()
    total_words = 0

    for seg in segments:
        total_words += len(seg.source.split())
        seg_disabled = cfg.disabled_rules | set(seg.ignore_rules)

        empty = _apply_policy(check_empty_target(seg), seg_disabled, cfg.severity_overrides)
        if empty:
            issues.extend(empty)
            dirty_ids.add(seg.segment_id)
            continue

        raw: list[Issue] = []
        raw.extend(check_placeholders(seg))
        raw.extend(check_tags_and_entities(seg))
        raw.extend(check_urls_and_emails(seg))
        raw.extend(check_numbers_and_currency(seg, eff_direction))
        raw.extend(check_newlines(seg))
        raw.extend(
            check_turkish_quality(
                seg,
                eff_direction,
                allowlist=cfg.allowlist_terms,
                enable_calques=cfg.enable_calque_checks,
            )
        )
        raw.extend(
            check_length_and_ui_bounds(
                seg,
                max_expansion_ratio=cfg.max_expansion_ratio,
                min_length_ratio=cfg.min_length_ratio,
            )
        )
        raw.extend(check_spacing_and_punctuation(seg))
        raw.extend(check_glossary(seg, gloss, eff_direction))

        kept = _apply_policy(raw, seg_disabled, cfg.severity_overrides)
        if kept:
            issues.extend(kept)
            dirty_ids.add(seg.segment_id)

    cons_by_seg = {s.segment_id: set(s.ignore_rules) for s in segments}
    for issue in check_consistency(segments):
        if issue.rule in cfg.disabled_rules or issue.rule in cons_by_seg.get(issue.segment_id, set()):
            continue
        if issue.rule in cfg.severity_overrides:
            issue = Issue(
                segment_id=issue.segment_id,
                rule=issue.rule,
                severity=cfg.severity_overrides[issue.rule],
                category=issue.category,
                message=issue.message,
                source_excerpt=issue.source_excerpt,
                target_excerpt=issue.target_excerpt,
                suggestion=issue.suggestion,
            )
        issues.append(issue)
        dirty_ids.add(issue.segment_id)

    clean_count = max(0, len(segments) - len(dirty_ids))
    return AuditReport(
        direction=eff_direction,
        segments_checked=len(segments),
        total_source_words=total_words,
        issues=issues,
        glossary_terms=len(gloss),
        clean_segments=clean_count,
    )


def audit_file(
    source_path: str | Path,
    target_path: str | Path | None = None,
    direction: str = "en-tr",
    glossary_path: str | Path | None = None,
    config: AuditConfig | None = None,
) -> AuditReport:
    """Load segments (and optional glossary/config) from disk and return an AuditReport."""
    segments = load_segments(source_path, target_path=target_path)
    eff_glossary = glossary_path or (config.glossary_path if config else None)
    glossary = load_glossary(eff_glossary) if eff_glossary else None
    return audit_segments(segments, direction=direction, glossary=glossary, config=config)

"""Audit orchestrator connecting parsers and checks."""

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
from .models import AuditReport, Issue, Segment
from .parsers import load_glossary, load_segments


def audit_segments(
    segments: list[Segment],
    direction: str = "en-tr",
    glossary: dict[str, dict[str, Any]] | None = None,
) -> AuditReport:
    """Run all deterministic LQA checks across a list of segments."""
    if direction not in {"en-tr", "tr-en"}:
        raise ValueError(f"Invalid direction '{direction}'. Expected 'en-tr' or 'tr-en'.")

    gloss = glossary or {}
    issues: list[Issue] = []
    total_words = 0

    for seg in segments:
        total_words += len(seg.source.split())
        empty = check_empty_target(seg)
        if empty:
            issues.extend(empty)
            continue
        issues.extend(check_placeholders(seg))
        issues.extend(check_tags_and_entities(seg))
        issues.extend(check_urls_and_emails(seg))
        issues.extend(check_numbers_and_currency(seg, direction))
        issues.extend(check_newlines(seg))
        issues.extend(check_turkish_quality(seg, direction))
        issues.extend(check_length_and_ui_bounds(seg))
        issues.extend(check_spacing_and_punctuation(seg))
        issues.extend(check_glossary(seg, gloss, direction))

    issues.extend(check_consistency(segments))

    return AuditReport(
        direction=direction,
        segments_checked=len(segments),
        total_source_words=total_words,
        issues=issues,
        glossary_terms=len(gloss),
    )


def audit_file(
    source_path: str | Path,
    target_path: str | Path | None = None,
    direction: str = "en-tr",
    glossary_path: str | Path | None = None,
) -> AuditReport:
    """Load segments (and optional glossary) from disk and return an AuditReport."""
    segments = load_segments(source_path, target_path=target_path)
    glossary = load_glossary(glossary_path) if glossary_path else None
    return audit_segments(segments, direction=direction, glossary=glossary)

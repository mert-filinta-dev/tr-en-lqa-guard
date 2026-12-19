"""Deterministic EN <-> TR Localization QA checks."""

from __future__ import annotations

import difflib
import re
from collections import Counter, defaultdict
from typing import Any

from .models import Issue, Segment, Severity
from .turkish import (
    SUSPICIOUS_ASCII_TR_I_RE,
    find_ascii_turkish_typos,
    find_missing_apostrophes,
    find_mt_calques,
    find_untranslated_english_tokens,
    has_broken_combining_dot,
    tr_lower,
)

PLACEHOLDER_RE = re.compile(
    r"\{\{[^{}\s]+\}\}"
    r"|\{[A-Za-z0-9_.:-]+\}"
    r"|%\([A-Za-z0-9_]+\)[sdifuxX]"
    r"|%(?:\d+\$)?[sdifuxX]"
)

HTML_TAG_RE = re.compile(r"</?[A-Za-z][A-Za-z0-9]*(?:\s+[^<>]*)?/?>")
HTML_ENTITY_RE = re.compile(r"&[A-Za-z#][A-Za-z0-9#]*;")
URL_RE = re.compile(r"https?://[^\s<>)\"']+")
EMAIL_RE = re.compile(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}")
NUMBER_RE = re.compile(r"(?<![A-Za-z0-9_])(\d+(?:[.,]\d+)*)(?![A-Za-z0-9_])")
CURRENCY_RE = re.compile(r"(?:USD|EUR|TRY|USDT|USDC|BTC|ETH|\$|€|₺|£)")
DOUBLE_SPACE_RE = re.compile(r"(?<!^) {2,}")
SPACE_BEFORE_PUNCT_RE = re.compile(r"\s+[,.;:!?](?!\w)")


def _excerpt(text: str, max_len: int = 110) -> str:
    flat = text.replace("\n", "\\n")
    return flat if len(flat) <= max_len else flat[: max_len - 3] + "..."


def _normalize_digits(raw: str) -> str:
    return re.sub(r"[.,]", "", raw)


def check_empty_target(seg: Segment) -> list[Issue]:
    if seg.source.strip() and not seg.target.strip():
        return [
            Issue(
                segment_id=seg.segment_id,
                rule="empty-target",
                severity=Severity.CRITICAL,
                category="completeness",
                message="Target translation is empty for non-empty source.",
                source_excerpt=_excerpt(seg.source),
                target_excerpt="",
            )
        ]
    return []


def check_placeholders(seg: Segment) -> list[Issue]:
    src = Counter(PLACEHOLDER_RE.findall(seg.source))
    tgt = Counter(PLACEHOLDER_RE.findall(seg.target))
    if src == tgt:
        return []
    missing = list((src - tgt).elements())
    extra = list((tgt - src).elements())
    parts = []
    if missing:
        parts.append(f"missing {missing}")
    if extra:
        parts.append(f"unexpected {extra}")
    return [
        Issue(
            segment_id=seg.segment_id,
            rule="placeholder-mismatch",
            severity=Severity.CRITICAL,
            category="integrity",
            message=f"Placeholder mismatch: {'; '.join(parts)}.",
            source_excerpt=_excerpt(seg.source),
            target_excerpt=_excerpt(seg.target),
            suggestion="Preserve all format variables verbatim in the target string.",
        )
    ]


def check_tags_and_entities(seg: Segment) -> list[Issue]:
    issues: list[Issue] = []
    src_tags = Counter(re.sub(r"\s+", " ", t).strip() for t in HTML_TAG_RE.findall(seg.source))
    tgt_tags = Counter(re.sub(r"\s+", " ", t).strip() for t in HTML_TAG_RE.findall(seg.target))
    if src_tags != tgt_tags:
        missing = list((src_tags - tgt_tags).elements())
        extra = list((tgt_tags - src_tags).elements())
        issues.append(
            Issue(
                segment_id=seg.segment_id,
                rule="html-tag-mismatch",
                severity=Severity.CRITICAL,
                category="integrity",
                message=f"HTML/XML tag mismatch: missing={missing}, extra={extra}.",
                source_excerpt=_excerpt(seg.source),
                target_excerpt=_excerpt(seg.target),
            )
        )

    src_ent = Counter(HTML_ENTITY_RE.findall(seg.source))
    tgt_ent = Counter(HTML_ENTITY_RE.findall(seg.target))
    if src_ent != tgt_ent:
        issues.append(
            Issue(
                segment_id=seg.segment_id,
                rule="html-entity-mismatch",
                severity=Severity.MAJOR,
                category="integrity",
                message=f"HTML entity mismatch: source={dict(src_ent)}, target={dict(tgt_ent)}.",
                source_excerpt=_excerpt(seg.source),
                target_excerpt=_excerpt(seg.target),
            )
        )
    return issues

def check_urls_and_emails(seg: Segment) -> list[Issue]:
    issues: list[Issue] = []
    src_urls = Counter(URL_RE.findall(seg.source))
    tgt_urls = Counter(URL_RE.findall(seg.target))
    if src_urls != tgt_urls:
        issues.append(
            Issue(
                segment_id=seg.segment_id,
                rule="url-mismatch",
                severity=Severity.CRITICAL,
                category="integrity",
                message=f"URL mismatch: missing={list((src_urls - tgt_urls).elements())}, extra={list((tgt_urls - src_urls).elements())}.",
                source_excerpt=_excerpt(seg.source),
                target_excerpt=_excerpt(seg.target),
            )
        )

    src_emails = Counter(EMAIL_RE.findall(seg.source))
    tgt_emails = Counter(EMAIL_RE.findall(seg.target))
    if src_emails != tgt_emails:
        issues.append(
            Issue(
                segment_id=seg.segment_id,
                rule="email-mismatch",
                severity=Severity.CRITICAL,
                category="integrity",
                message=f"Email mismatch: missing={list((src_emails - tgt_emails).elements())}, extra={list((tgt_emails - src_emails).elements())}.",
                source_excerpt=_excerpt(seg.source),
                target_excerpt=_excerpt(seg.target),
            )
        )
    return issues

def check_numbers_and_currency(seg: Segment, direction: str) -> list[Issue]:
    issues: list[Issue] = []
    src_no_ph = PLACEHOLDER_RE.sub("", URL_RE.sub("", seg.source))
    tgt_no_ph = PLACEHOLDER_RE.sub("", URL_RE.sub("", seg.target))

    src_nums = Counter(_normalize_digits(n) for n in NUMBER_RE.findall(src_no_ph))
    tgt_nums = Counter(_normalize_digits(n) for n in NUMBER_RE.findall(tgt_no_ph))
    if src_nums != tgt_nums:
        missing = list((src_nums - tgt_nums).elements())
        extra = list((tgt_nums - src_nums).elements())
        issues.append(
            Issue(
                segment_id=seg.segment_id,
                rule="number-mismatch",
                severity=Severity.MAJOR,
                category="accuracy",
                message=f"Numeric mismatch: missing={missing}, extra={extra}.",
                source_excerpt=_excerpt(seg.source),
                target_excerpt=_excerpt(seg.target),
                suggestion="Verify digits and locale separators (EN: 1,250.50 vs TR: 1.250,50).",
            )
        )

    if direction == "en-tr":
        en_style = re.findall(r"\b\d{1,3}(?:,\d{3})+\.\d+\b", tgt_no_ph)
        if en_style:
            issues.append(
                Issue(
                    segment_id=seg.segment_id,
                    rule="tr-number-format",
                    severity=Severity.MINOR,
                    category="locale",
                    message=f"English-style number format found in Turkish target: {en_style}.",
                    source_excerpt=_excerpt(seg.source),
                    target_excerpt=_excerpt(seg.target),
                    suggestion="Use Turkish separators: dot for thousands and comma for decimals (e.g., 1.250,50).",
                )
            )
        if re.search(r"\b\d+(?:[.,]\d+)?%", tgt_no_ph):
            issues.append(
                Issue(
                    segment_id=seg.segment_id,
                    rule="tr-percent-position",
                    severity=Severity.MINOR,
                    category="locale",
                    message="Percent sign appears after the number in Turkish target.",
                    source_excerpt=_excerpt(seg.source),
                    target_excerpt=_excerpt(seg.target),
                    suggestion="In Turkish typography, place '%' before the number (e.g., %25).",
                )
            )

    src_cur = Counter(CURRENCY_RE.findall(src_no_ph))
    tgt_cur = Counter(CURRENCY_RE.findall(tgt_no_ph))
    if src_cur and not tgt_cur:
        issues.append(
            Issue(
                segment_id=seg.segment_id,
                rule="currency-missing",
                severity=Severity.MAJOR,
                category="accuracy",
                message=f"Currency symbol/code from source ({list(src_cur.keys())}) missing in target.",
                source_excerpt=_excerpt(seg.source),
                target_excerpt=_excerpt(seg.target),
            )
        )
    return issues

def check_newlines(seg: Segment) -> list[Issue]:
    src_nl = seg.source.count("\n")
    tgt_nl = seg.target.count("\n")
    if src_nl != tgt_nl:
        return [
            Issue(
                segment_id=seg.segment_id,
                rule="newline-mismatch",
                severity=Severity.MINOR,
                category="formatting",
                message=f"Line break count differs (source={src_nl}, target={tgt_nl}).",
                source_excerpt=_excerpt(seg.source),
                target_excerpt=_excerpt(seg.target),
            )
        ]
    return []


def check_turkish_quality(
    seg: Segment,
    direction: str,
    allowlist: set[str] | None = None,
    enable_calques: bool = True,
) -> list[Issue]:
    if direction != "en-tr":
        return []
    issues: list[Issue] = []

    if has_broken_combining_dot(seg.target):
        issues.append(
            Issue(
                segment_id=seg.segment_id,
                rule="tr-combining-dot",
                severity=Severity.MAJOR,
                category="orthography",
                message="Broken Unicode combining dot ('i\\u0307') detected from ASCII lowercasing of 'İ'.",
                source_excerpt=_excerpt(seg.source),
                target_excerpt=_excerpt(seg.target),
                suggestion="Normalize Turkish casing using İ->i and I->ı rules (strip U+0307).",
            )
        )

    bad_i = SUSPICIOUS_ASCII_TR_I_RE.findall(seg.target)
    if bad_i:
        issues.append(
            Issue(
                segment_id=seg.segment_id,
                rule="tr-dotted-i-casing",
                severity=Severity.MAJOR,
                category="orthography",
                message=f"Suspicious Turkish I/İ casing detected: {bad_i}.",
                source_excerpt=_excerpt(seg.source),
                target_excerpt=_excerpt(seg.target),
                suggestion="Check Turkish dotted/dotless capital letter rules (İ vs I).",
            )
        )

    typos = find_ascii_turkish_typos(seg.target, allowlist=allowlist)
    if typos:
        pairs = ", ".join(f"{w} -> {s}" for w, s in typos[:4])
        issues.append(
            Issue(
                segment_id=seg.segment_id,
                rule="tr-missing-diacritics",
                severity=Severity.MINOR,
                category="orthography",
                message=f"Possible missing Turkish diacritics: {pairs}.",
                source_excerpt=_excerpt(seg.source),
                target_excerpt=_excerpt(seg.target),
                suggestion="Restore proper Turkish characters (ç, ğ, ı, İ, ö, ş, ü).",
            )
        )

    ap_hits = find_missing_apostrophes(seg.target)
    if ap_hits:
        pairs = ", ".join(f"{w} -> {s}" for w, s in ap_hits[:4])
        issues.append(
            Issue(
                segment_id=seg.segment_id,
                rule="tr-missing-apostrophe",
                severity=Severity.MINOR,
                category="orthography",
                message=f"Missing Turkish apostrophe on proper noun/acronym: {pairs}.",
                source_excerpt=_excerpt(seg.source),
                target_excerpt=_excerpt(seg.target),
                suggestion="Separate case suffixes from proper nouns and acronyms with an apostrophe (e.g., İstanbul'da, API'yi).",
            )
        )

    if enable_calques:
        for calque, advice in find_mt_calques(seg.source, seg.target):
            issues.append(
                Issue(
                    segment_id=seg.segment_id,
                    rule="tr-mt-calque",
                    severity=Severity.MAJOR,
                    category="fluency",
                    message=f"Literal machine-translation calque detected: '{calque}'.",
                    source_excerpt=_excerpt(seg.source),
                    target_excerpt=_excerpt(seg.target),
                    suggestion=advice,
                )
            )

    if (
        len(seg.source.split()) >= 3
        and seg.source.strip().lower() == seg.target.strip().lower()
        and not URL_RE.fullmatch(seg.source.strip())
    ):
        issues.append(
            Issue(
                segment_id=seg.segment_id,
                rule="untranslated-segment",
                severity=Severity.CRITICAL,
                category="completeness",
                message="Target string is identical to English source.",
                source_excerpt=_excerpt(seg.source),
                target_excerpt=_excerpt(seg.target),
            )
        )
    else:
        leaks = find_untranslated_english_tokens(seg.source, seg.target, allowlist=allowlist)
        if leaks:
            issues.append(
                Issue(
                    segment_id=seg.segment_id,
                    rule="english-leak",
                    severity=Severity.MAJOR,
                    category="fluency",
                    message=f"Untranslated English UI token(s) in Turkish target: {leaks}.",
                    source_excerpt=_excerpt(seg.source),
                    target_excerpt=_excerpt(seg.target),
                )
            )
    return issues

def check_length_and_ui_bounds(
    seg: Segment,
    max_expansion_ratio: float = 2.3,
    min_length_ratio: float = 0.35,
) -> list[Issue]:
    issues: list[Issue] = []
    if seg.max_length is not None and len(seg.target) > seg.max_length:
        issues.append(
            Issue(
                segment_id=seg.segment_id,
                rule="max-length-exceeded",
                severity=Severity.MAJOR,
                category="formatting",
                message=f"Target length {len(seg.target)} exceeds max_length {seg.max_length}.",
                source_excerpt=_excerpt(seg.source),
                target_excerpt=_excerpt(seg.target),
            )
        )

    src_len = len(seg.source.strip())
    tgt_len = len(seg.target.strip())
    if src_len >= 20 and tgt_len > 0:
        ratio = tgt_len / src_len
        if ratio > max_expansion_ratio:
            issues.append(
                Issue(
                    segment_id=seg.segment_id,
                    rule="length-expansion",
                    severity=Severity.MINOR,
                    category="formatting",
                    message=f"Target is {ratio:.2f}x longer than source ({tgt_len} vs {src_len} chars).",
                    source_excerpt=_excerpt(seg.source),
                    target_excerpt=_excerpt(seg.target),
                )
            )
        elif ratio < min_length_ratio:
            issues.append(
                Issue(
                    segment_id=seg.segment_id,
                    rule="possible-truncation",
                    severity=Severity.MAJOR,
                    category="completeness",
                    message=f"Target is only {ratio:.2f}x of source length ({tgt_len} vs {src_len} chars) — possible truncation.",
                    source_excerpt=_excerpt(seg.source),
                    target_excerpt=_excerpt(seg.target),
                )
            )
    return issues

def check_spacing_and_punctuation(seg: Segment) -> list[Issue]:
    issues: list[Issue] = []
    if seg.source and seg.target:
        if seg.source[0] != " " and seg.target.startswith(" "):
            issues.append(
                Issue(
                    segment_id=seg.segment_id,
                    rule="leading-space",
                    severity=Severity.MINOR,
                    category="formatting",
                    message="Unexpected leading whitespace in target.",
                    source_excerpt=_excerpt(seg.source),
                    target_excerpt=_excerpt(seg.target),
                )
            )
        if seg.source[-1] != " " and seg.target.endswith(" "):
            issues.append(
                Issue(
                    segment_id=seg.segment_id,
                    rule="trailing-space",
                    severity=Severity.MINOR,
                    category="formatting",
                    message="Unexpected trailing whitespace in target.",
                    source_excerpt=_excerpt(seg.source),
                    target_excerpt=_excerpt(seg.target),
                )
            )
    if DOUBLE_SPACE_RE.search(seg.target):
        issues.append(
            Issue(
                segment_id=seg.segment_id,
                rule="double-space",
                severity=Severity.MINOR,
                category="formatting",
                message="Double space detected in target string.",
                source_excerpt=_excerpt(seg.source),
                target_excerpt=_excerpt(seg.target),
            )
        )
    if SPACE_BEFORE_PUNCT_RE.search(seg.target):
        issues.append(
            Issue(
                segment_id=seg.segment_id,
                rule="space-before-punctuation",
                severity=Severity.MINOR,
                category="formatting",
                message="Whitespace before punctuation mark in target.",
                source_excerpt=_excerpt(seg.source),
                target_excerpt=_excerpt(seg.target),
            )
        )
    src_end = seg.source.rstrip()[-1:] if seg.source.rstrip() else ""
    tgt_end = seg.target.rstrip()[-1:] if seg.target.rstrip() else ""
    if src_end in {"?", "!"} and tgt_end != src_end:
        issues.append(
            Issue(
                segment_id=seg.segment_id,
                rule="punctuation-mismatch",
                severity=Severity.MINOR,
                category="formatting",
                message=f"Terminal punctuation mismatch (source ends with '{src_end}', target ends with '{tgt_end}').",
                source_excerpt=_excerpt(seg.source),
                target_excerpt=_excerpt(seg.target),
            )
        )
    return issues

def check_glossary(seg: Segment, glossary: dict[str, dict[str, Any]], direction: str) -> list[Issue]:
    if not glossary:
        return []
    issues: list[Issue] = []
    src_low = tr_lower(seg.source) if direction == "tr-en" else seg.source.lower()
    tgt_low = tr_lower(seg.target) if direction == "en-tr" else seg.target.lower()

    for key, rule in glossary.items():
        pattern = re.compile(rf"\b{re.escape(key)}\b")
        if not pattern.search(src_low):
            continue
        preferred: list[str] = rule.get("preferred", [])
        forbidden: list[str] = rule.get("forbidden", [])

        for bad in forbidden:
            bad_low = tr_lower(bad) if direction == "en-tr" else bad.lower()
            if bad_low and bad_low in tgt_low:
                issues.append(
                    Issue(
                        segment_id=seg.segment_id,
                        rule="glossary-forbidden",
                        severity=Severity.MAJOR,
                        category="terminology",
                        message=f"Forbidden term '{bad}' used for source term '{rule['source']}'.",
                        source_excerpt=_excerpt(seg.source),
                        target_excerpt=_excerpt(seg.target),
                        suggestion=f"Use preferred term(s): {', '.join(preferred)}" if preferred else "",
                    )
                )

        if preferred:
            matched = False
            for pref in preferred:
                pref_low = tr_lower(pref) if direction == "en-tr" else pref.lower()
                if pref_low and pref_low in tgt_low:
                    matched = True
                    break
            if not matched:
                issues.append(
                    Issue(
                        segment_id=seg.segment_id,
                        rule="glossary-missing",
                        severity=Severity.MAJOR,
                        category="terminology",
                        message=f"Source term '{rule['source']}' missing approved translation ({' / '.join(preferred)}).",
                        source_excerpt=_excerpt(seg.source),
                        target_excerpt=_excerpt(seg.target),
                        suggestion=f"Include approved term: {preferred[0]}",
                    )
                )
    return issues

def check_consistency(segments: list[Segment]) -> list[Issue]:
    by_source: dict[str, dict[str, list[str]]] = defaultdict(lambda: defaultdict(list))
    for seg in segments:
        src_norm = seg.source.strip()
        tgt_norm = seg.target.strip()
        if not src_norm or not tgt_norm:
            continue
        by_source[src_norm][tgt_norm].append(seg.segment_id)

    issues: list[Issue] = []
    for src_norm, variants in by_source.items():
        if len(variants) <= 1:
            continue
        sorted_variants = sorted(variants.items(), key=lambda kv: -len(kv[1]))
        canonical, _ = sorted_variants[0]
        for alt_target, ids in sorted_variants[1:]:
            for sid in ids:
                issues.append(
                    Issue(
                        segment_id=sid,
                        rule="inconsistent-translation",
                        severity=Severity.MINOR,
                        category="consistency",
                        message="Same source text has inconsistent translations across project.",
                        source_excerpt=_excerpt(src_norm),
                        target_excerpt=_excerpt(alt_target),
                        suggestion=f"Align with most frequent translation: {_excerpt(canonical)}",
                    )
                )
    return issues


def check_fuzzy_consistency(segments: list[Segment], max_pairs: int = 250) -> list[Issue]:
    """Flag near-duplicate source strings (>= 0.85 similarity) with very divergent translations (< 0.45)."""
    valid = [(s.segment_id, s.source.strip(), s.target.strip()) for s in segments if len(s.source.strip()) >= 12 and s.target.strip()]
    issues: list[Issue] = []
    seen_pairs: set[tuple[str, str]] = set()
    checked = 0
    for i in range(len(valid)):
        for j in range(i + 1, len(valid)):
            if checked >= max_pairs:
                return issues
            id_a, src_a, tgt_a = valid[i]
            id_b, src_b, tgt_b = valid[j]
            if src_a == src_b or (src_a, src_b) in seen_pairs:
                continue
            checked += 1
            src_sim = difflib.SequenceMatcher(None, src_a.lower(), src_b.lower()).ratio()
            if src_sim >= 0.85:
                tgt_sim = difflib.SequenceMatcher(None, tgt_a.lower(), tgt_b.lower()).ratio()
                if tgt_sim < 0.45:
                    seen_pairs.add((src_a, src_b))
                    issues.append(
                        Issue(
                            segment_id=id_b,
                            rule="fuzzy-inconsistency",
                            severity=Severity.INFO,
                            category="consistency",
                            message=(
                                f"Source is {src_sim:.0%} similar to '{id_a}', "
                                f"but targets are only {tgt_sim:.0%} similar."
                            ),
                            source_excerpt=_excerpt(src_b),
                            target_excerpt=_excerpt(tgt_b),
                            suggestion=f"Compare with '{id_a}': {_excerpt(tgt_a)}",
                        )
                    )
    return issues

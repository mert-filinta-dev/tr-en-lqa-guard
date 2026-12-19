"""Safe, deterministic auto-fix engine for mechanical EN <-> TR LQA issues."""

from __future__ import annotations

import re
from dataclasses import dataclass, field

from .turkish import (
    ACRONYM_APOSTROPHE_RE,
    ASCII_TYPO_MAP,
    COMBINING_DOT_ABOVE,
    EXEMPT_ASCII_WORDS,
    PROPER_NOUN_APOSTROPHE_RE,
    WORD_RE,
    tr_upper,
)

# Tokens that must NEVER be altered during auto-fixing (URLs, emails, placeholders, HTML tags)
_PROTECTED_RE = re.compile(
    r"https?://[^\s<>)\"']+"
    r"|[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}"
    r"|\{\{[^{}\s]+\}\}"
    r"|\{[A-Za-z0-9_.:-]+\}"
    r"|%\([A-Za-z0-9_]+\)[sdifuxX]"
    r"|%(?:\d+\$)?[sdifuxX]"
    r"|</?[A-Za-z][A-Za-z0-9]*(?:\s+[^<>]*)?/?>"
)

_EN_THOUSAND_DEC_RE = re.compile(r"\b(\d{1,3}(?:,\d{3})+)\.(\d+)\b")
_TRAILING_PERCENT_RE = re.compile(r"\b(\d+(?:[.,]\d+)?)%")
_DOUBLE_SPACE_RE = re.compile(r"(?<!^) {2,}")
_SPACE_BEFORE_PUNCT_RE = re.compile(r" +([,.;:!?])(?!\w)")


@dataclass
class FixResult:
    original: str
    fixed: str
    applied: list[str] = field(default_factory=list)

    @property
    def changed(self) -> bool:
        return self.fixed != self.original


def _protect(text: str) -> tuple[str, dict[str, str]]:
    tokens: dict[str, str] = {}

    def repl(m: re.Match[str]) -> str:
        key = f"\x00P{len(tokens)}\x00"
        tokens[key] = m.group(0)
        return key

    return _PROTECTED_RE.sub(repl, text), tokens


def _restore(text: str, tokens: dict[str, str]) -> str:
    for k, v in tokens.items():
        text = text.replace(k, v)
    return text


def autofix_text(
    source: str,
    target: str,
    direction: str = "en-tr",
    allowlist: set[str] | None = None,
) -> FixResult:
    """Safely fix deterministic mechanical issues in `target` without altering meaning or tokens."""
    applied: list[str] = []
    if not target:
        return FixResult(original=target, fixed=target, applied=applied)

    text, tokens = _protect(target)

    # 1. Broken combining dot (e.g., 'İ'.lower() -> 'i\u0307')
    if COMBINING_DOT_ABOVE in text:
        new_text = text.replace("i" + COMBINING_DOT_ABOVE, "i").replace(COMBINING_DOT_ABOVE, "")
        if new_text != text:
            text = new_text
            applied.append("tr-combining-dot")

    # 2. High-confidence Turkish diacritics
    if direction == "en-tr":
        extra_allow = allowlist or set()
        diacritic_changed = False

        def fix_word(m: re.Match[str]) -> str:
            nonlocal diacritic_changed
            w = m.group(0)
            key = w.lower()
            if key in EXEMPT_ASCII_WORDS or key in extra_allow or key not in ASCII_TYPO_MAP:
                return w
            rep = ASCII_TYPO_MAP[key]
            if w[0].isupper() and rep[0].islower():
                rep = tr_upper(rep[0]) + rep[1:]
            if rep != w:
                diacritic_changed = True
                return rep
            return w

        text = WORD_RE.sub(fix_word, text)
        if diacritic_changed:
            applied.append("tr-missing-diacritics")

        # 2b. Missing apostrophe on proper nouns / acronyms (İstanbulda -> İstanbul'da, APIyi -> API'yi)
        ap_changed = False

        def fix_ap(m: re.Match[str]) -> str:
            nonlocal ap_changed
            ap_changed = True
            return f"{m.group(1)}'{m.group(2)}"

        text = PROPER_NOUN_APOSTROPHE_RE.sub(fix_ap, text)
        text = ACRONYM_APOSTROPHE_RE.sub(fix_ap, text)
        if ap_changed:
            applied.append("tr-missing-apostrophe")

        # 3. English-style thousands/decimal numbers -> Turkish style (1,250.50 -> 1.250,50)
        def fix_num(m: re.Match[str]) -> str:
            whole = m.group(1).replace(",", ".")
            frac = m.group(2)
            return f"{whole},{frac}"

        new_text = _EN_THOUSAND_DEC_RE.sub(fix_num, text)
        if new_text != text:
            text = new_text
            applied.append("tr-number-format")

        # 4. Trailing percent -> leading percent (2.5% -> %2,5)
        def fix_pct(m: re.Match[str]) -> str:
            return "%" + m.group(1).replace(".", ",")

        new_text = _TRAILING_PERCENT_RE.sub(fix_pct, text)
        if new_text != text:
            text = new_text
            applied.append("tr-percent-position")

    # 5. Spacing & punctuation hygiene
    new_text = _DOUBLE_SPACE_RE.sub(" ", text)
    if new_text != text:
        text = new_text
        applied.append("double-space")

    new_text = _SPACE_BEFORE_PUNCT_RE.sub(r"\1", text)
    if new_text != text:
        text = new_text
        applied.append("space-before-punctuation")

    if source and source[0] != " " and text.startswith(" "):
        text = text.lstrip(" ")
        applied.append("leading-space")
    if source and source[-1] != " " and text.endswith(" "):
        text = text.rstrip(" ")
        applied.append("trailing-space")

    restored = _restore(text, tokens)
    return FixResult(original=target, fixed=restored, applied=applied)

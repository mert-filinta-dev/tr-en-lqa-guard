# tr-en-lqa-guard

**Zero-dependency Turkish ↔ English Localization QA & AI Output Auditor.**

Deterministic, fast, CI-ready quality checks built specifically for **EN↔TR** product localization, crypto/SaaS support copy, gettext catalogs, and LLM evaluation datasets — using **only the Python standard library**.

[![CI](https://github.com/mert-filinta-dev/tr-en-lqa-guard/actions/workflows/ci.yml/badge.svg)](https://github.com/mert-filinta-dev/tr-en-lqa-guard/actions/workflows/ci.yml)
![Python 3.10+](https://img.shields.io/badge/python-3.10%2B-blue)
![Dependencies: Zero](https://img.shields.io/badge/dependencies-zero-brightgreen)
![License: MIT](https://img.shields.io/badge/license-MIT-green)

---

## Why This Exists

Generic translation linters miss Turkish-specific bugs:
- **Broken Unicode casing (`İ`.lower() → `i\u0307`)** from ASCII-first pipelines
- **Missing diacritics** (`islem`, `odeme`, `cuzdan`, `cekim`, `guvenlik`) in formal UI copy
- **Turkish number & percent typography** (`1,250.50` instead of `1.250,50`, `2.5%` instead of `%2.5`)
- **Agglutinative glossary matching** (`cüzdan` matching `cüzdanınıza` without false positives)
- **Untranslated English UI tokens** leaking into Turkish strings

`tr-en-lqa-guard` catches all of these alongside core structural checks (`{placeholders}`, HTML/XML tags, entities, URLs, emails, newlines, truncation, spacing, and cross-segment consistency) and outputs an **MQM-inspired Quality Score (0–100)**.

---

## Checks Performed

| Rule | Severity | Category | What It Catches |
|---|---|---|---|
| `empty-target` | `critical` | completeness | Non-empty source with empty translation |
| `untranslated-segment` | `critical` | completeness | Multi-word English source copied verbatim into TR |
| `placeholder-mismatch` | `critical` | integrity | `{name}`, `{{var}}`, `%s`, `%(key)s`, `%1$d` mismatch |
| `html-tag-mismatch` | `critical` | integrity | Dropped or altered HTML/XML tags |
| `url-mismatch` / `email-mismatch` | `critical` | integrity | Missing or modified URLs and emails |
| `number-mismatch` / `currency-missing` | `major` | accuracy | Dropped digits or missing currency codes/symbols |
| `tr-combining-dot` | `major` | orthography | Broken `i\u0307` from ASCII lowercasing of `İ` |
| `tr-dotted-i-casing` | `major` | orthography | Suspicious Turkish `I/İ` capital casing |
| `english-leak` | `major` | fluency | Untranslated English UI words left in Turkish |
| `glossary-forbidden` / `glossary-missing` | `major` | terminology | Forbidden calques or missing approved terms (root-aware) |
| `possible-truncation` / `max-length-exceeded` | `major` | completeness | Severe shrinking or UI max-length overflow |
| `html-entity-mismatch` | `major` | integrity | Dropped or altered `&amp;`, `&nbsp;`, etc. |
| `tr-missing-diacritics` | `minor` | orthography | High-confidence missing Turkish characters (`çğıİöşü`) |
| `tr-number-format` / `tr-percent-position` | `minor` | locale | EN-style decimals (`1,250.50`) or trailing `%` (`25%`) |
| `inconsistent-translation` | `minor` | consistency | Same source string translated differently across file |
| `newline-mismatch`, `double-space`, `leading/trailing-space`, `space-before-punctuation`, `punctuation-mismatch`, `length-expansion` | `minor` | formatting | Layout, whitespace, and punctuation parity issues |

---

## Quick Start

```bash
# Audit an example EN->TR crypto support dataset with glossary
python -m lqa_guard audit examples/crypto_support_en_tr.jsonl \
  --glossary examples/crypto_glossary.json

# Export a Markdown report for PR/client review
python -m lqa_guard audit examples/crypto_support_en_tr.jsonl \
  --glossary examples/crypto_glossary.json \
  --format md --output report.md

# Audit split nested i18n JSON bundles
python -m lqa_guard audit locales/en.json --target locales/tr.json \
  --fail-on critical --min-score 90

# Check a single pair inline (CI / scripts / AI agents)
python -m lqa_guard check-pair \
  --source "Your withdrawal of \$1,250.50 is complete." \
  --target "\$1.250,50 tutarındaki çekim işleminiz tamamlandı." \
  --format json

# Generate a starter glossary
python -m lqa_guard init-glossary glossary_en_tr.json
```

**Supported input formats:** `.json` (list, `{"segments": [...]}`, dict of pairs, or split nested `en.json` + `--target tr.json`), `.jsonl`, `.csv`, `.tsv`, and gettext `.po`.  
**Supported output formats:** `text`, `json`, `md`, `csv`.

---

## Python API

```python
from lqa_guard import Segment, audit_segments

report = audit_segments(
    [
        Segment(
            segment_id="checkout.fee",
            source="Network fee is 2.5% of your withdrawal.",
            target="Ağ ücreti çekim tutarınızın 2.5% kadarıdır.",
        )
    ],
    direction="en-tr",
)

print(report.status, report.quality_score)
for issue in report.issues:
    print(issue.rule, issue.message)
```

---

## Running Tests

```bash
python -m unittest discover -s tests -v
```

---

## Agent Skill Ready

This repository includes a root [`SKILL.md`](SKILL.md) manifest compatible with AI coding agent skill marketplaces (zero dependencies, local CLI execution, < 1 MB zip).

## Author & Contact

Built by **Mert Buğra Filinta** — Computer Engineering student (MTÜ '28), EN↔TR Localization QA & Python Tooling.  
- Email: `24242401032@ozal.edu.tr`
- LinkedIn: [Mert Buğra Filinta](https://www.linkedin.com/in/mert-bu%C4%9Fra-filinta-8319233a8/)
- GitHub: [@mert-filinta-dev](https://github.com/mert-filinta-dev)

## License

MIT

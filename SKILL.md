---
name: tr-en-lqa-guard
description: Zero-dependency Turkish <-> English Localization QA and AI output auditor. Checks placeholders, HTML tags, URLs/emails, numbers, currency, Turkish I/İ/ı/i casing, missing diacritics, English leaks, glossary terms, length bounds, spacing, and consistency, outputting MQM-style quality scores (0-100) in text, JSON, Markdown, or CSV.
---

# tr-en-lqa-guard

Deterministic, zero-dependency Python tool for auditing **Turkish ↔ English** translations, UI i18n bundles, and LLM outputs.

## Requirements

- **Python 3.10+** (standard library only — zero external packages, no API keys required)

## Commands

### Audit a localization file (`.json`, `.jsonl`, `.csv`, `.tsv`, `.po`)
```bash
python -m lqa_guard audit path/to/strings.jsonl --direction en-tr --glossary path/to/glossary.json --format json
```

### Audit split nested i18n JSON files (`en.json` vs `tr.json`)
```bash
python -m lqa_guard audit en.json --target tr.json --direction en-tr --format md --output report.md
```

### Check a single source/target string pair
```bash
python -m lqa_guard check-pair --source "Your withdrawal of \$1,250.50 to {addr} is complete." --target "Cüzdan {addr} adresine \$1.250,50 çekim işleminiz tamamlandı." --format json
```

### Generate a starter EN→TR glossary
```bash
python -m lqa_guard init-glossary glossary_en_tr.json
```

### CI Gate Flags
- `--fail-on critical|major|minor` — exit with status `1` if any issue at or above the threshold is found
- `--min-score 90` — exit with status `1` if the MQM-style quality score falls below the threshold
- `--format text|json|md|csv` — select output format

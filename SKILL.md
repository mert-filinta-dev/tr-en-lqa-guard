---
name: tr-en-lqa-guard
description: Zero-dependency Turkish <-> English Localization QA, Auto-Fix, and interactive HTML/SARIF audit platform. Checks placeholders, HTML tags, URLs/emails, numbers, currency, Turkish I/İ/ı/i casing, missing diacritics, MT calques, English leaks, glossary terms, length bounds, spacing, and consistency. Outputs MQM scores (0-100) in terminal, JSON, Markdown, CSV, interactive HTML dashboard, SARIF 2.1.0, and GitHub Actions annotations.
---

# tr-en-lqa-guard (v3.0)

Deterministic, zero-dependency Python platform for auditing **and safely auto-fixing** Turkish ↔ English translations, **XLIFF/TMX CAT files**, mobile i18n bundles (`.json`, `.xml`, `.strings`, `.po`), recursive directories, and LLM evaluation pairs (`.jsonl`, `.csv`, `.tsv`).

## Requirements

- **Python 3.10+** (standard library only — zero external packages, no API keys)

## Commands

### Launch interactive local Web Studio UI
```bash
python -m lqa_guard ui --port 8765
```

### Audit & generate an interactive offline HTML dashboard
```bash
python -m lqa_guard audit path/to/strings.jsonl --glossary path/to/glossary.json --format html --output report.html
```

### Safely auto-fix mechanical Turkish LQA issues (`--dry-run` preview or write)
```bash
python -m lqa_guard fix path/to/strings.jsonl --dry-run
python -m lqa_guard fix path/to/strings.jsonl --output strings.fixed.jsonl
```

### Audit split nested JSON, Android `strings.xml`, or iOS `.strings`
```bash
python -m lqa_guard audit en.json --target tr.json --format sarif --output report.sarif
python -m lqa_guard audit values/strings.xml --target values-tr/strings.xml --format github
```

### Check a single pair inline
```bash
python -m lqa_guard check-pair --source "Fee is 2.5% on \$1,250.50." --target "Ücret \$1.250,50 üzerinde %2,5 olur." --format json
```

### Initialize project policy & glossary templates
```bash
python -m lqa_guard init-config .lqa-guard.json
python -m lqa_guard init-glossary glossary_en_tr.json
```

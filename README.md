# tr-en-lqa-guard v3.0

**Zero-dependency Turkish ↔ English Localization QA, Auto-Fix & Web Studio Platform.**

Audit, score, auto-fix, and ship **EN↔TR** product localization, **XLIFF/TMX CAT files**, mobile app strings, crypto/SaaS support copy, gettext catalogs, and LLM evaluation outputs — using **only the Python standard library**.

[![CI](https://github.com/mert-filinta-dev/tr-en-lqa-guard/actions/workflows/ci.yml/badge.svg)](https://github.com/mert-filinta-dev/tr-en-lqa-guard/actions/workflows/ci.yml)
![Python 3.10+](https://img.shields.io/badge/python-3.10%2B-blue)
![Dependencies: Zero](https://img.shields.io/badge/dependencies-zero-brightgreen)
![Formats: 9 Input / 7 Output](https://img.shields.io/badge/formats-9%20in%20%2F%207%20out-purple)
![License: MIT](https://img.shields.io/badge/license-MIT-green)

---

## What's New in v3.0

- **Enterprise CAT Formats (`.xliff`, `.xlf`, `.tmx`)** — Native parsers for **XLIFF 1.2 / 2.0** and **TMX 1.4** translation memories (Trados, MemoQ, Phrase, Crowdin, Lokalise, OneForma workflows).
- **Turkish Proper-Noun & Acronym Apostrophe Check + Auto-Fix (`tr-missing-apostrophe`)** — Catches and fixes missing apostrophes (`İstanbulda → İstanbul'da`, `Bitgetde → Bitget'de`, `APIyi → API'yi`, `PDFyi → PDF'yi`).
- **Fuzzy Near-Duplicate Consistency Check (`fuzzy-inconsistency`)** — Uses stdlib sequence similarity to flag near-identical sources (`>= 85%`) with wildly divergent targets.
- **Recursive Directory Audits** — Pass a whole folder (`python -m lqa_guard audit locales/`) to audit every supported file at once.
- **20+ Turkish MT Calque Rules** — Expanded coverage for literal machine-translation pitfalls (`daha fazla oku`, `değişiklikleri kurtar`, `diğer elde`, `şarj et` in billing, etc.).
- **Upgraded Web Studio v3.0 (`lqa-guard ui`)** — Accepts `.xliff`/`.xlf`/`.tmx`/`.xml`/`.strings`, one-click **Düzeltilmiş JSONL İndir**, and **Dark / Light theme toggle**.

## What's New in v2.1

- **Live Local Web Studio (`lqa-guard ui`)** — Interactive zero-dependency localhost web app (`http://127.0.0.1:8765`) with **single-pair**, **batch JSONL**, and **file upload** modes, live **Audit**, safe **Auto-Fix** with before/after diffs, instant re-audit, and one-click HTML/JSON/CSV/Markdown/SARIF downloads.

## What's New in v2.0

- **Interactive Offline HTML Dashboard (`--format html`)** — Dark-theme single-file report with MQM KPI cards, category breakdown bars, severity filters, live search, side-by-side `SRC`/`TGT` diff cards, and one-click JSON/CSV export.
- **Safe Auto-Fix Engine (`lqa-guard fix`)** — Deterministically repairs `i\u0307` combining dots, high-confidence missing Turkish diacritics, EN→TR number separators (`1,250.50 → 1.250,50`), percent sign placement (`2.5% → %2,5`), and whitespace/punctuation while **protecting URLs, emails, HTML tags, and placeholders**.
- **Enterprise CI Integration (`--format sarif`, `--format github`)** — Emit **SARIF 2.1.0** for GitHub Code Scanning or native `::error` / `::warning` workflow annotations on PRs.
- **Project Policy Config (`.lqa-guard.json`) & Inline Suppressions (`ignore_rules`)** — Auto-discovered config with rule toggles, allowlists, severity overrides, and score thresholds.
- **Turkish MT Calque Detector (`tr-mt-calque`)** — Catches literal machine-translation pitfalls (`özel politika`, `bilet gönder`, `bir bakış al`, `duyu yap`, `bedava mahkeme`, etc.).
- **Mobile Localization Parsers** — Native **Android `strings.xml`** and **Apple iOS `.strings`** support alongside `.json`, `.jsonl`, `.csv`, `.tsv`, and `.po`.

---

## Quick Start

```bash
# 1. Run full audit + interactive HTML dashboard
python -m lqa_guard audit examples/crypto_support_en_tr.jsonl \
  --glossary examples/crypto_glossary.json \
  --format html --output examples/sample_dashboard.html

# 2. Preview safe auto-fixes without modifying files
python -m lqa_guard fix examples/crypto_support_en_tr.jsonl --dry-run

# 3. Generate GitHub Code Scanning SARIF or PR annotations
python -m lqa_guard audit examples/crypto_support_en_tr.jsonl --format sarif --output report.sarif
python -m lqa_guard audit examples/crypto_support_en_tr.jsonl --format github

# 4. Audit mobile or nested web bundles
python -m lqa_guard audit locales/en.json --target locales/tr.json --fail-on critical --min-score 90
python -m lqa_guard audit values/strings.xml --target values-tr/strings.xml
python -m lqa_guard audit en.lproj/Localizable.strings --target tr.lproj/Localizable.strings

# 5. Bootstrap config & glossary files
python -m lqa_guard init-config .lqa-guard.json
python -m lqa_guard init-glossary glossary_en_tr.json
```

---

## Supported Formats

- **Input:** `.json` (list, `{"segments": [...]}`, dict of pairs, or split nested `en.json` + `--target tr.json`), `.jsonl`, `.csv`, `.tsv`, gettext `.po`, **Android `strings.xml`**, **Apple iOS `.strings`**
- **Output:** `text`, `json`, `md`, `csv`, **`html`** (interactive dashboard), **`sarif`** (2.1.0), **`github`** (workflow annotations)

---

## Rule Matrix

| Rule | Severity | Category | Auto-Fix | What It Catches |
|---|---|---|---|---|
| `empty-target` | `critical` | completeness | — | Empty translation for non-empty source |
| `untranslated-segment` | `critical` | completeness | — | Multi-word English source copied verbatim into TR |
| `placeholder-mismatch` | `critical` | integrity | — | `{name}`, `{{var}}`, `%s`, `%(key)s`, `%1$d` mismatch |
| `html-tag-mismatch` | `critical` | integrity | — | Dropped or altered HTML/XML tags |
| `url-mismatch` / `email-mismatch` | `critical` | integrity | — | Missing or altered URLs and emails |
| `number-mismatch` / `currency-missing` | `major` | accuracy | — | Dropped digits or missing currency symbols/codes |
| `tr-combining-dot` | `major` | orthography | ✅ | Broken `i\u0307` from ASCII lowercasing of `İ` |
| `tr-dotted-i-casing` | `major` | orthography | — | Suspicious Turkish `I/İ` capital casing |
| `tr-mt-calque` | `major` | fluency | — | Literal EN→TR machine-translation calques |
| `english-leak` | `major` | fluency | — | Untranslated English UI tokens in Turkish |
| `glossary-forbidden` / `glossary-missing` | `major` | terminology | — | Forbidden terms or missing approved root forms |
| `possible-truncation` / `max-length-exceeded` | `major` | completeness | — | Severe shrinking or UI max-length overflow |
| `html-entity-mismatch` | `major` | integrity | — | Dropped or altered `&amp;`, `&nbsp;`, etc. |
| `tr-missing-diacritics` | `minor` | orthography | ✅ | High-confidence missing Turkish characters (`çğıİöşü`) |
| `tr-number-format` / `tr-percent-position` | `minor` | locale | ✅ | EN decimals (`1,250.50`) or trailing `%` (`2.5%`) |
| `inconsistent-translation` | `minor` | consistency | — | Same source translated differently across project |
| `newline-mismatch`, `punctuation-mismatch`, `length-expansion` | `minor` | formatting | — | Layout and sentence-ending parity |
| `double-space`, `leading-space`, `trailing-space`, `space-before-punctuation` | `minor` | formatting | ✅ | Whitespace hygiene |

---

## Python API

```python
from lqa_guard import AuditConfig, Segment, audit_segments, autofix_text

# 1. Safe auto-fix before auditing
fix = autofix_text(
    source="Your withdrawal of $1,250.50 (2.5% fee) is complete.",
    target=" Cuzdan 1,250.50  (2.5%) cekim isleminiz tamamlandi . ",
)
print(fix.fixed, fix.applied)

# 2. Policy-driven MQM audit
cfg = AuditConfig(allowlist_terms={"dashboard"}, enable_calque_checks=True)
report = audit_segments(
    [Segment("s-1", "Please submit a ticket.", "Lütfen bilet gönder.")],
    direction="en-tr",
    config=cfg,
)
print(report.status, report.quality_score, report.pass_rate)
```

---

## Tests

```bash
python -m unittest discover -s tests -v
```

## Agent Skill Marketplace Ready

Includes a root [`SKILL.md`](SKILL.md) manifest ready for AI agent skill marketplaces (zero dependencies, local CLI, ~30 KB zip).

## Author & Contact

**Mert Buğra Filinta** — Computer Engineering student (MTÜ '28), EN↔TR Localization QA & Python Tooling.  
- Email: `24242401032@ozal.edu.tr`
- LinkedIn: [Mert Buğra Filinta](https://www.linkedin.com/in/mert-bu%C4%9Fra-filinta-8319233a8/)
- GitHub: [@mert-filinta-dev](https://github.com/mert-filinta-dev)

## License

MIT

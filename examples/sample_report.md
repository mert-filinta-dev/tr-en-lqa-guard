# LQA Audit Report (EN-TR)

**Status:** `FAIL` | **MQM Quality Score:** **9.9 / 100** | **Clean Pass Rate:** **26.7%**

| Metric | Value |
|---|---|
| Segments checked | 15 (4 clean) |
| Source words | 91 |
| Glossary terms | 5 |
| Critical / Major / Minor | 4 / 9 / 4 |
| Total penalty | 82.0 |

## Findings

| Severity | Segment | Rule | Category | Message | Suggestion |
|---|---|---|---|---|---|
| `critical` | `auth.missing_placeholder` | `placeholder-mismatch` | integrity | Placeholder mismatch: missing ['{code}']. | Preserve all format variables verbatim in the target string. |
| `minor` | `wallet.withdraw_bad_tr` | `tr-number-format` | locale | English-style number format found in Turkish target: ['1,250.50']. | Use Turkish separators: dot for thousands and comma for decimals (e.g., 1.250,50). |
| `major` | `wallet.withdraw_bad_tr` | `currency-missing` | accuracy | Currency symbol/code from source (['$']) missing in target. |  |
| `minor` | `wallet.withdraw_bad_tr` | `tr-missing-diacritics` | orthography | Possible missing Turkish diacritics: Cuzdan -> Cüzdan, cekim -> çekim, isleminiz -> işleminiz, tamamlandi -> tamamlandı. | Restore proper Turkish characters (ç, ğ, ı, İ, ö, ş, ü). |
| `major` | `wallet.withdraw_bad_tr` | `glossary-forbidden` | terminology | Forbidden term 'cuzdan' used for source term 'wallet'. | Use preferred term(s): cüzdan |
| `major` | `wallet.withdraw_bad_tr` | `glossary-missing` | terminology | Source term 'wallet' missing approved translation (cüzdan). | Include approved term: cüzdan |
| `major` | `wallet.withdraw_bad_tr` | `glossary-forbidden` | terminology | Forbidden term 'cekim' used for source term 'withdrawal'. | Use preferred term(s): çekim, para çekme |
| `major` | `wallet.withdraw_bad_tr` | `glossary-missing` | terminology | Source term 'withdrawal' missing approved translation (çekim / para çekme). | Include approved term: çekim |
| `minor` | `wallet.fee_percent` | `tr-percent-position` | locale | Percent sign appears after the number in Turkish target. | In Turkish typography, place '%' before the number (e.g., %25). |
| `critical` | `wallet.tag_broken` | `html-tag-mismatch` | integrity | HTML/XML tag mismatch: missing=['<b>', '</b>'], extra=[]. |  |
| `critical` | `ui.untranslated` | `untranslated-segment` | completeness | Target string is identical to English source. |  |
| `major` | `ui.english_leak` | `english-leak` | fluency | Untranslated English UI token(s) in Turkish target: ['balance', 'verification']. |  |
| `major` | `ui.combining_dot` | `tr-combining-dot` | orthography | Broken Unicode combining dot ('i\u0307') detected from ASCII lowercasing of 'İ'. | Normalize Turkish casing using İ->i and I->ı rules (strip U+0307). |
| `major` | `support.calque_ticket` | `tr-mt-calque` | fluency | Literal machine-translation calque detected: 'bilet gönder'. | Prefer 'destek talebi oluştur' over literal 'bilet gönder'. |
| `major` | `legal.calque_privacy` | `tr-mt-calque` | fluency | Literal machine-translation calque detected: 'özel politika'. | Use 'gizlilik politikası' instead of literal 'özel politika'. |
| `critical` | `support.link_missing` | `url-mismatch` | integrity | URL mismatch: missing=['https://help.example.com'], extra=[]. |  |
| `minor` | `ui.button_save_b` | `inconsistent-translation` | consistency | Same source text has inconsistent translations across project. | Align with most frequent translation: Değişiklikleri kaydet |
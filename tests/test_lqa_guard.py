"""Comprehensive unit tests for tr-en-lqa-guard."""

from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path

from lqa_guard import Segment, Severity, audit_file, audit_segments
from lqa_guard.cli import main as cli_main
from lqa_guard.parsers import load_glossary, load_segments
from lqa_guard.reporters import format_csv, format_json, format_markdown, format_terminal
from lqa_guard.turkish import has_broken_combining_dot, tr_lower, tr_upper


class TurkishHelpersTests(unittest.TestCase):
    def test_tr_lower_and_upper(self) -> None:
        self.assertEqual(tr_lower("İSTANBUL IŞIK"), "istanbul ışık")
        self.assertEqual(tr_upper("istanbul ışık"), "İSTANBUL IŞIK")

    def test_detects_broken_combining_dot(self) -> None:
        self.assertTrue(has_broken_combining_dot("İ".lower()))
        self.assertFalse(has_broken_combining_dot(tr_lower("İSTANBUL")))


class CoreChecksTests(unittest.TestCase):
    def test_clean_segment_passes_with_perfect_score(self) -> None:
        report = audit_segments(
            [
                Segment(
                    segment_id="ok-1",
                    source="Hello {name}, your withdrawal of $1,250.50 is complete.",
                    target="Merhaba {name}, $1.250,50 tutarındaki çekim işleminiz tamamlandı.",
                )
            ],
            direction="en-tr",
        )
        self.assertEqual(report.status, "PASS")
        self.assertEqual(report.issues, [])
        self.assertEqual(report.quality_score, 100.0)

    def test_empty_target_is_critical(self) -> None:
        report = audit_segments([Segment("e-1", "Confirm email", "   ")])
        self.assertEqual(report.status, "FAIL")
        self.assertEqual(report.issues[0].rule, "empty-target")
        self.assertEqual(report.issues[0].severity, Severity.CRITICAL)

    def test_placeholder_mismatch_detected(self) -> None:
        report = audit_segments(
            [Segment("p-1", "Hi {user}, code: {code}", "Merhaba {user}, kod gönderildi.")]
        )
        rules = {i.rule for i in report.issues}
        self.assertIn("placeholder-mismatch", rules)
        self.assertEqual(report.status, "FAIL")

    def test_printf_and_mustache_placeholders(self) -> None:
        report = audit_segments(
            [Segment("p-2", "Loaded %d items for {{org}}", "{{org}} için %s öğe yüklendi")]
        )
        self.assertIn("placeholder-mismatch", {i.rule for i in report.issues})

    def test_html_tag_and_entity_mismatch(self) -> None:
        report = audit_segments(
            [Segment("h-1", "Click <b>Save</b> &amp; exit", "Kaydet ve çık")]
        )
        rules = {i.rule for i in report.issues}
        self.assertIn("html-tag-mismatch", rules)
        self.assertIn("html-entity-mismatch", rules)

    def test_url_and_email_mismatch(self) -> None:
        report = audit_segments(
            [
                Segment(
                    "u-1",
                    "Visit https://example.com or email support@example.com",
                    "Sitemizi ziyaret edin veya destek ekibine yazın",
                )
            ]
        )
        rules = {i.rule for i in report.issues}
        self.assertIn("url-mismatch", rules)
        self.assertIn("email-mismatch", rules)

    def test_number_currency_and_turkish_locale_rules(self) -> None:
        report = audit_segments(
            [
                Segment(
                    "n-1",
                    "Fee is 2.5% on $1,250.50.",
                    "Ücret 1,250.50 üzerinde 2.5% olur.",
                )
            ],
            direction="en-tr",
        )
        rules = {i.rule for i in report.issues}
        self.assertIn("tr-number-format", rules)
        self.assertIn("tr-percent-position", rules)
        self.assertIn("currency-missing", rules)

    def test_newline_mismatch(self) -> None:
        report = audit_segments([Segment("nl-1", "Line 1\nLine 2", "Satır 1 Satır 2")])
        self.assertIn("newline-mismatch", {i.rule for i in report.issues})

    def test_turkish_combining_dot_and_diacritics(self) -> None:
        report = audit_segments(
            [Segment("tr-1", "Transaction complete.", "i\u0307slem guvenlik odeme basarili.")]
        )
        rules = {i.rule for i in report.issues}
        self.assertIn("tr-combining-dot", rules)
        self.assertIn("tr-missing-diacritics", rules)

    def test_untranslated_and_english_leak(self) -> None:
        r_full = audit_segments(
            [Segment("u-full", "Please verify your account settings.", "Please verify your account settings.")]
        )
        self.assertIn("untranslated-segment", {i.rule for i in r_full.issues})

        r_leak = audit_segments(
            [Segment("u-leak", "Your account balance is ready.", "Hesap balance hazır.")]
        )
        self.assertIn("english-leak", {i.rule for i in r_leak.issues})

    def test_glossary_preferred_and_forbidden(self) -> None:
        gloss = {
            "wallet": {"source": "wallet", "preferred": ["cüzdan"], "forbidden": ["cuzdan"]},
        }
        report = audit_segments(
            [Segment("g-1", "Open your wallet.", "Cuzdan adresinizi açın.")],
            direction="en-tr",
            glossary=gloss,
        )
        rules = {i.rule for i in report.issues}
        self.assertIn("glossary-forbidden", rules)
        self.assertIn("glossary-missing", rules)

    def test_glossary_agglutinative_turkish_suffix_match(self) -> None:
        gloss = {
            "wallet": {"source": "wallet", "preferred": ["cüzdan"], "forbidden": ["cuzdan"]},
        }
        report = audit_segments(
            [Segment("g-2", "Open your wallet.", "Cüzdanınızı açın.")],
            direction="en-tr",
            glossary=gloss,
        )
        self.assertEqual(report.issues, [])

    def test_length_and_truncation(self) -> None:
        report = audit_segments(
            [
                Segment("l-1", "Save now", "Değişiklikleri hemen şimdi kaydet", max_length=15),
                Segment(
                    "l-2",
                    "This is a detailed confirmation message sent to your registered inbox.",
                    "Tamam.",
                ),
            ]
        )
        rules = {i.rule for i in report.issues}
        self.assertIn("max-length-exceeded", rules)
        self.assertIn("possible-truncation", rules)

    def test_spacing_and_punctuation(self) -> None:
        report = audit_segments([Segment("s-1", "Are you sure?", " Emin  misiniz .")])
        rules = {i.rule for i in report.issues}
        self.assertIn("leading-space", rules)
        self.assertIn("double-space", rules)
        self.assertIn("space-before-punctuation", rules)
        self.assertIn("punctuation-mismatch", rules)

    def test_consistency_check(self) -> None:
        report = audit_segments(
            [
                Segment("c-1", "Save changes", "Değişiklikleri kaydet"),
                Segment("c-2", "Save changes", "Değişiklikleri kaydet"),
                Segment("c-3", "Save changes", "Değişiklikleri sakla"),
            ]
        )
        incons = [i for i in report.issues if i.rule == "inconsistent-translation"]
        self.assertEqual(len(incons), 1)
        self.assertEqual(incons[0].segment_id, "c-3")

    def test_tr_en_direction(self) -> None:
        report = audit_segments(
            [Segment("te-1", "Lütfen {code} kodunu girin.", "Please enter the code.")],
            direction="tr-en",
        )
        self.assertIn("placeholder-mismatch", {i.rule for i in report.issues})


class ParsersReportersCliTests(unittest.TestCase):
    def test_split_nested_json_files(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            en = Path(td) / "en.json"
            tr = Path(td) / "tr.json"
            en.write_text(json.dumps({"nav": {"home": "Home", "help": "Help center"}}), encoding="utf-8")
            tr.write_text(json.dumps({"nav": {"home": "Ana Sayfa", "help": ""}}), encoding="utf-8")
            segs = load_segments(en, target_path=tr)
            self.assertEqual(len(segs), 2)
            report = audit_file(en, target_path=tr)
            self.assertEqual(report.status, "FAIL")

    def test_csv_and_po_parsers(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            csv_p = Path(td) / "strings.csv"
            csv_p.write_text("id,source,target\n1,Hello {n},Merhaba {n}\n", encoding="utf-8")
            self.assertEqual(len(load_segments(csv_p)), 1)

            po_p = Path(td) / "messages.po"
            po_p.write_text(
                'msgid "Save changes"\nmsgstr "Değişiklikleri kaydet"\n\n'
                'msgid "Cancel"\nmsgstr "İptal"\n',
                encoding="utf-8",
            )
            po_segs = load_segments(po_p)
            self.assertEqual(len(po_segs), 2)
            self.assertEqual(po_segs[0].target, "Değişiklikleri kaydet")

    def test_glossary_csv_loader(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            g = Path(td) / "gloss.csv"
            g.write_text("source,preferred,forbidden\nwallet,cüzdan,cuzdan\n", encoding="utf-8")
            loaded = load_glossary(g)
            self.assertEqual(loaded["wallet"]["preferred"], ["cüzdan"])
            self.assertEqual(loaded["wallet"]["forbidden"], ["cuzdan"])

    def test_all_reporters_produce_valid_output(self) -> None:
        report = audit_segments([Segment("r-1", "Hi {x}", "Merhaba")])
        self.assertIn("tr-en-lqa-guard", format_terminal(report))
        self.assertEqual(json.loads(format_json(report))["status"], "FAIL")
        self.assertIn("# LQA Audit Report", format_markdown(report))
        self.assertIn("segment_id,severity,rule", format_csv(report))

    def test_cli_exit_codes(self) -> None:
        code_fail = cli_main(
            [
                "check-pair",
                "--source",
                "Code: {code}",
                "--target",
                "Kod gönderildi",
                "--fail-on",
                "critical",
                "--format",
                "json",
            ]
        )
        self.assertEqual(code_fail, 1)

        code_pass = cli_main(
            [
                "check-pair",
                "--source",
                "Code: {code}",
                "--target",
                "Kod: {code}",
                "--fail-on",
                "critical",
            ]
        )
        self.assertEqual(code_pass, 0)

    def test_cli_init_glossary(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            out = Path(td) / "g.json"
            self.assertEqual(cli_main(["init-glossary", str(out)]), 0)
            data = json.loads(out.read_text(encoding="utf-8"))
            self.assertIn("terms", data)


if __name__ == "__main__":
    unittest.main()

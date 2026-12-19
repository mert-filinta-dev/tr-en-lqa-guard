"""Comprehensive unit tests for tr-en-lqa-guard v2.0."""

from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path

from lqa_guard import AuditConfig, Segment, Severity, audit_directory, audit_file, audit_segments, autofix_text
from lqa_guard.cli import main as cli_main
from lqa_guard.parsers import load_glossary, load_segments
from lqa_guard.reporters import (
    format_csv,
    format_github_annotations,
    format_html,
    format_json,
    format_markdown,
    format_sarif,
    format_terminal,
)
from lqa_guard.turkish import find_missing_apostrophes, find_mt_calques, has_broken_combining_dot, tr_lower, tr_upper
from lqa_guard.web import create_server


class TurkishHelpersTests(unittest.TestCase):
    def test_tr_lower_and_upper(self) -> None:
        self.assertEqual(tr_lower("İSTANBUL IŞIK"), "istanbul ışık")
        self.assertEqual(tr_upper("istanbul ışık"), "İSTANBUL IŞIK")

    def test_detects_broken_combining_dot(self) -> None:
        self.assertTrue(has_broken_combining_dot("İ".lower()))
        self.assertFalse(has_broken_combining_dot(tr_lower("İSTANBUL")))

    def test_detects_mt_calques(self) -> None:
        hits = find_mt_calques("Please read our privacy policy.", "Lütfen özel politika metnini okuyun.")
        self.assertTrue(len(hits) >= 1)
        self.assertIn("gizlilik politikası", hits[0][1])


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
        self.assertEqual(report.pass_rate, 100.0)

    def test_empty_target_is_critical(self) -> None:
        report = audit_segments([Segment("e-1", "Confirm email", "   ")])
        self.assertEqual(report.status, "FAIL")
        self.assertEqual(report.issues[0].rule, "empty-target")
        self.assertEqual(report.issues[0].severity, Severity.CRITICAL)

    def test_placeholder_mismatch_detected(self) -> None:
        report = audit_segments([Segment("p-1", "Hi {user}, code: {code}", "Merhaba {user}, kod gönderildi.")])
        self.assertIn("placeholder-mismatch", {i.rule for i in report.issues})
        self.assertEqual(report.status, "FAIL")

    def test_printf_and_mustache_placeholders(self) -> None:
        report = audit_segments([Segment("p-2", "Loaded %d items for {{org}}", "{{org}} için %s öğe yüklendi")])
        self.assertIn("placeholder-mismatch", {i.rule for i in report.issues})

    def test_html_tag_and_entity_mismatch(self) -> None:
        report = audit_segments([Segment("h-1", "Click <b>Save</b> &amp; exit", "Kaydet ve çık")])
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
            [Segment("n-1", "Fee is 2.5% on $1,250.50.", "Ücret 1,250.50 üzerinde 2.5% olur.")],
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
        report = audit_segments([Segment("tr-1", "Transaction complete.", "i\u0307slem guvenlik odeme basarili.")])
        rules = {i.rule for i in report.issues}
        self.assertIn("tr-combining-dot", rules)
        self.assertIn("tr-missing-diacritics", rules)

    def test_calque_detection_and_toggle(self) -> None:
        seg = Segment("cq-1", "Please submit a ticket.", "Lütfen bilet gönder.")
        r_on = audit_segments([seg], config=AuditConfig(enable_calque_checks=True))
        self.assertIn("tr-mt-calque", {i.rule for i in r_on.issues})
        r_off = audit_segments([seg], config=AuditConfig(enable_calque_checks=False))
        self.assertNotIn("tr-mt-calque", {i.rule for i in r_off.issues})

    def test_untranslated_and_english_leak(self) -> None:
        r_full = audit_segments(
            [Segment("u-full", "Please verify your account settings.", "Please verify your account settings.")]
        )
        self.assertIn("untranslated-segment", {i.rule for i in r_full.issues})

        r_leak = audit_segments([Segment("u-leak", "Your account balance is ready.", "Hesap balance hazır.")])
        self.assertIn("english-leak", {i.rule for i in r_leak.issues})

    def test_glossary_preferred_forbidden_and_suffix(self) -> None:
        gloss = {"wallet": {"source": "wallet", "preferred": ["cüzdan"], "forbidden": ["cuzdan"]}}
        r_bad = audit_segments([Segment("g-1", "Open your wallet.", "Cuzdan adresinizi açın.")], glossary=gloss)
        self.assertIn("glossary-forbidden", {i.rule for i in r_bad.issues})
        self.assertIn("glossary-missing", {i.rule for i in r_bad.issues})

        r_ok = audit_segments([Segment("g-2", "Open your wallet.", "Cüzdanınızı açın.")], glossary=gloss)
        self.assertEqual(r_ok.issues, [])

    def test_length_and_truncation(self) -> None:
        report = audit_segments(
            [
                Segment("l-1", "Save now", "Değişiklikleri hemen şimdi kaydet", max_length=15),
                Segment("l-2", "This is a detailed confirmation message sent to your registered inbox.", "Tamam."),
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

    def test_config_disable_override_and_inline_ignore(self) -> None:
        cfg = AuditConfig(
            disabled_rules={"tr-percent-position"},
            allowlist_terms={"dashboard"},
            severity_overrides={"double-space": Severity.MAJOR},
        )
        segs = [
            Segment("p-1", "Open dashboard with 2% fee", "Dashboard ekranı  2% ücret."),
            Segment("p-2", "Click <b>OK</b>", "Tamam", ignore_rules=("html-tag-mismatch",)),
        ]
        report = audit_segments(segs, config=cfg)
        by_rule = {i.rule: i for i in report.issues}
        self.assertNotIn("tr-percent-position", by_rule)
        self.assertNotIn("english-leak", by_rule)
        self.assertNotIn("html-tag-mismatch", by_rule)
        self.assertEqual(by_rule["double-space"].severity, Severity.MAJOR)


class AutoFixTests(unittest.TestCase):
    def test_autofix_repairs_mechanical_bugs_and_protects_tokens(self) -> None:
        res = autofix_text(
            "Visit https://example.com/islem with {addr} for $1,250.50 (2.5% fee).",
            " Cuzdan {addr} ile 1,250.50 (2.5%) i\u0307slem  tamamlandi . https://example.com/islem ",
            direction="en-tr",
        )
        self.assertTrue(res.changed)
        self.assertIn("Cüzdan", res.fixed)
        self.assertIn("{addr}", res.fixed)
        self.assertIn("https://example.com/islem", res.fixed)
        self.assertIn("1.250,50", res.fixed)
        self.assertIn("%2,5", res.fixed)
        self.assertIn("işlem", res.fixed)
        self.assertIn("tamamlandı.", res.fixed)
        self.assertNotIn("  ", res.fixed)
        self.assertFalse(res.fixed.startswith(" "))
        self.assertFalse(res.fixed.endswith(" "))

    def test_cli_fix_dry_run_and_write(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            src = Path(td) / "data.jsonl"
            out = Path(td) / "fixed.jsonl"
            src.write_text(
                json.dumps({"id": "1", "source": "Wallet fee 2.5%", "target": "Cuzdan ucreti  2.5% ."}) + "\n",
                encoding="utf-8",
            )
            self.assertEqual(cli_main(["fix", str(src), "--dry-run"]), 0)
            self.assertIn("Cuzdan", src.read_text(encoding="utf-8"))

            self.assertEqual(cli_main(["fix", str(src), "--output", str(out)]), 0)
            fixed_obj = json.loads(out.read_text(encoding="utf-8").strip())
            self.assertEqual(fixed_obj["target"], "Cüzdan ücreti %2,5.")


class ParsersReportersCliTests(unittest.TestCase):
    def test_split_nested_json_files(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            en = Path(td) / "en.json"
            tr = Path(td) / "tr.json"
            en.write_text(json.dumps({"nav": {"home": "Home", "help": "Help center"}}), encoding="utf-8")
            tr.write_text(json.dumps({"nav": {"home": "Ana Sayfa", "help": ""}}), encoding="utf-8")
            self.assertEqual(len(load_segments(en, target_path=tr)), 2)
            self.assertEqual(audit_file(en, target_path=tr).status, "FAIL")

    def test_android_xml_and_ios_strings_parsers(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            en_xml = Path(td) / "en.xml"
            tr_xml = Path(td) / "tr.xml"
            en_xml.write_text(
                '<resources><string name="ok">Confirm</string>'
                '<string name="brand" translatable="false">MyApp</string></resources>',
                encoding="utf-8",
            )
            tr_xml.write_text('<resources><string name="ok">Onayla</string></resources>', encoding="utf-8")
            xml_segs = load_segments(en_xml, target_path=tr_xml)
            self.assertEqual(len(xml_segs), 1)
            self.assertEqual(xml_segs[0].target, "Onayla")

            en_ios = Path(td) / "en.strings"
            tr_ios = Path(td) / "tr.strings"
            en_ios.write_text('"btn_save" = "Save";\n', encoding="utf-8")
            tr_ios.write_text('"btn_save" = "Kaydet";\n', encoding="utf-8")
            ios_segs = load_segments(en_ios, target_path=tr_ios)
            self.assertEqual(len(ios_segs), 1)
            self.assertEqual(ios_segs[0].target, "Kaydet")

    def test_csv_po_and_glossary_parsers(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            csv_p = Path(td) / "strings.csv"
            csv_p.write_text("id,source,target\n1,Hello {n},Merhaba {n}\n", encoding="utf-8")
            self.assertEqual(len(load_segments(csv_p)), 1)

            po_p = Path(td) / "messages.po"
            po_p.write_text(
                'msgid "Save changes"\nmsgstr "Değişiklikleri kaydet"\n\nmsgid "Cancel"\nmsgstr "İptal"\n',
                encoding="utf-8",
            )
            self.assertEqual(len(load_segments(po_p)), 2)

            g = Path(td) / "gloss.csv"
            g.write_text("source,preferred,forbidden\nwallet,cüzdan,cuzdan\n", encoding="utf-8")
            loaded = load_glossary(g)
            self.assertEqual(loaded["wallet"]["preferred"], ["cüzdan"])

    def test_all_reporters_including_html_sarif_github(self) -> None:
        report = audit_segments([Segment("r-1", "Hi {x}", "Merhaba")])
        self.assertIn("tr-en-lqa-guard", format_terminal(report))
        self.assertEqual(json.loads(format_json(report))["status"], "FAIL")
        self.assertIn("# LQA Audit Report", format_markdown(report))
        self.assertIn("segment_id,severity,rule", format_csv(report))

        html_out = format_html(report)
        self.assertIn("<!DOCTYPE html>", html_out)
        self.assertIn("placeholder-mismatch", html_out)

        sarif_obj = json.loads(format_sarif(report, file_uri="en.json"))
        self.assertEqual(sarif_obj["version"], "2.1.0")
        self.assertEqual(len(sarif_obj["runs"][0]["results"]), 1)

        gh_out = format_github_annotations(report, file_label="tr.json")
        self.assertTrue(gh_out.startswith("::error file=tr.json,title=[placeholder-mismatch] r-1::"))

    def test_cli_init_commands_and_exit_codes(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            g = Path(td) / "g.json"
            c = Path(td) / "c.json"
            self.assertEqual(cli_main(["init-glossary", str(g)]), 0)
            self.assertEqual(cli_main(["init-config", str(c)]), 0)
            loaded = AuditConfig.from_file(c)
            self.assertTrue(loaded.enable_calque_checks)

        self.assertEqual(
            cli_main(["check-pair", "--source", "Code: {code}", "--target", "Kod gönderildi", "--fail-on", "critical"]),
            1,
        )
        self.assertEqual(
            cli_main(["check-pair", "--source", "Code: {code}", "--target", "Kod: {code}", "--fail-on", "critical"]),
            0,
        )


class WebStudioTests(unittest.TestCase):
    def test_web_ui_endpoints(self) -> None:
        import threading
        import urllib.request

        server = create_server(host="127.0.0.1", port=0)
        port = server.server_port
        t = threading.Thread(target=server.serve_forever, daemon=True)
        t.start()
        try:
            html_page = urllib.request.urlopen(f"http://127.0.0.1:{port}/").read().decode("utf-8")
            self.assertIn("tr-en-lqa-guard Studio", html_page)

            health = json.loads(urllib.request.urlopen(f"http://127.0.0.1:{port}/api/health").read().decode("utf-8"))
            self.assertEqual(health["status"], "ok")

            req = urllib.request.Request(
                f"http://127.0.0.1:{port}/api/audit",
                data=json.dumps(
                    {
                        "mode": "pair",
                        "direction": "en-tr",
                        "source": "Code: {code}",
                        "target": "Cuzdan kod gonderildi",
                    }
                ).encode("utf-8"),
                headers={"Content-Type": "application/json"},
                method="POST",
            )
            audit_res = json.loads(urllib.request.urlopen(req).read().decode("utf-8"))
            self.assertEqual(audit_res["report"]["status"], "FAIL")
            self.assertIn("html", audit_res["exports"])

            fix_req = urllib.request.Request(
                f"http://127.0.0.1:{port}/api/fix",
                data=json.dumps(
                    {
                        "mode": "pair",
                        "direction": "en-tr",
                        "source": "Wallet fee 2.5%",
                        "target": "Cuzdan  2.5% .",
                    }
                ).encode("utf-8"),
                headers={"Content-Type": "application/json"},
                method="POST",
            )
            fix_res = json.loads(urllib.request.urlopen(fix_req).read().decode("utf-8"))
            self.assertEqual(fix_res["changed_count"], 1)
            self.assertEqual(fix_res["fixed_segments"][0]["target"], "Cüzdan %2,5.")
        finally:
            server.shutdown()
            server.server_close()


class V3EnterpriseTests(unittest.TestCase):
    def test_xliff_and_tmx_parsers(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            xlf = Path(td) / "sample.xliff"
            xlf.write_text(
                '<?xml version="1.0" encoding="utf-8"?>'
                '<xliff version="1.2" xmlns="urn:oasis:names:tc:xliff:document:1.2">'
                '<file source-language="en" target-language="tr"><body>'
                '<trans-unit id="tu-1"><source>Hello {name}</source><target>Merhaba {name}</target></trans-unit>'
                '<trans-unit id="tu-2"><source>Code: {code}</source><target>Kod gönderildi</target></trans-unit>'
                '</body></file></xliff>',
                encoding="utf-8",
            )
            segs = load_segments(xlf)
            self.assertEqual(len(segs), 2)
            self.assertEqual(audit_file(xlf).status, "FAIL")

            tmx = Path(td) / "memory.tmx"
            tmx.write_text(
                '<?xml version="1.0" encoding="utf-8"?><tmx version="1.4"><body>'
                '<tu tuid="m1"><tuv xml:lang="en"><seg>Save changes</seg></tuv>'
                '<tuv xml:lang="tr"><seg>Değişiklikleri kaydet</seg></tuv></tu>'
                '</body></tmx>',
                encoding="utf-8",
            )
            tmx_segs = load_segments(tmx)
            self.assertEqual(len(tmx_segs), 1)
            self.assertEqual(tmx_segs[0].target, "Değişiklikleri kaydet")

    def test_turkish_missing_apostrophe_check_and_autofix(self) -> None:
        hits = find_missing_apostrophes("İstanbulda Bitgetde APIyi kullanın.")
        pairs = dict(hits)
        self.assertEqual(pairs["İstanbulda"], "İstanbul'da")
        self.assertEqual(pairs["Bitgetde"], "Bitget'de")
        self.assertEqual(pairs["APIyi"], "API'yi")

        report = audit_segments([Segment("ap-1", "Use API in Istanbul.", "İstanbulda APIyi kullanın.")])
        self.assertIn("tr-missing-apostrophe", {i.rule for i in report.issues})

        fixed = autofix_text("Use API in Istanbul.", "İstanbulda APIyi kullanın.")
        self.assertEqual(fixed.fixed, "İstanbul'da API'yi kullanın.")
        self.assertIn("tr-missing-apostrophe", fixed.applied)

    def test_fuzzy_consistency_check(self) -> None:
        segs = [
            Segment("fz-1", "Please verify your account email address", "Lütfen hesap e-posta adresinizi doğrulayın"),
            Segment("fz-2", "Please verify your account email address!", "İşlem tamamlandı"),
        ]
        report = audit_segments(segs)
        self.assertIn("fuzzy-inconsistency", {i.rule for i in report.issues})

    def test_expanded_mt_calques(self) -> None:
        report = audit_segments(
            [
                Segment("cq-2", "Read more about changes.", "Daha fazla oku."),
                Segment("cq-3", "Please save changes.", "Değişiklikleri kurtar."),
            ]
        )
        calques = [i for i in report.issues if i.rule == "tr-mt-calque"]
        self.assertEqual(len(calques), 2)

    def test_recursive_directory_audit(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            sub = Path(td) / "mobile"
            sub.mkdir()
            (sub / "a.jsonl").write_text(
                json.dumps({"id": "1", "source": "Hi {x}", "target": "Merhaba"}) + "\n", encoding="utf-8"
            )
            (Path(td) / "b.csv").write_text("id,source,target\n2,Save,Kaydet\n", encoding="utf-8")
            report = audit_directory(td)
            self.assertEqual(report.segments_checked, 2)
            self.assertEqual(report.status, "FAIL")
            self.assertTrue(any("mobile/a.jsonl::1" == i.segment_id for i in report.issues))


if __name__ == "__main__":
    unittest.main()

"""Zero-dependency local web studio UI for tr-en-lqa-guard (`lqa-guard ui`)."""

from __future__ import annotations

import json
import tempfile
import threading
import webbrowser
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any

from .auditor import audit_segments
from .autofix import autofix_text
from .config import AuditConfig
from .models import Segment
from .parsers import load_glossary, load_segments
from .reporters import (
    format_csv,
    format_html,
    format_json,
    format_markdown,
    format_sarif,
)

DEMO_SEGMENTS = [
    {
        "id": "auth.verify_email",
        "source": "Please verify your email address {email} within 15 minutes.",
        "target": "Lütfen e-posta adresinizi {email} 15 dakika içinde doğrulayın.",
    },
    {
        "id": "auth.missing_placeholder",
        "source": "Hello {user_name}, your 2FA code is {code}.",
        "target": "Merhaba {user_name}, iki adımlı doğrulama kodunuz gönderildi.",
    },
    {
        "id": "wallet.withdraw_bad_tr",
        "source": "Your withdrawal of $1,250.50 to wallet {addr} is complete.",
        "target": "Cuzdan {addr} adresine 1,250.50 cekim isleminiz tamamlandi.",
    },
    {
        "id": "wallet.fee_percent",
        "source": "Network fee is 2.5% of the withdrawal amount.",
        "target": "Ağ ücreti çekim tutarının 2.5% kadarıdır.",
    },
    {
        "id": "wallet.tag_broken",
        "source": "Click <b>Confirm</b> to approve your deposit.",
        "target": "Para yatırma işlemini onaylamak için Onayla düğmesine tıklayın.",
    },
    {
        "id": "ui.untranslated",
        "source": "Please confirm your security settings before continuing.",
        "target": "Please confirm your security settings before continuing.",
    },
    {
        "id": "ui.english_leak",
        "source": "Your account balance is pending verification.",
        "target": "Hesap balance bilginiz verification bekliyor.",
    },
    {
        "id": "ui.combining_dot",
        "source": "Transaction completed in Istanbul.",
        "target": "i\u0307şlem İstanbul'da tamamlandı.",
    },
    {
        "id": "support.calque_ticket",
        "source": "Please submit a ticket to reach customer support.",
        "target": "Müşteri desteği ile iletişim için bilet gönder.",
    },
    {
        "id": "legal.calque_privacy",
        "source": "Review our privacy policy before continuing.",
        "target": "Devam etmeden önce özel politika metnini okuyun.",
    },
    {
        "id": "support.link_missing",
        "source": "Contact customer support at https://help.example.com for assistance.",
        "target": "Yardım için müşteri desteği ekibiyle iletişime geçin.",
    },
    {
        "id": "ui.button_save_a",
        "source": "Save changes",
        "target": "Değişiklikleri kaydet",
    },
    {
        "id": "ui.button_save_b",
        "source": "Save changes",
        "target": "Değişiklikleri sakla",
    },
    {
        "id": "ui.clean_ok",
        "source": "Your wallet is protected with two-factor authentication.",
        "target": "Cüzdanınız iki adımlı doğrulama ile korunmaktadır.",
    },
    {
        "id": "ui.apostrophe_tr",
        "source": "Connect your Bitget account via API.",
        "target": "Bitgetde hesabınızı APIyi kullanarak bağlayın (Istanbulda).",
    },
    {
        "id": "ui.fuzzy_a",
        "source": "Please verify your account email address",
        "target": "Lütfen hesap e-posta adresinizi doğrulayın",
    },
    {
        "id": "ui.fuzzy_b",
        "source": "Please verify your account email address!",
        "target": "İşlem onaylandı",
    },
]

DEMO_GLOSSARY = {
    "terms": [
        {"source": "wallet", "preferred": ["cüzdan"], "forbidden": ["cuzdan"]},
        {"source": "withdrawal", "preferred": ["çekim", "para çekme"], "forbidden": ["cekim"]},
        {"source": "deposit", "preferred": ["yatırım", "para yatırma"], "forbidden": ["depozito"]},
        {"source": "two-factor authentication", "preferred": ["iki adımlı doğrulama", "2FA"], "forbidden": []},
        {"source": "customer support", "preferred": ["müşteri desteği", "destek ekibi"], "forbidden": []},
    ]
}

UI_HTML = r"""<!DOCTYPE html>
<html lang="tr">
<head>
<meta charset="utf-8" />
<meta name="viewport" content="width=device-width,initial-scale=1" />
<title>tr-en-lqa-guard Studio v3.0</title>
<style>
  :root {
    --bg: #070d19; --panel: #0f172a; --card: #111827; --border: #1e293b;
    --text: #f1f5f9; --muted: #94a3b8; --accent: #22d3ee; --indigo: #6366f1;
    --ok: #10b981; --warn: #f59e0b; --crit: #ef4444; --min: #38bdf8;
  }
  body.light {
    --bg: #f1f5f9; --panel: #ffffff; --card: #f8fafc; --border: #cbd5e1;
    --text: #0f172a; --muted: #475569; --accent: #0284c7; --indigo: #4f46e5;
  }
  * { box-sizing: border-box; }
  body {
    margin: 0; font-family: system-ui, -apple-system, "Segoe UI", Roboto, sans-serif;
    background: radial-gradient(circle at 15% 0%, rgba(34,211,238,.09), transparent 40%),
                radial-gradient(circle at 85% 0%, rgba(99,102,241,.11), transparent 40%),
                var(--bg);
    color: var(--text); min-height: 100vh; padding: 22px;
  }
  .wrap { max-width: 1240px; margin: 0 auto; }
  header {
    display: flex; flex-wrap: wrap; justify-content: space-between; align-items: center;
    gap: 12px; margin-bottom: 18px; padding-bottom: 14px; border-bottom: 1px solid var(--border);
  }
  .brand { display: flex; align-items: center; gap: 12px; }
  .logo {
    width: 40px; height: 40px; border-radius: 10px; display: grid; place-items: center;
    background: linear-gradient(135deg, var(--accent), var(--indigo));
    color: #06101f; font-weight: 900; font-size: 16px;
  }
  h1 { margin: 0; font-size: 20px; letter-spacing: -0.02em; }
  .sub { color: var(--muted); font-size: 12.5px; margin-top: 2px; }
  .badge { font-size: 11px; padding: 4px 10px; border-radius: 999px; border: 1px solid #1e3a5f; background: rgba(34,211,238,.08); color: var(--accent); font-weight: 600; }
  .layout { display: grid; grid-template-columns: 420px 1fr; gap: 18px; align-items: start; }
  @media (max-width: 980px) { .layout { grid-template-columns: 1fr; } }
  .panel {
    background: rgba(15,23,42,.88); border: 1px solid var(--border);
    border-radius: 14px; padding: 16px; backdrop-filter: blur(8px);
  }
  .panel h2 { margin: 0 0 12px; font-size: 14px; text-transform: uppercase; letter-spacing: .05em; color: var(--muted); }
  .tabs { display: flex; gap: 6px; margin-bottom: 12px; background: #091020; padding: 4px; border-radius: 10px; border: 1px solid var(--border); }
  .tab { flex: 1; background: transparent; border: none; color: var(--muted); padding: 8px 10px; border-radius: 7px; font-size: 12.5px; font-weight: 600; cursor: pointer; }
  .tab.active { background: #1e293b; color: var(--text); }
  label { display: block; font-size: 12px; color: var(--muted); margin: 10px 0 5px; font-weight: 600; }
  textarea, select, input[type="text"], input[type="search"] {
    width: 100%; background: #080f1d; border: 1px solid var(--border); border-radius: 9px;
    color: var(--text); padding: 9px 11px; font-size: 13px; font-family: inherit;
  }
  textarea { font-family: ui-monospace, SFMono-Regular, Consolas, monospace; font-size: 12px; resize: vertical; line-height: 1.45; }
  .row { display: flex; gap: 10px; align-items: center; flex-wrap: wrap; }
  .check-line { display: flex; align-items: center; gap: 8px; margin-top: 10px; font-size: 12.5px; color: var(--muted); }
  .check-line input { accent-color: var(--accent); width: 15px; height: 15px; }
  .actions { display: grid; grid-template-columns: 1fr 1fr; gap: 9px; margin-top: 14px; }
  .btn {
    border: 1px solid #334155; background: #1e293b; color: var(--text); padding: 10px 14px;
    border-radius: 9px; font-size: 13px; font-weight: 700; cursor: pointer; transition: .15s;
  }
  .btn:hover { filter: brightness(1.1); }
  .btn.primary { background: linear-gradient(135deg, var(--accent), var(--indigo)); color: #06101f; border: none; }
  .btn.ok { background: rgba(16,185,129,.16); border-color: rgba(16,185,129,.4); color: #6ee7b7; }
  .btn.small { padding: 6px 10px; font-size: 12px; font-weight: 600; }
  .btn.full { grid-column: 1 / -1; }
  .drop {
    border: 1.5px dashed #334155; border-radius: 10px; padding: 16px; text-align: center;
    background: #080f1d; color: var(--muted); font-size: 12.5px; cursor: pointer; margin-top: 6px;
  }
  .drop:hover { border-color: var(--accent); color: var(--text); }
  .kpis { display: grid; grid-template-columns: repeat(auto-fit, minmax(120px, 1fr)); gap: 10px; margin-bottom: 14px; }
  .kpi { background: #0b1222; border: 1px solid var(--border); border-radius: 12px; padding: 12px 14px; }
  .kpi .lbl { font-size: 11px; color: var(--muted); text-transform: uppercase; letter-spacing: .05em; }
  .kpi .val { font-size: 25px; font-weight: 800; margin-top: 4px; }
  .status-pill { padding: 5px 12px; border-radius: 999px; font-size: 12px; font-weight: 800; }
  .status-PASS { background: rgba(16,185,129,.18); color: #6ee7b7; border: 1px solid rgba(16,185,129,.4); }
  .status-WARN { background: rgba(245,158,11,.18); color: #fcd34d; border: 1px solid rgba(245,158,11,.4); }
  .status-FAIL { background: rgba(239,68,68,.18); color: #fca5a5; border: 1px solid rgba(239,68,68,.4); }
  .bars { margin: 10px 0 16px; }
  .bar-row { display: flex; align-items: center; gap: 10px; margin: 6px 0; font-size: 12px; }
  .bar-lbl { width: 112px; color: var(--muted); }
  .bar-track { flex: 1; height: 7px; background: #1e293b; border-radius: 99px; overflow: hidden; }
  .bar-fill { height: 100%; background: linear-gradient(90deg, var(--accent), var(--indigo)); }
  .filters { display: flex; flex-wrap: wrap; gap: 8px; align-items: center; margin-bottom: 12px; }
  .pill { background: #1e293b; color: var(--muted); border: 1px solid #334155; border-radius: 999px; padding: 5px 11px; font-size: 12px; cursor: pointer; }
  .pill.active { background: var(--accent); color: #06101f; border-color: var(--accent); font-weight: 700; }
  .card { background: #0a1120; border: 1px solid var(--border); border-left: 4px solid var(--min); border-radius: 10px; padding: 12px; margin-bottom: 9px; }
  .card.critical { border-left-color: var(--crit); }
  .card.major { border-left-color: var(--warn); }
  .meta { display: flex; flex-wrap: wrap; gap: 8px; align-items: center; font-size: 12px; margin-bottom: 6px; }
  .tag { font-size: 10px; font-weight: 800; padding: 2px 7px; border-radius: 5px; text-transform: uppercase; }
  .tag.critical { background: rgba(239,68,68,.2); color: #fca5a5; }
  .tag.major { background: rgba(245,158,11,.2); color: #fcd34d; }
  .tag.minor { background: rgba(56,189,248,.2); color: #7dd3fc; }
  .pair { display: grid; grid-template-columns: 1fr 1fr; gap: 8px; margin-top: 8px; font-family: ui-monospace, Consolas, monospace; font-size: 11.5px; }
  .pair div { background: #111827; padding: 7px 9px; border-radius: 6px; border: 1px solid var(--border); word-break: break-word; }
  .sug { margin-top: 7px; font-size: 12px; color: var(--accent); }
  .fixbox { background: rgba(16,185,129,.08); border: 1px solid rgba(16,185,129,.35); border-radius: 10px; padding: 12px; margin-bottom: 14px; font-size: 12.5px; }
  .diff-item { margin-top: 8px; padding-top: 8px; border-top: 1px dashed rgba(16,185,129,.25); font-family: ui-monospace, Consolas, monospace; font-size: 11.5px; }
  .old { color: #fca5a5; } .new { color: #6ee7b7; }
  .empty { text-align: center; color: var(--muted); padding: 48px 16px; font-size: 14px; }
  .hidden { display: none !important; }
</style>
</head>
<body>
<div class="wrap">
  <header>
    <div class="brand">
      <div class="logo">LQ</div>
      <div>
        <h1>tr-en-lqa-guard Studio</h1>
        <div class="sub">Turkish &harr; English Localization QA &middot; Safe Auto-Fix &middot; MQM Dashboard</div>
      </div>
    </div>
    <div class="row">
      <button class="btn small" id="btnTheme" title="Tema değiştir">Tema</button>
      <span class="badge">v3.0 &middot; Offline Local Engine</span>
      <span id="topStatus" class="status-pill status-PASS hidden">PASS</span>
    </div>
  </header>

  <div class="layout">
    <aside class="panel">
      <h2>Girdi &amp; Ayarlar</h2>
      <div class="tabs">
        <button class="tab active" data-tab="pair">Tek Cümle</button>
        <button class="tab" data-tab="batch">Toplu (JSONL)</button>
        <button class="tab" data-tab="file">Dosya Yükle</button>
      </div>

      <div id="tab-pair">
        <label for="srcText">Kaynak Metin (Source)</label>
        <textarea id="srcText" rows="3" placeholder="Your withdrawal of $1,250.50 (2.5% fee) to wallet {addr} is complete.">Your withdrawal of $1,250.50 (2.5% fee) to wallet {addr} is complete.</textarea>
        <label for="tgtText">Çeviri Metni (Target)</label>
        <textarea id="tgtText" rows="3" placeholder="Cuzdan {addr} adresine 1,250.50 (2.5%) cekim isleminiz tamamlandi ."> Cuzdan {addr} adresine 1,250.50 (2.5%) cekim  isleminiz tamamlandi . </textarea>
      </div>

      <div id="tab-batch" class="hidden">
        <label for="batchText">JSONL / JSON Segment Listesi</label>
        <textarea id="batchText" rows="8" placeholder='{"id":"1","source":"...","target":"..."}'></textarea>
      </div>

      <div id="tab-file" class="hidden">
        <label>Çeviri Dosyası (.jsonl, .json, .csv, .tsv, .po, .xliff, .xlf, .tmx)</label>
        <div class="drop" id="dropZone">Dosya seçmek için tıklayın<input type="file" id="fileInput" accept=".json,.jsonl,.csv,.tsv,.po,.xliff,.xlf,.tmx,.xml,.strings" hidden /></div>
        <div id="fileName" class="sub" style="margin-top:6px;">Seçilen dosya yok</div>
      </div>

      <label for="direction">Çeviri Yönü</label>
      <select id="direction">
        <option value="en-tr">EN &rarr; TR (İngilizce &rarr; Türkçe)</option>
        <option value="tr-en">TR &rarr; EN (Türkçe &rarr; İngilizce)</option>
      </select>

      <label for="glossaryText">Sözlük / Glossary (JSON — isteğe bağlı)</label>
      <textarea id="glossaryText" rows="4" placeholder='{"terms":[{"source":"wallet","preferred":["cüzdan"],"forbidden":["cuzdan"]}]}'></textarea>

      <label class="check-line"><input type="checkbox" id="calques" checked /> Türkçe makine çevirisi klişelerini (MT calque) yakala</label>

      <div class="actions">
        <button class="btn primary" id="btnAudit">Denetle (Audit)</button>
        <button class="btn ok" id="btnFix">Otomatik Düzelt</button>
        <button class="btn full" id="btnDemo">Örnek Kripto/SaaS Veri Setini Yükle</button>
      </div>
    </aside>

    <main class="panel">
      <div class="row" style="justify-content:space-between; margin-bottom:10px;">
        <h2 style="margin:0;">Denetim Sonuçları</h2>
        <div class="row" id="exportRow">
          <button class="btn small" id="dlHtml" disabled>HTML Rapor</button>
          <button class="btn small" id="dlJson" disabled>JSON</button>
          <button class="btn small" id="dlCsv" disabled>CSV</button>
          <button class="btn small" id="dlMd" disabled>Markdown</button>
          <button class="btn small" id="dlSarif" disabled>SARIF</button>
        </div>
      </div>

      <div id="fixBox" class="fixbox hidden"></div>

      <div id="resultsEmpty" class="empty">
        Soldan bir metin girin, dosya yükleyin veya <strong>&ldquo;Örnek Kripto/SaaS Veri Setini Yükle&rdquo;</strong> düğmesine tıklayın.
      </div>

      <div id="resultsBody" class="hidden">
        <div class="kpis">
          <div class="kpi"><div class="lbl">MQM Skoru</div><div class="val" id="kScore">0</div></div>
          <div class="kpi"><div class="lbl">Temiz Oran</div><div class="val" id="kPass">0%</div></div>
          <div class="kpi"><div class="lbl">Segment</div><div class="val" id="kSeg">0</div></div>
          <div class="kpi"><div class="lbl">Critical</div><div class="val" style="color:var(--crit)" id="kCrit">0</div></div>
          <div class="kpi"><div class="lbl">Major</div><div class="val" style="color:var(--warn)" id="kMaj">0</div></div>
          <div class="kpi"><div class="lbl">Minor</div><div class="val" style="color:var(--min)" id="kMin">0</div></div>
        </div>

        <div class="bars" id="catBars"></div>

        <div class="filters">
          <button class="pill active" data-sev="all" id="pAll">Tümü (0)</button>
          <button class="pill" data-sev="critical" id="pCrit">Critical (0)</button>
          <button class="pill" data-sev="major" id="pMaj">Major (0)</button>
          <button class="pill" data-sev="minor" id="pMin">Minor (0)</button>
          <input type="search" id="searchBox" style="flex:1; min-width:180px;" placeholder="Segment, kural veya kelime ara..." />
        </div>

        <div id="issueList"></div>
      </div>
    </main>
  </div>
</div>
<script>
let currentTab = "pair";
let lastReport = null;
let lastExports = {};
let activeSev = "all";
let uploadedContent = "";
let uploadedName = "";

const $ = id => document.getElementById(id);
const esc = s => String(s || "").replace(/[&<>"]/g, c => ({ "&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;" }[c]));

document.querySelectorAll(".tab").forEach(btn => btn.addEventListener("click", () => {
  document.querySelectorAll(".tab").forEach(b => b.classList.remove("active"));
  btn.classList.add("active");
  currentTab = btn.dataset.tab;
  ["pair","batch","file"].forEach(t => $("tab-" + t).classList.toggle("hidden", t !== currentTab));
}));

$("dropZone").onclick = () => $("fileInput").click();
$("fileInput").onchange = async (e) => {
  const f = e.target.files[0];
  if (!f) return;
  uploadedName = f.name;
  uploadedContent = await f.text();
  $("fileName").textContent = `Yüklendi: ${f.name} (${f.size} bayt)`;
};

function parseGlossaryInput() {
  const raw = $("glossaryText").value.trim();
  if (!raw) return null;
  try { return JSON.parse(raw); } catch (e) { alert("Sözlük JSON formatı hatalı: " + e.message); throw e; }
}

function getPayload() {
  const base = {
    mode: currentTab,
    direction: $("direction").value,
    enable_calques: $("calques").checked,
    glossary: parseGlossaryInput(),
  };
  if (currentTab === "pair") {
    base.source = $("srcText").value;
    base.target = $("tgtText").value;
  } else if (currentTab === "batch") {
    base.batch = $("batchText").value;
  } else {
    base.filename = uploadedName;
    base.file_content = uploadedContent;
  }
  return base;
}

async function runAudit() {
  const res = await fetch("/api/audit", {
    method: "POST", headers: { "Content-Type": "application/json" },
    body: JSON.stringify(getPayload())
  });
  const data = await res.json();
  if (!res.ok) { alert(data.error || "Hata oluştu"); return; }
  lastReport = data.report;
  lastExports = data.exports;
  renderReport();
}

async function runFix() {
  const res = await fetch("/api/fix", {
    method: "POST", headers: { "Content-Type": "application/json" },
    body: JSON.stringify(getPayload())
  });
  const data = await res.json();
  if (!res.ok) { alert(data.error || "Hata oluştu"); return; }

  const box = $("fixBox");
  box.classList.remove("hidden");
  if (!data.changed_count) {
    box.innerHTML = "<strong>Otomatik düzeltme:</strong> Mekanik hata bulunamadı, tüm metinler zaten temiz.";
    return;
  }
  let html = `<strong>${data.changed_count} segment güvenli şekilde düzeltildi</strong> `;
  html += `<button class="btn small ok" style="margin-left:8px" id="applyFixed">Uygula &amp; Tekrar Denetle</button>`;
  html += `<button class="btn small" style="margin-left:6px" id="dlFixed">Düzeltilmiş JSONL İndir</button>`;
  html += data.diffs.slice(0, 8).map(d =>
    `<div class="diff-item"><div><strong>${esc(d.id)}</strong> (${esc(d.rules.join(", "))})</div>` +
    `<div class="old">- ${esc(d.before)}</div><div class="new">+ ${esc(d.after)}</div></div>`
  ).join("");
  box.innerHTML = html;

  $("dlFixed").onclick = () => dl("fixed_segments.jsonl", data.fixed_segments.map(s => JSON.stringify(s)).join("\n") + "\n", "application/json");
  $("applyFixed").onclick = () => {
    if (currentTab === "pair" && data.fixed_segments[0]) {
      $("tgtText").value = data.fixed_segments[0].target;
    } else if (currentTab === "batch") {
      $("batchText").value = data.fixed_segments.map(s => JSON.stringify(s)).join("\n");
    } else {
      uploadedName = "fixed.jsonl";
      uploadedContent = data.fixed_segments.map(s => JSON.stringify(s)).join("\n");
      $("fileName").textContent = "Düzeltilmiş veri hazır (fixed.jsonl)";
    }
    runAudit();
  };
}

function renderReport() {
  const r = lastReport;
  $("resultsEmpty").classList.add("hidden");
  $("resultsBody").classList.remove("hidden");
  ["dlHtml","dlJson","dlCsv","dlMd","dlSarif"].forEach(id => $(id).disabled = false);

  const badge = $("topStatus");
  badge.className = "status-pill status-" + r.status;
  badge.textContent = `${r.status} · ${r.quality_score}/100`;
  badge.classList.remove("hidden");

  $("kScore").textContent = r.quality_score;
  $("kPass").textContent = r.pass_rate + "%";
  $("kSeg").textContent = r.segments_checked;
  $("kCrit").textContent = r.counts_by_severity.critical;
  $("kMaj").textContent = r.counts_by_severity.major;
  $("kMin").textContent = r.counts_by_severity.minor;

  $("pAll").textContent = `Tümü (${r.issues.length})`;
  $("pCrit").textContent = `Critical (${r.counts_by_severity.critical})`;
  $("pMaj").textContent = `Major (${r.counts_by_severity.major})`;
  $("pMin").textContent = `Minor (${r.counts_by_severity.minor})`;

  const total = Math.max(r.issues.length, 1);
  $("catBars").innerHTML = Object.entries(r.counts_by_category).map(([cat, cnt]) => {
    const pct = Math.round((cnt / total) * 100);
    return `<div class="bar-row"><span class="bar-lbl">${esc(cat)}</span><div class="bar-track"><div class="bar-fill" style="width:${pct}%"></div></div><strong>${cnt}</strong></div>`;
  }).join("") || '<div class="sub">Hiç hata bulunmadı — tüm segmentler temiz.</div>';

  renderList();
}

function renderList() {
  const q = $("searchBox").value.trim().toLowerCase();
  const items = lastReport.issues.filter(i => {
    if (activeSev !== "all" && i.severity !== activeSev) return false;
    if (!q) return true;
    return [i.segment_id, i.rule, i.category, i.message, i.source_excerpt, i.target_excerpt, i.suggestion].join(" ").toLowerCase().includes(q);
  });
  $("issueList").innerHTML = items.length ? items.map(i => `
    <div class="card ${esc(i.severity)}">
      <div class="meta">
        <span class="tag ${esc(i.severity)}">${esc(i.severity)}</span>
        <strong>${esc(i.segment_id)}</strong>
        <span class="sub">${esc(i.rule)} &middot; ${esc(i.category)}</span>
      </div>
      <div style="font-size:13px">${esc(i.message)}</div>
      <div class="pair">
        <div><span class="sub">SRC:</span> ${esc(i.source_excerpt)}</div>
        <div><span class="sub">TGT:</span> ${esc(i.target_excerpt)}</div>
      </div>
      ${i.suggestion ? `<div class="sug">&rarr; ${esc(i.suggestion)}</div>` : ""}
    </div>
  `).join("") : '<div class="empty">Eşleşen bulgu yok.</div>';
}

document.querySelectorAll(".pill").forEach(btn => btn.addEventListener("click", () => {
  document.querySelectorAll(".pill").forEach(b => b.classList.remove("active"));
  btn.classList.add("active");
  activeSev = btn.dataset.sev;
  if (lastReport) renderList();
}));
$("searchBox").addEventListener("input", () => { if (lastReport) renderList(); });
$("btnAudit").onclick = () => runAudit().catch(() => {});
$("btnFix").onclick = () => runFix().catch(() => {});

$("btnTheme").onclick = () => document.body.classList.toggle("light");
$("btnDemo").onclick = async () => {
  const res = await fetch("/api/demo");
  const d = await res.json();
  document.querySelector('.tab[data-tab="batch"]').click();
  $("batchText").value = d.segments.map(s => JSON.stringify(s)).join("\n");
  $("glossaryText").value = JSON.stringify(d.glossary, null, 2);
  $("fixBox").classList.add("hidden");
  await runAudit();
};

function dl(name, content, type) {
  const a = document.createElement("a");
  a.href = URL.createObjectURL(new Blob([content], { type }));
  a.download = name;
  a.click();
}
$("dlHtml").onclick = () => dl("lqa-report.html", lastExports.html, "text/html");
$("dlJson").onclick = () => dl("lqa-report.json", lastExports.json, "application/json");
$("dlCsv").onclick = () => dl("lqa-report.csv", lastExports.csv, "text/csv");
$("dlMd").onclick = () => dl("lqa-report.md", lastExports.md, "text/markdown");
$("dlSarif").onclick = () => dl("lqa-report.sarif", lastExports.sarif, "application/json");

// Run initial live demo on load so the studio feels alive immediately
$("btnDemo").click();
</script>
</body>
</html>
"""


def _parse_glossary_payload(raw_gloss: Any) -> dict[str, dict[str, Any]]:
    if not raw_gloss:
        return {}
    with tempfile.NamedTemporaryFile("w", suffix=".json", encoding="utf-8", delete=False) as tmp:
        json.dump(raw_gloss, tmp, ensure_ascii=False)
        tmp_path = Path(tmp.name)
    try:
        return load_glossary(tmp_path)
    finally:
        tmp_path.unlink(missing_ok=True)


def _parse_segments_payload(payload: dict[str, Any]) -> list[Segment]:
    mode = payload.get("mode", "pair")
    if mode == "pair":
        return [
            Segment(
                segment_id="pair-0001",
                source=str(payload.get("source", "")),
                target=str(payload.get("target", "")),
            )
        ]
    if mode == "batch":
        raw = str(payload.get("batch", "")).strip()
        if not raw:
            return []
        suffix = ".json" if raw.startswith("[") else ".jsonl"
        with tempfile.NamedTemporaryFile("w", suffix=suffix, encoding="utf-8", delete=False) as tmp:
            tmp.write(raw)
            tmp_path = Path(tmp.name)
        try:
            return load_segments(tmp_path)
        finally:
            tmp_path.unlink(missing_ok=True)
    if mode == "file":
        filename = str(payload.get("filename") or "upload.jsonl")
        suffix = Path(filename).suffix or ".jsonl"
        with tempfile.NamedTemporaryFile("w", suffix=suffix, encoding="utf-8", delete=False) as tmp:
            tmp.write(str(payload.get("file_content", "")))
            tmp_path = Path(tmp.name)
        try:
            return load_segments(tmp_path)
        finally:
            tmp_path.unlink(missing_ok=True)
    raise ValueError(f"Unsupported mode: {mode}")


class _LqaHandler(BaseHTTPRequestHandler):
    def log_message(self, format: str, *args: Any) -> None:  # noqa: A002
        pass

    def _send_json(self, code: int, obj: dict[str, Any]) -> None:
        raw = json.dumps(obj, ensure_ascii=False).encode("utf-8")
        self.send_response(code)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(raw)))
        self.end_headers()
        self.wfile.write(raw)

    def _read_json(self) -> dict[str, Any]:
        length = int(self.headers.get("Content-Length", "0"))
        body = self.rfile.read(length) if length > 0 else b"{}"
        return json.loads(body.decode("utf-8"))

    def do_GET(self) -> None:
        if self.path in {"/", "/index.html"}:
            raw = UI_HTML.encode("utf-8")
            self.send_response(HTTPStatus.OK)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.send_header("Content-Length", str(len(raw)))
            self.end_headers()
            self.wfile.write(raw)
            return
        if self.path == "/api/demo":
            self._send_json(HTTPStatus.OK, {"segments": DEMO_SEGMENTS, "glossary": DEMO_GLOSSARY})
            return
        if self.path == "/api/health":
            self._send_json(HTTPStatus.OK, {"status": "ok", "version": "3.0.0"})
            return
        self._send_json(HTTPStatus.NOT_FOUND, {"error": "Not found"})

    def do_POST(self) -> None:
        try:
            payload = self._read_json()
            segments = _parse_segments_payload(payload)
            direction = str(payload.get("direction", "en-tr"))
            if direction not in {"en-tr", "tr-en"}:
                direction = "en-tr"

            if self.path == "/api/audit":
                glossary = _parse_glossary_payload(payload.get("glossary"))
                cfg = AuditConfig(
                    direction=direction,
                    enable_calque_checks=bool(payload.get("enable_calques", True)),
                )
                report = audit_segments(segments, direction=direction, glossary=glossary, config=cfg)
                self._send_json(
                    HTTPStatus.OK,
                    {
                        "report": report.to_dict(),
                        "exports": {
                            "html": format_html(report),
                            "json": format_json(report),
                            "csv": format_csv(report),
                            "md": format_markdown(report),
                            "sarif": format_sarif(report),
                        },
                    },
                )
                return

            if self.path == "/api/fix":
                diffs: list[dict[str, Any]] = []
                fixed_segments: list[dict[str, str]] = []
                for seg in segments:
                    res = autofix_text(seg.source, seg.target, direction=direction)
                    fixed_segments.append({"id": seg.segment_id, "source": seg.source, "target": res.fixed})
                    if res.changed:
                        diffs.append(
                            {
                                "id": seg.segment_id,
                                "rules": res.applied,
                                "before": res.original,
                                "after": res.fixed,
                            }
                        )
                self._send_json(
                    HTTPStatus.OK,
                    {"changed_count": len(diffs), "diffs": diffs, "fixed_segments": fixed_segments},
                )
                return

            self._send_json(HTTPStatus.NOT_FOUND, {"error": "Not found"})
        except Exception as exc:
            self._send_json(HTTPStatus.BAD_REQUEST, {"error": str(exc)})


def create_server(host: str = "127.0.0.1", port: int = 8765) -> ThreadingHTTPServer:
    """Create a ThreadingHTTPServer bound strictly to localhost by default."""
    return ThreadingHTTPServer((host, port), _LqaHandler)


def serve_ui(host: str = "127.0.0.1", port: int = 8765, open_browser: bool = True) -> None:
    """Start the local web studio UI and optionally open the browser."""
    server = create_server(host=host, port=port)
    url = f"http://{host}:{server.server_port}"
    print(f"tr-en-lqa-guard Studio running at {url}  (Press Ctrl+C to stop)")
    if open_browser:
        threading.Timer(0.4, lambda: webbrowser.open(url)).start()
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\nShutting down.")
    finally:
        server.server_close()

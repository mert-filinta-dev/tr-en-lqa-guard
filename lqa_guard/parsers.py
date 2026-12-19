"""Zero-dependency parsers for JSON, JSONL, CSV, TSV, PO, XLIFF, TMX, Android XML, and iOS .strings."""

from __future__ import annotations

import csv
import json
import re
import xml.etree.ElementTree as ET
from pathlib import Path
from typing import Any

from .models import Segment

_PO_STRING_RE = re.compile(r'^"(.*)"$')
_IOS_STRINGS_RE = re.compile(r'^\s*"((?:\\.|[^"\\])*)"\s*=\s*"((?:\\.|[^"\\])*)"\s*;')


def _unescape_po(raw: str) -> str:
    return (
        raw.replace(r"\\", "\x00")
        .replace(r"\"", '"')
        .replace(r"\n", "\n")
        .replace(r"\t", "\t")
        .replace(r"\r", "\r")
        .replace("\x00", "\\")
    )


def load_glossary(path: str | Path) -> dict[str, dict[str, Any]]:
    """Load glossary rules from JSON or CSV/TSV."""
    p = Path(path)
    glossary: dict[str, dict[str, Any]] = {}
    if p.suffix.lower() == ".json":
        data = json.loads(p.read_text(encoding="utf-8-sig"))
        if isinstance(data, dict) and "terms" in data and isinstance(data["terms"], list):
            items = data["terms"]
        elif isinstance(data, list):
            items = data
        elif isinstance(data, dict):
            for src, spec in data.items():
                if isinstance(spec, str):
                    glossary[src.strip().lower()] = {
                        "source": src.strip(),
                        "preferred": [spec.strip()],
                        "forbidden": [],
                    }
                elif isinstance(spec, list):
                    glossary[src.strip().lower()] = {
                        "source": src.strip(),
                        "preferred": [str(x).strip() for x in spec if str(x).strip()],
                        "forbidden": [],
                    }
                elif isinstance(spec, dict):
                    pref = spec.get("preferred") or spec.get("target") or []
                    if isinstance(pref, str):
                        pref = [pref]
                    forb = spec.get("forbidden") or []
                    if isinstance(forb, str):
                        forb = [forb]
                    glossary[src.strip().lower()] = {
                        "source": src.strip(),
                        "preferred": [str(x).strip() for x in pref if str(x).strip()],
                        "forbidden": [str(x).strip() for x in forb if str(x).strip()],
                    }
            return glossary
        else:
            raise ValueError(f"Unsupported JSON glossary structure in {p}")

        for item in items:
            src = str(item.get("source", "")).strip()
            if not src:
                continue
            pref = item.get("preferred") or item.get("target") or []
            if isinstance(pref, str):
                pref = [pref]
            forb = item.get("forbidden") or []
            if isinstance(forb, str):
                forb = [forb]
            glossary[src.lower()] = {
                "source": src,
                "preferred": [str(x).strip() for x in pref if str(x).strip()],
                "forbidden": [str(x).strip() for x in forb if str(x).strip()],
            }
        return glossary

    delim = "\t" if p.suffix.lower() == ".tsv" else ","
    with p.open("r", encoding="utf-8-sig", newline="") as f:
        reader = csv.DictReader(f, delimiter=delim)
        for row in reader:
            src = (row.get("source") or row.get("en") or "").strip()
            if not src:
                continue
            pref_raw = (row.get("preferred") or row.get("target") or row.get("tr") or "").strip()
            forb_raw = (row.get("forbidden") or "").strip()
            glossary[src.lower()] = {
                "source": src,
                "preferred": [x.strip() for x in pref_raw.split("|") if x.strip()],
                "forbidden": [x.strip() for x in forb_raw.split("|") if x.strip()],
            }
    return glossary


def _extract_max_length(val: Any) -> int | None:
    if val is None or val == "":
        return None
    try:
        parsed = int(val)
        return parsed if parsed > 0 else None
    except (TypeError, ValueError):
        return None


def _extract_ignore_rules(val: Any) -> tuple[str, ...]:
    if not val:
        return ()
    if isinstance(val, str):
        return tuple(x.strip() for x in val.split(",") if x.strip())
    if isinstance(val, (list, tuple)):
        return tuple(str(x).strip() for x in val if str(x).strip())
    return ()


def _parse_record(idx: int, obj: dict[str, Any]) -> Segment | None:
    src = obj.get("source")
    if src is None:
        src = obj.get("en", obj.get("src"))
    tgt = obj.get("target")
    if tgt is None:
        tgt = obj.get("tr", obj.get("tgt"))
    if src is None or tgt is None:
        return None
    seg_id = str(obj.get("id") or obj.get("key") or f"seg-{idx:04d}")
    return Segment(
        segment_id=seg_id,
        source=str(src),
        target=str(tgt),
        context=str(obj.get("context") or ""),
        max_length=_extract_max_length(obj.get("max_length")),
        ignore_rules=_extract_ignore_rules(obj.get("ignore_rules")),
    )


def _load_keyed_map(path: Path) -> dict[str, str]:
    ext = path.suffix.lower()
    if ext == ".json":
        return _flatten_json(json.loads(path.read_text(encoding="utf-8-sig")))
    if ext == ".xml":
        return _parse_android_xml(path.read_text(encoding="utf-8-sig"))
    if ext == ".strings":
        return _parse_ios_strings(path.read_text(encoding="utf-8-sig"))
    raise ValueError(f"Unsupported paired format: {ext} (expected .json, .xml, or .strings)")


def load_segments(path: str | Path, target_path: str | Path | None = None) -> list[Segment]:
    """Load source/target segments from JSON, JSONL, CSV, TSV, PO, Android XML, or iOS .strings."""
    p = Path(path)
    if target_path is not None:
        src_map = _load_keyed_map(p)
        tgt_map = _load_keyed_map(Path(target_path))
        return [
            Segment(segment_id=key, source=src_val, target=tgt_map.get(key, ""))
            for key, src_val in src_map.items()
        ]

    ext = p.suffix.lower()
    if ext == ".jsonl":
        segments: list[Segment] = []
        for idx, line in enumerate(p.read_text(encoding="utf-8-sig").splitlines(), start=1):
            line = line.strip()
            if not line:
                continue
            obj = json.loads(line)
            if isinstance(obj, dict) and (seg := _parse_record(idx, obj)) is not None:
                segments.append(seg)
        return segments

    if ext == ".json":
        data = json.loads(p.read_text(encoding="utf-8-sig"))
        if isinstance(data, list):
            return [
                seg
                for idx, item in enumerate(data, start=1)
                if isinstance(item, dict) and (seg := _parse_record(idx, item)) is not None
            ]
        if isinstance(data, dict):
            if "segments" in data and isinstance(data["segments"], list):
                return [
                    seg
                    for idx, item in enumerate(data["segments"], start=1)
                    if isinstance(item, dict) and (seg := _parse_record(idx, item)) is not None
                ]
            segments = []
            for idx, (k, v) in enumerate(data.items(), start=1):
                if isinstance(v, dict):
                    seg = _parse_record(idx, {"id": k, **v})
                    if seg:
                        segments.append(seg)
            if segments:
                return segments
        raise ValueError(f"Unsupported JSON segment structure in {p}")

    if ext in {".csv", ".tsv"}:
        delim = "\t" if ext == ".tsv" else ","
        segments = []
        with p.open("r", encoding="utf-8-sig", newline="") as f:
            reader = csv.DictReader(f, delimiter=delim)
            for idx, row in enumerate(reader, start=1):
                seg = _parse_record(idx, row)
                if seg:
                    segments.append(seg)
        return segments

    if ext == ".po":
        return _parse_po(p.read_text(encoding="utf-8-sig"))

    if ext in {".xliff", ".xlf"}:
        return _parse_xliff(p.read_text(encoding="utf-8-sig"))

    if ext == ".tmx":
        return _parse_tmx(p.read_text(encoding="utf-8-sig"))

    raise ValueError(
        f"Unsupported file format: {ext} "
        "(expected .json, .jsonl, .csv, .tsv, .po, .xliff, .xlf, .tmx; or paired .json/.xml/.strings with --target)"
    )


def _strip_ns(tag: str) -> str:
    return tag.split("}", 1)[1] if "}" in tag else tag


def _parse_xliff(content: str) -> list[Segment]:
    """Parse XLIFF 1.2 and 2.0 translation units."""
    root = ET.fromstring(content)
    segments: list[Segment] = []
    idx = 0
    for el in root.iter():
        local = _strip_ns(el.tag)
        if local not in {"trans-unit", "unit"}:
            continue
        seg_id = el.attrib.get("id") or f"xlf-{idx + 1:04d}"
        src_el = None
        tgt_el = None
        for child in el.iter():
            cname = _strip_ns(child.tag)
            if cname == "source" and src_el is None:
                src_el = child
            elif cname == "target" and tgt_el is None:
                tgt_el = child
        if src_el is None:
            continue
        idx += 1
        src_text = "".join(src_el.itertext()).strip()
        tgt_text = "".join(tgt_el.itertext()).strip() if tgt_el is not None else ""
        if src_text:
            segments.append(Segment(segment_id=seg_id, source=src_text, target=tgt_text))
    return segments


def _parse_tmx(content: str) -> list[Segment]:
    """Parse TMX 1.4 bilingual translation memory units (prefers en -> tr pairing when present)."""
    root = ET.fromstring(content)
    segments: list[Segment] = []
    idx = 0
    xml_lang = "{http://www.w3.org/XML/1998/namespace}lang"
    for tu in root.iter():
        if _strip_ns(tu.tag) != "tu":
            continue
        variants: list[tuple[str, str]] = []
        for tuv in tu:
            if _strip_ns(tuv.tag) != "tuv":
                continue
            lang = (tuv.attrib.get(xml_lang) or tuv.attrib.get("lang") or "").lower()
            seg_el = next((c for c in tuv if _strip_ns(c.tag) == "seg"), None)
            if seg_el is not None:
                variants.append((lang, "".join(seg_el.itertext()).strip()))
        if len(variants) < 2:
            continue
        en_v = next((t for l, t in variants if l.startswith("en")), None)
        tr_v = next((t for l, t in variants if l.startswith("tr")), None)
        src_text, tgt_text = (en_v, tr_v) if (en_v is not None and tr_v is not None) else (variants[0][1], variants[1][1])
        idx += 1
        seg_id = tu.attrib.get("tuid") or f"tmx-{idx:04d}"
        if src_text:
            segments.append(Segment(segment_id=seg_id, source=src_text, target=tgt_text))
    return segments


def _flatten_json(obj: Any, prefix: str = "") -> dict[str, str]:
    flat: dict[str, str] = {}
    if isinstance(obj, dict):
        for k, v in obj.items():
            full = f"{prefix}.{k}" if prefix else str(k)
            if isinstance(v, dict):
                flat.update(_flatten_json(v, full))
            elif isinstance(v, str):
                flat[full] = v
    return flat


def _parse_android_xml(content: str) -> dict[str, str]:
    root = ET.fromstring(content)
    out: dict[str, str] = {}
    for el in root.findall("string"):
        name = el.attrib.get("name")
        if not name:
            continue
        if el.attrib.get("translatable", "true").lower() == "false":
            continue
        text = "".join(el.itertext())
        out[name] = text.replace(r"\'", "'").replace(r"\"", '"').replace(r"\n", "\n")
    return out


def _parse_ios_strings(content: str) -> dict[str, str]:
    out: dict[str, str] = {}
    for line in content.splitlines():
        m = _IOS_STRINGS_RE.match(line)
        if m:
            out[_unescape_po(m.group(1))] = _unescape_po(m.group(2))
    return out


def _parse_po(content: str) -> list[Segment]:
    segments: list[Segment] = []
    current_id: list[str] = []
    current_str: list[str] = []
    current_ctx: list[str] = []
    mode: str | None = None
    index = 0

    def flush() -> None:
        nonlocal index, current_id, current_str, current_ctx, mode
        src = "".join(current_id)
        tgt = "".join(current_str)
        ctx = "".join(current_ctx)
        if src:
            index += 1
            segments.append(Segment(segment_id=f"po-{index:04d}", source=src, target=tgt, context=ctx))
        current_id = []
        current_str = []
        current_ctx = []
        mode = None

    for raw_line in content.splitlines():
        line = raw_line.strip()
        if not line:
            flush()
            continue
        if line.startswith("#"):
            continue
        if line.startswith("msgctxt "):
            mode = "ctx"
            m = _PO_STRING_RE.match(line[8:].strip())
            if m:
                current_ctx.append(_unescape_po(m.group(1)))
        elif line.startswith("msgid "):
            if current_str:
                flush()
            mode = "id"
            m = _PO_STRING_RE.match(line[6:].strip())
            if m:
                current_id.append(_unescape_po(m.group(1)))
        elif line.startswith("msgstr "):
            mode = "str"
            m = _PO_STRING_RE.match(line[7:].strip())
            if m:
                current_str.append(_unescape_po(m.group(1)))
        elif line.startswith('"') and mode:
            m = _PO_STRING_RE.match(line)
            if m:
                val = _unescape_po(m.group(1))
                if mode == "id":
                    current_id.append(val)
                elif mode == "str":
                    current_str.append(val)
                elif mode == "ctx":
                    current_ctx.append(val)
    flush()
    return segments

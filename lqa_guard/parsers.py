"""Zero-dependency parsers for JSON, JSONL, CSV, TSV, and gettext PO localization files."""

from __future__ import annotations

import csv
import json
import re
from pathlib import Path
from typing import Any

from .models import Segment

_PO_STRING_RE = re.compile(r'^"(.*)"$')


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
    """Load glossary rules from JSON or CSV.

    Normalized format:
        {source_term_lower: {"source": str, "preferred": list[str], "forbidden": list[str]}}
    """
    p = Path(path)
    glossary: dict[str, dict[str, Any]] = {}
    if p.suffix.lower() == ".json":
        data = json.loads(p.read_text(encoding="utf-8"))
        if isinstance(data, dict) and "terms" in data and isinstance(data["terms"], list):
            items = data["terms"]
        elif isinstance(data, list):
            items = data
        elif isinstance(data, dict):
            # Simple mapping: {"wallet": "cüzdan"} or {"wallet": {"preferred": [...], "forbidden": [...]}}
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

    # CSV/TSV glossary: columns source, preferred (or target), optional forbidden (pipe-separated)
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
    )


def load_segments(path: str | Path, target_path: str | Path | None = None) -> list[Segment]:
    """Load source/target segments from JSON, JSONL, CSV, TSV, or gettext PO files.

    If target_path is supplied, both files are treated as flat/nested i18n JSON maps
    keyed by identical dot-paths.
    """
    p = Path(path)
    if target_path is not None:
        src_map = _flatten_json(json.loads(p.read_text(encoding="utf-8-sig")))
        tgt_map = _flatten_json(json.loads(Path(target_path).read_text(encoding="utf-8-sig")))
        segments: list[Segment] = []
        for key, src_val in src_map.items():
            segments.append(
                Segment(
                    segment_id=key,
                    source=src_val,
                    target=tgt_map.get(key, ""),
                )
            )
        return segments

    ext = p.suffix.lower()
    if ext == ".jsonl":
        segments = []
        for idx, line in enumerate(p.read_text(encoding="utf-8-sig").splitlines(), start=1):
            line = line.strip()
            if not line:
                continue
            obj = json.loads(line)
            if isinstance(obj, dict):
                seg = _parse_record(idx, obj)
                if seg:
                    segments.append(seg)
        return segments

    if ext == ".json":
        data = json.loads(p.read_text(encoding="utf-8-sig"))
        if isinstance(data, list):
            segments = []
            for idx, item in enumerate(data, start=1):
                if isinstance(item, dict):
                    seg = _parse_record(idx, item)
                    if seg:
                        segments.append(seg)
            return segments
        if isinstance(data, dict):
            if "segments" in data and isinstance(data["segments"], list):
                return [
                    seg
                    for idx, item in enumerate(data["segments"], start=1)
                    if isinstance(item, dict) and (seg := _parse_record(idx, item)) is not None
                ]
            # Dict mapping key -> {"source": ..., "target": ...}
            segments = []
            for idx, (k, v) in enumerate(data.items(), start=1):
                if isinstance(v, dict):
                    v_with_id = {"id": k, **v}
                    seg = _parse_record(idx, v_with_id)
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

    raise ValueError(f"Unsupported file format: {ext} (expected .json, .jsonl, .csv, .tsv, .po)")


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
            segments.append(
                Segment(
                    segment_id=f"po-{index:04d}",
                    source=src,
                    target=tgt,
                    context=ctx,
                )
            )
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

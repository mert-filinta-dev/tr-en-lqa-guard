"""Project configuration loader for `.lqa-guard.json`."""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from .models import Severity


@dataclass
class AuditConfig:
    """Configurable rule toggles, thresholds, and allowlists."""

    direction: str = "en-tr"
    disabled_rules: set[str] = field(default_factory=set)
    allowlist_terms: set[str] = field(default_factory=set)
    severity_overrides: dict[str, Severity] = field(default_factory=dict)
    max_expansion_ratio: float = 2.3
    min_length_ratio: float = 0.35
    enable_calque_checks: bool = True
    min_score: float | None = None
    fail_on: str | None = None
    glossary_path: str | None = None

    @classmethod
    def from_file(cls, path: str | Path) -> "AuditConfig":
        data: dict[str, Any] = json.loads(Path(path).read_text(encoding="utf-8-sig"))
        overrides: dict[str, Severity] = {}
        for rule_name, sev_val in (data.get("severity_overrides") or {}).items():
            overrides[str(rule_name)] = Severity(str(sev_val).lower())
        return cls(
            direction=str(data.get("direction", "en-tr")),
            disabled_rules={str(r) for r in (data.get("disabled_rules") or [])},
            allowlist_terms={str(t).lower() for t in (data.get("allowlist_terms") or [])},
            severity_overrides=overrides,
            max_expansion_ratio=float(data.get("max_expansion_ratio", 2.3)),
            min_length_ratio=float(data.get("min_length_ratio", 0.35)),
            enable_calque_checks=bool(data.get("enable_calque_checks", True)),
            min_score=float(data["min_score"]) if data.get("min_score") is not None else None,
            fail_on=str(data["fail_on"]) if data.get("fail_on") else None,
            glossary_path=str(data["glossary"]) if data.get("glossary") else None,
        )


def discover_config(start_dir: str | Path | None = None) -> Path | None:
    """Locate `.lqa-guard.json` in `start_dir` or current working directory."""
    candidates = []
    if start_dir is not None:
        candidates.append(Path(start_dir) / ".lqa-guard.json")
    candidates.append(Path.cwd() / ".lqa-guard.json")
    for c in candidates:
        if c.is_file():
            return c
    return None

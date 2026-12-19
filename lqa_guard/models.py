"""Core data models and MQM-inspired scoring for tr-en-lqa-guard."""

from __future__ import annotations

from dataclasses import asdict, dataclass, field
from enum import Enum
from typing import Any


class Severity(str, Enum):
    """Issue severity levels aligned with MQM-style LQA weights."""

    CRITICAL = "critical"
    MAJOR = "major"
    MINOR = "minor"
    INFO = "info"

    @property
    def penalty(self) -> float:
        return {
            Severity.CRITICAL: 10.0,
            Severity.MAJOR: 4.0,
            Severity.MINOR: 1.5,
            Severity.INFO: 0.0,
        }[self]


@dataclass(frozen=True)
class Segment:
    """A single source/target localization pair."""

    segment_id: str
    source: str
    target: str
    context: str = ""
    max_length: int | None = None
    ignore_rules: tuple[str, ...] = ()


@dataclass(frozen=True)
class Issue:
    """A single detected LQA finding."""

    segment_id: str
    rule: str
    severity: Severity
    category: str
    message: str
    source_excerpt: str = ""
    target_excerpt: str = ""
    suggestion: str = ""

    def to_dict(self) -> dict[str, Any]:
        data = asdict(self)
        data["severity"] = self.severity.value
        return data


@dataclass
class AuditReport:
    """Aggregated audit result with MQM-style quality score (0-100)."""

    direction: str
    segments_checked: int
    total_source_words: int
    issues: list[Issue] = field(default_factory=list)
    glossary_terms: int = 0
    clean_segments: int = 0

    @property
    def pass_rate(self) -> float:
        if self.segments_checked == 0:
            return 100.0
        return round((self.clean_segments / self.segments_checked) * 100.0, 1)

    @property
    def counts_by_severity(self) -> dict[str, int]:
        counts = {s.value: 0 for s in Severity}
        for issue in self.issues:
            counts[issue.severity.value] += 1
        return counts

    @property
    def counts_by_rule(self) -> dict[str, int]:
        counts: dict[str, int] = {}
        for issue in self.issues:
            counts[issue.rule] = counts.get(issue.rule, 0) + 1
        return dict(sorted(counts.items(), key=lambda kv: (-kv[1], kv[0])))

    @property
    def counts_by_category(self) -> dict[str, int]:
        counts: dict[str, int] = {}
        for issue in self.issues:
            counts[issue.category] = counts.get(issue.category, 0) + 1
        return dict(sorted(counts.items(), key=lambda kv: (-kv[1], kv[0])))

    @property
    def total_penalty(self) -> float:
        return round(sum(i.severity.penalty for i in self.issues), 2)

    @property
    def quality_score(self) -> float:
        """Compute normalized 0-100 MQM-inspired score scaled per 100 source words."""
        if self.segments_checked == 0:
            return 100.0
        scale = max(self.total_source_words, 20) / 100.0
        normalized_penalty = self.total_penalty / max(scale, 0.5)
        return round(max(0.0, min(100.0, 100.0 - normalized_penalty)), 1)

    @property
    def status(self) -> str:
        counts = self.counts_by_severity
        if counts["critical"] > 0:
            return "FAIL"
        if counts["major"] > 0:
            return "WARN"
        return "PASS"

    def to_dict(self) -> dict[str, Any]:
        return {
            "direction": self.direction,
            "status": self.status,
            "quality_score": self.quality_score,
            "pass_rate": self.pass_rate,
            "segments_checked": self.segments_checked,
            "clean_segments": self.clean_segments,
            "total_source_words": self.total_source_words,
            "glossary_terms": self.glossary_terms,
            "total_penalty": self.total_penalty,
            "counts_by_severity": self.counts_by_severity,
            "counts_by_category": self.counts_by_category,
            "counts_by_rule": self.counts_by_rule,
            "issues": [i.to_dict() for i in self.issues],
        }

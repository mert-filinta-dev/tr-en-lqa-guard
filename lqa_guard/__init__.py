"""tr-en-lqa-guard: Zero-dependency Turkish <-> English Localization QA & AI Output Auditor."""

from .auditor import audit_file, audit_segments
from .models import AuditReport, Issue, Segment, Severity

__all__ = [
    "AuditReport",
    "Issue",
    "Segment",
    "Severity",
    "audit_file",
    "audit_segments",
]
__version__ = "1.0.0"

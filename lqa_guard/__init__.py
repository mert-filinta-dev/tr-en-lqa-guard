"""tr-en-lqa-guard: Zero-dependency Turkish <-> English Localization QA & AI Output Auditor."""

from .auditor import audit_directory, audit_file, audit_segments
from .autofix import FixResult, autofix_text
from .config import AuditConfig, discover_config
from .models import AuditReport, Issue, Segment, Severity

__all__ = [
    "AuditConfig",
    "AuditReport",
    "FixResult",
    "Issue",
    "Segment",
    "Severity",
    "audit_directory",
    "audit_file",
    "audit_segments",
    "autofix_text",
    "discover_config",
]
__version__ = "3.0.0"

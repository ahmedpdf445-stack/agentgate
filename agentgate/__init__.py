"""agentgate: a failure taxonomy and a refusal gate for agent pipeline output."""

from .contract import Claim, Drop, Ledger, PipelineResult
from .gate import Decision, Gate, GateRun, Policy
from .taxonomy import BLOCKING, CATEGORIES, Category

__all__ = [
    "Claim",
    "Drop",
    "Ledger",
    "PipelineResult",
    "Decision",
    "Gate",
    "GateRun",
    "Policy",
    "BLOCKING",
    "CATEGORIES",
    "Category",
]
__version__ = "0.1.0"

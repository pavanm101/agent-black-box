"""Capability gating for AI agents, controlled by Flagsmith.

The model proposes a tool call. The gate reads the flags for that identity and
decides whether the call may execute. A guardrail can revoke a capability when
an agent misbehaves, and the recorder keeps the chain for replay.
"""

from .gate import CapabilityDenied, CapabilityGate
from .guardrail import GuardrailTrip, RepeatedWriteGuardrail, WriteObservation
from .readers import FlagReader, FlagsmithFlagReader
from .recorder import JsonlRecorder, MemoryRecorder, Recorder
from .revoker import SegmentRevoker, future_api_base
from .types import Capabilities, Decision, Tool

__all__ = [
    "Capabilities",
    "CapabilityDenied",
    "CapabilityGate",
    "Decision",
    "FlagReader",
    "FlagsmithFlagReader",
    "GuardrailTrip",
    "JsonlRecorder",
    "MemoryRecorder",
    "Recorder",
    "RepeatedWriteGuardrail",
    "SegmentRevoker",
    "Tool",
    "WriteObservation",
    "future_api_base",
]

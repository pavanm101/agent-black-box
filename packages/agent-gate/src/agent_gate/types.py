"""Small value objects shared by the gate, the reader and the recorder."""

from __future__ import annotations

from dataclasses import dataclass, field


@dataclass(frozen=True)
class Tool:
    """A callable the model is allowed to propose.

    ``write`` marks tools with side effects. Write tools are the ones a
    capability flag can switch off, and the ones a guardrail can watch.
    """

    name: str
    write: bool = False
    description: str = ""


@dataclass(frozen=True)
class Capabilities:
    """The flag state that applies to one identity at one moment."""

    enabled: bool
    write_access: bool
    autonomy: str = "suggest"
    sources: dict[str, str] = field(default_factory=dict)


@dataclass(frozen=True)
class Decision:
    """The gateway's answer for one proposed tool call."""

    tool: str
    allowed: bool
    reason: str
    write: bool

    @property
    def denied(self) -> bool:
        return not self.allowed

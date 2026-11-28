"""A repeated-write guardrail with an explicit, inspectable trip record."""

from __future__ import annotations

import time
from dataclasses import dataclass
from typing import Callable


@dataclass(frozen=True)
class GuardrailTrip:
    """What tripped, for whom, and what should happen next."""

    guardrail: str
    segment: str
    attempts: int
    threshold: int
    window_seconds: int
    action: str = "revoke_write_access"


@dataclass(frozen=True)
class WriteObservation:
    """The result of recording one write for a segment."""

    segment: str
    attempts: int
    trip: GuardrailTrip | None


class RepeatedWriteGuardrail:
    """Trips when one segment performs ``threshold`` writes in a rolling window.

    The guardrail does not revoke anything itself. It reports a trip; the
    caller decides which flag to change and how. That keeps the policy
    testable and keeps the side effect in one place.
    """

    def __init__(
        self,
        threshold: int = 2,
        window_seconds: float = 60.0,
        name: str = "repeated_write_attempts",
        clock: Callable[[], float] = time.monotonic,
    ) -> None:
        if threshold < 1:
            raise ValueError("threshold must be at least 1")
        if window_seconds <= 0:
            raise ValueError("window_seconds must be positive")
        self.threshold = threshold
        self.window_seconds = window_seconds
        self.name = name
        self.clock = clock
        self._attempts: dict[str, list[float]] = {}

    def observe(self, segment: str) -> WriteObservation:
        """Record one write and report whether the segment is now over budget."""
        now = self.clock()
        attempts = [
            stamp
            for stamp in self._attempts.get(segment, [])
            if now - stamp <= self.window_seconds
        ]
        attempts.append(now)
        self._attempts[segment] = attempts

        trip = None
        if len(attempts) >= self.threshold:
            trip = GuardrailTrip(
                guardrail=self.name,
                segment=segment,
                attempts=len(attempts),
                threshold=self.threshold,
                window_seconds=int(self.window_seconds),
            )
        return WriteObservation(segment=segment, attempts=len(attempts), trip=trip)

    def count(self, segment: str) -> int:
        """Writes recorded for a segment inside the current window."""
        now = self.clock()
        return len(
            [
                stamp
                for stamp in self._attempts.get(segment, [])
                if now - stamp <= self.window_seconds
            ]
        )

    def reset(self) -> None:
        self._attempts.clear()

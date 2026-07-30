"""
BackoffPolicy -- a pure attempt-count -> next-delay function.

No I/O, no internal state beyond what's passed in: `ValidationScheduler`
(and `UpdateChecker`, if it ever needs one) tracks its own consecutive-
failure counter and calls `delay_for(attempt)` each time a transient
failure occurs. Exponential growth, capped, with bounded jitter so many
clients retrying after the same outage don't all hammer the backend in
lockstep -- per the architecture doc §6 ("exponential backoff with
jitter, capped").

`rng` is injectable so tests can assert exact delays without patching
`random` globally.
"""
import random
from dataclasses import dataclass, field
from typing import Callable


@dataclass
class BackoffPolicy:
    """Exponential-with-jitter, capped delay for a caller's own consecutive-failure counter (see `delay_for`)."""

    base_delay: float = 60.0  # 1 minute
    max_delay: float = 3600.0  # capped at ~1h
    multiplier: float = 2.0
    jitter: float = 0.2  # +/- 20% of the capped delay
    rng: Callable[[], float] = field(default=random.random)

    def delay_for(self, attempt: int) -> float:
        """
        `attempt` is 1-based (the first transient failure is attempt 1).
        Returns seconds to wait before the next try.
        """
        attempt = max(attempt, 1)
        raw = self.base_delay * (self.multiplier ** (attempt - 1))
        capped = min(raw, self.max_delay)
        jitter_span = capped * self.jitter
        offset = (self.rng() * 2 - 1) * jitter_span  # in [-jitter_span, +jitter_span]
        return max(0.0, capped + offset)

"""Is the new version really different? (Chapters 6 and 21)"""

from __future__ import annotations

import hashlib
from dataclasses import dataclass
from math import comb, sqrt


# snippet: interval
def interval(passed: int, runs: int, z: float = 1.96) -> tuple[float, float]:
    """Wilson score interval: where the true pass rate plausibly lies."""
    if runs < 1:
        raise ValueError("need at least one run")
    rate = passed / runs
    scale = 1 + z**2 / runs
    middle = (rate + z**2 / (2 * runs)) / scale
    half = z * sqrt(rate * (1 - rate) / runs + z**2 / (4 * runs**2)) / scale
    return max(0.0, middle - half), min(1.0, middle + half)
# endsnippet


@dataclass(frozen=True)
class Comparison:
    better: int
    worse: int
    p_value: float


# snippet: compare
def compare(old: dict[str, bool], new: dict[str, bool]) -> Comparison:
    """Exact sign test on the tasks whose outcome changed.

    Both versions must have run the same tasks. The p-value says how often
    pure chance would produce a split at least this uneven.
    """
    if old.keys() != new.keys():
        raise ValueError("both versions must run the same tasks")
    better = sum(new[t] and not old[t] for t in old)
    worse = sum(old[t] and not new[t] for t in old)
    changed = better + worse
    tail = sum(comb(changed, k) for k in range(min(better, worse) + 1)) / 2**changed
    return Comparison(better, worse, min(1.0, 2 * tail))


def in_canary(user_id: str, release: str, percent: float) -> bool:
    """Give a fixed share of users the new version, always the same users."""
    digest = hashlib.sha256(f"{release}:{user_id}".encode()).digest()
    return int.from_bytes(digest[:8], "big") / 2**64 < percent / 100
# endsnippet

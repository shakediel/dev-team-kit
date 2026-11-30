"""The night's sleep score, and its deep and REM proportions."""

from dataclasses import dataclass
from typing import Optional

from briefing.history.store import Night

#: The score's weights, as approved at T2's conformance (an approved design change).
WEIGHTS = {"duration": 0.4, "efficiency": 0.3, "deep_share": 0.15, "rem_share": 0.15}


@dataclass(frozen=True)
class StageShares:
    deep: float     #: deep sleep as a share of time asleep, not of time in bed (T2's sleep consult)
    rem: float


def stage_shares(night: Night) -> Optional[StageShares]:
    """Deep and REM as proportions of time asleep. None for a missing night: the watch was off."""
    raise NotImplementedError


def sleep_score(night: Night) -> Optional[int]:
    """0 to 100, or None for a missing night. A missing night is never scored as zero (T2's data consult)."""
    raise NotImplementedError

"""Past nights and days, per user. A night the watch did not record is stored as missing, never as empty."""

from dataclasses import dataclass
from datetime import date
from typing import List, Optional


@dataclass(frozen=True)
class Night:
    day: date
    asleep_minutes: int
    in_bed_minutes: int
    deep_minutes: int
    rem_minutes: int


def nights(user_id: str, days: int) -> List[Optional[Night]]:
    """The last `days` nights, oldest first, with None where the watch recorded nothing."""
    raise NotImplementedError


def commute_mornings(user_id: str, days: int) -> List[Optional[dict]]:
    """The last `days` weekday mornings' commute trips, oldest first, with None for a morning with no trip."""
    raise NotImplementedError


def heart_rate_days(user_id: str, days: int) -> List[Optional[list]]:
    """The last `days` days of heart-rate samples, oldest first, with None for a day with no samples."""
    raise NotImplementedError

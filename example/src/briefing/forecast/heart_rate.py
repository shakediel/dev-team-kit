"""When the user's heart rate is likely to run higher than usual today. The public forecast API."""

from dataclasses import dataclass
from datetime import date
from typing import List, Union

from briefing.forecast._model import fit, predict
from briefing.history.store import heart_rate_days

#: Below this many days of history the forecast says so, rather than guessing (T4's data consult).
MIN_DAYS = 14


@dataclass(frozen=True)
class Forecast:
    windows: List[tuple]    #: (start hour, end hour) windows likely to run higher than usual


@dataclass(frozen=True)
class NotEnoughHistory:
    days_available: int


def forecast_day(user_id: str, day: date) -> Union[Forecast, NotEnoughHistory]:
    """Fit on past days only, in time order; never on a shuffled sample that lets the future leak in."""
    raise NotImplementedError

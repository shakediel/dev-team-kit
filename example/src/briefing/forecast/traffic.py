"""Likely traffic on the user's usual commute this morning. Runs only with location consent (T5)."""

from datetime import date
from typing import Optional

from briefing.consent import has_consent
from briefing.history.store import commute_mornings


def forecast_commute(user_id: str, day: date) -> Optional[dict]:
    """None when the user has not agreed to location use; the forecast never runs without it."""
    raise NotImplementedError

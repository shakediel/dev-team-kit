"""GET /briefing: the morning briefing, assembled after the final awakening."""

from datetime import date

from briefing.api import wording
from briefing.consent import has_consent
from briefing.forecast.heart_rate import forecast_day
from briefing.sleep.metrics import sleep_score, stage_shares
from briefing.wake import final_awakening


def morning_briefing(user_id: str, day: date) -> dict:
    """The sleep score, the deep and REM proportions, and the day's forecasts the user has agreed to."""
    if has_consent(user_id, "commute_forecast"):
        from briefing.forecast.traffic import forecast_commute   # only with location consent
    raise NotImplementedError

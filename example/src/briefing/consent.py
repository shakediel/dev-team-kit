"""Which data the user has agreed to let the briefing use, per purpose."""

PURPOSES = ("sleep_metrics", "heart_rate_forecast", "commute_forecast")


def has_consent(user_id: str, purpose: str) -> bool:
    """Consent is per purpose: agreeing to sleep tracking is not agreeing to location use (T5)."""
    raise NotImplementedError

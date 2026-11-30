"""The forecast's model. Private to the forecast package: callers use heart_rate.forecast_day."""

from datetime import date


def fit(days: list) -> object:
    """Fit on a time-ordered history."""
    raise NotImplementedError


def predict(model: object, day: date) -> list:
    """Raw predictions, before the forecast's own checks: never shown to a user directly."""
    raise NotImplementedError

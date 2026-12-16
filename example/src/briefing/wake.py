"""When the user woke up: the final awakening of the night, not the first."""

from datetime import datetime
from typing import Optional, Sequence


def final_awakening(events: Sequence[dict]) -> Optional[datetime]:
    """The last awakening that is followed by no further sleep, or None when the night has not ended.

    Most nights hold several brief awakenings. The briefing waits for the final one (T1's sleep consult).
    """
    raise NotImplementedError

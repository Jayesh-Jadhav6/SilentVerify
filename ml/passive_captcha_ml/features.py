"""Feature extraction shared by training and the API, so they can never drift."""

from __future__ import annotations

from dataclasses import dataclass

BASELINE_FEATURES: tuple[str, ...] = ("page_s", "mouse_count", "click_count", "scroll_count")


@dataclass
class Events:
    moves: list[dict]
    clicks: list[dict]
    scrolls: list[dict]
    page_ms: int


def baseline_features(ev: Events) -> dict[str, float]:
    """The v1 feature set: time on page and raw event counts."""
    return {
        "page_s": ev.page_ms / 1000.0,
        "mouse_count": float(len(ev.moves)),
        "click_count": float(len(ev.clicks)),
        "scroll_count": float(len(ev.scrolls)),
    }

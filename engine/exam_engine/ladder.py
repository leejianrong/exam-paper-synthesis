"""V3 — explicit topic difficulty ladders + sibling lookup (ADR-0009).

The ladder is data, not inferred from ``cognitive.difficulty``: an edit op
("make it harder/easier") is a deterministic hop to the adjacent blueprint code.
Extend :data:`LADDERS` when a topic gains more rungs (V6 adds more topics).

A ladder may hold more than three rungs: EXA-154 put a 2-mark medium blueprint between the
2-mark easy and the 3-mark medium rungs of Ratio, Percentage, Speed and both Geometry
ladders, so each step up is harder or worth more marks.
"""

from __future__ import annotations

RATIO = ["ratio_easy", "ratio_difference", "ratio_medium", "ratio_hard"]
PERCENTAGE = [
    "percentage_easy",
    "percentage_remainder",
    "percentage_medium",
    "percentage_hard",
]
FRACTIONS = ["fractions_easy", "fractions_medium", "fractions_hard"]
SPEED = ["speed_easy", "speed_minutes", "speed_medium", "speed_hard"]
GEOMETRY_ANGLE = [
    "geometry_angle_easy",
    "geometry_angle_opposite",
    "geometry_angle_medium",
    "geometry_angle_hard",
]
GEOMETRY_AREA = [
    "geometry_area_easy",
    "geometry_area_perimeter",
    "geometry_area_medium",
    "geometry_area_hard",
]
STATISTICS_CHART = ["statistics_chart_easy", "statistics_chart_medium", "statistics_chart_hard"]
VOLUME = ["volume_easy", "volume_medium", "volume_hard"]
AVERAGE = ["average_easy", "average_medium", "average_hard"]
WHOLE_NUMBERS = ["whole_numbers_easy", "whole_numbers_medium", "whole_numbers_hard"]
DECIMALS = ["decimals_easy", "decimals_medium", "decimals_hard"]
RATE = ["rate_easy", "rate_medium", "rate_hard"]
ALGEBRA = ["algebra_easy", "algebra_medium", "algebra_hard"]
CIRCLES = ["circles_easy", "circles_medium", "circles_hard"]
PATTERNS = ["pattern_figure", "pattern_general", "pattern_reverse"]
MONEY = ["money_coins", "money_change", "money_unit_price", "money_least_cost"]

# Keyed by topic; each value is the ordered list of rungs, easiest first.
LADDERS: dict[str, list[str]] = {
    "Ratio": RATIO,
    "Percentage": PERCENTAGE,
    "Fractions": FRACTIONS,
    "Speed": SPEED,
    "Geometry (Angles)": GEOMETRY_ANGLE,
    "Geometry (Area & Perimeter)": GEOMETRY_AREA,
    "Statistics (Charts)": STATISTICS_CHART,
    "Volume": VOLUME,
    "Average": AVERAGE,
    "Whole Numbers": WHOLE_NUMBERS,
    "Decimals": DECIMALS,
    "Rate": RATE,
    "Algebra": ALGEBRA,
    "Circles": CIRCLES,
    "Patterns": PATTERNS,
    "Money": MONEY,
}


def ladder_for(code: str) -> list[str] | None:
    """Return the ladder (list of codes) that contains ``code``, else ``None``."""
    for ladder in LADDERS.values():
        if code in ladder:
            return ladder
    return None


def sibling(code: str, direction: int) -> str | None:
    """Return the adjacent code on ``code``'s ladder.

    ``direction`` is ``+1`` for harder, ``-1`` for easier. Returns ``None`` at the
    ends of the ladder or when ``code`` is not on any ladder.
    """
    ladder = ladder_for(code)
    if ladder is None:
        return None
    idx = ladder.index(code) + direction
    if 0 <= idx < len(ladder):
        return ladder[idx]
    return None

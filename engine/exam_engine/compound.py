"""EXA-198 (schema 1.19.0) the ``compound`` answer: a measurement in two units, as real papers
ask for it ("Give your answer in h and min", "in kg and g").

``{"type": "compound", "parts": [{"value": 2, "unit": "h"}, {"value": 35, "unit": "min"}]}``
prints ``2 h 35 min``. The pair is one of :data:`PAIRS` (larger unit first). The load gate
(:func:`check_compound_consistency`) keeps the smaller part below its base (60, 1000 or 100),
both parts whole and not negative, and the larger part at least 1: a 45-minute answer is a
``quantity`` in min, as PSLE writes it, never "0 h 45 min". A smaller part of 0 is allowed
(``3 h 0 min`` is still the value), though the blueprints never ask for one.

Unit codes stay ASCII (``l``/``ml``); print goes through :func:`units.printed_unit` (ℓ/mℓ).
"""

from __future__ import annotations

from .units import printed_unit

# (larger unit, smaller unit) -> how many of the smaller make one of the larger
PAIRS: dict[tuple[str, str], int] = {
    ("h", "min"): 60,
    ("kg", "g"): 1000,
    ("km", "m"): 1000,
    ("l", "ml"): 1000,
    ("m", "cm"): 100,
}


def units(answer: dict) -> tuple[str, str]:
    """The answer's ``(larger, smaller)`` unit codes."""
    big, small = answer["parts"]
    return big["unit"], small["unit"]


def base(answer: dict) -> int:
    """How many of the smaller unit make one of the larger."""
    return PAIRS[units(answer)]


def total(answer: dict) -> int:
    """The whole answer in the smaller unit: ``2 h 35 min`` -> 155."""
    big, small = answer["parts"]
    return big["value"] * base(answer) + small["value"]


def from_total(amount: int, big: str, small: str) -> dict:
    """``amount`` of the smaller unit as a compound answer: 155, h, min -> 2 h 35 min."""
    whole, rest = divmod(amount, PAIRS[(big, small)])
    return {
        "type": "compound",
        "parts": [{"value": whole, "unit": big}, {"value": rest, "unit": small}],
    }


def text(answer: dict) -> str:
    """``2 h 35 min``, ``3 ℓ 250 mℓ``: how the answer prints (key, options, Ans: line)."""
    return " ".join(f"{p['value']} {printed_unit(p['unit'])}" for p in answer["parts"])


def check_compound_consistency(answer: dict) -> dict[str, bool]:
    """The load gate's semantic checks (the schema already fixed the shape)."""
    parts = answer.get("parts") or []
    if len(parts) != 2:
        return {"two_parts": False}
    big, small = parts
    pair = (big.get("unit"), small.get("unit"))
    bv, sv = big.get("value"), small.get("value")
    if not all(isinstance(v, int) and not isinstance(v, bool) for v in (bv, sv)):
        return {"known_unit_pair": pair in PAIRS, "whole_numbers": False}
    assert isinstance(bv, int) and isinstance(sv, int)
    return {
        "known_unit_pair": pair in PAIRS,
        "whole_numbers": True,
        "not_negative": bv >= 0 and sv >= 0,
        "larger_part_at_least_1": bv >= 1,
        "smaller_part_below_base": pair in PAIRS and sv < PAIRS[pair],
    }

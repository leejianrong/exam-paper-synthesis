"""How a unit code prints (one place, so the paper, the key and the options agree).

The canonical unit codes stay ASCII (``"l"``, ``"ml"``, ``"cm^2"``: the schema enum, goldens and
saved papers are unchanged); print output uses the PSLE symbols, ``ℓ`` and ``mℓ``, and real
superscripts for area and volume, ``cm²`` and ``m³`` (EXA-142: no caret reaches a page).
The ``ℓ`` glyph
comes from a one-glyph Inter face (``assets/fonts/inter-ell-*.woff2``, cut from Inter's
latin-ext subset), so it is still the one typeface (EXA-94).
"""

from __future__ import annotations

PRINTED = {
    "l": "ℓ",
    "ml": "mℓ",
    "l/min": "ℓ/min",
    "cm^2": "cm²",
    "m^2": "m²",
    "cm^3": "cm³",
    "m^3": "m³",
}


def printed_unit(unit: str) -> str:
    """``"l"`` -> ``"ℓ"``, ``"cm^2"`` -> ``"cm²"`` and so on; every other code unchanged."""
    return PRINTED.get(unit, unit)


# ``format_measure`` (EXA-149, circles and the area ladder) stores a measure in cm or cm² with
# ``dp: 2`` meaning "at most 2 places" (78.5 cm²); saved papers carry it, so it keeps printing
# as stored. Every other ``dp`` is the number of places the question asks for (EXA-198).
_AT_MOST_DP = frozenset({"cm", "cm^2"})


def printed_number(answer: dict) -> str:
    """The number of an integer / decimal / quantity answer as printed: money at exactly 2
    places when it is a decimal amount (KAN-309), a decimal with ``dp`` set at exactly ``dp``
    places (``12.0``, ``3.50``: "correct to 1 decimal place"), else the value as stored."""
    value = answer.get("value")
    unit = answer.get("unit") or ""
    if answer.get("type") != "decimal":
        return f"{value}"
    if unit == "$":
        return f"{float(value):.2f}"  # type: ignore[arg-type]
    dp = answer.get("dp")
    if isinstance(dp, int) and not (dp == 2 and unit in _AT_MOST_DP):
        return f"{float(value):.{dp}f}"  # type: ignore[arg-type]
    return f"{value}"

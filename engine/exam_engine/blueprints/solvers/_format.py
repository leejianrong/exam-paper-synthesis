"""Formatting helpers shared by several solvers: money amounts held in whole cents, and
mixed numbers in KaTeX. Not a solver (nothing registers here)."""

from __future__ import annotations

from fractions import Fraction


def money(cents: int) -> str:
    """``$9.60`` — always two decimal places (the working and the answer)."""
    return f"${cents // 100}.{cents % 100:02d}"


def stem_money(cents: int) -> str:
    """A price as the question states it: ``$42`` for whole dollars (as PSLE writes it),
    else ``$9.60``."""
    return f"${cents // 100}" if cents % 100 == 0 else money(cents)


def plain(cents: int) -> str:
    """``9.60`` — a cents amount for a step's ``expr``."""
    return money(cents)[1:]


def money_answer(cents: int) -> dict:
    """A cents amount as the canonical 2-dp ``$`` answer."""
    return {"type": "decimal", "value": float(plain(cents)), "dp": 2, "unit": "$"}


def mixed_tex(v: Fraction) -> str:
    """``7/4`` -> ``\\(1\\frac{3}{4}\\)``; a proper fraction has no whole part."""
    whole, rest = divmod(v, 1)
    head = str(int(whole)) if whole else ""
    return rf"\({head}\frac{{{rest.numerator}}}{{{rest.denominator}}}\)"

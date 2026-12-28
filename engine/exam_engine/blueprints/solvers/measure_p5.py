"""Solvers for two P5 Measurement blueprints (EXA-228, W3b). Neither is on a ladder.

* ``measurement_compound`` (medium, 2 marks) — one amount in compound units multiplied ("Each
  bottle holds 1 ℓ 250 mℓ of juice. How much juice is there in 6 such bottles?"), two amounts
  where the second is some more than the first, added ("Box B is 780 g heavier than Box A"),
  or an amount shared equally ("A plank 7 m 20 cm long is cut into 6 equal pieces"); the
  answer in two units (kg and g, ℓ and mℓ, m and cm, km and m: a ``compound`` answer).
* ``measurement_to_decimal`` (easy, 1 mark) — a measurement in the smaller unit, or in
  compound units, written as a decimal of the larger unit ("Express 3 kg 45 g in kg." 3.045):
  the P5 Decimals outcome "converting a measurement from a smaller unit to a larger unit in
  decimal form", the other way from ``measurement_conversion``.

Exact by construction (ADR-0014): every amount is a whole number of the smaller unit.
"""

from __future__ import annotations

import random
from fractions import Fraction

from ...compound import PAIRS as BASES
from ...compound import from_total
from ...units import printed_unit
from ..base import Slip, spread_sides
from ..registry import register
from .decimals import dec

# pair -> (larger unit, smaller unit)
PAIRS: dict[str, tuple[str, str]] = {
    "kg_g": ("kg", "g"),
    "l_ml": ("l", "ml"),
    "m_cm": ("m", "cm"),
    "km_m": ("km", "m"),
}


def _base(pair: str) -> int:
    return BASES[PAIRS[pair]]


def _units(pair: str) -> tuple[str, str]:
    big, small = PAIRS[pair]
    return printed_unit(big), printed_unit(small)


def _two(amount: int, pair: str) -> str:
    """``1250`` g as ``1 kg 250 g`` (just ``250 g`` under one kg, ``3 kg`` when whole)."""
    (pb, ps), b = _units(pair), _base(pair)
    whole, rest = divmod(amount, b)
    if not whole:
        return f"{rest} {ps}"
    return f"{whole} {pb} {rest} {ps}" if rest else f"{whole} {pb}"


def _prints(v: Fraction | int, base: int, answer: int) -> bool:
    """A wrong total that prints in two units: whole, at least one of the larger unit, not a
    whole number of it, and not the answer."""
    v = Fraction(v)
    return v.denominator == 1 and v >= base and v % base != 0 and v != answer


# --------------------------------------------------------------------------- compound units

FORMS = ("multiply", "add_more", "divide")
# pair -> form -> the question, around {q} (the first amount) and {n} (the second number)
STORIES: dict[str, dict[str, str]] = {
    "kg_g": {
        "multiply": "Each bag of flour has a mass of {q}. What is the total mass of {n} such bags?",
        "add_more": (
            "Box A has a mass of {q}. Box B is {n} heavier than Box A. What is the total mass "
            "of the two boxes?"
        ),
        "divide": (
            "{q} of rice is packed equally into {n} bags. What is the mass of rice in each bag?"
        ),
    },
    "l_ml": {
        "multiply": "Each bottle holds {q} of juice. How much juice is there in {n} such bottles?",
        "add_more": (
            "Jug A contains {q} of water. Jug B contains {n} more water than Jug A. How much "
            "water do the two jugs contain altogether?"
        ),
        "divide": "{q} of syrup is poured equally into {n} jugs. How much syrup is in each jug?",
    },
    "m_cm": {
        "multiply": "Each ribbon is {q} long. What is the total length of {n} such ribbons?",
        "add_more": (
            "A red rope is {q} long. A blue rope is {n} longer than the red rope. What is the "
            "total length of the two ropes?"
        ),
        "divide": "A plank {q} long is cut into {n} equal pieces. How long is each piece?",
    },
    "km_m": {
        "multiply": "A runner jogs {q} every day. How far does the runner jog in {n} days?",
        "add_more": (
            "Route A is {q} long. Route B is {n} longer than Route A. What is the total length "
            "of the two routes?"
        ),
        "divide": "A path {q} long is divided into {n} equal parts. How long is each part?",
    },
}


# add_more: what the first step works out, in each pair's story
SECOND = {
    "kg_g": "Mass of Box B",
    "l_ml": "Water in Jug B",
    "m_cm": "Length of the blue rope",
    "km_m": "Length of Route B",
}


class MeasurementCompoundSolver:
    """``form`` — multiply, add_more or divide; ``pair`` — the two units; ``amount`` — the
    first amount (multiply, add_more) or the whole (divide), in the smaller unit; ``number``
    — how many (multiply), how much more in the smaller unit (add_more), or how many equal
    parts (divide)."""

    def sample(self, schema: dict, rng: random.Random) -> dict:
        form, pair = rng.choice(FORMS), rng.choice(sorted(PAIRS))
        b = _base(pair)
        step = 5 if b == 100 else rng.choice([5, 10, 50])
        while True:
            whole = rng.randint(1, 4)
            part = step * rng.randint(1, (b - 1) // step)
            if form == "multiply":
                amount, number = whole * b + part, rng.randint(3, 9)
            elif form == "add_more":
                amount, number = (
                    whole * b + part,
                    step * rng.randint(b // (2 * step), (b - 1) // step),
                )
            else:
                number = rng.randint(3, 9)
                amount = number * (whole * b + part)
            params = {"form": form, "pair": pair, "amount": amount, "number": number}
            if self._ok(params) and self._sided(params):
                return params

    @staticmethod
    def _answer(params: dict) -> int:
        a, n = params["amount"], params["number"]
        return {"multiply": a * n, "add_more": 2 * a + n, "divide": a // n}[params["form"]]

    def _ok(self, params: dict) -> bool:
        form, a, n = params["form"], params["amount"], params["number"]
        b = _base(params["pair"])
        ans = self._answer(params)
        if form == "divide":
            shape = a % n == 0 and 3 <= n <= 9 and a % b != 0
        elif form == "multiply":
            shape = 3 <= n <= 9 and b < a < 5 * b and a % b != 0 and (a % b) * n >= b
        else:  # the extra is less than one of the larger unit; adding the parts carries
            shape = b < a < 5 * b and a % b != 0 and 0 < n < b and 2 * (a % b) + n >= b
        return shape and ans > b and ans % b != 0

    def _sided(self, params: dict) -> bool:
        b, ans = _base(params["pair"]), self._answer(params)
        vals = [v for v, _ in self._slips(params) if _prints(v, b, ans)]
        return any(v < ans for v in vals) and any(v > ans for v in vals)

    def solve(self, params: dict) -> dict:
        form, pair, a, n = params["form"], params["pair"], params["amount"], params["number"]
        big, small = PAIRS[pair]
        pb, ps = _units(pair)
        ans = self._answer(params)
        second = f"{n} {ps}" if form == "add_more" else str(n)
        text = STORIES[pair][form].format(q=_two(a, pair), n=second)
        if form == "multiply":
            steps = [
                (f"{_two(a, pair)} × {n} = {a} {ps} × {n} = {ans} {ps}.", f"{a}*{n}"),
                (f"{ans} {ps} = {_two(ans, pair)}.", f"{ans}"),
            ]
        elif form == "add_more":
            steps = [
                (
                    f"{SECOND[pair]} = {_two(a, pair)} + {n} {ps} = {_two(a + n, pair)}.",
                    f"{a}+{n}",
                ),
                (
                    f"Total = {_two(a, pair)} + {_two(a + n, pair)} = {_two(ans, pair)}.",
                    f"{a}+{a + n}",
                ),
            ]
        else:
            steps = [
                (f"{_two(a, pair)} ÷ {n} = {a} {ps} ÷ {n} = {ans} {ps}.", f"{a}/{n}"),
                (f"{ans} {ps} = {_two(ans, pair)}.", f"{ans}"),
            ]
        (step1, expr1), (step2, expr2) = steps
        return {
            "answer": from_total(ans, big, small),
            "intermediates": {
                "question_text": f"{text} Give your answer in {pb} and {ps}.",
                "step1": step1,
                "expr1": expr1,
                "step2": step2,
                "expr2": expr2,
            },
        }

    def _slips(self, params: dict) -> list[Slip]:
        form, pair, a, n = params["form"], params["pair"], params["amount"], params["number"]
        pb, ps = _units(pair)
        b = _base(pair)
        ans = self._answer(params)
        w, p = divmod(a, b)
        out: list[Slip]
        if form == "multiply":
            out = [
                (n * w * b + p, f"multiplied only the {pb}"),
                (w * b + n * p, f"multiplied only the {ps}"),
                (n * w * b + (n * p) % b, f"left out the {pb} carried from {n * p} {ps}"),
                (ans + b, f"carried 1 {pb} too many"),
            ]
            if b == 1000:  # 5760 g changed into 57 kg 60 g
                hundreds, rest = divmod(n * p, 100)
                out.append((n * w * b + hundreds * b + rest, f"took 1 {pb} as 100 {ps}"))
            return [
                *out,
                ((n + 1) * a, f"multiplied by {n + 1}"),
                (ans - b, f"carried 1 {pb} too few"),
            ]
        if form == "add_more":
            return [
                (a + n, "gave the second amount only"),
                (2 * a, f"left out the {n} {ps} more"),
                (2 * a + 2 * n, f"added the {n} {ps} twice"),
                (2 * a - n, f"took the {n} {ps} away instead of adding it"),
                (ans - b, f"left out the 1 {pb} carried from the {ps}"),
                (ans + b, f"carried 1 {pb} too many"),
            ]
        rw, rp = divmod(ans, b)
        out = [(ans + b, f"1 {pb} too many"), (ans - b, f"1 {pb} too few")]
        tens = 100 if b == 1000 else 10
        if rp % tens == 0:  # 1.2 m (1 m 20 cm) read as 1 m 2 cm
            shown = dec(Fraction(ans, b))
            out.insert(
                0, (rw * b + rp // tens, f"read {shown} {pb} as {rw} {pb} {rp // tens} {ps}")
            )
        if w >= n:  # the larger unit shared, the smaller one not
            out.append(((w // n) * b + p, f"divided the {pb} by {n} but not the {ps}"))
        if w >= n and w % n and p % n == 0:  # the larger unit's remainder dropped
            out.append(((w // n) * b + p // n, f"left out the {pb} left over when dividing"))
        return out

    @spread_sides
    def distractors(self, params: dict, solution: dict) -> list[Slip]:
        """Wrong totals, in the smaller unit, best first."""
        return self._slips(params)

    def validate(self, params: dict, solution: dict) -> dict:
        b = _base(params["pair"])
        big, small = solution["answer"]["parts"]
        got = big["value"] * b + small["value"]
        form, a, n = params["form"], params["amount"], params["number"]
        verified = {
            "multiply": got % n == 0 and got // n == a,  # shared back out
            "add_more": got - a - a == n,
            "divide": got * n == a,
        }[form]
        checks = {
            "params_in_range": self._ok(params),
            "unit_pair": (big["unit"], small["unit"]) == PAIRS[params["pair"]],
            "answer_verified": verified,
        }
        return {"ok": all(checks.values()), "checks": checks}


# --------------------------------------------------------------------------- to a decimal


class MeasurementToDecimalSolver:
    """``pair`` — the two units; ``form`` — ``mixed`` ("3 kg 45 g") or ``small`` ("3045 g");
    ``amount`` — the measurement in the smaller unit (never a whole number of the larger)."""

    mcq_three_places = True  # 3.045 kg's options may have 3 places too (never m and cm's)

    def sample(self, schema: dict, rng: random.Random) -> dict:
        pair, form = rng.choice(sorted(PAIRS)), rng.choice(["mixed", "small"])
        b = _base(pair)
        while True:
            whole = rng.randint(1 if form == "mixed" else 0, 9)
            # mostly a part with a zero after the point (45 g = 0.045 kg), the classic trap
            low = rng.random() < 0.6
            part = rng.randint(1, b // 10 - 1) if low else rng.randint(b // 10 + 1, b - 1)
            params = {"pair": pair, "form": form, "amount": whole * b + part}
            if self._ok(params) and self._sided(params):
                return params

    @staticmethod
    def _ok(params: dict) -> bool:
        b = _base(params["pair"])
        a = params["amount"]
        return a % b != 0 and a < 10 * b and (params["form"] == "small" or a > b)

    def _sided(self, params: dict) -> bool:
        ans = Fraction(params["amount"], _base(params["pair"]))
        vals = [Fraction(v) for v, _ in self._slips(params) if v > 0 and v != ans]
        return any(v < ans for v in vals) and any(v > ans for v in vals)

    def solve(self, params: dict) -> dict:
        pair, a = params["pair"], params["amount"]
        big, _ = PAIRS[pair]
        pb, ps = _units(pair)
        b = _base(pair)
        x = dec(Fraction(a, b))
        shown = _two(a, pair) if params["form"] == "mixed" else f"{a} {ps}"
        w, p = divmod(a, b)
        if params["form"] == "mixed" and w:
            step1 = f"1 {pb} = {b} {ps}, so {p} {ps} = {dec(Fraction(p, b))} {pb}."
            step2 = f"{shown} = {w} {pb} + {dec(Fraction(p, b))} {pb} = {x} {pb}."
        else:
            step1 = f"1 {pb} = {b} {ps}."
            step2 = f"{a} {ps} = ({a} ÷ {b}) {pb} = {x} {pb}."
        return {
            "answer": {"type": "decimal", "value": float(x), "dp": None, "unit": big},
            "intermediates": {
                "question_text": f"Express {shown} in {pb}.",
                "step1": step1,
                "step2": step2,
                "expr2": f"{a}/{b}",
            },
        }

    def _slips(self, params: dict) -> list[Slip]:
        pair, a = params["pair"], params["amount"]
        pb, ps = _units(pair)
        b = _base(pair)
        w, p = divmod(a, b)
        shown = _two(a, pair) if params["form"] == "mixed" else f"{a} {ps}"
        out: list[Slip] = []
        if p < b // 10:  # 3 kg 45 g written as 3.45 kg: the zero after the point left out
            v = w + Fraction(p, 10 ** len(str(p)))
            out.append((v, f"wrote {shown} as {dec(v)} {pb}"))
        out += [
            (Fraction(a, b // 10), f"divided by {b // 10} instead of {b}"),
            (Fraction(p, b), f"left out the {w} {pb}") if w else (Fraction(a, b * 10), ""),
            (Fraction(w), f"left out the {p} {ps}"),
            (Fraction(a, b * 10), f"divided by {b * 10} instead of {b}"),
        ]
        ans = Fraction(a, b)
        # an answer in m has 2 places, so its options do too (no "0.045 m" for 45 cm)
        places = 2 if b == 100 else 3
        return [
            (v, why)
            for v, why in out
            if why and v != ans and v > 0 and (v * 10**places).denominator == 1
        ]

    @spread_sides
    def distractors(self, params: dict, solution: dict) -> list[Slip]:
        """Wrong decimals (in the larger unit), best first."""
        return self._slips(params)

    def validate(self, params: dict, solution: dict) -> dict:
        got = Fraction(str(solution["answer"]["value"]))
        checks = {
            "params_in_range": self._ok(params),
            "unit_is_the_larger_one": solution["answer"]["unit"] == PAIRS[params["pair"]][0],
            # converted back: the decimal times the base is the measurement asked about
            "answer_verified": got * _base(params["pair"]) == params["amount"],
        }
        return {"ok": all(checks.values()), "checks": checks}


register("measurement_compound", MeasurementCompoundSolver())
register("measurement_to_decimal", MeasurementToDecimalSolver())

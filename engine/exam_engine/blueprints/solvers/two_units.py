"""Solvers for three blueprints answered in two units, a ``compound`` answer (EXA-198, schema
1.19.0). None is on a difficulty ladder.

* ``speed_hmin``         (P6, 2 marks, Speed) — "Mr Tan drove 186 km at an average speed of
                         72 km/h. How long did the journey take? Give your answer in h and min."
                         2 h 35 min. The numbers make the minutes whole.
* ``time_add_hmin``      (P5, 2 marks, Time) — durations added or subtracted, carrying (or
                         borrowing) 60 min: "Ravi spent 1 h 45 min reading on Saturday and
                         2 h 35 min reading on Sunday. How much time did Ravi spend reading on
                         the two days altogether? Give your answer in h and min." 4 h 20 min. A
                         third kind gives both times in minutes ("95 min").
* ``measure_left_mixed`` (P5, 2 marks, Measurement) — what is left of a whole number of kg, ℓ or
                         km after two amounts are taken away, in kg and g, ℓ and mℓ, or km and
                         m: "A bag held 5 kg of rice. Mei Ling used 1 kg 350 g of the rice to
                         cook lunch and 875 g to cook dinner. How much rice did Mei Ling have
                         left? Give your answer in kg and g." 2 kg 775 g.

Exact by construction (ADR-0014): every amount is a whole number of the smaller unit and the
maths runs on integers. The answer is never a whole number of the larger unit, and always at
least one of it (``compound``'s load gate). The ``distractors`` hooks give wrong totals in the
smaller unit (``mcq`` prints them back in the two units): 1 h taken as 100 min, the decimal part
of the hours read as minutes, 1 kg taken as 100 g, the carry or the borrow left out.

Names and the activity are cosmetic (W1a): they appear only in the YAML templates, between the
number-bearing fragments the solver builds, so ``solve()`` never reads them.
"""

from __future__ import annotations

import random
from fractions import Fraction

from ...compound import from_total
from ...units import printed_unit
from ..base import Slip, spread_sides
from ..registry import register
from .decimals import NAME_POOL as ADULTS
from .decimals import dec
from .money import NAME_POOL as PUPILS


def hm(minutes: int) -> str:
    """``2 h 35 min`` (``2 h`` / ``35 min`` when a part is 0)."""
    h, m = divmod(minutes, 60)
    return " ".join(x for x in (f"{h} h" if h else "", f"{m} min" if m else "") if x)


def _hm_ok(total: int | Fraction, base: int) -> bool:
    """A total prints as a two-unit answer: at least one of the larger unit, not a whole one."""
    return total > base and total % base != 0


def _mixed(h: Fraction) -> str:
    """``2 7/12`` for a time in hours (a PSLE working writes the mixed number)."""
    whole, rest = divmod(h.numerator, h.denominator)
    if not whole:
        return f"{rest}/{h.denominator}"
    return f"{whole} {rest}/{h.denominator}" if rest else str(whole)


def _both_sides(solver, params: dict, answer: int) -> bool:
    """At least two of the solver's slips below the answer and two above, so the multiple-choice
    copy can put the answer in any place (EXA-156). The samplers draw only such questions; the
    parameter space (``_ok``) is wider."""
    slips = [v for v, _ in solver.distractors(params, {})]
    return sum(v < answer for v in slips) >= 2 and sum(v > answer for v in slips) >= 2


# ------------------------------------------------------------------ speed (P6)

SPEEDS = range(40, 97)  # km/h
TIMES = range(125, 300, 5)  # minutes: over 2 h (so "an hour too few" is a time), under 5 h


class SpeedHminSolver:
    """``name`` — an adult driver (cosmetic); ``speed`` — km/h; ``minutes`` — the journey time,
    so the distance is ``speed × minutes / 60`` km, a whole number."""

    def sample(self, schema: dict, rng: random.Random) -> dict:
        while True:
            params: dict = {
                "name": rng.choice(ADULTS),
                "speed": rng.choice(SPEEDS),
                "minutes": rng.choice(TIMES),
            }
            # about half the journeys have two slips each side of the answer
            if self._ok(params) and _both_sides(self, params, params["minutes"]):
                return params

    @staticmethod
    def _ok(params: dict) -> bool:
        s, m = params["speed"], params["minutes"]
        return s in SPEEDS and m in TIMES and m % 60 != 0 and (s * m) % 60 == 0

    def solve(self, params: dict) -> dict:
        s, m = params["speed"], params["minutes"]
        d = s * m // 60
        hours = Fraction(d, s)
        h, rest = divmod(m, 60)
        frac = hours - h
        return {
            "answer": from_total(m, "h", "min"),
            "intermediates": {
                "distance": d,
                "step1": f"Time taken = {d} km ÷ {s} km/h = {_mixed(hours)} h.",
                "expr1": f"{d}/{s}",
                "step2": (
                    f"{_mixed(frac)} h = {_mixed(frac)} × 60 min = {rest} min, "
                    f"so the journey took {h} h {rest} min."
                ),
                "expr2": f"{d}*60/{s}",
            },
        }

    @spread_sides
    def distractors(self, params: dict, solution: dict) -> list[Slip]:
        """Wrong journey times, in minutes, best first."""
        s, m = params["speed"], params["minutes"]
        d = s * m // 60
        h = m // 60
        out: list[Slip] = []
        # 2.5833... h read as 2 h 58 min: the first two decimal places taken as minutes
        hundredths = int((Fraction(d, s) - h) * 100)
        if hundredths < 60:
            shown = dec(Fraction(100 * h + hundredths, 100))
            out.append((h * 60 + hundredths, f"read {shown} h as {h} h {hundredths} min"))
        # 155 min written as 1 h 55 min: 1 h taken as 100 min
        if m >= 100 and m % 100 < 60:
            out.append(((m // 100) * 60 + m % 100, f"wrote {m} min as {m // 100} h {m % 100} min"))
        # 2 7/12 h read as 2 h 7 min: the fraction's numerator taken as minutes
        frac = Fraction(d, s) - h
        if 5 <= frac.numerator < 60:
            out.append(
                (
                    h * 60 + frac.numerator,
                    f"read {_mixed(h + frac)} h as {h} h {frac.numerator} min",
                )
            )
        # 186 km = 2 × 72 km + 42 km: the 42 km left over read as 42 min
        left = d - h * s
        if 0 < left < 60:
            out.append((h * 60 + left, f"took the {left} km left over as {left} min"))
        # an hour out either way, so the slips lie on both sides of the answer (EXA-156)
        out += [(m + 60, "counted one hour too many"), (m - 60, "counted one hour too few")]
        return [(v, why) for v, why in out if v != m and _hm_ok(v, 60)]

    def validate(self, params: dict, solution: dict) -> dict:
        s, m = params["speed"], params["minutes"]
        d = s * m // 60
        big, small = solution["answer"]["parts"]
        checks = {
            "params_in_range": self._ok(params),
            # driven back: the answer's time at the speed covers the distance
            "answer_verified": Fraction(s * (big["value"] * 60 + small["value"]), 60) == d,
        }
        return {"ok": all(checks.values()), "checks": checks}


# ------------------------------------------------------------------ time (P5)

ACTIVITIES = [
    "reading",
    "doing homework",
    "practising the piano",
    "cycling",
    "swimming",
    "drawing",
    "gardening",
    "playing badminton",
]
TIME_KINDS = ("add", "subtract", "minutes")


class TimeAddHminSolver:
    """``kind`` — add (two times in h and min), subtract (how much more on Sunday) or minutes
    (two times in minutes, added); ``first`` and ``second`` — Saturday's and Sunday's time in
    minutes; ``name`` and ``activity`` — cosmetic."""

    ITEM_POOL = ACTIVITIES

    def sample(self, schema: dict, rng: random.Random) -> dict:
        kind = rng.choice(TIME_KINDS)
        while True:
            if kind == "minutes":
                first, second = (5 * rng.randint(13, 23) for _ in range(2))  # 65-115 min
            else:
                first, second = (60 * rng.randint(1, 3) + 5 * rng.randint(1, 11) for _ in range(2))
            params = {
                "name": rng.choice(PUPILS),
                "activity": rng.choice(ACTIVITIES),
                "kind": kind,
                "first": first,
                "second": second,
            }
            if self._ok(params):
                return params

    @staticmethod
    def _ok(params: dict) -> bool:
        kind, a, b = params["kind"], params["first"], params["second"]
        if a % 5 or b % 5 or a == b:
            return False
        if kind == "minutes":  # both under 2 h, at least one over an hour, the sum carries
            return 30 <= a < 120 and 30 <= b < 120 and max(a, b) > 60 and _hm_ok(a + b, 60)
        if not (a > 60 and b > 60 and a % 60 and b % 60 and a < 240 and b < 240):
            return False
        if kind == "add":  # the minutes carry: 45 min + 35 min = 1 h 20 min
            return a % 60 + b % 60 > 60
        # subtract: Sunday the longer, by over an hour, and the minutes borrow
        return b - a > 60 and _hm_ok(b - a, 60) and b % 60 < a % 60

    def solve(self, params: dict) -> dict:
        kind, a, b = params["kind"], params["first"], params["second"]
        (ah, am), (bh, bm) = divmod(a, 60), divmod(b, 60)
        if kind == "subtract":
            ans = b - a
            question = (" How much more time did ", " spend ", " on Sunday than on Saturday?")
            steps = [
                (f"{hm(b)} = {bh - 1} h {bm + 60} min.", f"{bh - 1}*60+{bm + 60}"),
                (
                    f"{bh - 1} h {bm + 60} min − {hm(a)} = {hm(ans)}.",
                    f"({bh - 1}-{ah})*60+({bm + 60}-{am})",
                ),
            ]
        else:
            ans = a + b
            question = (" How much time did ", " spend ", " on the two days altogether?")
            if kind == "minutes":
                steps = [(f"{a} min + {b} min = {ans} min.", f"{a}+{b}")]
                steps.append((f"{ans} min = {hm(ans)}.", f"{ans}"))
            else:
                mins = am + bm
                steps = [
                    (f"{hm(a)} + {hm(b)} = {ah + bh} h {mins} min.", f"({ah}+{bh})*60+{mins}"),
                    (
                        f"{mins} min = {hm(mins)}, so the time is {ah + bh} h + {hm(mins)} "
                        f"= {hm(ans)}.",
                        f"{ah + bh}*60+{mins}",
                    ),
                ]
        shown = (lambda t: f"{t} min") if kind == "minutes" else hm
        (step1, expr1), (step2, expr2) = steps
        return {
            "answer": from_total(ans, "h", "min"),
            "intermediates": {
                "first_text": shown(a),
                "second_text": shown(b),
                "q1": question[0],
                "q2": question[1],
                "q3": question[2] + " Give your answer in h and min.",
                "step1": step1,
                "expr1": expr1,
                "step2": step2,
                "expr2": expr2,
            },
        }

    @spread_sides
    def distractors(self, params: dict, solution: dict) -> list[Slip]:
        """Wrong times, in minutes, best first."""
        kind, a, b = params["kind"], params["first"], params["second"]
        (ah, am), (bh, bm) = divmod(a, 60), divmod(b, 60)
        out: list[Slip] = []
        if kind == "add":
            mins = am + bm
            out.append(((ah + bh) * 60 + mins - 60, f"left out the 1 h carried from {mins} min"))
            if mins >= 100:  # 55 min + 50 min = 105 min written as 1 h 5 min
                out.append(((ah + bh + 1) * 60 + mins - 100, "took 1 h as 100 min"))
            # 1 h 45 min + 2 h 35 min as 1.45 h + 2.35 h = 3.8 h = 3 h 48 min
            hours = Fraction(100 * (ah + bh) + mins, 100)
            out.append(
                (
                    int(hours * 60),
                    f"added the times as {ah}.{am:02d} h + {bh}.{bm:02d} h = {dec(hours)} h",
                )
            )
            out.append((a + b + 60, "carried 1 h twice"))
        elif kind == "subtract":
            out.append(
                ((bh - ah) * 60 + am - bm, f"took {bm} min from {am} min instead of borrowing")
            )
            out.append((b - a + 60, "borrowed 1 h but did not take it from the hours"))
            out.append((b - a - 60, "took 1 h from the hours twice when borrowing"))
            out.append(
                (
                    (bh - ah - 1) * 60 + am - bm,
                    f"took 1 h from the hours but {bm} min from {am} min",
                )
            )
            if bm + 100 - am < 60:  # borrowed 100 min instead of 60
                out.append(((bh - 1 - ah) * 60 + bm + 100 - am, "took 1 h as 100 min"))
        else:
            t = a + b
            if t % 100 < 60:  # 175 min written as 1 h 75 min is not a time; 165 as 1 h 65 neither
                out.append(
                    ((t // 100) * 60 + t % 100, f"wrote {t} min as {t // 100} h {t % 100} min")
                )
            out.append((t + 60, "counted one hour too many"))
            out.append((t - 60, "counted one hour too few"))
        right = b - a if kind == "subtract" else a + b
        return [(v, why) for v, why in out if v != right and _hm_ok(v, 60)]

    def validate(self, params: dict, solution: dict) -> dict:
        kind, a, b = params["kind"], params["first"], params["second"]
        big, small = solution["answer"]["parts"]
        got = big["value"] * 60 + small["value"]
        checks = {
            "params_in_range": self._ok(params),
            # the other way round: Saturday's time and the answer make Sunday's (or the total)
            "answer_verified": (a + got == b) if kind == "subtract" else (got - a == b),
        }
        return {"ok": all(checks.values()), "checks": checks}


# ------------------------------------------------------------------ measurement (P5)

# pair -> (larger unit, smaller unit); 1 larger = 1000 smaller
MEASURE_PAIRS: dict[str, tuple[str, str]] = {
    "kg_g": ("kg", "g"),
    "l_ml": ("l", "ml"),
    "km_m": ("km", "m"),
}
# context -> its unit pair (the story around it: _measure_story)
CONTEXTS: dict[str, str] = {
    "rice": "kg_g",
    "flour": "kg_g",
    "juice": "l_ml",
    "water": "l_ml",
    "route": "km_m",
}


class MeasureLeftMixedSolver:
    """``context`` — what is measured (its unit pair follows); ``whole`` — the whole amount at
    first, in the larger unit; ``first`` — the first amount taken, in the smaller unit (over
    one of the larger); ``second`` — the second, in the smaller unit (under one of the
    larger); ``name`` — cosmetic."""

    def sample(self, schema: dict, rng: random.Random) -> dict:
        context = rng.choice(sorted(CONTEXTS))
        while True:
            whole = rng.randint(3, 9) if context != "route" else rng.randint(5, 12)
            first = 1000 * rng.randint(1, max(1, whole // 2)) + 5 * rng.randint(21, 199)
            second = 5 * rng.randint(21, 199)
            params = {
                "name": rng.choice(PUPILS),
                "context": context,
                "whole": whole,
                "first": first,
                "second": second,
            }
            if self._ok(params) and _both_sides(self, params, 1000 * whole - first - second):
                return params

    @staticmethod
    def _ok(params: dict) -> bool:
        w, a, b = params["whole"], params["first"], params["second"]
        left = 1000 * w - a - b
        return (
            params["context"] in CONTEXTS
            and a > 1000
            and a % 1000 >= 100  # 1 kg 350 g, never 1 kg 35 g
            and a % 5 == 0
            and 100 <= b < 1000
            and b % 5 == 0
            and a % 1000 != b  # two different amounts of the smaller unit
            and _hm_ok(left, 1000)
        )

    def solve(self, params: dict) -> dict:
        w, a, b = params["whole"], params["first"], params["second"]
        big, small = MEASURE_PAIRS[CONTEXTS[params["context"]]]
        pb, ps = printed_unit(big), printed_unit(small)

        def mixed(x: int) -> str:
            return f"{x // 1000} {pb} {x % 1000} {ps}" if x % 1000 else f"{x // 1000} {pb}"

        left = 1000 * w - a - b
        s0, s1, s2 = _measure_story(params["context"], w, mixed(a), f"{b} {ps}")
        return {
            "answer": from_total(left, big, small),
            "intermediates": {
                "s0": s0,
                "s1": s1,
                "s2": s2 + f" Give your answer in {pb} and {ps}.",
                "step1": f"{mixed(a)} + {b} {ps} = {a} {ps} + {b} {ps} = {a + b} {ps}.",
                "expr1": f"{a}+{b}",
                "step2": (
                    f"{w} {pb} − {a + b} {ps} = {1000 * w} {ps} − {a + b} {ps} = {left} {ps} "
                    f"= {mixed(left)}."
                ),
                "expr2": f"{1000 * w}-{a + b}",
            },
        }

    @spread_sides
    def distractors(self, params: dict, solution: dict) -> list[Slip]:
        """Wrong amounts left, in the smaller unit, best first."""
        w, a, b = params["whole"], params["first"], params["second"]
        big, small = MEASURE_PAIRS[CONTEXTS[params["context"]]]
        pb, ps = printed_unit(big), printed_unit(small)
        left = 1000 * w - a - b
        ah, am = divmod(a, 1000)
        out = [
            (left + 1000, f"changed 1 {pb} into 1000 {ps} but did not take it from the {pb}"),
            # 5 kg − 1 kg 350 g taken as 4 kg 350 g, then 875 g taken away
            (
                1000 * (w - ah) + am - b,
                f"took {w} {pb} − {ah} {pb} {am} {ps} as {w - ah} {pb} {am} {ps}",
            ),
            (1000 * w - a, f"took away only the first amount, not the {b} {ps}"),
            (1000 * w - a + b, f"added the {b} {ps} instead of taking it away"),
            # below the answer (EXA-156: slips on both sides, none mirroring one above)
            (left - (1000 - b), f"took the {b} {ps} as 1 {pb}"),
            (left - (1000 - am), f"took {ah} {pb} {am} {ps} as {ah + 1} {pb}"),
            (left - 1000, f"took 1 {pb} from the {pb} twice when changing it into {ps}"),
        ]
        return [(v, why) for v, why in out if v != left and _hm_ok(v, 1000)]

    def validate(self, params: dict, solution: dict) -> dict:
        w, a, b = params["whole"], params["first"], params["second"]
        big, small = solution["answer"]["parts"]
        got = big["value"] * 1000 + small["value"]
        checks = {
            "params_in_range": self._ok(params),
            "unit_pair": (big["unit"], small["unit"]) == MEASURE_PAIRS[CONTEXTS[params["context"]]],
            # put back: what is left and both amounts make the whole amount again
            "answer_verified": got + a + b == 1000 * w,
        }
        return {"ok": all(checks.values()), "checks": checks}


def _measure_story(context: str, whole: int, first: str, second: str) -> tuple[str, str, str]:
    """The text around the two names: ``{s0}{name}{s1}{name}{s2}``."""
    pw = f"{whole} {printed_unit(MEASURE_PAIRS[CONTEXTS[context]][0])}"
    if context in ("rice", "flour"):
        use = ("cook lunch", "cook dinner") if context == "rice" else ("bake bread", "bake a cake")
        return (
            f"A bag held {pw} of {context}. ",
            f" used {first} of the {context} to {use[0]} and {second} to {use[1]}. "
            f"How much {context} did ",
            " have left?",
        )
    if context == "juice":
        return (
            f"A jug held {pw} of orange juice. ",
            f" poured {first} of the juice into a bottle and {second} into some cups. "
            "How much orange juice did ",
            " have left in the jug?",
        )
    if context == "water":
        return (
            f"A pail held {pw} of water. ",
            f" used {first} of the water to wash a bicycle and {second} to water some plants. "
            "How much water did ",
            " have left in the pail?",
        )
    return (
        f"A cycling route is {pw} long. ",
        f" cycled {first} before lunch and {second} after lunch. How much farther must ",
        " cycle to finish the route?",
    )


register("speed_hmin", SpeedHminSolver())
register("time_add_hmin", TimeAddHminSolver())
register("measure_left_mixed", MeasureLeftMixedSolver())

"""Solvers for five blueprints that read like real papers (EXA-198): a stated answer format
("correct to 1 decimal place", "to the nearest percent"), mixed units in the stem, and 4- to
5-digit numbers. None is on a difficulty ladder.

* ``decimals_rounding``   (P5, 1 mark)  — "Round 18.462 to 1 decimal place." (or to the nearest
                                          whole number, or to 2 decimal places).
* ``percentage_nearest``  (P6, 2 marks) — "368 of the 1245 pupils in a school wear spectacles.
                                          What percentage ...? Give your answer to the nearest
                                          percent."
* ``speed_1dp``           (P6, 2 marks) — "Ali cycled 37 km in 2 h 45 min. Find Ali's average
                                          speed in km/h, correct to 1 decimal place."
* ``average_mixed``       (P5, 2 marks) — "Four parcels weigh 2 kg 450 g, 1 kg 980 g, ... Find
                                          their average mass in g." (a whole number of g).
* ``whole_numbers_large`` (P5, 2 marks) — "A stadium has 12 450 seats for a match. 8975 tickets
                                          were sold on Friday and 2836 on Saturday. How many
                                          tickets were not sold?"

Exact by construction (ADR-0014): every quantity is a whole number or a ``Fraction``, rounding
is :func:`blueprints.base.round_half_up` (a half rounds up, as primary school rounds), and a
float appears only as the canonical answer's ``value``, built from the exact rounded string.
A rounded answer carries ``dp`` (the places the question asks for), so it prints with exactly
that many places: ``12.0``, ``3.50`` (``units.printed_number``). The samplers draw only numbers
that need rounding, rounding up about as often as down.

Numbers of five or more digits print with a space between groups of three (``12 450``), four
digits without (``8975``), as ``whole_numbers_numerals`` prints them (:func:`numeral`). An
integer answer prints as stored, so ``whole_numbers_large`` keeps its answer under 10 000.

Names are cosmetic (W1a): they appear only in the YAML templates, never in ``solve()``.
"""

from __future__ import annotations

import random
from fractions import Fraction

from ...units import printed_unit
from ..base import round_half_up, spread_sides
from ..registry import register
from .place_value import numeral

NAME_POOL = [
    "Ali",
    "Mei Ling",
    "Ravi",
    "Nurul",
    "Daniel",
    "Siew Lan",
    "Hafiz",
    "Priya",
    "Jun Hao",
    "Aisha",
]


# speed_1dp's drivers are grown-ups (children cycle, run and walk)
ADULT_NAMES = ["Mr Lim", "Mrs Tan", "Mr Rahman", "Ms Devi", "Mrs Wong", "Mr Goh"]


def fixed(x: Fraction, dp: int) -> str:
    """``x`` (already at most ``dp`` places) with exactly ``dp`` places: ``12.0``, ``3.50``."""
    scaled = x * 10**dp
    assert scaled.denominator == 1, (x, dp)
    n = int(scaled)
    if dp == 0:
        return str(n)
    whole, frac = divmod(n, 10**dp)
    return f"{whole}.{frac:0{dp}d}"


def places_of(x: Fraction) -> int:
    """How many decimal places ``x`` has (at most 6 looked for; more counts as 7)."""
    return next((k for k in range(7) if (x * 10**k).denominator == 1), 7)


def working(x: Fraction) -> str:
    """``x`` in the working before it is rounded: exact when it has at most 2 places
    (``13.45``), else cut to 2 places with an ellipsis (``29.55…``), never rounded, so the
    working never rounds twice."""
    if places_of(x) <= 2:
        return fixed(x, places_of(x))
    return fixed(Fraction(int(x * 100), 100), 2) + "…"


def decimal_answer(x: Fraction, dp: int, unit: str) -> dict:
    """The canonical answer: an integer when ``dp`` is 0, else a decimal at ``dp`` places."""
    if dp == 0:
        return {"type": "integer", "value": int(x), "unit": unit}
    return {"type": "decimal", "value": float(fixed(x, dp)), "dp": dp, "unit": unit}


def other_way(x: Fraction, dp: int) -> Fraction:
    """``x`` rounded the wrong way at ``dp`` places: up when it rounds down, cut off (the
    digits after the place left out) when it rounds up."""
    unit = Fraction(1, 10**dp)
    down = Fraction(int(x / unit)) * unit
    return down + unit if round_half_up(x, dp) == down else down


def _dedupe(slips: list[tuple[Fraction, str]], answer: Fraction) -> list[tuple[Fraction, str]]:
    seen = {answer}
    out = []
    for v, why in slips:
        if v not in seen:
            seen.add(v)
            out.append((v, why))
    return out


def _rounds_well(x: Fraction, dp: int) -> bool:
    """``x`` needs rounding to ``dp`` places and is not a tie (a half rounds up, but a tie is
    not the skill these questions test)."""
    scaled = x * 10**dp
    return scaled.denominator != 1 and (scaled - int(scaled)) != Fraction(1, 2)


# ------------------------------------------------------------------ decimals_rounding

DP_TEXT = {0: "the nearest whole number", 1: "1 decimal place", 2: "2 decimal places"}
COLUMN = {0: "ones", 1: "tenths", 2: "hundredths", 3: "thousandths"}


def _digit(x: Fraction, place: int) -> int:
    """The digit of ``x`` in decimal place ``place`` (0 = ones, 1 = tenths, ...)."""
    return int(x * 10**place) % 10


class DecimalsRoundingSolver:
    """``number`` — the decimal as a whole number of ``10 ** -places`` (18462 with ``places``
    3 is 18.462), its last digit not 0; ``dp`` — the places asked for (0 = the nearest whole
    number), fewer than ``places``."""

    # Rounding's real slips mostly lie on one side of the answer (cut off below a rounded-up
    # answer; rounded up, or not rounded, above a rounded-down one), so ascending options
    # would need a generic near miss to move the answer: a seeded order keeps every wrong
    # option a named slip (as decimals_compare, EXA-141).
    mcq_ascending = False

    def sample(self, schema: dict, rng: random.Random) -> dict:
        while True:
            dp = rng.choice([0, 1, 2])
            # the nearest whole number from at least 2 places (11.24, not 11.2), so the options
            # can be real slips (11.2, 12, 10), not a near miss
            places = rng.randint(max(dp + 1, 2), 3)
            whole = rng.randint(1, 99) if dp < 2 else rng.randint(0, 30)
            digits = [rng.randint(0, 9) for _ in range(places)]
            up = rng.random() < 0.5
            digits[dp] = rng.randint(5, 9) if up else rng.randint(0, 4)
            trap = rng.random()
            if up and trap < 0.3:  # the carry: 3.96 -> 4.0, 18.97 -> 19.0, 29.6 -> 30
                digits[:dp] = [9] * dp
                if dp == 0:
                    whole = whole - whole % 10 + 9
            elif not up and trap < 0.3 and places >= dp + 2:  # 18.449 -> 18.4, not 18.5
                digits[dp], digits[dp + 1] = 4, rng.randint(5, 9)
            if digits[-1] == 0:
                continue
            number = whole * 10**places + int("".join(map(str, digits)))
            params = {"number": number, "places": places, "dp": dp}
            if self._ok(params):
                return params

    @staticmethod
    def _value(params: dict) -> Fraction:
        return Fraction(params["number"], 10 ** params["places"])

    def _ok(self, params: dict) -> bool:
        x = self._value(params)
        return (
            params["dp"] in DP_TEXT
            and max(params["dp"] + 1, 2) <= params["places"] <= 3
            and params["number"] % 10 != 0
            and 0 < x < 100
            and round_half_up(x, params["dp"]) > 0
            # it needs rounding; a 5 with nothing after it rounds up (2.45 -> 2.5), as taught
            and (x * 10 ** params["dp"]).denominator != 1
        )

    def solve(self, params: dict) -> dict:
        x, dp = self._value(params), params["dp"]
        ans = round_half_up(x, dp)
        shown = fixed(x, params["places"])
        d, r = _digit(x, dp), _digit(x, dp + 1)
        way = "5 or more, so round up" if r >= 5 else "less than 5, so round down"
        return {
            "answer": decimal_answer(ans, dp, ""),
            "intermediates": {
                "number_text": shown,
                "place_text": DP_TEXT[dp],
                "step1": f"The digit in the {COLUMN[dp]} place is {d}. The digit to its right, "
                f"in the {COLUMN[dp + 1]} place, is {r}.",
                "step2": f"{r} is {way}: {shown} ≈ {fixed(ans, dp)}.",
            },
        }

    @spread_sides
    def distractors(self, params: dict, solution: dict) -> list[tuple[int | Fraction, str]]:
        """Rounding slips, best first: the wrong way (rounding down, also the digit made 1
        smaller), one digit at a time from the last, to another place, not rounded at all."""
        x, dp, places = self._value(params), params["dp"], params["places"]
        ans = round_half_up(x, dp)
        out: list[tuple[Fraction, str]] = []
        unit, col = Fraction(1, 10**dp), COLUMN[dp]
        if ans > x:
            out.append((other_way(x, dp), "left out the digits instead of rounding up"))
            down = other_way(x, dp)
            if _digit(x, dp) == 9 and down - 9 * unit > 0:  # 3.96 -> 3.0, not 4.0
                out.append((down - 9 * unit, f"made the {col} digit 0 without carrying 1"))
        else:
            out.append((other_way(x, dp), "rounded up instead of down"))
            # "round down" read as "make the digit smaller": 23.581 -> 23.57
            out.append((ans - unit, f"took 1 from the {col} digit to round down"))
        stepwise = x
        for p in range(places - 1, dp - 1, -1):
            stepwise = round_half_up(stepwise, p)
        out.append((stepwise, "rounded one digit at a time, starting from the last"))
        for other in sorted(range(places), key=lambda p: (abs(p - dp), -p)):
            if other != dp:
                out.append((round_half_up(x, other), f"rounded to {DP_TEXT[other]}"))
        if dp == 0 and x > 10:
            out.append((round_half_up(x / 10, 0) * 10, "rounded to the nearest ten"))
        out.append((x, "did not round"))
        return list(_dedupe(out, ans))

    def validate(self, params: dict, solution: dict) -> dict:
        x, dp = self._value(params), params["dp"]
        a = solution["answer"]
        ans = Fraction(str(a["value"]))
        half = Fraction(1, 2 * 10**dp)
        checks = {
            "params_in_range": self._ok(params),
            "answer_at_the_places_asked": (ans * 10**dp).denominator == 1
            and (a["type"] == "integer" if dp == 0 else a.get("dp") == dp),
            # the nearest number with dp places: within half a place, a tie going up
            "answer_verified": abs(x - ans) < half or ans - x == half,
        }
        return {"ok": all(checks.values()), "checks": checks}


# ------------------------------------------------------------------ percentage_nearest

# context -> (the stem's facts, the question, what the rest of the whole are, whole range)
PERCENT_CONTEXTS: dict[str, tuple[str, str, str, tuple[int, int]]] = {
    "spectacles": (
        "{part} of the {whole} pupils in a school wear spectacles.",
        "What percentage of the pupils wear spectacles?",
        "the pupils who do not wear spectacles",
        (1000, 2999),
    ),
    "match": (
        "{whole} people watched a football match. {part} of them were children.",
        "What percentage of the people were children?",
        "the adults",
        (10000, 55000),
    ),
    "library": (
        "A library has {whole} books. {part} of them are storybooks.",
        "What percentage of the books are storybooks?",
        "the other books",
        (2000, 9999),
    ),
    "fun_run": (
        "{whole} runners took part in a fun run. {part} of them finished in under an hour.",
        "What percentage of the runners finished in under an hour?",
        "the runners who took an hour or more",
        (1500, 12000),
    ),
    "survey": (
        "{part} of the {whole} residents in a survey said that they cycle to work.",
        "What percentage of the residents said that they cycle to work?",
        "the residents who do not cycle to work",
        (1000, 4999),
    ),
}
PERCENT_RANGE = (8, 92)  # the percentage, so the part is neither tiny nor nearly all


def _percent(params: dict) -> Fraction:
    return Fraction(100 * params["part"], params["whole"])


class PercentageNearestSolver:
    """``part`` of ``whole`` (a 4- or 5-digit number); find the percentage to the nearest
    percent. ``context`` picks the story."""

    mcq_max = 100  # a share of a whole: an option over 100% is ruled out at a glance

    def sample(self, schema: dict, rng: random.Random) -> dict:
        context = rng.choice(sorted(PERCENT_CONTEXTS))
        lo, hi = PERCENT_CONTEXTS[context][3]
        up = rng.random() < 0.5
        while True:
            whole = rng.randint(lo, hi)
            part = rng.randint(whole * PERCENT_RANGE[0] // 100 + 1, whole * PERCENT_RANGE[1] // 100)
            params = {"context": context, "part": part, "whole": whole}
            p = _percent(params)
            if self._ok(params) and (round_half_up(p, 0) > p) == up:
                return params

    @staticmethod
    def _ok(params: dict) -> bool:
        if params["context"] not in PERCENT_CONTEXTS:
            return False
        lo, hi = PERCENT_CONTEXTS[params["context"]][3]
        p = _percent(params)
        return (
            lo <= params["whole"] <= hi
            and PERCENT_RANGE[0] < p < PERCENT_RANGE[1]
            and _rounds_well(p, 0)
        )

    def solve(self, params: dict) -> dict:
        part, whole = params["part"], params["whole"]
        facts, question, _, _ = PERCENT_CONTEXTS[params["context"]]
        p = _percent(params)
        ans = round_half_up(p, 0)
        return {
            "answer": decimal_answer(ans, 0, "%"),
            "intermediates": {
                "question_text": facts.format(part=numeral(part), whole=numeral(whole))
                + f" {question}",
                "step1": f"{numeral(part)} ÷ {numeral(whole)} × 100% = {working(p)}%.",
                "expr1": f"{part}/{whole}*100",
                "step2": f"{working(p)}% ≈ {ans}% (to the nearest percent).",
            },
        }

    @spread_sides
    def distractors(self, params: dict, solution: dict) -> list[tuple[int | Fraction, str]]:
        """Slips, best first: rounded the wrong way, the rest of the whole, to 1 decimal place.
        Never over 100% (``mcq_max``): a share of the pupils cannot pass it."""
        p = _percent(params)
        ans = round_half_up(p, 0)
        rest = PERCENT_CONTEXTS[params["context"]][2]
        wrong_way = (
            "left out the decimal part instead of rounding up"
            if ans > p
            else ("rounded up instead of down")
        )
        out: list[tuple[Fraction, str]] = [
            (other_way(p, 0), wrong_way),
            (round_half_up(100 - p, 0), f"gave the percentage of {rest}"),
            (round_half_up(p, 1), "gave the percentage to 1 decimal place"),
            (other_way(100 - p, 0), f"gave the percentage of {rest}, rounded the wrong way"),
        ]
        return list(_dedupe(out, ans))

    def validate(self, params: dict, solution: dict) -> dict:
        a = solution["answer"]
        p = _percent(params)
        checks = {
            "params_in_range": self._ok(params),
            "a_whole_percent": a["type"] == "integer" and a["unit"] == "%",
            # the nearest whole percent: within half a percent, never the tie (excluded)
            "answer_verified": abs(p - a["value"]) < Fraction(1, 2),
        }
        return {"ok": all(checks.values()), "checks": checks}


# ------------------------------------------------------------------ speed_1dp

# mode -> (the verb, km/h range)
SPEED_MODES: dict[str, tuple[str, tuple[int, int]]] = {
    "cycle": ("cycled", (10, 24)),
    "drive": ("drove", (40, 85)),
    "run": ("ran", (7, 13)),
    "walk": ("walked", (3, 6)),
}
MINUTES = (10, 15, 20, 25, 35, 40, 45, 50, 55)  # never 30: 2 h 30 min is 2.5 h, no slip


def time_text(hours: int, minutes: int) -> str:
    return f"{hours} h {minutes} min"


def _speed(params: dict) -> Fraction:
    return Fraction(params["distance"] * 60, params["hours"] * 60 + params["minutes"])


class Speed1dpSolver:
    """``name`` travelled ``distance`` km (``mode``: cycled, drove, ran, walked) in ``hours``
    h ``minutes`` min; find the average speed in km/h, correct to 1 decimal place."""

    def sample(self, schema: dict, rng: random.Random) -> dict:
        mode = rng.choice(sorted(SPEED_MODES))
        lo, hi = SPEED_MODES[mode][1]
        up = rng.random() < 0.5
        while True:
            hours = rng.randint(1, 3)
            minutes = rng.choice(MINUTES)
            target = Fraction(rng.randint(lo * 10, hi * 10), 10)
            distance = round(target * (hours * 60 + minutes) / 60)
            params = {
                "name": rng.choice(ADULT_NAMES if mode == "drive" else NAME_POOL),
                "mode": mode,
                "distance": distance,
                "hours": hours,
                "minutes": minutes,
            }
            s = _speed(params)
            if self._ok(params) and (round_half_up(s, 1) > s) == up:
                return params

    @staticmethod
    def _ok(params: dict) -> bool:
        if params["mode"] not in SPEED_MODES:
            return False
        lo, hi = SPEED_MODES[params["mode"]][1]
        s = _speed(params)
        return (
            params["minutes"] in MINUTES
            and 1 <= params["hours"] <= 3
            and params["distance"] >= 2
            and lo <= s <= hi
            and _rounds_well(s, 1)
        )

    def solve(self, params: dict) -> dict:
        d, h, m = params["distance"], params["hours"], params["minutes"]
        total = h * 60 + m
        s = _speed(params)
        ans = round_half_up(s, 1)
        return {
            "answer": decimal_answer(ans, 1, "km/h"),
            "intermediates": {
                "verb": SPEED_MODES[params["mode"]][0],
                "time_text": time_text(h, m),
                "step1": f"{time_text(h, m)} = {h} × 60 min + {m} min = {total} min.",
                "expr1": f"{h}*60+{m}",
                "step2": f"Average speed = {d} km ÷ {total} min = {d} ÷ {total} × 60 km/h "
                f"= {working(s)} km/h.",
                "expr2": f"{d}/{total}*60",
                "step3": f"{working(s)} km/h ≈ {fixed(ans, 1)} km/h (correct to 1 decimal place).",
            },
        }

    @spread_sides
    def distractors(self, params: dict, solution: dict) -> list[tuple[int | Fraction, str]]:
        """Slips, best first: the hours and minutes read as a decimal (2 h 45 min as 2.45 h),
        rounded the wrong way, to a whole number or 2 decimal places, 1 h taken as 100 min,
        the hours only."""
        d, h, m = params["distance"], params["hours"], params["minutes"]
        s = _speed(params)
        ans = round_half_up(s, 1)
        as_decimal = Fraction(d) / (h + Fraction(m, 100))
        out: list[tuple[Fraction, str]] = [
            (round_half_up(as_decimal, 1), f"took {h} h {m} min as {h}.{m:02d} h"),
            (
                other_way(s, 1),
                "left out the digits instead of rounding up"
                if ans > s
                else ("rounded up instead of down"),
            ),
            (round_half_up(s, 0), "rounded to the nearest whole number"),
            (round_half_up(s, 2), "rounded to 2 decimal places"),
            (round_half_up(Fraction(d * 60, h * 100 + m), 1), "took 1 h as 100 min"),
            (round_half_up(Fraction(d, h), 1), f"divided by {h} h only, leaving out the minutes"),
        ]
        return list(_dedupe(out, ans))

    def validate(self, params: dict, solution: dict) -> dict:
        a = solution["answer"]
        ans = Fraction(str(a["value"]))
        s = _speed(params)
        checks = {
            "params_in_range": self._ok(params),
            "one_decimal_place": a["type"] == "decimal" and a["dp"] == 1 and a["unit"] == "km/h",
            # within half of 0.1 km/h of distance ÷ time (a tie is never drawn), so the
            # nearest number with 1 decimal place
            "answer_verified": (ans * 10).denominator == 1 and abs(ans - s) < Fraction(1, 20),
        }
        return {"ok": all(checks.values()), "checks": checks}


# ------------------------------------------------------------------ average_mixed

# kind -> (big unit, small unit, small units in one big, range of one item in the small unit,
#          step of the drawn amounts, the items, the verb phrase, the measure, how it ends)
AVG_KINDS: dict[str, tuple[str, str, int, tuple[int, int], int, tuple[str, ...]]] = {
    "mass": ("kg", "g", 1000, (650, 4950), 5, ("parcels", "bags of rice", "watermelons")),
    "length": ("m", "cm", 100, (60, 480), 1, ("ribbons", "planks", "ropes")),
    "volume": ("l", "ml", 1000, (450, 2950), 5, ("bottles", "jugs", "containers")),
}
COUNT_WORDS = {3: "Three", 4: "Four", 5: "Five"}


def mixed_text(amount: int, kind: str) -> str:
    """``2450`` g -> ``2 kg 450 g``; under one big unit: ``980 g``; ``ℓ`` / ``mℓ`` as printed."""
    big, small, per = AVG_KINDS[kind][:3]
    a, b = divmod(amount, per)
    big, small = printed_unit(big), printed_unit(small)
    return f"{a} {big} {b} {small}" if a else f"{b} {small}"


def _listing(texts: list[str]) -> str:
    return ", ".join(texts[:-1]) + " and " + texts[-1]


class AverageMixedSolver:
    """``amounts`` — each item in the small unit (g, cm, ml), printed in mixed units; their
    total is a multiple of the number of items, so the average is a whole number of the small
    unit. ``kind`` mass, length or volume; ``item`` the items' noun (cosmetic)."""

    ITEM_POOL = sorted({i for k in AVG_KINDS.values() for i in k[5]})

    def sample(self, schema: dict, rng: random.Random) -> dict:
        kind = rng.choice(sorted(AVG_KINDS))
        _, _, per, (lo, hi), step, items = AVG_KINDS[kind]
        n = rng.choice([3, 4, 4, 5])
        while True:
            amounts = [step * rng.randint(lo // step, hi // step) for _ in range(n)]
            amounts[-1] -= sum(amounts) % (n * step)  # the total a multiple of n (and of step)
            params = {"item": rng.choice(items), "kind": kind, "amounts": amounts}
            if self._ok(params) and len(self.distractors(params, {})) >= 3:
                return params

    def _ok(self, params: dict) -> bool:
        kind, amounts = params["kind"], params["amounts"]
        if kind not in AVG_KINDS:
            return False
        _, _, per, (lo, hi), _, _ = AVG_KINDS[kind]
        return (
            len(amounts) in COUNT_WORDS
            and all(lo <= a <= hi for a in amounts)
            and sum(amounts) % len(amounts) == 0
            # mixed units: every amount has a part in the small unit, most have a big part
            and all(a % per for a in amounts)
            and sum(a >= per for a in amounts) >= len(amounts) - 1
            and len(set(amounts)) == len(amounts)
            and self.cosmetic_problem(params) is None
        )

    def cosmetic_problem(self, params: dict) -> str | None:
        """Why a swapped item does not suit the measure ("ribbons" weighing 2 kg), or None."""
        items = AVG_KINDS.get(params["kind"], ("",) * 6)[5]
        if params["item"] in items:
            return None
        return f"Choose one of: {', '.join(items)}."

    def solve(self, params: dict) -> dict:
        kind, amounts = params["kind"], params["amounts"]
        big, small, per = AVG_KINDS[kind][:3]
        n, total = len(amounts), sum(amounts)
        avg = total // n
        sm = printed_unit(small)
        listing = _listing([mixed_text(a, kind) for a in amounts])
        item, count = params["item"], COUNT_WORDS[n]
        if kind == "mass":
            text = f"{count} {item} weigh {listing}. Find their average mass in g."
        elif kind == "length":
            text = f"{count} {item} are {listing} long. Find their average length in cm."
        else:
            text = (
                f"{count} {item} hold {listing} of water. Find the average volume of water in "
                f"them, in {sm}."
            )
        converted = [f"{mixed_text(a, kind)} = {a} {sm}" for a in amounts if a >= per]
        return {
            "answer": {"type": "integer", "value": avg, "unit": small},
            "intermediates": {
                "question_text": text,
                "step1": f"1 {printed_unit(big)} = {per} {sm}: " + "; ".join(converted) + ".",
                "step2": f"Total = {' + '.join(f'{a} {sm}' for a in amounts)} "
                f"= {numeral(total)} {sm}.",
                "expr2": "+".join(str(a) for a in amounts),
                "step3": f"Average = {numeral(total)} {sm} ÷ {n} = {avg} {sm}.",
                "expr3": f"{total}/{n}",
            },
        }

    @spread_sides
    def distractors(self, params: dict, solution: dict) -> list[tuple[int | Fraction, str]]:
        """Slips, best first: divided by one item too many or too few, 1 kg taken as 100 g
        (1 m as 1000 cm), the small parts only, not divided (a total under 10 000)."""
        kind, amounts = params["kind"], params["amounts"]
        big, small, per = AVG_KINDS[kind][:3]
        n, total = len(amounts), sum(amounts)
        wrong_per = 1000 if per == 100 else 100
        b, s = printed_unit(big), printed_unit(small)
        slipped = sum(a // per * wrong_per + a % per for a in amounts)
        out: list[tuple[Fraction, str]] = [
            (Fraction(total, n - 1), f"divided by {n - 1} instead of {n}"),
            (Fraction(total, n + 1), f"divided by {n + 1} instead of {n}"),
            (Fraction(slipped, n), f"took 1 {b} as {wrong_per} {s}"),
            (Fraction(sum(a % per for a in amounts), n), f"added only the {s} parts"),
        ]
        if total < 10000:
            out.append((Fraction(total), "gave the total, not the average"))
        return list(_dedupe([(v, w) for v, w in out if v < 10000], Fraction(total, n)))

    def validate(self, params: dict, solution: dict) -> dict:
        amounts = params["amounts"]
        a = solution["answer"]
        checks = {
            "params_in_range": self._ok(params),
            "a_whole_number": a["type"] == "integer" and a["unit"] == AVG_KINDS[params["kind"]][1],
            # the average times the number of items gives back the total
            "answer_verified": a["value"] * len(amounts) == sum(amounts),
        }
        return {"ok": all(checks.values()), "checks": checks}


# ------------------------------------------------------------------ whole_numbers_large

# context -> (form, story with {c} {a} {b}, step 1, step 2, range of c)
#   less_less: c - a - b (step 1 adds a and b); less_more: c - a + b
LARGE_CONTEXTS: dict[str, tuple[str, str, str, str, tuple[int, int]]] = {
    "stadium": (
        "less_less",
        "A stadium has {c} seats for a match. {a} tickets were sold on Friday and {b} tickets "
        "on Saturday. How many tickets were not sold?",
        "Tickets sold = {a} + {b} = {s}.",
        "Tickets not sold = {c} − {s} = {ans}.",
        (10000, 28000),
    ),
    "fun_run": (
        "less_less",
        "{c} runners took part in a fun run. {a} of them were adults and {b} were boys. "
        "How many girls took part?",
        "Adults and boys = {a} + {b} = {s}.",
        "Girls = {c} − {s} = {ans}.",
        (10000, 28000),
    ),
    "library": (
        "less_more",
        "A library had {c} books. It gave away {a} old books and then bought {b} new books. "
        "How many books did it have then?",
        "Books left after giving away = {c} − {a} = {s}.",
        "Books then = {s} + {b} = {ans}.",
        (4000, 9999),
    ),
    "eggs": (
        "less_more",
        "A farm had {c} eggs. It sold {a} eggs and then collected {b} more eggs. How many eggs "
        "did the farm have then?",
        "Eggs left after selling = {c} − {a} = {s}.",
        "Eggs then = {s} + {b} = {ans}.",
        (4000, 9999),
    ),
}
LARGE_MAX = 9999  # the answer and every option print without a space


def no_borrow(x: int, y: int) -> int:
    """``x − y`` worked column by column taking the smaller digit from the larger each time
    (no regrouping): 12450 − 8975 -> 16525 ... the classic slip."""
    out, place = 0, 1
    while x or y:
        dx, dy = x % 10, y % 10
        out += abs(dx - dy) * place
        x, y, place = x // 10, y // 10, place * 10
    return out


def _regroups(x: int, y: int) -> bool:
    """Subtracting ``y`` from ``x`` needs regrouping in some column."""
    while y:
        if x % 10 < y % 10:
            return True
        x, y = x // 10, y // 10
    return False


def _large(params: dict) -> tuple[int, int]:
    """(the intermediate, the answer)."""
    c, a, b = params["c"], params["a"], params["b"]
    if LARGE_CONTEXTS[params["context"]][0] == "less_less":
        return a + b, c - a - b
    return c - a, c - a + b


class WholeNumbersLargeSolver:
    """``c`` — the 4- or 5-digit starting number; ``a`` and ``b`` — 4-digit numbers taken away
    (and, in a ``less_more`` story, ``b`` added back); the answer is a 4-digit number."""

    def sample(self, schema: dict, rng: random.Random) -> dict:
        context = rng.choice(sorted(LARGE_CONTEXTS))
        form, _, _, _, (lo, hi) = LARGE_CONTEXTS[context]
        while True:
            if form == "less_less":  # what is left, then the start: 5 digits
                a, b = rng.randint(1000, 9999), rng.randint(1000, 9999)
                c = a + b + rng.randint(1000, LARGE_MAX)
            else:
                c = rng.randint(lo, hi)
                a = rng.randint(1000, c - 1000)
                b = rng.randint(1000, 9999)
            params = {"context": context, "c": c, "a": a, "b": b}
            if self._ok(params) and len(self.distractors(params, {})) >= 3:
                return params

    @staticmethod
    def _ok(params: dict) -> bool:
        if params["context"] not in LARGE_CONTEXTS:
            return False
        form, _, _, _, (lo, hi) = LARGE_CONTEXTS[params["context"]]
        c, a, b = params["c"], params["a"], params["b"]
        mid, ans = _large(params)
        last = (c, mid) if form == "less_less" else (c, a)
        return (
            lo <= c <= hi
            and 1000 <= a <= 9999
            and 1000 <= b <= 9999
            and 1000 <= ans <= LARGE_MAX
            and mid > 0
            and len({c, a, b}) == 3
            and _regroups(*last)  # the subtraction makes the pupil regroup
        )

    def solve(self, params: dict) -> dict:
        _, story, s1, s2, _ = LARGE_CONTEXTS[params["context"]]
        c, a, b = params["c"], params["a"], params["b"]
        mid, ans = _large(params)
        nums = {"c": numeral(c), "a": numeral(a), "b": numeral(b), "s": numeral(mid)}
        less_less = LARGE_CONTEXTS[params["context"]][0] == "less_less"
        return {
            "answer": {"type": "integer", "value": ans, "unit": ""},
            "intermediates": {
                "question_text": story.format(**nums),
                "step1": s1.format(**nums, ans=numeral(ans)),
                "expr1": f"{a}+{b}" if less_less else f"{c}-{a}",
                "step2": s2.format(**nums, ans=numeral(ans)),
                "expr2": f"{c}-{mid}" if less_less else f"{mid}+{b}",
            },
        }

    @spread_sides
    def distractors(self, params: dict, solution: dict) -> list[tuple[int | Fraction, str]]:
        """Slips, best first: one step left out, the wrong operation, no regrouping. Only
        numbers under 10 000, which print as the answer does (no space)."""
        c, a, b = params["c"], params["a"], params["b"]
        mid, ans = _large(params)
        if LARGE_CONTEXTS[params["context"]][0] == "less_less":
            out = [
                (c - a, "took away only the first number"),
                (c - b, "took away only the second number"),
                (c - a + b, "added the second number instead of taking it away"),
                (no_borrow(c, mid), "took the smaller digit from the larger in each column"),
            ]
        else:
            out = [
                (c - a - b, "took away the second number too"),
                (c - a, "left out the second number"),
                (no_borrow(c, a) + b, "took the smaller digit from the larger in each column"),
                (c + a - b, "added the first number and took away the second"),
            ]
        kept = [(Fraction(v), w) for v, w in out if 0 < v <= LARGE_MAX]
        return list(_dedupe(kept, Fraction(ans)))

    def validate(self, params: dict, solution: dict) -> dict:
        c, a, b = params["c"], params["a"], params["b"]
        ans = solution["answer"]["value"]
        less_less = LARGE_CONTEXTS[params["context"]][0] == "less_less"
        checks = {
            "params_in_range": self._ok(params),
            # added back: what is left and what was taken away make the start again
            "answer_verified": (ans + a + b == c) if less_less else (ans + a - b == c),
        }
        return {"ok": all(checks.values()), "checks": checks}


register("decimals_rounding", DecimalsRoundingSolver())
register("percentage_nearest", PercentageNearestSolver())
register("speed_1dp", Speed1dpSolver())
register("average_mixed", AverageMixedSolver())
register("whole_numbers_large", WholeNumbersLargeSolver())

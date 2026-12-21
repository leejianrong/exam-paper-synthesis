"""Solvers for four 1-mark Fractions blueprints for Booklet A and Booklet B (EXA-220).

* ``fractions_of_set``    (P5) — "There are 36 marbles in a bag. 5/9 of them are red. How many
  red marbles are there?" (a fraction of a set).
* ``fractions_equivalent`` (P5) — the missing number in an equivalent fraction (3/4 = ?/20,
  3/4 = 15/?) or in a mixed number written as an improper fraction (2 3/4 = ?/4).
* ``fractions_compute``   (P5) — one operation on two proper fractions: add or subtract with
  related denominators (one a multiple of the other), or multiply.
* ``fractions_divide``    (P6) — a proper fraction divided by a whole number, or by a bigger
  proper fraction.

None is on a difficulty ladder: each is one recall-and-apply step worth 1 mark. Every answer
is whole or a proper fraction (in lowest terms), so the multiple-choice copy prints the same
form as the key. Exact by construction: everything runs on ``Fraction``.

Each has a ``distractors`` hook (EXA-122) naming the slips pupils make.
"""

from __future__ import annotations

import random
from fractions import Fraction
from math import gcd

from ..base import spread_sides
from ..registry import register


def tex(n: int, d: int, whole: int = 0) -> str:
    """A fraction (or a mixed number) as inline KaTeX."""
    w = str(whole) if whole else ""
    return rf"\({w}\frac{{{n}}}{{{d}}}\)"


def slash(f: Fraction) -> str:
    return f"{f.numerator}/{f.denominator}"


def _frac_answer(f: Fraction) -> dict:
    return {"type": "fraction", "numerator": f.numerator, "denominator": f.denominator}


def _proper(n: int, d: int) -> bool:
    return 0 < n < d and gcd(n, d) == 1


# --------------------------------------------------------------------------- of a set

# context: (sentence with {whole} and {frac}, question)
SET_CONTEXTS = {
    "marbles": (
        "There are {whole} marbles in a bag. {frac} of them are red.",
        "How many red marbles are there?",
    ),
    "pupils": (
        "There are {whole} pupils in a hall. {frac} of them are girls.",
        "How many girls are there?",
    ),
    "stamps": (
        "A stamp album has {whole} stamps. {frac} of them are local stamps.",
        "How many local stamps are there?",
    ),
    "apples": (
        "A box holds {whole} apples. {frac} of the apples are green.",
        "How many green apples are there?",
    ),
    "beads": (
        "A necklace has {whole} beads. {frac} of the beads are blue.",
        "How many blue beads are there?",
    ),
}
SET_DENOMS = (3, 4, 5, 6, 7, 8, 9, 10, 12)
SET_MAX_WHOLE = 120


class FractionsOfSetSolver:
    """``context``; ``numerator`` / ``denominator`` — a proper fraction in lowest terms with a
    numerator of 2 or more (a unit fraction is only a division); ``whole`` — a multiple of the
    denominator, so the part is whole."""

    def sample(self, schema: dict, rng: random.Random) -> dict:
        while True:
            d = rng.choice(SET_DENOMS)
            n = rng.choice([k for k in range(2, d) if gcd(k, d) == 1])
            whole = d * rng.randint(3, 12)
            params = {
                "context": rng.choice(sorted(SET_CONTEXTS)),
                "whole": whole,
                "numerator": n,
                "denominator": d,
            }
            if self._ok(params):
                return params

    @staticmethod
    def _ok(params: dict) -> bool:
        n, d, whole = params["numerator"], params["denominator"], params["whole"]
        return _proper(n, d) and n >= 2 and whole % d == 0 and 3 * d <= whole <= SET_MAX_WHOLE

    def solve(self, params: dict) -> dict:
        n, d, whole = params["numerator"], params["denominator"], params["whole"]
        sentence, question = SET_CONTEXTS[params["context"]]
        unit = whole // d
        ans = unit * n
        return {
            "answer": {"type": "integer", "value": ans, "unit": ""},
            "intermediates": {
                "question_text": sentence.format(whole=whole, frac=tex(n, d)) + " " + question,
                "step1": f"1/{d} of {whole} = {whole} ÷ {d} = {unit}.",
                "step2": f"{n}/{d} of {whole} = {n} × {unit} = {ans}.",
            },
        }

    @spread_sides
    def distractors(self, params: dict, solution: dict) -> list[tuple[int | Fraction, str]]:
        n, d, whole = params["numerator"], params["denominator"], params["whole"]
        unit = whole // d
        return [
            (whole - unit * n, "found the ones that are not, not the ones asked for"),
            (unit, f"found 1/{d} of the set only"),
            (whole, "gave the whole set"),
            *([(whole // n, "divided by the numerator")] if whole % n == 0 else []),
            (unit * (n + 1), "took one part too many"),
            (unit * (n - 1), "took one part too few"),
            (whole - unit, f"took away 1/{d} of the set"),
        ]

    def validate(self, params: dict, solution: dict) -> dict:
        n, d, whole = params["numerator"], params["denominator"], params["whole"]
        ans = solution["answer"]["value"]
        checks = {
            "params_in_range": self._ok(params),
            # the part over the whole is the fraction (cross-multiplied, not the working's way)
            "answer_verified": ans * d == whole * n,
        }
        return {"ok": all(checks.values()), "checks": checks}


# --------------------------------------------------------------------------- equivalent

EQUIV_TEMPLATES = ("numerator", "denominator", "mixed")


class FractionsEquivalentSolver:
    """``template``: ``numerator`` (n/d = ?/kd), ``denominator`` (n/d = kn/?) or ``mixed``
    (w n/d = ?/d); ``numerator`` / ``denominator`` — a proper fraction in lowest terms; ``k``
    — the multiplier (2 to 9; 1 for ``mixed``); ``whole`` — the whole number of a mixed number
    (0 otherwise)."""

    def sample(self, schema: dict, rng: random.Random) -> dict:
        template = rng.choice(EQUIV_TEMPLATES)
        while True:
            d = rng.randint(3, 12)
            n = rng.choice([k for k in range(1, d) if gcd(k, d) == 1])
            if template == "mixed":
                params = {
                    "template": template,
                    "numerator": n,
                    "denominator": d,
                    "k": 1,
                    "whole": rng.randint(1, 9),
                }
            else:
                params = {
                    "template": template,
                    "numerator": n,
                    "denominator": d,
                    "k": rng.randint(2, 9),
                    "whole": 0,
                }
            if self._ok(params) and len(self._slips(params)) >= 2:
                return params

    @staticmethod
    def _ok(params: dict) -> bool:
        n, d, k, w = params["numerator"], params["denominator"], params["k"], params["whole"]
        if not _proper(n, d):
            return False
        if params["template"] == "mixed":
            return k == 1 and 1 <= w <= 9
        # the known number on the right stays under 100
        return w == 0 and 2 <= k <= 9 and n * k >= 2 and d * k < 100

    @staticmethod
    def _equation(params: dict) -> str:
        n, d, k, w = params["numerator"], params["denominator"], params["k"], params["whole"]
        if params["template"] == "numerator":
            return rf"\(\frac{{{n}}}{{{d}}} = \frac{{?}}{{{d * k}}}\)"
        if params["template"] == "denominator":
            return rf"\(\frac{{{n}}}{{{d}}} = \frac{{{n * k}}}{{?}}\)"
        return rf"\({w}\frac{{{n}}}{{{d}}} = \frac{{?}}{{{d}}}\)"

    @staticmethod
    def _answer(params: dict) -> int:
        n, d, k, w = params["numerator"], params["denominator"], params["k"], params["whole"]
        return {"numerator": n * k, "denominator": d * k, "mixed": w * d + n}[params["template"]]

    def _slips(self, params: dict) -> list[tuple[int | Fraction, str]]:
        n, d, k, w = params["numerator"], params["denominator"], params["k"], params["whole"]
        ans = self._answer(params)
        if params["template"] == "numerator":
            out: list[tuple[int | Fraction, str]] = [
                (n + d * k - d, "added the same number to the top and the bottom"),
                (k, "gave the number the denominator was multiplied by"),
                (d * k - n * k, "gave the parts left, not the parts taken"),
                (n * (k + 1), "multiplied the numerator by one too many"),
            ]
        elif params["template"] == "denominator":
            out = [
                (d + n * k - n, "added the same number to the top and the bottom"),
                (k, "gave the number the numerator was multiplied by"),
                (d * k - n * k, "gave the parts left, not the whole"),
                (d * (k + 1), "multiplied the denominator by one too many"),
            ]
        else:
            out = [
                (
                    w * d,
                    "multiplied the whole number by the denominator but left out the numerator",
                ),
                (w + n, "added the whole number to the numerator"),
                (
                    w * n + d,
                    "multiplied the whole number by the numerator, then added the denominator",
                ),
                (w * d - n, "subtracted the numerator instead of adding it"),
            ]
        return [(v, why) for v, why in out if v != ans and v > 0]

    def solve(self, params: dict) -> dict:
        n, d, k, w = params["numerator"], params["denominator"], params["k"], params["whole"]
        ans = self._answer(params)
        if params["template"] == "numerator":
            steps = (
                f"The denominator {d} is multiplied by {k} to make {d * k}.",
                f"Multiply the numerator by {k} too: {n} × {k} = {ans}.",
            )
        elif params["template"] == "denominator":
            steps = (
                f"The numerator {n} is multiplied by {k} to make {n * k}.",
                f"Multiply the denominator by {k} too: {d} × {k} = {ans}.",
            )
        else:
            steps = (
                f"{w} wholes = {w} × {d} = {w * d} {_nths(d)}.",
                f"{w * d} + {n} = {ans}, so {w} {n}/{d} = {ans}/{d}.",
            )
        return {
            "answer": {"type": "integer", "value": ans, "unit": ""},
            "intermediates": {
                "question_text": f"What is the missing number? {self._equation(params)}",
                "step1": steps[0],
                "step2": steps[1],
            },
        }

    @spread_sides
    def distractors(self, params: dict, solution: dict) -> list[tuple[int | Fraction, str]]:
        return self._slips(params)

    def validate(self, params: dict, solution: dict) -> dict:
        n, d, k, w = params["numerator"], params["denominator"], params["k"], params["whole"]
        ans = solution["answer"]["value"]
        left = Fraction(w * d + n, d)
        right = {
            "numerator": Fraction(ans, d * k),
            "denominator": Fraction(n * k, ans) if ans else None,
            "mixed": Fraction(ans, d),
        }[params["template"]]
        checks = {"params_in_range": self._ok(params), "answer_verified": left == right}
        return {"ok": all(checks.values()), "checks": checks}


_NTHS = {
    2: "halves",
    3: "thirds",
    4: "quarters",
    5: "fifths",
    6: "sixths",
    7: "sevenths",
    8: "eighths",
    9: "ninths",
    10: "tenths",
    11: "elevenths",
    12: "twelfths",
}


def _nths(d: int) -> str:
    return _NTHS[d]


# --------------------------------------------------------------------------- compute

COMPUTE_OPS = ("add", "subtract", "multiply")
_SIGN = {"add": "+", "subtract": "−", "multiply": "×", "divide": "÷"}


def _value(op: str, a: Fraction, b: Fraction) -> Fraction:
    return {"add": a + b, "subtract": a - b, "multiply": a * b, "divide": a / b}[op]


def _pair(params: dict) -> tuple[Fraction, Fraction]:
    (n1, d1), (n2, d2) = params["first"], params["second"]
    return Fraction(n1, d1), Fraction(n2, d2)


_TEX_SIGN = {"add": "+", "subtract": "-", "multiply": r"\times", "divide": r"\div"}


def _expression(params: dict) -> str:
    (n1, d1), (n2, d2) = params["first"], params["second"]
    sign = _TEX_SIGN[params["op"]]
    right = str(n2) if d2 == 1 else rf"\frac{{{n2}}}{{{d2}}}"
    return rf"\(\frac{{{n1}}}{{{d1}}} {sign} {right}\)"


def _naive(n1: int, d1: int, n2: int, d2: int, op: str) -> Fraction | None:
    """Numerators and denominators combined separately ("added the tops and the bottoms")."""
    if op == "add":
        return Fraction(n1 + n2, d1 + d2)
    if op == "subtract" and n1 > n2 and d1 > d2:
        return Fraction(n1 - n2, d1 - d2)
    return None


class FractionsComputeSolver:
    """``op`` — add, subtract or multiply; ``first`` / ``second`` — proper fractions in lowest
    terms as ``[numerator, denominator]``. For add and subtract one denominator is a multiple
    of the other (the related denominators of P5) and the answer is a proper fraction; for
    multiply it always is."""

    def sample(self, schema: dict, rng: random.Random) -> dict:
        op = rng.choice(COMPUTE_OPS)
        while True:
            if op == "multiply":
                d1, d2 = rng.randint(2, 9), rng.randint(2, 9)
            else:
                small = rng.randint(2, 6)
                big = small * rng.randint(2, 4)
                d1, d2 = (small, big) if rng.random() < 0.5 else (big, small)
            n1 = rng.choice([k for k in range(1, d1) if gcd(k, d1) == 1])
            n2 = rng.choice([k for k in range(1, d2) if gcd(k, d2) == 1])
            params = {"op": op, "first": [n1, d1], "second": [n2, d2]}
            if self._ok(params) and len(self._slips(params)) >= 2:
                return params

    @staticmethod
    def _ok(params: dict) -> bool:
        (n1, d1), (n2, d2) = params["first"], params["second"]
        if not (_proper(n1, d1) and _proper(n2, d2)):
            return False
        ans = _value(params["op"], *_pair(params))
        if params["op"] == "multiply":
            return d1 <= 9 and d2 <= 9 and ans.denominator > 1
        related = d1 != d2 and (d1 % d2 == 0 or d2 % d1 == 0) and max(d1, d2) <= 24
        return related and 0 < ans < 1

    def _slips(self, params: dict) -> list[tuple[int | Fraction, str]]:
        (n1, d1), (n2, d2) = params["first"], params["second"]
        a, b = _pair(params)
        op = params["op"]
        ans = _value(op, a, b)
        big = max(d1, d2)
        out: list[tuple[int | Fraction, str]] = []
        if op in ("add", "subtract"):
            naive = _naive(n1, d1, n2, d2, op)
            if naive is not None:
                verb = "added" if op == "add" else "subtracted"
                out.append((naive, f"{verb} the numerators and the denominators"))
            # kept the numerators as they were over the bigger denominator
            kept = Fraction(n1 + n2, big) if op == "add" else Fraction(n1 - n2, big)
            out.append((kept, "did not change the numerator when changing the denominator"))
            other = a - b if op == "add" else a + b
            out.append((other, "subtracted instead of adding" if op == "add" else "added instead"))
        else:
            out.append((a / b, "divided instead of multiplying"))
            out.append((Fraction(n1 * n2, d1 + d2), "added the denominators"))
            out.append((a + b, "added instead of multiplying"))
            out.append((Fraction(n1 + n2, d1 * d2), "added the numerators"))
        return [(v, why) for v, why in out if 0 < v < 1 and v != ans]

    def solve(self, params: dict) -> dict:
        a, b = _pair(params)
        op = params["op"]
        ans = _value(op, a, b)
        (n1, d1), (n2, d2) = params["first"], params["second"]
        if op == "multiply":
            step1 = (
                f"Multiply the numerators and the denominators: "
                f"{n1} × {n2} = {n1 * n2} and {d1} × {d2} = {d1 * d2}."
            )
            raw = Fraction(n1 * n2, d1 * d2)
            raw_text = f"{n1 * n2}/{d1 * d2}"
        else:
            big = max(d1, d2)
            m1, m2 = n1 * big // d1, n2 * big // d2
            small = a if d1 < big else b  # the one to rewrite over the bigger denominator
            m = m1 if small is a else m2
            step1 = f"Use the common denominator {big}: {slash(small)} = {m}/{big}."
            total = m1 + m2 if op == "add" else m1 - m2
            raw, raw_text = Fraction(total, big), f"{total}/{big}"
        simplest = "" if raw_text == slash(ans) else f" = {slash(ans)}"
        step2 = f"{slash(a)} {_SIGN[op]} {slash(b)} = {raw_text}{simplest}."
        assert raw == ans
        return {
            "answer": _frac_answer(ans),
            "intermediates": {
                "question_text": f"Find the value of {_expression(params)}.",
                "step1": step1,
                "step2": step2,
            },
        }

    @spread_sides
    def distractors(self, params: dict, solution: dict) -> list[tuple[int | Fraction, str]]:
        return self._slips(params)

    def validate(self, params: dict, solution: dict) -> dict:
        a, b = _pair(params)
        s = solution["answer"]
        ans = Fraction(s["numerator"], s["denominator"])
        op = params["op"]
        # undo the operation, rather than redo it
        back = {"add": ans - b, "subtract": ans + b, "multiply": ans / b}[op]
        checks = {
            "params_in_range": self._ok(params),
            "lowest_terms": gcd(s["numerator"], s["denominator"]) == 1,
            "answer_verified": back == a,
        }
        return {"ok": all(checks.values()), "checks": checks}


# --------------------------------------------------------------------------- divide (P6)

DIVIDE_KINDS = ("by_whole", "by_fraction")


class FractionsDivideSolver:
    """``kind``: ``by_whole`` (n/d ÷ k) or ``by_fraction`` (n/d ÷ a bigger proper fraction);
    ``first`` — the proper fraction divided; ``second`` — ``[k, 1]`` for a whole number,
    else a proper fraction in lowest terms. The answer is a proper fraction."""

    def sample(self, schema: dict, rng: random.Random) -> dict:
        kind = rng.choice(DIVIDE_KINDS)
        while True:
            d1 = rng.randint(2, 9)
            n1 = rng.choice([k for k in range(1, d1) if gcd(k, d1) == 1])
            if kind == "by_whole":
                second = [rng.randint(2, 9), 1]
            else:
                d2 = rng.randint(2, 9)
                second = [rng.choice([k for k in range(1, d2) if gcd(k, d2) == 1]), d2]
            params = {"kind": kind, "first": [n1, d1], "second": second}
            if self._ok(params) and len(self._slips(params)) >= 2:
                return params

    @staticmethod
    def _ok(params: dict) -> bool:
        (n1, d1), (n2, d2) = params["first"], params["second"]
        if not _proper(n1, d1):
            return False
        if params["kind"] == "by_whole":
            return d2 == 1 and 2 <= n2 <= 9 and d1 * n2 <= 81
        a, b = _pair(params)
        ans = a / b
        return _proper(n2, d2) and d2 <= 9 and a < b and ans.denominator > 1

    def _slips(self, params: dict) -> list[tuple[int | Fraction, str]]:
        (n1, d1), (n2, _) = params["first"], params["second"]
        a, b = _pair(params)
        ans = a / b
        if params["kind"] == "by_whole":
            out: list[tuple[int | Fraction, str]] = [
                (a * b, "multiplied instead of dividing"),
                (b / a, "divided the wrong way round"),
                (a / (b * b), "divided by the whole number twice"),
                (Fraction(n1, d1 + n2), "added the whole number to the denominator"),
            ]
            if n1 > 1:
                out.append((Fraction(1, d1 * n2), "left out the numerator"))
        else:
            out = [
                (a * b, "multiplied instead of dividing"),
                (b / a, "divided the wrong way round"),
                (b - a, "subtracted the fractions"),
                (a + b, "added the fractions"),
            ]
        seen: set[Fraction] = set()
        keep: list[tuple[int | Fraction, str]] = []
        for v, why in out:
            v = Fraction(v)
            if v != ans and v > 0 and v not in seen:
                seen.add(v)
                keep.append((v, why))
        return keep

    def solve(self, params: dict) -> dict:
        (n1, d1), (n2, d2) = params["first"], params["second"]
        a, b = _pair(params)
        ans = a / b
        if params["kind"] == "by_whole":
            step1 = f"Dividing by {n2} is the same as multiplying by 1/{n2}."
            raw_text = f"{n1}/{d1 * n2}"
            step2 = f"{slash(a)} × 1/{n2} = {raw_text}"
        else:
            flip = str(d2) if n2 == 1 else f"{d2}/{n2}"
            step1 = f"Dividing by {slash(b)} is the same as multiplying by {flip}."
            raw_text = f"{n1 * d2}/{d1 * n2}"
            step2 = f"{slash(a)} × {flip} = {raw_text}"
        step2 += ("" if raw_text == slash(ans) else f" = {slash(ans)}") + "."
        return {
            "answer": _frac_answer(ans),
            "intermediates": {
                "question_text": f"Find the value of {_expression(params | {'op': 'divide'})}.",
                "step1": step1,
                "step2": step2,
            },
        }

    @spread_sides
    def distractors(self, params: dict, solution: dict) -> list[tuple[int | Fraction, str]]:
        return self._slips(params)

    def validate(self, params: dict, solution: dict) -> dict:
        a, b = _pair(params)
        s = solution["answer"]
        ans = Fraction(s["numerator"], s["denominator"])
        checks = {
            "params_in_range": self._ok(params),
            "lowest_terms": gcd(s["numerator"], s["denominator"]) == 1,
            "proper": 0 < ans < 1,
            "answer_verified": ans * b == a,  # multiply back
        }
        return {"ok": all(checks.values()), "checks": checks}


register("fractions_of_set", FractionsOfSetSolver())
register("fractions_equivalent", FractionsEquivalentSolver())
register("fractions_compute", FractionsComputeSolver())
register("fractions_divide", FractionsDivideSolver())

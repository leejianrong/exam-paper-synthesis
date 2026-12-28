"""Solver for ``fractions_remainder`` (EXA-228, worksheets W3): a fraction of the money, then a
fraction of what is left, as a 2-mark single-part question.

    "Siti had $360. Siti spent 1/3 of the money on a bag and 3/4 of the remaining money on a
     pair of shoes. How much money did Siti have left?"   2/3 of $360 = $240, 1/4 of $240 = $60.

Three asks (``ask``): the money left, the cost of the second purchase, or (the money left
given) the money at first. ``fractions_medium`` (the second amount, 3 marks) and the P6
multi-part ``fraction_remainder_structured`` ask the same problem, so the YAML declares them as
overlaps. The person's ``name`` is cosmetic (W1a); the purchases come from
``percentage_remainder``'s contexts. Exact by construction (ADR-0014): the money is a whole
multiple of both denominators, so every step is whole dollars.
"""

from __future__ import annotations

import random
from fractions import Fraction
from math import gcd

from ..base import spread_sides
from ..registry import register
from .fractions_one_mark import tex
from .percentage_remainder import CONTEXTS, _the
from .ratio_easy import NAME_POOL

ASKS = ("left", "second", "total")


def _frac(pair: list[int]) -> Fraction:
    return Fraction(pair[0], pair[1])


class FractionsRemainderSolver:
    """``first`` / ``then`` — proper fractions in lowest terms as ``[numerator, denominator]``
    (denominators 2 to 9): ``first`` of the money on the first purchase, ``then`` of the rest
    on the second; ``total`` — the money at first, a multiple of both denominators."""

    def sample(self, schema: dict, rng: random.Random) -> dict:
        ask = rng.choice(ASKS)
        while True:
            fracs = []
            for _ in range(2):
                d = rng.randint(2, 9)
                fracs.append([rng.choice([n for n in range(1, d) if gcd(n, d) == 1]), d])
            params = {
                "name": rng.choice(NAME_POOL),
                "context": rng.choice(sorted(CONTEXTS)),
                "ask": ask,
                "total": fracs[0][1] * fracs[1][1] * rng.randint(2, 20),
                "first": fracs[0],
                "then": fracs[1],
            }
            if self._ok(params):
                return params

    @staticmethod
    def _ok(params: dict) -> bool:
        (a, b), (c, d), total = params["first"], params["then"], params["total"]
        if not (0 < a < b <= 9 and 0 < c < d <= 9 and gcd(a, b) == gcd(c, d) == 1):
            return False
        rest = Fraction(total * (b - a), b)
        left = rest * (d - c) / d
        return (
            params["context"] in CONTEXTS
            and (a, b) != (c, d)
            and 40 <= total <= 1000
            and rest.denominator == 1
            and (rest * c / d).denominator == 1
            and left >= 4  # something worth asking about is left
        )

    def solve(self, params: dict) -> dict:
        name, total = params["name"], params["total"]
        (a, b), (c, d) = params["first"], params["then"]
        first, second = CONTEXTS[params["context"]]
        rest = total * (b - a) // b
        spent2 = rest * c // d
        left = rest - spent2
        story = (
            f"spent {tex(a, b)} of the money on {first} and {tex(c, d)} of the remaining "
            f"money on {second}."
        )
        if params["ask"] == "total":
            kept = Fraction(b - a, b) * Fraction(d - c, d)
            text = (
                f"{name} had some money. {name} {story} {name} had ${left} left. How much "
                f"money did {name} have at first?"
            )
            ans = total
            step1 = (
                f"Fraction left = {d - c}/{d} of {b - a}/{b} = {kept.numerator}/"
                f"{kept.denominator} of the money."
            )
            n, den = kept.numerator, kept.denominator
            step2 = (
                f"1/{den} of the money = ${left}, so the money at first = {den} × ${left} "
                f"= ${total}."
                if n == 1
                else f"{n}/{den} of the money = ${left}, so 1/{den} of it = ${left} ÷ {n} = "
                f"${left // n} and the money at first = {den} × ${left // n} = ${total}."
            )
        else:
            step1 = (
                f"Money left after {_the(first)} = (1 − {a}/{b}) × ${total} = {b - a}/{b} × "
                f"${total} = ${rest}."
            )
            if params["ask"] == "left":
                ask = f"How much money did {name} have left?"
                ans = left
                step2 = f"Money left = {d - c}/{d} × ${rest} = ${left}."
            else:
                ask = f"How much did {_the(second)} cost?"
                ans = spent2
                step2 = f"Cost of {_the(second)} = {c}/{d} × ${rest} = ${spent2}."
            text = f"{name} had ${total}. {name} {story} {ask}"
        return {
            "answer": {"type": "quantity", "value": ans, "unit": "$"},
            "intermediates": {"question_text": text, "step1": step1, "step2": step2},
        }

    @spread_sides
    def distractors(self, params: dict, solution: dict) -> list[tuple[int | Fraction, str]]:
        """Common wrong answers (EXA-122), in $, best first."""
        total, f1, f2 = params["total"], _frac(params["first"]), _frac(params["then"])
        rest = total * (1 - f1)
        spent2 = rest * f2
        left = rest - spent2
        if params["ask"] == "left":
            return [
                (total * (1 - f1 - f2), "took both fractions of the whole money"),
                (rest, f"the money left after {_the(CONTEXTS[params['context']][0])} only"),
                (spent2, "the cost of the second purchase, not the money left"),
                (total * f1, "the cost of the first purchase"),
                (total * (1 - f2), "took the second fraction of the whole money only"),
            ]
        if params["ask"] == "second":
            return [
                (total * f2, "the second fraction of the whole money, not of the rest"),
                (left, "the money left, not the cost"),
                (total * f1, "the cost of the first purchase"),
                (rest, "the remaining money after the first purchase"),
                (total * f1 * f2, "the second fraction of the first purchase"),
            ]
        out: list[tuple[int | Fraction, str]] = [
            (left / (1 - f2), "worked back over the second purchase only"),
            (left / (1 - f1), "worked back over the first purchase only"),
            (left + total * f1, "added back the first purchase only"),
            (left / (1 - f2) / f1, "worked back with the fraction spent on the first purchase"),
            (left / f2 / (1 - f1), "worked back with the fraction spent on the second purchase"),
            (left * f1.denominator * f2.denominator, "multiplied by both denominators"),
        ]
        if f1 + f2 < 1:
            out.insert(1, (left / (1 - f1 - f2), "took both fractions of the whole money"))
        return out

    def validate(self, params: dict, solution: dict) -> dict:
        total, f1, f2 = params["total"], _frac(params["first"]), _frac(params["then"])
        left = total * (1 - f1) * (1 - f2)
        expected = {
            "left": left,
            "second": total * (1 - f1) * f2,
            "total": Fraction(total),
        }[params["ask"]]
        checks = {
            "params_in_range": self._ok(params),
            # the three amounts (first, second, left) add up to the money at first
            "adds_up": total * f1 + total * (1 - f1) * f2 + left == total,
            "answer_verified": Fraction(solution["answer"]["value"]) == expected,
        }
        return {"ok": all(checks.values()), "checks": checks}


register("fractions_remainder", FractionsRemainderSolver())

"""Solvers for three P5 Percentage blueprints (EXA-228, worksheets W3). The P5 syllabus asks
for a percentage of a quantity, one quantity as a percentage of another, and discount, GST and
annual interest:

* ``percentage_of``       (easy, 1 mark)   — x% of a quantity (pupils, grams, mℓ, ℓ, seats), or
  what percentage one quantity is of another. Whole-number answers.
* ``percentage_discount`` (medium, 2 marks) — the sale price after an x% discount, the
  discount as a percentage from the usual and the sale price, or a discount and then 9% GST
  on the sale price.
* ``percentage_interest`` (medium, 2 marks) — annual interest on a deposit for one year: the
  interest, the amount at the end of the year, or the rate from the amount.

Money is whole dollars in the question; an answer with cents is a 2-dp ``$`` amount. Exact by
construction (ADR-0014): every percentage of a printed amount is drawn to be whole (dollars,
or cents for GST and interest).
"""

from __future__ import annotations

import random
from fractions import Fraction

from ...units import printed_unit
from ..base import spread_sides
from ..registry import register
from ._format import money, money_answer
from .ratio_easy import NAME_POOL
from .tables import GST_PERCENT

Slip = tuple[int | Fraction, str]


def money_value(cents: int) -> dict:
    """A cents amount as a ``$`` answer: whole dollars as a quantity (``$45``, as the key
    writes it), else 2 dp (``$45.50``)."""
    if cents % 100 == 0:
        return {"type": "quantity", "value": cents // 100, "unit": "$"}
    return money_answer(cents)


def dollars(cents: int) -> str:
    """``$45`` or ``$45.50`` (the working)."""
    return f"${cents // 100}" if cents % 100 == 0 else money(cents)


# --------------------------------------------------------------------------- of

# context -> (unit, the whole as a sentence with {whole}, "of" sentence + question with {p},
# "what" sentence + question with {part}, the step that sizes the whole: (lo, hi, step))
OF_CONTEXTS = {
    "hall": (
        "",
        "There are {whole} pupils in a hall.",
        "{p}% of them are girls. How many girls are there?",
        "{part} of them are girls. What percentage of the pupils are girls?",
        (40, 600, 20),
    ),
    "flour": (
        "g",
        "A bag holds {whole} g of flour.",
        "{p}% of the flour is used to bake a cake. How many grams of flour are used?",
        "{part} g of the flour is used to bake a cake. What percentage of the flour is used?",
        (200, 2000, 100),
    ),
    "juice": (
        "ml",
        "A jug holds {whole} mℓ of orange juice.",
        "{p}% of the juice is poured into a glass. How much juice is poured into the glass?",
        "{part} mℓ of the juice is poured into a glass. What percentage of the juice is "
        "poured into the glass?",
        (200, 2000, 100),
    ),
    "tank": (
        "l",
        "A tank holds {whole} ℓ of water.",
        "{p}% of the water is used to water the plants. How much water is used?",
        "{part} ℓ of the water is used to water the plants. What percentage of the water is used?",
        (20, 500, 10),
    ),
    "seats": (
        "",
        "A theatre has {whole} seats.",
        "{p}% of the seats are taken. How many seats are taken?",
        "{part} of the seats are taken. What percentage of the seats are taken?",
        (100, 1000, 50),
    ),
}
OF_ASKS = ("of", "what")


class PercentageOfSolver:
    """``ask`` — ``of`` (``percent``% of ``whole``) or ``what`` (the part printed, the
    percentage asked); ``context``; ``whole``; ``percent`` — a multiple of 5 from 5 to 95, the
    part ``whole`` × ``percent`` ÷ 100 a whole number."""

    def sample(self, schema: dict, rng: random.Random) -> dict:
        ask = rng.choice(OF_ASKS)
        context = rng.choice(sorted(OF_CONTEXTS))
        lo, hi, step = OF_CONTEXTS[context][4]
        while True:
            params = {
                "ask": ask,
                "context": context,
                "whole": step * rng.randint(lo // step, hi // step),
                "percent": 5 * rng.randint(1, 19),
            }
            if self._ok(params) and len(self._slips(params)) >= 3:
                return params

    @staticmethod
    def _ok(params: dict) -> bool:
        if params["context"] not in OF_CONTEXTS:
            return False
        lo, hi, step = OF_CONTEXTS[params["context"]][4]
        whole, p = params["whole"], params["percent"]
        return (
            lo <= whole <= hi
            and whole % step == 0
            and p % 5 == 0
            and 5 <= p <= 95
            and p != 50  # a half is a fraction question
            and whole != 100  # p% of 100 is p: nothing to work out
            and whole * p % 100 == 0
        )

    def solve(self, params: dict) -> dict:
        unit, sentence, of_q, what_q, _ = OF_CONTEXTS[params["context"]]
        whole, p = params["whole"], params["percent"]
        part = whole * p // 100
        shown = printed_unit(unit)
        w = f"{whole} {shown}".strip()
        pt = f"{part} {shown}".strip()
        if params["ask"] == "of":
            text = f"{sentence.format(whole=whole)} {of_q.format(p=p)}"
            answer = {"type": "integer", "value": part, "unit": unit}
            one = Fraction(whole, 100)
            one_text = f"{str(one) if one.denominator == 1 else f'{float(one):g}'} {shown}"
            step1 = f"1% of {w} = {whole} ÷ 100 = {one_text.strip()}."
            step2 = f"{p}% of {w} = {p} × {one_text.strip()} = {pt}."
        else:
            text = f"{sentence.format(whole=whole)} {what_q.format(part=part)}"
            answer = {"type": "integer", "value": p, "unit": "%"}
            step1 = f"Fraction of the whole = {part} ÷ {whole}."
            step2 = f"Percentage = {part} ÷ {whole} × 100% = {p}%."
        return {
            "answer": answer,
            "intermediates": {"question_text": text, "step1": step1, "step2": step2},
        }

    def _slips(self, params: dict) -> list[Slip]:
        whole, p = params["whole"], params["percent"]
        part = whole * p // 100
        if params["ask"] == "of":
            out: list[Slip] = [
                (whole - part, f"found the other {100 - p}%"),
                (Fraction(whole * p, 10), "divided by 10 instead of 100"),
                (part + whole // 10, "took 10% too much"),
                (part - whole // 10, "took 10% too little"),
                (Fraction(whole, p), f"divided {whole} by {p}"),
                (whole + part, f"added {p}% to the whole"),
            ]
            return [(v, w) for v, w in out if v not in (whole, p)]
        out = [
            (100 - p, "found the percentage of the rest"),
            (part, "gave the number, not a percentage"),
            (Fraction(part * 10, whole), "multiplied by 10 instead of 100"),
            (p + 10, "10% too much"),
            (p - 10, "10% too little"),
        ]
        return [(v, w) for v, w in out if 0 < v < 100]

    @spread_sides
    def distractors(self, params: dict, solution: dict) -> list[Slip]:
        """Common wrong answers (EXA-122), best first."""
        return self._slips(params)

    def validate(self, params: dict, solution: dict) -> dict:
        whole, p = params["whole"], params["percent"]
        value = solution["answer"]["value"]
        # the part is that percentage of the whole (cross-multiplied)
        ok = value * 100 == whole * p if params["ask"] == "of" else value == p
        checks = {"params_in_range": self._ok(params), "answer_verified": ok}
        return {"ok": all(checks.values()), "checks": checks}


# --------------------------------------------------------------------------- discount

ITEMS = ("bag", "watch", "lamp", "bicycle", "sofa", "printer", "rice cooker", "table")
DISCOUNT_ASKS = ("sale", "percent", "gst")


class PercentageDiscountSolver:
    """``ask`` — ``sale`` (the sale price), ``percent`` (the discount as a percentage, from the
    usual and the sale price) or ``gst`` (the price after a discount and then 9% GST);
    ``item``; ``usual`` — the usual price in dollars; ``percent`` — the discount (5% to 50%,
    a multiple of 5), the sale price a whole number of dollars."""

    def sample(self, schema: dict, rng: random.Random) -> dict:
        ask = rng.choice(DISCOUNT_ASKS)
        while True:
            params = {
                "ask": ask,
                "item": rng.choice(ITEMS),
                "usual": rng.choice([5, 10, 20]) * rng.randint(3, 40),
                "percent": 5 * rng.randint(1, 10),
            }
            if self._ok(params):
                return params

    @staticmethod
    def _ok(params: dict) -> bool:
        usual, p = params["usual"], params["percent"]
        return (
            params["item"] in ITEMS
            and 20 <= usual <= 800
            and usual != 100  # p% of $100 is $p: nothing to work out
            and p % 5 == 0
            and 5 <= p <= 50
            and usual * p % 100 == 0
        )

    def solve(self, params: dict) -> dict:
        usual, p, item = params["usual"], params["percent"], params["item"]
        off = usual * p // 100
        sale = usual - off
        if params["ask"] == "sale":
            text = (
                f"The usual price of a {item} is ${usual}. During a sale, a discount of "
                f"{p}% is given. What is the sale price of the {item}?"
            )
            answer = {"type": "quantity", "value": sale, "unit": "$"}
            step1 = f"Discount = {p}% of ${usual} = {p} ÷ 100 × ${usual} = ${off}."
            step2 = f"Sale price = ${usual} − ${off} = ${sale}."
        elif params["ask"] == "percent":
            text = (
                f"The usual price of a {item} is ${usual}. During a sale, it is sold for "
                f"${sale}. What percentage discount is given?"
            )
            answer = {"type": "integer", "value": p, "unit": "%"}
            step1 = f"Discount = ${usual} − ${sale} = ${off}."
            step2 = f"Percentage discount = {off} ÷ {usual} × 100% = {p}%."
        else:
            cents = sale * (100 + GST_PERCENT)  # the sale price in dollars × 109 = cents
            text = (
                f"The usual price of a {item} is ${usual} before GST. During a sale, a "
                f"discount of {p}% is given. Then {GST_PERCENT}% GST is charged on the sale "
                f"price. How much must be paid for the {item}?"
            )
            answer = money_value(cents)
            step1 = f"Sale price = (100% − {p}%) × ${usual} = {100 - p}% × ${usual} = ${sale}."
            step2 = (
                f"Price with GST = {100 + GST_PERCENT}% × ${sale} = {100 + GST_PERCENT} ÷ 100 "
                f"× ${sale} = {dollars(cents)}."
            )
        return {
            "answer": answer,
            "intermediates": {"question_text": text, "step1": step1, "step2": step2},
        }

    @spread_sides
    def distractors(self, params: dict, solution: dict) -> list[Slip]:
        """Common wrong answers (EXA-122), best first: dollars, or a percentage."""
        usual, p = params["usual"], params["percent"]
        off = usual * p // 100
        sale = usual - off
        if params["ask"] == "sale":
            return [
                (off, "the discount, not the sale price"),
                (usual - p, f"took ${p} off, not {p}%"),
                (usual + off, "added the discount"),
                (usual - Fraction(usual * p, 10), "divided by 10 instead of 100"),
                (usual - 2 * off, "took the discount off twice"),
            ]
        if params["ask"] == "percent":
            out: list[Slip] = [
                (100 - p, "the sale price as a percentage of the usual price"),
                (Fraction(off * 100, sale), "divided the discount by the sale price"),
                (Fraction(off * 10, usual), "multiplied by 10 instead of 100"),
                (p + 5, "5% too much"),
                (p - 5, "5% too little"),
            ]
            if off < 100:
                out.insert(1, (off, "gave the discount in dollars, not a percentage"))
            return [(v, w) for v, w in out if 0 < v < 100 and v not in (usual, sale)]
        gst = Fraction(100 + GST_PERCENT, 100)
        return [
            (sale, "forgot to add GST"),
            (usual * gst, "charged GST on the usual price and forgot the discount"),
            (Fraction(usual * (100 - p + GST_PERCENT), 100), "took GST of the usual price"),
            (sale + GST_PERCENT, f"added ${GST_PERCENT}, not {GST_PERCENT}%"),
            (sale - Fraction(sale * GST_PERCENT, 100), "took GST off instead of adding it"),
            (usual * gst - off, "added GST before taking the discount off the usual price"),
        ]

    def validate(self, params: dict, solution: dict) -> dict:
        usual, p = params["usual"], params["percent"]
        a = solution["answer"]
        sale = Fraction(usual * (100 - p), 100)
        expected = {
            "sale": sale,
            "percent": Fraction(p),
            "gst": sale * Fraction(100 + GST_PERCENT, 100),
        }[params["ask"]]
        checks = {
            "params_in_range": self._ok(params),
            "whole_dollar_sale": sale.denominator == 1,
            "answer_verified": Fraction(str(a["value"])) == expected,
        }
        return {"ok": all(checks.values()), "checks": checks}


# --------------------------------------------------------------------------- interest

INTEREST_ASKS = ("interest", "amount", "rate")


class PercentageInterestSolver:
    """``ask`` — ``interest`` (for one year), ``amount`` (in the bank at the end of the year)
    or ``rate`` (from the amount); ``name``; ``deposit`` in dollars (a multiple of 50);
    ``rate`` — whole percent per year, 1% to 6%, the interest a whole number of cents."""

    def sample(self, schema: dict, rng: random.Random) -> dict:
        ask = rng.choice(INTEREST_ASKS)
        return {
            "ask": ask,
            "name": rng.choice(NAME_POOL),
            "deposit": 50 * rng.randint(4, 100),
            "rate": rng.randint(1, 6),
        }

    @staticmethod
    def _ok(params: dict) -> bool:
        d, r = params["deposit"], params["rate"]
        return d % 50 == 0 and 200 <= d <= 10000 and 1 <= r <= 6

    def solve(self, params: dict) -> dict:
        name, d, r = params["name"], params["deposit"], params["rate"]
        interest = d * r  # cents: r% of d dollars
        end = d * 100 + interest
        intro = f"{name} deposited ${d} in a bank."
        rate = f"The bank pays {r}% interest per year."
        if params["ask"] == "interest":
            text = f"{intro} {rate} How much interest will {name} receive at the end of 1 year?"
            answer = money_value(interest)
            step1 = f"Interest = {r}% of ${d} = {r} ÷ 100 × ${d} = {dollars(interest)}."
            step2 = f"{name} will receive {dollars(interest)} interest at the end of 1 year."
        elif params["ask"] == "amount":
            text = (
                f"{intro} {rate} How much money will {name} have in the bank at the end of 1 year?"
            )
            answer = money_value(end)
            step1 = f"Interest = {r}% of ${d} = {r} ÷ 100 × ${d} = {dollars(interest)}."
            step2 = f"Amount at the end of 1 year = ${d} + {dollars(interest)} = {dollars(end)}."
        else:
            text = (
                f"{intro} At the end of 1 year, {name} had {dollars(end)} in the bank. "
                "What was the interest rate per year?"
            )
            answer = {"type": "integer", "value": r, "unit": "%"}
            step1 = f"Interest = {dollars(end)} − ${d} = {dollars(interest)}."
            step2 = f"Interest rate = {dollars(interest)} ÷ ${d} × 100% = {r}% per year."
        return {
            "answer": answer,
            "intermediates": {"question_text": text, "step1": step1, "step2": step2},
        }

    @spread_sides
    def distractors(self, params: dict, solution: dict) -> list[Slip]:
        """Common wrong answers (EXA-122), best first: dollars, or a percentage."""
        d, r = params["deposit"], params["rate"]
        i = Fraction(d * r, 100)
        if params["ask"] == "interest":
            return [
                (d + i, "the amount at the end of the year, not the interest"),
                (Fraction(d * r, 10), "divided by 10 instead of 100"),
                (Fraction(d * (r + 1), 100), "took one percent too many"),
                (Fraction(d * (r - 1), 100), "took one percent too few"),
                (2 * i, "worked out the interest for 2 years"),
                (Fraction(d, 100), "found 1% only"),
            ]
        if params["ask"] == "amount":
            return [
                (i, "the interest only, not the amount in the bank"),
                (d - i, "took the interest away"),
                (d + Fraction(d * r, 10), "divided by 10 instead of 100"),
                (d + r, f"added ${r}, not {r}%"),
                (d + 2 * i, "added 2 years' interest"),
            ]
        out: list[Slip] = [
            (Fraction(r, 10), "multiplied by 10 instead of 100"),
            (r + 1, "one percent too much"),
            (r - 1, "one percent too little"),
            (r + 2, "two percent too much"),
            (r - 2, "two percent too little"),
            (r - 3, "three percent too little"),
        ]
        if i < 100 and i.denominator == 1:
            out.insert(0, (i, "gave the interest in dollars, not a percentage"))
        return [(v, w) for v, w in out if 0 < v < 100]

    def validate(self, params: dict, solution: dict) -> dict:
        d, r = params["deposit"], params["rate"]
        i = Fraction(d * r, 100)
        expected = {"interest": i, "amount": d + i, "rate": Fraction(r)}[params["ask"]]
        checks = {
            "params_in_range": self._ok(params),
            "answer_verified": Fraction(str(solution["answer"]["value"])) == expected,
        }
        return {"ok": all(checks.values()), "checks": checks}


register("percentage_of", PercentageOfSolver())
register("percentage_discount", PercentageDiscountSolver())
register("percentage_interest", PercentageInterestSolver())

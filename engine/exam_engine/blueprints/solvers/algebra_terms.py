"""Algebra answered in terms of a letter (EXA-197), P6, on no ladder.

Real PSLE papers ask for an algebraic expression about six times an exam set; the Algebra
ladder (``algebra.py``) only evaluates and solves. These four blueprints answer with the T5
``expression`` type (``an + b`` in one letter, built by :func:`expression.linear`):

* ``algebra_in_terms``     (1 mark)  — one person has ``n``; another has ``d`` more / fewer /
  ``d`` times as many (or is older, or has more money). How many does the other have?
* ``algebra_simplify``     (1 mark)  — simplify four terms, two in the letter: ``3y + 7 - y + 2``.
* ``algebra_terms_story``  (2 marks) — a two-step story: the cost of two kinds of items, the sum
  of consecutive numbers, a box after some are taken out and some put in, ages in some years.
* ``algebra_terms_figure`` (2 marks) — the perimeter or area of a rectangle, or the perimeter of
  an isosceles triangle, whose sides are given in terms of the letter (figure drawn, not to
  scale).

They sit on no ladder: the Algebra ladder's make-harder hops from evaluating to forming and
solving an equation, and an answer in terms of a letter is a different kind of answer, as the
1-mark Booklet A blueprints on no ladder are.

Every number is a whole number and the letter part of each answer is a whole number of at
least 1, so each converts to multiple choice (``mcq`` takes the hook's slips as options). Person
names are cosmetic (W1a): only the YAML template places them, so ``solve()`` never reads them.
"""

from __future__ import annotations

import random

from ...expression import linear, to_latex
from ..registry import register
from .algebra import ITEM_PAIRS, LETTERS, NAME_POOL, THINGS
from .geometry_area_common import _labels, _pt

Slip = tuple[dict, str]


def _m(latex: str) -> str:
    return rf"\({latex}\)"


def _result(worked: str, answer: dict, what: str) -> str:
    """The last step of a figure question: ``\\(2n + 2n + 10 = 4n + 10\\), so the perimeter is
    \\((4n + 10)\\) cm.``"""
    terms = answer["terms"]
    body = to_latex({**answer, "unit": ""})
    shown = f"({body})" if len(terms) > 1 else body
    unit = "cm²" if answer["unit"] == "cm^2" else "cm"
    return f"{_m(f'{worked} = {body}')}, so the {what} is {_m(shown)} {unit}."


def _plain(letter: str, a: int, b: int) -> str:
    """``an + b`` as LaTeX with no unit: ``2y + 9``, ``n - 5``, ``4k``."""
    return to_latex(linear(letter, a, b, ""))


def _term(coef: int, letter: str | None) -> str:
    """One term's magnitude: ``3y``, ``y`` (coefficient 1), ``7``."""
    if letter is None:
        return str(coef)
    return letter if coef == 1 else f"{coef}{letter}"


def _slips(letter: str, unit: str, pairs: list[tuple[int, int, str]]) -> list[Slip]:
    """``(letter part, number, why)`` triples as expression slips, those that form one."""
    return [(linear(letter, a, b, unit), why) for a, b, why in pairs if a or b]


# ------------------------------------------------------------------ algebra_in_terms

CONTEXTS = ["things", "age", "money"]
RELATIONS = ["more", "fewer", "times"]


def in_terms_answer(relation: str, d: int) -> tuple[int, int]:
    """``(letter part, number)`` of the other person's amount."""
    return {"more": (1, d), "fewer": (1, -d), "times": (d, 0)}[relation]


class AlgebraInTermsSolver:
    mcq_slips_per_part = True  # each one-part slip names only its own part's change (mcq)

    def sample(self, schema: dict, rng: random.Random) -> dict:
        relation = rng.choice(RELATIONS)
        d = rng.randint(2, 9) if relation == "times" else rng.randint(2, 20)
        return {
            "names": rng.sample(NAME_POOL, 2),
            "context": rng.choice(CONTEXTS),
            "thing": rng.choice(THINGS),
            "relation": relation,
            "letter": rng.choice(LETTERS),
            "d": d,
        }

    def solve(self, params: dict) -> dict:
        context, relation, x, d = (params[k] for k in ("context", "relation", "letter", "d"))
        thing = params["thing"]
        a, b = in_terms_answer(relation, d)
        unit = "$" if context == "money" else ""
        answer = linear(x, a, b, unit)
        times = "twice" if d == 2 else f"{d} times"
        if context == "things":
            s1 = f" has {_m(x)} {thing}. "
            s2 = {
                "more": f" has {d} more {thing} than ",
                "fewer": f" has {d} fewer {thing} than ",
                "times": f" has {times} as many {thing} as ",
            }[relation]
            s3, s4 = f". How many {thing} does ", " have?"
        elif context == "age":
            s1 = f" is {_m(x)} years old. "
            s2 = {
                "more": f" is {d} years older than ",
                "fewer": f" is {d} years younger than ",
                "times": f" is {times} as old as ",
            }[relation]
            s3, s4 = ". How old is ", "?"
        else:
            s1 = f" has ${_m(x)}. "
            s2 = {
                "more": f" has ${d} more than ",
                "fewer": f" has ${d} less than ",
                "times": f" has {times} as much money as ",
            }[relation]
            s3, s4 = ". How much money does ", " have?"
        s4 += f" Give your answer in terms of {_m(x)}."
        word = {"more": "more than", "fewer": "less than", "times": "times"}[relation]
        if relation == "times":
            step = rf"{d} times {_m(x)} is {_m(rf'{d} \times {x} = {d}{x}')}."
        else:
            step = f"{d} {word} {_m(x)} is {_m(_plain(x, a, b))}."
        return {
            "answer": answer,
            "intermediates": {"s1": s1, "s2": s2, "s3": s3, "s4": s4, "step1": step},
        }

    def distractors(self, params: dict, solution: dict) -> list[Slip]:
        """Forming-the-expression slips, best first."""
        relation, x, d = params["relation"], params["letter"], params["d"]
        unit = solution["answer"].get("unit") or ""
        pairs = {
            "more": [
                (1, -d, "subtracted instead of adding"),
                (2, d, "gave the total of both"),
                (1, 2 * d, f"added {d} twice"),
                (1, 0, f"left out the {d}"),
                (2, -d, f"gave the total of both, subtracting {d} instead of adding"),
                (2, 2 * d, f"added {d} to both amounts"),
                (2, 0, f"gave {x} + {x}, leaving out the {d}"),
                (d, 0, f"wrote {d} more than {x} as {d}{x}"),
            ],
            "fewer": [
                (1, d, "added instead of subtracting"),
                (2, -d, "gave the total of both"),
                (1, -2 * d, f"took away {d} twice"),
                (1, 0, f"left out the {d}"),
                (2, d, f"gave the total of both, adding {d} instead of subtracting"),
                (2, -2 * d, f"took {d} from both amounts"),
                (2, 0, f"gave {x} + {x}, leaving out the {d}"),
                (d, 0, f"wrote {d} fewer than {x} as {d}{x}"),
            ],
            "times": [
                (1, d, f"added {d} instead of multiplying by {d}"),
                (1, 0, f"did not multiply {x} by {d}"),
                (d, d, f"wrote {d} times {x} as {d}{x} + {d}"),
                (d + 1, 0, "gave the total of both"),
                (d + 1, d, f"gave the total of both, writing {d} times {x} as {d}{x} + {d}"),
                (2 * d, 0, f"doubled {d}{x}"),
                (d - 1, 0, f"gave how many more than {x}"),
            ],
        }[relation]
        return _slips(x, unit, pairs)

    def validate(self, params: dict, solution: dict) -> dict:
        relation, d = params["relation"], params["d"]
        a, b = in_terms_answer(relation, d)
        checks = {
            "difference_reads_naturally": d >= 2 and (relation != "times" or d <= 9),
            "two_people": len(set(params["names"])) == 2,
            "answer_verified": solution["answer"]
            == linear(params["letter"], a, b, "$" if params["context"] == "money" else ""),
        }
        return {"ok": all(checks.values()), "checks": checks}


# ------------------------------------------------------------------ algebra_simplify

ORDERS = ["LNLN", "LNNL", "NLNL", "NLLN", "LLNN"]


def simplify_terms(order: str, values: list[int]) -> list[tuple[int, bool]]:
    """``(signed coefficient, is a letter term)`` in print order."""
    return [(v, kind == "L") for v, kind in zip(values, order, strict=True)]


def collect(order: str, values: list[int]) -> tuple[int, int]:
    terms = simplify_terms(order, values)
    return sum(v for v, is_l in terms if is_l), sum(v for v, is_l in terms if not is_l)


def printed(terms: list[tuple[int, bool]], letter: str) -> str:
    """The terms as LaTeX: ``3y + 7 - y + 2``."""
    out = []
    for i, (v, is_l) in enumerate(terms):
        body = _term(abs(v), letter if is_l else None)
        out.append(body if i == 0 else f"{'+' if v > 0 else '-'} {body}")
    return " ".join(out)


class AlgebraSimplifySolver:
    mcq_slips_per_part = True  # each one-part slip names only its own part's change (mcq)

    def sample(self, schema: dict, rng: random.Random) -> dict:
        order = rng.choice(ORDERS)
        while True:
            values = []
            for i, kind in enumerate(order):
                mag = rng.randint(1, 9) if kind == "L" else rng.randint(1, 20)
                values.append(mag if i == 0 or rng.random() < 0.5 else -mag)
            a, b = collect(order, values)
            if a >= 1 and b != 0 and any(v < 0 for v in values):
                break
        return {"letter": rng.choice(LETTERS), "order": order, "values": values}

    def solve(self, params: dict) -> dict:
        x, order, values = params["letter"], params["order"], params["values"]
        terms = simplify_terms(order, values)
        a, b = collect(order, values)
        # the letter terms first, a positive one leading (the letter part is at least 1)
        letters = sorted((t for t in terms if t[1]), key=lambda t: t[0] < 0)
        grouped = letters + [t for t in terms if not t[1]]
        return {
            "answer": linear(x, a, b, ""),
            "intermediates": {
                "s1": f"Simplify {_m(printed(terms, x))}.",
                "step1": f"Group the like terms: {_m(printed(grouped, x))}.",
                "step2": f"{_m(printed(grouped, x) + ' = ' + _plain(x, a, b))}.",
            },
        }

    def distractors(self, params: dict, solution: dict) -> list[Slip]:
        """Sign and like-term slips, best first."""
        x, order, values = params["letter"], params["order"], params["values"]
        terms = simplify_terms(order, values)
        a, b = collect(order, values)
        all_l = sum(abs(v) for v, is_l in terms if is_l)
        all_n = sum(abs(v) for v, is_l in terms if not is_l)
        pairs = []
        if all_l != a:
            pairs.append((all_l, b, f"added the {x} terms, ignoring the minus sign"))
        if all_n != b:
            pairs.append((a, all_n, "added the numbers, ignoring the minus sign"))
        if a + b > 0:
            pairs.append((a + b, 0, "added the numbers to the letter terms"))
        pairs.append((a, -b, "the sign of the number the wrong way"))
        numbers = [v for v, is_l in terms if not is_l]
        for kept, dropped in ((numbers[0], numbers[1]), (numbers[1], numbers[0])):
            pairs.append((a, kept, f"left out the {abs(dropped)}"))
        letters = [v for v, is_l in terms if is_l]
        for kept, dropped in ((letters[0], letters[1]), (letters[1], letters[0])):
            pairs.append((kept, b, f"left out the {_term(abs(dropped), x)}"))
        if all_l != a and all_n != b:
            pairs.append((all_l, all_n, "ignored every minus sign"))
        return _slips(x, "", pairs)

    def validate(self, params: dict, solution: dict) -> dict:
        order, values = params["order"], params["values"]
        a, b = collect(order, values)
        checks = {
            "two_of_each": order.count("L") == 2 and len(values) == 4,
            "starts_positive": values[0] > 0,
            "something_subtracted": any(v < 0 for v in values),
            "letter_part_positive": a >= 1,
            "number_part_nonzero": b != 0,
            "answer_verified": solution["answer"] == linear(params["letter"], a, b, ""),
        }
        return {"ok": all(checks.values()), "checks": checks}


# ------------------------------------------------------------------ algebra_terms_story

STORY_FORMS = ["prices", "consecutive", "box", "age"]
STORY_KINDS = {
    "prices": ["more", "less", "times"],
    "consecutive": ["smallest", "largest"],
    "box": ["in", "out"],
    "age": ["father_later", "sum_later", "father_ago"],
}


def story_answer(form: str, kind: str, a: int, b: int, c: int) -> tuple[int, int]:
    """``(letter part, number)`` of the answer.

    prices — ``a`` of the first item at ``p`` and ``b`` of the second, which costs ``c`` more /
    less / ``c`` times as much; consecutive — ``a`` numbers ``b`` apart; box — ``a`` at first,
    ``b`` (in the letter) taken out, then ``c`` put in or taken out; age — the father is ``a``
    times as old, in (or ``b`` years ago) ``b`` years."""
    if form == "prices":
        return {"more": (a + b, b * c), "less": (a + b, -b * c), "times": (a + b * c, 0)}[kind]
    if form == "consecutive":
        steps = b * a * (a - 1) // 2
        return (a, steps) if kind == "smallest" else (a, -steps)
    if form == "box":
        return (a - b, c if kind == "in" else -c)
    return {"father_later": (a, b), "sum_later": (a + 1, 2 * b), "father_ago": (a, -b)}[kind]


class AlgebraTermsStorySolver:
    mcq_slips_per_part = True  # each one-part slip names only its own part's change (mcq)

    def sample(self, schema: dict, rng: random.Random) -> dict:
        form = rng.choice(STORY_FORMS)
        kind = rng.choice(STORY_KINDS[form])
        if form == "prices":
            a = rng.randint(2, 6)
            b = rng.choice([k for k in range(2, 7) if k != a])
            c = rng.randint(3, 5) if kind == "times" else rng.randint(1, 9)
        elif form == "consecutive":
            a, b, c = rng.randint(3, 5), rng.choice([1, 2]), 0
        elif form == "box":
            a = rng.randint(3, 9)
            b = rng.randint(1, a - 1)
            c = rng.randint(2, 30)
        else:
            a, b, c = rng.randint(3, 6), rng.randint(2, 15), 0
        return {
            "form": form,
            "kind": kind,
            "letter": rng.choice(LETTERS),
            "items": rng.choice(sorted(ITEM_PAIRS)),
            "thing": rng.choice(THINGS),
            "a": a,
            "b": b,
            "c": c,
        }

    def solve(self, params: dict) -> dict:
        form, kind, x = params["form"], params["kind"], params["letter"]
        a, b, c = params["a"], params["b"], params["c"]
        coef, const = story_answer(form, kind, a, b, c)
        unit = "$" if form == "prices" else ""
        answer = linear(x, coef, const, unit)
        ask = f" Give your answer in terms of {_m(x)}."
        if form == "prices":
            one, ones, two, twos = ITEM_PAIRS[params["items"]]
            relation = {
                "more": f"${c} more than",
                "less": f"${c} less than",
                "times": f"{c} times as much as",
            }[kind]
            text = (
                f"A {one} costs ${_m(x)}. A {two} costs {relation} a {one}. Find the total cost "
                f"of {a} {ones} and {b} {twos} in terms of {_m(x)}."
            )
            whole = f"${_m(f'({_plain(x, coef, const)})' if const else _plain(x, coef, 0))}"
            if kind == "times":
                second = f"${_m(rf'{b} \times {c}{x}')} = ${_m(f'{b * c}{x}')}"
                total = f"${_m(f'({a}{x} + {b * c}{x})')} = {whole}"
            else:
                op = "+" if kind == "more" else "-"
                second = f"${_m(f'{b}({x} {op} {c})')} = ${_m(f'({b}{x} {op} {b * c})')}"
                total = f"${_m(f'({a}{x} + {b}{x} {op} {b * c})')} = {whole}"
            steps = [
                f"Cost of {a} {ones} = ${_m(f'{a}{x}')}. Cost of {b} {twos} = {second}.",
                f"Total cost = {total}.",
            ]
        elif form == "consecutive":
            word = "whole" if b == 1 else "even"
            end = "smallest" if kind == "smallest" else "largest"
            op = "+" if kind == "smallest" else "-"
            text = (
                f"The {end} of {a} consecutive {word} numbers is {_m(x)}. Find the sum of the "
                f"{a} numbers in terms of {_m(x)}."
            )
            numbers = [x] + [f"{x} {op} {b * i}" for i in range(1, a)]
            listed = ", ".join(_m(n) for n in numbers[:-1]) + f" and {_m(numbers[-1])}"
            steps = [
                f"The {a} numbers are {listed}.",
                f"Sum = {_m(' + '.join(numbers) + ' = ' + _plain(x, coef, const))}.",
            ]
        elif form == "box":
            thing = params["thing"]
            then = (
                f"then {c} more {thing} are put in"
                if kind == "in"
                else f"then another {c} {thing} are taken out"
            )
            text = (
                f"There are {_m(f'{a}{x}')} {thing} in a box. {_m(_term(b, x))} {thing} are "
                f"taken out and {then}. How many {thing} are there in the box now?{ask}"
            )
            op = "+" if kind == "in" else "-"
            left = _plain(x, a - b, 0)
            steps = [
                f"After {_m(_term(b, x))} are taken out: {_m(f'{a}{x} - {_term(b, x)} = {left}')}.",
                f"Number now = {_m(f'{left} {op} {c}')}.",
            ]
        else:
            later = f"in {b} years' time"
            question = {
                "father_later": f"How old will his father be {later}?",
                "sum_later": f"What will be the sum of their ages {later}?",
                "father_ago": f"How old was his father {b} years ago?",
            }[kind]
            text = (
                f"A boy is {_m(x)} years old. His father is {a} times as old as he is. "
                f"{question}{ask}"
            )
            father = f"{a}{x}"
            if kind == "father_later":
                steps = [
                    f"The father is {_m(father)} years old now.",
                    f"{later.capitalize()}, he will be {_m(_plain(x, coef, const))} years old.",
                ]
            elif kind == "father_ago":
                steps = [
                    f"The father is {_m(father)} years old now.",
                    f"{b} years ago, he was {_m(_plain(x, coef, const))} years old.",
                ]
            else:
                steps = [
                    f"Sum of their ages now = {_m(f'{x} + {father} = {a + 1}{x}')}.",
                    f"Each of them will be {b} years older, so the sum will be "
                    f"{_m(f'{a + 1}{x} + 2 \\times {b} = ' + _plain(x, coef, const))}.",
                ]
        return {
            "answer": answer,
            "intermediates": {"question_text": text, "step1": steps[0], "step2": steps[1]},
        }

    def distractors(self, params: dict, solution: dict) -> list[Slip]:
        """Forming-the-expression slips, best first."""
        form, kind, x = params["form"], params["kind"], params["letter"]
        a, b, c = params["a"], params["b"], params["c"]
        coef, const = story_answer(form, kind, a, b, c)
        unit = solution["answer"].get("unit") or ""
        if form == "prices":
            _, _, two, twos = ITEM_PAIRS[params["items"]]
            if kind == "times":
                pairs = [
                    (a + b, b * c, f"read {c} times as much as ${c} more"),
                    (a + b, 0, f"did not multiply the {two}'s price by {c}"),
                    (a + b * c, b * c, f"added {b} × {c} as a number as well"),
                    (a + b + c, 0, f"added {c} instead of multiplying by {c}"),
                    (a + c, 0, f"found the cost of only 1 of the {b} {twos}"),
                    (b + a * c, 0, "swapped the two prices"),
                ]
            else:
                sign = 1 if kind == "more" else -1
                pairs = [
                    (a + 1, sign * c, f"multiplied neither the {x} nor the ${c} by {b}"),
                    (a + 1, sign * b * c, f"added only one {x} for the {b} {twos}"),
                    (a + b, sign * c, f"added the ${c} only once, not {b} times"),
                    (a + b, -sign * b * c, f"read ${c} {kind} the other way"),
                    (a + b, sign * a * c, f"multiplied the ${c} by {a}, not {b}"),
                    (a + b, 0, f"left out the ${c}"),
                    (a + b, sign * (a + b) * c, f"added the ${c} to every item"),
                ]
        elif form == "consecutive":
            sign = 1 if kind == "smallest" else -1
            pairs = [
                (a - 1, const, f"left out the {kind} number, {x}"),
                (a + 1, const, f"counted {x} twice"),
                (a, sign * b * (a - 1), f"added only the last {b}"),
                (a, -const, "the steps the wrong way"),
                (a, sign * b * a * (a + 1) // 2, f"counted {a} steps, not {a - 1}"),
                (a + b * a * (a - 1) // 2, 0, "added the numbers to the letter terms"),
            ]
            if b == 2:
                pairs.insert(1, (a, sign * a * (a - 1) // 2, "counted on in ones, not twos"))
        elif form == "box":
            sign = 1 if kind == "in" else -1
            pairs = [
                (a + b, sign * c, f"added the {_term(b, x)} taken out"),
                (a - b, -sign * c, f"the {c} the wrong way"),
                (a - b + sign * c, 0, "added the number to the letter terms"),
                (a, sign * c, f"forgot the {_term(b, x)} taken out"),
                (a - b, 0, f"left out the {c}"),
                (a - b, 2 * sign * c, f"counted the {c} twice"),
                (a + b, -sign * c, "added and took away the wrong way round"),
            ]
            if a - 2 * b >= 1:
                pairs.append((a - 2 * b, sign * c, f"took away {_term(b, x)} twice"))
        else:
            if kind == "father_later":
                pairs = [
                    (a, -b, "went back instead of forward"),
                    (a, 0, f"left out the {b} years"),
                    (1, b, f"gave the boy's age in {b} years' time"),
                    (a + 1, b, f"added the boy's {x} as well"),
                    (a, a * b, f"added {b} before multiplying by {a}"),
                ]
            elif kind == "father_ago":
                pairs = [
                    (a, b, "went forward instead of back"),
                    (a, 0, f"left out the {b} years"),
                    (1, -b, f"gave the boy's age {b} years ago"),
                    (a + 1, -b, f"added the boy's {x} as well"),
                    (a, -a * b, f"took {b} away before multiplying by {a}"),
                ]
            else:
                pairs = [
                    (a + 1, b, f"added {b} years only once"),
                    (a, b, "gave the father's age only"),
                    (a + 1, (a + 1) * b, f"multiplied the {b} years by {a + 1}"),
                    (a + 1, 0, f"forgot the {b} years"),
                    (a, 2 * b, "left out the boy's age now"),
                    (a + 2, 2 * b, f"counted the boy's {x} twice"),
                ]
        return _slips(x, unit, [(p, q, w) for p, q, w in pairs if (p, q) != (coef, const)])

    def validate(self, params: dict, solution: dict) -> dict:
        form, kind = params["form"], params["kind"]
        a, b, c = params["a"], params["b"], params["c"]
        coef, const = story_answer(form, kind, a, b, c)
        checks = {
            "kind_matches_form": kind in STORY_KINDS[form],
            "letter_part_positive": coef >= 1,
            "number_part_nonzero": const != 0 or form == "prices",
            "different_counts": form != "prices" or a != b,
            "multiple_reads_naturally": (form, kind) != ("prices", "times") or 3 <= c <= 5,
            "some_left": form != "box" or a > b,
            "answer_verified": solution["answer"]
            == linear(params["letter"], coef, const, "$" if form == "prices" else ""),
        }
        return {"ok": all(checks.values()), "checks": checks}


# ------------------------------------------------------------------ algebra_terms_figure

SHAPES = ["rect_perimeter", "rect_area", "triangle_perimeter"]


def figure_answer(shape: str, a: int, b: int, c: int) -> tuple[int, int]:
    """``(letter part, number)``: the rectangle is ``(ax + b)`` by ``cx`` (perimeter) or by ``c``
    (area); the isosceles triangle has two sides ``(ax + b)`` and a base ``cx``."""
    if shape == "rect_perimeter":
        return 2 * (a + c), 2 * b
    if shape == "rect_area":
        return a * c, b * c
    return 2 * a + c, 2 * b


class AlgebraTermsFigureSolver:
    mcq_slips_per_part = True  # each one-part slip names only its own part's change (mcq)

    def sample(self, schema: dict, rng: random.Random) -> dict:
        shape = rng.choice(SHAPES)
        if shape == "rect_perimeter":
            a, b, c = rng.randint(1, 4), rng.randint(1, 12), 1
        elif shape == "rect_area":
            a, b, c = rng.randint(1, 4), rng.randint(1, 12), rng.randint(2, 9)
        else:
            a, b, c = rng.randint(1, 3), rng.randint(1, 9), rng.randint(1, 4)
        return {"shape": shape, "letter": rng.choice(LETTERS), "a": a, "b": b, "c": c}

    def _side_labels(self, params: dict) -> tuple[str, str]:
        """``(long side, other side)`` as figure labels: ``(2y + 3) cm``, ``y cm`` / ``4 cm``."""
        x, a, b, c = params["letter"], params["a"], params["b"], params["c"]
        long = f"({_plain(x, a, b)}) cm"
        other = f"{c} cm" if params["shape"] == "rect_area" else f"{_term(c, x)} cm"
        return long, other

    def solve(self, params: dict) -> dict:
        shape, x = params["shape"], params["letter"]
        a, b, c = params["a"], params["b"], params["c"]
        coef, const = figure_answer(shape, a, b, c)
        side = f"({_plain(x, a, b)})"
        other = _term(c, x)
        if shape == "rect_perimeter":
            answer = linear(x, coef, const, "cm")
            text = (
                f"The figure shows a rectangle ABCD. Its length is {_m(side)} cm and its "
                f"breadth is {_m(other)} cm. Find the perimeter of the rectangle in terms of "
                f"{_m(x)}."
            )
            steps = [
                f"Perimeter = {_m(f'{side} + {other} + {side} + {other}')} cm.",
                _result(f"{_term(2 * a, x)} + {_term(2 * c, x)} + {2 * b}", answer, "perimeter"),
            ]
        elif shape == "rect_area":
            answer = linear(x, coef, const, "cm^2")
            text = (
                f"The figure shows a rectangle ABCD. Its length is {_m(side)} cm and its "
                f"breadth is {c} cm. Find the area of the rectangle in terms of {_m(x)}."
            )
            steps = [
                f"Area = {_m(rf'{side} \times {c}')} cm².",
                _result(rf"{_term(a, x)} \times {c} + {b} \times {c}", answer, "area"),
            ]
        else:
            answer = linear(x, coef, const, "cm")
            text = (
                f"ABC is an isosceles triangle. AB = AC = {_m(side)} cm and BC = {_m(other)} cm. "
                f"Find the perimeter of triangle ABC in terms of {_m(x)}."
            )
            steps = [
                f"Perimeter = {_m(f'{side} + {side} + {other}')} cm.",
                _result(f"{_term(2 * a, x)} + {other} + {2 * b}", answer, "perimeter"),
            ]
        return {
            "answer": answer,
            "intermediates": {"question_text": text, "step1": steps[0], "step2": steps[1]},
        }

    def distractors(self, params: dict, solution: dict) -> list[Slip]:
        """Perimeter and bracket slips, best first, in the answer's unit."""
        shape, x = params["shape"], params["letter"]
        a, b, c = params["a"], params["b"], params["c"]
        unit = solution["answer"]["unit"]
        if shape == "rect_perimeter":
            pairs = [
                (a + c, b, "added only the length and the breadth"),
                (2 * (a + c), b, f"counted the {b} once"),
                (2 * a + c, 2 * b, "counted the breadth once"),
                (a + 2 * c, b, "counted the length once"),
                (2 * a + 3 * c, 2 * b, "counted the breadth three times"),
                (2 * (a + c), 4 * b, f"counted the {b} four times"),
            ]
        elif shape == "rect_area":
            pairs = [
                (a * c, b, f"did not multiply {b} by {c}"),
                (a, b * c, f"did not multiply {_term(a, x)} by {c}"),
                (a * c + b * c, 0, "added the number to the letter terms"),
                (a, b, f"did not multiply by {c}"),
                (a * c, b + c, f"added {c} to {b} instead of multiplying"),
                (a + c, b * c, f"added {c} to the {x} term instead of multiplying"),
            ]
            if 2 * a != a * c and 2 * (b + c) != b * c:  # the perimeter differs in both parts
                pairs.append((2 * a, 2 * (b + c), "found the perimeter"))
        else:
            pairs = [
                (a + c, b, "counted the equal sides once"),
                (2 * a + c, b, f"counted the {b} once"),
                (2 * a + 2 * c, 2 * b, "counted BC twice"),
                (2 * a, 2 * b, "left out BC"),
                (2 * a + c, 4 * b, f"counted the {b} four times"),
                (2 * a + c, 0, f"left out the {b}s"),
            ]
        return _slips(x, unit, pairs)

    def validate(self, params: dict, solution: dict) -> dict:
        shape, a, b, c = params["shape"], params["a"], params["b"], params["c"]
        coef, const = figure_answer(shape, a, b, c)
        unit = "cm^2" if shape == "rect_area" else "cm"
        checks = {
            "sides_positive": a >= 1 and b >= 1 and c >= 1,
            "breadth_is_the_letter": shape != "rect_perimeter" or c == 1,
            "answer_verified": solution["answer"] == linear(params["letter"], coef, const, unit),
        }
        return {"ok": all(checks.values()), "checks": checks}

    def diagram(self, params: dict, solution: dict) -> dict:
        """Not to scale: a 10 by 6 rectangle, or a triangle on a base of 8 and height 7, with
        the sides labelled in terms of the letter."""
        long, other = self._side_labels(params)
        if params["shape"] == "triangle_perimeter":
            points = [_pt("A", 4, 7), _pt("B", 0, 0), _pt("C", 8, 0)]
            segments = [
                {"from": "A", "to": "B", "label": long, "ticks": 1},
                {"from": "A", "to": "C", "label": long, "ticks": 1},
                {"from": "B", "to": "C", "label": other},
            ]
            angles: list[dict] = []
            ids = ["A", "B", "C"]
        else:
            points = [_pt("A", 0, 6), _pt("B", 10, 6), _pt("C", 10, 0), _pt("D", 0, 0)]
            segments = [
                {"from": "A", "to": "B", "label": long},
                {"from": "B", "to": "C", "label": other},
                {"from": "C", "to": "D"},
                {"from": "D", "to": "A"},
            ]
            angles = [{"at": "D", "from": "A", "to": "C", "right": True}]
            ids = ["A", "B", "C", "D"]
        return {
            "type": "geometry_figure",
            "unit": "cm",
            "points": points,
            "segments": segments,
            "arcs": [],
            "angles": angles,
            "shaded": [],
            "labels": _labels(ids),
        }


register("algebra_in_terms", AlgebraInTermsSolver())
register("algebra_simplify", AlgebraSimplifySolver())
register("algebra_terms_story", AlgebraTermsStorySolver())
register("algebra_terms_figure", AlgebraTermsFigureSolver())

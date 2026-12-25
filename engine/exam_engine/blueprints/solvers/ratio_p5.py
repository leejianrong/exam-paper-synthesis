"""Solvers for two P5 Ratio blueprints (EXA-228, worksheets W3).

* ``ratio_simplify`` (easy, 1 mark) — the ratio of two or three quantities from a short story,
  in its simplest form: two counts, three counts, a part and the rest of a set, or two
  measures in different units (1 m 20 cm : 80 cm, changed to one unit first). The answer is a
  ``ratio`` (``3 : 2``); its ``distractors`` hook gives wrong ratios (the order reversed, the
  whole used for a part, a unit change missed), which ``mcq`` prints as the options.
* ``ratio_share``    (medium, 2 marks) — three people share a sum of money in the ratio
  a : b : c: one person's share (any of the three, where ``ratio_medium`` asks the third's), or
  how much more one gets than another. Two people sharing is ``ratio_easy`` and
  ``ratio_difference``. The key draws the same bar model as ``ratio_easy``.

Exact by construction (ADR-0014): every printed number is a whole multiple of the answer's
terms, so the shares and the simplest form are whole.
"""

from __future__ import annotations

import random
from fractions import Fraction
from math import gcd

from ...units import printed_unit
from ..base import spread_sides
from ..registry import register
from .ratio_easy import NAME_POOL


def _gcd(xs: list[int]) -> int:
    g = 0
    for x in xs:
        g = gcd(g, x)
    return g


def colon(xs: list[int]) -> str:
    return " : ".join(str(x) for x in xs)


# --------------------------------------------------------------------------- simplify

# two counts: context -> (sentence with {0} {1}, the two nouns)
TWO_CONTEXTS = {
    "marbles": ("A bag has {0} red marbles and {1} blue marbles.", ("red marbles", "blue marbles")),
    "bus": ("There are {0} boys and {1} girls on a school bus.", ("boys", "girls")),
    "stamps": (
        "An album has {0} local stamps and {1} foreign stamps.",
        ("local stamps", "foreign stamps"),
    ),
    "pond": ("A pond has {0} goldfish and {1} guppies.", ("goldfish", "guppies")),
}
# three counts: context -> (sentence with {0} {1} {2}, the three nouns)
THREE_CONTEXTS = {
    "florist": (
        "A florist has {0} roses, {1} lilies and {2} tulips.",
        ("roses", "lilies", "tulips"),
    ),
    "fruit": (
        "A fruit stall has {0} apples, {1} pears and {2} oranges.",
        ("apples", "pears", "oranges"),
    ),
    "library": (
        "A shelf has {0} storybooks, {1} comics and {2} magazines.",
        ("storybooks", "comics", "magazines"),
    ),
}
# a part and the rest: context -> (sentence with {total} {part}, whole noun, part, rest)
REST_CONTEXTS = {
    "hall": (
        "There are {total} pupils in a hall. {part} of them are boys.",
        "pupils",
        "boys",
        "girls",
    ),
    "pens": (
        "There are {total} pens in a box. {part} of them are blue and the rest are red.",
        "pens",
        "blue pens",
        "red pens",
    ),
    "cars": (
        "There are {total} cars in a car park. {part} of them are white and the rest are grey.",
        "cars",
        "white cars",
        "grey cars",
    ),
}
# two measures: kind -> (big unit, small unit, base, step of the small amounts, sentence
# with {0} {1}, question)
UNIT_CONTEXTS = {
    "length": (
        "m",
        "cm",
        100,
        5,
        "A ribbon is {0} long. A piece of string is {1} long.",
        "What is the ratio of the length of the ribbon to the length of the string?",
    ),
    "mass": (
        "kg",
        "g",
        1000,
        50,
        "A bag of rice has a mass of {0}. A bag of sugar has a mass of {1}.",
        "What is the ratio of the mass of the rice to the mass of the sugar?",
    ),
    "volume": (
        "l",
        "ml",
        1000,
        50,
        "A jug holds {0} of water. A glass holds {1} of water.",
        "What is the ratio of the volume of water in the jug to the volume of water in the glass?",
    ),
}
SIMPLIFY_TEMPLATES = ("two", "three", "rest", "units")
SIMPLIFY_CONTEXTS: dict[str, dict] = {
    "two": TWO_CONTEXTS,
    "three": THREE_CONTEXTS,
    "rest": REST_CONTEXTS,
    "units": UNIT_CONTEXTS,
}
_SIMPLEST = "Give your answer in its simplest form."


def measure(amount: int, kind: str) -> str:
    """An amount in the small unit printed in the big unit and the small one: ``1 m 20 cm``,
    ``2 kg``, ``1 ℓ 500 mℓ``."""
    big, small, base = UNIT_CONTEXTS[kind][:3]
    whole, rest = divmod(amount, base)
    out = [f"{whole} {printed_unit(big)}"] if whole else []
    if rest:
        out.append(f"{rest} {printed_unit(small)}")
    return " ".join(out)


class RatioSimplifySolver:
    """``template`` — two, three, rest or units;
    ``context`` — the setting (two, three, rest) or the kind of measure (units);
    ``values`` — the printed numbers: two or three counts, [total, part] for rest, or the two
    amounts in the small unit (the first at least one big unit, the second less) for units."""

    def sample(self, schema: dict, rng: random.Random) -> dict:
        template = rng.choice(SIMPLIFY_TEMPLATES)
        context = rng.choice(sorted(SIMPLIFY_CONTEXTS[template]))
        while True:
            terms = [rng.randint(1, 9) for _ in range(3 if template == "three" else 2)]
            if template == "units":
                step = UNIT_CONTEXTS[context][3]
                k = step * rng.randint(2, 400 // step)
            else:
                k = rng.randint(2, 12)
            if min(terms) * k < 6:
                continue
            values = [t * k for t in terms]
            if template == "rest":
                values = [sum(values), values[0]]  # the total, then the part
            params = {
                "template": template,
                "context": context,
                "values": values,
            }
            if self._ok(params) and len(self._slips(params)) >= 3:
                return params

    @staticmethod
    def _quantities(params: dict) -> list[int]:
        """The quantities the ratio compares, in the question's order."""
        v = params["values"]
        if params["template"] == "rest":
            return [v[1], v[0] - v[1]]
        return list(v)

    def _ok(self, params: dict) -> bool:
        t, v, ctx = params["template"], params["values"], params["context"]
        if ctx not in SIMPLIFY_CONTEXTS[t] or len(v) != (3 if t == "three" else 2):
            return False
        q = self._quantities(params)
        g = _gcd(q)
        simple = [x // g for x in q] if g else []
        ok = (
            all(x > 0 for x in q)
            and g > 1  # something to simplify
            and len(set(simple)) == len(simple)  # never 1 : 1, nor two equal terms
            and max(simple) <= 12
            and max(v) <= 999 * (1 if t != "units" else 5)
        )
        if t == "units":
            base, step = UNIT_CONTEXTS[ctx][2], UNIT_CONTEXTS[ctx][3]
            # a unit change is needed: the first at least one big unit, the second less
            ok = ok and v[0] >= base and 0 < v[1] < base and all(x % step == 0 for x in v)
        return ok

    def solve(self, params: dict) -> dict:
        t, v, ctx = params["template"], params["values"], params["context"]
        q = self._quantities(params)
        g = _gcd(q)
        simple = [x // g for x in q]
        if t in ("two", "three"):
            sentence, nouns = (TWO_CONTEXTS if t == "two" else THREE_CONTEXTS)[ctx]
            text = (
                sentence.format(*v)
                + " What is the ratio of the number of "
                + " to the number of ".join(nouns)
                + "?"
            )
            step1 = f"Ratio = {colon(q)}."
        elif t == "rest":
            sentence, whole, part, rest = REST_CONTEXTS[ctx]
            text = (
                sentence.format(total=v[0], part=v[1])
                + f" What is the ratio of the number of {part} to the number of {rest}?"
            )
            step1 = f"Number of {rest} = {v[0]} − {v[1]} = {q[1]}. Ratio = {colon(q)}."
        else:
            _, small, _, _, sentence, question = UNIT_CONTEXTS[ctx]
            text = f"{sentence.format(measure(v[0], ctx), measure(v[1], ctx))} {question}"
            step1 = (
                f"{measure(v[0], ctx)} = {v[0]} {printed_unit(small)}. "
                f"Ratio = {v[0]} {printed_unit(small)} : {v[1]} {printed_unit(small)} "
                f"= {colon(q)}."
            )
        return {
            "answer": {"type": "ratio", "parts": simple},
            "intermediates": {
                "question_text": f"{text} {_SIMPLEST}",
                "step1": step1,
                "step2": f"Divide each term by {g}: {colon(q)} = {colon(simple)}.",
            },
        }

    def _slips(self, params: dict) -> list[tuple[list[int], str]]:
        """Wrong ratios pupils give, best first, each in its simplest form, never the answer
        nor equal to it."""
        t, v, ctx = params["template"], params["values"], params["context"]
        q = self._quantities(params)
        out: list[tuple[list[int], str]] = [(q[::-1], "wrote the ratio the other way round")]
        if t == "three":
            out += [
                ([q[1], q[0], q[2]], "swapped the first two terms"),
                ([q[0], q[1], sum(q)], "used the total for the last term"),
                ([q[0], q[2], q[1]], "swapped the last two terms"),
            ]
        elif t == "rest":
            out += [
                ([v[1], v[0]], "compared the part with the whole set, not with the rest"),
                ([q[1], v[0]], "compared the rest with the whole set"),
                ([v[0], v[1]], "compared the whole set with the part"),
            ]
        elif t == "two":
            out += [
                ([q[0], q[0] + q[1]], "compared the first with the total"),
                ([q[1], q[0] + q[1]], "compared the second with the total"),
                ([q[0], abs(q[0] - q[1])], "compared the first with the difference"),
            ]
        else:
            base = UNIT_CONTEXTS[ctx][2]
            big, small = divmod(v[0], base)
            wrong = 10 if base == 100 else 100
            _, unit_small, *_ = UNIT_CONTEXTS[ctx]
            big_unit = printed_unit(UNIT_CONTEXTS[ctx][0])
            out += [
                (
                    [big * wrong + small, v[1]],
                    f"took 1 {big_unit} as {wrong} {printed_unit(unit_small)}",
                ),
                ([small, v[1]], f"left out the {big} {big_unit}"),
                ([v[0], v[0] + v[1]], "compared the first with the total"),
            ]
        answer = [x // _gcd(q) for x in q]
        seen: list[list[int]] = []
        kept = []
        for terms, why in out:
            if min(terms) <= 0:
                continue
            simple = [x // _gcd(terms) for x in terms]
            if simple != answer and simple not in seen:
                seen.append(simple)
                kept.append((simple, why))
        return kept

    def distractors(self, params: dict, solution: dict) -> list[tuple[dict, str]]:
        """Common wrong answers (EXA-122), each a ratio, best first."""
        return [({"type": "ratio", "parts": p}, why) for p, why in self._slips(params)]

    def validate(self, params: dict, solution: dict) -> dict:
        q = self._quantities(params)
        parts = solution["answer"]["parts"]
        checks = {
            "params_in_range": self._ok(params),
            # the answer is in proportion to the quantities (cross-multiplied, term by term)
            "proportional": len(parts) == len(q)
            and all(parts[i] * q[0] == parts[0] * q[i] for i in range(len(q))),
            "simplest_form": _gcd(parts) == 1,
        }
        return {"ok": all(checks.values()), "checks": checks}


# --------------------------------------------------------------------------- share

SHARE_ASKS = ("share", "difference")


class RatioShareSolver:
    """``names`` — three people, one per term of ``ratio``; ``total`` — the dollars shared, a
    multiple of the sum of the terms; ``ask`` — ``share`` (how much ``who`` gets) or
    ``difference`` (how much more ``who`` gets than ``other``)."""

    def sample(self, schema: dict, rng: random.Random) -> dict:
        ask = rng.choice(SHARE_ASKS)
        while True:
            ratio = [rng.randint(1, 9) for _ in range(3)]
            unit = rng.choice([rng.randint(4, 40), 5 * rng.randint(2, 24), 10 * rng.randint(2, 20)])
            who, other = rng.sample(range(3), 2)
            if ask == "difference" and ratio[who] < ratio[other]:
                who, other = other, who
            params = {
                "names": rng.sample(NAME_POOL, 3),
                "ratio": ratio,
                "total": sum(ratio) * unit,
                "ask": ask,
                "who": who,
                "other": other,
            }
            if self._ok(params):
                return params

    @staticmethod
    def _ok(params: dict) -> bool:
        r, total, ask = params["ratio"], params["total"], params["ask"]
        who, other = params["who"], params["other"]
        ok = (
            len(params["names"]) == len(r) == 3
            and len(set(r)) == 3  # no two people share alike
            and _gcd(r) == 1  # the ratio is in its simplest form, as a question prints it
            and total % sum(r) == 0
            and 20 <= total <= 3000
            and who != other
            and 0 <= who < 3
            and 0 <= other < 3
        )
        if ask == "share":
            return ok
        return ok and r[who] - r[other] >= 2  # more than 1 unit apart: not 1 unit's worth

    def solve(self, params: dict) -> dict:
        names, r, total = params["names"], params["ratio"], params["total"]
        who, other = params["who"], params["other"]
        units = sum(r)
        unit = total // units
        shared = f"{names[0]}, {names[1]} and {names[2]}"
        if params["ask"] == "share":
            ans = r[who] * unit
            ask = f"How much money did {names[who]} get?"
            step3 = f"{names[who]}'s share = {r[who]} × ${unit} = ${ans}."
        else:
            diff = r[who] - r[other]
            ans = diff * unit
            ask = f"How much more money did {names[who]} get than {names[other]}?"
            step3 = (
                f"{names[who]} got {r[who]} − {r[other]} = {diff} "
                f"{'unit' if diff == 1 else 'units'} more: {diff} × ${unit} = ${ans}."
            )
        return {
            "answer": {"type": "quantity", "value": ans, "unit": "$"},
            "intermediates": {
                "question_text": (f"{shared} shared ${total} in the ratio {colon(r)}. {ask}"),
                "step1": f"Total units = {' + '.join(map(str, r))} = {units}.",
                "step2": f"1 unit = ${total} ÷ {units} = ${unit}.",
                "step3": step3,
                "unit_value": unit,
            },
        }

    @spread_sides
    def distractors(self, params: dict, solution: dict) -> list[tuple[int | Fraction, str]]:
        """Common wrong answers (EXA-122), in $, best first."""
        names, r, total = params["names"], params["ratio"], params["total"]
        who, other = params["who"], params["other"]
        unit = total // sum(r)
        rest = next(i for i in range(3) if i not in (who, other))
        if params["ask"] == "share":
            return [
                (r[other] * unit, f"{names[other]}'s share"),
                (r[rest] * unit, f"{names[rest]}'s share"),
                (unit, "found 1 unit only"),
                (total - r[who] * unit, f"the others' shares, not {names[who]}'s"),
                (Fraction(total, r[who]), f"divided ${total} by {r[who]}"),
                ((r[who] + 1) * unit, "one unit too many"),
            ]
        return [
            (r[who] * unit, f"{names[who]}'s share, not the difference"),
            (r[other] * unit, f"{names[other]}'s share"),
            (r[who] - r[other], "the difference in units, not in dollars"),
            ((r[who] + r[other]) * unit, "added the two shares"),
            (unit, "found 1 unit only"),
            (abs(r[who] - r[rest]) * unit, f"compared with {names[rest]}"),
        ]

    def validate(self, params: dict, solution: dict) -> dict:
        r, total = params["ratio"], params["total"]
        shares = [Fraction(total * x, sum(r)) for x in r]
        expected = (
            shares[params["who"]]
            if params["ask"] == "share"
            else shares[params["who"]] - shares[params["other"]]
        )
        checks = {
            "params_in_range": self._ok(params),
            "shares_add_up": sum(shares) == total and all(s.denominator == 1 for s in shares),
            "answer_verified": Fraction(solution["answer"]["value"]) == expected,
        }
        return {"ok": all(checks.values()), "checks": checks}

    def diagram(self, params: dict, solution: dict) -> dict:
        """The worked bar model, as ``ratio_easy`` draws it: a bar per person (printed in the
        answer key only, EXA-132)."""
        unit = solution["intermediates"]["unit_value"]
        return {
            "type": "bar_model",
            "bars": [
                {"label": n, "units": x}
                for n, x in zip(params["names"], params["ratio"], strict=True)
            ],
            "annotations": [{"from_unit": 0, "to_unit": 1, "label": f"1 unit = ${unit}"}],
            "total_bracket": {"label": f"Total = ${params['total']}"},
        }


register("ratio_simplify", RatioSimplifySolver())
register("ratio_share", RatioShareSolver())

"""P8b — multiple choice from constructed-response questions (Paper 1 Booklet A).

``to_mcq(obj, seed)`` turns a generated question with a numeric answer into a four-option
multiple-choice question. The correct option is the engine's own answer, formatted exactly as
the answer key prints it; the three distractors are plausible wrong answers:

1. **Common wrong answers** — the solver's own ``distractors(params, solution)`` hook, when it
   has one: wrong answers pupils really give, in the answer's own quantity and unit, each
   with the reason it is tempting (shown in the answer key's marking scheme).
2. **Stopping early** — otherwise, the worked solution's intermediate values (e.g. "the value
   of one unit" in a ratio question).
3. **Common slips** — a near miss one "step" away, doubling / halving, ×10 / ÷10.

The answer is never left exactly between two other options, evenly (``7 / 8 / 9``) or by a
factor (``14 / 28 / 56``), when the candidates allow another choice.

The options print in ascending order, as real papers list numeric options (EXA-141); the seed
picks the last wrong option so the answer's place in that order varies. A solver whose answer
is an extreme of the options ("which is the greatest?") opts out with ``mcq_ascending = False``
and gets a seeded order instead.

An answer "in terms of π" (an ``expression`` ``aπ + b``, EXA-155) converts too, as a 2 × 2
grid: the right π part ``a`` and one wrong ``a'`` (the radius used for the diameter, π × r × r,
halved twice), times the right number ``b`` and one wrong ``b'`` (a missed or an extra straight
edge), so the options are ``aπ + b``, ``aπ + b'``, ``a'π + b`` and ``a'π + b'``. Every π part
and every number is in exactly two options, so the answer is not the one that shares a part
with all the others. The seed picks which side of ``a`` and of ``b`` the wrong ones lie, which
places the answer evenly in the options, printed by the same LaTeX path as the answer key and
listed by coefficient (the π part, then the number), as real papers list them. A pure-π answer
whose number cannot be varied gets four π parts instead.

An answer in terms of a letter (``2y + 9``, ``$(6p + 6)``, ``4k``: EXA-197) converts as well, as
the same 2 × 2 grid: the right letter part ``a`` and one wrong ``a'`` (from the solver's slips
that change only that part: the minus sign ignored, the equal side counted once), times the
right number ``b`` and one wrong ``b'`` (added instead of subtracting, a step left out). No option
shares a part with all the others, and no sign is the answer's alone. They print in a seeded
order, not by coefficient: an ``n + 5`` answer has no smaller letter part, so sorted it would
always be (1) or (2).

An answer in two units (``compound``, ``2 h 35 min``: EXA-198) converts by the numeric path on
its total in the smaller unit (155 min): the options are totals, each printed back in the two
units, in ascending order. A wrong total prints only as a well-formed pair (the larger part at
least 1, the smaller part not 0), and the generic slips are an hour (or a kilogram, ...) out and
near misses in the smaller unit, never ×10 or halving.

A ratio (``3 : 2``, EXA-228) converts from the solver's slips alone, each a ratio
(``{"type": "ratio", "parts": [...]}``): the order reversed, the whole used for one part, a
unit change missed. None is equal to the answer in value (``6 : 4`` for ``3 : 2`` is a
correct ratio, only not simplified), so exactly one option is right. They print in a seeded
order: ratios have no natural order to sort by.

Pure and deterministic: the same ``(obj, seed)`` gives the same options in the same order.
``document.verify_snapshot`` re-solves the blueprint and checks the correct option's text
equals the proven answer, so a converted question stays engine-proven.
"""

from __future__ import annotations

import ast
import copy
import operator
import random
from fractions import Fraction
from typing import Any

from . import compound
from .blueprints.registry import get_solver
from .errors import EditNotApplicable
from .expression import (
    check_expression_consistency,
    in_terms_of_pi,
    letter_parts,
    linear,
    pi_parts,
    to_latex,
)
from .units import printed_number, printed_unit

LABELS = ("1", "2", "3", "4")  # PSLE Booklet A numbers its options (1)–(4)
NUMERIC = ("integer", "decimal", "quantity")
# an expression: aπ + b, or an + b; a compound: 2 h 35 min (EXA-198); a ratio: 3 : 2 (EXA-228)
CONVERTIBLE = (*NUMERIC, "fraction", "expression", "compound", "ratio")

_OPS = {
    ast.Add: operator.add,
    ast.Sub: operator.sub,
    ast.Mult: operator.mul,
    ast.Div: operator.truediv,
}


def _eval(expr: str) -> Fraction | None:
    """Exactly evaluate a step's arithmetic (numbers, + - * / and brackets), else ``None``."""

    def ev(n: ast.AST) -> Fraction:
        if isinstance(n, ast.Expression):
            return ev(n.body)
        if isinstance(n, ast.Constant) and isinstance(n.value, int | float):
            return Fraction(str(n.value))
        if isinstance(n, ast.BinOp) and type(n.op) in _OPS:
            return _OPS[type(n.op)](ev(n.left), ev(n.right))
        if isinstance(n, ast.UnaryOp) and isinstance(n.op, ast.USub):
            return -ev(n.operand)
        raise ValueError("unsupported")

    try:
        return ev(ast.parse(expr.replace("×", "*").replace("÷", "/"), mode="eval"))
    except (SyntaxError, ValueError, ZeroDivisionError):
        return None


def convertible(obj: dict) -> bool:
    """A generated, single-part question with a numeric or ratio answer, or one in terms of π
    or of a letter."""
    parts = obj["question"]["parts"]
    if obj.get("source_type") != "generated" or len(parts) != 1:
        return False
    answer = parts[0]["answer"]
    if answer.get("type") == "expression":
        parts_ = pi_parts(answer)
        if parts_ is None:  # in terms of a letter: a whole, positive letter part (EXA-197)
            letter = letter_parts(answer)
            return letter is not None and _whole_letter(letter[1:], letter[1:])
        # a constant-only expression has no π part to build the grid from
        return parts_[0] > 0
    return answer.get("type") in CONVERTIBLE


def legacy_answer_text(answer: dict) -> str:
    """The option text a paper saved before litres printed as ``ℓ`` carries (``18 l``)."""
    return answer_text(answer).replace("mℓ", "ml").replace("ℓ", "l")


def answer_text(answer: dict) -> str:
    """How an answer reads as an option: ``$344``, ``$12.50``, ``53 kg``, ``45%``, ``95°``,
    ``297 cm³``, or a KaTeX fraction. The document check uses the same function on the
    re-solved answer, so an option and the proof can never disagree on format."""
    if answer["type"] == "expression":  # as the answer key prints it, unit included
        return rf"\({to_latex(answer)}\)"
    if answer["type"] == "compound":  # 2 h 35 min
        return compound.text(answer)
    if answer["type"] == "ratio":  # 3 : 2, as the answer key prints it
        return " : ".join(str(p) for p in answer["parts"])
    unit = answer.get("unit") or ""
    if answer["type"] == "fraction":
        body = rf"\(\frac{{{answer['numerator']}}}{{{answer['denominator']}}}\)"
        return f"{body} {printed_unit(unit)}".strip() if unit != "$" else f"${body}"
    value = printed_number(answer)
    if unit == "$":
        return f"${value}"
    if unit == "%":
        return f"{value}%"
    if unit == "degrees":
        return f"{value}°"
    return f"{value} {printed_unit(unit)}".strip()


def _value(answer: dict) -> Fraction:
    if answer["type"] == "compound":  # its total in the smaller unit
        return Fraction(compound.total(answer))
    if answer["type"] == "fraction":
        return Fraction(answer["numerator"], answer["denominator"])
    return Fraction(str(answer["value"]))


def _with_value(answer: dict, value: Fraction) -> dict:
    """``answer`` carrying another value, kept in the same representation."""
    out = dict(answer)
    if answer["type"] == "compound":  # a whole total; :func:`_compound_prints` filters the rest
        return compound.from_total(int(value), *compound.units(answer))
    if answer["type"] == "fraction":
        out["numerator"], out["denominator"] = value.numerator, value.denominator
        return out
    if answer["type"] == "decimal" or value.denominator != 1:
        # the answer's declared places (money: dp 2, so 5.25 is never shown as 5.2 -> $5.20)
        dp = answer.get("dp")
        own = next((k for k in range(4) if (value * 10**k).denominator == 1), 2)
        places = dp if isinstance(dp, int) else max(_places(answer.get("value")), own)
        if isinstance(dp, int) and own > dp:
            # a slip with more places than the question asks for, shown as the pupil wrote it
            # (18.46 for "18.462 to 1 decimal place"; EXA-198)
            places = out["dp"] = own
        out["type"] = "decimal" if answer["type"] != "quantity" else "quantity"
        out["value"] = round(float(value), places)
        if value.denominator == 1 and _kind(answer) != "money":
            out["value"] = int(value)  # a whole wrong answer reads "100 cm²", not "100.0 cm²"
            if isinstance(dp, int) and _value(answer).denominator != 1:
                out["dp"] = None  # nor "18.0" for a pupil's "18" (rounded to a whole number)
        elif _kind(answer) == "money" and value.denominator != 1:
            # cents on a whole-dollar answer: a 2-dp amount ("$19.80", never "$19.8")
            out["type"], out["dp"], out["value"] = "decimal", 2, round(float(value), 2)
    else:
        out["value"] = int(value)
    return out


def _places(v: object) -> int:
    s = str(v)
    return len(s.split(".")[1]) if "." in s else 0


# Units of a measure, where a whole answer may still be met by a 1-dp wrong answer (2.5 h,
# 52.5°); a plain count ("", items, people, ...) keeps whole-number distractors.
_MEASURES = frozenset(
    {"cm", "m", "km", "mm", "cm^2", "m^2", "cm^3", "m^3", "ml", "l", "g", "kg", "s", "min", "h"}
    | {"km/h", "m/s", "m/min", "l/min", "degrees", "%"}
)


def _plausible(
    v: Fraction, answer: Fraction, *, fraction: bool = False, kind: str = "", places: int = 2
) -> bool:
    """``kind``: ``"money"`` (2 dp always fine), ``"measure"`` (a whole answer allows 1 dp),
    ``"vouched"`` (a unitless number the solver's hook offers: up to 3 dp), else a count or
    plain number (a whole answer gets whole distractors). ``places``: how many decimal places
    a decimal answer's options may have (a solver's ``mcq_three_places``: 3, EXA-228)."""
    if v <= 0 or v == answer:
        return False
    if fraction:  # first: a fraction option is a proper-looking fraction, never "4/1" (EXA-133)
        return v.denominator != 1 and v.denominator <= 100
    if kind == "vouched":  # a solver's own decimal slip (1.984 for 19.84): up to 3 dp
        return (v * 1000).denominator == 1
    if answer.denominator == 1 and v.denominator != 1:
        if kind == "money":
            return (v * 100).denominator == 1
        if kind == "measure":
            return (v * 10).denominator == 1
        return False
    return (v * 10**places).denominator == 1


def _compound_prints(v: Fraction, answer: dict) -> bool:
    """A wrong total prints as a well-formed pair: whole, at least one of the larger unit and
    not a whole number of it (``3 h 0 min`` reads oddly; the answer never has one)."""
    b = compound.base(answer)
    return v.denominator == 1 and v >= b and v % b != 0


def _kind(answer: dict) -> str:
    unit = answer.get("unit") or ""
    if unit == "$":  # whole dollars or cents: a wrong answer may have cents, never 3 dp
        return "money"
    return "measure" if unit in _MEASURES else ""


def _hook(obj: dict) -> list[tuple[object, str]]:
    """What the solver's ``distractors(params, solution)`` hook returns, or ``[]``."""
    try:
        solver = get_solver(obj.get("blueprint_code") or "")
    except Exception:  # a sourced or unknown blueprint: no hook
        return []
    hook = getattr(solver, "distractors", None)
    params = obj.get("parameters")
    if hook is None or not isinstance(params, dict):
        return []
    return [(value, str(why)) for value, why in hook(params, solver.solve(params))]


def common_wrong_answers(obj: dict) -> list[tuple[Fraction, str]]:
    """The solver's own "common wrong answers" (an optional ``distractors(params, solution)``
    hook, see ``blueprints.base.Solver``): ``(value, why)`` pairs, best first. Each is a
    wrong answer a pupil really gives *in the answer's own quantity and unit*: forgetting a
    step, using the wrong total, the other person's share. ``[]`` when the solver has none,
    and for an answer in terms of π (its slips are expressions, see
    :func:`expression_wrong_answers`)."""
    out = []
    for value, why in _hook(obj):
        if isinstance(value, dict):
            continue
        out.append((value if isinstance(value, Fraction) else Fraction(str(value)), why))
    return out


def pi_key_prints(k: tuple[Fraction, Fraction], answer: tuple[Fraction, Fraction]) -> bool:
    """Whether an option ``(π coefficient, constant)`` is fair against the answer's: a π part
    (within 20 times of the answer's), no negative number, and not the answer itself."""
    return k != answer and k[1] >= 0 and answer[0] / 20 <= k[0] <= answer[0] * 20 and k[0] > 0


def _whole_letter(k: tuple[Fraction, Fraction], answer: tuple[Fraction, Fraction]) -> bool:
    """Whether an option ``(letter part, number)`` is fair against an answer in terms of a
    letter: whole numbers (``0.5n`` is not how a pupil writes it), a positive letter part
    within 20 times of the answer's."""
    return (
        k[0].denominator == 1
        and k[1].denominator == 1
        and k[0] > 0
        and answer[0] / 20 <= k[0] <= answer[0] * 20
    )


def expression_slip_prints(slip: dict, answer: dict) -> bool:
    """A solver's expression slip prints as an option: a well-formed expression in the
    answer's unit, not the answer, and fair against it: in terms of π
    (:func:`pi_key_prints`), or of the answer's letter (:func:`_whole_letter`)."""
    if (slip.get("unit") or "") != (answer.get("unit") or "") or not all(
        check_expression_consistency(slip).values()
    ):
        return False
    k, a = pi_parts(slip), pi_parts(answer)
    if a is not None:
        return k is not None and pi_key_prints(k, a)
    lk, la = letter_parts(slip), letter_parts(answer)
    return (
        lk is not None
        and la is not None
        and lk[0] == la[0]
        and lk[1:] != la[1:]
        and _whole_letter(lk[1:], la[1:])
    )


def expression_wrong_answers(obj: dict) -> list[tuple[dict, str]]:
    """The solver's common wrong answers to an answer in terms of π or of a letter:
    ``(expression, why)`` pairs, best first, kept only when they print
    (:func:`expression_slip_prints`)."""
    answer = obj["question"]["parts"][0]["answer"]
    return [
        (e, why)
        for e, why in _hook(obj)
        if isinstance(e, dict) and e.get("type") != "ratio" and expression_slip_prints(e, answer)
    ]


def ratio_wrong_answers(obj: dict) -> list[tuple[dict, str]]:
    """The solver's slips to a ratio answer (EXA-228): ``(ratio, why)`` pairs, best first, each
    once, with as many terms as the answer, every term above 0, and never equal to the answer
    in value (an unsimplified ``6 : 4`` is still a right ratio)."""
    parts = obj["question"]["parts"][0]["answer"]["parts"]
    out: list[tuple[dict, str]] = []
    for e, why in _hook(obj):
        if not (isinstance(e, dict) and e.get("type") == "ratio"):
            continue
        p = e["parts"]
        equal = all(p[i] * parts[0] == parts[i] * p[0] for i in range(len(p)))
        fresh = all(p != q["parts"] for q, _ in out)
        if len(p) == len(parts) and all(x > 0 for x in p) and not equal and fresh:
            out.append((e, why))
    return out


def pi_grid_sides(obj: dict) -> tuple[list[tuple[Fraction, str]], list[tuple[Fraction, str]]]:
    """For an answer ``aπ + b``: the wrong π parts and the wrong numbers, each ``(value, why)``,
    best first, unique, never the right one. The solver's slips that change one part only come
    first, then generic ones (the π part doubled or halved, or a near miss; the number left out or
    doubled).
    A π part is positive and within 20 times of ``a``, a number is not negative, so every
    option of the grid prints (:func:`pi_key_prints`)."""
    answer = obj["question"]["parts"][0]["answer"]
    k = pi_parts(answer)
    assert k is not None
    a, b = k
    pis: list[tuple[Fraction, str]] = []
    numbers: list[tuple[Fraction, str]] = []
    for e, why in expression_wrong_answers(obj):
        ea, eb = pi_parts(e) or k  # a printing slip is always in terms of π
        if eb == b and ea != a:
            pis.append((ea, why))
        elif ea == a and eb != b:
            numbers.append((eb, why))
    pis += [(2 * a, "doubled the π part"), (a / 2, "halved the π part")]
    step = Fraction(1) if a.denominator == 1 else Fraction(1, 2)
    pis += [(a + sign * n * step, "a near miss") for n in (1, 2, 3) for sign in (1, -1)]
    if b:
        numbers += [(Fraction(0), "left out the number part"), (2 * b, "doubled the number part")]

    def unique(side: list[tuple[Fraction, str]], fair) -> list[tuple[Fraction, str]]:
        seen: set[Fraction] = set()
        out = []
        for v, why in side:
            if v not in seen and fair(v):
                seen.add(v)
                out.append((v, why))
        return out

    return (
        unique(pis, lambda v: pi_key_prints((v, b), k)),
        unique(numbers, lambda v: pi_key_prints((a, v), k)),
    )


def option_places(three: bool, answer: Fraction) -> int:
    """Decimal places an option may have: 2, or 3 when the solver sets ``mcq_three_places``
    and the answer itself has 3 (3.045 kg; never 1.13 m, whose options keep 2, EXA-228)."""
    return 3 if three and (answer * 100).denominator != 1 else 2


def hook_value_prints(v: Fraction, answer_obj: dict, places: int = 2) -> bool:
    """Whether :func:`distractor_candidates` keeps a solver hook's value ``v`` for this answer:
    plausible, and (unless a fraction) within 20 times of it. ``blueprints.base.spread`` uses
    it to balance only the slips that will print."""
    answer = _value(answer_obj)
    is_fraction = answer_obj["type"] == "fraction"
    kind = _kind(answer_obj)
    # a solver's own hook vouches for a decimal slip on a whole answer (7.4 × 30: "22.2"); a
    # real slip far off the answer is a giveaway (24000 ℓ for 24 ℓ), 20x still keeps "the
    # distance in 1 hour" for a 12-hour journey
    near = is_fraction or answer / 20 <= v <= answer * 20
    if answer_obj["type"] == "compound":
        return near and v != answer and _compound_prints(v, answer_obj)
    return near and _plausible(
        v, answer, fraction=is_fraction, kind=kind or "vouched", places=places
    )


def distractor_candidates(obj: dict) -> list[tuple[Fraction, str]]:
    """Candidate wrong answers with the reason each is tempting, best first.

    1. The solver's common wrong answers (its hook), when it has one.
    2. Otherwise, stopping early: the worked solution's intermediate values within 8x of
       the answer (farther ones are usually another quantity).
    3. Near misses, doubling / halving, place value: the generic fallback, never short.
    """
    part = obj["question"]["parts"][0]
    answer_obj = part["answer"]
    answer = _value(answer_obj)
    is_fraction = answer_obj["type"] == "fraction"
    kind = _kind(answer_obj)
    whole_only = _solver_flag(obj, "mcq_whole", False)
    most = _solver_max(obj)
    printed = _printed_values(obj)
    places = option_places(_solver_flag(obj, "mcq_three_places", False), answer)
    out: list[tuple[Fraction, str]] = []

    def add(v: Fraction | None, why: str, *, vouched: bool = False) -> None:
        # a solver's own hook vouches for a decimal slip on a whole answer (7.4 × 30: "22.2")
        if v is None or not _plausible(
            v,
            answer,
            fraction=is_fraction,
            kind="vouched" if vouched and not kind else kind,
            places=places,
        ):
            return
        if whole_only and v.denominator != 1:  # e.g. whole hours of rental: never "3.5 h"
            return
        if most is not None and v > most:  # a share of a whole: never "152%" (EXA-198)
            return
        if v in printed:  # a number from the question itself (EXA-220)
            return
        if all(v != have for have, _ in out):
            out.append((v, why))

    hooked = common_wrong_answers(obj)
    for v, why in hooked:
        if most is not None and v > most:
            continue
        if hook_value_prints(v, answer_obj, places) and all(v != have for have, _ in out):
            out.append((v, why))

    if answer_obj["type"] == "compound":
        return out + _compound_fallback(answer, answer_obj, out)

    if is_fraction:
        n, d = answer.numerator, answer.denominator
        add(Fraction(d - n, d) if d > n else None, "the other part of the whole")
        add(Fraction(n, d - n) if d > n else None, "part : rest read as a fraction")
        add(Fraction(n + 1, d), "numerator one out")
        add(Fraction(n, d + 1), "denominator one out")
        add(Fraction(max(n - 1, 1), d), "numerator one out")
        add(Fraction(n + 1, d + 1), "one added to both")
        for k in range(2, 30):
            add(Fraction(n, d + k), "a near miss")
            if len(out) >= 8:
                break
        return out

    if not hooked:
        steps = part.get("solution_steps") or []
        for i in range(len(steps) - 2, -1, -1):  # the latest intermediate first
            mid = _eval(steps[i].get("expr") or "")
            if mid is not None and answer / 8 <= mid <= answer * 8:
                add(mid, f"stopped after step {i + 1}")
    step = max(Fraction(1), Fraction(10) ** (len(str(int(answer))) - 2))
    for v, why in (
        (answer + step, "a near miss"),
        (answer - step, "a near miss"),
        (answer * 2, "doubled"),
        (answer / 2, "halved"),
        (answer * 10, "a place-value slip"),
        (answer / 10, "a place-value slip"),
    ):
        add(v, why)
    for k in range(2, 50):  # never short of options, on both sides
        add(answer + k * step, "a near miss")
        add(answer - k * step, "a near miss")
        if len(out) >= 10:
            break
    return out


_UNIT_WORDS = {"min": "minutes", "g": "grams", "mℓ": "millilitres", "m": "metres"}
_UNIT_WORDS["cm"] = "centimetres"


def _compound_fallback(
    answer: Fraction, answer_obj: dict, have: list[tuple[Fraction, str]]
) -> list[tuple[Fraction, str]]:
    """Generic wrong totals for a two-unit answer, after the solver's own: one of the larger
    unit out each way, then near misses in the smaller unit (5 or 10 min, 50 or 100 g, ...)."""
    b = compound.base(answer_obj)
    big, small = (printed_unit(u) for u in compound.units(answer_obj))
    step = {60: 5, 100: 5, 1000: 50}[b] * (2 if answer > 4 * b else 1)
    out: list[tuple[Fraction, str]] = []
    seen = {v for v, _ in have}

    def add(v: Fraction, why: str) -> None:
        if v not in seen and v != answer and _compound_prints(v, answer_obj):
            seen.add(v)
            out.append((v, why))

    add(answer + b, f"1 {big} too many")
    add(answer - b, f"1 {big} too few")
    near = f"a near miss in the {_UNIT_WORDS.get(small, small)}"
    for k in range(1, 30):
        add(answer + k * step, near)
        add(answer - k * step, near)
        if len(out) >= 10:
            break
    return out


def distractor_values(obj: dict) -> list[Fraction]:
    """Candidate wrong answers, best first (the values of :func:`distractor_candidates`)."""
    return [v for v, _ in distractor_candidates(obj)]


def _gives_it_away(answer: Fraction, chosen: list[Fraction]) -> bool:
    """Guessable without the maths: the answer sits exactly between two other options,
    evenly (``7 / 8 / 9``) or by a factor (``14 / 28 / 56``), or it is the odd one out (the
    only whole number among decimals, or the only decimal)."""
    between = any(
        answer - a == b - answer or answer / a == b / answer
        for a in chosen
        for b in chosen
        if 0 < a < answer < b
    )
    # the odd one out: the only whole number among decimals, or the only decimal
    whole = answer.denominator == 1
    odd = len(chosen) == len(LABELS) - 1 and all((c.denominator == 1) != whole for c in chosen)
    return between or odd


def _solver_flag(obj: dict, name: str, default: bool) -> bool:
    """A solver's optional multiple-choice setting (``default`` for a sourced question)."""
    try:
        solver = get_solver(obj.get("blueprint_code") or "")
    except Exception:  # a sourced or unknown blueprint
        return default
    return bool(getattr(solver, name, default))


def _solver_max(obj: dict) -> Fraction | None:
    """A solver's optional ``mcq_max``: no option above it (a percentage of a whole, 100)."""
    try:
        most = getattr(get_solver(obj.get("blueprint_code") or ""), "mcq_max", None)
    except Exception:  # a sourced or unknown blueprint
        return None
    return None if most is None else Fraction(most)


def _printed_values(obj: dict) -> set[Fraction]:
    """Values no option may take: a solver's optional ``mcq_printed(params)``, the numbers
    its question prints (EXA-220: "1/2 + 1/4" never offers 1/4). Empty without the hook."""
    try:
        hook = getattr(get_solver(obj.get("blueprint_code") or ""), "mcq_printed", None)
    except Exception:  # a sourced or unknown blueprint
        return set()
    return {Fraction(v) for v in hook(obj.get("parameters") or {})} if hook else set()


def _ascending(obj: dict) -> bool:
    """Options print in ascending order unless the solver opts out (``mcq_ascending = False``:
    "which is the greatest?", whose answer would then always be (1) or (4))."""
    return _solver_flag(obj, "mcq_ascending", True)


# A numeric option as to_mcq weighs it: (order key, value for the give-away guard, text, reason).
_Option = tuple[Any, Fraction, str, str]


def _last_pick(answer: Any, chosen: list[Any], fits: list[_Option], rng: random.Random) -> _Option:
    """The last wrong option, picked so the answer's place in the ascending list varies.

    Options print in ascending order, so a solver whose common wrong answers all lie on one
    side of the answer would always put it first or last (a rate's "the amount in 1 unit" is
    always smaller). The first wrong options stay the best candidates; for the last one the
    seed picks one of the places the remaining candidates allow, then the best candidate that
    puts the answer there."""
    below = sum(c < answer for c in chosen)
    places = sorted({below + (f[0] < answer) for f in fits})
    place = rng.choice(places)
    return next(f for f in fits if below + (f[0] < answer) == place)


def mixed_text(v: Fraction) -> str:
    """A fraction option over 1 as PSLE prints it: a whole number, or a mixed number."""
    whole, rest = divmod(v.numerator, v.denominator)
    if rest == 0:
        return str(whole)
    return rf"\({whole}\frac{{{rest}}}{{{v.denominator}}}\)"


def _number_options(obj: dict, answer: dict) -> tuple[Fraction, list[_Option]]:
    """A numeric or fraction answer's order key and its candidate options, best first. A
    solver with ``mcq_mixed = True`` (EXA-220) prints a fraction option over 1 as a mixed
    number, as real papers do; its answer itself is a proper fraction, printed as before."""
    mixed = answer["type"] == "fraction" and _solver_flag(obj, "mcq_mixed", False)
    out: list[_Option] = []
    for v, reason in distractor_candidates(obj):
        shown = _with_value(answer, v)
        if _value(shown) != v:  # printed rounded: its reason would not match what is shown
            continue
        text = mixed_text(v) if mixed and v >= 1 else answer_text(shown)
        out.append((v, v, text, reason))
    return _value(answer), out


def _pi_options(obj: dict, answer: dict, rng: random.Random) -> list[tuple[dict, str]]:
    """The three wrong options to an answer ``aπ + b`` with their reasons (see the module
    docstring): the 2 × 2 grid, the seed picking the side of ``a`` and of ``b`` each wrong part
    lies on (any side the candidates allow, so the answer's place varies), the best candidate
    there. A pure-π answer with no wrong number gets three wrong π parts, as many below ``a`` as
    the seed picks."""
    k = pi_parts(answer)
    assert k is not None
    a, b = k
    unit = answer.get("unit") or ""
    pis, numbers = pi_grid_sides(obj)
    if not numbers:  # aπ alone, no number to vary: four π parts, the answer anywhere
        below = [p for p in pis if p[0] < a]
        above = [p for p in pis if p[0] > a]
        n = rng.choice([n for n in range(4) if n <= len(below) and 3 - n <= len(above)])
        return [(in_terms_of_pi(v, b, unit), why) for v, why in below[:n] + above[: 3 - n]]
    sides = [
        (p, q)
        for p in (True, False)
        for q in (True, False)
        if any((v < a) == p for v, _ in pis) and any((v < b) == q for v, _ in numbers)
    ]
    p_below, q_below = rng.choice(sides)
    pa, pwhy = next(x for x in pis if (x[0] < a) == p_below)
    nb, nwhy = next(x for x in numbers if (x[0] < b) == q_below)
    return [
        (in_terms_of_pi(a, nb, unit), nwhy),
        (in_terms_of_pi(pa, b, unit), pwhy),
        (in_terms_of_pi(pa, nb, unit), f"{pwhy}, and {nwhy}"),
    ]


# A grid candidate: (value, why, whether the solver's hook named it).
_Side = tuple[Fraction, str, bool]


def letter_grid_sides(obj: dict) -> tuple[list[_Side], list[_Side]]:
    """For an answer ``an + b`` in a letter: the wrong letter parts and the wrong numbers, each
    ``(value, why, hooked)``, best first, unique, never the right one. The solver's slips that
    change one part only come first, then generic near misses: on both sides of ``a`` (when ``a``
    is at least 2) and of ``b`` (when it is not 0: an answer ``dn`` takes the solver's slips, such
    as ``dn + d``, and ``dn + 1`` only when it has none). A letter part is a whole number of at
    least 1 (within 20 times of ``a``), a number is whole, so every option of the grid prints."""
    answer = obj["question"]["parts"][0]["answer"]
    k = letter_parts(answer)
    assert k is not None
    letter, a, b = k
    letters: list[_Side] = []
    numbers: list[_Side] = []
    for e, why in expression_wrong_answers(obj):
        _, ea, eb = letter_parts(e) or k  # a printing slip is always in the answer's letter
        if eb == b and ea != a:
            letters.append((ea, why, True))
        elif ea == a and eb != b:
            numbers.append((eb, why, True))
    near_letter = f"a near miss in the {letter} term"
    letters += [(a + d, near_letter, False) for d in (1, -1, 2, -2)]
    if b or not numbers:  # dn: no pupil writes dn - 1, so only above when the hook has none
        steps = (1, -1, 2, -2) if b else (1, 2)
        numbers += [(b + d, "a near miss in the number", False) for d in steps]

    def unique(side: list[_Side], fair) -> list[_Side]:
        seen: set[Fraction] = set()
        out = []
        for v, why, hooked in side:
            if v not in seen and fair(v):
                seen.add(v)
                out.append((Fraction(v), why, hooked))
        return out

    return (
        unique(letters, lambda v: v != a and _whole_letter((Fraction(v), b), (a, b))),
        unique(numbers, lambda v: v != b and Fraction(v).denominator == 1),
    )


def _letter_options(obj: dict, answer: dict, rng: random.Random) -> list[tuple[dict, str]]:
    """The three wrong options to an answer ``an + b`` with their reasons: a 2 × 2 grid like the
    π one, ``an + b'``, ``a'n + b`` and ``a'n + b'`` (:func:`letter_grid_sides`). Every letter
    part and every number is in exactly two options, so the answer does not share a part with
    all the others, and a sign (a minus, or no number at all) is never the answer's alone.

    The seed picks the side of ``a`` and of ``b`` each wrong part lies on (any side the
    candidates allow), so the answer is no fixed corner of the grid ("the smallest of both").
    On those sides it takes the best pair whose corner ``a'n + b'`` has an honest reason: one the
    solver names for that very expression; else the two reasons joined, when at most one is the
    solver's or the solver declares ``mcq_slips_per_part`` (each of its one-part slips names only
    its own part's change: "did not multiply 7 by 2", never "multiplied only the n term by 2",
    which also describes the 7). So the corner never contradicts itself."""
    k = letter_parts(answer)
    assert k is not None
    letter, a, b = k
    unit = answer.get("unit") or ""
    letters, numbers = letter_grid_sides(obj)
    below_a = rng.choice(sorted({v < a for v, _, _ in letters}))
    below_b = rng.choice(sorted({v < b for v, _, _ in numbers}))
    named = {letter_parts(e): why for e, why in expression_wrong_answers(obj)}
    per_part = _solver_flag(obj, "mcq_slips_per_part", False)
    sides = [(below_a, below_b), (below_a, not below_b), (not below_a, below_b)]
    for strict in (True, False):  # not strict: only if no side has an honest corner at all
        for side_a, side_b in sides:
            ls = [x for x in letters if (x[0] < a) == side_a]
            ns = [x for x in numbers if (x[0] < b) == side_b]
            pairs = ((i, j) for i in range(len(ls)) for j in range(len(ns)))
            for i, j in sorted(pairs, key=lambda p: (sum(p), p)):
                (la, lwhy, lhook), (nb, nwhy, nhook) = ls[i], ns[j]
                both = named.get((letter, la, nb))
                if both is None and (not (lhook and nhook) or per_part or not strict):
                    both = f"{lwhy}, and {nwhy}"
                if both is not None:
                    return [
                        (linear(letter, a, nb, unit), nwhy),
                        (linear(letter, la, b, unit), lwhy),
                        (linear(letter, la, nb, unit), both),
                    ]
    raise AssertionError("every side has a candidate")  # a near miss on each side of a


def to_mcq(obj: dict, seed: int) -> dict:
    """A four-option multiple-choice copy of ``obj`` (see the module docstring)."""
    if not convertible(obj):
        raise EditNotApplicable(
            "to-mcq",
            "only a generated question with a numeric or ratio answer, or one in terms of π or a "
            "letter",
        )
    if obj.get("validation", {}).get("checks", {}).get("representation") == "decimals":
        raise EditNotApplicable("to-mcq", "not a question shown in decimals")
    out = copy.deepcopy(obj)
    part = out["question"]["parts"][0]
    answer = part["answer"]
    correct_text = answer_text(answer)
    rng = random.Random(f"mcq|{obj['id']}|{seed}")
    if answer["type"] == "expression" and pi_parts(answer) is None:  # in terms of a letter
        letter_wrong = _letter_options(obj, answer, rng)
        texts = [correct_text, *(answer_text(e) for e, _ in letter_wrong)]
        rng.shuffle(texts)
        return _with_options(out, texts, correct_text, {answer_text(e): w for e, w in letter_wrong})
    if answer["type"] == "ratio":  # the solver's slips, in a seeded order (EXA-228)
        ratio_wrong = ratio_wrong_answers(obj)[: len(LABELS) - 1]
        assert len(ratio_wrong) == len(LABELS) - 1, (obj["id"], ratio_wrong)
        texts = [correct_text, *(answer_text(e) for e, _ in ratio_wrong)]
        rng.shuffle(texts)
        return _with_options(out, texts, correct_text, {answer_text(e): w for e, w in ratio_wrong})
    if answer["type"] == "expression":  # in terms of π: the 2 × 2 grid
        wrong = _pi_options(obj, answer, rng)
        keys = {answer_text(e): pi_parts(e) or (0, 0) for e, _ in [(answer, ""), *wrong]}
        texts = sorted(keys, key=lambda t: keys[t])  # by the π part, then the number
        return _with_options(out, texts, correct_text, {answer_text(e): w for e, w in wrong})

    value, candidates = _number_options(obj, answer)
    weight = value
    ascending = _ascending(obj)
    texts = [correct_text]
    why: dict[str, str] = {}
    chosen: list[Any] = []  # order keys
    weights: list[Fraction] = []
    for strict in (True, False):  # avoid a give-away set when the candidates allow it
        fits: list[_Option] = []
        for cand in candidates:
            v, w, t, reason = cand
            if t in texts or (strict and _gives_it_away(weight, [*weights, w])):
                continue
            if len(texts) < len(LABELS) - 1:
                texts.append(t)
                why[t] = reason
                chosen.append(v)
                weights.append(w)
            elif all(t != f[2] for f in fits):
                fits.append(cand)
        if fits:  # the last wrong option: see _last_pick
            v, w, t, reason = _last_pick(value, chosen, fits, rng) if ascending else fits[0]
            texts.append(t)
            why[t] = reason
            chosen.append(v)
            weights.append(w)
        if len(texts) == len(LABELS):
            break
    assert len(texts) == len(LABELS), texts

    if ascending:
        # as real papers list numeric options (about 36 of 40 in the 2025 prelims): every
        # option here is a number in the answer's own unit and form
        texts = [t for _, t in sorted(zip([value, *chosen], texts, strict=True))]
    else:
        rng.shuffle(texts)
    return _with_options(out, texts, correct_text, why)


def _with_options(out: dict, texts: list[str], correct_text: str, why: dict[str, str]) -> dict:
    """``out`` with its only part answered by the options ``texts`` in print order, and a
    marking scheme naming why each wrong one is tempting."""
    part = out["question"]["parts"][0]
    options = [{"label": label, "text": text} for label, text in zip(LABELS, texts, strict=True)]
    correct = LABELS[texts.index(correct_text)]
    part["answer"] = {"type": "choice", "options": options, "correct": correct}
    marks = part["marks"]
    wrong = "; ".join(f"({o['label']}) {why[o['text']]}" for o in options if o["text"] in why)
    part["marking_scheme"] = [
        {
            "mark": marks,
            "type": "A",
            "description": f"Correct option ({correct}). Wrong options: {wrong}.",
        }
    ]
    return out


def correct_option_text(answer: dict) -> str | None:
    """The text of a choice answer's correct option (exact, as stored)."""
    return next(
        (o.get("text") for o in answer.get("options", []) if o.get("label") == answer["correct"]),
        None,
    )

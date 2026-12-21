"""Independent correctness authority for the EXA-220 one-mark Fractions blueprints.

Every check reads the **printed question** (the numbers and the KaTeX fractions in its text),
never the solver's params or intermediates, and re-derives the answer another way:

* fractions_of_set     — deal the set out into ``d`` equal groups, one object at a time, and
                         count the objects in ``n`` of the groups.
* fractions_equivalent — try every whole number for the "?" and keep those that make the two
                         sides equal (cross-multiplied); exactly one may, and it is the answer.
* fractions_compute    — the textbook formulas on integers (a/b ± c/d = (ad ± cb)/bd,
                         a/b × c/d = ac/bd), then reduced by the gcd; the answer must be that
                         fraction, proper and in its simplest form.
* fractions_divide     — keep-change-flip on integers (a/b ÷ c/d = ad/bc), reduced by the gcd.

Two input sources: Hypothesis draws params from each blueprint's parameter space and builds
the object via :func:`strategies.build_object`; a seed sweep runs the real pipeline.
"""

from __future__ import annotations

import re
from math import gcd

from exam_engine import generate
from hypothesis import given
from hypothesis import strategies as st
from invariants import single_part_answer
from strategies import build_object

SWEEP = range(1, 301)
_FRAC = r"\\frac\{(\d+)\}\{(\d+)\}"


def _text(obj: dict) -> str:
    q = obj["question"]
    return " ".join(t for t in (q.get("stem"), q["parts"][0].get("text")) if t)


def _fraction_answer(obj: dict) -> tuple[int, int]:
    answer = single_part_answer(obj)
    assert answer["type"] == "fraction"
    return answer["numerator"], answer["denominator"]


def _reduced(n: int, d: int) -> tuple[int, int]:
    g = gcd(n, d)
    return n // g, d // g


def _coprimes(d: int) -> list[int]:
    return [k for k in range(1, d) if gcd(k, d) == 1]


# --------------------------------------------------------------------------- of a set


def check_of_set(obj: dict) -> None:
    text = _text(obj)
    m = re.fullmatch(
        r"(?:There are|A stamp album has|A box holds|A necklace has) (\d+) "
        r"(\w+)(?: in a (?:bag|hall))?\. \\\(" + _FRAC + r"\\\) of (?:them|the \w+) are "
        r"([\w ]+)\. How many ([\w ]+) (?:are there)\?",
        text,
    )
    assert m, text
    whole, n, d = int(m[1]), int(m[3]), int(m[4])
    assert 0 < n < d and gcd(n, d) == 1 and n >= 2, text
    groups: list[list[int]] = [[] for _ in range(d)]
    for obj_no in range(whole):  # deal them out
        groups[obj_no % d].append(obj_no)
    assert len({len(g) for g in groups}) == 1, "the set does not split into equal groups"
    counted = sum(len(g) for g in groups[:n])
    answer = single_part_answer(obj)
    assert answer["type"] == "integer" and answer["value"] == counted, text


@st.composite
def of_set_params(draw) -> dict:
    d = draw(st.sampled_from([3, 4, 5, 6, 7, 8, 9, 10, 12]))
    n = draw(st.sampled_from([k for k in _coprimes(d) if k >= 2]))
    k = draw(st.integers(3, 120 // d))
    return {
        "context": draw(st.sampled_from(["marbles", "pupils", "stamps", "apples", "beads"])),
        "whole": d * k,
        "numerator": n,
        "denominator": d,
    }


@given(params=of_set_params())
def test_of_set_answer_is_n_of_d_equal_groups(params):
    check_of_set(build_object("fractions_of_set", params))


def test_of_set_seed_sweep():
    for seed in SWEEP:
        check_of_set(generate("fractions_of_set", seed))


# --------------------------------------------------------------------------- equivalent


def check_equivalent(obj: dict) -> None:
    text = _text(obj)
    m = re.fullmatch(r"What is the missing number\? \\\((.*)\\\)", text)
    assert m, text
    left, right = m[1].split(" = ")
    lm = re.fullmatch(r"(\d*)" + _FRAC, left)
    rm = re.fullmatch(r"\\frac\{(\d+|\?)\}\{(\d+|\?)\}", right)
    assert lm and rm, text
    w, a, b = int(lm[1] or 0), int(lm[2]), int(lm[3])
    assert 0 < a < b, text

    def holds(x: int) -> bool:
        top = x if rm[1] == "?" else int(rm[1])
        bottom = x if rm[2] == "?" else int(rm[2])
        return (w * b + a) * bottom == top * b  # cross-multiplied

    assert (rm[1] == "?") != (rm[2] == "?"), text  # exactly one blank
    fits = [x for x in range(1, 1000) if holds(x)]
    assert len(fits) == 1, (text, fits)
    answer = single_part_answer(obj)
    assert answer["type"] == "integer" and answer["value"] == fits[0], text


@st.composite
def equivalent_params(draw) -> dict:
    template = draw(st.sampled_from(["numerator", "denominator", "mixed"]))
    d = draw(st.integers(3, 12))
    n = draw(st.sampled_from(_coprimes(d)))
    if template == "mixed":
        return {
            "template": template,
            "numerator": n,
            "denominator": d,
            "k": 1,
            "whole": draw(st.integers(1, 9)),
        }
    k = draw(st.integers(2, min(9, 99 // d)))
    return {"template": template, "numerator": n, "denominator": d, "k": k, "whole": 0}


@given(params=equivalent_params())
def test_equivalent_missing_number_is_the_only_one_that_fits(params):
    check_equivalent(build_object("fractions_equivalent", params))


def test_equivalent_seed_sweep():
    seen = set()
    for seed in SWEEP:
        obj = generate("fractions_equivalent", seed)
        check_equivalent(obj)
        seen.add(obj["parameters"]["template"])
    assert seen == {"numerator", "denominator", "mixed"}


# --------------------------------------------------------------------------- compute


def _parse_operation(text: str) -> tuple[int, int, str, int, int]:
    m = re.fullmatch(
        r"Find the value of \\\(" + _FRAC + r" (\+|-|\\times|\\div) (?:" + _FRAC + r"|(\d+))\\\)\. "
        r"Give your answer in its simplest form\.",
        text,
    )
    assert m, text
    a, b, op = int(m[1]), int(m[2]), m[3]
    c, d = (int(m[4]), int(m[5])) if m[4] else (int(m[6]), 1)
    return a, b, op, c, d


def check_compute(obj: dict) -> None:
    text = _text(obj)
    a, b, op, c, d = _parse_operation(text)
    assert 0 < a < b and 0 < c < d, text  # two proper fractions
    if op == "+":
        expected = _reduced(a * d + c * b, b * d)
    elif op == "-":
        expected = _reduced(a * d - c * b, b * d)
    else:
        assert op == r"\times", text
        expected = _reduced(a * c, b * d)
    if op in ("+", "-"):
        assert b != d and (b % d == 0 or d % b == 0), text  # related denominators (P5)
    num, den = _fraction_answer(obj)
    assert (num, den) == expected, text
    assert 0 < num < den and gcd(num, den) == 1, text


@st.composite
def compute_params(draw) -> dict:
    op = draw(st.sampled_from(["add", "subtract", "multiply"]))
    if op == "multiply":
        d1, d2 = draw(st.integers(2, 9)), draw(st.integers(2, 9))
    else:
        small = draw(st.integers(2, 6))
        big = small * draw(st.integers(2, 4))
        d1, d2 = draw(st.permutations([small, big]))
    n1, n2 = draw(st.sampled_from(_coprimes(d1))), draw(st.sampled_from(_coprimes(d2)))
    return {"op": op, "first": [n1, d1], "second": [n2, d2]}


@given(params=compute_params())
def test_compute_answer_is_the_textbook_formula_reduced(params):
    check_compute(build_object("fractions_compute", params))


def test_compute_seed_sweep():
    seen = set()
    for seed in SWEEP:
        obj = generate("fractions_compute", seed)
        check_compute(obj)
        seen.add(obj["parameters"]["op"])
    assert seen == {"add", "subtract", "multiply"}


# --------------------------------------------------------------------------- divide


def check_divide(obj: dict) -> None:
    text = _text(obj)
    a, b, op, c, d = _parse_operation(text)
    assert op == r"\div", text
    assert 0 < a < b, text
    if d > 1:
        assert 0 < c < d and a * d < c * b, text  # by a bigger proper fraction
    num, den = _fraction_answer(obj)
    assert (num, den) == _reduced(a * d, b * c), text  # keep, change, flip
    assert 0 < num < den and gcd(num, den) == 1, text


@st.composite
def divide_params(draw) -> dict:
    kind = draw(st.sampled_from(["by_whole", "by_fraction"]))
    d1 = draw(st.integers(2, 9))
    n1 = draw(st.sampled_from(_coprimes(d1)))
    if kind == "by_whole":
        second = [draw(st.integers(2, 9)), 1]
    else:
        d2 = draw(st.integers(2, 9))
        second = [draw(st.sampled_from(_coprimes(d2))), d2]
    return {"kind": kind, "first": [n1, d1], "second": second}


@given(params=divide_params())
def test_divide_answer_is_keep_change_flip(params):
    check_divide(build_object("fractions_divide", params))


def test_divide_seed_sweep():
    seen = set()
    for seed in SWEEP:
        obj = generate("fractions_divide", seed)
        check_divide(obj)
        seen.add(obj["parameters"]["kind"])
    assert seen == {"by_whole", "by_fraction"}

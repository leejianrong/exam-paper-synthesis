"""Independent correctness authority for ``measurement_order`` (EXA-196).

The check reads the *printed* question and options. Each measurement ("1.2 kg", "1050 g",
"\\(1\\frac{1}{4}\\) kg", "1 kg 50 g", the same in km/m and ℓ/mℓ) is turned into the smaller
unit by a parser written here, with exact fractions. Then:

* the four measurements of the stem are all different;
* the correct option lists exactly those four, each one strictly beyond the one before it in
  the asked direction ("from the lightest": each heavier than the last);
* every other option lists the same four in an order that is *not* that one.

``solve`` is never called. Inputs: a seed sweep through the real pipeline, and Hypothesis
params via :func:`strategies.build_object`.
"""

from __future__ import annotations

import re
from fractions import Fraction

from exam_engine import generate
from hypothesis import given
from hypothesis import strategies as st
from invariants import single_part_answer
from strategies import build_object

SWEEP = range(1, 301)
BIG = {"kg": "g", "km": "m", "ℓ": "mℓ"}
SMALL = set(BIG.values())
WAY = {
    "lightest": 1,
    "shortest": 1,
    "smallest": 1,
    "heaviest": -1,
    "longest": -1,
    "greatest": -1,
}


def amount(text: str) -> tuple[Fraction, str]:
    """A printed measurement in the smaller unit, and that unit."""
    m = re.fullmatch(r"(\d+) (kg|km|ℓ) (\d+) (g|m|mℓ)", text)
    if m:
        assert BIG[m[2]] == m[4], text
        return Fraction(int(m[1]) * 1000 + int(m[3])), m[4]
    m = re.fullmatch(r"\\\((\d*)\\frac\{(\d+)\}\{(\d+)\}\\\) (kg|km|ℓ)", text)
    if m:
        return (int(m[1] or 0) + Fraction(int(m[2]), int(m[3]))) * 1000, BIG[m[4]]
    m = re.fullmatch(r"(\d+(?:\.\d+)?) (kg|km|ℓ|g|m|mℓ)", text)
    assert m, text
    if m[2] in SMALL:
        return Fraction(m[1]), m[2]
    return Fraction(m[1]) * 1000, BIG[m[2]]


def check(obj: dict) -> None:
    text = obj["question"]["parts"][0]["text"]
    m = re.fullmatch(r"Arrange (.+), (.+), (.+) and (.+) in order, starting from the (\w+)\.", text)
    assert m, text
    listed = [m[i] for i in range(1, 5)]
    way = WAY[m[5]]
    read = [amount(t) for t in listed]
    assert len({u for _, u in read}) == 1  # one kind of measure
    values = {t: v for t, (v, _) in zip(listed, read, strict=True)}
    assert len(set(values.values())) == 4

    answer = single_part_answer(obj)
    options = {o["label"]: o["text"].split(", ") for o in answer["options"]}
    assert [o["label"] for o in answer["options"]] == ["1", "2", "3", "4"]
    assert len({tuple(v) for v in options.values()}) == 4

    def in_order(seq: list[str]) -> bool:
        return all(way * (values[b] - values[a]) > 0 for a, b in zip(seq, seq[1:], strict=False))

    for label, seq in options.items():
        assert sorted(seq) == sorted(listed), (label, seq, listed)
        assert in_order(seq) == (label == answer["correct"]), (text, label, seq)


def test_seed_sweep_through_the_real_sampler():
    kinds, places = set(), set()
    for seed in SWEEP:
        obj = generate("measurement_order", seed)
        check(obj)
        kinds.add(obj["question"]["parts"][0]["text"].split()[-1])
        places.add(obj["question"]["parts"][0]["answer"]["correct"])
    assert kinds == {f"{w}." for w in WAY}
    assert places == {"1", "2", "3", "4"}


@st.composite
def params(draw) -> dict:
    whole = draw(st.integers(1, 4))
    forms = draw(st.permutations(["decimal", "small", "fraction", "compound"]))
    amounts = []
    for form in forms:
        if form == "fraction":
            den = draw(st.sampled_from([2, 4, 5, 8]))
            num = draw(
                st.sampled_from([k for k in range(1, den) if Fraction(k, den).denominator == den])
            )
            amounts.append(whole * 1000 + 1000 * num // den)
        elif form == "decimal":
            amounts.append(whole * 1000 + 10 * draw(st.integers(1, 99)))
        elif form == "compound":
            amounts.append(whole * 1000 + draw(st.integers(1, 999)))
        else:
            amounts.append(whole * 1000 + draw(st.integers(-200, 900)))
    return {
        "kind": draw(st.sampled_from(["mass", "length", "volume"])),
        "order": draw(st.sampled_from(["asc", "desc"])),
        "amounts": amounts,
        "forms": list(forms),
        "arrangement": list(draw(st.permutations([0, 1, 2, 3]))),
    }


@given(p=params())
def test_orders_drawn_by_hypothesis(p):
    check(build_object("measurement_order", p))

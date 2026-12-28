"""Independent correctness authority for ``ratio_simplify`` and ``ratio_share`` (EXA-228).

Every check reads the **printed question**, never the solver's params or intermediates:

* ratio_simplify — finds the number printed before each noun the question compares (the rest
  of a set by subtraction; a measure such as "1 m 20 cm" changed to cm with its own table),
  then checks the answer is in proportion to them term by term (cross-multiplied) and that no
  whole number above 1 divides every term.
* ratio_share    — deals the printed sum out one round at a time (a dollars to the first, b to
  the second, c to the third) until nothing is left, then reads off the share or the
  difference the question asks for.

Two input sources: Hypothesis draws params from each blueprint's parameter space and builds
the object via :func:`strategies.build_object`; a seed sweep runs the real pipeline.
"""

from __future__ import annotations

import re

from exam_engine import generate
from hypothesis import given
from hypothesis import strategies as st
from invariants import single_part_answer
from strategies import build_object

SWEEP = range(1, 301)
_SMALL = {"m": ("cm", 100), "kg": ("g", 1000), "ℓ": ("mℓ", 1000)}


def _text(obj: dict) -> str:
    return obj["question"]["parts"][0]["text"]


def _in_small_unit(measure: str) -> int:
    """``1 m 20 cm`` -> 120, ``2 kg`` -> 2000, ``400 mℓ`` -> 400."""
    total = 0
    for amount, unit in re.findall(r"(\d+) (cm|mℓ|m|kg|g|ℓ)\b", measure):
        total += int(amount) * (_SMALL[unit][1] if unit in _SMALL else 1)
    return total


def _compared(text: str) -> list[int]:
    """The quantities the question compares, in the order it names them."""
    m = re.search(r"What is the ratio of the number of (.+)\?", text)
    rest = re.search(r"There are (\d+) .*?(\d+) of them are (\w+)", text)
    if m and rest:  # a part and the rest of the set: "There are 30 pens ... 12 of them are blue"
        first, second = m[1].split(" to the number of ")
        assert rest[3] in first.split() and rest[3] not in second.split(), text
        return [int(rest[2]), int(rest[1]) - int(rest[2])]
    if m:
        nouns = m[1].split(" to the number of ")
        return [int(re.search(rf"(\d+) {re.escape(noun)}\b", text)[1]) for noun in nouns]
    # two measures in mixed units: the first and second amounts in the stem
    amounts = re.findall(r"(\d+ (?:m|kg|ℓ)(?: \d+ (?:cm|g|mℓ))?|\d+ (?:cm|g|mℓ))\b", text)
    assert len(amounts) == 2, text
    first, second = (_in_small_unit(a) for a in amounts)
    assert first > second > 0, text
    return [first, second]


def check_simplify(obj: dict) -> None:
    text = _text(obj)
    assert text.endswith("Give your answer in its simplest form."), text
    q = _compared(text)
    answer = single_part_answer(obj)
    assert answer["type"] == "ratio", text
    p = answer["parts"]
    assert len(p) == len(q) and all(x > 0 for x in p), (text, p)
    assert all(p[i] * q[0] == p[0] * q[i] for i in range(len(q))), (text, p, q)
    assert not any(all(x % d == 0 for x in p) for d in range(2, min(p) + 1)), (text, p)
    assert p != q or min(q) == 1, "nothing was simplified"  # the printed numbers share a factor


@st.composite
def simplify_params(draw) -> dict:
    template = draw(st.sampled_from(["two", "three", "rest", "units"]))
    terms = draw(st.lists(st.integers(1, 9), min_size=3, max_size=3, unique=True))
    terms = terms[: 3 if template == "three" else 2]
    if template == "units":
        kind, base, step = draw(
            st.sampled_from([("length", 100, 5), ("mass", 1000, 50), ("volume", 1000, 50)])
        )
        k = step * draw(st.integers(2, 400 // step))
        values = [t * k for t in terms]
        return {"template": template, "context": kind, "values": values}
    k = draw(st.integers(2, 12))
    values = [t * k for t in terms]
    contexts = {
        "two": ["marbles", "bus", "stamps", "pond"],
        "three": ["florist", "fruit", "library"],
        "rest": ["hall", "pens", "cars"],
    }[template]
    if template == "rest":
        values = [sum(values), values[0]]
    return {"template": template, "context": draw(st.sampled_from(contexts)), "values": values}


@given(params=simplify_params())
def test_simplify_answer_is_in_proportion_and_lowest_terms(params):
    check_simplify(build_object("ratio_simplify", params))


def test_simplify_seed_sweep():
    seen = set()
    for seed in SWEEP:
        obj = generate("ratio_simplify", seed)
        check_simplify(obj)
        seen.add(obj["parameters"]["template"])
    assert seen == {"two", "three", "rest", "units"}


# --------------------------------------------------------------------------- share

_SHARE = re.compile(
    r"(.+), (.+) and (.+) shared \$(\d+) in the ratio (\d) : (\d) : (\d)\. "
    r"How much (?:more )?money did (.+?) get(?: than (.+))?\?"
)


def check_share(obj: dict) -> None:
    text = _text(obj)
    m = _SHARE.fullmatch(text)
    assert m, text
    names = [m[1], m[2], m[3]]
    total = int(m[4])
    ratio = [int(m[5]), int(m[6]), int(m[7])]
    got = [0, 0, 0]
    left = total
    while left > 0:  # deal one round: a, b and c dollars
        assert left >= sum(ratio), "the sum does not share out in whole dollars"
        for i, r in enumerate(ratio):
            got[i] += r
        left -= sum(ratio)
    who = names.index(m[8])
    expected = got[who] if m[9] is None else got[who] - got[names.index(m[9])]
    answer = single_part_answer(obj)
    assert answer == {"type": "quantity", "value": expected, "unit": "$"}, text
    assert expected > 0
    spec = obj["question"]["parts"][0]["diagram"]  # the key's bar model: a bar per person
    assert [(b["label"], b["units"]) for b in spec["bars"]] == list(zip(names, ratio, strict=True))


@st.composite
def share_params(draw) -> dict:
    ratio = draw(st.lists(st.integers(1, 9), min_size=3, max_size=3, unique=True))
    unit = draw(st.integers(2, 3000 // sum(ratio)))
    ask = draw(st.sampled_from(["share", "difference"]))
    who, other = draw(st.permutations([0, 1, 2]))[:2]
    if ask == "difference" and ratio[who] < ratio[other]:
        who, other = other, who
    return {
        "names": ["Aisha", "Ben", "Chloe"],
        "ratio": ratio,
        "total": max(sum(ratio) * unit, 20),
        "ask": ask,
        "who": who,
        "other": other,
    }


@given(params=share_params())
def test_share_answer_is_dealt_out_round_by_round(params):
    check_share(build_object("ratio_share", params))


def test_share_seed_sweep():
    seen = set()
    for seed in SWEEP:
        obj = generate("ratio_share", seed)
        check_share(obj)
        seen.add(obj["parameters"]["ask"])
    assert seen == {"share", "difference"}

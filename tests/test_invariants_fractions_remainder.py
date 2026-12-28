"""Independent correctness authority for ``fractions_remainder`` (EXA-228).

Reads the **printed question** (the money and the two KaTeX fractions), never the solver's
params, and works in equal units the way a model drawing does: with fractions a/b then c/d of
the rest, cut the money into b × d units; the first purchase is a × d units, the rest
(b − a) × d, the second purchase (b − a) × c and what is left (b − a) × (d − c). The money at
first, given what is left, is found by trying every whole number of dollars.
"""

from __future__ import annotations

import re
from fractions import Fraction

from exam_engine import generate
from invariants import single_part_answer

SWEEP = range(1, 301)
_FRAC = r"\\\(\\frac\{(\d)\}\{(\d)\}\\\)"
_STORY = re.compile(
    rf"(?P<name>.+?) (?:had \$(?P<total>\d+)|had some money)\. (?P=name) spent {_FRAC} of the "
    rf"money on (?P<first>.+?) and {_FRAC} of the remaining money on (?P<second>.+?)\. "
    r"(?:(?P=name) had \$(?P<left>\d+) left\. )?(?P<ask>.+)"
)


def check(obj: dict) -> None:
    text = obj["question"]["parts"][0]["text"]
    m = _STORY.fullmatch(text)
    assert m, text
    a, b, c, d = (int(x) for x in m.groups()[2:4] + m.groups()[5:7])
    assert 0 < a < b and 0 < c < d, text
    answer = single_part_answer(obj)
    assert answer["type"] == "quantity" and answer["unit"] == "$", text
    if m["total"]:
        unit = Fraction(int(m["total"]), b * d)  # one of the b × d equal units
        units = {
            f"How much money did {m['name']} have left?": (b - a) * (d - c),
            f"How much did the {m['second'].split(' ', 1)[1]} cost?": (b - a) * c,
        }[m["ask"]]
        assert answer["value"] == units * unit > 0, text
    else:
        left = int(m["left"])
        assert m["ask"] == f"How much money did {m['name']} have at first?", text
        found = [t for t in range(1, left * b * d + 1) if t * (b - a) * (d - c) == left * b * d]
        assert answer["value"] == found[0], text


def test_seed_sweep():
    seen = set()
    for seed in SWEEP:
        obj = generate("fractions_remainder", seed)
        check(obj)
        seen.add(obj["parameters"]["ask"])
    assert seen == {"left", "second", "total"}

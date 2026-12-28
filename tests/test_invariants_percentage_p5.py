"""Independent correctness authority for ``percentage_of``, ``percentage_discount`` and
``percentage_interest`` (EXA-228).

Every check reads the **printed question** (its numbers and words), never the solver's params
or intermediates, and re-derives the answer another way, in whole cents or by search:

* percentage_of       — "x% of N": the part p must satisfy 100p = xN; "what percentage": try
                        every whole percentage from 0 to 100 and keep the one whose share of N
                        is the printed part. The answer's unit is the stem's.
* percentage_discount — the sale price: try every whole-dollar price below the usual one and
                        keep the one whose discount is x% of the usual price; the percentage:
                        search as above; with GST: the sale price in cents, then 9% of it in
                        cents added (109 cents on every dollar).
* percentage_interest — in cents: r% of $D is r × D cents; the amount adds it; the rate is
                        found by search over 1% to 20%.

Seed sweeps run the real pipeline over every ask.
"""

from __future__ import annotations

import re
from fractions import Fraction

from exam_engine import generate
from invariants import single_part_answer

SWEEP = range(1, 301)
_UNITS = {"g": "g", "mℓ": "ml", "ℓ": "l"}


def _text(obj: dict) -> str:
    return obj["question"]["parts"][0]["text"]


def _cents(answer: dict) -> int:
    assert answer["unit"] == "$"
    if answer["type"] == "decimal":
        assert answer["dp"] == 2
    return round(Fraction(str(answer["value"])) * 100)


def _money(text: str) -> list[int]:
    """Every $ amount in ``text`` in cents."""
    return [round(Fraction(a) * 100) for a in re.findall(r"\$(\d+(?:\.\d\d)?)", text)]


# --------------------------------------------------------------------------- of


def check_of(obj: dict) -> None:
    text = _text(obj)
    answer = single_part_answer(obj)
    whole_m = re.search(r"(?:are|holds|has) (\d+) ?(g|mℓ|ℓ)? ", text)
    assert whole_m, text
    whole, unit = int(whole_m[1]), _UNITS.get(whole_m[2] or "", "")
    of = re.search(r"(\d+)% of (?:them|the \w+)", text)
    if of:
        assert answer["type"] == "integer" and answer["unit"] == unit, text
        assert answer["value"] * 100 == int(of[1]) * whole, text
        return
    part = int(re.search(r"\. (\d+) ?(?:g|mℓ|ℓ)? of (?:them|the \w+)", text)[1])
    assert "What percentage" in text, text
    found = [p for p in range(101) if p * whole == 100 * part]
    assert answer == {"type": "integer", "value": found[0], "unit": "%"}, text


def test_of_seed_sweep():
    seen = set()
    for seed in SWEEP:
        obj = generate("percentage_of", seed)
        check_of(obj)
        seen.add((obj["parameters"]["ask"], obj["parameters"]["context"]))
    assert len(seen) == 10  # both asks in every context


# --------------------------------------------------------------------------- discount


def check_discount(obj: dict) -> None:
    text = _text(obj)
    answer = single_part_answer(obj)
    money = _money(text)
    usual = money[0]
    if "GST" in text:
        p = int(re.search(r"discount of (\d+)%", text)[1])
        assert re.search(r"Then 9% GST is charged on the sale price", text), text
        sale = usual * (100 - p) // 100
        assert sale * 100 == usual * (100 - p)  # whole cents
        assert _cents(answer) * 100 == sale * 109, text
    elif "What percentage discount" in text:
        sale = money[1]
        found = [p for p in range(101) if usual * p == (usual - sale) * 100]
        assert answer == {"type": "integer", "value": found[0], "unit": "%"}, text
    else:
        p = int(re.search(r"discount of (\d+)%", text)[1])
        found = [s for s in range(0, usual, 100) if (usual - s) * 100 == usual * p]
        assert len(found) == 1, text
        assert _cents(answer) == found[0], text


def test_discount_seed_sweep():
    seen = set()
    for seed in SWEEP:
        obj = generate("percentage_discount", seed)
        check_discount(obj)
        seen.add(obj["parameters"]["ask"])
    assert seen == {"sale", "percent", "gst"}


# --------------------------------------------------------------------------- interest


def check_interest(obj: dict) -> None:
    text = _text(obj)
    answer = single_part_answer(obj)
    money = _money(text)
    deposit = money[0]
    rate = re.search(r"pays (\d+)% interest per year", text)
    if rate:
        interest = deposit * int(rate[1]) // 100
        assert interest * 100 == deposit * int(rate[1])
        if "How much interest" in text:
            assert _cents(answer) == interest, text
        else:
            assert "have in the bank at the end of 1 year" in text, text
            assert _cents(answer) == deposit + interest, text
        return
    end = money[1]
    found = [r for r in range(1, 21) if deposit * r == (end - deposit) * 100]
    assert answer == {"type": "integer", "value": found[0], "unit": "%"}, text


def test_interest_seed_sweep():
    seen = set()
    for seed in SWEEP:
        obj = generate("percentage_interest", seed)
        check_interest(obj)
        seen.add(obj["parameters"]["ask"])
    assert seen == {"interest", "amount", "rate"}

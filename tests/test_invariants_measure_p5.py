"""Independent correctness authority for the EXA-228 (W3b) Measurement blueprints.

Each check reads the **printed question** and re-derives the answer another way than the
solver (which works in whole numbers of the smaller unit):

* ``measurement_compound`` — every amount is read off the text as a fraction of the **larger**
  unit (1 kg 250 g = 1¼ kg), the sum, product or share is worked there, then split back into
  whole larger units and the rest by counting; the units match "Give your answer in … and …".
* ``measurement_to_decimal`` — the measurement is written out in the smaller unit and the
  decimal point is put in by **place value** (3 or 2 digits from the right, zeros padded in),
  on the digits as a string, never by dividing.

A sentence the parser does not recognise fails the test, so new wording cannot slip past.
"""

from __future__ import annotations

import re
from fractions import Fraction

import pytest
from exam_engine import canonical, generate

SEEDS = range(1, 301)
# printed units: (larger, smaller, how many smaller make one larger)
UNITS = {("kg", "g"): 1000, ("ℓ", "mℓ"): 1000, ("m", "cm"): 100, ("km", "m"): 1000}
CODES = {"ℓ": "l", "mℓ": "ml"}
AMOUNT = r"(\d+) (kg|ℓ|m|km)(?: (\d+) (g|mℓ|cm|m))?|(\d+) (g|mℓ|cm|m)"
# the stories, as patterns around the amounts and the number
STORIES = {
    "multiply": [
        rf"Each bag of flour has a mass of (?P<q>{AMOUNT})\. What is the total mass of (?P<n>\d+) "
        r"such bags\?",
        rf"Each bottle holds (?P<q>{AMOUNT}) of juice\. How much juice is there in (?P<n>\d+) "
        r"such bottles\?",
        rf"Each ribbon is (?P<q>{AMOUNT}) long\. What is the total length of (?P<n>\d+) such "
        r"ribbons\?",
        rf"A runner jogs (?P<q>{AMOUNT}) every day\. How far does the runner jog in (?P<n>\d+) "
        r"days\?",
    ],
    "add_more": [
        rf"Box A has a mass of (?P<q>{AMOUNT})\. Box B is (?P<d>{AMOUNT}) heavier than Box A\. "
        r"What is the total mass of the two boxes\?",
        rf"Jug A contains (?P<q>{AMOUNT}) of water\. Jug B contains (?P<d>{AMOUNT}) more water "
        r"than Jug A\. How much water do the two jugs contain altogether\?",
        rf"A red rope is (?P<q>{AMOUNT}) long\. A blue rope is (?P<d>{AMOUNT}) longer than the "
        r"red rope\. What is the total length of the two ropes\?",
        rf"Route A is (?P<q>{AMOUNT}) long\. Route B is (?P<d>{AMOUNT}) longer than Route A\. "
        r"What is the total length of the two routes\?",
    ],
    "divide": [
        rf"(?P<q>{AMOUNT}) of rice is packed equally into (?P<n>\d+) bags\. What is the mass of "
        r"rice in each bag\?",
        rf"(?P<q>{AMOUNT}) of syrup is poured equally into (?P<n>\d+) jugs\. How much syrup is "
        r"in each jug\?",
        rf"A plank (?P<q>{AMOUNT}) long is cut into (?P<n>\d+) equal pieces\. How long is each "
        r"piece\?",
        rf"A path (?P<q>{AMOUNT}) long is divided into (?P<n>\d+) equal parts\. How long is each "
        r"part\?",
    ],
}


def _in_larger(amount: str, big: str, small: str) -> Fraction:
    """``1 kg 250 g`` (or ``780 g``) as kg: 5/4 (or 39/50)."""
    base = UNITS[(big, small)]
    m = re.fullmatch(AMOUNT, amount)
    assert m, amount
    if m[1] and m[2] == big:
        assert m[4] is None or m[4] == small, amount
        return int(m[1]) + Fraction(int(m[3] or 0), base)
    number, unit = (m[1], m[2]) if m[1] else (m[5], m[6])  # "780 m" read as metres of km
    assert unit == small and not m[3], amount
    return Fraction(int(number), base)


@pytest.mark.parametrize("seed", SEEDS)
def test_compound_worked_in_the_larger_unit(seed):
    obj = generate("measurement_compound", seed)
    canonical.load(obj)
    text = obj["question"]["parts"][0]["text"]
    tail = re.search(r" Give your answer in (\S+) and (\S+)\.$", text)
    assert tail, text
    big, small = tail[1], tail[2]
    story = text[: tail.start()]
    found = [
        (form, m)
        for form, patterns in STORIES.items()
        for p in patterns
        if (m := re.fullmatch(p, story))
    ]
    assert len(found) == 1, story
    form, m = found[0]
    q = _in_larger(m["q"], big, small)
    if form == "multiply":
        total = q * int(m["n"])
    elif form == "add_more":
        total = q + (q + _in_larger(m["d"], big, small))
    else:
        total = q / int(m["n"])
    whole = 0
    while total - whole >= 1:  # count the whole larger units
        whole += 1
    rest = (total - whole) * UNITS[(big, small)]
    answer = obj["question"]["parts"][0]["answer"]
    assert answer["type"] == "compound"
    (pb, ps) = answer["parts"]
    assert (pb["unit"], ps["unit"]) == (CODES.get(big, big), CODES.get(small, small))
    assert rest.denominator == 1, (text, rest)
    assert (pb["value"], ps["value"]) == (whole, int(rest)), text
    assert whole >= 1 and rest > 0  # a true two-unit answer


@pytest.mark.parametrize("seed", SEEDS)
def test_to_decimal_by_place_value(seed):
    obj = generate("measurement_to_decimal", seed)
    canonical.load(obj)
    text = obj["question"]["parts"][0]["text"]
    m = re.fullmatch(rf"Express ({AMOUNT}) in (kg|ℓ|m|km)\.", text)
    assert m, text
    big = m[8]
    (small, base) = next((s, b) for (bg, s), b in UNITS.items() if bg == big)
    inner = re.fullmatch(AMOUNT, m[1])
    if inner[1] and inner[2] == big:  # "3 kg 45 g": the smaller unit's digits padded
        assert inner[4] == small
        digits = inner[1] + inner[3].rjust(len(str(base)) - 1, "0")
    else:  # "3045 g" (or "6091 m" of km)
        number, unit = (inner[1], inner[2]) if inner[1] else (inner[5], inner[6])
        assert unit == small and not inner[3]
        digits = number
    places = len(str(base)) - 1
    digits = digits.rjust(places + 1, "0")
    point = f"{digits[:-places]}.{digits[-places:]}".rstrip("0")
    answer = obj["question"]["parts"][0]["answer"]
    assert answer["type"] == "decimal" and answer["unit"] == CODES.get(big, big)
    assert str(answer["value"]) == point, (text, answer["value"], point)
    assert not point.endswith(".")  # never a whole number of the larger unit

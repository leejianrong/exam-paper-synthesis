"""Independent correctness authority for the place-value blueprints (EXA-196):
``whole_numbers_numerals``, ``whole_numbers_place_value`` and ``decimals_place_value``.

Every check reads the *printed* question and options and re-derives the answer its own way:

* numerals and words — the number words are turned into a number by an accumulator parser
  written here ("hundred" multiplies, "thousand" and "million" close a group), the numerals by
  dropping the spaces; exactly one option names the stem's number, and it is the correct one;
* place value — the printed number's digits are counted from the decimal point (or the right
  end): the value of the named digit is that digit times the power of ten of its column, and
  the digit in a named place is read from that column.

``solve`` is never called. Two input sources: Hypothesis draws params from each blueprint's
parameter space (not the samplers) via :func:`strategies.build_object`, and a seed sweep runs
the real pipeline (``generate``).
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

_UNITS = (
    "zero one two three four five six seven eight nine ten eleven twelve thirteen fourteen "
    "fifteen sixteen seventeen eighteen nineteen"
)
_DECADES = "twenty thirty forty fifty sixty seventy eighty ninety"
_SMALL = {w: i for i, w in enumerate(_UNITS.split())}  # noqa: SIM905
_SMALL |= {w: 10 * i for i, w in enumerate(_DECADES.split(), 2)}  # noqa: SIM905
_GROUPS = {"thousand": 1000, "million": 1_000_000}


def from_words(text: str) -> int:
    total = current = 0
    for word in re.split(r"[\s,\-]+", text.strip()):
        if word in ("", "and"):
            continue
        if word in _SMALL:
            current += _SMALL[word]
        elif word == "hundred":
            current *= 100
        elif word in _GROUPS:
            total += current * _GROUPS[word]
            current = 0
        else:
            raise AssertionError(f"not a number word: {word!r} in {text!r}")
    return total + current


def from_numerals(text: str) -> int:
    # PSLE spacing: groups of three from the right, none in a 4-digit number
    assert re.fullmatch(r"\d{1,3}( \d{3})*|\d{4}", text), text
    return int(text.replace(" ", ""))


def _options(obj: dict) -> tuple[list[str], str]:
    answer = single_part_answer(obj)
    assert answer["type"] == "choice"
    texts = [o["text"] for o in answer["options"]]
    assert [o["label"] for o in answer["options"]] == ["1", "2", "3", "4"]
    assert len(set(texts)) == 4
    right = next(o["text"] for o in answer["options"] if o["label"] == answer["correct"])
    return texts, right


# ------------------------------------------------------------------ numerals and words


def check_numerals(obj: dict) -> None:
    text = obj["question"]["parts"][0]["text"]
    texts, right = _options(obj)
    m = re.fullmatch(r"Which of the following is (.+) in (numerals|words)\?", text)
    assert m, text
    if m[2] == "numerals":
        n = from_words(m[1])
        read = [from_numerals(t) for t in texts]
        assert from_numerals(right) == n
    else:
        n = from_numerals(m[1])
        read = [from_words(t) for t in texts]
        assert from_words(right) == n
    assert read.count(n) == 1, (text, texts)
    assert read == sorted(read)  # listed in order of size, as real papers list numbers


@st.composite
def group(draw) -> int:
    """Three digits, often with zeros among them (the case the question is about)."""
    return int("".join(str(draw(st.sampled_from([0] * 6 + [*range(1, 10)]))) for _ in range(3)))


@st.composite
def numbers_with_zeros(draw) -> int:
    millions = draw(st.integers(0, 9))
    thousands = draw(group().filter(bool))
    return max(millions * 1_000_000 + thousands * 1000, 100_000) + draw(group())


@given(n=numbers_with_zeros(), ask=st.sampled_from(["numerals", "words"]), below=st.integers(0, 3))
def test_numerals_and_words_by_reading_them_back(n, ask, below):
    params = {"number": n, "ask": ask, "below": below}
    check_numerals(build_object("whole_numbers_numerals", params))


def test_numerals_seed_sweep():
    asks = {"numerals": 0, "words": 0}
    for seed in SWEEP:
        obj = generate("whole_numbers_numerals", seed)
        check_numerals(obj)
        text = obj["question"]["parts"][0]["text"]
        asks["numerals" if text.endswith("numerals?") else "words"] += 1
    assert min(asks.values()) >= len(SWEEP) // 3


# ------------------------------------------------------------------ place value

_PLACES = {
    "ones": 0,
    "tens": 1,
    "hundreds": 2,
    "thousands": 3,
    "ten thousands": 4,
    "hundred thousands": 5,
    "millions": 6,
    "tenths": -1,
    "hundredths": -2,
    "thousandths": -3,
}


def _columns(number: str) -> dict[int, int]:
    """Each printed digit keyed by its column's power of ten."""
    whole, _, frac = number.replace(" ", "").partition(".")
    out = {len(whole) - 1 - i: int(d) for i, d in enumerate(whole)}
    out |= {-1 - i: int(d) for i, d in enumerate(frac)}
    return out


def check_place_value(obj: dict, decimal: bool) -> None:
    text = obj["question"]["parts"][0]["text"]
    texts, right = _options(obj)
    num = r"\d+\.\d{3}" if decimal else r"\d{1,3}(?: \d{3})+"
    value = re.fullmatch(rf"In ({num}), what is the value of the digit (\d)\?", text)
    digit = re.fullmatch(rf"In ({num}), which digit is in the ([a-z ]+) place\?", text)
    assert value or digit, text
    if value:
        cols = _columns(value[1])
        d = int(value[2])
        (place,) = [p for p, x in cols.items() if x == d]  # the digit is printed once
        want = d * Fraction(10) ** place
        read = [Fraction(t.replace(" ", "")) for t in texts]
        assert read == sorted(read)
        assert Fraction(right.replace(" ", "")) == want
        assert read.count(want) == 1
        # every option is the same digit, in some column
        assert all(_power_of_ten(v / d) for v in read)
    else:
        cols = _columns(digit[1])
        want = cols[_PLACES[digit[2]]]
        assert right == str(want)
        assert texts.count(str(want)) == 1
        assert all(int(t) in cols.values() for t in texts)  # each a digit of the number
    if decimal:
        assert (value or digit)[1].count(".") == 1


def _power_of_ten(r: Fraction) -> bool:
    n = r.numerator if r.denominator == 1 else r.denominator
    return (r.numerator == 1 or r.denominator == 1) and str(n).rstrip("0") == "1"


@st.composite
def whole_params(draw) -> dict:
    digits = draw(st.permutations(range(10)))[:7]  # distinct digits: any one may be asked
    if digits[0] == 0:
        digits = digits[::-1]
    place = draw(st.integers(1, 6))
    return {
        "number": int("".join(map(str, digits))),
        "ask": draw(st.sampled_from(["value", "digit"])),
        "place": place,
        "low": draw(st.integers(max(0, place - 3), min(place, 3))),
    }


@given(p=whole_params())
def test_whole_place_value_by_counting_columns(p):
    check_place_value(build_object("whole_numbers_place_value", p), decimal=False)


@st.composite
def decimal_params(draw) -> dict:
    whole = draw(st.integers(1, 999))
    place = draw(st.integers(-3, -1))
    top = len(str(whole)) - 1
    return {
        "thousandths": whole * 1000 + 10 * draw(st.integers(0, 99)) + draw(st.integers(1, 9)),
        "ask": draw(st.sampled_from(["value", "digit"])),
        "place": place,
        "low": draw(st.integers(-3, min(place, top - 3))),
    }


@given(p=decimal_params())
def test_decimal_place_value_by_counting_columns(p):
    check_place_value(build_object("decimals_place_value", p), decimal=True)


def test_place_value_seed_sweeps():
    for code, decimal in (("whole_numbers_place_value", False), ("decimals_place_value", True)):
        places = set()
        for seed in SWEEP:
            obj = generate(code, seed)
            check_place_value(obj, decimal)
            places.add(obj["question"]["parts"][0]["answer"]["correct"])
        assert places == {"1", "2", "3", "4"}, code

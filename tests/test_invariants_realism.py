"""Independent correctness authority for the EXA-198 blueprints (stated answer formats, mixed
units, bigger numbers).

Every check reads the numbers back out of the *printed question text* and re-derives the
answer a different way from ``solve()``, which it never calls: Python's ``decimal`` module
with ``ROUND_HALF_UP`` does the rounding, and the answer is compared with the *printed*
answer (``render._fmt_answer``), so a stated "1 decimal place" must print as exactly one
(``12.0``).

* decimals_rounding   — the printed decimal quantized to the places named in the stem;
* percentage_nearest  — the smaller printed number over the larger, × 100, to a whole percent;
* speed_1dp           — distance × 60 ÷ (hours × 60 + minutes), to 0.1 km/h;
* average_mixed       — every printed measurement turned into the smaller unit with this
                        test's own table, their mean, a whole number of the unit asked for;
* whole_numbers_large — the story's numbers read off the text (5-digit numbers with a space),
                        taken away (or added back) in the order the story tells.

Two input sources: Hypothesis draws params straight from each blueprint's parameter space (not
the solver's sampler) and builds the object via :func:`strategies.build_object`; a seed sweep
runs the real pipeline (``generate``). The sweep also checks the samplers' promise: every
number needs rounding, and the answers round up about as often as down.
"""

from __future__ import annotations

import re
from decimal import ROUND_HALF_UP, Decimal

import pytest
from exam_engine import generate
from exam_engine.blueprints.solvers import realism as rl
from exam_engine.render import _fmt_answer
from hypothesis import given
from hypothesis import strategies as st
from invariants import single_part_answer
from strategies import build_object

SWEEP = range(1, 301)
NUMBER = r"\d{1,3}(?: \d{3})+|\d+"  # 12 450 or 8975


def _text(obj: dict) -> str:
    return obj["question"]["parts"][0]["text"]


def _printed(obj: dict) -> str:
    return _fmt_answer(single_part_answer(obj))


def _num(s: str) -> int:
    return int(s.replace(" ", ""))


def _q(x: Decimal, places: int) -> Decimal:
    return x.quantize(Decimal(1).scaleb(-places), rounding=ROUND_HALF_UP)


def _went_up(x: Decimal, places: int) -> bool:
    return _q(x, places) > x


# ------------------------------------------------------------------ checks (each returns
# whether the answer rounded up, for the sweep's balance check)

_DP = {"the nearest whole number": 0, "1 decimal place": 1, "2 decimal places": 2}


def check_decimals_rounding(obj: dict) -> bool:
    m = re.fullmatch(r"Round (\d+\.\d+) to (.+)\.", _text(obj))
    assert m, _text(obj)
    x, dp = Decimal(m[1]), _DP[m[2]]
    assert -x.as_tuple().exponent > dp  # more places than asked: it needs rounding
    assert x.as_tuple().digits[-1] != 0
    assert _printed(obj) == str(_q(x, dp))  # 12.0 and 3.50 keep their final zero
    return _went_up(x, dp)


def check_percentage_nearest(obj: dict) -> bool:
    text = _text(obj)
    assert text.endswith("Give your answer to the nearest percent.")
    numbers = [_num(n) for n in re.findall(NUMBER, text)]
    assert len(numbers) == 2, text
    part, whole = sorted(numbers)
    assert whole >= 1000  # a 4- or 5-digit whole
    pct = Decimal(part) * 100 / Decimal(whole)
    assert pct != pct.to_integral_value()  # it needs rounding
    assert _printed(obj) == f"{_q(pct, 0)}%"
    return _went_up(pct, 0)


def check_speed_1dp(obj: dict) -> bool:
    text = _text(obj)
    m = re.fullmatch(
        r"(.+) (cycled|drove|ran|walked) (\d+) km in (\d+) h (\d+) min\. "
        r"Find \1's average speed in km/h, correct to 1 decimal place\.",
        text,
    )
    assert m, text
    km, h, mins = int(m[3]), int(m[4]), int(m[5])
    assert h >= 1 and 0 < mins < 60  # the time mixes hours and minutes
    speed = Decimal(km) * 60 / Decimal(h * 60 + mins)
    assert _q(speed, 1) != speed  # it needs rounding
    assert _printed(obj) == f"{_q(speed, 1)} km/h"
    return _went_up(speed, 1)


# this test's own conversion table: (big unit, small unit) as printed -> small units in one big
_PER = {("kg", "g"): 1000, ("m", "cm"): 100, ("ℓ", "mℓ"): 1000}
_ASKED = {"mass in g": "g", "length in cm": "cm", "them, in mℓ": "mℓ"}
_COUNT = {"Three": 3, "Four": 4, "Five": 5}


def check_average_mixed(obj: dict) -> bool:
    text = _text(obj)
    m = re.fullmatch(
        r"(Three|Four|Five) .+? (?:weigh|are|hold) (.+?)(?: long| of water)?\. "
        r"Find (?:their|the) average .*?(mass in g|length in cm|them, in mℓ)\.",
        text,
    )
    assert m, text
    small = _ASKED[m[3]]
    amounts = []
    for piece in re.split(r", | and ", m[2]):
        mixed = re.fullmatch(r"(\d+) (kg|m|ℓ) (\d+) (g|cm|mℓ)", piece)
        if mixed:
            assert mixed[4] == small
            amounts.append(int(mixed[1]) * _PER[(mixed[2], mixed[4])] + int(mixed[3]))
        else:
            lone = re.fullmatch(r"(\d+) (g|cm|mℓ)", piece)
            assert lone and lone[2] == small, piece
            amounts.append(int(lone[1]))
    assert len(amounts) == _COUNT[m[1]]
    assert sum(" " in p and p.count(" ") == 3 for p in re.split(r", | and ", m[2])) >= 2
    mean = Decimal(sum(amounts)) / len(amounts)
    assert mean == mean.to_integral_value()  # a whole number of the unit asked for
    assert _printed(obj) == f"{mean} {small}"
    return False


_LESS_LESS = (
    r"A stadium has (?P<c>{n}) seats for a match\. (?P<a>{n}) tickets were sold on Friday "
    r"and (?P<b>{n}) tickets on Saturday\. How many tickets were not sold\?",
    r"(?P<c>{n}) runners took part in a fun run\. (?P<a>{n}) of them were adults and "
    r"(?P<b>{n}) were boys\. How many girls took part\?",
)
_LESS_MORE = (
    r"A library had (?P<c>{n}) books\. It gave away (?P<a>{n}) old books and then bought "
    r"(?P<b>{n}) new books\. How many books did it have then\?",
    r"A farm had (?P<c>{n}) eggs\. It sold (?P<a>{n}) eggs and then collected (?P<b>{n}) more "
    r"eggs\. How many eggs did the farm have then\?",
)


def _printed_number_ok(s: str) -> bool:
    """PSLE style: 4 digits without a space, 5 or more grouped in threes with a space."""
    digits = s.replace(" ", "")
    if len(digits) <= 4:
        return s == digits
    return re.fullmatch(r"\d{1,3}(?: \d{3})+", s) is not None


def check_whole_numbers_large(obj: dict) -> bool:
    text = _text(obj)
    stories = [*((p, -1) for p in _LESS_LESS), *((p, +1) for p in _LESS_MORE)]
    found = [(m, sign) for p, sign in stories if (m := re.fullmatch(p.format(n=NUMBER), text))]
    assert len(found) == 1, text
    m, sign = found[0]
    for k in "cab":
        assert _printed_number_ok(m[k]), m[k]
    c, a, b = _num(m["c"]), _num(m["a"]), _num(m["b"])
    assert min(c, a, b) >= 1000  # 4- and 5-digit numbers
    left = c - a + sign * b
    assert 0 < left < 10000
    assert _printed(obj) == str(left)
    return False


CHECKS = {
    "decimals_rounding": check_decimals_rounding,
    "percentage_nearest": check_percentage_nearest,
    "speed_1dp": check_speed_1dp,
    "average_mixed": check_average_mixed,
    "whole_numbers_large": check_whole_numbers_large,
}


# ------------------------------------------------------------------ the seed sweep


@pytest.mark.parametrize("code", CHECKS)
def test_seed_sweep_through_the_real_sampler(code):
    ups = sum(CHECKS[code](generate(code, seed)) for seed in SWEEP)
    if code in ("decimals_rounding", "percentage_nearest", "speed_1dp"):
        # rounding up and rounding down both common
        assert 0.3 * len(SWEEP) <= ups <= 0.7 * len(SWEEP), (code, ups)


def test_the_rounding_sweep_asks_every_place_and_keeps_final_zeros():
    texts = [_text(generate("decimals_rounding", s)) for s in SWEEP]
    for asked in _DP:
        assert sum(asked in t for t in texts) >= 50, asked
    printed = [_printed(generate("decimals_rounding", s)) for s in SWEEP]
    assert any(p.endswith("0") and "." in p for p in printed)  # 12.0, 3.50


def test_a_stadium_or_run_starts_with_a_five_digit_number():
    starts = [
        re.match(NUMBER, _text(generate("whole_numbers_large", s)).split(" has ")[-1])
        for s in SWEEP
    ]
    assert sum(bool(m) and len(m[0].replace(" ", "")) == 5 for m in starts) >= 50


# ------------------------------------------------------------------ Hypothesis: params drawn
# from the parameter space, not the sampler (a draw validate rejects is discarded)


@st.composite
def rounding_params(draw):
    dp = draw(st.integers(0, 2))
    places = draw(st.integers(max(dp + 1, 2), 3))
    number = draw(st.integers(10 ** (places - 1), 10**places * 10 - 1)) * 10 + draw(
        st.integers(1, 9)
    )
    return {"number": number, "places": places, "dp": dp}


@st.composite
def percentage_params(draw):
    context = draw(st.sampled_from(sorted(rl.PERCENT_CONTEXTS)))
    whole = draw(st.integers(*rl.PERCENT_CONTEXTS[context][3]))
    part = draw(st.integers(whole * 9 // 100, whole * 91 // 100))
    return {"context": context, "part": part, "whole": whole}


@st.composite
def speed_params(draw):
    mode = draw(st.sampled_from(sorted(rl.SPEED_MODES)))
    lo, hi = rl.SPEED_MODES[mode][1]
    hours = draw(st.integers(1, 3))
    minutes = draw(st.sampled_from(rl.MINUTES))
    t = hours * 60 + minutes
    return {
        "name": draw(st.sampled_from(rl.ADULT_NAMES if mode == "drive" else rl.NAME_POOL)),
        "mode": mode,
        "distance": draw(st.integers(-(-lo * t // 60), hi * t // 60)),
        "hours": hours,
        "minutes": minutes,
    }


@st.composite
def average_params(draw):
    kind = draw(st.sampled_from(sorted(rl.AVG_KINDS)))
    _, _, _, (lo, hi), step, items = rl.AVG_KINDS[kind]
    n = draw(st.integers(3, 5))
    amounts = [step * draw(st.integers(lo // step + 1, hi // step)) for _ in range(n)]
    amounts[-1] -= sum(amounts) % (n * step)
    return {"item": draw(st.sampled_from(items)), "kind": kind, "amounts": amounts}


@st.composite
def large_params(draw):
    context = draw(st.sampled_from(sorted(rl.LARGE_CONTEXTS)))
    form, *_, (lo, hi) = rl.LARGE_CONTEXTS[context]
    a, b = draw(st.integers(1000, 9999)), draw(st.integers(1000, 9999))
    if form == "less_less":
        c = a + b + draw(st.integers(1000, 9999))
    else:
        c = draw(st.integers(lo, hi))
        a = draw(st.integers(1000, c - 1000))
    return {"context": context, "c": c, "a": a, "b": b}


@given(params=rounding_params())
def test_rounding_is_round_half_up_at_the_places_asked(params):
    check_decimals_rounding(build_object("decimals_rounding", params))


@given(params=percentage_params())
def test_percentage_is_part_over_whole_to_the_nearest_percent(params):
    check_percentage_nearest(build_object("percentage_nearest", params))


@given(params=speed_params())
def test_speed_is_distance_over_time_to_one_decimal_place(params):
    check_speed_1dp(build_object("speed_1dp", params))


@given(params=average_params())
def test_average_is_the_mean_of_the_converted_measurements(params):
    check_average_mixed(build_object("average_mixed", params))


@given(params=large_params())
def test_large_numbers_left_is_the_story_worked_out(params):
    check_whole_numbers_large(build_object("whole_numbers_large", params))

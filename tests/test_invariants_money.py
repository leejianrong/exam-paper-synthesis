"""Independent correctness authority for the Money ladder (EXA-218).

Every check reads the numbers back out of the *printed question text* (as ``Decimal``) and
re-derives the answer a different way from ``solve()``, which it never calls:

* coins      — the value of every coin named, added up; or the number of coins multiplied
               back by the coin's value gives the amount;
* change     — the change plus everything bought (number × price) is the note paid with;
* unit price — the saving on one item (the two prices of one, as decimals) times the number
               bought, and the pack named as cheaper really costs less for that number;
* least cost — every way of making exactly the number wanted from whole packs is tried, and
               the answer is the cheapest of them.

Two input sources: Hypothesis property tests draw params straight from each blueprint's
parameter space (not the solver's sampler) and build the object via
:func:`strategies.build_object`; a seed sweep runs the real pipeline (``generate``).
"""

from __future__ import annotations

import math
import re
from decimal import Decimal

import pytest
from exam_engine import generate
from exam_engine.blueprints.solvers import money as mo
from hypothesis import assume, given
from hypothesis import strategies as st
from invariants import single_part_answer
from strategies import build_object

SWEEP = range(1, 301)
_CENT = Decimal("0.01")
_NUMBER_WORDS = {"two": 2, "three": 3, "four": 4, "five": 5, "six": 6, "seven": 7}
_NUMBER_WORDS |= {"eight": 8, "nine": 9}


def _text(obj: dict) -> str:
    return obj["question"]["parts"][0]["text"]


def _answer(obj: dict) -> Decimal:
    return Decimal(str(single_part_answer(obj)["value"]))


def _coin(word: str) -> Decimal:
    """``$1`` -> 1, ``20-cent`` -> 0.20."""
    return Decimal(1) if word == "$1" else Decimal(word.removesuffix("-cent")) / 100


def _money_answer(obj: dict) -> Decimal:
    answer = single_part_answer(obj)
    assert answer["type"] == "decimal" and answer["dp"] == 2 and answer["unit"] == "$"
    ans = _answer(obj)
    assert ans > 0 and ans % _CENT == 0
    return ans


def _no_katex(obj: dict) -> None:
    """Money is plain text: no maths delimiters anywhere in the question or the working."""
    part = obj["question"]["parts"][0]
    for text in [part["text"], *(s["text"] for s in part["solution_steps"])]:
        assert "\\(" not in text and "\\frac" not in text, text


# ------------------------------------------------------------------ checks


def check_coins(obj: dict) -> None:
    text = _text(obj)
    _no_katex(obj)
    name = obj["parameters"]["name"]
    total = re.fullmatch(
        rf"{re.escape(name)} has (.+)\. How much money does {re.escape(name)} have\?", text
    )
    if total:
        kinds = re.findall(r"(\w+) (\$1|\d+-cent) coins", total[1])
        assert len(kinds) == 3, text
        values = [_coin(c) for _, c in kinds]
        assert values == sorted(set(values), reverse=True), text  # largest first, all different
        amount = sum((_NUMBER_WORDS[n] * _coin(c) for n, c in kinds), Decimal(0))
        assert _money_answer(obj) == amount
        assert amount % 1 != 0  # an amount with cents
        return
    m = re.fullmatch(
        rf"{re.escape(name)} (?:changed a \$(\d+) note for|has \$(\d+(?:\.\d\d)?) in) "
        rf"(\d+)-cent coins(?: only)?\. How many \3-cent coins (?:did|does) "
        rf"{re.escape(name)} (?:get|have)\?",
        text,
    )
    assert m, text
    amount = Decimal(m[1] or m[2])
    coin = Decimal(m[3]) / 100
    if m[1]:
        assert m[1] in {"2", "5", "10"}  # a real note
    else:
        assert not m[2].endswith(".00")
    answer = single_part_answer(obj)
    assert answer["type"] == "integer" and answer["unit"] == ""
    assert answer["value"] * coin == amount  # that many coins make the amount
    assert answer["value"] >= 6


def check_change(obj: dict) -> None:
    text = _text(obj)
    _no_katex(obj)
    m = re.fullmatch(
        r"(.+) bought (\d+) (.+) at \$(\d+\.\d\d) each and paid with a \$(\d+) note\. "
        r"How much change did \1 receive\?",
        text,
    )
    assert m, text
    n, price, note = int(m[2]), Decimal(m[4]), Decimal(m[5])
    assert m[5] in {"5", "10", "50", "100"}
    change = _money_answer(obj)
    assert change + n * price == note  # what was spent and the change make up the note
    assert change >= Decimal("0.10")
    # a sensible note: the smallest that leaves 10 cents or more, or the next one up while it
    # is at most 3 times the cost (no $100 note for $14.60, no $50 note for $9.60)
    cost = n * price
    paying = [b for b in (5, 10, 50, 100) if b - cost >= Decimal("0.10")]
    assert note in paying[:2], text
    assert note == paying[0] or note <= 3 * cost, text
    assert not any(Decimal(0) < b - cost < Decimal("0.10") for b in (5, 10, 50, 100)), text
    # a natural price for the item
    lo, hi = mo.ITEM_PRICES[m[3]]
    assert Decimal(lo) / 100 <= price <= Decimal(hi) / 100, text


_PACK = r"A (\w+) of (\d+) ([a-z ]+) costs \$(\d+(?:\.\d\d)?)\."


def check_unit_price(obj: dict) -> None:
    text = _text(obj)
    _no_katex(obj)
    name = re.escape(obj["parameters"]["name"])
    m = re.fullmatch(
        rf"{_PACK} {_PACK} {name} wants to buy (\d+) ([a-z ]+)\. How much less will {name} "
        r"pay by buying them in (\w+) than in (\w+)\?",
        text,
    )
    assert m, text
    (c1, n1, item1, p1), (c2, n2, item2, p2) = m.groups()[0:4], m.groups()[4:8]
    total, item, cheap, dear = int(m[9]), m[10], m[11], m[12]
    assert item1 == item2 == item
    n1, n2, p1, p2 = int(n1), int(n2), Decimal(p1), Decimal(p2)
    assert n1 < n2 and p1 < p2  # the small pack first; the big pack costs more
    assert total % n1 == 0 and total % n2 == 0  # whole packs either way
    one1, one2 = p1 / n1, p2 / n2  # the price of one item in each
    assert one1 % _CENT == 0 and one2 % _CENT == 0
    # the pack named as cheaper costs less per item (``boxes`` is the plural of ``box``)
    first, second = (c1, c2) if one1 < one2 else (c2, c1)
    assert cheap.startswith(first) and dear.startswith(second), text
    assert _money_answer(obj) == total * abs(one1 - one2)


def check_least_cost(obj: dict) -> None:
    text = _text(obj)
    _no_katex(obj)
    name = re.escape(obj["parameters"]["name"])
    m = re.fullmatch(
        r"([A-Z][a-z ]+) are sold in (\w+) of (\d+) for \$(\d+(?:\.\d\d)?) or in (\w+) of (\d+) "
        rf"for \$(\d+(?:\.\d\d)?)\. {name} wants to buy exactly (\d+) ([a-z ]+)\. "
        rf"What is the least amount of money {name} must pay\?",
        text,
    )
    assert m, text
    k1, p1, k2, p2, total = int(m[3]), Decimal(m[4]), int(m[6]), Decimal(m[7]), int(m[8])
    assert m[1].lower() == m[9]
    # every way of buying exactly ``total`` in whole packs, by brute force over both counts
    costs = [
        a * p1 + b * p2
        for a in range(total // k1 + 1)
        for b in range(total // k2 + 1)
        if a * k1 + b * k2 == total
    ]
    assert len(costs) >= 2  # a real choice
    assert _money_answer(obj) == min(costs)
    # the pack cheaper per item cannot make the total on its own: the pupil has to mix
    cheaper = k1 if p1 / k1 < p2 / k2 else k2
    assert total % cheaper != 0


# ------------------------------------------------------------------ Hypothesis

_NAME = st.sampled_from(mo.NAME_POOL)


@st.composite
def coins_params(draw) -> dict:
    if draw(st.booleans()):
        coins = sorted(
            draw(st.lists(st.sampled_from(mo.COINS), min_size=3, max_size=3, unique=True)),
            reverse=True,
        )
        counts = draw(st.lists(st.integers(2, 9), min_size=3, max_size=3))
        assume(sum(c * n for c, n in zip(coins, counts, strict=True)) % 100)
        return {"name": draw(_NAME), "kind": "total", "coins": coins, "counts": counts}
    coin = draw(st.sampled_from(mo.SMALL_COINS))
    count = draw(st.integers(6, 100))
    assume(100 < coin * count <= 1000)
    return {"name": draw(_NAME), "kind": "how_many", "coins": [coin], "counts": [count]}


@st.composite
def change_params(draw) -> dict:
    item = draw(st.sampled_from(mo.ITEM_POOL))
    lo, hi = mo.ITEM_PRICES[item]
    price = 5 * draw(st.integers(lo // 5, hi // 5))
    assume(price % 100)
    n = draw(st.integers(2, 9))
    cost = n * price
    assume(not any(0 < b * 100 - cost < 10 for b in mo.CHANGE_NOTES))
    paying = [b for b in mo.CHANGE_NOTES if b * 100 - cost >= 10]
    notes = [b for b in paying[:2] if b == paying[0] or b * 100 <= 3 * cost]
    assume(notes)
    note = draw(st.sampled_from(notes))
    return {
        "name": draw(_NAME),
        "item": item,
        "n": n,
        "price": price,
        "note": note,
    }


@st.composite
def _packs(draw) -> dict:
    template = draw(st.sampled_from(sorted(mo.PACKS)))
    lo, hi = mo.PACKS[template][6]
    small = draw(st.integers(*mo.SMALL_SIZES))
    big = draw(st.sampled_from([b for b in mo.BIG_SIZES if b >= small + 2]))
    u_small = 5 * draw(st.integers(lo // 5, hi // 5))
    u_big = u_small + draw(st.sampled_from([-1, 1])) * 5 * draw(st.integers(2, 10))
    assume(lo <= u_big <= hi and big * u_big > small * u_small)
    return {
        "name": draw(_NAME),
        "template": template,
        "small": small,
        "big": big,
        "small_price": small * u_small,
        "big_price": big * u_big,
    }


@st.composite
def unit_price_params(draw) -> dict:
    p = draw(_packs())
    step = math.lcm(p["small"], p["big"])
    totals = [t for t in range(step, 61, step) if t >= 12]
    assume(totals)
    return {**p, "total": draw(st.sampled_from(totals))}


@st.composite
def least_cost_params(draw) -> dict:
    p = draw(_packs())
    small, big = p["small"], p["big"]
    cheaper = big if p["big_price"] * small < p["small_price"] * big else small

    def fits(total: int) -> bool:  # two or more ways, and the cheaper packs alone fall short
        ways = [a for a in range(total // small + 1) if (total - a * small) % big == 0]
        return len(ways) >= 2 and total % cheaper != 0

    totals = [t for t in range(12, 41) if fits(t)]
    assume(totals)
    return {**p, "total": draw(st.sampled_from(totals))}


@given(params=coins_params())
def test_coins_answer_is_the_value_of_the_coins(params):
    check_coins(build_object("money_coins", params))


@given(params=change_params())
def test_change_plus_the_shopping_is_the_note(params):
    check_change(build_object("money_change", params))


@given(params=unit_price_params())
def test_saving_is_the_saving_on_one_times_the_number(params):
    check_unit_price(build_object("money_unit_price", params))


@given(params=least_cost_params())
def test_least_cost_is_the_cheapest_way_to_buy_exactly(params):
    check_least_cost(build_object("money_least_cost", params))


# ------------------------------------------------------------------ seed sweep


@pytest.mark.parametrize(
    ("code", "check", "variant", "least"),
    [
        ("money_coins", check_coins, lambda p: (p["kind"], len(p["coins"]), p["coins"][0]), 6),
        ("money_change", check_change, lambda p: p["note"], 4),
        ("money_unit_price", check_unit_price, lambda p: p["template"], 5),
        ("money_least_cost", check_least_cost, lambda p: p["template"], 5),
    ],
)
def test_seed_sweep_through_the_real_sampler(code, check, variant, least):
    seen = set()
    for seed in SWEEP:
        obj = generate(code, seed)
        check(obj)
        seen.add(variant(obj["parameters"]))
    assert len(seen) >= least  # the sweep reaches every variant of the rung


def test_the_unit_price_sweep_has_both_packs_cheaper():
    """Usually the big pack is the cheaper per item (a bulk buy), sometimes the small one."""
    big_cheaper = [
        p["big_price"] * p["small"] < p["small_price"] * p["big"]
        for p in (generate("money_unit_price", s)["parameters"] for s in SWEEP)
    ]
    assert 0.5 * len(big_cheaper) < sum(big_cheaper) < len(big_cheaper)

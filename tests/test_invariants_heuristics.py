"""Independent correctness authority for the P8c batch 2 multi-part blueprints (EXA-143):
the named Paper 2 heuristics.

Each check reads the numbers back out of the *printed* stem and part texts (never the solver's
params or intermediates) and re-derives every part's answer a different way from ``solve()``:
supposition by trying every possible number of adult tickets, the fraction of a remainder by
searching for the money at first, the packs by counting up through whole numbers of packs,
the ages by stepping year by year, and equal number / equal amount by buying one of each at a
time. Params come from the parameter space via Hypothesis (built independently of the
solvers' samplers); later parts are checked to agree with earlier ones.
"""

from __future__ import annotations

import re
from fractions import Fraction
from math import gcd

from hypothesis import assume, given
from hypothesis import strategies as st
from strategies import build_object

_NAME = st.text(alphabet="ABCDEFGHIJKLMNOPQRSTUVWXYZ", min_size=1, max_size=6)


def _contract(obj: dict, marks: list[int]) -> list[dict]:
    """Lettered (a), (b)… with these marks; each scheme sums to its part's marks; working shown."""
    parts = obj["question"]["parts"]
    assert [p["label"] for p in parts] == list("abc"[: len(marks)])
    assert [p["marks"] for p in parts] == marks
    for p in parts:
        assert sum(m["mark"] for m in p["marking_scheme"]) == p["marks"]
        assert p["solution_steps"], "every part shows its working"
    assert obj["question"]["total_marks"] == sum(marks)
    return parts


def _dollars(text: str) -> list[int]:
    return [int(x) for x in re.findall(r"\$(\d+)", text)]


# --------------------------------------------------------------------------- supposition


@st.composite
def supposition_params(draw) -> dict:
    child = draw(st.integers(3, 10))
    adult = draw(st.integers(max(5, child + 1), 18))
    total = draw(st.integers(30, 120))
    n_adult = draw(st.integers(1, total - 1))
    amount = n_adult * adult + (total - n_adult) * child
    assume(amount <= 2000 and n_adult * adult > (total - n_adult) * child)
    return {
        "name": draw(_NAME),
        "total": total,
        "adult_price": adult,
        "child_price": child,
        "amount": amount,
    }


@given(params=supposition_params())
def test_supposition_found_by_trying_every_number_of_adult_tickets(params):
    obj = build_object("supposition_structured", params)
    a, b, c = _contract(obj, [1, 2, 2])
    stem = obj["question"]["stem"]
    total = int(re.search(r"sold (\d+) tickets", stem).group(1))
    adult_price, child_price, amount = _dollars(stem)
    assert {p["answer"].get("unit") for p in (a, c)} == {"$"}

    # (a): every ticket at the child price.
    assert a["answer"]["value"] == sum(child_price for _ in range(total))

    # (b): the one split of the tickets that collects exactly the printed amount.
    splits = [k for k in range(total + 1) if k * adult_price + (total - k) * child_price == amount]
    assert splits == [b["answer"]["value"]]
    assert 0 < splits[0] < total  # both kinds were sold

    # (c): money from each kind of ticket, from the split found in (b).
    adults = splits[0]
    assert c["answer"]["value"] == adults * adult_price - (total - adults) * child_price > 0


# --------------------------------------------------------------------------- fraction


_FRACTION = r"(\d+)/(\d+)"


@st.composite
def fraction_params(draw) -> dict:
    b = draw(st.integers(3, 8))
    a = draw(st.integers(1, b - 1))
    d = draw(st.integers(2, 6))
    c = draw(st.integers(1, d - 1))
    assume(gcd(a, b) == 1 and gcd(c, d) == 1)
    count = draw(st.integers(2, 8))
    on_items = count * draw(st.integers(2, 60))  # whole dollars each
    remainder = Fraction(on_items * d, c)
    money = remainder * b / (b - a)
    assume(remainder.denominator == 1 and money.denominator == 1 and 40 <= money <= 800)
    return {
        "name": draw(_NAME),
        "item": draw(st.sampled_from(["shirts", "books", "files", "caps", "towels", "mugs"])),
        "spent_first": [a, b],
        "spent_then": [c, d],
        "count": count,
        "left": int(remainder - on_items),
    }


@given(params=fraction_params())
def test_fraction_of_remainder_found_by_searching_for_the_money_at_first(params):
    obj = build_object("fraction_remainder_structured", params)
    a, b = _contract(obj, [1, 3])
    stem = obj["question"]["stem"]
    (n1, d1), (n2, d2) = (tuple(map(int, m)) for m in re.findall(_FRACTION, stem))
    count = int(re.search(r"on (\d+) identical", stem).group(1))
    left = _dollars(stem)[-1]

    # The money at first: the whole-dollar amount whose story ends with exactly $left.
    def story(money: int) -> tuple[Fraction, Fraction]:
        after_bag = money - Fraction(money * n1, d1)
        on_items = Fraction(after_bag * n2, d2)
        return on_items, after_bag - on_items

    money = next(m for m in range(1, 5000) if story(m)[1] == left)
    on_items, _ = story(money)

    # (a): what is left, as a fraction of the money at first, in its simplest form.
    ans = a["answer"]
    assert ans["type"] == "fraction" and gcd(ans["numerator"], ans["denominator"]) == 1
    assert Fraction(ans["numerator"], ans["denominator"]) == Fraction(left, money)

    # (b): the items share what was spent on them equally.
    assert b["answer"]["unit"] == "$"
    assert b["answer"]["value"] * count == on_items


# --------------------------------------------------------------------------- LCM packs


_GOODS = [
    ["paper cups", "paper plates"],
    ["pencils", "erasers"],
    ["red balloons", "blue balloons"],
    ["envelopes", "cards"],
    ["forks", "spoons"],
]


@st.composite
def packs_params(draw) -> dict:
    m = draw(st.integers(4, 12))
    n = draw(st.integers(4, 12))
    assume(m % n and n % m)
    lcm = m * n // gcd(m, n)
    assume(lcm <= 60)
    pm, pn = draw(st.integers(2, 12)), draw(st.integers(2, 12))
    set_cost = lcm // m * pm + lcm // n * pn
    budget = draw(st.integers(2 * set_cost + 1, 7 * set_cost - 1))
    assume(budget % set_cost and budget <= 600)
    return {
        "name": draw(_NAME),
        "goods": draw(st.sampled_from(_GOODS)),
        "pack": [m, n],
        "price": [pm, pn],
        "budget": budget,
    }


@given(params=packs_params())
def test_packs_counted_up_through_whole_packs(params):
    obj = build_object("lcm_packs_structured", params)
    a, b = _contract(obj, [1, 2])
    stem = obj["question"]["stem"]
    m, n = map(int, re.findall(r"packs of (\d+)", stem))
    pm, pn = _dollars(stem)
    budget = _dollars(b["text"])[0]

    # Every equal number reachable with whole packs of both kinds, smallest first.
    equal = [k for k in range(1, 2000) if k % m == 0 and k % n == 0]
    # (a): the smallest.
    assert a["answer"]["value"] == equal[0]
    # (b): the most of each the budget pays for, counted as both kinds together.
    affordable = [k for k in equal if (k // m) * pm + (k // n) * pn <= budget]
    assert b["answer"]["value"] == 2 * max(affordable)
    assert max(affordable) % a["answer"]["value"] == 0


# --------------------------------------------------------------------------- ages


@st.composite
def age_params(draw) -> dict:
    age = draw(st.integers(6, 14))
    r = draw(st.integers(1, 8))
    s = draw(st.integers(r + 1, 9))
    assume(gcd(r, s) == 1)
    # One ratio unit u: the gap is (s - r) units, the child is r units old at that time.
    units = [
        u
        for u in range(1, 61)
        if 30 <= age + (s - r) * u <= 60 and (s - r) * u >= 20 and 2 <= r * u - age <= 30
    ]
    assume(units)
    relative_age = age + (s - r) * draw(st.sampled_from(units))
    return {
        "name": draw(_NAME),
        "relative": draw(st.sampled_from(["father", "mother"])),
        "age": age,
        "relative_age": relative_age,
        "ratio_after": [r, s],
    }


@given(params=age_params())
def test_ages_stepped_year_by_year(params):
    obj = build_object("age_difference_structured", params)
    a, b = _contract(obj, [1, 2])
    stem = obj["question"]["stem"]
    age, relative_age = map(int, re.findall(r"is (\d+) years old", stem))
    r, s = map(int, re.search(r"be (\d+) : (\d+)\?", b["text"]).groups())

    # (a): count back to the year the child was born.
    years_back = next(y for y in range(100) if age - y == 0)
    assert a["answer"]["value"] == relative_age - years_back

    # (b): step forward a year at a time until the ratio holds; the gap from (a) never changes.
    years = next(y for y in range(1, 100) if (age + y) * s == (relative_age + y) * r)
    assert b["answer"]["value"] == years
    assert (relative_age + years) - (age + years) == a["answer"]["value"]


# --------------------------------------------------------------------------- equal number / amount


_SHOP = [
    ["pens", "notebooks"],
    ["pencils", "rulers"],
    ["apples", "mangoes"],
    ["buns", "sandwiches"],
    ["erasers", "files"],
]


@st.composite
def equal_params(draw) -> dict:
    pa = draw(st.integers(2, 9))
    pb = draw(st.integers(pa + 1, 12))
    pairs = draw(st.integers(1, 40))
    lcm = pa * pb // gcd(pa, pb)
    each_kind = lcm * draw(st.integers(1, max(1, 300 // lcm)))
    assume(each_kind // pa - each_kind // pb >= 2)
    more = pairs * (pb - pa)
    assume(more <= 300 and 2 * pairs <= 80)
    return {
        "names": draw(st.lists(_NAME, min_size=2, max_size=2, unique=True)),
        "goods": draw(st.sampled_from(_SHOP)),
        "price": [pa, pb],
        "more": more,
        "spent": 2 * each_kind,
    }


@given(params=equal_params())
def test_equal_number_and_equal_amount_bought_one_at_a_time(params):
    obj = build_object("equal_number_amount_structured", params)
    a, b = _contract(obj, [2, 2])
    pa, pb = _dollars(obj["question"]["stem"])
    more = _dollars(a["text"])[0]
    spent = _dollars(b["text"])[0]

    # (a): buy one of each until the dearer kind has cost exactly $more more.
    k = next(k for k in range(1, 1000) if k * pb - k * pa == more)
    assert a["answer"]["value"] == k + k

    # (b): buy each kind until each has taken exactly half the money.
    n_a = next(x for x in range(1, 1000) if x * pa * 2 == spent)
    n_b = next(x for x in range(1, 1000) if x * pb * 2 == spent)
    assert b["answer"]["value"] == n_a - n_b


# --------------------------------------------------------------------------- excess and shortage
# EXA-195: the stem is read back (shares, and what is left over or short at each), then every
# class size is tried until both statements hold of one number of items.

# Real names, spaces included, so the parsing cannot lean on the all-caps names above.
_REAL_NAME = st.sampled_from(["Chloe", "Jia En", "Ben", "Hui Ling", "Ismail", "Kavya", "Siti"])


@st.composite
def excess_params(draw) -> dict:
    a = draw(st.integers(2, 8))
    b = draw(st.integers(a + 2, min(12, a + 4)))
    pupils = draw(st.integers(12, 40))
    case = draw(st.sampled_from(["excess_shortage", "excess_excess", "shortage_shortage"]))
    # One number of items, then what each share leaves over or is short of (a left-over is
    # fewer than the pupils, else each could have had one more).
    if case == "shortage_shortage":
        items = a * pupils - draw(st.integers(2, pupils - 1))
    elif case == "excess_excess":
        items = b * pupils + draw(st.integers(2, pupils - 1))
    else:
        items = a * pupils + draw(st.integers(2, pupils - 1))
    assume(20 <= items <= 600)
    return {
        "name": draw(_REAL_NAME),
        "item": draw(st.sampled_from(["stickers", "sweets", "pencils", "stamps"])),
        "case": case,
        "a": a,
        "b": b,
        "first": abs(items - a * pupils),
        "second": abs(items - b * pupils),
    }


_OUTCOME = (
    r"If each pupil gets (\d+) (\w+), (.+?) will (have|be short of) (\d+) (\w+)( left over)?\."
)


@given(params=excess_params())
def test_excess_and_shortage_found_by_trying_every_class_size(params):
    obj = build_object("excess_shortage_structured", params)
    a, b = _contract(obj, [1, 2])
    stem = obj["question"]["stem"]
    who = re.match(r"(.+?) has some (\w+) to give", stem)
    assert who, stem
    found = re.findall(_OUTCOME, stem)
    assert len(found) == 2, stem
    for _, item1, name, _, _, item2, _ in found:
        assert name == who[1] and item1 == item2 == who[2], stem
    (s1, _, _, v1, n1, _, _), (s2, _, _, v2, n2, _, _) = found
    share1, share2 = int(s1), int(s2)

    def items_for(pupils: int, share: int, verb: str, n: str) -> int:
        return share * pupils + int(n) if verb == "have" else share * pupils - int(n)

    fits = [
        (p, items_for(p, share1, v1, n1))
        for p in range(1, 300)
        if items_for(p, share1, v1, n1) == items_for(p, share2, v2, n2)
    ]
    assert len(fits) == 1, (stem, fits)
    pupils, items = fits[0]
    assert items > 0

    # (a): the extra needed to give everyone the larger share rather than the smaller.
    asked = re.search(r"give each pupil (\d+) \w+ than to give each pupil (\d+) ", a["text"])
    assert asked and (int(asked[1]), int(asked[2])) == (share2, share1), a["text"]
    assert a["answer"]["value"] == share2 * pupils - share1 * pupils > 0
    # (b): the items there are.
    assert b["answer"]["value"] == items


# --------------------------------------------------------------------------- transfer
# EXA-195: who leads, who gives whom and the ratio's order are read from the printed text; one
# is handed over at a time until the printed lead at the end appears; then every number the
# asked person could have had at first is tried against the ratio at the end.


@st.composite
def transfer_params(draw) -> dict:
    r = draw(st.integers(1, 8))
    s = draw(st.integers(r + 1, 9))
    assume(gcd(r, s) == 1)
    unit = draw(st.integers(3, 20))
    a_end, b_end = r * unit, s * unit
    b_first = draw(st.integers(4, b_end - 1))
    given = b_end - b_first
    a_first = a_end + given
    assume(a_first - b_first >= 2 and a_end >= 3 and a_first + b_first <= 400)
    return {
        "names": draw(st.lists(_REAL_NAME, min_size=2, max_size=2, unique=True)),
        "item": draw(st.sampled_from(["marbles", "stickers", "stamps", "beads"])),
        "more": a_first - b_first,
        "more_after": b_end - a_end,
        "ratio_after": [r, s],
    }


_TRANSFER = (
    r"(.+?) had (\d+) more (\w+) than (.+?)\. After (.+?) gave (.+?) some \w+, "
    r"(.+?) had (\d+) more \w+ than (.+?)\."
)


@given(params=transfer_params())
def test_transfer_handed_over_one_at_a_time(params):
    obj = build_object("transfer_structured", params)
    a, b = _contract(obj, [1, 2])
    stem = obj["question"]["stem"]
    m = re.fullmatch(_TRANSFER, stem)
    assert m, stem
    lead0, more_s, item, behind0, giver, receiver, lead1, more_after_s, behind1 = m.groups()
    more, more_after = int(more_s), int(more_after_s)
    assert giver != receiver and {lead0, behind0} == {giver, receiver} == {lead1, behind1}
    q = re.search(
        rf"ratio of the number of {item} (.+?) had to the number of {item} (.+?) had was "
        r"(\d+) : (\d+)\. How many \w+ did (.+?) have at first\?",
        b["text"],
    )
    assert q, b["text"]
    first_named, second_named, asked = q[1], q[2], q[5]
    ratio = {first_named: int(q[3]), second_named: int(q[4])}
    assert set(ratio) == {giver, receiver} and asked in ratio

    # (a): hand over one at a time until the printed lead at the end appears.
    have = {lead0: more, behind0: 0}  # only the difference matters here
    given = 0
    while have[lead1] - have[behind1] != more_after:
        have[giver], have[receiver], given = have[giver] - 1, have[receiver] + 1, given + 1
        assert given < 1000, "the printed lead at the end never appears"
    assert a["answer"]["value"] == given

    # (b): every number the asked person could have had at first, kept when the story then
    # ends in the printed ratio.
    def story(x: int) -> tuple[dict[str, int], dict[str, int]]:
        other = behind0 if asked == lead0 else lead0
        first = {asked: x, other: x - more if asked == lead0 else x + more}
        end = dict(first)
        end[giver] -= given
        end[receiver] += given
        return first, end

    firsts = []
    for x in range(1, 2000):
        first, end = story(x)
        if min(*first.values(), *end.values()) > 0 and (
            end[first_named] * ratio[second_named] == end[second_named] * ratio[first_named]
        ):
            firsts.append(x)
    assert firsts == [b["answer"]["value"]]
    first, end = story(firsts[0])
    assert sum(first.values()) == sum(end.values())  # the total never changes

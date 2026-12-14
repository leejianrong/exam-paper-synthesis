"""EXA-122 / EXA-218 — the "common wrong answers" hooks of the Money ladder.

For every rung, over many seeds through the real ``generate()``: the hook offers named
mistakes, most of the multiple-choice copy's wrong options come from it, and the copy stays
engine-proven. Then, per rung, one named mistake is re-derived *independently* from the
printed question text (numbers parsed out of the stem, never the solver) and must be among
the hook's values.
"""

from __future__ import annotations

import re
from fractions import Fraction

import pytest
from exam_engine import mcq
from exam_engine.document import verify_snapshot
from exam_engine.pipeline import generate

CODES = ["money_coins", "money_change", "money_unit_price", "money_least_cost"]
SEEDS = range(1, 101)


def _text(obj: dict) -> str:
    return obj["question"]["parts"][0]["text"]


@pytest.mark.parametrize("code", CODES)
def test_the_hook_supplies_most_wrong_options(code):
    from_hook = 0
    for seed in SEEDS:
        obj = generate(code, seed)
        hooked = mcq.common_wrong_answers(obj)
        assert hooked and all(why.strip() for _, why in hooked), (code, seed)
        answer = obj["question"]["parts"][0]["answer"]
        hook_texts = {mcq.answer_text(mcq._with_value(answer, v)) for v, _ in hooked}
        m = mcq.to_mcq(obj, seed)
        assert verify_snapshot(m) == [], (code, seed)
        choice = m["question"]["parts"][0]["answer"]
        wrong = [o["text"] for o in choice["options"] if o["label"] != choice["correct"]]
        assert len(wrong) == 3
        if sum(t in hook_texts for t in wrong) >= 2:
            from_hook += 1
    assert from_hook >= 0.9 * len(SEEDS), (code, from_hook)


# ------------------------------------------------------------------ independent re-derivations

_WORDS = {"two": 2, "three": 3, "four": 4, "five": 5, "six": 6, "seven": 7, "eight": 8, "nine": 9}


def _cents(coin: str) -> int:
    return 100 if coin == "$1" else int(coin.removesuffix("-cent"))


def money_coins(text: str) -> Fraction:
    """Total: left out the first kind of coin named. How many: counted one dollar too many."""
    kinds = re.findall(r"(\w+) (\$1|\d+-cent) coins", text)
    if "How much money" in text:
        return Fraction(sum(_WORDS[n] * _cents(c) for n, c in kinds[1:]), 100)
    amount = Fraction(re.search(r"\$(\d+(?:\.\d\d)?)", text).group(1))
    coin = int(re.search(r"(\d+)-cent", text).group(1))
    return amount * 100 / coin + Fraction(100, coin)


def money_change(text: str) -> Fraction:
    """Gave the total cost instead of the change."""
    m = re.search(r"bought (\d+) .* at \$(\d+\.\d\d) each", text)
    return int(m.group(1)) * Fraction(m.group(2))


def money_unit_price(text: str) -> Fraction:
    """Gave the saving on one item only."""
    (n1, p1), (n2, p2) = re.findall(r"of (\d+) [a-z ]+ costs \$(\d+(?:\.\d\d)?)", text)
    return abs(Fraction(p1) / int(n1) - Fraction(p2) / int(n2))


def money_least_cost(text: str) -> Fraction:
    """Priced every item wanted at the cheaper price of one."""
    (k1, p1), (k2, p2) = re.findall(r"of (\d+) for \$(\d+(?:\.\d\d)?)", text)
    total = int(re.search(r"exactly (\d+)", text).group(1))
    return total * min(Fraction(p1) / int(k1), Fraction(p2) / int(k2))


DERIVE = {
    "money_coins": money_coins,
    "money_change": money_change,
    "money_unit_price": money_unit_price,
    "money_least_cost": money_least_cost,
}


@pytest.mark.parametrize("code", CODES)
def test_a_named_mistake_is_rederived_from_the_printed_question(code):
    for seed in SEEDS:
        obj = generate(code, seed)
        mistake = DERIVE[code](_text(obj))
        hooked = [v for v, _ in mcq.common_wrong_answers(obj)]
        assert mistake in hooked, (code, seed, _text(obj), mistake)


# every plural noun the money questions use, for the "1 boxes" check
_PLURALS = (
    "coins|packets|packs|boxes|tubes|bags|trays|cartons|muffins|pencils|cans|tennis balls|buns"
)


@pytest.mark.parametrize("code", CODES)
def test_reasons_read_as_english(code):
    """No "1 trays" or "the 1 muffins", and no purchase of "0 trays", in any MCQ reason."""
    for seed in range(0, 101):
        obj = generate(code, seed)
        m = mcq.to_mcq(obj, seed)
        scheme = m["question"]["parts"][0]["marking_scheme"][0]["description"]
        reasons = [why for _, why in mcq.common_wrong_answers(obj)] + [scheme]
        for why in reasons:
            assert not re.search(rf"(?<!\$)\b1 (?:{_PLURALS})\b", why), (code, seed, why)
            assert " 0 " not in why, (code, seed, why)

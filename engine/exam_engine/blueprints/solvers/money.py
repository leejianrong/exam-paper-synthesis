"""Solvers for the ``money`` ladder (EXA-218): single-part money questions.

* ``money_coins``      (P5, 1 mark)  — coins making an amount: "Nadia has three $1 coins, four
                                       50-cent coins and six 10-cent coins. How much money ...?"
                                       or the other way: "... changed a $5 note for 20-cent coins.
                                       How many 20-cent coins ...?"
* ``money_change``     (P5, 2 marks) — change from a note: "... bought 4 storybooks at $3.85 each
                                       and paid with a $50 note. How much change ...?"
* ``money_unit_price`` (P5, 2 marks) — two pack sizes: "A packet of 4 muffins costs $5.40. A box
                                       of 6 muffins costs $7.50. ... wants to buy 24 muffins. How
                                       much less will ... pay by buying them in boxes than in
                                       packets?"
* ``money_least_cost`` (P6, 3 marks) — the least cost of exactly N items sold in two pack sizes.

Money is plain text (``$4.35``), never KaTeX. Exact by construction (ADR-0014): every amount is
held in whole cents and the maths runs on integers; a float appears only as the canonical
answer's ``value``, built from the exact 2-dp string. Pack prices are a whole number of cents
per item, so the price of one item always prints exactly.

Names and item nouns are cosmetic (W1a): they appear only in the YAML templates, interleaved
with the number-bearing fragments the solver builds, so ``solve()`` never reads them.
"""

from __future__ import annotations

import math
import random
from fractions import Fraction

from ..base import carry_slips, spread_sides
from ..registry import register

# Fictional, Singapore-appropriate given names (PSLE style, R1.6).
NAME_POOL = [
    "Nadia",
    "Ravi",
    "Mei Ling",
    "Hakim",
    "Priya",
    "Jun Wei",
    "Siti",
    "Daniel",
    "Kai Xin",
    "Arjun",
]

WORDS = {2: "two", 3: "three", 4: "four", 5: "five", 6: "six", 7: "seven", 8: "eight", 9: "nine"}


def money(cents: int) -> str:
    """``$9.60`` — always two decimal places (the working and the answer)."""
    return f"${cents // 100}.{cents % 100:02d}"


def stem_money(cents: int) -> str:
    """A price as the question states it: ``$50`` for whole dollars, else ``$9.60``."""
    return f"${cents // 100}" if cents % 100 == 0 else money(cents)


def plain(cents: int) -> str:
    """``9.60`` — a cents amount for a step's ``expr``."""
    return money(cents)[1:]


def money_answer(cents: int) -> dict:
    return {"type": "decimal", "value": float(plain(cents)), "dp": 2, "unit": "$"}


def count(n: int, one: str, many: str) -> str:
    """``1 box`` / ``3 boxes``."""
    return f"{n} {one if n == 1 else many}"


def _c(cents: int) -> Fraction:
    """A hook value in dollars."""
    return Fraction(cents, 100)


# ------------------------------------------------------------------ coins (easy)

COINS = (5, 10, 20, 50, 100)  # Singapore coins, in cents
SMALL_COINS = (10, 20, 50)  # the coins a note is changed for
NOTES = (2, 5, 10)  # notes changed for coins, whole dollars


def coin_name(cents: int) -> str:
    return "$1" if cents == 100 else f"{cents}-cent"


class MoneyCoinsSolver:
    """``kind`` ``total``: ``counts[i]`` coins of ``coins[i]`` cents (three kinds, largest
    first); find the amount. ``how_many``: an amount of ``counts[0] × coins[0]`` cents, all in
    one kind of coin; find how many coins."""

    def sample(self, schema: dict, rng: random.Random) -> dict:
        name = rng.choice(NAME_POOL)
        if rng.random() < 0.5:
            while True:
                coins = sorted(rng.sample(COINS, 3), reverse=True)
                counts = [rng.randint(2, 9) for _ in coins]
                total = sum(c * n for c, n in zip(coins, counts, strict=True))
                if total % 100:  # an amount with cents, not a whole number of dollars
                    return {"name": name, "kind": "total", "coins": coins, "counts": counts}
        coin = rng.choice(SMALL_COINS)
        notes = [b for b in NOTES if b * 100 // coin >= 6]
        if rng.random() < 0.4:  # a note changed for coins
            count = rng.choice(notes) * 100 // coin
        else:
            count = rng.randint(max(6, 100 // coin + 1), 1000 // coin)
        return {"name": name, "kind": "how_many", "coins": [coin], "counts": [count]}

    def solve(self, params: dict) -> dict:
        coins, counts = params["coins"], params["counts"]
        if params["kind"] == "total":
            values = [c * n for c, n in zip(coins, counts, strict=True)]
            total = sum(values)
            listed = [
                f"{WORDS[n]} {coin_name(c)} coins" for c, n in zip(coins, counts, strict=True)
            ]
            products = [
                f"{n} × {money(c)} = {money(v)}"
                for c, n, v in zip(coins, counts, values, strict=True)
            ]
            return {
                "answer": money_answer(total),
                "intermediates": {
                    "s1": f" has {', '.join(listed[:-1])} and {listed[-1]}. How much money does ",
                    "s2": " have?",
                    "step1": "; ".join(products) + ".",
                    "expr1": "+".join(
                        f"{n}*{plain(c)}" for c, n in zip(coins, counts, strict=True)
                    ),
                    "step2": f"Total amount = {' + '.join(money(v) for v in values)} "
                    f"= {money(total)}.",
                    "expr2": "+".join(plain(v) for v in values),
                    "answer_value": money(total),
                },
            }
        coin, count = coins[0], counts[0]
        amount = coin * count
        cn = coin_name(coin)
        if amount % 100 == 0 and amount // 100 in NOTES:
            s1 = f" changed a {stem_money(amount)} note for {cn} coins. How many {cn} coins did "
            s2 = " get?"
        else:
            s1 = f" has {stem_money(amount)} in {cn} coins only. How many {cn} coins does "
            s2 = " have?"
        return {
            "answer": {"type": "integer", "value": count, "unit": ""},
            "intermediates": {
                "s1": s1,
                "s2": s2,
                "step1": f"{stem_money(amount)} = {amount} cents.",
                "expr1": f"{plain(amount)}*100",
                "step2": f"Number of {cn} coins = {amount} ÷ {coin} = {count}.",
                "expr2": f"{amount}/{coin}",
                "answer_value": count,
            },
        }

    @spread_sides
    def distractors(self, params: dict, solution: dict) -> list[tuple[int | Fraction, str]]:
        """Counting slips (amounts in dollars, or numbers of coins), best first."""
        coins, counts = params["coins"], params["counts"]
        if params["kind"] == "total":
            values = [c * n for c, n in zip(coins, counts, strict=True)]
            total = sum(values)
            big = coin_name(coins[0])
            out: list[tuple[int | Fraction, str]] = [
                (_c(total - v), f"left out the {coin_name(c)} coins")
                for c, v in zip(coins, values, strict=True)
            ]
            out += [
                (_c(total + coins[0]), f"counted one {big} coin too many"),
                (_c(total - coins[0]), f"counted one {big} coin too few"),
                (_c(sum(coins)), "counted one coin of each kind"),
                (Fraction(sum(counts)), "gave the number of coins"),
            ]
            return out
        coin, count = coins[0], counts[0]
        amount, per_dollar = coin * count, 100 // coin
        out = [
            (Fraction(amount, other), f"divided by {other} cents instead of {coin}")
            for other in SMALL_COINS
            if other != coin and amount % other == 0
        ]
        out += [
            (count + per_dollar, "counted one dollar too many"),
            (count - per_dollar, "counted one dollar too few"),
        ]
        if amount % 100:
            out.append((amount // 100 * per_dollar, "left out the cents"))
        return out

    def validate(self, params: dict, solution: dict) -> dict:
        coins, counts = params["coins"], params["counts"]
        answer = solution["answer"]
        if params["kind"] == "total":
            cents = Fraction(str(answer["value"])) * 100
            checks = {
                "three_kinds_largest_first": len(coins) == 3
                and coins == sorted(set(coins), reverse=True)
                and all(c in COINS for c in coins),
                "counts_in_range": len(counts) == 3 and all(2 <= n <= 9 for n in counts),
                "not_whole_dollars": cents.denominator == 1 and cents % 100 != 0,
                # each coin's value added once for every coin of its kind
                "answer_verified": cents == sum(c * n for c, n in zip(coins, counts, strict=True)),
            }
        else:
            coin, count = coins[0], counts[0]
            checks = {
                "one_kind": len(coins) == 1 and len(counts) == 1 and coin in SMALL_COINS,
                "amount_in_range": 100 < coin * count <= 1000,
                # that many coins make the amount, checked by multiplying back
                "answer_verified": answer["type"] == "integer"
                and answer["value"] * coin == coin * count
                and answer["value"] >= 6,
            }
        return {"ok": all(checks.values()), "checks": checks}


# ------------------------------------------------------------------ change (medium, 2 marks)

# item -> a natural price range for one, in cents
# (every price suits at least two items, so a teacher swapping the item always has a choice)
ITEM_PRICES: dict[str, tuple[int, int]] = {
    "storybooks": (395, 1990),
    "pens": (65, 295),
    "files": (115, 390),
    "towels": (450, 1990),
    "bowls of noodles": (350, 650),
    "cups of bubble tea": (240, 480),
    "packets of tissue paper": (65, 220),
    "bottles of shampoo": (390, 990),
    "notebooks": (95, 390),
    "T-shirts": (690, 1990),
}
ITEM_POOL = list(ITEM_PRICES)
CHANGE_NOTES = (5, 10, 50, 100)
PRICE_RANGE = (65, 1990)
CHANGE_MIN = 10  # cents of change at least


def change_notes(cost: int) -> list[int]:
    """The notes a shopper would pay ``cost`` cents with: the smallest note that leaves at
    least 10 cents of change, and the next one up while it is at most 3 times the cost (a $10
    note for $4.05, never a $100 note for $14.60). None when a note would leave under 10 cents
    ($9.95: a $10 note too tight, a $50 note silly): the sampler draws again."""
    if any(0 < b * 100 - cost < CHANGE_MIN for b in CHANGE_NOTES):
        return []
    paying = [b for b in CHANGE_NOTES if b * 100 - cost >= CHANGE_MIN]
    return [b for b in paying[:2] if b == paying[0] or b * 100 <= 3 * cost]


class MoneyChangeSolver:
    """``n`` items at ``price`` cents each, paid with a ``note``-dollar note; find the change."""

    ITEM_POOL = ITEM_POOL

    def sample(self, schema: dict, rng: random.Random) -> dict:
        while True:
            item = rng.choice(ITEM_POOL)
            lo, hi = ITEM_PRICES[item]
            price = 5 * rng.randint(lo // 5, hi // 5)
            if price % 100 == 0:
                continue
            n = rng.randint(2, 9)
            notes = change_notes(n * price)
            if not notes:
                continue
            return {
                "name": rng.choice(NAME_POOL),
                "item": item,
                "n": n,
                "price": price,
                "note": rng.choice(notes),
            }

    def solve(self, params: dict) -> dict:
        n, price, note = params["n"], params["price"], params["note"]
        cost = n * price
        change = note * 100 - cost
        return {
            "answer": money_answer(change),
            "intermediates": {
                "price_text": money(price),
                "price_plain": plain(price),
                "note_text": f"${note}",
                "cost_text": money(cost),
                "cost_plain": plain(cost),
                "change_text": money(change),
            },
        }

    def cosmetic_problem(self, params: dict) -> str | None:
        """Why a swapped item would not read as real ("T-shirts at $1.20 each"), or None."""
        lo, hi = ITEM_PRICES.get(params["item"], (0, -1))
        if lo <= params["price"] <= hi:
            return None
        fits = [i for i, (a, b) in ITEM_PRICES.items() if a <= params["price"] <= b]
        return (
            f"{params['item'][0].upper()}{params['item'][1:]} at {money(params['price'])} each "
            f"would not be a real price. Choose one of: {', '.join(fits)}."
        )

    @spread_sides
    def distractors(self, params: dict, solution: dict) -> list[tuple[int | Fraction, str]]:
        """Change slips, as money (whole cents), best first."""
        n, price, note = params["n"], params["price"], params["note"] * 100
        cost = n * price
        out: list[tuple[int | Fraction, str]] = [
            (_c(cost), "gave the total cost instead of the change"),
            (_c(note - price), "found the change for one item only"),
            (_c(note - (n - 1) * price), "paid for one item too few"),
            (_c(note - (n + 1) * price), "paid for one item too many"),
        ]
        if cost % 100:  # took the dollars away but kept the cents: $50 − $34.65 → $16.65
            out.append(
                (
                    _c(note - cost // 100 * 100 + cost % 100),
                    "subtracted the dollars and kept the cents",
                )
            )
        out += [(_c(note - v), why) for v, why in carry_slips(price, n)]
        return out

    def validate(self, params: dict, solution: dict) -> dict:
        n, price, note = params["n"], params["price"], params["note"]
        change = Fraction(str(solution["answer"]["value"])) * 100
        checks = {
            "shape": 2 <= n <= 9
            and PRICE_RANGE[0] <= price <= PRICE_RANGE[1]
            and price % 5 == 0
            and price % 100 != 0,
            "sensible_note": note in change_notes(n * price),
            "price_suits_item": self.cosmetic_problem(params) is None,
            "change_at_least_10_cents": change.denominator == 1 and change >= CHANGE_MIN,
            # the change and what was spent add up to the note
            "answer_verified": change + n * price == note * 100,
        }
        return {"ok": all(checks.values()), "checks": checks}


# ------------------------------------------------------------------ packs (unit price, least cost)

# template -> one item, many items, small pack, small packs, big pack, big packs,
#             price of one item (cents) range
PACKS: dict[str, tuple[str, str, str, str, str, str, tuple[int, int]]] = {
    "muffins": ("muffin", "muffins", "packet", "packets", "box", "boxes", (90, 250)),
    "pencils": ("pencil", "pencils", "packet", "packets", "box", "boxes", (20, 90)),
    "drinks": ("can of drink", "cans of drink", "pack", "packs", "carton", "cartons", (60, 160)),
    "balls": ("tennis ball", "tennis balls", "tube", "tubes", "box", "boxes", (150, 400)),
    "buns": ("bun", "buns", "bag", "bags", "tray", "trays", (50, 150)),
}
SMALL_SIZES = (2, 6)
BIG_SIZES = (6, 8, 10, 12)
GAP = (10, 50)  # cents between the two prices of one item
SAVE_MIN, SAVE_MAX = 12, 60  # items bought in the unit-price question


def _draw_packs(rng: random.Random, template: str) -> tuple[int, int, int, int]:
    """Two pack sizes and their prices in cents, each a whole number of 5 cents per item.
    The two prices of one item are 10 to 50 cents apart; the big pack is usually the cheaper
    per item (a bulk buy), sometimes the dearer (the small pack is on offer)."""
    lo, hi = PACKS[template][6]
    while True:
        small = rng.randint(*SMALL_SIZES)
        big = rng.choice([b for b in BIG_SIZES if b >= small + 2])
        u_small = 5 * rng.randint(lo // 5, hi // 5)
        gap = 5 * rng.randint(GAP[0] // 5, GAP[1] // 5)
        u_big = u_small - gap if rng.random() < 0.75 else u_small + gap
        if lo <= u_big <= hi and big * u_big > small * u_small:
            return small, big, small * u_small, big * u_big


def _packs_ok(params: dict) -> bool:
    lo, hi = PACKS[params["template"]][6]
    small, big = params["small"], params["big"]
    ps, pb = params["small_price"], params["big_price"]
    return (
        SMALL_SIZES[0] <= small <= SMALL_SIZES[1]
        and big in BIG_SIZES
        and big >= small + 2
        and ps % small == 0
        and pb % big == 0
        and all(lo <= u <= hi and u % 5 == 0 for u in (ps // small, pb // big))
        and GAP[0] <= abs(ps // small - pb // big) <= GAP[1]
        and pb > ps  # the big pack costs more than the small one
    )


class MoneyUnitPriceSolver:
    """A ``small`` pack costs ``small_price`` cents and a ``big`` pack ``big_price`` cents;
    ``total`` items (a common multiple of both sizes) are bought in the cheaper packs instead
    of the dearer ones: how much is saved?"""

    def sample(self, schema: dict, rng: random.Random) -> dict:
        template = rng.choice(sorted(PACKS))
        while True:
            small, big, ps, pb = _draw_packs(rng, template)
            step = math.lcm(small, big)
            totals = [t for t in range(step, SAVE_MAX + 1, step) if t >= SAVE_MIN]
            if totals:
                return {
                    "name": rng.choice(NAME_POOL),
                    "template": template,
                    "small": small,
                    "big": big,
                    "small_price": ps,
                    "big_price": pb,
                    "total": rng.choice(totals),
                }

    def solve(self, params: dict) -> dict:
        one, many, sp, sps, bp, bps, _ = PACKS[params["template"]]
        small, big, ps, pb, total = (
            params["small"],
            params["big"],
            params["small_price"],
            params["big_price"],
            params["total"],
        )
        n_small, n_big = total // small, total // big
        cost_small, cost_big = n_small * ps, n_big * pb
        if cost_big < cost_small:
            cheap, dear = bps, sps
        else:
            cheap, dear = sps, bps
        saved = abs(cost_small - cost_big)
        return {
            "answer": money_answer(saved),
            "intermediates": {
                "s1": f"A {sp} of {small} {many} costs {stem_money(ps)}. "
                f"A {bp} of {big} {many} costs {stem_money(pb)}. ",
                "s2": f" wants to buy {total} {many}. How much less will ",
                "s3": f" pay by buying them in {cheap} than in {dear}?",
                "step1": f"Cost of {total} {many} in {sps} = {n_small} × {money(ps)} "
                f"= {money(cost_small)}.",
                "expr1": f"{n_small}*{plain(ps)}",
                "step2": f"Cost of {total} {many} in {bps} = {n_big} × {money(pb)} "
                f"= {money(cost_big)}.",
                "expr2": f"{n_big}*{plain(pb)}",
                "step3": f"Amount saved = {money(max(cost_small, cost_big))} − "
                f"{money(min(cost_small, cost_big))} = {money(saved)}.",
                "expr3": f"{plain(max(cost_small, cost_big))}-{plain(min(cost_small, cost_big))}",
                "one": one,
            },
        }

    @spread_sides
    def distractors(self, params: dict, solution: dict) -> list[tuple[int | Fraction, str]]:
        """Saving slips, as money, best first."""
        one, many, sp, sps, bp, bps, _ = PACKS[params["template"]]
        small, big, ps, pb, total = (
            params["small"],
            params["big"],
            params["small_price"],
            params["big_price"],
            params["total"],
        )
        cost_small, cost_big = total // small * ps, total // big * pb
        gap = abs(pb - ps)
        return [
            (_c(abs(ps // small - pb // big)), f"gave the saving on one {one} only"),
            (_c(small * abs(ps // small - pb // big)), f"gave the saving on {small} {many} only"),
            (_c(big * abs(ps // small - pb // big)), f"gave the saving on {big} {many} only"),
            (_c(gap), f"found the difference in the prices of one {sp} and one {bp}"),
            (_c(total // big * gap), f"multiplied the difference in pack prices by the {bps}"),
            (_c(total // small * gap), f"multiplied the difference in pack prices by the {sps}"),
            (_c(min(cost_small, cost_big)), "gave the cost in the cheaper packs"),
            (_c(max(cost_small, cost_big)), "gave the cost in the dearer packs"),
        ]

    def validate(self, params: dict, solution: dict) -> dict:
        small, big, ps, pb, total = (
            params["small"],
            params["big"],
            params["small_price"],
            params["big_price"],
            params["total"],
        )
        saved = Fraction(str(solution["answer"]["value"])) * 100
        checks = {
            "packs_realistic": _packs_ok(params),
            "whole_packs_either_way": total % small == 0 and total % big == 0,
            "total_in_range": SAVE_MIN <= total <= SAVE_MAX,
            # the saving on each item, times the number of items
            "answer_verified": saved.denominator == 1
            and saved * small * big == total * abs(ps * big - pb * small),
        }
        return {"ok": all(checks.values()), "checks": checks}


TOTAL_RANGE = (12, 40)


def _cheaper_size(small: int, big: int, ps: int, pb: int) -> int:
    """The size of the pack with the lower price per item."""
    return big if pb * small < ps * big else small


def combos(small: int, big: int, total: int) -> list[tuple[int, int]]:
    """Every (small packs, big packs) that make exactly ``total`` items."""
    return [
        (a, (total - a * small) // big)
        for a in range(total // small + 1)
        if (total - a * small) % big == 0
    ]


class MoneyLeastCostSolver:
    """The least cost of exactly ``total`` items sold in ``small`` packs at ``small_price`` cents
    and ``big`` packs at ``big_price`` cents; at least two ways to make ``total``,
    and the cheaper packs alone cannot make it."""

    def sample(self, schema: dict, rng: random.Random) -> dict:
        template = rng.choice(sorted(PACKS))
        while True:
            small, big, ps, pb = _draw_packs(rng, template)
            total = rng.randint(*TOTAL_RANGE)
            if len(combos(small, big, total)) >= 2 and total % _cheaper_size(small, big, ps, pb):
                return {
                    "name": rng.choice(NAME_POOL),
                    "template": template,
                    "small": small,
                    "big": big,
                    "small_price": ps,
                    "big_price": pb,
                    "total": total,
                }

    @staticmethod
    def _best(params: dict) -> tuple[int, int]:
        small, big = params["small"], params["big"]
        ways = combos(small, big, params["total"])
        # the cheaper pack per item: as many of those as still make the total exactly
        if params["big_price"] * small < params["small_price"] * big:
            return max(ways, key=lambda w: w[1])
        return max(ways, key=lambda w: w[0])

    def solve(self, params: dict) -> dict:
        one, many, sp, sps, bp, bps, _ = PACKS[params["template"]]
        small, big, ps, pb, total = (
            params["small"],
            params["big"],
            params["small_price"],
            params["big_price"],
            params["total"],
        )
        us, ub = ps // small, pb // big
        a, b = self._best(params)
        cost = a * ps + b * pb
        cheap_one, cheaper = (bp, bps) if ub < us else (sp, sps)
        buys = []
        terms = []
        exprs = []
        if b:
            buys.append(f"{b} {bp if b == 1 else bps}")
            terms.append(f"{b} × {money(pb)}")
            exprs.append(f"{b}*{plain(pb)}")
        if a:
            buys.append(f"{a} {sp if a == 1 else sps}")
            terms.append(f"{a} × {money(ps)}")
            exprs.append(f"{a}*{plain(ps)}")
        made = " + ".join(
            t for t in (f"{b} × {big}" if b else "", f"{a} × {small}" if a else "") if t
        )
        return {
            "answer": money_answer(cost),
            "intermediates": {
                "s1": f"{many[0].upper()}{many[1:]} are sold in {sps} of {small} for "
                f"{stem_money(ps)} or in {bps} of {big} for {stem_money(pb)}. ",
                "s2": f" wants to buy exactly {total} {many}. What is the least amount of money ",
                "s3": " must pay?",
                "step1": f"Cost of 1 {one}: in a {sp}, {money(ps)} ÷ {small} = {money(us)}; "
                f"in a {bp}, {money(pb)} ÷ {big} = {money(ub)}. A {one} costs less in a "
                f"{cheap_one}, so buy as many {cheaper} as possible.",
                "expr1": f"{plain(min(ps * big, pb * small) // (small * big))}",
                "step2": f"{total} = {made}, so buy {' and '.join(buys)}.",
                "expr2": f"{b}*{big}+{a}*{small}",
                "step3": f"Least amount = {' + '.join(terms)} = {money(cost)}.",
                "expr3": "+".join(exprs),
            },
        }

    @spread_sides
    def distractors(self, params: dict, solution: dict) -> list[tuple[int | Fraction, str]]:
        """Other ways of buying, and per-item slips, as money, best first."""
        one, many, sp, sps, bp, bps, _ = PACKS[params["template"]]
        small, big, ps, pb, total = (
            params["small"],
            params["big"],
            params["small_price"],
            params["big_price"],
            params["total"],
        )
        best = self._best(params)
        out: list[tuple[int | Fraction, str]] = []
        for a, b in sorted(combos(small, big, total), key=lambda w: w[0] * ps + w[1] * pb):
            if (a, b) != best:
                bought = " and ".join(
                    count(k, o, m) for k, o, m in ((a, sp, sps), (b, bp, bps)) if k
                )
                only = "" if a and b else "only "
                out.append((_c(a * ps + b * pb), f"bought {only}{bought}, which costs more"))
        us, ub = ps // small, pb // big
        out.append(
            (_c(total * min(us, ub)), f"priced all {total} {many} at the cheaper price of one")
        )
        out.append(
            (_c(total * max(us, ub)), f"priced all {total} {many} at the dearer price of one")
        )
        size, price, pack, packs = (big, pb, bp, bps) if ub < us else (small, ps, sp, sps)
        dear_one = sp if ub < us else bp
        fit, left = divmod(total, size)  # left > 0: the cheaper packs alone cannot make it
        out += [
            (
                _c(fit * price),
                f"left out the {'' if left == 1 else f'{left} '}{one if left == 1 else many} "
                f"the {packs} could not make up",
            ),
            (
                _c(fit * price + left * max(us, ub)),
                f"bought the {one if left == 1 else f'{left} {many}'} left over at the price "
                "of one in a "
                f"{dear_one}",
            ),
            (
                _c((fit + 1) * price),
                f"bought {count(fit + 1, pack, packs)}, which gives more than {total}",
            ),
        ]
        return out

    def validate(self, params: dict, solution: dict) -> dict:
        small, big, ps, pb, total = (
            params["small"],
            params["big"],
            params["small_price"],
            params["big_price"],
            params["total"],
        )
        cents = Fraction(str(solution["answer"]["value"])) * 100
        costs = [a * ps + b * pb for a, b in combos(small, big, total)]
        checks = {
            "packs_realistic": _packs_ok(params),
            "total_in_range": TOTAL_RANGE[0] <= total <= TOTAL_RANGE[1],
            "a_real_choice": len(costs) >= 2,
            # the cheaper packs alone cannot make the total: the pupil has to mix
            "needs_a_mix": total % _cheaper_size(small, big, ps, pb) != 0,
            # the cheapest of every way of making exactly the total
            "answer_verified": cents.denominator == 1 and cents == min(costs),
        }
        return {"ok": all(checks.values()), "checks": checks}


register("money_coins", MoneyCoinsSolver())
register("money_change", MoneyChangeSolver())
register("money_unit_price", MoneyUnitPriceSolver())
register("money_least_cost", MoneyLeastCostSolver())

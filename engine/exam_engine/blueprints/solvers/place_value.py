"""Solvers for three 1-mark Booklet A place-value blueprints (EXA-196).

* ``whole_numbers_numerals``    — "Which of the following is three hundred and six thousand
  and forty in numerals?", or the other way round ("Which of the following is 306 040 in
  words?"). The wrong options are the zero slips pupils make: a zero in the wrong place, or the
  thousands and the ones written side by side without their zeros (30 640).
* ``whole_numbers_place_value`` — "In 4 805 362, what is the value of the digit 8?", or "which
  digit is in the ten thousands place?" (7-digit numbers).
* ``decimals_place_value``      — the same for a decimal with 3 decimal places: "In 31.468,
  what is the value of the digit 6?" (0.06), or "which digit is in the hundredths place?", where
  the hundreds digit is the classic wrong option.

All three ask multiple choice themselves: their options are numerals with a space between the
groups of three digits, or number words, which a converted copy (``mcq.to_mcq``) cannot print.
So they go only in multiple-choice slots (``paper._fits``). None is on a difficulty ladder.

Numerals print as PSLE prints them: groups of three digits separated by a space (``306 040``);
a 4-digit number is written without one (``8000``).
"""

from __future__ import annotations

import itertools
import random
from fractions import Fraction

from ..registry import register
from .decimals import dec

_ONES = [
    "zero", "one", "two", "three", "four", "five", "six", "seven", "eight", "nine", "ten",
    "eleven", "twelve", "thirteen", "fourteen", "fifteen", "sixteen", "seventeen", "eighteen",
    "nineteen",
]  # fmt: skip
_TENS = ["", "", "twenty", "thirty", "forty", "fifty", "sixty", "seventy", "eighty", "ninety"]


def numeral(n: int) -> str:
    """``306040`` -> ``306 040``; a number below 10 000 has no space (``8000``)."""
    s = str(n)
    if len(s) <= 4:
        return s
    groups: list[str] = []
    while s:
        groups.insert(0, s[-3:])
        s = s[:-3]
    return " ".join(groups)


def _below_hundred(n: int) -> str:
    if n < 20:
        return _ONES[n]
    tens, ones = divmod(n, 10)
    return _TENS[tens] + (f"-{_ONES[ones]}" if ones else "")


def _below_thousand(n: int) -> str:
    hundreds, rest = divmod(n, 100)
    if not hundreds:
        return _below_hundred(rest)
    head = f"{_ONES[hundreds]} hundred"
    return f"{head} and {_below_hundred(rest)}" if rest else head


def words(n: int) -> str:
    """A whole number below ten million in words, as PSLE writes it: ``three hundred and six
    thousand and forty``, ``four million, eight hundred and five thousand, three hundred and
    sixty-two``."""
    if not 0 < n < 10_000_000:
        raise ValueError(n)
    millions, rest = divmod(n, 1_000_000)
    thousands, ones = divmod(rest, 1000)
    parts = []
    if millions:
        parts.append(f"{_below_thousand(millions)} million")
    if thousands:
        parts.append(f"{_below_thousand(thousands)} thousand")
    text = ", ".join(parts)
    if ones:
        if parts and ones < 100:
            text += f" and {_below_hundred(ones)}"
        else:
            text = ", ".join([*parts, _below_thousand(ones)])
    return text


def _groups(n: int) -> list[int]:
    """The groups of three digits, highest first, without leading zero groups."""
    out: list[int] = []
    while n:
        n, g = divmod(n, 1000)
        out.insert(0, g)
    return out


def _zero_moves(group: int) -> list[int]:
    """The group's three digits with its zeros moved and its other digits kept in order
    (``306`` -> 360, 36; ``40`` -> 400, 4)."""
    digits = f"{group:03d}"
    nonzero = [d for d in digits if d != "0"]
    out = []
    for mask in range(8):  # which of the 3 places hold the non-zero digits
        places = [i for i in range(3) if mask >> (2 - i) & 1]
        if len(places) != len(nonzero):
            continue
        cells = ["0"] * 3
        for i, d in zip(places, nonzero, strict=True):
            cells[i] = d
        v = int("".join(cells))
        if v != group and v not in out:
            out.append(v)
    return out


def _join(groups: list[int]) -> int:
    return int("".join(f"{x:03d}" if j else str(x) for j, x in enumerate(groups)))


def numeral_slips(n: int) -> list[tuple[int, str]]:
    """Wrong numerals for ``n`` with the slip behind each, best first, distinct: the groups
    written side by side, a zero moved in one group, then zeros moved in two groups (keeping
    the number of digits)."""
    groups = _groups(n)
    names = ["millions", "thousands", "ones"][-len(groups) :]
    out: list[tuple[int, str]] = []
    side_by_side = int("".join(str(g) for g in groups))
    if side_by_side != n:
        out.append((side_by_side, "wrote the groups side by side, leaving out their zeros"))
    moves = [
        (i, moved)
        for i, g in enumerate(groups)
        for moved in _zero_moves(g)
        if not (i == 0 and moved == 0)
    ]
    for i, moved in moves:
        changed = [*groups[:i], moved, *groups[i + 1 :]]
        out.append((_join(changed), f"put a zero in the wrong place in the {names[i]}"))
    for (i, a), (j, b) in itertools.combinations(moves, 2):
        changed = list(groups)
        changed[i], changed[j] = a, b
        # same number of digits: 6 070 040 as 6 007 004, never 808 007 as 88 070
        if i != j and len(str(_join(changed))) == len(str(n)):
            why = f"put zeros in the wrong places in the {names[i]} and the {names[j]}"
            out.append((_join(changed), why))
    seen = {n}
    kept = []
    for v, why in out:
        # at most one digit short: 2 040 009 read as 2409 is no one's slip
        if v not in seen and 0 < v < 10_000_000 and len(str(v)) >= len(str(n)) - 1:
            kept.append((v, why))
            seen.add(v)
    return kept


def _groups_apart(a: int, b: int) -> int:
    """In how many of the three groups of digits ``a`` and ``b`` differ."""
    x, y = f"{a:09d}", f"{b:09d}"
    return sum(x[k : k + 3] != y[k : k + 3] for k in (0, 3, 6))


def hubs(values: list[int]) -> list[int]:
    """The options one group away from every other option. When only the answer is one, a
    pupil could pick it without reading the number (every slip changes one group of it)."""
    return [v for v in values if all(_groups_apart(v, w) == 1 for w in values if w != v)]


def most_central(values: list[int]) -> list[int]:
    """The options differing from the others in the fewest groups in all."""
    far = {v: sum(_groups_apart(v, w) for w in values) for v in values}
    return [v for v in values if far[v] == min(far.values())]


def numeral_wrong_options(n: int, below: int) -> list[tuple[int, str]]:
    """The three wrong options: no option the only hub (the answer least of all), ``below``
    of them smaller than the answer when the slips allow (options print in order of size),
    then the likeliest slips."""
    slips = numeral_slips(n)[:12]
    best: tuple | None = None
    for trio in itertools.combinations(range(len(slips)), 3):
        values = [n, *(slips[k][0] for k in trio)]
        h = hubs(values)
        score = (
            # no lone hub, least of all the answer; nor the answer alone nearest the others
            2 if h == [n] or most_central(values) == [n] else int(len(h) == 1),
            abs(sum(slips[k][0] < n for k in trio) - below),
            sum(trio),
        )
        if best is None or score < best[0]:
            best = (score, trio)
    return [slips[k] for k in best[1]] if best else slips


def _options_in_order(values: list, answer, texts: dict) -> tuple[list[dict], str]:
    """Text options in ascending order of ``values``, and the correct label."""
    ordered = sorted(values)
    # not four only for params ``validate`` turns down
    options = [{"label": str(i + 1), "text": texts[v]} for i, v in enumerate(ordered)]
    return options, str(ordered.index(answer) + 1)


def _others(wrong: list[tuple[int, str]]) -> str:
    """The wrong options' reasons in label order: ``(1) ...; (3) ...``."""
    return "; ".join(f"({i + 1}) {reason}" for i, reason in sorted(wrong))


# ------------------------------------------------------------------ numerals and words


class WholeNumbersNumeralsSolver:
    """``number`` — 100 000 to 9 999 999 with zeros inside its groups; ``ask`` — ``numerals``
    (the number given in words) or ``words`` (given in numerals); ``below`` — how many wrong
    options are smaller than the answer when the slips allow, so its place varies."""

    def sample(self, schema: dict, rng: random.Random) -> dict:
        shapes = ["a0b", "ab0", "0ab", "00a", "0a0", "a00", "abc"]
        below = rng.randint(0, 3)  # drawn once, so every place is as likely
        while True:
            millions = rng.choice([0, 0, rng.randint(1, 9)])
            gs = []
            for _ in range(2):
                shape = rng.choice(shapes)
                gs.append(int("".join(str(rng.randint(1, 9)) if c != "0" else "0" for c in shape)))
            n = millions * 1_000_000 + gs[0] * 1000 + gs[1]
            params = {
                "number": n,
                "ask": rng.choice(["numerals", "words"]),
                "below": below,
            }
            if not (self._ok(params) and sum(f"{g:03d}".count("0") for g in gs) >= 2):
                continue
            # numbers whose slips put the answer where ``below`` asks, so its place is even,
            # and leave it neither the lone hub nor alone nearest the other options
            wrong = numeral_wrong_options(n, below)
            values = [n, *(v for v, _ in wrong)]
            if (
                sum(v < n for v, _ in wrong) == below
                and hubs(values) != [n]
                and most_central(values) != [n]
            ):
                return params

    @staticmethod
    def _ok(params: dict) -> bool:
        n = params["number"]
        return (
            100_000 <= n <= 9_999_999
            and (n // 1000) % 1000 != 0  # a thousands group to read
            and len(numeral_slips(n)) >= 3
        )

    def solve(self, params: dict) -> dict:
        n, ask = params["number"], params["ask"]
        wrong = numeral_wrong_options(n, params["below"])
        values = [n, *(v for v, _ in wrong)]
        show = numeral if ask == "numerals" else words
        options, correct = _options_in_order(values, n, {v: show(v) for v in values})
        why = _others([(sorted(values).index(v), reason) for v, reason in wrong])
        groups = _groups(n)
        reading = ", ".join(
            f"{words(g * 1000**k)} = {numeral(g * 1000**k)}"
            for k, g in zip(range(len(groups) - 1, -1, -1), groups, strict=True)
            if g
        )
        if ask == "numerals":
            question = f"Which of the following is {words(n)} in numerals?"
        else:
            question = f"Which of the following is {numeral(n)} in words?"
        return {
            "answer": {"type": "choice", "options": options, "correct": correct},
            "intermediates": {
                "question": question,
                "step1": f"Read the number group by group: {reading}.",
                "step2": f"So {words(n)} is {numeral(n)}, option ({correct}).",
                "step3": f"The others: {why}.",
            },
        }

    def validate(self, params: dict, solution: dict) -> dict:
        n = params["number"]
        answer = solution["answer"]
        texts = [o["text"] for o in answer["options"]]
        right = next(o["text"] for o in answer["options"] if o["label"] == answer["correct"])
        show = numeral if params["ask"] == "numerals" else words
        checks = {
            "params_in_range": self._ok(params),
            "four_different_options": len(set(texts)) == 4,
            "answer_verified": right == show(n) and int(numeral(n).replace(" ", "")) == n,
        }
        return {"ok": all(checks.values()), "checks": checks}


# ------------------------------------------------------------------ place value

WHOLE_PLACES = [
    "ones",
    "tens",
    "hundreds",
    "thousands",
    "ten thousands",
    "hundred thousands",
    "millions",
]
DECIMAL_PLACES = {-1: "tenths", -2: "hundredths", -3: "thousandths"}
ASKS = ("value", "digit")


def _digit_at(thousandths: int, place: int) -> int:
    """The digit of ``thousandths / 1000`` in the place worth ``10 ** place``."""
    return thousandths // 10 ** (place + 3) % 10


def _place_name(place: int) -> str:
    return WHOLE_PLACES[place] if place >= 0 else DECIMAL_PLACES[place]


def _number_text(thousandths: int, decimal: bool) -> str:
    if decimal:
        return dec(Fraction(thousandths, 1000))
    return numeral(thousandths // 1000)


def _value_text(v: Fraction) -> str:
    return numeral(int(v)) if v.denominator == 1 else dec(v)


class _PlaceValueSolver:
    """Shared by the whole-number and decimal place-value blueprints. Numbers are held as whole
    thousandths so one digit routine serves both; ``place`` is the power of ten the asked
    digit is worth (0 = ones, -2 = hundredths)."""

    decimal = False
    places: tuple[int, ...] = ()  # every place the number has

    def _number(self, params: dict) -> int:
        raise NotImplementedError

    def _all_places(self, params: dict) -> list[int]:
        raise NotImplementedError

    def _askable(self) -> tuple[int, ...]:
        raise NotImplementedError

    def _digits(self, params: dict) -> dict[int, int]:
        t = self._number(params)
        return {p: _digit_at(t, p) for p in self._all_places(params)}

    def _choices(self, params: dict) -> list[tuple[Fraction, str]]:
        """The correct option first, then three wrong ones, each with its reason."""
        place, ask = params["place"], params["ask"]
        digits = self._digits(params)
        d = digits[place]
        if ask == "value":
            low = params["low"]
            out = [(d * Fraction(10) ** place, "")]
            a = "an" if d == 8 else "a"
            for p in range(low, low + 4):
                if p != place:
                    why = f"the value of {a} {d} in the {_place_name(p)} place"
                    out.append((d * Fraction(10) ** p, why))
            return out
        # which digit is in the place: the mirror place (hundredths / hundreds) first
        prefer = [-place, place + 1, place - 1, -place - 1, place + 2, place - 2]
        if place >= 0:
            prefer = [place + 1, place - 1, place + 2, place - 2, place + 3, place - 3]
        out = [(Fraction(d), "")]
        for p in prefer:
            if p in digits and p != place and all(digits[p] != v for v, _ in out):
                out.append((Fraction(digits[p]), f"the digit in the {_place_name(p)} place"))
            if len(out) == 4:
                break
        return out

    def _ok(self, params: dict) -> bool:
        place, ask = params["place"], params["ask"]
        digits = self._digits(params)
        if place not in self._askable() or place not in digits:
            return False
        if self.decimal and self._number(params) % 10 == 0:  # 3 decimal places, all printed
            return False
        if ask == "value":
            low = params["low"]
            window = range(low, low + 4)
            return (
                digits[place] != 0
                and list(digits.values()).count(digits[place]) == 1  # "the digit 6" is one digit
                and place in window
                and all(p in digits for p in window)
            )
        return len(self._choices(params)) == 4

    def solve(self, params: dict) -> dict:
        place, ask = params["place"], params["ask"]
        t = self._number(params)
        choices = self._choices(params)
        answer = choices[0][0]
        values = [v for v, _ in choices]
        options, correct = _options_in_order(values, answer, {v: _value_text(v) for v in values})
        order = sorted(values)
        why = _others([(order.index(v), f"is {r}") for v, r in choices[1:]])
        d = _digit_at(t, place)
        name = _place_name(place)
        number = _number_text(t, self.decimal)
        if ask == "value":
            worth = numeral(10**place) if place >= 0 else dec(Fraction(1, 10**-place))
            step = (
                f"In {number}, the digit {d} is in the {name} place. "
                f"Its value is {d} × {worth} = {_value_text(answer)}."
            )
        else:
            step = f"In {number}, the digit in the {name} place is {d}."
        if ask == "value":
            question = f"In {number}, what is the value of the digit {d}?"
        else:
            question = f"In {number}, which digit is in the {name} place?"
        return {
            "answer": {"type": "choice", "options": options, "correct": correct},
            "intermediates": {
                "question": question,
                "step1": step + f" This is option ({correct}).",
                "step2": f"The others: {why}.",
            },
        }

    def validate(self, params: dict, solution: dict) -> dict:
        place = params["place"]
        t = self._number(params)
        answer = solution["answer"]
        texts = [o["text"] for o in answer["options"]]
        right = next(o["text"] for o in answer["options"] if o["label"] == answer["correct"])
        d = _digit_at(t, place)
        # read back from the printed number: the digit that many places from the point
        printed = _number_text(t, self.decimal).replace(" ", "")
        whole, _, frac = printed.partition(".")
        ok = self._ok(params)
        read = None
        if ok:
            read = int(whole[-1 - place]) if place >= 0 else int(frac[-place - 1])
        want = d * Fraction(10) ** place if params["ask"] == "value" else Fraction(d)
        checks = {
            "params_in_range": ok,
            "four_different_options": len(set(texts)) == 4,
            "digit_read_from_the_print": read == d,
            "answer_verified": right == _value_text(want),
        }
        return {"ok": all(checks.values()), "checks": checks}


class WholeNumbersPlaceValueSolver(_PlaceValueSolver):
    """``number`` — 7 digits; ``ask`` — value of a digit, or the digit in a place; ``place`` —
    0 (ones) to 6 (millions); ``low`` — the lowest place of the four values offered (value)."""

    def _number(self, params: dict) -> int:
        return params["number"] * 1000

    def _all_places(self, params: dict) -> list[int]:
        return list(range(len(str(params["number"]))))

    def _askable(self) -> tuple[int, ...]:
        return (1, 2, 3, 4, 5, 6)

    def sample(self, schema: dict, rng: random.Random) -> dict:
        while True:
            n = rng.randint(1_000_000, 9_999_999)
            if rng.random() < 0.5:  # a zero or two inside, as real questions have
                s = list(str(n))
                for i in rng.sample(range(1, 7), rng.randint(1, 2)):
                    s[i] = "0"
                n = int("".join(s))
            ask = rng.choice(ASKS)
            place = rng.randint(1, 6)
            low = rng.randint(max(0, place - 3), min(place, 3))
            params = {"number": n, "ask": ask, "place": place, "low": low}
            if self._ok(params):
                return params


class DecimalsPlaceValueSolver(_PlaceValueSolver):
    """``thousandths`` — the decimal as whole thousandths (31468 is 31.468: 1 to 3 whole digits,
    3 decimal places, the last not 0); ``ask``; ``place`` — -1 (tenths) to -3 (thousandths);
    ``low`` — the lowest place of the four values offered (value)."""

    decimal = True

    def _number(self, params: dict) -> int:
        return params["thousandths"]

    def _all_places(self, params: dict) -> list[int]:
        whole = params["thousandths"] // 1000
        return [*range(-3, 0), *range(len(str(whole)))]

    def _askable(self) -> tuple[int, ...]:
        return (-1, -2, -3)

    def sample(self, schema: dict, rng: random.Random) -> dict:
        while True:
            whole = rng.choice([rng.randint(1, 9), rng.randint(10, 99), rng.randint(100, 999)])
            frac = rng.randint(1, 999)
            ask = rng.choice(ASKS)
            place = rng.choice([-1, -2, -3])
            top = len(str(whole)) - 1
            low = rng.randint(max(-3, place - 3), min(place, top - 3))
            params = {"thousandths": whole * 1000 + frac, "ask": ask, "place": place, "low": low}
            if frac % 10 and self._ok(params):
                return params


register("whole_numbers_numerals", WholeNumbersNumeralsSolver())
register("whole_numbers_place_value", WholeNumbersPlaceValueSolver())
register("decimals_place_value", DecimalsPlaceValueSolver())

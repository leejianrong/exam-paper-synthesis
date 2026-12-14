"""Solvers for three 1-mark Booklet A measurement blueprints (P8e batch 3, EXA-145; EXA-196).

* ``measurement_conversion`` — a measurement in the larger unit, as a decimal ("Express
  3.45 km in m.") or in compound units ("Express 2 kg 75 g in g."), written in the smaller
  unit: km/m, kg/g, ℓ/mℓ (1 to 1000).
* ``time_duration``          — "A concert started at 10.45 a.m. and ended at 12.20 p.m.
  How many minutes did the concert last?" (12-hour clock, crossing at least one hour).
* ``measurement_order``      — "Arrange 1.2 kg, 1050 g, 1¼ kg and 1 kg 25 g in order, starting
  from the lightest." (EXA-196). The options are the four measurements in four orders, so it
  asks multiple choice itself; the wrong orders come from the classic slips (the units left
  out, 1 kg 350 g read as 450 g (1 kg taken as 100 g), 1.05 kg as 1 kg 5 g, 1¼ kg as
  1.4 kg, or two of these at once), then two neighbours swapped; never the reverse order, and
  never so that the answer is the one order nearest all the others.

None is on a difficulty ladder (see ``number_sense``): each is one 1-mark skill.

Exact by construction (ADR-0014): a measurement is held as a whole number of the smaller
unit (``whole`` × 1000 + ``part``) and a time as whole minutes after midnight. Litres print
as ℓ / mℓ through :func:`units.printed_unit`; the stored unit codes stay ASCII.

The ``event`` noun (time) is cosmetic (W1a): it appears only in the YAML template.
"""

from __future__ import annotations

import itertools
import random
from fractions import Fraction

from ...units import printed_unit
from ..base import spread_sides
from ..registry import register
from .decimals import dec

# ------------------------------------------------------------------ conversion

# pair -> (larger unit, smaller unit), 1 larger = 1000 smaller
PAIRS: dict[str, tuple[str, str]] = {"km_m": ("km", "m"), "kg_g": ("kg", "g"), "l_ml": ("l", "ml")}


def _amount(params: dict) -> int:
    """The measurement in the smaller unit."""
    return params["whole"] * 1000 + params["part"]


def _quantity(params: dict) -> str:
    """How the stem prints the measurement: ``3.45 km`` or ``2 kg 75 g``."""
    big, small = (printed_unit(u) for u in PAIRS[params["pair"]])
    if params["form"] == "decimal":
        return f"{dec(Fraction(_amount(params), 1000))} {big}"
    return f"{params['whole']} {big} {params['part']} {small}"


class MeasurementConversionSolver:
    """``pair`` — km_m, kg_g or l_ml; ``form`` — decimal or mixed; ``whole`` — the whole
    number of the larger unit (1-9); ``part`` — the rest, in the smaller unit (1-999)."""

    def sample(self, schema: dict, rng: random.Random) -> dict:
        pair = rng.choice(sorted(PAIRS))
        form = rng.choice(["decimal", "mixed"])
        whole = rng.randint(1, 9)
        if form == "decimal":
            places = rng.choice([1, 2, 2, 3, 3])
            if places == 1:
                part = 100 * rng.randint(1, 9)
            elif places == 2:
                part = 10 * rng.choice([k for k in range(1, 100) if k % 10])
            else:
                part = rng.choice([k for k in range(1, 1000) if k % 10])
        else:  # mostly a part below 100, where the zero in 2075 is the trap
            part = 5 * rng.randint(1, 19) if rng.random() < 0.7 else 5 * rng.randint(21, 199)
        return {"pair": pair, "form": form, "whole": whole, "part": part}

    @staticmethod
    def _ok(params: dict) -> bool:
        return 1 <= params["whole"] <= 9 and 1 <= params["part"] <= 999

    def solve(self, params: dict) -> dict:
        big, small = (printed_unit(u) for u in PAIRS[params["pair"]])
        ans = _amount(params)
        if params["form"] == "decimal":
            x = dec(Fraction(ans, 1000))
            step = f"1 {big} = 1000 {small}, so {x} {big} = {x} × 1000 {small} = {ans} {small}."
            expr = f"{x}*1000"
        else:
            w, p = params["whole"], params["part"]
            step = (
                f"{w} {big} = {w * 1000} {small}, so {w} {big} {p} {small} = "
                f"{w * 1000} {small} + {p} {small} = {ans} {small}."
            )
            expr = f"{w}*1000+{p}"
        return {
            "answer": {"type": "integer", "value": ans, "unit": PAIRS[params["pair"]][1]},
            "intermediates": {
                "quantity": _quantity(params),
                "small": small,
                "step1": step,
                "e1": expr,
            },
        }

    @spread_sides
    def distractors(self, params: dict, solution: dict) -> list[tuple[int | Fraction, str]]:
        """Conversion slips, in the smaller unit, best first."""
        big, small = (printed_unit(u) for u in PAIRS[params["pair"]])
        w, p = params["whole"], params["part"]
        ans = _amount(params)
        out: list[tuple[int | Fraction, str]] = []
        if params["form"] == "decimal":
            digits = dec(Fraction(ans, 1000)).split(".")[1]
            out += [
                (Fraction(ans, 10), f"multiplied by 100 instead of 1000 (1 {big} = 100 {small})"),
                (w * 1000 + int(digits), f"read .{digits} {big} as {int(digits)} {small}"),
                (w * 1000, "left out the decimal part"),
                (ans * 10, "multiplied by 10 000 instead of 1000"),
            ]
        else:
            # "2 kg 75 g" written as 2.75 kg: the part read as decimal places
            as_decimal = Fraction(w) + Fraction(p, 10 ** len(str(p)))
            out += [
                (w * 100 + p, f"took 1 {big} as 100 {small}"),
                (as_decimal * 1000, f"wrote {w} {big} {p} {small} as {dec(as_decimal)} {big}"),
                (w * 1000, f"left out the {p} {small}"),
            ]
            if p < 100:  # the missing zero: 2 kg 75 g as 2 kg 750 g
                out.append((w * 1000 + p * 10, f"wrote {p} {small} as {p * 10} {small}"))
            out.append((w + p, f"added {w} and {p}"))
        out.append(((w + 1) * 1000, f"rounded up to {w + 1} {big} before converting"))
        return [(v, why) for v, why in out if v != ans]

    def validate(self, params: dict, solution: dict) -> dict:
        ans = solution["answer"]["value"]
        checks = {
            "params_in_range": self._ok(params),
            "unit_is_the_smaller_one": solution["answer"]["unit"] == PAIRS[params["pair"]][1],
            # converted back: the answer in the larger unit is the measurement asked about
            "answer_verified": Fraction(ans, 1000)
            == params["whole"] + Fraction(params["part"], 1000),
        }
        return {"ok": all(checks.values()), "checks": checks}


# ------------------------------------------------------------------ time

EVENT_POOL = [
    "concert",
    "school play",
    "football match",
    "piano lesson",
    "boat tour",
    "movie",
    "talk",
    "swimming lesson",
    "magic show",
]

_EARLIEST, _LATEST = 7 * 60, 22 * 60 + 55  # 7 a.m. to 10.55 p.m.


def clock(minutes: int) -> str:
    """A time of day on the 12-hour clock as PSLE prints it: ``10.45 a.m.``, ``12.20 p.m.``,
    ``11 a.m.``, ``12 noon``."""
    h, m = divmod(minutes, 60)
    if (h, m) == (12, 0):
        return "12 noon"
    suffix = "a.m." if h < 12 else "p.m."
    h12 = h % 12 or 12
    return f"{h12}.{m:02d} {suffix}" if m else f"{h12} {suffix}"


def _hm(minutes: int) -> str:
    h, m = divmod(minutes, 60)
    return " ".join(x for x in (f"{h} h" if h else "", f"{m} min" if m else "") if x)


class TimeDurationSolver:
    """``start`` — minutes after midnight; ``duration`` — whole minutes (a multiple of 5);
    ``event`` — cosmetic."""

    ITEM_POOL = EVENT_POOL

    def sample(self, schema: dict, rng: random.Random) -> dict:
        borrow = rng.random() < 2 / 3  # the end's minutes fewer than the start's
        while True:
            start = 5 * rng.randint(_EARLIEST // 5, _LATEST // 5)
            duration = 5 * rng.randint(5, 34)  # 25 min to 2 h 50 min
            params = {"event": rng.choice(EVENT_POOL), "start": start, "duration": duration}
            if self._ok(params) and ((start + duration) % 60 < start % 60) == borrow:
                return params

    @staticmethod
    def _ok(params: dict) -> bool:
        start, duration = params["start"], params["duration"]
        end = start + duration
        return (
            start % 5 == 0
            and duration % 5 == 0
            and 25 <= duration <= 170
            and start >= _EARLIEST
            and end <= _LATEST
            and start % 60 != 0  # the working goes via the next whole hour
            and end % 60 != 0
            and end // 60 > start // 60  # crosses at least one whole hour
        )

    def solve(self, params: dict) -> dict:
        start, duration = params["start"], params["duration"]
        end = start + duration
        hour = start - start % 60 + 60  # the next whole hour
        first, rest = hour - start, end - hour
        rest_text = f"{_hm(rest)} = {rest} min" if rest >= 60 else f"{rest} min"
        return {
            "answer": {"type": "integer", "value": duration, "unit": "min"},
            "intermediates": {
                "start_text": clock(start),
                "end_text": clock(end),
                "step1": f"From {clock(start)} to {clock(hour)} is {first} min.",
                "e1": f"60-{start % 60}",
                "step2": f"From {clock(hour)} to {clock(end)} is {rest_text}.",
                "e2": f"{rest // 60}*60+{rest % 60}",
                "step3": f"Time taken = {first} min + {rest} min = {duration} min.",
                "e3": f"{first}+{rest}",
            },
        }

    @spread_sides
    def distractors(self, params: dict, solution: dict) -> list[tuple[int | Fraction, str]]:
        """Clock-arithmetic slips, in minutes, best first."""
        start, duration = params["start"], params["duration"]
        end = start + duration
        (h1, m1), (h2, m2) = divmod(start, 60), divmod(end, 60)
        out: list[tuple[int | Fraction, str]] = [
            ((h2 * 100 + m2) - (h1 * 100 + m1), "subtracted the times as if 1 h were 100 min"),
        ]
        if m2 < m1:
            out.append(
                ((h2 - h1) * 60 + (m1 - m2), "took the smaller minutes from the larger minutes")
            )
        out += [
            (duration + 60, "counted one hour too many"),
            (duration - 60, "counted one hour too few"),
            ((h2 - h1) * 60, "counted the whole hours only"),
            (duration - (60 - m1), "left out the minutes up to the next whole hour"),
            (duration - m2, "left out the minutes after the last whole hour"),
        ]
        return [(v, why) for v, why in out if v != duration and v > 0]

    def validate(self, params: dict, solution: dict) -> dict:
        start, duration = params["start"], params["duration"]
        ans = solution["answer"]["value"]
        checks = {
            "params_in_range": self._ok(params),
            # counted forward from the start, the answer lands on the end time
            "answer_verified": clock(start + ans) == clock(start + duration),
        }
        return {"ok": all(checks.values()), "checks": checks}


# ------------------------------------------------------------------ ordering (EXA-196)

# kind -> (unit pair, the extreme word for each direction)
ORDER_KINDS: dict[str, tuple[str, dict[str, str]]] = {
    "mass": ("kg_g", {"asc": "lightest", "desc": "heaviest"}),
    "length": ("km_m", {"asc": "shortest", "desc": "longest"}),
    "volume": ("l_ml", {"asc": "smallest", "desc": "greatest"}),
}
ORDER_FORMS = ("decimal", "small", "fraction", "compound")
LABELS = ("1", "2", "3", "4")


def _mixed_tex(v: Fraction) -> str:
    whole, rest = divmod(v, 1)
    head = str(int(whole)) if whole else ""
    return rf"\({head}\frac{{{rest.numerator}}}{{{rest.denominator}}}\)"


def order_text(kind: str, form: str, amount: int) -> str:
    """One measurement as the question prints it, ``amount`` in the smaller unit:
    ``1.2 kg``, ``1050 g``, ``1¼ kg`` (KaTeX) or ``1 kg 50 g``."""
    big, small = (printed_unit(u) for u in PAIRS[ORDER_KINDS[kind][0]])
    whole, part = divmod(amount, 1000)
    if form == "decimal":
        return f"{dec(Fraction(amount, 1000))} {big}"
    if form == "small":
        return f"{amount} {small}"
    if form == "fraction":
        return f"{_mixed_tex(Fraction(amount, 1000))} {big}"
    return f"{whole} {big} {part} {small}"


def _misread(form: str, amount: int) -> int | None:
    """The amount a pupil reads, in the smaller unit, under this form's classic slip (None when
    the form has none here): 1¼ kg as 1.4 kg, 1 kg 50 g as 150 g, 1.05 kg as 1 kg 5 g."""
    whole, part = divmod(amount, 1000)
    if form == "fraction":  # a unit fraction's denominator read as tenths: 1¼ kg as 1.4 kg
        rest = Fraction(part, 1000)
        return whole * 1000 + rest.denominator * 100 if rest.numerator == 1 else None
    if form == "compound":  # 1 kg taken as 100 g: 1 kg 50 g as 150 g
        return whole * 100 + part
    if form == "decimal":
        digits = dec(Fraction(amount, 1000)).split(".")[1]
        return whole * 1000 + int(digits) if len(digits) < 3 else None
    return None


class MeasurementOrderSolver:
    """``kind`` — mass, length or volume; ``order`` — ``asc`` (from the lightest) or ``desc``;
    ``amounts`` — the four measurements in the smaller unit, in print order; ``forms`` — how
    each prints; ``arrangement`` — ``arrangement[i]`` is where option ``i`` of the solver's
    list prints (0 is the correct order)."""

    def sample(self, schema: dict, rng: random.Random) -> dict:
        while True:
            whole = rng.randint(1, 4)
            forms = list(ORDER_FORMS)
            rng.shuffle(forms)
            amounts = []
            for form in forms:
                if form == "fraction":
                    den = rng.choice([2, 4, 4, 5, 8])
                    num = rng.choice(
                        [k for k in range(1, den) if Fraction(k, den).denominator == den]
                    )
                    amounts.append(whole * 1000 + 1000 * num // den)
                elif form == "decimal":
                    amounts.append(
                        whole * 1000
                        + rng.choice([100 * rng.randint(1, 9), 10 * rng.randint(1, 99)])
                    )
                elif form == "compound":  # 1 kg 350 g: read as 450 g, it moves in the order
                    amounts.append(whole * 1000 + 5 * rng.randint(1, 190))
                else:  # sometimes just under the whole number: 980 g among the kilograms
                    amounts.append(whole * 1000 + 5 * rng.randint(-30, 120))
            arrangement = [0, 1, 2, 3]
            rng.shuffle(arrangement)
            params = {
                "kind": rng.choice(sorted(ORDER_KINDS)),
                "order": rng.choice(["asc", "desc"]),
                "amounts": amounts,
                "forms": forms,
                "arrangement": arrangement,
            }
            # the compound amount is not already the least, so reading 1 kg as 100 g moves it
            compound = amounts[forms.index("compound")]
            if self._ok(params) and compound > min(amounts):
                return params

    @staticmethod
    def _sorted(params: dict, values: list[int]) -> list[int]:
        """Print positions 0-3 ordered by ``values`` in the asked direction."""
        return sorted(range(4), key=lambda i: values[i], reverse=params["order"] == "desc")

    def orders(self, params: dict) -> list[tuple[list[int], str]]:
        """The correct order of print positions, then three wrong orders with their reasons."""
        amounts, forms = params["amounts"], params["forms"]
        right = self._sorted(params, amounts)
        big, small = (printed_unit(u) for u in PAIRS[ORDER_KINDS[params["kind"]][0]])
        out: list[tuple[list[int], str]] = []
        # the units left out: 1050 g "is more than" 1.2 kg
        raw = [a if f == "small" else a / 1000 for a, f in zip(amounts, forms, strict=True)]
        if len(set(raw)) == 4:
            out.append(
                (
                    sorted(range(4), key=lambda i: raw[i], reverse=params["order"] == "desc"),
                    "compared the numbers without changing them to the same unit",
                )
            )
        slips = [
            (i, w)
            for i, f in enumerate(forms)
            if (w := _misread(f, amounts[i])) is not None and w != amounts[i]
        ]
        # one misread, then two at once: 1 kg 350 g as 450 g and 1.05 kg as 1 kg 5 g
        for pair in [*([s] for s in slips), *itertools.combinations(slips, 2)]:
            values = list(amounts)
            for i, w in pair:
                values[i] = w
            if len(set(values)) == 4:
                why = ", and ".join(
                    # the compound slip makes sense only with its cause: 1 kg taken as 100 g
                    (f"took 1 {big} as 100 {small}, so " if forms[i] == "compound" else "")
                    + f"read {order_text(params['kind'], forms[i], amounts[i])} as {w} {small}"
                    for i, w in pair
                )
                out.append((self._sorted(params, values), why))
        for k in range(3):
            swapped = list(right)
            swapped[k], swapped[k + 1] = swapped[k + 1], swapped[k]
            out.append((swapped, "swapped two of them"))
        # never the reverse order: the answer and its reverse would stand out as a pair
        pool: list[tuple[list[int], str]] = []
        for order, why in out:
            if order not in (right, right[::-1]) and all(order != k for k, _ in pool):
                pool.append((order, why))

        def apart(a: list[int], b: list[int]) -> int:  # pairs in a different order
            at = {x: n for n, x in enumerate(b)}
            return sum(at[a[m]] > at[a[n]] for m in range(4) for n in range(m + 1, 4))

        def central(trio: tuple[int, ...]) -> bool:
            """Wrong orders are slips from the right one, so it tends to sit in the middle:
            is it the one option nearest all the others?"""
            opts = [right, *(pool[k][0] for k in trio)]
            far = [sum(apart(o, p) for p in opts) for o in opts]
            return far.count(min(far)) == 1 and far[0] == min(far)

        trio = min(
            itertools.combinations(range(min(len(pool), 8)), 3),
            key=lambda t: (central(t), sum(t)),
        )
        return [(right, ""), *(pool[k] for k in trio)]

    def _ok(self, params: dict) -> bool:
        amounts, forms = params["amounts"], params["forms"]

        def form_ok(form: str, a: int) -> bool:
            whole, part = divmod(a, 1000)
            if form == "fraction":
                return part > 0 and (Fraction(part, 1000).denominator in (2, 4, 5, 8))
            if form == "decimal":
                return part > 0 and part % 10 == 0
            if form == "compound":
                return whole > 0 and part > 0
            return a > 0

        return (
            sorted(forms) == sorted(ORDER_FORMS)
            and len(set(amounts)) == 4
            and all(form_ok(f, a) for f, a in zip(forms, amounts, strict=True))
            and sorted(params["arrangement"]) == [0, 1, 2, 3]
            # close enough that the units decide, not the whole numbers
            and max(amounts) - min(amounts) < 1000
        )

    def solve(self, params: dict) -> dict:
        kind, amounts, forms = params["kind"], params["amounts"], params["forms"]
        texts = [order_text(kind, f, a) for f, a in zip(forms, amounts, strict=True)]
        chosen = self.orders(params)
        slots: list[tuple[list[int], str]] = [chosen[0]] * 4
        for i, item in enumerate(chosen):
            slots[params["arrangement"][i]] = item
        options = [
            {"label": lab, "text": ", ".join(texts[i] for i in order)}
            for lab, (order, _) in zip(LABELS, slots, strict=True)
        ]
        correct = LABELS[params["arrangement"][0]]
        small = printed_unit(PAIRS[ORDER_KINDS[kind][0]][1])
        right = chosen[0][0]
        extreme = ORDER_KINDS[kind][1][params["order"]]
        others = "; ".join(
            f"({LABELS[params['arrangement'][i]]}) {chosen[i][1]}"
            for i in sorted(range(1, 4), key=lambda i: params["arrangement"][i])
        )
        return {
            "answer": {"type": "choice", "options": options, "correct": correct},
            "intermediates": {
                "listing": ", ".join(texts[:-1]) + " and " + texts[-1],
                "extreme": extreme,
                "step1": "Write each in "
                + small
                + ": "
                + ", ".join(
                    t if f == "small" else f"{t} = {a} {small}"
                    for t, a, f in zip(texts, amounts, forms, strict=True)
                )
                + ".",
                "step2": f"From the {extreme}: "
                + ", ".join(texts[i] for i in right)
                + f". This is option ({correct}).",
                "step3": f"The others: {others}.",
            },
        }

    def validate(self, params: dict, solution: dict) -> dict:
        answer = solution["answer"]
        texts = [o["text"] for o in answer["options"]]
        right = next(o["text"] for o in answer["options"] if o["label"] == answer["correct"])
        kind, amounts, forms = params["kind"], params["amounts"], params["forms"]
        by_text = {order_text(kind, f, a): a for f, a in zip(forms, amounts, strict=True)}
        read = [by_text[t] for t in right.split(", ")]
        step = 1 if params["order"] == "asc" else -1
        checks = {
            "params_in_range": self._ok(params),
            "four_different_options": len(set(texts)) == 4,
            # each measurement in the correct option is beyond the one before it
            "answer_verified": len(read) == 4
            and all(step * (b - a) > 0 for a, b in zip(read, read[1:], strict=False)),
        }
        return {"ok": all(checks.values()), "checks": checks}


register("measurement_conversion", MeasurementConversionSolver())
register("measurement_order", MeasurementOrderSolver())
register("time_duration", TimeDurationSolver())

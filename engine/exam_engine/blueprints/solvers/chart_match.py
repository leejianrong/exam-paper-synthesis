"""Solvers for "which chart matches the table" (EXA-199): 1-mark Booklet A questions whose
options are pictures, so the blueprints ask multiple choice themselves.

* ``chart_match_bar`` (P5) — a table of four numbers and four bar graphs.
* ``chart_match_pie`` (P6) — a table of four numbers and four pie charts, sectors named only.

The question prints the table (``question.table``, as in ``tables.py``); each option is a
``chart`` figure. Exactly one chart is drawn from the table. The others carry the slips a
pupil makes drawing or reading one: two bars swapped, a bar one gridline too high or too low,
two sectors swapped, or a sector one share too big at another's expense (the wrong
proportion).

The four options are the table with two slips, ``p`` and ``q`` (on different categories),
applied in every combination: the table, ``p``, ``q``, and both. Each option is then one slip
away from two others and two slips away from the last, the right one included, so no option
is "the odd one out" and comparing the options with each other (the one most like the rest,
the bar most options agree on) gives nothing away: only the table tells. A gridline slip goes
up or down at random, so the right chart is not the lowest or the highest either. Where each
option prints is a seeded shuffle (``arrangement``), as in ``solids.py``.
"""

from __future__ import annotations

import random
from collections.abc import Callable
from fractions import Fraction
from functools import partial

from ..registry import register

LABELS = ("1", "2", "3", "4")

# context: (sentence, table caption, category header, categories, value header / axis title)
# The contexts differ from statistics_chart_easy's (books, cans, cones, stickers), so a paper
# with both never has two bar graphs of the same thing.
BAR_CONTEXTS = {
    "eggs": (
        "The table shows the number of eggs collected at a farm on four days.",
        "Eggs collected",
        "Day",
        ["Monday", "Tuesday", "Wednesday", "Thursday"],
        "Number of eggs",
    ),
    "pets": (
        "The table shows the favourite pet of some pupils.",
        "Favourite pet",
        "Pet",
        ["Cat", "Dog", "Rabbit", "Hamster"],
        "Number of pupils",
    ),
    "visitors": (
        "The table shows the number of visitors to a science centre on four days.",
        "Visitors",
        "Day",
        ["Friday", "Saturday", "Sunday", "Monday"],
        "Number of visitors",
    ),
    "fruit": (
        "The table shows the favourite fruit of some pupils.",
        "Favourite fruit",
        "Fruit",
        ["Apple", "Banana", "Mango", "Papaya"],
        "Number of pupils",
    ),
}
BAR_STEPS = {"eggs": (5, 10, 20), "pets": (2, 5), "visitors": (20, 50, 100), "fruit": (2, 5)}
_MAX_K = 7  # a bar is at most 7 gridlines high, so a gridline slip still fits on 9 or fewer

PIE_CONTEXTS = {
    "transport": (
        "The table shows how a group of pupils travel to school.",
        "Ways of travelling to school",
        "Way",
        ["Bus", "Car", "MRT", "Walk"],
        "Number of pupils",
    ),
    "sport": (
        "The table shows the favourite sport of a group of pupils.",
        "Favourite sport",
        "Sport",
        ["Football", "Swimming", "Netball", "Running"],
        "Number of pupils",
    ),
    "drinks": (
        "The table shows the drinks sold at a school stall one morning.",
        "Drinks sold",
        "Drink",
        ["Milk", "Juice", "Water", "Tea"],
        "Number of cups",
    ),
    "colours": (
        "The table shows the favourite colour of a group of pupils.",
        "Favourite colour",
        "Colour",
        ["Red", "Blue", "Green", "Yellow"],
        "Number of pupils",
    ),
}
PIE_DENOMINATORS = (8, 12)
_MIN_PART = {8: 1, 12: 2}  # every sector at least 45° or 60°: easy to compare by eye
_PIE_UNITS = {8: (3, 4, 5, 6, 10), 12: (2, 3, 4, 5)}

SLIP_KINDS = {"bar": ("swap", "gridline"), "pie": ("swap", "shift")}


# --------------------------------------------------------------------------- slips


def slip_cats(slip: dict) -> set[int]:
    """The categories a slip changes."""
    return {slip["i"], slip["j"]} if "j" in slip else {slip["i"]}


def apply_slip(values: list[int], slip: dict) -> list[int]:
    """``values`` with one slip made: in gridlines (a bar chart) or in shares (a pie)."""
    out = list(values)
    i = slip["i"]
    if slip["kind"] == "swap":
        out[i], out[slip["j"]] = out[slip["j"]], out[i]
    elif slip["kind"] == "gridline":
        out[i] += slip["by"]
    else:  # shift: one share from sector i to sector j
        out[i] -= 1
        out[slip["j"]] += 1
    return out


def option_values(values: list[int], slips: list[dict]) -> list[list[int]]:
    """The four options before they are arranged: the table, each slip, both slips."""
    p, q = slips
    return [
        values,
        apply_slip(values, p),
        apply_slip(values, q),
        apply_slip(apply_slip(values, p), q),
    ]


def _sample_slips(
    rng: random.Random, kinds: tuple[str, ...], ok: Callable[[dict], bool]
) -> list[dict] | None:
    """Two slips on different categories, each of a random kind, each passing ``ok``."""
    slips: list[dict] = []
    for _ in range(2):
        kind = rng.choice(kinds)
        free = [c for c in range(4) if not any(c in slip_cats(s) for s in slips)]
        if kind == "gridline":
            slip = {"kind": kind, "i": rng.choice(free), "by": rng.choice((-1, 1))}
        else:
            if len(free) < 2:
                return None
            i, j = rng.sample(free, 2)
            if kind == "swap":  # named in table order
                i, j = min(i, j), max(i, j)
            slip = {"kind": kind, "i": i, "j": j}
        if not ok(slip):
            return None
        slips.append(slip)
    return slips


def _arranged(items: list, where: list[int]) -> list:
    slots = [items[0]] * 4
    for i, item in enumerate(items):
        slots[where[i]] = item
    return slots


def _shuffle(rng: random.Random) -> list[int]:
    arrangement = [0, 1, 2, 3]
    rng.shuffle(arrangement)
    return arrangement


def _join(words: list[str]) -> str:
    return ", ".join(words[:-1]) + f" and {words[-1]}" if len(words) > 1 else words[0]


def _wrong_text(reasons: list[str], where: list[int]) -> str:
    order = sorted(range(1, 4), key=lambda k: where[k])
    return "The others: " + "; ".join(f"in ({LABELS[where[k]]}) {reasons[k]}" for k in order) + "."


def _distinct(options: list[list[int]]) -> bool:
    return len({tuple(o) for o in options}) == 4


def _permutation(where: list[int]) -> bool:
    return sorted(where) == [0, 1, 2, 3]


def _table(ctx: tuple, values: list[int]) -> dict:
    _, caption, head, cats, what = ctx
    return {
        "caption": caption,
        "headers": [head, what],
        "rows": [[c, str(v)] for c, v in zip(cats, values, strict=True)],
    }


# --------------------------------------------------------------------------- bar


def bar_spec(ctx: str, values: list[int], top: int, step: int) -> dict:
    _, _, head, cats, what = BAR_CONTEXTS[ctx]
    return {
        "type": "chart",
        "kind": "bar",
        "x_axis": {"title": head, "categories": list(cats)},
        "y_axis": {"title": what, "min": 0, "max": top, "step": step},
        "series": [{"name": what, "values": list(values)}],
    }


def _bar_reason(slip: dict, ctx: str, step: int) -> str:
    cats = BAR_CONTEXTS[ctx][3]
    if slip["kind"] == "swap":
        return f"the bars for {cats[slip['i']]} and {cats[slip['j']]} are swapped"
    way = "high" if slip["by"] > 0 else "low"
    return f"the bar for {cats[slip['i']]} is one gridline ({step}) too {way}"


class ChartMatchBarSolver:
    """``values`` — the table's numbers, in gridlines (each is ``values[i] × step``);
    ``slips`` — the two slips the wrong graphs carry; ``arrangement[i]`` — where option ``i``
    of :func:`option_values` prints (0 is the right graph)."""

    def sample(self, schema: dict, rng: random.Random) -> dict:
        while True:
            values = [rng.randint(1, _MAX_K) for _ in range(4)]
            if len(set(values)) < 3:
                continue
            slips = _sample_slips(rng, SLIP_KINDS["bar"], partial(_bar_slip_ok, values))
            if slips is not None:
                ctx = rng.choice(sorted(BAR_CONTEXTS))
                return {
                    "context": ctx,
                    "step": rng.choice(BAR_STEPS[ctx]),
                    "values": values,
                    "slips": slips,
                    "arrangement": _shuffle(rng),
                }

    def table(self, params: dict, solution: dict) -> dict:
        step = params["step"]
        return _table(BAR_CONTEXTS[params["context"]], [k * step for k in params["values"]])

    def solve(self, params: dict) -> dict:
        ctx, step, where = params["context"], params["step"], params["arrangement"]
        sentence, _, _, cats, _ = BAR_CONTEXTS[ctx]
        chosen = option_values(params["values"], params["slips"])
        top = step * (max(max(o) for o in chosen) + 1)
        specs = [bar_spec(ctx, [k * step for k in o], top, step) for o in chosen]
        p, q = (_bar_reason(s, ctx, step) for s in params["slips"])
        reasons = [None, p, q, f"{p}, and {q}"]
        correct = LABELS[where[0]]
        heights = _join([f"{c} {k * step}" for c, k in zip(cats, params["values"], strict=True)])
        return {
            "answer": {
                "type": "choice",
                "options": [
                    {"label": lab, "text": None, "diagram": spec}
                    for lab, spec in zip(LABELS, _arranged(specs, where), strict=True)
                ],
                "correct": correct,
            },
            "intermediates": {
                "sentence": sentence,
                "step1": (
                    f"Each bar must be as tall as the number in the table: {heights}. "
                    f"Only option ({correct}) shows this."
                ),
                "step2": _wrong_text(reasons, where),  # type: ignore[arg-type]
            },
        }

    def validate(self, params: dict, solution: dict) -> dict:
        values, slips, where = params["values"], params["slips"], params["arrangement"]
        chosen = option_values(values, slips)
        answer = solution["answer"]
        right = next(o for o in answer["options"] if o["label"] == answer["correct"])
        step = params["step"]
        checks = {
            "step_fits_context": step in BAR_STEPS.get(params["context"], ()),
            "values_on_gridlines": all(1 <= k <= _MAX_K for k in values),
            "slips_ok": len(slips) == 2
            and not (slip_cats(slips[0]) & slip_cats(slips[1]))
            and all(_bar_slip_ok(values, s) for s in slips),
            "four_different_graphs": _distinct(chosen),
            "arrangement_is_a_permutation": _permutation(where),
            "answer_verified": right["diagram"]["series"][0]["values"]
            == [k * step for k in values],
        }
        return {"ok": all(checks.values()), "checks": checks}


def _bar_slip_ok(values: list[int], slip: dict) -> bool:
    if slip["kind"] == "swap":
        return values[slip["i"]] != values[slip["j"]]
    return 1 <= values[slip["i"]] + slip["by"] <= _MAX_K + 1


# --------------------------------------------------------------------------- pie


def pie_spec(ctx: str, parts: list[int]) -> dict:
    cats = PIE_CONTEXTS[ctx][3]
    return {
        "type": "chart",
        "kind": "pie",
        "sectors": [
            {"label": c, "value": p, "show_value": False} for c, p in zip(cats, parts, strict=True)
        ],
    }


def _pie_reason(slip: dict, ctx: str) -> str:
    cats = PIE_CONTEXTS[ctx][3]
    a, b = cats[slip["i"]], cats[slip["j"]]
    if slip["kind"] == "swap":
        return f"the sectors for {a} and {b} are swapped"
    return f"the {a} sector is too small and the {b} sector too big"


def _frac(f: Fraction) -> str:
    return f"{f.numerator}/{f.denominator}" if f.denominator > 1 else str(f.numerator)


class ChartMatchPieSolver:
    """``parts`` — each sector's share of the pie in ``den`` equal shares; ``unit`` — pupils
    (or cups) in one share, so the table prints ``parts[i] × unit``; ``slips`` and
    ``arrangement`` as for the bar graphs."""

    def sample(self, schema: dict, rng: random.Random) -> dict:
        while True:
            den = rng.choice(PIE_DENOMINATORS)
            cuts = sorted(rng.sample(range(1, den), 3))
            parts = [b - a for a, b in zip([0, *cuts], [*cuts, den], strict=True)]
            if min(parts) < _MIN_PART[den] or len(set(parts)) < 3:
                continue
            slips = _sample_slips(rng, SLIP_KINDS["pie"], partial(_pie_slip_ok, parts, den))
            if slips is not None:
                return {
                    "context": rng.choice(sorted(PIE_CONTEXTS)),
                    "den": den,
                    "unit": rng.choice(_PIE_UNITS[den]),
                    "parts": parts,
                    "slips": slips,
                    "arrangement": _shuffle(rng),
                }

    def table(self, params: dict, solution: dict) -> dict:
        unit = params["unit"]
        return _table(PIE_CONTEXTS[params["context"]], [p * unit for p in params["parts"]])

    def solve(self, params: dict) -> dict:
        ctx, where, unit = params["context"], params["arrangement"], params["unit"]
        sentence, _, _, cats, _ = PIE_CONTEXTS[ctx]
        chosen = option_values(params["parts"], params["slips"])
        specs = [pie_spec(ctx, o) for o in chosen]
        p, q = (_pie_reason(s, ctx) for s in params["slips"])
        reasons = [None, p, q, f"{p}, and {q}"]
        correct = LABELS[where[0]]
        counts = [k * unit for k in params["parts"]]
        total = sum(counts)
        shares = _join(
            [f"{c} {_frac(Fraction(n, total))}" for c, n in zip(cats, counts, strict=True)]
        )
        return {
            "answer": {
                "type": "choice",
                "options": [
                    {"label": lab, "text": None, "diagram": spec}
                    for lab, spec in zip(LABELS, _arranged(specs, where), strict=True)
                ],
                "correct": correct,
            },
            "intermediates": {
                "sentence": sentence,
                "step1": (
                    f"Total = {' + '.join(map(str, counts))} = {total}. Each sector is its "
                    f"number as a fraction of {total}: {shares}."
                ),
                "step2": f"Only option ({correct}) has sectors of these sizes.",
                "step3": _wrong_text(reasons, where),  # type: ignore[arg-type]
            },
        }

    def validate(self, params: dict, solution: dict) -> dict:
        parts, den, slips = params["parts"], params["den"], params["slips"]
        where = params["arrangement"]
        chosen = option_values(parts, slips)
        answer = solution["answer"]
        right = next(o for o in answer["options"] if o["label"] == answer["correct"])
        checks = {
            "sectors_fill_the_pie": den in PIE_DENOMINATORS and sum(parts) == den,
            "sectors_readable": den in _MIN_PART and min(parts) >= _MIN_PART[den],
            "slips_ok": len(slips) == 2
            and not (slip_cats(slips[0]) & slip_cats(slips[1]))
            and all(_pie_slip_ok(parts, den, s) for s in slips),
            "four_different_pies": _distinct(chosen),
            "arrangement_is_a_permutation": _permutation(where),
            "answer_verified": [s["value"] for s in right["diagram"]["sectors"]] == parts,
        }
        return {"ok": all(checks.values()), "checks": checks}


def _pie_slip_ok(parts: list[int], den: int, slip: dict) -> bool:
    if slip["kind"] == "swap":
        return parts[slip["i"]] != parts[slip["j"]]
    return parts[slip["i"]] - 1 >= _MIN_PART.get(den, 1)


register("chart_match_bar", ChartMatchBarSolver())
register("chart_match_pie", ChartMatchPieSolver())

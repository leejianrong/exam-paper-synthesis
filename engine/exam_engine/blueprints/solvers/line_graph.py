"""Solver for ``line_graph_read`` (EXA-220): a 1-mark Booklet A / B question on a line graph.

"The line graph shows the height of a plant at the end of each week. By how much did the
plant grow from Week 2 to Week 4?" Five points over a category axis (weeks, months, times of
day or days); the question names two of them and asks for the change between them, an
increase or a decrease. Every point sits on a gridline, so it can be read exactly.

Unlike ``statistics_chart_easy`` (a bar graph of counts, "how many more") the graph is a
line, the readings are measures with a unit (cm, kg, ℓ) or a count over time, and the two
points need not be next to each other.

The chart is the question: the figure is built from the same params the maths uses.
"""

from __future__ import annotations

import random
from fractions import Fraction

from ..base import spread_sides
from ..registry import register

# context: (intro, x title, categories, how the question names a category, y title, unit,
#           steps, trend, question with {a} and {b})
# trend: "up" (never falls), "down" (never rises) or "any".
CONTEXTS = {
    "plant": (
        "The line graph shows the height of a plant at the end of each week.",
        "Week",
        ["1", "2", "3", "4", "5"],
        "Week {}",
        "Height (cm)",
        "cm",
        (2, 5),
        "up",
        "By how many centimetres did the plant grow from {a} to {b}?",
    ),
    "puppy": (
        "The line graph shows the mass of a puppy on the first day of each month.",
        "Month",
        ["Jan", "Feb", "Mar", "Apr", "May"],
        None,
        "Mass (kg)",
        "kg",
        (1, 2),
        "up",
        "By how many kilograms did the puppy's mass increase from {a} to {b}?",
    ),
    "tank": (
        "The line graph shows the amount of water in a tank at different times of a morning.",
        "Time",
        ["8 a.m.", "9 a.m.", "10 a.m.", "11 a.m.", "12 noon"],
        "{}",
        "Volume of water (ℓ)",
        "l",
        (10, 20, 50),
        "down",
        "How many litres of water were used from {a} to {b}?",
    ),
    "visitors": (
        "The line graph shows the number of visitors to a museum from Monday to Friday.",
        "Day",
        ["Mon", "Tue", "Wed", "Thu", "Fri"],
        None,
        "Number of visitors",
        "",
        (20, 50, 100),
        "any",
        "What was the {change} in the number of visitors from {a} to {b}?",
    ),
}
_FULL = {
    "Jan": "January",
    "Feb": "February",
    "Mar": "March",
    "Apr": "April",
    "May": "May",
    "Mon": "Monday",
    "Tue": "Tuesday",
    "Wed": "Wednesday",
    "Thu": "Thursday",
    "Fri": "Friday",
}
_MAX_K = 9  # gridlines


def category_name(ctx: str, i: int) -> str:
    """How the question names category ``i``: "Week 2", "March", "9 a.m.", "Tuesday"."""
    _, _, cats, named, *_ = CONTEXTS[ctx]
    return named.format(cats[i]) if named else _FULL[cats[i]]


def _monotone(values: list[int], trend: str) -> bool:
    pairs = list(zip(values, values[1:], strict=False))
    if trend == "up":
        return all(b >= a for a, b in pairs)
    if trend == "down":
        return all(b <= a for a, b in pairs)
    return True


class LineGraphReadSolver:
    """``context``; ``step`` — the gridline step; ``values`` — the five readings, each a
    multiple of ``step``; ``a`` < ``b`` — the two points the question names."""

    def sample(self, schema: dict, rng: random.Random) -> dict:
        ctx = rng.choice(sorted(CONTEXTS))
        trend, steps = CONTEXTS[ctx][7], CONTEXTS[ctx][6]
        step = rng.choice(steps)
        while True:
            ks = [rng.randint(1, _MAX_K) for _ in range(5)]
            if trend == "up":
                ks.sort()
            elif trend == "down":
                ks.sort(reverse=True)
            a, b = sorted(rng.sample(range(5), 2))
            params = {
                "context": ctx,
                "step": step,
                "values": [k * step for k in ks],
                "a": a,
                "b": b,
            }
            if self._ok(params):
                return params

    @staticmethod
    def _ok(params: dict) -> bool:
        ctx, step, v, a, b = (params[k] for k in ("context", "step", "values", "a", "b"))
        trend, steps = CONTEXTS[ctx][7], CONTEXTS[ctx][6]
        return (
            step in steps
            and len(v) == 5
            and all(x % step == 0 and 0 < x <= _MAX_K * step for x in v)
            and _monotone(v, trend)
            and 0 <= a < b <= 4
            and v[a] != v[b]
            and len(set(v)) >= 3  # a graph worth reading
        )

    @staticmethod
    def _change(params: dict) -> str:
        v, a, b = params["values"], params["a"], params["b"]
        return "increase" if v[b] > v[a] else "decrease"

    def solve(self, params: dict) -> dict:
        ctx, v, a, b = params["context"], params["values"], params["a"], params["b"]
        intro, *_, unit, _, _, question = CONTEXTS[ctx]
        na, nb = category_name(ctx, a), category_name(ctx, b)
        ans = abs(v[b] - v[a])
        u = {"cm": " cm", "kg": " kg", "l": " ℓ", "": ""}[unit]
        return {
            "answer": {"type": "integer", "value": ans, "unit": unit},
            "intermediates": {
                "question_text": f"{intro} "
                + question.format(a=na, b=nb, change=self._change(params)),
                "step1": f"Read the graph: {na} is {v[a]}{u} and {nb} is {v[b]}{u}.",
                "step2": f"{max(v[a], v[b])} − {min(v[a], v[b])} = {ans}.",
            },
        }

    @spread_sides
    def distractors(self, params: dict, solution: dict) -> list[tuple[int | Fraction, str]]:
        """Common wrong answers (a change read off the line graph), best first (EXA-122)."""
        ctx, v, a, b, step = (params[k] for k in ("context", "values", "a", "b", "step"))
        ans = abs(v[b] - v[a])
        out: list[tuple[int | Fraction, str]] = [(v[b], f"read {category_name(ctx, b)} only")]
        if b - a > 1:
            out.append((abs(v[a + 1] - v[a]), "found the change over the first interval only"))
        if b < 4:
            out.append(
                (
                    abs(v[b + 1] - v[a]),
                    f"read {category_name(ctx, b + 1)} for {category_name(ctx, b)}",
                )
            )
        out.append((v[a] + v[b], "added the two readings"))
        out.append((ans - step, "misread a point by one gridline"))
        out.append((ans + step, "misread a point by one gridline"))
        out.append((ans - 2 * step, "misread both points by one gridline, towards each other"))
        return [(x, why) for x, why in out if x != ans and x > 0]

    def validate(self, params: dict, solution: dict) -> dict:
        v, a, b = params["values"], params["a"], params["b"]
        ans = solution["answer"]["value"]
        checks = {
            "params_in_range": self._ok(params),
            # the later reading is the earlier one moved by the answer, in the asked direction
            "answer_verified": v[a] + (ans if self._change(params) == "increase" else -ans) == v[b],
        }
        return {"ok": all(checks.values()), "checks": checks}

    def diagram(self, params: dict, solution: dict) -> dict:
        _, xt, cats, _, yt, *_ = CONTEXTS[params["context"]]
        step = params["step"]
        return {
            "type": "chart",
            "kind": "line",
            "x_axis": {"title": xt, "categories": list(cats)},
            "y_axis": {
                "title": yt,
                "min": 0,
                "max": step * (max(params["values"]) // step + 1),
                "step": step,
            },
            "series": [{"name": yt, "values": list(params["values"])}],
        }


register("line_graph_read", LineGraphReadSolver())

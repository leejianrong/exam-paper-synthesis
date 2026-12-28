"""Solvers for two P5 data blueprints (EXA-228, worksheets W3).

* ``bar_graph_compare`` (Statistics (Charts), medium, 2 marks) — a bar graph of 4 to 6
  categories (the existing ``chart`` figure); the total of two or three bars, the difference
  between the greatest and the least, or what fraction / percentage one bar is of the whole.
  The answer is read off the drawn bars: every value sits on a gridline.
* ``table_complete``    (Statistics (Tables), easy, 1 mark) — a table of two counts and their
  total for four rows, or with a total row; one cell shows "?". Find it from the row's or the
  column's total, or as the total itself.

Exact by construction (ADR-0014): bar values are multiples of the axis step and a percentage
asked for is whole; table cells are whole numbers.
"""

from __future__ import annotations

import random
from fractions import Fraction
from math import gcd

from ..base import spread_sides
from ..registry import register

Slip = tuple[int | Fraction, str]

# --------------------------------------------------------------------------- bar graph

# context -> (intro, categories, x title, y title, unit, the steps the axis may use, what a
# bar counts (plural), the asks it takes)
BAR_CONTEXTS: dict[str, tuple[str, list[str], str, str, str, tuple[int, ...], str, tuple]] = {
    "visitors": (
        "The bar graph shows the number of visitors to a museum from Monday to Saturday.",
        ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat"],
        "Day",
        "Number of visitors",
        "",
        (20, 50, 100),
        "visitors",
        ("total", "range", "fraction", "percent"),
    ),
    "cca": (
        "The bar graph shows the number of pupils in five CCA groups.",
        ["Choir", "Chess", "Art", "Band", "Scouts"],
        "CCA group",
        "Number of pupils",
        "",
        (5, 10),
        "pupils",
        ("total", "range", "fraction", "percent"),
    ),
    "fruit": (
        "The bar graph shows the number of fruits of each kind sold at a stall in a day.",
        ["Apple", "Pear", "Mango", "Kiwi"],
        "Fruit",
        "Number of fruits",
        "",
        (10, 20),
        "fruits",
        ("total", "range", "fraction", "percent"),
    ),
    "rainfall": (
        "The bar graph shows the amount of rainfall in a town each month from July to December.",
        ["Jul", "Aug", "Sep", "Oct", "Nov", "Dec"],
        "Month",
        "Rainfall (mm)",
        "mm",
        (20, 50),
        "rainfall",
        ("total", "range"),
    ),
}
_FULL = {
    "Mon": "Monday",
    "Tue": "Tuesday",
    "Wed": "Wednesday",
    "Thu": "Thursday",
    "Fri": "Friday",
    "Sat": "Saturday",
    "Jul": "July",
    "Aug": "August",
    "Sep": "September",
    "Oct": "October",
    "Nov": "November",
    "Dec": "December",
}
# a fruit as the question names it
_PLURAL = {"Apple": "apples", "Pear": "pears", "Mango": "mangoes", "Kiwi": "kiwis"}


def _and(xs: list[str]) -> str:
    return ", ".join(xs[:-1]) + f" and {xs[-1]}" if len(xs) > 1 else xs[0]


def _named(ctx: str, cat: str) -> str:
    return _FULL.get(cat, cat)


def bar_graph_spec(ctx: str, values: list[int], step: int) -> dict:
    _, cats, xt, yt, _, _, _, _ = BAR_CONTEXTS[ctx]
    return {
        "type": "chart",
        "kind": "bar",
        "x_axis": {"title": xt, "categories": list(cats)},
        "y_axis": {"title": yt, "min": 0, "max": step * (max(values) // step + 1), "step": step},
        "series": [{"name": yt, "values": list(values)}],
    }


def _total_question(ctx: str, names: list[str]) -> str:
    which = _and(names)
    if ctx == "fruit":
        return f"How many {_and([_PLURAL[n] for n in names])} were sold altogether?"
    if ctx == "rainfall":
        return f"What was the total amount of rainfall in {which}?"
    if ctx == "visitors":
        return f"How many visitors were there on {which} altogether?"
    return f"How many pupils are there in {which} altogether?"


_RANGE_QUESTIONS = {
    "visitors": "What is the difference between the greatest and the least number of visitors "
    "in a day?",
    "cca": "What is the difference between the number of pupils in the biggest group and the "
    "number in the smallest group?",
    "fruit": "What is the difference between the greatest and the least number of fruits of "
    "one kind sold?",
    "rainfall": "What is the difference between the highest and the lowest amount of rainfall "
    "in a month?",
}


def _part_question(ctx: str, name: str, ask: str) -> str:
    what = "fraction" if ask == "fraction" else "percentage"
    tail = " Give your answer in its simplest form." if ask == "fraction" else ""
    if ctx == "visitors":
        return f"What {what} of the visitors came on {name}?{tail}"
    if ctx == "cca":
        return f"What {what} of the pupils are in {name}?{tail}"
    return f"What {what} of the fruits sold were {_PLURAL[name]}?{tail}"


class BarGraphCompareSolver:
    """``context``; ``step`` — the axis step; ``values`` — one per category, distinct
    multiples of ``step``; ``ask`` — ``total`` (of the bars ``picks``, two or three),
    ``range`` (the greatest less the least), ``fraction`` or ``percent`` (bar ``picks[0]`` of
    the whole, a percentage whole)."""

    def sample(self, schema: dict, rng: random.Random) -> dict:
        ctx = rng.choice(sorted(BAR_CONTEXTS))
        ask = rng.choice(BAR_CONTEXTS[ctx][7])
        n = len(BAR_CONTEXTS[ctx][1])
        while True:
            step = rng.choice(BAR_CONTEXTS[ctx][5])
            values = [step * k for k in rng.sample(range(1, 11), n)]
            picks = sorted(rng.sample(range(n), rng.choice([2, 3]) if ask == "total" else 1))
            params = {
                "context": ctx,
                "step": step,
                "values": values,
                "ask": ask,
                "picks": [] if ask == "range" else picks,
            }
            if self._ok(params):
                return params

    @staticmethod
    def _ok(params: dict) -> bool:
        ctx, step, v, ask, picks = (
            params[k] for k in ("context", "step", "values", "ask", "picks")
        )
        if ctx not in BAR_CONTEXTS:
            return False
        _, cats, _, _, _, steps, _, asks = BAR_CONTEXTS[ctx]
        ok = (
            ask in asks
            and step in steps
            and len(v) == len(cats)
            and len(set(v)) == len(v)
            and all(x > 0 and x % step == 0 and x <= 10 * step for x in v)
            and len(set(picks)) == len(picks)
            and all(0 <= i < len(v) for i in picks)
        )
        if ask == "total":
            return ok and len(picks) in (2, 3)
        if ask == "range":
            return ok and picks == []
        part = Fraction(v[picks[0]], sum(v)) if ok and len(picks) == 1 else None
        if part is None:
            return False
        if ask == "percent":
            return (100 * part).denominator == 1
        return part.denominator <= 60

    def solve(self, params: dict) -> dict:
        ctx, v, ask, picks = params["context"], params["values"], params["ask"], params["picks"]
        intro, cats, _, _, unit, _, _, _ = BAR_CONTEXTS[ctx]
        names = [_named(ctx, cats[i]) for i in picks]
        u = f" {unit}" if unit else ""
        if ask == "total":
            ans = sum(v[i] for i in picks)
            question = _total_question(ctx, names)
            step1 = (
                "Read the graph: "
                + ", ".join(f"{n} {v[i]}{u}" for n, i in zip(names, picks, strict=True))
                + "."
            )
            step2 = f"{' + '.join(str(v[i]) for i in picks)} = {ans}{u}."
            answer: dict = {"type": "integer", "value": ans, "unit": unit}
        elif ask == "range":
            hi, lo = max(v), min(v)
            ans = hi - lo
            question = _RANGE_QUESTIONS[ctx]
            step1 = (
                f"Greatest: {_named(ctx, cats[v.index(hi)])} {hi}{u}. "
                f"Least: {_named(ctx, cats[v.index(lo)])} {lo}{u}."
            )
            step2 = f"{hi} − {lo} = {ans}{u}."
            answer = {"type": "integer", "value": ans, "unit": unit}
        else:
            total = sum(v)
            part = Fraction(v[picks[0]], total)
            question = _part_question(ctx, names[0], ask)
            step1 = f"Total = {' + '.join(map(str, v))} = {total}."
            if ask == "fraction":
                step2 = f"{names[0]}: {v[picks[0]]}/{total} = {part.numerator}/{part.denominator}."
                answer = {
                    "type": "fraction",
                    "numerator": part.numerator,
                    "denominator": part.denominator,
                }
            else:
                pct = int(100 * part)
                step2 = f"{names[0]}: {v[picks[0]]} ÷ {total} × 100% = {pct}%."
                answer = {"type": "integer", "value": pct, "unit": "%"}
        return {
            "answer": answer,
            "intermediates": {
                "question_text": f"{intro} {question}",
                "step1": step1,
                "step2": step2,
            },
        }

    @spread_sides
    def distractors(self, params: dict, solution: dict) -> list[Slip]:
        """Common wrong answers (EXA-122), best first: misreading a bar, the wrong bars."""
        v, ask, picks, step = params["values"], params["ask"], params["picks"], params["step"]
        if ask == "total":
            ans = sum(v[i] for i in picks)
            near = [i for i in range(len(v)) if i not in picks]
            out: list[Slip] = [
                (ans - min(v[i] for i in picks), "left out one of the bars"),
                (ans + step, "misread a bar by one gridline"),
                (ans - step, "misread a bar by one gridline"),
                (sum(v), "added every bar"),
                (ans + v[near[0]], "added a bar too many"),
            ]
            return out
        if ask == "range":
            hi, lo = max(v), min(v)
            ordered = sorted(v)
            return [
                (hi, "gave the greatest only"),
                (hi - ordered[1], "used the second least"),
                (ordered[-2] - lo, "used the second greatest"),
                (hi + lo, "added the greatest and the least"),
                (hi - lo + step, "misread a bar by one gridline"),
                (hi - lo - step, "misread a bar by one gridline"),
            ]
        total, x = sum(v), v[picks[0]]
        others = [i for i in range(len(v)) if i != picks[0]]
        fracs: list[tuple[Fraction, str]] = [
            (Fraction(x, total - x), "compared with the rest, not the whole"),
            (Fraction(total - x, total), "the fraction of the rest"),
            (Fraction(x + step, total), "misread the bar by one gridline"),
            (Fraction(x - step, total), "misread the bar by one gridline"),
            (Fraction(v[others[0]], total), "read the wrong bar"),
            (Fraction(1, len(v)), "took every bar to be the same"),
        ]
        if ask == "fraction":
            return [(f, why) for f, why in fracs if 0 < f < 1]
        return [(100 * f, why) for f, why in fracs if 0 < f < 1]

    def validate(self, params: dict, solution: dict) -> dict:
        v, ask, picks = params["values"], params["ask"], params["picks"]
        a = solution["answer"]
        if ask == "total":
            ok = a["value"] == sum(v[i] for i in picks)
        elif ask == "range":
            ok = a["value"] + min(v) == max(v)
        elif ask == "fraction":
            # cross-multiplied, and in lowest terms
            ok = (
                a["numerator"] * sum(v) == v[picks[0]] * a["denominator"]
                and gcd(a["numerator"], a["denominator"]) == 1
            )
        else:
            ok = a["value"] * sum(v) == 100 * v[picks[0]]
        checks = {"params_in_range": self._ok(params), "answer_verified": ok}
        return {"ok": all(checks.values()), "checks": checks}

    def diagram(self, params: dict, solution: dict) -> dict:
        return bar_graph_spec(params["context"], params["values"], params["step"])


# --------------------------------------------------------------------------- table

# context -> (intro, header of the label column, the two counts' headers, row labels, how the
# question names a row, a data cell question with {col} {row}, a row total question with
# {row}, a column total question with {col}, the counts' range)
TABLE_CONTEXTS = {
    "beads": (
        "The table shows the number of green beads and orange beads in four boxes.",
        "Box",
        ("Green beads", "Orange beads"),
        ["A", "B", "C", "D"],
        "Box {}",
        "How many {col} are there in {row}?",
        "How many beads are there in {row} altogether?",
        "How many {col} are there in the four boxes altogether?",
        (8, 60),
    ),
    "pupils": (
        "The table shows the number of boys and girls in four classes.",
        "Class",
        ("Boys", "Girls"),
        ["5A", "5B", "5C", "5D"],
        "Class {}",
        "How many {col} are there in {row}?",
        "How many pupils are there in {row} altogether?",
        "How many {col} are there in the four classes altogether?",
        (12, 24),
    ),
    "tickets": (
        "The table shows the number of adult tickets and child tickets sold at a zoo on four days.",
        "Day",
        ("Adult tickets", "Child tickets"),
        ["Monday", "Tuesday", "Wednesday", "Thursday"],
        "{}",
        "How many {col} were sold on {row}?",
        "How many tickets were sold on {row} altogether?",
        "How many {col} were sold on the four days altogether?",
        (25, 150),
    ),
}
TABLE_LAYOUTS = ("column", "row")  # a Total column on the right, or a Total row at the bottom


def _no_carry_sum(xs: list[int]) -> int:
    """The sum when no column carries ("forgot to carry"): each place's digits added, kept to
    one digit."""
    out, place = 0, 1
    while any(xs):
        out += (sum(x % 10 for x in xs) % 10) * place
        xs = [x // 10 for x in xs]
        place *= 10
    return out


def _smaller_from_larger(a: int, b: int) -> int:
    """``a − b`` when each place takes the smaller digit from the larger (no borrowing)."""
    out, place = 0, 1
    while a or b:
        out += abs(a % 10 - b % 10) * place
        a, b, place = a // 10, b // 10, place * 10
    return out


class TableCompleteSolver:
    """``context``; ``layout`` — ``column`` (each row's total in a Total column) or ``row``
    (each column's total in a Total row); ``counts`` — four rows of two counts; ``missing`` —
    the [row, column] of the "?" cell: column 2 is the Total column, row 4 the Total row."""

    def sample(self, schema: dict, rng: random.Random) -> dict:
        ctx = rng.choice(sorted(TABLE_CONTEXTS))
        layout = rng.choice(TABLE_LAYOUTS)
        lo, hi = TABLE_CONTEXTS[ctx][8]
        while True:
            counts = [[rng.randint(lo, hi), rng.randint(lo, hi)] for _ in range(4)]
            if layout == "column":
                missing = [rng.randrange(4), rng.choice([0, 1, 1, 2])]
            else:
                missing = [rng.choice([0, 1, 2, 3, 4, 4]), rng.randrange(2)]
            params = {"context": ctx, "layout": layout, "counts": counts, "missing": missing}
            if self._ok(params) and len(self._slips(params)) >= 3:
                return params

    @staticmethod
    def _ok(params: dict) -> bool:
        if params["context"] not in TABLE_CONTEXTS or params["layout"] not in TABLE_LAYOUTS:
            return False
        lo, hi = TABLE_CONTEXTS[params["context"]][8]
        counts, (r, c) = params["counts"], params["missing"]
        shape = len(counts) == 4 and all(len(row) == 2 for row in counts)
        inside = (r < 4 and c <= 2) if params["layout"] == "column" else (r <= 4 and c < 2)
        return (
            shape
            and inside
            and r >= 0
            and c >= 0
            and all(lo <= x <= hi for row in counts for x in row)
        )

    @staticmethod
    def grid(params: dict) -> list[list[int]]:
        """Every number of the full table, the totals included (rows, then a total row)."""
        counts = params["counts"]
        if params["layout"] == "column":
            return [[a, b, a + b] for a, b in counts]
        return [*map(list, counts), [sum(r[0] for r in counts), sum(r[1] for r in counts)]]

    def table(self, params: dict, solution: dict) -> dict:
        _, label, cols, rows, *_ = TABLE_CONTEXTS[params["context"]]
        r, c = params["missing"]
        full = self.grid(params)
        names = [*rows, "Total"] if params["layout"] == "row" else rows
        body = [
            [name, *("?" if (i, j) == (r, c) else x for j, x in enumerate(line))]
            for i, (name, line) in enumerate(zip(names, full, strict=True))
        ]
        headers = [label, *cols, "Total"] if params["layout"] == "column" else [label, *cols]
        return {"caption": None, "headers": headers, "rows": body}

    def solve(self, params: dict) -> dict:
        intro, _, cols, rows, row_name, cell_q, row_q, col_q, _ = TABLE_CONTEXTS[params["context"]]
        r, c = params["missing"]
        full = self.grid(params)
        ans = full[r][c]
        col = cols[c].lower() if c < 2 else ""
        if params["layout"] == "column" and c == 2:
            a, b = full[r][0], full[r][1]
            question = row_q.format(row=row_name.format(rows[r]))
            step1 = f"Add the two numbers in the row for {row_name.format(rows[r])}."
            step2 = f"{a} + {b} = {ans}."
        elif params["layout"] == "column":
            total, other = full[r][2], full[r][1 - c]
            question = cell_q.format(col=col, row=row_name.format(rows[r]))
            step1 = f"The total for {row_name.format(rows[r])} is {total}."
            step2 = f"{total} − {other} = {ans}."
        elif r == 4:
            column = [full[i][c] for i in range(4)]
            question = col_q.format(col=col)
            step1 = f"Add the four numbers in the {col} column."
            step2 = f"{' + '.join(map(str, column))} = {ans}."
        else:
            total = full[4][c]
            others = [full[i][c] for i in range(4) if i != r]
            question = cell_q.format(col=col, row=row_name.format(rows[r]))
            step1 = f"The total of the {col} column is {total}."
            step2 = f"{total} − {' − '.join(map(str, others))} = {ans}."
        return {
            "answer": {"type": "integer", "value": ans, "unit": ""},
            "intermediates": {
                "question_text": f"{intro} One number in the table is missing. {question}",
                "step1": step1,
                "step2": step2,
            },
        }

    def _slips(self, params: dict) -> list[Slip]:
        r, c = params["missing"]
        full = self.grid(params)
        ans = full[r][c]
        if params["layout"] == "column" and c == 2:
            parts = full[r][:2]
            out: list[Slip] = [(abs(parts[0] - parts[1]), "subtracted instead of adding")]
            if sum(x % 10 for x in parts) >= 10:
                out += [(ans - 10, "forgot to carry"), (ans + 10, "added the carried ten twice")]
            out += [
                (full[i][2], "added the numbers in the wrong row")
                for i in (r - 1, r + 1)
                if 0 <= i < 4
            ]
        elif params["layout"] == "column":
            total, other = full[r][2], full[r][1 - c]
            out = [
                (total + other, "added instead of subtracting"),
                (_smaller_from_larger(total, other), "took the smaller digit from the larger"),
                (other, "gave the other number in the row"),
            ]
            out += [
                (full[i][2] - other, "used the total of the wrong row")
                for i in (r - 1, r + 1)
                if 0 <= i < 4
            ]
        elif r == 4:
            column = [full[i][c] for i in range(4)]
            out = [
                (ans - min(column), "left out one number"),
                (ans - max(column), "left out one number"),
            ]
            if sum(x % 10 for x in column) >= 10:
                out += [
                    (_no_carry_sum(column), "forgot to carry"),
                    (ans + 10, "added a carried ten twice"),
                ]
        else:
            total = full[4][c]
            others = [full[i][c] for i in range(4) if i != r]
            out = [
                (total - others[0], "took away only one number"),
                (total - sum(others[:2]), "took away only two numbers"),
                (full[r][1 - c], "read the other column"),
                (ans + 10, "a slip of ten in the subtraction"),
                (ans - 10, "a slip of ten in the subtraction"),
            ]
        printed = {x for i, line in enumerate(full) for j, x in enumerate(line) if (i, j) != (r, c)}
        keep = [(v, why) for v, why in out if v > 0 and v != ans]
        # a number printed in the table is only an option when it is the slip itself
        return [(v, why) for v, why in keep if v not in printed or why.startswith(("gave", "read"))]

    @spread_sides
    def distractors(self, params: dict, solution: dict) -> list[Slip]:
        """Common wrong answers (EXA-122), best first."""
        return self._slips(params)

    def validate(self, params: dict, solution: dict) -> dict:
        r, c = params["missing"]
        counts = params["counts"]
        ans = solution["answer"]["value"]
        if params["layout"] == "column":
            row = [*counts[r], sum(counts[r])]
            row[c] = ans
            ok = row[0] + row[1] == row[2]  # the row adds up again with the answer in it
        else:
            col = [counts[i][c] for i in range(4)] + [sum(x[c] for x in counts)]
            col[r] = ans
            ok = sum(col[:4]) == col[4]
        checks = {"params_in_range": self._ok(params), "answer_verified": ok}
        return {"ok": all(checks.values()), "checks": checks}


register("bar_graph_compare", BarGraphCompareSolver())
register("table_complete", TableCompleteSolver())

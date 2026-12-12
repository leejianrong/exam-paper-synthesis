"""Growing patterns of sticks, dots and tiles (EXA-194), P5/P6, ladder ``Patterns``.

A real paper draws Figures 1 to 3 (or 4) of a pattern and asks about a later figure, the
general term, or which figure uses a given number of sticks. Every pattern here grows by the
same number of things each time, so Figure ``k`` has ``first + (k − 1) × step`` of them: the
working a pupil writes, and what :meth:`solve` computes. The figures themselves are built from
their shapes (a row of squares is the edges of its squares, a tile border the tiles round a
white middle), so the drawn counts are checked against the rule in ``validate``.

* ``pattern_figure``           (1 mark, P5, easy)   — the next few figures: how many in Figure 5–7.
* ``pattern_general``          (2 marks, P5, medium) — how many in Figure 15–60.
* ``pattern_reverse``          (2 marks, P6, medium) — which figure has ``N`` of them.
* ``pattern_structured``       (4 = 1 + 1 + 2, P5)  — a table to complete, a far figure, then
  which figure uses ``N`` sticks or dots.
* ``pattern_tiles_structured`` (4 = 2 + 2, P5)      — grey tiles round white ones: the grey
  tiles in a far figure, then the white tiles in the figure with ``G`` grey ones.
"""

from __future__ import annotations

import random
from collections.abc import Callable

from ..base import Slip, spread_sides
from ..registry import register
from .rate import NAME_POOL

Shape = dict[str, list]


def _square_edges(cells: list[tuple[int, int]]) -> list[list[int]]:
    """The rods round unit squares at ``(col, row)``, each shared edge once."""
    edges: set[tuple[int, int, int, int]] = set()
    for c, r in cells:
        edges |= {(c, r, c + 1, r), (c, r + 1, c + 1, r + 1), (c, r, c, r + 1)}
        edges.add((c + 1, r, c + 1, r + 1))
    return [list(e) for e in sorted(edges)]


def _ends(rods: list[list[int]]) -> list[list[int]]:
    return [list(p) for p in sorted({(r[0], r[1]) for r in rods} | {(r[2], r[3]) for r in rods})]


def _triangles(n: int) -> Shape:
    """``n`` equilateral triangles in a row, pointing up and down in turn (triangle lattice)."""
    edges: set[tuple[int, int, int, int]] = set()
    for i in range(n):
        if i % 2 == 0:  # up: base on the lower row
            corners = [(i, 1), (i + 2, 1), (i + 1, 0)]
        else:  # down: base on the upper row
            corners = [(i, 0), (i + 2, 0), (i + 1, 1)]
        for j in range(3):
            a, b = sorted((corners[j], corners[(j + 1) % 3]))
            edges.add((*a, *b))
    return {"rods": [list(e) for e in sorted(edges)]}


def _squares(n: int) -> Shape:
    return {"rods": _square_edges([(c, 0) for c in range(n)])}


def _double_squares(n: int) -> Shape:
    return {"rods": _square_edges([(c, r) for c in range(n) for r in (0, 1)])}


def _with_dots(shape: Callable[[int], Shape]) -> Callable[[int], Shape]:
    def build(n: int) -> Shape:
        rods = shape(n)["rods"]
        return {"rods": rods, "dots": _ends(rods)}

    return build


def _tiles(cells: list[tuple[int, int]], white: set[tuple[int, int]] | None = None) -> Shape:
    white = white or set()
    return {
        "tiles": [
            {"col": c, "row": r, "shaded": (c, r) not in white} for c, r in sorted(set(cells))
        ]
    }


def _l_tiles(n: int) -> Shape:
    """A column of ``n + 1`` tiles with ``n`` more along the bottom, to the right."""
    return _tiles([(0, r) for r in range(n + 1)] + [(c, n) for c in range(1, n + 1)])


def _cross_tiles(n: int) -> Shape:
    """A middle tile with an arm of ``n`` tiles on each side."""
    cells = [(n, n)]
    for k in range(1, n + 1):
        cells += [(n + k, n), (n - k, n), (n, n + k), (n, n - k)]
    return _tiles(cells)


def _border_row(n: int) -> Shape:
    """A row of ``n`` white tiles with a border of grey tiles all round."""
    cells = [(c, r) for c in range(n + 2) for r in range(3)]
    return _tiles(cells, {(c, 1) for c in range(1, n + 1)})


def _border_square(n: int) -> Shape:
    """An ``n`` by ``n`` square of white tiles with a border of grey tiles all round."""
    cells = [(c, r) for c in range(n + 2) for r in range(n + 2)]
    return _tiles(cells, {(c, r) for c in range(1, n + 1) for r in range(1, n + 1)})


class Family:
    def __init__(
        self,
        build: Callable[[int], Shape],
        count: Callable[[Shape], int],
        noun: str,
        intro: str,
        *,
        lattice: str = "square",
        rod_style: str = "stick",
        largest: int = 100,
        shown: tuple[int, ...] = (3, 4),
    ) -> None:
        self.build, self.count, self.noun, self.intro = build, count, noun, intro
        self.lattice, self.rod_style = lattice, rod_style
        self.largest = largest  # the farthest figure a question asks about
        self.shown = shown  # how many figures may be drawn (big figures: 3)

    def of(self, k: int) -> int:
        """How many there are in Figure ``k``, counted off the built figure."""
        return self.count(self.build(k))

    @property
    def first(self) -> int:
        return self.of(1)

    @property
    def step(self) -> int:
        return self.of(2) - self.of(1)

    def rule(self, k: int) -> int:
        """Figure ``k`` by the rule a pupil uses: Figure 1, then ``step`` more each time."""
        return self.first + (k - 1) * self.step


def _rods(s: Shape) -> int:
    return len(s["rods"])


def _dots(s: Shape) -> int:
    return len(s["dots"])


def _all_tiles(s: Shape) -> int:
    return len(s["tiles"])


def _grey(s: Shape) -> int:
    return sum(t["shaded"] for t in s["tiles"])


def white_tiles(family: str, k: int) -> int:
    return sum(not t["shaded"] for t in FAMILIES[family].build(k)["tiles"])


_STICKS = "{name} used identical sticks to make the figures below."
_DOTS = "{name} drew dots and lines to make the figures below."
_TILES = "{name} used square tiles to make the figures below."
_GREY = "{name} used grey and white square tiles to make the figures below."

FAMILIES: dict[str, Family] = {
    "squares": Family(_squares, _rods, "sticks", _STICKS),
    "triangles": Family(_triangles, _rods, "sticks", _STICKS, lattice="triangle"),
    "double_squares": Family(_double_squares, _rods, "sticks", _STICKS),
    "square_dots": Family(_with_dots(_squares), _dots, "dots", _DOTS, rod_style="line"),
    "double_square_dots": Family(
        _with_dots(_double_squares), _dots, "dots", _DOTS, rod_style="line"
    ),
    "l_tiles": Family(_l_tiles, _all_tiles, "tiles", _TILES),
    "cross_tiles": Family(_cross_tiles, _all_tiles, "tiles", _TILES, largest=40, shown=(3,)),
    "border_row": Family(_border_row, _grey, "grey tiles", _GREY),
    "border_square": Family(_border_square, _grey, "grey tiles", _GREY, largest=40, shown=(3,)),
}
SINGLE = sorted(FAMILIES)  # every family can be asked in one part
STRUCTURED = ["squares", "triangles", "double_squares", "square_dots", "double_square_dots"]
GREY_WHITE = ["border_row", "border_square"]


def pattern_spec(family: str, shown: int) -> dict:
    """Figures 1 to ``shown``, drawn."""
    f = FAMILIES[family]
    spec: dict = {"type": "pattern", "lattice": f.lattice}
    if f.rod_style != "stick":
        spec["rod_style"] = f.rod_style
    spec["figures"] = [{"label": f"Figure {k}", **f.build(k)} for k in range(1, shown + 1)]
    return spec


def _has(f: Family, count: int) -> str:
    """'is made up of 31 sticks' / 'has 31 dots'."""
    verb = "is made up of" if f.noun in ("sticks", "tiles") else "has"
    return f"{verb} {count} {f.noun}"


def _how_many(f: Family, k: int) -> str:
    if f.noun in ("sticks", "tiles"):
        return f"How many {f.noun} are needed to make Figure {k}?"
    return f"How many {f.noun} are there in Figure {k}?"


def _rule_steps(f: Family, k: int) -> list[tuple[str, str]]:
    """(text, expr) working for the count in Figure ``k``."""
    first, second, step = f.of(1), f.of(2), f.step
    return [
        (
            f"Figure 1 has {first} {f.noun} and Figure 2 has {second}. Each figure has "
            f"{second} − {first} = {step} more {f.noun} than the one before.",
            f"{second}-{first}",
        ),
        (
            f"Figure {k} has {first} + ({k} − 1) × {step} = {f.rule(k)} {f.noun}.",
            f"{first}+({k}-1)*{step}",
        ),
    ]


def _reverse_steps(f: Family, total: int) -> list[tuple[str, str]]:
    """(text, expr) working for the figure with ``total`` of them."""
    first, step = f.first, f.step
    after = (total - first) // step
    return [
        _rule_steps(f, 2)[0],
        (
            f"{total} − {first} = {total - first} more {f.noun} than Figure 1, which is "
            f"{total - first} ÷ {step} = {after} figures after Figure 1.",
            f"({total}-{first})/{step}",
        ),
        (f"Figure number = {after} + 1 = {after + 1}.", f"({total}-{first})/{step}+1"),
    ]


def _inter(steps: list[tuple[str, str]], prefix: str = "") -> dict:
    out = {}
    for i, (text, expr) in enumerate(steps, 1):
        out[f"{prefix}step{i}"] = text
        out[f"{prefix}expr{i}"] = expr
    return out


def _drawn_follow_the_rule(f: Family, shown: int) -> bool:
    return all(f.of(k) == f.rule(k) for k in range(1, shown + 1)) and f.step > 0


def _count_answer(value: int) -> dict:
    return {"type": "integer", "value": value}


def _count_slips(f: Family, k: int) -> list[Slip]:
    """Wrong counts for Figure ``k``, best first, on both sides of the answer."""
    ans, first, step = f.rule(k), f.first, f.step
    return [
        (step * k, f"multiplied the figure number by {step} and left out the rest"),
        (first * k, f"multiplied Figure 1's {first} {f.noun} by the figure number"),
        (ans + step, "counted one figure too many"),
        (ans - step, "counted one figure too few"),
        (step * (k - 1), "left out Figure 1's own " + f.noun),
        (first + k * step, "added the increase once for every figure"),
    ]


def _figure_slips(f: Family, total: int, k: int) -> list[Slip]:
    """Wrong figure numbers for the figure with ``total`` of them, both sides of ``k``."""
    first, step = f.first, f.step
    slips: list[Slip] = [
        (k - 1, "forgot to add 1 for Figure 1"),
        (k + 1, "added 1 twice"),
    ]
    if total % step == 0:
        slips.append((total // step, f"divided the {f.noun} by {step}"))
    if total % first == 0:
        slips.append((total // first, f"divided by Figure 1's {first} {f.noun}"))
    if (total + first) % step == 0:
        slips.append(((total + first) // step, f"added Figure 1's {f.noun} instead"))
    slips += [(k - 2, "miscounted the increase"), (k + 2, "miscounted the increase")]
    return slips


def _base_checks(params: dict) -> dict[str, bool]:
    f = FAMILIES[params["family"]]
    return {
        "shown_allowed": params["shown"] in f.shown,
        "drawn_follow_the_rule": _drawn_follow_the_rule(f, params["shown"]),
    }


# --------------------------------------------------------------------------- 1 mark


class PatternFigureSolver:
    def sample(self, schema: dict, rng: random.Random) -> dict:
        family = rng.choice(SINGLE)
        shown = rng.choice(FAMILIES[family].shown)
        return {
            "name": rng.choice(NAME_POOL),
            "family": family,
            "shown": shown,
            "n": shown + rng.randint(1, 3),
        }

    def solve(self, params: dict) -> dict:
        f, k = FAMILIES[params["family"]], params["n"]
        return {
            "answer": _count_answer(f.rule(k)),
            "intermediates": {
                "intro": f.intro.format(name=params["name"]) + " The pattern continues.",
                "ask": _how_many(f, k),
                "noun": f.noun,
                **_inter(_rule_steps(f, k)),
            },
        }

    @spread_sides
    def distractors(self, params: dict, solution: dict) -> list[Slip]:
        return _count_slips(FAMILIES[params["family"]], params["n"])

    def validate(self, params: dict, solution: dict) -> dict:
        f, k = FAMILIES[params["family"]], params["n"]
        checks = _base_checks(params)
        checks["beyond_the_drawn"] = params["shown"] < k <= params["shown"] + 3
        checks["answer_verified"] = solution["answer"]["value"] == f.of(k)
        return {"ok": all(checks.values()), "checks": checks}

    def diagram(self, params: dict, solution: dict) -> dict:
        return pattern_spec(params["family"], params["shown"])


# --------------------------------------------------------------------------- 2 marks


class PatternGeneralSolver(PatternFigureSolver):
    def sample(self, schema: dict, rng: random.Random) -> dict:
        family = rng.choice(SINGLE)
        f = FAMILIES[family]
        return {
            "name": rng.choice(NAME_POOL),
            "family": family,
            "shown": rng.choice(f.shown),
            "n": rng.randint(15, min(60, f.largest)),
        }

    def validate(self, params: dict, solution: dict) -> dict:
        f, k = FAMILIES[params["family"]], params["n"]
        checks = _base_checks(params)
        checks["far_figure"] = 15 <= k <= f.largest
        checks["answer_verified"] = solution["answer"]["value"] == f.of(k)
        return {"ok": all(checks.values()), "checks": checks}


class PatternReverseSolver:
    def sample(self, schema: dict, rng: random.Random) -> dict:
        family = rng.choice(SINGLE)
        f = FAMILIES[family]
        return {
            "name": rng.choice(NAME_POOL),
            "family": family,
            "shown": rng.choice(f.shown),
            "n": rng.randint(12, min(60, f.largest)),
        }

    def solve(self, params: dict) -> dict:
        f, k = FAMILIES[params["family"]], params["n"]
        total = f.rule(k)
        return {
            "answer": _count_answer(k),
            "intermediates": {
                "intro": f.intro.format(name=params["name"]) + " The pattern continues.",
                "ask": f"One figure in the pattern {_has(f, total)}. What is its figure number?",
                "noun": f.noun,
                "total": total,
                **_inter(_reverse_steps(f, total)),
            },
        }

    @spread_sides
    def distractors(self, params: dict, solution: dict) -> list[Slip]:
        f, k = FAMILIES[params["family"]], params["n"]
        return _figure_slips(f, f.rule(k), k)

    def validate(self, params: dict, solution: dict) -> dict:
        f, k = FAMILIES[params["family"]], params["n"]
        total = f.rule(k)
        checks = _base_checks(params)
        checks["far_figure"] = 12 <= k <= f.largest
        checks["answer_verified"] = solution["answer"]["value"] == k and f.of(k) == total
        return {"ok": all(checks.values()), "checks": checks}

    def diagram(self, params: dict, solution: dict) -> dict:
        return pattern_spec(params["family"], params["shown"])


# --------------------------------------------------------------------------- structured


class PatternStructuredSolver:
    """(a) the table's Figure 4; (b) Figure ``n``; (c) the figure with ``m``'s count."""

    def sample(self, schema: dict, rng: random.Random) -> dict:
        while True:
            n, m = rng.randint(20, 100), rng.randint(15, 80)
            if n != m:
                return {
                    "name": rng.choice(NAME_POOL),
                    "family": rng.choice(STRUCTURED),
                    "n": n,
                    "m": m,
                }

    def table(self, params: dict, solution: dict) -> dict:
        f = FAMILIES[params["family"]]
        return {
            "caption": None,
            "headers": ["Figure number", 1, 2, 3, 4],
            "rows": [[f"Number of {f.noun}", f.of(1), f.of(2), f.of(3), {"answer_for": "a"}]],
        }

    def solve(self, params: dict) -> dict:
        f, n, m = FAMILIES[params["family"]], params["n"], params["m"]
        total = f.rule(m)
        return {
            "answers": [_count_answer(f.rule(4)), _count_answer(f.rule(n)), _count_answer(m)],
            "intermediates": {
                "intro": f.intro.format(name=params["name"]) + " The pattern continues.",
                "noun": f.noun,
                "c3": f.of(3),
                "step": f.step,
                "c4": f.rule(4),
                "ask_b": _how_many(f, n),
                "ask_c": f"One figure in the pattern {_has(f, total)}. What is its figure number?",
                **_inter(_rule_steps(f, n), "b_"),
                **_inter(_reverse_steps(f, total), "c_"),
            },
        }

    def validate(self, params: dict, solution: dict) -> dict:
        f, n, m = FAMILIES[params["family"]], params["n"], params["m"]
        a, b, c = (x["value"] for x in solution["answers"])
        checks = {
            "drawn_follow_the_rule": _drawn_follow_the_rule(f, 4),
            "different_figures": n != m and n > 4 and m > 4,
            "answers_verified": a == f.of(4) and b == f.of(n) and f.of(c) == f.rule(m),
        }
        return {"ok": all(checks.values()), "checks": checks}

    def diagram(self, params: dict, solution: dict) -> dict:
        return pattern_spec(params["family"], 3)


class PatternTilesStructuredSolver:
    """(a) the grey tiles in Figure ``n``; (b) the white tiles in the figure with ``m``'s grey."""

    def sample(self, schema: dict, rng: random.Random) -> dict:
        family = rng.choice(GREY_WHITE)
        f = FAMILIES[family]
        while True:
            n, m = rng.randint(10, f.largest), rng.randint(8, min(f.largest, 30))
            if n != m:
                return {
                    "name": rng.choice(NAME_POOL),
                    "family": family,
                    "shown": rng.choice(f.shown),
                    "n": n,
                    "m": m,
                }

    def solve(self, params: dict) -> dict:
        family, n, m = params["family"], params["n"], params["m"]
        f = FAMILIES[family]
        grey = f.rule(m)
        white = m if family == "border_row" else m * m
        white_text = (
            f"Figure {m} has {m} white tiles (Figure 1 has 1, and each figure has 1 more)."
            if family == "border_row"
            else f"Figure {m} has {m} × {m} = {white} white tiles (a square of {m} by {m})."
        )
        white_expr = f"{m}" if family == "border_row" else f"{m}*{m}"
        return {
            "answers": [_count_answer(f.rule(n)), _count_answer(white)],
            "intermediates": {
                "intro": f.intro.format(name=params["name"]) + " The pattern continues.",
                "ask_a": _how_many(f, n),
                "ask_b": (
                    f"One figure in the pattern has {grey} grey tiles. How many white tiles are "
                    "there in this figure?"
                ),
                **_inter(_rule_steps(f, n), "a_"),
                **_inter(_reverse_steps(f, grey)[1:], "b_"),
                "b_step3": white_text,
                "b_expr3": white_expr,
            },
        }

    def validate(self, params: dict, solution: dict) -> dict:
        family, n, m = params["family"], params["n"], params["m"]
        f = FAMILIES[family]
        grey_n, white = (x["value"] for x in solution["answers"])
        checks = {
            **_base_checks(params),
            "different_figures": n != m,
            "answers_verified": grey_n == f.of(n) and white == white_tiles(family, m),
        }
        return {"ok": all(checks.values()), "checks": checks}

    def diagram(self, params: dict, solution: dict) -> dict:
        return pattern_spec(params["family"], params["shown"])


register("pattern_figure", PatternFigureSolver())
register("pattern_general", PatternGeneralSolver())
register("pattern_reverse", PatternReverseSolver())
register("pattern_structured", PatternStructuredSolver())
register("pattern_tiles_structured", PatternTilesStructuredSolver())

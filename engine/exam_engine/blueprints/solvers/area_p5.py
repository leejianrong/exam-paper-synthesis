"""Solvers for three P5 Area & Perimeter blueprints (EXA-228, W3b). None is on a ladder.

Every figure is **drawn to scale** (figure units are cm), so the invariant test measures the
answer off the drawing.

* ``triangle_area`` (easy, 1 mark) — the area of triangle ABC with its base, its height and
  one slanted side marked: a right-angled triangle (the height is a side), an acute one (the
  height AD inside it) or an obtuse one (AD outside, from CB extended). The slanted side is the
  classic trap: it is not the height. Its length is whole: offset, height and slant are a
  Pythagorean triple.
* ``shaded_area`` (hard, 3 marks) — a rectangle (or square) ABCD with E on DC and F on BC:
  the shaded triangle AEF (the rectangle less three right-angled triangles), or the unshaded
  part AECF when triangles ADE and ABF are shaded.
* ``rectangle_missing_side`` (medium, 2 marks) — a rectangle's breadth from its perimeter and
  length; a square's perimeter from its area; a rectangle's breadth when its perimeter equals
  a square's; the perimeter of a square whose area equals a rectangle's.

Exact integer arithmetic throughout (every triangle's area is whole by construction).
"""

from __future__ import annotations

import random
from fractions import Fraction
from math import isqrt

from ..base import Slip, each_side, spread_sides
from ..registry import register
from .geometry_area_common import AREA_UNIT, LEN_UNIT, _labels, _pt


def _whole(slips: list[Slip], answer: int) -> list[Slip]:
    return [(v, why) for v, why in slips if v > 0 and Fraction(v).denominator == 1 and v != answer]


def _seg(a: str, b: str, label: str | None = None, **kw: object) -> dict:
    seg: dict = {"from": a, "to": b, **kw}
    if label is not None:
        seg["label"] = label
    return seg


def _figure(built: dict) -> dict:
    return {
        "type": "geometry_figure",
        "unit": "cm",
        "points": built["points"],
        "segments": built["segments"],
        "arcs": [],
        "angles": built["angles"],
        "shaded": built["shaded"],
        # the dividing lines' ends (T1, U1, ...) are construction points, never printed
        "labels": _labels([p["id"] for p in built["points"] if len(p["id"]) == 1]),
    }


def _solution(built: dict, unit: str) -> dict:
    out = {"question_text": built["text"]}
    for i, (step, expr) in enumerate(built["steps"], 1):
        out[f"step{i}"] = step
        if expr:  # a reasoning step has no working (its template step has no expr)
            out[f"expr{i}"] = expr
    return {
        "answer": {"type": "integer", "value": built["answer"], "unit": unit},
        "intermediates": out,
    }


# --------------------------------------------------------------------------- triangle area

# (offset, height, slant): the slanted side AB over a horizontal offset, a whole length
TRIPLES = [
    (3, 4, 5),
    (4, 3, 5),
    (6, 8, 10),
    (8, 6, 10),
    (5, 12, 13),
    (12, 5, 13),
    (9, 12, 15),
    (12, 9, 15),
    (8, 15, 17),
    (15, 8, 17),
    (12, 16, 20),
    (16, 12, 20),
]
# (base, height, slant) of a right-angled triangle: its two shorter sides and the longest
RIGHT_LEGS = [(o, h, s) for o, h, s in TRIPLES if o <= 16] + [
    (20, 15, 25),
    (15, 20, 25),
    (24, 7, 25),
    (24, 10, 26),
    (24, 18, 30),
    (21, 20, 29),
]
SHAPES = ("right", "acute", "obtuse")


def _triangle(shape: str, base: int, height: int, offset: int) -> dict:
    """Base BC along the bottom, apex A above it (figure y grows downwards). A right-angled
    triangle has its right angle at B (``offset`` 0) or at C (``offset`` = ``base``)."""
    slant = isqrt(offset * offset + height * height)
    ans = base * height // 2
    if shape == "right":  # the height is the side from A down to the right angle
        slant = isqrt(base * base + height * height)
        at, far = ("B", "C") if offset == 0 else ("C", "B")
        points = [_pt("A", offset, -height), _pt("B", 0, 0), _pt("C", base, 0)]
        segments = [
            _seg("A", at, f"{height} cm"),
            _seg("B", "C", f"{base} cm"),
            _seg(far, "A", f"{slant} cm"),
        ]
        angles = [{"at": at, "from": far, "to": "A", "right": True}]
        lengths = {f"A-{at}": height, "B-C": base, f"{far}-A": slant}
        angle = "ABC" if at == "B" else "ACB"
        text = (
            f"In triangle ABC, ∠{angle} = 90°. A{at} = {height} cm, BC = {base} cm and "
            f"A{far} = {slant} cm. Find the area of triangle ABC."
        )
        steps = [f"A{at} is perpendicular to BC, so A{at} is the height on the base BC."]
    else:
        x = offset if shape == "acute" else -offset
        points = [_pt("A", x, -height), _pt("B", 0, 0), _pt("C", base, 0), _pt("D", x, 0)]
        segments = [
            _seg("A", "B", f"{slant} cm"),
            _seg("B", "C", f"{base} cm"),
            _seg("C", "A"),
            _seg("A", "D", f"{height} cm", dashed=True),
        ]
        if shape == "obtuse":
            segments.append(_seg("D", "B", dashed=True))
        to = "C" if shape == "acute" else "B"
        angles = [{"at": "D", "from": "A", "to": to, "right": True}]
        lengths = {"A-B": slant, "B-C": base, "A-D": height}
        where = (
            "D is a point on BC and AD is perpendicular to BC"
            if shape == "acute"
            else "DBC is a straight line and AD is perpendicular to DC"
        )
        text = (
            f"In the figure, {where}. BC = {base} cm, AD = {height} cm and AB = {slant} cm. "
            "Find the area of triangle ABC."
        )
        steps = [
            f"AD is perpendicular to BC{'' if shape == 'acute' else ' extended'}, so AD is "
            "the height on the base BC."
        ]
    steps_x = [
        (steps[0], ""),
        (f"Area = ½ × {base} cm × {height} cm = {ans} cm².", f"{base}*{height}/2"),
    ]
    return {
        "points": points,
        "segments": segments,
        "angles": angles,
        "shaded": [{"boundary": ["A", "B", "C"]}],
        "lengths": lengths,
        "slant": slant,
        "answer": ans,
        "text": text,
        "steps": steps_x,
    }


class TriangleAreaSolver:
    """``shape`` — right, acute or obtuse; ``base`` — BC; ``height`` — the height from A;
    ``offset`` — how far the foot of the height D is from B (0 for a right angle at B);
    ``lengths`` — the labelled-length contract map the figure check reads."""

    def sample(self, schema: dict, rng: random.Random) -> dict:
        shape = rng.choice(SHAPES)
        for tries in range(10_000):
            offset, height, slant = rng.choice(TRIPLES)
            if shape == "right":
                base, height, slant = rng.choice(RIGHT_LEGS)
                offset = rng.choice((0, base))
            elif shape == "acute":
                base = rng.randint(offset + 2, 20)
            else:
                base = rng.randint(4, 12)
            params = {"shape": shape, "base": base, "height": height, "offset": offset}
            if self._ok(params) and each_side(
                self._slips(params), base * height // 2, 2 if tries < 3 else 1
            ):
                params["lengths"] = _triangle(shape, base, height, offset)["lengths"]
                return params
        raise AssertionError("unreachable: the 1-each-side space is wide")

    @staticmethod
    def _ok(params: dict) -> bool:
        shape, b, h, o = (params[k] for k in ("shape", "base", "height", "offset"))
        if shape == "right":
            return any(t[:2] == (b, h) for t in RIGHT_LEGS) and o in (0, b)
        if not any(t[:2] == (o, h) for t in TRIPLES) or b * h % 2:
            return False
        if b >= 4 * h:  # too flat to label each side beside itself (test_figure_labels)
            return False
        if shape == "acute":
            return 1 <= o <= b - 2 and b <= 20
        return 4 <= b <= 12  # a longer base makes AB and AC too close to label AB inside

    def _built(self, params: dict) -> dict:
        return _triangle(params["shape"], params["base"], params["height"], params["offset"])

    def solve(self, params: dict) -> dict:
        return _solution(self._built(params), AREA_UNIT)

    def _slips(self, params: dict) -> list[Slip]:
        b, h = params["base"], params["height"]
        s = _triangle(params["shape"], b, h, params["offset"])["slant"]
        side = "AB"
        if params["shape"] == "right":
            side = "AC" if params["offset"] == 0 else "AB"
        out: list[Slip] = [
            (b * h, "forgot to halve"),
            (Fraction(b * s, 2), f"used {side} as the height"),
            (Fraction(h * s, 2), f"used {side} as the base"),
            (b + h, "added the base and the height"),
            (b * s, f"used {side} as the height and forgot to halve"),
            (Fraction(b * h, 4), "halved twice"),
        ]
        return _whole(out, b * h // 2)

    @spread_sides
    def distractors(self, params: dict, solution: dict) -> list[Slip]:
        """Wrong areas (cm²), best first: the slanted side taken as the height first."""
        return self._slips(params)

    def validate(self, params: dict, solution: dict) -> dict:
        b, h = params["base"], params["height"]
        checks = {
            "params_in_range": self._ok(params),
            "lengths_contract": params.get("lengths") == self._built(params)["lengths"],
            "answer_verified": 2 * solution["answer"]["value"] == b * h,
        }
        return {"ok": all(checks.values()), "checks": checks}

    def diagram(self, params: dict, solution: dict) -> dict:
        return _figure(self._built(params))


# --------------------------------------------------------------------------- shaded area

AREA_TEMPLATES = ("corner", "two_corners")


def _shaded(template: str, w: int, h: int, x: int, y: int) -> dict:
    """ABCD with A top left (figure y down); E on DC with DE = x, F on BC with BF = y."""
    rect = w * h
    ade, abf, ecf = h * x // 2, w * y // 2, (w - x) * (h - y) // 2
    points = [_pt("A", 0, 0), _pt("B", w, 0), _pt("C", w, h), _pt("D", 0, h)]
    points += [_pt("E", x, h), _pt("F", w, y)]
    square = w == h
    segments = [
        _seg("A", "B", f"{w} cm"),
        _seg("B", "F", f"{y} cm"),
        _seg("F", "C"),
        _seg("C", "E"),
        _seg("E", "D", f"{x} cm"),
        _seg("D", "A", None if square else f"{h} cm"),
        _seg("A", "E"),
        _seg("A", "F"),
    ]
    lengths = {"A-B": w, "B-F": y, "E-D": x} | ({} if square else {"D-A": h})
    shape = f"ABCD is a square of side {w} cm" if square else "ABCD is a rectangle"
    given = (
        f"DE = {x} cm and BF = {y} cm"
        if square
        else f"AB = {w} cm, AD = {h} cm, DE = {x} cm and BF = {y} cm"
    )
    head = f"{shape}. E is a point on DC and F is a point on BC. {given}."
    rect_step = (
        f"Area of {'square' if square else 'rectangle'} ABCD = {w} cm × {h} cm = {rect} cm².",
        f"{w}*{h}",
    )
    if template == "corner":
        segments.append(_seg("E", "F"))
        shaded = [{"boundary": ["A", "E", "F"]}]
        ans = rect - ade - abf - ecf
        text = f"{head} Find the area of the shaded triangle AEF."
        steps = [
            rect_step,
            (
                f"Triangle ADE = ½ × {h} × {x} = {ade} cm², triangle ABF = ½ × {w} × {y} = "
                f"{abf} cm², triangle ECF = ½ × {w - x} × {h - y} = {ecf} cm².",
                f"{ade}+{abf}+{ecf}",
            ),
            (
                f"Shaded area = {rect} − {ade} − {abf} − {ecf} = {ans} cm².",
                f"{rect}-{ade}-{abf}-{ecf}",
            ),
        ]
    else:
        shaded = [{"boundary": ["A", "D", "E"]}, {"boundary": ["A", "B", "F"]}]
        ans = rect - ade - abf
        text = f"{head} Find the area of the unshaded part of the figure."
        steps = [
            rect_step,
            (
                f"Shaded area = ½ × {h} × {x} + ½ × {w} × {y} = {ade} + {abf} = {ade + abf} cm².",
                f"{ade}+{abf}",
            ),
            (f"Unshaded area = {rect} − {ade + abf} = {ans} cm².", f"{rect}-{ade + abf}"),
        ]
    return {
        "points": points,
        "segments": segments,
        "angles": [{"at": "D", "from": "A", "to": "C", "right": True}],
        "shaded": shaded,
        "lengths": lengths,
        "parts": (rect, ade, abf, ecf),
        "answer": ans,
        "text": text,
        "steps": steps,
    }


class ShadedAreaSolver:
    """``template`` — corner (find the shaded triangle AEF) or two_corners (ADE and ABF
    shaded, find the unshaded part); ``w`` = AB, ``h`` = AD (equal for a square), ``x`` = DE,
    ``y`` = BF; ``lengths`` — the labelled-length contract map."""

    def sample(self, schema: dict, rng: random.Random) -> dict:
        template = rng.choice(AREA_TEMPLATES)
        square = rng.random() < 0.3
        for tries in range(10_000):
            w = rng.randint(8, 20)
            h = w if square else rng.randint(6, w - 2)
            params = {
                "template": template,
                "w": w,
                "h": h,
                "x": rng.randint(2, w - 3),
                "y": rng.randint(2, h - 3),
            }
            if self._ok(params) and each_side(
                self._slips(params), self._built(params)["answer"], 2 if tries < 3 else 1
            ):
                params["lengths"] = self._built(params)["lengths"]
                return params
        raise AssertionError("unreachable: the 1-each-side space is wide")

    @staticmethod
    def _ok(params: dict) -> bool:
        w, h, x, y = (params[k] for k in ("w", "h", "x", "y"))
        evens = (h * x) % 2 == 0 and (w * y) % 2 == 0 and ((w - x) * (h - y)) % 2 == 0
        return (
            params["template"] in AREA_TEMPLATES
            and 6 <= h <= w <= 20
            and 2 <= x <= w - 3
            and 2 <= y <= h - 3
            and x != y
            and evens
        )

    @staticmethod
    def _built(params: dict) -> dict:
        return _shaded(params["template"], params["w"], params["h"], params["x"], params["y"])

    def solve(self, params: dict) -> dict:
        return _solution(self._built(params), AREA_UNIT)

    def _slips(self, params: dict) -> list[Slip]:
        built = self._built(params)
        rect, ade, abf, ecf = built["parts"]
        ans = built["answer"]
        if params["template"] == "corner":
            out: list[Slip] = [
                (rect - ade - abf, "left out triangle ECF"),
                (ade + abf + ecf, "gave the unshaded area"),
                (Fraction(rect, 2), "took the shaded triangle as half the rectangle"),
                (ans - ecf, "did not halve when finding triangle ECF"),
                (rect, "gave the area of the whole rectangle"),
                (ans - abf, "did not halve when finding triangle ABF"),
                (rect - ecf, "took away triangle ECF only"),
            ]
        else:
            out = [
                (ade + abf, "gave the shaded area"),
                (rect - ade, "took away triangle ADE only"),
                (ans - ade, "did not halve when finding triangle ADE"),
                (rect - 2 * (ade + abf), "did not halve the two triangles"),
                (Fraction(rect, 2), "took the unshaded part as half the rectangle"),
                (rect, "gave the area of the whole rectangle"),
            ]
        return _whole(out, ans)

    @spread_sides
    def distractors(self, params: dict, solution: dict) -> list[Slip]:
        """Wrong areas (cm²), best first."""
        return self._slips(params)

    def validate(self, params: dict, solution: dict) -> dict:
        w, h, x, y = (params[k] for k in ("w", "h", "x", "y"))
        # the other way round: the asked part and every other piece make up the rectangle
        pieces = {"corner": h * x + w * y + (w - x) * (h - y), "two_corners": h * x + w * y}
        checks = {
            "params_in_range": self._ok(params),
            "lengths_contract": params.get("lengths") == self._built(params)["lengths"],
            "answer_verified": 2 * solution["answer"]["value"] + pieces[params["template"]]
            == 2 * w * h,
        }
        return {"ok": all(checks.values()), "checks": checks}

    def diagram(self, params: dict, solution: dict) -> dict:
        return _figure(self._built(params))


# --------------------------------------------------------------------------- missing side

SIDE_TEMPLATES = ("perimeter_side", "square_area", "same_perimeter", "same_area")
# rectangles (a by b) with the area of a whole-number square: 9 by 4, 18 by 8, ...
SAME_AREA = [
    (a, s * s // a)
    for s in range(4, 25)
    for a in range(s + 1, 49)
    if s * s % a == 0 and s * s // a >= 2 and a <= 8 * (s * s // a)  # not too thin to label
]
ASKS = ("square", "rectangle")  # same_area: the square's perimeter, or the rectangle's
GAP = 8  # cm between the two shapes of a figure, room for their labels


def _rect_points(names: str, x0: float, w: int, h: int) -> list[dict]:
    a, b, c, d = list(names)
    return [_pt(a, x0, 0), _pt(b, x0 + w, 0), _pt(c, x0 + w, h), _pt(d, x0, h)]


def _square_segments(names: str, label: str | None = None) -> list[dict]:
    a, b, c, d = list(names)
    return [
        _seg(a, b, label, ticks=1),
        _seg(b, c, ticks=1),
        _seg(c, d, ticks=1),
        _seg(d, a, ticks=1),
    ]


def _missing(template: str, a: int, b: int, ask: str = "square") -> dict:
    """``perimeter_side``: rectangle AB = a, BC = b. ``square_area``: b identical squares of
    side a in a row (one square when b is 1).
    ``same_perimeter``: square side a, rectangle AB = b. ``same_area``: rectangle a by b and
    a square of the same area; ``ask`` "square" gives the rectangle and asks the square's
    perimeter, "rectangle" gives the square and AB and asks the rectangle's perimeter."""
    right = [{"at": "A", "from": "B", "to": "D", "right": True}]
    if template == "perimeter_side":
        per = 2 * (a + b)
        points = _rect_points("ABCD", 0, a, b)
        segments = [_seg("A", "B", f"{a} cm"), _seg("B", "C", "?"), _seg("C", "D"), _seg("D", "A")]
        lengths = {"A-B": a}
        text = f"ABCD is a rectangle. Its perimeter is {per} cm and AB = {a} cm. Find BC."
        ans = b
        steps = [
            (f"AB + BC = {per} cm ÷ 2 = {per // 2} cm.", f"{per}/2"),
            (f"BC = {per // 2} cm − {a} cm = {b} cm.", f"{per // 2}-{a}"),
        ]
    elif template == "square_area" and b == 1:
        points = _rect_points("ABCD", 0, a, a)
        segments = _square_segments("ABCD")
        lengths = {}
        text = f"ABCD is a square. Its area is {a * a} cm². Find its perimeter."
        ans = 4 * a
        steps = [
            (f"{a} × {a} = {a * a}, so each side of the square is {a} cm.", f"{a * a}/{a}"),
            (f"Perimeter = 4 × {a} cm = {ans} cm.", f"4*{a}"),
        ]
    elif template == "square_area":  # b squares in a row make rectangle ABCD
        points = _rect_points("ABCD", 0, a * b, a)
        segments = [_seg("A", "B"), _seg("B", "C"), _seg("C", "D"), _seg("D", "A")]
        for i in range(1, b):  # the lines between the squares, top to bottom
            points += [_pt(f"T{i}", a * i, 0), _pt(f"U{i}", a * i, a)]
            segments.append(_seg(f"T{i}", f"U{i}"))
        lengths = {}
        word = {2: "two", 3: "three", 4: "four"}[b]
        text = (
            f"Rectangle ABCD is made up of {word} identical squares. The area of each square "
            f"is {a * a} cm². Find the perimeter of ABCD."
        )
        ans = 2 * (a * b + a)
        steps = [
            (f"{a} × {a} = {a * a}, so each side of a square is {a} cm.", f"{a * a}/{a}"),
            (
                f"AB = {b} × {a} cm = {a * b} cm and BC = {a} cm, so the perimeter of ABCD = "
                f"2 × ({a * b} cm + {a} cm) = {ans} cm.",
                f"2*({b}*{a}+{a})",
            ),
        ]
    elif template == "same_perimeter":
        per = 4 * a
        bc = per // 2 - b
        points = _rect_points("PQRS", 0, a, a) + _rect_points("ABCD", a + GAP, b, bc)
        segments = _square_segments("PQRS", f"{a} cm")
        segments += [_seg("A", "B", f"{b} cm"), _seg("B", "C", "?"), _seg("C", "D"), _seg("D", "A")]
        right = [{"at": "P", "from": "Q", "to": "S", "right": True}, *right]
        lengths = {"P-Q": a, "A-B": b}
        text = (
            f"PQRS is a square of side {a} cm. Rectangle ABCD has the same perimeter as the "
            f"square, and AB = {b} cm. Find BC."
        )
        ans = bc
        steps = [
            (f"Perimeter of the square = 4 × {a} cm = {per} cm.", f"4*{a}"),
            (f"BC = {per} cm ÷ 2 − {b} cm = {bc} cm.", f"{per}/2-{b}"),
        ]
    elif ask == "rectangle":
        s = isqrt(a * b)
        per = 2 * (a + b)
        points = _rect_points("PQRS", 0, s, s) + _rect_points("ABCD", s + GAP, a, b)
        segments = _square_segments("PQRS", f"{s} cm")
        segments += [_seg("A", "B", f"{a} cm"), _seg("B", "C"), _seg("C", "D"), _seg("D", "A")]
        right = [{"at": "P", "from": "Q", "to": "S", "right": True}, *right]
        lengths = {"P-Q": s, "A-B": a}
        text = (
            f"PQRS is a square of side {s} cm. Rectangle ABCD has the same area as the square, "
            f"and AB = {a} cm. Find the perimeter of ABCD."
        )
        ans = per
        steps = [
            (
                f"Area of the square = {s} cm × {s} cm = {s * s} cm², so BC = {s * s} cm² ÷ "
                f"{a} cm = {b} cm.",
                f"{s}*{s}/{a}",
            ),
            (f"Perimeter of ABCD = 2 × ({a} cm + {b} cm) = {per} cm.", f"2*({a}+{b})"),
        ]
    else:
        s = isqrt(a * b)
        points = _rect_points("ABCD", 0, a, b) + _rect_points("PQRS", a + GAP, s, s)
        segments = [
            _seg("A", "B", f"{a} cm"),
            _seg("B", "C", f"{b} cm"),
            _seg("C", "D"),
            _seg("D", "A"),
        ]
        segments += _square_segments("PQRS")
        right = [*right, {"at": "P", "from": "Q", "to": "S", "right": True}]
        lengths = {"A-B": a, "B-C": b}
        text = (
            f"Rectangle ABCD is {a} cm long and {b} cm wide. Square PQRS has the same area as "
            "the rectangle. Find the perimeter of the square."
        )
        ans = 4 * s
        steps = [
            (
                f"Area = {a} cm × {b} cm = {a * b} cm², and {s} × {s} = {a * b}, so each side "
                f"of the square is {s} cm.",
                f"{a * b}/{s}",
            ),
            (f"Perimeter of the square = 4 × {s} cm = {ans} cm.", f"4*{s}"),
        ]
    return {
        "points": points,
        "segments": segments,
        "angles": right,
        "shaded": [],
        "lengths": lengths,
        "answer": ans,
        "text": text,
        "steps": steps,
    }


class RectangleMissingSideSolver:
    """``template`` — see :func:`_missing`; ``a``, ``b`` — its two numbers; ``ask`` — for
    ``same_area`` only, whose perimeter is asked; ``lengths`` — the labelled-length contract
    map."""

    def sample(self, schema: dict, rng: random.Random) -> dict:
        template = rng.choice(SIDE_TEMPLATES)
        squares = rng.choice((1, 2, 3, 4))  # square_area: how many squares in a row
        for tries in range(10_000):
            if template == "perimeter_side":
                a, b = rng.randint(4, 20), rng.randint(4, 20)
            elif template == "square_area":
                a, b = rng.randint(3, 15), squares
            elif template == "same_perimeter":
                a = rng.randint(6, 15)
                b = rng.randint(3, a - 2)
            else:
                a, b = rng.choice(SAME_AREA)
            params: dict = {"template": template, "a": a, "b": b}
            if template == "same_area":
                params["ask"] = rng.choice(ASKS)
            built = self._built(params)
            if self._ok(params) and each_side(
                self._slips(params), built["answer"], 2 if tries < 3 else 1
            ):
                params["lengths"] = built["lengths"]
                return params
        raise AssertionError("unreachable: the 1-each-side space is wide")

    @staticmethod
    def _ok(params: dict) -> bool:
        t, a, b = params["template"], params["a"], params["b"]
        if t == "perimeter_side":
            return 4 <= a <= 20 and 4 <= b <= 20 and abs(a - b) >= 2
        if t == "square_area":
            return 3 <= a <= 15 and 1 <= b <= 4 and (b > 1 or a >= 4)
        if t == "same_perimeter":
            return 6 <= a <= 15 and 3 <= b <= a - 2
        s = isqrt(a * b)
        ask_ok = params.get("ask", "square") in ASKS
        return ask_ok and s * s == a * b and 2 <= b < s < a <= min(48, 8 * b)

    @staticmethod
    def _built(params: dict) -> dict:
        return _missing(params["template"], params["a"], params["b"], params.get("ask", "square"))

    def solve(self, params: dict) -> dict:
        return _solution(self._built(params), LEN_UNIT)

    def _slips(self, params: dict) -> list[Slip]:
        t, a, b = params["template"], params["a"], params["b"]
        if t == "perimeter_side":
            per = 2 * (a + b)
            out: list[Slip] = [
                (per - a, "took AB away from the perimeter once only"),
                (Fraction(per, 2), "gave half the perimeter"),
                (per - 2 * a, "took away both lengths but did not halve"),
                (Fraction(per, 4), "took the rectangle to be a square"),
                (a, "gave AB"),
            ]
        elif t == "square_area" and b > 1:
            per = 2 * (a * b + a)
            out = [
                (4 * a * b, "added the perimeters of the squares"),
                (a * b + a, "added the length and the width only"),
                (per + a * (b - 1), "counted the lines between the squares too"),
                (4 * a, "gave the perimeter of one square"),
                (2 * a * b + a, "added only three sides"),
                (b * a * a, "gave the area of ABCD"),
                (2 * (a * a * b + a), f"took AB as {b} × {a * a} cm"),
            ]
        elif t == "square_area":
            out = [
                (a, "gave the length of one side"),
                (Fraction(a * a, 4), "divided the area by 4"),
                (2 * a, "added only two sides"),
                (a * a, "gave the area"),
                (Fraction(a * a, 2), "divided the area by 2"),
            ]
        elif t == "same_perimeter":
            out = [
                (4 * a - b, "took AB away from the perimeter once only"),
                (4 * a - 2 * b, "took away both lengths but did not halve"),
                (2 * a, "gave half the square's perimeter"),
                (a, "gave the side of the square"),
                (b, "gave AB"),
            ]
        elif params.get("ask") == "rectangle":
            s = isqrt(a * b)
            out = [
                (a + b, "added the length and the width only"),
                (4 * s, "gave the perimeter of the square"),
                (b, "gave BC"),
                (2 * a + b, "added only three sides"),
                (4 * a, "took ABCD to be a square of side AB"),
                (s * s, "gave the area"),
            ]
        else:
            s = isqrt(a * b)
            out = [
                (2 * (a + b), "gave the perimeter of the rectangle"),
                (Fraction(a * b, 4), "divided the area by 4"),
                (s, "gave the length of one side"),
                (a * b, "gave the area"),
                (2 * s, "added only two sides"),
                (a + b, "added the length and the width of the rectangle"),
            ]
        return _whole(out, self._built(params)["answer"])

    @spread_sides
    def distractors(self, params: dict, solution: dict) -> list[Slip]:
        """Wrong lengths (cm), best first."""
        return self._slips(params)

    def validate(self, params: dict, solution: dict) -> dict:
        t, a, b = params["template"], params["a"], params["b"]
        got = solution["answer"]["value"]
        verified = {
            "perimeter_side": 2 * (a + got) == 2 * (a + b),
            "square_area": got % (2 * (b + 1)) == 0 and (got // (2 * (b + 1))) ** 2 == a * a,
            "same_perimeter": 2 * (b + got) == 4 * a,
            "same_area": (
                got % 2 == 0 and (got // 2 - a) * a == a * b
                if params.get("ask") == "rectangle"
                else got % 4 == 0 and (got // 4) ** 2 == a * b
            ),
        }[t]
        checks = {
            "params_in_range": self._ok(params),
            "lengths_contract": params.get("lengths") == self._built(params)["lengths"],
            "answer_verified": verified,
        }
        return {"ok": all(checks.values()), "checks": checks}

    def diagram(self, params: dict, solution: dict) -> dict:
        return _figure(self._built(params))


register("triangle_area", TriangleAreaSolver())
register("shaded_area", ShadedAreaSolver())
register("rectangle_missing_side", RectangleMissingSideSolver())

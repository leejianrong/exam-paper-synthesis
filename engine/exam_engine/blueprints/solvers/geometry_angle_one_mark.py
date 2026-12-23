"""Solvers for two 1-mark angle blueprints for Booklet A and Booklet B (EXA-220).

One fact, one step, on a figure **drawn to scale** (so the invariant test measures each
marked angle off the drawing, as for ``geometry_angle_p6``):

* ``geometry_angle_right`` — ``right_angle``: ∠AOC is a right angle and ∠AOB is given, find
  ∠BOC; ``rectangle``: ABCD is a rectangle, E is on DC and ∠ABE is given, find ∠EBC. Both
  90° − the given angle: not a rule ``geometry_angle_easy`` uses (a straight line, angles at
  a point, a triangle).
* ``geometry_angle_quadrilateral`` — a parallelogram, a rhombus or a trapezium with ∠DAB
  given: find the angle next to it along a side (they add up to 180°: ∠ABC in a
  parallelogram or rhombus, ∠ADC in a trapezium with AB ∥ DC) or the opposite angle ∠BCD of
  a parallelogram or rhombus (equal).
"""

from __future__ import annotations

import math
import random
from fractions import Fraction

from ..base import spread_sides
from ..registry import register

_UNIT = "degrees"


def _dir(deg: float) -> tuple[float, float]:
    r = math.radians(deg)
    return math.cos(r), math.sin(r)


def _points(coords: dict[str, tuple[float, float]]) -> list[dict]:
    """Maths-frame coordinates (y up) -> figure points (y down), rounded."""
    return [
        {"id": pid, "x": round(x, 4) + 0.0, "y": round(-y, 4) + 0.0}
        for pid, (x, y) in coords.items()
    ]


def _segs(*pairs: str, ticks: bool = False) -> list[dict]:
    out = []
    for pair in pairs:
        a, b = pair.split("-")
        seg: dict = {"from": a, "to": b}
        if ticks:
            seg["ticks"] = 1
        out.append(seg)
    return out


def _mark(key: str, value: int, *, unknown: bool = False, right: bool = False) -> dict:
    fr, at, to = key.split("-")
    mark: dict = {"at": at, "from": fr, "to": to, "value_deg": value, "unknown": unknown}
    if right:
        mark["right"] = True
    return mark


def _figure(built: dict) -> dict:
    return {
        "type": "geometry_figure",
        "unit": _UNIT,
        "points": _points(built["coords"]),
        "segments": built["segments"],
        "angles": built["angles"],
        "labels": [{"at": pid, "text": pid} for pid in built["coords"]],
    }


def _given_map(angles: list[dict]) -> dict[str, int]:
    return {
        f"{a['from']}-{a['at']}-{a['to']}": a["value_deg"]
        for a in angles
        if not a["unknown"] and not a.get("right")
    }


def borrow_slips(whole: int, a: int) -> list[tuple[int | Fraction, str]]:
    """Slips in ``whole − a`` (90 or 180 less an angle) when the ones column borrows a ten:
    the borrowed ten not taken from the tens (10 too big), or taken twice (10 too small)."""
    if a % 10 == 0:
        return []
    ans = whole - a
    return [
        (ans + 10, f"forgot to take away the ten borrowed when working out {whole}° − {a}°"),
        (ans - 10, f"took away the borrowed ten twice when working out {whole}° − {a}°"),
    ]


def _angles_only(
    slips: list[tuple[int | Fraction, str]], ans: int
) -> list[tuple[int | Fraction, str]]:
    """Slips that read as an angle in the figure: between 0° and 180°, not the answer."""
    return [(v, why) for v, why in slips if 0 < v < 180 and v != ans]


def _solution(built: dict) -> dict:
    return {
        "answer": {"type": "integer", "value": built["answer"], "unit": _UNIT},
        "intermediates": {
            "question_text": built["text"],
            "step1": built["steps"][0],
            "step2": built["steps"][1],
        },
    }


# --------------------------------------------------------------------------- right angle


def _build_right_angle(a: int) -> dict:
    ans = 90 - a
    r = 6.0
    coords = {
        "O": (0.0, 0.0),
        "A": (r, 0.0),
        "B": (r * _dir(a)[0], r * _dir(a)[1]),
        "C": (0.0, r),
    }
    return {
        "coords": coords,
        "segments": _segs("O-A", "O-B", "O-C"),
        # no arc on ∠BOC: it would sit on the right-angle mark; the question names it
        "angles": [_mark("A-O-C", 90, right=True), _mark("A-O-B", a)],
        "answer": ans,
        "text": f"In the figure, ∠AOC is a right angle and ∠AOB = {a}°. Find ∠BOC.",
        "steps": [
            "∠AOC is a right angle, so ∠AOB + ∠BOC = 90°.",
            f"∠BOC = 90° − {a}° = {ans}°.",
        ],
    }


def _build_rectangle(a: int) -> dict:
    ans = 90 - a
    h = 6.0
    run = h / math.tan(math.radians(a))  # how far left of C the line BE meets DC
    w = max(9.0, run + 3.0)
    coords = {
        "A": (0.0, h),
        "B": (w, h),
        "C": (w, 0.0),
        "D": (0.0, 0.0),
        "E": (w - run, 0.0),
    }
    return {
        "coords": coords,
        "segments": _segs("A-B", "B-C", "C-E", "E-D", "D-A", "B-E"),
        # no arc on ∠EBC: beside ∠ABE's arc they read as one 90° arc; the question names it
        "angles": [_mark("A-B-E", a)],
        "answer": ans,
        "text": f"ABCD is a rectangle. E is a point on DC and ∠ABE = {a}°. Find ∠EBC.",
        "steps": [
            "∠ABC is a corner of the rectangle, so ∠ABE + ∠EBC = 90°.",
            f"∠EBC = 90° − {a}° = {ans}°.",
        ],
    }


_RIGHT_BUILDERS = {"right_angle": _build_right_angle, "rectangle": _build_rectangle}
# at 15-19° the right_angle figure's thin ∠AOB has no room for its label inside the angle
_RIGHT_RANGE = {"right_angle": (20, 75), "rectangle": (25, 70)}


class GeometryAngleRightSolver:
    """``template`` — right_angle or rectangle; ``a`` — the given angle (whole degrees);
    ``angles`` — the given-angle contract map the figure check reads."""

    def sample(self, schema: dict, rng: random.Random) -> dict:
        template = rng.choice(sorted(_RIGHT_BUILDERS))
        lo, hi = _RIGHT_RANGE[template]
        while True:
            a = rng.randint(lo, hi)
            if a != 45:  # the two angles would be equal: the drawing gives it away
                break
        built = _RIGHT_BUILDERS[template](a)
        return {"template": template, "a": a, "angles": _given_map(built["angles"])}

    def _built(self, params: dict) -> dict:
        return _RIGHT_BUILDERS[params["template"]](params["a"])

    def solve(self, params: dict) -> dict:
        return _solution(self._built(params))

    @spread_sides
    def distractors(self, params: dict, solution: dict) -> list[tuple[int | Fraction, str]]:
        a = params["a"]
        slips: list[tuple[int | Fraction, str]] = [
            (180 - a, "used angles on a straight line (180°) instead of a right angle"),
            (a, "gave the angle that is shown"),
            *borrow_slips(90, a),
            (90 + a, "added the angle to the right angle"),
            (2 * a, "doubled the angle that is shown"),
            (abs(2 * a - 90), "took the angle that is shown from it twice"),
        ]
        return _angles_only(slips, 90 - a)

    def validate(self, params: dict, solution: dict) -> dict:
        lo, hi = _RIGHT_RANGE[params["template"]]
        a, ans = params["a"], solution["answer"]["value"]
        built = self._built(params)
        checks = {
            "params_in_range": lo <= a <= hi and a != 45,
            "contract_map": params["angles"] == _given_map(built["angles"]),
            "answer_verified": a + ans == 90,
        }
        return {"ok": all(checks.values()), "checks": checks}

    def diagram(self, params: dict, solution: dict) -> dict:
        return _figure(self._built(params))


# --------------------------------------------------------------------------- quadrilateral

QUAD_SHAPES = ("parallelogram", "rhombus", "trapezium")
_NAMES = {"parallelogram": "a parallelogram", "rhombus": "a rhombus", "trapezium": "a trapezium"}


def _build_quadrilateral(shape: str, ask: str, a: int) -> dict:
    base = 9.0
    side = base if shape == "rhombus" else 6.0
    d = (side * _dir(a)[0], side * _dir(a)[1])
    # a trapezium's DC is parallel to AB and BC leans in, so no angle looks right
    c = (base - 2.0, d[1]) if shape == "trapezium" else (base + d[0], d[1])
    coords = {"A": (0.0, 0.0), "B": (base, 0.0), "C": c, "D": d}
    segs = _segs("A-B", "B-C", "C-D", "D-A", ticks=shape == "rhombus")
    given = _mark("B-A-D", a)
    if shape == "trapezium":
        ans, key = 180 - a, "A-D-C"
        fact = "ABCD is a trapezium with AB parallel to DC"
        steps = [
            "AB is parallel to DC, so the angles at A and D add up to 180°.",
            f"∠ADC = 180° − {a}° = {ans}°.",
        ]
    elif ask == "adjacent":
        ans, key = 180 - a, "A-B-C"
        fact = f"ABCD is {_NAMES[shape]}"
        steps = [
            f"In {_NAMES[shape]}, AD is parallel to BC, so ∠DAB + ∠ABC = 180°.",
            f"∠ABC = 180° − {a}° = {ans}°.",
        ]
    else:
        ans, key = a, "B-C-D"
        fact = f"ABCD is {_NAMES[shape]}"
        steps = [
            f"In {_NAMES[shape]}, opposite angles are equal.",
            f"∠BCD = ∠DAB = {a}°.",
        ]
    fr, at, to = key.split("-")
    asked = f"∠{fr}{at}{to}"
    return {
        "coords": coords,
        "segments": segs,
        "angles": [given, _mark(key, ans, unknown=True)],
        "answer": ans,
        "text": f"{fact}. ∠DAB = {a}°. Find {asked}.",
        "steps": steps,
    }


class GeometryAngleQuadrilateralSolver:
    """``shape`` — parallelogram, rhombus or trapezium; ``ask`` — ``adjacent`` (the angle next
    to ∠DAB: ∠ABC, or ∠ADC in a trapezium with AB ∥ DC) or ``opposite`` (∠BCD; not for a
    trapezium); ``a`` — ∠DAB, clearly acute or obtuse (acute when asking the opposite angle,
    so every wrong option can still read as an angle under 180°); ``angles`` — the given-angle
    contract map."""

    def sample(self, schema: dict, rng: random.Random) -> dict:
        shape = rng.choice(QUAD_SHAPES)
        ask = "adjacent" if shape == "trapezium" else rng.choice(("adjacent", "opposite"))
        while True:
            a = rng.randint(50, 130)
            # three different wrong answers that read as angles, so a multiple-choice copy
            # never needs a made-up option (a reflex 240° for an angle of a parallelogram)
            if self._a_ok(ask, a) and len({v for v, _ in self._slips(ask, a)}) >= 3:
                break
        built = _build_quadrilateral(shape, ask, a)
        return {"shape": shape, "ask": ask, "a": a, "angles": _given_map(built["angles"])}

    @staticmethod
    def _a_ok(ask: str, a: int) -> bool:
        return 50 <= a <= 130 and abs(a - 90) >= 12 and (ask == "adjacent" or a < 90)

    def _built(self, params: dict) -> dict:
        return _build_quadrilateral(params["shape"], params["ask"], params["a"])

    def solve(self, params: dict) -> dict:
        return _solution(self._built(params))

    @staticmethod
    def _slips(ask: str, a: int) -> list[tuple[int | Fraction, str]]:
        if ask == "opposite":
            return _angles_only(
                [
                    (180 - a, "took the opposite angles to add up to 180°"),
                    (abs(90 - a), "used a right angle"),
                    (90 + a, "added a right angle"),
                    (2 * a, "doubled the angle"),
                    (360 - 2 * a, "took the angle twice away from 360°"),
                    (180 - 2 * a, "took the angle twice away from 180°"),
                ],
                a,
            )
        return _angles_only(
            [
                (a, "took the two angles to be equal"),
                *borrow_slips(180, a),
                (abs(90 - a), "used a right angle instead of 180°"),
                (90 + a, "added a right angle to the angle given"),
                (2 * a, "doubled the angle given"),
                (360 - 2 * a, "took the angle twice away from 360°"),
                *([(Fraction(360 - a, 2), "halved 360° less the angle")] if a % 2 == 0 else []),
            ],
            180 - a,
        )

    @spread_sides
    def distractors(self, params: dict, solution: dict) -> list[tuple[int | Fraction, str]]:
        return self._slips(params["ask"], params["a"])

    def validate(self, params: dict, solution: dict) -> dict:
        shape, ask, a = params["shape"], params["ask"], params["a"]
        ans = solution["answer"]["value"]
        built = self._built(params)
        checks = {
            "params_in_range": self._a_ok(ask, a)
            and shape in QUAD_SHAPES
            and (ask == "adjacent" or shape != "trapezium"),
            "contract_map": params["angles"] == _given_map(built["angles"]),
            # the four angles of a quadrilateral add up to 360°, and these have two pairs
            "answer_verified": (2 * a + 2 * ans == 360) if ask == "adjacent" else ans == a,
        }
        return {"ok": all(checks.values()), "checks": checks}

    def diagram(self, params: dict, solution: dict) -> dict:
        return _figure(self._built(params))


register("geometry_angle_right", GeometryAngleRightSolver())
register("geometry_angle_quadrilateral", GeometryAngleQuadrilateralSolver())

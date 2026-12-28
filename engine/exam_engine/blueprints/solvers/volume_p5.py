"""Solvers for three P5 Volume blueprints (EXA-228, W3b). None is on a difficulty ladder.

* ``volume_cuboid_edge`` (medium, 2 marks) — a cuboid's volume and two of its edges: find the
  third ("A cuboid has a volume of 840 cm³. Its length is 12 cm and its width is 7 cm. Find
  its height."). The solid is drawn to scale with the unknown edge printed "?".
* ``volume_liquid`` (medium, 2 marks) — a rectangular tank filled to a height, or a fraction
  of it full: how many litres of water are in it (1 ℓ = 1000 cm³). Whole litres or one
  decimal place.
* ``volume_pour`` (hard, 3 marks) — all the water of a full container poured into an empty
  tank, or some litres poured into a tank that already holds water: the height of the water
  in the tank afterwards (Before / After panels, the asked level printed "?").

Exact by construction (ADR-0014): every length is a whole number of cm, volumes are whole
cm³ and the asked heights whole cm.
"""

from __future__ import annotations

import random
from fractions import Fraction

from ..base import Slip, each_side, spread_sides
from ..registry import register
from ._format import mixed_tex
from .decimals import dec
from .volume import cuboid_spec, tank_spec

EDGES = ("length", "width", "height")


def _litres(cm3: int) -> dict:
    """``cm3`` as an answer in litres: whole, else a decimal (1 dp by construction)."""
    v = Fraction(cm3, 1000)
    if v.denominator == 1:
        return {"type": "integer", "value": int(v), "unit": "l"}
    return {"type": "decimal", "value": float(dec(v)), "dp": None, "unit": "l"}


# --------------------------------------------------------------------------- missing edge


class VolumeCuboidEdgeSolver:
    """``unknown`` — the edge to find (length, width or height); ``length``, ``width``,
    ``height`` — the cuboid's edges in cm, all different."""

    def sample(self, schema: dict, rng: random.Random) -> dict:
        unknown = rng.choice(EDGES)
        for tries in range(1000):
            params: dict = {
                "unknown": unknown,
                "length": rng.randint(4, 25),
                "width": rng.randint(3, 20),
                "height": rng.randint(3, 20),
            }
            need = 2 if tries < 3 else 1
            if self._ok(params) and each_side(self._slips(params), params[unknown], need):
                return params
        raise AssertionError("unreachable: the 1-each-side space is wide")

    @staticmethod
    def _ok(params: dict) -> bool:
        l, w, h = (params[k] for k in EDGES)  # noqa: E741
        return (
            params["unknown"] in EDGES
            and 4 <= l <= 25
            and 3 <= w <= 20
            and 3 <= h <= 20
            and len({l, w, h}) == 3  # the "?" edge never equals a printed one
            and l * w * h <= 9999
        )

    @staticmethod
    def _known(params: dict) -> tuple[tuple[str, int], tuple[str, int]]:
        a, b = (k for k in EDGES if k != params["unknown"])
        return (a, params[a]), (b, params[b])

    def solve(self, params: dict) -> dict:
        (ka, a), (kb, b) = self._known(params)
        u = params["unknown"]
        vol = params["length"] * params["width"] * params["height"]
        ans = params[u]
        face = "base" if u == "height" else "face"
        return {
            "answer": {"type": "integer", "value": ans, "unit": "cm"},
            "intermediates": {
                "question_text": (
                    f"A cuboid has a volume of {vol} cm³. Its {ka} is {a} cm and its {kb} is "
                    f"{b} cm. Find its {u}."
                ),
                "step1": f"Area of the {face} = {a} cm × {b} cm = {a * b} cm².",
                "expr1": f"{a}*{b}",
                "step2": f"{u.capitalize()} = {vol} cm³ ÷ {a * b} cm² = {ans} cm.",
                "expr2": f"{vol}/{a * b}",
            },
        }

    def _slips(self, params: dict) -> list[Slip]:
        (ka, a), (kb, b) = self._known(params)
        vol = params["length"] * params["width"] * params["height"]
        out: list[Slip] = [
            (a * b, f"gave the area of the face, {a} cm × {b} cm"),
            (Fraction(vol, a + b), f"divided by {a} + {b} instead of {a} × {b}"),
            (vol // a, f"divided the volume by the {ka} only"),
            (a, f"gave the {ka}"),
            (b, f"gave the {kb}"),
            (vol - a * b, f"took {a} × {b} away from the volume instead of dividing"),
        ]
        return [(v, why) for v, why in out if Fraction(v).denominator == 1]

    @spread_sides
    def distractors(self, params: dict, solution: dict) -> list[Slip]:
        """Wrong edges (cm), best first."""
        return self._slips(params)

    def validate(self, params: dict, solution: dict) -> dict:
        (_, a), (_, b) = self._known(params)
        vol = params["length"] * params["width"] * params["height"]
        checks = {
            "params_in_range": self._ok(params),
            # multiplied back: the three edges make the volume the question states
            "answer_verified": a * b * solution["answer"]["value"] == vol,
        }
        return {"ok": all(checks.values()), "checks": checks}

    def diagram(self, params: dict, solution: dict) -> dict:
        spec = cuboid_spec(params["length"], params["width"], params["height"])
        spec["hidden_dims"] = [params["unknown"]]
        return spec


# --------------------------------------------------------------------------- litres in a tank

_SIDES = (20, 25, 30, 40, 50, 60, 80)
_DENS = (2, 3, 4, 5)


class VolumeLiquidSolver:
    """``form`` — ``depth`` (filled to a height) or ``fraction`` (that height as a fraction of
    the tank's, printed instead); ``length``, ``width``, ``height`` — the tank in cm;
    ``depth`` — the water's height in cm."""

    def sample(self, schema: dict, rng: random.Random) -> dict:
        form = rng.choice(["depth", "fraction"])
        for tries in range(10_000):
            length = rng.choice(_SIDES)
            height = 5 * rng.randint(4, 12)
            if form == "depth":
                depth = rng.randint(5, height - 5)
            else:
                den = rng.choice(_DENS)
                depth = height * rng.randint(1, den - 1) // den
            params = {
                "form": form,
                "length": length,
                "width": rng.choice([s for s in _SIDES if s <= length]),
                "height": height,
                "depth": depth,
            }
            litres = Fraction(self._cm3(params), 1000)
            if self._ok(params) and each_side(self._slips(params), litres, 2 if tries < 3 else 1):
                return params
        raise AssertionError("unreachable")

    @staticmethod
    def _cm3(params: dict) -> int:
        return params["length"] * params["width"] * params["depth"]

    def _ok(self, params: dict) -> bool:
        l, w, h, d = (params[k] for k in ("length", "width", "height", "depth"))  # noqa: E741
        f = Fraction(d, h)
        return (
            w <= l
            and 5 <= d <= h - 5
            and self._cm3(params) % 100 == 0  # whole litres or one decimal place
            and (params["form"] == "depth" or f.denominator in _DENS)
        )

    def solve(self, params: dict) -> dict:
        l, w, h, d = (params[k] for k in ("length", "width", "height", "depth"))  # noqa: E741
        cm3 = self._cm3(params)
        litres = dec(Fraction(cm3, 1000))
        head = f"A rectangular tank measures {l} cm by {w} cm by {h} cm. "
        if params["form"] == "depth":
            fill = f"It contains water to a height of {d} cm. "
            step1 = f"Volume of water = {l} cm × {w} cm × {d} cm = {cm3} cm³."
            expr1 = f"{l}*{w}*{d}"
        else:
            f = Fraction(d, h)
            fill = f"It is {mixed_tex(f)} filled with water. "
            step1 = f"Volume of water = {mixed_tex(f)} × {l} cm × {w} cm × {h} cm = {cm3} cm³."
            expr1 = f"{f.numerator}/{f.denominator}*{l}*{w}*{h}"
        return {
            "answer": _litres(cm3),
            "intermediates": {
                "question_text": head
                + fill
                + "How many litres of water are there in the tank? (1 ℓ = 1000 cm³)",
                "step1": step1,
                "expr1": expr1,
                "step2": f"1 ℓ = 1000 cm³, so {cm3} cm³ = ({cm3} ÷ 1000) ℓ = {litres} ℓ.",
                "expr2": f"{cm3}/1000",
            },
        }

    def _slips(self, params: dict) -> list[Slip]:
        l, w, h, d = (params[k] for k in ("length", "width", "height", "depth"))  # noqa: E741
        cm3 = self._cm3(params)
        out: list[Slip] = [
            (Fraction(l * w * h, 1000), "the capacity of the whole tank"),
            (Fraction(l * w * (h - d), 1000), "the water needed to fill the tank to the brim"),
            (Fraction(cm3, 100), "divided by 100 instead of 1000"),
            (Fraction(cm3, 10000), "divided by 10 000 instead of 1000"),
        ]
        if params["form"] == "fraction":
            f = Fraction(d, h)
            out.append((Fraction(l * w * h, 1000) / f, f"divided by {f} instead of multiplying"))
        out.append((Fraction(l * w, 1000), "left out the height of the water"))
        return out

    @spread_sides
    def distractors(self, params: dict, solution: dict) -> list[Slip]:
        """Wrong amounts of water (litres), best first."""
        return self._slips(params)

    def validate(self, params: dict, solution: dict) -> dict:
        got = Fraction(str(solution["answer"]["value"]))
        checks = {
            "params_in_range": self._ok(params),
            "answer_verified": got * 1000 == self._cm3(params),
        }
        return {"ok": all(checks.values()), "checks": checks}

    def diagram(self, params: dict, solution: dict) -> dict:
        l, w, h, d = (params[k] for k in ("length", "width", "height", "depth"))  # noqa: E741
        if params["form"] == "depth":
            return tank_spec(l, w, h, d)
        return {**cuboid_spec(l, w, h), "kind": "container"}  # the fraction is in the text


# --------------------------------------------------------------------------- new water level

_BASE_SIDES = (20, 25, 30, 40, 50, 60)
_SMALL_SIDES = (8, 10, 12, 15, 16, 20, 24, 25)


class VolumePourSolver:
    """``form`` — ``pour`` (container A, full, poured into empty tank B) or ``add`` (``litres``
    poured into a tank holding water to ``depth``); ``tank`` — tank [length, width, height]
    in cm; ``container`` — A's [length, width, height] in cm (pour), else []; ``depth`` — the
    water's height before (add), else 0; ``litres`` — litres poured in (add), else 0."""

    def sample(self, schema: dict, rng: random.Random) -> dict:
        form = rng.choice(["pour", "add"])
        for tries in range(10_000):
            tl = rng.choice(_BASE_SIDES)
            tank = [tl, rng.choice([s for s in _BASE_SIDES if s <= tl]), 5 * rng.randint(6, 12)]
            params: dict = {"form": form, "tank": tank, "container": [], "depth": 0, "litres": 0}
            if form == "pour":
                level = rng.randint(3, tank[2] - 5)
                vol = tank[0] * tank[1] * level
                a, b = rng.choice(_SMALL_SIDES), rng.choice(_SMALL_SIDES)
                if vol % (a * b):
                    continue
                params["container"] = sorted([a, b], reverse=True) + [vol // (a * b)]
            else:
                params["depth"] = rng.randint(5, tank[2] // 2)
                params["litres"] = rng.randint(2, 30)
            ans = self._level(params)
            if self._ok(params) and each_side(self._slips(params), ans, 2 if tries < 60 else 1):
                return params
        raise AssertionError("unreachable")

    @staticmethod
    def _level(params: dict) -> Fraction:
        tl, tw, _ = params["tank"]
        if params["form"] == "pour":
            a, b, c = params["container"]
            return Fraction(a * b * c, tl * tw)
        return params["depth"] + Fraction(1000 * params["litres"], tl * tw)

    def _ok(self, params: dict) -> bool:
        tl, tw, th = params["tank"]
        level = self._level(params)
        if params["form"] == "pour":
            a, b, c = params["container"]
            shape = len(params["container"]) == 3 and 5 <= c <= 40 and a * b < tl * tw
        else:
            shape = params["depth"] >= 5 and params["container"] == [] and params["litres"] > 0
        return shape and level.denominator == 1 and level <= th - 3 and tw <= tl

    def solve(self, params: dict) -> dict:
        tl, tw, th = params["tank"]
        ans = int(self._level(params))
        if params["form"] == "pour":
            a, b, c = params["container"]
            vol = a * b * c
            text = (
                f"Container A is a cuboid {a} cm long, {b} cm wide and {c} cm high. It is "
                "completely filled with water. All the water is then poured into an empty "
                f"rectangular tank B which is {tl} cm long, {tw} cm wide and {th} cm high. "
                "What is the height of the water in Tank B?"
            )
            steps = [
                (f"Volume of water = {a} cm × {b} cm × {c} cm = {vol} cm³.", f"{a}*{b}*{c}"),
                (f"Base area of Tank B = {tl} cm × {tw} cm = {tl * tw} cm².", f"{tl}*{tw}"),
                (
                    f"Height of the water = {vol} cm³ ÷ {tl * tw} cm² = {ans} cm.",
                    f"{vol}/{tl * tw}",
                ),
            ]
        else:
            d, n = params["depth"], params["litres"]
            rise = ans - d
            text = (
                f"A rectangular tank measures {tl} cm by {tw} cm by {th} cm. It contains water "
                f"to a height of {d} cm. {n} ℓ of water is poured into the tank. What is the new "
                "height of the water in the tank? (1 ℓ = 1000 cm³)"
            )
            steps = [
                (f"{n} ℓ = {n * 1000} cm³.", f"{n}*1000"),
                (
                    f"Rise in the water level = {n * 1000} cm³ ÷ ({tl} cm × {tw} cm) = {rise} cm.",
                    f"{n * 1000}/({tl}*{tw})",
                ),
                (f"New height of the water = {d} cm + {rise} cm = {ans} cm.", f"{d}+{rise}"),
            ]
        out = {"question_text": text}
        for i, (step, expr) in enumerate(steps, 1):
            out[f"step{i}"], out[f"expr{i}"] = step, expr
        return {"answer": {"type": "integer", "value": ans, "unit": "cm"}, "intermediates": out}

    def _slips(self, params: dict) -> list[Slip]:
        tl, tw, th = params["tank"]
        ans = self._level(params)
        if params["form"] == "pour":
            a, b, c = params["container"]
            out: list[Slip] = [
                (c, "took the water to be as high as it was in Container A"),
                (th - ans, "gave the height of the empty part of Tank B"),
                (Fraction(a * b * c, tl + tw), f"divided by {tl} + {tw} instead of {tl} × {tw}"),
                (Fraction(a * b * c, tl * th), f"divided by {tl} × {th}, not the base {tl} × {tw}"),
                (th, "gave the height of Tank B"),
                (ans + c, "added the height of the water in Container A"),
            ]
        else:
            d, n = params["depth"], params["litres"]
            rise = ans - d
            out = [
                (rise, "gave the rise in the water level, not the new height"),
                (th - ans, "gave the height of the empty part of the tank"),
                (d + n, f"added {n} to the height of the water"),
                (d + rise / 10, "took 1 ℓ as 100 cm³"),
                (d + 10 * rise, "took 1 ℓ as 10 000 cm³"),
                (d - rise, "took the rise away from the height of the water"),
            ]
        return [(v, why) for v, why in out if Fraction(v).denominator == 1]

    @spread_sides
    def distractors(self, params: dict, solution: dict) -> list[Slip]:
        """Wrong heights of the water (cm), best first."""
        return self._slips(params)

    def validate(self, params: dict, solution: dict) -> dict:
        tl, tw, _ = params["tank"]
        got = solution["answer"]["value"]
        if params["form"] == "pour":
            a, b, c = params["container"]
            same = tl * tw * got == a * b * c  # the same water, in the tank's base
        else:
            same = tl * tw * (got - params["depth"]) == 1000 * params["litres"]
        checks = {"params_in_range": self._ok(params), "answer_verified": same}
        return {"ok": all(checks.values()), "checks": checks}

    def diagram(self, params: dict, solution: dict) -> dict:
        tl, tw, th = params["tank"]
        after = {**tank_spec(tl, tw, th, solution["answer"]["value"])}
        after["fill"] = {**after["fill"], "show_height": False}
        if params["form"] == "pour":
            a, b, c = params["container"]
            panels = [
                # full: drawn closed, not with a water line that repeats its height
                {"title": "Container A (full of water)", "figure": cuboid_spec(a, b, c)},
                {"title": "Tank B", "figure": after},
            ]
        else:
            panels = [
                {"title": "Before", "figure": tank_spec(tl, tw, th, params["depth"])},
                {"title": "After", "figure": after},
            ]
        return {"type": "panels", "panels": panels}


register("volume_cuboid_edge", VolumeCuboidEdgeSolver())
register("volume_liquid", VolumeLiquidSolver())
register("volume_pour", VolumePourSolver())

"""Solvers for two 1-mark Booklet A number-line blueprints (EXA-196), drawn with the T3
``number_line`` figure.

* ``decimals_number_line``  — "What number does the arrow P point to on the number line
  below?": two labelled ticks (2.3 and 2.4, or 0 and 1, ...) and the small divisions between
  them, each worth 0.01, 0.02, 0.05, 0.1, 0.2 or 0.25. The answer is a decimal, so a
  multiple-choice copy is made the usual way (``mcq.to_mcq``) from the ``distractors`` hook.
* ``fractions_number_line`` — "Which letter on the number line below marks 1 3/4?": the whole
  numbers are labelled, four lettered arrows sit on unlabelled ticks. The options are the
  letters, so the blueprint asks multiple choice itself (multiple-choice slots only).

The figure is the question: the ticks, labels and arrows are drawn from the same parameters
``solve`` uses, and the invariant test reads every answer back off the drawn SVG.
Exact by construction (ADR-0014): decimal values are whole thousandths, fraction values are
``Fraction`` and every arrow sits on a tick.
"""

from __future__ import annotations

import random
from fractions import Fraction

from ..base import spread_sides
from ..registry import register
from .decimals import dec

LABELS = ("1", "2", "3", "4")
POINT_LETTERS = ("A", "B", "C", "D")

# (thousandths between the two labelled ticks, divisions between them): one small division is
# worth 0.01, 0.02, 0.05, 0.1, 0.2 or 0.25
DECIMAL_SCALES = ((100, 10), (100, 5), (500, 10), (1000, 10), (1000, 5), (1000, 4), (2000, 10))


def _thousandths(t: int) -> str:
    return dec(Fraction(t, 1000))


def _mixed_tex(v: Fraction) -> str:
    """``7/4`` -> ``\\(1\\frac{3}{4}\\)``; a proper fraction has no whole part."""
    whole, rest = divmod(v, 1)
    head = str(int(whole)) if whole else ""
    return rf"\({head}\frac{{{rest.numerator}}}{{{rest.denominator}}}\)"


def _mixed_text(v: Fraction) -> str:
    """``7/4`` -> ``1 3/4`` (plain text, for the working)."""
    whole, rest = divmod(v, 1)
    frac = f"{rest.numerator}/{rest.denominator}"
    return f"{int(whole)} {frac}" if whole else frac


def _divisions(n: int) -> str:
    return f"{n} division" if n == 1 else f"{n} divisions"


# ------------------------------------------------------------------ decimals


class DecimalsNumberLineSolver:
    """``start`` — the left labelled tick, in thousandths; ``span`` — thousandths between the
    two labelled ticks; ``divisions`` — small divisions between them; ``point`` — the tick the
    arrow P points to (1 .. divisions - 1)."""

    def sample(self, schema: dict, rng: random.Random) -> dict:
        while True:
            span, divisions = rng.choice(DECIMAL_SCALES)
            # the left label: a tenth (2.3 to 2.4), a half (1.5 to 2) or a whole number
            start = {100: 100 * rng.randint(0, 89), 500: 500 * rng.randint(0, 17)}.get(
                span, 1000 * rng.randint(0, 8)
            )
            params = {
                "start": start,
                "span": span,
                "divisions": divisions,
                "point": rng.randint(1, divisions - 1),
            }
            if self._ok(params):
                return params

    @staticmethod
    def _step(params: dict) -> int:
        return params["span"] // params["divisions"]

    def _value(self, params: dict, tick: int) -> int:
        return params["start"] + tick * self._step(params)

    def _ok(self, params: dict) -> bool:
        span, div, p = params["span"], params["divisions"], params["point"]
        answer = self._value(params, p)
        return (
            (span, div) in DECIMAL_SCALES
            and 0 < p < div
            and answer % 1000 != 0  # a decimal, not a whole number
            and params["start"] + span <= 10_000
        )

    def solve(self, params: dict) -> dict:
        div, p = params["divisions"], params["point"]
        lo, hi = params["start"], params["start"] + params["span"]
        step = self._step(params)
        answer = self._value(params, p)
        return {
            "answer": {
                "type": "decimal",
                "value": float(_thousandths(answer)),
                "dp": None,
                "unit": "",
            },
            "intermediates": {
                "step1": f"From {_thousandths(lo)} to {_thousandths(hi)} there are {div} equal "
                f"divisions. Each division is {_thousandths(hi - lo)} ÷ {div} = "
                f"{_thousandths(step)}.",
                "e1": f"{_thousandths(hi - lo)}/{div}",
                "step2": f"P is {_divisions(p)} after {_thousandths(lo)}: {_thousandths(lo)} + "
                f"{p} × {_thousandths(step)} = {_thousandths(answer)}.",
                "e2": f"{_thousandths(lo)}+{p}*{_thousandths(step)}",
            },
        }

    @spread_sides
    def distractors(self, params: dict, solution: dict) -> list[tuple[int | Fraction, str]]:
        """Number-line reading slips, best first, in thousandths turned into decimals."""
        p, start = params["point"], params["start"]
        step = self._step(params)
        end = start + params["span"]
        out = [
            (start + p * guess, f"took each division as {_thousandths(guess)}")
            for guess in (100, 10)  # each division read as 0.1 or 0.01
            if guess != step
        ]
        out += [
            (end - p * step, "counted the divisions from the right-hand end"),
            (start + (p + 1) * step, "counted one division too many"),
            (start + (p - 1) * step, "counted one division too few"),
            (start + (p + 2) * step, "counted two divisions too many"),
            (start + (p - 2) * step, "counted two divisions too few"),
            (start, "gave the labelled number before the arrow"),
            (end, "gave the labelled number after the arrow"),
        ]
        return [(Fraction(v, 1000), why) for v, why in out if v > 0]

    def validate(self, params: dict, solution: dict) -> dict:
        spec = self.diagram(params, solution)
        ans = Fraction(str(solution["answer"]["value"]))
        lo, hi = Fraction(params["start"], 1000), Fraction(params["start"] + params["span"], 1000)
        checks = {
            "params_in_range": self._ok(params),
            "arrow_at_the_answer": Fraction(str(spec["marked_points"][0]["at"])) == ans,
            # the arrow's share of the way between the labelled ticks
            "answer_verified": (ans - lo) * params["divisions"] == (hi - lo) * params["point"],
        }
        return {"ok": all(checks.values()), "checks": checks}

    def diagram(self, params: dict, solution: dict) -> dict:
        div = params["divisions"]
        at = Fraction(self._value(params, params["point"]), 1000)
        return {
            "type": "number_line",
            "start": float(Fraction(params["start"], 1000)),
            "end": float(Fraction(params["start"] + params["span"], 1000)),
            "divisions": div,
            "label_style": "decimal",
            "labelled": [0, div],
            "marked_points": [{"at": float(at), "label": "P"}],
        }


# ------------------------------------------------------------------ fractions

FRACTION_DIVISIONS = (4, 5, 6, 8, 10, 12)


class FractionsNumberLineSolver:
    """``start`` — the whole number at the left end; ``units`` — whole numbers the line covers
    (1 or 2); ``per`` — divisions in each whole; ``target`` — the tick of the asked number
    (not a whole number)."""

    def sample(self, schema: dict, rng: random.Random) -> dict:
        while True:
            units = rng.choice([1, 2])
            per = rng.choice(FRACTION_DIVISIONS if units == 1 else FRACTION_DIVISIONS[:-1])
            params = {
                "start": rng.randint(0, 4),
                "units": units,
                "per": per,
                "target": rng.randint(1, units * per - 1),
            }
            if self._ok(params):
                return params

    def _value(self, params: dict, tick: int) -> Fraction:
        return params["start"] + Fraction(tick, params["per"])

    def points(self, params: dict) -> list[tuple[int, str]]:
        """The asked tick, then the wrong ticks with their reasons, best first: unlabelled
        ticks only, each once."""
        per, t, units = params["per"], params["target"], params["units"]
        asked = self._value(params, t)
        whole_tick = (int(asked) - params["start"]) * per  # the whole number before it
        rest = asked - int(asked)
        out = [
            (
                whole_tick + rest.numerator,
                f"counted {_divisions(rest.numerator)}, the numerator",
            ),
            (whole_tick + per - t % per, "counted the divisions from the next whole number"),
            (t + per, "used the wrong whole number"),
            (t - per, "used the wrong whole number"),
            (t + 1, "one division too far"),
            (t - 1, "one division short"),
            (t + 2, "two divisions too far"),
            (t - 2, "two divisions short"),
        ]
        kept = [(t, "")]
        for tick, why in out:
            if 0 < tick < units * per and tick % per and all(tick != k for k, _ in kept):
                kept.append((tick, why))
        return kept

    def _chosen(self, params: dict) -> list[tuple[int, str]]:
        return self.points(params)[:4]

    def _ok(self, params: dict) -> bool:
        per, units, t = params["per"], params["units"], params["target"]
        return (
            per in FRACTION_DIVISIONS
            and units in (1, 2)
            and units * per <= 24
            and 0 < t < units * per
            and t % per != 0
            and len(self._chosen(params)) == 4
        )

    def solve(self, params: dict) -> dict:
        per, t = params["per"], params["target"]
        chosen = self._chosen(params)
        ticks = sorted(k for k, _ in chosen)
        letter = {k: POINT_LETTERS[i] for i, k in enumerate(ticks)}
        options = [{"label": lab, "text": x} for lab, x in zip(LABELS, POINT_LETTERS, strict=True)]
        correct = LABELS[ticks.index(t)]
        asked = self._value(params, t)
        rest = asked - int(asked)
        whole = int(asked)
        k = per // rest.denominator
        to_ticks = (
            f"{rest.numerator}/{rest.denominator} = {rest.numerator * k}/{per}, so "
            if k != 1
            else ""
        )
        others = "; ".join(
            f"{letter[tick]} {why}" for tick, why in sorted(chosen[1:], key=lambda c: c[0])
        )
        return {
            "answer": {"type": "choice", "options": options, "correct": correct},
            "intermediates": {
                "asked_tex": _mixed_tex(asked),
                "step1": f"Each whole is cut into {per} equal divisions, so each division is "
                f"1/{per}.",
                "step2": f"{to_ticks}{_mixed_text(asked)} is "
                f"{_divisions(rest.numerator * k)} after {whole}. "
                f"That is {letter[t]}, option ({correct}).",
                "step3": f"The others: {others}.",
            },
        }

    def validate(self, params: dict, solution: dict) -> dict:
        answer = solution["answer"]
        right = next(o["text"] for o in answer["options"] if o["label"] == answer["correct"])
        spec = self.diagram(params, solution)
        at = {p["label"]: Fraction(str(p["at"])) for p in spec["marked_points"]}
        step = Fraction(1, params["per"])
        checks = {
            "params_in_range": self._ok(params),
            "letters_left_to_right": sorted(at, key=lambda k: at[k]) == list(POINT_LETTERS),
            # the lettered arrow nearest the asked number is within float noise of it
            "answer_verified": abs(at[right] - self._value(params, params["target"])) < step / 100,
        }
        return {"ok": all(checks.values()), "checks": checks}

    def diagram(self, params: dict, solution: dict) -> dict:
        per, units = params["per"], params["units"]
        ticks = sorted(k for k, _ in self._chosen(params))
        return {
            "type": "number_line",
            "start": params["start"],
            "end": params["start"] + units,
            "divisions": per * units,
            "label_style": "fraction",
            "labelled": [per * i for i in range(units + 1)],
            "marked_points": [
                {"at": float(self._value(params, k)), "label": POINT_LETTERS[i]}
                for i, k in enumerate(ticks)
            ],
        }


register("decimals_number_line", DecimalsNumberLineSolver())
register("fractions_number_line", FractionsNumberLineSolver())

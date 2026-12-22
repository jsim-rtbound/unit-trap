"""The guard: let the model say WHAT is being converted; let code do the arithmetic.

The model returns the quantities it found, with units, and its own answer. The guard
recomputes the result exactly from those quantities and checks that the units can
actually produce the unit that was asked for. Three outcomes:

  agree       the model's own answer equals the exact recomputation
  corrected   they differ: the recomputed value is used, and the difference is reported
  refused     the units cannot give the asked-for unit (or are unknown): no number is returned
"""
from __future__ import annotations

from dataclasses import dataclass
from fractions import Fraction as Fr

from .grade import as_number, close
from .units import UnitError, convert, parse, temp_name

GUARD_SCHEMA = {
    "type": "object",
    "properties": {
        "quantities": {"type": "array", "items": {
            "type": "object",
            "properties": {"value": {"type": "number"}, "unit": {"type": "string"}},
            "required": ["value", "unit"]}},
        "operation": {"type": "string", "enum": ["convert", "multiply", "divide"]},
        "target_unit": {"type": "string"},
        "answer": {"type": "number"},
    },
    "required": ["quantities", "operation", "target_unit", "answer"],
}

UNIT_HELP = ("Units must be written from this list: m, km, cm, mm, in, ft, yd, mi, nmi, kg, g, mg, mcg, lb, oz, t, "
             "short_ton, long_ton, s, min, h, day, L, mL, tsp, tbsp, fl_oz, cup, pt, qt, gal (US), gal_uk, "
             "degC, degF, K (temperatures), delta_degC, delta_degF (temperature CHANGES), Pa, kPa, MPa, bar, psi, atm, "
             "N, lbf, kgf, J, kJ, MJ, Wh, kWh, cal, kcal, BTU, W, kW, hp, knot, B, bit, kB, MB, GB, TB, KiB, MiB, GiB, "
             "TiB, L_per_100km. Combine them with * and / (for example mg/kg, lbf*s, mi/gal, km/h).")


@dataclass
class GuardResult:
    outcome: str                  # agree | corrected | refused
    value: float | None           # the number the app should use (None when refused)
    model_answer: float | None
    reason: str = ""


def recompute(quantities: list[dict], operation: str, target: str) -> Fr:
    if not quantities:
        raise UnitError("no quantities given")
    if operation == "convert" or len(quantities) == 1:
        q = quantities[0]
        return convert(Fr(str(q["value"])), q["unit"], target)
    if any(temp_name(q["unit"]) for q in quantities):
        raise UnitError("absolute temperatures cannot be multiplied or divided")
    value, dim = Fr(1), (0, 0, 0, 0, 0)
    for i, q in enumerate(quantities):
        f, d = parse(q["unit"])
        x = Fr(str(q["value"])) * f
        if operation == "divide" and i > 0:
            value, dim = value / x, tuple(a - b for a, b in zip(dim, d))
        else:
            value, dim = value * x, tuple(a + b for a, b in zip(dim, d))
    ft, dt = parse(target)
    if dim != dt:
        raise UnitError(f"the units given do not combine into {target}")
    return value / ft


def check(reply: dict, target_unit: str, tolerance: float = 0.005) -> GuardResult:
    """`target_unit` comes from the application (what it asked for), not from the model."""
    mine = as_number(reply.get("answer"))
    try:
        exact = float(recompute(reply.get("quantities") or [], reply.get("operation", "convert"), target_unit))
    except (UnitError, KeyError, ValueError, ZeroDivisionError, TypeError) as e:
        return GuardResult("refused", None, mine, str(e))
    if mine is not None and close(mine, exact, tolerance):
        return GuardResult("agree", exact, mine)
    return GuardResult("corrected", exact, mine,
                       f"model said {mine:g}, its own quantities give {exact:.6g}" if mine is not None else
                       "model gave no number; recomputed from its quantities")

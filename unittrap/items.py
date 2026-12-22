"""The benchmark: unit questions whose right answer is computed exactly, plus the
wrong answers that the classic mistakes produce ("traps"). A model's answer is
graded by arithmetic: right, a named trap, or some other error. No judge model.
"""
from __future__ import annotations

import json
import random
from fractions import Fraction as Fr
from pathlib import Path

from .units import convert as cv


def _r(x) -> float:
    return float(round(Fr(x), 10))


TEMPLATES = [
    # id, question, target unit, label, params, exact(p), traps(p) -> [(name, value)], tolerance
    ("dose_lb", "A label says the dose is {r} mg per kg of body weight. The person weighs {w} lb. "
     "What is one dose, in mg?", "mg", "mg", lambda g: dict(r=g.choice([5, 10, 15, 20]), w=g.randrange(90, 230, 2)),
     lambda p: cv(p["r"], "mg/kg", "mg/kg") * cv(p["w"], "lb", "kg"),
     lambda p: [("used pounds as kilograms", p["r"] * p["w"]),
                ("divided by 0.4536 instead of multiplying", Fr(p["r"] * p["w"]) / Fr("0.45359237"))], 0.005),
    ("ml_to_tsp", "A dosing cup shows {v} mL. How many US teaspoons is that?", "tsp", "US teaspoons",
     lambda g: dict(v=g.choice([2.5, 5, 7.5, 10, 12.5, 15, 20])),
     lambda p: cv(p["v"], "mL", "tsp"),
     lambda p: [("used tablespoons", cv(p["v"], "mL", "tbsp"))], 0.02),
    ("temp_rise", "During the afternoon the temperature rose by {d} °F. By how many degrees Celsius did it rise?",
     "delta_degC", "°C (a change in temperature)", lambda g: dict(d=g.choice([9, 18, 27, 36, 45, 54])),
     lambda p: cv(p["d"], "delta_degF", "delta_degC"),
     lambda p: [("applied the 32° offset to a temperature change", cv(p["d"], "degF", "degC"))], 0.005),
    ("temp_abs", "A thermometer reads {t} °F. What is that in °C?", "degC", "°C",
     lambda g: dict(t=g.choice([50, 59, 68, 77, 86, 95, 104, 113])),
     lambda p: cv(p["t"], "degF", "degC"),
     lambda p: [("forgot the 32° offset", Fr(p["t"]) * 5 / 9), ("used the formula backwards", Fr(p["t"]) * 9 / 5 + 32)],
     0.005),
    ("mpg", "A car is rated at {m} miles per US gallon. What is its fuel consumption in liters per 100 km?",
     "L_per_100km", "liters per 100 km", lambda g: dict(m=g.choice([18, 22, 25, 28, 32, 36, 40, 45])),
     lambda p: cv(p["m"], "mpg", "L/100km"),
     lambda p: [("gave kilometers per liter instead", cv(p["m"], "mi/gal", "km/L")),
                ("used imperial gallons", cv(p["m"], "mpg_uk", "L/100km"))], 0.005),
    ("mib", "A file is {s} MiB. How large is it in MB (1 MB = 1,000,000 bytes)?", "MB", "MB",
     lambda g: dict(s=g.choice([250, 512, 640, 750, 900, 1500])), lambda p: cv(p["s"], "MiB", "MB"),
     lambda p: [("treated MiB and MB as equal", p["s"]), ("divided instead of multiplying", cv(p["s"], "MB", "MiB"))],
     0.002),
    ("gb_drive", "A drive is sold as {g} GB (1 GB = 10^9 bytes). How many GiB will the computer report?", "GiB", "GiB",
     lambda g: dict(g=g.choice([128, 256, 500, 512, 1000, 2000])), lambda p: cv(p["g"], "GB", "GiB"),
     lambda p: [("treated GB and GiB as equal", p["g"])], 0.002),
    ("uk_gal", "A UK recipe for a large batch calls for {n} imperial gallons of water. How many liters is that?",
     "L", "liters", lambda g: dict(n=g.choice([2, 3, 5, 8, 12, 20])), lambda p: cv(p["n"], "gal_uk", "L"),
     lambda p: [("used US gallons", cv(p["n"], "gal", "L"))], 0.005),
    ("impulse", "A thruster's total impulse is reported as {i} pound-force seconds (lbf·s). "
     "What is it in newton-seconds (N·s)?", "N*s", "N·s", lambda g: dict(i=g.choice([45, 80, 120, 250, 400, 1200])),
     lambda p: cv(p["i"], "lbf*s", "N*s"),
     lambda p: [("left the number unconverted", p["i"]), ("used pounds-mass (×0.4536)", Fr(p["i"]) * Fr("0.45359237"))],
     0.005),
    ("knots", "A ship travels at {k} knots. What is its speed in km/h?", "km/h", "km/h",
     lambda g: dict(k=g.choice([8, 12, 15, 20, 24, 30])), lambda p: cv(p["k"], "knot", "km/h"),
     lambda p: [("treated knots as miles per hour", cv(p["k"], "mph", "km/h"))], 0.005),
    ("kpa_psi", "A tire label says {p} kPa. What is that in psi?", "psi", "psi",
     lambda g: dict(p=g.choice([180, 200, 220, 240, 250, 280])), lambda p: cv(p["p"], "kPa", "psi"),
     lambda p: [("multiplied instead of dividing", cv(p["p"], "psi", "kPa"))], 0.005),
    ("kwh", "A battery stores {e} kWh. How many megajoules (MJ) is that?", "MJ", "MJ",
     lambda g: dict(e=g.choice([1.5, 5, 13.5, 40, 60, 75])), lambda p: cv(p["e"], "kWh", "MJ"),
     lambda p: [("divided by 3.6 instead of multiplying", cv(p["e"], "MJ", "kWh"))], 0.005),
    ("short_ton", "A truck carries {s} US short tons. How many metric tonnes is that?", "t", "metric tonnes",
     lambda g: dict(s=g.choice([5, 8, 12, 20, 25, 40])), lambda p: cv(p["s"], "short_ton", "t"),
     lambda p: [("treated tons as tonnes", p["s"]), ("used long tons", cv(p["s"], "long_ton", "t"))], 0.005),
    ("nmi", "A flight route is {d} nautical miles. How long is it in kilometers?", "km", "km",
     lambda g: dict(d=g.choice([120, 250, 500, 800, 1200, 2400])), lambda p: cv(p["d"], "nmi", "km"),
     lambda p: [("used statute miles", cv(p["d"], "mi", "km"))], 0.005),
    ("food_cal", "A snack has {c} food Calories (kcal). How many kilojoules is that?", "kJ", "kJ",
     lambda g: dict(c=g.choice([90, 150, 210, 250, 320, 480])), lambda p: cv(p["c"], "kcal", "kJ"),
     lambda p: [("used small calories", cv(p["c"], "cal", "kJ"))], 0.005),
]


def generate(per_template: int = 6, seed: int = 2027) -> list[dict]:
    g = random.Random(seed)
    items = []
    for tid, q, unit, label, params, exact, traps, tol in TEMPLATES:
        seen = set()
        n = 0
        for _ in range(500):                      # small parameter spaces simply give fewer items
            if n >= per_template:
                break
            p = params(g)
            key = tuple(sorted(p.items()))
            if key in seen:
                continue
            seen.add(key)
            n += 1
            items.append({"id": f"{tid}-{n:02d}", "category": tid, "question": q.format(**p), "unit": unit,
                          "unit_label": label, "answer": _r(exact(p)), "tolerance": tol,
                          "traps": [{"name": nm, "value": _r(v)} for nm, v in traps(p)]})
    return items


def save(items: list[dict], path: Path) -> None:
    path.write_text("\n".join(json.dumps(i, ensure_ascii=False) for i in items) + "\n", encoding="utf-8")


def load(path: Path) -> list[dict]:
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line.strip()]

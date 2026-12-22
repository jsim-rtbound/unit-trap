"""Exact unit arithmetic (fractions, no floats) with dimension checking.

Dimensions are vectors over (length, mass, time, temperature, data). Every factor
is the exact legal definition, e.g. 1 lb = 0.45359237 kg, 1 in = 0.0254 m,
1 US gal = 3.785411784 L, so answers are exact before rounding.
"""
from __future__ import annotations

import re
from fractions import Fraction as F

L, M, T, K, B = (1, 0, 0, 0, 0), (0, 1, 0, 0, 0), (0, 0, 1, 0, 0), (0, 0, 0, 1, 0), (0, 0, 0, 0, 1)
ONE = (0, 0, 0, 0, 0)


class UnitError(ValueError):
    pass


def _d(*parts):
    out = [0] * 5
    for vec, power in parts:
        for i, v in enumerate(vec):
            out[i] += v * power
    return tuple(out)


G0 = F("9.80665")
LB = F("0.45359237")
IN = F("0.0254")
LBF = LB * G0
GAL = F("3.785411784") / 1000

# name -> (factor to SI, dimension)
UNITS: dict[str, tuple[F, tuple]] = {
    "m": (F(1), L), "km": (F(1000), L), "cm": (F(1, 100), L), "mm": (F(1, 1000), L),
    "in": (IN, L), "ft": (IN * 12, L), "yd": (IN * 36, L), "mi": (IN * 63360, L), "nmi": (F(1852), L),
    "kg": (F(1), M), "g": (F(1, 1000), M), "mg": (F(1, 10**6), M), "mcg": (F(1, 10**9), M),
    "lb": (LB, M), "oz": (LB / 16, M), "t": (F(1000), M), "short_ton": (LB * 2000, M),
    "long_ton": (LB * 2240, M),
    "s": (F(1), T), "min": (F(60), T), "h": (F(3600), T), "day": (F(86400), T),
    "m3": (F(1), _d((L, 3))), "L": (F(1, 1000), _d((L, 3))), "mL": (F(1, 10**6), _d((L, 3))),
    "tsp": (GAL / 768, _d((L, 3))), "tbsp": (GAL / 256, _d((L, 3))), "fl_oz": (GAL / 128, _d((L, 3))),
    "cup": (GAL / 16, _d((L, 3))), "pt": (GAL / 8, _d((L, 3))), "qt": (GAL / 4, _d((L, 3))),
    "gal": (GAL, _d((L, 3))), "gal_uk": (F("4.54609") / 1000, _d((L, 3))),
    "delta_K": (F(1), K), "delta_degC": (F(1), K), "delta_degF": (F(5, 9), K),
    "Pa": (F(1), _d((M, 1), (L, -1), (T, -2))), "kPa": (F(1000), _d((M, 1), (L, -1), (T, -2))),
    "MPa": (F(10**6), _d((M, 1), (L, -1), (T, -2))), "bar": (F(10**5), _d((M, 1), (L, -1), (T, -2))),
    "psi": (LBF / IN**2, _d((M, 1), (L, -1), (T, -2))), "atm": (F(101325), _d((M, 1), (L, -1), (T, -2))),
    "N": (F(1), _d((M, 1), (L, 1), (T, -2))), "lbf": (LBF, _d((M, 1), (L, 1), (T, -2))),
    "kgf": (G0, _d((M, 1), (L, 1), (T, -2))),
    "J": (F(1), _d((M, 1), (L, 2), (T, -2))), "kJ": (F(1000), _d((M, 1), (L, 2), (T, -2))),
    "MJ": (F(10**6), _d((M, 1), (L, 2), (T, -2))), "Wh": (F(3600), _d((M, 1), (L, 2), (T, -2))),
    "kWh": (F(3_600_000), _d((M, 1), (L, 2), (T, -2))), "cal": (F("4.184"), _d((M, 1), (L, 2), (T, -2))),
    "kcal": (F(4184), _d((M, 1), (L, 2), (T, -2))), "BTU": (F("1055.05585262"), _d((M, 1), (L, 2), (T, -2))),
    "W": (F(1), _d((M, 1), (L, 2), (T, -3))), "kW": (F(1000), _d((M, 1), (L, 2), (T, -3))),
    "hp": (LBF * IN * 12 * 550, _d((M, 1), (L, 2), (T, -3))),
    "knot": (F(1852, 3600), _d((L, 1), (T, -1))),
    "B": (F(1), B), "bit": (F(1, 8), B), "kB": (F(1000), B), "MB": (F(10**6), B), "GB": (F(10**9), B),
    "TB": (F(10**12), B), "KiB": (F(1024), B), "MiB": (F(1024**2), B), "GiB": (F(1024**3), B),
    "TiB": (F(1024**4), B),
    "L_per_100km": (F(1, 1000) / 100_000, _d((L, 2))),
    "pct": (F(1, 100), ONE),
}
ABSOLUTE_TEMPS = {"K": (F(1), F(0)), "degC": (F(1), F("273.15")), "degF": (F(5, 9), F("459.67"))}

ALIASES = {
    "l": "L", "liter": "L", "liters": "L", "litre": "L", "litres": "L", "ml": "mL", "cc": "mL",
    "meter": "m", "meters": "m", "kilometer": "km", "kilometers": "km", "inch": "in", "inches": "in",
    "foot": "ft", "feet": "ft", "mile": "mi", "miles": "mi", "nautical_mile": "nmi", "nm": "nmi",
    "lbs": "lb", "pound": "lb", "pounds": "lb", "ounce": "oz", "ounces": "oz", "tonne": "t", "tonnes": "t",
    "metric_ton": "t", "ton_us": "short_ton", "us_ton": "short_ton", "ug": "mcg", "µg": "mcg",
    "sec": "s", "second": "s", "seconds": "s", "hr": "h", "hour": "h", "hours": "h", "minute": "min",
    "teaspoon": "tsp", "teaspoons": "tsp", "tablespoon": "tbsp", "tablespoons": "tbsp", "floz": "fl_oz",
    "gallon": "gal", "gallons": "gal", "us_gal": "gal", "imperial_gallon": "gal_uk", "uk_gal": "gal_uk",
    "°c": "degC", "c": "degC", "celsius": "degC", "°f": "degF", "f": "degF", "fahrenheit": "degF",
    "kelvin": "K", "δ°c": "delta_degC", "δ°f": "delta_degF", "delta_c": "delta_degC", "delta_f": "delta_degF",
    "kilocalorie": "kcal", "calorie_food": "kcal", "cal_food": "kcal", "btu": "BTU", "kwh": "kWh",
    "knots": "knot", "kn": "knot", "kt": "knot", "kts": "knot",
    "mph": "mi/h", "kph": "km/h", "kmh": "km/h", "mpg": "mi/gal", "mpg_us": "mi/gal", "mpg_uk": "mi/gal_uk",
    "l/100km": "L_per_100km", "l/100 km": "L_per_100km", "%": "pct", "percent": "pct",
    "kb": "kB", "mb": "MB", "gb": "GB", "tb": "TB", "kib": "KiB", "mib": "MiB", "gib": "GiB",
    "byte": "B", "bytes": "B", "bits": "bit", "n·s": "N*s", "lbf·s": "lbf*s",
}


def _token(tok: str) -> tuple[F, tuple]:
    m = re.fullmatch(r"(.+?)(?:\^(-?\d+))?", tok)
    name, power = m.group(1), int(m.group(2) or 1)
    if name not in UNITS:
        name = ALIASES.get(name.lower(), name)
    if name not in UNITS:
        raise UnitError(f"unknown unit '{tok}'")
    f, dim = UNITS[name]
    return f ** power, tuple(v * power for v in dim)


def parse(unit: str) -> tuple[F, tuple]:
    """'mg/kg' -> (1e-6, mass^0); 'lbf*s' -> (4.448..., M L T^-1). Absolute temperatures are rejected here."""
    u = (unit or "").strip().replace("·", "*").replace("×", "*").replace("²", "^2").replace("³", "^3")
    u = re.sub(r"\s*\*\s*", "*", re.sub(r"\s*/\s*", "/", u))
    low = u.lower()
    if low in ALIASES and ("/" in ALIASES[low] or "*" in ALIASES[low]):
        u = ALIASES[low]
    elif low in ALIASES:
        u = ALIASES[low]
    if u in ABSOLUTE_TEMPS:
        raise UnitError(f"'{unit}' is an absolute temperature; it can only be converted, not multiplied")
    u = u.replace(" ", "_")
    factor, dim = F(1), ONE
    for i, part in enumerate(u.split("/")):
        for tok in filter(None, part.split("*")):
            f, d = _token(tok)
            if i == 0:
                factor, dim = factor * f, _d((dim, 1), (d, 1))
            else:
                factor, dim = factor / f, _d((dim, 1), (d, -1))
    return factor, dim


def temp_name(unit: str) -> str | None:
    u = (unit or "").strip()
    u = ALIASES.get(u.lower(), u) if u not in ABSOLUTE_TEMPS else u
    return u if u in ABSOLUTE_TEMPS else None


def convert(value, from_unit: str, to_unit: str) -> F:
    """Exact conversion. Handles absolute temperatures and reciprocal units (mpg <-> L/100 km)."""
    v = F(str(value)) if not isinstance(value, F) else value
    a, b = temp_name(from_unit), temp_name(to_unit)
    if a or b:
        if not (a and b):
            raise UnitError(f"cannot convert {from_unit} to {to_unit}")
        fa, oa = ABSOLUTE_TEMPS[a]
        fb, ob = ABSOLUTE_TEMPS[b]
        kelvin = (v + oa) * fa if a != "degC" else v + oa
        return kelvin / fb - ob if b != "degC" else kelvin - ob
    fa, da = parse(from_unit)
    fb, db = parse(to_unit)
    if da == db:
        return v * fa / fb
    if da == tuple(-x for x in db):
        if v == 0:
            raise UnitError("cannot invert zero")
        return 1 / (v * fa) / fb
    raise UnitError(f"{from_unit} and {to_unit} measure different things")

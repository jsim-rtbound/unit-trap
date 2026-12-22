"""Grade an answer by arithmetic: right, a named trap, unparseable, or another error."""
from __future__ import annotations

import re


def as_number(x) -> float | None:
    if isinstance(x, bool):
        return None
    if isinstance(x, (int, float)):
        return float(x)
    if isinstance(x, str):
        m = re.search(r"-?\d[\d,]*(?:\.\d+)?(?:[eE]-?\d+)?", x.replace(" ", ""))
        if m:
            try:
                return float(m.group(0).replace(",", ""))
            except ValueError:
                return None
    return None


def close(a: float, b: float, tol: float) -> bool:
    return abs(a - b) <= tol * max(abs(b), 1e-9)


def grade(item: dict, answer) -> dict:
    v = as_number(answer)
    if v is None:
        return {"verdict": "no_answer", "trap": None, "value": None}
    if close(v, item["answer"], item["tolerance"]):
        return {"verdict": "right", "trap": None, "value": v}
    for t in item["traps"]:
        if close(v, t["value"], item["tolerance"]):
            return {"verdict": "trap", "trap": t["name"], "value": v}
    return {"verdict": "other", "trap": None, "value": v}

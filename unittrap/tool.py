"""Tool mode: give the model an exact unit converter it may call (OpenAI-style function calling).

Guarded mode makes the model state its quantities and lets code recompute them. Tool mode asks
the question agent builders ask: if the model *has* a calculator, does it use it, and does it
feed it the right units? A converter cannot help when it is asked to convert the wrong thing:
"teaspoons" passed as "tbsp" comes back exact, and exactly wrong. Tool mode is multi-turn, so it
runs live only (not in a Batch job).
"""
from __future__ import annotations

import json
import re

from .guard import UNIT_HELP
from .tf import content_json
from .units import UnitError, convert

TOOL = {"type": "function", "function": {
    "name": "convert_units",
    "description": "Convert an amount from one unit to another, exactly. " + UNIT_HELP,
    "parameters": {"type": "object", "properties": {
        "value": {"type": "number"}, "from_unit": {"type": "string"}, "to_unit": {"type": "string"}},
        "required": ["value", "from_unit", "to_unit"]}}}

TOOL_SYSTEM = ("Solve the unit question. You may call convert_units for any conversion. When you are done, "
               "reply with JSON only: {{\"answer\": <number>}}, the number in {label}.")


def handle(args: dict) -> dict:
    """Run one convert_units call. Errors go back to the model as data, never as an exception."""
    try:
        value = convert(args["value"], str(args["from_unit"]), str(args["to_unit"]))
        return {"value": float(value), "unit": args["to_unit"]}
    except (KeyError, TypeError, ValueError, ZeroDivisionError, UnitError) as e:
        return {"error": str(e) or e.__class__.__name__}


def _answer(text: str | None) -> float | None:
    try:
        return float(content_json(text or "")["answer"])
    except (KeyError, TypeError, ValueError):
        m = re.search(r'"answer"\s*:\s*(-?[\d.]+(?:[eE][-+]?\d+)?)', text or "")
        return float(m.group(1)) if m else None


def tool_answer(tf, model: str, item: dict, max_turns: int = 4) -> dict:
    """Let the model call the converter until it answers. Returns {"answer", "tool_calls"}."""
    messages = [{"role": "system", "content": TOOL_SYSTEM.format(label=item["unit_label"])},
                {"role": "user", "content": item["question"]}]
    calls: list[dict] = []
    for _ in range(max_turns):
        body = {"model": model, "temperature": 0, "max_tokens": 800, "messages": messages,
                "tools": [TOOL], "tool_choice": "auto"}
        msg = (tf.chat(body).get("choices") or [{}])[0].get("message") or {}
        wanted = msg.get("tool_calls") or []
        if not wanted:
            return {"answer": _answer(msg.get("content")), "tool_calls": calls}
        messages.append({"role": "assistant", "content": msg.get("content") or "", "tool_calls": wanted})
        for tc in wanted:
            try:
                args = json.loads(tc.get("function", {}).get("arguments") or "{}")
            except json.JSONDecodeError:
                args = {}
            result = handle(args) if tc.get("function", {}).get("name") == "convert_units" else {"error": "unknown tool"}
            calls.append({"args": args, "result": result})
            messages.append({"role": "tool", "tool_call_id": tc.get("id", ""), "content": json.dumps(result)})
    return {"answer": None, "tool_calls": calls}

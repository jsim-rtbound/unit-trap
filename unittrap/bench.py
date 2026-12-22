"""Run the benchmark on open models served by Token Factory — live, or as one Batch job."""
from __future__ import annotations

import json
import re
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from .grade import grade
from .guard import GUARD_SCHEMA, UNIT_HELP, check
from .tf import TokenFactory, content_json
from .tool import tool_answer

PLAIN_SCHEMA = {"type": "object", "properties": {"answer": {"type": "number"}}, "required": ["answer"]}

PLAIN_SYSTEM = "Solve the unit question. Reply with JSON only: {{\"answer\": <number>}}, the number in {label}."
GUARD_SYSTEM = ("Read the unit question. Reply with JSON only. List every quantity the question gives, with its "
                "unit; say whether the answer is a conversion of one quantity, or the quantities multiplied, or "
                "the first divided by the rest; set target_unit to \"{unit}\"; and give your own numeric answer "
                "in {label}. " + UNIT_HELP)

AUTO_PATTERNS = (r"nemotron-3-super", r"nemotron.*(lightning|nano)", r"qwen3", r"deepseek", r"glm", r"kimi",
                 r"gpt-oss", r"llama")


def pick_models(tf: TokenFactory, n: int = 6) -> list[str]:
    catalog, chosen = tf.models(), []
    for pat in AUTO_PATTERNS:
        hit = next((m for m in catalog if re.search(pat, m, re.I) and m not in chosen
                    and not re.search(r"vl|vision|omni|embed|guard|rerank|image|flux", m, re.I)), None)
        if hit:
            chosen.append(hit)
        if len(chosen) >= n:
            break
    return chosen


def request(model: str, mode: str, item: dict) -> dict:
    if mode == "plain":
        system, schema = PLAIN_SYSTEM.format(label=item["unit_label"]), PLAIN_SCHEMA
    else:
        system, schema = GUARD_SYSTEM.format(unit=item["unit"], label=item["unit_label"]), GUARD_SCHEMA
    return {"model": model, "temperature": 0, "max_tokens": 800,
            "messages": [{"role": "system", "content": system}, {"role": "user", "content": item["question"]}],
            "response_format": {"type": "json_object"}, "guided_json": schema}


def score(model: str, mode: str, item: dict, reply: dict | None) -> dict:
    row = {"model": model, "mode": mode, "item": item["id"], "category": item["category"]}
    reply = reply or {}
    if mode in ("plain", "tool"):
        row.update(grade(item, reply.get("answer")))
        row["model_answer"] = row["value"]
        if mode == "tool":
            calls = reply.get("tool_calls") or []
            row["tool_calls"] = len(calls)
            row["tool_errors"] = sum(1 for c in calls if "error" in c["result"])
            row["tool_args"] = [c["args"] for c in calls][:4]
        return row
    g = check(reply, item["unit"], item["tolerance"])
    row["guard"] = g.outcome
    row["model_answer"] = g.model_answer
    if g.outcome == "refused":
        row.update({"verdict": "refused", "trap": None, "value": None, "why": g.reason})
    else:
        row.update(grade(item, g.value))
        row["model_alone"] = grade(item, g.model_answer)["verdict"] if g.model_answer is not None else "no_answer"
    return row


def _reply(completion: dict) -> dict:
    try:
        return content_json(completion["choices"][0]["message"]["content"])
    except (KeyError, IndexError, TypeError):
        return {}


def run_live(tf: TokenFactory, models: list[str], items: list[dict], modes=("plain", "guarded"),
             workers: int = 8) -> list[dict]:
    jobs = [(m, mode, it) for m in models for mode in modes for it in items]

    def one(job):
        m, mode, it = job
        try:
            if mode == "tool":
                return score(m, mode, it, tool_answer(tf, m, it))
            return score(m, mode, it, _reply(tf.chat(request(m, mode, it))))
        except Exception as e:                    # one failed call must not sink the run
            row = score(m, mode, it, {})
            row["error"] = str(e)[:200]
            return row
    with ThreadPoolExecutor(workers) as pool:
        return list(pool.map(one, jobs))


def start_batch(tf: TokenFactory, models: list[str], items: list[dict], state: Path,
                modes=("plain", "guarded")) -> str:
    lines, index = [], {}
    for m in models:
        for mode in modes:
            for it in items:
                cid = f"r{len(lines):05d}"
                index[cid] = [m, mode, it["id"]]
                lines.append({"custom_id": cid, "method": "POST", "url": "/v1/chat/completions",
                              "body": request(m, mode, it)})
    bid = tf.submit_batch(lines)
    state.write_text(json.dumps({"batch_id": bid, "index": index, "created": time.time()}), encoding="utf-8")
    return bid


def collect_batch(tf: TokenFactory, state: Path, items: list[dict], wait: bool = False,
                  poll: float = 30.0) -> list[dict] | None:
    st = json.loads(state.read_text(encoding="utf-8"))
    by_id = {it["id"]: it for it in items}
    while True:
        b = tf.batch_status(st["batch_id"])
        if b.get("status") == "completed":
            break
        if b.get("status") in ("failed", "expired", "cancelled") or not wait:
            return None if b.get("status") not in ("failed", "expired", "cancelled") else []
        time.sleep(poll)
    results = tf.batch_results(b)
    return [score(m, mode, by_id[iid], _reply(results.get(cid, {}))) for cid, (m, mode, iid) in st["index"].items()]


def save_rows(rows: list[dict], path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("\n".join(json.dumps(r) for r in rows) + "\n", encoding="utf-8")

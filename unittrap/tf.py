"""Nebius Token Factory over httpx: live chat calls and the OpenAI-compatible Batch API."""
from __future__ import annotations

import io
import json
import os
import re
import time

import httpx

BASE = "https://api.tokenfactory.nebius.com/v1/"


class TFError(RuntimeError):
    pass


def content_json(text: str) -> dict:
    t = (text or "").strip()
    t = re.sub(r"^```(?:json)?|```$", "", t).strip()
    try:
        return json.loads(t)
    except json.JSONDecodeError:
        a, b = t.find("{"), t.rfind("}")
        if 0 <= a < b:
            try:
                return json.loads(t[a:b + 1])
            except json.JSONDecodeError:
                pass
    return {}


class TokenFactory:
    def __init__(self, key: str | None = None, base: str | None = None, timeout: float = 120.0):
        key = key or os.environ.get("NEBIUS_API_KEY")
        if not key:
            raise TFError("NEBIUS_API_KEY is not set (copy .env.example to .env)")
        self.client = httpx.Client(base_url=(base or os.environ.get("NEBIUS_BASE_URL") or BASE).rstrip("/") + "/",
                                   headers={"Authorization": f"Bearer {key}"}, timeout=timeout)

    def models(self) -> list[str]:
        r = self.client.get("models")
        r.raise_for_status()
        return [m["id"] for m in r.json().get("data", [])]

    def chat(self, body: dict) -> dict:
        for attempt in range(4):
            r = self.client.post("chat/completions", json=body)
            if r.status_code in (429, 500, 502, 503, 504) and attempt < 3:
                time.sleep(2 ** attempt)
                continue
            if r.status_code != 200:
                raise TFError(f"HTTP {r.status_code}: {r.text[:200]}")
            return r.json()
        raise TFError("gave up after retries")

    # ---- batch ------------------------------------------------------------------------------
    def submit_batch(self, lines: list[dict]) -> str:
        """Upload a JSONL of requests and start a batch. Returns the batch id."""
        data = "\n".join(json.dumps(x) for x in lines).encode("utf-8")
        up = self.client.post("files", data={"purpose": "batch"},
                              files={"file": ("unittrap.jsonl", io.BytesIO(data), "application/jsonl")})
        if up.status_code >= 300:
            raise TFError(f"file upload failed: HTTP {up.status_code}: {up.text[:200]}")
        b = self.client.post("batches", json={"input_file_id": up.json()["id"], "endpoint": "/v1/chat/completions",
                                              "completion_window": "24h",
                                              "metadata": {"description": "unit-trap benchmark"}})
        if b.status_code >= 300:
            raise TFError(f"batch create failed: HTTP {b.status_code}: {b.text[:200]}")
        return b.json()["id"]

    def batch_status(self, batch_id: str) -> dict:
        r = self.client.get(f"batches/{batch_id}")
        r.raise_for_status()
        return r.json()

    def batch_results(self, batch: dict) -> dict[str, dict]:
        """custom_id -> chat completion body."""
        fid = batch.get("output_file_id")
        if not fid:
            raise TFError(f"batch {batch.get('id')} has no output yet (status {batch.get('status')})")
        r = self.client.get(f"files/{fid}/content")
        r.raise_for_status()
        out = {}
        for line in r.text.splitlines():
            if line.strip():
                row = json.loads(line)
                resp = row.get("response") or {}
                out[row["custom_id"]] = resp.get("body", resp)
        return out

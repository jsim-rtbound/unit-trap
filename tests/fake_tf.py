"""Token Factory stand-in with chat, files and batches — answers come from scripted 'models'.

Models (ids look like catalog ids so auto-picking is exercised):
  vendor/careful-qwen3        right numbers; marks temperature changes as delta units
  vendor/trap-nemotron-3-super  plain: falls into the first trap; guarded: right quantities, trap answer
  vendor/sloppy-glm           like careful, but writes a temperature change as degF
"""
from __future__ import annotations

import json
import re
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

CATALOG = ["vendor/careful-qwen3", "vendor/trap-nemotron-3-super", "vendor/sloppy-glm",
           "nvidia/Nemotron-3.5-Super-VL", "BAAI/bge-embed"]

UNIT_OF = {"ml_to_tsp": "mL", "temp_rise": "delta_degF", "temp_abs": "degF", "mpg": "mi/gal", "mib": "MiB",
           "gb_drive": "GB", "uk_gal": "gal_uk", "impulse": "lbf*s", "knots": "knot", "kpa_psi": "kPa",
           "kwh": "kWh", "short_ton": "short_ton", "nmi": "nmi", "food_cal": "kcal"}


class FakeTF:
    def __init__(self, items: list[dict]):
        self.by_question = {it["question"]: it for it in items}
        self.chat_bodies: list[dict] = []
        self.files: dict[str, str] = {}
        self.batches: dict[str, dict] = {}
        fake = self

        class H(BaseHTTPRequestHandler):
            def log_message(self, *a):
                pass

            def reply(self, obj, code=200, raw=None):
                data = raw if raw is not None else json.dumps(obj).encode()
                self.send_response(code)
                self.send_header("Content-Length", str(len(data)))
                self.end_headers()
                self.wfile.write(data)

            def do_GET(self):
                p = self.path.split("/v1/", 1)[1]
                if p == "models":
                    return self.reply({"data": [{"id": m} for m in CATALOG]})
                if p.startswith("batches/"):
                    return self.reply(fake.batches[p.split("/")[1]])
                m = re.fullmatch(r"files/(.+)/content", p)
                if m:
                    return self.reply(None, raw=fake.files[m.group(1)].encode())
                self.reply({"error": "nope"}, 404)

            def do_POST(self):
                p = self.path.split("/v1/", 1)[1]
                raw = self.rfile.read(int(self.headers["Content-Length"]))
                if p == "chat/completions":
                    body = json.loads(raw)
                    fake.chat_bodies.append(body)
                    return self.reply(fake.complete(body))
                if p == "files":
                    text = raw.decode("utf-8", "replace")
                    assert 'name="purpose"' in text and "batch" in text
                    jsonl = "\n".join(l for l in text.splitlines() if l.startswith('{"custom_id"'))
                    fid = f"file-{len(fake.files)}"
                    fake.files[fid] = jsonl
                    return self.reply({"id": fid, "purpose": "batch"})
                if p == "batches":
                    req = json.loads(raw)
                    assert req["endpoint"] == "/v1/chat/completions" and req["completion_window"] == "24h"
                    out = []
                    for line in fake.files[req["input_file_id"]].splitlines():
                        row = json.loads(line)
                        out.append(json.dumps({"custom_id": row["custom_id"],
                                               "response": {"status_code": 200, "body": fake.complete(row["body"])}}))
                    oid = f"file-{len(fake.files)}"
                    fake.files[oid] = "\n".join(out)
                    bid = f"batch-{len(fake.batches)}"
                    fake.batches[bid] = {"id": bid, "status": "completed", "output_file_id": oid}
                    return self.reply({"id": bid, "status": "validating"})
                self.reply({"error": "nope"}, 404)

        self.httpd = ThreadingHTTPServer(("127.0.0.1", 0), H)
        self.url = f"http://127.0.0.1:{self.httpd.server_address[1]}/v1/"
        threading.Thread(target=self.httpd.serve_forever, daemon=True).start()

    def stop(self):
        self.httpd.shutdown()
        self.httpd.server_close()

    def complete(self, body: dict) -> dict:
        model = body["model"]
        item = self.by_question[body["messages"][-1]["content"]]
        guarded = "quantities" in json.dumps(body["guided_json"])
        trap_value = item["traps"][0]["value"]
        answer = trap_value if "trap" in model else item["answer"]
        if not guarded:
            out = {"answer": answer}
        else:
            nums = [float(x) for x in re.findall(r"\d+(?:\.\d+)?", item["question"].replace(",", ""))]
            if item["category"] == "dose_lb":
                qs, op = [{"value": nums[0], "unit": "mg/kg"}, {"value": nums[1], "unit": "lb"}], "multiply"
            else:
                unit = UNIT_OF[item["category"]]
                if "sloppy" in model and unit == "delta_degF":
                    unit = "degF"
                qs, op = [{"value": nums[0], "unit": unit}], "convert"
            out = {"quantities": qs, "operation": op, "target_unit": item["unit"], "answer": answer}
        return {"choices": [{"message": {"role": "assistant", "content": json.dumps(out)}}],
                "usage": {"total_tokens": 50}}

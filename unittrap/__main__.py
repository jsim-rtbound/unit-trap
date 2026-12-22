"""unittrap items | run [--models a,b] [--batch] | collect <state.json> [--wait] | report <rows.jsonl>
          | check '<model reply json>' --target mg"""
from __future__ import annotations

import argparse
import json
import os
import time
from pathlib import Path

from . import bench, items as itemmod
from .report import summarize, to_html

DATA = Path(__file__).resolve().parent.parent / "data" / "items.jsonl"


def _env():
    p = Path(".env")
    if p.exists():
        for line in p.read_text(encoding="utf-8").splitlines():
            if "=" in line and not line.strip().startswith("#"):
                k, v = line.split("=", 1)
                os.environ.setdefault(k.strip(), v.strip())


def main(argv=None) -> int:
    _env()
    ap = argparse.ArgumentParser(prog="unittrap")
    sub = ap.add_subparsers(dest="cmd", required=True)
    sub.add_parser("items", help="regenerate data/items.jsonl")
    r = sub.add_parser("run")
    r.add_argument("--models", help="comma-separated Token Factory model ids (default: pick from the catalog)")
    r.add_argument("--n", type=int, default=6, help="how many models to pick automatically")
    r.add_argument("--limit", type=int, default=0, help="only the first N questions (quick try)")
    r.add_argument("--batch", action="store_true", help="send everything as one Token Factory batch job")
    r.add_argument("--tool", action="store_true", help="also run tool mode (model may call convert_units; live only)")
    r.add_argument("--out", default="results")
    c = sub.add_parser("collect")
    c.add_argument("state")
    c.add_argument("--wait", action="store_true")
    c.add_argument("--out", default="results")
    p = sub.add_parser("report")
    p.add_argument("rows")
    k = sub.add_parser("check", help="run the guard on one model reply")
    k.add_argument("reply")
    k.add_argument("--target", required=True)
    a = ap.parse_args(argv)

    if a.cmd == "items":
        DATA.parent.mkdir(exist_ok=True)
        its = itemmod.generate()
        itemmod.save(its, DATA)
        print(f"{len(its)} questions -> {DATA}")
        return 0
    if a.cmd == "check":
        from .guard import check
        print(check(json.loads(a.reply), a.target))
        return 0
    if a.cmd == "report":
        rows = [json.loads(x) for x in Path(a.rows).read_text(encoding="utf-8").splitlines() if x.strip()]
        out = Path(a.rows).with_suffix(".html")
        out.write_text(to_html(rows), encoding="utf-8")
        print(f"report -> {out}")
        return 0

    from .tf import TokenFactory
    tf = TokenFactory()
    qs = itemmod.load(DATA)
    out = Path(a.out)
    out.mkdir(exist_ok=True)
    stamp = time.strftime("%Y%m%d-%H%M%S")
    if a.cmd == "collect":
        rows = bench.collect_batch(tf, Path(a.state), qs, wait=a.wait)
        if rows is None:
            print("batch not finished yet — run collect again later (or add --wait)")
            return 2
        if not rows:
            print("batch failed or expired")
            return 1
    else:
        models = a.models.split(",") if a.models else bench.pick_models(tf, a.n)
        qs = qs[:a.limit] if a.limit else qs
        print("models:", ", ".join(models))
        if a.batch:
            state = out / f"batch-{stamp}.json"
            print("batch:", bench.start_batch(tf, models, qs, state), "->", state)
            return 0
        rows = bench.run_live(tf, models, qs, ("plain", "guarded", "tool") if a.tool else ("plain", "guarded"))
    path = out / f"rows-{stamp}.jsonl"
    bench.save_rows(rows, path)
    path.with_suffix(".html").write_text(to_html(rows), encoding="utf-8")
    for x in summarize(rows):
        print(f"{x['model']:<45} {x['mode']:<8} right {x['right']:.0%}  wrong shipped {x['wrong_shipped']:.0%}  "
              f"refused {x['refused']:.0%}")
    print(f"rows -> {path}\nreport -> {path.with_suffix('.html')}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

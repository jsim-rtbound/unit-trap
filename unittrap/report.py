"""Turn graded rows into numbers and a one-page HTML report (no external assets)."""
from __future__ import annotations

import html
from collections import Counter, defaultdict

WRONG = ("trap", "other", "no_answer")


def summarize(rows: list[dict]) -> list[dict]:
    groups = defaultdict(list)
    for r in rows:
        groups[(r["model"], r["mode"])].append(r)
    out = []
    for (model, mode), rs in sorted(groups.items()):
        n = len(rs)
        c = Counter(r["verdict"] for r in rs)
        traps = Counter(r["trap"] for r in rs if r["verdict"] == "trap")
        out.append({"model": model, "mode": mode, "n": n, "right": c["right"] / n,
                    "wrong_shipped": sum(c[v] for v in WRONG) / n, "refused": c["refused"] / n,
                    "trap_rate": c["trap"] / n, "top_traps": traps.most_common(3),
                    "errors": sum(1 for r in rs if r.get("error"))})
        if mode == "tool":
            out[-1]["used_tool"] = sum(1 for r in rs if r.get("tool_calls")) / n
    return out


def by_category(rows: list[dict], mode: str) -> tuple[list[str], list[str], dict]:
    cats = sorted({r["category"] for r in rows})
    models = sorted({r["model"] for r in rows})
    cell = defaultdict(lambda: [0, 0])
    for r in rows:
        if r["mode"] == mode:
            cell[(r["model"], r["category"])][1] += 1
            cell[(r["model"], r["category"])][0] += r["verdict"] == "right"
    return models, cats, cell


def _bar(frac: float, color: str) -> str:
    w = int(round(frac * 160))
    return (f'<svg width="170" height="14" role="img" aria-label="{frac:.0%}"><rect width="160" height="14" '
            f'fill="#eee"/><rect width="{w}" height="14" fill="{color}"/></svg>')


def to_html(rows: list[dict], title: str = "Unit Trap results") -> str:
    s = summarize(rows)
    e = html.escape
    parts = [f"<!doctype html><meta charset='utf-8'><title>{e(title)}</title><style>"
             "body{font:15px/1.5 system-ui,sans-serif;margin:32px;color:#222}table{border-collapse:collapse;margin:14px 0}"
             "td,th{border:1px solid #ddd;padding:5px 9px;text-align:left;vertical-align:middle}th{background:#f6f6f6}"
             ".h{font-variant-numeric:tabular-nums}</style>",
             f"<h1>{e(title)}</h1><p>Every answer is graded by arithmetic against an exact value. "
             "A <b>trap</b> is a wrong answer that matches a known mistake; <b>wrong shipped</b> is any wrong or "
             "missing number; <b>refused</b> means the guard declined to return a number because the units "
             "could not produce the unit asked for.</p>",
             "<table><tr><th>Model</th><th>Mode</th><th>Right</th><th>Wrong shipped</th><th>Refused</th>"
             "<th>Most common traps</th></tr>"]
    for x in s:
        traps = "; ".join(f"{e(t)} ×{k}" for t, k in x["top_traps"]) or "—"
        parts.append(f"<tr><td>{e(x['model'])}</td><td>{x['mode']}</td>"
                     f"<td class='h'>{_bar(x['right'], '#2e7d4f')} {x['right']:.0%}</td>"
                     f"<td class='h'>{_bar(x['wrong_shipped'], '#c62828')} {x['wrong_shipped']:.0%}</td>"
                     f"<td class='h'>{x['refused']:.0%}</td><td>{traps}</td></tr>")
    parts.append("</table>")
    for mode in [m for m in ("plain", "guarded", "tool") if any(r["mode"] == m for r in rows)]:
        models, cats, cell = by_category(rows, mode)
        if not any(cell.values()):
            continue
        parts.append(f"<h2>Right answers by category — {mode}</h2><table><tr><th>Model</th>"
                     + "".join(f"<th>{e(c)}</th>" for c in cats) + "</tr>")
        for m in models:
            tds = []
            for c in cats:
                ok, n = cell[(m, c)]
                if n:
                    shade = int(255 - 140 * ok / n)
                    tds.append(f"<td style='background:rgb({shade},{255 - int(60 * (1 - ok / n))},{shade})'>{ok}/{n}</td>")
                else:
                    tds.append("<td></td>")
            parts.append(f"<tr><td>{e(m)}</td>{''.join(tds)}</tr>")
        parts.append("</table>")
    return "\n".join(parts)

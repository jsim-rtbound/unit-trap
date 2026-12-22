# Unit Trap

**Every answer in this benchmark is graded by arithmetic, not by opinion.**

Unit Trap measures how often open language models fall for the classic unit mistakes — and ships a
small guard that stops those mistakes from reaching your users. It runs on open models served by
**Nebius Token Factory**, live or as a single Batch job.

## A. Definition — what a "unit trap" is

A unit trap is a question where one well-known slip produces a specific, predictable wrong number:

| Trap | Example | Right | Trap answer |
|---|---|---|---|
| unit left unconverted | 120 lbf·s in N·s | 533.79 | 120 |
| pounds used as kilograms | 15 mg/kg for a 132 lb person | 898.11 mg | 1980 mg |
| offset applied to a change | temperature *rose by* 18 °F, in °C | 10 | −7.78 |
| reciprocal unit multiplied | 32 mpg (US) in L/100 km | 7.35 | 13.61 |
| decimal vs binary | 750 MiB in MB | 786.43 | 750 |
| look-alike units | 20 knots in km/h | 37.04 | 32.19 (mph) |

These are not exotic. In 1999 the Mars Climate Orbiter was lost after ground software reported
thruster impulse in pound-force seconds where newton-seconds were expected (NASA Mishap
Investigation Board, Phase I report, 1999). In medicine, a 2014 study in *Pediatrics* found that
parents who used teaspoon or tablespoon units had about twice the odds of a dosing error compared
with parents who used milliliters only (Yin et al., 2014).

## B. Principle — grading without a judge

- 90 questions, 15 trap families × 6 variants, generated from a fixed seed (`data/items.jsonl`).
- Every right answer is computed with **exact fractions** from legal unit definitions
  (1 lb = 0.45359237 kg, 1 US gal = 3.785411784 L, 1 lbf = 0.45359237 kg × 9.80665 m/s²…).
- Every trap answer is computed the same way, from the mistake.
- A reply is graded **right**, **trap: <name>**, **other error** or **no answer** — by tolerance
  arithmetic only. No judge model, no rubric, nothing to argue about. A test checks that every
  trap is clearly separated from the right answer, so the grading is fair.

## C. Application — the guard

The guard turns the finding into a fix: **let the model say what is being converted; let code do the
arithmetic.** The model returns the quantities it found, with units (forced into a JSON schema with
Token Factory's `guided_json`), plus its own answer. `unittrap.guard.check()` then:

- recomputes the result exactly from the model's own quantities, with dimension checking;
- **agree** → returns the value; **corrected** → returns the recomputed value and says what changed;
- **refused** → returns *no number* when the units can't produce the unit your app asked for
  (e.g. a temperature *change* written as a temperature).

```python
from unittrap.guard import check
check(model_reply, target_unit="mg")   # -> GuardResult(outcome, value, model_answer, reason)
```

The benchmark runs every model twice — **plain** (just answer) and **guarded** — so you can see how
many wrong numbers the guard stops, and which traps it cannot catch.

**Tool mode** (`--tool`) adds the question agent builders ask: *if the model has a calculator, is that
enough?* The model may call an exact `convert_units` function (OpenAI-style function calling on Token
Factory). The row records whether it called the tool and with which units. An exact converter fed
"tbsp" for "teaspoons" returns an exact wrong answer — tool mode counts how often that happens, next
to how often the guard catches the same mistake.

## D. Nebius Token Factory

- **Many open models, one endpoint.** `unittrap run` picks a diverse set of open models from the live
  `/v1/models` catalog (NVIDIA Nemotron, Qwen, DeepSeek, GLM, Kimi… whatever is served), or takes
  `--models`.
- **Batch inference.** `unittrap run --batch` sends the whole benchmark (models × 2 modes × 90
  questions) as one JSONL file to the Token Factory Batch API (`/v1/files` + `/v1/batches`);
  `unittrap collect` grades it when it's done. Live mode uses parallel chat calls instead.
- **Guided JSON** for plain and guarded modes, so a reply is never lost to formatting.
- **Function calling** for tool mode (multi-turn, so live only).

All calls are made directly with `httpx` (`unittrap/tf.py`) to `https://api.tokenfactory.nebius.com/v1/`.

## E. Verification — run it

```bash
pip install -r requirements.txt
cp .env.example .env               # add NEBIUS_API_KEY
python -m unittrap run --limit 15  # quick live try; drop --limit for all 90, add --batch for a batch job
python -m unittrap run --tool      # also tool mode: the model may call convert_units
```

Results go to `results/rows-<time>.jsonl` and an HTML report next to it (right / wrong shipped /
refused per model and mode, top traps, a per-category grid). Guard one reply from the command line:
`python -m unittrap check '{"quantities":[{"value":32,"unit":"mi/gal"}],"operation":"convert","target_unit":"L_per_100km","answer":13.6}' --target L_per_100km`

The questions, answers and traps are described in [`data/README.md`](data/README.md) (dataset card).

Tests (19, no key needed; a local stand-in for Token Factory, including files and batches, and a
scripted model for tool mode — including an exact converter fed the wrong unit):
`python -m unittest discover -s tests -t .`

## Limits

The guard checks arithmetic and units, not meaning: if a model writes "mph" for a speed given in
knots, the guard computes mph correctly — the benchmark reports that case as a trap the guard did
not stop. Currency, dates and per-unit prices are out of scope.

## License

MIT — see [LICENSE](LICENSE).

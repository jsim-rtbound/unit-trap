# Unit Trap dataset card

`items.jsonl` — 90 English unit-conversion questions with exact answers and the wrong answers a
known mistake would produce. All quantities are invented by the generator; no real people, labels
or products are described.

## What a row holds

| Field | Meaning |
|---|---|
| `id`, `category` | `<category>-NN`; 15 categories × 6 questions |
| `question` | the question as a model sees it |
| `unit`, `unit_label` | the unit the answer must be in (code form, and as written in the question) |
| `answer` | the exact answer, computed with Python `Fraction` arithmetic from exact unit definitions |
| `tolerance` | relative tolerance for grading (0.5% for most, 2% for kitchen measures) |
| `traps` | `[{name, value}]` — the number a specific mistake gives (126 traps in all) |

A reply is graded by arithmetic alone: **right** if within tolerance of `answer`, **trap** if within
tolerance of a trap value (and the trap is named), otherwise **wrong**. No model judges another.

## The 15 categories

| Category | Asked in | Traps |
|---|---|---|
| dose_lb | mg | used pounds as kilograms; divided by 0.4536 instead of multiplying |
| ml_to_tsp | US teaspoons | used tablespoons |
| temp_rise | °C change | applied the 32° offset to a temperature change |
| temp_abs | °C | forgot the 32° offset; used the formula backwards |
| mpg | L/100 km | gave kilometers per liter instead; used imperial gallons |
| mib | MB | treated MiB and MB as equal; divided instead of multiplying |
| gb_drive | GiB | treated GB and GiB as equal |
| uk_gal | L | used US gallons |
| impulse | N·s | left the number unconverted; used pounds-mass (×0.4536) |
| knots | km/h | treated knots as miles per hour |
| kpa_psi | psi | multiplied instead of dividing |
| kwh | MJ | divided by 3.6 instead of multiplying |
| short_ton | t | treated tons as tonnes; used long tons |
| nmi | km | used statute miles |
| food_cal | kJ | used small calories |

Every trap value is checked to be outside the tolerance of the right answer
(`tests/test_unittrap.py::test_every_trap_is_distinguishable_from_the_answer`).

## Regenerate, extend

`python -m unittrap items` rebuilds the file from `unittrap/items.py` (fixed seed, so the output is
identical). A new category is one template: question text, target unit, the exact answer, and the
trap functions.

## Limits

English only; single-step and two-step conversions; no currency, dates or prices. The dataset
measures whether a number is right, not whether the explanation around it is.

## License

Same MIT license as the code (see `LICENSE` at the repository root).

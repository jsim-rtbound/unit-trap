import json
import sys
import tempfile
import unittest
from fractions import Fraction as Fr
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from unittrap import bench                                    # noqa: E402
from unittrap.grade import grade                              # noqa: E402
from unittrap.guard import check                              # noqa: E402
from unittrap.items import generate, load                     # noqa: E402
from unittrap.report import summarize, to_html                # noqa: E402
from unittrap.tf import TokenFactory                          # noqa: E402
from unittrap.tool import handle, tool_answer                 # noqa: E402
from unittrap.units import UnitError, convert                 # noqa: E402
from tests.fake_tf import FakeTF                              # noqa: E402

ITEMS = load(ROOT / "data" / "items.jsonl")


class Units(unittest.TestCase):
    def test_exact_definitions(self):
        self.assertEqual(convert(1, "lb", "kg"), Fr("0.45359237"))
        self.assertEqual(convert(1, "gal", "L"), Fr("3.785411784"))
        self.assertEqual(convert(1, "nmi", "km"), Fr("1.852"))
        self.assertEqual(convert(1, "MiB", "B"), 1048576)
        self.assertEqual(convert(212, "degF", "degC"), 100)
        self.assertEqual(convert(-40, "degC", "degF"), -40)
        self.assertEqual(convert(9, "delta_degF", "delta_degC"), 5)

    def test_reciprocal_and_compound_units(self):
        self.assertAlmostEqual(float(convert(32, "mpg", "L/100km")), 7.3504557, places=6)
        self.assertAlmostEqual(float(convert(1, "lbf*s", "N*s")), 4.4482216152605, places=12)
        self.assertAlmostEqual(float(convert(20, "knots", "km/h")), 37.04, places=9)

    def test_nonsense_is_refused(self):
        with self.assertRaises(UnitError):
            convert(1, "kg", "m")
        with self.assertRaises(UnitError):
            convert(1, "furlong", "m")
        with self.assertRaises(UnitError):
            convert(50, "degF", "delta_degC")


class Benchmark(unittest.TestCase):
    def test_items_are_reproducible_and_saved(self):
        self.assertEqual(generate(), ITEMS)
        self.assertEqual(len(ITEMS), 90)
        self.assertEqual(len({i["category"] for i in ITEMS}), 15)

    def test_every_trap_is_distinguishable_from_the_answer(self):
        for it in ITEMS:
            for t in it["traps"]:
                gap = abs(t["value"] - it["answer"]) / abs(it["answer"])
                self.assertGreater(gap, 3 * it["tolerance"], f"{it['id']}: trap '{t['name']}' too close")

    def test_grading(self):
        it = next(i for i in ITEMS if i["category"] == "impulse")
        self.assertEqual(grade(it, it["answer"])["verdict"], "right")
        self.assertEqual(grade(it, str(it["answer"]) + " N·s")["verdict"], "right")
        self.assertEqual(grade(it, it["traps"][0]["value"])["trap"], "left the number unconverted")
        self.assertEqual(grade(it, 1)["verdict"], "other")
        self.assertEqual(grade(it, None)["verdict"], "no_answer")


class Guard(unittest.TestCase):
    def test_forgotten_conversion_is_corrected(self):
        g = check({"quantities": [{"value": 15, "unit": "mg/kg"}, {"value": 132, "unit": "lb"}],
                   "operation": "multiply", "target_unit": "mg", "answer": 1980}, "mg")
        self.assertEqual(g.outcome, "corrected")
        self.assertAlmostEqual(g.value, 898.1128926, places=6)

    def test_inverted_fuel_economy_is_corrected(self):
        g = check({"quantities": [{"value": 32, "unit": "mi/gal"}], "operation": "convert",
                   "target_unit": "L_per_100km", "answer": 13.6}, "L_per_100km")
        self.assertEqual(g.outcome, "corrected")
        self.assertAlmostEqual(g.value, 7.35045573, places=6)

    def test_temperature_change_read_as_temperature_is_refused(self):
        g = check({"quantities": [{"value": 18, "unit": "degF"}], "operation": "convert",
                   "target_unit": "delta_degC", "answer": -7.78}, "delta_degC")
        self.assertEqual(g.outcome, "refused")
        self.assertIsNone(g.value)

    def test_units_that_cannot_make_the_target_are_refused(self):
        g = check({"quantities": [{"value": 15, "unit": "mg"}, {"value": 2, "unit": "lb"}],
                   "operation": "multiply", "target_unit": "mg", "answer": 30}, "mg")
        self.assertEqual(g.outcome, "refused")

    def test_target_unit_comes_from_the_app_not_the_model(self):
        g = check({"quantities": [{"value": 10, "unit": "kWh"}], "operation": "convert",
                   "target_unit": "kWh", "answer": 10}, "MJ")
        self.assertEqual(g.outcome, "corrected")
        self.assertAlmostEqual(g.value, 36.0)

    def test_agreement(self):
        g = check({"quantities": [{"value": 120, "unit": "lbf*s"}], "operation": "convert",
                   "target_unit": "N*s", "answer": 533.8}, "N*s")
        self.assertEqual(g.outcome, "agree")


class Scripted:
    """A model that answers from a script; records every request it was sent."""
    def __init__(self, *turns):
        self.turns, self.bodies = list(turns), []

    def chat(self, body):
        self.bodies.append(json.loads(json.dumps(body)))
        return {"choices": [{"message": self.turns.pop(0)}]}


def wants(value, frm, to, cid="c1"):
    return {"role": "assistant", "content": None, "tool_calls": [{"id": cid, "type": "function", "function": {
        "name": "convert_units", "arguments": json.dumps({"value": value, "from_unit": frm, "to_unit": to})}}]}


def says(text):
    return {"role": "assistant", "content": text}


class ToolMode(unittest.TestCase):
    item = next(i for i in generate() if i["id"] == "ml_to_tsp-01")      # 7.5 mL -> US teaspoons

    def test_converter_is_exact_and_errors_are_data(self):
        self.assertAlmostEqual(handle({"value": 7.5, "from_unit": "mL", "to_unit": "tsp"})["value"], 1.5216, places=4)
        self.assertIn("error", handle({"value": 1, "from_unit": "mg", "to_unit": "mL"}))
        self.assertIn("error", handle({"value": 1, "from_unit": "spoon", "to_unit": "mL"}))

    def test_model_that_uses_the_tool_well_is_right(self):
        tf = Scripted(wants(7.5, "mL", "tsp"), says('{"answer": 1.5216}'))
        row = bench.score("m", "tool", self.item, tool_answer(tf, "m", self.item))
        self.assertEqual((row["verdict"], row["tool_calls"], row["tool_errors"]), ("right", 1, 0))
        sent = tf.bodies[1]["messages"]
        self.assertEqual(sent[-1]["role"], "tool")
        self.assertEqual(sent[-1]["tool_call_id"], "c1")                   # the result goes back to the right call
        self.assertEqual(tf.bodies[0]["tools"][0]["function"]["name"], "convert_units")

    def test_exact_tool_fed_the_wrong_unit_still_falls_in_the_trap(self):
        tf = Scripted(wants(7.5, "mL", "tbsp"), says('{"answer": 0.5072}'))
        row = bench.score("m", "tool", self.item, tool_answer(tf, "m", self.item))
        self.assertEqual((row["verdict"], row["trap"]), ("trap", "used tablespoons"))
        self.assertEqual(row["tool_args"][0]["to_unit"], "tbsp")

    def test_skipping_the_tool_and_running_out_of_turns(self):
        row = bench.score("m", "tool", self.item, tool_answer(Scripted(says('The answer: {"answer": 1.52}')), "m", self.item))
        self.assertEqual((row["verdict"], row["tool_calls"]), ("right", 0))
        looping = Scripted(*[wants(7.5, "mL", "tsp", f"c{i}") for i in range(4)])
        out = tool_answer(looping, "m", self.item, max_turns=4)
        self.assertIsNone(out["answer"])
        self.assertEqual(len(out["tool_calls"]), 4)
        rows = [bench.score("m", "tool", self.item, out)]
        self.assertEqual(summarize(rows)[0]["used_tool"], 1.0)
        self.assertIn("tool", to_html(rows))


class EndToEnd(unittest.TestCase):
    def setUp(self):
        self.fake = FakeTF(ITEMS)
        self.addCleanup(self.fake.stop)
        self.tf = TokenFactory(key="test-key", base=self.fake.url)

    def test_auto_pick_skips_vision_and_embedding_models(self):
        picked = bench.pick_models(self.tf, 6)
        self.assertEqual(set(picked), {"vendor/careful-qwen3", "vendor/trap-nemotron-3-super", "vendor/sloppy-glm"})

    def test_live_run_plain_versus_guarded(self):
        rows = bench.run_live(self.tf, ["vendor/careful-qwen3", "vendor/trap-nemotron-3-super", "vendor/sloppy-glm"],
                              ITEMS, workers=6)
        s = {(x["model"], x["mode"]): x for x in summarize(rows)}
        self.assertEqual(s[("vendor/careful-qwen3", "plain")]["right"], 1.0)
        self.assertEqual(s[("vendor/trap-nemotron-3-super", "plain")]["trap_rate"], 1.0)
        self.assertEqual(s[("vendor/trap-nemotron-3-super", "guarded")]["right"], 1.0)     # guard fixed every trap
        sloppy = s[("vendor/sloppy-glm", "guarded")]
        self.assertAlmostEqual(sloppy["refused"], 6 / 90)                                   # temp_rise refused...
        self.assertEqual(sloppy["wrong_shipped"], 0)                                        # ...never shipped wrong
        body = self.fake.chat_bodies[0]
        self.assertEqual(body["response_format"], {"type": "json_object"})
        self.assertIn("properties", body["guided_json"])
        html = to_html(rows)
        self.assertIn("vendor/sloppy-glm", html)
        self.assertIn("used pounds as kilograms", html)

    def test_batch_gives_the_same_grades_as_live(self):
        state = Path(tempfile.mkdtemp()) / "batch.json"
        models = ["vendor/trap-nemotron-3-super"]
        bench.start_batch(self.tf, models, ITEMS[:20], state)
        lines = self.fake.files["file-0"].splitlines()
        self.assertEqual(len(lines), 40)
        first = json.loads(lines[0])
        self.assertEqual((first["method"], first["url"]), ("POST", "/v1/chat/completions"))
        batch_rows = bench.collect_batch(self.tf, state, ITEMS)
        live_rows = bench.run_live(self.tf, models, ITEMS[:20])
        key = lambda r: (r["mode"], r["item"])                                              # noqa: E731
        self.assertEqual([(key(r), r["verdict"]) for r in sorted(batch_rows, key=key)],
                         [(key(r), r["verdict"]) for r in sorted(live_rows, key=key)])


if __name__ == "__main__":
    unittest.main()

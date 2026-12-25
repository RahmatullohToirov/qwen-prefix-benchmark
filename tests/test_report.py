from copy import deepcopy
import json
import unittest

from prefixlab.checks import (
    decode_boundaries,
    inspect_cuts,
    read_boundaries,
    sensitivity_table,
    verify_repeat,
)
from prefixlab.design import DATA, WEIGHTS
from prefixlab.report import (
    BOARDS,
    audit_table,
    comparison,
    load,
    median_ratio,
    speed_table,
    timings,
    unique,
    validate,
    winner,
)


class ResultTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.raw, cls.runs = load(DATA)

    def test_coverage(self):
        for name in WEIGHTS:
            self.assertEqual(len(self.runs[name]), 216)
            self.assertEqual(sum(map(len, self.runs[name].values())), 864)
        self.assertEqual(len(list(audit_table(self.raw, self.runs))), 96)

    def test_invalid_metadata(self):
        for patch in (
            {"model": "q8"},
            {"letter_ids": [32] * 4},
            {"prompts": "bad"},
            {"sha256": "bad"},
            {"dataset": "bad"},
        ):
            with self.subTest(patch=patch), self.assertRaises(ValueError):
                validate(self.raw["q4"] | patch, "q4")

    def test_duplicate_json_keys(self):
        with self.assertRaises(ValueError):
            json.loads('{"trial":0,"trial":1}', object_pairs_hook=unique)

    def test_missing_or_swapped_trials(self):
        for action in ("remove", "duplicate", "swap"):
            current = deepcopy(self.raw["q4"])
            rows = current["results"]
            if action == "remove":
                rows.pop()
            elif action == "duplicate":
                rows[1] = rows[0]
            else:
                rows[0], rows[1] = rows[1], rows[0]
            with self.assertRaises(ValueError):
                validate(current, "q4")

    def test_invalid_scores_and_times(self):
        for patch in (
            dict(logits=[1] * 3),
            dict(logits=[0, 1, 2, float("nan")]),
            dict(ns=False),
            dict(ns=-4),
            dict(top=-1),
            dict(logits=[1, 2, 3, 4], top=self.raw["q4"]["letter_ids"][0]),
        ):
            raw = deepcopy(self.raw["q4"])
            raw["results"][0]["values"][0].update(patch)
            with self.assertRaises(ValueError):
                validate(raw, "q4")

    def test_oversized_tokens(self):
        raw = deepcopy(self.raw["q4"])
        raw["tokens"][next(iter(BOARDS))]["prefix"] = 1024
        with self.assertRaises(ValueError):
            validate(raw, "q4")

    def test_winner_reports_ties(self):
        self.assertEqual(winner({"logits": [0, 2, 2, 1]}), "tie")
        self.assertEqual(winner({"logits": [-5, 2, 0, 1]}), "B")

    def test_ratios_are_paired_before_taking_median(self):
        values = {"whole": [1, 10, 12], "reuse": [2, 1, 10]}
        self.assertEqual(median_ratio(values, "whole"), 1.2)

    def test_session_includes_first_request(self):
        sessions = self.runs["q8"]
        key = next(iter(BOARDS))
        elapsed = timings(sessions, key, 3)
        for t, total in enumerate(elapsed["reuse"]):
            values = sessions[key, t, "reuse"]
            self.assertEqual(total, sum(x["ns"] for x in values) - values[-1]["ns"])

    def test_analytical_token_savings(self):
        rows = list(speed_table(self.raw, self.runs))
        self.assertEqual(len(rows), 48)
        for row in rows:
            count = row["requests"]
            self.assertGreaterEqual(row["tokens_avoided"], 0)
            self.assertLess(row["tokens_avoided"], (count - 1) / count + 1e-6)
            self.assertLessEqual(row["omit_one_low"], row["whole_over_reuse"])
            self.assertGreaterEqual(row["omit_one_high"], row["whole_over_reuse"])
            if count == 1:
                self.assertEqual(row["tokens_avoided"], 0)

    def test_gains_and_losses_reconcile(self):
        for panel in self.runs.values():
            change = comparison(panel, panel, "whole", "split")
            audit = list(audit_table(self.raw, dict.fromkeys(WEIGHTS, panel)))
            net = sum(
                int(r["q4_split"] == r["gold"]) - int(r["q4_whole"] == r["gold"])
                for r in audit
            )
            self.assertEqual(change["gained"] - change["lost"], net)

    def test_same_boundary_recorded_scores(self):
        for panel in self.runs.values():
            change = comparison(panel, panel, "split", "reuse")
            self.assertEqual(change["measurements"], 288)
            self.assertEqual(change["exact"], 288)
            self.assertEqual(change["vocabulary_changed"], 0)

    def test_boundary_coverage(self):
        rows = []
        for model in WEIGHTS:
            extra = read_boundaries(DATA, model, self.raw[model])
            self.assertEqual(len(extra), 96)
            rows.extend(inspect_cuts(model, self.runs[model], extra))
        self.assertEqual(len(rows), 768)
        self.assertTrue(all(r["questions"] == 96 for r in sensitivity_table(rows)))

    def test_bad_boundary_input(self):
        data = json.loads((DATA / "q4-boundary.json").read_text(encoding="utf-8"))[
            "runs"
        ]
        for bad in (data[:-1], data + [data[0]]):
            with self.assertRaises(ValueError):
                decode_boundaries(bad, self.raw["q4"])

    def test_second_visit(self):
        repeat = verify_repeat(DATA, self.raw)
        for name in WEIGHTS:
            self.assertEqual(repeat[name].keys(), self.runs[name].keys())

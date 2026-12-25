"""Test the longer mixed-language controls against the stored token sequences."""

from collections import Counter
from itertools import product
import json
import unittest

from prefixlab.design import DATA, LANGS, WEIGHTS
from prefixlab.crossed import entry, schedule
from prefixlab.generation import VIEWS, load, policy_pairs, policy_summary
from prefixlab.templates import contains, inspect, summary


class FollowUpTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.base, cls.runs = load(DATA)

    def test_pairing_and_unchanged_indices(self):
        order = schedule()
        self.assertEqual(len(set(order)), 96)
        self.assertEqual(len(order), 96)
        for s, q in order:
            self.assertEqual(VIEWS[s]["records"], VIEWS[q]["records"])
            self.assertEqual(VIEWS[s]["queries"], VIEWS[q]["queries"])
            inputs = self.base["q4"]["inputs"]
            pair = entry(inputs, s, q)
            self.assertEqual(pair["prefix"], inputs[s]["prefix"])
            self.assertEqual(pair["tails"], inputs[q]["tails"])

    def test_code_presence_has_boundaries(self):
        for text in ["C-038", "Code C-038.", "329 | C-038\n"]:
            self.assertTrue(contains(text, "C-038"))
        for text in ["CC-038", "C-0381", "c-038", "C-03", ""]:
            self.assertFalse(contains(text, "C-038"))

    def test_replay_and_per_template_denominators(self):
        rows = []
        for name in WEIGHTS:
            source = (DATA / f"{name}-generation.json").read_bytes()
            raw = json.loads(
                (DATA / f"{name}-crossed.json").read_text(encoding="utf-8")
            )
            rows.extend(inspect(raw, name, source, self.base[name], self.runs[name]))
            for invalid in (
                raw | {"baseline": "invalid"},
                raw | {"sessions": raw["sessions"][::-1]},
            ):
                with self.assertRaises(ValueError):
                    list(
                        inspect(invalid, name, source, self.base[name], self.runs[name])
                    )
        self.assertEqual(len(rows), 768)
        self.assertEqual(
            Counter((r["model"], r["system"], r["question"]) for r in rows),
            dict.fromkeys(product(WEIGHTS, LANGS, LANGS), 96),
        )
        for r in summary(rows):
            self.assertLessEqual(r["exact8"], r["exact24"])
            self.assertLessEqual(r["exact24"], r["contains_code"])
            self.assertEqual(
                r["replay_matches"], 96 if r["system"] == r["question"] else "NA"
            )

    def test_matching_requires_every_generated_token(self):
        pairs = list(policy_pairs(self.runs))
        self.assertEqual(len(pairs), 96)
        for r in pairs:
            panel = self.runs[r["model"]]
            sequences = [
                [v["ids"] for v in panel[r["view"], k]]
                for k in ("reuse", "whole_first")
            ]
            self.assertEqual(r["same_sequences"], sequences[0] == sequences[1])
        cells = list(policy_summary(pairs))
        self.assertEqual(
            sum(r["matched_lists"] for r in cells),
            sum(r["same_sequences"] for r in pairs),
        )
        self.assertEqual(
            sum(r["matched_wins"] for r in cells),
            sum(r["whole_first_faster"] * r["same_sequences"] for r in pairs),
        )

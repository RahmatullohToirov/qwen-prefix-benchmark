"""Check cross-platform pairing and independently reconcile reported counts."""

from copy import deepcopy
import csv
import json
from statistics import median
import unittest

from prefixlab.compare import (
    RUNNERS,
    check_trace,
    compare_tokens,
    drift_table,
    first_difference,
    inspect_single,
    load_runs,
    phase_table,
    session_pairs,
    summarize,
)
from prefixlab.design import DATA, ROOT
from prefixlab.generation import load, contrasts


class PlatformTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.runs, cls.hosts = load_runs(DATA, DATA / "linux")
        cls.pairs = list(session_pairs(cls.runs))
        cls.cells = list(summarize(cls.pairs))
        cls.comparisons = list(compare_tokens(cls.runs))

    def test_inputs_and_complete_schedule(self):
        self.assertEqual(len(self.hosts), 4)
        self.assertEqual(len({r["sha256"] for r in self.hosts}), 4)
        for label, models in self.runs.items():
            self.assertEqual(set(models), {"q4", "q8"})
            for panel in models.values():
                self.assertEqual(len(panel), 192)
                self.assertEqual(sum(len(v) for v in panel.values()), 768)
            self.assertIn(label, ("apple", *RUNNERS))

    def test_one_file_report_matches_the_complete_comparison(self):
        for model in ("q4", "q8"):
            report = inspect_single(DATA / f"linux/ubuntu-24.04-{model}.json")
            self.assertEqual(report["cache_hits"], 144)
            self.assertEqual(len(report["outputs"]), 4)
            cells = [
                r | {"platform": "x86_64"}
                for r in self.cells
                if r["model"] == model and r["platform"] == "x64"
            ]
            self.assertEqual(report["timings"], cells)

    def test_mismatched_artifacts_are_rejected(self):
        original, _ = load(DATA)
        source = (DATA / "q4-generation.json").read_bytes()
        package = json.loads(
            (DATA / "linux/ubuntu-24.04-q4.json").read_text(encoding="utf-8")
        )
        for field in ("machine", "prefix", "sha256", "baseline", "packages", "piece"):
            p = deepcopy(package)
            t = p["trace"]
            if field == "machine":
                t["host"]["machine"] = "aarch64"
            elif field == "prefix":
                next(iter(t["inputs"].values()))["prefix"][0] += 1
            elif field == "sha256":
                t["sha256"] = "invalid"
            elif field == "baseline":
                p["provenance"]["baseline"] = "invalid"
            elif field == "packages":
                p["provenance"]["packages"]["numpy"] = "different"
            else:
                shared = next(
                    iter(t["pieces"].keys() & original["q4"]["pieces"].keys())
                )
                t["pieces"][shared] = "ffff"
            with self.subTest(field=field), self.assertRaises(ValueError):
                check_trace(p, "q4", "x86_64", original["q4"], source)

    def test_first_difference_includes_stops(self):
        self.assertEqual(first_difference([1, 2], [1, 2]), 0)
        self.assertEqual(first_difference([1, 2], [3, 2]), 1)
        self.assertEqual(first_difference([1, 2, 9], [1, 2, 3, 9]), 3)
        self.assertEqual(first_difference([1, 2, 3], [1, 2]), 3)

    def test_repeated_apple_results_unchanged(self):
        with (ROOT / "results/generation.tsv").open(encoding="utf-8") as f:
            original = {
                (r["model"], r["language"], int(r["rows"])): r
                for r in csv.DictReader(f, delimiter="\t")
                if r["method"] == "whole_first"
            }
        rows = [
            r
            for r in self.cells
            if r["platform"] == "apple" and r["comparison"] == "whole"
        ]
        self.assertEqual(len(rows), 8)
        for r in rows:
            ref = original[r["model"], r["language"], r["rows"]]
            self.assertEqual(r["ratio"], float(ref["total_speedup"]))
            self.assertEqual(r["wins"], int(ref["total_wins"]))

    def test_disjoint_time_cells_and_leave_one_out(self):
        self.assertEqual(len(self.cells), 72)
        self.assertEqual(len(self.pairs), 864)
        for r in self.cells:
            items = [
                item
                for item in self.pairs
                if all(
                    item[k] == r[k]
                    for k in ("platform", "language", "model", "rows", "comparison")
                )
            ]
            ratios = sorted(item["baseline_ns"] / item["tested_ns"] for item in items)
            self.assertEqual(len(ratios), 12)
            self.assertEqual(r["ratio"], round(median(ratios), 6))
            self.assertEqual(
                (r["low"], r["high"]), (round(ratios[5], 6), round(ratios[6], 6))
            )
            self.assertEqual(
                r["matched_wins"], sum(v["identical"] and v["win"] for v in items)
            )
        with self.assertRaises(ValueError):
            list(summarize(self.pairs[1:]))

    def test_no_matched_sequences_is_reported(self):
        values = [r | {"identical": 0} for r in self.pairs]
        self.assertTrue(all(r["matched_ratio"] == "NA" for r in summarize(values)))

    def test_setup_and_hit_latencies_are_separate(self):
        rows = list(phase_table(self.runs))
        self.assertEqual(len(rows), 96)
        for row in rows:
            self.assertEqual(row["requests"], 12 if row["phase"] == "build" else 36)
            self.assertGreater(row["total_ms"], row["prefill_ms"])
            self.assertGreater(row["after_prefill_ms"], 0)
        for model in ("q4", "q8"):
            subset = [
                v
                for v in rows
                if v["platform"] == "apple"
                and v["model"] == model
                and v["phase"] == "build"
                and v["method"] == "reuse"
                and v["rows"] == 28
                and v["language"] == "uz"
            ]
            elapsed = [
                self.runs["apple"][model][f"g{n:02}-28-uz", "reuse"][0]["ready_ns"]
                for n in range(1, 13)
            ]
            self.assertEqual(len(subset), 1)
            self.assertEqual(subset[0]["prefill_ms"], round(median(elapsed) / 1e6, 4))

    def test_cache_excludes_builds(self):
        for panel in self.runs.values():
            rows = [
                r
                for r in contrasts(panel)
                if r["left"] == "split"
                and r["right"] == "reuse"
                and r["requests"] == "later"
            ]
            self.assertEqual(sum(r["n"] for r in rows), 288)
            changes = sum(
                a["ids"] != b["ids"]
                for sessions in panel.values()
                for (key, method), values in sessions.items()
                if method == "split"
                for a, b in zip(values[1:], sessions[key, "reuse"][1:], strict=True)
            )
            self.assertEqual(sum(r["sequence_changes"] for r in rows), changes)

    def test_account_for_every_comparison(self):
        self.assertEqual(len(self.comparisons), 3072)
        for row in drift_table(self.comparisons):
            self.assertEqual(row["same"] + row["first"] + row["later"], 192)
            self.assertEqual(
                row["linux_exact"] - row["apple_exact"], row["gained"] - row["lost"]
            )
            self.assertLessEqual(
                row["gained"] + row["lost"], row["first"] + row["later"]
            )

"""Receipts, generated token fidelity and timing controls."""

from collections import Counter
from copy import deepcopy
from itertools import permutations, product
import unittest

from prefixlab.design import DATA, LANGS, LETTERS, WEIGHTS, manifests
from prefixlab.receipts import LISTS, LIMIT, PATHS, ROWS, corpus, panels, schedule
from prefixlab.generate import greedy, prefill
from prefixlab.generation import (
    VIEWS,
    ERRORS,
    cells,
    classify,
    contrasts,
    details,
    gold,
    latencies,
    load,
    paired_summary,
    validate,
    validate_output,
)


class PanelTests(unittest.TestCase):
    def test_fresh_balanced_data(self):
        self.assertEqual((DATA / "receipts.jsonl").read_bytes(), corpus())
        self.assertEqual(len(VIEWS), 48)
        old = {r["parcel"] for m in manifests() for r in m["records"]}
        rows = [
            r
            for m in panels()
            if m["rows"] == 28 and m["lang"] == "en"
            for r in m["records"]
        ]
        self.assertEqual(len(rows), 336)
        self.assertEqual(len({r["parcel"] for r in rows}), 336)
        self.assertEqual(len({r["code"] for r in rows}), 336)
        self.assertFalse(old & {r["parcel"] for r in rows})
        self.assertNotIn("A-123", {r["code"] for r in rows})
        for m in panels():
            self.assertEqual(sorted(gold(m, j)[0] for j in range(4)), list(LETTERS))
            self.assertEqual(
                Counter(r["code"][0] for r in m["records"]),
                dict.fromkeys(LETTERS, m["rows"] // 4),
            )

    def test_targets_match_by_size_and_language(self):
        slots = [Counter() for _ in range(4)]
        quarters = [Counter() for _ in range(4)]
        for i in range(1, LISTS + 1):
            small, short_uz, big, long_uz = [m for m in panels() if m["list"] == i]
            for m in [short_uz, big, long_uz]:
                self.assertEqual(m["queries"], small["queries"])
                self.assertEqual(
                    small["records"],
                    [r for r in m["records"] if r["parcel"] in m["queries"]],
                )
            self.assertEqual(long_uz["records"], big["records"])
            for j, q in enumerate(big["queries"]):
                slots[j][gold(big, j)[0]] += 1
                quarters[j][[r["parcel"] for r in big["records"]].index(q) // 7] += 1
        self.assertEqual(slots, [dict.fromkeys(LETTERS, 3)] * 4)
        self.assertEqual(quarters, [dict.fromkeys(range(4), 3)] * 4)

    def test_method_order_and_carryover(self):
        for n, lang in product(ROWS, LANGS):
            paths = [p for m, p in schedule() if m["rows"] == n and m["lang"] == lang]
            for j in range(4):
                self.assertEqual(Counter(paths[j::4]), dict.fromkeys(PATHS, 3))
            pairs = Counter(
                (p, paths[j + 1]) for j, p in enumerate(paths) if j % 4 != 3
            )
            self.assertEqual(pairs, dict.fromkeys(permutations(PATHS, 2), 3))

    def test_strict_output_contract(self):
        m = next(panels())
        target = gold(m, 0)
        for text, reason in [
            (target, "exact"),
            (target + "\n", "format"),
            (target.lower(), "format"),
            (gold(m, 1), "other_row"),
            ("A-123", "unknown_code"),
        ]:
            self.assertEqual(classify(m, 0, text, True), reason)
            self.assertEqual(classify(m, 0, text, False), "limit")


class Context:
    def __init__(self):
        self.calls = []
        self.ids = []
        self.n_tokens = 0

    def reset(self):
        self.n_tokens = 0

    def eval(self, ids):
        self.calls.append(ids)
        self.ids[self.n_tokens :] = ids
        self.n_tokens += len(ids)


class GenerationProtocolTests(unittest.TestCase):
    def test_previous_query_and_generated_tokens_are_dropped(self):
        entry = dict(prefix=[10, 11], tails=[[12, 13], [14], [15, 16, 17]])
        for method, calls in zip(PATHS, (3, 6, 4, 3), strict=True):
            ctx = Context()
            outputs = iter([1, 2, 99, 99, 4, 99])
            states = []

            def choose():
                states.append(ctx.ids.copy())
                return next(outputs)

            results = greedy(ctx, entry, method, choose, {99})
            self.assertEqual(
                states,
                [
                    [10, 11, 12, 13],
                    [10, 11, 12, 13, 1],
                    [10, 11, 12, 13, 1, 2],
                    [10, 11, 14],
                    [10, 11, 15, 16, 17],
                    [10, 11, 15, 16, 17, 4],
                ],
            )
            self.assertEqual([r["ids"] for r in results], [[1, 2, 99], [99], [4, 99]])
            self.assertEqual(len(ctx.calls), calls + 3)
            if method == "whole_first":
                self.assertEqual(ctx.calls[:4], [[10, 11, 12, 13], [1], [2], [14]])
        with self.assertRaises(ValueError):
            prefill(Context(), [], [], "other", 0)

    def test_limit_and_no_unused_forward_pass(self):
        ctx = Context()
        values = greedy(ctx, dict(prefix=[1], tails=[[2]]), "whole", lambda: 3, {99})
        self.assertEqual(values[0]["ids"], [3] * LIMIT)
        self.assertEqual(len(ctx.calls), LIMIT)

    def test_broken_timestamps_and_termination(self):
        reference = {"ids": [1, 99], "ready_ns": 1, "elapsed_ns": [3, 5]}
        validate_output(reference, 100, {99})
        for patch in (
            dict(ids=[99, 99]),
            dict(ids=[False, 99]),
            dict(ids=[100, 99]),
            dict(ids=[1, 3]),
            dict(ready_ns=3),
            dict(elapsed_ns=[5, 3]),
            dict(elapsed_ns=[3]),
            dict(elapsed_ns=[5, 5]),
        ):
            with self.subTest(patch=patch), self.assertRaises(ValueError):
                validate_output(reference | patch, 100, {99})

    def test_statistics_keep_lists_paired(self):
        result = paired_summary([10, 90, 50], [5, 90, 10])
        self.assertEqual(result, (2, 2))
        self.assertEqual(
            latencies(
                [
                    dict(ready_ns=5, elapsed_ns=[6, 9]),
                    dict(ready_ns=1, elapsed_ns=[2, 3]),
                ]
            ),
            (6, 12),
        )


class GenerationReplayTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.raw, cls.runs = load(DATA)

    def test_complete_experiment(self):
        self.assertEqual(len(list(details(self.runs))), 1536)
        rows = list(cells(self.runs))
        self.assertEqual(len(rows), 32)
        for r in rows:
            self.assertEqual(r["lists"], 12)
            self.assertEqual(sum(r[e] for e in ERRORS), 48)
            self.assertGreater(r["total_ms"], r["prefill_ms"])
            if r["method"] == "whole":
                self.assertEqual(r["total_speedup"], 1)
        for m in WEIGHTS:
            self.assertEqual(len(self.runs[m]), 192)

    def test_input_corruption_is_detected(self):
        for case in ("text", "budget", "method", "outputs", "model"):
            data = deepcopy(self.raw["q4"])
            entry = next(iter(data["inputs"].values()))
            if case == "text":
                entry["prefix"][0] = entry["prefix"][-1]
            elif case == "budget":
                entry["tails"][0].pop()
            elif case == "method":
                data["sessions"][1] = data["sessions"][0]
            elif case == "outputs":
                data["sessions"][0]["values"].pop()
            else:
                data["sha256"] = "wrong"
            with self.subTest(case=case), self.assertRaises(ValueError):
                validate(data, "q4")

    def test_first_token_and_later_changes_are_distinct(self):
        rows = list(contrasts(self.runs))
        self.assertEqual(len(rows), 16)
        for r in rows:
            self.assertEqual(r["n"], 48 if r["requests"] == "first" else 144)
            self.assertGreaterEqual(r["sequence_changes"], r["first_id_changes"])
            self.assertGreaterEqual(r["sequence_changes"], r["gained"] + r["lost"])

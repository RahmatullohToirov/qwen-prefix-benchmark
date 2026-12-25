"""Exercise the cache protocol without loading NumPy or any model files."""

import sys
from types import SimpleNamespace
import unittest
from unittest.mock import patch

from prefixlab.measure import measure
from prefixlab.report import DATA, cache_table, load


class FakeContext:
    def __init__(self):
        self._ctx = self
        self.state = []
        self.calls = []
        self.n_tokens = 0

    def reset(self):
        self.n_tokens = 0

    def eval(self, tokens):
        self.state[self.n_tokens :] = tokens
        self.n_tokens += len(tokens)
        self.calls.append(list(tokens))

    def n_vocab(self):
        return 4

    def get_logits(self):
        return [float(len(self.state)), float(sum(self.state)), 0.0, 0.0]


class ProtocolTests(unittest.TestCase):
    def test_rewind_preserves_head_and_discards_previous_question(self):
        head = [11, 13, 17]
        tails = [[3, 5], [7], [1, 1, 1], [2]]
        fake_numpy = SimpleNamespace(
            ctypeslib=SimpleNamespace(
                as_array=lambda ptr, shape: SimpleNamespace(
                    argmax=lambda: ptr.index(max(ptr))
                )
            )
        )
        calls = {
            "whole": [head + t for t in tails],
            "split": [v for t in tails for v in (head, t)],
            "reuse": [head, *tails],
        }
        for method, expected in calls.items():
            ctx = FakeContext()
            with patch.dict(sys.modules, {"numpy": fake_numpy}):
                result = measure(ctx, range(4), head, tails, method)
            self.assertEqual(ctx.calls, expected)
            self.assertEqual(ctx.state, head + tails[-1])
            for value, tail in zip(result, tails, strict=True):
                self.assertEqual(
                    value["logits"][:2], [len(head + tail), sum(head + tail)]
                )

    def test_build_is_excluded_from_hit_count(self):
        _, runs = load(DATA)
        data = list(cache_table(runs))
        self.assertEqual(
            sum(r["comparisons"] for r in data if r["phase"] == "hit"), 432
        )
        self.assertEqual(
            sum(r["comparisons"] for r in data if r["phase"] == "build"), 144
        )
        row = next(iter(runs["q4"]))
        runs["q4"][row[0], row[1], "reuse"][0]["logits"][0] += 1
        build, hit, *_ = cache_table(runs)
        self.assertEqual(build["identical_scores"], 71)
        self.assertEqual(hit["identical_scores"], 216)

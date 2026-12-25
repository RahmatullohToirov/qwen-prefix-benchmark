import unittest
from collections import Counter, defaultdict

from prefixlab.boundary import OFFSETS, cut
from prefixlab.design import (
    DATA,
    LETTERS,
    METHODS,
    corpus,
    gold,
    manifests,
    prefix,
    schedule,
    suffix,
)
from prefixlab.measure import encode


class DesignTests(unittest.TestCase):
    def test_corpus_matches_design(self):
        self.assertEqual((DATA / "manifests.jsonl").read_bytes(), corpus())
        self.assertEqual(len(list(manifests())), 24)
        self.assertEqual(len(set(m["id"] for m in manifests())), 24)

    def test_exact_labels_and_unique_ids(self):
        groups = defaultdict(set)
        for m in manifests():
            self.assertEqual(sorted(gold(m)), list(LETTERS))
            self.assertEqual(len({r["parcel"] for r in m["records"]}), m["size"])
            labels = Counter(r["bin"] for r in m["records"])
            self.assertEqual(labels, dict.fromkeys(LETTERS, m["size"] // 4))
            groups[m["roster"]].update(r["parcel"] for r in m["records"])
        self.assertEqual(len(set.union(*groups.values())), 4 * 28)

    def test_nested_distractors_and_translations(self):
        groups = defaultdict(list)
        for m in manifests():
            groups[m["roster"], m["lang"]].append(m)
        for (roster, lang), group in groups.items():
            for short, long in zip(group, group[1:]):
                self.assertEqual(short["queries"], long["queries"])
                self.assertEqual(gold(short), gold(long))
                self.assertEqual(
                    short["records"],
                    [r for r in long["records"] if r in short["records"]],
                )
            for a, b in zip(group, groups[roster, "uz"], strict=True):
                self.assertEqual(a["records"], b["records"])
                self.assertEqual(a["queries"], b["queries"])

    def test_gold_by_position(self):
        cells = defaultdict(list)
        for m in manifests():
            for i, c in enumerate(gold(m)):
                cells[m["lang"], m["size"], i].append(c)
        self.assertTrue(all(sorted(v) == list(LETTERS) for v in cells.values()))

    def test_inputs_are_distinct(self):
        prompts = {
            prefix(m) + suffix(m["lang"], q) for m in manifests() for q in m["queries"]
        }
        self.assertEqual(len(prompts), 96)
        self.assertTrue(all(x.endswith("<|im_start|>assistant\n") for x in prompts))

    def test_balanced_method_orders(self):
        slots = defaultdict(set)
        orders = Counter()
        tasks = list(schedule())
        self.assertEqual(len(tasks), 216)
        for i in range(0, len(tasks), 3):
            block = tasks[i : i + 3]
            self.assertEqual(len(set((t, m["id"]) for t, m, _ in block)), 1)
            order = tuple(v[2] for v in block)
            orders[order] += 1
            self.assertEqual(set(order), set(METHODS))
            for j, (_, m, method) in enumerate(block):
                slots[m["id"], method].add(j)
        self.assertEqual(len(orders), 6)
        self.assertEqual(set(orders.values()), {12})
        self.assertTrue(all(v == {0, 1, 2} for v in slots.values()))

    def test_cut_preserves_exact_input_tokens(self):
        prefix_ids = list(range(65))
        tails = [[1, 2, 3], [9, 7, 6]]
        for offset in OFFSETS:
            new, parts = cut(prefix_ids, tails, offset)
            self.assertEqual([new + p for p in parts], [prefix_ids + p for p in tails])
        for bad in (-1, True, 0, 65):
            with self.assertRaises(ValueError):
                cut(prefix_ids, tails, bad)

    def test_tokenizer_cannot_merge_across_boundary(self):
        class Fake:
            def tokenize(self, text, **kw):
                return list(text) if text.endswith(b"user") else [len(text)]

        with self.assertRaises(ValueError):
            encode(Fake(), next(manifests()))

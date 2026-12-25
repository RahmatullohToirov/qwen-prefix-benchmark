"""Recheck the published findings directly from the frozen traces.

This file deliberately avoids the analysis modules and generated tables.
New experiments belong in separate directories, outside this regression panel.
"""

from collections import Counter
from itertools import product
import json
from pathlib import Path
from statistics import median
import unittest

DATA = Path(__file__).resolve().parents[1] / "data"


def read(path):
    return json.loads((DATA / path).read_bytes())


def sessions(trace):
    records = trace["sessions"]
    result = {(r["id"], r["method"]): r["values"] for r in records}
    assert len(records) == len(result) == 192
    return result


def total(seq):
    return sum(r["elapsed_ns"][-1] for r in seq)


def choices(seq):
    return [r["ids"] for r in seq]


class Findings(unittest.TestCase):
    def test_prefill_split_and_cache_hits(self):
        hits = 0
        for model, expected in (("q4", 7), ("q8", 3)):
            trace = read(f"{model}.json")
            records = {
                (r["id"], r["method"], r["trial"]): r["values"]
                for r in trace["results"]
            }
            changes = 0
            for (key, method, trial), split in records.items():
                if method != "split":
                    continue
                for j, row in enumerate(split):
                    if trial == 0:
                        before = records[key, "whole", trial][j]["logits"]
                        after = row["logits"]
                        changes += before.index(max(before)) != after.index(max(after))
                    if j > 0:
                        hit = records[key, "reuse", trial][j]
                        self.assertEqual(hit["logits"], row["logits"])
                        self.assertEqual(hit["top"], row["top"])
                        hits += 1
            self.assertEqual(changes, expected)
        self.assertEqual(hits, 432)

    def test_session_ratios_and_cache_equivalence(self):
        counts = Counter()
        win_totals = Counter()
        ranges = {}
        for platform, prefix in (
            ("apple", ""),
            ("x64", "linux/ubuntu-24.04-"),
            ("arm", "linux/ubuntu-24.04-arm-"),
        ):
            medians = []
            for name, lang, size in product(("q4", "q8"), ("en", "uz"), (4, 28)):
                data = (
                    read(f"{prefix}{name}.json")["trace"]
                    if prefix
                    else read(f"{name}-generation.json")
                )
                panel = sessions(data)
                ratios = []
                for k in range(1, 13):
                    view = f"g{k:02}-{size:02}-{lang}"
                    whole, split, reuse, first = [
                        panel[view, m]
                        for m in ("whole", "split", "reuse", "whole_first")
                    ]
                    counts["compared"] += 1
                    ratios.append(total(whole) / total(first))
                    counts["faster"] += total(first) < total(whole)
                    win_totals[platform] += total(first) < total(reuse)
                    self.assertEqual(choices(reuse)[1:], choices(split)[1:])
                    counts["hits"] += len(reuse) - 1
                medians.append(median(ratios))
            ranges[platform] = (round(min(medians), 2), round(max(medians), 2))
        self.assertEqual(counts, {"compared": 288, "faster": 288, "hits": 864})
        self.assertEqual(win_totals, {"apple": 91, "x64": 79, "arm": 17})
        self.assertEqual(
            ranges, {"apple": (1.36, 2.26), "x64": (1.83, 3.17), "arm": (2.26, 3.31)}
        )

    def test_cross_host_output_counts(self):
        targets = {}
        for line in (DATA / "receipts.jsonl").read_bytes().splitlines():
            view = json.loads(line)
            lookup = {r["parcel"]: r["code"] for r in view["records"]}
            for j, q in enumerate(view["queries"]):
                targets[view["id"], j] = lookup[q].encode()
        self.assertEqual(len(targets), 192)
        comparisons = changed = later = 0
        prompts = set()
        verdicts = set()

        def exact(trace, ids, expected):
            answer = b"".join(bytes.fromhex(trace["pieces"][str(t)]) for t in ids[:-1])
            return ids[-1] in trace["stops"] and answer == expected

        for model in ("q4", "q8"):
            apple = read(f"{model}-generation.json")
            base = sessions(apple)
            for runner in ("ubuntu-24.04", "ubuntu-24.04-arm"):
                other = read(f"linux/{runner}-{model}.json")["trace"]
                self.assertEqual(apple["inputs"], other["inputs"])
                for (view, path), records in sessions(other).items():
                    for j, r in enumerate(records):
                        a = base[view, path][j]["ids"]
                        b = r["ids"]
                        comparisons += 1
                        if a != b:
                            changed += 1
                            later += a[0] == b[0]
                            prompts.add((view, j))
                            gold = targets[view, j]
                            if exact(apple, a, gold) != exact(other, b, gold):
                                verdicts.add((view, j))
        self.assertEqual((comparisons, changed, later), (3072, 259, 175))
        self.assertEqual((len(prompts), len(verdicts)), (47, 11))

    def test_recorded_request_count_excludes_warm_up(self):
        counts = Counter()
        for model in ("q4", "q8"):
            for folder in ("", "reversed/"):
                counts["prefill"] += sum(
                    len(r["values"]) for r in read(f"{folder}{model}.json")["results"]
                )
            counts["boundary"] += sum(
                len(r["values"]) for r in read(f"{model}-boundary.json")["runs"]
            )
            for suffix in ("generation", "crossed"):
                counts[suffix] += sum(
                    len(r["values"]) for r in read(f"{model}-{suffix}.json")["sessions"]
                )
            for host in ("ubuntu-24.04", "ubuntu-24.04-arm"):
                counts["linux"] += sum(
                    len(r["values"])
                    for r in read(f"linux/{host}-{model}.json")["trace"]["sessions"]
                )
        self.assertEqual(
            counts,
            {
                "prefill": 3456,
                "boundary": 768,
                "generation": 1536,
                "crossed": 768,
                "linux": 3072,
            },
        )
        self.assertEqual(sum(counts.values()), 9600)

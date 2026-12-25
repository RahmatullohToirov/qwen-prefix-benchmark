"""The replay must catch stale, missing and unexpected artifacts."""

from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from prefixlab.verify import PAGES, verify


class ReplayTests(unittest.TestCase):
    def setUp(self):
        temp = TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.base = Path(temp.name) / "original"
        self.out = Path(temp.name) / "new"
        for root in (self.base, self.out):
            for name in (
                "data/manifests.jsonl",
                "data/receipts.jsonl",
                "results/rows.tsv",
                *[f"docs/{f}" for f in PAGES],
            ):
                path = root / name
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_bytes(b"1\n")

    def test_same_size_changes_are_detected(self):
        self.assertEqual(verify(self.out, self.base)["tables"], 1)
        (self.out / "docs" / PAGES[-1]).write_bytes(b"2\n")
        with self.assertRaisesRegex(ValueError, "Content differs"):
            verify(self.out, self.base)
        self.assertEqual(verify(self.out, self.base, True)["explorer_files"], 0)

    def test_reference_and_replay_result_sets_must_agree(self):
        (self.base / "results/stale.tsv").write_bytes(b"")
        (self.out / "results/new.tsv").write_bytes(b"")
        with self.assertRaises(ValueError) as error:
            verify(self.out, self.base)
        self.assertIn(
            "Missing regenerated file results/stale.tsv", str(error.exception)
        )
        self.assertIn("Missing reference results/new.tsv", str(error.exception))

    def test_datasets_are_checked_in_both_modes(self):
        (self.out / "data/receipts.jsonl").write_bytes(b"3\n")
        with self.assertRaisesRegex(ValueError, "receipts.jsonl"):
            verify(self.out, self.base, True)

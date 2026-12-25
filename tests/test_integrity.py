"""Archive integrity, platform independence and download retries without network."""

import hashlib
from io import BytesIO
import os
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from prefixlab.design import DATA, ROOT
from prefixlab.measure import weights
from prefixlab.verify import verify_sources


class IntegrityTests(unittest.TestCase):
    def test_archive_inventory(self):
        self.assertEqual(verify_sources(DATA), 16)

    def test_unreported_raw_timing_and_inventory_changes(self):
        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            payload = b'{"ns":38921}\n'
            source = root / "trace.json"
            source.write_bytes(payload)
            entry = f"{hashlib.sha256(payload).hexdigest()}  trace.json\n"
            manifest = root / "SHA256SUMS.txt"
            manifest.write_text(entry, encoding="ascii")
            self.assertEqual(verify_sources(root), 1)
            source.write_bytes(payload.replace(b"38921", b"38922"))
            with self.assertRaisesRegex(ValueError, "checksum mismatch: trace.json"):
                verify_sources(root)
            source.rename(root / "other.json")
            with self.assertRaisesRegex(ValueError, "inventory differs"):
                verify_sources(root)
            for invalid in (entry + entry, "bad digest\n", ""):
                manifest.write_text(invalid, encoding="ascii")
                with self.assertRaises(ValueError):
                    verify_sources(root)

    def test_offline_import_has_no_unix_dependency(self):
        cmd = "import sys; sys.modules['resource']=None; import prefixlab.verify"
        subprocess.run([sys.executable, "-S", "-c", cmd], cwd=ROOT, check=True)

    def test_dataset_cli_ignores_default_encoding(self):
        for module, source in (
            ("design", "manifests.jsonl"),
            ("receipts", "receipts.jsonl"),
        ):
            raw = subprocess.check_output(
                [sys.executable, "-S", "-m", f"prefixlab.{module}"],
                cwd=ROOT,
                env={**os.environ, "PYTHONIOENCODING": "ascii"},
            )
            self.assertEqual(raw, (DATA / source).read_bytes())


class DownloadTests(unittest.TestCase):
    def test_corrupt_or_interrupted_download_can_be_retried(self):
        data = b"verified test weights"
        spec = ("sample.gguf", hashlib.sha256(data).hexdigest())
        for bad, failure in [
            (BytesIO(b"partial"), ValueError),
            (TimeoutError("timeout"), TimeoutError),
        ]:
            with (
                self.subTest(failure=failure),
                TemporaryDirectory() as d,
                patch.dict("prefixlab.measure.WEIGHTS", {"sample": spec}),
                patch(
                    "prefixlab.measure.urlopen", side_effect=[bad, BytesIO(data)]
                ) as fetch,
            ):
                folder = Path(d)
                with self.assertRaises(failure):
                    weights("sample", folder, True)
                self.assertEqual(list(folder.iterdir()), [])
                file = weights("sample", folder, True)
                self.assertEqual(file.read_bytes(), data)
                self.assertEqual(weights("sample", folder, True), file)
                self.assertEqual(fetch.call_count, 2)

    def test_preexisting_invalid_weights_are_preserved(self):
        with TemporaryDirectory() as d, patch("prefixlab.measure.urlopen") as fetch:
            from prefixlab.design import WEIGHTS

            path = Path(d) / WEIGHTS["q4"][0]
            path.write_bytes(b"existing")
            with self.assertRaises(ValueError):
                weights("q4", Path(d), True)
            fetch.assert_not_called()
            self.assertEqual(path.read_bytes(), b"existing")

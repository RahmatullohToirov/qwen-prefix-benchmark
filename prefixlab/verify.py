"""Rebuild both datasets, all published tables and all explorer data offline."""

import argparse
import json
from pathlib import Path
from tempfile import TemporaryDirectory

from . import checks, compare, design, generation, receipts, report, templates
from .design import DATA, ROOT

PAGES = (
    "data.js",
    "checks.js",
    "generation-data.js",
    "crossed-data.js",
    "platforms-data.js",
)


def rebuild(destination):
    data = destination / "data"
    results = destination / "results"
    docs = destination / "docs"
    data.mkdir(parents=True)
    (data / "manifests.jsonl").write_bytes(design.corpus())
    (data / "receipts.jsonl").write_bytes(receipts.corpus())
    report.build(DATA, results, docs / PAGES[0])
    checks.build(DATA, results, docs / PAGES[1])
    generation.build(DATA, results, docs / PAGES[2])
    templates.build(DATA, results, docs / PAGES[3])
    compare.build(DATA, DATA / "linux", results, docs / PAGES[4])


def result_files(folder):
    return {
        p.name for p in folder.iterdir() if p.is_file() and not p.name.startswith(".")
    }


def verify(destination, reference=ROOT, tables_only=False):
    expected = result_files(reference / "results")
    produced = result_files(destination / "results")
    paths = [Path("data") / f for f in ("manifests.jsonl", "receipts.jsonl")]
    paths.extend(Path("results") / name for name in sorted(expected | produced))
    if not tables_only:
        paths.extend(Path("docs") / name for name in PAGES)
    failures = []
    for key in paths:
        saved = reference / key
        actual = destination / key
        if not saved.is_file():
            failures.append(f"Missing reference {key}")
        elif not actual.is_file():
            failures.append(f"Missing regenerated file {key}")
        elif saved.read_bytes() != actual.read_bytes():
            failures.append(f"Content differs for {key}")
    if failures:
        raise ValueError("\n".join(failures))
    return dict(
        datasets=2,
        tables=len(expected),
        explorer_files=0 if tables_only else len(PAGES),
    )


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--keep", type=Path, help="Keep rebuilt files in a new directory"
    )
    parser.add_argument(
        "--tables-only",
        action="store_true",
        help="Skip browser file comparisons for the data-only archive",
    )
    parser.add_argument(
        "--json", action="store_true", help="Print the verification counts as JSON"
    )
    args = parser.parse_args()
    try:
        with TemporaryDirectory(prefix="prefix-lab-") as tmp:
            destination = Path(tmp)
            if args.keep is not None:
                destination = args.keep
                destination.mkdir(parents=True, exist_ok=False)
            rebuild(destination)
            counts = verify(destination, tables_only=args.tables_only)
    except (ValueError, OSError, KeyError, TypeError) as error:
        parser.exit(1, f"Verification failed: {error}\n")
    if args.json:
        print(json.dumps(counts))
    else:
        print(
            f"Byte-for-byte match: {counts['datasets']} datasets, {counts['tables']} result files, {counts['explorer_files']} explorer files."
        )


if __name__ == "__main__":
    main()

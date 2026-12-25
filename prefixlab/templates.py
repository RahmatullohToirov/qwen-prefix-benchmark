"""Measure strict completion and diagnostic code presence for crossed templates."""

import argparse
from itertools import product
import json
from pathlib import Path
import re

from .crossed import EXTENDED, schedule
from .design import DATA, LANGS, ROOT, WEIGHTS, compact, digest
from .generation import VIEWS, classify, decode, gold, load, validate_output
from .receipts import LIMIT
from .report import unique, write_table


def contains(text, code):
    # Do not give credit here for fragments of a longer alphanumeric code.
    return bool(re.search(r"(?<!\w)" + re.escape(code) + r"(?!\w)", text))


def inspect(raw, model, source, base, sessions):
    if (
        raw["model"] != model
        or raw["limit"] != EXTENDED
        or raw["baseline"] != digest(source)
    ):
        raise ValueError("Mismatched template follow-up")
    stops = set(base["stops"])
    pieces = raw["pieces"]
    used = set()
    for k, v in pieces.items():
        if not re.fullmatch("(?:[0-9a-f]{2})+", v) or base["pieces"].get(k, v) != v:
            raise ValueError("Inconsistent token bytes")
    for row, (s, q) in zip(raw["sessions"], schedule(), strict=True):
        if (row["system"], row["query"]) != (s, q) or len(row["values"]) != 4:
            raise ValueError("Incorrect template pairing or order")
        m = VIEWS[s]
        for j, item in enumerate(row["values"]):
            validate_output(item, base["vocab"], stops, EXTENDED)
            ids = item["ids"]
            used.update(ids)
            ended = ids[-1] in stops
            text = decode(ids[:-1] if ended else ids, pieces).decode(errors="replace")
            code = gold(m, j)
            short_stop = ended and len(ids) <= LIMIT
            yield dict(
                model=model,
                system=m["lang"],
                question=VIEWS[q]["lang"],
                view=s,
                index=j + 1,
                parcel=m["queries"][j],
                expected=code,
                output_json=compact(text),
                steps=len(ids),
                outcome=classify(m, j, text, ended),
                exact8=int(short_stop and text == code),
                contains_code=int(contains(text, code)),
                echo=int(ended and text == str(m["queries"][j])),
                replay=int(ids[:LIMIT] == sessions[s, "whole"][j]["ids"])
                if s == q
                else "NA",
            )
    if set(map(str, used)) != pieces.keys():
        raise ValueError("Unexpected token dictionary")


def summary(rows):
    for model, system, query in product(WEIGHTS, LANGS, LANGS):
        part = [
            r
            for r in rows
            if (r["model"], r["system"], r["question"]) == (model, system, query)
        ]
        yield dict(
            model=model,
            system=system,
            question=query,
            questions=len(part),
            exact8=sum(r["exact8"] for r in part),
            exact24=sum(r["outcome"] == "exact" for r in part),
            contains_code=sum(r["contains_code"] for r in part),
            echo=sum(r["echo"] for r in part),
            limit=sum(r["outcome"] == "limit" for r in part),
            replay_matches=sum(r["replay"] == 1 for r in part)
            if system == query
            else "NA",
        )


def build(folder, output, site):
    base, runs = load(folder)
    rows = []
    for model in WEIGHTS:
        source = (folder / f"{model}-generation.json").read_bytes()
        raw = json.loads(
            (folder / f"{model}-crossed.json").read_text(encoding="utf-8"),
            object_pairs_hook=unique,
        )
        rows.extend(inspect(raw, model, source, base[model], runs[model]))
    rows.sort(key=lambda r: (r["model"], r["view"], r["question"], r["index"]))
    cells = list(summary(rows))
    output.mkdir(parents=True, exist_ok=True)
    write_table(output / "templates.tsv", cells)
    write_table(output / "template-answers.tsv", rows)
    examples = {m: {} for m in WEIGHTS}
    for r in rows:
        item = dict(
            output=json.loads(r["output_json"]),
            kind=r["outcome"],
            contains=bool(r["contains_code"]),
        )
        examples[r["model"]].setdefault(r["view"], {}).setdefault(
            r["question"], []
        ).append(item)
    site.parent.mkdir(exist_ok=True, parents=True)
    site.write_text(
        "const crossed = " + compact(dict(summary=cells, examples=examples)) + ";\n",
        encoding="utf-8",
        newline="\n",
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--data", type=Path, default=DATA)
    parser.add_argument("--output", type=Path, default=ROOT / "reproduced/results")
    parser.add_argument(
        "--site", type=Path, default=ROOT / "reproduced/docs/crossed-data.js"
    )
    args = parser.parse_args()
    build(args.data, args.output, args.site)

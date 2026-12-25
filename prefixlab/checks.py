"""Additional measurements triggered by the first run. Never pool their timings."""

import argparse
from pathlib import Path
import json
from itertools import product
from statistics import median

from .boundary import OFFSETS
from .design import (
    DATA,
    LANGS,
    METHODS,
    ROOT,
    ROUNDS,
    SIZES,
    WEIGHTS,
    compact,
    digest,
    gold,
)
from .report import (
    BOARDS,
    delta,
    load,
    speed_table,
    timings,
    unique,
    validate,
    validate_values,
    winner,
    write_table,
)


def read_boundaries(folder, name, base):
    data = json.loads(
        (folder / f"{name}-boundary.json").read_text(encoding="utf-8"),
        object_pairs_hook=unique,
    )
    if data["model"] != name or data["baseline"] != digest(
        (folder / f"{name}.json").read_bytes()
    ):
        raise ValueError("Boundary experiment uses different source measurements")
    return decode_boundaries(data["runs"], base)


def decode_boundaries(entries, base):
    result = {}
    for row in entries:
        key = row["id"], row["offset"]
        if type(key[1]) is not int or key in result:
            raise ValueError("Duplicate or invalid boundary condition")
        validate_values(row["values"], base["letter_ids"])
        result[key] = row["values"]
    if result.keys() != set(product(BOARDS, (*OFFSETS, 0))):
        raise ValueError("Incomplete boundary experiment")
    return result


def inspect_cuts(model, runs, extra):
    for key, m in BOARDS.items():
        for i, q in enumerate(m["queries"]):
            whole = runs[key, 0, "whole"][i]
            split = runs[key, 0, "split"][i]
            for offset in (0, *OFFSETS):
                item = extra[key, offset][i]
                yield dict(
                    model=model,
                    manifest=key,
                    question=i + 1,
                    parcel=q,
                    label=gold(m)[i],
                    earlier_tokens=offset,
                    protocol="reversed_reuse" if offset == 0 else "fresh_split",
                    whole=winner(whole),
                    split=winner(split),
                    observed=winner(item),
                    delta_from_split=round(delta(split, item), 10),
                    exact_split=int(split["logits"] == item["logits"]),
                    same_top_id=int(split["top"] == item["top"]),
                )


def sensitivity_table(rows):
    for model, offset in product(WEIGHTS, (0, *OFFSETS)):
        selected = [
            r for r in rows if r["model"] == model and r["earlier_tokens"] == offset
        ]
        yield dict(
            model=model,
            earlier_tokens=offset,
            protocol=selected[0]["protocol"],
            questions=len(selected),
            correct=sum(r["observed"] == r["label"] for r in selected),
            changes_from_whole=sum(r["whole"] != r["observed"] for r in selected),
            changes_from_split=sum(r["split"] != r["observed"] for r in selected),
            exact_split=sum(r["exact_split"] for r in selected),
            same_top_id=sum(r["same_top_id"] for r in selected),
            max_delta=max(r["delta_from_split"] for r in selected),
        )


def difference_by_model(runs, lang, size, key):
    eligible = [
        m["id"] for m in BOARDS.values() if m["lang"] == lang and m["size"] == size
    ]
    ratios = []
    for manifest in eligible:
        a, b = (median(timings(runs[q], manifest, 4)[key]) for q in ("q4", "q8"))
        ratios.append(a / b)
    return round(median(ratios), 6)


def compare_visits(baseline, confirm):
    for lang, size, method in product(LANGS, SIZES, METHODS):
        a, b = [difference_by_model(v, lang, size, method) for v in (baseline, confirm)]
        yield dict(
            language=lang,
            rows=size,
            method=method,
            initial_q4_over_q8=a,
            reverse_q4_over_q8=b,
            same_faster_model=int((a - 1) * (b - 1) > 0),
        )


def verify_repeat(folder, raw):
    repeat = {}
    for name in WEIGHTS:
        extra = json.loads(
            (folder / "reversed" / f"{name}.json").read_text(encoding="utf-8"),
            object_pairs_hook=unique,
        )
        for k in ("tokens", "letter_ids", "file_bytes"):
            if extra[k] != raw[name][k]:
                raise ValueError(f"Repeat differs on {k}")
        for k in (
            "os",
            "machine",
            "runtime",
            "threads",
            "context",
            "gpu_layers",
            "python",
            "numpy",
        ):
            if extra["host"][k] != raw[name]["host"][k]:
                raise ValueError(f"Repeat differs on {k}")
        repeat[name] = validate(extra, name)
    return repeat


def replication_table(raw, baseline, repeat):
    first = list(speed_table(raw, baseline))
    second = list(speed_table(raw, repeat))
    for a, b in zip(first, second, strict=True):
        yield dict(
            model=a["model"],
            language=a["language"],
            rows=a["rows"],
            requests=a["requests"],
            initial=a["whole_over_reuse"],
            reverse=b["whole_over_reuse"],
            consistent=int(
                (a["whole_over_reuse"] - 1) * (b["whole_over_reuse"] - 1) > 0
            ),
        )


def outputs(baseline, repeat):
    for name, method in product(WEIGHTS, METHODS):
        pairs = [
            (a, b)
            for key in BOARDS
            for t in range(ROUNDS)
            for a, b in zip(
                baseline[name][key, t, method],
                repeat[name][key, t, method],
                strict=True,
            )
        ]
        yield dict(
            model=name,
            method=method,
            comparisons=len(pairs),
            exact=sum(x["logits"] == y["logits"] for x, y in pairs),
            changed=sum(winner(x) != winner(y) for x, y in pairs),
            max_delta=round(max(delta(x, y) for x, y in pairs), 9),
        )


def build(folder, output, site):
    raw, baseline = load(folder)
    repeat = verify_repeat(folder, raw)
    cuts = [
        r
        for name in WEIGHTS
        for r in inspect_cuts(
            name, baseline[name], read_boundaries(folder, name, raw[name])
        )
    ]
    sensitivity = list(sensitivity_table(cuts))
    visits = list(compare_visits(baseline, repeat))
    replication = list(replication_table(raw, baseline, repeat))
    repeat_logits = list(outputs(baseline, repeat))
    output.mkdir(exist_ok=True, parents=True)
    for name, rows in (
        ("boundaries", cuts),
        ("sensitivity", sensitivity),
        ("replication", replication),
        ("model-order", visits),
        ("repeat-logits", repeat_logits),
    ):
        write_table(output / f"{name}.tsv", rows)
    site.parent.mkdir(exist_ok=True, parents=True)
    # Matrix order is the unmodified split followed by three earlier splits.
    mapping = {
        key: {
            name: [
                [
                    winner(baseline[name][key, 0, "whole"][i]),
                    winner(baseline[name][key, 0, "split"][i]),
                ]
                + [
                    r["observed"]
                    for r in cuts
                    if r["model"] == name
                    and r["manifest"] == key
                    and r["question"] == i + 1
                    and r["earlier_tokens"] > 0
                ]
                for i in range(4)
            ]
            for name in WEIGHTS
        }
        for key in BOARDS
    }
    site.write_text(
        "const checkData = "
        + compact(dict(cuts=mapping, replication=replication))
        + ";\n",
        encoding="utf-8",
        newline="\n",
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--data", type=Path, default=DATA)
    parser.add_argument("--output", type=Path, default=ROOT / "reproduced/results")
    parser.add_argument("--site", type=Path, default=ROOT / "reproduced/docs/checks.js")
    args = parser.parse_args()
    build(args.data, args.output, args.site)

"""Validate receipt traces and replay generation quality and paired timings offline."""

import argparse
from collections import Counter
from itertools import product
import json
from pathlib import Path
import re
from statistics import median

from .design import CONTEXT, DATA, LANGS, ROOT, THREADS, WEIGHTS, compact, digest
from .receipts import LIMIT, PATHS, ROWS, corpus, panels, prompt, question, schedule
from .report import positive, unique, write_table

VIEWS = {m["id"]: m for m in panels()}
ERRORS = ("exact", "other_row", "unknown_code", "format", "limit")
PAIRS = (
    ("whole", "split"),
    ("split", "reuse"),
    ("whole", "whole_first"),
    ("reuse", "whole_first"),
)


def gold(m, j):
    return next(r["code"] for r in m["records"] if r["parcel"] == m["queries"][j])


def classify(m, j, text, stopped):
    if not stopped:
        return "limit"
    if text == gold(m, j):
        return "exact"
    if any(r["code"] == text for r in m["records"]):
        return "other_row"
    if re.fullmatch("[A-D]-[0-9]{3}", text):
        return "unknown_code"
    return "format"


def decode(ids, pieces):
    return b"".join(bytes.fromhex(pieces[str(k)]) for k in ids)


def valid_ids(ids, vocab):
    return isinstance(ids, list) and all(type(v) is int and 0 <= v < vocab for v in ids)


def validate_output(value, vocab, stops, limit=LIMIT):
    ids, marks, ready = value["ids"], value["elapsed_ns"], value["ready_ns"]
    if (
        not valid_ids(ids, vocab)
        or not 1 <= len(ids) <= limit
        or any(k in stops for k in ids[:-1])
        or (len(ids) < limit and ids[-1] not in stops)
        or len(marks) != len(ids)
        or not positive(ready)
        or not all(positive(t) for t in marks)
        or any(a >= b for a, b in zip([ready] + marks, marks))
    ):
        raise ValueError("Invalid decode length, termination or token timestamps")


def validate(raw, model):
    host = raw["host"]
    vocab = raw["vocab"]
    if (
        raw["model"] != model
        or raw["sha256"] != WEIGHTS[model][1]
        or raw["dataset"] != digest(corpus())
        or raw["limit"] != LIMIT
        or host["threads"] != THREADS
        or host["runtime"] != "0.3.16"
        or host["context"] != CONTEXT
        or host["gpu_layers"] != 0
        or not positive(vocab)
        or not valid_ids(raw["stops"], vocab)
        or not raw["stops"]
        or raw["stops"] != sorted(set(raw["stops"]))
    ):
        raise ValueError("Unexpected model or generation settings")
    pieces = raw["pieces"]
    stops = set(raw["stops"])
    inputs = raw["inputs"]
    if inputs.keys() != VIEWS.keys():
        raise ValueError("Missing input view")
    used = set()
    for key, m in VIEWS.items():
        head = inputs[key]["prefix"]
        tails = inputs[key]["tails"]
        if (
            not valid_ids(head, vocab)
            or len(head) != 34 + 10 * m["rows"]
            or len(tails) != 4
            or not all(valid_ids(t, vocab) and len(t) == 13 for t in tails)
        ):
            raise ValueError("Unequal token budget or invalid input IDs")
        for t, q in zip(tails, m["queries"], strict=True):
            used.update(head + t)
            if (
                decode(head, pieces) != prompt(m).encode()
                or decode(t, pieces) != question(m, q).encode()
            ):
                raise ValueError("Input token bytes differ from prompt")
    sessions = {}
    for row, (m, path) in zip(raw["sessions"], schedule(), strict=True):
        if row["id"] != m["id"] or row["method"] != path or len(row["values"]) != 4:
            raise ValueError("Unexpected session order or length")
        values = []
        for j, v in enumerate(row["values"]):
            validate_output(v, vocab, stops)
            ids = v["ids"]
            used.update(ids)
            ended = ids[-1] in stops
            text = decode(ids[:-1] if ended else ids, pieces).decode(errors="replace")
            values.append(dict(**v, output=text, kind=classify(m, j, text, ended)))
        sessions[m["id"], path] = values
    if set(map(str, used)) != pieces.keys() or any(
        not re.fullmatch("(?:[0-9a-f]{2})+", v) for v in pieces.values()
    ):
        raise ValueError("Unreferenced or malformed token piece")
    return sessions


def load(folder):
    if (folder / "receipts.jsonl").read_bytes() != corpus():
        raise ValueError("Receipt data differ from generator")
    raw = {
        name: json.loads(
            (folder / f"{name}-generation.json").read_text(encoding="utf-8"),
            object_pairs_hook=unique,
        )
        for name in WEIGHTS
    }
    runs = {name: validate(v, name) for name, v in raw.items()}
    a, b = raw.values()
    for field in ("inputs", "host", "vocab", "stops"):
        if a[field] != b[field]:
            raise ValueError(f"Format mismatch on {field}")
    for key in a["pieces"].keys() & b["pieces"].keys():
        if a["pieces"][key] != b["pieces"][key]:
            raise ValueError("Token bytes differ across formats")
    return raw, runs


def latencies(session):
    return (
        sum(v["ready_ns"] for v in session),
        sum(v["elapsed_ns"][-1] for v in session),
    )


def paired_summary(whole, times):
    if not whole or len(whole) != len(times):
        raise ValueError("Require paired lists")
    ratios = [x / y for x, y in zip(whole, times, strict=True)]
    return round(median(ratios), 6), sum(r > 1 for r in ratios)


def cells(runs):
    for model, lang, n, method in product(WEIGHTS, LANGS, ROWS, PATHS):
        views = [
            m["id"] for m in VIEWS.values() if m["lang"] == lang and m["rows"] == n
        ]
        panel = runs[model]
        outcomes = [v for key in views for v in panel[key, method]]
        errors = Counter(v["kind"] for v in outcomes)
        row = dict(
            model=model,
            language=lang,
            rows=n,
            method=method,
            lists=len(views),
            questions=len(outcomes),
            **{k: errors[k] for k in ERRORS},
            steps=sum(len(v["ids"]) for v in outcomes),
        )

        def times(path):
            return [latencies(panel[key, path]) for key in views]

        for j, phase in enumerate(("prefill", "total")):
            whole = [v[j] for v in times("whole")]
            tested = [v[j] for v in times(method)]
            ratio, wins = paired_summary(whole, tested)
            row[phase + "_ms"] = round(median(tested) / 1e6, 4)
            row[phase + "_speedup"] = ratio
            row[phase + "_wins"] = wins
        yield row


def policy_pairs(runs):
    """Pair the two reuse policies list by list, including the cache build."""
    for model, panel in runs.items():
        for key, m in VIEWS.items():
            a, b = panel[key, "reuse"], panel[key, "whole_first"]
            left, right = latencies(a)[1], latencies(b)[1]
            yield dict(
                model=model,
                language=m["lang"],
                rows=m["rows"],
                view=key,
                split_first_ns=left,
                whole_first_ns=right,
                speedup=round(left / right, 6),
                whole_first_faster=int(right < left),
                same_sequences=int(
                    all(x["ids"] == y["ids"] for x, y in zip(a, b, strict=True))
                ),
            )


def policy_summary(pairs):
    for model, lang, n in product(WEIGHTS, LANGS, ROWS):
        cell = [
            r
            for r in pairs
            if (r["model"], r["language"], r["rows"]) == (model, lang, n)
        ]
        ratios = [r["split_first_ns"] / r["whole_first_ns"] for r in cell]
        matched = [v for v, r in zip(ratios, cell, strict=True) if r["same_sequences"]]
        yield dict(
            model=model,
            language=lang,
            rows=n,
            lists=len(cell),
            wins=sum(v > 1 for v in ratios),
            speedup=round(median(ratios), 6),
            matched_lists=len(matched),
            matched_wins=sum(v > 1 for v in matched),
            matched_speedup=round(median(matched), 6) if matched else "",
        )


def details(runs):
    for model, m, path, j in product(WEIGHTS, VIEWS.values(), PATHS, range(4)):
        v = runs[model][m["id"], path][j]
        yield dict(
            model=model,
            view=m["id"],
            method=path,
            question=j + 1,
            parcel=m["queries"][j],
            expected=gold(m, j),
            output_json=compact(v["output"]),
            outcome=v["kind"],
            steps=len(v["ids"]),
            prefill_ns=v["ready_ns"],
            first_choice_ns=v["elapsed_ns"][0],
            total_ns=v["elapsed_ns"][-1],
        )


def contrasts(runs):
    for model, (a, b), phase in product(WEIGHTS, PAIRS, ("first", "later")):
        indices = [0] if phase == "first" else [1, 2, 3]
        pairs = [
            (runs[model][key, a][j], runs[model][key, b][j])
            for key, j in product(VIEWS, indices)
        ]
        yield dict(
            model=model,
            left=a,
            right=b,
            requests=phase,
            n=len(pairs),
            first_id_changes=sum(x["ids"][0] != y["ids"][0] for x, y in pairs),
            sequence_changes=sum(x["ids"] != y["ids"] for x, y in pairs),
            gained=sum(x["kind"] != "exact" and y["kind"] == "exact" for x, y in pairs),
            lost=sum(x["kind"] == "exact" and y["kind"] != "exact" for x, y in pairs),
        )


def payload(raw, runs, rows, policies):
    views = []
    for key, m in VIEWS.items():
        queries = []
        for j, q in enumerate(m["queries"]):
            results = {
                model: {path: runs[model][key, path][j] for path in PATHS}
                for model in WEIGHTS
            }
            queries.append(
                dict(
                    parcel=q, tail=question(m, q), expected=gold(m, j), results=results
                )
            )
        views.append(
            dict(
                id=key,
                list=m["list"],
                lang=m["lang"],
                rows=m["rows"],
                head=prompt(m),
                queries=queries,
            )
        )
    return dict(
        summary=rows,
        views=views,
        limit=LIMIT,
        stops=raw["q4"]["stops"],
        policies=policies,
    )


def build(folder, output, site):
    raw, runs = load(folder)
    summary = list(cells(runs))
    output.mkdir(exist_ok=True, parents=True)
    write_table(output / "generation.tsv", summary)
    pairs = list(policy_pairs(runs))
    policies = list(policy_summary(pairs))
    write_table(output / "policy-pairs.tsv", pairs)
    write_table(output / "policies.tsv", policies)
    write_table(output / "generation-answers.tsv", list(details(runs)))
    write_table(output / "generation-pairs.tsv", list(contrasts(runs)))
    site.parent.mkdir(exist_ok=True, parents=True)
    site.write_text(
        "const generation = " + compact(payload(raw, runs, summary, policies)) + ";\n",
        encoding="utf-8",
        newline="\n",
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--data", type=Path, default=DATA)
    parser.add_argument("--output", type=Path, default=ROOT / "reproduced/results")
    parser.add_argument(
        "--site", type=Path, default=ROOT / "reproduced/docs/generation-data.js"
    )
    args = parser.parse_args()
    build(args.data, args.output, args.site)

"""Validate the recorded CPU runs and reconstruct the public experiment offline."""

import argparse
import csv
import json
import math
import re
from collections import Counter
from itertools import product
from pathlib import Path
from statistics import median

from .design import (
    CONTEXT,
    DATA,
    LANGS,
    LETTERS,
    METHODS,
    ROOT,
    ROUNDS,
    ROSTERS,
    SIZES,
    THREADS,
    WEIGHTS,
    compact,
    corpus,
    digest,
    gold,
    manifests,
    prefix,
    prompts_digest,
    schedule,
    suffix,
)

BOARDS = {m["id"]: m for m in manifests()}


def unique(pairs):
    result = dict(pairs)
    if len(result) != len(pairs):
        raise ValueError("Duplicate JSON field")
    return result


def positive(v):
    return type(v) is int and v > 0


def validate_values(values, ids):
    if len(values) != 4:
        raise ValueError("Incomplete session")
    for value in values:
        logits = value["logits"]
        if (
            not positive(value["ns"])
            or type(value["top"]) is not int
            or value["top"] < 0
            or len(logits) != 4
            or not all(type(v) in (float, int) and math.isfinite(v) for v in logits)
        ):
            raise ValueError("Invalid timing, token or logit")
        if value["top"] in ids and logits[ids.index(value["top"])] != max(logits):
            raise ValueError("Vocabulary winner contradicts candidate scores")


def validate(raw, name):
    host = raw["host"]
    if (
        raw["model"] != name
        or raw["sha256"] != WEIGHTS[name][1]
        or raw["dataset"] != digest(corpus())
        or raw["prompts"] != prompts_digest()
        or not positive(raw["file_bytes"])
        or host["runtime"] != "0.3.16"
        or host["threads"] != THREADS
        or host["context"] != CONTEXT
        or host["gpu_layers"] != 0
        or not math.isfinite(host["peak_process_mib"])
        or host["peak_process_mib"] <= 0
    ):
        raise ValueError("Invalid runtime, weights or protocol")
    ids = raw["letter_ids"]
    if len(ids) != 4 or len(set(ids)) != 4 or not all(positive(i) for i in ids):
        raise ValueError("Expected four distinct answer token IDs")
    if raw["tokens"].keys() != BOARDS.keys():
        raise ValueError("Missing manifest tokenization")
    for info in raw["tokens"].values():
        tails = info["tails"]
        if (
            not positive(info["prefix"])
            or len(tails) != 4
            or not all(positive(t) and t + info["prefix"] < CONTEXT for t in tails)
            or not re.fullmatch("[0-9a-f]{64}", info["digest"])
        ):
            raise ValueError("Invalid tokenization")
    result = {}
    for row, (trial, m, method) in zip(raw["results"], schedule(), strict=True):
        key = (m["id"], trial, method)
        if (row["id"], row["trial"], row["method"]) != key or type(
            row["trial"]
        ) is not int:
            raise ValueError("Unexpected method, order or trial")
        validate_values(row["values"], ids)
        result[key] = row["values"]
    return result


def load(folder):
    if (folder / "manifests.jsonl").read_bytes() != corpus():
        raise ValueError("Manifests differ from the deterministic design")
    raw = {
        n: json.loads(
            (folder / f"{n}.json").read_text(encoding="utf-8"), object_pairs_hook=unique
        )
        for n in WEIGHTS
    }
    runs = {n: validate(v, n) for n, v in raw.items()}
    for field in ("tokens", "letter_ids"):
        if raw["q4"][field] != raw["q8"][field]:
            raise ValueError("Tokenization differs across models")
    return raw, runs


def winner(value):
    scores = value["logits"]
    top = max(scores)
    return LETTERS[scores.index(top)] if scores.count(top) == 1 else "tie"


def delta(a, b):
    return max(abs(u - v) for u, v in zip(a["logits"], b["logits"], strict=True))


def timings(sessions, key, count):
    return {
        method: [
            sum(v["ns"] for v in sessions[key, t, method][:count])
            for t in range(ROUNDS)
        ]
        for method in METHODS
    }


def median_ratio(values, base):
    return median(a / b for a, b in zip(values[base], values["reuse"], strict=True))


def speed_table(raw, runs):
    for model, lang, size, count in product(WEIGHTS, LANGS, SIZES, range(1, 5)):
        ids = [
            m["id"] for m in BOARDS.values() if m["size"] == size and m["lang"] == lang
        ]
        timings_by_id = [timings(runs[model], key, count) for key in ids]
        # Three paired trials -> one median per roster -> one median per cell.
        ratios = [median_ratio(v, "whole") for v in timings_by_id]
        jackknife = [median(ratios[:i] + ratios[i + 1 :]) for i in range(ROSTERS)]
        costs = {
            method + "_ms": round(
                median(median(v[method]) for v in timings_by_id) / 1e6, 4
            )
            for method in METHODS
        }
        tokens = [raw[model]["tokens"][key] for key in ids]
        original = sum(v["prefix"] * count + sum(v["tails"][:count]) for v in tokens)
        saved = sum(v["prefix"] * (count - 1) for v in tokens)
        yield dict(
            model=model,
            language=lang,
            rows=size,
            requests=count,
            **costs,
            whole_over_reuse=round(median(ratios), 6),
            split_over_reuse=round(
                median(median_ratio(v, "split") for v in timings_by_id), 6
            ),
            omit_one_low=round(min(jackknife), 6),
            omit_one_high=round(max(jackknife), 6),
            wins=sum(s > 1 for s in ratios),
            tokens_avoided=round(saved / original, 6),
        )


def audit_table(raw, runs):
    for key, m in BOARDS.items():
        info = raw["q4"]["tokens"][key]
        for j, parcel in enumerate(m["queries"]):
            row = dict(
                manifest=key,
                language=m["lang"],
                rows=m["size"],
                roster=m["roster"],
                question=j + 1,
                parcel=parcel,
                gold=gold(m)[j],
                prefix=info["prefix"],
                suffix=info["tails"][j],
            )
            for model, panel in runs.items():
                for method in METHODS:
                    trials = [panel[key, i, method][j] for i in range(ROUNDS)]
                    item = trials[0]
                    tag = f"{model}_{method}"
                    row[tag] = winner(item)
                    row[tag + "_top"] = item["top"]
                    row[tag + "_repeat_change"] = int(
                        any(winner(v) != winner(item) for v in trials)
                    )
                    row[tag + "_median_ms"] = round(
                        median(v["ns"] for v in trials) / 1e6, 4
                    )
            yield row


def comparison(left, right, left_method, right_method):
    counts = Counter()
    largest = 0
    for key, m in BOARDS.items():
        for t in range(ROUNDS):
            for j, (a, b) in enumerate(
                zip(left[key, t, left_method], right[key, t, right_method], strict=True)
            ):
                counts["measurements"] += 1
                counts["exact"] += a["logits"] == b["logits"]
                counts["choice_changed"] += winner(a) != winner(b)
                counts["vocabulary_changed"] += a["top"] != b["top"]
                largest = max(largest, delta(a, b))
                if t == 0:
                    label = gold(m)[j]
                    counts["gained"] += winner(a) != label and winner(b) == label
                    counts["lost"] += winner(a) == label and winner(b) != label
                    counts["switch"] += winner(a) != winner(b)
    return dict(**counts, max_delta=round(largest, 9))


def cache_table(runs):
    """Report actual hits separately from the first request that builds the cache."""
    for name, panel in runs.items():
        for phase, indices in (("build", [0]), ("hit", [1, 2, 3])):
            pairs = [
                (panel[key, t, "split"][j], panel[key, t, "reuse"][j])
                for key, t, j in product(BOARDS, range(ROUNDS), indices)
            ]
            yield dict(
                model=name,
                phase=phase,
                comparisons=len(pairs),
                identical_scores=sum(a["logits"] == b["logits"] for a, b in pairs),
                same_top_id=sum(a["top"] == b["top"] for a, b in pairs),
                same_choice=sum(winner(a) == winner(b) for a, b in pairs),
                max_delta=round(max(delta(a, b) for a, b in pairs), 9),
            )


def metrics(raw, runs, audit):
    stats = {}
    for name, values in runs.items():
        scores = {}
        for method in METHODS:
            field = name + "_" + method
            scores[method] = dict(
                correct=sum(r[field] == r["gold"] for r in audit),
                english=sum(
                    r[field] == r["gold"] for r in audit if r["language"] == "en"
                ),
                uzbek=sum(
                    r[field] == r["gold"] for r in audit if r["language"] == "uz"
                ),
                top_correct=sum(
                    r[field + "_top"]
                    == raw[name]["letter_ids"][LETTERS.index(r["gold"])]
                    for r in audit
                ),
                unstable=sum(r[field + "_repeat_change"] for r in audit),
                ties=sum(r[field] == "tie" for r in audit),
            )
        stats[name] = dict(
            file_mib=round(raw[name]["file_bytes"] / 2**20, 2),
            scores=scores,
            whole_to_split=comparison(values, values, "whole", "split"),
            split_to_reuse=comparison(values, values, "split", "reuse"),
            whole_to_reuse=comparison(values, values, "whole", "reuse"),
        )
    stats["q8_to_q4"] = comparison(runs["q8"], runs["q4"], "whole", "whole")
    return stats


def write_table(path, rows):
    with path.open("w", encoding="utf-8", newline="") as f:
        writer = csv.DictWriter(
            f, fieldnames=rows[0].keys(), delimiter="\t", lineterminator="\n"
        )
        writer.writeheader()
        writer.writerows(rows)


def web_payload(raw, runs, speed, stats):
    cards = []
    for key, m in BOARDS.items():
        questions = []
        for j, q in enumerate(m["queries"]):
            answers = {}
            for name, panel in runs.items():
                answers[name] = {
                    method: [panel[key, t, method][j] for t in range(ROUNDS)]
                    for method in METHODS
                }
            questions.append(
                dict(
                    parcel=q,
                    expected=gold(m)[j],
                    tail=suffix(m["lang"], q),
                    answers=answers,
                )
            )
        cards.append(
            dict(
                **m,
                head=prefix(m),
                questions=questions,
                tokens=raw["q4"]["tokens"][key],
            )
        )
    return dict(
        speed=speed,
        metrics=stats,
        cards=cards,
        letter_ids=raw["q4"]["letter_ids"],
        hosts={m: r["host"] for m, r in raw.items()},
    )


def build(folder, output, site):
    raw, runs = load(folder)
    speed = list(speed_table(raw, runs))
    audit = list(audit_table(raw, runs))
    stats = metrics(raw, runs, audit)
    output.mkdir(exist_ok=True, parents=True)
    site.parent.mkdir(exist_ok=True, parents=True)
    write_table(output / "latency.tsv", speed)
    write_table(output / "decisions.tsv", audit)
    write_table(output / "cache.tsv", list(cache_table(runs)))
    (output / "metrics.json").write_text(
        json.dumps(stats, indent=2, allow_nan=False) + "\n",
        encoding="utf-8",
        newline="\n",
    )
    site.write_text(
        "const lab = " + compact(web_payload(raw, runs, speed, stats)) + ";\n",
        encoding="utf-8",
        newline="\n",
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--data", type=Path, default=DATA)
    parser.add_argument("--output", type=Path, default=ROOT / "reproduced/results")
    parser.add_argument("--site", type=Path, default=ROOT / "reproduced/docs/data.js")
    args = parser.parse_args()
    build(args.data, args.output, args.site)

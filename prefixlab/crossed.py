"""Cross the instruction and question templates in fresh whole-prompt runs."""

import argparse
from itertools import product
import json
from pathlib import Path
import random

from .design import CONTEXT, LANGS, ROOT, WEIGHTS, compact, digest
from .generate import engine, greedy
from .generation import VIEWS, validate
from .measure import weights
from .receipts import prompt, question
from .report import unique

EXTENDED = 24


def schedule():
    pairs = [(k, k[:-2] + lang) for k, lang in product(VIEWS, LANGS)]
    random.Random(8101).shuffle(pairs)
    return pairs


def entry(inputs, system, query):
    return dict(prefix=inputs[system]["prefix"], tails=inputs[query]["tails"])


def run(name, path, source):
    baseline = json.loads(source, object_pairs_hook=unique)
    validate(baseline, name)
    inputs = baseline["inputs"]
    with engine(path) as (llm, vocab, argmax, stops):
        if sorted(stops) != baseline["stops"] or vocab != baseline["vocab"]:
            raise ValueError("Vocabulary mismatch")
        sessions = []
        for i, (s, q) in enumerate(schedule(), 1):
            tokens = entry(inputs, s, q)
            for tail, parcel in zip(tokens["tails"], VIEWS[q]["queries"], strict=True):
                text = prompt(VIEWS[s]) + question(VIEWS[q], parcel)
                ids = llm.tokenize(text.encode(), special=True, add_bos=False)
                if ids != tokens["prefix"] + tail or len(ids) + EXTENDED > CONTEXT:
                    raise ValueError("Mixed template changed the tokenization")
            values = greedy(llm, tokens, "whole", argmax, stops, limit=EXTENDED)
            sessions.append(dict(system=s, query=q, values=values))
            if i % 8 == 0:
                print(name, i, "template pairs", flush=True)
        observed = {t for row in sessions for v in row["values"] for t in v["ids"]}
        pieces = {
            str(t): llm.detokenize([t], special=True).hex() for t in sorted(observed)
        }
    return dict(
        model=name,
        baseline=digest(source),
        limit=EXTENDED,
        pieces=pieces,
        sessions=sessions,
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("model", choices=WEIGHTS)
    parser.add_argument("--models", type=Path, default=ROOT / ".models")
    parser.add_argument("--baseline", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    if args.output.exists():
        parser.error("Choose a fresh output file")
    result = run(
        args.model, weights(args.model, args.models, False), args.baseline.read_bytes()
    )
    args.output.parent.mkdir(exist_ok=True, parents=True)
    with args.output.open("x", encoding="utf-8", newline="\n") as f:
        f.write(compact(result) + "\n")

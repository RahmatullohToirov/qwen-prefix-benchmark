"""Measure prefill, unrestricted greedy generation and prefix reuse on matched inputs."""

import argparse
from contextlib import contextmanager
from importlib.metadata import version
from pathlib import Path
import platform
from time import perf_counter_ns

from .design import CONTEXT, DATA, ROOT, THREADS, WEIGHTS, compact, digest
from .measure import weights
from .receipts import LIMIT, PATHS, corpus, panels, prompt, question, schedule


def encode(llm, m):
    def tok(text):
        return llm.tokenize(text.encode(), add_bos=False, special=True)

    head = prompt(m)
    p = tok(head)
    tails = []
    for parcel in m["queries"]:
        ids = tok(head + question(m, parcel))
        if ids[: len(p)] != p or len(ids) + LIMIT > CONTEXT or len(ids) <= len(p):
            raise ValueError("Invalid input boundary or context length")
        tails.append(ids[len(p) :])
    return {"prefix": p, "tails": tails}


def prefill(llm, prefix, tail, method, index):
    if method not in PATHS:
        raise ValueError("Unknown execution path")
    if index and method in ("reuse", "whole_first"):
        llm.n_tokens = len(prefix)
        llm.eval(tail)
    else:
        llm.reset()
        if method in ("whole", "whole_first"):
            llm.eval(prefix + tail)
        else:
            llm.eval(prefix)
            llm.eval(tail)


def greedy(llm, entry, method, choose, stops, limit=LIMIT):
    values = []
    for j, tail in enumerate(entry["tails"]):
        start = perf_counter_ns()
        prefill(llm, entry["prefix"], tail, method, j)
        ready = perf_counter_ns() - start
        ids = []
        marks = []
        for i in range(limit):
            if i:
                llm.eval([ids[-1]])
            token = choose()
            ids.append(token)
            stop = token in stops
            marks.append(perf_counter_ns() - start)
            if stop:
                break
        values.append(dict(ready_ns=ready, ids=ids, elapsed_ns=marks))
    return values


@contextmanager
def engine(path):
    import llama_cpp
    import numpy as np

    if version("llama-cpp-python") != "0.3.16":
        raise ValueError("Install the pinned runtime")
    if (DATA / "receipts.jsonl").read_bytes() != corpus():
        raise ValueError("Receipt panel differs from its design")
    llm = llama_cpp.Llama(
        model_path=str(path),
        n_ctx=CONTEXT,
        n_batch=CONTEXT,
        n_ubatch=CONTEXT,
        n_threads=THREADS,
        n_threads_batch=THREADS,
        n_gpu_layers=0,
        offload_kqv=False,
        flash_attn=False,
        seed=42,
        verbose=False,
    )
    try:
        vocab = llm.n_vocab()

        def argmax():
            return int(
                np.ctypeslib.as_array(llm._ctx.get_logits(), shape=(vocab,)).argmax()
            )

        stops = {
            k for k in range(vocab) if llama_cpp.llama_token_is_eog(llm._model.vocab, k)
        }
        yield llm, vocab, argmax, stops
    finally:
        llm.close()


def run(name, path):
    with engine(path) as (llm, vocab, argmax, stops):
        inputs = {m["id"]: encode(llm, m) for m in panels()}
        for m in panels():
            e = inputs[m["id"]]
            if len(e["prefix"]) != 34 + 10 * m["rows"] or {
                len(t) for t in e["tails"]
            } != {13}:
                raise ValueError("Matched token budget violated")
        warm = inputs["g01-28-uz"]
        for method in PATHS:
            greedy(
                llm,
                dict(prefix=warm["prefix"], tails=warm["tails"][:2]),
                method,
                argmax,
                stops,
            )
        traces = []
        for j, (m, method) in enumerate(schedule(), 1):
            values = greedy(llm, inputs[m["id"]], method, argmax, stops)
            traces.append(dict(id=m["id"], method=method, values=values))
            if j % 8 == 0:
                print(name, j, "sessions", flush=True)
        tokens = {
            t
            for x in inputs.values()
            for seq in [x["prefix"], *x["tails"]]
            for t in seq
        }
        tokens.update(t for s in traces for v in s["values"] for t in v["ids"])
        pieces = {
            str(t): llm.detokenize([t], special=True).hex() for t in sorted(tokens)
        }
        for m in panels():
            entry = inputs[m["id"]]
            for tail, q in zip(entry["tails"], m["queries"], strict=True):
                joined = b"".join(
                    bytes.fromhex(pieces[str(t)]) for t in entry["prefix"] + tail
                )
                if joined != (prompt(m) + question(m, q)).encode():
                    raise ValueError("Input token pieces differ from source text")
    return dict(
        model=name,
        sha256=WEIGHTS[name][1],
        dataset=digest(corpus()),
        limit=LIMIT,
        host=dict(
            os=platform.system(),
            machine=platform.machine(),
            system=platform.release(),
            python=platform.python_version(),
            runtime=version("llama-cpp-python"),
            numpy=version("numpy"),
            threads=THREADS,
            context=CONTEXT,
            gpu_layers=0,
        ),
        vocab=vocab,
        stops=sorted(stops),
        pieces=pieces,
        inputs=inputs,
        sessions=traces,
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("model", choices=WEIGHTS)
    parser.add_argument("--models", type=Path, default=ROOT / ".models")
    parser.add_argument("--download", action="store_true")
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    if args.output.exists():
        parser.error("Choose a fresh output file")
    result = run(args.model, weights(args.model, args.models, args.download))
    args.output.parent.mkdir(parents=True, exist_ok=True)
    with args.output.open("x", encoding="utf-8", newline="\n") as f:
        f.write(compact(result) + "\n")

"""Follow-up audit. Move the prefill boundary while keeping every input ID fixed."""

import argparse
import json
from importlib.metadata import version
from pathlib import Path

from .design import CONTEXT, DATA, LETTERS, THREADS, WEIGHTS, compact, digest, manifests
from .measure import encode, measure, weights

OFFSETS = (1, 8, 32)


def boundaries(llm, base):
    ids = []
    for answer in LETTERS:
        (token,) = llm.tokenize(answer.encode(), add_bos=False)
        ids.append(token)
    if ids != base["letter_ids"]:
        raise ValueError("Different answer vocabulary")
    for m in manifests():
        head, tails = encode(llm, m)
        if digest(compact([head, tails]).encode()) != base["tokens"][m["id"]]["digest"]:
            raise ValueError("Different input IDs")
        # Vary the boundary only. No suffix runs against a prior query's cache.
        for offset in OFFSETS:
            h, t = cut(head, tails, offset)
            values = measure(llm, ids, h, t, "split")
            yield dict(id=m["id"], offset=offset, values=values)
        # Fresh process, reversed query order. Align back to the original sequence.
        values = measure(llm, ids, head, tails[::-1], "reuse")
        yield dict(id=m["id"], offset=0, values=values[::-1])
        print(m["id"], flush=True)


def cut(head, tails, offset):
    if type(offset) is not int or not 0 < offset < len(head):
        raise ValueError("Cut must lie strictly inside the shared prefix")
    return head[:-offset], [head[-offset:] + tail for tail in tails]


if __name__ == "__main__":
    from llama_cpp import Llama

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("model", choices=WEIGHTS)
    parser.add_argument("--models", type=Path, default=DATA.parent / ".models")
    parser.add_argument("--baseline", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    if args.output.exists():
        parser.error("Choose a fresh output file")
    name = args.model
    raw = args.baseline.read_bytes()
    base = json.loads(raw)
    if (
        base["model"] != name
        or base["sha256"] != WEIGHTS[name][1]
        or base["host"]["runtime"] != version("llama-cpp-python")
    ):
        raise ValueError("Incorrect baseline or runtime")
    llm = Llama(
        model_path=str(weights(name, args.models, False)),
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
        result = dict(
            model=name, baseline=digest(raw), runs=list(boundaries(llm, base))
        )
    finally:
        llm.close()
    args.output.parent.mkdir(parents=True, exist_ok=True)
    with args.output.open("x", encoding="utf-8", newline="\n") as f:
        f.write(compact(result) + "\n")

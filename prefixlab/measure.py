"""CPU first-token benchmark for the pinned Qwen GGUF pair."""

import argparse
import hashlib
import json
import platform
import sys
from contextlib import closing
from importlib.metadata import version
from pathlib import Path
from tempfile import TemporaryDirectory
from time import perf_counter_ns
from urllib.request import urlopen

from .design import (
    CONTEXT,
    DATA,
    LETTERS,
    MODEL,
    REVISION,
    ROOT,
    THREADS,
    WEIGHTS,
    compact,
    corpus,
    digest,
    manifests,
    prefix,
    prompts_digest,
    schedule,
    suffix,
)


def check(path, expected):
    with path.open("rb") as f:
        if hashlib.file_digest(f, "sha256").hexdigest() != expected:
            raise ValueError("Weights do not match the pinned revision")


def weights(name, folder, download):
    filename, expected = WEIGHTS[name]
    path = folder / filename
    if not path.exists() and download:
        folder.mkdir(parents=True, exist_ok=True)
        # Keep a partial download isolated and on the destination filesystem.
        # A failed read or digest check must not block the next invocation.
        url = f"https://huggingface.co/{MODEL}/resolve/{REVISION}/{filename}"
        with TemporaryDirectory(dir=folder, prefix=".download-") as staging:
            temp = Path(staging) / filename
            with urlopen(url, timeout=180) as src, temp.open("xb") as f:
                while chunk := src.read(1024 * 1024):
                    f.write(chunk)
            check(temp, expected)
            if not path.exists():
                temp.replace(path)
                return path
    check(path, expected)
    return path


def encode(llm, m):
    def tokens(text):
        return llm.tokenize(text.encode(), add_bos=False, special=True)

    head = prefix(m)
    shared = tokens(head)
    tails = []
    for q in m["queries"]:
        entire = tokens(head + suffix(m["lang"], q))
        if (
            entire[: len(shared)] != shared
            or len(entire) >= CONTEXT
            or len(entire) == len(shared)
        ):
            raise ValueError("Inexact token boundary or unsupported prompt length")
        tails.append(entire[len(shared) :])
    return shared, tails


def measure(llm, ids, head, tails, method):
    import numpy as np

    rows = []
    for j, tail in enumerate(tails):
        start = perf_counter_ns()
        if method == "reuse" and j:
            # llama-cpp-python 0.3.16 eval removes KV entries at and after n_tokens.
            llm.n_tokens = len(head)
            llm.eval(tail)
        else:
            llm.reset()
            if method == "whole":
                llm.eval(head + tail)
            else:
                llm.eval(head)
                llm.eval(tail)
        elapsed = perf_counter_ns() - start
        ptr = llm._ctx.get_logits()
        vocab = np.ctypeslib.as_array(ptr, shape=(llm.n_vocab(),))
        rows.append(
            dict(
                ns=elapsed, logits=[float(ptr[k]) for k in ids], top=int(vocab.argmax())
            )
        )
    return rows


def run(name, path):
    # Only the live prefill study records Unix peak process memory.
    import resource
    from llama_cpp import Llama

    if version("llama-cpp-python") != "0.3.16":
        raise ValueError("Use the runtime pinned in requirements-inference.txt")
    if (DATA / "manifests.jsonl").read_bytes() != corpus():
        raise ValueError("Manifest collection differs from the design")
    with closing(
        Llama(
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
    ) as llm:
        ids = []
        for answer in LETTERS:
            (token,) = llm.tokenize(answer.encode(), add_bos=False)
            ids.append(token)
        if len(set(ids)) != 4:
            raise ValueError("Expected four distinct answer tokens")
        groups = {m["id"]: encode(llm, m) for m in manifests()}
        token_info = {
            k: dict(
                prefix=len(h),
                tails=list(map(len, t)),
                digest=digest(compact([h, t]).encode()),
            )
            for k, (h, t) in groups.items()
        }
        warm = max(groups.values(), key=lambda v: len(v[0]))
        for method in ("whole", "split", "reuse"):
            measure(llm, ids, warm[0], warm[1][:2], method)
        results = []
        for j, (trial, m, method) in enumerate(schedule()):
            h, t = groups[m["id"]]
            values = measure(llm, ids, h, t, method)
            results.append(dict(id=m["id"], trial=trial, method=method, values=values))
            if (j + 1) % 12 == 0:
                print(name, j + 1, "sessions", flush=True)
        rss = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss
    return dict(
        model=name,
        sha256=WEIGHTS[name][1],
        file_bytes=path.stat().st_size,
        prompts=prompts_digest(),
        dataset=digest(corpus()),
        letter_ids=ids,
        host=dict(
            os=platform.system(),
            system_version=platform.release(),
            machine=platform.machine(),
            python=platform.python_version(),
            runtime=version("llama-cpp-python"),
            numpy=version("numpy"),
            threads=THREADS,
            context=CONTEXT,
            gpu_layers=0,
            peak_process_mib=round(
                rss / (1024**2 if sys.platform == "darwin" else 1024), 2
            ),
        ),
        tokens=token_info,
        results=results,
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
    path = weights(args.model, args.models, args.download)
    raw = run(args.model, path)
    args.output.parent.mkdir(parents=True, exist_ok=True)
    with args.output.open("x", encoding="utf-8", newline="\n") as out:
        out.write(json.dumps(raw, allow_nan=False, separators=(",", ":")) + "\n")

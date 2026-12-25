"""Collect one independent Linux replication of the generation protocol."""

import argparse
from importlib.metadata import version
import json
import os
from pathlib import Path
import platform

from .design import DATA, WEIGHTS, compact, digest
from .generate import run
from .generation import validate
from .measure import weights
from .report import unique


def cpu_info():
    # Restrict provenance to benchmark-relevant fields. No hostnames or serials.
    info = {}
    for line in Path("/proc/cpuinfo").read_text(encoding="utf-8").splitlines():
        key, _, value = line.partition(":")
        if key.strip() in {
            "model name",
            "CPU implementer",
            "CPU part",
            "flags",
            "Features",
        }:
            info.setdefault(key.strip(), value.strip())
    return info


def collect(name, models, download):
    if platform.system() != "Linux" or platform.machine() not in ("x86_64", "aarch64"):
        raise ValueError("This replication target requires Linux x86_64 or aarch64")
    path = weights(name, models, download)
    result = run(name, path)
    validate(result, name)
    source = (DATA / f"{name}-generation.json").read_bytes()
    original = json.loads(source, object_pairs_hook=unique)
    validate(original, name)
    for field in ("inputs", "stops", "vocab", "sha256", "limit", "dataset"):
        if result[field] != original[field]:
            raise ValueError(f"Cannot pair traces with different {field}")
    metadata = dict(
        baseline=digest(source),
        cpu=cpu_info(),
        available_cpus=len(os.sched_getaffinity(0)),
        os_release=platform.freedesktop_os_release().get("PRETTY_NAME"),
        compiler=platform.python_compiler(),
        cmake_args=os.getenv("CMAKE_ARGS", ""),
        packages={p: version(p) for p in ("llama-cpp-python", "numpy")},
        run_id=os.getenv("GITHUB_RUN_ID"),
        attempt=os.getenv("GITHUB_RUN_ATTEMPT"),
        revision=os.getenv("GITHUB_SHA"),
        image=os.getenv("ImageVersion"),
    )
    return dict(provenance=metadata, trace=result)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("model", choices=WEIGHTS)
    parser.add_argument("--models", type=Path, default=DATA.parent / ".models")
    parser.add_argument("--download", action="store_true")
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    if args.output.exists():
        parser.error("Choose a fresh output file")
    result = collect(args.model, args.models, args.download)
    args.output.parent.mkdir(exist_ok=True, parents=True)
    with args.output.open("x", encoding="utf-8", newline="\n") as f:
        f.write(compact(result) + "\n")

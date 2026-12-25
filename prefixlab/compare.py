"""Pair Linux generation traces with the original Apple runs, entirely offline."""

import argparse
from itertools import product, zip_longest
import json
from pathlib import Path
from statistics import median

from .design import DATA, LANGS, ROOT, WEIGHTS, compact, digest
from .generation import VIEWS, contrasts, gold, latencies, load, validate
from .receipts import PATHS, ROWS
from .report import positive, unique, write_table

RUNNERS = {"x64": ("ubuntu-24.04", "x86_64"), "arm": ("ubuntu-24.04-arm", "aarch64")}
COMPARISONS = {
    "whole": ("whole", "whole_first"),
    "split_first": ("reuse", "whole_first"),
    "split": ("split", "reuse"),
}


def check_trace(package, name, machine, reference, source):
    raw = package["trace"]
    provenance = package["provenance"]
    host = raw["host"]
    if provenance["baseline"] != digest(source):
        raise ValueError("Replication points to a different baseline")
    if (
        host["os"] != "Linux"
        or host["machine"] != machine
        or not positive(provenance["available_cpus"])
        or provenance["packages"]
        != {"llama-cpp-python": host["runtime"], "numpy": host["numpy"]}
    ):
        raise ValueError("Unexpected replication host or packages")
    for key in ("inputs", "stops", "vocab", "sha256", "limit", "dataset"):
        if raw[key] != reference[key]:
            raise ValueError(f"Unpaired trace field: {key}")
    for k in raw["pieces"].keys() & reference["pieces"].keys():
        if raw["pieces"][k] != reference["pieces"][k]:
            raise ValueError("Inconsistent tokenizer pieces")
    return validate(raw, name)


def load_runs(data, folder):
    raw, baseline = load(data)
    all_runs = {"apple": baseline}
    records = []
    for platform, (runner, machine) in RUNNERS.items():
        panel = {}
        for name in WEIGHTS:
            path = folder / f"{runner}-{name}.json"
            source = (data / f"{name}-generation.json").read_bytes()
            package = json.loads(
                path.read_text(encoding="utf-8"), object_pairs_hook=unique
            )
            panel[name] = check_trace(package, name, machine, raw[name], source)
            info = package["provenance"]
            records.append(
                dict(
                    platform=platform,
                    model=name,
                    machine=machine,
                    cpus=info["available_cpus"],
                    runtime=package["trace"]["host"]["runtime"],
                    python=package["trace"]["host"]["python"],
                    os=info["os_release"],
                    cpu=info["cpu"].get("model name")
                    or info["cpu"].get("CPU part", "unspecified"),
                    run_id=info["run_id"] or "local",
                    attempt=info["attempt"] or "local",
                    revision=info["revision"] or "local",
                    sha256=digest(path.read_bytes()),
                )
            )
        all_runs[platform] = panel
    return all_runs, records


def session_pairs(runs):
    for platform, models in runs.items():
        for model, panel in models.items():
            for key, m in VIEWS.items():
                for test, (a, b) in COMPARISONS.items():
                    left, right = panel[key, a], panel[key, b]
                    x, y = latencies(left)[1], latencies(right)[1]
                    yield dict(
                        platform=platform,
                        model=model,
                        language=m["lang"],
                        rows=m["rows"],
                        comparison=test,
                        view=key,
                        baseline_ns=x,
                        tested_ns=y,
                        ratio=round(x / y, 6),
                        win=int(x > y),
                        identical=int(
                            all(
                                u["ids"] == v["ids"]
                                for u, v in zip(left, right, strict=True)
                            )
                        ),
                    )


def summarize(rows, models=WEIGHTS):
    """Compute from exact per-session sums. Omit all four questions as a block."""
    for platform, model, lang, n, test in product(
        dict.fromkeys(r["platform"] for r in rows), models, LANGS, ROWS, COMPARISONS
    ):
        group = [
            r
            for r in rows
            if (r["platform"], r["model"], r["language"], r["rows"], r["comparison"])
            == (platform, model, lang, n, test)
        ]
        if len(group) != 12 or len({r["view"] for r in group}) != 12:
            raise ValueError("Expected 12 distinct lists in each timing cell")
        ratios = [v["baseline_ns"] / v["tested_ns"] for v in group]
        omitted = [median(ratios[:i] + ratios[i + 1 :]) for i in range(len(group))]
        matched = [r for r, v in zip(ratios, group, strict=True) if v["identical"]]
        yield dict(
            platform=platform,
            model=model,
            language=lang,
            rows=n,
            comparison=test,
            lists=len(group),
            wins=sum(v > 1 for v in ratios),
            ratio=round(median(ratios), 6),
            low=round(min(omitted), 6),
            high=round(max(omitted), 6),
            matched=len(matched),
            matched_wins=sum(v > 1 for v in matched),
            matched_ratio=round(median(matched), 6) if matched else "NA",
        )


def phase_table(runs):
    """Exploratory breakdown of the two ways to build a reusable prefix."""
    for platform, models in runs.items():
        for model, panel in models.items():
            for lang, n in product(LANGS, ROWS):
                views = [
                    k for k, m in VIEWS.items() if m["lang"] == lang and m["rows"] == n
                ]
                for path in ("reuse", "whole_first"):
                    for phase, indices in (("build", [0]), ("hit", [1, 2, 3])):
                        outputs = [
                            panel[k, path][j] for k, j in product(views, indices)
                        ]
                        ready = [v["ready_ns"] for v in outputs]
                        total = [v["elapsed_ns"][-1] for v in outputs]
                        overhead = [t - p for t, p in zip(total, ready, strict=True)]
                        yield dict(
                            platform=platform,
                            model=model,
                            language=lang,
                            rows=n,
                            method=path,
                            phase=phase,
                            requests=len(outputs),
                            prefill_ms=round(median(ready) / 1e6, 4),
                            after_prefill_ms=round(median(overhead) / 1e6, 4),
                            total_ms=round(median(total) / 1e6, 4),
                        )


def first_difference(a, b):
    return next((i for i, (u, v) in enumerate(zip_longest(a, b), 1) if u != v), 0)


def compare_tokens(runs):
    for platform, models in runs.items():
        if platform == "apple":
            continue
        for name, path, key, j in product(models, PATHS, VIEWS, range(4)):
            original, other = [runs[p][name][key, path][j] for p in ("apple", platform)]
            at = first_difference(original["ids"], other["ids"])
            m = VIEWS[key]
            yield dict(
                platform=platform,
                model=name,
                method=path,
                view=key,
                question=j + 1,
                parcel=m["queries"][j],
                expected=gold(m, j),
                first_difference=at,
                apple=original["kind"],
                linux=other["kind"],
                apple_output=compact(original["output"]),
                linux_output=compact(other["output"]),
                apple_ids=compact(original["ids"]),
                linux_ids=compact(other["ids"]),
            )


def drift_table(rows):
    for platform, name, path in dict.fromkeys(
        (v["platform"], v["model"], v["method"]) for v in rows
    ):
        selected = [
            r
            for r in rows
            if (r["platform"], r["model"], r["method"]) == (platform, name, path)
        ]
        yield dict(
            platform=platform,
            model=name,
            method=path,
            comparisons=len(selected),
            same=sum(r["first_difference"] == 0 for r in selected),
            first=sum(r["first_difference"] == 1 for r in selected),
            later=sum(r["first_difference"] > 1 for r in selected),
            apple_exact=sum(r["apple"] == "exact" for r in selected),
            linux_exact=sum(r["linux"] == "exact" for r in selected),
            gained=sum(
                r["apple"] != "exact" and r["linux"] == "exact" for r in selected
            ),
            lost=sum(r["apple"] == "exact" and r["linux"] != "exact" for r in selected),
        )


def inspect_single(path, data=DATA):
    """Report one Linux artifact without requiring a second machine or format."""
    raw, baseline = load(data)
    package = json.loads(path.read_text(encoding="utf-8"), object_pairs_hook=unique)
    name = package["trace"]["model"]
    if name not in WEIGHTS:
        raise ValueError("Unsupported model")
    machine = package["trace"]["host"]["machine"]
    if machine not in {v[1] for v in RUNNERS.values()}:
        raise ValueError("Unsupported Linux architecture")
    panel = check_trace(
        package,
        name,
        machine,
        raw[name],
        (data / f"{name}-generation.json").read_bytes(),
    )
    primary = {machine: {name: panel}}
    pairs = list(session_pairs(primary))
    compared = list(compare_tokens({"apple": baseline, **primary}))
    hits = [
        (v, panel[key, "reuse"][i])
        for key in VIEWS
        for i, v in enumerate(panel[key, "split"])
        if i
    ]
    return dict(
        model=name,
        machine=machine,
        sha256=digest(path.read_bytes()),
        timings=list(summarize(pairs, [name])),
        outputs=list(drift_table(compared)),
        cache_hits=len(hits),
        identical_hits=sum(a["ids"] == b["ids"] for a, b in hits),
    )


def build(data, folder, output, site):
    runs, hosts = load_runs(data, folder)
    pairs = list(session_pairs(runs))
    speed = list(summarize(pairs))
    phases = list(phase_table(runs))
    hits = [
        dict(platform=p, **r)
        for p, v in runs.items()
        for r in contrasts(v)
        if r["left"] == "split" and r["right"] == "reuse" and r["requests"] == "later"
    ]
    rows = list(compare_tokens(runs))
    drift = list(drift_table(rows))
    changed = [r for r in rows if r["first_difference"]]
    output.mkdir(exist_ok=True, parents=True)
    for name, table in (
        ("hosts", hosts),
        ("timings", speed),
        ("sessions", pairs),
        ("phases", phases),
        ("cache", hits),
        ("tokens", drift),
        ("changes", changed),
    ):
        # An exact replica can have zero changed rows. Preserve the header in that case.
        path = output / f"platform-{name}.tsv"
        if table:
            write_table(path, table)
        else:
            path.write_text("\t".join(rows[0]) + "\n", encoding="utf-8", newline="\n")
    site.parent.mkdir(exist_ok=True, parents=True)
    payload = dict(
        hosts=hosts,
        speed=speed,
        pairs=pairs,
        cache=hits,
        drift=drift,
        changed=changed,
        phases=phases,
    )
    site.write_text(
        "const platforms = " + compact(payload) + ";\n", encoding="utf-8", newline="\n"
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--data", type=Path, default=DATA)
    parser.add_argument("--traces", type=Path, default=DATA / "linux")
    parser.add_argument("--output", type=Path, default=ROOT / "reproduced/results")
    parser.add_argument(
        "--site", type=Path, default=ROOT / "reproduced/docs/platforms-data.js"
    )
    parser.add_argument(
        "--single",
        type=Path,
        help="Validate one new trace and print a JSON report instead of rebuilding the site",
    )
    args = parser.parse_args()
    if args.single:
        print(json.dumps(inspect_single(args.single, args.data), indent=2))
    else:
        build(args.data, args.traces, args.output, args.site)

"""Balanced parcel lookup with three nested manifests per roster."""

from pathlib import Path
import hashlib
import json
import random

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "data"
LETTERS = "ABCD"
LANGS = ("en", "uz")
SIZES = (4, 12, 28)
METHODS = ("whole", "split", "reuse")
ROUNDS = 3
ROSTERS = 4
CONTEXT = 1024
THREADS = 4
REVISION = "9217f5db79a29953eb74d5343926648285ec7e67"
MODEL = "Qwen/Qwen2.5-0.5B-Instruct-GGUF"
WEIGHTS = {
    "q4": (
        "qwen2.5-0.5b-instruct-q4_k_m.gguf",
        "74a4da8c9fdbcd15bd1f6d01d621410d31c6fc00986f5eb687824e7b93d7a9db",
    ),
    "q8": (
        "qwen2.5-0.5b-instruct-q8_0.gguf",
        "ca59ca7f13d0e15a8cfa77bd17e65d24f6844b554a7b6c12e07a5f89ff76844e",
    ),
}


def compact(value):
    return json.dumps(value, ensure_ascii=False, allow_nan=False, separators=(",", ":"))


def digest(data):
    return hashlib.sha256(data).hexdigest()


def manifests():
    """Add one or three distractors on either side of every original row."""
    rng = random.Random(7142)
    ids = iter(rng.sample(range(100, 1000), ROSTERS * SIZES[-1]))
    for roster in range(ROSTERS):
        # Column 3 supplies the four target rows. Each column has one of each bin.
        columns = []
        for col in range(7):
            shift = roster if col == 3 else rng.randrange(4)
            columns.append([(next(ids), LETTERS[(i + shift) % 4]) for i in range(4)])
        for size in SIZES:
            radius = (size // 4) // 2
            records = [
                columns[c][i] for i in range(4) for c in range(3 - radius, 4 + radius)
            ]
            for lang in LANGS:
                yield dict(
                    id=f"r{roster + 1}-{size:02}-{lang}",
                    roster=roster + 1,
                    lang=lang,
                    size=size,
                    records=[dict(parcel=p, bin=b) for p, b in records],
                    queries=[p for p, _ in columns[3]],
                )


def prefix(m):
    en = m["lang"] == "en"
    instruction = (
        "Find the parcel in the manifest. Answer with only its bin letter: A, B, C or D."
        if en
        else "Roʻyxatdan joʻnatmani toping. Faqat quti harfini yozing: A, B, C yoki D."
    )
    template = "Parcel {parcel}: bin {bin}" if en else "{parcel}-joʻnatma: {bin} quti"
    lines = "\n".join(template.format(**r) for r in m["records"])
    return f"<|im_start|>system\n{instruction}<|im_end|>\n<|im_start|>user\n{lines}\n"


def suffix(lang, parcel):
    question = (
        f"Which bin holds parcel {parcel}?"
        if lang == "en"
        else f"{parcel}-joʻnatma qaysi qutida?"
    )
    return question + "<|im_end|>\n<|im_start|>assistant\n"


def gold(m):
    lookup = {r["parcel"]: r["bin"] for r in m["records"]}
    return "".join(lookup[q] for q in m["queries"])


def corpus():
    return "".join(compact(m) + "\n" for m in manifests()).encode()


def prompts_digest():
    texts = [
        prefix(m) + suffix(m["lang"], q) for m in manifests() for q in m["queries"]
    ]
    return digest(compact(texts).encode())


def schedule():
    decks = list(manifests())
    random.Random(801).shuffle(decks)
    for trial in range(ROUNDS):
        for index, m in enumerate(decks):
            offset = (index + trial) % 3
            order = METHODS if index % 2 == 0 else METHODS[::-1]
            for method in order[offset:] + order[:offset]:
                yield trial, m, method


if __name__ == "__main__":
    import sys

    sys.stdout.buffer.write(corpus())

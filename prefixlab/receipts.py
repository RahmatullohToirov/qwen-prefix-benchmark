"""A new length-matched English/Uzbek panel for greedy code generation."""

import random
from .design import LANGS, LETTERS, compact, manifests

LISTS = 12
ROWS = (4, 28)
LIMIT = 8
PATHS = ("whole", "split", "reuse", "whole_first")
# Balanced Latin square. Each method appears once after each other method.
ORDERS = ((0, 1, 3, 2), (1, 2, 0, 3), (2, 3, 1, 0), (3, 0, 2, 1))
SYSTEM = {
    "en": "Find the code for the requested parcel number in the table below. Write only the code, for example A-123.",
    "uz": "Jadvaldan kodni toping. Faqat kodni yozing, masalan A-123.",
}


def panels():
    rng = random.Random(29017)
    used = {r["parcel"] for m in manifests() for r in m["records"]}
    parcels = iter(rng.sample(sorted(set(range(100, 1000)) - used - {123}), LISTS * 28))
    codes = iter(rng.sample(sorted(set(range(100, 1000)) - {123}), LISTS * 28))
    for k in range(LISTS):
        # Query each quarter once, in the same shuffled order in all four views.
        if k % 4 == 0:
            order = rng.sample(range(4), 4)
            bins = rng.sample(LETTERS, 4)
        target_order = [order[(j + k) % 4] for j in range(4)]
        # Permute assignments within each block of four lists while preserving slot balance.
        if k % 4 == 0:
            shifts = rng.sample(range(4), 4)
        target_bins = [bins[(j + shifts[k % 4]) % 4] for j in range(4)]
        letters = list(LETTERS * 6)
        rng.shuffle(letters)
        records = []
        targets = [None] * 4
        for block in range(4):
            pos = rng.randrange(7)
            for j in range(7):
                parcel = next(parcels)
                if j == pos:
                    index = target_order.index(block)
                    targets[index] = parcel
                    letter = target_bins[index]
                else:
                    letter = letters.pop()
                records.append(dict(parcel=parcel, code=f"{letter}-{next(codes)}"))
        for n in ROWS:
            view = [r for r in records if n == 28 or r["parcel"] in targets]
            for lang in LANGS:
                yield dict(
                    id=f"g{k + 1:02}-{n:02}-{lang}",
                    list=k + 1,
                    lang=lang,
                    rows=n,
                    records=view,
                    queries=targets,
                )


def corpus():
    return "".join(compact(m) + "\n" for m in panels()).encode()


def prompt(m):
    table = "".join(f"{r['parcel']} | {r['code']}\n" for r in m["records"])
    return (
        f"<|im_start|>system\n{SYSTEM[m['lang']]}<|im_end|>\n<|im_start|>user\n{table}"
    )


def question(m, parcel):
    text = f"Code for parcel {parcel}?" if m["lang"] == "en" else f"{parcel} uchun kod?"
    return text + "<|im_end|>\n<|im_start|>assistant\n"


def schedule():
    views = list(panels())
    random.Random(901).shuffle(views)
    for m in views:
        idx = (m["list"] - 1 + 2 * ROWS.index(m["rows"]) + LANGS.index(m["lang"])) % 4
        for slot in ORDERS[idx]:
            yield m, PATHS[slot]


if __name__ == "__main__":
    import sys

    sys.stdout.buffer.write(corpus())

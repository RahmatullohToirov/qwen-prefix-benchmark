# Prefix Lab

**When does a shared prompt save time, and can it change a model’s answer?**

[First token](https://rahmatullohtoirov.github.io/qwen-prefix-benchmark/) · [Generated answers](https://rahmatullohtoirov.github.io/qwen-prefix-benchmark/generation.html) · [Oʻzbekcha](README.uz.md) · [Protocol](METHODS.md) · [Data](data/) · [Download the release](https://github.com/RahmatullohToirov/qwen-prefix-benchmark/releases/tag/v0.2.0)

Four questions refer to the same parcel list. A small language model can read the list every time or keep the attention keys and values from the first read. Prefix Lab measures both paths on CPU with two quantizations of [Qwen2.5-0.5B-Instruct](https://huggingface.co/Qwen/Qwen2.5-0.5B-Instruct-GGUF), using matched English and Uzbek questions.

**The split mattered in the first-token study.** Simply processing the list and question in separate calls changed 7 of 96 Q4 choices and 3 of 96 Q8 choices. Once the split was held fixed, all **432 cache hits in the initial run** matched fresh recomputation exactly on the four candidate scores and the top vocabulary token ID. [Inspect the comparisons](results/cache.tsv).

[![Prefix Lab dashboard with workload controls, paired speedup and three latency bars for a four-question Uzbek session](docs/preview.png)](https://rahmatullohtoirov.github.io/qwen-prefix-benchmark/)

## What changes when the model writes an answer?

The [generation study](GENERATION.md) adds 192 prompts, 12 new lists and a fourth execution path. It reads the first request whole, then keeps only the shared prefix. Both languages use the same input token budget. This time Qwen has to write a complete code such as `D-844`.

- **Time through the last token.** Whole-first reuse was 1.36–2.26× as fast as rereading each whole prompt across eight settings. It beat split-first reuse on 87 of 91 [paired sessions with identical output sequences](results/policies.tsv).
- **Later tokens matter.** Splitting changed 15 of 384 generated sequences. Only three changes were visible at token one. [Watch parcel 764 change](https://rahmatullohtoirov.github.io/qwen-prefix-benchmark/generation.html#q8/g05-04-en/2/split/exact24/trace) from `D-826` to the correct `D-844`.
- **Format matters too.** With an Uzbek instruction and English question, Q4 included the right code in 56 of 96 outputs, yet none matched the code alone. [Switch the scoring rule](https://rahmatullohtoirov.github.io/qwen-prefix-benchmark/generation.html#q4/g05-04-uz/2/whole/contains_code/templates) to see why.

[Generation protocol](GENERATION.md) · [Per-token traces](data/) · [Error counts](results/generation.tsv) · [Template comparison](results/templates.tsv)

## When did reuse pay off in the first-token study?

On one Apple M5 with four CPU threads, splitting the first request cost extra time in all 12 settings. Reuse became faster by question two in ten settings and by question three in the two shortest Q4 workloads. The table includes the cost of the first read.

| Language | Rows | Q4 whole → reuse | Speedup | Q8 whole → reuse | Speedup |
| --- | ---: | ---: | ---: | ---: | ---: |
| English | 4 | 434 → 384 ms | 1.14× | 438 → 250 ms | 1.73× |
| English | 12 | 596 → 421 ms | 1.43× | 616 → 300 ms | 2.10× |
| English | 28 | 1,029 → 517 ms | 1.99× | 1,087 → 407 ms | 2.64× |
| Uzbek | 4 | 540 → 494 ms | 1.09× | 545 → 307 ms | 1.76× |
| Uzbek | 12 | 763 → 568 ms | 1.34× | 798 → 401 ms | 2.04× |
| Uzbek | 28 | 1,443 → 742 ms | 1.95× | 1,549 → 585 ms | 2.63× |

These are four-question prefill times. Speedups use paired ratios before aggregation, so dividing rounded times can give a different answer. [All 48 settings](results/latency.tsv) include the first one, two and three questions too.

Q4_K_M used **27.3% less disk space** than Q8_0 (468.64 vs 644.41 MiB). The larger Q8 file was faster with reuse in all six four-question comparisons on both passes. Without reuse, the faster format for whole prompts changed in four of six comparisons when the [model order was reversed](results/model-order.tsv).

**How stable was the speedup?** In the [second pass](results/replication.tsv), 47 of 48 settings stayed on the same side of 1×. Three questions over four Uzbek rows with Q4 went from 1.017× to 0.985×. Treat that setting as a near tie. The [four candidate scores](results/repeat-logits.tsv) matched exactly across all 1,728 repeated evaluations.

## Why include a third path?

```mermaid
flowchart LR
    A[One verified token sequence] --> B[Whole prompt]
    A --> C[Split and recompute]
    A --> D[Split and reuse]
    B --> E[Compare call boundaries]
    C --> E
    C --> F[Compare cache behavior]
    D --> F
    E --> G[Elapsed time and first-token scores]
    F --> G
```

Comparing only whole and cached prompts changes two things at once. The middle path repeats both parts from scratch. It shows how much can change from the call boundary alone.

[Try parcel 190](https://rahmatullohtoirov.github.io/qwen-prefix-benchmark/#q4/r1-04-uz/4/4/split/1/answers) in the output audit. Its correct bin is D. On Q4 the whole prompt favored A over D by 0.045. Splitting favored D over A by 0.038. Reusing the list gave exactly the split scores. In all three cases the top vocabulary token was ID 16, outside A–D.

| First trial | Q4_K_M | Q8_0 |
| --- | ---: | ---: |
| Correct among A–D, whole prompt | 47/96 | 43/96 |
| Correct among A–D, split or reused | 47/96 | 45/96 |
| Changed choices, whole → split | 7 | 3 |
| Correct unrestricted first token, whole prompt | 30/96 | 30/96 |

Q4 gained two correct answers, lost two and switched between incorrect bins three times. Its overall score hid those changes. Across formats, the whole-prompt choices disagreed on 26 questions. [Decision log](results/decisions.tsv) · [Score summary](results/metrics.json)

In an exploratory [follow-up](results/sensitivity.tsv), moving the split 32 tokens earlier recovered all whole-prompt choices on these inputs. Shifting it by one token still left three Q4 and two Q8 disagreements. Reversing the question order preserved all original split scores. The best offset here is specific to this experiment.

## Reproduce the tables

Python 3.11 or 3.13 and a clone are enough for offline analysis. No model download or package installation is required.

```sh
git clone https://github.com/RahmatullohToirov/qwen-prefix-benchmark.git
cd qwen-prefix-benchmark
python3 -m unittest discover -s tests
python3 -m prefixlab.report
python3 -m prefixlab.checks
python3 -m prefixlab.generation
python3 -m prefixlab.templates
diff -ru results reproduced/results
cmp docs/data.js reproduced/docs/data.js
cmp docs/checks.js reproduced/docs/checks.js
cmp docs/generation-data.js reproduced/docs/generation-data.js
cmp docs/crossed-data.js reproduced/docs/crossed-data.js
```

Open [docs/index.html](docs/index.html) locally in a browser, or unpack the [offline explorer](https://github.com/RahmatullohToirov/qwen-prefix-benchmark/releases/download/v0.2.0/prefix-lab-offline.zip) and open `index.html`. Change the format, list size, language and question count, export paired timings as CSV, then inspect the exact prompts and logits.

To collect new measurements, follow [Run inference](METHODS.md#run-inference). The runner verifies both weight files, preserves the full input token sequence, checks the context limit and saves new traces separately.

## Scope

The first-token study uses four synthetic lists with 16 targets and different token counts across languages. The generation study uses another 12 lists with 48 targets, matched token counts and a bounded output length. Both studies reuse targets across sizes and languages. Neither file is a full-precision reference. These measurements cannot establish a general model ranking, language proficiency or production throughput. A second CPU family and independently reviewed bilingual prompt variants would help test how well these results generalize.

[Contribute a replication](CONTRIBUTING.md) · [Cite this release](CITATION.cff) · [MIT license](LICENSE). Included DM Sans and IBM Plex Mono files retain their [font licenses](docs/fonts/). Qwen weights remain upstream.

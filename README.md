# Prefix Lab — LLM Inference Optimization

**When does a shared prompt save time, and can it change a model’s answer?**

[Hardware comparison](https://rahmatullohtoirov.github.io/qwen-prefix-benchmark/platforms.html) · [First token](https://rahmatullohtoirov.github.io/qwen-prefix-benchmark/) · [Generated answers](https://rahmatullohtoirov.github.io/qwen-prefix-benchmark/generation.html) · [Oʻzbekcha](README.uz.md) · [Protocol](METHODS.md) · [Data](data/) · [Download the release](https://github.com/RahmatullohToirov/qwen-prefix-benchmark/releases/tag/v0.3.1)

Four questions refer to the same parcel list. The model can process the list every time or save its attention keys and values in a **KV cache** and reuse them. Prefix Lab times both paths on CPU and checks whether the model still gives the same answer. The experiments use two quantizations of [Qwen2.5-0.5B-Instruct](https://huggingface.co/Qwen/Qwen2.5-0.5B-Instruct-GGUF), with matched English and Uzbek questions.

**In all 288 four-question comparisons, reading the first prompt in full and caching the list took less time than rereading the list for every question.** Which caching method worked best depended on the CPU. When both methods kept the list, they differed in whether the first request took one model call or two. A single call beat two calls in 91 of 96 pairs on Apple M5, 79 of 96 on Linux x64 and 17 of 96 on Linux Arm64. [Inspect the paired measurements](REPLICATION.md#results).

[![Q8 timing comparison on Apple M5, Linux x64 and Linux Arm64 showing the reversal on Arm64](docs/platforms-preview.png)](https://rahmatullohtoirov.github.io/qwen-prefix-benchmark/platforms.html#q8/en/28/split_first/whole/arm/1/speed)

## Three studies

| Question | What changes | Evidence |
| --- | --- | --- |
| [Can splitting a prompt change the answer?](METHODS.md) | Call boundary and prefix reuse | 96 prompts, 3 trials per path, reversed model order and boundary checks |
| [How much time does a complete answer take?](GENERATION.md) | Cache construction strategy and output length | 192 length-matched prompts, 4 paths, 768 longer template checks |
| [Does the result hold on another machine?](REPLICATION.md) | Execution environment | Same generation workload on Apple M5, Linux x64 and Linux Arm64 |

## What changes before decoding?

Simply processing the list and question in separate calls changed 7 of 96 Q4 choices and 3 of 96 Q8 choices. Once the split was held fixed, all **432 cache hits in the initial run** matched fresh recomputation exactly on the four candidate scores and the top vocabulary token ID. [Inspect the comparisons](results/cache.tsv).

For generated answers, [all 864 cache hits](results/platform-cache.tsv) reproduced the selected token IDs of fresh split evaluation on the same machine. Across machines, 259 of 3,072 Linux-to-Apple comparisons had different token sequences. In 175 cases the first difference appeared after token one. [See where parcel 459 diverges](https://rahmatullohtoirov.github.io/qwen-prefix-benchmark/platforms.html#q4/en/28/whole/whole/x64/1/answers).

## What changes when the model writes an answer?

On the Apple M5, the [generation study](GENERATION.md) adds 192 prompts, 12 new lists and a fourth execution path. It reads the first request whole, then keeps only the shared prefix. Both languages use the same input token budget. This time Qwen has to write a complete code such as `D-844`.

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
python3 -m prefixlab.verify
python3 -m unittest discover -s tests
```

The verifier checks [16 source files](data/SHA256SUMS.txt), then rebuilds both datasets, 23 result files and five explorer files in a temporary directory. It compares each file byte for byte. An [independent test](tests/test_findings.py) also recounts the headline results directly from the raw traces. On Windows, replace `python3` with `py -3.13` for offline replay. To inspect the rebuild, run `python3 -m prefixlab.verify --keep fresh/replay` with a new output path.

Open [docs/index.html](docs/index.html) locally in a browser, or unpack the [offline explorer](https://github.com/RahmatullohToirov/qwen-prefix-benchmark/releases/download/v0.3.1/prefix-lab-offline.zip) and open `index.html`. Change the format, list size, language and question count, export paired timings as CSV, then inspect the exact prompts and logits.

To compare a Linux machine with the original measurements, [run one format](REPLICATION.md#collect-one-trace-on-linux). For the first-token study, follow [Run inference](METHODS.md#run-inference). The runner verifies both weight files, preserves the full input token sequence, checks the context limit and saves new traces separately.

## Scope

The first-token study uses four synthetic lists with 16 targets and different token counts across languages. The generation study uses another 12 lists with 48 targets, matched token counts and a bounded output length. Both studies reuse targets across sizes and languages. Both Qwen files are quantized, so there is no full-precision reference. These measurements cannot establish a general model ranking, language proficiency or production throughput. The hosted Linux jobs use separate virtual machines per format. Compare paths within a job. Repeated trials on dedicated Linux hardware and independently reviewed bilingual prompt variants would help test how well these results generalize.

[Contribute a replication](CONTRIBUTING.md) · [Cite this release](CITATION.cff) · [MIT license](LICENSE). Included DM Sans and IBM Plex Mono files retain their [font licenses](docs/fonts/). Qwen weights remain upstream.

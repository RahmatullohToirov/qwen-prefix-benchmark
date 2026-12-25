# Protocol and reproduction

[Overview](README.md) · [Data dictionary](data/README.md) · [Tables](results/) · [Interactive explorer](https://rahmatullohtoirov.github.io/qwen-prefix-benchmark/)

The following protocol covers the original prefill measurements. See the [generation study](GENERATION.md) for matched token counts, the fourth path and per-token timing. To reproduce all result files, run the [combined offline checks](README.md#reproduce-the-tables).

## Research question

Many questions refer to the same document. Storing its attention keys and values can avoid repeated computation, but it can also change how a backend groups the input tokens. If an answer changes, how much of the discrepancy can we reproduce without reusing anything?

[Zheng et al., SGLang](https://arxiv.org/abs/2312.07104) study shared prefixes in a serving system. Here the unit of work is deliberately narrower. One process handles one four-question session at a time, with one known prefix and no cache lookup, eviction, concurrency or request routing. This isolates the forward pass from deployment costs.

## Workload

For each of four parcel lists, ask the same four questions at three list sizes in English and Uzbek. Each view has one Qwen ChatML system instruction and one user turn. The head ends after the newline following the last record. The tail includes the question, end-of-turn marker and assistant header.

| Rows | EN head | EN tail | UZ head | UZ tail |
| ---: | ---: | ---: | ---: | ---: |
| 4 | 66 | 14 | 93 | 20 |
| 12 | 138 | 14 | 197 | 20 |
| 28 | 282 | 14 | 405 | 20 |

These are observed token counts for both formats. The runner tokenizes the complete input with special tokens enabled and no extra BOS. It requires that the independently tokenized head match the beginning of the full sequence exactly. The tail comes from the remaining IDs. A mismatch or oversized input stops the run. The runner checks that A, B, C and D are distinct single tokens. All variants start from the same token IDs.

## Three execution paths

| Path | First question | Remaining questions | Purpose |
| --- | --- | --- | --- |
| `whole` | Reset and evaluate head + tail together | Same, with the new tail | Ordinary repeated prefill |
| `split` | Reset, evaluate head, then tail | Repeat both evaluations from scratch | Cost and score changes from splitting alone |
| `reuse` | Same as split | Rewind to head length, evaluate the new tail | Incremental cost of retaining the head |

In [llama-cpp-python 0.3.16](https://github.com/abetlen/llama-cpp-python/blob/v0.3.16/llama_cpp/llama.py#L628-L670), `eval` removes cached tokens from `n_tokens` onward before evaluation. The runner uses this version-specific behavior. It never appends an earlier question or answer to the next prompt. A regression test uses different tail lengths and checks the state after every request. Recheck cache semantics before changing runtimes.

All sessions start with a fresh logical context. The model stays loaded. Warm-up uses the longest head and the first two questions once per method. The same seeded shuffle (801) orders the 24 views for each trial. Within each view the three methods rotate through all three time slots over three trials. The six possible orders each occur 12 times per model. Requests stay sequential within a session.

## Timing and scoring

- A monotonic wall clock (`perf_counter_ns`) starts before reset or rewind and stops immediately after the last `eval` returns. It includes Python calls and list concatenation where applicable. Loading, tokenization, argmax, writing the results, sampling and decoding are excluded. Results are prefill latency, not end-to-end service latency or tokens per second.
- For the first *k* questions sum elapsed times, including the initial cache build. Pair the whole and reuse sums by list and trial, then divide whole by reuse. Take the median over three ratios per list and the median of the four list medians. Above 1× means reuse was faster. The split/reuse ratio uses the same procedure. Each time bar is a separate median of medians, so bar ratios need not equal paired speedups.
- `wins` counts lists with a median paired ratio above one. The omit-one range recomputes the median leaving out each list once. It describes dependence on these four lists. It is not a confidence interval. For a head of length *H* and tails of lengths *Tᵢ*, avoided work is *(k − 1)H / (kH + ΣTᵢ)* in input tokens. This fraction need not predict wall-clock savings.
- The decision is the unique maximum of four raw logits from the first output position. Ties are reported as `tie` and score zero. `top_correct` separately checks whether the full vocabulary argmax equals the exact letter token. Generated strings and whitespace normalization are outside this test. Accuracy, gains, losses and switch counts use trial 1 only. A switch between two incorrect options counts as a switch. The other trials check stability.
- `exact` compares the four stored scores with numeric equality, without rounding or tolerance. `max_delta` is the largest absolute candidate difference. The full vocabulary comparison uses only the top ID. No claim is made about equality of all vocabulary scores.

## Follow-up controls

The first pass ran Q4 then Q8. The following investigations were chosen after seeing its results. Their timings are kept out of the main tables.

1. **Move the boundary.** Transfer the last 1, 8 or 32 head IDs to the beginning of each tail. Recompute both parts from empty state once per input and offset. Compare each with the original whole and split decisions. The total sequence stays unchanged. These offsets are exploratory. No backend kernel or numerical cause is identified.
2. **Reverse the questions.** Keep the original boundary, run reuse in fourth-to-first order and realign outputs to the original questions. The identity of the query that builds the cache changes. Check against the first split trial.
3. **Reverse the order of the models.** Repeat the entire timing protocol, Q8 first and Q4 second. Check speedup direction and candidate scores independently. This controls one possible order effect on the same machine. Thermal state, other processes and clock frequency remain uncontrolled.

## Run inference

The archived runs used an Apple M5 (10 CPU cores, 16 GiB unified memory), macOS 26.6, arm64, Python 3.11.18, NumPy 2.2.6 and llama-cpp-python 0.3.16. Both thread counts were 4. Context, batch and microbatch were each 1,024. GPU layers were zero, K/Q/V offload and flash attention were disabled. Seed 42 was set with no sampling. The process high-water RSS includes runtime state and file mappings. GGUF size is a storage measurement.

Use Python 3.11 on macOS or Linux, a working C++ toolchain and about 1.1 GiB for the two weights in addition to build space. The first command sequence below creates a new local environment. A CPU build may compile from source. For a download-free replay, use the [shorter instructions](README.md#reproduce-the-tables).

```sh
python3.11 -m venv .venv
. .venv/bin/activate
python -m pip install -r requirements-inference.txt
```

From the repository root, run the steps sequentially on an idle machine. `fresh` must be a new path. The inference scripts refuse to overwrite traces. If the model files are already present in `.models/`, the download step is skipped. Only the two pinned files from [Qwen](https://huggingface.co/Qwen/Qwen2.5-0.5B-Instruct-GGUF/tree/9217f5db79a29953eb74d5343926648285ec7e67) are requested. The [revision, filenames and SHA-256 values](prefixlab/design.py) are checked before loading.

```sh
set -e
mkdir fresh
cp data/manifests.jsonl fresh/
for m in q4 q8
do
  python -m prefixlab.measure "$m" --download --output "fresh/$m.json"
done
for m in q4 q8
do
  python -m prefixlab.boundary "$m" --baseline "fresh/$m.json" --output "fresh/$m-boundary.json"
done
for m in q8 q4
do
  python -m prefixlab.measure "$m" --output "fresh/reversed/$m.json"
done
cp -R docs fresh/docs
python -m prefixlab.report --data fresh --output fresh/results --site fresh/docs/data.js
python -m prefixlab.checks --data fresh --output fresh/results --site fresh/docs/checks.js
```

Open `fresh/docs/index.html` to inspect local measurements. The method note reads the architecture and thread count from the selected trace. See `fresh/q4.json` and `fresh/q8.json` for environment details. Report build settings and CPU model separately. Expect hardware and runtime differences. Only replaying the included traces is expected to reproduce the published files byte for byte.

## How to read the artifacts

| File | Question |
| --- | --- |
| [latency.tsv](results/latency.tsv) | At each depth, which path is faster and how much work is skipped? |
| [cache.tsv](results/cache.tsv) | Are the build requests and actual cache hits equivalent to the split control? |
| [decisions.tsv](results/decisions.tsv) | Which of 96 prompts changed its choice, top token or stability? |
| [metrics.json](results/metrics.json) | How many switches, gains, losses, exact matches and ties were observed? |
| [boundaries.tsv](results/boundaries.tsv) and [sensitivity.tsv](results/sensitivity.tsv) | Which cases change when the cut moves or the question order reverses? |
| [replication.tsv](results/replication.tsv) | Does the sign of the speedup hold on a second pass? |
| [model-order.tsv](results/model-order.tsv) | For four questions, compare Q4 and Q8 per list and method. A median Q4/Q8 time above one favors Q8. |
| [repeat-logits.tsv](results/repeat-logits.tsv) | Do the same scores recur in the second pass? |

## Limits and next tests

The 96 inputs reuse 16 target parcels. The four session depths are nested and the two languages have different token counts. Report counts and descriptive timing differences. Inferring a language gap, a model ranking or universal speedups would require a different design. Both files are quantized, so the experiment cannot measure deviation from full precision. The [generation study](GENERATION.md) adds matched token budgets, shuffled target order and multi-token decoding. The [hardware replication](REPLICATION.md) repeats the generation panel on Linux. Adding a full-precision reference and repeating the original boundary offsets on Linux remain open checks. A serving study would also need memory pressure, prefix lookup costs, varying hit rates and concurrent users.

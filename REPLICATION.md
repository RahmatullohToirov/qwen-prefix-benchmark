# Linux generation replication

[Explore timings and token differences](https://rahmatullohtoirov.github.io/qwen-prefix-benchmark/platforms.html) · [Protocol before measurement](https://github.com/RahmatullohToirov/qwen-prefix-benchmark/blob/50fef9912e62e69818bd5657c20195bbe6edd847/REPLICATION.md) · [Collection run](https://github.com/RahmatullohToirov/qwen-prefix-benchmark/actions/runs/51771467838) · [Raw traces](data/linux/)

The [manual workflow](.github/workflows/replication.yml) ran on [standard Ubuntu runners](https://docs.github.com/en/actions/reference/runners/github-hosted-runners#standard-github-hosted-runners-for-public-repositories) for x64 and Arm64, once per model format. Each job built its CPU runtime, verified the original pinned weight digest and generated answers for all 192 prompts on four paths. The four jobs contributed 3,072 generations. The 1,536 Apple measurements are from [the original study](GENERATION.md).

The x64 Q4 guest reported an Intel Xeon 6975P-C and the x64 Q8 guest an AMD EPYC 7763. Arm guests reported different part IDs, `0xd49` for Q4 and `0xd84` for Q8. Each saw four available logical CPUs. The [host manifest](results/platform-hosts.tsv) lists versions and trace hashes. Guest data describe what the software saw. They do not establish physical isolation.

## Planned comparisons

Keep the 192 inputs, token IDs, model files, evaluation order, thread counts, stopping rule and the four execution paths of the [generation study](GENERATION.md). A trace must match the original input IDs, vocabulary and stop IDs. Pair each format and path with its Apple M5 trace by list, language, length and question.

1. Does whole-first reuse still beat whole-prompt recomputation through the last selected token? For each format, language and size, report the median of 12 within-list ratios and the count above one.
2. Does whole-first reuse still beat split-first reuse? Report all paired sessions and the subset with four identical output sequences, including stop IDs.
3. Does split-first reuse match fresh split evaluation on every actual cache hit? Count questions two through four separately from setup.
4. How often do identical model inputs and execution paths produce different first tokens, later tokens or exact-match outcomes across machines?

Retain negative results and all completed runs. The new jobs run on different virtual machines. Use ratios within each job. Raw host times and direct Q4-versus-Q8 speed rankings would conflate machine assignment with format. CPU, OS, compiler, build settings and scheduling can vary. Differences cannot be attributed to instruction set alone.

## Results

**Reusing a list paid off on every four-question session.** The range below spans eight medians per environment, covering two languages, two formats and two lengths. The numbers compare paths on the same host. These single runs cannot rank the absolute throughput of the machines or the two formats.

| Environment | Whole first vs. reread | Whole first faster than split first | Same comparison with identical outputs | Split-first hits matching fresh split |
| --- | ---: | ---: | ---: | ---: |
| Apple M5 | 1.36–2.26× | 91/96 | 87/91 | 288/288 |
| Linux x64 | 1.83–3.17× | 79/96 | 79/96 | 288/288 |
| Linux Arm64 | 2.26–3.31× | 17/96 | 14/80 | 288/288 |

Whole first beat rereading on 288/288 timing pairs. Of these, 280 had identical outputs. The choice between two ways to build the cache was less consistent. On x64, the eight median split-first/whole-first ratios ranged from 0.997 to 1.027. Several lie close to parity. On Arm64, **split first** won 79 of 96 pairs, including 66 of 80 when every selected token was identical.

[![Three rows of per-list speedups for the Q8 whole-first versus split-first comparison](docs/platforms-preview.png)](https://rahmatullohtoirov.github.io/qwen-prefix-benchmark/platforms.html#q8/en/28/split_first/whole/arm/1/speed)

### Do the answers agree?

The within-machine control held across all 864 cache hits. Changing the environment while keeping the format, prompt and method fixed gave a different result.

| Linux comparison with Apple | Identical sequences | First difference at step 1 | First difference later | Exact gained | Exact lost |
| --- | ---: | ---: | ---: | ---: | ---: |
| x64 | 1,391 | 44 | 101 | 9 | 16 |
| Arm64 | 1,422 | 40 | 74 | 11 | 24 |

There were 259 differing sequences in 3,072 comparisons. A first-token check would miss 175. Repeated paths and formats can count the same prompt many times. Deduplicating by list view and query index leaves **47 of 192 distinct prompts** with a token change and **11 of 192** with a change in exact correctness on at least one comparison.

[Inspect parcel 459](https://rahmatullohtoirov.github.io/qwen-prefix-benchmark/platforms.html#q4/en/28/whole/whole/x64/1/answers). In the Q4 whole-prompt condition, the Apple response was `C-208` and the x64 response was `C-552`. Both began with `C-` and diverged on the third selected token. This example involves no cache reuse.

## Where the Q8 timing difference appears

After inspecting the policy comparison, I separated the request that creates the cache from the three that read it. For the 28-row English prompts on Linux Arm64, first-request median prefill was 1,246.9 ms when split, compared with 1,675.4 ms when processed whole. Subsequent cached prefill took 73.3 and 73.2 ms respectively. On the 28-row Uzbek prompts the corresponding first reads were 1,245.1 and 1,672.2 ms. Each later prefill was about 73 ms.

The difference is concentrated in the initial read. Even restricting to the 22 long-list pairs with identical outputs on all four requests, split first was faster in every one. This observation does not identify which kernel or build detail caused it. [Inspect the 28-row comparison](https://rahmatullohtoirov.github.io/qwen-prefix-benchmark/platforms.html#q8/en/28/split_first/whole/arm/1/speed) and expand the request breakdown.

The [phase table](results/platform-phases.tsv) reports separate medians over 12 build requests and 36 later hits in each condition. Post-prefill time is computed per request before taking its median, so the phase medians need not add to the total.

## Collect one trace on Linux

Use an x86-64 or Arm64 host and the repository root. The initial weights download is 469 MiB for Q4, or 644 MiB for Q8. The example uses Q4. The same commands accept `q8`. The script checks the file digest before inference and refuses to overwrite existing traces. Use a new destination for each run.

```sh
python3.11 -m venv .venv
. .venv/bin/activate
export CMAKE_ARGS="-DGGML_NATIVE=ON -DGGML_OPENMP=ON -DGGML_CUDA=OFF"
export CMAKE_BUILD_PARALLEL_LEVEL=4
export OMP_NUM_THREADS=4
export OPENBLAS_NUM_THREADS=1
python -m pip install --no-binary=llama-cpp-python -r requirements-inference.txt
python -m prefixlab.replicate q4 --download --output fresh/my-q4.json
python -m prefixlab.compare --single fresh/my-q4.json > fresh/comparison.json
```

The last command works offline with the standard library on any host. It validates one new trace against the archived Apple run of the same format. It prints 12 timing comparisons, four per-path token summaries and a cache check. Input validation covers the baseline byte digest, file hash, every tokenized prompt, vocabulary size, token pieces shared across machines, stop IDs, execution schedule, output length and increasing timestamps.

## Repeat the hosted experiment

The manual workflow uses a separate standard runner for each model/architecture pair. A maintainer can trigger it from the Actions tab. The commands below use GitHub CLI from a checkout. Select the run ID printed by the first command. New data stay under `fresh/`. The public deployment is unchanged.

```sh
gh workflow run replication.yml --ref main
gh run list --workflow replication.yml --limit 5
```

After the selected run has finished, set `RUN_ID` to its numeric identifier.

```sh
gh run download "$RUN_ID" --pattern 'traces-*' --dir fresh/download
mkdir -p fresh/linux
cp fresh/download/traces-*/*.json fresh/linux/
cp -R docs fresh/replica-site
python3 -m prefixlab.compare --traces fresh/linux --output fresh/replica-results --site fresh/replica-site/platforms-data.js
```

Open `fresh/replica-site/platforms.html`. The baseline for that page is the archived Apple generation study. Fresh runs can differ in timing and generated tokens. Compare new runs with the same reference release.

## Read the results

Each session contains four requests, including setup. The result for one list is the sum of four baseline durations divided by the sum of four tested durations. Each duration ends at the last selected token. An early stop is included. The median of 12 list ratios gives one timing cell. A win means strictly faster using unrounded nanosecond totals. The omit-one range is a sensitivity diagnostic, not a confidence interval. The matched subset requires identical token ID sequences on all four questions, including any stop.

| Comparison | Baseline | Tested |
| --- | --- | --- |
| `whole` | Recompute each prompt in a single call | Whole first, then reuse |
| `split_first` | Split first, then reuse | Whole first, then reuse |
| `split` | Evaluate list and question separately every time | Split first, then reuse |

The first differing step is one-based. Identical sequences receive zero. Comparisons use the selected token IDs through the stop or cap, including when the displayed strings happen to look alike. A gain is an exact answer on Linux where the Apple answer failed, and a loss is the reverse. Raw times are never pooled across machines.

| File | Evidence |
| --- | --- |
| [platform-hosts.tsv](results/platform-hosts.tsv) | Host and runtime metadata, source commit, workflow run and trace checksums |
| [platform-phases.tsv](results/platform-phases.tsv) | Exploratory medians of prefill, post-prefill and total time per build request and per later hit |
| [platform-sessions.tsv](results/platform-sessions.tsv) | Per-list nanosecond totals and output agreement |
| [platform-timings.tsv](results/platform-timings.tsv) | Medians, wins, leave-one-list-out ranges and identical-output subsets |
| [platform-cache.tsv](results/platform-cache.tsv) | Split versus split-first on actual cache hits |
| [platform-tokens.tsv](results/platform-tokens.tsv) | Agreement, first and later changes, exact gains and losses |
| [platform-changes.tsv](results/platform-changes.tsv) | Every difference with expected code, token IDs and both decoded strings |

The three study environments are observational. The same 48 target parcels recur at both lengths and in both languages. Each timing is a single pass on a given runner. Four paths over the same prompts do not provide four independent samples. Shared infrastructure adds uncontrolled load. Replicate on idle hardware and vary build settings one at a time before attributing differences to a CPU feature.

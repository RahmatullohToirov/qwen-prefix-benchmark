# Beyond the first token

[Interactive study](https://rahmatullohtoirov.github.io/qwen-prefix-benchmark/generation.html) · [Data dictionary](data/README.md) · [First-token protocol](METHODS.md) · [Reproduction](#reproduce-this-study)

A lookup can start with the right letter and end with the wrong digits. This experiment asks two questions. How much of the prefill speedup survives decoding? What would an audit miss if it compared only the first token?

[![Four execution paths with elapsed times, speedups and exact counts for 28-row English prompts](docs/generation-preview.png)](https://rahmatullohtoirov.github.io/qwen-prefix-benchmark/generation.html)

## Experiment

The [generator](prefixlab/receipts.py) creates 12 lists containing 336 new parcel identifiers and 336 unique codes. Each 28-row list has four seven-row blocks. One target is drawn within each block. The four-row version keeps only the targets in their original relative order. The same four questions are asked in both languages and at both sizes. Each query slot visits each quarter and each answer letter three times across lists. Seed 29017 fixes the data.

The 48 target parcels give 192 distinct prompts. Both templates use 74 shared tokens for short lists and 314 for long lists. Each question including the ChatML suffix uses 13 tokens. There is no padding. The runner checks the IDs against the full text before inference and stores a token-to-byte dictionary for offline inspection.

| Path | First request | Next three requests |
| --- | --- | --- |
| Whole | Evaluate list and question together | Repeat from empty context |
| Split | Evaluate list, then question separately | Repeat both calls from empty context |
| Split first | Same as split | Retain the list, replace the tail |
| Whole first | Same as whole | Retain the list, replace the tail |

The last two paths rewind to the shared token count. In the [pinned runtime](METHODS.md#three-execution-paths) the next evaluation discards the old question and decoded tokens. No answer enters the next question. [Regression tests](tests/test_generation.py) exercise different tail lengths, an immediate stop and an exhausted token budget.

### Measurement

- The same Apple M5, four CPU threads, weights, context size and runtime settings as the [prefill experiment](METHODS.md#run-inference) were used. Q8 ran first, then Q4 in a separate process. Each path warmed up on the first two questions of the first long Uzbek list.
- The shuffled order of views uses seed 901. A balanced Latin square varies method order within a view. Each method occupies every position three times and follows every other method three times per language and size. Each list, format and path was timed once. Lists and languages are paired. The earlier prefill study's three trials and reversed model order do not apply here.
- Decoding uses unrestricted greedy argmax. Stop on any end-of-generation token recognized by the runtime or after eight selections. The timer starts before reset or rewind. Prefill ends when logits are available. Each subsequent timestamp includes token selection and any intervening evaluations. Total time ends after the final selection, including stop detection. Model loading, prompt tokenization, rendering text and I/O are excluded.
- Add the four request times within a session. For each model, language and size, the headline speedup is the median of 12 per-list whole/tested ratios. The two time bars use separate medians of total and prefill durations. The shaded remainder is their difference. The 1,536 generations contain 9,206 token selections including stops.

## Does the first request matter?

These are median paired speedups relative to evaluating the whole prompt on every request. Both reuse paths pay the full cost of producing the first answer. The final column counts lists where whole-first reuse beat split-first reuse on total time.

| Format | Language | Rows | Split first, total | Whole first, prefill | Whole first, total | Wins |
| --- | --- | ---: | ---: | ---: | ---: | ---: |
| Q4 | English | 4 | 1.20× | 1.58× | 1.36× | 12/12 |
| Q4 | English | 28 | 1.89× | 2.48× | 2.09× | 11/12 |
| Q4 | Uzbek | 4 | 1.20× | 1.59× | 1.39× | 10/12 |
| Q4 | Uzbek | 28 | 1.80× | 2.40× | 1.95× | 12/12 |
| Q8 | English | 4 | 1.48× | 2.06× | 1.58× | 11/12 |
| Q8 | English | 28 | 2.20× | 2.88× | 2.26× | 12/12 |
| Q8 | Uzbek | 4 | 1.48× | 2.05× | 1.63× | 12/12 |
| Q8 | Uzbek | 28 | 2.16× | 2.87× | 2.20× | 11/12 |

[All paths and timings](results/generation.tsv) · [Per-list pairs](results/policy-pairs.tsv) · [Identical-output subset](results/policies.tsv)

Whole first won 91 of 96 comparisons. Different answers can require different amounts of work. Restricting the comparison to sessions with identical token sequences on all four requests leaves 91 sessions. Whole first won 87 of those. This subset is a descriptive sensitivity check selected after observing outputs. Ratios close to one may reflect timing noise.

## What changed after token one?

Compare whole versus split without cache reuse. The first generated token differed on 1 of 192 Q4 prompts and 2 of 192 Q8 prompts. The complete recorded sequence differed on 9 and 6 respectively. **Twelve of the fifteen differences first appeared after token one.** Only one changed whether the answer was exactly correct.

[Parcel 764, Q8](https://rahmatullohtoirov.github.io/qwen-prefix-benchmark/generation.html#q8/g05-04-en/2/split/exact24/trace) illustrates the distinction. Both paths start with `D-8`. Whole continues with `26`, giving an unknown code. Split continues with `44`, yielding the correct `D-844`. Both reuse paths also return `D-844` on that second question.

The two reuse policies agreed on all 288 later requests. Split-first reuse also matched fresh split recomputation on all 288 hits. These statements concern selected IDs through the stop or cap. They do not establish equality of the full distribution. See [all comparisons](results/generation-pairs.tsv) and [all decoded answers](results/generation-answers.tsv).

## Is the code missing, or surrounded by other text?

The first run showed frequent clipping on the Uzbek template. An exploratory follow-up crossed the system instruction and question language, allowed 24 selections and used whole prompts only. Each combination uses the same 48 parcels at both lengths, with one run per format. The order was shuffled with seed 8101. For all 384 same-language checks the outputs agree with the original whole runs through the original stop or eighth step. All 768 longer runs reached a stop. The extended budget yielded no additional exact matches.

| Instruction | Question | Q4 exact | Q4 contains code | Q8 exact | Q8 contains code |
| --- | --- | ---: | ---: | ---: | ---: |
| English | English | 76 | 76 | 75 | 75 |
| English | Uzbek | 29 | 29 | 28 | 28 |
| Uzbek | English | 0 | 56 | 0 | 58 |
| Uzbek | Uzbek | 0 | 13 | 2 | 16 |

Each entry is out of 96. Exact scoring requires the precise code followed by a stop. No trimming or case normalization is applied. The diagnostic counts a case-sensitive code bounded by non-word characters or string edges, even in a longer response. It does not distinguish an asserted answer from a copied row or a list containing multiple codes.

[![The same target under four language combinations. One output contains the expected code in a full sentence.](docs/template-preview.png)](https://rahmatullohtoirov.github.io/qwen-prefix-benchmark/generation.html#q4/g05-04-uz/2/whole/contains_code/templates)

[Template totals](results/templates.tsv) · [Per-answer evidence](results/template-answers.tsv)

The templates have different wording as well as language. For instance, the English instruction explicitly mentions the parcel number. Matching token budgets removes a length difference, while other differences remain. These figures characterize these strings and this model. The [hardware replication](REPLICATION.md) repeats the four paths on two Linux environments. Translation review and multiple paraphrases remain useful next tests.

## Reproduce this study

From the repository root, replay recorded traces with the Python standard library.

```sh
python3 -m prefixlab.generation
python3 -m prefixlab.templates
cmp docs/generation-data.js reproduced/docs/generation-data.js
cmp docs/crossed-data.js reproduced/docs/crossed-data.js
```

To collect new traces, first install the [inference environment](METHODS.md#run-inference). Use a fresh destination. The first loop checks the model digests and downloads the pinned weights only if absent. Run the loops sequentially.

```sh
set -e
mkdir -p fresh
mkdir fresh/generation
cp data/receipts.jsonl fresh/generation/
for m in q8 q4
do
  python -m prefixlab.generate "$m" --download --output "fresh/generation/$m-generation.json"
done
for m in q4 q8
do
  python -m prefixlab.crossed "$m" --baseline "fresh/generation/$m-generation.json" --output "fresh/generation/$m-crossed.json"
done
cp -R docs fresh/generation/docs
python -m prefixlab.generation --data fresh/generation --output fresh/generation/results --site fresh/generation/docs/generation-data.js
python -m prefixlab.templates --data fresh/generation --output fresh/generation/results --site fresh/generation/docs/crossed-data.js
```

Open `fresh/generation/docs/generation.html` for the new analysis. The separate prefill page still displays the original study. Raw timings depend on local conditions. The archive preserves the original traces and intentionally excludes model weights.

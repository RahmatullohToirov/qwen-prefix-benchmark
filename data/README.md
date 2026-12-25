# Parcel lookup data

This is a synthetic diagnostic workload. There are no customer records, external texts or real shipments. The [generator](../prefixlab/design.py) samples 112 distinct three-digit identifiers without replacement using seed 7142. There are four underlying lists, with 28 records each. Six views of each list give 24 manifests and 96 different model inputs. Only 16 distinct parcels are queried.

## Counting the observations

The archive holds 9,600 measured requests. A request is one model input with one execution path, including any output tokens for that request. The total includes repeated runs of the same prompts. It excludes warm-up calls.

| Study | Calculation | Requests |
| --- | --- | ---: |
| Initial and reversed prefill | 96 prompts × 2 formats × 3 paths × 3 trials × 2 passes | 3,456 |
| Boundary and order follow-up | 96 prompts × 2 formats × 4 conditions | 768 |
| Apple generation | 192 prompts × 2 formats × 4 paths | 1,536 |
| Crossed language templates | 48 targets × 2 lengths × 4 template pairs × 2 formats | 768 |
| Linux replication | 192 prompts × 2 formats × 4 paths × 2 environments | 3,072 |

[SHA256SUMS.txt](SHA256SUMS.txt) records every archived JSON and JSONL input, including timing fields that are omitted from summary tables. From the repository root, run `python3 -m prefixlab.verify` to check the files against the manifest and reproduce the results. Use `--tables-only` with the data-only archive. New measurements belong in a separate directory, such as `fresh/`.

## First-token study

Each list has four blocks of seven rows. The middle row of each block is a target. For each size, retain the middle 1, 3 or 7 rows per block. Within a list each bin appears equally often, and across lists each target position has each label once. The labels follow a rotation, so a method that knows the design could exploit it. The workload tests implementations on fixed inputs. It should not serve as a training set or an unseen reasoning test.

The English and Uzbek templates use the same record order, labels and query IDs. The first query refers to the first block, the last query to the last block. Prompt position and question order are coupled in the timing experiment. See the reversed question control in [Methods](../METHODS.md).

## Raw files

| Path | Unit | Contents |
| --- | --- | --- |
| [manifests.jsonl](manifests.jsonl) | One view per line | `id`, integer `roster`, `lang`, `size`, ordered `records` and four `queries`. Join each query to `records[].parcel` to recover the bin. |
| [q4.json](q4.json), [q8.json](q8.json) | One model per file | File size, SHA-256, dataset and prompt digests, token counts and digests per view, runtime metadata and 216 timed sessions in run order. |
| [q4-boundary.json](q4-boundary.json), [q8-boundary.json](q8-boundary.json) | One follow-up per model | SHA-256 of the baseline file and 96 sessions. Positive `offset` moves tokens to the tail. Zero denotes reversed question order, mapped back to original indices. |
| [reversed/](reversed/) | One second pass per model | Same schema as the initial pair, with Q8 measured before Q4. The order of questions within a list stays the same. |

Each main session stores `id`, zero-based `trial`, `method` and four ordered `values`. Each value holds elapsed nanoseconds (`ns`), the four pre-softmax scores (`logits`, ordered A–D) and the full-vocabulary argmax token ID (`top`). The complete vocabulary vector and generated text are not stored. Token digests cover compact JSON of `[prefix_ids, [tail_1_ids, …, tail_4_ids]]`. See [the input builder](../prefixlab/measure.py) for exact encoding.

## Generated answers

The [second study](../GENERATION.md) uses a separate synthetic collection with 336 parcel IDs disjoint from the first panel. The 48 target codes recur across sizes, templates, formats and paths. There is no train/test split. This is a controlled inference workload.

| Path | Unit | Contents |
| --- | --- | --- |
| [receipts.jsonl](receipts.jsonl) | 48 list views | `id`, `list` (1–12), `lang`, `rows`, ordered `records` with `parcel` and `code`, plus four `queries`. Generated with `python -m prefixlab.receipts`. |
| [q4-generation.json](q4-generation.json), [q8-generation.json](q8-generation.json) | 192 sessions per model | Inputs, token dictionary, end-of-generation IDs, runtime, hashes, eight-step limit and four generated sequences per session. |
| [q4-crossed.json](q4-crossed.json), [q8-crossed.json](q8-crossed.json) | 96 template pairs per model | Reference trace digest, output token dictionary and 24-step whole-prompt sessions. `system` selects the prefix view and `query` selects the tail view. The underlying table is shared. |

A `values` entry stores `ready_ns` at the end of prefill, selected token `ids` and corresponding cumulative `elapsed_ns` timestamps. The last selected ID may be a stop. `pieces` maps decimal token IDs to hexadecimal bytes. Join bytes before UTF-8 decoding and remove the final stop token for scoring. The [validator](../prefixlab/generation.py) reconstructs the exact prompt bytes, checks timing and termination, then compares tokenized inputs across formats.

The answer tables store `output_json` as a JSON string in a quoted TSV field. Parse with Python’s `csv.DictReader` using a tab delimiter and apply `json.loads` to that column. `limit` takes precedence over other labels. Among stopped answers, `exact` means byte-for-byte target text, `other_row` is a different listed code, `unknown_code` matches the pattern but is absent from the list, and `format` covers all other text. A stop counts toward the budget. For mixed-language combinations, `NA` in the replay columns means that the original run has no equivalent template pair.

## Linux replication

The [replication workflow](../.github/workflows/replication.yml) reruns only the generation panel with the eight-selection limit. [data/linux](linux/) contains one JSON package per runner label and model. Each `trace` follows the same schema as the original generation files. `provenance` includes the baseline SHA-256, CPU model or part and reported features, available logical CPUs, Linux version, Python compiler descriptor, CMake options, package versions, runner image, source revision, workflow run ID and attempt. The CPU string comes from the guest operating system. It need not identify the underlying physical processor.

The [host table](../results/platform-hosts.tsv) gives package digests and source information. Use [the replication guide](../REPLICATION.md) to compare your own file. The additional traces use exactly the same 192 prompts, 48 targets and 12 underlying lists as the generation panel. More runs increase the number of machine comparisons without adding unique questions.

## Use and rights

The original collection, measurements and code use the [MIT license](../LICENSE). Weight files are excluded. The [Qwen2.5-0.5B-Instruct GGUF model card](https://huggingface.co/Qwen/Qwen2.5-0.5B-Instruct-GGUF/tree/9217f5db79a29953eb74d5343926648285ec7e67) provides the upstream files and license information. [Cite Prefix Lab](../CITATION.cff) for this workload and cite the model separately.

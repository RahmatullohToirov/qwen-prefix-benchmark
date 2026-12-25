# Parcel lookup data

This is a synthetic diagnostic workload. There are no customer records, external texts or real shipments. The [generator](../prefixlab/design.py) samples 112 distinct three-digit identifiers without replacement using seed 7142. There are four underlying lists, with 28 records each. Six views of each list give 24 manifests and 96 different model inputs. Only 16 distinct parcels are queried.

## Construction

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

## Use and rights

The original collection, measurements and code use the [MIT license](../LICENSE). Weight files are excluded. The [Qwen2.5-0.5B-Instruct GGUF model card](https://huggingface.co/Qwen/Qwen2.5-0.5B-Instruct-GGUF/tree/9217f5db79a29953eb74d5343926648285ec7e67) provides the upstream files and license information. [Cite Prefix Lab](../CITATION.cff) for this workload and cite the model separately.

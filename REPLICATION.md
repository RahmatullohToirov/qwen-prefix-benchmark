# Linux generation replication

This protocol is fixed before inspecting the Linux outcomes. Run the [manual workflow](.github/workflows/replication.yml) on standard Ubuntu x64 and Arm64 runners, once per weight format. This is separate from ordinary test jobs. Each of the four jobs builds the CPU backend locally and verifies the original pinned weight digest. Only the measurements and runtime metadata are uploaded.

## Planned comparisons

Keep the 192 inputs, token IDs, model files, evaluation order, thread counts, stopping rule and the four execution paths of the [generation study](GENERATION.md). A trace must match the original input IDs, vocabulary and stop IDs. Pair each format and path with its Apple M5 trace by list, language, length and question.

1. Does whole-first reuse still beat whole-prompt recomputation through the last selected token? For each format, language and size, report the median of 12 within-list ratios and the count above one.
2. Does whole-first reuse still beat split-first reuse? Report all paired sessions and the subset with four identical output sequences, including stop IDs.
3. Does split-first reuse match fresh split evaluation on every actual cache hit? Count questions two through four separately from setup.
4. How often do identical model inputs and execution paths produce different first tokens, later tokens or exact-match outcomes across machines?

Retain negative results and all completed runs. The new jobs run on different virtual machines. Use ratios within each job. Raw host times and direct Q4-versus-Q8 speed rankings would conflate machine assignment with format. CPU, OS, compiler, build settings and scheduling can vary. Differences cannot be attributed to instruction set alone.

# Contributing to Prefix Lab

For an independent Linux measurement, follow the [single-trace guide](REPLICATION.md#collect-one-trace-on-linux). You can compare a single model and CPU without running the other matrix jobs. For the original prefill experiment, use the [first-token protocol](METHODS.md#run-inference). In an issue, give the CPU model, operating system, Python and runtime versions, build flags if known, power settings, and the command you used. Include the generated tables and note any output disagreement. Remove local paths and machine identifiers. Keep weight files out of Git.

For a code change, describe the failure or hypothesis, add a regression test and run the [offline checks](README.md#reproduce-the-tables). Style checks use `ruff==0.14.10` with `ruff check prefixlab tests` and `ruff format --check prefixlab tests`. The browser check needs `playwright==1.50.0`, `python -m playwright install chromium --only-shell`, then `python tests/browser.py`.

A translation change can affect token boundaries. Version new prompts separately and preserve the published manifests and traces. A new backend should include a matched split-and-recompute control, a check that the complete token IDs agree and separate counts for cache construction and hits. Share unexpected findings even when they contradict the first run.

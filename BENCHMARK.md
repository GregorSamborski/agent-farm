# Agent Farm 0.4.2

Select installed local chat models in Benchmark. Refresh after model downloads. Avoid other GPU work and pause monitors while comparing. All requests run sequentially within a single worker task. Do not stop a busy worker during installation. A restarted task begins again. The last 30 runs are listed. Export a completed run to JSON to retain the prompts, expected and actual responses and model digests.

Telecom 1 has ten small synthetic cases. The language case checks three Polish labels only. This is a regression suite for following instructions, not a general language or intelligence ranking. The scorer compares parsed JSON, ignoring object order and whitespace but requiring exact types and rejecting duplicate keys. Invalid JSON, truncation and wrong answers never pass. Errors counts request failures, not incorrect answers. A failed warm-up skips the model. The JSON format is requested through instructions without constrained decoding.

Warm-up time is separate. Generation speed is the sum of eval_count divided by summed eval_duration. This includes any reasoning tokens counted by Ollama. Choose OFF, ON or both. GPT-OSS requests low or high respectively. The UI shows requested modes and counts responses with a thinking field. Old runs used a 1024 token cap. Support varies across model families. The 8192 context and 4096 output limit are fixed. Short outputs are noisy. Repeat with an idle system for comparable measurements.

Peak VRAM, peak power and energy use available AMD device counters, sampled about four times per second. These include other work on the device. Wh integrates the reported power over the measured test interval only, excluding warm-up. No whole-system energy measurement. Missing sensors display N/A.

To roll back after runs finish use bash agent-farm-thinking/install.sh --rollback from the project root. Task history remains stored.

## 0.4.4
Telecom 2 has 12 synthetic cases. The optional schema sends field names and types to Ollama. Integer fields allow null so missing values must still be inferred. No answer values are sent. Compare like settings. The history view recomputes scores from stored responses without rewriting them.
Strict counts raw exact answers. Format checks the raw JSON structure, including array length and element types. Data checks exact typed values after stripping a single enclosing JSON Markdown fence. Fields counts matching expected leaves including array positions. Additional keys fail Data even if all expected fields match. Per-case details show extra and incorrect paths. Errors and truncated cases receive zero. Warm-up failures are displayed separately.

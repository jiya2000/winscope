# Recorded local validation

Initial validation host: macOS ARM64, Apple Clang 21.0.0, Python 3.9.6. Native Release-style fallback build used C++17 and `-O2 -Wall -Wextra -Wpedantic -Werror`.

| Check | Observed result |
|---|---|
| Native build and core tests | Passed |
| AddressSanitizer + UndefinedBehaviorSanitizer build and core tests | Passed |
| Python unit/integration suite | 9 tests passed |
| Live HTTP suite | Skipped: execution sandbox forbids loopback socket binding |
| JavaScript syntax | `node --check web/app.js` passed |
| Python syntax | Compilation passed with a writable temporary bytecode cache |
| Dashboard rendering | Opened frozen simulated-session fixture in Safari; inspected metrics, process data, findings and comparison layout |
| Writer correctness | All paired outputs had matching SHA-256 and expected byte counts |
| Windows collector/API execution | Not run on this host |
| GitHub Actions | Defined; not run because repository publishing is blocked by connector write permissions |
| WPR/WPA trace investigation | Guide supplied; no ETL captured or analyzed here |

## Recorded writer experiment

Five interleaved paired trials, 100,000 records per writer, 256 bytes per record, maximum batch 64, queue capacity 4096. OS-cache flush semantics; no durability, Windows device, or power claim.

| Median metric | Synchronous | Batched |
|---|---:|---:|
| Records / second | 728,982.969 | 7,114,420.803 |
| Process CPU seconds | 0.135234 | 0.019545 |
| Record p95 completion latency, microseconds | 2.625 | 862.291 |
| Write + flush calls | 100,000 | 1,563 |

This workload exhibits a throughput/latency tradeoff: batching completes the stream faster and uses fewer CPU seconds, while queued records experience greater tail latency. Results depend on this host, workload, OS cache, arrival pattern and instrumentation. They do not demonstrate a Windows optimization or a diagnosed production problem.

[Raw trials, environment, commit and executable hash](evidence/macos-writer-experiment.json) are included so the result can be inspected rather than inferred from a claimed speedup. The recorded commit identifies the source state when the experiment ran; subsequent changes do not retroactively change that result.

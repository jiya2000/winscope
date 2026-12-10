# Recorded Python validation

Validation host: macOS ARM64, Python 3.9.6, psutil 7.2.2. The application backend, collector and benchmark are Python; there is no native build in this version.

| Check | Observed result |
|---|---|
| Python unit/integration tests | 34 passed, including connection-lifetime and in-memory HTTP handler tests |
| Real HTTP transport suite | Explicitly skipped: this execution sandbox forbids loopback socket binding |
| Real psutil capture | Three system samples, two valid CPU deltas, memory/disk measurements, no queue drops or missed intervals |
| Process visibility on this host | Full enumeration denied by sandbox; reported partial status and self-only fallback verified |
| Process behavior fixtures | PID reuse, access-denied/exit races, Windows-style private memory and unsupported fields tested |
| SQLite | NULLs, transaction rollback, schema migration, unknown schema rejection tested |
| Failure/shutdown behavior | Writer/sampler failures, graceful stop, slow-storage drops tested |
| Python/JavaScript syntax | Compilation and `node --check web/app.js` passed |
| Benchmark correctness | Identical paired outputs and expected byte counts verified |
| Windows execution | Prior GitHub-hosted Windows/Python 3.9 job passed at `f74091b`; no physical Windows-device validation performed here |
| CI for Python rewrite | Six-job matrix retained; Ubuntu pinned to 24.04 and SQLite cleanup fixed locally; a successful rerun of the new changes remains to be verified |
| WPR/WPA | Documented workflow; no Windows ETL captured or analyzed here |

The HTTP handler tests exercise the actual request parser, assets, Host/Origin checks and control tokens through an in-memory socket fixture. They do not substitute for a real browser/network lifecycle test.

Only synthetic workload evidence is committed; raw real-host process telemetry remains excluded from Git. The writer experiment records Python, OS, CPU count, Git state and a source hash. It includes Python queue/GIL overhead and measures flush-to-OS-cache completion, not durable writes. A throughput increase must be assessed alongside CPU and p95 latency.

## Recorded Python experiment

Five interleaved paired runs, 100,000 records per variant, maximum batch 64 and capacity 4096, from a clean Python source commit.

| Median metric | Synchronous Python | Batched Python |
|---|---:|---:|
| Records / second | 450,459.074 | 485,368.958 |
| Process CPU seconds | 0.219000 | 0.209189 |
| p95 record completion, microseconds | 3.250 | 10,483.542 |
| Write + flush calls | 100,000 | 1,563 |

This host/workload showed a modest throughput increase with substantially worse record tail latency. That is a tradeoff to explain, not an unconditional optimization claim. The result includes Python queue/GIL overhead and does not establish any Windows improvement.

[Raw Python trials and environment](evidence/python-macos-writer-experiment.json) and [summary](evidence/python-macos-writer-experiment.md) are preserved. Results under `docs/history/` belong to the retired C++ implementation and do not apply to Python.

## CI failure investigation and fixes

The [workflow for `f74091b`](https://github.com/jiya2000/winscope/actions/runs/48675254053) exposed two different issues:

- Ubuntu/Python 3.9 stopped before application tests because `ubuntu-latest` selected 26.04, for which setup-python did not have the requested interpreter build. The workflow now explicitly selects `ubuntu-24.04` while retaining all six OS/interpreter combinations.
- Windows/Python 3.12 encountered `WinError 32` deleting temporary database files. Several connection context managers committed/rolled back but did not close their connections. Production recovery/deletion paths and test fixtures now pair a transaction context with `contextlib.closing`. Analysis setup also closes its connection if initialization fails.

Five new regression tests retain references to connections so garbage collection cannot conceal a leak. They verify closure and committed/rolled-back state for successful/failed deletion, successful/failed controller recovery, and failed analysis initialization. Local success does not establish that the Windows/Python 3.12 CI rerun has passed.

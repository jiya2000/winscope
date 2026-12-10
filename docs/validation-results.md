# Recorded Python validation

Validation host: macOS ARM64, Python 3.9.6, psutil 7.2.2. The application backend, collector and benchmark are Python; there is no native build in this version.

| Check | Observed result |
|---|---|
| Python unit/integration tests | 29 passed, including in-memory HTTP handler tests |
| Real HTTP transport suite | Explicitly skipped: this execution sandbox forbids loopback socket binding |
| Real psutil capture | Three system samples, two valid CPU deltas, memory/disk measurements, no queue drops or missed intervals |
| Process visibility on this host | Full enumeration denied by sandbox; reported partial status and self-only fallback verified |
| Process behavior fixtures | PID reuse, access-denied/exit races, Windows-style private memory and unsupported fields tested |
| SQLite | NULLs, transaction rollback, schema migration, unknown schema rejection tested |
| Failure/shutdown behavior | Writer/sampler failures, graceful stop, slow-storage drops tested |
| Python/JavaScript syntax | Compilation and `node --check web/app.js` passed |
| Benchmark correctness | Identical paired outputs and expected byte counts verified |
| Windows execution | Not performed on this macOS host |
| CI for Python rewrite | Configured for Windows/Linux/macOS, Python 3.9/3.12; no successful remote run claimed here |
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

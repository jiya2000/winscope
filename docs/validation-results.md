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

Current experiment evidence will be stored under `docs/evidence/`. Results under `docs/history/` belong to the retired C++ implementation and do not apply to Python.

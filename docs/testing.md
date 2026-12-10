# Validation

## Automated

```sh
python3 scripts/build.py --test
python3 -m unittest discover -s tests -p 'test_*.py' -v
python3 scripts/experiment.py --runs 3 --records 20000
```

On Unix with Clang/GCC:

```sh
python3 scripts/build.py --sanitize --test
```

A sanitizer build replaces the binaries in `build/`; rebuild Release before recording performance evidence. Sanitizer timing is not a performance result.

Native tests exercise CPU accounting, invalid deltas, normalization, queue capacity, closure, blocked producer wakeup, concurrent ordering, synthetic baseline handling, SQLite NULLs and transaction rollback. Assertions use an explicit check macro and remain enabled in Release.

Python tests run the real native simulation binary against temporary databases. They validate report round trips, read-only access, process collection toggles, graceful controller stop, bounded queue pressure, accounting identities, exports, threshold gaps and percentile semantics.

HTTP tests start a real local service and check static assets, local Host/Origin rules, control-token requirements, invalid capture parameters, and a complete short capture/report. They skip with an explicit reason if the host prohibits loopback binding. A skip is not an HTTP pass.

The writer experiment verifies output length and paired SHA-256 equality. It preserves every run rather than asserting a hardware-specific speedup.

GitHub Actions configures native builds on Windows/Linux/macOS and sanitizers on Linux. The Windows job also performs a real 5-second capture and checks completed session state, CPU deltas, physical memory and accessible process instances. PDH availability is reported, not assumed.

## Manual Windows checks before a portfolio claim

| Check | Evidence |
|---|---|
| Idle capture, 10 minutes | Expected cadence, missing sample count, collector CPU/memory |
| Bounded CPU workload | CPU trend rises during workload and falls afterward |
| Touched-memory workload | Available memory / process memory move in expected directions |
| Process churn | No crash; exited/inaccessible process data is missing or partial |
| Protected processes without elevation | Access failures visible; other metrics continue |
| 30-minute capture | Bounded resident memory, expected storage growth, readable session |
| Slow storage injection | Queue drops explicitly counted; gaps break findings |
| Dashboard desktop and narrow viewport | Readable charts/table, no clipped controls, visible simulation label |
| Ctrl+C / dashboard Stop | Writer drains and session finishes |
| WPR/WPA case study | Actual ETL, selected stacks/interval, loss diagnostics, justified conclusion |

To inject slow storage in a disposable session:

```sh
build/winscope --simulate --duration 10 --queue-capacity 1 --storage-delay-ms 2400 --session queue-pressure
```

On Windows use `build/Release/winscope.exe`.

## Current host limitations

Initial development happened on macOS ARM64. Portable native compilation, core tests, sanitizers, Python lifecycle/analysis integration and the writer experiment were run here. The execution sandbox blocks loopback binding, so the HTTP suite skips on this host. Windows-specific compilation/runtime, PDH behavior, live browser/HTTP integration and ETL analysis must be verified on a Windows machine or CI. The presence of a workflow is not evidence that it has run.

An offline dashboard fixture generated from a native simulated session was opened in Safari for layout review. This verifies frontend rendering against frozen API data, not the live HTTP transport. Generate one with `python3 scripts/preview.py --db data/preview.db --session preview`; only simulated sessions are accepted.

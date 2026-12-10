# Python validation

Install requirements, then run:

```sh
python -m unittest discover -s tests -p "test_*.py" -v
python scripts/experiment.py --runs 3 --records 20000
```

No native executable or compilation step is used.

## What the tests cover

- CPU field accounting, invalid counter resets, logical-CPU normalization, baseline initialization and monotonic byte rates.
- Process identity and PID reuse, inaccessible/exited processes, self-only fallback when enumeration is denied, and unsupported private-memory/I/O fields.
- SQLite NULL preservation, whole-batch rollback, additive v1-to-v2 migration and rejection of unknown future schemas.
- Explicit connection closure on success and error paths, retaining references to expose leaks independently of garbage collection.
- A real Python recording subprocess, SQLite/report round trips, process collection toggles, exports and implementation/platform comparison rules.
- Graceful stop, full-queue loss accounting, sampler failure and writer failure without hanging shutdown.
- Nearest-rank percentiles and sustained windows that break across missing observations/gaps.
- Synchronous and batched writer byte-for-byte correctness, bounded capacity, a partial final batch, and refusal to overwrite existing files.
- In-memory HTTP request parsing, assets, Host/Origin restrictions and mutation tokens without requiring a socket bind.
- Real HTTP transport, invalid parameters and a short recording/report lifecycle on hosts that permit loopback binding.

Real HTTP tests explicitly skip when the host prohibits loopback sockets. A skip is not an HTTP pass. CI is configured to run the suite and a real psutil capture on Windows/Ubuntu 24.04/macOS using Python 3.9 and 3.12. Configured jobs are not evidence that those jobs have run.

## Real capture smoke test

```sh
python scripts/winscope.py --db artifacts/smoke.db record --duration 5 --session smoke
python scripts/verify_capture.py artifacts/smoke.db smoke
```

On Windows, use `verify_windows.py` to additionally require a Windows host. These assertions check basic data presence and accounting, not scientific accuracy or a complete device-performance validation.

## Manual Windows checks

| Check | Evidence |
|---|---|
| Idle capture, 10 minutes | Cadence, gaps, collector CPU/resident memory |
| CPU workload | CPU rises and falls with the workload |
| Touched memory | System/process memory moves in expected directions |
| Process churn | No crash; exits and access errors are explicit |
| Protected process without elevation | Failure remains local to that process/metric |
| Long capture, 30 minutes | Bounded memory, expected database growth, readable session |
| Slow storage | Queue drops count correctly; gaps break findings |
| Dashboard desktop/narrow viewport | Readable charts, table/controls, correct OS/simulation labels |
| Stop/Ctrl+C | Writer drains and final metadata is written |
| WPR/WPA case study | Real ETL, process/interval, loss diagnostics and justified conclusion |

Bounded slow-storage injection:

```sh
python scripts/winscope.py record --simulate --duration 10 --queue-capacity 1 --storage-delay-ms 2400 --session queue-pressure
```

## Preview without sockets

```sh
python scripts/winscope.py --db data/preview-python.db record --simulate --duration 3 --session preview
python scripts/preview.py --db data/preview-python.db --session preview
```

Open `artifacts/dashboard-preview.html`. Frozen API fixtures exercise frontend rendering; start/stop is disabled through an explanatory error. Only simulated sessions are accepted by the preview generator.

See [recorded results](validation-results.md) for what actually ran. Historical C++ tests/results are not counted as Python validation.

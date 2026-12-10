# WinScope

**Python system telemetry, explainable performance reports, and repeatable experiments.**

WinScope records CPU, memory, process and disk activity using **psutil**, saves sessions to SQLite through a bounded asynchronous pipeline, and presents the results in a local browser dashboard. Windows is the intended portfolio target; macOS and Linux also support real collection with explicit OS labels.

The entire application backend and benchmark are Python. The small browser interface uses HTML/CSS/JavaScript. There is no C++ build step, Visual Studio requirement, CMake, cloud service or API key. psutil supplies the native OS access; this project does not claim to implement Win32 or PDH collectors directly.

## Install and launch

Requires Python 3.9+:

```sh
python -m venv .venv
# Windows PowerShell:
.venv\Scripts\Activate.ps1
# macOS/Linux: source .venv/bin/activate
python -m pip install -r requirements.txt
python scripts/winscope.py serve
```

Open **http://127.0.0.1:8765** and select **Start recording**. Normal monitoring does not require Administrator. The dashboard labels real sessions with their operating system. Synthetic data is available only with an explicit option:

```sh
python scripts/winscope.py serve --simulate
```

## Features

- System CPU and physical memory, process CPU/resident memory, Windows private commit where exposed, aggregate disk byte rates, and process I/O where supported.
- CPU/rate calculations from consecutive counter snapshots, with missing baselines and resets represented honestly.
- Process identity based on PID plus creation time; protected/exited processes do not stop a capture.
- A bounded queue between sampling and SQLite writes, explicit incoming-sample drops, missed-deadline accounting, transactional batches, and graceful shutdown.
- Local charts, sortable process table, session selection, report download and before/after comparisons.
- Valid-sample mean/max/p95 and sustained-load findings that break on missing observations.
- A Python synchronous-versus-batched writer experiment with repeated interleaved trials, SHA-256 correctness verification, CPU time, throughput and completion-latency percentiles.

Disk latency is intentionally unavailable in this version. Unsupported process fields stay NULL. No battery improvement, automatic tuning, root-cause diagnosis, direct ETW parsing, or Windows performance improvement is claimed without evidence.

## Headless capture and reporting

```sh
python scripts/winscope.py record --duration 30 --session baseline
python scripts/winscope.py sessions
python scripts/winscope.py report baseline --output artifacts/baseline.json
python scripts/winscope.py export baseline --output artifacts/baseline.csv
python scripts/winscope.py record --duration 30 --session candidate
python scripts/winscope.py compare baseline candidate
```

Default capture: 60 seconds at 1-second intervals. `record --interval` accepts 1000, 2000 or 5000 ms; `--duration` accepts 1..86400 seconds. `--no-processes` reduces collection work. Session IDs must be unique. Global `--db PATH` goes **before** the command:

```sh
python scripts/winscope.py --db data/demo.db record --simulate --duration 10 --session demo
python scripts/winscope.py --db data/demo.db report demo --cpu-threshold 85 --sustained-seconds 5
python scripts/preview.py --db data/demo.db --session demo
```

The last command generates `artifacts/dashboard-preview.html`, a frozen simulated-session preview with recording disabled. It does not test the HTTP server.

Database schema v1 is migrated additively to v2. Old sessions remain readable and are labelled `legacy-cpp`; they are not relabelled as Python results. Comparisons reject different implementations and reject real sessions from different operating systems. Matching labels still do not establish a fair or causal experiment: match hardware and workloads too.

Raw telemetry/logs stay under `data/`, excluded from Git. To delete a completed session explicitly:

```sh
python scripts/winscope.py delete baseline --confirm baseline
```

## Tests and experiment

```sh
python -m unittest discover -s tests -p "test_*.py" -v
python scripts/experiment.py --runs 5 --records 100000 --batch-size 64 --capacity 4096
```

The experiment saves raw trials, environment, source hash, Git state and median summaries under `artifacts/`. Completion means `file.write()` + `flush()` to the OS cache, **not durable disk commit**. Python queue/thread/GIL overhead is included. Batching can improve or worsen throughput and latency; no speedup is asserted.

CI is configured for Windows/Linux/macOS on Python 3.9 and 3.12, with real platform captures and HTTP integration tests. See [actual validation status](docs/validation-results.md); a configured workflow is not evidence of a successful run.

## Learn the code

```text
python/winscope/
  models.py       Dataclasses describing observations and missing values
  collectors.py   psutil adapter, CPU/rate calculations, process identity, simulation
  storage.py      SQLite schema/migration, transactions, session metadata
  recording.py    Monotonic scheduler, bounded queue, storage thread, shutdown
  analysis.py     Read-only queries, statistics, sustained windows, comparisons
  benchmark.py    Synchronous and batched telemetry writer experiment
  server.py       Loopback-only HTTP server and recording subprocess control
  __main__.py     CLI commands
web/              Dashboard HTML, CSS and JavaScript
tests/            Deterministic unit tests and recording/HTTP integration tests
scripts/          Entrypoints, experiment runner, workloads and capture verification
```

Start with the [code walkthrough and interview guide](docs/interview-guide.md).

- [Architecture](docs/architecture.md)
- [Metric definitions and limitations](docs/metrics.md)
- [Windows setup and validation](docs/setup-windows.md)
- [Optimization experiment and WPR/WPA workflow](docs/performance-investigation.md)
- [Testing](docs/testing.md)
- [Python resume bullets](docs/resume.md)

The previous C++ implementation is preserved in Git history. Its historical experiment results under `docs/history/` are not evidence for the Python implementation.

# WinScope

**Windows performance diagnostics, with evidence you can inspect.**

WinScope combines a native C++17 Windows collector, transactional session recording, a local browser dashboard, and a repeatable telemetry-writer optimization experiment. It helps answer what was observed, which processes contributed, and whether a change improved a controlled workload.

> Windows is required for real device telemetry. The opt-in simulation mode is clearly labelled. Initial development and portable validation ran on macOS; Windows/API/ETL results are not claimed without a target-machine run. See [validation status](docs/testing.md#current-host-limitations).

## What it does

- Collects CPU, physical memory, process CPU/working set/private bytes/I/O, and aggregate disk throughput/latency using documented Win32 APIs and PDH.
- Separates sampling from storage with a bounded FIFO, transactional SQLite batches, explicit queue-drop/missed-deadline accounting, and graceful drainage.
- Handles protected/exited processes, unavailable counters and PID reuse without inventing measurements.
- Provides live charts, sortable process activity, session selection, JSON reports and before/after comparisons in a loopback-only dashboard.
- Computes valid-sample summaries and sustained-load investigation signals; gaps break threshold windows.
- Compares synchronous and bounded asynchronous telemetry writers with repeated interleaved trials, output-hash verification, CPU time, throughput and record-latency percentiles.

No cloud services, AI models, npm dependencies, or Python packages are required. SQLite is the only external native dependency. WPR/WPA tracing is an optional documented workflow, not an implemented ETW parser.

## Quick start

### Windows

Install Visual Studio C++ Build Tools, CMake, Python and SQLite through vcpkg. See the [full Windows setup](docs/setup-windows.md).

```powershell
$env:VCPKG_ROOT = 'C:\dev\vcpkg'
python scripts/build.py --test
python scripts/winscope.py serve
```

Open **http://127.0.0.1:8765** and start recording. Run without elevation for normal monitoring.

### macOS / Linux development

Requires a C++17 compiler and SQLite development headers/library. The build script uses CMake when available and otherwise the system compiler.

```sh
python3 scripts/build.py --test
python3 scripts/winscope.py serve --simulate
```

Simulation exercises storage, analysis and presentation using synthetic values. It does not monitor macOS/Linux. A host that forbids local socket binding can still run the headless pipeline and tests.

## Headless workflow

```sh
# On Windows: use build/Release/winscope.exe and omit --simulate.
build/winscope --simulate --duration 30 --session baseline
python3 scripts/winscope.py sessions
python3 scripts/winscope.py report baseline --output artifacts/baseline.json
python3 scripts/winscope.py export baseline --output artifacts/baseline.csv
build/winscope --simulate --duration 30 --session candidate
python3 scripts/winscope.py compare baseline candidate
```

Default capture: 60 seconds at 1-second intervals. `--duration` accepts 1..86400 seconds; `--interval` accepts 1000, 2000 or 5000 ms. `--no-processes` disables process enumeration. `--help` lists native options. Place the global Python `--db PATH` option **before** the command:

```sh
python3 scripts/winscope.py --db data/other.db report baseline --cpu-threshold 85 --sustained-seconds 10
```

Data and logs stay under `data/`, excluded from Git. Delete a completed session explicitly:

```sh
python3 scripts/winscope.py delete baseline --confirm baseline
```

## Optimization experiment

```sh
python3 scripts/experiment.py --runs 5 --records 100000 --batch-size 64 --capacity 4096
```

The report records every run, verifies matching output, and summarizes medians in `artifacts/experiment.json` and `.md`. Record completion means flushing to the OS cache, **not durable storage**. More throughput can come with greater p95 latency; inspect both. Follow the [investigation guide](docs/performance-investigation.md) for controlled runs and real WPR/WPA evidence.

## Tests

```sh
python3 scripts/build.py --test
python3 -m unittest discover -s tests -p 'test_*.py' -v
python3 scripts/build.py --sanitize --test  # Unix: ASan + UBSan
```

The GitHub Actions workflow defines Windows/Linux/macOS builds, integration tests, evidence artifacts, a native Windows capture smoke test and Linux sanitizers. Workflow execution remains to be verified after publishing. See [recorded local validation and experiment results](docs/validation-results.md).

## Design and limitations

| Area | Decision |
|---|---|
| CPU | Delta accounting; first observation unavailable; per-process CPU normalized to all logical processors |
| Identity | PID + creation time; names are labels |
| Storage pressure | Drop incoming samples and count them; never silently evict recorded data |
| Quality | NULL for missing values; per-record status; sequence gaps; provisional live summaries |
| Findings | Explainable sustained thresholds, not automatic root-cause claims |
| UI | Small dependency-free local web app; native collection stays in C++ |
| Scope | Windows x64 initial target; system CPU unsupported above 64 logical processors |

Disk counters may be unavailable. Process I/O includes more than disk I/O. Memory growth is not proof of a leak. A hard-killed headless capture can leave unfinished metadata. There is no automatic device tuning, power measurement, kernel driver, direct ETW ingestion or fleet backend.

## Documentation

- [Architecture and failure handling](docs/architecture.md)
- [Metrics, formulas and reference documentation](docs/metrics.md)
- [Windows setup and troubleshooting](docs/setup-windows.md)
- [Optimization experiment and WPR/WPA case study](docs/performance-investigation.md)
- [Testing and current validation status](docs/testing.md)
- [Honest resume positioning](docs/resume.md)

## Repository map

```text
include/winscope/   Typed samples, CPU math, bounded queue, collector/storage contracts
src/               Windows + synthetic collectors, SQLite writer, CLI, benchmark
tests/             Native, Python analysis/lifecycle, and HTTP integration tests
python/winscope/   Read-only analysis, CLI, local HTTP service and process control
web/               Dashboard HTML, CSS, JavaScript
scripts/           Build, experiment, bounded workloads, Windows smoke assertions
docs/              Design, measurement semantics, validation and case-study guidance
```

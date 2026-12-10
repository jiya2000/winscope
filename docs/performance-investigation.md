# Repeatable optimization investigation

## Question

Does moving per-record synchronous telemetry writes to a bounded asynchronous writer with opportunistic batching improve throughput, and what happens to CPU cost and record-completion latency?

The repository contains both implementations of the same deterministic workload. This is a controlled engineering experiment with a deliberately simple baseline, not a discovered defect in Windows or a real production application.

## Run it

Build Release, then:

```powershell
python scripts/experiment.py --runs 5 --records 100000 --batch-size 64 --capacity 4096
```

The script alternates execution order, uses a separate output file for each trial on the same filesystem, verifies the expected byte count and paired SHA-256 hashes, removes the large temporary outputs, and saves every trial in `artifacts/experiment.json`. `artifacts/experiment.md` summarizes medians. It records the OS, processor count, binary hash and Git commit. Keep the worktree clean when recording evidence; the binary hash identifies the actual executable even if built from uncommitted changes.

Try batch limits 1, 16, 64 and 256 with separate output report names. These are limits, not guaranteed batch sizes: the consumer drains whatever is already queued. Capacity bounds queued records; the consumer additionally holds at most one batch. The producer blocks when the queue fills, preserving every record.

## Definitions

- Each record is 256 deterministic bytes with a sequence number and newline.
- The producer is saturated, not a simulation of a specific production arrival rate.
- Synchronous: generate, `fwrite`, `fflush`, observe completion, repeat.
- Batched: generate, enqueue (blocking on backpressure), consumer batches, `fwrite`, `fflush`, observe completion.
- Throughput = total records / measured wall time, including thread startup/drainage in the batched case.
- CPU seconds = process user + kernel CPU time, covering all threads.
- Record latency = creation to the flush completing, including enqueue backpressure and waiting in the queue.
- Flush completion means handed to the OS cache. There is no `fsync`/`FlushFileBuffers`, so **no durable-disk latency or durability claim**.
- Both implementations retain per-record latency samples for percentile computation; this measurement overhead affects absolute results. Record counts are bounded.

A higher throughput can coincide with worse p95 latency. Report both. Output equality and bounded queue behavior are as important as speed. No minimum speedup is asserted by the tests; hardware, filesystem, caching and instrumentation affect results.

## Investigate on Windows with WPR/WPA

Install Windows Performance Toolkit through the Windows ADK. WPR records ETW traces; WPA analyzes them. WinScope does not implement an ETW consumer.

Use an elevated terminal only when the chosen profile requires it. First inspect current WPR state and available profiles:

```powershell
wpr -status
wpr -profiles
```

If another recording is active, leave it alone and coordinate before proceeding. For a short, opt-in capture, use a profile listed by your installation, for example CPU:

```powershell
New-Item -ItemType Directory -Force artifacts | Out-Null
wpr -start CPU -filemode
# Run one sufficiently long trial here. Choose record count based on trial runtime.
.\build\Release\telemetry_bench.exe --mode sync --records 1000000 --output artifacts\trace-sync.bin
wpr -stop artifacts\sync.etl "WinScope synchronous writer"
```

Stop and save promptly: file-mode recordings can grow without limit. Repeat separately for batched mode with matching parameters and a different output/ETL path. Do not overwrite an existing benchmark output. If capture fails, inspect WPR status and error output; do not cancel somebody else's session.

In WPA:

1. Open each ETL and inspect trace/event-loss diagnostics.
2. Filter CPU Usage (Sampled) to `telemetry_bench.exe` and the workload interval.
3. Load symbols for your Release binary (MSVC builds emit debug information and executable PDBs); inspect stacks and time spent writing, copying, synchronization and producer work.
4. Inspect CPU Usage (Precise) for thread scheduling/wait analysis where the profile provides the needed events.
5. If investigating file/disk I/O, choose an appropriate installed profile first. The CPU profile alone need not supply every I/O table. Distinguish file operations from physical disk operations.
6. Record the evidence and limitations; do not equate fewer `fwrite` calls with proven physical disk savings.

Trace capture perturbs timing. Keep the primary untraced repeated benchmark separate from the trace used to explain mechanisms. Do not claim a resolved bottleneck solely from the benchmark summary.

## Case-study template

- Device / OS / CPU / RAM / storage and power mode:
- Commit, binary hash, compiler, build type:
- Workload, batch size, capacity, number of runs:
- Baseline symptom and hypothesis:
- Trace file and exact table / stack / interval inspected:
- Implemented change:
- Baseline and candidate medians, spread, and p95 latency:
- Correctness and queue/shutdown validation:
- Regressions / tradeoffs / remaining uncertainty:

A completed Windows case study must be supplied from a real run. No ETL evidence or Windows performance improvement is fabricated in this repository.

References: [WPR commands](https://learn.microsoft.com/en-us/windows-hardware/test/wpt/wpr-command-line-options), [CPU analysis in WPA](https://learn.microsoft.com/en-us/windows-hardware/test/wpt/cpu-analysis).

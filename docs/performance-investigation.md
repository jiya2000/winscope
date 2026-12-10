# Python optimization experiment

## Question

Does moving per-record synchronous telemetry writes to a bounded asynchronous writer with opportunistic batching improve throughput, and what does it cost in CPU and record-completion latency?

Both implementations are Python and generate identical deterministic records. This is a controlled experiment with a simple baseline, not a discovered defect in Windows or a production application.

```sh
python scripts/experiment.py --runs 5 --records 100000 --batch-size 64 --capacity 4096
```

The runner alternates order, creates outputs on the same filesystem, checks byte counts and paired SHA-256 hashes, saves every trial, and summarizes medians. Environment metadata records Python, OS, CPU count, source hash, Git commit and dirty-worktree status. It also works from a source ZIP without Git metadata. Use a clean worktree for final evidence.

Try maximum batch sizes 1, 16, 64 and 256 with different report paths (`--output artifacts/batch-16.json`). The consumer opportunistically drains already-queued records rather than waiting to fill a batch. Capacity bounds the queue; the consumer additionally holds at most one batch.

## Measurement definitions

- Fixed 256-byte records: sequence number, deterministic padding, newline.
- Synchronous: create, write, flush, observe completion, repeat.
- Batched: create, enqueue (blocking when full), consumer batches/writes/flushes, observe completion.
- Completion = Python `file.write()` and `flush()` have returned. No `fsync` or Windows `FlushFileBuffers`, so no durable-disk latency or durability claim.
- Throughput = records / wall time. Batched wall time includes thread start and drainage.
- Process CPU time covers all threads through `time.process_time()`.
- Record latency runs from creation through flush completion, including queue backpressure and queue waiting.
- The saturated producer is not a realistic model of every telemetry arrival pattern.
- Both variants retain latency samples; record count is bounded and instrumentation affects absolute performance.
- Queue locks, Python object allocation, thread scheduling and the GIL are real costs in the candidate implementation. Fewer write calls do not guarantee a speedup.

Report throughput, CPU, p95 latency, correctness and variation together. Higher throughput with much worse record latency is a tradeoff, not an unconditional improvement. A slower candidate is still useful evidence if you can explain why batching did not help this workload.

## WPR/WPA investigation on Windows

Install Windows Performance Toolkit through Windows ADK. WPR records ETW; WPA analyzes it. WinScope does not parse ETW directly, and a Python implementation can use these external tools.

Inspect `wpr -status` and `wpr -profiles` first. If another recording is active, leave it alone and coordinate. In a terminal elevated only if the selected profile requires it:

```powershell
New-Item -ItemType Directory -Force artifacts | Out-Null
wpr -start CPU -filemode
python scripts/benchmark.py --mode sync --records 1000000 --output artifacts/trace-sync.bin
wpr -stop artifacts/sync.etl "WinScope Python synchronous writer"
```

Repeat separately for batched mode with the same record count/batch/capacity and different output names. The benchmark refuses to overwrite existing output files. Save/stop promptly: file-mode traces can grow without limit. Do not cancel someone else's recording.

In WPA:

1. Inspect trace quality and event-loss diagnostics.
2. Filter to the benchmark's `python.exe` process and workload interval. Multiple Python processes may exist; use PID/time rather than name alone.
3. Inspect CPU Usage (Sampled) and, where the profile supports it, CPU Usage (Precise) for thread/wait behavior.
4. Native stacks can show interpreter, synchronization and OS activity. WPR/WPA alone does not automatically attribute cost to individual Python source lines; use Python profiling as a complementary tool when needed.
5. Use an installed profile with the relevant File/Disk I/O events to investigate I/O. Do not assume the CPU profile provides every I/O table.
6. Keep repeated untraced timing runs separate from explanatory trace captures because tracing itself changes overhead.

A complementary Python profile can be captured with:

```powershell
python -m cProfile -o artifacts/sync.prof scripts/benchmark.py --mode sync --records 100000 --output artifacts/profile-sync.bin
python -m pstats artifacts/sync.prof
```

The main-thread `cProfile` invocation does not automatically profile all code in the worker thread; account for that before comparing profile totals. Timings from profiled and unprofiled runs are not interchangeable.

## Case-study template

- Device, OS, CPU, RAM, storage, power mode:
- Python/psutil version, source hash, clean commit:
- Workload, runs, arrival pattern, batch size, capacity:
- Hypothesis and observation:
- Tool, trace/profile, interval inspected:
- Change and correctness checks:
- Baseline/candidate medians and spread, p95 latency:
- Regressions, limitations and remaining uncertainty:

No Windows ETL analysis is claimed until a real capture has been inspected. Historical C++ benchmark evidence is under `docs/history/` and is not a Python result.

References: [WPR commands](https://learn.microsoft.com/en-us/windows-hardware/test/wpt/wpr-command-line-options), [WPA CPU analysis](https://learn.microsoft.com/en-us/windows-hardware/test/wpt/cpu-analysis), [Python profiling](https://docs.python.org/3/library/profile.html).

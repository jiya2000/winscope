# Understand and explain WinScope in Python

This guide follows the actual implementation. Read each module, run it, then make a small change yourself. A language change does not replace understanding the project.

## 1. Start with a snapshot

Open `python/winscope/models.py`. `Sample` is a dataclass containing system observations, timestamps, status and a list of `ProcessSample` objects. Optional values start as `None` because an unavailable measurement is different from a real zero.

Try changing the synthetic CPU signal in `collectors.py`, capture a short `--simulate` session and inspect the JSON report. This lets you follow the pipeline without relying on OS access.

## 2. Understand cumulative counters

A process CPU counter means CPU seconds consumed since the process started. To estimate current utilization, take a difference:

```python
cpu_delta = current_cpu_seconds - previous_cpu_seconds
percent = 100 * cpu_delta / elapsed_seconds / logical_cpu_count
```

On a four-logical-CPU machine, one CPU-second consumed during one wall-clock second is 25% of total machine capacity. The first observation cannot produce a delta. A negative delta is not negative CPU usage; it invalidates the baseline.

Disk throughput similarly divides a byte-counter delta by elapsed time. Process I/O deltas stay byte counts rather than being confused with rates.

System CPU is based on deltas in mode counters. Windows psutil user/system/idle are already separate; this is different from directly reading GetSystemTimes kernel time. The code avoids double-counting platform-specific fields.

## 3. Handle process lifecycle

Read `PsutilCollector._processes`. A PID can be reused after a process exits. The cache key therefore includes creation time. A new identity starts a new baseline. `AccessDenied` and `NoSuchProcess` become status values, allowing the rest of the capture to continue.

`oneshot()` groups supported process reads; it is not a transaction that freezes the process or the operating system. The final `is_running()` check guards identity outside that cache.

Try the churn workload. Explain why failures are normal when a process disappears between enumeration and reading its counters.

## 4. Follow the bounded queue

Read `recording.py`. The sampler owns timing and collection. The writer owns disk I/O. `queue.Queue(maxsize=32)` limits queued snapshots so slow storage cannot grow memory indefinitely.

There are two different policies in this repository:

- Monitoring uses `put_nowait`: when full, drop the incoming observation and count the loss so sampling is not stalled by disk writes.
- The benchmark uses timed blocking puts: backpressure slows the producer because every output record must be preserved.

The producer-done Event tells the writer that no more observations will arrive. It still drains existing work. The writer-failed Event stops sampling and the exception is surfaced. These are coordination signals, not a claim that Python threads execute CPU-heavy code in parallel.

Try the slow-storage test. Check that stored + dropped + missed equals expected after a successful completed capture.

## 5. Inspect persistence and reports

Read `storage.py`, then `analysis.py`. A SQLite transaction makes a batch atomic. SQL parameters carry data safely; query structure is fixed by the application. The writer owns its connection because SQLite connections are thread-bound by default.

A real Windows CI failure exposed an ownership mistake: `with sqlite3.connect(...)` commits or rolls back, but does not close the connection. The corrected short-lived paths use `with closing(sqlite3.connect(...)) as db, db:`: the inner connection context handles the transaction and the outer `closing` context releases the handle. Regression tests deliberately retain connection references, so they cannot pass merely because garbage collection happened to run.

Reports use only valid measurements. Nearest-rank p95 is a percentile of the observed samples; p95 CPU utilization is different from p95 record-completion latency in the benchmark. A threshold signal requires a sustained window, and missing observations break it. High CPU is evidence of load, not automatically a bug.

Try changing a report threshold through the CLI. Explain why comparing unmatched workloads cannot establish that an optimization caused the difference.

## 6. Explain the dashboard

`server.py` starts a recording subprocess using the same Python interpreter, validated arguments and no shell. SQLite separates collection from presentation. The browser queries stored snapshots, so chart rendering does not call OS APIs.

The server is loopback-only and mutations need a local token. This is a local tool, not a production authentication system. The frontend uses JavaScript; the collector, storage, analysis, control plane and benchmark are Python.

## 7. Discuss the experiment honestly

Read `benchmark.py` and `scripts/experiment.py`. Both variants produce the same bytes, verified with length and SHA-256 checks. Repeated interleaved runs reduce some ordering effects, but do not remove every confounder.

Explain Python's GIL, queue locks, OS caching, batch size and queue delay. A batched implementation may use fewer writes but more CPU or worse latency. Present measured results rather than assuming the candidate is better.

## Interview description

“I built a Python diagnostics toolkit using psutil for OS telemetry. I implemented the recording pipeline, SQLite storage, missing-data handling, process identity tracking, reports and local dashboard. I used tests and repeatable workloads to validate behavior. I can distinguish the code I wrote from the native OS access provided by psutil, and I document which platforms and metrics I actually verified.”

Only add Windows trace investigation or optimization results after performing them. Be open about using development assistance and demonstrate ownership by being able to explain, debug and modify the implementation.

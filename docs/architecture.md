# Python architecture

```mermaid
flowchart LR
    Sampler[Python monotonic scheduler] --> Collector[psutil collector]
    Collector --> Queue[queue.Queue with bounded capacity]
    Queue --> Writer[Python storage thread]
    Writer --> DB[(SQLite WAL)]
    DB --> Analysis[Read-only Python analysis]
    Analysis --> HTTP[Loopback HTTP server]
    HTTP --> Browser[HTML / CSS / JavaScript dashboard]
    Browser --> Control[Start / stop Python subprocess]
    Control --> Sampler
```

## Modules and ownership

`models.py` defines dataclasses. A missing value is `None` (SQLite NULL), not zero. `collectors.py` reads cumulative counters through psutil and computes rates from consecutive observations. This is library-based OS telemetry collection, not a direct Win32/PDH implementation.

`recording.py` owns the sampler. It uses `time.monotonic()` for scheduling, separately storing UTC timestamps from `time.time_ns()`. Supported sampling intervals are 1, 2 and 5 seconds; capture duration is bounded to 24 hours. The initial CPU/disk/process observations establish baselines and remain missing where a rate cannot yet be computed. Collection cycles do not overlap. Overdue slots are counted as missed instead of collected in a catch-up burst.

A standard `queue.Queue(maxsize=...)` separates collection and storage. The sampler uses `put_nowait`; a full queue drops the incoming sample and increments a counter. The writer drains up to eight queued samples per transaction without waiting to fill a batch. Queue depth high-water is an observed estimate from `qsize()`, not exact queue instrumentation. The buffer capacity itself is enforced by `Queue`.

The writer creates its own SQLite connection in its thread; connections are never shared across threads. A producer-done Event lets it drain the queue before exit. A writer-failed Event stops sampling if storage fails. The coordinator joins the worker, then updates final metadata. Exceptions are propagated to the CLI rather than hidden. A signal handler requests a clean stop; the dashboard uses a stop-file sentinel.

Threads separate blocking I/O from sampling. The Python GIL means they are not a promise of parallel Python CPU execution. Sampling overhead includes process enumeration and is reported as `collection_ms`; verify it on the target workload.

## Persistence and migration

SQLite WAL allows concurrent reading and writing. Writes use transactions with foreign keys; an entire batch rolls back on failure. `synchronous=NORMAL` is appropriate for diagnostic capture, but recent commits can be lost in a power failure. It is not a durable business event log.

Schema v2 adds implementation, OS and environment metadata. Existing v1 sessions remain intact and are marked `legacy-cpp`; no old measurement is attributed to Python. Fresh sessions identify `python-psutil` and store Python/psutil versions, OS, architecture and logical CPU count. Comparisons reject different implementations, real-versus-synthetic data, and real data from different operating systems. That validation does not prove comparable hardware or workload.

## Process identity and unsupported fields

Each observed process has a `(pid, creation_time)` identity. `created_ticks` preserves the existing schema field and contains a time-tick value derived from psutil's creation timestamp; it is not a direct Win32 FILETIME read. Reused PIDs get new baselines. Newly created `Process` objects avoid reuse of a cached process iterator object. A final `is_running()` check uses psutil's identity check outside `oneshot()`; exited/reused processes are marked unavailable.

The collector uses `oneshot()` to group supported process reads. Protected-process access failures are visible. If global process enumeration is denied, the system sample is partial and only the current collector process is attempted; this is explicitly reported, not presented as a complete process list.

Windows private commit is stored only when psutil exposes it as `memory_info().private`; VMS and USS are not substituted. Process I/O is unavailable on some platforms. Disk latency stays NULL: psutil does not supply a consistent counterpart to the previous PDH latency metric.

## Local dashboard

`server.py` launches the same Python CLI using `sys.executable`, without a shell, fixed source paths and validated arguments. It allows one managed recording at a time; independent headless recordings are separate. UUIDs name managed sessions, stop sentinels and logs. A managed process that exits without final metadata is marked failed when observed. Hard-killed headless sessions may remain unfinished; no global recovery guesses that another collector is dead.

Only loopback is bound. Host/Origin checks and a random mutation token protect local controls. Static assets are allowlisted and user-derived labels use `textContent`. The service is for one local user, not a remote multi-user deployment.

Read requests use read-only connections and snapshot transactions. Chart history is capped to 300 samples and the latest process table to 200 rows. System/process snapshots refresh every 2 seconds; live aggregate reports refresh at most every 10 seconds. Completed reports are reused until data/selection changes. Indexes support session timelines and process identities.

Raw data remains local and is excluded from Git. Retention is explicit: export, then delete completed sessions through the CLI. Deleted SQLite pages may be reused without immediately shrinking the file.

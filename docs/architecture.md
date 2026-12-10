# Architecture

```mermaid
flowchart LR
    Scheduler[Monotonic scheduler] --> Collector[Win32 / PDH collectors]
    Collector --> Queue[Bounded FIFO]
    Queue --> Writer[Storage worker]
    Writer --> DB[(SQLite WAL)]
    DB --> Analysis[Python read-only analysis]
    Analysis --> HTTP[Loopback HTTP server]
    HTTP --> Browser[Browser dashboard]
    Browser --> Control[Validated start / stop]
    Control --> Scheduler
```

## Native data path

`winscope` is the C++17 executable. The scheduler collects immediately (CPU baselines are missing), then at 1/2/5-second intervals using `steady_clock`. UTC milliseconds are stored separately for display. Collection never overlaps; overdue schedule slots are counted as missed rather than issuing catch-up bursts. Sample sequence numbers retain gaps.

System and process collection run on the sampler thread. Process enumeration is optional and shares the collection cycle deliberately: this keeps one coherent snapshot and a simpler ownership model. Its cost is exposed as `collection_ms`; missed deadlines are visible. A future version could introduce a slower independent process cadence if measured overhead justifies it.

The sampler uses nonblocking `try_push` into a fixed-capacity queue (default 32). If storage falls behind, the **new incoming sample is dropped** and counted. Stored samples are not silently evicted. Disk writes are owned by one worker. It opportunistically batches up to eight samples in one SQLite transaction; it never waits to fill a batch. Shutdown closes the queue, drains it, joins the writer, then updates session metadata. A writer error closes the queue, stops collection, and fails the session. RAII owns SQLite statements, process handles and PDH queries.

SQLite WAL permits a reader and writer concurrently. Foreign keys bind process rows to a system sample. A batch either commits entirely or rolls back. WAL with `synchronous=NORMAL` is intended for diagnostic capture; the newest committed data can be lost on power failure. It is not a durable transaction log for business records.

## Python and dashboard

The standard-library HTTP service launches a fixed collector binary without a shell. A generated UUID names each managed session, stop sentinel and log. The service allows one managed capture at a time; headless collectors are independent. A sentinel asks the collector to stop without forcibly terminating it. Shutdown waits for drainage before falling back to process termination.

API reads use read-only SQLite connections and explicit snapshot transactions. The page loads the last 300 observations and up to 200 latest process rows. Live session reports refresh at most every 10 seconds, separately from the two-second chart/process refresh. Completed reports are reused until selection or data changes. An index on `(session_id, sequence)` keeps latest-process lookup from scanning the full session. Reports aggregate the session separately, with at most 24 hours of system observations per normal CLI capture. Session lists show the latest 200 sessions; older ones remain accessible by ID through the CLI.

Only `127.0.0.1` is bound. Host and Origin checks reject cross-origin requests and unexpected Host headers. Mutations need a random control token embedded in the local page. Static asset paths are allowlisted. Data-dependent labels use `textContent`, not HTML interpolation. This is a single-user local tool, not a multi-tenant web application.

## Data quality and identity

- A missing metric is SQL NULL, never a fabricated zero.
- Each system and process record has a status and explanatory error string.
- Individual process failures do not invalidate successfully collected system metrics.
- Process identity is `(pid, creation FILETIME ticks)`, not name or PID alone.
- A newly observed process initializes CPU/I/O baselines; it does not report zero usage.
- Protected processes can expose CPU but deny memory; that process row becomes partial.
- Expected slots = stored + queue drops + missed deadlines after a successful capture. Live quality is provisional, based on the latest stored sequence.
- A hard process kill may leave the headless session unfinished; do not mistake that for complete data.

## Retention

Captures are duration bounded; there is no silent automatic deletion. Export summaries, then use the explicit CLI delete operation for completed sessions. SQLite can reuse freed pages; deletion need not shrink the file immediately. Raw process names and ETL traces can contain private information and are excluded from source control by default.

## Tradeoffs

A browser UI replaces Qt to avoid a large native UI dependency and keep attention on systems work. Python performs analysis because it makes independent validation and experiments straightforward. The Windows collector remains native C++; simulation is a separate opt-in implementation and is labelled at the session and dashboard level. No ETW parser, kernel driver, automatic tuning, power measurement, or fleet-level service is claimed.

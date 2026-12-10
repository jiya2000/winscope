# Resume positioning

Use completed and verified capabilities only. Native Windows behavior still needs target-machine validation; do not claim ETW trace analysis until you have opened and analyzed real traces.

## Project heading

**WinScope — Windows Performance Diagnostics Toolkit**  
C++17, Win32 API, PDH, SQLite, Python, JavaScript

## Bullets after Windows validation

- Built a Windows diagnostics tool in C++ to collect system CPU, physical memory, process and disk telemetry through Win32 APIs and PDH.
- Designed a bounded asynchronous collection pipeline with transactional SQLite recording, explicit sample-loss accounting and graceful shutdown.
- Developed a local dashboard and session reports with process-level analysis, sustained-load findings, nearest-rank p95 statistics and before/after comparisons.

Replace a general bullet with a specific measured optimization only when you have repeatable Windows results:

- Investigated [specific behavior] using [actual tools used] and implemented [specific change], improving [measured metric] while validating [correctness and relevant tradeoff].

Report both throughput and latency when discussing the batched writer. Local macOS synthetic-workload results do not establish Windows improvement, disk durability, battery gains or production impact.

## Interview evidence

Be ready to explain kernel-includes-idle CPU accounting; per-machine normalization; PID reuse; working set versus private commit; process I/O versus disk I/O; why missing is not zero; queue backpressure versus drops; writer failure and transactional rollback; provisional live quality; sampled thresholds; and why a benchmark speedup does not by itself identify a system bottleneck.

# Telemetry writer experiment

Saturated synthetic producer. Completion means Python file.write + flush to OS cache, not durable disk commit. Latency includes queue backpressure; batching is opportunistic up to the configured limit. Includes Python queue, thread and GIL overhead. No power measurement.

All paired outputs have identical SHA-256 and expected byte counts.

| Metric (median of runs) | Synchronous | Batched |
|---|---:|---:|
| records_per_second | 450459.074 | 485368.958 |
| cpu_seconds | 0.219 | 0.209 |
| latency_p95_us | 3.250 | 10483.542 |
| write_flush_calls | 100000.000 | 1563.000 |

Environment: macOS-27.2.1-arm64-arm-64bit

These results apply to this workload and machine. Review latency and CPU tradeoffs alongside throughput.

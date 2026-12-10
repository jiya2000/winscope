# Telemetry writer experiment

Saturated synthetic producer. Completion means fwrite + fflush to OS cache, not durable disk commit. Latency includes queue backpressure; batching is opportunistic up to the configured limit. No power measurement.

All paired outputs have identical SHA-256 and expected byte counts.

| Metric (median of runs) | Synchronous | Batched |
|---|---:|---:|
| records_per_second | 728982.969 | 7114420.803 |
| cpu_seconds | 0.135 | 0.020 |
| latency_p95_us | 2.625 | 862.291 |
| write_flush_calls | 100000.000 | 1563.000 |

Environment: macOS-27.2.1-arm64-arm-64bit

These results apply to this workload and machine. Review latency and CPU tradeoffs alongside throughput.

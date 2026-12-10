# Measurement semantics

| Metric | Source | Meaning / limit |
|---|---|---|
| System CPU | `GetSystemTimes` | `100 * (delta(kernel + user) - delta(idle)) / delta(kernel + user)`; kernel includes idle. First sample and invalid deltas are unavailable. Unsupported above 64 logical processors. |
| Process CPU | `GetProcessTimes` | `100 * delta(kernel + user) / (elapsed_seconds * 10^7 * logical_processors)`; normalized to total machine capacity. Elapsed time is monotonic per process observation. |
| Physical memory | `GlobalMemoryStatusEx` | Total and available; UI used = total - available, a simplified physical view. |
| Working set | `GetProcessMemoryInfo` | Resident mapped pages; may include shared pages, so summing process values is misleading. |
| Private bytes | `PROCESS_MEMORY_COUNTERS_EX.PrivateUsage` | Private commit charge; distinct from resident memory. |
| Process I/O deltas | `GetProcessIoCounters` | File, network, and device I/O bytes since last successful observation; not physical-disk throughput. Missing across invalid baselines. |
| Disk read/write | PDH `PhysicalDisk(_Total)` bytes/sec | Aggregate physical-disk rates, locale-independent counter registration. Can be unavailable. |
| Disk latency | PDH `Avg. Disk sec/Transfer` | Converted to milliseconds; averages can hide tail latency. Does not measure individual application request latency. |
| Collection time | `steady_clock` | Duration of one full collector cycle, including optional process enumeration. |

PDH success requires both the function return code and the counter value's `CStatus` to be valid. Unavailable counters retain diagnostic codes. Data is sampled at 1, 2 or 5 seconds; it is not a high-frequency profiler.

## Aggregation and findings

Reports use sample-weighted minimum, maximum, mean and nearest-rank p95 over valid values. They state the valid observation count. Missing observations are excluded. Top processes group by PID and creation time; CPU means only cover their observed lifetime, not every second of the entire session.

Default findings require consecutive endpoint observations above 80% CPU or at/below 10% available physical memory for at least 5 seconds. These are **investigation signals**, not diagnoses. Thresholds are configurable through the CLI report command.

Threshold-duration accounting only includes adjacent sequence numbers with positive elapsed separation at most 1.5 times the nominal interval, and both endpoints satisfying the predicate. No duration is inferred after the final sample. Missing values, dropped samples and long gaps break a sustained window. This is an estimate based on observations, not proof of behavior between observations.

Comparison shows descriptive percentage changes in metric means. It rejects mixing synthetic and real sessions. It cannot establish causal improvement without matching workloads, hardware and environmental controls.

## Official references

- [GetSystemTimes](https://learn.microsoft.com/en-us/windows/win32/api/processthreadsapi/nf-processthreadsapi-getsystemtimes)
- [GetProcessTimes](https://learn.microsoft.com/en-us/windows/win32/api/processthreadsapi/nf-processthreadsapi-getprocesstimes)
- [GetProcessMemoryInfo](https://learn.microsoft.com/en-us/windows/win32/api/psapi/nf-psapi-getprocessmemoryinfo)
- [PDH data-status validation](https://learn.microsoft.com/en-us/windows/win32/perfctrs/checking-pdh-interface-return-values)
- [PDH formatted counter values](https://learn.microsoft.com/en-us/windows/win32/api/pdh/nf-pdh-pdhgetformattedcountervalue)

# Python metric definitions

| Metric | Source | Meaning / limitations |
|---|---|---|
| System CPU | `psutil.cpu_times()` | Busy time / total elapsed CPU-counter time. user/system/idle are separate; Windows interrupt/DPC and Linux guest fields are excluded from summation to avoid double counting. Linux iowait is treated as non-busy. Negative counters or no elapsed total yield missing values. |
| Process CPU | `Process.cpu_times()` | `100 * delta(user + system) / monotonic_seconds / logical_cpu_count`. Normalized to total machine capacity. First observations and reused PIDs have no baseline. |
| Physical memory | `psutil.virtual_memory()` | Total and available physical bytes. Dashboard used = total - available, a simplified view. |
| Resident memory | `Process.memory_info().rss` | Windows working set / Unix RSS. Shared pages can appear in multiple processes, so do not sum process values into physical usage. |
| Private bytes | `memory_info().private` when exposed | Windows private commit. Unsupported elsewhere; VMS and USS are not treated as equivalents. |
| Process I/O | `Process.io_counters()` when supported | Byte deltas since the last valid observation. Windows values can include file, network and device I/O. They are not aggregate physical-disk traffic. |
| Disk read/write | `psutil.disk_io_counters()` | Cumulative byte deltas / monotonic seconds. First observation, missing counters and resets are unavailable. Storage abstractions can affect which devices are included. |
| Disk latency | Unavailable | Existing column retained for compatibility; the Python collector leaves it NULL. No fabricated substitute. |
| Collection time | `time.monotonic()` | Full collection cycle duration, including optional process enumeration. |

psutil is pinned to the tested version in `requirements.txt`. Its Windows global CPU path uses `GetSystemTimes`; the initial implementation explicitly declines system CPU above 64 logical processors to avoid processor-group ambiguity. Validate CPU definitions against the target tool and device instead of expecting exact Task Manager equality.

## Status and aggregation

Every system/process record has status plus explanatory errors. Individual protected processes do not invalidate successfully collected system CPU/memory. Unsupported optional process fields remain NULL even if the supported fields are valid. Full-enumeration failures mark the system sample partial and permit an explicitly reported self-only fallback.

Reports compute sample-weighted minimum, maximum, mean and nearest-rank p95 over valid finite values and state the sample count. Process summaries group by PID and creation identity, covering the process's observed lifetime rather than the entire session.

Default findings require at least 5 seconds of consecutive endpoint observations at/above 80% CPU or at/below 10% available physical memory. Missing values, sequence gaps, nonpositive time deltas and gaps above 1.5 times the configured interval break a window. No interval is inferred after the final sample. These are conservative observation-based duration estimates, not continuous measurements or root-cause diagnoses.

Compare matching hardware, load, power mode and duration. A lower mean CPU alone does not prove an improvement if throughput or task completion worsened.

References: [psutil 7.2 documentation](https://psutil.io/7.2/), [current API reference](https://psutil.io/api/), [GetSystemTimes processor-group limitation](https://learn.microsoft.com/en-us/windows/win32/api/processthreadsapi/nf-processthreadsapi-getsystemtimes).

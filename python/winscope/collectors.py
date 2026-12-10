"""psutil adapters and an explicit simulation fixture.

The application owns rate calculations, process identity, missing-data semantics
and scheduling. psutil supplies the platform-specific OS access underneath.
"""
import math
import os
import time
from typing import Mapping, Optional
from .models import ProcessSample, Sample


def cpu_percent(before: Mapping[str, float], after: Mapping[str, float]) -> Optional[float]:
    """CPU time deltas; guest is already part of user/nice on Linux.

    On Windows psutil reports user/system/idle separately (unlike raw
    GetSystemTimes, whose kernel includes idle). DPC/interrupt are included in
    psutil's system counter and must not be added a second time.
    """
    excluded = {'guest', 'guest_nice', 'interrupt', 'dpc'}
    fields = (set(before) & set(after)) - excluded
    deltas = {name: after[name] - before[name] for name in fields}
    if any(not math.isfinite(v) or v < 0 for v in deltas.values()):
        return None
    total = sum(deltas.values())
    idle = deltas.get('idle', 0) + deltas.get('iowait', 0)
    if total <= 0 or idle > total:
        return None
    return max(0.0, min(100.0, (total - idle) / total * 100))


def process_percent(before, after, seconds, processors):
    if after < before or seconds <= 0 or processors <= 0:
        return None
    value = (after - before) / seconds / processors * 100
    return min(100.0, max(0.0, value)) if math.isfinite(value) else None


def counter_delta(before, after):
    return after - before if after >= before else None


def rate(before, after, seconds):
    if seconds <= 0 or after < before:
        return None
    return (after - before) / seconds


class PsutilCollector:
    def __init__(self, processes=True, backend=None, clock=time.monotonic):
        if backend is None:
            try:
                import psutil
            except ImportError as exc:
                raise RuntimeError('Install dependencies: python -m pip install -r requirements.txt') from exc
            backend = psutil
        self.api = backend
        self.clock = clock
        self.include_processes = processes
        self.processors = backend.cpu_count() or 1
        self.previous_cpu = None
        self.previous_disk = None
        self.previous_processes = {}

    def collect(self, sequence, elapsed_ms):
        sample = Sample(sequence, time.time_ns() // 1_000_000, elapsed_ms)
        try:
            current = self.api.cpu_times()._asdict()
            if getattr(self.api, 'WINDOWS', False) and self.processors > 64:
                raise OSError('System CPU unsupported above 64 logical processors with this psutil backend')
            if self.previous_cpu is not None:
                sample.cpu_percent = cpu_percent(self.previous_cpu, current)
            self.previous_cpu = current
            if sample.cpu_percent is None:
                sample.issue('CPU baseline or delta unavailable')
        except (OSError, self.api.Error) as exc:
            self.previous_cpu = None
            sample.issue('CPU collection: ' + str(exc))
        try:
            memory = self.api.virtual_memory()
            sample.memory_total_bytes = memory.total
            sample.memory_available_bytes = memory.available
        except (OSError, self.api.Error) as exc:
            sample.issue('Memory collection: ' + str(exc))
        try:
            disk = self.api.disk_io_counters()
            now = self.clock()
            if disk is None:
                self.previous_disk = None
                sample.issue('Disk counters unavailable')
            else:
                if self.previous_disk is not None:
                    old, then = self.previous_disk
                    sample.disk_read_bps = rate(old.read_bytes, disk.read_bytes, now - then)
                    sample.disk_write_bps = rate(old.write_bytes, disk.write_bytes, now - then)
                    if sample.disk_read_bps is None or sample.disk_write_bps is None:
                        sample.issue('Disk delta unavailable/reset')
                else:
                    sample.issue('Disk baseline initialization')
                self.previous_disk = (disk, now)
        except (OSError, self.api.Error, AttributeError, NotImplementedError) as exc:
            self.previous_disk = None
            sample.issue('Disk collection: ' + str(exc))
        # psutil does not expose a comparable disk-latency metric across platforms.
        # Keep the existing column NULL rather than substitute a different quantity.
        if self.include_processes:
            try:
                self._processes(sample)
            except (OSError, self.api.Error) as exc:
                sample.issue('Process enumeration: ' + str(exc))
        return sample

    def _processes(self, sample):
        current = {}
        # Avoid process_iter's object cache when verifying PID reuse.
        try:
            pids = self.api.pids()
        except (OSError, self.api.Error) as exc:
            sample.issue('Process enumeration: '+str(exc)+'; collecting self only')
            pids = [os.getpid()]
        for pid in pids:
            if pid == 0:
                continue
            record = ProcessSample(pid)
            try:
                process = self.api.Process(pid)
                created = process.create_time()
                # Preserve the schema's time-tick identity field. This is derived
                # from psutil's creation timestamp, not a raw Win32 FILETIME read.
                record.created_ticks = round(created * 1_000_000) * 10 + 116444736000000000
                with process.oneshot():
                    try:
                        record.name = process.name()
                    except (OSError, self.api.Error) as exc:
                        record.issue('Name: ' + str(exc))
                    cpu = None
                    try:
                        times = process.cpu_times()
                        cpu = times.user + times.system
                    except (OSError, self.api.Error) as exc:
                        record.issue('CPU: ' + str(exc))
                    try:
                        memory = process.memory_info()
                        record.working_set_bytes = memory.rss
                        # Windows private commit is not Linux VMS or macOS USS.
                        record.private_bytes = getattr(memory, 'private', None)
                    except (OSError, self.api.Error) as exc:
                        record.issue('Memory: ' + str(exc))
                    io = None
                    if hasattr(process, 'io_counters'):
                        try:
                            io = process.io_counters()
                        except (OSError, self.api.Error, NotImplementedError) as exc:
                            record.issue('I/O: ' + str(exc))
                now = self.clock()
                identity = (pid, record.created_ticks)
                previous = self.previous_processes.get(identity)
                if previous:
                    old_cpu, old_io, then = previous
                    if cpu is not None and old_cpu is not None:
                        record.cpu_percent = process_percent(old_cpu, cpu, now - then, self.processors)
                        if record.cpu_percent is None:
                            record.issue('CPU delta unavailable')
                    if io is not None and old_io is not None:
                        record.read_bytes_delta = counter_delta(old_io.read_bytes, io.read_bytes)
                        record.write_bytes_delta = counter_delta(old_io.write_bytes, io.write_bytes)
                        if record.read_bytes_delta is None or record.write_bytes_delta is None:
                            record.issue('I/O delta unavailable/reset')
                else:
                    record.issue('Process CPU/I/O baseline initialization')
                # Recheck liveness/identity outside oneshot. psutil.is_running()
                # checks creation time, preventing a reused PID from being merged.
                if not process.is_running():
                    raise self.api.NoSuchProcess(pid)
                current[identity] = (cpu, io, now)
            except self.api.AccessDenied as exc:
                record.status = 'access_denied'
                record.error = str(exc)
            except (self.api.NoSuchProcess, self.api.ZombieProcess) as exc:
                record.status = 'unavailable'
                record.error = str(exc)
            except OSError as exc:
                record.status = 'collection_error'
                record.error = str(exc)
            sample.processes.append(record)
        self.previous_processes = current


class SyntheticCollector:
    def __init__(self, processes=True):
        self.include_processes = processes

    def collect(self, sequence, elapsed_ms):
        phase = elapsed_ms / 1000
        sample = Sample(sequence, time.time_ns() // 1_000_000, elapsed_ms,
                        memory_total_bytes=16 * 1024**3,
                        memory_available_bytes=int((7 + math.sin(phase / 15)) * 1024**3),
                        disk_read_bps=2e6 * (1 + math.sin(phase / 5)), disk_write_bps=8e5)
        if sequence:
            sample.cpu_percent = 45 + 35 * math.sin(phase / 8)
        else:
            sample.issue('CPU baseline initialization')
        if self.include_processes:
            process = ProcessSample(4242, 'SIMULATED-workload', created_ticks=1,
                                    working_set_bytes=256 * 1024**2, private_bytes=200 * 1024**2)
            if sequence:
                process.cpu_percent = sample.cpu_percent * .8
                process.read_bytes_delta, process.write_bytes_delta = 2048, 4096
            else:
                process.issue('Process CPU/I/O baseline initialization')
            sample.processes.append(process)
        return sample

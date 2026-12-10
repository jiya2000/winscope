"""Monotonic sampler and bounded storage queue, with visible loss accounting."""
from dataclasses import dataclass
from pathlib import Path
import queue
import threading
import time
import uuid
from .collectors import PsutilCollector, SyntheticCollector
from .storage import Storage


@dataclass
class RecordingResult:
    session_id: str
    expected: int = 0
    dropped: int = 0
    missed: int = 0
    queue_high_water: int = 0


def record(db_path, duration=60, interval_ms=1000, simulated=False, processes=True,
           session_id=None, stop_file=None, queue_capacity=32, storage_delay_ms=0,
           stop_event=None, collector=None):
    if type(duration) is not int or not 1 <= duration <= 86400:
        raise ValueError('Duration must be an integer from 1 to 86400 seconds')
    if interval_ms not in (1000, 2000, 5000):
        raise ValueError('Interval must be 1000, 2000, or 5000 ms')
    if type(queue_capacity) is not int or not 1 <= queue_capacity <= 4096:
        raise ValueError('Queue capacity must be from 1 to 4096')
    if not 0 <= storage_delay_ms <= 10000:
        raise ValueError('Storage delay must be from 0 to 10000 ms')
    collector = collector or (SyntheticCollector(processes) if simulated else PsutilCollector(processes))
    result = RecordingResult(session_id or str(uuid.uuid4()))
    buffer = queue.Queue(maxsize=queue_capacity)
    producer_done, writer_failed = threading.Event(), threading.Event()
    stop_event = stop_event or threading.Event()
    errors = []
    stop_path = Path(stop_file) if stop_file else None

    def store():
        try:
            with Storage(db_path) as storage:
                while not producer_done.is_set() or not buffer.empty():
                    try:
                        batch = [buffer.get(timeout=.05)]
                    except queue.Empty:
                        continue
                    while len(batch) < 8:
                        try:
                            batch.append(buffer.get_nowait())
                        except queue.Empty:
                            break
                    if storage_delay_ms:
                        time.sleep(storage_delay_ms / 1000)
                    storage.write_batch(result.session_id, batch)
        except BaseException as exc:
            errors.append(exc)
            writer_failed.set()

    with Storage(db_path) as metadata:
        metadata.begin_session(result.session_id, simulated, interval_ms, processes)
        writer = threading.Thread(target=store, name='winscope-storage')
        try:
            writer.start()
        except BaseException:
            metadata.finish(result.session_id, 0, 0, 0, 0, 'failed')
            raise
        sampler_error = None
        start = time.monotonic()
        deadline, end, interval = start, start + duration, interval_ms / 1000
        try:
            while not stop_event.is_set() and not writer_failed.is_set() and time.monotonic() < end:
                if stop_path and stop_path.exists():
                    break
                now = time.monotonic()
                if now < deadline:
                    stop_event.wait(min(.05, deadline - now))
                    continue
                sample = collector.collect(result.expected, int((now - start) * 1000))
                sample.collection_ms = (time.monotonic() - now) * 1000
                result.expected += 1
                try:
                    buffer.put_nowait(sample)
                    result.queue_high_water = max(result.queue_high_water, buffer.qsize())
                except queue.Full:
                    result.dropped += 1
                deadline += interval
                after = time.monotonic()
                while deadline < after and deadline < end:
                    result.missed += 1
                    result.expected += 1
                    deadline += interval
        except BaseException as exc:
            sampler_error = exc
        finally:
            producer_done.set()
            writer.join()  # Drain committed work; storage errors break the worker loop.
            failed = sampler_error is not None or bool(errors)
            metadata.finish(result.session_id, result.expected, result.dropped, result.missed,
                            result.queue_high_water, 'failed' if failed else 'completed')
        if errors:
            raise RuntimeError('Storage worker failed: ' + str(errors[0])) from errors[0]
        if sampler_error is not None:
            raise sampler_error
    return result

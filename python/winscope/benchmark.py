"""A saturated telemetry writer experiment in Python, including queue overhead.

Completion is Python file.write + flush to the OS cache, not durable storage.
No speedup is assumed: Python queue/GIL overhead may outweigh reduced writes.
"""
import argparse
import json
from pathlib import Path
import queue
import threading
import time
from .analysis import percentile


def make_record(index):
    return str(index).encode('ascii').ljust(255, b'x') + b'\n'


def run(mode, output, records=100000, batch_size=64, capacity=4096):
    if mode not in ('sync', 'batched'):
        raise ValueError('Mode must be sync or batched')
    if not 1 <= records <= 1000000 or not 1 <= batch_size <= 4096 or not 1 <= capacity <= 65536:
        raise ValueError('Use 1..1000000 records, 1..4096 batch size, 1..65536 capacity')
    latencies, errors = [], []
    writes, high_water = 0, 0
    buffer = queue.Queue(maxsize=capacity)
    producer_done, writer_failed = threading.Event(), threading.Event()
    with Path(output).open('xb') as file:
        def write_batch(batch):
            nonlocal writes
            content = b''.join(payload for _, payload in batch)
            if file.write(content) != len(content):
                raise OSError('Short benchmark write')
            file.flush()
            writes += 1
            completed = time.perf_counter_ns()
            latencies.extend((completed - created) / 1000 for created, _ in batch)

        def consume():
            try:
                while not producer_done.is_set() or not buffer.empty():
                    try:
                        batch = [buffer.get(timeout=.02)]
                    except queue.Empty:
                        continue
                    while len(batch) < batch_size:
                        try:
                            batch.append(buffer.get_nowait())
                        except queue.Empty:
                            break
                    write_batch(batch)
            except BaseException as exc:
                errors.append(exc)
                writer_failed.set()

        cpu_start, start = time.process_time(), time.perf_counter()
        if mode == 'sync':
            for index in range(records):
                created = time.perf_counter_ns()
                write_batch([(created, make_record(index))])
        else:
            worker = threading.Thread(target=consume, name='benchmark-writer')
            worker.start()
            try:
                for index in range(records):
                    created = time.perf_counter_ns()
                    record = (created, make_record(index))
                    while not writer_failed.is_set():
                        try:
                            buffer.put(record, timeout=.02)
                            high_water = max(high_water, buffer.qsize())
                            break
                        except queue.Full:
                            continue
                    if writer_failed.is_set():
                        break
            finally:
                producer_done.set()
                worker.join()
            if errors:
                raise RuntimeError('Benchmark writer failed') from errors[0]
        wall, cpu = time.perf_counter() - start, time.process_time() - cpu_start
    if len(latencies) != records:
        raise RuntimeError('Incomplete benchmark output')
    return dict(mode=mode, records=records, bytes=records * 256, wall_seconds=wall,
                cpu_seconds=cpu, records_per_second=records / wall,
                latency_mean_us=sum(latencies) / len(latencies),
                latency_p50_us=percentile(latencies, .5), latency_p95_us=percentile(latencies, .95),
                latency_p99_us=percentile(latencies, .99), write_flush_calls=writes,
                queue_high_water=high_water)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--mode', choices=['sync', 'batched'], required=True)
    parser.add_argument('--output', type=Path, required=True)
    parser.add_argument('--records', type=int, default=100000)
    parser.add_argument('--batch-size', type=int, default=64)
    parser.add_argument('--capacity', type=int, default=4096)
    args = parser.parse_args()
    print(json.dumps(run(args.mode, args.output, args.records, args.batch_size, args.capacity)))


if __name__ == '__main__':
    main()

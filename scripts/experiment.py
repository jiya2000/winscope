#!/usr/bin/env python3
"""Run an interleaved experiment. Save all trials, verify bytes, summarize medians."""
import argparse
import hashlib
import json
import pathlib
import platform
import statistics
import subprocess
import tempfile
import time
import sys
import os

ROOT = pathlib.Path(__file__).resolve().parents[1]


def fingerprint(path):
    digest = hashlib.sha256()
    with path.open('rb') as stream:
        for block in iter(lambda: stream.read(1024*1024), b''):
            digest.update(block)
    return digest.hexdigest()


def main():
    p = argparse.ArgumentParser()
    p.add_argument('--runs', type=int, default=5)
    p.add_argument('--records', type=int, default=100000)
    p.add_argument('--batch-size', type=int, default=64)
    p.add_argument('--capacity', type=int, default=4096)
    p.add_argument('--output', type=pathlib.Path, default=ROOT/'artifacts/experiment.json')
    a = p.parse_args()
    if not 2 <= a.runs <= 30 or not 1 <= a.records <= 1000000:
        p.error('Use 2..30 runs and 1..1000000 records')
    a.output.parent.mkdir(parents=True, exist_ok=True)
    trials = []
    # Outputs share a filesystem; reverse order every run to reduce order bias.
    with tempfile.TemporaryDirectory(prefix='winscope-bench-', dir=str(a.output.parent)) as directory:
        root = pathlib.Path(directory)
        for run in range(a.runs):
            modes = ['sync', 'batched'] if run % 2 == 0 else ['batched', 'sync']
            hashes = []
            for mode in modes:
                output = root / ('%d-%s.bin' % (run, mode))
                command = [sys.executable, str(ROOT/'scripts/benchmark.py'), '--mode', mode, '--records', str(a.records),
                           '--batch-size', str(a.batch_size), '--capacity', str(a.capacity), '--output', str(output)]
                result = json.loads(subprocess.check_output(command, text=True))
                if output.stat().st_size != a.records * 256 or result['records'] != a.records:
                    raise RuntimeError('Output size/count mismatch')
                result.update(run=run, sha256=fingerprint(output))
                hashes.append(result['sha256'])
                trials.append(result)
                output.unlink()
            if len(set(hashes)) != 1:
                raise RuntimeError('Correctness failure: synchronous and batched output differ')
    keys = ['records_per_second', 'cpu_seconds', 'latency_p95_us', 'write_flush_calls']
    medians = {mode: {key: statistics.median(t[key] for t in trials if t['mode'] == mode) for key in keys}
               for mode in ['sync', 'batched']}
    source_hash = hashlib.sha256()
    for path in sorted((ROOT/'python/winscope').glob('*.py')) + [ROOT/'scripts/benchmark.py', ROOT/'scripts/experiment.py']:
        source_hash.update(str(path.relative_to(ROOT)).encode())
        source_hash.update(path.read_bytes())
    try:
        commit = subprocess.check_output(['git', 'rev-parse', 'HEAD'], cwd=ROOT, text=True, stderr=subprocess.DEVNULL).strip()
        dirty = bool(subprocess.check_output(['git', 'status', '--porcelain'], cwd=ROOT, text=True))
    except (OSError, subprocess.CalledProcessError):
        commit, dirty = None, None
    report = dict(implementation='python', environment=dict(platform=platform.platform(), python=platform.python_version(),
                                   logical_processors=os.cpu_count(), timestamp_utc=time.strftime('%Y-%m-%dT%H:%M:%SZ', time.gmtime()),
                                   source_sha256=source_hash.hexdigest(), git_commit=commit, worktree_dirty=dirty),
                  configuration=dict(runs=a.runs, records=a.records, batch_size=a.batch_size, capacity=a.capacity),
                  correctness='All paired outputs have identical SHA-256 and expected byte counts.',
                  semantics='Saturated synthetic producer. Completion means Python file.write + flush to OS cache, not durable disk commit. Latency includes queue backpressure; batching is opportunistic up to the configured limit. Includes Python queue, thread and GIL overhead. No power measurement.',
                  medians=medians, trials=trials)
    a.output.write_text(json.dumps(report, indent=2)+'\n', encoding='utf-8')
    markdown = ['# Telemetry writer experiment', '', report['semantics'], '', report['correctness'], '',
                '| Metric (median of runs) | Synchronous | Batched |', '|---|---:|---:|']
    for key in keys:
        markdown.append('| %s | %.3f | %.3f |' % (key, medians['sync'][key], medians['batched'][key]))
    markdown += ['', 'Environment: '+report['environment']['platform'], '',
                 'These results apply to this workload and machine. Review latency and CPU tradeoffs alongside throughput.']
    a.output.with_suffix('.md').write_text('\n'.join(markdown)+'\n', encoding='utf-8')
    print(json.dumps(medians, indent=2))
    print('Saved', a.output)


if __name__ == '__main__':
    main()

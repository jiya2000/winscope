"""Read-only analysis; missing values are never replaced with zero."""
import math
import sqlite3
from pathlib import Path


def connect(path):
    uri = Path(path).resolve().as_uri() + '?mode=ro'
    db = sqlite3.connect(uri, uri=True, timeout=5)
    try:
        db.row_factory = sqlite3.Row
        db.execute('PRAGMA query_only=ON')
        return db
    except BaseException:
        db.close()
        raise


def percentile(values, quantile):
    """Nearest-rank percentile, including the one-element case."""
    values = sorted(v for v in values if v is not None and math.isfinite(v))
    return values[max(0, math.ceil(quantile * len(values)) - 1)] if values else None


def statistics(values):
    values = [v for v in values if v is not None and math.isfinite(v)]
    if not values:
        return dict(count=0, minimum=None, maximum=None, mean=None, p95=None)
    return dict(count=len(values), minimum=min(values), maximum=max(values),
                mean=sum(values) / len(values), p95=percentile(values, .95))


def list_sessions(db):
    return [dict(row) for row in db.execute('''
        SELECT s.*, (SELECT COUNT(*) FROM samples x WHERE x.session_id=s.id) AS stored_samples
        FROM sessions s ORDER BY started_utc_ms DESC LIMIT 200''')]


def get_session(db, session_id):
    row = db.execute('SELECT * FROM sessions WHERE id=?', (session_id,)).fetchone()
    if row is None:
        raise KeyError('Session not found')
    session = dict(row)
    session.setdefault('implementation', 'legacy-cpp')
    session.setdefault('platform', 'unknown')
    return session


def timeline(db, session_id, limit=300):
    get_session(db, session_id)
    rows = db.execute('''SELECT * FROM samples WHERE session_id=?
                         ORDER BY sequence DESC LIMIT ?''', (session_id, limit)).fetchall()
    return [dict(row) for row in reversed(rows)]


def processes(db, session_id):
    get_session(db, session_id)
    return [dict(row) for row in db.execute('''SELECT * FROM process_samples
        WHERE session_id=? AND sequence=(SELECT MAX(sequence) FROM samples WHERE session_id=?)
        ORDER BY cpu_percent DESC, working_set_bytes DESC LIMIT 200''', (session_id, session_id))]


def threshold_windows(rows, interval_ms, predicate, minimum_seconds=5):
    """Count only adjacent, valid, above-threshold endpoint pairs. Gaps break windows.

    No interval is inferred after the last sample. Thus observed time is conservative,
    not an assertion that the signal stayed constant between samples.
    """
    windows, run, total = [], None, 0.0
    for left, right in zip(rows, rows[1:]):
        delta = right['elapsed_ms'] - left['elapsed_ms']
        valid = (right['sequence'] == left['sequence'] + 1 and
                 0 < delta <= interval_ms * 1.5 and predicate(left) and predicate(right))
        if valid:
            seconds = delta / 1000
            total += seconds
            if run is None:
                run = dict(start_ms=left['elapsed_ms'], end_ms=right['elapsed_ms'], seconds=seconds)
            else:
                run['end_ms'] = right['elapsed_ms']
                run['seconds'] += seconds
        else:
            if run and run['seconds'] >= minimum_seconds:
                windows.append(run)
            run = None
    if run and run['seconds'] >= minimum_seconds:
        windows.append(run)
    return dict(observed_seconds=total, sustained_windows=windows)


def report(db, session_id, cpu_threshold=80.0, memory_threshold=10.0, sustained_seconds=5.0):
    if not 0 <= cpu_threshold <= 100 or not 0 <= memory_threshold <= 100 or sustained_seconds <= 0:
        raise ValueError('Invalid thresholds')
    session = get_session(db, session_id)
    rows = [dict(r) for r in db.execute('SELECT * FROM samples WHERE session_id=? ORDER BY sequence', (session_id,))]
    columns = ['cpu_percent', 'collection_ms', 'memory_available_bytes', 'disk_read_bps', 'disk_write_bps', 'disk_latency_ms']
    metrics = {name: statistics(row[name] for row in rows) for name in columns}
    cpu = threshold_windows(rows, session['interval_ms'],
                            lambda r: r['cpu_percent'] is not None and r['cpu_percent'] >= cpu_threshold,
                            sustained_seconds)
    memory = threshold_windows(rows, session['interval_ms'],
                               lambda r: r['memory_total_bytes'] is not None and r['memory_total_bytes'] > 0 and
                               r['memory_available_bytes'] is not None and
                               r['memory_available_bytes'] / r['memory_total_bytes'] * 100 <= memory_threshold,
                               sustained_seconds)
    top = [dict(r) for r in db.execute('''SELECT pid, created_ticks, MAX(name) AS name,
        AVG(cpu_percent) AS mean_cpu_percent, MAX(working_set_bytes) AS peak_working_set_bytes,
        MAX(private_bytes) AS peak_private_bytes, COUNT(cpu_percent) AS cpu_sample_count,
        COUNT(*) AS sample_count FROM process_samples WHERE session_id=? AND created_ticks IS NOT NULL
        GROUP BY pid,created_ticks ORDER BY mean_cpu_percent DESC LIMIT 10''', (session_id,))]
    process_errors = dict(db.execute('''SELECT status,COUNT(*) FROM process_samples
        WHERE session_id=? AND status!='valid' GROUP BY status''', (session_id,)).fetchall())
    expected = max(session['expected_samples'], rows[-1]['sequence'] + 1 if rows else 0)
    alerts = []
    if cpu['sustained_windows']:
        alerts.append(dict(kind='sustained_cpu', evidence=cpu,
                           interpretation='Sustained CPU load; high utilization alone does not establish a fault.'))
    if memory['sustained_windows']:
        alerts.append(dict(kind='low_available_memory', evidence=memory,
                           interpretation='Low available memory; paging and workload evidence are needed to establish pressure.'))
    status_counts = {}
    for row in rows:
        status_counts[row['status']] = status_counts.get(row['status'], 0) + 1
    return dict(session=session, metrics=metrics, top_processes=top, alerts=alerts,
                thresholds=dict(cpu_percent=cpu_threshold, available_memory_percent=memory_threshold,
                                sustained_seconds=sustained_seconds),
                time_above_cpu_threshold=cpu, low_available_memory=memory,
                quality=dict(stored_samples=len(rows), expected_samples=expected,
                             missing_samples=max(0, expected-len(rows)),
                             dropped_samples=session['dropped_samples'], missed_intervals=session['missed_intervals'],
                             system_status_counts=status_counts, process_status_counts=process_errors,
                             provisional=session['status'] != 'completed',
                             incomplete=session['status'] != 'completed'),
                notes=['Statistics are sample-weighted; CPU is normalized to total machine capacity.',
                       'Threshold durations use consecutive above-threshold observations; gaps are excluded.',
                       'Process I/O includes file, network and device I/O; it is not physical-disk traffic.',
                       'Resident memory is psutil RSS; private bytes are Windows private commit when available. Unsupported fields stay NULL.',
                       'Disk throughput alone does not establish saturation. Disk latency is unavailable in the Python collector.'])


def compare(db, baseline_id, candidate_id):
    baseline, candidate = report(db, baseline_id), report(db, candidate_id)
    if baseline['session']['simulated'] != candidate['session']['simulated']:
        raise ValueError('Cannot compare a simulated session with a real session')
    if baseline['session']['implementation'] != candidate['session']['implementation']:
        raise ValueError('Cannot compare sessions from different collector implementations')
    if not baseline['session']['simulated'] and baseline['session']['platform'] != candidate['session']['platform']:
        raise ValueError('Cannot compare real telemetry from different operating systems')
    changes = {}
    for key in baseline['metrics']:
        a, b = baseline['metrics'][key]['mean'], candidate['metrics'][key]['mean']
        changes[key] = dict(baseline_mean=a, candidate_mean=b,
                            change_percent=((b-a)/a*100) if a not in (None, 0) and b is not None else None)
    return dict(baseline=baseline_id, candidate=candidate_id, metrics=changes,
                note='Descriptive comparison only. Match hardware, workload, duration and environment before attributing causality.')

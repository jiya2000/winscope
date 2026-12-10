from contextlib import closing
import argparse
import csv
import json
import sqlite3
import sys
import signal
import threading
from pathlib import Path
from . import analysis


def main():
    p = argparse.ArgumentParser(prog='python -m winscope')
    p.add_argument('--db', default='data/winscope.db')
    commands = p.add_subparsers(dest='command', required=True)
    commands.add_parser('sessions')
    r = commands.add_parser('report')
    r.add_argument('session')
    r.add_argument('--cpu-threshold', type=float, default=80)
    r.add_argument('--memory-threshold', type=float, default=10)
    r.add_argument('--sustained-seconds', type=float, default=5)
    r.add_argument('--output', type=Path)
    c = commands.add_parser('compare')
    c.add_argument('baseline')
    c.add_argument('candidate')
    e = commands.add_parser('export')
    e.add_argument('session')
    e.add_argument('--output', required=True, type=Path)
    d = commands.add_parser('delete')
    d.add_argument('session')
    d.add_argument('--confirm', required=True, help='Repeat the session ID to delete it')
    s = commands.add_parser('serve')
    s.add_argument('--port', type=int, default=8765)
    s.add_argument('--simulate', action='store_true')
    r = commands.add_parser('record', help='Collect system telemetry into SQLite')
    r.add_argument('--duration', type=int, default=60)
    r.add_argument('--interval', type=int, default=1000)
    r.add_argument('--simulate', action='store_true')
    r.add_argument('--no-processes', action='store_true')
    r.add_argument('--session')
    r.add_argument('--stop-file', type=Path)
    r.add_argument('--queue-capacity', type=int, default=32)
    r.add_argument('--storage-delay-ms', type=int, default=0, help='Slow storage for a bounded failure test')
    a = p.parse_args()
    if a.command == 'record':
        from .recording import record
        stop = threading.Event()
        previous = {}
        def request_stop(*_):
            stop.set()
        for signum in (signal.SIGINT, signal.SIGTERM):
            previous[signum] = signal.signal(signum, request_stop)
        try:
            result = record(a.db, a.duration, a.interval, a.simulate, not a.no_processes,
                            a.session, a.stop_file, a.queue_capacity, a.storage_delay_ms, stop)
            print(json.dumps(vars(result)))
        finally:
            for signum, handler in previous.items():
                signal.signal(signum, handler)
        return
    if a.command == 'serve':
        from .server import serve
        return serve(a.db, a.port, a.simulate)
    if a.command == 'delete':
        import sqlite3
        if a.confirm != a.session:
            p.error('--confirm must match the session ID')
        with closing(sqlite3.connect(Path(a.db).resolve().as_uri()+'?mode=rw', uri=True)) as db, db:
            db.execute('PRAGMA foreign_keys=ON')
            row = db.execute('SELECT status FROM sessions WHERE id=?', (a.session,)).fetchone()
            if row is None:
                p.error('Session not found')
            if row[0] == 'recording':
                p.error('Cannot delete a recording session')
            db.execute('DELETE FROM sessions WHERE id=?', (a.session,))
        print('Deleted session', a.session)
        return
    db = analysis.connect(a.db)
    try:
        if a.command == 'sessions':
            result = analysis.list_sessions(db)
        elif a.command == 'report':
            result = analysis.report(db, a.session, a.cpu_threshold, a.memory_threshold, a.sustained_seconds)
        elif a.command == 'compare':
            result = analysis.compare(db, a.baseline, a.candidate)
        else:
            analysis.get_session(db, a.session)
            a.output.parent.mkdir(parents=True, exist_ok=True)
            with a.output.open('x', newline='', encoding='utf-8') as file:
                writer = csv.writer(file)
                cursor = db.execute('SELECT * FROM samples WHERE session_id=? ORDER BY sequence', (a.session,))
                writer.writerow(col[0] for col in cursor.description)
                writer.writerows(cursor)
            print(a.output)
            return
        text = json.dumps(result, indent=2, allow_nan=False)
        if getattr(a, 'output', None):
            a.output.parent.mkdir(parents=True, exist_ok=True)
            a.output.write_text(text+'\n', encoding='utf-8')
        else:
            print(text)
    finally:
        db.close()


def cli():
    try:
        main()
    except (OSError, ValueError, KeyError, sqlite3.Error, RuntimeError) as exc:
        print('winscope:', exc, file=sys.stderr)
        sys.exit(1)


if __name__ == '__main__':
    cli()

"""Transactional SQLite storage. The recording thread owns its connection."""
from dataclasses import asdict
import json
from pathlib import Path
import platform
import sqlite3
import time
from . import __version__

SCHEMA = '''
CREATE TABLE IF NOT EXISTS sessions(
 id TEXT PRIMARY KEY, started_utc_ms INTEGER NOT NULL, ended_utc_ms INTEGER,
 interval_ms INTEGER NOT NULL, simulated INTEGER NOT NULL, processes_enabled INTEGER NOT NULL,
 app_version TEXT NOT NULL, expected_samples INTEGER DEFAULT 0, dropped_samples INTEGER DEFAULT 0,
 missed_intervals INTEGER DEFAULT 0, queue_high_water INTEGER DEFAULT 0, status TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS samples(
 session_id TEXT NOT NULL REFERENCES sessions(id) ON DELETE CASCADE, sequence INTEGER NOT NULL,
 utc_ms INTEGER NOT NULL, elapsed_ms INTEGER NOT NULL, collection_ms REAL NOT NULL,
 cpu_percent REAL, memory_total_bytes INTEGER, memory_available_bytes INTEGER,
 disk_read_bps REAL, disk_write_bps REAL, disk_latency_ms REAL,
 status TEXT NOT NULL, error TEXT NOT NULL, PRIMARY KEY(session_id,sequence));
CREATE TABLE IF NOT EXISTS process_samples(
 session_id TEXT NOT NULL, sequence INTEGER NOT NULL, pid INTEGER NOT NULL,
 created_ticks INTEGER, name TEXT NOT NULL, cpu_percent REAL, working_set_bytes INTEGER,
 private_bytes INTEGER, read_bytes_delta INTEGER, write_bytes_delta INTEGER,
 status TEXT NOT NULL, error TEXT NOT NULL,
 FOREIGN KEY(session_id,sequence) REFERENCES samples(session_id,sequence) ON DELETE CASCADE);
CREATE INDEX IF NOT EXISTS process_identity ON process_samples(session_id,pid,created_ticks,sequence);
CREATE INDEX IF NOT EXISTS process_timeline ON process_samples(session_id,sequence);
'''


class Storage:
    def __init__(self, path):
        path = Path(path)
        path.parent.mkdir(parents=True, exist_ok=True)
        self.db = sqlite3.connect(str(path), timeout=5)
        try:
            version = self.db.execute('PRAGMA user_version').fetchone()[0]
            if version > 2:
                raise ValueError('Unsupported database schema version')
            self.db.execute('PRAGMA journal_mode=WAL')
            self.db.execute('PRAGMA synchronous=NORMAL')
            self.db.execute('PRAGMA foreign_keys=ON')
            self.db.executescript(SCHEMA)
            with self.db:
                self.db.execute('BEGIN IMMEDIATE')
                columns = {row[1] for row in self.db.execute('PRAGMA table_info(sessions)')}
                for name, default in [('implementation', 'legacy-cpp'), ('platform', 'unknown'), ('environment_json', '{}')]:
                    if name not in columns:
                        # Column names/defaults are fixed application constants.
                        self.db.execute("ALTER TABLE sessions ADD COLUMN %s TEXT NOT NULL DEFAULT '%s'" % (name, default))
                self.db.execute('PRAGMA user_version=2')
        except BaseException:
            self.db.close()
            raise

    def begin_session(self, session_id, simulated, interval_ms, processes):
        environment = dict(platform=platform.platform(), python=platform.python_version(),
                           machine=platform.machine())
        if not simulated:
            import psutil
            environment.update(psutil=psutil.__version__, logical_processors=psutil.cpu_count())
        with self.db:
            self.db.execute('''INSERT INTO sessions(id,started_utc_ms,interval_ms,simulated,
                processes_enabled,app_version,status,implementation,platform,environment_json)
                VALUES(?,?,?,?,?,?,'recording','python-psutil',?,?)''',
                (session_id, time.time_ns() // 1_000_000, interval_ms, simulated, processes,
                 __version__, platform.system(), json.dumps(environment)))

    def write_batch(self, session_id, samples):
        with self.db:
            for sample in samples:
                values = asdict(sample)
                processes = values.pop('processes')
                # Explicit columns make schema evolution independent of column order.
                columns = list(values)
                self.db.execute('INSERT INTO samples(session_id,%s) VALUES(%s)' %
                                (','.join(columns), ','.join('?' for _ in range(len(columns)+1))),
                                [session_id] + [values[key] for key in columns])
                for process in processes:
                    columns = list(process)
                    self.db.execute('INSERT INTO process_samples(session_id,sequence,%s) VALUES(%s)' %
                                    (','.join(columns), ','.join('?' for _ in range(len(columns)+2))),
                                    [session_id, sample.sequence] + [process[key] for key in columns])

    def finish(self, session_id, expected, dropped, missed, high_water, status):
        with self.db:
            self.db.execute('''UPDATE sessions SET ended_utc_ms=?,expected_samples=?,dropped_samples=?,
                missed_intervals=?,queue_high_water=?,status=? WHERE id=?''',
                (time.time_ns() // 1_000_000, expected, dropped, missed, high_water, status, session_id))

    def close(self):
        self.db.close()

    def __enter__(self):
        return self

    def __exit__(self, *_):
        self.close()

from contextlib import closing
from pathlib import Path
import sqlite3
import sys
import tempfile
import threading
import unittest
from unittest.mock import patch

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'python'))
from winscope.collectors import SyntheticCollector
from winscope.recording import record
from winscope.storage import SCHEMA, Storage
from winscope.server import Controller
from types import SimpleNamespace


class StorageTests(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory()
        self.path=Path(self.temp.name)/'test.db'

    def tearDown(self):
        self.temp.cleanup()

    def test_transaction_rolls_back_whole_batch_and_null_is_preserved(self):
        collector=SyntheticCollector()
        first=collector.collect(0,0)
        with Storage(self.path) as storage:
            storage.begin_session('test',True,1000,True)
            storage.write_batch('test',[first])
            with self.assertRaises(sqlite3.IntegrityError):
                storage.write_batch('test',[collector.collect(1,1000),first])
            rows=storage.db.execute('SELECT cpu_percent FROM samples').fetchall()
            self.assertEqual(rows,[(None,)])

    def test_schema_v1_migration_preserves_old_session_identity(self):
        with closing(sqlite3.connect(str(self.path))) as db, db:
            db.executescript(SCHEMA)
            db.execute('''INSERT INTO sessions(id,started_utc_ms,interval_ms,simulated,
                processes_enabled,app_version,status) VALUES('legacy',1,1000,1,1,'0.1.0','completed')''')
            db.execute('PRAGMA user_version=1')
        with Storage(self.path) as storage:
            storage.begin_session('python',True,1000,True)
            old=storage.db.execute("SELECT implementation FROM sessions WHERE id='legacy'").fetchone()[0]
            new=storage.db.execute("SELECT implementation FROM sessions WHERE id='python'").fetchone()[0]
            self.assertEqual(old,'legacy-cpp')
            self.assertEqual(new,'python-psutil')
            self.assertEqual(storage.db.execute('PRAGMA user_version').fetchone()[0],2)

    def test_unknown_future_schema_is_rejected(self):
        with closing(sqlite3.connect(str(self.path))) as db, db:
            db.execute('PRAGMA user_version=99')
        with self.assertRaises(ValueError):
            Storage(self.path)

    def test_storage_failure_stops_recording_and_marks_failed(self):
        with patch.object(Storage,'write_batch',side_effect=sqlite3.OperationalError('disk full')):
            with self.assertRaisesRegex(RuntimeError,'disk full'):
                record(self.path,duration=3,simulated=True,session_id='failure')
        with closing(sqlite3.connect(str(self.path))) as db, db:
            self.assertEqual(db.execute("SELECT status FROM sessions WHERE id='failure'").fetchone()[0],'failed')

    def test_sampler_failure_drains_and_marks_failed(self):
        class BrokenCollector:
            def collect(self,*_):
                raise ValueError('collector failed')
        with self.assertRaisesRegex(ValueError,'collector failed'):
            record(self.path,simulated=True,session_id='bad',collector=BrokenCollector())
        with closing(sqlite3.connect(str(self.path))) as db, db:
            self.assertEqual(db.execute("SELECT status FROM sessions WHERE id='bad'").fetchone()[0],'failed')

    def test_preexisting_stop_does_not_deadlock_writer(self):
        stop=threading.Event()
        stop.set()
        result=record(self.path,simulated=True,stop_event=stop)
        self.assertEqual(result.expected,0)

    def test_process_cleanup_survives_corrupt_database(self):
        self.path.write_bytes(b'not a database')
        controller=Controller(self.path, simulated=True)
        controller.child=SimpleNamespace(poll=lambda:1, returncode=1)
        controller.session='failed-before-schema'
        state=controller.state()
        self.assertFalse(state['recording'])
        self.assertEqual(state['last_exit'],1)
        self.assertIsNotNone(state['recovery_error'])

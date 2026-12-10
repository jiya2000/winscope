"""Keep references alive to detect leaks that garbage collection can conceal.

On Windows an open SQLite connection can prevent temporary database deletion.
Checking closure directly makes that regression reproducible on every platform.
"""
from contextlib import closing
from pathlib import Path
import sqlite3
import sys
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'python'))
from winscope import analysis
from winscope.__main__ import main
from winscope.server import Controller
from winscope.storage import Storage


class TrackedConnection(sqlite3.Connection):
    closed = False

    def close(self):
        self.closed = True
        super().close()


class ConnectionLifetimeTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.path = Path(self.temp.name) / 'test.db'
        with Storage(self.path) as storage:
            storage.begin_session('test', True, 1000, True)
        self.opened = []
        self.original_connect = sqlite3.connect

    def tearDown(self):
        # Cleanup after a failed assertion too; retaining references is intentional.
        for connection in self.opened:
            connection.close()
        self.temp.cleanup()

    def connect(self, *args, **kwargs):
        kwargs['factory'] = TrackedConnection
        connection = self.original_connect(*args, **kwargs)
        self.opened.append(connection)
        return connection

    def assert_closed(self):
        self.assertTrue(self.opened)
        self.assertTrue(all(connection.closed for connection in self.opened))

    def test_controller_recovery_commits_and_closes(self):
        controller = Controller(self.path, simulated=True)
        controller.session = 'test'
        controller.child = SimpleNamespace(poll=lambda: 1, returncode=1)
        with patch('winscope.server.sqlite3.connect', side_effect=self.connect):
            self.assertFalse(controller.state()['recording'])
        self.assert_closed()
        with closing(self.original_connect(str(self.path))) as db:
            self.assertEqual(db.execute('SELECT status FROM sessions').fetchone()[0], 'failed')

    def test_controller_recovery_error_still_closes(self):
        controller = Controller(self.path, simulated=True)
        controller.session = 'test'
        controller.child = SimpleNamespace(poll=lambda: 1, returncode=1)
        self.path.write_bytes(b'not a database')
        with patch('winscope.server.sqlite3.connect', side_effect=self.connect):
            state = controller.state()
        self.assertIsNotNone(state['recovery_error'])
        self.assert_closed()

    def test_delete_cli_commits_and_closes(self):
        with closing(self.original_connect(str(self.path))) as db, db:
            db.execute("UPDATE sessions SET status='completed'")
        argv = ['winscope', '--db', str(self.path), 'delete', 'test', '--confirm', 'test']
        with patch('sys.argv', argv), patch('winscope.__main__.sqlite3.connect', side_effect=self.connect):
            main()
        self.assert_closed()
        with closing(self.original_connect(str(self.path))) as db:
            self.assertEqual(db.execute('SELECT COUNT(*) FROM sessions').fetchone()[0], 0)

    def test_delete_cli_error_rolls_back_and_closes(self):
        argv = ['winscope', '--db', str(self.path), 'delete', 'test', '--confirm', 'test']
        with patch('sys.argv', argv), patch('winscope.__main__.sqlite3.connect', side_effect=self.connect):
            with self.assertRaises(SystemExit):
                main()  # Refuses deletion of the recording session.
        self.assert_closed()
        with closing(self.original_connect(str(self.path))) as db:
            self.assertEqual(db.execute('SELECT COUNT(*) FROM sessions').fetchone()[0], 1)

    def test_analysis_initialization_failure_closes_connection(self):
        class FailingConnection(TrackedConnection):
            def execute(self, sql, *args):
                if sql == 'PRAGMA query_only=ON':
                    raise sqlite3.OperationalError('query setup failed')
                return super().execute(sql, *args)

        connection = self.original_connect(str(self.path), factory=FailingConnection)
        self.opened.append(connection)
        with patch('winscope.analysis.sqlite3.connect', return_value=connection):
            with self.assertRaisesRegex(sqlite3.OperationalError, 'query setup failed'):
                analysis.connect(self.path)
        self.assert_closed()

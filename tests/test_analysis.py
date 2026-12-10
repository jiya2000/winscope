from contextlib import closing
import json
import pathlib
import sqlite3
import subprocess
import sys
import tempfile
import unittest

ROOT = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT/'python'))
from winscope import analysis
from winscope.server import Controller



class MathTests(unittest.TestCase):
    def test_percentiles_and_missing(self):
        self.assertIsNone(analysis.percentile([], .95))
        self.assertEqual(analysis.percentile([1, 2, None, 100], .95), 100)
        self.assertEqual(analysis.statistics([None, float('nan'), 4])['mean'], 4)

    def test_windows_break_on_gaps_missing_and_low_readings(self):
        rows = [dict(sequence=i, elapsed_ms=i*1000, cpu_percent=90) for i in range(10)]
        result = analysis.threshold_windows(rows, 1000, lambda r:r['cpu_percent'] is not None and r['cpu_percent']>80)
        self.assertEqual(result['observed_seconds'], 9)
        self.assertEqual(len(result['sustained_windows']), 1)
        rows[4]['cpu_percent'] = None
        result = analysis.threshold_windows(rows, 1000, lambda r:r['cpu_percent'] is not None and r['cpu_percent']>80)
        self.assertEqual(result['observed_seconds'], 7)
        self.assertEqual(result['sustained_windows'], [])
        self.assertEqual(analysis.threshold_windows(rows[::2], 1000, lambda r:True)['observed_seconds'], 0)


class IntegrationTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.path = pathlib.Path(self.temp.name)/'test.db'
        self.capture('first', duration=3)

    def tearDown(self):
        self.temp.cleanup()

    def capture(self, session, duration=1, extra=()):
        subprocess.run([sys.executable, str(ROOT/'scripts/winscope.py'), '--db', str(self.path), 'record', '--simulate', '--session', session,
                        '--duration', str(duration)] + list(extra), check=True, capture_output=True, timeout=30)

    def test_session_roundtrip_and_report(self):
        db = analysis.connect(self.path)
        try:
            report = analysis.report(db, 'first')
            self.assertEqual(report['session']['simulated'], 1)
            self.assertEqual(report['quality']['stored_samples'], 3)
            self.assertEqual(report['quality']['missing_samples'], 0)
            self.assertEqual(report['metrics']['cpu_percent']['count'], 2)
            self.assertEqual(report['top_processes'][0]['created_ticks'], 1)
            self.assertIsNone(analysis.timeline(db, 'first')[0]['cpu_percent'])
            self.assertEqual(analysis.processes(db, 'first')[0]['pid'], 4242)
            json.dumps(report, allow_nan=False)
        finally:
            db.close()

    def test_read_only_and_compare(self):
        self.capture('second')
        db = analysis.connect(self.path)
        try:
            self.assertEqual(analysis.compare(db,'first','second')['baseline'], 'first')
            with self.assertRaises(sqlite3.OperationalError):
                db.execute('DELETE FROM sessions')
            with self.assertRaises(KeyError):
                analysis.report(db, 'missing')
        finally:
            db.close()
        with closing(sqlite3.connect(str(self.path))) as db, db:
            db.execute("UPDATE sessions SET simulated=0 WHERE id='second'")
        db = analysis.connect(self.path)
        try:
            with self.assertRaises(ValueError):
                analysis.compare(db,'first','second')
        finally:
            db.close()

    def test_failed_capture_remains_incomplete(self):
        with closing(sqlite3.connect(str(self.path))) as db, db:
            db.execute("UPDATE sessions SET status='failed', expected_samples=0 WHERE id='first'")
        db = analysis.connect(self.path)
        try:
            quality = analysis.report(db, 'first')['quality']
            self.assertTrue(quality['incomplete'])
            self.assertTrue(quality['provisional'])
            self.assertEqual(quality['expected_samples'], 3)
        finally:
            db.close()

    def test_comparison_rejects_other_implementation_and_real_platform(self):
        self.capture('second')
        with closing(sqlite3.connect(str(self.path))) as db, db:
            db.execute("UPDATE sessions SET implementation='legacy-cpp' WHERE id='second'")
        db = analysis.connect(self.path)
        try:
            with self.assertRaisesRegex(ValueError, 'implementations'):
                analysis.compare(db, 'first', 'second')
        finally:
            db.close()
        with closing(sqlite3.connect(str(self.path))) as db, db:
            db.execute("UPDATE sessions SET implementation='python-psutil',simulated=0")
            db.execute("UPDATE sessions SET platform='Other OS' WHERE id='second'")
        db = analysis.connect(self.path)
        try:
            with self.assertRaisesRegex(ValueError, 'operating systems'):
                analysis.compare(db, 'first', 'second')
        finally:
            db.close()

    def test_process_collection_disabled(self):
        self.capture('no-processes', extra=['--no-processes'])
        db = analysis.connect(self.path)
        try:
            self.assertEqual(analysis.processes(db,'no-processes'), [])
        finally:
            db.close()

    def test_controller_graceful_stop_and_validation(self):
        controller = Controller(self.path, simulated=True)
        try:
            for values in [{'duration':0}, {'duration':'1'}, {'interval':100}, {'processes':'yes'}]:
                with self.assertRaises(ValueError):
                    controller.start(values)
            started = controller.start(dict(duration=30))
            self.assertTrue(started['recording'])
            with self.assertRaises(ValueError):
                controller.start({})
            controller.close()
            self.assertFalse(controller.state()['recording'])
            db = analysis.connect(self.path)
            try:
                self.assertEqual(analysis.get_session(db, started['session_id'])['status'],'completed')
            finally:
                db.close()
        finally:
            controller.close()

    def test_queue_pressure_is_accounted(self):
        self.capture('pressure', duration=7, extra=['--queue-capacity','1','--storage-delay-ms','2400'])
        db = analysis.connect(self.path)
        try:
            report = analysis.report(db,'pressure')
            q = report['quality']
            self.assertGreater(q['dropped_samples'],0)
            self.assertEqual(q['stored_samples']+q['dropped_samples']+q['missed_intervals'],q['expected_samples'])
        finally:
            db.close()

    def test_cli_export_and_report(self):
        cli = [sys.executable,str(ROOT/'scripts/winscope.py'),'--db',str(self.path)]
        report=json.loads(subprocess.check_output(cli+['report','first'],text=True))
        self.assertEqual(report['session']['id'],'first')
        output=pathlib.Path(self.temp.name)/'export.csv'
        subprocess.run(cli+['export','first','--output',str(output)],check=True,capture_output=True)
        self.assertEqual(len(output.read_text().splitlines()),4)


if __name__=='__main__':
    unittest.main()

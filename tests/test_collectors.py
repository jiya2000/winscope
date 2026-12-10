from collections import namedtuple
from contextlib import nullcontext
from pathlib import Path
import sys
from types import SimpleNamespace
import unittest
import psutil

sys.path.insert(0, str(Path(__file__).resolve().parents[1]/'python'))
from winscope.collectors import PsutilCollector, cpu_percent, process_percent, rate

Cpu = namedtuple('Cpu', 'user system idle interrupt dpc')
Io = namedtuple('Io', 'read_bytes write_bytes')


class FakeProcess:
    created = 10
    cpu = 0
    denied = False
    alive = True
    def create_time(self):
        if self.denied:
            raise psutil.AccessDenied(12)
        return self.created
    def oneshot(self):
        return nullcontext()
    def name(self):
        return 'fixture.exe'
    def cpu_times(self):
        return SimpleNamespace(user=self.cpu, system=0)
    def memory_info(self):
        return SimpleNamespace(rss=100, private=70)
    def io_counters(self):
        return Io(self.cpu*100, self.cpu*200)
    def is_running(self):
        return self.alive


class CollectorTests(unittest.TestCase):
    def setUp(self):
        self.now = 0
        self.process = FakeProcess()
        self.backend = SimpleNamespace(
            Error=psutil.Error, AccessDenied=psutil.AccessDenied,
            NoSuchProcess=psutil.NoSuchProcess, ZombieProcess=psutil.ZombieProcess,
            cpu_count=lambda:4, cpu_times=lambda:Cpu(self.now, self.now, self.now*2, self.now, self.now),
            virtual_memory=lambda:SimpleNamespace(total=1000, available=400),
            disk_io_counters=lambda:Io(self.now*100, self.now*200),
            pids=lambda:[12], Process=lambda pid:self.process)
        self.collector = PsutilCollector(backend=self.backend, clock=lambda:self.now)

    def test_cpu_accounting_and_resets(self):
        self.assertAlmostEqual(cpu_percent(Cpu(0,0,0,0,0)._asdict(),Cpu(1,1,2,1,1)._asdict()),50)
        self.assertIsNone(cpu_percent({'user':10,'idle':0},{'user':1,'idle':1}))
        self.assertIsNone(cpu_percent({'user':0,'idle':0},{'user':0,'idle':0}))
        self.assertAlmostEqual(cpu_percent(dict(user=0,system=0,idle=0,guest=0),
                                           dict(user=2,system=0,idle=2,guest=2)),50)
        self.assertEqual(process_percent(0,1,1,4),25)
        self.assertIsNone(process_percent(2,1,1,4))
        self.assertIsNone(rate(2,1,1))
        self.assertIsNone(rate(1,2,0))

    def test_baseline_then_deltas(self):
        first=self.collector.collect(0,0)
        self.assertIsNone(first.cpu_percent)
        self.assertIsNone(first.disk_read_bps)
        self.assertIsNone(first.processes[0].cpu_percent)
        self.now=1
        self.process.cpu=1
        second=self.collector.collect(1,1000)
        self.assertEqual(second.cpu_percent,50)
        self.assertEqual(second.disk_read_bps,100)
        self.assertEqual(second.processes[0].cpu_percent,25)
        self.assertEqual(second.processes[0].read_bytes_delta,100)
        self.assertIsInstance(second.processes[0].read_bytes_delta,int)
        self.assertEqual(second.processes[0].private_bytes,70)
        self.assertIsNone(second.disk_latency_ms)

    def test_pid_reuse_resets_baseline(self):
        old=self.collector.collect(0,0).processes[0].created_ticks
        self.now=1
        self.process.created=20
        self.process.cpu=100
        process=self.collector.collect(1,1000).processes[0]
        self.assertNotEqual(process.created_ticks,old)
        self.assertIsNone(process.cpu_percent)
        self.assertIsNone(process.read_bytes_delta)

    def test_access_denied_and_exit_are_nonfatal(self):
        self.process.denied=True
        sample=self.collector.collect(0,0)
        self.assertEqual(sample.processes[0].status,'access_denied')
        self.assertEqual(sample.memory_total_bytes,1000)
        self.process.denied=False
        self.process.alive=False
        sample=self.collector.collect(1,1000)
        self.assertEqual(sample.processes[0].status,'unavailable')
        self.assertFalse(self.collector.previous_processes)

    def test_unsupported_private_memory_and_io_stay_missing(self):
        class MinimalProcess(FakeProcess):
            def memory_info(self):
                return SimpleNamespace(rss=100)
            def io_counters(self):
                raise NotImplementedError('not supported on this platform')
        self.process=MinimalProcess()
        sample=self.collector.collect(0,0)
        self.assertIsNone(sample.processes[0].private_bytes)
        self.assertIsNone(sample.processes[0].read_bytes_delta)

    def test_system_failure_resets_cpu_baseline(self):
        def fail():
            raise OSError('fixture failure')
        self.collector.collect(0,0)
        self.backend.cpu_times=fail
        sample=self.collector.collect(1,1000)
        self.assertIsNone(sample.cpu_percent)
        self.assertIn('fixture failure',sample.error)
        self.backend.cpu_times=lambda:Cpu(1,1,1,1,1)
        self.assertIsNone(self.collector.collect(2,2000).cpu_percent)

    def test_enumeration_failure_reports_gap_and_collects_self_only(self):
        def denied():
            raise PermissionError('enumeration denied')
        self.backend.pids=denied
        sample=self.collector.collect(0,0)
        self.assertIn('collecting self only',sample.error)
        self.assertEqual(len(sample.processes),1)
        self.assertEqual(sample.status,'partial')

    def test_windows_processor_group_limit_is_explicit(self):
        self.backend.WINDOWS=True
        self.collector.processors=128
        sample=self.collector.collect(0,0)
        self.assertIsNone(sample.cpu_percent)
        self.assertIn('64 logical processors',sample.error)

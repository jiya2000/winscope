import hashlib
from pathlib import Path
import sys
import tempfile
import unittest

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'python'))
from winscope.benchmark import run


class BenchmarkTests(unittest.TestCase):
    def test_bounded_writer_preserves_output_with_partial_final_batch(self):
        with tempfile.TemporaryDirectory() as directory:
            hashes=[]
            for mode in ['sync','batched']:
                path=Path(directory)/(mode+'.bin')
                result=run(mode,path,records=101,batch_size=16,capacity=1)
                self.assertEqual(result['records'],101)
                self.assertEqual(path.stat().st_size,101*256)
                hashes.append(hashlib.sha256(path.read_bytes()).hexdigest())
                self.assertLessEqual(result['queue_high_water'],1)
                self.assertGreater(result['latency_p95_us'],0)
            self.assertEqual(hashes[0],hashes[1])

    def test_existing_output_is_not_overwritten(self):
        with tempfile.TemporaryDirectory() as directory:
            path=Path(directory)/'existing.bin'
            path.write_bytes(b'keep')
            with self.assertRaises(FileExistsError):
                run('sync',path,records=1)
            self.assertEqual(path.read_bytes(),b'keep')

#!/usr/bin/env python3
"""Bounded diagnostic workload, with CPU workers or explicitly touched memory."""
import argparse
import multiprocessing
import subprocess
import sys
import time


def cpu_worker(seconds):
    end=time.monotonic()+seconds
    value=1
    while time.monotonic()<end:
        for _ in range(10000):
            value=(value*1664525+1013904223)&0xffffffff


def main():
    p=argparse.ArgumentParser()
    p.add_argument('kind',choices=['cpu','memory','churn'])
    p.add_argument('--seconds',type=int,default=20)
    p.add_argument('--workers',type=int,default=1)
    p.add_argument('--memory-mib',type=int,default=128)
    a=p.parse_args()
    if not 1<=a.seconds<=300 or not 1<=a.workers<=min(8,multiprocessing.cpu_count()) or not 1<=a.memory_mib<=512:
        p.error('Use 1..300 seconds, at most 8 available CPU workers, and 1..512 MiB')
    print('Workload:',a.kind,'duration:',a.seconds,'seconds',flush=True)
    if a.kind=='cpu':
        workers=[multiprocessing.Process(target=cpu_worker,args=(a.seconds,)) for _ in range(a.workers)]
        try:
            for worker in workers:worker.start()
            for worker in workers:worker.join()
        finally:
            for worker in workers:
                if worker.is_alive():worker.terminate()
                if worker.pid is not None:worker.join()
    elif a.kind=='memory':
        block=bytearray(a.memory_mib*1024*1024)
        for index in range(0,len(block),4096):block[index]=1
        print('Allocated and touched',a.memory_mib,'MiB',flush=True)
        time.sleep(a.seconds)
        del block
    else:
        end=time.monotonic()+a.seconds
        while time.monotonic()<end:
            subprocess.run([sys.executable,'-c','pass'],check=True)
            time.sleep(.1)


if __name__=='__main__':
    multiprocessing.freeze_support()
    main()

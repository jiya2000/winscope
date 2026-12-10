#!/usr/bin/env python3
"""Assert basic invariants on a real psutil capture from the current platform."""
from pathlib import Path
import platform
import sys
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'python'))
from winscope import analysis


def main():
    if len(sys.argv)!=3:
        raise SystemExit('Usage: python scripts/verify_capture.py DATABASE SESSION_ID')
    db=analysis.connect(sys.argv[1])
    try:
        report=analysis.report(db,sys.argv[2])
        assert report['session']['simulated']==0, 'Expected real telemetry'
        assert report['session']['implementation']=='python-psutil', 'Expected Python collector'
        assert report['session']['platform']==platform.system(), 'Platform label mismatch'
        assert report['session']['status']=='completed', 'Session did not complete'
        assert report['quality']['stored_samples']>=2, 'Need at least two samples'
        assert report['quality']['missing_samples']==0, 'Unexpected missing samples'
        assert report['metrics']['cpu_percent']['count']>=1, 'No valid CPU deltas'
        assert report['metrics']['memory_available_bytes']['count']>=2, 'Memory collector failed'
        assert report['top_processes'], 'No accessible process instances'
        print(platform.system()+': Python capture checks passed. Inspect partial/unavailable metrics separately.')
    finally:
        db.close()


if __name__=='__main__':
    main()

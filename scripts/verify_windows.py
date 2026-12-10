#!/usr/bin/env python3
"""Basic assertions for a real Windows capture; not a substitute for device validation."""
import pathlib
import sys
sys.path.insert(0,str(pathlib.Path(__file__).resolve().parents[1]/'python'))
from winscope import analysis

def main():
    if len(sys.argv)!=3:
        raise SystemExit('Usage: python scripts/verify_windows.py DATABASE SESSION_ID')
    db=analysis.connect(sys.argv[1])
    try:
        report=analysis.report(db,sys.argv[2])
        assert report['session']['simulated']==0, 'Expected real Windows data'
        assert report['session']['status']=='completed', 'Session did not complete'
        assert report['quality']['stored_samples']>=2, 'Need at least two samples'
        assert report['quality']['missing_samples']==0, 'Unexpected missing samples'
        assert report['metrics']['cpu_percent']['count']>=1, 'No valid CPU deltas (check processor-group limitation)'
        assert report['metrics']['memory_available_bytes']['count']>=2, 'Memory collector failed'
        assert report['top_processes'], 'No accessible process instances collected'
        print('Windows smoke checks passed; inspect unavailable PDH counters and process errors in the report.')
    finally:
        db.close()

if __name__=='__main__':
    main()

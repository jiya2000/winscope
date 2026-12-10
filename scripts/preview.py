#!/usr/bin/env python3
"""Create an offline dashboard fixture from a SIMULATED session for layout review.

This exercises frontend rendering with frozen API data; it does not test HTTP or
live recording. It refuses real telemetry to keep preview artifacts shareable.
"""
import argparse
import json
from pathlib import Path
import sys

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'python'))
from winscope import analysis


def main():
    parser=argparse.ArgumentParser()
    parser.add_argument('--db',default='data/winscope.db')
    parser.add_argument('--session',required=True)
    parser.add_argument('--output',type=Path,default=ROOT/'artifacts/dashboard-preview.html')
    args=parser.parse_args()
    db=analysis.connect(args.db)
    try:
        session=analysis.get_session(db,args.session)
        if not session['simulated']:
            parser.error('Preview fixtures require a simulated session')
        report=analysis.report(db,args.session)
        payload={
            '/api/state':dict(recording=False,simulated=True,session_id=args.session,platform=session.get('platform', 'unknown'),last_exit=None),
            '/api/sessions':[dict(session,stored_samples=report['quality']['stored_samples'])],
            '/api/timeline':analysis.timeline(db,args.session),
            '/api/processes':analysis.processes(db,args.session),
            '/api/report':report,
        }
    finally:
        db.close()
    encoded=json.dumps(payload,ensure_ascii=True).replace('<','\\u003c')
    shim='''const fixtures = PAYLOAD;
window.fetch = async (url, options) => {
  const path = url.split('?')[0];
  if (options && options.method === 'POST') return {ok:false,json:async()=>({error:'Offline preview: launch the local server for recording.'})};
  return {ok:!!fixtures[path],json:async()=>fixtures[path] || {error:'Unavailable in offline preview'}};
};
'''.replace('PAYLOAD',encoded)
    page=(ROOT/'web/index.html').read_text()
    page=page.replace('<link rel="stylesheet" href="/style.css">','<style>'+(ROOT/'web/style.css').read_text()+'</style>')
    page=page.replace('<script src="/app.js" defer></script>','')
    page=page.replace('Local workspace','Offline fixture')
    page=page.replace('</body>','<script>'+shim+'</script><script>'+(ROOT/'web/app.js').read_text()+'</script></body>')
    args.output.parent.mkdir(parents=True,exist_ok=True)
    args.output.write_text(page,encoding='utf-8')
    print(args.output)


if __name__=='__main__':
    main()

"""Loopback-only HTTP control plane. No shell execution or third-party dependencies."""
from contextlib import closing
import json
import mimetypes
from pathlib import Path
import secrets
import sqlite3
import subprocess
import sys
import platform
import threading
import time
import uuid
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, urlparse
from . import analysis

ROOT = Path(__file__).resolve().parents[2]


class Controller:
    def __init__(self, db_path, simulated=False):
        self.db_path = Path(db_path).resolve()
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self.simulated = simulated
        self.lock = threading.RLock()
        self.child = None
        self.session = None
        self.stop_path = None
        self.log = None
        self.last_exit = None
        self.recovery_error = None

    def state(self):
        with self.lock:
            if self.child is not None and self.child.poll() is not None:
                self.last_exit = self.child.returncode
                # Recover session metadata after a crash or forced process termination.
                if self.db_path.exists():
                    try:
                        with closing(sqlite3.connect(str(self.db_path), timeout=5)) as db, db:
                            db.execute('''UPDATE sessions SET status='failed', ended_utc_ms=?
                                          WHERE id=? AND status='recording' ''', (int(time.time()*1000), self.session))
                    except sqlite3.Error as exc:
                        # A corrupt or partially initialized DB must not trap
                        # process control in a permanent recording state.
                        self.recovery_error = str(exc)
                self.child = None
                if self.log:
                    self.log.close()
                    self.log = None
                if self.stop_path:
                    self.stop_path.unlink(missing_ok=True)
            return dict(recording=self.child is not None, session_id=self.session,
                        simulated=self.simulated, platform=platform.system(), implementation="python-psutil", last_exit=self.last_exit, recovery_error=self.recovery_error)

    def start(self, values):
        with self.lock:
            if self.state()['recording']:
                raise ValueError('A session is already recording')
            duration, interval = values.get('duration', 60), values.get('interval', 1000)
            if type(duration) is not int or not 1 <= duration <= 86400:
                raise ValueError('Duration must be an integer from 1 to 86400 seconds')
            if type(interval) is not int or interval not in (1000, 2000, 5000):
                raise ValueError('Interval must be 1000, 2000, or 5000 ms')
            if type(values.get('processes', True)) is not bool:
                raise ValueError('processes must be boolean')
            self.session = str(uuid.uuid4())
            self.stop_path = self.db_path.parent / ('.stop-'+self.session)
            args = [sys.executable, str(ROOT/'scripts/winscope.py'), '--db', str(self.db_path), 'record', '--duration', str(duration),
                    '--interval', str(interval), '--session', self.session, '--stop-file', str(self.stop_path)]
            if self.simulated:
                args.append('--simulate')
            if not values.get('processes', True):
                args.append('--no-processes')
            self.log = (self.db_path.parent / ('collector-'+self.session+'.log')).open('w', encoding='utf-8')
            try:
                self.child = subprocess.Popen(args, stdout=self.log, stderr=subprocess.STDOUT, shell=False)
            except Exception:
                self.log.close()
                self.log = None
                raise
            self.last_exit = None
            self.recovery_error = None
            return self.state()

    def stop(self):
        with self.lock:
            state = self.state()
            if state['recording']:
                self.stop_path.touch()
            return dict(state, stopping=state['recording'])

    def close(self):
        self.stop()
        if self.child is not None:
            try:
                self.child.wait(timeout=10)
            except subprocess.TimeoutExpired:
                self.child.terminate()
                try:
                    self.child.wait(timeout=5)
                except subprocess.TimeoutExpired:
                    self.child.kill()
                    self.child.wait(timeout=5)
            self.state()


def serve(db_path, port=8765, simulated=False):
    if not 1024 <= port <= 65535:
        raise ValueError('Port must be between 1024 and 65535')
    controller = Controller(db_path, simulated=simulated)
    token = secrets.token_urlsafe(32)

    class Handler(BaseHTTPRequestHandler):
        def log_message(self, fmt, *args):
            # Do not log request URLs, process names, or tokens.
            pass

        def send(self, status, body, content_type='application/json; charset=utf-8'):
            if not isinstance(body, bytes):
                body = json.dumps(body, allow_nan=False).encode('utf-8')
            self.send_response(status)
            self.send_header('Content-Type', content_type)
            self.send_header('Content-Length', str(len(body)))
            self.send_header('Cache-Control', 'no-store')
            self.send_header('X-Content-Type-Options', 'nosniff')
            self.send_header('Referrer-Policy', 'no-referrer')
            self.send_header('Content-Security-Policy', "default-src 'self'; script-src 'self'; style-src 'self'; connect-src 'self'; object-src 'none'; frame-ancestors 'none'; base-uri 'none'")
            self.end_headers()
            self.wfile.write(body)

        def allowed(self, mutation=False):
            allowed_hosts = {'127.0.0.1:%d' % port, 'localhost:%d' % port}
            if self.headers.get('Host') not in allowed_hosts:
                self.send(403, dict(error='Invalid local host'))
                return False
            origin = self.headers.get('Origin')
            if origin and origin not in {'http://'+host for host in allowed_hosts}:
                self.send(403, dict(error='Cross-origin requests are disabled'))
                return False
            if mutation and not secrets.compare_digest(self.headers.get('X-WinScope-Token', ''), token):
                self.send(403, dict(error='Missing local control token'))
                return False
            return True

        def do_GET(self):
            if not self.allowed():
                return
            route = urlparse(self.path)
            try:
                if route.path in ('/', '/app.js', '/style.css'):
                    filename = 'index.html' if route.path == '/' else route.path[1:]
                    content = (ROOT/'web'/filename).read_bytes()
                    if filename == 'index.html':
                        content = content.replace(b'__CONTROL_TOKEN__', token.encode('ascii'))
                    mime = mimetypes.guess_type(filename)[0] or 'application/octet-stream'
                    return self.send(200, content, mime+'; charset=utf-8')
                if route.path == '/api/state':
                    return self.send(200, controller.state())
                if route.path == '/api/sessions' and not controller.db_path.exists():
                    return self.send(200, [])
                if not route.path.startswith('/api/'):
                    return self.send(404, dict(error='Not found'))
                db = analysis.connect(controller.db_path)
                try:
                    db.execute('BEGIN')  # Consistent snapshot while a writer is active.
                    query = parse_qs(route.query)
                    session = query.get('session', [''])[0]
                    if route.path == '/api/sessions':
                        result = analysis.list_sessions(db)
                    elif route.path == '/api/timeline':
                        result = analysis.timeline(db, session)
                    elif route.path == '/api/processes':
                        result = analysis.processes(db, session)
                    elif route.path == '/api/report':
                        result = analysis.report(db, session)
                    elif route.path == '/api/compare':
                        result = analysis.compare(db, query.get('baseline', [''])[0], query.get('candidate', [''])[0])
                    else:
                        return self.send(404, dict(error='Not found'))
                    self.send(200, result)
                finally:
                    db.close()
            except KeyError as exc:
                self.send(404, dict(error=str(exc)))
            except (ValueError, sqlite3.Error, OSError) as exc:
                self.send(400, dict(error=str(exc)))

        def do_POST(self):
            if not self.allowed(mutation=True):
                return
            try:
                length = int(self.headers.get('Content-Length', '0'))
                if not 0 <= length <= 8192:
                    raise ValueError('Request too large')
                values = json.loads(self.rfile.read(length) or b'{}')
                if not isinstance(values, dict):
                    raise ValueError('Expected a JSON object')
                if self.path == '/api/start':
                    result = controller.start(values)
                elif self.path == '/api/stop':
                    result = controller.stop()
                else:
                    return self.send(404, dict(error='Not found'))
                self.send(200, result)
            except (ValueError, OSError, sqlite3.Error) as exc:
                self.send(400, dict(error=str(exc)))

    server = ThreadingHTTPServer(('127.0.0.1', port), Handler)
    server.daemon_threads = True
    print('WinScope: http://127.0.0.1:%d [%s]' % (port, 'SIMULATED' if simulated else platform.system()+' / psutil'), flush=True)
    try:
        server.serve_forever(poll_interval=.2)
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()
        controller.close()

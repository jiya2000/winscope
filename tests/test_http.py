"""Real HTTP integration tests; skipped only when the host forbids loopback sockets."""
import http.client
import json
import pathlib
import re
import socket
import subprocess
import sys
import tempfile
import time
import unittest

ROOT=pathlib.Path(__file__).resolve().parents[1]


class HttpTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        probe=socket.socket()
        try:
            probe.bind(('127.0.0.1',0))
            cls.port=probe.getsockname()[1]
        except PermissionError:
            raise unittest.SkipTest('This host forbids loopback socket binding')
        finally:
            probe.close()
        cls.temp=tempfile.TemporaryDirectory()
        cls.process=subprocess.Popen([sys.executable,str(ROOT/'scripts/winscope.py'),'--db',str(pathlib.Path(cls.temp.name)/'http.db'),
                                      'serve','--simulate','--port',str(cls.port)],stdout=subprocess.PIPE,stderr=subprocess.STDOUT)
        for _ in range(100):
            try:
                status,_,body=cls.request('GET','/')
                if status==200:
                    cls.token=re.search(r'name="winscope-token" content="([^"]+)"',body.decode()).group(1)
                    return
            except (OSError,http.client.HTTPException):
                time.sleep(.05)
        cls.process.terminate()
        output=cls.process.communicate(timeout=10)[0]
        cls.temp.cleanup()
        raise RuntimeError('HTTP server failed to start: '+output.decode())

    @classmethod
    def tearDownClass(cls):
        cls.process.terminate()
        try:
            cls.process.communicate(timeout=10)
        except subprocess.TimeoutExpired:
            cls.process.kill()
            cls.process.communicate(timeout=5)
        cls.temp.cleanup()

    @classmethod
    def request(cls,method,path,headers=None,body=None):
        connection=http.client.HTTPConnection('127.0.0.1',cls.port,timeout=5)
        try:
            connection.request(method,path,body=body,headers=headers or {})
            response=connection.getresponse()
            return response.status,dict(response.getheaders()),response.read()
        finally:
            connection.close()

    def test_assets_and_initial_state(self):
        for path in ['/','/app.js','/style.css','/api/state','/api/sessions']:
            status,headers,body=self.request('GET',path)
            self.assertEqual(status,200)
            self.assertEqual(headers['X-Content-Type-Options'],'nosniff')
            self.assertTrue(body)
        self.assertEqual(self.request('GET','/../README.md')[0],404)

    def test_origin_host_and_control_token(self):
        self.assertEqual(self.request('GET','/api/state',{'Host':'attacker.example'})[0],403)
        self.assertEqual(self.request('GET','/api/state',{'Origin':'https://attacker.example'})[0],403)
        self.assertEqual(self.request('POST','/api/start',body='{}')[0],403)
        headers={'Content-Type':'application/json','X-WinScope-Token':self.token}
        self.assertEqual(self.request('POST','/api/start',headers,json.dumps({'duration':0}))[0],400)
        status,_,body=self.request('POST','/api/start',headers,json.dumps({'duration':1}))
        self.assertEqual(status,200)
        session=json.loads(body)['session_id']
        time.sleep(1.3)
        self.request('GET','/api/state')
        status,_,body=self.request('GET','/api/report?session='+session)
        self.assertEqual(status,200)
        self.assertEqual(json.loads(body)['session']['simulated'],1)


if __name__=='__main__':
    unittest.main()

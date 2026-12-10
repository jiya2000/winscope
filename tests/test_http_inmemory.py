"""Exercise the real HTTP handler/parser without binding a socket.

This complements (not replaces) the real loopback transport suite.
"""
from io import BytesIO
import json
from pathlib import Path
import re
import sys
import tempfile
import unittest
from unittest.mock import patch

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'python'))
from winscope.server import serve


class SocketFixture:
    def __init__(self, request):
        self.incoming=BytesIO(request)
        self.outgoing=bytearray()
    def makefile(self,*_):
        return self.incoming
    def sendall(self, data):
        self.outgoing.extend(data)


class HandlerTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.temp=tempfile.TemporaryDirectory()
        class ServerFixture:
            def __init__(self,address,handler):
                cls.handler=handler
            def serve_forever(self,**_):
                pass
            def server_close(self):
                pass
        with patch('winscope.server.ThreadingHTTPServer',ServerFixture):
            serve(Path(cls.temp.name)/'test.db',port=8765,simulated=True)
        _,_,body=cls.request('GET','/')
        cls.token=re.search(rb'name="winscope-token" content="([^"]+)"',body).group(1).decode()

    @classmethod
    def tearDownClass(cls):
        cls.temp.cleanup()

    @classmethod
    def request(cls,method,path,headers=None,body=b''):
        headers=dict({'Host':'127.0.0.1:8765','Connection':'close'},**(headers or {}))
        headers['Content-Length']=str(len(body))
        text=method+' '+path+' HTTP/1.1\r\n'+''.join(k+': '+v+'\r\n' for k,v in headers.items())+'\r\n'
        socket=SocketFixture(text.encode()+body)
        cls.handler(socket,('127.0.0.1',12345),object())
        head,_,content=bytes(socket.outgoing).partition(b'\r\n\r\n')
        return int(head.split(b' ')[1]),head,content

    def test_assets_and_initial_state(self):
        for path in ['/','/app.js','/style.css','/api/state','/api/sessions']:
            status,headers,body=self.request('GET',path)
            self.assertEqual(status,200)
            self.assertIn(b'X-Content-Type-Options: nosniff',headers)
            self.assertIn(b'frame-ancestors',headers)
            self.assertTrue(body)
        state=json.loads(self.request('GET','/api/state')[2])
        self.assertEqual(state['implementation'],'python-psutil')

    def test_path_allowlist_host_origin_and_token(self):
        self.assertEqual(self.request('GET','/../requirements.txt')[0],404)
        self.assertEqual(self.request('GET','/',{'Host':'attacker.example'})[0],403)
        self.assertEqual(self.request('GET','/',{'Origin':'https://attacker.example'})[0],403)
        self.assertEqual(self.request('POST','/api/start',body=b'{}')[0],403)
        headers={'X-WinScope-Token':self.token,'Content-Type':'application/json'}
        self.assertEqual(self.request('POST','/api/start',headers,b'{"duration":0}')[0],400)
        self.assertEqual(self.request('POST','/api/stop',headers,b'{}')[0],200)
        self.assertEqual(self.request('POST','/api/start',headers,b'[]')[0],400)

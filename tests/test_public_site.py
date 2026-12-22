import os
import unittest
from http.client import HTTPConnection
from http.server import ThreadingHTTPServer
from threading import Thread
from unittest.mock import patch

from acl_factory.autonomous import Handler
from acl_factory.public_site import CONNECT, ORIGIN


class Site(unittest.TestCase):
    def setUp(self):
        server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        self.addCleanup(server.server_close)
        Thread(target=server.serve_forever, args=(0.01,), daemon=True).start()
        self.addCleanup(server.shutdown)
        self.addr = server.server_address

    def req(self, path, verb="GET", data=None, headers=None):
        conn = HTTPConnection(*self.addr, timeout=3)
        self.addCleanup(conn.close)
        conn.request(verb, path, body=data, headers=headers or {})
        r = conn.getresponse()
        return r.status, r.headers, r.read()

    def test_pages(self):
        for p in ("/", "/privacy", "/terms", *CONNECT):
            status, headers, body = self.req(p)
            self.assertEqual(status, 200)
            self.assertIn(b'Mandarin Minutes Factory', body)
            self.assertIn(b'href="/privacy"', body)
            self.assertEqual(self.req(p,"HEAD")[2], b"")
            self.assertIn("frame-ancestors 'none'", headers["Content-Security-Policy"])
        self.assertEqual(self.req("/mascot.webp")[2][8:12],b"WEBP")
        self.assertEqual(self.req("/health")[0],200)
        self.assertEqual(self.req("/status")[0],410)
        self.assertEqual(self.req("/../.env")[0],404)

    def test_verification(self):
        with patch.dict(os.environ,GOOGLE_SITE_VERIFICATION="verified_token"):
            self.assertIn(b'content="verified_token"', self.req("/")[2])
        with patch.dict(os.environ,GOOGLE_SITE_VERIFICATION='"><script>'):
            self.assertNotIn(b'google-site-verification',self.req("/")[2])

    @patch.dict(os.environ,YOUTUBE_CLIENT_ID="test.apps.googleusercontent.com",
                YOUTUBE_CLIENT_SECRET="mock_secret",YOUTUBE_CHANNEL_ID="UC"+"a"*22)
    def test_consent(self):
        for p in CONNECT:
            self.assertEqual(self.req(p,"POST","agree=yes")[0],403)
            self.assertEqual(self.req(p,"POST","agree=no",{"Origin":ORIGIN})[0],403)
            status, h, _ = self.req(p,"POST","agree=yes",{"Origin":ORIGIN})
            self.assertEqual(status,303)
            self.assertNotIn("mock_secret",h["Location"])
            self.assertEqual("force-ssl" in h["Location"],p==CONNECT[1])

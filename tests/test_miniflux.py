import json
import threading
import unittest
from http.server import BaseHTTPRequestHandler, HTTPServer

from mail2miniflux.miniflux import MinifluxClient, MinifluxError


class Handler(BaseHTTPRequestHandler):
    requests = []

    def do_POST(self):
        body = self.rfile.read(int(self.headers.get("Content-Length", 0)))
        Handler.requests.append((self.path, self.headers.get("X-Auth-Token"), json.loads(body)))
        if self.path.endswith("/fail"):
            self.respond(400, {"error_message": "bad entry"})
        elif self.path == "/v1/feeds":
            self.respond(201, {"feed_id": 42})
        else:
            self.respond(201, {"id": 1})

    def respond(self, status, payload):
        data = json.dumps(payload).encode()
        self.send_response(status)
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def log_message(self, *args):
        pass


class MinifluxClientTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.server = HTTPServer(("127.0.0.1", 0), Handler)
        threading.Thread(target=cls.server.serve_forever, daemon=True).start()
        cls.client = MinifluxClient(f"http://127.0.0.1:{cls.server.server_port}/", "token", timeout=5)

    @classmethod
    def tearDownClass(cls):
        cls.server.shutdown()
        cls.server.server_close()

    def setUp(self):
        Handler.requests.clear()

    def test_create_feed_sends_token_and_returns_id(self):
        self.assertEqual(self.client.create_feed("https://x.example/a.atom", 3), 42)
        path, token, body = Handler.requests[0]
        self.assertEqual((path, token), ("/v1/feeds", "token"))
        self.assertEqual(body, {"feed_url": "https://x.example/a.atom", "category_id": 3})

    def test_http_error_includes_api_message(self):
        with self.assertRaisesRegex(MinifluxError, "400: bad entry"):
            self.client._request("POST", "/fail", {})

    def test_connection_error_is_wrapped(self):
        client = MinifluxClient("http://127.0.0.1:1", "token", timeout=1)
        with self.assertRaises(MinifluxError):
            client.feeds()


if __name__ == "__main__":
    unittest.main()

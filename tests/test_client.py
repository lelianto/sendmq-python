import json
import threading
import unittest
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

from sendmq import APIError, Client


class Handler(BaseHTTPRequestHandler):
    def log_message(self, *args):
        pass

    def do_POST(self):
        self.server.seen = (dict(self.headers), json.loads(self.rfile.read(int(self.headers["Content-Length"]))))
        self.send_response(202)
        self.end_headers()
        self.wfile.write(b'{"id":"job_123"}')

    def do_GET(self):
        if self.path == "/v1/jobs?tag=payments":
            self.send_response(200)
            self.end_headers()
            self.wfile.write(b'{"jobs":[{"id":"job_123"}],"next_page_cursor":"next"}')
        elif self.path == "/v1/jobs/job_123":
            self.send_response(302)
            self.send_header("Location", "/unexpected")
            self.end_headers()
        else:
            self.server.redirected = True
            self.send_response(200)
            self.end_headers()
            self.wfile.write(b"{}")


class ClientTest(unittest.TestCase):
    def test_job_contract_and_redirect(self):
        with ThreadingHTTPServer(("127.0.0.1", 0), Handler) as server:
            thread = threading.Thread(target=server.serve_forever)
            thread.start()
            try:
                client = Client("fixture", f"http://127.0.0.1:{server.server_port}")
                job = client.create_job({"url": "https://example.com", "metadata": {"invoice": "42"}},
                                        idempotency_key="invoice-42")
                self.assertEqual(job["id"], "job_123")
                headers, body = server.seen
                self.assertEqual(headers["Authorization"], "Bearer fixture")
                self.assertEqual(headers["Idempotency-Key"], "invoice-42")
                self.assertEqual(body["metadata"], {"invoice": "42"})
                self.assertEqual(client.list_jobs(tag="payments")["next_page_cursor"], "next")
                with self.assertRaises(APIError) as error:
                    client.get_job("job_123")
                self.assertEqual(error.exception.status, 302)
                self.assertFalse(getattr(server, "redirected", False))
            finally:
                server.shutdown()
                thread.join()

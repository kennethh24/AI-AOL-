"""Integration tests using disposable SQLite and in-memory HTTP or loopback."""
import io
import json
import os
import tempfile
import threading
import unittest
from http.client import HTTPConnection, HTTPResponse
from types import SimpleNamespace
from pathlib import Path

from inbox import Inbox, ROOT
from server import Handler, make_server

LIVE = os.environ.get("INBOXIQ_LIVE_TEST") == "1"


class MemorySocket:
    """Use the same HTTP request parser when local TCP connections are disabled."""
    def __init__(self, request):
        self.input = io.BytesIO(request)
        self.output = io.BytesIO()

    def settimeout(self, seconds):
        pass

    def makefile(self, *args):
        return self.input

    def sendall(self, data):
        self.output.write(data)

    def response(self):
        self.input = io.BytesIO(self.output.getvalue())
        response = HTTPResponse(self)
        response.begin()
        return response

EXAM = {"subject": "Final exam registration",
        "body": "Registration closes at 5 pm today. Confirm your courses before the deadline or you will lose your exam seat."}


class BackendTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory(dir=ROOT)
        self.addCleanup(temp.cleanup)
        self.path = Path(temp.name) / "test.sqlite3"
        self.start()
        self.addCleanup(self.stop)

    def start(self):
        if not LIVE:
            self.server = SimpleNamespace(inbox=Inbox(self.path), server_port=8000)
            return
        self.server = make_server(0, self.path)
        self.worker = threading.Thread(target=self.server.serve_forever, args=(0.02,))
        self.worker.start()

    def stop(self):
        if not LIVE:
            return
        self.server.shutdown()
        self.worker.join()
        self.server.server_close()

    def api(self, method, path, data=None, status=200, media="application/json", **extra):
        conn = HTTPConnection("127.0.0.1", self.server.server_port, timeout=5)
        try:
            body = data if isinstance(data, bytes) else json.dumps(data).encode() if data is not None else None
            headers = {"Content-Type": media, **extra}
            if LIVE:
                conn.request(method, path, body, headers)
                response = conn.getresponse()
            else:
                body = body or b""
                headers.update({"Host": "127.0.0.1:8000", "Content-Length": str(len(body))})
                head = [f"{method} {path} HTTP/1.1", *(f"{k}: {v}" for k,v in headers.items())]
                sock = MemorySocket(("\r\n".join(head) + "\r\n\r\n").encode() + body)
                Handler(sock, ("127.0.0.1", 50000), self.server)
                response = sock.response()
            result = json.loads(response.read())
            self.assertEqual(response.status, status, result)
            return result
        finally:
            conn.close()

    def test_prediction_is_stateless(self):
        self.assertEqual(self.api("GET", "/health")["status"], "ok")
        result = self.api("POST", "/predict", EXAM)
        self.assertEqual(result["predicted"], "High")
        self.assertAlmostEqual(sum(result["scores"].values()), 1)
        self.assertEqual(self.api("GET", "/emails")["emails"], [])

    def test_correction_persists_after_restart(self):
        item = self.api("POST", "/emails", EXAM, 201)
        url = "/emails/" + str(item["id"])
        self.api("PATCH", url, {"urgency": "Low"})
        self.stop()
        self.start()
        stored = self.api("GET", url)
        self.assertEqual((stored["urgency"], stored["predicted"]), ("Low", "High"))
        self.assertEqual(self.api("PATCH", url, {"urgency": None})["urgency"], "High")

    def test_unknown_text_and_uncertain_prediction(self):
        item = self.api("POST", "/emails", {"body": "🙋 你好"}, 201)
        self.assertIsNone(item["predicted"])
        self.assertTrue(item["needs_review"])
        self.assertFalse(self.api("PATCH", "/emails/1", {"urgency": "Medium"})["needs_review"])
        vague = {"subject": "Quick question", "body": "Did the team ever decide which version to use?"}
        self.assertTrue(self.api("POST", "/predict", vague)["needs_review"])

    def test_import_and_ranking(self):
        result = self.api("POST", "/emails/import", (ROOT / "sample.csv").read_bytes(), 201, "text/csv")
        self.assertEqual(result["imported"], 12)
        rows = self.api("GET", "/emails")["emails"]
        self.assertEqual(len(rows), 12)
        priorities = [item["urgency"] for item in rows]
        self.assertEqual(priorities, sorted(priorities, key=["High", "Medium", "Low"].index))
        self.assertEqual(self.api("GET", "/emails?limit=2&offset=1")["emails"], rows[1:3])

    def test_csv_is_all_or_nothing(self):
        data = b"sender,subject,body\nAnna,Submit today,Please reply now.\nBeth,,\n"
        self.api("POST", "/emails/import", data, 400, "text/csv")
        self.assertEqual(self.api("GET", "/emails")["emails"], [])

    def test_validation(self):
        for bad in [{}, {"body": " "}, {"subject": 4}, {"body": "a"*50001}, b"{"]:
            self.api("POST", "/emails", bad, 400)
        self.api("GET", "/emails?limit=0", status=400)
        self.api("GET", "/emails/42", status=404)
        self.api("PATCH", "/emails/42", {"urgency": "critical"}, 400)
        self.api("POST", "/predict", EXAM, 415, "text/plain")
        self.api("POST", "/emails", EXAM, 403, Origin="https://example.org")


if __name__ == "__main__":
    unittest.main()

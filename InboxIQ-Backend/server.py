"""Local-only InboxIQ REST API. Run with Python 3.10+."""
import argparse
import json
import re
import sqlite3
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, urlsplit

from inbox import Inbox, InvalidEmail, MODEL, ROOT, classify, parse_csv

MAX_BYTES = 2 * 1024 * 1024


class RequestError(Exception):
    def __init__(self, status, message):
        self.status = status
        super().__init__(message)


class Handler(BaseHTTPRequestHandler):
    timeout = 10

    def log_request(self, code="-", size="-"):
        # Do not log message text or query strings.
        self.log_message("%s %s", self.command, code)

    def reply(self, status, data):
        payload = json.dumps(data, indent=2).encode()
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Content-Length", str(len(payload)))
        self.end_headers()
        self.wfile.write(payload)

    def read_input(self, content_type="application/json"):
        if self.headers.get_content_type() != content_type:
            raise RequestError(415, f"Expected {content_type}.")
        length = self.headers.get("Content-Length", "")
        if not re.fullmatch(r"[0-9]{1,12}", length) or self.headers.get("Transfer-Encoding"):
            raise RequestError(400, "Supply a valid Content-Length.")
        if int(length) > MAX_BYTES:
            raise RequestError(413, "Maximum request size is 2 MiB.")
        try:
            raw = self.rfile.read(int(length)).decode("utf-8-sig")
            if content_type == "text/csv":
                return raw
            obj = json.loads(raw)
            if not isinstance(obj, dict):
                raise RequestError(400, "Send a JSON object.")
            for value in obj.values():
                if isinstance(value, str):
                    value.encode("utf-8")
            return obj
        except (ValueError, RecursionError) as exc:
            raise RequestError(400, "Invalid UTF-8 or malformed JSON.") from exc

    def dispatch(self):
        port = self.server.server_port
        hosts = {f"localhost:{port}", f"127.0.0.1:{port}"}
        if self.headers.get("Host") not in hosts:
            raise RequestError(403, "Use the local server address.")
        origin = self.headers.get("Origin")
        if origin and origin not in {"http://" + h for h in hosts}:
            raise RequestError(403, "External origins are disabled.")
        inbox = self.server.inbox
        url = urlsplit(self.path)
        path = url.path
        method = self.command
        if method == "GET" and path in ("/", "/health"):
            return 200, {"status": "ok", "service": "InboxIQ",
                         "training_examples": MODEL["count"]}
        if method == "POST" and path == "/predict":
            return 200, classify(self.read_input())
        if method == "POST" and path == "/emails":
            email_id, = inbox.save([classify(self.read_input())])
            return 201, inbox.get(email_id)
        if method == "POST" and path == "/emails/import":
            ids = inbox.save(parse_csv(self.read_input("text/csv")))
            return 201, {"imported": len(ids), "ids": ids}
        if method == "GET" and path == "/emails":
            query = parse_qs(url.query, keep_blank_values=True)
            limit = query.get("limit", ["50"])[0]
            offset = query.get("offset", ["0"])[0]
            if (not re.fullmatch(r"[0-9]{1,3}", limit) or not 1 <= int(limit) <= 100
                    or not re.fullmatch(r"[0-9]{1,9}", offset)):
                raise RequestError(400, "Use limit 1-100 and a nonnegative offset.")
            return 200, {"emails": inbox.list_emails(int(limit), int(offset))}
        match = re.fullmatch(r"/emails/([1-9][0-9]{0,17})", path)
        if match and method in ("GET", "PATCH"):
            email_id = int(match[1])
            if method == "PATCH":
                data = self.read_input()
                if data.keys() != {"urgency"}:
                    raise RequestError(400, "Send only the urgency field.")
                email = inbox.correct(email_id, data["urgency"])
            else:
                email = inbox.get(email_id)
            if email is None:
                raise RequestError(404, "Email not found.")
            return 200, email
        raise RequestError(404, "Unknown endpoint or method.")

    def handle_api(self):
        try:
            self.reply(*self.dispatch())
        except RequestError as exc:
            self.reply(exc.status, {"error": str(exc)})
        except InvalidEmail as exc:
            self.reply(400, {"error": str(exc)})
        except ValueError:
            self.reply(400, {"error": "Invalid request."})
        except sqlite3.Error:
            self.reply(503, {"error": "Local database unavailable."})

    do_GET = do_POST = do_PATCH = handle_api


def make_server(port=8000, database=ROOT / "inbox.sqlite3"):
    inbox = Inbox(database)
    server = ThreadingHTTPServer(("127.0.0.1", port), Handler)
    server.inbox = inbox
    return server


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--port", type=int, default=8000)
    parser.add_argument("--demo", action="store_true", help="Score 12 examples without saving and exit")
    options = parser.parse_args()
    if options.demo:
        for item in parse_csv((ROOT / "sample.csv").read_text(encoding="utf-8-sig")):
            label = item["predicted"]
            score = f"{item['scores'][label]:.1%}" if label else "-"
            review = "  [review]" if item["needs_review"] else ""
            print(f"{label or 'Unknown':8} {score:>6}  {item['subject']}{review}")
        raise SystemExit(0)
    with make_server(options.port) as server:
        print(f"InboxIQ running at http://127.0.0.1:{server.server_port}/health", flush=True)
        print("Press Ctrl+C to stop.", flush=True)
        try:
            server.serve_forever()
        except KeyboardInterrupt:
            pass

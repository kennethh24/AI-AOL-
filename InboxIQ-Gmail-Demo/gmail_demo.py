"""Single-user local Gmail demo. Uses the classifier from InboxIQ-Step2."""
import base64
import html
import os
import secrets
import sys
import webbrowser
from email import policy
from email.parser import BytesParser
from html.parser import HTMLParser
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path
from urllib.parse import parse_qs
from urllib.error import HTTPError

HERE = Path(__file__).resolve().parent
candidates = [HERE, HERE.parent, Path.home() / "Desktop/AI AOL/InboxIQ-Step2"]
project = next((p for p in candidates if all((p/f).is_file() for f in ("inbox.py","model.json","train.py"))), None)
if not project:
    raise SystemExit("Ekstrak folder demo ke dalam folder InboxIQ-Step2 yang berisi model.json.")
sys.path.insert(0, str(project))
from inbox import classify

SCOPE = "https://www.googleapis.com/auth/gmail.readonly"
CONFIG = Path(os.environ.get("LOCALAPPDATA", str(Path.home()))) / "InboxIQ" / "credentials.json"

class VisibleText(HTMLParser):
    def __init__(self):
        super().__init__()
        self.parts = []
        self.hidden = 0

    def handle_starttag(self, tag, attrs):
        if tag in ("style", "script"):
            self.hidden += 1

    def handle_endtag(self, tag):
        if tag in ("style", "script"):
            self.hidden = max(0, self.hidden - 1)

    def handle_data(self, data):
        if not self.hidden:
            self.parts.append(data)

def score_raw(encoded):
    data = base64.urlsafe_b64decode(encoded + "=" * (-len(encoded) % 4))
    message = BytesParser(policy=policy.default).parsebytes(data)
    part = message.get_body(preferencelist=("plain","html"))
    body = part.get_content() if part else ""
    if part and part.get_content_type() == "text/html":
        parser = VisibleText()
        parser.feed(body)
        body = " ".join(parser.parts)
    subject = str(message.get("Subject", ""))[:500].replace("\0","").strip()
    body = body[:50000].replace("\0","").strip()
    result = classify({"subject":subject, "body":body}) if subject or body else {}
    return subject or "(tanpa subjek)", result.get("predicted") or "Unclassified", result.get("needs_review", True)

def fetch_rows(creds):
    from googleapiclient.discovery import build
    api = build("gmail","v1",credentials=creds,cache_discovery=False).users().messages()
    refs = api.list(userId="me",labelIds=["INBOX"],maxResults=10).execute().get("messages",[])
    rows = []
    for ref in refs:
        msg = api.get(userId="me",id=ref["id"],format="raw",fields="raw").execute()
        rows.append(score_raw(msg["raw"]))
    return sorted(rows,key=lambda row: ["High","Unclassified","Medium","Low"].index(row[1]))

def mock_rows():
    from email.message import EmailMessage
    rows = []
    for title, body in [("Ujian hari ini","Unduh soal sekarang dan kumpulkan jawaban dalam satu jam."),("Next week's project","Please share your preferred design before our meeting next week."),("Early bird promo","Diskon bimbel UAS ends tonight. Join kalau berminat!")]:
        m = EmailMessage()
        m["Subject"] = title
        m.set_content(body)
        rows.append(score_raw(base64.urlsafe_b64encode(m.as_bytes()).decode()))
    return rows

class Handler(BaseHTTPRequestHandler):
    def log_message(self,*args):
        pass

    def page(self):
        app = self.server
        def button(path,label):
            return f'<form method="post" action="/{path}"><input type="hidden" name="csrf" value="{app.csrf}"><button>{label}</button></form>'
        controls = button("sample","Coba 3 email fiktif")
        if app.creds:
            controls += button("analyze","Analisis 10 email inbox") + button("disconnect","Putuskan sesi")
        else:
            controls += button("connect","Hubungkan Gmail")
        rows = "".join("<tr><td>"+html.escape(s)+"</td><td>"+p+"</td><td>"+("Perlu dicek" if r else "")+"</td></tr>" for s,p,r in app.rows)
        table = '<table><tr><th>Subjek</th><th>Prioritas</th><th>Tinjau</th></tr>'+rows+"</table>" if rows else ""
        page = ('<!doctype html><html lang="id"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>InboxIQ Gmail</title><style>body{font:16px system-ui;max-width:780px;margin:8vh auto;padding:20px;color:#17294a}form{display:inline-block;margin:0 8px 10px 0}button{background:#234c81;color:white;padding:10px 15px;border:0;border-radius:6px;cursor:pointer}table{width:100%;border-collapse:collapse}td,th{text-align:left;padding:12px;border-bottom:1px solid #ddd}</style><h1>InboxIQ</h1><p>'+html.escape(app.notice)+'</p>'+controls+table+'</html>').encode()
        self.send_response(200)
        self.send_header("Content-Type","text/html; charset=utf-8")
        self.send_header("Cache-Control","no-store")
        self.send_header("Content-Security-Policy","default-src 'none'; style-src 'unsafe-inline'; form-action 'self'; frame-ancestors 'none'")
        self.end_headers()
        self.wfile.write(page)

    def do_GET(self):
        if self.path != "/" or self.headers.get("Host") != self.server.host:
            return self.send_error(404)
        self.page()

    def do_POST(self):
        app = self.server
        if self.headers.get("Host") != app.host or self.headers.get("Origin") not in (None,"http://"+app.host):
            return self.send_error(403)
        size = self.headers.get("Content-Length","")
        if not size.isdecimal() or len(size)>4 or int(size)>1024:
            return self.send_error(400)
        token = parse_qs(self.rfile.read(int(size)).decode("ascii","ignore")).get("csrf",[""])[0]
        if not secrets.compare_digest(token,app.csrf):
            return self.send_error(403)
        try:
            if self.path == "/sample":
                app.rows = mock_rows()
                app.notice = "Hasil untuk tiga email fiktif."
            elif self.path == "/connect":
                from google_auth_oauthlib.flow import InstalledAppFlow
                if not CONFIG.is_file():
                    app.notice = "Simpan OAuth Desktop JSON di "+str(CONFIG)
                else:
                    flow = InstalledAppFlow.from_client_secrets_file(str(CONFIG), [SCOPE], autogenerate_code_verifier=True)
                    app.creds = flow.run_local_server(host="127.0.0.1", port=0, timeout_seconds=150, prompt="select_account consent", authorization_prompt_message="")
                    app.rows = []
                    app.notice = "Gmail terhubung. Pilih Analisis untuk membaca inbox."
            elif self.path == "/analyze" and app.creds:
                app.rows = fetch_rows(app.creds)
                app.notice = f"{len(app.rows)} pesan dari inbox Gmail."
            elif self.path == "/disconnect":
                app.creds,app.rows = None,[]
                app.notice = "Koneksi lokal ditutup."
            else:
                return self.send_error(404)
        except ModuleNotFoundError:
            app.notice = "Jalankan Install-Gmail.cmd dahulu untuk mengaktifkan koneksi Google."
        except Exception as exc:
            app.notice = "Proses gagal ("+type(exc).__name__+"). Periksa internet, Gmail API, test user dan konfigurasi Desktop OAuth, lalu coba lagi."
        self.send_response(303)
        self.send_header("Location","/")
        self.end_headers()

if __name__ == "__main__":
    with HTTPServer(("127.0.0.1",0), Handler) as app:
        app.host = f"127.0.0.1:{app.server_port}"
        app.csrf = secrets.token_urlsafe(32)
        app.creds,app.rows = None,[]
        app.notice = "Pilih contoh fiktif atau hubungkan akun Gmail uji."
        print("InboxIQ: http://"+app.host+"/ (Ctrl+C untuk berhenti)",flush=True)
        webbrowser.open("http://"+app.host+"/")
        try:
            app.serve_forever()
        except KeyboardInterrupt:
            pass

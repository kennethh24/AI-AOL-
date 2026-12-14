"""Offline email classification and storage. No web framework required."""
import csv
import io
import json
import sqlite3
from contextlib import closing

from train import LABELS, ROOT, probability, vector

MODEL = json.loads((ROOT / "model.json").read_text(encoding="utf-8"))
FIELDS = {"sender": 320, "subject": 500, "body": 50_000}
MAX_ROWS = 500


class InvalidEmail(ValueError):
    pass


def classify(data, model=MODEL):
    """Score the subject and body only. Sender is display metadata."""
    if not isinstance(data, dict) or data.keys() - FIELDS.keys():
        raise InvalidEmail("Use a JSON object with sender, subject and body fields.")
    email = {}
    for key, limit in FIELDS.items():
        value = data.get(key, "")
        if not isinstance(value, str) or len(value) > limit or "\x00" in value:
            raise InvalidEmail(f"{key} must be text up to {limit} characters.")
        email[key] = value.strip()
    text = (email["subject"] + " " + email["body"]).strip()
    if not text:
        raise InvalidEmail("Provide a subject or body.")

    features = vector(text, model["vocab"])
    # The last feature is the bias. Alone it says nothing about the email.
    if len(features) == 1:
        return dict(email, predicted=None, scores=None, needs_review=True)
    scores = dict(zip(LABELS, probability(features, model["W"])))
    predicted = max(scores, key=scores.get)
    return dict(email, predicted=predicted, scores=scores,
                needs_review=scores[predicted] < 0.60)


def parse_csv(text):
    reader = csv.DictReader(io.StringIO(text, newline=""), strict=True)
    try:
        header = reader.fieldnames or []
        if len(header) != len(FIELDS) or set(header) != set(FIELDS):
            raise InvalidEmail("CSV headers must be sender,subject,body.")
        batch = []
        for row in reader:
            if len(batch) >= MAX_ROWS:
                raise InvalidEmail(f"Import at most {MAX_ROWS} emails at once.")
            try:
                batch.append(classify(row))
            except InvalidEmail as exc:
                raise InvalidEmail(f"CSV line {reader.line_num} - {exc}") from exc
    except csv.Error as exc:
        raise InvalidEmail(f"Invalid CSV near line {reader.line_num}.") from exc
    if not batch:
        raise InvalidEmail("CSV has no emails.")
    return batch


class Inbox:
    """Each request owns a connection. A batch commits as a single transaction."""

    def __init__(self, path):
        self.path = path
        with closing(self.connect()) as db, db:
            db.execute("""
                CREATE TABLE IF NOT EXISTS emails (
                    id INTEGER PRIMARY KEY,
                    sender TEXT NOT NULL,
                    subject TEXT NOT NULL,
                    body TEXT NOT NULL,
                    predicted TEXT CHECK (predicted IN ('High','Medium','Low')),
                    scores TEXT,
                    needs_review INTEGER NOT NULL,
                    override TEXT CHECK (override IN ('High','Medium','Low')),
                    created_at TEXT DEFAULT CURRENT_TIMESTAMP
                )
            """)

    def connect(self):
        db = sqlite3.connect(self.path)
        db.row_factory = sqlite3.Row
        return db

    @staticmethod
    def result(row):
        email = dict(row)
        email["scores"] = json.loads(email["scores"])
        email["urgency"] = email["override"] or email["predicted"]
        email["needs_review"] = bool(email["needs_review"] and not email["override"])
        return email

    def save(self, messages):
        ids = []
        with closing(self.connect()) as db, db:
            for email in messages:
                cursor = db.execute("""
                    INSERT INTO emails (sender, subject, body, predicted, scores, needs_review)
                    VALUES (:sender, :subject, :body, :predicted, :scores, :needs_review)
                """, {**email, "scores": json.dumps(email["scores"])})
                ids.append(cursor.lastrowid)
        return ids

    def get(self, email_id):
        with closing(self.connect()) as db:
            row = db.execute("SELECT * FROM emails WHERE id = ?", (email_id,)).fetchone()
            return self.result(row) if row else None

    def list_emails(self, limit=50, offset=0):
        with closing(self.connect()) as db:
            rows = db.execute("""
                SELECT * FROM emails
                ORDER BY CASE COALESCE(override, predicted)
                    WHEN 'High' THEN 0 WHEN 'Medium' THEN 2 WHEN 'Low' THEN 3 ELSE 1 END,
                    id DESC LIMIT ? OFFSET ?
            """, (limit, offset))
            return [self.result(row) for row in rows]

    def correct(self, email_id, urgency):
        if urgency is not None and urgency not in LABELS:
            raise InvalidEmail("Use High, Medium, Low or null to reset.")
        with closing(self.connect()) as db, db:
            db.execute("UPDATE emails SET override = ? WHERE id = ?", (urgency, email_id))
        return self.get(email_id)

"""
A small local web app for browsing the downloaded tarot images and keeping notes on each card.

Run from the folder that contains tarot_catalog.db and the tarot_images folder:
    python tarot_viewer.py
Then open http://127.0.0.1:8000 in your browser.

Standard library only. Notes are stored in their own table (card_notes), separate from
card_images, so re-running catalog_tarot.py (which uses INSERT OR REPLACE) can never wipe them.
"""

import json
import mimetypes
import sqlite3
from datetime import datetime, timezone
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import quote, unquote, urlparse

DB_PATH = "tarot_catalog.db"
IMAGE_DIR = Path("tarot_images")
INDEX_FILE = Path(__file__).parent / "index.html"

# 127.0.0.1 means only this computer can reach the app. See the notes before changing it:
# the app has no login, and anyone who can reach it can edit your notes.
HOST = "127.0.0.1"
PORT = 8000

MAX_BODY_BYTES = 200_000  # reject absurdly large note submissions


def get_connection():
    """Open a fresh connection per request (SQLite connections shouldn't be shared across threads)."""
    connection = sqlite3.connect(DB_PATH)
    connection.row_factory = sqlite3.Row
    return connection


def init_db():
    with get_connection() as connection:
        connection.execute(
            """
            CREATE TABLE IF NOT EXISTS card_notes (
                title      TEXT PRIMARY KEY,
                notes      TEXT NOT NULL,
                updated_at TEXT NOT NULL
            )
            """
        )


def list_cards():
    """Every successfully downloaded card, joined with its notes (if any)."""
    with get_connection() as connection:
        rows = connection.execute(
            """
            SELECT c.title, c.suit, c.number, c.card_name, c.local_path, c.page_url,
                   COALESCE(n.notes, '') AS notes
            FROM card_images AS c
            LEFT JOIN card_notes AS n ON n.title = c.title
            WHERE c.download_status = 'ok'
            ORDER BY c.suit, c.number, c.title
            """
        ).fetchall()

    cards = []
    for row in rows:
        card = dict(row)
        filename = Path(card.pop("local_path")).name
        card["image"] = "/images/" + quote(filename)
        cards.append(card)
    return cards


def save_notes(title, notes):
    """Insert or update the notes for one card. Returns False if the card doesn't exist."""
    with get_connection() as connection:
        exists = connection.execute(
            "SELECT 1 FROM card_images WHERE title = ?", (title,)
        ).fetchone()
        if not exists:
            return False
        connection.execute(
            """
            INSERT INTO card_notes (title, notes, updated_at) VALUES (?, ?, ?)
            ON CONFLICT(title) DO UPDATE SET
                notes = excluded.notes,
                updated_at = excluded.updated_at
            """,
            (title, notes, datetime.now(timezone.utc).isoformat()),
        )
    return True


class Handler(BaseHTTPRequestHandler):
    def send_bytes(self, status, body, content_type, cache="no-store"):
        self.send_response(status)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", cache)
        self.end_headers()
        self.wfile.write(body)

    def send_json(self, status, payload):
        body = json.dumps(payload).encode("utf-8")
        self.send_bytes(status, body, "application/json; charset=utf-8")

    def do_GET(self):
        path = urlparse(self.path).path

        if path == "/":
            self.send_bytes(200, INDEX_FILE.read_bytes(), "text/html; charset=utf-8")

        elif path == "/api/cards":
            self.send_json(200, list_cards())

        elif path.startswith("/images/"):
            # Path(...).name strips any folder parts, which blocks "../" path tricks
            name = Path(unquote(path[len("/images/"):])).name
            file_path = IMAGE_DIR / name
            if file_path.is_file():
                content_type = mimetypes.guess_type(name)[0] or "application/octet-stream"
                self.send_bytes(200, file_path.read_bytes(), content_type, cache="max-age=86400")
            else:
                self.send_json(404, {"error": "image not found"})

        else:
            self.send_json(404, {"error": "not found"})

    def do_PUT(self):
        if urlparse(self.path).path != "/api/notes":
            self.send_json(404, {"error": "not found"})
            return

        length = int(self.headers.get("Content-Length", 0))
        if length > MAX_BODY_BYTES:
            self.send_json(413, {"error": "notes too large"})
            return

        try:
            data = json.loads(self.rfile.read(length))
            title = data["title"]
            notes = data["notes"]
            if not isinstance(title, str) or not isinstance(notes, str):
                raise ValueError
        except (ValueError, KeyError):
            self.send_json(400, {"error": "expected JSON with string fields 'title' and 'notes'"})
            return

        if save_notes(title, notes):
            self.send_json(200, {"ok": True})
        else:
            self.send_json(404, {"error": "unknown card"})


def main():
    init_db()
    server = ThreadingHTTPServer((HOST, PORT), Handler)
    print(f"Serving on http://{HOST}:{PORT}  (Ctrl+C to stop)")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\nStopped.")


if __name__ == "__main__":
    main()

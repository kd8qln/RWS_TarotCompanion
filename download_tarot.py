"""
Download the images listed in tarot_catalog.db.

Run with:
    python download_tarot.py

Safe to re-run: files already downloaded and verified are skipped.
"""

import hashlib
import sqlite3
import time
import urllib.error
import urllib.request
from pathlib import Path

DB_PATH = "tarot_catalog.db"
OUTPUT_DIR = Path("tarot_images")

# Which rows to download. Same idea as the SQL we wrote: ORDER BY + LIMIT.
# Set ROW_LIMIT = None to download everything in the catalog.
ROW_LIMIT = 107
ORDER_BY = "title"

# Wikimedia asks clients to identify themselves. Use your own contact info.
USER_AGENT = "TarotCatalogScript/1.0 (personal hobby project; your-email@example.com)"

DELAY_SECONDS = 1.0   # pause between downloads to be polite to the server
MAX_RETRIES = 3


def add_status_columns(connection):
    """Add local_path and download_status columns if they don't exist yet."""
    existing = {row[1] for row in connection.execute("PRAGMA table_info(card_images)")}
    if "local_path" not in existing:
        connection.execute("ALTER TABLE card_images ADD COLUMN local_path TEXT")
    if "download_status" not in existing:
        connection.execute("ALTER TABLE card_images ADD COLUMN download_status TEXT")
    connection.commit()


def safe_filename(title):
    """'File:RWS Tarot 1910 - Pentacles 08.png' -> 'RWS Tarot 1910 - Pentacles 08.png'"""
    name = title.removeprefix("File:")
    for bad_char in '<>:"/\\|?*':
        name = name.replace(bad_char, "_")
    return name


def sha1_of_file(path):
    digest = hashlib.sha1()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(65536), b""):
            digest.update(chunk)
    return digest.hexdigest()


def download(url, destination):
    """Download one file, retrying on rate limits (HTTP 429) and server errors."""
    request = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
    for attempt in range(1, MAX_RETRIES + 1):
        try:
            with urllib.request.urlopen(request, timeout=60) as response:
                destination.write_bytes(response.read())
            return
        except urllib.error.HTTPError as error:
            retryable = error.code == 429 or error.code >= 500
            if retryable and attempt < MAX_RETRIES:
                time.sleep(5 * attempt)  # back off a little longer each time
                continue
            raise


def main():
    OUTPUT_DIR.mkdir(exist_ok=True)
    connection = sqlite3.connect(DB_PATH)
    add_status_columns(connection)

    query = f"SELECT title, url, sha1 FROM card_images ORDER BY {ORDER_BY}"
    if ROW_LIMIT is not None:
        query += f" LIMIT {int(ROW_LIMIT)}"
    rows = connection.execute(query).fetchall()
    print(f"Processing {len(rows)} files...")

    counts = {"downloaded": 0, "skipped": 0, "failed": 0}

    for title, url, expected_sha1 in rows:
        destination = OUTPUT_DIR / safe_filename(title)

        # Skip files we already have and that match the catalog's hash
        if destination.exists() and sha1_of_file(destination) == expected_sha1:
            status = "ok"
            counts["skipped"] += 1
        else:
            try:
                download(url, destination)
                if sha1_of_file(destination) == expected_sha1:
                    status = "ok"
                    counts["downloaded"] += 1
                    print(f"  downloaded: {destination.name}")
                else:
                    status = "hash_mismatch"
                    counts["failed"] += 1
                    print(f"  HASH MISMATCH: {destination.name}")
            except Exception as error:
                status = f"error: {error}"
                counts["failed"] += 1
                print(f"  FAILED: {destination.name} ({error})")
            time.sleep(DELAY_SECONDS)

        connection.execute(
            "UPDATE card_images SET local_path = ?, download_status = ? WHERE title = ?",
            (str(destination) if status == "ok" else None, status, title),
        )
        connection.commit()

    connection.close()
    print(f"\nDone. Downloaded: {counts['downloaded']}, "
          f"already had: {counts['skipped']}, failed: {counts['failed']}")


if __name__ == "__main__":
    main()

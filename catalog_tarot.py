"""
Catalog the files in a Wikimedia Commons category into a SQLite database.

Uses only the Python standard library. Run with:
    python catalog_tarot.py

Result: tarot_catalog.db with one row per image file.
"""

import json
import re
import sqlite3
import time
import urllib.parse
import urllib.request

API_URL = "https://commons.wikimedia.org/w/api.php"
CATEGORY = "Category:Rider-Waite_tarot_deck"
DB_PATH = "tarot_catalog.db"

# Wikimedia asks API clients to identify themselves. Put your own contact info here.
USER_AGENT = "TarotCatalogScript/1.0 (personal hobby project; your-email@example.com)"

# Filename patterns. Best effort: unmatched files are still stored, just with NULL suit/number.
# Example: "File:RWS Tarot 1910 - Pentacles 08.png"
MINOR_PATTERN = re.compile(
    r"^File:RWS Tarot 1910 - (?P<suit>[A-Za-z]+) (?P<number>\d{2})\.\w+$"
)
# Example (major arcana style): "File:RWS Tarot 00 Fool.jpg"
MAJOR_PATTERN = re.compile(
    r"^File:RWS Tarot (?P<number>\d{2}) (?P<name>.+)\.\w+$"
)


def api_get(params):
    """Make one API request and return the parsed JSON."""
    params = {**params, "format": "json"}
    url = API_URL + "?" + urllib.parse.urlencode(params)
    request = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
    with urllib.request.urlopen(request, timeout=30) as response:
        return json.load(response)


def fetch_category_files(category):
    """
    Yield one dict per file in the category.
    The API returns results in pages; the 'continue' value tells us how to get the next page.
    """
    params = {
        "action": "query",
        "generator": "categorymembers",
        "gcmtitle": category,
        "gcmtype": "file",       # files only, skip subcategories
        "gcmlimit": 50,
        "prop": "imageinfo",
        "iiprop": "url|size|mime|sha1",
    }
    while True:
        data = api_get(params)
        for page in data.get("query", {}).get("pages", {}).values():
            info = page.get("imageinfo", [{}])[0]
            yield {
                "title": page["title"],
                "url": info.get("url"),
                "page_url": info.get("descriptionurl"),
                "width": info.get("width"),
                "height": info.get("height"),
                "size_bytes": info.get("size"),
                "mime": info.get("mime"),
                "sha1": info.get("sha1"),
            }
        if "continue" not in data:
            break
        params.update(data["continue"])  # carry the continuation tokens into the next request
        time.sleep(0.5)                  # be polite to the server


def parse_title(title):
    """Pull suit/number/name out of the file name if it matches a known pattern."""
    match = MINOR_PATTERN.match(title)
    if match:
        return match["suit"], int(match["number"]), None
    match = MAJOR_PATTERN.match(title)
    if match:
        return "Major Arcana", int(match["number"]), match["name"]
    return None, None, None


def init_db(connection):
    connection.execute(
        """
        CREATE TABLE IF NOT EXISTS card_images (
            title       TEXT PRIMARY KEY,
            suit        TEXT,
            number      INTEGER,
            card_name   TEXT,
            url         TEXT,
            page_url    TEXT,
            width       INTEGER,
            height      INTEGER,
            size_bytes  INTEGER,
            mime        TEXT,
            sha1        TEXT
        )
        """
    )


def main():
    connection = sqlite3.connect(DB_PATH)
    init_db(connection)

    count = 0
    for item in fetch_category_files(CATEGORY):
        suit, number, card_name = parse_title(item["title"])
        connection.execute(
            """
            INSERT OR REPLACE INTO card_images
                (title, suit, number, card_name, url, page_url,
                 width, height, size_bytes, mime, sha1)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                item["title"], suit, number, card_name, item["url"], item["page_url"],
                item["width"], item["height"], item["size_bytes"], item["mime"], item["sha1"],
            ),
        )
        count += 1

    connection.commit()
    print(f"Cataloged {count} files into {DB_PATH}")

    # Quick summary so you can see how well the filename parsing did
    print("\nFiles per suit (NULL = filename didn't match a pattern):")
    for suit, n in connection.execute(
        "SELECT suit, COUNT(*) FROM card_images GROUP BY suit ORDER BY suit"
    ):
        print(f"  {suit}: {n}")

    connection.close()


if __name__ == "__main__":
    main()

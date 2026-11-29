#!/usr/bin/env python3
"""Rebuild cards.js from the notes file.

Usage:  python build.py            (looks for SanctumRegiumDB.csv / .tsv / .txt)
        python build.py MyFile.txt (use a specific file)

Works with comma- or tab-delimited files, and with the encodings Excel produces
(UTF-8, "Unicode Text" UTF-16, or older ANSI/cp1252).
"""
import csv
import io
import json
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
SOURCES = ["SanctumRegiumDB.csv", "SanctumRegiumDB.tsv", "SanctumRegiumDB.txt"]
IMAGE_DIR = HERE / "images"
IMAGE_EXTS = {".png", ".jpg", ".jpeg", ".webp"}
ID_PREFIXES = "MWCSP"

# Columns holding several values in one cell -> the separator between them.
# If you add a new list-style column, add it here.
LIST_FIELDS = {
    "SummaryKeywords": ";",
    "SuiteKeywords": ",",
    "KeyNouns": ";",
    "KeyVerbs": ";",
    "IndexKeywords": ";",
}


def read_text(path):
    raw = path.read_bytes()
    if raw.startswith((b"\xff\xfe", b"\xfe\xff")):
        return raw.decode("utf-16")
    try:
        return raw.decode("utf-8-sig")
    except UnicodeDecodeError:
        return raw.decode("cp1252")


def find_source():
    if len(sys.argv) > 1:
        return Path(sys.argv[1])
    for name in SOURCES:
        if (HERE / name).exists():
            return HERE / name
    sys.exit("No notes file found. Put SanctumRegiumDB.csv next to build.py.")


def split_list(value, sep):
    return [part.strip() for part in value.split(sep) if part.strip()]


def main():
    source = find_source()
    text = read_text(source)
    first_line = text.splitlines()[0]
    delimiter = "\t" if "\t" in first_line else ","
    reader = csv.DictReader(io.StringIO(text, newline=""), delimiter=delimiter)

    cards, seen, warnings = [], set(), []
    for line_no, row in enumerate(reader, start=2):
        if None in row:
            warnings.append(f"line {line_no}: more cells than headers (extra cells ignored)")
            row.pop(None)
        card = {key.strip(): (value or "").strip() for key, value in row.items() if key}
        card_id = card.get("CardID", "")
        if not card_id:
            continue  # blank trailing rows that Excel leaves behind
        if card_id in seen:
            warnings.append(f"line {line_no}: duplicate CardID {card_id}")
        seen.add(card_id)
        if card_id[0] not in ID_PREFIXES:
            warnings.append(f"{card_id}: prefix not one of {', '.join(ID_PREFIXES)}; it will not appear in the sidebar")
        for field, sep in LIST_FIELDS.items():
            if field in card:
                card[field] = split_list(card[field], sep)
        cards.append(card)

    if IMAGE_DIR.exists():
        have = {p.stem for p in IMAGE_DIR.iterdir() if p.suffix.lower() in IMAGE_EXTS}
        missing = [c["CardID"] for c in cards if c["CardID"] not in have]
        if missing:
            shown = ", ".join(missing[:8]) + (f" ... ({len(missing)} total)" if len(missing) > 8 else "")
            warnings.append(f"no image found for: {shown}")
    else:
        warnings.append("images/ folder not found")

    out = HERE / "cards.js"
    out.write_text("const CARDS = " + json.dumps(cards, ensure_ascii=False, indent=1) + ";\n", encoding="utf-8")
    print(f"Read {source.name}: {len(cards)} cards -> {out.name}")
    for w in warnings:
        print("  warning:", w)


if __name__ == "__main__":
    main()

#!/usr/bin/env python3
"""Build SanctumRegium.html: ONE self-contained file (cards + images inside).

Usage:  python make_standalone.py     (run after build.py, next to index.html)
Copy just SanctumRegium.html to your phone - no folder needed.
"""
import base64, json, mimetypes
from pathlib import Path

HERE = Path(__file__).resolve().parent
html = (HERE / "index.html").read_text(encoding="utf-8")
cards = (HERE / "cards.js").read_text(encoding="utf-8")

# 1. inline cards.js
tag = '<script src="cards.js"></script>'
assert tag in html, "index.html no longer has the cards.js script tag"
html = html.replace(tag, "<script>\n" + cards + "</script>")

# 2. embed images as data URIs
imgs = {}
d = HERE / "images"
if d.exists():
    for p in sorted(d.iterdir()):
        if p.suffix.lower() in {".png", ".jpg", ".jpeg", ".webp"}:
            mime = mimetypes.guess_type(p.name)[0] or "image/png"
            imgs[f"{p.stem}.{p.suffix.lower()[1:]}"] = (
                f"data:{mime};base64," + base64.b64encode(p.read_bytes()).decode())
helper = ("<script>const IMGDATA=" + json.dumps(imgs) + ";"
          "const IMGSRC=(id,ext)=>IMGDATA[id+'.'+ext]||('images/'+id+'.'+ext);</script>\n")
html = html.replace("<script>\nif(typeof CARDS", helper + "<script>\nif(typeof CARDS", 1)

for old, new in [
    ("images/${el.dataset.id}.${IMG_EXTS[i]}", "${IMGSRC(el.dataset.id,IMG_EXTS[i])}"),
    ("images/${esc(c.CardID)}.${IMG_EXTS[0]}", "${IMGSRC(c.CardID,IMG_EXTS[0])}"),
    ("images/${esc(d.id)}.${IMG_EXTS[0]}", "${IMGSRC(d.id,IMG_EXTS[0])}"),
]:
    assert old in html, f"pattern not found: {old}"
    html = html.replace(old, new)

out = HERE / "SanctumRegium.html"
out.write_text(html, encoding="utf-8")
print(f"Wrote {out.name}: {len(imgs)} images embedded, {out.stat().st_size/1e6:.1f} MB")

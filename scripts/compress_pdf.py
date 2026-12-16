#!/usr/bin/env python3
"""Compress a facing-edition PDF by downsampling page images.

Typical saving ~60%. Page count, bookmarks and the translation text
layer are preserved. Verify page count after compression; spot-check
rendered pages for readability before uploading.
"""
import argparse, io, os, sys
import pymupdf
from PIL import Image

def compress(src, dst, dpi=150, quality=62):
    d = pymupdf.open(src)
    disp = {}
    for p in d:
        for img in p.get_images(full=True):
            for r in p.get_image_rects(img[0]):
                disp[img[0]] = max(disp.get(img[0], 0), r.width)
    for xref, wpt in disp.items():
        try:
            base = d.extract_image(xref)
            im = Image.open(io.BytesIO(base["image"]))
        except Exception:
            continue
        target = int(wpt / 72 * dpi)
        if target <= 0:
            continue
        if im.width > target:
            im = im.resize((target, int(im.height * target / im.width)), Image.LANCZOS)
        if im.mode != "L":
            small = im.convert("RGB").resize((50, 50))
            px = list(small.getdata())
            sat = sum(max(c) - min(c) for c in px) / len(px)
            im = im.convert("L") if sat < 28 else im.convert("RGB")
        buf = io.BytesIO()
        im.save(buf, "JPEG", quality=quality, optimize=True)
        data = buf.getvalue()
        try:
            orig = len(d.xref_stream_raw(xref) or b"")
        except Exception:
            orig = 10 ** 18
        if len(data) < orig:
            d.update_stream(xref, data)
    d.save(dst, garbage=3, deflate=True)
    n = len(d); d.close()
    return n

if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("src"); ap.add_argument("dst")
    ap.add_argument("--dpi", type=int, default=150)
    ap.add_argument("--quality", type=int, default=62)
    a = ap.parse_args()
    n = compress(a.src, a.dst, a.dpi, a.quality)
    o, c = os.path.getsize(a.src), os.path.getsize(a.dst)
    print(f"{a.src} pages={n} {o//1048576}MB -> {c//1048576}MB")

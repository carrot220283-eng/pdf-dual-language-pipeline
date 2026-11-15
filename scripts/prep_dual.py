# -*- coding: utf-8 -*-
r"""Prepare a route B/C project: one page image per source page + meta.json.

    python prep_dual.py "<books>/Some Book.pdf" "<proj>/some-book" --dpi 200

Creates <proj>/{pages,ocr,trans,fonts,out}/ and renders pages/pNNNN.jpg.
Why 200 dpi: enough for the transcriber to read 6pt footnotes, small enough that
a 300-page book stays around 100-200 MB of images.

The embedded image stream is NOT reused by default: plenty of scanned books
store it flipped or rotated relative to the page, and a flipped page silently
ruins the transcription. `--reuse-images` is available for clean scans only.
"""
import argparse
import io
import json
import os
import re
import sys

import pymupdf

JPEG_Q = 85


def _utf8_stdout():
    for stream in (sys.stdout, sys.stderr):
        try:
            stream.reconfigure(encoding="utf-8", errors="replace")
        except Exception:
            pass


def guess_title(path):
    stem = os.path.splitext(os.path.basename(path))[0]
    stem = stem.replace("_", " ").replace("+", " ")
    stem = re.sub(r"\s+", " ", stem).strip(" -")
    return stem


def parse_pages(spec, total):
    if not spec:
        return list(range(total))
    keep = []
    for part in spec.split(","):
        part = part.strip()
        if not part:
            continue
        if "-" in part:
            a, b = part.split("-", 1)
            keep += [p - 1 for p in range(int(a), int(b) + 1)]
        else:
            keep.append(int(part) - 1)
    return [p for p in keep if 0 <= p < total]


def render_page(doc, index, dpi, gray, reuse):
    page = doc[index]
    if reuse:
        try:
            infos = page.get_image_info(xrefs=True)
            if infos:
                best = max(infos, key=lambda x: (x["bbox"][2] - x["bbox"][0]) *
                           (x["bbox"][3] - x["bbox"][1]))
                b = best["bbox"]
                cover = ((b[2] - b[0]) * (b[3] - b[1])) / max(1.0, page.rect.width * page.rect.height)
                xref = best.get("xref") or 0
                if cover > 0.6 and xref:
                    pix = pymupdf.Pixmap(doc, xref)
                    if pix.n - pix.alpha >= 4:
                        pix = pymupdf.Pixmap(pymupdf.csRGB, pix)
                    if gray and pix.n > 1:
                        pix = pymupdf.Pixmap(pymupdf.csGRAY, pix)
                    return pix, "embedded", cover
        except Exception:
            pass
    pix = page.get_pixmap(dpi=dpi)
    if gray:
        pix = pymupdf.Pixmap(pymupdf.csGRAY, pix)
    return pix, "rendered", 1.0


def main(argv=None):
    _utf8_stdout()
    ap = argparse.ArgumentParser(
        prog="prep_dual.py",
        description="Create a facing-edition project (page images + meta.json).")
    ap.add_argument("pdf", help="source PDF")
    ap.add_argument("proj", nargs="?", default=None, help="project dir (default: ./<pdf stem>)")
    ap.add_argument("--dpi", type=int, default=200, help="render resolution (default 200)")
    ap.add_argument("--quality", type=int, default=JPEG_Q, help="JPEG quality (default 85)")
    ap.add_argument("--gray", action="store_true", help="store page images as grayscale")
    ap.add_argument("--reuse-images", action="store_true",
                    help="reuse the embedded image stream when it covers the page "
                         "(only for clean scans - check for flips)")
    ap.add_argument("--pages", default="", help="only these pages, e.g. 1-40")
    ap.add_argument("--title", default=None, help="title in the target language")
    ap.add_argument("--original-title", default=None, help="title as printed in the source")
    ap.add_argument("--author", default=None)
    ap.add_argument("--source-lang", default="en", help="source language code (default en)")
    ap.add_argument("--target-lang", default="zh", help="target language code (default zh)")
    ap.add_argument("--force", action="store_true", help="overwrite existing page images")
    args = ap.parse_args(argv)

    pdf = os.path.abspath(args.pdf)
    if not os.path.exists(pdf):
        raise SystemExit("PDF not found: %s" % pdf)
    proj = os.path.abspath(args.proj or os.path.splitext(os.path.basename(pdf))[0])
    for sub in ("pages", "src", "trans", "fonts", "out"):
        os.makedirs(os.path.join(proj, sub), exist_ok=True)
    pages_dir = os.path.join(proj, "pages")

    doc = pymupdf.open(pdf)
    total = doc.page_count
    picks = parse_pages(args.pages, total)
    print("source    : %s" % pdf)
    print("project   : %s" % proj)
    print("pages     : %d total, rendering %d at %d dpi%s%s"
          % (total, len(picks), args.dpi, " (gray)" if args.gray else "",
             " (reuse embedded)" if args.reuse_images else ""))
    if len(picks) != total:
        print("            NOTE: partial prep (%d of %d pages)" % (len(picks), total))

    counts = {"rendered": 0, "embedded": 0, "skipped": 0}
    total_bytes = 0
    first = picks[0] if picks else 0
    for idx in picks:
        out = os.path.join(pages_dir, "p%04d.jpg" % (idx + 1))
        if os.path.exists(out) and not args.force:
            counts["skipped"] += 1
            total_bytes += os.path.getsize(out)
            continue
        pix, how, _cover = render_page(doc, idx, args.dpi, args.gray, args.reuse_images)
        data = pix.tobytes("jpeg", jpg_quality=args.quality)
        with open(out, "wb") as f:
            f.write(data)
        counts[how] += 1
        total_bytes += len(data)

    page0 = doc[first]
    meta_path = os.path.join(proj, "meta.json")
    meta = {}
    if os.path.exists(meta_path):
        try:
            with io.open(meta_path, encoding="utf-8") as f:
                meta = json.load(f)
        except Exception:
            meta = {}
    meta.setdefault("title", args.title or guess_title(pdf))
    meta.setdefault("title_original", args.original_title or guess_title(pdf))
    meta.setdefault("author", args.author or "")
    meta.setdefault("subtitle", "")
    meta.setdefault("source_lang", args.source_lang)
    meta.setdefault("target_lang", args.target_lang)
    meta["src_pdf"] = pdf
    meta["pages_total"] = total
    meta["page_dpi"] = args.dpi
    meta["panel_w"] = round(page0.rect.width, 1)
    meta["panel_h"] = round(page0.rect.height, 1)
    meta["cover_page"] = 1
    meta["gray"] = bool(args.gray)
    io.open(meta_path, "w", encoding="utf-8").write(
        json.dumps(meta, ensure_ascii=False, indent=1))

    avg = total_bytes / 1048576.0 / max(1, len(picks))
    print("images    : %d rendered, %d embedded, %d skipped; %.1f MB total (%.2f MB/page)"
          % (counts["rendered"], counts["embedded"], counts["skipped"],
             total_bytes / 1048576.0, avg))
    print("meta      : %s" % meta_path)
    print("panel     : %.1f x %.1f pt (original page)" % (meta["panel_w"], meta["panel_h"]))
    print("\nNEXT: read pages/pNNNN.jpg and rewrite the text into src/pNNNN.txt")
    print("      (vision transcription by the model - never an OCR engine, never the PDF text layer),")
    print("      then translate src/ -> trans/ (same line structure).")
    doc.close()
    return 0


if __name__ == "__main__":
    sys.exit(main())

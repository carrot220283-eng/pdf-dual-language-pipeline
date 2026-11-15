# -*- coding: utf-8 -*-
r"""Render a scanned PDF to page images - the only safe way to get pages.

Why this exists
---------------
Some scans store the page bitmap as /ImageMask with a /Decode array that
inverts the samples. `doc.extract_image(xref)` returns the RAW stream, so those
pages come out black-background/white-text even though the page *renders* as
white-background/black-text. Stitching raw strips inverted a whole book once
(the Palmettos project). `page.get_pixmap()` applies the decode parameters and
always matches what a reader sees, so it is the only entry point here.

The brightness gate makes a whole-book inversion impossible to miss: if more
than 30% of pages are darker than 45% white, the run aborts.

Usage
-----
    python extract_pages.py --pdf "<books>/book.pdf" --proj "<proj>" [--dpi 200]
    python extract_pages.py --pdf ... --proj ... --pages 1-40   # trial run
    python extract_pages.py --pdf ... --proj ... --limit 12
"""
import argparse
import io
import os
import sys

import pymupdf

DARK_WHITE = 0.45      # a page with less white than this is suspicious
DARK_ABORT = 0.30      # abort when this share of pages is suspicious


def _utf8_stdout():
    for stream in (sys.stdout, sys.stderr):
        try:
            stream.reconfigure(encoding="utf-8", errors="replace")
        except Exception:
            pass


def parse_pages(spec, total):
    """'1-40,60' -> sorted list of 1-based page numbers inside 1..total."""
    if not spec:
        return list(range(1, total + 1))
    keep = set()
    for part in str(spec).split(","):
        part = part.strip()
        if not part:
            continue
        if "-" in part:
            a, b = part.split("-", 1)
            keep |= {p for p in range(int(a), int(b) + 1) if 1 <= p <= total}
        elif part.isdigit():
            p = int(part)
            if 1 <= p <= total:
                keep.add(p)
    return sorted(keep)


def white_ratio(pix):
    """Share of pixels brighter than mid-grey, read straight from the samples."""
    data = pix.samples
    if pix.n == 1:
        step, off = 1, 0
    else:
        step, off = pix.n, 0
    total = len(data) // step
    if not total:
        return 1.0
    bright = 0
    # sample at most 200k pixels: the number only needs two decimals
    stride = max(1, total // 200000)
    counted = 0
    for i in range(0, total, stride):
        j = i * step + off
        if data[j] > 128:
            bright += 1
        counted += 1
    return bright / float(counted or 1)


def main(argv=None):
    _utf8_stdout()
    ap = argparse.ArgumentParser(
        prog="extract_pages.py",
        description="Render PDF pages to <proj>/pages/pNNNN.jpg with an inversion guard.")
    ap.add_argument("--pdf", required=True, help="source PDF")
    ap.add_argument("--proj", required=True, help="project directory (pages/ is created inside)")
    ap.add_argument("--dpi", type=int, default=200, help="render resolution (default 200)")
    ap.add_argument("--quality", type=int, default=92, help="JPEG quality (default 92)")
    ap.add_argument("--pages", default="", help="only these pages, e.g. 1-40,60")
    ap.add_argument("--limit", type=int, default=0, help="only the first N pages (trial run)")
    ap.add_argument("--force", action="store_true", help="keep going even if the brightness gate trips")
    ap.add_argument("--overwrite", action="store_true", help="re-render pages that already exist")
    args = ap.parse_args(argv)

    if not os.path.exists(args.pdf):
        raise SystemExit("PDF not found: %s" % args.pdf)
    outdir = os.path.join(os.path.abspath(args.proj), "pages")
    os.makedirs(outdir, exist_ok=True)

    doc = pymupdf.open(args.pdf)
    total = doc.page_count
    wanted = parse_pages(args.pages, total)
    if args.limit:
        wanted = wanted[:args.limit]
    print("pdf    : %s" % args.pdf)
    print("pages  : %d in file, rendering %d at %d dpi" % (total, len(wanted), args.dpi))

    dpi = args.dpi
    dark, whites = [], []
    for i in wanted:
        path = os.path.join(outdir, "p%04d.jpg" % i)
        if os.path.exists(path) and not args.overwrite:
            pix = pymupdf.Pixmap(path)
            whites.append(white_ratio(pix))
            continue
        pix = doc[i - 1].get_pixmap(dpi=dpi, colorspace=pymupdf.csRGB, alpha=False)
        pix.save(path, jpg_quality=args.quality)
        wr = white_ratio(pix)
        whites.append(wr)
        if wr < DARK_WHITE:
            dark.append((i, round(wr * 100, 1)))

    doc.close()
    ratio = len(dark) / float(len(whites) or 1)
    mean = sum(whites) / float(len(whites) or 1)
    first = os.path.join(outdir, "p%04d.jpg" % wanted[0])
    print("output : %s" % outdir)
    print("brightness: mean white-ratio %.1f%%" % (100 * mean))
    print("dark pages (<%d%% white): %d (%.1f%%) %s"
          % (int(DARK_WHITE * 100), len(dark), 100 * ratio, dark[:12]))
    if ratio > DARK_ABORT and not args.force:
        raise SystemExit("ABORT: %.0f%% of pages are dark -- likely an inverted ImageMask scan.\n"
                         "Investigate the PDF decode parameters; do not ship inverted pages.\n"
                         "(rerun with --force only after you have LOOKED at one of: %s)"
                         % (100 * ratio, ", ".join("p%04d" % p for p, _ in dark[:5])))
    print("NEXT: open %s with read_image and confirm white page / black text before transcribing."
          % first)
    return 0


if __name__ == "__main__":
    sys.exit(main())

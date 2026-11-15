# -*- coding: utf-8 -*-
r"""Atomically deliver a built PDF (and the transcription text for route B/C).

    python deliver.py "<proj>" --kind book --name "书名 中文版.pdf" --dest "<deliver dir>"
    python deliver.py "<proj>" --kind dual --name "书名 中文对照版.pdf" --dest "<deliver dir>"

Never write the deliverable directly (a truncated write shows up as "file
corrupted" for the user). This script copies to a hidden temp name next to the
destination, re-opens it, compares page counts on two engines and the font set,
then os.replace()s it into place.

For --kind dual it also writes `<name stem>.source.txt` with
`===== p.N =====` blocks so the user can proofread the transcription.
Exit 1 if a gate fails; the temp file is removed.
"""
import argparse
import io
import os
import re
import shutil
import sys

import pymupdf

# Every embedded face must carry one of these families. PyMuPDF reports the
# PostScript-ish name, so "Book Head Bold" has to match the "Book Head" family.
EXPECT = {
    "book": ["HVBook CN", "Book Head"],
    "dual": ["DualBody", "DualHead"],
}
MAX_FONTS = {"book": 3, "dual": 3}
KEEP = {"book": "book.pdf", "dual": "dual.pdf"}


def _utf8_stdout():
    for stream in (sys.stdout, sys.stderr):
        try:
            stream.reconfigure(encoding="utf-8", errors="replace")
        except Exception:
            pass


def pdfium_pages(path):
    try:
        import pypdfium2 as pdfium
        d = pdfium.PdfDocument(path)
        n = len(d)
        d.close()
        return n
    except Exception:
        return None


def font_names(path):
    doc = pymupdf.open(path)
    names = set()
    for i in range(doc.page_count):
        for f in doc.get_page_fonts(i):
            names.add(f[3])
    n = doc.page_count
    doc.close()
    return n, names


def safe_name(name):
    bad = '<>:"/\\|?*'
    out = "".join("_" if c in bad else c for c in name).strip()
    return out or "book.pdf"


def write_transcript(proj, dest, stem):
    """Export the vision transcription so the reader can compare it page by page."""
    src_dir = os.path.join(proj, "src")
    if not os.path.isdir(src_dir):
        src_dir = os.path.join(proj, "ocr")     # legacy folder name
    tag = os.path.basename(src_dir)
    if not os.path.isdir(src_dir):
        print("  (no src/ - transcript skipped)")
        return None
    files = sorted(f for f in os.listdir(src_dir) if re.match(r"p\d+\.txt$", f))
    if not files:
        print("  (%s/ empty - transcript skipped)" % tag)
        return None
    parts = []
    for name in files:
        num = int(re.findall(r"\d+", name)[0])
        with io.open(os.path.join(src_dir, name), encoding="utf-8") as f:
            body = f.read().strip("\n")
        parts.append("===== p.%d =====\n%s\n" % (num, body))
    path = os.path.join(dest, "%s.source.txt" % stem)
    io.open(path, "w", encoding="utf-8", newline="\n").write("\n".join(parts))
    print("  transcript: %s (%d page(s))" % (os.path.basename(path), len(files)))
    return path


def main(argv=None):
    _utf8_stdout()
    ap = argparse.ArgumentParser(
        prog="deliver.py",
        description="Verify (two engines + fonts) then atomically move a PDF into the deliver folder.")
    ap.add_argument("proj", nargs="?", default=".", help="project directory")
    ap.add_argument("--kind", choices=["book", "dual"], default="book")
    ap.add_argument("--name", default=None, help="final file name (default: project dir name + .pdf)")
    ap.add_argument("--dest", default=os.environ.get("DUAL_DELIVER_DIR", "deliver"),
                    help="destination folder (default: env DUAL_DELIVER_DIR or ./deliver)")
    ap.add_argument("--pdf", default=None, help="source PDF (default <proj>/out/{book,dual}.pdf)")
    ap.add_argument("--allow-fonts", default="", help="extra allowed font name substrings, comma separated")
    ap.add_argument("--dry-run", action="store_true", help="run all checks, do not copy")
    args = ap.parse_args(argv)

    proj = os.path.abspath(args.proj)
    src = args.pdf or os.path.join(proj, "out", KEEP[args.kind])
    if not os.path.exists(src):
        raise SystemExit("built PDF not found: %s" % src)
    if os.path.getsize(src) < 1024:
        raise SystemExit("built PDF is suspiciously small (%d bytes)" % os.path.getsize(src))

    dest = os.path.abspath(args.dest)
    os.makedirs(dest, exist_ok=True)
    stem = os.path.splitext(safe_name(args.name or os.path.basename(proj) + ".pdf"))[0]
    final = os.path.join(dest, stem + ".pdf")

    n_src, fonts = font_names(src)
    if n_src < 1:
        raise SystemExit("source PDF has no pages")
    bad = [f for f in fonts
           if not any(e in f for e in EXPECT[args.kind] + [x for x in args.allow_fonts.split(",") if x])]
    print("source    : %s" % src)
    print("pages     : %d | fonts: %s" % (n_src, ", ".join(sorted(fonts)) or "(none)"))
    if bad:
        raise SystemExit("unexpected font(s) embedded: %s\n"
                         "rerun mk_fonts_* and build again - a fallback font means missing glyphs"
                         % ", ".join(bad))
    if len(fonts) > MAX_FONTS[args.kind]:
        raise SystemExit("%d fonts embedded (expected at most %d): %s"
                         % (len(fonts), MAX_FONTS[args.kind], ", ".join(sorted(fonts))))

    tmp = os.path.join(dest, ".%s.tmp.pdf" % stem[:40])
    if not args.dry_run:
        shutil.copyfile(src, tmp)
        n_copy, fonts2 = font_names(tmp)
        if n_copy != n_src:
            os.remove(tmp)
            raise SystemExit("copy lost pages (%d -> %d)" % (n_src, n_copy))
        n2 = pdfium_pages(tmp)
        if n2 is not None and n2 != n_src:
            os.remove(tmp)
            raise SystemExit("PDFium sees %d pages, MuPDF %d" % (n2, n_src))
        if fonts2 != fonts:
            os.remove(tmp)
            raise SystemExit("font set changed during copy")
        try:
            os.replace(tmp, final)
        except OSError:
            alt = os.path.join(dest, "%s（修订）.pdf" % stem)
            os.replace(tmp, alt)
            print("!! destination locked, wrote revision instead: %s" % alt)
            final = alt
        print("delivered : %s (%.2f MB)" % (final, os.path.getsize(final) / 1048576.0))
    else:
        print("dry-run   : all gates passed, nothing copied")

    if args.kind == "dual":
        write_transcript(proj, dest, stem)
    print("DONE - report page count, layout and known issues to the user")
    return 0


if __name__ == "__main__":
    sys.exit(main())

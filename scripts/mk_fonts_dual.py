# -*- coding: utf-8 -*-
r"""Rebuild the three subset fonts used by the facing-page builder.

    python scripts/mk_fonts_dual.py "<proj>" --fonts-dir "<font-dir>"

Output (in <proj>/fonts/):
  HV.ttf       family "DualBody"     body text, target language (CJK, Cyrillic,
                                     Arabic - whatever the target needs)
  Head.ttf     family "DualHead"     bold display face for headings
  HeadReg.ttf  family "DualHeadReg"  regular display face (byline, page numbers)

Only the characters that actually occur are embedded, and every face is renamed
to a private family so a reader can never substitute it with a system font.
Rerun after ANY change under trans/, meta.json or the locale file: the footer
and note strings are baked into the subset, so a stale subset silently pulls a
fourth font into the PDF.
"""
import argparse
import glob
import io
import json
import logging
import os
import sys

from fontTools import subset
from fontTools.ttLib import TTFont, TTCollection

sys.dont_write_bytecode = True
HERE = os.path.dirname(os.path.abspath(__file__))
if HERE not in sys.path:
    sys.path.insert(0, HERE)
import lang  # noqa: E402

logging.getLogger("fontTools").setLevel(logging.ERROR)

ASCII_BASE = (
    "ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz"
    "0123456789.,;:!?'\"()[]<>/\\|&@#%*+-=_~^$` \t"
    "–—‘’“”…•·«»¡¿"
)
CJK_BASE = (
    "０１２３４５６７８９—…、。，；：？！“”‘’（）《》【】·～"
    "第页原书译文说明目录前言序附录索引致谢"
)
# target-language labels the builder itself can draw
OUTPUTS = [
    ("body", "HV.ttf", "DualBody", "Regular"),
    ("head", "Head.ttf", "DualHead", "Bold"),
    ("headr", "HeadReg.ttf", "DualHeadReg", "Regular"),
]


def _utf8_stdout():
    for stream in (sys.stdout, sys.stderr):
        try:
            stream.reconfigure(encoding="utf-8", errors="replace")
        except Exception:
            pass


def fonts_dir_from(args):
    for cand in (args.fonts_dir, os.environ.get("DUAL_FONTS_DIR"), lang.default_fonts_dir()):
        if cand and os.path.isdir(cand):
            return cand
    raise SystemExit("font directory not found; pass --fonts-dir <dir>")


def collect_text(proj, meta):
    """Everything the builder may draw: translations, titles, locale strings."""
    prof = lang.profile(meta.get("target_lang") or "en")
    chunks = [ASCII_BASE, " ".join(prof["ui"].values())]
    if prof["family"] == "cjk":
        chunks.append(CJK_BASE)     # only CJK targets need the CJK punctuation set
    for key in ("title", "title_original", "author", "subtitle", "note", "series"):
        if isinstance(meta.get(key), str):
            chunks.append(meta[key])
    for path in sorted(glob.glob(os.path.join(proj, "trans", "p*.txt"))):
        with io.open(path, encoding="utf-8", errors="replace") as fh:
            chunks.append(fh.read())
    for path in sorted(glob.glob(os.path.join(proj, "trans", "*", "p*.txt"))):
        with io.open(path, encoding="utf-8", errors="replace") as fh:
            chunks.append(fh.read())
    return "".join(chunks)


def load_source(path, face=0):
    if path.lower().endswith((".ttc", ".otc")):
        return TTCollection(path, lazy=False).fonts[face]
    return TTFont(path, lazy=False)


def rename(font, family, subfamily):
    full = family if subfamily in ("Regular", "") else "%s %s" % (family, subfamily)
    ps = full.replace(" ", "")
    values = {1: family, 2: subfamily, 3: "%s;%s;1.0" % (ps, family), 4: full,
              6: ps, 16: family, 17: subfamily, 21: family, 22: subfamily, 25: ps}
    for rec in list(font["name"].names):
        if rec.nameID in values and rec.platformID in (1, 3):
            try:
                rec.string = values[rec.nameID]
            except Exception:
                rec.string = values[rec.nameID].encode("utf-16-be")


def subset_font(src_path, out_path, text, family, subfamily, face=0, kind="cjk"):
    font = load_source(src_path, face)
    cmap = font.getBestCmap() or {}
    chars, missing, seen = [], set(), set()
    for ch in text:
        if ch in seen:
            continue
        seen.add(ch)
        o = ord(ch)
        if o == 0xFFFD or o < 0x20:
            continue
        if ch.isspace():
            if o in cmap:
                chars.append(ch)      # a subset without space makes TextWriter
            continue                  # fall back to a system face on every gap
        if kind == "latin" and o >= 0x2E80:
            continue                  # CJK in a latin face is expected, not a fault
        if o in cmap:
            chars.append(ch)
        else:
            missing.add(ch)
    if not chars:
        raise SystemExit("nothing to subset for %s" % src_path)
    opts = subset.Options()
    opts.name_IDs = ["*"]
    opts.name_legacy = True
    opts.name_languages = ["*"]
    opts.notdef_outline = True
    opts.recalc_bounds = True
    opts.drop_tables += ["DSIG"]
    opts.hinting = False
    sub = subset.Subsetter(opts)
    sub.populate(text="".join(chars))
    sub.subset(font)
    rename(font, family, subfamily)
    font.save(out_path)
    font.close()
    return len(chars), sorted(missing)


def main(argv=None):
    _utf8_stdout()
    ap = argparse.ArgumentParser(
        prog="mk_fonts_dual.py",
        description="Subset + rename the three fonts used by build_dual.py.")
    ap.add_argument("proj", nargs="?", default=".", help="project dir")
    ap.add_argument("--fonts-dir", default=None,
                    help="source fonts dir (default: env DUAL_FONTS_DIR, else the OS font dir)")
    ap.add_argument("--out-dir", default=None, help="output dir (default <proj>/fonts)")
    ap.add_argument("--body-font", default=None,
                    help="explicit body font file (overrides meta.json fonts.body)")
    args = ap.parse_args(argv)

    proj = os.path.abspath(args.proj)
    if not os.path.isdir(os.path.join(proj, "trans")):
        raise SystemExit("no trans/ in %s" % proj)
    meta_path = os.path.join(proj, "meta.json")
    meta = {}
    if os.path.exists(meta_path):
        with io.open(meta_path, encoding="utf-8-sig") as fh:
            meta = json.load(fh)
    fdir = fonts_dir_from(args)
    target = meta.get("target_lang") or "en"
    fam = lang.family_of(target)
    meta_fonts = dict(meta.get("fonts") or {})
    if args.body_font:
        meta_fonts["body"] = args.body_font
    files = lang.font_paths(target, fdir, meta_fonts)
    missing = [k for k, v in files.items() if not v]
    if missing:
        raise SystemExit("no %s font for target '%s'.\n%s\nexample meta fonts: "
                         '{"body": "msyh.ttc", "head": "timesbd.ttf", "head_reg": "times.ttf"}'
                         % (", ".join(missing), target, lang.FONT_HINT))

    out_dir = args.out_dir or os.path.join(proj, "fonts")
    os.makedirs(out_dir, exist_ok=True)
    text = collect_text(proj, meta)
    print("project : %s" % proj)
    print("target  : %s (%s typography)" % (target, fam))
    print("sources : %s" % fdir)
    print("text    : %d distinct characters" % len(set(text)))

    problems, total = [], 0.0
    for key, out_name, family, sub in OUTPUTS:
        src = files["body" if key == "body" else ("head_reg" if key == "headr" else "head")]
        src = os.path.abspath(src)
        out = os.path.join(out_dir, out_name)
        # display faces are latin-only by design; the builder draws CJK headings
        # with the body face instead (see build_dual.heading_line)
        kind = "cjk" if key == "body" else "latin"
        glyphs, miss = subset_font(src, out, text, family, sub, 0, kind)
        kb = os.path.getsize(out) / 1024.0
        total += kb
        print("%-6s %-16s %5d glyphs %8.1f KB -> %s  (%s)"
              % (key, family, glyphs, kb, out_name, os.path.basename(src)))
        if miss:
            problems.append("%s missing %d char(s): %s"
                            % (os.path.basename(src), len(miss),
                               "".join(x for x in miss if x.strip())[:40]))
    print("\nthree fonts ready, %.1f KB -> %s" % (total, out_dir))
    for p in problems:
        print("WARN " + p)
    return 0


if __name__ == "__main__":
    sys.exit(main())

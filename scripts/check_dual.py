# -*- coding: utf-8 -*-
r"""Check the facing-edition project page by page (src/ vs trans/).

The source folder is `src/`: the transcription of the scanned page, produced by
a vision model reading pages/pNNNN.jpg - not by an OCR engine. Older projects
kept the same files in `ocr/`, which is still accepted.

    python scripts/check_dual.py "<proj>"                # all pages
    python scripts/check_dual.py "<proj>" --pages 1-30
    python scripts/check_dual.py "<proj>" --strict

Rules enforced:
  * every pages/pNNNN.jpg has both src/pNNNN.txt and trans/pNNNN.txt
  * identical number of non-empty lines (the build pairs them 1:1)
  * identical marker structure: a `##`/`#`/`[FIG]`/`[NOTE]` line in src must be
    the same marker at the same index in trans
  * no ASCII double quotes in the translation; “ ” balanced
  * a translation line that is still almost entirely in the SOURCE script while
    the target script is missing = probably untranslated
  * optional per-page length band: meta.json -> "ratio": [lo, hi], e.g. [0.35, 0.75]
    for English -> Chinese; skipped when absent

Exit 1 when a page fails, so a translator can loop with it every 5-10 pages.
Report -> <proj>/_check_dual.txt.
"""
import argparse
import io
import json
import os
import re
import sys

sys.dont_write_bytecode = True
HERE = os.path.dirname(os.path.abspath(__file__))
if HERE not in sys.path:
    sys.path.insert(0, HERE)
import lang  # noqa: E402

MARK_RE = re.compile(r"^(\s*)(#{1,3}|\[FIG\]|\[NOTE\]|\[FACSIMILE\]|\[\?\])\s*")
# Characters that are not in the subset fonts and force a system fallback
# (see references/pitfalls.md): fractions, superscripts, bullets, card suits,
# latin ligatures. Half-width quotes are allowed only as “ ” ’.
EXOTIC = set("\u00bd\u00bc\u00be\u00b2\u00b3\u00b9\u2022"
             "\u2660\u2661\u2662\u2663\u2664\u2665\u2666\u2667"
             "\ufb00\ufb01\ufb02\ufb03\ufb04\ufb05\ufb06")


def load_meta(proj):
    path = os.path.join(proj, "meta.json")
    if os.path.exists(path):
        try:
            with io.open(path, encoding="utf-8-sig") as fh:
                return json.load(fh)
        except Exception:
            pass
    return {}


def script_finder(script_names):
    """Regex matching any character of the given scripts."""
    parts = [lang.SCRIPT_PATTERNS[s] for s in script_names if s in lang.SCRIPT_PATTERNS]
    if not parts:
        return None
    return re.compile("[%s]" % "".join(parts))


def count_script(text, finder):
    return len(finder.findall(text or "")) if finder else 0



def src_dir(proj):
    """`src/` is the transcription folder; `ocr/` is the legacy name."""
    new = os.path.join(proj, "src")
    if os.path.isdir(new):
        return new
    return os.path.join(proj, "ocr")


def src_label(proj):
    return "src" if os.path.basename(src_dir(proj)) == "src" else "ocr"


def _utf8_stdout():
    for stream in (sys.stdout, sys.stderr):
        try:
            stream.reconfigure(encoding="utf-8", errors="replace")
        except Exception:
            pass


def marker(line):
    m = MARK_RE.match(line)
    return m.group(2) if m else ""


def read_lines(path):
    with io.open(path, encoding="utf-8", errors="replace") as f:
        raw = f.read()
    bom = raw.startswith("\ufeff")
    lines = [ln.rstrip("\r") for ln in raw.lstrip("\ufeff").split("\n")]
    return lines, bom


def nonempty(lines):
    return [ln for ln in lines if ln.strip()]


def parse_pages(spec, valid):
    if not spec:
        return sorted(valid)
    keep = set()
    for part in spec.split(","):
        part = part.strip()
        if not part:
            continue
        if "-" in part:
            a, b = part.split("-", 1)
            keep |= {p for p in valid if int(a) <= p <= int(b)}
        else:
            keep.add(int(part))
    return sorted(keep)


def check_page(proj, num, strict, target_finder=None, source_finder=None,
               ratio_band=None, same_script=False):
    fails, warns = [], []
    img = os.path.join(proj, "pages", "p%04d.jpg" % num)
    sd = src_label(proj)
    src_p = os.path.join(src_dir(proj), "p%04d.txt" % num)
    tr_p = os.path.join(proj, "trans", "p%04d.txt" % num)
    if not os.path.exists(img):
        warns.append("pages/p%04d.jpg missing" % num)
    if not os.path.exists(src_p):
        fails.append("%s/p%04d.txt missing" % (sd, num))
        return fails, warns
    if not os.path.exists(tr_p):
        fails.append("trans/p%04d.txt missing" % num)
        return fails, warns

    ocr_lines, ocr_bom = read_lines(src_p)
    tr_lines, tr_bom = read_lines(tr_p)
    if tr_bom:
        fails.append("trans/p%04d.txt starts with BOM" % num)
    o, t = nonempty(ocr_lines), nonempty(tr_lines)
    if len(o) != len(t):
        fails.append("line count %d (%s) vs %d (trans)" % (len(o), sd, len(t)))
        n = min(len(o), len(t))
    else:
        n = len(o)

    for i in range(n):
        mo, mt = marker(o[i]), marker(t[i])
        if mo != mt:
            fails.append("line %d marker %r in %s, %r in trans"
                         % (i + 1, mo or "(text)", sd, mt or "(text)"))
            continue
        if mo in ("##", "#"):
            continue
        body = t[i][len(mt):].strip() if mt else t[i].strip()
        if mt in ("[NOTE]", "[FACSIMILE]", "[?]"):
            # the source side must stay in the source language; this is only
            # meaningful when the two languages use different scripts
            if (mt == "[NOTE]" and not same_script and target_finder
                    and count_script(o[i], target_finder) >= 4):
                fails.append("line %d [NOTE] on the source side is in the target "
                             "language (write it in the source language)" % (i + 1))
            continue
        if "\"" in body:
            fails.append("line %d has ASCII double quote" % (i + 1))
        if "'" in o[i]:
            warns.append("line %d source has ASCII apostrophe" % (i + 1))
        bad_chars = sorted({ch for ch in body if ch in EXOTIC})
        if bad_chars:
            fails.append("line %d exotic character(s) %s - these pull in a fallback font"
                         % (i + 1, "".join(bad_chars)))
        if body.count("“") != body.count("”"):
            warns.append("line %d unbalanced “ ”" % (i + 1))
        if target_finder and source_finder:
            tgt = count_script(body, target_finder)
            src = count_script(o[i], source_finder)
            # a long source line whose "translation" has almost no target-script
            # characters is still the original text
            if src > 120 and tgt < max(6, src * 0.10) and mo != "[FIG]":
                warns.append("line %d may be untranslated (target chars=%d, source chars=%d)"
                             % (i + 1, tgt, src))

    o_text = "\n".join(x for x in o if not marker(x))
    t_text = "\n".join(x for x in t if not marker(x))
    if ratio_band and target_finder and source_finder:
        oc = count_script(o_text, source_finder)
        tc = count_script(t_text, target_finder)
        if oc >= 200 and tc:
            ratio = tc / float(oc)
            lo, hi = ratio_band
            if ratio < lo:
                fails.append("length ratio %.2f < %.2f - translation looks incomplete "
                             "(%d target vs %d source chars)" % (ratio, lo, tc, oc))
            elif ratio > hi:
                warns.append("length ratio %.2f > %.2f - check for added text"
                             % (ratio, hi))
    src_nums = sorted(re.findall(r"\d+(?:\.\d+)?", o_text))
    tr_nums = sorted(re.findall(r"\d+(?:\.\d+)?", t_text))
    if src_nums != tr_nums and "[NOTE]" not in o_text:
        warns.append("number tokens differ src=%s trans=%s" % (src_nums[:8], tr_nums[:8]))
    if "[?]" in o_text and "[?]" not in t_text:
        warns.append("%s has [?] but trans dropped the marker" % sd)

    if strict:
        fails += ["(warn) " + w for w in warns]
    return fails, warns


def main(argv=None):
    _utf8_stdout()
    ap = argparse.ArgumentParser(
        prog="check_dual.py",
        description="Compare src/ (vision transcription) and trans/ page by page.")
    ap.add_argument("proj", nargs="?", default=".", help="facing-edition project dir")
    ap.add_argument("--pages", default="", help="page filter, e.g. 1-40,60")
    ap.add_argument("--strict", action="store_true", help="warnings become failures")
    ap.add_argument("--quiet", action="store_true", help="print only the summary")
    args = ap.parse_args(argv)

    proj = os.path.abspath(args.proj)
    sd = src_label(proj)
    for sub in ("pages", sd, "trans"):
        if not os.path.isdir(os.path.join(proj, sub)):
            raise SystemExit("missing %s/ in %s" % (sub, proj))
    meta = load_meta(proj)
    source_lang = lang.norm_lang(meta.get("source_lang")) or ""
    target_lang = lang.norm_lang(meta.get("target_lang")) or ""
    target_finder = script_finder(lang.scripts_of(target_lang)) if target_lang else None
    source_finder = script_finder(lang.scripts_of(source_lang)) if source_lang else None
    same_script = bool(target_lang and source_lang
                       and set(lang.scripts_of(source_lang)) == set(lang.scripts_of(target_lang)))
    if same_script:
        # both sides share an alphabet: script counting cannot tell them apart,
        # so only the length/ratio gates stay meaningful
        source_finder = target_finder
    band = meta.get("ratio")
    if band is None and target_lang in ("zh", "ja", "ko"):
        band = [0.22, 0.80]  # default completeness band for CJK targets
    ratio_band = None
    if isinstance(band, (list, tuple)) and len(band) == 2:
        try:
            ratio_band = (float(band[0]), float(band[1]))
        except (TypeError, ValueError):
            ratio_band = None
    pages_dir = os.path.join(proj, "pages")
    if not os.path.isdir(pages_dir) and os.path.isdir(os.path.join(proj, "..", "pages")):
        pages_dir = os.path.join(proj, "..", "pages")  # unit dir shares book-level pages/
    valid = set()
    for name in os.listdir(pages_dir) if os.path.isdir(pages_dir) else []:
        m = re.match(r"p(\d+)\.jpg$", name)
        if m:
            valid.add(int(m.group(1)))
    if not valid:
        raise SystemExit("no pages/pNNNN.jpg - run prep_dual.py first")
    sel = parse_pages(args.pages, valid)
    print("project : %s" % proj)
    if target_lang:
        print("languages: %s -> %s" % (source_lang or "auto", target_lang))
    print("pages   : %d image(s), checking %d" % (len(valid), len(sel)))

    report, total_fail, total_warn = ["project: %s" % proj], 0, 0
    for num in sel:
        fails, warns = check_page(proj, num, args.strict, target_finder,
                                  source_finder, ratio_band, same_script)
        total_fail += len(fails)
        total_warn += len(warns)
        if fails or not args.quiet:
            print("p%04d %s %s" % (num, "FAIL" if fails else "OK  ",
                                   fails[0] if fails else ""))
        for f in fails:
            report.append("p%04d FAIL %s" % (num, f))
        for w in warns:
            report.append("p%04d warn %s" % (num, w))

    missing_ocr = sorted(p for p in valid
                         if not os.path.exists(os.path.join(src_dir(proj), "p%04d.txt" % p)))
    if missing_ocr:
        print("pages without transcription: %d (e.g. %s)"
              % (len(missing_ocr), ", ".join("p%04d" % p for p in missing_ocr[:8])))
        report.append("no %s for: %s"
                      % (sd, " ".join("p%04d" % p for p in missing_ocr)))

    out = os.path.join(proj, "_check_dual.txt")
    io.open(out, "w", encoding="utf-8").write("\n".join(report) + "\n")
    print("\n%d page(s): %d failure(s), %d warning(s)" % (len(sel), total_fail, total_warn))
    print("report -> %s" % out)
    if total_fail:
        print("FIX these before mk_fonts_dual.py / build_dual.py")
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())

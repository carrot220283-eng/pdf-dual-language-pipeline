# -*- coding: utf-8 -*-
r"""Build the facing edition: translation on the left, the original page on the right.

    python scripts/build_dual.py "<proj>"           # -> <proj>/out/dual.pdf
    python scripts/build_dual.py "<proj>" --open

Inputs:
  meta.json        panel_w / panel_h (original page size in pt), page_dpi,
                   source_lang, target_lang, title (in the target language),
                   title_original, author, subtitle, note, printed_offset,
                   pgnum_file, columns, fonts
  pages/pNNNN.jpg  original page images (from prep_dual.py / extract_pages.py)
  trans/pNNNN.txt  translation, same line structure as src/pNNNN.txt
  fonts/           HV.ttf, Head.ttf, HeadReg.ttf (from mk_fonts_dual.py)

Typography comes from scripts/lang.py: CJK targets get 2em indent and 1.72 line
height, latin targets 1.2em and 1.45, right-to-left or other scripts a plain
left-aligned block. UI strings come from assets/locales/<target>.json.

Rules:
  * one canvas = one original page; if the translation does not fit, the next
    canvas repeats the SAME original page and is labelled "continued 2"
  * a chapter heading starts a new canvas (also repeating the original page)
  * the original page is never cropped, sliced or covered by text
  * footer: locale string, e.g. "Original page 12 · Translation"
"""
import argparse
import io
import json
import os
import re
import sys

import pymupdf

sys.dont_write_bytecode = True
HERE = os.path.dirname(os.path.abspath(__file__))
if HERE not in sys.path:
    sys.path.insert(0, HERE)
import lang  # noqa: E402

FS0 = 11.5
CHAP_FS0 = 15.0
SECT_FS0 = 12.5
FOOT_FS = 8.0
JUSTIFY_SPACE_CAP = 1.6      # a widened space may not exceed 1.6x its natural width

# English fallback; the real string comes from the target locale in meta.json.
NOTE_DEFAULT = lang.ui_strings("en")["note"]


def _utf8_stdout():
    for stream in (sys.stdout, sys.stderr):
        try:
            stream.reconfigure(encoding="utf-8", errors="replace")
        except Exception:
            pass


CJK_RE = re.compile(r"[\u2e80-\u9fff\uf900-\ufaff\uff00-\uffef\u3000-\u303f"
                    r"\u2010-\u201f\u2026\u00b7]")
NO_START = "，。、；：？！）】》”’…—·%,.;:?!)]}"
NO_END = "（【《“‘([{"


def note_text(meta):
    """Note-page copy: meta.note / meta.note_text wins, then the target locale."""
    prof = lang.profile(meta.get("target_lang") or "en")
    return meta.get("note") or meta.get("note_text") or prof["ui"].get("note") or NOTE_DEFAULT


def atoms_of(text):
    out, buf = [], ""
    for ch in text:
        if CJK_RE.match(ch):
            if buf:
                out.append(buf)
                buf = ""
            out.append(ch)
        elif ch == " ":
            if buf:
                out.append(buf)
                buf = ""
            out.append(" ")
        else:
            buf += ch
    if buf:
        out.append(buf)
    return out


def wrap_atoms(atoms, ws, width, first_indent):
    lines, cur, curw = [], [], 0.0
    avail = width - first_indent
    for a, w in zip(atoms, ws):
        if cur and curw + w > avail + 0.01:
            lines.append((list(cur), curw))
            cur, curw, avail = [], 0.0, width
        cur.append((a, w))
        curw += w
    if cur:
        lines.append((list(cur), curw))
    for i in range(len(lines) - 1):
        line, used = lines[i]
        nxt, nused = lines[i + 1]
        if line and line[-1][0][-1] in NO_END:
            moved = line.pop()
            nxt.insert(0, moved)
            used -= moved[1]
            nused += moved[1]
        while nxt and nxt[0][0] and nxt[0][0][0] in NO_START and line:
            moved = nxt.pop(0)
            line.append(moved)
            used += moved[1]
            nused -= moved[1]
        lines[i] = (line, used)
        lines[i + 1] = (nxt, nused)
    return lines


def plain_lines(text, font, fs, width):
    """Wrap a standalone line block (titles, notes) with CJK 禁则 repair."""
    atoms = atoms_of(text)
    ws = [font.text_length(a, fontsize=fs) for a in atoms]
    lines = wrap_atoms(atoms, ws, width, 0.0)
    out = []
    for line, used in lines:
        s = "".join(x for x, _ in line).strip()
        if s:
            out.append((s, sum(w for a, w in line if a.strip())))
    return out


def parse_trans(path):
    blocks = []
    with io.open(path, encoding="utf-8") as f:
        for ln in f:
            s = ln.rstrip("\r\n")
            if not s.strip():
                continue
            if s.startswith("##"):
                blocks.append(("chapter", s[2:].strip()))
            elif s.startswith("#") and not s.startswith("#!"):
                blocks.append(("section", s[1:].strip()))
            elif s.startswith("[NOTE]"):
                blocks.append(("note", s[6:].strip()))
            elif s.startswith("[FACSIMILE]"):
                blocks.append(("facsimile", s[11:].strip()))
            elif s.startswith("[FIG]"):
                blocks.append(("fig", s[5:].strip()))
            elif s.startswith("[?]"):
                blocks.append(("body", s[3:].strip()))
            else:
                blocks.append(("body", s.strip()))
    return blocks


def _load_pgnum(proj, meta):
    """`pgnum.tsv` maps PDF page -> printed page (two integer columns).

    A scan often carries its own numbering (front matter unnumbered, or the
    printed page laps the PDF index); a single global offset is a lie for those
    books, so the table wins when present and the offset is only the fallback.
    """
    name = meta.get("pgnum_file") or "pgnum.tsv"
    path = os.path.join(proj, name)
    table = {}
    if not os.path.exists(path):
        return table
    for line in io.open(path, encoding="utf-8"):
        parts = line.replace("\t", " ").split()
        if len(parts) >= 2 and parts[0].lstrip("-").isdigit() and parts[1].lstrip("-").isdigit():
            table[int(parts[0])] = int(parts[1])
    return table


class Dual(object):
    def __init__(self, proj, meta, dry=False):
        self.proj = proj
        self.meta = meta
        self.fdir = os.path.join(proj, "fonts")
        self.doc = pymupdf.open()
        self.pw = float(meta.get("panel_w") or 612.0)
        self.ph = float(meta.get("panel_h") or 792.0)
        self.W = self.pw * 2.0
        self.H = self.ph
        scale = max(0.8, min(1.15, self.pw / 612.0))
        # typography + UI strings for the target language (scripts/lang.py)
        self.lang = lang.profile(meta.get("target_lang") or "en")
        self.ui = self.lang["ui"]
        self.target_re = re.compile(
            "[%s]" % "".join(lang.SCRIPT_PATTERNS[s] for s in self.lang["scripts"]
                             if s in lang.SCRIPT_PATTERNS) or r"(?!)")
        self.FS = FS0 * scale
        self.CHAP_FS = CHAP_FS0 * scale
        self.SECT_FS = SECT_FS0 * scale
        self.LH = self.FS * float(self.lang.get("line_height") or 1.72)
        self.indent = self.FS * float(self.lang.get("indent_em") or 0.0)
        self.justify = bool(self.lang.get("justify", True))
        self.M = max(34.0, min(64.0, self.pw * 0.075))
        self.CW = self.pw - 2 * self.M
        # the number printed on the original page may differ from the PDF index
        self.printed_offset = int(meta.get("printed_offset") or 0)
        self.pgnum = _load_pgnum(proj, meta)
        # some scanned books are set in two columns; the panel follows the page
        self.cols = max(1, min(2, int(meta.get("columns") or 1)))
        self.gutter = self.FS * 1.8 if self.cols == 2 else 0.0
        self.col_w = (self.CW - self.gutter) / self.cols
        self.col = 0
        self.f_body = pymupdf.Font(fontfile=os.path.join(self.fdir, "HV.ttf"))
        self.f_head = pymupdf.Font(fontfile=os.path.join(self.fdir, "Head.ttf"))
        self.f_headr = pymupdf.Font(fontfile=os.path.join(self.fdir, "HeadReg.ttf"))
        self.space_w = self.f_body.text_length(" ", fontsize=self.FS)
        self.page = None
        self.tw = None
        self.y = self.M
        self.page_no = 0
        self.cur_src = 0
        self.part = 0
        self.headings = []
        self.blank = 0

    def body_face_for(self, text):
        """Pick the face for a heading: latin targets keep the display face.

        The display faces only carry Latin glyphs, so a heading in a CJK /
        Arabic / Devanagari target has to be drawn with the body face. When the
        target itself is Latin, the display face is the right one even though
        the text matches target_re.
        """
        if self.lang.get("family") == "latin":
            return self.f_head
        if self.target_re and self.target_re.search(text or ""):
            return self.f_body
        return self.f_head

    # -- canvas
    def x0(self):
        """Left edge of the current text column."""
        return self.M + self.col * (self.col_w + self.gutter)

    def flush(self):
        if self.tw is not None and self.page is not None:
            self.tw.write_text(self.page)
            self.tw = None

    def new_canvas(self, src_num, part=1):
        self.flush()
        self.page = self.doc.new_page(width=self.W, height=self.H)
        self.page_no += 1
        self.tw = pymupdf.TextWriter(pymupdf.Rect(0, 0, self.pw, self.H))
        self.cur_src = src_num
        self.part = part
        self.col = 0
        self.y = self.M
        self.page.draw_line((self.pw, 0), (self.pw, self.H), color=(0.78, 0.78, 0.78), width=0.8)
        img = os.path.join(self.proj, "pages", "p%04d.jpg" % src_num)
        if os.path.exists(img):
            inset = 12.0
            box = pymupdf.Rect(self.pw + inset, inset, self.W - inset, self.H - inset - 16)
            self.page.insert_image(box, filename=img, keep_proportion=True)
        else:
            self.blank += 1
            self.tw.append((self.pw + 40, self.H / 2), "missing page image p%04d" % src_num,
                           font=self.f_headr, fontsize=9)
        foot = self.ui.get("footer", "Original page {page} · Translation").format(
            page=self.plabel(src_num))
        if part > 1:
            foot += " " + self.ui.get("footer_part", "· continued {part}").format(part=part)
        w = self.f_body.text_length(foot, fontsize=FOOT_FS)
        self.page.insert_text(((self.pw - w) / 2.0, self.H - 22), foot,
                              fontname="fb", fontfile=os.path.join(self.fdir, "HV.ttf"),
                              fontsize=FOOT_FS, color=(0.35, 0.35, 0.35))

    def plabel(self, src_num):
        """Printed page number: pgnum.tsv wins, else PDF page + printed_offset."""
        return self.pgnum.get(src_num, src_num + self.printed_offset)

    def new_page(self):
        """Start a fresh canvas page (same source page, part+1)."""
        self.new_canvas(self.cur_src or 1, self.part + 1)

    def overflow(self):
        """Next text column, or the next canvas page when the columns are full."""
        if self.col + 1 < self.cols:
            self.col += 1
            self.y = self.M
            return
        self.new_page()

    def ensure(self, h):
        if self.page is None:
            self.new_canvas(self.cur_src or 1, 1)
        if self.y + h > self.H - self.M - 10:
            self.overflow()
            return True
        return False

    # -- blocks
    def body(self, text):
        if not text:
            return
        atoms = atoms_of(text)
        if not atoms:
            return
        if self.page is None:
            self.new_canvas(self.cur_src or 1, 1)
        ws = [self.f_body.text_length(a, fontsize=self.FS) for a in atoms]
        lines = wrap_atoms(atoms, ws, self.col_w, self.indent)
        for i, (line, used) in enumerate(lines):
            if self.y + self.LH > self.H - self.M - 8:
                self.overflow()
            lw = [w for _, w in line]
            last = (i == len(lines) - 1)
            extras = [0.0] * max(0, len(line) - 1)
            if not last:
                slack = self.col_w - sum(lw)
                if slack > 0 and len(line) > 1:
                    caps = [self.space_w * 1.2 if w <= self.space_w * 1.05 else self.FS * 0.4
                            for w in lw[:len(lw) - 1]]
                    rem = slack
                    for _ in range(40):
                        live = [j for j in range(len(caps)) if extras[j] < caps[j] - 0.01]
                        if rem <= 0.02 or not live:
                            break
                        share = rem / len(live)
                        for j in live:
                            give = min(caps[j] - extras[j], share)
                            extras[j] += give
                            rem -= give
                            if rem <= 0.02:
                                break
            x = self.x0() + (self.indent if (i == 0) else 0.0)
            base = self.y + self.FS * 1.05
            for j, (a, w) in enumerate(line):
                if a.strip():
                    self.tw.append(pymupdf.Point(x, base), a, font=self.f_body, fontsize=self.FS)
                x += w
                if j < len(extras):
                    x += extras[j]
            self.y += self.LH

    def heading_line(self, x, baseline, text, face, size):
        """Draw one heading line with weight.

        The bold display face only covers Latin, so a CJK/Arabic heading drawn
        with the body face looks like body text. Fill+stroke gives it weight
        without drawing the string twice (which would duplicate it on copy).
        """
        if face is self.f_body:
            self.page.insert_text((x, baseline), text, fontname="fb",
                                  fontfile=os.path.join(self.fdir, "HV.ttf"),
                                  fontsize=size, render_mode=2,
                                  border_width=max(0.03, size * 0.003))
        else:
            self.tw.append(pymupdf.Point(x, baseline), text, font=face, fontsize=size)

    def chapter(self, text):
        if self.page is not None and (self.col or self.y > self.M + 30):
            self.new_page()
        if self.page is None:
            self.new_canvas(self.cur_src or 1, 1)
        self.y += 14
        hf = self.body_face_for(text)
        for ln, w in plain_lines(text, hf, self.CHAP_FS, self.CW):
            if self.y + self.CHAP_FS * 1.5 > self.H - self.M:
                self.overflow()
            self.heading_line(self.M, self.y + self.CHAP_FS, ln, hf, self.CHAP_FS)
            self.y += self.CHAP_FS * 1.3
        self.y += 4
        self.page.draw_line((self.M, self.y), (self.pw - self.M, self.y),
                            color=(0, 0, 0), width=0.7)
        self.y += 16
        self.headings.append((1, text, self.page_no))

    def section(self, text):
        if self.page is None:
            self.new_canvas(self.cur_src or 1, 1)
        if self.y + self.SECT_FS * 3 > self.H - self.M:
            self.overflow()
        self.y += 10
        sf = self.body_face_for(text)
        for ln, w in plain_lines(text, sf, self.SECT_FS, self.col_w):
            if self.y + self.SECT_FS * 1.6 > self.H - self.M:
                self.overflow()
            self.heading_line(self.x0(), self.y + self.SECT_FS, ln, sf, self.SECT_FS)
            self.y += self.SECT_FS * 1.4
        self.y += 6
        self.headings.append((2, text, self.page_no))

    def note(self, text):
        if not text:
            return
        size = self.FS * 0.92
        if self.page is None:
            self.new_canvas(self.cur_src or 1, 1)
        for ln, w in plain_lines(text, self.f_body, size, self.col_w):
            if self.y + size * 1.7 > self.H - self.M:
                self.overflow()
            self.tw.append(pymupdf.Point(self.x0(), self.y + size), ln,
                           font=self.f_body, fontsize=size)
            self.y += size * 1.6
        self.y += 4

    def fig(self, text):
        if not text:
            return
        size = self.FS * 0.9
        if self.page is None:
            self.new_canvas(self.cur_src or 1, 1)
        for ln, w in plain_lines(text, self.f_body, size, self.col_w):
            if self.y + size * 1.7 > self.H - self.M:
                self.overflow()
            self.tw.append(pymupdf.Point(self.x0(), self.y + size), ln,
                           font=self.f_body, fontsize=size)
            self.y += size * 1.6
        self.y += 6


def front_matter(book, meta):
    page = book.doc.new_page(width=book.W, height=book.H)
    book.page_no += 1
    title = meta.get("title") or meta.get("title_cn") or ""
    original = meta.get("title_original") or meta.get("title_en") or ""
    author = meta.get("author") or ""
    sub = meta.get("subtitle") or ""
    f_body = os.path.join(book.fdir, "HV.ttf")
    f_head = os.path.join(book.fdir, "Head.ttf")
    f_headr = os.path.join(book.fdir, "HeadReg.ttf")

    def face(text, latin_font, latin_path):
        """Target-script titles need the body face; a latin face renders them as tofu."""
        if book.lang.get("family") == "latin":
            return latin_font, latin_path
        if book.target_re and book.target_re.search(text or ""):
            return book.f_body, f_body
        return latin_font, latin_path

    y = book.H * 0.32
    tf, tp = face(title, book.f_head, f_head)
    for ln, w in plain_lines(title, tf, 28.0, book.W * 0.8):
        if tp == f_body:
            page.insert_text(((book.W - w) / 2.0, y), ln, fontname="fb", fontfile=tp,
                             fontsize=28.0, render_mode=2,
                             border_width=max(0.03, 28.0 * 0.003))
        else:
            page.insert_text(((book.W - w) / 2.0, y), ln, fontname="fh",
                             fontfile=tp, fontsize=28.0)
        y += 40
    if sub:
        y += 6
        sf, sp = face(sub, book.f_head, f_head)
        for ln, w in plain_lines(sub, sf, 15.0, book.W * 0.8):
            page.insert_text(((book.W - w) / 2.0, y), ln, fontname="fh",
                             fontfile=sp, fontsize=15.0)
            y += 22
    if original:
        y += 10
        of, op = face(original.title(), book.f_headr, f_headr)
        for ln, w in plain_lines(original, of, 12.0, book.W * 0.8):
            page.insert_text(((book.W - w) / 2.0, y), ln, fontname="fr",
                             fontfile=op, fontsize=12.0)
            y += 18
    if author:
        y += 60
        af, ap = face(author, book.f_headr, f_headr)
        for ln, w in plain_lines(author, af, 13.0, book.W * 0.8):
            page.insert_text(((book.W - w) / 2.0, y), ln, fontname="fr",
                             fontfile=ap, fontsize=13.0)
            y += 20

    note = note_text(meta)
    page2 = book.doc.new_page(width=book.W, height=book.H)
    book.page_no += 1
    y = book.H * 0.42
    # keep the note on the left panel so it reads as a page, not a banner
    for ln, w in plain_lines(note, book.f_body, book.FS, book.pw * 0.76):
        page2.insert_text((book.pw * 0.12, y), ln, fontname="fb", fontfile=f_body,
                          fontsize=book.FS)
        y += book.LH
    book.page = None
    book.tw = None


def main(argv=None):
    _utf8_stdout()
    ap = argparse.ArgumentParser(
        prog="build_dual.py",
        description="Build the left-translation / right-original facing edition.")
    ap.add_argument("proj", nargs="?", default=".", help="project dir")
    ap.add_argument("--out", default=None, help="output PDF (default <proj>/out/dual.pdf)")
    ap.add_argument("--open", action="store_true", help="open the PDF when done")
    ap.add_argument("--limit", type=int, default=0, help="only the first N source pages (debug)")
    args = ap.parse_args(argv)

    proj = os.path.abspath(args.proj)
    meta_path = os.path.join(proj, "meta.json")
    if not os.path.exists(meta_path):
        raise SystemExit("meta.json missing - run prep_dual.py first")
    with io.open(meta_path, encoding="utf-8") as f:
        meta = json.load(f)
    for need in ("HV.ttf", "Head.ttf", "HeadReg.ttf"):
        if not os.path.exists(os.path.join(proj, "fonts", need)):
            raise SystemExit("fonts/%s missing - run mk_fonts_dual.py first" % need)

    pages = sorted(int(m.group(1)) for m in
                   (re.match(r"p(\d+)\.jpg$", n) for n in os.listdir(os.path.join(proj, "pages")))
                   if m)
    if args.limit:
        pages = pages[:args.limit]
        print("LIMIT     : only %d page(s) - this is a debug build" % len(pages))
    if not pages:
        raise SystemExit("no page images; run prep_dual.py")
    print("project   : %s" % proj)
    print("pages     : %d source page(s)" % len(pages))
    print("canvas    : %.1f x %.1f pt (2 x panel %.1f x %.1f)"
          % (2 * float(meta.get("panel_w") or 612), float(meta.get("panel_h") or 792),
             float(meta.get("panel_w") or 612), float(meta.get("panel_h") or 792)))

    book = Dual(proj, meta)
    front_matter(book, meta)
    missing_trans = []
    for num in pages:
        tpath = os.path.join(proj, "trans", "p%04d.txt" % num)
        book.new_canvas(num, 1)
        if not os.path.exists(tpath):
            missing_trans.append(num)
            book.note("[NOTE] （本页尚无译文）")
            continue
        for kind, text in parse_trans(tpath):
            if kind == "chapter":
                book.chapter(text)
            elif kind == "section":
                book.section(text)
            elif kind == "note":
                book.note(text)
            elif kind == "facsimile":
                book.note(text or "[FACSIMILE]")
            elif kind == "fig":
                book.fig(text)
            else:
                book.body(text)
    book.flush()

    toc = [[lvl, title, pno] for lvl, title, pno in book.headings]
    if toc:
        book.doc.set_toc(toc)
    book.doc.set_metadata({
        "title": meta.get("title") or "",
        "author": meta.get("author") or "",
        "subject": meta.get("title_original") or "",
        "creator": "pdf-dual-language-pipeline/build_dual.py",
        "producer": "PyMuPDF",
    })
    out = args.out or os.path.join(proj, "out", "dual.pdf")
    os.makedirs(os.path.dirname(out) or ".", exist_ok=True)
    book.doc.save(out, garbage=3, deflate=True)
    book.doc.close()
    print("output    : %s" % out)
    print("pages     : %d canvas page(s) for %d source page(s)" % (book.page_no, len(pages)))
    print("size      : %.2f MB" % (os.path.getsize(out) / 1048576.0))
    if missing_trans:
        print("!! %d source page(s) without translation: %s"
              % (len(missing_trans), " ".join("p%04d" % p for p in missing_trans[:10])))
    if book.blank:
        print("!! %d canvas page(s) missed their original image" % book.blank)
    if args.open and hasattr(os, "startfile"):
        os.startfile(out)  # noqa: S606
    return 0 if not missing_trans else 2


if __name__ == "__main__":
    sys.exit(main())

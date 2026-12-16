# -*- coding: utf-8 -*-
r"""Collect per-unit src/trans into book-level folders, and report progress.

    python merge_units.py "<proj>" --status    # progress only, no writes
    python merge_units.py "<proj>"             # merge + verify + progress

Reads <proj>/units.json and <proj>/<UNIT>/{src,trans}/pNNNN.txt.
Writes <proj>/src/pNNNN.txt and <proj>/trans/pNNNN.txt (copy, never renumber).
Only when every page has both files may build_dual.py produce the final PDF.

Exit codes: 0 ready / 1 not ready (missing pages or problems) - so a lead can
gate the build on it.

Lessons baked in:
  * a dispatch wave can lose whole slices without leaving half-files (429 /
    interruption), so the on-disk count is the only truth - that is --status;
  * a page present in two units is a dispatch mistake, reported as a problem;
  * files outside the unit's page range are reported, never merged.
"""
import argparse
import io
import json
import os
import re
import shutil
import sys

sys.dont_write_bytecode = True
HERE = os.path.dirname(os.path.abspath(__file__))
if HERE not in sys.path:
    sys.path.insert(0, HERE)
import lang  # noqa: E402


def load_meta(proj):
    path = os.path.join(proj, "meta.json")
    if os.path.exists(path):
        try:
            return json.load(io.open(path, encoding="utf-8-sig"))
        except Exception:
            pass
    return {}


def script_finder(scripts):
    parts = [lang.SCRIPT_PATTERNS[s] for s in scripts if s in lang.SCRIPT_PATTERNS]
    return re.compile("[%s]" % "".join(parts)) if parts else None


def count_script(text, finder):
    return len(finder.findall(text or "")) if finder else 0


def _utf8_stdout():
    for stream in (sys.stdout, sys.stderr):
        try:
            stream.reconfigure(encoding="utf-8", errors="replace")
        except Exception:
            pass


def lines(path):
    return [l for l in io.open(path, encoding="utf-8").read().replace("\r\n", "\n").split("\n")
            if l.strip()]


def page_ok(src_p, tr_p, target_finder=None, source_finder=None):
    """Same shape as check_dual.py: line count, heading flags, quotes, language."""
    if not os.path.exists(src_p) or not os.path.exists(tr_p):
        return False, "missing"
    o, t = lines(src_p), lines(tr_p)
    if len(o) != len(t):
        return False, "lines %d/%d" % (len(o), len(t))
    for i, (a, b) in enumerate(zip(o, t), 1):
        if a.startswith("#") != b.startswith("#"):
            return False, "structure line %d" % i
        if '"' in b:
            return False, "ascii quote line %d" % i
        if (a.startswith("[NOTE]") and target_finder
                and count_script(a, target_finder) >= 4):
            return False, "[NOTE] source line %d is in the target language" % i
    if target_finder and source_finder:
        tgt = count_script("".join(t), target_finder)
        src = count_script("".join(o), source_finder)
        if src > 200 and tgt < max(50, src * 0.10):
            return False, "looks untranslated"
    return True, ""


def page_numbers(folder):
    out = []
    if not os.path.isdir(folder):
        return out
    for name in os.listdir(folder):
        m = re.match(r"p(\d+)\.txt$", name)
        if m:
            out.append(int(m.group(1)))
    return sorted(out)


def main(argv=None):
    _utf8_stdout()
    ap = argparse.ArgumentParser(
        prog="merge_units.py",
        description="Report unit progress and merge unit folders into book-level src/trans.")
    ap.add_argument("proj", help="project directory holding units.json")
    ap.add_argument("--status", action="store_true", help="progress only, never write")
    ap.add_argument("--src-dir", default="src", help="transcription folder name (default src)")
    args = ap.parse_args(argv)

    root = os.path.abspath(args.proj)
    cfg_path = os.path.join(root, "units.json")
    if not os.path.exists(cfg_path):
        raise SystemExit("missing units.json in %s (see assets/units_template.json)" % root)
    cfg = json.load(io.open(cfg_path, encoding="utf-8-sig"))
    total, units = int(cfg["total_pages"]), cfg["units"]
    meta = load_meta(root)
    target_finder = source_finder = None
    if meta:
        source_finder = script_finder(lang.scripts_of(meta.get("source_lang")))
        target_finder = script_finder(lang.scripts_of(meta.get("target_lang")))
        if source_finder is not None and source_finder is target_finder:
            source_finder = target_finder

    seen, rows, problems = {}, [], []
    for u in units:
        uid, lo, hi = u["id"], int(u["start"]), int(u["end"])
        udir = os.path.join(root, uid)
        s_nums = page_numbers(os.path.join(udir, args.src_dir))
        t_nums = page_numbers(os.path.join(udir, "trans"))
        for n in s_nums + t_nums:
            if n < lo or n > hi:
                problems.append("%s: out-of-range p%04d" % (uid, n))
            if n in seen and seen[n] != uid:
                problems.append("p%04d duplicated in %s and %s" % (n, seen[n], uid))
            seen[n] = uid
        bad = []
        for n in range(lo, hi + 1):
            ok, why = page_ok(os.path.join(udir, args.src_dir, "p%04d.txt" % n),
                              os.path.join(udir, "trans", "p%04d.txt" % n),
                              target_finder, source_finder)
            if not ok and (os.path.exists(os.path.join(udir, args.src_dir, "p%04d.txt" % n))
                           or os.path.exists(os.path.join(udir, "trans", "p%04d.txt" % n))):
                bad.append("p%04d:%s" % (n, why))
        n_pages = hi - lo + 1
        done = (len(s_nums) == len(t_nums) == n_pages and not bad)
        status = "done" if done else ("in_progress" if (s_nums or t_nums) else "pending")
        rows.append((u, n_pages, len(s_nums), len(t_nums), status, bad))
        problems.extend("%s/%s" % (uid, x) for x in bad[:5])

    done_pages = sum(n for _u, n, _s, _t, st, _b in rows if st == "done")
    partial = sum(min(s, t) for _u, _n, s, t, st, _b in rows if st != "done")
    print("book=%s  total=%d  units=%d  done_pages=%d (%.1f%%)  partial=%d"
          % (cfg.get("book"), total, len(units), done_pages,
             100.0 * done_pages / max(1, total), partial))
    print("%-6s %-14s %5s %6s %6s  %-11s %s"
          % ("UNIT", "RANGE", "PAGES", "SRC", "TRANS", "STATUS", "ISSUES"))
    for u, n, s, t, st, bad in rows:
        print("%-6s p%04d-p%04d %5d %6d %6d  %-11s %s"
              % (u["id"], int(u["start"]), int(u["end"]), n, s, t, st,
                 (", ".join(bad[:2]) + ("…" if len(bad) > 2 else "")) if bad else ""))
    if args.status:
        return 0 if done_pages == total and not problems else 1

    os.makedirs(os.path.join(root, args.src_dir), exist_ok=True)
    os.makedirs(os.path.join(root, "trans"), exist_ok=True)
    copied = 0
    for u in units:
        udir = os.path.join(root, u["id"])
        for sub in (args.src_dir, "trans"):
            src = os.path.join(udir, sub)
            if not os.path.isdir(src):
                continue
            for name in sorted(os.listdir(src)):
                if not re.match(r"p\d+\.txt$", name):
                    continue
                srcf = os.path.join(src, name)
                dst = os.path.join(root, sub, name)
                if os.path.exists(dst) and \
                        io.open(dst, encoding="utf-8").read() == io.open(srcf, encoding="utf-8").read():
                    continue
                shutil.copy2(srcf, dst)
                copied += 1
    print("merged: %d new/changed file(s) -> %s/{%s,trans}"
          % (copied, root, args.src_dir))

    missing = [n for n in range(1, total + 1)
               if not (os.path.exists(os.path.join(root, args.src_dir, "p%04d.txt" % n))
                       and os.path.exists(os.path.join(root, "trans", "p%04d.txt" % n)))]
    print("book-level coverage: %d/%d pages; missing %d %s"
          % (total - len(missing), total, len(missing), missing[:12]))
    if problems:
        print("PROBLEMS (%d):" % len(problems))
        for p in problems[:15]:
            print("  " + p)
    if missing or problems:
        print("NOT READY: fix missing pages / problems before build_dual.py.")
        return 1
    print("READY: mk_fonts_dual.py -> build_dual.py -> glyphchk.py -> qa.py -> deliver.py")
    return 0


if __name__ == "__main__":
    sys.exit(main())

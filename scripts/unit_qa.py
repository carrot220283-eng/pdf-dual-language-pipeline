# -*- coding: utf-8 -*-
r"""Unit-level QA: the checks a single translator can run before handing back.

    python unit_qa.py "<proj>"                 # all units
    python unit_qa.py "<proj>" R01 R02         # selected units
    python unit_qa.py "<proj>" --strict        # treat warnings as issues

Per unit it checks: page coverage, line/heading alignment, OCR-free source
(the source side must not contain Chinese), translation presence, ASCII quotes
and apostrophes, exotic Unicode that triggers font fallback, [NOTE] bilingual
form, and ellipsis symmetry across page breaks.

Exit 1 when a hard issue is found; report also lands in <proj>/_unit_qa.txt.
"""
import argparse
import glob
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

ALLOW = set("\u201c\u201d\u2019\u2018\u2014\u2026\u00b7\u2013\u00a9")
# characters known to force a fallback font (see references/pitfalls.md)
EXOTIC = set("\u00bd\u00bc\u00be\u00b2\u00b3\u00b9\u2022"
             "\u2660\u2661\u2662\u2663\u2664\u2665\u2666\u2667"
             "\ufb00\ufb01\ufb02\ufb03\ufb04\ufb05\ufb06")


def _utf8_stdout():
    for stream in (sys.stdout, sys.stderr):
        try:
            stream.reconfigure(encoding="utf-8", errors="replace")
        except Exception:
            pass


def cjk(text):
    return sum(1 for c in text if "\u4e00" <= c <= "\u9fff")


def latin(text):
    return sum(1 for c in text if "a" <= c.lower() <= "z")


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


def read_lines(path):
    if not os.path.exists(path):
        return None
    return io.open(path, encoding="utf-8").read().replace("\r\n", "\n").splitlines()


def qa_unit(proj, unit, src_name, target_finder=None, source_finder=None):
    uid, lo, hi = unit["id"], int(unit["start"]), int(unit["end"])
    base = os.path.join(proj, uid)
    want = set(range(lo, hi + 1))
    issues = []

    def nums(folder):
        out = []
        for path in glob.glob(os.path.join(base, folder, "p*.txt")):
            name = os.path.basename(path)
            if len(name) == 9 and name[0] == "p" and name[5:] == ".txt" and name[1:5].isdigit():
                out.append(int(name[1:5]))
        return out

    s_nums, t_nums = nums(src_name), nums("trans")
    if len(s_nums) != len(set(s_nums)) or len(t_nums) != len(set(t_nums)):
        issues.append("DUPLICATE page numbers")
    ss, ts = set(s_nums), set(t_nums)
    if ss != ts:
        issues.append("SRC/TRANS page set mismatch (src-only=%s trans-only=%s)"
                      % (sorted(ss - ts)[:4], sorted(ts - ss)[:4]))
    outside = sorted((ss | ts) - want)
    if outside:
        issues.append("OUT-OF-RANGE pages %s" % outside[:5])
    missing = sorted(want - ss)

    for n in sorted(ss & ts):
        o = read_lines(os.path.join(base, src_name, "p%04d.txt" % n))
        t = read_lines(os.path.join(base, "trans", "p%04d.txt" % n))
        if o is None or t is None:
            continue
        on = [x for x in o if x.strip()]
        tn = [x for x in t if x.strip()]
        if len(on) != len(tn):
            issues.append("p%04d lines src=%d trans=%d" % (n, len(on), len(tn)))
            continue
        for i, (a, b) in enumerate(zip(on, tn), 1):
            if a.startswith("#") != b.startswith("#"):
                issues.append("p%04d L%d heading mismatch" % (n, i))
                break
        stxt, ttxt = "\n".join(on), "\n".join(tn)
        if target_finder and source_finder:
            # the source side should not drift into the target language
            leak = count_script(stxt, target_finder)
            if leak > max(20, count_script(stxt, source_finder) * 0.05):
                issues.append("p%04d source looks like the target language (%d chars)"
                              % (n, leak))
            tgt = count_script(ttxt, target_finder)
            src = count_script(ttxt, source_finder)
            if src > 200 and tgt < max(50, src * 0.10):
                issues.append("p%04d translation looks untranslated" % n)
        for i, b in enumerate(tn, 1):
            if '"' in b or "'" in b:
                issues.append("p%04d L%d ASCII quote in trans" % (n, i))
                break
        for i, a in enumerate(on, 1):
            if "'" in a:
                issues.append("p%04d L%d ASCII apostrophe in src" % (n, i))
                break
        for tag, text in ((src_name, stxt), ("trans", ttxt)):
            hit = sorted({c for c in text if c in EXOTIC})
            if hit:
                issues.append("p%04d %s exotic %s" % (n, tag, "".join(hit)))
        for i, (a, b) in enumerate(zip(on, tn), 1):
            if a.startswith("[NOTE]") and target_finder and count_script(a, target_finder) >= 4:
                issues.append("p%04d L%d [NOTE] on the source side is in the target language"
                              % (n, i))
                break
        if abs(stxt.count("\u2026\u2026") - ttxt.count("\u2026\u2026")) > 3:
            issues.append("p%04d ellipsis src=%d trans=%d"
                          % (n, stxt.count("\u2026\u2026"), ttxt.count("\u2026\u2026")))
    return {"id": uid, "expected": len(want), "src": len(ss), "trans": len(ts),
            "missing": missing, "issues": issues}


def main(argv=None):
    _utf8_stdout()
    ap = argparse.ArgumentParser(
        prog="unit_qa.py",
        description="Deep per-unit QA (coverage, alignment, punctuation, exotic Unicode).")
    ap.add_argument("proj", help="project directory holding units.json")
    ap.add_argument("units", nargs="*", help="unit ids (default: all)")
    ap.add_argument("--strict", action="store_true", help="fail on missing pages too (default: missing also fails)")
    ap.add_argument("--src-dir", default="src", help="transcription folder name (default src)")
    args = ap.parse_args(argv)

    root = os.path.abspath(args.proj)
    cfg_path = os.path.join(root, "units.json")
    if not os.path.exists(cfg_path):
        raise SystemExit("missing units.json in %s" % root)
    cfg = json.load(io.open(cfg_path, encoding="utf-8-sig"))
    meta = load_meta(root)
    source_finder = script_finder(lang.scripts_of(meta.get("source_lang")))
    target_finder = script_finder(lang.scripts_of(meta.get("target_lang")))
    if source_finder is not None and source_finder is target_finder:
        source_finder = target_finder
    only = set(args.units)
    units = [u for u in cfg["units"] if not only or u["id"] in only]
    if not units:
        raise SystemExit("no matching units: %s" % sorted(only))

    report = ["book=%s units=%d" % (cfg.get("book"), len(units))]
    print(report[0])
    total_bad = 0
    for u in units:
        r = qa_unit(root, u, args.src_dir, target_finder, source_finder)
        full = r["src"] == r["expected"] == r["trans"]
        if full and not r["issues"]:
            status = "done"
        elif full:
            status = "issues"
        else:
            status = "partial" if r["src"] else "pending"
        flag = "OK" if not r["issues"] else "ISSUES(%d)" % len(r["issues"])
        line = "%-5s %3d/%-3d src=%-3d trans=%-3d %-8s %s" % (
            r["id"], r["src"], r["expected"], r["src"], r["trans"], status, flag)
        print(line)
        report.append(line)
        if r["missing"]:
            msg = "     missing %d pages: %s" % (len(r["missing"]), r["missing"][:8])
            print(msg)
            report.append(msg)
        for item in r["issues"][:5]:
            print("     ! " + item)
            report.append("     ! " + item)
        if len(r["issues"]) > 5:
            msg = "     ! ... %d more" % (len(r["issues"]) - 5)
            print(msg)
            report.append(msg)
        total_bad += len(r["issues"]) + len(r["missing"])
    summary = "---- units=%d issues=%d" % (len(units), total_bad)
    print(summary)
    report.append(summary)
    io.open(os.path.join(root, "_unit_qa.txt"), "w", encoding="utf-8",
            newline="\n").write("\n".join(report) + "\n")
    return 1 if total_bad else 0


if __name__ == "__main__":
    sys.exit(main())

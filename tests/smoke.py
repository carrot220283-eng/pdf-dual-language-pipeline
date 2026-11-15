# -*- coding: utf-8 -*-
"""End-to-end smoke test: build the demo for both target languages and assert.

    python tests/smoke.py            # zh + fr
    python tests/smoke.py --lang zh  # one language
    python tests/smoke.py --keep     # keep the temporary build

It runs the same commands a user would (make_demo.py), then re-opens each PDF and
checks the properties the gates promise: 5 canvas pages, 1-3 embedded fonts, one
body face that is ours, and a passing QA report.
"""
import argparse
import os
import shutil
import subprocess
import sys
import tempfile

import pymupdf

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
DEMO = os.path.join(ROOT, "examples", "make_demo.py")
QA = os.path.join(ROOT, "scripts", "qa.py")


def run(cmd, quiet=True):
    out = subprocess.run(cmd, cwd=ROOT, capture_output=True, text=True,
                         encoding="utf-8", errors="replace")
    if out.returncode != 0:
        sys.stdout.write(out.stdout[-3000:])
        sys.stderr.write(out.stderr[-3000:])
        raise SystemExit("FAILED (%d): %s" % (out.returncode, " ".join(cmd)))
    return out.stdout


def check_pdf(path):
    problems = []
    if not os.path.exists(path):
        return ["missing %s" % path]
    doc = pymupdf.open(path)
    pages = doc.page_count
    fonts = sorted({f[3] for i in range(pages) for f in doc.get_page_fonts(i)})
    doc.close()
    if pages != 5:
        problems.append("expected 5 canvas pages, got %d" % pages)
    if not 1 <= len(fonts) <= 3:
        problems.append("expected 1-3 embedded fonts, got %d: %s" % (len(fonts), fonts))
    if not any(name.startswith("DualBody") for name in fonts):
        problems.append("body face missing: %s" % fonts)
    return problems


def main(argv=None):
    ap = argparse.ArgumentParser(prog="smoke.py", description="End-to-end smoke test.")
    ap.add_argument("--lang", action="append", choices=["zh", "fr"],
                    help="target language to test (repeatable; default zh and fr)")
    ap.add_argument("--keep", action="store_true", help="keep the temporary build folder")
    args = ap.parse_args(argv)
    langs = args.lang or ["zh", "fr"]

    tmp = tempfile.mkdtemp(prefix="dual-smoke-")
    failures = 0
    try:
        for lang in langs:
            run([sys.executable, DEMO, "--lang", lang, "--out", tmp])
            pdf = os.path.join(tmp, "deliver", "handmade-paper-%s.pdf" % lang)
            problems = check_pdf(pdf)
            qa = run([sys.executable, QA, os.path.join(tmp, "project-%s" % lang),
                      "--kind", "dual", "--no-render"])
            if "RESULT: PASS" not in qa:
                problems.append("qa did not pass:\n%s" % qa[-800:])
            size = os.path.getsize(pdf) / 1048576.0 if os.path.exists(pdf) else 0
            if problems:
                failures += 1
                print("FAIL %-2s  %s" % (lang, "; ".join(problems)))
            else:
                print("OK   %-2s  %s  (%.2f MB, 5 pages)"
                      % (lang, os.path.basename(pdf), size))
    finally:
        if args.keep:
            print("kept: %s" % tmp)
        else:
            shutil.rmtree(tmp, ignore_errors=True)

    print("\nRESULT:", "PASS" if not failures else "%d language(s) failed" % failures)
    return 0 if not failures else 1


if __name__ == "__main__":
    sys.exit(main())

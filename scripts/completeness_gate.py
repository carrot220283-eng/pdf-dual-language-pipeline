#!/usr/bin/env python3
"""Quantitative completeness gate for a facing-edition project.

Structural QA passing is not proof of translation. This measures:
- target-language volume vs source volume (full-translation pages)
- paragraph coverage (trans lines vs src lines)
- source-page reconciliation (every page accounted for)
Exit 0 = pass, 1 = fail with reasons printed.
"""
import argparse, glob, json, os, re, sys

def read_all(proj, sub):
    files = sorted(glob.glob(os.path.join(proj, sub, "p*.txt")))
    return {os.path.basename(f): open(f, encoding="utf-8", errors="ignore").read() for f in files}

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("proj")
    ap.add_argument("--min-ratio", type=float, default=0.22,
                    help="target chars / source letters floor for full translation (en->zh)")
    ap.add_argument("--target-regex", default=r"[\u4e00-\u9fff]")
    a = ap.parse_args()
    src, trans = read_all(a.proj, "src"), read_all(a.proj, "trans")
    fails = []
    if not src:
        fails.append("no src pages: nothing to gate (empty project must not pass)")
    if set(src) != set(trans):
        fails.append(f"page mismatch src={len(src)} trans={len(trans)} "
                     f"missing_trans={sorted(set(src)-set(trans))[:5]}")
    tgt = re.compile(a.target_regex)
    total_tgt = total_src_letters = 0
    for name in sorted(set(src) & set(trans)):
        s, t = src[name], trans[name]
        if len(s.splitlines()) != len(t.splitlines()):
            fails.append(f"{name}: line count src={len(s.splitlines())} trans={len(t.splitlines())}")
        # Skip-note / registry / summary pages are excluded from the ratio;
        # they are checked by element presence in magazine grading QA.
        if ("[NOTE]" in t or "（提要）" in t or "（登记）" in t
                or "（标注跳过）" in t or "(summary)" in t.lower()):
            continue
        total_tgt += len(tgt.findall(t))
        total_src_letters += len(re.findall(r"[A-Za-z]", s))
    ratio = total_tgt / max(total_src_letters, 1)
    print(json.dumps({"pages": len(src), "target_chars": total_tgt,
                      "source_letters": total_src_letters,
                      "ratio": round(ratio, 3), "min_ratio": a.min_ratio},
                     ensure_ascii=False))
    if src and not total_src_letters:
        print("NOTE all pages are summary/registry/skip-note; ratio gate N/A, "
              "check B/C/D elements per magazine-grading.md")
    if total_src_letters and ratio < a.min_ratio:
        fails.append(f"ratio {ratio:.3f} < {a.min_ratio}: translation volume too low "
                     "(condensed or untranslated?)")
    for f in fails:
        print("FAIL", f)
    print("GATE", "PASS" if not fails else "FAIL")
    sys.exit(0 if not fails else 1)

if __name__ == "__main__":
    main()

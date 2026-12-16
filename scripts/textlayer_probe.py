#!/usr/bin/env python3
"""Decide transcription route by measuring text-layer quality.

Route = "extract" only if every check passes; otherwise "visual".
The model must not override this result. A poor OCR layer on a scan
must never be mistaken for a born-digital (vector) text layer.
"""
import argparse, json, os, re, sys
import pymupdf

# Small built-in English wordlist sample for dictionary-hit estimate.
COMMON = set("the of and to in is you that it he was for on are as with his they i "
             "at be this have from or one had by word but not what all were we when "
             "your can said there use an each which she do how their if will up other "
             "about out many then them these so some her would make like him into time "
             "has look two more write go see number no way could people my than first "
             "water been call who oil its now find long down day did get come made may part".split())

def probe(pdf, sample=12):
    d = pymupdf.open(pdf)
    n = len(d)
    idx = sorted(set(int(i * (n - 1) / max(sample - 1, 1)) for i in range(sample))) if n > 1 else [0]
    chars, garble, words, hits, order_ok, pages_with_text = 0, 0, 0, 0, 0, 0
    for i in idx:
        page = d[i]
        text = page.get_text()
        if len(text.strip()) > 200:
            pages_with_text += 1
        chars += len(text)
        garble += sum(1 for c in text if c == "\ufffd" or ord(c) < 9)
        ws = re.findall(r"[A-Za-z]{2,}", text.lower())
        words += len(ws)
        hits += sum(1 for w in ws if w in COMMON)
        blocks = page.get_text("blocks")
        ys = [b[1] for b in blocks if b[4].strip()]
        if ys == sorted(ys):
            order_ok += 1
    m = len(idx)
    result = {
        "pages": n, "sampled": m,
        "avg_chars_per_page": chars // m,
        "pages_with_text_ratio": round(pages_with_text / m, 3),
        "garble_ratio": round(garble / max(chars, 1), 5),
        "dict_hit_ratio": round(hits / max(words, 1), 3),
        "reading_order_ratio": round(order_ok / m, 3),
    }
    ok = (result["avg_chars_per_page"] >= 800
          and result["pages_with_text_ratio"] >= 0.9
          and result["garble_ratio"] <= 0.001
          and result["dict_hit_ratio"] >= 0.25
          and result["reading_order_ratio"] >= 0.9)
    result["route"] = "extract" if ok else "visual"
    return result

if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("pdf")
    ap.add_argument("--proj", help="write route into <proj>/meta.json")
    a = ap.parse_args()
    r = probe(a.pdf)
    print(json.dumps(r, ensure_ascii=False, indent=1))
    if a.proj:
        mp = os.path.join(a.proj, "meta.json")
        meta = json.load(open(mp)) if os.path.exists(mp) else {}
        meta["route"] = r["route"]
        meta["textlayer_probe"] = r
        json.dump(meta, open(mp, "w"), ensure_ascii=False, indent=1)
    sys.exit(0 if r["route"] == "extract" else 2)

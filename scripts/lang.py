# -*- coding: utf-8 -*-
"""Language profiles for the facing-page pipeline.

One place that answers: which script does this text use, how is it typeset
(line height, indent, justification, faux-bold), which UI strings and fonts
does the built PDF need. Everything else reads these answers instead of
assuming the target is Chinese.

    python scripts/lang.py --show zh      # inspect a profile
    python scripts/lang.py --detect "..."  # which script is this text
"""
import argparse
import io
import json
import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
LOCALES = os.path.join(os.path.dirname(HERE), "assets", "locales")

HAN = r"\u3400-\u4dbf\u4e00-\u9fff\uf900-\ufaff\u3000-\u303f\uff00-\uffef"
KANA = r"\u3040-\u30ff"
HANGUL = r"\uac00-\ud7af\u1100-\u11ff"
LATIN = r"A-Za-z\u00c0-\u024f\u1e00-\u1eff"
CYRILLIC = r"\u0400-\u04ff"
GREEK = r"\u0370-\u03ff"
ARABIC = r"\u0600-\u06ff\u0750-\u077f"
HEBREW = r"\u0590-\u05ff"
THAI = r"\u0e00-\u0e7f"
DEVANAGARI = r"\u0900-\u097f"

SCRIPT_PATTERNS = {
    "han": HAN, "kana": KANA, "hangul": HANGUL, "latin": LATIN,
    "cyrillic": CYRILLIC, "greek": GREEK, "arabic": ARABIC,
    "hebrew": HEBREW, "thai": THAI, "devanagari": DEVANAGARI,
}
# a language may use several scripts (Japanese = kana + han)
LANG_SCRIPTS = {
    "zh": ["han"], "ja": ["kana", "han"], "ko": ["hangul", "han"],
    "en": ["latin"], "fr": ["latin"], "de": ["latin"], "es": ["latin"],
    "it": ["latin"], "pt": ["latin"], "nl": ["latin"], "sv": ["latin"],
    "pl": ["latin"], "tr": ["latin"], "vi": ["latin"],
    "ru": ["cyrillic"], "uk": ["cyrillic"], "el": ["greek"],
    "ar": ["arabic"], "fa": ["arabic"], "he": ["hebrew"],
    "hi": ["devanagari"], "th": ["thai"],
}
CJK_SCRIPTS = {"han", "kana", "hangul"}

# typography per script family; a language profile may override any key
TYPO = {
    "cjk": dict(line_height=1.72, indent_em=2.0, justify=True, bold="stroke",
                space_between_scripts=False),
    "latin": dict(line_height=1.45, indent_em=1.2, justify=True, bold="face",
                  space_between_scripts=True),
    "other": dict(line_height=1.55, indent_em=1.0, justify=False, bold="face",
                  space_between_scripts=True),
}

# font candidates, first existing wins; the builder never assumes a family name
FONT_CANDIDATES = {
    "han": ["msyh.ttc", "msyh.ttf", "NotoSansCJKsc-Regular.otf", "NotoSansCJK-Regular.ttc",
            "SourceHanSansSC-Regular.otf", "NotoSansSC-Regular.otf",
            "PingFang.ttc", "Hiragino Sans GB.ttc"],
    "kana": ["YuGothic.ttf", "YuGothR.ttc", "meiryo.ttc", "msgothic.ttc",
             "NotoSansCJKjp-Regular.otf", "NotoSansCJK-Regular.ttc"],
    "hangul": ["malgun.ttf", "malgunbd.ttf", "NotoSansCJKkr-Regular.otf",
               "NotoSansCJK-Regular.ttc", "AppleSDGothicNeo.ttc"],
    "latin": ["times.ttf", "georgia.ttf", "DejaVuSerif.ttf", "DejaVuSans.ttf",
              "LiberationSerif-Regular.ttf"],
    "cyrillic": ["times.ttf", "DejaVuSerif.ttf", "DejaVuSans.ttf", "LiberationSerif-Regular.ttf"],
    "greek": ["times.ttf", "DejaVuSerif.ttf", "DejaVuSans.ttf"],
    "arabic": ["arial.ttf", "DejaVuSans.ttf", "NotoNaskhArabic-Regular.ttf"],
    "hebrew": ["arial.ttf", "DejaVuSans.ttf", "NotoSerifHebrew-Regular.ttf"],
    "thai": ["leelawui.ttf", "tahoma.ttf", "NotoSerifThai-Regular.ttf"],
    "devanagari": ["mangal.ttf", "NotoSansDevanagari-Regular.ttf"],
}
BOLD_CANDIDATES = {
    "latin": ["timesbd.ttf", "georgiab.ttf", "DejaVuSerif-Bold.ttf", "DejaVuSans-Bold.ttf",
              "LiberationSerif-Bold.ttf"],
    "cyrillic": ["timesbd.ttf", "DejaVuSerif-Bold.ttf", "DejaVuSans-Bold.ttf"],
    "greek": ["timesbd.ttf", "DejaVuSerif-Bold.ttf"],
}
# hint shown when no font is found, per platform family
FONT_HINT = ("Put the font file in --fonts-dir (default: %WINDIR%\\Fonts on Windows,\n"
             "/System/Library/Fonts or /Library/Fonts on macOS, /usr/share/fonts on Linux)\n"
             "or point meta.json -> fonts.body / fonts.head / fonts.head_bold at it.")


def norm_lang(code):
    """'zh-CN' / 'zh_CN' / 'ZH' -> 'zh'."""
    if not code:
        return ""
    return re.split(r"[-_]", str(code).strip())[0].lower()


def scripts_of(lang):
    return LANG_SCRIPTS.get(norm_lang(lang), [])


def family_of(lang):
    """'cjk' | 'latin' | 'other' - drives typography defaults."""
    scr = scripts_of(lang)
    if any(s in CJK_SCRIPTS for s in scr):
        return "cjk"
    if scr and scr[0] in ("latin", "cyrillic", "greek"):
        return "latin"
    return "other"


def detect_script(text):
    """Dominant script of a text sample (weighted by character count)."""
    counts = {}
    for name, pat in SCRIPT_PATTERNS.items():
        counts[name] = len(re.findall("[%s]" % pat, text or ""))
    counts = {k: v for k, v in counts.items() if v}
    if not counts:
        return ""
    return max(counts, key=counts.get)


def profile(lang, overrides=None):
    """Typography + UI strings for a target language."""
    code = norm_lang(lang)
    fam = family_of(code)
    prof = dict(TYPO[fam])
    prof.update(dict(lang=code, family=fam, scripts=scripts_of(code)))
    prof["ui"] = ui_strings(code)
    if overrides:
        prof.update({k: v for k, v in overrides.items() if k != "ui"})
        prof["ui"].update(overrides.get("ui") or {})
    return prof


def ui_strings(lang):
    """Locale strings, falling back to English key by key."""
    base = {"footer": "Original page {page} · Translation", "footer_part": "· continued {part}",
            "note": "Left: translation. Right: the original page.",
            "toc": "Contents", "title_suffix": ""}
    for code in (norm_lang(lang), "en"):
        path = os.path.join(LOCALES, "%s.json" % code)
        if code and os.path.exists(path):
            try:
                # utf-8-sig: tolerate a BOM from hand-edited locale files
                with io.open(path, encoding="utf-8-sig") as fh:
                    base.update(json.load(fh))
            except Exception:
                pass
            break
    return base


def _font_index(fonts_dir, max_depth=3):
    """Map lowercase filename -> path, walking subdirectories (Linux font trees)."""
    index = {}
    if not fonts_dir or not os.path.isdir(fonts_dir):
        return index
    base_depth = fonts_dir.rstrip("\\/").count(os.sep)
    for dirpath, dirnames, filenames in os.walk(fonts_dir):
        if dirpath.count(os.sep) - base_depth >= max_depth:
            dirnames[:] = []
        for name in filenames:
            index.setdefault(name.lower(), os.path.join(dirpath, name))
    return index


def font_paths(lang, fonts_dir, meta_fonts=None):
    """Resolve body/head/head_bold font files: meta.json wins, then candidates."""
    code = norm_lang(lang)
    scr = (scripts_of(code) or ["latin"])[0]
    meta_fonts = meta_fonts or {}
    index = _font_index(fonts_dir) if fonts_dir else {}

    def pick(name, candidates):
        wanted = meta_fonts.get(name)
        if wanted:
            cand = wanted if os.path.isabs(wanted) else os.path.join(fonts_dir, wanted)
            if os.path.exists(cand):
                return cand
            # allow an explicit basename that lives in a subdirectory
            found = index.get(os.path.basename(wanted).lower())
            if found:
                return found
            return None                     # explicit choice missing is an error upstream
        for fname in candidates:
            cand = os.path.join(fonts_dir, fname)
            if os.path.exists(cand):
                return cand
            found = index.get(fname.lower())
            if found:
                return found
        return None

    body = pick("body", FONT_CANDIDATES.get(scr, FONT_CANDIDATES["latin"]))
    head = pick("head", BOLD_CANDIDATES.get(scr, ["timesbd.ttf"])) or body
    head_reg = pick("head_reg", FONT_CANDIDATES.get(scr, FONT_CANDIDATES["latin"])) or body
    return {"body": body, "head": head, "head_reg": head_reg}


def default_fonts_dir():
    if os.name == "nt":
        return os.path.join(os.environ.get("WINDIR", r"C:\Windows"), "Fonts")
    if sys.platform == "darwin":
        return "/System/Library/Fonts"
    return "/usr/share/fonts"


def main(argv=None):
    ap = argparse.ArgumentParser(
        prog="lang.py",
        description="Show a language profile (typography, UI strings, fonts) or detect a text's script.")
    ap.add_argument("--show", metavar="LANG", help="print the profile for a language code, e.g. zh")
    ap.add_argument("--detect", metavar="TEXT", help="print the dominant script of TEXT")
    ap.add_argument("--locales", action="store_true", help="list bundled locale files")
    args = ap.parse_args(argv)
    if args.locales:
        names = sorted(n[:-5] for n in os.listdir(LOCALES) if n.endswith(".json"))
        print("bundled locales: %s" % (", ".join(names) or "(none)"))
        return 0
    if args.detect:
        print(detect_script(args.detect))
        return 0
    code = args.show or "en"
    prof = profile(code)
    print("language : %s" % prof["lang"])
    print("family   : %s (%s)" % (prof["family"], ", ".join(prof["scripts"]) or "unknown"))
    print("typography: line_height=%.2f indent=%.1fem justify=%s bold=%s"
          % (prof["line_height"], prof["indent_em"], prof["justify"], prof["bold"]))
    for key, val in prof["ui"].items():
        print("ui.%-10s %s" % (key, val))
    return 0


if __name__ == "__main__":
    try:
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    except Exception:
        pass
    sys.exit(main())

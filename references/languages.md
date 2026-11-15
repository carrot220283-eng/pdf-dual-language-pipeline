# Languages, typography and fonts

`scripts/lang.py` is the single place that knows what a language needs. Everything else asks it.

## 1. What a profile contains

```python
lang.profile("zh")
{
  "lang": "zh",
  "scripts": ["han"],          # determines what counts as "translated" vs "untranslated"
  "family": "cjk",             # "cjk" | "latin" | "other"
  "typo": {"line_height": 1.72, "indent_em": 2.0, "justify": True, "bold": "stroke"},
  "ui": {"footer": "原书第 {page} 页 · 译文", "footer_part": "· 译文 {part}", "note": "…", "toc": "目录"}
}
```

- `line_height` / `indent_em` drive `build_dual` (Latin targets get 1.45 / 1.2; CJK gets 1.72 / 2.0).
- `bold: "stroke"` means there is no bold face in the target — the builder draws the body face with
  `render_mode=2` and `border_width ≈ fs × 0.003`. `bold: "face"` means a real bold face is used.
- `scripts` is used by `check_dual.py`, `merge_units.py` and `unit_qa.py` to decide
  "is this line still the source language?" — the same logic for every pair, no zh/en special case.

## 2. Adding a language

1. `assets/locales/<lang>.json` — copy `en.json`, translate `footer`, `footer_part`, `note`, `toc`.
   Keep the `{page}` / `{part}` placeholders: QA parses footers with them.
2. `scripts/lang.py` — add the code to `LANG_SCRIPTS` (and to `FONT_CANDIDATES` / `BOLD_CANDIDATES` if the
   script is new).
3. Run `python scripts/lang.py --show <lang>` and `python scripts/lang.py --detect "sample text"`.
4. Rebuild the demo with `--lang <lang>` for the two languages with embedded demo text (`zh` = CJK,
   `fr` = Latin). For any other language, run `prep_dual.py` on your own PDF and write `src/` + `trans/`
   yourself — the rest of the pipeline is language-agnostic.

## 3. Font resolution order

1. `meta.json` → `fonts.body` / `fonts.head` / `fonts.head_reg` (explicit paths win).
2. `--body-font` (mk_fonts_dual) for the body face only.
3. `lang.FONT_CANDIDATES[script]` searched in `--fonts-dir`, then `DUAL_FONTS_DIR`, then the OS font directory
   (`%WINDIR%\Fonts`, `/System/Library/Fonts`, `/usr/share/fonts`).

Missing font ⇒ the script exits with the candidate list and a `meta.json` example, never silently substitutes.

## 4. Font contract

Every build embeds at most three faces (the body face is mandatory; a display face appears only when something is drawn with it), renamed so readers cannot substitute a system font:

| file | family | used for |
|---|---|---|
| `fonts/HV.ttf` | `DualBody` | body text, CJK headings, footers, notes |
| `fonts/Head.ttf` | `DualHead` | Latin display: chapter/section headings, title page |
| `fonts/HeadReg.ttf` | `DualHeadReg` | title-page byline, source-language title line |

A fourth face means a fallback slipped in (a glyph was missing from the subset) — `qa.py` fails the build. A missing body face fails too; an unused display face is a warning.

## 5. Right-to-left and complex scripts

Arabic / Hebrew / Devanagari are registered for script detection and font selection, and the typography profile
uses `family: "other"` (1.55 line height, no indent, no justify). Bidi shaping in the left panel is handled by
PyMuPDF's writer but has not been visually verified — treat RTL as experimental and say so to the user before
promising a delivery date.

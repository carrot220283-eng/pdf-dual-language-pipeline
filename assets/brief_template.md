# Translation brief — {BOOK} · pages {START}–{END}

You are translating one slice of a scanned book into **{TARGET_LANG}**. Work only on the pages listed here.
Page numbers are **PDF page numbers of the whole book**, not printed folios.

## 0. Before you start

- Open `<proj>/pages/p{START}.jpg` first. Pages must be **black text on white paper**. If a page is inverted,
  black-background or unreadable, stop and report it — do not "fix" it yourself.
- Read `<proj>/GLOSSARY.md` (terms) and `<proj>/BRIEF.md` (this file) before the first page.
- Transcribe from the page image. Use extracted text only if meta.json route=extract (set by textlayer_probe.py); otherwise never touch the PDF text layer or OCR.

## 1. Per page, three steps

1. `read_image <proj>/pages/pNNNN.jpg`
2. write `<proj>/src/pNNNN.txt` — transcription in **{SOURCE_LANG}**
3. write `<proj>/trans/pNNNN.txt` — translation in **{TARGET_LANG}**

`src/` and `trans/` must have the **same number of lines, in the same order, with the same markers**.

## 2. Structure markers

| marker | use |
|---|---|
| `## TITLE` | chapter opening page — the chapter title as printed, once per chapter |
| `# Title` | section heading that sits alone on its own line |
| `[FIG] Figure 7: caption` | position of an illustration; caption in the source language for `src/`, translated for `trans/` |
| `[NOTE] (full-page plate)` | the page carries no body text (plate, blank, fold-out) — in the source language for `src/` |
| `[?]` | characters you cannot read — never guess |

Do **not** write running heads, footers or printed page numbers into `src/`.

## 3. Transcription rules

- One paragraph per line; do not re-wrap inside a paragraph.
- Restore drop caps (`W`HEN → WHEN) and letter-spaced titles (`T H E K N O T` → THE KNOT).
- Join hyphenated line breaks inside a word.
- A sentence continuing on the next page ends with `……` on both pages.
- Text inside an illustration is not body text.
- Numbered steps: one step per line, keep the numbers.

## 4. Translation rules

- Translate body text, captions, footnotes, prefaces and ad copy. Keep chapter/section titles, proper names,
  numbering and field labels as printed (localized labels come from `meta.json`'s `label_map`).
- One consistent rendering per term, as decided in `GLOSSARY.md`.
- Standard punctuation of {TARGET_LANG}; no ASCII straight quotes in CJK targets; no `½`, `²`, `ﬁ`, `•`, card suits.
- No summarizing, no skipping, no merging paragraphs, no added explanations.

## 5. Check before you report

```bash
python scripts/check_dual.py "<proj>/<UNIT>"
```

Your slice is done when the last line reads `files=N bad=0`.

## 6. Report (≤5 lines)

```
pages {START}-{END}: N pages
paragraphs: src X / trans X
unclear: pages …, lines …   (or "none")
terms I had to guess: …     (or "none")
```

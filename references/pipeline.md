# Pipeline reference

Everything here is derived from the scripts; if they disagree, the scripts win.

## 1. Project structure

```
<proj>/
  meta.json            language pair, titles, page geometry, optional page-number table
  pages/pNNNN.jpg      rendered source pages (200 dpi by default) — the only visual truth
  src/pNNNN.txt        visual transcription, in the SOURCE language
  trans/pNNNN.txt      translation, same line count and same markers as src/
  src/trans at book level may be produced by merge_units.py from U01/, U02/, …
  U01/ … Unn/          optional unit directories (src/, trans/, UNIT.md)
  units.json           book, total_pages, printed_offset, units[{id,start,end,section}]
  pgnum.tsv            optional: "pdf<TAB>printed" for every page (wins over printed_offset)
  fonts/               HV-like subsets: body.ttf (DualBody), Head.ttf (DualHead), HeadReg.ttf (DualHeadReg)
  out/dual.pdf         build output — never the delivery path
  qa/                  sample renders from qa.py
```

### meta.json

| key | meaning |
|---|---|
| `source_lang` / `target_lang` | ISO codes (`en`, `zh`, `fr`, `ja`, …) — drive script detection, typography, fonts, UI copy |
| `title` / `title_original` | target-language title page line / source-language line under it |
| `author`, `subtitle` | title page |
| `note` / `note_text` | text of the explanation page (defaults to the locale string) |
| `printed_offset` | printed page = pdf page + offset (fallback when there is no table) |
| `pgnum_file` | tsv with `pdf<TAB>printed`; overrides `printed_offset` for unnumbered front matter |
| `page_dpi`, `panel_w`, `panel_h` | canvas geometry; panels come from the source page size |
| `columns` | 1 or 2 text columns on the translation panel |
| `fonts` | `{body, head, head_reg}` explicit font paths (otherwise `lang.py` candidates) |
| `ratio` | optional `[lo, hi]` translation/source length band, e.g. `[0.35, 0.75]` |

## 2. Page images

`extract_pages.py` is the single entry point. It renders with `page.get_pixmap(dpi, csRGB, alpha=False)` and
computes `white = (pixels > 128).mean()` per page. Pages with `white < 0.45` are dark; if more than 30% of pages
are dark the run aborts (`--force` overrides). Rationale: embedded image streams can be inverted, flipped or
masked, and a 300-page book transcribed from inverted images is a total loss.

Always open `pages/p0001.jpg` before dispatching work — a page that renders black-on-white inverted looks
perfectly fine in a thumbnail.

## 3. Transcription format (`src/`)

```
## CHAPTER TITLE            chapter opening page (once per chapter)
#  Section Title            section heading that sits on its own line
body paragraph, one line per paragraph
[FIG] Figure 7: caption     figure position; caption in the SOURCE language
[NOTE] (full-page plate, not translated)
[?]                         unreadable run, never guess
```

- Drop running heads, footers and printed folios.
- Restore drop caps (`W`HEN → WHEN) and letter-spaced titles (`T H E K N O T` → THE KNOT).
- Merge hyphenated line breaks inside a word; keep a half sentence split across pages with `……` on both sides.
- Text inside illustrations is not body text.
- The source PDF's text layer is never the transcription basis.

## 4. Translation format (`trans/`)

Same markers, same line count, same order as `src/`. Empty translation of a `[FIG]` line is not allowed —
translate the caption, keep the figure number. `[NOTE]` must be translated too (it is shown in the left panel).

## 5. Units for big books

```bash
python scripts/split_units.py "<proj>/units.json"        # validates coverage 1..total_pages
python scripts/check_dual.py "<proj>/U03"                # after each 7-page slice
python scripts/merge_units.py "<proj>" --status          # done_pages / total + per-unit status
python scripts/merge_units.py "<proj>"                   # copies to book-level src/ trans/
```

`split_units.py` refuses gaps, overlaps and duplicate ids. `merge_units.py` copies without renumbering, reports
coverage and prints the READY line with the remaining commands.

## 6. Build

Canvas is `2 × panel_w` wide and `panel_h` tall. Left panel: translated text; right panel: the source page image
inset by 12 pt, footer under it. Layout constants scale with `panel_w/612` clamped to `[0.8, 1.15]`.

- Chapter opens a new canvas page and draws a rule; continuations repeat the same source image and add `译文 N`
  (locale-specific) to the footer, so pairing is checkable from text extraction alone.
- `columns: 2` splits the translation panel with a gutter of `1.8 × font size`; overflow moves to the next column
  before a new canvas page.
- The page label is `pgnum[pdf_page]` if a table is configured, else `pdf_page + printed_offset`, else the page index.
- Typography comes from `lang.profile(target_lang)`: line height, first-line indent, justification, bold strategy.

## 7. QA gates (`qa.py`)

| check | failure condition |
|---|---|
| engines | PyMuPDF and PDFium disagree on page count |
| fonts | any font outside `DualBody` / `DualHead`; fewer than expected |
| pairing | a source page with two part-1 pages, a continuation before its part 1, or non-monotonic labels |
| bookmarks | target outside `[0, page_count)` |
| overlap | a text block covering >25% of an image block's area |
| margins | text block outside the safe area (footer excluded by locale-aware regex) |
| renders | writes `<proj>/qa/qaNNN_pNNN.png` for eyeballing (always look at them) |

## 8. Delivery

`deliver.py` verifies page count on two engines and the font families, copies to `.<stem>.tmp.pdf`, re-verifies,
then `os.replace`. If the destination is locked it writes `<stem>（修订）.pdf` and says so. For the dual edition it
also writes `<stem>.source.txt` with `===== p.N =====` blocks from `src/` (or `ocr/` in older projects).

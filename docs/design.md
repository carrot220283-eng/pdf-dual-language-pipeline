# Design notes

Why this pipeline looks the way it does. Useful if you are reviewing it as a product, not just running it.

## The problem

Translating a scanned book with general-purpose tools produces a text file. That loses the two things that make a
book usable: the page (figures, tables, marginal notes, the original layout) and the ability to verify the
translation against the source. Professional workflows therefore produce **facing-page editions**: translation on
one side, the original page on the other. Doing that by hand costs days per book and is error-prone in a specific
way — omissions are silent.

## Product principles

1. **The original page is ground truth.** The right panel is a rendered image of the source page, never a rebuilt
   approximation. A missed paragraph is visible; a wrong figure cannot hide.
2. **One pipeline, no classification.** Early versions classified documents (text-layer vs scanned) and ran two
   different pipelines. In practice the classification was the most expensive failure mode: a misclassified book
   wastes the whole run. Every PDF now takes the facing-page path.
3. **Structure is verified, not scored.** Quality gates check things that are objectively true or false —
   line counts, marker alignment, font count, page pairing, bookmark targets — plus human eyeballing of rendered
   pages. No "translation quality score" theatre.
4. **Fail closed on fonts.** A missing glyph silently becomes a system font substitution that ruins the book.
   The pipeline embeds at most three renamed subsets (body mandatory, display faces only when used) and fails if a fourth appears.
5. **Atomic delivery.** Build to `out/`, verify, then replace the destination in one `os.replace`. An interrupted
   build never leaves a half-written deliverable.
6. **Resumable by construction.** Long books are split into units with a ledger (`units.json`, `units.tsv`);
   progress is measured by files on disk (`merge_units.py --status`), not by memory.

## Key tradeoffs

| decision | alternative | why we chose this |
|---|---|---|
| Visual transcription by a model | Tesseract / PDF text layer | OCR layers mis-order lines and drop paragraphs silently; a vision model reads layout, figures and drop caps |
| Page images from `extract_pages.py` only | `extract_image` / raw streams | raw streams can be inverted, flipped or masked — an entire 300-page book was transcribed upside down once |
| Three fixed font families | keep original font names | readers substitute by name (e.g. Microsoft YaHei), destroying the layout |
| Facing pages, double width | single-language reflow | reflow loses figures and the verification affordance; facing pages are what reviewers actually use |
| `pgnum.tsv` table | single `printed_offset` | books with unnumbered front matter break any single offset |
| 7-page dispatch slices | whole-book dispatch | a failed slice costs 7 pages, not the book; merge accounting catches missing slices |

## What "done" means

- `check_dual.py` reports 0 failures and 0 warnings for every page.
- `glyphchk.py` reports no missing glyphs for the body and heading faces.
- `qa.py` passes: two engines agree, exactly three fonts, page pairing intact, bookmarks inside the document.
- A human has looked at ≥8 rendered pages (title, a chapter opening, figure pages, a dense text page, the last page).
- `deliver.py` wrote the PDF and the `.source.txt`, and the report states page count, size, fonts, which pages kept
  the original image and any known issues.

## Metrics this pipeline makes measurable

| metric | how |
|---|---|
| coverage | `merge_units.py --status` → done pages / total pages |
| omission risk | line-count equality per page + translation/source length ratio |
| font integrity | number of embedded families (must be 3) |
| pairing integrity | part-1 count per source page, monotonic labels |
| delivery safety | temp-copy verification + atomic replace |

## Roadmap

- Optional translation-memory cache keyed by `(source hash, target lang)` to make retranslation cheap.
- A review mode (not implemented) that renders the left and right panels at higher dpi for eyeballing.
- RTL shaping verification (Arabic/Hebrew) with a real test book.
- CI that runs the demo for `zh`, `fr`, `ja` and diffs page counts, font sets and pairing output.

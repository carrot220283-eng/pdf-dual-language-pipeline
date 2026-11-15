# pdf-dual-language-pipeline

<p align="center">
  <a href="https://github.com/carrot220283-eng/pdf-dual-language-pipeline/actions/workflows/validate.yml">
    <img alt="CI: validate" src="https://github.com/carrot220283-eng/pdf-dual-language-pipeline/actions/workflows/validate.yml/badge.svg?branch=main">
  </a>
  <img alt="License: MIT" src="https://img.shields.io/badge/license-MIT-blue">
  <img alt="Python 3.10+" src="https://img.shields.io/badge/python-3.10%2B-blue">
</p>

**Turn any PDF into a facing-page bilingual edition — translation on the left, the original page untouched on the right.**

**把任意 PDF 做成左右对照的双语版：左边译文，右边原页扫描图，一个像素都不改。**

![Chinese facing-page demo](docs/images/demo-zh-page.png)

*Same pipeline, two target scripts — Chinese (CJK typography) and French (Latin typography):*

| Chinese target | French target |
|---|---|
| ![zh](docs/images/demo-zh-figure.png) | ![fr](docs/images/demo-fr-page.png) |

*Four pages of the Chinese build, in reading order (title → spreads):*

![Chinese build walkthrough](docs/images/demo-zh.gif)

---

## English

### What it does

Scanned books, photocopies, image-only PDFs — anything that used to be "translate the text and lose the layout" —
become a **dual-language PDF**: one page per original page, translation on the left panel, the original scan on
the right panel, footer `Original page N · Translation`, bookmarks from the original chapters.

No document classification. No single-language reflow. One pipeline for every PDF.

### Why it is built this way

- **The original page is the ground truth.** The right panel is a rendered image of the source page, so a missed
  paragraph is visible at a glance — unlike a pure-text translation where omissions are silent.
- **Transcription is visual, not OCR.** A model reads the page image and rewrites it (`src/pNNNN.txt`); the PDF
  text layer is never trusted (stale OCR layers mis-order lines and silently drop paragraphs — a documented
  failure of 581 lines across 329 pages in one real project).
- **Page images come from one place.** `extract_pages.py` renders with PyMuPDF and rejects inverted scans
  (>30% of pages with <45% white pixels), because raw embedded streams may be flipped or masked.
- **Typography follows the target language**, not the source. `lang.py` decides line height, indent, justification,
  bold strategy (faux-bold stroke for CJK, real bold face for Latin) and UI strings per language.
- **Fonts are subset and renamed** (`DualBody` / `DualHead` / `DualHeadReg`). If a fourth font appears, a fallback
  font slipped in — QA fails the build instead of shipping tofu.

### What breaks (and what the pipeline does about it)

| Symptom | Real cause | Guard in the pipeline |
|---|---|---|
| Whole scan looks inverted / grey | raw embedded image stream, flipped or masked | `extract_pages.py` renders + aborts when >30% of pages are <45% white |
| Paragraphs silently missing | trusting the PDF text layer, or heuristics that "drop headings" | transcription comes from the page image; `check_dual.py` compares line counts per page |
| Tofu boxes in headings | target-script text drawn with a Latin-only face | `lang.py` routes target-script runs to the body face; `glyphchk.py` fails on a missing glyph |
| Reader substitutes a system font | fonts not subset or not renamed | three renamed subsets; `qa.py` fails if a fourth face appears |
| Text printed on top of a figure | image placed after the text flow | figures are independent blocks; QA flags >25% text/image overlap |
| Footer page numbers don't match the book | unnumbered front matter | `pgnum.tsv` (pdf → printed) beats `printed_offset`; QA accepts increasing numbers |

### Quickstart

```bash
pip install pymupdf fonttools pypdfium2

# reproduce the demo (en -> zh and en -> fr, no model needed: translations are embedded)
python examples/make_demo.py --lang zh
python examples/make_demo.py --lang fr
```

Output: `demo/deliver/handmade-paper-zh.pdf` — 5 pages (title, note, 3 content spreads), 2–3 embedded fonts, QA passed.

Verify the whole thing in one command (builds both languages in a temp dir, re-opens each PDF, runs the QA gate):

```bash
python tests/smoke.py
```

Real book:

```bash
python scripts/prep_dual.py book.pdf work/book --source-lang en --target-lang zh \
    --title "中文书名" --original-title "ORIGINAL TITLE"
python scripts/extract_pages.py --pdf book.pdf --proj work/book --dpi 200
# then transcribe pages/*.jpg -> src/*.txt and translate src -> trans (see SKILL.md §2-3)
python scripts/check_dual.py work/book
python scripts/mk_fonts_dual.py work/book
python scripts/glyphchk.py work/book
python scripts/build_dual.py work/book
python scripts/qa.py work/book --kind dual --render 12
python scripts/deliver.py work/book --kind dual --name "书名（对照版）"
```

### Pipeline

```
PDF ──extract_pages──► pages/pNNNN.jpg ──model vision──► src/pNNNN.txt ──translate──► trans/pNNNN.txt
                                                                                        │
              qa ◄── build_dual ◄── glyphchk ◄── mk_fonts_dual ◄── check_dual ◄─────────┘
               │
            deliver ──► 书名（对照版）.pdf  +  书名（对照版）.source.txt
```

Big books (≥120 pages) are split into units and dispatched in 7-page slices:
`split_units.py` → per-slice `check_dual.py` → `merge_units.py --status` → `merge_units.py`.

### Quality gates

| Gate | What it catches |
|---|---|
| `check_dual.py` | line-count drift, marker misalignment, ASCII quotes, untranslated pages, exotic characters that force font fallback |
| `mk_fonts_dual.py` + `glyphchk.py` | missing glyphs, stale subsets, fourth font |
| `build_dual.py` | continuation pages repeat the same source image; page label comes from `pgnum.tsv` when printed folios jump |
| `qa.py` | two engines disagree on page count, fonts > 3, page pairing broken, bookmark out of range, text on images, blocks outside the margin |
| `deliver.py` | re-verifies pages + fonts, copies under a temp name, `os.replace` atomically; busy file → `（修订）` copy |

### Languages

Any source → any target. Script support: Han, Kana, Hangul, Latin, Cyrillic, Greek, Arabic, Hebrew, Thai,
Devanagari. Locale files live in `assets/locales/` (`en`, `zh`, `ja`, `fr`, …); adding a language is one JSON
file plus a registry line — see `references/languages.md`.

### Repository layout

```
SKILL.md                  the agent skill (this is what an agent loads)
scripts/                  11 pipeline scripts + lang.py
references/               pipeline, pitfalls, glossary, languages
assets/                   brief template, units template, locales/
examples/make_demo.py     builds the demo book end to end
tests/smoke.py            end-to-end check (both demo languages)
docs/design.md            product rationale, tradeoffs, metrics
docs/images/              screenshots used above
```

### Limitations

- Page-image quality is the ceiling: <150 dpi scans transcribe poorly.
- Very large books need a lot of model time; the unit workflow exists to make that parallel and resumable.
- Facing pages double the width — it is a reading edition, not a print-and-fold book.

MIT licensed.

---

## 中文

### 它做什么

扫描书、影印件、纯图片 PDF——过去「翻译完就丢了版式」的东西，现在变成**双语对照 PDF**：一张原页对应一张成品页，
左栏译文、右栏原页扫描图，页脚标「原书第 N 页 · 译文」，书签按原文章节生成。

不做文档分类、不做单语重排：所有 PDF 走同一条流水线。

### 为什么这么设计

- **原页是唯一事实来源。** 右栏就是源页渲染图，漏译一段一眼就能看见；纯文本译文里漏段是静默的。
- **转写靠模型看图为重写，不是 OCR。** PDF 文字层不可信：旧 OCR 层会错行、会整段丢（真实项目里 329 页丢了 581 行）。
- **页图只从一个入口出。** `extract_pages.py` 负责渲染与亮度校验，整本反相（白占比 < 45% 的页超过 30%）直接中止，
  因为原始嵌入流可能翻转、反相、带蒙版。
- **排版跟随目标语言。** `lang.py` 决定行高、首行缩进、两端对齐、加粗策略（CJK 用描边伪粗，拉丁用真粗体字脸）和 UI 文案。
- **字体做子集并改名**（`DualBody` / `DualHead` / `DualHeadReg`）。出现第 4 个字体就说明混进了回退字体，QA 直接判失败。

### 会坏在哪（以及流水线怎么拦）

| 现象 | 真实原因 | 拦截点 |
|---|---|---|
| 整本发黑、像负片 | 原始嵌入流被翻转或带蒙版 | `extract_pages.py` 自己渲染，白占比 <45% 的页超 30% 直接中止 |
| 段落静默丢失 | 信了 PDF 文字层，或用“删标题”之类启发式 | 转写只来自页图；`check_dual.py` 逐页比行数 |
| 标题变成豆腐块 | 目标文字用只有拉丁字的字脸绘制 | `lang.py` 把目标文字路由到正文字脸；`glyphchk.py` 缺字即失败 |
| 读者端字体被替换 | 字体没子集化或没改名 | 三个改名子集；出现第 4 个字体 QA 判失败 |
| 文字压在插图上 | 图片在文字流之后才放 | 插图独立成块；QA 查 >25% 的文字/图片重叠 |
| 页脚页码与原书对不上 | 书前有未编号页 | `pgnum.tsv`（PDF→印刷页）优先于 `printed_offset`；QA 只要求递增 |

### 快速开始

```bash
pip install pymupdf fonttools pypdfium2
python examples/make_demo.py --lang zh     # 内置译文，不需要模型
```

产出 `demo/deliver/handmade-paper-zh.pdf`：5 页（封面、说明页、3 张对照页）、双栏、2–3 个内嵌字体、QA 通过。

一条命令验证整条流水线（中英两版都构建到临时目录、重新打开 PDF、跑质量门）：

```bash
python tests/smoke.py
```

真实书籍按 `SKILL.md` 的五步走：`prep_dual` → `extract_pages` → 转写/翻译 → `check_dual` + 字体 + 构建 → `qa` + `deliver`。

### 质量门

`check_dual.py`（行数、标记、标点、漏译、异常字符）→ `mk_fonts_dual.py` + `glyphchk.py`（缺字、过期子集、第 4 个字体）
→ `build_dual.py`（续页重复同一原页；页码表优先于单一偏移）→ `qa.py`（双引擎页数、字体数、页配对、书签、压图、出版心）
→ `deliver.py`（再验一次、临时名复制、原子替换、被占用则另存修订版）。

### 大书怎么办

≥120 页先写 `units.json` 拆单元（40–60 页/单元，落自然边界），`split_units.py` 生成单元骨架与台账，
按 7 页/片派工，每片回来跑 `check_dual.py <单元>`；`merge_units.py --status` 核对落盘数，
最后合并到书级目录再构建。中断会留下半成品页，重派前先查行数与 `#` 对齐。

### 语言支持

任意源语言 → 任意目标语言，覆盖汉、假名、谚文、拉丁、西里尔、希腊、阿拉伯、希伯来、泰、天城文。
新增一种语言 = 一个 `assets/locales/<lang>.json` + 在 `lang.py` 登记，详见 `references/languages.md`。

### 目录结构

见上方英文部分；`docs/design.md` 记录了产品层面的取舍（为什么不做单语重排、为什么页码要单独建表、
为什么质量门是「结构校验 + 抽检渲染」而不是自动化打分）。

MIT 协议。

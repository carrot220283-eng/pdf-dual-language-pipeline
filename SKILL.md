---
name: pdf-dual-language-pipeline
description: >-
  Use this skill to translate a PDF into a facing-page bilingual edition: the translation on the left,
  the untouched original page on the right. Any source language, any target language (CJK, Latin,
  Cyrillic, Arabic and more). It renders page images, drives a model to transcribe each page visually,
  dispatches translation work in 7-page slices, rebuilds a three-font subset, builds the PDF, runs
  structural QA and delivers atomically. Trigger words: 对照版、左右对照、双语版、翻译 PDF、扫描件翻译、
  facing-page translation, bilingual PDF, dual-language edition, translate a scanned book, side-by-side PDF.
  Not for editing an already delivered PDF, or for reflowing text into a single-language A4 book.
---

# PDF → Facing-Page Bilingual Edition

把一本 PDF（扫描件、影印件、图片型 PDF 都可以）做成**左译文 / 右原页**的对照版：右边永远是原页扫描图，
一个像素都不改；左边是同一页的译文，按目标语言排版。**不判文档类型、不做单语重排**——所有文档走同一条流水线。

| 输入 | 输出 |
|---|---|
| 任意语言 PDF，有/无文字层 | 双栏宽 PDF：左译文、右原页；页脚标注「原书第 N 页」；书签按原文章节 |

约定：`<proj>` = 单本书工程目录，`<pdf>` = 源文件，`<target>` = 目标语言代码（`zh` / `en` / `fr` / `ja` …）。

## 0. 环境

```bash
python -c "import pymupdf, fontTools, pypdfium2; print('ok')"
```

字体：正文用目标语言字体，标题用拉丁展示字体。默认从 `%WINDIR%\Fonts`（Windows）、
`/System/Library/Fonts`（macOS）、`/usr/share/fonts`（Linux）里找；也可以用 `--fonts-dir` 或
`meta.json` 的 `fonts` 字段指定。缺字体时脚本会报出具体候选名。

## 1. 建工程 + 出页图

```bash
python scripts/prep_dual.py "<pdf>" "<proj>" --source-lang en --target-lang zh \
    --title "中文书名" --original-title "ORIGINAL TITLE"
```

建出 `<proj>/{pages,src,trans,fonts,out}` 与 `meta.json`。页图**只用** `scripts/extract_pages.py` 渲染：

```bash
python scripts/extract_pages.py --pdf "<pdf>" --proj "<proj>" --dpi 200
```

它会做亮度校验：白底黑字是正常扫描；整本反相（白占比 < 45% 的页超过 30%）会直接中止，让你先修图源，
而不是把反相页当正文转写。**跑完先亲眼看一页** `pages/p0001.jpg`。

## 2. 视觉转写（模型看图重写，不是 OCR）

用 `read_image` 打开 `pages/pNNNN.jpg`，把这一页**重新打**成 `src/pNNNN.txt`。规则：

- 页眉、页脚、印刷页码**不写**；标题、正文、图注、表格文字要写。
- 章节扉页 `## 标题`（每页只写一次），单独成行的小节名 `# 标题`；编号步骤一条一行。
- 插图位置写 `[FIG] Figure 7: caption`（原文语言）；纯图页/空白页写 `[NOTE] (full-page illustration)`。
- **src/ 侧永远写源语言**，`[NOTE]` 也不例外——校验器会抓「原文侧出现目标语言文字」。
- 看不清写 `[?]`，不许猜；跨页半句两侧都加 `……`；原 PDF 的文字层**不作为转写依据**（旧 OCR 层错行是行业事故）。

## 3. 翻译

逐页写 `trans/pNNNN.txt`，**行数与 `src/` 完全一致**，标记（`##` / `#` / `[FIG]` / `[NOTE]`）逐行对齐。

- 不译：章节标题、专名、品牌、编号、字段标签（`NOTE.` / `Figure N` / `EFFECT:` 等保留原样或走 `label_map`）。
- 必译：正文、图注说明、脚注、前言、书信、广告文案。
- 术语：开工前落 `<proj>/GLOSSARY.md`（模板见 `references/glossary-template.md`），全书一种写法。
- 标点：目标语言的标准标点；CJK 目标用全角引号 `“ ”`，禁 ASCII 直引号、上标、连字 `ﬁ`、`•`、花色符号。

大书（≥120 页）先拆单元，再按 7 页/片派工：

```bash
python scripts/split_units.py "<proj>/units.json"      # 生成 U01/…、UNITS.md、units.tsv
python scripts/check_dual.py "<proj>/U01"              # 每片回来就跑，bad 必须为 0
python scripts/merge_units.py "<proj>" --status        # 看落盘进度，防漏交
python scripts/merge_units.py "<proj>"                 # 全 done 后合并到书级 src/ trans/
```

`units.json` 最少要有 `{"book": "...", "total_pages": 533, "units": [{"id": "U01", "start": 1, "end": 43}]}`；
页界以此文件为准，不要凭记忆写页范围。派工模板见 `assets/brief_template.md`。

## 4. 字体子集 + 构建

```bash
python scripts/check_dual.py "<proj>"          # 行数/标记/标点/漏译/异常字符
python scripts/mk_fonts_dual.py "<proj>"       # 三个子集：DualBody / DualHead / DualHeadReg
python scripts/glyphchk.py "<proj>"            # 译文里有没有字体没覆盖的字
python scripts/build_dual.py "<proj>"          # 左译文右原页，装不下自动续页
```

**改过任何译文都要重跑 `mk_fonts_dual.py`**，否则成品里是系统回退字体（第 4 个字体出现即为失败）。
`meta.json` 可选项：`title` / `title_original` / `author` / `subtitle` / `note` / `printed_offset` /
`pgnum_file`（`pdf<TAB>printed` 两列，处理书前未编号页）/ `columns`（1 或 2 栏）/ `fonts{body,head,head_reg}`。

## 5. 质量门与交付

```bash
python scripts/qa.py "<proj>" --kind dual --render 12
python scripts/deliver.py "<proj>" --kind dual --name "书名（对照版）"
```

`qa.py` 检查：双引擎页数一致、字体数 == 3、每原页恰好一个首页 + 递增续页、书签落点在文档内、
文字不压在图上、块不出版心、抽检渲染写到 `<proj>/qa/`。`deliver.py` 再验一次页数与字体，
复制到临时名后 `os.replace` 原子替换；被阅读器占用则另存「（修订）」，不重试。
对照版还会导出 `<name>.source.txt`（每页 `===== p.N =====`），方便对照校对。

## 6. 脚本

| 脚本 | 作用 |
|---|---|
| `scripts/prep_dual.py` | 建工程、写 `meta.json`（语言、标题、页码偏移） |
| `scripts/extract_pages.py` | 唯一的页图渲染入口 + 亮度/反相校验 |
| `scripts/split_units.py` / `merge_units.py` | 大书拆单元、派工台账、合并回书级 |
| `scripts/check_dual.py` / `unit_qa.py` | 逐页/逐单元校验（行数、标记、标点、漏译、异常字符） |
| `scripts/mk_fonts_dual.py` / `glyphchk.py` | 三个子集字体 + 缺字检查 |
| `scripts/build_dual.py` | 对照版构建（列、页码表、续页、说明页） |
| `scripts/qa.py` / `deliver.py` | 结构 QA + 原子交付 + 原文转写导出 |
| `scripts/lang.py` | 语言 profile：文字系统、排版参数、UI 文案、字体候选 |

全部脚本 `--help` 可查参数；无交互输入，可无人值守运行。新增语言只需加一个
`assets/locales/<lang>.json` 并在 `lang.py` 的 `LANG_SCRIPTS` 里登记，见 `references/languages.md`。

## 7. 写入与删除（先问用户）

- 覆盖或删除已有文件前先确认：源 PDF、`src/`、`trans/`、已交付的成品都按只读处理。
- 删除前必须先说明「删哪个、为什么、影响什么」，得到用户确认后再动手；不做批量删除。
- 需要重做时只写自己的工程目录（`out/`、`qa/`、`fonts/`）；交付只走 `deliver.py` 的「临时名 + 校验 + 原子替换」。

## 8. 坑与参考

`references/pitfalls.md` 是踩坑清单（每条都对应一次事故）：页图取原始流导致整本反相、按行判类删正文、
字体子集过期回退、页码用单一偏移错位、目录/书签偏移、汉字用拉丁字脸变豆腐块、`__pycache__` 污染仓库。

- `references/pipeline.md` — 完整流程、`meta.json` 字段、目录结构、单元派工与验收公式。
- `references/pitfalls.md` — 事故清单（现象 → 根因 → 对策）。
- `references/glossary-template.md` — 术语表与「可译/不可译」裁决模板。
- `references/languages.md` — 语言 profile、字体候选、新增语言的步骤。
- `assets/brief_template.md` — 派工给译者的任务书模板。
- `assets/units_template.json` — 大书拆单元示例。
- `docs/design.md` — 为什么这样设计（产品视角：约束、取舍、指标）。

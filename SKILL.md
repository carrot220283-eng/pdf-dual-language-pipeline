---
name: pdf-dual-language-pipeline
description: >-
  Translate a PDF into a facing-page bilingual edition: translation on the left, untouched
  original page on the right. Books are translated in full, page by page. Magazines use
  tiered selection (A full translation, B summary, C registry, D skip note) with every
  original page retained. Trigger words: 对照版、左右对照、双语版、翻译 PDF、扫描件翻译、
  杂志分级翻译、facing-page translation, bilingual PDF, translate a scanned book/magazine.
  Not for single-language reflow or editing an already delivered PDF.
---

# PDF → Facing-Page Bilingual Edition

左译文 / 右原页，右边永远是原页图，一个像素不改。**只有一个分叉：书 vs 杂志。**
书全文逐页译；杂志才分级（用户可逐刊改全文）。没有单语重排路线。

## 0. 开工确认（大白话说清成品长什么样）

- 书：全文逐页，左译文右原页。
- 杂志：A 级全文译、B 级提要、C 级登记、D 级标注跳过；**全部原页保留**，页码与原刊一致。
- 只交付成品 PDF；转写、索引等工作文件留在工程里，用户要才给。

## 1. 建工程 + 页图 + 路线判定

```bash
python scripts/prep_dual.py "<pdf>" "<proj>" --source-lang en --target-lang zh --title "..." --original-title "..."
python scripts/extract_pages.py --pdf "<pdf>" --proj "<proj>" --dpi 200   # 唯一页图入口，含反相校验
python scripts/textlayer_probe.py "<pdf>" --proj "<proj>"                # 文字层质量测试
```

转写来源由 `textlayer_probe.py` 的量化结果决定，**不由模型判断**：
抽样页字符量、乱码比例、词典命中率、阅读序全部达标，且模型抽 3 页把提取文本与页图逐行核对一致 → 提取文字层作转写；
任一不达标 → 视觉转写，文字层禁用、不参考。判定结果写入 `meta.json` 的 `route` 字段。
跑完亲眼看一页 `pages/p0001.jpg`。

## 2. 转写与翻译

视觉路线：看 `pages/pNNNN.jpg` 重写为 `src/pNNNN.txt`。提取路线：按阅读序把提取文本落成同样的 `src/` 文件（无现成脚本时由模型逐页整理，
不许整段粘贴乱序提取结果），并抽 3 页与页图核对。两条路线产出格式一致，后续流程不分叉。

- 页眉页脚印刷页码不写；标题/正文/图注/表格要写；插图 `[FIG] caption`；纯图页 `[NOTE] (full-page illustration)`。
- `src/` 永远源语言；看不清 `[?]` 不猜；跨页半句两侧加 `……`；页序可疑保留原序并标注，不擅自调序。
- `trans/pNNNN.txt` 与 `src/` 行数、标记逐行对齐。不译：标题、专名、品牌、编号、字段标签。
  必译：正文、图注、脚注、前言、书信。术语先落 `<proj>/GLOSSARY.md`，全书一种写法。
- CJK 目标全角标点，禁 ASCII 直引号、连字、花色符号等异常字符（`check_dual.py` 会抓）。

## 3. 杂志分级（仅杂志）

先逐页分级落清单，再翻译。细则见 `references/magazine-grading.md`。

| 级 | 内容 | 左页产出 |
|---|---|---|
| A | 流程、重要专栏、书评、社论 | 全文译，逐段不压缩 |
| B | 来信、杂谈、幽默、八卦 | **提要**：每篇一段话，含人名/流程名/结论，标明「提要」 |
| C | 俱乐部报告、人事消息 | **登记**：条目结构化列出（俱乐部/人名/事项） |
| D | 广告、订阅、刊头 | 标注跳过原因 |

同页混合：A 部分全文译，B/C/D 部分在左页相应位置做提要/登记/标注，右页整页保留。
合订本先按封面拆期（合刊、缺期、错位页记录在案），每期一个工程或一个单元。

## 4. 拆分派工

- 杂志 worker 封顶 2–3 期/人；书按 7–10 页/片。整卷/整本派给一人是未译事故的根源。
- 大书拆单元：`split_units.py` 生成台账，`merge_units.py --status` 防漏交，每片回来跑 `check_dual.py`。
- 省 token 靠砍附属产物和协调层，**不靠放大切片、不靠缩短译文**。B 级提要是唯一允许的缩短，且必须标明。

## 5. 构建

```bash
python scripts/check_dual.py "<proj>"     # 行数/标记/标点/漏译
python scripts/mk_fonts_dual.py "<proj>"  # 改过译文必须重跑
python scripts/glyphchk.py "<proj>"
python scripts/build_dual.py "<proj>"     # 装不下自动续页，右页重复并标注
```

## 6. 质量门（不过不报完成）

结构校验（`qa.py`：页数、字体数、书签、抽检渲染）只是必要条件。还要量化完整度：

```bash
python scripts/completeness_gate.py "<proj>"   # 译文量/原文量、段落覆盖、原页对账
```

- A 级/书籍：目标语字符 ÷ 源文字符 ≥ 门槛（英→中约 0.22，全文典型 0.28–0.33），段落无缺失。
- B 级：提要要素齐全（人名/流程名/结论）；C 级：登记条目数与原页对得上。
- 原页对账：每页归类为已译/提要/登记/标注跳过/源扫描缺页，无一页无交代。
- 抽检每册一页密集页渲染图，左页须是全文译而非提要或原文复制。`[?]` 少不是完整证据。
- 整批大面积不过门：停扩批，量化达标/未达标各多少，请用户定返工范围。

## 7. 交付、压缩、补传

- `deliver.py` 原子交付；大文件传回用户指定的文件夹，**核对目标文件夹实际份数**才报完成。
- 批量下载/上传：前台一次跑完。失败或待批准就停下报告，**绝不自动重试循环**（每次重试都可能再次弹权限卡）。
- 配额满/文件夹不存在：成品本地留存，写待上传清单（文件→目标文件夹），报「已建 N、已传 M」，不报已交付。
- 体积过大时先压缩再传：`compress_pdf.py` 降采样原页图（约小六成），页数/书签/文本层不变，抽检清晰度。
- 交付后清理页图等中间文件（保留 `src/`、`trans/`），防本地磁盘配额爆掉。

## 8. 参考

- `references/pipeline.md` — 完整流程、`meta.json` 字段、派工验收公式
- `references/magazine-grading.md` — 分级细则、提要/登记格式、拆期规则
- `references/pitfalls.md` — 事故清单（现象 → 根因 → 对策）
- `references/languages.md` / `references/glossary-template.md` — 语言 profile、术语表

规则冲突时以本文件为准，assets/ 与 references/ 模板只是执行副本，发现不一致按本文件执行并报告。

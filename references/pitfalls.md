# Pitfalls — every item is a real failure

Read this before a production run. Grouped by stage; each entry is 现象 → 根因 → 对策.

## A. Page images

1. **整本反相**：用 `extract_image` / `Pixmap(doc, xref)` 拿原始流，拿到的是未应用变换的图。
   → 只用 `extract_pages.py`；它按白占比拦反相页（<45% 白的页超过 30% 就中止）。
2. **图被压缩成糊字**：有人为了文件小把页图压到 100 dpi / JPEG 50。转写的天花板就是页图质量。
   → 默认 200 dpi、JPEG q92；小于 150 dpi 的源直接告诉用户重扫。
3. **页图重名覆盖**：多本书共用一个 `pages/`。→ 一书一工程，`<proj>` 不复用。

## B. Transcription / translation

4. **用 PDF 文字层当转写依据**：旧 OCR 层会错行、会把图注混进正文，实测一本书 329 页丢了 581 行。
   → 文字层只用于结构勘察和专名核对，转写只看页图。
5. **漏段**：纯文本译文里漏一段没人看得出来。→ 对照版右栏就是原页；另外 `check_dual.py` 比对行数与长度比。
6. **猜字**：看不清就编。→ `[?]`，让用户决定；交付前把 `[?]` 数量写进报告。
7. **原文侧写目标语言**：`[NOTE]` 常被顺手翻译成目标语言，校验时行数对但语义错位。
   → `check_dual.py` / `merge_units.py` / `unit_qa.py` 都会抓「source 侧出现目标语言文字」。
8. **同文字系统误报**（en→fr）：两者都是拉丁字母，按字符集判「未翻译」永远为真。
   → `same_script` 时关闭「目标语言文字出现在原文侧」的检查，只保留长度比与行数检查。
9. **术语漂移**：并行译者把同一个词译成两种写法。→ 开工前落 `GLOSSARY.md`，收尾做全局术语扫描。
10. **ASCII 引号 / 上标 / 连字**：`"`、`²`、`ﬁ` 会在子集字体里缺字或破坏 CJK 排版。
    → 校验器拦；报告里说明「已统一全角引号」。

## C. Typography / fonts

11. **汉字用拉丁字脸**：整行豆腐块。→ 目标语言文字用 body 字脸；拉丁目标反过来，标题一律用展示字脸。
12. **字体子集过期**：改了译文没重跑 `mk_fonts_dual.py`，成品里混进系统回退字体（第 4 个字体）。
    → 改译文 ⇒ 重跑 mk_fonts；`qa.py` 字体数不等于设计值即失败。
13. **伪粗体画两遍**：把文字画两次加粗，复制出来是重复字符。→ CJK 用 `render_mode=2` 描边，`border_width ≈ fs×0.003`。
14. **字体名没改**：阅读器按名字替换成 Microsoft YaHei 之类的系统字体，版式全变。
    → 子集后改 nameID 1/3/4/6/16/17/21/22/25（`DualBody` / `DualHead` / `DualHeadReg`）。
15. **缺字只在渲染时才发现**：`glyphchk.py` 先查 cmap；缺字就补字符或换字体，不要等 QA 抽检。

## D. Layout

16. **一端对齐当两端对齐**：没有禁则的 justify 会把标点挤到行首。→ `wrap_atoms` 做禁则修复，
    空格弹性 ≤1.2×，CJK 字间距 ≤0.4em。
17. **中文标题字号变小**：为了塞进一行缩字号是硬禁止。→ 允许换行，允许续页。
18. **续页不复原页**：续页右侧空白，读者无法对照。→ 续页重复同一张原页，页脚加 `译文 N`。
19. **页码用单一偏移**：书前有未编号页时全错。→ `pgnum.tsv` 表 > `printed_offset` > 页序。
20. **书签/目录偏移**：dry pass 与 real pass 页数不一致导致 +2 偏移。→ 书签用与正文同一套相对页公式，构建后抽 3 条验证。
21. **文字压图**：图片当背景 + 文本框覆盖，转写一改就露馅。→ 图片独立成块，文字永远在图片之外。

## E. Engineering

22. **PowerShell 内联 python 做多行替换**：引号必炸（实测 ≥5 次）。→ 补丁写独立 `.py` 文件或直接编辑文件。
23. **控制台 GBK 乱码**：中文输出变 `??`，误判成 bug。→ 脚本统一 `sys.stdout.reconfigure(encoding="utf-8")`，或写 UTF-8 日志。
24. **BOM 破坏 JSON**：`Set-Content -Encoding UTF8` 会写 `EF BB BF`，`json.load` 直接报错。
    → 读配置一律 `encoding="utf-8-sig"`；写文件用 `UTF8Encoding($false)`。
25. **`__pycache__` 进仓库**：脚本互相 import 会生成 `.pyc`。→ import 前 `sys.dont_write_bytecode = True`；`.gitignore` 兜底。
26. **`--limit` 之类的调试参数被静默忽略**：以为跑了全量。→ 开头打印「实际处理页数」。
27. **直接写交付路径**：构建中断 = 交付文件损坏。→ 构建到 `out/`，`deliver.py` 原子替换。
28. **文件被占用就重试**：Windows 上会一直失败。→ 另存「（修订）」并告知用户。

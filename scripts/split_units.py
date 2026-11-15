# -*- coding: utf-8 -*-
r"""Turn a book's units.json into per-unit working directories and ledgers.

A "unit" is the smallest self-contained assignment a translator can own:

    <proj>/<UNIT>/src/    pNNNN.txt   vision transcription (global PDF page no.)
    <proj>/<UNIT>/trans/  pNNNN.txt   Chinese translation, same line structure
    <proj>/<UNIT>/UNIT.md             scope + rules pointer for that unit

Page images are NOT duplicated: every unit reads <proj>/pages/pNNNN.jpg.
After all units are done, merge_units.py collects them into <proj>/src and
<proj>/trans, and build_dual.py produces ONE complete facing-page PDF.

units.json (authored by the lead, not generated):

    {"book": "rice", "title": "...", "source_pdf": "books/rice.pdf",
     "total_pages": 533, "printed_offset": -11,
     "units": [{"id": "R01", "start": 1, "end": 43, "section": "..."}, ...]}

Coverage must be exact, gapless and ordered: 1..total_pages, no overlaps.

Usage:
    python split_units.py "<proj>/units.json"
    python split_units.py "<proj>/units.json" --force   # rewrite existing UNIT.md
"""
import argparse
import io
import json
import os
import sys

HEADER = ("unit_id\tstart\tend\tn_pages\tprinted_start\tprinted_end\tsection\tstatus"
          "\tsrc_files\ttrans_files\tcheck\n")
BATCH = 7          # pages per dispatch slice


def _utf8_stdout():
    for stream in (sys.stdout, sys.stderr):
        try:
            stream.reconfigure(encoding="utf-8", errors="replace")
        except Exception:
            pass


def validate(cfg):
    total = int(cfg["total_pages"])
    cursor = 1
    for u in cfg["units"]:
        if int(u["start"]) != cursor:
            raise SystemExit("coverage error: %s starts at %d, expected %d"
                             % (u["id"], int(u["start"]), cursor))
        if int(u["end"]) < int(u["start"]) or int(u["end"]) > total:
            raise SystemExit("range error: %s %d-%d" % (u["id"], u["start"], u["end"]))
        cursor = int(u["end"]) + 1
    if cursor - 1 != total:
        raise SystemExit("coverage error: last page %d, expected %d" % (cursor - 1, total))
    ids = [u["id"] for u in cfg["units"]]
    if len(set(ids)) != len(ids):
        raise SystemExit("duplicate unit ids: %s" % ids)
    for u in cfg["units"]:
        if not str(u["id"]).replace("-", "").replace("_", "").isalnum():
            raise SystemExit("unit id must be alphanumeric: %r" % u["id"])


def slices(start, end, step=BATCH):
    out, b = [], start
    while b <= end:
        out.append("%d-%d" % (b, min(b + step - 1, end)))
        b += step
    return out


def unit_md(cfg, u, proj, batch):
    n = int(u["end"]) - int(u["start"]) + 1
    off = int(cfg.get("printed_offset") or 0)
    if off:
        ps, pe = int(u["start"]) + off, int(u["end"]) + off
        pnote = ("罗马数字页 / 无统一印刷页码" if ps < 1
                 else "%d–%d（offset %+d）" % (ps, pe, off))
    else:
        pnote = "见页眉，单元内不强制映射"
    return "\n".join([
        "# %s · %s" % (u["id"], u["section"]),
        "",
        "- PDF 页范围：**p%04d–p%04d**（%d 页）" % (u["start"], u["end"], n),
        "- 原书印刷页码：%s" % pnote,
        "- 页图目录：`%s`（**不要复制页图，不要改页图**）" % os.path.join(proj, "pages"),
        "- 书级规范：`%s`（开工必读）" % os.path.join(proj, "BRIEF.md"),
        "- 通用规范：`%s`" % os.path.join(proj, "GUIDE.md"),
        "",
        "## 派工片（%d 页/片）" % BATCH,
        "",
        " · ".join(batch),
        "",
        "## 产物",
        "",
        "- `src\\pNNNN.txt` — 英文转写（页号用**全书 PDF 页号**，不是单元内序号）",
        "- `trans\\pNNNN.txt` — 中文译文，行数与 `#` 结构与 src 完全一致",
        "",
        "## 自检",
        "",
        "```",
        'python scripts/check_dual.py "%s"' % os.path.join(proj, u["id"]),
        "```",
        "",
        "要求本单元 %d 页全 OK、汇总 `bad=0`。只写本单元页号的文件。" % n,
        "",
        "## 状态",
        "",
        "pending → in_progress → done（由 `UNITS.md` 台账跟踪）",
        "",
    ])


def main(argv=None):
    _utf8_stdout()
    ap = argparse.ArgumentParser(
        prog="split_units.py",
        description="Create per-unit folders, UNIT.md, UNITS.md and units.tsv from units.json.")
    ap.add_argument("config", help="path to <proj>/units.json")
    ap.add_argument("--force", action="store_true", help="overwrite existing UNIT.md files")
    ap.add_argument("--src-dir", default="src", help="transcription folder name (default src)")
    args = ap.parse_args(argv)

    cfg = json.load(io.open(args.config, encoding="utf-8"))
    validate(cfg)
    proj = os.path.dirname(os.path.abspath(args.config))
    total, units = int(cfg["total_pages"]), cfg["units"]
    off = int(cfg.get("printed_offset") or 0)

    written = 0
    for u in units:
        udir = os.path.join(proj, u["id"])
        for sub in (args.src_dir, "trans"):
            os.makedirs(os.path.join(udir, sub), exist_ok=True)
        batch = slices(int(u["start"]), int(u["end"]))
        path = os.path.join(udir, "UNIT.md")
        if args.force or not os.path.exists(path):
            io.open(path, "w", encoding="utf-8", newline="\n").write(
                unit_md(cfg, u, proj, batch) + "\n")
            written += 1

    with io.open(os.path.join(proj, "units.tsv"), "w", encoding="utf-8", newline="\n") as f:
        f.write(HEADER)
        for u in units:
            ps, pe = int(u["start"]) + off, int(u["end"]) + off
            f.write("%s\t%d\t%d\t%d\t%s\t%s\t%s\tpending\t0\t0\t-\n" % (
                u["id"], u["start"], u["end"], int(u["end"]) - int(u["start"]) + 1,
                ps if off and ps > 0 else "", pe if off and pe > 0 else "", u["section"]))

    sizes = [int(u["end"]) - int(u["start"]) + 1 for u in units]
    md = [
        "# %s · 拆分单元台账" % (cfg.get("title") or cfg.get("book") or ""),
        "",
        "> 由 `scripts/split_units.py` 生成。改单元划分请改 `units.json` 后重跑。",
        "> 状态更新：`python scripts/merge_units.py \"<proj>\" --status`",
        "",
        "- 全书 PDF 页数：**%d**；单元数：**%d**；单元页数：%d–%d" % (
            total, len(units), min(sizes), max(sizes)),
        "- 页图：`pages/pNNNN.jpg`（由 `extract_pages.py` 渲染并通过亮度校验）",
        "- 单元产物：`<ID>/%s/`、`<ID>/trans/`；页号一律用全书 PDF 页号" % args.src_dir,
        "- 整合：`python scripts/merge_units.py \"<proj>\"` → 书级 `%s/`、`trans/`"
        " → `build_dual.py` → 一本完整对照版" % args.src_dir,
        "",
        "| 单元 | PDF 页 | 页数 | 分部 | 派工片数 | 状态 | 进度 |",
        "|---|---|---|---|---|---|---|",
    ]
    for u in units:
        n = int(u["end"]) - int(u["start"]) + 1
        md.append("| %s | p%04d–p%04d | %d | %s | %d | pending | 0/%d |" % (
            u["id"], int(u["start"]), int(u["end"]), n, u["section"],
            (n + BATCH - 1) // BATCH, n))
    md += ["", "## 执行顺序", "",
           "按单元 ID 顺序推进；每单元完成后在台账登记 `done`。",
           "一个或多个单元可并行派工，但**不同单元不得写同一页号的文件**。", ""]
    io.open(os.path.join(proj, "UNITS.md"), "w", encoding="utf-8", newline="\n").write(
        "\n".join(md))

    print("book=%s  total=%d  units=%d  sizes=%d..%d"
          % (cfg.get("book"), total, len(units), min(sizes), max(sizes)))
    print("wrote: UNITS.md, units.tsv, %d UNIT.md (forced=%s)"
          % (written, bool(args.force)))
    return 0


if __name__ == "__main__":
    sys.exit(main())

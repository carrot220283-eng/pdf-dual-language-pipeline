# -*- coding: utf-8 -*-
r"""Build a tiny demo book and run the whole pipeline on it.

    python examples/make_demo.py --lang zh      # English -> Chinese
    python examples/make_demo.py --lang fr      # English -> French
    python examples/make_demo.py --lang zh --keep   # keep the intermediate project

Two target languages ship in the demo (zh = CJK typography, fr = Latin
typography). Any other language needs only a locale file plus a font mapping -
see references/languages.md.

The demo text is original (no third-party rights), 3 pages, with a heading
hierarchy, a figure marker and a note page. It runs the real CLI, one command
per pipeline stage, so the console output doubles as the expected log.
"""
import argparse
import io
import json
import os
import shutil
import subprocess
import sys

import pymupdf

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
SCRIPTS = os.path.join(ROOT, "scripts")

PAGES = [
    [
        ("##", "A SHORT GUIDE TO HANDMADE PAPER",
         "手工纸简明指南", "Petit guide du papier fait main"),
        ("", "Paper is older than every machine that now makes it. This guide is about the "
             "moment before the machine: a vat, a screen, and a pair of hands.",
         "纸比如今所有造纸机器都古老。这本小册子讲的是机器出现之前的那一刻：一个水槽、一张帘子、一双手。",
         "Le papier est plus ancien que toutes les machines qui le fabriquent aujourd'hui. "
         "Ce guide parle du moment d'avant la machine : une cuve, un tamis, deux mains."),
        ("", "The method has barely changed in two thousand years, and that is the point. "
             "A sheet made this way holds the marks of its making - the couching of the pulp, "
             "the shadow of the screen, the deckle edge.",
         "两千年来，这个方法几乎没有变过，而这正是关键。这样造出的纸保留着制作过程的痕迹——纸浆的沉积、"
         "帘子的影子、毛边。",
         "La méthode n'a presque pas changé en deux mille ans, et c'est bien le propos. "
         "Une feuille ainsi faite garde les marques de sa fabrication : le dépôt de la pâte, "
         "l'ombre du tamis, la barbe de la feuille."),
    ],
    [
        ("#", "The Vat and the Screen",
         "水槽与帘子", "La cuve et le tamis"),
        ("", "Fill the vat with water and add the pulp a handful at a time. Stir it slowly: "
             "air bubbles are the enemy of an even sheet.",
         "在水槽里装满水，一把一把地加入纸浆。慢慢搅动：气泡是均匀纸页的敌人。",
         "Remplissez la cuve d'eau et ajoutez la pâte une poignée à la fois. Remuez lentement : "
         "les bulles d'air sont l'ennemie d'une feuille régulière."),
        ("", "Dip the screen at an angle, lift it flat, and let the water drain through the "
             "mesh. The fibres settle in the direction of the flow, which is why a handmade "
             "sheet is stronger one way than the other.",
         "以一定角度把帘子浸入，再水平抬起，让水从网眼中滤出。纤维顺着水流方向沉积，所以手工纸"
         "纵向比横向更结实。",
         "Plongez le tamis en biais, relevez-le à plat et laissez l'eau s'écouler à travers la "
         "toile. Les fibres se déposent dans le sens du courant : c'est pourquoi une feuille "
         "faite main est plus résistante dans un sens que dans l'autre."),
        ("[FIG]", "Figure 1: dipping the screen at an angle",
         "图 1：以一定角度浸入帘子", "Figure 1 : plonger le tamis en biais"),
    ],
    [
        ("#", "Drying and Sizing",
         "干燥与施胶", "Séchage et collage"),
        ("", "Couching is the quiet step nobody photographs: the wet sheet is turned out onto "
             "felt, one on top of another, until the stack is heavy enough to press.",
         "揭纸是最安静、也最少被拍到的一步：把湿纸页翻到毛毡上，一层层摞起来，直到纸垛重到可以压。",
         "Le couchage est l'étape discrète que personne ne photographie : la feuille humide est "
         "retournée sur du feutre, l'une sur l'autre, jusqu'à ce que la pile soit assez lourde "
         "pour être pressée."),
        ("", "Sizing decides whether ink sits on the surface or sinks into the fibre. Gelatin "
             "is the old answer, and it is still the best one for a pen.",
         "施胶决定墨是停在纸面还是渗入纤维。明胶是古老的答案，对钢笔来说至今仍是最好的。",
         "Le collage décide si l'encre reste en surface ou pénètre dans la fibre. La gélatine "
         "est l'ancienne réponse, et reste la meilleure pour la plume."),
        ("[NOTE]", "(A full-page illustration follows in the printed original.)",
         "（原书此页为整页插图。）", "(L'original comporte ici une illustration pleine page.)"),
        ("", "A sheet that has dried too fast will cockle; one that has dried too slowly will "
             "smell of the vat for years.",
         "干得太快的纸会起皱；干得太慢的纸，许多年都带着水槽的气味。",
         "Une feuille séchée trop vite se gondole ; une feuille séchée trop lentement garde "
         "pendant des années l'odeur de la cuve."),
    ],
]

COL_W, COL_H, MARGIN = 612, 792, 64
FS, LH = 11.5, 16.0


def build_source_pdf(path):
    doc = pymupdf.open()
    for page_no, page in enumerate(PAGES, 1):
        page_obj = doc.new_page(width=COL_W, height=COL_H)
        y = MARGIN
        for kind, text, _zh, _fr in page:
            if kind in ("##", "#"):
                size = 21 if kind == "##" else 14
                page_obj.insert_text((MARGIN, y + size), text, fontname="times-bold",
                                     fontsize=size)
                y += size * 2.0
            elif kind == "[FIG]":
                box = pymupdf.Rect(MARGIN, y, COL_W - MARGIN, y + 150)
                page_obj.draw_rect(box, color=(0.6, 0.6, 0.6), fill=(0.93, 0.93, 0.9))
                page_obj.insert_text((MARGIN + 18, y + 82), "screened frame",
                                     fontname="times-italic", fontsize=13)
                y += 168
                page_obj.insert_text((MARGIN, y), text, fontsize=9.5, color=(0.35, 0.35, 0.35))
                y += 24
            else:
                rect = pymupdf.Rect(MARGIN, y, COL_W - MARGIN, COL_H - MARGIN)
                spare = page_obj.insert_textbox(rect, text, fontname="times-roman",
                                                fontsize=FS, lineheight=1.4)
                lines = max(1, int((len(text) / 78.0) + 1))
                y += lines * LH + 10
        page_obj.insert_text((COL_W / 2 - 12, COL_H - 34), "%d" % page_no, fontsize=9)
    doc.save(path)
    doc.close()


def run(cmd, cwd):
    print("\n$ %s" % " ".join(cmd))
    proc = subprocess.run(cmd, cwd=cwd)
    if proc.returncode != 0:
        raise SystemExit("command failed (%d): %s" % (proc.returncode, " ".join(cmd)))


def main(argv=None):
    ap = argparse.ArgumentParser(prog="make_demo.py",
                                 description="Build a 3-page demo book and run the full pipeline.")
    ap.add_argument("--lang", default="zh", choices=["zh", "fr"],
                    help="target language of the demo (zh = CJK, fr = Latin; default zh)")
    ap.add_argument("--out", default=None, help="demo folder (default <repo>/demo)")
    ap.add_argument("--keep", action="store_true", help="keep the project folder after the build")
    args = ap.parse_args(argv)

    demo = os.path.abspath(args.out or os.path.join(ROOT, "demo"))
    os.makedirs(demo, exist_ok=True)
    pdf = os.path.join(demo, "handmade-paper.pdf")
    build_source_pdf(pdf)
    print("source : %s (%d pages)" % (pdf, len(PAGES)))

    proj = os.path.join(demo, "project-%s" % args.lang)
    if os.path.isdir(proj):
        shutil.rmtree(proj)          # rebuild only this language, keep the others
    py = sys.executable
    run([py, os.path.join(SCRIPTS, "prep_dual.py"), pdf, proj,
         "--source-lang", "en", "--target-lang", args.lang,
         "--title", PAGES[0][0][2 if args.lang == "zh" else 3],
         "--original-title", PAGES[0][0][1]], ROOT)

    # The demo ships hand-written transcriptions/translations, so the pipeline
    # can be exercised without a model in the loop.
    for i, page in enumerate(PAGES, 1):
        src_lines, dst_lines = [], []
        for kind, text, zh, fr in page:
            target = zh if args.lang == "zh" else fr
            src_lines.append("%s %s" % (kind, text) if kind else text)
            dst_lines.append("%s %s" % (kind, target) if kind else target)
        for name, lines in (("src", src_lines), ("trans", dst_lines)):
            path = os.path.join(proj, name, "p%04d.txt" % i)
            io.open(path, "w", encoding="utf-8", newline="\n").write("\n".join(lines) + "\n")

    run([py, os.path.join(SCRIPTS, "check_dual.py"), proj], ROOT)
    run([py, os.path.join(SCRIPTS, "mk_fonts_dual.py"), proj], ROOT)
    run([py, os.path.join(SCRIPTS, "glyphchk.py"), proj], ROOT)
    run([py, os.path.join(SCRIPTS, "build_dual.py"), proj], ROOT)
    run([py, os.path.join(SCRIPTS, "qa.py"), proj, "--kind", "dual"], ROOT)
    run([py, os.path.join(SCRIPTS, "deliver.py"), proj, "--kind", "dual",
         "--name", "handmade-paper-%s" % args.lang, "--dest", os.path.join(demo, "deliver")], ROOT)

    print("\nDONE. PDF: %s" % os.path.join(demo, "deliver", "handmade-paper-%s.pdf" % args.lang))
    print("Open it next to %s and compare the two sides." % os.path.basename(pdf))
    if not args.keep:
        print("(project kept at %s - delete it, or pass --keep to silence this)" % proj)
    return 0


if __name__ == "__main__":
    sys.exit(main())

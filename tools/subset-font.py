#!/usr/bin/env python3
"""Subset Noto Sans CJK to the characters actually used by the translation.

Reads all zh columns from i18n/strings.tsv, collects distinct non-ASCII
characters, adds a reserved set (punctuation that future translations may
use) plus ASCII printable, and writes a subset OTF to
src/bin/assets/NotoSansCJKsc-subset.otf.

Re-run whenever the translation gains new characters (the build checks
for missing glyphs and fails loudly if the font is stale).

Usage:
    python3 tools/subset-font.py [--check-only]
    --check-only: report which zh characters are missing from the
                  current subset font, without rewriting it.

Requires: fontTools (pip install fonttools) and a Noto Sans CJK font.
Source font: /usr/share/fonts/opentype/noto/NotoSansCJK-Regular.ttc
(falls back to NotoSansCJK-Bold.ttc / NotoSerifCJK-Regular.ttc if needed).
"""
import argparse
import csv
import os
import sys

SRC_FONT_CANDIDATES = [
    "/usr/share/fonts/opentype/noto/NotoSansCJK-Regular.ttc",
    "/usr/share/fonts/opentype/noto/NotoSansCJK-Bold.ttc",
    "/usr/share/fonts/opentype/noto/NotoSerifCJK-Regular.ttc",
]

# Punctuation / symbols future translations may introduce.
RESERVED = set("。、…—「」『』《》〈〉〔〕·～")

OUT_PATH = os.path.join(
    os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
    "src", "bin", "assets", "NotoSansCJKsc-subset.otf",
)
TSV_PATH = os.path.join(
    os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
    "i18n", "strings.tsv",
)


def collect_chars():
    chars = set()
    with open(TSV_PATH, encoding="utf-8") as f:
        for row in csv.DictReader(f, delimiter="\t"):
            zh = row.get("zh", "") or ""
            for ch in zh:
                if ord(ch) > 127:
                    chars.add(ch)
    # Per-file overrides also carry real translations used in the game
    # (e.g. S1683 "up" -> "上" in Recordings.c). Include their zh chars.
    overrides_path = os.path.join(
        os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
        "i18n", "overrides.tsv",
    )
    if os.path.exists(overrides_path):
        with open(overrides_path, encoding="utf-8") as f:
            for row in csv.DictReader(f, delimiter="\t"):
                zh = row.get("zh", "") or ""
                for ch in zh:
                    if ord(ch) > 127:
                        chars.add(ch)
    chars |= RESERVED
    for i in range(0x20, 0x7F):  # ASCII printable, for safety
        chars.add(chr(i))
    return chars


def find_source_font():
    for path in SRC_FONT_CANDIDATES:
        if os.path.exists(path):
            return path
    return None


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--check-only", action="store_true")
    args = ap.parse_args()

    chars = collect_chars()
    print(f"characters needed: {len(chars)}")

    if args.check_only:
        if not os.path.exists(OUT_PATH):
            print(f"MISSING: subset font not found: {OUT_PATH}")
            return 1
        from fontTools.ttLib import TTFont
        cmap = TTFont(OUT_PATH).getBestCmap()
        missing = sorted(c for c in chars if ord(c) not in cmap)
        if missing:
            print(f"MISSING GLYPHS ({len(missing)}): {''.join(missing)}")
            return 1
        print("OK: all characters present in subset font.")
        return 0

    src = find_source_font()
    if not src:
        print("ERROR: no Noto Sans CJK source font found. Tried:")
        for p in SRC_FONT_CANDIDATES:
            print("  ", p)
        return 1

    from fontTools import subset
    from fontTools.ttLib import TTFont

    options = subset.Options()
    options.layout_features = ["kern", "liga"]
    options.hinting = False
    options.desubroutinize = True
    options.name_IDs = ["*"]
    options.notdef_outline = True
    options.recalc_bounds = True

    font = TTFont(src, fontNumber=0)
    sub = subset.Subsetter(options)
    sub.populate(text="".join(sorted(chars)))
    sub.subset(font)
    os.makedirs(os.path.dirname(OUT_PATH), exist_ok=True)
    font.save(OUT_PATH)
    print(f"wrote {OUT_PATH} ({os.path.getsize(OUT_PATH)} bytes)")
    return 0


if __name__ == "__main__":
    sys.exit(main())

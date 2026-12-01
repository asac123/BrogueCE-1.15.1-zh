#!/usr/bin/env python3
"""Extract C string literals from Brogue CE 1.15.1 source into a translation table.

Usage: python3 extract-strings.py [src_root] [out_tsv]
Defaults: src_root = ../src, out_tsv = ../i18n/strings.tsv

Output TSV columns:
  id, source, files, category, reason, in_windows_build, occurrences, zh, notes

Approach: a small state-machine C tokenizer (normal / string / char /
line-comment / block-comment). Only double-quoted literals found in the
normal state are extracted. Adjacent literals separated only by whitespace
or comments ("a" "b") are merged into one logical string, as C does.
Non-player-facing strings are kept but marked category=skip; nothing is
silently dropped.
"""
import os
import re
import sys
import csv
from collections import Counter

SRC_ROOT = sys.argv[1] if len(sys.argv) > 1 else os.path.join(
    os.path.dirname(os.path.abspath(__file__)), "..", "src")
OUT_TSV = sys.argv[2] if len(sys.argv) > 2 else os.path.join(
    os.path.dirname(os.path.abspath(__file__)), "..", "i18n", "strings.tsv")

WINDOWS_BUILD = {
    "src/brogue/Architect.c", "src/brogue/Buttons.c", "src/brogue/Combat.c",
    "src/brogue/Dijkstra.c", "src/brogue/Globals.c", "src/brogue/GlobalsBase.c",
    "src/brogue/Grid.c", "src/brogue/IO.c", "src/brogue/Items.c",
    "src/brogue/Light.c", "src/brogue/MainMenu.c", "src/brogue/Math.c",
    "src/brogue/Monsters.c", "src/brogue/Movement.c", "src/brogue/PowerTables.c",
    "src/brogue/Recordings.c", "src/brogue/RogueMain.c", "src/brogue/SeedCatalog.c",
    "src/brogue/Time.c", "src/brogue/Utilities.c", "src/brogue/Wizard.c",
    "src/platform/main.c", "src/platform/platformdependent.c",
    "src/platform/sdl2-platform.c", "src/platform/tiles.c",
    "src/platform/term.c", "src/variants/GlobalsBrogue.c",
}


def scan_file(text):
    """Yield (string_value, start_line, end_line) for each logical string
    literal (adjacent literals merged)."""
    i = 0
    n = len(text)
    line = 1
    results = []
    # pending: list of (value, start_line) for a concatenation chain
    pending = None  # (parts, start_line)

    def flush_pending(end_line):
        nonlocal pending
        if pending is not None:
            parts, start_line = pending
            results.append(("".join(parts), start_line, end_line))
            pending = None

    while i < n:
        c = text[i]
        if c == "\n":
            line += 1
            i += 1
            continue
        if c == "/" and i + 1 < n and text[i + 1] == "/":
            # line comment: skip to end of line; ends a concat chain
            flush_pending(line)
            j = text.find("\n", i)
            i = n if j == -1 else j
            continue
        if c == "/" and i + 1 < n and text[i + 1] == "*":
            # block comment: skip to */
            flush_pending(line)
            j = text.find("*/", i + 2)
            if j == -1:
                break
            line += text.count("\n", i, j + 2)
            i = j + 2
            continue
        if c == "'":
            # char literal: skip to closing ' (handle escapes)
            flush_pending(line)
            i += 1
            while i < n and text[i] != "'":
                if text[i] == "\\":
                    i += 1
                if text[i] == "\n":
                    line += 1
                i += 1
            i += 1
            continue
        if c == '"':
            # string literal: read until closing " (handle escapes)
            start_line = line
            i += 1
            buf = []
            while i < n and text[i] != '"':
                if text[i] == "\\" and i + 1 < n:
                    nxt = text[i + 1]
                    mapping = {"n": "\n", "t": "\t", "r": "\r", "\\": "\\",
                               '"': '"', "'": "'", "0": "\0", "a": "\a",
                               "b": "\b", "f": "\f", "v": "\v"}
                    if nxt in mapping:
                        buf.append(mapping[nxt])
                        i += 2
                    elif nxt == "x":
                        m = re.match(r"x([0-9a-fA-F]{1,2})", text[i + 1:])
                        if m:
                            buf.append(chr(int(m.group(1), 16)))
                            i += 2 + len(m.group(1))
                        else:
                            buf.append("\\")
                            i += 1
                    else:
                        # unknown escape: keep backslash + char as-is
                        buf.append("\\")
                        buf.append(nxt)
                        i += 2
                    continue
                if text[i] == "\n":
                    line += 1
                buf.append(text[i])
                i += 1
            i += 1  # skip closing quote
            value = "".join(buf)
            if pending is not None:
                pending[0].append(value)
            else:
                pending = ([value], start_line)
            # Look ahead: if only whitespace/comments follow before the next
            # token, the chain may continue; otherwise flush now. We peek by
            # scanning forward over whitespace/comments.
            j = i
            lj = line
            while j < n:
                cj = text[j]
                if cj in " \t\r\n":
                    if cj == "\n":
                        lj += 1
                    j += 1
                    continue
                if text[j:j + 2] == "//":
                    k = text.find("\n", j)
                    j = n if k == -1 else k
                    continue
                if text[j:j + 2] == "/*":
                    k = text.find("*/", j + 2)
                    if k == -1:
                        j = n
                    else:
                        lj += text.count("\n", j, k + 2)
                        j = k + 2
                    continue
                break
            if j < n and text[j] == '"':
                # adjacent literal: continue the chain (don't flush)
                i = j
                line = lj
                continue
            else:
                flush_pending(line)
            continue
        # any other token char: ends a concat chain
        flush_pending(line)
        i += 1

    flush_pending(line)
    return results


def classify(src, relpath):
    if not src or not src.strip():
        return "skip", "empty/whitespace"
    # English morphology markers: plural "s", "an" marker "n", capitalisation
    # "R"/" r". All occurrences are %-fill-ins for English grammar, so in
    # Chinese they translate to the empty string. Classified as message
    # (translatable) so they are not lost in skip; zh is "" with a note.
    if src in ("s", "n", " r", "R"):
        return "message", "english morphology marker"
    if len(src.strip()) <= 1:
        return "skip", "single char"
    # ASCII art (Brogue logo banners): mostly # | / \ _ space .
    if len(src) >= 100:
        art = sum(1 for ch in src if ch in "#|/_\\ .")
        if art / len(src) > 0.75:
            return "skip", "ascii art"
    # Bare CLI flags (no description): not translated
    if re.fullmatch(r"--?[a-zA-Z0-9][a-zA-Z0-9\-]*", src.strip()):
        return "skip", "cli flag"
    if re.search(r"[\\/][\w.\-]*\.(c|h|txt|png|bin|exe|bat|ttf|dat|sav|log)\b", src):
        return "skip", "file path"
    if re.match(r"^https?://", src) or re.match(r"^[\w.\-]+://", src):
        return "skip", "url"
    if re.match(r"^[\w.\-/\\]+$", src) and ("/" in src or "\\" in src or src.endswith((".c", ".h", ".txt"))):
        return "skip", "path-like"
    if re.fullmatch(r"(%[#0\- +]*\d*(?:\.\d+)?[diouxXeEfFgGaAcspn%])+", src.strip()):
        return "skip", "format-only"
    if re.fullmatch(r"[\d.,%\-+ ]+", src.strip()):
        return "skip", "numeric"
    if re.fullmatch(r"[A-Z][A-Z0-9_ ]+", src.strip()):
        return "skip", "constant-name"
    if relpath.startswith("src/platform/"):
        return "platform", "platform file"
    base = os.path.basename(relpath)
    if base in ("Globals.c", "GlobalsBase.c", "GlobalsBrogue.c", "Items.c", "PowerTables.c"):
        return "data", "game data table"
    if base in ("MainMenu.c", "Buttons.c", "IO.c"):
        return "ui", "menu/ui text"
    return "message", "game message"


def main():
    c_files = []
    for root, dirs, files in os.walk(SRC_ROOT):
        dirs[:] = [d for d in dirs if d not in ("test", "tools", ".git")]
        for f in sorted(files):
            if f.endswith(".c"):
                c_files.append(os.path.join(root, f))

    found = {}
    total_literals = 0
    for path in sorted(c_files):
        rel = os.path.relpath(path, SRC_ROOT)
        with open(path, "r", encoding="utf-8", errors="replace") as fh:
            text = fh.read()
        for value, start_line, _end in scan_file(text):
            total_literals += 1
            found.setdefault(value, []).append((rel, start_line))

    rows = []
    for src, occs in found.items():
        seen = []
        for o in occs:
            if o not in seen:
                seen.append(o)
        rel = seen[0][0]
        cat, reason = classify(src, rel)
        in_win = "yes" if rel in WINDOWS_BUILD else "no"
        files = ", ".join(f"{f}:{ln}" for f, ln in seen[:5])
        if len(seen) > 5:
            files += f" (+{len(seen) - 5} more)"
        rows.append({"source": src, "files": files, "category": cat,
                     "reason": reason, "in_windows_build": in_win,
                     "occurrences": len(seen)})

    cat_order = {"data": 0, "message": 1, "ui": 2, "platform": 3, "format": 4, "skip": 5}
    rows.sort(key=lambda r: (cat_order.get(r["category"], 9), r["files"], r["source"]))

    os.makedirs(os.path.dirname(OUT_TSV), exist_ok=True)
    with open(OUT_TSV, "w", encoding="utf-8", newline="") as fh:
        w = csv.writer(fh, delimiter="\t", quoting=csv.QUOTE_MINIMAL)
        w.writerow(["id", "source", "files", "category", "reason",
                    "in_windows_build", "occurrences", "zh", "notes"])
        for i, r in enumerate(rows, 1):
            w.writerow([f"S{i:04d}", r["source"], r["files"], r["category"],
                        r["reason"], r["in_windows_build"], r["occurrences"], "", ""])

    cats = Counter(r["category"] for r in rows)
    win = Counter(r["in_windows_build"] for r in rows if r["category"] != "skip")
    print(f"files scanned: {len(c_files)}")
    print(f"total string literals (merged): {total_literals}")
    print(f"unique strings: {len(rows)}")
    print(f"by category: {dict(cats)}")
    print(f"translatable (non-skip): {sum(v for k, v in cats.items() if k != 'skip')}")
    print(f"translatable in Windows build: {win.get('yes', 0)}")
    print(f"wrote: {OUT_TSV}")


if __name__ == "__main__":
    main()

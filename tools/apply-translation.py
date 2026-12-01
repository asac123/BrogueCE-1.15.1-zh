#!/usr/bin/env python3
"""Apply the Brogue CE 1.15.1 Chinese translation table to the source tree.

Usage:
  python3 tools/apply-translation.py [--src DIR] [--tsv FILE]
      [--out DIR] [--overrides FILE] [--check-only] [--force] [--verbose]

Defaults (relative to this script's project root):
  --src       src/               (original English source tree; never modified)
  --tsv       i18n/strings.tsv   (master table; a category file works too,
                                  as long as it has the same columns)
  --out       src-zh/            (generated Chinese source tree)
  --overrides i18n/overrides.tsv (per-file translation overrides; see below)

What it does:
  1. Reads the TSV. The stable key is `source` (the English text).
     Every C string literal whose decoded value equals a `source` is
     replaced by that row's `zh`.
  2. Writes the whole source tree to --out (a copy; src/ is untouched)
     with the replacements applied to *.c files only.

Empty-zh rules (see i18n/README.md rule 10; "keep" wins over "empty"
because the four pronoun lookup keys' notes mention the empty string
only to warn against it):
  - category == skip            -> never translated, never an error.
  - notes contains 不译 / 不可译 / 保留英文
                                -> keep the English literal as-is.
  - notes contains 留空 / 空串 / 删
                                -> replace with the empty string "".
  - empty zh with no such note  -> ERROR, exit 1 (never guess silently).

Bilingual nouns ("zh (source)", see i18n/README.md "中英对照规则"):
  data-category noun entries are emitted as e.g. "阔剑 (broadsword)".
  Which entries qualify is decided by `is_bilingual()` below: formal
  filters (short, single-line, no format specifiers, no sentence
  punctuation, ...) plus explicit denylists for words that pass the
  formal filters but are verbs / sentence fragments / fill-ins
  (attack verbs, ability sentences, pronoun and function words).
  The full bilingual decision list is printed with --verbose so a
  reviewer can eyeball it after each version update.

Overrides (i18n/overrides.tsv, columns: source, file, zh, reason):
  One English string can need different Chinese in different places
  ("up" is "光了" in the burn message but the "上" key in the recording
  key list). An override row pins a translation to one file (matched by
  file basename, so it survives line-number drift). Overrides output
  their zh as-is (no bilingual suffix).

Matching is done with the same C tokenizer as tools/extract-strings.py
(normal / string / char / line-comment / block-comment states, adjacent
"a" "b" literals merged into one logical string, escapes decoded), so a
replacement only ever touches a whole logical string literal -- never a
substring, never a comment, never a char literal. The `files` column is
reference only and is never used for matching.

Output is UTF-8 (MinGW GCC, the documented Windows build compiler,
reads source as UTF-8 by default). Re-running on the same input gives
byte-identical output; running on an already-translated tree is a no-op
(the Chinese strings are not table sources).

--check-only: validate the table and report what would be replaced,
how many entries were not found in the code, and which replaced
literals sit on strcmp/strncmp lines (comparison constants whose
translation needs a second look). Writes nothing. Exit 1 on errors,
0 otherwise (warnings do not fail the run).
"""
import csv
import os
import re
import shutil
import sys

BASE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
COLS = ['id', 'source', 'files', 'category', 'reason',
        'in_windows_build', 'occurrences', 'zh', 'notes']
FMT = re.compile(r'(?<!\d)%(?:\d+\$)?[#0\- +]*\d*(?:\.\d+)?[hlL]*[diouxXeEfFgGaAcCsSpn%]|%%')
KEEP_MARKERS = ('不译', '不可译', '保留英文')
EMPTY_MARKERS = ('留空', '空串', '删')
CMP_FUNCS = ('strcmp', 'strncmp', 'strstr', 'memcmp')

# --- Bilingual-noun rules (see i18n/README.md "中英对照规则") -------------
# Formal filters live in is_bilingual(); the sets below are the explicit
# part: entries that pass the formal filters but are NOT nouns.
#
# NON_NOUN_SOURCES: exact English sources that must stay Chinese-only.
#   * pronouns / function words that happen to be data-category
#     ('you', 'your', 'they', 'them', 'and', 'but', ...). Note the
#     pronoun-table values 'he'/'she'/'him'/... are message-category and
#     therefore already Chinese-only; they are listed here anyway so a
#     future reclassification cannot silently turn them bilingual.
#   * monster attack / activity verbs ('bites', 'scratches', 'Studying',
#     'draining', ...) and other verb fill-ins ('feel', 'looks',
#     'carries', 'die', 'kills', ...). These appear mid-sentence in
#     combat messages ("the rat bites you"), where "咬 (bites)" would
#     be noise.
#   * sentence fragments used as template fill-ins ('an additional',
#     'the scroll', 'once', 'twice', 'unknown', ...).
# Deliberately NOT in this list (they stay bilingual -- they are labels
# or name fragments, not running text):
#   status names ('Burning', 'Paralyzed', 'Searching', ...),
#   monster/item trait words ('toxic', 'vampiric', 'agile', ...),
#   kind words ('life', 'healing', 'lightning', 'detect magic', ...),
#   flavour fragments (colours, woods, metals, gems),
#   bolt names ('blinks', 'spark', 'arrow', 'spiderweb', ...),
#   'Donning Armor' (a status-table label, not an activity verb here),
#   'growing vines' (a bolt name, not a sentence).
NON_NOUN_SOURCES = {
    # pronouns / function words
    'you', 'he', 'she', 'it', 'him', 'her', 'his', 'its', 'your',
    'yours', 'yourself', 'himself', 'herself', 'itself', 'they', 'them',
    'their', 'theirs', 'themselves', 'we', 'us', 'our', 'ours',
    'ourselves', 'I', 'me', 'my', 'mine', 'myself', 'is', 'are',
    'and', 'or', 'but', 'the', 'a', 'an', 'of', 'to', 'on', 'into',
    'against', 'This', 'These', 'be', 'been', 'being',
    # verb fill-ins (code-filled %s arguments / template fragments)
    'see', 'sense', 'feel', 'looks',
    # monster attack / activity verbs (Globals.c monster table)
    'hit', 'bites', 'scratches', 'Examining', 'examining', 'bashes',
    'clubs', 'mauls', 'claws', 'shocks', 'tweaks', 'punches', 'Gazing',
    'bumps', 'Chanting', 'cuts', 'stabs', 'skewers', 'thumps',
    'wallops', 'whacks', 'slaps', 'kicks', 'Feeding', 'absorbing',
    'slimes', 'drenches', 'smears', 'slams', 'draining', 'nips',
    'shoots', 'liquefying', 'douses', 'stings', 'pricks', 'cudgels',
    'batters', 'squeezes', 'strangles', 'crushes', 'consuming',
    'scorches', 'burns', 'devouring', 'clutches', 'rending',
    'bludgeons', 'pummels', 'tail-whips', 'lashes', 'whips', 'slices',
    'slashes', 'grazes', 'Praying', 'Transmuting', 'transmuting',
    'Consuming', 'Focusing', 'smites', 'Enchanting', 'enchanting',
    'touches', 'Dusting', 'pokes', 'Permeating', 'permeating',
    'Incinerating', 'incinerating', 'Dissecting', 'dissecting',
    'Flagellating', 'flagellating', 'castigates', 'drubs',
    'fustigates', 'Desecrating', 'desecrating', 'Cradling', 'cradling',
    'backhands', 'Drinking', 'immolating', 'immolates', 'singes',
    'nicks', 'strikes', 'Consecrating', 'consecrating', 'gores',
    'Absorbing', 'lacerates', 'Cremating', 'cremating', 'pecks',
    'thrashes', 'Studying', 'studying', 'Eating', 'eating',
    'grappling', 'flies', 'submerges',
    # other verb / adverb / fragment fill-ins (Items.c templates)
    'carries', 'carry', 'destroys', 'kills', 'killed', 'die', 'drain',
    'recharge', 'heal', 'harm', 'decrease', 'increase', 'wearing',
    'wielding', 'once', 'twice', 'unknown', 'very', 'fatally', 'bolt',
    'staffs', 'wands', 'charms', 'enemies', 'enemy', 'excess',
    'inadequate',
    # multi-word sentence fragments
    'an additional', 'the scroll',
}
# SENTENCE_STARTERS: if the first word (lowercased) is one of these, the
# entry is a sentence / verb phrase, not a noun phrase
# ('is invisible', 'can steal items', 'casts a teleport spell',
# 'never sleeps', 'gnawing at', 'your charm', 'these are', ...).
# Deliberately absent: 'growing' ('growing vines' is a bolt name),
# 'donning' ('Donning Armor' is a status-table label), 'protect' /
# 'aggravate' / 'summon' / 'detect' / 'remove' (verb-first scroll kind
# names: 'protect armor', 'aggravate monsters', 'detect magic', ...).
SENTENCE_STARTERS = {
    'is', 'are', 'was', 'were', 'be', 'been', 'being', 'can', 'cannot',
    "can't", 'could', 'will', 'would', 'never', 'keeps', 'moves', 'dies', 'attacks',
    'casts', 'wields', 'fires', 'shoots', 'launches', 'conjures',
    'burns', 'flees', 'corrodes', 'injects', 'immobilizes', 'divides',
    'has', 'have', 'get', 'remain', 'increase', 'decrease', 'gnawing',
    'poking', 'tearing', 'gazing', 'chanting', 'praying', 'focusing',
    'sprinkling', 'sucking', 'performing', 'buries', 'these', 'this',
    'that', 'those', 'your', 'his', 'her', 'its', 'their', 'our', 'my',
}


def is_bilingual(row):
    """True if this table row is a data noun that should be emitted as
    "zh (source)". Returns False for everything else (descriptions,
    templates, verbs, sentences, fragments)."""
    if row['category'] != 'data':
        return False
    src, zh = row['source'], row['zh']
    if not zh.strip():
        return False
    if src != src.strip():
        return False  # fill-in fragment with leading/trailing space
    if '\n' in src or '%' in src or '$' in src:
        return False  # multi-line / format template / pronoun template
    if any(c in src for c in '.!?;:,\'"()[]'):
        return False  # sentence punctuation, parens, quotes
    if '--' in src:
        return False  # vault descriptions use ' -- '
    if '(' in zh or ')' in zh:
        return False  # never stack a second pair of parens
    if len(zh) > 12 or len(src) > 40 or len(src.split()) > 5:
        return False  # descriptions are long; nouns are short
    if zh == src:
        return False
    if src in NON_NOUN_SOURCES:
        return False
    words = src.split()
    if words and words[0].lower() in SENTENCE_STARTERS:
        return False
    if ' will ' in src or ' when ' in src:
        return False
    return True


# --- C string decoding / encoding (mirrors extract-strings.py) -------------

_ESCAPES = {'n': '\n', 't': '\t', 'r': '\r', '\\': '\\', '"': '"',
            "'": "'", '0': '\0', 'a': '\a', 'b': '\b', 'f': '\f',
            'v': '\v'}


def c_escape(s):
    """Encode a Python string as one C string literal (with quotes)."""
    out = ['"']
    for ch in s:
        o = ord(ch)
        if ch == '"':
            out.append('\\"')
        elif ch == '\\':
            out.append('\\\\')
        elif ch == '\n':
            out.append('\\n')
        elif ch == '\t':
            out.append('\\t')
        elif ch == '\r':
            out.append('\\r')
        elif ch == '\a':
            out.append('\\a')
        elif ch == '\b':
            out.append('\\b')
        elif ch == '\f':
            out.append('\\f')
        elif ch == '\v':
            out.append('\\v')
        elif o < 0x20 or o == 0x7f:
            # 3-digit octal: unambiguous even before a digit.
            out.append('\\%03o' % o)
        else:
            out.append(ch)  # incl. non-ASCII: raw UTF-8
    out.append('"')
    return ''.join(out)


def scan_file_spans(text):
    """Yield (merged_value, start, end, parts) for each logical C string
    literal (adjacent literals merged, as C does).
    parts: list of (value, start, end); offsets include the quotes.
    Same tokenizer as tools/extract-strings.py, plus offsets."""
    i = 0
    n = len(text)
    results = []
    pending = None  # list of parts

    def flush():
        nonlocal pending
        if pending is not None:
            value = ''.join(p[0] for p in pending)
            results.append((value, pending[0][1], pending[-1][2],
                            list(pending)))
            pending = None

    while i < n:
        c = text[i]
        if c == '/' and i + 1 < n and text[i + 1] == '/':
            flush()
            j = text.find('\n', i)
            i = n if j == -1 else j
            continue
        if c == '/' and i + 1 < n and text[i + 1] == '*':
            flush()
            j = text.find('*/', i + 2)
            if j == -1:
                break
            i = j + 2
            continue
        if c == "'":
            flush()
            i += 1
            while i < n and text[i] != "'":
                if text[i] == '\\':
                    i += 1
                i += 1
            i += 1
            continue
        if c == '"':
            start = i
            i += 1
            buf = []
            while i < n and text[i] != '"':
                if text[i] == '\\' and i + 1 < n:
                    nxt = text[i + 1]
                    if nxt in _ESCAPES:
                        buf.append(_ESCAPES[nxt])
                        i += 2
                    elif nxt == 'x':
                        m = re.match(r'x([0-9a-fA-F]{1,2})', text[i + 1:])
                        if m:
                            buf.append(chr(int(m.group(1), 16)))
                            i += 2 + len(m.group(1))
                        else:
                            buf.append('\\')
                            i += 1
                    else:
                        buf.append('\\')
                        buf.append(nxt)
                        i += 2
                    continue
                buf.append(text[i])
                i += 1
            i += 1  # skip closing quote
            value = ''.join(buf)
            if pending is not None:
                pending.append((value, start, i))
            else:
                pending = [(value, start, i)]
            # Look ahead: only whitespace/comments before the next token?
            j = i
            while j < n:
                if text[j] in ' \t\r\n':
                    j += 1
                    continue
                if text[j:j + 2] == '//':
                    k = text.find('\n', j)
                    j = n if k == -1 else k
                    continue
                if text[j:j + 2] == '/*':
                    k = text.find('*/', j + 2)
                    j = n if k == -1 else k + 2
                    continue
                break
            if j < n and text[j] == '"':
                i = j
                continue
            flush()
            continue
        # any other char ends a concat chain
        flush()
        i += 1

    flush()
    return results


# --- table loading -----------------------------------------------------------

def load_tsv(path):
    with open(path, newline='', encoding='utf-8') as f:
        rows = list(csv.DictReader(f, delimiter='\t'))
    missing = [c for c in COLS if c not in (rows[0].keys() if rows else [])]
    if missing:
        raise SystemExit(f'ERROR: {path} is missing columns: {missing}')
    return rows


def classify_empty(note):
    """Empty-zh decision: 'keep' (leave English), 'empty' (replace with
    ""), or None (unexplained -> error). Keep wins over empty."""
    if any(k in note for k in KEEP_MARKERS):
        return 'keep'
    if any(k in note for k in EMPTY_MARKERS):
        return 'empty'
    return None


def build_replace_map(rows):
    """Return (replace_map, stats, errors).
    replace_map: source -> output string (zh, bilingual "zh (source)",
    or "" for empty-string rows). Keep-English and skip rows are absent.
    """
    replace_map = {}
    bilingual_rows = []
    errors = []
    counts = {'filled': 0, 'bilingual': 0, 'empty_str': 0, 'keep': 0,
              'skip': 0, 'unexplained': 0}
    for r in rows:
        src, zh, note = r['source'], r.get('zh', ''), r.get('notes', '')
        if src in replace_map:
            errors.append(f"DUP source in table: {r['id']} {src!r}")
            continue
        if r['category'] == 'skip':
            counts['skip'] += 1
            continue
        if zh.strip():
            if '\x00' in zh:
                errors.append(f"{r['id']} zh contains NUL: {src[:40]!r}")
                continue
            if sorted(FMT.findall(src)) != sorted(FMT.findall(zh)):
                errors.append(
                    f"{r['id']} FORMAT MISMATCH src={FMT.findall(src)} "
                    f"zh={FMT.findall(zh)} | {src[:60]!r}")
                continue
            counts['filled'] += 1
            if is_bilingual(r):
                replace_map[src] = f'{zh} ({src})'
                bilingual_rows.append(r)
                counts['bilingual'] += 1
            else:
                replace_map[src] = zh
        else:
            kind = classify_empty(note)
            if kind == 'keep':
                counts['keep'] += 1
            elif kind == 'empty':
                replace_map[src] = ''
                counts['empty_str'] += 1
            else:
                counts['unexplained'] += 1
                errors.append(
                    f"{r['id']} EMPTY zh with no notes saying "
                    f"不译/留空/删/空串 | {src[:60]!r}")
    return replace_map, bilingual_rows, counts, errors


def load_overrides(path):
    """Return {(source, file_basename): zh}. Missing file -> {} + note."""
    if not os.path.exists(path):
        return {}, f'overrides file not found (no overrides): {path}'
    with open(path, newline='', encoding='utf-8') as f:
        rows = list(csv.DictReader(f, delimiter='\t'))
    if not rows or not {'source', 'file', 'zh'} <= set(rows[0].keys()):
        raise SystemExit(f'ERROR: {path} needs columns: source, file, zh')
    out = {}
    errors = []
    for r in rows:
        if not r['zh'].strip():
            errors.append(f"override with empty zh: {r['source']!r} "
                          f"in {r['file']}")
            continue
        if '\x00' in r['zh']:
            errors.append(f"override zh contains NUL: {r['source']!r}")
            continue
        key = (r['source'], os.path.basename(r['file']))
        if key in out:
            errors.append(f'DUP override: {key}')
        out[key] = r['zh']
    if errors:
        raise SystemExit('ERROR:\n' + '\n'.join(errors))
    return out, None


# --- applying ----------------------------------------------------------------

def gap_has_comment(text, a, b):
    return '/*' in text[a:b] or '//' in text[a:b]


def apply_to_text(text, basename, replace_map, overrides, stats):
    """Return (new_text, n_replaced). stats is updated in place."""
    spans = scan_file_spans(text)
    # Process right-to-left so offsets stay valid.
    out = text
    for merged, start, end, parts in reversed(spans):
        ovr = overrides.get((merged, basename))
        if ovr is not None:
            rep = ovr
            kind = 'override'
        elif merged in replace_map:
            rep = replace_map[merged]
            kind = 'replace'
        else:
            continue
        new_lit = c_escape(rep)
        if len(parts) == 1 or not any(
                gap_has_comment(text, parts[k][2], parts[k + 1][1])
                for k in range(len(parts) - 1)):
            # Whole-span replacement (gaps are whitespace-only).
            out = out[:start] + new_lit + out[end:]
        else:
            # A comment sits between the parts: keep it by putting the
            # whole replacement in the first part and emptying the rest.
            for value, ps, pe in reversed(parts[1:]):
                out = out[:ps] + '""' + out[pe:]
            out = out[:parts[0][1]] + new_lit + out[parts[0][2]:]
        stats['occurrences'][merged] = stats['occurrences'].get(merged, 0) + 1
        stats['kinds'][kind] = stats['kinds'].get(kind, 0) + 1
        if rep == '':
            stats['empty_occ'] += 1
    return out, stats


def find_c_files(src_root):
    found = []
    for root, dirs, files in os.walk(src_root):
        dirs[:] = [d for d in dirs if d not in ('test', 'tools', '.git')]
        for f in sorted(files):
            if f.endswith(('.c', '.h')):
                found.append(os.path.join(root, f))
    return sorted(found)


def strcmp_warnings(path, text, replaced_sources, overrides):
    """Line-based heuristic: a replaced literal on a line that also calls
    a comparison function is probably a comparison constant (e.g. the
    "Mastered"/"Escaped" strcmp in MainMenu.c). Returns warning strings.
    (Line-based, so a comparison split across lines is missed -- this is
    a safety net, not a proof.) An occurrence pinned by an override to
    its own English text is not a change and does not warn."""
    warns = []
    basename = os.path.basename(path)
    for lineno, line in enumerate(text.split('\n'), 1):
        if not any(fn + '(' in line for fn in CMP_FUNCS):
            continue
        hits = [src for src in replaced_sources
                if src and ('"' + src + '"') in line
                and overrides.get((src, basename)) != src]
        if hits:
            warns.append(f'{path}:{lineno}: '
                         + ', '.join(repr(s) for s in sorted(hits))
                         + ' used with a comparison function')
    return warns


def main():
    import argparse
    ap = argparse.ArgumentParser(
        description='Apply the Brogue CE Chinese translation table to a '
                    'copy of the source tree.')
    ap.add_argument('--src', default=os.path.join(BASE, 'src'))
    ap.add_argument('--tsv', default=os.path.join(BASE, 'i18n', 'strings.tsv'))
    ap.add_argument('--out', default=os.path.join(BASE, 'src-zh'))
    ap.add_argument('--overrides',
                    default=os.path.join(BASE, 'i18n', 'overrides.tsv'))
    ap.add_argument('--check-only', action='store_true')
    ap.add_argument('--force', action='store_true',
                    help='allow overwriting an existing --out directory')
    ap.add_argument('--verbose', action='store_true')
    args = ap.parse_args()

    errors = []
    if not os.path.isdir(args.src):
        raise SystemExit(f'ERROR: source dir not found: {args.src}')
    if not os.path.isfile(args.tsv):
        raise SystemExit(f'ERROR: translation table not found: {args.tsv}')

    rows = load_tsv(args.tsv)
    replace_map, bilingual_rows, counts, errors = build_replace_map(rows)
    overrides, ovr_note = load_overrides(args.overrides)
    unknown_ovr = [s for (s, _f) in overrides
                   if s not in {r['source'] for r in rows}]
    if unknown_ovr:
        errors.append(f'override source(s) not in table: {unknown_ovr}')
    if errors:
        print('ERRORS:')
        for e in errors:
            print('  !!', e)
        raise SystemExit(1)

    c_files = find_c_files(args.src)
    stats = {'occurrences': {}, 'kinds': {}, 'empty_occ': 0}
    changed_files = []
    all_warnings = []
    new_texts = {}
    for path in c_files:
        rel = os.path.relpath(path, args.src)
        with open(path, 'r', encoding='utf-8',
                  errors='surrogateescape') as fh:
            text = fh.read()
        new_text, _ = apply_to_text(text, os.path.basename(path),
                                    replace_map, overrides, stats)
        if new_text != text:
            changed_files.append(rel)
            new_texts[path] = new_text
        all_warnings += strcmp_warnings(rel, text, set(replace_map),
                                        overrides)

    found_sources = set(stats['occurrences'])
    not_found = [(r['id'], r['source']) for r in rows
                 if r['source'] in replace_map and r['source'] not in found_sources]
    replaced_occs = sum(stats['occurrences'].values())
    bilingual_occs = sum(stats['occurrences'].get(r['source'], 0)
                         for r in bilingual_rows)
    override_occs = stats['kinds'].get('override', 0)

    print(f'table: {args.tsv} ({len(rows)} rows)')
    print(f'  filled zh: {counts["filled"]} '
          f'(bilingual nouns: {counts["bilingual"]})')
    print(f'  empty zh -> "": {counts["empty_str"]}; '
          f'keep English: {counts["keep"]}; skip: {counts["skip"]}')
    if ovr_note:
        print(f'  note: {ovr_note}')
    print(f'  overrides loaded: {len(overrides)}')
    print(f'source files scanned: {len(c_files)} .c files')
    print(f'files changed: {len(changed_files)}')
    print(f'literal occurrences replaced: {replaced_occs}')
    print(f'  of which bilingual "zh (source)": {bilingual_occs} '
          f'occurrences / {counts["bilingual"]} entries')
    print(f'  of which replaced with "": {stats["empty_occ"]} occurrences')
    print(f'  of which per-file overrides: {override_occs} occurrences')
    print(f'table entries with a replacement but not found in code: '
          f'{len(not_found)}')
    for rid, src in not_found[:40]:
        print(f'  ?? {rid} {src[:70]!r}')
    if len(not_found) > 40:
        print(f'  ... and {len(not_found) - 40} more')
    print(f'strcmp/strncmp warnings (replaced literal on a comparison '
          f'line): {len(all_warnings)}')
    for w in all_warnings:
        print('  !!', w)
    if args.verbose:
        print('bilingual entries applied (id: source -> output):')
        for r in bilingual_rows:
            print(f"  {r['id']}: {r['source']!r} -> "
                  f"{replace_map[r['source']]!r} "
                  f"({stats['occurrences'].get(r['source'], 0)} occ)")

    if args.check_only:
        print('--check-only: nothing written.')
        return 0

    out_real, src_real = os.path.realpath(args.out), os.path.realpath(args.src)
    if out_real == src_real or out_real == os.path.realpath(BASE):
        raise SystemExit(f'ERROR: refusing to use --out={args.out} '
                         f'(it is the source tree or the project root)')
    if os.path.exists(args.out):
        if not args.force:
            raise SystemExit(
                f'ERROR: {args.out} already exists; remove it or pass '
                f'--force to overwrite it')
        print(f'removing existing {args.out} (--force)')
        shutil.rmtree(args.out)
    print(f'copying {args.src} -> {args.out} (excluding .git) ...')
    shutil.copytree(args.src, args.out,
                    ignore=shutil.ignore_patterns('.git'))
    for path, new_text in new_texts.items():
        rel = os.path.relpath(path, args.src)
        with open(os.path.join(args.out, rel), 'w', encoding='utf-8',
                  errors='surrogateescape') as fh:
            fh.write(new_text)
    print(f'wrote: {args.out} ({len(changed_files)} files with '
          f'replacements, rest copied unchanged)')
    return 0


if __name__ == '__main__':
    sys.exit(main())

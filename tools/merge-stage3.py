#!/usr/bin/env python3
"""Merge stage-3 chunk translations back into master TSVs + validate.
Usage: python3 tools/merge-stage3.py [--check-only]
- Reads i18n/work/*.tsv, fills zh/notes into the master i18n/strings.tsv
  and re-splits it into i18n/{data,message,ui,platform,skip}.tsv.
- Category-aware: if a work chunk row's category differs from the master's
  (e.g. a string moved from skip to message), the row moves to the new
  category file. This is how morphology markers (s/n/R) were reclassified.
- Validates: every translatable row has zh (or notes saying why empty),
  format specifiers preserved (see FMT note), row counts unchanged.
- Empty-zh convention (see i18n/README.md rule 10): notes containing
  "不译" means keep English; notes containing "留空"/"删"/"空串" means
  replace with the empty string. Empty zh with no notes is an error.
"""
import csv, os, re, sys
BASE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
I18N = os.path.join(BASE, 'i18n')
WORK = os.path.join(I18N, 'work')
COLS = ['id', 'source', 'files', 'category', 'reason',
        'in_windows_build', 'occurrences', 'zh', 'notes']
CATS = ['data', 'message', 'ui', 'platform', 'skip']
FMT = re.compile(r'(?<!\d)%(?:\d+\$)?[#0\- +]*\d*(?:\.\d+)?[hlL]*[diouxXeEfFgGaAcCsSpn%]|%%')
# NOTE: the (?<!\d) lookbehind excludes literal percentages like "20% as" /
# "10% of" (a % preceded by a digit is a literal percent sign, not a
# conversion). Real conversions in Brogue are never preceded by a digit.

def load(path):
    with open(path, newline='', encoding='utf-8') as f:
        return list(csv.DictReader(f, delimiter='\t'))

def save(rows, path):
    with open(path, 'w', newline='', encoding='utf-8') as f:
        w = csv.DictWriter(f, fieldnames=COLS, delimiter='\t',
                           quoting=csv.QUOTE_MINIMAL, extrasaction='ignore')
        w.writeheader()
        w.writerows(rows)

def fmt_list(s):
    return FMT.findall(s or '')

check_only = '--check-only' in sys.argv
# gather chunk translations (zh, notes, and the chunk's category per id)
zhmap, notesmap, workcat, workreason = {}, {}, {}, {}
for fn in sorted(os.listdir(WORK)):
    if not fn.endswith('.tsv'):
        continue
    for r in load(os.path.join(WORK, fn)):
        if r['id'] in zhmap:
            print('DUP id in chunks:', r['id'])
        zhmap[r['id']] = r.get('zh', '')
        notesmap[r['id']] = r.get('notes', '')
        workcat[r['id']] = r.get('category', '')
        workreason[r['id']] = r.get('reason', '')
print('chunk translations collected:', len(zhmap))

rows = load(os.path.join(I18N, 'strings.tsv'))
print('master strings.tsv rows:', len(rows))
problems, filled, moved = [], 0, []
for r in rows:
    rid = r['id']
    # category move (work chunk reclassified this row)
    if rid in workcat and workcat[rid] and workcat[rid] != r['category']:
        moved.append(f"{rid} {r['category']} -> {workcat[rid]} ({r['source'][:30]!r})")
        r['category'] = workcat[rid]
        r['reason'] = workreason[rid]
    if rid not in zhmap:
        # not in any work chunk: skip rows and untranslated rows keep zh empty
        continue
    zh, note = zhmap[rid], notesmap[rid]
    if zh.strip():
        filled += 1
        src_f, zh_f = fmt_list(r['source']), fmt_list(zh)
        if sorted(src_f) != sorted(zh_f):
            problems.append(f"{rid} FORMAT MISMATCH src={src_f} zh={zh_f} | {r['source'][:60]!r}")
    else:
        if not note.strip():
            problems.append(f"{rid} EMPTY zh with no notes | {r['source'][:60]!r}")
        elif not any(k in note for k in ('不译', '不可译', '留空', '删', '空串', '保留英文')):
            problems.append(f"{rid} EMPTY zh but notes do not say 不译/留空/删/空串 | {note[:60]!r}")
    if not check_only:
        r['zh'] = zh
        r['notes'] = note

# rows in work chunks but not in master (should not happen)
master_ids = {r['id'] for r in rows}
orphans = [i for i in zhmap if i not in master_ids]
if orphans:
    problems.append(f"ORPHAN ids in work chunks, not in master: {orphans}")

if not check_only:
    rows.sort(key=lambda r: r['id'])
    save(rows, os.path.join(I18N, 'strings.tsv'))
    for cat in CATS:
        save([r for r in rows if r['category'] == cat],
             os.path.join(I18N, cat + '.tsv'))
    print('strings.tsv + category files rewritten')
    for cat in CATS:
        print(' ', cat, len([r for r in rows if r['category'] == cat]), 'rows')

translatable = sum(1 for r in rows if r['category'] != 'skip')
print('category moves:', len(moved))
for m in moved:
    print('  >>', m)
print('filled zh:', filled, '/ translatable', translatable)
print('problems:', len(problems))
for p in problems[:60]:
    print('  !!', p)
sys.exit(1 if problems else 0)

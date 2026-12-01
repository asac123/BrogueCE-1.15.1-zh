#!/usr/bin/env python3
"""Update the translation table for a new Brogue CE version (stage-3 follow-up tool).

Usage:
  python3 tools/update-strings.py <new_strings.tsv> [old_tsv] [out_tsv]
  Defaults: old_tsv = i18n/strings.tsv, out_tsv = i18n/staging/strings.tsv
  (out goes to staging by default so a run never overwrites the live tables;
  move the outputs into i18n/ after reviewing.)

What it does:
  1. Reads a freshly extracted table (from tools/extract-strings.py run on the
     NEW source tree) and the existing translated table.
  2. Matches rows by `source` (the English text) -- this is the STABLE key
     across versions. `id` is only stable within one extraction; `files`
     (file:line) shifts when lines move, so neither is used as the key.
  3. Unchanged strings keep their old id, zh and notes; their files /
     in_windows_build / occurrences / category are refreshed from the new
     extraction.
  4. New strings get fresh ids (continuing past the old max) and empty zh.
  5. Removed strings (in old, not in new) are archived to
     i18n/archive/removed-<date>.tsv and reported.
  6. For each new string, a similarity check against removed strings flags
     likely edits (ratio >= 0.8): the suggestion goes into `notes` only,
     never auto-filled into zh.
  7. Rewrites the category files (data/message/ui/platform/skip) from the
     merged table, NEXT TO out_tsv (so a test run never touches the live
     i18n/ files). After reviewing, move the outputs into i18n/ yourself.

Exit code 0. Prints a summary: carried over / new / removed / suggested.
"""
import csv, difflib, os, sys
from datetime import date

BASE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
I18N = os.path.join(BASE, 'i18n')
COLS = ['id', 'source', 'files', 'category', 'reason',
        'in_windows_build', 'occurrences', 'zh', 'notes']
CATS = ['data', 'message', 'ui', 'platform', 'skip']


def load(path):
    with open(path, newline='', encoding='utf-8') as f:
        return list(csv.DictReader(f, delimiter='\t'))


def save(rows, path):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, 'w', newline='', encoding='utf-8') as f:
        w = csv.DictWriter(f, fieldnames=COLS, delimiter='\t',
                           quoting=csv.QUOTE_MINIMAL, extrasaction='ignore')
        w.writeheader()
        w.writerows(rows)


def main():
    if len(sys.argv) < 2:
        print(__doc__)
        sys.exit(2)
    new_tsv = sys.argv[1]
    old_tsv = sys.argv[2] if len(sys.argv) > 2 else os.path.join(I18N, 'strings.tsv')
    out_tsv = sys.argv[3] if len(sys.argv) > 3 else os.path.join(I18N, 'staging', 'strings.tsv')

    new_rows = load(new_tsv)
    old_rows = load(old_tsv)
    old_by_src = {r['source']: r for r in old_rows}
    new_by_src = {r['source']: r for r in new_rows}

    max_id = 0
    for r in old_rows:
        try:
            max_id = max(max_id, int(r['id'][1:]))
        except (ValueError, IndexError):
            pass

    merged, carried, new_count = [], 0, 0
    for r in new_rows:
        old = old_by_src.get(r['source'])
        if old is not None:
            # Unchanged: keep id/zh/notes, refresh location metadata.
            merged.append({
                'id': old['id'], 'source': r['source'], 'files': r['files'],
                'category': r['category'], 'reason': r['reason'],
                'in_windows_build': r['in_windows_build'],
                'occurrences': r['occurrences'],
                'zh': old.get('zh', ''), 'notes': old.get('notes', ''),
            })
            if old.get('zh', '').strip():
                carried += 1
        else:
            max_id += 1
            merged.append({
                'id': f'S{max_id:04d}', 'source': r['source'], 'files': r['files'],
                'category': r['category'], 'reason': r['reason'],
                'in_windows_build': r['in_windows_build'],
                'occurrences': r['occurrences'], 'zh': '', 'notes': '',
            })
            new_count += 1

    removed = [r for r in old_rows if r['source'] not in new_by_src]

    # Suggest likely edits: new string similar to a removed one.
    # Threshold is deliberately loose (ratio >= 0.6, or one contains the
    # other): these are suggestions in `notes` only, never auto-filled,
    # so a false positive costs a glance while a miss costs a re-translation.
    suggested = 0
    removed_srcs = [r['source'] for r in removed]
    for row in merged:
        if row['zh'] == '' and row['source'] in new_by_src and row['source'] not in old_by_src:
            best, best_ratio = None, 0.0
            for old_src in removed_srcs:
                ratio = difflib.SequenceMatcher(None, row['source'], old_src).ratio()
                if (len(old_src) >= 4 and len(row['source']) >= 4
                        and (old_src in row['source'] or row['source'] in old_src)):
                    ratio = max(ratio, 0.65)
                if ratio > best_ratio:
                    best, best_ratio = old_src, ratio
            if best is not None and best_ratio >= 0.6:
                old = old_by_src[best]
                row['notes'] = (f"疑似由旧条目改动（相似度 {best_ratio:.2f}）：旧英文 {best[:80]!r}"
                                f"旧译文 {old.get('zh','')[:80]!r}；请核对后决定是否沿用。")
                suggested += 1

    save(merged, out_tsv)
    # Refresh category files from the merged table, next to out_tsv
    # (never touches the live i18n/ files unless out_tsv lives there).
    out_dir = os.path.dirname(os.path.abspath(out_tsv))
    for cat in CATS:
        save([r for r in merged if r['category'] == cat],
             os.path.join(out_dir, cat + '.tsv'))
    # Archive removed rows.
    if removed:
        arch = os.path.join(out_dir, 'archive', f'removed-{date.today():%Y%m%d}.tsv')
        save(removed, arch)
        print(f'removed rows archived: {arch}')

    print(f'old table: {len(old_rows)} rows, new extraction: {len(new_rows)} rows')
    print(f'carried over (zh kept): {carried}')
    print(f'new strings needing translation: {new_count}')
    print(f'removed strings: {len(removed)}')
    print(f'edit suggestions (similar to removed): {suggested}')
    print(f'merged table: {out_tsv}')
    print('category files refreshed next to it: ' + ', '.join(CATS))
    print('Next: review the merged table, move it (and the category files)')
    print('into i18n/ if good, then translate the NEW rows only (zh empty).')


if __name__ == '__main__':
    main()

#!/usr/bin/env python3
"""Split stage-3 translation TSVs into parallel work chunks (proper CSV handling)."""
import csv, os
BASE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
I18N = os.path.join(BASE, 'i18n')
WORK = os.path.join(I18N, 'work')
os.makedirs(WORK, exist_ok=True)
COLS = ['id','source','files','category','reason','in_windows_build','occurrences','zh','notes']

def load(name):
    with open(os.path.join(I18N, name + '.tsv'), newline='', encoding='utf-8') as f:
        return list(csv.DictReader(f, delimiter='\t'))

def write_chunk(rows, fname):
    path = os.path.join(WORK, fname)
    with open(path, 'w', newline='', encoding='utf-8') as f:
        w = csv.DictWriter(f, fieldnames=COLS, delimiter='\t',
                           quoting=csv.QUOTE_MINIMAL, extrasaction='ignore')
        w.writeheader()
        w.writerows(rows)
    print(fname, len(rows), 'rows ->', path)

# data: 4 chunks
data = load('data')
for i, (lo, hi) in enumerate([(0,400),(400,800),(800,1200),(1200,len(data))]):
    write_chunk(data[lo:hi], f'data-{"abcd"[i]}.tsv')
# message: 2 chunks
msg = load('message')
for i, (lo, hi) in enumerate([(0,288),(288,len(msg))]):
    write_chunk(msg[lo:hi], f'message-{"ab"[i]}.tsv')
# ui: 1 chunk
write_chunk(load('ui'), 'ui.tsv')
# platform: 1 chunk
write_chunk(load('platform'), 'platform.tsv')
print('done')

# -*- coding: utf-8 -*-
"""译文体检：未译（残留假名）、长度异常、原文=译文、空译文。"""
import io
import json
import re
import sys

work = sys.argv[1]
s = json.load(io.open(work + '/story_zh.json', encoding='utf-8'))
KANA = re.compile(r'[ぁ-んァ-ヶ]')


def rows():
    for ch in s['chapters']:
        for sec in ch['sections']:
            for i, b in enumerate(sec['blocks']):
                if b['t'] in ('say', 'choice'):
                    yield ch['name'], sec['map'], i, b


kana, short, same, empty = [], [], [], []
for cn, m, i, b in rows():
    ja, zh = b['x'], (b.get('zh') or '')
    if not zh.strip():
        empty.append((cn, m, ja))
    elif KANA.search(zh) and not KANA.search(re.sub(r'[（(][^）)]*[）)]', '', ja)):
        kana.append((cn, m, ja, zh))
    elif ja == zh:
        same.append((cn, m, ja))
    elif len(ja) >= 12 and len(zh) <= len(ja) * 0.28:
        short.append((cn, m, ja, zh))
print('假名残留 %d / 原文相同 %d / 空 %d / 过短 %d' % (len(kana), len(same), len(empty), len(short)))
for t in kana[:10]:
    print('  [假名]', t[0], t[2][:36], '=>', t[3][:30])
for t in same[:6]:
    print('  [未变]', t[0], t[2][:44])
for t in short[:10]:
    print('  [过短]', t[2][:44], '=>', t[3][:24])

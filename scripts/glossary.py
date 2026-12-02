# -*- coding: utf-8 -*-
"""从原文文稿里提取专有名词候选，生成 glossary.json 草稿（供人工定稿）。

用法:
  python glossary.py <工作目录>

产物:
  glossary_candidates.json  候选词 + 出现次数 + 例句
  glossary.json             待填写的术语表模板（值为空则视为未定）
"""
import io
import json
import os
import re
import sys
from collections import Counter

HON = r'(さん|ちゃん|くん|様|さま|先生|先輩|殿|嬢|坊|氏)'
KATA = re.compile(r'[ァ-ヴー]{2,8}')
NAME_HON = re.compile(r'([一-龥ァ-ヶー]{2,6})' + HON)
QUOTE_NAME = re.compile(r'「([一-龥ァ-ヶー]{2,6})」')


def text_of(b):
    return b.get('x') or ''


def main():
    if len(sys.argv) < 2:
        print(__doc__)
        raise SystemExit(1)
    work = sys.argv[1]
    story = json.load(io.open(os.path.join(work, 'story.json'), encoding='utf-8'))
    lines = []
    for ch in story['chapters']:
        for sec in ch['sections']:
            lines += [text_of(b) for b in sec['blocks'] if b['t'] in ('say', 'choice')]

    c = Counter()
    sample = {}
    for s in lines:
        for m in NAME_HON.finditer(s):
            w = m.group(1)
            c[w] += 1
            sample.setdefault(w, s[:60])
        for m in KATA.finditer(s):
            w = m.group(0)
            if len(w) >= 2 and not re.fullmatch(r'[ァァィゥェォッャュョー]+', w):
                c[w] += 1
                sample.setdefault(w, s[:60])
    cand = [{'word': w, 'count': n, 'sample': sample.get(w, '')}
            for w, n in c.most_common(400) if n >= 2]
    json.dump(cand, io.open(os.path.join(work, 'glossary_candidates.json'), 'w', encoding='utf-8'),
              ensure_ascii=False, indent=1)

    gpath = os.path.join(work, 'glossary.json')
    old = json.load(io.open(gpath, encoding='utf-8')) if os.path.exists(gpath) else {}
    for x in cand[:160]:
        old.setdefault(x['word'], '')
    json.dump(old, io.open(gpath, 'w', encoding='utf-8'), ensure_ascii=False, indent=1)
    print('候选 %d 个，glossary.json %d 条（空值待填）' % (len(cand), len(old)))


if __name__ == '__main__':
    main()

# -*- coding: utf-8 -*-
"""把旧 story_zh.json 的译文按原文回填到新 story.json，输出新的 story_zh.json。

用法:
  python refill.py <工作目录> [--old story_zh.json]
重排顺序后不必重翻：译文按原文文本对齐，重复句择优选第一条非空译文。
"""
import io
import json
import os
import sys


def main():
    work = sys.argv[1]
    old = 'story_zh.json'
    if '--old' in sys.argv:
        old = sys.argv[sys.argv.index('--old') + 1]
    op = os.path.join(work, old)
    cache = {}
    if os.path.exists(op):
        s = json.load(io.open(op, encoding='utf-8'))
        for ch in s['chapters']:
            if ch.get('name_zh'):
                cache.setdefault(ch['name'], ch['name_zh'])
            for sec in ch['sections']:
                if sec.get('mapname_zh'):
                    cache.setdefault('\x00map:' + sec['mapname'], sec['mapname_zh'])
                for b in sec['blocks']:
                    zh = b.get('zh')
                    if zh and zh.strip() and b['x'] not in cache:
                        cache[b['x']] = zh
    new = json.load(io.open(os.path.join(work, 'story.json'), encoding='utf-8'))
    hit = miss = 0
    for ch in new['chapters']:
        if ch['name'] in cache:
            ch['name_zh'] = cache[ch['name']]
        for sec in ch['sections']:
            k = '\x00map:' + sec['mapname']
            if k in cache:
                sec['mapname_zh'] = cache[k]
            for b in sec['blocks']:
                zh = cache.get(b['x'])
                if zh:
                    b['zh'] = zh
                    hit += 1
                else:
                    b['zh'] = b.get('ja') or b['x']
                    miss += 1
    json.dump(new, io.open(os.path.join(work, 'story_zh.json'), 'w', encoding='utf-8'),
              ensure_ascii=False, indent=1)
    print('hit %d, miss %d' % (hit, miss))


if __name__ == '__main__':
    main()

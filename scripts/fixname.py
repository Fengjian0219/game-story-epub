# -*- coding: utf-8 -*-
"""用术语表给 story_zh.json 的章节名/地图名做简体化（只改 name_zh / mapname_zh）。"""
import io
import json
import sys

work = sys.argv[1]
story = json.load(io.open(work + '/story_zh.json', encoding='utf-8'))
gl = json.load(io.open(work + '/glossary.json', encoding='utf-8'))
terms = [(k, v) for k, v in gl.items() if v and k != v]
terms.sort(key=lambda x: -len(x[0]))


def conv(s):
    for k, v in terms:
        s = s.replace(k, v)
    return s


n = 0
for ch in story['chapters']:
    old = ch.get('name_zh') or ch['name']
    new = conv(old)
    if new != old:
        ch['name_zh'] = new
        n += 1
    for sec in ch['sections']:
        o = sec.get('mapname_zh') or sec['mapname']
        nn = conv(o)
        if nn != o:
            sec['mapname_zh'] = nn
            n += 1
json.dump(story, io.open(work + '/story_zh.json', 'w', encoding='utf-8'),
          ensure_ascii=False, indent=1)
print('名称简体化 %d 处' % n)
for ch in story['chapters']:
    print(' ', ch.get('name_zh') or ch['name'])

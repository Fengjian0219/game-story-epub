# -*- coding: utf-8 -*-
"""把 epub.py --md 生成的 Markdown 文稿反向解析回 story_zh.json。

用途：交付稿只留了 Markdown（工作目录被清掉）时，仍需改结构（补物品注释、
调整章节）并重新出 EPUB —— 先回读 md，再交给 epub.py。

用法:
  python md2story.py <文稿.md> [--title 书名] [--out story_zh.json]

支持块：章(# ) / 地图(## 地图 N　名) / 事件(**▸ X**) / 人名(**【X】**) /
标记(〔X〕) / 物品与分支(*〔X〕*) / 选项(▷ …) / 台词（其余行）。
行首全角空格数 = 嵌套层级 d。
"""
import io
import json
import os
import re
import sys

RE_MAP = re.compile(r'^##\s*地图\s*(\d+)\s*(?:\u3000|\s)*(.*)$')
RE_EV = re.compile(r'^\*\*▸\s*(.+?)\*\*$')
RE_NAME = re.compile(r'^\*\*【(.+?)】\*\*$')
RE_MARK = re.compile(r'^〔(.+)〕$')
RE_BRACKET = re.compile(r'^\*〔(.+)〕\*$')
RE_CHOICE = re.compile(r'^▷\s*(.*)$')
RE_FNREF = re.compile(r'\[\^(n\d+)\]$')          # 行尾的注释引用
RE_FNDEF = re.compile(r'^\[\^(n\d+)\]:\s*(.*)$')  # 章末的注释定义


def parse(path, title=None):
    raw = io.open(path, encoding='utf-8').read().split('\n')
    chapters, ch, sec = [], None, None
    body = False          # 越过书名与说明
    cond_mode = False     # 位于「本节的条件」小节内
    notes = {}            # 注释编号 -> 文本
    for line in raw:
        s = line.rstrip()
        if not s:
            continue
        if s.startswith('# ') and not body:
            if title is None:
                m = re.match(r'^#\s*《(.+?)》', s)
                title = m.group(1) if m else s[2:].strip()
            body = True
            continue
        if not body:
            continue
        if s == '---':
            continue
        if s.startswith('# '):
            ch = {'name': s[2:].strip(), 'sections': []}
            chapters.append(ch)
            sec = None
            continue
        if s.strip('*') == '本节的条件':
            cond_mode = True
            continue
        m = RE_MAP.match(s)
        if m:
            cond_mode = False
            sec = {'map': int(m.group(1)), 'mapname': m.group(2).strip(), 'blocks': []}
            if ch is None:
                ch = {'name': '（未分章）', 'sections': []}
                chapters.append(ch)
            ch['sections'].append(sec)
            continue
        if sec is None:
            continue
        m = RE_FNDEF.match(s)
        if m:
            notes[m.group(1)] = m.group(2).strip()
            continue
        fn = ''
        m = RE_FNREF.search(s)
        if m:
            fn = m.group(1)
            s = s[:m.start()].rstrip()
        ind = 0
        while ind < len(s) and s[ind] in '\u3000 \t':
            ind += 1
        t = s[ind:]
        d = s[:ind].count('\u3000') + (1 if (' ' in s[:ind] or '\t' in s[:ind]) else 0)

        def add(blk):
            if fn:
                blk['_fn'] = fn
            sec['blocks'].append(blk)

        m = RE_EV.match(t)
        if m:
            add({'t': 'ev', 'd': d, 'x': m.group(1).strip()})
            continue
        m = RE_NAME.match(t)
        if m:
            add({'t': 'name', 'd': d, 'x': m.group(1).strip()})
            continue
        m = RE_MARK.match(t)
        if m:
            add({'t': 'mark', 'd': d, 'x': m.group(1).strip()})
            continue
        m = RE_BRACKET.match(t)
        if m:
            txt = m.group(1).strip()
            kind = ('cond' if cond_mode else
                    'item' if re.match(r'^(获得|入手|消費|消费)', txt) else 'branch')
            add({'t': kind, 'd': d, 'x': txt})
            continue
        m = RE_CHOICE.match(t)
        if m:
            add({'t': 'choice', 'd': d, 'x': '▷ ' + m.group(1).strip()})
            continue
        add({'t': 'say', 'd': d, 'x': t})

    for c in chapters:
        c['sections'] = [s for s in c['sections'] if s['blocks']]
    chapters = [c for c in chapters if c['sections']]
    for c in chapters:
        for s in c['sections']:
            for b in s['blocks']:
                b['zh'] = b['x']
                fid = b.pop('_fn', '')
                if fid and notes.get(fid):
                    b['note'] = notes[fid]
    return {'title': title or '剧情阅读', 'chapters': chapters}


def main():
    if len(sys.argv) < 2:
        print(__doc__)
        raise SystemExit(1)
    src = sys.argv[1]
    arg = lambda k, d='': sys.argv[sys.argv.index(k) + 1] if k in sys.argv else d
    story = parse(src, arg('--title') or None)
    out = arg('--out') or os.path.join(os.path.dirname(os.path.abspath(src)), 'story_zh.json')
    json.dump(story, io.open(out, 'w', encoding='utf-8'), ensure_ascii=False, indent=1)
    n = sum(1 for c in story['chapters'] for s in c['sections']
            for b in s['blocks'] if b['t'] == 'say')
    print('%s  chapters %d  maps %d  say %d'
          % (out, len(story['chapters']),
             sum(len(c['sections']) for c in story['chapters']), n))


if __name__ == '__main__':
    main()

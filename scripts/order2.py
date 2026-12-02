# -*- coding: utf-8 -*-
"""严格按剧情触发顺序排文稿（页级拓扑排序）。

与 order.py 的区别：
  - 排序单元是「事件页」而不是「地图」，同一张地图的后期页不会再被提前到首次进入处；
  - 顺序约束来自三处：同事件页序、地图跳转（DFS 树边）、事件页出现条件的开关
    （谁把它 ON 的，那一页必须排在这页之前）；
  - 章节一律按游玩顺序线性切分，同名篇章不会把后期地图抽到最前。

用法:
  python order2.py <工作目录> [--title 游戏名]
输入: lines.jsonl / edges.json / conds.json / swsets.json / meta.json
输出: story.json / story_ja.md / outline.md
"""
import heapq
import io
import json
import os
import re
import sys
from collections import Counter, defaultdict

UI = re.compile(r'(を手に入れた|を装備した|セーブします|ロードします|'
                r'ＢＰ|ダメージ|戦闘不能|は逃げ出した|を唱えた|を倒した|'
                r'は倒れた|経験値|レベルアップ|'
                r'^\s*[0-9０-９\s\-—―─・。、！？…]+$|'
                r'^[A-Za-z0-9_\s/\\\.\-]+$)')
RUBY = re.compile(r'^[「（(]?\[[ぁ-んァ-ヶー・]+\][」）)]?$')
SYS = re.compile(r'^(\[|※|◆|■|●|【システム】)')
SKIP_EV = re.compile(r'^(EV\d*|イベント\d*|セーブ|アイテム|宝箱|オブジェクト|ダミー|'
                     r'スイッチ|移動|エリア移動|周回アイテム|ダミーイベント)$')
NUMEV = re.compile(r'^(EV|イベント)?\d+$')
GENERIC = {'イベント', 'イベント系', '共通', 'その他', '未分章', '（未分章）'}


def strip_codes(s):
    s = s.replace('\\{', '').replace('\\}', '')
    s = re.sub(r'\\[a-zA-Z]\[[^\]]*\]', '', s)
    s = re.sub(r'\\n[rl]?', '', s)
    s = re.sub(r'\\[a-zA-Z]', '', s)
    s = re.sub(r'\\[>^.|!<]', '', s)
    s = re.sub(r'<\s*【([^】]{1,24})】\s*>', r'【\1】', s)
    s = re.sub(r'\[[ぁ-んァ-ヶー・]+\]', '', s)
    s = s.replace('\\\\', '\\')
    return s.replace('\r\n', '\n').strip()


def main():
    if len(sys.argv) < 2:
        print(__doc__)
        raise SystemExit(1)
    work = sys.argv[1]
    title = '剧情阅读'
    if '--title' in sys.argv:
        title = sys.argv[sys.argv.index('--title') + 1]

    lines = [json.loads(l) for l in io.open(os.path.join(work, 'lines.jsonl'), encoding='utf-8')]
    edges = json.load(io.open(os.path.join(work, 'edges.json'), encoding='utf-8'))
    meta = json.load(io.open(os.path.join(work, 'meta.json'), encoding='utf-8'))
    infos = meta.get('infos') or {}
    sws = meta.get('switches') or ['']

    def jload(name, default):
        p = os.path.join(work, name)
        if os.path.exists(p):
            return json.load(io.open(p, encoding='utf-8'))
        return default

    conds = jload('conds.json', [])
    swsets = jload('swsets.json', [])

    # ---------- 节点：事件页 ----------
    nodes = {}
    for x in lines:
        nodes.setdefault((x['map'], x['eid'], x['page']), []).append(x)
    for k in nodes:
        nodes[k].sort(key=lambda r: (r['seq'], r.get('sub', 0)))

    # ---------- 地图 DFS 前序（= 一条线走到底的游玩顺序） ----------
    adj = defaultdict(list)
    for e in sorted(edges, key=lambda r: (r['map'], r['eid'], r['page'], r['seq'])):
        d = e.get('dest')
        if d and d not in adj[e['map']]:
            adj[e['map']].append(d)

    seq, seen = [], set()

    def dfs(m):
        if m in seen:
            return
        seen.add(m)
        seq.append(m)
        for d in adj.get(m, []):
            dfs(d)

    dfs(meta.get('start_map') or 1)
    # 没有「场所移动」指向的地图：按同一地名分组，插到该组最后一图之后
    for m in [x for x in sorted({k[0] for k in nodes}) if x not in seen]:
        part = chapter_of(m, infos)
        idx = max([i for i, x in enumerate(seq) if chapter_of(x, infos) == part] or [-1])
        seq.insert(idx + 1 if idx >= 0 else len(seq), m)
        seen.add(m)
    rank = {m: i for i, m in enumerate(seq)}

    # ---------- 每个事件页的「出现轮次」 ----------
    # 轮次 = max(本图在游玩顺序中的位置, 本页条件开关最早被 ON 时所在图的位置)
    # 这样靠后期开关才出现的页（例如序章房间里「友爱篇通关」后才开的那段）
    # 会跟着它的开关走到后面，而不会堵在首次进入的位置。
    sw_on = defaultdict(list)
    for r in swsets:
        if r['kind'] != 'sw' or not r.get('value'):
            continue
        sw_on[r['id']].append((r['map'], r['eid'], r['page'], r['seq']))

    def nkey(n):
        return (rank.get(n[0], 10 ** 6), n[1], n[2])

    dep_rank = {}
    for c in conds:
        node = (c['map'], c['eid'], c['page'])
        if node not in nodes:
            continue
        rr = -1
        for sw in (c.get('sw'), c.get('sw2')):
            cand = [q for q in sw_on.get(sw or -1, [])
                    if (q[0], q[1], q[2]) in nodes]
            if cand:
                cand.sort(key=nkey)
                rr = max(rr, rank.get(cand[0][0], -1))
        if rr >= 0:
            dep_rank[node] = rr

    DELAY = 10      # 依赖的开关晚这么多张图以上，才把这一页挪到后面；否则留在原地

    def rnd(node):
        return rank.get(node[0], 0)      # 严格按游玩（地图跳转）顺序，不再受开关条件影响

    br_dest = {}
    for e in edges:
        if e.get('br') is not None:
            br_dest[(e['map'], e['eid'], e['page'], e['br'])] = e['dest']

    # ---------- 排序：轮次 -> 地图前序 -> 事件 -> 页 ----------
    order = sorted(nodes, key=lambda k: (rnd(k), rank.get(k[0], 10 ** 6), k[1], k[2]))

    # ---------- 生成块 ----------
    db = meta.get('db') or {}
    cidx = {(c['map'], c['eid'], c['page']): c for c in conds}

    def mname(names, i):
        return names[i] if isinstance(i, int) and 0 < i < len(names) else ''

    def real(name):
        n = (name or '').strip()
        if not n or re.match(r'^[-ー─―_\s]+$', n):
            return False
        return not re.match(r'^(スイッチ|ＳＷ|SW|ｽｲｯﾁ|変数|Ｖ|V)\s*[0-9０-９]+$', n, re.I)

    def clean_desc(d):
        d = re.sub(r'\\[a-zA-Z]+\[[^\]]*\]', '', d or '')
        d = re.sub(r'\[[^\]]{1,16}\]', '', d)
        return re.sub(r'\s*\n\s*', ' ', d).strip()

    mdict = jload('mapdict.json', {})

    def partof(m):
        return ((mdict.get(str(m)) or {}).get('chapter') or chapter_of(m, infos) or '')

    sections, stats = [], Counter()
    for k in order:
        m, eid, page = k
        _own = rank.get(m, 0)
        _dep = dep_rank.get(k)
        delayed = _dep is not None and _dep - _own >= DELAY
        blocks, last, last_ev = [], None, None
        dep = 0
        for x in nodes[k]:
            code = x['code']
            dep = max(dep, x.get('bd', 0) or 0)
            if code in (126, 127, 128):
                if not x.get('delta'):
                    continue
                rec = db.get('%s:%d' % (x['item'], x['item_id'])) or {}
                nm = x.get('iname') or rec.get('name') or ''
                if not nm:
                    continue
                blocks.append({'t': 'item', 'd': dep,
                               'x': '%s「%s」' % ('入手' if x['delta'] > 0 else '消費', nm)})
                continue
            if code == 108:
                t = strip_codes(x.get('text') or '')
                if t and len(t) <= 30 and re.search(r'(篇|章|ＥＤ|ＥＮＤ|エンド|エピローグ|プロローグ|挿入|クリア|ルート)', t):
                    blocks.append({'t': 'mark', 'd': dep, 'x': t})
                continue
            if code == 102:
                opts = [strip_codes(o) for o in x.get('opts') or []]
                opts = [o for o in opts if o]
                if opts:
                    blocks.append({'t': 'choice', 'd': dep, 'x': '　▷ ' + '／'.join(opts),
                                   'ja': '／'.join(opts)})
                continue
            t = strip_codes(x.get('text') or '')
            if not t or t == last:
                continue
            if UI.search(t) or SYS.match(t) or RUBY.match(t):
                continue
            last = t
            ename = x.get('ename') or ''
            if ename and ename != last_ev and not SKIP_EV.match(ename) and not NUMEV.match(ename):
                act = {0: '调查', 1: '接触', 2: '事件接触'}.get(x.get('trig'))
                blocks.append({'t': 'ev', 'd': dep,
                               'x': '%s（%s）' % (ename, act) if act else ename})
                last_ev = ename
            blocks.append({'t': 'say', 'd': dep, 'x': t})
            stats[m] += 1
        if any(b['t'] == 'say' for b in blocks):
            if sections and sections[-1]['map'] == m and sections[-1]['delayed'] == delayed:
                sections[-1]['blocks'].extend(blocks)
            else:
                sections.append({'map': m, 'mapname': meta['maps'].get(str(m), ''),
                                 'delayed': delayed,
                                 'chapter': partof(m) or '（未分章）',
                                 'blocks': blocks})

    # ---------- 章节：按游玩顺序线性切分 ----------
    valid = {(v or {}).get('chapter') for v in mdict.values()
             if (v or {}).get('chapter') and v['chapter'] not in GENERIC}
    chapters, cur = [], None
    for s in sections:
        cn = s['chapter']
        if valid and cn not in valid:
            cn = ''                      # 不是篇章名的地图分组，跟随当前篇章
        if s.get('delayed') and cur is not None:
            cur['sections'].append(s)       # 被推到后面的页，跟着当前篇章走，不另起一章
        elif (not cn) or cn in GENERIC or cur is None:
            if cur is None:
                cur = {'name': cn if (cn and cn not in GENERIC) else '序章', 'sections': []}
                chapters.append(cur)
            cur['sections'].append(s)
        elif cur['name'] == cn:
            cur['sections'].append(s)
        elif sum(1 for b in s['blocks'] if b['t'] == 'say') < 120 and cur is not None:
            cur['sections'].append(s)      # 一两句的过场，不另起一章
        else:
            cur = {'name': cn, 'sections': [s]}
            chapters.append(cur)

    # 结局/回想类地图不插在主线中间，收到所在篇章末尾
    EDRE = re.compile(r'(ＥＤ|ＥＮＤ|エンド|エンディング|ENDING|終幕|おまけ|回想|エピローグ)', re.I)
    for ch in chapters:
        ed = [x for x in ch['sections'] if EDRE.search(x['mapname'] or '')]
        if ed and len(ed) < len(ch['sections']):
            ch['sections'] = [x for x in ch['sections'] if x not in ed] + ed

    story = {'title': title, 'chapters': chapters}
    json.dump(story, io.open(os.path.join(work, 'story.json'), 'w', encoding='utf-8'),
              ensure_ascii=False, indent=1)

    md = ['# %s（原文·游玩顺序）\n' % title,
          '> 事件页级拓扑排序：同事件页序 → 地图跳转 → 页面开关条件。\n']
    for ch in chapters:
        md.append('\n# %s\n' % ch['name'])
        for s in ch['sections']:
            md.append('\n## 地图 %d %s\n' % (s['map'], s['mapname']))
            for b in s['blocks']:
                if b['t'] == 'ev':
                    md.append('\n**▸ %s**\n' % b['x'])
                elif b['t'] == 'mark':
                    md.append('\n*〔%s〕*\n' % b['x'])
                elif b['t'] in ('cond', 'item', 'branch'):
                    md.append('\n*%s*\n' % b['x'])
                else:
                    md.append(b['x'])
    io.open(os.path.join(work, 'story_ja.md'), 'w', encoding='utf-8').write('\n'.join(md))

    out = ['# %s 目录\n' % title, '\n| 篇章 | 地图 | 地图名 | 台词 |\n|---|---:|---|---:|\n']
    for ch in chapters:
        for s in ch['sections']:
            out.append('| %s | %d | %s | %d |' % (ch['name'], s['map'], s['mapname'],
                                                  sum(1 for b in s['blocks'] if b['t'] == 'say')))
    io.open(os.path.join(work, 'outline.md'), 'w', encoding='utf-8').write('\n'.join(out))

    print('sections %d, chapters %d, lines %d' % (len(sections), len(chapters), sum(stats.values())))
    for ch in chapters:
        n = sum(stats[s['map']] for s in ch['sections'])
        print('  %-20s %3d sec  %5d lines' % (ch['name'], len(ch['sections']), n))


def chapter_of(mid, infos):
    cur = infos.get(str(mid))
    seen = set()
    while cur and cur.get('parent') and str(cur['parent']) in infos:
        pid = str(cur['parent'])
        if pid in seen:
            break
        seen.add(pid)
        cur = infos.get(pid)
    return (cur or {}).get('name') or ''


if __name__ == '__main__':
    main()

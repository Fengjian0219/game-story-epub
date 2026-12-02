# -*- coding: utf-8 -*-
"""按游玩顺序（地图跳转 + 事件页）把文本排成连续文稿。

用法:
  python order.py <工作目录> [--title 游戏名]

输入: lines.jsonl / edges.json / meta.json（由 rmdata.py 生成）
输出:
  story.json   结构化文稿（章节 -> 地图 -> 段落）
  story_ja.md  原文文稿，供人工核对顺序
  outline.md   章节/地图/台词数清单
"""
import io
import json
import os
import re
import sys
from collections import Counter, OrderedDict, defaultdict

CODES = [('\\{', ''), ('\\}', ''), ('\\\\', '\\')]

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


def strip_codes(s):
    s = s.replace('\\{', '').replace('\\}', '')
    s = re.sub(r'\\[a-zA-Z]\[[^\]]*\]', '', s)      # \c[3] \C[1] \V[2] \N[1]
    s = re.sub(r'\\n[rl]?', '', s)                   # 本作把 \n / \nr 当换行+对齐标记
    s = re.sub(r'\\[a-zA-Z]', '', s)                 # 残留 \G \C 等
    s = re.sub(r'\\[>^.|!<]', '', s)
    s = re.sub(r'<\s*【([^】]{1,24})】\s*>', r'【\1】', s)   # <【角色】> 名牌
    s = re.sub(r'\[[ぁ-んァ-ヶー・]+\]', '', s)
    s = s.replace('\\\\', '\\')
    return s.replace('\r\n', '\n').strip()


def chapter_of(mid, infos):
    """用 MapInfos 的父子树取顶层名字作为篇章名。"""
    cur = infos.get(str(mid))
    seen = set()
    while cur and cur.get('parent') and str(cur['parent']) in infos:
        pid = str(cur['parent'])
        if pid in seen:
            break
        seen.add(pid)
        cur = infos.get(pid)
    return (cur or {}).get('name') or ''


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
    db = meta.get('db') or {}
    sws = meta.get('switches') or []
    vrs = meta.get('variables') or []
    conds = []
    cpath = os.path.join(work, 'conds.json')
    if os.path.exists(cpath):
        conds = json.load(io.open(cpath, encoding='utf-8'))
    cidx = {(c['map'], c['eid'], c['page']): c for c in conds}
    # 选项分支去往哪张地图（分支线）
    br_dest = {}
    for e in edges:
        if e.get('br') is not None:
            br_dest[(e['map'], e['eid'], e['page'], e['br'])] = e['dest']

    def mname(names, i):
        return names[i] if isinstance(i, int) and 0 < i < len(names) else ''

    def real(name):
        """开关/变量名有意义（不是 スイッチ1 / ---- 这种占位）"""
        n = (name or '').strip()
        if not n or re.match(r'^[-ー─―_\s]+$', n):
            return False
        return not re.match(r'^(スイッチ|ＳＷ|SW|ｽｲｯﾁ|変数|Ｖ|V)\s*[0-9０-９]+$', n, re.I)

    def clean_desc(d):
        d = re.sub(r'\\[a-zA-Z]+\[[^\]]*\]', '', d or '')   # \I[532] \V[58]
        d = re.sub(r'\\[a-zA-Z]+', '', d)
        return re.sub(r'\s*\n\s*', ' ', d).strip()

    def cond_text(c):
        """事件页出现条件 -> 一行说明（物品带说明，开关给名字；纯变量进度不写）"""
        parts = []
        if c.get('item'):
            rec = db.get('item:%d' % c['item']) or {}
            nm = rec.get('name') or ('アイテム%d' % c['item'])
            d = clean_desc(rec.get('desc'))
            parts.append('必要アイテム「%s」%s' % (nm, ('：' + d) if d else ''))
        if c.get('sw') and real(mname(sws, c['sw'])):
            parts.append('スイッチ「%s」ON' % mname(sws, c['sw']))
        if c.get('sw2') and real(mname(sws, c['sw2'])):
            parts.append('スイッチ「%s」ON' % mname(sws, c['sw2']))
        return '／'.join(parts)

    # ---------- 游玩顺序：沿「场所移动」DFS ----------
    adj = defaultdict(list)
    for e in edges:
        if e['dest'] and e['dest'] not in adj[e['map']]:
            adj[e['map']].append(e['dest'])
    order, seen = [], set()

    def dfs(m):
        if m in seen:
            return
        seen.add(m)
        order.append(m)
        for d in adj.get(m, []):
            dfs(d)

    dfs(meta.get('start_map') or 1)
    for m in sorted({x['map'] for x in lines}):
        if m not in seen:
            order.append(m)
            seen.add(m)

    # ---------- 收文本 ----------
    by = defaultdict(list)
    seen_ce = set()
    for x in lines:
        if x.get('code_') == 117:
            key = (x['ce'], x['seq'], x.get('text') or '')
            if key in seen_ce:
                continue
            seen_ce.add(key)
        if x['code'] in (401, 405):
            by[x['map']].append(('say', x))
        elif x['code'] == 102:
            by[x['map']].append(('choice', x))
        elif x['code'] == 108:
            t = strip_codes(x['text'])
            if t and len(t) <= 30 and re.search(r'(篇|章|ＥＤ|ＥＮＤ|エンド|エピローグ|プロローグ|挿入|クリア|ルート)', t):
                by[x['map']].append(('mark', x))
        elif x['code'] in (126, 127, 128):
            by[x['map']].append(('item', x))


    sections = []
    stats = Counter()
    for m in order:
        seq = sorted(by.get(m, []), key=lambda r: (r[1]['eid'], r[1]['page'], r[1]['seq'], r[1].get('sub', 0)))
        blocks, last, last_ev, last_key = [], None, None, None
        last_br, last_opts = None, None
        for kind, x in seq:
            dep = x.get('bd', 0) or 0
            if kind == 'item':
                if not x.get('delta'):
                    continue
                rec = db.get('%s:%d' % (x['item'], x['item_id'])) or {}
                nm = x.get('iname') or rec.get('name') or ''
                if not nm:
                    continue
                # 说明作为脚注（注释链接）附在物品行后，不打断正文
                desc = clean_desc(rec.get('desc'))
                blk = {'t': 'item', 'd': dep,
                       'x': '%s「%s」' % ('入手' if x['delta'] > 0 else '消費', nm)}
                if desc:
                    blk['note'] = '%s：%s' % (nm, desc)
                blocks.append(blk)
                continue
            if kind == 'mark':
                blocks.append({'t': 'mark', 'd': dep, 'x': strip_codes(x['text'])})
                continue
            if kind == 'choice':
                opts = [strip_codes(o) for o in x['opts']]
                opts = [o for o in opts if o]
                if not opts:
                    continue
                last_opts = opts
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
            sections.append({
                'map': m,
                'mapname': meta['maps'].get(str(m), ''),
                'chapter': chapter_of(m, infos) or '（未分章）',
                'blocks': blocks,
            })

    # 章节：默认按 MapInfos 顶层名归类；--linear 按游玩顺序切成连续段落，
    # 无独立分组的「イベント」类地图并入当前段落，避免把中后期剧情抽到最前面。
    GENERIC = {'イベント', 'イベント系', '共通', 'その他', '未分章', '（未分章）'}
    if '--linear' in sys.argv:
        chapters, cur = [], None
        for s in sections:
            cn = s['chapter']
            if (not cn) or cn in GENERIC:
                if cur is None:
                    cur = {'name': '序章', 'sections': []}
                    chapters.append(cur)
                cur['sections'].append(s)
            elif cur is not None and cur['name'] == cn:
                cur['sections'].append(s)
            elif cur is not None and sum(1 for b in s['blocks'] if b['t'] == 'say') < 120:
                cur['sections'].append(s)      # 一两句的过场，不另起一章
            else:
                cur = {'name': cn, 'sections': [s]}
                chapters.append(cur)
        chapter_list = chapters
    else:
        chapters = OrderedDict()
        for s in sections:
            chapters.setdefault(s['chapter'], []).append(s)
        chapter_list = [{'name': k, 'sections': v} for k, v in chapters.items()]

    story = {'title': title, 'chapters': chapter_list}
    json.dump(story, io.open(os.path.join(work, 'story.json'), 'w', encoding='utf-8'),
              ensure_ascii=False, indent=1)

    md = ['# %s（原文·游玩顺序）\n' % title,
          '> 由事件数据还原：从起始地图沿「场所移动」遍历，'
          '地图内按事件页→事件编号排序，公共事件按调用位置展开。\n']
    for ch in story['chapters']:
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

    out = ['# %s 目录\n' % title,
           '\n| 篇章 | 地图 | 地图名 | 台词 |\n|---|---:|---|---:|\n']
    for ch in story['chapters']:
        for s in ch['sections']:
            out.append('| %s | %d | %s | %d |' % (ch['name'], s['map'], s['mapname'],
                                                  sum(1 for b in s['blocks'] if b['t'] == 'say')))
    io.open(os.path.join(work, 'outline.md'), 'w', encoding='utf-8').write('\n'.join(out))

    total = sum(stats.values())
    print('maps %d, chapters %d, lines %d' % (len(sections), len(chapter_list), total))
    for ch in chapter_list:
        n = sum(stats[s['map']] for s in ch['sections'])
        print('  %-24s %3d maps  %5d lines' % (ch['name'], len(ch['sections']), n))


if __name__ == '__main__':
    main()

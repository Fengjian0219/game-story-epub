# -*- coding: utf-8 -*-
"""in the heart：按游戏固有章节（1章〜6章 + 终章）重排剧情。

每章的剧情由专属开关（鳩N / 織和香N / 咲歩歌N / 六佑実N / 千紗智N）与
章边界开关（咲歩歌と出会う / 〜クリア / 〜帰宅後 / 天界編導入 …）标记。
先给每个事件页定「章 + 章内节拍」，再按章分节输出（同一地图在不同节拍会被拆开）。
"""
import io
import json
import os
import re
from collections import Counter, defaultdict

WORK = os.environ.get('ITH_WORK', '.')
OLD = os.environ.get('ITH_OLD', '')
OUT = os.environ.get('ITH_OUT', '')

CHA = ['ch1', 'ch2', 'ch3', 'ch4', 'ch5', 'ch6', 'end', 'ex']
CNAME = {'ch1': '第1章　序章', 'ch2': '第2章　咲步歌篇', 'ch3': '第3章　织和香篇',
         'ch4': '第4章　鸠穗篇', 'ch5': '第5章　六佑实篇', 'ch6': '第6章　千纱智篇',
         'end': '终章　天界篇', 'ex': '附：体验版与废弃地图'}

PRE = [('鳩穂', 'ch4'), ('鳩', 'ch4'), ('織和香', 'ch3'), ('咲歩歌', 'ch2'),
       ('六佑実', 'ch5'), ('六佑', 'ch5'), ('千紗智', 'ch6')]

FRAME = {
    243: ('ch2', 0), 249: ('ch2', 0.5), 250: ('ch2', 80), 251: ('ch2', 82),
    252: ('ch2', 84), 253: ('ch2', 86), 256: ('ch2', 88),
    254: ('ch3', 0), 255: ('ch3', 0), 257: ('ch3', 0), 258: ('ch3', 0.5),
    259: ('ch3', 80), 260: ('ch3', 82),
    261: ('ch4', 0.5), 262: ('ch4', 0.5), 263: ('ch4', 0.5), 264: ('ch4', 0.5),
    265: ('ch4', 0.5), 266: ('ch4', 80), 268: ('ch4', 82),
    267: ('ch5', 0.5), 269: ('ch5', 0.5), 270: ('ch5', 0.5), 271: ('ch5', 0.5),
    272: ('ch5', 80), 274: ('ch5', 82),
    273: ('ch6', 0.5), 275: ('ch6', 0.5), 276: ('ch6', 0.5), 277: ('ch6', 0.5),
    278: ('ch6', 80), 280: ('ch6', 82),
    281: ('end', 0), 282: ('end', 1), 283: ('end', 2), 284: ('end', 3),
    285: ('end', 4), 287: ('end', 5), 288: ('end', 6), 286: ('end', 7),
    290: ('end', 8), 291: ('end', 9), 289: ('end', 99),
}

EX_MAPS = {158, 87, 130, 138, 141, 226}

MANUAL = {'▷ はい／いいえ': '▷ 是／否',
          '手は洗わないでおこう……。': '……就不洗手了吧。'}
FIX = [('一ノ手', '一之手')]
END_MAPS = {200, 201, 202, 205, 210}

DEF = {'さくたろうの部屋': None, '街中': 'ch1', '織和香': 'ch3', '六佑実': 'ch5',
       '鳩穂': 'ch4', '咲歩歌': 'ch2', '千紗智住宅外': 'ch6', '天界': 'end'}

ROUTE_RE = re.compile(r'^(鳩穂|鳩|織和香|咲歩歌|六佑実|六佑|千紗智)\D{0,6}?(\d+)')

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
UI2 = [re.compile(p) for p in (
    r'^\*{2,}.*\*{2,}$', r'セーブしますか|ロードしますか|スキップしますか|観ますか|よろしいですか',
    r'^※', r'キーを押|矢印キー')]

NAMES = """六佑実 鳩穂 千紗智 咲歩歌 織和香 ラプツェ 青葉 優理那 十桃実 幸之 八椰実 七海名
遥樹 陽 さくたろう 日摘 夢子 明日音 ハレナ 依心 宇桜子 高島 谷村 上官 瀬田 苺子 シラ ナターシャ
同級生 父 母 客 下級生 女性 鳩穂の父 鳩穂の母 女子生徒 彼氏 店長 理事長 学生 内部生 看護師
会員 男 天使の男性 天使の女性 住人 家政婦 同僚 運転手 依心の母 医師 委員長 男性 担任 先生
友達 依心の父 先輩女性 影坂女子大学 色白の少女 外部生 業者 顧問 色白の子 警備員 長身の女性
国家警察 教師 社員 甲東学院大学 警察官 医者 メール相手 咲歩歌の母 通行人 通行人１ 通行人２
通行人３ 通行人４ 店員 少女 少年 老婆 老人 声 女 子供 赤ん坊 生徒 部員 職員 受付 案内人""".split()


def norm(s):
    return re.sub(r'[\s\u3000]+', '', s)


NAME_SET = {norm(n) for n in NAMES}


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
    lines = [json.loads(l) for l in io.open(os.path.join(WORK, 'lines.jsonl'), encoding='utf-8')]
    edges = json.load(io.open(os.path.join(WORK, 'edges.json'), encoding='utf-8'))
    meta = json.load(io.open(os.path.join(WORK, 'meta.json'), encoding='utf-8'))
    conds = json.load(io.open(os.path.join(WORK, 'conds.json'), encoding='utf-8'))
    swsets = json.load(io.open(os.path.join(WORK, 'swsets.json'), encoding='utf-8'))
    sw = meta['switches']
    infos = meta['infos']
    db = meta.get('db') or {}

    def swn(i):
        return (sw[i] or '').strip() if isinstance(i, int) and 0 < i < len(sw) else ''

    def folder(mid):
        cur = infos.get(str(mid))
        seen = set()
        while cur and cur.get('parent') and str(cur['parent']) in infos:
            pid = str(cur['parent'])
            if pid in seen:
                break
            seen.add(pid)
            cur = infos.get(pid)
        return (cur or {}).get('name') or ''

    def chap_of_sw(i):
        if not isinstance(i, int) or i <= 0:
            return None
        if i in FRAME:
            return FRAME[i]
        nm = swn(i)
        if not nm:
            return None
        if ROUTE_RE.match(nm):
            for p, c in PRE:
                if nm.startswith(p):
                    return (c, int(ROUTE_RE.match(nm).group(2)))
        if 2 <= i <= 14:
            return ('ch1', i - 1)
        return None

    # ---- 每页的章与节拍 ----
    reqs, sets = defaultdict(set), defaultdict(set)
    for c in conds:
        k = (c['map'], c['eid'], c['page'])
        for f in ('sw', 'sw2'):
            if c.get(f):
                reqs[k].add(c[f])
    for x in swsets:
        if x['kind'] == 'sw' and x.get('value') == 1:
            sets[(x['map'], x['eid'], x['page'])].add(x['id'])

    pages = defaultdict(list)
    for x in lines:
        k = (x['map'], x['eid'], x['page'])
        if not pages[k]:
            pages[k] = []
        pages[k].append(x)

    info = {}
    for k in pages:
        cands = []
        for i in set(reqs.get(k, ())) | set(sets.get(k, ())):
            r = chap_of_sw(i)
            if r:
                cands.append(r)
        if cands:
            ch = max((c for c, _ in cands), key=CHA.index)
            info[k] = [ch, max(b for c, b in cands if c == ch)]
        else:
            info[k] = [None, None]

    # 事件内兜底：同事件其它页有章则继承（节拍取最近页）
    for k, v in info.items():
        if v[0] is None:
            mid, eid, page = k
            sib = [(info[(m2, e2, p2)][1], p2) for (m2, e2, p2) in info
                   if m2 == mid and e2 == eid and info[(m2, e2, p2)][0]]
            if sib:
                sib.sort(key=lambda t: abs(t[1] - page))
                v[0] = info[(mid, eid, sib[0][1])][0]
                v[1] = sib[0][0]

    # 地图级兜底
    for k, v in info.items():
        mid = k[0]
        if mid in EX_MAPS:
            info[k] = ['ex', 50]
            continue
        if v[0] is None:
            if mid in END_MAPS:
                v[0] = 'end'
            else:
                d = DEF.get(folder(mid))
                if d:
                    v[0] = d
                else:
                    sib = [info[(m2, e2, p2)][0] for (m2, e2, p2) in info
                           if m2 == mid and info[(m2, e2, p2)][0]]
                    v[0] = Counter(sib).most_common(1)[0][0] if sib else 'ch1'
        if v[1] is None:
            sib = sorted(info[(m2, e2, p2)][1] for (m2, e2, p2) in info
                         if m2 == mid and info[(m2, e2, p2)][0] == v[0]
                         and info[(m2, e2, p2)][1] is not None)
            v[1] = sib[len(sib) // 2] if sib else 50

    # ---- 遍历序（同节拍内的地图先后） ----
    adj = defaultdict(list)
    for e in edges:
        if e['dest'] and e['dest'] not in adj[e['map']]:
            adj[e['map']].append(e['dest'])
    visited, dorder = set(), {}

    def dfs(m):
        if m in visited:
            return
        visited.add(m)
        dorder[m] = len(dorder)
        for d in adj.get(m, []):
            dfs(d)

    dfs(meta.get('start_map') or 1)
    for m in sorted({x['map'] for x in lines}):
        if m not in visited:
            dfs(m)

    def pkey(k):
        ch = info[k][0]
        if ch in ('ch1', 'end', 'ex'):
            return (0, dorder.get(k[0], 999), k[1], k[2])
        return (info[k][1], dorder.get(k[0], 999), k[1], k[2])

    # ---- 生成块 ----
    def clean_desc(d):
        d = re.sub(r'\\[a-zA-Z]+\[[^\]]*\]', '', d or '')
        d = re.sub(r'\\[a-zA-Z]+', '', d)
        return re.sub(r'\s*\n\s*', ' ', d).strip()

    def build_page(mid, eid, page):
        out, last, last_ev = [], None, None
        for x in sorted(pages[(mid, eid, page)], key=lambda r: (r['seq'], r.get('sub', 0))):
            dep = x.get('bd', 0) or 0
            if x['code'] in (126, 127, 128):
                if not x.get('delta'):
                    continue
                rec = db.get('%s:%d' % (x['item'], x['item_id'])) or {}
                nm = x.get('iname') or rec.get('name') or ''
                if not nm:
                    continue
                blk = {'t': 'item', 'd': dep,
                       'x': '%s「%s」' % ('入手' if x['delta'] > 0 else '消費', nm)}
                desc = clean_desc(rec.get('desc'))
                if desc:
                    blk['note'] = '%s：%s' % (nm, desc)
                out.append(blk)
                continue
            if x['code'] == 102:
                opts = [strip_codes(o) for o in x['opts']]
                opts = [o for o in opts if o]
                if opts:
                    out.append({'t': 'choice', 'd': dep, 'x': '▷ ' + '／'.join(opts)})
                continue
            if x['code'] == 108:
                t = strip_codes(x['text'])
                if t and len(t) <= 30 and re.search(r'(篇|章|ＥＤ|ＥＮＤ|エンド|エピローグ|プロローグ|挿入|クリア|ルート)', t):
                    out.append({'t': 'mark', 'd': dep, 'x': t})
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
                out.append({'t': 'ev', 'd': dep,
                            'x': '%s（%s）' % (ename, act) if act else ename})
                last_ev = ename
            out.append({'t': 'say', 'd': dep, 'x': t})
        return out

    # 旧译文
    old = json.load(io.open(OLD, encoding='utf-8'))
    tr, mapzh = {}, {}
    for ch in old['chapters']:
        for sec in ch['sections']:
            if sec.get('mapname_zh'):
                mapzh[sec['map']] = sec['mapname_zh']
            for b in sec['blocks']:
                x = b.get('x') or ''
                if x and b.get('zh'):
                    tr.setdefault(x, b['zh'])

    # ---- 组稿：章 -> 连续同图页块 ----
    secs = []
    for ch in CHA:
        keys = [k for k in pages if info[k][0] == ch]
        keys.sort(key=pkey)
        cur, curmap, rep = [], None, {}
        for k in keys:
            if curmap is not None and k[0] != curmap:
                secs.append((ch, curmap, cur))
                cur = []
            curmap = k[0]
            cur += build_page(*k)
        if cur:
            secs.append((ch, curmap, cur))

    chapters = []
    for ch in CHA:
        ss = [x for x in secs if x[0] == ch]
        if not ss:
            continue
        outsecs = []
        for _, mid, blocks in ss:
            # 说话人/系统提示清理
            kept = []
            for b in blocks:
                x = b['x']
                if b['t'] == 'mark':
                    continue
                if b['t'] in ('say', 'choice') and any(p.search(x) for p in UI2):
                    continue
                if b['t'] in ('say', 'ev') and norm(x) in NAME_SET and len(x) <= 12:
                    b = {'t': 'name', 'x': norm(x)}
                kept.append(b)
            pruned = []
            for i, b in enumerate(kept):
                if b['t'] == 'name' and i + 1 < len(kept) and kept[i + 1]['t'] == 'name':
                    continue
                if pruned and b['t'] in ('say', 'ev') and b['x'] == pruned[-1]['x'] \
                        and b['t'] == pruned[-1]['t']:
                    continue
                pruned.append(b)
            if not any(b['t'] == 'say' for b in pruned):
                continue
            for b in pruned:
                for a, c in FIX:
                    if b.get('zh'):
                        b['zh'] = b['zh'].replace(a, c)
                x = b['x']
                b['zh'] = (b.get('zh') or tr.get(x) or tr.get(x.lstrip('\u3000 '))
                           or MANUAL.get(x) or (x if b['t'] in ('ev', 'name') else ''))
            nm = meta['maps'].get(str(mid), '')
            zh = mapzh.get(mid) or tr.get(nm) or nm
            rep[mid] = rep.get(mid, 0) + 1
            suffix = '' if rep[mid] == 1 else ('（续）' if rep[mid] == 2 else '（续%d）' % (rep[mid] - 1))
            outsecs.append({'map': mid, 'mapname': nm, 'mapname_zh': zh + suffix,
                            'blocks': pruned})
        chapters.append({'name': CNAME[ch], 'sections': outsecs})

    story = {'title': 'in the heart', 'chapters': chapters,
             'subtitle': '按游戏章节顺序',
             'note': '按游戏本篇 1〜6 章的顺序排列：章 → 场景 → 台词。'
                     '同一地点在不同章节/时段再次出现时，会以「（续）」另起一节。'
                     '日文原文经统一术语表翻译，系统提示、菜单与音轨解说已剔除。'}
    json.dump(story, io.open(OUT, 'w', encoding='utf-8'), ensure_ascii=False, indent=1)

    tot = 0
    for ch in chapters:
        n = sum(1 for s in ch['sections'] for b in s['blocks'] if b['t'] == 'say')
        tot += n
        print('%-16s %3d secs %6d say' % (ch['name'], len(ch['sections']), n))
        for s in ch['sections']:
            k = sum(1 for b in s['blocks'] if b['t'] == 'say')
            print('     %4d %-26s %5d' % (s['map'], s['mapname_zh'][:26], k))
    miss = sum(1 for ch in chapters for s in ch['sections'] for b in s['blocks'] if not b.get('zh'))
    print('say total', tot, '| missing zh', miss)


if __name__ == '__main__':
    main()

# -*- coding: utf-8 -*-
import os
"""芥花：《剧情阅读文档》按游戏结构重排。

依据（全部来自游戏数据，不靠猜）：
  * MapInfos 顶层父子树 —— 作者自己给地图分的组：
      1 暗転(2 刑具置き場, 50 最初の部屋, 9 テストマップ) / 3 無意識下の現実(+141 辺獄の再生針)
      60 旧グリニッジ(61 書墓, 62 治療院, 63 罪人郷, 64 ソルト, 65 夢, 66 柱, 103 屋上…)
      52 ムカデ邸(53 入口, 54 1F左, 55 1F右, 80 庭) / 4 友愛…+15 逆さロンドン塔 / 42 選帝侯(+138 ED)
  * 变量表里的进度号：47 書墓 / 48 病院 / 49 罪人郷 / 50 ソルト / 51 夢 / 52 セイラ
    —— 与上面 61→66 的编号顺序一致，即作者设计的自由篇小区域顺序。
  * 「场所移动」边：决定各区域内部的先后（入口 → 深处 → 出口）。
  * 9 テストマップ 没有任何出入口，内部自称“测试版/战斗平衡性测试”，属体验版遗留 → 附录。
  * 141 辺獄の再生針 是通关后开启的音乐室（事件以「平等クリア/友愛クリア」开关为条件）→ 附录。
    此前漏收（152 句），本次补入。

用法: python reorder_acka.py <story_zh.json> <lines.jsonl> <meta.json> <已翻译.json> <out.json>
"""
import io
import json
import re
import sys

sys.path.insert(0, os.environ.get('SKILL_SCRIPTS', '.'))
import order as O  # 复用 strip_codes / 正则

SEP = '\u3000'

# ---- 章内顺序（地图号），注释即分组依据 ----
FREE = [  # 自由篇：旧グリニッジ
    103, 104, 105, 106, 107, 108, 110, 109,   # 屋上→断头台→子午线→梯子→1F→右侧→地下街→左侧（GIS 街区本体）
    135,                                      # 醜聞連座（挂在 103 下的独立建筑）
    130, 61, 85, 111, 112, 117,               # 書墓（变量47）
    131, 62, 122, 123, 128, 127, 124, 125, 126, 129,  # 治療院（变量48 病院）
    63, 115, 132, 133, 134,                   # 罪人郷（变量49）
    64, 67, 68, 69, 70,                       # ソルトロード（变量50）
    65, 101, 102, 113, 114, 116,              # 夢の熾り（变量51）
    66, 100, 97, 98, 99, 118, 119, 120, 121,  # ハングリーピラー（变量52 セイラ）
]
EQUAL = [  # 平等篇：ムカデ邸
    75,                                       # 使用人室（平等の書 的落点）
    80, 83, 52,                               # 庭１→庭２→邸宅外观
    53,                                       # エントランス（宅邸中枢）
    56, 57, 79, 87, 88,                       # 姫の部屋→寝室→地下室→地下室２→下水
    58, 89,                                   # 書斎→書斎_炎上
    59,                                       # 食堂
    54, 71, 81, 93, 94,                       # １Ｆ左廊下→応接室→ペネトレーター→裁判所→シャワー室
    72, 73, 86,                               # 客間_左→通用口_左→通用口_外
    55, 74, 76, 90, 91,                       # １Ｆ右廊下→厨房→客間_右→密室→廊下後半
    77, 92, 78, 84,                           # ムカデ塔１→２_ハシゴ→離れ前→離れ中
    82,                                       # ムカデ邸_門（→ 選帝侯の間）
]
FRIEND = [  # 友爱篇：友愛＋逆さロンドン塔
    44, 4, 6, 7,                              # 友愛１→２→３→ＷＴ字路（岔路口）
    51, 19, 14, 20,                           # 休憩室_外→休憩室→奥→屋上
    17, 136, 137, 18, 43,                     # 庭園_上→白草_入口→白草庭園→庭園_地下→塔への道
    16, 26, 27,                               # 友愛４→友愛横道１→ラブルパイルγ
    10, 28, 139, 140,                         # 通用口1→友愛横道２→通用口２→通用口３
    15, 11, 12, 13, 46, 45, 21, 24, 25, 96, 95, 30, 33,   # 塔外观→入口→獣刑コロッセオ→階段Ａ→水路Ｃ(＋拷問部屋Ａ)→階段Ｂ→水路Ａ→隠し部屋→井戸入口→キングズウェル→階段Ｃ→水路Ｄ
    31, 32, 34, 35, 36,                           # 地下２Ａ→地下２Ｂ→地下２Ｃ→星の前→アブラクサスの星
    22, 23, 37, 38, 39, 40, 41, 48, 49,       # プレス前→プレスヤード１→２→３→クイーンズハウス→基底部→地下牢→地下牢B→ゴール
]
PRO = [1, 50, 3]
END = [42, 138]
APP_DEATH = [2]
APP_NG = [1, 141]          # 地图 1 的第二份（通关后）；141 音乐室
APP_TEST = [9]

CHAPTERS = [
    ('序章　暗转与无意识下的现实', PRO),
    ('自由篇　旧格林尼治', FREE),
    ('平等篇　蜈蚣宅邸', EQUAL),
    ('友爱篇　倒吊伦敦塔', FRIEND),
    ('终章　选帝侯之室与ED房间', END),
    ('附一：死因回想（系统菜单）', APP_DEATH),
    ('附二：周回与二周目要素', APP_NG),
    ('附三：测试地图（体验版遗留）', APP_TEST),
]

MANUAL = {
    '▷ はい／いいえ': '▷ 是／否',
    'はい': '是',
    'いいえ': '否',
    '手は洗わないでおこう……。': '……就不洗手了吧。',
    '一ノ手': '一之手',
}
# 事件名（▸ 标题）里残留的日文
EVFIX = {
    '赤まりも入手2': '入手红球藻2',
    '赤まりも': '红球藻',
    '辺獄の再生針': '边狱的再生针（音乐室）',
}
# 地图名残留日文
MAPNAME = {141: '边狱的再生针（音乐室）'}
FIX = [('一ノ手', '一之手')]
# 术语统一（对照游戏内术语表：谷野まみ→谷野真美；友愛篇→友爱篇）
TERMFIX = [('悠爱篇', '友爱篇'), ('谷野美野', '谷野真美'), ('谷野美津', '谷野真美')]
UI = O.UI
SYS = O.SYS
RUBY = O.RUBY
SKIP_EV = O.SKIP_EV
NUMEV = O.NUMEV


def clean_desc(d):
    d = re.sub(r'\\[a-zA-Z]+\[[^\]]*\]', '', d or '')
    d = re.sub(r'\\[a-zA-Z]+', '', d)
    return re.sub(r'\s*\n\s*', ' ', d).strip()


RUBY_TAIL = re.compile(r'^(.+?)[\u3000 ]+([ぁ-んァ-ヶー・][ぁ-んァ-ヶー・\s]*)$')


def strip_ruby(t):
    """去掉人名牌后面的读音：`潟湖边 奥科娜　かたこべ おこな` → `潟湖边 奥科娜`。"""
    m = RUBY_TAIL.match(t or '')
    if m and re.search(r'[\u4e00-\u9fff]', m.group(1)) \
            and not re.search(r'[\u4e00-\u9fff]', m.group(2)):
        return m.group(1).strip()
    return t


def build_section(mid, rows, meta, tr, ename_ok=True):
    """把一张地图的台词做成 section（与 order.py 的块规则一致）。"""
    db = meta.get('db') or {}
    seq = sorted(rows, key=lambda r: (r['eid'], r['page'], r['seq'], r.get('sub', 0)))
    blocks, last, last_ev = [], None, None
    for x in seq:
        code = x['code']
        dep = 0
        if code == 102:
            opts = [O.strip_codes(o) for o in x['opts']]
            opts = [o for o in opts if o]
            if not opts:
                continue
            ja = '／'.join(opts)
            zh = '／'.join(MANUAL.get(o, tr.get(o, o)) for o in opts)
            blocks.append({'t': 'choice', 'd': dep, 'x': '　▷ ' + zh, 'ja': ja})
            continue
        if code in (126, 127, 128):
            rec = db.get('%s:%d' % (x['item'], x['item_id'])) or {}
            nm = x.get('iname') or rec.get('name') or ''
            if not nm:
                continue
            delta = x.get('delta') or 0
            # 宝箱/周回道具常把增减记成 0，只在消息里写「手に入れた」
            if delta == 0:
                got = any('手に入れた' in (r.get('text') or '')
                          for r in rows if r['eid'] == x['eid']
                          and r['page'] == x['page'] and r['code'] == 401)
                if not got:
                    continue
                delta = 1
            desc = clean_desc(rec.get('desc'))
            blk = {'t': 'item', 'd': dep, 'x': '%s「%s」' % ('入手' if delta > 0 else '消費', nm)}
            if desc:
                blk['note'] = '%s：%s' % (nm, desc)
            blocks.append(blk)
            continue
        if code in (401, 405):
            t = O.strip_codes(x.get('text') or '')
            if not t or t == last:
                continue
            if UI.search(t) or SYS.match(t) or RUBY.match(t):
                continue
            last = t
            ename = x.get('ename') or ''
            if ename_ok and ename and ename != last_ev and not SKIP_EV.match(ename) and not NUMEV.match(ename):
                act = {0: '调查', 1: '接触', 2: '事件接触'}.get(x.get('trig'))
                blocks.append({'t': 'ev', 'd': dep, 'x': '%s（%s）' % (ename, act) if act else ename})
                last_ev = ename
            zh = MANUAL.get(t) or tr.get(t) or t
            for a, b in FIX:
                zh = zh.replace(a, b)
            zh = strip_ruby(zh)
            blocks.append({'t': 'say', 'd': dep, 'x': t, 'zh': zh})
    return {'map': mid,
            'mapname': meta['maps'].get(str(mid), ''),
            'blocks': blocks}


def main():
    story_p, lines_p, meta_p, tr_p, out_p = sys.argv[1:6]
    story = json.load(io.open(story_p, encoding='utf-8'))
    rows = [json.loads(l) for l in io.open(lines_p, encoding='utf-8')]
    meta = json.load(io.open(meta_p, encoding='utf-8'))
    tr = json.load(io.open(tr_p, encoding='utf-8'))

    have = {}
    for ch in story['chapters']:
        for s in ch['sections']:
            have.setdefault(s['map'], s)
    # 附录里的「地图 1（通关后）」是同一张图的一个事件页，不是序章那份，单独取
    ng_map1 = None
    for ch in story['chapters']:
        if ch['name'].startswith('附：周回'):
            for s in ch['sections']:
                if s['map'] == 1:
                    ng_map1 = s
    if ng_map1 is not None:
        have['__ng1__'] = ng_map1
    APP_NG_MAPS = ['__ng1__', 141]

    bymap = {}
    for r in rows:
        bymap.setdefault(r['map'], []).append(r)

    new_chs = []
    for name, maps in CHAPTERS:
        if name.startswith('附二'):
            maps = APP_NG_MAPS
        secs = []
        for mid in maps:
            if mid in have:
                secs.append(have[mid])
            elif mid in bymap:
                secs.append(build_section(mid, bymap[mid], meta, tr))
            else:
                print('  ! map %s 无台词，跳过' % mid)
        if secs:
            new_chs.append({'name': name, 'sections': secs})

    story['chapters'] = new_chs
    # 统一收拾：地图名 / 事件名 / 选项里的残留日文与译名不一致
    for ch in new_chs:
        if ch['name']:
            for a, c in TERMFIX:
                ch['name'] = ch['name'].replace(a, c)
        for s in ch['sections']:
            if s['map'] in MAPNAME:
                s['mapname'] = MAPNAME[s['map']]
            for b in s['blocks']:
                if b['t'] in ('ev', 'mark'):
                    for a, c in EVFIX.items():
                        b['x'] = b['x'].replace(a, c)
                    b['zh'] = b['x']          # 事件名/章节标记本身就是中文标签
                for k in ('x', 'zh'):
                    if b.get(k):
                        v = b[k].replace('是／不', '是／否')
                        for a, c in TERMFIX:
                            v = v.replace(a, c)
                        b[k] = strip_ruby(v) if b['t'] == 'say' else v
    story['subtitle'] = '按游戏章节与区域顺序'
    story['note'] = (
        '按游戏实际结构排列：序章（暗转 → 最初の部屋 → 无意识下的现实）→ 从「无意识下的现实」里三本'
        '书进入自由篇 / 平等篇 / 友爱篇 → 终章（选帝侯之室 → ED房间）。各篇内部按作者给地图分的区域组'
        '（书墓 → 治疗院 → 罪人乡 → 盐之路 → 梦 → 饥饿之柱；仆人室 → 庭院 → 入口大厅 → 左右两廊 → '
        '别院 → 门）排列，区域内按实际移动方向由入口到深处。通关后才出现的「辺獄の再生針」音乐室、'
        '通关记录与体验版测试地图统一放在文末附录。')

    json.dump(story, io.open(out_p, 'w', encoding='utf-8'), ensure_ascii=False, indent=1)

    tot = 0
    for ch in new_chs:
        n = sum(1 for s in ch['sections'] for b in s['blocks'] if b['t'] == 'say')
        tot += n
        print('%-22s %2d 节 %5d 句' % (ch['name'], len(ch['sections']), n))
    print('合计 %d 句' % tot)


if __name__ == '__main__':
    main()

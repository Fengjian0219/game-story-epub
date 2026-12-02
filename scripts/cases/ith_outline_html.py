# -*- coding: utf-8 -*-
import os
"""《in the heart》片段大纲交互式 HTML 阅读页。
按游戏章节（1〜6 章 + 终章 + 附录）分片段，每段一句大纲，点击展开原文。
原文逐字取自已交付的 md，按「小节序号」切片（同一地图会重复出现，不能按地图号索引）。
"""
import html
import io
import re
import sys

sys.path.insert(0, os.environ.get('SKILL_CASES', '.'))
import acka_outline_html as A          # 复用 CSS / JS / 正文渲染

SRC = os.environ.get('ITH_SRC', '')
OUT = os.environ.get('ITH_OUT_HTML', '')
TITLE = '《in the heart》剧情大纲阅读'

# (分组, [(片段标题, 大纲, 起始小节序号, 结束小节序号含), ...])
PLAN = [
    ('第1章　序章：解封魔族', [
        ('雨夜、街道与那道呼唤',
         '朔太郎在连日大雨后的街散步，听到有人在叫自己；拉普策的声音告诉他，天使几十年前把她封印在山林的石头里。',
         0, 6),
        ('解开封印：与拉普策的约定',
         '朔太郎按指示解放了魔族拉普策。她说明魔族靠吸收人的负面情感成长，而自己进入人心的能力需要人类协助，于是请朔太郎帮忙在这座城市找人。',
         7, 8),
    ]),
    ('第2章　咲步歌篇', [
        ('宇津岛女子中高校：初识咲步歌',
         '朔太郎在街上遇到咲步歌，进入她的学生时代——宇津岛女子中高校、空教室、学校周边，以及她「初期」的家。',
         9, 29),
        ('独居、打工与怀孕',
         '成年后的咲步歌独自生活、在甲东学院与咖啡馆打工，与恋人去情侣酒店，最终在妇产科被告知怀孕。',
         30, 63),
        ('父母离婚与「监禁中」的心',
         '咲步歌小学时父母离异的前后、升初中前、初高中与大学时期的内心剖白，以及被监禁时的意识。',
         64, 70),
        ('通关：拉普策的房间',
         '咲步歌篇结束，朔太郎回到自己的房间；拉普策照例道谢，并在她的空间里谈玫瑰。',
         71, 75),
    ]),
    ('第3章　织和香篇', [
        ('中学教室、自宅与「事件」',
         '织和香在中学教室、自宅、房间与山之手活动用场地之间往返，厕所里那件事之后，她的房间被标上了「事件后」。',
         76, 99),
        ('日女野女子高校：园艺部与保健室',
         '进入高中后的教室、中庭、园艺部部室与保健室，织和香试着融入新的校园生活。',
         100, 116),
        ('影坂女子大学与相亲',
         '大学教室、正门、校内，以及父亲介绍的相亲对象；自宅与「事件后」的房间仍不断回到她身边。',
         117, 133),
        ('「没被期盼的孩子」与内心独白',
         '织和香从初中前半到大学前半的心声：母亲提起哥哥与「再生一个」，让她怀疑自己是否不被期盼。',
         134, 141),
        ('通关：山之手',
         '织和香篇结束；拉普策在房间里道谢，又在山之手谈及魔界没有亲子恋爱这类关系，而人类都背负着负面情感。',
         142, 143),
    ]),
    ('第4章　鸠穗篇', [
        ('青叶登场：中学时代',
         '鸠穗在中学遇到转来的青叶，两人一起去主题公园、坐电车、逛中心街，参加体育祭与毕业典礼。',
         144, 193),
        ('高中、同学会与便利店重逢',
         '高校教室、小型同学会、公园、旅行；在便利店与青叶久别重逢，两人一起喝酒聊天，鸠穗独自在东京生活。',
         194, 233),
        ('告白，以及不愿成为负担',
         '鸠穗高中后半段至大学的内心：意识到自己喜欢青叶，却总怕给她添麻烦；最后在平和祈念公园想通。',
         234, 247),
        ('通关：回到朔太郎的房间',
         '鸠穗篇收尾，朔太郎回到房间，街上的日常再次出现。',
         248, 250),
    ]),
    ('第5章　六佑实篇', [
        ('娜塔莎与海外生活',
         '六佑实家中、娜塔莎的家、海外住宅、车站、星空与飞机——她的海外经历与归国。',
         251, 273),
        ('户田坂医院与一之手学院',
         '病房、走廊、护士休息室；六佑实的房间、家中客厅、一之手学院、十桃实与八椰实的房间、中庭与图书馆。',
         274, 295),
        ('撞猫逃逸现场与志愿者团体',
         '车站、公园、若江纪念馆、志愿者团体事务所，以及撞猫逃逸现场——六佑实卷入的事件。',
         296, 325),
        ('影坂女子大学与「暗闇」',
         '大学正门、自习室、教室、校内与医院，六佑实的内心坠入黑暗。',
         326, 348),
        ('从海外到墓地的内心独白',
         '大学、海外、归国时、初高中后半与觉醒前、幼年、初中前半、志愿者团体、毕业、墓地与星空。',
         349, 360),
        ('通关：朔太郎的房间',
         '六佑实篇结束，朔太郎回到房间。',
         361, 361),
    ]),
    ('第6章　千纱智篇', [
        ('两人生活与风俗店',
         '千纱智与姐姐的同居生活、中学与大学的内心、风俗店与个体室、便利店、居酒屋和情侣酒店。',
         362, 386),
        ('男友、心疗内科与自杀的约定',
         '中学和高校的男友房间、教室、图书馆、归路与公园；心疗内科里她反复谈到「要自杀时会提前说」的约定。',
         387, 396),
        ('通关：朔太郎的房间',
         '千纱智篇结束，朔太郎回到房间——五名少女的负面情感已收集完毕。',
         397, 397),
    ]),
    ('终章　天界篇：拉普策的真相', [
        ('摊牌：被吸收的不只是情感',
         '拉普策在最后的房间承认——所谓「收集负面情感」其实是连灵魂一起吸收，五名少女可能已无法活下去；「一直在等你」也只是为了让任何人都能听见。她随后抽取朔太郎的灵魂。',
         398, 402),
        ('青叶：我要夺回鸠穗的灵魂',
         '天使青叶现身，誓要从魔族手中夺回鸠穗的情感与灵魂，并交代拉普策与天界军队的来龙去脉。',
         403, 403),
        ('哈蕾娜下凡：一位天使的选择',
         '天使哈蕾娜奉命封印拉普策；她向往地上的生活，最终被神军除名，永远放弃返回天界的权利。',
         404, 407),
        ('封印：魔族的执念',
         '封印地点手前，哈蕾娜与拉普策辩论善恶与任性；拉普策被封印，扬言几十年后必定复仇。',
         408, 409),
        ('「青叶」这个名字的由来',
         '多年后，哈蕾娜从展望台俯瞰地上，在天界之门给自己取下「青叶」之名——取自她所爱的鸠穗喜欢的叶子。',
         410, 412),
    ]),
    ('附：体验版与废弃地图', [
        ('过场动画、废弃地图与体验版',
         '拉普策过场动画、几张废弃地图、Cafe Alice 与体验版片段。',
         413, 418),
    ]),
]


def load_sections():
    text = io.open(SRC, encoding='utf-8').read()
    matches = list(re.finditer(r'(?m)^## 地图 (\d+)　(.+)$', text))
    heads = [(m.start(), m.end(), m.group(1), m.group(2)) for m in matches]
    out = []
    for k, (pos, after, mid, nm) in enumerate(heads):
        end = heads[k + 1][0] if k + 1 < len(heads) else len(text)
        body = text[after:end]          # 去掉「## 地图 N　名」标题行本身
        body = re.split(r'(?m)^# ', body)[0].strip()
        out.append((int(mid), nm, body))
    return out


def detail(fid, title, brief, body, meta):
    plain = re.sub(r'<[^>]+>', '', body)
    data = html.escape((title + ' ' + brief + ' ' + plain).lower(), quote=True)
    return ('<details class="frag" id="%s" data-text="%s">\n'
            '<summary><span class="t">%s</span><span class="b">　—　%s</span>'
            '<span class="n">%s</span></summary>\n'
            '<div class="body">%s</div>\n</details>'
            % (fid, data, html.escape(title), html.escape(brief), html.escape(meta), body))


def main():
    secs = load_sections()
    chunks, toc = [], []
    idx = 0
    used = set()
    for group, items in PLAN:
        toc.append('<div class="g">%s</div>' % html.escape(group))
        ch = ['<h2 id="g%d">%s</h2>' % (len(chunks), html.escape(group))]
        for title, brief, a, b in items:
            idx += 1
            fid = 'frag%d' % idx
            picked = secs[a:b + 1]
            used.update(range(a, b + 1))
            raw = '\n\n'.join(x[2] for x in picked)
            body = A.render_body(raw)
            toc.append('<a href="#%s" data-id="%s">%s</a>' % (fid, fid, html.escape(title)))
            ch.append(detail(fid, title, brief, body,
                             '%d 节 · %d 字' % (len(picked), len(raw))))
        chunks.extend(ch)

    missing = sorted(set(range(len(secs))) - used)
    if missing:
        print('! 未覆盖小节', missing[:20], '共', len(missing))

    doc = '''<!DOCTYPE html>
<html lang="zh-CN"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>%s</title><style>%s</style></head><body>
<header>
  <h1>%s<small>片段大纲 + 点击展开原文</small></h1>
  <button class="primary" onclick="setAll(true)">全部展开</button>
  <button onclick="setAll(false)">全部折叠</button>
  <button onclick="$$('main h2').forEach(expandHere)">展开当前章</button>
  <input type="search" id="q" placeholder="搜索标题 / 大纲 / 原文…">
  <span id="count"></span>
  <span class="hint">点击左侧目录跳转；展开状态自动保存</span>
</header>
<div class="wrap">
<nav><h3>目录</h3>%s</nav>
<main>
  <p class="intro">按游戏本篇 1〜6 章 → 终章天界篇 → 附录的顺序编排。每段先看大纲，点击标题展开对应原文；原文与《in the heart_剧情阅读文档.md》逐字一致。</p>
  %s
  <div class="empty" id="empty">没有匹配的片段</div>
</main></div>
<button id="top" title="回到顶部">↑</button>
<script>%s</script></body></html>
''' % (html.escape(TITLE), A.CSS, html.escape(TITLE), '\n'.join(toc),
       '\n'.join(chunks), A.JS)

    io.open(OUT, 'w', encoding='utf-8').write(doc)
    print('written', OUT)
    print('片段', idx, '小节', len(secs), '覆盖', len(used))


if __name__ == '__main__':
    main()

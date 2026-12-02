# -*- coding: utf-8 -*-
"""剧情阅读文档 MD -> 片段大纲交互 HTML（game-story-epub 默认交付第一步）。

不传 --spec 时自动把 md 的每个小节（## 标题）做成一个片段，按 # 章分组，
保证任何游戏都能先出一份可用的大纲阅读版；传 --spec 可用人工梳理的梗概
与片段范围（章/片段/一句大纲），得到完整的可读效果。

用法：
    python outline_html.py <剧情阅读文档.md> --out <书名>_大纲阅读.html \
        [--spec plan.json] [--title "《书名》剧情大纲阅读"] [--unit section|chapter]

spec.json 格式（下标从 0 开始，含 from/to）：
{
  "unit": "section",
  "intro": "按游戏本篇 → 终章 → 附录的顺序编排。",
  "groups": [
    {"name": "第一章", "frags": [
      {"title": "片段名", "brief": "一句梗概", "from": 0, "to": 6},
      {"title": "跳着取", "brief": "…", "parts": [9, 12]}
    ]}
  ]
}
片段正文逐字取自 md（只做 Markdown 行内标记 -> HTML），不重排、不翻译、不摘要。
输出结构兼容 outline2epub.py（h2#gN / details.frag / span.t / div.body / section#notes）。
"""
import argparse
import html
import io
import json
import os
import re

H2 = re.compile(r'^##\s+(.+)$')
H1 = re.compile(r'^#\s+(.+)$')
NOTE_DEF = re.compile(r'^\[\^n(\d+)\]:\s*(.*)$')
NOTE_REF = re.compile(r'\[\^n(\d+)\]')


def read_source(path):
    """剥掉脚注定义，返回 (正文, {号: [行, ...]})。"""
    raw = io.open(path, encoding='utf-8').read()
    notes, keep, cur = {}, [], None
    for line in raw.splitlines():
        m = NOTE_DEF.match(line)
        if m:
            cur = m.group(1)
            notes[cur] = [m.group(2).strip()]
            continue
        if cur and (line.startswith('    ') or line.startswith('\t')):
            notes[cur].append(line.strip())
            continue
        cur = None
        keep.append(line)
    return '\n'.join(keep), notes


def split_units(text, unit):
    """切成有序单元。section = 每个 ## 小节；chapter = 每个 # 章（剥掉章内 ## 标题行）。"""
    units, cur, chapter = [], None, ''
    for line in text.splitlines():
        h2, h1 = H2.match(line), H1.match(line)
        if h2 and unit == 'section':
            if cur:
                units.append(cur)
            cur = {'title': h2.group(1).strip(), 'chapter': chapter, 'lines': []}
            continue
        if h1:
            if cur:
                units.append(cur)
                cur = None
            chapter = h1.group(1).strip()
            if unit == 'chapter':
                cur = {'title': chapter, 'chapter': chapter, 'lines': []}
            continue
        if cur is None:
            continue
        if unit == 'chapter' and h2:
            continue  # 章内的小标题不进正文
        cur['lines'].append(line)
    if cur:
        units.append(cur)
    for u in units:
        u['body'] = '\n'.join(u['lines']).strip()
    return units


def auto_plan(units):
    groups, order = [], {}
    for i, u in enumerate(units):
        g = u['chapter'] or '正文'
        order.setdefault(g, []).append(i)
    for name, idxs in order.items():
        frags = []
        for i in idxs:
            body = units[i]['body']
            brief = ''
            for line in body.splitlines():
                s = line.strip()
                if not s or s in ('---', '***') or s.startswith(('**▸', '**【', '▷', '〔', '*〔', '*本节', '*条件', '#')):
                    continue
                brief = NOTE_REF.sub('', s).replace('**', '').replace('*', '')
                break
            if not brief:
                brief = units[i]['title']
            if len(brief) > 52:
                brief = brief[:52] + '…'
            frags.append({'title': units[i]['title'], 'brief': brief, 'from': i, 'to': i})
        groups.append({'name': name, 'frags': frags})
    return {'groups': groups,
            'intro': '按阅读文档的原始顺序分成片段。每段先看大纲，点击标题展开对应原文；原文与剧情阅读文档逐字一致。'}


def inline(s):
    s = html.escape(s, quote=False)
    s = NOTE_REF.sub(lambda m: '<sup class="fn"><a href="#fn%s" title="查看注释">%s</a></sup>'
                     % (m.group(1), m.group(1)), s)
    s = re.sub(r'\*\*(.+?)\*\*', r'<b>\1</b>', s)
    s = re.sub(r'(?<!\*)\*([^*]+)\*(?!\*)', r'<em>\1</em>', s)
    return s


def render_body(body):
    out, para = [], []

    def flush():
        if para:
            out.append('<p>%s</p>' % '<br>'.join(inline(x) for x in para))
            para.clear()

    for raw in body.splitlines():
        s = raw.strip()
        if not s or s in ('---', '***'):
            flush()
            continue
        if s.startswith('**▸') and s.endswith('**'):
            flush()
            out.append('<div class="say">%s</div>' % inline(s[2:-2].strip()))
        elif s.startswith('**【') and s.endswith('**'):
            flush()
            out.append('<div class="sp">%s</div>' % inline(s[2:-2].strip()))
        elif s.startswith('▷'):
            flush()
            out.append('<div class="choice">%s</div>' % inline(s))
        elif s.startswith('*〔') and s.endswith('〕*'):
            flush()
            out.append('<div class="item">%s</div>' % inline(s[1:-1]))
        elif s.startswith('〔') and s.endswith('〕'):
            flush()
            out.append('<div class="mark">%s</div>' % inline(s))
        elif s.startswith('*本节') or s.startswith('*条件'):
            flush()
            out.append('<div class="sub">%s</div>' % inline(s.strip('*')))
        else:
            para.append(s)
    flush()
    return '\n'.join(out)


def detail(fid, title, brief, body, meta):
    plain = re.sub(r'<[^>]+>', '', body)
    data = html.escape((title + ' ' + brief + ' ' + plain).lower(), quote=True)
    return ('<details class="frag" id="%s" data-text="%s">\n'
            '<summary><span class="t">%s</span><span class="b">　—　%s</span>'
            '<span class="n">%s</span></summary>\n'
            '<div class="body">%s</div>\n</details>'
            % (fid, data, html.escape(title), html.escape(brief), html.escape(meta), body))


CSS = r'''
:root{--bg:#f7f6f2;--card:#fff;--ink:#262622;--soft:#6b6a63;--line:#e2e0d8;
 --accent:#8a4b38;--accent2:#f0e5df;--nav:#fbfaf7;--shadow:0 1px 3px #0000000d}
@media (prefers-color-scheme:dark){:root{--bg:#1a1a19;--card:#252523;--ink:#e6e4de;
 --soft:#a09e95;--line:#3b3a36;--accent:#d99479;--accent2:#3a2c26;--nav:#20201e;
 --shadow:0 1px 3px #00000040}}
*{box-sizing:border-box}
body{margin:0;background:var(--bg);color:var(--ink);
 font:16px/1.9 -apple-system,"PingFang SC","Microsoft YaHei","Noto Sans CJK SC",sans-serif}
a{color:var(--accent);text-decoration:none}
a:hover{text-decoration:underline}
header{position:sticky;top:0;z-index:20;background:var(--nav);border-bottom:1px solid var(--line);
 padding:12px 22px;display:flex;flex-wrap:wrap;gap:10px;align-items:center;
 box-shadow:var(--shadow)}
header h1{font-size:19px;margin:0 18px 0 0;white-space:nowrap}
header h1 small{font-size:12px;color:var(--soft);font-weight:400;margin-left:8px}
button,input{font:inherit;color:var(--ink);background:var(--card);border:1px solid var(--line);
 border-radius:7px;padding:6px 12px;cursor:pointer;transition:.15s}
button:hover{border-color:var(--accent);color:var(--accent)}
button.primary{background:var(--accent);color:#fff;border-color:var(--accent)}
button.primary:hover{opacity:.85;color:#fff}
input[type=search]{min-width:190px;cursor:text}
.hint{color:var(--soft);font-size:13px;margin-left:auto}
.wrap{display:flex;align-items:flex-start;max-width:1500px;margin:0 auto}
nav{position:sticky;top:66px;width:290px;flex:none;height:calc(100vh - 78px);overflow:auto;
 padding:18px 12px 40px 20px;border-right:1px solid var(--line);font-size:14px}
nav h3{font-size:12px;color:var(--soft);letter-spacing:.1em;margin:4px 0 10px}
nav .g{color:var(--accent);font-weight:700;margin:16px 0 5px}
nav a{display:block;padding:4px 8px;border-radius:6px;color:var(--soft);line-height:1.5}
nav a:hover{background:var(--accent2);text-decoration:none;color:var(--ink)}
nav a.on{background:var(--accent2);color:var(--accent);font-weight:600}
main{flex:1;min-width:0;padding:26px 34px 90px;max-width:1050px}
.intro{color:var(--soft);border-left:3px solid var(--accent);padding-left:14px;margin:0 0 26px}
main h2{font-size:21px;margin:36px 0 14px;padding-bottom:8px;border-bottom:2px solid var(--accent2)}
details.frag{background:var(--card);border:1px solid var(--line);border-radius:10px;
 margin:0 0 12px;box-shadow:var(--shadow);overflow:hidden}
details.frag[hidden]{display:none}
summary{cursor:pointer;padding:13px 18px;list-style:none;user-select:none;line-height:1.65}
summary::-webkit-details-marker{display:none}
summary:hover{background:var(--accent2)}
summary::before{content:"\25B8";color:var(--accent);font-weight:700;margin-right:9px;
 display:inline-block;transition:.2s}
details[open] summary::before{transform:rotate(90deg)}
summary .t{font-weight:700;font-size:16px}
summary .b{color:var(--soft);font-weight:400;font-size:14px}
summary .n{color:var(--soft);font-size:12px;margin-left:8px}
.body{border-top:1px solid var(--line);padding:16px 26px 24px;max-height:70vh;overflow:auto}
.body p{margin:.5em 0}
.body .say{color:var(--ink);margin:.35em 0 .35em 1.2em;font-weight:500}
.body .sp{color:var(--accent);font-weight:700;margin:.9em 0 .2em}
.body .choice{color:var(--accent);background:var(--accent2);display:inline-block;
 padding:1px 10px;border-radius:5px;margin:.35em 0}
.body .item,.body .mark{color:var(--soft);font-size:14px;margin:.5em 0}
.body .sub{color:var(--soft);font-size:13px;border-top:1px dashed var(--line);margin-top:14px;padding-top:8px}
sup.fn{font-size:11px;vertical-align:super}
#notes{margin-top:40px;padding:18px 22px;background:var(--card);border:1px solid var(--line);border-radius:10px}
#notes h2{margin-top:0}
#notes li{margin:5px 0;color:var(--soft);font-size:14px}
.empty{padding:40px;text-align:center;color:var(--soft);display:none}
#top{position:fixed;right:22px;bottom:22px;z-index:15;display:none;border-radius:50%;
 width:42px;height:42px;padding:0;font-size:18px}
@media(max-width:900px){nav{display:none}main{padding:18px 14px 70px}header{padding:10px 12px}
 header h1{font-size:16px;width:100%;margin:0 0 4px}.hint{display:none}.body{padding:12px 14px}}
'''

JS = r'''
const $=s=>document.querySelector(s), $$=s=>[...document.querySelectorAll(s)];
const frags=$$('details.frag');
const KEY='story-outline-open';
function setAll(v){frags.forEach(d=>{if(!d.hidden)d.open=v});save()}
function expandHere(h2){
  let n=h2.nextElementSibling,c=0;
  while(n&&n.tagName!=='H2'&&n.id!=='notes'){
    if(n.matches?.('details.frag')){n.open=true;c++}
    n=n.nextElementSibling;
  }
  save();return c;
}
function save(){try{localStorage.setItem(KEY,frags.map(d=>d.open?1:0).join(''))}catch(e){}}
function load(){
  try{const s=localStorage.getItem(KEY);if(s&&s.length===frags.length)
    frags.forEach((d,i)=>d.open=s[i]==='1')}catch(e){}
}
function search(q){
  q=q.trim().toLowerCase();let hit=0;
  frags.forEach(d=>{
    const ok=!q||d.dataset.text.includes(q);
    d.hidden=!ok;if(ok&&q)d.open=true;if(ok)hit++;
  });
  $$('main h2').forEach(h=>{
    let n=h.nextElementSibling,any=false;
    while(n&&n.tagName!=='H2'&&n.id!=='notes'){
      if(n.matches?.('details.frag')&&!n.hidden)any=true;
      n=n.nextElementSibling;
    }
    h.hidden=!any;
  });
  $('#empty').style.display=hit?'none':'block';
  $('#count').textContent=q?'命中 '+hit+' 段':'';
}
function toc(){
  const links=$$('nav a');let cur=null;
  for(const a of links){const d=document.getElementById(a.dataset.id);
    if(d&&d.getBoundingClientRect().top<180)cur=a}
  links.forEach(a=>a.classList.toggle('on',a===cur));
}
frags.forEach(d=>d.addEventListener('toggle',()=>{save();toc()}));
$$('nav a').forEach(a=>a.addEventListener('click',e=>{
  e.preventDefault();const d=document.getElementById(a.dataset.id);
  if(!d)return;d.hidden=false;d.open=true;d.scrollIntoView({behavior:'smooth',block:'start'});
  $$('nav a').forEach(x=>x.classList.remove('on'));a.classList.add('on');save();
}));
$('#q').addEventListener('input',e=>search(e.target.value));
$('#top').addEventListener('click',()=>scrollTo({top:0,behavior:'smooth'}));
addEventListener('scroll',()=>{$('#top').style.display=scrollY>600?'block':'none';toc()});
load();toc();
'''


def build(md, spec, title, unit, out):
    text, notes = read_source(md)
    units = split_units(text, unit)
    plan = spec or auto_plan(units)
    chunks, toc, used, idx = [], [], set(), 0
    for group in plan['groups']:
        toc.append('<div class="g">%s</div>' % html.escape(group['name']))
        anchor = 'g%d' % len(chunks)
        ch = ['<h2 id="%s">%s</h2>' % (anchor, html.escape(group['name']))]
        for frag in group['frags']:
            if 'parts' in frag:
                idxs = list(frag['parts'])
            else:
                a, b = int(frag.get('from', 0)), int(frag.get('to', frag.get('from', 0)))
                idxs = list(range(a, b + 1))
            for i in idxs:
                if i < 0 or i >= len(units):
                    raise ValueError('片段 "%s" 的小节下标 %d 越界（共 %d 节）'
                                     % (frag.get('title', ''), i, len(units)))
            used.update(idxs)
            idx += 1
            fid = 'frag%d' % idx
            raw = '\n\n'.join(units[i]['body'] for i in idxs)
            body = render_body(raw)
            t = frag.get('title') or units[idxs[0]]['title']
            brief = frag.get('brief') or ''
            toc.append('<a href="#%s" data-id="%s">%s</a>' % (fid, fid, html.escape(t)))
            ch.append(detail(fid, t, brief, body,
                             '%d 节 · %d 字' % (len(idxs), len(raw))))
        chunks.extend(ch)
    miss = sorted(set(range(len(units))) - used)
    if miss:
        print('! 未覆盖小节', miss[:20], '共', len(miss))

    note_html = ''
    if notes:
        li = ['<li id="fn%s">%s</li>' % (k, inline(' '.join(notes[k])))
              for k in sorted(notes, key=int)]
        note_html = '<section id="notes"><h2>注释</h2><ol>%s</ol></section>' % '\n'.join(li)

    intro = plan.get('intro') or '每段先看大纲，点击标题展开对应原文；原文与剧情阅读文档逐字一致。'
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
  <p class="intro">%s</p>
  %s
  <div class="empty" id="empty">没有匹配的片段</div>
  %s
</main></div>
<button id="top" title="回到顶部">↑</button>
<script>%s</script></body></html>
''' % (html.escape(title), CSS, html.escape(title), '\n'.join(toc),
       html.escape(intro), '\n'.join(chunks), note_html, JS)
    io.open(out, 'w', encoding='utf-8').write(doc)
    print('written', out)
    print('片段', idx, '小节', len(units), '覆盖', len(used), '注释', len(notes),
          '模式', 'spec' if spec else 'auto')


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument('md', help='已交付的 *_剧情阅读文档.md')
    ap.add_argument('--out', required=True, help='输出 *_大纲阅读.html')
    ap.add_argument('--spec', help='人工片段规划 JSON；不传则自动生成')
    ap.add_argument('--title', help='页面标题')
    ap.add_argument('--unit', choices=('section', 'chapter'), default='section')
    args = ap.parse_args()
    spec = None
    if args.spec:
        spec = json.load(io.open(args.spec, encoding='utf-8'))
        args.unit = spec.get('unit', args.unit)
    title = args.title or os.path.splitext(os.path.basename(args.out))[0]
    build(args.md, spec, title, args.unit, args.out)


if __name__ == '__main__':
    main()

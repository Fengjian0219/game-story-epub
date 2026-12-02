# -*- coding: utf-8 -*-
import os
"""把《芥花》片段大纲阅读 md 转成可交互 HTML：
- 每个片段独立 <details>，可单独展开/折叠
- 全局「全部展开 / 全部折叠 / 只展开当前章」
- 左侧目录点击跳转并自动展开
- 关键词搜索（标题 + 大纲 + 原文），实时过滤
- 脚注上标跳转、深浅色主题、localStorage 记忆
原文逐字取自已交付的 md，不重新翻译、不重排。
"""
import html
import io
import re
import sys

sys.path.insert(0, os.environ.get('ACKA_WORK', '.'))
import build_outline as BO

SRC = BO.SRC
OUT = os.path.join(os.environ.get('ACKA_WORK', '.'), '芥花_剧情大纲阅读.html')
TITLE = '《芥花》剧情大纲阅读'


# ---------------------------------------------------------------- 取数
def load_source():
    raw = io.open(SRC, encoding='utf-8').read()

    # 先摘掉脚注定义，单独收集
    notes, keep = {}, []
    cur = None
    for line in raw.splitlines():
        m = re.match(r'^\[\^n(\d+)\]:\s*(.*)$', line)
        if m:
            cur = m.group(1)
            notes[cur] = [m.group(2).strip()]
            continue
        if cur and (line.startswith('    ') or line.startswith('\t')):
            notes[cur].append(line.strip())
            continue
        cur = None
        keep.append(line)
    text = '\n'.join(keep)

    maps = {}
    parts = re.split(r'(?m)^## 地图 (\d+)[^\n]*\n', text)
    for i in range(1, len(parts), 2):
        mid = int(parts[i])
        body = re.split(r'(?m)^# ', parts[i + 1])[0].strip()
        maps.setdefault(mid, []).append(body)

    # 主题关键句（与 md 版一致）
    keys = ['不管试多少次', '这颗种子都会发芽', '杂草', '信念、使命', '意志的坚定',
            '只能从底层', '善的种子', '恶的种子', '判断种子的善恶', '生命的交换']
    seen, theme = set(), []
    for line in raw.splitlines():
        s = line.strip()
        if any(k in s for k in keys) and s and not s.startswith('[^n') and s not in seen:
            seen.add(s)
            theme.append(s)
    return maps, notes, theme


# ---------------------------------------------------------------- 正文转 HTML
def inline(s):
    s = html.escape(s, quote=False)
    s = re.sub(r'\[\^n(\d+)\]',
               lambda m: '<sup class="fn"><a href="#fn%s" title="查看注释">%s</a></sup>'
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
        if not s:
            flush()
            continue
        if s in ('---', '***'):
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


# ---------------------------------------------------------------- 页面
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
summary::before{content:"▸";color:var(--accent);font-weight:700;margin-right:9px;display:inline-block;transition:.2s}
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
function setAll(v){frags.forEach(d=>{if(!d.hidden)d.open=v});save()}
function expandHere(h2){
  let n=h2.nextElementSibling,c=0;
  while(n&&n.tagName!=='H2'&&n.id!=='notes'){
    if(n.matches?.('details.frag')){n.open=true;c++}
    n=n.nextElementSibling;
  }
  save();return c;
}
function save(){try{localStorage.setItem('acka-open',frags.map(d=>d.open?1:0).join(''))}catch(e){}}
function load(){
  try{const s=localStorage.getItem('acka-open');if(s&&s.length===frags.length)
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
frags.forEach((d,i)=>d.addEventListener('toggle',()=>{save();toc()}));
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


def main():
    maps, notes, theme = load_source()
    chunks, toc = [], []
    idx = 0
    used = set()
    text = io.open(SRC, encoding='utf-8').read()

    for group, items in BO.PLAN:
        anchor = 'g%d' % len(chunks)
        toc.append('<div class="g">%s</div>' % html.escape(group))
        ch_chunks = ['<h2 id="%s">%s</h2>' % (anchor, html.escape(group))]
        if group.startswith('四、'):
            idx += 1
            fid = 'frag%d' % idx
            body = '<p class="intro">从上述正文中摘出的回环句，按出现顺序排列。</p>' + \
                   '\n'.join('<p>%s</p>' % inline(x) for x in theme)
            toc.append('<a href="#%s" data-id="%s">种子的善恶、意志与杂草</a>' % (fid, fid))
            ch_chunks.append(detail(fid, '种子的善恶、意志与杂草',
                                    '序章之梦与终章追加台词的呼应', body, '关键句'))
            chunks.extend(ch_chunks)
            continue
        for title, brief, mids in items:
            idx += 1
            fid = 'frag%d' % idx
            bodies = []
            for m in mids:
                if m in maps:
                    k = 1 if (m == 1 and group.startswith('五、')) else 0
                    bodies.append(maps[m][min(k, len(maps[m]) - 1)])
            used.update(mids)
            raw = '\n\n'.join(bodies)
            body = render_body(raw)
            toc.append('<a href="#%s" data-id="%s">%s</a>' % (fid, fid, html.escape(title)))
            ch_chunks.append(detail(fid, title, brief, body,
                                    '%d 张地图 · %d 字' % (len(bodies), len(raw))))
        chunks.extend(ch_chunks)

    note_html = ['<section id="notes"><h2>注释</h2><ol>']
    for k in sorted(notes, key=int):
        note_html.append('<li id="fn%s">%s</li>' % (k, inline(' '.join(notes[k]))))
    note_html += ['</ol></section>']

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
  <p class="intro">按「设定与序章 → 三条路线 → 结局」的故事脉络编排。每段先看大纲，点击标题展开对应原文；原文与《芥花_剧情阅读文档.md》逐字一致。</p>
  %s
  <div class="empty" id="empty">没有匹配的片段</div>
  %s
</main></div>
<button id="top" title="回到顶部">↑</button>
<script>%s</script></body></html>
''' % (html.escape(TITLE), CSS, html.escape(TITLE), '\n'.join(toc),
       '\n'.join(chunks), '\n'.join(note_html), JS)

    io.open(OUT, 'w', encoding='utf-8').write(doc)
    print('written', OUT)
    print('片段', idx, '地图', len(used), '/', len(maps), '注释', len(notes))
    print('未用地图', sorted(set(maps) - used))


def detail(fid, title, brief, body, meta):
    # 搜索文本：标题 + 大纲 + 原文纯文字
    plain = re.sub(r'<[^>]+>', '', body)
    data = html.escape((title + ' ' + brief + ' ' + plain).lower(), quote=True)
    return ('<details class="frag" id="%s" data-text="%s">\n'
            '<summary><span class="t">%s</span><span class="b">　—　%s</span>'
            '<span class="n">%s</span></summary>\n'
            '<div class="body">%s</div>\n</details>'
            % (fid, data, html.escape(title), html.escape(brief), html.escape(meta), body))


if __name__ == '__main__':
    main()

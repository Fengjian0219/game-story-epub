# -*- coding: utf-8 -*-
"""把 story_zh.json 生成 EPUB3（纯标准库，无需第三方包）。

用法:
  python epub.py <工作目录> --title "中文书名" [--author 作者] [--out xxx.epub]
                            [--bilingual] [--per-file 200]

--bilingual 中日对照：译文在上，原文以浅灰小字跟在后。
--per-file  每个 xhtml 最多容纳的段落数（默认 200，便于阅读器加载）。
"""
import html
import io
import json
import os
import sys
import uuid
import zipfile

CSS = """body{font-family:"Noto Serif CJK SC","Source Han Serif SC",serif;line-height:1.85;
margin:0 1.2em;color:#1a1a1a;}
h1{font-size:1.5em;margin:2.2em 0 1em;border-left:.35em solid #8b3a3a;padding-left:.5em;}
h2{font-size:1.15em;margin:1.8em 0 .8em;color:#5a3a3a;}
h3{font-size:1em;margin:1.4em 0 .5em;color:#6b5b4b;font-weight:600;}
p{margin:.35em 0;text-indent:0;}
p.say{text-indent:0;}
p.choice{color:#2f5d8a;font-size:.95em;}
p.mark{text-align:center;color:#8a7a6a;font-size:.9em;margin:1.2em 0;}
p.ev{color:#7a6a5a;font-size:.9em;border-bottom:1px dashed #d8cfc4;padding-bottom:.2em;}
p.name{color:#8b3a3a;font-weight:600;margin-top:.9em;}
p.cond{color:#6b6b6b;font-size:.88em;background:#f4f1ec;padding:.25em .5em;
border-left:.2em solid #c9bda8;margin:.6em 0;}
p.item{color:#4a5a6a;font-size:.88em;background:#eef2f5;padding:.25em .5em;
border-left:.2em solid #a8bcc9;margin:.6em 0;}
p.branch{color:#7a4b2a;font-size:.9em;font-weight:600;margin:.9em 0 .3em;
border-bottom:1px dotted #d0b9a0;}
p.item a.fnref{color:#8b3a3a;text-decoration:none;font-size:.78em;
vertical-align:super;margin-left:.15em;}
section.notes{border-top:1px solid #e4dccf;margin-top:2.4em;padding-top:.6em;}
section.notes h4{font-size:.82em;color:#8a7a6a;letter-spacing:.12em;font-weight:400;
margin:0 0 .5em;}
section.notes aside{font-size:.86em;color:#5c5c5c;margin:.4em 0;}
section.notes aside p{margin:0;}
p.auxhead{color:#8a7a6a;font-size:.85em;letter-spacing:.1em;margin:1.4em 0 .4em;
border-top:1px solid #e4dccf;padding-top:.5em;}
span.ja{display:block;color:#8a8a8a;font-size:.86em;margin-top:.1em;}
.title{text-align:center;margin-top:22%;}
.title p{color:#666;font-size:.95em;}
"""


def E(s):
    return html.escape(s or '', quote=False)


def page(title, body, css='../style.css'):
    return ('<?xml version="1.0" encoding="utf-8"?>\n'
            '<!DOCTYPE html>\n'
            '<html xmlns="http://www.w3.org/1999/xhtml" '
            'xmlns:epub="http://www.idpf.org/2007/ops" xml:lang="zh-CN">\n<head>\n'
            '<meta charset="utf-8"/><title>%s</title>\n'
            '<link rel="stylesheet" type="text/css" href="%s"/>\n</head>\n<body>\n%s\n</body>\n</html>\n'
            % (E(title), css, body))


def block_html(b, bilingual, note_ids=None, pending=None):
    t = b['t']
    zh = b.get('zh') or b.get('x') or ''
    ja = b.get('x') or ''
    dep = b.get('d') or 0
    st = (' style="margin-left:%.2fem"' % (1.15 * dep)) if dep else ''
    if t == 'ev':
        return '<p class="ev"%s>▸ %s</p>' % (st, E(zh))
    if t == 'name':
        return '<p class="name"%s>【%s】</p>' % (st, E(zh))
    if t == 'mark':
        return '<p class="mark"%s>〔%s〕</p>' % (st, E(zh))
    if t in ('cond', 'item', 'branch'):
        ref = ''
        note = b.get('note')
        if note and note_ids is not None:
            fid = note_ids.setdefault(note, len(note_ids) + 1)
            if pending is not None and all(fid != f for f, _ in pending):
                pending.append((fid, note))
            ref = '<a class="fnref" epub:type="noteref" href="#fn%d">注</a>' % fid
        return '<p class="%s"%s>〔%s〕%s</p>' % (t, st, E(zh), ref)
    cls = 'choice' if t == 'choice' else 'say'
    out = '<p class="%s"%s>%s</p>' % (cls, st, E(zh))
    if bilingual and ja and ja != zh:
        out += '<p class="%s"%s><span class="ja">%s</span></p>' % (cls, st, E(ja))
    return out


def main():
    if len(sys.argv) < 2:
        print(__doc__)
        raise SystemExit(1)
    work = sys.argv[1]
    arg = lambda k, d: sys.argv[sys.argv.index(k) + 1] if k in sys.argv else d
    p_zh = os.path.join(work, 'story_zh.json')
    src = p_zh if os.path.exists(p_zh) else os.path.join(work, 'story.json')
    story = json.load(io.open(src, encoding='utf-8'))
    title = arg('--title', story.get('title') or '剧情阅读')
    author = arg('--author', '')
    per = int(arg('--per-file', 200))
    bilingual = '--bilingual' in sys.argv
    out = arg('--out', os.path.join(work, '%s.epub' % title))

    files = []      # (name, xhtml)
    nav = []        # (chapter title, href)
    idx = 0
    note_ids = {}   # 注释文本 -> 编号（同名物品共用一个编号）
    pending = []    # 当前 xhtml 里待落地的注释 [(编号, 文本)]

    def notes_html():
        if not pending:
            return []
        out = ['<section class="notes" epub:type="footnotes">', '<h4>注</h4>']
        for fid, txt in pending:
            out.append('<aside epub:type="footnote" id="fn%d"><p>%s</p></aside>'
                       % (fid, E(txt)))
        out.append('</section>')
        return out

    for ci, ch in enumerate(story['chapters'], 1):
        cname = ch.get('name_zh') or ch['name']
        buf = ['<h1>%s</h1>' % E(cname)]
        count = 0
        first = None

        def flush():
            nonlocal buf, count, idx, first
            idx += 1
            name = 'text/ch%03d_%03d.xhtml' % (ci, idx)
            files.append((name, page(cname, '\n'.join(buf + notes_html()))))
            if not first:
                first = name
            buf, count = [], 0
            del pending[:]

        for si, sec in enumerate(ch['sections']):
            nm = E(sec.get('mapname_zh') or sec['mapname'] or '')
            buf.append('<h2>地图 %d%s</h2>'
                       % (sec['map'], ('　' + nm) if nm else ''))
            # 正文优先：条件/物品等辅助块移到本节末尾，避免打断阅读顺序
            main = [b for b in sec['blocks'] if b['t'] not in ('cond', 'item')]
            aux = [b for b in sec['blocks'] if b['t'] in ('cond', 'item')]
            for b in main:
                buf.append(block_html(b, bilingual, note_ids, pending))
                count += 1
                if count >= per:
                    flush()
            if aux:
                kinds = {b['t'] for b in aux}
                head = ('本节的条件与物品' if kinds == {'cond', 'item'}
                        else '本节的条件' if kinds == {'cond'} else '本节的道具')
                buf.append('<p class="auxhead">%s</p>' % head)
                for b in aux:
                    buf.append(block_html(b, bilingual, note_ids, pending))
                    count += 1
        if buf or pending:
            flush()
        nav.append((cname, first))

    bookid = str(uuid.uuid4())
    manifest = ['<item id="nav" href="nav.xhtml" media-type="application/xhtml+xml" properties="nav"/>',
                '<item id="css" href="style.css" media-type="text/css"/>',
                '<item id="title" href="text/title.xhtml" media-type="application/xhtml+xml"/>']
    spine = ['<itemref idref="title"/>']
    for i, (n, _) in enumerate(files, 1):
        manifest.append('<item id="c%d" href="%s" media-type="application/xhtml+xml"/>' % (i, n))
        spine.append('<itemref idref="c%d"/>' % i)

    opf = ('<?xml version="1.0" encoding="utf-8"?>\n'
           '<package xmlns="http://www.idpf.org/2007/opf" version="3.0" unique-identifier="bookid">\n'
           '<metadata xmlns:dc="http://purl.org/dc/elements/1.1/">\n'
           '<dc:identifier id="bookid">urn:uuid:%s</dc:identifier>\n'
           '<dc:title>%s</dc:title>\n<dc:language>zh-CN</dc:language>\n'
           '%s'
           '<meta property="dcterms:modified">2026-01-01T00:00:00Z</meta>\n'
           '</metadata>\n<manifest>\n%s\n</manifest>\n<spine>\n%s\n</spine>\n</package>\n'
           % (bookid, E(title),
              ('<dc:creator>%s</dc:creator>\n' % E(author)) if author else '',
              '\n'.join(manifest), '\n'.join(spine)))

    navdoc = ('<?xml version="1.0" encoding="utf-8"?>\n'
              '<!DOCTYPE html>\n<html xmlns="http://www.w3.org/1999/xhtml" '
              'xmlns:epub="http://www.idpf.org/2007/ops" xml:lang="zh-CN">\n<head>'
              '<meta charset="utf-8"/><title>目录</title>'
              '<link rel="stylesheet" type="text/css" href="style.css"/></head>\n<body>\n'
              '<nav epub:type="toc" id="toc"><h1>目录</h1><ol>\n%s\n</ol></nav>\n</body></html>\n'
              % '\n'.join('<li><a href="%s">%s</a></li>' % (h, E(t)) for t, h in nav if h))

    ncx = ('<?xml version="1.0" encoding="utf-8"?>\n'
           '<ncx xmlns="http://www.daisy.org/z3986/2005/ncx/" version="2005-1">\n'
           '<head><meta name="dtb:uid" content="urn:uuid:%s"/></head>\n<docTitle><text>%s</text></docTitle>\n'
           '<navMap>\n%s\n</navMap></ncx>\n'
           % (bookid, E(title),
              '\n'.join('<navPoint id="n%d" playOrder="%d"><navLabel><text>%s</text></navLabel>'
                        '<content src="%s"/></navPoint>' % (i, i, E(t), h)
                        for i, (t, h) in enumerate([x for x in nav if x[1]], 1))))

    ttl = ('<div class="title"><h1>%s</h1>%s<p>%s</p></div>'
           % (E(title), ('<p>%s</p>' % E(author)) if author else '',
              '中日对照' if bilingual else '剧情文稿'))

    ctr = ('<?xml version="1.0" encoding="utf-8"?>\n'
           '<container version="1.0" xmlns="urn:oasis:names:tc:opendocument:xmlns:container">\n'
           '<rootfiles><rootfile full-path="OEBPS/content.opf" '
           'media-type="application/oebps-package+xml"/></rootfiles></container>\n')

    with zipfile.ZipFile(out, 'w') as z:
        z.writestr(zipfile.ZipInfo('mimetype'), 'application/epub+zip',
                   compress_type=zipfile.ZIP_STORED)
        z.writestr('META-INF/container.xml', ctr, zipfile.ZIP_DEFLATED)
        z.writestr('OEBPS/content.opf', opf, zipfile.ZIP_DEFLATED)
        z.writestr('OEBPS/style.css', CSS, zipfile.ZIP_DEFLATED)
        z.writestr('OEBPS/nav.xhtml', navdoc, zipfile.ZIP_DEFLATED)
        z.writestr('OEBPS/toc.ncx', ncx, zipfile.ZIP_DEFLATED)
        z.writestr('OEBPS/text/title.xhtml', page(title, ttl), zipfile.ZIP_DEFLATED)
        for n, doc in files:
            z.writestr('OEBPS/' + n, doc, zipfile.ZIP_DEFLATED)
    print('%s  (%d xhtml, %.1f MB)' % (out, len(files) + 1, os.path.getsize(out) / 1048576))

    mdp = arg('--md', '')
    if mdp:
        lines = ['# 《%s》剧情阅读文档（%s）' % (title, story.get('subtitle') or '按游玩顺序'), '',
                 '> %s' % (story.get('note') or
                           '按游戏内实际触发顺序排列：章 → 地图 → 事件。日文原文经统一术语表翻译，'
                           '系统提示、菜单与音轨解说已剔除。'), '', '---', '']
        md_ids = {}     # 注释文本 -> 编号
        md_done = set()  # 已经写过定义的编号（全文只定义一次）
        for ch in story['chapters']:
            lines += ['# %s' % (ch.get('name_zh') or ch['name']), '']
            defs = []   # 本章新增的注释定义 [(编号, 文本)]
            for sec in ch['sections']:
                nm = sec.get('mapname_zh') or sec.get('mapname') or ''
                lines += ['## 地图 %d%s' % (sec['map'], ('　' + nm) if nm else ''), '']
                main = [b for b in sec['blocks'] if b['t'] != 'cond']
                aux = [b for b in sec['blocks'] if b['t'] == 'cond']

                def ref_of(b):
                    """物品带注释时挂一个脚注引用"""
                    note = b.get('note')
                    if not note:
                        return ''
                    fid = md_ids.setdefault(note, len(md_ids) + 1)
                    if fid not in md_done:
                        md_done.add(fid)
                        defs.append((fid, note))
                    return '[^n%d]' % fid

                for b in main:
                    zh = b.get('zh') or b.get('x') or ''
                    ind = '　' * (b.get('d') or 0)
                    if b['t'] == 'ev':
                        lines.append('%s**▸ %s**' % (ind, zh))
                    elif b['t'] == 'name':
                        lines.append('%s**【%s】**' % (ind, zh))
                    elif b['t'] == 'mark':
                        lines.append('%s〔%s〕' % (ind, zh))
                    elif b['t'] in ('cond', 'item', 'branch'):
                        lines.append('%s*〔%s〕*%s' % (ind, zh, ref_of(b)))
                    else:
                        lines.append(ind + zh)
                    lines.append('')
                if aux:
                    lines += ['*本节的条件*', '']
                    for b in aux:
                        zh = b.get('zh') or b.get('x') or ''
                        lines.append('*〔%s〕*%s' % (zh, ref_of(b)))
                        lines.append('')
            if defs:
                lines.append('')
                for fid, txt in defs:
                    lines.append('[^n%d]: %s' % (fid, txt))
                lines.append('')
        with io.open(mdp, 'w', encoding='utf-8') as mf:
            mf.write('\n'.join(lines))
        print('md: %s' % mdp)
    for t, h in nav:
        print('  %s -> %s' % (t, h))


if __name__ == '__main__':
    main()

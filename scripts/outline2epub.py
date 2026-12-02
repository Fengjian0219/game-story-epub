# -*- coding: utf-8 -*-
"""大纲阅读 HTML -> 「纯正文」EPUB

去掉 summary 里的一句梗概（<span class="b">）和字数统计（<span class="n">），
保留分组名、片段章节名、正文与脚注，按 HTML 里的先后顺序出 EPUB。

用法：
    python outline2epub.py <大纲阅读.html> --title "《书名》剧情大纲正文" \
        --out <输出.epub> [--author 作者] [--subtitle 说明]

只依赖标准库。正文逐字取自 HTML 的 <div class="body">，不重新渲染、不翻译。
"""
import argparse
import datetime
import html
import io
import os
import re
import sys
import uuid
import zipfile


def strip_tags(s):
    s = re.sub(r'<[^>]+>', '', s)
    return html.unescape(s).strip()


def esc(s):
    return html.escape(s or '', quote=True)


def parse_html(path):
    """-> (chapters, notes)；chapters = [(组名, [(片段名, body_html), ...]), ...]"""
    raw = io.open(path, encoding='utf-8').read()
    m = re.search(r'<main>(.*)</main>', raw, re.S)
    main = m.group(1) if m else raw

    notes = []
    nm = re.search(r'<section id="notes".*?</section>', main, re.S)
    if nm:
        notes = [strip_tags(x) for x in
                 re.findall(r'<li[^>]*>(.*?)</li>', nm.group(0), re.S)]
        main = main[:nm.start()] + main[nm.end():]

    token = re.compile(
        r'<h2 id="g\d+">(.*?)</h2>'
        r'|<details class="frag" id="frag(\d+)"[^>]*>(.*?)</details>',
        re.S)
    chapters = []
    nfrag = 0
    for t in token.finditer(main):
        if t.group(1) is not None:
            chapters.append((strip_tags(t.group(1)), []))
            continue
        inner = t.group(3)
        nfrag += 1
        sm = re.search(r'<summary>(.*?)</summary>', inner, re.S)
        title = ''
        if sm:
            tm = re.search(r'<span class="t">(.*?)</span>', sm.group(1), re.S)
            if tm:
                title = strip_tags(tm.group(1))
        # 贪婪匹配到最后一个 </div>（正文内部有嵌套 div），把 body 自身的
        # 闭合标签排除掉，否则 EPUB 里会多出一个没有开标签的 </div>。
        bm = re.search(r'<div class="body">(.*)</div>\s*$', inner, re.S)
        body = bm.group(1).strip() if bm else ''
        # 跨文件脚注链接
        body = re.sub(r'href="#fn(\d+)"', r'href="notes.xhtml#fn\1"', body)
        if not chapters:
            chapters.append(('正文', []))
        chapters[-1][1].append((title or '片段 %d' % nfrag, body))

    if not chapters:
        raise ValueError('大纲 HTML 里没有找到折叠片段')
    return chapters, notes, nfrag


CSS = '''@page{margin:1.8cm 2cm}
body{font-family:"Noto Serif CJK SC","Source Han Serif SC","Songti SC","SimSun",serif;
 font-size:1em;line-height:1.85;margin:0}
h1{font-size:1.5em;border-bottom:2px solid #888;padding-bottom:.3em;margin:2em 0 1.2em}
h2{font-size:1.16em;margin:1.8em 0 .6em;padding-left:.5em;border-left:4px solid #999}
p{margin:.35em 0;orphans:2;widows:2}
div.say,div.ev,div.mark,div.branch,div.cond{margin:.35em 0;color:#444}
div.choice{margin:.5em 0 0 .6em;color:#8a4b00}
div.name{font-weight:bold;margin-top:.8em}
div.item{margin:.5em 0;background:#f2f2f2;padding:.2em .5em}
sup a{text-decoration:none;color:#3168a8}
ol.notes{font-size:.92em;line-height:1.6}
'''


def xhtml(title, inner, extra_head=''):
    # XHTML 要求空元素自闭合；body 逐字取自 HTML，可能含 <br> 等 HTML 式写法
    inner = re.sub(r'<br\s*/?>', '<br/>', inner)
    inner = re.sub(r'<hr\s*/?>', '<hr/>', inner)
    return ('<?xml version="1.0" encoding="utf-8"?>\n'
            '<!DOCTYPE html>\n'
            '<html xmlns="http://www.w3.org/1999/xhtml" '
            'xmlns:epub="http://www.idpf.org/2007/ops">\n'
            '<head><title>%s</title><meta charset="utf-8"/>\n'
            '<link rel="stylesheet" type="text/css" href="style.css"/>\n'
            '%s</head><body>\n%s\n</body></html>\n' % (esc(title), extra_head, inner))


def build(args):
    chapters, notes, nfrag = parse_html(args.html)
    files = {}
    ids = []
    nav = []

    for ci, (gname, frags) in enumerate(chapters, 1):
        fid = 'c%d' % ci
        ids.append(fid)
        inner = ['<h1>%s</h1>' % esc(gname)]
        sub = []
        for fi, (title, body) in enumerate(frags, 1):
            anchor = 'f%d_%d' % (ci, fi)
            inner.append('<h2 id="%s">%s</h2>' % (anchor, esc(title)))
            inner.append(body)
            sub.append('<li><a href="%s.xhtml#%s">%s</a></li>'
                       % (fid, anchor, esc(title)))
        files[fid + '.xhtml'] = xhtml(gname, '\n'.join(inner))
        nav.append('<li><a href="%s.xhtml">%s</a><ol>%s</ol></li>'
                   % (fid, esc(gname), '\n'.join(sub)))

    if notes:
        ids.append('notes')
        items = '\n'.join('<li id="fn%d">%s</li>' % (i, esc(n))
                          for i, n in enumerate(notes, 1))
        files['notes.xhtml'] = xhtml('注释', '<h1>注释</h1><ol class="notes">\n%s\n</ol>' % items)
        nav.append('<li><a href="notes.xhtml">注释</a></li>')

    navdoc = ('<?xml version="1.0" encoding="utf-8"?>\n'
              '<html xmlns="http://www.w3.org/1999/xhtml" '
              'xmlns:epub="http://www.idpf.org/2007/ops">\n'
              '<head><title>目录</title><meta charset="utf-8"/></head><body>\n'
              '<nav epub:type="toc"><h1>目录</h1><ol>\n%s\n</ol></nav>\n'
              '</body></html>\n' % '\n'.join(nav))
    files['nav.xhtml'] = navdoc
    files['style.css'] = CSS

    manifest = ['<item id="nav" href="nav.xhtml" media-type="application/xhtml+xml" properties="nav"/>',
                '<item id="css" href="style.css" media-type="text/css"/>']
    for fid in ids:
        manifest.append('<item id="%s" href="%s.xhtml" media-type="application/xhtml+xml"/>'
                        % (fid, fid))
    spine = '\n'.join('<itemref idref="%s"/>' % fid for fid in ids)
    now = datetime.datetime.now(datetime.timezone.utc).strftime('%Y-%m-%dT%H:%M:%SZ')
    opf = ('<?xml version="1.0" encoding="utf-8"?>\n'
           '<package xmlns="http://www.idpf.org/2007/opf" version="3.0" '
           'unique-identifier="bookid">\n<metadata '
           'xmlns:dc="http://purl.org/dc/elements/1.1/">\n'
           '<dc:title>%s</dc:title>\n<dc:language>zh-CN</dc:language>\n'
           '<dc:identifier id="bookid">urn:uuid:%s</dc:identifier>\n'
           '<dc:creator>%s</dc:creator>\n'
           '<meta property="dcterms:modified">%s</meta>\n'
           '</metadata>\n<manifest>\n%s\n</manifest>\n<spine>\n%s\n</spine>\n'
           '</package>\n'
           % (esc(args.title), uuid.uuid4(), esc(args.author or '未知'), now,
              '\n'.join(manifest), spine))

    container = ('<?xml version="1.0" encoding="utf-8"?>\n'
                 '<container xmlns="urn:oasis:names:tc:opendocument:xmlns:container" '
                 'version="1.0"><rootfiles><rootfile full-path="OEBPS/content.opf" '
                 'media-type="application/oebps-package+xml"/></rootfiles></container>\n')

    out = os.path.abspath(args.out)
    os.makedirs(os.path.dirname(out) or '.', exist_ok=True)
    with zipfile.ZipFile(out, 'w') as z:
        z.writestr('mimetype', 'application/epub+zip',
                   compress_type=zipfile.ZIP_STORED)
        z.writestr('META-INF/container.xml', container,
                   compress_type=zipfile.ZIP_DEFLATED)
        z.writestr('OEBPS/content.opf', opf, compress_type=zipfile.ZIP_DEFLATED)
        for name, data in files.items():
            z.writestr('OEBPS/' + name, data, compress_type=zipfile.ZIP_DEFLATED)
    print('已生成 %s：%d 章 / %d 片段 / %d 条注释'
          % (out, len(chapters), nfrag, len(notes)))


def main():
    ap = argparse.ArgumentParser(description='大纲阅读 HTML -> 纯正文 EPUB')
    ap.add_argument('html', help='大纲阅读 HTML 路径')
    ap.add_argument('--title', required=True, help='书名')
    ap.add_argument('--author', default='', help='作者')
    ap.add_argument('--out', required=True, help='输出 epub 路径')
    build(ap.parse_args())


if __name__ == '__main__':
    main()

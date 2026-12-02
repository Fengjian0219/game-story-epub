# -*- coding: utf-8 -*-
"""把扫描出的剧本文件按顺序抽成连续文稿（非 RPG Maker 引擎走这里）。

用法:
  python build.py "<解包目录>" <工作目录> --title "游戏名"
                 [--order order.json] [--min-len 2]

顺序来源（优先级从高到低）:
  1. <工作目录>/order.json  —— 人工/代理判定的顺序
  2. 自动：入口文件（first.ks / main.* / prologue）先行，其余按路径自然排序；
     按一级目录分章，目录按其中首个文件排序。

order.json 格式:
  {"chapters":[
     {"name":"序章","files":["scenario/first.ks","scenario/01_*.ks"]},
     {"name":"第一章","files":["scenario/10_*.ks","scenario/11_*.ks"]}
  ]}
  files 支持通配符，匹配 files.json 里的相对路径；没被列到的文件归入「其他」，排在最后。

产物: story.json / story_ja.md（结构与 RM 路线一致，后续 translate.py / epub.py 通用）
"""
import fnmatch
import glob
import io
import json
import os
import re
import sys

KANA = re.compile(r'[ぁ-んァ-ヶｦ-ﾟ]')
TAG = re.compile(r'\[[^\]\n]{0,40}\]')
RUBY = re.compile(r'\[ruby[^\]]*\]|\[r\b|\[/ruby\]')
CMD = re.compile(r'^(bg|ld|cl|wait|text|font|monocro|delay|quake|play|stop|bgm|se|mp3|'
                 r'wave|dwave|btn|setwindow|mov|if|goto|jump|gosub|return|select|menuset|'
                 r'resettimer|gettimer|caption|numalias|defsub|stralias|itoa|atoi|inc|dec|'
                 r'add|sub|mul|div|mod|rnd|save|load|end|caption|humanz|texth|rubyon|rubyoff|'
                 r'btnwait|spbtn|mp3loop|mp3stop|avi|cd|dwaveloop|dwave|exbtn|cell|lsph|'
                 r'print|mov|mul|sub)\b', re.I)
UI = re.compile(r'(を手に入れた|を装備した|セーブします|ロードします|'
                r'ＢＰ|ダメージ|戦闘不能|は逃げ出した|を唱えた|を倒した|は倒れた|'
                r'経験値|レベルアップ|^※|^◆|^■|^●|^【)')
MARK = re.compile(r'^(第[0-9０-９一二三四五六七八九十百]+[章話節部]|プロローグ|エピローグ|'
                  r'序章|終章|最終章|エンディング|ＥＤ|ＥＮＤ|.*篇)')


def natural(s):
    return [int(t) if t.isdigit() else t.lower() for t in re.split(r'(\d+)', s)]


def norm(s):
    s = s.replace('\r', '')
    s = s.replace('\\n', '\n')
    return s.strip()


def keep(text):
    t = text.strip()
    if not t or len(t) < 2:
        return False
    if not KANA.search(t):
        return False
    if UI.search(t):
        return False
    if re.fullmatch(r'[ぁ-んァ-ヶー・]{1,4}', t):   # 纯假名短名/音效，多半是名字标签
        return False
    return True


def from_ks(text):
    out = []
    for raw in text.split('\n'):
        s = raw.strip().lstrip('\ufeff')
        if not s or s.startswith(';') or s.startswith('//'):
            continue
        if s.startswith('*'):
            lb = s[1:].strip()
            if KANA.search(lb) and len(lb) <= 40:
                out.append(('ev', '▸ ' + lb))
            continue
        if s.startswith('@'):
            continue
        s = TAG.sub('', s)
        s = norm(s)
        if keep(s):
            out.append(('say', s))
    return out


def from_ns(text):
    out = []
    for raw in text.split('\n'):
        s = raw.strip().lstrip('\ufeff')
        if not s:
            continue
        if s.startswith('*'):
            lb = s[1:].strip()
            if KANA.search(lb) and len(lb) <= 40:
                out.append(('ev', '▸ ' + lb))
            continue
        if s[0] in ';:\\' or CMD.match(s):
            continue
        s = TAG.sub('', s)
        s = norm(s)
        if keep(s):
            out.append(('say', s))
    return out


def from_code(text):
    """TJS / JS / 一般代码：抽字符串字面量里的日文"""
    out, seen = [], set()
    for m in re.finditer(r'''(["'])((?:\\.|(?!\1)[^\\\n]){2,400})\1''', text):
        s = m.group(2)
        s = s.replace('\\n', '\n').replace('\\"', '"').replace("\\'", "'")
        s = norm(s)
        if KANA.search(s) and keep(s) and s not in seen:
            seen.add(s)
            out.append(('say', s))
    return out


def from_json(text):
    try:
        data = json.loads(text)
    except Exception:
        return from_plain(text)
    out = []

    def walk(v):
        if isinstance(v, str):
            s = norm(v)
            if keep(s):
                out.append(('say', s))
        elif isinstance(v, list):
            for x in v:
                walk(x)
        elif isinstance(v, dict):
            for k, x in v.items():
                walk(x)

    walk(data)
    return out


def from_plain(text):
    out = []
    for raw in text.split('\n'):
        s = norm(raw.lstrip('\ufeff'))
        if not s:
            continue
        if keep(s):
            out.append(('say', s))
    return out


def extract(path, text, enc):
    ext = os.path.splitext(path)[1].lower()
    if ext == '.json':
        rows = from_json(text)
    elif ext in ('.tjs', '.js', '.s'):
        rows = from_code(text) or from_plain(text)
    elif ext == '.rpy':
        rows = []
        for raw in text.split('\n'):
            s = raw.strip()
            if s.startswith('label '):
                rows.append(('ev', '▸ ' + s[6:].strip(' :')))
            elif s.startswith('"') and s.endswith('"') and KANA.search(s):
                rows.append(('say', norm(s.strip('"'))))
    elif ext in ('.ks', '.ks2'):
        rows = from_ks(text)
    elif ext in ('.txt', '.scn', '.vm', '.lst', '.dtl', '.msg'):
        rows = from_ns(text)
    else:
        rows = from_plain(text)

    # 章节标记 + 去连续重复
    final, last = [], None
    for kind, s in rows:
        if kind == 'say' and MARK.match(s) and len(s) <= 30:
            final.append(('mark', s))
            continue
        if kind == 'say' and s == last:
            continue
        last = s
        final.append((kind, s))
    return final


def load_order(work, files):
    rels = [f['rel'] for f in files]
    p = os.path.join(work, 'order.json')
    chapters = []
    used = set()
    if os.path.exists(p):
        spec = json.load(io.open(p, encoding='utf-8'))
        for ch in spec.get('chapters', []):
            got = []
            for pat in ch.get('files', []):
                if any(c in pat for c in '*?['):
                    sel = [r for r in rels if fnmatch.fnmatch(r, pat)]
                else:
                    sel = [r for r in rels if r == pat]
                for r in sorted(sel, key=natural):
                    if r not in used:
                        used.add(r)
                        got.append(r)
            if got:
                chapters.append({'name': ch.get('name') or '章节', 'files': got})
        rest = [r for r in rels if r not in used]
        if rest:
            chapters.append({'name': spec.get('rest_name') or '其他', 'files': rest})
        return chapters

    # 自动：入口文件先行
    entry = re.compile(r'(^|/)(first|main|start|prologue|序章|はじめに)\.', re.I)
    head = [r for r in rels if entry.search(r)]
    tail = [r for r in rels if r not in head]
    rels = sorted(head, key=natural) + sorted(tail, key=natural)

    bydir = {}
    for r in rels:
        d = os.path.dirname(r) or '.'
        bydir.setdefault(d, []).append(r)
    order_dirs = sorted(bydir, key=lambda d: natural(bydir[d][0]))
    if len(order_dirs) == 1:
        return [{'name': order_dirs[0] if order_dirs[0] != '.' else '本篇',
                 'files': bydir[order_dirs[0]]}]
    return [{'name': d if d != '.' else '本篇', 'files': bydir[d]} for d in order_dirs]


def main():
    if len(sys.argv) < 3:
        print(__doc__)
        raise SystemExit(1)
    root, work = os.path.abspath(sys.argv[1]), os.path.abspath(sys.argv[2])
    arg = lambda k, d: sys.argv[sys.argv.index(k) + 1] if k in sys.argv else d
    title = arg('--title', '剧情阅读')
    min_len = int(arg('--min-len', 2))

    fpath = os.path.join(work, 'files.json')
    if not os.path.exists(fpath):
        raise SystemExit('缺 files.json，先跑 scan.py')
    files = json.load(io.open(fpath, encoding='utf-8'))
    byrel = {f['rel']: f for f in files}
    chapters = load_order(work, files)

    story = {'title': title, 'chapters': []}
    md = ['# %s（原文·剧情顺序）\n' % title,
          '> 由解包目录的脚本文件按顺序抽取台词；章节/文件顺序可在 order.json 中调整。\n']
    stats = []
    for ci, ch in enumerate(chapters, 1):
        secs = []
        md.append('\n# %s\n' % ch['name'])
        for fi, rel in enumerate(ch['files'], 1):
            f = byrel.get(rel)
            if not f:
                continue
            text, enc = '', f.get('enc') or 'utf-8'
            raw = open(f['abs'], 'rb').read()
            if raw[:2] in (b'\xff\xfe', b'\xfe\xff'):
                text = raw.decode('utf-16', 'replace')
            else:
                for e in (enc, 'utf-8', 'cp932', 'gbk'):
                    try:
                        text = raw.decode(e)
                        break
                    except Exception:
                        continue
            rows = extract(f['abs'], text or '', enc)
            blocks = []
            for kind, s in rows:
                if kind == 'say' and len(s) < min_len:
                    continue
                blocks.append({'t': kind, 'x': s})
            if not any(b['t'] == 'say' for b in blocks):
                continue
            secs.append({'map': fi, 'mapname': rel.replace('/', ' / '), 'file': rel,
                         'blocks': blocks})
            md.append('\n## %s\n' % rel)
            for b in blocks:
                if b['t'] == 'say':
                    md.append(b['x'])
                elif b['t'] == 'ev':
                    md.append('\n**%s**\n' % b['x'])
                elif b['t'] == 'mark':
                    md.append('\n*〔%s〕*\n' % b['x'])
            stats.append((ch['name'], rel, sum(1 for b in blocks if b['t'] == 'say')))
        if secs:
            story['chapters'].append({'name': ch['name'], 'sections': secs})

    json.dump(story, io.open(os.path.join(work, 'story.json'), 'w', encoding='utf-8'),
              ensure_ascii=False, indent=1)
    io.open(os.path.join(work, 'story_ja.md'), 'w', encoding='utf-8').write('\n'.join(md))

    out = ['# %s 目录\n' % title, '\n| 章 | 文件 | 台词 |\n|---|---|---:|\n']
    for c, r, n in stats:
        out.append('| %s | %s | %d |' % (c, r, n))
    io.open(os.path.join(work, 'outline.md'), 'a', encoding='utf-8').write('\n' + '\n'.join(out))

    total = sum(n for _, _, n in stats)
    print('章节 %d，文件 %d，台词 %d' % (len(story['chapters']), len(stats), total))
    for c in story['chapters']:
        n = sum(1 for s in c['sections'] for b in s['blocks'] if b['t'] == 'say')
        print('  %-28s %3d files %6d lines' % (c['name'], len(c['sections']), n))
    print('下一步: 核对 story_ja.md，然后 glossary.py → translate.py')


if __name__ == '__main__':
    main()

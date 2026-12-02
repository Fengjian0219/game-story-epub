# -*- coding: utf-8 -*-
"""扫描解包目录：找出所有含日文的文本文件，出清单和目录树。

用法:
  python scan.py "<解包目录>" <工作目录> [--min-lines 3] [--ext .ks,.txt]

产物:
  files.json   候选文本文件（相对路径、编码、行数、日文行数、前几行样本）
  outline.md   目录树 + 候选文件表（按自然顺序），用于人工/代理判断剧情顺序

接下来：看 outline.md 判断顺序 → 可手写 order.json → build.py
"""
import glob
import io
import json
import os
import re
import sys

TEXT_EXT = {
    '.txt', '.ks', '.tjs', '.scn', '.csv', '.json', '.ini', '.xml', '.html', '.htm',
    '.js', '.s', '.rpy', '.vm', '.ls', '.mjo', '.po', '.yaml', '.yml', '.md', '.tsv',
    '.asd', '.ks2', '.dtl', '.msg', '.str', '.strings',
}
SKIP_DIR = {'__pycache__', '.git', 'node_modules', 'save', 'savedata', 'saves',
            'backup', 'bak', '_bak'}
KANA = re.compile(r'[ぁ-んァ-ヶｦ-ﾟ]')
HAN = re.compile(r'[一-龥]')
CTRL = re.compile(r'[\x00-\x08\x0b\x0c\x0e-\x1f]')


def natural(s):
    return [int(t) if t.isdigit() else t.lower() for t in re.split(r'(\d+)', s)]


def decode(raw):
    """返回 (文本, 编码名)；失败返回 ('', '')"""
    if raw[:2] in (b'\xff\xfe', b'\xfe\xff'):
        try:
            return raw.decode('utf-16'), 'utf-16'
        except Exception:
            pass
    for enc in ('utf-8-sig', 'utf-8', 'cp932', 'shift_jis', 'gbk', 'euc-jp'):
        try:
            t = raw.decode(enc)
        except Exception:
            continue
        bad = t.count('\ufffd') + len(CTRL.findall(t))
        if bad <= max(2, len(t) // 2000):
            return t, enc
    return '', ''


def text_score(text):
    lines = text.split('\n')
    jp = [l for l in lines if KANA.search(l)]
    return len(lines), len(jp), sum(len(KANA.findall(l)) for l in jp)


def walk(root):
    for dirpath, dirnames, filenames in os.walk(root):
        dirnames[:] = sorted([d for d in dirnames if d.lower() not in SKIP_DIR],
                             key=natural)
        for f in sorted(filenames, key=natural):
            yield os.path.join(dirpath, f)


def main():
    if len(sys.argv) < 3:
        print(__doc__)
        raise SystemExit(1)
    root, work = os.path.abspath(sys.argv[1]), os.path.abspath(sys.argv[2])
    arg = lambda k, d: sys.argv[sys.argv.index(k) + 1] if k in sys.argv else d
    min_lines = int(arg('--min-lines', 2))
    exts = {e if e.startswith('.') else '.' + e
            for e in arg('--ext', '').split(',') if e.strip()} or TEXT_EXT
    os.makedirs(work, exist_ok=True)

    files, skipped = [], 0
    for p in walk(root):
        ext = os.path.splitext(p)[1].lower()
        if ext not in exts:
            continue
        try:
            size = os.path.getsize(p)
        except OSError:
            continue
        if size == 0 or size > 32 << 20:
            skipped += 1
            continue
        raw = open(p, 'rb').read()
        text, enc = decode(raw)
        if not text:
            skipped += 1
            continue
        total, jp, kana = text_score(text)
        if jp < min_lines:
            skipped += 1
            continue
        sample = [l.strip() for l in text.split('\n') if KANA.search(l)][:3]
        files.append({
            'rel': os.path.relpath(p, root).replace('\\', '/'),
            'abs': p,
            'size': size,
            'enc': enc,
            'lines': total,
            'jp_lines': jp,
            'kana': kana,
            'ratio': round(jp / max(1, total), 3),
            'sample': [s[:80] for s in sample],
        })

    files.sort(key=lambda x: natural(x['rel']))
    json.dump(files, io.open(os.path.join(work, 'files.json'), 'w', encoding='utf-8'),
              ensure_ascii=False, indent=1)

    # ---------- outline ----------
    out = ['# 解包目录扫描', '',
           '- 根目录: `%s`' % root,
           '- 候选文本文件: **%d** 个（跳过 %d 个非文本/无日文）' % (len(files), skipped),
           '- 日文行合计: **%d**' % sum(f['jp_lines'] for f in files), '',
           '## 目录分布', '', '| 目录 | 文件 | 日文行 |', '|---|---:|---:|']
    bydir = {}
    for f in files:
        d = os.path.dirname(f['rel']) or '.'
        a = bydir.setdefault(d, [0, 0])
        a[0] += 1
        a[1] += f['jp_lines']
    for d in sorted(bydir, key=natural):
        out.append('| %s | %d | %d |' % (d, bydir[d][0], bydir[d][1]))

    out += ['', '## 候选文件（自然顺序）', '',
            '| # | 文件 | 编码 | 行 | 日文行 | 样本 |', '|---:|---|---|---:|---:|---|']
    for i, f in enumerate(files, 1):
        s = (f['sample'][0] if f['sample'] else '').replace('|', '\\|')
        out.append('| %d | %s | %s | %d | %d | %s |'
                   % (i, f['rel'], f['enc'], f['lines'], f['jp_lines'], s))

    io.open(os.path.join(work, 'outline.md'), 'w', encoding='utf-8').write('\n'.join(out))
    print('候选 %d 个文件，日文行 %d；跳过 %d'
          % (len(files), sum(f['jp_lines'] for f in files), skipped))
    print('清单: %s' % os.path.join(work, 'outline.md'))
    print('下一步: 判断顺序后 python build.py "%s" "%s" [--title 游戏名]' % (root, work))


if __name__ == '__main__':
    main()

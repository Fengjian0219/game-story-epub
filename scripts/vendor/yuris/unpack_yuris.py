# -*- coding: utf-8 -*-
"""YU-RIS .ypf 解包（只解包，不依赖 Translator++ 界面）。

用法:
  python unpack_yuris.py <游戏目录或 *.ypf> <输出目录> [--tool ypf-repacker.exe]

调用 ypf-repacker -e，在输出目录的副本上操作，绝不改原 ypf。
下载源见 scripts/vendor/README.md。
"""
import argparse
import glob
import os
import shutil
import subprocess


def find_tool(explicit=''):
    cands = [explicit, os.environ.get('YPF_REPACKER', '')]
    for base in (os.environ.get('GAME_TOOLS_DIR', ''),
                 os.environ.get("VNTEXTPATCH_BIN", "")):
        if os.path.isdir(base):
            cands += glob.glob(os.path.join(base, '**', 'ypf-repacker.exe'), recursive=True)
    cands += [shutil.which('ypf-repacker.exe') or '']
    for p in cands:
        if p and os.path.exists(p):
            return p
    return ''


def inputs(src):
    if os.path.isfile(src):
        return [src] if src.lower().endswith('.ypf') else []
    fs = glob.glob(os.path.join(src, '**', '*.ypf'), recursive=True)
    # 主剧本包优先，update1.ypf（汉化补丁包）排后面
    fs.sort(key=lambda p: (os.path.basename(p).lower().startswith('update'), p))
    return fs


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument('src')
    ap.add_argument('out')
    ap.add_argument('--tool', default='')
    a = ap.parse_args()
    os.makedirs(a.out, exist_ok=True)
    fs = inputs(a.src)
    if not fs:
        raise SystemExit('没找到 *.ypf: %s' % a.src)
    exe = find_tool(a.tool)
    if not exe:
        raise SystemExit('未找到 ypf-repacker.exe。下载: '
                         'https://github.com/dreamsavior/ypf-repacker/releases')
    for f in fs:
        local = os.path.join(a.out, os.path.basename(f))
        if os.path.abspath(f) != os.path.abspath(local):
            shutil.copy2(f, local)
        subprocess.run([exe, '-e', local], cwd=a.out, check=False)
    ybn = glob.glob(os.path.join(a.out, '**', '*.ybn'), recursive=True)
    if not ybn:
        raise SystemExit('ypf 解包后没有 .ybn，检查 ypf-repacker 的引擎版本参数')
    print('YU-RIS 已解出 %d 个 ybn: %s' % (len(ybn), a.out))
    print('下一步: python scripts/scan.py "%s" <工作目录>' % a.out)


if __name__ == '__main__':
    main()

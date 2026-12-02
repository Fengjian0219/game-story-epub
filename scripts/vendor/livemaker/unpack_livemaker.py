# -*- coding: utf-8 -*-
"""LiveMaker 解包（调用 Translator++ 内置的 pylivemaker 插件，或本机 pip 安装版）。

用法:
  python unpack_livemaker.py <游戏目录或游戏exe/dat> <输出目录> [--python PY] [--tplus T++根目录]

找解释器的顺序：--python > --tplus > 自动探测 T++ 的 python/*/python.exe > 当前 python。
优先用同环境的 Scripts/lmar.exe；没有就用 `python -c "from livemaker.cli.lmar import lmar; lmar()"`。
不随包分发 pylivemaker（第三方 GPLv3），下载源见 scripts/vendor/README.md。
"""
import argparse
import glob
import os
import subprocess
import sys


def _has_livemaker(py):
    try:
        r = subprocess.run([py, '-c', 'import livemaker; print(livemaker.__version__)'],
                           stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
                           timeout=20, check=False)
        return r.returncode == 0
    except Exception:
        return False


def find_python(explicit='', tplus=''):
    cands = []
    if explicit:
        cands.append(explicit)
    if tplus:
        cands += glob.glob(os.path.join(tplus, 'python', '*', 'python.exe'))
        cands += glob.glob(os.path.join(tplus, 'python', '*', 'python'))
    for base in (os.environ.get('TPLUS_ROOT', ''),
                 os.environ.get('GAME_TOOLS_DIR', '')):
        if base and os.path.isdir(base):
            for d in glob.glob(os.path.join(base, '*Translator*')) + [base]:
                cands += glob.glob(os.path.join(d, 'python', '*', 'python.exe'))
    cands.append(sys.executable)
    seen = set()
    for p in cands:
        p = os.path.abspath(p) if p else p
        if p and p not in seen and os.path.exists(p) and _has_livemaker(p):
            return p
    return ''


def find_inputs(src):
    if os.path.isfile(src):
        return [src]
    pats = ('*.exe', '*.dat', '*.lpk')
    out = []
    for pat in pats:
        out += glob.glob(os.path.join(src, pat))
    # exe 优先（LiveMaker 常把归档附在 exe 尾部）
    out.sort(key=lambda p: (0 if p.lower().endswith('.exe') else 1, p))
    return out


def extract(py, target, out):
    env = os.path.dirname(py)
    lmar = os.path.join(env, 'Scripts', 'lmar.exe')
    if os.path.exists(lmar):
        cmd = [lmar, 'x', target, '-o', out]
    else:
        cmd = [py, '-c', 'from livemaker.cli.lmar import lmar; lmar()',
               'x', target, '-o', out]
    r = subprocess.run(cmd, cwd=out, check=False)
    return r.returncode == 0 and bool(os.listdir(out))


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument('src')
    ap.add_argument('out')
    ap.add_argument('--python', default='')
    ap.add_argument('--tplus', default='')
    a = ap.parse_args()
    os.makedirs(a.out, exist_ok=True)
    py = find_python(a.python, a.tplus)
    if not py:
        raise SystemExit('未找到带 livemaker 模块的 Python。安装: pip install pylivemaker\n'
                         '或用 --python 指向 T++ 的 python/3.10.5-x64-def/python.exe')
    print('使用 Python:', py)
    inputs = find_inputs(a.src)
    if not inputs:
        raise SystemExit('没找到 LiveMaker 的 exe/dat 归档: %s' % a.src)
    for target in inputs:
        try:
            ok = extract(py, target, a.out)
        except Exception as e:
            print('  跳过 %s: %s' % (os.path.basename(target), e))
            ok = False
        print('%-40s %s' % (os.path.basename(target), 'OK' if ok else '不是 LiveMaker 归档'))
        if ok:
            print('LiveMaker 已解出: %s' % a.out)
            return
    raise SystemExit('LiveMaker 解包失败；可手动运行: lmar x <exe> -o "%s"' % a.out)


if __name__ == '__main__':
    main()

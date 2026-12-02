# -*- coding: utf-8 -*-
"""NScripter nscript.dat 解包（NSDEC；没工具时用 XOR 0x84 纯 Python 兜底）。

用法:
  python unpack_nscripter.py <游戏目录或 nscript.dat> <输出目录> [--nsdec NSDEC.exe]

NSDEC 只从自己的目录读 nscript.dat，所以这里把所有东西复制到输出目录再跑。
下载源见 scripts/vendor/README.md。
"""
import argparse
import glob
import os
import shutil
import subprocess


def find_nsdec(explicit=''):
    cands = [explicit, os.environ.get('NSDEC', '')]
    for base in (os.environ.get('GAME_TOOLS_DIR', ''),
                 os.environ.get('GAME_ROOT', '')):
        if os.path.isdir(base):
            cands += glob.glob(os.path.join(base, '**', 'nsdec.exe'), recursive=True)
    cands.append(shutil.which('nsdec.exe') or '')
    for p in cands:
        if p and os.path.exists(p):
            return p
    return ''


def xor_decrypt(src, dst):
    data = open(src, 'rb').read()
    plain = bytes(b ^ 0x84 for b in data)
    # 先按 cp932 试，失败按 GBK（中文版 NS 296）
    for enc in ('cp932', 'gbk', 'utf-8'):
        try:
            text = plain.decode(enc)
            break
        except UnicodeDecodeError:
            continue
    else:
        text = plain.decode('cp932', 'replace')
    open(dst, 'w', encoding='utf-8').write(text)
    return dst


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument('src')
    ap.add_argument('out')
    ap.add_argument('--nsdec', default='')
    a = ap.parse_args()
    os.makedirs(a.out, exist_ok=True)
    dat = a.src if os.path.isfile(a.src) else os.path.join(a.src, 'nscript.dat')
    if not os.path.isfile(dat):
        raise SystemExit('没找到 nscript.dat: %s' % a.src)
    local = os.path.join(a.out, 'nscript.dat')
    shutil.copy2(dat, local)
    exe = find_nsdec(a.nsdec)
    if exe:
        shutil.copy2(exe, os.path.join(a.out, os.path.basename(exe)))
        for name in ('envdata', 'readme.txt'):
            for p in glob.glob(os.path.join(os.path.dirname(exe), name)):
                shutil.copy2(p, os.path.join(a.out, name))
        subprocess.run([os.path.join(a.out, os.path.basename(exe))], cwd=a.out, check=False)
    else:
        print('未找到 NSDEC.exe，使用 XOR 0x84 兜底（仅适用于标准 nscript.dat）')
        xor_decrypt(local, os.path.join(a.out, 'result.txt'))
    result = [p for p in glob.glob(os.path.join(a.out, '*'))
              if os.path.basename(p).lower() in ('result.txt', '0.txt')]
    if not result:
        raise SystemExit('解包失败，没生成 result.txt / 0.txt。'
                         'NSDEC 下载: http://nscripter.insani.org/downloads/nsdec.zip')
    print('NScripter 已解出: %s' % ', '.join(result))
    print('下一步: python scripts/scan.py "%s" <工作目录>' % a.out)


if __name__ == '__main__':
    main()

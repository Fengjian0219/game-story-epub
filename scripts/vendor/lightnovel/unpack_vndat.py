# -*- coding: utf-8 -*-
"""Light.vn 解包（只解包，不依赖 lightnovel-cn-patch 的 config.json）。

用法:
  python unpack_vndat.py <游戏目录或 *.vndat> <输出目录> [--tools 工具目录] [--password 密码]

优先用 Light.vnTools.exe（复制 vndat 到输出目录后再解，绝不动原游戏）；
若提供 --password 且本机没工具，直接用 Python zipfile 解密解包。
下载源见 scripts/vendor/README.md。
"""
import argparse
import glob
import os
import shutil
import subprocess
import zipfile


def find_tools(explicit=''):
    cands = [explicit, os.environ.get('LIGHTVN_TOOLS', '')]
    for base in (os.environ.get('GAME_TOOLS_DIR', ''),):
        if os.path.isdir(base):
            cands += glob.glob(os.path.join(base, '*Light*')) + [base]
    for d in cands:
        if not d:
            continue
        for p in (os.path.join(d, 'LightvnTools.exe'),
                  os.path.join(d, 'bin', 'LightvnTools.exe')):
            if os.path.exists(p):
                return p
    return shutil.which('LightvnTools.exe') or ''


def inputs(src):
    if os.path.isfile(src):
        return [src] if src.lower().endswith('.vndat') else []
    return sorted(glob.glob(os.path.join(src, '*.vndat')) +
                  glob.glob(os.path.join(src, 'Data', '*.vndat')))


def unzip_password(vndat, out, password):
    name = os.path.splitext(os.path.basename(vndat))[0]
    dst = os.path.join(out, name)
    os.makedirs(dst, exist_ok=True)
    with zipfile.ZipFile(vndat) as z:
        z.extractall(dst, pwd=password.encode())
    return dst


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument('src')
    ap.add_argument('out')
    ap.add_argument('--tools', default='')
    ap.add_argument('--password', default='')
    a = ap.parse_args()
    os.makedirs(a.out, exist_ok=True)
    files = inputs(a.src)
    if not files:
        raise SystemExit('没找到 *.vndat: %s' % a.src)
    exe = find_tools(a.tools)
    for f in files:
        local = os.path.join(a.out, os.path.basename(f))
        if os.path.abspath(f) != os.path.abspath(local):
            shutil.copy2(f, local)
        if exe:
            r = subprocess.run([exe, '--no-pause', local], cwd=a.out, check=False)
            if r.returncode != 0:
                subprocess.run([exe, local], cwd=a.out, check=False)
        elif a.password:
            unzip_password(local, a.out, a.password)
        else:
            raise SystemExit('未找到 LightvnTools.exe。下载: '
                             'https://github.com/bungaku-moe/Light.vnTools/releases '
                             '或用 --password 提供 vndat 密码')
    scene = [p for p in glob.glob(os.path.join(a.out, '**', 'Scripts'), recursive=True)]
    print('Light.vn 已解出: %s' % a.out)
    print('剧本目录候选: %s' % (', '.join(scene) if scene else '未找到 Scripts/，请人工辨认'))
    print('下一步: python scripts/scan.py "%s" <工作目录>' % a.out)


if __name__ == '__main__':
    main()

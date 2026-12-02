# -*- coding: utf-8 -*-
"""vndat 解包/封包封装。Light.vnTools 会把 <name>.vndat 解成同目录的 <name>/ 文件夹；
把一个 <name>/ 文件夹拖给工具会重新封成 <name>.vndat（在原 vndat 同目录）。

用法（设 LN_PROJECT 后）：
  python vndat.py unpack <vndat路径>          # 解包到 work/extracted/<name>/
  python vndat.py pack   <文件夹路径>          # 封包（文件夹需与一个同名 .vndat 同目录）
  python vndat.py export-fonts                # 从原版 font_vndat 导出字体到 work/fonts_orig/

说明：vndat 本质是加密 zip，密码由游戏决定。LightvnTools 会自动尝试内置密码，
也可在 config.json 里指定 vndat_password 用 Python 直接读写。
"""
import os, sys, shutil, zipfile, subprocess
import common as C

TOOL = C.CFG['lightvn_tools']
EXE = os.path.join(TOOL, 'LightvnTools.exe')
PWD = C.CFG.get('vndat_password', '').encode() if C.CFG.get('vndat_password') else None


def run_tool(target):
    """调用 LightvnTools.exe 处理 target（文件=解包，目录=封包）"""
    r = subprocess.run([EXE, os.path.basename(target)], cwd=os.path.dirname(os.path.abspath(target)),
                       capture_output=True, text=True)
    print(r.stdout.strip()[:500])
    if r.returncode != 0:
        print('ERR', r.stderr.strip()[:300])


def unpack(vndat, dest=None):
    vndat = os.path.abspath(vndat)
    run_tool(vndat)
    name = os.path.basename(vndat).replace('.vndat', '')
    src = os.path.join(os.path.dirname(vndat), name)
    dest = dest or os.path.join(C.WORK, 'extracted', name)
    if os.path.abspath(src) != os.path.abspath(dest):
        C.ensure_dir(os.path.dirname(dest))
        if os.path.exists(dest):
            shutil.rmtree(dest)
        shutil.move(src, dest)
    print('解包完成:', dest)
    return dest


def pack(folder):
    folder = os.path.abspath(folder)
    run_tool(folder)
    vndat = folder + '.vndat'
    print('封包完成:', vndat, os.path.getsize(vndat) if os.path.exists(vndat) else 'FAILED')
    return vndat


def python_unzip(vndat, out, password=None):
    """纯 Python 解压（当工具不可用或需批量导出字体时）"""
    z = zipfile.ZipFile(vndat)
    z.extractall(out, pwd=password or PWD)
    print('解压', vndat, '->', out, len(z.namelist()), '项')


def export_fonts():
    """从原版 font_vndat 导出字体到 work/fonts_orig（用于度量对齐）"""
    orig_vndat = os.path.join(C.ROOT, '_原始备份', C.CFG['font_vndat'])
    if not os.path.exists(orig_vndat):
        orig_vndat = os.path.join(C.DATA_DIR, C.CFG['font_vndat'])
    out = os.path.join(C.WORK, 'fonts_orig')
    C.ensure_dir(out)
    z = zipfile.ZipFile(orig_vndat)
    for n in z.namelist():
        if n.lower().endswith(('.ttf', '.otf', '.ttc')):
            data = z.read(n, pwd=PWD)
            open(os.path.join(out, os.path.basename(n)), 'wb').write(data)
            print('导出字体', os.path.basename(n), len(data))


if __name__ == '__main__':
    cmd = sys.argv[1]
    if cmd == 'unpack':
        unpack(sys.argv[2], sys.argv[3] if len(sys.argv) > 3 else None)
    elif cmd == 'pack':
        pack(sys.argv[2])
    elif cmd == 'export-fonts':
        export_fonts()
    else:
        print(__doc__)

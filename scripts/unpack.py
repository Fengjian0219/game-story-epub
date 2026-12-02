# -*- coding: utf-8 -*-
"""统一解包入口：内置各引擎脚本 -> T++ 自带解包器 -> GARbro -> 人工导出。

用法:
  python unpack.py --probe
  python unpack.py "<游戏目录>" <工作目录> [--engine rm|wolf|enigmavb|kirikiri|tyrano|yuris|lightnovel|nscripter|renpy|pc98|livemaker|garbro|none]

设计:
  - 所有解包都在 <工作目录>/_game 副本上做，绝不动原游戏（rpgmt / wolfDec 会就地删除归档）。
  - RM / Wolf / EnigmaVB 用 T++ 的 rpgmt / wolfDec / EnigmaVBUnpacker。
  - Kirikiri、Tyrano、YU-RIS、Light.vn、NScripter、Ren'Py、PC-98、LiveMaker
    直接用 scripts/vendor/ 下内置的解包脚本（来源与下载源见 vendor/README.md）。
  - 其它归档走 GARbro.Console；没有 Console 就打印 GUI 路径让人导出到 <工作目录>/_game。
  - 解到哪都行，后续 scan.py / build.py / order.py 只关心 <工作目录>/_game 里的明文。
"""
import glob
import os
import shutil
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
VENDOR = os.path.join(HERE, 'vendor')
sys.path.insert(0, HERE)
try:
    import probe as engine_probe
except Exception:
    engine_probe = None

SEARCH = [
    os.environ.get('GAME_TOOLS_DIR', ''),
    os.environ.get('GAME_ROOT', ''),
    os.environ.get('DESKTOP_DIR', ''),
    *[p for p in (os.environ.get('EXTRA_TOOLS_DIR', ''), './tools') if p],
]

ARCHIVE_EXT = ('.xp3', '.ypf', '.pac', '.pfs', '.arc', '.pak', '.dat', '.bin',
               '.vndat', '.wolf', '.rgss3a', '.rgssad', '.rgss2a', '.rpa', '.nsa', '.dxa')


def _walk_top(base, depth=2):
    """只往下探 depth 层，避免全盘递归。"""
    out = [base]
    cur = [base]
    for _ in range(depth):
        nxt = []
        for d in cur:
            try:
                for e in os.scandir(d):
                    if e.is_dir() and not e.name.startswith('.'):
                        out.append(e.path)
                        nxt.append(e.path)
            except Exception:
                pass
        cur = nxt
    return out


def find_tplus():
    for base in SEARCH:
        if not os.path.isdir(base):
            continue
        for d in _walk_top(base):
            exe = os.path.join(d, 'Translator++', '3rdParty', 'rpgmt_cli_v4.5', 'rpgmt.exe')
            if os.path.exists(exe):
                return d
    return ''


def find_garbro():
    """返回 (console_exe, gui_exe)"""
    console = gui = ''
    for base in SEARCH:
        if not os.path.isdir(base):
            continue
        for d in _walk_top(base):
            if not gui:
                p = os.path.join(d, 'GARbro.GUI.exe')
                if os.path.exists(p):
                    gui = p
            if not console:
                for n in ('GARbro.Console.exe', 'GARbro.CLI.exe'):
                    p = os.path.join(d, n)
                    if os.path.exists(p):
                        console = p
            if console and gui:
                return console, gui
    return console, gui


def tp_tool(tp, *rel):
    for r in rel:
        p = os.path.join(tp, 'Translator++', '3rdParty', r)
        if os.path.exists(p):
            return p
    return ''


def copy_game(game, stage, names=None, skip_big=True):
    os.makedirs(stage, exist_ok=True)
    if names:
        for n in names:
            for src in glob.glob(os.path.join(game, n)):
                if os.path.isfile(src):
                    shutil.copy2(src, os.path.join(stage, os.path.basename(src)))
        return stage
    for e in os.scandir(game):
        dst = os.path.join(stage, e.name)
        if os.path.exists(dst):
            continue
        if e.is_file():
            if skip_big and e.stat().st_size > 2 << 30:
                continue
            shutil.copy2(e.path, dst)
        elif e.is_dir() and e.name.lower() not in ('save', 'savedata', 'saves'):
            try:
                shutil.copytree(e.path, dst)
            except Exception as ex:
                print('  跳过 %s: %s' % (e.name, ex))
    return stage


def unpack_rm(game, work, tp):
    exe = tp_tool(tp, 'rpgmt_cli_v4.5/rpgmt.exe')
    if not exe:
        raise SystemExit('rpgmt.exe 不存在，检查 T++ 安装')
    stage = os.path.join(work, '_game')
    copy_game(game, stage, names=['Game.rgss3a', 'Game.rgssad', 'Game.rgss2a', 'Game.ini',
                                  'Game.exe', 'RGSS300.dll', 'RGSS301.dll',
                                  'RGSS202E.dll', 'RGSS200J.dll'])
    os.makedirs(os.path.join(work, '_patch'), exist_ok=True)
    subprocess.run([exe, stage, '-p', os.path.join(work, '_patch'),
                    '-o', os.path.join(work, '_out'), '-q'],
                   cwd=os.path.dirname(exe), check=False,
                   stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    if not glob.glob(os.path.join(stage, 'Data', '*.rvdata2')):
        raise SystemExit('RM 解包失败: %s' % exe)
    print('RM 已解出 Data（%d 个 rvdata2）' % len(glob.glob(os.path.join(stage, 'Data', '*.rvdata2'))))
    return stage


def unpack_wolf(game, work, tp):
    exe = tp_tool(tp, 'wolfDec/WolfDec.exe', 'wolfDec/WolfDec.0.3.2.exe')
    if not exe:
        raise SystemExit('wolfDec.exe 不存在，检查 T++ 安装')
    stage = os.path.join(work, '_game')
    copy_game(game, stage, names=['*.wolf', 'Data.wolf', 'Game.exe', 'Game.ini', '*.dll'])
    before = set(os.listdir(stage))
    for args in ([stage], []):
        subprocess.run([exe] + args, cwd=stage, check=False,
                       stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        if glob.glob(os.path.join(stage, 'Data', '**', '*'), recursive=True):
            break
    print('Wolf 解包完成，新增 %d 项' % (len(set(os.listdir(stage)) - before)))
    return stage


def unpack_enigmavb(game, work, tp):
    exe = tp_tool(tp, 'EnigmaVBUnpacker.exe')
    if not exe:
        raise SystemExit('EnigmaVBUnpacker.exe 不存在，检查 T++ 安装')
    game_exe = ''
    for p in glob.glob(os.path.join(game, '*.exe')):
        try:
            b = open(p, 'rb').read(4 << 20)
        except Exception:
            continue
        if b'EnigmaVB' in b or b'Enigma Virtual Box' in b:
            game_exe = p
            break
    if not game_exe:
        raise SystemExit('没找到 EnigmaVB 打包的 exe')
    out = os.path.join(work, '_game')
    os.makedirs(out, exist_ok=True)
    subprocess.run([exe, game_exe, out], check=False,
                   stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    if not os.listdir(out):
        subprocess.run([exe, game_exe], cwd=out, check=False,
                       stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    if not os.listdir(out):
        raise SystemExit('EnigmaVB 解包失败，手动运行: %s "%s"' % (exe, game_exe))
    print('EnigmaVB 已解出: %s' % out)
    return out


def archive_in(game):
    for e in os.scandir(game):
        if e.is_file() and e.name.lower().endswith(ARCHIVE_EXT):
            return e.path
    return ''


def unpack_garbro(game, work, console, gui):
    arc = archive_in(game)
    if not console:
        msg = ['未找到 GARbro.Console.exe。']
        if gui:
            msg.append('GUI: %s' % gui)
            msg.append('请用它打开归档 → 全选 → 解包到: %s' % os.path.join(work, '_game'))
        msg.append('想要命令行批量解包，可下载 GARbro Console 版放到同目录（GARbro.Console.exe）。')
        raise SystemExit('\n'.join(msg))
    out = os.path.join(work, '_game')
    os.makedirs(out, exist_ok=True)
    targets = [arc] if arc else [game]
    for t in targets:
        for cmd in ([console, '-x', '-o', out, t], [console, t, '-x', '-o', out]):
            subprocess.run(cmd, check=False, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            if os.listdir(out):
                break
        if os.listdir(out):
            break
    if not os.listdir(out):
        raise SystemExit('GARbro 解包失败: %s' % (arc or game))
    print('GARbro 已解出: %s' % out)
    return out


# ---------------------------------------------------------------- 内置引擎脚本
def stage_of(work):
    out = os.path.join(work, '_game')
    os.makedirs(out, exist_ok=True)
    return out


def run_vendor(script, *args):
    path = os.path.join(VENDOR, *script)
    if not os.path.isfile(path):
        raise SystemExit('内置脚本缺失: %s' % path)
    r = subprocess.run([sys.executable, path] + [str(a) for a in args], check=False)
    return r.returncode == 0


def _pick(files, prefer):
    for p in prefer:
        for f in files:
            if os.path.basename(f).lower() == p.lower():
                return f
    return files[0] if files else ''


def unpack_kirikiri(game, work):
    arcs = glob.glob(os.path.join(game, '**', '*.xp3'), recursive=True)
    if not arcs:
        raise SystemExit('没找到 .xp3')
    arc = _pick(arcs, ('data.xp3', 'scenario.xp3'))
    out = stage_of(work)
    local = os.path.join(out, os.path.basename(arc))
    if os.path.abspath(arc) != os.path.abspath(local):
        shutil.copy2(arc, local)
    if not run_vendor(('kirikiri2', 'xp3tool.py'), 'unpack', local, '-o', out):
        raise SystemExit('xp3tool 解包失败；加密归档可试 xp3_upk.exe / KrkrExtract'
                         '（下载源见 vendor/README.md）')
    print('Kirikiri 已解出: %s' % out)
    return out


def unpack_tyrano(game, work):
    exes = glob.glob(os.path.join(game, '*.exe'))
    if not exes:
        raise SystemExit('没找到 Tyrano exe')
    out = stage_of(work)
    if not run_vendor(('tyrano', 'unpack_exe.py'), exes[0], out):
        raise SystemExit('Tyrano 拆包失败')
    return out


def unpack_renpy(game, work):
    arcs = glob.glob(os.path.join(game, '**', '*.rpa'), recursive=True)
    if not arcs:
        raise SystemExit('没找到 .rpa（Ren\'Py 7+ 常是散装 game/ 目录，直接 scan 即可）')
    arc = _pick(arcs, ('scripts.rpa', 'archive.rpa'))
    out = stage_of(work)
    if not run_vendor(('renpy', 'rpa_archive.py'), 'unpack', arc, '-o', out):
        raise SystemExit('rpa 解包失败')
    return out


def unpack_pc98(game, work):
    imgs = []
    for e in os.scandir(game):
        if e.is_file() and e.name.lower().endswith(('.d88', '.fdi', '.hdi', '.img', '.dsk', '.2hd', '.fdd')):
            imgs.append(e.path)
    if not imgs:
        raise SystemExit('没找到 PC-98 镜像')
    out = stage_of(work)
    if not run_vendor(('pc98', 'pc98disk.py'), 'extract', imgs[0], out):
        raise SystemExit('PC-98 镜像解包失败')
    return out


def _builtin_wrapper(kind, game, work):
    out = stage_of(work)
    script = {
        'yuris': ('yuris', 'unpack_yuris.py'),
        'lightnovel': ('lightnovel', 'unpack_vndat.py'),
        'nscripter': ('nscripter', 'unpack_nscripter.py'),
        'livemaker': ('livemaker', 'unpack_livemaker.py'),
    }[kind]
    if not run_vendor(script, game, out):
        raise SystemExit('%s 解包失败（工具下载源见 scripts/vendor/README.md）' % kind)
    return out


BUILTIN = {
    'kirikiri': unpack_kirikiri,
    'tyrano': unpack_tyrano,
    'renpy': unpack_renpy,
    'pc98': unpack_pc98,
    'yuris': lambda g, w: _builtin_wrapper('yuris', g, w),
    'lightnovel': lambda g, w: _builtin_wrapper('lightnovel', g, w),
    'nscripter': lambda g, w: _builtin_wrapper('nscripter', g, w),
    'livemaker': lambda g, w: _builtin_wrapper('livemaker', g, w),
}

ENGINE_MAP = [
    ('Kirikiri2', 'kirikiri'), ('TyranoScript', 'tyrano'), ('YU-RIS', 'yuris'),
    ('Light.vn', 'lightnovel'), ('NScripter', 'nscripter'), ("Ren'Py", 'renpy'),
    ('LiveMaker', 'livemaker'), ('PC-98', 'pc98'),
]


def main():
    if len(sys.argv) < 2:
        print(__doc__)
        raise SystemExit(1)
    if sys.argv[1] == '--probe':
        tp = find_tplus()
        console, gui = find_garbro()
        print('T++      : %s' % (tp or '未找到'))
        print('GARbro C : %s' % (console or '未找到（只有 GUI）'))
        print('GARbro G : %s' % (gui or '未找到'))
        print('内置解包 : %s' % ', '.join(sorted(BUILTIN)))
        raise SystemExit(0)

    game, work = os.path.abspath(sys.argv[1]), os.path.abspath(sys.argv[2])
    arg = lambda k, d: sys.argv[sys.argv.index(k) + 1] if k in sys.argv else d
    force = arg('--engine', '')
    os.makedirs(work, exist_ok=True)
    tp = arg('--tplus', find_tplus())
    console, gui = find_garbro()

    hits = engine_probe.detect(game) if engine_probe else []
    engines = [h[0] for h in hits]
    print('探测: %s' % (', '.join(engines) or '未知'))

    # 已散装明文
    if glob.glob(os.path.join(game, '**', '*.rvdata2'), recursive=True):
        print('已是明文 Data，直接解析: %s' % game)
        return
    if glob.glob(os.path.join(game, '**', '*.ks'), recursive=True):
        print('已有明文脚本 (.ks)，跳过解包: %s' % game)
        return

    if force == 'none':
        print('跳过解包。请自行解到 %s 后运行 scan.py' % os.path.join(work, '_game'))
        return

    # MV/MZ：data/*.json 本身就是明文
    if any('RPG Maker MV' in e or 'RPG Maker MZ' in e for e in engines):
        print('MV/MZ 数据是明文 JSON，无需解包')
        print('下一步: python mvdata.py "%s" "%s"' % (game, work))
        return

    order = []
    if force:
        order = [force]
    else:
        if any('RPG Maker XP/VX' in e for e in engines):
            order.append('rm')
        if any('Wolf' in e for e in engines):
            order.append('wolf')
        if any('EnigmaVB' in e for e in engines):
            order.append('enigmavb')
        for name, key in ENGINE_MAP:
            if any(name in e for e in engines):
                if key not in order:
                    order.append(key)
        order.append('garbro')

    for kind in order:
        try:
            if kind == 'rm':
                if not tp:
                    print('未找到 T++，跳过 RM 路线')
                    continue
                stage = unpack_rm(game, work, tp)
            elif kind == 'wolf':
                if not tp:
                    print('未找到 T++，跳过 Wolf 路线')
                    continue
                stage = unpack_wolf(game, work, tp)
            elif kind == 'enigmavb':
                if not tp:
                    print('未找到 T++，跳过 EnigmaVB 路线')
                    continue
                stage = unpack_enigmavb(game, work, tp)
            elif kind in BUILTIN:
                stage = BUILTIN[kind](game, work)
            elif kind == 'none':
                print('跳过解包。')
                return
            else:
                stage = unpack_garbro(game, work, console, gui)
            print('解包目录: %s' % stage)
            print('下一步: python scan.py "%s" "%s"' % (stage, work))
            return
        except SystemExit as e:
            print('%s 路线未成功: %s' % (kind, e))

    raise SystemExit('全部解包路线失败。请按 vendor/README.md 下载对应工具，'
                     '或解到 %s' % os.path.join(work, '_game'))


if __name__ == '__main__':
    main()

# -*- coding: utf-8 -*-
"""识别游戏引擎 / 已有解包产物，给出推荐解包路线。

用法:
  python probe.py "<游戏目录>"
  python probe.py "<游戏目录>" --json
"""
import glob
import io
import json
import os
import re
import sys

SIGS = [
    # (引擎, 判定文件/目录, 说明)
    ('RPG Maker XP/VX/VX Ace', ['Game.rgss3a', 'Game.rgssad', 'Game.rgss2a', 'Data/*.rvdata2'], 'T++ rpgmt'),
    ('RPG Maker MV', ['www/data/System.json', 'www/js/rpg_core.js'], 'json 明文'),
    ('RPG Maker MZ', ['js/rmmz_core.js', 'data/System.json'], 'json 明文'),
    ('Wolf RPG', ['Data.wolf', '*.wolf'], 'T++ wolfDec'),
    ('Kirikiri2 / KAG', ['data.xp3', '*.xp3'], '内置 xp3tool / GARbro'),
    ('TyranoScript', ['data/scenario/first.ks', 'tyrano/*.js', 'resources/app/*.ks'], 'EnigmaVB / 内置 unpack_exe'),
    ('YU-RIS', ['ysbin.ypf', '*.ypf'], '内置 ypf-repacker 封装'),
    ('Light.vn', ['*.vndat'], '内置 Light.vnTools 封装'),
    ('NScripter', ['nscript.dat', '0.txt', '*.nsa'], '内置 NSDEC 封装 / GARbro'),
    ('Ren\'Py', ['game/script.rpy', '*.rpa', 'game/script.rpyc'], '内置 rpa_archive / unrpa'),
    ('Unity', ['GameAssembly.dll', '*_Data/globalgamemanagers', '*_Data/il2cpp_data'], 'AssetStudio / 外部工具'),
    ('AI5WIN (AliceSoft)', ['*.ARC', 'AI5WIN.exe'], 'GARbro / arc_conv'),
    ('DXLib', ['*.dxa', '*.dxa'], 'T++ DXExtract'),
    ('EnigmaVB 打包', ['resources/app.asar', 'nw.dll', 'EnigmaVB'], 'T++ EnigmaVBUnpacker'),
    ('LiveMaker', ['*.lsb', '*.lns'], '内置 pylivemaker（exe 尾部归档需 --engine livemaker）'),
    ('PC-98 镜像', ['*.d88', '*.fdi', '*.hdi'], '内置 pc98disk.py'),
]

SKIP_DIR = {'__pycache__', '.git', 'save', 'savedata', 'saves'}


def _glob(root, pat):
    if any(c in pat for c in '*?['):
        return glob.glob(os.path.join(root, pat))
    return [os.path.join(root, pat)] if os.path.exists(os.path.join(root, pat)) else []


def _enigma_signature(exe):
    try:
        with open(exe, 'rb') as f:
            b = f.read(4 << 20)
        return b'EnigmaVB' in b or b'Enigma Virtual Box' in b
    except Exception:
        return False


def detect(game):
    """返回 (引擎名, 命中项, 推荐路线, 备注)"""
    game = os.path.abspath(game)
    hits = []
    for name, pats, route in SIGS:
        got = []
        for p in pats:
            got += _glob(game, p)
        if got:
            hits.append((name, [os.path.relpath(x, game) for x in got][:3], route))
    # EnigmaVB 需读 exe 特征
    for exe in glob.glob(os.path.join(game, '*.exe')):
        if _enigma_signature(exe):
            hits.append(('EnigmaVB 打包（nw.js/Tyrano/Electron）',
                         [os.path.basename(exe)], 'T++ EnigmaVBUnpacker'))
            break
    # 已解包的明文脚本
    plain = []
    for pat in ('**/*.ks', '**/*.tjs', '**/*.scn', '**/*.rpy', '**/data/*.json'):
        plain += glob.glob(os.path.join(game, pat), recursive=True)
    plain = [p for p in plain if not any(s in p.split(os.sep) for s in SKIP_DIR)]
    if plain and not hits:
        hits.append(('已解包（明文脚本）', [os.path.relpath(plain[0], game)], '直接 scan'))
    return hits


def main():
    if len(sys.argv) < 2:
        print(__doc__)
        raise SystemExit(1)
    game = sys.argv[1]
    hits = detect(game)
    as_json = '--json' in sys.argv
    if as_json:
        print(json.dumps([{'engine': h[0], 'files': h[1], 'route': h[2]} for h in hits],
                         ensure_ascii=False, indent=1))
        return
    if not hits:
        print('未识别到已知归档特征：%s' % game)
        print('按目录结构人工判断，或直接用 GARbro 打开看看有没有归档。')
        return
    for name, files, route in hits:
        print('%-32s %-40s -> %s' % (name, ', '.join(files), route))


if __name__ == '__main__':
    main()

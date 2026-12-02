# -*- coding: utf-8 -*-
"""共享配置与工具函数。所有脚本通过项目根目录的 config.json 定位路径。"""
import os, json, re

ROOT = os.environ.get('LN_PROJECT', '')          # 项目工作目录（含 config.json）
if not ROOT:
    raise SystemExit('请先设置环境变量 LN_PROJECT=<项目工作目录>，该目录需含 config.json')

CFG_PATH = os.path.join(ROOT, 'config.json')
CFG = json.load(open(CFG_PATH, encoding='utf-8'))

WORK = os.path.join(ROOT, 'work')
OUTDIR = os.path.join(WORK, 'out_scripts')
GL_PATH = os.path.join(ROOT, 'glossary.json')

# 剧本包解包后的 Scripts 目录（extract 用）
SCRIPTS_DIR = CFG.get('scripts_dir') or os.path.join(WORK, 'extracted', CFG['script_vndat'].replace('.vndat', ''), 'Scripts')

# 从 game_root 自动定位 Data 目录（游戏子目录名含特殊字符，用前缀匹配）
def find_game_subdir():
    gr = CFG['game_root']
    for d in os.listdir(gr):
        if d.startswith(CFG.get('game_subdir_prefix', 'Oscillatus')) and os.path.isdir(os.path.join(gr, d)):
            return os.path.join(gr, d)
    raise SystemExit(f'在 {gr} 未找到游戏子目录')

GAME_DIR = find_game_subdir()
DATA_DIR = os.path.join(GAME_DIR, 'Data')

SKIP_FILES = set(CFG.get('skip_files', ['test.txt']))


def unruby(t):
    """去掉 [表面]<读音> 注音，保留表面文字"""
    return re.sub(r'\[([^\]\n]*)\]<([^>\n]*)>', r'\1', t)


def page_src(page, entries):
    """拼接一页所有显示行的原文"""
    parts = []
    for l in page['lines']:
        for i in l['idx']:
            parts.append(unruby(entries[i]['text']))
    return ''.join(parts).strip()


def load_zh():
    """读取 zh.jsonl + zh_manual.json + fixes/*.json，返回 (译文映射, 修正映射)"""
    zh = {}
    man = os.path.join(ROOT, 'zh_manual.json')
    if os.path.exists(man):
        zh.update(json.load(open(man, encoding='utf-8')))
    zl = os.path.join(WORK, 'zh.jsonl')
    if os.path.exists(zl):
        for line in open(zl, encoding='utf-8'):
            try:
                j = json.loads(line)
            except Exception:
                continue
            if j.get('zh'):
                zh.setdefault(j['src'], j['zh'])
    fix = {}
    fdir = os.path.join(WORK, 'fixes')
    if os.path.isdir(fdir):
        for f in sorted(os.listdir(fdir)):
            if f.endswith('.json'):
                try:
                    fix.update(json.load(open(os.path.join(fdir, f), encoding='utf-8')))
                except Exception as ex:
                    print('FIX 读取失败', f, ex)
    return zh, fix


def ensure_dir(p):
    os.makedirs(p, exist_ok=True)

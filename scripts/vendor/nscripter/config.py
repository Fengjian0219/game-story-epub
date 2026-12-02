# -*- coding: utf-8 -*-
"""Shared config loader for all nscripter-cn-patch scripts."""
import argparse
import json
import os

DEFAULT_TOOLS = os.environ.get("NS_TOOLS_DIR", "")


def load_config(path=None):
    p = path or os.environ.get("NS_PATCH_CONFIG") or os.path.join(os.getcwd(), "nsconfig.json")
    cfg = {}
    if os.path.isfile(p):
        with open(p, encoding="utf-8-sig") as f:
            cfg = json.load(f)
    game = cfg.get("game_root") or os.getcwd()
    work = cfg.get("work_dir") or os.path.join(game, "work")
    return {
        "config_path": p,
        "game": os.path.abspath(game),
        "work": os.path.abspath(work),
        "tools": cfg.get("tools_dir") or DEFAULT_TOOLS,
        "api_url": cfg.get("api_url") or "https://index-translate.bilibili.com/v1/chat/completions",
        "api_model": cfg.get("api_model") or "Index-Translate-2B",
        "api_auth": cfg.get("api_auth") or "Bearer bili",
        "api_interval": float(cfg.get("api_interval", 2.0)),
        "api_segment": int(cfg.get("api_segment", 6)),
        "window_width": float(cfg.get("window_width", 30)),
        "female_only": bool(cfg.get("female_only", True)),
        "exe_name": cfg.get("exe_name") or "NS 296 1.04.GBK.exe",
    }


def add_args(parser):
    parser.add_argument("--config", default=None, help="nsconfig.json path")
    parser.add_argument("--game", default=None, help="game root (overrides config)")
    parser.add_argument("--work", default=None, help="work dir (overrides config)")
    parser.add_argument("--tools", default=None, help="NSDEC/tools dir (overrides config)")
    return parser


def paths_from_args(args):
    c = load_config(getattr(args, "config", None))
    for k in ("game", "work", "tools"):
        v = getattr(args, k, None)
        if v:
            c[k] = os.path.abspath(v)
    os.makedirs(c["work"], exist_ok=True)
    return c


def jp_path(c, *parts):
    return os.path.join(c["game"], *parts)


def w_path(c, *parts):
    return os.path.join(c["work"], *parts)

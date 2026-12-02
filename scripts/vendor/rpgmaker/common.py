#!/usr/bin/env python3
"""Shared helpers for all rpgmaker-zh-patch scripts.

All scripts assume this layout (BASE = parent of the scripts/ directory):

    <project_root>/
        config.json            <- game-specific paths/options (copy from config.example.json)
        original/www/          <- clean baseline www/ (data/, fonts/, ...)
        original/full_extract/ <- complete EnigmaVB extraction (optional)
        translation/catalog.json
        translation/glossary.json
        translation/translated.json
        translation/translated_refined.json
        translation/review/
        output/www/
        output/patch/          <- standalone patch staging
        output/zh_patch.zip
"""
import os, sys, json, time, re

SCRIPTS_DIR = os.path.dirname(os.path.abspath(__file__))
BASE = os.path.dirname(SCRIPTS_DIR)
# Accept config.json either at project root or next to the scripts (bundled example
# lives in scripts/, so copying it there is the documented default).
CONFIG_PATH = (os.path.join(SCRIPTS_DIR, "config.json")
               if os.path.exists(os.path.join(SCRIPTS_DIR, "config.json"))
               else os.path.join(BASE, "config.json"))

DEFAULTS = {
    "game_exe": "",
    "unpacker_exe": "",
    "source_www": "",
    "game_title_orig": "",
    "game_title_zh": "中文版",
    "font_source": "C:/Windows/Fonts/simhei.ttf",
    "font_target": "",            # game font filename; empty = auto-detect from gamefont.css
    "api_url": "https://index-translate.bilibili.com/v1/chat/completions",
    "api_auth": "Bearer index",
    "api_model": "Index-Translate-2B",
    "api_models_available": ["Index-Translate-2B", "Index-Translate-9B", "Index-Translate-35B-A3B"],
    "ua": ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
           "(KHTML, like Gecko) Chrome/120.0 Safari/537.36"),
    "batch_size": 45,
    "smoke_seconds": 9,
}


def load_config():
    cfg = dict(DEFAULTS)
    if os.path.exists(CONFIG_PATH):
        with open(CONFIG_PATH, encoding="utf-8") as f:
            cfg.update(json.load(f))
    return cfg


def p(*parts):
    """Path inside project root."""
    return os.path.join(BASE, *parts)


# ---- canonical paths ----
def data_dir(cfg):
    return cfg.get("source_www") or p("original", "www")


def log(msg, path=None):
    line = time.strftime("[%H:%M:%S] ") + str(msg)
    print(line, flush=True)
    if path:
        with open(path, "a", encoding="utf-8") as f:
            f.write(line + "\n")


def has_jp(text):
    """Contains Japanese kana/kanji/fullwidth punctuation."""
    if not isinstance(text, str):
        return False
    return bool(re.search(r'[\u3040-\u30ff\u4e00-\u9faf\uff01-\uff60]', text))


def has_kana(text):
    return bool(re.search(r'[\u3040-\u30ff]', text or ""))


def protect(s):
    return s.replace("\n", "<NL>")


def restore(s):
    return s.replace("<NL>", "\n")


def load_json(path, default=None, sig=False):
    if not os.path.exists(path):
        return default
    enc = "utf-8-sig" if sig else "utf-8"
    with open(path, encoding=enc) as f:
        return json.load(f)


def dump_json(obj, path, indent=0):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8") as f:
        json.dump(obj, f, ensure_ascii=False, indent=indent)

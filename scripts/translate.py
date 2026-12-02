#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""OpenAI 兼容接口翻译模板：把 story.json 的日文按术语表合批翻译。

不绑定任何服务商。密钥、端点、模型一律从环境变量读取：

    export OPENAI_BASE_URL="https://<your-endpoint>/v1"
    export OPENAI_API_KEY="<your-api-key>"
    export OPENAI_MODEL="<model-name>"
    python translate.py <工作目录> [--workers 2] [--batch-chars 1200]

输入：
    <工作目录>/story.json       {"chapters":[{"title":..., "blocks":[{"ja":...}, ...]}]}
    <工作目录>/glossary.json    {"日文原词": "中文", ...}
输出：
    <工作目录>/tmap.jsonl       原文→译文缓存，中断可续
    <工作目录>/story_zh.json    回填译文的文稿
"""
import io
import json
import os
import re
import ssl
import sys
import threading
import time
import urllib.error
import urllib.request
from concurrent.futures import ThreadPoolExecutor

BASE = os.environ.get('OPENAI_BASE_URL', 'https://api.openai.com/v1').rstrip('/')
KEY = os.environ.get('OPENAI_API_KEY', '')
MODEL = os.environ.get('OPENAI_MODEL', 'gpt-4o-mini')
KANA = re.compile(r'[\u3040-\u30ff]')
NUM = re.compile(r'\[\[(\d+)\]\]')

SYS_PROMPT = ('你是资深的日文→简体中文游戏本地化译者。用户会给出编号台词，'
              '逐条翻译，输出必须保持 "[[序号]] 译文" 的格式，序号与条数完全一致。'
              '要求：人称指代准确；人名严格按术语表；保留原语气（粗鲁/敬语/自语）；'
              '不要合并条目、不要解释、不要省略、不要添加原文没有的内容；'
              '原文中的换行保留为换行；只输出译文，禁止输出原文→译文对照、禁止带箭头。')

_ctx = ssl.create_default_context()
opener = urllib.request.build_opener(urllib.request.HTTPSHandler(context=_ctx))
lock = threading.Lock()


def call(payload, timeout=180):
    if not KEY:
        raise SystemExit('请设置 OPENAI_API_KEY（见 .env.example）')
    hdr = {'Content-Type': 'application/json',
           'Authorization': 'Bearer ' + KEY,
           'User-Agent': 'game-story-epub/1.0'}
    body = dict(payload, model=MODEL, temperature=0)
    req = urllib.request.Request(BASE + '/chat/completions',
                                 data=json.dumps(body).encode('utf-8'), headers=hdr)
    with opener.open(req, timeout=timeout) as r:
        d = json.loads(r.read().decode('utf-8'))
    txt = d['choices'][0]['message'].get('content') or ''
    if '</think>' in txt:
        txt = txt.split('</think>')[-1]
    return txt


def load_json(p, default):
    if not os.path.isfile(p):
        return default
    return json.load(io.open(p, encoding='utf-8'))


def main():
    work = sys.argv[1] if len(sys.argv) > 1 else None
    if not work:
        raise SystemExit('用法: python translate.py <工作目录>')

    def arg(name, default):
        return default
    workers = 2
    batch_chars = 1200

    story = load_json(work + '/story.json', {'chapters': []})
    glossary = load_json(work + '/glossary.json', {})
    terms = '；'.join('%s=%s' % (k, v) for k, v in glossary.items() if v and k != v)

    units = []
    for ci, ch in enumerate(story['chapters']):
        for bi, b in enumerate(ch.get('blocks', [])):
            ja = b.get('ja', '')
            if ja.strip():
                units.append((ci, bi, ja))

    tmap = {}
    tpath = work + '/tmap.jsonl'
    if os.path.isfile(tpath):
        for line in io.open(tpath, encoding='utf-8'):
            try:
                o = json.loads(line)
                tmap[o['src']] = o['dst']
            except Exception:
                pass

    todo = [u for u in units if u[2] not in tmap]
    print('units=%d cached=%d todo=%d model=%s' % (len(units), len(tmap), len(todo), MODEL))

    batches = []
    buf, size = [], 0
    for ci, bi, ja in todo:
        if buf and size + len(ja) > batch_chars:
            batches.append(buf); buf, size = [], 0
        buf.append((ci, bi, ja)); size += len(ja)
    if buf:
        batches.append(buf)

    def run(batch):
        ids = [i + 1 for i in range(len(batch))]
        src = '\n'.join('[[%d]] %s' % (i + 1, ja) for i, (_, _, ja) in enumerate(batch))
        sysmsg = SYS_PROMPT + ('\n术语表：' + terms if terms else '')
        msg = [{'role': 'system', 'content': sysmsg}, {'role': 'user', 'content': src}]
        for attempt in range(2):
            try:
                out = call({'messages': msg})
                got = {}
                for m in NUM.finditer(out):
                    n = int(m.group(1))
                    tail = out[m.end():]
                    nxt = NUM.search(tail)
                    got[n] = (tail[:nxt.start()] if nxt else tail).strip()
                if set(got) == set(ids):
                    return [(batch[n - 1][2], got[n]) for n in ids]
            except Exception as e:
                print('batch error:', str(e)[:120])
            time.sleep(1 + attempt)
        raise RuntimeError('批次失败，请检查接口配置')

    results = []
    with ThreadPoolExecutor(max_workers=workers) as ex:
        for r in ex.map(run, batches):
            results.extend(r)

    for src, dst in results:
        tmap[src] = dst
    with io.open(tpath, 'w', encoding='utf-8') as f:
        for src, dst in tmap.items():
            f.write(json.dumps({'src': src, 'dst': dst}, ensure_ascii=False) + '\n')

    for ci, bi, ja in units:
        story['chapters'][ci]['blocks'][bi]['zh'] = tmap[ja]
    with io.open(work + '/story_zh.json', 'w', encoding='utf-8') as f:
        json.dump(story, f, ensure_ascii=False, indent=1)
    print('done: %d blocks written' % len(units))


if __name__ == '__main__':
    main()

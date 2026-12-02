# -*- coding: utf-8 -*-
"""把 story.json 里的日文按术语表批量翻译（B站 Index-Translate 公益接口）。

用法:
  python translate.py <工作目录> [--model Index-Translate-2B] [--workers 2]
                                  [--batch-chars 1200] [--limit N] [--verify]

产物:
  tmap.jsonl    缓存（src->dst），中断可续
  story_zh.json 回填译文的文稿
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

API = 'https://index-translate.bilibili.com/v1/chat/completions'
KEY = ''
KANA = re.compile(r'[ぁ-んァ-ヶ]')
NUM = re.compile(r'\[\[(\d+)\]\]')

# 直连并锁定 TLS1.2：走系统代理会被网关 502，TLS1.3 在本机链路上会被中间设备打断
# （schannel SEC_E_MESSAGE_ALTERED / bad record mac），锁 1.2 后稳定。
_ctx = ssl.create_default_context()
_ctx.maximum_version = ssl.TLSVersion.TLSv1_2
opener = urllib.request.build_opener(urllib.request.ProxyHandler({}),
                                     urllib.request.HTTPSHandler(context=_ctx))


SYS_PROMPT = ('你是资深的日文→简体中文游戏本地化译者。用户会给出编号台词，'
              '逐条翻译，输出必须保持 "[[序号]] 译文" 的格式，序号与条数完全一致。'
              '要求：人称指代准确；人名严格按术语表；保留原语气（粗鲁/敬语/自语）；'
              '不要合并条目、不要解释、不要省略、不要添加原文没有的内容；'
              '原文中的换行保留为换行。')

lock = threading.Lock()


def call(payload, timeout=180):
    hdr = {'Content-Type': 'application/json',
           'User-Agent': 'Index-Translate-Client/1.0'}
    if KEY:
        hdr['Authorization'] = 'Bearer ' + KEY
    req = urllib.request.Request(API, data=json.dumps(payload).encode('utf-8'), headers=hdr)
    with opener.open(req, timeout=timeout) as r:
        d = json.loads(r.read().decode('utf-8'))
    txt = d['choices'][0]['message'].get('content') or ''
    if not txt and d['choices'][0]['message'].get('reasoning_content'):
        txt = d['choices'][0]['message']['reasoning_content']
    if '</think>' in txt:
        txt = txt.split('</think>')[-1]
    return txt


def translate_batch(items, terms, model, retry=5):
    """items: [(idx, src)] -> {idx: dst}"""
    body = '\n'.join('[[%d]] %s' % (i, s.replace('\n', '\\n')) for i, s in items)
    gl = '；'.join('%s=%s' % (k, v) for k, v in terms.items())
    user = ('【术语表】%s\n\n【台词】\n%s' % (gl, body)) if gl else ('【台词】\n%s' % body)
    payload = {
        'model': model,
        'messages': [{'role': 'system', 'content': SYS_PROMPT},
                     {'role': 'user', 'content': user}],
        'temperature': 0,
        'chat_template_kwargs': {'enable_thinking': False},
        'stream': False,
        'max_tokens': 4096,
    }
    for a in range(retry):
        try:
            txt = call(payload)
            got = {}
            parts = NUM.split(txt)
            for i in range(1, len(parts) - 1, 2):
                idx = int(parts[i])
                val = parts[i + 1].strip()
                val = val.replace('\\n', '\n')
                got[idx] = val
            if len(got) < max(1, int(len(items) * 0.8)):
                # Sakura 等会吃掉 [[ ]]，但保留行首数字：按「数字 + 空格」重新对齐
                g2 = {}
                for l in txt.split('\n'):
                    m2 = re.match(r'^\s*(\d{1,4})\s*[.、:：]\s*(.+)$', l) or \
                         re.match(r'^\s*(\d{1,4})\s+(.+)$', l)
                    if not m2:
                        continue
                    k = int(m2.group(1))
                    if 1 <= k <= len(items) and k not in g2:
                        g2[k] = m2.group(2).strip()
                if len(g2) >= max(1, int(len(items) * 0.8)):
                    got = g2
                else:
                    ls = [l.strip() for l in txt.split('\n') if l.strip()]
                    if len(ls) == len(items):
                        got = {items[i][0]: re.sub(r'^\[?\[?\s*\d+\s*\]?\]?[.、:：]?\s*', '', l)
                               for i, l in enumerate(ls)}
            if len(got) >= max(1, int(len(items) * 0.8)):
                return got
            raise ValueError('解析到的条目过少 %d/%d' % (len(got), len(items)))
        except Exception as e:
            if a == retry - 1:
                print('  批次失败: %s' % e)
                return {}
            time.sleep(3 * (a + 1))
    return {}


def collect(story):
    """收集所有待译文本，返回 [(路径, 原文)]"""
    out = []
    for ci, ch in enumerate(story['chapters']):
        out.append((('chapter', ci, None), ch['name']))
        for si, sec in enumerate(ch['sections']):
            out.append((('mapname', ci, si), sec['mapname']))
            for bi, b in enumerate(sec['blocks']):
                if b['t'] in ('say', 'choice', 'mark', 'cond', 'item', 'branch', 'ev'):
                    out.append((('block', ci, si, bi), b['x']))
                elif b['t'] == 'ev':
                    out.append((('ev', ci, si, bi), b['x']))
    return out


def main():
    if len(sys.argv) < 2:
        print(__doc__)
        raise SystemExit(1)
    work = sys.argv[1]
    arg = lambda k, d: sys.argv[sys.argv.index(k) + 1] if k in sys.argv else d
    model = arg('--model', 'Index-Translate-2B')
    workers = int(arg('--workers', 2))
    bchars = int(arg('--batch-chars', 1200))
    limit = int(arg('--limit', 0))
    proxy = arg('--proxy', '')
    global API, KEY
    if '--api' in sys.argv:
        API = arg('--api', API)
    if '--key' in sys.argv:
        KEY = arg('--key', '')
    if proxy:
        # 走本地代理（v2rayN 等）换出口 IP，可绕开公益节点对单一来源的限流
        global opener
        opener = urllib.request.build_opener(
            urllib.request.ProxyHandler({'http': proxy, 'https': proxy}),
            urllib.request.HTTPSHandler(context=_ctx))
        print('代理 %s' % proxy)

    story = json.load(io.open(os.path.join(work, 'story.json'), encoding='utf-8'))
    gpath = os.path.join(work, 'glossary.json')
    glossary = json.load(io.open(gpath, encoding='utf-8')) if os.path.exists(gpath) else {}
    terms = {k: v for k, v in glossary.items() if isinstance(v, str) and v}

    todo = [(p, s) for p, s in collect(story) if KANA.search(s)]
    cache = {}
    cpath = os.path.join(work, 'tmap.jsonl')
    if os.path.exists(cpath):
        for l in io.open(cpath, encoding='utf-8'):
            try:
                r = json.loads(l)
                cache[r['src']] = r['dst']
            except Exception:
                pass
    uniq = []
    for _, s in todo:
        if s not in cache and s not in uniq:
            uniq.append(s)
    print('待译 %d 条（未缓存 %d）' % (len(todo), len(uniq)))
    if limit:
        uniq = uniq[:limit]

    # 组批：按字数
    batches, cur, size = [], [], 0
    for i, s in enumerate(uniq, 1):
        ln = len(s) + 8
        if cur and size + ln > bchars:
            batches.append(cur)
            cur, size = [], 0
        cur.append((i, s))
        size += ln
    if cur:
        batches.append(cur)
    print('分 %d 批，并发 %d' % (len(batches), workers))

    f = io.open(cpath, 'a', encoding='utf-8')
    done = [0]
    t0 = time.time()

    def run(b):
        got = translate_batch(b, terms, model)
        with lock:
            for idx, src in b:
                if idx in got and got[idx]:
                    cache[src] = got[idx]
                    f.write(json.dumps({'src': src, 'dst': got[idx]}, ensure_ascii=False) + '\n')
            f.flush()
            done[0] += 1
            if done[0] % 5 == 0 or done[0] == len(batches):
                print('  %d/%d 批  %d 条  %.1f 分钟'
                      % (done[0], len(batches), len(cache), (time.time() - t0) / 60))

    with ThreadPoolExecutor(max_workers=workers) as ex:
        for _ in ex.map(run, batches):
            pass
    f.close()

    # 回填
    miss = 0
    for p, s in todo:
        if s not in cache:
            miss += 1
    for ci, ch in enumerate(story['chapters']):
        ch['name_zh'] = cache.get(ch['name'], ch['name'])
        for si, sec in enumerate(ch['sections']):
            sec['mapname_zh'] = cache.get(sec['mapname'], sec['mapname'])
            for b in sec['blocks']:
                if b['t'] == 'name':
                    b['zh'] = terms.get(b['x'], b['x'])
                else:
                    b['zh'] = cache.get(b['x'], '')
    json.dump(story, io.open(os.path.join(work, 'story_zh.json'), 'w', encoding='utf-8'),
              ensure_ascii=False, indent=1)
    print('完成，缓存 %d 条，未译 %d 条' % (len(cache), miss))

    if '--verify' in sys.argv:
        rows = []
        for p, s in todo:
            d = cache.get(s, '')
            if not d:
                rows.append(('未译', s))
            elif KANA.search(d) and len(KANA.findall(d)) >= 2 and not re.search(r'[（(][ぁ-んァ-ヶ]', s):
                rows.append(('假名残留', s + ' => ' + d))
        for k, v in terms.items():
            bad = [s for _, s in todo if k in s and k not in cache.get(s, '')]
            if bad:
                rows.append(('术语未套用:' + k, bad[0]))
        print('校验问题 %d 条' % len(rows))
        for t, v in rows[:40]:
            print('  [%s] %s' % (t, v[:90]))


if __name__ == '__main__':
    main()

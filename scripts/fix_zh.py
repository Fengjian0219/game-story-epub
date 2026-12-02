# -*- coding: utf-8 -*-
import os
"""逐条重翻译文异常项（未译/错位/过短），写回 story_zh.json 与 tmap.jsonl。

用法: python fix_zh.py <工作目录> [--dry]
"""
import io
import json
import re
import ssl
import sys
import time
import urllib.request

API = 'https://index-translate.bilibili.com/v1/chat/completions'
MODEL = 'Index-Translate-35B-A3B'
PROXY = os.environ.get('TRANSLATE_PROXY', '')
KANA = re.compile(r'[ぁ-んァ-ヶ]')
SYS = ('你是日文→简体中文的视觉小说本地化译者。用户给出编号台词，逐条翻译，'
       '输出格式必须是「[[序号]] 译文」，条数与序号完全一致；'
       '严格对应原文语义与人称，保留原语气，不合并、不省略、不添加解释。')

work = sys.argv[1]
dry = '--dry' in sys.argv

story = json.load(io.open(work + '/story_zh.json', encoding='utf-8'))
gl = json.load(io.open(work + '/glossary.json', encoding='utf-8'))
terms = '；'.join('%s=%s' % (k, v) for k, v in gl.items() if v and k != v)

bad = []
for ch in story['chapters']:
    for sec in ch['sections']:
        for b in sec['blocks']:
            if b['t'] not in ('say', 'choice'):
                continue
            ja = b['x']
            zh = (b.get('zh') or '').strip()
            if not KANA.search(ja):
                continue
            if re.match(r'^[\u4e00-\u9fff々]{2,6}[\s\u3000]+[ぁ-んァ-ヶー\s\u3000]+$', ja):
                continue      # 人名 + 读音，不是台词
            if re.match(r'^[…・。、ー\s（）()「」]+$', ja):
                continue
            badhit = (not zh) or KANA.search(zh) or zh == ja or \
                (len(ja) >= 12 and len(zh) <= len(ja) * 0.3)
            # 人名行被塞了整句台词
            if len(ja) <= 8 and not re.search(r'[。！？…、，]', ja) and len(zh) >= 15:
                badhit = True
            # 原文没有引号，译文却是半截引号开头（错位）
            if zh.startswith(('“', '「')) and not ja.startswith(('「', '"', '『')) \
                    and zh.count('”') == 0 and zh.count('」') == 0:
                badhit = True
            if badhit:
                bad.append(b)

print('待修 %d 条' % len(bad))
if dry:
    for b in bad[:15]:
        print('  ', b['x'][:40], '=>', (b.get('zh') or '')[:26])
    raise SystemExit

ctx = ssl.create_default_context()
ctx.maximum_version = ssl.TLSVersion.TLSv1_2
op = urllib.request.build_opener(urllib.request.ProxyHandler({'http': PROXY, 'https': PROXY}),
                                 urllib.request.HTTPSHandler(context=ctx))

fixed = 0
for i in range(0, len(bad), 10):
    batch = bad[i:i + 10]
    body = '\n'.join('[[%d]] %s' % (k + 1, b['x']) for k, b in enumerate(batch))
    payload = {'model': MODEL,
               'messages': [{'role': 'system', 'content': SYS},
                            {'role': 'user', 'content': '【术语表】%s\n\n【台词】\n%s' % (terms, body)}],
               'temperature': 0, 'chat_template_kwargs': {'enable_thinking': False},
               'stream': False, 'max_tokens': 2048}
    got = {}
    for attempt in range(3):
        try:
            req = urllib.request.Request(API, data=json.dumps(payload).encode('utf-8'),
                                         headers={'Content-Type': 'application/json',
                                                  'User-Agent': 'Index-Translate-Client/1.0'})
            d = json.loads(op.open(req, timeout=180).read().decode('utf-8'))
            txt = d['choices'][0]['message'].get('content') or ''
            for m in re.finditer(r'\[\[(\d+)\]\]\s*(.+)', txt):
                got[int(m.group(1))] = m.group(2).strip()
            if len(got) >= len(batch) * 0.8:
                break
        except Exception as e:
            print('  重试', repr(e)[:60])
            time.sleep(3)
    for k, b in enumerate(batch):
        v = got.get(k + 1)
        if not v or KANA.search(v):
            continue
        b['zh'] = v
        fixed += 1
    time.sleep(1.2)

json.dump(story, io.open(work + '/story_zh.json', 'w', encoding='utf-8'),
          ensure_ascii=False, indent=1)
print('修复 %d / %d' % (fixed, len(bad)))

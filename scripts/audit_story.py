# -*- coding: utf-8 -*-
"""交付前审计：顺序还原是否完整、章节是否干净。

用法:
    python audit_story.py <story_zh.json> [--lines <lines.jsonl>]

检查项（任一不过 → 退出码 1）：
  1. 章节名重复 / 空章（同一篇名出现两次，说明该合并）
  2. 有台词的地图没进文档（拿 lines.jsonl 反查；隐藏房间最容易整张漏收）
  3. 缺译（say/choice 无 zh）与译文残留假名、残留控制码
  4. 同一地图多次出现时缺「（续）」后缀（读者会以为重复）
  5. 章句数分布（打印出来看有没有某章被抽空或异常膨胀）
  6. 空节（有 section 但一句台词都没有）
"""
import io
import json
import re
import sys
from collections import Counter

KANA = re.compile(r'[ぁ-んァ-ヶ]')
CTRL = re.compile(r'\\[a-zA-Z]+\[[^\]]*\]|\\[a-zA-Z]')


def load(path):
    return json.load(io.open(path, encoding='utf-8'))


def main():
    args = [a for a in sys.argv[1:]]
    if not args:
        print(__doc__)
        return 2
    story = load(args[0])
    lines_p = None
    if '--lines' in args:
        lines_p = args[args.index('--lines') + 1]

    problems = []
    chs = story.get('chapters') or []

    # 1 章节名
    names = [c.get('name') or '' for c in chs]
    for nm, n in Counter(names).items():
        if n > 1:
            problems.append('章名重复 %d 次：%s（同一篇要合并成一章）' % (n, nm))
    for c in chs:
        if not (c.get('sections') or []):
            problems.append('空章：%s' % (c.get('name') or '?'))

    # 汇总
    seen_maps = Counter()
    secs = []
    for c in chs:
        for s in c.get('sections') or []:
            secs.append((c.get('name') or '', s))
            seen_maps[s.get('map')] += 1

    # 2 有台词地图是否全覆盖
    if lines_p:
        rows = [json.loads(l) for l in io.open(lines_p, encoding='utf-8')]
        talk = Counter()
        for r in rows:
            if r.get('code') in (401, 405) and (r.get('text') or '').strip():
                talk[r['map']] += 1
        missing = sorted(m for m in talk if m not in seen_maps)
        for m in missing:
            problems.append('整张地图漏收：地图 %s（%d 句台词）' % (m, talk[m]))

    # 3 缺译 / 残留
    miss = []
    kana = []
    ctrl = []
    empty = []
    for ch, s in secs:
        says = 0
        items = 0
        for b in s.get('blocks') or []:
            if b.get('t') == 'item':
                items += 1
            t = b.get('t')
            if t not in ('say', 'choice', 'ev', 'mark'):
                continue
            if t == 'say':
                says += 1
            # 译文可能直接写在 x 里（选项块），只有 x 还是日文才算缺译
            if t in ('say', 'choice') and not (b.get('zh') or '').strip() \
                    and KANA.search(b.get('x') or ''):
                miss.append('%s / 地图%s / %s' % (ch, s.get('map'), (b.get('x') or '')[:24]))
            for k in ('zh',):
                v = b.get(k) or ''
                if KANA.search(v):
                    kana.append('%s / 地图%s / %s' % (ch, s.get('map'), v[:24]))
            for k in ('x', 'zh'):
                v = b.get(k) or ''
                if CTRL.search(v):
                    ctrl.append('%s / 地图%s / %s' % (ch, s.get('map'), v[:24]))
        if says == 0 and items == 0:
            empty.append('%s / 地图%s %s' % (ch, s.get('map'), s.get('mapname_zh') or s.get('mapname') or ''))

    if miss:
        problems.append('缺译 %d 条，例：\n    ' % len(miss) + '\n    '.join(miss[:8]))
    if kana:
        problems.append('残留假名 %d 条，例：\n    ' % len(kana) + '\n    '.join(kana[:8]))
    if ctrl:
        problems.append('残留控制码 %d 条，例：\n    ' % len(ctrl) + '\n    '.join(ctrl[:8]))
    if empty:
        problems.append('空节 %d 个，例：\n    ' % len(empty) + '\n    '.join(empty[:8]))

    # 4 同名地图的（续）后缀
    for m, n in seen_maps.items():
        if n < 2:
            continue
        zhs = [(s.get('mapname_zh') or s.get('mapname') or s.get('mapname_ja'))
               for ch, s in secs if s.get('map') == m]
        if len(set(zhs)) < n:
            problems.append('地图 %s 出现 %d 次但节名未加（续）：%s' % (m, n, zhs))

    # 5 分布
    print('=== 章句数分布 ===')
    total = 0
    for c in chs:
        n = sum(1 for s in c.get('sections') or []
                for b in s.get('blocks') or [] if b.get('t') == 'say')
        total += n
        print('  %-34s %3d 节 %6d 句' % ((c.get('name') or '?')[:34], len(c.get('sections') or []), n))
    print('  合计 %d 章 %d 节 %d 句' % (len(chs), len(secs), total))

    if problems:
        print('\n=== 待处理 %d 项 ===' % len(problems))
        for p in problems:
            print('  * ' + p)
        return 1
    print('\n通过：无漏收、无缺译、无残留、节名唯一。')
    return 0


if __name__ == '__main__':
    sys.exit(main())

# -*- coding: utf-8 -*-
"""解析 RPG Maker MV/MZ 的 data/*.json，导出与 rmdata.py 相同结构的 lines/edges/meta。

用法:
  python mvdata.py <游戏目录> <工作目录>
  游戏目录可以是含 www/ 的根目录，也可以直接给 www/ 或 data/。

产物（与 rmdata.py 一致，可直接接 order.py）:
  lines.jsonl / edges.json / meta.json
"""
import glob
import io
import json
import os
import sys


def find_data(game):
    for rel in ('www/data', 'data', ''):
        d = os.path.join(game, rel) if rel else game
        if os.path.isdir(d) and glob.glob(os.path.join(d, 'Map[0-9]*.json')):
            return d
    # 深一层找
    for p in glob.glob(os.path.join(game, '**', 'data', 'Map[0-9]*.json'), recursive=True):
        return os.path.dirname(p)
    raise SystemExit('找不到 MV/MZ 的 data/Map*.json: %s' % game)


def load(p):
    with io.open(p, encoding='utf-8-sig') as f:
        return json.load(f)


def main():
    if len(sys.argv) < 3:
        print(__doc__)
        raise SystemExit(1)
    game, work = sys.argv[1], sys.argv[2]
    data = find_data(game)
    os.makedirs(work, exist_ok=True)

    meta = {'start_map': 1, 'maps': {}, 'common_events': 0, 'infos': {}, 'engine': 'MV/MZ'}
    sp = os.path.join(data, 'System.json')
    if os.path.exists(sp):
        meta['start_map'] = load(sp).get('startMapId') or 1

    infos = {}
    ip = os.path.join(data, 'MapInfos.json')
    if os.path.exists(ip):
        for info in load(ip) or []:
            if not info:
                continue
            infos[int(info['id'])] = {'name': info.get('name') or '',
                                      'parent': info.get('parentId') or 0}
    meta['infos'] = {str(k): v for k, v in infos.items()}

    common = {}
    cp = os.path.join(data, 'CommonEvents.json')
    if os.path.exists(cp):
        for ce in load(cp) or []:
            if ce:
                common[ce.get('id')] = ce.get('list') or []
    meta['common_events'] = len(common)

    lines, edges = [], []

    def walk(cmds, ctx, depth=0):
        if depth > 4:
            return
        for idx, c in enumerate(cmds or []):
            code = c.get('code')
            ps = c.get('parameters') or []
            if code == 401 or code == 405:
                lines.append(dict(ctx, code=code, seq=idx,
                                  text=str(ps[0]) if ps else ''))
            elif code == 102:
                opts = [str(o) for o in (ps[0] if ps else []) if str(o).strip()]
                if opts:
                    lines.append(dict(ctx, code=102, seq=idx, opts=opts))
            elif code == 108:
                t = str(ps[0]) if ps else ''
                if t.strip():
                    lines.append(dict(ctx, code=108, seq=idx, text=t))
            elif code == 117:
                cid = ps[0] if ps else None
                if cid in common:
                    walk(common[cid], dict(ctx, ce=cid, code_=117), depth + 1)
            elif code == 201:
                if len(ps) >= 2:
                    edges.append(dict(map=ctx['map'], eid=ctx['eid'], ename=ctx['ename'],
                                      page=ctx['page'], seq=idx, dest=ps[1],
                                      x=ps[2] if len(ps) > 2 else None,
                                      y=ps[3] if len(ps) > 3 else None))

    for path in sorted(glob.glob(os.path.join(data, 'Map[0-9]*.json'))):
        base = os.path.basename(path)
        try:
            mid = int(base[3:-5])
        except ValueError:
            continue
        m = load(path)
        name = m.get('displayName') or infos.get(mid, {}).get('name', '')
        meta['maps'][str(mid)] = name
        for ev in m.get('events') or []:
            if not ev:
                continue
            ename = ev.get('name') or ''
            for pi, page in enumerate(ev.get('pages') or []):
                cond = page.get('conditions') or {}
                ctx = dict(map=mid, mname=name, eid=ev.get('id'), ename=ename, page=pi,
                           trig=page.get('trigger', 0),
                           sw=cond.get('switch1Id') if cond.get('switch1Valid') else 0,
                           var=cond.get('variableId') if cond.get('variableValid') else 0,
                           varv=cond.get('variableValue') if cond.get('variableValid') else 0)
                walk(page.get('list') or [], ctx)

    with io.open(os.path.join(work, 'lines.jsonl'), 'w', encoding='utf-8') as f:
        for x in lines:
            f.write(json.dumps(x, ensure_ascii=False) + '\n')
    json.dump(edges, io.open(os.path.join(work, 'edges.json'), 'w', encoding='utf-8'),
              ensure_ascii=False)
    json.dump(meta, io.open(os.path.join(work, 'meta.json'), 'w', encoding='utf-8'),
              ensure_ascii=False, indent=1)
    print('lines %d, edges %d, maps %d, start_map %s'
          % (len(lines), len(edges), len(meta['maps']), meta['start_map']))


if __name__ == '__main__':
    main()

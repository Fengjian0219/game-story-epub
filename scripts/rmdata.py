# -*- coding: utf-8 -*-
"""解析 RPG Maker XP/VX/VX Ace 的 Data/*.rvdata2，导出全部文本与地图跳转关系。

依赖内置的 rubymarshal（scripts/vendor），不需要 Ruby 解释器。

用法:
  python rmdata.py <游戏目录> <工作目录>
产物:
  <工作目录>/lines.jsonl   逐条文本（含地图/事件/页/命令序号）
  <工作目录>/edges.json    场所移动跳转（地图 -> 目标地图）
  <工作目录>/meta.json     起始地图、地图名、公共事件数
"""
import glob
import io
import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, 'vendor'))
from rubymarshal.reader import Reader  # noqa: E402


def load(path):
    raw = open(path, 'rb').read()
    f = io.BytesIO(raw)
    head = f.read(2)
    if head[:1] == b'\x04':
        pass  # 标准 marshal 头 04 08
    else:
        f.seek(0)
    return Reader(f).read()


def A(o, k, d=None):
    try:
        return o.attributes.get(k, d)
    except AttributeError:
        return d


def S(v):
    if v is None:
        return ''
    if isinstance(v, str):
        return v
    if hasattr(v, 'text'):
        t = v.text
        return t.decode('utf-8', 'replace') if isinstance(t, bytes) else str(t)
    if isinstance(v, bytes):
        return v.decode('utf-8', 'replace')
    return str(v)


def main():
    if len(sys.argv) < 3:
        print(__doc__)
        raise SystemExit(1)
    game, work = sys.argv[1], sys.argv[2]
    data = os.path.join(game, 'Data')
    if not os.path.isdir(data):
        raise SystemExit('找不到 Data 目录: %s（先解包 Game.rgss3a）' % data)
    os.makedirs(work, exist_ok=True)

    meta = {'start_map': 1, 'maps': {}, 'common_events': 0}
    sp = os.path.join(data, 'System.rvdata2')
    if os.path.exists(sp):
        sysd = load(sp)
        meta['start_map'] = A(sysd, '@start_map_id', 1) or 1

    # 地图名前缀（MapInfos 提供树状名称，用来切篇章）
    infos = {}
    ip = os.path.join(data, 'MapInfos.rvdata2')
    if os.path.exists(ip):
        for mid, info in (load(ip) or {}).items():
            if info is None:
                continue
            infos[int(mid)] = {'name': S(A(info, '@name', '')),
                               'parent': A(info, '@parent_id', 0) or 0}

    common = {}
    cp = os.path.join(data, 'CommonEvents.rvdata2')
    if os.path.exists(cp):
        for ce in load(cp) or []:
            if ce is None:
                continue
            common[A(ce, '@id')] = A(ce, '@list') or []
        meta['common_events'] = len(common)

    # ---- 数据库：物品/武器/防具（名称 + 说明），开关/变量名 ----
    db = {}
    for fn, kind in (('Items.rvdata2', 'item'), ('Weapons.rvdata2', 'weapon'),
                     ('Armors.rvdata2', 'armor')):
        p = os.path.join(data, fn)
        if not os.path.exists(p):
            continue
        for it in load(p) or []:
            if it is None:
                continue
            db[(kind, A(it, '@id'))] = {'name': S(A(it, '@name', '')),
                                        'desc': S(A(it, '@description', ''))}
    meta['db'] = {'%s:%s' % k: v for k, v in db.items()}

    sw_names, var_names = [''], ['']
    if os.path.exists(sp):
        sysd2 = load(sp)
        sw_names = [S(x) for x in (A(sysd2, '@switches') or [])]
        var_names = [S(x) for x in (A(sysd2, '@variables') or [])]
    meta['switches'] = sw_names
    meta['variables'] = var_names


    lines = []
    edges = []
    conds = []
    swsets = []

    def walk(cmds, ctx, depth=0, base=None):
        if depth > 4:
            return
        br = None
        bd = 0
        for idx, c in enumerate(cmds or []):
            pos = base if base is not None else idx
            sub = 0 if base is None else idx + 1
            code = A(c, '@code')
            ps = A(c, '@parameters') or []
            # 选项分支：102 进入选项组，402 起一个选项块，403 是「取消」，404 结束整组
            if code == 102:
                bd += 1
            if code == 402:
                br = ps[0] if ps else 0
                lines.append(dict(ctx, code=402, seq=pos, sub=sub, br=br, bd=bd,
                                  label=S(ps[1]) if len(ps) > 1 else ''))
                continue
            if code == 403:
                br = -1
                lines.append(dict(ctx, code=402, seq=pos, sub=sub, br=-1, bd=bd, label=''))
                continue
            if code == 404:
                br = None
                bd = max(0, bd - 1)
                continue
            cbd = max(0, bd - (1 if code == 102 else 0))
            cur = dict(ctx, br=br, bd=cbd) if (br is not None or cbd) else ctx
            if code in (401, 405):
                lines.append(dict(cur, code=code, seq=pos, sub=sub, text=S(ps[0]) if ps else ''))
            elif code == 102:
                opts = [S(o) for o in (ps[0] if ps else []) if S(o).strip()]
                if opts:
                    lines.append(dict(cur, code=102, seq=pos, sub=sub, opts=opts))
            elif code == 108:
                t = S(ps[0]) if ps else ''
                if t.strip():
                    lines.append(dict(cur, code=108, seq=pos, sub=sub, text=t))
            elif code in (126, 127, 128):
                # 增减物品/武器/防具：parameters = [id, value]
                iid = ps[0] if ps else 0
                val = ps[1] if len(ps) > 1 else 0
                kd = {126: 'item', 127: 'weapon', 128: 'armor'}[code]
                rec = db.get((kd, iid)) or {}
                lines.append(dict(cur, code=code, seq=pos, sub=sub, item=kd, item_id=iid,
                                  delta=val, iname=rec.get('name', ''),
                                  idesc=rec.get('desc', '')))
            elif code == 111:
                # 条件分支：type 8/9/10 = 持有物品/武器/防具（拿物品推进剧情的场合）
                if ps and ps[0] in (8, 9, 10) and len(ps) > 1:
                    kd = {8: 'item', 9: 'weapon', 10: 'armor'}[ps[0]]
                    iid = ps[1]
                    rec = db.get((kd, iid)) or {}
                    lines.append(dict(cur, code=111, seq=pos, sub=sub, item=kd, item_id=iid,
                                      iname=rec.get('name', ''), idesc=rec.get('desc', '')))
            elif code == 117:
                cid = ps[0] if ps else None
                if cid in common:
                    walk(common[cid], dict(cur, ce=cid, code_=117), depth + 1, base=pos)
            elif code in (121, 122):
                # 控制开关/变量：记录「谁在什么位置把它改了」，用于还原剧情推进阶段
                sid, eid_ = (ps[0], ps[1]) if len(ps) > 1 else (0, 0)
                val = ps[2] if len(ps) > 2 else 0
                for sid2 in range(sid, eid_ + 1):
                    swsets.append(dict(map=cur['map'], eid=cur['eid'], page=cur['page'],
                                       seq=pos, sub=sub, kind=('sw' if code == 121 else 'var'),
                                       id=sid2, value=val))
            elif code == 201:
                if len(ps) >= 2:
                    edges.append(dict(map=cur['map'], eid=cur['eid'], ename=cur['ename'],
                                      page=cur['page'], seq=pos, sub=sub, dest=ps[1],
                                      br=br,
                                      x=ps[2] if len(ps) > 2 else None,
                                      y=ps[3] if len(ps) > 3 else None))

    for path in sorted(glob.glob(os.path.join(data, 'Map[0-9]*.rvdata2'))):
        mid = int(os.path.basename(path)[3:6])
        m = load(path)
        name = S(A(m, '@display_name', '')) or infos.get(mid, {}).get('name', '')
        meta['maps'][str(mid)] = name
        evs = A(m, '@events') or {}
        for eid in sorted(evs):
            ev = evs[eid]
            if ev is None:
                continue
            ename = S(A(ev, '@name', ''))
            for pi, page in enumerate(A(ev, '@pages') or []):
                cond = A(page, '@condition')
                ctx = dict(map=mid, mname=name, eid=eid, ename=ename, page=pi,
                           trig=A(page, '@trigger', 0),
                           sw=A(cond, '@switch1_id') if A(cond, '@switch1_valid') else 0,
                           var=A(cond, '@variable_id') if A(cond, '@variable_valid') else 0,
                           varv=A(cond, '@variable_value') if A(cond, '@variable_valid') else 0)
                # 事件页出现条件（决定这段剧情何时能触发）
                ci = {}
                if A(cond, '@switch1_valid'):
                    ci['sw'] = A(cond, '@switch1_id')
                if A(cond, '@switch2_valid'):
                    ci['sw2'] = A(cond, '@switch2_id')
                if A(cond, '@variable_valid'):
                    ci['var'] = A(cond, '@variable_id')
                    ci['varv'] = A(cond, '@variable_value')
                if A(cond, '@item_valid'):
                    ci['item'] = A(cond, '@item_id')
                if ci:
                    conds.append(dict(map=mid, eid=eid, page=pi, ename=ename, **ci))
                walk(A(page, '@list') or [], ctx)

    with io.open(os.path.join(work, 'lines.jsonl'), 'w', encoding='utf-8') as f:
        for x in lines:
            f.write(json.dumps(x, ensure_ascii=False) + '\n')
    json.dump(edges, io.open(os.path.join(work, 'edges.json'), 'w', encoding='utf-8'),
              ensure_ascii=False)
    json.dump(conds, io.open(os.path.join(work, 'conds.json'), 'w', encoding='utf-8'),
              ensure_ascii=False, indent=0)
    json.dump(swsets, io.open(os.path.join(work, 'swsets.json'), 'w', encoding='utf-8'),
              ensure_ascii=False, indent=0)
    meta['infos'] = {str(k): v for k, v in infos.items()}
    json.dump(meta, io.open(os.path.join(work, 'meta.json'), 'w', encoding='utf-8'),
              ensure_ascii=False, indent=1)
    print('lines %d, edges %d, maps %d, start_map %s' %
          (len(lines), len(edges), len(meta['maps']), meta['start_map']))


if __name__ == '__main__':
    main()

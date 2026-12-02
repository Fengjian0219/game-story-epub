# -*- coding: utf-8 -*-
"""RPG Maker 2000 LCF（LMU / LMT / LDB）读取器。

LCF 基本编码
  Ber   : 大端 7 位 varint（高位为续读标志）
  String: Ber 长度 + 字节
  Record: 连续 (字段号, 长度, 数据)，以字段号 0 结尾（0 只占 1 字节）
  Array : Ber 元素个数，随后逐个元素（元素自身是 Record）

LMU 顶层：b'\\nLcfMapUnit' + Record
  2 宽 / 3 高 / 71 下层 / 72 上层 / 81 事件
  81: Array<Event>
      Event  : 事件号, Record{1 名字, 2 x, 3 y, 5 事件页}
      Page   : Record{1 条件, 21 触发, 22 标志, 23 层, 24 重叠, 41 移动路线, 51 指令表}
      Command: Record{1 编号, 2 缩进, 3 字符串, 4 参数}
"""


def rd(b, i):
    v = 0
    while True:
        c = b[i]
        i += 1
        v = (v << 7) | (c & 0x7f)
        if not c & 0x80:
            break
    return v, i


def rd_int(p):
    if not p:
        return 0
    try:
        v, _ = rd(p, 0)
    except IndexError:
        return 0
    return v


def record(b, i=0, end=None):
    """读一个 Record，返回 ([(id, data)], 结束位置)；id 0 表示结束（只占 1 字节）。"""
    end = len(b) if end is None else end
    out = []
    while i < end:
        cid, i = rd(b, i)
        if cid == 0:
            return out, i
        ln, i = rd(b, i)
        out.append((cid, b[i:i + ln]))
        i += ln
    return out, i


def field(ch, cid):
    for c, d in ch:
        if c == cid:
            return d
    return None


def array(b, i=0):
    """Array：Ber 个数 + 逐个 Record。返回 ([[chunks]], 结束位置)"""
    n, i = rd(b, i)
    out = []
    for _ in range(n):
        ch, i = record(b, i)
        out.append(ch)
    return out, i


def as_str(p, enc='cp936'):
    if not p:
        return ''
    if p[0] == 0x01 and len(p) > 1:
        try:
            return p[1:].decode('utf-8')
        except UnicodeDecodeError:
            pass
    for e in (enc, 'gb18030', 'cp932', 'big5', 'utf-8'):
        try:
            return p.decode(e)
        except (UnicodeDecodeError, LookupError):
            continue
    return p.decode('gb18030', 'replace')


# ---------------- 事件 ----------------
def parse_commands(blob):
    """指令表：不是 count 前缀，而是一串「编号, 缩进, 字符串, 参数表」直到底。

    Command = code(Ber) + indent(Ber) + string(Ber len + bytes) + params(Ber n + n×Ber)
    """
    out = []
    i = 0
    n = len(blob)
    while i < n:
        try:
            code, i = rd(blob, i)
            ind, i = rd(blob, i)
            ln, i = rd(blob, i)
            s = as_str(blob[i:i + ln]) if ln else ''
            i += ln
            cnt, i = rd(blob, i)
            params = []
            for _ in range(cnt):
                v, i = rd(blob, i)
                params.append(v)
        except IndexError:
            break
        out.append({'code': code, 'indent': ind, 'text': s, 'params': params})
    return out


def parse_page(ch):
    page = {'cond': {}, 'cmds': []}
    c = field(ch, 1)
    if c and len(c) > 4:
        try:
            page['cond'] = {cid: rd_int(d) if len(d) <= 4 else d for cid, d in record(c, 0)[0]}
        except IndexError:
            page['cond'] = {}
    for cid in (21, 23, 25, 31, 33, 34, 35, 36):
        d = field(ch, cid)
        if d:
            page['f%d' % cid] = rd_int(d)
    cmdblob = field(ch, 52) or field(ch, 51)
    if cmdblob:
        page['cmds'] = parse_commands(cmdblob)
    return page


def parse_map(path):
    b = open(path, 'rb').read()
    if not b.startswith(b'\nLcfMapUnit'):
        raise ValueError('不是 LcfMapUnit: %s' % path)
    top, _ = record(b, len(b'\nLcfMapUnit'))
    d = dict(top)
    m = {'width': rd_int(d.get(2) or b''), 'height': rd_int(d.get(3) or b''),
         'panorama': as_str(d.get(66)) if d.get(66) else '', 'events': []}
    if not m['width']:
        n = len(d.get(71) or b'') // 2
        for w, h in ((20, 15), (20, 30), (40, 30), (30, 20)):
            if w * h == n:
                m['width'], m['height'] = w, h
                break
    blob = d.get(81)
    if not blob:
        return m
    cnt, i = rd(blob, 0)
    for _ in range(cnt):
        try:
            eid, i = rd(blob, i)
            ch, i = record(blob, i)
        except IndexError:
            break
        ev = {'id': eid,
              'name': as_str(field(ch, 1)) if field(ch, 1) else '',
              'x': rd_int(field(ch, 2) or b''), 'y': rd_int(field(ch, 3) or b''),
              'pages': []}
        pb = field(ch, 5)
        if pb:
            n, j = rd(pb, 0)
            for _ in range(n):
                pch, j = record(pb, j)
                ev['pages'].append(parse_page(pch))
        m['events'].append(ev)
    return m


# ---------------- 地图树 ----------------
def parse_tree(path):
    """LMT：count 个「id + Record」；前两个是文件头（标题）与空项，之后 id 即地图号。"""
    b = open(path, 'rb').read()
    n, i = rd(b, len(b'\nLcfMapTree'))
    out = {}
    for _ in range(n):
        if i >= len(b):
            break
        try:
            idx, i = rd(b, i)
            ch, i = record(b, i)
        except IndexError:
            break
        if not ch:
            continue
        out[idx] = {'name': as_str(field(ch, 1)) if field(ch, 1) else '',
                    'parent': rd_int(field(ch, 2) or b'') if field(ch, 2) else 0}
    return out


# ---------------- 数据库 ----------------
def parse_ldb(path):
    b = open(path, 'rb').read()
    magic = b[:12]
    if not magic.startswith(b'\nLcfDataBase'):
        raise ValueError('不是 LcfDataBase: %s' % path)
    top, _ = record(b, len(b'\nLcfDataBase'))
    d = dict(top)
    out = {}
    # 11 开关名 / 12 变量名 / 5 物品 / 21 公共事件
    for key, cid in (('switches', 11), ('variables', 12)):
        blob = d.get(cid)
        names = []
        if blob:
            arr, _ = array(blob, 0)
            for ch in arr:
                names.append(as_str(field(ch, 1)) if field(ch, 1) else '')
        out[key] = names
    blob = d.get(5)
    items = []
    if blob:
        arr, _ = array(blob, 0)
        for ch in arr:
            items.append({'name': as_str(field(ch, 1)) if field(ch, 1) else '',
                          'desc': as_str(field(ch, 2)) if field(ch, 2) else ''})
    out['items'] = items
    blob = d.get(21)
    ce = []
    if blob:
        arr, _ = array(blob, 0)
        for ch in arr:
            nm = as_str(field(ch, 1)) if field(ch, 1) else ''
            cb = field(ch, 21) or field(ch, 22)
            ce.append({'name': nm, 'cmds': parse_commands(cb) if cb else []})
    out['common'] = ce
    return out

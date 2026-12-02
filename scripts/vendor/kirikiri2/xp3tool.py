#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
xp3tool.py —— Kirikiri2 .xp3 归档解包 / 打包 / 比对（纯标准库，不依赖任何外部工具）

为什么自己写（对照 Translator++ 的实现看过一遍后决定的）：
  - Translator++ 解包靠 AEC 插件调 GARbro.Console.exe，打包靠 KirikiriTools 的
    Xp3Pack.exe。两个都是外部 exe，还要装 15MB 的 GARbro；而且 **Xp3Pack 会故意
    把文件表里的 adler32 全写成 0**（见 KirikiriTools README），这是给配套的
    version.dll 打标记用的 —— 不带那个 dll 的机器上，加密归档可能读不出来。
  - 本脚本按引擎真实格式读写：索引块、info/segm/adlr 三个子块、zlib 段、
    adler32 校验值全部按原样生成，所以产出的归档**不需要 version.dll**。

子命令：
  list     <a.xp3>                              列出条目、压缩率、索引类型、异常标记
  unpack   <a.xp3> -o <dir> [--only 通配]        解包（自动告警“加壳脚本”）
  pack     <dir> -o <b.xp3> [--template a.xp3]  打包；给模板则“同目录文件替换、其余原样”
           [--changed-only]                     只把与原归档不同的文件写出去（小体量补丁）
  verify   <a.xp3> <b.xp3>                      逐条比对两个归档（名字/大小/sha1）
  diff     <a.xp3> <dir>                        文件夹相对原归档改了哪些（决定补丁还是全量）

打包默认跳过 `*.bak`/`*.tmp`/`ks_export*.csv`/目录里残留的 `*.xp3`、`*.atw`
等非游戏文件（`--include-all` 可关闭）——`ks_i18n.py apply` 会生成 `.bak`，
一不留神就会被塞进归档（实测踩过）。

格式要点（本项目用真实 28MB data.xp3 实测反推并逐条校验过）：
  头部 11 字节签名 + 8 字节 u64 索引偏移
  索引区：u8 tag（0=明文, 1=zlib）+ 明文:u64 长度 | zlib:u64 压缩长 u64 原始长
  块：magic(4 字节 ASCII) + u64 负载长 + 负载，magic ∈ File/info/segm/adlr
  File 负载内嵌 info/segm/adlr；info = 标志u32 + 原始长u64 + 压缩长u64 +
  u16 名字符数 + UTF-16LE 名字；segm = 标志u32 + 偏移u64 + 原始长u64 + 压缩长u64
  （一个文件可有多段，标志 & 1 表示 zlib）；adlr = adler32(原始数据) 小端 u32。
"""
import argparse
import hashlib
import os
import re
import struct
import sys
import zlib

MAGIC = b'XP3\r\n \n\x1a\x8b\x67\x01'
CHUNK_MAGICS = (b'File', b'info', b'segm', b'adlr')
SEG_COMPRESSED = 1          # segm 标志位 0 = zlib
INFO_COMPRESSED = 0x80000000  # 实测游戏归档的 info 标志；新归档沿用模板值
SCRAMBLE_SIGS = (b'\xfe\xfe\x00\xff\xfe', b'\xfe\xfe\x01\xff\xfe', b'\xfe\xfe\x02\xff\xfe')


# ---------------------------------------------------------------- 读取
def iter_chunks(buf, off=0, end=None):
    """遍历块序列：yield (magic, payload)。"""
    end = len(buf) if end is None else end
    while off + 12 <= end:
        magic = buf[off:off + 4]
        if magic not in CHUNK_MAGICS:
            raise ValueError('块标签异常 %r @%d' % (magic, off))
        size = struct.unpack_from('<Q', buf, off + 4)[0]
        if off + 12 + size > end:
            raise ValueError('块长度越界 @%d' % off)
        yield magic, buf[off + 12:off + 12 + size]
        off += 12 + size


def read_index(path):
    """返回 (整个文件 bytes, 明文索引 bytes, 索引类型 'plain'|'zlib')。"""
    with open(path, 'rb') as f:
        data = f.read()
    if data[:11] != MAGIC:
        raise ValueError('不是 xp3 归档（签名不符）：%s' % path)
    idx_off = struct.unpack_from('<Q', data, 11)[0]
    if idx_off >= len(data):
        raise ValueError('索引偏移越界：%d' % idx_off)
    tag = data[idx_off]
    if tag == 0:
        size = struct.unpack_from('<Q', data, idx_off + 1)[0]
        return data, data[idx_off + 9:idx_off + 9 + size], 'plain'
    if tag == 1:
        csz, usz = struct.unpack_from('<QQ', data, idx_off + 1)
        raw = zlib.decompress(data[idx_off + 17:idx_off + 17 + csz])
        if len(raw) != usz:
            raise ValueError('索引解压长度不符：%d != %d' % (len(raw), usz))
        return data, raw, 'zlib'
    raise ValueError('未知索引类型 tag=%#x（可能是加密归档）' % tag)


class Entry(object):
    __slots__ = ('name', 'flags', 'orig', 'arc', 'segs', 'adler', 'order')

    def __init__(self, name, flags, orig, arc, segs, adler, order):
        self.name = name
        self.flags = flags
        self.orig = orig
        self.arc = arc
        self.segs = segs          # [(flags, start, orig, arc)]
        self.adler = adler        # 原样保存的 4 字节（可能全 0）
        self.order = order

    def __repr__(self):
        return '<Entry %s %d->%d>' % (self.name, self.orig, self.arc)


def parse_entries(data, idxbuf):
    entries = []
    for magic, payload in iter_chunks(idxbuf):
        if magic != b'File':
            continue
        info = None
        segs_raw = []
        adler = None
        for m, p in iter_chunks(payload):
            if m == b'info':
                info = p
            elif m == b'segm':
                segs_raw.append(p)
            elif m == b'adlr':
                adler = p
        if info is None:
            raise ValueError('File 块内缺 info')
        flags, orig, arc = struct.unpack_from('<IQQ', info, 0)
        nchars = struct.unpack_from('<H', info, 20)[0]
        name = info[22:22 + nchars * 2].decode('utf-16-le', 'replace')
        segs = []
        for sr in segs_raw:
            p = 0
            while p + 28 <= len(sr):
                sf, start, so, sc = struct.unpack_from('<IQQQ', sr, p)
                segs.append((sf, start, so, sc))
                p += 28
        entries.append(Entry(name, flags, orig, arc, segs, adler, len(entries)))
    return entries


def open_xp3(path):
    data, idxbuf, kind = read_index(path)
    return data, parse_entries(data, idxbuf), kind


def read_entry(data, e):
    """读出条目原始内容（支持多段）。"""
    out = []
    for sf, start, orig, arc in e.segs:
        blob = data[start:start + arc]
        if sf & SEG_COMPRESSED:
            blob = zlib.decompress(blob)
        if orig and len(blob) != orig:
            raise ValueError('%s 段长度不符：%d != %d' % (e.name, len(blob), orig))
        out.append(blob)
    return b''.join(out)


# ---------------------------------------------------------------- 写出
def chunk_bytes(magic, payload):
    return magic + struct.pack('<Q', len(payload)) + payload


def build_archive(items, index_kind='zlib', compress=True, level=9):
    """items: [dict(name, flags, payload=… 或 raw=…)] -> 完整归档 bytes。

    payload 是**原始内容**（会按需 zlib 压缩）；raw 是原归档里已经压好的字节
    （模板里未改动的条目走这条路，一个字节都不用重压，快且绝不出偏差）。
    分两遍：先定数据偏移，再拼索引块。
    """
    blob_list = []
    for it in items:
        if it.get('raw') is not None:
            blob_list.append((it['raw'], it.get('seg_flags', 0),
                              it['orig'], it.get('adler')))
            continue
        payload = it['payload']
        blob, seg_flags = payload, 0
        if compress and payload:
            cz = zlib.compress(payload, level)
            if len(cz) < len(payload):
                blob, seg_flags = cz, SEG_COMPRESSED
        blob_list.append((blob, seg_flags, len(payload),
                          struct.pack('<I', zlib.adler32(payload) & 0xffffffff)))

    body = bytearray()
    idx = bytearray()
    pos = 19                                     # 头部 11 + 索引偏移 8
    for it, (blob, seg_flags, orig, adler) in zip(items, blob_list):
        name = it['name']
        start = pos + len(body)
        body += blob
        nbytes = name.encode('utf-16-le')
        info = struct.pack('<IQQH', it['flags'], orig, len(blob),
                           len(name)) + nbytes
        segm = struct.pack('<IQQQ', seg_flags, start, orig, len(blob))
        idx += chunk_bytes(b'File', chunk_bytes(b'info', info) +
                           chunk_bytes(b'segm', segm) +
                           chunk_bytes(b'adlr', adler or b'\x00\x00\x00\x00'))

    head = bytearray(MAGIC)
    head += struct.pack('<Q', 19 + len(body))
    if index_kind == 'zlib':
        cz = zlib.compress(bytes(idx), 9)
        index_block = b'\x01' + struct.pack('<QQ', len(cz), len(idx)) + cz
    else:
        index_block = b'\x00' + struct.pack('<Q', len(idx)) + bytes(idx)
    # 布局：头部(11+8) + 数据 + 索引；索引偏移指向索引区的 tag 字节
    return bytes(head) + bytes(body) + index_block


# ---------------------------------------------------------------- 子命令
def human(n):
    for unit in ('B', 'KB', 'MB', 'GB'):
        if n < 1024 or unit == 'GB':
            return '%.1f %s' % (n, unit) if unit != 'B' else '%d B' % n
        n /= 1024.0


def cmd_list(args):
    data, entries, kind = open_xp3(args.xp3)
    tot_o = sum(e.orig for e in entries)
    tot_a = sum(e.arc for e in entries)
    print('%s' % args.xp3)
    print('  归档 %s，索引 %s，条目 %d，原始 %s -> 压缩 %s（%.1f%%）'
          % (human(len(data)), 'zlib' if kind == 'zlib' else '明文',
             len(entries), human(tot_o), human(tot_a),
             100.0 * tot_a / tot_o if tot_o else 0))
    fl = {}
    for e in entries:
        fl[e.flags] = fl.get(e.flags, 0) + 1
    print('  info 标志：' + ', '.join('%#010x×%d' % (k, v) for k, v in sorted(fl.items())))
    zero_adler = sum(1 for e in entries if not e.adler or e.adler == b'\x00\x00\x00\x00')
    if zero_adler:
        print('  ⚠ %d 条 adler32 为 0（多为 Xp3Pack 产物，依赖 version.dll 才能读）' % zero_adler)
    if args.filter:
        import fnmatch
        entries = [e for e in entries if fnmatch.fnmatch(e.name.replace('\\', '/').lower(),
                                                         '*%s*' % args.filter.lower())]
        print('  匹配 %r 的条目 %d 条' % (args.filter, len(entries)))
    for e in entries[:args.limit]:
        ratio = (100.0 * e.arc / e.orig) if e.orig else 0
        print('  %10d  %5.1f%%  %s' % (e.orig, ratio, e.name))


def cmd_unpack(args):
    data, entries, _kind = open_xp3(args.xp3)
    os.makedirs(args.out, exist_ok=True)
    n = bad = 0
    scrambled = []
    total = 0
    for e in entries:
        if args.only:
            import fnmatch
            if not fnmatch.fnmatch(e.name.replace('\\', '/').lower(), '*%s*' % args.only.lower()):
                continue
        rel = e.name.replace('\\', os.sep).replace('/', os.sep)
        dst = os.path.join(args.out, rel)
        os.makedirs(os.path.dirname(dst) or '.', exist_ok=True)
        try:
            blob = read_entry(data, e)
        except Exception as ex:
            bad += 1
            print('  ✗ %s: %s' % (e.name, ex))
            continue
        if e.name.lower().endswith(('.ks', '.tjs')) and blob[:5] in SCRAMBLE_SIGS:
            scrambled.append(e.name)
        if os.path.exists(dst) and not args.force:
            print('  = 已存在，跳过（--force 覆盖）：%s' % rel)
            continue
        with open(dst, 'wb') as f:
            f.write(blob)
        n += 1
        total += len(blob)
    print('解包完成：写出 %d 个文件，共 %s -> %s' % (n, human(total), args.out))
    if bad:
        print('  ⚠ %d 个条目解压失败（归档可能加密）' % bad)
    if scrambled:
        print('  ⚠ 发现 %d 个“加壳”脚本（FE FE xx FF FE 开头），引擎读不了明文：' % len(scrambled))
        for s in scrambled[:10]:
            print('     %s' % s)
        print('     用 KirikiriTools 的 KirikiriDescrambler.exe 处理它们，或先跳过这些文件。')


EXCLUDE_SUFFIX = ('.bak', '.bak_', '.orig', '.tmp', '.log', '.rej', '~')
EXCLUDE_NAMES = {'thumbs.db', 'desktop.ini', '.ds_store'}
EXCLUDE_DIRS = {'.git', '__pycache__', '.svn', '.idea', '.vscode'}
# 本技能自己产出的工作文件（抽取 CSV、复核批次）绝不能进归档
ARTIFACT_RE = re.compile(r'^(ks(_export)?\.csv|ks_export.*\.csv|review.*\.txt)$', re.I)


def collect_folder(root, include_all=False, out_path=None):
    """返回 [(相对名字, 绝对路径)]，名字用反斜杠，与归档内一致。

    默认跳过备份/临时文件：`ks_i18n.py apply` 会生成 `*.bak`，抽取会生成 `*.csv`，
    这些**绝不能进归档**（否则包变大、还可能被引擎当成资源扫到）。实测踩过一次：
    一个 28MB 的包被塞进了 20 个 .bak + 1 个 csv。
    """
    out = []
    skipped = []
    for dirpath, dirs, files in os.walk(root):
        dirs[:] = [d for d in dirs if d.lower() not in EXCLUDE_DIRS]
        for fn in files:
            low = fn.lower()
            if not include_all and (low.endswith(EXCLUDE_SUFFIX) or low in EXCLUDE_NAMES
                                    or low.endswith(('.xp3', '.atw'))
                                    or ARTIFACT_RE.match(fn)):
                skipped.append(os.path.join(dirpath, fn))
                continue
            ap = os.path.join(dirpath, fn)
            if os.path.abspath(ap) == os.path.abspath(out_path):
                continue                     # 上一次的产物就在目录里，别再包进去
            rel = os.path.relpath(ap, root).replace('/', '\\')
            out.append((rel, ap))
    out.sort()
    if skipped:
        print('  跳过 %d 个备份/临时/归档文件（要打进去用 --include-all）：%s%s'
              % (len(skipped), ', '.join(os.path.basename(s) for s in skipped[:4]),
                 ' …' if len(skipped) > 4 else ''))
    return out


def cmd_pack(args):
    if not os.path.isdir(args.dir):
        sys.exit('不是目录：%s' % args.dir)
    files = collect_folder(args.dir, args.include_all, args.out)
    if not files:
        sys.exit('目录里没有文件：%s' % args.dir)

    by_name = {}
    for rel, ap in files:
        by_name[rel.lower()] = (rel, ap)

    template = None
    tmpl_kind = 'plain'
    if args.template:
        tdata, tentries, tmpl_kind = open_xp3(args.template)
        template = (tdata, tentries)
        print('模板：%s（%d 条，索引 %s）' % (args.template, len(tentries), tmpl_kind))

    # 新条目的 info 标志：默认沿用模板里占多数的那个值（各游戏写法不一）
    if args.info_flags == 'auto':
        if template:
            fl = {}
            for e in template[1]:
                fl[e.flags] = fl.get(e.flags, 0) + 1
            info_flags = max(fl.items(), key=lambda kv: kv[1])[0]
        else:
            info_flags = INFO_COMPRESSED
    else:
        info_flags = int(args.info_flags, 0)

    items = []
    used = set()
    replaced = kept = added = skipped = 0
    if template:
        tdata, tentries = template
        for e in tentries:
            low = e.name.lower()
            if low in by_name:
                rel, ap = by_name[low]
                payload = open(ap, 'rb').read()
                used.add(low)
                if args.changed_only:
                    # 内容与原归档一致就不写进补丁包，只留真正改过的
                    if _sha1(payload) == _sha1(read_entry(tdata, e)):
                        skipped += 1
                        continue
                items.append({'name': e.name, 'flags': e.flags,
                              'payload': payload})
                replaced += 1
            else:
                if args.changed_only:
                    skipped += 1
                    continue
                # 目录里没给：单段就直接搬原压缩字节（不重压、不改一个位），
                # 多段（极罕见）才解出来重写。
                if len(e.segs) == 1:
                    sf, s, so, sa = e.segs[0]
                    items.append({'name': e.name, 'flags': e.flags,
                                  'raw': tdata[s:s + sa], 'orig': so,
                                  'seg_flags': sf, 'adler': e.adler})
                else:
                    items.append({'name': e.name, 'flags': e.flags,
                                  'payload': read_entry(tdata, e)})
                kept += 1
        for low in sorted(by_name):
            if low in used:
                continue
            rel, ap = by_name[low]
            items.append({'name': rel, 'flags': info_flags,
                          'payload': open(ap, 'rb').read()})
            added += 1
    else:
        for rel, ap in files:
            items.append({'name': rel, 'flags': info_flags,
                          'payload': open(ap, 'rb').read()})
        added = len(items)

    if not items:
        sys.exit('  ✗ 没有任何条目可写（全部与原归档一致？）')

    kind = args.index
    if kind == 'auto':
        kind = 'zlib' if (template and tmpl_kind == 'zlib') else 'plain'

    blob = build_archive(items, index_kind=kind, compress=not args.no_compress,
                         level=args.level)
    with open(args.out, 'wb') as f:
        f.write(blob)
    print('打包完成：%s（%s）' % (args.out, human(len(blob))))
    if template:
        print('  替换 %d 条 / 原样搬移 %d 条 / 新增 %d 条 / 未改动跳过 %d 条'
              % (replaced, kept, added, skipped))

    # 自检：读回自己写的归档，逐条比内容
    data2, entries2, kind2 = open_xp3(args.out)
    if len(entries2) != len(items):
        sys.exit('  ✗ 自检失败：写回后条目数 %d != %d' % (len(entries2), len(items)))
    bad = 0
    for it, e2 in zip(items, entries2):
        if it.get('raw') is not None:
            continue
        if read_entry(data2, e2) != it['payload']:
            bad += 1
            print('  ✗ 内容不一致：%s' % it['name'])
    if bad:
        sys.exit('  ✗ 自检失败：%d 条内容损坏' % bad)
    print('  自检通过：%d 条读回一致（索引 %s）' % (len(entries2), kind2))


def _sha1(b):
    return hashlib.sha1(b).hexdigest()


def cmd_verify(args):
    da, ea, _ = open_xp3(args.a)
    db, eb, _ = open_xp3(args.b)
    na = {e.name.lower(): e for e in ea}
    nb = {e.name.lower(): e for e in eb}
    only_a = sorted(set(na) - set(nb))
    only_b = sorted(set(nb) - set(na))
    changed = []
    for k in sorted(set(na) & set(nb)):
        ha = _sha1(read_entry(da, na[k]))
        hb = _sha1(read_entry(db, nb[k]))
        if ha != hb:
            changed.append((na[k].name, na[k].orig, nb[k].orig))
    print('比对 %s  vs  %s' % (args.a, args.b))
    print('  条目：%d vs %d；只在 A：%d；只在 B：%d；内容不同：%d'
          % (len(ea), len(eb), len(only_a), len(only_b), len(changed)))
    for n in only_a[:args.limit]:
        print('  - 仅 A：%s' % n)
    for n in only_b[:args.limit]:
        print('  + 仅 B：%s' % n)
    for n, oa, ob in changed[:args.limit]:
        print('  ~ 变更：%-50s %d -> %d 字节' % (n, oa, ob))
    ok = not (only_a or only_b or changed)
    print('  结论：%s' % ('两条归档内容完全一致' if ok else '存在差异（见上）'))
    return 0 if (ok or not args.strict) else 1


def cmd_diff(args):
    data, entries, _ = open_xp3(args.a)
    files = {rel.lower(): (rel, ap) for rel, ap in collect_folder(args.dir, True)}
    changed, same, missing = [], 0, []
    arcn = {}
    for e in entries:
        arcn[e.name.lower()] = e
    for low, e in arcn.items():
        arc = read_entry(data, e)
        if low not in files:
            missing.append(e.name)
            continue
        rel, ap = files[low]
        disk = open(ap, 'rb').read()
        if _sha1(arc) != _sha1(disk):
            changed.append((e.name, len(arc), len(disk)))
        else:
            same += 1
    added = [(rel, ap) for low, (rel, ap) in files.items() if low not in arcn]
    print('文件夹 %s 相对归档 %s：' % (args.dir, args.a))
    print('  一致 %d；有改动 %d；归档有而目录缺 %d；目录新增 %d'
          % (same, len(changed), len(missing), len(added)))
    for n, oa, ob in changed[:args.limit]:
        print('  ~ %-50s %d -> %d 字节' % (n, oa, ob))
    for n in missing[:args.limit]:
        print('  - 目录缺：%s' % n)
    for rel, _ap in added[:args.limit]:
        print('  + 目录新增：%s' % rel)
    if changed or missing or added:
        print('  提示：改动很少时用 `pack --template 原归档` 只替换这些文件，'
              '其余原样搬移，产物仍是完整可运行的归档。')


def main():
    try:
        sys.stdout.reconfigure(encoding='utf-8', errors='replace')
    except Exception:
        pass
    ap = argparse.ArgumentParser(description='Kirikiri2 xp3 解包/打包/比对')
    sub = ap.add_subparsers(dest='cmd', required=True)

    p = sub.add_parser('list', help='列出归档内容')
    p.add_argument('xp3')
    p.add_argument('--filter', default='')
    p.add_argument('--limit', type=int, default=30)
    p.set_defaults(func=cmd_list)

    p = sub.add_parser('unpack', help='解包到目录')
    p.add_argument('xp3')
    p.add_argument('-o', '--out', required=True)
    p.add_argument('--only', default='')
    p.add_argument('--force', action='store_true')
    p.set_defaults(func=cmd_unpack)

    p = sub.add_parser('pack', help='把目录打成归档')
    p.add_argument('dir')
    p.add_argument('-o', '--out', required=True)
    p.add_argument('--template', default='', help='以原归档为模板：同名替换、其余原样')
    p.add_argument('--changed-only', action='store_true',
                   help='只把与原归档不同的文件写进新归档（做小体量补丁用）')
    p.add_argument('--index', default='auto', choices=('auto', 'plain', 'zlib'))
    p.add_argument('--info-flags', default='auto',
                   help='新条目的 info 标志，auto=沿用模板多数值，也可写 0x80000000')
    p.add_argument('--no-compress', action='store_true')
    p.add_argument('--level', type=int, default=9)
    p.add_argument('--include-all', action='store_true',
                   help='连 *.bak / *.tmp 等备份文件一起打进去（默认跳过）')
    p.set_defaults(func=cmd_pack)

    p = sub.add_parser('verify', help='比对两个归档')
    p.add_argument('a')
    p.add_argument('b')
    p.add_argument('--limit', type=int, default=20)
    p.add_argument('--strict', action='store_true', help='有差异时返回非零退出码')
    p.set_defaults(func=cmd_verify)

    p = sub.add_parser('diff', help='比对归档与目录')
    p.add_argument('a')
    p.add_argument('dir')
    p.add_argument('--limit', type=int, default=20)
    p.set_defaults(func=cmd_diff)

    args = ap.parse_args()
    rc = args.func(args)
    sys.exit(rc or 0)


if __name__ == '__main__':
    main()

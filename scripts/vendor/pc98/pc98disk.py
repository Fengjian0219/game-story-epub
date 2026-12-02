#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""PC-98 磁盘镜像工具（纯标准库）

支持容器：D88 / FDI / HDI(Anex86,T98) / 裸镜像(.dsk .img .2hd .fdd)
支持文件系统：FAT12 / FAT16（PC-98 常见 512 或 1024 字节/扇区）

用法：
  python pc98disk.py info    disk.d88
  python pc98disk.py ls      disk.hdi [--json]
  python pc98disk.py extract disk.d88 outdir/
  python pc98disk.py put     disk.d88 outdir/A.DAT  A.DAT        # 覆盖（必须已存在）
  python pc98disk.py add     disk.d88 outdir/NEW.DAT NEW.DAT     # 新增
  python pc98disk.py cat     disk.d88 A.DAT

设计约束：
- 只在内存中改字节，显式 save() 才落盘；写前自动 .bak（--no-backup 关闭）。
- 修改文件内容时若长度 <= 原簇容量则原地复用，避免碎片化。
- 不实现 FAT32：PC-98 游戏盘不会是 FAT32。
"""
import argparse
import json
import math
import os
import shutil
import struct
import sys
from datetime import datetime

FAT12, FAT16 = 12, 16


def u16(b, o):
    return struct.unpack_from('<H', b, o)[0]


def u32(b, o):
    return struct.unpack_from('<I', b, o)[0]


def p16(b, o, v):
    struct.pack_into('<H', b, o, v & 0xFFFF)


def p32(b, o, v):
    struct.pack_into('<I', b, o, v & 0xFFFFFFFF)


def plausible_bpb(buf, off):
    """判断 off 处是否像 FAT 引导扇区（不要求 0x55AA，PC-98 有时没有）。"""
    if off < 0 or off + 64 > len(buf):
        return False
    bps = u16(buf, off + 0x0B)
    if bps not in (256, 512, 1024, 2048):
        return False
    spc = buf[off + 0x0D]
    if spc == 0 or (spc & (spc - 1)) or spc > 128:
        return False
    rsv = u16(buf, off + 0x0E)
    if not (1 <= rsv <= 64):
        return False
    nfats = buf[off + 0x10]
    if nfats not in (1, 2):
        return False
    root = u16(buf, off + 0x11)
    if root % 16 or root > 1024:
        return False
    tot = u16(buf, off + 0x13) or u32(buf, off + 0x20)
    fatsz = u16(buf, off + 0x16) or u32(buf, off + 0x24)
    if tot == 0 or fatsz == 0:
        return False
    root_sec = math.ceil(root * 32 / bps)
    data_sec = rsv + nfats * fatsz + root_sec
    if tot <= data_sec:
        return False
    if data_sec + 1 > tot:
        return False
    return True


class Disk:
    """容器抽象：把任意镜像拆成「逻辑扇区 -> 文件偏移」映射。"""

    def __init__(self, path):
        self.path = os.path.abspath(path)
        with open(self.path, 'rb') as f:
            self.data = bytearray(f.read())
        self.kind = 'raw'
        self.ss = 512
        self.segments = []      # [(lba_start, nsec, byte_offset, ss)]
        self.dirty = False
        self._detect()

    # ---------- 探测 ----------
    def _detect(self):
        if self.data[:3] == b'FDI':
            return self._parse_fdi()
        if self._looks_d88():
            return self._parse_d88()
        if len(self.data) > 0x1000:
            off = self._find_boot(0x1000, min(len(self.data), 0x20000))
            if off is not None:
                self.kind = 'hdi' if len(self.data) > 1024 * 1024 else 'raw'
                self.ss = u16(self.data, off + 0x0B)
                self.segments = [(0, (len(self.data) - off) // self.ss, off, self.ss)]
                self.boot_off = off
                return
        # 裸镜像：从 0 开始
        for ss in (1024, 512, 256):
            if len(self.data) % ss == 0:
                self.ss = ss
                break
        self.segments = [(0, len(self.data) // self.ss, 0, self.ss)]
        self.boot_off = 0

    def _looks_d88(self):
        if len(self.data) < 0x2B0 + 0x10:
            return False
        if os.path.splitext(self.path)[1].lower() not in ('.d88', '.d68', '.88'):
            # 扩展名不符时仍按结构判断
            pass
        marks = []
        for i in range(164):
            v = u32(self.data, 0x20 + i * 4)
            if v:
                marks.append(v)
        if len(marks) < 2:
            return False
        if marks[0] < 0x2B0 or marks[-1] >= len(self.data):
            return False
        if marks != sorted(marks):
            return False
        return True

    def _parse_d88(self):
        self.kind = 'd88'
        marks = [u32(self.data, 0x20 + i * 4) for i in range(164)]
        marks = [m for m in marks if m]
        self.segments = []
        lba = 0
        ss = None
        for ti, start in enumerate(marks):
            end = marks[ti + 1] if ti + 1 < len(marks) else len(self.data)
            pos = start + 0x10
            while pos + 0x10 <= end:
                n = self.data[pos + 3]
                dlen = u16(self.data, pos + 14)
                if dlen not in (128, 256, 512, 1024, 2048, 4096):
                    dlen = 128 << n
                if pos + 16 + dlen > end:
                    break
                if ss is None:
                    ss = dlen
                if dlen != ss:
                    raise SystemExit('D88 内扇区大小不一致（%d vs %d），暂不支持' % (ss, dlen))
                self.segments.append((lba, 1, pos + 16, dlen))
                lba += 1
                pos += 16 + dlen
        if not self.segments:
            raise SystemExit('D88 解析失败：没有找到扇区')
        self.ss = ss

    def _parse_fdi(self):
        self.kind = 'fdi'
        hdr = 0x1000
        self.ss = u32(self.data, 0x0C) or 1024
        spt = u32(self.data, 0x10) or 8
        heads = u32(self.data, 0x14) or 2
        cyl = u32(self.data, 0x18) or 0
        data_off = u32(self.data, 0x08) or hdr
        if not (256 <= self.ss <= 2048) or spt == 0 or heads == 0:
            raise SystemExit('FDI 头部字段异常')
        n = (len(self.data) - data_off) // self.ss
        self.segments = [(0, n, data_off, self.ss)]
        self.geometry = (cyl, heads, spt)

    def _find_boot(self, start, end):
        # 优先找有 55AA 的，再退化为纯 BPB 合理性
        cand = None
        for i in range(start, max(start, end - 512)):
            if i + 512 > len(self.data):
                break
            if self.data[i + 0x1FE:i + 0x200] == b'\x55\xaa' and plausible_bpb(self.data, i):
                return i
            if cand is None and plausible_bpb(self.data, i):
                cand = i
        return cand

    # ---------- 扇区访问 ----------
    @property
    def total_sectors(self):
        return sum(s[1] for s in self.segments)

    def _locate(self, lba):
        for start, n, off, ss in self.segments:
            if start <= lba < start + n:
                return off + (lba - start) * ss, ss
        raise IndexError('LBA 越界: %d' % lba)

    def read_lba(self, lba, count=1):
        out = bytearray()
        for i in range(count):
            off, ss = self._locate(lba + i)
            out += self.data[off:off + ss]
        return bytes(out)

    def write_lba(self, lba, payload):
        pos = 0
        for i in range(len(payload) // self.ss):
            off, ss = self._locate(lba + i)
            chunk = payload[pos:pos + ss]
            if len(chunk) != ss:
                raise ValueError('写入长度不是扇区整数倍')
            self.data[off:off + ss] = chunk
            pos += ss
            self.dirty = True

    def save(self, backup=True):
        if backup:
            bak = self.path + '.bak'
            if not os.path.exists(bak):
                shutil.copy2(self.path, bak)
        tmp = self.path + '.tmp'
        with open(tmp, 'wb') as f:
            f.write(self.data)
        os.replace(tmp, self.path)
        self.dirty = False


class Fat:
    def __init__(self, disk):
        self.d = disk
        bs = disk.read_lba(0)
        if not plausible_bpb(bs, 0):
            raise SystemExit('该镜像不是可识别的 FAT12/16（可能是自定义文件系统，走 raw 路线）')
        self.bs = bs
        self.bps = u16(bs, 0x0B)
        self.spc = bs[0x0D]
        self.rsv = u16(bs, 0x0E)
        self.nfats = bs[0x10]
        self.root_entries = u16(bs, 0x11)
        self.tot = u16(bs, 0x13) or u32(bs, 0x20)
        self.fatsz = u16(bs, 0x16) or u32(bs, 0x24)
        self.root_sec = math.ceil(self.root_entries * 32 / self.bps)
        self.root_lba = self.rsv + self.nfats * self.fatsz
        self.data_lba = self.root_lba + self.root_sec
        self.clusters = (self.tot - self.data_lba) // self.spc
        self.type = FAT12 if self.clusters < 4085 else FAT16
        if self.type == FAT16 and self.clusters >= 65525:
            raise SystemExit('FAT32 不支持')
        self.cluster_bytes = self.bps * self.spc

    # ---------- FAT 表 ----------
    def fat_get(self, idx):
        if self.type == FAT12:
            off = idx * 3 // 2
            sec = self.rsv + off // self.bps
            o = off % self.bps
            b = self.d.read_lba(sec)
            if o + 2 > self.bps:
                b = b + self.d.read_lba(sec + 1)
            v = u16(b, o)
            return (v >> 4) if idx & 1 else (v & 0x0FFF)
        off = idx * 2
        sec = self.rsv + off // self.bps
        return u16(self.d.read_lba(sec), off % self.bps)

    def fat_set(self, idx, val):
        for copy in range(self.nfats):
            base = self.rsv + copy * self.fatsz
            if self.type == FAT12:
                off = idx * 3 // 2
                sec = base + off // self.bps
                o = off % self.bps
                b = bytearray(self.d.read_lba(sec))
                if o + 2 > self.bps:
                    b += self.d.read_lba(sec + 1)
                v = u16(b, o)
                if idx & 1:
                    v = (v & 0x000F) | ((val & 0x0FFF) << 4)
                else:
                    v = (v & 0xF000) | (val & 0x0FFF)
                p16(b, o, v)
                self.d.write_lba(sec, bytes(b[:self.bps]))
                if o + 2 > self.bps:
                    self.d.write_lba(sec + 1, bytes(b[self.bps:self.bps * 2]))
            else:
                off = idx * 2
                sec = base + off // self.bps
                o = off % self.bps
                b = bytearray(self.d.read_lba(sec))
                p16(b, o, val)
                self.d.write_lba(sec, bytes(b))

    def chain(self, start):
        out = []
        c = start
        seen = set()
        while 2 <= c < (0xFF8 if self.type == FAT12 else 0xFFF8):
            if c in seen or c >= self.clusters + 2:
                break
            seen.add(c)
            out.append(c)
            c = self.fat_get(c)
        return out

    def cluster_off(self, c):
        lba = self.data_lba + (c - 2) * self.spc
        return lba

    def read_cluster(self, c):
        return self.d.read_lba(self.cluster_off(c), self.spc)

    def write_cluster(self, c, payload):
        need = self.spc * self.bps
        if len(payload) < need:
            payload = payload + b'\x00' * (need - len(payload))
        self.d.write_lba(self.cluster_off(c), payload[:need])

    # ---------- 目录 ----------
    def _read_dir_entries(self, lba, nbytes):
        raw = self.d.read_lba(lba, math.ceil(nbytes / self.bps))[:nbytes]
        ents = []
        for i in range(0, len(raw), 32):
            e = raw[i:i + 32]
            if len(e) < 32 or e[0] == 0x00:
                break
            if e[0] == 0xE5:
                continue
            attr = e[11]
            if attr == 0x0F:
                continue
            name = bytes(e[0:8]).rstrip(b' ').decode('cp932', 'replace')
            ext = bytes(e[8:11]).rstrip(b' ').decode('cp932', 'replace')
            if name in ('.', '..'):
                continue
            full = name + ('.' + ext if ext else '')
            ents.append(dict(name=full, attr=attr, cluster=u16(e, 26), size=u32(e, 28),
                             dir_lba=lba, dir_off=i, raw=bytes(e)))
        return ents

    def list_dir(self, path=''):
        if not path:
            return self._read_dir_entries(self.root_lba, self.root_entries * 32)
        ents = self.list_dir('')
        parts = [p for p in path.replace('\\', '/').split('/') if p]
        cur = None
        for i, p in enumerate(parts):
            cur = next((e for e in ents if e['name'].upper() == p.upper()), None)
            if cur is None or not (cur['attr'] & 0x10):
                raise SystemExit('目录不存在: ' + path)
            if i < len(parts) - 1:
                ents = self._read_dir_entries(self.cluster_off(cur['cluster']),
                                              cur['size'] or self.cluster_bytes)
        return self._read_dir_entries(self.cluster_off(cur['cluster']),
                                      cur['size'] or self.cluster_bytes)

    def walk(self, path=''):
        for e in self.list_dir(path):
            if e['attr'] & 0x10:
                sub = (path + '/' + e['name']) if path else e['name']
                for x in self.walk(sub):
                    yield x
            else:
                yield ((path + '/' + e['name']) if path else e['name'], e)

    def read_file(self, entry):
        if entry['size'] == 0:
            return b''
        data = b''.join(self.read_cluster(c) for c in self.chain(entry['cluster']))
        return data[:entry['size']]

    # ---------- 分配 ----------
    def free_clusters(self):
        out = []
        for c in range(2, self.clusters + 2):
            if self.fat_get(c) == 0:
                out.append(c)
        return out

    def alloc_chain(self, n):
        free = self.free_clusters()
        if len(free) < n:
            raise SystemExit('磁盘空间不足：需要 %d 簇，可用 %d 簇' % (n, len(free)))
        chain = free[:n]
        for i, c in enumerate(chain):
            self.fat_set(c, chain[i + 1] if i + 1 < n else 0x0FFF if self.type == FAT12 else 0xFFFF)
        return chain

    def free_chain(self, chain):
        for c in chain:
            self.fat_set(c, 0)

    def _find_entry(self, path):
        path = path.replace('\\', '/')
        if '/' not in path:
            return next((e for e in self.list_dir('') if e['name'].upper() == path.upper()), None)
        d, name = path.rsplit('/', 1)
        return next((e for e in self.list_dir(d) if e['name'].upper() == name.upper()), None)

    def _clusters_needed(self, size):
        return max(1, math.ceil(size / self.cluster_bytes)) if size else 0

    def _update_entry(self, e, cluster, size):
        # dir_off 是目录内字节偏移（已经乘过 32），不要再乘一次
        lba = e['dir_lba'] + e['dir_off'] // self.bps
        sec_off = e['dir_off'] % self.bps
        b = bytearray(self.d.read_lba(lba))
        p16(b, sec_off + 26, cluster)
        p32(b, sec_off + 28, size)
        self.d.write_lba(lba, bytes(b))

    def replace_file(self, path, payload):
        e = self._find_entry(path)
        if e is None:
            raise SystemExit('文件不存在（新增请用 add）: ' + path)
        if e['attr'] & 0x10:
            raise SystemExit('目标是目录: ' + path)
        need = self._clusters_needed(len(payload))
        old = self.chain(e['cluster']) if e['cluster'] else []
        if need <= len(old) and need > 0:
            chain = old[:need]
            for c in chain:
                self.write_cluster(c, b'')
            for i, c in enumerate(chain):
                self.fat_set(c, chain[i + 1] if i + 1 < need else (0x0FFF if self.type == FAT12 else 0xFFFF))
            for c in old[need:]:
                self.fat_set(c, 0)
        else:
            chain = self.alloc_chain(need) if need else []
            for c in old:
                self.fat_set(c, 0)
        for i, c in enumerate(chain):
            chunk = payload[i * self.cluster_bytes:(i + 1) * self.cluster_bytes]
            self.write_cluster(c, chunk)
        self._update_entry(e, chain[0] if chain else 0, len(payload))
        return e['name']

    def add_file(self, path, payload):
        path = path.replace('\\', '/')
        if '/' in path:
            raise SystemExit('add 目前只支持根目录（子目录请先放进现有文件）')
        if self._find_entry(path) is not None:
            raise SystemExit('同名文件已存在，改用 put: ' + path)
        need = self._clusters_needed(len(payload))
        chain = self.alloc_chain(need) if need else []
        for i, c in enumerate(chain):
            self.write_cluster(c, payload[i * self.cluster_bytes:(i + 1) * self.cluster_bytes])
        # 找空目录项
        raw = self.d.read_lba(self.root_lba, self.root_sec)[:self.root_entries * 32]
        slot = None
        for i in range(0, len(raw), 32):
            if raw[i] in (0x00, 0xE5):
                slot = i
                break
        if slot is None:
            raise SystemExit('根目录已满')
        name, _, ext = path.upper().partition('.')
        ent = bytearray(32)
        ent[0:8] = name.encode('cp932', 'replace')[:8].ljust(8, b' ')
        ent[8:11] = ext.encode('cp932', 'replace')[:3].ljust(3, b' ')
        ent[11] = 0x20
        p16(ent, 26, chain[0] if chain else 0)
        p32(ent, 28, len(payload))
        lba = self.root_lba + slot // self.bps
        b = bytearray(self.d.read_lba(lba))
        o = slot % self.bps
        b[o:o + 32] = ent
        self.d.write_lba(lba, bytes(b))
        return path


def open_fat(path):
    d = Disk(path)
    return d, Fat(d)


def cmd_info(args):
    d = Disk(args.image)
    print('文件: %s' % d.path)
    print('容器: %-4s  扇区: %d 字节  逻辑扇区数: %d' % (d.kind, d.ss, d.total_sectors))
    if d.kind == 'd88':
        print('D88 介质类型: 0x%02X' % d.data[0x1C])
    print('容量: %.2f MB' % (sum(s[1] * s[3] for s in d.segments) / 1048576))
    try:
        f = Fat(d)
        print('文件系统: FAT%d  %d 字节/簇  簇数 %d  根目录项 %d'
              % (f.type, f.cluster_bytes, f.clusters, f.root_entries))
        files = list(f.walk())
        total = sum(e['size'] for _, e in files)
        print('文件: %d 个，合计 %.2f MB' % (len(files), total / 1048576))
    except SystemExit as e:
        print('文件系统: 无法解析为 FAT（%s）' % e)
        print('提示: 走 raw 路线，按字节槽位直接改。')


def cmd_ls(args):
    d, f = open_fat(args.image)
    rows = []
    for p, e in f.walk():
        rows.append(dict(path=p, size=e['size'], cluster=e['cluster'],
                         dir=bool(e['attr'] & 0x10)))
    if args.json:
        print(json.dumps(rows, ensure_ascii=False, indent=1))
    else:
        for r in rows:
            print('%9d  %s' % (r['size'], r['path']))
        print('--- 共 %d 个文件' % len(rows), file=sys.stderr)


def cmd_extract(args):
    d, f = open_fat(args.image)
    os.makedirs(args.outdir, exist_ok=True)
    n = 0
    for p, e in f.walk():
        dst = os.path.join(args.outdir, *p.split('/'))
        os.makedirs(os.path.dirname(dst) or '.', exist_ok=True)
        with open(dst, 'wb') as fh:
            fh.write(f.read_file(e))
        n += 1
    print('已导出 %d 个文件 -> %s' % (n, args.outdir))


def cmd_put(args):
    d, f = open_fat(args.image)
    with open(args.local, 'rb') as fh:
        payload = fh.read()
    name = f.replace_file(args.remote, payload)
    d.save(backup=not args.no_backup)
    print('已写回 %s（%d 字节）' % (name, len(payload)))


def cmd_add(args):
    d, f = open_fat(args.image)
    with open(args.local, 'rb') as fh:
        payload = fh.read()
    name = f.add_file(args.remote, payload)
    d.save(backup=not args.no_backup)
    print('已新增 %s（%d 字节）' % (name, len(payload)))


def cmd_cat(args):
    d, f = open_fat(args.image)
    e = f._find_entry(args.path)
    if e is None:
        raise SystemExit('不存在: ' + args.path)
    sys.stdout.buffer.write(f.read_file(e))


def main():
    ap = argparse.ArgumentParser(description='PC-98 磁盘镜像工具')
    sub = ap.add_subparsers(dest='cmd', required=True)

    p = sub.add_parser('info'); p.add_argument('image'); p.set_defaults(func=cmd_info)
    p = sub.add_parser('ls'); p.add_argument('image'); p.add_argument('--json', action='store_true'); p.set_defaults(func=cmd_ls)
    p = sub.add_parser('extract'); p.add_argument('image'); p.add_argument('outdir'); p.set_defaults(func=cmd_extract)
    p = sub.add_parser('put'); p.add_argument('image'); p.add_argument('local'); p.add_argument('remote')
    p.add_argument('--no-backup', action='store_true'); p.set_defaults(func=cmd_put)
    p = sub.add_parser('add'); p.add_argument('image'); p.add_argument('local'); p.add_argument('remote')
    p.add_argument('--no-backup', action='store_true'); p.set_defaults(func=cmd_add)
    p = sub.add_parser('cat'); p.add_argument('image'); p.add_argument('path'); p.set_defaults(func=cmd_cat)

    args = ap.parse_args()
    args.func(args)


if __name__ == '__main__':
    main()

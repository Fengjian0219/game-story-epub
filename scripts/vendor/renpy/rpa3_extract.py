# -*- coding: utf-8 -*-
"""
RPA-3.0 归档抽取器（Ren'Py 7.x 实测）。
自动兼容两种格式：
  * 标准格式：索引中 offset/length 为明文，数据直接读。
  * 混淆格式：offset/length 被 ^= key（常见 0x42424242），但文件数据为明文。
用法：
  python rpa3_extract.py <xxx.rpa> <outdir> [prefix1 prefix2 ...]
不传 prefix = 全量抽取（大归档慎用）。
"""
import sys, os, zlib, pickle, struct

def iter_entries(path):
    with open(path, 'rb') as f:
        first = f.readline()
        parts = first.strip().split()
        offset = int(parts[1], 16)
        key = int(parts[2], 16)
        f.seek(offset)
        blob = f.read()
    try:
        idx = pickle.loads(zlib.decompress(blob), encoding='bytes')
    except TypeError:
        idx = pickle.loads(zlib.decompress(blob))
    if isinstance(idx, dict):
        items = list(idx.items())
    else:
        items = idx
    for k, info in items:
        name = k.decode('utf-8', 'replace') if isinstance(k, bytes) else k
        entry = info[0] if isinstance(info[0], (list, tuple)) else info
        off, ln, prefix = entry[0], entry[1], entry[2] if len(entry) > 2 else b''
        yield f, key, name, off, ln, prefix

def main():
    if len(sys.argv) < 3:
        print('usage: rpa3_extract.py <xxx.rpa> <outdir> [prefix...]')
        sys.exit(1)
    rpa, outdir = sys.argv[1], sys.argv[2]
    wanted = sys.argv[3:]
    n = 0
    for f, key, name, off, ln, prefix in iter_entries(rpa):
        if wanted and not any(name.startswith(w) or w in name for w in wanted):
            continue
        # 尝试标准（明文）offset；若明显越界则 XOR 解密
        f.seek(0, 2)
        size = f.tell()
        o1, l1 = off, ln
        if not (0 <= o1 < size) or o1 + l1 > size + 16:
            o1, l1 = off ^ key, ln ^ key
        if not (0 <= o1 < size) or o1 + l1 > size + 16:
            print('  SKIP(out-of-range) %s off=%d len=%d' % (name, o1, l1))
            continue
        f.seek(o1)
        data = f.read(l1)
        if isinstance(prefix, str):
            prefix = prefix.encode('utf-8', 'replace')
        data = prefix + data
        dst = os.path.join(outdir, name)
        d = os.path.dirname(dst)
        if d and not os.path.isdir(d):
            os.makedirs(d)
        with open(dst, 'wb') as o:
            o.write(data)
        n += 1
        print('OK %-40s %8d' % (name, len(data)))
    print('extracted %d files' % n)

if __name__ == '__main__':
    main()

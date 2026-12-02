# -*- coding: utf-8 -*-
"""
RPA 归档读写（Ren'Py 2.0 / 3.0 实测，见 references/rpa-format.md）。

  python rpa_archive.py list   <a.rpa> [--filter 子串]
  python rpa_archive.py unpack <a.rpa> -o <dir> [--only 前缀 ...]
  python rpa_archive.py pack   <dir> -o <b.rpa> [--template a.rpa] [--changed-only]
  python rpa_archive.py verify <a.rpa> <b.rpa>

格式来自 Ren'Py 自己的写入实现（launcher/game/archiver.rpy）与读取实现
（renpy/loader.py 的 RPAv3ArchiveHandler），不是猜的：

  头部  "RPA-3.0 %016x %08x\n"   索引偏移、key（官方固定 0x42424242）
  数据  每个条目前写 b"Made with Ren'Py." 再写原始字节
  索引  {名字: [(偏移 ^ key, 长度 ^ key, 前缀)]}  → pickle(protocol 2) → zlib

必须用 protocol 2：Ren'Py 7.x 是 Python 2，读不了 protocol 3+ 的 pickle
（renpy/compat/pickle.py 里直接写着 `PROTOCOL = 2  # Can be loaded on Python 2 and Python 3`）。
"""
import os
import pickle
import struct
import sys
import zlib
import hashlib

PAD = b"Made with Ren'Py."       # 官方便于人工识别的固定填充，16 字节
KEY = 0x42424242                 # 官方固定 key（不是为了保密，只是不让人一眼看懂）


# ----------------------------------------------------------------- 读

def _read_index(f):
    """返回 (items, size)。items = [(name, offset, length, prefix)]，均已解密。"""
    f.seek(0, 2)
    size = f.tell()
    f.seek(0)
    head = f.readline()
    if not head.startswith(b"RPA-"):
        raise SystemExit("不是 RPA 归档（头部为 %r）" % head[:16])
    parts = head.split()
    ver = parts[0].decode("ascii", "replace")

    if ver.startswith("RPA-3.2"):
        raise SystemExit("RPA-3.2 暂不支持（索引多一段前缀表），请用 rpatool 处理。")

    idx_off = int(parts[1], 16)
    key = int(parts[2], 16) if len(parts) > 2 else 0

    f.seek(idx_off)
    try:
        raw = pickle.loads(zlib.decompress(f.read()), encoding="bytes")
    except TypeError:                      # Python 2 pickle 之外的情况
        f.seek(idx_off)
        raw = pickle.loads(zlib.decompress(f.read()))

    items = []
    for k, v in raw.items():
        name = k.decode("utf-8", "replace") if isinstance(k, bytes) else k
        for ent in (v if isinstance(v, list) else [v]):
            if len(ent) == 2:
                off, ln = ent
                prefix = b""
            else:
                off, ln, prefix = ent
            if isinstance(prefix, str):
                prefix = prefix.encode("latin-1")
            if ver.startswith("RPA-3"):
                off ^= key
                ln ^= key
            items.append((name, off, ln, prefix or b""))

    for name, off, ln, _p in items:
        if not (0 <= off <= size) or off + ln > size:
            raise SystemExit("索引越界（%s off=%d len=%d size=%d）—— "
                             "可能是未支持的混淆格式，已中止以免写坏数据"
                             % (name, off, ln, size))
    return items, size


def open_rpa(path):
    f = open(path, "rb")
    items, size = _read_index(f)
    return f, items, size


def read_entry(f, off, ln, prefix=b""):
    f.seek(off)
    return prefix + f.read(ln)


# ----------------------------------------------------------------- 写

def build_rpa(entries, level=9):
    """entries: [(name, data_bytes)] -> 完整归档 bytes。

    结构照抄官方 archiver：头部占位 34 字节、每条目前置 PAD、索引
    用 pickle protocol 2 序列化再 zlib 压缩。
    """
    out = bytearray(b"RPA-3.0 XXXXXXXXXXXXXXXX XXXXXXXX\n")   # 34 字节占位
    index = {}
    for name, data in entries:
        out += PAD
        off = len(out)
        out += data
        index[name] = [(off ^ KEY, len(data) ^ KEY, b"")]

    idx_off = len(out)
    out += zlib.compress(pickle.dumps(index, 2), level)
    out[0:34] = b"RPA-3.0 %016x %08x\n" % (idx_off, KEY)
    return bytes(out)


# ----------------------------------------------------------------- 命令

def cmd_list(args):
    f, items, size = open_rpa(args.rpa)
    hit = [i for i in items if not args.filter or args.filter.lower() in i[0].lower()]
    total = sum(i[2] for i in hit)
    print("%s（%s，%d 条）" % (args.rpa, human(size), len(items)))
    for name, off, ln, _p in hit[: args.limit]:
        print("  %9s  %s" % (human(ln), name))
    if len(hit) > args.limit:
        print("  …… 另有 %d 条" % (len(hit) - args.limit))
    if args.filter:
        print("过滤后 %d 条，合计 %s" % (len(hit), human(total)))
    f.close()
    return 0


def cmd_unpack(args):
    f, items, _size = open_rpa(args.rpa)
    n = skipped = 0
    for name, off, ln, prefix in items:
        if args.only and not any(name.startswith(p) or p in name for p in args.only):
            continue
        # 归档内路径一律用 /；写到磁盘时转成系统分隔符
        rel = name.replace("/", os.sep).replace("\\", os.sep)
        dst = os.path.join(args.out, rel)
        # 防目录穿越
        root = os.path.abspath(args.out)
        if not os.path.abspath(dst).startswith(root + os.sep):
            print("  !! 跳过可疑路径 %s" % name)
            skipped += 1
            continue
        d = os.path.dirname(dst)
        if d and not os.path.isdir(d):
            os.makedirs(d)
        with open(dst, "wb") as o:
            o.write(read_entry(f, off, ln, prefix))
        n += 1
    f.close()
    print("解出 %d 个文件 -> %s%s" % (n, args.out, ("，跳过 %d" % skipped) if skipped else ""))
    return 0


def collect(root):
    out = []
    for dirpath, _dirs, files in os.walk(root):
        for fn in files:
            ap = os.path.join(dirpath, fn)
            rel = os.path.relpath(ap, root).replace(os.sep, "/")
            out.append((rel, ap))
    out.sort()
    return out


def cmd_pack(args):
    files = collect(args.dir)
    if not files:
        raise SystemExit("目录里没有文件：%s" % args.dir)

    # 补丁归档的产物若落在打包目录里，别把它自己打进去
    files = [(rel, ap) for rel, ap in files
             if not (args.out and os.path.abspath(ap) == os.path.abspath(args.out))]

    tmpl = {}
    tfile = None
    if args.template:
        tfile, titems, _ = open_rpa(args.template)
        for name, off, ln, prefix in titems:
            tmpl[name] = (off, ln, prefix)

    entries = []
    replaced = added = kept = skipped = 0
    have = {rel: ap for rel, ap in files}

    for name, (off, ln, prefix) in tmpl.items():
        if name in have:
            data = open(have[name], "rb").read()
            old = read_entry(tfile, off, ln, prefix)
            if args.changed_only and data == old:
                skipped += 1
                continue
            entries.append((name, data))
            replaced += 1
            have.pop(name)
        elif not args.changed_only:
            # 模板里有、目录里没给：原样搬移，保证产物仍是完整可玩的归档
            entries.append((name, read_entry(tfile, off, ln, prefix)))
            kept += 1

    for name, ap in sorted(have.items()):
        if args.template_only:
            # 补丁场景：目录里往往还有 .rpy 源码、原版别的 rpa、存档等，
            # 这些不属于本归档，绝不能塞进来（实测曾把 270MB 的 images.rpa 打成一条）
            skipped += 1
            continue
        entries.append((name, open(ap, "rb").read()))
        added += 1

    if tfile:
        tfile.close()
    if not entries:
        raise SystemExit("没有任何条目可写（--changed-only 时说明目录与原归档完全一致）")

    blob = build_rpa(entries)
    with open(args.out, "wb") as o:
        o.write(blob)
    print("打包完成：%s（%s，%d 条）" % (args.out, human(len(blob)), len(entries)))
    if args.template:
        print("  替换 %d / 原样搬移 %d / 新增 %d / 未改动跳过 %d"
              % (replaced, kept, added, skipped))
    return 0


def cmd_verify(args):
    fa, ia, _ = open_rpa(args.a)
    fb, ib, _ = open_rpa(args.b)
    ma = {n: (o, l, p) for n, o, l, p in ia}
    mb = {n: (o, l, p) for n, o, l, p in ib}
    only_a = sorted(set(ma) - set(mb))
    only_b = sorted(set(mb) - set(ma))
    changed = []
    for n in sorted(set(ma) & set(mb)):
        if read_entry(fa, *ma[n]) != read_entry(fb, *mb[n]):
            changed.append(n)
    print("A：%d 条 / B：%d 条" % (len(ma), len(mb)))
    for label, lst in (("仅 A 有", only_a), ("仅 B 有", only_b), ("内容不同", changed)):
        if lst:
            print("  %s：%d 条  %s" % (label, len(lst), lst[:5]))
    ok = not (only_a or only_b or changed)
    print("  结论：%s" % ("两条归档逐条内容一致" if ok else "存在差异（见上）"))
    fa.close()
    fb.close()
    return 0 if ok else 1


def human(n):
    for unit in ("B", "KB", "MB", "GB"):
        if n < 1024 or unit == "GB":
            return "%.1f %s" % (n, unit) if unit != "B" else "%d B" % n
        n /= 1024.0


def main():
    import argparse
    p = argparse.ArgumentParser(description="Ren'Py RPA 归档读写（标准库实现）")
    sub = p.add_subparsers(dest="cmd")

    s = sub.add_parser("list", help="列条目")
    s.add_argument("rpa")
    s.add_argument("--filter", default="")
    s.add_argument("--limit", type=int, default=40)
    s.set_defaults(func=cmd_list)

    s = sub.add_parser("unpack", help="解包")
    s.add_argument("rpa")
    s.add_argument("-o", "--out", required=True)
    s.add_argument("--only", nargs="*", default=[], help="只解这些前缀/包含子串的条目")
    s.set_defaults(func=cmd_unpack)

    s = sub.add_parser("pack", help="打包")
    s.add_argument("dir")
    s.add_argument("-o", "--out", required=True)
    s.add_argument("--template", default="", help="以原归档为模板：同名替换、其余原样搬移")
    s.add_argument("--changed-only", action="store_true",
                   help="只写与模板内容不同的条目（做小体量补丁用）")
    s.add_argument("--template-only", action="store_true",
                   help="目录里多出来的文件一律不写（做补丁场景必加）")
    s.set_defaults(func=cmd_pack)

    s = sub.add_parser("verify", help="逐条比对两个归档")
    s.add_argument("a")
    s.add_argument("b")
    s.set_defaults(func=cmd_verify)

    args = p.parse_args()
    if not getattr(args, "func", None):
        p.print_help()
        return 1
    return args.func(args) or 0


if __name__ == "__main__":
    sys.exit(main())

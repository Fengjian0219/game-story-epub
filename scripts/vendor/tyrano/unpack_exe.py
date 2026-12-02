# -*- coding: utf-8 -*-
"""拆开 nw.js / TyranoBuilder 打包的 .exe（PE 头 + 追加 ZIP）。

默认纯 Python（无需外部工具，实测与 GARbro 产物字节级一致），
--engine garbro 可改用 Translator++ 自带的 GARbro.Console.exe 交叉验证。

用法:
  python unpack_exe.py <GAME_EXE> <OUT_DIR> [--engine auto|python|garbro]
  python unpack_exe.py <GAME_EXE> <OUT_DIR> --engine garbro \
      --garbro "<Translator++>/www/addons/aec/bin/GARbro-cli/GARbro.Console.exe"

输出 OUT_DIR/ 为干净原始资源（game_orig），并打印校验结果。
另写 OUT_DIR.parent/_pe_meta.json 记录 PE 长度与 zip 起点，供 make_patch.py 使用。
"""
import argparse
import json
import os
import struct
import subprocess
import sys
import zipfile

REQUIRED_TOP = ["index.html", "package.json", "tyrano", "data"]


def probe_entries(path):
    """只读中央目录，返回 {条目名: (crc32, 原始大小)}；不是 nw.js 内嵌 zip 时返回 None。"""
    try:
        size = os.path.getsize(path)
        with open(path, "rb") as f:
            f.seek(max(0, size - 66000))
            tail = f.read()
            i = tail.rfind(b"PK\x05\x06")
            if i < 0:
                return None
            cnt = struct.unpack("<H", tail[i + 10:i + 12])[0]
            cdsize = struct.unpack("<I", tail[i + 12:i + 16])[0]
            cdoff = struct.unpack("<I", tail[i + 16:i + 20])[0]
            eocd = (size - len(tail)) + i
            cd_abs = eocd - cdsize
            if cd_abs <= 0 or cdsize <= 0 or cd_abs - cdoff <= 0 or cdsize > (64 << 20) or cnt == 0:
                return None
            f.seek(cd_abs)
            cd = f.read(cdsize)
    except OSError:
        return None
    if len(cd) != cdsize:
        return None
    out = {}
    p = 0
    for _ in range(cnt):
        if cd[p:p + 4] != b"PK\x01\x02":
            return None
        try:
            crc, cs, us, nl, el, cl = struct.unpack("<IIIHHH", cd[p + 16:p + 34])
        except struct.error:
            return None
        if p + 46 + nl > len(cd):
            return None
        out[cd[p + 46:p + 46 + nl].decode("utf-8", "replace")] = (crc, us)
        p += 46 + nl + el + cl
    return out or None


def find_exe(path):
    """若传文件直接返回；传目录则按「内嵌 zip + 含 .ks 剧本」的内容指纹挑。

    **不看文件名**：日文名、GBK 乱码名、玩家改过的名字都能正常识别。
    排除我们产出的 *_chs.exe；候选多于一个时按 package.json / .ks 数量排序。
    """
    if os.path.isfile(path):
        return path
    hits = []
    for root, _dirs, files in os.walk(path):
        for f in files:
            if not f.lower().endswith(".exe") or f.lower().endswith("_chs.exe"):
                continue
            p = os.path.join(root, f)
            try:
                if os.path.getsize(p) < 50_000_000:
                    continue
            except OSError:
                continue
            ent = probe_entries(p)
            if not ent:
                continue
            ks = sum(1 for n in ent if n.lower().endswith(".ks"))
            if ks == 0:
                continue                      # 没有剧本，不是 TyranoBuilder 游戏
            hits.append((1 if "package.json" in ent else 0, ks,
                         os.path.getsize(p), p))
    if not hits:
        raise SystemExit(
            "未找到 nw.js/TyranoBuilder 游戏 exe（>50MB 且内嵌 zip 里有 .ks）: " + path)
    hits.sort(reverse=True)
    if len(hits) > 1:
        print("  发现 %d 个候选，按剧本数量选取：" % len(hits))
        for has_pkg, ks, size, p in hits[:4]:
            print("    %7.1f MB  .ks=%-3d %s" % (size / 2 ** 20, ks, os.path.basename(p)))
    return hits[0][3]


def pe_and_zip_start(path):
    """用 EOCD 反推 zip 起点，返回 (PE 字节数, zip 起始偏移)。"""
    size = os.path.getsize(path)
    with open(path, "rb") as f:
        f.seek(max(0, size - 2048))
        tail = f.read()
        base = max(0, size - 2048)
        i = tail.rfind(b"PK\x05\x06")
        if i < 0:
            raise SystemExit("未找到 zip EOCD，可能不是 nw.js 追加 zip 打包")
        e = base + i
        d = tail[i:i + 22]
        cds = struct.unpack("<I", d[12:16])[0]
        cdo = struct.unpack("<I", d[16:20])[0]
        start = e - cdo - cds
        if start <= 0 or start >= size:
            raise SystemExit("zip 起点计算异常: %d" % start)
        return start, start


def unpack_python(exe, out):
    os.makedirs(out, exist_ok=True)
    with zipfile.ZipFile(exe) as z:
        names = z.namelist()
        z.extractall(out)
    return names


def unpack_garbro(exe, out, garbro):
    if not garbro or not os.path.isfile(garbro):
        raise SystemExit("需指定有效的 --garbro 路径（GARbro.Console.exe）")
    os.makedirs(out, exist_ok=True)
    cwd = os.path.dirname(garbro)
    # 先识别类型，应为 ZIP
    r = subprocess.run([garbro, "i", exe], cwd=cwd,
                       capture_output=True, text=True, encoding="utf-8", errors="replace")
    ftype = (r.stdout or "").strip()
    print("  GARbro 识别:", ftype)
    if "ZIP" not in ftype.upper():
        print("  ! 非 ZIP，仍尝试解包")
    r = subprocess.run([garbro, "x", "-y", "-o", out, exe], cwd=cwd,
                       capture_output=True, text=True, encoding="utf-8", errors="replace")
    if r.returncode != 0 or "All OK" not in (r.stdout or ""):
        print((r.stdout or "")[-1500:])
        print((r.stderr or "")[-800:])
        raise SystemExit("GARbro 解包失败")
    return None


def verify(out, names):
    top = set(os.listdir(out))
    miss = [x for x in REQUIRED_TOP if x not in top]
    ks = []
    for root, _d, fs in os.walk(out):
        ks += [os.path.join(root, f) for f in fs if f.lower().endswith(".ks")]
    total = sum(len(fs) for _r, _d, fs in os.walk(out))
    print("  文件数: %d | .ks 数: %d" % (total, len(ks)))
    if names:
        print("  zip 条目: %d（含目录项）" % len(names))
    if miss:
        print("  ! 缺少顶层:", miss)
    else:
        print("  顶层齐全: index.html / package.json / tyrano / data")
    return not miss and len(ks) > 0


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("exe")
    ap.add_argument("out")
    ap.add_argument("--engine", default="auto", choices=["auto", "python", "garbro"])
    ap.add_argument("--garbro", default=os.environ.get("GARBro_EXE", ""))
    a = ap.parse_args()

    exe = find_exe(a.exe)
    print("目标 exe:", exe, "%.1f MB" % (os.path.getsize(exe) / 2 ** 20))
    pe_len, zstart = pe_and_zip_start(exe)
    print("PE 长度 = zip 起点: %d 字节" % pe_len)

    engine = a.engine
    if engine == "auto":
        engine = "python"
    print("拆包引擎:", engine)
    names = (unpack_python(exe, a.out) if engine == "python"
             else unpack_garbro(exe, a.out, a.garbro))

    ok = verify(a.out, names)
    meta = {"exe": os.path.abspath(exe), "pe_len": pe_len, "zip_start": zstart}
    mp = os.path.join(os.path.dirname(os.path.abspath(a.out)), "_pe_meta.json")
    json.dump(meta, open(mp, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    print("元数据:", mp)
    if not ok:
        raise SystemExit("校验未通过，检查拆包结果")
    print("拆包完成 ->", os.path.abspath(a.out))


if __name__ == "__main__":
    main()

# -*- coding: utf-8 -*-
r"""YU-RIS 视觉小说简体中文补丁生成器（全自动，不依赖 Translator++ 界面）。

流程（与原 Translator++ yurisParser 插件同构，但全部脚本化）:
  1. 扫描游戏目录 -> 找出 exe / 含 .ybn 的 ypf / 引擎版本
  2. ypf-repacker -e 解包
  3. 合并各分包 ybn（加前缀）-> VNTextPatch extractlocal 导出文本 JSON
  4. 用译文库（--trans）或机翻（--mt）回填 message / name
  5. VNTextPatch insertlocal 生成 ybn + sjis_ext.bin
  6. 二选一交付：
       --mode patch  只把改动过的 ybn 封成 update<N>.ypf（推荐，不动原包）
       --mode repack 覆盖原 ypf 重新封装
  7. 输出 sjis_ext.bin + d3d9.dll（免转区），可选 --install 直接写回游戏

用法:
  python yuris_patch.py all --game "D:\Game\data" --trans tm.jsonl --out dist
  python yuris_patch.py all --game "D:\Game\data" --trans tm.jsonl --out dist --install
  分步: scan / unpack / extract / fill / apply / pack / install / verify

译文库格式（--trans，可多种混用）:
  *.jsonl  {"src": "日文", "zh": "中文"}
  *.json   [{"src":..,"zh":..}] 或 {"日文":"中文"}
  *.txt    每行 日文<TAB>中文
"""
import os, sys, json, re, glob, shutil, struct, subprocess, argparse, hashlib, collections, tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
SKILL_ROOT = os.path.dirname(HERE)          # skill 根目录（scripts 的上一级）

BIN_SEARCH = [
    os.path.join(SKILL_ROOT, "assets", "bin"),
    os.path.join(HERE, "..", "work", "vendor"),
    os.environ.get("VNTEXTPATCH_BIN", ""),
]

# YU-RIS 文本里出现的引擎控制转义，翻译时必须原样保留
ESC_RE = re.compile(r"\\.")
FONT_RE = re.compile(r"^[\sＭMＳS]*(ゴシック|明朝|Gothic|Mincho)", re.I)
ALIAS_RE = re.compile(r"^.{0,2}＠$")


def is_font(s):
    """只把「整串就是一个字体名」的行当字体名，避免误伤「明朝も清々しく…」这类台词"""
    return len(s) <= 20 and bool(FONT_RE.match(s))


# ---------------------------------------------------------------- 基础工具
def w(p):
    """Windows 风格绝对路径（外部 exe 只认反斜杠）"""
    return os.path.abspath(p).replace("/", "\\")


def run(cmd, **kw):
    kw.setdefault("capture_output", True)
    kw.setdefault("errors", "replace")
    return subprocess.run(cmd, **kw)


def sha16(p):
    return hashlib.sha256(open(p, "rb").read()).hexdigest()[:16]


def find_bin():
    """定位 VNTextPatch.exe / d3d9.dll / ypf-repacker.exe"""
    res = {}
    for base in BIN_SEARCH:
        if not os.path.isdir(base):
            continue
        vnt = os.path.join(base, "VNTextPatch", "VNTextPatch.exe")
        if not os.path.exists(vnt):
            # 兼容把三个 exe 平铺在同一目录的情况
            vnt = os.path.join(base, "VNTextPatch.exe")
        proxy = os.path.join(base, "VNTextProxy", "d3d9.dll")
        if not os.path.exists(proxy):
            proxy = os.path.join(base, "d3d9.dll")
        rep = os.path.join(base, "ypf-repacker", "ypf-repacker.exe")
        if not os.path.exists(rep):
            rep = os.path.join(base, "ypf-repacker.exe")
        for k, v in (("vnt", vnt), ("proxy", proxy), ("repacker", rep)):
            if k not in res and os.path.exists(v):
                res[k] = v
    # 最后兜底：老路径
    if "repacker" not in res:
        p = os.environ.get("YPF_REPACKER", "")
        if os.path.exists(p):
            res["repacker"] = p
    miss = [k for k in ("vnt", "proxy", "repacker") if k not in res]
    if miss:
        sys.exit("缺少依赖 %s，请把 VNTextPatch / VNTextProxy / ypf-repacker 放到 %s"
                 % (miss, os.path.join(SKILL_ROOT, "assets", "bin")))
    return res


def pe_version(exe):
    """读 PE 的 FileVersion，YU-RIS 这里就是引擎版本（如 0.476）"""
    try:
        d = open(exe, "rb").read()
        e = struct.unpack("<I", d[0x3C:0x40])[0]
        nsec = struct.unpack("<H", d[e + 6:e + 8])[0]
        optsz = struct.unpack("<H", d[e + 20:e + 22])[0]
        opt = e + 24
        magic = struct.unpack("<H", d[opt:opt + 2])[0]
        ddir = opt + (112 if magic == 0x20B else 96)
        rsr = struct.unpack("<I", d[ddir + 16:ddir + 20])[0]
        if not rsr:
            return None
        # 遍历资源目录找 RT_VERSION(16)
        sec = None
        for i in range(nsec):
            o = e + 24 + optsz + i * 40
            name = d[o:o + 8].rstrip(b"\0")
            vsz = struct.unpack("<I", d[o + 8:o + 12])[0]
            va = struct.unpack("<I", d[o + 12:o + 16])[0]
            vr = struct.unpack("<I", d[o + 20:o + 24])[0]
            if va <= rsr < va + max(vsz, vr):
                sec = (va, o + 20)
                break
        if not sec:
            return None
        raw = struct.unpack("<I", d[sec[1]:sec[1] + 4])[0]
        base_off = rsr - sec[0] + raw

        def walk(off, level):
            named, ids = struct.unpack("<HH", d[base_off + off + 12:base_off + off + 16])
            cnt = named + ids
            p = base_off + off + 16
            for _ in range(cnt):
                nid, doff = struct.unpack("<II", d[p:p + 8])
                p += 8
                if level == 0:
                    if nid != 16:
                        continue
                    r = walk(doff, 1)
                    if r is not None:
                        return r
                elif level == 1:
                    r = walk(doff, 2)
                    if r is not None:
                        return r
                else:
                    data_off, data_len = struct.unpack("<II", d[base_off + doff:base_off + doff + 8])
                    return base_off + data_off
            return None

        off = walk(0, 0)
        if off is None:
            return None
        # VS_VERSIONINFO 里找 FileVersion 的 UTF-16 串
        blob = d[off:off + 4096]
        for key in ("FileVersion", "ProductVersion"):
            i = blob.find(key.encode("utf-16-le"))
            if i < 0:
                continue
            seg = blob[i:i + 200]
            m = re.search(rb"((?:\d\.){1,3}\d)", seg.decode("utf-16-le", "ignore").encode("latin-1"))
            if m:
                return m.group(1).decode()
        txt = blob.decode("utf-16-le", "ignore")
        m = re.search(r"\d\.\d+", txt)
        return m.group(0) if m else None
    except Exception:
        return None


def load_trans(paths):
    m = {}

    def put(k, v):
        k = (k or "").strip()
        v = (v or "").strip()
        if k and v and k != v:
            m.setdefault(k, v)

    for path in paths:
        if not path or not os.path.exists(path):
            print("!! 译文文件不存在:", path)
            continue
        low = path.lower()
        if low.endswith(".jsonl"):
            for ln in open(path, encoding="utf-8"):
                try:
                    o = json.loads(ln)
                except Exception:
                    continue
                put(o.get("src") or o.get("jp"), o.get("zh") or o.get("cn"))
        elif low.endswith(".json"):
            d = json.load(open(path, encoding="utf-8"))
            if isinstance(d, dict):
                for k, v in d.items():
                    if isinstance(v, str):
                        put(k, v)
            else:
                for o in d:
                    if isinstance(o, dict):
                        put(o.get("src") or o.get("jp"), o.get("zh") or o.get("cn"))
        else:
            for ln in open(path, encoding="utf-8", errors="replace"):
                ln = ln.rstrip("\r\n")
                if not ln or ln.startswith("#") or "\t" not in ln:
                    continue
                k, v = ln.split("\t", 1)
                put(k, v)
    return m


def norm_key(s):
    """匹配用的归一化：去掉控制转义与首尾空白"""
    return ESC_RE.sub("", s).strip()


def strip_ruby(s):
    """去掉 ≪漢字／よみ≫ 注音标记：保留汉字，丢掉日文读音。
    挂在句末/标点后的孤立标记整段删除（那是原句尾的注释，中文里没位置放）。"""
    s = re.sub(u"[。、！？…」』]\\s*≪[^≫]*≫", lambda m: m.group(0)[0], s)
    s = re.sub(u"≪([^≫／]*)(?:／[^≫]*)?≫", lambda m: m.group(1), s)
    return s


def esc_suffix(s):
    m = re.search(r"(\\.[\s]*)+$", s)
    return m.group(0) if m else ""


def restore_esc(jp, zh):
    """清洗译文里的控制码。

    坑（实测 0.480/0.493）：原文 opcode ``\\c`` 是清屏/等待控制指令，
    不是应显示的文本。VNTextPatch 导出时把它表示为 ``\\c``，但 insertlocal
    会按基底 ybn 自动保留该 opcode；若译文 message 里再写 ``\\c``，
    它会被当成字面文本写进字符串池 → 游戏句末显示可见 ``\\c``，
    履历滚动退化成一次一段。因此译文里的 ``\\c`` 一律删除，不从原文补回。
    """
    src_e = ESC_RE.findall(jp)
    if src_e and ESC_RE.findall(zh) == src_e:
        z = strip_ruby(zh)
    else:
        z = strip_ruby(ESC_RE.sub("", zh))
        sfx = esc_suffix(jp)
        if sfx and not z.endswith(sfx.strip()):
            z += sfx
    # 只删 \c：原版 opcode 由 insertlocal 从基底 ybn 保留，译文里的是多余字面量
    z = z.replace("\\c", "")
    # 译文库常把尾部 \r\n strip 掉，这里按原文补齐（或删去多余的）
    if jp.endswith("\r\n") and not z.endswith("\r\n"):
        z = z.rstrip("\r\n") + "\r\n"
    elif jp.endswith("\n") and not jp.endswith("\r\n") and not z.endswith("\n"):
        z = z.rstrip("\r\n") + "\n"
    elif not jp.endswith(("\r\n", "\n")):
        z = z.rstrip("\r\n")
    return z


# ---------------------------------------------------------------- MT 后端
def mt_batch(lines, backend, glossary=None):
    """把日文批量翻成中文。返回 {日文: 中文}"""
    if not lines or backend in (None, "", "none"):
        return {}
    import urllib.request
    sys_prompt = ("你是资深日文游戏本地化译者。把用户给出的每一行日文翻译成简体中文，"
                  "保持口语自然、保留人名与语气。只输出译文，一行对一行，不要编号、不要解释。")
    if glossary:
        sys_prompt += "\n术语对照（必须遵守）：" + "；".join("%s=%s" % kv for kv in glossary.items())
    payload = "\n".join(lines)
    if backend == "sf":
        url = "https://api.siliconflow.cn/v1/chat/completions"
        key = os.environ.get("SF_API_KEY", "")
        model = os.environ.get("SF_MODEL", "tencent/Hunyuan-MT-7B")
    else:
        url = os.environ.get("SAKURA_API", "https://sakura-share.one/v1/chat/completions")
        key = os.environ.get("SAKURA_KEY", "")
        model = os.environ.get("SAKURA_MODEL", "sakura-14b-qwen2.5")
    body = json.dumps({"model": model, "temperature": 0.3, "max_tokens": 4096,
                       "messages": [{"role": "system", "content": sys_prompt},
                                    {"role": "user", "content": payload}]}).encode()
    req = urllib.request.Request(url, data=body, headers={
        "Content-Type": "application/json", "Authorization": "Bearer " + key})
    try:
        with urllib.request.urlopen(req, timeout=180) as r:
            txt = json.loads(r.read().decode())["choices"][0]["message"]["content"]
    except Exception as e:
        print("!! MT 失败:", e)
        return {}
    out = [x.strip() for x in txt.replace("\r", "").split("\n") if x.strip()]
    if len(out) != len(lines):
        print("!! MT 行数不匹配 %d vs %d，跳过本批" % (len(out), len(lines)))
        return {}
    return dict(zip(lines, out))


# ---------------------------------------------------------------- 主流程
class Job:
    def __init__(self, a):
        self.a = a
        self.game = os.path.abspath(a.game)
        self.out = os.path.abspath(a.out)
        self.work = os.path.join(self.out, "_work")
        self.bin = find_bin()
        # ypf-repacker 会在 cwd 落一个 ypfversion.txt，指到临时目录避免污染
        self.tmp = tempfile.mkdtemp(prefix="yuris_cn_")

    # -- 1. 扫描
    def scan(self):
        a = self.a
        BAD = ("unins", "_chs", "setup", "config", "install", "エンジン設定", "設定", "卸载")
        gy = [f for f in glob.glob(os.path.join(self.game, "*.exe"))
              if not any(b in os.path.basename(f).lower() for b in BAD)]
        exe = a.exe
        if exe:
            exe = os.path.abspath(exe)
        else:
            cand = []
            for f in gy:
                v = pe_version(f)
                ok = bool(v and re.match(r"^0\.\d+", v))
                cand.append((0 if ok else 1, -os.path.getsize(f), f))
            cand.sort()
            exe = cand[0][2] if cand else None
        if not exe:
            sys.exit("游戏目录里没有 exe: " + self.game)
        self.exe = exe
        self.game = os.path.dirname(exe)

        # 引擎版本：exe 版本号 -> ypf 头 -> 参数
        ver = pe_version(exe)
        self.version = a.version or (ver if ver and re.match(r"^0\.\d+", ver) else None)

        # 找出所有含 .ybn 的 ypf
        ypfs = a.ypf or self._discover_ypf(self.game)
        if not ypfs:
            sys.exit("没找到含脚本(ybn)的 ypf")
        self.ypfs = [os.path.abspath(p) for p in ypfs]
        if not self.version:
            self.version = self._ypf_version(self.ypfs[0]) or "0.476"
        print("exe      :", self.exe)
        print("engine   :", self.version)
        for p in self.ypfs:
            print("script   :", os.path.relpath(p, self.game))

    def _ypf_list(self, ypf):
        r = run([self.bin["repacker"], "-p", w(ypf)], cwd=self.tmp)
        txt = (r.stdout or b"").decode("gbk", "replace") if isinstance(r.stdout, bytes) else (r.stdout or "")
        return re.findall(r"Filename:\s*(.+)", txt)

    def _discover_ypf(self, root):
        # 自己上一次生成的补丁包要排除，否则重复叠加
        mine = set()
        mk = os.path.join(root, "yuris_patch_files.json")
        if os.path.exists(mk):
            try:
                mine = {os.path.abspath(os.path.join(root, x)) for x in
                        json.load(open(mk, encoding="utf-8"))}
            except Exception:
                mine = set()
        packs = []
        for p in glob.glob(os.path.join(root, "**", "*.ypf"), recursive=True):
            if os.path.abspath(p) in mine:
                continue
            names = self._ypf_list(p)
            if names and any(n.strip().lower().endswith(".ybn") for n in names):
                packs.append((p, names))
        # marker 丢失（游戏重装/清理过）时，靠内容形态识别自己生成的补丁包：
        # 纯 ybn 且是主包 ybn 的真子集。原生 update 包通常含 CG/音效等非 ybn 资源。
        main = set()
        for p, ns in packs:
            if os.path.basename(p).lower().startswith("ysbin"):
                main |= {n.strip().split("\\")[-1].lower() for n in ns
                         if n.strip().lower().endswith(".ybn")}
        if main:
            kept = []
            for p, ns in packs:
                if (os.path.basename(p).lower().startswith("update")
                        and os.path.abspath(p) not in mine):
                    es = [n.strip() for n in ns]
                    yb = {n.split("\\")[-1].lower() for n in es if n.lower().endswith(".ybn")}
                    if yb and len(es) == len(yb) and yb < main:
                        print("跳过自制补丁包:", os.path.basename(p))
                        continue
                kept.append((p, ns))
            packs = kept
        # 同目录内按 Translator++ sortYPF 排序：ysbin* 先，其它中间，update* 最后
        def key(item):
            p = item[0]
            n = os.path.basename(p).lower()
            g = 0 if n.startswith("ysbin") else (2 if n.startswith("update") else 1)
            m = re.search(r"(\d+)", n)
            return (os.path.dirname(p).lower(), g, int(m.group(1)) if m else 0, n)
        packs.sort(key=key)
        self.ypf_names = {os.path.abspath(p): set(x.strip() for x in ns) for p, ns in packs}
        return [p for p, _ in packs]

    def _ypf_version(self, ypf):
        try:
            d = open(ypf, "rb").read(16)
            v = struct.unpack("<I", d[4:8])[0]
            return "0.%d" % v if 100 < v < 1000 else None
        except Exception:
            return None

    # -- 2. 解包
    def unpack(self):
        # 首次运行时留一份原始 ypf 快照；repack 模式每次先用快照还原，
        # 保证反复运行都是「从原版打一次补丁」，不会逐次叠加。
        snap = os.path.join(self.out, "_orig")
        os.makedirs(snap, exist_ok=True)
        for ypf in self.ypfs:
            dst = os.path.join(snap, os.path.relpath(ypf, self.game).replace("\\", "_"))
            if not os.path.exists(dst):
                shutil.copyfile(ypf, dst)
            elif self.a.mode == "repack" and sha16(dst) != sha16(ypf):
                self._copy(dst, ypf)
                print("已用快照还原原始包:", os.path.basename(ypf))
        shutil.rmtree(self.work, ignore_errors=True)
        os.makedirs(self.work)
        self.trees = []
        for i, ypf in enumerate(self.ypfs):
            base = os.path.join(self.work, "ext%d" % i)
            os.makedirs(base)
            local = os.path.join(base, os.path.basename(ypf))
            shutil.copyfile(ypf, local)
            run([self.bin["repacker"], "-e", w(local)], cwd=base)
            root = os.path.join(base, os.path.splitext(os.path.basename(ypf))[0])
            if not os.path.isdir(root):
                sys.exit("解包失败: " + ypf)
            ysdir = None
            for sub in ("ysbin/ysbin", "ysbin", "script", ""):
                cand = os.path.join(root, *sub.split("/")) if sub else root
                if glob.glob(os.path.join(cand, "*.ybn")):
                    ysdir = cand
                    break
            if ysdir is None:
                sys.exit("解包后没找到 ybn: " + root)
            self.trees.append({"ypf": ypf, "root": root, "ysdir": ysdir,
                               "prefix": "p%d_" % i,
                               "group": os.path.dirname(ypf),
                               "inner": os.path.relpath(ysdir, root).replace("\\", "/")})
            print("解包 %-14s -> %d ybn (inner=%s)" % (
                os.path.basename(ypf), len(glob.glob(os.path.join(ysdir, "*.ybn"))),
                self.trees[-1]["inner"]))

    # -- 3. 合并 + 导出
    def extract(self):
        merged = os.path.join(self.work, "merged")
        os.makedirs(merged)
        gidx = {}
        for t in self.trees:
            gidx.setdefault(t["group"], len(gidx))
        self.slots = {}          # merged 名 -> {"trees": [...], "orig": name}
        for t in self.trees:
            gi = gidx[t["group"]]
            for f in glob.glob(os.path.join(t["ysdir"], "*.ybn")):
                nm = os.path.basename(f)
                scenario = bool(re.match(r"yst\d+\.ybn$", nm, re.I))
                if scenario:
                    key = ("g", gi, nm)
                    new = "g%d_%s" % (gi, nm)
                else:
                    key = ("h", nm)
                    new = nm
                slot = self.slots.get(key)
                if slot is None:
                    slot = {"merged": new, "orig": nm, "scenario": scenario, "trees": []}
                    self.slots[key] = slot
                elif not scenario:
                    continue                      # 辅助文件只取第一份
                slot["trees"].append(t)
                shutil.copyfile(f, os.path.join(merged, new))   # 同组后出现的覆盖前面的
        self.owner = {s["merged"]: s for s in self.slots.values()}
        print("合并 %d 个 ybn（%d 组）" % (len(self.owner), len(gidx)))

        self.js = os.path.join(self.work, "json")
        self.tr = os.path.join(self.work, "trans")
        self.gen = os.path.join(self.work, "out")
        for d in (self.js, self.tr, self.gen):
            os.makedirs(d)
        run([self.bin["vnt"], "extractlocal", w(merged), w(self.js)])
        n = sum(len(json.load(open(p, encoding="utf-8")))
                for p in glob.glob(os.path.join(self.js, "*.json")))
        print("导出文本 %d 条 / %d 文件" % (n, len(glob.glob(os.path.join(self.js, '*.json')))))

    # -- 4. 回填
    def fill(self):
        tm = load_trans(self.a.trans or [])
        by = {}
        for k, v in tm.items():
            by.setdefault(norm_key(k), v)
        print("译文库 %d 条" % len(tm))
        todo = []
        st = collections.Counter()
        files = sorted(glob.glob(os.path.join(self.js, "*.json")))
        rows_all = {}
        for f in files:
            rows = json.load(open(f, encoding="utf-8"))
            rows_all[f] = rows
            for row in rows:
                for fld in ("message", "name"):
                    jp = row.get(fld)
                    if not jp:
                        continue
                    st[fld] += 1
                    if ALIAS_RE.match(jp.strip()) or is_font(jp):
                        st["skip"] += 1
                        continue
                    zh = tm.get(jp) or by.get(norm_key(jp))
                    if zh:
                        row[fld] = restore_esc(jp, zh)
                        st["hit"] += 1
                    else:
                        st["miss"] += 1
                        if fld == "message":
                            todo.append(jp)

        if self.a.mt and self.a.mt != "none":
            seen, uniq = set(), []
            for s in todo:
                k = norm_key(s)
                if k and k not in seen:
                    seen.add(k)
                    uniq.append(k)
            print("机翻待处理 %d 条（后端 %s）" % (len(uniq), self.a.mt))
            got = {}
            B = 20
            for i in range(0, len(uniq), B):
                chunk = uniq[i:i + B]
                got.update(mt_batch(chunk, self.a.mt))
                print("  %d/%d" % (min(i + B, len(uniq)), len(uniq)))
            if got:
                st2 = collections.Counter()
                for f, rows in rows_all.items():
                    for row in rows:
                        for fld in ("message", "name"):
                            jp = row.get(fld)
                            if not jp or tm.get(jp):
                                continue
                            zh = got.get(norm_key(jp))
                            if zh:
                                row[fld] = restore_esc(jp, zh)
                                st2["mt"] += 1
                st.update(st2)
                # 顺带把机翻写回译文库，方便人工校对
                outp = os.path.join(self.out, "mt_new.jsonl")
                with open(outp, "w", encoding="utf-8") as fp:
                    for k, v in got.items():
                        fp.write(json.dumps({"src": k, "zh": v}, ensure_ascii=False) + "\n")
                print("机翻结果已存:", outp)

        miss = []
        for f, rows in rows_all.items():
            json.dump(rows, open(os.path.join(self.tr, os.path.basename(f)), "w",
                                 encoding="utf-8"), ensure_ascii=False, indent=1)
            for row in rows:
                if row.get("message") and row["message"] == row.get("_src"):
                    pass
        # 记录未命中原文
        for f in files:
            orig = json.load(open(f, encoding="utf-8"))
            new = rows_all[f]
            for o, n in zip(orig, new):
                if o.get("message") == n.get("message") and o.get("message") and \
                        not is_font(o["message"]) and \
                        not o["message"].endswith("＠"):
                    miss.append(os.path.basename(f) + "\t" + o["message"])
        if miss:
            p = os.path.join(self.out, "untranslated.txt")
            with open(p, "w", encoding="utf-8") as fp:
                fp.write("\n".join(miss))
            print("未命中 %d 条 -> %s" % (len(miss), p))
        print("回填:", dict(st))
        self.stats = st

    # -- 5. 生成 ybn
    def apply(self):
        run([self.bin["vnt"], "insertlocal", w(os.path.join(self.work, "merged")),
             w(self.tr), w(self.gen)])
        ok = 0
        for new in self.owner:
            if os.path.exists(os.path.join(self.gen, new)):
                ok += 1
        print("生成 ybn %d/%d" % (ok, len(self.owner)))
        if ok == 0:
            sys.exit("insertlocal 没有产出，检查译文 JSON")
        sjis = os.path.join(self.gen, "sjis_ext.bin")
        self.sjis = sjis if os.path.exists(sjis) else None
        print("sjis_ext.bin:", ("%d 字节" % os.path.getsize(sjis)) if self.sjis else "未生成（译文全在 SJIS 范围内）")

    # -- 6. 拆分 + 封装
    def pack(self):
        a = self.a
        os.makedirs(self.out, exist_ok=True)
        # 把生成结果写回每个包含该文件的解包树（同一 ybn 可能同时存在于 ysbin 与 update 包）
        changed = {}
        for new, slot in self.owner.items():
            src = os.path.join(self.gen, new)
            if not os.path.exists(src):
                continue
            data = open(src, "rb").read()
            for t in slot["trees"]:
                dst = os.path.join(t["ysdir"], slot["orig"])
                if not os.path.exists(dst) or open(dst, "rb").read() != data:
                    changed.setdefault(id(t), []).append((src, slot["orig"]))
                    with open(dst, "wb") as fp:
                        fp.write(data)
        total = sum(len(v) for v in changed.values())
        uniq = {s["orig"] for s in self.owner.values()
                if os.path.exists(os.path.join(self.gen, s["merged"]))}
        print("改动 ybn %d 处 / %d 个文件" % (total, len(uniq)))

        self.artifacts = []
        self.generated = []
        if a.mode == "patch":
            # 只把改动打进 update<N>.ypf，原 ypf 不动
            for t in self.trees:
                files = changed.get(id(t), [])
                if not files:
                    continue
                stem = os.path.splitext(os.path.basename(t["ypf"]))[0]
                stage = os.path.join(self.work, "patch_" + stem)
                shutil.rmtree(stage, ignore_errors=True)
                sub = t["inner"] or "."
                tgt = os.path.join(stage, *sub.split("/")) if sub != "." else stage
                os.makedirs(tgt, exist_ok=True)
                for src, orig in files:
                    shutil.copyfile(src, os.path.join(tgt, orig))
                ypfout = stage + ".ypf"
                if os.path.exists(ypfout):
                    os.remove(ypfout)
                run([self.bin["repacker"], "-c", w(stage), "-v", self.version],
                    cwd=self.tmp)
                if not os.path.exists(ypfout):
                    sys.exit("封装失败: " + stage)
                that = os.path.dirname(t["ypf"])
                name = "update%d.ypf" % self._next_update(that)
                rel = os.path.relpath(os.path.join(that, name), self.game)
                dst = os.path.join(self.out, rel)
                os.makedirs(os.path.dirname(dst), exist_ok=True)
                shutil.copyfile(ypfout, dst)
                self.artifacts.append({"file": rel, "install_to": that,
                                       "size": os.path.getsize(ypfout),
                                       "sha16": sha16(ypfout), "ybn": len(files)})
                print("补丁包 %-22s %d 字节 (%d ybn)" % (rel, os.path.getsize(ypfout), len(files)))
        else:
            for t in self.trees:
                ypfout = t["root"] + ".ypf"
                if os.path.exists(ypfout):
                    os.remove(ypfout)
                run([self.bin["repacker"], "-c", w(t["root"]), "-v", self.version],
                    cwd=self.tmp)
                if not os.path.exists(ypfout):
                    sys.exit("封装失败: " + t["root"])
                rel = os.path.relpath(t["ypf"], self.game)
                dst = os.path.join(self.out, rel)
                os.makedirs(os.path.dirname(dst), exist_ok=True)
                shutil.copyfile(ypfout, dst)
                self.artifacts.append({"file": rel, "install_to": os.path.dirname(t["ypf"]),
                                       "size": os.path.getsize(ypfout),
                                       "sha16": sha16(ypfout), "ybn": len(glob.glob(
                                           os.path.join(t["ysdir"], "*.ybn")))})
                print("全量包 %-22s %d 字节" % (rel, os.path.getsize(ypfout)))

        # 免转区资源
        if self.sjis:
            shutil.copyfile(self.sjis, os.path.join(self.out, "sjis_ext.bin"))
            shutil.copyfile(self.bin["proxy"], os.path.join(self.out, "d3d9.dll"))
            print("已输出 sjis_ext.bin + d3d9.dll")
        json.dump({"engine": "YU-RIS " + self.version, "mode": a.mode,
                   "exe": self.exe, "game": self.game,
                   "artifacts": self.artifacts,
                   "stats": getattr(self, "stats", {})},
                  open(os.path.join(self.out, "manifest.json"), "w", encoding="utf-8"),
                  ensure_ascii=False, indent=2)

    def _next_update(self, d):
        # 先看自己上次装过哪个编号：有就复用，避免反复运行堆出 update2/3/4…
        rd = os.path.relpath(d, self.game).replace("/", "\\").lower()
        mk = os.path.join(self.game, "yuris_patch_files.json")
        if os.path.exists(mk):
            try:
                mine = json.load(open(mk, encoding="utf-8"))
            except Exception:
                mine = []
            nums = sorted(int(m.group(1)) for x in mine
                          if os.path.dirname(x).replace("/", "\\").lower() == rd
                          and (m := re.search(r"update(\d+)\.ypf$", os.path.basename(x), re.I)))
            if nums:
                return nums[0]
        used = [int(m.group(1)) for f in glob.glob(os.path.join(d, "update*.ypf"))
                if (m := re.search(r"update(\d+)", os.path.basename(f), re.I))]
        start = (max(used) + 1) if used else 1
        for cand in range(start, 100):
            if not os.path.exists(os.path.join(d, "update%d.ypf" % cand)):
                return cand
        return 99

    # -- 7. 安装
    def install(self):
        man = os.path.join(self.out, "manifest.json")
        if not os.path.exists(man):
            sys.exit("先跑 pack 生成产物: " + man)
        m = json.load(open(man, encoding="utf-8"))
        self.game = m.get("game", self.game)
        if not os.path.exists(self.game):
            p = getattr(self, "game", None)
        for art in m["artifacts"]:
            dst = os.path.join(art["install_to"], os.path.basename(art["file"]))
            os.makedirs(os.path.dirname(dst), exist_ok=True)
            self._copy(os.path.join(self.out, art["file"]), dst)
            print("安装", dst)
        # 记录自己生成的文件，下次扫描时排除
        mk = os.path.join(m["game"], "yuris_patch_files.json")
        old = []
        if os.path.exists(mk):
            try:
                old = json.load(open(mk, encoding="utf-8"))
            except Exception:
                old = []
        new = sorted(set(old) | {os.path.relpath(os.path.join(a["install_to"],
                                                              os.path.basename(a["file"])),
                                                  m["game"])
                                 for a in m["artifacts"]
                                 if os.path.basename(a["file"]).lower().startswith("update")})
        json.dump(new, open(mk, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
        if os.path.exists(os.path.join(self.out, "sjis_ext.bin")):
            for nm in ("sjis_ext.bin", "d3d9.dll"):
                self._copy(os.path.join(self.out, nm), os.path.join(m["game"], nm))
            print("安装 sjis_ext.bin + d3d9.dll ->", m["game"])
        for nm in ("MyDll.dll",):          # 屏蔽旧的第三方 DLL 补丁
            p = os.path.join(m["game"], nm)
            if os.path.exists(p):
                os.replace(p, p + ".bak")
                print("已禁用", nm)
        self._unshadow_loose(m["game"])

    def _unshadow_loose(self, game):
        """散装 ybn 会盖过 ypf，导致改了包也看不出效果。
        引擎的判定是「ypf 同名目录是否存在」：对 pac/ysbin.ypf 只查 pac/ysbin/ 这一处，
        别处的同名 ybn（如 ysbin_bak/）不参与读取，不能误伤。
        命中项改名 .off（可逆）并留清单。"""
        hit = []
        for ypf in glob.glob(os.path.join(game, "**", "*.ypf"), recursive=True):
            stem = os.path.splitext(os.path.basename(ypf))[0]
            sd = os.path.join(os.path.dirname(ypf), stem)
            if not os.path.isdir(sd):
                continue
            hit.extend(glob.glob(os.path.join(sd, "**", "*.ybn"), recursive=True))
        hit = sorted(set(hit))
        if not hit:
            return
        rec = os.path.join(game, "yuris_loose_shadow.json")
        try:
            json.dump([os.path.relpath(x, game) for x in hit],
                      open(rec, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
        except OSError:
            pass
        for p in hit:
            try:
                os.replace(p, p + ".off")
            except OSError:
                print("!! 无法改名（文件被占用）：", p)
        print("已屏蔽 %d 个散装 ybn（优先于 ypf 读取），清单 %s"
              % (len(hit), os.path.basename(rec)))

    def cleanup(self):
        if not self.a.keep:
            shutil.rmtree(self.work, ignore_errors=True)
        shutil.rmtree(getattr(self, "tmp", ""), ignore_errors=True)

    @staticmethod
    def _copy(src, dst):
        try:
            if os.path.exists(dst):
                os.remove(dst)
            shutil.copyfile(src, dst)
        except PermissionError:
            print("!! 目标被占用（游戏还在运行？）：", dst)


def main():
    ap = argparse.ArgumentParser(description="YU-RIS 简体中文补丁生成器（全自动）")
    ap.add_argument("step", nargs="?", default="all",
                    choices=["all", "scan", "unpack", "extract", "fill", "apply", "pack",
                             "install"])
    ap.add_argument("--game", required=True, help="游戏 exe 所在目录")
    ap.add_argument("--exe", help="指定 exe（默认自动识别）")
    ap.add_argument("--ypf", action="append", help="指定要处理的 ypf（默认识别所有含 ybn 的）")
    ap.add_argument("--trans", action="append", help="译文库，可重复")
    ap.add_argument("--out", default="dist_yuris", help="输出目录")
    ap.add_argument("--version", help="YU-RIS 版本，如 0.476（默认自动）")
    ap.add_argument("--mode", default="patch", choices=["patch", "repack"],
                    help="patch=只出 updateN.ypf 补丁包（推荐）；repack=覆盖原 ypf")
    ap.add_argument("--mt", default="none", choices=["none", "sf", "sakura"],
                    help="机翻后端（译文库未命中时）")
    ap.add_argument("--install", action="store_true", help="直接写回游戏目录")
    ap.add_argument("--keep", action="store_true", help="保留中间目录 _work")
    a = ap.parse_args()

    order = {"scan": ["scan"], "unpack": ["scan", "unpack"],
             "extract": ["scan", "unpack", "extract"],
             "fill": ["scan", "unpack", "extract", "fill"],
             "apply": ["scan", "unpack", "extract", "fill", "apply"],
             "pack": ["scan", "unpack", "extract", "fill", "apply", "pack"],
             "all": ["scan", "unpack", "extract", "fill", "apply", "pack"]}
    if a.step == "install":
        # 只安装已生成的产物，不重跑流水线
        j = Job(a)
        j.install()
        shutil.rmtree(j.tmp, ignore_errors=True)
        print("完成 ->", os.path.abspath(a.out))
        return
    steps = order[a.step]
    if a.step == "all" and a.install:
        steps = steps + ["install"]
    j = Job(a)
    for s in steps:
        getattr(j, s)()
    if a.step != "install":
        j.cleanup()
    print("完成 ->", j.out)


if __name__ == "__main__":
    main()

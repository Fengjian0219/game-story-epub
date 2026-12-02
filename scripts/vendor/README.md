# 解包脚本来源与工具下载源

本目录只随包分发**脚本**。标注为「外部工具」的 exe / Python 包请自行下载，放到工具目录或
用对应参数指定路径；遵守各工具自身许可证，仅用于你合法拥有的游戏。

## 随包内置的脚本（来自本机的汉化 skill）

| 路径 | 用途 | 来源 skill |
|---|---|---|
| `kirikiri2/xp3tool.py` | .xp3 解包/打包/比对，纯标准库 | `kirikiri2-chs-patch` |
| `tyrano/unpack_exe.py` | nw.js / TyranoBuilder exe 拆包 | `tyrano-zh-patch` |
| `yuris/yuris_patch.py` | YU-RIS 全流程（本项目只用其 unpack 思路） | `yuris-cn-patch` |
| `yuris/unpack_yuris.py` | 仅调用 ypf-repacker 解 .ypf | 本 skill 新增 |
| `lightnovel/vndat.py`、`common.py` | Light.vn vndat 解包/封包封装 | `lightnovel-cn-patch` |
| `lightnovel/unpack_vndat.py` | 不依赖 config.json 的解包入口 | 本 skill 新增 |
| `renpy/rpa_archive.py`、`rpa3_extract.py` | RPA-2/3 归档读写 | `renpy-zh-patch` |
| `nscripter/unpack.py`、`config.py`、`common.py` | NScripter 原流程 | `nscripter-cn-patch` |
| `nscripter/unpack_nscripter.py` | 只解 nscript.dat，含 XOR 0x84 兜底 | 本 skill 新增 |
| `rpgmaker/unpack.py`、`common.py` | EnigmaVB 打包的 MV/MZ 解包 | `rpgmaker-zh-patch` |
| `pc98/pc98disk.py` | D88/FDI/HDI 镜像与 FAT12/16 | `pc98-cn-patch` |
| `livemaker/unpack_livemaker.py` | 调 pylivemaker 解 LiveMaker 归档 | 本 skill 新增 |
| `rubymarshal/` | Ruby Marshal 读取（VX Ace） | 本 skill 原有 |

`lightnovel/common.py`、`nscripter/config.py`、`rpgmaker/common.py` 保留原始依赖布局，
仅作参考；实际解包一律走上面标为「本 skill 新增」的无配置入口或顶层 `unpack.py`。

## 外部工具下载源

| 工具 | 用于 | 下载 / 安装 |
|---|---|---|
| Translator++ | rpgmt / wolfDec / EnigmaVBUnpacker / 自带 GARbro | https://dreamsavior.net/download/ |
| GARbro（Console / GUI） | 通用归档，含 NSA/SAR/arc/nsa 等 | https://github.com/morkt/GARbro |
| KirikiriDescrambler、Xp3Pack | 加壳 .ks 还原、未加密 xp3 打包 | https://github.com/arcusmaximus/KirikiriTools/releases |
| xp3_upk.exe（加密 xp3 兜底） | xp3tool 报「未知索引类型」时 | https://drive.hedgehog-qd.xyz/s/dwFe ；或 KrkrExtract https://github.com/xmoezzz/KrkrExtract |
| ypf-repacker | YU-RIS .ypf 解包/封包 | https://github.com/dreamsavior/ypf-repacker/releases |
| VNTextPatch / VNTextProxy (d3d9.dll) | YU-RIS .ybn 文本与免转区 | https://github.com/arcusmaximus/VNTranslationTools/releases |
| Light.vnTools | Light.vn .vndat / .mcdat 解包 | https://github.com/bungaku-moe/Light.vnTools/releases （GPLv3） |
| NSDEC | NScripter nscript.dat 解包 | http://nscripter.insani.org/downloads/nsdec.zip |
| nscript.dat-tool | NSDEC 的跨平台开源替代 | https://github.com/danmig06/nscript.dat-tool |
| pylivemaker | LiveMaker exe/.dat 归档解包，含 `lmar`/`lmlsb` | `pip install pylivemaker` 或 https://github.com/pmrowla/pylivemaker （GPLv3）；T++ 自带 `python/3.10.5-x64-def/` 已装好 |
| unrpyc | Ren'Py `.rpyc` 反编译（只有字节码时） | https://github.com/CensoredUsername/unrpyc |
| AssetStudio / Il2CppDumper | Unity 资源与 IL2CPP 文本 | https://github.com/Perfare/AssetStudio 、 https://github.com/Perfare/Il2CppDumper |

## 调用示例

```bash
python unpack.py --probe                                  # 看 T++ / GARbro / 内置引擎清单
python unpack.py "<游戏目录>" <工作目录> --engine kirikiri  # 强制走内置 Kirikiri 路线
python unpack.py "<游戏目录>" <工作目录> --engine livemaker # LiveMaker（T++ 自带 pylivemaker）
python unpack.py "<游戏目录>" <工作目录>                   # 自动探测；失败按顺序回退到 GARbro
```

所有路线都只在 `<工作目录>/_game` 副本上操作；`rpgmt` / `wolfDec` 会就地删除归档，
**绝不能对原游戏目录直接运行**。

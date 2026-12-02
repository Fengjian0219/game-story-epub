---
name: game-story-epub
description: 把任意引擎游戏的剧情按游玩顺序整理成文稿并翻译导出 EPUB，默认交付「片段大纲交互 HTML + 纯正文 EPUB」双版本；也支持只有游戏汉化补丁（补丁包 / 已打补丁的游戏）时直接整理剧情，无需重新翻译。适用于「把剧情整理成文档/按游玩顺序导出剧本/剧情做成 epub/出中文剧情小说/做剧情大纲/只有补丁做剧情」。解包内置 Kirikiri / Tyrano / YU-RIS / Light.vn / NScripter / Ren'Py / PC-98 / LiveMaker 脚本，RM/Wolf/EnigmaVB 用 Translator++；解析事件数据或脚本目录还原触发顺序，术语表 + B站 Index-Translate 2B 合批翻译，产出 story.md / story_zh.json / 剧情阅读 epub / 大纲阅读 html / 大纲正文 epub。
---

# 游戏剧情 → 中文 EPUB（通用引擎版）

## 产出

| 文件 | 内容 |
|---|---|
| `story_ja.md` | 原文文稿，按游玩顺序（章→场景→段落），用于核对顺序/术语 |
| `story.json` | 同上的结构化版本（翻译输入） |
| `tmap.jsonl` | 翻译缓存，中断可续 |
| `story_zh.json` | 回填译文的文稿 |
| `<书名>.epub` | 全文 EPUB，`--bilingual` 可出中日对照；也是双版本的正文来源 |
| `<书名>_剧情阅读文档.md` | 全文 Markdown，`outline_html.py` 的输入；正文必须逐字来自这里 |
| `<书名>_大纲阅读.html` | **默认交付 ①**：交互版，片段大纲 + 点击展开原文（全局展开/折叠、目录、搜索） |
| `<书名>_大纲正文.epub` | **默认交付 ②**：从上面的 HTML 派生，去掉梗概文字，只留片段章节名 + 正文 + 注释 |

**用户已定规则（2026-11-28）：用这个 skill 就是默认交付双版本，不需要再要求一次。**
HTML 用来快速检索、纯正文 EPUB 用来在阅读器里通读；两份都要 `present_files` 交付，
HTML 排第一。全文 `.md` / `.epub` 作为同源底稿可一并给出，但不能拿它们代替双版本。

**交付后自动归档 GitHub（2026-12-01）：**双版本产出后，把 `<书名>_大纲阅读.html` 与
`<书名>_大纲正文.epub` 放进归档仓库的 `epub/<作品名>/` 子目录（一个作品一个子文件夹，
两份文件都放），并运行工作区 `github_patch_sync.py`（或按仓库 `更新日志.md` 表头追加一行）
记录：日期 / 引擎 `epub` / 作品名 / `epub/<作品名>/` / 说明「大纲阅读 HTML + 纯正文 EPUB 双版本归档」，
随补丁一起推送。规则详见 `game-cn-patch/SKILL.md` 第 6 节。

### 默认交付契约（每次都必须走完）

```bash
# 1) 全文底稿：剧情阅读文档 + 全文 EPUB（翻译/顺序都定稿后）
python scripts/epub.py <工作目录> --title "中文书名" --author "作者" --md "<书名>_剧情阅读文档.md" --out "<书名>.epub"

# 2) 交互 HTML：有人工片段规划就用 --spec；没有也必须先出 auto 版，不许跳过
python scripts/outline_html.py "<书名>_剧情阅读文档.md" --out "<书名>_大纲阅读.html" \
    --title "《书名》剧情大纲阅读" [--spec <工作目录>/outline_spec.json]

# 3) 纯正文 EPUB：从第 2 步的 HTML 派生，禁止另起炉灶重排
python scripts/outline2epub.py "<书名>_大纲阅读.html" --title "《书名》剧情大纲正文" \
    --out "<书名>_大纲正文.epub"
```

- `outline_html.py` 的 **auto 模式**按 md 的 `#` 章 + `##` 小节自动切成片段，
  片段标题取小节名、梗概取该节第一句台词/旁白（截 52 字）；先保证有双版本，
  再按剧情脉络写 `outline_spec.json` 提升大纲质量。
- spec 里每个片段用 `from`/`to`（小节下标，0 起、含两端）或 `parts`（跳跃下标列表）
  指定原文范围，`title` + `brief` 是片段名和一句梗概；分组 `name` 用游戏自己的章/路线名。
- **顺序依据仍按下面的排序铁律**：spec 只负责"怎么切成片段、每片一句梗概"，
  绝不能脱离 md 的正文顺序；`outline_html.py` 会警告未覆盖的小节，交付前必须清零
  （确有附录/废弃场景不展示时，要把它们作为最后一组收进去）。
- 交付前自检见后面「片段大纲双版本交付」小节；没有跑完这三步不算完成。

工作目录自定（如 `.work/<游戏名>`），中间产物都放这里，交付后清掉。

## 排序铁律（先读这条）

**游戏本身的推进顺序是第一位，其余一切都是辅助表述。**

1. **唯一排序依据是游玩顺序**：RM 从 `System.start_map_id` 沿 `201 场所移动` DFS，
   地图内按 `(事件号, 页号, 指令序, 公共事件内联序)`；其它引擎用入口文件 / 编号 / 标签跳转。
   章节必须按这条序列**连续切分**（`order.py --linear`），绝不能用「同名篇章聚合」，
   否则后期地图会被抽到前面。
2. 开关/变量/物品**不参与排序**，也不逐条列出：正文里只保留
   ①「获得/消耗了某物品」（`〔获得「名」〕`，物品说明**不进正文**，只作脚注链接挂在行尾）
   ②「在某地图做了具体操作」（事件名 + `（调查）/（接触）`）
3. 选项只保留选项文本本身，不写「走向N」「→ 地図X」这类分支导航。
4. 结局/回想类地图（名含 ＥＤ/エンド/終幕/回想）收到所在篇章末尾，不插在主线中间。
   同理，**周回/二周目要素**（「○○篇已通关」「剧情进度将被重置」这类只在通关后回到
   起始地图才出现的提示）一律移到文档最后单独成章，不能因为那张地图编号小就排在最前。
   路线型 VN（一个女主角一篇）还多两条：
   - 「○○通关/クリア」这类**通关后回到自室触发的收尾对话**，要挂到对应女主角篇的**篇末**，
     不能因为它在起始地图里就排到全书最前面；
   - 篇目按「序章 → 各女主角篇 → 终章」成组，同一女主角的几段内容（中学/高中/大学、
     内心独白地图）合并进同一篇，别让 `# 织和香` 这样的章标题在书里出现三次。
5. **地图树优先于 DFS**：`MapInfos` 的父子关系是作者自己给地图分的区域组，凡是一篇里
   有多个可自由往来的区域（自由篇、宅邸、塔），章内顺序要照「树里的区域组」排，
   组内再按实际移动方向由入口到深处。纯 DFS 会把 A 区域的深处和 B 区域的门口交替串起来，
   看着像乱序。作者的组序常与「进度变量」的编号顺序一致（如 `47 書墓 / 48 病院 / 49 罪人郷`），
   可以互相印证。
6. **反向查漏**：排完一定要做「有台词但没进文档的地图」比对。只在通关后才开启的
   隐藏房间（音乐室、图鉴室、周回中枢）常常整张图没有任何出入口边，DFS 根本走不到，
   会整段漏收；这类图放附录，但**不能丢**。同理，没有任何出入口、内部自称「テスト/测试版/
   战斗平衡性测试」的图是体验版遗留，单独放附录最后一章。
7. 冲突时永远服从顺序；宁可少写一条说明，也不要把正文顺序打乱。

## 两种正确排序范式（已交付案例，照抄即可）

判断用哪一种，只问一句：**游戏自己有没有"章"这个单位？**
VN / 剧情向 AVG 常有明确的 1〜6 章、路线篇，这时"章"由**开关或脚本标签**定义；
自由探索型 RPG 没有章，只有区域，"章"要由**地图树（作者分区）**定义。
两者都不能用 DFS 遍历顺序直接切章——DFS 只用来决定"章内/组内谁先谁后"。

### 范式 A：开关定章 —— in the heart（1〜6 章 + 终章）

**症状**：一开始按"场景顺序"排，结果出现「通关后的对话全挤在序章开头」「同一个
`# 织和香` 章标题出现三次」「书里是序章＋五女主篇，而游戏实际是 1章街上巡游 →
2章咲歩歌 → 3章織和香 → 4章鳩穂 → 5章六佑実 → 6章千紗智 → 终章天界」。
**用户原话**：「不是按照场景顺序而是章节顺序」。

数据源：`conds.json`（事件页**要求开关**）、`swsets.json`（**置位开关**）、
`meta.json` 的 `switches` 名字表、`edges.json`、`lines.jsonl`。
完整可抄实现：`scripts/cases/ith_chapters.py`。

1. **先把开关翻译成"章 + 章内节拍 beat"**：
   - 专属开关名带角色与编号：`鳩3`、`織和香13`、`咲歩歌22` → 正则
     `^(鳩穂|鳩|織和香|咲歩歌|六佑実|六佑|千紗智)\D{0,6}?(\d+)`，章=角色、beat=编号。
   - 章边界开关**手工建 FRAME 表**：`243 咲歩歌と出会う → (ch2,0)`、
     `250 咲歩歌クリア → (ch2,80)`、`281 天界編導入 → (end,0)` …
     `〜クリア` / `〜帰宅後` 一律给 **beat 80 以上**，这样通关收尾自然落在本篇末尾。
   - `2〜14` 号流程开关 → ch1 的 beat；体验版/废弃地图号集合 → `ex`。
2. **页级定章**：对一个事件页，取 `要求开关 ∪ 置位开关` 里所有能映射出章的开关，
   `ch = max(候选章, key=CHA.index)`、`beat = max(同一章的候选 beat)`。
   - **取"最晚"的章和 beat**，不取最早：同一页同时挂着「咲歩歌22」和「咲歩歌クリア」
     时要归到咲步歌篇末尾。取最早就会重现"通关对话挤到书首"的错。
3. **兜底链**（顺序不能颠倒）：同事件的其它页继承 → 同地图多数票 →
   父文件夹名查 DEF 表（`天界→end`、`鳩穂→ch4` …）→ 默认 ch1。
4. **排序键**：`(beat, DFS 地图序, 事件号, 页号)`。
   **ch1 / end / ex 固定 beat=0**，否则序章会被开关编号打乱；这三章只靠 DFS 保线性。
5. **组稿**：章内遇到地图号变化就切节；同一地图在不同 beat 出现会自然拆成多节，
   节名加「（续）」「（续2）」。
6. **验收**：通关场景必须落在各章末（第2章 63/67 节、第3章 67/68、第4章 105/107、
   第5章 111/111、第6章 36/36），最终 8 章 419 节 15939 句、缺译 0。

### 范式 B：地图树定章 —— 芥花（三路线 + 结局）

**症状**：按 DFS 排时，结局判定「42 選帝侯の室」和「138 ED部屋」因为地图号小
被塞进自由篇中间；书墓被排到第 5 位；一整张通关后才开的音乐室 141 从没进过文档。
**用户原话**：「把后期的结局判定和结局都放得很靠前了」「把芥花的正确游玩顺序重新梳理一下」。

数据源：`MapInfos` 的**父子树**、变量名/编号、`edges.json` 的移动边、`lines.jsonl`。
完整可抄实现：`scripts/cases/acka_tree_chapters.py`。

1. **打印地图树**，`60 旧グリニッジ` 下的 `61 書墓 / 62 治療院 / 63 罪人郷 /
   64 ソルト / 65 夢 / 66 柱` 就是作者给自由篇分的区域组。
   **拿进度变量互证**：`47 書墓 / 48 病院 / 49 罪人郷 / 50 ソルト / 51 夢 / 52 セイラ`
   编号顺序与 61→66 一一对应 → 书墓必须排第一个（不是第 5 个）。
2. **显式写死地图号列表**（`FREE / EQUAL / FRIEND`）作为唯一顺序来源，每行注释依据：
   自由篇 103 屋上 → … → 66 饥饿之柱；平等篇 75 仆人室 → 80/83/52 庭 → 53 入口大厅
   → 左右廊 → 别院 → 82 门；友爱篇 44/4/6/7 友爱1〜4 → … → 塔 → 星 → 地下牢。
   组内先后才看 `edges.json` 的入口→深处方向。
3. **结局独立成章**：`END = [42, 138]` 写在三路线之后。绝不能让地图号或 DFS
   决定结局位置。
4. **附录归类**：地图 2 死因回想（系统菜单）→ 附一；
   地图 1 的**通关后那份事件页**与 141 辺獄の再生針（通关后音乐室）→ 附二周回；
   地图 9 テストマップ（零出入口、内部自称"测试版/战斗平衡性测试"）→ 附三。
   注意"地图 1"要保留**两份**（序章 + 通关后），同一 map id 不同事件页不能合并。
5. **复用的 section 从旧 story 取，缺的从 lines 重建**：重建时块规则必须与 `order.py`
   一致；道具 126/127/128 即使 `delta=0`，若同一事件紧跟着「手に入れた。」消息，
   也要当获得处理（地图 32、45 就是这么整图漏掉的）。
6. **收尾统一**：人名牌的假名注音（`潟湖边 奥科娜　かたこべ おこな` → `潟湖边 奥科娜`）、
   事件名 `zh` 与 `x` 同步、术语对齐（`悠爱篇→友爱篇`、`谷野美野/美津→谷野真美`、
   `是／不→是／否`）。最终 8 章 137 节 21122 句，脚注 25 定义 / 54 引用平衡。

### 交付前必跑：`audit_story.py`

```bash
python scripts/audit_story.py <story_zh.json> [--lines <lines.jsonl>]
```

它会一次性抓出前面踩过的**全部**坑：章名重复/空章、**有台词但整张漏收的地图**
（141、32、45 就是它发现的）、缺译、译文残留假名/控制码、同名地图缺「（续）」、
章句数分布异常。任一不过退出码 1。**只要改了结构，交付前就跑一遍**。
案例脚本放在 `scripts/cases/`，只作为参考实现（里面是绝对路径，不能直接跑）。

## 总流程
```
probe.py       识别引擎、给解包路线
unpack.py      统一解包（内置 vendor 脚本 → T++ → GARbro，下载源见 vendor/README.md）
rmdata/mvdata  有事件数据：解析地图/事件/文本
  order.py       沿「场所移动」还原游玩顺序 → story.json（加 --linear 按顺序连续分章）
scan.py        没事件数据：扫描脚本目录，出文件清单
lcf2k.py       RPG Maker 2000/2003：直接读 LMU/LMT/LDB 二进制（见下）
  build.py       按 order.json（或自动自然排序）抽台词 → story.json
glossary.py    术语候选 → 手填 glossary.json
translate.py   术语表 + 2B 合批翻译，缓存续传
translate.py --verify   复查一轮（人称 + 漏翻）
epub.py        出全文 EPUB3（--md 同时出 Markdown 文稿，作为双版本的正文来源）
refill.py      改过顺序后按原文回填旧译文，不重翻
md2story.py    只有成品 md 时反向回读成 story_zh.json（改结构/补注释后重出 EPUB）
fixname.py     用术语表把章节名/地图名简体化
check_zh.py    译文体检（假名残留/未变/空/过短）
fix_zh.py      逐条重翻异常项（错位、半截引号、人名行串台词）
audit_story.py 交付前审计：漏收地图/缺译/残留/章名重复/节名冲突（见上）
outline_html.py   全文 md -> 片段大纲交互 HTML（默认必做；auto 或 --spec）
outline2epub.py   大纲阅读 HTML -> 纯正文 EPUB（默认必做；去梗概、留片段名+正文+注释）
```

两条解析路线最后都落到同一个 `story.json`，后续步骤完全通用。最后三步
（`epub.py` → `outline_html.py` → `outline2epub.py`）是**固定交付链**，
不能只出全文 EPUB 就收工。

### RPG Maker 2000/2003 的 LCF 二进制（`lcf2k.py`）

RM2K 没有可读的 XML，全是 LCF 编码，踩过的坑记在这里：

* `Ber` = 大端 7 位 varint；`String` = Ber 长度 + 字节；
  `Record` = 连续 `(字段号, 长度, 数据)`，**字段号 0 只占 1 字节并结束该记录**；
  `Array` = Ber 个数 + 逐个元素。
* `Map####.lmu` = `\nLcfMapUnit` + Record。81 = 事件：
  `Array<Event>`，Event = `事件号` + `Record{1 名字, 2 x, 3 y, 5 事件页}`；
  事件页 = `Record{1 条件, 21/23/25/31/33…, 41 移动路线, 52 指令表}`。
* **指令表没有 count 前缀**，就是一路 `code(Ber) + indent(Ber) + string + params(Ber n + n×Ber)`
  读到底。`10110` 显示文章、`20110` 续行、`10140` 选项、`10320` 场所移动（`params[2]` 是目标地图号）。
* `RPG_RT.lmt` = magic + 个数 + `「id + Record{1 名字, 2 父地图}」`，前两项是标题与空项。
* 文字是**本地编码的日文**（简体汉化组的对话常被换成 GBK，地名仍留日文）。
  GBK 存不下浊点时会写成「ト＋U+309B」，必须 `NFC` 合并回 ド/ポ，否则书里到处是「フ゛」。
* 清洗必去：`\C[n]`、`\c11]`（少了左括号的变体）、`\V[n]`、`\>`、`\.`、`\$N`、`\^`。
  人名行判断不要只看长度——本作用「短 + 无标点 + 下一句以「开头」才可靠。


## 1. 识别引擎

```bash
python scripts/probe.py "<游戏目录>"
```

输出命中特征和推荐路线。判断不准就直接看目录：有 `www/data/*.json` 是 MV、
有 `Game.rgss3a` 是 RM、有 `*.xp3` 是 Kirikiri、有 `*.wolf` 是 Wolf、
有 `Game.exe + www/` 多半是 nw.js、有 `GameAssembly.dll` 是 Unity。

## 2. 解包

**规则：RM / Wolf / EnigmaVB 用 Translator++；其它引擎优先用本 skill 内置的
`scripts/vendor/` 解包脚本；都不覆盖才用 GARbro。** 不再需要用户先装其它汉化 skill。

```bash
python scripts/probe.py "<游戏目录>"        # 先识别引擎
python scripts/unpack.py --probe             # 探测 T++ / GARbro / 内置引擎清单
python scripts/unpack.py "<游戏目录>" <工作目录>
python scripts/unpack.py "<游戏目录>" <工作目录> --engine livemaker   # 强制指定引擎
```

`unpack.py` 自动探测并按顺序回退；**解包一律在 `<工作目录>/_game` 副本上做，
绝不动原游戏**（rpgmt / wolfDec 会就地删归档）。

| 引擎 | 解包方式（脚本已内置，外部 exe 下载源见 `scripts/vendor/README.md`） |
|---|---|
| RPG Maker XP/VX/VX Ace | T++ `rpgmt.exe` |
| Wolf RPG | T++ `wolfDec.exe`（副本上跑） |
| EnigmaVB 打包的 nw.js / Tyrano | T++ `EnigmaVBUnpacker.exe`，再取 `resources/app` |
| RPG Maker MV/MZ | 无需解包，`www/data/*.json` 明文；直接 `mvdata.py` |
| Kirikiri2 / KAG | `vendor/kirikiri2/xp3tool.py`；加密归档退回 `xp3_upk.exe` / KrkrExtract |
| TyranoScript | `vendor/tyrano/unpack_exe.py`（纯 Python zipfile，不必先拆 EnigmaVB） |
| YU-RIS | `vendor/yuris/unpack_yuris.py` 调 `ypf-repacker.exe`；文本用 VNTextPatch |
| Light.vn | `vendor/lightnovel/unpack_vndat.py` 调 Light.vnTools.exe，支持密码直解 |
| Ren'Py | `vendor/renpy/rpa_archive.py`；只有 `.rpyc` 时再补 unrpyc |
| NScripter | `vendor/nscripter/unpack_nscripter.py`（NSDEC，缺失时 XOR 0x84 兜底） |
| PC-98 / 老游戏 | `vendor/pc98/pc98disk.py`（D88/FDI/HDI + FAT12/16） |
| LiveMaker | `vendor/livemaker/unpack_livemaker.py`，调用 T++ 自带 `pylivemaker`（`lmar x`）或本机 `pip install pylivemaker` |
| Unity | 无通用脚本：AssetStudio / Il2CppDumper 导出文本后交 `scan.py` |
| 通用归档 | GARbro Console；只有 GUI 就手工解到 `<工作目录>/_game` |

`vendor/` 里只放脚本，第三方 exe / Python 包不随包分发；下载源与许可证在
`scripts/vendor/README.md`。离线分享时先把对应工具备齐，或只接手已解包/已打补丁的目录。

解到哪儿都行，只要把产物目录当 `<游戏目录>` 传给下一步。后续「识别目录 → 还原顺序 →
整理文稿 → 术语表 → 翻译 → EPUB」的流程完全不变。

### 只有游戏汉化补丁也能做（无需本体原文、无需重新翻译）

适用：手上只有汉化补丁包（`patch.zip` / `update1.ypf` / `patch.xp3` / `0.txt` /
`ManualTransFile.json`），或已经打好补丁的游戏目录；也可能根本没有日文原版。
此时**跳过术语表与翻译阶段**，把补丁里的中文文本当唯一正文来源。

1. **先把补丁当成输入，不当成要安装的东西**：
   - 补丁是散装文本/脚本（`.ks .txt .json .rpy .rpyc .ybn`）：直接复制进
     `<工作目录>/_game`，用 `scan.py` / `build.py` 抽中文。
   - 补丁是归档（`*.xp3` / `*.ypf` / `*.rpa` / `*.vndat`）：先复制到
     `<工作目录>/_game` 再解包，别覆盖原游戏。`update1.ypf` 这类增量包解出来
     可能只有改过的场景，**缺的段落就保留日文或从已打补丁的游戏里补**，并在文档里
     说明"部分段落为原文"。
   - 只有"补丁 + 原游戏"：先在副本上打补丁（绝不覆盖原版），再按正常解包流程走。
2. **判定文本已经中文**：`check_zh.py` 或直接看 `outline.md`；假名/Kana 残留多说明
   补丁不完整。此时**不要**跑 `glossary.py` / `translate.py` / `translate.py --verify`，
   术语表只用于修人名/错别字，不用于重翻。
3. **顺序仍是第一位**：用 `order.py` / `mvdata.py` / `build.py` 按游玩顺序重组；
   没有事件数据时用补丁目录里的文件编号、`order.json` 或游戏章节顺序。
   增量补丁常缺场景标题，章名从已打补丁的游戏或补丁 README 里补。
   - **平铺 MTool JSON**（如新说魔法少女+，7.4 万键）：键混着系统串/技能名/剧情，先按路线在 JSON 中的索引区间切块，再按游戏内日期（`X月Y日`）切节并排序，本篇/if 线分章；过滤译文含假名的条目与素材名。
   - **Kirikiri `patch.xp3`**：用 `batch3/xp3tool_slash.py unpack`；KAG 是 UTF-16LE 带 BOM，去 `[iscript]...[endscript]`/注释/`*label`/全部 `[tag]` 取正文；路线顺序从 `title.ks` 的 `start_ready_*`/`start_*` 出现顺序取（追忆花束：prologue→forever→melancholy→circular→abandoned→vivid→lost→innocent→dear→epilogue），章内按 `０章〜８章`、―追憶―、∞章 排。
   - **NScripter 汉化版主脚本**（如 `はざまたそがれ` kimi2.6 的 `01.txt`）：正文是 **GBK** 中文（别按 cp932 解），按脚本 `*label` 顺序取 `*op01 → *no01..*noNN → *syuu → *syouko/*sseijuro/*skasumi → *sonogo → *bangai*`；旁白是未缩进的普通行（按显示宽度硬折行，遇 `gosub *clw`/`textclear`/`br` 才合并成一段），对白是 `lsp 10x,":s/...;#RRGGBB文本"` **文字精灵**——颜色不一定 `#FFFFFF`，也可能 `#FF8000`，正则必须写 `#[0-9A-Fa-f]{6}`；说话人从前面 `lsp 100,":c;chara/<key>.png"` 的立绘键映射（同名不同编号如 youko/yyouko 合并），旁白行绝不能继承上一位说话人。`!dNNN`/`!wNNN` 是停顿标记要删。
4. **后段照常**：`epub.py --md` → `outline_html.py` → `outline2epub.py` 双版本交付，
   照跑 `audit_story.py`，检查漏收/空章/残留控制码。
5. **边界**：若补丁只有二进制 diff / 需要原版才能解出文本，就必须让用户提供
   已打补丁的游戏目录；不要猜内容、不要机翻原文凑数。成品仅作个人阅读，
   不随包分发游戏本体或补丁原文。

## 3A. 有事件数据（RM / MV / MZ）

```bash
python scripts/rmdata.py "<游戏目录或 _game>" <工作目录>     # XP/VX/VX Ace
python scripts/mvdata.py "<游戏目录或 _game>" <工作目录>     # MV/MZ
python scripts/order.py <工作目录> --title "游戏名" [--linear]
```

- `rmdata.py` 读 `Data/*.rvdata2`（内置 rubymarshal，**不需要 Ruby**）。
- `mvdata.py` 读 `data/*.json`，产出同一套 `lines/edges/meta`，两个引擎共用 `order.py`。
- 顺序：从起始地图出发，沿 `201 场所移动` DFS；`117 公共事件` 在调用处原地展开去重；
  地图内按「事件页 → 事件编号 → 命令序号」。
- 篇章 = `MapInfos` 地图树顶层名字。作者没分组（大量地图直接挂在 `イベント` 下）时加
  `--linear`：按游玩顺序切连续段落，`イベント` 类无分组地图并入当前段落，
  避免把中后期剧情抽到最前面。
- **只保留剧情部分**（RM 类尤其严格，参照芥花的做法）：留存对白、旁白、独白、章节标题；
  剔除系统提示（存档/读档/设置）、道具与技能说明、战斗日志（伤害/经验/升级/逃跑）、
  菜单与教程文本、变量开关调试文本、地图名/事件名标签。`order.py` 内置了 `UI` 正则做这件事，
  发现漏掉的类别就往正则里补，不要靠人工事后删。
- 文本清理：`\c[n]`、`\n`/`\nr` 换行标记、`<【角色】>` 名牌转为 `【角色】`、注音 `[かな]`。
- **物品与条件只做辅助**（当前口径，勿再回退到「逐条列开关」的写法）：
  - 物品增减（126/127/128）：正文只留一行 `〔获得「名」〕`／`〔消费「名」〕`；
    物品说明**不进正文**，`order.py` 把它塞进块的 `note` 字段，`epub.py` 渲染成行尾的
    注释链接（Markdown 为 `[^n1]` + 章末 `[^n1]: 名：说明`；EPUB 为 `<a epub:type="noteref">`
    ＋ 本节末尾 `<aside epub:type="footnote">`）。同一件物品全文共用一个注号。
  - 事件页出现条件（开关/变量/所需物品）、选项分支去向、`〔走向N〕`：**不再输出**。
    选项只留选项文本本身（`▷ 是／否`）。
- **正文优先**：`cond` / `item` 这类辅助信息不插在台词中间，`epub.py` 会把它们收到每张地图
  末尾的小栏里（只有物品时标题为「本节的道具」）；主线阅读顺序永远是第一位。
- 说话人独立成行（VX Ace 常见：先一条 `say 鳩　穂` 再一条台词）时，用
  `postprocess` 把人名行改成 `name` 块（渲染成 `【鸠穗】`），否则人名会被当台词翻译；
  连续多个 name 只留最后一个。
- 先看 `outline.md` 核对章节与台词量；顺序明显不对就查 `edges.json`
  （有 `201` 但目标地图缺失＝脚本传送，可手工调 `story.json`）。

## 3B. 没有事件数据（其它引擎）

```bash
python scripts/scan.py "<_game 解包目录>" <工作目录>
# 看 outline.md（目录树 + 候选文件 + 日文行数）判断顺序
python scripts/build.py "<_game 解包目录>" <工作目录> --title "游戏名"
```

- `scan.py` 自动识别编码（UTF-8 / UTF-16 / cp932 / GBK），只留有日文的文本文件，
  支持 `.ks .tjs .txt .scn .json .csv .rpy .s .vm .msg` 等。
- 自动顺序：入口文件（`first.ks` / `main.*` / `prologue`）先行，其余按路径自然排序
  （`01_`、`02_`… 的数字序就是大多数引擎的场景序），按一级目录分章。
- **顺序不对就写 `<工作目录>/order.json`** 覆盖，支持通配符：

```json
{"chapters":[
  {"name":"序章","files":["scenario/first.ks","scenario/01_*.ks"]},
  {"name":"第一章","files":["scenario/10_*.ks","scenario/11_*.ks"]}
]}
```

  没列到的文件归「其他」排最后。判断依据：目录名（ch01/scene02）、文件名编号、
  脚本里的 `*label` 与 `[jump]/[call]` 目标、事件 CG/立绘文件名、存档结构。
- `build.py` 抽台词时会丢掉脚本命令（`@bg`、`[l]`、`\`、`bg`/`ld` 等）、纯标签行、
  系统提示，保留对白与旁白；`*label` 变 `▸` 场景标题，`第N章/…篇/ED` 变分节标记。

## 4. 术语表（必须先做）

```bash
python scripts/glossary.py <工作目录>     # 生成候选
```

人工填 `<工作目录>/glossary.json`（`"日文原词": "中文"`），至少覆盖：

1. 人名、姓氏、称号、组织、地名、专有道具/事件名；
2. 第一/第二/第三人称统一口径（私/僕/俺、あなた/君/お前…）；
3. 纯假名昵称对齐到姓名汉字（`あやめ→绫芽`），别音译成两个名字；
4. 章节名、路线名、结局名。

候选人名里混着拟声词和普通单词，只留真专名；宁少勿错，塞太多会把译文带偏。

## 5. 翻译（B站公益 2B，合批提交）

```bash
python scripts/translate.py <工作目录> --workers 2 --batch-chars 1200
python scripts/translate.py <工作目录> --model Index-Translate-35B-A3B   # 质量优先
```

- `https://index-translate.bilibili.com/v1/chat/completions`，模型 `Index-Translate-2B`，
  `temperature=0`、关闭 thinking。**要质量就换 `Index-Translate-35B-A3B`**：同一节点，
  长句断句、古语人称（お主）、选项归属明显更准，代价约 3 倍时间（30 条约 10 秒）。
- 网络：脚本内置**直连 + TLS1.2**。走系统代理会 502，TLS1.3 在部分链路上会被中间设备打断
  （`bad record mac` / `SEC_E_MESSAGE_ALTERED`），所以别改回 `urlopen`。

- 合批：`[[1]] 原文` 逐条编号提交，回包按编号拆回，解析不足自动重试。
- 缓存按原文去重（`tmap.jsonl`），重复台词只翻一次，中断重跑自动续。
- 公益节点并发 ≤2；被限流就降并发、缩小 batch，别死循环重试。
- 量大时后台跑，同时去干别的。

## 6. 复查（只做一轮）

```bash
python scripts/translate.py <工作目录> --verify
```

- 只查两类：**人称/指代错**、**漏翻**（译文残留假名/韩文、半句缺失）；代码/控制码/标签误翻单列手修。
- **问题句回炉**：人称和漏翻有问题的句子只把这些句子回公益 API 重翻（2B 起步，必要时 35B-A3B），不要人工逐句精修；重翻结果写回 `tmap.jsonl`。
- **代码问题手修**：控制码/标签/命令字符串被翻成正文、结构错位、编号错位，由自己按原文逐条修，公益模型不可靠。
- 合批可能出现**整段错位**（每条都拿到下一句的译文）。抽检信号：说话人 `【名】` 与原文不符、
  选项 `▷` 串进正文、`第N代/数字` 对不上、原文含术语但译文没有。发现成片错位就把那一段
  **逐条单独重翻**（一次一条，模型无法错位），别整轮重跑。
- 不许 verify→改→再 verify 循环，不许反复起子代理通读；一轮结束就出书。
- 成人内容按用户规则：保留原文、不审不展开。

## 7. 出 EPUB（默认继续派生双版本）

```bash
python scripts/epub.py <工作目录> --title "中文书名" --author "作者" [--bilingual] [--md 文稿.md]
```

- 章 → `<h1>`，场景/地图 → `<h2>`，事件 `▸`，选项 `▷`；物品行带浅色底纹，
  说明挂在行尾的「注」链接上（脚注区在本节末尾）；每 200 段切一个 xhtml。
- `--md` 顺手出一份 Markdown 文稿（和 EPUB 同源，方便直接看/再加工）；物品注释在
  Markdown 里是 `[^n1]` 引用 + 章末 `[^n1]: …` 定义。
- 成稿只有 md、要再改结构时：`python scripts/md2story.py 文稿.md --out story_zh.json`
  回读成 json（注释引用/定义会还原进 `note`），改完再跑 `epub.py` 重出，md 与 EPUB 一致。

- `--bilingual` 译文在上、原文浅灰小字在下。
- 交付前抽查开头/中段/结尾，确认没有脚本命令、控制码、`【未译】` 混入。
- 出完这一步**还不算交付完成**：按开头「默认交付契约」继续出 HTML + 纯正文 EPUB。

### 片段大纲双版本交付（交互 HTML + 纯正文 EPUB）

这是本 skill 的**默认交付形态**，不是可选项。md 里写 `<details>` 多数阅读器
只能单个开合、**做不到全部展开/折叠**，所以用自包含 HTML 做检索版；
纯正文 EPUB 从 HTML 派生，供阅读器通读。正文一律逐字取自全文 md。

```bash
# 通用脚本：先 auto 兜底，再按需写 outline_spec.json 重出精修版
python scripts/outline_html.py "<书名>_剧情阅读文档.md" --out "<书名>_大纲阅读.html" \
    --title "《书名》剧情大纲阅读" [--spec outline_spec.json]
python scripts/outline2epub.py "<书名>_大纲阅读.html" \
    --title "《书名》剧情大纲正文" --out "<书名>_大纲正文.epub"
```

`outline_html.py` 已内置通用的 `render_body` / CSS / JS / 脚注处理，输出格式与
`outline2epub.py` 完全对齐；`scripts/cases/*_outline_html.py` 是三个历史案例
（芥花按地图号、in the heart 按小节序号、风之翼按 `#` 章序号），
只作编写 spec 时的思路参考，**不要再把案例脚本复制到新工作目录里改绝对路径**。

- 结构：左侧目录（分组 → 片段）点击滚动并自动展开；每段一个 `<details>`，
  `summary` = 片段标题 + 一句大纲；正文按 `outline_spec.json` 的小节区间从
  `*_剧情阅读文档.md` 重组，**逐字一致，不重新渲染**（auto 模式则一节一片段）。
- 必备按钮：全部展开、全部折叠、展开当前章、关键词搜索（标题 + 大纲 + 原文），
  外加 localStorage 记住展开状态、深浅色自适应、脚注上标跳转。
- 每个 `<details>` 带 `data-text`（纯文本全小写）供搜索；`setAll()` 跳过
  `hidden` 的片段，避免搜索后被隐藏的段落被误展开。
- **两个实际踩坑**：① 特殊段（如「主题与伏笔」）用 `continue` 跳过常规循环时，
  必须先把它的 `<details>` 写进 `chunks`，否则目录有链接但正文缺一段；
  ② 找「本章结束」不能写 `!n.id`（折叠块自己就有 id），要用
  `n.tagName==='H2' || n.id==='notes'`，否则「展开当前章」永远展开 0 段。
- **切片按「小节序号」而不是地图号**：像 in the heart 这种同一张地图在多个章节、
  多个时段反复出现的游戏（地图 1 出现 11 次），必须先把 md 解析成有序小节列表，
  片段用 `(起始序号, 结束序号)` 指定范围；按地图号索引会整段错位或覆盖。
  解析时记得从 `m.end()` 开始取正文，别把 `## 地图 N　名` 标题行也塞进正文。
- **派生 EPUB 的规则**：输入就是上面的大纲 HTML，解析 `<main>` 内按出现顺序的
  `<h2 id="gN">` 分组与 `<details class="frag">` 片段；取 `<span class="t">` 作片段
  章节名、`<div class="body">` 作正文；**丢掉 `<span class="b">` 梗概与
  `<span class="n">` 字数统计**。分组 → `<h1>` 章、片段 → `<h2>` 节、注释区独立成
  `notes.xhtml`，正文按 HTML 里的顺序原样写入。正文 HTML 逐字取自大纲 HTML，
  不重新渲染、不翻译、不摘要——读者看到的是纯正文，检索/梗概留给 HTML 版。
- **两处容易踩的坑**：① 正文里 `div` 是嵌套的，抓 `<div class="body">` 必须贪婪匹配到
  最后一个 `</div>` 再剥掉它本身，否则 EPUB 会多一个无开标签的 `</div>`，严格 XHTML
  解析直接失败；② 脚注在 HTML 里是 `href="#fnN"`，跨文件要改写成
  `href="notes.xhtml#fnN"`，否则 EPUB 里点了跳不动。无注释的游戏（如 in the heart）
  不要硬造 `notes.xhtml`。
- 交付前自检：HTML 版 `details` 数 = 目录链接数；`href="#fnN"` 全部有 `id="fnN"`；
  正文里没有 `[^nN]` / `## 地图` 标题行 / 转义 `\*\*` 残留；JS 过 `node --check`；
  关键标记计数（`▸` / `▷` / `【`）与源 md 一致（注意 `data-text` 会让计数翻倍）。
  EPUB 版再用 `zipfile` + `ET.fromstring()` 逐个 xhtml 验 XML 合法性，比对 EPUB 各片段
  正文 HTML 与大纲 HTML 的 `<div class="body">` **逐字相等**，并确认任一梗概句都没泄漏进
  EPUB、脚注引用与 `id="fnN"` 一一对应。
- 三个案例：`scripts/cases/acka_outline_html.py`（按地图号，地图基本不重复）、
  `scripts/cases/ith_outline_html.py`（按小节序号，地图大量重复）、
  `scripts/cases/wing_outline_html.py`（按章序号，121 章的 JRPG；地图号会重复，
  解析 `# ` 切章后要把正文里的 `## 地图 N` 小标题行剥掉）。
  三份正文 EPUB 都由 `scripts/outline2epub.py` 直接派生，已验证
  5 章/16 片段/28 注释、8 章/30 片段/0 注释、18 章/37 片段/0 注释。

- **写 spec 的实际做法**：先读全文 md 的章节/小节标题和开头台词，按排序铁律把
  相邻小节并成"一个有起承转合的片段"，每片一句梗概（讲清谁在哪里做了什么、
  推进了什么，不要复述台词）；游戏没有明确章时按路线/区域分组，有章时照抄游戏章名。
  下标从 0 数 `##` 小节，写好后重跑 `outline_html.py`，直到"未覆盖小节"警告消失。
  时间紧时先交 auto 版，事后再用同一流程重出精修版，不要因为写不出梗概就只交全文 EPUB。
- **通用脚本已实测**：同一套 `outline_html.py` + `outline2epub.py` 在三作 md 上
  均通过：spec 版 2 章/3 片段、auto 版 121 章/990 片段、脚注版 2 章/3 片段/28 注释；
  所有片段正文与 HTML 的 `<div class="body">` 逐字相等，梗概零泄漏，XHTML 全合法。

## 常见坑

- **T++ 会删归档**：`rpgmt`/`wolfDec` 都是就地解包，必须在副本上跑（`unpack.py` 已代劳）。
- **MV 文本里的 `\n`、`\nr`、`<【名】>`**：是游戏自定义标记，不清理会满是 `r` 和尖括号。
- **同名地图多处复用**（イベント、EV001）：靠地图 ID 区分，别按名字合并；
  同一张图在不同章/周回各有一份时**两份都要留**，靠事件页区分，节名加「（续）」。
- **人名牌带假名注音**（`潟湖边 奥科娜　かたこべ おこな`）：注音直接删，别留日文读音。
- **道具增减记成 delta=0**：宝箱/周回道具的 126 常是 0，只有下一句「手に入れた。」
  能证明是获得；只看 delta 会整张图没内容、被当成空图漏掉。
- **DFS 顺序被世界地图拉平**：世界地图 `201` 通向所有城镇时，BFS 距离没有意义，仍用 DFS。
- **顺序实在还原不了**：在 `story.json` 里手工调 `sections` 顺序，或对 3B 路线写 `order.json`；
  交付时说明依据（事件跳转 / 文件名序 / 人工判断）。
- 收尾清掉 `_game`、`_out`、`_patch`，只留 md/json/epub/html 这几种交付物。

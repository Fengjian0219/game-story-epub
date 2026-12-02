# game-story-epub

把任意引擎游戏的剧情按游玩顺序整理成中文文稿并导出 EPUB 的 WorkBuddy Skill。
默认交付「片段大纲交互 HTML + 纯正文 EPUB」双版本；也支持只有游戏汉化补丁时直接整理剧情。

## 目录

- `SKILL.md` — 主流程、排序铁律、双版本交付契约、常见坑
- `scripts/` — 通用脚本（识别引擎 / 解包 / 排序 / 翻译 / 出 EPUB / 审计）
- `scripts/vendor/` — 各引擎解包辅助脚本（Kirikiri2 / Ren'Py / Tyrano / RPG Maker / YU-RIS / NScripter / LiveMaker / PC-98 / Light Novel）
- `scripts/cases/` — 历史案例脚本，仅作参考实现，含占位路径，需自行配置

## 环境变量（可选）

隐私相关配置一律不走硬编码，按需设置：

| 变量 | 用途 |
|---|---|
| `TRANSLATE_PROXY` | 翻译接口代理地址，如 `http://127.0.0.1:PORT` |
| `SF_API_KEY` | SiliconFlow 接口密钥（可选后端） |
| `GAME_TOOLS_DIR` / `GAME_ROOT` | 解包工具与游戏目录 |
| `NS_TOOLS_DIR` / `NSDEC` | NScripter 工具目录 |
| `YPF_REPACKER` / `VNTEXTPATCH_BIN` / `TPLUS_ROOT` | YU-RIS / Translator++ 工具路径 |
| `LIGHTVN_TOOLS` | Light Novel 工具目录 |
| `ITH_*` / `ACKA_*` / `WING_*` | 案例脚本工作目录占位 |

B 站公益翻译接口为公开端点，无需密钥。

## 用法

在 WorkBuddy 中加载本技能并按 `SKILL.md` 流程执行。脚本可独立运行：

```bash
python scripts/unpack.py <游戏目录> <输出目录>
python scripts/audit_story.py <工作目录>
python scripts/build.py <工作目录>
```

## 许可

仅供个人学习与本地化研究使用。游戏资源版权归原作者所有。

# game-story-epub

把游戏剧情按游玩顺序整理成中文文稿并导出 EPUB 的 WorkBuddy Skill。本仓库只提供**思路与流程**，不附带任何解包工具或服务专属配置。

- `SKILL.md` — 排序铁律、定章思路、翻译与复查、双版本交付要点、常见坑
- `scripts/translate.py` — OpenAI 兼容接口翻译模板（合批、缓存续传）
- `.env.example` — 接口端点 / 密钥 / 模型名模板
- `scripts/` — 通用产出链脚本：术语候选、翻译、体检、审计、EPUB 与大纲 HTML 生成

## 交付形态

默认交付两份：交互 HTML（大纲 + 展开原文 + 搜索）和从它派生的纯正文 EPUB。正文必须逐字来自同一份全文底稿。

## 翻译接口

密钥不写进代码。复制 `.env.example`，填入自己的端点和密钥：

```bash
export OPENAI_BASE_URL="https://<your-endpoint>/v1"
export OPENAI_API_KEY="<your-api-key>"
export OPENAI_MODEL="<model-name>"
python scripts/translate.py <工作目录>
```

`.gitignore` 已忽略 `.env`，避免误提交。

## 许可

仅供个人学习与本地化研究使用。游戏资源版权归原作者所有。

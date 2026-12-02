# Shapez AI 设计知识库

> 图片是来源，`layout.json` 才是机器可执行的事实来源。

本目录把"人类玩家验证过的好设计"转成 Agent 能检索、校验、部署、复验的结构化资产。
设计依据见 [`../docs/shapez_design_knowledge_architecture.md`](../docs/shapez_design_knowledge_architecture.md)。

## 目录

```text
knowledge/
├── schema/                # design.json / layout.json 的 JSON Schema 与字段约定
├── designs/               # 每个设计一个目录：<category>/<design-id>/
│   └── <category>/<id>/
│       ├── design.json    # 元数据：用途、尺寸、输入输出、解锁要求、来源、验证状态
│       ├── layout.json    # 结构化布局（可执行）；没有时 layout.status=not_encoded
│       ├── preview.svg    # 由 layout.json 生成，勿手改
│       ├── reference.png  # 原始参考图（可选，保留来源与许可）
│       └── README.md      # 人类说明、来源、测试记录
├── strategies/            # 策略包：速度/空间/吞吐三种风格，可移植 JSON
├── blueprints/            # 游戏原生蓝图码（最精确的设计载体）
├── inbox/                 # 待录入的原始截图/链接（不参与索引）
├── index.json             # 由 tools/build_index.py 生成（含 sha256）
└── ATTRIBUTION.md         # 外部素材署名与许可
```

## 成熟度（`verification.status`）

| 状态 | 含义 | Agent 能做什么 |
|---|---|---|
| `reference_only` | 只有图片/文字，未结构化 | 阅读、建议；**不能**自动部署 |
| `encoded_unverified` | 有 `layout.json`，未在游戏里验证 | 静态校验、预览；部署时提示未验证 |
| `tested` | 在标注的游戏版本/升级档位下部署并通过检查 | 条件匹配时可自动部署 |
| `failed` | 验证失败或描述有误 | 不推荐，保留失败原因 |
| `deprecated` | 版本不兼容或被更优方案取代 | 仅历史参考 |

状态只能由真实游戏执行结果升级，**不能因为"看懂了图片"就改成 `tested`**。

## 一条设计的最小录入流程

1. 原图丢进 `knowledge/inbox/`，文件名 `<来源>-<主题>.png`。
2. `python tools/new_design.py <id> --category stacking --name "..." --width 9 --height 2 --layout`
3. 按图逐格填 `layout.json`（坐标原点=设计左上角，+x 东、+y 南）。
4. `python tools/validate_knowledge.py` → 必须 `OK`。
5. `python tools/render_layout.py <id>` → 生成 `preview.svg`，人眼比对原图。
6. 部署验证：
   ```bash
   python tools/apply_design.py <id> --anchor 40 40            # 干跑，打印实体
   python tools/apply_design.py <id> --anchor 40 40 --execute --verify
   ```
7. 验证通过后改 `design.json`：`verification.status=tested`，填 `tested_game_version`、`tested_upgrade_tiers`、`test_date`、`test_notes`。
8. `python tools/build_index.py` 更新索引，提交。

## 工具

| 命令 | 作用 |
|---|---|
| `tools/new_design.py` | 生成设计目录与模板 |
| `tools/validate_knowledge.py` | 校验 schema / 越界 / 重叠 / 隧道配对 / 端口 / 状态声明 |
| `tools/render_layout.py` | `layout.json` → `preview.svg` |
| `tools/apply_design.py` | 布局 → 实体 → 预检 → 原子放置 → 复验（默认干跑） |
| `tools/build_index.py` | 重建 `index.json`（含 sha256） |

MCP 侧对应工具：`search_designs` / `get_design` / `validate_design` / `render_design` / `apply_design`。

## 命名

- `id`：小写 + 连字符，能自解释，如 `stacker-3shape-9x2-side-by-side`
- 同一设计的不同变体用后缀区分：`-v2`、`-compact`、`-mirrored`
- **不要**把作者名塞进 id；作者信息写进 `source.author`

## 许可

社区设计不是"免费素材"。导入前核对来源页与图片的许可（Wiki 的社区内容多为 CC BY-SA），
在 `design.json.source` 与根目录 `ATTRIBUTION.md` 同时登记。没有许可信息的一律标
`license: "unknown-do-not-redistribute"`，且不得提交图片文件本身。

## 第一阶段范围

只做闭环，不做全量搬迁：**Stacker / Painter / 布线 各 1 个**，其中至少 1 个完整编码并在游戏里验证到 `tested`。

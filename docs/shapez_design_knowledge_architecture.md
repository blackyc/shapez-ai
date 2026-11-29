# Shapez AI：最佳设计知识库架构

> 目标：让 Agent 能离线检索、理解、适配、部署和验证玩家设计，而不是依赖视觉模型临时猜图。
>
> 核心原则：**图片是来源和展示；结构化布局才是机器可执行的事实来源。**

## 1. 设计决策

不要建立一个“图片文件夹 + 让 AI 看图”的单层知识库。建议采用三层内容：

1. **原始参考层**：保存 Wiki、社区帖子或玩家提交的原始截图，方便人类查看、追溯来源和核对作者意图。
2. **结构化设计层**：用 JSON/YAML 描述设计用途、尺寸、输入输出、前置解锁、建筑、方向、坐标、传送带路径、地下传送带配对、性能数据和适用条件。这一层是 Agent 的主要依据。
3. **游戏执行层**：由 Shapez Mod/MCP 适配器把中立布局描述转换为当前游戏版本可执行的放置操作，再通过游戏状态验证结果。

图片不是执行文件。若某个设计只有图片而没有结构化布局，应标记为 `reference_only`，Agent 可以阅读和参考，但不得声称它已经能自动复现。

## 2. 建议的仓库目录

```text
shapez-ai/
├── mod/                         # 游戏内 Mod 与状态接口
├── mcp/                         # MCP 工具实现
├── knowledge/
│   ├── schema/                   # JSON Schema、字段枚举、版本说明
│   │   ├── design.schema.json
│   │   └── layout.schema.json
│   ├── designs/
│   │   ├── stacking/
│   │   │   └── stacker-3shape-9x2-side-by-side/
│   │   │       ├── design.json  # 元数据 + 机器可读布局引用
│   │   │       ├── layout.json  # 结构化机器布局；没有时标记为未编码
│   │   │       ├── reference.png# 原始参考图
│   │   │       ├── preview.svg  # 从 layout.json 自动生成的预览（可选）
│   │   │       └── README.md    # 人类说明、来源与测试记录
│   │   ├── painting/
│   │   ├── cutting/
│   │   ├── balancing/
│   │   ├── routing/
│   │   └── smart-factories/
│   ├── strategies/               # 关卡、升级、资源与规划策略
│   ├── index.json                # 由工具自动生成的目录索引
│   └── README.md                 # 知识库总说明、贡献方式
├── tools/
│   ├── validate_knowledge.py     # 校验元数据和布局
│   ├── render_layout.py          # 从布局生成 SVG/预览图
│   └── import_reference.py       # 辅助导入外部参考（不保证自动识图正确）
└── agent/
    └── ...
```

每个设计独立成目录，方便单独引用、审查、授权和更新。运行游戏时只读取仓库内的本地文件；外部网页只用于开发者导入或更新资料，不作为游戏运行时依赖。

## 3. 一条设计记录应包含什么

### 3.1 `design.json`：元数据与适用条件

```json
{
  "schema_version": "1.0",
  "id": "stacker-3shape-9x2-side-by-side",
  "name": "3-shape stacker - side by side",
  "category": ["stacking", "stacker", "compact-design"],
  "game": {
    "edition": "shapez-classic",
    "version_constraints": "to-be-verified"
  },
  "purpose": "Stack three shapes side by side.",
  "footprint": {
    "width": 9,
    "height": 2
  },
  "requirements": {
    "buildings": ["stacker"],
    "building_variants": [],
    "minimum_upgrade_tiers": {},
    "unlock_level": null
  },
  "ports": {
    "inputs": [],
    "outputs": []
  },
  "layout": {
    "file": "layout.json",
    "status": "not_encoded"
  },
  "performance": {
    "input_rate_per_second": null,
    "output_rate_per_second": null,
    "bottlenecks": [],
    "measurement_conditions": null
  },
  "source": [
    {
      "title": "Efficient Designs - Shapez.io Wiki",
      "url": "https://shapezio.fandom.com/wiki/Efficient_Designs",
      "author": null,
      "retrieved_at": "YYYY-MM-DD",
      "license": "verify-page-and-image-license-before-redistribution"
    }
  ],
  "assets": {
    "reference_images": ["reference.png"]
  },
  "verification": {
    "status": "reference_only",
    "tested_game_version": null,
    "tested_upgrade_tiers": {},
    "test_date": null,
    "test_notes": []
  }
}
```

注意：上面只是这张 9x2 设计的**元数据示例**，不是已经从图片还原出的可执行布局。`layout.status` 保持 `not_encoded`，直到有人准确录入并验证坐标、机器、传送带和输入输出。

### 3.2 `layout.json`：中立的机器可读布局

建议定义自己的稳定布局格式，而不是让知识库直接依赖游戏内部存档对象。之后由 Mod 适配器负责转换成对应游戏版本的原生对象或 MCP 放置指令。

布局至少需要表达：

- 设计边界和网格坐标原点。
- 每个建筑的类型、变体、坐标和朝向。
- 每格传送带的坐标和流动方向。
- 地下传送带/隧道的入口、出口及配对 ID。
- 输入和输出端口的位置、方向与语义。
- 必要的过滤器、信号线路或特殊设置（若设计使用）。
- 预期输出、吞吐量和已知瓶颈（如果已测量）。

建议的初始结构示意：

```json
{
  "layout_schema_version": "1.0",
  "coordinate_system": "integer-grid",
  "size": {"width": 9, "height": 2},
  "objects": [
    {
      "id": "belt-001",
      "kind": "conveyor",
      "x": 0,
      "y": 0,
      "direction": "east"
    },
    {
      "id": "machine-001",
      "kind": "building",
      "building": "stacker",
      "variant": null,
      "x": 3,
      "y": 0,
      "rotation": 0
    }
  ],
  "tunnel_pairs": [],
  "ports": {"inputs": [], "outputs": []}
}
```

这段只是格式示例，不代表 9x2 参考图中的真实坐标。字段枚举、建筑占格尺寸、方向约定和旋转规则，必须以正在支持的 Shapez 版本和 Mod API 实测为准；不要凭空假定游戏内部对象格式。

## 4. 三种内容成熟度

知识库必须区分“收集到的资料”和“已经能执行的蓝图”。建议使用以下状态：

| 状态 | 含义 | Agent 可以做什么 |
|---|---|---|
| `reference_only` | 只有图片/网页说明，未结构化 | 阅读、总结、给建议；不能自动部署 |
| `encoded_unverified` | 已有结构化布局，但还未在游戏里测试 | 静态分析、预览；部署前明确提示未验证 |
| `tested` | 在注明的游戏版本和升级条件下成功部署并通过检查 | 可在兼容条件满足时推荐自动部署 |
| `failed` | 测试失败或发现设计描述错误 | 不作为推荐方案，保留失败原因 |
| `deprecated` | 版本不兼容或被更好的方案取代 | 仅供历史参考 |

不要让 Agent 因为“看懂了图片”就把状态升级为 `tested`。测试状态只能由真实游戏执行结果产生。

## 5. Agent 的检索与执行流程

1. **理解任务**：识别要完成的操作，例如堆叠、染色、切割、平衡、过滤、隧道布线或组合工厂。
2. **读取当前游戏状态**：确认游戏版本/版本标识、已解锁建筑与变体、升级等级、传送带速度、目标输入输出和可用空间。
3. **检索本地目录**：按功能、尺寸、输入输出、解锁条件和验证状态筛选，不需要联网。
4. **优先取结构化布局**：`tested` 且兼容当前环境的设计优先；其次是 `encoded_unverified`；`reference_only` 只能作为人工参考。
5. **适配**：计算旋转、镜像、平移、输入输出方向，以及当前升级速度下的吞吐匹配。适配后应生成新的临时布局，不要覆盖原始参考。
6. **静态校验**：检查越界、建筑重叠、无效朝向、断开的传送带、隧道配对错误、端口不匹配、未解锁建筑和缺少必要升级。
7. **执行**：调用现有 MCP/Mod 放置工具；采用分阶段操作，避免一次性部署后无法定位错误。
8. **运行验证**：检查建筑是否成功放置、物品是否流通、输入输出是否正确、是否堵塞、实际吞吐是否达到预期。
9. **记录结果**：保存测试版本、升级条件、布局哈希、测试结果和失败原因。只有通过测试才标记为 `tested`。

## 6. MCP 工具建议

先实现最小且可靠的工具集，不必一开始就增加大量工具：

| MCP 工具 | 输入 | 输出 |
|---|---|---|
| `search_designs` | 任务类别、建筑、占地、等级、验证状态 | 本地匹配设计的 ID 和简短摘要 |
| `get_design` | `design_id` | 元数据、布局 JSON、来源与验证信息 |
| `validate_design` | `design_id` 或临时布局 | 结构错误、兼容性问题和警告 |
| `render_design` | 设计 ID 或布局 | 生成 SVG/网格预览，供 Agent 或用户检查 |
| `apply_design` | 布局、地图锚点、变换参数 | 执行结果；每一步要有成功/失败反馈 |
| `verify_design` | 已部署区域/设计 ID | 实际建筑、流动、堵塞和吞吐检查结果 |

`get_design` 默认应返回 JSON 和文字说明，而不是只返回图片。图片可作为可选附件或 `render_design` 的结果，不应成为执行流程的唯一依据。

如果模型支持视觉输入，可以把原图和生成的网格预览一起提供给模型，用于人工式交叉检查；视觉识别只用于辅助，不得替代布局校验和游戏内实测。

## 7. 如何录入一张 Wiki 图片

推荐的贡献工作流：

1. 下载原始图片到对应设计目录，并保存来源页面、图片原始地址、作者、获取日期和适用许可。
2. 人工填写 `design.json`：用途、尺寸、输入输出、建筑要求和原作者备注。
3. 把图片上的布局人工转成 `layout.json`。可以让视觉模型先生成草稿，但贡献者必须逐格核对。
4. 由工具从 `layout.json` 生成 `preview.svg`，确保机器布局和展示图一致。
5. 运行静态校验器。
6. 在游戏中通过 MCP/Mod 实际部署，测试物品方向、隧道连接、吞吐和堵塞情况。
7. 记录游戏版本、升级等级与测试结论，再提交 PR。

初期可以接受只有图片的贡献，但必须显式标记 `reference_only`。这会让知识库可以逐步扩充，而不会误导 Agent 把未编码图片当成可执行蓝图。

## 8. 版本、网络和离线要求

- 游戏运行时不访问 Fandom、Reddit 或其他外部网页。
- 仓库内保存需要分发的图片和结构化布局；更新资料通过 Git 提交/拉取完成。
- 每个设计记录适用的游戏版本、Mod/布局格式版本和升级条件。
- MCP 启动时加载本地索引；知识库文件缺失时给出明确错误，不要静默退回联网搜索。
- `layout.json` 使用独立 schema 版本；游戏版本变化时由适配器处理兼容，不要让每条设计绑定游戏内部运行时对象。
- 为索引和布局计算 SHA-256 哈希，便于检测文件变化、缓存预览和复现实验。

## 9. 开源与来源许可

外部社区设计不能只保存一张图而不记录来源。每份外部资料都应记录：原始页面 URL、作者/昵称（若页面有列明）、图片来源、获取日期、许可证和必要的署名信息。

Shapez Wiki 的 Efficient Designs 页面标注社区内容采用 CC BY-SA，除非另有说明。因此，导入该页面的文字或设计图片前，要检查具体图片是否有单独许可说明；若适用 CC BY-SA，按其署名和相同方式共享要求处理衍生内容。不要把整个知识库统一标成 MIT/CC0，除非所有贡献内容都确实有权如此授权。

对于社区原创布局，贡献者应明确选择许可证，并确认自己有权提交。开源仓库还应提供 `ATTRIBUTION.md` 或在每个设计的 `README.md` 中保留署名。

## 10. 建议的第一阶段范围

不要试图一次性把 Wiki 所有图片全部转换成机器蓝图。先完成一个闭环：

1. 选 3 个设计：一个 Stacker、一个 Painter、一个 Belt/Tunnel routing。
2. 每个设计都保存原图和元数据。
3. 至少把其中 1 个设计完整编码成 `layout.json`。
4. 做一个静态校验器和 SVG 预览器。
5. 通过 MCP 部署这一个结构化设计，并验证结果。
6. 再根据这个闭环扩展其他设计与贡献者流程。

**成功标准：** 即使断网、视觉能力不可用，Agent 仍能检索、校验并执行所有 `tested` 且兼容的结构化设计。图片只在需要展示或帮助理解时使用。

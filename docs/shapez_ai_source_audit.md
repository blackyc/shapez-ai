# Shapez AI 源码审查报告

**审查对象：** `blackyc/shapez-ai`  
**审查分支：** `main`  
**审查日期：** 2026-11-29  
**审查方式：** 通过已连接的 GitHub 只读读取仓库文件；未向仓库提交或修改任何代码。

> 本报告是静态源码审查，不代表已在用户本机运行完整测试，也不代表已在真实 Shapez 游戏中复现所有行为。所有“确定问题”均来自已读源码的直接逻辑；涉及游戏运行时行为的结论需要再做实机回归。

## 0. 总体结论

你的仓库并不是没有最佳设计知识库基础。已经存在：

- `knowledge/schema/`：设计元数据与布局 JSON Schema。
- `knowledge/designs/`：分类目录，目前只有一个 `straight-belt-1x3` 内部 sanity fixture。
- `knowledge/inbox/`：已保存多张 Stacker / Mixer 参考图片及部分来源备注。
- `tools/kb.py`：加载、搜索、校验、渲染和布局转实体。
- `tools/new_design.py`、`validate_knowledge.py`、`render_layout.py`、`apply_design.py`、`build_index.py`。
- `shapez-ai/python/mcp_server.py`：已暴露 `search_designs`、`get_design`、`validate_design`、`render_design`、`apply_design`。

**真正的断层是：知识库工具与自主建厂主循环尚未接通。** `main.py` 的 `plan_and_build_factory()` 仍基于 `analyze_target_goal()`、最近资源点选择和 A* 路由生成生产线；没有导入或检索 `tools/kb.py`。所以外部 MCP 客户端可以单独查设计，但 Shapez AI 自己自动玩游戏时不会自然继承这些设计。

当前索引只有一个 3 格直线传送带测试样例，且其状态是 `encoded_unverified`，并明确注明不是人类最佳设计。因此目前还没有形成真正可供自主 Agent 使用的玩家最佳设计集。

---

## 1. 高优先级问题（建议先修）

### H1. 拥挤时自动删除所有非 Hub 建筑，存在破坏玩家工厂的风险

**位置：** `shapez-ai/python/main.py`，`plan_and_build_factory()` 的路由失败 fallback。

当前逻辑在 `route_specs` 为空且 `len(obstacles) > 40` 时，把当前状态中的所有非 Hub 实体坐标组成 `stale_coords`，直接调用 `delete_batch`，然后清空障碍集合并重新规划。

问题：代码没有验证这些建筑是否由 AI 创建，也没有仅删除 `session_mgr.active_lines` 中登记的自有生产线。玩家手工建造的建筑、其他设计模块、未登记产线都可能被一起删除。

**建议：**
1. 立即禁用全图清场 fallback。
2. 只允许删除有明确 owner / line_id 标记且登记在 `active_lines` 的 AI 建筑。
3. 清理前必须生成删除预览、数量与区域，并要求用户确认；自动模式也应采用白名单。
4. 增加回滚/撤销记录，且绝不把未知建筑视为 stale。

### H2. 游戏侧 `execute_batch` / `delete_batch` 没有强制尊重 Pause

**位置：** `shapez-ai/mod/shapez-ai-bridge.js` 的 RPC dispatch、`executeBatch()`、`deleteBatch()`。

Mod 有 `isAiPaused` 状态，HUD 和 Python 主循环会处理暂停；但 RPC dispatch 对 `execute_batch` 和 `delete_batch` 直接调用执行函数，执行函数本身也没有检查 `isAiPaused`。因此，绕过 Python 主循环的直接 MCP `apply_design(execute=true)` 或其他直接 RPC 调用，仍可能在 HUD 显示暂停时修改游戏世界。

**建议：**
1. 把暂停检查放到游戏侧执行边界，而不是只依赖 Python 调用者自律。
2. `execute_batch`、`delete_batch`、升级购买等修改型 RPC 默认拒绝 paused 状态。
3. 只有明确的维护/确认参数可绕过，并在 HUD 中显示。
4. 为 paused 时直接调用写入 RPC 增加测试。

### H3. 知识库部署工具没有执行状态、游戏版本、解锁条件和 Pause 的硬门禁

**位置：** `shapez-ai/python/mcp_server.py` 的 `apply_design()`；`tools/apply_design.py`。

`get_design()` 的 `executable` 字段只用于描述是否存在布局且状态属于 `tested` / `encoded_unverified`。但 `apply_design()` 自身只检查设计和 layout 是否存在，然后就能 dry-run 或执行；它没有阻止 `failed`、`deprecated`、`reference_only`（若误配了 layout）状态的部署，也没有检查 `game.edition`、`version_constraints`、`requirements.buildings`、`minimum_upgrade_tiers`、`unlock_level` 与实时游戏状态是否匹配。也没有游戏侧 Pause 检查。

**建议：**
1. 将部署策略集中到单一 `deployment_policy`，CLI 与 MCP 共用。
2. `reference_only` / `failed` / `deprecated` 一律拒绝自动部署。
3. `encoded_unverified` 只允许显式 `allow_unverified=true`，默认 dry-run。
4. 必须检查游戏版本、已解锁建筑、建筑变体、升级档位、地图占用、世界 revision。
5. `tested` 也只有在测试条件与当前游戏版本/升级条件兼容时才能自动部署。

### H4. 图片参考资料尚无自动导入/识别/结构化供给链

**位置：** `knowledge/inbox/`、`tools/`、`mcp_server.py`。

目前 `inbox` 是手工收件箱，不参与索引；`tools/` 里有脚手架、静态校验、SVG 渲染、应用和索引工具，但没有已实现的 Fandom 页面抓取器、图片下载器、图片识别/网格标定器或 `import_reference` 工作流。`mcp_server.py` 的 `get_design()` 返回 JSON 和本地路径；`render_design()` 返回 SVG 文本，并没有把原始图片作为视觉内容传给模型。

**建议：**
1. 不要先做 Wiki 全站爬虫。先实现 `import_reference`：URL/本地图片 → 本地归档 → 来源元数据 → `reference_only` 条目。
2. 识图只生成 `layout.json` 草稿，不得直接变成可执行蓝图。
3. 生成带坐标网格的 `preview.svg/png`，由人类审核后再进入 `encoded_unverified`。
4. `reference_only` 条目也应该能通过 MCP 返回文字元数据和图片资源（模型支持视觉时才读取图片）。
5. 运行时不依赖网络；网页同步只作为开发者主动更新的导入流程。

---

## 2. 确定的功能/逻辑缺口

### F1. 自动规划器没有使用知识库

**位置：** `shapez-ai/python/main.py`、`shapez-ai/python/llm/prompts.py`。

`main.py` 没有导入 `kb` 或知识检索模块。规划流程先调用 LLM 获取 JSON，但目前只读取 `thought` 和 `_meta`；Prompt 中要求模型输出的 `action`、`chosen_patch`、`engineering_notes` 没有被主规划流程消费。之后真正的建筑计划由 `analyze_target_goal()`、硬编码资源点选择和 `ConveyorRouter` 生成。

这意味着现在的 LLM 主要提供解释/思路文本，资源选择和最终布线仍由固定代码决定；社区最佳设计也不会进入这一流程。

**建议：** 抽出 `DesignSelector`：输入实时 `GameState + Goal + Unlocks + UpgradeTiers + Obstacles`，调用本地 KB 搜索兼容设计，返回候选设计、匹配理由和不匹配原因。只有没有合适设计时才回退到程序化生成器。

### F2. 当前 Shape Analyzer 没有 Stacker / 多层形状的生产分解

**位置：** `shapez-ai/python/planner/shape_analyzer.py` 的 `analyze_target_goal()`。

当前 `ProductionRequirement` 的操作类型是 raw / cut / paint / mix_and_paint / cut_and_paint。函数最后对未识别目标返回 `op_type="raw"`，没有多层 shape 的 Stack 生产分解。主规划器也没有单独的 stacker 路径分支，未识别目标会落到普通 miner + belt 路径。

这意味着 Stacker 最佳设计不只是“未接入知识库”，当前通用目标分析/自主规划层也还不能表达完整的堆叠生产任务。

**建议：** 将目标 shape 解析成工艺 DAG，而不是继续用单一 `op_type`。至少表示原料、切割、旋转、染色、混色、堆叠顺序、废料出口与最终输出。

### F3. 资源点被占用时，规划器会把 Miner 移到附近空格

**位置：** `shapez-ai/python/main.py` 中 shape/color patch 选择逻辑。

当选中的 patch 坐标已被 entity 占用，代码会在半径范围内寻找最近空坐标并把 `shape_pos` / `color_pos` 改成该空坐标。随后规划器仍把这个坐标作为矿脉位置来放置 Miner。空白格并不因此变成资源点，因此这种避让可能生成不能正确采矿的产线。

**建议：** 不要移动资源点坐标。应把 Miner 所需 footprint 与 patch footprint 分开验证；若 patch 已被占用，选择另一个真实匹配的 patch，或明确报告无法部署。

### F4. 没找到指定资源时会退回任意 shape/color patch

**位置：** `shapez-ai/python/main.py` 多个资源选择分支。

在找不到匹配 shape/color 时，代码会退回所有 shape 或所有 color patch，再按距离排序。若列表为空，还会访问 `[0]`。即使非空，也可能选中错误颜色/形状，导致生产线无法输出目标图形。

**建议：** 精确匹配失败时应返回结构化失败原因，不要默认使用任意资源；列表为空要显式处理。

---

## 3. 知识库实现中的具体问题

### K1. 水平镜像的朝向变换公式错误

**位置：** `tools/kb.py` 的 `layout_to_entities()`。

代码在 `mirror_x=True` 时执行：

```python
x = w - 1 - x
rotation = (180 - rotation) % 360
```

在当前约定 `0=N, 90=E, 180=S, 270=W` 下，左右镜像应使 N/S 不变、E/W 互换，即角度应为 `(-rotation) % 360`。当前公式会把北变南、南变北，却让东仍为东、西仍为西，镜像布局的传送带/建筑朝向会错。

**建议：** 修正公式并为每种方向、每种镜像/旋转组合增加表驱动单元测试。

### K2. SVG 预览的箭头朝向映射有 90° 偏移

**位置：** `tools/kb.py` 的 `_arrow()` / `render_svg()`。

绘制路径本身是朝 SVG 上方的箭头，但 `_arrow()` 把北向 `0°` 映射为 `-90°`，东向 `90°` 映射为 `0°`。按 SVG 的角度约定，这会导致预览图的箭头显示方向偏移 90°，让人工审核误判布局。

**建议：** 使用与布局相同的方向映射，给 N/E/S/W 各做一张固定预览测试。

### K3. 部署后的 verify 没有真正校验机器/传送带朝向

**位置：** `tools/kb.py` 的 `compare_area()` 与 Mod 的 `collectGameState()`。

`compare_area()` 的文档说明会比对 building id + rotation，但实现主体主要比较建筑 id；传送带方向仅在 live entity 存在 `direction` 字段时比较。而 `collectGameState()` 当前返回 entity 字段包含 `rotation`、`rotationVariant`、`variant`、`layer`，没有 `direction`。因此当前 verify 可能在朝向错误时仍通过。它也没有完整比对 `rotationVariant`、variant、layer、额外建筑、连接连续性或实际吞吐。

**建议：** 统一比较规范：`(x,y,layer,building,rotation,rotationVariant,variant)`；传送带需要单独校验方向/形状；再增加功能级测试（输入物品是否到达正确输出、是否堵塞、吞吐量）。

### K4. 布局校验没有检查真实建筑占地与端口连接图

**位置：** `tools/kb.py` 的 `_validate_layout()`、`layout.schema.json`。

当前 occupied map 只把每个 object 的 `(x,y)` 当成一个格子。布局模型没有建筑 footprint/占地尺寸，校验器也没有使用游戏 MetaBuilding 的真实 footprint 来展开占用。因此它无法静态发现机器实体之间的真实占地重叠，也无法确认传送带是否与建筑正确连接。

**建议：** 建立由当前游戏版本导出的 `BuildingCatalog`（尺寸、旋转、输入输出口、解锁/升级要求），静态校验器和 SVG renderer 共用它；不要在 KB 中猜建筑尺寸。

### K5. JSON Schema 没有被实际 validator 调用

**位置：** `tools/kb.py`、`knowledge/schema/*.schema.json`。

项目存放了 Draft-07 schema，但 `validate_record()` 是手写校验逻辑，没有真正执行 JSON Schema 校验。Schema 和手写 validator 长期可能出现字段不一致；当前手写规则也没有完整实现 schema 中 `additionalProperties:false`、全部 required / 类型约束等约定。

**建议：** 使用 `jsonschema` 验证 metadata/layout schema，或明确决定完全移除 schema 文件、改由单一数据模型生成 schema。不要长期维护两套不一致的规则。

### K6. 设计文件路径没有做目录边界保护

**位置：** `tools/kb.py` 的 `load_design()`。

`design.json` 的 `layout.file` 被直接拼接到设计目录后读取，未解析 canonical path 并确认仍在当前 design directory 下。如果未来接收社区 PR 或不可信设计文件，恶意相对路径可能尝试读取仓库外的 JSON 文件。

**建议：** `resolve()` 后检查路径必须位于 `design_dir.resolve()` 内；拒绝绝对路径、`..` 和符号链接逃逸。图片 assets 也做同样检查。

### K7. 搜索没有使用生成的 index.json，且搜索条件过少

**位置：** `tools/kb.py` 的 `search()` / `build_index()`。

`build_index.py` 生成了 `index.json` 和哈希，但 `search()` 每次都会递归扫描目录并加载所有设计，不读索引。当前搜索仅支持 category/building/status/max_width/max_height，不支持名称、用途、目标形状、端口、解锁关卡、升级要求、性能指标或关键词。

**建议：** 先让搜索基于索引的轻量 metadata；增加 `goal_shape / operation / buildings / max footprint / unlock / upgrades / tested version / status` 等过滤，再按精确匹配优先级排序。

### K8. 隧道验证不完整

**位置：** `tools/kb.py` 的 `_validate_layout()`、`layout_to_entities()`。

代码注释已经说明地下传送带 tier/variant 映射未校准，但部署转换仍会把 tunnel 直接映射成 `underground_belt`，仅附 warning。校验器能检查 pair 的 entrance/exit 指向存在且角色正确，但没有确保每个 tunnel 恰好属于一个 pair，也没有验证 pair 的方向/距离/最大连接范围。

**建议：** 隧道映射未完成实测前，部署策略必须拒绝自动执行含 tunnel 的布局；完成实际入口出口测试后再打开。

### K9. `reference_only` 的图片对 MCP Agent 并不可见

**位置：** `mcp_server.py` 的 `get_design()` / `render_design()`。

`get_design()` 返回本地文件路径，`render_design()` 返回 SVG 字符串；并没有读取并返回图片内容/图片资源。若 Agent 没有额外的本地文件系统读取工具，它不能仅通过这两个 MCP 工具查看 inbox 或 design 图片。

**建议：** 将图片暴露为 MCP resource（或由 Agent 可访问的受控文件资源），并把图片和元数据关联到设计 ID；同时要限制大小、路径和文件类型。

---

## 4. Bridge / 运行时同步问题

### R1. Bridge 只有一个 active WebSocket，session_id 目前没有路由到独立游戏会话

**位置：** `shapez-ai/python/bridge/ws_server.py`、`mcp_server.py`。

`ShapezBridgeServer` 只维护单个 `active_ws`。HTTP RPC handler 只读取 `action`、`params`、`timeout`，不处理请求中的 `session_id`。但 MCP game tools 接受 `session_id` 参数并将其放入 HTTP body。当前 session_id 主要用于 Python session/history，并没有将请求路由到不同游戏连接。

**建议：** MVP 先明确只支持单游戏连接并移除/隐藏多会话表象；若要多实例，再维护 `session_id -> WebSocket` 注册、鉴权和断线清理。

### R2. `worldRevision` 没有覆盖所有玩家世界变更

**位置：** `shapez-ai/mod/shapez-ai-bridge.js` 的生命周期信号监听与 `collectGameState()`。

目前看到了 `entityDestroyed` 监听和 AI 批量执行增加 revision，但没有看到玩家手工放置建筑的对应 revision 监听。手动放置会改变地图，却可能不会更新 revision，使基于 revision 的过期计划检测失效（尽管 preflight 仍可能发现部分碰撞）。

**建议：** 对实体创建、删除、升级、地形/资源变化等影响布局的事件统一更新 revision；若无法拿到可靠事件，执行前强制重新取状态并比较状态 hash。

### R3. WebSocket 断线清理可能清除新连接

**位置：** `shapez-ai/python/bridge/ws_server.py` 的 `_handle_ws()`。

每个 WS handler 的 `finally` 都无条件执行 `self.active_ws = None` 和 `self.is_connected.clear()`。如果旧连接 close 清理与新连接建立交错，旧 handler 可能把新连接引用清掉。

**建议：** `finally` 中仅当 `self.active_ws is ws` 时才清理当前连接；测试快速重连/旧连接延迟 close。

### R4. `call()` 发送失败时可能留下 pending future

**位置：** `shapez-ai/python/bridge/ws_server.py` 的 `call()`。

pending future 在 `send_str()` 前加入 `pending_requests`，但 `send_str()` 在等待 future 的 try/except 之前执行。如果 `send_str()` 抛异常，future 项可能留在 `pending_requests` 中。

**建议：** 把 send 和 await 全部放在 try/finally 中，任何异常、超时或取消都清理 request id。

### R5. `eval_code` 是高权限动态执行接口

**位置：** Mod RPC `eval_code`，以及 MCP `eval_code` 工具。

Mod 使用 `new Function("root", "bridge", params.code)` 在游戏页面上下文执行任意 JavaScript。该接口可用于开发调试，但它绕过了正常的结构化工具边界。

**建议：** 默认开发模式关闭或仅本机显式启用；生产发行版不对普通 Agent 暴露；记录调用方/代码 hash；优先提供有限的诊断 RPC 替代。

---

## 5. 测试覆盖现状

仓库中已有 `test_all.py`、`test_closed_loop_and_tools.py`、`test_cutter.py`、`test_e2e_mock_bridge.py`、`test_n030_features.py`。已读测试主要覆盖 shape analyzer、A* 路径、watchdog、session/history、Mock Bridge 闭环与 cutter 规划。

目前没有看到针对以下内容的专门测试：

- `tools/kb.py` 的 schema/目录/路径安全校验。
- 镜像与旋转变换（特别是 mirror_x）。
- SVG 预览方向。
- `compare_area()` 朝向、变体和功能输出验证。
- MCP 的 design status / pause / unlock / version 门禁。
- 图片导入、来源元数据、reference_only 视觉资源传递。
- 主规划流程是否真正检索并部署 KB 设计。
- Stacker 多层 shape 解析与工艺 DAG。
- 自动清理是否只删除 AI 自有建筑。
- paused 时直接写 RPC 必须失败。

Mock Bridge E2E 只能说明模拟器按预设响应工作，不等同于真实 Shapez 1.5.6 的游戏内放置与物品流验证。本次没有运行这些测试，也没有连接你的本机游戏。

---

## 6. README / 开源交付问题

根目录 README 仍然要求从 `QXIKmIJ/shapez-ai` 克隆，作者徽章和作者/架构师描述仍然指向 QXIK_mIJ；结构说明没有列出目前已经存在的 `knowledge/` 和 `tools/`。README 的安装段提到 `install_mod.bat` / `install_mod.ps1`，但当前 main 分支树中没有看到这两个文件。README 的 MCP 工具清单也没有列出目前源码里已经有的知识库工具。

**建议：** 在开源发布前更新项目 clone URL、目录树、安装步骤、MCP 工具清单、实际验证状态和 fork/upstream attribution。对上游 LICENSE / NOTICE 的保留和新增作者贡献进行单独核对，不要把继承代码、你的修改和第三方社区蓝图混为同一来源/许可。

---

## 7. 建议修复路线

### Phase 0 — 安全与状态一致性（最高优先）

1. 禁用“删除所有非 Hub 建筑”的 fallback。
2. 把 Pause 写入保护放到 Mod 的 execute/delete RPC 内。
3. 给 MCP/CLI `apply_design` 增加状态、版本、解锁、升级与 pause 门禁。
4. 修复 WebSocket pending future 清理和 stale connection 清理。
5. 修复 patch 被占用时 Miner 移到空白格的问题；精确资源不存在时应明确失败。

**验收：** 暂停时任何直接写 RPC 都不能修改游戏；拥挤地图不再自动清空玩家建筑；错误版本/未解锁/失败设计不能自动部署；重连后 RPC 正常。

### Phase 1 — 让知识库真正成为 Planner 的一个输入源

1. 新增 `DesignSelector`，不要把 KB 逻辑直接塞进 `main.py` 巨型函数。
2. 游戏状态每次刷新后构建 `RuntimeCompatibility`：game version、unlockedBuildings、upgrade tiers、mod IDs、地图占用、目标 shape。
3. 对目标任务和兼容性检索本地 `tested` 设计；其次提供 `encoded_unverified` dry-run 候选。
4. 若没有匹配设计，再调用现有 A* / 程序化生成器。
5. 将被选中的 design id、hash、适配参数和 verify 结果写入 decision history。

**验收：** 对已存在的 `tested` 设计，Agent 能在断网时检索并复用；不兼容时给出具体不匹配理由，而不是强行部署。

### Phase 2 — 补齐 Blueprint / Layout 引擎正确性

1. 修复 mirror 旋转公式与 SVG 箭头方向。
2. 重写 `compare_area()`，校验 rotation、rotationVariant、variant、layer 和多余建筑。
3. 从 Mod 导出 `BuildingCatalog`，统一建筑 footprint、端口、变体与 unlock metadata。
4. 增加图连通性校验：传送带方向、机器输入输出、隧道配对与运输路径。
5. 将 tunnel 自动部署保持关闭，直到真实游戏标定完成。
6. JSON Schema 和运行时 validator 使用同一份规则。

### Phase 3 — 图片供给与人工审核流水线

1. `import_reference <url|file>` 下载/复制到 inbox，并保存 source.json。
2. 增加来源 URL、图片 URL、作者、license、retrieved_at、game version 字段；未核实许可的素材不进入可分发目录。
3. 视觉模型只生成 layout 草稿，标记 `encoded_unverified` 前必须 schema 校验 + 人工确认。
4. 自动生成网格 SVG/PNG，对照原图方便人工审核。
5. 经 MCP 实际部署与运行验证后才升到 `tested`。
6. Wiki 变化通过手动或定时导入提示，不作为游戏运行时网络依赖。

### Phase 4 — 扩充工艺规划器

把 `analyze_target_goal()` 的单个 op_type 扩展为 shape transformation DAG，覆盖 stacker 多层、颜色混合、旋转、切割、quad cutter、废料处理和升级速率匹配。然后让 Blueprint selector 和 A* router 成为 DAG 的两个可选执行后端。

---

## 8. 我建议先做的 5 个小而关键的 PR

1. `fix(safety): enforce pause guard in game mutation RPCs`
2. `fix(planner): remove destructive global factory cleanup`
3. `fix(kb): correct mirror transforms and layout verification`
4. `feat(planner): retrieve compatible local designs before procedural routing`
5. `feat(knowledge): add image reference importer and human-reviewed layout draft`

不要先做 Wiki 全站爬取，也不要先做全自动图片转蓝图。先让一个 Stacker 设计完成“本地图片 → 人工确认 JSON → SVG 预览 → 游戏部署 → 功能验证 → tested → Planner 自动复用”的端到端闭环。

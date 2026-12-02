# 字段约定与游戏侧映射

本文件记录 `design.json` / `layout.json` 与 shapez classic（实测 1.5.6）之间的换算规则。
**这些值来自实测或游戏代码反查；改动前先在本机复测。**

## 坐标

- `layout.json` 使用 `integer-grid-top-left-y-down`：原点在设计自身左上角，`+x` 向东，`+y` 向南。
- 与游戏世界坐标一致（游戏里 `y` 向下增大）。
- 部署时由 `tools/apply_design.py` 加上锚点 `--anchor X Y`。

## 传送带

| 字段 | 取值 | 游戏侧 |
|---|---|---|
| `rotation` | `0 / 90 / 180 / 270` | 行进方向：北 / 东 / 南 / 西 |
| `shape` | `straight / left / right` | `rotationVariant` = `0 / 1 / 2` |

- 传送带朝向由 `rotation` 决定，`rotationVariant` 只表示直行/左转/右转。
- 出处：`planner/router.py` 的 `OFFSETS` + `path_to_belts()`，与游戏内 `belt.direction` 对齐。

## 建筑

| 字段 | 说明 |
|---|---|
| `building` | 游戏建筑 id，见下表 |
| `variant` | 建筑变体字符串，默认 `default` |
| `rotation` | 0/90/180/270，含义随建筑（cutter 的切口方向、painter 的输入侧等），需逐个实测 |
| `rotation_variant` | 变体索引，默认 0 |

1.5.6 实测解锁列表（`get_game_state.unlockedBuildings`）：
`belt, balancer, underground_belt, miner, cutter, rotater, stacker, mixer, painter, trash, storage, reader, lever, filter, display`。

未在此列表的建筑 id 会被校验器标为 warning，不阻断。

## 建筑占格（1.5.6 实测）

由 `gMetaBuildingRegistry.getDimensions(variant)` 读出，见 [`building_catalog.json`](building_catalog.json)。
当前只覆盖 10 个常用建筑；游戏注册表共 29 个 id（含 wire / constant_signal / filter / analyzer / reader / display / lever / wire_tunnel）。
连上游戏后跑 `python tools/dump_building_catalog.py` 可一次补全。
校验器与 SVG 预览都按这张表展开占格；90°/270° 时宽高互换。

| 建筑 | 默认 | 其他变体 |
|---|---|---|
| belt / miner / rotater / trash / underground_belt | 1×1 | — |
| stacker | 2×1 | — |
| mixer | 2×1 | — |
| balancer | 2×1 | merger 1×1、splitter 1×1 |
| cutter | 2×1 | quad 4×1 |
| painter | 2×1 | double 2×2、quad 4×1 |

> 之前按 3×3 估算 Stacker 是错的；实际只有 2×1，编码截图时以这张表为准。

## 隧道（已标定 1.5.6，默认仍不自动部署）

实测（2026-11-29，成对放置 + 读组件）：

| 观察 | 结论 |
|---|---|
| `rotationVariant = 0` | **sender / 入口** |
| `rotationVariant = 1` | **receiver / 出口** |
| 两端 `rotation` 相同且在同一轴线上 | 连接成功（`cachedLinkedEntity.distance = 3`，间距 4 格） |
| 两端 `rotation` 不同（如 0/180、90/270） | 不连接 |
| 入口的 `rotation` 指向出口 | 才连接；反向（背对）不连接 |

所以布局里的映射是：`role=entrance → rotationVariant 0`、`role=exit → rotationVariant 1`，
两端 **rotation 必须一致**，出口放在入口 rotation 指向的方向上，间距 ≤ 6 格（实测 4 格可用，`distance` 报 3）。

校验器现在会检查：配对共享同一 rotation、在同一条轴线、跨度、以及每个 tunnel 恰好属于一个 pair。

> 仍未验证：Tier 2 隧道、最大可用间距的精确上界、实际物品流。
> 因此 `deployment_policy` 默认拒绝含 tunnel 的布局，需显式 `--allow-tunnels`。

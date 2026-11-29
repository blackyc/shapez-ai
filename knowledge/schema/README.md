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

## 隧道（未标定，禁止自动部署）

实测（2026-11-29）：`underground_belt` 的组件是
`UndergroundBelt { mode, tier, cachedLinkedEntity{distance}, ... }`。

- 放一对 `underground_belt`（(40,44) rotation 0 与 (40,48) rotation 180，间距 4）后，
  入口侧 `mode="sender"`、`tier=0`，但 `cachedLinkedEntity.distance = 0` —— **没有连上**。
- 说明：配对条件不只是"距离 ≤ 5"，还和朝向/输入输出方向有关，当前未解。
- 因此 `deployment_policy` 默认拒绝任何含 tunnel 的布局；
  想试必须显式 `--allow-tunnels`，并接受"可能放歪"的后果。
- 后续标定步骤：成对放置 → 读 `cachedLinkedEntity` 的 entity/distance → 记下可行朝向组合。

## 加工机制（规划时必须考虑）

- **Cutter** 固定沿一个轴切两半，旋转建筑不改变切割轴；对半片再切只会得到"自身 + 空"。
- **Quad Cutter** 才能一次切出单象限，对应 `cutter` 的 `quad` 变体（第 16 关解锁）。
- **Painter** 给输入形状所有存在的象限上色；要"部分象限不同色"，必须先切再染，再用 Stacker 合片。
- **Stacker** 最多 4 层；输入顺序决定层序，超过 4 层会丢失。
- 未使用的 Cutter 输出必须接 Trash，否则上游堵塞。

## 基础速率（同档位，Wiki 参考值）

| 建筑 | items/s | 满一条基础带（2/s）需要 |
|---|---|---|
| Belt | 2 | 1 |
| Extractor | 0.4 | 5 |
| Cutter | 0.5 | 4 |
| Rotator | 2 | 1 |
| Painter | ~0.333 | ~6 |
| Color Mixer | 0.4 | 5 |
| Stacker | 0.25 | 8 |

升级倍率会整体缩放，实际值必须读 `get_upgrades` 后重算。

## 状态声明规则

- `layout.status=encoded` ⇒ 必须存在 `layout.json` 且通过校验。
- `verification.status=encoded_unverified` ⇒ 布局已编码但未实测。
- `verification.status=tested` ⇒ 必须有 `tested_game_version` 与 `test_date`，`test_notes` 写明锚点、朝向、吞吐。

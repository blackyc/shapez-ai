# 策略包（Strategy Package）

一个策略 = 一份可移植的 JSON，描述"在什么条件下优先怎么建厂"。
知识库解决"单个设计长什么样"，策略解决"多个设计怎么组合、先做什么"。

## 三种预设风格

| id | 风格 | 优先 | 牺牲 |
|---|---|---|---|
| `speed-aggressive` | 速度激进 | 最快过关：少层、多并联、先升级传送带 | 占地、后期返工 |
| `space-efficient` | 最佳空间分布 | 紧凑、可平铺、Hub 周边留通道 | 峰值吞吐 |
| `throughput-efficient` | 最佳传递效率 | 满带、少空转、缓存爆发交付 | 占地、建造时间 |

## 文件结构

```json
{
  "schema_version": "1.0",
  "id": "speed-aggressive",
  "name": "速度激进",
  "style": "speed_aggressive",
  "principles": ["..."],
  "decision_rules": [{"when": "...", "prefer": "...", "avoid": "..."}],
  "parameters": {"belt_lanes": 2, "cache_burst": false},
  "design_refs": ["stacker-..."],
  "lessons": ["..."],
  "source": {...}
}
```

- `design_refs` 只写 `knowledge/designs/**` 的 id，便于校验。
- `parameters` 是给规划器的可调开关，不是硬编码。
- `lessons` 记录"踩过的坑"，这是别人 AI 经验能复用的关键。

## 使用方式

- MCP/规划器按当前目标选择 profile，再把 parameters 注入构建流程。
- 分享经验 = 提交一个 profile 文件，不需要改代码。

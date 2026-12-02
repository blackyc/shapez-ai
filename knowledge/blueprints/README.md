# 蓝图库（Blueprint Store）

shapez 自带"选区 → 复制 → 粘贴"的蓝图能力（装了 Infinite blueprint 后放置不消耗形状）。
**蓝图码是最精确的设计载体**：它直接描述每个格子的建筑/朝向，不需要人工逐格编码，
也不会有识图误差。所以我们的优先级是：**能拿到蓝图码就不靠截图**。

## 目录

```text
knowledge/blueprints/
├── <slug>/
│   ├── blueprint.txt   # 游戏导出的原始码，逐字节保存
│   └── meta.json       # sha256、字符数、来源、对应设计 id、是否在游戏里验证过
└── README.md
```

## 采集流程

1. 游戏里选中区域 → 创建蓝图（Infinite blueprint 模组下不消耗形状）。
2. 导出/复制蓝图码，存成 `code.txt`。
3. `python tools/blueprint_store.py add code.txt --name "..." --design-id <design id> --author ... --source ...`
4. 在 `knowledge/designs/<category>/<id>/design.json` 里用 `source` 记录同一来源；
   若蓝图能覆盖整个设计，可把 `layout.status` 保持 `not_encoded`，只依赖蓝图部署。
5. 在游戏里粘贴一次，确认可用后把 `meta.json.verification.applied_in_game` 改成 `true`。

## 工具

| 命令 | 作用 |
|---|---|
| `blueprint_store.py add` | 校验字符集/长度，落盘并算 sha256 |
| `blueprint_store.py list` | 列出已存蓝图 |
| `blueprint_store.py show <id>` | 查看元数据 |

> 尚未实现：从蓝图码**解码**成 `layout.json`（需要 zlib+二进制格式），以及把蓝图码直接
> 通过桥接注入游戏（游戏侧 `BlueprintManager` 导入）。这两项等有真实蓝图码后再做。

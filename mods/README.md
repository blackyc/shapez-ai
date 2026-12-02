# 社区模组（随仓库分发）

`mods/` 放的是本项目开发/验证时实际使用的 shapez classic 模组，方便 fork 的人一次装齐。
**它们不是本项目代码**，版权归各自作者；许可见 [`SOURCES.md`](SOURCES.md)，未标明的按"作者未声明许可"处理。

## 安装

游戏只从 `%APPDATA%\shapez.io\mods` 加载 **顶层 `.js`**（不递归、不读 zip）。1.5.6 实测。

```bash
# Windows (Git Bash / PowerShell 均可)
cp mods/community/*.js "$APPDATA/shapez.io/mods/"
# 再复制本项目桥接
cp shapez-ai/mod/shapez-ai-bridge.js "$APPDATA/shapez.io/mods/"
```

或直接跑仓库根目录的 `install_mod.bat`（只装桥接）。
装完**重启游戏**才生效；MODS 菜单里的开关在 1.5.6 是摆设（点了只弹 "coming soon"），
禁用某个模组 = 把对应 `.js` 移出目录。

## 清单

| 文件 | 名称 | 作用 | 对本项目的意义 |
|---|---|---|---|
| `sandbox2.js` | Infinite blueprint (Tiny_Potato) | 放蓝图不消耗形状 | 蓝图复用/粘贴的前提 |
| `auto-tunnels@1.0.1.js` | Auto Tunnels | 拉传送带时自动补隧道 | 布线冲突处理 |
| `quad-stacker.js` | Quad Stacker | 四向堆叠建筑 | 多层形状（后期关卡） |
| `sk_bldMicroHub.js` | Micro Hub | 小型枢纽建筑 | 分布式交付实验 |
| `speedcontrol.js` | Speed Control | 加速/减速/暂停游戏 | 调试与吞吐测试 |
| `waypoint-shapes.mod.js` | Waypoint shapes | 路径点显示形状/文字 | 工厂标注 |
| `usage_statistics.js` | Usage Statistics (tobspr) | 官方示例：自定义组件与存档数据 | 学 mod 写法的参考 |

## 注意

- **有任一模组时游戏会关闭 Steam 成就与 puzzle DLC**（本体行为，与本项目无关）。
- `quad-stacker.js` 与目录里的 `quad-stacker2.js` 是同一份文件（md5 相同），只保留一份。
- `sandbox.js` 是旧版，被 `sandbox2.js`（Infinite blueprint）取代，不再分发。
- 部分模组是压缩/混淆过的，无法确认作者与许可；如作者要求下架，删除对应文件即可。

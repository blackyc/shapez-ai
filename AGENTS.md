# AGENTS.md — 本仓库的协作约定

适用对象：在本仓库工作的 AI 助手（含 DeepSeek Harness 的 lead/dispatch 模式）。

## 1. 默认单 agent 作业，不起团队

- **默认形态：一个 agent 从头做到尾。** 不主动调用 `spawn_teammate` / `subagent` / `subagent_fork` / `agent_teams_*` / `squads_*`。
- 只有当用户在**当前**这条消息里明确要求"开团队/分工/多个子 agent/并行调研"时才允许起子 agent；一条历史消息里的团队措辞不构成授权。
- 原因（用户 2026-12-05 明确说明）：子 agent 注意力分散、上下文膨胀两个问题尚未解决，多个 agent 反而降低质量。
- 因此本仓库**不使用** "复杂度分诊 → 澄清访谈 → 并行分派 → 分层验收" 那套 dispatch 流程；直接做，做完自检，再汇报。
- 已经起过的团队要收尾而不是留着：`agent_teams_status` 确认无活动任务后 `agent_teams_delete`；子 agent 用 `list_agents` 确认全部 inactive。

## 2. 仍然保留的东西

- 计划与进度：用 `todo_write` 记录多步任务（单 agent 也能用，别用 `create_goal`）。
- 验证纪律：改代码必须跑测试（本仓库 `python -m unittest discover -s tests -t .`，当前基线 Ran 157 tests, OK (skipped=1)）。
- 实机验证优先：规划器的几何假设必须由游戏内探针证实，不能靠推演上线（见下条）。

## 3. 本仓库的硬性工程习惯

- 形状/建筑几何一律先在实机标定（`eval_code` 读 `getTileSpaceBounds`、`ItemEjector`/`ItemAcceptor` slots），再写进 `shapez-ai/python/planner/router.py`，并把标定结论写成注释。
- 探针脚本放 `.scratch/`，用完 `delete_batch` 清理，且删除前必须确认目标格属于自己刚放的实体。
- 测试目录：`shapez-ai/python/tests/`，工作目录 `E:\shapez-AI\shapez-ai\python`。

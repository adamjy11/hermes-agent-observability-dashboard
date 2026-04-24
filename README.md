# Hermes Agent Observability Dashboard

本地只读监控 Hermes Agent 主模型 / 副模型工作状态的可视化 Dashboard。

## 当前能力

- 从 `~/.hermes/state.db` 只读读取 sessions/messages。
- 按 root session 聚合 task。
- `parent_session_id` 指向 root 的 session 归为 secondary work。
- 每个 task 独立统计 primary/secondary token 和工作占比。
- progress 显示百分比与来源：`explicit` / `event_based` / `estimated` / `unknown`。
- 默认脱敏 api key、token、join key、bearer token。
- FastAPI 提供 JSON API 和本地 HTML Dashboard。

## 启动

推荐用一键启动脚本，避免终端关闭后服务退出导致页面出现 `Failed to fetch`：

```bash
cd /Users/adam/Downloads/hermes-agent-observability-dashboard
./start_dashboard.sh
```

脚本会：
- 默认监听 `127.0.0.1:8765`
- 如果端口已有服务，直接复用
- 后台启动 uvicorn，并写入 `.logs/dashboard.log`
- 启动后自动检查 `/health`

也可以手动前台启动：

```bash
cd /Users/adam/Downloads/hermes-agent-observability-dashboard
python3 -m uvicorn server.app:app --host 127.0.0.1 --port 8765
```

打开：

```text
http://127.0.0.1:8765/
```

## API
- `GET /health`
- `GET /api/tasks`
- `GET /api/tasks/{task_id}`
- `GET /api/tasks/{task_id}/events`
- `GET /api/metrics/summary`
- `GET /events` (SSE 实时推送快照)

### P11-P14：反馈 / 评估 / 重校准闭环
- `POST /api/feedback`：提交反馈条目，例如 `title_correction`、`event_noise`。
- `GET /api/feedback`：读取最近反馈。
- `GET /api/heuristics`：查看当前启发式规则统计与规则包路径。
- `GET /api/evaluation/summary`：返回评估指标，包括未命名任务数、反馈分布、progress source 分布、噪声泄漏信号。
- `POST /api/recalibration/run`：根据反馈生成/更新 generated heuristics rule pack。

新增本地数据文件默认位置：
- feedback store：`~/.hermes/dashboard/feedback.jsonl`
- generated heuristics：`~/.hermes/dashboard/generated_heuristics.json`
- base heuristics：`docs/heuristics.base.json`

前端首页已新增“评估面板 / 反馈样本 / 重校准”区域，用于查看 feedback/evaluation/recalibration 状态。

## Run
```bash
uvicorn server.app:app --reload
```

默认模式为：
- 前端优先使用 `/events` SSE 实时接收快照
- 浏览器不支持 SSE 或 SSE 出错时，自动回退到 5 秒轮询 `/api/tasks`

```bash
python3 -m unittest discover -s tests -v
```

## 约束

- 初版不修改 Hermes Agent 源码。
- 默认只监听 `127.0.0.1`。
- 不展示 reasoning 原文和 system prompt。
- token 实时性取决于 Hermes 何时写入 `state.db`。

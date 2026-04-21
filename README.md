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

```bash
cd /Users/adam/Downloads/hermes-agent-observability-dashboard
python3 -m uvicorn server.app:app --host 127.0.0.1 --port 8765
```

打开：

```text
http://127.0.0.1:8765/
```

## API

```text
GET /health
GET /api/tasks
GET /api/tasks/{task_id}
GET /api/tasks/{task_id}/events?limit=200
```

## 测试

```bash
python3 -m unittest discover -s tests -v
```

## 约束

- 初版不修改 Hermes Agent 源码。
- 默认只监听 `127.0.0.1`。
- 不展示 reasoning 原文和 system prompt。
- token 实时性取决于 Hermes 何时写入 `state.db`。

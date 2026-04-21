# Hermes Agent 主副模型可视化监控界面 Implementation Plan

> **For Hermes:** Use subagent-driven-development skill to implement this plan task-by-task.

**Goal:** 构建一个本地服务端 + HTML 可视化界面，用于按“任务”独立实时查看 Hermes Agent 主模型/副模型的工作状态、工作占比、token 消耗与任务进度百分比。

**Architecture:** 采用只读监控优先的架构：服务端监听/读取 Hermes 本地运行态数据源，归一化为 task/session/agent/work-unit 事件模型，通过 WebSocket/SSE 推送给前端。前端只是展示层，不直接读取 Hermes 文件或控制 Hermes；每个任务以独立 task_id 分组，严禁把不同任务的主副模型状态混合统计。

**Tech Stack:** Python FastAPI + SQLite 只读连接 + JSONL tailer + WebSocket/SSE + 原生 HTML/CSS/JS 或轻量前端；后续如需工程化再引入 Vite/React。初版优先本地运行、低侵入、可验证。

---

## 1. 当前上下文与已知事实

### 1.1 用户需求

Adam 要的是一个“动态实时查看主副模型工作”的可视化系统，而不是静态 HTML：

- HTML 页面只负责展示。
- 服务端需要动态监控 Hermes Agent 的工作。
- 要能看到主模型正在处理什么。
- 要能看到副模型正在处理什么。
- 要能看到主副模型工作占比。
- 要能看到主副模型 token 消耗。
- 每一个任务必须独立出来，不能把所有任务混在一起。
- 每个任务要显示工作进展百分比，例如 `xx%`。
- 项目放在 Downloads 下。

### 1.2 已创建项目目录

已初始化目录，仅包含计划目录和 docs 空目录，未实现代码：

- `/Users/adam/Downloads/hermes-agent-observability-dashboard`
- `/Users/adam/Downloads/hermes-agent-observability-dashboard/.hermes/plans`
- `/Users/adam/Downloads/hermes-agent-observability-dashboard/docs`

### 1.3 Hermes 本地可用数据源

已确认：

- Hermes 安装目录：`/Users/adam/.hermes/hermes-agent`
- Hermes 状态库：`/Users/adam/.hermes/state.db`
- Hermes session JSONL：`/Users/adam/.hermes/sessions/*.jsonl`
- Hermes log：`/Users/adam/.hermes/logs/*.log`

SQLite `sessions` 表字段已确认：

- `id`
- `source`
- `user_id`
- `model`
- `model_config`
- `system_prompt`
- `parent_session_id`
- `started_at`
- `ended_at`
- `end_reason`
- `message_count`
- `tool_call_count`
- `input_tokens`
- `output_tokens`
- `cache_read_tokens`
- `cache_write_tokens`
- `reasoning_tokens`
- `billing_provider`
- `billing_base_url`
- `billing_mode`
- `estimated_cost_usd`
- `actual_cost_usd`
- `cost_status`
- `cost_source`
- `pricing_version`
- `title`

SQLite `messages` 表字段已确认：

- `id`
- `session_id`
- `role`
- `content`
- `tool_call_id`
- `tool_calls`
- `tool_name`
- `timestamp`
- `token_count`
- `finish_reason`
- `reasoning`
- `reasoning_details`
- `codex_reasoning_items`

### 1.4 Hermes 内部相关行为

从源码已确认：

- ACP session manager 把 ACP session 映射到 Hermes AIAgent 实例。
- sessions 持久化到 `~/.hermes/state.db`。
- `SessionState` 包含：`session_id`, `agent`, `cwd`, `model`, `history`, `cancel_event`。
- ACP stdout 保留给 JSON-RPC，普通输出应走 stderr。
- 工具进度 callback 目前对 `tool.started` 发送 `ToolCallStart`，忽略 `tool.completed` 和 `reasoning.available`。
- gateway streaming 使用 queue + async consumer + progressive edit 模式。
- reasoning/thinking 标签会被过滤，说明 UI 不应该展示内部推理原文。

### 1.5 主副模型路由背景

长期约定：

- 主模型负责理解、判断、拆解、验收和高风险副作用动作。
- 副模型 MiniMax-M2.7 适合扫描、总结、草稿、低风险并行子任务。
- MiniMax provider 精确模型名为 `MiniMax-M2.7`。

---

## 2. 产品定义

### 2.1 核心页面

初版只做一个 Dashboard 页面：

1. 顶部全局概览
   - 当前活跃任务数
   - 当前活跃主模型工作数
   - 当前活跃副模型工作数
   - 今日 input/output/total token 总量
   - 服务端监控状态：connected / degraded / disconnected

2. 任务列表区
   - 每个任务一张卡片
   - task_id/session_id/title
   - 状态：running / waiting / completed / failed / cancelled
   - 进度条：`xx%`
   - 主模型当前动作
   - 副模型当前动作
   - 主副模型工作占比
   - 主副模型 token 消耗
   - 最近更新时间

3. 任务详情区
   - 单任务 timeline
   - 主模型事件流
   - 副模型事件流
   - 工具调用列表
   - token 累积曲线或表格
   - 进度来源解释：真实事件 / 估算 / 未知

### 2.2 不展示内容

初版必须避免展示：

- 模型内部 reasoning 原文。
- 完整 system prompt。
- API key、join key、access token。
- 敏感日志全文。
- 用户隐私内容全文，除非明确处于本地调试模式。

### 2.3 任务隔离原则

必须以 task/session 为第一层聚合单位：

- primary session：`sessions.parent_session_id IS NULL` 或当前入口 session。
- secondary/subagent session：`sessions.parent_session_id = primary_session_id`。
- 一个 Dashboard task = 一个 primary session + 它的 child sessions。
- 所有统计必须先按 task 聚合，再显示 task 内主副模型占比。
- 禁止先全局聚合再分摊到任务。

---

## 3. 数据模型设计

### 3.1 Task

```json
{
  "task_id": "string",
  "root_session_id": "string",
  "title": "string",
  "status": "running|waiting|completed|failed|cancelled|unknown",
  "progress_percent": 0,
  "progress_source": "explicit|event_based|estimated|unknown",
  "started_at": 0,
  "updated_at": 0,
  "ended_at": null
}
```

### 3.2 AgentWork

```json
{
  "work_id": "string",
  "task_id": "string",
  "session_id": "string",
  "role": "primary|secondary",
  "model": "string",
  "status": "running|waiting|completed|failed|unknown",
  "current_activity": "string",
  "input_tokens": 0,
  "output_tokens": 0,
  "reasoning_tokens": 0,
  "cache_read_tokens": 0,
  "cache_write_tokens": 0,
  "tool_call_count": 0,
  "started_at": 0,
  "updated_at": 0,
  "ended_at": null
}
```

### 3.3 TaskMetrics

```json
{
  "task_id": "string",
  "primary": {
    "work_units": 0,
    "active_units": 0,
    "input_tokens": 0,
    "output_tokens": 0,
    "total_tokens": 0,
    "work_share_percent": 0
  },
  "secondary": {
    "work_units": 0,
    "active_units": 0,
    "input_tokens": 0,
    "output_tokens": 0,
    "total_tokens": 0,
    "work_share_percent": 0
  }
}
```

### 3.4 Event

```json
{
  "event_id": "string",
  "task_id": "string",
  "session_id": "string",
  "role": "primary|secondary",
  "type": "message|tool_start|tool_end|token_update|status_update|progress_update",
  "summary": "string",
  "timestamp": 0,
  "raw_source": "state_db|jsonl|agent_log|hook"
}
```

---

## 4. 进度百分比策略

Hermes 当前未确认存在显式“任务完成百分比”字段，因此初版必须标记进度来源。

### 4.1 优先级

1. explicit：如果未来 Hermes 事件里有明确 progress，则直接使用。
2. event_based：基于计划/todo/工具事件推断阶段。
3. estimated：没有明确结构时，用状态和事件数量估算。
4. unknown：无法可靠估算时显示 `--`，不要伪装准确。

### 4.2 初版估算规则

对每个 task：

- 0%：session 创建但未开始。
- 10%：收到第一条 user/assistant 消息。
- 25%：主模型开始处理或产生工具调用。
- 40%：出现副模型/child session 或 delegate_task。
- 60%：工具调用完成数增加，或者副模型返回结果。
- 80%：主模型进入汇总/最终响应阶段。
- 100%：root session ended_at 非空，或任务状态 completed。

注意：这只是 fallback，需要 UI 明确显示 `estimated`。

---

## 5. 服务端架构

### 5.1 模块划分

建议文件结构：

```text
/Users/adam/Downloads/hermes-agent-observability-dashboard
  .hermes/plans/
  docs/
  server/
    app.py
    config.py
    models.py
    state_db_reader.py
    jsonl_tailer.py
    aggregator.py
    progress.py
    event_bus.py
    privacy.py
  web/
    index.html
    app.js
    styles.css
  tests/
    test_aggregator.py
    test_progress.py
    test_privacy.py
  README.md
```

本次 plan 模式不创建这些代码文件，只作为后续实现路径。

### 5.2 服务端职责

- 只读连接 `~/.hermes/state.db`。
- 定时轮询 sessions/messages 增量更新。
- 可选 tail `~/.hermes/sessions/*.jsonl` 获取更细事件。
- 将 session parent-child 关系映射为 task。
- 将 root session 标记为 primary。
- 将 child session 标记为 secondary。
- 汇总 token 与工作占比。
- 计算/标记 progress。
- 通过 `/api/tasks` 返回快照。
- 通过 `/ws` 或 `/events` 推送实时更新。

### 5.3 API 草案

```text
GET /health
GET /api/tasks
GET /api/tasks/{task_id}
GET /api/tasks/{task_id}/events?limit=200
GET /api/metrics/summary
WS  /ws
```

### 5.4 实时策略

初版建议用 Server-Sent Events 或 WebSocket：

- 如果只服务浏览器单向展示，SSE 更简单。
- 如果后续要加入控制/过滤/订阅，WebSocket 更合适。
- 推荐先用 SSE，保留 WebSocket 扩展点。

### 5.5 读取策略

为了低侵入：

- 初版不改 Hermes Agent 源码。
- 使用 SQLite read-only URI：`file:/Users/adam/.hermes/state.db?mode=ro`。
- 每 1 秒查询一次 sessions/messages 增量。
- 用 `updated_at` 不可得时，以 `messages.id` 或 `messages.timestamp` 增量读取。
- JSONL tailer 作为增强，不作为唯一依赖。

---

## 6. 前端设计

### 6.1 首屏布局

```text
┌─────────────────────────────────────────────────────┐
│ Hermes Agent Observatory                            │
│ Connected | Active Tasks 3 | Tokens 128k            │
├─────────────────────────────────────────────────────┤
│ Task A  [████████░░] 80% estimated                  │
│ Primary: summarizing final answer | 32k tokens      │
│ Secondary: idle / completed scan   | 18k tokens     │
│ Work Share: Primary 64% / Secondary 36%             │
├─────────────────────────────────────────────────────┤
│ Task B  [████░░░░░░] 40% event_based                │
│ Primary: waiting for tool result                    │
│ Secondary: running codebase scan                    │
└─────────────────────────────────────────────────────┘
```

### 6.2 交互

- 点击任务卡片打开详情。
- 支持按 running/completed/failed 过滤。
- 支持按 token 消耗排序。
- 支持隐藏敏感内容。
- 支持刷新/重连状态显示。

### 6.3 状态文案

必须让用户能分辨真实性：

- `progress: 80% estimated` 表示估算。
- `progress: 60% event_based` 表示基于事件推断。
- `progress: -- unknown` 表示不硬猜。

---

## 7. 工作占比算法

### 7.1 默认算法

在 task 内计算：

```text
primary_work_score = primary_tool_calls + primary_messages + primary_token_weight
secondary_work_score = secondary_tool_calls + secondary_messages + secondary_token_weight
share = role_score / (primary_score + secondary_score)
```

初版可简化为 token 占比：

```text
primary_share = primary_total_tokens / task_total_tokens
secondary_share = secondary_total_tokens / task_total_tokens
```

如果 token 不完整，则 fallback：

```text
work_units = message_count + tool_call_count
```

### 7.2 UI 展示

必须展示算法来源：

- `token_based`
- `event_based`
- `mixed`
- `unknown`

---

## 8. 安全与隐私

### 8.1 默认安全模式

- 服务默认只监听 `127.0.0.1`。
- 不默认暴露公网。
- 不展示 system prompt。
- 不展示 reasoning 原文。
- 不展示完整工具参数，默认只显示摘要。
- 对 API key/token/join key 做正则脱敏。

### 8.2 Demo 清理

沿用 Star Office UI 笔记里的约束：

- 对外演示前清理 logs。
- 清理 runtime files。
- 清理 join keys。
- 检查页面是否泄露敏感 session 内容。

---

## 9. 实施任务拆解

### Task 1: 创建项目骨架

**Objective:** 建立最小工程目录和 README，不实现业务逻辑。

**Files:**
- Create: `README.md`
- Create: `server/`
- Create: `web/`
- Create: `tests/`

**Verification:**

Run:

```bash
find /Users/adam/Downloads/hermes-agent-observability-dashboard -maxdepth 2 -type d | sort
```

Expected: 看到 `.hermes/plans`, `docs`, `server`, `web`, `tests`。

### Task 2: 定义配置与数据模型

**Objective:** 用 Pydantic/dataclass 定义 Task、AgentWork、TaskMetrics、Event。

**Files:**
- Create: `server/models.py`
- Create: `server/config.py`
- Test: `tests/test_models.py`

**Verification:**

Run:

```bash
python -m pytest tests/test_models.py -v
```

Expected: PASS。

### Task 3: 实现 state.db 只读读取器

**Objective:** 从 `~/.hermes/state.db` 读取 sessions/messages，并且不能写入数据库。

**Files:**
- Create: `server/state_db_reader.py`
- Test: `tests/test_state_db_reader.py`

**Key requirements:**

- 使用 SQLite read-only URI。
- 支持读取最近 N 个 session。
- 支持按 `parent_session_id` 建立 parent-child 关系。
- 支持读取 token 字段。

**Verification:**

Run:

```bash
python -m pytest tests/test_state_db_reader.py -v
```

Expected: PASS。

### Task 4: 实现 task 聚合器

**Objective:** 把 root session + child sessions 聚合成独立 task。

**Files:**
- Create: `server/aggregator.py`
- Test: `tests/test_aggregator.py`

**Rules:**

- root session = primary。
- child session = secondary。
- 所有统计必须以 task 为边界。
- 不同 task 的 token/work event 不可混合。

**Verification:**

Run:

```bash
python -m pytest tests/test_aggregator.py -v
```

Expected: PASS，并覆盖至少两个并行 task 的隔离场景。

### Task 5: 实现进度计算器

**Objective:** 输出 progress_percent + progress_source。

**Files:**
- Create: `server/progress.py`
- Test: `tests/test_progress.py`

**Verification:**

Run:

```bash
python -m pytest tests/test_progress.py -v
```

Expected: PASS，覆盖 explicit/event_based/estimated/unknown。

### Task 6: 实现隐私脱敏层

**Objective:** 对敏感内容统一脱敏，避免 UI 暴露 key/token/reasoning。

**Files:**
- Create: `server/privacy.py`
- Test: `tests/test_privacy.py`

**Verification:**

Run:

```bash
python -m pytest tests/test_privacy.py -v
```

Expected: PASS。

### Task 7: 实现 FastAPI 服务

**Objective:** 提供 health、tasks、task detail、events API。

**Files:**
- Create: `server/app.py`
- Test: `tests/test_api.py`

**Verification:**

Run:

```bash
uvicorn server.app:app --reload --host 127.0.0.1 --port 8765
curl http://127.0.0.1:8765/health
curl http://127.0.0.1:8765/api/tasks
```

Expected: health 返回 ok，tasks 返回 JSON 数组。

### Task 8: 实现实时推送

**Objective:** 服务端每秒推送任务快照变化。

**Files:**
- Modify: `server/app.py`
- Create: `server/event_bus.py`
- Test: `tests/test_event_bus.py`

**Verification:**

Run:

```bash
curl -N http://127.0.0.1:8765/events
```

Expected: 持续收到 `event: tasks` 或 JSON snapshot。

### Task 9: 实现 HTML Dashboard

**Objective:** 前端展示任务卡片、进度、主副模型状态、占比和 token。

**Files:**
- Create: `web/index.html`
- Create: `web/app.js`
- Create: `web/styles.css`

**Verification:**

Open:

```text
http://127.0.0.1:8765/
```

Expected: 页面可看到任务卡片；无任务时显示 empty state；服务断开时显示 disconnected。

### Task 10: 做端到端验证

**Objective:** 用真实 Hermes session 数据验证任务隔离和 token 统计。

**Verification:**

- 启动 dashboard。
- 开一个主任务。
- 触发一次 delegate_task。
- 确认 UI 出现一个 task，不是两个混乱 task。
- 确认 primary/secondary 分别显示。
- 确认 token 增量随 session 更新。
- 确认 progress 来源显示清楚。

---

## 10. 风险与取舍

### 10.1 最大风险：实时性与数据完整性

如果 Hermes 当前只在 session 结束后才写 token，那么 UI 的 token 可能不是逐 token 实时，只能接近实时。解决路径：

- 初版显示“last persisted token usage”。
- 后续如需更实时，增加 Hermes event hook 或 callback。

### 10.2 最大风险：进度百分比不是原生字段

如果没有明确 progress，只能估算。解决路径：

- UI 明确展示 progress_source。
- 不确定时显示 unknown，不假装准确。
- 后续让 Hermes 在 task/todo 工具层显式发 progress event。

### 10.3 最大风险：副模型识别不完整

如果某些副模型不是 child session，而是工具内部调用，需要额外规则识别。解决路径：

- 初版按 `parent_session_id`。
- 补充识别 `delegate_task` tool calls。
- 后续加 explicit `agent_role` instrumentation。

### 10.4 最大风险：隐私泄露

监控系统天然会接触 prompt、日志、tool args。解决路径：

- 默认本地监听。
- 默认摘要展示。
- 默认脱敏。
- external demo 前做清理。

---

## 11. 建议里程碑

### Milestone 0: Plan only

当前阶段：只创建项目目录和 plan，不写实现代码。

### Milestone 1: Read-only MVP

- 读取 state.db。
- 聚合 task。
- 显示 task 卡片。
- 显示 token 和主副模型占比。

### Milestone 2: Near real-time UI

- SSE/WebSocket 推送。
- timeline。
- 当前活动状态。

### Milestone 3: Hermes instrumentation

- 如果只读数据不够实时，再考虑改 Hermes 源码增加事件 hook。
- 增加 explicit progress event。
- 增加 primary/secondary role metadata。

### Milestone 4: Demo-safe mode

- 一键脱敏。
- sample replay。
- export static demo snapshot。

---

## 12. 验收标准

功能验收：

- 能打开 HTML Dashboard。
- 能看到每个任务独立卡片。
- 不同任务不会混合统计。
- 每个任务能看到主模型状态。
- 每个任务能看到副模型状态。
- 每个任务能看到主副模型 token 消耗。
- 每个任务能看到主副模型工作占比。
- 每个任务能看到进度百分比或明确 unknown。
- 页面能动态更新，不需要手动刷新。

技术验收：

- 服务端默认只读 Hermes 数据。
- 服务端默认监听 `127.0.0.1`。
- 测试覆盖 task 隔离、token 统计、progress 计算、隐私脱敏。
- 不展示 reasoning 原文。
- 不展示 secrets。

---

## 13. 下一步建议

如果 Adam 确认进入实现阶段，建议按以下顺序执行：

1. 先实现只读 `state_db_reader`。
2. 再实现 `aggregator`，优先验证任务隔离。
3. 再做一个极简 HTML Dashboard。
4. 最后补实时推送和更细的 activity/timeline。

不要一开始就改 Hermes 源码。先用现有 `state.db + sessions JSONL` 做 read-only MVP，验证数据足够性；不足时再做 Hermes instrumentation。

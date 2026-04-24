# Hermes Agent Observability Dashboard — 发布收口说明（2026-04-24）

## 1. 结论

当前这批改动已经达到**可收口、可提交、可进入发布整理阶段**的状态。

依据：
- 全量测试通过：`python3 -m unittest discover -s tests -v` → **67 passed**
- 本地 HTTP 验证通过：`/health`、`/api/tasks`、`/api/metrics/summary`、`/api/evaluation/summary`、`/api/heuristics`、`/api/feedback`、`/api/recalibration/run`
- 本地 UI 验证通过：首页可加载；评估面板/反馈样本/任务列表可见；点击任务后详情面板可正常展示

## 2. 本批改动范围

### 已修改文件
- `.gitignore`
- `README.md`
- `server/aggregator.py`
- `server/app.py`
- `server/config.py`
- `server/models.py`
- `server/privacy.py`
- `server/progress.py`
- `tests/test_aggregator.py`
- `tests/test_api.py`
- `tests/test_web_ui.py`
- `web/app.js`
- `web/index.html`
- `web/styles.css`

### 已新增文件
- `docs/heuristics.base.json`
- `start_dashboard.sh`
- `server/evaluation.py`
- `server/event_bus.py`
- `server/feedback_store.py`
- `server/heuristics.py`
- `server/jsonl_tailer.py`
- `server/recalibration.py`
- `tests/test_connection.py`
- `tests/test_event_bus.py`
- `tests/test_feedback_and_evolution.py`
- `tests/test_jsonl_tailer.py`
- `tests/test_p1_backend.py`
- `tests/test_p1_frontend_api.py`
- `tests/test_p1_jsonl_snapshot.py`
- `tests/test_release_api_extensions.py`
- `tests/test_web_realtime_contract.py`
- `tests/test_web_ui_p1.py`

### 已知 diff 规模
- `14 files changed, 674 insertions(+), 80 deletions(-)`（tracked diff）
- 当前工作树还包含多个未跟踪文件，需要统一纳入一次发布提交

## 3. 本批发布能力点

### 后端 / API
- 只读 dashboard 主 API
- 任务详情与事件接口
- 全局 metrics summary
- SSE `/events` 实时快照
- feedback 提交与读取
- evaluation summary
- heuristics 元数据查询
- recalibration 触发入口

### 数据处理
- root / child session 聚合
- primary / secondary token 占比
- progress source 分类
- privacy redaction
- tool noise / system-like message 过滤
- jsonl tailer / snapshot 支撑

### 前端 / UI
- 中文首页
- 顶部连接/统计区
- 评估面板
- 反馈样本 + 重校准入口
- 任务筛选 / 搜索 / 模型过滤
- 任务列表与详情联动
- SSE 优先、polling fallback
- 连接状态与 timeline/meta 展示

## 4. 验证结果

### 测试
命令：

```bash
python3 -m unittest discover -s tests -v
```

结果：

```text
Ran 67 tests in 0.043s
OK
```

### HTTP smoke
基于本地隔离实例：`http://127.0.0.1:8767`

- `GET /health` → 200
- `GET /api/tasks` → 200
- `GET /api/metrics/summary` → 200
- `GET /api/evaluation/summary` → 200
- `GET /api/heuristics` → 200
- `GET /api/feedback` → 200
- `POST /api/recalibration/run` → 200

实测摘要：
- tasks = 15
- events = 150
- feedback = 2
- running_task_count = 11
- completed_task_count = 4
- total_tokens = 5,876,346

### UI smoke
已验证：
- 首页 `Hermes Agent 观测台` 正常渲染
- 顶部连接/统计区可见
- 评估面板可见
- 反馈样本区可见
- 任务列表可见
- 点击任务后详情区成功展示

## 5. 发布前仍需注意的点

### 非阻塞风险
1. `/health` 中 connection level 当前为 `degraded`
   - 不阻塞当前收口
   - 但建议在下一轮 hardening 中继续定位 freshness / state source 问题

2. 当前工作树未收敛为干净提交边界
   - 需要统一 `git add`、commit message、必要时拆分提交

3. live 数据质量仍有优化空间
   - 例如 `unnamed_task_count = 3`
   - 这更像数据/启发式质量问题，不是发布阻断故障

## 6. 推荐提交拆分

### 方案 A：一次功能收口提交（推荐）
适合当前这批改动已经围绕一个完整主题闭环：

```text
feat: complete observability dashboard feedback/evaluation/realtime release slice
```

### 方案 B：拆成 3 个提交
1. 后端能力
```text
feat: add evaluation, feedback, heuristics, and recalibration APIs
```

2. 前端与实时 UI
```text
feat: add realtime dashboard panels and task detail interactions
```

3. 测试与文档
```text
test: add release coverage for realtime, evolution, and UI flows
```

## 7. 推荐提交前命令

```bash
cd /Users/adam/Downloads/hermes-agent-observability-dashboard
python3 -m unittest discover -s tests -v
git status --short --branch
git add README.md start_dashboard.sh docs/ server/ web/ tests/ .gitignore
git commit -m "feat: complete observability dashboard feedback/evaluation/realtime release slice"
```

如果你想拆提交，再按主题分批 `git add -p`。

## 8. 推荐 release note 文案

```markdown
## Hermes Observability Dashboard
- 新增评估面板、反馈样本与重校准闭环
- 新增 heuristics / evaluation / feedback / recalibration API
- 新增 SSE 实时快照与 polling fallback
- 补齐任务详情、连接状态与前端联动展示
- 补充覆盖后端、前端、realtime、evolution 的测试集
```

## 9. 下一步建议

### 立即可做
- 整理 staged files
- 完成首次 commit
- 如有远端仓库，再开 PR

### 下一轮建议主题
- 定位 `connection=degraded` 根因
- 继续压低 unnamed task 比例
- 补一轮发布后 hardening smoke matrix

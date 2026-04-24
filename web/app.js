const state = {
  snapshot: null,
  connection: null,
  filter: 'all',
  searchKeyword: '',
  currentOnly: false,
  modelFilter: 'all',
  selectedTaskId: null,
  detailRequestId: 0,
  eventSource: null,
  pollTimer: null,
};

function formatNumber(value) {
  return new Intl.NumberFormat('zh-CN').format(value || 0);
}

function formatPercent(value) {
  return `${value || 0}%`;
}

function formatTime(value) {
  if (!value) return '未知';
  const timestamp = value > 100000000000 ? value : value * 1000;
  return new Intl.DateTimeFormat('zh-CN', {
    month: '2-digit',
    day: '2-digit',
    hour: '2-digit',
    minute: '2-digit',
    second: '2-digit',
  }).format(new Date(timestamp));
}

function byTaskId(items) {
  return Object.fromEntries((items || []).map((item) => [item.task_id, item]));
}

function statusText(status) {
  return {
    running: '进行中',
    completed: '已完成',
    failed: '失败',
    cancelled: '已取消',
    unknown: '未知',
  }[status] || status;
}

function progressSourceText(source) {
  return {
    explicit: '显式完成',
    event_based: '事件推断',
    estimated: '估算',
    unknown: '未知',
  }[source] || source;
}

function shareSourceText(source) {
  return {
    token_based: '按 Token 计算',
    event_based: '按工作单元估算',
    unknown: '未知',
  }[source] || source;
}

function roleText(role) {
  return role === 'secondary' ? '副模型' : '主模型';
}

function streamStatusText(status) {
  return {
    running: '运行中',
    idle: '空闲',
    empty: '未启用',
  }[status] || status || '未知';
}

function connectionStatusText(status) {
  return {
    connected: '已连接',
    degraded: '连接降级',
    disconnected: '连接失败',
    unknown: '未知',
  }[status] || status || '未知';
}

function eventTypeText(type) {
  return {
    user_message: '用户消息',
    assistant_message: '助手消息',
    tool_call: '工具调用',
    tool_result: '工具结果',
    session_state: '会话状态',
    event: '事件',
  }[type] || type || '事件';
}

function sourceText(source) {
  return {
    state_db: 'state.db',
    jsonl: 'JSONL',
    agent_log: '日志',
    hook: 'Hook',
    unknown: '未知',
  }[source] || source || '未知';
}

function renderConnectionStatus(connectionState) {
  const connection = document.getElementById('connection');
  const connectionDetail = document.getElementById('connectionDetail');
  const status = connectionState?.status || 'unknown';
  const latestUpdateAt = connectionState?.latest_update_at || connectionState?.updated_at || connectionState?.timestamp;
  connection.textContent = connectionStatusText(status);
  connection.className = `connection ${status}`;
  if (connectionDetail) {
    connectionDetail.innerHTML = `
      <span>连接状态：${escapeHtml(connectionStatusText(status))}</span>
      <span>最近更新时间：${escapeHtml(formatTime(latestUpdateAt))}</span>
    `;
  }
}

function currentServiceOrigin() {
  return window.location?.origin || '当前地址';
}

function renderConnectionIssue(error) {
  state.connection = { status: 'disconnected', latest_update_at: Date.now() / 1000 };
  renderConnectionStatus(state.connection);

  const container = document.getElementById('tasks');
  if (!container) return;
  const friendlyMessage = '后端未连接，正在自动重试';
  const serviceOrigin = currentServiceOrigin();
  const detail = state.snapshot
    ? `保留上一次成功加载的数据。请确认本地服务仍在 ${serviceOrigin} 运行。`
    : `尚未加载到任务数据。请先在当前目录启动本地服务，然后打开 ${serviceOrigin}/`;

  if (state.snapshot) {
    renderTasks(state.snapshot);
    container.insertAdjacentHTML('afterbegin', `
      <div class="connection-warning" role="status">
        <strong>${escapeHtml(friendlyMessage)}</strong>
        <span>${escapeHtml(detail)}</span>
      </div>
    `);
  } else {
    container.className = 'tasks empty';
    container.innerHTML = `
      <strong>${escapeHtml(friendlyMessage)}</strong>
      <p class="empty-note">${escapeHtml(detail)}</p>
    `;
  }

  if (error) console.warn('Dashboard backend unavailable; retrying automatically', error);
}

function activityText(work, emptyText) {
  if (!work) return emptyText;
  if (work.current_activity === 'idle') return '空闲';
  return work.current_activity
    .replace('tool calls', '工具调用')
    .replace('messages', '消息');
}

function taskMatchesModel(task, workByTask) {
  if (state.modelFilter === 'all') return true;
  return (workByTask[task.task_id] || []).some((work) => work.model === state.modelFilter);
}

function taskMatchesSearch(task, workByTask) {
  const keyword = state.searchKeyword.trim().toLowerCase();
  if (!keyword) return true;
  const works = workByTask[task.task_id] || [];
  const haystack = [
    task.display_title,
    task.title,
    task.task_id,
    task.status,
    ...works.map((work) => work.model),
  ].join(' ').toLowerCase();
  return haystack.includes(keyword);
}

function updateModelOptions(snapshot) {
  const select = document.getElementById('modelFilter');
  if (!select) return;
  const models = Array.from(new Set((snapshot.work_units || []).map((work) => work.model).filter(Boolean))).sort();
  const current = state.modelFilter;
  select.innerHTML = [
    '<option value="all">全部模型</option>',
    ...models.map((model) => `<option value="${escapeHtml(model)}">${escapeHtml(model)}</option>`),
  ].join('');
  state.modelFilter = current === 'all' || models.includes(current) ? current : 'all';
  select.value = state.modelFilter;
}

function renderEvaluationPanel(snapshot) {
  const evaluation = snapshot.evolution?.evaluation || {};
  const heuristics = snapshot.evolution?.heuristics || {};
  document.getElementById('unnamedTaskCount').textContent = evaluation.unnamed_task_count ?? '--';
  document.getElementById('feedbackCount').textContent = evaluation.feedback_count ?? '--';
  document.getElementById('toolNoiseEventCount').textContent = evaluation.leak_signals?.tool_noise_event_count ?? '--';
  document.getElementById('unknownProgressCount').textContent = evaluation.progress_source_breakdown?.unknown ?? 0;
  document.getElementById('heuristicsSummary').textContent = `Heuristics：标题改写 ${heuristics.title_rewrite_count || 0} / 系统标记 ${heuristics.system_marker_count || 0} / 工具标签 ${heuristics.tool_activity_label_count || 0} / 噪声文本 ${heuristics.noise_exact_text_count || 0}`;
}

function renderFeedbackList(snapshot) {
  const container = document.getElementById('feedbackList');
  if (!container) return;
  const items = snapshot.evolution?.feedback?.items || [];
  if (!items.length) {
    container.className = 'feedback-list';
    container.textContent = '暂无反馈';
    return;
  }
  container.className = 'feedback-list';
  container.innerHTML = items.map((item) => `
    <article>
      <div class="meta">
        <span>${escapeHtml(item.category || 'unknown')}</span>
        <span>${escapeHtml(item.task_id || '无 task_id')}</span>
        <span>${escapeHtml(formatTime(item.created_at))}</span>
      </div>
      <strong>${escapeHtml(item.original_text || '')}</strong>
      <p>→ ${escapeHtml(item.corrected_text || '')}</p>
      ${item.notes ? `<p>${escapeHtml(item.notes)}</p>` : ''}
    </article>
  `).join('');
}

function renderSummary(snapshot) {
  const tasks = snapshot.tasks || [];
  const metrics = snapshot.metrics || [];
  const activeTasks = tasks.filter((t) => t.status === 'running').length;
  const primaryActive = metrics.reduce((sum, m) => sum + (m.primary?.active_units || 0), 0);
  const secondaryActive = metrics.reduce((sum, m) => sum + (m.secondary?.active_units || 0), 0);
  const totalTokens = metrics.reduce((sum, m) => sum + (m.primary?.total_tokens || 0) + (m.secondary?.total_tokens || 0), 0);
  document.getElementById('activeTasks').textContent = activeTasks;
  document.getElementById('primaryActive').textContent = primaryActive;
  document.getElementById('secondaryActive').textContent = secondaryActive;
  document.getElementById('totalTokens').textContent = formatNumber(totalTokens);
}

function getFilteredTasks(snapshot, workByTask) {
  let filteredTasks = snapshot.tasks || [];
  if (state.filter !== 'all') filteredTasks = filteredTasks.filter((task) => task.status === state.filter);
  if (state.currentOnly) filteredTasks = filteredTasks.filter((task) => task.is_current);
  filteredTasks = filteredTasks.filter((task) => taskMatchesModel(task, workByTask));
  filteredTasks = filteredTasks.filter((task) => taskMatchesSearch(task, workByTask));
  return filteredTasks;
}

function syncSelectionWithVisibleTasks(filteredTasks) {
  if (state.selectedTaskId && !filteredTasks.some((task) => task.task_id === state.selectedTaskId)) {
    state.selectedTaskId = null;
    renderDetailPlaceholder();
  }
}

function autoSelectSingleVisibleTask(filteredTasks) {
  if (state.selectedTaskId || filteredTasks.length !== 1) return;
  loadTaskDetail(filteredTasks[0].task_id);
}

function renderTasks(snapshot) {
  const container = document.getElementById('tasks');
  const metricsByTask = byTaskId(snapshot.metrics || []);
  const workByTask = {};
  for (const work of snapshot.work_units || []) {
    workByTask[work.task_id] ||= [];
    workByTask[work.task_id].push(work);
  }

  const filteredTasks = getFilteredTasks(snapshot, workByTask);
  syncSelectionWithVisibleTasks(filteredTasks);
  autoSelectSingleVisibleTask(filteredTasks);

  if (!filteredTasks.length) {
    container.className = 'tasks empty';
    container.textContent = '当前筛选条件下没有任务。';
    return filteredTasks;
  }

  container.className = 'tasks task-list';
  container.innerHTML = filteredTasks.map((task) => {
    const metrics = metricsByTask[task.task_id] || {};
    const works = workByTask[task.task_id] || [];
    const primary = works.find((w) => w.role === 'primary');
    const secondary = works.find((w) => w.role === 'secondary');
    const progress = task.progress_source === 'unknown' ? '--' : `${task.progress_percent}%`;
    const primaryShare = metrics.primary?.work_share_percent || 0;
    const secondaryShare = metrics.secondary?.work_share_percent || 0;
    const selected = task.task_id === state.selectedTaskId;
    return `
      <article class="task-row ${task.is_current ? 'current' : ''} ${selected ? 'selected' : ''}" data-task-id="${escapeHtml(task.task_id)}" role="button" tabindex="0" aria-selected="${selected}">
        <div class="task-main">
          <div class="task-title-line">
            <h2>${escapeHtml(task.display_title || task.title || task.task_id)}</h2>
            ${task.is_current ? '<span class="badge current">当前任务</span>' : ''}
          </div>
          <p class="task-meta">任务 ID：${escapeHtml(task.task_id)}</p>
        </div>

        <div class="task-status-block">
          <span class="status ${task.status}">${statusText(task.status)}</span>
          <div class="progress-row">
            <div class="bar"><i style="width:${task.progress_percent || 0}%"></i></div>
            <strong>${progress}</strong>
          </div>
          <p class="muted">进度来源：${progressSourceText(task.progress_source)}</p>
        </div>

        <div class="share-block">
          <div class="share-bar" aria-label="主副模型占比">
            <i class="share-primary" style="width:${primaryShare}%"></i>
            <i class="share-secondary" style="width:${secondaryShare}%"></i>
          </div>
          <div class="share-legend">
            <span>主模型占比 ${formatPercent(primaryShare)}</span>
            <span>副模型占比 ${formatPercent(secondaryShare)}</span>
          </div>
          <p class="muted">${shareSourceText(metrics.share_source)} · 主 ${formatNumber(metrics.primary?.total_tokens || 0)} / 副 ${formatNumber(metrics.secondary?.total_tokens || 0)} Token</p>
        </div>

        <div class="agent-block">
          <div class="agent-card">
            <span>主模型</span>
            <b>${escapeHtml(primary?.model || '未知')}</b>
            <p>${escapeHtml(activityText(primary, '暂无活动'))}</p>
          </div>
          <div class="agent-card secondary">
            <span>副模型</span>
            <b>${escapeHtml(secondary?.model || '无')}</b>
            <p>${escapeHtml(activityText(secondary, '未启用'))}</p>
          </div>
        </div>
      </article>
    `;
  }).join('');
}

function renderDetailPlaceholder() {
  const panel = document.getElementById('taskDetail');
  if (!panel) return;
  panel.className = 'detail-panel empty';
  panel.innerHTML = `
    <p class="detail-kicker">任务详情</p>
    <h2>请选择一个任务</h2>
    <p class="muted">点击左侧任务行后，将在这里显示基础信息、进度来源、主副模型流、事件时间线和 Token 指标。</p>
  `;
}

function renderDetailLoading(taskId) {
  const panel = document.getElementById('taskDetail');
  if (!panel) return;
  panel.className = 'detail-panel empty';
  panel.innerHTML = `
    <p class="detail-kicker">任务详情</p>
    <h2>正在加载任务详情…</h2>
    <p class="muted">任务 ID：${escapeHtml(taskId)}</p>
  `;
}

function renderDetailError(taskId, message) {
  const panel = document.getElementById('taskDetail');
  if (!panel) return;
  panel.className = 'detail-panel empty';
  panel.innerHTML = `
    <p class="detail-kicker">任务详情</p>
    <h2>详情加载失败</h2>
    <p class="muted">任务 ID：${escapeHtml(taskId)}</p>
    <p class="empty-note">${escapeHtml(message || '未知错误')}</p>
  `;
}

function renderStreamCard(stream, label, className = '', roleMetrics = {}, shareSource = 'unknown') {
  if (!stream || stream.work_units === 0) {
    return `
      <article class="stream-card ${className}">
        <header>
          <h4>${label}</h4>
          <span class="status unknown">未启用</span>
        </header>
        <p class="empty-note">暂无${label}流数据。</p>
      </article>
    `;
  }
  const models = (stream.models || []).length ? stream.models.join(' / ') : '未知';
  const latest = stream.latest_event_summary || '暂无近期事件';
  const tokenRows = [
    ['流内 Token', roleMetrics.total_tokens ?? stream.total_tokens ?? 0],
    ['输入 / 输出 / Reasoning', `${formatNumber(roleMetrics.input_tokens ?? stream.input_tokens)} / ${formatNumber(roleMetrics.output_tokens ?? stream.output_tokens)} / ${formatNumber(roleMetrics.reasoning_tokens ?? stream.reasoning_tokens)}`],
    ['缓存读写', `${formatNumber(roleMetrics.cache_read_tokens ?? stream.cache_read_tokens)} / ${formatNumber(roleMetrics.cache_write_tokens ?? stream.cache_write_tokens)}`],
    ['Token 占比', formatPercent(roleMetrics.work_share_percent ?? stream.token_share_percent ?? 0)],
    ['占比来源', shareSourceText(shareSource || stream.share_source)],
  ];
  const metaRows = [
    ['开始 / 结束', `${formatTime(stream.started_at)} / ${formatTime(stream.ended_at)}`],
    ['活跃工作单元', `${formatNumber(stream.active_units)} / ${formatNumber(stream.work_units)}`],
    ['工具调用 / 消息', `${formatNumber(stream.tool_call_count)} / ${formatNumber(stream.message_count)}`],
    ['事件数', stream.event_count || 0],
    ['最近事件时间', formatTime(stream.latest_event_at)],
    ['最近工作更新时间', formatTime(stream.last_update_at)],
    ['最新事件摘要', latest],
  ];
  return `
    <article class="stream-card ${className}">
      <header>
        <h4>${label}</h4>
        <span class="status ${stream.status === 'running' ? 'running' : 'unknown'}">${streamStatusText(stream.status)}</span>
      </header>
      <p>模型：${escapeHtml(models)}</p>
      <p>活动判断：${escapeHtml(activityText({ current_activity: stream.current_activity || 'idle' }, '暂无活动'))}</p>
      <div class="stream-meta-grid">
        ${metaRows.map(([rowLabel, value]) => `<div><span>${rowLabel}</span><strong>${escapeHtml(value)}</strong></div>`).join('')}
      </div>
      <div class="stream-detail-grid">
        ${tokenRows.map(([rowLabel, value]) => `<div><span>${rowLabel}</span><strong>${escapeHtml(value)}</strong></div>`).join('')}
      </div>
    </article>
  `;
}

function renderMetricList(metrics) {
  if (!metrics) {
    return '<p class="empty-note">暂无 Token 指标。</p>';
  }
  const primary = metrics.primary || {};
  const secondary = metrics.secondary || {};
  const rows = [
    ['总 Token', (primary.total_tokens || 0) + (secondary.total_tokens || 0)],
    ['主模型 Token', primary.total_tokens || 0],
    ['副模型 Token', secondary.total_tokens || 0],
    ['输入 Token', (primary.input_tokens || 0) + (secondary.input_tokens || 0)],
    ['输出 Token', (primary.output_tokens || 0) + (secondary.output_tokens || 0)],
    ['Reasoning Token', (primary.reasoning_tokens || 0) + (secondary.reasoning_tokens || 0)],
    ['缓存读取', (primary.cache_read_tokens || 0) + (secondary.cache_read_tokens || 0)],
    ['缓存写入', (primary.cache_write_tokens || 0) + (secondary.cache_write_tokens || 0)],
  ];
  return `
    <div class="metric-list">
      ${rows.map(([label, value]) => `<div><span>${label}</span><strong>${formatNumber(value)}</strong></div>`).join('')}
    </div>
    <p class="muted">占比来源：${shareSourceText(metrics.share_source)}</p>
  `;
}

function renderTimeline(events) {
  if (!events || !events.length) {
    return '<p class="empty-note">暂无近期事件。</p>';
  }
  return `
    <ol class="timeline">
      ${events.slice(-12).reverse().map((event) => `
        <li>
          <time>${formatTime(event.timestamp)}</time>
          <p>${escapeHtml(event.summary || '无摘要')}</p>
          <div class="timeline-meta muted">
            <span>${roleText(event.role)}</span>
            <span>${escapeHtml(eventTypeText(event.type || 'event'))}</span>
            <span>来源：${escapeHtml(sourceText(event.raw_source || 'unknown'))}</span>
            <span>${escapeHtml(event.session_id || '')}</span>
          </div>
        </li>
      `).join('')}
    </ol>
  `;
}

function renderTaskDetail(detail) {
  const panel = document.getElementById('taskDetail');
  if (!panel) return;
  const task = detail.task || {};
  const metrics = detail.metrics;
  const progress = task.progress_source === 'unknown' ? '--' : `${task.progress_percent || 0}%`;
  panel.className = 'detail-panel';
  panel.innerHTML = `
    <p class="detail-kicker">任务详情</p>
    <h2>${escapeHtml(task.display_title || task.title || task.task_id || '未命名任务')}</h2>
    <p class="muted">任务 ID：${escapeHtml(task.task_id || '未知')}</p>

    <section class="detail-section">
      <h3>基础信息</h3>
      <div class="detail-grid">
        <div class="detail-item"><span>状态</span><b>${statusText(task.status)}</b></div>
        <div class="detail-item"><span>当前任务</span><b>${task.is_current ? '是' : '否'}</b></div>
        <div class="detail-item"><span>开始时间</span><b>${formatTime(task.started_at)}</b></div>
        <div class="detail-item"><span>更新时间</span><b>${formatTime(task.updated_at)}</b></div>
      </div>
    </section>

    <section class="detail-section">
      <h3>进度来源</h3>
      <div class="progress-row">
        <div class="bar"><i style="width:${task.progress_percent || 0}%"></i></div>
        <strong>${progress}</strong>
      </div>
      <p class="muted">${progressSourceText(task.progress_source)}</p>
    </section>

    <section class="detail-section">
      <h3>主模型流 / 副模型流</h3>
      <div class="stream-grid">
        ${renderStreamCard(detail.streams?.primary, '主模型', '', metrics?.primary || {}, metrics?.share_source)}
        ${renderStreamCard(detail.streams?.secondary, '副模型', 'secondary', metrics?.secondary || {}, metrics?.share_source)}
      </div>
    </section>

    <section class="detail-section">
      <h3>Token 指标</h3>
      ${renderMetricList(metrics)}
    </section>

    <section class="detail-section">
      <h3>近期事件时间线</h3>
      ${renderTimeline(detail.events || [])}
    </section>
  `;
}

async function loadTaskDetail(taskId) {
  state.selectedTaskId = taskId;
  const requestId = ++state.detailRequestId;
  if (state.snapshot) renderTasks(state.snapshot);
  renderDetailLoading(taskId);
  try {
    const response = await fetch(`/api/tasks/${encodeURIComponent(taskId)}`, { cache: 'no-store' });
    if (!response.ok) throw new Error(`HTTP ${response.status}`);
    const detail = await response.json();
    if (requestId !== state.detailRequestId) return;
    renderTaskDetail(detail);
  } catch (error) {
    if (requestId !== state.detailRequestId) return;
    renderDetailError(taskId, error.message);
  }
}

function escapeHtml(value) {
  return String(value ?? '').replace(/[&<>'"]/g, (c) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', "'": '&#39;', '"': '&quot;' }[c]));
}

function applySnapshot(snapshot) {
  state.snapshot = snapshot;
  state.connection = state.snapshot?.connection || {
    status: 'connected',
    latest_update_at: state.snapshot?.updated_at,
  };
  renderConnectionStatus(state.connection);
  updateModelOptions(state.snapshot);
  renderSummary(state.snapshot);
  renderEvaluationPanel(state.snapshot);
  renderFeedbackList(state.snapshot);
  renderTasks(state.snapshot);
  if (state.selectedTaskId && !(state.snapshot.tasks || []).some((task) => task.task_id === state.selectedTaskId)) {
    state.selectedTaskId = null;
    renderDetailPlaceholder();
  }
}

async function refresh() {
  try {
    const response = await fetch('/api/tasks', { cache: 'no-store' });
    if (!response.ok) throw new Error(`HTTP ${response.status}`);
    applySnapshot(await response.json());
  } catch (error) {
    renderConnectionIssue(error);
  }
}

function startPollingFallback() {
  if (state.pollTimer) return;
  state.pollTimer = setInterval(refresh, 5000);
}

function connectEventStream() {
  if (!window.EventSource) {
    startPollingFallback();
    return;
  }

  if (state.eventSource) {
    state.eventSource.close();
  }

  const source = new EventSource('/events');
  state.eventSource = source;

  source.addEventListener('tasks', (event) => {
    try {
      const payload = JSON.parse(event.data);
      if (payload?.snapshot) {
        applySnapshot(payload.snapshot);
      }
    } catch (error) {
      console.warn('Failed to parse SSE payload', error);
    }
  });

  source.onerror = () => {
    renderConnectionStatus({ status: 'degraded', latest_update_at: Date.now() / 1000 });
    startPollingFallback();
  };
}

document.querySelectorAll('.toolbar button').forEach((button) => {
  button.addEventListener('click', () => {
    document.querySelectorAll('.toolbar button').forEach((b) => b.classList.remove('active'));
    button.classList.add('active');
    state.filter = button.dataset.filter;
    if (state.snapshot) renderTasks(state.snapshot);
  });
});

document.getElementById('searchKeyword')?.addEventListener('input', (event) => {
  state.searchKeyword = event.target.value;
  if (state.snapshot) renderTasks(state.snapshot);
});

document.getElementById('currentOnly')?.addEventListener('change', (event) => {
  state.currentOnly = event.target.checked;
  if (state.snapshot) renderTasks(state.snapshot);
});

document.getElementById('modelFilter')?.addEventListener('change', (event) => {
  state.modelFilter = event.target.value;
  if (state.snapshot) renderTasks(state.snapshot);
});

document.getElementById('refreshButton')?.addEventListener('click', () => {
  refresh();
});

document.getElementById('tasks')?.addEventListener('click', (event) => {
  const row = event.target.closest('[data-task-id]');
  if (!row) return;
  loadTaskDetail(row.dataset.taskId);
});

document.getElementById('tasks')?.addEventListener('keydown', (event) => {
  if (event.key !== 'Enter' && event.key !== ' ') return;
  const row = event.target.closest('[data-task-id]');
  if (!row) return;
  event.preventDefault();
  loadTaskDetail(row.dataset.taskId);
});

renderDetailPlaceholder();
refresh();
connectEventStream();
if (!window.EventSource) {
  setInterval(refresh, 5000);
} else {
  startPollingFallback();
}


async function submitFeedback(event) {
  event.preventDefault();
  const payload = {
    task_id: document.getElementById('feedbackTaskId')?.value || '',
    category: document.getElementById('feedbackCategory')?.value || 'title_correction',
    original_text: document.getElementById('feedbackOriginalText')?.value || '',
    corrected_text: document.getElementById('feedbackCorrectedText')?.value || '',
    notes: document.getElementById('feedbackNotes')?.value || '',
  };
  const response = await fetch('/api/feedback', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(payload),
  });
  if (!response.ok) throw new Error(`HTTP ${response.status}`);
  document.getElementById('recalibrationStatus').textContent = '反馈已提交';
  refresh();
}

async function triggerRecalibration() {
  const response = await fetch('/api/recalibration/run', { method: 'POST' });
  if (!response.ok) throw new Error(`HTTP ${response.status}`);
  const data = await response.json();
  document.getElementById('recalibrationStatus').textContent = `重校准完成：生成 ${data.report?.generated_rule_count || 0} 条规则`;
  refresh();
}

document.getElementById('feedbackForm')?.addEventListener('submit', (event) => {
  submitFeedback(event).catch((error) => {
    document.getElementById('recalibrationStatus').textContent = `反馈提交失败：${error.message}`;
  });
});

document.getElementById('recalibrationButton')?.addEventListener('click', () => {
  triggerRecalibration().catch((error) => {
    document.getElementById('recalibrationStatus').textContent = `重校准失败：${error.message}`;
  });
});

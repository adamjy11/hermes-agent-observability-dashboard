const state = {
  snapshot: null,
  filter: 'all',
  searchKeyword: '',
  currentOnly: false,
  modelFilter: 'all',
  selectedTaskId: null,
  detailRequestId: 0,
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

function renderStreamCard(stream, label, className = '') {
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
  return `
    <article class="stream-card ${className}">
      <header>
        <h4>${label}</h4>
        <span class="status ${stream.status === 'running' ? 'running' : 'unknown'}">${streamStatusText(stream.status)}</span>
      </header>
      <p>模型：${escapeHtml(models)}</p>
      <p>工作单元：${formatNumber(stream.work_units)} · 活跃：${formatNumber(stream.active_units)} · 工具调用：${formatNumber(stream.tool_call_count)} · 消息：${formatNumber(stream.message_count)}</p>
      <p>活动判断：${escapeHtml(activityText({ current_activity: stream.current_activity || 'idle' }, '暂无活动'))}</p>
      <p>最新事件：${escapeHtml(latest)}</p>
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
          <span class="muted">${roleText(event.role)} · ${escapeHtml(event.type || 'event')} · ${escapeHtml(event.session_id || '')}</span>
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
        ${renderStreamCard(detail.streams?.primary, '主模型')}
        ${renderStreamCard(detail.streams?.secondary, '副模型', 'secondary')}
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

async function refresh() {
  const connection = document.getElementById('connection');
  try {
    const response = await fetch('/api/tasks', { cache: 'no-store' });
    if (!response.ok) throw new Error(`HTTP ${response.status}`);
    state.snapshot = await response.json();
    connection.textContent = '已连接';
    connection.className = 'connection connected';
    updateModelOptions(state.snapshot);
    renderSummary(state.snapshot);
    renderTasks(state.snapshot);
    if (state.selectedTaskId && !(state.snapshot.tasks || []).some((task) => task.task_id === state.selectedTaskId)) {
      state.selectedTaskId = null;
      renderDetailPlaceholder();
    }
  } catch (error) {
    connection.textContent = '连接失败';
    connection.className = 'connection disconnected';
    document.getElementById('tasks').className = 'tasks empty';
    document.getElementById('tasks').textContent = `加载失败：${error.message}`;
  }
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
setInterval(refresh, 5000);

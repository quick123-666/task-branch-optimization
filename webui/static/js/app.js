/**
 * Task Branch UI v5
 */

const API = '/api';
const SESSION_KEY = 'tb_session';
const state = {
  config: null,
  tasks: [],
  currentTask: null,
  branches: [],
  tree: [],
  currentBranchId: null,
  chatMessages: [],
  detailTab: 'history',
  drawerOpen: false,
  sidebarView: 'tasks',
  sidebarOpen: false,
  selectedMerge: new Set(),
  lastEval: null,
  lastMerge: null,
  sending: false,
  filter: '',
  taskSearching: false,
  taskSearchTimer: null,
  knowledgeQuery: '',
  knowledgeResults: [],
  knowledgeSearching: false,
  knowledgeSearchTimer: null,
  knowledgeMode: 'keyword',
  chatLoadSeq: 0,
  branchPanelOpen: false,
  hideMergedBranches: false,
  ctxMenu: null,
  weatherOpen: false,
  weatherLoading: false,
  scheduledJobs: [],
};

const $ = (s) => document.querySelector(s);

function getChatMessagesEl() {
  const area = $('#chat-area');
  if (!area) return null;
  return area.querySelector('.chat-messages') || area;
}

function requireTask(message = '请先选择一个任务') {
  if (!state.currentTask?.task_id) {
    toast(message, 'error');
    return null;
  }
  return state.currentTask.task_id;
}

function requireBranch(message = '请先选择一个分支') {
  if (!state.currentBranchId) {
    toast(message, 'info');
    return null;
  }
  return state.currentBranchId;
}

function normalizeTasks(raw) {
  if (!raw) return [];
  if (Array.isArray(raw)) {
    return raw.map((t) => ({ ...t, task_id: t.task_id || t.id })).filter((t) => t.task_id);
  }
  if (typeof raw === 'object') {
    return Object.values(raw).map((t) => ({ ...t, task_id: t.task_id || t.id })).filter((t) => t.task_id);
  }
  return [];
}

function readSession() {
  try {
    const raw = localStorage.getItem(SESSION_KEY);
    return raw ? JSON.parse(raw) : null;
  } catch {
    return null;
  }
}

function saveSession() {
  if (!state.currentTask?.task_id) {
    localStorage.removeItem(SESSION_KEY);
    return;
  }
  localStorage.setItem(SESSION_KEY, JSON.stringify({
    taskId: state.currentTask.task_id,
    branchId: state.currentBranchId || null,
  }));
}

function previewText(text, max = 72) {
  const oneLine = (text || '').replace(/\s+/g, ' ').trim();
  if (oneLine.length <= max) return oneLine;
  return `${oneLine.slice(0, max)}…`;
}

async function api(path, opts = {}) {
  const res = await fetch(`${API}${path}`, {
    headers: { 'Content-Type': 'application/json', ...(opts.headers || {}) },
    ...opts,
  });
  const data = await res.json().catch(() => ({}));
  if (!res.ok) throw new Error(data.detail || data.message || `请求失败 (${res.status})`);
  return data;
}

function toast(msg, type = 'info') {
  const el = document.createElement('div');
  el.className = `toast ${type}`;
  el.textContent = msg;
  $('#toasts').appendChild(el);
  setTimeout(() => el.remove(), 4000);
}

function esc(t) {
  const d = document.createElement('div');
  d.textContent = t;
  return d.innerHTML;
}

function fmtTime(ts) {
  if (!ts) return '—';
  const d = typeof ts === 'number' ? new Date(ts * 1000) : new Date(ts);
  return Number.isNaN(d.getTime()) ? '—' : d.toLocaleString('zh-CN', { month: '2-digit', day: '2-digit', hour: '2-digit', minute: '2-digit' });
}

function shortId(id) {
  return id ? id.replace(/^(task_|branch_)/, '').slice(0, 8) : '';
}

const STATUS = {
  pending: '待处理', running: '进行中', completed: '已完成',
  active: '活跃', merged: '已合并', pruned: '已剪枝', failed: '失败',
};

function scoreTag(score) {
  if (score == null) return '<span class="tag tag-score-none">—</span>';
  const cls = score >= 7 ? 'high' : score >= 4 ? 'mid' : 'low';
  return `<span class="tag tag-score-${cls}">${score.toFixed(1)}</span>`;
}

function statusTag(s) {
  const map = { active: 'tag-active', completed: 'tag-completed', merged: 'tag-merged', pruned: 'tag-pruned' };
  return `<span class="tag ${map[s] || 'tag-depth'}">${STATUS[s] || s}</span>`;
}

function md(text) {
  let h = esc(text);
  h = h.replace(/```([\s\S]*?)```/g, (_, c) => `<pre><code>${c.trim()}</code></pre>`);
  h = h.replace(/`([^`]+)`/g, '<code>$1</code>');
  h = h.replace(/\*\*([^*]+)\*\*/g, '<strong>$1</strong>');
  return h.replace(/\n/g, '<br>');
}

/* ---- Overlay ---- */
function openOverlay(id) {
  const el = document.getElementById(id);
  if (el) { el.hidden = false; document.body.style.overflow = 'hidden'; }
}

function closeOverlay(id) {
  const el = document.getElementById(id);
  if (el) { el.hidden = true; document.body.style.overflow = ''; }
}

function getOpenOverlay() {
  return [...document.querySelectorAll('.overlay')].find((ov) => !ov.hidden) || null;
}

function closeMergeModal(clearSelection = true) {
  if (clearSelection) {
    state.selectedMerge.clear();
    renderTree();
    updateButtons();
  }
  $('#merge-result')?.classList.add('hidden');
  closeOverlay('overlay-merge');
}

function closeOverlayFromButton(id) {
  if (id === 'overlay-merge') closeMergeModal(true);
  else closeOverlay(id);
}

function hideContextMenu() {
  const menu = $('#ctx-menu');
  if (menu) menu.hidden = true;
  state.ctxMenu = null;
}

function buildContextMenuItems(type, id) {
  if (type === 'task') {
    return [
      { action: 'open', label: '打开任务' },
      { action: 'delete', label: '删除任务', danger: true, divider: true },
    ];
  }
  if (type === 'branch') {
    const b = state.branches.find((x) => x.branch_id === id);
    const inMerge = state.selectedMerge.has(id);
    return [
      { action: 'open', label: '打开对话' },
      { action: 'fork', label: '分叉' },
      { action: 'evaluate', label: '评估' },
      { action: 'merge-target', label: '设为合并目标' },
      { action: 'merge-toggle', label: inMerge ? '移出合并选择' : '加入合并选择' },
      {
        action: 'delete',
        label: '删除分支',
        danger: true,
        divider: true,
        disabled: b?.depth === 0,
        title: b?.depth === 0 ? '不能删除主分支' : '',
      },
    ];
  }
  return [];
}

function renderContextMenu(type, id) {
  const menu = $('#ctx-menu');
  if (!menu) return;
  menu.innerHTML = buildContextMenuItems(type, id).map((item) => {
    const divider = item.divider ? '<div class="ctx-divider"></div>' : '';
    const title = item.title ? ` title="${esc(item.title)}"` : '';
    const disabled = item.disabled ? ' disabled' : '';
    return `${divider}<button type="button" class="ctx-item ${item.danger ? 'ctx-danger' : ''}" data-action="${item.action}"${title}${disabled}>${esc(item.label)}</button>`;
  }).join('');
  menu.querySelectorAll('[data-action]').forEach((btn) => {
    btn.addEventListener('click', (e) => {
      e.stopPropagation();
      handleContextAction(btn.dataset.action);
    });
  });
}

function showContextMenu(e, type, id) {
  e.preventDefault();
  e.stopPropagation();
  const menu = $('#ctx-menu');
  if (!menu || !id) return;
  state.ctxMenu = { type, id };
  renderContextMenu(type, id);
  menu.hidden = false;
  menu.style.left = `${e.clientX}px`;
  menu.style.top = `${e.clientY}px`;
  requestAnimationFrame(() => {
    const rect = menu.getBoundingClientRect();
    if (rect.right > window.innerWidth) menu.style.left = `${Math.max(8, window.innerWidth - rect.width - 8)}px`;
    if (rect.bottom > window.innerHeight) menu.style.top = `${Math.max(8, window.innerHeight - rect.height - 8)}px`;
  });
}

async function handleContextAction(action) {
  const ctx = state.ctxMenu;
  hideContextMenu();
  if (!ctx) return;
  const { type, id } = ctx;

  if (action === 'open') {
    if (type === 'task') await selectTask(id, { force: true });
    else await selectBranch(id, { fromTree: true, force: true });
    return;
  }
  if (type === 'task') {
    if (action === 'delete') await deleteTaskById(id);
    return;
  }
  if (type === 'branch') {
    if (action === 'fork') {
      await selectBranch(id, { fromTree: true, force: true });
      openForkModal();
      return;
    }
    if (action === 'evaluate') {
      await selectBranch(id, { fromTree: true, force: true });
      await evaluateBranch();
      return;
    }
    if (action === 'merge-target') {
      await selectBranch(id, { fromTree: true, force: true });
      toast('已设为合并目标（当前选中分支）', 'info');
      return;
    }
    if (action === 'merge-toggle') {
      if (state.selectedMerge.has(id)) state.selectedMerge.delete(id);
      else state.selectedMerge.add(id);
      renderTree();
      updateButtons();
      return;
    }
    if (action === 'delete') await deleteBranch(id);
  }
}

function setupContextMenu() {
  const menu = $('#ctx-menu');
  menu?.addEventListener('click', (e) => e.stopPropagation());
  document.addEventListener('click', hideContextMenu);
  document.addEventListener('keydown', (e) => { if (e.key === 'Escape') hideContextMenu(); });
  document.addEventListener('scroll', hideContextMenu, true);
  $('#task-list')?.addEventListener('contextmenu', (e) => {
    const card = e.target.closest('.task-card');
    if (!card?.dataset.id) return;
    showContextMenu(e, 'task', card.dataset.id);
  });
}

function closeAllOverlays() {
  hideContextMenu();
  state.selectedMerge.clear();
  document.querySelectorAll('.overlay').forEach((ov) => { ov.hidden = true; });
  document.body.style.overflow = '';
}

function clearTaskSelection(message) {
  state.currentTask = null;
  state.currentBranchId = null;
  state.branches = [];
  state.tree = [];
  state.chatMessages = [];
  state.selectedMerge.clear();
  state.lastEval = null;
  state.lastMerge = null;
  closeAllOverlays();
  closeBranchPanel();
  localStorage.removeItem(SESSION_KEY);
  renderTasks();
  updateHeader();
  renderTree();
  showHero();
  renderDetail();
  updateButtons();
  if (message) toast(message, 'info');
}

function setupOverlayHandlers() {
  document.addEventListener('click', (e) => {
    const closeBtn = e.target.closest('[data-close]');
    if (closeBtn?.dataset.close) {
      e.preventDefault();
      closeOverlayFromButton(closeBtn.dataset.close);
      return;
    }
    const ov = e.target.closest('.overlay');
    if (ov && e.target === ov) closeOverlayFromButton(ov.id);
  });

  document.addEventListener('keydown', (e) => {
    if (e.key !== 'Escape') return;
    const ov = getOpenOverlay();
    if (!ov) return;
    closeOverlayFromButton(ov.id);
  });
}

/* ---- Config / Health ---- */
async function loadConfig() {
  try {
    state.config = await api('/config');
    $('#input-type').innerHTML = (state.config.task_types || [])
      .map((t) => `<option value="${t.id}">${t.name}</option>`).join('');
    $('#input-strategy').innerHTML = (state.config.merge_strategies || [])
      .map((s) => `<option value="${s.id}">${s.name} — ${s.description}</option>`).join('');
    if (state.config) {
      updateComposerFooter();
      const kBadge = $('#knowledge-count');
      if (kBadge) {
        kBadge.textContent = state.config.knowledge_db_exists ? 'DB' : '无库';
        kBadge.title = state.config.knowledge_db_path || '';
      }
    }
    const weatherCity = $('#weather-city');
    if (weatherCity && state.config?.weather_default_city) {
      weatherCity.placeholder = `城市，默认 ${state.config.weather_default_city}`;
    }
    const badge = $('#status-badge');
    if (badge && state.config) {
      const parts = [];
      if (state.config.agent_tools_count > 0) parts.push(`工具 ${state.config.agent_tools_count}`);
      if (state.config.exec_tools_enabled) parts.push('Exec');
      if (state.config.memory_fts_enabled) parts.push('FTS');
      if (state.config.mcp_enabled) parts.push('MCP');
      if (state.config.telegram_enabled) parts.push('TG');
      if (state.config.skill_packages_count) parts.push(`Skill ${state.config.skill_packages_count}`);
      if (parts.length) badge.title = parts.join(' · ');
    }
    updateRailBadges();
    if (state.sidebarView === 'settings') renderSettingsPanel();
  } catch (_) {}
}

function updateComposerFooter() {
  const cfg = state.config;
  const modelEl = $('#composer-model');
  const toolsEl = $('#composer-tools');
  const branchEl = $('#composer-branch');
  if (modelEl && cfg) {
    modelEl.textContent = cfg.default_model ? cfg.default_model.split('/').pop() : '默认模型';
    modelEl.title = cfg.default_model || '';
  }
  if (toolsEl && cfg) {
    toolsEl.textContent = cfg.agent_tools_count ? `${cfg.agent_tools_count} 工具` : '无工具';
    toolsEl.title = (cfg.agent_skills_loaded || []).join(', ') || 'Agent 工具';
  }
  if (branchEl) {
    const b = state.branches.find((x) => x.branch_id === state.currentBranchId);
    branchEl.textContent = b
      ? (b.task_description || shortId(state.currentBranchId)).slice(0, 24)
      : '未选分支';
  }
}

function setSidebarView(view) {
  state.sidebarView = view;
  document.querySelectorAll('.rail-btn[data-sidebar]').forEach((btn) => {
    btn.classList.toggle('active', btn.dataset.sidebar === view);
  });
  document.querySelectorAll('.sidebar-view').forEach((el) => {
    el.classList.toggle('active', el.id === `sidebar-view-${view}`);
  });
  refreshSidebarView(view);
}

function handleRailAction(action) {
  document.querySelectorAll('.rail-btn[data-sidebar]').forEach((b) => b.classList.remove('active'));
  if (action === 'new-task') {
    openOverlay('overlay-create');
    return;
  }
  if (action === 'inspector') {
    toggleDrawer();
  }
}

function setRailBadge(sel, count) {
  const el = $(sel);
  if (!el) return;
  if (!count) {
    el.classList.add('hidden');
    return;
  }
  el.textContent = String(count);
  el.classList.remove('hidden');
}

function updateRailBadges() {
  const cfg = state.config;
  if (cfg) {
    setRailBadge('#rail-badge-tools', cfg.agent_tools_count);
    setRailBadge('#rail-badge-skills', cfg.skill_packages_count);
  }
  setRailBadge('#rail-badge-scheduled', (state.scheduledJobs || []).length);
}

function cfgBool(v) {
  return v ? '<span class="on">已启用</span>' : '<span class="off">未启用</span>';
}

const SETTINGS_SECTIONS = {
  llm: 'LLM 与天气',
  knowledge: '知识库',
  fork: '分叉与自动合并',
  agent: 'Agent 与 Skill',
  scheduler: '定时调度',
  integration: 'MCP / Telegram',
};

function renderConfigField(field, values) {
  const key = field.key;
  const val = values[key];
  const tag = field.restart
    ? '<span class="config-field-tag restart">需重启</span>'
    : field.hot
      ? '<span class="config-field-tag hot">即时生效</span>'
      : '';
  const hint = field.hint ? `<div class="config-field-hint">${esc(field.hint)}</div>` : '';

  if (field.type === 'bool') {
    return `<div class="config-field">
      <label class="config-check">
        <input type="checkbox" data-cfg-key="${esc(key)}" ${val ? 'checked' : ''}>
        <span>${esc(field.label)}${tag}</span>
      </label>${hint}
    </div>`;
  }
  if (field.type === 'select') {
    const opts = (field.options || []).map((o) =>
      `<option value="${esc(o.id)}" ${o.id === val ? 'selected' : ''}>${esc(o.name)}</option>`,
    ).join('');
    return `<div class="config-field">
      <label for="cfg-${esc(key)}">${esc(field.label)}${tag}</label>
      <select id="cfg-${esc(key)}" data-cfg-key="${esc(key)}">${opts}</select>${hint}
    </div>`;
  }
  const inputType = field.type === 'number' ? 'number' : 'text';
  const min = field.min != null ? ` min="${field.min}"` : '';
  const max = field.max != null ? ` max="${field.max}"` : '';
  const ph = field.placeholder ? ` placeholder="${esc(field.placeholder)}"` : '';
  return `<div class="config-field">
    <label for="cfg-${esc(key)}">${esc(field.label)}${tag}</label>
    <input type="${inputType}" id="cfg-${esc(key)}" data-cfg-key="${esc(key)}" value="${esc(String(val ?? ''))}"${min}${max}${ph}>${hint}
  </div>`;
}

function renderSettingsPanel() {
  const box = $('#settings-panel');
  if (!box) return;
  const c = state.config;
  if (!c) {
    box.innerHTML = '<div class="placeholder">加载配置中…</div>';
    return;
  }

  const fields = c.editable_fields || [];
  const values = c.editable_values || {};
  const envHint = c.env_file_exists
    ? `写入 <code>${esc(c.env_file_path || '.env')}</code>`
    : '将创建项目根目录 <code>.env</code> 文件';

  let html = `<form id="form-settings" class="config-form">
    <div class="config-hint">可编辑项会${envHint}。带 <span class="config-field-tag hot">即时生效</span> 的保存后立刻可用；带 <span class="config-field-tag restart">需重启</span> 的要重启 <code>python webui/start.py</code>。</div>
    <div class="config-readonly">API Key（OPENAI_API_KEY 等）涉及敏感信息，请直接在 .env 文件中配置，不在此界面展示。</div>`;

  const sectionOrder = ['llm', 'knowledge', 'fork', 'agent', 'scheduler', 'integration'];
  const bySection = {};
  fields.forEach((f) => {
    const sec = f.section || 'other';
    if (!bySection[sec]) bySection[sec] = [];
    bySection[sec].push(f);
  });

  sectionOrder.forEach((sec) => {
    const secFields = bySection[sec];
    if (!secFields?.length) return;
    html += `<div class="config-block"><h4>${SETTINGS_SECTIONS[sec] || sec}</h4>`;
    html += secFields.map((f) => renderConfigField(f, values)).join('');
    html += '</div>';
  });

  html += `<div class="config-block"><h4>运行时只读</h4>
    ${cfgKv('当前检测模型', esc(c.default_model))}
    ${cfgKv('厂商', esc(c.active_provider || '—'))}
    ${cfgKv('Agent 工具数', String(c.agent_tools_count ?? 0))}
    ${cfgKv('Skill 包数', String(c.skill_packages_count ?? 0))}
    ${cfgKv('知识库状态', c.knowledge_db_exists ? '<span class="on">已就绪</span>' : '<span class="off">未找到</span>')}
    ${cfgKv('Telegram', c.telegram_running ? '<span class="on">运行中</span>' : cfgBool(c.telegram_enabled))}
  </div></form>`;

  box.innerHTML = html;
}

async function saveSettings() {
  const form = $('#form-settings');
  if (!form) return;
  const updates = {};
  form.querySelectorAll('[data-cfg-key]').forEach((el) => {
    const key = el.dataset.cfgKey;
    if (el.type === 'checkbox') updates[key] = el.checked;
    else if (el.type === 'number') updates[key] = Number(el.value);
    else updates[key] = el.value;
  });
  const btn = $('#btn-settings-save');
  if (btn) {
    btn.disabled = true;
    btn.textContent = '保存中…';
  }
  try {
    const r = await api('/config', { method: 'PATCH', body: JSON.stringify({ updates }) });
    state.config = r.config || state.config;
    toast(r.message || '配置已保存', 'success');
    if (r.restart_required?.length) {
      toast(`需重启后生效: ${r.restart_required.join(', ')}`, 'info');
    }
    renderSettingsPanel();
    updateComposerFooter();
    updateRailBadges();
    const weatherCity = $('#weather-city');
    if (weatherCity && state.config?.weather_default_city) {
      weatherCity.placeholder = `城市，默认 ${state.config.weather_default_city}`;
    }
  } catch (err) {
    toast(err.message, 'error');
  } finally {
    if (btn) {
      btn.disabled = false;
      btn.textContent = '保存';
    }
  }
}

function cfgKv(label, value) {
  return `<div class="config-kv"><span>${esc(label)}</span><span>${value}</span></div>`;
}

function refreshSidebarView(view) {
  switch (view) {
    case 'tools':
      loadToolsPanel();
      break;
    case 'skills':
      loadSkillsPanel();
      break;
    case 'mcp':
      loadMcpPanel();
      break;
    case 'scheduled':
      loadScheduledJobs();
      break;
    case 'settings':
      renderSettingsPanel();
      break;
    default:
      break;
  }
}

function openSidebar() {
  state.sidebarOpen = true;
  $('#sidebar-panel')?.classList.add('open');
  $('#sidebar-backdrop')?.classList.remove('hidden');
}

function closeSidebar() {
  state.sidebarOpen = false;
  $('#sidebar-panel')?.classList.remove('open');
  $('#sidebar-backdrop')?.classList.add('hidden');
}

function setupSidebarNav() {
  document.querySelectorAll('.rail-btn[data-sidebar]').forEach((btn) => {
    btn.addEventListener('click', () => {
      setSidebarView(btn.dataset.sidebar);
      if (window.matchMedia('(max-width: 820px)').matches) openSidebar();
    });
  });
  document.querySelectorAll('.rail-btn[data-action]').forEach((btn) => {
    btn.addEventListener('click', () => handleRailAction(btn.dataset.action));
  });
  $('#btn-mobile-nav')?.addEventListener('click', () => {
    if (state.sidebarOpen) closeSidebar();
    else openSidebar();
  });
  $('#sidebar-backdrop')?.addEventListener('click', closeSidebar);
  $('#btn-inspector')?.addEventListener('click', toggleDrawer);
  $('#btn-sched-sidebar-new')?.addEventListener('click', openScheduledModal);
  $('#btn-settings-refresh')?.addEventListener('click', () => loadConfig());
  $('#btn-settings-save')?.addEventListener('click', saveSettings);
}

async function checkHealth() {
  const badge = $('#status-badge');
  try {
    await api('/health');
    badge.textContent = '在线';
    badge.className = 'status-badge ok';
  } catch {
    badge.textContent = '离线';
    badge.className = 'status-badge err';
  }
}

function toggleWeatherPopover(force) {
  const pop = $('#weather-popover');
  if (!pop) return;
  const open = typeof force === 'boolean' ? force : !state.weatherOpen;
  state.weatherOpen = open;
  pop.classList.toggle('hidden', !open);
  if (open) $('#weather-city')?.focus();
}

function closeWeatherPopover() {
  if (state.weatherOpen) toggleWeatherPopover(false);
}

async function queryWeather() {
  const input = $('#weather-city');
  const result = $('#weather-result');
  if (!input || !result || state.weatherLoading) return;

  const city = input.value.trim();
  state.weatherLoading = true;
  result.className = 'weather-result';
  result.textContent = '查询中…';

  try {
    const q = city ? `?city=${encodeURIComponent(city)}` : '';
    const data = await api(`/weather${q}`);
    if (data.ok) {
      result.className = 'weather-result ok';
      result.textContent = data.summary || '查询成功';
    } else {
      result.className = 'weather-result err';
      result.textContent = data.error || '查询失败';
    }
  } catch (err) {
    result.className = 'weather-result err';
    result.textContent = err.message || '查询失败';
  } finally {
    state.weatherLoading = false;
  }
}

function setupWeather() {
  $('#btn-weather')?.addEventListener('click', (e) => {
    e.stopPropagation();
    toggleWeatherPopover();
  });
  $('#btn-weather-go')?.addEventListener('click', (e) => {
    e.stopPropagation();
    queryWeather();
  });
  $('#weather-city')?.addEventListener('keydown', (e) => {
    if (e.key === 'Enter') {
      e.preventDefault();
      queryWeather();
    }
    if (e.key === 'Escape') closeWeatherPopover();
  });
  document.addEventListener('click', (e) => {
    if (!state.weatherOpen) return;
    if (e.target.closest('#weather-popover') || e.target.closest('#btn-weather')) return;
    closeWeatherPopover();
  });
}

/* ---- Tasks ---- */
async function loadTasks(query = state.filter) {
  const q = (query || '').trim();
  const path = q ? `/tasks?q=${encodeURIComponent(q)}` : '/tasks';
  state.taskSearching = !!q;
  renderTasks();
  try {
    const data = await api(path);
    state.tasks = normalizeTasks(data.tasks);
    state.filter = q;
  } finally {
    state.taskSearching = false;
  }
  if (!state.tasks.length && !q) {
    clearTaskSelection();
    renderTasks();
    return;
  }
  if (state.currentTask?.task_id && !state.tasks.some((t) => t.task_id === state.currentTask.task_id)) {
    if (q) {
      renderTasks();
      return;
    }
    clearTaskSelection('当前任务已不存在，已取消选择');
    return;
  }
  renderTasks();
  if (!q) await restoreSession();
}

function scheduleTaskSearch(value) {
  state.filter = value;
  clearTimeout(state.taskSearchTimer);
  state.taskSearchTimer = setTimeout(() => loadTasks(value), 300);
}

async function restoreSession() {
  if (state.currentTask?.task_id) return;
  const saved = readSession();
  if (!saved?.taskId) return;
  if (!state.tasks.some((t) => t.task_id === saved.taskId)) {
    localStorage.removeItem(SESSION_KEY);
    return;
  }
  try {
    state.currentTask = await api(`/tasks/${saved.taskId}`);
    if (!state.currentTask?.task_id) {
      state.currentTask = { ...state.currentTask, task_id: saved.taskId };
    }
    state.selectedMerge.clear();
    state.lastEval = null;
    renderTasks();
    updateHeader();
    await loadTree(saved.taskId);
    updateButtons();
    if (saved.branchId && state.branches.some((b) => b.branch_id === saved.branchId)) {
      await selectBranch(saved.branchId);
    } else {
      await openTaskConversation(saved.taskId);
      saveSession();
    }
  } catch (err) {
    localStorage.removeItem(SESSION_KEY);
    toast(`恢复会话失败：${err.message}`, 'error');
  }
}

function renderTasks() {
  const box = $('#task-list');
  $('#task-count').textContent = state.tasks.length;
  if (state.taskSearching) {
    box.innerHTML = '<div class="placeholder">搜索中…</div>';
    return;
  }
  if (!state.tasks.length) {
    box.innerHTML = `<div class="placeholder">${state.filter ? '无匹配任务' : '暂无任务'}</div>`;
    return;
  }
  box.innerHTML = state.tasks.map((t) => `
    <div class="task-card ${t.task_id === state.currentTask?.task_id ? 'active' : ''}" data-id="${t.task_id}">
      <div class="task-card-title">${esc(t.description)}</div>
      <div class="task-card-meta"><span>${STATUS[t.status] || t.status}</span><span>${t.branch_count || 0} 分支</span></div>
    </div>`).join('');
  box.querySelectorAll('.task-card').forEach((el) => el.addEventListener('click', () => selectTask(el.dataset.id)));
}

/* ---- Knowledge search ---- */
function renderKnowledgeResults() {
  const box = $('#knowledge-results');
  if (!box) return;
  if (state.knowledgeSearching) {
    box.innerHTML = '<div class="placeholder">搜索中…</div>';
    return;
  }
  if (!state.knowledgeQuery.trim()) {
    box.innerHTML = '<div class="placeholder">输入关键词搜索 askdb 知识库</div>';
    $('#knowledge-count').textContent = state.config?.knowledge_db_exists ? 'DB' : '—';
    return;
  }
  $('#knowledge-count').textContent = String(state.knowledgeResults.length);
  if (!state.knowledgeResults.length) {
    box.innerHTML = '<div class="placeholder">无匹配知识</div>';
    return;
  }
  box.innerHTML = state.knowledgeResults.map((r) => {
    const type = r.knowledge_type || 'pattern';
    const label = type === 'anti-pattern' ? '反模式' : '模式';
    const conf = typeof r.confidence === 'number' ? r.confidence.toFixed(2) : '—';
    return `
      <div class="knowledge-card ${type}" title="${esc(r.content)}">
        <p class="knowledge-card-title">${esc(r.content)}</p>
        <div class="knowledge-card-meta">
          <span>${label}</span>
          <span>置信 ${conf}</span>
          <span>使用 ${r.used_count ?? 0}</span>
        </div>
      </div>`;
  }).join('');
}

async function searchKnowledge(query = state.knowledgeQuery) {
  const q = (query || '').trim();
  state.knowledgeQuery = q;
  if (!q) {
    state.knowledgeResults = [];
    renderKnowledgeResults();
    return;
  }
  state.knowledgeSearching = true;
  renderKnowledgeResults();
  try {
    const mode = state.knowledgeMode || 'keyword';
    const data = await api(`/knowledge/search?q=${encodeURIComponent(q)}&mode=${encodeURIComponent(mode)}&limit=12`);
    state.knowledgeResults = data.results || [];
    if (data.message && !data.db_exists) toast(data.message, 'info');
  } catch (err) {
    state.knowledgeResults = [];
    toast(err.message, 'error');
  } finally {
    state.knowledgeSearching = false;
    renderKnowledgeResults();
  }
}

function renderResourceCard(title, desc, tags = []) {
  const tagHtml = tags.map((t) => `<span class="resource-tag ${t.cls || ''}">${esc(t.text)}</span>`).join('');
  return `<div class="resource-card">
    <div class="resource-card-title">${esc(title)}</div>
    ${desc ? `<div class="resource-card-desc">${esc(desc)}</div>` : ''}
    ${tagHtml ? `<div class="resource-card-meta">${tagHtml}</div>` : ''}
  </div>`;
}

async function loadToolsPanel() {
  const box = $('#tools-list');
  const countEl = $('#tools-count');
  if (!box) return;
  box.innerHTML = '<div class="placeholder">加载中…</div>';
  try {
    const data = await api('/tools');
    const tools = data.tools || [];
    if (countEl) countEl.textContent = String(tools.length);
    setRailBadge('#rail-badge-tools', tools.length);
    if (!tools.length) {
      box.innerHTML = '<div class="placeholder">暂无可用工具</div>';
      return;
    }
    const statusTags = [
      { text: data.enabled ? 'Agent 已启用' : 'Agent 未启用', cls: data.enabled ? 'ok' : 'muted' },
    ];
    if (data.exec_tools_enabled) statusTags.push({ text: 'Exec 沙箱', cls: 'warn' });
    let html = `<div class="resource-card"><div class="resource-card-meta">${statusTags.map((t) => `<span class="resource-tag ${t.cls}">${esc(t.text)}</span>`).join('')}</div></div>`;
    html += tools.map((t) => renderResourceCard(
      t.name,
      t.description,
      [{ text: t.source || 'builtin' }],
    )).join('');
    box.innerHTML = html;
  } catch (err) {
    box.innerHTML = `<div class="placeholder">加载失败：${esc(err.message)}</div>`;
  }
}

async function loadSkillsPanel() {
  const box = $('#skills-list');
  const countEl = $('#skills-count');
  if (!box) return;
  box.innerHTML = '<div class="placeholder">加载中…</div>';
  try {
    const data = await api('/skills');
    const packages = data.packages || [];
    if (countEl) countEl.textContent = String(packages.length);
    setRailBadge('#rail-badge-skills', packages.length);
    if (!packages.length) {
      box.innerHTML = '<div class="placeholder">skills/ 目录暂无 Skill 包</div>';
      return;
    }
    let html = '';
    if (data.auto_capture) {
      html += '<div class="resource-card"><div class="resource-card-meta"><span class="resource-tag ok">自动沉淀已开启</span></div></div>';
    }
    html += packages.map((p) => renderResourceCard(
      p.name,
      p.description,
      [
        { text: p.source || 'manual' },
        { text: p.enabled ? '启用' : '禁用', cls: p.enabled ? 'ok' : 'muted' },
        ...(p.triggers?.length ? [{ text: `${p.triggers.length} 触发词` }] : []),
      ],
    )).join('');
    box.innerHTML = html;
  } catch (err) {
    box.innerHTML = `<div class="placeholder">加载失败：${esc(err.message)}</div>`;
  }
}

async function loadMcpPanel() {
  const box = $('#mcp-list');
  const countEl = $('#mcp-count');
  if (!box) return;
  box.innerHTML = '<div class="placeholder">加载中…</div>';
  try {
    const data = await api('/mcp');
    const servers = data.servers || [];
    const tools = data.registered_tools || [];
    if (countEl) countEl.textContent = data.enabled ? String(servers.length) : '关';
    if (!data.enabled) {
      box.innerHTML = '<div class="placeholder">MCP 未启用（.env 中 MCP_ENABLED=false）</div>';
      return;
    }
    if (!servers.length) {
      box.innerHTML = '<div class="placeholder">未配置 MCP 服务器（检查 mcp_servers.json）</div>';
      return;
    }
    let html = servers.map((s) => renderResourceCard(
      s.name,
      s.command ? `命令: ${s.command}` : '',
      (s.tools || []).map((t) => ({ text: t, cls: 'warn' })),
    )).join('');
    if (tools.length) {
      html += `<div class="resource-card"><div class="resource-card-title">已注册 ${tools.length} 个 MCP 工具</div></div>`;
    }
    box.innerHTML = html;
  } catch (err) {
    box.innerHTML = `<div class="placeholder">加载失败：${esc(err.message)}</div>`;
  }
}

function scheduleKnowledgeSearch(value) {
  state.knowledgeQuery = value;
  clearTimeout(state.knowledgeSearchTimer);
  if (!value.trim()) {
    state.knowledgeResults = [];
    renderKnowledgeResults();
    return;
  }
  state.knowledgeSearchTimer = setTimeout(() => searchKnowledge(value), 350);
}

function pickDefaultBranch(taskId) {
  const saved = readSession();
  if (saved?.taskId === taskId && saved.branchId) {
    if (state.branches.some((b) => b.branch_id === saved.branchId)) {
      return saved.branchId;
    }
  }
  const withChat = state.branches
    .filter((b) => (b.effective_message_count || b.own_message_count || 0) > 0)
    .sort((a, b) => (b.effective_message_count || 0) - (a.effective_message_count || 0));
  if (withChat.length) return withChat[0].branch_id;
  const main = state.branches.find((b) => b.depth === 0);
  return main?.branch_id || state.branches[0]?.branch_id || null;
}

async function openTaskConversation(taskId) {
  const branchId = pickDefaultBranch(taskId);
  if (branchId) {
    await selectBranch(branchId, { skipSave: false });
  } else {
    showHero();
    renderDetail();
  }
}

function isBranchDrawerMode() {
  return window.matchMedia('(max-width: 820px)').matches;
}

function openBranchPanel() {
  if (!state.currentTask) {
    toast('请先选择一个任务', 'info');
    return;
  }
  setSidebarView('branches');
  state.branchPanelOpen = true;
  if (isBranchDrawerMode()) {
    openSidebar();
  }
  $('#branch-panel')?.classList.add('open');
  $('#branch-backdrop')?.classList.remove('hidden');
}

function closeBranchPanel() {
  state.branchPanelOpen = false;
  $('#branch-panel')?.classList.remove('open');
  $('#branch-backdrop')?.classList.add('hidden');
}

function toggleBranchPanel() {
  if (state.branchPanelOpen) closeBranchPanel();
  else openBranchPanel();
}

async function selectTask(id, options = {}) {
  if (!id) {
    toast('无效的任务 ID', 'error');
    return;
  }
  if (state.currentTask?.task_id === id && !options.force) {
    clearTaskSelection('已取消任务选择');
    return;
  }
  try {
    state.currentTask = await api(`/tasks/${id}`);
    if (!state.currentTask?.task_id) {
      state.currentTask = { ...state.currentTask, task_id: id };
    }
    state.currentBranchId = null;
    state.chatMessages = [];
    state.selectedMerge.clear();
    state.lastEval = null;
    renderTasks();
    updateHeader();
    await loadTree(id);
    setSidebarView('branches');
    await openTaskConversation(id);
    updateButtons();
    saveSession();
    if (isBranchDrawerMode()) openBranchPanel();
  } catch (err) {
    state.currentTask = null;
    toast(err.message, 'error');
  }
}

function updateHeader() {
  const el = $('#header-task');
  const clearBtn = $('#btn-clear-task');
  if (!state.currentTask) {
    el.textContent = '选择或创建任务';
    clearBtn?.classList.add('hidden');
    return;
  }
  clearBtn?.classList.remove('hidden');
  el.innerHTML = `<strong>${esc(state.currentTask.description)}</strong> · ${state.currentTask.branch_count || 0} 分支`;
}

async function createTask(e) {
  e.preventDefault();
  const btn = $('#btn-create-submit');
  btn.disabled = true;
  btn.textContent = '创建中…';
  try {
    const r = await api('/tasks', {
      method: 'POST',
      body: JSON.stringify({
        description: $('#input-desc').value.trim(),
        task_type: $('#input-type').value,
        max_branches: parseInt($('#input-branches').value, 10) || 3,
        auto_fork: $('#input-auto-fork').checked,
      }),
    });
    closeOverlay('overlay-create');
    $('#form-create').reset();
    $('#input-auto-fork').checked = true;
    await loadTasks();
    await selectTask(r.task_id);
    const startBranch = r.recommended_branch_id || r.branch_ids?.[1] || r.branch_ids?.[0];
    if (startBranch) await selectBranch(startBranch);
    toast('任务创建成功', 'success');
  } catch (err) {
    toast(err.message, 'error');
  } finally {
    btn.disabled = false;
    btn.textContent = '创建任务';
  }
}

/* ---- Branch tree ---- */
async function loadTree(taskId) {
  const data = await api(`/tasks/${taskId}/tree`);
  state.tree = data.tree || [];
  state.branches = data.branches || [];
  renderTree();
}

function filterTreeForDisplay(nodes) {
  const out = [];
  for (const n of nodes || []) {
    if (state.hideMergedBranches && n.status === 'merged') {
      if (n.children?.length) out.push(...filterTreeForDisplay(n.children));
      continue;
    }
    out.push({
      ...n,
      children: n.children?.length ? filterTreeForDisplay(n.children) : [],
    });
  }
  return out;
}

function countBranches(nodes) {
  let active = 0;
  let merged = 0;
  const walk = (list) => {
    for (const n of list || []) {
      if (n.status === 'merged') merged += 1;
      else active += 1;
      walk(n.children);
    }
  };
  walk(nodes);
  return { active, merged };
}

function renderTree() {
  const box = $('#branch-tree');
  if (!state.currentTask) {
    box.innerHTML = '<div class="placeholder">← 选择任务查看分支</div>';
    return;
  }
  if (!state.tree.length) {
    box.innerHTML = '<div class="placeholder">暂无分支</div>';
    return;
  }
  const counts = countBranches(state.tree);
  const displayTree = filterTreeForDisplay(state.tree);
  let html = '';
  if (counts.merged > 0) {
    html += `<div class="tree-summary">
      <span>${counts.active} 个活跃 · ${counts.merged} 个已合并</span>
      <button type="button" class="tree-summary-toggle" id="btn-toggle-merged">${state.hideMergedBranches ? `显示已合并 (${counts.merged})` : '隐藏已合并'}</button>
    </div>`;
  }
  if (state.lastMerge) {
    html += '<div class="tree-merge-banner">Git 式合并 · 源分支保留，合并提交在目标分支对话中</div>';
  }
  if (!displayTree.length) {
    html += '<div class="placeholder">活跃分支已全部合并 · 点上方「显示已合并」查看历史</div>';
  } else {
    html += displayTree.map(renderNode).join('');
  }
  box.innerHTML = html;
  $('#btn-toggle-merged')?.addEventListener('click', () => {
    state.hideMergedBranches = !state.hideMergedBranches;
    renderTree();
  });
  box.querySelectorAll('.tree-row').forEach((row) => {
    row.addEventListener('click', (e) => {
      if (e.target.closest('.tree-check')) return;
      const id = row.closest('.tree-item')?.dataset.id;
      if (id) selectBranch(id, { fromTree: true, force: true });
    });
    row.addEventListener('contextmenu', (e) => {
      if (e.target.closest('.tree-check')) return;
      const id = row.closest('.tree-item')?.dataset.id;
      if (id) showContextMenu(e, 'branch', id);
    });
  });
  box.querySelectorAll('.tree-check').forEach((cb) => {
    cb.addEventListener('click', (e) => e.stopPropagation());
    cb.addEventListener('change', () => {
      const id = cb.dataset.id;
      if (cb.checked) state.selectedMerge.add(id); else state.selectedMerge.delete(id);
      renderTree();
      updateButtons();
    });
  });
  $('#branch-merge-hint')?.toggleAttribute('hidden', !state.currentTask);
}

function renderNode(n) {
  const active = state.currentBranchId === n.branch_id;
  const sel = state.selectedMerge.has(n.branch_id);
  const isMerged = n.status === 'merged';
  const icon = n.depth === 0 ? '🌳' : '🌿';
  const kids = n.children?.length ? `<div class="tree-children">${n.children.map(renderNode).join('')}</div>` : '';
  const msgN = n.effective_message_count ?? n.own_message_count ?? 0;
  const msgBadge = msgN > 0 ? `<span class="tag tag-msgs" title="${msgN} 条对话">💬${msgN}</span>` : '';
  return `
    <div class="tree-item ${isMerged ? 'merged' : ''}" data-id="${n.branch_id}">
      <div class="tree-row ${active ? 'active' : ''} ${sel ? 'merge-selected' : ''} ${isMerged ? 'is-merged' : ''}">
        <input type="checkbox" class="tree-check" data-id="${n.branch_id}" ${sel ? 'checked' : ''} ${isMerged ? 'disabled' : ''} title="${isMerged ? '已合并' : '选中合并'}">
        <div class="tree-body">
          <div class="tree-name">${icon} ${esc(n.task_description || shortId(n.branch_id))}</div>
          <div class="tree-tags">
            <span class="tag tag-depth">D${n.depth}</span>
            ${statusTag(n.status)}
            ${scoreTag(n.evaluation_score)}
            ${msgBadge}
          </div>
        </div>
      </div>${kids}
    </div>`;
}

function branchDisplayName(b) {
  if (!b) return '';
  return b.task_description || shortId(b.branch_id);
}

function getBranchPathSegments(branchId) {
  const byId = new Map(state.branches.map((br) => [br.branch_id, br]));
  const chain = [];
  let cur = byId.get(branchId);
  while (cur) {
    chain.unshift(cur);
    cur = cur.parent_branch_id ? byId.get(cur.parent_branch_id) : null;
  }
  return chain;
}

function renderBranchPathHtml(branchId) {
  const chain = getBranchPathSegments(branchId);
  if (!chain.length) return esc('分支对话');

  const labels = [];
  const taskDesc = state.currentTask?.description;
  if (taskDesc) labels.push({ text: taskDesc, current: false });

  chain.forEach((b, i) => {
    const name = branchDisplayName(b);
    if (i === 0 && taskDesc && name === taskDesc) return;
    labels.push({ text: name, current: i === chain.length - 1 });
  });

  if (!labels.length) {
    labels.push({ text: branchDisplayName(chain[chain.length - 1]), current: true });
  }

  return labels.map((seg, i) => {
    const sep = i > 0 ? '<span class="path-sep">/</span>' : '';
    const cls = seg.current ? 'path-seg path-current' : 'path-seg';
    return `${sep}<span class="${cls}" title="${esc(seg.text)}">${esc(seg.text)}</span>`;
  }).join('');
}

function updateChatHeader(branch, msgCount) {
  const b = branch || state.branches.find((x) => x.branch_id === state.currentBranchId);
  const id = state.currentBranchId;
  const titleEl = $('#chat-title');
  if (!b || !id) {
    titleEl.className = 'chat-title';
    titleEl.textContent = '分支对话';
    $('#chat-sub').textContent = '选择左侧分支开始';
    return;
  }
  titleEl.className = 'chat-title chat-path';
  titleEl.innerHTML = renderBranchPathHtml(id);
  const inherited = state.chatMessages.filter((m) => m.inherited).length;
  const own = (msgCount ?? state.chatMessages.length) - inherited;
  const msgHint = (msgCount ?? state.chatMessages.length) > 0
    ? `${msgCount ?? state.chatMessages.length} 条对话${inherited ? `（继承 ${inherited} · 本分支 ${own}）` : ''}`
    : '暂无对话 · 可直接发送消息';
  $('#chat-sub').textContent = `D${b.depth ?? 0} · ${STATUS[b.status] || '活跃'} · ${msgHint}`;
}

async function selectBranch(id, options = {}) {
  if (!id) return;
  if (!state.currentTask?.task_id) {
    toast('请先选择一个任务', 'info');
    return;
  }
  const sameBranch = state.currentBranchId === id;
  if (sameBranch && !options.force && !options.fromTree) return;

  state.currentBranchId = id;
  state.lastEval = null;
  state.chatMessages = [];
  const loadSeq = ++state.chatLoadSeq;
  renderTree();
  $('#toolbar-actions').hidden = false;
  $('#composer').hidden = false;
  updateChatHeader(state.branches.find((x) => x.branch_id === id), 0);
  updateComposerFooter();
  renderDetail();
  updateButtons();
  saveSession();
  $('#chat-area').innerHTML = '<div class="placeholder">加载对话中…</div>';
  if (isBranchDrawerMode()) closeBranchPanel();
  await loadChat(id, loadSeq);
}

function showHero() {
  $('#chat-area').innerHTML = `
    <div class="hero" id="hero">
      <h2>并行探索，智能合并</h2>
      <p>创建任务后，每个分支独立对话、评估、分叉，最终合并为最优方案。</p>
      <button class="btn btn-primary btn-large" id="hero-create">创建第一个任务</button>
    </div>`;
  $('#hero-create').addEventListener('click', () => openOverlay('overlay-create'));
  $('#toolbar-actions').hidden = true;
  $('#composer').hidden = true;
  const titleEl = $('#chat-title');
  titleEl.className = 'chat-title';
  titleEl.textContent = '分支对话';
  $('#chat-sub').textContent = '选择左侧分支开始';
}

function updateButtons() {
  const hasTask = !!state.currentTask;
  const hasBranch = !!state.currentBranchId;
  $('#btn-refresh').disabled = !hasTask;
  $('#btn-fork-tree').disabled = !hasBranch;
  $('#btn-fork').disabled = !hasBranch;
  const n = state.selectedMerge.size;
  const canMerge = hasTask;
  $('#btn-merge').disabled = !canMerge;
  $('#btn-merge-tree').disabled = !canMerge;
  const mergeLabel = n > 0 ? `合并分支 (${n})` : '合并分支';
  $('#btn-merge').textContent = mergeLabel;
  $('#btn-merge-tree').textContent = n > 0 ? `合并 (${n})` : '合并';
  $('#btn-merge').title = n > 0 ? '合并选中的分支' : '请先在分支树勾选要合并的分支（左侧 □）';
  $('#btn-merge-tree').title = $('#btn-merge').title;
  $('#btn-cancel-merge')?.classList.toggle('hidden', n < 1);
  $('#branch-merge-hint')?.toggleAttribute('hidden', !hasTask);
}

/* ---- Fork ---- */
function openForkModal() {
  if (!state.currentBranchId || !state.currentTask) {
    toast('请先选择一个分支', 'info');
    return;
  }
  const b = state.branches.find((x) => x.branch_id === state.currentBranchId);
  $('#fork-parent-info').innerHTML = `
    <strong>父分支：</strong>${esc(b?.task_description || shortId(state.currentBranchId))}<br>
    <strong>当前深度：</strong>D${b?.depth ?? 0} · 分叉后将创建 D${(b?.depth ?? 0) + 1} 子分支<br>
    <span style="font-size:12px;color:var(--text-3)">Git 式无限分叉：手动分叉无深度限制</span>`;
  $('#input-fork-desc').value = '';
  openOverlay('overlay-fork');
  setTimeout(() => $('#input-fork-desc').focus(), 100);
}

async function submitFork(e) {
  e.preventDefault();
  const taskId = requireTask();
  const branchId = requireBranch();
  if (!taskId || !branchId) return;

  const btn = $('#btn-fork-submit');
  btn.disabled = true;
  btn.textContent = '分叉中…';
  try {
    const desc = $('#input-fork-desc').value.trim();
    const parentDepth = state.branches.find((b) => b.branch_id === branchId)?.depth ?? 0;
    const data = await api('/branches/fork', {
      method: 'POST',
      body: JSON.stringify({
        task_id: taskId,
        branch_id: branchId,
        description: desc || `分叉 D${parentDepth + 1}`,
        force: true,
      }),
    });
    if (!data.success) {
      toast(data.message || data.reason || '分叉失败', 'error');
      return;
    }
    closeOverlay('overlay-fork');
    await loadTree(taskId);
    await selectBranch(data.branch_id);
    toast(data.message || '分叉成功', 'success');
  } catch (err) {
    toast(err.message, 'error');
  } finally {
    btn.disabled = false;
    btn.textContent = '确认分叉';
  }
}

/* ---- Chat ---- */
async function loadChat(id, loadSeq) {
  const box = $('#chat-area');
  try {
    const data = await api(`/branches/${id}/chat`);
    if (loadSeq != null && loadSeq !== state.chatLoadSeq) return;
    if (state.currentBranchId !== id) return;
    const msgs = data.messages || [];
    state.chatMessages = msgs;
    updateChatHeader(state.branches.find((x) => x.branch_id === id), msgs.length);
    if (!msgs.length) {
      const b = state.branches.find((x) => x.branch_id === id);
      const name = b?.task_description || shortId(id);
      box.innerHTML = `<div class="placeholder">分支「${esc(name)}」暂无对话<br><span style="font-size:12px;color:var(--text-3)">在下方输入框发送第一条消息</span></div>`;
      renderDetail();
      return;
    }
    const inheritedCount = data.inherited_count || 0;
    let inner = '';
    msgs.forEach((m, i) => {
      if (inheritedCount > 0 && i === inheritedCount) {
        inner += '<div class="fork-divider"><span>分叉点 · 以下为本分支对话</span></div>';
      }
      inner += renderMsg(m, i);
    });
    box.innerHTML = `<div class="chat-messages">${inner}</div>`;
    box.scrollTop = box.scrollHeight;
    renderDetail();
  } catch (err) {
    if (loadSeq != null && loadSeq !== state.chatLoadSeq) return;
    if (state.currentBranchId !== id) return;
    state.chatMessages = [];
    box.innerHTML = `<div class="placeholder">加载失败：${esc(err.message)}</div>`;
    renderDetail();
  }
}

function renderMsg(m, idx) {
  const u = m.role === 'user';
  const inherited = !!m.inherited;
  const isMergeCommit = !u && (m.content || '').includes('Git 式合并提交');
  const idAttr = idx != null ? ` id="chat-msg-${idx}"` : '';
  return `<div class="msg ${u ? 'user' : ''} ${inherited ? 'inherited' : ''} ${isMergeCommit ? 'merge-commit' : ''}"${idAttr}>
    <div class="msg-av">${u ? '你' : 'AI'}</div>
    <div><div class="msg-bubble">${md(m.content)}</div><div class="msg-time">${inherited ? '继承 · ' : ''}${fmtTime(m.timestamp)}</div></div>
  </div>`;
}

function setDetailTab(tab) {
  state.detailTab = tab;
  document.querySelectorAll('.drawer-tab').forEach((el) => {
    el.classList.toggle('active', el.dataset.tab === tab);
  });
  renderDetail();
}

function openDrawer(tab) {
  if (tab) setDetailTab(tab);
  state.drawerOpen = true;
  $('#detail-drawer')?.classList.add('open');
  $('#detail-drawer')?.setAttribute('aria-hidden', 'false');
  $('#drawer-backdrop')?.classList.remove('hidden');
}

function closeDrawer() {
  state.drawerOpen = false;
  $('#detail-drawer')?.classList.remove('open');
  $('#detail-drawer')?.setAttribute('aria-hidden', 'true');
  $('#drawer-backdrop')?.classList.add('hidden');
}

function toggleDrawer() {
  if (state.drawerOpen) closeDrawer();
  else openDrawer(state.detailTab);
}
function scrollToChatMessage(idx) {
  closeDrawer();
  const el = document.getElementById(`chat-msg-${idx}`);
  if (!el) return;
  el.scrollIntoView({ behavior: 'smooth', block: 'center' });
  el.classList.add('msg-highlight');
  setTimeout(() => el.classList.remove('msg-highlight'), 1600);
}

function renderChatHistoryPanel() {
  if (!state.currentBranchId) {
    return '<div class="placeholder hist-empty">选中分支后显示会话历史</div>';
  }
  if (!state.chatMessages.length) {
    return '<div class="placeholder hist-empty">暂无对话记录</div>';
  }
  const inheritedCount = state.chatMessages.filter((m) => m.inherited).length;
  const ownCount = state.chatMessages.length - inheritedCount;
  let html = `<div class="hist-summary">${state.chatMessages.length} 条 · 继承 ${inheritedCount} · 本分支 ${ownCount}</div>`;
  html += '<div class="hist-list">';
  state.chatMessages.forEach((m, i) => {
    const u = m.role === 'user';
    html += `<button type="button" class="hist-item ${u ? 'user' : 'assistant'} ${m.inherited ? 'inherited' : ''}" data-idx="${i}">
      <span class="hist-role">${u ? '你' : 'AI'}${m.inherited ? ' · 继承' : ''}</span>
      <span class="hist-preview">${esc(previewText(m.content))}</span>
      <span class="hist-time">${fmtTime(m.timestamp)}</span>
    </button>`;
  });
  html += '</div>';
  return html;
}

async function sendMsg() {
  if (state.sending || !state.currentBranchId) return;
  const input = $('#msg-input');
  const text = input.value.trim();
  if (!text) return;
  state.sending = true;
  $('#btn-send').disabled = true;
  const area = $('#chat-area');
  let msgBox = getChatMessagesEl();
  if (area.querySelector('.placeholder')) {
    area.innerHTML = '<div class="chat-messages"></div>';
    msgBox = getChatMessagesEl();
  }
  msgBox.insertAdjacentHTML('beforeend', renderMsg({ role: 'user', content: text, timestamp: Date.now() / 1000 }, state.chatMessages.length));
  msgBox.insertAdjacentHTML('beforeend', '<div class="typing" id="typing"><span></span><span></span><span></span></div>');
  area.scrollTop = area.scrollHeight;
  input.value = '';
  try {
    const data = await api(`/branches/${state.currentBranchId}/chat`, {
      method: 'POST', body: JSON.stringify({ message: text }),
    });
    $('#typing')?.remove();
    if (data.tools_used?.length) {
      const names = data.tools_used.map((t) => t.name).join(', ');
      toast(`已调用工具: ${names}`, 'success');
    }
    await loadChat(state.currentBranchId);
  } catch (err) {
    $('#typing')?.remove();
    toast(err.message, 'error');
    await loadChat(state.currentBranchId);
  } finally {
    state.sending = false;
    $('#btn-send').disabled = false;
  }
}

async function evaluateBranch() {
  const taskId = requireTask();
  const branchId = requireBranch();
  if (!taskId || !branchId) return;
  $('#btn-evaluate').disabled = true;
  try {
    const data = await api(`/branches/${branchId}/evaluate`, {
      method: 'POST', body: JSON.stringify({ task_id: taskId }),
    });
    state.lastEval = data.evaluation;
    await loadTree(taskId);
    await selectBranch(branchId);
    toast(`评估完成：${data.evaluation.score.toFixed(1)} / 10`, 'success');
  } catch (err) {
    toast(err.message, 'error');
  } finally {
    $('#btn-evaluate').disabled = false;
  }
}

/* ---- Merge ---- */
function mergeTargetId() {
  return state.currentBranchId
    || state.branches.find((b) => b.depth === 0)?.branch_id
    || state.branches[0]?.branch_id
    || null;
}

function openMergeModal() {
  const taskId = requireTask();
  if (!taskId) return;
  if (state.selectedMerge.size < 1) {
    toast('请先在分支树左侧勾选 □ 要合并的源分支（可多选）', 'info');
    return;
  }
  const targetId = mergeTargetId();
  const targetB = state.branches.find((x) => x.branch_id === targetId);
  $('#merge-target-info').innerHTML = `
    <strong>合并到（目标分支）：</strong>${esc(targetB?.task_description || shortId(targetId))}<br>
    <span style="font-size:12px;color:var(--text-3)">类似 git merge：结果写入当前选中分支，源分支保留且可继续分叉</span>`;
  const sources = [...state.selectedMerge].filter((id) => id !== targetId);
  $('#merge-list').innerHTML = sources.length
    ? sources.map((id) => {
      const b = state.branches.find((x) => x.branch_id === id);
      return `• ${esc(b?.task_description || shortId(id))} (${b?.evaluation_score?.toFixed(1) ?? '—'})`;
    }).join('<br>')
    : '<span style="color:var(--text-3)">请勾选除目标分支外的源分支</span>';
  $('#merge-result').classList.add('hidden');
  openOverlay('overlay-merge');
}

async function submitMerge(e) {
  e.preventDefault();
  const taskId = requireTask();
  if (!taskId) return;
  if (state.selectedMerge.size < 1) {
    toast('请勾选要合并的分支', 'info');
    return;
  }

  const btn = $('#btn-merge-submit');
  btn.disabled = true;
  btn.textContent = '合并中…';
  try {
    const branchIds = [...state.selectedMerge];
    const targetId = mergeTargetId();
    const data = await api(`/tasks/${taskId}/merge`, {
      method: 'POST',
      body: JSON.stringify({
        branch_ids: branchIds,
        target_branch_id: targetId,
        strategy: $('#input-strategy').value,
      }),
    });
    state.lastMerge = data.merge_result;
    state.selectedMerge.clear();
    await loadTasks();
    await selectTask(taskId, { force: true });
    if (data.target_branch_id) {
      await selectBranch(data.target_branch_id, { force: true });
    }
    setDetailTab('info');
    openDrawer('info');
    toast(data.message || 'Git 式合并完成 · 合并提交已写入目标分支对话', 'success');
    closeMergeModal(false);
  } catch (err) {
    toast(err.message, 'error');
  } finally {
    btn.disabled = false;
    btn.textContent = '开始合并';
  }
}

/* ---- Detail panel ---- */
function renderDetail() {
  const box = $('#detail-panel');
  if (!state.currentTask) {
    box.innerHTML = '<div class="placeholder">选中分支后显示详情</div>';
    return;
  }
  const b = state.branches.find((x) => x.branch_id === state.currentBranchId);
  let html = '';
  if (state.detailTab === 'history') {
    html = `<div class="detail-block detail-block-history">${renderChatHistoryPanel()}</div>`;
  } else if (state.detailTab === 'info') {
    if (b) {
      html += `<div class="detail-block"><h4>分支信息</h4>
      <div class="kv"><span>ID</span><span>${shortId(b.branch_id)}</span></div>
      <div class="kv"><span>深度</span><span>D${b.depth}</span></div>
      <div class="kv"><span>状态</span><span>${STATUS[b.status] || b.status}</span></div>
      <div class="kv"><span>评分</span><span>${b.evaluation_score?.toFixed(1) ?? '—'}</span></div>
      <div class="kv"><span>创建</span><span>${fmtTime(b.created_at)}</span></div></div>
      <div class="detail-actions">
        <button class="btn btn-xs btn-secondary" id="d-eval">评估分支</button>
        <button class="btn btn-xs btn-accent" id="d-fork">创建子分支</button>
        <button class="btn btn-xs btn-danger" id="d-del">删除任务</button>
      </div>`;
    } else {
      html += '<div class="placeholder">选中分支后显示详情</div>';
    }
    if (state.lastEval) {
      html += `<div class="detail-block"><h4>最近评估</h4>
        <div class="score-big">${state.lastEval.score.toFixed(1)}<span style="font-size:14px;color:var(--text-3)"> / 10</span></div>
        <p style="margin-top:8px;font-size:13px;color:var(--text-2)">${esc(state.lastEval.reasoning || '')}</p></div>`;
    }
    if (state.lastMerge) {
      const art = typeof state.lastMerge.merged_artifact === 'string' ? state.lastMerge.merged_artifact : JSON.stringify(state.lastMerge.merged_artifact, null, 2);
      html += `<div class="detail-block"><h4>合并结果</h4><pre style="font-size:11px;white-space:pre-wrap;color:var(--text-2)">${esc(art || '无')}</pre></div>`;
    }
  } else if (state.detailTab === 'system' && state.config) {
    const c = state.config;
    html += `<div class="detail-block"><p style="font-size:12px;color:var(--text-2);margin-bottom:10px">完整配置请点左侧 Rail <strong>⚙ 配置</strong></p>
      <div class="system-grid">
        <div class="system-stat"><div class="system-stat-label">Agent 工具</div><div class="system-stat-value">${c.agent_tools_count ?? 0}</div></div>
        <div class="system-stat"><div class="system-stat-label">Skill 包</div><div class="system-stat-value">${c.skill_packages_count ?? 0}</div></div>
        <div class="system-stat"><div class="system-stat-label">定时任务</div><div class="system-stat-value">${c.scheduled_jobs_count ?? 0}</div></div>
        <div class="system-stat"><div class="system-stat-label">FTS</div><div class="system-stat-value">${c.memory_fts_enabled ? '开' : '关'}</div></div>
      </div></div>
      <div class="detail-block"><h4>LLM</h4>
        <div class="kv"><span>模型</span><span style="font-size:10px">${esc(c.default_model)}</span></div>
        <div class="kv"><span>厂商</span><span>${c.active_provider || '—'}</span></div></div>`;
  }
  box.innerHTML = html;
  $('#d-eval')?.addEventListener('click', evaluateBranch);
  $('#d-fork')?.addEventListener('click', openForkModal);
  $('#d-del')?.addEventListener('click', deleteTask);
  box.querySelectorAll('.hist-item').forEach((btn) => {
    btn.addEventListener('click', () => scrollToChatMessage(Number(btn.dataset.idx)));
  });
}

async function deleteTaskById(taskId) {
  if (!taskId || !confirm('确定删除此任务及其所有分支？')) return;
  try {
    await api(`/tasks/${taskId}`, { method: 'DELETE' });
    if (state.currentTask?.task_id === taskId) clearTaskSelection();
    else await loadTasks();
    toast('任务已删除', 'success');
  } catch (err) {
    toast(err.message, 'error');
  }
}

async function deleteBranch(branchId) {
  const b = state.branches.find((x) => x.branch_id === branchId);
  if (!b) {
    toast('分支不存在', 'error');
    return;
  }
  if (b.depth === 0) {
    toast('不能删除主分支', 'error');
    return;
  }
  const name = b.task_description || shortId(branchId);
  if (!confirm(`确定删除分支「${name}」及其所有子分支？`)) return;
  try {
    const taskId = state.currentTask?.task_id;
    await api(`/branches/${branchId}`, { method: 'DELETE' });
    state.selectedMerge.delete(branchId);
    if (state.currentBranchId === branchId) {
      state.currentBranchId = null;
      state.chatMessages = [];
      showHero();
    }
    if (taskId) {
      await loadTree(taskId);
      if (state.currentBranchId) await selectBranch(state.currentBranchId, { force: true });
      else renderTree();
    }
    updateButtons();
    toast('分支已删除', 'success');
  } catch (err) {
    toast(err.message, 'error');
  }
}

async function deleteTask() {
  const taskId = requireTask('请先选择要删除的任务');
  if (taskId) await deleteTaskById(taskId);
}

/* ---- Scheduled jobs ---- */
function updateSchedActionFields() {
  const action = $('#sched-action')?.value || 'branch_chat';
  const chatBox = $('#sched-fields-chat');
  const toolBox = $('#sched-fields-tool');
  if (chatBox) chatBox.hidden = action !== 'branch_chat';
  if (toolBox) toolBox.hidden = action !== 'run_tool';
}

function updateSchedScheduleFields() {
  const st = $('#sched-schedule-type')?.value || 'interval';
  const intervalInput = $('#sched-interval');
  const cronInput = $('#sched-cron');
  const cronLabel = $('#sched-cron-label');
  const isInterval = st === 'interval';
  const isCron = st === 'cron';
  if (intervalInput) intervalInput.hidden = !isInterval;
  if (intervalInput?.previousElementSibling?.htmlFor === 'sched-interval') {
    intervalInput.previousElementSibling.hidden = !isInterval;
  }
  document.querySelector('label[for="sched-interval"]')?.toggleAttribute('hidden', !isInterval);
  if (cronInput) cronInput.hidden = !isCron;
  if (cronLabel) cronLabel.hidden = !isCron;
}

function updateSchedBranchHint() {
  const hint = $('#sched-branch-hint');
  if (!hint) return;
  if (state.currentBranchId) {
    hint.textContent = `目标分支: ${shortId(state.currentBranchId)} · 任务: ${shortId(state.currentTask?.task_id || '')}`;
  } else {
    hint.textContent = '请先选择任务与分支（评估/对话必需；工具可选）';
  }
}

async function loadSchedTools() {
  try {
    const data = await api('/tools');
    const sel = $('#sched-tool');
    if (!sel) return;
    sel.innerHTML = (data.tools || [])
      .map((t) => `<option value="${esc(t.name)}">${esc(t.name)} — ${esc(t.description || '')}</option>`)
      .join('');
  } catch (_) {}
}

async function loadScheduledJobs() {
  try {
    const data = await api('/scheduled-jobs');
    state.scheduledJobs = data.jobs || [];
    renderScheduledJobs();
  } catch (err) {
    const msg = `<div class="placeholder">加载失败: ${esc(err.message)}</div>`;
    if ($('#scheduled-list')) $('#scheduled-list').innerHTML = msg;
    if ($('#scheduled-sidebar-list')) $('#scheduled-sidebar-list').innerHTML = msg;
  }
}

function buildScheduledJobsHtml(jobs) {
  if (!jobs.length) {
    return '<div class="placeholder">暂无定时任务</div>';
  }
  const actionLabel = { branch_chat: '对话', evaluate_branch: '评估', run_tool: '工具' };
  return jobs.map((j) => {
    const mins = Math.round((j.interval_seconds || 0) / 60);
    const schedLabel =
      j.schedule_type === 'cron'
        ? `cron ${esc(j.cron_expr || '')}`
        : j.schedule_type === 'webhook'
          ? `webhook ${esc((j.webhook_url || j.webhook_token || '').slice(-12))}`
          : `每 ${mins} 分钟`;
    const next = j.next_run_at ? fmtTime(j.next_run_at) : j.schedule_type === 'webhook' ? '等待 Webhook' : '—';
    const last = j.last_run_at ? fmtTime(j.last_run_at) : '从未';
    const st = j.last_status || '—';
    const stCls = st === 'ok' ? 'scheduled-status-ok' : st === 'error' ? 'scheduled-status-err' : '';
    return `<div class="scheduled-item ${j.enabled ? '' : 'disabled'}" data-id="${esc(j.id)}">
      <div class="scheduled-item-head">
        <div>
          <div class="scheduled-item-title">${esc(j.name)}</div>
          <div class="scheduled-item-meta">${actionLabel[j.action] || j.action} · ${schedLabel} · 下次 ${next}<br>
            上次 ${last} · <span class="${stCls}">${esc(st)}</span>${j.last_result ? ` · ${esc(j.last_result.slice(0, 80))}` : ''}</div>
        </div>
        <div class="scheduled-item-actions">
          <button type="button" class="btn btn-xs btn-secondary" data-sched-run="${esc(j.id)}">运行</button>
          <button type="button" class="btn btn-xs btn-secondary" data-sched-toggle="${esc(j.id)}" data-enabled="${j.enabled ? '1' : '0'}">${j.enabled ? '暂停' : '启用'}</button>
          <button type="button" class="btn btn-xs btn-danger" data-sched-del="${esc(j.id)}">删</button>
        </div>
      </div>
    </div>`;
  }).join('');
}

function bindScheduledJobActions(box) {
  if (!box) return;
  box.querySelectorAll('[data-sched-run]').forEach((btn) => {
    btn.addEventListener('click', () => runScheduledJobNow(btn.dataset.schedRun));
  });
  box.querySelectorAll('[data-sched-toggle]').forEach((btn) => {
    btn.addEventListener('click', () => toggleScheduledJob(btn.dataset.schedToggle, btn.dataset.enabled !== '1'));
  });
  box.querySelectorAll('[data-sched-del]').forEach((btn) => {
    btn.addEventListener('click', () => deleteScheduledJob(btn.dataset.schedDel));
  });
}

function renderScheduledJobs() {
  const jobs = state.scheduledJobs || [];
  const html = buildScheduledJobsHtml(jobs);
  const modalBox = $('#scheduled-list');
  const sidebarBox = $('#scheduled-sidebar-list');
  if ($('#sched-count')) $('#sched-count').textContent = String(jobs.length);
  if ($('#sched-sidebar-count')) $('#sched-sidebar-count').textContent = String(jobs.length);
  setRailBadge('#rail-badge-scheduled', jobs.length);
  if (modalBox) {
    modalBox.innerHTML = html;
    bindScheduledJobActions(modalBox);
  }
  if (sidebarBox) {
    sidebarBox.innerHTML = html;
    bindScheduledJobActions(sidebarBox);
  }
}

async function openScheduledModal() {
  updateSchedBranchHint();
  updateSchedActionFields();
  updateSchedScheduleFields();
  await loadSchedTools();
  await loadScheduledJobs();
  openOverlay('overlay-scheduled');
}

async function submitScheduledJob(e) {
  e.preventDefault();
  const action = $('#sched-action').value;
  const branchId = state.currentBranchId;
  const taskId = state.currentTask?.task_id;

  if ((action === 'branch_chat' || action === 'evaluate_branch') && !branchId) {
    toast('请先选择分支', 'error');
    return;
  }

  const payload = { branch_id: branchId, task_id: taskId };
  if (action === 'branch_chat') {
    payload.message = ($('#sched-message')?.value || '').trim();
    if (!payload.message) {
      toast('请填写消息内容', 'error');
      return;
    }
  } else if (action === 'run_tool') {
    const toolName = $('#sched-tool')?.value;
    const q = ($('#sched-tool-query')?.value || '').trim();
    if (!toolName) {
      toast('请选择工具', 'error');
      return;
    }
    payload.tool_name = toolName;
    payload.arguments = {};
    if (toolName === 'get_weather') payload.arguments.city = q || '北京';
    else if (q) payload.arguments.query = q;
  }

  const mins = Math.max(1, Number($('#sched-interval')?.value || 60));
  const scheduleType = $('#sched-schedule-type')?.value || 'interval';
  const cronExpr = ($('#sched-cron')?.value || '').trim();
  if (scheduleType === 'cron' && !cronExpr) {
    toast('请填写 Cron 表达式', 'error');
    return;
  }
  try {
    await api('/scheduled-jobs', {
      method: 'POST',
      body: JSON.stringify({
        name: $('#sched-name').value.trim(),
        action,
        payload,
        interval_seconds: mins * 60,
        enabled: true,
        run_immediately: $('#sched-run-now')?.checked || false,
        schedule_type: scheduleType,
        cron_expr: scheduleType === 'cron' ? cronExpr : null,
      }),
    });
    toast('定时任务已创建', 'success');
    $('#form-scheduled')?.reset();
    $('#sched-interval').value = '60';
    await loadScheduledJobs();
  } catch (err) {
    toast(err.message, 'error');
  }
}

async function toggleScheduledJob(id, enable) {
  try {
    await api(`/scheduled-jobs/${id}`, { method: 'PATCH', body: JSON.stringify({ enabled: enable }) });
    await loadScheduledJobs();
  } catch (err) {
    toast(err.message, 'error');
  }
}

async function deleteScheduledJob(id) {
  if (!confirm('确定删除此定时任务？')) return;
  try {
    await api(`/scheduled-jobs/${id}`, { method: 'DELETE' });
    toast('已删除', 'success');
    await loadScheduledJobs();
  } catch (err) {
    toast(err.message, 'error');
  }
}

async function runScheduledJobNow(id) {
  try {
    await api(`/scheduled-jobs/${id}/run`, { method: 'POST' });
    toast('已触发执行', 'success');
    await loadScheduledJobs();
    if (state.currentBranchId) await loadChat(state.currentBranchId);
  } catch (err) {
    toast(err.message, 'error');
  }
}

function setupScheduled() {
  $('#sched-action')?.addEventListener('change', updateSchedActionFields);
  $('#sched-schedule-type')?.addEventListener('change', updateSchedScheduleFields);
  $('#form-scheduled')?.addEventListener('submit', submitScheduledJob);
}

/* ---- Init ---- */
function init() {
  setupOverlayHandlers();
  setupContextMenu();
  setupSidebarNav();
  setupWeather();
  setupScheduled();
  $('#btn-new-task').addEventListener('click', () => openOverlay('overlay-create'));
  $('#hero-create')?.addEventListener('click', () => openOverlay('overlay-create'));
  $('#btn-clear-task')?.addEventListener('click', () => clearTaskSelection('已取消任务选择'));
  $('#btn-cancel-merge')?.addEventListener('click', () => closeMergeModal(true));
  $('#form-create').addEventListener('submit', createTask);
  $('#form-fork').addEventListener('submit', submitFork);
  $('#form-merge').addEventListener('submit', submitMerge);
  $('#btn-send').addEventListener('click', sendMsg);
  $('#btn-evaluate').addEventListener('click', evaluateBranch);
  $('#btn-fork').addEventListener('click', openForkModal);
  $('#btn-fork-tree').addEventListener('click', openForkModal);
  $('#btn-drawer')?.addEventListener('click', toggleDrawer);
  $('#btn-branch-panel')?.addEventListener('click', toggleBranchPanel);
  $('#branch-backdrop')?.addEventListener('click', closeBranchPanel);
  $('#btn-drawer-close')?.addEventListener('click', closeDrawer);
  $('#drawer-backdrop')?.addEventListener('click', closeDrawer);
  document.querySelectorAll('.drawer-tab').forEach((tab) => tab.addEventListener('click', () => setDetailTab(tab.dataset.tab)));
  $('#btn-merge').addEventListener('click', openMergeModal);
  $('#btn-merge-tree')?.addEventListener('click', openMergeModal);
  $('#btn-refresh').addEventListener('click', () => state.currentTask && loadTree(state.currentTask.task_id));
  $('#task-search').addEventListener('input', (e) => scheduleTaskSearch(e.target.value));
  $('#knowledge-search')?.addEventListener('input', (e) => scheduleKnowledgeSearch(e.target.value));
  $('#knowledge-mode')?.addEventListener('change', (e) => {
    state.knowledgeMode = e.target.value;
    if (state.knowledgeQuery.trim()) searchKnowledge(state.knowledgeQuery);
  });
  $('#msg-input').addEventListener('keydown', (e) => {
    if (e.key === 'Enter' && !e.shiftKey) { e.preventDefault(); sendMsg(); }
  });

  loadConfig();
  checkHealth();
  loadTasks();
  loadScheduledJobs().catch(() => {});
  setInterval(checkHealth, 30000);
  window.addEventListener('resize', () => {
    if (!isBranchDrawerMode()) closeBranchPanel();
  });
}

document.addEventListener('DOMContentLoaded', init);

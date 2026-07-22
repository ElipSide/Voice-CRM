
function withBasePath(path) {
  const base = (window.CRM_BASE_PATH || '').replace(/\/$/, '');
  if (!path || /^https?:\/\//.test(path)) return path;
  if (!path.startsWith('/')) return `${base}/${path}`;
  return `${base}${path}`;
}

async function api(path, options = {}) {
  const res = await fetch(withBasePath(path), {
    headers: { 'Content-Type': 'application/json', ...(options.headers || {}) },
    ...options,
  });
  if (!res.ok) {
    const text = await res.text();
    throw new Error(text || `HTTP ${res.status}`);
  }
  const contentType = res.headers.get('content-type') || '';
  if (contentType.includes('application/json')) return res.json();
  return res.text();
}

function setDashView(view) {
  document.querySelectorAll('[data-dash-view]').forEach((el) => {
    el.classList.toggle('hidden', el.getAttribute('data-dash-view') !== view);
  });
  document.querySelectorAll('[data-dash-btn]').forEach((b) => {
    b.classList.toggle('active', b.getAttribute('data-dash-btn') === view);
  });
  localStorage.setItem('dash_view', view);
}

document.addEventListener('DOMContentLoaded', () => {
  if (document.querySelector('[data-dash-view]')) {
    setDashView(localStorage.getItem('dash_view') || 'overview');
  }
});

function updateThemeIcon() {
  const icon = document.querySelector('[data-theme-icon]');
  if (!icon) return;
  icon.textContent = document.documentElement.getAttribute('data-theme') === 'dark' ? '☀' : '🌙';
}

function toggleTheme() {
  const root = document.documentElement;
  const next = root.getAttribute('data-theme') === 'dark' ? 'light' : 'dark';
  root.setAttribute('data-theme', next);
  localStorage.setItem('crm_theme', next);
  updateThemeIcon();
}

document.addEventListener('DOMContentLoaded', updateThemeIcon);

function showToast(message, type = 'ok') {
  let el = document.querySelector('.toast');
  if (!el) {
    el = document.createElement('div');
    el.className = 'toast';
    document.body.appendChild(el);
  }
  el.textContent = message;
  el.classList.add('show');
  setTimeout(() => el.classList.remove('show'), 3500);
}

function formToJson(form) {
  const data = Object.fromEntries(new FormData(form).entries());
  for (const [key, value] of Object.entries(data)) {
    if (value === '') delete data[key];
    else if (['campaign_id', 'declarer_id', 'script_id', 'max_attempts', 'max_concurrent_calls', 'calls_per_hour', 'health_score', 'calls_today', 'calls_per_hour_limit'].includes(key)) data[key] = Number(value);
  }
  return data;
}

async function safeAction(action, okMessage = 'Готово') {
  try {
    await action();
    showToast(okMessage);
    setTimeout(() => location.reload(), 450);
  } catch (err) {
    console.error(err);
    showToast(`Ошибка: ${err.message}`, 'error');
  }
}

function startCampaign(id) { return safeAction(() => api(`/api/campaigns/${id}/start`, { method: 'POST' }), 'Группа обзвона запущена'); }
function pauseCampaign(id) { return safeAction(() => api(`/api/campaigns/${id}/pause`, { method: 'POST' }), 'Группа обзвона поставлена на паузу'); }
function resumeCampaign(id) { return safeAction(() => api(`/api/campaigns/${id}/resume`, { method: 'POST' }), 'Группа обзвона продолжена'); }
function stopCampaign(id) {
  return safeAction(() => api(`/api/campaigns/${id}/stop`, { method: 'POST' }), 'Группа обзвона остановлена');
}
function archiveCampaign(id) {
  return safeAction(() => api(`/api/campaigns/${id}/archive`, { method: 'POST' }), 'Группа обзвона перенесена в архив');
}
function unarchiveCampaign(id) {
  return safeAction(() => api(`/api/campaigns/${id}/unarchive`, { method: 'POST' }), 'Группа обзвона возвращена из архива');
}
function runTaskNow(id) { return safeAction(() => api(`/api/call-tasks/${id}/run-now`, { method: 'POST' }), 'Задача отправлена в очередь'); }
function cancelTask(id) {
  return safeAction(() => api(`/api/call-tasks/${id}/cancel`, { method: 'POST' }), 'Задача отменена');
}
async function rescheduleTask(id, value) {
  if (!value) return;
  return safeAction(() => api(`/api/call-tasks/${id}/reschedule`, {
    method: 'POST',
    body: JSON.stringify({ scheduled_at: value })
  }), 'Задача перенесена');
}


function openRescheduleTaskModal(button) {
  const modal = document.getElementById('rescheduleTaskModal');
  const form = document.getElementById('rescheduleTaskForm');
  if (!modal || !form || !button) return;
  const taskId = button.dataset.taskId || '';
  const scheduledAt = button.dataset.scheduledAt || '';
  form.task_id.value = taskId;
  const label = modal.querySelector('[data-reschedule-task-label]');
  const taskLabel = button.dataset.taskLabel || `Задача #${taskId}`;
  if (label) label.textContent = `${taskLabel} · #${taskId}`;
  const input = form.querySelector('input[name="scheduled_at"]');
  setDatetimeValue(input, scheduledAt || getModalDefaultSlot('rescheduleTaskModal'));
  openModal('rescheduleTaskModal');
}

function fillRescheduleDefault(force = false) {
  const form = document.getElementById('rescheduleTaskForm');
  if (!form) return;
  const input = form.querySelector('input[name="scheduled_at"]');
  if (!input) return;
  const fallback = getModalDefaultSlot('rescheduleTaskModal') || getModalDefaultSlot('addQueueModal');
  if (force || !input.value) setDatetimeValue(input, fallback);
}

function getRescheduleDate(input) {
  if (!input || !input.value) return null;
  const dt = new Date(input.value);
  if (Number.isNaN(dt.getTime())) return null;
  return dt;
}

function shiftRescheduleMinutes(minutes) {
  const form = document.getElementById('rescheduleTaskForm');
  if (!form) return;
  const input = form.querySelector('input[name="scheduled_at"]');
  let dt = getRescheduleDate(input);
  if (!dt) {
    fillRescheduleDefault(true);
    dt = getRescheduleDate(input);
  }
  if (!dt) return;
  dt.setMinutes(dt.getMinutes() + minutes, 0, 0);
  setDatetimeValue(input, formatDateForInput(dt));
}

function shiftRescheduleToTomorrowHour(hour) {
  const form = document.getElementById('rescheduleTaskForm');
  if (!form) return;
  const input = form.querySelector('input[name="scheduled_at"]');
  const dt = new Date();
  dt.setDate(dt.getDate() + 1);
  dt.setHours(hour, 0, 0, 0);
  setDatetimeValue(input, formatDateForInput(dt));
}

async function submitRescheduleModal(form) {
  if (!validateDatetimeInputs(form)) return;
  const taskId = form.task_id.value;
  const value = form.scheduled_at.value;
  if (!taskId || !value) return;
  closeModal('rescheduleTaskModal');
  return rescheduleTask(taskId, value);
}

function deleteStopItem(id) {
  return safeAction(() => api(`/api/stop-list/${id}`, { method: 'DELETE' }), 'Номер удалён из стоп-листа');
}
async function addPhoneToStopList(phone, leadId = null) {
  const reason = prompt('Причина добавления в стоп-лист', 'Попросил не звонить');
  if (reason === null) return;
  return safeAction(() => api('/api/stop-list', {
    method: 'POST',
    body: JSON.stringify({ phone, reason, source: 'manual', lead_id: leadId })
  }), 'Номер добавлен в стоп-лист');
}
async function createCampaignForm(form) {
  const data = formToJson(form);
  if (!data.calls_per_hour) data.calls_per_hour = 60;
  await safeAction(() => api('/api/campaigns', { method: 'POST', body: JSON.stringify(data) }), 'Группа обзвона создана');
}
async function createLeadForm(form) {
  if (!validateDatetimeInputs(form)) return;
  const data = formToJson(form);
  await safeAction(() => api('/api/leads', { method: 'POST', body: JSON.stringify(data) }), 'Лид добавлен и задача создана');
}
async function createScriptForm(form) {
  const data = formToJson(form);
  await safeAction(() => api('/api/scripts', { method: 'POST', body: JSON.stringify(data) }), 'Скрипт создан');
}
async function createStopForm(form) {
  const data = formToJson(form);
  await safeAction(() => api('/api/stop-list', { method: 'POST', body: JSON.stringify(data) }), 'Номер добавлен');
}
async function createNumberForm(form) {
  const data = formToJson(form);
  await safeAction(() => api('/api/numbers', { method: 'POST', body: JSON.stringify(data) }), 'Номер добавлен');
}
function copyPromptText(button) {
  const details = button.closest('.prompt-details') || document;
  const pre = details.querySelector('[data-prompt-text]');
  const text = pre ? pre.textContent : '';
  if (!text) return;
  const done = () => showToast('Промпт скопирован');
  if (navigator.clipboard && navigator.clipboard.writeText) {
    navigator.clipboard.writeText(text).then(done).catch(() => fallbackCopy(text, done));
  } else {
    fallbackCopy(text, done);
  }
}

function fallbackCopy(text, done) {
  const ta = document.createElement('textarea');
  ta.value = text;
  ta.style.position = 'fixed';
  ta.style.opacity = '0';
  document.body.appendChild(ta);
  ta.select();
  try { document.execCommand('copy'); done && done(); } catch (e) { showToast('Не удалось скопировать', 'error'); }
  document.body.removeChild(ta);
}

function submitFilters(form) {
  const params = new URLSearchParams(new FormData(form));
  for (const [k, v] of [...params.entries()]) if (!v) params.delete(k);
  location.href = `${location.pathname}?${params.toString()}`;
}


function formatDateForInput(date) {
  const pad = (n) => String(n).padStart(2, '0');
  return `${date.getFullYear()}-${pad(date.getMonth() + 1)}-${pad(date.getDate())}T${pad(date.getHours())}:${pad(date.getMinutes())}`;
}

function setDatetimeValue(input, value) {
  if (!input || !value) return;
  const normalized = String(value).replace(' ', 'T').slice(0, 16);
  input.value = normalized;
  enforceDatetimeMin(input, true);
}


function getMinDateTimeValue(input = null) {
  const value = input?.getAttribute('min') || document.querySelector('input[type="datetime-local"][min]')?.getAttribute('min') || '';
  return value ? String(value).slice(0, 16) : '';
}

function enforceDatetimeMin(input, silent = false) {
  if (!input || input.type !== 'datetime-local') return true;
  const min = getMinDateTimeValue(input);
  if (!min) return true;
  input.min = min;
  if (input.value && input.value < min) {
    input.value = min;
    if (!silent) showToast('Нельзя выбрать время, которое уже прошло. Подставлено ближайшее доступное время.');
    return false;
  }
  return true;
}

function validateDatetimeInputs(root = document) {
  let ok = true;
  root.querySelectorAll('input[type="datetime-local"]').forEach(input => {
    const result = enforceDatetimeMin(input, false);
    if (!result) ok = false;
  });
  return ok;
}

function setupDatetimeMinGuards() {
  const min = document.querySelector('input[type="datetime-local"][min]')?.getAttribute('min') || '';
  document.querySelectorAll('input[type="datetime-local"]').forEach(input => {
    if (min && !input.min) input.min = min;
    input.addEventListener('change', () => enforceDatetimeMin(input, false));
    input.addEventListener('blur', () => enforceDatetimeMin(input, true));
  });
}

function getSelectedQueueMode() {
  const el = document.querySelector('#addQueueForm input[name="mode"]:checked');
  return el ? el.value : 'simple';
}

function getModalDefaultSlot(modalId) {
  const modal = document.getElementById(modalId);
  return modal ? (modal.dataset.defaultSlot || '') : '';
}

function getCampaignOptionNextSlot(selectEl) {
  if (!selectEl) return '';
  const opt = selectEl.options[selectEl.selectedIndex];
  return opt ? (opt.dataset.nextSlot || '') : '';
}

function refreshNextSlotForQueue(force = false) {
  const form = document.getElementById('addQueueForm');
  if (!form) return;
  const input = form.querySelector('input[name="scheduled_at"]');
  if (!input) return;
  const mode = getSelectedQueueMode();
  let value = getModalDefaultSlot('addQueueModal');
  if (mode === 'campaign') {
    value = getCampaignOptionNextSlot(form.querySelector('select[name="campaign_id"]')) || value;
  }
  if (force || !input.value) setDatetimeValue(input, value);
}

function refreshNextSlotForLead(force = false) {
  const form = document.getElementById('createLeadForm');
  if (!form) return;
  const input = form.querySelector('input[name="scheduled_at"]');
  if (!input) return;
  let value = getCampaignOptionNextSlot(form.querySelector('select[name="campaign_id"]')) || getModalDefaultSlot('createLeadModal');
  if (force || !input.value) setDatetimeValue(input, value);
}

function syncToggleGroups(root = document) {
  root.querySelectorAll('[data-toggle-group]').forEach(group => {
    group.querySelectorAll('.toggle-option').forEach(label => {
      const input = label.querySelector('input[type="radio"]');
      label.classList.toggle('active', !!(input && input.checked));
      input?.addEventListener('change', () => {
        group.querySelectorAll('.toggle-option').forEach(opt => opt.classList.remove('active'));
        label.classList.add('active');
      });
    });
  });
}

function syncRadioCards(root = document) {
  root.querySelectorAll('.radio-card').forEach(card => {
    const input = card.querySelector('input[type="radio"]');
    const name = input?.name;
    if (!input || !name) return;
    card.classList.toggle('active-option', input.checked);
    input.addEventListener('change', () => {
      root.querySelectorAll(`.radio-card input[name="${name}"]`).forEach(r => r.closest('.radio-card')?.classList.remove('active-option'));
      card.classList.add('active-option');
    });
  });
}



function isQueuePage() {
  return !!document.getElementById('queueTasksPanel');
}

function shouldSkipQueueRefresh() {
  if (!isQueuePage()) return true;
  if (document.querySelector('.modal-backdrop.open')) return true;
  const active = document.activeElement;
  const panel = document.getElementById('queueTasksPanel');
  if (active && panel && panel.contains(active) && ['INPUT', 'SELECT', 'TEXTAREA'].includes(active.tagName)) return true;
  return false;
}

async function refreshQueueTasksPanel() {
  if (shouldSkipQueueRefresh()) return;
  const currentPanel = document.getElementById('queueTasksPanel');
  if (!currentPanel) return;
  const statusEl = currentPanel.querySelector('[data-queue-refresh-status]');
  if (statusEl) statusEl.textContent = 'обновляется…';
  try {
    const res = await fetch(window.location.href, {
      headers: { 'X-Requested-With': 'queue-refresh' },
      cache: 'no-store',
    });
    if (!res.ok) throw new Error(`HTTP ${res.status}`);
    const html = await res.text();
    const doc = new DOMParser().parseFromString(html, 'text/html');
    const newPanel = doc.getElementById('queueTasksPanel');
    if (!newPanel) throw new Error('queueTasksPanel not found');
    currentPanel.replaceWith(newPanel);
    const newStatusEl = document.querySelector('#queueTasksPanel [data-queue-refresh-status]');
    if (newStatusEl) {
      const now = new Date();
      const pad = (n) => String(n).padStart(2, '0');
      newStatusEl.textContent = `обновлено ${pad(now.getHours())}:${pad(now.getMinutes())}:${pad(now.getSeconds())}`;
    }
  } catch (err) {
    const current = document.getElementById('queueTasksPanel');
    const currentStatus = current?.querySelector('[data-queue-refresh-status]');
    if (currentStatus) currentStatus.textContent = 'ошибка обновления';
    console.warn('Queue refresh failed', err);
  }
}

function startQueueAutoRefresh() {
  if (!isQueuePage()) return;
  window.queueRefreshTimer = setInterval(refreshQueueTasksPanel, 5000);
}

document.addEventListener('DOMContentLoaded', () => {
  const path = location.pathname;
  document.querySelectorAll('[data-nav]').forEach(a => {
    const key = a.getAttribute('data-nav');
    if ((key === 'dashboard' && path === '/') || (key !== 'dashboard' && path.includes(key))) a.classList.add('active');
  });
  syncToggleGroups();
  syncRadioCards();
  setupDatetimeMinGuards();
  if (document.getElementById('addQueueModal')) refreshNextSlotForQueue(false);
  if (document.getElementById('createLeadModal')) refreshNextSlotForLead(false);
  startQueueAutoRefresh();
});

function openModal(id) {
  const modal = document.getElementById(id);
  if (modal) {
    modal.classList.add('open');
    if (id === 'addQueueModal') {
      refreshNextSlotForQueue(false);
    }
    if (id === 'createLeadModal') refreshNextSlotForLead(false);
  }
}

function closeModal(id) {
  const modal = document.getElementById(id);
  if (modal) modal.classList.remove('open');
}

function closeAllModals() {
  document.querySelectorAll('.modal-backdrop.open').forEach(m => m.classList.remove('open'));
}

document.addEventListener('click', (event) => {
  if (event.target.classList && event.target.classList.contains('modal-backdrop')) {
    event.target.classList.remove('open');
  }
});



function clearDeclarerSelection(button) {
  const root = declarerRoot(button);
  const form = button?.closest?.('form') || document.getElementById('addQueueForm');
  if (!root || !form) return;

  if (form.declarer_id) form.declarer_id.value = '';
  if (form.company_inn) form.company_inn.value = '';
  if (form.company_ogrn) form.company_ogrn.value = '';
  if (form.company_address) form.company_address.value = '';

  const selected = root.querySelector('[data-declarer-selected]');
  if (selected) {
    selected.classList.add('empty-state');
    selected.innerHTML = '<strong>Компания не выбрана</strong><span>Выберите компанию из списка слева, чтобы увидеть полные данные и подставить их в звонок.</span>';
  }

  root.querySelectorAll('.company-card.selected').forEach(el => el.classList.remove('selected'));
}

document.addEventListener('keydown', (event) => {
  if (event.key === 'Escape') closeAllModals();
});

function toggleQueueMode(mode) {
  document.querySelectorAll('[data-queue-mode]').forEach(el => {
    el.classList.toggle('hidden', el.getAttribute('data-queue-mode') !== mode);
  });

  if (mode === 'campaign') {
    const root = getDeclarerPickerRoot?.();
    // Load the company list right away so the user immediately sees what to pick from.
    if (root && !(root._declarerItems || []).length) loadDeclarersList(root);
  }
}

function addInfoVarRow(key = '', value = '') {
  const container = document.getElementById('infoVarsRows');
  if (!container) return;
  const row = document.createElement('div');
  row.className = 'kv-row';
  const k = document.createElement('input');
  k.className = 'kv-key';
  k.placeholder = 'Ключ (name)';
  k.value = key;
  const v = document.createElement('input');
  v.className = 'kv-value';
  v.placeholder = 'Значение (Иван)';
  v.value = value;
  const del = document.createElement('button');
  del.type = 'button';
  del.className = 'btn btn-sm btn-danger';
  del.textContent = '×';
  del.onclick = () => row.remove();
  row.append(k, v, del);
  container.appendChild(row);
}

function collectInfoVars(form) {
  const obj = {};
  form.querySelectorAll('.kv-row').forEach((row) => {
    const key = (row.querySelector('.kv-key')?.value || '').trim();
    const value = (row.querySelector('.kv-value')?.value || '').trim();
    if (key) obj[key] = value;
  });
  return obj;
}

async function addToQueueForm(form) {
  if (!validateDatetimeInputs(form)) return;
  const data = formToJson(form);
  const mode = (form.querySelector('input[name="mode"]:checked') || {}).value || 'simple';
  data.mode = mode;
  // В режиме «Компании» группа определяется автоматически (блок компании),
  // поэтому выбранная группа обзвона учитывается только в режиме «Номер».
  if (mode === 'campaign') delete data.campaign_id;
  const infoVars = collectInfoVars(form);
  if (Object.keys(infoVars).length) data.info_vars = infoVars; else delete data.info_vars;
  await safeAction(() => api('/api/call-tasks/add-to-queue', {
    method: 'POST',
    body: JSON.stringify(data)
  }), 'Задача добавлена в очередь');
}


function toggleImportNewGroup(select) {
  const block = document.querySelector('[data-import-new]');
  if (block) block.classList.toggle('hidden', !!select.value);
}

async function importCsvForm(form) {
  const fileInput = form.querySelector('input[name="file"]');
  if (!fileInput || !fileInput.files.length) { showToast('Выберите CSV-файл', 'error'); return; }
  if (!validateDatetimeInputs(form)) return;

  const box = form.querySelector('[data-import-result]');
  const submit = form.querySelector('[data-import-submit]');
  const body = new FormData(form);
  body.set('start_now', form.querySelector('input[name="start_now"]').checked ? 'true' : 'false');

  if (submit) { submit.disabled = true; submit.textContent = 'Импортирую…'; }
  if (box) { box.style.display = 'block'; box.innerHTML = '<div class="field-hint">Загружаю файл и создаю очередь…</div>'; }

  try {
    // FormData: Content-Type ставит браузер сам (с boundary), поэтому не используем api().
    const res = await fetch(withBasePath('/api/call-tasks/import-csv'), { method: 'POST', body });
    const text = await res.text();
    if (!res.ok) throw new Error(text || `HTTP ${res.status}`);
    const data = JSON.parse(text);
    const skipped = Object.entries(data.skipped || {}).map(([k, v]) => `${k}: ${v}`).join(' · ') || 'нет';
    if (box) {
      box.innerHTML = `<div class="settings-note"><div class="settings-note-title">Импорт завершён</div>`
        + `<div>Группа: <b>${escapeHtml(data.campaign_name || '')}</b></div>`
        + `<div>Строк в файле: ${data.rows_in_file} · создано задач: <b>${data.created}</b>`
        + (data.enqueued ? ` · поставлено в работу: ${data.enqueued}` : '') + `</div>`
        + `<div>Пропущено — ${escapeHtml(skipped)}</div></div>`;
    }
    showToast(`Импортировано задач: ${data.created}`);
    setTimeout(() => location.href = `${location.pathname}?campaign_id=${data.campaign_id}`, 1200);
  } catch (err) {
    console.error(err);
    if (box) box.innerHTML = `<div class="auth-error">Ошибка импорта: ${escapeHtml(err.message)}</div>`;
    showToast('Импорт не удался', 'error');
  } finally {
    if (submit) { submit.disabled = false; submit.textContent = 'Импортировать'; }
  }
}

function collectRetrySettings(form) {
  const statuses = ['no_answer', 'busy', 'failed', 'short_call', 'rejected', 'voicemail'];
  const rules = {};
  for (const status of statuses) {
    const enabled = !!form.querySelector(`[name="${status}_enabled"]`)?.checked;
    const minutes = Number(form.querySelector(`[name="${status}_minutes"]`)?.value || 1);
    rules[status] = { enabled, retry_after_minutes: minutes };
  }
  return { max_attempts: Number(form.max_attempts?.value || 5), rules };
}

async function updateRetrySettingsForm(form) {
  const data = collectRetrySettings(form);
  await safeAction(() => api('/api/retry-settings', {
    method: 'PUT',
    body: JSON.stringify(data)
  }), 'Настройки перезвона сохранены');
}

function deleteTask(id) {
  return safeAction(() => api(`/api/call-tasks/${id}`, { method: 'DELETE' }), 'Объект удалён из очереди');
}

function openCampaignSettingsFromButton(button) {
  const form = document.getElementById('campaignSettingsForm');
  if (!form) return;
  const d = button.dataset;
  form.campaign_id.value = d.id || '';
  form.name.value = d.name || '';
  form.description.value = d.description || '';
  form.max_attempts.value = d.maxAttempts || 5;
  form.max_concurrent_calls.value = d.maxConcurrentCalls || 3;
  form.calls_per_hour.value = d.callsPerHour || 60;
  form.timezone.value = d.timezone || 'Europe/Moscow';
  form.start_time.value = d.startTime || '09:00';
  form.end_time.value = d.endTime || '18:00';
  if (form.script_id) form.script_id.value = d.scriptId || '';
  openModal('campaignSettingsModal');
}

async function updateCampaignSettingsForm(form) {
  const data = formToJson(form);
  const id = data.campaign_id;
  delete data.campaign_id;
  await safeAction(() => api(`/api/campaigns/${id}`, {
    method: 'PATCH',
    body: JSON.stringify(data)
  }), 'Настройки группы обзвона сохранены');
}

async function createCampaignFromModal(form) {
  const data = formToJson(form);
  await safeAction(() => api('/api/campaigns', { method: 'POST', body: JSON.stringify(data) }), 'Группа обзвона создана');
}

function declarerRoot(buttonOrEl) {
  return buttonOrEl?.closest?.('.declarer-picker') || document.querySelector('.declarer-picker');
}



function getDeclarerPickerRoot() {
  return document.querySelector('.declarer-picker');
}

async function prefetchDeclarerCompanies() {
  return [];
}

async function showDeclarerCompaniesList() {
  const root = getDeclarerPickerRoot();
  const results = root?.querySelector('[data-declarer-results]');
  if (!results) return;
  results.classList.remove('hidden');
  results.innerHTML = '<div class="declarer-result muted">Введите название, ИНН или регион и нажмите “Найти”.</div>';
}

function escapeHtml(value) {
  return String(value ?? '').replace(/[&<>'"]/g, ch => ({'&':'&amp;','<':'&lt;','>':'&gt;',"'":'&#39;','"':'&quot;'}[ch]));
}


function declarerSummary(item) {
  const parts = [];
  if (item.inn) parts.push(`ИНН: ${escapeHtml(item.inn)}`);
  if (item.region) parts.push(`Регион: ${escapeHtml(item.region)}`);
  if (item.activity) parts.push(escapeHtml(item.activity));
  if (item.phone) parts.push(`Тел: ${escapeHtml(item.phone)}`);
  return parts.join(' · ') || 'данные не заполнены';
}

function getDeclarerSearchText(item) {
  return [
    item.id,
    item.name,
    item.inn,
    item.ogrn,
    item.region,
    item.phone,
    item.address,
    item.okved,
    item.activity,
    item.opf,
    item.state,
    item.source_table,
    item.search_label
  ].filter(Boolean).join(' ').toLowerCase();
}

function renderDeclarerResults(root, items, query = '') {
  const results = root.querySelector('[data-declarer-results]');
  if (!results) return;
  results.classList.remove('hidden');

  const q = String(query || '').trim().toLowerCase();
  const allItems = Array.isArray(items) ? items : [];
  const filtered = q
    ? allItems.filter(item => getDeclarerSearchText(item).includes(q))
    : allItems;

  if (!filtered.length) {
    results.innerHTML = `<div class="declarer-result muted">Компании не найдены${q ? ` по запросу “${escapeHtml(query)}”` : ''}</div>`;
    return;
  }

  results.innerHTML = `
    <div class="declarer-result muted">Показано: ${filtered.length} из ${allItems.length}</div>
    ${filtered.map(item => `
      <button class="company-card" type="button"
        data-declarer-id="${escapeHtml(item.id || '')}"
        onclick="selectDeclarerForQueue(this)">
        <div class="company-card-title">${escapeHtml(item.name || 'Компания')}</div>
        <div class="company-card-meta">${declarerSummary(item)}</div>
      </button>
    `).join('')}
  `;
}

function filterDeclarerCompanies(input) {
  const root = declarerRoot(input);
  if (!root) return;
  const items = root._declarerItems || [];
  const results = root.querySelector('[data-declarer-results]');
  if (!items.length) {
    if (results) {
      results.classList.remove('hidden');
      results.innerHTML = '<div class="declarer-result muted">Введите запрос и нажмите “Найти”.</div>';
    }
    return;
  }
  renderDeclarerResults(root, items, input?.value || '');
}

async function loadDeclarerCompanies(button) {
  return searchDeclarersForQueue(button);
}

async function loadDeclarersList(root, q = '') {
  const results = root?.querySelector('[data-declarer-results]');
  if (!root || !results) return;
  results.classList.remove('hidden');
  results.innerHTML = '<div class="declarer-result muted">Загружаю список компаний...</div>';

  try {
    const url = q
      ? `/api/declarers/search?q=${encodeURIComponent(q)}&limit=200`
      : '/api/declarers/search?limit=500';
    const data = await api(url);
    if (!data.ok) {
      root._declarerItems = [];
      results.innerHTML = `<div class="declarer-result error">${escapeHtml(data.error || 'Источник компаний не настроен')}</div>`;
      return;
    }
    root._declarerItems = data.items || [];
    // Server search already narrowed the list; client filter applies only the local input value.
    const input = root.querySelector('[data-declarer-search]');
    renderDeclarerResults(root, root._declarerItems, q ? '' : (input?.value || ''));
  } catch (err) {
    root._declarerItems = [];
    results.innerHTML = `<div class="declarer-result error">Ошибка загрузки: ${escapeHtml(err.message)}</div>`;
  }
}

async function searchDeclarersForQueue(button) {
  const root = declarerRoot(button);
  if (!root) return;
  const input = root.querySelector('[data-declarer-search]');
  const q = (input?.value || '').trim();
  // Empty query -> reload the default full list; otherwise server-side search.
  return loadDeclarersList(root, q);
}

async function selectDeclarerForQueue(button) {
  const root = declarerRoot(button);
  const form = button.closest('form');
  if (!root || !form) return;

  const id = button.dataset.declarerId;
  if (!id) return;
  button.classList.add('loading');

  try {
    const data = await api(`/api/declarers/${encodeURIComponent(id)}`);
    if (!data.ok || !data.item) {
      showToast(data.error || 'Компания не найдена', 'error');
      return;
    }
    populateDeclarerForm(form, root, data.item);
    const results = root.querySelector('[data-declarer-results]');
    if (results) results.querySelectorAll('.company-card').forEach(el => el.classList.toggle('selected', el === button));
  } catch (err) {
    showToast(`Не удалось загрузить компанию: ${err.message}`, 'error');
  } finally {
    button.classList.remove('loading');
  }
}

function companyDetailHtml(item) {
  const row = (label, value) => value ? `<div class="k">${escapeHtml(label)}</div><div class="v">${escapeHtml(value)}</div>` : '';
  return `
    <div class="selected-company-card">
      <div class="selected-company-title">${escapeHtml(item.name || 'Компания')}</div>
      <div class="selected-company-sub">${declarerSummary(item)}</div>
      <div class="kv mini-kv">
        ${row('ИНН', item.inn)}
        ${row('ОГРН', item.ogrn)}
        ${row('Регион', item.region)}
        ${row('Телефон', item.phone)}
        ${row('Деятельность', item.activity)}
        ${row('ОПФ', item.opf)}
        ${row('Статус', item.state)}
        ${row('Адрес', item.address)}
      </div>
    </div>
  `;
}



document.addEventListener('keydown', (event) => {
  if (event.key === 'Enter' && event.target.matches('[data-declarer-search]')) {
    event.preventDefault();
    searchDeclarersForQueue(event.target);
  }
});


function populateDeclarerForm(form, root, item) {
  if (!form || !root || !item) return;
  form.declarer_id.value = item.id || '';
  form.company_inn.value = item.inn || '';
  form.company_ogrn.value = item.ogrn || '';
  form.company_address.value = item.address || '';
  // Форма создания группы: подставляем название компании как имя группы.
  const nameInput = form.querySelector('input[name="name"]');
  if (nameInput) nameInput.value = item.name || nameInput.value;
  if (form.company_name) form.company_name.value = item.name || '';
  if (form.region) form.region.value = item.region || item.address || '';
  if (form.phone && item.phone) form.phone.value = item.phone;
  // Input поиска не заполняем выбранной компанией: он остаётся фильтром списка.
  const selected = root.querySelector('[data-declarer-selected]');
  if (selected) {
    selected.classList.remove('hidden', 'empty-state');
    selected.innerHTML = companyDetailHtml(item);
  }
}

async function setupDeclarerFromQuery() {
  if (!document.getElementById('addQueueForm')) return;
  const params = new URLSearchParams(location.search);
  const id = params.get('declarer_id') || params.get('company_id');
  if (!id) return;
  openModal('addQueueModal');
  const companyMode = document.querySelector('input[name="mode"][value="campaign"]');
  if (companyMode) {
    companyMode.checked = true;
    toggleQueueMode('campaign');
    syncRadioCards();
  }
  try {
    const data = await api(`/api/declarers/${encodeURIComponent(id)}`);
    if (data.ok && data.item) {
      const form = document.getElementById('addQueueForm');
      const root = document.querySelector('.declarer-picker');
      populateDeclarerForm(form, root, data.item);
    } else {
      showToast(data.error || 'Компания не найдена');
    }
  } catch (err) {
    showToast(`Не удалось загрузить компанию: ${err.message}`);
  }
}


// Expose functions used by inline HTML handlers.
// This avoids ReferenceError with cached/deferred scripts and inline onclick handlers.
Object.assign(window, {
  loadDeclarerCompanies,
  searchDeclarersForQueue,
  filterDeclarerCompanies,
  selectDeclarerForQueue,
  clearDeclarerSelection,
  showDeclarerCompaniesList,
  prefetchDeclarerCompanies,
});

window.addEventListener('DOMContentLoaded', () => {
  setupDeclarerFromQuery();
});

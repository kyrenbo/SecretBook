/* SecretBook Web UI——pywebview 桥调用层 */
'use strict';

const $ = (id) => document.getElementById(id);
let api = null;   // pywebviewready 后注入
let STATE = { items: [], currentId: null, filter: '', totpTimer: null };

/* ═══ 通用 ═══ */
function toast(msg) {
  const t = $('toast');
  t.textContent = msg;
  t.classList.remove('hidden');
  clearTimeout(t._h);
  t._h = setTimeout(() => t.classList.add('hidden'), 2400);
}
function switchPage(name) {
  for (const p of ['entries', 'health', 'logs']) {
    $('page-' + p).classList.toggle('hidden', p !== name);
  }
  document.querySelectorAll('.rail-btn[data-nav]').forEach(b => {
    b.classList.toggle('on', b.dataset.nav === name);
  });
  if (name === 'health') renderHealth();
  if (name === 'logs') renderLogs();
}

/* ═══ 登录 ═══ */
function init() {
  api = window.pywebview.api;
  api.ui_ready_ack();   // 通知 Python：JS 初始化完成（替代不可靠的 loaded 事件）
}
if (window.pywebview && window.pywebview.api) { init(); }
else { window.addEventListener('pywebviewready', init); }

$('login-btn').onclick = async () => {
  if (!api) return;
  const r = await api.login($('login-user').value, $('login-pass').value);
  if (r.ok) {
    $('view-login').classList.add('hidden');
    $('view-main').classList.remove('hidden');
    await loadEntries();
  } else {
    $('login-msg').textContent = r.message;
  }
};
$('login-pass').addEventListener('keydown', e => { if (e.key === 'Enter') $('login-btn').click(); });

$('logout-btn').onclick = async () => {
  await api.logout();
  $('view-main').classList.add('hidden');
  $('view-login').classList.remove('hidden');
  $('login-pass').value = '';
  $('login-msg').textContent = '';
};

/* ═══ 主题 ═══ */
$('theme-toggle').onclick = () => document.body.classList.toggle('light');

/* ═══ 导航 ═══ */
document.querySelectorAll('.rail-btn[data-nav]').forEach(b => {
  b.onclick = () => switchPage(b.dataset.nav);
});

/* ═══ 条目列表 ═══ */
async function loadEntries() {
  const r = await api.list_passwords();
  STATE.items = r.items;
  renderList();
  $('status-count').textContent = `${r.total} 条 · 平均强度 ${avg()}`;
}
function avg() {
  if (!STATE.items.length) return 0;
  return Math.round(STATE.items.reduce((s, e) => s + e.strength, 0) / STATE.items.length);
}
function pillCls(s) { return s >= 80 ? 'g' : s >= 50 ? 'o' : 'r'; }
function pillLabel(s) { return (s >= 80 ? '强 ' : s >= 50 ? '中 ' : '弱 ') + s; }

function renderList() {
  const box = $('entry-list');
  box.innerHTML = '';
  const needle = STATE.filter.toLowerCase();
  for (const e of STATE.items) {
    const hay = `${e.website} ${e.username} ${e.notes} ${e.category}`.toLowerCase();
    if (needle && !hay.includes(needle)) continue;
    const row = document.createElement('div');
    row.className = 'entry-row' + (e.id === STATE.currentId ? ' sel' : '');
    row.innerHTML = `
      <div class="avatar">${(e.website || '？')[0].toUpperCase()}</div>
      <div class="entry-main"><div class="entry-name">${esc(e.website)}</div>
      <div class="entry-user">${esc(e.username)}</div></div>
      ${e.has_totp ? '<span class="totp">••••••</span>' : ''}
      <span class="pill ${pillCls(e.strength)}">${pillLabel(e.strength)}</span>`;
    row.onclick = () => selectEntry(e.id);
    box.appendChild(row);
  }
  if (!box.children.length) {
    box.innerHTML = '<div class="empty-hint">没有匹配的条目</div>';
  }
}

function esc(s) {
  return String(s ?? '').replace(/[&<>"]/g,
    c => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;' }[c]));
}

$('search').addEventListener('input', e => {
  STATE.filter = e.target.value;
  renderList();
});

/* ═══ 详情面板 ═══ */
async function selectEntry(id) {
  STATE.currentId = id;
  renderList();
  const e = await api.get_entry(id);
  const d = $('detail');
  d.innerHTML = `
    <div class="d-title">${esc(e.website)}</div>
    <div class="d-sub">${esc(e.category || '未分类')} ·
      <span class="${e.strength >= 80 ? 'okish' : e.strength >= 50 ? 'dangerish' : ''}"
      >强度 ${pillLabel(e.strength)}</span></div>
    ${field('用户名', e.username, e.id, 'username')}
    ${field(e.show_pw ? '密码（可见）' : '密码', e.show_pw ? e.password : '•'.repeat(Math.min(e.password.length, 14)), e.id, 'password', true)}
    ${e.url ? field('网址', e.url, e.id, 'url') : ''}
    ${e.has_totp ? totpBox(e.id) : ''}
    ${e.notes ? `<div class="d-label">备注</div><div class="d-value">${esc(e.notes)}</div>` : ''}
    <div class="d-btns">
      <button class="btn" onclick="api.edit_entry(${e.id})">编辑</button>
      <button class="btn danger" onclick="api.delete_entry(${e.id})">删除</button>
    </div>`;
  d.querySelectorAll('[data-copy]').forEach(b => {
    b.onclick = async () => {
      const r = await api.copy_field(e.id, b.dataset.copy);
      toast(r.message);
      if (b.dataset.copy === 'password') startTotpPoll(e.id);
    };
  });
  const tog = d.querySelector('[data-toggle]');
  if (tog) tog.onclick = () => { e.show_pw = !e.show_pw; selectEntry(e.id); };
  startTotpPoll(e.id);
}

function field(label, value, id, fname, isPw = false) {
  return `
    <div class="d-label">${label}</div>
    <div class="d-field"><span class="d-value">${esc(value)}</span>
      ${isPw ? `<button class="d-copy" data-toggle>显示</button>` : ''}
      <button class="d-copy" data-copy="${fname}">复制</button>
    </div>`;
}
function totpBox(id) {
  return `
    <div class="d-totp" id="totp-box">
      <div class="meta">两步验证码</div>
      <div class="code" id="totp-code">······</div>
    </div>`;
}
function startTotpPoll(id) {
  clearInterval(STATE.totpTimer);
  STATE.totpTimer = setInterval(async () => {
    if (STATE.currentId !== id) return clearInterval(STATE.totpTimer);
    const r = await api.totp_code(id);
    const el = $('totp-code');
    if (r && r.code && el) {
      el.textContent = r.code;
      const meta = document.querySelector('#totp-box .meta');
      if (meta) meta.textContent = `两步验证码 · ${r.remaining}s`;
    }
  }, 1000);
}

/* ═══ 健康仪表盘 ═══ */
async function renderHealth() {
  const r = await api.health_scan();
  const tone = r.health_score >= 80 ? 'var(--success)'
             : r.health_score >= 60 ? 'var(--warn)' : 'var(--danger)';
  const rows = [];
  for (const s of r.stale) rows.push(
    `<div class="fix-row" onclick="locate(${s.id})"><span class="pill r">立即</span>
     更换 ${esc(s.website)} 密码（超龄）<span style="margin-left:auto;color:var(--accent)">→</span></div>`);
  for (const w of r.weak) rows.push(
    `<div class="fix-row" onclick="locate(${w.id})"><span class="pill o">建议</span>
     加强 ${esc(w.website)} 密码（弱 ${w.score}）<span style="margin-left:auto;color:var(--accent)">→</span></div>`);
  $('dash').innerHTML = `
    <div class="hero"><div class="big">${r.health_score}</div>
      <div class="desc"><b>${r.health_score >= 80 ? '良好' : r.health_score >= 60 ? '一般，建议处理' : '需要立即处理'}</b>
      <span>与 CLI / 健康报告同口径实时计算</span></div></div>
    <div class="cards">
      <div class="card"><div class="n" style="color:${r.weak_count ? 'var(--danger)' : 'var(--success)'}">${r.weak_count}</div><div class="l">弱密码</div></div>
      <div class="card"><div class="n" style="color:${r.stale.length ? 'var(--warn)' : 'var(--success)'}">${r.stale.length}</div><div class="l">超龄未更换</div></div>
      <div class="card"><div class="n" style="color:var(--info)">${r.totp_count} / ${r.total}</div><div class="l">已启用 2FA</div></div>
    </div>
    <div class="fix-list"><div class="fix-head">需要处理（双击定位）</div>
    ${rows.join('') || '<div class="fix-row">✓ 没有需要处理的项目</div>'}</div>`;
}
function locate(id) {
  switchPage('entries');
  selectEntry(id);
}
window.locate = locate;

/* ═══ 日志 ═══ */
async function renderLogs() {
  const r = await api.seclog_tail(80);
  $('logs').innerHTML = r.items.map(i =>
    `<div class="log-row"><span class="t">${esc(i.time)}</span><span>${esc(i.action)} · ${esc(i.detail || '')}</span></div>`
  ).join('') || '<div class="empty-hint">暂无日志</div>';
}

/* ═══ 编辑/删除（pywebview 桥直接挂） ═══ */
window.api = {
  edit_entry: (id) => toast('R2：编辑表单复用 Web 模态（开发中）'),
  delete_entry: async (id) => toast('R2：删除确认流程（开发中）'),
};

/* ═══ Ctrl+K 快速搜索 ═══ */
const quick = $('quick');
document.addEventListener('keydown', e => {
  if ((e.ctrlKey || e.metaKey) && e.key.toLowerCase() === 'k') {
    e.preventDefault();
    if ($('view-main').classList.contains('hidden')) return;
    quick.classList.remove('hidden');
    $('quick-input').value = '';
    quickFilter('');
    $('quick-input').focus();
  } else if (e.key === 'Escape' && !quick.classList.contains('hidden')) {
    quick.classList.add('hidden');
  }
});
$('quick-input').addEventListener('input', e => quickFilter(e.target.value));
$('quick-input').addEventListener('keydown', e => {
  const rows = [...document.querySelectorAll('#quick-results .q-row')];
  const cur = rows.findIndex(r => r.classList.contains('on'));
  if (e.key === 'ArrowDown' || e.key === 'ArrowUp') {
    e.preventDefault();
    const next = e.key === 'ArrowDown' ? Math.min(cur + 1, rows.length - 1) : Math.max(cur - 1, 0);
    rows.forEach(r => r.classList.remove('on'));
    if (rows[next]) rows[next].classList.add('on');
  } else if (e.key === 'Enter') {
    const row = rows[cur] || rows[0];
    if (!row) return;
    if (e.ctrlKey) { row.click(); quick.classList.add('hidden'); locate(row._id); }
    else { quickCopy(row._id); }
  }
});
function quickFilter(text) {
  const box = $('quick-results');
  box.innerHTML = '';
  const needle = text.toLowerCase();
  const matches = STATE.items.filter(e =>
    !needle || `${e.website} ${e.username} ${e.notes}`.toLowerCase().includes(needle));
  matches.slice(0, 8).forEach((e, i) => {
    const row = document.createElement('div');
    row.className = 'q-row' + (i === 0 ? ' on' : '');
    row._id = e.id;
    row.innerHTML = `
      <div class="avatar">${(e.website || '？')[0].toUpperCase()}</div>
      <div class="entry-main"><div class="entry-name">${esc(e.website)}</div>
      <div class="entry-user">${esc(e.username)}</div></div>
      <span class="pill ${pillCls(e.strength)}">${pillLabel(e.strength)}</span>`;
    row.onclick = () => { quick.classList.add('hidden'); selectEntry(e.id); };
    box.appendChild(row);
  });
  $('quick-foot').textContent =
    `${matches.length} 条匹配 · ↑↓ 选择 · Enter 复制密码 · Ctrl+Enter 定位 · Esc 关闭`;
}
async function quickCopy(id) {
  const r = await api.copy_field(id, 'password');
  toast(r.message);
  quick.classList.add('hidden');
}
window.notify = (msg) => toast(msg);

/* ═══ 新增（R2 完整表单；当前占位） ═══ */
$('add-btn').onclick = () => toast('R2：新增表单（开发中）');

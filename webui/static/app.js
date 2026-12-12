/* SecretBook Web UI——本地 JSON API 传输层 + 工作台逻辑 */
'use strict';

const $ = (id) => document.getElementById(id);

/* ═══ 会话令牌 ═══
 * 后端每次启动随机生成，经 URL fragment（#token=…）送达——fragment 不进 HTTP 请求行，
 * 也不随 Referer 外泄。读到后立即从地址栏抹掉并存 sessionStorage（仅本标签页；刷新不丢）。
 * 不带 / 带错令牌的请求一律被后端 401：同机其他进程、浏览器里的其他网页都调不动 API。 */
const TOKEN = (() => {
  const m = location.hash.match(/[#&]token=([^&]+)/);
  if (m) {
    let token = m[1];
    try { token = decodeURIComponent(token); } catch (e) { /* 保持原样 */ }
    try { sessionStorage.setItem('sb_token', token); } catch (e) { /* 存不下也先用在内存里 */ }
    history.replaceState(null, '', location.pathname + location.search);   // 抹掉地址栏里的令牌
    return token;
  }
  try { return sessionStorage.getItem('sb_token') || ''; } catch (e) { return ''; }
})();

let STATE = {
  items: [],            // 列表元数据（不含密码）
  currentId: null,      // 当前选中条目 id
  current: null,        // 当前选中条目详情（含明文密码——仅选中期间驻留内存）
  selectSeq: 0,         // 选中序号（竞态防护）
  showPw: false,        // 详情面板密码是否可见
  filter: '', totpTimer: null,
};

// 本地 JSON API 传输层（fetch → Python 后端）
let backendDown = false;
async function call(method, payload) {
  let r;
  try {
    r = await fetch('/api/' + method, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json', 'X-SecretBook-Token': TOKEN },
      body: JSON.stringify(payload || {}),
    });
  } catch (err) {
    backendDown = true;
    const e = new Error('后端服务未连接——请重新运行 main_web.py 启动程序');
    e.network = true;
    throw e;
  }
  backendDown = false;
  const data = await r.json().catch(() => ({}));
  if (!r.ok) {
    if (r.status === 401 && data.code === 'bad_token') tokenLost();
    throw new Error(data.error || ('HTTP ' + r.status));
  }
  return data;
}
function tokenLost() {
  // 页面不是从 main_web.py 给出的完整地址打开的，或后端已重启（旧令牌失效）
  if ($('view-main').classList.contains('hidden')) {
    $('login-msg').style.color = 'var(--danger)';
    $('login-msg').textContent = '缺少有效的会话令牌——请用 main_web.py 重新启动，并从它打印的完整地址打开';
  }
}
const api = {
  login: (username, password) => call('login', { username, password }),
  logout: () => call('logout'),
  list_passwords: () => call('list_passwords'),
  get_entry: (id) => call('get_entry', { entry_id: id }),
  copy_field: (id, field) => call('copy_field', { entry_id: id, field }),
  totp_code: (id) => call('totp_code', { entry_id: id }),
  generate_password: (length) => call('generate_password', { length }),
  evaluate_strength: (password) => call('evaluate_strength', { password }),
  health_scan: () => call('health_scan'),
  vault_stats: () => call('vault_stats'),
  export_csv: (confirm_word) => call('export_csv', { confirm_word }),
  export_state: () => call('export_state'),
  seclog_tail: () => call('seclog_tail'),
  lock: (reason) => call('lock', { reason }),
  lock_status: () => call('lock_status'),
  unlock_attempt: (password) => call('unlock_attempt', { password }),
  heartbeat: () => call('heartbeat'),
  add_entry: (p) => call('add_entry', p),
  update_entry: (p) => call('update_entry', p),
  delete_entry: (p) => call('delete_entry', p),
};
setInterval(() => api.heartbeat().then(r => {
  // 后端的一次性提示经心跳捎带（如「剪贴板中的密码已自动清除」）
  (r.notifications || []).forEach(toast);
}).catch(err => {
  if (err.network && !backendDown) {
    backendDown = true;
    toast('与后端服务断开——请重新运行 main_web.py');
  }
}), 3000);

// ?demo=1：视觉验收入口。仅 main_web.py --selftest 启动的后端才开放 /api/demo_seed
// （那个模式用的是隔离的临时数据目录）；正式模式下该接口 404，这里什么也不会发生。
// 前端不再内置任何演示凭据。
if (new URLSearchParams(location.search).get('demo') === '1') {
  setTimeout(async () => {
    try {
      const r = await fetch('/api/demo_seed',
        { headers: { 'X-SecretBook-Token': TOKEN } });
      if (!r.ok || !(await r.json()).ok) return;
      $('view-login').classList.add('hidden');
      $('view-main').classList.remove('hidden');
      await loadEntries();
      setTimeout(() => {
        const rows = document.querySelectorAll('#entry-list .entry-row');
        if (rows[1]) rows[1].click();
      }, 300);
    } catch (e) { /* 正式模式：无事发生 */ }
  }, 200);
}

/* ═══ 通用 ═══ */
function toast(msg) {
  const t = $('toast');
  t.textContent = msg;
  t.classList.remove('hidden');
  clearTimeout(t._h);
  t._h = setTimeout(() => t.classList.add('hidden'), 2400);
}
function switchPage(name) {
  showPage(name);
  if (name === 'health') renderHealth();
  if (name === 'stats') renderStats();
  if (name === 'entries') refreshExportBanner();
  if (name === 'logs') renderLogs();
}
// 只切可见性，不触发任何数据加载（会话清理后回到条目页用）
function showPage(name) {
  for (const p of ['entries', 'health', 'stats', 'logs']) {
    $('page-' + p).classList.toggle('hidden', p !== name);
  }
  document.querySelectorAll('.rail-item[data-nav]').forEach(b => {
    b.classList.toggle('on', b.dataset.nav === name);
  });
}

/* ═══ 会话清理 ═══
 * 退出 / 强制注销时必须把上一账户的一切从页面里抹掉。
 * 此前只隐藏工作台、详情面板 DOM 原样保留——同一窗口换账户登录后，下一个用户
 * 看得到上一个账户最后选中的条目（网站 / 用户名 / 网址 / 备注，点过「显示」
 * 还有明文密码）；强制注销路径更是只隐藏了页面、侧栏和旧数据都还在。 */
function resetSession() {
  clearInterval(STATE.totpTimer);
  STATE.items = [];
  STATE.current = null;
  STATE.currentId = null;
  STATE.selectSeq++;
  STATE.showPw = false;
  STATE.filter = '';
  $('search').value = '';
  $('entry-list').innerHTML = '';
  $('detail').innerHTML = '<div class="empty-hint">← 从列表选择一条密码</div>';
  $('dash').innerHTML = '';
  $('stats-cards').innerHTML = '';
  $('stats-note').textContent = '';
  $('logs').innerHTML = '';
  $('status-count').textContent = '';
  $('cnt-entries').textContent = '';
  $('cnt-health').textContent = '';
  $('export-banner').classList.add('hidden');
  exportBannerDismissed = false;
  closeForm();
  closeCsvExport();
  $('quick').classList.add('hidden');
  hideLockOverlay();
  showPage('entries');
}

function showLogin(message) {
  resetSession();
  $('view-main').classList.add('hidden');
  $('view-login').classList.remove('hidden');
  $('login-msg').textContent = message || '';
  $('login-pass').value = '';
  $('login-user').focus();
}

/* ═══ 登录 ═══ */
$('login-btn').onclick = async () => {
  let r;
  try {
    r = await api.login($('login-user').value, $('login-pass').value);
  } catch (err) {
    $('login-msg').textContent = err.message;
    $('login-msg').style.color = 'var(--danger)';
    return;
  }
  if (r.ok) {
    $('login-msg').textContent = '';
    $('view-login').classList.add('hidden');
    $('view-main').classList.remove('hidden');
    $('login-pass').value = '';   // 主密码不在登录表单里驻留
    try {
      await loadEntries();
    } catch (err) { toast(err.message); }
  } else {
    $('login-msg').textContent = r.message;
  }
};
$('login-pass').addEventListener('keydown', e => { if (e.key === 'Enter') $('login-btn').click(); });
$('login-user').addEventListener('keydown', e => { if (e.key === 'Enter') $('login-pass').focus(); });
$('login-user').focus();   // 打开即落在用户名框，直接开打

$('logout-btn').onclick = async () => {
  try {
    await api.logout();
  } catch (e) { /* 后端已断：本地会话照样要清 */ }
  resetSession();
  showLogin('');
};

/* ═══ 主题 ═══ */
// 记在 localStorage：下次打开还是上次选的主题（主题是界面偏好，与账户无关）
const THEME_KEY = 'sb_theme';
function setTheme(light, persist = true) {
  document.body.classList.toggle('light', light);
  $('theme-label').textContent = light ? '深色主题' : '浅色主题';
  if (persist) {
    try { localStorage.setItem(THEME_KEY, light ? 'light' : 'dark'); }
    catch (e) { /* 存不下（隐私模式等）：仅本次生效 */ }
  }
}
$('theme-toggle').onclick = () => setTheme(!document.body.classList.contains('light'));
try { if (localStorage.getItem(THEME_KEY) === 'light') setTheme(true, false); }
catch (e) { /* 读不到：用默认的深色 */ }

/* ═══ 导航 ═══ */
document.querySelectorAll('.rail-item[data-nav]').forEach(b => {
  b.onclick = () => switchPage(b.dataset.nav);
});
// 侧栏项是 div[role=button]：补键盘激活（Enter/空格），否则 Tab 到了也按不动
document.addEventListener('keydown', e => {
  const el = e.target.closest && e.target.closest('.rail-item[role="button"]');
  if (el && (e.key === 'Enter' || e.key === ' ')) { e.preventDefault(); el.click(); }
});
$('search-kbd').onclick = () => $('search').focus();

/* ═══ 条目列表 ═══ */
async function loadEntries() {
  const r = await api.list_passwords();
  STATE.items = r.items;
  renderList();
  $('status-count').textContent = `${r.total} 条 · 平均强度 ${avg()}`;
  $('cnt-entries').textContent = r.total || '';
  refreshHealthBadge();
}
// 侧栏「安全总览」徽标：待处理数（弱密码 + 超龄）；为 0 时不显示
async function refreshHealthBadge() {
  try {
    const r = await api.health_scan();
    const n = (r.weak_count || 0) + (r.stale ? r.stale.length : 0);
    $('cnt-health').textContent = n || '';
  } catch (e) { /* 未登录/锁定：不显示徽标 */ }
}
function avg() {
  if (!STATE.items.length) return 0;
  return Math.round(STATE.items.reduce((s, e) => s + e.strength, 0) / STATE.items.length);
}
function pillCls(s) { return s >= 80 ? 'g' : s >= 50 ? 'o' : 'r'; }
function pillLabel(s) { return (s >= 80 ? '强 ' : s >= 50 ? '中 ' : '弱 ') + s; }

function renderList() {
  const box = $('entry-list');
  // 重绘会换掉全部行节点：键盘焦点原本在列表里的话，落回选中的那一行
  const hadFocus = box.contains(document.activeElement);
  box.innerHTML = '';
  const needle = STATE.filter.toLowerCase();
  for (const e of STATE.items) {
    const hay = `${e.website} ${e.username} ${e.notes} ${e.category}`.toLowerCase();
    if (needle && !hay.includes(needle)) continue;
    const row = document.createElement('div');
    const selected = e.id === STATE.currentId;
    row.className = 'entry-row' + (selected ? ' sel' : '');
    row.tabIndex = 0;
    row.setAttribute('role', 'option');
    row.setAttribute('aria-selected', selected ? 'true' : 'false');
    row.innerHTML = `
      <div class="avatar">${esc((e.website || '？')[0].toUpperCase())}</div>
      <div class="entry-main"><div class="entry-name">${esc(e.website)}</div>
      <div class="entry-user">${esc(e.username)}</div></div>
      <div class="entry-meta">
        ${e.category ? `<span class="entry-cat">${esc(e.category)}</span>` : ''}
        ${e.has_totp ? '<span class="badge" title="已绑定两步验证">2FA</span>' : ''}
        <span class="pill ${pillCls(e.strength)}">${pillLabel(e.strength)}</span>
      </div>`;
    row.onclick = () => selectEntry(e.id);
    box.appendChild(row);
  }
  if (!box.children.length) {
    // 空库与「搜不到」是两种状态，文案不能混用
    box.innerHTML = STATE.items.length
      ? '<div class="empty-hint">没有匹配的条目</div>'
      : '<div class="empty-hint">密码库还是空的<br>点右上角「＋ 新增」添加第一条</div>';
  }
  if (hadFocus) {
    const back = box.querySelector('.entry-row.sel') || box.querySelector('.entry-row');
    if (back) back.focus();
  }
}
// 键盘在列表里上下移动：移动即选中（与鼠标点击一致）；Enter / 空格选中当前行
$('entry-list').addEventListener('keydown', e => {
  const rows = [...$('entry-list').querySelectorAll('.entry-row')];
  const i = rows.indexOf(document.activeElement);
  if (i < 0) return;
  const target = e.key === 'ArrowDown' ? rows[i + 1] : e.key === 'ArrowUp' ? rows[i - 1]
    : e.key === 'Home' ? rows[0] : e.key === 'End' ? rows[rows.length - 1] : null;
  if (target) { e.preventDefault(); target.focus(); target.click(); }
  else if (e.key === 'Enter' || e.key === ' ') { e.preventDefault(); rows[i].click(); }
});

function esc(s) {
  return String(s ?? '').replace(/[&<>"]/g,
    c => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;' }[c]));
}

$('search').addEventListener('input', e => {
  STATE.filter = e.target.value;
  renderList();
});

/* ═══ 详情面板 ═══ */
// 选中序号：快速连点时只认最后一次（迟到的 get_entry 响应不得覆盖当前选择）
async function selectEntry(id) {
  STATE.showPw = false;      // 换条目即恢复打码
  STATE.currentId = id;
  const seq = ++STATE.selectSeq;
  renderList();
  try {
    const e = await api.get_entry(id);
    if (seq !== STATE.selectSeq) return;
    STATE.current = e;
    renderDetail();
  } catch (err) { /* 锁定/注销后的迟到响应：会话已变，丢弃 */ }
}

// 显示/隐藏密码只重绘当前详情，不重新拉条目——
// 此前 toggle 后调 selectEntry 重新 get_entry，新对象没有显示状态，按钮形同失效
function togglePassword() {
  STATE.showPw = !STATE.showPw;
  renderDetail();
}

function renderDetail() {
  const e = STATE.current;
  if (!e) return;
  const d = $('detail');
  const shown = STATE.showPw;
  d.innerHTML = `
    <div class="d-title">${esc(e.website)}</div>
    <div class="d-sub">${esc(e.category || '未分类')} · 强度 ${pillLabel(e.strength)}</div>
    ${field('用户名', e.username, 'username')}
    ${field(shown ? '密码（可见）' : '密码',
            shown ? e.password : '•'.repeat(Math.min(e.password.length, 14)),
            'password', true, shown)}
    ${e.url ? field('网址', e.url, 'url') : ''}
    ${e.has_totp ? totpBox() : ''}
    ${e.notes ? `<div class="d-label">备注</div><div class="d-value">${esc(e.notes)}</div>` : ''}
    <div class="d-btns">
      <button class="btn" id="d-edit">编辑</button>
      <button class="btn danger" id="d-delete">删除</button>
    </div>`;
  d.querySelectorAll('[data-copy]').forEach(b => {
    b.onclick = async () => {
      try {
        const r = await api.copy_field(e.id, b.dataset.copy);
        toast(r.message);
      } catch (err) { toast(err.message); }
    };
  });
  d.querySelector('[data-toggle]').onclick = togglePassword;
  $('d-edit').onclick = () => editEntry(e.id);
  $('d-delete').onclick = () => deleteEntry(e.id);
  if (e.has_totp) {
    // 验证码本身是个按钮：点一下复制（30 秒内有效，不走密码的自动清空）
    $('totp-code').onclick = async () => {
      try {
        const r = await api.copy_field(e.id, 'totp_code');
        toast(r.message);
      } catch (err) { toast(err.message); }
    };
    startTotpPoll(e.id);
  } else {
    clearInterval(STATE.totpTimer);   // 无 TOTP 的条目不轮询（此前每秒一次空请求）
  }
}

function field(label, value, fname, isPw = false, revealed = false) {
  return `
    <div class="d-label">${label}</div>
    <div class="d-field"><span class="d-value${isPw ? ' mono' : ''}">${esc(value)}</span>
      ${isPw ? `<button class="d-copy" data-toggle>${revealed ? '隐藏' : '显示'}</button>` : ''}
      <button class="d-copy" data-copy="${fname}">复制</button>
    </div>`;
}
function totpBox() {
  return `
    <div class="d-totp" id="totp-box">
      <div class="meta">两步验证码<span id="totp-secs"></span></div>
      <button class="code" id="totp-code" type="button" title="点击复制验证码"
              aria-label="复制两步验证码">······</button>
      <div class="bar"><i id="totp-bar"></i></div>
    </div>`;
}
function startTotpPoll(id) {
  clearInterval(STATE.totpTimer);
  STATE.totpTimer = setInterval(async () => {
    if (STATE.currentId !== id) return clearInterval(STATE.totpTimer);
    let r;
    try {
      r = await api.totp_code(id);
    } catch (e) {
      // 锁定 / 注销 / 后端断开：停轮询（此前每秒一次 401，控制台刷屏）
      return clearInterval(STATE.totpTimer);
    }
    const el = $('totp-code');
    if (r && r.code && el) {
      el.textContent = r.code;
      const secs = $('totp-secs'), bar = $('totp-bar');
      if (secs) secs.textContent = `${r.remaining}s`;
      if (bar) bar.style.width = `${Math.max(0, r.remaining / 30 * 100)}%`;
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
    `<div class="fix-row" data-locate="${s.id}"><span class="pill r">立即</span>
     更换 ${esc(s.website)} 密码（超龄）<span class="fix-go">→</span></div>`);
  for (const w of r.weak) rows.push(
    `<div class="fix-row" data-locate="${w.id}"><span class="pill o">建议</span>
     加强 ${esc(w.website)} 密码（弱 ${w.score}）<span class="fix-go">→</span></div>`);
  $('dash').innerHTML = `
    <div class="hero"><div class="big" style="color:${tone}">${r.health_score}</div>
      <div class="desc"><b>${r.health_score >= 80 ? '良好' : r.health_score >= 60 ? '一般，建议处理' : '需要立即处理'}</b>
      <span>与 CLI / 健康报告同口径实时计算</span></div></div>
    <div class="cards">
      <div class="card"><div class="n" style="color:${r.weak_count ? 'var(--danger)' : 'var(--success)'}">${r.weak_count}</div><div class="l">弱密码</div></div>
      <div class="card"><div class="n" style="color:${r.stale.length ? 'var(--warn)' : 'var(--success)'}">${r.stale.length}</div><div class="l">超龄未更换</div></div>
      <div class="card"><div class="n" style="color:var(--info)">${r.totp_count} / ${r.total}</div><div class="l">已启用 2FA</div></div>
    </div>
    <div class="fix-list"><div class="fix-head">需要处理（点击定位）</div>
    ${rows.join('') || '<div class="fix-row">✓ 没有需要处理的项目</div>'}</div>`;
  // 事件绑定走 addEventListener 语义（CSP 禁内联事件处理器）
  $('dash').querySelectorAll('[data-locate]').forEach(
    el => { el.onclick = () => locate(Number(el.dataset.locate)); });
}
async function renderStats() {
  const s = await api.vault_stats();
  const scoreColor = (s.avg_score ?? 0) >= 3 ? 'var(--success)'
                   : (s.avg_score ?? 0) >= 2 ? 'var(--warn)' : 'var(--danger)';
  const cards = [
    ['总条数', s.total, 'var(--text-pri)'],
    ['平均强度分', s.avg_score ?? '—', scoreColor],
    ['强密码', s.strong_count, 'var(--success)'],
    ['弱密码', s.weak_count, 'var(--danger)'],
    ['超龄（>90天）', s.stale_count, 'var(--warn)'],
    ['近7天更新', s.recent_count, 'var(--info)'],
  ];
  $('stats-cards').innerHTML = cards.map(([label, value, color]) => `
    <div class="card"><div class="n" style="color:${color}">${value}</div>
    <div class="l">${label}</div></div>`).join('');
  $('stats-note').textContent =
    '口径说明：超龄与近 7 天基于 updated_at/created_at；平均强度分 0-4（与强度评估一致）';
}

/* ═══ CSV 明文导出（三段式强警告，对齐桌面版） ═══ */
let csvStage = 1;

function openCsvExport() {
  csvStage = 1;
  $('csv-modal').classList.remove('hidden');
  renderCsvStage();
}

function closeCsvExport() {
  $('csv-modal').classList.add('hidden');
}

function renderCsvStage() {
  const body = $('csv-stage');
  if (csvStage === 1) {
    body.innerHTML = `
      <div class="csv-warn"><b>⚠️ 这将导出完全明文的密码</b><br><br>
      • 任何能读取该文件的程序/人都能拿到你的<b>全部密码</b><br>
      • 文件内容不受本应用加密保护，也无法撤回<br>
      • Excel 打开时需警惕公式注入（本应用已做防护转义）</div>
      <div class="csv-row"><button class="btn" data-csv="cancel">取消</button>
      <button class="btn primary" data-csv="next">我了解了，继续</button></div>`;
  } else if (csvStage === 2) {
    body.innerHTML = `
      <div class="csv-warn">请确认你了解以下风险</div>
      <label class="csv-ack"><input type="checkbox" id="csv-ack">
      我了解导出的 CSV 文件包含全部密码明文，并自行承担保管责任</label>
      <div class="csv-row"><button class="btn" data-csv="back">上一步</button>
      <button class="btn primary" id="csv-continue" disabled data-csv="next">继续</button></div>`;
    $('csv-ack').onchange = e => { $('csv-continue').disabled = !e.target.checked; };
  } else {
    body.innerHTML = `
      <div class="csv-warn">最后一步：输入确认词</div>
      <label class="csv-ack">输入 EXPORT（区分大小写）以解锁导出：</label>
      <input id="csv-confirm" class="in" placeholder="EXPORT" autocomplete="off">
      <div class="login-msg" id="csv-hint"></div>
      <div class="csv-row"><button class="btn" data-csv="back">上一步</button>
      <button class="btn danger" data-csv="export">确认导出</button></div>`;
    setTimeout(() => $('csv-confirm').focus(), 0);
  }
  // 绑定走 onclick 属性赋值（CSP 禁内联事件处理器）
  body.querySelectorAll('[data-csv]').forEach(b => { b.onclick = () => csvAction(b.dataset.csv); });
}

function csvAction(action) {
  if (action === 'cancel') return closeCsvExport();
  if (action === 'back') csvStage -= 1;
  else if (action === 'next') csvStage += 1;
  else return doCsvExport();
  renderCsvStage();
}

async function doCsvExport() {
  const word = $('csv-confirm').value;
  let r;
  try {
    r = await api.export_csv(word);
  } catch (err) {
    $('csv-hint').textContent = err.message;
    return;
  }
  if (!r.ok) {
    $('csv-hint').textContent = r.message || '导出失败';
    return;
  }
  closeCsvExport();
  // BOM 前缀：Excel 直接打开不乱码（build_csv 只出正文）
  const blob = new Blob(['\ufeff' + r.csv], { type: 'text/csv;charset=utf-8' });
  const url = URL.createObjectURL(blob);
  const a = document.createElement('a');
  a.href = url;
  a.download = r.filename;
  a.click();
  URL.revokeObjectURL(url);
  toast(`已导出 ${r.count} 条明文 CSV——请妥善保管或及时删除`);
  refreshExportBanner();
}

/* ═══ 明文导出持久警示条（当日常驻，可收起） ═══ */
let exportBannerDismissed = false;

async function refreshExportBanner() {
  try {
    const r = await api.export_state();
    const recent = r.recent;
    if (recent && !exportBannerDismissed) {
      $('export-banner-text').textContent =
        `⚠️ ${recent.at} 已导出 ${recent.count} 条明文密码 CSV——` +
        '文件未加密，请及时删除或移入加密存储';
      $('export-banner').classList.remove('hidden');
    } else {
      $('export-banner').classList.add('hidden');
    }
  } catch (e) { /* 未登录等场景静默 */ }
}

$('export-banner-close').onclick = () => {
  exportBannerDismissed = true;
  $('export-banner').classList.add('hidden');
};

/* ═══ 锁屏遮罩 ═══ */
async function lockNow(reason = 'manual') {
  try {
    const r = await api.lock(reason);
    if (r.ok) showLockOverlay(r.user);
  } catch (err) { /* 未登录 / 已锁定：无事可做 */ }
}
window.lockNow = lockNow;

function showLockOverlay(user) {
  // 锁定即收口明文：遮罩只是视觉层，DOM 里不该留着可见密码 / 表单里的密码
  clearInterval(STATE.totpTimer);
  if (STATE.showPw) { STATE.showPw = false; renderDetail(); }
  closeForm();
  closeCsvExport();
  $('quick').classList.add('hidden');
  $('lock-user').textContent = user ? `当前用户：${user}` : '';
  $('lock-pass').value = '';
  $('lock-hint').textContent = '';
  $('lock-overlay').classList.remove('hidden');
  $('lock-pass').focus();
}

function hideLockOverlay() {
  $('lock-overlay').classList.add('hidden');
}

async function tryUnlock() {
  const pwd = $('lock-pass').value;
  if (!pwd) return;
  let r;
  try {
    r = await api.unlock_attempt(pwd);
  } catch (err) {
    $('lock-hint').textContent = err.message;
    return;
  } finally {
    $('lock-pass').value = '';   // 无论成败，输入的主密码立即从表单清掉
  }
  if (r.ok) {
    hideLockOverlay();
    if (STATE.current && STATE.current.has_totp) startTotpPoll(STATE.currentId);
    toast('已解锁');
    return;
  }
  $('lock-hint').textContent = r.message || '解锁失败';
  $('lock-pass').focus();
  if (r.locked_out) showLogin('连续失败达上限，已强制注销——请重新登录');
}

$('lock-unlock-btn').onclick = tryUnlock;
$('lock-btn').onclick = () => lockNow();
$('csv-export-btn').onclick = () => openCsvExport();
$('lock-pass').addEventListener('keydown', e => { if (e.key === 'Enter') tryUnlock(); });

/* ═══ 空闲自动锁定 ═══
 * 对齐桌面版的默认值：10 分钟没有任何操作就锁屏。
 * 按键、点击、滚动、触摸、指针移动都算操作。每 15 秒检查一次，
 * 所以实际锁定发生在超时后的 0~15 秒之间。 */
const IDLE_LOCK_MS = 10 * 60 * 1000;
let lastActivityAt = Date.now();
for (const type of ['keydown', 'mousedown', 'wheel', 'touchstart', 'pointermove']) {
  document.addEventListener(type, () => { lastActivityAt = Date.now(); },
                            { capture: true, passive: true });
}
function checkIdle() {
  if ($('view-main').classList.contains('hidden')) return;                 // 没登录：没什么可锁
  if (!$('lock-overlay').classList.contains('hidden')) return;             // 已经锁了
  if (Date.now() - lastActivityAt >= IDLE_LOCK_MS) lockNow('idle');
}
setInterval(checkIdle, 15000);

function locate(id) {
  switchPage('entries');
  selectEntry(id);
}

/* ═══ 日志 ═══ */
// 事件色调：后端 seclog_tail 给出与桌面版同词表的中文标签（label）
const LOG_TONE = {
  login_success: 'g', login_failure: 'r', csv_plaintext_export: 'r',
  export_denied: 'o', delete_entry: 'r', lock_overlay: 'i', auto_lock: 'i', logout: 'm',
};
async function renderLogs() {
  let r;
  try {
    r = await api.seclog_tail(80);
  } catch (e) {
    $('logs').innerHTML = '<div class="empty-hint">日志暂不可用</div>';
    return;
  }
  $('logs').innerHTML = r.items.map(i => `
    <div class="log-row"><span class="t">${esc(i.time)}</span>
      <span class="ev ${LOG_TONE[i.event] || 'm'}">${esc(i.label || i.event)}</span>
      <span class="dt">${esc(i.detail || '')}</span></div>`
  ).join('') || '<div class="empty-hint">暂无日志</div>';
}


/* ═══ 全局快捷键：Ctrl+K 快速搜索 / Ctrl+L 锁屏 / Esc 关闭弹窗 ═══ */
const quick = $('quick');
document.addEventListener('keydown', e => {
  if ((e.ctrlKey || e.metaKey) && e.key.toLowerCase() === 'k') {
    e.preventDefault();
    if ($('view-main').classList.contains('hidden')) return;
    quick.classList.remove('hidden');
    $('quick-input').value = '';
    quickFilter('');
    $('quick-input').focus();
  } else if ((e.ctrlKey || e.metaKey) && e.key.toLowerCase() === 'l') {
    if ($('view-main').classList.contains('hidden')) return;   // 没登录：留给浏览器
    e.preventDefault();
    if (!$('lock-overlay').classList.contains('hidden')) return;
    lockNow('manual');
  } else if (e.key === 'Escape') {
    // 锁屏遮罩不响应 Esc（真锁定：只能凭主密码解锁）
    if (!$('lock-overlay').classList.contains('hidden')) return;
    if (!quick.classList.contains('hidden')) quick.classList.add('hidden');
    else if (!$('form-modal').classList.contains('hidden')) closeForm();
    else if (!$('csv-modal').classList.contains('hidden')) closeCsvExport();
  }
});
// 点弹窗的遮罩空白处关闭（按下与松开都在卡片外才算；从卡片内拖出去松开不算）
for (const [id, close] of [['form-modal', closeForm], ['csv-modal', closeCsvExport],
                           ['quick', () => quick.classList.add('hidden')]]) {
  const backdrop = $(id);
  backdrop.addEventListener('mousedown', e => { if (e.target === backdrop) backdrop._outside = true; });
  backdrop.addEventListener('mouseup', e => {
    if (backdrop._outside && e.target === backdrop) close();
    backdrop._outside = false;
  });
}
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

/* ═══ 新增/编辑/删除——真实表单 ═══ */
// 生成的密码长度范围（下限与桌面版生成器一致）
const GEN_MIN = 8, GEN_MAX = 64;
const FORM = {
  mode: null,   // 'add' | 'edit'
  id: null,
};

function openForm(mode, entry) {
  FORM.mode = mode;
  FORM.id = entry ? entry.id : null;
  $('form-title').textContent = mode === 'add' ? '新增密码' : '编辑密码';
  $('f-website').value = entry ? entry.website : '';
  $('f-username').value = entry ? entry.username : '';
  $('f-password').value = entry ? entry.password : '';
  $('f-password').type = 'password';
  $('f-url').value = entry ? (entry.url || '') : '';
  $('f-category').value = entry ? (entry.category || '') : '';
  $('f-notes').value = entry ? (entry.notes || '') : '';
  $('f-strength').textContent = '';
  $('f-strength').className = 'strength-line';
  $('form-err').textContent = '';
  $('form-modal').classList.remove('hidden');
  $('f-website').focus();
}

function closeForm() {
  $('form-modal').classList.add('hidden');
  $('f-password').value = '';   // 关闭即清：明文密码不在隐藏的表单里驻留
}

// 生成与强度评估都走后端（与桌面版、与列表里的强度分数是同一套实现）。
// 此前前端自带一份：公式各算各的——像 abc12345 这样的顺序密码，表单里显示「中 66」，
// 存进去之后列表里却是「极弱」
$('f-gen').onclick = async () => {
  const len = Math.min(GEN_MAX, Math.max(GEN_MIN, Number($('f-gen-len').value) || 16));
  $('f-gen-len').value = len;
  $('f-gen').disabled = true;
  try {
    const r = await api.generate_password(len);
    if (!r.ok) { $('form-err').textContent = r.message || '生成失败'; return; }
    $('f-password').value = r.password;
    $('f-password').type = 'text';
    await updateStrength();
  } catch (err) {
    $('form-err').textContent = err.message;
  } finally {
    $('f-gen').disabled = false;
  }
};
let strengthSeq = 0, strengthTimer = null;
$('f-password').addEventListener('input', () => {
  clearTimeout(strengthTimer);       // 停下来再问，不是每敲一个字符发一次请求
  strengthTimer = setTimeout(updateStrength, 150);
});
async function updateStrength() {
  const pw = $('f-password').value, seq = ++strengthSeq;
  const el = $('f-strength');
  if (!pw) { el.textContent = ''; el.className = 'strength-line'; return; }
  let s;
  try { s = await api.evaluate_strength(pw); }
  catch (err) { return; }             // 未登录 / 已锁定：不显示
  if (seq !== strengthSeq) return;    // 迟到的结果不得覆盖更新的输入
  if (!s.ok) return;
  // 措辞与列表里的强度标签一致（强 / 中 / 弱 + 分数）；后端给的改进建议缀在后面
  const hint = s.suggestions.length ? ` · ${s.suggestions[0]}` : '';
  el.textContent = `强度：${pillLabel(s.score)}${hint}`;
  el.className = 'strength-line ' + (s.score >= 80 ? 'g' : s.score >= 50 ? 'o' : 'r');
}
$('form-cancel').onclick = closeForm;

$('form-save').onclick = async () => {
  const website = $('f-website').value.trim();
  const username = $('f-username').value.trim();
  const password = $('f-password').value;
  if (!website) { $('form-err').textContent = '网站/应用必填'; return; }
  if (!username) { $('form-err').textContent = '用户名必填'; return; }
  if (!password) { $('form-err').textContent = '密码必填'; return; }
  const payload = {
    website,
    username,
    password,
    url: $('f-url').value.trim(),
    category: $('f-category').value.trim(),
    notes: $('f-notes').value.trim(),
  };
  try {
    const r = FORM.mode === 'add'
      ? await api.add_entry(payload)
      : await api.update_entry({ entry_id: FORM.id, ...payload });
    if (!r.ok) { $('form-err').textContent = r.message || '保存失败'; return; }
    closeForm();
    toast(r.message);
    await loadEntries();
    if (FORM.mode === 'edit' && FORM.id) selectEntry(FORM.id);
  } catch (err) {
    $('form-err').textContent = err.message;
  }
};

/* api.add_entry / update_entry / delete_entry 已在传输层定义——这里只挂 UI 入口 */
$('add-btn').onclick = () => openForm('add');

async function editEntry(id) {
  const e = await api.get_entry(id);
  openForm('edit', { id: e.id, website: e.website, username: e.username,
                     password: e.password, url: e.url,
                     category: e.category, notes: e.notes });
}

async function deleteEntry(id) {
  if (!confirm('确定删除这条密码？删除后不可恢复。')) return;
  let r;
  try {
    r = await api.delete_entry({ entry_id: id });
  } catch (err) { toast(err.message); return; }
  toast(r.message);
  STATE.current = null;       // 明文密码随条目一起离开内存
  STATE.showPw = false;
  STATE.currentId = null;
  $('detail').innerHTML = '<div class="empty-hint">← 从列表选择一条密码</div>';
  await loadEntries();
}

/* ================= 通讯录工坊 · 前端逻辑 ================= */
const API = location.origin.startsWith('http') ? location.origin : 'http://127.0.0.1:8731';

const state = {
  countries: [],
  continents: [],
  continentMeta: [],
  activeContinent: '',      // '' = 全部
  selectedRegions: new Set(['CN']),
  hot: [],                  // 热门国家 region 列表
  contacts: [],
  batchId: null,
  device: null,
  devices: [],
  udid: null,
  agent: null,
};

/* ---------------- 基础设施 ---------------- */
const $ = (s, r = document) => r.querySelector(s);
const $$ = (s, r = document) => Array.from(r.querySelectorAll(s));

async function api(path, opts = {}) {
  const res = await fetch(API + path, {
    headers: { 'Content-Type': 'application/json' },
    ...opts,
  });
  let data = null;
  try { data = await res.json(); } catch (e) { data = null; }
  if (!res.ok) {
    const msg = (data && (data.detail || data.error)) || `HTTP ${res.status}`;
    throw new Error(typeof msg === 'string' ? msg : JSON.stringify(msg));
  }
  return data;
}

function toast(msg, type = '') {
  const el = document.createElement('div');
  el.className = 'toast ' + type;
  el.textContent = msg;
  $('#toastWrap').appendChild(el);
  setTimeout(() => {
    el.style.opacity = '0';
    el.style.transition = 'opacity .3s';
    setTimeout(() => el.remove(), 320);
  }, 3200);
}

function logLine(level, msg) {
  const body = $('#logBody');
  const div = document.createElement('div');
  div.className = 'log-line ' + level;
  const t = new Date().toLocaleTimeString('zh-CN', { hour12: false });
  div.innerHTML = `<span class="t">${t}</span><span class="m">${escapeHtml(msg)}</span>`;
  body.appendChild(div);
  body.scrollTop = body.scrollHeight;
  while (body.children.length > 800) body.removeChild(body.firstChild);
}

function escapeHtml(s) {
  return String(s).replace(/[&<>"']/g, c => ({
    '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;',
  }[c]));
}

/* ---------------- 国旗徽章 ----------------
   不用 emoji 国旗：Windows Server 2016 / 部分 Win10 的
   Segoe UI Emoji 不支持区域指示符合成，会显示成 "CN" 字母方块。
   改按 region 代码生成确定性配色的文字徽章，跨机器一致。 */

// 一组饱和度适中的底色，按 region 哈希取
const FLAG_COLORS = [
  '#3b6ea5', '#a5473b', '#3b8c6e', '#8c6d3b', '#6b4b8c',
  '#2f7d8c', '#a5563b', '#4b6b8c', '#7d8c3b', '#8c3b6b',
  '#3b5a8c', '#6e8c3b', '#8c4b2f', '#4b8c7d', '#7a3b8c',
];

function flagBadge(region, name) {
  const code = (region || '').toUpperCase();
  let h = 0;
  for (let i = 0; i < code.length; i++) h = (h * 31 + code.charCodeAt(i)) | 0;
  const bg = FLAG_COLORS[Math.abs(h) % FLAG_COLORS.length];
  const title = name ? ` title="${escapeHtml(name)}"` : '';
  return `<span class="flag" style="--fbg:${bg}"${title}>${escapeHtml(code)}</span>`;
}

/* ---------------- 导航 ---------------- */
const TITLES = {
  generate: '生成通讯录',
  import: '导入设备',
  device: '设备管理',
  backup: '备份还原',
};

$$('.nav-item').forEach(btn => {
  btn.addEventListener('click', () => {
    $$('.nav-item').forEach(b => b.classList.remove('active'));
    btn.classList.add('active');
    const view = btn.dataset.view;
    $$('.view').forEach(v => v.classList.remove('active'));
    $('#view-' + view).classList.add('active');
    $('#pageTitle').textContent = TITLES[view] || '';
    if (view === 'device') { refreshDevice(); loadAgentQR(); }
    if (view === 'backup') loadBackups();
  });
});

/* ---------------- 国家地区（七大洲分组） ---------------- */
const QUICK = ['CN', 'HK', 'TW', 'US', 'GB', 'JP', 'KR', 'RU', 'IN', 'BR',
               'VN', 'TH', 'ID', 'NG', 'TR', 'DE'];

async function loadCountries() {
  try {
    const d = await api('/api/countries');
    state.countries = d.countries || [];
    state.continents = d.continents || [];
    state.continentMeta = d.continent_meta || [];
    const total = d.count || state.countries.length;
    const cc = d.continent_count || state.continents.length;
    $('#regionCount').textContent = `(${total} 个国家/地区 · ${cc} 个大洲)`;
    renderQuick();
    renderContinentTabs();
    renderRegions();
    renderRegionFilter();
    logLine('info', `加载 ${total} 个国家/地区，分 ${cc} 个大洲`);

    // 顺带取热门列表
    try {
      const h = await api('/api/hot');
      state.hot = h.regions || [];
      const el = $('#hotHint');
      if (el) el.textContent = `${h.count} 个国家/地区`;
      const btn = $('#btnHot');
      if (btn) {
        btn.querySelector('.bh-text').textContent =
          `一键生成热门 ${h.count} 国`;
      }
    } catch (e) {
      logLine('warn', '热门列表加载失败: ' + e.message);
    }
  } catch (e) {
    toast('加载国家列表失败: ' + e.message, 'err');
  }
}

/* ---------------- 一键生成热门 ---------------- */
async function generateHot() {
  if (!state.hot.length) {
    toast('热门列表未加载', 'err');
    return;
  }
  const btn = $('#btnHot');
  const total = Math.max(1, parseInt($('#count').value) || 100);

  btn.disabled = true;
  const oldText = btn.querySelector('.bh-text').textContent;
  btn.querySelector('.bh-text').textContent = '生成中…';

  try {
    // 数量均分：总数 / 国家数，余数自动补给前几个国家
    const per = Math.floor(total / state.hot.length);
    const rem = total % state.hot.length;

    const payload = {
      regions: state.hot,
      count: per > 0 ? per : 1,
      // per_region 模式下每个国家各生成 count 条，正好符合「均分」
      count_mode: 'per_region',
      number_type: 'mobile',
      carrier_prefix: '',
      with_email: $('#withEmail').checked,
      with_company: $('#withCompany').checked,
      with_note: $('#withNote').checked,
      seed: null,
      unique: true,
    };

    // 余数：随机挑 rem 个国家多生成 1 条（通过二次追加批次实现不现实，
    // 这里改为总数模式让后端均分，余数由后端处理）
    payload.count_mode = 'total';
    payload.count = total;

    const d = await api('/api/generate', {
      method: 'POST',
      body: JSON.stringify(payload),
    });
    state.contacts = d.contacts;
    state.batchId = d.batch_id;
    renderTable();
    $('#countPill').textContent = `${d.count} 条`;

    // 统计每国实际条数，反馈给用户
    const dist = {};
    d.contacts.forEach(c => { dist[c.region] = (dist[c.region] || 0) + 1; });
    const parts = Object.entries(dist)
      .map(([r, n]) => `${r}×${n}`)
      .slice(0, 8).join(' ');
    const more = Object.keys(dist).length > 8 ? ' …' : '';

    toast(`热门 ${Object.keys(dist).length} 国共 ${d.count} 条`, 'ok');
    logLine('success', `热门一键生成 ${d.count} 条：${parts}${more}`);
  } catch (e) {
    toast('生成失败: ' + e.message, 'err');
    logLine('error', '热门生成失败: ' + e.message);
  } finally {
    btn.disabled = false;
    btn.querySelector('.bh-text').textContent = oldText;
  }
}

$('#btnHot').addEventListener('click', generateHot);

function renderQuick() {
  const wrap = $('#quickRegions');
  wrap.innerHTML = '';
  QUICK.forEach(code => {
    const c = state.countries.find(x => x.region === code);
    if (!c) return;
    const b = document.createElement('button');
    b.className = 'chip' + (state.selectedRegions.has(code) ? ' on' : '');
    b.innerHTML = flagBadge(c.region, c.name) + escapeHtml(c.name);
    b.onclick = () => toggleRegion(code);
    wrap.appendChild(b);
  });
}

function renderContinentTabs() {
  const wrap = $('#continentTabs');
  wrap.innerHTML = '';

  const mk = (key, label, count) => {
    const b = document.createElement('button');
    b.className = 'ctab' + (state.activeContinent === key ? ' on' : '');
    b.textContent = count != null ? `${label} ${count}` : label;
    b.onclick = () => {
      state.activeContinent = key;
      renderContinentTabs();
      renderRegions($('#regionSearch').value);
    };
    wrap.appendChild(b);
  };

  const total = state.countries.length;
  mk('', '全部', total);
  state.continents.forEach(g => {
    // 不用 🌏 这类 emoji：旧版 Windows 字体渲染不稳定，改为纯文字
    mk(g.continent, g.name, g.count);
  });
}

function visibleCountries(filter = '') {
  const f = filter.trim().toLowerCase();
  return state.countries.filter(c => {
    if (state.activeContinent && c.continent !== state.activeContinent) return false;
    if (!f) return true;
    return c.name.toLowerCase().includes(f)
        || c.region.toLowerCase().includes(f)
        || c.code.includes(f)
        || (c.continent_name || '').toLowerCase().includes(f);
  });
}

function renderRegions(filter = '') {
  const wrap = $('#regionList');
  wrap.innerHTML = '';
  const list = visibleCountries(filter);

  if (!list.length) {
    wrap.innerHTML = '<div class="empty" style="grid-column:1/-1">没有匹配的地区</div>';
    return;
  }

  // 按大洲分组显示（"全部"视图下）
  const groups = {};
  list.forEach(c => {
    const k = c.continent || '';
    (groups[k] = groups[k] || []).push(c);
  });

  const order = state.continentMeta.map(m => m.key).filter(k => groups[k]);
  const frag = document.createDocumentFragment();

  order.forEach(k => {
    const meta = state.continentMeta.find(m => m.key === k);
    if (state.activeContinent === '' && order.length > 1) {
      const h = document.createElement('div');
      h.className = 'region-group-title';
      h.innerHTML = `<span>${meta.name}</span><em>${groups[k].length}</em>`;
      frag.appendChild(h);
    }
    groups[k].forEach(c => {
      const el = document.createElement('div');
      const on = state.selectedRegions.has(c.region);
      el.className = 'region-item' + (on ? ' on' : '');
      el.dataset.region = c.region;
      // 双语：中文/代码，完整英文名放 title
      el.innerHTML = `<span class="rf">${flagBadge(c.region, c.name)}</span>`
        + `<span class="rn" title="${escapeHtml(c.name_en || '')}">`
        + `${escapeHtml(c.name)}<em>/${c.region}</em></span>`
        + `<span class="cc">${c.code}</span>`;
      el.onclick = () => toggleRegion(c.region);
      frag.appendChild(el);
    });
  });
  wrap.appendChild(frag);
}

function renderRegionFilter() {
  const sel = $('#previewRegion');
  sel.innerHTML = '<option value="">全部地区</option>';
  // 按大洲分组做 optgroup。
  // <option> 不支持内嵌 HTML，所以这里用 「代码 + 名称」纯文本。
  state.continents.forEach(g => {
    const og = document.createElement('optgroup');
    og.label = g.name;
    g.countries.forEach(c => {
      const o = document.createElement('option');
      o.value = c.region;
      o.textContent = `${c.region}  ${c.name}  ${c.code}`;
      og.appendChild(o);
    });
    sel.appendChild(og);
  });
}

function toggleRegion(code) {
  if (state.selectedRegions.has(code)) state.selectedRegions.delete(code);
  else state.selectedRegions.add(code);
  renderQuick();
  // 就地更新，避免整表重绘导致滚动位置丢失
  document.querySelectorAll('#regionList .region-item').forEach(it => {
    if (it.dataset.region === code) {
      it.classList.toggle('on', state.selectedRegions.has(code));
    }
  });
  updateSelectedCount();
}

function updateSelectedCount() {
  const n = state.selectedRegions.size;
  const el = $('#selectedCount');
  if (el) el.textContent = n ? `已选 ${n}` : '';
}

$('#regionSearch').addEventListener('input', e => renderRegions(e.target.value));

/* ---------------- 分段控件 ---------------- */
function bindSegmented(id, onChange) {
  const wrap = $('#' + id);
  wrap.addEventListener('click', e => {
    const b = e.target.closest('.seg');
    if (!b) return;
    $$('.seg', wrap).forEach(x => x.classList.remove('active'));
    b.classList.add('active');
    onChange(b.dataset.val);
  });
}
let countMode = 'total';
let numberType = 'mobile';
let importMode = 'append';
bindSegmented('countMode', v => countMode = v);
bindSegmented('numberType', v => numberType = v);
bindSegmented('importMode', v => {
  importMode = v;
  $('#replaceWarn').style.display = v === 'replace' ? 'block' : 'none';
});

/* ---------------- 生成 ---------------- */
async function doGenerate() {
  if (state.selectedRegions.size === 0) {
    toast('请至少选择一个国家/地区', 'err');
    return;
  }
  const btn = $('#btnGenerate');
  btn.disabled = true;
  btn.textContent = '生成中…';
  try {
    const payload = {
      regions: Array.from(state.selectedRegions),
      count: parseInt($('#count').value) || 100,
      count_mode: countMode,
      number_type: numberType,
      carrier_prefix: $('#prefix').value.trim(),
      with_email: $('#withEmail').checked,
      with_company: $('#withCompany').checked,
      with_note: $('#withNote').checked,
      seed: $('#seed').value.trim() ? parseInt($('#seed').value) : null,
      unique: true,
    };
    const d = await api('/api/generate', { method: 'POST', body: JSON.stringify(payload) });
    state.contacts = d.contacts;
    state.batchId = d.batch_id;
    renderTable();
    $('#countPill').textContent = `${d.count} 条`;
    toast(`已生成 ${d.count} 条联系人`, 'ok');
    logLine('success', `生成 ${d.count} 条，批次 ${d.batch_id}`);
  } catch (e) {
    toast('生成失败: ' + e.message, 'err');
    logLine('error', '生成失败: ' + e.message);
  } finally {
    btn.disabled = false;
    btn.textContent = '生成';
  }
}

$('#btnGenerate').addEventListener('click', doGenerate);

/* ---------------- 表格 ---------------- */
function renderTable() {
  const tb = $('#contactTable tbody');
  const kw = $('#previewSearch').value.trim().toLowerCase();
  const reg = $('#previewRegion').value;
  tb.innerHTML = '';
  const rows = state.contacts.filter(c => {
    if (reg && c.region !== reg) return false;
    if (!kw) return true;
    return (c.display_name || '').toLowerCase().includes(kw) ||
           (c.e164 || '').includes(kw) || (c.phone_raw || '').includes(kw);
  });
  const frag = document.createDocumentFragment();
  rows.slice(0, 800).forEach((c, i) => {
    const tr = document.createElement('tr');
    const hit = state.countries.find(x => x.region === c.region);
    const cname = hit ? hit.name : c.region;
    // 国家列显示「中文/代码」
    tr.innerHTML = `
      <td>${i + 1}</td>
      <td>${escapeHtml(c.display_name)}</td>
      <td>${escapeHtml(c.phone_raw)}</td>
      <td class="cty">${flagBadge(c.region, cname)} ${escapeHtml(c.country_code)}</td>
      <td>${escapeHtml(c.email || '')}</td>
      <td>${escapeHtml(c.note || '')}</td>`;
    frag.appendChild(tr);
  });
  tb.appendChild(frag);
  if (rows.length > 800) {
    const tr = document.createElement('tr');
    tr.innerHTML = `<td colspan="6" style="text-align:center;color:var(--fg3)">仅显示前 800 条，共 ${rows.length} 条</td>`;
    tb.appendChild(tr);
  }
}

$('#previewSearch').addEventListener('input', renderTable);
$('#previewRegion').addEventListener('change', renderTable);

/* ---------------- 导出 ---------------- */
$('#btnExportVcf').addEventListener('click', async () => {
  if (!state.contacts.length) { toast('暂无数据', 'err'); return; }
  try {
    const d = await api('/api/export', {
      method: 'POST',
      body: JSON.stringify({ contacts: state.contacts }),
    });
    toast(`已导出 ${d.count} 条到 ${d.path}`, 'ok');
    logLine('success', `导出 vCard: ${d.path}`);
    if (window.dshBridge?.openPath) window.dshBridge.openPath(d.path);
  } catch (e) {
    toast('导出失败: ' + e.message, 'err');
  }
});

/* ---------------- 去重检查 ---------------- */
$('#btnDedupeCheck').addEventListener('click', async () => {
  if (!state.contacts.length) { toast('请先生成联系人', 'err'); return; }
  const btn = $('#btnDedupeCheck');
  btn.disabled = true; btn.textContent = '查重中…';
  $('#dedupeStats').innerHTML = '<div class="stat-row"><span>正在读取设备通讯录…</span></div>';
  try {
    const d = await api('/api/dedupe', {
      method: 'POST',
      body: JSON.stringify({
        contacts: state.contacts,
        use_history: $('#checkHistoryDup').checked,
        use_device: $('#checkDeviceDup').checked,
        udid: state.udid,
      }),
    });
    const r = d.reasons || {};
    $('#dedupeStats').innerHTML = `
      <div class="stat-row"><span>总数</span><b>${d.total}</b></div>
      <div class="stat-row"><span>可导入（唯一）</span><b class="ok">${d.unique}</b></div>
      <div class="stat-row"><span>重复</span><b class="warn">${d.duplicates}</b></div>
      <div class="stat-row"><span>· 设备已有号码</span><b>${r.dup_phone_device || 0}</b></div>
      <div class="stat-row"><span>· 历史号码</span><b>${r.dup_phone_history || 0}</b></div>
      <div class="stat-row"><span>· 本批内部同号</span><b>${r.dup_in_batch || 0}</b></div>
      <div class="stat-row"><span>· 同名+同号</span><b>${r.dup_name_and_phone || 0}</b></div>
      <div class="stat-row"><span>同名但号码不同（已保留）</span><b class="ok">${r.kept_same_name_only || 0}</b></div>
      <div class="stat-row"><span>设备现有联系人</span><b>${(d.device || {}).persons || 0}</b></div>`;
    toast(`查重完成：可导入 ${d.unique} 条`, 'ok');
    logLine('info', `查重：总数 ${d.total}，唯一 ${d.unique}，重复 ${d.duplicates}`);
  } catch (e) {
    $('#dedupeStats').innerHTML = `<div class="stat-row"><span class="bad">${escapeHtml(e.message)}</span></div>`;
    toast('查重失败: ' + e.message, 'err');
  } finally {
    btn.disabled = false; btn.textContent = '开始查重';
  }
});

/* ---------------- 导入 ---------------- */
$('#btnImport').addEventListener('click', async () => {
  if (!state.contacts.length) { toast('请先生成联系人', 'err'); return; }
  if (importMode === 'replace') {
    if (!confirm('覆盖模式会先清空设备上全部联系人，确定继续？')) return;
  }
  const btn = $('#btnImport');
  btn.disabled = true; btn.textContent = '导入中…';
  $('#importProgress').style.display = 'block';
  const t0 = Date.now();
  try {
    const d = await api('/api/import', {
      method: 'POST',
      body: JSON.stringify({
        contacts: state.contacts,
        mode: importMode,
        skip_duplicates: $('#skipDupOnImport').checked,
        udid: state.udid,
      }),
    });
    const secs = ((Date.now() - t0) / 1000).toFixed(2);
    const imported = d.imported ?? 0;
    toast(`导入完成：成功 ${imported} 条（${secs}s）`, 'ok');
    logLine('success', `导入完成 成功=${imported} 跳过=${d.skipped_duplicate || 0} `
                     + `失败=${d.failed || 0} 耗时=${secs}s`);
    if (d.errors && d.errors.length) {
      d.errors.slice(0, 5).forEach(e => logLine('error', e));
    }
  } catch (e) {
    toast('导入失败: ' + e.message, 'err');
    logLine('error', '导入失败: ' + e.message);
  } finally {
    btn.disabled = false; btn.textContent = '开始导入';
    $('#importProgress').style.display = 'none';
  }
});

/* ---------------- 清空设备 ---------------- */
$('#btnClearDevice').addEventListener('click', async () => {
  if (!confirm('确定清空 iPhone 上的全部联系人？此操作不可撤销。')) return;
  if (!confirm('再次确认：所有联系人将被删除。')) return;
  const btn = $('#btnClearDevice');
  btn.disabled = true; btn.textContent = '清空中…';
  try {
    const d = await api('/api/clear' + (state.udid ? '?udid=' + encodeURIComponent(state.udid) : ''), { method: 'POST' });
    toast(`已清空，删除 ${d.removed ?? 0} 条`, 'ok');
    logLine('success', `清空设备通讯录：${d.removed ?? 0} 条`);
  } catch (e) {
    toast('清空失败: ' + e.message, 'err');
    logLine('error', '清空失败: ' + e.message);
  } finally {
    btn.disabled = false; btn.textContent = '清空设备通讯录';
  }
});

/* ---------------- 设备 ---------------- */
async function refreshDevice() {
  try {
    const sel = state.udid || '';
    const d = await api('/api/device' + (sel ? ('?udid=' + encodeURIComponent(sel)) : ''));
    state.device = d.connected ? d.device : null;
    state.devices = d.devices || [];
    state.agent = d.agent || null;
    const dot = $('#devDot');
    if (d.connected) {
      dot.className = 'dot on';
      $('#devName').textContent = d.device.name || 'iPhone';
      const conn = d.device.connection === 'USB' ? 'USB' : d.device.connection;
      $('#devSub').textContent = `${d.device.ios_version} · ${conn}`;
      $('#agentSub').textContent = d.agent?.running
        ? `Agent 在线 v${d.agent.info?.version || '?'} · ${d.agent.info?.contacts ?? 0} 条`
        : (d.device.trollstore ? 'Agent 未运行' : '此设备无 TrollStore');
      renderDeviceKv(d.device, state.devices);
      renderAgentKv(d.agent);
    } else {
      dot.className = 'dot';
      $('#devName').textContent = '未连接';
      $('#devSub').textContent = '请检查 USB';
      $('#agentSub').textContent = '—';
      $('#deviceKv').innerHTML = '<div class="empty">未检测到设备</div>';
      $('#agentKv').innerHTML = '<div class="empty">尚未探测</div>';
    }
  } catch (e) {
    logLine('warn', '刷新设备失败: ' + e.message);
  }
}

function renderDeviceKv(d, devices) {
  const rows = [
    ['设备名称', d.name],
    ['型号', d.product_type],
    ['iOS 版本', `${d.ios_version} (${d.build})`],
    ['连接方式', d.connection],
    ['UDID', d.udid],
    ['TrollStore', d.trollstore ? '已安装' : '未安装'],
    ['设备端 App', d.agent_installed ? `已安装 v${d.agent_version}` : '未安装'],
  ];
  let html = rows.map(([k, v]) =>
    `<div class="kv-row"><span>${k}</span><span>${escapeHtml(v ?? '—')}</span></div>`).join('');
  // 多设备选择
  if (devices && devices.length > 1) {
    html += `<div class="kv-row"><span>选择目标设备</span><span>
      <select id="deviceSelect" style="width:auto;min-width:220px">
        ${devices.map(x => `<option value="${escapeHtml(x.udid)}" ${x.udid === d.udid ? 'selected' : ''}>
          ${escapeHtml(x.name || x.udid.slice(0, 8))} · ${escapeHtml(x.connection)} · iOS ${escapeHtml(x.ios_version)}
        </option>`).join('')}
      </select></span></div>`;
  }
  $('#deviceKv').innerHTML = html;
  const s = $('#deviceSelect');
  if (s) {
    s.onchange = () => {
      state.udid = s.value;
      toast('已切换目标设备');
      refreshDevice();
    };
  }
}

function renderAgentKv(a) {
  if (!a) { $('#agentKv').innerHTML = '<div class="empty">尚未探测</div>'; return; }
  if (!a.running) {
    $('#agentKv').innerHTML =
      `<div class="empty">Agent 未响应
        <div style="font-size:11px;margin-top:6px;line-height:1.7">
          请确认 iPhone 上「通讯录工坊」正在前台运行。<br>
          拔插 USB 后可能需要点下方按钮重新建立连接。
        </div>
        <button class="btn ghost" id="btnRetryAgent"
                style="margin-top:10px">重新探测</button>
      </div>`;
    const b = $('#btnRetryAgent');
    if (b) b.onclick = () => probeAgent(true);
    return;
  }
  const i = a.info || {};
  const ver = i.versionFull || (i.version ? `v${i.version}` : '—');
  const rows = [
    ['状态', '在线'],
    ['应用版本', ver],
    ['构建时间', i.buildDate || '—'],
    ['生成能力', i.genReady ? '就绪' : '不可用'],
    ['号段库', i.segReady ? `${i.segCountries} 国` : '未加载'],
    ['姓名库', i.languages ? `${i.languages} 语种` : '未加载'],
    ['设备端联系人', i.contacts],
    ['监听端口', i.port],
  ];
  $('#agentKv').innerHTML = rows.map(([k, v]) =>
    `<div class="kv-row"><span>${k}</span><span>${escapeHtml(v ?? '—')}</span></div>`).join('');
}

$('#btnRefreshDevice').addEventListener('click', refreshDevice);

/* ---------------- 安装包二维码 ---------------- */
const QR_EC_CYCLE = ['M', 'Q', 'L', 'H'];
let qrEcIndex = 0;

async function loadAgentQR() {
  const box = $('#qrCanvas');
  const ec = QR_EC_CYCLE[qrEcIndex];
  $('#qrEcBtn').textContent = 'EC: ' + ec;
  try {
    const [info, svgResp] = await Promise.all([
      api('/api/agent/qr-info?ec=' + ec),
      fetch(API + '/api/agent/qr?ec=' + ec + '&scale=6'),
    ]);
    if (!svgResp.ok) throw new Error('HTTP ' + svgResp.status);
    const svg = await svgResp.text();
    box.innerHTML = svg;

    // 界面不展示链接原文，只给技术元信息
    let meta = `版本 <b>v${info.version}</b> · ${info.size}×${info.size} · `
             + `纠错 <b>${info.ec}</b>`;
    if (info.extension) {
      meta += ` · 格式 <b>.${escapeHtml(info.extension)}</b>`;
    }
    if (info.version >= 8) {
      meta += `<br><span class="warn">版本较高，如扫描困难请点右上角切换纠错等级</span>`;
    }
    $('#qrMeta').innerHTML = meta;
  } catch (e) {
    box.innerHTML = `<div class="qr-loading">生成失败<br>${escapeHtml(e.message)}</div>`;
    $('#qrMeta').innerHTML = `<span class="warn">${escapeHtml(e.message)}</span>`;
    logLine('error', '二维码生成失败: ' + e.message);
  }
}

$('#qrEcBtn').addEventListener('click', () => {
  qrEcIndex = (qrEcIndex + 1) % QR_EC_CYCLE.length;
  loadAgentQR();
});
/**
 * 探测 Agent。
 * @param {boolean} rebuild 为 true 时先让后端重建隧道（应对拔插 USB 后 devid 变化）
 */
async function probeAgent(rebuild) {
  try {
    const qs = state.udid ? ('?udid=' + encodeURIComponent(state.udid)) : '';
    if (rebuild) {
      // 让后端丢掉旧隧道与 devid 缓存，再探测
      try {
        await api('/api/device/reset-tunnel' + qs, { method: 'POST' });
      } catch (_) { /* 旧后端可能没有这个接口，忽略 */ }
    }
    const d = await api('/api/device/agent' + qs);
    state.agent = d;
    renderAgentKv(d);
    if (d.running) {
      toast(`Agent 在线 v${d.info?.version || '?'} · ${d.info?.contacts ?? 0} 条`, 'ok');
    } else {
      toast('Agent 未响应，请在手机上打开 App', 'err');
    }
    return d;
  } catch (e) {
    toast('探测失败: ' + e.message, 'err');
    return null;
  }
}

$('#btnProbeAgent').addEventListener('click', () => probeAgent(true));

$('#btnRestartDevice').addEventListener('click', async () => {
  if (!confirm('将通过 USB 重启设备，确定继续？')) return;
  try {
    await api('/api/device/restart' + (state.udid ? '?udid=' + encodeURIComponent(state.udid) : ''), { method: 'POST' });
    toast('重启指令已发送', 'ok');
  } catch (e) { toast('重启失败: ' + e.message, 'err'); }
});

/* ---------------- 备份 ---------------- */
$('#btnBackup').addEventListener('click', async () => {
  const btn = $('#btnBackup');
  const orig = btn.textContent;
  btn.disabled = true;
  btn.textContent = '备份中…';
  $('#backupResult').innerHTML =
    '<div class="kv-row"><span>正在读取设备通讯录…</span><span class="bk-dot">⋯</span></div>';
  logLine('info', '开始备份设备通讯录');

  const t0 = Date.now();
  try {
    const d = await api('/api/backup' + (state.udid ? '?udid=' + encodeURIComponent(state.udid) : ''),
                        { method: 'POST' });
    const secs = ((Date.now() - t0) / 1000).toFixed(2);
    const s = d.stats || {};
    const src = d.source === 'agent' ? 'Agent 通道' : 'MobileBackup2';
    $('#backupResult').innerHTML = `
      <div class="kv-row"><span>备份 ID</span><span>${escapeHtml(d.backup_id)}</span></div>
      <div class="kv-row"><span>联系人</span><span>${d.count}</span></div>
      <div class="kv-row"><span>电话</span><span>${s.phones ?? 0}</span></div>
      <div class="kv-row"><span>邮箱</span><span>${s.emails ?? 0}</span></div>
      <div class="kv-row"><span>公司</span><span>${s.companies ?? 0}</span></div>
      <div class="kv-row"><span>来源</span><span class="ok">${src}</span></div>
      <div class="kv-row"><span>耗时</span><span>${secs}s</span></div>
      <div class="kv-row"><span>vCard</span><span style="font-size:10.5px">${escapeHtml(d.vcf || '')}</span></div>`;
    toast(`备份完成：${d.count} 条（${secs}s）`, 'ok');
    logLine('success', `备份完成 ${d.count} 条，来源 ${d.source}，${secs}s`);
    loadBackups();
  } catch (e) {
    const secs = ((Date.now() - t0) / 1000).toFixed(1);
    $('#backupResult').innerHTML =
      `<div class="kv-row"><span class="bad">${escapeHtml(e.message)}</span><span>${secs}s</span></div>`;
    toast('备份失败: ' + e.message, 'err');
    logLine('error', `备份失败（${secs}s）: ${e.message}`);
  } finally {
    btn.disabled = false;
    btn.textContent = orig;
  }
});

async function loadBackups() {
  try {
    const d = await api('/api/backups');
    const list = d.backups || [];
    if (!list.length) {
      $('#backupList').innerHTML = '<div class="empty">暂无备份</div>';
      return;
    }
    $('#backupList').innerHTML = list.map(b => `
      <div class="list-item" data-id="${escapeHtml(b.id)}">
        <div>
          <div>${escapeHtml(b.id)}</div>
          <div class="meta">${escapeHtml(b.created || '')}</div>
        </div>
        <div class="meta">${b.count} 条</div>
      </div>`).join('');
    $$('#backupList .list-item').forEach(el => {
      el.onclick = () => toast('备份: ' + el.dataset.id);
    });
  } catch (e) {
    $('#backupList').innerHTML = `<div class="empty">${escapeHtml(e.message)}</div>`;
  }
}

/* ---------------- 日志抽屉 ---------------- */
$('#btnLogToggle').addEventListener('click', () => $('#logDrawer').classList.toggle('open'));
$('#btnLogClose').addEventListener('click', () => $('#logDrawer').classList.remove('open'));

function connectLogs() {
  let ws;
  const url = API.replace(/^http/, 'ws') + '/ws/logs';
  const open = () => {
    try { ws = new WebSocket(url); } catch (e) { setTimeout(open, 3000); return; }
    ws.onmessage = ev => {
      try {
        const d = JSON.parse(ev.data);
        if (d.level === 'ping' || !d.msg) return;
        logLine(d.level, d.msg);
      } catch (e) {}
    };
    ws.onclose = () => setTimeout(open, 3000);
    ws.onerror = () => { try { ws.close(); } catch (e) {} };
  };
  open();
}

/* ---------------- 启动 ---------------- */
(async function init() {
  logLine('info', '前端已就绪，连接后端…');
  await loadCountries();
  await refreshDevice();
  connectLogs();
  setInterval(refreshDevice, 12000);
  logLine('success', '初始化完成');
})();

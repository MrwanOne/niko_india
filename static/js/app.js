/**
 * Niko Party Dashboard - Main Application Bootstrap
 * Handles tab switching, global statistics polling, runner processes, ADB token extractor,
 * WebSocket real-time events, and analytics charts.
 */

// Chart instances (글로벌 للإدارة والإلغاء عند تغيير العلامة)
const charts = {};

function destroyCharts() {
  Object.values(charts).forEach(chart => {
    if (chart && typeof chart.destroy === 'function') chart.destroy();
  });
  Object.keys(charts).forEach(k => delete charts[k]);
}

function switchTab(tabId) {
  document.querySelectorAll('.tab-btn').forEach(btn => btn.classList.remove('active'));
  document.querySelectorAll('.tab-section').forEach(sec => sec.classList.remove('active'));

  const targetBtn = Array.from(document.querySelectorAll('.tab-btn')).find(b => {
    const attr = b.getAttribute('onclick') || '';
    return attr.includes(`'${tabId}'`) || attr.includes(`"${tabId}"`);
  });
  if (targetBtn) targetBtn.classList.add('active');

  const targetSec = document.getElementById('tab-' + tabId);
  if (targetSec) targetSec.classList.add('active');

  // تدمير الرسوم البيانية عند مغادرة علامة التحليلات
  if (tabId !== 'analytics') destroyCharts();

  if (tabId === 'bots') {
    fetchStats();
  } else if (tabId === 'profile') {
    if (window.initProfileTab) window.initProfileTab();
  } else if (tabId === 'rooms') {
    if (window.initRoomsTab) window.initRoomsTab();
  } else if (tabId === 'chat' || tabId === 'inbox') {
    if (window.initChatTab) window.initChatTab();
  } else if (tabId === 'contacts') {
    if (window.initContactsTab) window.initContactsTab();
  } else if (tabId === 'moments') {
    if (window.initMomentsModule) window.initMomentsModule();
    if (window.loadMomentsList) window.loadMomentsList();
  } else if (tabId === 'analytics') {
    fetchStats();
    initAnalyticsCharts();
  } else if (tabId === 'fleet_health') {
    fetchStats();
    initFleetHealth();
  } else if (tabId === 'room_monitor') {
    initRoomMonitor();
  } else if (tabId === 'logs_explorer') {
    refreshLogs();
  }
}

// ─── Statistics ───
async function fetchStats() {
  try {
    const data = await API.getStats();
    if (!data.success) return;

    AppState.updateAccounts(data.accounts);
    AppState.state.suggestedBot = data.suggested_bot_name;
    AppState.state.procRunning = data.process_status ? data.process_status.running : false;

    // Update Header Banner
    const totalBotsEl = document.getElementById('stat-total-bots');
    const enabledBotsEl = document.getElementById('stat-enabled-bots');
    const totalGoldEl = document.getElementById('stat-total-gold');
    const totalBeansEl = document.getElementById('stat-total-beans');
    const procStatusEl = document.getElementById('stat-proc-status');
    const runnerBadgeEl = document.getElementById('runner-badge');

    if (totalBotsEl) totalBotsEl.innerText = data.total_bots;
    if (enabledBotsEl) enabledBotsEl.innerText = `(${data.enabled_bots} نشط)`;
    if (totalGoldEl) totalGoldEl.innerText = Number(data.total_gold).toLocaleString();
    if (totalBeansEl) totalBeansEl.innerText = Number(data.total_beans).toLocaleString();

    if (procStatusEl && runnerBadgeEl && data.process_status) {
      if (data.process_status.running) {
        procStatusEl.innerHTML = `<span style="color: #34D399;">● يعمل: ${data.process_status.type}</span>`;
        runnerBadgeEl.innerHTML = `<span style="color: #34D399; font-weight: 700;">● جاري التشغيل (${data.process_status.type})</span>`;
      } else {
        procStatusEl.innerText = 'خامل';
        runnerBadgeEl.innerText = 'الحالة: متوقف';
      }
    }

    const botNameInput = document.getElementById('reg-bot-name');
    if (botNameInput && !botNameInput.value) {
      botNameInput.placeholder = data.suggested_bot_name;
      botNameInput.value = data.suggested_bot_name;
    }

    const quickBotInput = document.getElementById('quick-bot-name');
    if (quickBotInput && !quickBotInput.value) {
      quickBotInput.placeholder = data.suggested_bot_name;
      quickBotInput.value = data.suggested_bot_name;
    }

    if (window.renderBots) window.renderBots(data.accounts);
    if (window.renderRoomAccountsGrid) window.renderRoomAccountsGrid();
    if (window.populateChatSenderBots) window.populateChatSenderBots();
    if (window.populateRoomMicBots) window.populateRoomMicBots();
    if (window.populateRoomGiftSenders) window.populateRoomGiftSenders();

    // تحديث صحة الأسطول إذا كانت العلامة مفتوحة
    if (document.getElementById('tab-fleet_health').classList.contains('active')) {
      renderFleetHealth(data.accounts);
    }
  } catch (err) {
    console.error('Error in fetchStats:', err);
  }
}

// ─── Analytics Charts ───
function initAnalyticsCharts() {
  const ctx1 = document.getElementById('chartCoinsPerHour');
  const ctx2 = document.getElementById('chartBotROI');
  const ctx3 = document.getElementById('chartRoomEarnings');
  const ctx4 = document.getElementById('chartDoubleRecv');

  if (!ctx1 || !ctx2 || !ctx3 || !ctx4) return;

  const commonOpts = {
    responsive: true,
    maintainAspectRatio: false,
    plugins: {
      legend: { display: true, labels: { color: '#94a3b8', font: { family: 'Cairo' } } },
      title: { display: true, color: '#60a5fa', font: { family: 'Cairo', size: 14 } }
    },
    scales: {
      x: { ticks: { color: '#94a3b8', font: { family: 'Cairo' } }, grid: { color: 'rgba(255,255,255,0.05)' } },
      y: { ticks: { color: '#94a3b8', font: { family: 'Cairo' } }, grid: { color: 'rgba(255,255,255,0.05)' } }
    }
  };

  charts.coinsPerHour = new Chart(ctx1, {
    type: 'line',
    data: { labels: [], datasets: [{ label: 'العملات لكل ساعة', data: [], borderColor: '#34D399', backgroundColor: 'rgba(52, 211, 153, 0.1)', fill: true, tension: 0.4 }] },
    options: { ...commonOpts, plugins: { ...commonOpts.plugins, title: { ...commonOpts.plugins.title, text: 'العملات المطلوبة لكل ساعة' } } }
  });

  charts.botROI = new Chart(ctx2, {
    type: 'bar',
    data: { labels: [], datasets: [{ label: 'عائد الاستثمار لكل بوت', data: [], backgroundColor: '#60a5fa' }] },
    options: { ...commonOpts, plugins: { ...commonOpts.plugins, title: { ...commonOpts.plugins.title, text: 'عائد الاستثمار (ROI) لكل بوت' } } }
  });

  charts.roomEarnings = new Chart(ctx3, {
    type: 'doughnut',
    data: { labels: [], datasets: [{ label: 'الأرباح لكل غرفة', data: [], backgroundColor: ['#34D399', '#60a5fa', '#fbbf24', '#f87171', '#c084fc'] }] },
    options: { ...commonOpts, plugins: { ...commonOpts.plugins, title: { ...commonOpts.plugins.title, text: 'توزيع الأرباح حسب الغرفة' } } }
  });

  charts.doubleRecv = new Chart(ctx4, {
    type: 'bar',
    data: { labels: ['بدون استلام مزدوج', 'مع استلام مزدوج'], datasets: [{ label: 'متوسط العملات', data: [0, 0], backgroundColor: ['#94a3b8', '#34D399'] }] },
    options: { ...commonOpts, plugins: { ...commonOpts.plugins, title: { ...commonOpts.plugins.title, text: 'فعالية الاستلام المزدوج (Double Recv)' } } }
  });

  renderAnalyticsCharts();
}

function renderAnalyticsCharts() {
  const a = AppState.state.analytics || {};

  if (charts.coinsPerHour && a.coinsPerHour) {
    charts.coinsPerHour.data.labels = a.coinsPerHour.map(d => d.hour || '');
    charts.coinsPerHour.data.datasets[0].data = a.coinsPerHour.map(d => d.coins || 0);
    charts.coinsPerHour.update();
  }

  if (charts.botROI && a.botROI) {
    charts.botROI.data.labels = a.botROI.map(d => d.bot || '');
    charts.botROI.data.datasets[0].data = a.botROI.map(d => d.roi || 0);
    charts.botROI.update();
  }

  if (charts.roomEarnings && a.roomEarnings) {
    charts.roomEarnings.data.labels = a.roomEarnings.map(d => d.room || '');
    charts.roomEarnings.data.datasets[0].data = a.roomEarnings.map(d => d.coins || 0);
    charts.roomEarnings.update();
  }

  if (charts.doubleRecv && a.doubleRecv) {
    charts.doubleRecv.data.datasets[0].data = [
      a.doubleRecv.without || 0,
      a.doubleRecv.with || 0
    ];
    charts.doubleRecv.update();
  }

  // الرؤى
  const insightsEl = document.getElementById('insights-list');
  if (insightsEl && a.insights) {
    insightsEl.innerHTML = a.insights.map(i => `<div style="margin-bottom: 0.5rem;">• ${i}</div>`).join('') || '<div style="color: var(--text-muted);">لا توجد رؤى متاحة حالياً.</div>';
  }
}

// ─── Fleet Health ───
function initFleetHealth() {
  renderFleetHealth(AppState.state.accounts || []);
}

function renderFleetHealth(accounts) {
  const grid = document.getElementById('fleet-health-grid');
  if (!grid) return;

  grid.innerHTML = '';

  if (!accounts || accounts.length === 0) {
    grid.innerHTML = '<div style="grid-column: 1/-1; text-align: center; padding: 3rem; color: var(--text-muted);">لا توجد بيانات للبوتات</div>';
    return;
  }

  accounts.forEach(acc => {
    const enabled = acc.enabled !== false;
    const hasBalance = acc.has_cached_balance;
    const statusClass = enabled && hasBalance ? 'status-healthy' : (!enabled ? 'status-warning' : 'status-error');
    const statusText = enabled && hasBalance ? 'سليم' : (!enabled ? 'معطل' : 'لا يوجد رصيد');

    const card = document.createElement('div');
    card.className = 'fleet-bot-card';
    card.innerHTML = `
      <div class="fleet-bot-header">
        <div class="fleet-bot-name">${escapeHtml(acc.label || acc.name)}</div>
        <span class="fleet-bot-status ${statusClass}">${statusText}</span>
      </div>
      <div class="fleet-bot-metric"><span>العملات:</span> <span class="value">${acc.coins?.toLocaleString() || 0}</span></div>
      <div class="fleet-bot-metric"><span>الماس:</span> <span class="value">${acc.beans?.toLocaleString() || 0}</span></div>
      <div class="fleet-bot-metric"><span>UID:</span> <span class="value">${acc.uid || '-'}</span></div>
      <div class="fleet-bot-metric"><span>آخر تحديث:</span> <span class="value">${acc.balance_time || '—'}</span></div>
    `;
    grid.appendChild(card);
  });
}

// ─── Room Monitor ───
function initRoomMonitor() {
  // الاستماع لأحداث الغرفة عبر WebSocket
  API.onWebSocket('room_event', (event) => {
    addRoomEventToUI(event);
  });

  // تحديث العدادات
  const rm = AppState.state.roomMonitor || {};
  document.getElementById('rm-active-rooms').innerText = rm.activeRooms || 0;
  document.getElementById('rm-pockets-detected').innerText = rm.pocketsDetected || 0;
  document.getElementById('rm-rain-events').innerText = rm.rainEvents || 0;
  document.getElementById('rm-socket-events').innerText = rm.socketEvents || 0;

  renderRoomEvents();
}

function addRoomEventToUI(event) {
  const list = document.getElementById('room-events-list');
  if (!list) return;

  const typeClass = `type-${event.type || 'general'}`;
  const html = `
    <div class="room-event">
      <span class="room-event-time">[${event.time || new Date().toLocaleTimeString()}]</span>
      <span class="room-event-type ${typeClass}">${event.type || 'event'}</span>
      <span>${escapeHtml(event.message || JSON.stringify(event))}</span>
    </div>
  `;
  list.insertAdjacentHTML('afterbegin', html);

  // تحديث العدادات
  const rm = AppState.state.roomMonitor;
  if (rm) {
    document.getElementById('rm-active-rooms').innerText = rm.activeRooms || 0;
    document.getElementById('rm-pockets-detected').innerText = rm.pocketsDetected || 0;
    document.getElementById('rm-rain-events').innerText = rm.rainEvents || 0;
    document.getElementById('rm-socket-events').innerText = rm.socketEvents || 0;
  }
}

function renderRoomEvents() {
  const list = document.getElementById('room-events-list');
  if (!list) return;

  const events = AppState.state.roomMonitor.events || [];
  if (events.length === 0) {
    list.innerHTML = '<div style="padding: 1rem; color: var(--text-muted);">في انتظار أحداث السوكت اللحظية...</div>';
    return;
  }

  list.innerHTML = events.map(ev => {
    const typeClass = `type-${ev.type || 'general'}`;
    return `
      <div class="room-event">
        <span class="room-event-time">[${ev.time || ''}]</span>
        <span class="room-event-type ${typeClass}">${ev.type || 'event'}</span>
        <span>${escapeHtml(ev.message || JSON.stringify(ev))}</span>
      </div>
    `;
  }).join('');
}

// ─── Logs Explorer ───
async function refreshLogs() {
  try {
    const data = await API.getLogs();
    if (data.success && data.logs) {
      renderLogs(data.logs);
    }
  } catch (e) {
    console.error('Error refreshing logs:', e);
  }
}

function renderLogs(logs) {
  const list = document.getElementById('logs-list');
  if (!list) return;

  const search = document.getElementById('logs-search')?.value?.toLowerCase() || '';
  const level = document.getElementById('logs-level')?.value || '';

  const filtered = logs.filter(entry => {
    const text = entry.toLowerCase();
    if (search && !text.includes(search)) return false;
    if (level && !entry.includes(level)) return false;
    return true;
  });

  list.innerHTML = filtered.map(entry => {
    const levelMatch = entry.match(/\[(INFO|WARNING|ERROR|DEBUG)\]/);
    const levelClass = levelMatch ? `log-level-${levelMatch[1]}` : '';
    return `<div class="log-entry ${levelClass}">${escapeHtml(entry)}</div>`;
  }).join('') || '<div style="color: var(--text-muted);padding:1rem;">لا توجد سجلات مطابقة.</div>';
}

// ─── Process Management (Runner Tab) ───
async function startProcess(type) {
  let roomId = '';
  if (type === 'lucky_bag') {
    const input = document.getElementById('runner-room-id');
    roomId = input ? input.value.trim() : '';
    if (!roomId) {
      AppState.showToast('يرجى كتابة رقم الغرفة أولاً', '⚠️', false);
      return;
    }
  }

  try {
    const data = await API.startProcess(type, roomId);
    if (data.success) {
      AppState.showToast(`تم تشغيل السكربت (${type}) بنجاح`, '🚀', true);
    } else {
      AppState.showToast('تعذر التشغيل: ' + (data.message || ''), '⚠️', false);
    }
    fetchStats();
  } catch (err) {
    AppState.showToast('خطأ: ' + err, '❌', false);
  }
}

async function stopProcess() {
  try {
    const data = await API.stopProcess();
    if (data.success) {
      AppState.showToast('تم إيقاف تشغيل العمليات', '🛑', true);
    }
    fetchStats();
  } catch (err) {
    AppState.showToast('خطأ: ' + err, '❌', false);
  }
}

// ─── Live Terminal Logs Polling ───
async function pollLogs() {
  try {
    const data = await API.getLogs();
    if (data.success && data.logs) {
      const terminal = document.getElementById('terminal-logs');
      if (terminal && data.logs.length > 0) {
        terminal.innerHTML = data.logs.map(line => `<div class="terminal-line">${escapeHtml(line)}</div>`).join('');
        terminal.scrollTop = terminal.scrollHeight;
      }
    }
  } catch (e) {
    // quiet
  }
}

function clearLogsUI() {
  const terminal = document.getElementById('terminal-logs');
  if (terminal) {
    terminal.innerHTML = '<div class="terminal-line" style="color: var(--text-muted);">-- تم مسح السجلات من الشاشة --</div>';
  }
}

// ─── Trigger Token Extract via ADB ───
async function triggerTokenExtract() {
  const btn = document.getElementById('btn-extract-token');
  const outBox = document.getElementById('extractor-output');
  if (!btn || !outBox) return;

  btn.disabled = true;
  btn.innerHTML = '<span class="spinner"></span> جاري فحص الهاتف واستخراج التوكن عبر ADB...';
  outBox.innerHTML = '<div class="terminal-line" style="color: var(--warning);">⚡ بدء استخراج التوكن عبر USB... يرجى التأكد من أن شاشة الهاتف مفتوحة والتطبيق يعمل.</div>';

  try {
    const data = await API.extractToken();
    if (data.success) {
      outBox.innerHTML = `<div class="terminal-line" style="color: #34D399;">✅ تم الاستخراج بنجاح!</div><div class="terminal-line">${escapeHtml(data.output || '')}</div>`;
      AppState.showToast('تم استخراج التوكن بنجاح!', '✅', true);
      fetchStats();
    } else {
      outBox.innerHTML = `<div class="terminal-line" style="color: var(--danger);">❌ تعذر الاستخراج: ${data.message || ''}</div><div class="terminal-line">${escapeHtml(data.output || '')}</div>`;
      AppState.showToast('تعذر استخراج التوكن: ' + (data.message || ''), '⚠️', false);
    }
  } catch (err) {
    outBox.innerHTML = `<div class="terminal-line" style="color: var(--danger);">❌ خطأ: ${err}</div>`;
  } finally {
    btn.disabled = false;
    btn.innerHTML = '<span>🚀</span> بدء استخراج التوكن من الهاتف الآن';
  }
}

// ─── WebSocket Event Handlers ───
AppState.on('wsConnected', (connected) => {
  const indicator = document.getElementById('ws-status-indicator');
  if (indicator) {
    indicator.innerHTML = connected
      ? '<span style="color:#34D399;">● متصل باللحظي</span>'
      : '<span style="color:#ef4444;">● منفصل</span>';
  }
  const headerWsText = document.getElementById('header-ws-text');
  const headerWsDot = document.querySelector('#header-ws-status .status-indicator-dot');
  if (headerWsText) {
    headerWsText.textContent = connected ? 'السيرفر متصل' : 'السيرفر غير متصل';
  }
  if (headerWsDot) {
    if (connected) {
      headerWsDot.style.background = '#10B981';
      headerWsDot.style.boxShadow = '0 0 8px #10B981';
    } else {
      headerWsDot.style.background = '#EF4444';
      headerWsDot.style.boxShadow = '0 0 8px #EF4444';
    }
  }
});

AppState.on('analyticsUpdated', () => {
  if (document.getElementById('tab-analytics').classList.contains('active')) {
    renderAnalyticsCharts();
  }
});

AppState.on('fleetHealthUpdated', (bots) => {
  if (document.getElementById('tab-fleet_health').classList.contains('active')) {
    renderFleetHealth(bots);
  }
});

AppState.on('roomMonitorUpdated', () => {
  if (document.getElementById('tab-room_monitor').classList.contains('active')) {
    const rm = AppState.state.roomMonitor || {};
    document.getElementById('rm-active-rooms').innerText = rm.activeRooms || 0;
    document.getElementById('rm-pockets-detected').innerText = rm.pocketsDetected || 0;
    document.getElementById('rm-rain-events').innerText = rm.rainEvents || 0;
    document.getElementById('rm-socket-events').innerText = rm.socketEvents || 0;
    renderRoomEvents();
  }
});

AppState.on('roomEventAdded', (event) => {
  if (document.getElementById('tab-room_monitor').classList.contains('active')) {
    addRoomEventToUI(event);
  }
});

AppState.on('logsUpdated', (logs) => {
  if (document.getElementById('tab-logs_explorer').classList.contains('active')) {
    renderLogs(logs);
  }
});

AppState.on('logEntryAdded', (entry) => {
  if (document.getElementById('tab-logs_explorer').classList.contains('active')) {
    renderLogs(AppState.state.logs);
  }
});

// Utility
function escapeHtml(text) {
  if (!text) return '';
  const div = document.createElement('div');
  div.textContent = String(text);
  return div.innerHTML;
}

function updateLiveClock() {
  const clockEl = document.getElementById('header-live-clock');
  if (clockEl) {
    const now = new Date();
    clockEl.textContent = now.toTimeString().split(' ')[0];
  }
}

// Global Exports
window.switchTab = switchTab;
window.fetchStats = fetchStats;
window.startProcess = startProcess;
window.stopProcess = stopProcess;
window.pollLogs = pollLogs;
window.clearLogsUI = clearLogsUI;
window.triggerTokenExtract = triggerTokenExtract;
window.refreshLogs = refreshLogs;
window.initAnalyticsCharts = initAnalyticsCharts;
window.initFleetHealth = initFleetHealth;
window.initRoomMonitor = initRoomMonitor;
window.destroyCharts = destroyCharts;

// ─── Toast Notifications (Global) ────────────────────────────────────────────
/**
 * showAppToast — إظهار إشعار لحظي مرئي
 * @param {string} message - نص الإشعار
 * @param {'info'|'success'|'warning'|'danger'} type
 * @param {number} duration - مدة الظهور بالميلي ثانية
 */
window.showAppToast = function showAppToast(message, type = 'info', duration = 4500) {
  let container = document.getElementById('toast-container');
  if (!container) {
    container = document.createElement('div');
    container.id = 'toast-container';
    document.body.appendChild(container);
  }
  const toast = document.createElement('div');
  toast.className = `toast-notif toast-${type} fade-in`;
  toast.innerHTML = `<span>${message}</span><button class="toast-close" onclick="this.parentElement.remove()">✕</button>`;
  container.appendChild(toast);
  setTimeout(() => toast?.remove(), duration);
};

// ─── تتبع التبويب النشط (للـ Inbox) ─────────────────────────────────────────
const _origSwitchTab = window.switchTab;
window.switchTab = function switchTabWithTracking(tabId) {
  AppState.state.activeTab = tabId;
  _origSwitchTab(tabId);
};

// ─── معالجة حدث WebSocket للرسائل الخاصة الواردة ─────────────────────────────
API.onWebSocket('new_private_message', (data) => {
  if (typeof window.showAppToast === 'function') {
    window.showAppToast(`📨 رسالة جديدة من ${data.from_nick || data.from_uid} (عبر ${data.bot})`, 'info');
  }
  const select = document.getElementById('chat-sender-bot');
  if (select && select.value === data.bot && typeof loadChatConversations === 'function') {
    loadChatConversations(data.bot);
  }
  const target = AppState.state.currentChatTarget;
  if (target && String(target.displayId || target.uid || '') === String(data.from_uid)) {
    if (typeof appendChatBubble === 'function') {
      appendChatBubble('incoming', data.content, data.from_nick || data.from_uid);
    }
  }
});

// DOM Ready initialization
document.addEventListener('DOMContentLoaded', () => {
  updateLiveClock();
  setInterval(updateLiveClock, 1000);
  fetchStats();
  setInterval(pollLogs, 2000);
  setInterval(fetchStats, 10000);
});

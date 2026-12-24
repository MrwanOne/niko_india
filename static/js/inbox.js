/**
 * inbox.js — صندوق الرسائل الخاصة (Private Inbox)
 *
 * الهيكل:
 *   العمود 1 (Bots Panel)   → قائمة البوتات — اختيار أحدها يُحمّل محادثاته
 *   العمود 2 (Conv Panel)   → قائمة المحادثات للبوت المحدد
 *   العمود 3 (Thread Panel) → رسائل المحادثة المحددة + مربع الرد
 *
 * الاعتماديات:
 *   - AppState (state.js)   → AppState.state.accounts
 *   - api.js                → apiGet, apiPost
 *   - app.js                → showToast, broadcast_event عبر WebSocket
 */

'use strict';

// ══════════════════════════════════════════════════════════════════════════════
// حالة الـ Inbox
// ══════════════════════════════════════════════════════════════════════════════

const InboxState = {
  selectedBot: null,         // اسم البوت المحدد في العمود الأول
  conversations: [],         // قائمة المحادثات للبوت المحدد
  activeUid: null,           // uid المحادثة المفتوحة
  activeConv: null,          // بيانات المحادثة المفتوحة { target_uid, target_nick, ... }
  messages: [],              // رسائل المحادثة المفتوحة
  loadingMessages: false,
  searchQuery: '',
  unreadByBot: {},           // { botName: unreadCount }
};

// ══════════════════════════════════════════════════════════════════════════════
// تهيئة التبويب
// ══════════════════════════════════════════════════════════════════════════════

async function initInboxTab() {
  renderInboxBotsList();
  // إذا كان هناك بوت واحد فقط، اختره تلقائياً
  const bots = (AppState.state.accounts || []).filter(a => a.enabled !== false);
  if (bots.length === 1 && !InboxState.selectedBot) {
    await selectInboxBot(bots[0].name);
  } else if (InboxState.selectedBot) {
    // إعادة رسم بعد عودة للتبويب
    await loadConversations(InboxState.selectedBot);
    if (InboxState.activeUid) {
      await openThread(InboxState.activeUid, InboxState.activeConv);
    }
  }
  // ضبط مستمع البحث
  const searchInput = document.getElementById('inbox-search-input');
  if (searchInput) {
    searchInput.addEventListener('input', () => {
      InboxState.searchQuery = searchInput.value.trim().toLowerCase();
      renderConversationsList();
    });
  }
}

// ══════════════════════════════════════════════════════════════════════════════
// العمود 1 — قائمة البوتات
// ══════════════════════════════════════════════════════════════════════════════

function renderInboxBotsList() {
  const container = document.getElementById('inbox-bots-list');
  if (!container) return;

  const bots = (AppState.state.accounts || []);
  if (bots.length === 0) {
    container.innerHTML = '<div style="padding:1rem;color:var(--text-muted);font-size:0.8rem;text-align:center">لا توجد حسابات</div>';
    return;
  }

  container.innerHTML = bots.map(bot => {
    const unread = InboxState.unreadByBot[bot.name] || 0;
    const isActive = bot.name === InboxState.selectedBot;
    const avatar = bot.avatar || bot.head_img || '';
    const avatarHtml = avatar
      ? `<img class="inbox-bot-avatar" src="${escapeHtml(avatar)}" alt="" onerror="this.style.display='none'">`
      : `<div class="inbox-bot-avatar" style="background:var(--border-color);display:flex;align-items:center;justify-content:center;">🤖</div>`;

    return `
      <div class="inbox-bot-item${isActive ? ' active' : ''}" onclick="selectInboxBot('${escapeHtml(bot.name)}')">
        ${avatarHtml}
        <div class="inbox-bot-info">
          <div class="inbox-bot-name">${escapeHtml(bot.name)}</div>
          <div class="inbox-bot-nick">${escapeHtml(bot.nickname || bot.name)}</div>
        </div>
        ${unread > 0 ? `<span class="inbox-bot-badge">${unread}</span>` : ''}
      </div>
    `;
  }).join('');
}

async function selectInboxBot(botName) {
  InboxState.selectedBot = botName;
  InboxState.activeUid = null;
  InboxState.activeConv = null;
  InboxState.messages = [];
  renderInboxBotsList();
  showThreadEmpty();
  await loadConversations(botName);
}

// ══════════════════════════════════════════════════════════════════════════════
// العمود 2 — قائمة المحادثات
// ══════════════════════════════════════════════════════════════════════════════

async function loadConversations(botName) {
  const container = document.getElementById('inbox-conversations-list');
  if (!container) return;

  container.innerHTML = `<div class="inbox-skeleton">${Array(4).fill('<div class="skeleton-line" style="width:85%;height:40px"></div>').join('')}</div>`;

  try {
    const data = await apiGet(`/api/chat/inbox/conversations?bot=${encodeURIComponent(botName)}`);
    if (data.success) {
      InboxState.conversations = data.conversations || [];
      // تحديث badge البوت
      const unread = InboxState.conversations.reduce((s, c) => s + (c.unread_count || 0), 0);
      InboxState.unreadByBot[botName] = unread;
      renderConversationsList();
      updateInboxTabBadge();
    } else {
      container.innerHTML = '<div style="padding:1rem;color:var(--text-muted);font-size:0.8rem;text-align:center">تعذر تحميل المحادثات</div>';
    }
  } catch (e) {
    container.innerHTML = '<div style="padding:1rem;color:var(--danger);font-size:0.8rem;text-align:center">خطأ في الاتصال</div>';
    console.error('inbox loadConversations:', e);
  }
}

function renderConversationsList() {
  const container = document.getElementById('inbox-conversations-list');
  if (!container) return;

  let convs = InboxState.conversations;

  // تصفية بالبحث
  if (InboxState.searchQuery) {
    convs = convs.filter(c =>
      (c.target_nick || '').toLowerCase().includes(InboxState.searchQuery) ||
      (c.target_uid || '').includes(InboxState.searchQuery)
    );
  }

  if (convs.length === 0) {
    container.innerHTML = `
      <div style="padding:2rem 1rem;color:var(--text-muted);font-size:0.82rem;text-align:center;opacity:0.7">
        📭 لا توجد محادثات بعد
      </div>`;
    return;
  }

  container.innerHTML = convs.map(conv => {
    const isActive = conv.target_uid === InboxState.activeUid;
    const avatar = conv.target_avatar || '';
    const nick = conv.target_nick || conv.target_uid || 'مجهول';
    const unread = conv.unread_count || 0;
    const lastContent = (conv.last_content || '').slice(0, 38) + ((conv.last_content || '').length > 38 ? '…' : '');
    const isOut = conv.last_direction === 'out';
    const timeStr = conv.last_at ? formatRelativeTime(conv.last_at) : '';

    const avatarHtml = avatar
      ? `<img class="conv-avatar" src="${escapeHtml(avatar)}" alt="" onerror="this.outerHTML='<div class=conv-avatar>👤</div>'">`
      : `<div class="conv-avatar">👤</div>`;

    return `
      <div class="conv-item${isActive ? ' active' : ''}"
           onclick="openThread('${escapeHtml(conv.target_uid)}', ${JSON.stringify(JSON.stringify(conv)).slice(1,-1)})">
        ${avatarHtml}
        <div class="conv-body">
          <div class="conv-header-row">
            <span class="conv-name">${escapeHtml(nick)}</span>
            <span class="conv-time">${escapeHtml(timeStr)}</span>
          </div>
          <div class="conv-preview">
            ${isOut ? '<span class="preview-out">أنت: </span>' : ''}
            ${escapeHtml(lastContent)}
          </div>
        </div>
        ${unread > 0
          ? `<span class="conv-unread-count">${unread}</span>`
          : (isOut ? '' : '')}
      </div>
    `;
  }).join('');
}

// ══════════════════════════════════════════════════════════════════════════════
// العمود 3 — Thread المحادثة
// ══════════════════════════════════════════════════════════════════════════════

async function openThread(targetUid, convDataRaw) {
  // convDataRaw قد يكون string أو object
  let conv = convDataRaw;
  if (typeof conv === 'string') {
    try { conv = JSON.parse(conv); } catch { conv = { target_uid: targetUid }; }
  }

  InboxState.activeUid  = targetUid;
  InboxState.activeConv = conv;

  // تحديث التحديد في قائمة المحادثات
  renderConversationsList();

  // إظهار رأس المحادثة
  showThreadHeader(conv);

  // جلب الرسائل
  await loadThreadMessages(targetUid);

  // تعليم كمقروء
  markConversationRead(targetUid);

  // على الموبايل: أخفِ القائمة وأظهر الـ thread
  document.getElementById('inbox-layout')?.classList.add('thread-open');
}

function showThreadHeader(conv) {
  const panel = document.getElementById('inbox-thread-panel');
  if (!panel) return;

  const nick = conv.target_nick || conv.target_uid || 'مجهول';
  const avatar = conv.target_avatar || '';
  const bot = InboxState.selectedBot || '';

  const avatarHtml = avatar
    ? `<img class="thread-header-avatar" src="${escapeHtml(avatar)}" alt="" onerror="this.outerHTML='<div class=thread-header-avatar style=display:flex;align-items:center;justify-content:center;>👤</div>'">`
    : `<div class="thread-header-avatar" style="display:flex;align-items:center;justify-content:center;font-size:1.3rem;">👤</div>`;

  panel.innerHTML = `
    <div class="thread-header">
      ${avatarHtml}
      <div class="thread-header-info">
        <div class="thread-header-name">${escapeHtml(nick)}</div>
        <div class="thread-header-meta">UID: ${escapeHtml(conv.target_uid || '')} | عبر: ${escapeHtml(bot)}</div>
      </div>
      <div class="thread-header-actions">
        <button class="btn-sm" onclick="backToConversations()" style="display:none" id="inbox-back-btn">← رجوع</button>
      </div>
    </div>
    <div id="inbox-thread-messages" class="thread-messages">
      <div class="inbox-skeleton">${Array(5).fill('<div class="skeleton-line" style="width:60%;height:30px;margin-bottom:4px"></div>').join('')}</div>
    </div>
    <div class="thread-compose">
      <select id="compose-bot-select" class="compose-bot-select" onchange="InboxState.selectedBot = this.value">
        ${(AppState.state.accounts || []).filter(a => a.enabled !== false).map(b =>
          `<option value="${escapeHtml(b.name)}" ${b.name === bot ? 'selected' : ''}>${escapeHtml(b.name)}</option>`
        ).join('')}
      </select>
      <input type="text" id="compose-input" class="compose-input"
             placeholder="اكتب رسالتك..."
             onkeydown="if(event.key==='Enter'&&!event.shiftKey){event.preventDefault();sendInboxReply();}" />
      <button class="compose-send-btn" onclick="sendInboxReply()" id="compose-send-btn">
        <span>إرسال</span> ▶
      </button>
    </div>
  `;
}

async function loadThreadMessages(targetUid, beforeId = 0) {
  const bot = InboxState.selectedBot;
  if (!bot || !targetUid) return;

  try {
    const params = new URLSearchParams({ bot, uid: targetUid, limit: 60 });
    if (beforeId > 0) params.set('before_id', beforeId);

    const data = await apiGet(`/api/chat/inbox/messages?${params}`);
    if (data.success) {
      InboxState.messages = data.messages || [];
      renderThreadMessages();
    }
  } catch (e) {
    console.error('loadThreadMessages:', e);
  }
}

function renderThreadMessages() {
  const container = document.getElementById('inbox-thread-messages');
  if (!container) return;

  const msgs = InboxState.messages;
  if (msgs.length === 0) {
    container.innerHTML = '<div style="text-align:center;color:var(--text-muted);padding:2rem;font-size:0.85rem;opacity:0.6">لا توجد رسائل بعد — ابدأ المحادثة!</div>';
    return;
  }

  let lastDate = '';
  const html = msgs.map(msg => {
    const isOut = msg.direction === 'out';
    const cls = isOut ? 'outgoing' : 'incoming';
    const bubbleCls = msg.msg_type === 'gift' ? 'msg-gift' : cls;

    // فاصل التاريخ
    const msgDate = msg.created_at ? formatDate(msg.created_at) : '';
    let dateDivider = '';
    if (msgDate && msgDate !== lastDate) {
      dateDivider = `<div class="msg-date-divider">${escapeHtml(msgDate)}</div>`;
      lastDate = msgDate;
    }

    const timeStr = msg.created_at ? formatTime(msg.created_at) : '';
    const tick = isOut ? '<span class="msg-tick">✓✓</span>' : '';
    const content = msg.msg_type === 'gift'
      ? `🎁 ${escapeHtml(msg.content)}`
      : escapeHtml(msg.content);

    return `
      ${dateDivider}
      <div class="msg-row ${cls}">
        <div class="msg-bubble ${bubbleCls}">${content}</div>
        <div class="msg-meta ${isOut ? '' : ''}">
          ${tick}<span>${timeStr}</span>
        </div>
      </div>
    `;
  }).join('');

  container.innerHTML = html;
  // تمرير للأسفل
  container.scrollTop = container.scrollHeight;
}

// ── إرسال رد ──────────────────────────────────────────────────────────────────

async function sendInboxReply() {
  const input = document.getElementById('compose-input');
  const btn   = document.getElementById('compose-send-btn');
  const botSelect = document.getElementById('compose-bot-select');

  const content = (input?.value || '').trim();
  const bot = botSelect?.value || InboxState.selectedBot;
  const conv = InboxState.activeConv;

  if (!content || !bot || !conv) return;

  btn.disabled = true;
  btn.textContent = '...';

  try {
    const payload = {
      bot,
      content,
      target_uid: conv.target_uid,
      target_user_id: conv.target_user_id || '',
      target_nick: conv.target_nick || '',
      target_avatar: conv.target_avatar || '',
    };
    const data = await apiPost('/api/chat/send_msg', payload);
    if (data.success) {
      input.value = '';
      // إضافة الرسالة محلياً فوراً دون انتظار API
      InboxState.messages.push({
        direction: 'out',
        content,
        msg_type: 'text',
        is_read: true,
        created_at: Date.now() / 1000,
      });
      renderThreadMessages();
      // إعادة تحميل قائمة المحادثات لتحديث آخر رسالة
      await loadConversations(bot);
    } else {
      showToast('❌ ' + (data.message || 'فشل إرسال الرسالة'), 'danger');
    }
  } catch (e) {
    showToast('❌ خطأ في الإرسال', 'danger');
    console.error('sendInboxReply:', e);
  } finally {
    btn.disabled = false;
    btn.innerHTML = '<span>إرسال</span> ▶';
  }
}

// ── mark read ─────────────────────────────────────────────────────────────────

async function markConversationRead(targetUid) {
  const bot = InboxState.selectedBot;
  if (!bot || !targetUid) return;
  try {
    await apiPost('/api/chat/inbox/mark_read', { bot, uid: targetUid });
    // تحديث العداد محلياً
    const conv = InboxState.conversations.find(c => c.target_uid === targetUid);
    if (conv) conv.unread_count = 0;
    if (InboxState.unreadByBot[bot]) {
      InboxState.unreadByBot[bot] = Math.max(0, (InboxState.unreadByBot[bot] || 0));
    }
    updateInboxTabBadge();
    renderInboxBotsList();
  } catch {}
}

// ── Empty / Back ──────────────────────────────────────────────────────────────

function showThreadEmpty() {
  const panel = document.getElementById('inbox-thread-panel');
  if (!panel) return;
  panel.innerHTML = `
    <div class="inbox-empty-state">
      <div class="empty-icon">💬</div>
      <p>اختر محادثة من القائمة لعرضها</p>
    </div>
  `;
}

function backToConversations() {
  document.getElementById('inbox-layout')?.classList.remove('thread-open');
  InboxState.activeUid = null;
  InboxState.activeConv = null;
  showThreadEmpty();
}

// ══════════════════════════════════════════════════════════════════════════════
// Badge إجمالي غير المقروء
// ══════════════════════════════════════════════════════════════════════════════

function updateInboxTabBadge() {
  const total = Object.values(InboxState.unreadByBot).reduce((s, v) => s + (v || 0), 0);
  const badge = document.getElementById('inbox-tab-badge');
  if (!badge) return;
  if (total > 0) {
    badge.textContent = total > 99 ? '99+' : total;
    badge.style.display = 'inline';
  } else {
    badge.style.display = 'none';
  }
}

// ══════════════════════════════════════════════════════════════════════════════
// استقبال رسالة واردة عبر WebSocket
// ══════════════════════════════════════════════════════════════════════════════

/**
 * يُستدعى من app.js عند استقبال حدث 'new_private_message' من الـ WebSocket.
 * المعاملات: { bot, from_uid, from_nick, from_avatar, content, msg_type }
 */
function onInboxNewMessage(data) {
  const { bot, from_uid, from_nick, from_avatar, content, msg_type } = data;

  // إذا كان تبويب الـ inbox مفتوحاً وهذا البوت محدد وهذه المحادثة مفتوحة
  const isCurrentThread = (
    AppState.state.activeTab === 'inbox' &&
    InboxState.selectedBot === bot &&
    InboxState.activeUid === from_uid
  );

  if (isCurrentThread) {
    // إضافة الرسالة مباشرة وتعليمها كمقروءة
    InboxState.messages.push({
      direction: 'in',
      content,
      msg_type: msg_type || 'text',
      is_read: false,
      created_at: Date.now() / 1000,
    });
    renderThreadMessages();
    markConversationRead(from_uid);
  } else {
    // تحديث العداد وإظهار Toast
    InboxState.unreadByBot[bot] = (InboxState.unreadByBot[bot] || 0) + 1;
    updateInboxTabBadge();
    renderInboxBotsList();
    showToast(`📨 رسالة جديدة من ${from_nick || from_uid} (عبر ${bot})`, 'info');

    // إذا كان نفس البوت محدداً، تحديث قائمة المحادثات
    if (InboxState.selectedBot === bot) {
      loadConversations(bot);
    }
  }
}

// ══════════════════════════════════════════════════════════════════════════════
// دوال مساعدة للتاريخ والوقت
// ══════════════════════════════════════════════════════════════════════════════

function formatDate(ts) {
  if (!ts) return '';
  const d = new Date(ts < 1e10 ? ts * 1000 : ts);
  const today = new Date();
  const yesterday = new Date(today); yesterday.setDate(today.getDate() - 1);
  if (d.toDateString() === today.toDateString()) return 'اليوم';
  if (d.toDateString() === yesterday.toDateString()) return 'أمس';
  return d.toLocaleDateString('ar-SA', { year: 'numeric', month: 'short', day: 'numeric' });
}

function formatTime(ts) {
  if (!ts) return '';
  const d = new Date(ts < 1e10 ? ts * 1000 : ts);
  return d.toLocaleTimeString('ar-SA', { hour: '2-digit', minute: '2-digit', hour12: false });
}

function formatRelativeTime(ts) {
  if (!ts) return '';
  const d = new Date(ts < 1e10 ? ts * 1000 : ts);
  const now = new Date();
  const diffMs = now - d;
  const diffMins = Math.floor(diffMs / 60000);
  if (diffMins < 1) return 'الآن';
  if (diffMins < 60) return `${diffMins}د`;
  const diffHrs = Math.floor(diffMins / 60);
  if (diffHrs < 24) return `${diffHrs}س`;
  const diffDays = Math.floor(diffHrs / 24);
  if (diffDays < 7) return `${diffDays}ي`;
  return d.toLocaleDateString('ar-SA', { month: 'short', day: 'numeric' });
}

// ══════════════════════════════════════════════════════════════════════════════
// Toast (مشترك مع app.js — fallback إذا لم يكن showToast معرّفاً)
// ══════════════════════════════════════════════════════════════════════════════

function showToast(message, type = 'info', duration = 4500) {
  if (typeof window.showAppToast === 'function') {
    window.showAppToast(message, type, duration);
    return;
  }
  // fallback محلي
  let container = document.getElementById('toast-container');
  if (!container) {
    container = document.createElement('div');
    container.id = 'toast-container';
    document.body.appendChild(container);
  }
  const toast = document.createElement('div');
  toast.className = `toast-notif toast-${type}`;
  toast.innerHTML = `<span>${message}</span><button class="toast-close" onclick="this.parentElement.remove()">✕</button>`;
  container.appendChild(toast);
  setTimeout(() => toast.remove(), duration);
}

// ══════════════════════════════════════════════════════════════════════════════
// escapeHtml مشترك
// ══════════════════════════════════════════════════════════════════════════════

if (typeof escapeHtml === 'undefined') {
  function escapeHtml(str) {
    return (str || '').replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;').replace(/"/g, '&quot;');
  }
}

// ══════════════════════════════════════════════════════════════════════════════
// API helpers — بسيطة (تعتمد على api.js إذا كانت موجودة وإلا fallback)
// ══════════════════════════════════════════════════════════════════════════════

function apiGet(url) {
  if (typeof window.apiGet === 'function') return window.apiGet(url);
  return fetch(url).then(r => r.json());
}

function apiPost(url, data) {
  if (typeof window.apiPost === 'function') return window.apiPost(url, data);
  return fetch(url, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(data),
  }).then(r => r.json());
}


// ══════════════════════════════════════════════════════════════════════════════
// دوال التصدير العامة (Global Exports)
// ══════════════════════════════════════════════════════════════════════════════

window.initInboxTab = initInboxTab;
window.selectInboxBot = selectInboxBot;
window.openThread = openThread;
window.sendInboxReply = sendInboxReply;
window.backToConversations = backToConversations;
window.onInboxNewMessage = onInboxNewMessage;
window.openInboxWithTarget = async function(botName, targetUid, targetNick = '', targetAvatar = '') {
  if (typeof switchTab === 'function') switchTab('inbox');
  if (botName) await selectInboxBot(botName);
  if (targetUid) {
    openThread(targetUid, {
      target_uid: targetUid,
      target_nick: targetNick,
      target_avatar: targetAvatar,
      target_user_id: '',
    });
  }
};

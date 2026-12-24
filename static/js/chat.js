/**
 * Niko Party Dashboard - Chat & 1-on-1 Gifts Module
 * Handles RongCloud IM live direct messaging, target user search, follow, and private gifts.
 */

let chatComboState = {
  active: false,
  count: 0,
  duration: 3500,
  startTime: 0,
  animFrame: null
};

let chatConversationsState = {
  conversations: [],
  filterQuery: '',
};

function escapeHtml(str) {
  return (str || '').replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;');
}

async function initChatTab() {
  populateChatSenderBots();
  renderChatBotsList();
  if (!AppState.state.giftsCatalog || AppState.state.giftsCatalog.length === 0) {
    await loadGiftsCatalog();
  }
  if (window.loadLocalContacts && !AppState.state.contactsLoaded) {
    window.loadLocalContacts();
  }
  const select = document.getElementById('chat-sender-bot');
  if (select && select.value) {
    await loadChatConversations(select.value);
  }
}

function renderChatBotsList() {
  const container = document.getElementById('chat-bots-list');
  if (!container) return;

  const select = document.getElementById('chat-sender-bot');
  const currentBot = select ? select.value : '';
  const readyBots = (AppState.state.accounts || []).filter(a => a.enabled !== false);

  if (readyBots.length === 0) {
    container.innerHTML = '<div style="padding:1rem;color:var(--text-muted);font-size:0.8rem;text-align:center">لا توجد حسابات نشطة</div>';
    return;
  }

  container.innerHTML = readyBots.map(bot => {
    const isActive = bot.name === currentBot;
    const avatar = bot.head_img || bot.avatar || '';
    const avatarHtml = avatar
      ? `<img class="chat-bot-avatar" src="${escapeHtml(avatar)}" alt="" onerror="this.outerHTML='<div class=chat-bot-avatar style=display:flex;align-items:center;justify-content:center;>🤖</div>'">`
      : `<div class="chat-bot-avatar" style="display:flex;align-items:center;justify-content:center;">🤖</div>`;
    const isBotFemale = (bot.sex === 0 || bot.sex === '0' || bot.sex === 2 || bot.sex === '2' || bot.gender === 0 || bot.gender === 2 || bot.gender === 'female');
    const genderBadge = isBotFemale ? '<span style="color:#F472B6;font-size:0.75rem;margin-inline-end:3px;">👧</span>' : '<span style="color:#60A5FA;font-size:0.75rem;margin-inline-end:3px;">👦</span>';
    const coinsStr = Number(bot.coins || 0).toLocaleString();

    return `
      <div class="chat-bot-item${isActive ? ' active' : ''}" onclick="selectChatBot('${escapeHtml(bot.name)}')">
        ${avatarHtml}
        <div class="chat-bot-info">
          <div class="chat-bot-name">${genderBadge}${escapeHtml(bot.nickname || bot.name)}</div>
          <div class="chat-bot-gold">🪙 ${coinsStr}</div>
        </div>
      </div>
    `;
  }).join('');
}

function resetChatThreadPanel() {
  AppState.state.currentChatTarget = null;
  const profBox = document.getElementById('chat-target-profile');
  if (profBox) profBox.style.display = 'none';

  const emptyEl = document.getElementById('chat-target-empty');
  if (emptyEl) emptyEl.style.display = 'block';

  const stream = document.getElementById('chat-messages-stream');
  if (stream) stream.innerHTML = '';

  const inputUid = document.getElementById('chat-target-uid');
  if (inputUid) inputUid.value = '';

  const headerTitle = document.getElementById('chat-header-title');
  if (headerTitle) headerTitle.innerText = 'المحادثة المباشرة';

  const warnBox = document.getElementById('chat-gender-warning');
  if (warnBox) warnBox.style.display = 'none';

  if (typeof toggleGiftDrawer === 'function') {
    toggleGiftDrawer(false);
  }
}

async function sendRongReadReceipt(targetId, messageUId, timestamp) {
  if (typeof RongIMLib === 'undefined' || !AppState.state.imConnected || !targetId) return;
  const ts = Number(timestamp) || Date.now();
  const targetStr = String(targetId);
  const convType = (RongIMLib.ConversationType && RongIMLib.ConversationType.PRIVATE) ? RongIMLib.ConversationType.PRIVATE : 1;
  const conversation = {
    conversationType: convType,
    targetId: targetStr
  };

  // 1. sendReadReceiptMessage: لإشعار هاتف المرسل بأن الرسالة قُرئت ليظهر الصح الأخضر في التطبيق
  if (typeof RongIMLib.sendReadReceiptMessage === 'function') {
    try {
      if (messageUId) {
        await RongIMLib.sendReadReceiptMessage(targetStr, String(messageUId), ts);
      } else {
        await RongIMLib.sendReadReceiptMessage(targetStr, '', ts);
      }
    } catch (e1) {
      try {
        await RongIMLib.sendReadReceiptMessage(conversation, String(messageUId || ''), ts);
      } catch (e2) {}
    }
  }

  // 2. sendSyncReadStatusMessage: لمزامنة حالة القراءة عبر سيرفر RongCloud وباقي الأجهزة
  if (typeof RongIMLib.sendSyncReadStatusMessage === 'function') {
    try {
      await RongIMLib.sendSyncReadStatusMessage(conversation, String(ts));
    } catch (e) {
      try {
        await RongIMLib.sendSyncReadStatusMessage(conversation, ts);
      } catch (e2) {}
    }
  }

  // 3. clearMessagesUnreadStatus: تصفير عداد الرسائل غير المقروءة محلياً وفي السيرفر
  if (typeof RongIMLib.clearMessagesUnreadStatus === 'function') {
    try {
      await RongIMLib.clearMessagesUnreadStatus(convType, targetStr);
    } catch (e) {
      try {
        await RongIMLib.clearMessagesUnreadStatus(conversation);
      } catch (e2) {}
    }
  }
}

let _lastSelectedChatBot = null;

async function sendBotPresence(botName, online = 2) {
  if (!botName) return;
  try {
    await fetch('/api/chat/presence', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ bot: botName, online: online })
    });
  } catch (e) {
    // تجاهل أخطاء الشبكة غير الحرجة
  }
}

async function selectChatBot(botName) {
  const select = document.getElementById('chat-sender-bot');
  const prevBot = select ? select.value : '';
  if (prevBot !== botName) {
    if (select) select.value = botName;
    resetChatThreadPanel();
    _lastSelectedChatBot = botName;
    onChatSenderChange();
  }
  renderChatBotsList();
  await loadChatConversations(botName);
}

function populateChatSenderBots() {
  const select = document.getElementById('chat-sender-bot');
  if (!select) return;

  const readyBots = (AppState.state.accounts || []).filter(a => a.enabled);
  if (readyBots.length === 0) {
    select.innerHTML = '<option value="">لا توجد بوتات نشطة</option>';
    const goldEl = document.getElementById('chat-bot-gold');
    if (goldEl) goldEl.innerText = '0';
    _lastSelectedChatBot = null;
    return;
  }

  const currentVal = select.value || _lastSelectedChatBot;
  let targetBot = (currentVal && readyBots.some(b => b.name === currentVal)) ? currentVal : readyBots[0].name;

  // إعادة بناء الخيارات فقط إذا تغيرت قائمة البوتات أو الرصيد
  const newOptionsData = readyBots.map(bot => {
    const isBotFemale = (bot.sex === 0 || bot.sex === '0' || bot.sex === 2 || bot.sex === '2' || bot.gender === 0 || bot.gender === 2 || bot.gender === 'female');
    const genderLabel = isBotFemale ? '👧 أنثى' : '👦 ذكر';
    return {
      value: bot.name,
      text: `${bot.name} [${genderLabel}] (${bot.nickname || bot.name}) — 🪙 ${Number(bot.coins || 0).toLocaleString()}`
    };
  });

  const shouldRebuild = select.options.length !== newOptionsData.length ||
    newOptionsData.some((opt, idx) => !select.options[idx] || select.options[idx].value !== opt.value || select.options[idx].innerText !== opt.text);

  if (shouldRebuild) {
    select.innerHTML = '';
    newOptionsData.forEach(optData => {
      const opt = document.createElement('option');
      opt.value = optData.value;
      opt.innerText = optData.text;
      select.appendChild(opt);
    });
    select.value = targetBot;
  }

  // تحديث رصيد البوت المعروض
  const curBotObj = readyBots.find(b => b.name === targetBot);
  const goldEl = document.getElementById('chat-bot-gold');
  if (goldEl && curBotObj) {
    goldEl.innerText = Number(curBotObj.coins || 0).toLocaleString();
  }

  // لا نقوم باستدعاء onChatSenderChange إذا لم يتغير البوت المحدد
  if (_lastSelectedChatBot !== targetBot) {
    _lastSelectedChatBot = targetBot;
    onChatSenderChange();
  }
}

function onChatSenderChange() {
  const select = document.getElementById('chat-sender-bot');
  if (!select) return;
  const botName = select.value;
  if (!botName) return;

  // إعادة ضبط المحادثة فقط إذا تغير البوت الفعلي
  if (_lastSelectedChatBot && _lastSelectedChatBot !== botName) {
    resetChatThreadPanel();
  }
  _lastSelectedChatBot = botName;

  const bot = (AppState.state.accounts || []).find(b => b.name === botName);
  const goldEl = document.getElementById('chat-bot-gold');
  if (goldEl) {
    goldEl.innerText = bot ? Number(bot.coins || 0).toLocaleString() : '0';
  }
  renderChatBotsList();
  checkGenderCompatibility(AppState.state.currentChatTarget);
  connectRongIM(botName);
  loadChatConversations(botName);
}

async function connectRongIM(botName) {
  if (!botName) return;
  if (typeof RongIMLib === 'undefined') {
    console.warn('RongIMLib لم يتم تحميلها من CDN، يعمل الشات بوضع الـ API التلقائي');
    updateChatLiveBadge(false);
    return;
  }
  try {
    const data = await API.getImToken(botName);
    if (!data.success || !data.imToken) {
      console.warn('تعذر جلب imToken:', data.message);
      updateChatLiveBadge(false);
      return;
    }

    if (!AppState.state.imInitialized) {
      const area = (RongIMLib.AreaCode && RongIMLib.AreaCode.SG) ? RongIMLib.AreaCode.SG : 'SG';
      RongIMLib.init({
        appkey: data.appKey || '8brlm7uf8yil3',
        areaCode: area
      });

      RongIMLib.addEventListener(RongIMLib.Events.MESSAGES, (event) => {
        const msgs = event.messages || [];
        msgs.forEach(m => {
          const text = m.content && (m.content.content || m.content.text);
          if (text) {
            const senderUserId = String(m.senderUserId || '');
            const targetUser = AppState.state.currentChatTarget;
            const isFromTarget = targetUser && (
              String(targetUser.uid) === senderUserId ||
              String(targetUser.displayId) === senderUserId ||
              String(targetUser.userId) === senderUserId
            );
            if (isFromTarget && targetUser) {
              targetUser.rongId = senderUserId;
            }

            // إرسال إشعار القراءة فوراً لتحديث الصح الأخضر في هاتف المرسل
            sendRongReadReceipt(senderUserId, m.messageUId, m.sentTime);

            // إظهار الرسالة في الشات إذا كانت المحادثة مفتوحة حالياً مع هذا الحساب
            if (isFromTarget) {
              appendChatBubble('incoming', text, targetUser.localDisplayName || targetUser.nickname || `المستخدم #${senderUserId}`);
            }

            // حفظ الرسالة الواردة في SQLite فوراً لتظل باقية عند تحديث الصفحة
            const activeBot = AppState.state.currentImBot || (document.getElementById('chat-sender-bot')?.value);
            if (activeBot && senderUserId) {
              const knownContact = (typeof window.getLocalContactByUid === 'function') ? window.getLocalContactByUid(senderUserId) : null;
              const nick = isFromTarget
                ? (targetUser.nickname || targetUser.localDisplayName || `المستخدم #${senderUserId}`)
                : (knownContact ? (knownContact.local_name || knownContact.app_nickname) : `المستخدم #${senderUserId}`);
              const avatar = isFromTarget ? (targetUser.headImg || '') : (knownContact ? knownContact.app_avatar : '');

              fetch('/api/chat/inbox/receive', {
                method: 'POST',
                headers: { 'Content-Type': 'application/json' },
                body: JSON.stringify({
                  bot: activeBot,
                  direction: 'in',
                  from_uid: senderUserId,
                  from_nick: nick,
                  from_avatar: avatar,
                  content: text,
                  msg_type: 'text'
                })
              }).then(() => {
                loadChatConversations(activeBot);
              }).catch(e => console.warn('Failed to save incoming message:', e));
            }
          }
        });
      });

      RongIMLib.addEventListener(RongIMLib.Events.CONNECTED, () => {
        AppState.state.imConnected = true;
        console.log('✅ متصل بنظام المحادثات الفورية المباشرة (RongCloud IM)');
        updateChatLiveBadge(true);
      });

      RongIMLib.addEventListener(RongIMLib.Events.DISCONNECT, () => {
        AppState.state.imConnected = false;
        updateChatLiveBadge(false);
      });

      AppState.state.imInitialized = true;
    }

    if (AppState.state.currentImBot !== botName) {
      if (AppState.state.currentImBot && RongIMLib.disconnect) {
        try {
          await RongIMLib.disconnect();
        } catch (dErr) {
          console.warn('RongIM disconnect warning:', dErr);
        }
      }
      await RongIMLib.connect(data.imToken);
      AppState.state.currentImBot = botName;
      AppState.state.imConnected = true;
      updateChatLiveBadge(true);
      // إشعار السيرفر ببدء الجلسة لمرة واحدة تماماً كما يفعل تطبيق الهاتف في homeInitUserInfo
      sendBotPresence(botName, 2);
    }
  } catch (err) {
    console.error('RongIM error:', err);
    updateChatLiveBadge(false);
  }
}

function updateChatLiveBadge(connected) {
  const badge = document.getElementById('chat-im-status-badge');
  if (badge) {
    if (connected) {
      badge.innerHTML = '<span style="color: #10B981; font-size: 0.75rem; font-weight: 700;">● شات مباشر متصل (RongCloud)</span>';
    } else {
      badge.innerHTML = '<span style="color: var(--text-muted); font-size: 0.75rem;">○ اتصال الشات (وضع احتياطي)</span>';
    }
  }
}

function checkGenderCompatibility(user) {
  const warnBox = document.getElementById('chat-gender-warning');
  const warnText = document.getElementById('chat-gender-warning-text');
  const autoSwitchBtn = document.getElementById('btn-auto-switch-bot');

  if (!warnBox || !warnText) return;
  if (!user) {
    warnBox.style.display = 'none';
    return;
  }

  const senderBot = document.getElementById('chat-sender-bot') ? document.getElementById('chat-sender-bot').value : '';
  const bot = (AppState.state.accounts || []).find(b => b.name === senderBot);

  if (user.roomId || user.isFriend || user.isFollowed) {
    warnBox.style.display = 'none';
    if (autoSwitchBtn) autoSwitchBtn.style.display = 'none';
    return;
  }

  const targetIsFemale = (user.sex === 0 || user.sex === 2 || user.sex === '0' || user.sex === '2' || user.gender === 'female');
  const botIsFemale = bot ? (bot.sex === 0 || bot.sex === '0' || bot.sex === 2 || bot.sex === '2' || bot.gender === 0 || bot.gender === 2 || bot.gender === 'female') : false;

  if (targetIsFemale === botIsFemale) {
    const altAcc = (AppState.state.accounts || []).find(b => {
      if (!b.enabled) return false;
      const bFemale = (b.sex === 0 || b.sex === '0' || b.sex === 2 || b.sex === '2' || b.gender === 0 || b.gender === 2 || b.gender === 'female');
      return bFemale !== targetIsFemale;
    });
    warnBox.style.display = 'flex';
    warnBox.style.background = 'rgba(245, 158, 11, 0.12)';
    warnBox.style.borderColor = 'rgba(245, 158, 11, 0.4)';
    warnText.style.color = '#fbbf24';
    const targetStr = targetIsFemale ? 'أنثى 👧' : 'ذكر 👦';
    let msg = `💡 الحساب المستهدف [${targetStr}]. يمكنك الضغط على [➕ متابعة] لمتابعته، أو إرسال هدية للتواصل الفوري، أو استخدام حساب من الجنس الآخر.`;
    warnText.innerText = msg;
    if (autoSwitchBtn) {
      autoSwitchBtn.style.display = altAcc ? 'inline-block' : 'none';
      autoSwitchBtn.innerText = 'تبديل الحساب تلقائياً';
    }
  } else {
    warnBox.style.display = 'none';
  }
}

function autoSwitchToCompatibleBot() {
  const user = AppState.state.currentChatTarget;
  if (!user) return;
  const targetIsFemale = (user.sex === 0 || user.sex === 2 || user.sex === '0' || user.sex === '2' || user.gender === 'female');
  const altAcc = (AppState.state.accounts || []).find(b => {
    if (!b.enabled) return false;
    const bFemale = (b.sex === 0 || b.sex === '0' || b.sex === 2 || b.sex === '2' || b.gender === 0 || b.gender === 2 || b.gender === 'female');
    return bFemale !== targetIsFemale;
  });
  if (altAcc) {
    const select = document.getElementById('chat-sender-bot');
    if (select) {
      select.value = altAcc.name;
      onChatSenderChange();
      appendChatBubble('incoming', `🔄 تم التبديل إلى الحساب [${altAcc.nickname || altAcc.name}] المتوافق مع حساب المستهدف!`, 'النظام');
    }
  } else {
    alert('لا يوجد حالياً حساب مسجل من الجنس الآخر. يمكنك استخدام تسجيل سريع كزائر لإنشاء حساب جديد، أو إرسال هدية للمستهدف.');
  }
}

function updateFollowUI(isFollowed, isFriend) {
  const badge = document.getElementById('target-follow-badge');
  const btn = document.getElementById('btn-toggle-follow');
  if (!badge || !btn) return;

  if (isFriend) {
    badge.innerHTML = '<span style="color: #10b981;">🤝 أصدقاء متبادلون</span>';
    btn.innerHTML = '<span>✓</span> تتابعه';
    btn.className = 'btn btn-outline btn-sm';
  } else if (isFollowed) {
    badge.innerHTML = '<span style="color: var(--primary);">✓ تتابعه حالياً</span>';
    btn.innerHTML = '<span>✖</span> إلغاء المتابعة';
    btn.className = 'btn btn-outline btn-sm';
  } else {
    badge.innerHTML = '<span style="color: var(--text-muted);">غير متابع</span>';
    btn.innerHTML = '<span>➕</span> متابعة';
    btn.className = 'btn btn-primary btn-sm';
  }
}

async function toggleFollowTarget() {
  const user = AppState.state.currentChatTarget;
  if (!user) return;
  const select = document.getElementById('chat-sender-bot');
  const senderBot = select ? select.value : '';
  const isCurrentlyFollowed = !!user.isFollowed;
  const action = !isCurrentlyFollowed;

  const btn = document.getElementById('btn-toggle-follow');
  if (btn) {
    btn.disabled = true;
    btn.innerHTML = '<span class="spinner"></span>';
  }

  try {
    const data = await API.toggleFollow(user.userId, action, senderBot);
    if (data.success) {
      user.isFollowed = data.isFollowed;
      updateFollowUI(user.isFollowed, user.isFriend);
      const targetDisplayName = user.localDisplayName || user.nickname;
      const actMsg = user.isFollowed ? `تمت متابعة ${targetDisplayName} بنجاح!` : `تم إلغاء متابعة ${targetDisplayName}`;
      appendChatBubble('incoming', actMsg, 'حالة المتابعة');
      checkGenderCompatibility(user);
    } else {
      AppState.showToast('تعذر تغيير حالة المتابعة: ' + (data.message || ''), '⚠️', false);
    }
  } catch (err) {
    AppState.showToast('خطأ: ' + err, '❌', false);
  } finally {
    if (btn) btn.disabled = false;
  }
}

// ══════════════════════════════════════════════════════════════════════════════
// إدارة قائمة المحادثات وسجل الرسائل (Conversations & History Management)
// ══════════════════════════════════════════════════════════════════════════════

async function loadChatConversations(botName) {
  const container = document.getElementById('chat-convs-list');
  if (!container) return;
  if (!botName) {
    const select = document.getElementById('chat-sender-bot');
    botName = select ? select.value : '';
  }
  if (!botName) return;

  try {
    const data = await fetch(`/api/chat/inbox/conversations?bot=${encodeURIComponent(botName)}`).then(r => r.json());
    if (data.success) {
      chatConversationsState.conversations = data.conversations || [];

      // مزامنة أي محادثات موجودة في سيرفر RongCloud ولم تسجل بعد في قاعدة SQLite
      if (typeof RongIMLib !== 'undefined' && AppState.state.imConnected && typeof RongIMLib.getConversationList === 'function') {
        try {
          const rcList = await RongIMLib.getConversationList();
          if (Array.isArray(rcList) && rcList.length > 0) {
            const existingUids = new Set(chatConversationsState.conversations.map(c => String(c.target_uid)));
            let addedAny = false;
            for (const rcConv of rcList) {
              const rcUid = String(rcConv.targetId || '');
              if (rcUid && !existingUids.has(rcUid)) {
                const latestMsg = rcConv.latestMessage || {};
                const lastContent = (latestMsg.content && (latestMsg.content.content || latestMsg.content.text)) || 'محادثة سابقة';
                const lastAt = latestMsg.sentTime ? (latestMsg.sentTime / 1000) : (Date.now() / 1000);
                const knownContact = (typeof window.getLocalContactByUid === 'function') ? window.getLocalContactByUid(rcUid) : null;
                chatConversationsState.conversations.push({
                  target_uid: rcUid,
                  target_user_id: '',
                  target_nick: knownContact ? (knownContact.local_name || knownContact.app_nickname) : `المستخدم #${rcUid}`,
                  target_avatar: knownContact ? knownContact.app_avatar : '',
                  last_content: lastContent,
                  last_msg_type: 'text',
                  last_direction: 'in',
                  last_at: lastAt,
                  unread_count: rcConv.unreadMessageCount || 0
                });
                existingUids.add(rcUid);
                addedAny = true;
              }
            }
            if (addedAny) {
              chatConversationsState.conversations.sort((a, b) => (b.last_at || 0) - (a.last_at || 0));
            }
          }
        } catch (rcErr) {
          // تجاهل أخطاء مزامنة السوكت غير الحرجة
        }
      }

      renderChatConversations();
      updateChatTabBadge(data.total_unread || 0);
    } else {
      container.innerHTML = '<div style="padding:1rem;color:var(--text-muted);font-size:0.8rem;text-align:center">تعذر تحميل المحادثات</div>';
    }
  } catch (err) {
    console.error('loadChatConversations error:', err);
    container.innerHTML = '<div style="padding:1rem;color:var(--text-muted);font-size:0.8rem;text-align:center">لا توجد محادثات سابقة</div>';
  }
}

function filterChatConversations(query) {
  chatConversationsState.filterQuery = (query || '').trim().toLowerCase();
  renderChatConversations();
}

function renderChatConversations() {
  const container = document.getElementById('chat-convs-list');
  if (!container) return;

  let list = chatConversationsState.conversations || [];
  if (chatConversationsState.filterQuery) {
    const q = chatConversationsState.filterQuery;
    list = list.filter(c =>
      (c.target_nick || '').toLowerCase().includes(q) ||
      (c.target_uid || '').includes(q)
    );
  }

  if (list.length === 0) {
    container.innerHTML = `
      <div style="padding:2rem 1rem;color:var(--text-muted);font-size:0.82rem;text-align:center;opacity:0.7">
        لا توجد محادثات سابقة.<br><small>أدخل رقم UID في المربع أعلاه لبدء محادثة جديدة</small>
      </div>`;
    return;
  }

  const currentTarget = AppState.state.currentChatTarget;
  const activeUid = currentTarget ? String(currentTarget.displayId || currentTarget.uid || currentTarget.userId || '') : '';

  container.innerHTML = list.map(conv => {
    const isActive = String(conv.target_uid) === activeUid;
    const avatar = conv.target_avatar || '';
    const nick = conv.target_nick || conv.target_uid || 'مستخدم';
    const unread = conv.unread_count || 0;
    const lastContent = (conv.last_content || '').slice(0, 36) + ((conv.last_content || '').length > 36 ? '…' : '');
    const isOut = conv.last_direction === 'out';
    const timeStr = conv.last_at ? formatRelativeTime(conv.last_at) : '';

    const avatarHtml = avatar
      ? `<img class="conv-avatar" src="${escapeHtml(avatar)}" alt="" onerror="this.outerHTML='<div class=conv-avatar>👤</div>'">`
      : `<div class="conv-avatar">👤</div>`;

    return `
      <div class="conv-item${isActive ? ' active' : ''}" onclick='openConversationFromList("${escapeHtml(conv.target_uid)}", ${JSON.stringify(conv).replace(/'/g, "&#39;")})'>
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
        ${unread > 0 ? `<span class="conv-unread-count">${unread}</span>` : ''}
      </div>
    `;
  }).join('');
}

async function openConversationFromList(targetUid, convData) {
  const inputUid = document.getElementById('chat-target-uid');
  if (inputUid) inputUid.value = targetUid;

  const senderBot = document.getElementById('chat-sender-bot')?.value;
  const user = {
    displayId: targetUid,
    uid: targetUid,
    userId: convData.target_user_id || '',
    nickname: convData.target_nick || `المستخدم #${targetUid}`,
    headImg: convData.target_avatar || '',
    level: 1,
    sex: (convData.target_sex != null && convData.target_sex !== undefined) ? convData.target_sex : null,
  };
  AppState.state.currentChatTarget = user;
  renderTargetProfile(user);
  await loadTargetChatHistory(user);

  // إرسال إشعار قراءة لـ RongCloud لتحديث الصح الأخضر في هاتف المستخدم فور فتح المحادثة
  sendRongReadReceipt(targetUid, null, Date.now());

  try {
    fetch('/api/chat/inbox/mark_read', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ bot: senderBot, uid: targetUid })
    });
    convData.unread_count = 0;
    renderChatConversations();
  } catch {}

  // دائماً جلب بيانات كاملة للمستخدم لضمان صحة الجنس والملف الشخصي
  API.searchUser(targetUid, senderBot).then(res => {
    if (res && res.success && res.user) {
      Object.assign(user, res.user);
      renderTargetProfile(user);
      checkGenderCompatibility(user);
      convData.target_nick = user.nickname;
      convData.target_avatar = user.headImg;
      convData.target_user_id = user.userId;
      convData.target_sex = user.sex ?? 1;  // احفظ الجنس في بيانات المحادثة
      renderChatConversations();
    }
  }).catch(() => {});
}

async function loadTargetChatHistory(user) {
  const senderBot = document.getElementById('chat-sender-bot')?.value;
  const targetUid = String(user.displayId || user.uid || '');
  if (!senderBot || !targetUid) return;

  const stream = document.getElementById('chat-messages-stream');
  if (!stream) return;

  try {
    const res = await fetch(`/api/chat/inbox/messages?bot=${encodeURIComponent(senderBot)}&uid=${encodeURIComponent(targetUid)}&limit=60`);
    const data = await res.json();
    if (data.success && data.messages && data.messages.length > 0) {
      stream.innerHTML = '';
      let lastDate = '';
      data.messages.forEach(msg => {
        const isOut = msg.direction === 'out';
        const senderLabel = isOut ? 'أنت' : (user.localDisplayName || user.nickname || targetUid);

        // Date divider
        const msgDate = msg.created_at ? formatDate(msg.created_at) : '';
        if (msgDate && msgDate !== lastDate) {
          const div = document.createElement('div');
          div.className = 'msg-date-divider';
          div.textContent = msgDate;
          stream.appendChild(div);
          lastDate = msgDate;
        }

        if (msg.msg_type === 'gift') {
          appendChatBubble('gift-bubble', `🎁 ${msg.content}`, senderLabel);
        } else if (msg.msg_type === 'greet') {
          appendChatBubble('incoming', `👋 ${msg.content}`, senderLabel);
        } else {
          appendChatBubble(isOut ? 'outgoing' : 'incoming', msg.content, senderLabel);
        }
      });
      stream.scrollTop = stream.scrollHeight;
    } else {
      stream.innerHTML = '<div style="text-align:center;padding:3rem;color:var(--text-muted);font-size:0.85rem;">👋 لا توجد رسائل سابقة. ابدأ المحادثة أو أرسل هدية فوراً من لوحة الهدايا بالأسفل!</div>';
    }
  } catch (err) {
    console.warn('Failed to load chat history:', err);
  }
}

function toggleGiftDrawer(forceState = null) {
  const drawer = document.getElementById('chat-gift-drawer');
  const arrow = document.getElementById('gift-toggle-arrow');
  const btn = document.getElementById('btn-toggle-gift-tray');
  if (!drawer) return;
  const isHidden = drawer.style.display === 'none' || drawer.classList.contains('collapsed');
  const nextState = forceState !== null ? forceState : isHidden;
  if (nextState) {
    drawer.style.display = 'block';
    drawer.classList.remove('collapsed');
    if (arrow) arrow.textContent = '▼';
    if (btn) btn.classList.add('active');
  } else {
    drawer.style.display = 'none';
    drawer.classList.add('collapsed');
    if (arrow) arrow.textContent = '▲';
    if (btn) btn.classList.remove('active');
  }
}

function formatDate(ts) {
  if (!ts) return '';
  const d = new Date(ts < 1e10 ? ts * 1000 : ts);
  const today = new Date();
  const yesterday = new Date(today); yesterday.setDate(today.getDate() - 1);
  if (d.toDateString() === today.toDateString()) return 'اليوم';
  if (d.toDateString() === yesterday.toDateString()) return 'أمس';
  return d.toLocaleDateString('ar-SA', { year: 'numeric', month: 'short', day: 'numeric' });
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

function updateChatTabBadge(count) {
  const badge = document.getElementById('chat-tab-badge');
  if (!badge) return;
  if (count > 0) {
    badge.textContent = count > 99 ? '99+' : count;
    badge.style.display = 'inline';
  } else {
    badge.style.display = 'none';
  }
}

async function searchTargetUser() {
  const input = document.getElementById('chat-target-uid');
  const displayId = (input.value || '').trim();
  const btn = document.getElementById('btn-search-target');
  const senderBot = document.getElementById('chat-sender-bot').value;

  if (!displayId) {
    AppState.showToast('يرجى إدخال رقم الحساب أو الـ UID المستهدف أولاً', '⚠️', false);
    return;
  }

  btn.disabled = true;
  btn.innerHTML = '<span class="spinner"></span>';

  try {
    const data = await API.searchUser(displayId, senderBot);
    if (data.success && data.user) {
      AppState.state.currentChatTarget = data.user;
      renderTargetProfile(data.user);
      await loadTargetChatHistory(data.user);

      // إضافة الحساب إلى قائمة المحادثات فوراً
      const uid = String(data.user.displayId || data.user.uid || '');
      if (uid && !chatConversationsState.conversations.some(c => String(c.target_uid) === uid)) {
        chatConversationsState.conversations.unshift({
          target_uid: uid,
          target_user_id: data.user.userId || '',
          target_nick: data.user.nickname || '',
          target_avatar: data.user.headImg || '',
          unread_count: 0,
          last_content: 'محادثة نشطة',
          last_direction: 'out',
          last_at: Date.now() / 1000,
        });
        renderChatConversations();
      }
    } else {
      AppState.showToast('تعذر العثور على الحساب: ' + (data.message || 'رقم غير صحيح'), '⚠️', false);
      const prof = document.getElementById('chat-target-profile');
      const empty = document.getElementById('chat-target-empty');
      if (prof) prof.style.display = 'none';
      if (empty) empty.style.display = 'block';
      AppState.state.currentChatTarget = null;
    }
  } catch (err) {
    AppState.showToast('خطأ أثناء البحث: ' + err, '❌', false);
  } finally {
    btn.disabled = false;
    btn.innerHTML = '<span>🔍</span> بحث';
  }
}

function updateLocalContactSaveButton(user) {
  const button = document.getElementById('btn-save-local-contact');
  if (!button) return;

  const existing = typeof window.findLocalContactForTarget === 'function'
    ? window.findLocalContactForTarget(user)
    : null;
  if (existing) {
    button.innerHTML = '<span>✓</span> محفوظ محلياً';
    button.classList.add('is-saved');
    button.title = 'تعديل الاسم المحلي أو الملاحظة';
  } else {
    button.innerHTML = '<span>📇</span> حفظ في جهات الاتصال';
    button.classList.remove('is-saved');
    button.title = 'حفظ الحساب في دفتر جهات الاتصال المحلي';
  }
}

function applyLocalContactLabelToChatTarget(user) {
  if (!user) return;

  const appNickname = String(user.nickname || '').trim();
  const contact = typeof window.findLocalContactForTarget === 'function'
    ? window.findLocalContactForTarget(user)
    : null;
  const localName = contact && String(contact.local_name || '').trim();
  const displayName = localName || appNickname || String(user.displayId || user.uid || 'مستخدم');
  user.localDisplayName = displayName;

  const nameEl = document.getElementById('target-name');
  if (nameEl) nameEl.innerText = displayName;

  const appNameEl = document.getElementById('target-app-name');
  if (appNameEl) {
    if (localName && appNickname && appNickname !== localName) {
      appNameEl.innerText = `الاسم في التطبيق: ${appNickname}`;
      appNameEl.style.display = 'block';
    } else {
      appNameEl.innerText = '';
      appNameEl.style.display = 'none';
    }
  }

  const roomHeader = user.roomId ? ` [غرفة #${user.roomId}]` : '';
  const headerTitle = document.getElementById('chat-header-title');
  if (headerTitle) {
    headerTitle.innerText = `المحادثة مع: ${displayName} (ID: ${user.displayId || user.uid})${roomHeader}`;
  }

  updateLocalContactSaveButton(user);
}

function openCurrentTargetContactForm() {
  const user = AppState.state.currentChatTarget;
  if (!user) {
    AppState.showToast('ابحث عن الحساب أولاً ثم احفظه في جهات الاتصال', '⚠️', false);
    return;
  }
  if (typeof window.openLocalContactModalForTarget === 'function') {
    window.openLocalContactModalForTarget(user);
  }
}

function renderTargetProfile(user) {
  const emptyEl = document.getElementById('chat-target-empty');
  const profBox = document.getElementById('chat-target-profile');
  if (emptyEl) emptyEl.style.display = 'none';
  if (profBox) profBox.style.display = 'flex';

  document.getElementById('target-display-id').innerText = `ID: ${user.displayId || user.uid}`;
  document.getElementById('target-level').innerText = `Lv.${user.level || 1}`;
  const isTargetUserFemale = (user.sex === 0 || user.sex === 2 || user.sex === '0' || user.sex === '2' || user.gender === 'female');
  document.getElementById('target-gender').innerText = isTargetUserFemale ? 'أنثى 👧' : 'ذكر 👦';

  const roomStatusEl = document.getElementById('target-room-status');
  const roomIdEl = document.getElementById('target-room-id');
  if (roomStatusEl && roomIdEl) {
    if (user.roomId) {
      roomIdEl.innerText = `#${user.roomId} ${user.roomTitle ? '(' + user.roomTitle + ')' : ''}`;
      roomStatusEl.style.display = 'block';
    } else {
      roomStatusEl.style.display = 'none';
    }
  }

  const avatarBox = document.getElementById('target-avatar-container');
  if (avatarBox) {
    avatarBox.innerHTML = '';
    if (user.headImg) {
      const image = document.createElement('img');
      image.src = user.headImg;
      image.alt = user.nickname || 'صورة الحساب';
      image.style.width = '100%';
      image.style.height = '100%';
      image.style.borderRadius = '50%';
      image.style.objectFit = 'cover';
      image.addEventListener('error', () => {
        avatarBox.textContent = '👤';
      });
      avatarBox.appendChild(image);
    } else {
      avatarBox.textContent = '👤';
    }
  }

  applyLocalContactLabelToChatTarget(user);
  appendChatBubble('incoming', `مرحباً بك! يمكنك الآن التحدث مباشرة مع ${user.localDisplayName || user.nickname} أو إرسال الهدايا إليه من لوحة التحكم.`);
  updateFollowUI(user.isFollowed, user.isFriend);
  checkGenderCompatibility(user);
}

async function loadGiftsCatalog() {
  try {
    const data = await API.getGifts();
    if (data.success && data.gifts) {
      AppState.state.giftsCatalog = data.gifts;
      renderGiftsGrid(data.gifts);
      if (window.renderRoomGiftsGrid) window.renderRoomGiftsGrid(data.gifts);
    }
  } catch (err) {
    console.error('Error fetching gifts:', err);
  }
}

function renderGiftsGrid(gifts) {
  const grid = document.getElementById('gifts-grid');
  if (!grid) return;
  grid.innerHTML = '';

  gifts.forEach((g, idx) => {
    const item = document.createElement('div');
    item.className = 'gift-item-card' + (idx === 0 ? ' selected' : '');
    item.id = `gift-card-${g.id}`;
    item.onclick = () => selectGift(g);

    const isImg = g.icon && (g.icon.startsWith('http://') || g.icon.startsWith('https://'));
    const iconHtml = isImg
      ? `<img src="${g.icon}" alt="${g.name}" onerror="this.outerHTML='🎁'">`
      : `<span>${g.icon || '🎁'}</span>`;

    item.innerHTML = `
      <div class="gift-icon-box">${iconHtml}</div>
      <div class="gift-title-text" title="${g.name}">${g.name}</div>
      <div class="gift-price-badge">🪙 ${Number(g.price).toLocaleString()}</div>
    `;
    grid.appendChild(item);

    if (idx === 0) {
      selectGift(g);
    }
  });
}

function selectGift(gift) {
  AppState.state.selectedChatGift = gift;
  AppState.state.selectedGift = gift; // fallback
  document.querySelectorAll('#gifts-grid .gift-item-card').forEach(c => c.classList.remove('selected'));
  const activeCard = document.getElementById(`gift-card-${gift.id}`);
  if (activeCard) activeCard.classList.add('selected');

  updateGiftCostDisplay();
}

function setGiftMultiplier(num, btn) {
  AppState.state.chatGiftMultiplier = num;
  AppState.state.giftMultiplier = num; // fallback
  document.querySelectorAll('#tab-chat .gift-multiplier-btn').forEach(b => b.classList.remove('active'));
  if (btn) btn.classList.add('active');
  updateGiftCostDisplay();
}

function updateGiftCostDisplay() {
  const titleEl = document.getElementById('selected-gift-title');
  const costEl = document.getElementById('selected-gift-cost');
  if (!titleEl || !costEl) return;

  const gift = AppState.state.selectedChatGift || AppState.state.selectedGift;
  if (!gift) {
    titleEl.innerText = 'لم يتم الاختيار';
    costEl.innerText = '(0 عملة)';
    return;
  }

  const mult = AppState.state.chatGiftMultiplier || AppState.state.giftMultiplier || 1;
  const total = (gift.price || 10) * mult;
  titleEl.innerText = `${gift.name} × ${mult}`;
  costEl.innerText = `(${Number(total).toLocaleString()} عملة ذهبية 🪙)`;
}

async function sendChatMessage() {
  const input = document.getElementById('chat-input-text');
  const text = (input.value || '').trim();
  const senderBot = document.getElementById('chat-sender-bot').value;
  const targetUser = AppState.state.currentChatTarget;

  if (!text) return;
  if (!targetUser) {
    AppState.showToast('يرجى البحث عن الحساب المستهدف وتحديده أولاً', '⚠️', false);
    document.getElementById('chat-target-uid').focus();
    return;
  }

  const curBot = (AppState.state.accounts || []).find(b => b.name === senderBot);
  const senderNick = curBot ? (curBot.nickname || curBot.name) : senderBot;

  const btn = document.getElementById('btn-send-chat');
  if (btn) {
    btn.disabled = true;
    btn.innerHTML = '<span class="spinner"></span>';
  }

  try {
    let sentOk = false;
    let errMsg = '';

    if (targetUser.roomId) {
      const data = await API.sendRoomMsg({
        bot: senderBot,
        room_id: targetUser.roomId,
        content: text
      });
      sentOk = data.success;
      if (!sentOk) errMsg = data.message;
    }

    let imSent = false;
    if (typeof RongIMLib !== 'undefined') {
      if (!AppState.state.imConnected) {
        await connectRongIM(senderBot);
      }
      if (AppState.state.imConnected) {
        try {
          // في نظام RongCloud لنايسو، معرّف المحادثة هو الـ UID الرقمي للمستلم
          const targetRongId = String(targetUser.rongId || targetUser.uid || targetUser.displayId || targetUser.userId);
          const conversation = {
            conversationType: (RongIMLib.ConversationType && RongIMLib.ConversationType.PRIVATE) ? RongIMLib.ConversationType.PRIVATE : 1,
            targetId: targetRongId
          };

          const extraData = {
            packageAppId: "com.niko.party",
            senderAppId: curBot.app_id || "d11e50d1-a444-4d10-a215-e7e7bb25fda1",
            senderUserId: curBot.user_id || "",
            targetAppId: targetUser.appId || "d11e50d1-a444-4d10-a215-e7e7bb25fda1",
            targetUserId: targetUser.userId || "",
            appKey: "8brlm7uf8yil3",
            handleCallbackFlag: true,
            underReviewFlag: 0,
            checkAdsFlag: true,
            payChatMessageType: 1
          };

          let msgPayload;
          if (typeof RongIMLib.TextMessage === 'function') {
            msgPayload = new RongIMLib.TextMessage({
              content: text,
              extra: JSON.stringify(extraData)
            });
          } else {
            msgPayload = {
              messageType: 'RC:TxtMsg',
              content: {
                content: text,
                extra: JSON.stringify(extraData)
              }
            };
          }

          const sendRes = await RongIMLib.sendMessage(conversation, msgPayload);
          if (sendRes && (sendRes.code === 0 || sendRes.code === undefined || (RongIMLib.ErrorCode && sendRes.code === RongIMLib.ErrorCode.SUCCESS))) {
            imSent = true;
            sentOk = true;

            // إرسال إشعار قراءة متبادل لـ RongCloud
            sendRongReadReceipt(targetRongId, null, Date.now());

            // حفظ الرسالة الصادرة في SQLite فوراً لتبقى عند التحديث
            const targetUidStr = String(targetUser.displayId || targetUser.uid || targetUser.userId);
            fetch('/api/chat/inbox/receive', {
              method: 'POST',
              headers: { 'Content-Type': 'application/json' },
              body: JSON.stringify({
                bot: senderBot,
                direction: 'out',
                from_uid: targetUidStr,
                from_user_id: targetUser.userId || '',
                from_nick: targetUser.localDisplayName || targetUser.nickname || '',
                from_avatar: targetUser.headImg || '',
                content: text,
                msg_type: 'text'
              })
            }).then(() => {
              if (typeof loadChatConversations === 'function') {
                loadChatConversations(senderBot);
              }
            }).catch(e => console.warn('Failed to save outgoing im message:', e));
          } else if (sendRes && sendRes.code) {
            console.warn('RongCloud returned error code:', sendRes.code);
            throw new Error(`كود خطأ RongCloud: ${sendRes.code}`);
          } else {
            imSent = true;
            sentOk = true;
          }
        } catch (imErr) {
          console.warn('RongCloud direct send error:', imErr);
          if (!targetUser.roomId) errMsg = 'خطأ الشات: ' + (imErr.message || imErr);
        }
      }
    }

    if (!sentOk && !imSent && !targetUser.roomId) {
      const data = await API.sendChatMessage(senderBot, targetUser.userId, text);
      sentOk = data.success;
      if (!sentOk) errMsg = data.message;
    }

    if (sentOk || imSent) {
      appendChatBubble('outgoing', text, `من: ${senderNick}`);
      input.value = '';
      input.focus();
      if (typeof loadChatConversations === 'function') {
        loadChatConversations(senderBot);
      }
    } else {
      appendChatBubble('incoming', `⚠️ ${errMsg || 'فشل إرسال الرسالة'}`, 'تنبيه النظام');
      AppState.showToast(errMsg || 'فشل إرسال الرسالة', '⚠️', false);
    }
  } catch (err) {
    AppState.showToast('خطأ أثناء إرسال الرسالة: ' + err, '❌', false);
  } finally {
    if (btn) {
      btn.disabled = false;
      btn.innerHTML = '<span>🚀</span> إرسال';
    }
  }
}

async function sendGreetMessage() {
  AppState.showToast('تم إلغاء ميزة إلقاء التحية', 'ℹ️', false);
}

function startChatCombo() {
  const comboBtn = document.getElementById('btn-chat-combo');
  const countEl = document.getElementById('chat-combo-multiplier');
  if (!comboBtn || !countEl) return;

  chatComboState.active = true;
  chatComboState.count++;
  countEl.innerText = `×${chatComboState.count}`;
  comboBtn.style.display = 'inline-flex';

  comboBtn.classList.remove('bouncing');
  void comboBtn.offsetWidth;
  comboBtn.classList.add('bouncing');

  if (chatComboState.animFrame) cancelAnimationFrame(chatComboState.animFrame);
  chatComboState.startTime = Date.now();

  function updateProgress() {
    const elapsed = Date.now() - chatComboState.startTime;
    const remaining = Math.max(0, chatComboState.duration - elapsed);
    const fraction = remaining / chatComboState.duration;
    const bar = document.getElementById('chat-combo-bar');
    if (bar) bar.style.width = `${fraction * 100}%`;

    if (remaining > 0) {
      chatComboState.animFrame = requestAnimationFrame(updateProgress);
    } else {
      endChatCombo();
    }
  }
  chatComboState.animFrame = requestAnimationFrame(updateProgress);
}

function endChatCombo() {
  if (chatComboState.animFrame) cancelAnimationFrame(chatComboState.animFrame);
  chatComboState.active = false;
  chatComboState.count = 0;
  const comboBtn = document.getElementById('btn-chat-combo');
  if (comboBtn) comboBtn.style.display = 'none';
  const sendBtn = document.getElementById('btn-send-gift');
  if (sendBtn) sendBtn.style.display = 'inline-block';
}

function onChatComboClick() {
  if (!chatComboState.active) return;
  const comboBtn = document.getElementById('btn-chat-combo');
  if (comboBtn) {
    comboBtn.classList.remove('bouncing');
    void comboBtn.offsetWidth;
    comboBtn.classList.add('bouncing');
  }
  submitSendGift(true);
}

async function submitSendGift(isCombo = false) {
  const senderBot = document.getElementById('chat-sender-bot').value;
  const targetUser = AppState.state.currentChatTarget;
  const gift = AppState.state.selectedChatGift || AppState.state.selectedGift;
  const mult = AppState.state.chatGiftMultiplier || AppState.state.giftMultiplier || 1;

  if (!targetUser) {
    AppState.showToast('يرجى البحث عن الحساب المستهدف وتحديده أولاً', '⚠️', false);
    document.getElementById('chat-target-uid').focus();
    return;
  }

  if (!gift) {
    AppState.showToast('يرجى اختيار الهدية من الكتالوج أولاً', '⚠️', false);
    return;
  }

  const btn = document.getElementById('btn-send-gift');
  if (!isCombo && btn) {
    btn.disabled = true;
    btn.innerHTML = '<span class="spinner"></span> جاري الإرسال...';
  }

  try {
    const data = await API.sendGift({
      bot: senderBot,
      target_user_id: targetUser.userId,
      target_app_id: targetUser.appId,
      target_uid: targetUser.displayId || targetUser.uid,
      target_name: targetUser.nickname,
      goods_id: gift.id,
      goods_name: gift.name,
      goods_num: mult,
      price: gift.price,
      room_id: targetUser.roomId || ''
    });

    if (data.success) {
      startChatCombo();
      const curBot = (AppState.state.accounts || []).find(b => b.name === senderBot);
      const senderNick = curBot ? (curBot.nickname || curBot.name) : senderBot;
      const comboLabel = chatComboState.count > 1 ? ` (كومبو ×${chatComboState.count}) 🔥` : '';
      const targetDisplayName = targetUser.localDisplayName || targetUser.nickname;
      appendChatBubble('gift-bubble', `🎁 أرسل [${senderNick}] هدية [${gift.name} × ${mult}]${comboLabel} إلى ${targetDisplayName}! 🎉`);
      AppState.showToast(`تم إرسال ${gift.name} (×${mult}) إلى [${targetDisplayName}]${comboLabel}`, '🎁', true);

      if (data.new_coins !== undefined && data.new_coins !== null) {
        const goldEl = document.getElementById('chat-bot-gold');
        if (goldEl) goldEl.innerText = Number(data.new_coins).toLocaleString();
        AppState.updateAccountCoins(senderBot, data.new_coins);
        if (window.populateChatSenderBots) window.populateChatSenderBots();
        if (window.renderChatBotsList) window.renderChatBotsList();
      }
      if (typeof loadChatConversations === 'function') {
        loadChatConversations(senderBot);
      }
      if (window.fetchStats) window.fetchStats();
    } else {
      appendChatBubble('incoming', `⚠️ ${data.message || 'فشل إرسال الهدية'}`, 'تنبيه النظام');
      AppState.showToast(data.message || 'فشل إرسال الهدية', '❌', false);
      endChatCombo();
    }
  } catch (err) {
    AppState.showToast('خطأ في إرسال الهدية: ' + err, '❌', false);
    endChatCombo();
  } finally {
    if (!isCombo && btn) {
      btn.disabled = false;
      btn.innerHTML = '<span>🎁</span> إرسال الهدية الآن';
    }
  }
}

const _recentChatBubbles = new Set();
function appendChatBubble(type, text, meta) {
  const stream = document.getElementById('chat-messages-stream');
  if (!stream) return;

  // منع تكرار نفس الفقاعة في حال وصولها متزامنة عبر RongCloud و WebSocket
  const dedupeKey = `${type}:${String(text).slice(0, 100)}`;
  if (_recentChatBubbles.has(dedupeKey)) return;
  _recentChatBubbles.add(dedupeKey);
  setTimeout(() => _recentChatBubbles.delete(dedupeKey), 3000);

  const timeStr = new Date().toLocaleTimeString('ar-SA', { hour: '2-digit', minute: '2-digit' });

  const bubble = document.createElement('div');
  bubble.className = `chat-bubble ${type}`;

  bubble.innerHTML = `
    <div>${escapeHtml(text)}</div>
    <div class="chat-bubble-meta">
      ${meta ? `<span>${escapeHtml(meta)}</span> • ` : ''}
      <span>${timeStr}</span>
    </div>
  `;

  stream.appendChild(bubble);
  stream.scrollTop = stream.scrollHeight;
}

function clearChatMessages() {
  const stream = document.getElementById('chat-messages-stream');
  if (stream) {
    stream.innerHTML = '<div style="text-align: center; color: var(--text-muted); margin-top: 4rem; font-size: 0.9rem;">تم مسح المحادثة من الشاشة. اكتب رسالة جديدة للمتابعة.</div>';
  }
}

// مزامنة رصيد البوت في واجهة الدردشة فور تحديثه
AppState.on('accountBalanceUpdated', ({ bot, coins }) => {
  const select = document.getElementById('chat-sender-bot');
  if (select && select.value === bot) {
    const goldEl = document.getElementById('chat-bot-gold');
    if (goldEl) goldEl.innerText = `🪙 ${Number(coins || 0).toLocaleString()} عملة`;
  }
});

// Global Exports
window.initChatTab = initChatTab;
window.populateChatSenderBots = populateChatSenderBots;
window.onChatSenderChange = onChatSenderChange;
window.connectRongIM = connectRongIM;
window.checkGenderCompatibility = checkGenderCompatibility;
window.autoSwitchToCompatibleBot = autoSwitchToCompatibleBot;
window.updateFollowUI = updateFollowUI;
window.toggleFollowTarget = toggleFollowTarget;
window.searchTargetUser = searchTargetUser;
window.renderTargetProfile = renderTargetProfile;
window.applyLocalContactLabelToChatTarget = applyLocalContactLabelToChatTarget;
window.updateLocalContactSaveButton = updateLocalContactSaveButton;
window.openCurrentTargetContactForm = openCurrentTargetContactForm;
window.loadGiftsCatalog = loadGiftsCatalog;
window.renderGiftsGrid = renderGiftsGrid;
window.selectGift = selectGift;
window.setGiftMultiplier = setGiftMultiplier;
window.updateGiftCostDisplay = updateGiftCostDisplay;
window.sendChatMessage = sendChatMessage;
window.sendGreetMessage = sendGreetMessage;
window.onChatComboClick = onChatComboClick;
window.submitSendGift = submitSendGift;
window.appendChatBubble = appendChatBubble;
window.clearChatMessages = clearChatMessages;
window.escapeHtml = escapeHtml;
window.selectChatBot = selectChatBot;
window.renderChatBotsList = renderChatBotsList;
window.loadChatConversations = loadChatConversations;
window.filterChatConversations = filterChatConversations;
window.openConversationFromList = openConversationFromList;
window.loadTargetChatHistory = loadTargetChatHistory;
window.toggleGiftDrawer = toggleGiftDrawer;
window.updateChatTabBadge = updateChatTabBadge;

function jumpToInboxFromTarget() {
  const target = AppState.state.currentChatTarget;
  if (!target) return;
  const uid = String(target.displayId || target.userId || '').trim();
  const input = document.getElementById('chat-target-uid');
  if (input) input.value = uid;
  if (typeof searchTargetUser === 'function') searchTargetUser();
}

window.jumpToInboxFromTarget = jumpToInboxFromTarget;

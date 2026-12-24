/**
 * Niko Party Dashboard - Bots Management Module
 */

function renderBots(accounts) {
  const container = document.getElementById('bots-container');
  const loader = document.getElementById('bots-loading');
  if (!container) return;

  if (!accounts || accounts.length === 0) {
    if (loader) {
      loader.innerHTML = '<div style="color: var(--text-muted);">لا يوجد أي حسابات مسجلة بعد. استخدم تبويب تسجيل حساب جديد لإضافة بوتات!</div>';
      loader.style.display = 'block';
    }
    container.style.display = 'none';
    return;
  }

  if (loader) loader.style.display = 'none';
  container.style.display = 'grid';
  container.innerHTML = '';

  accounts.forEach(acc => {
    const card = document.createElement('div');
    card.className = `bot-card ${acc.enabled ? '' : 'disabled'}`;
    card.id = `card-${acc.name}`;

    const avatarImg = acc.head_img 
      ? `<img src="${acc.head_img}" class="bot-avatar" onerror="this.outerHTML='<div class=\\'bot-avatar\\'>🤖</div>'">`
      : '<div class="bot-avatar">🤖</div>';

    const isBotFemale = (acc.sex === 0 || acc.sex === '0' || acc.sex === 2 || acc.sex === '2' || acc.gender === 0 || acc.gender === 2 || acc.gender === 'female');
    const genderBadge = isBotFemale 
      ? '<span style="color: #F472B6; font-size: 0.75rem; font-weight: 600;">👧 أنثى</span>' 
      : '<span style="color: #60A5FA; font-size: 0.75rem; font-weight: 600;">👦 ذكر</span>';

    card.innerHTML = `
      <div class="bot-top">
        ${avatarImg}
        <div class="bot-meta">
          <div class="bot-name-row">
            <span class="bot-nick" title="${acc.nickname || acc.name}">${acc.nickname || acc.name}</span>
            <span class="bot-tag">${acc.name}</span>
          </div>
          <div class="bot-sub">
            <span>UID: <b>${acc.uid || '---'}</b></span>
            ${genderBadge}
            ${acc.phone ? `<span>📱 +${acc.zone || ''} ${acc.phone}</span>` : ''}
          </div>
        </div>
        <div>
          <label class="switch" title="تفعيل / تعطيل البوت">
            <input type="checkbox" ${acc.enabled ? 'checked' : ''} onchange="toggleBot('${acc.name}', this.checked)">
            <span class="slider"></span>
          </label>
        </div>
      </div>

      <div class="bot-balances">
        <div class="balance-item">
          <span class="balance-label">الذهب 🪙</span>
          <span class="balance-val val-gold" id="bal-gold-${acc.name}">${acc.has_cached_balance ? Number(acc.coins || 0).toLocaleString() : '---'}</span>
        </div>
        <div class="balance-item">
          <span class="balance-label">الماس 🫘</span>
          <span class="balance-val val-beans" id="bal-beans-${acc.name}">${acc.has_cached_balance ? Number(acc.beans || 0).toLocaleString() : '---'}</span>
        </div>
        <div class="balance-item">
          <span class="balance-label">ألعاب 🎮</span>
          <span class="balance-val val-game" id="bal-game-${acc.name}">${acc.has_cached_balance ? Number(acc.game_coins || 0).toLocaleString() : '---'}</span>
        </div>
      </div>

      <div class="bot-footer">
        <div style="color: var(--text-muted); font-size: 0.75rem;">
          ${acc.room_id ? `📍 غرفة: ${acc.room_id}` : 'غير متصل بغرفة'}
        </div>
        <div class="bot-actions">
          <button class="btn btn-outline btn-sm" title="فتح صندوق رسائل هذا الحساب" onclick="openBotInbox('${acc.name}')">
            💬
          </button>
          <button class="btn btn-outline btn-sm" title="تحديث رصيد هذا الحساب" onclick="refreshSingleBalance('${acc.name}')" id="btn-ref-${acc.name}">
            🔄
          </button>
          <button class="btn btn-outline btn-sm" style="color: var(--danger);" title="حذف الحساب" onclick="deleteBot('${acc.name}')">
            🗑
          </button>
        </div>
      </div>
    `;

    container.appendChild(card);
  });
}

async function refreshSingleBalance(botName) {
  const btn = document.getElementById(`btn-ref-${botName}`);
  if (btn) btn.innerHTML = '<span class="spinner"></span>';

  try {
    const data = await API.refreshBalance(botName);
    if (data.success && data.data) {
      const d = data.data;
      const gEl = document.getElementById(`bal-gold-${botName}`);
      const bEl = document.getElementById(`bal-beans-${botName}`);
      const mEl = document.getElementById(`bal-game-${botName}`);
      if (gEl) gEl.innerText = Number(d.coins || 0).toLocaleString();
      if (bEl) bEl.innerText = Number(d.beans || 0).toLocaleString();
      if (mEl) mEl.innerText = Number(d.game_coins || 0).toLocaleString();
      
      AppState.updateAccountCoins(botName, d.coins);
      AppState.showToast(`تم تحديث رصيد [${botName}] بنجاح`, '💰', true);
    } else {
      AppState.showToast('تعذر تحديث الرصيد: ' + (data.message || 'خطأ غير معروف'), '⚠️', false);
    }
  } catch (err) {
    AppState.showToast('خطأ في الاتصال: ' + err, '❌', false);
  } finally {
    if (btn) btn.innerHTML = '🔄';
    if (window.fetchStats) window.fetchStats();
  }
}

async function refreshAllBalances() {
  const btn = document.getElementById('btn-refresh-all');
  if (btn) {
    btn.disabled = true;
    btn.innerHTML = '<span class="spinner"></span> جاري تحديث جميع الحسابات...';
  }

  try {
    await API.refreshAllBalances();
    AppState.showToast('تم إرسال طلب تحديث جميع الحسابات', '🔄', true);
  } catch (err) {
    AppState.showToast('خطأ أثناء التحديث: ' + err, '❌', false);
  } finally {
    if (btn) {
      btn.disabled = false;
      btn.innerHTML = '<span>🔄</span> تحديث جميع الأرصدة';
    }
    if (window.fetchStats) window.fetchStats();
  }
}

async function toggleBot(botName, enabled) {
  try {
    const data = await API.toggleBot(botName, enabled);
    if (data.success) {
      const card = document.getElementById(`card-${botName}`);
      if (card) {
        if (enabled) card.classList.remove('disabled');
        else card.classList.add('disabled');
      }
      AppState.showToast(`تم ${enabled ? 'تفعيل' : 'تعطيل'} الحساب [${botName}]`, '⚙️', true);
      if (window.fetchStats) window.fetchStats();
    }
  } catch (err) {
    AppState.showToast('خطأ أثناء تعديل الحالة: ' + err, '❌', false);
  }
}

async function deleteBot(botName) {
  if (!confirm(`هل أنت متأكد من رغبتك في حذف الحساب "${botName}" من النظام؟`)) return;

  try {
    const data = await API.deleteBot(botName);
    if (data.success) {
      AppState.showToast(`تم حذف الحساب [${botName}]`, '🗑', true);
      if (window.fetchStats) window.fetchStats();
    } else {
      AppState.showToast('تعذر حذف الحساب: ' + data.message, '⚠️', false);
    }
  } catch (err) {
    AppState.showToast('خطأ: ' + err, '❌', false);
  }
}

// ─── Bind / Import Account by ID Modal ───────────────────────────────────────
function openBindAccountModal() {
  const modal = document.getElementById('bind-account-modal');
  if (!modal) return;
  modal.style.display = 'flex';
  const statusEl = document.getElementById('bind-modal-status');
  if (statusEl) {
    statusEl.style.display = 'none';
    statusEl.textContent = '';
  }
  const userIdInput = document.getElementById('bind-user-id');
  if (userIdInput) userIdInput.focus();
}

function closeBindAccountModal() {
  const modal = document.getElementById('bind-account-modal');
  if (modal) modal.style.display = 'none';
}

async function submitBindAccount() {
  const userIdEl = document.getElementById('bind-user-id');
  const tokenEl = document.getElementById('bind-token');
  const botNameEl = document.getElementById('bind-bot-name');
  const appNameEl = document.getElementById('bind-app-name');
  const uidEl = document.getElementById('bind-display-id');
  const statusEl = document.getElementById('bind-modal-status');
  const submitBtn = document.getElementById('btn-submit-bind-account');

  const userId = (userIdEl ? userIdEl.value : '').trim();
  const token = (tokenEl ? tokenEl.value : '').trim();
  const botName = (botNameEl ? botNameEl.value : '').trim();
  const appName = (appNameEl ? appNameEl.value : 'niko').trim();
  const uid = (uidEl ? uidEl.value : '').trim();

  if (!userId) {
    if (statusEl) {
      statusEl.style.display = 'block';
      statusEl.style.backgroundColor = 'rgba(239, 68, 68, 0.15)';
      statusEl.style.color = 'var(--danger)';
      statusEl.textContent = 'يرجى إدخال المعرف الداخلي للحساب (User ID).';
    }
    if (userIdEl) userIdEl.focus();
    return;
  }

  if (!token) {
    if (statusEl) {
      statusEl.style.display = 'block';
      statusEl.style.backgroundColor = 'rgba(239, 68, 68, 0.15)';
      statusEl.style.color = 'var(--danger)';
      statusEl.textContent = 'يرجى إدخال رمز التوكن (Token) الخاص بالحساب.';
    }
    if (tokenEl) tokenEl.focus();
    return;
  }

  if (submitBtn) {
    submitBtn.disabled = true;
    submitBtn.innerHTML = '<span class="spinner" style="width: 14px; height: 14px; border-width: 2px;"></span> جاري التحقق والربط...';
  }
  if (statusEl) {
    statusEl.style.display = 'block';
    statusEl.style.backgroundColor = 'rgba(59, 130, 246, 0.15)';
    statusEl.style.color = 'var(--primary)';
    statusEl.textContent = 'جاري الاتصال بخادم Niko والتحقق من صحة الجلسة والأرصدة...';
  }

  try {
    const res = await API.bindAccount({
      user_id: userId,
      token: token,
      bot_name: botName,
      app_name: appName,
      uid: uid || null
    });

    if (res && res.success) {
      if (statusEl) {
        statusEl.style.backgroundColor = 'rgba(34, 197, 94, 0.15)';
        statusEl.style.color = 'var(--success)';
        statusEl.textContent = res.message || 'تم ربط الحساب بنجاح!';
      }
      AppState.showToast(res.message || 'تم ربط الحساب بنجاح', '🎉', true);
      setTimeout(() => {
        if (userIdEl) userIdEl.value = '';
        if (tokenEl) tokenEl.value = '';
        if (botNameEl) botNameEl.value = '';
        if (uidEl) uidEl.value = '';
        closeBindAccountModal();
        if (window.fetchStats) window.fetchStats();
      }, 900);
    } else {
      const errMsg = (res && res.message) ? res.message : 'تعذر ربط الحساب';
      if (statusEl) {
        statusEl.style.backgroundColor = 'rgba(239, 68, 68, 0.15)';
        statusEl.style.color = 'var(--danger)';
        statusEl.textContent = errMsg;
      }
      AppState.showToast(errMsg, '⚠️', false);
    }
  } catch (err) {
    const errText = err.message || String(err);
    if (statusEl) {
      statusEl.style.backgroundColor = 'rgba(239, 68, 68, 0.15)';
      statusEl.style.color = 'var(--danger)';
      statusEl.textContent = 'خطأ أثناء الاتصال: ' + errText;
    }
    AppState.showToast('خطأ: ' + errText, '❌', false);
  } finally {
    if (submitBtn) {
      submitBtn.disabled = false;
      submitBtn.innerHTML = '<span>🚀</span> استيراد والتحقق من الحساب';
    }
  }
}

async function openBotInbox(botName) {
  if (typeof switchTab === 'function') switchTab('chat');
  if (typeof selectChatBot === 'function') {
    await selectChatBot(botName);
  }
}

// Global Exports
window.renderBots = renderBots;
window.refreshSingleBalance = refreshSingleBalance;
window.refreshAllBalances = refreshAllBalances;
window.toggleBot = toggleBot;
window.deleteBot = deleteBot;
window.openBindAccountModal = openBindAccountModal;
window.closeBindAccountModal = closeBindAccountModal;
window.submitBindAccount = submitBindAccount;
window.openBotInbox = openBotInbox;

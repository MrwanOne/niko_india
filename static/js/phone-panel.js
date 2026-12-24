/**
 * Niko Party Dashboard - Phone Panel System
 * Renders an isolated, mobile-sized container for each bot participating in the room.
 * Strict Isolation: Every action explicitly passes that bot's name with zero shared mutable state.
 */

class PhonePanel {
  constructor(account, room, manager) {
    this.account = { ...account };
    this.room = { ...room };
    this.manager = manager;
    this.selectedGift = null;
    this.multiplier = 1;
    this.target = 'host';
    this.customUid = '';
    this.startTime = Date.now();
    this.timerInterval = null;
    this.isSeated = false;
    this.currentSeat = 0;
    this.el = null;

    // Pick first catalog gift as default if available
    if (AppState.state.giftsCatalog && AppState.state.giftsCatalog.length > 0) {
      this.selectedGift = AppState.state.giftsCatalog[0];
    }

    this.render();
    this.startTimer();
  }

  startTimer() {
    this.timerInterval = setInterval(() => {
      const elapsed = Math.floor((Date.now() - this.startTime) / 1000);
      const h = String(Math.floor(elapsed / 3600)).padStart(2, '0');
      const m = String(Math.floor((elapsed % 3600) / 60)).padStart(2, '0');
      const s = String(elapsed % 60).padStart(2, '0');
      const timerEl = this.el ? this.el.querySelector('.phone-session-timer') : null;
      if (timerEl) timerEl.textContent = `⏱ ${h}:${m}:${s}`;
    }, 1000);
  }

  destroy() {
    if (this.timerInterval) clearInterval(this.timerInterval);
    if (this.el && this.el.parentNode) {
      this.el.parentNode.removeChild(this.el);
    }
  }

  updateBalances(coins, beans) {
    if (coins !== undefined) this.account.coins = coins;
    if (beans !== undefined) this.account.beans = beans;
    if (!this.el) return;

    const coinsEl = this.el.querySelector('.phone-coins-val');
    const beansEl = this.el.querySelector('.phone-beans-val');
    if (coinsEl) coinsEl.textContent = `🪙 ${Number(this.account.coins || 0).toLocaleString()}`;
    if (beansEl) beansEl.textContent = `🫘 ${Number(this.account.beans || 0).toLocaleString()}`;
  }

  updateSeats(seats) {
    if (!this.el) return;
    this.isSeated = false;
    this.currentSeat = 0;

    const botUid = String(this.account.uid || '');
    const botNick = String(this.account.nickname || this.account.name || '');

    // Check 8 mic seats
    for (let i = 1; i <= 8; i++) {
      const badge = this.el.querySelector(`.phone-mini-seat-${i}`);
      const seat = (seats || []).find(s => s.orderNo === i);
      if (!badge) continue;

      if (seat && seat.isOccupied) {
        badge.classList.add('occupied');
        const isThisBot = (botUid && String(seat.uid) === botUid) || (seat.userName && seat.userName === botNick);
        if (isThisBot) {
          badge.classList.add('is-me');
          badge.textContent = `مايك ${i} (أنا)`;
          this.isSeated = true;
          this.currentSeat = i;
        } else {
          badge.classList.remove('is-me');
          badge.textContent = `مايك ${i}`;
        }
      } else {
        badge.classList.remove('occupied', 'is-me');
        badge.textContent = `مايك ${i} ⚪`;
      }
    }

    if (this.isSeated) {
      this.el.classList.add('active-mic');
      const micStatus = this.el.querySelector('.phone-mic-status-label');
      if (micStatus) micStatus.textContent = `🎤 على المايك ${this.currentSeat}`;
    } else {
      this.el.classList.remove('active-mic');
      const micStatus = this.el.querySelector('.phone-mic-status-label');
      if (micStatus) micStatus.textContent = '🎧 مستمع';
    }

    // Refresh recipient targets dropdown options with latest seated users
    this.updateTargetDropdown(seats);
  }

  updateTargetDropdown(seats) {
    const select = this.el.querySelector('.phone-gift-target-select');
    if (!select) return;

    const curVal = select.value;
    select.innerHTML = '';

    // Option 1: Host
    const optHost = document.createElement('option');
    optHost.value = 'host';
    optHost.textContent = `👑 المضيف (${this.room.userName || 'مذيع الغرفة'})`;
    select.appendChild(optHost);

    // Option 2: All on mic
    const optAllMic = document.createElement('option');
    optAllMic.value = 'all_mic';
    optAllMic.textContent = '🎙️ جميع الجالسين على المايك';
    select.appendChild(optAllMic);

    // Seated users options
    (seats || []).filter(s => s.isOccupied).forEach(s => {
      const opt = document.createElement('option');
      opt.value = `seat_${s.orderNo}`;
      opt.textContent = `[مايك ${s.orderNo}] ${s.userName || 'مستخدم'}`;
      select.appendChild(opt);
    });

    // Option: Custom UID
    const optCustom = document.createElement('option');
    optCustom.value = 'custom';
    optCustom.textContent = '✍️ إدخال UID مخصص...';
    select.appendChild(optCustom);

    if (Array.from(select.options).some(o => o.value === curVal)) {
      select.value = curVal;
    } else {
      select.value = 'host';
    }
  }

  render() {
    const card = document.createElement('div');
    card.className = 'phone-panel-card';
    card.id = `phone-panel-${this.account.name}`;

    const avatar = this.account.head_img 
      ? `<img src="${this.account.head_img}" class="phone-bot-avatar" onerror="this.outerHTML='<div class=\\'phone-bot-avatar\\'>🤖</div>'">`
      : '<div class="phone-bot-avatar">🤖</div>';

    card.innerHTML = `
      <!-- Phone Hardware Top Notch -->
      <div class="phone-notch-bar">
        <span>📶 5G</span>
        <div class="phone-speaker-pill"></div>
        <span class="phone-session-timer">⏱ 00:00:00</span>
      </div>

      <!-- Phone Header: Bot Profile -->
      <div class="phone-bot-header">
        <div class="phone-bot-profile">
          <div class="phone-bot-avatar-wrap">
            ${avatar}
            <div class="phone-bot-status-dot"></div>
          </div>
          <div class="phone-bot-info">
            <div class="phone-bot-name" title="${this.account.nickname || this.account.name}">
              ${this.account.nickname || this.account.name}
            </div>
            <div class="phone-bot-sub">
              <span>[${this.account.name}]</span>
              <span>•</span>
              <span class="phone-mic-status-label" style="color: #60A5FA; font-weight: 700;">🎧 مستمع</span>
            </div>
          </div>
        </div>
        <div class="phone-bot-balances">
          <div class="phone-bot-balance-pill pill-gold phone-coins-val">
            🪙 ${Number(this.account.coins || 0).toLocaleString()}
          </div>
          <div class="phone-bot-balance-pill pill-beans phone-beans-val">
            🫘 ${Number(this.account.beans || 0).toLocaleString()}
          </div>
        </div>
      </div>

      <!-- Mini Radar: 8 Mic Seats Indicator -->
      <div class="phone-mini-seats-section">
        <div class="phone-mini-seats-title">
          <span>🎙️ حالة مايكات الغرفة</span>
          <span style="font-size: 0.65rem; color: #10B981;">(تحديث حي)</span>
        </div>
        <div class="phone-mini-seats-grid">
          ${[1, 2, 3, 4, 5, 6, 7, 8].map(i => `
            <div class="phone-mini-seat-badge phone-mini-seat-${i}">مايك ${i} ⚪</div>
          `).join('')}
        </div>
      </div>

      <!-- Phone Panel Body & Actions -->
      <div class="phone-panel-body">
        <!-- Independent Mic Controls -->
        <div class="phone-mic-actions">
          <button class="phone-mic-btn phone-mic-btn-take btn-phone-mic-take">
            <span>🎤</span> صعود المايك
          </button>
          <button class="phone-mic-btn phone-mic-btn-leave btn-phone-mic-leave">
            <span>🚪</span> النزول
          </button>
        </div>

        <!-- Independent Gift Picker Section -->
        <div class="phone-gift-section">
          <div style="font-size: 0.72rem; font-weight: 700; color: #FCD34D; display: flex; justify-content: space-between;">
            <span>🎁 إرسال هدية من هذا البوت</span>
            <span class="phone-gift-cost-text" style="color: var(--gold); font-weight: 800;">(0 عملة)</span>
          </div>

          <!-- Gift select -->
          <select class="phone-gift-select"></select>

          <!-- Multiplier pills -->
          <div class="phone-multipliers-row">
            ${[1, 5, 10, 66, 99, 520].map((m, idx) => `
              <span class="phone-mult-pill ${idx === 0 ? 'active' : ''}" data-mult="${m}">${m}</span>
            `).join('')}
          </div>

          <!-- Recipient select -->
          <select class="phone-gift-target-select">
            <option value="host">👑 المضيف (${this.room.userName || 'مذيع الغرفة'})</option>
            <option value="all_mic">🎙️ جميع الجالسين على المايك</option>
            <option value="custom">✍️ إدخال UID مخصص...</option>
          </select>

          <input type="text" class="phone-gift-custom-uid form-control" placeholder="أدخل رقم الـ UID المستهدف..." style="display: none; padding: 0.3rem 0.5rem; font-size: 0.75rem; border-radius: 6px;">

          <!-- Send Gift Button -->
          <button class="phone-send-gift-btn">
            <span>🎁</span> إرسال الهدية الآن
          </button>
        </div>

        <!-- Independent Quick Chat Bar -->
        <div class="phone-chat-bar">
          <input type="text" class="phone-chat-input" placeholder="رسالة من هذا البوت..." onkeydown="if(event.key==='Enter') this.nextElementSibling.click()">
          <button class="phone-chat-btn">إرسال</button>
        </div>
      </div>
    `;

    this.el = card;
    this.bindEvents();
    this.populateGifts();
    this.updateCostDisplay();
  }

  bindEvents() {
    // Mic Buttons
    const btnTake = this.el.querySelector('.btn-phone-mic-take');
    const btnLeave = this.el.querySelector('.btn-phone-mic-leave');
    if (btnTake) btnTake.addEventListener('click', () => this.takeMic());
    if (btnLeave) btnLeave.addEventListener('click', () => this.leaveMic());

    // Gift Select
    const giftSelect = this.el.querySelector('.phone-gift-select');
    if (giftSelect) {
      giftSelect.addEventListener('change', () => {
        const giftId = giftSelect.value;
        const gift = (AppState.state.giftsCatalog || []).find(g => String(g.id) === String(giftId));
        if (gift) this.selectedGift = gift;
        this.updateCostDisplay();
      });
    }

    // Multiplier Pills
    this.el.querySelectorAll('.phone-mult-pill').forEach(pill => {
      pill.addEventListener('click', () => {
        this.el.querySelectorAll('.phone-mult-pill').forEach(p => p.classList.remove('active'));
        pill.classList.add('active');
        this.multiplier = parseInt(pill.dataset.mult, 10) || 1;
        this.updateCostDisplay();
      });
    });

    // Target Dropdown
    const targetSelect = this.el.querySelector('.phone-gift-target-select');
    const customUidInput = this.el.querySelector('.phone-gift-custom-uid');
    if (targetSelect && customUidInput) {
      targetSelect.addEventListener('change', () => {
        this.target = targetSelect.value;
        if (this.target === 'custom') {
          customUidInput.style.display = 'block';
          customUidInput.focus();
        } else {
          customUidInput.style.display = 'none';
        }
      });
    }

    // Send Gift Button
    const sendGiftBtn = this.el.querySelector('.phone-send-gift-btn');
    if (sendGiftBtn) {
      sendGiftBtn.addEventListener('click', () => this.sendGift());
    }

    // Quick Chat Button
    const chatBtn = this.el.querySelector('.phone-chat-btn');
    const chatInput = this.el.querySelector('.phone-chat-input');
    if (chatBtn && chatInput) {
      chatBtn.addEventListener('click', () => {
        const text = (chatInput.value || '').trim();
        if (text) {
          this.sendChat(text);
          chatInput.value = '';
        }
      });
    }
  }

  populateGifts() {
    const select = this.el.querySelector('.phone-gift-select');
    if (!select) return;

    select.innerHTML = '';
    const gifts = AppState.state.giftsCatalog || [];
    gifts.forEach((g, idx) => {
      const opt = document.createElement('option');
      opt.value = g.id;
      opt.textContent = `${g.name} — 🪙 ${Number(g.price).toLocaleString()}`;
      select.appendChild(opt);
      if (idx === 0 && !this.selectedGift) {
        this.selectedGift = g;
      }
    });

    if (this.selectedGift) {
      select.value = this.selectedGift.id;
    }
  }

  updateCostDisplay() {
    const costText = this.el.querySelector('.phone-gift-cost-text');
    if (!costText) return;
    const price = this.selectedGift ? (this.selectedGift.price || 10) : 10;
    const total = price * this.multiplier;
    costText.textContent = `(${Number(total).toLocaleString()} عملة)`;
  }

  async takeMic() {
    const btn = this.el.querySelector('.btn-phone-mic-take');
    if (btn) {
      btn.disabled = true;
      btn.innerHTML = '<span class="spinner"></span>';
    }

    try {
      const data = await API.takeRoomMic({
        room_id: this.room.roomId,
        bot: this.account.name,
        seat_no: 0
      });
      if (data.success && data.results && data.results.length > 0) {
        const r = data.results[0];
        if (r.success) {
          AppState.showToast(r.message || `صعد [${this.account.nickname || this.account.name}] على المايك بنجاح`, '🎤', true);
        } else {
          AppState.showToast(`تعذر صعود [${this.account.name}]: ${r.message}`, '⚠️', false);
        }
      } else {
        AppState.showToast(data.message || 'فشل الصعود على المايك', '⚠️', false);
      }
    } catch (err) {
      AppState.showToast('خطأ صعود المايك: ' + err, '❌', false);
    } finally {
      if (btn) {
        btn.disabled = false;
        btn.innerHTML = '<span>🎤</span> صعود المايك';
      }
      if (window.fetchRoomSeats) window.fetchRoomSeats(this.room.roomId);
    }
  }

  async leaveMic() {
    const btn = this.el.querySelector('.btn-phone-mic-leave');
    if (btn) {
      btn.disabled = true;
      btn.innerHTML = '<span class="spinner"></span>';
    }

    try {
      const data = await API.leaveRoomMic({
        room_id: this.room.roomId,
        bot: this.account.name,
        seat_no: this.currentSeat || 0
      });
      if (data.success && data.results && data.results.length > 0) {
        const r = data.results[0];
        if (r.success) {
          AppState.showToast(`نزل [${this.account.nickname || this.account.name}] من المايك بنجاح`, '🚪', true);
        } else {
          AppState.showToast(`تعذر النزول: ${r.message}`, '⚠️', false);
        }
      } else {
        AppState.showToast(data.message || 'فشل النزول من المايك', '⚠️', false);
      }
    } catch (err) {
      AppState.showToast('خطأ نزول المايك: ' + err, '❌', false);
    } finally {
      if (btn) {
        btn.disabled = false;
        btn.innerHTML = '<span>🚪</span> النزول';
      }
      if (window.fetchRoomSeats) window.fetchRoomSeats(this.room.roomId);
    }
  }

  async sendGift() {
    if (!this.selectedGift) {
      AppState.showToast('يرجى اختيار الهدية أولاً', '⚠️', false);
      return;
    }

    const targetType = this.target;
    let sendType = 2;
    let targetUserId = '';
    let targetAppId = '';
    let targetName = '';
    let targetUid = '';
    let receiveUids = [];

    if (targetType === 'all_mic') {
      const occupied = (AppState.state.roomSeats || []).filter(s => s.isOccupied);
      if (occupied.length === 0) {
        AppState.showToast('لا يوجد أحد جالس على المايك', '⚠️', false);
        return;
      }
      sendType = 1;
      targetName = 'جميع الجالسين على المايك';
    } else if (targetType === 'host') {
      targetUserId = this.room.userId || '';
      targetAppId = this.room.countryCode || '';
      targetName = this.room.userName || 'المضيف';
      targetUid = this.room.uid || '';
      sendType = 2;
    } else if (targetType.startsWith('seat_')) {
      const order = parseInt(targetType.split('_')[1], 10);
      const seat = (AppState.state.roomSeats || []).find(s => s.orderNo === order);
      if (!seat || !seat.userId) {
        AppState.showToast('المقعد لم يعد مشغولاً', '⚠️', false);
        return;
      }
      targetUserId = seat.userId;
      targetName = seat.userName;
      targetUid = seat.uid;
      sendType = 2;
    } else if (targetType === 'custom') {
      const customInput = this.el.querySelector('.phone-gift-custom-uid');
      targetUid = (customInput.value || '').trim();
      if (!targetUid) {
        AppState.showToast('يرجى إدخال UID المستهدف', '⚠️', false);
        return;
      }
      sendType = 2;
    }

    const btn = this.el.querySelector('.phone-send-gift-btn');
    if (btn) {
      btn.disabled = true;
      btn.innerHTML = '<span class="spinner"></span> جاري الإرسال...';
    }

    try {
      const data = await API.sendGift({
        bot: this.account.name,
        room_id: this.room.roomId,
        target_user_id: targetUserId,
        target_app_id: targetAppId,
        target_uid: targetUid,
        target_name: targetName,
        goods_id: this.selectedGift.id,
        goods_name: this.selectedGift.name,
        goods_num: this.multiplier,
        price: this.selectedGift.price,
        send_type: sendType,
        receive_uids: receiveUids
      });

      if (data.success) {
        AppState.showToast(`[${this.account.nickname || this.account.name}] أرسل ${this.selectedGift.name} (×${this.multiplier}) بنجاح!`, '🎁', true);
        if (data.new_coins !== undefined && data.new_coins !== null) {
          this.updateBalances(data.new_coins);
          AppState.updateAccountCoins(this.account.name, data.new_coins);
        }
        if (window.fetchStats) window.fetchStats();
      } else {
        AppState.showToast(data.message || 'فشل إرسال الهدية', '❌', false);
      }
    } catch (err) {
      AppState.showToast('خطأ أثناء إرسال الهدية: ' + err, '❌', false);
    } finally {
      if (btn) {
        btn.disabled = false;
        btn.innerHTML = '<span>🎁</span> إرسال الهدية الآن';
      }
    }
  }

  async sendChat(content) {
    try {
      const data = await API.sendRoomMsg({
        room_id: this.room.roomId,
        bot: this.account.name,
        content: content
      });
      if (data.success) {
        AppState.showToast(`💬 أرسل [${this.account.nickname || this.account.name}]: ${content}`, '💬', true);
      } else {
        AppState.showToast(data.message || 'تعذر إرسال الرسالة', '⚠️', false);
      }
    } catch (err) {
      AppState.showToast('خطأ أثناء إرسال الرسالة: ' + err, '❌', false);
    }
  }

  getBatchAction() {
    if (!this.selectedGift) return null;
    let sendType = 2;
    let targetUserId = '';
    let targetName = '';
    let targetUid = '';
    let receiveUids = [];

    if (this.target === 'all_mic') {
      sendType = 1;
      targetName = 'جميع المايكات';
    } else if (this.target === 'host') {
      targetUserId = this.room.userId || '';
      targetName = this.room.userName || 'المضيف';
      targetUid = this.room.uid || '';
      sendType = 2;
    } else if (this.target.startsWith('seat_')) {
      const order = parseInt(this.target.split('_')[1], 10);
      const seat = (AppState.state.roomSeats || []).find(s => s.orderNo === order);
      if (seat) {
        targetUserId = seat.userId;
        targetName = seat.userName;
        targetUid = seat.uid;
      }
      sendType = 2;
    } else if (this.target === 'custom') {
      const customInput = this.el.querySelector('.phone-gift-custom-uid');
      targetUid = (customInput.value || '').trim();
      sendType = 2;
    }

    return {
      bot: this.account.name,
      room_id: this.room.roomId,
      goods_id: this.selectedGift.id,
      goods_name: this.selectedGift.name,
      goods_num: this.multiplier,
      price: this.selectedGift.price,
      send_type: sendType,
      target_user_id: targetUserId,
      target_name: targetName,
      target_uid: targetUid,
      receive_uids: receiveUids
    };
  }
}

class PanelManager {
  constructor() {
    this.panels = new Map();
    this.container = null;
  }

  initContainer() {
    this.container = document.getElementById('phone-panels-container');
  }

  renderPanels(bots, room) {
    this.initContainer();
    if (!this.container) return;

    this.clear();
    if (!bots || bots.length === 0) {
      this.container.innerHTML = '<div style="color: var(--text-muted); padding: 2rem; text-align: center; width: 100%;">لم يدخل أي بوت إلى هذه الغرفة بعد.</div>';
      return;
    }

    this.container.innerHTML = '';
    bots.forEach(botName => {
      const acc = AppState.getAccount(botName) || { name: botName, nickname: botName };
      const panel = new PhonePanel(acc, room, this);
      this.panels.set(botName, panel);
      this.container.appendChild(panel.el);
    });

    if (AppState.state.roomSeats && AppState.state.roomSeats.length > 0) {
      this.updateSeats(AppState.state.roomSeats);
    }
  }

  updateSeats(seats) {
    this.panels.forEach(panel => {
      panel.updateSeats(seats);
    });
  }

  updateAccountBalance(botName, coins, beans) {
    const panel = this.panels.get(botName);
    if (panel) {
      panel.updateBalances(coins, beans);
    }
  }

  clear() {
    this.panels.forEach(panel => panel.destroy());
    this.panels.clear();
    if (this.container) this.container.innerHTML = '';
  }

  async executeBatchMatrix(roomId) {
    const items = [];
    this.panels.forEach(panel => {
      const action = panel.getBatchAction();
      if (action) items.push(action);
    });

    if (items.length === 0) {
      AppState.showToast('لا توجد هدايا محددة في لوحات البوتات', '⚠️', false);
      return;
    }

    const btn = document.getElementById('btn-batch-send-gifts');
    if (btn) {
      btn.disabled = true;
      btn.innerHTML = `<span class="spinner"></span> جاري إرسال ${items.length} هدايا تسلسلياً بتأخير بشري...`;
    }

    try {
      const data = await API.sendGiftBatch({
        room_id: roomId,
        items: items
      });

      if (data.success) {
        AppState.showToast(`🎉 ${data.summary || 'تم إرسال الهدايا تسلسلياً بنجاح!'}`, '🎁', true);
        if (window.fetchStats) window.fetchStats();
      } else {
        AppState.showToast(data.message || 'تعذر إتمام الدفعة', '❌', false);
      }
    } catch (err) {
      AppState.showToast('خطأ أثناء الدفعة: ' + err, '❌', false);
    } finally {
      if (btn) {
        btn.disabled = false;
        btn.innerHTML = '<span>⚡</span> تنفيذ قائمة الهدايا تسلسلياً بتأخير بشري';
      }
    }
  }
}

window.PhonePanel = PhonePanel;
window.PanelManager = new PanelManager();

// مزامنة رصيد لوحة محاكاة الهاتف فور أي تحديث للرصيد
AppState.on('accountBalanceUpdated', ({ bot, coins, beans }) => {
  if (window.PanelManager) {
    window.PanelManager.updateAccountBalance(bot, coins, beans);
  }
});

// ─── P4-6: الاستماع لأحداث السوكت اللحظية عبر Server-Sent Events (SSE) ─────────
function initPhonePanelRealtimeEvents() {
  if (window._phonePanelSSEInitialized) return;
  window._phonePanelSSEInitialized = true;

  if (typeof EventSource !== 'undefined') {
    const es = new EventSource('/api/events/stream');
    es.onmessage = function(e) {
      try {
        const payload = JSON.parse(e.data);
        if (payload.type === 'seat_update' && payload.data && payload.data.seats) {
          if (window.PanelManager && window.PanelManager.panels) {
            window.PanelManager.panels.forEach(p => p.updateSeats(payload.data.seats));
          }
        } else if (payload.type === 'lucky_bag' && payload.data) {
          const gold = payload.data.gold || payload.data.amount || 0;
          if (typeof AppState !== 'undefined' && AppState.showToast) {
            AppState.showToast(`🎁 رصد صندوق حظ لحظي: +${gold} كوينز!`, '⚡', true);
          }
        } else if (payload.type === 'gift' && payload.data) {
          const giftName = payload.data.giftName || 'هدية';
          const sender = payload.data.sender || 'مستخدم';
          if (typeof AppState !== 'undefined' && AppState.showToast) {
            AppState.showToast(`✨ ${sender} أرسل ${giftName}!`, '🎁', true);
          }
        }
      } catch (err) {}
    };
  }
}

if (document.readyState === 'loading') {
  document.addEventListener('DOMContentLoaded', initPhonePanelRealtimeEvents);
} else {
  initPhonePanelRealtimeEvents();
}

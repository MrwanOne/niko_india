/**
 * Niko Party Dashboard - Rooms & Multi-Account Management Module
 * Implements Room State Machine (IDLE -> ROOM_FOUND -> IN_ROOM),
 * Mic Seats Hub, and Room Gift Sending.
 */

let roomSeatsPollingInterval = null;
let roomComboState = {
  active: false,
  count: 0,
  duration: 3500,
  startTime: 0,
  animFrame: null
};

function initRoomsTab() {
  renderRoomAccountsGrid();
  updateSelectedRoomCount();
  populateRoomMicBots();
  populateRoomGiftSenders();

  if (!AppState.state.giftsCatalog || AppState.state.giftsCatalog.length === 0) {
    if (window.loadGiftsCatalog) window.loadGiftsCatalog();
  } else {
    renderRoomGiftsGrid(AppState.state.giftsCatalog);
  }

  // Restore state if active room exists
  if (AppState.state.currentActiveRoom) {
    transitionRoomState('IN_ROOM', { room: AppState.state.currentActiveRoom, bots: Array.from(AppState.state.inRoomBots) });
  } else if (AppState.state.currentSearchedRoom) {
    transitionRoomState('ROOM_FOUND', { room: AppState.state.currentSearchedRoom });
  } else {
    transitionRoomState('IDLE');
  }
}

/**
 * State Machine Transition
 * States:
 *  - IDLE: Search card + placeholder, mic seats & phone panels hidden.
 *  - ROOM_FOUND: Room details card + account selector to enter.
 *  - IN_ROOM: Active room bar + Phone panels container + Mic seats hub + in-room gifts.
 */
function transitionRoomState(newState, payload = {}) {
  AppState.setRoomState(newState, payload);

  const idleSection = document.getElementById('room-view-idle');
  const foundCard = document.getElementById('found-room-card');
  const placeholderView = document.getElementById('room-placeholder-view');
  const detailsView = document.getElementById('room-details-view');
  const accountsSelectorCard = document.getElementById('room-accounts-selector-card');
  const inRoomSection = document.getElementById('room-view-inroom');
  const seatsCard = document.getElementById('room-seats-card');
  const giftsPanelCard = document.getElementById('room-gifts-panel-card');

  if (newState === 'IDLE') {
    if (placeholderView) placeholderView.style.display = 'block';
    if (detailsView) detailsView.style.display = 'none';
    if (accountsSelectorCard) accountsSelectorCard.style.display = 'none';
    if (inRoomSection) inRoomSection.style.display = 'none';
    if (seatsCard) seatsCard.style.display = 'none';
    if (giftsPanelCard) giftsPanelCard.style.display = 'none';
    if (window.PanelManager) window.PanelManager.clear();
    stopRoomPolling();
  } else if (newState === 'ROOM_FOUND') {
    if (placeholderView) placeholderView.style.display = 'none';
    if (detailsView) detailsView.style.display = 'block';
    if (accountsSelectorCard) accountsSelectorCard.style.display = 'block';
    if (inRoomSection) inRoomSection.style.display = 'none';
    if (seatsCard) seatsCard.style.display = 'none';
    if (giftsPanelCard) giftsPanelCard.style.display = 'none';
    stopRoomPolling();
  } else if (newState === 'IN_ROOM') {
    if (placeholderView) placeholderView.style.display = 'none';
    if (detailsView) detailsView.style.display = 'block';
    if (accountsSelectorCard) accountsSelectorCard.style.display = 'block';
    if (inRoomSection) inRoomSection.style.display = 'block';
    if (seatsCard) seatsCard.style.display = 'block';
    if (giftsPanelCard) giftsPanelCard.style.display = 'block';

    const room = payload.room || AppState.state.currentActiveRoom;
    const bots = payload.bots || Array.from(AppState.state.inRoomBots);
    updateActiveRoomBar(room, bots);

    if (window.PanelManager) {
      window.PanelManager.renderPanels(bots, room);
    }

    startRoomPolling(room.roomId);
  }
}

function updateActiveRoomBar(room, bots) {
  if (!room) return;
  const bar = document.getElementById('active-room-bar');
  if (!bar) return;

  const titleEl = document.getElementById('active-room-title');
  const coverEl = document.getElementById('active-room-cover');
  const hostEl = document.getElementById('active-room-host');
  const idEl = document.getElementById('active-room-id');
  const onlineEl = document.getElementById('active-room-online');
  const botsCountEl = document.getElementById('active-room-bots-count');

  if (titleEl) titleEl.textContent = room.title || `غرفة #${room.roomId}`;
  if (coverEl && room.cover) coverEl.src = room.cover;
  if (hostEl) hostEl.textContent = room.userName || 'المضيف';
  if (idEl) idEl.textContent = room.roomId;
  if (onlineEl) onlineEl.textContent = room.onlineNumber || 0;
  if (botsCountEl) botsCountEl.textContent = (bots || []).length;
}

function startRoomPolling(roomId) {
  stopRoomPolling();
  fetchRoomSeats(roomId);
  roomSeatsPollingInterval = setInterval(() => {
    fetchRoomSeats(roomId);
  }, 4000);
}

function stopRoomPolling() {
  if (roomSeatsPollingInterval) {
    clearInterval(roomSeatsPollingInterval);
    roomSeatsPollingInterval = null;
  }
}

function renderRoomAccountsGrid() {
  const container = document.getElementById('room-accounts-grid');
  if (!container) return;

  const accs = (AppState.state.accounts || []).filter(a => a.enabled);
  if (accs.length === 0) {
    container.innerHTML = '<div style="color: var(--text-muted); grid-column: 1/-1; text-align: center; padding: 1.5rem;">لا توجد حسابات نشطة حالياً.</div>';
    return;
  }

  container.innerHTML = '';
  accs.forEach(acc => {
    const isSelected = AppState.state.selectedRoomAccounts.has(acc.name);
    const card = document.createElement('div');
    card.className = `room-acc-card ${isSelected ? 'selected' : ''}`;
    card.id = `room-acc-${acc.name}`;
    card.onclick = () => toggleRoomAccount(acc.name);

    const avatar = acc.head_img 
      ? `<img src="${acc.head_img}" style="width: 42px; height: 42px; border-radius: 50%; object-fit: cover; border: 1.5px solid var(--border-color);" onerror="this.outerHTML='<div style=\\'width:42px;height:42px;border-radius:50%;background:rgba(255,255,255,0.08);display:flex;align-items:center;justify-content:center;font-size:1.2rem;\\'>👤</div>'">`
      : '<div style="width:42px;height:42px;border-radius:50%;background:rgba(255,255,255,0.08);display:flex;align-items:center;justify-content:center;font-size:1.2rem;">👤</div>';

    const roomBadge = acc.room_id
      ? `<span style="color: #10B981; font-weight: 700; font-size: 0.72rem; display: flex; align-items: center; gap: 3px;">
           <span style="width: 6px; height: 6px; border-radius: 50%; background: #10B981;"></span>
           في الغرفة #${acc.room_id}
         </span>`
      : `<span style="color: var(--text-muted); font-size: 0.72rem;">⚪ خارج الغرف</span>`;

    card.innerHTML = `
      <input type="checkbox" id="chk-room-${acc.name}" ${isSelected ? 'checked' : ''} onclick="event.stopPropagation(); toggleRoomAccount('${acc.name}')" style="accent-color: var(--primary); cursor: pointer; transform: scale(1.15);">
      ${avatar}
      <div style="flex: 1; min-width: 0;">
        <div style="font-weight: 700; font-size: 0.88rem; color: var(--text-main); white-space: nowrap; overflow: hidden; text-overflow: ellipsis;">
          ${escapeHtml(acc.nickname || acc.name)}
        </div>
        <div style="font-size: 0.75rem; color: var(--gold); display: flex; align-items: center; gap: 4px;">
          🪙 ${Number(acc.coins || 0).toLocaleString()}
        </div>
        <div style="margin-top: 2px;">
          ${roomBadge}
        </div>
      </div>
    `;

    container.appendChild(card);
  });
}

function toggleRoomAccount(botName) {
  if (AppState.state.selectedRoomAccounts.has(botName)) {
    AppState.state.selectedRoomAccounts.delete(botName);
  } else {
    AppState.state.selectedRoomAccounts.add(botName);
  }
  const card = document.getElementById(`room-acc-${botName}`);
  const chk = document.getElementById(`chk-room-${botName}`);
  const isSelected = AppState.state.selectedRoomAccounts.has(botName);

  if (card) {
    if (isSelected) card.classList.add('selected');
    else card.classList.remove('selected');
  }
  if (chk) chk.checked = isSelected;

  updateSelectedRoomCount();
}

function selectAllRoomAccounts(select) {
  const accs = (AppState.state.accounts || []).filter(a => a.enabled);
  if (select) {
    accs.forEach(a => AppState.state.selectedRoomAccounts.add(a.name));
  } else {
    AppState.state.selectedRoomAccounts.clear();
  }
  renderRoomAccountsGrid();
  updateSelectedRoomCount();
}

function updateSelectedRoomCount() {
  const badge = document.getElementById('room-selected-count-badge');
  if (badge) {
    badge.innerText = `المحدد: ${AppState.state.selectedRoomAccounts.size}`;
  }
}

async function searchRoom() {
  const query = (document.getElementById('room-search-query').value || '').trim();
  const btn = document.getElementById('btn-search-room');

  if (!query) {
    AppState.showToast('يرجى إدخال رقم الغرفة للبحث', '⚠️', false);
    return;
  }

  btn.disabled = true;
  btn.innerHTML = '<span class="spinner"></span> جاري البحث...';

  try {
    const data = await API.searchRoom(query);
    if (data.success && data.room) {
      AppState.state.currentSearchedRoom = data.room;
      displayFoundRoom(data.room);
      transitionRoomState('ROOM_FOUND', { room: data.room });
      AppState.showToast(`تم العثور على الغرفة: ${data.room.title}`, '🏠', true);
    } else {
      AppState.showToast(data.message || 'الغرفة غير موجودة أو غير متاحة', '⚠️', false);
    }
  } catch (err) {
    AppState.showToast('خطأ أثناء البحث عن الغرفة: ' + err, '❌', false);
  } finally {
    btn.disabled = false;
    btn.innerHTML = '<span>🔎</span> بحث';
  }
}

function displayFoundRoom(room) {
  document.getElementById('room-title-text').innerText = room.title || `غرفة #${room.roomId}`;
  document.getElementById('room-id-text').innerText = room.roomId;
  document.getElementById('room-hostname-text').innerText = room.userName || 'المضيف';
  document.getElementById('room-online-count').innerText = Number(room.onlineNumber || 0).toLocaleString();

  const coverEl = document.getElementById('room-cover-img');
  if (coverEl) {
    coverEl.src = room.cover || 'https://video.takaglobals.com/apps/default/20230831/headimg_4.png';
    coverEl.onerror = () => {
      coverEl.src = 'https://video.takaglobals.com/apps/default/20230831/headimg_4.png';
    };
  }

  const rpBadge = document.getElementById('room-redpacket-badge');
  if (rpBadge) rpBadge.style.display = room.hasRedPacket ? 'inline-block' : 'none';

  const lockBadge = document.getElementById('room-locked-badge');
  if (lockBadge) lockBadge.style.display = room.passwordRequired ? 'inline-block' : 'none';

  const annBox = document.getElementById('room-announcement-box');
  const annText = document.getElementById('room-announcement-text');
  if (annBox && annText) {
    if (room.announcement && room.announcement.trim()) {
      annText.innerText = room.announcement;
      annBox.style.display = 'block';
    } else {
      annBox.style.display = 'none';
    }
  }
}

function clearRoomSearch() {
  const queryEl = document.getElementById('room-search-query');
  const passEl = document.getElementById('room-password-input');
  if (queryEl) queryEl.value = '';
  if (passEl) passEl.value = '';
  transitionRoomState('IDLE');
}

async function loadPopularRooms() {
  const card = document.getElementById('popular-rooms-card');
  const grid = document.getElementById('popular-rooms-grid');
  if (!card || !grid) return;

  card.style.display = 'block';
  grid.innerHTML = '<div style="color: var(--text-muted); grid-column: 1/-1; text-align: center; padding: 1rem;"><span class="spinner"></span> جاري جلب الغرف الشائعة...</div>';

  try {
    const data = await API.getPopularRooms();
    if (data.success && data.rooms && data.rooms.length > 0) {
      grid.innerHTML = '';
      data.rooms.forEach(rm => {
        const item = document.createElement('div');
        item.className = 'room-popular-item';
        item.onclick = () => selectPopularRoom(rm.roomId);

        const cover = rm.cover || 'https://video.takaglobals.com/apps/default/20230831/headimg_4.png';
        item.innerHTML = `
          <img src="${cover}" class="room-popular-cover" onerror="this.src='https://video.takaglobals.com/apps/default/20230831/headimg_4.png'">
          <div style="flex: 1; min-width: 0;">
            <div style="font-weight: 700; font-size: 0.82rem; white-space: nowrap; overflow: hidden; text-overflow: ellipsis; color: var(--text-main);">
              ${escapeHtml(rm.title)}
            </div>
            <div style="font-size: 0.72rem; color: var(--text-muted);">
              المضيف: ${escapeHtml(rm.userName)}
            </div>
            <div style="font-size: 0.72rem; color: #10B981; font-weight: 700;">
              👥 ${Number(rm.onlineNumber || 0).toLocaleString()} ${rm.hasRedPacket ? '🎁' : ''}
            </div>
          </div>
        `;
        grid.appendChild(item);
      });
    } else {
      grid.innerHTML = '<div style="color: var(--text-muted); grid-column: 1/-1; text-align: center; padding: 1rem;">لم يتم العثور على غرف شائعة حالياً.</div>';
    }
  } catch (err) {
    grid.innerHTML = `<div style="color: var(--danger); grid-column: 1/-1; text-align: center; padding: 1rem;">خطأ في جلب الغرف: ${escapeHtml(String(err))}</div>`;
  }
}

function selectPopularRoom(roomId) {
  document.getElementById('room-search-query').value = roomId;
  searchRoom();
  const popCard = document.getElementById('popular-rooms-card');
  if (popCard) popCard.style.display = 'none';
}

async function enterTargetRoom() {
  const roomInput = (document.getElementById('room-search-query').value || '').trim();
  const targetRoom = AppState.state.currentSearchedRoom;
  const targetRoomId = targetRoom ? targetRoom.roomId : roomInput;
  const password = (document.getElementById('room-password-input').value || '').trim();

  if (!targetRoomId) {
    AppState.showToast('يرجى تحديد أو البحث عن رقم الغرفة أولاً', '⚠️', false);
    return;
  }

  if (AppState.state.selectedRoomAccounts.size === 0) {
    AppState.showToast('يرجى تحديد حساب واحد على الأقل للدخول', '⚠️', false);
    return;
  }

  const selectedBots = Array.from(AppState.state.selectedRoomAccounts);
  const btn = document.getElementById('btn-enter-room');
  btn.disabled = true;
  btn.innerHTML = '<span class="spinner"></span> جاري دخول الحسابات...';

  try {
    const payload = {
      room_id: targetRoomId,
      accounts: selectedBots,
      password: password
    };
    if (targetRoom && targetRoom.userId) {
      payload.host_user_id = targetRoom.userId;
      payload.host_app_id = targetRoom.countryCode || '';
    }

    const data = await API.enterRoom(payload);
    displayRoomResults(data, `نتائج دخول الغرفة #${targetRoomId}`);

    if (data.success) {
      const activeRoom = targetRoom || { roomId: targetRoomId, title: `غرفة #${targetRoomId}` };
      const enteredBots = (data.results || []).filter(r => r.success).map(r => r.name);
      const finalBots = enteredBots.length > 0 ? enteredBots : selectedBots;

      transitionRoomState('IN_ROOM', { room: activeRoom, bots: finalBots });
      AppState.showToast(`دخل ${finalBots.length} بوت إلى الغرفة بنجاح!`, '🚪', true);
    } else {
      AppState.showToast(data.message || 'فشل دخول الغرفة', '❌', false);
    }

    if (window.fetchStats) window.fetchStats();
  } catch (err) {
    AppState.showToast('خطأ أثناء دخول الغرفة: ' + err, '❌', false);
  } finally {
    btn.disabled = false;
    btn.innerHTML = '<span>🚪</span> دخول الحسابات المحددة للغرفة';
  }
}

async function leaveTargetRoom(leaveAll) {
  if (leaveAll) {
    if (!confirm('هل أنت متأكد من رغبتك بإخراج جميع الحسابات من كل الغرف؟')) return;
  } else {
    if (AppState.state.selectedRoomAccounts.size === 0 && AppState.state.inRoomBots.size === 0) {
      AppState.showToast('يرجى تحديد الحسابات المراد إخراجها من الغرفة', '⚠️', false);
      return;
    }
  }

  const btn = leaveAll ? document.getElementById('btn-leave-all-rooms') : document.getElementById('btn-leave-room');
  const origHtml = btn ? btn.innerHTML : '';
  if (btn) {
    btn.disabled = true;
    btn.innerHTML = '<span class="spinner"></span> جاري الخروج...';
  }

  try {
    const botsToLeave = leaveAll 
      ? [] 
      : Array.from(AppState.state.selectedRoomAccounts.size > 0 ? AppState.state.selectedRoomAccounts : AppState.state.inRoomBots);

    const payload = leaveAll ? { all: true } : { accounts: botsToLeave };
    const data = await API.leaveRoom(payload);

    displayRoomResults(data, 'نتائج الخروج من الغرف');

    if (leaveAll || AppState.state.inRoomBots.size === 0) {
      transitionRoomState('IDLE');
    } else {
      botsToLeave.forEach(b => AppState.state.inRoomBots.delete(b));
      if (AppState.state.inRoomBots.size === 0) {
        transitionRoomState('IDLE');
      } else {
        transitionRoomState('IN_ROOM', { room: AppState.state.currentActiveRoom, bots: Array.from(AppState.state.inRoomBots) });
      }
    }

    AppState.showToast('تم تنفيذ أمر الخروج بنجاح', '🚶', true);
    if (window.fetchStats) window.fetchStats();
  } catch (err) {
    AppState.showToast('خطأ أثناء الخروج من الغرفة: ' + err, '❌', false);
  } finally {
    if (btn) {
      btn.disabled = false;
      btn.innerHTML = origHtml;
    }
  }
}

async function sendRoomChat() {
  const room = AppState.state.currentActiveRoom || AppState.state.currentSearchedRoom;
  const roomInput = (document.getElementById('room-search-query').value || '').trim();
  const targetRoomId = room ? room.roomId : roomInput;
  const msgInput = document.getElementById('room-quick-msg');
  const content = (msgInput.value || '').trim();

  if (!targetRoomId) {
    AppState.showToast('يرجى تحديد رقم الغرفة أولاً', '⚠️', false);
    return;
  }

  if (!content) {
    AppState.showToast('يرجى كتابة الرسالة المراد إرسالها', '⚠️', false);
    return;
  }

  const selectedBots = Array.from(AppState.state.inRoomBots.size > 0 ? AppState.state.inRoomBots : AppState.state.selectedRoomAccounts);

  try {
    const data = await API.sendRoomMsg({
      room_id: targetRoomId,
      content: content,
      accounts: selectedBots
    });

    if (data.success) {
      msgInput.value = '';
      AppState.showToast('تم إرسال الرسالة بنجاح إلى شات الغرفة!', '💬', true);
    } else {
      AppState.showToast(data.message || 'تعذر إرسال الرسالة', '⚠️', false);
    }
  } catch (err) {
    AppState.showToast('خطأ أثناء إرسال رسالة الغرفة: ' + err, '❌', false);
  }
}

function displayRoomResults(data, title) {
  const box = document.getElementById('room-results-box');
  const titleEl = document.getElementById('room-results-title');
  const listEl = document.getElementById('room-results-list');
  if (!box || !titleEl || !listEl) return;

  titleEl.innerText = title;
  listEl.innerHTML = '';

  if (data.results && data.results.length > 0) {
    data.results.forEach(res => {
      const row = document.createElement('div');
      row.style.display = 'flex';
      row.style.alignItems = 'center';
      row.style.justifyContent = 'space-between';
      row.style.padding = '0.45rem 0.75rem';
      row.style.borderRadius = '8px';
      row.style.fontSize = '0.82rem';
      row.style.background = res.success ? 'rgba(16, 185, 129, 0.1)' : 'rgba(239, 68, 68, 0.1)';
      row.style.border = res.success ? '1px solid rgba(16, 185, 129, 0.3)' : '1px solid rgba(239, 68, 68, 0.3)';

      row.innerHTML = `
        <span style="font-weight: 700; color: var(--text-main);">
          ${res.success ? '✅' : '❌'} [${escapeHtml(res.nickname || res.name)}]
        </span>
        <span style="color: ${res.success ? '#10B981' : '#EF4444'};">
          ${escapeHtml(res.message || (res.success ? 'نجاح' : 'فشل'))}
        </span>
      `;
      listEl.appendChild(row);
    });
  } else {
    listEl.innerHTML = `<div style="color: var(--text-muted); font-size: 0.85rem;">${data.message || 'تم تنفيذ العملية'}</div>`;
  }

  box.style.display = 'block';
}

function populateRoomMicBots() {
  const select = document.getElementById('room-mic-bot-select');
  if (!select) return;
  const curVal = select.value;
  select.innerHTML = '';
  const ready = (AppState.state.accounts || []).filter(a => a.enabled);
  if (ready.length === 0) {
    select.innerHTML = '<option value="">لا توجد حسابات نشطة</option>';
    return;
  }
  ready.forEach(acc => {
    const opt = document.createElement('option');
    opt.value = acc.name;
    opt.innerText = `${acc.nickname || acc.name} (${acc.name})`;
    select.appendChild(opt);
  });
  if (curVal && ready.some(a => a.name === curVal)) {
    select.value = curVal;
  } else {
    select.value = ready[0].name;
  }
}

function populateRoomGiftSenders() {
  const select = document.getElementById('room-gift-sender-bot');
  if (!select) return;
  const curVal = select.value;
  select.innerHTML = '';
  const ready = (AppState.state.accounts || []).filter(a => a.enabled);
  if (ready.length === 0) {
    select.innerHTML = '<option value="">لا توجد حسابات نشطة</option>';
    return;
  }
  ready.forEach(acc => {
    const opt = document.createElement('option');
    opt.value = acc.name;
    opt.innerText = `${acc.nickname || acc.name} (${acc.name})`;
    select.appendChild(opt);
  });
  if (curVal && ready.some(a => a.name === curVal)) {
    select.value = curVal;
  } else {
    select.value = ready[0].name;
  }
  onRoomGiftSenderChange();
}

function onRoomGiftSenderChange() {
  const select = document.getElementById('room-gift-sender-bot');
  const goldEl = document.getElementById('room-gift-bot-gold');
  if (!select || !goldEl) return;
  const botName = select.value;
  const bot = (AppState.state.accounts || []).find(b => b.name === botName);
  if (bot) {
    goldEl.innerText = `🪙 ${Number(bot.coins || 0).toLocaleString()} عملة`;
  } else {
    goldEl.innerText = '🪙 0';
  }
}

function onRoomGiftTargetChange() {
  const select = document.getElementById('room-gift-target-select');
  const customBox = document.getElementById('room-gift-custom-id-box');
  const multiBox = document.getElementById('room-gift-multi-seats-box');
  if (!select) return;
  const val = select.value;

  if (customBox) customBox.style.display = (val === 'custom') ? 'block' : 'none';
  if (val === 'custom') {
    const input = document.getElementById('room-gift-custom-uid');
    if (input) input.focus();
  }

  if (multiBox) {
    if (val === 'multi_seat') {
      multiBox.style.display = 'block';
      renderMultiSeatCheckboxes();
    } else {
      multiBox.style.display = 'none';
    }
  }
  updateRoomGiftCostDisplay();
}

function renderMultiSeatCheckboxes() {
  const container = document.getElementById('room-gift-multi-seats-list');
  const countEl = document.getElementById('room-gift-multi-count');
  if (!container) return;
  container.innerHTML = '';

  const seats = (AppState.state.roomSeats || []).filter(s => s.isOccupied && s.uid);
  if (seats.length === 0) {
    container.innerHTML = '<div style="color: var(--text-muted); font-size: 0.8rem; padding: 0.5rem;">لا يوجد مقاعد مشغولة حالياً للاختيار</div>';
    if (countEl) countEl.innerText = '(0 محدد)';
    return;
  }

  seats.forEach(s => {
    const label = document.createElement('label');
    label.style.display = 'flex';
    label.style.alignItems = 'center';
    label.style.gap = '0.5rem';
    label.style.fontSize = '0.82rem';
    label.style.cursor = 'pointer';
    label.style.padding = '0.25rem 0.4rem';
    label.style.borderRadius = '6px';
    label.style.background = 'rgba(255,255,255,0.03)';

    const cb = document.createElement('input');
    cb.type = 'checkbox';
    cb.value = s.uid;
    cb.checked = true;
    cb.onchange = () => {
      updateMultiSeatCount();
      updateRoomGiftCostDisplay();
    };

    const span = document.createElement('span');
    span.innerHTML = `<strong>مايك #${s.orderNo}:</strong> ${s.userName} <span style="color:var(--text-muted); font-size:0.75rem;">(ID: ${s.uid})</span>`;

    label.appendChild(cb);
    label.appendChild(span);
    container.appendChild(label);
  });

  updateMultiSeatCount();
}

function updateMultiSeatCount() {
  const countEl = document.getElementById('room-gift-multi-count');
  if (!countEl) return;
  const checked = document.querySelectorAll('#room-gift-multi-seats-list input[type="checkbox"]:checked');
  countEl.innerText = `(${checked.length} محدد)`;
}

async function fetchRoomSeats(roomId) {
  const room = AppState.state.currentActiveRoom || AppState.state.currentSearchedRoom;
  const targetId = roomId || (room ? room.roomId : '');
  if (!targetId) return;

  try {
    const data = await API.getRoomSeats(targetId);
    if (data.success && data.seats) {
      AppState.state.roomSeats = data.seats;
      renderRoomSeats(data.seats);
      updateRoomGiftTargetSelect();
      if (window.PanelManager) {
        window.PanelManager.updateSeats(data.seats);
      }
    }
  } catch (err) {
    console.error('Error fetching room seats:', err);
  }
}

function renderRoomSeats(seats) {
  const container = document.getElementById('room-seats-container');
  if (!container) return;

  if (!seats || seats.length === 0) {
    container.innerHTML = '<div style="grid-column: 1/-1; text-align: center; padding: 1.5rem; color: var(--text-muted);">لا توجد مقاعد صوتية متاحة حالياً.</div>';
    return;
  }

  container.innerHTML = '';
  seats.forEach(s => {
    const card = document.createElement('div');
    const isOccupied = s.isOccupied;
    const isLocked = s.isLocked;

    const myBotsUids = (AppState.state.accounts || []).map(a => String(a.uid));
    const isOurAccount = isOccupied && myBotsUids.includes(String(s.uid));

    card.className = `seat-card ${isOccupied ? 'occupied' : 'empty'} ${isOurAccount ? 'is-bot' : ''}`;
    card.id = `seat-card-${s.orderNo}`;

    let statusLabel = isLocked
      ? '<span style="color: var(--danger); font-size: 0.75rem; font-weight: 700;">🔒 مقفل</span>'
      : (isOccupied 
          ? '<span style="color: #10B981; font-size: 0.75rem; font-weight: 700;">🎙️ متحدث</span>' 
          : '<span style="color: var(--text-muted); font-size: 0.75rem;">شاغر</span>');

    let userContent = '';
    if (isOccupied) {
      const avatarHtml = s.headImg 
        ? `<img src="${s.headImg}" class="seat-avatar" onerror="this.src='https://video.takaglobals.com/apps/default/20230831/headimg_4.png'">`
        : '<div class="seat-avatar" style="background:#1E293B;display:flex;align-items:center;justify-content:center;font-size:1.3rem;">🎙️</div>';

      userContent = `
        <div style="display: flex; align-items: center; gap: 0.65rem;">
          <div class="seat-avatar-wrap">${avatarHtml}</div>
          <div style="flex: 1; min-width: 0;">
            <div style="font-weight: 800; font-size: 0.88rem; color: var(--text-main); white-space: nowrap; overflow: hidden; text-overflow: ellipsis;">
              ${escapeHtml(s.userName || 'مستخدم')}
              ${isOurAccount ? '<span style="color: #3B82F6; font-size: 0.72rem; margin-right: 4px;">(حسابك)</span>' : ''}
            </div>
            <div style="font-size: 0.76rem; color: var(--text-muted);">
              ID: ${s.uid || (s.userId ? s.userId.substring(0, 8) : '--')}
            </div>
          </div>
        </div>
        <div style="display: flex; gap: 0.4rem; margin-top: 0.4rem;">
          <button class="btn btn-secondary btn-sm" onclick="selectSeatForGift(${s.orderNo})" style="flex: 1; font-size: 0.76rem; padding: 0.25rem 0.5rem; background: rgba(236,72,153,0.15); border-color: rgba(236,72,153,0.3); color: #F472B6;">
            <span>🎁</span> إهداء
          </button>
          ${isOurAccount ? `
            <button class="btn btn-warning btn-sm" onclick="leaveRoomMic(${s.orderNo})" style="font-size: 0.76rem; padding: 0.25rem 0.5rem;">
              <span>🚪</span> نزول
            </button>
          ` : ''}
        </div>
      `;
    } else {
      userContent = `
        <div style="text-align: center; padding: 0.75rem 0; color: var(--text-muted);">
          <div style="font-size: 1.5rem; opacity: 0.6; margin-bottom: 0.25rem;">🎙️</div>
          <div style="font-size: 0.8rem;">ميكروفون شاغر</div>
        </div>
        <button class="btn btn-primary btn-sm" onclick="takeRoomMic(${s.orderNo})" style="width: 100%; font-size: 0.8rem; padding: 0.35rem 0.5rem; font-weight: 700;">
          <span>🎤</span> صعود المايك
        </button>
      `;
    }

    card.innerHTML = `
      <div style="display: flex; justify-content: space-between; align-items: center; border-bottom: 1px solid rgba(255,255,255,0.06); padding-bottom: 0.4rem;">
        <span style="font-weight: 800; font-size: 0.82rem; color: var(--gold);">مايك #${s.orderNo}</span>
        ${statusLabel}
      </div>
      ${userContent}
    `;

    container.appendChild(card);
  });
}

function updateRoomGiftTargetSelect() {
  const select = document.getElementById('room-gift-target-select');
  if (!select) return;

  const currentVal = select.value;
  select.innerHTML = '';

  const host = AppState.state.currentActiveRoom || AppState.state.currentSearchedRoom;
  const hostOpt = document.createElement('option');
  hostOpt.value = 'host';
  if (host) {
    hostOpt.innerText = `👑 مضيف الغرفة: ${host.userName || 'المضيف'} (ID: ${host.uid || ''})`;
  } else {
    hostOpt.innerText = '👑 مضيف الغرفة';
  }
  select.appendChild(hostOpt);

  const seats = AppState.state.roomSeats || [];
  const occupiedSeats = seats.filter(s => s.isOccupied);
  if (occupiedSeats.length > 0) {
    const allMicOpt = document.createElement('option');
    allMicOpt.value = 'all_mic';
    allMicOpt.innerText = `🎙️ جميع الجالسين على المايك (${occupiedSeats.length} مقاعد دفعة واحدة)`;
    select.appendChild(allMicOpt);

    const multiSeatOpt = document.createElement('option');
    multiSeatOpt.value = 'multi_seat';
    multiSeatOpt.innerText = `🎯 تحديد عدة مقاعد على المايك...`;
    select.appendChild(multiSeatOpt);

    const group = document.createElement('optgroup');
    group.label = '🎙️ الجالسين على المايك (إرسال فردي)';
    occupiedSeats.forEach(s => {
      const opt = document.createElement('option');
      opt.value = `seat_${s.orderNo}`;
      opt.innerText = `مايك #${s.orderNo}: ${s.userName} (ID: ${s.uid || ''})`;
      group.appendChild(opt);
    });
    select.appendChild(group);
  }

  const customOpt = document.createElement('option');
  customOpt.value = 'custom';
  customOpt.innerText = '✍️ إدخال ID مخصص...';
  select.appendChild(customOpt);

  if (currentVal && Array.from(select.options).some(o => o.value === currentVal)) {
    select.value = currentVal;
  }
  onRoomGiftTargetChange();
}

function selectSeatForGift(orderNo) {
  const select = document.getElementById('room-gift-target-select');
  if (select) {
    select.value = `seat_${orderNo}`;
    onRoomGiftTargetChange();
  }
  const giftCard = document.getElementById('room-gifts-panel-card');
  if (giftCard) {
    giftCard.scrollIntoView({ behavior: 'smooth' });
    giftCard.style.boxShadow = '0 0 20px rgba(236, 72, 153, 0.4)';
    setTimeout(() => { giftCard.style.boxShadow = ''; }, 1200);
  }
}

async function takeRoomMic(seatNo) {
  const room = AppState.state.currentActiveRoom || AppState.state.currentSearchedRoom;
  const roomInput = (document.getElementById('room-search-query').value || '').trim();
  const targetRoomId = room ? room.roomId : roomInput;
  const botSelect = document.getElementById('room-mic-bot-select');
  const selectedBot = botSelect ? botSelect.value : '';

  if (!targetRoomId) {
    AppState.showToast('يرجى تحديد رقم الغرفة أولاً', '⚠️', false);
    return;
  }

  if (!selectedBot) {
    AppState.showToast('يرجى اختيار الحساب المراد صعوده إلى المايك', '⚠️', false);
    return;
  }

  const btn = document.getElementById('btn-take-mic-auto');
  if (btn) {
    btn.disabled = true;
    btn.innerHTML = '<span class="spinner"></span> جاري الصعود...';
  }

  try {
    const data = await API.takeRoomMic({
      room_id: targetRoomId,
      seat_no: seatNo || 0,
      bot: selectedBot
    });
    if (data.success && data.results && data.results.length > 0) {
      const res = data.results[0];
      if (res.success) {
        AppState.showToast(`✅ ${res.message} بنجاح!`, '🎤', true);
      } else {
        AppState.showToast(`⚠️ ${res.message}`, '⚠️', false);
      }
    }
    fetchRoomSeats(targetRoomId);
  } catch (err) {
    AppState.showToast('خطأ أثناء الصعود إلى المايك: ' + err, '❌', false);
  } finally {
    if (btn) {
      btn.disabled = false;
      btn.innerHTML = '<span>🎤</span> صعود المايك المتاح';
    }
  }
}

async function leaveRoomMic(seatNo) {
  const room = AppState.state.currentActiveRoom || AppState.state.currentSearchedRoom;
  const roomInput = (document.getElementById('room-search-query').value || '').trim();
  const targetRoomId = room ? room.roomId : roomInput;
  const botSelect = document.getElementById('room-mic-bot-select');
  const selectedBot = botSelect ? botSelect.value : '';

  if (!targetRoomId) {
    AppState.showToast('يرجى تحديد رقم الغرفة أولاً', '⚠️', false);
    return;
  }

  try {
    const data = await API.leaveRoomMic({
      room_id: targetRoomId,
      seat_no: seatNo || 0,
      bot: selectedBot
    });
    if (data.success && data.results && data.results.length > 0) {
      AppState.showToast(data.results[0].message || 'تم النزول من المايك', '🚪', true);
    }
    fetchRoomSeats(targetRoomId);
  } catch (err) {
    AppState.showToast('خطأ أثناء النزول من المايك: ' + err, '❌', false);
  }
}

function renderRoomGiftsGrid(gifts) {
  const grid = document.getElementById('room-gifts-grid');
  if (!grid) return;
  grid.innerHTML = '';

  gifts.forEach((g, idx) => {
    const item = document.createElement('div');
    item.className = 'gift-item-card' + (idx === 0 ? ' selected' : '');
    item.id = `room-gift-card-${g.id}`;
    item.onclick = () => selectRoomGift(g);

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
      selectRoomGift(g);
    }
  });
}

function selectRoomGift(gift) {
  AppState.state.selectedRoomGift = gift;
  document.querySelectorAll('#room-gifts-grid .gift-item-card').forEach(c => c.classList.remove('selected'));
  const activeCard = document.getElementById(`room-gift-card-${gift.id}`);
  if (activeCard) activeCard.classList.add('selected');
  updateRoomGiftCostDisplay();
}

function setRoomGiftMultiplier(num, btn) {
  AppState.state.roomGiftMultiplier = num;
  document.querySelectorAll('#room-gifts-panel-card .gift-multiplier-btn').forEach(b => b.classList.remove('active'));
  if (btn) btn.classList.add('active');
  updateRoomGiftCostDisplay();
}

function updateRoomGiftCostDisplay() {
  const titleEl = document.getElementById('room-selected-gift-title');
  const costEl = document.getElementById('room-selected-gift-cost');
  if (!titleEl || !costEl) return;

  const gift = AppState.state.selectedRoomGift;
  if (!gift) {
    titleEl.innerText = 'لم يتم الاختيار';
    costEl.innerText = '(0 عملة)';
    return;
  }

  let totalRecipients = 1;
  const targetType = (document.getElementById('room-gift-target-select') || {}).value;
  if (targetType === 'all_mic') {
    totalRecipients = (AppState.state.roomSeats || []).filter(s => s.isOccupied).length || 1;
  } else if (targetType === 'multi_seat') {
    const checked = document.querySelectorAll('#room-gift-multi-seats-list input[type="checkbox"]:checked');
    totalRecipients = checked.length || 1;
  }

  const mult = AppState.state.roomGiftMultiplier || 1;
  const singleCost = (gift.price || 10) * mult;
  const total = singleCost * totalRecipients;

  titleEl.innerText = `${gift.name} × ${mult}${totalRecipients > 1 ? ` (لـ ${totalRecipients} مقاعد)` : ''}`;
  costEl.innerText = `(${Number(total).toLocaleString()} عملة ذهبية 🪙)`;
}

function startRoomCombo() {
  const comboBtn = document.getElementById('btn-room-combo');
  const countEl = document.getElementById('room-combo-multiplier');
  if (!comboBtn || !countEl) return;

  roomComboState.active = true;
  roomComboState.count++;
  countEl.innerText = `×${roomComboState.count}`;
  comboBtn.style.display = 'inline-flex';

  comboBtn.classList.remove('bouncing');
  void comboBtn.offsetWidth;
  comboBtn.classList.add('bouncing');

  if (roomComboState.animFrame) cancelAnimationFrame(roomComboState.animFrame);
  roomComboState.startTime = Date.now();

  function updateProgress() {
    const elapsed = Date.now() - roomComboState.startTime;
    const remaining = Math.max(0, roomComboState.duration - elapsed);
    const fraction = remaining / roomComboState.duration;
    const bar = document.getElementById('room-combo-bar');
    if (bar) bar.style.width = `${fraction * 100}%`;

    if (remaining > 0) {
      roomComboState.animFrame = requestAnimationFrame(updateProgress);
    } else {
      endRoomCombo();
    }
  }
  roomComboState.animFrame = requestAnimationFrame(updateProgress);
}

function endRoomCombo() {
  if (roomComboState.animFrame) cancelAnimationFrame(roomComboState.animFrame);
  roomComboState.active = false;
  roomComboState.count = 0;
  const comboBtn = document.getElementById('btn-room-combo');
  if (comboBtn) comboBtn.style.display = 'none';
  const sendBtn = document.getElementById('btn-send-room-gift');
  if (sendBtn) sendBtn.style.display = 'inline-block';
}

function onRoomComboClick() {
  if (!roomComboState.active) return;
  const comboBtn = document.getElementById('btn-room-combo');
  if (comboBtn) {
    comboBtn.classList.remove('bouncing');
    void comboBtn.offsetWidth;
    comboBtn.classList.add('bouncing');
  }
  submitSendRoomGift(true);
}

async function submitSendRoomGift(isCombo = false) {
  const senderBot = document.getElementById('room-gift-sender-bot').value;
  const targetType = document.getElementById('room-gift-target-select').value;
  const room = AppState.state.currentActiveRoom || AppState.state.currentSearchedRoom;
  const roomInput = (document.getElementById('room-search-query').value || '').trim();
  const roomId = room ? room.roomId : roomInput;
  const gift = AppState.state.selectedRoomGift;
  const mult = AppState.state.roomGiftMultiplier || 1;

  if (!roomId) {
    AppState.showToast('يرجى تحديد أو البحث عن رقم الغرفة أولاً', '⚠️', false);
    return;
  }

  if (!gift) {
    AppState.showToast('يرجى اختيار الهدية المراد إرسالها', '⚠️', false);
    return;
  }

  let sendType = 2;
  let targetUserId = '';
  let targetAppId = '';
  let targetName = '';
  let targetUid = '';
  let receiveUids = [];

  if (targetType === 'all_mic') {
    const occupiedSeats = (AppState.state.roomSeats || []).filter(s => s.isOccupied);
    if (occupiedSeats.length === 0) {
      AppState.showToast('لا يوجد أي شخص جالس على المايك حالياً', '⚠️', false);
      endRoomCombo();
      return;
    }
    sendType = 1;
    targetName = `جميع الجالسين على المايك (${occupiedSeats.length} مقاعد)`;
  } else if (targetType === 'multi_seat') {
    const checked = document.querySelectorAll('#room-gift-multi-seats-list input[type="checkbox"]:checked');
    if (checked.length === 0) {
      AppState.showToast('يرجى تحديد مقعد صوتي واحد على الأقل', '⚠️', false);
      endRoomCombo();
      return;
    }
    sendType = 3;
    receiveUids = Array.from(checked).map(cb => parseInt(cb.value, 10));
    targetName = `${receiveUids.length} مقاعد محددة على المايك`;
  } else if (targetType === 'host') {
    if (!room || !room.userId) {
      AppState.showToast('يرجى البحث عن الغرفة أولاً لجلب بيانات المضيف', '⚠️', false);
      return;
    }
    targetUserId = room.userId;
    targetAppId = room.countryCode || '';
    targetName = room.userName || 'المضيف';
    targetUid = room.uid || '';
    sendType = 2;
  } else if (targetType.startsWith('seat_')) {
    const seatNo = parseInt(targetType.split('_')[1], 10);
    const seat = (AppState.state.roomSeats || []).find(s => s.orderNo === seatNo);
    if (!seat || !seat.userId) {
      AppState.showToast('المقعد المحدد لم يعد مشغولاً', '⚠️', false);
      endRoomCombo();
      return;
    }
    targetUserId = seat.userId;
    targetName = seat.userName;
    targetUid = seat.uid;
    sendType = 2;
  } else if (targetType === 'custom') {
    const uidInput = (document.getElementById('room-gift-custom-uid').value || '').trim();
    if (!uidInput) {
      AppState.showToast('يرجى إدخال معرّف المستخدم (UID) المستهدف', '⚠️', false);
      return;
    }
    targetUid = uidInput;
    sendType = 2;
  }

  const btn = document.getElementById('btn-send-room-gift');
  if (!isCombo && btn) {
    btn.disabled = true;
    btn.innerHTML = '<span class="spinner"></span> إرسال سريع...';
  }

  try {
    const data = await API.sendGift({
      bot: senderBot,
      target_user_id: targetUserId,
      target_app_id: targetAppId,
      target_uid: targetUid,
      target_name: targetName,
      goods_id: gift.id,
      goods_name: gift.name,
      goods_num: mult,
      price: gift.price,
      room_id: roomId,
      send_type: sendType,
      receive_uids: receiveUids
    });

    if (data.success) {
      startRoomCombo();
      const comboLabel = roomComboState.count > 1 ? ` (كومبو ×${roomComboState.count}) 🔥` : '';
      AppState.showToast(`تم إرسال ${gift.name} (×${mult}) إلى [${targetName || targetUid}]${comboLabel}`, '🎁', true);

      if (data.new_coins !== undefined && data.new_coins !== null) {
        AppState.updateAccountCoins(senderBot, data.new_coins);
        onRoomGiftSenderChange();
      }
      if (window.fetchStats) window.fetchStats();
    } else {
      AppState.showToast(data.message || 'تعذر إرسال الهدية', '❌', false);
      endRoomCombo();
    }
  } catch (err) {
    AppState.showToast('خطأ أثناء إرسال الهدية: ' + err, '❌', false);
    endRoomCombo();
  } finally {
    if (!isCombo && btn) {
      btn.disabled = false;
      btn.innerHTML = '<span>🎁</span> إرسال الهدية في الغرفة الآن';
    }
  }
}

// Global Exports
window.initRoomsTab = initRoomsTab;
window.transitionRoomState = transitionRoomState;
window.renderRoomAccountsGrid = renderRoomAccountsGrid;
window.toggleRoomAccount = toggleRoomAccount;
window.selectAllRoomAccounts = selectAllRoomAccounts;
window.updateSelectedRoomCount = updateSelectedRoomCount;
window.searchRoom = searchRoom;
window.displayFoundRoom = displayFoundRoom;
window.clearRoomSearch = clearRoomSearch;
window.loadPopularRooms = loadPopularRooms;
window.selectPopularRoom = selectPopularRoom;
window.enterTargetRoom = enterTargetRoom;
window.leaveTargetRoom = leaveTargetRoom;
window.sendRoomChat = sendRoomChat;
window.displayRoomResults = displayRoomResults;
window.populateRoomMicBots = populateRoomMicBots;
window.populateRoomGiftSenders = populateRoomGiftSenders;
window.onRoomGiftSenderChange = onRoomGiftSenderChange;
window.onRoomGiftTargetChange = onRoomGiftTargetChange;
window.renderMultiSeatCheckboxes = renderMultiSeatCheckboxes;
window.updateMultiSeatCount = updateMultiSeatCount;
window.fetchRoomSeats = fetchRoomSeats;
window.renderRoomSeats = renderRoomSeats;
window.updateRoomGiftTargetSelect = updateRoomGiftTargetSelect;
window.selectSeatForGift = selectSeatForGift;
window.takeRoomMic = takeRoomMic;
window.leaveRoomMic = leaveRoomMic;
window.renderRoomGiftsGrid = renderRoomGiftsGrid;
window.selectRoomGift = selectRoomGift;
window.setRoomGiftMultiplier = setRoomGiftMultiplier;
window.updateRoomGiftCostDisplay = updateRoomGiftCostDisplay;
window.startRoomCombo = startRoomCombo;
window.endRoomCombo = endRoomCombo;
window.onRoomComboClick = onRoomComboClick;
window.submitSendRoomGift = submitSendRoomGift;

// مزامنة رصيد البوت في واجهة الغرفة فور تحديثه
AppState.on('accountBalanceUpdated', ({ bot, coins }) => {
  const select = document.getElementById('room-gift-sender-bot');
  if (select && select.value === bot) {
    const goldEl = document.getElementById('room-gift-bot-gold');
    if (goldEl) goldEl.innerText = `🪙 ${Number(coins || 0).toLocaleString()} عملة`;
  }
});

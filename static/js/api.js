/**
 * Niko Party Dashboard - API Client Module
 * Provides unified, promise-based fetch wrappers for all dashboard backend endpoints.
 * Includes WebSocket manager for real-time events.
 */

const API = {
  async _request(url, options = {}) {
    try {
      const headers = { ...(options.headers || {}) };
      if (!(options.body instanceof FormData) && !headers['Content-Type']) {
        headers['Content-Type'] = 'application/json';
      }
      const response = await fetch(url, {
        headers,
        ...options
      });
      const data = await response.json();
      const payload = data && typeof data === 'object' ? data : {};

      if (!response.ok) {
        const validationMessage = Array.isArray(payload.detail)
          ? payload.detail.map(item => item.msg || String(item)).join(' • ')
          : '';
        return {
          ...payload,
          success: false,
          message: payload.message || validationMessage || `فشل الطلب (${response.status})`,
          status: response.status
        };
      }

      return {
        ...payload,
        status: response.status
      };
    } catch (err) {
      console.error(`API Error on [${url}]:`, err);
      return {
        success: false,
        message: err.message || 'فشل الاتصال بالخادم',
        status: 0
      };
    }
  },

  // ─── Stats & Bots ───
  getStats() {
    return this._request('/api/stats');
  },

  refreshBalance(botName) {
    return this._request('/api/balance/refresh', {
      method: 'POST',
      body: JSON.stringify({ bot: botName })
    });
  },

  refreshAllBalances() {
    return this._request('/api/balance/refresh', {
      method: 'POST',
      body: JSON.stringify({ all: true })
    });
  },

  toggleBot(botName, enabled) {
    return this._request('/api/accounts/toggle', {
      method: 'POST',
      body: JSON.stringify({ bot: botName, enabled })
    });
  },

  deleteBot(botName) {
    return this._request('/api/accounts/delete', {
      method: 'POST',
      body: JSON.stringify({ bot: botName })
    });
  },

  healthCheck(bot = '') {
    return this._request('/api/accounts/health_check', {
      method: 'POST',
      body: JSON.stringify({ bot })
    });
  },

  bindAccount(payload) {
    return this._request('/api/accounts/bind', {
      method: 'POST',
      body: JSON.stringify(payload)
    });
  },

  // ─── Registration ───
  sendOtp(phone, zone, smsType = 1) {
    return this._request('/api/send_otp', {
      method: 'POST',
      body: JSON.stringify({ phone, zone, sms_type: smsType })
    });
  },

  verifyOtp(options = {}) {
    let payload = {};
    if (typeof options === 'object' && options !== null && !Array.isArray(options)) {
      payload = { ...options };
    } else {
      payload = {
        phone: arguments[0],
        zone: arguments[1],
        otp: arguments[2],
        code: arguments[2],
        bot_name: arguments[3],
        nickname: arguments[4],
        gender: arguments[5]
      };
    }
    return this._request('/api/verify_otp', {
      method: 'POST',
      body: JSON.stringify(payload)
    });
  },

  quickRegister(options = {}) {
    let payload = {};
    if (typeof options === 'object' && options !== null && !Array.isArray(options)) {
      payload = { ...options };
    } else {
      payload = {
        zone: arguments[0],
        bot_name: arguments[1],
        nickname: arguments[2],
        gender: arguments[3]
      };
    }
    return this._request('/api/quick_register', {
      method: 'POST',
      body: JSON.stringify(payload)
    });
  },

  loginWithPassword(options = {}) {
    return this._request('/api/login_password', {
      method: 'POST',
      body: JSON.stringify(options)
    });
  },

  // ─── Process & Extractor ───
  startProcess(type, roomId = '') {
    return this._request('/api/process/start', {
      method: 'POST',
      body: JSON.stringify({ type, room_id: roomId })
    });
  },

  stopProcess() {
    return this._request('/api/process/stop', {
      method: 'POST'
    });
  },

  getProcessStatus() {
    return this._request('/api/process/status');
  },

  getLogs() {
    return this._request('/api/logs');
  },

  publishEvent(type, data) {
    return this._request('/api/events/publish', {
      method: 'POST',
      body: JSON.stringify({ type, data })
    });
  },

  extractToken(targetBot, forceAdb = false) {
    return this._request('/api/extract_token', {
      method: 'POST',
      body: JSON.stringify({ bot: targetBot, force_adb: forceAdb })
    });
  },

  // ─── Chat & Gifts ───
  getGifts() {
    return this._request('/api/chat/gifts');
  },

  getImToken(botName) {
    return this._request(`/api/chat/im_token?bot=${encodeURIComponent(botName || '')}`);
  },

  searchUser(query, botName) {
    return this._request('/api/chat/search_user', {
      method: 'POST',
      body: JSON.stringify({ display_id: query, query, bot: botName })
    });
  },

  toggleFollow(targetUserId, follow, botName, targetName, targetAppId) {
    const action = typeof follow === 'string' ? follow : (follow ? 'follow' : 'unfollow');
    return this._request('/api/chat/follow', {
      method: 'POST',
      body: JSON.stringify({
        target_user_id: targetUserId,
        action: action,
        follow: follow,
        bot: botName,
        target_name: targetName,
        target_app_id: targetAppId
      })
    });
  },

  sendChatMessage(bot, targetUserId, content) {
    return this._request('/api/chat/send_msg', {
      method: 'POST',
      body: JSON.stringify({ bot, target_user_id: targetUserId, content })
    });
  },

  sendGreetMessage(bot, targetUserId) {
    return this._request('/api/chat/send_greet', {
      method: 'POST',
      body: JSON.stringify({ bot, target_user_id: targetUserId })
    });
  },

  sendGift(payload) {
    return this._request('/api/chat/send_gift', {
      method: 'POST',
      body: JSON.stringify(payload)
    });
  },

  // ─── Local Contacts ───
  getContacts(search = '') {
    const query = encodeURIComponent(search || '');
    return this._request(`/api/contacts?search=${query}`);
  },

  createContact(payload) {
    return this._request('/api/contacts', {
      method: 'POST',
      body: JSON.stringify(payload)
    });
  },

  updateContact(contactId, payload) {
    return this._request('/api/contacts' + '/' + encodeURIComponent(contactId), {
      method: 'PUT',
      body: JSON.stringify(payload)
    });
  },

  deleteContact(contactId) {
    return this._request('/api/contacts' + '/' + encodeURIComponent(contactId), {
      method: 'DELETE'
    });
  },

  // ─── Room Operations ───
  searchRoom(query, botName) {
    return this._request('/api/room/search', {
      method: 'POST',
      body: JSON.stringify({ query, bot: botName })
    });
  },

  getPopularRooms() {
    return this._request('/api/room/popular');
  },

  enterRoom(payload) {
    return this._request('/api/room/enter', {
      method: 'POST',
      body: JSON.stringify(payload)
    });
  },

  leaveRoom(payload) {
    return this._request('/api/room/leave', {
      method: 'POST',
      body: JSON.stringify(payload)
    });
  },

  sendRoomMsg(payload) {
    return this._request('/api/room/send_msg', {
      method: 'POST',
      body: JSON.stringify(payload)
    });
  },

  getRoomSeats(roomId, botName) {
    return this._request(`/api/room/seats?room_id=${encodeURIComponent(roomId || '')}&bot=${encodeURIComponent(botName || '')}`);
  },

  takeRoomMic(payload) {
    return this._request('/api/room/take_mic', {
      method: 'POST',
      body: JSON.stringify(payload)
    });
  },

  leaveRoomMic(payload) {
    return this._request('/api/room/leave_mic', {
      method: 'POST',
      body: JSON.stringify(payload)
    });
  },

  sendGiftBatch(payload) {
    return this._request('/api/room/send_gift_batch', {
      method: 'POST',
      body: JSON.stringify(payload)
    });
  },

  // ─── WebSocket Manager ───
  _ws: null,
  _wsCallbacks: new Map(),

  connectWebSocket() {
    const protocol = window.location.protocol === 'https:' ? 'wss:' : 'ws:';
    const wsUrl = `${protocol}//${window.location.host}/ws/events`;
    this._ws = new WebSocket(wsUrl);

    this._ws.onopen = () => {
      console.log('[WebSocket] متصل');
      AppState.emit('wsConnected', true);
    };

    this._ws.onclose = () => {
      console.log('[WebSocket] انقطع الاتصال');
      AppState.emit('wsConnected', false);
      // محاولة إعادة الاتصال بعد 3 ثوانٍ
      setTimeout(() => this.connectWebSocket(), 3000);
    };

    this._ws.onerror = (err) => {
      console.error('[WebSocket] خطأ:', err);
    };

    this._ws.onmessage = (event) => {
      try {
        const msg = JSON.parse(event.data);
        const type = msg.type;
        const data = msg.data;

        // استدعاء جميع الاستدعاءات المسجلة لهذا النوع
        if (this._wsCallbacks.has(type)) {
          this._wsCallbacks.get(type).forEach(cb => cb(data));
        }

        // تحديث حالة التطبيق بناءً على نوع الحدث
        AppState.emit('wsMessage', { type, data });

        switch (type) {
          case 'analytics':
            AppState.updateAnalytics(data);
            break;
          case 'fleet_health':
            AppState.updateFleetHealth(data);
            break;
          case 'room_monitor':
            AppState.updateRoomMonitor(data);
            break;
          case 'room_event':
            AppState.addRoomEvent(data);
            break;
          case 'log_entry':
            AppState.addLogEntry(data);
            break;
          case 'stats':
            AppState.updateAccounts(data.accounts || []);
            break;
          case 'balance_update':
            if (data && data.bot && data.coins !== undefined) {
              AppState.updateAccountCoins(data.bot, data.coins);
              if (window.fetchStats) window.fetchStats();
            }
            break;
        }
      } catch (err) {
        console.error('[WebSocket] خطأ في تحليل الرسالة:', err);
      }
    };
  },

  onWebSocket(type, callback) {
    if (!this._wsCallbacks.has(type)) {
      this._wsCallbacks.set(type, []);
    }
    this._wsCallbacks.get(type).push(callback);
  },

  disconnectWebSocket() {
    if (this._ws) {
      this._ws.close();
      this._ws = null;
    }
  },

  sendWebSocket(type, data) {
    if (this._ws && this._ws.readyState === WebSocket.OPEN) {
      this._ws.send(JSON.stringify({ type, data }));
    }
  },

  // ── إدارة الحساب والملف الشخصي والوكالة (Profile & Agency) ─────────────
  getProfile(botName) {
    return this._request(`/api/profile/get?bot=${encodeURIComponent(botName || '')}`);
  },

  updateProfile(payload) {
    return this._request('/api/profile/update', {
      method: 'POST',
      body: JSON.stringify(payload)
    });
  },

  updateAvatar(payload) {
    return this._request('/api/profile/avatar', {
      method: 'POST',
      body: JSON.stringify(payload)
    });
  },

  uploadAvatar(botName, file) {
    const formData = new FormData();
    formData.append('bot', botName || '');
    formData.append('file', file);
    return fetch('/api/profile/upload_avatar', {
      method: 'POST',
      body: formData
    }).then(res => res.json());
  },

  checkAgency(payload) {
    return this._request('/api/agency/check', {
      method: 'POST',
      body: JSON.stringify(payload)
    });
  },

  applyAgency(payload) {
    return this._request('/api/agency/apply', {
      method: 'POST',
      body: JSON.stringify(payload)
    });
  },

  bindAgencyDirect(payload) {
    return this._request('/api/agency/bind', {
      method: 'POST',
      body: JSON.stringify(payload)
    });
  },

  bindInviteCode(payload) {
    return this._request('/api/profile/bind_invite', {
      method: 'POST',
      body: JSON.stringify(payload)
    });
  },

  // ── أمان الحساب وكلمة المرور (Account Security & Password) ─────────────
  sendSecurityOtp(bot, phone, zone = '91', fromSource = 2) {
    return this._request('/api/profile/security/send_otp', {
      method: 'POST',
      body: JSON.stringify({ bot, phone, zone, from_source: fromSource })
    });
  },

  bindAccountPhone(bot, phone, zone, verifyCode) {
    return this._request('/api/profile/security/bind_phone', {
      method: 'POST',
      body: JSON.stringify({ bot, phone, zone, verify_code: verifyCode })
    });
  },

  setAccountPassword(bot, verifyCode, newPwd, enablePwdLogin = true) {
    return this._request('/api/profile/security/set_password', {
      method: 'POST',
      body: JSON.stringify({ bot, verify_code: verifyCode, new_pwd: newPwd, enable_pwd_login: enablePwdLogin })
    });
  },

  updateAccountPwdStatus(bot, status) {
    return this._request('/api/profile/security/pwd_status', {
      method: 'POST',
      body: JSON.stringify({ bot, status })
    });
  },

  getAgencyOfficialLinks(bot) {
    const q = bot ? `?bot=${encodeURIComponent(bot)}` : '';
    return this._request(`/api/profile/agency/links${q}`);
  },

  // ── نشر ومشاركة المنشورات (Moments & Posts) ───────────────────────────
  publishMoment(botName, content, file) {
    const formData = new FormData();
    formData.append('bot', botName || '');
    formData.append('content', content || '');
    if (file) {
      formData.append('file', file);
    }
    return this._request('/api/moments/publish', {
      method: 'POST',
      body: formData
    });
  },

  getMoments(botName, page = 1) {
    return this._request(`/api/moments/list?bot=${encodeURIComponent(botName || '')}&page=${page}`);
  },

  deleteMoment(botName, momentId) {
    return this._request('/api/moments/delete', {
      method: 'POST',
      body: JSON.stringify({ bot: botName, moment_id: momentId })
    });
  }
};

// تهيئة اتصال WebSocket عند التحميل
if (typeof window !== 'undefined') {
  API.connectWebSocket();
}

window.API = API;

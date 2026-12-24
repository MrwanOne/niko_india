/**
 * Niko Party Dashboard - Centralized App State
 * Manages reactive state, room state machine, and event dispatching.
 */

class StateManager {
  constructor() {
    this.state = {
      accounts: [],
      stats: {
        totalAccounts: 0,
        activeAccounts: 0,
        totalCoins: 0,
        totalBeans: 0,
        processRunning: false
      },
      // Room State Machine: 'IDLE' | 'ROOM_FOUND' | 'IN_ROOM'
      roomState: 'IDLE',
      currentSearchedRoom: null,
      currentActiveRoom: null,
      inRoomBots: new Set(),
      roomSeats: [],
      selectedRoomAccounts: new Set(),
      
      // Gifts & Chat State
      giftsCatalog: [],
      selectedChatGift: null,
      chatGiftMultiplier: 1,
      selectedRoomGift: null,
      roomGiftMultiplier: 1,
      currentChatTarget: null,
      rongClient: null,
      imConnected: false,
      activeChatBot: null,

      // Local Contacts State
      contacts: [],
      contactsLoaded: false,

      // Analytics State
      analytics: {
        coinsPerHour: [],
        botROI: [],
        roomEarnings: [],
        doubleRecv: [],
        insights: []
      },

      // Fleet Health State
      fleetHealth: [],

      // Room Monitor State
      roomMonitor: {
        activeRooms: 0,
        pocketsDetected: 0,
        rainEvents: 0,
        socketEvents: 0,
        events: []
      },

      // Logs State
      logs: []
    };

    this.listeners = new Map();
  }

  on(event, callback) {
    if (!this.listeners.has(event)) {
      this.listeners.set(event, []);
    }
    this.listeners.get(event).push(callback);
  }

  subscribe(event, callback) {
    const mapped = event === 'accounts' ? 'accountsUpdated' : event;
    return this.on(mapped, callback);
  }

  emit(event, data) {
    if (this.listeners.has(event)) {
      this.listeners.get(event).forEach(cb => {
        try {
          cb(data);
        } catch (err) {
          console.error(`Error in state event [${event}]:`, err);
        }
      });
    }
  }

  setRoomState(newState, payload = {}) {
    console.log(`[Room State Machine] Transition: ${this.state.roomState} -> ${newState}`, payload);
    this.state.roomState = newState;

    if (newState === 'IDLE') {
      this.state.currentSearchedRoom = null;
      this.state.currentActiveRoom = null;
      this.state.inRoomBots.clear();
      this.state.roomSeats = [];
    } else if (newState === 'ROOM_FOUND') {
      if (payload.room) {
        this.state.currentSearchedRoom = payload.room;
      }
    } else if (newState === 'IN_ROOM') {
      if (payload.room) {
        this.state.currentActiveRoom = payload.room;
      }
      if (payload.bots) {
        payload.bots.forEach(b => this.state.inRoomBots.add(b));
      }
    }

    this.emit('roomStateChanged', {
      state: newState,
      currentSearchedRoom: this.state.currentSearchedRoom,
      currentActiveRoom: this.state.currentActiveRoom,
      inRoomBots: Array.from(this.state.inRoomBots)
    });
  }

  updateAccounts(accounts) {
    this.state.accounts = accounts || [];
    this.emit('accountsUpdated', this.state.accounts);
  }

  getAccount(botName) {
    return this.state.accounts.find(a => a.name === botName);
  }

  updateAccountCoins(botName, newCoins, newBeans) {
    const acc = this.getAccount(botName);
    if (acc) {
      acc.coins = newCoins;
      if (newBeans !== undefined && newBeans !== null) acc.beans = newBeans;
      acc.has_cached_balance = true;
    }
    const goldCard = document.getElementById(`bal-gold-${botName}`);
    if (goldCard) {
      goldCard.innerText = Number(newCoins || 0).toLocaleString();
    }
    if (newBeans !== undefined && newBeans !== null) {
      const beansCard = document.getElementById(`bal-beans-${botName}`);
      if (beansCard) beansCard.innerText = Number(newBeans || 0).toLocaleString();
    }
    this.emit('accountBalanceUpdated', { bot: botName, coins: newCoins, beans: acc ? acc.beans : 0 });
  }

  // ─── Local Contacts ───
  updateContacts(contacts) {
    this.state.contacts = Array.isArray(contacts) ? contacts : [];
    this.state.contactsLoaded = true;
    this.emit('contactsUpdated', this.state.contacts);
  }

  // ─── Analytics ───
  updateAnalytics(data) {
    this.state.analytics = { ...this.state.analytics, ...data };
    this.emit('analyticsUpdated', this.state.analytics);
  }

  // ─── Fleet Health ───
  updateFleetHealth(bots) {
    this.state.fleetHealth = bots || [];
    this.emit('fleetHealthUpdated', this.state.fleetHealth);
  }

  // ─── Room Monitor ───
  updateRoomMonitor(data) {
    this.state.roomMonitor = { ...this.state.roomMonitor, ...data };
    this.emit('roomMonitorUpdated', this.state.roomMonitor);
  }

  addRoomEvent(event) {
    this.state.roomMonitor.events.unshift(event);
    if (this.state.roomMonitor.events.length > 100) {
      this.state.roomMonitor.events.pop();
    }
    this.emit('roomEventAdded', event);
  }

  // ─── Logs ───
  updateLogs(logs) {
    this.state.logs = logs || [];
    this.emit('logsUpdated', this.state.logs);
  }

  addLogEntry(entry) {
    this.state.logs.unshift(entry);
    if (this.state.logs.length > 200) {
      this.state.logs.pop();
    }
    this.emit('logEntryAdded', entry);
  }

  showToast(message, icon = '🎁', isSuccess = true) {
    const box = document.getElementById('fast-toast-box');
    const iconEl = document.getElementById('fast-toast-icon');
    const msgEl = document.getElementById('fast-toast-msg');
    if (!box || !iconEl || !msgEl) return;

    iconEl.textContent = icon;
    msgEl.textContent = message;
    box.style.borderColor = isSuccess ? 'rgba(16, 185, 129, 0.6)' : 'rgba(239, 68, 68, 0.6)';
    box.classList.add('show');

    if (this._toastTimer) clearTimeout(this._toastTimer);
    this._toastTimer = setTimeout(() => {
      box.classList.remove('show');
    }, 2800);
  }
}

window.AppState = new StateManager();
// Backwards compatibility alias
window.appState = window.AppState.state;

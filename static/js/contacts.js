/**
 * Niko Party Dashboard — Local Contacts Module
 * دفتر جهات اتصال محلي مشترك بين البوتات. جميع العمليات CRUD محلية عبر API.
 */

let localContactModalContext = {
  mode: 'create',
  contact: null,
  metadata: {}
};

let localContactsLoadPromise = null;
let localContactsSearchTerm = '';

function getLocalContactAccountUid(user) {
  if (!user) return '';
  return String(user.displayId || user.uid || '').trim();
}

function findLocalContactForTarget(user) {
  const accountUid = getLocalContactAccountUid(user);
  if (!accountUid) return null;

  const contacts = AppState.state.contacts || [];
  const appId = String(user.appId || '').trim();
  const exactMatch = contacts.find(contact => (
    String(contact.account_uid) === accountUid
    && (!appId || !contact.app_id || String(contact.app_id) === appId)
  ));
  if (exactMatch) return exactMatch;

  return contacts.find(contact => String(contact.account_uid) === accountUid) || null;
}

async function initContactsTab() {
  if (!AppState.state.contactsLoaded) {
    await loadLocalContacts();
  } else {
    renderLocalContacts(AppState.state.contacts || []);
  }
}

async function loadLocalContacts(force = false) {
  if (localContactsLoadPromise) {
    const previousResult = await localContactsLoadPromise;
    if (!force) return previousResult;
  }
  if (AppState.state.contactsLoaded && !force) {
    renderLocalContacts(AppState.state.contacts || []);
    return true;
  }

  const grid = document.getElementById('contacts-grid');
  if (grid && force) {
    grid.setAttribute('aria-busy', 'true');
  }

  localContactsLoadPromise = (async () => {
    try {
      const data = await API.getContacts();
      if (!data.success || !Array.isArray(data.contacts)) {
        throw new Error(data.message || 'استجابة غير متوقعة من الخادم');
      }

      AppState.updateContacts(data.contacts);
      filterLocalContacts();
      updateLocalContactCount();
      applyLocalContactLabelToCurrentTarget();
      return true;
    } catch (err) {
      console.error('Error loading local contacts:', err);
      AppState.showToast(
        (err && err.message) || 'تعذر تحميل جهات الاتصال المحلية',
        '⚠️',
        false
      );
      renderLocalContactsError((err && err.message) || 'تعذر تحميل جهات الاتصال');
      return false;
    } finally {
      localContactsLoadPromise = null;
      if (grid) grid.setAttribute('aria-busy', 'false');
    }
  })();

  return localContactsLoadPromise;
}

function filterLocalContacts() {
  const input = document.getElementById('contacts-search');
  localContactsSearchTerm = (input && input.value ? input.value : '').trim().toLowerCase();

  const allContacts = AppState.state.contacts || [];
  const filtered = allContacts.filter(contact => {
    if (!localContactsSearchTerm) return true;
    const haystack = [
      contact.account_uid,
      contact.local_name,
      contact.app_nickname,
      contact.note,
      contact.display_name
    ].map(value => String(value || '').toLowerCase()).join(' ');
    return haystack.includes(localContactsSearchTerm);
  });

  renderLocalContacts(filtered);
  updateContactResultsLabel(filtered.length, allContacts.length);
}

function updateLocalContactCount() {
  const countEl = document.getElementById('contacts-count');
  const total = (AppState.state.contacts || []).length;
  if (countEl) countEl.textContent = String(total);
}

function updateContactResultsLabel(shown, total) {
  const label = document.getElementById('contacts-results-label');
  if (!label) return;
  label.textContent = shown === total
    ? `كل جهات الاتصال (${total})`
    : `عرض ${shown} من ${total}`;
}

function renderLocalContacts(contacts) {
  const grid = document.getElementById('contacts-grid');
  if (!grid) return;

  grid.innerHTML = '';
  updateLocalContactCount();

  if (!Array.isArray(contacts) || contacts.length === 0) {
    grid.appendChild(createLocalContactsEmptyState());
    updateContactResultsLabel(0, (AppState.state.contacts || []).length);
    return;
  }

  contacts.forEach((contact, index) => {
    const card = createLocalContactCard(contact, index);
    grid.appendChild(card);
  });
}

function renderLocalContactsError(message) {
  const grid = document.getElementById('contacts-grid');
  if (!grid) return;

  grid.innerHTML = '';
  const empty = document.createElement('div');
  empty.className = 'contacts-empty';
  empty.innerHTML = `
    <div class="contacts-empty-icon">⚠️</div>
    <strong>تعذر فتح دفتر جهات الاتصال</strong>
    <p></p>
    <button class="btn btn-outline btn-sm" type="button">إعادة المحاولة</button>
  `;
  const paragraph = empty.querySelector('p');
  if (paragraph) paragraph.textContent = message || 'حدث خطأ غير متوقع.';
  const retryButton = empty.querySelector('button');
  if (retryButton) retryButton.addEventListener('click', () => loadLocalContacts(true));
  grid.appendChild(empty);
}

function createLocalContactsEmptyState() {
  const empty = document.createElement('div');
  empty.className = 'contacts-empty';

  const icon = document.createElement('div');
  icon.className = 'contacts-empty-icon';
  icon.textContent = '📇';

  const title = document.createElement('strong');
  title.textContent = localContactsSearchTerm
    ? 'لا توجد نتائج مطابقة'
    : 'دفتر جهات الاتصال فارغ';

  const description = document.createElement('p');
  description.textContent = localContactsSearchTerm
    ? 'جرّب البحث باسم آخر أو رقم حساب أو كلمة من الملاحظة.'
    : 'أضف جهة اتصال برقم حساب، ثم أضف اسماً محلياً وملاحظة خاصة يحفظان على هذا الخادم فقط.';

  const addButton = document.createElement('button');
  addButton.className = 'btn btn-primary btn-sm';
  addButton.type = 'button';
  addButton.textContent = '＋ إضافة جهة اتصال';
  addButton.addEventListener('click', () => openLocalContactModal());

  empty.appendChild(icon);
  empty.appendChild(title);
  empty.appendChild(description);
  empty.appendChild(addButton);
  return empty;
}

function createLocalContactCard(contact, index) {
  const card = document.createElement('article');
  card.className = 'contact-card';
  card.style.animationDelay = `${Math.min(index * 45, 300)}ms`;

  const head = document.createElement('div');
  head.className = 'contact-card-head';
  head.appendChild(createLocalContactAvatar(contact));

  const identity = document.createElement('div');
  identity.className = 'contact-card-identity';

  const displayName = document.createElement('div');
  displayName.className = 'contact-card-name';
  displayName.textContent = contact.display_name || contact.local_name || contact.app_nickname || contact.account_uid;
  identity.appendChild(displayName);

  const appName = String(contact.app_nickname || '').trim();
  if (appName && appName !== displayName.textContent) {
    const appNameEl = document.createElement('div');
    appNameEl.className = 'contact-card-app-name';
    appNameEl.textContent = `في التطبيق: ${appName}`;
    identity.appendChild(appNameEl);
  }

  head.appendChild(identity);
  card.appendChild(head);

  const uidButton = document.createElement('button');
  uidButton.type = 'button';
  uidButton.className = 'contact-card-uid';
  uidButton.title = 'نسخ رقم الحساب';
  uidButton.setAttribute('aria-label', `نسخ رقم الحساب ${contact.account_uid}`);
  uidButton.textContent = `UID ${contact.account_uid}`;
  uidButton.addEventListener('click', () => copyLocalContactUid(contact));
  card.appendChild(uidButton);

  const note = document.createElement('div');
  note.className = 'contact-card-note';
  const noteText = String(contact.note || '').trim();
  note.textContent = noteText || 'لا توجد ملاحظة محلية.';
  if (!noteText) note.classList.add('is-empty');
  card.appendChild(note);

  const actions = document.createElement('div');
  actions.className = 'contact-card-actions';

  const inboxButton = createLocalContactAction('📥', 'صندوق الرسائل', 'contact-action-inbox', () => {
    openLocalContactInbox(contact);
  });
  const chatButton = createLocalContactAction('💬', 'دردشة وهدايا', 'contact-action-chat', () => {
    openLocalContactChat(contact);
  });
  const copyButton = createLocalContactAction('📋', 'نسخ', '', () => {
    copyLocalContactUid(contact);
  });
  const editButton = createLocalContactAction('✏️', 'تعديل', '', () => {
    openLocalContactModal(contact);
  });
  const deleteButton = createLocalContactAction('🗑️', 'حذف', 'contact-action-delete', () => {
    deleteLocalContact(contact);
  });

  actions.appendChild(inboxButton);
  actions.appendChild(chatButton);
  actions.appendChild(copyButton);
  actions.appendChild(editButton);
  actions.appendChild(deleteButton);
  card.appendChild(actions);

  return card;
}

function createLocalContactAvatar(contact) {
  const avatar = document.createElement('div');
  avatar.className = 'contact-avatar';
  const headImg = String(contact.head_img || '').trim();

  if (headImg) {
    const image = document.createElement('img');
    image.src = headImg;
    image.alt = contact.display_name || contact.app_nickname || 'صورة جهة الاتصال';
    image.referrerPolicy = 'no-referrer';
    image.addEventListener('error', () => {
      avatar.textContent = getLocalContactInitials(contact);
    });
    avatar.appendChild(image);
  } else {
    avatar.textContent = getLocalContactInitials(contact);
  }

  return avatar;
}

function getLocalContactInitials(contact) {
  const source = String(contact.local_name || contact.app_nickname || contact.account_uid || '؟').trim();
  const parts = source.split(/\s+/).filter(Boolean);
  if (parts.length > 1) return `${parts[0][0]}${parts[1][0]}`.toUpperCase();
  return source.slice(0, 2).toUpperCase();
}

function createLocalContactAction(icon, label, className, handler) {
  const button = document.createElement('button');
  button.type = 'button';
  button.className = `btn btn-outline btn-sm ${className || ''}`.trim();
  button.innerHTML = `<span>${icon}</span> ${label}`;
  button.addEventListener('click', handler);
  return button;
}

async function copyLocalContactUid(contact) {
  const uid = String(contact.account_uid || '').trim();
  if (!uid) return;

  try {
    if (navigator.clipboard && window.isSecureContext) {
      await navigator.clipboard.writeText(uid);
    } else {
      const helper = document.createElement('textarea');
      helper.value = uid;
      helper.style.position = 'fixed';
      helper.style.opacity = '0';
      document.body.appendChild(helper);
      helper.select();
      document.execCommand('copy');
      helper.remove();
    }
    AppState.showToast(`تم نسخ رقم الحساب ${uid}`, '📋', true);
  } catch (err) {
    AppState.showToast('تعذر نسخ رقم الحساب', '⚠️', false);
  }
}

function openLocalContactChat(contact) {
  const uid = String(contact.account_uid || '').trim();
  if (!uid) return;

  switchTab('chat');
  const input = document.getElementById('chat-target-uid');
  if (input) input.value = uid;
  AppState.state.currentChatTarget = null;
  window.setTimeout(() => {
    if (typeof searchTargetUser === 'function') searchTargetUser();
  }, 0);
}

function openLocalContactInbox(contact) {
  openLocalContactChat(contact);
}

function openLocalContactModal(contact = null, metadata = {}) {
  const modal = document.getElementById('local-contact-modal');
  const form = document.getElementById('local-contact-form');
  const title = document.getElementById('local-contact-modal-title');
  const uidInput = document.getElementById('contact-account-uid');
  const localNameInput = document.getElementById('contact-local-name');
  const noteInput = document.getElementById('contact-note');
  const sourcePreview = document.getElementById('contact-source-preview');
  const sourceName = document.getElementById('contact-source-name');

  if (!modal || !form || !uidInput || !localNameInput || !noteInput) return;

  const isEdit = Boolean(contact && contact.id);
  localContactModalContext = {
    mode: isEdit ? 'edit' : 'create',
    contact: contact || null,
    metadata: metadata || {}
  };

  if (title) {
    title.textContent = isEdit ? 'تعديل جهة الاتصال' : 'إضافة جهة اتصال';
  }
  uidInput.value = String((contact && contact.account_uid) || metadata.account_uid || '').trim();
  uidInput.readOnly = isEdit;
  localNameInput.value = String((contact && contact.local_name) || metadata.local_name || '').trim();
  noteInput.value = String((contact && contact.note) || metadata.note || '').trim();

  const originalAppName = String((contact && contact.app_nickname) || metadata.app_nickname || '').trim();
  if (sourcePreview && sourceName) {
    sourceName.textContent = originalAppName || 'غير متوفر';
    sourcePreview.style.display = originalAppName ? 'flex' : 'none';
  }

  modal.classList.add('is-open');
  modal.setAttribute('aria-hidden', 'false');
  document.body.style.overflow = 'hidden';
  window.setTimeout(() => {
    (isEdit ? localNameInput : uidInput).focus();
  }, 50);
}

function closeLocalContactModal() {
  const modal = document.getElementById('local-contact-modal');
  if (!modal) return;
  modal.classList.remove('is-open');
  modal.setAttribute('aria-hidden', 'true');
  document.body.style.overflow = '';
  localContactModalContext = { mode: 'create', contact: null, metadata: {} };
}

async function submitLocalContact(event) {
  if (event) event.preventDefault();

  const uidInput = document.getElementById('contact-account-uid');
  const localNameInput = document.getElementById('contact-local-name');
  const noteInput = document.getElementById('contact-note');
  const saveButton = document.getElementById('contact-save-button');
  if (!uidInput || !localNameInput || !noteInput) return;

  const accountUid = uidInput.value.trim();
  const localName = localNameInput.value.trim();
  const note = noteInput.value.trim();

  if (!/^\d+$/.test(accountUid)) {
    AppState.showToast('رقم الحساب يجب أن يحتوي على أرقام فقط', '⚠️', false);
    uidInput.focus();
    return;
  }

  if (saveButton) {
    saveButton.disabled = true;
    saveButton.innerHTML = '<span class="spinner"></span> جاري الحفظ...';
  }

  try {
    let data;
    if (localContactModalContext.mode === 'edit' && localContactModalContext.contact) {
      data = await API.updateContact(localContactModalContext.contact.id, {
        local_name: localName,
        note: note
      });
    } else {
      const metadata = localContactModalContext.metadata || {};
      data = await API.createContact({
        account_uid: accountUid,
        local_name: localName,
        note: note,
        app_nickname: String(metadata.app_nickname || '').trim(),
        head_img: String(metadata.head_img || '').trim(),
        platform_uid: metadata.platform_uid || null,
        user_id: String(metadata.user_id || '').trim(),
        app_id: String(metadata.app_id || '').trim()
      });
    }

    if (data.success) {
      closeLocalContactModal();
      await loadLocalContacts(true);
      applyLocalContactLabelToCurrentTarget();
      AppState.showToast(data.message || 'تم حفظ جهة الاتصال', '✅', true);
      return;
    }

    if (data.status === 409 && data.contact) {
      const existing = { ...data.contact };
      if (localName) existing.local_name = localName;
      if (note) existing.note = note;
      closeLocalContactModal();
      AppState.showToast('جهة الاتصال موجودة بالفعل؛ يمكنك تعديل الاسم أو الملاحظة', '📇', false);
      openLocalContactModal(existing);
      return;
    }

    AppState.showToast(data.message || 'تعذر حفظ جهة الاتصال', '⚠️', false);
  } catch (err) {
    console.error('Error saving local contact:', err);
    AppState.showToast('خطأ أثناء حفظ جهة الاتصال', '❌', false);
  } finally {
    if (saveButton) {
      saveButton.disabled = false;
      saveButton.innerHTML = '<span>💾</span> حفظ جهة الاتصال';
    }
  }
}

async function deleteLocalContact(contact) {
  const displayName = contact.display_name || contact.account_uid;
  const confirmed = window.confirm(
    `هل تريد حذف جهة الاتصال "${displayName}" من الدفتر المحلي؟`
  );
  if (!confirmed) return;

  try {
    const data = await API.deleteContact(contact.id);
    if (!data.success) {
      AppState.showToast(data.message || 'تعذر حذف جهة الاتصال', '⚠️', false);
      return;
    }
    await loadLocalContacts(true);
    applyLocalContactLabelToCurrentTarget();
    AppState.showToast(data.message || 'تم حذف جهة الاتصال', '🗑️', true);
  } catch (err) {
    console.error('Error deleting local contact:', err);
    AppState.showToast('خطأ أثناء حذف جهة الاتصال', '❌', false);
  }
}

function openLocalContactModalForTarget(user) {
  if (!user) {
    AppState.showToast('ابحث عن الحساب أولاً ثم احفظه في جهات الاتصال', '⚠️', false);
    return;
  }

  const existing = findLocalContactForTarget(user);
  if (existing) {
    openLocalContactModal(existing);
    AppState.showToast('الحساب محفوظ محلياً؛ يمكنك تعديل الاسم أو الملاحظة', '📇', false);
    return;
  }

  const accountUid = getLocalContactAccountUid(user);
  if (!accountUid) {
    AppState.showToast('رقم الحساب غير متوفر', '⚠️', false);
    return;
  }

  openLocalContactModal(null, {
    account_uid: accountUid,
    platform_uid: Number(user.uid) || null,
    user_id: String(user.userId || '').trim(),
    app_id: String(user.appId || '').trim(),
    app_nickname: String(user.nickname || '').trim(),
    head_img: String(user.headImg || '').trim(),
    local_name: String(user.nickname || '').trim(),
    note: ''
  });
}

function applyLocalContactLabelToCurrentTarget() {
  const target = AppState.state.currentChatTarget;
  if (!target) return;
  if (typeof window.applyLocalContactLabelToChatTarget === 'function') {
    window.applyLocalContactLabelToChatTarget(target);
  }
}

function setupLocalContactModalEvents() {
  const modal = document.getElementById('local-contact-modal');
  if (!modal) return;

  modal.addEventListener('click', event => {
    if (event.target === modal) closeLocalContactModal();
  });

  document.addEventListener('keydown', event => {
    if (event.key === 'Escape' && modal.classList.contains('is-open')) {
      closeLocalContactModal();
    }
  });
}

// Global Exports
window.initContactsTab = initContactsTab;
window.loadLocalContacts = loadLocalContacts;
window.filterLocalContacts = filterLocalContacts;
window.openLocalContactModal = openLocalContactModal;
window.closeLocalContactModal = closeLocalContactModal;
window.submitLocalContact = submitLocalContact;
window.deleteLocalContact = deleteLocalContact;
window.openLocalContactModalForTarget = openLocalContactModalForTarget;
window.applyLocalContactLabelToCurrentTarget = applyLocalContactLabelToCurrentTarget;
window.findLocalContactForTarget = findLocalContactForTarget;
window.openLocalContactInbox = openLocalContactInbox;

if (document.readyState === 'loading') {
  document.addEventListener('DOMContentLoaded', setupLocalContactModalEvents);
} else {
  setupLocalContactModalEvents();
}

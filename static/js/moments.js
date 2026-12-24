/**
 * static/js/moments.js — إدارة نشر ومشاركة المنشورات (Moments & Posts)
 */

let selectedMomentFile = null;
let currentMomentsBot = '';

function initMomentsModule() {
  populateMomentsBotSelect();

  // الاستماع لتغيير وتحديث الحسابات في AppState
  if (typeof AppState !== 'undefined' && typeof AppState.on === 'function') {
    AppState.on('accountsUpdated', () => {
      populateMomentsBotSelect();
    });
  }

  const fileInput = document.getElementById('moment-file-input');
  const dropZone = document.getElementById('moment-drop-zone');

  if (fileInput) {
    fileInput.addEventListener('change', (e) => {
      if (e.target.files && e.target.files[0]) {
        handleMomentFile(e.target.files[0]);
      }
    });
  }

  if (dropZone) {
    ['dragenter', 'dragover'].forEach(eventName => {
      dropZone.addEventListener(eventName, (e) => {
        e.preventDefault();
        e.stopPropagation();
        dropZone.style.borderColor = 'var(--primary, #3B82F6)';
        dropZone.style.background = 'rgba(59, 130, 246, 0.08)';
      }, false);
    });

    ['dragleave', 'drop'].forEach(eventName => {
      dropZone.addEventListener(eventName, (e) => {
        e.preventDefault();
        e.stopPropagation();
        dropZone.style.borderColor = 'rgba(255, 255, 255, 0.15)';
        dropZone.style.background = 'rgba(0, 0, 0, 0.2)';
      }, false);
    });

    dropZone.addEventListener('drop', (e) => {
      const dt = e.dataTransfer;
      const files = dt.files;
      if (files && files[0]) {
        handleMomentFile(files[0]);
      }
    }, false);
  }
}

async function populateMomentsBotSelect() {
  const select = document.getElementById('moments-bot-select');
  if (!select) return;

  let accounts = (AppState.state && AppState.state.accounts ? AppState.state.accounts : []).filter(a => a.enabled);

  // إذا لم تكن الحسابات محملة بعد في الحالة المركزية، نقوم بجلبها فوراً من الخادم
  if (accounts.length === 0 && typeof API !== 'undefined' && typeof API.getStats === 'function') {
    try {
      const stats = await API.getStats();
      if (stats && Array.isArray(stats.accounts)) {
        if (typeof AppState.updateAccounts === 'function') {
          AppState.updateAccounts(stats.accounts);
        } else if (AppState.state) {
          AppState.state.accounts = stats.accounts;
        }
        accounts = stats.accounts.filter(a => a.enabled);
      }
    } catch (err) {
      console.warn('تعذر تحميل الحسابات تلقائياً لتبويبة المنشورات:', err);
    }
  }

  const currentVal = select.value || currentMomentsBot;

  select.innerHTML = '';
  if (accounts.length === 0) {
    select.innerHTML = '<option value="">لا توجد بوتات مفعلة</option>';
    return;
  }

  accounts.forEach(acc => {
    const opt = document.createElement('option');
    opt.value = acc.name;
    const isFemale = (acc.sex === 0 || acc.sex === '0' || acc.sex === 2 || acc.sex === '2' || acc.gender === 0 || acc.gender === 2 || acc.gender === 'female');
    const genderTag = isFemale ? '👧' : '👦';
    opt.textContent = `${genderTag} ${acc.nickname || acc.name} (${acc.name})`;
    select.appendChild(opt);
  });

  if (currentVal && accounts.some(a => a.name === currentVal)) {
    select.value = currentVal;
  } else {
    select.value = accounts[0].name;
  }

  currentMomentsBot = select.value;
  loadMomentsList();
}

function onMomentsBotChange() {
  const select = document.getElementById('moments-bot-select');
  if (!select) return;
  currentMomentsBot = select.value;
  loadMomentsList();
}

function handleMomentFile(file) {
  if (!file) return;

  const validTypes = ['image/jpeg', 'image/png', 'image/webp'];
  if (!validTypes.includes(file.type) && !/\.(jpe?g|png|webp)$/i.test(file.name)) {
    AppState.showToast('صيغة الملف غير مدعومة. يرجى اختيار صورة JPG أو PNG أو WebP', '❌', false);
    return;
  }

  if (file.size > 15 * 1024 * 1024) {
    AppState.showToast('حجم الصورة كبير جداً (الحد الأقصى 15 ميجابايت)', '⚠️', false);
    return;
  }

  selectedMomentFile = file;

  const previewBox = document.getElementById('moment-preview-box');
  const previewImg = document.getElementById('moment-preview-img');
  const previewMeta = document.getElementById('moment-preview-meta');
  const publishBtn = document.getElementById('btn-publish-moment');
  const warnText = document.getElementById('moment-no-image-warning');

  const reader = new FileReader();
  reader.onload = function(e) {
    if (previewImg) previewImg.src = e.target.result;
    if (previewBox) previewBox.style.display = 'flex';
    if (previewMeta) {
      const sizeKB = Math.round(file.size / 1024);
      previewMeta.textContent = `${file.name} (${sizeKB} KB)`;
    }
    if (publishBtn) publishBtn.disabled = false;
    if (warnText) warnText.style.display = 'none';
  };
  reader.readAsDataURL(file);
}

function removeMomentImage() {
  selectedMomentFile = null;
  const fileInput = document.getElementById('moment-file-input');
  if (fileInput) fileInput.value = '';

  const previewBox = document.getElementById('moment-preview-box');
  const previewImg = document.getElementById('moment-preview-img');
  const publishBtn = document.getElementById('btn-publish-moment');
  const warnText = document.getElementById('moment-no-image-warning');

  if (previewImg) previewImg.src = '';
  if (previewBox) previewBox.style.display = 'none';
  if (publishBtn) publishBtn.disabled = true;
  if (warnText) warnText.style.display = 'block';
}

async function publishMoment() {
  if (!selectedMomentFile) {
    AppState.showToast('لا يمكن نشر منشور بدون صورة! السيرفر يتطلب صورة واحدة على الأقل.', '⚠️', false);
    return;
  }

  const select = document.getElementById('moments-bot-select');
  const botName = select ? select.value : currentMomentsBot;
  if (!botName) {
    AppState.showToast('يرجى اختيار الحساب المطلوب النشر منه', '⚠️', false);
    return;
  }

  const contentEl = document.getElementById('moment-content-input');
  const content = contentEl ? contentEl.value.trim() : '';

  const publishBtn = document.getElementById('btn-publish-moment');
  if (publishBtn) {
    publishBtn.disabled = true;
    publishBtn.innerHTML = '<span>⏳</span> جاري الرفع والنشر بالسيرفر...';
  }

  try {
    const res = await API.publishMoment(botName, content, selectedMomentFile);
    if (res.success) {
      AppState.showToast(res.message || 'تم نشر ومشاركة المنشور بنجاح! 🎉', '✅', false);

      // تنظيف النموذج
      removeMomentImage();
      if (contentEl) contentEl.value = '';

      // إعادة تحميل قائمة المنشورات
      await loadMomentsList();
    } else {
      AppState.showToast(res.message || 'فشل نشر المنشور في السيرفر', '❌', false);
    }
  } catch (err) {
    console.error('Publish moment error:', err);
    AppState.showToast(`خطأ أثناء النشر: ${err}`, '❌', false);
  } finally {
    if (publishBtn) {
      publishBtn.disabled = !selectedMomentFile;
      publishBtn.innerHTML = '<span>🚀</span> نشر ومشاركة المنشور';
    }
  }
}

async function loadMomentsList() {
  const select = document.getElementById('moments-bot-select');
  const botName = select ? select.value : currentMomentsBot;
  const feed = document.getElementById('moments-feed-container');
  const loader = document.getElementById('moments-feed-loading');

  if (!botName) {
    if (feed) feed.innerHTML = '<div style="color: var(--text-muted); text-align: center; padding: 2rem;">يرجى اختيار حساب لعرض منشوراته</div>';
    return;
  }

  if (loader) loader.style.display = 'block';
  if (feed) feed.style.display = 'none';

  try {
    const res = await API.getMoments(botName, 1);
    if (loader) loader.style.display = 'none';
    if (!feed) return;

    feed.style.display = 'grid';
    feed.innerHTML = '';

    if (!res.success || !res.moments || res.moments.length === 0) {
      feed.innerHTML = `
        <div style="grid-column: 1 / -1; text-align: center; padding: 3rem 1rem; color: #94A3B8; background: rgba(0,0,0,0.2); border: 1px dashed rgba(255,255,255,0.1); border-radius: 12px;">
          <div style="font-size: 2.5rem; margin-bottom: 0.5rem;">📸</div>
          <div style="font-size: 1.05rem; font-weight: 600; color: #E2E8F0;">لا توجد منشورات لهذا الحساب حتى الآن</div>
          <div style="font-size: 0.85rem; margin-top: 0.3rem;">استخدم النموذج أعلاه لنشر أول صورة ومشاركتها في التطبيق!</div>
        </div>
      `;
      return;
    }

    res.moments.forEach(m => {
      const card = document.createElement('div');
      card.className = 'moment-card';
      card.style.background = 'rgba(30, 41, 59, 0.7)';
      card.style.border = '1px solid rgba(255, 255, 255, 0.08)';
      card.style.borderRadius = '14px';
      card.style.padding = '1.25rem';
      card.style.display = 'flex';
      card.style.flexDirection = 'column';
      card.style.gap = '0.85rem';
      card.style.boxShadow = '0 4px 15px rgba(0,0,0,0.25)';

      const imgHtml = (m.pictures && m.pictures.length > 0)
        ? `<div style="border-radius: 10px; overflow: hidden; background: #0F172A; max-height: 280px; display: flex; align-items: center; justify-content: center;">
            <a href="${m.pictures[0]}" target="_blank" title="عرض الصورة الأصلية">
              <img src="${m.pictures[0]}" style="width: 100%; height: auto; max-height: 280px; object-fit: contain; cursor: zoom-in;" loading="lazy">
            </a>
          </div>`
        : '';

      const contentText = m.content
        ? `<div style="font-size: 0.95rem; color: #F1F5F9; line-height: 1.5; white-space: pre-wrap; word-break: break-word;">${escapeHtml(m.content)}</div>`
        : '<div style="font-size: 0.85rem; color: #64748B; font-style: italic;">منشور صورة بدون نص</div>';

      card.innerHTML = `
        <div style="display: flex; justify-content: space-between; align-items: center; border-bottom: 1px solid rgba(255,255,255,0.06); padding-bottom: 0.6rem;">
          <div style="font-size: 0.8rem; color: #94A3B8; display: flex; align-items: center; gap: 6px;">
            <span>🕒</span>
            <span>${m.created_at || 'تاريخ غير معروف'}</span>
          </div>
          <button class="btn btn-danger btn-sm" style="font-size: 0.75rem; padding: 0.2rem 0.6rem;" onclick="deleteMomentPrompt('${m.moment_id}')" title="حذف المنشور من التطبيق">
            🗑️ حذف
          </button>
        </div>

        ${contentText}
        ${imgHtml}

        <div style="display: flex; justify-content: space-between; align-items: center; padding-top: 0.5rem; border-top: 1px solid rgba(255,255,255,0.06); font-size: 0.8rem; color: #94A3B8;">
          <div style="display: flex; align-items: center; gap: 4px; color: #F43F5E; font-weight: 600;">
            <span>❤️</span>
            <span>${m.like_num || 0} إعجاب</span>
          </div>
          <div style="font-size: 0.75rem; color: #64748B;">ID: ${m.moment_id}</div>
        </div>
      `;

      feed.appendChild(card);
    });

  } catch (err) {
    if (loader) loader.style.display = 'none';
    if (feed) {
      feed.style.display = 'block';
      feed.innerHTML = `<div style="color: #EF4444; text-align: center; padding: 2rem;">خطأ أثناء جلب المنشورات: ${err}</div>`;
    }
  }
}

async function deleteMomentPrompt(momentId) {
  if (!momentId) return;
  if (!confirm('هل أنت متأكد من رغبتك في حذف هذا المنشور نهائياً من خوادم التطبيق؟')) {
    return;
  }

  const select = document.getElementById('moments-bot-select');
  const botName = select ? select.value : currentMomentsBot;

  try {
    const res = await API.deleteMoment(botName, momentId);
    if (res.success) {
      AppState.showToast('تم حذف المنشور بنجاح', '✅', false);
      await loadMomentsList();
    } else {
      AppState.showToast(res.message || 'فشل حذف المنشور', '❌', false);
    }
  } catch (err) {
    AppState.showToast(`خطأ في الحذف: ${err}`, '❌', false);
  }
}

function escapeHtml(str) {
  if (!str) return '';
  return str.replace(/[&<>"']/g, function(m) {
    return {
      '&': '&amp;',
      '<': '&lt;',
      '>': '&gt;',
      '"': '&quot;',
      "'": '&#039;'
    }[m];
  });
}

// التصدير للنافذة العامة
window.initMomentsModule = initMomentsModule;
window.onMomentsBotChange = onMomentsBotChange;
window.handleMomentFile = handleMomentFile;
window.removeMomentImage = removeMomentImage;
window.publishMoment = publishMoment;
window.loadMomentsList = loadMomentsList;
window.deleteMomentPrompt = deleteMomentPrompt;

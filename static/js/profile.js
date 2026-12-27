/**
 * Niko Party Dashboard - Profile & Account Management Module (قسم أنا / حسابي)
 * Handles full account details, avatar presets, agency checking/joining, and invite code binding.
 */

// الأفتارات الرسمية المعتمدة في تطبيق Niko Party
const NIKO_OFFICIAL_AVATARS = [
  { id: 1, name: 'أفتار رسمي 1', url: 'https://video.takaglobals.com/apps/default/20230831/headimg_1.png' },
  { id: 2, name: 'أفتار رسمي 2', url: 'https://video.takaglobals.com/apps/default/20230831/headimg_2.png' },
  { id: 3, name: 'أفتار رسمي 3', url: 'https://video.takaglobals.com/apps/default/20230831/headimg_3.png' },
  { id: 4, name: 'أفتار رسمي 4', url: 'https://video.takaglobals.com/apps/default/20230831/headimg_4.png' },
  { id: 5, name: 'أفتار رسمي 5', url: 'https://video.takaglobals.com/apps/default/20230831/headimg_5.png' },
  { id: 6, name: 'أفتار رسمي 6', url: 'https://video.takaglobals.com/apps/default/20230831/headimg_6.png' },
  { id: 7, name: 'أفتار رسمي 7', url: 'https://video.takaglobals.com/apps/default/20230831/headimg_7.png' },
  { id: 8, name: 'أفتار رسمي 8', url: 'https://video.takaglobals.com/apps/default/20230831/headimg_8.png' },
];

let currentProfileData = null;
let profileInitialized = false;

// الاستماع لتحديثات الحسابات لإعادة ملء القائمة المنسدلة تلقائياً
if (typeof AppState !== 'undefined' && AppState.on) {
  AppState.on('accountsUpdated', () => {
    populateProfileBotSelector();
  });

  AppState.on('accountBalanceUpdated', ({ bot, coins, beans }) => {
    const select = document.getElementById('profile-bot-select');
    if (select && select.value === bot) {
      const goldEl = document.getElementById('profile-coins-val');
      if (goldEl && coins !== undefined && coins !== null) {
        goldEl.textContent = Number(coins || 0).toLocaleString();
      }
      if (beans !== undefined && beans !== null) {
        const beansEl = document.getElementById('profile-beans-val');
        if (beansEl) {
          beansEl.textContent = Number(beans || 0).toLocaleString();
        }
      }
    }
  });
}

function initProfileTab() {
  populateProfileBotSelector();
  const select = document.getElementById('profile-bot-select');
  if (select && select.value) {
    loadBotProfile(select.value);
  }
}

function populateProfileBotSelector() {
  const select = document.getElementById('profile-bot-select');
  if (!select) return;

  const accounts = AppState.state.accounts || [];
  const currentVal = select.value;
  select.innerHTML = '';

  if (accounts.length === 0) {
    select.innerHTML = '<option value="">لا توجد حسابات متاحة</option>';
    return;
  }

  accounts.forEach(acc => {
    const opt = document.createElement('option');
    opt.value = acc.name;
    const nick = acc.nickname ? `${acc.nickname} (${acc.name})` : acc.name;
    const coins = (acc.coins || 0).toLocaleString();
    opt.textContent = `🤖 ${nick} — 🪙 ${coins}`;
    select.appendChild(opt);
  });

  if (currentVal && accounts.some(a => a.name === currentVal)) {
    select.value = currentVal;
  } else if (accounts.length > 0) {
    select.value = accounts[0].name;
  }
}

async function loadBotProfile(botName) {
  if (!botName) {
    const select = document.getElementById('profile-bot-select');
    botName = select ? select.value : '';
  }
  if (!botName) return;

  const refreshBtn = document.getElementById('profile-refresh-btn');
  if (refreshBtn) {
    refreshBtn.disabled = true;
    refreshBtn.innerHTML = '<span>⏳</span> جاري التحميل...';
  }

  try {
    const res = await API.getProfile(botName);
    if (!res.success || !res.profile) {
      AppState.showToast(res.message || 'فشل جلب بيانات الملف الشخصي', '❌', false);
      return;
    }

    currentProfileData = res.profile;
    renderProfileView(res.profile);
    AppState.showToast('تم تحديث بيانات الملف الشخصي', '✅', false);
  } catch (err) {
    console.error('Profile fetch error:', err);
    AppState.showToast('خطأ أثناء جلب الملف الشخصي: ' + err, '❌', false);
  } finally {
    if (refreshBtn) {
      refreshBtn.disabled = false;
      refreshBtn.innerHTML = '<span>🔄</span> تحديث من السيرفر';
    }
  }
}

function renderProfileView(p) {
  // 1. الصورة والاسم والشارات والتطبيق
  const avatarEl = document.getElementById('profile-avatar-img');
  const nickEl = document.getElementById('profile-nickname-badge');
  const appBadge = document.getElementById('profile-app-badge');
  const levelEl = document.getElementById('profile-level-badge');
  const idEl = document.getElementById('profile-id-text');
  const genderBadge = document.getElementById('profile-gender-badge');
  const genderReadonly = document.getElementById('profile-gender-readonly-text');

  if (avatarEl) {
    avatarEl.src = p.head_img || 'https://video.takaglobals.com/apps/default/20230831/headimg_1.png';
  }
  if (nickEl) nickEl.textContent = p.nickname || p.bot;
  if (levelEl) levelEl.textContent = `Lv.${p.level || 1}`;
  if (idEl) idEl.textContent = p.display_id || p.uid || '—';

  // شارة التطبيق (Niko vs Taka Lite)
  if (appBadge) {
    appBadge.textContent = p.app_label || (p.app_name === 'takalite' ? '🌟 Taka Lite' : '🎪 Niko Party');
    if (p.app_name === 'takalite') {
      appBadge.style.color = '#F59E0B';
      appBadge.style.borderColor = 'rgba(245, 158, 11, 0.4)';
      appBadge.style.background = 'rgba(245, 158, 11, 0.15)';
    } else {
      appBadge.style.color = '#60A5FA';
      appBadge.style.borderColor = 'rgba(59, 130, 246, 0.4)';
      appBadge.style.background = 'rgba(59, 130, 246, 0.15)';
    }
  }

  // الجنس محدد عند التسجيل (0 = أنثى، 1 = ذكر في Niko Party، ودعم 2 كأنثى للتوافق)
  const isFemale = (p.sex === 0 || p.sex === '0' || p.sex === 2 || p.sex === '2' || p.gender === 'female' || p.gender === 0 || p.gender === '0' || p.gender === 2 || p.gender === '2');
  const genderText = isFemale ? '👧 أنثى' : '👦 ذكر';
  if (genderBadge) {
    genderBadge.textContent = genderText;
    if (isFemale) {
      genderBadge.style.color = '#F472B6';
      genderBadge.style.borderColor = 'rgba(244, 114, 182, 0.4)';
      genderBadge.style.background = 'rgba(244, 114, 182, 0.15)';
    } else {
      genderBadge.style.color = '#60A5FA';
      genderBadge.style.borderColor = 'rgba(59, 130, 246, 0.4)';
      genderBadge.style.background = 'rgba(59, 130, 246, 0.15)';
    }
  }

  // 2. بطاقات الأرصدة والمستويات
  const goldEl = document.getElementById('profile-coins-val');
  const beansEl = document.getElementById('profile-beans-val');
  const richEl = document.getElementById('profile-rich-val');
  const charmEl = document.getElementById('profile-charm-val');
  const fansEl = document.getElementById('profile-fans-val');
  const followsEl = document.getElementById('profile-follows-val');

  if (goldEl) goldEl.textContent = Number(p.coins || 0).toLocaleString();
  if (beansEl) beansEl.textContent = Number(p.beans || 0).toLocaleString();
  if (richEl) richEl.textContent = `Lv.${p.rich_level || 0}`;
  if (charmEl) charmEl.textContent = `Lv.${p.charm_level || 0}`;
  if (fansEl) fansEl.textContent = Number(p.fans_count || 0).toLocaleString();
  if (followsEl) followsEl.textContent = Number(p.follow_count || 0).toLocaleString();

  // 3. عرض البيانات الشخصية (Summary View)
  const viewNick = document.getElementById('profile-view-nick');
  const viewGender = document.getElementById('profile-view-gender');
  const viewCountry = document.getElementById('profile-view-country');
  const viewPhone = document.getElementById('profile-view-phone');
  const viewBio = document.getElementById('profile-view-bio');

  if (viewNick) viewNick.textContent = p.nickname || p.bot || '—';
  if (viewGender) {
    viewGender.textContent = genderText;
    viewGender.style.color = isFemale ? '#F472B6' : '#60A5FA';
  }
  if (viewCountry) viewCountry.textContent = p.country_code || '—';
  if (viewPhone) {
    viewPhone.textContent = p.phone ? `${p.phone_zone || ''} ${p.phone}` : 'غير مرتبط بهاتف';
  }
  const secPhoneInput = document.getElementById('sec-bind-phone');
  const secZoneInput = document.getElementById('sec-bind-zone');
  if (secPhoneInput && p.phone) secPhoneInput.value = p.phone;
  if (secZoneInput && p.phone_zone) secZoneInput.value = String(p.phone_zone).replace(/^\+/, '');
  if (viewBio) viewBio.textContent = p.description || 'لا توجد نبذة شخصية مسجلة';

  // ملء حقول المودال أيضاً مسبقاً
  const nickInput = document.getElementById('profile-input-nick');
  const countryInput = document.getElementById('profile-input-country');
  const bioInput = document.getElementById('profile-input-bio');
  if (nickInput) nickInput.value = p.nickname || '';
  if (countryInput) countryInput.value = p.country_code || 'IN';
  if (bioInput) bioInput.value = p.description || '';

  // 4. بطاقة دعوة المضيف لإرسالها للوكيل
  const hostInviteUid = document.getElementById('host-invite-uid');
  const hostInviteCode = document.getElementById('host-invite-code');
  if (hostInviteUid) hostInviteUid.textContent = p.display_id || p.uid || '—';
  if (hostInviteCode) hostInviteCode.textContent = p.invite_code || p.display_id || '—';

  // 5. حالة الوكالة ومركز المضيف (Host Center)
  const agencyStatusEl = document.getElementById('profile-agency-status');
  const agencyBadge = document.getElementById('profile-agency-badge');
  const hostSection = document.getElementById('host-center-section');
  const joinSection = document.getElementById('agency-join-section');

  const isBound = Boolean(p.is_agency_bound || p.is_host || p.is_agent || p.agency_name || p.agency_id);
  const realAgencyName = p.agency_name || (p.agency_id ? `وكالة (ID: ${p.agency_id})` : 'وكالة معتمدة');

  if (isBound) {
    if (agencyBadge) {
      agencyBadge.className = 'agency-tag bound';
      agencyBadge.textContent = p.is_agent ? '👑 وكيل معتمد' : (p.is_host ? '🌟 مضيف رسمي' : '● منضم لوكالة');
    }
    if (agencyStatusEl) {
      const roleName = p.is_agent ? 'وكيل معتمد' : (p.is_host ? 'مضيف رسمي' : 'عضو وكالة');
      agencyStatusEl.innerHTML = `
        <div style="color: #10B981; font-weight: bold; margin-bottom: 4px;">✅ هذا الحساب مسجل تحت وكالة رسمية (${roleName}):</div>
        <div style="font-size: 0.95rem; color: #E2E8F0;">
          <strong>الاسم:</strong> ${escapeHtml(realAgencyName)} | <strong>ID:</strong> ${escapeHtml(p.agency_id || '—')}
          ${p.bd_whatsapp ? `| <strong>واتساب المشرف:</strong> <span dir="ltr">${escapeHtml(p.bd_whatsapp)}</span>` : ''}
        </div>
      `;
    }

    // إظهار كارت مركز المضيف وإخفاء نموذج الانضمام
    if (hostSection) {
      hostSection.style.display = 'block';
      const hostAgency = document.getElementById('host-agency-val');
      const hostBeans = document.getElementById('host-beans-val');
      const hostPrice = document.getElementById('host-price-val');
      const hostFans = document.getElementById('host-fans-val');
      const hostBadge = document.getElementById('host-badge-status');

      if (hostAgency) hostAgency.textContent = `${realAgencyName} ${p.agency_id ? '(' + p.agency_id + ')' : ''}`;
      if (hostBeans) hostBeans.textContent = Number(p.beans || 0).toLocaleString();
      if (hostPrice) hostPrice.textContent = `${Number(p.host_price || 0).toLocaleString()} عملة/دقيقة`;
      if (hostFans) hostFans.textContent = Number(p.fans_count || 0).toLocaleString();
      if (hostBadge) {
        hostBadge.textContent = p.is_agent ? '👑 وكيل رسمي' : '🌟 مضيف نشط وموثق';
      }
    }
    if (joinSection) {
      joinSection.style.display = 'none';
    }
  } else {
    if (agencyBadge) {
      agencyBadge.className = 'agency-tag unbound';
      agencyBadge.textContent = '○ غير منضم لوكالة';
    }
    if (agencyStatusEl) {
      agencyStatusEl.innerHTML = `
        <div style="color: #94A3B8; font-size: 0.9rem;">
          الحساب غير مرتبط بأي وكالة حالياً. يمكنك البحث عن معرّف الوكيل والانضمام، أو إرسال كود الدعوة للوكيل لربطك مباشرة.
        </div>
      `;
    }
    if (hostSection) hostSection.style.display = 'none';
    if (joinSection) joinSection.style.display = 'block';
  }

  // تنظيف صندوق معاينة الوكالة
  const previewBox = document.getElementById('agency-preview-box');
  if (previewBox) previewBox.style.display = 'none';
}

async function saveProfileBasicInfo() {
  const select = document.getElementById('profile-bot-select');
  const botName = select ? select.value : '';
  if (!botName) {
    AppState.showToast('يرجى اختيار الحساب أولاً', '⚠️', false);
    return;
  }

  const nick = document.getElementById('profile-input-nick')?.value.trim() || '';
  const country = document.getElementById('profile-input-country')?.value.trim() || 'SA';
  const bio = document.getElementById('profile-input-bio')?.value.trim() || '';

  if (!nick) {
    AppState.showToast('لا يمكن ترك الاسم المستعار فارغاً', '⚠️', false);
    return;
  }

  const saveBtn = document.getElementById('profile-save-btn');
  if (saveBtn) {
    saveBtn.disabled = true;
    saveBtn.innerHTML = '<span>⏳</span> جاري الحفظ...';
  }

  try {
    const res = await API.updateProfile({
      bot: botName,
      nickname: nick,
      country_code: country,
      profile: bio
    });

    if (res.success) {
      AppState.showToast('✅ تم حفظ بيانات الملف الشخصي بنجاح', '🎉', false);
      // تحديث فوري للشارة في الكارت وعرض الملخص
      const nickBadge = document.getElementById('profile-nickname-badge');
      if (nickBadge) nickBadge.textContent = nick;

      const viewNick = document.getElementById('profile-view-nick');
      if (viewNick) viewNick.textContent = nick;
      const viewCountry = document.getElementById('profile-view-country');
      if (viewCountry) viewCountry.textContent = country;
      const viewBio = document.getElementById('profile-view-bio');
      if (viewBio) viewBio.textContent = bio || 'لا توجد نبذة شخصية مسجلة';

      closeProfileEditModal();

      // تحديث قائمة الحسابات محلياً
      const acc = (AppState.state.accounts || []).find(a => a.name === botName);
      if (acc) {
        acc.nickname = nick;
      }
    } else {
      AppState.showToast(res.message || 'فشل حفظ البيانات', '❌', false);
    }
  } catch (err) {
    AppState.showToast('خطأ أثناء الحفظ: ' + err, '❌', false);
  } finally {
    if (saveBtn) {
      saveBtn.disabled = false;
      saveBtn.innerHTML = '<span>💾</span> حفظ التعديلات';
    }
  }
}

// ── رفع الصورة من الجهاز أو المعرض مباشرة ──────────────────────────────────
async function handleAvatarFileSelect(event) {
  const file = event.target.files && event.target.files[0];
  if (!file) return;

  const select = document.getElementById('profile-bot-select');
  const botName = select ? select.value : '';
  if (!botName) {
    AppState.showToast('يرجى اختيار الحساب أولاً', '⚠️', false);
    return;
  }

  const statusEl = document.getElementById('avatar-upload-status');
  if (statusEl) {
    statusEl.style.display = 'block';
    statusEl.style.color = '#60A5FA';
    statusEl.innerHTML = '<span>⏳</span> جاري رفع الصورة وتعيينها للحساب...';
  }

  try {
    const res = await API.uploadAvatar(botName, file);
    if (res.success && res.head_img) {
      AppState.showToast('✅ تم رفع وتعيين الصورة بنجاح!', '🎉', false);
      const avatarImg = document.getElementById('profile-avatar-img');
      if (avatarImg) avatarImg.src = res.head_img;

      // تحديث حالة الحساب محلياً
      const acc = (AppState.state.accounts || []).find(a => a.name === botName);
      if (acc) acc.head_img = res.head_img;

      if (statusEl) {
        statusEl.style.color = '#10B981';
        statusEl.textContent = '✅ تم تعيين الصورة بنجاح!';
      }
      setTimeout(() => {
        closeAvatarModal();
        if (statusEl) statusEl.style.display = 'none';
      }, 700);
    } else {
      AppState.showToast(res.message || 'فشل رفع الصورة', '❌', false);
      if (statusEl) {
        statusEl.style.color = '#EF4444';
        statusEl.textContent = res.message || 'فشل رفع الصورة';
      }
    }
  } catch (err) {
    AppState.showToast('خطأ أثناء رفع الصورة: ' + err, '❌', false);
    if (statusEl) {
      statusEl.style.color = '#EF4444';
      statusEl.textContent = 'خطأ أثناء الرفع: ' + err;
    }
  } finally {
    event.target.value = '';
  }
}

// ── نافذة اختيار وتغيير الصورة الرمزية (Avatar Modal) ───────────────────────
function openAvatarModal() {
  const modal = document.getElementById('avatar-modal');
  if (!modal) return;

  const grid = document.getElementById('avatar-presets-grid');
  if (grid && grid.children.length === 0) {
    NIKO_OFFICIAL_AVATARS.forEach(av => {
      const item = document.createElement('div');
      item.className = 'avatar-preset-item';
      item.innerHTML = `
        <img src="${av.url}" alt="${av.name}" loading="lazy">
        <span>${av.name}</span>
      `;
      item.onclick = () => selectPresetAvatar(av.url, item);
      grid.appendChild(item);
    });
  }

  modal.style.display = 'flex';
}

function closeAvatarModal() {
  const modal = document.getElementById('avatar-modal');
  if (modal) modal.style.display = 'none';
}

function selectPresetAvatar(url, el) {
  document.querySelectorAll('.avatar-preset-item').forEach(i => i.classList.remove('selected'));
  if (el) el.classList.add('selected');
  const input = document.getElementById('custom-avatar-url');
  if (input) input.value = url;
}

async function applyChosenAvatar() {
  const select = document.getElementById('profile-bot-select');
  const botName = select ? select.value : '';
  const urlInput = document.getElementById('custom-avatar-url');
  const headImg = urlInput ? urlInput.value.trim() : '';

  if (!botName || !headImg) {
    AppState.showToast('يرجى اختيار صورة أولاً أو إدخال رابط الصورة', '⚠️', false);
    return;
  }

  const applyBtn = document.getElementById('avatar-apply-btn');
  if (applyBtn) {
    applyBtn.disabled = true;
    applyBtn.innerHTML = '<span>⏳</span> جاري التحديث...';
  }

  try {
    const res = await API.updateAvatar({
      bot: botName,
      head_img: headImg
    });

    if (res.success) {
      AppState.showToast('✅ تم تغيير الصورة الشخصية بنجاح!', '🖼️', false);
      const avatarEl = document.getElementById('profile-avatar-img');
      if (avatarEl) avatarEl.src = headImg;
      closeAvatarModal();
    } else {
      AppState.showToast(res.message || 'تعذر تغيير الصورة', '❌', false);
    }
  } catch (err) {
    AppState.showToast('خطأ: ' + err, '❌', false);
  } finally {
    if (applyBtn) {
      applyBtn.disabled = false;
      applyBtn.innerHTML = '<span>✓</span> تعيين كصورة للحساب';
    }
  }
}

// ── فحص والانضمام إلى وكالة (Agency Checking & Applying) ────────────────────
async function checkAgencyBeforeApply() {
  const select = document.getElementById('profile-bot-select');
  const botName = select ? select.value : '';
  const idInput = document.getElementById('agency-id-input');
  const agencyId = idInput ? idInput.value.trim() : '';

  if (!agencyId) {
    AppState.showToast('يرجى كتابة رقم آيدي الوكالة', '⚠️', false);
    return;
  }

  const checkBtn = document.getElementById('agency-check-btn');
  if (checkBtn) {
    checkBtn.disabled = true;
    checkBtn.innerHTML = '<span>⏳</span> فحص...';
  }

  try {
    const res = await API.checkAgency({
      bot: botName,
      agency_id: agencyId
    });

    const previewBox = document.getElementById('agency-preview-box');
    if (res.success && res.agency) {
      const a = res.agency;
      const aName = a.nickname || a.guildName || a.name || 'وكالة نايسو';
      const aImg = a.headImg || a.logo || 'https://video.takaglobals.com/apps/default/20230831/headimg_1.png';
      const aWa = a.bdWhatsApp || a.whatsapp || 'غير متوفر';

      if (previewBox) {
        previewBox.style.display = 'block';
        previewBox.innerHTML = `
          <div style="display: flex; align-items: center; gap: 14px; background: rgba(16, 185, 129, 0.1); border: 1px solid rgba(16, 185, 129, 0.3); border-radius: 12px; padding: 12px 16px;">
            <img src="${escapeHtml(aImg)}" style="width: 50px; height: 50px; border-radius: 50%; object-fit: cover; border: 2px solid #10B981;">
            <div style="flex: 1;">
              <div style="font-weight: 700; color: #10B981; font-size: 1rem;">${escapeHtml(aName)} (ID: ${escapeHtml(agencyId)})</div>
              <div style="font-size: 0.85rem; color: #94A3B8; margin-top: 3px;">مشرف الوكالة: <span dir="ltr" style="color: #F8FAFC;">${escapeHtml(aWa)}</span></div>
            </div>
          </div>
        `;
      }
      AppState.showToast('✅ تم العثور على الوكالة وتأكيد بياناتها!', '🔍', false);
    } else {
      if (previewBox) previewBox.style.display = 'none';
      AppState.showToast(res.message || 'لم يتم العثور على الوكالة برقم ' + agencyId, '⚠️', false);
    }
  } catch (err) {
    AppState.showToast('خطأ فحص الوكالة: ' + err, '❌', false);
  } finally {
    if (checkBtn) {
      checkBtn.disabled = false;
      checkBtn.innerHTML = '<span>🔍</span> فحص الوكالة';
    }
  }
}

async function submitJoinAgency() {
  const select = document.getElementById('profile-bot-select');
  const botName = select ? select.value : '';
  const agencyId = document.getElementById('agency-id-input')?.value.trim() || '';
  const whatsapp = document.getElementById('agency-whatsapp-input')?.value.trim() || '';

  if (!agencyId) {
    AppState.showToast('يرجى إدخال رقم آيدي الوكالة', '⚠️', false);
    return;
  }

  const joinBtn = document.getElementById('agency-join-btn');
  if (joinBtn) {
    joinBtn.disabled = true;
    joinBtn.innerHTML = '<span>⏳</span> جاري الإرسال...';
  }

  try {
    const res = await API.applyAgency({
      bot: botName,
      agency_id: agencyId,
      whatsapp: whatsapp
    });

    if (res.success) {
      AppState.showToast('🎉 تم إرسال طلب الانضمام إلى الوكالة بنجاح!', '🚀', false);
      loadBotProfile(botName);
    } else {
      AppState.showToast(res.message || 'تعذر إرسال الطلب', '❌', false);
    }
  } catch (err) {
    AppState.showToast('خطأ: ' + err, '❌', false);
  } finally {
    if (joinBtn) {
      joinBtn.disabled = false;
      joinBtn.innerHTML = '<span>🚀</span> إرسال طلب الانضمام';
    }
  }
}

// ── ربط رمز الدعوة (Invitation Code Binding) ──────────────────────────────
async function submitBindInviteCode() {
  const select = document.getElementById('profile-bot-select');
  const botName = select ? select.value : '';
  const inviteCode = document.getElementById('invite-code-input')?.value.trim() || '';

  if (!inviteCode) {
    AppState.showToast('يرجى إدخال رمز الدعوة المطلوب ربطه', '⚠️', false);
    return;
  }

  const bindBtn = document.getElementById('invite-bind-btn');
  if (bindBtn) {
    bindBtn.disabled = true;
    bindBtn.innerHTML = '<span>⏳</span> جاري الربط...';
  }

  try {
    const res = await API.bindInviteCode({
      bot: botName,
      invite_code: inviteCode
    });

    if (res.success) {
      AppState.showToast('🎉 تم ربط رمز الدعوة بنجاح!', '🔗', false);
      const input = document.getElementById('invite-code-input');
      if (input) input.value = '';
    } else {
      AppState.showToast(res.message || 'فشل ربط رمز الدعوة', '❌', false);
    }
  } catch (err) {
    AppState.showToast('خطأ: ' + err, '❌', false);
  } finally {
    if (bindBtn) {
      bindBtn.disabled = false;
      bindBtn.innerHTML = '<span>🔗</span> ربط رمز الدعوة';
    }
  }
}

// ── نوافذ المودال الخاصة بتعديل البيانات والوكالة ─────────────────────────
function openProfileEditModal() {
  const modal = document.getElementById('profile-edit-modal');
  if (!modal) return;
  if (currentProfileData) {
    const nickInput = document.getElementById('profile-input-nick');
    const countryInput = document.getElementById('profile-input-country');
    const bioInput = document.getElementById('profile-input-bio');
    if (nickInput) nickInput.value = currentProfileData.nickname || '';
    if (countryInput) countryInput.value = currentProfileData.country_code || 'IN';
    if (bioInput) bioInput.value = currentProfileData.description || '';
  }
  modal.style.display = 'flex';
}

function closeProfileEditModal() {
  const modal = document.getElementById('profile-edit-modal');
  if (modal) modal.style.display = 'none';
}

function openBindAgencyModal() {
  const modal = document.getElementById('agency-bind-modal');
  if (!modal) return;
  if (currentProfileData) {
    const idInput = document.getElementById('agency-bind-id-input');
    const nameInput = document.getElementById('agency-bind-name-input');
    if (idInput) idInput.value = currentProfileData.agency_id || '';
    if (nameInput) nameInput.value = currentProfileData.agency_name || '';
  }
  modal.style.display = 'flex';
}

function closeBindAgencyModal() {
  const modal = document.getElementById('agency-bind-modal');
  if (modal) modal.style.display = 'none';
}

async function submitBindAgencyDirect() {
  const select = document.getElementById('profile-bot-select');
  const botName = select ? select.value : '';
  const agencyId = document.getElementById('agency-bind-id-input')?.value.trim() || '';
  const agencyName = document.getElementById('agency-bind-name-input')?.value.trim() || '';

  if (!botName) {
    AppState.showToast('يرجى اختيار الحساب أولاً', '⚠️', false);
    return;
  }
  if (!agencyId && !agencyName) {
    AppState.showToast('يرجى إدخال معرّف أو اسم الوكالة', '⚠️', false);
    return;
  }

  const btn = document.getElementById('agency-bind-submit-btn');
  if (btn) {
    btn.disabled = true;
    btn.innerHTML = '<span>⏳</span> جاري الحفظ...';
  }

  try {
    const res = await API.bindAgencyDirect({
      bot: botName,
      agency_id: agencyId,
      agency_name: agencyName
    });

    if (res.success) {
      AppState.showToast('🎉 تم حفظ وتعيين بيانات الوكالة بنجاح!', '🏢', false);
      closeBindAgencyModal();
      loadBotProfile(botName);
    } else {
      AppState.showToast(res.message || 'فشل تعيين الوكالة', '❌', false);
    }
  } catch (err) {
    AppState.showToast('خطأ: ' + err, '❌', false);
  } finally {
    if (btn) {
      btn.disabled = false;
      btn.innerHTML = '<span>💾</span> حفظ وتعيين الوكالة';
    }
  }
}

function copyFullHostInvite() {
  if (!currentProfileData) {
    AppState.showToast('لا توجد بيانات متاحة للنسخ', '⚠️', false);
    return;
  }
  const uid = currentProfileData.display_id || currentProfileData.uid || '';
  const code = currentProfileData.invite_code || currentProfileData.display_id || '';
  const nick = currentProfileData.nickname || currentProfileData.bot || '';
  const text = `طلب ربط مضيف في الوكالة:\n- الاسم: ${nick}\n- معرّف المضيف (ID): ${uid}\n- رمز الدعوة: ${code}`;

  if (navigator.clipboard && navigator.clipboard.writeText) {
    navigator.clipboard.writeText(text).then(() => {
      AppState.showToast('تم نسخ تفاصيل الربط بالكامل بنجاح لإرسالها للوكيل! 📋', '🎉', false);
    });
  } else {
    const area = document.createElement('textarea');
    area.value = text;
    document.body.appendChild(area);
    area.select();
    document.execCommand('copy');
    document.body.removeChild(area);
    AppState.showToast('تم نسخ تفاصيل الربط بالكامل بنجاح لإرسالها للوكيل! 📋', '🎉', false);
  }
}

// ── وظيفة النسخ السريع للحافظة (Clipboard Copy) ─────────────────────────────
function copyProfileValue(elementId, label) {
  const el = document.getElementById(elementId);
  if (!el) return;
  const val = el.textContent.trim();
  if (!val || val === '—') return;

  if (navigator.clipboard && navigator.clipboard.writeText) {
    navigator.clipboard.writeText(val).then(() => {
      AppState.showToast(`تم نسخ ${label}: ${val}`, '📋', false);
    });
  } else {
    // Fallback
    const area = document.createElement('textarea');
    area.value = val;
    document.body.appendChild(area);
    area.select();
    document.execCommand('copy');
    document.body.removeChild(area);
    AppState.showToast(`تم نسخ ${label}: ${val}`, '📋', false);
  }
}

function escapeHtml(str) {
  if (!str) return '';
  return String(str)
    .replace(/&/g, '&amp;')
    .replace(/</g, '&lt;')
    .replace(/>/g, '&gt;')
    .replace(/"/g, '&quot;')
    .replace(/'/g, '&#039;');
}

// ── مزامنة أسماء الحسابات من السيرفر ─────────────────────────────────────────
async function syncNicknames() {
  const btn = document.getElementById('btn-sync-nicknames');
  try {
    if (btn) { btn.disabled = true; btn.textContent = '⏳ جاري المزامنة...'; }
    const res = await fetch('/api/accounts/sync_nicknames', { method: 'POST' });
    const data = await res.json();
    if (data.success) {
      AppState.showToast(`✅ تم تحديث ${Object.keys(data.updated || {}).length} حساب`, '✅', false);
      // إعادة تحميل قائمة الحسابات
      if (typeof AppState !== 'undefined' && AppState.loadAccounts) {
        await AppState.loadAccounts();
      }
    } else {
      AppState.showToast('❌ ' + (data.message || 'فشلت المزامنة'), '❌', false);
    }
  } catch (e) {
    AppState.showToast('❌ خطأ في المزامنة', '❌', false);
  } finally {
    if (btn) { btn.disabled = false; btn.textContent = '🔄 مزامنة الأسماء'; }
  }
}

function showSecAlert(type, message) {
  const box = document.getElementById('sec-alert');
  const icon = document.getElementById('sec-alert-icon');
  const msg = document.getElementById('sec-alert-msg');
  if (box && icon && msg) {
    box.className = `status-alert show ${type}`;
    icon.innerText = type === 'success' ? '✅' : (type === 'error' ? '❌' : '⚠️');
    msg.innerText = message;
  }
  if (typeof AppState !== 'undefined' && AppState.showToast) {
    AppState.showToast(message, type === 'success' ? '✅' : '❌', false);
  }
}

function _getSelectedProfileBot() {
  const sel = document.getElementById('profile-bot-select');
  return sel ? sel.value : '';
}

async function submitSecuritySendOtp(purpose) {
  const bot = _getSelectedProfileBot();
  if (!bot) {
    showSecAlert('error', 'يرجى اختيار حساب أولاً');
    return;
  }
  let phone = (document.getElementById('sec-bind-phone')?.value || '').trim();
  let zone = (document.getElementById('sec-bind-zone')?.value || '91').trim().replace(/^\+/, '') || '91';
  if (purpose === 'pwd' && !phone && currentProfileData?.phone) {
    phone = String(currentProfileData.phone).trim();
    zone = String(currentProfileData.phone_zone || zone).replace(/^\+/, '') || '91';
  }
  if (!phone) {
    showSecAlert('error', 'يرجى إدخال رقم الهاتف أولاً (أو ربط هاتف بالحساب)');
    return;
  }
  const btnId = purpose === 'pwd' ? 'btn-sec-send-pwd-otp' : 'btn-sec-send-bind-otp';
  const btn = document.getElementById(btnId);
  const origText = btn ? btn.innerHTML : '';
  if (btn) {
    btn.disabled = true;
    btn.innerHTML = '⏳ جاري الإرسال...';
  }
  try {
    const res = (typeof API !== 'undefined' && typeof API.sendSecurityOtp === 'function')
      ? await API.sendSecurityOtp(bot, phone, zone, 2)
      : await fetch('/api/profile/security/send_otp', {
          method: 'POST',
          headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify({ bot, phone, zone, from_source: 2 })
        }).then(r => r.json());
    if (res.success) {
      showSecAlert('success', `تم إرسال رمز OTP إلى (+${zone}) ${phone} — أدخل الرمز الآن.`);
    } else {
      showSecAlert('error', `${res.message || 'فشل إرسال رمز OTP'}${res.code ? ` (كود: ${res.code})` : ''}`);
    }
  } catch (e) {
    showSecAlert('error', 'خطأ في الاتصال: ' + e);
  } finally {
    if (btn) {
      btn.disabled = false;
      btn.innerHTML = origText;
    }
  }
}

async function submitBindPhone() {
  const bot = _getSelectedProfileBot();
  const phone = (document.getElementById('sec-bind-phone')?.value || '').trim();
  const zone = (document.getElementById('sec-bind-zone')?.value || '91').trim().replace(/^\+/, '') || '91';
  const otp = (document.getElementById('sec-bind-otp')?.value || '').trim();
  if (!bot || !phone || !otp) {
    showSecAlert('error', 'يرجى إدخال رقم الهاتف ورمز التحقق OTP');
    return;
  }
  const btn = document.getElementById('btn-sec-bind-phone');
  if (btn) btn.disabled = true;
  try {
    const res = await API.bindAccountPhone(bot, phone, zone, otp);
    if (res.success) {
      showSecAlert('success', res.message || 'تم ربط رقم الهاتف بنجاح!');
      if (typeof loadBotProfile === 'function') await loadBotProfile(bot);
    } else {
      showSecAlert('error', res.message || 'فشل ربط رقم الهاتف');
    }
  } catch (e) {
    showSecAlert('error', 'خطأ في الاتصال: ' + e);
  } finally {
    if (btn) btn.disabled = false;
  }
}

async function submitSetAccountPassword() {
  const bot = _getSelectedProfileBot();
  const otp = (document.getElementById('sec-pwd-otp')?.value || '').trim();
  const newPwd = (document.getElementById('sec-new-pwd')?.value || '').trim();
  const enableLogin = Boolean(document.getElementById('sec-enable-pwd-login')?.checked ?? true);
  if (!bot || !otp || !newPwd) {
    showSecAlert('error', 'يرجى إدخال رمز OTP وكلمة المرور الجديدة');
    return;
  }
  if (newPwd.length < 6) {
    showSecAlert('error', 'كلمة المرور يجب أن تكون 6 أحرف/أرقام على الأقل');
    return;
  }
  const btn = document.getElementById('btn-sec-set-pwd');
  if (btn) btn.disabled = true;
  try {
    const res = await API.setAccountPassword(bot, otp, newPwd, enableLogin);
    if (res.success) {
      showSecAlert('success', `${res.message} (UID: ${res.uid || ''})`);
      const pwdEl = document.getElementById('sec-new-pwd');
      const otpEl = document.getElementById('sec-pwd-otp');
      if (pwdEl) pwdEl.value = '';
      if (otpEl) otpEl.value = '';
    } else {
      showSecAlert('error', res.message || 'فشل تعيين كلمة المرور');
    }
  } catch (e) {
    showSecAlert('error', 'خطأ في الاتصال: ' + e);
  } finally {
    if (btn) btn.disabled = false;
  }
}

async function submitTogglePwdStatus(statusVal) {
  const bot = _getSelectedProfileBot();
  if (!bot) {
    showSecAlert('error', 'يرجى اختيار حساب أولاً');
    return;
  }
  try {
    const res = await API.updateAccountPwdStatus(bot, statusVal);
    if (res.success) {
      showSecAlert('success', res.message || 'تم تحديث حالة الدخول بكلمة المرور');
    } else {
      showSecAlert('error', res.message || 'تعذر تحديث حالة الدخول بكلمة المرور');
    }
  } catch (e) {
    showSecAlert('error', 'خطأ في الاتصال: ' + e);
  }
}

window.initProfileTab = initProfileTab;
window.loadBotProfile = loadBotProfile;
window.saveProfileBasicInfo = saveProfileBasicInfo;
window.openAvatarModal = openAvatarModal;
window.closeAvatarModal = closeAvatarModal;
window.applyChosenAvatar = applyChosenAvatar;
window.handleAvatarFileSelect = handleAvatarFileSelect;
window.checkAgencyBeforeApply = checkAgencyBeforeApply;
window.submitJoinAgency = submitJoinAgency;
window.submitBindInviteCode = submitBindInviteCode;
window.copyProfileValue = copyProfileValue;
window.openProfileEditModal = openProfileEditModal;
window.closeProfileEditModal = closeProfileEditModal;
window.openBindAgencyModal = openBindAgencyModal;
window.closeBindAgencyModal = closeBindAgencyModal;
window.submitBindAgencyDirect = submitBindAgencyDirect;
window.copyFullHostInvite = copyFullHostInvite;
window.syncNicknames = syncNicknames;
window.submitSecuritySendOtp = submitSecuritySendOtp;
window.submitBindPhone = submitBindPhone;
window.submitSetAccountPassword = submitSetAccountPassword;
async function openAgencyOfficialPage(kind) {
  const bot = _getSelectedProfileBot();
  if (!bot) {
    AppState.showToast('يرجى اختيار حساب أولاً', '⚠️', false);
    return;
  }
  try {
    const res = (typeof API !== 'undefined' && typeof API.getAgencyOfficialLinks === 'function')
      ? await API.getAgencyOfficialLinks(bot)
      : await fetch(`/api/profile/agency/links?bot=${encodeURIComponent(bot)}`).then(r => r.json());
    const url = res?.links?.[kind];
    if (res?.success && url) {
      window.open(url, '_blank', 'noopener,noreferrer');
    } else {
      AppState.showToast(res?.message || 'تعذر فتح الصفحة الرسمية للوكالة', '❌', false);
    }
  } catch (e) {
    AppState.showToast('خطأ في الاتصال: ' + e, '❌', false);
  }
}

window.submitTogglePwdStatus = submitTogglePwdStatus;
window.openAgencyOfficialPage = openAgencyOfficialPage;

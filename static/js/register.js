/**
 * Niko Party Dashboard - Registration Module
 * Handles phone SMS OTP flow and quick visitor account generation.
 */

function onZoneChange() {
  const sel = document.getElementById('reg-zone');
  const customGroup = document.getElementById('custom-zone-group');
  if (!sel || !customGroup) return;
  if (sel.value === 'custom') {
    customGroup.style.display = 'block';
  } else {
    customGroup.style.display = 'none';
  }
}

function getSelectedZone() {
  const sel = document.getElementById('reg-zone');
  if (!sel) return '91';
  if (sel.value === 'custom') {
    return (document.getElementById('reg-custom-zone').value || '').trim();
  }
  return sel.value;
}

function showRegAlert(type, message) {
  const alertBox = document.getElementById('reg-alert');
  const iconBox = document.getElementById('reg-alert-icon');
  const msgBox = document.getElementById('reg-alert-msg');
  if (!alertBox || !iconBox || !msgBox) return;

  alertBox.className = `status-alert show ${type}`;
  iconBox.innerText = type === 'success' ? '✅' : (type === 'error' ? '❌' : '⚠️');
  msgBox.innerText = message;
}

function hideRegAlert() {
  const alertBox = document.getElementById('reg-alert');
  if (alertBox) alertBox.className = 'status-alert';
}

async function submitSendOtp() {
  const zone = getSelectedZone();
  const phone = (document.getElementById('reg-phone').value || '').trim();
  const btn = document.getElementById('btn-send-otp');

  if (!phone || !zone) {
    showRegAlert('warning', 'يرجى إدخال رقم الهاتف واختيار رمز الدولة');
    return;
  }

  hideRegAlert();
  btn.disabled = true;
  btn.innerHTML = '<span class="spinner"></span> جاري إرسال رمز التحقق...';

  try {
    const data = await API.sendOtp(phone, zone);
    if (data.success) {
      showRegAlert('success', `تم إرسال رمز التحقق بنجاح إلى (+${zone}) ${phone}! يرجى إدخال الرمز في الخطوة التالية.`);
      document.getElementById('step-nav-1').classList.add('completed');
      document.getElementById('step-nav-2').classList.add('active');
      document.getElementById('step-2-form').style.display = 'block';
      document.getElementById('reg-otp').focus();
    } else {
      let errMsg = data.message || 'فشل إرسال رمز التحقق';
      if (errMsg.toLowerCase().includes('bound') || errMsg.includes('مرتبط')) {
        errMsg += ' — (هذا الرقم مرتبط بالفعل بحساب آخر على Niko)';
      }
      showRegAlert('error', `فشل الإرسال: ${errMsg}`);
    }
  } catch (err) {
    showRegAlert('error', 'حدث خطأ في الاتصال بالخادم: ' + err);
  } finally {
    btn.disabled = false;
    btn.innerHTML = '<span>📩</span> إرسال رمز التحقق OTP';
  }
}

const selectedGenders = {
  quick: 1,
  phone: 1,
};

let selectedAppTarget = 'niko_in';

function selectAppTarget(target) {
  selectedAppTarget = (target === 'takalite') ? 'takalite' : 'niko_in';
  const nikoLabel = document.getElementById('app-target-niko-label');
  const takaLabel = document.getElementById('app-target-takalite-label');
  const nikoRadio = document.querySelector('input[name="quick-app-choice"][value="niko_in"]');
  const takaRadio = document.querySelector('input[name="quick-app-choice"][value="takalite"]');

  if (selectedAppTarget === 'takalite') {
    if (takaLabel) {
      takaLabel.classList.add('active');
      takaLabel.style.border = '1px solid #F59E0B';
      takaLabel.style.background = 'rgba(245, 158, 11, 0.12)';
    }
    if (nikoLabel) {
      nikoLabel.classList.remove('active');
      nikoLabel.style.border = '1px solid rgba(255,255,255,0.1)';
      nikoLabel.style.background = 'rgba(255,255,255,0.03)';
    }
    if (takaRadio) takaRadio.checked = true;
  } else {
    if (nikoLabel) {
      nikoLabel.classList.add('active');
      nikoLabel.style.border = '1px solid #3B82F6';
      nikoLabel.style.background = 'rgba(59, 130, 246, 0.12)';
    }
    if (takaLabel) {
      takaLabel.classList.remove('active');
      takaLabel.style.border = '1px solid rgba(255,255,255,0.1)';
      takaLabel.style.background = 'rgba(255,255,255,0.03)';
    }
    if (nikoRadio) nikoRadio.checked = true;
  }
}

function selectGender(prefix, genderVal) {
  const g = parseInt(genderVal, 10);
  selectedGenders[prefix] = (g === 0 || g === 2) ? 0 : 1;
  const maleLabel = document.getElementById(`${prefix}-gender-male-label`);
  const femaleLabel = document.getElementById(`${prefix}-gender-female-label`);
  if (selectedGenders[prefix] === 1) {
    if (maleLabel) maleLabel.classList.add('active');
    if (femaleLabel) femaleLabel.classList.remove('active');
  } else {
    if (maleLabel) maleLabel.classList.remove('active');
    if (femaleLabel) femaleLabel.classList.add('active');
  }
}

async function submitVerifyOtp() {
  const zone = getSelectedZone();
  const phone = (document.getElementById('reg-phone').value || '').trim();
  const otp = (document.getElementById('reg-otp').value || '').trim();
  const botName = (document.getElementById('reg-bot-name').value || '').trim();
  const nickname = (document.getElementById('phone-nickname')?.value || '').trim();
  const gender = selectedGenders.phone ?? 1;
  const age = parseInt(document.getElementById('phone-age')?.value, 10) || 22;
  const inviteCode = (document.getElementById('phone-invite-code')?.value || '').trim();
  const btn = document.getElementById('btn-verify-otp');

  if (!otp) {
    showRegAlert('warning', 'يرجى كتابة رمز التحقق المستلم (OTP)');
    return;
  }

  hideRegAlert();
  btn.disabled = true;
  btn.innerHTML = '<span class="spinner"></span> جاري التحقق وإنشاء الحساب...';

  try {
    const data = await API.verifyOtp({
      phone: phone,
      zone: zone,
      otp: otp,
      code: otp,
      bot_name: botName,
      nickname: nickname,
      gender: gender,
      age: age,
      invite_code: inviteCode,
    });
    if (data.success && data.account) {
      const acc = data.account;
      let msg = 'تهانينا! تم التحقق من الرمز وإنشاء حساب البوت بنجاح.';
      if (data.invite_bind_ok === true) msg += ' | 🎁 تم ربط رمز الدعوة بنجاح!';
      else if (data.invite_bind_ok === false) msg += ` | ⚠️ الدعوة: ${data.invite_bind_message || 'لم تُربط'}`;
      showRegAlert('success', msg);

      document.getElementById('step-nav-2').classList.add('completed');
      document.getElementById('step-1-form').style.display = 'none';
      document.getElementById('step-2-form').style.display = 'none';

      const card = document.getElementById('reg-success-card');
      if (card) {
        card.style.display = 'block';
        document.getElementById('succ-bot').innerText = acc.name;
        document.getElementById('succ-nick').innerText = acc.nickname;
        document.getElementById('succ-uid').innerText = acc.uid;
        document.getElementById('succ-file').innerText = `sessions/${acc.name}.json`;
      }
      if (window.fetchStats) window.fetchStats();
    } else {
      showRegAlert('error', `فشل التحقق: ${data.message || 'رمز التحقق غير صحيح أو انتهت صلاحيته'}`);
    }
  } catch (err) {
    showRegAlert('error', 'خطأ في الاتصال: ' + err);
  } finally {
    btn.disabled = false;
    btn.innerHTML = '<span>🔐</span> تأكيد الرمز وإنشاء الحساب';
  }
}

function resetRegForm() {
  hideRegAlert();
  document.getElementById('step-1-form').style.display = 'block';
  document.getElementById('step-2-form').style.display = 'none';
  document.getElementById('reg-success-card').style.display = 'none';
  document.getElementById('step-nav-1').className = 'step-item active';
  document.getElementById('step-nav-2').className = 'step-item';
  document.getElementById('reg-phone').value = '';
  document.getElementById('reg-otp').value = '';
  const phoneNick = document.getElementById('phone-nickname');
  if (phoneNick) phoneNick.value = '';
  const phoneAge = document.getElementById('phone-age');
  if (phoneAge) phoneAge.value = '22';
  selectGender('phone', 1);
  if (window.fetchStats) window.fetchStats();
}

function switchRegMode(mode) {
  hideRegAlert();
  const qSuccess = document.getElementById('quick-success-card');
  const rSuccess = document.getElementById('reg-success-card');
  const pSuccess = document.getElementById('pass-success-card');
  if (qSuccess) qSuccess.style.display = 'none';
  if (rSuccess) rSuccess.style.display = 'none';
  if (pSuccess) pSuccess.style.display = 'none';

  const btnQuick = document.getElementById('subtab-quick-btn');
  const btnPhone = document.getElementById('subtab-phone-btn');
  const btnPass = document.getElementById('subtab-pass-btn');
  const viewQuick = document.getElementById('view-quick-reg');
  const viewPhone = document.getElementById('view-phone-reg');
  const viewPass = document.getElementById('view-pass-reg');

  [btnQuick, btnPhone, btnPass].forEach(b => b && b.classList.remove('active'));
  [viewQuick, viewPhone, viewPass].forEach(v => { if (v) v.style.display = 'none'; });

  if (mode === 'quick') {
    if (btnQuick) btnQuick.classList.add('active');
    if (viewQuick) viewQuick.style.display = 'block';
  } else if (mode === 'pass') {
    if (btnPass) btnPass.classList.add('active');
    if (viewPass) viewPass.style.display = 'block';
  } else {
    if (btnPhone) btnPhone.classList.add('active');
    if (viewPhone) viewPhone.style.display = 'block';
  }
}

function autoSuggestQuickBot() {
  const input = document.getElementById('quick-bot-name');
  if (input && window.AppState.state.suggestedBot) {
    input.value = window.AppState.state.suggestedBot;
    input.placeholder = window.AppState.state.suggestedBot;
  }
}

async function submitQuickRegister() {
  const botNameInput = document.getElementById('quick-bot-name');
  const botName = (botNameInput.value || botNameInput.placeholder || '').trim();
  const nickname = (document.getElementById('quick-nickname')?.value || '').trim();
  const gender = selectedGenders.quick ?? 1;
  const age = parseInt(document.getElementById('quick-age')?.value, 10) || 22;
  const country = document.getElementById('quick-country')?.value || 'IN';
  const inviteCode = (document.getElementById('quick-invite-code')?.value || '').trim();
  const btn = document.getElementById('btn-quick-reg');

  hideRegAlert();
  btn.disabled = true;
  btn.innerHTML = '<span class="spinner"></span> جاري إنشاء الحساب كزائر...';

  const zoneMap = { 'IN': '91', 'PK': '92', 'BD': '880', 'NP': '977', 'LK': '94', 'AE': '971', 'SA': '966', 'GB': '44', 'US': '1' };
  const zone = zoneMap[country] || '91';

  try {
    const data = await API.quickRegister({
      zone: zone,
      country_code: country,
      bot_name: botName,
      nickname: nickname,
      gender: gender,
      age: age,
      app_name: selectedAppTarget,
      invite_code: inviteCode,
    });
    if (data.success && data.account) {
      const acc = data.account;
      let msg = `🎉 تهانينا! تم إنشاء الحساب كزائر بنجاح عبر Quick Login! (البوت: ${acc.name})`;
      if (data.invite_bind_ok === true) msg += ' | 🎁 تم ربط رمز الدعوة بنجاح!';
      else if (data.invite_bind_ok === false) msg += ` | ⚠️ الدعوة: ${data.invite_bind_message || 'لم تُربط'}`;
      showRegAlert('success', msg);

      const card = document.getElementById('quick-success-card');
      if (card) {
        card.style.display = 'block';
        document.getElementById('qsucc-bot').innerText = acc.name;
        document.getElementById('qsucc-nick').innerText = acc.nickname;
        document.getElementById('qsucc-uid').innerText = acc.uid;
        document.getElementById('qsucc-file').innerText = `sessions/${acc.name}.json`;
      }
      if (window.fetchStats) window.fetchStats();
    } else {
      showRegAlert('error', `فشل التسجيل السريع: ${data.message || 'خطأ غير معروف في السيرفر'}`);
    }
  } catch (err) {
    showRegAlert('error', 'حدث خطأ في الاتصال بالخادم: ' + err);
  } finally {
    btn.disabled = false;
    btn.innerHTML = '<span>⚡</span> إنشاء حساب سريع الآن (بنقرة واحدة)';
  }
}

function resetQuickForm() {
  hideRegAlert();
  const qSuccess = document.getElementById('quick-success-card');
  if (qSuccess) qSuccess.style.display = 'none';
  const botInput = document.getElementById('quick-bot-name');
  if (botInput) botInput.value = '';
  const quickNick = document.getElementById('quick-nickname');
  if (quickNick) quickNick.value = '';
  const quickAge = document.getElementById('quick-age');
  if (quickAge) quickAge.value = '22';
  selectGender('quick', 1);
  if (window.fetchStats) window.fetchStats();
}

async function submitPasswordLogin() {
  const accountId = (document.getElementById('pass-account-id')?.value || '').trim();
  const password = (document.getElementById('pass-password')?.value || '').trim();
  const botName = (document.getElementById('pass-bot-name')?.value || '').trim();
  const btn = document.getElementById('btn-pass-login');

  if (!accountId || !password) {
    showRegAlert('error', 'يرجى إدخال معرّف الحساب (ID) وكلمة المرور');
    return;
  }

  hideRegAlert();
  if (btn) {
    btn.disabled = true;
    btn.innerHTML = '<span class="spinner"></span> جاري تسجيل الدخول...';
  }

  try {
    const data = await API.loginWithPassword({
      account_id: accountId,
      password: password,
      bot_name: botName,
      app_name: selectedAppTarget || 'niko_in',
      country_code: 'IN',
    });
    if (data.success && data.account) {
      const acc = data.account;
      showRegAlert('success', `🎉 تم تسجيل الدخول بالـ ID وكلمة المرور بنجاح! (البوت: ${acc.name})`);
      const card = document.getElementById('pass-success-card');
      if (card) {
        card.style.display = 'block';
        const setEl = (id, v) => { const el = document.getElementById(id); if (el) el.innerText = v; };
        setEl('psucc-bot', acc.name);
        setEl('psucc-nick', acc.nickname);
        setEl('psucc-uid', acc.uid);
        setEl('psucc-file', `sessions/${acc.name}.json`);
      }
      if (window.fetchStats) window.fetchStats();
    } else {
      showRegAlert('error', `فشل تسجيل الدخول: ${data.message || 'تأكد من الـ ID وكلمة المرور'}`);
    }
  } catch (err) {
    showRegAlert('error', 'حدث خطأ في الاتصال بالخادم: ' + err);
  } finally {
    if (btn) {
      btn.disabled = false;
      btn.innerHTML = '<span>🔑</span> تسجيل الدخول وحفظ الحساب';
    }
  }
}

// Global Exports
window.onZoneChange = onZoneChange;
window.getSelectedZone = getSelectedZone;
window.showRegAlert = showRegAlert;
window.hideRegAlert = hideRegAlert;
window.selectGender = selectGender;
window.submitSendOtp = submitSendOtp;
window.submitVerifyOtp = submitVerifyOtp;
window.resetRegForm = resetRegForm;
window.switchRegMode = switchRegMode;
window.autoSuggestQuickBot = autoSuggestQuickBot;
window.submitQuickRegister = submitQuickRegister;
window.resetQuickForm = resetQuickForm;
window.selectAppTarget = selectAppTarget;
window.submitPasswordLogin = submitPasswordLogin;

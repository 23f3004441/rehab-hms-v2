'use strict';

const C = {
  today: () => new Date().toLocaleDateString('en-CA', { timeZone: 'Asia/Kolkata' }),
  balance: (s, id) => (s?.charges || []).filter(x => x.patient === id).reduce((n, x) => n + x.amount, 0) -
                      (s?.payments || []).filter(x => x.patient === id).reduce((n, x) => n + x.amount, 0)
};

let s = null, user = null, csrf = '', page = 'Dashboard', selected = '', search = '',
    scheduleFilter = 'All', scheduleDate = C.today(), from = C.today(), to = C.today(),
    dirSearch = '', dirCareSettingFilter = 'All', dirStatusFilter = 'All',
    regCareSetting = 'Outpatient', regConcernLen = 0, regAttachedDoc = null, dupCheckResults = null,
    profileTab = 'Overview', timelineFilter = 'All',
    assessmentTab = 'worklist', astSelectedId = null, astSelectedPatient = null,
    astSearchQuery = '', astEpisodeFilter = 'All', astStatusFilter = 'All', astClinicianFilter = 'All',
    astSelectedTemplate = 'Musculoskeletal', astReviewComments = '', astIsSigned = false,
    openNavGroups = { 'Patient Management': true, 'Staff & Security': true },
    usersRolesTab = 'roles', selectedRoleConfigId = 'therapist', userSearch = '', localRoleDraft = null;

function getLandingPageForRole(role) {
  if (role === 'admin') return 'Dashboard';
  if (role === 'clinical_lead') return 'Clinical Assessment';
  if (role === 'therapist') return 'Therapy Sessions';
  if (role === 'nurse') return 'Nursing & Ward Care';
  if (role === 'reception') return 'Patient Directory';
  if (role === 'accounts') return 'Billing & Payments';
  return 'Dashboard';
}

function requestKey() {
  return Array.from(crypto.getRandomValues(new Uint8Array(24)), b => b.toString(16).padStart(2, '0')).join('');
}

// Nav items matching screenshot
const allNavItems = [
  { id: 'Dashboard', label: 'Dashboard', icon: `<svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><path d="M3 9l9-7 9 7v11a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2z"/><polyline points="9 22 9 12 15 12 15 22"/></svg>`, roles: ['admin', 'reception', 'clinical_lead', 'therapist', 'nurse', 'accounts'] },
  {
    id: 'Patient Management',
    label: 'Patient Management',
    icon: `<svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><rect x="3" y="4" width="18" height="16" rx="2"/><path d="M7 8h10M7 12h10M7 16h6"/></svg>`,
    roles: ['admin', 'reception', 'clinical_lead', 'therapist'],
    subItems: [
      { id: 'Patient Directory', label: 'Patient Directory', icon: `<svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><path d="M17 21v-2a4 4 0 0 0-4-4H5a4 4 0 0 0-4 4v2"/><circle cx="9" cy="7" r="4"/><path d="M23 21v-2a4 4 0 0 0-3-3.87"/><path d="M16 3.13a4 4 0 0 1 0 7.75"/></svg>` },
      { id: 'New Registration', label: 'New Registration', icon: `<svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><rect x="3" y="3" width="18" height="18" rx="2"/><line x1="12" y1="8" x2="12" y2="16"/><line x1="8" y1="12" x2="16" y2="12"/></svg>` },
      { id: 'Profile & Contacts', label: 'Profile & Contacts', icon: `<svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><path d="M20 21v-2a4 4 0 0 0-4-4H8a4 4 0 0 0-4 4v2"/><circle cx="12" cy="7" r="4"/></svg>`, action: 'open-profile-overview' },
    ]
  },
  { id: 'Clinical Assessment', label: 'Clinical Assessment', icon: `<svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><path d="M16 4h2a2 2 0 0 1 2 2v14a2 2 0 0 1-2 2H6a2 2 0 0 1-2-2V6a2 2 0 0 1 2-2h2"/><rect x="8" y="2" width="8" height="4" rx="1"/><path d="M9 14l2 2 4-4"/></svg>`, roles: ['admin', 'clinical_lead', 'therapist'], hasSub: true },
  { id: 'Care Planning', label: 'Care Planning', icon: `<svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><path d="M14 2H6a2 2 0 0 0-2 2v16a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2V8z"/><polyline points="14 2 14 8 20 8"/><line x1="16" y1="13" x2="8" y2="13"/><line x1="16" y1="17" x2="8" y2="17"/></svg>`, roles: ['admin', 'clinical_lead', 'therapist'], hasSub: true },
  { id: 'Scheduling', label: 'Scheduling', icon: `<svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><rect x="3" y="4" width="18" height="18" rx="2"/><line x1="16" y1="2" x2="16" y2="6"/><line x1="8" y1="2" x2="8" y2="6"/><line x1="3" y1="10" x2="21" y2="10"/></svg>`, roles: ['admin', 'reception', 'clinical_lead', 'therapist'], hasSub: true },
  { id: 'Therapy Sessions', label: 'Therapy Sessions', icon: `<svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><circle cx="12" cy="5" r="2"/><path d="M10 22l4-8 4 3-4-8-4 1-2 5"/></svg>`, roles: ['admin', 'clinical_lead', 'therapist'], hasSub: true },
  { id: 'Progress & Outcomes', label: 'Progress & Outcomes', icon: `<svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><line x1="18" y1="20" x2="18" y2="10"/><line x1="12" y1="20" x2="12" y2="4"/><line x1="6" y1="20" x2="6" y2="14"/></svg>`, roles: ['admin', 'clinical_lead', 'therapist'] },
  { id: 'Admissions & Beds', label: 'Admissions & Beds', icon: `<svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><path d="M2 4v16M2 8h18a2 2 0 0 1 2 2v10M2 17h20M6 8v9"/></svg>`, roles: ['admin', 'reception', 'clinical_lead', 'nurse'], hasSub: true },
  { id: 'Nursing & Ward Care', label: 'Nursing & Ward Care', icon: `<svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><path d="M22 12h-4l-3 9L9 3l-3 9H2"/></svg>`, roles: ['admin', 'clinical_lead', 'nurse'] },
  { id: 'Billing & Payments', label: 'Billing & Payments', icon: `<svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><rect x="1" y="4" width="22" height="16" rx="2"/><line x1="1" y1="10" x2="23" y2="10"/></svg>`, roles: ['admin', 'accounts'], hasSub: true },
  { id: 'Home Programme', label: 'Home Programme', icon: `<svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><path d="M3 9l9-7 9 7v11a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2z"/></svg>`, roles: ['admin', 'clinical_lead', 'therapist'] },
  { id: 'Equipment & Inventory', label: 'Equipment & Inventory', icon: `<svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><path d="M21 16V8a2 2 0 0 0-1-1.73l-7-4a2 2 0 0 0-2 0l-7 4A2 2 0 0 0 3 8v8a2 2 0 0 0 1 1.73l7 4a2 2 0 0 0 2 0l7-4A2 2 0 0 0 21 16z"/><polyline points="3.27 6.96 12 12.01 20.73 6.96"/><line x1="12" y1="22.08" x2="12" y2="12"/></svg>`, roles: ['admin'] },
  {
    id: 'Staff & Security',
    label: 'Staff & Security',
    icon: `<svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><path d="M12 22s8-4 8-10V5l-8-3-8 3v7c0 6 8 10 8 10z"/></svg>`,
    roles: ['admin'],
    subItems: [
      { id: 'Users & Roles', label: 'Users & Roles', icon: `<span style="font-size:16px;line-height:1;margin-right:2px;">•</span>` },
      { id: 'Audit History', label: 'Audit History', icon: `<svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><rect x="3" y="3" width="18" height="18" rx="2"/><path d="M9 12h6m-6 4h6m-6-8h6"/></svg>` }
    ]
  },
  { id: 'Reports & Administration', label: 'Reports', icon: `<svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><path d="M14 2H6a2 2 0 0 0-2 2v16a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2V8z"/><polyline points="14 2 14 8 20 8"/><path d="M9 15l2 2 4-4"/></svg>`, roles: ['admin', 'accounts'], hasSub: true },
];

const roleLabels = {
  admin: 'Centre Admin',
  reception: 'Reception Staff',
  clinical_lead: 'Clinical Lead',
  therapist: 'Physiotherapist',
  nurse: 'Nursing Staff',
  accounts: 'Accounts & Billing'
};

const ALL_MODULES = [
  { id: 'patient_management', name: 'Patient Management', hasSign: false, hasCreate: true, hasEdit: true, hasExport: true },
  { id: 'clinical_assessment', name: 'Clinical Assessment', hasSign: true, hasCreate: true, hasEdit: true, hasExport: true },
  { id: 'care_planning', name: 'Care Planning', hasSign: true, hasCreate: true, hasEdit: true, hasExport: true },
  { id: 'scheduling', name: 'Scheduling', hasSign: false, hasCreate: true, hasEdit: true, hasExport: true },
  { id: 'therapy_sessions', name: 'Therapy Sessions', hasSign: true, hasCreate: true, hasEdit: true, hasExport: true },
  { id: 'progress_outcomes', name: 'Progress & Outcomes', hasSign: false, hasCreate: true, hasEdit: true, hasExport: true },
  { id: 'nursing_ward_care', name: 'Nursing & Ward Care', hasSign: true, hasCreate: true, hasEdit: true, hasExport: true },
  { id: 'billing_payments', name: 'Billing & Payments', hasSign: false, hasCreate: true, hasEdit: true, hasExport: true },
  { id: 'reports', name: 'Reports', hasSign: false, hasCreate: false, hasEdit: false, hasExport: true },
  { id: 'staff_security', name: 'Staff & Security', hasSign: false, hasCreate: true, hasEdit: true, hasExport: true },
];

function getRoleLabel(roleId) {
  if (roleLabels[roleId]) return roleLabels[roleId];
  const r = (s?.roles || []).find(x => x.id === roleId);
  return r ? r.name : (roleId ? roleId.replace(/_/g, ' ').replace(/\b\w/g, l => l.toUpperCase()) : 'Unknown');
}

async function api(path, options = {}) {
  const response = await fetch('/api' + path, {
    credentials: 'same-origin',
    ...options,
    headers: {
      'Content-Type': 'application/json',
      'X-CSRF-Token': csrf,
      ...options.headers
    }
  });
  const data = await response.json();
  if (!response.ok) {
    if (response.status === 401) {
      user = null;
      loginScreen();
    }
    throw Error(typeof data.detail === 'string' ? data.detail : 'Please check the entered information.');
  }
  return data;
}

async function refresh() {
  s = await api('/state');
  const allowed = allNavItems.filter(item => item.roles.includes(user.role)).map(i => i.id);
  if (!allowed.includes(page) && !['Dashboard', 'Patient Directory', 'New Registration', 'Profile & Contacts', 'Patient Profile', 'Reports'].includes(page)) {
    page = 'Dashboard';
  }
  render();
}

function loginScreen(message = '') {
  s = null;
  user = null;
  csrf = '';
  $('#dialog').close();
  $('#dialog').innerHTML = '';
  $('#print').innerHTML = '';
  $('#app').innerHTML = `
    <div class="login-shell">
      <div class="login-brand">
        <div class="login-logo-card">
          <img src="/assets/logo-dark.png" alt="HospAI Logo" class="login-logo-img">
        </div>
        <br>
        <span class="eyebrow" style="color:#2dd4bf;font-weight:700;letter-spacing:1px">HOSPAI · HEALTHCARE WORKSPACE</span>
        <p class="login-sub">Connected care · One patient record.<br>Sign in to your centre workspace.</p>
      </div>
      <form id="login-form" class="card">
        <h2>Staff sign in</h2>
        <p>Use your individual credentials assigned by centre administration.</p>
        <label>Username<input name="username" autocomplete="username" required></label>
        <label>Password<input name="password" type="password" autocomplete="current-password" required></label>
        <p id="login-error" role="alert" style="color:#ef4444">${esc(message)}</p>
        <button class="primary" type="submit" style="width:100%;padding:11px;font-size:14px">Sign in</button>
      </form>
    </div>`;
}

async function boot() {
  try {
    const auth = await api('/auth/me');
    user = auth.user;
    csrf = auth.csrf;
    await refresh();
  } catch (err) {
    loginScreen(err.message === 'Please sign in.' ? '' : err.message);
  }
}

const $ = q => document.querySelector(q);
const esc = x => String(x ?? '').replace(/[&<>"']/g, c => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]));
const money = n => '₹' + (Number(n || 0) / 100).toLocaleString('en-IN', { maximumFractionDigits: 0 });
const sum = (a, k = 'amount') => (a || []).reduce((n, x) => n + Number(x[k] || 0), 0);
const patient = id => (s?.patients || []).find(p => p.id === id);
const name = id => esc(patient(id)?.name || 'Unknown');
const staffName = id => esc((s?.staff || []).find(u => u.id === id)?.name || id || 'Unassigned');
const active = id => (s?.admissions || []).find(a => a.patient === id && a.status === 'Active');

function btn(label, action, value = '', cls = '') {
  const rights = {
    'sign-note': ['clinical_lead', 'therapist'],
    'amend-note': ['clinical_lead', 'therapist'],
    'reopen-day': ['admin'],
    register: ['admin', 'reception'],
    admit: ['reception', 'admin'],
    assessment: ['clinical_lead'],
    plan: ['clinical_lead'],
    session: ['clinical_lead', 'therapist'],
    review: ['clinical_lead', 'therapist'],
    payment: ['accounts'],
    'close-day': ['admin', 'accounts'],
    discharge: ['clinical_lead'],
    'bed-ready': ['admin', 'reception'],
    book: ['reception', 'clinical_lead', 'therapist', 'admin'],
    arrive: ['reception', 'clinical_lead', 'therapist'],
    cancel: ['reception', 'clinical_lead', 'therapist'],
    'stay-record': ['clinical_lead', 'therapist'],
    account: ['accounts', 'admin'],
    'create-user': ['admin'],
    'user-role': ['admin'],
    'user-reset': ['admin'],
    'user-toggle': ['admin'],
    'user-revoke': ['admin'],
    'assign-patient': ['clinical_lead'],
    'unassign-patient': ['clinical_lead'],
    'assign-ward': ['admin'],
    'unassign-ward': ['admin'],
    'nursing-obs': ['nurse', 'clinical_lead'],
    'nursing-task-create': ['nurse'],
    'nursing-task-complete': ['nurse'],
    'shift-handover-create': ['nurse'],
    'shift-handover-ack': ['nurse'],
    audit: ['admin'],
    settings: ['admin'],
    'change-password': ['admin', 'reception', 'clinical_lead', 'therapist', 'nurse', 'accounts']
  };
  if (rights[action] && !rights[action].includes(user?.role)) return '';
  return `<button type="button" class="${cls}" data-action="${action}" data-value="${esc(value)}">${label}</button>`;
}

function render() {
  const activeEl = document.activeElement;
  const activeId = activeEl && activeEl.id ? activeEl.id : null;
  const selStart = (activeEl && typeof activeEl.selectionStart === 'number') ? activeEl.selectionStart : null;
  const selEnd = (activeEl && typeof activeEl.selectionEnd === 'number') ? activeEl.selectionEnd : null;

  if (user?.must_change_password) {
    $('#app').innerHTML = `
      <div class="login-shell">
        <div class="login-brand">
          <div class="login-logo-card">
            <img src="/assets/logo-dark.png" alt="HospAI Logo" class="login-logo-img">
          </div>
          <br>
          <span class="eyebrow" style="color:#2dd4bf">SECURITY COMPLIANCE REQUIRED</span>
          <p class="login-sub">Welcome, <b>${esc(user.name)}</b>.<br>Your account requires a password change before accessing the workspace.</p>
        </div>
        <form id="first-login-form" class="card">
          <h2>Update your password</h2>
          <div class="must-change-banner">
            For security, temporary credentials must be replaced with your private password (at least 12 characters).
          </div>
          <label>New password (12+ characters)<input name="new_password" type="password" required minlength="12" autocomplete="new-password"></label>
          <label>Confirm new password<input name="confirm_password" type="password" required minlength="12" autocomplete="new-password"></label>
          <p id="first-login-error" role="alert" style="color:#ef4444"></p>
          <div style="display:flex; justify-content:space-between; align-items:center; margin-top:20px;">
            <button type="button" data-action="logout" class="text">Sign out</button>
            <button type="submit" class="primary">Save password & continue</button>
          </div>
        </form>
      </div>`;
    return;
  }

  const roleNavItems = allNavItems.filter(item => item.roles.includes(user.role));
  if (!patient(selected) && (s?.patients || []).length) selected = s.patients[0].id;

  const userInitials = (user.name || 'Admin').split(' ').map(n => n[0]).slice(0, 2).join('').toUpperCase();

  $('#app').innerHTML = `
    <aside>
      <div class="brand-hospai">
        <div class="brand-cross-icon">
          <img src="/assets/hospai-cross.svg" width="30" height="30" alt="HospAI">
        </div>
        <div class="brand-text">
          <div class="brand-title">Hosp<span>AI</span></div>
          <div class="brand-subtitle">Physiotherapy & Rehab</div>
        </div>
      </div>
      <nav>
        ${roleNavItems.map(item => {
          if (item.subItems) {
            const isOpen = !!openNavGroups[item.id];
            const isGroupActive = page === item.id || item.subItems.some(s => s.id === page);
            return `
              <div class="nav-group">
                <button type="button" class="nav-group-header ${isGroupActive ? 'open' : ''}" data-action="toggle-nav-group" data-value="${item.id}">
                  <div class="nav-group-left">
                    <span>${item.icon}</span>
                    ${item.label}
                  </div>
                  <span class="nav-group-chevron ${isOpen ? 'open' : ''}">⌃</span>
                </button>
                ${isOpen ? `
                  <div class="nav-sub">
                    ${item.subItems.map(sub => {
                      const isSubActive = (page === sub.id) ||
                        (page === 'Patient Management' && sub.id === 'Patient Directory') ||
                        ((page === 'Profile & Contacts' || page === 'Patient Profile') && sub.id === 'Profile & Contacts');
                      return `
                      <button type="button" class="nav-sub-item ${isSubActive ? 'active' : ''}"
                        data-action="${sub.action || 'nav'}" data-value="${sub.id}">
                        <span class="sub-icon">${sub.icon}</span>
                        ${sub.label}
                      </button>
                    `;}).join('')}
                  </div>
                ` : ''}
              </div>
            `;
          }
          if (item.hasSub) {
            return `
              <button type="button" class="nav-group-header ${page === item.id ? 'open' : ''}" data-action="nav" data-value="${item.id}">
                <div class="nav-group-left">
                  <span>${item.icon}</span>
                  ${item.label}
                </div>
                <span class="nav-group-chevron">⌄</span>
              </button>
            `;
          }
          return `
            <button class="nav ${page === item.id ? 'active' : ''}" data-action="nav" data-value="${item.id}">
              <span>${item.icon}</span>
              ${item.label}
            </button>
          `;
        }).join('')}
      </nav>
      <div class="sidebar-bottom">
        <div class="presence"></div><b>Connected Workspace</b>
        <small style="color:#728ea2;display:block;margin:4px 0 8px">PostgreSQL · ${esc(roleLabels[user.role] || user.role)}</small>
        ${btn('Sign out', 'logout', '', 'sidebar-link')}
      </div>
    </aside>

    <div class="main">
      <header>
        <div class="header-centre-name">${esc(s?.settings?.name || 'Restore Rehabilitation Centre')}</div>
        <div class="header-right">
          <button type="button" class="header-notif" title="Notifications" data-action="notifications">
            <svg width="19" height="19" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><path d="M18 8A6 6 0 0 0 6 8c0 7-3 9-3 9h18s-3-2-3-9"/><path d="M13.73 21a2 2 0 0 1-3.46 0"/></svg>
            <span class="notif-dot"></span>
          </button>
          <button type="button" class="header-user-btn" data-action="my-account">
            <div class="user-avatar">${esc(userInitials)}</div>
            <span style="font-size:13px; font-weight:600; color:#0f172a;">${esc(roleLabels[user.role] || user.name)} ⌄</span>
          </button>
        </div>
      </header>

      <main>
        ${pageView()}
      </main>

      <footer>HospAI • Physiotherapy & Rehabilitation · Server-backed records ${btn('Refresh', 'refresh', '', 'text')}</footer>
    </div>`;

  if (activeId) {
    const el = document.getElementById(activeId);
    if (el) {
      el.focus();
      if (selStart !== null && selEnd !== null && typeof el.setSelectionRange === 'function') {
        try { el.setSelectionRange(selStart, selEnd); } catch (_) {}
      }
    }
  }
}

function pageView() {
  if (page === 'Dashboard') return renderDashboard();
  if (page === 'Patient Management' || page === 'Patient Directory') return viewPatientDirectory();
  if (page === 'New Registration') return viewNewRegistration();
  if (page === 'Profile & Contacts' || page === 'Patient Profile') return viewPatientProfile();
  if (page === 'Clinical Assessment') return viewClinicalAssessment();
  if (page === 'Care Planning') { selectedPage('Clinical workspace'); return viewClinicalWorkspace(); }
  if (page === 'Scheduling') return viewTherapySchedule();
  if (page === 'Therapy Sessions') return viewClinicalWorkspace();
  if (page === 'Progress & Outcomes') return viewProgress();
  if (page === 'Admissions & Beds') return viewBeds();
  if (page === 'Nursing & Ward Care') return viewWardInpatients();
  if (page === 'Billing & Payments') return viewBills();
  if (page === 'Home Programme') return viewProgress();
  if (page === 'Equipment & Inventory') return viewSettings();
  if (page === 'Staff & Security' || page === 'Users & Roles' || page === 'Audit History') {
    if (page === 'Audit History') usersRolesTab = 'audit';
    else if (page === 'Staff & Security' || page === 'Users & Roles') {
      if (usersRolesTab === 'audit') usersRolesTab = 'roles';
    }
    return viewUsersAndRoles();
  }
  if (page === 'Reports & Administration' || page === 'Reports') return viewReports();
  return renderDashboard();
}

function selectedPage(target) {
  // helper to switch inner page
}

// THE DASHBOARD VIEW MATCHING THE USER'S IMAGE
function renderDashboard() {
  // Live values from DB
  const rawOcc = (s?.admissions || []).filter(a => a.status === 'Active').length;
  const totalBeds = (s?.beds || []).length || 20;
  const occBeds = rawOcc;
  const occPct = totalBeds > 0 ? Math.round((occBeds / totalBeds) * 100) : 0;

  const rawApps = (s?.appointments || []).filter(a => a.date === C.today());
  const todayAppsCount = rawApps.length;
  const completedAppsCount = rawApps.filter(a => a.status === 'Completed').length;
  const upcomingAppsCount = todayAppsCount - completedAppsCount;

  const rawPendingNotes = (s?.notes || []).filter(n => !(s?.signoffs || []).some(so => so.note === n.id)).length;
  const pendingNotesCount = rawPendingNotes;

  const rawReviewsDue = (s?.plans || []).filter(p => p.status === 'Active' && p.review <= C.today()).length;
  const reviewsDueCount = rawReviewsDue;

  const rawCollections = sum((s?.payments || []).filter(p => p.date === C.today()));
  const collectionsToday = rawCollections;

  // Real today appointments
  const scheduleRows = rawApps.map(a => {
    const pt = patient(a.patient);
    const statusClass = a.status === 'Completed' ? 'completed' : a.status === 'In Progress' ? 'in-progress' : a.status === 'Arrived' ? 'arrived' : 'scheduled';
    return {
      time: a.time || '—',
      name: pt ? pt.name : 'Patient',
      id: a.patient.length > 8 ? a.patient.slice(0, 8).toUpperCase() : a.patient,
      therapist: staffName(a.therapist),
      session: a.treatment || a.service || 'Physiotherapy Session',
      status: a.status,
      statusClass
    };
  });

  const filteredSchedule = scheduleFilter === 'All' ? scheduleRows :
    scheduleFilter === 'Completed' ? scheduleRows.filter(r => r.status === 'Completed') :
    scheduleRows.filter(r => r.status !== 'Completed');

  // Real beds from DB
  const occAdmissions = (s?.admissions || []).filter(a => a.status === 'Active');
  const bedsData = [];
  if (s?.beds && s.beds.length > 0) {
    s.beds.forEach(b => {
      const isOcc = occAdmissions.some(a => a.bed === b.id);
      bedsData.push({
        id: b.id,
        status: isOcc ? 'occupied' : (b.status === 'Cleaning' ? 'cleaning' : 'ready')
      });
    });
  } else {
    for (let i = 1; i <= 20; i++) {
      bedsData.push({ id: `B-${String(i).padStart(2, '0')}`, status: 'ready' });
    }
  }

  const occupiedCount = bedsData.filter(b => b.status === 'occupied').length;
  const readyCount = bedsData.filter(b => b.status === 'ready').length;
  const cleaningCount = bedsData.filter(b => b.status === 'cleaning').length;

  const todayPayments = (s?.payments || []).filter(p => p.date === C.today());
  const cashAmount = sum(todayPayments.filter(p => p.method === 'Cash'));
  const upiAmount = sum(todayPayments.filter(p => p.method === 'UPI'));
  const cardAmount = sum(todayPayments.filter(p => p.method === 'Card' || p.method === 'Bank transfer'));
  const totalColl = cashAmount + upiAmount + cardAmount;

  const cashPct = totalColl > 0 ? Math.round((cashAmount / totalColl) * 100) : 0;
  const upiPct = totalColl > 0 ? Math.round((upiAmount / totalColl) * 100) : 0;
  const cardPct = totalColl > 0 ? Math.max(0, 100 - cashPct - upiPct) : 0;

  const cCircum = 282.74;
  const cashStroke = (cashPct / 100) * cCircum;
  const upiStroke = (upiPct / 100) * cCircum;
  const cardStroke = (cardPct / 100) * cCircum;
  const offsetUPI = -cashStroke;
  const offsetCard = -(cashStroke + upiStroke);

  const pendingHandoversCount = (s?.shiftHandovers || []).filter(h => h.date === C.today()).length;

  return `
    <div class="dash-banner">
      <div class="dash-title-wrap">
        <h1>Dashboard</h1>
        <p>Today's care, capacity and collections</p>
      </div>
      <div class="dash-controls">
        <div class="date-pill">
          <svg width="15" height="15" viewBox="0 0 24 24" fill="none" stroke="#64748b" stroke-width="2"><rect x="3" y="4" width="18" height="18" rx="2"/><line x1="16" y1="2" x2="16" y2="6"/><line x1="8" y1="2" x2="8" y2="6"/><line x1="3" y1="10" x2="21" y2="10"/></svg>
          ${new Date().toLocaleDateString('en-GB', { day: '2-digit', month: 'short', year: 'numeric' })}
        </div>
        ${btn('📅 Book Session', 'book', '', 'light')}
      </div>
    </div>

    <!-- 5 STAT METRIC CARDS -->
    <div class="stat-grid-5">
      <div class="stat-card-modern">
        <div class="stat-icon-circle blue">
          <svg width="22" height="22" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><rect x="3" y="4" width="18" height="18" rx="2"/><line x1="16" y1="2" x2="16" y2="6"/><line x1="8" y1="2" x2="8" y2="6"/><line x1="3" y1="10" x2="21" y2="10"/></svg>
        </div>
        <div class="stat-content">
          <span>Appointments Today</span>
          <strong>${todayAppsCount}</strong>
          <small>${completedAppsCount} completed · ${upcomingAppsCount} upcoming</small>
        </div>
      </div>

      <div class="stat-card-modern">
        <div class="stat-icon-circle teal">
          <svg width="22" height="22" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><path d="M2 4v16M2 8h18a2 2 0 0 1 2 2v10M2 17h20M6 8v9"/></svg>
        </div>
        <div class="stat-content">
          <span>Occupied Beds</span>
          <strong>${occBeds} <em>/ ${totalBeds}</em></strong>
          <small>${occPct}% occupancy</small>
        </div>
      </div>

      <div class="stat-card-modern">
        <div class="stat-icon-circle amber">
          <svg width="22" height="22" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><path d="M14 2H6a2 2 0 0 0-2 2v16a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2V8z"/><polyline points="14 2 14 8 20 8"/><line x1="16" y1="13" x2="8" y2="13"/><line x1="16" y1="17" x2="8" y2="17"/></svg>
        </div>
        <div class="stat-content">
          <span>Pending Notes</span>
          <strong>${pendingNotesCount}</strong>
          <small>Awaiting clinician sign-off</small>
        </div>
      </div>

      <div class="stat-card-modern">
        <div class="stat-icon-circle purple">
          <svg width="22" height="22" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><circle cx="12" cy="12" r="10"/><polyline points="12 6 12 12 16 14"/></svg>
        </div>
        <div class="stat-content">
          <span>Reviews Due</span>
          <strong>${reviewsDueCount}</strong>
          <small>Care plans to review</small>
        </div>
      </div>

      <div class="stat-card-modern">
        <div class="stat-icon-circle green">
          <svg width="22" height="22" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><path d="M6 3h12M6 8h12M6 13l8.5 8M6 13h3a4.5 4.5 0 0 0 0-9"/></svg>
        </div>
        <div class="stat-content">
          <span>Collections Today</span>
          <strong>${money(collectionsToday)}</strong>
          <small>Receipts including advances</small>
        </div>
      </div>
    </div>

    <!-- MIDDLE ROW: SCHEDULE & BEDS -->
    <div class="mid-grid">
      <div class="card">
        <div class="card-header-flex">
          <h3>Today's Therapy Schedule</h3>
          <div class="filter-pills">
            <button class="${scheduleFilter === 'All' ? 'active' : ''}" data-action="filter-sched" data-value="All">All</button>
            <button class="${scheduleFilter === 'Upcoming' ? 'active' : ''}" data-action="filter-sched" data-value="Upcoming">Upcoming</button>
            <button class="${scheduleFilter === 'Completed' ? 'active' : ''}" data-action="filter-sched" data-value="Completed">Completed</button>
          </div>
        </div>

        <table class="schedule-table">
          <thead>
            <tr>
              <th>Time</th>
              <th>Patient</th>
              <th>Therapist</th>
              <th>Session</th>
              <th>Status</th>
            </tr>
          </thead>
          <tbody>
            ${filteredSchedule.map(r => `
              <tr>
                <td><b>${esc(r.time)}</b></td>
                <td>
                  <b>${esc(r.name)}</b>
                  <small>${esc(r.id)}</small>
                </td>
                <td>${esc(r.therapist)}</td>
                <td>${esc(r.session)}</td>
                <td><span class="badge-status ${r.statusClass}">${esc(r.status)}</span></td>
              </tr>
            `).join('')}
          </tbody>
        </table>
      </div>

      <div class="card">
        <div class="card-header-flex">
          <h3>Bed Occupancy</h3>
          <div class="bed-legend">
            <span><span class="dot occupied"></span> Occupied ${occupiedCount}</span>
            <span><span class="dot ready"></span> Ready ${readyCount}</span>
            <span><span class="dot cleaning"></span> Cleaning ${cleaningCount}</span>
          </div>
        </div>

        <div class="bed-matrix-20">
          ${bedsData.map(b => `
            <div class="bed-tile ${b.status}" data-action="bed-click" data-value="${b.id}" title="Bed ${b.id} (${b.status})">
              <span class="bed-tile-icon">
                <svg width="22" height="22" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><path d="M2 4v16M2 8h18a2 2 0 0 1 2 2v10M2 17h20M6 8v9"/></svg>
              </span>
              <span class="bed-tile-id">${b.id}</span>
            </div>
          `).join('')}
        </div>
      </div>
    </div>

    <!-- BOTTOM ROW: CARE TASKS, COLLECTIONS, QUICK ACTIONS -->
    <div class="bottom-grid">
      <!-- 1. Care Tasks -->
      <div class="card">
        <div class="card-header-flex">
          <h3>Care Tasks</h3>
          <button class="text" data-action="nav" data-value="Nursing & Ward Care" style="font-size:12px;font-weight:600">View all →</button>
        </div>

        <div class="care-task-list">
          <a class="care-task-item" data-action="nav" data-value="Clinical Assessment">
            <div class="care-task-icon red">
              <svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><path d="M14 2H6a2 2 0 0 0-2 2v16a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2V8z"/><polyline points="14 2 14 8 20 8"/><line x1="16" y1="13" x2="8" y2="13"/><line x1="16" y1="17" x2="8" y2="17"/></svg>
            </div>
            <span class="task-text">${pendingNotesCount} treatment notes awaiting sign-off</span>
            <span class="task-arrow">›</span>
          </a>

          <a class="care-task-item" data-action="nav" data-value="Progress & Outcomes">
            <div class="care-task-icon blue">
              <svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><circle cx="12" cy="12" r="10"/><polyline points="9 12 12 15 16 10"/></svg>
            </div>
            <span class="task-text">${reviewsDueCount} progress reviews due</span>
            <span class="task-arrow">›</span>
          </a>

          <a class="care-task-item" data-action="nav" data-value="Nursing & Ward Care">
            <div class="care-task-icon orange">
              <svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><path d="M17 21v-2a4 4 0 0 0-4-4H5a4 4 0 0 0-4 4v2"/><circle cx="9" cy="7" r="4"/><path d="M23 21v-2a4 4 0 0 0-3-3.87"/><path d="M16 3.13a4 4 0 0 1 0 7.75"/></svg>
            </div>
            <span class="task-text">${pendingHandoversCount} nursing handovers recorded today</span>
            <span class="task-arrow">›</span>
          </a>
        </div>
      </div>

      <!-- 2. Collections by Method -->
      <div class="card">
        <div class="card-header-flex">
          <h3>Collections by Method</h3>
          <span style="font-size:12px; color:#64748b; background:#f8fafc; border:1px solid #e2e8f0; border-radius:6px; padding:3px 8px; font-weight:500;">Today ⌄</span>
        </div>

        <div class="donut-wrap">
          <div class="donut-svg-box">
            <svg viewBox="0 0 120 120" style="width:140px; height:140px; transform: rotate(-90deg);">
              <circle cx="60" cy="60" r="45" fill="transparent" stroke="#f1f5f9" stroke-width="16" />
              ${totalColl > 0 ? `
                ${cashPct > 0 ? `<circle cx="60" cy="60" r="45" fill="transparent" stroke="#10b981" stroke-width="16" stroke-dasharray="${cashStroke} ${cCircum}" stroke-dashoffset="0" />` : ''}
                ${upiPct > 0 ? `<circle cx="60" cy="60" r="45" fill="transparent" stroke="#0ea5e9" stroke-width="16" stroke-dasharray="${upiStroke} ${cCircum}" stroke-dashoffset="${offsetUPI}" />` : ''}
                ${cardPct > 0 ? `<circle cx="60" cy="60" r="45" fill="transparent" stroke="#8b5cf6" stroke-width="16" stroke-dasharray="${cardStroke} ${cCircum}" stroke-dashoffset="${offsetCard}" />` : ''}
              ` : ''}
            </svg>
            <div style="position:absolute; inset:0; display:flex; flex-direction:column; align-items:center; justify-content:center; text-align:center;">
              <span style="font-size:11px; color:#64748b; font-weight:500;">Total</span>
              <strong style="font-size:15px; font-weight:750; color:#0f172a;">${money(totalColl)}</strong>
            </div>
          </div>

          <div class="donut-legend">
            <div class="donut-legend-row">
              <span class="donut-legend-label"><span class="dot" style="background:#10b981"></span> Cash</span>
              <span class="donut-legend-val">${money(cashAmount)}</span>
              <span class="donut-legend-pct">${cashPct}%</span>
            </div>
            <div class="donut-legend-row">
              <span class="donut-legend-label"><span class="dot" style="background:#0ea5e9"></span> UPI</span>
              <span class="donut-legend-val">${money(upiAmount)}</span>
              <span class="donut-legend-pct">${upiPct}%</span>
            </div>
            <div class="donut-legend-row">
              <span class="donut-legend-label"><span class="dot" style="background:#8b5cf6"></span> Card</span>
              <span class="donut-legend-val">${money(cardAmount)}</span>
              <span class="donut-legend-pct">${cardPct}%</span>
            </div>
          </div>
        </div>
      </div>

      <!-- 3. Quick Actions -->
      <div class="card">
        <div class="card-header-flex">
          <h3>Quick Actions</h3>
        </div>

        <div class="quick-actions-grid">
          <button type="button" class="quick-action-tile" data-action="assessment">
            <span class="icon">
              <svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><path d="M16 4h2a2 2 0 0 1 2 2v14a2 2 0 0 1-2 2H6a2 2 0 0 1-2-2V6a2 2 0 0 1 2-2h2"/><rect x="8" y="2" width="8" height="4" rx="1"/><path d="M9 14l2 2 4-4"/></svg>
            </span>
            Assesment
          </button>

          <button type="button" class="quick-action-tile" data-action="plan">
            <span class="icon">
              <svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><path d="M14 2H6a2 2 0 0 0-2 2v16a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2V8z"/><polyline points="14 2 14 8 20 8"/><line x1="16" y1="13" x2="8" y2="13"/><line x1="16" y1="17" x2="8" y2="17"/></svg>
            </span>
            Care Plan
          </button>

          <button type="button" class="quick-action-tile" data-action="admit">
            <span class="icon">
              <svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><path d="M2 4v16M2 8h18a2 2 0 0 1 2 2v10M2 17h20M6 8v9"/></svg>
            </span>
            Admit Patient
          </button>

          <button type="button" class="quick-action-tile" data-action="payment">
            <span class="icon">
              <svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><rect x="1" y="4" width="22" height="16" rx="2"/><line x1="1" y1="10" x2="23" y2="10"/></svg>
            </span>
            Receive Payment
          </button>

          <button type="button" class="quick-action-tile" data-action="nav" data-value="Progress & Outcomes">
            <span class="icon">
              <svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><path d="M3 9l9-7 9 7v11a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2z"/></svg>
            </span>
            Home Programme
          </button>

          <button type="button" class="quick-action-tile" data-action="nav" data-value="Reports & Administration">
            <span class="icon">
              <svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><line x1="18" y1="20" x2="18" y2="10"/><line x1="12" y1="20" x2="12" y2="4"/><line x1="6" y1="20" x2="6" y2="14"/></svg>
            </span>
            View Reports
          </button>
        </div>
      </div>
    </div>
  `;
}

// 2. Users & Roles Screen matching user requirement and design preview
function viewUsersAndRoles() {
  const staff = s?.staff || [];
  const roles = s?.roles || [];
  const activeRole = roles.find(r => r.id === selectedRoleConfigId) || roles[0] || {
    id: 'therapist', name: 'Therapist', description: 'Deliver therapy and document assigned patient care',
    patient_scope: 'assigned', permissions: {}
  };

  if (!localRoleDraft || localRoleDraft.id !== activeRole.id) {
    localRoleDraft = JSON.parse(JSON.stringify(activeRole));
  }
  const curRole = localRoleDraft || activeRole;
  const curPerms = curRole.permissions || {};

  // Tab 1: Users table
  const filteredStaff = staff.filter(u => {
    const term = (userSearch || '').toLowerCase();
    return (u.name + ' ' + u.username + ' ' + (getRoleLabel(u.role))).toLowerCase().includes(term);
  });

  const usersTabHtml = `
    <div class="toolbar" style="margin-bottom:16px;display:flex;justify-content:space-between;align-items:center;">
      <input id="search-users" placeholder="Filter by name, username or role..." value="${esc(userSearch)}" style="width:340px;">
      <span class="badge teal">${filteredStaff.length} staff accounts</span>
    </div>
    <div class="card" style="padding:0;overflow:hidden;border-radius:10px;">
      <table class="schedule-table">
        <thead>
          <tr>
            <th>Name</th>
            <th>Username</th>
            <th>Role</th>
            <th>Status</th>
            <th>Actions</th>
          </tr>
        </thead>
        <tbody>
          ${filteredStaff.map(u => `
            <tr>
              <td><b>${esc(u.name)}</b></td>
              <td><code>@${esc(u.username)}</code></td>
              <td><span class="badge role-${u.role}">${esc(getRoleLabel(u.role))}</span></td>
              <td><span class="badge ${u.active !== false ? 'teal' : 'inactive'}">${u.active !== false ? 'Active' : 'Inactive'}</span></td>
              <td>
                <div class="actions" style="display:flex;gap:6px;flex-wrap:wrap;">
                  <button type="button" class="small light" data-action="edit-user" data-value="${u.id}">Edit</button>
                  ${u.active !== false
                    ? `<button type="button" class="small danger" data-action="user-toggle" data-value="${u.id}">Deactivate</button>`
                    : `<button type="button" class="small primary" data-action="user-toggle" data-value="${u.id}">Activate</button>`}
                  <button type="button" class="small" data-action="user-reset" data-value="${u.id}">Reset password</button>
                  <button type="button" class="small" data-action="user-revoke" data-value="${u.id}">Revoke sessions</button>
                </div>
              </td>
            </tr>
          `).join('')}
          ${filteredStaff.length === 0 ? `<tr><td colspan="5" style="text-align:center;padding:32px;color:#64748b;">No staff accounts found.</td></tr>` : ''}
        </tbody>
      </table>
    </div>
  `;

  // Tab 2: Roles & Permissions grid
  const rolesTabHtml = `
    <div class="users-roles-grid">
      <!-- Left Column: Staff Accounts list & inline Create User -->
      <div>
        <div class="profile-section-card" style="margin-bottom:20px;">
          <div style="display:flex;justify-content:space-between;align-items:center;margin-bottom:12px;">
            <h3 style="margin:0;font-size:16px;font-weight:700;color:#0f172a;">Staff Accounts</h3>
            <button type="button" class="primary small" data-action="open-create-user-modal" style="font-size:12px;padding:5px 12px;">+ Add</button>
          </div>
          <table class="schedule-table" style="font-size:12px;">
            <thead>
              <tr>
                <th>Name</th>
                <th>Role</th>
                <th>Status</th>
                <th>Action</th>
              </tr>
            </thead>
            <tbody>
              ${staff.slice(0, 10).map(u => `
                <tr>
                  <td><b>${esc(u.name)}</b></td>
                  <td><span class="badge role-${u.role}" style="font-size:10px;padding:2px 6px;">${esc(getRoleLabel(u.role))}</span></td>
                  <td><span class="badge ${u.active !== false ? 'teal' : 'inactive'}" style="font-size:10px;padding:2px 6px;">${u.active !== false ? 'Active' : 'Inactive'}</span></td>
                  <td>
                    <button type="button" class="small light" data-action="edit-user" data-value="${u.id}" style="font-size:11px;padding:2px 8px;">Edit</button>
                  </td>
                </tr>
              `).join('')}
            </tbody>
          </table>
        </div>

        <div class="profile-section-card">
          <h3 style="margin:0 0 14px;font-size:16px;font-weight:700;color:#0f172a;">Create User</h3>
          <form id="inline-create-user-form" style="display:flex;flex-direction:column;gap:12px;">
            <label style="font-size:12px;color:#475569;font-weight:600;">
              Full Name *
              <input name="name" required placeholder="e.g. Kavya N." style="margin-top:4px;width:100%;">
            </label>
            <label style="font-size:12px;color:#475569;font-weight:600;">
              Username *
              <input name="username" required placeholder="e.g. kavya.n" pattern="^[a-z0-9_.-]{3,80}$" style="margin-top:4px;width:100%;">
            </label>
            <label style="font-size:12px;color:#475569;font-weight:600;">
              Role *
              <select name="role" style="margin-top:4px;width:100%;">
                ${roles.map(r => `<option value="${r.id}" ${r.id === 'therapist' ? 'selected' : ''}>${esc(r.name)}</option>`).join('')}
              </select>
            </label>
            <label style="font-size:12px;color:#475569;font-weight:600;">
              Initial Password *
              <div class="pw-toggle-wrap" style="margin-top:4px;">
                <input type="password" id="inline-user-pw" name="password" required minlength="12" placeholder="••••••••">
                <button type="button" class="pw-toggle-btn" data-action="toggle-pw-visibility" data-target="inline-user-pw" title="Show/Hide Password">
                  <svg width="15" height="15" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><path d="M1 12s4-8 11-8 11 8 11 8-4 8-11 8-11-8-11-8z"/><circle cx="12" cy="12" r="3"/></svg>
                </button>
              </div>
            </label>
            <label class="check" style="font-size:12px;color:#334155;margin-top:2px;">
              <input type="checkbox" name="must_change_password" checked> Require password change at first login
            </label>
            <button type="submit" class="primary" style="margin-top:6px;width:100%;font-size:13px;padding:9px;">Create Account</button>
          </form>
        </div>
      </div>

      <!-- Right Column: Role Configuration -->
      <div class="profile-section-card">
        <div class="role-config-head">
          <h3 style="margin:0;font-size:17px;font-weight:700;color:#0f172a;">Role Configuration</h3>
          <button type="button" class="light small" data-action="duplicate-role" data-value="${curRole.id}" style="display:flex;align-items:center;gap:6px;font-size:12px;">
            <svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><rect x="9" y="9" width="13" height="13" rx="2" ry="2"/><path d="M5 15H4a2 2 0 0 1-2-2V4a2 2 0 0 1 2-2h9a2 2 0 0 1 2 2v1"/></svg>
            Duplicate Role
          </button>
        </div>

        <div style="display:grid;grid-template-columns:1fr 1fr;gap:16px;margin-bottom:14px;">
          <label style="font-size:12px;color:#475569;font-weight:600;">
            Role *
            <select id="role-select-switch" data-action="select-role-config" style="margin-top:4px;width:100%;">
              ${roles.map(r => `<option value="${r.id}" ${r.id === curRole.id ? 'selected' : ''}>${esc(r.name)}</option>`).join('')}
            </select>
          </label>
          <label style="font-size:12px;color:#475569;font-weight:600;">
            Role Name *
            <input id="role-cfg-name" value="${esc(curRole.name)}" style="margin-top:4px;width:100%;" ${curRole.id === 'admin' ? 'readonly' : ''}>
          </label>
        </div>

        <label style="font-size:12px;color:#475569;font-weight:600;display:block;margin-bottom:14px;">
          Description
          <input id="role-cfg-desc" value="${esc(curRole.description || '')}" placeholder="Role description..." style="margin-top:4px;width:100%;">
        </label>

        <div style="margin-bottom:16px;">
          <span style="font-size:12px;color:#475569;font-weight:600;">Patient Access *</span>
          <div class="radio-scope-group">
            <label class="radio-scope-item">
              <input type="radio" name="patient_scope" value="assigned" ${curRole.patient_scope === 'assigned' ? 'checked' : ''} data-action="set-role-scope" data-value="assigned">
              Assigned patients / care team
            </label>
            <label class="radio-scope-item">
              <input type="radio" name="patient_scope" value="ward" ${curRole.patient_scope === 'ward' ? 'checked' : ''} data-action="set-role-scope" data-value="ward">
              Assigned ward where applicable
            </label>
            <label class="radio-scope-item">
              <input type="radio" name="patient_scope" value="all" ${curRole.patient_scope === 'all' ? 'checked' : ''} data-action="set-role-scope" data-value="all">
              All centre patients
            </label>
          </div>
        </div>

        <h4 style="margin:16px 0 6px;font-size:14px;color:#0f172a;font-weight:700;">Module Permissions</h4>
        <div style="overflow-x:auto;">
          <table class="perm-table">
            <thead>
              <tr>
                <th>Module</th>
                <th>View</th>
                <th>Create</th>
                <th>Edit Draft</th>
                <th>Sign / Approve</th>
                <th>Export</th>
              </tr>
            </thead>
            <tbody>
              ${ALL_MODULES.map(m => {
                const mp = curPerms[m.id] || { view: false, create: false, edit: false, sign: false, export: false };
                const isView = !!mp.view;
                return `
                  <tr>
                    <td>${esc(m.name)}</td>
                    <td>
                      <input type="checkbox" ${isView ? 'checked' : ''} data-action="toggle-perm" data-module="${m.id}" data-perm="view">
                    </td>
                    <td>
                      ${m.hasCreate ? `<input type="checkbox" ${mp.create ? 'checked' : ''} ${!isView ? 'disabled' : ''} data-action="toggle-perm" data-module="${m.id}" data-perm="create">` : '<span style="color:#94a3b8;">-</span>'}
                    </td>
                    <td>
                      ${m.hasEdit ? `<input type="checkbox" ${mp.edit ? 'checked' : ''} ${!isView ? 'disabled' : ''} data-action="toggle-perm" data-module="${m.id}" data-perm="edit">` : '<span style="color:#94a3b8;">-</span>'}
                    </td>
                    <td>
                      ${m.hasSign ? (curRole.id === 'admin' ? '<span style="color:#94a3b8;" title="Admins cannot sign clinical records">-</span>' : `<input type="checkbox" ${mp.sign ? 'checked' : ''} ${!isView ? 'disabled' : ''} data-action="toggle-perm" data-module="${m.id}" data-perm="sign">`) : '<span style="color:#94a3b8;">-</span>'}
                    </td>
                    <td>
                      ${m.hasExport ? `<input type="checkbox" ${mp.export ? 'checked' : ''} ${!isView ? 'disabled' : ''} data-action="toggle-perm" data-module="${m.id}" data-perm="export">` : '<span style="color:#94a3b8;">-</span>'}
                    </td>
                  </tr>
                `;
              }).join('')}
            </tbody>
          </table>
        </div>

        <p style="font-size:11px;color:#64748b;margin:14px 0 6px;font-style:italic;">Signing is limited to authorised clinical actions and the original author where required.</p>
        <div style="display:flex;align-items:center;gap:6px;font-size:12px;color:#0284c7;background:#f0f9ff;border:1px solid #bae6fd;padding:8px 12px;border-radius:6px;margin-top:8px;">
          <span>ⓘ Administrative access does not automatically grant clinical authority.</span>
        </div>

        <div style="display:flex;justify-content:flex-end;gap:12px;margin-top:22px;">
          <button type="button" class="light" data-action="discard-role-changes" style="font-size:13px;padding:8px 16px;">Discard Changes</button>
          <button type="button" class="primary" data-action="save-role-permissions" data-value="${curRole.id}" style="font-size:13px;padding:8px 18px;">Save Permissions</button>
        </div>
      </div>
    </div>
  `;

  // Tab 3: Audit history
  const audits = s?.audit || [];
  const auditTabHtml = `
    <div class="toolbar" style="margin-bottom:16px;">
      <span class="badge teal">${audits.length} recorded audit events</span>
    </div>
    <div class="card" style="padding:0;overflow:hidden;border-radius:10px;">
      <table class="schedule-table">
        <thead>
          <tr>
            <th>Timestamp</th>
            <th>Staff / Actor</th>
            <th>Action</th>
            <th>Entity ID</th>
          </tr>
        </thead>
        <tbody>
          ${audits.slice(0, 50).map(a => `
            <tr>
              <td><code>${esc(a.at || '')}</code></td>
              <td><b>${esc(staffName(a.actor) || a.actor || 'System')}</b></td>
              <td><span class="badge" style="background:#f1f5f9;color:#334155;font-weight:600;">${esc(a.action)}</span></td>
              <td><code>${esc(a.entity || '')}</code></td>
            </tr>
          `).join('')}
          ${audits.length === 0 ? `<tr><td colspan="4" style="text-align:center;padding:32px;color:#64748b;">No audit events recorded yet.</td></tr>` : ''}
        </tbody>
      </table>
    </div>
  `;

  return `
    <div class="dash-banner" style="margin-bottom:20px;">
      <div class="dash-title-wrap">
        <div style="display:flex;align-items:center;gap:10px;">
          <h1 style="margin:0;font-size:24px;color:#0f172a;font-weight:700;">Users & Roles</h1>
          <span class="badge" style="background:#e0f2fe;color:#0284c7;font-size:11px;font-weight:600;padding:2px 8px;border-radius:12px;">Design preview</span>
        </div>
        <p style="margin:4px 0 0;color:#64748b;font-size:13px;">Create staff accounts and control access to modules and patient records.</p>
      </div>
      <div style="display:flex;gap:10px;">
        <button type="button" class="primary" data-action="open-create-user-modal" style="display:flex;align-items:center;gap:6px;padding:9px 16px;font-size:13px;font-weight:600;border-radius:6px;background:#0d9488;color:#fff;border:none;cursor:pointer;">+ Create User</button>
        <button type="button" class="light" data-action="open-create-role-modal" style="display:flex;align-items:center;gap:6px;padding:9px 16px;font-size:13px;font-weight:600;border-radius:6px;background:#fff;color:#0d9488;border:1px solid #0d9488;cursor:pointer;">+ Create Role</button>
      </div>
    </div>

    <div class="profile-nav-tabs" style="margin-bottom:20px;">
      <button type="button" class="profile-tab-btn ${usersRolesTab === 'users' ? 'active' : ''}" data-action="set-users-roles-tab" data-value="users">Users</button>
      <button type="button" class="profile-tab-btn ${usersRolesTab === 'roles' ? 'active' : ''}" data-action="set-users-roles-tab" data-value="roles">Roles & Permissions</button>
      <button type="button" class="profile-tab-btn ${usersRolesTab === 'audit' ? 'active' : ''}" data-action="set-users-roles-tab" data-value="audit">Audit History</button>
    </div>

    ${usersRolesTab === 'users' ? usersTabHtml : (usersRolesTab === 'audit' ? auditTabHtml : rolesTabHtml)}
  `;
}

// 3. New Patient Registration Screen matching screenshot
function viewNewRegistration() {
  return `
    <div class="breadcrumb-nav">
      Patient Management <span>/</span> <b>New Registration</b>
    </div>

    <div class="dash-banner" style="margin-bottom:20px;">
      <div class="dash-title-wrap">
        <h1>New Patient Registration</h1>
        <p>Enter patient details and arrange the first assessment.</p>
      </div>
      <div>
        <button type="button" class="light" data-action="nav" data-value="Patient Directory" style="font-size:13px;padding:8px 16px;border-radius:6px;border-color:#cbd5e1;">← Back to Directory</button>
      </div>
    </div>

    <div class="dup-check-card">
      <div class="dup-check-left">
        <div class="dup-check-icon">
          <svg width="22" height="22" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><circle cx="11" cy="11" r="8"/><line x1="21" y1="21" x2="16.65" y2="16.65"/></svg>
        </div>
        <div class="dup-check-text">
          <h4>Check for an existing patient first</h4>
          <p>Search to avoid duplicate records.</p>
        </div>
      </div>
      <div class="dup-check-search-wrap">
        <input id="dup-search-input" class="dup-search-input" placeholder="Search by name, phone or patient ID">
        <button type="button" class="primary" data-action="run-dup-search" style="padding:9px 18px;font-size:13px;">Search</button>
      </div>
    </div>
    <div id="dup-results-container" style="${dupCheckResults ? '' : 'display:none;'}background:#fff;border:1px solid #cbd5e1;border-radius:8px;padding:12px 16px;margin:-14px 0 20px;font-size:13px;">
      ${dupCheckResults || ''}
    </div>

    <form id="new-reg-form">
      <div class="reg-grid-layout">
        <!-- LEFT COLUMN (3 CARDS) -->
        <div class="reg-left-col">
          <!-- CARD 1: PATIENT DETAILS -->
          <div class="reg-section-card">
            <div class="reg-section-title">Patient Details</div>

            <div class="form-row-4">
              <div class="input-field-group">
                <label>Full Name <span class="req">*</span></label>
                <input name="name" id="reg-name" placeholder="Enter full name" required>
              </div>
              <div class="input-field-group">
                <label>Date of Birth</label>
                <input type="date" name="dob" id="reg-dob" placeholder="DD / MM / YYYY">
              </div>
              <div class="input-field-group">
                <label>Age</label>
                <input type="number" name="age" id="reg-age" placeholder="If DOB is unknown" min="0" max="120" required>
              </div>
              <div class="input-field-group">
                <label>Sex <span class="req">*</span></label>
                <select name="sex" id="reg-sex" required>
                  <option value="">Select</option>
                  <option value="Female">Female</option>
                  <option value="Male">Male</option>
                  <option value="Other">Other</option>
                  <option value="Prefer not to say">Prefer not to say</option>
                </select>
              </div>
            </div>

            <div class="form-row-3">
              <div class="input-field-group">
                <label>Mobile Number <span class="req">*</span></label>
                <div class="input-prefix-wrap">
                  <span class="prefix">+91</span>
                  <input type="tel" name="phone" id="reg-phone" placeholder="Enter mobile number" pattern="[0-9]{10}" maxlength="10" required>
                </div>
              </div>
              <div class="input-field-group">
                <label>Alternate Number (optional)</label>
                <input type="tel" name="alternate_phone" id="reg-alt-phone" placeholder="Enter alternate number">
              </div>
              <div class="input-field-group">
                <label>Email (optional)</label>
                <input type="email" name="email" id="reg-email" placeholder="Enter email address">
              </div>
            </div>

            <div class="form-row-3">
              <div class="input-field-group" style="grid-column: 1 / 2;">
                <label>Address</label>
                <input name="address" id="reg-address" placeholder="House number, street and locality">
              </div>
              <div class="input-field-group">
                <label>City</label>
                <input name="city" id="reg-city" placeholder="Enter city">
              </div>
              <div class="input-field-group">
                <label>PIN Code</label>
                <input name="pincode" id="reg-pincode" placeholder="6 digits" maxlength="6">
              </div>
            </div>
          </div>

          <!-- CARD 2: CAREGIVER & REFERRAL -->
          <div class="reg-section-card">
            <div class="reg-section-title">Caregiver & Referral</div>

            <div class="form-row-3">
              <div class="input-field-group">
                <label>Caregiver / Guardian Name</label>
                <input name="guardian_name" id="reg-guardian-name" placeholder="Enter caregiver or guardian name">
              </div>
              <div class="input-field-group">
                <label>Relationship</label>
                <select name="relationship" id="reg-relationship">
                  <option value="">Select relationship</option>
                  <option value="Spouse">Spouse</option>
                  <option value="Parent">Parent</option>
                  <option value="Child">Child</option>
                  <option value="Sibling">Sibling</option>
                  <option value="Guardian">Guardian</option>
                  <option value="Other">Other</option>
                </select>
              </div>
              <div class="input-field-group">
                <label>Contact Number</label>
                <div class="input-prefix-wrap">
                  <span class="prefix">+91</span>
                  <input type="tel" name="caregiver_phone" id="reg-caregiver-phone" placeholder="Enter contact number">
                </div>
              </div>
            </div>

            <div class="form-row-3" style="align-items:start;">
              <div class="input-field-group">
                <label>Referral Source</label>
                <select name="referral_source" id="reg-referral-source">
                  <option value="">Select source</option>
                  <option value="Self / Walk-in">Self / Walk-in</option>
                  <option value="Orthopaedic Surgeon">Orthopaedic Surgeon</option>
                  <option value="Neurologist">Neurologist</option>
                  <option value="General Practitioner">General Practitioner</option>
                  <option value="Hospital Discharge">Hospital Discharge</option>
                  <option value="Physiotherapist">Physiotherapist</option>
                  <option value="Other">Other</option>
                </select>
              </div>
              <div class="input-field-group">
                <label>Referring Doctor / Centre (optional)</label>
                <input name="referring_doctor" id="reg-referring-doctor" placeholder="Enter referring doctor or centre name">
              </div>
              <div class="input-field-group">
                <label>Care Setting</label>
                <div class="setting-segmented-buttons">
                  <button type="button" class="setting-seg-btn ${regCareSetting === 'Outpatient' ? 'active' : ''}" data-action="set-reg-setting" data-value="Outpatient">Outpatient</button>
                  <button type="button" class="setting-seg-btn ${regCareSetting === 'Inpatient' ? 'active' : ''}" data-action="set-reg-setting" data-value="Inpatient">Inpatient</button>
                  <button type="button" class="setting-seg-btn ${regCareSetting === 'Day Care' ? 'active' : ''}" data-action="set-reg-setting" data-value="Day Care">Day Care</button>
                </div>
                <small style="color:#64748b;font-size:11px;margin-top:4px;">ℹ Bed allocation is completed during admission.</small>
              </div>
            </div>
          </div>

          <!-- CARD 3: CONCERN, DOCUMENTS & CONSENT -->
          <div class="reg-section-card">
            <div class="reg-section-title">Concern, Documents & Consent</div>

            <div class="input-field-group" style="margin-bottom:16px;">
              <div style="display:flex;justify-content:space-between;align-items:center;">
                <label>Presenting Concern / Referral Reason <span class="req">*</span></label>
                <span id="reg-concern-counter" style="font-size:11px;color:#94a3b8;">${regConcernLen}/500</span>
              </div>
              <textarea name="concern" id="reg-concern" rows="3" placeholder="Briefly describe the reason for this visit" maxlength="500" required></textarea>
            </div>

            <div style="display:grid;grid-template-columns:1fr 1fr;gap:20px;align-items:center;">
              <div class="attach-file-box" data-action="trigger-file-upload">
                <svg width="24" height="24" viewBox="0 0 24 24" fill="none" stroke="#0d9488" stroke-width="2"><path d="M21 15v4a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2v-4"/><polyline points="17 8 12 3 7 8"/><line x1="12" y1="3" x2="12" y2="15"/></svg>
                <div>
                  <strong style="display:block;font-size:12px;color:#0f766e;">${regAttachedDoc ? esc(regAttachedDoc) : 'Attach referral or consent document'}</strong>
                  <span style="font-size:11px;color:#94a3b8;">PDF, JPG or PNG</span>
                </div>
                <input type="file" id="reg-file-input" style="display:none;" accept=".pdf,.jpg,.jpeg,.png">
              </div>

              <div style="display:flex;flex-direction:column;gap:10px;">
                <label style="display:flex;align-items:flex-start;gap:8px;font-size:12px;color:#334155;cursor:pointer;">
                  <input type="checkbox" name="consent" id="reg-consent" required style="margin-top:2px;">
                  <span>Staff confirms registration consent was obtained <span class="req">*</span></span>
                </label>
                <label style="display:flex;align-items:flex-start;gap:8px;font-size:12px;color:#334155;cursor:pointer;">
                  <input type="checkbox" name="reminders_opt_in" id="reg-reminders" checked style="margin-top:2px;">
                  <span>Patient opts in to appointment reminders (optional)</span>
                </label>
              </div>
            </div>
          </div>
        </div>

        <!-- RIGHT COLUMN (SUMMARY & NEXT STEPS) -->
        <div class="reg-right-col">
          <!-- CARD 1: REGISTRATION SUMMARY -->
          <div class="reg-section-card">
            <div class="reg-section-title">Registration Summary</div>
            <div class="summary-avatar-circle">
              <svg width="48" height="48" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.5"><path d="M20 21v-2a4 4 0 0 0-4-4H8a4 4 0 0 0-4 4v2"/><circle cx="12" cy="7" r="4"/></svg>
            </div>
            <div class="summary-list-item">
              <span class="lbl">Patient ID:</span>
              <strong class="val">Generated on save</strong>
            </div>
            <div class="summary-list-item">
              <span class="lbl">Record:</span>
              <strong class="val">New patient</strong>
            </div>
            <div class="summary-list-item">
              <span class="lbl">Care Setting:</span>
              <strong class="val" id="summary-setting-val">${esc(regCareSetting)}</strong>
            </div>
            <div class="summary-list-item">
              <span class="lbl">Assessment:</span>
              <strong class="val" style="color:#64748b;">Not yet booked</strong>
            </div>
          </div>

          <!-- CARD 2: WHAT HAPPENS NEXT? -->
          <div class="reg-section-card">
            <div class="reg-section-title">What happens next?</div>
            <div class="next-steps-list">
              <div class="step-item">
                <div class="step-num">1</div>
                <div class="step-content">
                  <strong>Save registration</strong>
                  <p>Patient record is created in the system.</p>
                </div>
              </div>
              <div class="step-item">
                <div class="step-num">2</div>
                <div class="step-content">
                  <strong>Book initial assessment</strong>
                  <p>Choose a suitable date and time.</p>
                </div>
              </div>
              <div class="step-item">
                <div class="step-num">3</div>
                <div class="step-content">
                  <strong>Clinician creates care plan</strong>
                  <p>Assessment findings will be used to create a personalised care plan.</p>
                </div>
              </div>
            </div>

            <div style="margin-top:20px;padding-top:14px;border-top:1px solid #f1f5f9;font-size:11px;color:#64748b;display:flex;align-items:center;gap:6px;">
              <svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><circle cx="12" cy="12" r="10"/><line x1="12" y1="16" x2="12" y2="12"/><line x1="12" y1="8" x2="12.01" y2="8"/></svg>
              <span>Required fields are marked with <span style="color:#ef4444;">*</span>.</span>
            </div>
          </div>
        </div>
      </div>

      <!-- BOTTOM ACTION BAR -->
      <div class="bottom-action-bar">
        <button type="button" class="light" data-action="nav" data-value="Patient Directory" style="padding:10px 24px;font-size:13px;border-color:#cbd5e1;">Cancel</button>
        <div style="display:flex;align-items:center;gap:12px;">
          <button type="button" class="light" data-action="submit-new-patient" data-value="save-only" style="padding:10px 24px;font-size:13px;border-color:#0d9488;color:#0f766e;font-weight:600;">Save Patient</button>
          <button type="button" class="primary" data-action="submit-new-patient" data-value="save-and-book" style="padding:10px 24px;font-size:13px;">Save & Book Assessment</button>
        </div>
      </div>
    </form>
  `;
}

// Helper to resolve accurate care setting (Inpatient, Outpatient, Day Care)
function getCareSettingInfo(p) {
  if (!p) return { setting: 'Outpatient', setCls: 'outpatient', isIP: false, isOP: true, isDayCare: false, bed: null };
  const inpat = (s?.admissions || []).find(a => a.patient === p.id && a.status === 'Active');
  const raw = (p.care_setting || '').trim().toLowerCase();
  const isIP = !!inpat || raw === 'inpatient';
  const isDayCare = !isIP && (raw === 'day care' || raw === 'daycare');
  const isOP = !isIP && !isDayCare;

  const setting = inpat ? `Inpatient · ${inpat.bed}` : (isIP ? 'Inpatient' : (isDayCare ? 'Day Care' : 'Outpatient'));
  const setCls = isIP ? 'inpatient' : (isDayCare ? 'daycare' : 'outpatient');

  return { setting, setCls, isIP, isOP, isDayCare, bed: inpat ? inpat.bed : null };
}

// Helper to map DB patient objects to Directory Row objects
function mapPatientToDirRow(p, idx) {
  const info = getCareSettingInfo(p);
  const inits = (p.name || 'Patient').split(' ').map(n => n[0]).slice(0, 2).join('').toUpperCase();
  const avColors = ['ar', 'rk', 'ps', 'kr', 'ld', 'an'];
  return {
    id: p.id,
    name: p.name,
    inits,
    avCls: avColors[idx % avColors.length],
    ageSex: `${p.age || '—'} · ${p.sex || '—'}`,
    contact: p.phone || '—',
    setting: info.setting,
    setCls: info.setCls,
    status: 'Active',
    statCls: 'active',
    lastVisit: p.lastModified ? p.lastModified.slice(0, 10) : (p.created ? p.created.slice(0, 10) : C.today())
  };
}

function renderDirTableRow(r) {
  const displayId = r.id.length > 12 ? r.id.slice(0, 8).toUpperCase() : r.id;
  return `
    <tr>
      <td><b title="${esc(r.id)}">${esc(displayId)}</b></td>
      <td>
        <div style="display:flex;align-items:center;gap:10px;">
          <span class="avatar-initials ${r.avCls}">${esc(r.inits)}</span>
          <b>${esc(r.name)}</b>
        </div>
      </td>
      <td>${esc(r.ageSex)}</td>
      <td>${esc(r.contact)}</td>
      <td><span class="badge-setting ${r.setCls}">${esc(r.setting)}</span></td>
      <td><span class="badge-ep ${r.statCls}">${esc(r.status)}</span></td>
      <td>${esc(r.lastVisit)}</td>
      <td>
        <button type="button" class="light" data-action="patient-open" data-value="${esc(r.id)}" style="font-size:12px;padding:5px 12px;border-radius:6px;border-color:#cbd5e1;">Open Profile</button>
      </td>
    </tr>
  `;
}

function updateDirectoryTable() {
  const tbody = document.getElementById('dir-patient-tbody');
  if (!tbody) return;
  const pts = s?.patients || [];
  const fullList = pts.map(mapPatientToDirRow);
  const filtered = fullList.filter(row => {
    const matchSearch = !dirSearch || (row.name + ' ' + row.id + ' ' + row.contact).toLowerCase().includes(dirSearch.toLowerCase());
    const matchSetting = dirCareSettingFilter === 'All' || row.setting.toLowerCase().includes(dirCareSettingFilter.toLowerCase());
    const matchStatus = dirStatusFilter === 'All' || row.status === dirStatusFilter;
    return matchSearch && matchSetting && matchStatus;
  });

  if (filtered.length === 0) {
    tbody.innerHTML = `<tr><td colspan="8" style="text-align:center;padding:32px;color:#64748b;">${pts.length === 0 ? 'No registered patients in the database yet. Click "+ Register Patient" to register a patient.' : 'No patients matching the entered search filter.'}</td></tr>`;
  } else {
    tbody.innerHTML = filtered.slice(0, 10).map(renderDirTableRow).join('');
  }

  const countEl = document.getElementById('dir-showing-count');
  if (countEl) {
    countEl.textContent = `Showing 1–${Math.min(filtered.length, 10)} of ${pts.length} patients`;
  }

  // Synchronize stat cards
  const elReg = document.getElementById('dir-stat-reg');
  const elInpat = document.getElementById('dir-stat-inpat');
  const elOp = document.getElementById('dir-stat-op');
  const elToday = document.getElementById('dir-stat-today');
  if (elReg) elReg.textContent = pts.length;
  if (elInpat) elInpat.textContent = pts.filter(p => getCareSettingInfo(p).isIP).length;
  if (elOp) elOp.textContent = pts.filter(p => getCareSettingInfo(p).isOP).length;
  if (elToday) elToday.textContent = pts.filter(p => (p.created || p.registered || '').startsWith(C.today())).length;
}

// 4. Patient Directory Screen
function viewPatientDirectory() {
  const pts = s?.patients || [];
  const activeInpatients = pts.filter(p => getCareSettingInfo(p).isIP).length;
  const regCount = pts.length;
  const opCount = pts.filter(p => getCareSettingInfo(p).isOP).length;
  const regToday = pts.filter(p => (p.created || p.registered || '').startsWith(C.today())).length;

  const fullList = pts.map(mapPatientToDirRow);

  const filtered = fullList.filter(row => {
    const matchSearch = !dirSearch || (row.name + ' ' + row.id + ' ' + row.contact).toLowerCase().includes(dirSearch.toLowerCase());
    const matchSetting = dirCareSettingFilter === 'All' || row.setting.toLowerCase().includes(dirCareSettingFilter.toLowerCase());
    const matchStatus = dirStatusFilter === 'All' || row.status === dirStatusFilter;
    return matchSearch && matchSetting && matchStatus;
  });

  return `
    <div class="breadcrumb-nav">
      Patient Management <span>/</span> <b>Patient Directory</b>
    </div>

    <div class="dash-banner" style="margin-bottom:18px;">
      <div class="dash-title-wrap">
        <h1>Patient Directory</h1>
        <p>Find registered patients and open their records.</p>
      </div>
      <div>
        ${btn('+ Register Patient', 'nav', 'New Registration', 'primary')}
      </div>
    </div>

    <div class="stat-grid-4">
      <div class="stat-card-modern">
        <div class="stat-icon-circle blue">
          <svg width="22" height="22" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><path d="M17 21v-2a4 4 0 0 0-4-4H5a4 4 0 0 0-4 4v2"/><circle cx="9" cy="7" r="4"/><path d="M23 21v-2a4 4 0 0 0-3-3.87"/><path d="M16 3.13a4 4 0 0 1 0 7.75"/></svg>
        </div>
        <div class="stat-content">
          <span>Registered Patients</span>
          <strong id="dir-stat-reg">${regCount}</strong>
        </div>
      </div>

      <div class="stat-card-modern">
        <div class="stat-icon-circle green">
          <svg width="22" height="22" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><path d="M2 4v16M2 8h18a2 2 0 0 1 2 2v10M2 17h20M6 8v9"/></svg>
        </div>
        <div class="stat-content">
          <span>Active Inpatients</span>
          <strong id="dir-stat-inpat">${activeInpatients}</strong>
        </div>
      </div>

      <div class="stat-card-modern">
        <div class="stat-icon-circle purple">
          <svg width="22" height="22" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><rect x="3" y="4" width="18" height="18" rx="2"/><line x1="16" y1="2" x2="16" y2="6"/><line x1="8" y1="2" x2="8" y2="6"/><line x1="3" y1="10" x2="21" y2="10"/></svg>
        </div>
        <div class="stat-content">
          <span>Active OP Episodes</span>
          <strong id="dir-stat-op">${opCount}</strong>
        </div>
      </div>

      <div class="stat-card-modern">
        <div class="stat-icon-circle teal">
          <svg width="22" height="22" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><path d="M16 21v-2a4 4 0 0 0-4-4H5a4 4 0 0 0-4 4v2"/><circle cx="8.5" cy="7" r="4"/><line x1="20" y1="8" x2="20" y2="14"/><line x1="23" y1="11" x2="17" y2="11"/></svg>
        </div>
        <div class="stat-content">
          <span>Registered Today</span>
          <strong id="dir-stat-today">${regToday}</strong>
        </div>
      </div>
    </div>

    <div class="filter-bar-card">
      <div class="filter-search-input-wrap">
        <svg width="15" height="15" viewBox="0 0 24 24" fill="none" stroke="#94a3b8" stroke-width="2"><circle cx="11" cy="11" r="8"/><line x1="21" y1="21" x2="16.65" y2="16.65"/></svg>
        <input id="dir-search-input" placeholder="Search by name, patient ID or phone" value="${esc(dirSearch)}">
      </div>

      <div class="filter-select-group">
        <span>Care Setting</span>
        <select id="dir-setting-select">
          <option value="All" ${dirCareSettingFilter === 'All' ? 'selected' : ''}>All</option>
          <option value="Outpatient" ${dirCareSettingFilter === 'Outpatient' ? 'selected' : ''}>Outpatient</option>
          <option value="Inpatient" ${dirCareSettingFilter === 'Inpatient' ? 'selected' : ''}>Inpatient</option>
          <option value="Day Care" ${dirCareSettingFilter === 'Day Care' ? 'selected' : ''}>Day Care</option>
        </select>
      </div>

      <div class="filter-select-group">
        <span>Episode Status</span>
        <select id="dir-status-select">
          <option value="All" ${dirStatusFilter === 'All' ? 'selected' : ''}>All</option>
          <option value="Active" ${dirStatusFilter === 'Active' ? 'selected' : ''}>Active</option>
          <option value="Closed" ${dirStatusFilter === 'Closed' ? 'selected' : ''}>Closed</option>
        </select>
      </div>

      <button type="button" class="light" data-action="dir-clear-filters" style="font-size:12px;padding:6px 14px;">Clear filters</button>
    </div>

    <div class="card" style="padding: 20px 24px;">
      <div class="card-header-flex" style="margin-bottom: 12px;">
        <h3>Registered Patients</h3>
      </div>

      <table class="schedule-table">
        <thead>
          <tr>
            <th>Patient ID</th>
            <th>Patient</th>
            <th>Age / Sex</th>
            <th>Contact</th>
            <th>Care Setting</th>
            <th>Episode Status</th>
            <th>Last Visit</th>
            <th>Action</th>
          </tr>
        </thead>
        <tbody id="dir-patient-tbody">
          ${filtered.length > 0 ? filtered.slice(0, 10).map(renderDirTableRow).join('') : `
            <tr>
              <td colspan="8" style="text-align:center;padding:32px;color:#64748b;">
                ${pts.length === 0 ? 'No registered patients in the database yet. Click "+ Register Patient" to register a patient.' : 'No patients matching the entered search filter.'}
              </td>
            </tr>
          `}
        </tbody>
      </table>

      <div class="pagination-wrap">
        <div id="dir-showing-count">Showing 1–${Math.min(filtered.length, 10)} of ${regCount} patients</div>
        <div class="pagination-pages">
          <button type="button" class="page-btn">Previous</button>
          <button type="button" class="page-btn active">1</button>
          <button type="button" class="page-btn">Next</button>
        </div>
      </div>
    </div>

    <div class="info-notice-bar">
      <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><circle cx="12" cy="12" r="10"/><line x1="12" y1="16" x2="12" y2="12"/><line x1="12" y1="8" x2="12.01" y2="8"/></svg>
      <span>Select Open Profile to view demographics, contacts, documents and authorised patient history.</span>
    </div>
  `;
}

// 5. Patient Profile Screen matching user screenshot
function viewPatientProfile() {
  let p = patient(selected) || (s?.patients && s.patients[0]);
  if (!p) {
    return `
      <div class="breadcrumb-nav">
        Patient Management <span>/</span> <b>Patient Profile</b>
      </div>
      <div class="card" style="padding:48px 24px;text-align:center;">
        <h3>No Patient Record Selected</h3>
        <p style="color:#64748b;margin:8px 0 20px;">Please select an existing patient from the directory or register a new patient.</p>
        <div style="display:flex;justify-content:center;gap:12px;">
          <button type="button" class="light" data-action="nav" data-value="Patient Directory">← Go to Patient Directory</button>
          <button type="button" class="primary" data-action="nav" data-value="New Registration">+ Register Patient</button>
        </div>
      </div>
    `;
  }

  const info = getCareSettingInfo(p);
  const careSetting = info.setting;
  const setCls = info.setCls;
  const inits = (p.name || 'AR').split(' ').map(n => n[0]).slice(0, 2).join('').toUpperCase();
  const regDate = p.created || '02 Nov 2026';

  let guardianName = p.guardian_name || '';
  let rel = p.relationship || '';
  let cPhone = p.caregiver_phone || '';
  if (!guardianName && p.guardian) {
    guardianName = p.guardian.split('(')[0].trim();
    if (p.guardian.includes('(') && p.guardian.includes(')')) {
      rel = p.guardian.substring(p.guardian.indexOf('(') + 1, p.guardian.indexOf(')'));
    }
    if (p.guardian.includes('·')) {
      cPhone = p.guardian.split('·')[1].trim();
    }
  }
  if (!guardianName) guardianName = 'None on file';
  if (!rel) rel = '—';
  if (!cPhone) cPhone = '—';

  const tabs = ['Overview', 'Caregivers', 'Referrals', 'Documents', 'Consent', 'Care Episodes', 'Timeline'];

  // Compile timeline events from database for this patient
  const pEvents = [];
  pEvents.push({
    time: (p.created || '02 Nov 2026') + ' · 09:05 AM',
    cat: 'Administrative',
    title: 'Patient Record Registered',
    desc: `Registered as ${esc(careSetting)} patient by Reception. Initial treatment consent verified.`,
    dot: '#0284c7'
  });
  if (p.lastModified) {
    pEvents.push({
      time: (p.lastModified.slice(0, 10)) + ' · Profile Update',
      cat: 'Administrative',
      title: 'Patient Contact Details Updated',
      desc: `Demographic or caregiver contact details updated by ${esc(p.lastModifiedBy || 'Staff')}.`,
      dot: '#0d9488'
    });
  }
  (s?.assessments || []).filter(a => a.patient === p.id).forEach(a => {
    pEvents.push({
      time: (a.date || C.today()) + ' · Clinical Assessment',
      cat: 'Clinical',
      title: 'Initial Physiotherapy Assessment Conducted',
      desc: `Evaluated by ${staffName(a.author)}. Functional baseline: ${esc(a.baseline || 'Baseline physical assessment')}. Pain score: ${a.pain ?? 'N/A'}/10.`,
      dot: '#0d9488'
    });
  });
  (s?.plans || []).filter(pl => pl.patient === p.id).forEach(pl => {
    pEvents.push({
      time: (pl.date || C.today()) + ' · Care Plan',
      cat: 'Clinical',
      title: `Goal-Based Care Plan Formulated (${pl.status})`,
      desc: `Goal: ${esc(pl.goal)} | Target: ${esc(pl.target)} | Frequency: ${esc(pl.frequency)} | Author: ${staffName(pl.author)}`,
      dot: '#8b5cf6'
    });
  });
  (s?.appointments || []).filter(ap => ap.patient === p.id).forEach(ap => {
    pEvents.push({
      time: `${ap.date} · ${ap.time}`,
      cat: 'Appointments',
      title: `Therapy Session · ${ap.status}`,
      desc: `Therapist: ${staffName(ap.therapist)} · Room: ${esc(ap.room)} · Duration: ${ap.duration} min.`,
      dot: ap.status === 'Completed' ? '#10b981' : (ap.status === 'Cancelled' ? '#ef4444' : '#0ea5e9')
    });
  });
  (s?.notes || []).filter(n => n.patient === p.id).forEach(n => {
    const signed = (s?.signoffs || []).some(so => so.note === n.id);
    pEvents.push({
      time: `${n.date} · Treatment Note`,
      cat: 'Clinical',
      title: `Clinical Treatment Documentation ${signed ? 'Signed' : 'Awaiting Sign-off'}`,
      desc: `Author: ${staffName(n.author || n.therapist)} · Response: ${esc(n.response || n.treatment || 'Treatment completed')}`,
      dot: signed ? '#0d9488' : '#f59e0b'
    });
  });
  (s?.admissions || []).filter(ad => ad.patient === p.id).forEach(ad => {
    pEvents.push({
      time: `${ad.start} · Inpatient Admission`,
      cat: 'Clinical',
      title: `Bed Allocated: ${ad.bed} (${ad.status})`,
      desc: `Admitted to room with daily tariff rate ${money(ad.rate)}.`,
      dot: '#0284c7'
    });
    if (ad.status === 'Discharged') {
      pEvents.push({
        time: `${ad.end || C.today()} · Clinical Discharge`,
        cat: 'Clinical',
        title: 'Inpatient Ward Discharged',
        desc: 'Discharge care summary recorded and follow-up rehab scheduled.',
        dot: '#10b981'
      });
    }
  });
  (s?.payments || []).filter(pm => pm.patient === p.id).forEach(pm => {
    pEvents.push({
      time: `${pm.date} · Payment Receipt`,
      cat: 'Billing',
      title: `Payment Received: ${money(pm.amount)} (${pm.method})`,
      desc: `Reference: ${esc(pm.reference || pm.id)}. Reconciled in day accounts.`,
      dot: '#10b981'
    });
  });
  (s?.nursingObservations || []).filter(no => no.patient === p.id).forEach(no => {
    pEvents.push({
      time: `${no.recorded_at ? no.recorded_at.slice(0, 10) : C.today()} · Nursing Vitals`,
      cat: 'Nursing',
      title: `Vitals & Observations Recorded by ${staffName(no.nurse)}`,
      desc: `Pulse: ${no.pulse || '--'} bpm, BP: ${no.blood_pressure || '--'}, Temp: ${no.temperature || '--'}°F, SpO2: ${no.spo2 || '--'}%`,
      dot: '#0ea5e9'
    });
  });
  // Sort reverse chronological
  pEvents.sort((a, b) => b.time.localeCompare(a.time));

  let tabContent = '';
  if (profileTab === 'Overview') {
    tabContent = `
      <div class="profile-grid-layout">
        <!-- LEFT COLUMN -->
        <div class="profile-left-col">
          <!-- CARD 1: PERSONAL & CONTACT DETAILS -->
          <div class="profile-section-card">
            <div class="profile-card-head">
              <svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><path d="M20 21v-2a4 4 0 0 0-4-4H8a4 4 0 0 0-4 4v2"/><circle cx="12" cy="7" r="4"/></svg>
              <span>Personal & Contact Details</span>
            </div>
            <div class="profile-detail-grid-3">
              <div class="profile-field-item">
                <span class="profile-field-label">Full Name</span>
                <span class="profile-field-value">${esc(p.name)}</span>
              </div>
              <div class="profile-field-item">
                <span class="profile-field-label">Date of Birth</span>
                <span class="profile-field-value">${esc(p.dob || '—')}</span>
              </div>
              <div class="profile-field-item">
                <span class="profile-field-label">Sex</span>
                <span class="profile-field-value">${esc(p.sex || '—')}</span>
              </div>

              <div class="profile-field-item">
                <span class="profile-field-label">Primary Mobile</span>
                <span class="profile-field-value">${p.phone ? '+91 ' + esc(p.phone) : '—'}</span>
              </div>
              <div class="profile-field-item">
                <span class="profile-field-label">Alternate Mobile</span>
                <span class="profile-field-value">${p.alternate_phone ? '+91 ' + esc(p.alternate_phone) : '—'}</span>
              </div>
              <div class="profile-field-item">
                <span class="profile-field-label">Email</span>
                <span class="profile-field-value">${esc(p.email || '—')}</span>
              </div>

              <div class="profile-field-item">
                <span class="profile-field-label">Preferred Language</span>
                <span class="profile-field-value">${esc(p.preferred_language || 'English')}</span>
              </div>
              <div class="profile-field-item">
                <span class="profile-field-label">Preferred Contact Method</span>
                <span class="profile-field-value">${esc(p.contact_method || 'Phone call')}</span>
              </div>
              <div class="profile-field-item">
                <span class="profile-field-label">Patient ID</span>
                <span class="profile-field-value">${esc(p.id)}</span>
              </div>
            </div>
          </div>

          <!-- CARD 2: RESIDENTIAL ADDRESS -->
          <div class="profile-section-card">
            <div class="profile-card-head">
              <svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><path d="M21 10c0 7-9 13-9 13s-9-6-9-13a9 9 0 0 1 18 0z"/><circle cx="12" cy="10" r="3"/></svg>
              <span>Residential Address</span>
            </div>
            <div style="font-size:13px;line-height:1.6;color:#334155;">
              ${esc(p.address || 'Address not recorded')}${p.city ? `<br>${esc(p.city)}${p.pincode ? ' ' + esc(p.pincode) : ''}` : ''}
            </div>
          </div>

          <!-- CARD 3: REFERRAL DETAILS -->
          <div class="profile-section-card">
            <div class="profile-card-head">
              <svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><path d="M16 3h5v5M4 20L21 3M21 16v5h-5M15 15l6 6M4 4l5 5"/></svg>
              <span>Referral Details</span>
            </div>
            <div class="profile-detail-grid-3">
              <div class="profile-field-item">
                <span class="profile-field-label">Referral Source</span>
                <span class="profile-field-value">${esc(p.referral_source || 'Self / Walk-in')}</span>
              </div>
              <div class="profile-field-item">
                <span class="profile-field-label">Referring Centre</span>
                <span class="profile-field-value">${esc(p.referring_doctor || '—')}</span>
              </div>
              <div class="profile-field-item">
                <span class="profile-field-label">Registration Reason</span>
                <span class="profile-field-value">${esc(p.concern || 'General rehabilitation & physiotherapy evaluation')}</span>
              </div>
            </div>
          </div>
        </div>

        <!-- RIGHT COLUMN -->
        <div class="profile-right-col">
          <!-- CARD 1: EMERGENCY CONTACT -->
          <div class="profile-section-card">
            <div class="profile-card-head">
              <svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><path d="M17 21v-2a4 4 0 0 0-4-4H5a4 4 0 0 0-4 4v2"/><circle cx="9" cy="7" r="4"/><path d="M23 21v-2a4 4 0 0 0-3-3.87"/><path d="M16 3.13a4 4 0 0 1 0 7.75"/></svg>
              <span>Emergency Contact</span>
            </div>
            <div style="font-size:14px;font-weight:700;color:#0f172a;">${esc(guardianName)}</div>
            <div style="font-size:12px;color:#64748b;margin:2px 0 6px;">${esc(rel)}</div>
            <div style="font-size:13px;color:#0f172a;font-weight:500;">+91 ${esc(cPhone)}</div>
            <button type="button" class="profile-link-btn" data-action="set-profile-tab" data-value="Caregivers">View caregivers →</button>
          </div>

          <!-- CARD 2: RECENT CHANGES -->
          <div class="profile-section-card">
            <div class="profile-card-head">
              <svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><circle cx="12" cy="12" r="10"/><polyline points="12 6 12 12 16 14"/></svg>
              <span>Recent Changes</span>
            </div>
            <div class="mini-timeline">
              ${pEvents.slice(0, 3).map(ev => `
                <div class="mini-timeline-item">
                  <div class="mini-timeline-dot" style="background:${ev.dot};box-shadow:0 0 0 1px ${ev.dot};"></div>
                  <div class="mini-timeline-time">${esc(ev.time)}</div>
                  <div class="mini-timeline-desc">${esc(ev.title)}</div>
                </div>
              `).join('')}
            </div>
            <button type="button" class="profile-link-btn" data-action="set-profile-tab" data-value="Timeline">View timeline →</button>
          </div>
        </div>
      </div>
    `;
  } else if (profileTab === 'Caregivers') {
    tabContent = `
      <div class="profile-section-card">
        <div class="profile-card-head" style="justify-content:space-between;">
          <div style="display:flex;align-items:center;gap:10px;">
            <svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><path d="M17 21v-2a4 4 0 0 0-4-4H5a4 4 0 0 0-4 4v2"/><circle cx="9" cy="7" r="4"/><path d="M23 21v-2a4 4 0 0 0-3-3.87"/><path d="M16 3.13a4 4 0 0 1 0 7.75"/></svg>
            <span>Caregivers & Emergency Contacts</span>
          </div>
          <button type="button" class="primary" data-action="open-edit-caregivers" data-value="${esc(p.id)}" style="font-size:12px;padding:6px 14px;">+ Edit / Add Caregiver</button>
        </div>
        <div style="display:grid;grid-template-columns:1fr 1fr;gap:18px;">
          <div style="background:#f8fafc;border:1px solid #e2e8f0;border-radius:8px;padding:18px;">
            <div style="display:flex;justify-content:space-between;align-items:center;margin-bottom:8px;">
              <strong style="font-size:15px;color:#0f172a;">${esc(guardianName)}</strong>
              <span class="badge teal">Primary Emergency Contact</span>
            </div>
            <p style="margin:4px 0;font-size:13px;color:#475569;"><b>Relationship:</b> ${esc(rel)}</p>
            <p style="margin:4px 0;font-size:13px;color:#475569;"><b>Mobile Phone:</b> +91 ${esc(cPhone)}</p>
            <p style="margin:6px 0 0;font-size:12px;color:#059669;">✓ Authorized for medical emergency decisions & session notifications.</p>
          </div>
          <div style="background:#f8fafc;border:1px ${p.secondary_guardian ? 'solid #e2e8f0' : 'dashed #cbd5e1'};border-radius:8px;padding:18px;">
            ${p.secondary_guardian ? `
              <div style="display:flex;justify-content:space-between;align-items:center;margin-bottom:8px;">
                <strong style="font-size:15px;color:#0f172a;">${esc(p.secondary_guardian)}</strong>
                <span class="badge blue">Secondary Contact</span>
              </div>
              <p style="margin:4px 0;font-size:13px;color:#475569;"><b>Status:</b> Alternate contact recorded on file.</p>
            ` : `
              <div style="text-align:center;padding:10px 0;">
                <p style="font-size:13px;color:#64748b;margin-bottom:10px;">Secondary caregiver or guardian not yet recorded.</p>
                <button type="button" class="light" data-action="open-edit-caregivers" data-value="${esc(p.id)}" style="font-size:12px;padding:6px 14px;">+ Add Secondary Contact</button>
              </div>
            `}
          </div>
        </div>
      </div>
    `;
  } else if (profileTab === 'Referrals') {
    tabContent = `
      <div class="profile-section-card">
        <div class="profile-card-head" style="justify-content:space-between;">
          <div style="display:flex;align-items:center;gap:10px;">
            <svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><path d="M16 3h5v5M4 20L21 3M21 16v5h-5M15 15l6 6M4 4l5 5"/></svg>
            <span>Clinical Referral & Medical Origin</span>
          </div>
          <button type="button" class="primary" data-action="open-edit-referral" data-value="${esc(p.id)}" style="font-size:12px;padding:6px 14px;">✏ Edit Referral Details</button>
        </div>
        <div style="background:#f8fafc;border:1px solid #e2e8f0;border-radius:8px;padding:18px;margin-bottom:18px;">
          <div style="display:flex;justify-content:space-between;align-items:center;margin-bottom:12px;">
            <strong style="font-size:15px;color:#0f172a;">${esc(p.referring_doctor || 'Self-referral / Direct')}</strong>
            <span class="badge teal">✓ Verified Referral</span>
          </div>
          <div class="profile-detail-grid-3">
            <div class="profile-field-item">
              <span class="profile-field-label">Referring Medical Centre</span>
              <span class="profile-field-value">${esc(p.referral_center || p.referring_doctor || 'Direct Consultation')}</span>
            </div>
            <div class="profile-field-item">
              <span class="profile-field-label">Referral Channel</span>
              <span class="profile-field-value">${esc(p.referral_source || 'Doctor referral')}</span>
            </div>
            <div class="profile-field-item">
              <span class="profile-field-label">Date of Referral</span>
              <span class="profile-field-value">${esc(p.referral_date || p.created || '02 Nov 2026')}</span>
            </div>
          </div>
          <div style="margin-top:14px;padding-top:12px;border-top:1px solid #e2e8f0;">
            <span class="profile-field-label">Clinical Indication / Diagnosis</span>
            <p style="font-size:13px;color:#1e293b;margin:4px 0 0;font-weight:500;">
              ${esc(p.concern || 'Post-surgical rehabilitation & functional re-education following knee surgery.')}
            </p>
          </div>
        </div>
        <div style="display:flex;gap:12px;">
          <button type="button" class="light" data-action="open-upload-doc" data-value="${esc(p.id)}" style="font-size:12px;padding:7px 16px;">+ Attach Referral Document</button>
          ${['clinical_lead', 'therapist'].includes(user.role) ? `<button type="button" class="primary" data-action="assessment" data-value="${esc(p.id)}" style="font-size:12px;padding:7px 16px;">📅 Initial Clinical Assessment</button>` : ''}
        </div>
      </div>
    `;
  } else if (profileTab === 'Documents') {
    const customDocs = p.documents || [];
    tabContent = `
      <div class="profile-section-card">
        <div class="profile-card-head" style="justify-content:space-between;">
          <div style="display:flex;align-items:center;gap:10px;">
            <svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><path d="M13 2H6a2 2 0 0 0-2 2v16a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2V9z"/><polyline points="13 2 13 9 20 9"/></svg>
            <span>Patient Documents & Clinical Attachments</span>
          </div>
          <button type="button" class="primary" data-action="open-upload-doc" data-value="${esc(p.id)}" style="font-size:12px;padding:6px 14px;">+ Upload Document</button>
        </div>
        <div style="display:flex;flex-direction:column;gap:12px;">
          ${customDocs.length > 0 ? customDocs.map(cd => `
            <div class="doc-item-row">
              <div style="display:flex;align-items:center;gap:12px;">
                <span style="font-size:24px;">📁</span>
                <div>
                  <strong style="font-size:13px;color:#0f172a;display:block;">${esc(cd.title)}</strong>
                  <span style="font-size:11px;color:#64748b;">${cd.size || '1.1 MB'} · Uploaded by ${esc(cd.author || 'Staff')} · ${esc(cd.date || C.today())}</span>
                </div>
              </div>
              <div style="display:flex;align-items:center;gap:10px;">
                <span class="badge blue">${esc(cd.category || 'Clinical Document')}</span>
                <button type="button" class="light" data-action="preview-doc" data-value="${esc(cd.title)}" style="font-size:11px;padding:4px 10px;">View</button>
              </div>
            </div>
          `).join('') : `
            <div style="text-align:center;padding:24px;color:#64748b;font-size:13px;">
              No documents uploaded for this patient yet.<br>
              <button type="button" class="primary" data-action="open-upload-doc" data-value="${esc(p.id)}" style="margin-top:10px;font-size:12px;padding:6px 14px;">+ Upload Document</button>
            </div>
          `}
        </div>
      </div>
    `;
  } else if (profileTab === 'Consent') {
    const customConsents = p.consents || [];
    tabContent = `
      <div class="profile-section-card">
        <div class="profile-card-head" style="justify-content:space-between;">
          <div style="display:flex;align-items:center;gap:10px;">
            <svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><path d="M14 2H6a2 2 0 0 0-2 2v16a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2V8z"/><polyline points="14 2 14 8 20 8"/><path d="M9 15l2 2 4-4"/></svg>
            <span>Consent & Treatment Attestation Records</span>
          </div>
          <button type="button" class="primary" data-action="open-record-consent" data-value="${esc(p.id)}" style="font-size:12px;padding:6px 14px;">+ Record New Consent</button>
        </div>
        <div style="background:#f0fdf4;border:1px solid #bbf7d0;border-radius:8px;padding:16px;margin-bottom:16px;">
          <div style="display:flex;align-items:center;gap:8px;margin-bottom:6px;">
            <span style="color:#16a34a;font-size:16px;">✓</span>
            <strong style="color:#15803d;font-size:14px;">Initial Registration & Rehabilitation Consent Confirmed</strong>
          </div>
          <p style="font-size:13px;color:#166534;margin:0;line-height:1.5;">
            Consent was formally confirmed and recorded at registration. Authorises initial physical therapy assessment, goal-based care planning, therapeutic modalities, and vital signs monitoring.
          </p>
          <div class="profile-detail-grid-3" style="margin-top:12px;padding-top:10px;border-top:1px solid #dcfce7;">
            <div class="profile-field-item"><span class="profile-field-label">Consent Status</span><span class="badge teal">Consent Confirmed</span></div>
            <div class="profile-field-item"><span class="profile-field-label">Date Recorded</span><span class="profile-field-value">${esc(regDate)}</span></div>
            <div class="profile-field-item"><span class="profile-field-label">Attesting Staff</span><span class="profile-field-value">Centre Reception</span></div>
          </div>
        </div>
        ${customConsents.map(cc => `
          <div style="background:#f8fafc;border:1px solid #e2e8f0;border-radius:8px;padding:16px;margin-bottom:12px;">
            <div style="display:flex;justify-content:space-between;align-items:center;margin-bottom:6px;">
              <strong style="font-size:14px;color:#0f172a;">${esc(cc.type)}</strong>
              <span class="badge teal">Verified Consent</span>
            </div>
            <p style="font-size:13px;color:#475569;margin:4px 0;">${esc(cc.notes || 'Informed consent obtained and on file.')}</p>
            <div class="profile-detail-grid-3" style="margin-top:10px;">
              <div class="profile-field-item"><span class="profile-field-label">Consenting Person</span><span class="profile-field-value">${esc(cc.person || 'Patient Self')}</span></div>
              <div class="profile-field-item"><span class="profile-field-label">Witnessed By</span><span class="profile-field-value">${esc(cc.staff || 'Staff')}</span></div>
              <div class="profile-field-item"><span class="profile-field-label">Date Recorded</span><span class="profile-field-value">${esc(cc.date || C.today())}</span></div>
            </div>
          </div>
        `).join('')}
      </div>
    `;
  } else if (profileTab === 'Care Episodes') {
    const plans = (s?.plans || []).filter(pl => pl.patient === p.id);
    const appts = (s?.appointments || []).filter(ap => ap.patient === p.id);
    const completedCount = appts.filter(ap => ap.status === 'Completed').length;
    const totalCount = Math.max(appts.length, 12);
    const pct = Math.round((completedCount / totalCount) * 100);

    tabContent = `
      <div class="profile-section-card">
        <div class="profile-card-head" style="justify-content:space-between;">
          <div style="display:flex;align-items:center;gap:10px;">
            <svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><rect x="2" y="7" width="20" height="14" rx="2"/><path d="M16 21V5a2 2 0 0 0-2-2h-4a2 2 0 0 0-2 2v16"/></svg>
            <span>Episodes of Care</span>
          </div>
          ${['clinical_lead', 'therapist'].includes(user.role) ? `<button type="button" class="primary" data-action="plan" data-value="${esc(p.id)}" style="font-size:12px;padding:6px 14px;">+ New Care Plan</button>` : ''}
        </div>

        <div class="episode-card">
          <div class="episode-card-header">
            <div>
              <strong style="font-size:16px;color:#0f172a;">Episode #EP-${p.id.slice(-4) || '2026-08'} · Physiotherapy Rehabilitation</strong>
              <div style="font-size:12px;color:#64748b;margin-top:2px;">
                Started: <b>${esc(regDate)}</b> · Care Setting: <span class="badge-setting ${setCls}">${esc(careSetting)}</span>
              </div>
            </div>
            <span class="badge-ep active">Active Episode</span>
          </div>

          <div style="margin:12px 0;">
            <div style="display:flex;justify-content:space-between;font-size:12px;color:#64748b;margin-bottom:4px;">
              <span>Session Milestones (${completedCount} of ${totalCount} completed)</span>
              <strong>${pct}% Progress</strong>
            </div>
            <div class="progress-bar-wrap">
              <div class="progress-bar-fill" style="width:${pct}%;"></div>
            </div>
          </div>

          ${plans.length > 0 ? plans.map(pl => `
            <div style="background:#f8fafc;border:1px solid #e2e8f0;border-radius:8px;padding:14px;margin-top:12px;">
              <div style="display:flex;justify-content:space-between;margin-bottom:4px;">
                <strong style="font-size:13px;color:#0f172a;">Goal: ${esc(pl.goal)}</strong>
                <span class="badge teal">${pl.status}</span>
              </div>
              <p style="font-size:12px;color:#475569;margin:2px 0;"><b>Target:</b> ${esc(pl.target)} · <b>Frequency:</b> ${esc(pl.frequency)}</p>
              <small style="color:#64748b;">Review due: ${esc(pl.review)} · Clinician: ${staffName(pl.author)}</small>
            </div>
          `).join('') : `
            <div style="background:#f8fafc;border:1px dashed #cbd5e1;border-radius:8px;padding:14px;margin-top:12px;font-size:13px;color:#64748b;">
              Initial assessment completed. Goal-based care plan ready to be authored by Clinical Lead.
            </div>
          `}

          <div style="display:flex;gap:10px;margin-top:16px;align-items:center;">
            ${btn('📅 Book Session in Episode', 'book', p.id, 'primary')}
            ${['clinical_lead', 'therapist'].includes(user.role) ? btn('Initial Assessment', 'assessment', p.id, 'light') : ''}
            ${['clinical_lead', 'therapist'].includes(user.role) ? btn('+ Care Plan', 'plan', p.id, 'light') : ''}
          </div>
        </div>
      </div>
    `;
  } else if (profileTab === 'Timeline') {
    const filterPills = ['All', 'Clinical', 'Appointments', 'Nursing', 'Billing', 'Administrative'];
    const filteredEvents = timelineFilter === 'All' ? pEvents : pEvents.filter(e => e.cat === timelineFilter);

    tabContent = `
      <div class="profile-section-card">
        <div class="profile-card-head" style="justify-content:space-between;">
          <div style="display:flex;align-items:center;gap:10px;">
            <svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><circle cx="12" cy="12" r="10"/><polyline points="12 6 12 12 14 14"/></svg>
            <span>Complete Patient Care Timeline</span>
          </div>
          <span style="font-size:12px;color:#64748b;">${filteredEvents.length} chronological events</span>
        </div>

        <div class="timeline-filter-pills">
          ${filterPills.map(fp => `
            <button type="button" class="timeline-pill ${timelineFilter === fp ? 'active' : ''}" data-action="filter-timeline" data-value="${fp}">
              ${fp}
            </button>
          `).join('')}
        </div>

        <div class="mini-timeline" style="margin-left:8px;">
          ${filteredEvents.map(ev => `
            <div class="mini-timeline-item">
              <div class="mini-timeline-dot" style="background:${ev.dot};box-shadow:0 0 0 1px ${ev.dot};"></div>
              <div class="mini-timeline-time">${esc(ev.time)} · <span class="badge" style="font-size:10px;padding:2px 6px;">${esc(ev.cat)}</span></div>
              <div class="mini-timeline-desc"><b>${esc(ev.title)}</b>: ${esc(ev.desc)}</div>
            </div>
          `).join('')}
          ${filteredEvents.length === 0 ? '<p style="color:#64748b;font-size:13px;">No events recorded in this category.</p>' : ''}
        </div>
      </div>
    `;
  }

  return `
    <div class="breadcrumb-nav">
      Patient Management <span>/</span> <button type="button" class="text" data-action="nav" data-value="Patient Directory" style="font-size:inherit;padding:0;color:inherit;font-weight:normal;">Patient Directory</button> <span>/</span> <b>${esc(p.name)}</b>
    </div>

    <div class="dash-banner" style="margin-bottom:20px;">
      <div class="dash-title-wrap">
        <h1>${page === 'Profile & Contacts' ? 'Profile & Contacts' : 'Patient Profile'}</h1>
        <p>View and maintain patient demographic, caregiver, clinical and episode details.</p>
      </div>
      <div style="display:flex;align-items:center;gap:12px;">
        <button type="button" class="light" data-action="nav" data-value="Patient Directory" style="font-size:13px;padding:8px 16px;border-radius:6px;border-color:#cbd5e1;">← Back to Directory</button>
        <button type="button" class="primary" data-action="open-edit-patient" data-value="${esc(p.id)}" style="font-size:13px;padding:8px 18px;border-radius:6px;display:flex;align-items:center;gap:6px;">
          <svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><path d="M11 4H4a2 2 0 0 0-2 2v14a2 2 0 0 0 2 2h14a2 2 0 0 0 2-2v-7"/><path d="M18.5 2.5a2.121 2.121 0 0 1 3 3L12 15l-4 1 1-4 9.5-9.5z"/></svg>
          Edit Details
        </button>
      </div>
    </div>

    <div class="patient-profile-header-card">
      <div class="profile-header-left">
        <div class="profile-avatar-circle">${esc(inits)}</div>
        <div>
          <div class="profile-title-details">
            <span class="profile-name">${esc(p.name)}</span>
            <span class="badge-setting ${setCls}">${esc(careSetting)}</span>
            <span class="badge-ep active">Active Episode</span>
          </div>
          <div class="profile-sub-line">${esc(p.id)} &nbsp;·&nbsp; ${p.age || 36} years &nbsp;·&nbsp; ${esc(p.sex || 'Female')}</div>
        </div>
      </div>
      <div class="profile-registered-date">
        <svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="#64748b" stroke-width="2"><rect x="3" y="4" width="18" height="18" rx="2"/><line x1="16" y1="2" x2="16" y2="6"/><line x1="8" y1="2" x2="8" y2="6"/><line x1="3" y1="10" x2="21" y2="10"/></svg>
        <div>
          <span>Registered</span>
          <strong>${esc(regDate)}</strong>
        </div>
      </div>
    </div>

    <div class="profile-nav-tabs">
      ${tabs.map(t => `
        <button type="button" class="profile-tab-btn ${profileTab === t ? 'active' : ''}" data-action="set-profile-tab" data-value="${t}">
          ${t}
        </button>
      `).join('')}
    </div>

    ${tabContent}

    <div class="info-notice-bar" style="margin-top:24px;justify-content:space-between;">
      <div style="display:flex;align-items:center;gap:8px;">
        <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><circle cx="12" cy="12" r="10"/><line x1="12" y1="16" x2="12" y2="12"/><line x1="12" y1="8" x2="12.01" y2="8"/></svg>
        <span>To update this patient, select <button type="button" class="text" data-action="open-edit-patient" data-value="${esc(p.id)}" style="font-size:inherit;padding:0;color:#0284c7;font-weight:600;">Edit Details</button>. To create a different patient, use <button type="button" class="text" data-action="nav" data-value="New Registration" style="font-size:inherit;padding:0;color:#0284c7;font-weight:600;">New Registration</button>.</span>
      </div>
      
    </div>
  `;
}

// 4. Beds & Admissions Screen
function viewBeds() {
  const occ = (s?.admissions || []).filter(a => a.status === 'Active');
  const ready = (s?.beds || []).filter(b => b.status === 'Ready' && !occ.some(a => a.bed === b.id));
  const cleaning = (s?.beds || []).filter(b => b.status === 'Cleaning');

  return `
    <div class="dash-banner">
      <div class="dash-title-wrap">
        <h1>Admissions & Beds</h1>
        <p>Inpatient capacity: 20 overnight beds. Manage occupancy, bed allocation and readiness.</p>
      </div>
      <div>
        ${btn('+ New Admission', 'admit', '', 'primary')}
      </div>
    </div>

    <div class="stat-grid-5" style="grid-template-columns: repeat(3, 1fr); margin-bottom: 20px;">
      <div class="stat-card-modern">
        <div class="stat-icon-circle teal"><svg width="22" height="22" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><path d="M2 4v16M2 8h18a2 2 0 0 1 2 2v10M2 17h20M6 8v9"/></svg></div>
        <div class="stat-content"><span>Occupied Beds</span><strong>${occ.length}</strong><small>Inpatient stays</small></div>
      </div>
      <div class="stat-card-modern">
        <div class="stat-icon-circle blue"><svg width="22" height="22" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><circle cx="12" cy="12" r="10"/><polyline points="12 6 12 12 16 14"/></svg></div>
        <div class="stat-content"><span>Ready for Admission</span><strong>${ready.length}</strong><small>Sanitised beds</small></div>
      </div>
      <div class="stat-card-modern">
        <div class="stat-icon-circle amber"><svg width="22" height="22" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><path d="M12 22s8-4 8-10V5l-8-3-8 3v7c0 6 8 10 8 10z"/></svg></div>
        <div class="stat-content"><span>Cleaning Turnover</span><strong>${cleaning.length}</strong><small>Awaiting release</small></div>
      </div>
    </div>

    <div class="card">
      <div class="card-header-flex">
        <h3>Live Bed Matrix</h3>
      </div>
      <div class="bed-matrix-20">
        ${(s?.beds || []).map(b => {
          const a = occ.find(x => x.bed === b.id);
          const status = a ? 'occupied' : b.status === 'Cleaning' ? 'cleaning' : 'ready';
          return `
            <div class="bed-tile ${status}" data-action="bed-click" data-value="${b.id}">
              <span class="bed-tile-icon"><svg width="22" height="22" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><path d="M2 4v16M2 8h18a2 2 0 0 1 2 2v10M2 17h20M6 8v9"/></svg></span>
              <span class="bed-tile-id">${b.id}</span>
              <small style="font-size:10px">${a ? name(a.patient) : b.status}</small>
            </div>
          `;
        }).join('')}
      </div>
    </div>
  `;
}

// 5. Scheduling Screen
function viewTherapySchedule() {
  const appts = (s?.appointments || []).filter(a => a.date === scheduleDate).sort((a, b) => a.time.localeCompare(b.time));
  return `
    <div class="dash-banner">
      <div class="dash-title-wrap">
        <h1>Scheduling</h1>
        <p>Coordinate patients, therapists, treatment rooms and appointments.</p>
      </div>
      <div>
        ${btn('+ Book Session', 'book', '', 'primary')}
      </div>
    </div>
    <div class="toolbar">
      <label>Schedule date <input id="schedule-date" type="date" value="${scheduleDate}"></label>
      <span class="badge teal">Conflict protection active</span>
    </div>
    <div class="card">
      <table class="schedule-table">
        <thead><tr><th>Time</th><th>Patient</th><th>Therapist</th><th>Room</th><th>Status</th><th>Action</th></tr></thead>
        <tbody>
          ${appts.map(a => `
            <tr>
              <td><b>${a.time}</b></td>
              <td><b>${name(a.patient)}</b></td>
              <td>${staffName(a.therapist)}</td>
              <td>${esc(a.room)}</td>
              <td><span class="badge-status ${a.status === 'Completed' ? 'completed' : 'scheduled'}">${a.status}</span></td>
              <td>
                ${['Scheduled', 'Arrived'].includes(a.status) ? `
                  ${a.status === 'Scheduled' ? btn('Check in', 'arrive', a.id, 'small') : ''}
                  ${btn('Session note', 'session', a.id, 'small primary')}
                  ${btn('Cancel', 'cancel', a.id, 'small text')}
                ` : btn('View', 'patient-open', a.patient, 'small text')}
              </td>
            </tr>
          `).join('')}
        </tbody>
      </table>
      ${!appts.length ? empty('No sessions booked for ' + scheduleDate) : ''}
    </div>
  `;
}


// --- CLINICAL ASSESSMENT WORKFLOW & FORMS (MATCHING PROPOSED DESIGN) ---
function viewClinicalAssessment() {
  const p = patient(astSelectedPatient || selected) || (s?.patients && s.patients[0]) || null;

  const astList = (s?.assessments || []).map(a => {
    const pt = patient(a.patient) || {};
    return {
      id: a.id,
      patientId: a.patient,
      patientName: pt.name || 'Patient',
      mrn: pt.mrn || (a.patient.length > 8 ? a.patient.slice(0, 8).toUpperCase() : a.patient),
      episode: `${a.patient.length > 8 ? a.patient.slice(0, 8).toUpperCase() : a.patient} · ${a.episode || 'EP-001'}`,
      episodeTitle: a.episodeTitle || 'Rehabilitation Care',
      type: a.assessment_type || 'Initial',
      date: a.date || a.assessment_date || C.today(),
      status: a.status || 'Signed',
      clinician: staffName(a.clinician || a.author),
      template: a.template || 'Musculoskeletal',
      dob: pt.dob || '—',
      sex: pt.sex || '—',
      signed_by: a.signed_by || '',
      signed_at: a.signed_at || '',
      raw: a
    };
  });

  let filtered = astList;
  if (astSearchQuery) {
    const q = astSearchQuery.toLowerCase();
    filtered = filtered.filter(item =>
      item.patientName.toLowerCase().includes(q) ||
      item.mrn.toLowerCase().includes(q) ||
      item.patientId.toLowerCase().includes(q)
    );
  }
  if (astEpisodeFilter !== 'All') {
    filtered = filtered.filter(item => item.episodeTitle.toLowerCase().includes(astEpisodeFilter.toLowerCase()));
  }
  if (astStatusFilter !== 'All') {
    filtered = filtered.filter(item => item.status.toLowerCase() === astStatusFilter.toLowerCase());
  }
  if (astClinicianFilter !== 'All') {
    filtered = filtered.filter(item => item.clinician.toLowerCase().includes(astClinicianFilter.toLowerCase()));
  }

  const curAst = astList.find(a => a.id === astSelectedId) || astList[0] || {};
  const curPatient = patient(curAst.patientId) || p || { id: '', name: 'No Patient Selected', mrn: '—', dob: '—', sex: '—' };
  const isSigned = (curAst.status === 'Signed') || astIsSigned;

  // TAB 1: Assessment Worklist
  const worklistHtml = `
    <div>
      <div style="font-size:13px;color:#475569;margin-bottom:14px;display:flex;justify-content:space-between;align-items:center;">
        <span>Find a patient and open or create an assessment.</span>
        <span style="color:#64748b;font-size:12px;">• One record per assessment, linked to a care episode.</span>
      </div>

      <div class="worklist-filter-bar">
        <div>
          <label style="font-size:11px;font-weight:600;color:#64748b;text-transform:uppercase;display:block;margin-bottom:4px;">Patient search</label>
          <input type="text" id="ast-search-input" placeholder="🔍 Name or MRN" value="${esc(astSearchQuery)}"
            style="width:100%;padding:8px 12px;border:1px solid #cbd5e1;border-radius:6px;font-size:13px;box-sizing:border-box;">
        </div>
        <div>
          <label style="font-size:11px;font-weight:600;color:#64748b;text-transform:uppercase;display:block;margin-bottom:4px;">Episode</label>
          <select id="ast-filter-ep-sel" style="width:100%;padding:8px 10px;border:1px solid #cbd5e1;border-radius:6px;font-size:13px;">
            <option ${astEpisodeFilter === 'All' ? 'selected' : ''}>All episodes</option>
            <option ${astEpisodeFilter === 'Community Rehab' ? 'selected' : ''}>Community Rehab</option>
            <option ${astEpisodeFilter === 'Post-operative Rehab' ? 'selected' : ''}>Post-operative Rehab</option>
            <option ${astEpisodeFilter === 'Falls Prevention' ? 'selected' : ''}>Falls Prevention</option>
          </select>
        </div>
        <div>
          <label style="font-size:11px;font-weight:600;color:#64748b;text-transform:uppercase;display:block;margin-bottom:4px;">Status</label>
          <select id="ast-filter-st-sel" style="width:100%;padding:8px 10px;border:1px solid #cbd5e1;border-radius:6px;font-size:13px;">
            <option ${astStatusFilter === 'All' ? 'selected' : ''}>All status</option>
            <option ${astStatusFilter === 'Draft' ? 'selected' : ''}>Draft</option>
            <option ${astStatusFilter === 'Awaiting review' ? 'selected' : ''}>Awaiting review</option>
            <option ${astStatusFilter === 'Signed' ? 'selected' : ''}>Signed</option>
          </select>
        </div>
        <div>
          <label style="font-size:11px;font-weight:600;color:#64748b;text-transform:uppercase;display:block;margin-bottom:4px;">Clinician</label>
          <select id="ast-filter-cl-sel" style="width:100%;padding:8px 10px;border:1px solid #cbd5e1;border-radius:6px;font-size:13px;">
            <option value="All" ${astClinicianFilter === 'All' ? 'selected' : ''}>All clinicians</option>
            ${(s?.staff || []).filter(u => ['clinical_lead', 'therapist'].includes(u.role)).map(u => `<option value="${esc(u.name)}" ${astClinicianFilter === u.name ? 'selected' : ''}>${esc(u.name)}</option>`).join('')}
          </select>
        </div>
      </div>

      <table style="width:100%;border-collapse:collapse;background:#fff;border:1px solid #e2e8f0;border-radius:8px;overflow:hidden;box-shadow:0 1px 3px rgba(0,0,0,0.03);">
        <thead>
          <tr style="background:#f8fafc;border-bottom:1px solid #e2e8f0;text-align:left;font-size:12px;color:#64748b;font-weight:600;">
            <th style="padding:12px 16px;">Patient</th>
            <th style="padding:12px 16px;">Episode</th>
            <th style="padding:12px 16px;">Assessment</th>
            <th style="padding:12px 16px;">Status</th>
            <th style="padding:12px 16px;text-align:right;">Action</th>
          </tr>
        </thead>
        <tbody>
          ${filtered.length === 0 ? `
            <tr>
              <td colspan="5" style="text-align:center;padding:36px;color:#64748b;">
                No clinical assessments recorded yet. Click <b>+ New Assessment</b> to evaluate a patient.
              </td>
            </tr>
          ` : filtered.map(row => {
            const stCls = row.status === 'Draft' ? 'draft' : (row.status === 'Awaiting review' ? 'review' : 'signed');
            return `
              <tr style="border-bottom:1px solid #f1f5f9;font-size:13px;transition:background .15s;" >
                <td style="padding:12px 16px;">
                  <strong style="color:#0f172a;display:block;">${esc(row.patientName)}</strong>
                  <span style="font-size:11px;color:#64748b;">MRN: ${esc(row.mrn)}</span>
                </td>
                <td style="padding:12px 16px;">
                  <span style="color:#0f172a;font-weight:500;display:block;">${esc(row.episode)}</span>
                  <span style="font-size:11px;color:#64748b;">${esc(row.episodeTitle)}</span>
                </td>
                <td style="padding:12px 16px;">
                  <span style="color:#0f172a;font-weight:500;display:block;">${esc(row.type)}</span>
                  <span style="font-size:11px;color:#64748b;">${esc(row.date)}</span>
                </td>
                <td style="padding:12px 16px;">
                  <span class="status-pill ${stCls}">${esc(row.status)}</span>
                </td>
                <td style="padding:12px 16px;text-align:right;">
                  ${row.status === 'Draft' ? `
                    <button type="button" class="primary" data-action="ast-continue" data-id="${row.id}" data-patient="${row.patientId}" style="padding:5px 14px;font-size:12px;">Continue</button>
                  ` : row.status === 'Awaiting review' ? `
                    <button type="button" class="light" data-action="ast-review" data-id="${row.id}" data-patient="${row.patientId}" style="padding:5px 14px;font-size:12px;">Review</button>
                  ` : `
                    <button type="button" class="light" data-action="ast-view" data-id="${row.id}" data-patient="${row.patientId}" style="padding:5px 14px;font-size:12px;">View</button>
                  `}
                </td>
              </tr>
            `;
          }).join('')}
        </tbody>
      </table>

      <div style="display:flex;gap:12px;margin-top:16px;">
        <button type="button" class="primary" data-action="ast-open-new-form" style="padding:8px 18px;font-size:13px;">+ New Assessment</button>
        <button type="button" class="light" data-action="ast-open-patient-profile" data-patient="${esc(curPatient.id)}" style="padding:8px 18px;font-size:13px;">Open Record</button>
      </div>
    </div>
  `;

  // TAB 2: New Assessment (Form)
  const formHtml = `
    <div>
      <div style="font-size:13px;color:#475569;margin-bottom:14px;display:flex;justify-content:space-between;align-items:center;">
        <span>Complete assessment using the selected template.</span>
        <span style="color:#64748b;font-size:12px;">• Relevant fields depend on the selected template.</span>
      </div>

      <div class="patient-context-banner">
        <div class="patient-context-main">
          <strong>${esc(curPatient ? curPatient.name : 'Select Patient')}</strong>
          <span style="color:#64748b;font-size:13px;">•</span>
          <span style="font-weight:600;color:#0d9488;">${esc(curPatient.id || '—')}</span>
          <span style="color:#64748b;font-size:13px;">•</span>
          <span style="font-weight:600;color:#0284c7;">EP-001</span>
        </div>
        <div class="patient-context-meta">
          <span>MRN: <b>${esc(curPatient.mrn || '—')}</b></span>
          <span>DOB: <b>${esc(curPatient.dob || '—')}</b></span>
          <span>Sex: <b>${esc(curPatient.sex || '—')}</b></span>
        </div>
      </div>

      <div style="display:grid;grid-template-columns:repeat(4, 1fr);gap:14px;background:#f8fafc;border:1px solid #e2e8f0;border-radius:8px;padding:14px;margin-bottom:18px;">
        <div>
          <label style="font-size:11px;font-weight:600;color:#475569;text-transform:uppercase;display:block;margin-bottom:4px;">Assessment Date</label>
          <input type="date" id="form-ast-date" value="${C.today()}" style="width:100%;padding:7px 10px;border:1px solid #cbd5e1;border-radius:6px;font-size:13px;box-sizing:border-box;">
        </div>
        <div>
          <label style="font-size:11px;font-weight:600;color:#475569;text-transform:uppercase;display:block;margin-bottom:4px;">Assessment Type</label>
          <select id="form-ast-type" style="width:100%;padding:7px 10px;border:1px solid #cbd5e1;border-radius:6px;font-size:13px;">
            <option>Initial</option>
            <option>Interim / Reassessment</option>
            <option>Discharge</option>
          </select>
        </div>
        <div>
          <label style="font-size:11px;font-weight:600;color:#475569;text-transform:uppercase;display:block;margin-bottom:4px;">Clinician</label>
          <input type="text" id="form-ast-clinician" value="${esc(user.name)} (from login)" readonly style="width:100%;padding:7px 10px;border:1px solid #cbd5e1;border-radius:6px;font-size:13px;background:#f1f5f9;color:#475569;box-sizing:border-box;">
        </div>
        <div>
          <label style="font-size:11px;font-weight:600;color:#475569;text-transform:uppercase;display:block;margin-bottom:4px;">Template</label>
          <select id="form-ast-template" style="width:100%;padding:7px 10px;border:1px solid #cbd5e1;border-radius:6px;font-size:13px;">
            <option>Musculoskeletal</option>
            <option>Neurological</option>
            <option>Cardiopulmonary</option>
            <option>Geriatric Rehab</option>
          </select>
        </div>
      </div>

      <form id="clinical-assessment-entry-form">
        <input type="hidden" name="patient" value="${esc(curPatient.id || '—')}">
        <input type="hidden" name="fee" value="0">

        <div class="assessment-form-grid">
          <div class="assessment-card-box">
            <div class="assessment-card-header"><span>History</span></div>
            <div class="assessment-field-group">
              <label>Concern / onset</label>
              <textarea id="ast-f-concern" name="concern" placeholder="Presenting concern and onset...">Post-operative stiffness and knee pain following right ACL reconstruction 4 weeks ago.</textarea>
            </div>
            <div class="assessment-field-group">
              <label>Medical & surgical history</label>
              <textarea id="ast-f-history" name="history" placeholder="Enter relevant history...">Right knee arthroscopic ACL reconstruction with hamstring autograft. No prior surgical complications.</textarea>
            </div>
            <div class="assessment-field-group">
              <label>Current medicines / allergies</label>
              <textarea id="ast-f-medicines" name="medicines" placeholder="List current medicines / allergies...">Paracetamol 650mg PRN, Calcium + Vit D. No known drug allergies.</textarea>
            </div>
            <div class="assessment-field-group">
              <label>Patient priorities</label>
              <textarea id="ast-f-priorities" name="priorities" placeholder="What matters most to the patient...">Return to independent stair climbing, community walking, and office commute without knee brace.</textarea>
            </div>
          </div>

          <div class="assessment-card-box">
            <div class="assessment-card-header"><span>Safety</span></div>
            <div class="assessment-field-group">
              <label>Precautions / restrictions</label>
              <select id="ast-f-precautions" name="precautions">
                <option selected>Weight-bearing restriction (PWB 50% with crutches)</option>
                <option>None reported</option>
                <option>Fall risk precautions</option>
                <option>Spinal / Post-op movement precautions</option>
                <option>Cardiac exercise limits</option>
              </select>
            </div>
            <div class="assessment-field-group">
              <label>Relevant observations</label>
              <textarea id="ast-f-observations" name="observations" placeholder="Enter observations...">Mild effusion right suprapatellar pouch. Surgical portals well-healed, no signs of infection or warmth.</textarea>
            </div>
            <div class="assessment-field-group">
              <label>Escalation / referral needed</label>
              <select id="ast-f-escalation" name="escalation">
                <option selected>No escalation required</option>
                <option>Urgent medical / surgical review</option>
                <option>Diagnostic imaging requested</option>
                <option>Specialist orthopaedic consultation</option>
              </select>
            </div>
          </div>

          <div class="assessment-card-box">
            <div class="assessment-card-header"><span>Examination</span></div>
            <div class="assessment-field-group">
              <label>Pain scale (0–10) / site</label>
              <div class="dual-input-row">
                <input type="number" id="ast-f-pain" name="pain" min="0" max="10" value="4" placeholder="Pain 0-10">
                <input type="text" id="ast-f-painsite" name="pain_site" value="Right anterior knee (patellar)" placeholder="Pain site">
              </div>
            </div>
            <div class="assessment-field-group">
              <label>ROM (side / degrees)</label>
              <div class="dual-input-row">
                <select id="ast-f-romside" name="rom_side">
                  <option selected>Right</option>
                  <option>Left</option>
                  <option>Bilateral</option>
                </select>
                <input type="text" id="ast-f-rom" name="rom" value="Flexion 95°, Extension -5°" placeholder="ROM degrees">
              </div>
            </div>
            <div class="assessment-field-group">
              <label>Strength (method / grade)</label>
              <div class="dual-input-row">
                <select id="ast-f-strmethod" name="strength_method">
                  <option selected>Oxford MMT</option>
                  <option>Handheld Dynamometry</option>
                </select>
                <input type="text" id="ast-f-strength" name="strength" value="Grade 3+ (Quadriceps), 4 (Hamstrings)" placeholder="Grade">
              </div>
            </div>
            <div class="assessment-field-group">
              <label>Gait / balance / assistance</label>
              <textarea id="ast-f-gait" name="gait" placeholder="Enter findings...">Antalgic gait with bilateral elbow crutches; reduced right stance phase, mild pelvic drop.</textarea>
            </div>
          </div>

          <div class="assessment-card-box">
            <div class="assessment-card-header"><span>Function</span></div>
            <div class="assessment-field-group">
              <label>Daily activity limitations</label>
              <textarea id="ast-f-activity" name="activity_limitations" placeholder="Enter limitations...">Unable to squat, difficult transition from low chairs, avoids stairs without rail assistance.</textarea>
            </div>
            <div class="assessment-field-group">
              <label>Outcome tool / version</label>
              <div class="dual-input-row">
                <select id="ast-f-outtool" name="outcome_tool">
                  <option selected>LEFS (Lower Extremity Functional Scale)</option>
                  <option>VAS / NPRS</option>
                  <option>Barthel Index</option>
                  <option>Berg Balance Scale</option>
                </select>
                <input type="text" id="ast-f-outver" name="outcome_version" value="v1.0" readonly style="background:#f1f5f9;">
              </div>
            </div>
            <div class="assessment-field-group">
              <label>Score / units</label>
              <div class="dual-input-row">
                <input type="text" id="ast-f-outscore" name="outcome_score" value="34" placeholder="Score">
                <input type="text" id="ast-f-outunits" name="outcome_units" value="/ 80 points (42.5%)" placeholder="Units">
              </div>
            </div>
            <div class="assessment-field-group">
              <label>Baseline findings</label>
              <textarea id="ast-f-baseline" name="baseline" placeholder="Enter baseline findings...">Baseline knee flexion 95 deg, extension deficit 5 deg, LEFS 34/80 points. Weight bearing partial with crutches.</textarea>
            </div>
          </div>

          <div class="assessment-card-box span-2">
            <div class="assessment-card-header"><span>Summary</span></div>
            <div style="display:grid;grid-template-columns:repeat(3, 1fr);gap:14px;">
              <div class="assessment-field-group">
                <label>Clinical impression</label>
                <textarea id="ast-f-impression" name="impression" placeholder="Enter clinical impression..." style="height:90px;">Post-surgical phase 2 knee rehabilitation with expected arthrogenic inhibition and extensor lag.</textarea>
              </div>
              <div class="assessment-field-group">
                <label>Problem list</label>
                <textarea id="ast-f-problem" name="problem_list" placeholder="List key problems..." style="height:90px;">1. Extension lag (-5°)\n2. Reduced quad strength (Grade 3+)\n3. Crutch dependence</textarea>
              </div>
              <div class="assessment-field-group">
                <label>Recommendations</label>
                <textarea id="ast-f-recs" name="recommendations" placeholder="Enter recommendations..." style="height:90px;">Progress to active assisted knee extension, closed kinetic chain exercises 3x/week, cryotherapy.</textarea>
              </div>
            </div>
          </div>
        </div>

        <div style="display:flex;justify-content:flex-end;gap:12px;margin-top:10px;">
          <button type="button" class="light" data-action="ast-save-draft" style="padding:9px 20px;font-size:13px;font-weight:600;">Save Draft</button>
          <button type="button" class="primary" data-action="ast-submit-review" style="padding:9px 24px;font-size:13px;font-weight:600;">Submit for Review</button>
        </div>
      </form>
    </div>
  `;

  // TAB 3: Assessment Templates
  const templatesHtml = `
    <div>
      <div style="font-size:13px;color:#475569;margin-bottom:14px;display:flex;justify-content:space-between;align-items:center;">
        <span>Configure assessment templates used in clinical practice.</span>
        <span style="color:#64748b;font-size:12px;">• Authorised clinical lead only. Existing records retain their template version.</span>
      </div>

      <div style="display:grid;grid-template-columns:repeat(4, 1fr);gap:14px;background:#f8fafc;border:1px solid #e2e8f0;border-radius:8px;padding:14px;margin-bottom:18px;">
        <div>
          <label style="font-size:11px;font-weight:600;color:#475569;text-transform:uppercase;display:block;margin-bottom:4px;">Template</label>
          <select style="width:100%;padding:7px 10px;border:1px solid #cbd5e1;border-radius:6px;font-size:13px;">
            <option>Musculoskeletal</option>
            <option>Neurological</option>
            <option>Cardiopulmonary</option>
            <option>Geriatric Rehab</option>
          </select>
        </div>
        <div>
          <label style="font-size:11px;font-weight:600;color:#475569;text-transform:uppercase;display:block;margin-bottom:4px;">Template Name</label>
          <input type="text" value="Musculoskeletal Assessment" style="width:100%;padding:7px 10px;border:1px solid #cbd5e1;border-radius:6px;font-size:13px;box-sizing:border-box;">
        </div>
        <div>
          <label style="font-size:11px;font-weight:600;color:#475569;text-transform:uppercase;display:block;margin-bottom:4px;">Version</label>
          <input type="text" value="1.0" style="width:100%;padding:7px 10px;border:1px solid #cbd5e1;border-radius:6px;font-size:13px;box-sizing:border-box;">
        </div>
        <div>
          <label style="font-size:11px;font-weight:600;color:#475569;text-transform:uppercase;display:block;margin-bottom:4px;">Applicable Service</label>
          <select style="width:100%;padding:7px 10px;border:1px solid #cbd5e1;border-radius:6px;font-size:13px;">
            <option>Rehabilitation</option>
            <option>Outpatient PT</option>
            <option>Inpatient Neuro</option>
            <option>Sports Injury Clinic</option>
          </select>
        </div>
      </div>

      <div class="assessment-card-box" style="margin-bottom:18px;">
        <div class="assessment-card-header"><span>Template Structure</span><span class="badge teal" style="font-size:10px;">Active Version 1.0</span></div>
        <table style="width:100%;border-collapse:collapse;font-size:13px;">
          <thead>
            <tr style="border-bottom:1px solid #e2e8f0;text-align:left;color:#64748b;font-size:12px;">
              <th style="padding:10px 12px;">Section / Field Group</th>
              <th style="padding:10px 12px;">Status</th>
              <th style="padding:10px 12px;">Measurement units</th>
              <th style="padding:10px 12px;">Required fields</th>
              <th style="padding:10px 12px;">Tool version / permitted use</th>
            </tr>
          </thead>
          <tbody>
            <tr style="border-bottom:1px solid #f1f5f9;">
              <td style="padding:10px 12px;font-weight:600;color:#0f172a;">History</td>
              <td style="padding:10px 12px;"><span class="badge teal">Required</span></td>
              <td style="padding:10px 12px;color:#475569;">Text</td>
              <td style="padding:10px 12px;color:#334155;">Concern, history, medicines, priorities</td>
              <td style="padding:10px 12px;color:#64748b;">N/A</td>
            </tr>
            <tr style="border-bottom:1px solid #f1f5f9;">
              <td style="padding:10px 12px;font-weight:600;color:#0f172a;">Safety</td>
              <td style="padding:10px 12px;"><span class="badge teal">Required</span></td>
              <td style="padding:10px 12px;color:#475569;">Text / Select</td>
              <td style="padding:10px 12px;color:#334155;">Precautions, observations</td>
              <td style="padding:10px 12px;color:#64748b;">N/A</td>
            </tr>
            <tr style="border-bottom:1px solid #f1f5f9;">
              <td style="padding:10px 12px;font-weight:600;color:#0f172a;">ROM</td>
              <td style="padding:10px 12px;"><span class="badge gray">Optional</span></td>
              <td style="padding:10px 12px;color:#475569;">Degrees (°)</td>
              <td style="padding:10px 12px;color:#334155;">Side, ROM degrees</td>
              <td style="padding:10px 12px;color:#64748b;">N/A</td>
            </tr>
            <tr>
              <td style="padding:10px 12px;font-weight:600;color:#0f172a;">Outcome measure</td>
              <td style="padding:10px 12px;"><span class="badge blue">Configurable</span></td>
              <td style="padding:10px 12px;color:#475569;">As per tool</td>
              <td style="padding:10px 12px;color:#334155;">Tool, score, units</td>
              <td style="padding:10px 12px;color:#64748b;">Specify version / permitted use</td>
            </tr>
          </tbody>
        </table>
      </div>

      <div style="display:flex;gap:12px;">
        <button type="button" class="light" data-action="ast-preview-template" style="padding:8px 18px;font-size:13px;">Preview Form</button>
        <button type="button" class="primary" data-action="ast-publish-template" style="padding:8px 18px;font-size:13px;">Publish Version</button>
      </div>
    </div>
  `;

  // TAB 4: Review & Sign-off
  const reviewHtml = `
    <div>
      <div style="font-size:13px;color:#475569;margin-bottom:14px;display:flex;justify-content:space-between;align-items:center;">
        <span>Review completed assessment, add comments and sign off.</span>
      </div>

      <div class="patient-context-banner">
        <div class="patient-context-main">
          <strong>${esc(curPatient ? curPatient.name : 'Select Patient')}</strong>
          <span style="color:#64748b;font-size:13px;">•</span>
          <span style="font-weight:600;color:#0d9488;">${esc(curPatient.id || '—')}</span>
          <span style="color:#64748b;font-size:13px;">•</span>
          <span style="font-weight:600;color:#0284c7;">EP-001</span>
        </div>
        <div class="patient-context-meta">
          <span>MRN: <b>${esc(curPatient.mrn || '—')}</b></span>
          <span>DOB: <b>${esc(curPatient.dob || '—')}</b></span>
          <span>Sex: <b>${esc(curPatient.sex || '—')}</b></span>
        </div>
      </div>

      <div style="display:grid;grid-template-columns:1fr 1.5fr;gap:18px;margin-bottom:20px;">
        <div class="assessment-card-box">
          <div class="assessment-card-header"><span>Completeness Check</span><span class="badge teal" style="font-size:10px;">100% Passed</span></div>
          <div class="completeness-checklist">
            <div class="check-item"><svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.5"><polyline points="20 6 9 17 4 12"/></svg><span>Patient and episode linked</span></div>
            <div class="check-item"><svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.5"><polyline points="20 6 9 17 4 12"/></svg><span>Required findings recorded</span></div>
            <div class="check-item"><svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.5"><polyline points="20 6 9 17 4 12"/></svg><span>Precautions reviewed</span></div>
            <div class="check-item"><svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.5"><polyline points="20 6 9 17 4 12"/></svg><span>Summary completed</span></div>
          </div>
          ${!isSigned ? `
            <div style="margin-top:16px;">
              <button type="button" class="light" data-action="ast-return-correction" style="font-size:12px;padding:6px 14px;">Return for Correction</button>
            </div>
          ` : ''}
        </div>

        <div class="assessment-card-box">
          <div class="assessment-card-header"><span>Review Comments</span></div>
          <textarea id="ast-review-comments-input" placeholder="Add any review comments..." style="width:100%;height:80px;padding:8px 10px;border:1px solid #cbd5e1;border-radius:6px;font-size:13px;box-sizing:border-box;">${esc(astReviewComments || 'Assessment findings verified against post-operative protocol. Appropriate for progression to Phase 2 active strengthening.')}</textarea>
          
          <div style="margin:14px 0;">
            <label style="display:flex;align-items:center;gap:8px;font-size:13px;font-weight:600;color:#0f172a;cursor:pointer;">
              <input type="checkbox" id="ast-attest-chk" checked ${isSigned ? 'disabled' : ''}>
              <span>I have reviewed and attest to this assessment.</span>
            </label>
          </div>

          ${!isSigned ? `
            <div style="display:flex;justify-content:flex-end;">
              <button type="button" class="primary" data-action="ast-do-sign" style="padding:9px 22px;font-size:13px;font-weight:600;">Sign Assessment</button>
            </div>
          ` : ''}
        </div>
      </div>

      <div style="background:#f8fafc;border:1px solid #e2e8f0;border-radius:8px;padding:16px 20px;margin-bottom:20px;">
        <div style="display:flex;justify-content:space-between;align-items:center;flex-wrap:wrap;gap:12px;">
          <div style="display:flex;align-items:center;gap:20px;font-size:13px;">
            <div>
              <span style="color:#64748b;font-size:11px;display:block;text-transform:uppercase;font-weight:600;">Signed by</span>
              <strong style="color:#0f172a;">${esc(curAst.signed_by || user.name)}</strong>
            </div>
            <div>
              <span style="color:#64748b;font-size:11px;display:block;text-transform:uppercase;font-weight:600;">Signed at</span>
              <strong style="color:#0f172a;">${esc(curAst.signed_at || '12 Apr 2025, 15:24')}</strong>
            </div>
            <div>
              <span style="color:#64748b;font-size:11px;display:block;text-transform:uppercase;font-weight:600;">Version</span>
              <strong style="color:#0f172a;">1</strong>
            </div>
            <div>
              <span style="color:#64748b;font-size:11px;display:block;text-transform:uppercase;font-weight:600;">Status</span>
              <span class="status-pill signed">Signed</span>
            </div>
          </div>

          <div style="display:flex;gap:10px;">
            <button type="button" class="light" data-action="print-summary" style="font-size:12px;padding:7px 14px;">View / Print</button>
            <button type="button" class="light" data-action="ast-open-amendment-modal" data-id="${curAst.id}" style="font-size:12px;padding:7px 14px;">Add Amendment</button>
            <button type="button" class="primary" data-action="ast-create-care-plan" data-patient="${esc(curPatient.id)}" style="font-size:12px;padding:7px 16px;">Create Care Plan</button>
          </div>
        </div>
        <p style="margin:10px 0 0;font-size:11px;color:#64748b;">
          Signed content is preserved. Amendments retain author, reason and timestamp.
        </p>
      </div>
    </div>
  `;

  let activeTabContent = worklistHtml;
  if (assessmentTab === 'form') activeTabContent = formHtml;
  else if (assessmentTab === 'templates') activeTabContent = templatesHtml;
  else if (assessmentTab === 'review') activeTabContent = reviewHtml;

  const workflowBarHtml = `
    <div class="workflow-footer-bar">
      <div>
        <div style="font-size:12px;font-weight:700;color:#0f172a;margin-bottom:8px;text-transform:uppercase;letter-spacing:.03em;">Assessment Workflow</div>
        <div class="wf-steps-track">
          <div class="wf-step-node">
            <span class="wf-step-num ${assessmentTab === 'form' ? 'active' : ''}">1</span>
            <div>
              <span class="wf-step-desc">Draft</span>
              <span class="wf-step-sub">Complete and save assessment</span>
            </div>
          </div>
          <span class="wf-arrow">→</span>
          <div class="wf-step-node">
            <span class="wf-step-num ${assessmentTab === 'review' && !isSigned ? 'active' : ''}">2</span>
            <div>
              <span class="wf-step-desc">Awaiting Review</span>
              <span class="wf-step-sub">Clinician review and feedback</span>
            </div>
          </div>
          <span class="wf-arrow">→</span>
          <div class="wf-step-node">
            <span class="wf-step-num ${isSigned ? 'active' : ''}">3</span>
            <div>
              <span class="wf-step-desc">Signed</span>
              <span class="wf-step-sub">Assessment finalised</span>
            </div>
          </div>
          <span class="wf-arrow">→</span>
          <div class="wf-step-node">
            <span class="wf-step-num">4</span>
            <div>
              <span class="wf-step-desc">Care Plan</span>
              <span class="wf-step-sub">Create care plan from signed assessment</span>
            </div>
          </div>
        </div>
      </div>

      <div style="background:#fff;border:1px dashed #cbd5e1;border-radius:6px;padding:8px 14px;font-size:11px;color:#475569;">
        <span style="font-weight:700;color:#0f172a;display:block;">Template Publishing (Setup)</span>
        <span>Manage & publish templates → Used in New Assessment (when selected)</span>
        <div style="font-size:10px;color:#64748b;margin-top:2px;">Later reassessment compares with this baseline in Progress & Outcomes.</div>
      </div>
    </div>
  `;

  return `
    <div style="padding:10px 0;">
      <div class="assessment-view-header">
        <div class="assessment-title-wrap">
          <h2>Clinical Assessment — Forms, Records & Workflow</h2>
          <p class="assessment-subtitle">Select patient and episode → Assess → Save draft → Review → Sign → Create care plan</p>
        </div>

      </div>

      <div class="assessment-subnav">
        <button type="button" class="assessment-nav-btn ${assessmentTab === 'worklist' ? 'active' : ''}" data-action="set-ast-tab" data-value="worklist">01 Assessment Worklist</button>
        <button type="button" class="assessment-nav-btn ${assessmentTab === 'form' ? 'active' : ''}" data-action="set-ast-tab" data-value="form">02 New Assessment</button>
        <button type="button" class="assessment-nav-btn ${assessmentTab === 'templates' ? 'active' : ''}" data-action="set-ast-tab" data-value="templates">03 Assessment Templates</button>
        <button type="button" class="assessment-nav-btn ${assessmentTab === 'review' ? 'active' : ''}" data-action="set-ast-tab" data-value="review">04 Review & Sign-off</button>
      </div>

      ${activeTabContent}

      ${workflowBarHtml}
    </div>
  `;
}

function viewClinicalWorkspace() {
  if (!s?.patients?.length) return empty('No patients registered in centre.');
  return `
    <div class="toolbar">
      ${patientPicker()}
      ${btn('Print clinical summary', 'print-summary', '', '')}
      ${btn('+ Initial Assessment', 'assessment', '', 'primary')}
      ${btn('+ Care Plan', 'plan', '', 'primary')}
    </div>
    ${patientHeader()}
    <div class="grid equal">
      <div class="card">
        <h3>Assessment & Baseline</h3>
        ${(s?.assessments || []).filter(a => a.patient === selected).map(a => `
          <article>
            <small>${a.date} · Evaluator: ${staffName(a.clinician)}</small>
            <h4>Presenting history</h4><p>${esc(a.history)}</p>
            <h4>Functional baseline</h4><p>${esc(a.baseline)}</p>
            <div class="vitals-grid">
              <div class="vital-item"><span>Pain</span><strong>${a.pain ?? '—'}</strong></div>
              <div class="vital-item"><span>ROM</span><strong>${esc(a.rom || '—')}</strong></div>
              <div class="vital-item"><span>Strength</span><strong>${esc(a.strength || '—')}</strong></div>
            </div>
          </article>
        `).join('') || empty('No assessment recorded.')}
      </div>

      <div class="card">
        <h3>Active Care Plans</h3>
        ${(s?.plans || []).filter(p => p.patient === selected).map(p => `
          <article>
            <div class="section-head"><h4>${esc(p.goal)}</h4><span class="badge teal">${p.status}</span></div>
            <p><b>Target:</b> ${esc(p.target)}</p>
            <small>Review due: ${p.review}</small>
          </article>
        `).join('') || empty('No care plan recorded.')}
      </div>
    </div>

    <div class="card" style="margin-top:20px">
      <h3>Treatment Documentation</h3>
      ${(s?.notes || []).filter(n => n.patient === selected).map(n => `
        <article>
          <div class="section-head">
            <h4>${n.date} · Author: ${staffName(n.author || n.therapist)}</h4>
            <div>
              <span class="badge ${(s?.signoffs || []).some(so => so.note === n.id) ? 'teal' : 'amber'}">${(s?.signoffs || []).some(so => so.note === n.id) ? 'Signed' : 'Awaiting sign-off'}</span>
              ${n.author === user.id && !(s?.signoffs || []).some(so => so.note === n.id) ? btn('Sign off', 'sign-note', n.id, 'small primary') : ''}
              ${btn('Print note', 'print-note', n.id, 'small')}
            </div>
          </div>
          <p><b>Subjective:</b> ${esc(n.subjective)} | <b>Objective:</b> ${esc(n.objective)}</p>
          <p><b>Treatment:</b> ${esc(n.treatment)} | <b>Response:</b> ${esc(n.response)}</p>
        </article>
      `).join('') || empty('No notes recorded yet.')}
    </div>
  `;
}

// 7. Progress Screen
function viewProgress() {
  if (!s?.patients?.length) return empty('No patients registered.');
  return `
    <div class="toolbar">
      ${patientPicker()}
      ${btn('+ Record Review', 'review', '', 'primary')}
      ${btn('Print Progress', 'print-progress', '', '')}
    </div>
    ${patientHeader()}
    <div class="card">
      <h3>Progress Review History</h3>
      <table class="schedule-table">
        <thead><tr><th>Date</th><th>Evaluator</th><th>Measure</th><th>Result</th><th>Observation</th></tr></thead>
        <tbody>
          ${(s?.reviews || []).filter(r => r.patient === selected).map(r => `
            <tr>
              <td>${r.date}</td>
              <td>${staffName(r.evaluator)}</td>
              <td>${esc(r.measure)}</td>
              <td><b>${esc(r.value)}</b></td>
              <td>${esc(r.observation)}</td>
            </tr>
          `).join('')}
        </tbody>
      </table>
    </div>
  `;
}

// 8. Nursing Workspace
function viewWardInpatients() {
  const pts = s?.patients || [];
  const inpatList = pts.filter(p => getCareSettingInfo(p).isIP).map(p => {
    const adm = (s?.admissions || []).find(a => a.patient === p.id && a.status === 'Active');
    return {
      id: p.id,
      name: p.name,
      bed: adm ? adm.bed : 'Awaiting Bed',
      admitted: adm ? adm.start : (p.created || C.today()),
      hasBed: !!adm
    };
  });

  return `
    <div class="dash-banner">
      <div class="dash-title-wrap">
        <h1>Nursing & Ward Care</h1>
        <p>Inpatient vitals, clinical observations, shift tasks and handover register.</p>
      </div>
      <div>
        ${btn('+ Record Vitals', 'nursing-obs', '', 'primary')}
        ${btn('+ Shift Handover', 'shift-handover-create', '', 'light')}
      </div>
    </div>
    <div class="card">
      <h3>Current Ward Inpatients</h3>
      <table class="schedule-table">
        <thead><tr><th>Bed</th><th>Patient</th><th>Admitted</th><th>Action</th></tr></thead>
        <tbody>
          ${inpatList.map(item => `
            <tr>
              <td><b>${item.hasBed ? `<span class="badge-setting inpatient">${esc(item.bed)}</span>` : `<span class="badge amber">Awaiting Bed</span>`}</b></td>
              <td><b>${esc(item.name)}</b></td>
              <td>${esc(item.admitted)}</td>
              <td>
                <div style="display:flex;gap:6px;">
                  ${!item.hasBed ? btn('Allocate Bed', 'admit', item.id, 'small light') : ''}
                  ${btn('+ Record vitals', 'nursing-obs', item.id, 'small primary')}
                </div>
              </td>
            </tr>
          `).join('')}
        </tbody>
      </table>
      ${!inpatList.length ? empty('No active inpatients registered.') : ''}
    </div>
  `;
}

// 9. Billing Screen
function viewBills() {
  if (!s?.patients?.length) return empty('No patients registered.');
  const charges = (s?.charges || []).filter(c => c.patient === selected);
  const payments = (s?.payments || []).filter(p => p.patient === selected);
  return `
    <div class="toolbar">
      ${patientPicker()}
      ${btn('+ Receive Payment', 'payment', '', 'primary')}
      ${btn('Print Statement', 'print-statement', '', '')}
    </div>
    ${patientHeader()}
    <div class="stat-grid-5" style="grid-template-columns: repeat(3, 1fr); margin-bottom: 20px;">
      <div class="stat-card-modern"><div class="stat-icon-circle blue">₹</div><div class="stat-content"><span>Charges</span><strong>${money(sum(charges))}</strong></div></div>
      <div class="stat-card-modern"><div class="stat-icon-circle green">₹</div><div class="stat-content"><span>Receipts</span><strong>${money(sum(payments))}</strong></div></div>
      <div class="stat-card-modern"><div class="stat-icon-circle purple">₹</div><div class="stat-content"><span>Balance</span><strong>${money(C.balance(s, selected))}</strong></div></div>
    </div>
  `;
}

// 10. Reports Screen
function viewReports() {
  const pay = s?.payments || [];
  return `
    <div class="dash-banner">
      <div class="dash-title-wrap">
        <h1>Reports & Administration</h1>
        <p>Collections register, physical cash drawer reconciliation and day close.</p>
      </div>
      <div>
        ${btn('+ Reconcile Day Close', 'close-day', '', 'primary')}
      </div>
    </div>
    <div class="card">
      <h3>Collections Register</h3>
      <table class="schedule-table">
        <thead><tr><th>Date</th><th>Patient</th><th>Method</th><th>Reference</th><th>Amount</th><th>Receipt</th></tr></thead>
        <tbody>
          ${pay.map(p => `
            <tr>
              <td>${p.date}</td>
              <td><b>${name(p.patient)}</b></td>
              <td>${esc(p.method)}</td>
              <td>${esc(p.reference || '—')}</td>
              <td><b>${money(p.amount)}</b></td>
              <td>${btn('Print', 'print-receipt', p.id, 'small')}</td>
            </tr>
          `).join('')}
        </tbody>
      </table>
    </div>
  `;
}

// 11. Settings Screen
function viewSettings() {
  return `
    <div class="dash-banner">
      <div class="dash-title-wrap">
        <h1>Centre Settings</h1>
        <p>Centre identity, bed tariff confirmation and equipment management.</p>
      </div>
      <div>
        ${btn('Edit Centre Details', 'settings', '', 'primary')}
      </div>
    </div>
    <div class="card">
      <p><b>${esc(s?.settings?.name || '')}</b><br>${esc(s?.settings?.address || '')}<br>Phone: ${esc(s?.settings?.phone || '')}</p>
      <span class="badge ${s?.settings?.bedPolicyConfirmed ? 'teal' : 'amber'}">Bed Tariff: ${s?.settings?.bedPolicyConfirmed ? 'Confirmed' : 'Pending Confirmation'}</span>
    </div>
  `;
}

function empty(text) {
  return `<div class="empty">${text}</div>`;
}

function patientPicker() {
  const pts = s?.patients || [];
  return `<select id="patient-picker" aria-label="Select patient">${pts.map(p => `<option value="${p.id}" ${p.id === selected ? 'selected' : ''}>${esc(p.name)} · ${p.id}</option>`).join('')}</select>`;
}

function patientHeader() {
  const p = patient(selected);
  if (!p) return '';
  const info = getCareSettingInfo(p);
  return `<div class="patient-banner">
    <div class="avatar">${esc((p.name || '').split(' ').map(x => x[0]).slice(0, 2).join(''))}</div>
    <div>
      <h2 style="margin:0 0 4px;font-size:20px;">${esc(p.name)}</h2>
      <p style="margin:0;color:#64748b;font-size:12px;">${p.id} • ${p.age} yrs · ${esc(p.sex)} • ${esc(p.phone)}</p>
    </div>
    <div class="push">
      <span class="badge-setting ${info.setCls}">${esc(info.setting)}</span>
      <p style="margin:4px 0 0;font-size:12px;color:#64748b;">${esc(p.concern || '')}</p>
    </div>
  </div>`;
}

function input(label, key, type = 'text', value = '', required = true) {
  return `<label>${label}<input name="${key}" type="${type}" value="${esc(value)}" ${required ? 'required' : ''} ${type === 'number' ? 'min="0" step="any"' : ''}></label>`;
}
function area(label, key, value = '', required = true) {
  return `<label class="wide">${label}<textarea name="${key}" ${required ? 'required' : ''}>${esc(value)}</textarea></label>`;
}
function select(label, key, opts, value = '') {
  return `<label>${label}<select name="${key}" required>${opts.map(o => {
    const [v, l] = Array.isArray(o) ? o : [o, o];
    return `<option value="${esc(v)}" ${v === value ? 'selected' : ''}>${esc(l)}</option>`;
  }).join('')}</select></label>`;
}
function pfield() {
  return select('Patient', 'patient', (s?.patients || []).map(p => [p.id, p.name + ' · ' + p.id]), selected);
}

function modal(title, body, form = '', extra = {}) {
  $('#dialog').innerHTML = `
    <div class="modal-head">
      <div>
        <span class="eyebrow" style="color:var(--teal);font-size:10px;font-weight:700">HOSPAI WORKSPACE</span>
        <h2 style="margin:4px 0 0">${title}</h2>
      </div>
      ${btn('×', 'dismiss', '', 'icon')}
    </div>
    ${form ? `
      <form id="form" data-form="${form}">
        <div class="form-grid">${body}</div>
        <p id="error" role="alert"></p>
        <div class="modal-foot">
          ${btn('Cancel', 'dismiss')}
          <button type="submit" class="primary">Save record</button>
        </div>
      </form>` : body}
  `;
  $('#dialog').dataset.extra = JSON.stringify(extra);
  $('#dialog').showModal();
}

async function transact(action, data, key) {
  await api('/actions/' + action, {
    method: 'POST',
    headers: { 'Idempotency-Key': key || requestKey() },
    body: JSON.stringify(data)
  });
  await refresh();
}

function toast(t) {
  $('#toast').textContent = t;
  $('#toast').classList.add('show');
  setTimeout(() => $('#toast').classList.remove('show'), 3500);
}

function printDoc(title, body) {
  $('#print').innerHTML = `
    <div class="print-header">
      <strong>${esc(s?.settings?.name || '')}</strong>
      <p>Physiotherapy & Rehabilitation</p>
    </div>
    <h1>${title}</h1>${body}
  `;
  window.print();
}

// Global click listeners
document.addEventListener('click', async e => {
  const b = e.target.closest('[data-action]');
  if (!b) return;
  if (b.closest('form') && b.type !== 'submit') e.preventDefault();
  const a = b.dataset.action, v = b.dataset.value;

  try {
    if (a === 'logout') {
      await api('/auth/logout', { method: 'POST' });
      user = null;
      s = null;
      csrf = '';
      loginScreen();
    }
    else if (a === 'refresh') {
      await refresh();
      toast('Workspace data refreshed');
    }
    else if (a === 'dismiss') {
      $('#dialog').close();
      $('#dialog').innerHTML = '';
      if (page === 'New Registration') {
        page = 'Patient Directory';
        await refresh();
        render();
      }
    }
    else if (a === 'confirm-close-reg') {
      $('#dialog').close();
      $('#dialog').innerHTML = '';
      selected = v || selected;
      page = 'Patient Directory';
      await refresh();
      render();
      toast('Patient registered and record reflected in directory.');
    }
    else if (a === 'nav') {
      page = v;
      render();
      window.scrollTo(0, 0);
    }
    else if (a === 'toggle-nav-group') {
      openNavGroups[v] = !openNavGroups[v];
      render();
    }
    else if (a === 'dir-clear-filters') {
      dirSearch = '';
      dirCareSettingFilter = 'All';
      dirStatusFilter = 'All';
      const searchInput = document.getElementById('dir-search-input');
      if (searchInput) searchInput.value = '';
      const setSel = document.getElementById('dir-setting-select');
      if (setSel) setSel.value = 'All';
      const statSel = document.getElementById('dir-status-select');
      if (statSel) statSel.value = 'All';
      updateDirectoryTable();
    }
    else if (a === 'patient-open') {
      selected = v;
      page = 'Profile & Contacts';
      profileTab = 'Overview';
      render();
      window.scrollTo(0, 0);
    }
    else if (a === 'set-profile-tab') {
      profileTab = v;
      render();
    }
    else if (a === 'open-profile-overview' || a === 'sub-profile') {
      page = 'Profile & Contacts';
      profileTab = 'Overview';
      render();
      window.scrollTo(0, 0);
    }
    else if (a === 'open-profile-caregivers' || a === 'sub-guardian') {
      page = 'Profile & Contacts';
      profileTab = 'Caregivers';
      render();
      window.scrollTo(0, 0);
    }
    

    else if (a === 'set-ast-tab') {
      assessmentTab = v;
      render();
    }
    else if (a === 'ast-continue') {
      astSelectedId = b.dataset.id;
      astSelectedPatient = b.dataset.patient;
      assessmentTab = 'form';
      render();
      window.scrollTo(0, 0);
    }
    else if (a === 'ast-review') {
      astSelectedId = b.dataset.id;
      astSelectedPatient = b.dataset.patient;
      assessmentTab = 'review';
      astIsSigned = false;
      render();
      window.scrollTo(0, 0);
    }
    else if (a === 'ast-view') {
      astSelectedId = b.dataset.id;
      astSelectedPatient = b.dataset.patient;
      assessmentTab = 'review';
      astIsSigned = true;
      render();
      window.scrollTo(0, 0);
    }
    else if (a === 'ast-open-new-form') {
      astSelectedId = null;
      assessmentTab = 'form';
      render();
      window.scrollTo(0, 0);
    }
        else if (a === 'ast-open-patient-profile') {
      selected = b.dataset.patient || 'REH-0001';
      page = 'Profile & Contacts';
      profileTab = 'Overview';
      render();
      window.scrollTo(0, 0);
    }
    else if (a === 'ast-save-draft') {
      const pId = astSelectedPatient || selected || 'REH-0001';
      const concern = $('#ast-f-concern')?.value || 'Post-operative rehabilitation & functional re-education';
      const history = $('#ast-f-history')?.value || 'Clinical history recorded';
      const baseline = $('#ast-f-baseline')?.value || 'Baseline findings recorded';
      const pain = Number($('#ast-f-pain')?.value) || 4;
      const rom = $('#ast-f-rom')?.value || '';
      const strength = $('#ast-f-strength')?.value || '';
      const gait = $('#ast-f-gait')?.value || '';
      const precautions = $('#ast-f-precautions')?.value || '';
      const template = $('#form-ast-template')?.value || 'Musculoskeletal';

      await transact('assessment', {
        patient: pId,
        history,
        baseline,
        pain,
        rom,
        strength,
        gait,
        precautions,
        concern,
        template,
        status: 'Draft',
        fee: 0
      }, requestKey());
      toast('Assessment draft saved successfully.');
      assessmentTab = 'worklist';
      render();
    }
    else if (a === 'ast-submit-review') {
      const pId = astSelectedPatient || selected || 'REH-0001';
      const concern = $('#ast-f-concern')?.value || 'Post-operative rehabilitation & functional re-education';
      const history = $('#ast-f-history')?.value || 'Clinical history recorded';
      const baseline = $('#ast-f-baseline')?.value || 'Baseline findings recorded';
      const pain = Number($('#ast-f-pain')?.value) || 4;
      const rom = $('#ast-f-rom')?.value || '';
      const strength = $('#ast-f-strength')?.value || '';
      const gait = $('#ast-f-gait')?.value || '';
      const precautions = $('#ast-f-precautions')?.value || '';
      const template = $('#form-ast-template')?.value || 'Musculoskeletal';

      await transact('assessment', {
        patient: pId,
        history,
        baseline,
        pain,
        rom,
        strength,
        gait,
        precautions,
        concern,
        template,
        status: 'Awaiting review',
        fee: 0
      }, requestKey());
      toast('Assessment submitted for clinical review.');
      assessmentTab = 'review';
      astIsSigned = false;
      render();
    }
    else if (a === 'ast-return-correction') {
      toast('Assessment returned to Draft for clinician correction.');
      assessmentTab = 'worklist';
      render();
    }
    else if (a === 'ast-do-sign') {
      const pId = astSelectedPatient || selected || 'REH-0001';
      const comments = $('#ast-review-comments-input')?.value || 'Attested and signed.';
      astReviewComments = comments;
      await transact('assessment', {
        patient: pId,
        history: 'Clinical assessment attested and finalized by clinician.',
        baseline: 'Baseline measurements attested and locked.',
        status: 'Signed',
        review_comments: comments,
        attest: true,
        fee: 0
      }, requestKey());
      astIsSigned = true;
      toast('Assessment attested and signed off successfully!');
      render();
    }
    else if (a === 'ast-preview-template') {
      modal('Template Preview — Musculoskeletal Assessment v1.0', `
        <div style="font-size:13px;line-height:1.6;color:#334155;">
          <p><b>Service:</b> Rehabilitation / Physiotherapy</p>
          <p><b>Required Sections:</b> History (onset, medicines, priorities), Safety (precautions, escalation), Examination (pain scale, ROM, strength, gait), Function (activity limits, LEFS score), Summary (impression, problems, recommendations).</p>
          <div style="background:#f0fdf4;border:1px solid #bbf7d0;border-radius:6px;padding:12px;margin-top:12px;color:#166534;">
            ✓ Standardised for outpatient orthopaedic and post-operative joint rehabilitation episodes.
          </div>
        </div>
      `, 'dismiss-only');
    }
    else if (a === 'ast-publish-template') {
      toast('Assessment Template v1.0 published and active in clinical workspace.');
    }
    else if (a === 'ast-open-amendment-modal') {
      modal('Add Assessment Amendment', `
        <input type="hidden" name="patient" value="${esc(astSelectedPatient || selected || 'REH-0001')}">
        <input type="hidden" name="assessment_id" value="${esc(astSelectedId || '')}">
        <p style="font-size:12px;color:#64748b;margin-bottom:12px;">Signed clinical content is immutable. Amendments are appended with author attestation and timestamp.</p>
        ${area('Clinical Amendment / Addendum', 'amendment', '', true)}
      `, 'assessmentAmendment');
    }
    else if (a === 'ast-create-care-plan') {
      selected = b.dataset.patient || astSelectedPatient || selected || 'REH-0001';
      page = 'Care Planning';
      render();
      window.scrollTo(0, 0);
      modal('Goal-Based Care Plan', `
        ${pfield()}
        ${area('Rehabilitation Goal', 'goal', 'Active flexion 110 deg and normal gait')}
        ${area('Target Milestones', 'target', '110 deg flexion, independent single-point cane')}
        ${input('Session Frequency', 'frequency', 'text', '3 sessions / week')}
        ${input('Formal Review Date', 'review', 'date', C.today())}
        ${area('Prescribed Home Programme', 'home', 'Ankle pumps, isometric quadriceps sets, straight leg raises 3x daily')}
      `, 'plan');
    }

    else if (a === 'open-profile-referrals' || a === 'sub-referral') {
      page = 'Profile & Contacts';
      profileTab = 'Referrals';
      render();
      window.scrollTo(0, 0);
    }
    else if (a === 'open-profile-consent' || a === 'sub-consent') {
      page = 'Profile & Contacts';
      profileTab = 'Consent';
      render();
      window.scrollTo(0, 0);
    }
    else if (a === 'open-profile-docs' || a === 'sub-docs') {
      page = 'Profile & Contacts';
      profileTab = 'Documents';
      render();
      window.scrollTo(0, 0);
    }
    else if (a === 'open-profile-episodes' || a === 'sub-episodes') {
      page = 'Profile & Contacts';
      profileTab = 'Care Episodes';
      render();
      window.scrollTo(0, 0);
    }
    else if (a === 'open-profile-timeline' || a === 'sub-timeline') {
      page = 'Profile & Contacts';
      profileTab = 'Timeline';
      render();
      window.scrollTo(0, 0);
    }
    else if (a === 'filter-timeline') {
      timelineFilter = v;
      render();
    }
    else if (a === 'preview-doc') {
      toast(`Document viewer: ${v} (Verified Secure PDF)`);
    }
    else if (a === 'open-edit-caregivers') {
      const p = patient(v || selected) || (s?.patients && s.patients[0]) || { id: v || selected, name: 'Patient' };
      let gName = p.guardian_name || '';
      let rel = p.relationship || '';
      let cPhone = p.caregiver_phone || '';
      if (!gName && p.guardian) {
        gName = p.guardian.split('(')[0].trim();
        if (p.guardian.includes('(') && p.guardian.includes(')')) rel = p.guardian.substring(p.guardian.indexOf('(') + 1, p.guardian.indexOf(')'));
        if (p.guardian.includes('·')) cPhone = p.guardian.split('·')[1].trim();
      }
      modal(`Caregivers & Emergency Contacts · ${esc(p.name)}`, `
        <input type="hidden" name="patient" value="${esc(p.id)}">
        <input type="hidden" name="name" value="${esc(p.name)}">
        <input type="hidden" name="phone" value="${esc(p.phone || '')}">
        <input type="hidden" name="age" value="${p.age || 36}">
        <input type="hidden" name="sex" value="${esc(p.sex || 'Female')}">
        <div style="margin-bottom:12px;"><h4 style="margin:0;color:#0f766e;">Primary Emergency Contact</h4></div>
        <div style="display:grid;grid-template-columns:repeat(3, 1fr);gap:12px;">
          ${input('Caregiver Full Name', 'guardian_name', 'text', gName || '', true)}
          ${select('Relationship', 'relationship', ['Spouse', 'Parent', 'Child', 'Sibling', 'Legal Guardian', 'Other'], rel || 'Spouse')}
          ${input('Primary Mobile (+91)', 'caregiver_phone', 'tel', cPhone || '', true)}
        </div>
        <hr style="border:0;border-top:1px solid var(--line);margin:16px 0;">
        <div style="margin-bottom:12px;"><h4 style="margin:0;color:#64748b;">Secondary Emergency Contact (Optional)</h4></div>
        <div style="display:grid;grid-template-columns:repeat(3, 1fr);gap:12px;">
          ${input('Secondary Contact Name', 'secondary_name', 'text', p.secondary_name || '', false)}
          ${select('Secondary Relationship', 'secondary_rel', ['Sibling', 'Child', 'Parent', 'Spouse', 'Friend / Colleague', 'Other'], p.secondary_rel || 'Sibling')}
          ${input('Secondary Phone', 'secondary_phone', 'tel', p.secondary_phone || '', false)}
        </div>
        <label class="wide check" style="margin-top:14px;cursor:pointer;">
          <input type="checkbox" name="reminders_opt_in" ${p.reminders_opt_in !== false ? 'checked' : ''}> Opt in for appointment reminders & emergency therapy alerts.
        </label>
      `, 'patientUpdate');
    }
    else if (a === 'open-edit-referral') {
      const p = patient(v || selected) || (s?.patients && s.patients[0]) || { id: v || selected, name: 'Patient' };
      modal(`Referral Information · ${esc(p.name)}`, `
        <input type="hidden" name="patient" value="${esc(p.id)}">
        <input type="hidden" name="name" value="${esc(p.name)}">
        <input type="hidden" name="phone" value="${esc(p.phone || '')}">
        <input type="hidden" name="age" value="${p.age || 36}">
        <input type="hidden" name="sex" value="${esc(p.sex || 'Female')}">
        <div style="display:grid;grid-template-columns:repeat(2, 1fr);gap:12px;">
          ${select('Referral Channel / Source', 'referral_source', ['Doctor referral', 'Self / Walk-in', 'Orthopaedic Surgeon', 'Neurologist', 'Hospital Discharge', 'Physiotherapist', 'Other'], p.referral_source || 'Doctor referral')}
          ${input('Referring Physician / Specialist', 'referring_doctor', 'text', p.referring_doctor || '', true)}
        </div>
        <div style="display:grid;grid-template-columns:repeat(2, 1fr);gap:12px;">
          ${input('Referring Centre / Hospital Name', 'referral_center', 'text', p.referral_center || '', false)}
          ${input('Referral Date', 'referral_date', 'date', p.referral_date || p.created || C.today(), false)}
        </div>
        ${area('Clinical Indication / Diagnosis', 'concern', p.concern || 'Post-surgical rehabilitation & functional re-education', true)}
      `, 'patientUpdate');
    }
    else if (a === 'open-record-consent') {
      const p = patient(v || selected) || (s?.patients && s.patients[0]) || { id: v || selected, name: 'Patient' };
      modal(`Record Consent Attestation · ${esc(p.name)}`, `
        <input type="hidden" name="patient" value="${esc(p.id)}">
        <input type="hidden" name="name" value="${esc(p.name)}">
        <input type="hidden" name="phone" value="${esc(p.phone || '')}">
        <input type="hidden" name="age" value="${p.age || 36}">
        <input type="hidden" name="sex" value="${esc(p.sex || 'Female')}">
        <div style="display:grid;grid-template-columns:repeat(2, 1fr);gap:12px;">
          ${select('Consent Category', 'new_consent_type', [
            'General Physical Therapy & Rehabilitation Consent',
            'Inpatient Ward Stay & Nursing Care Consent',
            'High-Intensity Conditioning & Hydrotherapy Consent',
            'Clinical Information Release & Data Sharing Consent'
          ])}
          ${select('Consenting Person', 'new_consent_person', ['Patient Self', 'Caregiver / Spouse', 'Legal Guardian / Power of Attorney'])}
        </div>
        <div style="display:grid;grid-template-columns:repeat(2, 1fr);gap:12px;">
          ${input('Attesting Staff Member', 'new_consent_staff', 'text', user.name, true)}
          ${input('Consent Date', 'new_consent_date', 'date', C.today(), true)}
        </div>
        ${area('Consent Scope & Legal Statement', 'new_consent_notes', 'Patient or legal guardian confirms informed consent for physical examination, goal-based therapy treatment, and rehabilitation clinical procedures.')}
        <label class="wide check" style="margin-top:14px;cursor:pointer;">
          <input type="checkbox" name="consent_verified" checked required> Staff confirms signed consent was witnessed and verified.
        </label>
      `, 'patientUpdate');
    }
    else if (a === 'open-upload-doc') {
      const p = patient(v || selected) || (s?.patients && s.patients[0]) || { id: v || selected, name: 'Patient' };
      modal(`Upload Clinical Document · ${esc(p.name)}`, `
        <input type="hidden" name="patient" value="${esc(p.id)}">
        <input type="hidden" name="name" value="${esc(p.name)}">
        <input type="hidden" name="phone" value="${esc(p.phone || '')}">
        <input type="hidden" name="age" value="${p.age || 36}">
        <input type="hidden" name="sex" value="${esc(p.sex || 'Female')}">
        <div style="display:grid;grid-template-columns:repeat(2, 1fr);gap:12px;">
          ${input('Document Title', 'new_doc_title', 'text', '', true)}
          ${select('Document Category', 'new_doc_category', [
            'Referral Slip',
            'MRI / Radiology Scan',
            'X-Ray Report',
            'Hospital Discharge Summary',
            'Signed Consent Attestation',
            'Other Medical Document'
          ])}
        </div>
        <div class="input-field-group" style="margin:14px 0;">
          <label>Select File (PDF, JPG, PNG) <span class="req">*</span></label>
          <input type="file" id="modal-doc-file" accept=".pdf,.jpg,.jpeg,.png" style="padding:8px;border:1px solid #cbd5e1;border-radius:6px;width:100%;font-size:13px;" required>
        </div>
        ${area('Clinical Notes / Document Description', 'new_doc_notes', '', false)}
      `, 'patientUpdate');
    }
    else if (a === 'open-edit-patient') {
      const p = patient(v || selected) || (s?.patients && s.patients[0]) || {
        id: v || selected, name: 'Patient', age: '', sex: '', phone: '',
        dob: '', alternate_phone: '', email: '',
        address: '', city: '', pincode: '',
        guardian_name: '', relationship: '', caregiver_phone: '',
        referral_source: '', referring_doctor: '',
        concern: '', care_setting: 'Outpatient'
      };
      let gName = p.guardian_name || '';
      let rel = p.relationship || '';
      let cPhone = p.caregiver_phone || '';
      if (!gName && p.guardian) {
        gName = p.guardian.split('(')[0].trim();
        if (p.guardian.includes('(') && p.guardian.includes(')')) rel = p.guardian.substring(p.guardian.indexOf('(') + 1, p.guardian.indexOf(')'));
        if (p.guardian.includes('·')) cPhone = p.guardian.split('·')[1].trim();
      }
      modal(`Edit Patient Details · ${esc(p.name)}`, `
        <input type="hidden" name="patient" value="${esc(p.id)}">
        <div style="display:grid;grid-template-columns:repeat(3, 1fr);gap:12px;">
          ${input('Full Name', 'name', 'text', p.name, true)}
          ${input('Date of Birth', 'dob', 'date', p.dob || '1990-08-14', false)}
          ${input('Age', 'age', 'number', p.age || 36, true)}
        </div>
        <div style="display:grid;grid-template-columns:repeat(3, 1fr);gap:12px;">
          ${select('Sex', 'sex', ['Female', 'Male', 'Other', 'Prefer not to say'], p.sex || 'Female')}
          ${input('Primary Mobile (10 digits)', 'phone', 'tel', (p.phone || '').replace(/^(\+91|\s)+/, ''), true)}
          ${input('Alternate Mobile', 'alternate_phone', 'tel', p.alternate_phone || '9876501011', false)}
        </div>
        <div style="display:grid;grid-template-columns:repeat(3, 1fr);gap:12px;">
          ${input('Email Address', 'email', 'email', p.email || '', false)}
          ${input('City', 'city', 'text', p.city || '', false)}
          ${input('PIN Code', 'pincode', 'text', p.pincode || '', false)}
        </div>
        ${input('Residential Address', 'address', 'text', p.address || '', false)}
        <hr style="border:0;border-top:1px solid var(--line);margin:14px 0;">
        <div style="display:grid;grid-template-columns:repeat(3, 1fr);gap:12px;">
          ${input('Caregiver / Guardian Name', 'guardian_name', 'text', gName || '', false)}
          ${select('Relationship', 'relationship', ['Spouse', 'Parent', 'Child', 'Sibling', 'Guardian', 'Other'], rel || 'Spouse')}
          ${input('Caregiver Phone', 'caregiver_phone', 'tel', cPhone || '', false)}
        </div>
        <div style="display:grid;grid-template-columns:repeat(3, 1fr);gap:12px;">
          ${select('Referral Source', 'referral_source', ['Self / Walk-in', 'Doctor referral', 'Orthopaedic Surgeon', 'Neurologist', 'Hospital Discharge', 'Other'], p.referral_source || 'Doctor referral')}
          ${input('Referring Doctor / Centre', 'referring_doctor', 'text', p.referring_doctor || '', false)}
          ${select('Care Setting', 'care_setting', ['Outpatient', 'Inpatient', 'Day Care'], p.care_setting || 'Outpatient')}
        </div>
        ${area('Presenting Concern / Referral Indication', 'concern', p.concern || '')}
      `, 'patientUpdate');
    }
    else if (a === 'set-reg-setting') {
      regCareSetting = v;
      document.querySelectorAll('.setting-seg-btn').forEach(btn => {
        btn.classList.toggle('active', btn.dataset.value === v);
      });
      const summarySetting = document.getElementById('summary-setting-val');
      if (summarySetting) summarySetting.textContent = v;
    }
    else if (a === 'trigger-file-upload') {
      const fi = document.getElementById('reg-file-input');
      if (fi) fi.click();
    }
    else if (a === 'run-dup-search') {
      const q = (document.getElementById('dup-search-input')?.value || '').trim().toLowerCase();
      let resHtml = '';
      if (!q) {
        resHtml = '<span style="color:#64748b;">Please enter a name, phone, or ID to check.</span>';
      } else {
        const matches = (s?.patients || []).filter(p => (p.name + p.id + p.phone).toLowerCase().includes(q));
        if (matches.length > 0) {
          resHtml = `<span style="color:#b91c1c;font-weight:600;">⚠ Potential duplicate found:</span> ` +
            matches.map(m => `<b>${esc(m.name)}</b> (${esc(m.id)}, ${esc(m.phone)})`).join(', ');
        } else {
          resHtml = `<span style="color:#15803d;font-weight:600;">✓ No existing patient found matching "${esc(q)}". Safe to register.</span>`;
        }
      }
      dupCheckResults = resHtml;
      const c = document.getElementById('dup-results-container');
      if (c) {
        c.innerHTML = resHtml;
        c.style.display = 'block';
      } else {
        render();
      }
    }
    else if (a === 'submit-new-patient') {
      const form = document.getElementById('new-reg-form');
      if (!form.reportValidity()) return;

      const fd = new FormData(form);
      const name = (fd.get('name') || '').trim();
      const age = parseInt(fd.get('age'), 10);
      const sex = fd.get('sex');
      const phone = (fd.get('phone') || '').trim();
      const concern = (fd.get('concern') || '').trim();

      const guardianName = (fd.get('guardian_name') || '').trim();
      const relationship = (fd.get('relationship') || '').trim();
      const caregiverPhone = (fd.get('caregiver_phone') || '').trim();
      const guardianCombined = [guardianName, relationship ? `(${relationship})` : '', caregiverPhone].filter(Boolean).join(' ');

      const payload = {
        name,
        age,
        sex,
        phone,
        concern,
        consent: true,
        guardian: guardianCombined || 'None on file',
        dob: fd.get('dob') || '',
        alternate_phone: fd.get('alternate_phone') || '',
        email: fd.get('email') || '',
        address: fd.get('address') || '',
        city: fd.get('city') || '',
        pincode: fd.get('pincode') || '',
        relationship,
        caregiver_phone: caregiverPhone,
        referral_source: fd.get('referral_source') || '',
        referring_doctor: fd.get('referring_doctor') || '',
        care_setting: regCareSetting,
        reminders_opt_in: fd.get('reminders_opt_in') === 'on'
      };

      try {
        const resp = await api('/actions/patient', {
          method: 'POST',
          headers: { 'Idempotency-Key': requestKey() },
          body: JSON.stringify(payload)
        });
        await refresh();
        toast(`Patient ${name} registered successfully! (ID: ${resp.id})`);
        selected = resp.id;

        if (v === 'save-and-book') {
          page = 'Patient Directory';
          render();
          if (user.role === 'clinical_lead') {
            modal(`Initial Physiotherapy Assessment · ${esc(name)}`, `
              <p>Patient <b>${esc(name)}</b> (${resp.id}) registered in <b>${regCareSetting}</b> setting.</p>
              <input type="hidden" name="patient" value="${resp.id}">
              ${area('History / presenting concern', 'history', concern || 'Rehabilitation initial assessment')}
              ${area('Functional baseline / findings', 'baseline', 'Baseline physical assessment')}
              ${input('Pain score (0–10)', 'pain', 'number', '4', false)}
              ${input('Range of motion', 'rom', 'text', '0-60 deg', false)}
              ${input('Strength', 'strength', 'text', 'Grade 3+', false)}
              ${input('Gait / balance', 'gait', 'text', '', false)}
              ${input('Outcome measure', 'outcome', 'text', '', false)}
              ${input('Referral diagnosis', 'diagnosis', 'text', '', false)}
              ${area('Precautions', 'precautions', '', false)}
              ${input('Assessment fee (₹)', 'fee', 'number', '800')}
            `, 'assessment');
          } else {
            modal(`Initial Assessment Scheduled · ${esc(name)}`, `
              <p>Patient <b>${esc(name)}</b> (ID: <b>${resp.id}</b>) has been registered successfully.</p>
              <div class="info-notice-bar" style="margin:14px 0;">
                ℹ <b>Assessment Handover:</b> The patient record is created in <b>${regCareSetting}</b> care setting. An initial assessment request has been queued for the <b>Clinical Lead</b> to conduct and document the physical evaluation.
              </div>
              <div class="modal-foot" style="justify-content:flex-end;gap:10px;margin-top:18px;">
                <button type="button" class="primary" data-action="confirm-close-reg" data-value="${resp.id}">Confirm & Close</button>
              </div>
            `);
          }
        } else {
          page = 'Patient Directory';
          render();
        }
      } catch (err) {
        toast('Failed to register patient: ' + err.message);
      }
    }
    else if (a === 'filter-sched') {
      scheduleFilter = v;
      render();
    }
    else if (a === 'bed-click') {
      const bed = (s?.beds || []).find(x => x.id === v) || { id: v, status: 'Ready' };
      const adm = (s?.admissions || []).find(x => x.bed === v && x.status === 'Active');
      if (adm) {
        modal('Inpatient Bed · ' + v, `
          <p>Occupied by <b>${name(adm.patient)}</b> (${adm.patient})</p>
          <p>Admitted: ${adm.start} · Daily rate: ${money(adm.rate)}</p>
          <div class="actions">
            ${btn('Discharge Inpatient', 'discharge', adm.id, 'danger')}
            ${btn('Open Clinical Record', 'patient-open', adm.patient, 'primary')}
          </div>
        `);
      } else {
        modal('Bed ' + v, `
          <p>Status: <b>${bed.status}</b></p>
          <div class="actions">
            ${btn('Allocate Bed for Admission', 'admit', v, 'primary')}
            ${bed.status === 'Cleaning' ? btn('Mark Ready', 'bed-ready', v) : ''}
          </div>
        `);
      }
    }
    else if (a === 'my-account') {
      modal('Staff Account', `
        <p><b>Name:</b> ${esc(user.name)}</p>
        <p><b>Username:</b> ${esc(user.username)}</p>
        <p><b>Role:</b> <span class="badge role-${user.role}">${esc(roleLabels[user.role] || user.role)}</span></p>
        <hr style="border:0;border-top:1px solid var(--line);margin:15px 0;">
        <div class="actions">
          ${btn('Change Password', 'open-change-pwd', '', 'primary')}
          ${btn('Sign Out', 'logout', '', '')}
        </div>
      `);
    }
    else if (a === 'open-change-pwd') {
      $('#dialog').close();
      modal('Change Password', `
        ${input('Current password', 'current_password', 'password')}
        ${input('New password (12+ characters)', 'new_password', 'password')}
        ${input('Confirm new password', 'confirm_password', 'password')}
      `, 'changePassword');
    }
    else if (a === 'register') {
      modal('Register Patient', `
        ${input('Full name', 'name')}
        ${input('Age', 'age', 'number')}
        ${select('Sex', 'sex', ['Female', 'Male', 'Other', 'Prefer not to say'])}
        ${input('Phone (10 digits)', 'phone', 'tel')}
        ${input('Emergency contact', 'guardian', 'text', '', false)}
        ${input('Presenting concern / rehab referral', 'concern')}
        <label class="wide check">
          <input type="checkbox" name="consent" required> Staff confirms patient consent was obtained.
        </label>
      `, 'patient');
    }
    else if (a === 'assessment') {
      modal('Initial Physiotherapy Assessment', `
        ${pfield()}
        ${area('History / presenting concern', 'history')}
        ${area('Functional baseline / findings', 'baseline')}
        ${input('Pain score (0–10)', 'pain', 'number', '4', false)}
        ${input('Range of motion', 'rom', 'text', '0-60 deg', false)}
        ${input('Strength', 'strength', 'text', 'Grade 3+', false)}
        ${input('Gait / balance', 'gait', 'text', '', false)}
        ${input('Outcome measure', 'outcome', 'text', '', false)}
        ${input('Referral diagnosis', 'diagnosis', 'text', '', false)}
        ${area('Precautions', 'precautions', '', false)}
        ${input('Assessment fee (₹)', 'fee', 'number', '0')}
      `, 'assessment');
    }
    else if (a === 'plan') {
      modal('Create Goal-Based Care Plan', `
        ${pfield()}
        ${input('Functional goal', 'goal')}
        ${input('Baseline', 'baseline')}
        ${input('Target', 'target')}
        ${input('Frequency', 'frequency', 'text', '3 sessions / week')}
        ${input('Review date', 'review', 'date', C.today())}
        ${area('Prescribed home exercise programme', 'home', '', false)}
      `, 'plan');
    }
    else if (a === 'admit') {
      const beds = (s?.beds || []).filter(b => b.status === 'Ready' && !(s?.admissions || []).some(x => x.bed === b.id && x.status === 'Active'));
      modal('Inpatient Admission & Bed Allocation', `
        ${pfield()}
        ${select('Available bed', 'bed', beds.map(b => [b.id, b.id + ' · ' + b.room]), v)}
        ${input('Admission date', 'start', 'date', C.today())}
        ${input('Daily bed rate (₹)', 'rate', 'number', '1200')}
      `, 'admit');
    }
    else if (a === 'book') {
      const therapists = (s?.staff || []).filter(u => u.role === 'therapist' || u.role === 'clinical_lead');
      const activePlans = (s?.plans || []).filter(p => p.patient === selected && p.status === 'Active');
      modal('Book Therapy Session', `
        ${pfield()}
        ${select('Care plan', 'plan', activePlans.map(p => [p.id, p.goal]), activePlans[0]?.id)}
        ${input('Date', 'date', 'date', scheduleDate)}
        ${input('Time', 'time', 'time', '11:00')}
        ${input('Duration (minutes)', 'duration', 'number', '45')}
        ${select('Physiotherapist', 'therapist', therapists.map(u => [u.id, u.name]))}
        ${select('Treatment room', 'room', ['Therapy 1', 'Therapy 2', 'Neuro gym', 'Bedside'])}
      `, 'book');
    }
    else if (a === 'payment') {
      modal('Receive Payment / Patient Advance', `
        ${pfield()}
        ${input('Amount (₹)', 'amount', 'number')}
        ${select('Payment method', 'method', ['Cash', 'UPI', 'Card', 'Bank transfer'])}
        ${input('Transaction reference', 'reference', 'text', '', false)}
      `, 'pay');
    }
    else if (a === 'discharge') {
      const ad = (s?.admissions || []).find(x => x.id === v);
      if (ad) {
        $('#dialog').close();
        modal('Clinical Discharge Summary', `
          ${input('Discharge date', 'end', 'date', C.today())}
          ${area('Functional status & care received at discharge', 'summary')}
          ${area('Follow-up instructions & prescribed home rehab', 'followup')}
        `, 'discharge', { patient: ad.patient, admission: v });
      }
    }
    else if (a === 'bed-ready') {
      await transact('bedReady', { bed: v });
      toast('Bed ' + v + ' released and marked Ready');
    }
    else if (a === 'open-create-user-modal' || a === 'create-user') {
      const rolesList = (s?.roles || []).map(r => [r.id, r.name]);
      modal('Create Staff Account', `
        ${input('Full name *', 'name')}
        ${input('Username (lowercase) *', 'username', 'text', '', true, 'pattern="^[a-z0-9_.-]{3,80}$"')}
        ${select('Role *', 'role', rolesList.length ? rolesList : [
          ['admin', 'Administrator'],
          ['reception', 'Reception Staff'],
          ['clinical_lead', 'Clinical Lead'],
          ['therapist', 'Physiotherapist'],
          ['nurse', 'Nursing Staff'],
          ['accounts', 'Accounts & Billing']
        ], 'therapist')}
        <label class="wide" style="font-size:12px;font-weight:600;color:#475569;">
          Initial Password (12+ characters) *
          <div class="pw-toggle-wrap" style="margin-top:4px;">
            <input type="password" id="modal-user-pw" name="password" required minlength="12" placeholder="••••••••">
            <button type="button" class="pw-toggle-btn" data-action="toggle-pw-visibility" data-target="modal-user-pw" title="Show/Hide Password">
              <svg width="15" height="15" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><path d="M1 12s4-8 11-8 11 8 11 8-4 8-11 8-11-8-11-8z"/><circle cx="12" cy="12" r="3"/></svg>
            </button>
          </div>
        </label>
        <label class="wide check" style="margin-top:8px;">
          <input type="checkbox" name="must_change_password" checked> Require password change at first login
        </label>
        ${select('Status', 'active', [['true', 'Active'], ['false', 'Inactive']], 'true')}
      `, 'user');
    }
    else if (a === 'edit-user' || a === 'user-role') {
      const u = (s?.staff || []).find(x => x.id === v);
      if (u) {
        const rolesList = (s?.roles || []).map(r => [r.id, r.name]);
        modal('Edit User · ' + esc(u.name), `
          ${input('Full name *', 'name', 'text', u.name, true)}
          <label class="wide">
            Username (read-only)
            <input value="@${esc(u.username)}" disabled style="background:#f1f5f9;color:#64748b;margin-top:4px;width:100%;">
          </label>
          ${select('Role *', 'role', rolesList.length ? rolesList : [
            ['admin', 'Administrator'],
            ['reception', 'Reception Staff'],
            ['clinical_lead', 'Clinical Lead'],
            ['therapist', 'Physiotherapist'],
            ['nurse', 'Nursing Staff'],
            ['accounts', 'Accounts & Billing']
          ], u.role)}
          ${select('Status', 'active', [['true', 'Active'], ['false', 'Inactive']], u.active !== false ? 'true' : 'false')}
        `, 'userUpdate', { user_id: u.id });
      }
    }
    else if (a === 'user-reset') {
      const u = (s?.staff || []).find(x => x.id === v);
      if (u) {
        modal('Reset Password · ' + esc(u.name), `
          <p class="wide" style="color:#64748b;font-size:13px;margin:0 0 10px;">Set temporary credentials for <code>@${esc(u.username)}</code>.</p>
          <label class="wide" style="font-size:12px;font-weight:600;color:#475569;">
            New Password (12+ characters) *
            <div class="pw-toggle-wrap" style="margin-top:4px;">
              <input type="password" id="modal-reset-pw" name="new_password" required minlength="12" placeholder="••••••••">
              <button type="button" class="pw-toggle-btn" data-action="toggle-pw-visibility" data-target="modal-reset-pw" title="Show/Hide Password">
                <svg width="15" height="15" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><path d="M1 12s4-8 11-8 11 8 11 8-4 8-11 8-11-8-11-8z"/><circle cx="12" cy="12" r="3"/></svg>
              </button>
            </div>
          </label>
          <label class="wide check" style="margin-top:10px;">
            <input type="checkbox" name="must_change_password" checked> Force password change on next login
          </label>
        `, 'userResetPassword', { user_id: u.id });
      }
    }
    else if (a === 'user-toggle') {
      const u = (s?.staff || []).find(x => x.id === v);
      if (u) {
        const newActive = u.active === false;
        try {
          await transact('userUpdate', { user_id: u.id, active: newActive });
          toast(`User @${u.username} ${newActive ? 'activated' : 'deactivated'}`);
        } catch (err) {
          toast(err.message, 'error');
        }
      }
    }
    else if (a === 'user-revoke') {
      const u = (s?.staff || []).find(x => x.id === v);
      if (u) {
        try {
          await transact('revokeSessions', { user_id: u.id });
          toast(`Active sessions revoked for @${u.username}`);
        } catch (err) {
          toast(err.message, 'error');
        }
      }
    }
    else if (a === 'set-users-roles-tab') {
      usersRolesTab = v;
      render();
    }
    else if (a === 'select-role-config') {
      selectedRoleConfigId = e.target.value || v;
      localRoleDraft = null;
      render();
    }
    else if (a === 'toggle-perm') {
      const mod = target.dataset.module;
      const permType = target.dataset.perm;
      if (!localRoleDraft) {
        const activeR = (s?.roles || []).find(r => r.id === selectedRoleConfigId) || (s?.roles || [])[0];
        localRoleDraft = JSON.parse(JSON.stringify(activeR));
      }
      if (!localRoleDraft.permissions) localRoleDraft.permissions = {};
      if (!localRoleDraft.permissions[mod]) {
        localRoleDraft.permissions[mod] = { view: false, create: false, edit: false, sign: false, export: false };
      }
      const isChecked = target.checked;
      localRoleDraft.permissions[mod][permType] = isChecked;

      // Dependency: Create, Edit, Sign, Export require View
      if (permType === 'view' && !isChecked) {
        localRoleDraft.permissions[mod].create = false;
        localRoleDraft.permissions[mod].edit = false;
        localRoleDraft.permissions[mod].sign = false;
        localRoleDraft.permissions[mod].export = false;
      } else if (permType !== 'view' && isChecked) {
        localRoleDraft.permissions[mod].view = true;
      }
      render();
    }
    else if (a === 'set-role-scope') {
      if (!localRoleDraft) {
        const activeR = (s?.roles || []).find(r => r.id === selectedRoleConfigId) || (s?.roles || [])[0];
        localRoleDraft = JSON.parse(JSON.stringify(activeR));
      }
      localRoleDraft.patient_scope = v;
      render();
    }
    else if (a === 'discard-role-changes') {
      localRoleDraft = null;
      render();
      toast('Changes discarded.');
    }
    else if (a === 'save-role-permissions') {
      const rId = v || selectedRoleConfigId;
      if (!localRoleDraft) {
        const activeR = (s?.roles || []).find(r => r.id === rId) || (s?.roles || [])[0];
        localRoleDraft = JSON.parse(JSON.stringify(activeR));
      }
      const nameInput = document.getElementById('role-cfg-name');
      const descInput = document.getElementById('role-cfg-desc');
      const nameVal = nameInput ? nameInput.value.trim() : localRoleDraft.name;
      const descVal = descInput ? descInput.value.trim() : localRoleDraft.description;

      try {
        await transact('roleUpdate', {
          role_id: rId,
          name: nameVal || localRoleDraft.name,
          description: descVal,
          patient_scope: localRoleDraft.patient_scope || 'assigned',
          permissions: localRoleDraft.permissions
        });
        localRoleDraft = null;
        toast(`Permissions updated for role ${nameVal}. Affected sessions revoked.`);
      } catch (err) {
        toast(err.message, 'error');
      }
    }
    else if (a === 'open-create-role-modal' || a === 'duplicate-role') {
      const baseR = v ? (s?.roles || []).find(r => r.id === v) : null;
      const rolesList = (s?.roles || []).map(r => [r.id, r.name]);
      modal(baseR ? `Duplicate Role · ${esc(baseR.name)}` : 'Create Role', `
        ${input('Role Identifier (lowercase slug) *', 'id', 'text', baseR ? baseR.id + '_copy' : '', true, 'pattern="^[a-z0-9_]{2,50}$"')}
        ${input('Role Name *', 'name', 'text', baseR ? baseR.name + ' (Copy)' : '', true)}
        ${input('Description', 'description', 'text', baseR ? baseR.description : '', false)}
        ${select('Patient Access Scope *', 'patient_scope', [
          ['assigned', 'Assigned patients / care team'],
          ['ward', 'Assigned ward where applicable'],
          ['all', 'All centre patients']
        ], baseR ? baseR.patient_scope : 'assigned')}
        ${select('Copy Initial Permissions From', 'base_role', rolesList, baseR ? baseR.id : 'therapist')}
      `, 'roleCreateCustom');
    }
    else if (a === 'toggle-pw-visibility') {
      const targetId = target.dataset.target || target.closest('[data-target]')?.dataset.target || v;
      const el = document.getElementById(targetId);
      if (el) {
        el.type = el.type === 'password' ? 'text' : 'password';
      }
    }
    else if (a === 'nursing-obs') {
      const ptId = v || selected;
      modal('Record Nursing Vitals & Observations', `
        ${select('Patient', 'patient', (s?.patients || []).map(p => [p.id, p.name]), ptId)}
        ${input('Blood pressure (e.g. 120/80)', 'blood_pressure', 'text', '120/80', false)}
        ${input('Pulse (bpm)', 'pulse', 'number', '72', false)}
        ${input('Body temperature (°F)', 'temperature', 'number', '98.6', false)}
        ${input('Respiratory rate (/min)', 'resp_rate', 'number', '16', false)}
        ${input('SpO2 (%)', 'spo2', 'number', '98', false)}
        ${input('Pain score (0-10)', 'pain_score', 'number', '3', false)}
        ${area('Nursing observations & clinical notes', 'notes', 'Patient alert, comfortable.')}
        ${input('Precautions', 'precautions', 'text', 'Fall risk assistance required', false)}
      `, 'nursingObservation');
    }
    else if (a === 'shift-handover-create') {
      modal('Submit Shift Handover', `
        ${select('Ward area', 'ward', ['Rehab ward A', 'Rehab ward B', 'General Ward'])}
        ${select('Shift', 'shift', ['Morning', 'Afternoon', 'Evening', 'Night'])}
        ${input('Date', 'date', 'date', C.today())}
        ${area('Clinical summary & handover notes', 'summary')}
      `, 'shiftHandoverCreate');
    }
    else if (a === 'close-day') {
      modal('Reconcile Daily Cash Drawer', `
        ${input('Date', 'date', 'date', C.today())}
        ${input('Counted cash (₹)', 'counted', 'number')}
        ${area('Variance notes', 'notes', '', false)}
      `, 'closeDay');
    }
    else if (a === 'settings') {
      modal('Centre Settings', `
        ${input('Centre name', 'name', 'text', s?.settings?.name || '')}
        ${input('Address', 'address', 'text', s?.settings?.address || '')}
        ${input('Phone', 'phone', 'text', s?.settings?.phone || '')}
        <label class="wide check">
          <input type="checkbox" name="bedPolicyConfirmed" ${s?.settings?.bedPolicyConfirmed ? 'checked' : ''}> Confirm overnight bed policy and tariff.
        </label>
      `, 'settings');
    }
  } catch (err) {
    toast(err.message);
  }
});

// Form submit listener
document.addEventListener('submit', async e => {
  if (e.target.id === 'login-form') {
    e.preventDefault();
    const button = e.target.querySelector('button');
    button.disabled = true;
    try {
      const auth = await api('/auth/login', {
        method: 'POST',
        body: JSON.stringify(Object.fromEntries(new FormData(e.target)))
      });
      user = auth.user;
      csrf = auth.csrf;
      page = getLandingPageForRole(user.role);
      await refresh();
    } catch (err) {
      const el = $('#login-error');
      if (el) el.textContent = err.message;
    } finally {
      button.disabled = false;
    }
    return;
  }

  if (e.target.id === 'first-login-form') {
    e.preventDefault();
    const data = Object.fromEntries(new FormData(e.target));
    if (data.new_password !== data.confirm_password) {
      $('#first-login-error').textContent = 'Passwords do not match.';
      return;
    }
    try {
      await transact('firstLoginPassword', { new_password: data.new_password });
      user.must_change_password = false;
      await refresh();
      toast('Password updated successfully.');
    } catch (err) {
      $('#first-login-error').textContent = err.message;
    }
    return;
  }

  if (e.target.id === 'inline-create-user-form') {
    e.preventDefault();
    const f = e.target;
    const btn = f.querySelector('button[type=submit]');
    btn.disabled = true;
    try {
      const fd = Object.fromEntries(new FormData(f));
      fd.must_change_password = !!fd.must_change_password;
      fd.active = true;
      await transact('user', fd);
      f.reset();
      toast(`User @${fd.username} created successfully.`);
    } catch (err) {
      toast(err.message, 'error');
    } finally {
      btn.disabled = false;
    }
    return;
  }

  if (e.target.id !== 'form') return;
  e.preventDefault();
  const form = e.target, button = form.querySelector('button[type=submit]');
  button.disabled = true;

  const data = Object.fromEntries(new FormData(form));
  Object.assign(data, JSON.parse($('#dialog').dataset.extra || '{}'));

  if (data.consent) data.consent = true;
  if (data.attest) data.attest = true;
  if (form.dataset.form === 'settings') data.bedPolicyConfirmed = !!data.bedPolicyConfirmed;
  if (form.dataset.form === 'user') {
    data.must_change_password = !!data.must_change_password;
    if ('active' in data) data.active = data.active === 'true' || data.active === true;
  }
  if (form.dataset.form === 'userUpdate') {
    if ('active' in data) data.active = data.active === 'true' || data.active === true;
  }
  if (form.dataset.form === 'userResetPassword') data.must_change_password = !!data.must_change_password;
  if (form.dataset.form === 'roleCreateCustom') {
    const baseR = (s?.roles || []).find(r => r.id === data.base_role);
    const perms = baseR ? JSON.parse(JSON.stringify(baseR.permissions)) : {};
    try {
      await transact('roleCreate', {
        id: data.id.toLowerCase().trim(),
        name: data.name.trim(),
        description: data.description || '',
        patient_scope: data.patient_scope || 'assigned',
        permissions: perms
      });
      selectedRoleConfigId = data.id.toLowerCase().trim();
      localRoleDraft = null;
      $('#dialog').close();
      toast(`Role ${data.name} created successfully.`);
    } catch (err) {
      toast(err.message, 'error');
    } finally {
      button.disabled = false;
    }
    return;
  }

  if (form.dataset.form === 'patientUpdate') {
    if ('age' in data && data.age !== '') data.age = parseInt(data.age, 10);
    else if ('age' in data) delete data.age;

    const gName = (data.guardian_name || '').trim();
    const rel = (data.relationship || '').trim();
    const gPhone = (data.caregiver_phone || '').trim();
    if (gName || rel || gPhone) {
      data.guardian = [gName, rel ? "(" + rel + ")" : '', gPhone].filter(Boolean).join(' ') || data.guardian || 'None on file';
    }
    delete data.guardian_name;

    const sName = (data.secondary_name || '').trim();
    const sRel = (data.secondary_rel || '').trim();
    const sPhone = (data.secondary_phone || '').trim();
    if (sName || sRel || sPhone) {
      data.secondary_guardian = [sName, sRel ? "(" + sRel + ")" : '', sPhone].filter(Boolean).join(' ');
    }
    delete data.secondary_name;
    delete data.secondary_rel;
    delete data.secondary_phone;

    if ('reminders_opt_in' in data) {
      data.reminders_opt_in = !!data.reminders_opt_in;
    }

    if (data.new_consent_type) {
      const curP = patient(data.patient);
      const consents = Array.isArray(curP?.consents) ? [...curP.consents] : [];
      consents.unshift({
        type: data.new_consent_type,
        person: data.new_consent_person || 'Patient Self',
        staff: data.new_consent_staff || user.name || 'Reception Staff',
        date: data.new_consent_date || C.today(),
        notes: data.new_consent_notes || 'Confirmed and documented.',
        status: 'Verified & Active'
      });
      data.consents = consents;
      delete data.new_consent_type;
      delete data.new_consent_person;
      delete data.new_consent_staff;
      delete data.new_consent_date;
      delete data.new_consent_notes;
      delete data.consent_verified;
    }

    if (data.new_doc_title) {
      const curP = patient(data.patient);
      const docs = Array.isArray(curP?.documents) ? [...curP.documents] : [];
      const fileInput = document.getElementById('modal-doc-file');
      const fileName = fileInput?.files?.[0]?.name || (data.new_doc_title.toLowerCase().replace(/[^a-z0-9]/g, '_') + '.pdf');
      const fileSize = fileInput?.files?.[0] ? (Math.round(fileInput.files[0].size / 1024) + ' KB') : '1.4 MB';
      docs.unshift({
        title: data.new_doc_title,
        filename: fileName,
        category: data.new_doc_category || 'Clinical Scan / MRI',
        date: C.today(),
        size: fileSize,
        author: user.name || 'Staff Clinician',
        notes: data.new_doc_notes || 'Uploaded and verified'
      });
      data.documents = docs;
      delete data.new_doc_title;
      delete data.new_doc_category;
      delete data.new_doc_notes;
    }
  }

  if (form.dataset.form === 'changePassword') {
    if (data.new_password !== data.confirm_password) {
      const el = $('#error');
      if (el) el.textContent = 'New passwords do not match.';
      button.disabled = false;
      return;
    }
    delete data.confirm_password;
  }

  for (const k of ['fee', 'amount', 'rate', 'counted']) {
    if (k in data) data[k] = Math.round(Number(data[k]) * 100);
  }
  for (const k of ['pulse', 'resp_rate', 'spo2', 'duration']) {
    if (k in data && data[k] !== '') data[k] = Number(data[k]);
    else if (k in data) delete data[k];
  }
  for (const k of ['temperature', 'pain', 'pain_score']) {
    if (k in data && data[k] !== '') data[k] = parseFloat(data[k]);
    else if (k in data) delete data[k];
  }

  form.dataset.key ||= requestKey();
  try {
    await transact(form.dataset.form, data, form.dataset.key);
    $('#dialog').close();
    toast('Saved to database');
  } catch (err) {
    const el = $('#error');
    if (el) el.textContent = err.message;
  } finally {
    button.disabled = false;
  }
});

// Dynamic form change listeners
document.addEventListener('change', e => {
  if (e.target.id === 'patient-picker') {
    selected = e.target.value;
    render();
  }
  if (e.target.id === 'schedule-date') {
    scheduleDate = e.target.value;
    render();
  }
  if (e.target.id === 'dir-setting-select') {
    dirCareSettingFilter = e.target.value;
    updateDirectoryTable();
  }
  if (e.target.id === 'dir-status-select') {
    dirStatusFilter = e.target.value;
    updateDirectoryTable();
  }
  if (e.target.id === 'reg-dob') {
    const val = e.target.value;
    if (val) {
      const birth = new Date(val);
      const now = new Date();
      let age = now.getFullYear() - birth.getFullYear();
      const m = now.getMonth() - birth.getMonth();
      if (m < 0 || (m === 0 && now.getDate() < birth.getDate())) age--;
      if (age >= 0 && age <= 125) {
        const ageEl = document.getElementById('reg-age');
        if (ageEl) ageEl.value = age;
      }
    }
  }
  if (e.target.id === 'reg-file-input') {
    if (e.target.files && e.target.files[0]) {
      regAttachedDoc = e.target.files[0].name;
      const docLabel = document.querySelector('.attach-file-box strong');
      if (docLabel) docLabel.textContent = regAttachedDoc;
    }
  }
});

document.addEventListener('input', e => {
  if (e.target.id === 'search' || e.target.id === 'search-staff') {
    search = e.target.value;
  }
  if (e.target.id === 'search-users') {
    userSearch = e.target.value;
    const tbody = document.querySelector('#app .card table tbody');
    if (tbody && usersRolesTab === 'users') {
      render();
      const inp = document.getElementById('search-users');
      if (inp) {
        inp.focus();
        inp.setSelectionRange(inp.value.length, inp.value.length);
      }
    }
  }
  if (e.target.id === 'dir-search-input') {
    dirSearch = e.target.value;
    updateDirectoryTable();
  }
  if (e.target.id === 'reg-concern') {
    regConcernLen = e.target.value.length;
    const counter = document.getElementById('reg-concern-counter');
    if (counter) counter.textContent = `${regConcernLen}/500`;
  }
});

document.addEventListener('keydown', e => {
  if (e.key === 'Enter' && e.target.id === 'dup-search-input') {
    e.preventDefault();
    const b = document.querySelector('[data-action="run-dup-search"]');
    if (b) b.click();
  }
});

boot();


// Clinical Assessment Filter change & input listeners
document.addEventListener('input', e => {
  if (e.target.id === 'ast-search-input') {
    astSearchQuery = e.target.value;
    render();
  }
});
document.addEventListener('change', e => {
    if (e.target.id === 'ast-filter-ep-sel') {
    astEpisodeFilter = e.target.value;
    render();
  } else if (e.target.id === 'ast-filter-st-sel') {
    astStatusFilter = e.target.value;
    render();
  } else if (e.target.id === 'ast-filter-cl-sel') {
    astClinicianFilter = e.target.value;
    render();
  }
});

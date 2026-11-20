'use strict';

// =============================================================================
// HRMS Module UI (Integrated natively inside HospAI Theme & Permissions)
// Submodules: Employee Management, Attendance & Leave, Shift Scheduling,
//             Payroll (INR ₹ & configurable deductions), Performance, Training
// =============================================================================

(function () {
  // Local UI Filter/Pagination State
  let empSearch = '';
  let empDeptFilter = 'All';
  let empTypeFilter = 'All';
  let empStatusFilter = 'All';
  let empTab = 'all';
  let empPageNum = 1;
  let empPageSize = 10;
  let openKebabId = null;
  let hrmsDashModalCardKey = null;
  let hrmsDashModalFilter = 'All';

  let attDate = new Date().toLocaleDateString('en-CA', { timeZone: 'Asia/Kolkata' });
  let attMonth = attDate.slice(0, 7);
  let attDeptFilter = 'All';
  let attTab = 'daily';

  let schedWeekStart = getMondayOfWeek(attDate);
  let schedMonth = attDate.slice(0, 7);
  let schedDeptFilter = 'All';
  let schedTab = 'weekly';

  let payMonth = attDate.slice(0, 7);
  let payDeptFilter = 'All';
  let payStatusFilter = 'All';
  let payTab = 'run';

  let perfCycleFilter = 'All';
  let perfDeptFilter = 'All';
  let perfTab = 'overview';

  let profileActiveTab = 'profile';
  let profileEmpId = null;

  // --- Shared State Accessors ---
  const st = () => (window.hospaiGetState ? window.hospaiGetState().s : null);
  const curUser = () => (window.hospaiGetState ? window.hospaiGetState().user : null);
  const access = () => st()?.hrmsAccess || { isManager: false, isPayroll: false, myEmployeeId: null };
  const emps = () => st()?.hrmsEmployees || [];
  const attList = () => st()?.hrmsAttendance || [];
  const leaveList = () => st()?.hrmsLeaves || [];
  const shiftList = () => st()?.hrmsShifts || [];
  const payrollList = () => st()?.hrmsPayroll || [];
  const perfList = () => st()?.hrmsPerformance || [];

  const DEPARTMENTS = ['Rehabilitation', 'Therapy Services', 'Clinical Care', 'Nursing', 'Administration', 'Accounts & Billing'];
  const SHIFT_PRESETS = {
    A: { label: 'A (9 AM - 5 PM)', start: '09:00', end: '17:00' },
    B: { label: 'B (1 PM - 9 PM)', start: '13:00', end: '21:00' },
    C: { label: 'C (9 PM - 7 AM)', start: '21:00', end: '07:00' },
    Off: { label: 'Weekly Off', start: '', end: '' },
  };

  function getMondayOfWeek(iso) {
    const d = new Date(iso + 'T00:00:00');
    const day = d.getDay();
    const diff = day === 0 ? -6 : 1 - day;
    d.setDate(d.getDate() + diff);
    return d.toISOString().slice(0, 10);
  }

  function addDaysIso(iso, n) {
    const d = new Date(iso + 'T00:00:00');
    d.setDate(d.getDate() + n);
    return d.toISOString().slice(0, 10);
  }

  function fmtDateShort(iso) {
    if (!iso) return '—';
    try {
      const d = new Date(iso + 'T00:00:00');
      return d.toLocaleDateString('en-IN', { day: '2-digit', month: 'short', year: 'numeric' });
    } catch (_) { return iso; }
  }

  function fmtDayHead(iso) {
    const d = new Date(iso + 'T00:00:00');
    return {
      wd: d.toLocaleDateString('en-US', { weekday: 'short' }),
      dm: d.toLocaleDateString('en-GB', { day: '2-digit', month: 'short' }),
    };
  }

  function fmtHours(mins) {
    const m = Number(mins || 0);
    if (!m) return '—';
    const h = Math.floor(m / 60);
    const rem = m % 60;
    return `${h}h ${rem}m`;
  }

  function fmtTime12h(hhmm) {
    if (!hhmm || !hhmm.includes(':')) return '—';
    const [hStr, mStr] = hhmm.split(':');
    let h = parseInt(hStr, 10);
    const ampm = h >= 12 ? 'PM' : 'AM';
    h = h % 12 || 12;
    return `${String(h).padStart(2, '0')}:${mStr} ${ampm}`;
  }

  function inr(paise) {
    if (paise === null || paise === undefined) return '—';
    return '₹' + Math.round(Number(paise || 0) / 100).toLocaleString('en-IN');
  }

  function inrNum(paise) {
    if (paise === null || paise === undefined) return 0;
    return Math.round(Number(paise || 0) / 100);
  }

  function toPaise(rupeesVal) {
    const n = Number(rupeesVal || 0);
    return Number.isFinite(n) && n >= 0 ? Math.round(n * 100) : 0;
  }

  function empById(id) {
    return emps().find(e => e.id === id) || null;
  }

  function initials(name) {
    return (name || 'E').split(' ').filter(Boolean).map(w => w[0]).slice(0, 2).join('').toUpperCase();
  }

  function statusClass(stStr) {
    const v = String(stStr || '').toLowerCase();
    if (v.includes('active') && !v.includes('in')) return 'active';
    if (v === 'present' || v === 'processed' || v === 'approved' || v === 'completed' || v === 'achieved') return 'active';
    if (v.includes('leave') || v === 'pending' || v === 'late' || v === 'in progress' || v === 'expiring soon' || v === 'half day') return 'leave';
    return 'inactive';
  }

  function deptsFromData() {
    const sDepts = new Set(DEPARTMENTS);
    emps().forEach(e => { if (e.department) sDepts.add(e.department); });
    return Array.from(sDepts);
  }

  function downloadCsv(filename, headers, rowsData) {
    const escCsv = v => '"' + String(v ?? '').replace(/"/g, '""') + '"';
    const lines = [headers.map(escCsv).join(',')].concat(rowsData.map(r => r.map(escCsv).join(',')));
    const blob = new Blob([lines.join('\r\n')], { type: 'text/csv;charset=utf-8;' });
    const url = URL.createObjectURL(blob);
    const a = document.createElement('a');
    a.href = url;
    a.download = filename;
    document.body.appendChild(a);
    a.click();
    document.body.removeChild(a);
    URL.revokeObjectURL(url);
  }

  function openHrmsDashboardCardForm(cardKey, initialFilter = 'All') {
    hrmsDashModalCardKey = cardKey;
    hrmsDashModalFilter = initialFilter;
    renderHrmsDashboardCardForm();
  }

  function renderHrmsDashboardCardForm() {
    const dlg = document.getElementById('dialog');
    if (!dlg) return;

    const all = emps();
    const totalCount = all.length;
    const activeCount = all.filter(e => e.status === 'Active').length;
    const leaveCount = all.filter(e => e.status === 'On Leave').length;
    const inactiveCount = all.filter(e => e.status === 'Inactive').length;
    const activeDeptsCount = new Set(all.map(e => e.department || 'General')).size;

    let formTitle = "Employee Workforce Directory Form";
    let badgeLabel = `${totalCount} Staff Members`;

    if (hrmsDashModalCardKey === 'All' || hrmsDashModalCardKey === 'total_employees') {
      formTitle = "Total Employees & Workforce Directory Form";
      badgeLabel = `${totalCount} Staff Members`;
    } else if (hrmsDashModalCardKey === 'Active' || hrmsDashModalCardKey === 'active_employees') {
      formTitle = "Active Duty Staff & Roster Readiness Form";
      badgeLabel = `${activeCount} On Duty`;
    } else if (hrmsDashModalCardKey === 'On Leave' || hrmsDashModalCardKey === 'on_leave') {
      formTitle = "Employees On Leave & Absence Register Form";
      badgeLabel = `${leaveCount} On Leave`;
    } else if (hrmsDashModalCardKey === 'Inactive' || hrmsDashModalCardKey === 'inactive') {
      formTitle = "Inactive & Suspended Staff Archive Form";
      badgeLabel = `${inactiveCount} Inactive`;
    } else if (hrmsDashModalCardKey === 'Present') {
      formTitle = "Present Staff & On-Duty Attendance Form";
      badgeLabel = "Daily Attendance";
    } else if (hrmsDashModalCardKey === 'Absent') {
      formTitle = "Absenteeism & Attendance Inspection Form";
      badgeLabel = "Daily Attendance";
    } else if (hrmsDashModalCardKey === 'Late Arrivals') {
      formTitle = "Late Arrivals & Shift Punctuality Form";
      badgeLabel = "Daily Attendance";
    }

    dlg.className = 'modal-dash-form';
    dlg.style.cssText = '';
    dlg.innerHTML = `
      <div class="modal-head" style="margin-bottom:10px;padding-bottom:10px;border-bottom:1.5px solid var(--border);">
        <div>
          <span class="eyebrow" style="color:var(--primary);font-size:10px;font-weight:700;letter-spacing:0.5px;">HOSPAI HRMS · VIEW FORM</span>
          <h2 style="margin:3px 0 0;font-size:17.5px;font-weight:700;color:var(--text-primary);display:flex;align-items:center;gap:8px;flex-wrap:wrap;">
            <span>${esc(formTitle)}</span>
            <span class="badge" style="background:#ccfbf1;color:#0f766e;font-size:11.5px;padding:2px 8px;border-radius:6px;font-weight:700;">${esc(badgeLabel)}</span>
            <span class="badge" style="background:#F1F5F9;color:#64748B;font-size:10.5px;padding:2px 7px;border-radius:6px;font-weight:600;">View Mode (No Redirect)</span>
          </h2>
        </div>
        <button type="button" class="icon" data-action="dismiss" onclick="document.getElementById('dialog').close()" title="Close form" style="font-size:18px;cursor:pointer;width:28px;height:28px;border:none;background:transparent;">×</button>
      </div>

      <!-- View-Only Info Bar -->
      <div style="background:#F0FDF4;border:1px solid #BBF7D0;border-radius:7px;padding:7px 12px;margin-bottom:12px;display:flex;align-items:center;justify-content:space-between;flex-wrap:wrap;gap:6px;">
        <div style="font-size:12px;color:#166534;display:flex;align-items:center;gap:6px;">
          <span style="font-size:13px;">📋</span>
          <span>Displaying live HR records in view form • Sidebar navigation remains on <strong>HRMS</strong></span>
        </div>
      </div>

      <!-- Form Content -->
      <div class="dash-card-form-body" style="max-height:50vh;overflow-y:auto;padding-right:4px;">
        ${renderHrmsModalDetail(hrmsDashModalCardKey, {
          all, totalCount, activeCount, leaveCount, inactiveCount, activeDeptsCount
        })}
      </div>

      <!-- Modal Footer -->
      <div class="modal-foot" style="margin-top:12px;padding-top:10px;border-top:1.5px solid var(--border);display:flex;justify-content:space-between;align-items:center;flex-wrap:wrap;gap:8px;">
        <span style="font-size:11.5px;color:var(--text-secondary);">
          Form View Mode · Read-only access · No page redirection
        </span>
        <div style="display:flex;gap:8px;">
          <button type="button" class="btn-primary" data-action="dismiss" onclick="document.getElementById('dialog').close()" style="padding:6px 18px;font-size:12.5px;font-weight:600;border-radius:6px;background:var(--primary,#007664);color:#fff;border:none;cursor:pointer;">
            Close Form
          </button>
        </div>
      </div>
    `;

    try {
      if (!dlg.open) dlg.showModal();
    } catch (_) {}
  }

  function renderHrmsModalDetail(cardKey, data) {
    const { all = [], totalCount = 0, activeCount = 0, leaveCount = 0, inactiveCount = 0, activeDeptsCount = 0 } = data;

    let baseList = all;
    let scopeLabel = 'All Centre Workforce';

    if (cardKey === 'Active' || cardKey === 'active_employees') {
      baseList = all.filter(e => e.status === 'Active');
      scopeLabel = 'Active Duty Roster';
    } else if (cardKey === 'On Leave' || cardKey === 'on_leave') {
      baseList = all.filter(e => e.status === 'On Leave');
      scopeLabel = 'Approved Leave Register';
    } else if (cardKey === 'Inactive' || cardKey === 'inactive') {
      baseList = all.filter(e => e.status === 'Inactive');
      scopeLabel = 'Inactive / Relieved Archive';
    } else if (cardKey === 'Present') {
      baseList = all.filter(e => e.status === 'Active');
      scopeLabel = 'Present Staff Today';
    } else if (cardKey === 'Absent') {
      baseList = all.filter(e => e.status !== 'Active');
      scopeLabel = 'Unplanned Absences';
    } else if (cardKey === 'Late Arrivals') {
      baseList = all.filter(e => e.status === 'Active');
      scopeLabel = 'Late Arrivals';
    }

    const rawDepts = Array.from(new Set(all.map(e => e.department).filter(Boolean))).sort();
    const categories = ['All', ...rawDepts];
    const activeCat = hrmsDashModalFilter || 'All';

    let list = baseList;
    if (activeCat !== 'All') {
      list = baseList.filter(e => (e.department || '').toLowerCase() === activeCat.toLowerCase());
    }

    return `
      <div class="dash-card-detail-panel">
        <!-- 5 Metric Summary Fields -->
        <div style="display:grid;grid-template-columns:repeat(5, minmax(0, 1fr));gap:10px;margin-bottom:14px;background:#F8FAF9;padding:12px 14px;border-radius:8px;border:1px solid var(--border);">
          <div>
            <div style="font-size:11px;color:var(--text-secondary);font-weight:600;text-transform:uppercase;">Workforce Scope</div>
            <div style="font-size:13px;font-weight:700;color:var(--text-primary);margin-top:2px;">${esc(scopeLabel)}</div>
          </div>
          <div>
            <div style="font-size:11px;color:var(--text-secondary);font-weight:600;text-transform:uppercase;">Total Staff</div>
            <div style="font-size:13px;font-weight:700;color:var(--text-primary);margin-top:2px;">${totalCount} items</div>
          </div>
          <div>
            <div style="font-size:11px;color:#059669;font-weight:600;text-transform:uppercase;">Active on Duty</div>
            <div style="font-size:13px;font-weight:700;color:#059669;margin-top:2px;">${activeCount} available</div>
          </div>
          <div>
            <div style="font-size:11px;color:#d97706;font-weight:600;text-transform:uppercase;">On Leave</div>
            <div style="font-size:13px;font-weight:700;color:#d97706;margin-top:2px;">${leaveCount} on leave</div>
          </div>
          <div>
            <div style="font-size:11px;color:#0284c7;font-weight:600;text-transform:uppercase;">Departments</div>
            <div style="font-size:13px;font-weight:700;color:#0284c7;margin-top:2px;">${activeDeptsCount} types</div>
          </div>
        </div>

        <!-- Department Filter Tabs -->
        <div class="queue-tabs-bar" style="margin:10px 0 14px;display:flex;flex-wrap:wrap;gap:6px;">
          ${categories.map(cat => {
            const count = cat === 'All'
              ? baseList.length
              : baseList.filter(e => (e.department || '').toLowerCase() === cat.toLowerCase()).length;
            if (count === 0 && cat !== 'All') return '';
            const isActive = activeCat.toLowerCase() === cat.toLowerCase();
            return `
              <button type="button" class="queue-tab-btn ${isActive ? 'active' : ''}" data-action="hrms-dash-modal-filter" data-value="${esc(cat)}">
                ${esc(cat)} <span class="queue-tab-count">${count}</span>
              </button>
            `;
          }).join('')}
        </div>

        <!-- Structured Table -->
        <div style="overflow-x:auto;">
          <table class="queue-table" style="width:100%;">
            <thead>
              <tr>
                <th>Employee Name &amp; ID</th>
                <th>Designation / Role</th>
                <th>Department</th>
                <th>Employment Type</th>
                <th>Join Date</th>
                <th>Contact</th>
                <th>Status</th>
              </tr>
            </thead>
            <tbody>
              ${list.length > 0 ? list.map(e => `
                <tr>
                  <td>
                    <div style="display:flex;flex-direction:column;gap:2px;">
                      <a href="#" style="font-weight:700;font-size:13px;color:var(--text-primary);text-decoration:none;display:block;" data-action="hrms-modal-view-emp" data-value="${esc(e.id)}">${esc(e.name)}</a>
                      <div style="font-family:monospace;font-size:11px;color:var(--text-secondary);">${esc(e.emp_code)}</div>
                    </div>
                  </td>
                  <td style="font-size:12.5px;font-weight:600;color:#334155;">${esc(e.designation || '—')}</td>
                  <td>
                    <span style="display:inline-block;padding:2px 8px;border-radius:4px;font-size:11.5px;font-weight:600;background:#f1f5f9;color:#475569;border:1px solid #e2e8f0;">
                      ${esc(e.department || '—')}
                    </span>
                  </td>
                  <td style="font-size:12px;color:var(--text-secondary);font-weight:500;">${esc(e.employment_type || 'Full-time')}</td>
                  <td style="font-size:12px;color:var(--text-secondary);">${fmtDateShort(e.join_date)}</td>
                  <td style="font-size:12px;color:var(--text-secondary);">${esc(e.phone || e.email || '—')}</td>
                  <td>
                    <span class="hrms-badge ${statusClass(e.status)}" style="font-size:11px;padding:3px 9px;border-radius:4px;font-weight:700;">${esc(e.status)}</span>
                  </td>
                </tr>
              `).join('') : `
                <tr><td colspan="7" style="text-align:center;padding:24px;color:var(--text-secondary);">No employee records found in this category.</td></tr>
              `}
            </tbody>
          </table>
        </div>
      </div>
    `;
  }

  window.openHrmsDashboardCardForm = openHrmsDashboardCardForm;

  function hrmsModal(title, subtitle, bodyHtml, formName, submitLabel = 'Save', wide = false) {
    const dlg = document.getElementById('dialog');
    dlg.className = wide ? 'modal-wide' : '';
    dlg.innerHTML = `
      <div class="modal-head">
        <div>
          <span class="eyebrow" style="color:var(--primary);font-size:10.5px;font-weight:700;letter-spacing:.5px;">HRMS · ${esc(subtitle)}</span>
          <h2 style="margin:4px 0 0">${esc(title)}</h2>
        </div>
        <button type="button" class="icon" data-action="dismiss">×</button>
      </div>
      <form id="hrms-form" data-hrms-form="${esc(formName)}">
        <div class="${wide ? 'modal-body-scroll' : ''}" style="padding:4px 0;">
          ${bodyHtml}
        </div>
        <p id="hrms-error" role="alert" style="color:#dc2626;font-size:13px;margin:10px 0 0;font-weight:600;"></p>
        ${formName ? `
          <div class="modal-foot">
            <button type="button" class="btn-modal-cancel" data-action="dismiss">Cancel</button>
            <button type="submit" class="primary btn-modal-submit">${esc(submitLabel)}</button>
          </div>
        ` : `
          <div class="modal-foot">
            <button type="button" class="light" data-action="dismiss">Close</button>
          </div>
        `}
      </form>
    `;
    dlg.showModal();
  }

  function confirmActionModal(title, message, btnText, onConfirm) {
    const dlg = document.getElementById('dialog');
    dlg.className = 'modal-narrow';
    dlg.innerHTML = `
      <div class="modal-head">
        <div>
          <span class="eyebrow" style="color:var(--primary);font-size:10.5px;font-weight:700;">CONFIRM ACTION</span>
          <h2 style="margin:4px 0 0">${esc(title)}</h2>
        </div>
        <button type="button" class="icon" data-action="dismiss">×</button>
      </div>
      <p style="font-size:13.5px;color:var(--text-secondary);line-height:1.5;margin:12px 0 18px;">${esc(message)}</p>
      <div class="modal-foot">
        <button type="button" class="btn-modal-cancel" data-action="dismiss">Cancel</button>
        <button type="button" class="primary" id="hrms-confirm-go">${esc(btnText)}</button>
      </div>
    `;
    dlg.showModal();
    document.getElementById('hrms-confirm-go')?.addEventListener('click', async () => {
      const btn = document.getElementById('hrms-confirm-go');
      if (btn) btn.disabled = true;
      try {
        await onConfirm();
        dlg.close();
      } catch (err) {
        toast(err.message || 'Operation failed');
        if (btn) btn.disabled = false;
      }
    });
  }

  // ===========================================================================
  // A. EMPLOYEE MANAGEMENT VIEW
  // ===========================================================================
  function viewHrmsEmployees() {
    const all = emps();
    const acc = access();
    const totalCount = all.length;
    const activeCount = all.filter(e => e.status === 'Active').length;
    const leaveCount = all.filter(e => e.status === 'On Leave').length;
    const inactiveCount = all.filter(e => e.status === 'Inactive').length;

    const filtered = all.filter(e => {
      if (empTab === 'leave' && e.status !== 'On Leave') return false;
      if (empTab === 'inactive' && e.status !== 'Inactive') return false;
      if (empStatusFilter !== 'All' && e.status !== empStatusFilter) return false;
      if (empDeptFilter !== 'All' && e.department !== empDeptFilter) return false;
      if (empTypeFilter !== 'All' && e.employment_type !== empTypeFilter) return false;
      if (empSearch.trim()) {
        const q = empSearch.trim().toLowerCase();
        const hay = `${e.emp_code} ${e.name} ${e.department} ${e.designation} ${e.phone} ${e.email}`.toLowerCase();
        if (!hay.includes(q)) return false;
      }
      return true;
    });

    const totalPages = Math.max(1, Math.ceil(filtered.length / empPageSize));
    if (empPageNum > totalPages) empPageNum = totalPages;
    const startIdx = (empPageNum - 1) * empPageSize;
    const pageRows = filtered.slice(startIdx, startIdx + empPageSize);

    // Grouping helper for "By Department" or "By Role" tabs
    let groupedViewHtml = '';
    if (empTab === 'dept' || empTab === 'role') {
      const groupKey = empTab === 'dept' ? 'department' : 'designation';
      const groups = {};
      filtered.forEach(e => {
        const k = e[groupKey] || 'Unassigned';
        if (!groups[k]) groups[k] = [];
        groups[k].push(e);
      });
      groupedViewHtml = `
        <div style="display:grid;grid-template-columns:repeat(auto-fit,minmax(300px,1fr));gap:16px;">
          ${Object.entries(groups).map(([gName, members]) => `
            <div class="hrms-card">
              <div style="display:flex;justify-content:space-between;align-items:center;margin-bottom:12px;">
                <strong style="font-size:15px;color:var(--text-primary);">${esc(gName)}</strong>
                <span class="hrms-badge active">${members.length} staff</span>
              </div>
              <div style="display:flex;flex-direction:column;gap:8px;">
                ${members.map(m => `
                  <div style="display:flex;justify-content:space-between;align-items:center;padding:8px 10px;border:1px solid var(--border);border-radius:8px;cursor:pointer;" data-action="hrms-view-emp" data-value="${m.id}">
                    <div>
                      <div style="font-weight:600;font-size:13px;color:var(--text-primary);">${esc(m.name)}</div>
                      <div style="font-size:11.5px;color:var(--text-secondary);">${esc(m.emp_code)} · ${esc(empTab === 'dept' ? m.designation : m.department)}</div>
                    </div>
                    <span class="hrms-badge ${statusClass(m.status)}">${esc(m.status)}</span>
                  </div>
                `).join('')}
              </div>
            </div>
          `).join('')}
          ${Object.keys(groups).length === 0 ? `<div class="hrms-card" style="text-align:center;color:var(--text-secondary);padding:32px;">No employees match the active filters.</div>` : ''}
        </div>
      `;
    }

    return `
      <div class="breadcrumb-nav">HRMS <span>/</span> <b>Employee Management</b></div>

      <div class="dash-banner">
        <div class="dash-title-wrap">
          <h1 class="dash-h1">Employee Management</h1>
          <div class="dash-date">Manage employee profiles, hospital departments, documents and employment records</div>
        </div>
        <div class="dash-controls">
          <div class="hrms-search-box">
            <svg width="15" height="15" viewBox="0 0 24 24" fill="none" stroke="#617182" stroke-width="2"><circle cx="11" cy="11" r="8"/><line x1="21" y1="21" x2="16.65" y2="16.65"/></svg>
            <input id="hrms-emp-search" placeholder="Search employee, ID or department..." value="${esc(empSearch)}">
          </div>
          ${acc.isManager ? `
            <button type="button" class="btn-outline-primary" data-action="hrms-export-emps">Export CSV</button>
            <button type="button" class="btn-primary" data-action="hrms-add-emp">+ Add Employee</button>
          ` : ''}
        </div>
      </div>

      <!-- 4 Summary KPI Cards -->
      <div class="kpi-four-grid" style="margin-bottom:18px;">
        <div class="kpi-main-card clickable ${empStatusFilter === 'All' && empTab === 'all' ? 'kpi-active' : ''}" data-action="hrms-emp-kpi" data-value="All">
          <div class="kpi-header"><span class="kpi-title">Total Employees</span><div class="kpi-icon-pill green"><svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><path d="M17 21v-2a4 4 0 0 0-4-4H5a4 4 0 0 0-4 4v2"/><circle cx="9" cy="7" r="4"/></svg></div></div>
          <div class="kpi-big-num">${totalCount}</div>
          <div class="kpi-split-bar"><span>Centre workforce directory</span></div>
        </div>
        <div class="kpi-main-card clickable ${empStatusFilter === 'Active' ? 'kpi-active' : ''}" data-action="hrms-emp-kpi" data-value="Active">
          <div class="kpi-header"><span class="kpi-title">Active</span><div class="kpi-icon-pill green"><svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><polyline points="20 6 9 17 4 12"/></svg></div></div>
          <div class="kpi-big-num">${activeCount}</div>
          <div class="kpi-split-bar"><span style="color:var(--primary);font-weight:600;">Available for rosters</span></div>
        </div>
        <div class="kpi-main-card clickable ${empStatusFilter === 'On Leave' ? 'kpi-active' : ''}" data-action="hrms-emp-kpi" data-value="On Leave">
          <div class="kpi-header"><span class="kpi-title">On Leave</span><div class="kpi-icon-pill amber"><svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><rect x="3" y="4" width="18" height="18" rx="2"/><line x1="3" y1="10" x2="21" y2="10"/></svg></div></div>
          <div class="kpi-big-num">${leaveCount}</div>
          <div class="kpi-split-bar"><span>Synced with leave approvals</span></div>
        </div>
        <div class="kpi-main-card clickable ${empStatusFilter === 'Inactive' ? 'kpi-active' : ''}" data-action="hrms-emp-kpi" data-value="Inactive">
          <div class="kpi-header"><span class="kpi-title">Inactive</span><div class="kpi-icon-pill red"><svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><circle cx="12" cy="12" r="10"/><line x1="15" y1="9" x2="9" y2="15"/><line x1="9" y1="9" x2="15" y2="15"/></svg></div></div>
          <div class="kpi-big-num">${inactiveCount}</div>
          <div class="kpi-split-bar"><span>Blocked from new shifts</span></div>
        </div>
      </div>

      <!-- Tabs Bar -->
      <div class="hrms-tabs-bar">
        <button type="button" class="hrms-tab-btn ${empTab === 'all' ? 'active' : ''}" data-action="hrms-emp-tab" data-value="all">All Employees</button>
        <button type="button" class="hrms-tab-btn ${empTab === 'dept' ? 'active' : ''}" data-action="hrms-emp-tab" data-value="dept">By Department</button>
        <button type="button" class="hrms-tab-btn ${empTab === 'role' ? 'active' : ''}" data-action="hrms-emp-tab" data-value="role">By Designation</button>
        <button type="button" class="hrms-tab-btn ${empTab === 'leave' ? 'active' : ''}" data-action="hrms-emp-tab" data-value="leave">On Leave (${leaveCount})</button>
        <button type="button" class="hrms-tab-btn ${empTab === 'inactive' ? 'active' : ''}" data-action="hrms-emp-tab" data-value="inactive">Inactive (${inactiveCount})</button>
      </div>

      <!-- Filters Toolbar -->
      <div class="hrms-toolbar">
        <div class="hrms-toolbar-group">
          <select id="hrms-emp-dept" class="hrms-select">
            <option value="All" ${empDeptFilter === 'All' ? 'selected' : ''}>All Departments</option>
            ${deptsFromData().map(d => `<option value="${esc(d)}" ${empDeptFilter === d ? 'selected' : ''}>${esc(d)}</option>`).join('')}
          </select>
          <select id="hrms-emp-type" class="hrms-select">
            <option value="All" ${empTypeFilter === 'All' ? 'selected' : ''}>All Employment Types</option>
            ${['Full-time', 'Part-time', 'Contract', 'Visiting Consultant'].map(t => `<option value="${esc(t)}" ${empTypeFilter === t ? 'selected' : ''}>${esc(t)}</option>`).join('')}
          </select>
          ${(empSearch || empDeptFilter !== 'All' || empTypeFilter !== 'All' || empStatusFilter !== 'All') ? `
            <button type="button" class="light small" data-action="hrms-emp-clear">Clear Filters</button>
          ` : ''}
        </div>
        <div style="font-size:12.5px;color:var(--text-secondary);">
          Showing ${filtered.length === 0 ? 0 : startIdx + 1}–${Math.min(filtered.length, startIdx + empPageSize)} of ${filtered.length} employees
        </div>
      </div>

      ${(empTab === 'dept' || empTab === 'role') ? groupedViewHtml : `
        <div class="hrms-card" style="padding:0;overflow:visible;">
          <div class="dir-table-wrap" style="overflow:visible;">
            <table class="dir-table">
              <thead>
                <tr>
                  <th>Emp ID</th>
                  <th>Employee Name</th>
                  <th>Designation</th>
                  <th>Department</th>
                  <th>Join Date</th>
                  <th>Status</th>
                  <th style="text-align:right;">Actions</th>
                </tr>
              </thead>
              <tbody>
                ${pageRows.map(e => `
                  <tr>
                    <td style="font-family:monospace;font-weight:600;color:var(--text-secondary);">${esc(e.emp_code)}</td>
                    <td>
                      <div class="dir-pt-info" style="display:flex;flex-direction:column;gap:2px;">
                        <a href="#" class="dir-pt-name" data-action="hrms-view-emp" data-value="${e.id}" style="font-weight:700;font-size:13.5px;color:#0f172a;text-decoration:none;display:block;">${esc(e.name)}</a>
                        <div class="dir-pt-sub" style="font-size:12px;color:#64748b;">${esc(e.employment_type || 'Full-time')}${e.phone ? ' · ' + esc(e.phone) : ''}</div>
                      </div>
                    </td>
                    <td>${esc(e.designation || '—')}</td>
                    <td>${esc(e.department || '—')}</td>
                    <td>${fmtDateShort(e.join_date)}</td>
                    <td><span class="hrms-badge ${statusClass(e.status)}">${esc(e.status)}</span></td>
                    <td style="text-align:right;">
                      <div class="hrms-kebab-wrap">
                        <button type="button" class="small light" data-action="hrms-view-emp" data-value="${e.id}">View</button>
                        ${(acc.isManager || e.id === acc.myEmployeeId) ? `
                          <button type="button" class="small light" data-action="hrms-toggle-kebab" data-value="${e.id}" aria-label="Employee actions">⋮</button>
                          ${openKebabId === e.id ? `
                            <div class="hrms-kebab-menu">
                              <button type="button" data-action="hrms-view-emp" data-value="${e.id}">View Profile</button>
                              ${acc.isManager ? `<button type="button" data-action="hrms-edit-emp" data-value="${e.id}">Edit Details</button>` : ''}
                              <button type="button" data-action="hrms-open-leave-modal" data-value="${e.id}">Submit Leave</button>
                              ${acc.isManager ? `<button type="button" data-action="hrms-emp-status-modal" data-value="${e.id}">Change Status</button>` : ''}
                              ${acc.isManager ? `<button type="button" data-action="hrms-emp-docs-tab" data-value="${e.id}">Documents (${(e.documents || []).length})</button>` : ''}
                            </div>
                          ` : ''}
                        ` : ''}
                      </div>
                    </td>
                  </tr>
                `).join('')}
                ${pageRows.length === 0 ? (totalCount === 0 ? `
                  <tr>
                    <td colspan="7" style="text-align:center;padding:48px 16px;color:var(--text-secondary);">
                      <div style="font-size:32px;margin-bottom:8px;">👥</div>
                      <div style="font-size:15px;font-weight:700;color:var(--text-primary);margin-bottom:6px;">No Employee Profiles Yet</div>
                      <div style="font-size:12.5px;color:var(--text-secondary);margin-bottom:14px;max-width:440px;margin-inline:auto;line-height:1.5;">Add your hospital staff members to manage clinical departments, duty rosters, daily attendance, and payroll.</div>
                      ${acc.isManager ? `<button type="button" class="btn-primary" data-action="hrms-add-emp" style="display:inline-flex;padding:7px 18px;font-size:13px;font-weight:600;">+ Add First Employee</button>` : ''}
                    </td>
                  </tr>
                ` : `
                  <tr><td colspan="7" style="text-align:center;padding:42px;color:var(--text-secondary);">No employee records match your filter criteria.</td></tr>
                `) : ''}
              </tbody>
            </table>
          </div>
          <div class="dir-pagination-footer">
            <div class="dir-pagination-info">
              Per page:
              <select id="hrms-emp-pagesize" class="dir-select-xs" style="margin-left:6px;">
                <option value="10" ${empPageSize === 10 ? 'selected' : ''}>10</option>
                <option value="25" ${empPageSize === 25 ? 'selected' : ''}>25</option>
                <option value="50" ${empPageSize === 50 ? 'selected' : ''}>50</option>
              </select>
            </div>
            <div class="dir-pagination-controls">
              <button type="button" class="dir-page-btn" data-action="hrms-emp-prev" ${empPageNum <= 1 ? 'disabled' : ''}>‹ Previous</button>
              <span style="font-size:12.5px;color:var(--text-secondary);padding:0 8px;">Page ${empPageNum} of ${totalPages}</span>
              <button type="button" class="dir-page-btn" data-action="hrms-emp-next" ${empPageNum >= totalPages ? 'disabled' : ''}>Next ›</button>
            </div>
          </div>
        </div>
      `}
    `;
  }

  // ===========================================================================
  // B. ATTENDANCE & LEAVE VIEW
  // ===========================================================================
  function viewHrmsAttendance() {
    const all = emps().filter(e => e.status !== 'Inactive' || attTab === 'reports');
    const acc = access();
    const mgr = acc.isManager;
    const todayStr = C.today();

    const visibleEmps = all.filter(e => {
      if (!mgr && e.id !== acc.myEmployeeId) return false;
      if (attDeptFilter !== 'All' && e.department !== attDeptFilter) return false;
      return true;
    });

    const dayAtt = attList().filter(a => a.date === attDate);
    const dayMap = {};
    dayAtt.forEach(a => { dayMap[a.employee_id] = a; });

    const shiftMap = {};
    shiftList().filter(sh => sh.date === attDate).forEach(sh => { shiftMap[sh.employee_id] = sh; });

    const presentCnt = visibleEmps.filter(e => dayMap[e.id]?.status === 'Present').length;
    const leaveCnt = visibleEmps.filter(e => dayMap[e.id]?.status === 'On Leave' || e.status === 'On Leave').length;
    const absentCnt = visibleEmps.filter(e => dayMap[e.id]?.status === 'Absent').length;
    const lateCnt = visibleEmps.filter(e => dayMap[e.id]?.status === 'Late').length;

    const myEmp = empById(acc.myEmployeeId);
    const myTodayAtt = myEmp ? attList().find(a => a.employee_id === myEmp.id && a.date === todayStr) : null;

    let bodyHtml = '';
    if (attTab === 'daily') {
      bodyHtml = `
        <div class="hrms-card" style="padding:0;overflow:hidden;">
          <div class="dir-table-wrap">
            <table class="dir-table">
              <thead>
                <tr>
                  <th>Emp ID</th>
                  <th>Employee Name</th>
                  <th>Department</th>
                  <th>Assigned Shift</th>
                  <th>In Time</th>
                  <th>Out Time</th>
                  <th>Work Hours</th>
                  <th>Status</th>
                  <th style="text-align:right;">Actions</th>
                </tr>
              </thead>
              <tbody>
                ${visibleEmps.map(e => {
                  const rec = dayMap[e.id];
                  const sh = shiftMap[e.id];
                  const shiftText = rec?.shift_name || sh?.shift_label || 'Not Scheduled';
                  const stVal = rec?.status || (e.status === 'On Leave' ? 'On Leave' : 'Unmarked');
                  const canSelf = e.id === acc.myEmployeeId;
                  return `
                    <tr>
                      <td style="font-family:monospace;color:var(--text-secondary);">${esc(e.emp_code)}</td>
                      <td>
                        <div style="display:flex;flex-direction:column;gap:2px;">
                          <b style="font-size:13.5px;color:#0f172a;">${esc(e.name)}</b>
                          <div style="font-size:12px;color:#64748b;">${esc(e.designation)}</div>
                        </div>
                      </td>
                      <td>${esc(e.department)}</td>
                      <td><span class="hrms-badge ${sh?.shift_code === 'B' ? 'shift-b' : (sh?.shift_code === 'C' ? 'shift-c' : 'shift-a')}">${esc(shiftText)}</span></td>
                      <td>${fmtTime12h(rec?.in_time)}</td>
                      <td>${fmtTime12h(rec?.out_time)}</td>
                      <td><b>${fmtHours(rec?.work_minutes)}</b></td>
                      <td>${stVal === 'Unmarked' ? '<span class="badge">Not Marked</span>' : `<span class="hrms-badge ${statusClass(stVal)}">${esc(stVal)}</span>`}</td>
                      <td style="text-align:right;">
                        <div style="display:inline-flex;gap:6px;">
                          ${(mgr || canSelf) && !rec?.in_time && stVal !== 'On Leave' && stVal !== 'Absent' ? `<button type="button" class="small primary" data-action="hrms-checkin" data-value="${e.id}">Check In</button>` : ''}
                          ${(mgr || canSelf) && rec?.in_time && !rec?.out_time ? `<button type="button" class="small btn-outline-primary" data-action="hrms-checkout" data-value="${e.id}">Check Out</button>` : ''}
                          ${mgr ? `<button type="button" class="small light" data-action="hrms-mark-att-modal" data-value="${e.id}">Edit</button>` : ''}
                        </div>
                      </td>
                    </tr>
                  `;
                }).join('')}
                ${visibleEmps.length === 0 ? (all.length === 0 ? `
                  <tr>
                    <td colspan="9" style="text-align:center;padding:48px 16px;color:var(--text-secondary);">
                      <div style="font-size:32px;margin-bottom:8px;">📅</div>
                      <div style="font-size:15px;font-weight:700;color:var(--text-primary);margin-bottom:6px;">No Employees Registered</div>
                      <div style="font-size:12.5px;color:var(--text-secondary);margin-bottom:14px;max-width:440px;margin-inline:auto;line-height:1.5;">Create employee profiles to record daily attendance, punctuality, and shift check-ins.</div>
                      ${mgr ? `<button type="button" class="btn-primary" data-action="hrms-add-emp" style="display:inline-flex;padding:7px 18px;font-size:13px;font-weight:600;">+ Add First Employee</button>` : ''}
                    </td>
                  </tr>
                ` : `<tr><td colspan="9" style="text-align:center;padding:36px;color:var(--text-secondary);">No attendance records visible for your filter.</td></tr>`) : ''}
              </tbody>
            </table>
          </div>
        </div>
      `;
    } else if (attTab === 'monthly') {
      const [yy, mm] = attMonth.split('-').map(Number);
      const daysInMonth = new Date(yy, mm, 0).getDate();
      const dayNums = Array.from({ length: daysInMonth }, (_, i) => i + 1);
      const monthAtt = attList().filter(a => a.date && a.date.startsWith(attMonth + '-'));
      const mMap = {};
      monthAtt.forEach(a => { mMap[`${a.employee_id}|${a.date}`] = a; });

      bodyHtml = `
        <div class="hrms-toolbar">
          <div class="hrms-toolbar-group">
            <label style="font-size:13px;font-weight:600;">Month:</label>
            <input type="month" id="hrms-att-month" class="hrms-input" value="${esc(attMonth)}">
          </div>
          <div style="display:flex;gap:10px;font-size:12px;color:var(--text-secondary);flex-wrap:wrap;">
            <span><span class="hrms-cal-cell P">P</span> Present</span>
            <span><span class="hrms-cal-cell L">L</span> Late</span>
            <span><span class="hrms-cal-cell HD">HD</span> Half Day</span>
            <span><span class="hrms-cal-cell OL">OL</span> On Leave</span>
            <span><span class="hrms-cal-cell A">A</span> Absent</span>
          </div>
        </div>
        <div class="hrms-card" style="padding:0;overflow:hidden;">
          <div class="dir-table-wrap">
            <table class="dir-table" style="font-size:12px;">
              <thead>
                <tr>
                  <th style="min-width:170px;">Employee</th>
                  ${dayNums.map(d => `<th style="padding:6px 3px;text-align:center;min-width:30px;">${d}</th>`).join('')}
                  <th style="text-align:right;min-width:75px;">Total P</th>
                </tr>
              </thead>
              <tbody>
                ${visibleEmps.map(e => {
                  let pCount = 0;
                  const cells = dayNums.map(d => {
                    const ds = `${attMonth}-${String(d).padStart(2, '0')}`;
                    const r = mMap[`${e.id}|${ds}`];
                    let code = '·';
                    let cls = 'NONE';
                    if (r) {
                      if (r.status === 'Present') { code = 'P'; cls = 'P'; pCount++; }
                      else if (r.status === 'Late') { code = 'L'; cls = 'L'; pCount++; }
                      else if (r.status === 'Half Day') { code = 'HD'; cls = 'HD'; pCount += 0.5; }
                      else if (r.status === 'On Leave') { code = 'OL'; cls = 'OL'; }
                      else if (r.status === 'Absent') { code = 'A'; cls = 'A'; }
                    }
                    return `<td style="padding:4px 2px;text-align:center;"><button type="button" class="hrms-cal-cell ${cls}" ${mgr ? `data-action="hrms-mark-att-cell" data-emp="${e.id}" data-date="${ds}"` : ''} title="${esc(e.name)} (${ds}): ${r ? r.status : 'Unmarked'}">${code}</button></td>`;
                  }).join('');
                  return `<tr><td><b>${esc(e.name)}</b><div style="font-size:11px;color:var(--text-secondary);">${esc(e.department)}</div></td>${cells}<td style="text-align:right;font-weight:700;color:var(--primary);">${pCount}</td></tr>`;
                }).join('')}
              </tbody>
            </table>
          </div>
        </div>
      `;
    } else if (attTab === 'leaves') {
      const lvs = leaveList().filter(l => {
        const emp = empById(l.employee_id);
        if (attDeptFilter !== 'All' && emp?.department !== attDeptFilter) return false;
        return true;
      });
      bodyHtml = `
        <div class="hrms-card" style="padding:0;overflow:hidden;">
          <div class="dir-table-wrap">
            <table class="dir-table">
              <thead>
                <tr>
                  <th>Employee</th>
                  <th>Leave Type</th>
                  <th>Dates</th>
                  <th>Days</th>
                  <th>Reason</th>
                  <th>Status</th>
                  <th style="text-align:right;">Actions</th>
                </tr>
              </thead>
              <tbody>
                ${lvs.map(l => {
                  const emp = empById(l.employee_id);
                  const canCancel = l.status === 'Pending' && (mgr || l.employee_id === acc.myEmployeeId);
                  return `
                    <tr>
                      <td><b>${esc(emp?.name || 'Employee')}</b><div style="font-size:11.5px;color:var(--text-secondary);">${esc(emp?.department || '')}</div></td>
                      <td>${esc(l.leave_type)}</td>
                      <td>${fmtDateShort(l.start_date)} – ${fmtDateShort(l.end_date)}</td>
                      <td><b>${l.days}</b></td>
                      <td style="max-width:240px;">${esc(l.reason)}</td>
                      <td><span class="hrms-badge ${statusClass(l.status)}">${esc(l.status)}</span></td>
                      <td style="text-align:right;">
                        <div style="display:inline-flex;gap:6px;">
                          ${mgr && l.status === 'Pending' ? `
                            <button type="button" class="small primary" data-action="hrms-leave-approve" data-value="${l.id}">Approve</button>
                            <button type="button" class="small danger" data-action="hrms-leave-reject" data-value="${l.id}">Reject</button>
                          ` : ''}
                          ${canCancel && !mgr ? `<button type="button" class="small danger" data-action="hrms-leave-cancel" data-value="${l.id}">Cancel</button>` : ''}
                          ${l.status !== 'Pending' ? `<span style="font-size:12px;color:var(--text-secondary);">${esc(l.review_note || 'Reviewed')}</span>` : ''}
                        </div>
                      </td>
                    </tr>
                  `;
                }).join('')}
                ${lvs.length === 0 ? `<tr><td colspan="7" style="text-align:center;padding:36px;color:var(--text-secondary);">No leave requests recorded.</td></tr>` : ''}
              </tbody>
            </table>
          </div>
        </div>
      `;
    } else {
      // Attendance Reports Tab
      const monthRows = attList().filter(a => a.date && a.date.startsWith(attMonth + '-'));
      bodyHtml = `
        <div class="hrms-toolbar">
          <div class="hrms-toolbar-group">
            <label style="font-size:13px;font-weight:600;">Report Month:</label>
            <input type="month" id="hrms-att-month" class="hrms-input" value="${esc(attMonth)}">
          </div>
          <button type="button" class="btn-outline-primary" data-action="hrms-export-att">Export Monthly CSV</button>
        </div>
        <div class="hrms-card" style="padding:0;overflow:hidden;">
          <div class="dir-table-wrap">
            <table class="dir-table">
              <thead>
                <tr>
                  <th>Emp ID</th>
                  <th>Employee</th>
                  <th>Department</th>
                  <th>Present</th>
                  <th>Late</th>
                  <th>Half Day</th>
                  <th>On Leave</th>
                  <th>Absent</th>
                  <th>Total Work Hours</th>
                </tr>
              </thead>
              <tbody>
                ${visibleEmps.map(e => {
                  const rows = monthRows.filter(a => a.employee_id === e.id);
                  const p = rows.filter(a => a.status === 'Present').length;
                  const l = rows.filter(a => a.status === 'Late').length;
                  const h = rows.filter(a => a.status === 'Half Day').length;
                  const ol = rows.filter(a => a.status === 'On Leave').length;
                  const ab = rows.filter(a => a.status === 'Absent').length;
                  const mins = rows.reduce((accM, r) => accM + Number(r.work_minutes || 0), 0);
                  return `
                    <tr>
                      <td style="font-family:monospace;">${esc(e.emp_code)}</td>
                      <td><b>${esc(e.name)}</b></td>
                      <td>${esc(e.department)}</td>
                      <td><b>${p}</b></td>
                      <td>${l}</td>
                      <td>${h}</td>
                      <td>${ol}</td>
                      <td style="color:#b91c1c;font-weight:600;">${ab}</td>
                      <td><b>${fmtHours(mins)}</b></td>
                    </tr>
                  `;
                }).join('')}
              </tbody>
            </table>
          </div>
        </div>
      `;
    }

    return `
      <div class="breadcrumb-nav">HRMS <span>/</span> <b>Attendance &amp; Leave</b></div>

      <div class="dash-banner">
        <div class="dash-title-wrap">
          <h1 class="dash-h1">Attendance &amp; Leave</h1>
          <div class="dash-date">Track daily attendance, check-in/out hours, and leave approvals synced with shifts &amp; payroll</div>
        </div>
        <div class="dash-controls">
          <input type="date" id="hrms-att-date" class="hrms-input" value="${esc(attDate)}">
          <select id="hrms-att-dept" class="hrms-select">
            <option value="All" ${attDeptFilter === 'All' ? 'selected' : ''}>All Departments</option>
            ${deptsFromData().map(d => `<option value="${esc(d)}" ${attDeptFilter === d ? 'selected' : ''}>${esc(d)}</option>`).join('')}
          </select>
          ${myEmp && !myTodayAtt?.in_time ? `<button type="button" class="btn-outline-primary" data-action="hrms-checkin" data-value="${myEmp.id}">My Check-In</button>` : ''}
          ${myEmp && myTodayAtt?.in_time && !myTodayAtt?.out_time ? `<button type="button" class="btn-outline-primary" data-action="hrms-checkout" data-value="${myEmp.id}">My Check-Out</button>` : ''}
          <button type="button" class="btn-outline-primary" data-action="hrms-open-leave-modal" data-value="${myEmp?.id || ''}">+ Apply Leave</button>
          ${mgr ? `<button type="button" class="btn-primary" data-action="hrms-mark-att-modal">+ Mark Attendance</button>` : ''}
        </div>
      </div>

      <div class="kpi-four-grid" style="margin-bottom:18px;">
        <div class="kpi-main-card clickable" data-action="hrms-att-kpi" data-value="Present" title="Click to open as form (view mode, no redirect)"><div class="kpi-header"><span class="kpi-title">Present</span><div class="kpi-icon-pill green"><svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><polyline points="20 6 9 17 4 12"/></svg></div></div><div class="kpi-big-num">${presentCnt}</div><div class="kpi-split-bar"><span>On ${fmtDateShort(attDate)}</span></div></div>
        <div class="kpi-main-card clickable" data-action="hrms-att-kpi" data-value="On Leave" title="Click to open as form (view mode, no redirect)"><div class="kpi-header"><span class="kpi-title">On Leave</span><div class="kpi-icon-pill amber"><svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><rect x="3" y="4" width="18" height="18" rx="2"/><line x1="3" y1="10" x2="21" y2="10"/></svg></div></div><div class="kpi-big-num">${leaveCnt}</div><div class="kpi-split-bar"><span>Approved leave records</span></div></div>
        <div class="kpi-main-card clickable" data-action="hrms-att-kpi" data-value="Absent" title="Click to open as form (view mode, no redirect)"><div class="kpi-header"><span class="kpi-title">Absent</span><div class="kpi-icon-pill red"><svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><line x1="18" y1="6" x2="6" y2="18"/><line x1="6" y1="6" x2="18" y2="18"/></svg></div></div><div class="kpi-big-num">${absentCnt}</div><div class="kpi-split-bar"><span>Unplanned absences</span></div></div>
        <div class="kpi-main-card clickable" data-action="hrms-att-kpi" data-value="Late Arrivals" title="Click to open as form (view mode, no redirect)"><div class="kpi-header"><span class="kpi-title">Late Arrivals</span><div class="kpi-icon-pill blue"><svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><circle cx="12" cy="12" r="10"/><polyline points="12 6 12 12 16 14"/></svg></div></div><div class="kpi-big-num">${lateCnt}</div><div class="kpi-split-bar"><span>&gt;15 mins past shift start</span></div></div>
      </div>

      <div class="hrms-tabs-bar">
        <button type="button" class="hrms-tab-btn ${attTab === 'daily' ? 'active' : ''}" data-action="hrms-att-tab" data-value="daily">Daily Attendance</button>
        <button type="button" class="hrms-tab-btn ${attTab === 'monthly' ? 'active' : ''}" data-action="hrms-att-tab" data-value="monthly">Monthly View</button>
        <button type="button" class="hrms-tab-btn ${attTab === 'leaves' ? 'active' : ''}" data-action="hrms-att-tab" data-value="leaves">Leave Requests (${leaveList().filter(l => l.status === 'Pending').length} pending)</button>
        <button type="button" class="hrms-tab-btn ${attTab === 'reports' ? 'active' : ''}" data-action="hrms-att-tab" data-value="reports">Attendance Reports</button>
      </div>

      ${bodyHtml}
    `;
  }

  // ===========================================================================
  // C. DUTY & SHIFT SCHEDULING VIEW
  // ===========================================================================
  function viewHrmsScheduling() {
    const acc = access();
    const mgr = acc.isManager;
    const all = emps();
    const activeEmps = all.filter(e => e.status !== 'Inactive');
    const filteredEmps = activeEmps.filter(e => {
      if (schedDeptFilter !== 'All' && e.department !== schedDeptFilter) return false;
      if (schedTab === 'therapist') {
        const txt = `${e.department} ${e.designation}`.toLowerCase();
        return txt.includes('therap') || txt.includes('rehab') || txt.includes('clinical') || txt.includes('doctor');
      }
      return true;
    });

    const weekDates = Array.from({ length: 7 }, (_, i) => addDaysIso(schedWeekStart, i));
    const weekStartLbl = fmtDayHead(weekDates[0]).dm;
    const weekEndLbl = fmtDayHead(weekDates[6]).dm;

    const allShifts = shiftList();
    const shiftLookup = {};
    allShifts.forEach(sh => { shiftLookup[`${sh.employee_id}|${sh.date}`] = sh; });

    const todayStr = C.today();
    const weekShiftCount = allShifts.filter(sh => weekDates.includes(sh.date) && sh.status !== 'Off' && sh.status !== 'Cancelled').length;
    const onLeaveCnt = activeEmps.filter(e => e.status === 'On Leave' || shiftLookup[`${e.id}|${todayStr}`]?.status === 'On Leave').length;
    const unassignedToday = activeEmps.filter(e => e.status === 'Active' && !shiftLookup[`${e.id}|${todayStr}`]).length;

    const todayRoster = activeEmps.map(e => ({ emp: e, sh: shiftLookup[`${e.id}|${todayStr}`] })).filter(x => x.sh && x.sh.status !== 'Off');

    let mainTableHtml = '';
    if (schedTab === 'monthly') {
      const [yy, mm] = schedMonth.split('-').map(Number);
      const totalDays = new Date(yy, mm, 0).getDate();
      const dayNums = Array.from({ length: totalDays }, (_, i) => i + 1);
      mainTableHtml = `
        <div class="hrms-toolbar">
          <div class="hrms-toolbar-group">
            <label style="font-size:13px;font-weight:600;">Roster Month:</label>
            <input type="month" id="hrms-sched-month" class="hrms-input" value="${esc(schedMonth)}">
          </div>
          <span style="font-size:12px;color:var(--text-secondary);">Click any day cell to assign or edit duty shift (patient bookings remain in Hospital Scheduling).</span>
        </div>
        <div class="hrms-card" style="padding:0;overflow:hidden;">
          <div class="dir-table-wrap">
            <table class="dir-table" style="font-size:12px;">
              <thead>
                <tr>
                  <th style="min-width:165px;">Employee</th>
                  ${dayNums.map(d => `<th style="padding:6px 3px;text-align:center;min-width:28px;">${d}</th>`).join('')}
                </tr>
              </thead>
              <tbody>
                ${filteredEmps.map(e => `
                  <tr>
                    <td><b>${esc(e.name)}</b><div style="font-size:11px;color:var(--text-secondary);">${esc(e.designation)}</div></td>
                    ${dayNums.map(d => {
                      const ds = `${schedMonth}-${String(d).padStart(2, '0')}`;
                      const sh = shiftLookup[`${e.id}|${ds}`];
                      const code = sh ? (sh.status === 'On Leave' ? 'OL' : (sh.shift_code === 'Custom' ? 'CU' : sh.shift_code)) : '·';
                      const cls = !sh ? 'NONE' : (sh.status === 'On Leave' ? 'OL' : (sh.shift_code === 'Off' ? 'NONE' : (sh.shift_code === 'A' ? 'P' : 'HD')));
                      return `<td style="padding:3px 2px;text-align:center;"><button type="button" class="hrms-cal-cell ${cls}" ${mgr ? `data-action="hrms-shift-cell" data-emp="${e.id}" data-date="${ds}"` : ''} title="${esc(e.name)} (${ds}): ${sh ? sh.shift_label : 'Unassigned'}">${esc(code)}</button></td>`;
                    }).join('')}
                  </tr>
                `).join('')}
              </tbody>
            </table>
          </div>
        </div>
      `;
    } else if (schedTab === 'availability') {
      mainTableHtml = `
        <div class="hrms-card" style="padding:0;overflow:hidden;">
          <div class="dir-table-wrap">
            <table class="dir-table">
              <thead>
                <tr>
                  <th>Employee</th>
                  <th>Department</th>
                  <th>Status</th>
                  <th>Weekly Off</th>
                  <th>Today's Duty Shift</th>
                  <th style="text-align:right;">Quick Actions</th>
                </tr>
              </thead>
              <tbody>
                ${all.map(e => {
                  const sh = shiftLookup[`${e.id}|${todayStr}`];
                  return `
                    <tr>
                      <td><b>${esc(e.name)}</b><div style="font-size:11.5px;color:var(--text-secondary);">${esc(e.designation)}</div></td>
                      <td>${esc(e.department)}</td>
                      <td><span class="hrms-badge ${statusClass(e.status)}">${esc(e.status)}</span></td>
                      <td>${esc(e.weekly_off || 'Sunday')}</td>
                      <td>${sh ? `<span class="hrms-badge shift-a">${esc(sh.shift_label)}</span>` : '<span style="color:var(--text-secondary);font-size:12.5px;">Unassigned today</span>'}</td>
                      <td style="text-align:right;">
                        ${mgr ? (e.status === 'Inactive' ? '<span style="font-size:12px;color:#b91c1c;">Inactive (Blocked)</span>' : `<button type="button" class="small light" data-action="hrms-shift-cell" data-emp="${e.id}" data-date="${todayStr}">Assign Today</button>`) : ''}
                      </td>
                    </tr>
                  `;
                }).join('')}
              </tbody>
            </table>
          </div>
        </div>
      `;
    } else {
      mainTableHtml = `
        <div class="hrms-split-layout">
          <div class="hrms-card" style="padding:0;overflow:hidden;">
            <div class="dir-table-wrap">
              <table class="dir-table">
                <thead>
                  <tr>
                    <th style="min-width:170px;">Employee</th>
                    ${weekDates.map(d => {
                      const hd = fmtDayHead(d);
                      return `<th style="text-align:center;min-width:96px;${d === todayStr ? 'background:#EAF4EC;' : ''}"><div>${hd.wd}</div><small style="font-weight:500;color:var(--text-secondary);">${hd.dm}</small></th>`;
                    }).join('')}
                  </tr>
                </thead>
                <tbody>
                  ${filteredEmps.map(e => `
                    <tr>
                      <td>
                        <div style="display:flex;flex-direction:column;gap:2px;">
                          <b style="font-size:13px;color:#0f172a;">${esc(e.name)}</b>
                          <div style="font-size:11px;color:var(--text-secondary);">${esc(e.designation)}</div>
                        </div>
                      </td>
                      ${weekDates.map(d => {
                        const sh = shiftLookup[`${e.id}|${d}`];
                        let cls = 'shift-empty';
                        let topTxt = '+';
                        let subTxt = mgr ? 'Assign' : '—';
                        if (sh) {
                          if (sh.status === 'On Leave') { cls = 'shift-leave'; topTxt = 'On Leave'; subTxt = 'Adjusted'; }
                          else if (sh.shift_code === 'Off' || sh.status === 'Off') { cls = 'shift-off'; topTxt = 'Off'; subTxt = 'Weekly Off'; }
                          else {
                            cls = sh.shift_code === 'B' ? 'shift-b' : ((sh.shift_code === 'C' || sh.shift_code === 'Custom') ? 'shift-c' : 'shift-a');
                            topTxt = sh.shift_code === 'Custom' ? 'Custom' : `Shift ${sh.shift_code}`;
                            subTxt = `${fmtTime12h(sh.start_time).replace(':00 ', '')}–${fmtTime12h(sh.end_time).replace(':00 ', '')}`;
                          }
                        }
                        return `
                          <td style="padding:6px 4px;">
                            <button type="button" class="hrms-shift-cell ${cls}" ${mgr ? `data-action="hrms-shift-cell" data-emp="${e.id}" data-date="${d}"` : ''}>
                              <strong>${esc(topTxt)}</strong>
                              <span style="font-size:10.5px;">${esc(subTxt)}</span>
                            </button>
                          </td>
                        `;
                      }).join('')}
                    </tr>
                  `).join('')}
                  ${filteredEmps.length === 0 ? (activeEmps.length === 0 ? `
                    <tr>
                      <td colspan="8" style="text-align:center;padding:48px 16px;color:var(--text-secondary);">
                        <div style="font-size:32px;margin-bottom:8px;">📋</div>
                        <div style="font-size:15px;font-weight:700;color:var(--text-primary);margin-bottom:6px;">No Active Staff for Scheduling</div>
                        <div style="font-size:12.5px;color:var(--text-secondary);margin-bottom:14px;max-width:440px;margin-inline:auto;line-height:1.5;">Add employee profiles to configure weekly duty rosters, morning/evening shifts, and weekly offs.</div>
                        ${mgr ? `<button type="button" class="btn-primary" data-action="hrms-add-emp" style="display:inline-flex;padding:7px 18px;font-size:13px;font-weight:600;">+ Add First Employee</button>` : ''}
                      </td>
                    </tr>
                  ` : `<tr><td colspan="8" style="text-align:center;padding:36px;color:var(--text-secondary);">No active staff match the selected department filter.</td></tr>`) : ''}
                </tbody>
              </table>
            </div>
          </div>

          <div style="display:flex;flex-direction:column;gap:16px;">
            ${mgr ? `
              <div class="hrms-card">
                <h3 style="margin:0 0 12px;font-size:15px;">Quick Actions</h3>
                <div style="display:flex;flex-direction:column;gap:8px;">
                  <button type="button" class="hrms-quick-link" data-action="hrms-open-shift-modal" data-value="bulk"><span>Create Weekly Roster</span><span>›</span></button>
                  <button type="button" class="hrms-quick-link" data-action="hrms-open-shift-modal" data-value="single"><span>Assign Employee Shift</span><span>›</span></button>
                  <button type="button" class="hrms-quick-link" data-action="hrms-open-shift-modal" data-value="off"><span>Mark Weekly Off</span><span>›</span></button>
                </div>
              </div>
            ` : ''}
            <div class="hrms-card">
              <div style="margin-bottom:12px;">
                <h3 style="margin:0 0 2px;font-size:15px;">Today's Duty Schedule</h3>
                <span style="font-size:12px;color:var(--text-secondary);">${fmtDateShort(todayStr)}</span>
              </div>
              <div style="display:flex;flex-direction:column;gap:8px;">
                ${todayRoster.map(({ emp, sh }) => `
                  <div style="padding:9px 12px;border-radius:8px;border-left:3.5px solid var(--primary);background:#F8FBF9;">
                    <div style="font-weight:700;font-size:13px;color:var(--text-primary);">${esc(emp.name)}</div>
                    <div style="font-size:11.5px;color:var(--text-secondary);">${esc(sh.shift_label)}${sh.duty_area ? ' · ' + esc(sh.duty_area) : ''}</div>
                  </div>
                `).join('')}
                ${todayRoster.length === 0 ? `<div style="font-size:12.5px;color:var(--text-secondary);padding:12px 0;">No duty shifts assigned for today yet.</div>` : ''}
              </div>
            </div>
          </div>
        </div>
      `;
    }

    return `
      <div class="breadcrumb-nav">HRMS <span>/</span> <b>Shift Scheduling &amp; Duty Roster</b></div>

      <div class="dash-banner">
        <div class="dash-title-wrap">
          <h1 class="dash-h1">Employee Shift Scheduling</h1>
          <div class="dash-date">Plan staff duty shifts, morning/evening rosters and weekly offs (Patient appointments stay in Hospital Scheduling)</div>
        </div>
        <div class="dash-controls">
          <button type="button" class="light small" data-action="hrms-week-prev">‹</button>
          <span style="font-size:13px;font-weight:600;padding:6px 10px;background:#fff;border:1px solid var(--border);border-radius:8px;">${esc(weekStartLbl)} – ${esc(weekEndLbl)}</span>
          <button type="button" class="light small" data-action="hrms-week-next">›</button>
          <select id="hrms-sched-dept" class="hrms-select">
            <option value="All" ${schedDeptFilter === 'All' ? 'selected' : ''}>All Departments</option>
            ${deptsFromData().map(d => `<option value="${esc(d)}" ${schedDeptFilter === d ? 'selected' : ''}>${esc(d)}</option>`).join('')}
          </select>
          ${mgr ? `<button type="button" class="btn-primary" data-action="hrms-open-shift-modal" data-value="single">+ Assign Shift</button>` : ''}
        </div>
      </div>

      <div class="kpi-four-grid" style="margin-bottom:18px;">
        <div class="kpi-main-card"><div class="kpi-header"><span class="kpi-title">Active Staff</span><div class="kpi-icon-pill green"><svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><path d="M17 21v-2a4 4 0 0 0-4-4H5a4 4 0 0 0-4 4v2"/><circle cx="9" cy="7" r="4"/></svg></div></div><div class="kpi-big-num">${activeEmps.length}</div><div class="kpi-split-bar"><span>Eligible for duty roster</span></div></div>
        <div class="kpi-main-card"><div class="kpi-header"><span class="kpi-title">Scheduled Shifts</span><div class="kpi-icon-pill green"><svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><rect x="3" y="4" width="18" height="18" rx="2"/><line x1="3" y1="10" x2="21" y2="10"/></svg></div></div><div class="kpi-big-num">${weekShiftCount}</div><div class="kpi-split-bar"><span>This selected week</span></div></div>
        <div class="kpi-main-card"><div class="kpi-header"><span class="kpi-title">On Leave</span><div class="kpi-icon-pill amber"><svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><circle cx="12" cy="12" r="10"/><line x1="12" y1="8" x2="12" y2="12"/></svg></div></div><div class="kpi-big-num">${onLeaveCnt}</div><div class="kpi-split-bar"><span>Auto-adjusted from leaves</span></div></div>
        <div class="kpi-main-card"><div class="kpi-header"><span class="kpi-title">Unassigned Today</span><div class="kpi-icon-pill red"><svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><path d="M10.29 3.86L1.82 18a2 2 0 0 0 1.71 3h16.94a2 2 0 0 0 1.71-3L13.71 3.86a2 2 0 0 0-3.42 0z"/></svg></div></div><div class="kpi-big-num">${unassignedToday}</div><div class="kpi-split-bar"><span>Active staff without shift today</span></div></div>
      </div>

      <div class="hrms-tabs-bar">
        <button type="button" class="hrms-tab-btn ${schedTab === 'weekly' ? 'active' : ''}" data-action="hrms-sched-tab" data-value="weekly">Shift Schedule (Week)</button>
        <button type="button" class="hrms-tab-btn ${schedTab === 'monthly' ? 'active' : ''}" data-action="hrms-sched-tab" data-value="monthly">Monthly Roster</button>
        <button type="button" class="hrms-tab-btn ${schedTab === 'therapist' ? 'active' : ''}" data-action="hrms-sched-tab" data-value="therapist">Therapist Duty Schedule</button>
        <button type="button" class="hrms-tab-btn ${schedTab === 'availability' ? 'active' : ''}" data-action="hrms-sched-tab" data-value="availability">Weekly Off &amp; Availability</button>
      </div>

      ${mainTableHtml}
    `;
  }

  // ===========================================================================
  // D. PAYROLL VIEW (INR ₹ & CONFIGURABLE DEDUCTIONS)
  // ===========================================================================
  function viewHrmsPayroll() {
    const acc = access();
    const isPay = acc.isPayroll;
    const allEmps = emps();
    const allPayroll = payrollList();

    // Ordinary staff (non-payroll) ONLY see their own payslips
    if (!isPay) {
      const myEmp = empById(acc.myEmployeeId);
      const myPayslips = allPayroll.filter(p => p.employee_id === acc.myEmployeeId);
      const processedSlips = myPayslips.filter(p => p.status === 'Processed');
      return `
        <div class="breadcrumb-nav">HRMS <span>/</span> <b>My Payslips</b></div>
        <div class="dash-banner">
          <div class="dash-title-wrap">
            <h1 class="dash-h1">My Compensation &amp; Payslips</h1>
            <div class="dash-date">${myEmp ? `${esc(myEmp.name)} · ${esc(myEmp.emp_code)} · ${esc(myEmp.department)}` : 'Personal compensation summary'}</div>
          </div>
        </div>
        ${myEmp ? `
          <div class="kpi-four-grid" style="margin-bottom:18px;">
            <div class="kpi-main-card"><div class="kpi-header"><span class="kpi-title">Basic Salary</span></div><div class="kpi-big-num">${inr(myEmp.basic_salary)}</div></div>
            <div class="kpi-main-card"><div class="kpi-header"><span class="kpi-title">Allowances</span></div><div class="kpi-big-num">${inr(myEmp.allowances)}</div></div>
            <div class="kpi-main-card"><div class="kpi-header"><span class="kpi-title">Configured Deductions</span></div><div class="kpi-big-num">${inr(myEmp.default_deductions)}</div></div>
            <div class="kpi-main-card"><div class="kpi-header"><span class="kpi-title">Processed Payslips</span></div><div class="kpi-big-num">${processedSlips.length}</div></div>
          </div>
        ` : ''}
        <div class="hrms-card" style="padding:0;overflow:hidden;">
          <div class="dir-table-wrap">
            <table class="dir-table">
              <thead>
                <tr><th>Month</th><th>Working / Present</th><th>Basic (₹)</th><th>Allowances (₹)</th><th>Deductions (₹)</th><th>Net Pay (₹)</th><th>Status</th><th style="text-align:right;">Payslip</th></tr>
              </thead>
              <tbody>
                ${myPayslips.map(p => `
                  <tr>
                    <td><b>${esc(p.month)}</b></td>
                    <td>${p.working_days} / ${p.present_days}</td>
                    <td>${inr(p.basic_salary)}</td>
                    <td>${inr(p.allowances)}</td>
                    <td>${inr(p.deductions)}</td>
                    <td><b>${inr(p.net_salary)}</b></td>
                    <td><span class="hrms-badge ${statusClass(p.status)}">${esc(p.status)}</span></td>
                    <td style="text-align:right;"><button type="button" class="small light" data-action="hrms-view-payslip" data-value="${p.id}">View Payslip</button></td>
                  </tr>
                `).join('')}
                ${myPayslips.length === 0 ? `<tr><td colspan="8" style="text-align:center;padding:36px;color:var(--text-secondary);">No payslips generated for your account yet.</td></tr>` : ''}
              </tbody>
            </table>
          </div>
        </div>
      `;
    }

    // Admin / Accounts Full Payroll View
    const monthRows = allPayroll.filter(p => p.month === payMonth).filter(p => {
      const e = empById(p.employee_id);
      if (payDeptFilter !== 'All' && e?.department !== payDeptFilter) return false;
      if (payStatusFilter !== 'All' && p.status !== payStatusFilter) return false;
      return true;
    });
    const procCount = monthRows.filter(p => p.status === 'Processed').length;
    const pendCount = monthRows.filter(p => p.status === 'Pending').length;
    const totalNet = monthRows.reduce((n, p) => n + Number(p.net_salary || 0), 0);

    let tabHtml = '';
    if (payTab === 'structure' || payTab === 'components') {
      const structEmps = allEmps.filter(e => payDeptFilter === 'All' || e.department === payDeptFilter);
      tabHtml = `
        <div class="hrms-card" style="padding:0;overflow:hidden;">
          <div class="dir-table-wrap">
            <table class="dir-table">
              <thead>
                <tr>
                  <th>Emp ID</th>
                  <th>Employee Name</th>
                  <th>Department</th>
                  <th>Basic Salary (₹)</th>
                  <th>Allowances (₹)</th>
                  <th>Configurable Deductions (₹)</th>
                  <th>Est. Monthly Net (₹)</th>
                  <th style="text-align:right;">Actions</th>
                </tr>
              </thead>
              <tbody>
                ${structEmps.map(e => {
                  const estNet = Math.max(0, Number(e.basic_salary || 0) + Number(e.allowances || 0) - Number(e.default_deductions || 0));
                  const dedItems = (e.salary_components?.deduction_items || []);
                  return `
                    <tr>
                      <td style="font-family:monospace;">${esc(e.emp_code)}</td>
                      <td><b>${esc(e.name)}</b><div style="font-size:11.5px;color:var(--text-secondary);">${esc(e.designation)}</div></td>
                      <td>${esc(e.department)}</td>
                      <td>${inr(e.basic_salary)}</td>
                      <td>${inr(e.allowances)}</td>
                      <td>${inr(e.default_deductions)}${dedItems.length ? `<div style="font-size:11px;color:var(--text-secondary);">${dedItems.map(d => esc(d.label)).join(', ')}</div>` : ''}</td>
                      <td><b>${inr(estNet)}</b></td>
                      <td style="text-align:right;"><button type="button" class="small btn-outline-primary" data-action="hrms-edit-salary" data-value="${e.id}">Configure Salary</button></td>
                    </tr>
                  `;
                }).join('')}
              </tbody>
            </table>
          </div>
        </div>
      `;
    } else if (payTab === 'reports') {
      const histMonths = {};
      allPayroll.forEach(p => {
        if (!histMonths[p.month]) histMonths[p.month] = { count: 0, processed: 0, gross: 0, ded: 0, net: 0 };
        histMonths[p.month].count++;
        if (p.status === 'Processed') histMonths[p.month].processed++;
        histMonths[p.month].gross += Number(p.gross_salary || 0);
        histMonths[p.month].ded += Number(p.deductions || 0);
        histMonths[p.month].net += Number(p.net_salary || 0);
      });
      tabHtml = `
        <div class="hrms-card" style="padding:0;overflow:hidden;">
          <div class="dir-table-wrap">
            <table class="dir-table">
              <thead><tr><th>Payroll Month</th><th>Staff Count</th><th>Processed</th><th>Total Gross (₹)</th><th>Total Deductions (₹)</th><th>Total Net Payout (₹)</th></tr></thead>
              <tbody>
                ${Object.entries(histMonths).sort((a, b) => b[0].localeCompare(a[0])).map(([m, stM]) => `
                  <tr>
                    <td><b>${esc(m)}</b></td>
                    <td>${stM.count}</td>
                    <td>${stM.processed} / ${stM.count}</td>
                    <td>${inr(stM.gross)}</td>
                    <td>${inr(stM.ded)}</td>
                    <td><b style="color:var(--primary);">${inr(stM.net)}</b></td>
                  </tr>
                `).join('')}
                ${Object.keys(histMonths).length === 0 ? `<tr><td colspan="6" style="text-align:center;padding:36px;color:var(--text-secondary);">No payroll history recorded yet. Generate payroll for a month to start.</td></tr>` : ''}
              </tbody>
            </table>
          </div>
        </div>
      `;
    } else {
      tabHtml = `
        <div class="hrms-card" style="padding:0;overflow:hidden;">
          <div class="dir-table-wrap">
            <table class="dir-table">
              <thead>
                <tr>
                  <th>Emp ID</th>
                  <th>Employee Name</th>
                  <th>Department</th>
                  <th>Present / Absent</th>
                  <th>Basic (₹)</th>
                  <th>Allowances (₹)</th>
                  <th>Deductions (₹)</th>
                  <th>Net Salary (₹)</th>
                  <th>Status</th>
                  <th style="text-align:right;">Actions</th>
                </tr>
              </thead>
              <tbody>
                ${monthRows.map(p => {
                  const emp = empById(p.employee_id);
                  return `
                    <tr>
                      <td style="font-family:monospace;">${esc(emp?.emp_code || '—')}</td>
                      <td><b>${esc(emp?.name || 'Employee')}</b></td>
                      <td>${esc(emp?.department || '—')}</td>
                      <td>${p.present_days} P · ${p.leave_days} L · <span style="${p.absent_days ? 'color:#b91c1c;font-weight:600;' : ''}">${p.absent_days} A</span></td>
                      <td>${inr(p.basic_salary)}</td>
                      <td>${inr(p.allowances)}</td>
                      <td>${inr(p.deductions)}${p.attendance_deduction > 0 ? `<div style="font-size:11px;color:#b91c1c;">incl. ${inr(p.attendance_deduction)} att.</div>` : ''}</td>
                      <td><b>${inr(p.net_salary)}</b></td>
                      <td><span class="hrms-badge ${statusClass(p.status)}">${esc(p.status)}</span></td>
                      <td style="text-align:right;">
                        <div style="display:inline-flex;gap:6px;">
                          <button type="button" class="small light" data-action="hrms-view-payslip" data-value="${p.id}">Payslip</button>
                          <button type="button" class="small light" data-action="hrms-edit-payroll" data-value="${p.id}">Edit</button>
                          ${p.status === 'Pending' ? `<button type="button" class="small primary" data-action="hrms-process-one" data-value="${p.id}">Process</button>` : ''}
                        </div>
                      </td>
                    </tr>
                  `;
                }).join('')}
                ${monthRows.length === 0 ? `
                  <tr><td colspan="10" style="text-align:center;padding:42px;color:var(--text-secondary);">No payroll generated for <b>${esc(payMonth)}</b> yet. Click <b>Calculate Payroll</b> above to calculate attendance-adjusted salaries.</td></tr>
                ` : ''}
              </tbody>
            </table>
          </div>
        </div>
      `;
    }

    return `
      <div class="breadcrumb-nav">HRMS <span>/</span> <b>Payroll</b></div>

      <div class="dash-banner">
        <div class="dash-title-wrap">
          <h1 class="dash-h1">Payroll Management</h1>
          <div class="dash-date">Configure employee salaries in INR (₹), flexible deductions, attendance adjustments and payslips</div>
        </div>
        <div class="dash-controls">
          <input type="month" id="hrms-pay-month" class="hrms-input" value="${esc(payMonth)}">
          <select id="hrms-pay-dept" class="hrms-select">
            <option value="All" ${payDeptFilter === 'All' ? 'selected' : ''}>All Departments</option>
            ${deptsFromData().map(d => `<option value="${esc(d)}" ${payDeptFilter === d ? 'selected' : ''}>${esc(d)}</option>`).join('')}
          </select>
          <select id="hrms-pay-status" class="hrms-select">
            <option value="All" ${payStatusFilter === 'All' ? 'selected' : ''}>All Status</option>
            <option value="Pending" ${payStatusFilter === 'Pending' ? 'selected' : ''}>Pending</option>
            <option value="Processed" ${payStatusFilter === 'Processed' ? 'selected' : ''}>Processed</option>
            <option value="On Hold" ${payStatusFilter === 'On Hold' ? 'selected' : ''}>On Hold</option>
          </select>
          <button type="button" class="btn-outline-primary" data-action="hrms-export-payroll">Export CSV</button>
          <button type="button" class="btn-outline-primary" data-action="hrms-generate-payroll">Calculate Payroll</button>
          ${pendCount > 0 ? `<button type="button" class="btn-primary" data-action="hrms-process-all-payroll">Process Pending (${pendCount})</button>` : ''}
        </div>
      </div>

      <div class="kpi-four-grid" style="margin-bottom:18px;">
        <div class="kpi-main-card"><div class="kpi-header"><span class="kpi-title">Active Workforce</span></div><div class="kpi-big-num">${allEmps.filter(e => e.status !== 'Inactive').length}</div><div class="kpi-split-bar"><span>Eligible for payroll</span></div></div>
        <div class="kpi-main-card"><div class="kpi-header"><span class="kpi-title">Processed</span></div><div class="kpi-big-num">${procCount}</div><div class="kpi-split-bar"><span style="color:var(--primary);font-weight:600;">For ${esc(payMonth)}</span></div></div>
        <div class="kpi-main-card"><div class="kpi-header"><span class="kpi-title">Pending</span></div><div class="kpi-big-num">${pendCount}</div><div class="kpi-split-bar"><span>Awaiting approval</span></div></div>
        <div class="kpi-main-card"><div class="kpi-header"><span class="kpi-title">Total Net Payout</span></div><div class="kpi-big-num">${inr(totalNet)}</div><div class="kpi-split-bar"><span>Calculated INR payout</span></div></div>
      </div>

      <div class="hrms-tabs-bar">
        <button type="button" class="hrms-tab-btn ${payTab === 'run' ? 'active' : ''}" data-action="hrms-pay-tab" data-value="run">Payroll Run</button>
        <button type="button" class="hrms-tab-btn ${payTab === 'structure' ? 'active' : ''}" data-action="hrms-pay-tab" data-value="structure">Salary Structure</button>
        <button type="button" class="hrms-tab-btn ${payTab === 'components' ? 'active' : ''}" data-action="hrms-pay-tab" data-value="components">Allowances &amp; Deductions</button>
        <button type="button" class="hrms-tab-btn ${payTab === 'payslips' ? 'active' : ''}" data-action="hrms-pay-tab" data-value="payslips">Payslips</button>
        <button type="button" class="hrms-tab-btn ${payTab === 'reports' ? 'active' : ''}" data-action="hrms-pay-tab" data-value="reports">Payroll History</button>
      </div>

      ${tabHtml}
    `;
  }

  // ===========================================================================
  // E. PERFORMANCE MANAGEMENT VIEW
  // ===========================================================================
  function viewHrmsPerformance() {
    const acc = access();
    const mgr = acc.isManager;
    const all = perfList().filter(p => {
      const emp = empById(p.employee_id);
      if (perfDeptFilter !== 'All' && emp?.department !== perfDeptFilter) return false;
      if (perfCycleFilter !== 'All' && p.review_period !== perfCycleFilter) return false;
      return true;
    });

    const cycles = Array.from(new Set(['Jan - Jun 2026', 'Jul - Dec 2026'].concat(perfList().map(p => p.review_period))));
    const completedCnt = all.filter(p => p.status === 'Completed').length;
    const inProgCnt = all.filter(p => p.status === 'In Progress').length;
    const goalsCnt = all.reduce((n, p) => n + ((p.goals && p.goals.length) ? p.goals.length : (p.goal_title ? 1 : 0)), 0);

    // Band counts
    const bandCounts = {
      'Exceeds Expectation': all.filter(p => p.outcome_band === 'Exceeds Expectation').length,
      'Meets Expectation': all.filter(p => p.outcome_band === 'Meets Expectation').length,
      'Needs Improvement': all.filter(p => p.outcome_band === 'Needs Improvement').length,
      'In Progress': all.filter(p => p.outcome_band === 'In Progress' || !p.outcome_band).length,
    };
    const totalReviews = Math.max(1, all.length);

    // Dept avg ratings
    const deptRatings = {};
    all.forEach(p => {
      if (!p.rating_float) return;
      const d = empById(p.employee_id)?.department || 'General';
      if (!deptRatings[d]) deptRatings[d] = { sum: 0, count: 0 };
      deptRatings[d].sum += Number(p.rating_float || 0);
      deptRatings[d].count++;
    });

    let bodyHtml = '';
    if (perfTab === 'overview') {
      bodyHtml = `
        <div class="hrms-two-col" style="margin-bottom:18px;">
          <div class="hrms-card">
            <h3 style="margin:0 0 14px;font-size:15px;">Performance Status Distribution</h3>
            <div style="display:flex;flex-direction:column;gap:12px;">
              ${[
                ['Exceeds Expectation', '#12877F'],
                ['Meets Expectation', '#0EA5E9'],
                ['Needs Improvement', '#F59E0B'],
                ['In Progress', '#94A3B8'],
              ].map(([lbl, col]) => {
                const cnt = bandCounts[lbl] || 0;
                const pct = all.length ? Math.round((cnt / totalReviews) * 100) : 0;
                return `
                  <div style="display:flex;align-items:center;gap:12px;">
                    <span style="width:140px;font-size:12.5px;font-weight:600;color:var(--text-primary);">${lbl}</span>
                    <div class="hrms-prog-track"><div class="hrms-prog-fill" style="width:${pct}%;background:${col};"></div></div>
                    <span style="min-width:65px;text-align:right;font-size:12.5px;font-weight:600;color:var(--text-secondary);">${cnt} (${pct}%)</span>
                  </div>
                `;
              }).join('')}
            </div>
          </div>

          <div class="hrms-card">
            <h3 style="margin:0 0 14px;font-size:15px;">Department Performance (Avg. Rating)</h3>
            <div style="display:flex;flex-direction:column;gap:12px;">
              ${Object.entries(deptRatings).map(([d, stD]) => {
                const avg = (stD.sum / stD.count).toFixed(1);
                const pct = Math.min(100, Math.round((avg / 5) * 100));
                return `
                  <div style="display:flex;align-items:center;gap:12px;">
                    <span style="width:140px;font-size:12.5px;font-weight:600;">${esc(d)}</span>
                    <div class="hrms-prog-track"><div class="hrms-prog-fill" style="width:${pct}%;"></div></div>
                    <span style="min-width:45px;text-align:right;font-weight:700;color:var(--primary);">${avg} ★</span>
                  </div>
                `;
              }).join('')}
              ${Object.keys(deptRatings).length === 0 ? `<div style="font-size:13px;color:var(--text-secondary);padding:16px 0;">Record rated performance reviews to populate department averages.</div>` : ''}
            </div>
          </div>
        </div>
      `;
    }

    const reviewsTable = `
      <div class="hrms-split-layout">
        <div class="hrms-card" style="padding:0;overflow:hidden;">
          <div style="padding:14px 18px;border-bottom:1px solid var(--border);display:flex;justify-content:space-between;align-items:center;">
            <strong style="font-size:14.5px;">${perfTab === 'goals' ? 'Goals & Objectives' : (perfTab === 'feedback' ? 'Manager Feedback Log' : 'Employee Performance Reviews & Appraisals')}</strong>
            ${perfTab === 'reports' ? `<button type="button" class="small btn-outline-primary" data-action="hrms-export-perf">Export CSV</button>` : ''}
          </div>
          <div class="dir-table-wrap">
            <table class="dir-table">
              <thead>
                <tr>
                  <th>Employee</th>
                  <th>Department</th>
                  <th>Review Period</th>
                  <th>Goal / Focus</th>
                  <th>Rating</th>
                  <th>Status</th>
                  <th style="text-align:right;">Actions</th>
                </tr>
              </thead>
              <tbody>
                ${all.map(p => {
                  const emp = empById(p.employee_id);
                  return `
                    <tr>
                      <td><b>${esc(emp?.name || 'Employee')}</b><div style="font-size:11.5px;color:var(--text-secondary);">${esc(emp?.designation || '')}</div></td>
                      <td>${esc(emp?.department || '—')}</td>
                      <td>${esc(p.review_period)}</td>
                      <td>
                        <div style="font-weight:600;font-size:13px;">${esc(p.goal_title || 'Appraisal Review')}</div>
                        ${p.feedback ? `<div style="font-size:11.5px;color:var(--text-secondary);max-width:260px;overflow:hidden;text-overflow:ellipsis;white-space:nowrap;">${esc(p.feedback)}</div>` : ''}
                      </td>
                      <td><span class="hrms-badge ${p.rating_float >= 4 ? 'active' : 'leave'}">${p.rating_float ? p.rating_float.toFixed(1) + ' ★' : 'Pending'}</span></td>
                      <td><span class="hrms-badge ${statusClass(p.status)}">${esc(p.status)}</span></td>
                      <td style="text-align:right;">
                        <button type="button" class="small light" data-action="hrms-view-perf" data-value="${p.id}">${mgr ? 'Edit / Review' : 'View'}</button>
                      </td>
                    </tr>
                  `;
                }).join('')}
                ${all.length === 0 ? `<tr><td colspan="7" style="text-align:center;padding:36px;color:var(--text-secondary);">No performance reviews or goals recorded for this filter.</td></tr>` : ''}
              </tbody>
            </table>
          </div>
        </div>

        <div class="hrms-card">
          <h3 style="margin:0 0 12px;font-size:15px;">Quick Links</h3>
          <div style="display:flex;flex-direction:column;gap:8px;">
            ${mgr ? `<button type="button" class="hrms-quick-link" data-action="hrms-open-perf-modal"><span>Set Employee Goals &amp; Review</span><span>›</span></button>` : ''}
            <button type="button" class="hrms-quick-link" data-action="hrms-perf-tab" data-value="goals"><span>View Goals &amp; Objectives</span><span>›</span></button>
            <button type="button" class="hrms-quick-link" data-action="hrms-perf-tab" data-value="feedback"><span>Review Manager Feedback</span><span>›</span></button>
            <button type="button" class="hrms-quick-link" data-action="hrms-perf-tab" data-value="reports"><span>Performance Summary Report</span><span>›</span></button>
          </div>
        </div>
      </div>
    `;

    return `
      <div class="breadcrumb-nav">HRMS <span>/</span> <b>Performance Management</b></div>

      <div class="dash-banner">
        <div class="dash-title-wrap">
          <h1 class="dash-h1">Performance Management</h1>
          <div class="dash-date">Set clinical &amp; operational goals, record appraisals, manager feedback and ratings</div>
        </div>
        <div class="dash-controls">
          <select id="hrms-perf-cycle" class="hrms-select">
            <option value="All" ${perfCycleFilter === 'All' ? 'selected' : ''}>All Review Cycles</option>
            ${cycles.map(c => `<option value="${esc(c)}" ${perfCycleFilter === c ? 'selected' : ''}>${esc(c)}</option>`).join('')}
          </select>
          <select id="hrms-perf-dept" class="hrms-select">
            <option value="All" ${perfDeptFilter === 'All' ? 'selected' : ''}>All Departments</option>
            ${deptsFromData().map(d => `<option value="${esc(d)}" ${perfDeptFilter === d ? 'selected' : ''}>${esc(d)}</option>`).join('')}
          </select>
          ${mgr ? `<button type="button" class="btn-primary" data-action="hrms-open-perf-modal">+ Create Review</button>` : ''}
        </div>
      </div>

      <div class="kpi-four-grid" style="margin-bottom:18px;">
        <div class="kpi-main-card"><div class="kpi-header"><span class="kpi-title">Active Staff</span></div><div class="kpi-big-num">${emps().filter(e => e.status !== 'Inactive').length}</div><div class="kpi-split-bar"><span>Eligible staff</span></div></div>
        <div class="kpi-main-card"><div class="kpi-header"><span class="kpi-title">Goals Set</span></div><div class="kpi-big-num">${goalsCnt}</div><div class="kpi-split-bar"><span>Active role objectives</span></div></div>
        <div class="kpi-main-card"><div class="kpi-header"><span class="kpi-title">Reviews Completed</span></div><div class="kpi-big-num">${completedCnt}</div><div class="kpi-split-bar"><span>Finalised appraisals</span></div></div>
        <div class="kpi-main-card"><div class="kpi-header"><span class="kpi-title">In Progress</span></div><div class="kpi-big-num">${inProgCnt}</div><div class="kpi-split-bar"><span>Pending manager sign-off</span></div></div>
      </div>

      <div class="hrms-tabs-bar">
        <button type="button" class="hrms-tab-btn ${perfTab === 'overview' ? 'active' : ''}" data-action="hrms-perf-tab" data-value="overview">Overview</button>
        <button type="button" class="hrms-tab-btn ${perfTab === 'goals' ? 'active' : ''}" data-action="hrms-perf-tab" data-value="goals">Goals &amp; Objectives</button>
        <button type="button" class="hrms-tab-btn ${perfTab === 'reviews' ? 'active' : ''}" data-action="hrms-perf-tab" data-value="reviews">Reviews &amp; Appraisals</button>
        <button type="button" class="hrms-tab-btn ${perfTab === 'feedback' ? 'active' : ''}" data-action="hrms-perf-tab" data-value="feedback">Feedback</button>
        <button type="button" class="hrms-tab-btn ${perfTab === 'reports' ? 'active' : ''}" data-action="hrms-perf-tab" data-value="reports">Performance Reports</button>
      </div>

      ${bodyHtml}
      ${reviewsTable}
    `;
  }

  // ===========================================================================
  // MODALS: EMPLOYEE ADD/EDIT, PROFILE, ATTENDANCE, LEAVE, SHIFTS, SALARY, PAYSLIP
  // ===========================================================================
  function openEmployeeModal(empId = null) {
    const e = empId ? empById(empId) : null;
    const isPay = access().isPayroll;
    const staffUsers = (st()?.staff || []).filter(u => {
      const alreadyLinked = emps().some(other => other.user_id === u.id && other.id !== empId);
      return !alreadyLinked;
    });
    const body = `
      <div class="form-grid">
        <label>Full Name *<input name="name" value="${esc(e?.name || '')}" required placeholder="Enter full name"></label>
        <label>Department *
          <select name="department" required>
            <option value="" ${!e?.department ? 'selected disabled' : ''}>Select Department</option>
            ${deptsFromData().map(d => `<option value="${esc(d)}" ${e?.department === d ? 'selected' : ''}>${esc(d)}</option>`).join('')}
          </select>
        </label>
        <label>Designation *<input name="designation" value="${esc(e?.designation || '')}" required placeholder="Enter designation"></label>
        <label>Employment Type
          <select name="employment_type">
            <option value="" ${!e?.employment_type ? 'selected disabled' : ''}>Select Employment Type</option>
            ${['Full-time', 'Part-time', 'Contract', 'Visiting Consultant'].map(t => `<option value="${esc(t)}" ${e?.employment_type === t ? 'selected' : ''}>${esc(t)}</option>`).join('')}
          </select>
        </label>
        <label>Joining Date *<input type="date" name="join_date" value="${esc(e?.join_date || C.today())}" required></label>
        <label>Status
          <select name="status">
            ${['Active', 'On Leave', 'Inactive'].map(sOpt => `<option value="${esc(sOpt)}" ${(e?.status || 'Active') === sOpt ? 'selected' : ''}>${esc(sOpt)}</option>`).join('')}
          </select>
        </label>
        <label>Phone<input name="phone" value="${esc(e?.phone || '')}" placeholder="Enter 10-digit mobile"></label>
        <label>Email<input type="email" name="email" value="${esc(e?.email || '')}" placeholder="Enter email address"></label>
        <label>Weekly Off
          <select name="weekly_off">
            ${['Sunday', 'Saturday', 'Monday', 'Saturday, Sunday', 'Rotating Off'].map(w => `<option value="${esc(w)}" ${(e?.weekly_off || 'Sunday') === w ? 'selected' : ''}>${esc(w)}</option>`).join('')}
          </select>
        </label>
        <label>Link Staff Login Account (Optional)
          <select name="user_id">
            <option value="">-- No linked login --</option>
            ${staffUsers.map(u => `<option value="${esc(u.id)}" ${e?.user_id === u.id ? 'selected' : ''}>${esc(u.name)} (@${esc(u.username || u.role)})</option>`).join('')}
          </select>
        </label>
        <label class="wide">Qualifications &amp; Registration No.<input name="qualifications" value="${esc(e?.data?.qualifications || '')}" placeholder="Enter qualifications & reg no"></label>
        <label>Emergency Contact<input name="emergency_contact" value="${esc(e?.data?.emergency_contact || '')}" placeholder="Enter emergency contact name & phone"></label>
        <label>Address<input name="address" value="${esc(e?.data?.address || '')}" placeholder="Enter residential address"></label>
        ${isPay ? `
          <label>Basic Salary (₹ / month)<input type="number" min="0" step="1" name="basic_salary_inr" value="${e ? inrNum(e.basic_salary) : ''}" placeholder="Enter basic monthly salary"></label>
          <label>Total Allowances (₹ / month)<input type="number" min="0" step="1" name="allowances_inr" value="${e ? inrNum(e.allowances) : ''}" placeholder="Enter allowances"></label>
          <label>Default Deductions (₹ / month)<input type="number" min="0" step="1" name="deductions_inr" value="${e ? inrNum(e.default_deductions) : ''}" placeholder="Enter deductions"></label>
        ` : ''}
      </div>
      ${e ? `<input type="hidden" name="employee_id" value="${esc(e.id)}">` : ''}
    `;
    hrmsModal(e ? `Edit Employee · ${e.name}` : 'Add New Employee', e ? e.emp_code : 'NEW EMPLOYEE', body, e ? 'hrmsEmployeeUpdate' : 'hrmsEmployeeCreate', e ? 'Update Employee' : 'Create Employee', true);
  }

  function openEmployeeProfile(empId, initialTab = 'profile') {
    profileEmpId = empId;
    profileActiveTab = initialTab;
    const e = empById(empId);
    if (!e) return;
    const acc = access();
    const isSelf = (e.id === acc.myEmployeeId);
    const canSeePay = acc.isPayroll || isSelf;
    const empAtt = attList().filter(a => a.employee_id === e.id).sort((a, b) => b.date.localeCompare(a.date)).slice(0, 15);
    const empShifts = shiftList().filter(sh => sh.employee_id === e.id).sort((a, b) => b.date.localeCompare(a.date)).slice(0, 14);
    const empPays = payrollList().filter(p => p.employee_id === e.id).sort((a, b) => b.month.localeCompare(a.month));
    const empPerf = perfList().filter(p => p.employee_id === e.id);
    const docs = e.documents || [];

    const tabNav = `
      <div class="hrms-tabs-bar">
        <button type="button" class="hrms-tab-btn ${profileActiveTab === 'profile' ? 'active' : ''}" data-action="hrms-prof-tab" data-value="profile">Profile &amp; Contact</button>
        <button type="button" class="hrms-tab-btn ${profileActiveTab === 'att' ? 'active' : ''}" data-action="hrms-prof-tab" data-value="att">Attendance (${empAtt.length})</button>
        <button type="button" class="hrms-tab-btn ${profileActiveTab === 'shifts' ? 'active' : ''}" data-action="hrms-prof-tab" data-value="shifts">Shifts (${empShifts.length})</button>
        ${canSeePay ? `<button type="button" class="hrms-tab-btn ${profileActiveTab === 'pay' ? 'active' : ''}" data-action="hrms-prof-tab" data-value="pay">Salary &amp; Payslips</button>` : ''}
        ${(acc.isManager || isSelf) ? `<button type="button" class="hrms-tab-btn ${profileActiveTab === 'docs' ? 'active' : ''}" data-action="hrms-prof-tab" data-value="docs">Documents (${docs.length})</button>` : ''}
        <button type="button" class="hrms-tab-btn ${profileActiveTab === 'perf' ? 'active' : ''}" data-action="hrms-prof-tab" data-value="perf">Performance</button>
      </div>
    `;

    let tabBody = '';
    if (profileActiveTab === 'profile') {
      tabBody = `
        <div class="form-grid" style="background:#FAFCFB;padding:16px;border-radius:10px;border:1px solid var(--border);">
          <div><span class="wa-k">Employee ID</span><div class="wa-v">${esc(e.emp_code)}</div></div>
          <div><span class="wa-k">Status</span><div class="wa-v"><span class="hrms-badge ${statusClass(e.status)}">${esc(e.status)}</span></div></div>
          <div><span class="wa-k">Department</span><div class="wa-v">${esc(e.department)}</div></div>
          <div><span class="wa-k">Designation</span><div class="wa-v">${esc(e.designation)}</div></div>
          <div><span class="wa-k">Employment Type</span><div class="wa-v">${esc(e.employment_type)}</div></div>
          <div><span class="wa-k">Joining Date</span><div class="wa-v">${fmtDateShort(e.join_date)}</div></div>
          <div><span class="wa-k">Phone</span><div class="wa-v">${esc(e.phone || '—')}</div></div>
          <div><span class="wa-k">Email</span><div class="wa-v">${esc(e.email || '—')}</div></div>
          <div><span class="wa-k">Weekly Off</span><div class="wa-v">${esc(e.weekly_off || 'Sunday')}</div></div>
          <div><span class="wa-k">Qualifications</span><div class="wa-v">${esc(e.data?.qualifications || '—')}</div></div>
          <div class="wide"><span class="wa-k">Address</span><div class="wa-v">${esc(e.data?.address || '—')}</div></div>
        </div>
      `;
    } else if (profileActiveTab === 'att') {
      tabBody = empAtt.length ? `
        <table class="dir-table"><thead><tr><th>Date</th><th>Shift</th><th>In</th><th>Out</th><th>Hours</th><th>Status</th></tr></thead><tbody>
          ${empAtt.map(a => `<tr><td>${fmtDateShort(a.date)}</td><td>${esc(a.shift_name || '—')}</td><td>${fmtTime12h(a.in_time)}</td><td>${fmtTime12h(a.out_time)}</td><td>${fmtHours(a.work_minutes)}</td><td><span class="hrms-badge ${statusClass(a.status)}">${esc(a.status)}</span></td></tr>`).join('')}
        </tbody></table>
      ` : '<p style="color:var(--text-secondary);">No attendance records recorded yet.</p>';
    } else if (profileActiveTab === 'shifts') {
      tabBody = empShifts.length ? `
        <table class="dir-table"><thead><tr><th>Date</th><th>Shift</th><th>Duty Area</th><th>Status</th></tr></thead><tbody>
          ${empShifts.map(sh => `<tr><td>${fmtDateShort(sh.date)}</td><td><b>${esc(sh.shift_label)}</b></td><td>${esc(sh.duty_area || '—')}</td><td><span class="hrms-badge ${statusClass(sh.status)}">${esc(sh.status)}</span></td></tr>`).join('')}
        </tbody></table>
      ` : '<p style="color:var(--text-secondary);">No shift assignments recorded yet.</p>';
    } else if (profileActiveTab === 'pay' && canSeePay) {
      tabBody = `
        <div class="form-grid" style="margin-bottom:14px;background:#FAFCFB;padding:14px;border-radius:10px;border:1px solid var(--border);">
          <div><span class="wa-k">Basic Salary</span><div class="wa-v">${inr(e.basic_salary)}</div></div>
          <div><span class="wa-k">Allowances</span><div class="wa-v">${inr(e.allowances)}</div></div>
          <div><span class="wa-k">Configured Deductions</span><div class="wa-v">${inr(e.default_deductions)}</div></div>
        </div>
        ${empPays.length ? `
          <table class="dir-table"><thead><tr><th>Month</th><th>Present</th><th>Gross (₹)</th><th>Deductions (₹)</th><th>Net (₹)</th><th>Status</th><th></th></tr></thead><tbody>
            ${empPays.map(p => `<tr><td><b>${esc(p.month)}</b></td><td>${p.present_days}/${p.working_days}</td><td>${inr(p.gross_salary)}</td><td>${inr(p.deductions)}</td><td><b>${inr(p.net_salary)}</b></td><td><span class="hrms-badge ${statusClass(p.status)}">${esc(p.status)}</span></td><td><button type="button" class="small light" data-action="hrms-view-payslip" data-value="${p.id}">Payslip</button></td></tr>`).join('')}
          </tbody></table>
        ` : '<p style="color:var(--text-secondary);">No monthly payslips generated yet.</p>'}
      `;
    } else if (profileActiveTab === 'docs') {
      tabBody = `
        ${acc.isManager ? `
          <div style="display:flex;gap:8px;flex-wrap:wrap;align-items:flex-end;margin-bottom:14px;padding:12px;background:#FAFCFB;border:1px solid var(--border);border-radius:8px;">
            <label style="flex:1;min-width:160px;font-size:12px;font-weight:600;">Document Title<input id="hrms-doc-title" class="hrms-input" style="width:100%;margin-top:4px;" placeholder="Physiotherapy Council Reg"></label>
            <label style="min-width:140px;font-size:12px;font-weight:600;">Type
              <select id="hrms-doc-type" class="hrms-select" style="width:100%;margin-top:4px;">
                <option value="ID / KYC Proof">ID / KYC Proof</option>
                <option value="License / Degree">License / Degree</option>
                <option value="Offer / Contract">Offer / Contract</option>
                <option value="Other Document">Other Document</option>
              </select>
            </label>
            <label style="min-width:170px;font-size:12px;font-weight:600;">Attach File (optional)<input type="file" id="hrms-doc-file" style="margin-top:4px;font-size:12px;"></label>
            <button type="button" class="primary small" data-action="hrms-upload-doc" data-value="${e.id}">Upload Document</button>
          </div>
        ` : ''}
        ${docs.length ? `
          <table class="dir-table"><thead><tr><th>Document</th><th>Type</th><th>Uploaded</th><th style="text-align:right;">Actions</th></tr></thead><tbody>
            ${docs.map(d => `
              <tr>
                <td><b>${esc(d.name)}</b><div style="font-size:11px;color:var(--text-secondary);">${esc(d.file_size || '')}</div></td>
                <td>${esc(d.doc_type)}</td>
                <td>${d.uploaded_at ? fmtDateShort(d.uploaded_at.slice(0, 10)) : '—'}</td>
                <td style="text-align:right;">
                  ${d.content ? `<a class="small light" href="${esc(d.content)}" download="${esc(d.name)}" style="text-decoration:none;padding:4px 8px;border:1px solid var(--border);border-radius:6px;margin-right:6px;">Download</a>` : ''}
                  ${acc.isManager ? `<button type="button" class="small danger" data-action="hrms-remove-doc" data-emp="${e.id}" data-doc="${esc(d.id)}">Remove</button>` : ''}
                </td>
              </tr>
            `).join('')}
          </tbody></table>
        ` : '<p style="color:var(--text-secondary);">No employee documents uploaded yet.</p>'}
      `;
    } else {
      tabBody = `
        <h4 style="margin:0 0 8px;">Performance Reviews (${empPerf.length})</h4>
        ${empPerf.length ? empPerf.map(p => `<div style="padding:10px;border:1px solid var(--border);border-radius:8px;margin-bottom:8px;"><b>${esc(p.review_period)}</b> · Rating: <b>${p.rating_float || '—'} ★</b> · ${esc(p.goal_title)}<div style="font-size:12px;color:var(--text-secondary);">${esc(p.feedback || '')}</div></div>`).join('') : '<p style="color:var(--text-secondary);font-size:13px;">No performance reviews yet.</p>'}
      `;
    }

    hrmsModal(`${e.name}`, `${e.emp_code} · ${e.department}`, tabNav + tabBody, '', 'Close', true);
  }

  function openMarkAttendanceModal(empId = '', targetDate = null) {
    const dStr = targetDate || attDate;
    const rec = empId ? attList().find(a => a.employee_id === empId && a.date === dStr) : null;
    const opts = emps().filter(e => e.status !== 'Inactive');
    const body = `
      <div class="form-grid">
        <label>Employee *
          <select name="employee_id" required>
            <option value="" ${!empId ? 'selected disabled' : ''}>Select Employee</option>
            ${opts.map(e => `<option value="${esc(e.id)}" ${empId === e.id ? 'selected' : ''}>${esc(e.emp_code)} · ${esc(e.name)}</option>`).join('')}
          </select>
        </label>
        <label>Date *<input type="date" name="date" value="${esc(dStr)}" required></label>
        <label>Status *
          <select name="status" required>
            <option value="" ${!rec?.status ? 'selected disabled' : ''}>Select Status</option>
            ${['Present', 'Late', 'Half Day', 'On Leave', 'Absent'].map(sOpt => `<option value="${esc(sOpt)}" ${rec?.status === sOpt ? 'selected' : ''}>${esc(sOpt)}</option>`).join('')}
          </select>
        </label>
        <label>In Time<input type="time" name="in_time" value="${esc(rec?.in_time || (rec ? '09:00' : ''))}"></label>
        <label>Out Time<input type="time" name="out_time" value="${esc(rec?.out_time || (rec ? '17:00' : ''))}"></label>
        <label class="wide">Notes<input name="notes" value="${esc(rec?.notes || '')}" placeholder="Enter attendance note (optional)"></label>
      </div>
    `;
    hrmsModal('Mark / Edit Attendance', fmtDateShort(dStr), body, 'hrmsAttendanceMark', 'Save Attendance', false);
  }

  function openLeaveModal(empId = '') {
    const acc = access();
    const eligible = acc.isManager ? emps().filter(e => e.status !== 'Inactive') : emps().filter(e => e.id === acc.myEmployeeId);
    const body = `
      <div class="form-grid">
        <label>Employee *
          <select name="employee_id" required>
            <option value="" ${!empId ? 'selected disabled' : ''}>Select Employee</option>
            ${eligible.map(e => `<option value="${esc(e.id)}" ${empId === e.id ? 'selected' : ''}>${esc(e.emp_code)} · ${esc(e.name)}</option>`).join('')}
          </select>
        </label>
        <label>Leave Type *
          <select name="leave_type" required>
            <option value="" selected disabled>Select Leave Type</option>
            ${['Casual Leave', 'Sick Leave', 'Earned Leave', 'Comp Off', 'Loss of Pay'].map(t => `<option value="${esc(t)}">${esc(t)}</option>`).join('')}
          </select>
        </label>
        <label>Start Date *<input type="date" name="start_date" required></label>
        <label>End Date *<input type="date" name="end_date" required></label>
        <label class="wide">Reason *<textarea name="reason" required placeholder="Reason for leave request"></textarea></label>
      </div>
    `;
    hrmsModal('Submit Leave Request', 'LEAVE MANAGEMENT', body, 'hrmsLeaveRequest', 'Submit Request', false);
  }

  function openShiftModal(empId = '', targetDate = null, mode = 'single') {
    const dStr = targetDate || C.today();
    const existing = empId ? shiftList().find(sh => sh.employee_id === empId && sh.date === dStr) : null;
    const activeOnly = emps().filter(e => e.status !== 'Inactive');
    const defCode = mode === 'off' ? 'Off' : (existing?.shift_code || 'A');
    const body = `
      <div class="form-grid">
        ${activeOnly.length === 0 ? `
          <div style="grid-column:1/-1;background:#fffbeb;border:1px solid #fde68a;border-radius:6px;padding:10px 14px;font-size:12.5px;color:#92400e;line-height:1.5;">
            ⚠️ <b>No active employees found.</b> Please add hospital staff in Employee Management first before assigning duty shifts.
          </div>
        ` : ''}
        <label>Employee * (Active staff only)
          <select name="employee_id" required>
            <option value="" ${!empId ? 'selected disabled' : ''}>Select Employee</option>
            ${activeOnly.map(e => `<option value="${esc(e.id)}" ${empId === e.id ? 'selected' : ''}>${esc(e.emp_code)} · ${esc(e.name)} (${esc(e.department)})</option>`).join('')}
          </select>
        </label>
        <label>Shift Preset *
          <select name="shift_code" id="hrms-shift-preset" required>
            <option value="" ${!existing?.shift_code ? 'selected disabled' : ''}>Select Shift</option>
            <option value="A" ${defCode === 'A' ? 'selected' : ''}>Shift A · Morning (09:00 – 17:00)</option>
            <option value="B" ${defCode === 'B' ? 'selected' : ''}>Shift B · Evening (13:00 – 21:00)</option>
            <option value="C" ${defCode === 'C' ? 'selected' : ''}>Shift C · Night (21:00 – 07:00)</option>
            <option value="Off" ${defCode === 'Off' ? 'selected' : ''}>Weekly Off</option>
            <option value="Custom" ${defCode === 'Custom' ? 'selected' : ''}>Custom Timing</option>
          </select>
        </label>
        <label>Start Date *<input type="date" name="date" value="${esc(dStr)}" required></label>
        <label>${mode === 'bulk' ? 'End Date (for Weekly/Bulk Roster) *' : 'End Date (optional range)'}<input type="date" name="end_date" value="${mode === 'bulk' ? esc(addDaysIso(dStr, 5)) : ''}" ${mode === 'bulk' ? 'required' : ''}></label>
        <label>Start Time<input type="time" id="hrms-sh-start" name="start_time" value="${esc(defCode === 'Off' ? '' : (existing?.start_time || SHIFT_PRESETS[defCode]?.start || '09:00'))}" ${defCode === 'Off' ? 'disabled' : ''}></label>
        <label>End Time<input type="time" id="hrms-sh-end" name="end_time" value="${esc(defCode === 'Off' ? '' : (existing?.end_time || SHIFT_PRESETS[defCode]?.end || '17:00'))}" ${defCode === 'Off' ? 'disabled' : ''}></label>
        <label class="wide">Duty Area / Ward<input name="duty_area" value="${esc(existing?.duty_area || '')}" placeholder="OPD Rehab, Neuro Gym, Ward A, Front Desk"></label>
        <label class="wide">Notes<input name="notes" value="${esc(existing?.notes || '')}" placeholder="Optional shift instructions"></label>
      </div>
      ${existing ? `<div style="margin-top:12px;"><button type="button" class="small danger" data-action="hrms-delete-shift" data-value="${existing.id}">Remove Shift Assignment</button></div>` : ''}
    `;
    hrmsModal(existing ? 'Edit Assigned Shift' : (mode === 'bulk' ? 'Create Bulk / Weekly Roster' : 'Assign Employee Shift'), 'DUTY ROSTER', body, 'hrmsShiftCreate', existing ? 'Update Shift' : 'Assign Shift', false);
    const presetSel = document.getElementById('hrms-shift-preset');
    const sInp = document.getElementById('hrms-sh-start');
    const eInp = document.getElementById('hrms-sh-end');
    presetSel?.addEventListener('change', ev => {
      const code = ev.target.value;
      if (code === 'Off') {
        if (sInp) { sInp.value = ''; sInp.disabled = true; }
        if (eInp) { eInp.value = ''; eInp.disabled = true; }
        return;
      }
      if (sInp) sInp.disabled = false;
      if (eInp) eInp.disabled = false;
      const p = SHIFT_PRESETS[code];
      if (p) {
        if (sInp) sInp.value = p.start;
        if (eInp) eInp.value = p.end;
      } else if (code === 'Custom') {
        if (sInp && !sInp.value) sInp.value = '09:00';
        if (eInp && !eInp.value) eInp.value = '17:00';
      }
    });
    const syncPresetFromTimes = () => {
      if (!presetSel || !sInp || !eInp || presetSel.value === 'Off') return;
      const stVal = sInp.value;
      const etVal = eInp.value;
      const match = Object.entries(SHIFT_PRESETS).find(([k, p]) => k !== 'Off' && p.start === stVal && p.end === etVal);
      presetSel.value = match ? match[0] : 'Custom';
    };
    sInp?.addEventListener('input', syncPresetFromTimes);
    sInp?.addEventListener('change', syncPresetFromTimes);
    eInp?.addEventListener('input', syncPresetFromTimes);
    eInp?.addEventListener('change', syncPresetFromTimes);
  }

  function openSalaryModal(empId) {
    const e = empById(empId);
    if (!e) return;
    const sc = e.salary_components || {};
    const dedItems = Array.isArray(sc.deduction_items) ? sc.deduction_items : [];
    const body = `
      <div style="margin-bottom:14px;padding:10px 14px;background:#FAFCFB;border:1px solid var(--border);border-radius:8px;">
        <b>${esc(e.name)}</b> · ${esc(e.emp_code)} · ${esc(e.department)}
      </div>
      <div class="form-grid">
        <label>Basic Salary (₹) *<input type="number" min="0" step="1" id="sal-basic" name="basic_salary_inr" value="${inrNum(e.basic_salary)}" required></label>
        <label>HRA Allowance (₹)<input type="number" min="0" step="1" id="sal-hra" name="hra_inr" value="${inrNum(sc.hra || 0)}"></label>
        <label>Conveyance Allowance (₹)<input type="number" min="0" step="1" id="sal-conv" name="conv_inr" value="${inrNum(sc.conveyance || 0)}"></label>
        <label>Medical / Special Allowance (₹)<input type="number" min="0" step="1" id="sal-med" name="med_inr" value="${inrNum((sc.medical || 0) + (sc.other_allowance || 0)) || Math.max(0, inrNum(e.allowances) - inrNum(sc.hra || 0) - inrNum(sc.conveyance || 0))}"></label>
      </div>
      <div style="margin-top:16px;">
        <div style="display:flex;justify-content:space-between;align-items:center;margin-bottom:8px;">
          <strong style="font-size:13.5px;">Configurable Deductions (₹)</strong>
          <button type="button" class="small light" id="hrms-add-ded-row">+ Add Deduction</button>
        </div>
        <div id="hrms-ded-rows" style="display:flex;flex-direction:column;gap:8px;">
          ${(dedItems.length ? dedItems : [{ label: 'Standard Deduction', amount_inr: inrNum(e.default_deductions) }]).map(d => `
            <div class="hrms-ded-row" style="display:flex;gap:8px;align-items:center;">
              <input class="hrms-input ded-lbl" style="flex:1;" placeholder="Deduction Name (Advance, Prof. Fee)" value="${esc(d.label || '')}">
              <input type="number" min="0" step="1" class="hrms-input ded-amt" style="width:130px;" placeholder="Amount ₹" value="${Number(d.amount_inr || 0)}">
              <button type="button" class="small danger hrms-rm-ded">×</button>
            </div>
          `).join('')}
        </div>
      </div>
      <input type="hidden" name="employee_id" value="${esc(e.id)}">
    `;
    hrmsModal(`Configure Salary · ${e.name}`, 'SALARY STRUCTURE (INR)', body, 'hrmsSalaryStructureSave', 'Save Salary Structure', true);
    document.getElementById('hrms-add-ded-row')?.addEventListener('click', () => {
      const wrap = document.getElementById('hrms-ded-rows');
      const div = document.createElement('div');
      div.className = 'hrms-ded-row';
      div.style.cssText = 'display:flex;gap:8px;align-items:center;';
      div.innerHTML = `<input class="hrms-input ded-lbl" style="flex:1;" placeholder="Deduction Name"><input type="number" min="0" step="1" class="hrms-input ded-amt" style="width:130px;" value="0"><button type="button" class="small danger hrms-rm-ded">×</button>`;
      wrap.appendChild(div);
    });
    document.getElementById('hrms-ded-rows')?.addEventListener('click', ev => {
      if (ev.target.classList.contains('hrms-rm-ded')) ev.target.closest('.hrms-ded-row')?.remove();
    });
  }

  function openPayrollEditModal(prId) {
    const p = payrollList().find(x => x.id === prId);
    if (!p) return;
    const emp = empById(p.employee_id);
    const body = `
      <div class="form-grid">
        <label>Employee<input value="${esc(emp?.name || '')} (${esc(p.month)})" disabled></label>
        <label>Status
          <select name="status">
            ${['Pending', 'Processed', 'On Hold'].map(sOpt => `<option value="${esc(sOpt)}" ${p.status === sOpt ? 'selected' : ''}>${esc(sOpt)}</option>`).join('')}
          </select>
        </label>
        <label>Basic Salary (₹)<input type="number" min="0" name="basic_inr" value="${inrNum(p.basic_salary)}" required></label>
        <label>Allowances (₹)<input type="number" min="0" name="allowances_inr" value="${inrNum(p.allowances)}" required></label>
        <label>Total Deductions (₹)<input type="number" min="0" name="deductions_inr" value="${inrNum(p.deductions)}" required></label>
        <label class="wide">Adjustment Notes<input name="notes" value="${esc(p.notes || '')}" placeholder="Bonus, advance deduction or adjustment reason"></label>
      </div>
      <input type="hidden" name="payroll_id" value="${esc(p.id)}">
    `;
    hrmsModal('Adjust Monthly Payroll', `${emp?.emp_code || ''} · ${p.month}`, body, 'hrmsPayrollUpdate', 'Save Payroll Entry', false);
  }

  function openPayslipModal(prId) {
    const p = payrollList().find(x => x.id === prId);
    if (!p) return;
    const emp = empById(p.employee_id);
    const centreName = st()?.settings?.name || 'HospAI Physiotherapy & Rehabilitation';
    const dedItems = emp?.salary_components?.deduction_items || [];
    const html = `
      <div class="hrms-payslip-box" id="hrms-payslip-print-area">
        <div style="display:flex;justify-content:space-between;align-items:flex-start;border-bottom:2px solid var(--primary);padding-bottom:12px;margin-bottom:14px;">
          <div>
            <strong style="font-size:17px;color:var(--text-primary);">${esc(centreName)}</strong>
            <div style="font-size:12px;color:var(--text-secondary);">Employee Salary Payslip · Month: <b>${esc(p.month)}</b></div>
          </div>
          <span class="hrms-badge ${statusClass(p.status)}">${esc(p.status)}</span>
        </div>
        <div class="form-grid" style="margin-bottom:14px;font-size:13px;">
          <div><b>Employee:</b> ${esc(emp?.name || '—')} (${esc(emp?.emp_code || '')})</div>
          <div><b>Department:</b> ${esc(emp?.department || '—')}</div>
          <div><b>Designation:</b> ${esc(emp?.designation || '—')}</div>
          <div><b>Attendance:</b> ${p.present_days} Present · ${p.leave_days} Leave · ${p.absent_days} Absent (of ${p.working_days} days)</div>
        </div>
        <div class="hrms-two-col">
          <div>
            <h4 style="margin:0 0 8px;color:var(--primary);">Earnings (INR)</h4>
            <table class="dir-table">
              <tr><td>Basic Salary</td><td style="text-align:right;"><b>${inr(p.basic_salary)}</b></td></tr>
              <tr><td>Allowances</td><td style="text-align:right;"><b>${inr(p.allowances)}</b></td></tr>
              <tr><td><b>Gross Earnings</b></td><td style="text-align:right;"><b>${inr(p.gross_salary)}</b></td></tr>
            </table>
          </div>
          <div>
            <h4 style="margin:0 0 8px;color:#b91c1c;">Deductions (INR)</h4>
            <table class="dir-table">
              ${dedItems.map(d => `<tr><td>${esc(d.label || 'Deduction')}</td><td style="text-align:right;">₹${Number(d.amount_inr || 0).toLocaleString('en-IN')}</td></tr>`).join('')}
              ${p.attendance_deduction > 0 ? `<tr><td>Attendance / Unpaid Leave Deduction</td><td style="text-align:right;">${inr(p.attendance_deduction)}</td></tr>` : ''}
              <tr><td><b>Total Deductions</b></td><td style="text-align:right;"><b>${inr(p.deductions)}</b></td></tr>
            </table>
          </div>
        </div>
        <div style="margin-top:16px;padding:12px 16px;background:var(--primary-soft);border-radius:8px;display:flex;justify-content:space-between;align-items:center;">
          <strong style="font-size:14px;color:var(--text-primary);">Net Salary Payable (${esc(p.month)})</strong>
          <strong style="font-size:20px;color:var(--primary);">${inr(p.net_salary)}</strong>
        </div>
        ${p.notes ? `<div style="margin-top:10px;font-size:12px;color:var(--text-secondary);"><b>Notes:</b> ${esc(p.notes)}</div>` : ''}
      </div>
      <div style="margin-top:14px;text-align:right;">
        <button type="button" class="primary" id="hrms-print-payslip-btn">Print / Save PDF</button>
      </div>
    `;
    hrmsModal(`Payslip · ${emp?.name || ''}`, `SALARY STATEMENT · ${p.month}`, html, '', 'Close', true);
    document.getElementById('hrms-print-payslip-btn')?.addEventListener('click', () => {
      const area = document.getElementById('hrms-payslip-print-area');
      if (area && typeof printDoc === 'function') printDoc(`Payslip - ${emp?.name || ''} (${p.month})`, area.outerHTML);
    });
  }

  function openPerformanceModal(perfId = null) {
    const p = perfId ? perfList().find(x => x.id === perfId) : null;
    const mgr = access().isManager;
    const opts = emps().filter(e => e.status !== 'Inactive');
    const body = `
      <div class="form-grid">
        <label>Employee *
          <select name="employee_id" ${p ? 'disabled' : ''} required>
            <option value="" ${!p?.employee_id ? 'selected disabled' : ''}>Select Employee</option>
            ${opts.map(e => `<option value="${esc(e.id)}" ${p?.employee_id === e.id ? 'selected' : ''}>${esc(e.emp_code)} · ${esc(e.name)} (${esc(e.designation)})</option>`).join('')}
          </select>
        </label>
        <label>Review Period *<input name="review_period" value="${esc(p?.review_period || '')}" required placeholder="Enter review period"></label>
        <label class="wide">Primary Goal / Clinical Objective *<input name="goal_title" value="${esc(p?.goal_title || '')}" required placeholder="Enter primary goal / clinical objective"></label>
        <label>Goal Status
          <select name="goal_status">
            <option value="" ${!p?.goal_status ? 'selected disabled' : ''}>Select Goal Status</option>
            ${['Not Started', 'In Progress', 'Achieved'].map(g => `<option value="${esc(g)}" ${p?.goal_status === g ? 'selected' : ''}>${esc(g)}</option>`).join('')}
          </select>
        </label>
        <label>Rating (0.0 – 5.0)<input type="number" min="0" max="5" step="0.1" name="rating" value="${p ? Number(p.rating_float || 0) : ''}" placeholder="Enter rating (0.0 – 5.0)"></label>
        <label>Performance Band
          <select name="outcome_band">
            <option value="" ${!p?.outcome_band ? 'selected disabled' : ''}>Select Performance Band</option>
            ${['In Progress', 'Exceeds Expectation', 'Meets Expectation', 'Needs Improvement'].map(b => `<option value="${esc(b)}" ${p?.outcome_band === b ? 'selected' : ''}>${esc(b)}</option>`).join('')}
          </select>
        </label>
        <label>Review Status
          <select name="status">
            ${['In Progress', 'Completed'].map(sOpt => `<option value="${esc(sOpt)}" ${p?.status === sOpt ? 'selected' : ''}>${esc(sOpt)}</option>`).join('')}
          </select>
        </label>
        <label class="wide">Manager Feedback<textarea name="feedback" placeholder="Constructive clinical & teamwork feedback">${esc(p?.feedback || '')}</textarea></label>
        <label class="wide">Appraisal Notes<textarea name="appraisal_note" placeholder="Recommendations, training needs or appraisal summary">${esc(p?.appraisal_note || '')}</textarea></label>
      </div>
      ${p ? `<input type="hidden" name="perf_id" value="${esc(p.id)}">` : ''}
    `;
    hrmsModal(p ? 'Performance Review' : 'Create Goal / Performance Review', 'PERFORMANCE APPRAISAL', body, mgr ? (p ? 'hrmsPerformanceUpdate' : 'hrmsPerformanceCreate') : '', p ? 'Update Review' : 'Save Review', true);
  }

  // ===========================================================================
  // EVENT DELEGATION FOR CLICK, INPUT/CHANGE & SUBMIT
  // ===========================================================================
  document.addEventListener('click', async e => {
    const t = e.target.closest('[data-action]');
    if (!t) {
      if (openKebabId && !e.target.closest('.hrms-kebab-wrap')) {
        openKebabId = null;
        render();
      }
      return;
    }
    const a = t.dataset.action;
    if (!a || !a.startsWith('hrms-')) return;
    e.preventDefault();
    const v = t.dataset.value || '';

    if (a === 'hrms-toggle-kebab') {
      openKebabId = (openKebabId === v) ? null : v;
      render();
      return;
    }
    openKebabId = null;

    if (a === 'hrms-emp-tab') { empTab = v; empPageNum = 1; render(); }
    else if (a === 'hrms-emp-kpi') {
      empStatusFilter = v;
      empTab = 'all';
      empPageNum = 1;
      render();
      openHrmsDashboardCardForm(v);
    }
    else if (a === 'hrms-att-kpi') {
      openHrmsDashboardCardForm(v);
    }
    else if (a === 'hrms-dash-modal-filter') {
      hrmsDashModalFilter = v || 'All';
      renderHrmsDashboardCardForm();
    }
    else if (a === 'hrms-modal-view-emp') {
      const dlg = document.getElementById('dialog');
      if (dlg && dlg.open) dlg.close();
      openEmployeeProfile(v, 'profile');
    }
    else if (a === 'hrms-emp-clear') { empSearch = ''; empDeptFilter = 'All'; empTypeFilter = 'All'; empStatusFilter = 'All'; empPageNum = 1; render(); }
    else if (a === 'hrms-emp-prev') { if (empPageNum > 1) { empPageNum--; render(); } }
    else if (a === 'hrms-emp-next') { empPageNum++; render(); }
    else if (a === 'hrms-add-emp') { openEmployeeModal(null); }
    else if (a === 'hrms-edit-emp') { openEmployeeModal(v); }
    else if (a === 'hrms-view-emp') { openEmployeeProfile(v, 'profile'); }
    else if (a === 'hrms-emp-docs-tab') { openEmployeeProfile(v, 'docs'); }
    else if (a === 'hrms-prof-tab') { openEmployeeProfile(profileEmpId, v); }
    else if (a === 'hrms-emp-status-modal') {
      const emp = empById(v);
      if (!emp) return;
      hrmsModal(`Change Status · ${emp.name}`, emp.emp_code, `
        <label>Employment Status
          <select name="status" class="hrms-select" style="width:100%;margin-top:6px;">
            ${['Active', 'On Leave', 'Inactive'].map(sOpt => `<option value="${esc(sOpt)}" ${emp.status === sOpt ? 'selected' : ''}>${esc(sOpt)}</option>`).join('')}
          </select>
        </label>
        <p style="font-size:12px;color:var(--text-secondary);margin-top:10px;">Setting an employee to <b>Inactive</b> blocks future shift assignments.</p>
        <input type="hidden" name="employee_id" value="${esc(emp.id)}">
      `, 'hrmsEmployeeStatus', 'Update Status', false);
    }
    else if (a === 'hrms-upload-doc') {
      const title = (document.getElementById('hrms-doc-title')?.value || '').trim();
      const docType = document.getElementById('hrms-doc-type')?.value || 'Other Document';
      const fileInp = document.getElementById('hrms-doc-file');
      const file = fileInp?.files?.[0];
      if (!title && !file) { toast('Enter a document title or select a file.'); return; }
      const saveDoc = async (contentStr) => {
        try {
          await transact('hrmsEmployeeDocument', {
            employee_id: v,
            doc_name: title || file.name,
            doc_type: docType,
            file_size: file ? `${Math.max(1, Math.round(file.size / 1024))} KB` : 'Metadata only',
            content: contentStr || '',
          });
          toast('Document uploaded successfully.');
          openEmployeeProfile(v, 'docs');
        } catch (err) { toast(err.message); }
      };
      if (file) {
        if (file.size > 1200000) { toast('File must be under 1.2 MB.'); return; }
        const reader = new FileReader();
        reader.onload = () => saveDoc(String(reader.result || ''));
        reader.readAsDataURL(file);
      } else {
        await saveDoc('');
      }
    }
    else if (a === 'hrms-remove-doc') {
      const empId = t.dataset.emp;
      const docId = t.dataset.doc;
      confirmActionModal('Remove Document', 'Remove this document from the employee profile?', 'Remove', async () => {
        await transact('hrmsEmployeeDocument', { employee_id: empId, doc_name: 'removed', remove_doc_id: docId });
        toast('Document removed.');
        openEmployeeProfile(empId, 'docs');
      });
    }
    else if (a === 'hrms-export-emps') {
      downloadCsv(`hrms_employees_${C.today()}.csv`, ['Emp ID', 'Name', 'Designation', 'Department', 'Type', 'Join Date', 'Status', 'Phone', 'Email'],
        emps().map(e => [e.emp_code, e.name, e.designation, e.department, e.employment_type, e.join_date, e.status, e.phone, e.email]));
    }
    else if (a === 'hrms-att-tab') { attTab = v; render(); }
    else if (a === 'hrms-checkin') {
      try {
        await transact('hrmsAttendanceCheckIn', { employee_id: v, date: attDate });
        toast('Checked in successfully.');
      } catch (err) { toast(err.message); }
    }
    else if (a === 'hrms-checkout') {
      try {
        await transact('hrmsAttendanceCheckOut', { employee_id: v, date: attDate });
        toast('Checked out and work hours calculated.');
      } catch (err) { toast(err.message); }
    }
    else if (a === 'hrms-mark-att-modal') { openMarkAttendanceModal(v, attDate); }
    else if (a === 'hrms-mark-att-cell') { openMarkAttendanceModal(t.dataset.emp, t.dataset.date); }
    else if (a === 'hrms-open-leave-modal') { openLeaveModal(v); }
    else if (a === 'hrms-leave-approve') {
      confirmActionModal('Approve Leave Request', 'Approving will automatically mark the employee On Leave in Attendance and adjust scheduled shifts.', 'Approve Leave', async () => {
        await transact('hrmsLeaveReview', { leave_id: v, status: 'Approved', review_note: 'Approved' });
        toast('Leave approved and synced with Attendance & Shifts.');
      });
    }
    else if (a === 'hrms-leave-reject') {
      confirmActionModal('Reject Leave Request', 'Are you sure you want to reject this leave request?', 'Reject Leave', async () => {
        await transact('hrmsLeaveReview', { leave_id: v, status: 'Rejected', review_note: 'Declined by manager' });
        toast('Leave request rejected.');
      });
    }
    else if (a === 'hrms-leave-cancel') {
      await transact('hrmsLeaveReview', { leave_id: v, status: 'Cancelled', review_note: 'Cancelled by employee' });
      toast('Leave request cancelled.');
    }
    else if (a === 'hrms-export-att') {
      const mRows = attList().filter(a => a.date && a.date.startsWith(attMonth + '-'));
      downloadCsv(`hrms_attendance_${attMonth}.csv`, ['Date', 'Emp ID', 'Employee', 'Department', 'Shift', 'In', 'Out', 'Work Hours', 'Status'],
        mRows.map(r => { const e = empById(r.employee_id); return [r.date, e?.emp_code || '', e?.name || '', e?.department || '', r.shift_name, r.in_time, r.out_time, fmtHours(r.work_minutes), r.status]; }));
    }
    else if (a === 'hrms-sched-tab') { schedTab = v; render(); }
    else if (a === 'hrms-week-prev') { schedWeekStart = addDaysIso(schedWeekStart, -7); render(); }
    else if (a === 'hrms-week-next') { schedWeekStart = addDaysIso(schedWeekStart, 7); render(); }
    else if (a === 'hrms-open-shift-modal') { openShiftModal('', schedWeekStart, v || 'single'); }
    else if (a === 'hrms-shift-cell') { openShiftModal(t.dataset.emp, t.dataset.date, 'single'); }
    else if (a === 'hrms-delete-shift') {
      confirmActionModal('Remove Shift', 'Remove this scheduled shift assignment?', 'Remove Shift', async () => {
        await transact('hrmsShiftDelete', { shift_id: v });
        toast('Shift removed.');
      });
    }
    else if (a === 'hrms-pay-tab') { payTab = v; render(); }
    else if (a === 'hrms-edit-salary') { openSalaryModal(v); }
    else if (a === 'hrms-edit-payroll') { openPayrollEditModal(v); }
    else if (a === 'hrms-view-payslip') { openPayslipModal(v); }
    else if (a === 'hrms-generate-payroll') {
      const activeStaff = emps().filter(e => e.status !== 'Inactive');
      if (activeStaff.length === 0) {
        toast('No active employees found to calculate payroll. Add employees first.', 'error');
        return;
      }
      try {
        await transact('hrmsPayrollGenerate', { month: payMonth, working_days: 26 });
        toast(`Payroll calculated for ${payMonth} using attendance records.`);
      } catch (err) { toast(err.message, 'error'); }
    }
    else if (a === 'hrms-process-one') {
      confirmActionModal('Process Salary', 'Mark this monthly payroll entry as Processed?', 'Mark Processed', async () => {
        await transact('hrmsPayrollProcess', { payroll_id: v, status: 'Processed' });
        toast('Payroll entry processed.');
      });
    }
    else if (a === 'hrms-process-all-payroll') {
      confirmActionModal('Process Pending Payroll', `Mark all Pending payroll entries for ${payMonth} as Processed?`, 'Process All', async () => {
        await transact('hrmsPayrollProcess', { month: payMonth, status: 'Processed' });
        toast(`Pending payroll for ${payMonth} processed.`);
      });
    }
    else if (a === 'hrms-export-payroll') {
      const mRows = payrollList().filter(p => p.month === payMonth);
      downloadCsv(`hrms_payroll_${payMonth}.csv`, ['Month', 'Emp ID', 'Employee', 'Department', 'Present', 'Absent', 'Basic (INR)', 'Allowances (INR)', 'Deductions (INR)', 'Net Salary (INR)', 'Status'],
        mRows.map(p => { const e = empById(p.employee_id); return [p.month, e?.emp_code || '', e?.name || '', e?.department || '', p.present_days, p.absent_days, inrNum(p.basic_salary), inrNum(p.allowances), inrNum(p.deductions), inrNum(p.net_salary), p.status]; }));
    }
    else if (a === 'hrms-perf-tab') { perfTab = v; render(); }
    else if (a === 'hrms-open-perf-modal') { openPerformanceModal(null); }
    else if (a === 'hrms-view-perf') { openPerformanceModal(v); }
    else if (a === 'hrms-export-perf') {
      downloadCsv(`hrms_performance_${C.today()}.csv`, ['Emp ID', 'Employee', 'Department', 'Review Period', 'Goal', 'Rating', 'Band', 'Status'],
        perfList().map(p => { const e = empById(p.employee_id); return [e?.emp_code || '', e?.name || '', e?.department || '', p.review_period, p.goal_title, p.rating_float, p.outcome_band, p.status]; }));
    }
  });

  document.addEventListener('input', e => {
    if (e.target.id === 'hrms-emp-search') { empSearch = e.target.value; empPageNum = 1; render(); }
  });

  document.addEventListener('change', e => {
    const id = e.target.id;
    if (id === 'hrms-emp-dept') { empDeptFilter = e.target.value; empPageNum = 1; render(); }
    else if (id === 'hrms-emp-type') { empTypeFilter = e.target.value; empPageNum = 1; render(); }
    else if (id === 'hrms-emp-pagesize') { empPageSize = parseInt(e.target.value, 10) || 10; empPageNum = 1; render(); }
    else if (id === 'hrms-att-date') { attDate = e.target.value || C.today(); render(); }
    else if (id === 'hrms-att-month') { attMonth = e.target.value || C.today().slice(0, 7); render(); }
    else if (id === 'hrms-att-dept') { attDeptFilter = e.target.value; render(); }
    else if (id === 'hrms-sched-dept') { schedDeptFilter = e.target.value; render(); }
    else if (id === 'hrms-sched-month') { schedMonth = e.target.value || C.today().slice(0, 7); render(); }
    else if (id === 'hrms-pay-month') { payMonth = e.target.value || C.today().slice(0, 7); render(); }
    else if (id === 'hrms-pay-dept') { payDeptFilter = e.target.value; render(); }
    else if (id === 'hrms-pay-status') { payStatusFilter = e.target.value; render(); }
    else if (id === 'hrms-perf-cycle') { perfCycleFilter = e.target.value; render(); }
    else if (id === 'hrms-perf-dept') { perfDeptFilter = e.target.value; render(); }
  });

  document.addEventListener('submit', async e => {
    const form = e.target;
    if (!form || form.id !== 'hrms-form') return;
    e.preventDefault();
    const kind = form.dataset.hrmsForm;
    const btn = form.querySelector('button[type="submit"]');
    const errEl = document.getElementById('hrms-error');
    if (errEl) errEl.textContent = '';
    if (btn) btn.disabled = true;

    try {
      const fd = Object.fromEntries(new FormData(form));

      if (kind === 'hrmsEmployeeCreate' || kind === 'hrmsEmployeeUpdate') {
        const payload = { ...fd };
        if ('basic_salary_inr' in payload) { payload.basic_salary = toPaise(payload.basic_salary_inr); delete payload.basic_salary_inr; }
        if ('allowances_inr' in payload) { payload.allowances = toPaise(payload.allowances_inr); delete payload.allowances_inr; }
        if ('deductions_inr' in payload) { payload.default_deductions = toPaise(payload.deductions_inr); delete payload.deductions_inr; }
        await transact(kind, payload);
        document.getElementById('dialog').close();
        toast(kind === 'hrmsEmployeeCreate' ? 'Employee added to HRMS directory.' : 'Employee profile updated.');
      }
      else if (kind === 'hrmsSalaryStructureSave') {
        const hra = toPaise(fd.hra_inr);
        const conv = toPaise(fd.conv_inr);
        const med = toPaise(fd.med_inr);
        const dedItems = [];
        let totalDed = 0;
        document.querySelectorAll('#hrms-ded-rows .hrms-ded-row').forEach(row => {
          const lbl = (row.querySelector('.ded-lbl')?.value || '').trim();
          const amt = Number(row.querySelector('.ded-amt')?.value || 0);
          if (lbl && amt > 0) {
            dedItems.push({ label: lbl, amount_inr: amt });
            totalDed += toPaise(amt);
          }
        });
        await transact('hrmsEmployeeUpdate', {
          employee_id: fd.employee_id,
          basic_salary: toPaise(fd.basic_salary_inr),
          allowances: hra + conv + med,
          default_deductions: totalDed,
          salary_components: { hra, conveyance: conv, medical: med, deduction_items: dedItems },
        });
        document.getElementById('dialog').close();
        toast('Salary structure & configurable deductions saved.');
      }
      else if (kind === 'hrmsPayrollUpdate') {
        await transact('hrmsPayrollUpdate', {
          payroll_id: fd.payroll_id,
          basic_salary: toPaise(fd.basic_inr),
          allowances: toPaise(fd.allowances_inr),
          deductions: toPaise(fd.deductions_inr),
          status: fd.status,
          notes: fd.notes || '',
        });
        document.getElementById('dialog').close();
        toast('Payroll record updated.');
      }
      else if (kind === 'hrmsShiftCreate') {
        const payload = { ...fd };
        if (!payload.end_date) delete payload.end_date;
        await transact('hrmsShiftCreate', payload);
        document.getElementById('dialog').close();
        toast('Shift schedule assigned.');
      }
      else if (kind === 'hrmsPerformanceCreate' || kind === 'hrmsPerformanceUpdate') {
        const payload = { ...fd, rating: Number(fd.rating || 0) };
        await transact(kind, payload);
        document.getElementById('dialog').close();
        toast('Performance record saved.');
      }
      else {
        await transact(kind, fd);
        document.getElementById('dialog').close();
        toast('Record saved successfully.');
      }
    } catch (err) {
      if (errEl) errEl.textContent = err.message || 'Please check the entered details.';
    } finally {
      if (btn) btn.disabled = false;
    }
  });

  // Expose top-level page view renderers
  window.viewHrmsEmployees = viewHrmsEmployees;
  window.viewHrmsAttendance = viewHrmsAttendance;
  window.viewHrmsScheduling = viewHrmsScheduling;
  window.viewHrmsPayroll = viewHrmsPayroll;
  window.viewHrmsPerformance = viewHrmsPerformance;
})();


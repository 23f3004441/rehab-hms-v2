'use strict';

// =============================================================================
// LAB & DIAGNOSTICS MAIN MODULE
// Rehab Hospital External Lab Referral, Requisition & Diagnostic Archive System
// =============================================================================

(function () {
  // --- Local UI State ---
  let reqSearch = '';
  let reqStatusFilter = 'All';
  let reqPriorityFilter = 'All';
  let reqCategoryFilter = 'All';
  let reqDateFilter = 'All';
  let reqPageNum = 1;
  const reqPageSize = 10;

  let refSearch = '';
  let refLabFilter = 'All';
  let refStatusFilter = 'All';
  let refPageNum = 1;
  const refPageSize = 10;

  let rptSearch = '';
  let rptStatusFilter = 'All';
  let rptAbnormalOnly = false;
  let rptPageNum = 1;
  const rptPageSize = 10;

  let archiveCategoryTab = 'All'; // 'All', 'Blood Tests', 'Radiology', 'Other'
  let archiveSearch = '';
  let selectedArchiveReportId = null;

  let labActiveCard = null;
  let labCardTab = 'All';
  let labFormActiveKey = null;

  // Accessors for central app state
  const getS = () => (window.hospaiGetState ? window.hospaiGetState().s : null);
  const getUser = () => (window.hospaiGetState ? window.hospaiGetState().user : null);

  const getRequests = () => getS()?.diagnosticRequests || [];
  const getReferrals = () => getS()?.diagnosticReferrals || [];
  const getReports = () => getS()?.diagnosticReports || [];
  const getCentres = () => getS()?.diagnosticCentres || [];
  const getCatalogue = () => getS()?.diagnosticCatalogue || [];
  const getStats = () => getS()?.diagnosticStats || {
    total_requests: 0, pending_referrals: 0, referred: 0, reports_received: 0,
    completed_requests: 0, total_referrals: 0, total_reports: 0, pending_reviews: 0,
    completed_reports: 0, abnormal_reports: 0, total_centres: 0, total_catalogue_tests: 0
  };

  const esc = (t) => {
    if (t === undefined || t === null) return '';
    return String(t).replace(/[&<>"']/g, c => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]));
  };

  const fmtDate = (dStr) => {
    if (!dStr) return '—';
    try {
      const parts = dStr.slice(0, 10).split('-');
      if (parts.length === 3) {
        const d = new Date(parts[0], parts[1] - 1, parts[2]);
        return d.toLocaleDateString('en-IN', { day: '2-digit', month: 'short', year: 'numeric' });
      }
      return dStr;
    } catch (e) {
      return dStr;
    }
  };

  const getPriorityBadge = (p) => {
    p = p || 'Routine';
    if (p === 'High') {
      return `<span style="display:inline-flex;align-items:center;gap:4px;background:#FEE2E2;color:#991B1B;border:1px solid #FCA5A5;padding:2px 8px;border-radius:12px;font-size:11px;font-weight:700;"><span style="width:6px;height:6px;border-radius:50%;background:#DC2626;"></span> High</span>`;
    }
    if (p === 'Urgent') {
      return `<span style="display:inline-flex;align-items:center;gap:4px;background:#FEF3C7;color:#92400E;border:1px solid #FCD34D;padding:2px 8px;border-radius:12px;font-size:11px;font-weight:700;"><span style="width:6px;height:6px;border-radius:50%;background:#F59E0B;"></span> Urgent</span>`;
    }
    return `<span style="display:inline-flex;align-items:center;gap:4px;background:#E0F2FE;color:#075985;border:1px solid #BAE6FD;padding:2px 8px;border-radius:12px;font-size:11px;font-weight:600;"><span style="width:6px;height:6px;border-radius:50%;background:#0284C7;"></span> Routine</span>`;
  };

  const getStatusBadge = (s) => {
    s = s || 'Requested';
    if (s === 'Requested') {
      return `<span style="background:#EFF6FF;color:#1D4ED8;border:1px solid #BFDBFE;padding:3px 9px;border-radius:12px;font-size:11.5px;font-weight:600;display:inline-block;">Requested</span>`;
    }
    if (s === 'Referred' || s === 'Sent') {
      return `<span style="background:#F5F3FF;color:#6D28D9;border:1px solid #DDD6FE;padding:3px 9px;border-radius:12px;font-size:11.5px;font-weight:600;display:inline-block;">Referred</span>`;
    }
    if (s === 'Report Received' || s === 'Pending Review') {
      return `<span style="background:#FFFBEB;color:#B45309;border:1px solid #FDE68A;padding:3px 9px;border-radius:12px;font-size:11.5px;font-weight:600;display:inline-block;">Report Received</span>`;
    }
    if (s === 'Completed' || s === 'Reviewed & Completed') {
      return `<span style="background:#ECFDF5;color:#047857;border:1px solid #A7F3D0;padding:3px 9px;border-radius:12px;font-size:11.5px;font-weight:600;display:inline-block;">Completed</span>`;
    }
    if (s === 'Cancelled') {
      return `<span style="background:#F1F5F9;color:#64748B;border:1px solid #CBD5E1;padding:3px 9px;border-radius:12px;font-size:11.5px;font-weight:600;display:inline-block;">Cancelled</span>`;
    }
    return `<span style="background:#F1F5F9;color:#475569;padding:3px 9px;border-radius:12px;font-size:11.5px;font-weight:600;">${esc(s)}</span>`;
  };

  // Helper to show modal via main application modal helper
  const showModal = (title, bodyHtml, footerHtml = '') => {
    const d = document.getElementById('dialog');
    if (!d) return;
    d.className = 'modal-dash-form';
    d.style.cssText = '';
    d.innerHTML = `
      <div class="modal-head" style="margin-bottom:14px;padding-bottom:10px;border-bottom:1.5px solid var(--border);display:flex;justify-content:space-between;align-items:center;flex-shrink:0;">
        <div>
          <span class="eyebrow" style="color:var(--primary);font-size:10px;font-weight:700;letter-spacing:0.5px;">HOSPAI DIAGNOSTICS &amp; LABS</span>
          <h2 style="margin:3px 0 0;font-size:17.5px;font-weight:700;color:var(--text-primary);display:flex;align-items:center;gap:8px;">
            <span style="display:inline-flex;align-items:center;justify-content:center;width:28px;height:28px;border-radius:4px;background:#e6f4f2;color:#168F88;font-size:15px;">🧪</span>
            <span>${esc(title)}</span>
          </h2>
        </div>
        <button type="button" class="icon" onclick="document.getElementById('dialog').close()" title="Close form" style="font-size:20px;cursor:pointer;width:28px;height:28px;border:none;background:transparent;color:#94a3b8;line-height:1;display:inline-flex;align-items:center;justify-content:center;">&times;</button>
      </div>
      <div class="dash-card-form-body" style="flex:1 1 auto;overflow-y:auto;overflow-x:hidden;padding-right:4px;">
        ${bodyHtml}
      </div>
      ${footerHtml ? `
        <div class="modal-foot" style="margin-top:14px;padding-top:12px;border-top:1.5px solid var(--border);display:flex;justify-content:flex-end;align-items:center;gap:10px;flex-shrink:0;">
          ${footerHtml}
        </div>
      ` : ''}
    `;
    if (typeof d.showModal === 'function') {
      d.showModal();
    } else {
      d.setAttribute('open', 'true');
    }
  };

  const closeModal = () => {
    const d = document.getElementById('dialog');
    if (d && typeof d.close === 'function') d.close();
  };

  // Render Canvas Trend Chart
  function renderTrendCanvas() {
    setTimeout(() => {
      const cv = document.getElementById('diagTrendChart');
      if (!cv) return;
      const ctx = cv.getContext('2d');
      const w = cv.width = cv.clientWidth || 600;
      const h = cv.height = cv.clientHeight || 200;
      ctx.clearRect(0, 0, w, h);

      // Generate 14-day sample points based on real requests
      const days = 14;
      const reqCounts = [];
      const rptCounts = [];
      const labels = [];
      const today = new Date();

      const allReqs = getRequests();
      const allRpts = getReports();

      for (let i = days - 1; i >= 0; i--) {
        const d = new Date(today);
        d.setDate(d.getDate() - i);
        const iso = d.toISOString().slice(0, 10);
        labels.push(d.toLocaleDateString('en-IN', { day: 'numeric', month: 'short' }));
        reqCounts.push(allReqs.filter(r => (r.request_date || '').startsWith(iso)).length);
        rptCounts.push(allRpts.filter(r => (r.report_date || '').startsWith(iso)).length);
      }

      // Add minimum visual baseline if fresh DB
      const maxVal = Math.max(5, ...reqCounts, ...rptCounts) + 1;
      const padX = 40;
      const padY = 25;
      const innerW = w - padX * 2;
      const innerH = h - padY * 2;

      // Draw Grid lines
      ctx.strokeStyle = '#f1f5f9';
      ctx.lineWidth = 1;
      for (let s = 0; s <= 4; s++) {
        const y = padY + (innerH / 4) * s;
        ctx.beginPath();
        ctx.moveTo(padX, y);
        ctx.lineTo(w - padX, y);
        ctx.stroke();

        ctx.fillStyle = '#94a3b8';
        ctx.font = '10px sans-serif';
        ctx.textAlign = 'right';
        ctx.fillText(Math.round(maxVal - (maxVal / 4) * s), padX - 8, y + 3);
      }

      // Plot line helper
      function drawLine(data, color, fillAlpha) {
        ctx.beginPath();
        const coords = [];
        for (let i = 0; i < data.length; i++) {
          const x = padX + (innerW / (data.length - 1)) * i;
          const y = padY + innerH - (data[i] / maxVal) * innerH;
          coords.push({ x, y });
          if (i === 0) ctx.moveTo(x, y);
          else ctx.lineTo(x, y);
        }
        ctx.strokeStyle = color;
        ctx.lineWidth = 2.5;
        ctx.stroke();

        // Area fill
        ctx.lineTo(coords[coords.length - 1].x, padY + innerH);
        ctx.lineTo(coords[0].x, padY + innerH);
        ctx.closePath();
        ctx.fillStyle = fillAlpha;
        ctx.fill();

        // Points
        coords.forEach(pt => {
          ctx.beginPath();
          ctx.arc(pt.x, pt.y, 3.5, 0, Math.PI * 2);
          ctx.fillStyle = '#fff';
          ctx.fill();
          ctx.strokeStyle = color;
          ctx.lineWidth = 2;
          ctx.stroke();
        });
      }

      drawLine(reqCounts, '#168F88', 'rgba(22, 143, 136, 0.08)');
      drawLine(rptCounts, '#8B5CF6', 'rgba(139, 92, 246, 0.06)');
    }, 50);
  }

  // ===========================================================================
  // SUBMODULE 1: LAB DASHBOARD
  // ===========================================================================
  
  // ===========================================================================
  // LAB DASHBOARD VIEW FORMS (VIEW MODE - NO REDIRECT)
  // Matches HospAI Clinic Dashboard View Form modal specification
  // ===========================================================================

  function openLabDashboardCardForm(cardKey, initialTab = 'All') {
    labFormActiveKey = cardKey;
    labCardTab = initialTab;
    renderLabDashboardCardForm();
  }

  function renderLabDashboardCardForm() {
    const dlg = document.getElementById('dialog');
    if (!dlg) return;

    const stats = getStats();
    const reqs = getRequests();
    const refs = getReferrals();
    const rpts = getReports();
    const centres = getCentres();
    const cat = getCatalogue();

    let formTitle = "Lab & Diagnostics Details Form";
    let badgeLabel = "View Only";

    if (labFormActiveKey === 'total_requests') {
      formTitle = "Diagnostic Requisitions & Test Orders Form";
      badgeLabel = `${stats.total_requests} Requisitions`;
    } else if (labFormActiveKey === 'pending_referrals') {
      formTitle = "Pending External Lab Referrals Form";
      badgeLabel = `${stats.pending_referrals} Awaiting Referral`;
    } else if (labFormActiveKey === 'referred') {
      formTitle = "External Lab Referrals & Dispatch Tracking Form";
      badgeLabel = `${stats.referred} With Partner Labs`;
    } else if (labFormActiveKey === 'pending_reviews') {
      formTitle = "Diagnostic Reports & Clinical Review Form";
      badgeLabel = `${stats.pending_reviews} Pending Sign-off`;
    } else if (labFormActiveKey === 'completed') {
      formTitle = "Completed Diagnostic Investigations Archive Form";
      badgeLabel = `${stats.completed_requests} Completed`;
    } else if (labFormActiveKey === 'partner_labs') {
      formTitle = "Partner Diagnostic Centres Directory Form";
      badgeLabel = `${centres.length} NABL Accredited Labs`;
    } else if (labFormActiveKey === 'activity_trend') {
      formTitle = "Daily Diagnostic Activity & Volume Form";
      badgeLabel = "30-Day Activity Ledger";
    }

    dlg.className = 'modal-dash-form';
    dlg.innerHTML = `
      <div class="modal-head" style="margin-bottom:10px;padding-bottom:10px;border-bottom:1.5px solid var(--border);">
        <div>
          <span class="eyebrow" style="color:var(--primary);font-size:10px;font-weight:700;letter-spacing:0.5px;">HOSPAI CLINIC DASHBOARD · VIEW FORM</span>
          <h2 style="margin:3px 0 0;font-size:17.5px;font-weight:700;color:var(--text-primary);display:flex;align-items:center;gap:8px;flex-wrap:wrap;">
            <span>${esc(formTitle)}</span>
            <span class="badge" style="background:#ccfbf1;color:#0f766e;font-size:11.5px;padding:2px 8px;border-radius:6px;font-weight:700;">${esc(badgeLabel)}</span>
            <span class="badge" style="background:#F1F5F9;color:#64748B;font-size:10.5px;padding:2px 7px;border-radius:6px;font-weight:600;">View Mode (No Redirect)</span>
          </h2>
        </div>
        <button type="button" class="icon" data-action="dismiss" title="Close form" style="font-size:18px;cursor:pointer;width:28px;height:28px;">×</button>
      </div>

      <!-- View-Only Info Bar -->
      <div style="background:#F0FDF4;border:1px solid #BBF7D0;border-radius:7px;padding:7px 12px;margin-bottom:12px;display:flex;align-items:center;justify-content:space-between;flex-wrap:wrap;gap:6px;">
        <div style="font-size:12px;color:#166534;display:flex;align-items:center;gap:6px;">
          <span style="font-size:13px;">📋</span>
          <span>Displaying live clinical records in view form • Sidebar navigation remains on <strong>Dashboard</strong></span>
        </div>
        <div style="display:flex;align-items:center;gap:6px;">
          <button type="button" class="btn-outline-primary small" data-action="lab-pin-subcard" data-value="${labFormActiveKey}" style="font-size:11px;padding:2px 8px;border-radius:5px;">
            📌 Pin as Sub-Card on Dashboard
          </button>
        </div>
      </div>

      <!-- Form Content -->
      <div class="dash-card-form-body" style="max-height:48vh;overflow-y:auto;padding-right:4px;">
        ${renderLabDashboardCardDetail(labFormActiveKey, true)}
      </div>

      <!-- Modal Footer -->
      <div class="modal-foot" style="margin-top:12px;padding-top:10px;border-top:1.5px solid var(--border);display:flex;justify-content:space-between;align-items:center;">
        <span style="font-size:12px;color:var(--text-secondary);">Form View Mode · Read-only access · No page redirection</span>
        <button type="button" class="btn-primary" data-action="dismiss" style="padding:6px 18px;font-size:12.5px;border-radius:6px;">Close Form</button>
      </div>
    `;

    try {
      if (!dlg.open) dlg.showModal();
    } catch (_) {}
  }

  function renderLabDashboardSubCard(cardKey) {
    const stats = getStats();
    let cardTitle = "Detailed View";
    let badgeLabel = "Sub-Card View";

    if (cardKey === 'total_requests') {
      cardTitle = "Diagnostic Requisitions & Test Orders Breakdown";
      badgeLabel = `${stats.total_requests} Requisitions`;
    } else if (cardKey === 'pending_referrals') {
      cardTitle = "Pending External Lab Referrals Breakdown";
      badgeLabel = `${stats.pending_referrals} Awaiting Referral`;
    } else if (cardKey === 'referred') {
      cardTitle = "External Lab Referrals & Dispatch Tracking Breakdown";
      badgeLabel = `${stats.referred} With Partner Labs`;
    } else if (cardKey === 'pending_reviews') {
      cardTitle = "Diagnostic Reports & Clinical Review Breakdown";
      badgeLabel = `${stats.pending_reviews} Pending Sign-off`;
    } else if (cardKey === 'completed') {
      cardTitle = "Completed Diagnostic Investigations Archive";
      badgeLabel = `${stats.completed_requests} Completed`;
    } else if (cardKey === 'partner_labs') {
      cardTitle = "Partner Diagnostic Centres Directory Details";
      badgeLabel = "Partner Labs";
    } else if (cardKey === 'activity_trend') {
      cardTitle = "Daily Diagnostic Activity & Volume Breakdown";
      badgeLabel = "30-Day Activity";
    }

    return `
      <div class="kpi-subcard-container" id="lab-active-subcard" style="margin-bottom:22px;background:#fff;border:1px solid #168F88;border-radius:12px;padding:16px 20px;box-shadow:0 4px 12px rgba(22,143,136,0.08);">
        <div class="kpi-subcard-header" style="display:flex;justify-content:space-between;align-items:center;margin-bottom:14px;border-bottom:1px solid #e2e8f0;padding-bottom:10px;">
          <div style="display:flex;align-items:center;gap:10px;flex-wrap:wrap;">
            <span style="font-size:16px;">🧪</span>
            <h3 style="margin:0;font-size:15.5px;font-weight:700;color:var(--text-primary);">${esc(cardTitle)}</h3>
            <span class="badge" style="background:#ccfbf1;color:#0f766e;font-weight:700;padding:3px 10px;border-radius:6px;font-size:11.5px;">
              ${esc(badgeLabel)}
            </span>
            <span class="badge" style="background:#f1f5f9;color:#64748b;font-weight:600;padding:3px 8px;border-radius:6px;font-size:11px;">
              Inline Sub-Card (Not Redirecting)
            </span>
          </div>
          <div style="display:flex;align-items:center;gap:8px;">
            <button type="button" class="btn-outline-primary small" data-action="lab-open-card-form" data-card-key="${cardKey}" title="Open as full form view modal">
              ⛶ Open Form View
            </button>
            <button type="button" class="btn-subcard-close" data-action="lab-close-subcard" title="Close Sub-Card">
              <svg width="13" height="13" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.5"><line x1="18" y1="6" x2="6" y2="18"/><line x1="6" y1="6" x2="18" y2="18"/></svg>
              <span>Close Sub-Card</span>
            </button>
          </div>
        </div>
        <div class="kpi-subcard-body">
          ${renderLabDashboardCardDetail(cardKey, false)}
        </div>
      </div>
    `;
  }

  function renderLabDashboardCardDetail(cardKey, isModal = false) {
    const stats = getStats();
    const reqs = getRequests();
    const refs = getReferrals();
    const rpts = getReports();
    const centres = getCentres();
    const cat = getCatalogue();
    const todayStr = new Date().toISOString().slice(0, 10);

    // =========================================================================
    // 1. TOTAL REQUESTS
    // =========================================================================
    if (cardKey === 'total_requests') {
      let list = reqs;
      if (labCardTab === 'Pending') list = reqs.filter(r => r.status === 'Requested');
      else if (labCardTab === 'Referred') list = reqs.filter(r => r.status === 'Referred' || r.status === 'Sample Collected');
      else if (labCardTab === 'Reports Received') list = reqs.filter(r => r.status === 'Report Received');
      else if (labCardTab === 'Completed') list = reqs.filter(r => r.status === 'Completed');

      return `
        <div class="dash-card-detail-panel">
          <!-- 5-Column Summary Fields Box -->
          <div style="display:grid;grid-template-columns:repeat(5, minmax(0, 1fr));gap:10px;margin-bottom:14px;background:#F8FAF9;padding:12px 14px;border-radius:8px;border:1px solid var(--border);">
            <div>
              <div style="font-size:11px;color:var(--text-secondary);font-weight:600;text-transform:uppercase;">TOTAL ORDERS</div>
              <div style="font-size:13px;font-weight:700;color:var(--text-primary);margin-top:2px;">${stats.total_requests} requisitions</div>
            </div>
            <div>
              <div style="font-size:11px;color:#1D4ED8;font-weight:600;text-transform:uppercase;">PENDING REFERRAL</div>
              <div style="font-size:13px;font-weight:700;color:#1D4ED8;margin-top:2px;">${stats.pending_referrals} orders</div>
            </div>
            <div>
              <div style="font-size:11px;color:#7C3AED;font-weight:600;text-transform:uppercase;">WITH EXTERNAL LABS</div>
              <div style="font-size:13px;font-weight:700;color:#7C3AED;margin-top:2px;">${stats.referred} sent</div>
            </div>
            <div>
              <div style="font-size:11px;color:#D97706;font-weight:600;text-transform:uppercase;">REPORTS RECEIVED</div>
              <div style="font-size:13px;font-weight:700;color:#D97706;margin-top:2px;">${stats.reports_received} reports</div>
            </div>
            <div>
              <div style="font-size:11px;color:#059669;font-weight:600;text-transform:uppercase;">COMPLETED ARCHIVE</div>
              <div style="font-size:13px;font-weight:700;color:#059669;margin-top:2px;">${stats.completed_requests} signed</div>
            </div>
          </div>

          <!-- Filter Tabs -->
          <div class="queue-tabs-bar" style="margin:10px 0 14px;">
            <button type="button" class="queue-tab-btn ${labCardTab === 'All' ? 'active' : ''}" data-action="lab-card-set-tab" data-value="All">All Requests (${reqs.length})</button>
            <button type="button" class="queue-tab-btn ${labCardTab === 'Pending' ? 'active' : ''}" data-action="lab-card-set-tab" data-value="Pending">Pending Referral (${stats.pending_referrals})</button>
            <button type="button" class="queue-tab-btn ${labCardTab === 'Referred' ? 'active' : ''}" data-action="lab-card-set-tab" data-value="Referred">With Lab (${stats.referred})</button>
            <button type="button" class="queue-tab-btn ${labCardTab === 'Reports Received' ? 'active' : ''}" data-action="lab-card-set-tab" data-value="Reports Received">Reports Received (${stats.reports_received})</button>
            <button type="button" class="queue-tab-btn ${labCardTab === 'Completed' ? 'active' : ''}" data-action="lab-card-set-tab" data-value="Completed">Completed (${stats.completed_requests})</button>
          </div>

          <!-- Structured Table -->
          <div style="overflow-x:auto;">
            <table class="queue-table" style="width:100%;">
              <thead>
                <tr>
                  <th>REQ #</th>
                  <th>DATE</th>
                  <th>PATIENT</th>
                  <th>PRESCRIBED TESTS</th>
                  <th>CATEGORY</th>
                  <th>PRIORITY</th>
                  <th>REFERRED LAB</th>
                  <th>STATUS</th>
                </tr>
              </thead>
              <tbody>
                ${list.length > 0 ? list.map(r => `
                  <tr>
                    <td><strong style="color:#168F88;font-size:12.5px;">${esc(r.request_number)}</strong></td>
                    <td>${fmtDate(r.request_date)}</td>
                    <td>
                      <strong style="color:var(--text-primary);display:block;font-size:13.5px;">${esc(r.patient_name)}</strong>
                      <span style="font-size:11px;color:var(--text-secondary);">${esc(r.patient_code)}</span>
                    </td>
                    <td>${(r.items || []).map(i => `<span style="background:#f1f5f9;color:#334155;font-size:11px;padding:2px 6px;border-radius:4px;margin-right:4px;display:inline-block;">${esc(i.test_name)}</span>`).join('') || '—'}</td>
                    <td>${esc(r.category || 'Clinical Pathology')}</td>
                    <td>${getPriorityBadge(r.priority)}</td>
                    <td><strong>${esc(r.referred_lab_name || 'Direct / Walk-in')}</strong></td>
                    <td>${getStatusBadge(r.status)}</td>
                  </tr>
                `).join('') : `<tr><td colspan="8" style="text-align:center;padding:32px;color:var(--text-secondary);">No diagnostic requisitions match this status filter.</td></tr>`}
              </tbody>
            </table>
          </div>
        </div>
      `;
    }

    // =========================================================================
    // 2. PENDING REFERRALS
    // =========================================================================
    if (cardKey === 'pending_referrals') {
      const pendingReqs = reqs.filter(r => r.status === 'Requested');
      const urgentReqs = pendingReqs.filter(r => r.priority === 'Urgent' || r.priority === 'Stat');
      const routineReqs = pendingReqs.filter(r => r.priority !== 'Urgent' && r.priority !== 'Stat');

      let list = pendingReqs;
      if (labCardTab === 'Urgent') list = urgentReqs;
      else if (labCardTab === 'Routine') list = routineReqs;

      return `
        <div class="dash-card-detail-panel">
          <!-- 5-Column Summary Fields Box -->
          <div style="display:grid;grid-template-columns:repeat(5, minmax(0, 1fr));gap:10px;margin-bottom:14px;background:#F8FAF9;padding:12px 14px;border-radius:8px;border:1px solid var(--border);">
            <div>
              <div style="font-size:11px;color:var(--text-secondary);font-weight:600;text-transform:uppercase;">PENDING DISPATCH</div>
              <div style="font-size:13px;font-weight:700;color:#1D4ED8;margin-top:2px;">${pendingReqs.length} orders</div>
            </div>
            <div>
              <div style="font-size:11px;color:#DC2626;font-weight:600;text-transform:uppercase;">STAT / URGENT</div>
              <div style="font-size:13px;font-weight:700;color:#DC2626;margin-top:2px;">${urgentReqs.length} critical</div>
            </div>
            <div>
              <div style="font-size:11px;color:var(--text-secondary);font-weight:600;text-transform:uppercase;">ROUTINE ORDERS</div>
              <div style="font-size:13px;font-weight:700;color:var(--text-primary);margin-top:2px;">${routineReqs.length} orders</div>
            </div>
            <div>
              <div style="font-size:11px;color:#168F88;font-weight:600;text-transform:uppercase;">PARTNER LABS READY</div>
              <div style="font-size:13px;font-weight:700;color:#168F88;margin-top:2px;">${centres.length} centres</div>
            </div>
            <div>
              <div style="font-size:11px;color:var(--text-secondary);font-weight:600;text-transform:uppercase;">TEST CATALOGUE</div>
              <div style="font-size:13px;font-weight:700;color:var(--text-primary);margin-top:2px;">${cat.length} investigations</div>
            </div>
          </div>

          <!-- Filter Tabs -->
          <div class="queue-tabs-bar" style="margin:10px 0 14px;">
            <button type="button" class="queue-tab-btn ${labCardTab === 'All' ? 'active' : ''}" data-action="lab-card-set-tab" data-value="All">All Pending (${pendingReqs.length})</button>
            <button type="button" class="queue-tab-btn ${labCardTab === 'Urgent' ? 'active' : ''}" data-action="lab-card-set-tab" data-value="Urgent">Stat / Urgent (${urgentReqs.length})</button>
            <button type="button" class="queue-tab-btn ${labCardTab === 'Routine' ? 'active' : ''}" data-action="lab-card-set-tab" data-value="Routine">Routine (${routineReqs.length})</button>
          </div>

          <!-- Structured Table -->
          <div style="overflow-x:auto;">
            <table class="queue-table" style="width:100%;">
              <thead>
                <tr>
                  <th>REQ #</th>
                  <th>DATE</th>
                  <th>PATIENT</th>
                  <th>TESTS PRESCRIBED</th>
                  <th>CLINICAL INDICATION</th>
                  <th>PRIORITY</th>
                  <th>STATUS</th>
                </tr>
              </thead>
              <tbody>
                ${list.length > 0 ? list.map(r => `
                  <tr>
                    <td><strong style="color:#168F88;font-size:12.5px;">${esc(r.request_number)}</strong></td>
                    <td>${fmtDate(r.request_date)}</td>
                    <td>
                      <strong style="color:var(--text-primary);display:block;font-size:13.5px;">${esc(r.patient_name)}</strong>
                      <span style="font-size:11px;color:var(--text-secondary);">${esc(r.patient_code)}</span>
                    </td>
                    <td>${(r.items || []).map(i => `<span style="background:#f1f5f9;color:#334155;font-size:11px;padding:2px 6px;border-radius:4px;margin-right:4px;display:inline-block;">${esc(i.test_name)}</span>`).join('') || '—'}</td>
                    <td style="max-width:240px;font-size:12px;color:var(--text-secondary);">${esc(r.clinical_indication || 'Standard diagnostic workup')}</td>
                    <td>${getPriorityBadge(r.priority)}</td>
                    <td><span class="badge-status waiting">Pending Referral</span></td>
                  </tr>
                `).join('') : `<tr><td colspan="7" style="text-align:center;padding:32px;color:var(--text-secondary);">No pending referrals awaiting dispatch.</td></tr>`}
              </tbody>
            </table>
          </div>
        </div>
      `;
    }

    // =========================================================================
    // 3. REFERRED / SENT TO EXTERNAL LABS
    // =========================================================================
    if (cardKey === 'referred') {
      const activeRefs = refs.filter(rf => rf.status !== 'Completed' && rf.status !== 'Cancelled');
      let list = activeRefs;
      if (labCardTab === 'Sample Collected') list = activeRefs.filter(rf => rf.status === 'Sample Collected');
      else if (labCardTab === 'In Transit') list = activeRefs.filter(rf => rf.status === 'Sent to Lab' || rf.status === 'Sample Dispatched');

      return `
        <div class="dash-card-detail-panel">
          <!-- 5-Column Summary Fields Box -->
          <div style="display:grid;grid-template-columns:repeat(5, minmax(0, 1fr));gap:10px;margin-bottom:14px;background:#F8FAF9;padding:12px 14px;border-radius:8px;border:1px solid var(--border);">
            <div>
              <div style="font-size:11px;color:var(--text-secondary);font-weight:600;text-transform:uppercase;">ACTIVE REFERRALS</div>
              <div style="font-size:13px;font-weight:700;color:#7C3AED;margin-top:2px;">${stats.referred} sent</div>
            </div>
            <div>
              <div style="font-size:11px;color:#0284c7;font-weight:600;text-transform:uppercase;">PARTNER LABS</div>
              <div style="font-size:13px;font-weight:700;color:#0284c7;margin-top:2px;">${centres.length} centres</div>
            </div>
            <div>
              <div style="font-size:11px;color:#D97706;font-weight:600;text-transform:uppercase;">AWAITING RESULTS</div>
              <div style="font-size:13px;font-weight:700;color:#D97706;margin-top:2px;">${stats.referred} in analysis</div>
            </div>
            <div>
              <div style="font-size:11px;color:#059669;font-weight:600;text-transform:uppercase;">AVG TURNAROUND</div>
              <div style="font-size:13px;font-weight:700;color:#059669;margin-top:2px;">24 - 48 Hours</div>
            </div>
            <div>
              <div style="font-size:11px;color:var(--text-secondary);font-weight:600;text-transform:uppercase;">COURIER DISPATCH</div>
              <div style="font-size:13px;font-weight:700;color:var(--text-primary);margin-top:2px;">Scheduled Pickups</div>
            </div>
          </div>

          <!-- Filter Tabs -->
          <div class="queue-tabs-bar" style="margin:10px 0 14px;">
            <button type="button" class="queue-tab-btn ${labCardTab === 'All' ? 'active' : ''}" data-action="lab-card-set-tab" data-value="All">All Referred (${activeRefs.length})</button>
            <button type="button" class="queue-tab-btn ${labCardTab === 'Sample Collected' ? 'active' : ''}" data-action="lab-card-set-tab" data-value="Sample Collected">Sample Collected</button>
            <button type="button" class="queue-tab-btn ${labCardTab === 'In Transit' ? 'active' : ''}" data-action="lab-card-set-tab" data-value="In Transit">Dispatched / Transit</button>
          </div>

          <!-- Structured Table -->
          <div style="overflow-x:auto;">
            <table class="queue-table" style="width:100%;">
              <thead>
                <tr>
                  <th>REF #</th>
                  <th>DISPATCH DATE</th>
                  <th>PATIENT</th>
                  <th>PARTNER LAB</th>
                  <th>INVESTIGATIONS REFERRED</th>
                  <th>SAMPLE STATUS</th>
                  <th>STATUS</th>
                </tr>
              </thead>
              <tbody>
                ${list.length > 0 ? list.map(rf => `
                  <tr>
                    <td><strong style="color:#7C3AED;font-size:12.5px;">${esc(rf.referral_number)}</strong></td>
                    <td>${fmtDate(rf.referral_date)}</td>
                    <td>
                      <strong style="color:var(--text-primary);display:block;font-size:13.5px;">${esc(rf.patient_name)}</strong>
                      <span style="font-size:11px;color:var(--text-secondary);">${esc(rf.patient_code)}</span>
                    </td>
                    <td><strong style="color:var(--text-primary);">${esc(rf.lab_centre_name)}</strong></td>
                    <td>${(rf.tests || []).map(t => `<span style="background:#f1f5f9;color:#334155;font-size:11px;padding:2px 6px;border-radius:4px;margin-right:4px;">${esc(t.test_name)}</span>`).join('') || 'Prescribed Tests'}</td>
                    <td><span class="badge" style="background:#EFF6FF;color:#1D4ED8;font-weight:600;font-size:11px;">${esc(rf.sample_status || 'Collected')}</span></td>
                    <td>${getStatusBadge(rf.status)}</td>
                  </tr>
                `).join('') : `<tr><td colspan="7" style="text-align:center;padding:32px;color:var(--text-secondary);">No referred investigations in this view.</td></tr>`}
              </tbody>
            </table>
          </div>
        </div>
      `;
    }

    // =========================================================================
    // 4. REPORTS RECEIVED / PENDING DOCTOR REVIEW
    // =========================================================================
    if (cardKey === 'pending_reviews') {
      const pendingRpts = rpts.filter(rp => rp.doctor_review_status !== 'Reviewed' && rp.doctor_review_status !== 'Signed');
      const reviewedRpts = rpts.filter(rp => rp.doctor_review_status === 'Reviewed' || rp.doctor_review_status === 'Signed');
      const abnormalRpts = rpts.filter(rp => rp.has_abnormal_findings);

      let list = rpts;
      if (labCardTab === 'Pending') list = pendingRpts;
      else if (labCardTab === 'Reviewed') list = reviewedRpts;
      else if (labCardTab === 'Abnormal') list = abnormalRpts;

      return `
        <div class="dash-card-detail-panel">
          <!-- 5-Column Summary Fields Box -->
          <div style="display:grid;grid-template-columns:repeat(5, minmax(0, 1fr));gap:10px;margin-bottom:14px;background:#F8FAF9;padding:12px 14px;border-radius:8px;border:1px solid var(--border);">
            <div>
              <div style="font-size:11px;color:var(--text-secondary);font-weight:600;text-transform:uppercase;">TOTAL REPORTS</div>
              <div style="font-size:13px;font-weight:700;color:var(--text-primary);margin-top:2px;">${rpts.length} reports</div>
            </div>
            <div>
              <div style="font-size:11px;color:#D97706;font-weight:600;text-transform:uppercase;">PENDING REVIEW</div>
              <div style="font-size:13px;font-weight:700;color:#D97706;margin-top:2px;">${stats.pending_reviews} unsigned</div>
            </div>
            <div>
              <div style="font-size:11px;color:#059669;font-weight:600;text-transform:uppercase;">DOCTOR REVIEWED</div>
              <div style="font-size:13px;font-weight:700;color:#059669;margin-top:2px;">${reviewedRpts.length} signed</div>
            </div>
            <div>
              <div style="font-size:11px;color:#DC2626;font-weight:600;text-transform:uppercase;">ABNORMAL FLAGS</div>
              <div style="font-size:13px;font-weight:700;color:#DC2626;margin-top:2px;">${abnormalRpts.length} flagged</div>
            </div>
            <div>
              <div style="font-size:11px;color:#0284c7;font-weight:600;text-transform:uppercase;">PARTNER LABS</div>
              <div style="font-size:13px;font-weight:700;color:#0284c7;margin-top:2px;">${centres.length} centres</div>
            </div>
          </div>

          <!-- Filter Tabs -->
          <div class="queue-tabs-bar" style="margin:10px 0 14px;">
            <button type="button" class="queue-tab-btn ${labCardTab === 'All' ? 'active' : ''}" data-action="lab-card-set-tab" data-value="All">All Reports (${rpts.length})</button>
            <button type="button" class="queue-tab-btn ${labCardTab === 'Pending' ? 'active' : ''}" data-action="lab-card-set-tab" data-value="Pending">Pending Doctor Review (${pendingRpts.length})</button>
            <button type="button" class="queue-tab-btn ${labCardTab === 'Reviewed' ? 'active' : ''}" data-action="lab-card-set-tab" data-value="Reviewed">Doctor Reviewed (${reviewedRpts.length})</button>
            <button type="button" class="queue-tab-btn ${labCardTab === 'Abnormal' ? 'active' : ''}" data-action="lab-card-set-tab" data-value="Abnormal">Abnormal Findings (${abnormalRpts.length})</button>
          </div>

          <!-- Structured Table -->
          <div style="overflow-x:auto;">
            <table class="queue-table" style="width:100%;">
              <thead>
                <tr>
                  <th>REPORT #</th>
                  <th>REPORT DATE</th>
                  <th>PATIENT</th>
                  <th>INVESTIGATION / TEST</th>
                  <th>DIAGNOSTIC LAB</th>
                  <th>FINDINGS</th>
                  <th>REVIEW STATUS</th>
                </tr>
              </thead>
              <tbody>
                ${list.length > 0 ? list.map(rp => `
                  <tr>
                    <td><strong style="color:#D97706;font-size:12.5px;">${esc(rp.report_number)}</strong></td>
                    <td>${fmtDate(rp.report_date)}</td>
                    <td>
                      <strong style="color:var(--text-primary);display:block;font-size:13.5px;">${esc(rp.patient_name)}</strong>
                      <span style="font-size:11px;color:var(--text-secondary);">${esc(rp.patient_code)}</span>
                    </td>
                    <td><strong style="color:var(--text-primary);">${esc(rp.test_name)}</strong></td>
                    <td>${esc(rp.lab_centre_name || 'Partner Lab')}</td>
                    <td>
                      <span class="badge" style="background:${rp.has_abnormal_findings ? '#fee2e2' : '#ecfdf5'};color:${rp.has_abnormal_findings ? '#dc2626' : '#059669'};font-weight:700;font-size:11px;">
                        ${rp.has_abnormal_findings ? '⚠️ Abnormal' : '✓ Normal'}
                      </span>
                    </td>
                    <td>
                      <span class="badge-status ${rp.doctor_review_status === 'Reviewed' ? 'completed' : 'waiting'}">
                        ${esc(rp.doctor_review_status || 'Pending Review')}
                      </span>
                    </td>
                  </tr>
                `).join('') : `<tr><td colspan="7" style="text-align:center;padding:32px;color:var(--text-secondary);">No reports match this filter.</td></tr>`}
              </tbody>
            </table>
          </div>
        </div>
      `;
    }

    // =========================================================================
    // 5. COMPLETED INVESTIGATIONS
    // =========================================================================
    if (cardKey === 'completed') {
      const completedReqs = reqs.filter(r => r.status === 'Completed' || r.status === 'Report Received');
      let list = completedReqs;

      return `
        <div class="dash-card-detail-panel">
          <!-- 5-Column Summary Fields Box -->
          <div style="display:grid;grid-template-columns:repeat(5, minmax(0, 1fr));gap:10px;margin-bottom:14px;background:#F8FAF9;padding:12px 14px;border-radius:8px;border:1px solid var(--border);">
            <div>
              <div style="font-size:11px;color:var(--text-secondary);font-weight:600;text-transform:uppercase;">COMPLETED ORDERS</div>
              <div style="font-size:13px;font-weight:700;color:#059669;margin-top:2px;">${stats.completed_requests} tests</div>
            </div>
            <div>
              <div style="font-size:11px;color:var(--text-secondary);font-weight:600;text-transform:uppercase;">REPORTS ARCHIVED</div>
              <div style="font-size:13px;font-weight:700;color:var(--text-primary);margin-top:2px;">${rpts.length} reports</div>
            </div>
            <div>
              <div style="font-size:11px;color:#168F88;font-weight:600;text-transform:uppercase;">PARTNER LABS</div>
              <div style="font-size:13px;font-weight:700;color:#168F88;margin-top:2px;">${centres.length} centres</div>
            </div>
            <div>
              <div style="font-size:11px;color:#0284c7;font-weight:600;text-transform:uppercase;">PATIENTS SERVED</div>
              <div style="font-size:13px;font-weight:700;color:#0284c7;margin-top:2px;">${new Set(reqs.map(r => r.patient_id)).size} patients</div>
            </div>
            <div>
              <div style="font-size:11px;color:#059669;font-weight:600;text-transform:uppercase;">AUDIT COMPLIANCE</div>
              <div style="font-size:13px;font-weight:700;color:#059669;margin-top:2px;">100% On File</div>
            </div>
          </div>

          <!-- Filter Tabs -->
          <div class="queue-tabs-bar" style="margin:10px 0 14px;">
            <button type="button" class="queue-tab-btn active" data-action="lab-card-set-tab" data-value="All">All Completed Investigations (${completedReqs.length})</button>
          </div>

          <!-- Structured Table -->
          <div style="overflow-x:auto;">
            <table class="queue-table" style="width:100%;">
              <thead>
                <tr>
                  <th>REQ #</th>
                  <th>DATE</th>
                  <th>PATIENT</th>
                  <th>TESTS COMPLETED</th>
                  <th>CATEGORY</th>
                  <th>DIAGNOSTIC LAB</th>
                  <th>STATUS</th>
                </tr>
              </thead>
              <tbody>
                ${list.length > 0 ? list.map(r => `
                  <tr>
                    <td><strong style="color:#059669;font-size:12.5px;">${esc(r.request_number)}</strong></td>
                    <td>${fmtDate(r.request_date)}</td>
                    <td>
                      <strong style="color:var(--text-primary);display:block;font-size:13.5px;">${esc(r.patient_name)}</strong>
                      <span style="font-size:11px;color:var(--text-secondary);">${esc(r.patient_code)}</span>
                    </td>
                    <td>${(r.items || []).map(i => `<span style="background:#f1f5f9;color:#334155;font-size:11px;padding:2px 6px;border-radius:4px;margin-right:4px;">${esc(i.test_name)}</span>`).join('')}</td>
                    <td>${esc(r.category || 'Pathology')}</td>
                    <td>${esc(r.referred_lab_name || 'Partner Diagnostics')}</td>
                    <td><span class="badge-status completed">Archived &amp; Signed</span></td>
                  </tr>
                `).join('') : `<tr><td colspan="7" style="text-align:center;padding:32px;color:var(--text-secondary);">No completed investigations archived yet.</td></tr>`}
              </tbody>
            </table>
          </div>
        </div>
      `;
    }

    // =========================================================================
    // 6. PARTNER DIAGNOSTIC CENTRES
    // =========================================================================
    if (cardKey === 'partner_labs') {
      const activeCentres = centres.filter(c => c.active);
      let list = centres;
      if (labCardTab === 'Active') list = activeCentres;

      return `
        <div class="dash-card-detail-panel">
          <!-- 5-Column Summary Fields Box -->
          <div style="display:grid;grid-template-columns:repeat(5, minmax(0, 1fr));gap:10px;margin-bottom:14px;background:#F8FAF9;padding:12px 14px;border-radius:8px;border:1px solid var(--border);">
            <div>
              <div style="font-size:11px;color:var(--text-secondary);font-weight:600;text-transform:uppercase;">TOTAL PARTNER LABS</div>
              <div style="font-size:13px;font-weight:700;color:var(--text-primary);margin-top:2px;">${centres.length} centres</div>
            </div>
            <div>
              <div style="font-size:11px;color:#059669;font-weight:600;text-transform:uppercase;">ACTIVE PARTNERS</div>
              <div style="font-size:13px;font-weight:700;color:#059669;margin-top:2px;">${activeCentres.length} active</div>
            </div>
            <div>
              <div style="font-size:11px;color:#7C3AED;font-weight:600;text-transform:uppercase;">REFERRALS SENT</div>
              <div style="font-size:13px;font-weight:700;color:#7C3AED;margin-top:2px;">${refs.length} orders</div>
            </div>
            <div>
              <div style="font-size:11px;color:#0284c7;font-weight:600;text-transform:uppercase;">CATALOGUE TESTS</div>
              <div style="font-size:13px;font-weight:700;color:#0284c7;margin-top:2px;">${cat.length} investigations</div>
            </div>
            <div>
              <div style="font-size:11px;color:var(--text-secondary);font-weight:600;text-transform:uppercase;">ACCREDITATION</div>
              <div style="font-size:13px;font-weight:700;color:var(--text-primary);margin-top:2px;">NABL / ISO</div>
            </div>
          </div>

          <!-- Filter Tabs -->
          <div class="queue-tabs-bar" style="margin:10px 0 14px;">
            <button type="button" class="queue-tab-btn ${labCardTab === 'All' ? 'active' : ''}" data-action="lab-card-set-tab" data-value="All">All Partner Labs (${centres.length})</button>
            <button type="button" class="queue-tab-btn ${labCardTab === 'Active' ? 'active' : ''}" data-action="lab-card-set-tab" data-value="Active">Active Centres (${activeCentres.length})</button>
          </div>

          <!-- Structured Table -->
          <div style="overflow-x:auto;">
            <table class="queue-table" style="width:100%;">
              <thead>
                <tr>
                  <th>CENTRE NAME</th>
                  <th>CODE</th>
                  <th>CONTACT PERSON</th>
                  <th>PHONE &amp; EMAIL</th>
                  <th>ADDRESS / LOCATION</th>
                  <th>ACCREDITATION</th>
                  <th>STATUS</th>
                </tr>
              </thead>
              <tbody>
                ${list.length > 0 ? list.map(c => `
                  <tr>
                    <td>
                      <strong style="color:var(--text-primary);font-size:13.5px;display:block;">${esc(c.name)}</strong>
                      <span style="font-size:11px;color:var(--text-secondary);">${esc(c.speciality || 'Comprehensive Diagnostics')}</span>
                    </td>
                    <td><strong style="color:#168F88;">${esc(c.code)}</strong></td>
                    <td>${esc(c.contact_person || 'Laboratory In-Charge')}</td>
                    <td>
                      <div>📞 ${esc(c.contact_number || 'Direct Phone')}</div>
                      <div style="font-size:11px;color:var(--text-secondary);">${esc(c.email || '')}</div>
                    </td>
                    <td style="max-width:220px;font-size:12px;">${esc(c.address || 'Local City Hub')}</td>
                    <td><span class="badge" style="background:#eff6ff;color:#1d4ed8;font-weight:700;font-size:11px;">NABL Accredited</span></td>
                    <td><span class="badge-status ${c.active ? 'completed' : 'waiting'}">${c.active ? 'Active Partner' : 'Inactive'}</span></td>
                  </tr>
                `).join('') : `<tr><td colspan="7" style="text-align:center;padding:32px;color:var(--text-secondary);">No partner labs found.</td></tr>`}
              </tbody>
            </table>
          </div>
        </div>
      `;
    }

    // =========================================================================
    // 7. ACTIVITY TREND
    // =========================================================================
    if (cardKey === 'activity_trend') {
      const today = new Date();
      const dailyRows = [];
      for (let i = 0; i < 30; i++) {
        const d = new Date(today);
        d.setDate(d.getDate() - i);
        const iso = d.toISOString().slice(0, 10);
        const dayReqs = reqs.filter(r => (r.request_date || '').startsWith(iso)).length;
        const dayRefs = refs.filter(r => (r.referral_date || '').startsWith(iso)).length;
        const dayRpts = rpts.filter(r => (r.report_date || '').startsWith(iso)).length;
        dailyRows.push({ iso, dateLabel: d.toLocaleDateString('en-IN', { weekday: 'short', day: 'numeric', month: 'short' }), dayReqs, dayRefs, dayRpts });
      }

      return `
        <div class="dash-card-detail-panel">
          <!-- 5-Column Summary Fields Box -->
          <div style="display:grid;grid-template-columns:repeat(5, minmax(0, 1fr));gap:10px;margin-bottom:14px;background:#F8FAF9;padding:12px 14px;border-radius:8px;border:1px solid var(--border);">
            <div>
              <div style="font-size:11px;color:var(--text-secondary);font-weight:600;text-transform:uppercase;">TRACKING PERIOD</div>
              <div style="font-size:13px;font-weight:700;color:var(--text-primary);margin-top:2px;">Last 30 Days</div>
            </div>
            <div>
              <div style="font-size:11px;color:#168F88;font-weight:600;text-transform:uppercase;">TOTAL REQUISITIONS</div>
              <div style="font-size:13px;font-weight:700;color:#168F88;margin-top:2px;">${stats.total_requests} tests</div>
            </div>
            <div>
              <div style="font-size:11px;color:#7C3AED;font-weight:600;text-transform:uppercase;">DISPATCHED TO LABS</div>
              <div style="font-size:13px;font-weight:700;color:#7C3AED;margin-top:2px;">${stats.referred} referred</div>
            </div>
            <div>
              <div style="font-size:11px;color:#D97706;font-weight:600;text-transform:uppercase;">REPORTS RECEIVED</div>
              <div style="font-size:13px;font-weight:700;color:#D97706;margin-top:2px;">${stats.reports_received} received</div>
            </div>
            <div>
              <div style="font-size:11px;color:#059669;font-weight:600;text-transform:uppercase;">COMPLETED ARCHIVED</div>
              <div style="font-size:13px;font-weight:700;color:#059669;margin-top:2px;">${stats.completed_requests} signed</div>
            </div>
          </div>

          <!-- Structured Table -->
          <div style="overflow-x:auto;">
            <table class="queue-table" style="width:100%;">
              <thead>
                <tr>
                  <th>DATE &amp; DAY</th>
                  <th>REQUISITIONS PRESCRIBED</th>
                  <th>DISPATCHED TO LAB</th>
                  <th>REPORTS RECEIVED</th>
                  <th>ACTIVITY STATUS</th>
                </tr>
              </thead>
              <tbody>
                ${dailyRows.map(r => `
                  <tr>
                    <td><strong style="color:var(--text-primary);">${esc(r.dateLabel)}</strong> <span style="font-size:11px;color:var(--text-secondary);">(${r.iso})</span></td>
                    <td><strong style="color:#168F88;">${r.dayReqs}</strong> requisitions</td>
                    <td><strong style="color:#7C3AED;">${r.dayRefs}</strong> referred</td>
                    <td><strong style="color:#D97706;">${r.dayRpts}</strong> reports</td>
                    <td>
                      <span class="badge-status ${r.dayReqs > 0 || r.dayRpts > 0 ? 'completed' : 'upcoming'}">
                        ${r.dayReqs > 0 || r.dayRpts > 0 ? 'Active Clinical Volume' : 'Idle'}
                      </span>
                    </td>
                  </tr>
                `).join('')}
              </tbody>
            </table>
          </div>
        </div>
      `;
    }

    return '';
  }

  window.viewLabDashboard = function () {
    const stats = getStats();
    const reqs = getRequests().slice(0, 6);
    const centres = getCentres();
    const cat = getCatalogue();

    renderTrendCanvas();

    return `
      <div class="lab-dashboard-page" style="max-width:1240px;margin:0 auto;padding-bottom:50px;">
        <!-- Top Breadcrumbs & Page Header -->
        <div style="display:flex;justify-content:space-between;align-items:center;flex-wrap:wrap;gap:16px;margin-bottom:20px;">
          <div>
            <div style="font-size:12.5px;color:#64748b;margin-bottom:4px;display:flex;align-items:center;gap:6px;">
              <span>Lab & Diagnostics</span>
              <span style="color:#cbd5e1;">/</span>
              <span style="color:#0f172a;font-weight:600;">Dashboard</span>
            </div>
            <div style="display:flex;align-items:center;gap:12px;">
              <h1 class="page-title" style="margin:0;font-size:22px;font-weight:800;color:#0f172a;">Lab & Diagnostics Dashboard</h1>
              <span style="background:#e6f4f2;color:#168F88;border:1px solid #b2dfdb;font-size:11.5px;font-weight:700;padding:3px 10px;border-radius:20px;">External Referral System</span>
            </div>
            <p style="margin:4px 0 0;font-size:13.5px;color:#64748b;">
              Referral tracking, test requisitions, partner diagnostic centres & clinical investigations archive.
            </p>
          </div>
          <!-- Dashboard Action Controls -->
          <div style="display:flex;gap:10px;flex-wrap:wrap;align-items:center;">
            <button type="button" class="light" data-action="open-manage-partner-labs" style="display:inline-flex;align-items:center;gap:8px;background:#fff;border:1px solid #cbd5e1;color:#334155;font-weight:600;padding:9px 16px;border-radius:8px;cursor:pointer;">
              <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><path d="M17 21v-2a4 4 0 0 0-4-4H5a4 4 0 0 0-4 4v2"></path><circle cx="9" cy="7" r="4"></circle><path d="M23 21v-2a4 4 0 0 0-3-3.87"></path><path d="M16 3.13a4 4 0 0 1 0 7.75"></path></svg>
              Partner Labs (${centres.length})
            </button>
          </div>
        </div>

        <!-- 5 KPI Stat Cards (Click to open View Form Modal - No Redirect) -->
        <div style="display:grid;grid-template-columns:repeat(5, 1fr);gap:14px;margin-bottom:22px;">
          <!-- Card 1: Total Requests -->
          <div class="card lab-kpi-card ${labActiveCard === 'total_requests' ? 'kpi-active' : ''}" data-action="lab-open-card-form" data-card-key="total_requests"
               style="padding:16px 18px;border-radius:12px;background:#fff;border:1px solid #e2e8f0;box-shadow:0 1px 3px rgba(0,0,0,0.02);cursor:pointer;transition:transform 0.15s ease,box-shadow 0.15s ease;"
               onmouseover="this.style.transform='translateY(-2px)';this.style.boxShadow='0 6px 14px rgba(0,0,0,0.08)';"
               onmouseout="this.style.transform='none';this.style.boxShadow='0 1px 3px rgba(0,0,0,0.02)';"
               title="Click to open Diagnostic Requisitions Form (view mode, no redirect)">
            <div style="display:flex;justify-content:space-between;align-items:start;">
              <span style="font-size:12px;font-weight:600;color:#64748b;text-transform:uppercase;letter-spacing:0.5px;">Total Requests</span>
              <span style="width:30px;height:30px;border-radius:8px;background:#EFF6FF;color:#2563EB;display:inline-flex;align-items:center;justify-content:center;font-size:14px;">📝</span>
            </div>
            <div style="font-size:24px;font-weight:800;color:#0f172a;margin:10px 0 2px;">${stats.total_requests}</div>
            <div style="font-size:11.5px;color:#64748b;">Clinical requisitions</div>
          </div>

          <!-- Card 2: Pending Referral -->
          <div class="card lab-kpi-card ${labActiveCard === 'pending_referrals' ? 'kpi-active' : ''}" data-action="lab-open-card-form" data-card-key="pending_referrals"
               style="padding:16px 18px;border-radius:12px;background:#fff;border:1px solid #e2e8f0;box-shadow:0 1px 3px rgba(0,0,0,0.02);cursor:pointer;transition:transform 0.15s ease,box-shadow 0.15s ease;"
               onmouseover="this.style.transform='translateY(-2px)';this.style.boxShadow='0 6px 14px rgba(0,0,0,0.08)';"
               onmouseout="this.style.transform='none';this.style.boxShadow='0 1px 3px rgba(0,0,0,0.02)';"
               title="Click to open Pending Referrals Form (view mode, no redirect)">
            <div style="display:flex;justify-content:space-between;align-items:start;">
              <span style="font-size:12px;font-weight:600;color:#64748b;text-transform:uppercase;letter-spacing:0.5px;">Pending Referral</span>
              <span style="width:30px;height:30px;border-radius:8px;background:#EFF6FF;color:#1D4ED8;display:inline-flex;align-items:center;justify-content:center;font-size:14px;">⏳</span>
            </div>
            <div style="font-size:24px;font-weight:800;color:#1D4ED8;margin:10px 0 2px;">${stats.pending_referrals}</div>
            <div style="font-size:11.5px;color:#64748b;">Ready to refer to lab</div>
          </div>

          <!-- Card 3: Referred to External Labs -->
          <div class="card lab-kpi-card ${labActiveCard === 'referred' ? 'kpi-active' : ''}" data-action="lab-open-card-form" data-card-key="referred"
               style="padding:16px 18px;border-radius:12px;background:#fff;border:1px solid #e2e8f0;box-shadow:0 1px 3px rgba(0,0,0,0.02);cursor:pointer;transition:transform 0.15s ease,box-shadow 0.15s ease;"
               onmouseover="this.style.transform='translateY(-2px)';this.style.boxShadow='0 6px 14px rgba(0,0,0,0.08)';"
               onmouseout="this.style.transform='none';this.style.boxShadow='0 1px 3px rgba(0,0,0,0.02)';"
               title="Click to open External Referrals Form (view mode, no redirect)">
            <div style="display:flex;justify-content:space-between;align-items:start;">
              <span style="font-size:12px;font-weight:600;color:#64748b;text-transform:uppercase;letter-spacing:0.5px;">Referred / Sent</span>
              <span style="width:30px;height:30px;border-radius:8px;background:#F5F3FF;color:#7C3AED;display:inline-flex;align-items:center;justify-content:center;font-size:14px;">🚀</span>
            </div>
            <div style="font-size:24px;font-weight:800;color:#7C3AED;margin:10px 0 2px;">${stats.referred}</div>
            <div style="font-size:11.5px;color:#64748b;">Awaiting lab reports</div>
          </div>

          <!-- Card 4: Reports Received -->
          <div class="card lab-kpi-card ${labActiveCard === 'pending_reviews' ? 'kpi-active' : ''}" data-action="lab-open-card-form" data-card-key="pending_reviews"
               style="padding:16px 18px;border-radius:12px;background:#fff;border:1px solid #e2e8f0;box-shadow:0 1px 3px rgba(0,0,0,0.02);cursor:pointer;transition:transform 0.15s ease,box-shadow 0.15s ease;"
               onmouseover="this.style.transform='translateY(-2px)';this.style.boxShadow='0 6px 14px rgba(0,0,0,0.08)';"
               onmouseout="this.style.transform='none';this.style.boxShadow='0 1px 3px rgba(0,0,0,0.02)';"
               title="Click to open Diagnostic Reports Form (view mode, no redirect)">
            <div style="display:flex;justify-content:space-between;align-items:start;">
              <span style="font-size:12px;font-weight:600;color:#64748b;text-transform:uppercase;letter-spacing:0.5px;">Pending Review</span>
              <span style="width:30px;height:30px;border-radius:8px;background:#FFFBEB;color:#D97706;display:inline-flex;align-items:center;justify-content:center;font-size:14px;">📋</span>
            </div>
            <div style="font-size:24px;font-weight:800;color:#D97706;margin:10px 0 2px;">${stats.pending_reviews}</div>
            <div style="font-size:11.5px;color:#64748b;">Doctor sign-off needed</div>
          </div>

          <!-- Card 5: Completed -->
          <div class="card lab-kpi-card ${labActiveCard === 'completed' ? 'kpi-active' : ''}" data-action="lab-open-card-form" data-card-key="completed"
               style="padding:16px 18px;border-radius:12px;background:#fff;border:1px solid #e2e8f0;box-shadow:0 1px 3px rgba(0,0,0,0.02);cursor:pointer;transition:transform 0.15s ease,box-shadow 0.15s ease;"
               onmouseover="this.style.transform='translateY(-2px)';this.style.boxShadow='0 6px 14px rgba(0,0,0,0.08)';"
               onmouseout="this.style.transform='none';this.style.boxShadow='0 1px 3px rgba(0,0,0,0.02)';"
               title="Click to open Completed Archive Form (view mode, no redirect)">
            <div style="display:flex;justify-content:space-between;align-items:start;">
              <span style="font-size:12px;font-weight:600;color:#64748b;text-transform:uppercase;letter-spacing:0.5px;">Completed</span>
              <span style="width:30px;height:30px;border-radius:8px;background:#ECFDF5;color:#059669;display:inline-flex;align-items:center;justify-content:center;font-size:14px;">✅</span>
            </div>
            <div style="font-size:24px;font-weight:800;color:#059669;margin:10px 0 2px;">${stats.completed_requests}</div>
            <div style="font-size:11.5px;color:#64748b;">Reviewed & archived</div>
          </div>
        </div>

        <!-- Inline Sub-Card Container (When Pinned) -->
        ${labActiveCard ? renderLabDashboardSubCard(labActiveCard) : ''}

        <!-- Middle Section: 30-Day Trend Chart & Partner Labs Overview -->
        <div style="display:grid;grid-template-columns:2fr 1fr;gap:20px;margin-bottom:24px;">
          <!-- Left: 14/30-Day Line Trend Chart -->
          <div class="card clickable lab-kpi-card" data-action="lab-open-card-form" data-card-key="activity_trend"
               style="padding:20px;border-radius:12px;background:#fff;border:1px solid #e2e8f0;cursor:pointer;transition:transform 0.15s ease,box-shadow 0.15s ease;"
               onmouseover="this.style.transform='translateY(-2px)';this.style.boxShadow='0 6px 14px rgba(0,0,0,0.08)';"
               onmouseout="this.style.transform='none';this.style.boxShadow='0 1px 3px rgba(0,0,0,0.02)';"
               title="Click to open Activity Ledger Form (view mode, no redirect)">
            <div style="display:flex;justify-content:space-between;align-items:center;margin-bottom:14px;">
              <div>
                <h3 style="margin:0;font-size:15px;font-weight:700;color:#0f172a;">Diagnostic Requests & Reports Activity</h3>
                <span style="font-size:12px;color:#64748b;">Daily volume of test requisitions vs completed reports received</span>
              </div>
              <div style="display:flex;gap:14px;font-size:12px;align-items:center;">
                <span style="display:inline-flex;align-items:center;gap:6px;color:#168F88;font-weight:600;">
                  <span style="width:10px;height:10px;border-radius:50%;background:#168F88;"></span> Requests
                </span>
                <span style="display:inline-flex;align-items:center;gap:6px;color:#8B5CF6;font-weight:600;">
                  <span style="width:10px;height:10px;border-radius:50%;background:#8B5CF6;"></span> Reports Received
                </span>
              </div>
            </div>
            <div style="position:relative;height:200px;width:100%;">
              <canvas id="diagTrendChart" style="width:100%;height:100%;display:block;"></canvas>
            </div>
          </div>

          <!-- Right: Partner Diagnostic Centres Snapshot -->
          <div class="card clickable lab-kpi-card" data-action="lab-open-card-form" data-card-key="partner_labs"
               style="padding:20px;border-radius:12px;background:#fff;border:1px solid #e2e8f0;display:flex;flex-direction:column;justify-content:space-between;cursor:pointer;transition:transform 0.15s ease,box-shadow 0.15s ease;"
               onmouseover="this.style.transform='translateY(-2px)';this.style.boxShadow='0 6px 14px rgba(0,0,0,0.08)';"
               onmouseout="this.style.transform='none';this.style.boxShadow='0 1px 3px rgba(0,0,0,0.02)';"
               title="Click to open Partner Centres Directory Form (view mode, no redirect)">
            <div>
              <div style="display:flex;justify-content:space-between;align-items:center;margin-bottom:12px;">
                <h3 style="margin:0;font-size:15px;font-weight:700;color:#0f172a;">Partner Diagnostic Centres</h3>
                <button type="button" class="light small" data-action="open-manage-partner-labs" style="font-size:11.5px;padding:3px 8px;border-radius:6px;">View All</button>
              </div>
              <p style="margin:0 0 14px;font-size:12.5px;color:#64748b;">NABL accredited partner labs for patient referral and investigations.</p>
              
              <div style="display:flex;flex-direction:column;gap:10px;">
                ${centres.map(c => `
                  <div style="display:flex;justify-content:space-between;align-items:center;padding:10px 12px;background:#f8fafc;border:1px solid #e2e8f0;border-radius:8px;">
                    <div>
                      <div style="font-size:13px;font-weight:700;color:#0f172a;">${esc(c.name)}</div>
                      <div style="font-size:11.5px;color:#64748b;">📞 ${esc(c.contact_number || 'Direct Lab')}</div>
                    </div>
                    <span style="background:${c.active ? '#ecfdf5' : '#f1f5f9'};color:${c.active ? '#065f46' : '#64748b'};font-size:11px;font-weight:600;padding:2px 8px;border-radius:10px;">
                      ${c.active ? 'Active' : 'Inactive'}
                    </span>
                  </div>
                `).join('')}
              </div>
            </div>
            <div style="margin-top:16px;padding-top:12px;border-top:1px solid #e2e8f0;font-size:12px;color:#64748b;display:flex;justify-content:space-between;">
              <span>Total Catalogue Tests:</span>
              <strong style="color:#0f172a;">${cat.length} investigations</strong>
            </div>
          </div>
        </div>

        <!-- Recent Test Requests Table -->
        <div class="card" style="padding:22px;border-radius:12px;background:#fff;border:1px solid #e2e8f0;">
          <div style="display:flex;justify-content:space-between;align-items:center;margin-bottom:16px;">
            <div>
              <h3 style="margin:0;font-size:16px;font-weight:700;color:#0f172a;">Recent Diagnostic Test Requests</h3>
              <span style="font-size:12px;color:#64748b;">Latest prescribed investigations awaiting referral or review</span>
            </div>
            <button type="button" class="light small" data-action="nav" data-value="Test Requests" style="font-size:12.5px;padding:6px 14px;border-radius:6px;font-weight:600;">
              View All Requests →
            </button>
          </div>

          <div class="table-scroll" style="border:1px solid #e2e8f0;border-radius:8px;overflow-x:auto;">
            <table class="table-modern" style="width:100%;margin:0;font-size:13px;border-collapse:collapse;">
              <thead>
                <tr style="background:#f8fafc;border-bottom:1px solid #e2e8f0;">
                  <th style="padding:10px 14px;text-align:left;color:#475569;font-weight:600;">Request #</th>
                  <th style="padding:10px 14px;text-align:left;color:#475569;font-weight:600;">Date</th>
                  <th style="padding:10px 14px;text-align:left;color:#475569;font-weight:600;">Patient</th>
                  <th style="padding:10px 14px;text-align:left;color:#475569;font-weight:600;">Tests Prescribed</th>
                  <th style="padding:10px 14px;text-align:left;color:#475569;font-weight:600;">Category</th>
                  <th style="padding:10px 14px;text-align:left;color:#475569;font-weight:600;">Priority</th>
                  <th style="padding:10px 14px;text-align:left;color:#475569;font-weight:600;">Status</th>
                  <th style="padding:10px 14px;text-align:right;color:#475569;font-weight:600;">Action</th>
                </tr>
              </thead>
              <tbody>
                ${reqs.length > 0 ? reqs.map(r => `
                  <tr style="border-bottom:1px solid #f1f5f9;">
                    <td style="padding:10px 14px;font-weight:700;color:#168F88;white-space:nowrap;">${esc(r.request_number)}</td>
                    <td style="padding:10px 14px;white-space:nowrap;color:#64748b;">${fmtDate(r.request_date)}</td>
                    <td style="padding:10px 14px;">
                      <div style="font-weight:600;color:#0f172a;">${esc(r.patient_name)}</div>
                      <div style="font-size:11.5px;color:#64748b;">${esc(r.patient_code)}</div>
                    </td>
                    <td style="padding:10px 14px;">
                      ${(r.items || []).map(i => `<span style="background:#f1f5f9;color:#334155;font-size:11.5px;padding:2px 7px;border-radius:4px;margin-right:4px;display:inline-block;margin-bottom:2px;">${esc(i.test_name)}</span>`).join('') || '—'}
                    </td>
                    <td style="padding:10px 14px;color:#475569;">${esc(r.category || 'Blood Tests')}</td>
                    <td style="padding:10px 14px;">${getPriorityBadge(r.priority)}</td>
                    <td style="padding:10px 14px;">${getStatusBadge(r.status)}</td>
                    <td style="padding:10px 14px;text-align:right;white-space:nowrap;">
                      <button type="button" class="light small" data-action="print-requisition-slip" data-id="${esc(r.id)}" style="font-size:11.5px;padding:3px 8px;border-radius:4px;">Print</button>
                      ${r.status === 'Requested' ? `
                        <button type="button" class="primary small" data-action="open-create-lab-referral" data-request-id="${esc(r.id)}" style="font-size:11.5px;padding:3px 9px;border-radius:4px;background:#168F88;margin-left:4px;">Refer →</button>
                      ` : ''}
                    </td>
                  </tr>
                `).join('') : `
                  <tr>
                    <td colspan="8" style="padding:32px;text-align:center;color:#64748b;">
                      No test requests found. Prescribe investigations from the <b>Test Requests</b> submodule or clinical consultation.
                    </td>
                  </tr>
                `}
              </tbody>
            </table>
          </div>
        </div>
      </div>
    `;
  };

  // ===========================================================================
  // SUBMODULE 2: TEST REQUESTS
  // ===========================================================================
  window.viewTestRequests = function () {
    const allReqs = getRequests();
    const stats = getStats();

    // Filtering
    let filtered = allReqs.filter(r => {
      if (reqSearch) {
        const q = reqSearch.toLowerCase();
        const pName = (r.patient_name || '').toLowerCase();
        const pCode = (r.patient_code || '').toLowerCase();
        const reqNo = (r.request_number || '').toLowerCase();
        const tNames = (r.items || []).map(i => (i.test_name || '').toLowerCase()).join(' ');
        if (!pName.includes(q) && !pCode.includes(q) && !reqNo.includes(q) && !tNames.includes(q)) return false;
      }
      if (reqStatusFilter !== 'All' && r.status !== reqStatusFilter) return false;
      if (reqPriorityFilter !== 'All' && r.priority !== reqPriorityFilter) return false;
      if (reqCategoryFilter !== 'All' && r.category !== reqCategoryFilter) return false;
      if (reqDateFilter === 'Today') {
        const todayIso = new Date().toISOString().slice(0, 10);
        if (!(r.request_date || '').startsWith(todayIso)) return false;
      }
      return true;
    });

    const totalCount = filtered.length;
    const totalPages = Math.max(1, Math.ceil(totalCount / reqPageSize));
    if (reqPageNum > totalPages) reqPageNum = totalPages;
    const startIdx = (reqPageNum - 1) * reqPageSize;
    const pageRows = filtered.slice(startIdx, startIdx + reqPageSize);

    return `
      <div class="test-requests-page" style="max-width:1240px;margin:0 auto;padding-bottom:50px;">
        <!-- Header -->
        <div style="display:flex;justify-content:space-between;align-items:center;flex-wrap:wrap;gap:16px;margin-bottom:20px;">
          <div>
            <div style="font-size:12.5px;color:#64748b;margin-bottom:4px;display:flex;align-items:center;gap:6px;">
              <span>Lab & Diagnostics</span>
              <span style="color:#cbd5e1;">/</span>
              <span style="color:#0f172a;font-weight:600;">Test Requests</span>
            </div>
            <div style="display:flex;align-items:center;gap:12px;">
              <h1 class="page-title" style="margin:0;font-size:22px;font-weight:800;color:#0f172a;">Diagnostic Test Requests</h1>
              <span style="background:#e0f2fe;color:#0284c7;font-size:12px;font-weight:700;padding:2px 9px;border-radius:12px;">${totalCount} Requests</span>
            </div>
            <p style="margin:4px 0 0;font-size:13.5px;color:#64748b;">
              Prescribe, track and manage patient diagnostic investigations and laboratory referrals.
            </p>
          </div>
          <button type="button" class="primary" data-action="open-new-diagnostic-request" style="display:inline-flex;align-items:center;gap:8px;background:#168F88;color:#fff;font-weight:600;padding:10px 20px;border-radius:8px;border:none;cursor:pointer;box-shadow:0 2px 4px rgba(22,143,136,0.2);">
            <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.5"><line x1="12" y1="5" x2="12" y2="19"></line><line x1="5" y1="12" x2="19" y2="12"></line></svg>
            + New Test Request
          </button>
        </div>

        <!-- 5 KPI Cards -->
        <div style="display:grid;grid-template-columns:repeat(5, 1fr);gap:14px;margin-bottom:20px;">
          <div class="card" style="padding:14px 16px;border-radius:10px;background:#fff;border:1px solid #e2e8f0;">
            <span style="font-size:11.5px;font-weight:600;color:#64748b;text-transform:uppercase;">All Requests</span>
            <div style="font-size:22px;font-weight:800;color:#0f172a;margin:6px 0 2px;">${stats.total_requests}</div>
            <div style="font-size:11px;color:#64748b;">Total ordered</div>
          </div>
          <div class="card" style="padding:14px 16px;border-radius:10px;background:#fff;border:1px solid #e2e8f0;">
            <span style="font-size:11.5px;font-weight:600;color:#1D4ED8;text-transform:uppercase;">Requested</span>
            <div style="font-size:22px;font-weight:800;color:#1D4ED8;margin:6px 0 2px;">${stats.pending_referrals}</div>
            <div style="font-size:11px;color:#64748b;">Pending referral</div>
          </div>
          <div class="card" style="padding:14px 16px;border-radius:10px;background:#fff;border:1px solid #e2e8f0;">
            <span style="font-size:11.5px;font-weight:600;color:#7C3AED;text-transform:uppercase;">Referred</span>
            <div style="font-size:22px;font-weight:800;color:#7C3AED;margin:6px 0 2px;">${stats.referred}</div>
            <div style="font-size:11px;color:#64748b;">Sent to partner lab</div>
          </div>
          <div class="card" style="padding:14px 16px;border-radius:10px;background:#fff;border:1px solid #e2e8f0;">
            <span style="font-size:11.5px;font-weight:600;color:#D97706;text-transform:uppercase;">Report Received</span>
            <div style="font-size:22px;font-weight:800;color:#D97706;margin:6px 0 2px;">${stats.reports_received}</div>
            <div style="font-size:11px;color:#64748b;">Awaiting review</div>
          </div>
          <div class="card" style="padding:14px 16px;border-radius:10px;background:#fff;border:1px solid #e2e8f0;">
            <span style="font-size:11.5px;font-weight:600;color:#059669;text-transform:uppercase;">Completed</span>
            <div style="font-size:22px;font-weight:800;color:#059669;margin:6px 0 2px;">${stats.completed_requests}</div>
            <div style="font-size:11px;color:#64748b;">Reviewed & archived</div>
          </div>
        </div>

        <!-- Filter Bar -->
        <div class="card" style="padding:16px 20px;border-radius:12px;background:#fff;border:1px solid #e2e8f0;margin-bottom:18px;">
          <div style="display:flex;gap:12px;flex-wrap:wrap;align-items:center;">
            <!-- Search -->
            <div style="flex:1;min-width:240px;position:relative;">
              <input type="text" id="reqSearchInput" placeholder="Search by patient name, ID, or test name..." value="${esc(reqSearch)}" style="width:100%;padding:9px 12px 9px 34px;font-size:13px;border:1px solid #cbd5e1;border-radius:8px;" oninput="window.setReqSearch(this.value)">
              <span style="position:absolute;left:11px;top:10px;color:#94a3b8;font-size:14px;">🔍</span>
            </div>

            <!-- Status Filter -->
            <select style="padding:9px 12px;font-size:13px;border:1px solid #cbd5e1;border-radius:8px;" onchange="window.setReqStatusFilter(this.value)">
              <option value="All" ${reqStatusFilter === 'All' ? 'selected' : ''}>All Statuses</option>
              <option value="Requested" ${reqStatusFilter === 'Requested' ? 'selected' : ''}>Requested</option>
              <option value="Referred" ${reqStatusFilter === 'Referred' ? 'selected' : ''}>Referred</option>
              <option value="Report Received" ${reqStatusFilter === 'Report Received' ? 'selected' : ''}>Report Received</option>
              <option value="Completed" ${reqStatusFilter === 'Completed' ? 'selected' : ''}>Completed</option>
              <option value="Cancelled" ${reqStatusFilter === 'Cancelled' ? 'selected' : ''}>Cancelled</option>
            </select>

            <!-- Priority Filter -->
            <select style="padding:9px 12px;font-size:13px;border:1px solid #cbd5e1;border-radius:8px;" onchange="window.setReqPriorityFilter(this.value)">
              <option value="All" ${reqPriorityFilter === 'All' ? 'selected' : ''}>All Priorities</option>
              <option value="Routine" ${reqPriorityFilter === 'Routine' ? 'selected' : ''}>Routine</option>
              <option value="Urgent" ${reqPriorityFilter === 'Urgent' ? 'selected' : ''}>Urgent</option>
              <option value="High" ${reqPriorityFilter === 'High' ? 'selected' : ''}>High</option>
            </select>

            <!-- Category Filter -->
            <select style="padding:9px 12px;font-size:13px;border:1px solid #cbd5e1;border-radius:8px;" onchange="window.setReqCategoryFilter(this.value)">
              <option value="All" ${reqCategoryFilter === 'All' ? 'selected' : ''}>All Categories</option>
              <option value="Blood Tests" ${reqCategoryFilter === 'Blood Tests' ? 'selected' : ''}>Blood Tests</option>
              <option value="Radiology" ${reqCategoryFilter === 'Radiology' ? 'selected' : ''}>Radiology</option>
              <option value="Other" ${reqCategoryFilter === 'Other' ? 'selected' : ''}>Other Diagnostics</option>
            </select>

            <!-- Date Filter -->
            <select style="padding:9px 12px;font-size:13px;border:1px solid #cbd5e1;border-radius:8px;" onchange="window.setReqDateFilter(this.value)">
              <option value="All" ${reqDateFilter === 'All' ? 'selected' : ''}>All Dates</option>
              <option value="Today" ${reqDateFilter === 'Today' ? 'selected' : ''}>Today</option>
            </select>

            ${(reqSearch || reqStatusFilter !== 'All' || reqPriorityFilter !== 'All' || reqCategoryFilter !== 'All' || reqDateFilter !== 'All') ? `
              <button type="button" class="light" onclick="window.clearReqFilters()" style="padding:9px 14px;font-size:12.5px;border-radius:8px;color:#64748b;">
                ✕ Reset
              </button>
            ` : ''}
          </div>
        </div>

        <!-- 9-Column Main Table -->
        <div class="card" style="padding:0;border-radius:12px;background:#fff;border:1px solid #e2e8f0;overflow:hidden;">
          <div class="table-scroll" style="overflow-x:auto;">
            <table class="table-modern" style="width:100%;margin:0;font-size:13px;border-collapse:collapse;">
              <thead>
                <tr style="background:#f8fafc;border-bottom:1px solid #e2e8f0;">
                  <th style="padding:12px 14px;text-align:left;color:#475569;font-weight:600;">Request #</th>
                  <th style="padding:12px 14px;text-align:left;color:#475569;font-weight:600;">Date</th>
                  <th style="padding:12px 14px;text-align:left;color:#475569;font-weight:600;">Patient</th>
                  <th style="padding:12px 14px;text-align:left;color:#475569;font-weight:600;">Tests Requested</th>
                  <th style="padding:12px 14px;text-align:left;color:#475569;font-weight:600;">Category</th>
                  <th style="padding:12px 14px;text-align:left;color:#475569;font-weight:600;">Requested By</th>
                  <th style="padding:12px 14px;text-align:left;color:#475569;font-weight:600;">Priority</th>
                  <th style="padding:12px 14px;text-align:left;color:#475569;font-weight:600;">Status</th>
                  <th style="padding:12px 14px;text-align:right;color:#475569;font-weight:600;">Actions</th>
                </tr>
              </thead>
              <tbody>
                ${pageRows.length > 0 ? pageRows.map(r => `
                  <tr style="border-bottom:1px solid #f1f5f9;">
                    <td style="padding:12px 14px;font-weight:700;color:#168F88;white-space:nowrap;">
                      <a href="javascript:void(0)" data-action="view-request-details" data-id="${esc(r.id)}" style="color:#168F88;text-decoration:none;">${esc(r.request_number)}</a>
                    </td>
                    <td style="padding:12px 14px;white-space:nowrap;color:#64748b;">${fmtDate(r.request_date)}</td>
                    <td style="padding:12px 14px;">
                      <div style="font-weight:600;color:#0f172a;">${esc(r.patient_name)}</div>
                      <div style="font-size:11.5px;color:#64748b;">${esc(r.patient_code)}</div>
                    </td>
                    <td style="padding:12px 14px;">
                      <div style="display:flex;flex-wrap:wrap;gap:4px;max-width:240px;">
                        ${(r.items || []).map(i => `<span style="background:#f1f5f9;color:#334155;font-size:11.5px;padding:2px 7px;border-radius:4px;display:inline-block;">${esc(i.test_name)}</span>`).join('') || '—'}
                      </div>
                    </td>
                    <td style="padding:12px 14px;color:#475569;">${esc(r.category || 'Blood Tests')}</td>
                    <td style="padding:12px 14px;color:#475569;white-space:nowrap;">${esc(r.requested_by_name || 'Clinician')}</td>
                    <td style="padding:12px 14px;">${getPriorityBadge(r.priority)}</td>
                    <td style="padding:12px 14px;">${getStatusBadge(r.status)}</td>
                    <td style="padding:12px 14px;text-align:right;white-space:nowrap;">
                      <button type="button" class="light small" data-action="print-requisition-slip" data-id="${esc(r.id)}" title="Print Requisition Slip" style="font-size:11.5px;padding:4px 8px;border-radius:5px;">🖨️ Slip</button>
                      
                      ${r.status === 'Requested' ? `
                        <button type="button" class="primary small" data-action="open-create-lab-referral" data-request-id="${esc(r.id)}" title="Refer to partner lab" style="font-size:11.5px;padding:4px 9px;border-radius:5px;background:#168F88;margin-left:4px;">Refer →</button>
                      ` : ''}

                      ${r.status === 'Referred' ? `
                        <button type="button" class="light small" data-action="open-upload-lab-report" data-request-id="${esc(r.id)}" data-patient-id="${esc(r.patient_id)}" title="Upload received report" style="font-size:11.5px;padding:4px 9px;border-radius:5px;border:1px solid #168F88;color:#168F88;margin-left:4px;">+ Upload</button>
                      ` : ''}

                      ${r.status !== 'Completed' && r.status !== 'Cancelled' ? `
                        <button type="button" class="light small text-danger" data-action="cancel-diagnostic-request" data-id="${esc(r.id)}" title="Cancel request" style="font-size:11.5px;padding:4px 8px;border-radius:5px;margin-left:4px;color:#dc2626;">✕</button>
                      ` : ''}
                    </td>
                  </tr>
                `).join('') : `
                  <tr>
                    <td colspan="9" style="padding:48px 24px;text-align:center;color:#64748b;">
                      <div style="font-size:24px;margin-bottom:8px;">🔍</div>
                      <div style="font-weight:600;color:#0f172a;font-size:15px;">No diagnostic test requests found</div>
                      <p style="margin:4px 0 16px;font-size:13px;">No requisitions match your active filters.</p>
                      <button type="button" class="primary small" data-action="open-new-diagnostic-request" style="background:#168F88;padding:8px 16px;border-radius:6px;">+ Create New Request</button>
                    </td>
                  </tr>
                `}
              </tbody>
            </table>
          </div>

          <!-- Pagination Bar -->
          <div style="display:flex;justify-content:space-between;align-items:center;padding:12px 20px;border-top:1px solid #e2e8f0;background:#f8fafc;font-size:12.5px;color:#64748b;">
            <div>Showing <b>${totalCount ? startIdx + 1 : 0}</b> to <b>${Math.min(totalCount, startIdx + reqPageSize)}</b> of <b>${totalCount}</b> records</div>
            <div style="display:flex;gap:6px;">
              <button type="button" class="light small" ${reqPageNum <= 1 ? 'disabled style="opacity:0.5;cursor:not-allowed;"' : 'onclick="window.setReqPage(' + (reqPageNum - 1) + ')"'} style="padding:4px 10px;border-radius:5px;">← Prev</button>
              <span style="display:inline-flex;align-items:center;padding:0 8px;font-weight:600;color:#0f172a;">${reqPageNum} / ${totalPages}</span>
              <button type="button" class="light small" ${reqPageNum >= totalPages ? 'disabled style="opacity:0.5;cursor:not-allowed;"' : 'onclick="window.setReqPage(' + (reqPageNum + 1) + ')"'} style="padding:4px 10px;border-radius:5px;">Next →</button>
            </div>
          </div>
        </div>
      </div>
    `;
  };

  // State mutators for Test Requests view
  window.setReqSearch = function (v) { reqSearch = v; reqPageNum = 1; window.hospaiSetPage('Test Requests'); };
  window.setReqStatusFilter = function (v) { reqStatusFilter = v; reqPageNum = 1; window.hospaiSetPage('Test Requests'); };
  window.setReqPriorityFilter = function (v) { reqPriorityFilter = v; reqPageNum = 1; window.hospaiSetPage('Test Requests'); };
  window.setReqCategoryFilter = function (v) { reqCategoryFilter = v; reqPageNum = 1; window.hospaiSetPage('Test Requests'); };
  window.setReqDateFilter = function (v) { reqDateFilter = v; reqPageNum = 1; window.hospaiSetPage('Test Requests'); };
  window.clearReqFilters = function () {
    reqSearch = ''; reqStatusFilter = 'All'; reqPriorityFilter = 'All'; reqCategoryFilter = 'All'; reqDateFilter = 'All'; reqPageNum = 1;
    window.hospaiSetPage('Test Requests');
  };
  window.setReqPage = function (p) { reqPageNum = p; window.hospaiSetPage('Test Requests'); };

  // ===========================================================================
  // SUBMODULE 3: EXTERNAL LAB REFERRALS
  // ===========================================================================
  window.viewExternalLabReferrals = function () {
    const refs = getReferrals();
    const stats = getStats();
    const centres = getCentres();

    // Filtering
    let filtered = refs.filter(f => {
      if (refSearch) {
        const q = refSearch.toLowerCase();
        const refNo = (f.referral_number || '').toLowerCase();
        const pName = (f.patient_name || '').toLowerCase();
        const labName = (f.external_lab_name || '').toLowerCase();
        if (!refNo.includes(q) && !pName.includes(q) && !labName.includes(q)) return false;
      }
      if (refLabFilter !== 'All' && f.external_lab_id !== refLabFilter) return false;
      if (refStatusFilter !== 'All' && f.status !== refStatusFilter) return false;
      return true;
    });

    const totalCount = filtered.length;
    const totalPages = Math.max(1, Math.ceil(totalCount / refPageSize));
    if (refPageNum > totalPages) refPageNum = totalPages;
    const startIdx = (refPageNum - 1) * refPageSize;
    const pageRows = filtered.slice(startIdx, startIdx + refPageSize);

    return `
      <div class="external-lab-referrals-page" style="max-width:1240px;margin:0 auto;padding-bottom:50px;">
        <!-- Header -->
        <div style="display:flex;justify-content:space-between;align-items:center;flex-wrap:wrap;gap:16px;margin-bottom:20px;">
          <div>
            <div style="font-size:12.5px;color:#64748b;margin-bottom:4px;display:flex;align-items:center;gap:6px;">
              <span>Lab & Diagnostics</span>
              <span style="color:#cbd5e1;">/</span>
              <span style="color:#0f172a;font-weight:600;">External Lab Referrals</span>
            </div>
            <div style="display:flex;align-items:center;gap:12px;">
              <h1 class="page-title" style="margin:0;font-size:22px;font-weight:800;color:#0f172a;">External Lab Referrals</h1>
              <span style="background:#f5f3ff;color:#7c3aed;font-size:12px;font-weight:700;padding:2px 9px;border-radius:12px;">${totalCount} Orders</span>
            </div>
            <p style="margin:4px 0 0;font-size:13.5px;color:#64748b;">
              Referral slips issued to external partner diagnostic centres, tracking sample dispatch & collection.
            </p>
          </div>
          <div style="display:flex;gap:10px;">
            <button type="button" class="light" data-action="open-manage-partner-labs" style="display:inline-flex;align-items:center;gap:6px;padding:9px 16px;font-size:13px;font-weight:600;border-radius:8px;border:1px solid #cbd5e1;background:#fff;cursor:pointer;">
              🏥 Partner Lab Directory
            </button>
            <button type="button" class="primary" data-action="open-create-lab-referral" style="display:inline-flex;align-items:center;gap:8px;background:#168F88;color:#fff;font-weight:600;padding:10px 18px;border-radius:8px;border:none;cursor:pointer;">
              + Create Lab Referral
            </button>
          </div>
        </div>

        <!-- 4 KPI Cards -->
        <div style="display:grid;grid-template-columns:repeat(4, 1fr);gap:14px;margin-bottom:20px;">
          <div class="card" style="padding:16px 18px;border-radius:10px;background:#fff;border:1px solid #e2e8f0;">
            <span style="font-size:11.5px;font-weight:600;color:#64748b;text-transform:uppercase;">Total Referrals</span>
            <div style="font-size:24px;font-weight:800;color:#0f172a;margin:6px 0 2px;">${stats.total_referrals}</div>
            <div style="font-size:11px;color:#64748b;">All external orders</div>
          </div>
          <div class="card" style="padding:16px 18px;border-radius:10px;background:#fff;border:1px solid #e2e8f0;">
            <span style="font-size:11.5px;font-weight:600;color:#7C3AED;text-transform:uppercase;">Sent / Pending</span>
            <div style="font-size:24px;font-weight:800;color:#7C3AED;margin:6px 0 2px;">${refs.filter(f => f.status === 'Sent').length}</div>
            <div style="font-size:11px;color:#64748b;">Sample at external lab</div>
          </div>
          <div class="card" style="padding:16px 18px;border-radius:10px;background:#fff;border:1px solid #e2e8f0;">
            <span style="font-size:11.5px;font-weight:600;color:#059669;text-transform:uppercase;">Reports Completed</span>
            <div style="font-size:24px;font-weight:800;color:#059669;margin:6px 0 2px;">${refs.filter(f => f.status === 'Completed').length}</div>
            <div style="font-size:11px;color:#64748b;">Investigation signed off</div>
          </div>
          <div class="card" style="padding:16px 18px;border-radius:10px;background:#fff;border:1px solid #e2e8f0;">
            <span style="font-size:11.5px;font-weight:600;color:#0F766E;text-transform:uppercase;">Partner Centres</span>
            <div style="font-size:24px;font-weight:800;color:#0F766E;margin:6px 0 2px;">${centres.length}</div>
            <div style="font-size:11px;color:#64748b;">Accredited partners</div>
          </div>
        </div>

        <!-- Filter Bar -->
        <div class="card" style="padding:16px 20px;border-radius:12px;background:#fff;border:1px solid #e2e8f0;margin-bottom:18px;">
          <div style="display:flex;gap:12px;flex-wrap:wrap;align-items:center;">
            <div style="flex:1;min-width:240px;position:relative;">
              <input type="text" placeholder="Search referral ID, patient or partner lab..." value="${esc(refSearch)}" style="width:100%;padding:9px 12px 9px 34px;font-size:13px;border:1px solid #cbd5e1;border-radius:8px;" oninput="window.setRefSearch(this.value)">
              <span style="position:absolute;left:11px;top:10px;color:#94a3b8;font-size:14px;">🔍</span>
            </div>

            <!-- Partner Lab Filter -->
            <select style="padding:9px 12px;font-size:13px;border:1px solid #cbd5e1;border-radius:8px;" onchange="window.setRefLabFilter(this.value)">
              <option value="All" ${refLabFilter === 'All' ? 'selected' : ''}>All Partner Labs</option>
              ${centres.map(c => `<option value="${esc(c.id)}" ${refLabFilter === c.id ? 'selected' : ''}>${esc(c.name)}</option>`).join('')}
            </select>

            <!-- Status Filter -->
            <select style="padding:9px 12px;font-size:13px;border:1px solid #cbd5e1;border-radius:8px;" onchange="window.setRefStatusFilter(this.value)">
              <option value="All" ${refStatusFilter === 'All' ? 'selected' : ''}>All Statuses</option>
              <option value="Sent" ${refStatusFilter === 'Sent' ? 'selected' : ''}>Sent</option>
              <option value="Report Received" ${refStatusFilter === 'Report Received' ? 'selected' : ''}>Report Received</option>
              <option value="Completed" ${refStatusFilter === 'Completed' ? 'selected' : ''}>Completed</option>
              <option value="Cancelled" ${refStatusFilter === 'Cancelled' ? 'selected' : ''}>Cancelled</option>
            </select>

            ${(refSearch || refLabFilter !== 'All' || refStatusFilter !== 'All') ? `
              <button type="button" class="light" onclick="window.clearRefFilters()" style="padding:9px 14px;font-size:12.5px;border-radius:8px;color:#64748b;">✕ Reset</button>
            ` : ''}
          </div>
        </div>

        <!-- Referrals Table -->
        <div class="card" style="padding:0;border-radius:12px;background:#fff;border:1px solid #e2e8f0;overflow:hidden;">
          <div class="table-scroll" style="overflow-x:auto;">
            <table class="table-modern" style="width:100%;margin:0;font-size:13px;border-collapse:collapse;">
              <thead>
                <tr style="background:#f8fafc;border-bottom:1px solid #e2e8f0;">
                  <th style="padding:12px 14px;text-align:left;color:#475569;font-weight:600;">Referral #</th>
                  <th style="padding:12px 14px;text-align:left;color:#475569;font-weight:600;">Date</th>
                  <th style="padding:12px 14px;text-align:left;color:#475569;font-weight:600;">Patient</th>
                  <th style="padding:12px 14px;text-align:left;color:#475569;font-weight:600;">Partner Diagnostic Centre</th>
                  <th style="padding:12px 14px;text-align:left;color:#475569;font-weight:600;">Tests Referred</th>
                  <th style="padding:12px 14px;text-align:left;color:#475569;font-weight:600;">Collection Mode</th>
                  <th style="padding:12px 14px;text-align:left;color:#475569;font-weight:600;">Status</th>
                  <th style="padding:12px 14px;text-align:right;color:#475569;font-weight:600;">Actions</th>
                </tr>
              </thead>
              <tbody>
                ${pageRows.length > 0 ? pageRows.map(f => `
                  <tr style="border-bottom:1px solid #f1f5f9;">
                    <td style="padding:12px 14px;font-weight:700;color:#7C3AED;white-space:nowrap;">${esc(f.referral_number)}</td>
                    <td style="padding:12px 14px;white-space:nowrap;color:#64748b;">${fmtDate(f.referral_date)}</td>
                    <td style="padding:12px 14px;">
                      <div style="font-weight:600;color:#0f172a;">${esc(f.patient_name)}</div>
                      <div style="font-size:11.5px;color:#64748b;">${esc(f.patient_code)}</div>
                    </td>
                    <td style="padding:12px 14px;">
                      <div style="font-weight:600;color:#0f172a;">${esc(f.external_lab_name)}</div>
                    </td>
                    <td style="padding:12px 14px;">
                      <div style="display:flex;flex-wrap:wrap;gap:4px;max-width:220px;">
                        ${(f.tests_referred || []).map(i => `<span style="background:#f1f5f9;color:#334155;font-size:11.5px;padding:2px 7px;border-radius:4px;display:inline-block;">${esc(i.test_name)}</span>`).join('') || '—'}
                      </div>
                    </td>
                    <td style="padding:12px 14px;color:#475569;">
                      <span style="font-size:12px;background:#f8fafc;border:1px solid #e2e8f0;padding:2px 8px;border-radius:6px;">${esc(f.sample_collection_mode || 'Centre Walk-in')}</span>
                    </td>
                    <td style="padding:12px 14px;">${getStatusBadge(f.status)}</td>
                    <td style="padding:12px 14px;text-align:right;white-space:nowrap;">
                      <button type="button" class="light small" data-action="print-referral-slip" data-id="${esc(f.id)}" style="font-size:11.5px;padding:4px 9px;border-radius:5px;">🖨️ Referral Slip</button>
                      ${f.status === 'Sent' ? `
                        <button type="button" class="primary small" data-action="open-upload-lab-report" data-referral-id="${esc(f.id)}" data-request-id="${esc(f.request_id)}" data-patient-id="${esc(f.patient_id)}" style="font-size:11.5px;padding:4px 9px;border-radius:5px;background:#168F88;margin-left:4px;">Upload Report →</button>
                      ` : ''}
                      ${f.status !== 'Completed' && f.status !== 'Cancelled' ? `
                        <button type="button" class="light small text-danger" data-action="cancel-lab-referral" data-id="${esc(f.id)}" style="font-size:11.5px;padding:4px 8px;border-radius:5px;margin-left:4px;color:#dc2626;">✕</button>
                      ` : ''}
                    </td>
                  </tr>
                `).join('') : `
                  <tr>
                    <td colspan="8" style="padding:48px 24px;text-align:center;color:#64748b;">
                      <div style="font-size:24px;margin-bottom:8px;">📄</div>
                      <div style="font-weight:600;color:#0f172a;font-size:15px;">No external lab referrals found</div>
                      <p style="margin:4px 0 16px;font-size:13px;">Create an external referral order from pending requests.</p>
                      <button type="button" class="primary small" data-action="open-create-lab-referral" style="background:#168F88;padding:8px 16px;border-radius:6px;">+ Create Lab Referral</button>
                    </td>
                  </tr>
                `}
              </tbody>
            </table>
          </div>

          <!-- Pagination Bar -->
          <div style="display:flex;justify-content:space-between;align-items:center;padding:12px 20px;border-top:1px solid #e2e8f0;background:#f8fafc;font-size:12.5px;color:#64748b;">
            <div>Showing <b>${totalCount ? startIdx + 1 : 0}</b> to <b>${Math.min(totalCount, startIdx + refPageSize)}</b> of <b>${totalCount}</b> records</div>
            <div style="display:flex;gap:6px;">
              <button type="button" class="light small" ${refPageNum <= 1 ? 'disabled style="opacity:0.5;cursor:not-allowed;"' : 'onclick="window.setRefPage(' + (refPageNum - 1) + ')"'} style="padding:4px 10px;border-radius:5px;">← Prev</button>
              <span style="display:inline-flex;align-items:center;padding:0 8px;font-weight:600;color:#0f172a;">${refPageNum} / ${totalPages}</span>
              <button type="button" class="light small" ${refPageNum >= totalPages ? 'disabled style="opacity:0.5;cursor:not-allowed;"' : 'onclick="window.setRefPage(' + (refPageNum + 1) + ')"'} style="padding:4px 10px;border-radius:5px;">Next →</button>
            </div>
          </div>
        </div>
      </div>
    `;
  };

  window.setRefSearch = function (v) { refSearch = v; refPageNum = 1; window.hospaiSetPage('External Lab Referrals'); };
  window.setRefLabFilter = function (v) { refLabFilter = v; refPageNum = 1; window.hospaiSetPage('External Lab Referrals'); };
  window.setRefStatusFilter = function (v) { refStatusFilter = v; refPageNum = 1; window.hospaiSetPage('External Lab Referrals'); };
  window.clearRefFilters = function () { refSearch = ''; refLabFilter = 'All'; refStatusFilter = 'All'; refPageNum = 1; window.hospaiSetPage('External Lab Referrals'); };
  window.setRefPage = function (p) { refPageNum = p; window.hospaiSetPage('External Lab Referrals'); };

  // ===========================================================================
  // SUBMODULE 4: TEST REPORTS (Operational Queue & Doctor Review)
  // ===========================================================================
  window.viewTestReports = function () {
    const rpts = getReports();
    const stats = getStats();

    // Filtering
    let filtered = rpts.filter(p => {
      if (rptSearch) {
        const q = rptSearch.toLowerCase();
        const rptNo = (p.report_number || '').toLowerCase();
        const pName = (p.patient_name || '').toLowerCase();
        const tName = (p.test_name || '').toLowerCase();
        const labName = (p.external_lab_name || '').toLowerCase();
        if (!rptNo.includes(q) && !pName.includes(q) && !tName.includes(q) && !labName.includes(q)) return false;
      }
      if (rptStatusFilter !== 'All' && p.status !== rptStatusFilter) return false;
      if (rptAbnormalOnly && !p.is_abnormal) return false;
      return true;
    });

    const totalCount = filtered.length;
    const totalPages = Math.max(1, Math.ceil(totalCount / rptPageSize));
    if (rptPageNum > totalPages) rptPageNum = totalPages;
    const startIdx = (rptPageNum - 1) * rptPageSize;
    const pageRows = filtered.slice(startIdx, startIdx + rptPageSize);

    return `
      <div class="test-reports-page" style="max-width:1240px;margin:0 auto;padding-bottom:50px;">
        <!-- Header -->
        <div style="display:flex;justify-content:space-between;align-items:center;flex-wrap:wrap;gap:16px;margin-bottom:20px;">
          <div>
            <div style="font-size:12.5px;color:#64748b;margin-bottom:4px;display:flex;align-items:center;gap:6px;">
              <span>Lab & Diagnostics</span>
              <span style="color:#cbd5e1;">/</span>
              <span style="color:#0f172a;font-weight:600;">Test Reports</span>
            </div>
            <div style="display:flex;align-items:center;gap:12px;">
              <h1 class="page-title" style="margin:0;font-size:22px;font-weight:800;color:#0f172a;">Incoming Test Reports & Clinical Review</h1>
              <span style="background:#fffbeb;color:#b45309;font-size:12px;font-weight:700;padding:2px 9px;border-radius:12px;">${stats.pending_reviews} Pending Review</span>
            </div>
            <p style="margin:4px 0 0;font-size:13.5px;color:#64748b;">
              Upload reports received from external diagnostic centres and conduct doctor clinical review & sign-off.
            </p>
          </div>
          <button type="button" class="primary" data-action="open-upload-lab-report" style="display:inline-flex;align-items:center;gap:8px;background:#168F88;color:#fff;font-weight:600;padding:10px 18px;border-radius:8px;border:none;cursor:pointer;">
            <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.5"><path d="M21 15v4a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2v-4"></path><polyline points="17 8 12 3 7 8"></polyline><line x1="12" y1="3" x2="12" y2="15"></line></svg>
            + Upload Lab Report
          </button>
        </div>

        <!-- 4 KPI Cards -->
        <div style="display:grid;grid-template-columns:repeat(4, 1fr);gap:14px;margin-bottom:20px;">
          <div class="card" style="padding:16px 18px;border-radius:10px;background:#fff;border:1px solid #e2e8f0;">
            <span style="font-size:11.5px;font-weight:600;color:#64748b;text-transform:uppercase;">Total Reports</span>
            <div style="font-size:24px;font-weight:800;color:#0f172a;margin:6px 0 2px;">${stats.total_reports}</div>
            <div style="font-size:11px;color:#64748b;">Investigations received</div>
          </div>
          <div class="card" style="padding:16px 18px;border-radius:10px;background:#fff;border:1px solid #e2e8f0;">
            <span style="font-size:11.5px;font-weight:600;color:#D97706;text-transform:uppercase;">Pending Review</span>
            <div style="font-size:24px;font-weight:800;color:#D97706;margin:6px 0 2px;">${stats.pending_reviews}</div>
            <div style="font-size:11px;color:#64748b;">Clinician review required</div>
          </div>
          <div class="card" style="padding:16px 18px;border-radius:10px;background:#fff;border:1px solid #e2e8f0;">
            <span style="font-size:11.5px;font-weight:600;color:#059669;text-transform:uppercase;">Reviewed & Completed</span>
            <div style="font-size:24px;font-weight:800;color:#059669;margin:6px 0 2px;">${stats.completed_reports}</div>
            <div style="font-size:11px;color:#64748b;">Clinical impression logged</div>
          </div>
          <div class="card" style="padding:16px 18px;border-radius:10px;background:#fff;border:1px solid #e2e8f0;">
            <span style="font-size:11.5px;font-weight:600;color:#DC2626;text-transform:uppercase;">Abnormal Findings</span>
            <div style="font-size:24px;font-weight:800;color:#DC2626;margin:6px 0 2px;">${stats.abnormal_reports}</div>
            <div style="font-size:11px;color:#64748b;">Flagged out of range</div>
          </div>
        </div>

        <!-- Filter Bar -->
        <div class="card" style="padding:16px 20px;border-radius:12px;background:#fff;border:1px solid #e2e8f0;margin-bottom:18px;">
          <div style="display:flex;gap:12px;flex-wrap:wrap;align-items:center;">
            <div style="flex:1;min-width:240px;position:relative;">
              <input type="text" placeholder="Search report #, patient name, test or external lab..." value="${esc(rptSearch)}" style="width:100%;padding:9px 12px 9px 34px;font-size:13px;border:1px solid #cbd5e1;border-radius:8px;" oninput="window.setRptSearch(this.value)">
              <span style="position:absolute;left:11px;top:10px;color:#94a3b8;font-size:14px;">🔍</span>
            </div>

            <!-- Review Status Filter -->
            <select style="padding:9px 12px;font-size:13px;border:1px solid #cbd5e1;border-radius:8px;" onchange="window.setRptStatusFilter(this.value)">
              <option value="All" ${rptStatusFilter === 'All' ? 'selected' : ''}>All Review Statuses</option>
              <option value="Pending Review" ${rptStatusFilter === 'Pending Review' ? 'selected' : ''}>Pending Review</option>
              <option value="Reviewed & Completed" ${rptStatusFilter === 'Reviewed & Completed' ? 'selected' : ''}>Reviewed & Completed</option>
            </select>

            <!-- Abnormal Flag Toggle -->
            <label style="display:inline-flex;align-items:center;gap:6px;font-size:13px;color:#334155;cursor:pointer;background:#f8fafc;padding:8px 12px;border:1px solid #cbd5e1;border-radius:8px;">
              <input type="checkbox" ${rptAbnormalOnly ? 'checked' : ''} onchange="window.setRptAbnormalOnly(this.checked)">
              <span>⚠️ Show Abnormal Only</span>
            </label>

            ${(rptSearch || rptStatusFilter !== 'All' || rptAbnormalOnly) ? `
              <button type="button" class="light" onclick="window.clearRptFilters()" style="padding:9px 14px;font-size:12.5px;border-radius:8px;color:#64748b;">✕ Reset</button>
            ` : ''}
          </div>
        </div>

        <!-- Reports Table -->
        <div class="card" style="padding:0;border-radius:12px;background:#fff;border:1px solid #e2e8f0;overflow:hidden;">
          <div class="table-scroll" style="overflow-x:auto;">
            <table class="table-modern" style="width:100%;margin:0;font-size:13px;border-collapse:collapse;">
              <thead>
                <tr style="background:#f8fafc;border-bottom:1px solid #e2e8f0;">
                  <th style="padding:12px 14px;text-align:left;color:#475569;font-weight:600;">Report #</th>
                  <th style="padding:12px 14px;text-align:left;color:#475569;font-weight:600;">Date</th>
                  <th style="padding:12px 14px;text-align:left;color:#475569;font-weight:600;">Patient</th>
                  <th style="padding:12px 14px;text-align:left;color:#475569;font-weight:600;">Test & Category</th>
                  <th style="padding:12px 14px;text-align:left;color:#475569;font-weight:600;">External Lab</th>
                  <th style="padding:12px 14px;text-align:left;color:#475569;font-weight:600;">Findings / Flags</th>
                  <th style="padding:12px 14px;text-align:left;color:#475569;font-weight:600;">Status</th>
                  <th style="padding:12px 14px;text-align:right;color:#475569;font-weight:600;">Actions</th>
                </tr>
              </thead>
              <tbody>
                ${pageRows.length > 0 ? pageRows.map(p => `
                  <tr style="border-bottom:1px solid #f1f5f9;">
                    <td style="padding:12px 14px;font-weight:700;color:#0F766E;white-space:nowrap;">${esc(p.report_number)}</td>
                    <td style="padding:12px 14px;white-space:nowrap;color:#64748b;">${fmtDate(p.report_date)}</td>
                    <td style="padding:12px 14px;">
                      <div style="font-weight:600;color:#0f172a;">${esc(p.patient_name)}</div>
                      <div style="font-size:11.5px;color:#64748b;">${esc(p.patient_code)}</div>
                    </td>
                    <td style="padding:12px 14px;">
                      <div style="font-weight:600;color:#0f172a;">${esc(p.test_name)}</div>
                      <div style="font-size:11.5px;color:#64748b;">${esc(p.category)}</div>
                    </td>
                    <td style="padding:12px 14px;color:#475569;">
                      <div>${esc(p.external_lab_name || 'External Lab')}</div>
                    </td>
                    <td style="padding:12px 14px;">
                      ${p.is_abnormal ? `
                        <span style="background:#fee2e2;color:#991b1b;border:1px solid #fca5a5;padding:2px 8px;border-radius:12px;font-size:11px;font-weight:700;display:inline-flex;align-items:center;gap:4px;">
                          ⚠️ Abnormal Findings
                        </span>
                      ` : `
                        <span style="background:#f0fdf4;color:#166534;border:1px solid #bbf7d0;padding:2px 8px;border-radius:12px;font-size:11px;font-weight:600;">
                          ✓ Normal Parameters
                        </span>
                      `}
                    </td>
                    <td style="padding:12px 14px;">
                      ${p.status === 'Pending Review' ? `
                        <span style="background:#fffbeb;color:#b45309;border:1px solid #fde68a;padding:3px 9px;border-radius:12px;font-size:11.5px;font-weight:600;">Pending Review</span>
                      ` : `
                        <span style="background:#ecfdf5;color:#047857;border:1px solid #a7f3d0;padding:3px 9px;border-radius:12px;font-size:11.5px;font-weight:600;">Reviewed &amp; Signed</span>
                      `}
                    </td>
                    <td style="padding:12px 14px;text-align:right;white-space:nowrap;">
                      ${p.status === 'Pending Review' ? `
                        <button type="button" class="primary small" data-action="open-review-lab-report" data-id="${esc(p.id)}" style="font-size:11.5px;padding:4px 10px;border-radius:5px;background:#168F88;">Review &amp; Sign →</button>
                      ` : `
                        <button type="button" class="light small" data-action="open-review-lab-report" data-id="${esc(p.id)}" style="font-size:11.5px;padding:4px 9px;border-radius:5px;">View Review</button>
                      `}
                      <button type="button" class="light small" data-action="preview-single-report" data-id="${esc(p.id)}" style="font-size:11.5px;padding:4px 8px;border-radius:5px;margin-left:4px;">👁️ View</button>
                    </td>
                  </tr>
                `).join('') : `
                  <tr>
                    <td colspan="8" style="padding:48px 24px;text-align:center;color:#64748b;">
                      <div style="font-size:24px;margin-bottom:8px;">📁</div>
                      <div style="font-weight:600;color:#0f172a;font-size:15px;">No test reports found</div>
                      <p style="margin:4px 0 16px;font-size:13px;">No reports have been uploaded matching the current filters.</p>
                      <button type="button" class="primary small" data-action="open-upload-lab-report" style="background:#168F88;padding:8px 16px;border-radius:6px;">+ Upload Received Report</button>
                    </td>
                  </tr>
                `}
              </tbody>
            </table>
          </div>

          <!-- Pagination Bar -->
          <div style="display:flex;justify-content:space-between;align-items:center;padding:12px 20px;border-top:1px solid #e2e8f0;background:#f8fafc;font-size:12.5px;color:#64748b;">
            <div>Showing <b>${totalCount ? startIdx + 1 : 0}</b> to <b>${Math.min(totalCount, startIdx + rptPageSize)}</b> of <b>${totalCount}</b> records</div>
            <div style="display:flex;gap:6px;">
              <button type="button" class="light small" ${rptPageNum <= 1 ? 'disabled style="opacity:0.5;cursor:not-allowed;"' : 'onclick="window.setRptPage(' + (rptPageNum - 1) + ')"'} style="padding:4px 10px;border-radius:5px;">← Prev</button>
              <span style="display:inline-flex;align-items:center;padding:0 8px;font-weight:600;color:#0f172a;">${rptPageNum} / ${totalPages}</span>
              <button type="button" class="light small" ${rptPageNum >= totalPages ? 'disabled style="opacity:0.5;cursor:not-allowed;"' : 'onclick="window.setRptPage(' + (rptPageNum + 1) + ')"'} style="padding:4px 10px;border-radius:5px;">Next →</button>
            </div>
          </div>
        </div>
      </div>
    `;
  };

  window.setRptSearch = function (v) { rptSearch = v; rptPageNum = 1; window.hospaiSetPage('Test Reports'); };
  window.setRptStatusFilter = function (v) { rptStatusFilter = v; rptPageNum = 1; window.hospaiSetPage('Test Reports'); };
  window.setRptAbnormalOnly = function (v) { rptAbnormalOnly = v; rptPageNum = 1; window.hospaiSetPage('Test Reports'); };
  window.clearRptFilters = function () { rptSearch = ''; rptStatusFilter = 'All'; rptAbnormalOnly = false; rptPageNum = 1; window.hospaiSetPage('Test Reports'); };
  window.setRptPage = function (p) { rptPageNum = p; window.hospaiSetPage('Test Reports'); };

  // ===========================================================================
  // SUBMODULE 5: LAB REPORTS (Consolidated Historical Diagnostic Archive)
  // ===========================================================================
  window.viewLabReports = function () {
    const allRpts = getReports();
    const stats = getStats();

    // Category filtering
    let categoryFiltered = allRpts;
    if (archiveCategoryTab !== 'All') {
      categoryFiltered = allRpts.filter(r => r.category === archiveCategoryTab);
    }
    if (archiveSearch) {
      const q = archiveSearch.toLowerCase();
      categoryFiltered = categoryFiltered.filter(r => {
        return (r.patient_name || '').toLowerCase().includes(q) ||
               (r.patient_code || '').toLowerCase().includes(q) ||
               (r.test_name || '').toLowerCase().includes(q) ||
               (r.report_number || '').toLowerCase().includes(q);
      });
    }

    // Default select first report if none selected
    if (!selectedArchiveReportId && categoryFiltered.length > 0) {
      selectedArchiveReportId = categoryFiltered[0].id;
    }
    const activeReport = categoryFiltered.find(r => r.id === selectedArchiveReportId) || categoryFiltered[0] || null;

    return `
      <div class="lab-reports-archive-page" style="max-width:1240px;margin:0 auto;padding-bottom:50px;">
        <!-- Header -->
        <div style="display:flex;justify-content:space-between;align-items:center;flex-wrap:wrap;gap:16px;margin-bottom:20px;">
          <div>
            <div style="font-size:12.5px;color:#64748b;margin-bottom:4px;display:flex;align-items:center;gap:6px;">
              <span>Lab & Diagnostics</span>
              <span style="color:#cbd5e1;">/</span>
              <span style="color:#0f172a;font-weight:600;">Lab Reports Archive</span>
            </div>
            <div style="display:flex;align-items:center;gap:12px;">
              <h1 class="page-title" style="margin:0;font-size:22px;font-weight:800;color:#0f172a;">Diagnostic Reports Archive</h1>
              <span style="background:#e6f4f2;color:#168F88;font-size:12px;font-weight:700;padding:2px 9px;border-radius:12px;">${allRpts.length} Investigations</span>
            </div>
            <p style="margin:4px 0 0;font-size:13.5px;color:#64748b;">
              Consolidated medical diagnostics archive with structured biochemical readings, radiology impressions & clinician reviews.
            </p>
          </div>
          <button type="button" class="primary" data-action="open-upload-lab-report" style="display:inline-flex;align-items:center;gap:8px;background:#168F88;color:#fff;font-weight:600;padding:10px 18px;border-radius:8px;border:none;cursor:pointer;">
            + Upload New Report
          </button>
        </div>

        <!-- Category Tabs -->
        <div style="display:flex;gap:8px;border-bottom:1px solid #e2e8f0;margin-bottom:20px;overflow-x:auto;">
          ${[
            { id: 'All', label: 'All Investigations (' + allRpts.length + ')' },
            { id: 'Blood Tests', label: 'Blood Tests & Pathology (' + allRpts.filter(r => r.category === 'Blood Tests').length + ')' },
            { id: 'Radiology', label: 'Radiology & Imaging (' + allRpts.filter(r => r.category === 'Radiology').length + ')' },
            { id: 'Other', label: 'Other Diagnostics (' + allRpts.filter(r => r.category === 'Other').length + ')' }
          ].map(tb => `
            <button type="button" class="cond-chip ${archiveCategoryTab === tb.id ? 'active' : ''}" onclick="window.setArchiveCategoryTab('${tb.id}')" style="padding:8px 16px;border-radius:8px 8px 0 0;font-size:13px;font-weight:600;border:none;border-bottom:${archiveCategoryTab === tb.id ? '2px solid #168F88' : 'none'};background:${archiveCategoryTab === tb.id ? '#fff' : 'transparent'};color:${archiveCategoryTab === tb.id ? '#168F88' : '#64748b'};cursor:pointer;">
              ${tb.label}
            </button>
          `).join('')}
        </div>

        <!-- Master-Detail Split Layout -->
        <div style="display:grid;grid-template-columns:380px 1fr;gap:20px;align-items:start;">
          <!-- Left: Filterable List -->
          <div class="card" style="padding:16px;border-radius:12px;background:#fff;border:1px solid #e2e8f0;box-shadow:0 1px 3px rgba(0,0,0,0.02);">
            <div style="margin-bottom:12px;">
              <input type="text" placeholder="Filter patient or test name..." value="${esc(archiveSearch)}" style="width:100%;padding:8px 12px;font-size:12.5px;border:1px solid #cbd5e1;border-radius:6px;" oninput="window.setArchiveSearch(this.value)">
            </div>

            <div style="display:flex;flex-direction:column;gap:8px;max-height:680px;overflow-y:auto;">
              ${categoryFiltered.length > 0 ? categoryFiltered.map(r => `
                <div onclick="window.selectArchiveReport('${esc(r.id)}')" style="padding:12px 14px;border-radius:8px;border:1px solid ${selectedArchiveReportId === r.id ? '#168F88' : '#e2e8f0'};background:${selectedArchiveReportId === r.id ? '#f0fdfa' : '#fff'};cursor:pointer;transition:all 0.15s ease;">
                  <div style="display:flex;justify-content:space-between;align-items:start;margin-bottom:4px;">
                    <span style="font-size:11px;font-weight:700;color:#168F88;">${esc(r.report_number)}</span>
                    <span style="font-size:11px;color:#64748b;">${fmtDate(r.report_date)}</span>
                  </div>
                  <div style="font-size:13.5px;font-weight:700;color:#0f172a;margin-bottom:2px;">${esc(r.patient_name)}</div>
                  <div style="font-size:12px;color:#334155;margin-bottom:4px;">${esc(r.test_name)}</div>
                  <div style="display:flex;justify-content:space-between;align-items:center;font-size:11px;">
                    <span style="color:#64748b;">${esc(r.external_lab_name || 'Partner Lab')}</span>
                    ${r.is_abnormal ? `<span style="color:#dc2626;font-weight:700;">⚠️ Abnormal</span>` : `<span style="color:#16a34a;font-weight:600;">Normal</span>`}
                  </div>
                </div>
              `).join('') : `
                <div style="padding:32px 16px;text-align:center;color:#64748b;font-size:13px;">
                  No reports in this category.
                </div>
              `}
            </div>
          </div>

          <!-- Right: Detailed Report Viewer -->
          <div class="card" style="padding:24px;border-radius:12px;background:#fff;border:1px solid #e2e8f0;box-shadow:0 1px 3px rgba(0,0,0,0.02);">
            ${activeReport ? renderActiveReportView(activeReport) : `
              <div style="padding:60px 20px;text-align:center;color:#64748b;">
                <div style="font-size:32px;margin-bottom:12px;">📑</div>
                <div style="font-size:16px;font-weight:600;color:#0f172a;">Select a report from the list to preview details</div>
              </div>
            `}
          </div>
        </div>
      </div>
    `;
  };

  function renderActiveReportView(r) {
    return `
      <div>
        <!-- Top Toolbar & Print Actions -->
        <div style="display:flex;justify-content:space-between;align-items:center;border-bottom:1px solid #e2e8f0;padding-bottom:16px;margin-bottom:20px;">
          <div>
            <span style="font-size:11.5px;font-weight:700;color:#168F88;text-transform:uppercase;letter-spacing:0.5px;">Official Diagnostic Record</span>
            <h2 style="margin:2px 0 0;font-size:20px;font-weight:800;color:#0f172a;">${esc(r.test_name)}</h2>
          </div>
          <div style="display:flex;gap:8px;">
            <button type="button" class="light small" onclick="window.printReportDirectly('${esc(r.id)}')" style="display:inline-flex;align-items:center;gap:6px;padding:7px 14px;border-radius:6px;font-weight:600;">
              🖨️ Print Report
            </button>
            ${r.status === 'Pending Review' ? `
              <button type="button" class="primary small" data-action="open-review-lab-report" data-id="${esc(r.id)}" style="display:inline-flex;align-items:center;gap:6px;padding:7px 14px;border-radius:6px;font-weight:600;background:#168F88;">
                🩺 Review &amp; Sign
              </button>
            ` : ''}
          </div>
        </div>

        <!-- Patient Demographics & Investigation Banner -->
        <div style="background:#f8fafc;border:1px solid #e2e8f0;border-radius:10px;padding:16px 18px;margin-bottom:20px;display:grid;grid-template-columns:repeat(4,1fr);gap:14px;">
          <div>
            <div style="font-size:11px;color:#64748b;font-weight:600;text-transform:uppercase;">Patient Name</div>
            <div style="font-size:14px;font-weight:700;color:#0f172a;margin-top:2px;">${esc(r.patient_name)}</div>
            <div style="font-size:11.5px;color:#64748b;">${esc(r.patient_code)}</div>
          </div>
          <div>
            <div style="font-size:11px;color:#64748b;font-weight:600;text-transform:uppercase;">Report Number</div>
            <div style="font-size:14px;font-weight:700;color:#168F88;margin-top:2px;">${esc(r.report_number)}</div>
            <div style="font-size:11.5px;color:#64748b;">Date: ${fmtDate(r.report_date)}</div>
          </div>
          <div>
            <div style="font-size:11px;color:#64748b;font-weight:600;text-transform:uppercase;">External Diagnostic Centre</div>
            <div style="font-size:14px;font-weight:700;color:#0f172a;margin-top:2px;">${esc(r.external_lab_name || 'Partner Lab')}</div>
            <div style="font-size:11.5px;color:#64748b;">Category: ${esc(r.category)}</div>
          </div>
          <div>
            <div style="font-size:11px;color:#64748b;font-weight:600;text-transform:uppercase;">Overall Assessment</div>
            <div style="margin-top:4px;">
              ${r.is_abnormal ? `
                <span style="background:#fee2e2;color:#991b1b;border:1px solid #fca5a5;padding:2px 8px;border-radius:12px;font-size:11.5px;font-weight:700;">⚠️ Abnormal</span>
              ` : `
                <span style="background:#f0fdf4;color:#166534;border:1px solid #bbf7d0;padding:2px 8px;border-radius:12px;font-size:11.5px;font-weight:600;">✓ Normal</span>
              `}
            </div>
          </div>
        </div>

        <!-- Structured Parameters Table (Blood Tests) -->
        ${(r.parameters && r.parameters.length > 0) ? `
          <div style="margin-bottom:20px;">
            <h4 style="margin:0 0 10px;font-size:14px;font-weight:700;color:#0f172a;">Observed Quantitative Parameters</h4>
            <div class="table-scroll" style="border:1px solid #e2e8f0;border-radius:8px;overflow:hidden;">
              <table style="width:100%;font-size:13px;border-collapse:collapse;">
                <thead>
                  <tr style="background:#f1f5f9;border-bottom:1px solid #e2e8f0;">
                    <th style="padding:9px 12px;text-align:left;color:#475569;font-weight:600;">Investigation Parameter</th>
                    <th style="padding:9px 12px;text-align:right;color:#475569;font-weight:600;">Observed Value</th>
                    <th style="padding:9px 12px;text-align:left;color:#475569;font-weight:600;">Unit</th>
                    <th style="padding:9px 12px;text-align:left;color:#475569;font-weight:600;">Reference Biological Interval</th>
                    <th style="padding:9px 12px;text-align:center;color:#475569;font-weight:600;">Flag</th>
                  </tr>
                </thead>
                <tbody>
                  ${r.parameters.map(p => {
                    const isHigh = p.flag === 'High';
                    const isLow = p.flag === 'Low';
                    const isAbn = isHigh || isLow || p.flag === 'Abnormal';
                    return `
                      <tr style="border-bottom:1px solid #f1f5f9;background:${isAbn ? '#fff7ed' : '#fff'};">
                        <td style="padding:8px 12px;font-weight:600;color:#0f172a;">${esc(p.name)}</td>
                        <td style="padding:8px 12px;text-align:right;font-weight:700;color:${isAbn ? '#c2410c' : '#0f172a'};">${esc(p.value)}</td>
                        <td style="padding:8px 12px;color:#64748b;">${esc(p.unit)}</td>
                        <td style="padding:8px 12px;color:#64748b;">${esc(p.reference_range)}</td>
                        <td style="padding:8px 12px;text-align:center;">
                          <span style="font-size:11px;font-weight:700;padding:2px 8px;border-radius:10px;background:${isAbn ? '#ffedd5' : '#ecfdf5'};color:${isAbn ? '#9a3412' : '#047857'};">
                            ${esc(p.flag || 'Normal')}
                          </span>
                        </td>
                      </tr>
                    `;
                  }).join('')}
                </tbody>
              </table>
            </div>
          </div>
        ` : ''}

        <!-- Findings Summary & Impression -->
        <div style="display:grid;grid-template-columns:1fr 1fr;gap:16px;margin-bottom:20px;">
          <div style="background:#f8fafc;border:1px solid #e2e8f0;border-radius:8px;padding:14px;">
            <div style="font-size:11.5px;font-weight:700;color:#64748b;text-transform:uppercase;margin-bottom:6px;">Laboratory Findings / Description</div>
            <p style="margin:0;font-size:13px;line-height:1.5;color:#334155;white-space:pre-wrap;">${esc(r.findings_summary || 'No detailed descriptive narrative entered.')}</p>
          </div>
          <div style="background:#f8fafc;border:1px solid #e2e8f0;border-radius:8px;padding:14px;">
            <div style="font-size:11.5px;font-weight:700;color:#64748b;text-transform:uppercase;margin-bottom:6px;">Diagnostic Impression</div>
            <p style="margin:0;font-size:13px;line-height:1.5;color:#334155;font-weight:600;white-space:pre-wrap;">${esc(r.impression || 'Unremarkable / Normal examination.')}</p>
          </div>
        </div>

        <!-- Attached File / Original External Scan Preview -->
        ${(r.file_name || r.file_url) ? `
          <div style="background:#f0fdfa;border:1px solid #ccfbf1;border-radius:8px;padding:12px 16px;margin-bottom:20px;display:flex;justify-content:space-between;align-items:center;">
            <div style="display:flex;align-items:center;gap:10px;">
              <span style="font-size:22px;">📎</span>
              <div>
                <div style="font-size:13px;font-weight:700;color:#0f766e;">Attached Report Document: ${esc(r.file_name || 'External_Lab_Report.pdf')}</div>
                <div style="font-size:11.5px;color:#64748b;">${r.file_size ? Math.round(r.file_size / 1024) + ' KB' : 'PDF Document'}</div>
              </div>
            </div>
            ${r.file_url ? `
              <a href="${esc(r.file_url)}" download="${esc(r.file_name || 'Report.pdf')}" class="light small" style="padding:6px 14px;border-radius:6px;background:#fff;text-decoration:none;font-weight:600;color:#0f766e;border:1px solid #99f6e4;">Download Attachment</a>
            ` : ''}
          </div>
        ` : ''}

        <!-- Clinician Review & Sign-Off Block -->
        <div style="background:#fff;border:1px solid ${r.status === 'Reviewed & Completed' ? '#a7f3d0' : '#fde68a'};border-radius:10px;padding:16px 18px;">
          <div style="display:flex;justify-content:space-between;align-items:center;margin-bottom:8px;">
            <div style="font-size:12px;font-weight:700;color:${r.status === 'Reviewed & Completed' ? '#065f46' : '#92400e'};text-transform:uppercase;display:flex;align-items:center;gap:6px;">
              <span>🩺</span> Clinician Review &amp; Rehabilitation Sign-off
            </div>
            <span style="font-size:12px;font-weight:600;color:#64748b;">
              ${r.reviewed_by_name ? `Signed by: <b>${esc(r.reviewed_by_name)}</b> on ${fmtDate(r.reviewed_at)}` : 'Awaiting clinical review'}
            </span>
          </div>
          <div style="font-size:13px;color:#334155;margin-bottom:8px;">
            <b>Clinical Interpretation:</b> ${esc(r.clinical_notes || 'Pending clinician notes.')}
          </div>
          ${r.follow_up_recommendation ? `
            <div style="font-size:13px;color:#0f766e;">
              <b>Follow-up Recommendation:</b> ${esc(r.follow_up_recommendation)}
            </div>
          ` : ''}
        </div>
      </div>
    `;
  }

  window.setArchiveCategoryTab = function (tb) { archiveCategoryTab = tb; window.hospaiSetPage('Lab Reports'); };
  window.setArchiveSearch = function (v) { archiveSearch = v; window.hospaiSetPage('Lab Reports'); };
  window.selectArchiveReport = function (id) { selectedArchiveReportId = id; window.hospaiSetPage('Lab Reports'); };

  // ===========================================================================
  // MODALS & EVENT HANDLERS
  // ===========================================================================

  // 1. New Test Request Modal
  window.openNewDiagnosticRequestModal = function (preselectedPatientId = null) {
    const s = getS();
    const patients = s?.patients || [];
    const cat = getCatalogue();
    const centres = getCentres();
    const user = getUser();

    // Group catalogue by category
    const catByCategory = {};
    cat.forEach(t => {
      const c = t.category || 'Blood Tests';
      if (!catByCategory[c]) catByCategory[c] = [];
      catByCategory[c].push(t);
    });

    const bodyHtml = `
      <form id="newDiagReqForm" style="display:flex;flex-direction:column;gap:16px;">
        <!-- Patient Selector -->
        <div>
          <label style="display:block;font-size:13px;font-weight:600;color:#334155;margin-bottom:4px;">
            Select Patient <span style="color:#ef4444;">*</span>
          </label>
          <select id="reqPatientSelect" required style="width:100%;padding:9px 12px;font-size:13px;border:1px solid #cbd5e1;border-radius:8px;">
            <option value="">-- Choose Registered Patient --</option>
            ${patients.map(p => {
              const code = p.patient_code || ('PT-' + (p.id || '').slice(0, 4));
              const isSel = preselectedPatientId === p.id;
              return `<option value="${esc(p.id)}" ${isSel ? 'selected' : ''}>${esc(p.name)} (${esc(code)}) - ${esc(p.age || '—')}y, ${esc(p.phone || '')}</option>`;
            }).join('')}
          </select>
        </div>

        <!-- Priority & Prescribing Doctor -->
        <div style="display:grid;grid-template-columns:1fr 1fr;gap:14px;">
          <div>
            <label style="display:block;font-size:13px;font-weight:600;color:#334155;margin-bottom:4px;">
              Requisition Priority <span style="color:#ef4444;">*</span>
            </label>
            <select id="reqPrioritySelect" style="width:100%;padding:9px 12px;font-size:13px;border:1px solid #cbd5e1;border-radius:8px;">
              <option value="Routine" selected>Routine (Standard 24h Turnaround)</option>
              <option value="Urgent">Urgent (Expedite 8h Turnaround)</option>
              <option value="High">High / Stat Priority</option>
            </select>
          </div>
          <div>
            <label style="display:block;font-size:13px;font-weight:600;color:#334155;margin-bottom:4px;">
              Ordering Clinician
            </label>
            <input type="text" id="reqDoctorInput" value="${esc(user?.name || 'Dr. Rahul Kumar, MPT')}" readonly style="width:100%;padding:9px 12px;font-size:13px;border:1px solid #cbd5e1;border-radius:8px;background:#f8fafc;color:#64748b;">
          </div>
        </div>

        <!-- Test Selection from Catalogue -->
        <div>
          <div style="display:flex;justify-content:space-between;align-items:center;margin-bottom:6px;">
            <label style="font-size:13px;font-weight:600;color:#334155;">
              Select Investigations to Order <span style="color:#ef4444;">*</span>
            </label>
            <span style="font-size:11.5px;color:#168F88;font-weight:600;" id="reqSelectedTestCount">0 selected</span>
          </div>

          <div style="max-height:220px;overflow-y:auto;border:1px solid #cbd5e1;border-radius:8px;padding:10px 14px;background:#f8fafc;">
            ${Object.keys(catByCategory).map(catKey => `
              <div style="margin-bottom:10px;">
                <div style="font-size:11.5px;font-weight:700;color:#168F88;text-transform:uppercase;margin-bottom:6px;border-bottom:1px solid #e2e8f0;padding-bottom:2px;">${esc(catKey)}</div>
                <div style="display:grid;grid-template-columns:1fr 1fr;gap:6px;">
                  ${catByCategory[catKey].map(t => `
                    <label style="display:flex;align-items:start;gap:8px;font-size:12.5px;color:#334155;cursor:pointer;background:#fff;padding:6px 8px;border-radius:6px;border:1px solid #e2e8f0;">
                      <input type="checkbox" name="selectedTests" value="${esc(t.code)}" data-name="${esc(t.name)}" data-category="${esc(t.category)}" onchange="window.updateReqTestSelectionCount()">
                      <div>
                        <div style="font-weight:600;color:#0f172a;">${esc(t.name)}</div>
                        <div style="font-size:11px;color:#64748b;">Code: ${esc(t.code)} ${t.sample_type ? '· ' + esc(t.sample_type) : ''}</div>
                      </div>
                    </label>
                  `).join('')}
                </div>
              </div>
            `).join('')}
          </div>
        </div>

        <!-- Clinical Reason & Indications -->
        <div>
          <label style="display:block;font-size:13px;font-weight:600;color:#334155;margin-bottom:4px;">
            Clinical Reason & Suspected Findings
          </label>
          <textarea id="reqClinicalReason" rows="2" placeholder="e.g. Rule out post-operative deep vein thrombosis, persistent knee effusion with warmth post TKR day 14..." style="width:100%;padding:8px 12px;font-size:13px;border:1px solid #cbd5e1;border-radius:8px;"></textarea>
        </div>

        <!-- Special Instructions -->
        <div>
          <label style="display:block;font-size:13px;font-weight:600;color:#334155;margin-bottom:4px;">
            Special Instructions for External Reference Lab
          </label>
          <textarea id="reqSpecialInstructions" rows="2" placeholder="e.g. Weight-bearing views mandatory for knee radiographs. Patient cannot tolerate prolonged supine position." style="width:100%;padding:8px 12px;font-size:13px;border:1px solid #cbd5e1;border-radius:8px;"></textarea>
        </div>

        <!-- Auto Referral Toggle -->
        <div style="background:#f0fdfa;border:1px solid #ccfbf1;border-radius:8px;padding:12px 14px;">
          <label style="display:flex;align-items:center;gap:8px;font-size:13px;font-weight:600;color:#0f766e;cursor:pointer;">
            <input type="checkbox" id="reqAutoReferralToggle" onchange="document.getElementById('autoReferralBox').style.display = this.checked ? 'block' : 'none'">
            <span>Generate External Partner Lab Referral Order Immediately</span>
          </label>

          <div id="autoReferralBox" style="display:none;margin-top:10px;padding-top:10px;border-top:1px solid #99f6e4;">
            <div style="display:grid;grid-template-columns:1fr 1fr;gap:12px;">
              <div>
                <label style="display:block;font-size:12px;font-weight:600;color:#0f766e;margin-bottom:4px;">Select Partner Lab</label>
                <select id="reqExternalLabSelect" style="width:100%;padding:8px 10px;font-size:12.5px;border:1px solid #99f6e4;border-radius:6px;background:#fff;">
                  ${centres.map(c => `<option value="${esc(c.id)}">${esc(c.name)} (${esc(c.contact_number || 'Partner')})</option>`).join('')}
                </select>
              </div>
              <div>
                <label style="display:block;font-size:12px;font-weight:600;color:#0f766e;margin-bottom:4px;">Collection / Visit Mode</label>
                <select id="reqCollectionMode" style="width:100%;padding:8px 10px;font-size:12.5px;border:1px solid #99f6e4;border-radius:6px;background:#fff;">
                  <option value="Centre Walk-in">Patient Walk-in to Centre</option>
                  <option value="Home Collection">Home Sample Collection</option>
                  <option value="Hospital Collection">Hospital Pick-up</option>
                </select>
              </div>
            </div>
          </div>
        </div>
      </form>
    `;

    const footerHtml = `
      <button type="button" class="light" onclick="document.getElementById('dialog').close()" style="padding:9px 18px;border-radius:8px;font-size:13px;">Cancel</button>
      <button type="button" class="primary" onclick="window.submitNewDiagnosticRequest()" style="padding:9px 22px;border-radius:8px;font-size:13px;background:#168F88;color:#fff;font-weight:600;border:none;cursor:pointer;">
        Create Test Requisition
      </button>
    `;

    showModal('New Diagnostic Test Requisition', bodyHtml, footerHtml);
  };

  window.updateReqTestSelectionCount = function () {
    const checked = document.querySelectorAll('input[name="selectedTests"]:checked');
    const el = document.getElementById('reqSelectedTestCount');
    if (el) el.textContent = `${checked.length} selected`;
  };

  window.submitNewDiagnosticRequest = async function () {
    const ptId = document.getElementById('reqPatientSelect')?.value;
    if (!ptId) {
      if (typeof toast === 'function') toast('Please select a patient.', 'error');
      return;
    }

    const checkedBoxes = Array.from(document.querySelectorAll('input[name="selectedTests"]:checked'));
    if (checkedBoxes.length === 0) {
      if (typeof toast === 'function') toast('Please select at least one diagnostic test.', 'error');
      return;
    }

    const priority = document.getElementById('reqPrioritySelect')?.value || 'Routine';
    const reason = document.getElementById('reqClinicalReason')?.value || '';
    const specialInst = document.getElementById('reqSpecialInstructions')?.value || '';
    const autoRef = document.getElementById('reqAutoReferralToggle')?.checked || false;
    const labId = document.getElementById('reqExternalLabSelect')?.value || null;
    const collMode = document.getElementById('reqCollectionMode')?.value || 'Centre Walk-in';

    const testItems = checkedBoxes.map(cb => ({
      test_code: cb.value,
      test_name: cb.dataset.name,
      category: cb.dataset.category || 'Blood Tests',
      notes: ''
    }));

    const primaryCat = testItems[0]?.category || 'Blood Tests';

    try {
      if (typeof transact === 'function') {
        await transact('diagnosticRequestCreate', {
          patient_id: ptId,
          category: primaryCat,
          priority: priority,
          clinical_reason: reason,
          special_instructions: specialInst,
          tests: testItems,
          auto_referral: autoRef,
          external_lab_id: labId,
          collection_mode: collMode
        });
      }
      closeModal();
      if (typeof toast === 'function') toast('Test request created successfully!');
      window.hospaiSetPage('Test Requests');
    } catch (err) {
      if (typeof toast === 'function') toast('Failed to create request: ' + err.message, 'error');
    }
  };

  // 2. Create Lab Referral Modal
  window.openCreateLabReferralModal = function (preselectedRequestId = null) {
    const reqs = getRequests().filter(r => r.status === 'Requested' || r.status === 'Referred');
    const centres = getCentres();

    const bodyHtml = `
      <form id="createLabReferralForm" style="display:flex;flex-direction:column;gap:16px;">
        <div>
          <label style="display:block;font-size:13px;font-weight:600;color:#334155;margin-bottom:4px;">
            Select Pending Test Requisition <span style="color:#ef4444;">*</span>
          </label>
          <select id="refRequestSelect" required style="width:100%;padding:9px 12px;font-size:13px;border:1px solid #cbd5e1;border-radius:8px;">
            <option value="">-- Choose Requisition --</option>
            ${reqs.map(r => {
              const tests = (r.items || []).map(i => i.test_name).join(', ');
              const isSel = preselectedRequestId === r.id;
              return `<option value="${esc(r.id)}" ${isSel ? 'selected' : ''}>${esc(r.request_number)} - ${esc(r.patient_name)} (${esc(tests)})</option>`;
            }).join('')}
          </select>
        </div>

        <div>
          <label style="display:block;font-size:13px;font-weight:600;color:#334155;margin-bottom:4px;">
            Select External Partner Diagnostic Centre <span style="color:#ef4444;">*</span>
          </label>
          <select id="refCentreSelect" required style="width:100%;padding:9px 12px;font-size:13px;border:1px solid #cbd5e1;border-radius:8px;">
            ${centres.map(c => `
              <option value="${esc(c.id)}">${esc(c.name)} - ${esc(c.address || '')} (📞 ${esc(c.contact_number || 'Direct')})</option>
            `).join('')}
          </select>
        </div>

        <div style="display:grid;grid-template-columns:1fr 1fr;gap:14px;">
          <div>
            <label style="display:block;font-size:13px;font-weight:600;color:#334155;margin-bottom:4px;">
              Sample Collection / Visit Mode
            </label>
            <select id="refCollectionModeSelect" style="width:100%;padding:9px 12px;font-size:13px;border:1px solid #cbd5e1;border-radius:8px;">
              <option value="Centre Walk-in">Patient Walk-in to Centre</option>
              <option value="Home Collection">Home Sample Collection</option>
              <option value="Hospital Collection">Hospital Pick-up</option>
            </select>
          </div>
          <div>
            <label style="display:block;font-size:13px;font-weight:600;color:#334155;margin-bottom:4px;">
              Referral Priority
            </label>
            <select id="refPrioritySelect" style="width:100%;padding:9px 12px;font-size:13px;border:1px solid #cbd5e1;border-radius:8px;">
              <option value="Routine">Routine</option>
              <option value="Urgent">Urgent</option>
              <option value="High">High</option>
            </select>
          </div>
        </div>

        <div>
          <label style="display:block;font-size:13px;font-weight:600;color:#334155;margin-bottom:4px;">
            Referral Notes & Special Clinical Instructions
          </label>
          <textarea id="refNotesInput" rows="2" placeholder="Instructions for external technician or radiologist..." style="width:100%;padding:8px 12px;font-size:13px;border:1px solid #cbd5e1;border-radius:8px;"></textarea>
        </div>
      </form>
    `;

    const footerHtml = `
      <button type="button" class="light" onclick="document.getElementById('dialog').close()" style="padding:9px 18px;border-radius:8px;font-size:13px;">Cancel</button>
      <button type="button" class="primary" onclick="window.submitLabReferral()" style="padding:9px 22px;border-radius:8px;font-size:13px;background:#168F88;color:#fff;font-weight:600;border:none;cursor:pointer;">
        Issue External Referral Order
      </button>
    `;

    showModal('Issue External Lab Referral Order', bodyHtml, footerHtml);
  };

  window.submitLabReferral = async function () {
    const reqId = document.getElementById('refRequestSelect')?.value;
    const labId = document.getElementById('refCentreSelect')?.value;
    const mode = document.getElementById('refCollectionModeSelect')?.value || 'Centre Walk-in';
    const prio = document.getElementById('refPrioritySelect')?.value || 'Routine';
    const notes = document.getElementById('refNotesInput')?.value || '';

    if (!reqId) {
      if (typeof toast === 'function') toast('Please choose a test request.', 'error');
      return;
    }
    if (!labId) {
      if (typeof toast === 'function') toast('Please choose an external diagnostic centre.', 'error');
      return;
    }

    try {
      if (typeof transact === 'function') {
        await transact('diagnosticReferralCreate', {
          request_id: reqId,
          external_lab_id: labId,
          priority: prio,
          sample_collection_mode: mode,
          referral_notes: notes
        });
      }
      closeModal();
      if (typeof toast === 'function') toast('Referral order generated successfully!');
      window.hospaiSetPage('External Lab Referrals');
    } catch (err) {
      if (typeof toast === 'function') toast('Failed to create referral: ' + err.message, 'error');
    }
  };

  // 3. Upload Lab Report Modal
  window.openUploadLabReportModal = function (preselect = {}) {
    const patients = getS()?.patients || [];
    const centres = getCentres();
    const cat = getCatalogue();
    const reqs = getRequests();

    const bodyHtml = `
      <form id="uploadReportForm" style="display:flex;flex-direction:column;gap:14px;">
        <!-- Patient Selector -->
        <div>
          <label style="display:block;font-size:13px;font-weight:600;color:#334155;margin-bottom:4px;">
            Patient <span style="color:#ef4444;">*</span>
          </label>
          <select id="rptPatientSelect" required style="width:100%;padding:9px 12px;font-size:13px;border:1px solid #cbd5e1;border-radius:8px;">
            <option value="">-- Choose Patient --</option>
            ${patients.map(p => {
              const code = p.patient_code || ('PT-' + (p.id || '').slice(0, 4));
              const isSel = preselect.patientId === p.id;
              return `<option value="${esc(p.id)}" ${isSel ? 'selected' : ''}>${esc(p.name)} (${esc(code)})</option>`;
            }).join('')}
          </select>
        </div>

        <!-- Test Name & Category -->
        <div style="display:grid;grid-template-columns:1fr 1fr;gap:12px;">
          <div>
            <label style="display:block;font-size:13px;font-weight:600;color:#334155;margin-bottom:4px;">
              Investigation Name <span style="color:#ef4444;">*</span>
            </label>
            <input type="text" id="rptTestNameInput" placeholder="e.g. Complete Blood Count (CBC) with ESR" required style="width:100%;padding:9px 12px;font-size:13px;border:1px solid #cbd5e1;border-radius:8px;">
          </div>
          <div>
            <label style="display:block;font-size:13px;font-weight:600;color:#334155;margin-bottom:4px;">
              Investigation Category
            </label>
            <select id="rptCategorySelect" style="width:100%;padding:9px 12px;font-size:13px;border:1px solid #cbd5e1;border-radius:8px;">
              <option value="Blood Tests">Blood Tests &amp; Pathology</option>
              <option value="Radiology">Radiology &amp; Imaging (X-Ray, MRI, CT)</option>
              <option value="Other">Other Diagnostics (ECG, EMG, NCV)</option>
            </select>
          </div>
        </div>

        <!-- External Lab & Report Date -->
        <div style="display:grid;grid-template-columns:1fr 1fr;gap:12px;">
          <div>
            <label style="display:block;font-size:13px;font-weight:600;color:#334155;margin-bottom:4px;">
              External Diagnostic Centre
            </label>
            <select id="rptCentreSelect" style="width:100%;padding:9px 12px;font-size:13px;border:1px solid #cbd5e1;border-radius:8px;">
              <option value="">Other / Walk-in Centre</option>
              ${centres.map(c => `<option value="${esc(c.id)}">${esc(c.name)}</option>`).join('')}
            </select>
          </div>
          <div>
            <label style="display:block;font-size:13px;font-weight:600;color:#334155;margin-bottom:4px;">
              Report Date
            </label>
            <input type="date" id="rptDateInput" value="${new Date().toISOString().slice(0, 10)}" style="width:100%;padding:9px 12px;font-size:13px;border:1px solid #cbd5e1;border-radius:8px;">
          </div>
        </div>

        <!-- File Attachment (PDF / Image) -->
        <div style="border:2px dashed #cbd5e1;border-radius:8px;padding:16px;text-align:center;background:#f8fafc;">
          <input type="file" id="rptFileInput" accept=".pdf,image/png,image/jpeg" style="display:none;" onchange="window.handleReportFileSelect(this)">
          <button type="button" class="light small" onclick="document.getElementById('rptFileInput').click()" style="padding:6px 14px;border-radius:6px;font-weight:600;">
            📎 Select Report File (PDF / JPG / PNG)
          </button>
          <div id="rptFileLabel" style="margin-top:6px;font-size:12px;color:#64748b;">No document attached yet</div>
        </div>

        <!-- Findings Summary & Impression -->
        <div style="display:grid;grid-template-columns:1fr 1fr;gap:12px;">
          <div>
            <label style="display:block;font-size:13px;font-weight:600;color:#334155;margin-bottom:4px;">
              Technician / Lab Findings Summary
            </label>
            <textarea id="rptFindingsInput" rows="2" placeholder="Key observed findings or radiologist description..." style="width:100%;padding:8px 12px;font-size:13px;border:1px solid #cbd5e1;border-radius:8px;"></textarea>
          </div>
          <div>
            <label style="display:block;font-size:13px;font-weight:600;color:#334155;margin-bottom:4px;">
              Impression / Diagnostic Summary
            </label>
            <textarea id="rptImpressionInput" rows="2" placeholder="Overall diagnosis or radiographic impression..." style="width:100%;padding:8px 12px;font-size:13px;border:1px solid #cbd5e1;border-radius:8px;"></textarea>
          </div>
        </div>

        <!-- Abnormal Flag Toggle -->
        <div>
          <label style="display:inline-flex;align-items:center;gap:8px;font-size:13px;font-weight:600;color:#991b1b;cursor:pointer;">
            <input type="checkbox" id="rptIsAbnormalInput">
            <span>⚠️ Flag as Abnormal / Critical Findings</span>
          </label>
        </div>

        <!-- Quantitative Parameters Table (Optional) -->
        <div style="border:1px solid #e2e8f0;border-radius:8px;padding:12px;background:#f8fafc;">
          <div style="display:flex;justify-content:space-between;align-items:center;margin-bottom:8px;">
            <span style="font-size:12.5px;font-weight:700;color:#334155;">Quantitative Readings (Optional for blood chemistry)</span>
            <button type="button" class="light small" onclick="window.addReportParamRow()" style="font-size:11.5px;padding:3px 8px;border-radius:4px;">+ Add Parameter</button>
          </div>
          <div id="rptParamRowsContainer" style="display:flex;flex-direction:column;gap:6px;">
            <!-- Param rows injected dynamically -->
          </div>
        </div>

        <input type="hidden" id="rptRequestIdHidden" value="${esc(preselect.requestId || '')}">
        <input type="hidden" id="rptReferralIdHidden" value="${esc(preselect.referralId || '')}">
        <input type="hidden" id="rptFileUrlHidden" value="">
        <input type="hidden" id="rptFileNameHidden" value="">
        <input type="hidden" id="rptFileSizeHidden" value="0">
      </form>
    `;

    const footerHtml = `
      <button type="button" class="light" onclick="document.getElementById('dialog').close()" style="padding:9px 18px;border-radius:8px;font-size:13px;">Cancel</button>
      <button type="button" class="primary" onclick="window.submitUploadLabReport()" style="padding:9px 22px;border-radius:8px;font-size:13px;background:#168F88;color:#fff;font-weight:600;border:none;cursor:pointer;">
        Save &amp; Queue for Review
      </button>
    `;

    showModal('Upload Diagnostic Report', bodyHtml, footerHtml);
  };

  window.handleReportFileSelect = function (input) {
    const file = input.files?.[0];
    if (!file) return;

    const label = document.getElementById('rptFileLabel');
    if (label) label.textContent = `${file.name} (${Math.round(file.size / 1024)} KB)`;

    const rdr = new FileReader();
    rdr.onload = function (e) {
      const urlHidden = document.getElementById('rptFileUrlHidden');
      const nameHidden = document.getElementById('rptFileNameHidden');
      const sizeHidden = document.getElementById('rptFileSizeHidden');
      if (urlHidden) urlHidden.value = e.target.result;
      if (nameHidden) nameHidden.value = file.name;
      if (sizeHidden) sizeHidden.value = file.size;
    };
    rdr.readAsDataURL(file);
  };

  window.addReportParamRow = function (name = '', val = '', unit = '', range = '', flag = 'Normal') {
    const cont = document.getElementById('rptParamRowsContainer');
    if (!cont) return;

    const div = document.createElement('div');
    div.style.cssText = 'display:grid;grid-template-columns:2fr 1fr 1fr 1.5fr 1fr 30px;gap:6px;align-items:center;';
    div.innerHTML = `
      <input type="text" placeholder="Parameter (e.g. Hemoglobin)" value="${esc(name)}" class="param-name" style="padding:6px 8px;font-size:12px;border:1px solid #cbd5e1;border-radius:4px;">
      <input type="text" placeholder="Value (e.g. 13.5)" value="${esc(val)}" class="param-val" style="padding:6px 8px;font-size:12px;border:1px solid #cbd5e1;border-radius:4px;">
      <input type="text" placeholder="Unit" value="${esc(unit)}" class="param-unit" style="padding:6px 8px;font-size:12px;border:1px solid #cbd5e1;border-radius:4px;">
      <input type="text" placeholder="Reference Interval" value="${esc(range)}" class="param-range" style="padding:6px 8px;font-size:12px;border:1px solid #cbd5e1;border-radius:4px;">
      <select class="param-flag" style="padding:6px 6px;font-size:11.5px;border:1px solid #cbd5e1;border-radius:4px;">
        <option value="Normal" ${flag === 'Normal' ? 'selected' : ''}>Normal</option>
        <option value="High" ${flag === 'High' ? 'selected' : ''}>High</option>
        <option value="Low" ${flag === 'Low' ? 'selected' : ''}>Low</option>
        <option value="Abnormal" ${flag === 'Abnormal' ? 'selected' : ''}>Abnormal</option>
      </select>
      <button type="button" onclick="this.parentElement.remove()" style="background:transparent;border:none;color:#dc2626;font-size:16px;cursor:pointer;">&times;</button>
    `;
    cont.appendChild(div);
  };

  window.submitUploadLabReport = async function () {
    const ptId = document.getElementById('rptPatientSelect')?.value;
    const testName = document.getElementById('rptTestNameInput')?.value;
    if (!ptId || !testName) {
      if (typeof toast === 'function') toast('Please specify patient and test name.', 'error');
      return;
    }

    const cat = document.getElementById('rptCategorySelect')?.value || 'Blood Tests';
    const centreId = document.getElementById('rptCentreSelect')?.value || null;
    const rptDate = document.getElementById('rptDateInput')?.value || new Date().toISOString().slice(0, 10);
    const findings = document.getElementById('rptFindingsInput')?.value || '';
    const impression = document.getElementById('rptImpressionInput')?.value || '';
    const isAbn = document.getElementById('rptIsAbnormalInput')?.checked || false;
    const reqId = document.getElementById('rptRequestIdHidden')?.value || null;
    const refId = document.getElementById('rptReferralIdHidden')?.value || null;
    const fileUrl = document.getElementById('rptFileUrlHidden')?.value || '';
    const fileName = document.getElementById('rptFileNameHidden')?.value || '';
    const fileSize = parseInt(document.getElementById('rptFileSizeHidden')?.value || '0', 10);

    // Collect parameters
    const paramRows = document.querySelectorAll('#rptParamRowsContainer > div');
    const paramList = [];
    paramRows.forEach(row => {
      const pName = row.querySelector('.param-name')?.value;
      const pVal = row.querySelector('.param-val')?.value;
      if (pName && pVal) {
        paramList.push({
          name: pName,
          value: pVal,
          unit: row.querySelector('.param-unit')?.value || '',
          reference_range: row.querySelector('.param-range')?.value || '',
          flag: row.querySelector('.param-flag')?.value || 'Normal'
        });
      }
    });

    try {
      if (typeof transact === 'function') {
        await transact('diagnosticReportUpload', {
          patient_id: ptId,
          test_name: testName,
          category: cat,
          external_lab_id: centreId,
          report_date: rptDate,
          findings_summary: findings,
          impression: impression,
          is_abnormal: isAbn,
          request_id: reqId,
          referral_id: refId,
          file_url: fileUrl,
          file_name: fileName,
          file_size: fileSize,
          parameters: paramList
        });
      }
      closeModal();
      if (typeof toast === 'function') toast('Diagnostic report uploaded successfully!');
      window.hospaiSetPage('Test Reports');
    } catch (err) {
      if (typeof toast === 'function') toast('Failed to upload report: ' + err.message, 'error');
    }
  };

  // 4. Doctor Review & Sign-Off Modal
  window.openReviewLabReportModal = function (rptId) {
    const rpt = getReports().find(r => r.id === rptId);
    if (!rpt) return;
    const user = getUser();

    const bodyHtml = `
      <form id="reviewReportForm" style="display:flex;flex-direction:column;gap:16px;">
        <div style="background:#f8fafc;border:1px solid #e2e8f0;border-radius:8px;padding:14px;display:grid;grid-template-columns:1fr 1fr;gap:12px;">
          <div>
            <div style="font-size:11px;color:#64748b;font-weight:600;text-transform:uppercase;">Patient</div>
            <div style="font-size:14px;font-weight:700;color:#0f172a;">${esc(rpt.patient_name)} (${esc(rpt.patient_code)})</div>
          </div>
          <div>
            <div style="font-size:11px;color:#64748b;font-weight:600;text-transform:uppercase;">Investigation</div>
            <div style="font-size:14px;font-weight:700;color:#168F88;">${esc(rpt.test_name)}</div>
          </div>
          <div>
            <div style="font-size:11px;color:#64748b;font-weight:600;text-transform:uppercase;">Lab Findings</div>
            <div style="font-size:12.5px;color:#334155;">${esc(rpt.findings_summary || 'No narrative provided')}</div>
          </div>
          <div>
            <div style="font-size:11px;color:#64748b;font-weight:600;text-transform:uppercase;">Impression</div>
            <div style="font-size:12.5px;font-weight:600;color:${rpt.is_abnormal ? '#991b1b' : '#166534'};">${esc(rpt.impression || 'Normal')}</div>
          </div>
        </div>

        <div>
          <label style="display:block;font-size:13px;font-weight:600;color:#334155;margin-bottom:4px;">
            Doctor / Clinician Review Notes & Clinical Impression <span style="color:#ef4444;">*</span>
          </label>
          <textarea id="revClinicalNotes" rows="3" required placeholder="Enter clinical interpretation, impact on rehabilitation plan, physical therapy modifications..." style="width:100%;padding:8px 12px;font-size:13px;border:1px solid #cbd5e1;border-radius:8px;">${esc(rpt.clinical_notes || '')}</textarea>
        </div>

        <div>
          <label style="display:block;font-size:13px;font-weight:600;color:#334155;margin-bottom:4px;">
            Follow-up Investigation / Protocol Adjustment
          </label>
          <input type="text" id="revFollowupInput" placeholder="e.g. Repeat ESR & CRP in 14 days, proceed with progressive resistance exercises" value="${esc(rpt.follow_up_recommendation || '')}" style="width:100%;padding:9px 12px;font-size:13px;border:1px solid #cbd5e1;border-radius:8px;">
        </div>

        <div style="font-size:12px;color:#64748b;background:#ecfdf5;padding:10px 14px;border-radius:6px;border:1px solid #a7f3d0;">
          Signing will officially mark this investigation as <b>Completed</b>, log your clinician credential signature stamp, and link the result to the patient's record.
        </div>
      </form>
    `;

    const footerHtml = `
      <button type="button" class="light" onclick="document.getElementById('dialog').close()" style="padding:9px 18px;border-radius:8px;font-size:13px;">Cancel</button>
      <button type="button" class="primary" onclick="window.submitReportReview('${esc(rpt.id)}')" style="padding:9px 22px;border-radius:8px;font-size:13px;background:#168F88;color:#fff;font-weight:600;border:none;cursor:pointer;">
        Sign &amp; Complete Review
      </button>
    `;

    showModal('Doctor Clinical Review & Sign-off', bodyHtml, footerHtml);
  };

  window.submitReportReview = async function (rptId) {
    const notes = document.getElementById('revClinicalNotes')?.value;
    if (!notes) {
      if (typeof toast === 'function') toast('Please enter clinical review notes.', 'error');
      return;
    }
    const followUp = document.getElementById('revFollowupInput')?.value || '';

    try {
      if (typeof transact === 'function') {
        await transact('diagnosticReportReview', {
          report_id: rptId,
          clinical_notes: notes,
          follow_up_recommendation: followUp
        });
      }
      closeModal();
      if (typeof toast === 'function') toast('Clinical review signed and marked Completed!');
      window.hospaiSetPage('Test Reports');
    } catch (err) {
      if (typeof toast === 'function') toast('Failed to review report: ' + err.message, 'error');
    }
  };

  // 5. Print / Preview Requisition Slip Modal
  window.printRequisitionSlip = function (reqId) {
    const r = getRequests().find(x => x.id === reqId);
    if (!r) return;

    const bodyHtml = `
      <div id="requisitionSlipPrintable" style="background:#fff;padding:24px;border:1px solid #e2e8f0;border-radius:8px;font-family:sans-serif;color:#0f172a;">
        <!-- Header -->
        <div style="display:flex;justify-content:space-between;align-items:center;border-bottom:2px solid #168F88;padding-bottom:14px;margin-bottom:16px;">
          <div>
            <h2 style="margin:0;font-size:18px;color:#0f766e;font-weight:800;">RESTORE PHYSIOTHERAPY &amp; REHABILITATION HOSPITAL</h2>
            <div style="font-size:11.5px;color:#64748b;">Clinical Investigation Requisition &amp; Diagnostic Order Slip</div>
          </div>
          <div style="text-align:right;">
            <div style="font-size:14px;font-weight:800;color:#168F88;">${esc(r.request_number)}</div>
            <div style="font-size:11.5px;color:#64748b;">Date: ${fmtDate(r.request_date)}</div>
          </div>
        </div>

        <!-- Patient Demographics -->
        <div style="display:grid;grid-template-columns:repeat(3,1fr);gap:10px;background:#f8fafc;border:1px solid #e2e8f0;border-radius:6px;padding:12px;margin-bottom:16px;font-size:12.5px;">
          <div><b>Patient:</b> ${esc(r.patient_name)}</div>
          <div><b>Patient ID:</b> ${esc(r.patient_code)}</div>
          <div><b>Priority:</b> ${esc(r.priority)}</div>
          <div><b>Ordering Clinician:</b> ${esc(r.requested_by_name || 'Attending Physician')}</div>
          <div><b>Category:</b> ${esc(r.category)}</div>
          <div><b>Status:</b> ${esc(r.status)}</div>
        </div>

        <!-- Clinical Indications -->
        <div style="margin-bottom:16px;font-size:12.5px;">
          <div style="font-weight:700;color:#334155;margin-bottom:4px;">Clinical Reason / Diagnostic Question:</div>
          <div style="background:#fff;border:1px solid #e2e8f0;border-radius:6px;padding:10px;color:#475569;">
            ${esc(r.clinical_reason || 'Rehabilitation evaluation and investigation.')}
          </div>
        </div>

        <!-- Tests Table -->
        <div style="margin-bottom:16px;">
          <div style="font-weight:700;color:#334155;font-size:13px;margin-bottom:6px;">Investigations Prescribed:</div>
          <table style="width:100%;font-size:12.5px;border-collapse:collapse;border:1px solid #cbd5e1;">
            <thead>
              <tr style="background:#f1f5f9;border-bottom:1px solid #cbd5e1;">
                <th style="padding:8px;text-align:left;">S.No</th>
                <th style="padding:8px;text-align:left;">Investigation Code</th>
                <th style="padding:8px;text-align:left;">Test Name</th>
                <th style="padding:8px;text-align:left;">Category</th>
              </tr>
            </thead>
            <tbody>
              ${(r.items || []).map((it, idx) => `
                <tr style="border-bottom:1px solid #e2e8f0;">
                  <td style="padding:8px;">${idx + 1}</td>
                  <td style="padding:8px;font-weight:600;color:#168F88;">${esc(it.test_code || 'LAB')}</td>
                  <td style="padding:8px;font-weight:600;">${esc(it.test_name)}</td>
                  <td style="padding:8px;color:#64748b;">${esc(it.category || r.category)}</td>
                </tr>
              `).join('')}
            </tbody>
          </table>
        </div>

        <!-- Special Instructions -->
        ${r.special_instructions ? `
          <div style="margin-bottom:20px;font-size:12.5px;">
            <div style="font-weight:700;color:#334155;margin-bottom:4px;">Special Instructions for External Lab / Patient:</div>
            <div style="background:#fffbeb;border:1px solid #fef3c7;border-radius:6px;padding:8px 12px;color:#92400e;">
              ${esc(r.special_instructions)}
            </div>
          </div>
        ` : ''}

        <!-- Signature Block -->
        <div style="display:flex;justify-content:space-between;align-items:flex-end;margin-top:30px;padding-top:20px;border-top:1px dashed #cbd5e1;font-size:12px;">
          <div style="color:#64748b;">
            <div>Hospital Seal / Registration # REHAB-2026-HYD</div>
            <div>Valid for 14 days from date of issue</div>
          </div>
          <div style="text-align:center;">
            <div style="height:36px;border-bottom:1px solid #334155;width:180px;margin-bottom:4px;"></div>
            <div style="font-weight:700;">${esc(r.requested_by_name || 'Authorized Medical Officer')}</div>
            <div style="color:#64748b;">Consultant Signature &amp; Stamp</div>
          </div>
        </div>
      </div>
    `;

    const footerHtml = `
      <button type="button" class="light" onclick="document.getElementById('dialog').close()" style="padding:8px 16px;border-radius:6px;">Close</button>
      <button type="button" class="primary" onclick="window.printElement('requisitionSlipPrintable')" style="padding:8px 20px;border-radius:6px;background:#168F88;color:#fff;font-weight:600;border:none;cursor:pointer;">
        🖨️ Print Slip
      </button>
    `;

    showModal(`Requisition Slip: ${r.request_number}`, bodyHtml, footerHtml);
  };

  // 6. Print Referral Slip
  window.printReferralSlip = function (refId) {
    const f = getReferrals().find(x => x.id === refId);
    if (!f) return;

    const bodyHtml = `
      <div id="referralSlipPrintable" style="background:#fff;padding:24px;border:1px solid #e2e8f0;border-radius:8px;font-family:sans-serif;color:#0f172a;">
        <div style="display:flex;justify-content:space-between;align-items:center;border-bottom:2px solid #7C3AED;padding-bottom:14px;margin-bottom:16px;">
          <div>
            <h2 style="margin:0;font-size:18px;color:#6D28D9;font-weight:800;">RESTORE PHYSIOTHERAPY &amp; REHABILITATION HOSPITAL</h2>
            <div style="font-size:11.5px;color:#64748b;">Official External Diagnostic Partner Referral Order</div>
          </div>
          <div style="text-align:right;">
            <div style="font-size:14px;font-weight:800;color:#7C3AED;">${esc(f.referral_number)}</div>
            <div style="font-size:11.5px;color:#64748b;">Date: ${fmtDate(f.referral_date)}</div>
          </div>
        </div>

        <div style="display:grid;grid-template-columns:1fr 1fr;gap:12px;background:#f8fafc;border:1px solid #e2e8f0;border-radius:6px;padding:12px;margin-bottom:16px;font-size:12.5px;">
          <div><b>Patient:</b> ${esc(f.patient_name)} (${esc(f.patient_code)})</div>
          <div><b>Referred Partner Lab:</b> <span style="font-weight:700;color:#6D28D9;">${esc(f.external_lab_name)}</span></div>
          <div><b>Collection Mode:</b> ${esc(f.sample_collection_mode)}</div>
          <div><b>Priority:</b> ${esc(f.priority)}</div>
        </div>

        <div style="margin-bottom:16px;">
          <div style="font-weight:700;color:#334155;font-size:13px;margin-bottom:6px;">Tests Ordered for Investigation:</div>
          <ul style="margin:0;padding-left:20px;font-size:13px;color:#0f172a;">
            ${(f.tests_referred || []).map(t => `<li style="margin-bottom:4px;"><b>${esc(t.test_name)}</b> (${esc(t.category || 'Diagnostic Test')})</li>`).join('')}
          </ul>
        </div>

        ${f.referral_notes ? `
          <div style="background:#f5f3ff;border:1px solid #ddd6fe;border-radius:6px;padding:10px 14px;margin-bottom:20px;font-size:12.5px;color:#5b21b6;">
            <b>Clinical Referral Notes:</b> ${esc(f.referral_notes)}
          </div>
        ` : ''}

        <div style="display:flex;justify-content:space-between;align-items:flex-end;margin-top:40px;font-size:12px;">
          <div style="color:#64748b;">
            <div>Please send test reports via secure portal or physical courier.</div>
            <div>Billing Reference: External Partner HMS Ledger</div>
          </div>
          <div style="text-align:center;">
            <div style="height:36px;border-bottom:1px solid #334155;width:180px;margin-bottom:4px;"></div>
            <div style="font-weight:700;">${esc(f.referred_by_name || 'Authorized Referring Doctor')}</div>
            <div style="color:#64748b;">Referring Clinician Signature</div>
          </div>
        </div>
      </div>
    `;

    const footerHtml = `
      <button type="button" class="light" onclick="document.getElementById('dialog').close()" style="padding:8px 16px;border-radius:6px;">Close</button>
      <button type="button" class="primary" onclick="window.printElement('referralSlipPrintable')" style="padding:8px 20px;border-radius:6px;background:#7C3AED;color:#fff;font-weight:600;border:none;cursor:pointer;">
        🖨️ Print Referral Slip
      </button>
    `;

    showModal(`Referral Slip: ${f.referral_number}`, bodyHtml, footerHtml);
  };

  // 7. Manage Partner Labs Modal
  window.openManagePartnerLabsModal = function () {
    const centres = getCentres();

    const bodyHtml = `
      <div style="display:flex;flex-direction:column;gap:18px;">
        <div style="display:flex;justify-content:space-between;align-items:center;">
          <div>
            <h4 style="margin:0;font-size:15px;color:#0f172a;">External Partner Diagnostic Centres</h4>
            <span style="font-size:12px;color:#64748b;">Accredited external diagnostic networks for patient referral</span>
          </div>
          <button type="button" class="primary small" onclick="window.openAddPartnerLabForm()" style="background:#168F88;padding:6px 14px;border-radius:6px;">+ Add Partner Lab</button>
        </div>

        <div style="display:flex;flex-direction:column;gap:10px;">
          ${centres.map(c => `
            <div style="border:1px solid #e2e8f0;border-radius:8px;padding:12px 14px;background:#fff;display:flex;justify-content:space-between;align-items:center;">
              <div>
                <div style="display:flex;align-items:center;gap:8px;">
                  <strong style="color:#0f172a;font-size:14px;">${esc(c.name)}</strong>
                  <span style="font-size:11px;background:#f1f5f9;color:#475569;padding:1px 6px;border-radius:4px;">${esc(c.centre_code)}</span>
                </div>
                <div style="font-size:12px;color:#64748b;margin:3px 0;">📍 ${esc(c.address || 'Address not listed')}</div>
                <div style="font-size:11.5px;color:#64748b;">📞 ${esc(c.contact_number || '—')} · ✉️ ${esc(c.email || '—')} ${c.contact_person ? '· Contact: ' + esc(c.contact_person) : ''}</div>
              </div>
              <div style="display:flex;gap:6px;align-items:center;">
                <span style="background:${c.active ? '#ecfdf5' : '#f1f5f9'};color:${c.active ? '#065f46' : '#64748b'};font-size:11px;font-weight:600;padding:2px 8px;border-radius:10px;">
                  ${c.active ? 'Active' : 'Inactive'}
                </span>
                <button type="button" class="light small" onclick="window.openEditPartnerLabForm('${esc(c.id)}')" style="font-size:11px;padding:3px 8px;border-radius:4px;">Edit</button>
              </div>
            </div>
          `).join('')}
        </div>
      </div>
    `;

    showModal('Partner Diagnostic Centres Directory', bodyHtml, `<button type="button" class="light" onclick="document.getElementById('dialog').close()" style="padding:8px 16px;border-radius:6px;">Close</button>`);
  };

  window.openAddPartnerLabForm = function () {
    const bodyHtml = `
      <form id="addPartnerLabForm" style="display:flex;flex-direction:column;gap:14px;">
        <div>
          <label style="display:block;font-size:13px;font-weight:600;color:#334155;margin-bottom:4px;">Centre Name <span style="color:#ef4444;">*</span></label>
          <input type="text" id="labNameInput" required placeholder="e.g. Apollo Diagnostics" style="width:100%;padding:9px 12px;font-size:13px;border:1px solid #cbd5e1;border-radius:8px;">
        </div>
        <div style="display:grid;grid-template-columns:1fr 1fr;gap:12px;">
          <div>
            <label style="display:block;font-size:13px;font-weight:600;color:#334155;margin-bottom:4px;">Centre Code</label>
            <input type="text" id="labCodeInput" placeholder="e.g. LAB-APOLLO" style="width:100%;padding:9px 12px;font-size:13px;border:1px solid #cbd5e1;border-radius:8px;">
          </div>
          <div>
            <label style="display:block;font-size:13px;font-weight:600;color:#334155;margin-bottom:4px;">Contact Phone</label>
            <input type="text" id="labPhoneInput" placeholder="e.g. 040-44442424" style="width:100%;padding:9px 12px;font-size:13px;border:1px solid #cbd5e1;border-radius:8px;">
          </div>
        </div>
        <div style="display:grid;grid-template-columns:1fr 1fr;gap:12px;">
          <div>
            <label style="display:block;font-size:13px;font-weight:600;color:#334155;margin-bottom:4px;">Email</label>
            <input type="email" id="labEmailInput" placeholder="e.g. lab@apollodiagnostics.in" style="width:100%;padding:9px 12px;font-size:13px;border:1px solid #cbd5e1;border-radius:8px;">
          </div>
          <div>
            <label style="display:block;font-size:13px;font-weight:600;color:#334155;margin-bottom:4px;">Contact Person</label>
            <input type="text" id="labPersonInput" placeholder="e.g. Dr. Ramesh Rao" style="width:100%;padding:9px 12px;font-size:13px;border:1px solid #cbd5e1;border-radius:8px;">
          </div>
        </div>
        <div>
          <label style="display:block;font-size:13px;font-weight:600;color:#334155;margin-bottom:4px;">Address</label>
          <input type="text" id="labAddressInput" placeholder="Street, area, city, pincode" style="width:100%;padding:9px 12px;font-size:13px;border:1px solid #cbd5e1;border-radius:8px;">
        </div>
      </form>
    `;

    const footerHtml = `
      <button type="button" class="light" onclick="window.openManagePartnerLabsModal()" style="padding:8px 16px;border-radius:6px;">Back</button>
      <button type="button" class="primary" onclick="window.submitAddPartnerLab()" style="padding:8px 20px;border-radius:6px;background:#168F88;color:#fff;font-weight:600;border:none;cursor:pointer;">Save Partner Lab</button>
    `;

    showModal('Add New Partner Diagnostic Centre', bodyHtml, footerHtml);
  };

  window.submitAddPartnerLab = async function () {
    const name = document.getElementById('labNameInput')?.value;
    if (!name) {
      if (typeof toast === 'function') toast('Please enter centre name.', 'error');
      return;
    }
    const code = document.getElementById('labCodeInput')?.value || '';
    const phone = document.getElementById('labPhoneInput')?.value || '';
    const email = document.getElementById('labEmailInput')?.value || '';
    const person = document.getElementById('labPersonInput')?.value || '';
    const address = document.getElementById('labAddressInput')?.value || '';

    try {
      if (typeof transact === 'function') {
        await transact('diagnosticCentreCreate', {
          name: name,
          centre_code: code,
          contact_number: phone,
          email: email,
          contact_person: person,
          address: address,
          active: true
        });
      }
      closeModal();
      if (typeof toast === 'function') toast('Partner diagnostic centre added!');
      window.openManagePartnerLabsModal();
    } catch (err) {
      if (typeof toast === 'function') toast('Failed to add centre: ' + err.message, 'error');
    }
  };

  window.openEditPartnerLabForm = function (labId) {
    const c = getCentres().find(x => x.id === labId);
    if (!c) return;

    const bodyHtml = `
      <form id="editPartnerLabForm" style="display:flex;flex-direction:column;gap:14px;">
        <div>
          <label style="display:block;font-size:13px;font-weight:600;color:#334155;margin-bottom:4px;">Centre Name <span style="color:#ef4444;">*</span></label>
          <input type="text" id="labEditName" value="${esc(c.name)}" required style="width:100%;padding:9px 12px;font-size:13px;border:1px solid #cbd5e1;border-radius:8px;">
        </div>
        <div style="display:grid;grid-template-columns:1fr 1fr;gap:12px;">
          <div>
            <label style="display:block;font-size:13px;font-weight:600;color:#334155;margin-bottom:4px;">Centre Code</label>
            <input type="text" id="labEditCode" value="${esc(c.centre_code)}" style="width:100%;padding:9px 12px;font-size:13px;border:1px solid #cbd5e1;border-radius:8px;">
          </div>
          <div>
            <label style="display:block;font-size:13px;font-weight:600;color:#334155;margin-bottom:4px;">Contact Phone</label>
            <input type="text" id="labEditPhone" value="${esc(c.contact_number)}" style="width:100%;padding:9px 12px;font-size:13px;border:1px solid #cbd5e1;border-radius:8px;">
          </div>
        </div>
        <div style="display:grid;grid-template-columns:1fr 1fr;gap:12px;">
          <div>
            <label style="display:block;font-size:13px;font-weight:600;color:#334155;margin-bottom:4px;">Email</label>
            <input type="email" id="labEditEmail" value="${esc(c.email)}" style="width:100%;padding:9px 12px;font-size:13px;border:1px solid #cbd5e1;border-radius:8px;">
          </div>
          <div>
            <label style="display:block;font-size:13px;font-weight:600;color:#334155;margin-bottom:4px;">Contact Person</label>
            <input type="text" id="labEditPerson" value="${esc(c.contact_person)}" style="width:100%;padding:9px 12px;font-size:13px;border:1px solid #cbd5e1;border-radius:8px;">
          </div>
        </div>
        <div>
          <label style="display:block;font-size:13px;font-weight:600;color:#334155;margin-bottom:4px;">Address</label>
          <input type="text" id="labEditAddress" value="${esc(c.address)}" style="width:100%;padding:9px 12px;font-size:13px;border:1px solid #cbd5e1;border-radius:8px;">
        </div>
        <div>
          <label style="display:inline-flex;align-items:center;gap:6px;font-size:13px;color:#334155;cursor:pointer;">
            <input type="checkbox" id="labEditActive" ${c.active ? 'checked' : ''}>
            <span>Active Partner Centre</span>
          </label>
        </div>
      </form>
    `;

    const footerHtml = `
      <button type="button" class="light" onclick="window.openManagePartnerLabsModal()" style="padding:8px 16px;border-radius:6px;">Back</button>
      <button type="button" class="primary" onclick="window.submitEditPartnerLab('${esc(c.id)}')" style="padding:8px 20px;border-radius:6px;background:#168F88;color:#fff;font-weight:600;border:none;cursor:pointer;">Update Centre</button>
    `;

    showModal(`Edit Partner Lab: ${c.name}`, bodyHtml, footerHtml);
  };

  window.submitEditPartnerLab = async function (centreId) {
    const name = document.getElementById('labEditName')?.value;
    if (!name) return;

    try {
      if (typeof transact === 'function') {
        await transact('diagnosticCentreUpdate', {
          centre_id: centreId,
          name: name,
          centre_code: document.getElementById('labEditCode')?.value || '',
          contact_number: document.getElementById('labEditPhone')?.value || '',
          email: document.getElementById('labEditEmail')?.value || '',
          contact_person: document.getElementById('labEditPerson')?.value || '',
          address: document.getElementById('labEditAddress')?.value || '',
          active: document.getElementById('labEditActive')?.checked || false
        });
      }
      closeModal();
      if (typeof toast === 'function') toast('Partner centre updated!');
      window.openManagePartnerLabsModal();
    } catch (err) {
      if (typeof toast === 'function') toast('Failed to update: ' + err.message, 'error');
    }
  };

  // Generic Print Helper
  window.printElement = function (elemId) {
    const el = document.getElementById(elemId);
    if (!el) return;
    const printDiv = document.getElementById('print');
    if (printDiv) {
      printDiv.innerHTML = el.outerHTML;
      window.print();
    } else {
      window.print();
    }
  };

  window.printReportDirectly = function (rptId) {
    const r = getReports().find(x => x.id === rptId);
    if (!r) return;
    const printDiv = document.getElementById('print');
    if (printDiv) {
      printDiv.innerHTML = renderActiveReportView(r);
      window.print();
    } else {
      window.print();
    }
  };

  // ===========================================================================
  // PATIENT PROFILE INTEGRATION: DIAGNOSTICS TAB
  // ===========================================================================
  window.renderProfileDiagnosticsTab = function (p) {
    if (!p) return '';
    const reqs = getRequests().filter(r => r.patient_id === p.id);
    const rpts = getReports().filter(r => r.patient_id === p.id);

    return `
      <div class="patient-profile-diagnostics-tab">
        <div style="display:flex;justify-content:space-between;align-items:center;margin-bottom:16px;">
          <div>
            <h3 style="margin:0;font-size:16px;color:#0f172a;">Diagnostic History &amp; Lab Investigations</h3>
            <span style="font-size:12px;color:#64748b;">Complete record of prescribed investigations, referrals and laboratory reports</span>
          </div>
          <button type="button" class="primary small" data-action="open-new-diagnostic-request" data-value="${esc(p.id)}" style="background:#168F88;padding:7px 16px;border-radius:6px;font-weight:600;">
            + Request Diagnostic Test
          </button>
        </div>

        <!-- 2 Sub-Sections: 1. Completed Reports, 2. Pending Requests -->
        <div style="display:grid;grid-template-columns:1fr;gap:20px;">
          <!-- Reports Card -->
          <div class="card" style="padding:18px;border-radius:10px;background:#fff;border:1px solid #e2e8f0;">
            <h4 style="margin:0 0 12px;font-size:14px;color:#0f172a;display:flex;align-items:center;gap:6px;">
              <span>📑</span> Diagnostic Reports (${rpts.length})
            </h4>
            <div class="table-scroll" style="border:1px solid #e2e8f0;border-radius:6px;">
              <table style="width:100%;font-size:12.5px;border-collapse:collapse;">
                <thead>
                  <tr style="background:#f8fafc;border-bottom:1px solid #e2e8f0;">
                    <th style="padding:8px 12px;text-align:left;">Report #</th>
                    <th style="padding:8px 12px;text-align:left;">Date</th>
                    <th style="padding:8px 12px;text-align:left;">Test Name</th>
                    <th style="padding:8px 12px;text-align:left;">Category</th>
                    <th style="padding:8px 12px;text-align:left;">External Lab</th>
                    <th style="padding:8px 12px;text-align:left;">Impression</th>
                    <th style="padding:8px 12px;text-align:right;">Action</th>
                  </tr>
                </thead>
                <tbody>
                  ${rpts.length > 0 ? rpts.map(r => `
                    <tr style="border-bottom:1px solid #f1f5f9;">
                      <td style="padding:8px 12px;font-weight:700;color:#168F88;">${esc(r.report_number)}</td>
                      <td style="padding:8px 12px;color:#64748b;">${fmtDate(r.report_date)}</td>
                      <td style="padding:8px 12px;font-weight:600;">${esc(r.test_name)}</td>
                      <td style="padding:8px 12px;color:#64748b;">${esc(r.category)}</td>
                      <td style="padding:8px 12px;">${esc(r.external_lab_name || 'Partner Lab')}</td>
                      <td style="padding:8px 12px;">
                        ${r.is_abnormal ? `<span style="color:#dc2626;font-weight:700;">⚠️ ${esc(r.impression || 'Abnormal')}</span>` : `<span style="color:#16a34a;">${esc(r.impression || 'Normal')}</span>`}
                      </td>
                      <td style="padding:8px 12px;text-align:right;">
                        <button type="button" class="light small" onclick="window.printReportDirectly('${esc(r.id)}')" style="font-size:11px;padding:3px 8px;border-radius:4px;">Print</button>
                      </td>
                    </tr>
                  `).join('') : `
                    <tr><td colspan="7" style="padding:24px;text-align:center;color:#64748b;">No diagnostic reports recorded for this patient.</td></tr>
                  `}
                </tbody>
              </table>
            </div>
          </div>

          <!-- Pending Requests Card -->
          <div class="card" style="padding:18px;border-radius:10px;background:#fff;border:1px solid #e2e8f0;">
            <h4 style="margin:0 0 12px;font-size:14px;color:#0f172a;display:flex;align-items:center;gap:6px;">
              <span>⏳</span> Pending Requisitions (${reqs.length})
            </h4>
            <div class="table-scroll" style="border:1px solid #e2e8f0;border-radius:6px;">
              <table style="width:100%;font-size:12.5px;border-collapse:collapse;">
                <thead>
                  <tr style="background:#f8fafc;border-bottom:1px solid #e2e8f0;">
                    <th style="padding:8px 12px;text-align:left;">Request #</th>
                    <th style="padding:8px 12px;text-align:left;">Date</th>
                    <th style="padding:8px 12px;text-align:left;">Tests Prescribed</th>
                    <th style="padding:8px 12px;text-align:left;">Priority</th>
                    <th style="padding:8px 12px;text-align:left;">Status</th>
                    <th style="padding:8px 12px;text-align:right;">Action</th>
                  </tr>
                </thead>
                <tbody>
                  ${reqs.length > 0 ? reqs.map(r => `
                    <tr style="border-bottom:1px solid #f1f5f9;">
                      <td style="padding:8px 12px;font-weight:700;color:#168F88;">${esc(r.request_number)}</td>
                      <td style="padding:8px 12px;color:#64748b;">${fmtDate(r.request_date)}</td>
                      <td style="padding:8px 12px;">${(r.items || []).map(i => esc(i.test_name)).join(', ')}</td>
                      <td style="padding:8px 12px;">${getPriorityBadge(r.priority)}</td>
                      <td style="padding:8px 12px;">${getStatusBadge(r.status)}</td>
                      <td style="padding:8px 12px;text-align:right;">
                        <button type="button" class="light small" onclick="window.printRequisitionSlip('${esc(r.id)}')" style="font-size:11px;padding:3px 8px;border-radius:4px;">Print Slip</button>
                      </td>
                    </tr>
                  `).join('') : `
                    <tr><td colspan="6" style="padding:24px;text-align:center;color:#64748b;">No active requisitions.</td></tr>
                  `}
                </tbody>
              </table>
            </div>
          </div>
        </div>
      </div>
    `;
  };

  // ===========================================================================
  // GLOBAL ACTION DELEGATE
  // ===========================================================================
  document.addEventListener('click', function (e) {
    const btn = e.target.closest('[data-action]');
    if (!btn) return;
    const a = btn.dataset.action;
    const v = btn.dataset.value || btn.dataset.id;

    if (a === 'lab-open-card-form') {
      const cardKey = btn.dataset.cardKey || v;
      openLabDashboardCardForm(cardKey);
    } else if (a === 'lab-card-set-tab') {
      labCardTab = v;
      if (labFormActiveKey && document.getElementById('dialog')?.open) {
        renderLabDashboardCardForm();
      } else {
        if (typeof window.render === 'function') window.render();
      }
    } else if (a === 'lab-pin-subcard') {
      labActiveCard = v;
      const dlg = document.getElementById('dialog');
      if (dlg && dlg.open) dlg.close();
      if (typeof window.render === 'function') window.render();
      setTimeout(() => {
        const el = document.getElementById('lab-active-subcard');
        if (el) el.scrollIntoView({ behavior: 'smooth', block: 'nearest' });
      }, 40);
    } else if (a === 'lab-close-subcard') {
      labActiveCard = null;
      if (typeof window.render === 'function') window.render();
    } else if (a === 'open-new-diagnostic-request') {
      window.openNewDiagnosticRequestModal(v || null);
    } else if (a === 'open-create-lab-referral') {
      const reqId = btn.dataset.requestId || v;
      window.openCreateLabReferralModal(reqId);
    } else if (a === 'open-upload-lab-report') {
      window.openUploadLabReportModal({
        requestId: btn.dataset.requestId || null,
        referralId: btn.dataset.referralId || null,
        patientId: btn.dataset.patientId || null
      });
    } else if (a === 'open-review-lab-report') {
      window.openReviewLabReportModal(v);
    } else if (a === 'print-requisition-slip') {
      window.printRequisitionSlip(v);
    } else if (a === 'print-referral-slip') {
      window.printReferralSlip(v);
    } else if (a === 'open-manage-partner-labs') {
      window.openManagePartnerLabsModal();
    } else if (a === 'preview-single-report') {
      selectedArchiveReportId = v;
      window.hospaiSetPage('Lab Reports');
    } else if (a === 'cancel-diagnostic-request') {
      if (confirm('Are you sure you want to cancel this test request?')) {
        if (typeof transact === 'function') {
          transact('diagnosticRequestCancel', { request_id: v, reason: 'Cancelled by user' })
            .then(() => {
              if (typeof toast === 'function') toast('Test request cancelled.');
              window.hospaiSetPage('Test Requests');
            })
            .catch(err => {
              if (typeof toast === 'function') toast('Error: ' + err.message, 'error');
            });
        }
      }
    } else if (a === 'cancel-lab-referral') {
      if (confirm('Cancel this external referral order?')) {
        if (typeof transact === 'function') {
          transact('diagnosticReferralCancel', { referral_id: v, reason: 'Cancelled' })
            .then(() => {
              if (typeof toast === 'function') toast('Referral cancelled.');
              window.hospaiSetPage('External Lab Referrals');
            })
            .catch(err => {
              if (typeof toast === 'function') toast('Error: ' + err.message, 'error');
            });
        }
      }
    }
  });

})();

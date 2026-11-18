'use strict';

// =============================================================================
// In-House Pharmacy Module UI (Integrated inside HospAI Theme & Permissions)
// Submodules: 1. Pharmacy Dashboard (Summary Cards, KPI, Recent Sales, Quick Actions)
//             2. Medicine Inventory (Stock, Expiry/Low-Stock Highlights, Safe Delete, CRUD)
//             3. Prescription Management (Clinical Fetch, Pending/Dispensed/Cancelled, Dispense & Bill)
//             4. Medicine Sales & Billing (POS, Patient/Walk-in, Due Balances, Receipt Print)
//             5. Suppliers & Purchases (Suppliers Directory, Inward Stock Entry, Purchase Voucher)
//             6. Pharmacy Reports (Daily Sales, Stock, Low Stock, Expiry, Purchases, CSV Export)
// =============================================================================

(function () {
  // Local UI State
  let medSearch = '';
  let medCategoryFilter = 'All';
  let medStockFilter = 'All'; // 'All', 'In Stock', 'Low Stock', 'Out of Stock', 'Expiring Soon', 'Expired'
  let medPage = 1;
  const medPageSize = 12;

  let rxSearch = '';
  let rxStatusFilter = 'Pending'; // 'Pending', 'Partially Dispensed', 'Dispensed', 'Cancelled', 'All'

  // POS State
  let posTab = 'newSale'; // 'newSale', 'history', 'pending'
  let posCustomerType = 'Patient'; // 'Patient' or 'Walk-in'
  let posPatientId = '';
  let posCustomerName = '';
  let posCustomerPhone = '';
  let posPrescriptionId = null;
  let posCart = []; // [{ medicine_id, name, batch_number, available_qty, unit_price_paise, quantity }]
  let posDiscountInr = 0;
  let posAmountReceivedInr = null; // null means auto-match net total
  let posPaymentMethod = 'Cash'; // 'Cash', 'UPI', 'Card'
  let posNotes = '';
  let posMedSearch = '';
  let posHistorySearch = '';

  // Purchases & Supplier State
  let supplierTab = 'purchases'; // 'purchases', 'suppliers'
  let purchaseSearch = '';
  let supplierSearch = '';

  // Reports State
  let reportTab = 'dailySales'; // 'dailySales', 'stock', 'lowStock', 'expiry', 'purchases'
  let reportSearch = '';
  const now = new Date();
  let reportStartDate = new Date(Date.now() - 6 * 86400000).toLocaleDateString('en-CA', { timeZone: 'Asia/Kolkata' });
  let reportEndDate = now.toLocaleDateString('en-CA', { timeZone: 'Asia/Kolkata' });

  // --- Shared State Accessors ---
  const st = () => (window.hospaiGetState ? window.hospaiGetState().s : null);
  const curUser = () => (window.hospaiGetState ? window.hospaiGetState().user : null);
  const medicines = () => st()?.pharmacyMedicines || [];
  const suppliers = () => st()?.pharmacySuppliers || [];
  const purchases = () => st()?.pharmacyPurchases || [];
  const prescriptions = () => st()?.pharmacyPrescriptions || [];
  const sales = () => st()?.pharmacySales || [];
  const patients = () => st()?.patients || [];

  // --- Utility Helpers ---
  const todayStr = () => new Date().toLocaleDateString('en-CA', { timeZone: 'Asia/Kolkata' });

  const esc = (s) => (s == null ? '' : String(s).replace(/[&<>"']/g, c => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c])));
  
  const toPaise = (inr) => Math.round(Number(inr || 0) * 100);
  const fromPaise = (paise) => (Number(paise || 0) / 100).toFixed(2);
  const money = (paise) => '₹' + (Number(paise || 0) / 100).toLocaleString('en-IN', { minimumFractionDigits: 2, maximumFractionDigits: 2 });

  const isExpired = (expDate) => {
    if (!expDate) return false;
    return expDate < todayStr();
  };

  const isExpiringSoon = (expDate, days = 30) => {
    if (!expDate) return false;
    const today = todayStr();
    if (expDate < today) return false;
    const targetDate = new Date();
    targetDate.setDate(targetDate.getDate() + days);
    const limitStr = targetDate.toLocaleDateString('en-CA', { timeZone: 'Asia/Kolkata' });
    return expDate <= limitStr;
  };

  const isLowStock = (m) => {
    return Number(m.quantity || 0) <= Number(m.low_stock_threshold || 10);
  };

  const exportToCsv = (filename, headers, rows) => {
    const csvContent = [
      headers.map(h => `"${String(h).replace(/"/g, '""')}"`).join(','),
      ...rows.map(row => row.map(cell => `"${String(cell ?? '').replace(/"/g, '""')}"`).join(','))
    ].join('\r\n');
    const blob = new Blob([csvContent], { type: 'text/csv;charset=utf-8;' });
    const url = URL.createObjectURL(blob);
    const a = document.createElement('a');
    a.href = url;
    a.download = filename;
    document.body.appendChild(a);
    a.click();
    document.body.removeChild(a);
    URL.revokeObjectURL(url);
    if (window.toast) window.toast(`Exported ${filename}`);
  };




  // ===========================================================================
  // PHARMACY DASHBOARD VIEW FORMS (VIEW MODE - NO REDIRECT)
  // Matches HospAI Clinic Dashboard View Form modal specification
  // ===========================================================================
  let pharmacyDashModalCardKey = null;
  let pharmacyDashModalFilter = 'All';

  function getDaysUntil(dateStr) {
    if (!dateStr) return 0;
    const today = new Date();
    today.setHours(0, 0, 0, 0);
    const target = new Date(dateStr);
    target.setHours(0, 0, 0, 0);
    const diffTime = target - today;
    return Math.ceil(diffTime / (1000 * 60 * 60 * 24));
  }

  function openPharmacyDashboardCardForm(cardKey, initialFilter = 'All') {
    pharmacyDashModalCardKey = cardKey;
    pharmacyDashModalFilter = initialFilter;
    renderPharmacyDashboardCardForm();
  }

  function renderPharmacyDashboardCardForm() {
    const dlg = document.getElementById('dialog');
    if (!dlg) return;

    const medList = medicines().filter(m => m.active !== false);
    const saleList = sales();
    const today = todayStr();

    const totalMedicines = medList.length;
    const totalStockUnits = medList.reduce((acc, m) => acc + Number(m.quantity || 0), 0);
    const totalStockValue = medList.reduce((acc, m) => acc + (Number(m.quantity || 0) * Number(m.selling_price || m.purchase_price || 0)), 0);

    const todaySales = saleList.filter(s => (s.sale_date || (s.created_at || '').slice(0, 10)) === today);
    const todaySalesAmount = todaySales.reduce((acc, s) => acc + Number(s.total_amount || 0), 0);
    const todaySalesCount = todaySales.length;

    const lowStockMeds = medList.filter(m => isLowStock(m) && !isExpired(m.expiry_date));
    const expiringMeds = medList.filter(m => isExpiringSoon(m.expiry_date, 30));

    let formTitle = "Pharmacy Details Form";
    let badgeLabel = "View Only";

    if (pharmacyDashModalCardKey === 'total_medicines') {
      formTitle = "Total Medicines & Inventory Directory Form";
      badgeLabel = `${totalMedicines} Formulations`;
    } else if (pharmacyDashModalCardKey === 'today_sales') {
      formTitle = "Today's Sales & Billing Register Form";
      badgeLabel = `${todaySalesCount} Bills (${money(todaySalesAmount)})`;
    } else if (pharmacyDashModalCardKey === 'low_stock') {
      formTitle = "Low Stock Medicines & Reorder Alert Form";
      badgeLabel = `${lowStockMeds.length} Items Below Reorder`;
    } else if (pharmacyDashModalCardKey === 'expiring') {
      formTitle = "Expiring Medicines (Next 30 Days) Inspection Form";
      badgeLabel = `${expiringMeds.length} Expiring Batches`;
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
        <button type="button" class="icon" data-action="dismiss" title="Close form" style="font-size:18px;cursor:pointer;width:28px;height:28px;border:none;background:transparent;">×</button>
      </div>

      <!-- View-Only Info Bar -->
      <div style="background:#F0FDF4;border:1px solid #BBF7D0;border-radius:7px;padding:7px 12px;margin-bottom:12px;display:flex;align-items:center;justify-content:space-between;flex-wrap:wrap;gap:6px;">
        <div style="font-size:12px;color:#166534;display:flex;align-items:center;gap:6px;">
          <span style="font-size:13px;">📋</span>
          <span>Displaying live clinical records in view form • Sidebar navigation remains on <strong>Dashboard</strong></span>
        </div>
      </div>

      <!-- Form Content -->
      <div class="dash-card-form-body" style="max-height:48vh;overflow-y:auto;padding-right:4px;">
        ${renderPharmacyModalDetail(pharmacyDashModalCardKey, {
          medList, saleList, today, totalMedicines, totalStockUnits, totalStockValue,
          todaySales, todaySalesAmount, todaySalesCount, lowStockMeds, expiringMeds
        })}
      </div>

      <!-- Modal Footer -->
      <div class="modal-foot" style="margin-top:12px;padding-top:10px;border-top:1px solid var(--border);display:flex;justify-content:space-between;align-items:center;flex-wrap:wrap;gap:8px;">
        <span style="font-size:11.5px;color:var(--text-secondary);">
          Form View Mode · Read-only access · No page redirection
        </span>
        <div style="display:flex;gap:8px;">
          <button type="button" class="btn-primary" data-action="dismiss" style="padding:6px 18px;font-size:12.5px;font-weight:600;border-radius:6px;background:var(--primary,#007664);color:#fff;border:none;cursor:pointer;">
            Close Form
          </button>
        </div>
      </div>
    `;

    try {
      if (!dlg.open) dlg.showModal();
    } catch (_) {}
  }

  function renderPharmacyModalDetail(cardKey, data) {
    const {
      medList = [], saleList = [], today = '', totalMedicines = 0, totalStockUnits = 0, totalStockValue = 0,
      todaySales = [], todaySalesAmount = 0, todaySalesCount = 0, lowStockMeds = [], expiringMeds = []
    } = data;

    // -------------------------------------------------------------------------
    // 1. TOTAL MEDICINES DIRECTORY
    // -------------------------------------------------------------------------
    if (cardKey === 'total_medicines') {
      const categories = ['All', 'Tablet', 'Capsule', 'Syrup', 'Injection', 'Ointment', 'Other'];
      const activeCat = pharmacyDashModalFilter || 'All';
      
      let list = medList;
      if (activeCat !== 'All') {
        list = medList.filter(m => (m.category || 'Other').toLowerCase() === activeCat.toLowerCase());
      }

      const activeCategoriesCount = new Set(medList.map(m => m.category || 'Other')).size;

      return `
        <div class="dash-card-detail-panel">
          <!-- 5 Metric Summary Fields -->
          <div style="display:grid;grid-template-columns:repeat(5, minmax(0, 1fr));gap:10px;margin-bottom:14px;background:#F8FAF9;padding:12px 14px;border-radius:8px;border:1px solid var(--border);">
            <div>
              <div style="font-size:11px;color:var(--text-secondary);font-weight:600;text-transform:uppercase;">Formulary Scope</div>
              <div style="font-size:13px;font-weight:700;color:var(--text-primary);margin-top:2px;">All Active Formulations</div>
            </div>
            <div>
              <div style="font-size:11px;color:var(--text-secondary);font-weight:600;text-transform:uppercase;">Total Medicines</div>
              <div style="font-size:13px;font-weight:700;color:var(--text-primary);margin-top:2px;">${totalMedicines} items</div>
            </div>
            <div>
              <div style="font-size:11px;color:#059669;font-weight:600;text-transform:uppercase;">Total Stock Units</div>
              <div style="font-size:13px;font-weight:700;color:#059669;margin-top:2px;">${totalStockUnits.toLocaleString('en-IN')} units</div>
            </div>
            <div>
              <div style="font-size:11px;color:#0284c7;font-weight:600;text-transform:uppercase;">Categories</div>
              <div style="font-size:13px;font-weight:700;color:#0284c7;margin-top:2px;">${activeCategoriesCount} types</div>
            </div>
            <div>
              <div style="font-size:11px;color:#d97706;font-weight:600;text-transform:uppercase;">Stock Valuation</div>
              <div style="font-size:13px;font-weight:700;color:#d97706;margin-top:2px;">${money(totalStockValue)}</div>
            </div>
          </div>

          <!-- Category Filter Pills -->
          <div class="queue-tabs-bar" style="margin:10px 0 14px;display:flex;flex-wrap:wrap;gap:6px;">
            ${categories.map(cat => {
              const count = cat === 'All' ? medList.length : medList.filter(m => (m.category || 'Other').toLowerCase() === cat.toLowerCase()).length;
              if (count === 0 && cat !== 'All') return '';
              const isActive = activeCat.toLowerCase() === cat.toLowerCase();
              return `
                <button type="button" class="queue-tab-btn ${isActive ? 'active' : ''}" data-action="pharmacy-dash-modal-filter" data-filter="${esc(cat)}">
                  ${esc(cat)} <span class="queue-tab-count">${count}</span>
                </button>
              `;
            }).join('')}
          </div>

          <!-- Table -->
          <div style="overflow-x:auto;">
            <table class="queue-table" style="width:100%;">
              <thead>
                <tr>
                  <th>Medicine Name & Formulation</th>
                  <th>Category</th>
                  <th>Batch No.</th>
                  <th>Expiry Date</th>
                  <th>Available Stock</th>
                  <th>Selling Price</th>
                  <th>Status</th>
                </tr>
              </thead>
              <tbody>
                ${list.length > 0 ? list.map(m => {
                  const expired = isExpired(m.expiry_date);
                  const low = isLowStock(m) && !expired;
                  let stLabel = 'In Stock';
                  let stBg = '#ecfdf5';
                  let stColor = '#059669';
                  if (expired) {
                    stLabel = 'Expired';
                    stBg = '#fee2e2';
                    stColor = '#dc2626';
                  } else if (low) {
                    stLabel = 'Low Stock';
                    stBg = '#fef3c7';
                    stColor = '#d97706';
                  }
                  return `
                    <tr>
                      <td>
                        <strong style="color:var(--text-primary);display:block;font-size:13.5px;">${esc(m.name)}</strong>
                        <span style="font-size:11px;color:var(--text-secondary);">Alert threshold: &le; ${Number(m.low_stock_threshold || 10)} units</span>
                      </td>
                      <td>
                        <span class="badge" style="background:#f1f5f9;color:#475569;font-size:11px;padding:2px 7px;border-radius:4px;">
                          ${esc(m.category || 'Other')}
                        </span>
                      </td>
                      <td><code style="background:#f8fafc;padding:2px 6px;border-radius:4px;font-size:11.5px;color:#334155;">${esc(m.batch_number || '—')}</code></td>
                      <td style="font-size:12.5px;color:${expired ? '#dc2626' : 'var(--text-primary)'};">${esc(m.expiry_date || '—')}</td>
                      <td>
                        <strong style="font-size:13.5px;color:${expired ? '#dc2626' : (low ? '#d97706' : '#059669')};">
                          ${Number(m.quantity || 0).toLocaleString('en-IN')}
                        </strong>
                        <span style="font-size:11px;color:var(--text-secondary);"> units</span>
                      </td>
                      <td style="font-weight:700;color:var(--text-primary);">${money(m.selling_price)}</td>
                      <td>
                        <span class="badge" style="background:${stBg};color:${stColor};font-size:11px;font-weight:700;padding:3px 8px;border-radius:6px;">
                          ${esc(stLabel)}
                        </span>
                      </td>
                    </tr>
                  `;
                }).join('') : `
                  <tr>
                    <td colspan="7" style="text-align:center;padding:32px;color:var(--text-secondary);">
                      No medicines match the selected category filter.
                    </td>
                  </tr>
                `}
              </tbody>
            </table>
          </div>
        </div>
      `;
    }

    // -------------------------------------------------------------------------
    // 2. TODAY'S SALES & BILLING REGISTER
    // -------------------------------------------------------------------------
    if (cardKey === 'today_sales') {
      const activeFilter = pharmacyDashModalFilter || 'All';
      let list = todaySales;
      if (activeFilter === 'Paid') {
        list = todaySales.filter(s => s.payment_status === 'Paid');
      } else if (activeFilter === 'Partial / Due') {
        list = todaySales.filter(s => s.payment_status !== 'Paid');
      } else if (activeFilter === 'Hospital Patient') {
        list = todaySales.filter(s => !!s.patient_id);
      } else if (activeFilter === 'Walk-in') {
        list = todaySales.filter(s => !s.patient_id);
      }

      const paidCount = todaySales.filter(s => s.payment_status === 'Paid').length;
      const dueCount = todaySales.filter(s => s.payment_status !== 'Paid').length;
      const totalCollected = todaySales.reduce((acc, s) => acc + Number(s.paid_amount || s.total_amount || 0), 0);
      const totalBalanceDue = todaySales.reduce((acc, s) => acc + Number(s.balance_due || 0), 0);

      return `
        <div class="dash-card-detail-panel">
          <!-- 5 Metric Summary Fields -->
          <div style="display:grid;grid-template-columns:repeat(5, minmax(0, 1fr));gap:10px;margin-bottom:14px;background:#F8FAF9;padding:12px 14px;border-radius:8px;border:1px solid var(--border);">
            <div>
              <div style="font-size:11px;color:var(--text-secondary);font-weight:600;text-transform:uppercase;">Sales Register</div>
              <div style="font-size:13px;font-weight:700;color:var(--text-primary);margin-top:2px;">Today (${esc(today)})</div>
            </div>
            <div>
              <div style="font-size:11px;color:var(--text-secondary);font-weight:600;text-transform:uppercase;">Bills Issued</div>
              <div style="font-size:13px;font-weight:700;color:var(--text-primary);margin-top:2px;">${todaySalesCount} transactions</div>
            </div>
            <div>
              <div style="font-size:11px;color:#059669;font-weight:600;text-transform:uppercase;">Today's Revenue</div>
              <div style="font-size:13px;font-weight:700;color:#059669;margin-top:2px;">${money(todaySalesAmount)}</div>
            </div>
            <div>
              <div style="font-size:11px;color:#0284c7;font-weight:600;text-transform:uppercase;">Paid in Full</div>
              <div style="font-size:13px;font-weight:700;color:#0284c7;margin-top:2px;">${paidCount} bills</div>
            </div>
            <div>
              <div style="font-size:11px;color:#d97706;font-weight:600;text-transform:uppercase;">Balance Due</div>
              <div style="font-size:13px;font-weight:700;color:#d97706;margin-top:2px;">${money(totalBalanceDue)}</div>
            </div>
          </div>

          <!-- Filter Pills -->
          <div class="queue-tabs-bar" style="margin:10px 0 14px;display:flex;flex-wrap:wrap;gap:6px;">
            <button type="button" class="queue-tab-btn ${activeFilter === 'All' ? 'active' : ''}" data-action="pharmacy-dash-modal-filter" data-filter="All">
              All Bills <span class="queue-tab-count">${todaySales.length}</span>
            </button>
            <button type="button" class="queue-tab-btn ${activeFilter === 'Paid' ? 'active' : ''}" data-action="pharmacy-dash-modal-filter" data-filter="Paid">
              Paid <span class="queue-tab-count">${paidCount}</span>
            </button>
            <button type="button" class="queue-tab-btn ${activeFilter === 'Partial / Due' ? 'active' : ''}" data-action="pharmacy-dash-modal-filter" data-filter="Partial / Due">
              Partial / Due <span class="queue-tab-count">${dueCount}</span>
            </button>
            <button type="button" class="queue-tab-btn ${activeFilter === 'Hospital Patient' ? 'active' : ''}" data-action="pharmacy-dash-modal-filter" data-filter="Hospital Patient">
              Hospital Patients <span class="queue-tab-count">${todaySales.filter(s => !!s.patient_id).length}</span>
            </button>
            <button type="button" class="queue-tab-btn ${activeFilter === 'Walk-in' ? 'active' : ''}" data-action="pharmacy-dash-modal-filter" data-filter="Walk-in">
              Walk-in <span class="queue-tab-count">${todaySales.filter(s => !s.patient_id).length}</span>
            </button>
          </div>

          <!-- Table -->
          <div style="overflow-x:auto;">
            <table class="queue-table" style="width:100%;">
              <thead>
                <tr>
                  <th>Bill #</th>
                  <th>Time</th>
                  <th>Customer / Patient</th>
                  <th>Items Dispensed</th>
                  <th>Payment Mode</th>
                  <th>Total Amount</th>
                  <th>Status</th>
                  <th style="text-align:right;">Bill Action</th>
                </tr>
              </thead>
              <tbody>
                ${list.length > 0 ? list.map(s => {
                  const payStatus = s.payment_status || (Number(s.balance_due || 0) > 0 ? 'Partially Paid' : 'Paid');
                  const statusColor = payStatus === 'Paid' ? '#059669' : (payStatus === 'Due' ? '#dc2626' : '#d97706');
                  const statusBg = payStatus === 'Paid' ? '#ecfdf5' : (payStatus === 'Due' ? '#fee2e2' : '#fef3c7');
                  const itemsPreview = (s.items || []).map(i => `${i.name || 'Item'} (${i.quantity})`).slice(0, 2).join(', ');
                  const moreCount = (s.items || []).length > 2 ? ` +${(s.items || []).length - 2} more` : '';
                  return `
                    <tr>
                      <td><strong style="color:var(--text-primary);font-size:13px;">${esc(s.bill_number)}</strong></td>
                      <td style="font-size:12px;color:var(--text-secondary);">${esc((s.created_at || '').slice(11, 16) || 'Today')}</td>
                      <td>
                        <strong style="color:var(--text-primary);display:block;font-size:13px;">${esc(s.customer_name || 'Walk-in Customer')}</strong>
                        <span style="font-size:11px;color:${s.patient_id ? '#059669' : '#64748b'};background:${s.patient_id ? '#ecfdf5' : '#f1f5f9'};padding:1px 6px;border-radius:4px;">
                          ${s.patient_id ? 'Hospital Patient' : 'Walk-in'}
                        </span>
                      </td>
                      <td style="font-size:12.5px;color:var(--text-primary);">
                        <span>${esc(itemsPreview || '—')}</span><span style="color:var(--text-secondary);font-size:11px;">${esc(moreCount)}</span>
                      </td>
                      <td>
                        <span class="badge" style="background:#f1f5f9;color:#334155;font-weight:600;font-size:11px;padding:2px 7px;border-radius:4px;">
                          ${esc(s.payment_mode || 'Cash')}
                        </span>
                      </td>
                      <td><strong style="color:var(--text-primary);font-size:13.5px;">${money(s.total_amount)}</strong></td>
                      <td>
                        <span class="badge" style="background:${statusBg};color:${statusColor};font-size:11px;font-weight:700;padding:3px 8px;border-radius:6px;">
                          ${esc(payStatus)}
                        </span>
                      </td>
                      <td style="text-align:right;">
                        <button type="button" class="btn btn-outline" data-action="print-pharmacy-bill" data-sale-id="${esc(s.id)}" 
                                style="font-size:11px;padding:3px 8px;border-radius:6px;cursor:pointer;">
                          Print Bill
                        </button>
                      </td>
                    </tr>
                  `;
                }).join('') : `
                  <tr>
                    <td colspan="8" style="text-align:center;padding:32px;color:var(--text-secondary);">
                      No sales recorded for this view filter today.
                    </td>
                  </tr>
                `}
              </tbody>
            </table>
          </div>
        </div>
      `;
    }

    // -------------------------------------------------------------------------
    // 3. LOW STOCK MEDICINES & REORDER ALERT
    // -------------------------------------------------------------------------
    if (cardKey === 'low_stock') {
      const activeFilter = pharmacyDashModalFilter || 'All';
      let list = lowStockMeds;
      const outOfStockList = lowStockMeds.filter(m => Number(m.quantity || 0) <= 0);
      const criticalList = lowStockMeds.filter(m => Number(m.quantity || 0) > 0 && Number(m.quantity || 0) <= 5);
      const nearReorderList = lowStockMeds.filter(m => Number(m.quantity || 0) > 5);

      if (activeFilter === 'Out of Stock') {
        list = outOfStockList;
      } else if (activeFilter === 'Critical (1-5 units)') {
        list = criticalList;
      } else if (activeFilter === 'Near Reorder (>5 units)') {
        list = nearReorderList;
      }

      const totalDeficit = lowStockMeds.reduce((acc, m) => acc + Math.max(0, Number(m.low_stock_threshold || 10) - Number(m.quantity || 0)), 0);
      const estProcurement = lowStockMeds.reduce((acc, m) => acc + (Math.max(0, Number(m.low_stock_threshold || 10) - Number(m.quantity || 0)) * Number(m.purchase_price || 0)), 0);

      return `
        <div class="dash-card-detail-panel">
          <!-- 5 Metric Summary Fields -->
          <div style="display:grid;grid-template-columns:repeat(5, minmax(0, 1fr));gap:10px;margin-bottom:14px;background:#F8FAF9;padding:12px 14px;border-radius:8px;border:1px solid var(--border);">
            <div>
              <div style="font-size:11px;color:var(--text-secondary);font-weight:600;text-transform:uppercase;">Alert Criteria</div>
              <div style="font-size:13px;font-weight:700;color:var(--text-primary);margin-top:2px;">Stock &le; Reorder Level</div>
            </div>
            <div>
              <div style="font-size:11px;color:#d97706;font-weight:600;text-transform:uppercase;">Low Stock Items</div>
              <div style="font-size:13px;font-weight:700;color:#d97706;margin-top:2px;">${lowStockMeds.length} medicines</div>
            </div>
            <div>
              <div style="font-size:11px;color:#dc2626;font-weight:600;text-transform:uppercase;">Out of Stock</div>
              <div style="font-size:13px;font-weight:700;color:#dc2626;margin-top:2px;">${outOfStockList.length} items</div>
            </div>
            <div>
              <div style="font-size:11px;color:var(--text-primary);font-weight:600;text-transform:uppercase;">Units Deficit</div>
              <div style="font-size:13px;font-weight:700;color:var(--text-primary);margin-top:2px;">-${totalDeficit} units</div>
            </div>
            <div>
              <div style="font-size:11px;color:#0284c7;font-weight:600;text-transform:uppercase;">Est. Reorder Cost</div>
              <div style="font-size:13px;font-weight:700;color:#0284c7;margin-top:2px;">${money(estProcurement)}</div>
            </div>
          </div>

          <!-- Filter Pills -->
          <div class="queue-tabs-bar" style="margin:10px 0 14px;display:flex;flex-wrap:wrap;gap:6px;">
            <button type="button" class="queue-tab-btn ${activeFilter === 'All' ? 'active' : ''}" data-action="pharmacy-dash-modal-filter" data-filter="All">
              All Low Stock <span class="queue-tab-count">${lowStockMeds.length}</span>
            </button>
            <button type="button" class="queue-tab-btn ${activeFilter === 'Out of Stock' ? 'active' : ''}" data-action="pharmacy-dash-modal-filter" data-filter="Out of Stock">
              Out of Stock <span class="queue-tab-count">${outOfStockList.length}</span>
            </button>
            <button type="button" class="queue-tab-btn ${activeFilter === 'Critical (1-5 units)' ? 'active' : ''}" data-action="pharmacy-dash-modal-filter" data-filter="Critical (1-5 units)">
              Critical (1-5) <span class="queue-tab-count">${criticalList.length}</span>
            </button>
            <button type="button" class="queue-tab-btn ${activeFilter === 'Near Reorder (>5 units)' ? 'active' : ''}" data-action="pharmacy-dash-modal-filter" data-filter="Near Reorder (>5 units)">
              Near Reorder <span class="queue-tab-count">${nearReorderList.length}</span>
            </button>
          </div>

          <!-- Table -->
          <div style="overflow-x:auto;">
            <table class="queue-table" style="width:100%;">
              <thead>
                <tr>
                  <th>Medicine Name</th>
                  <th>Category</th>
                  <th>Batch No.</th>
                  <th>Current Stock</th>
                  <th>Reorder Alert Level</th>
                  <th>Shortfall</th>
                  <th>Purchase Price</th>
                  <th>Urgency Status</th>
                </tr>
              </thead>
              <tbody>
                ${list.length > 0 ? list.map(m => {
                  const qty = Number(m.quantity || 0);
                  const threshold = Number(m.low_stock_threshold || 10);
                  const deficit = Math.max(0, threshold - qty);
                  const isZero = qty <= 0;
                  return `
                    <tr>
                      <td>
                        <strong style="color:var(--text-primary);display:block;font-size:13.5px;">${esc(m.name)}</strong>
                        <span style="font-size:11px;color:var(--text-secondary);">Batch: ${esc(m.batch_number || '—')}</span>
                      </td>
                      <td>
                        <span class="badge" style="background:#f1f5f9;color:#475569;font-size:11px;padding:2px 7px;border-radius:4px;">
                          ${esc(m.category || 'Other')}
                        </span>
                      </td>
                      <td><code style="background:#f8fafc;padding:2px 6px;border-radius:4px;font-size:11.5px;color:#334155;">${esc(m.batch_number || '—')}</code></td>
                      <td>
                        <strong style="font-size:14px;color:${isZero ? '#dc2626' : '#d97706'};">
                          ${qty.toLocaleString('en-IN')}
                        </strong>
                        <span style="font-size:11px;color:var(--text-secondary);"> units</span>
                      </td>
                      <td style="font-size:12.5px;color:var(--text-primary);">&le; ${threshold} units</td>
                      <td>
                        <span style="color:#d97706;font-weight:700;font-size:13px;">-${deficit} units</span>
                      </td>
                      <td style="font-weight:600;color:var(--text-primary);">${money(m.purchase_price)}</td>
                      <td>
                        <span class="badge" style="background:${isZero ? '#fee2e2' : '#fef3c7'};color:${isZero ? '#dc2626' : '#d97706'};font-size:11px;font-weight:700;padding:3px 8px;border-radius:6px;">
                          ${isZero ? 'Out of Stock' : 'Low Stock'}
                        </span>
                      </td>
                    </tr>
                  `;
                }).join('') : `
                  <tr>
                    <td colspan="8" style="text-align:center;padding:32px;color:var(--text-secondary);">
                      No medicines currently in this low stock condition.
                    </td>
                  </tr>
                `}
              </tbody>
            </table>
          </div>
        </div>
      `;
    }

    // -------------------------------------------------------------------------
    // 4. EXPIRING MEDICINES (NEXT 30 DAYS)
    // -------------------------------------------------------------------------
    if (cardKey === 'expiring') {
      const activeFilter = pharmacyDashModalFilter || 'All';
      const expiredAlready = medList.filter(m => isExpired(m.expiry_date));
      const exp7 = expiringMeds.filter(m => getDaysUntil(m.expiry_date) <= 7 && !isExpired(m.expiry_date));
      const exp15 = expiringMeds.filter(m => getDaysUntil(m.expiry_date) <= 15 && !isExpired(m.expiry_date));

      let list = expiringMeds;
      if (activeFilter === 'Critical (≤ 7 Days)') {
        list = exp7;
      } else if (activeFilter === 'Next 15 Days') {
        list = exp15;
      } else if (activeFilter === 'Already Expired') {
        list = expiredAlready;
      }

      const affectedUnits = expiringMeds.reduce((acc, m) => acc + Number(m.quantity || 0), 0);
      const estRiskValue = expiringMeds.reduce((acc, m) => acc + (Number(m.quantity || 0) * Number(m.selling_price || 0)), 0);

      return `
        <div class="dash-card-detail-panel">
          <!-- 5 Metric Summary Fields -->
          <div style="display:grid;grid-template-columns:repeat(5, minmax(0, 1fr));gap:10px;margin-bottom:14px;background:#F8FAF9;padding:12px 14px;border-radius:8px;border:1px solid var(--border);">
            <div>
              <div style="font-size:11px;color:var(--text-secondary);font-weight:600;text-transform:uppercase;">Inspection Scope</div>
              <div style="font-size:13px;font-weight:700;color:var(--text-primary);margin-top:2px;">Horizon: Next 30 Days</div>
            </div>
            <div>
              <div style="font-size:11px;color:#e11d48;font-weight:600;text-transform:uppercase;">Expiring Batches</div>
              <div style="font-size:13px;font-weight:700;color:#e11d48;margin-top:2px;">${expiringMeds.length} batches</div>
            </div>
            <div>
              <div style="font-size:11px;color:var(--text-primary);font-weight:600;text-transform:uppercase;">Affected Units</div>
              <div style="font-size:13px;font-weight:700;color:var(--text-primary);margin-top:2px;">${affectedUnits.toLocaleString('en-IN')} units</div>
            </div>
            <div>
              <div style="font-size:11px;color:#dc2626;font-weight:600;text-transform:uppercase;">Already Expired</div>
              <div style="font-size:13px;font-weight:700;color:#dc2626;margin-top:2px;">${expiredAlready.length} batches</div>
            </div>
            <div>
              <div style="font-size:11px;color:#d97706;font-weight:600;text-transform:uppercase;">Value at Risk</div>
              <div style="font-size:13px;font-weight:700;color:#d97706;margin-top:2px;">${money(estRiskValue)}</div>
            </div>
          </div>

          <!-- Filter Pills -->
          <div class="queue-tabs-bar" style="margin:10px 0 14px;display:flex;flex-wrap:wrap;gap:6px;">
            <button type="button" class="queue-tab-btn ${activeFilter === 'All' ? 'active' : ''}" data-action="pharmacy-dash-modal-filter" data-filter="All">
              All Expiring (30 Days) <span class="queue-tab-count">${expiringMeds.length}</span>
            </button>
            <button type="button" class="queue-tab-btn ${activeFilter === 'Critical (≤ 7 Days)' ? 'active' : ''}" data-action="pharmacy-dash-modal-filter" data-filter="Critical (≤ 7 Days)">
              Critical (&le; 7 Days) <span class="queue-tab-count">${exp7.length}</span>
            </button>
            <button type="button" class="queue-tab-btn ${activeFilter === 'Next 15 Days' ? 'active' : ''}" data-action="pharmacy-dash-modal-filter" data-filter="Next 15 Days">
              Next 15 Days <span class="queue-tab-count">${exp15.length}</span>
            </button>
            <button type="button" class="queue-tab-btn ${activeFilter === 'Already Expired' ? 'active' : ''}" data-action="pharmacy-dash-modal-filter" data-filter="Already Expired">
              Expired Already <span class="queue-tab-count">${expiredAlready.length}</span>
            </button>
          </div>

          <!-- Table -->
          <div style="overflow-x:auto;">
            <table class="queue-table" style="width:100%;">
              <thead>
                <tr>
                  <th>Medicine Name</th>
                  <th>Category</th>
                  <th>Batch No.</th>
                  <th>Expiry Date</th>
                  <th>Days Remaining</th>
                  <th>Available Units</th>
                  <th>Value at Risk</th>
                  <th>Batch Status</th>
                </tr>
              </thead>
              <tbody>
                ${list.length > 0 ? list.map(m => {
                  const expired = isExpired(m.expiry_date);
                  const daysLeft = getDaysUntil(m.expiry_date);
                  const riskVal = Number(m.quantity || 0) * Number(m.selling_price || 0);
                  return `
                    <tr>
                      <td>
                        <strong style="color:var(--text-primary);display:block;font-size:13.5px;">${esc(m.name)}</strong>
                        <span style="font-size:11px;color:var(--text-secondary);">Batch: ${esc(m.batch_number || '—')}</span>
                      </td>
                      <td>
                        <span class="badge" style="background:#f1f5f9;color:#475569;font-size:11px;padding:2px 7px;border-radius:4px;">
                          ${esc(m.category || 'Other')}
                        </span>
                      </td>
                      <td><code style="background:#f8fafc;padding:2px 6px;border-radius:4px;font-size:11.5px;color:#334155;">${esc(m.batch_number || '—')}</code></td>
                      <td style="font-weight:700;color:${expired ? '#dc2626' : '#e11d48'};">
                        ${esc(m.expiry_date || '—')}
                      </td>
                      <td>
                        ${expired ? `
                          <span class="badge" style="background:#fee2e2;color:#dc2626;font-weight:700;padding:2px 7px;border-radius:4px;">EXPIRED</span>
                        ` : `
                          <span class="badge" style="background:#ffe4e6;color:#e11d48;font-weight:700;padding:2px 7px;border-radius:4px;">
                            ${daysLeft} day${daysLeft === 1 ? '' : 's'}
                          </span>
                        `}
                      </td>
                      <td>
                        <strong style="font-size:13.5px;color:var(--text-primary);">
                          ${Number(m.quantity || 0).toLocaleString('en-IN')}
                        </strong>
                        <span style="font-size:11px;color:var(--text-secondary);"> units</span>
                      </td>
                      <td style="font-weight:700;color:#e11d48;">${money(riskVal)}</td>
                      <td>
                        <span class="badge" style="background:${expired ? '#fee2e2' : '#ffe4e6'};color:${expired ? '#dc2626' : '#be123c'};font-size:11px;font-weight:700;padding:3px 8px;border-radius:6px;">
                          ${expired ? 'Expired' : 'Expiring Soon'}
                        </span>
                      </td>
                    </tr>
                  `;
                }).join('') : `
                  <tr>
                    <td colspan="8" style="text-align:center;padding:32px;color:var(--text-secondary);">
                      No expiring medicines in this category window.
                    </td>
                  </tr>
                `}
              </tbody>
            </table>
          </div>
        </div>
      `;
    }

    return '<div style="padding:24px;text-align:center;color:var(--text-secondary);">Select a card to view form.</div>';
  }


  // ===========================================================================
  // 1. PHARMACY DASHBOARD
  // ===========================================================================
  function viewPharmacyDashboard() {
    const medList = medicines().filter(m => m.active !== false);
    const saleList = sales();
    const today = todayStr();

    // 4 Summary KPI calculations strictly from actual database records
    const totalMedicines = medList.length;
    const totalStockUnits = medList.reduce((acc, m) => acc + Number(m.quantity || 0), 0);

    const todaySales = saleList.filter(s => (s.sale_date || (s.created_at || '').slice(0, 10)) === today);
    const todaySalesAmount = todaySales.reduce((acc, s) => acc + Number(s.total_amount || 0), 0);
    const todaySalesCount = todaySales.length;

    const lowStockMeds = medList.filter(m => isLowStock(m) && !isExpired(m.expiry_date));
    const expiringMeds = medList.filter(m => isExpiringSoon(m.expiry_date, 30));

    // Recent 8 Sales
    const recentSales = [...saleList].sort((a, b) => (b.created_at || b.sale_date || '').localeCompare(a.created_at || a.sale_date || '')).slice(0, 8);

    // Urgent Alerts (Low stock & expired)
    const alertList = [...medList]
      .filter(m => isExpired(m.expiry_date) || isLowStock(m))
      .sort((a, b) => Number(a.quantity || 0) - Number(b.quantity || 0))
      .slice(0, 5);

    return `
      <div class="pharmacy-container" style="padding:4px 0 24px 0;">
        <div style="display:flex;justify-content:space-between;align-items:center;margin-bottom:16px;flex-wrap:wrap;gap:12px;">
          <div>
            <h1 style="margin:0;font-size:24px;font-weight:700;color:#0f172a;display:flex;align-items:center;gap:8px;">
              <svg width="24" height="24" viewBox="0 0 24 24" fill="none" stroke="#059669" stroke-width="2.2"><path d="M10.5 20.5l10-10a4.95 4.95 0 1 0-7-7l-10 10a4.95 4.95 0 1 0 7 7Z"/><path d="m8.5 8.5 7 7"/></svg>
              In-House Pharmacy Management
            </h1>
            <p style="margin:4px 0 0 0;font-size:13px;color:#64748b;">Dispensing, Medicine Inventory, Direct Point-of-Sale & Supplier Inward Ledger</p>
          </div>
        </div>

        <!-- 4 Summary KPI Cards (Click to open Sub-Page View Form Modal - No Redirect) -->
        <div style="display:grid;grid-template-columns:repeat(auto-fit, minmax(230px, 1fr));gap:16px;margin-bottom:20px;">
          <!-- 1. Total Medicines -->
          <div class="card pharmacy-dash-card" data-action="pharmacy-open-card-form" data-card-key="total_medicines"
               style="padding:18px 20px;border-radius:12px;background:#fff;border:1px solid #e2e8f0;box-shadow:0 1px 3px rgba(0,0,0,0.04);cursor:pointer;transition:transform 0.15s ease,box-shadow 0.15s ease;"
               onmouseover="this.style.transform='translateY(-2px)';this.style.boxShadow='0 6px 14px rgba(0,0,0,0.08)';"
               onmouseout="this.style.transform='none';this.style.boxShadow='0 1px 3px rgba(0,0,0,0.04)';"
               title="Click to open Total Medicines directory form">
            <div style="display:flex;justify-content:space-between;align-items:flex-start;">
              <div>
                <span style="font-size:12px;font-weight:700;color:#64748b;text-transform:uppercase;letter-spacing:0.5px;">Total Medicines</span>
                <div style="font-size:28px;font-weight:800;color:#0f172a;margin-top:6px;">${totalMedicines}</div>
              </div>
              <div style="width:42px;height:42px;border-radius:10px;background:#ecfdf5;display:flex;align-items:center;justify-content:center;color:#059669;">
                <svg width="22" height="22" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><path d="M10.5 20.5l10-10a4.95 4.95 0 1 0-7-7l-10 10a4.95 4.95 0 1 0 7 7Z"/><path d="m8.5 8.5 7 7"/></svg>
              </div>
            </div>
            <div style="margin-top:12px;font-size:12px;color:#64748b;display:flex;justify-content:space-between;border-top:1px solid #f1f5f9;padding-top:8px;">
              <span>Total Available Units:</span>
              <strong style="color:#0f172a;">${totalStockUnits.toLocaleString('en-IN')}</strong>
            </div>
          </div>

          <!-- 2. Today's Sales -->
          <div class="card pharmacy-dash-card" data-action="pharmacy-open-card-form" data-card-key="today_sales"
               style="padding:18px 20px;border-radius:12px;background:#fff;border:1px solid #e2e8f0;box-shadow:0 1px 3px rgba(0,0,0,0.04);cursor:pointer;transition:transform 0.15s ease,box-shadow 0.15s ease;"
               onmouseover="this.style.transform='translateY(-2px)';this.style.boxShadow='0 6px 14px rgba(0,0,0,0.08)';"
               onmouseout="this.style.transform='none';this.style.boxShadow='0 1px 3px rgba(0,0,0,0.04)';"
               title="Click to open Today's Sales ledger form">
            <div style="display:flex;justify-content:space-between;align-items:flex-start;">
              <div>
                <span style="font-size:12px;font-weight:700;color:#64748b;text-transform:uppercase;letter-spacing:0.5px;">Today's Sales</span>
                <div style="font-size:28px;font-weight:800;color:#059669;margin-top:6px;">${money(todaySalesAmount)}</div>
              </div>
              <div style="width:42px;height:42px;border-radius:10px;background:#f0fdf4;display:flex;align-items:center;justify-content:center;color:#16a34a;">
                <svg width="22" height="22" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><line x1="12" y1="1" x2="12" y2="23"/><path d="M17 5H9.5a3.5 3.5 0 0 0 0 7h5a3.5 3.5 0 0 1 0 7H6"/></svg>
              </div>
            </div>
            <div style="margin-top:12px;font-size:12px;color:#64748b;display:flex;justify-content:space-between;border-top:1px solid #f1f5f9;padding-top:8px;">
              <span>Bills Issued Today:</span>
              <strong style="color:#0f172a;">${todaySalesCount} bill(s)</strong>
            </div>
          </div>

          <!-- 3. Low Stock Medicines -->
          <div class="card pharmacy-dash-card" data-action="pharmacy-open-card-form" data-card-key="low_stock"
               style="padding:18px 20px;border-radius:12px;background:#fff;border:1px solid ${lowStockMeds.length ? '#fde68a' : '#e2e8f0'};box-shadow:0 1px 3px rgba(0,0,0,0.04);cursor:pointer;transition:transform 0.15s ease,box-shadow 0.15s ease;"
               onmouseover="this.style.transform='translateY(-2px)';this.style.boxShadow='0 6px 14px rgba(0,0,0,0.08)';"
               onmouseout="this.style.transform='none';this.style.boxShadow='0 1px 3px rgba(0,0,0,0.04)';"
               title="Click to open Low Stock alert form">
            <div style="display:flex;justify-content:space-between;align-items:flex-start;">
              <div>
                <span style="font-size:12px;font-weight:700;color:#d97706;text-transform:uppercase;letter-spacing:0.5px;">Low Stock Medicines</span>
                <div style="font-size:28px;font-weight:800;color:${lowStockMeds.length ? '#d97706' : '#0f172a'};margin-top:6px;">${lowStockMeds.length}</div>
              </div>
              <div style="width:42px;height:42px;border-radius:10px;background:#fef3c7;display:flex;align-items:center;justify-content:center;color:#d97706;">
                <svg width="22" height="22" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><path d="M10.29 3.86L1.82 18a2 2 0 0 0 1.71 3h16.94a2 2 0 0 0 1.71-3L13.71 3.86a2 2 0 0 0-3.42 0z"/><line x1="12" y1="9" x2="12" y2="13"/><line x1="12" y1="17" x2="12.01" y2="17"/></svg>
              </div>
            </div>
            <div style="margin-top:12px;font-size:12px;color:#64748b;display:flex;justify-content:space-between;align-items:center;border-top:1px solid #f1f5f9;padding-top:8px;">
              <span>Alert Threshold: ≤ Reorder</span>
              <button type="button" class="btn btn-outline" data-action="pharmacy-open-card-form" data-card-key="low_stock" style="font-size:11px;padding:2px 8px;border-radius:4px;color:#d97706;border-color:#fde68a;">
                View All →
              </button>
            </div>
          </div>

          <!-- 4. Expiring Medicines (Next 30 Days) -->
          <div class="card pharmacy-dash-card" data-action="pharmacy-open-card-form" data-card-key="expiring"
               style="padding:18px 20px;border-radius:12px;background:#fff;border:1px solid ${expiringMeds.length ? '#fecdd3' : '#e2e8f0'};box-shadow:0 1px 3px rgba(0,0,0,0.04);cursor:pointer;transition:transform 0.15s ease,box-shadow 0.15s ease;"
               onmouseover="this.style.transform='translateY(-2px)';this.style.boxShadow='0 6px 14px rgba(0,0,0,0.08)';"
               onmouseout="this.style.transform='none';this.style.boxShadow='0 1px 3px rgba(0,0,0,0.04)';"
               title="Click to open Expiring Medicines inspection form">
            <div style="display:flex;justify-content:space-between;align-items:flex-start;">
              <div>
                <span style="font-size:12px;font-weight:700;color:#e11d48;text-transform:uppercase;letter-spacing:0.5px;">Expiring (Next 30 Days)</span>
                <div style="font-size:28px;font-weight:800;color:${expiringMeds.length ? '#e11d48' : '#0f172a'};margin-top:6px;">${expiringMeds.length}</div>
              </div>
              <div style="width:42px;height:42px;border-radius:10px;background:#ffe4e6;display:flex;align-items:center;justify-content:center;color:#e11d48;">
                <svg width="22" height="22" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><circle cx="12" cy="12" r="10"/><polyline points="12 6 12 12 16 14"/></svg>
              </div>
            </div>
            <div style="margin-top:12px;font-size:12px;color:#64748b;display:flex;justify-content:space-between;align-items:center;border-top:1px solid #f1f5f9;padding-top:8px;">
              <span>Within 30 Days</span>
              <button type="button" class="btn btn-outline" data-action="pharmacy-open-card-form" data-card-key="expiring" style="font-size:11px;padding:2px 8px;border-radius:4px;color:#e11d48;border-color:#fecdd3;">
                View All →
              </button>
            </div>
          </div>
        </div>

        <!-- Dashboard Two-Column Layout -->
        <div style="display:grid;grid-template-columns:2fr 1fr;gap:20px;align-items:start;">
          <!-- Recent Transactions -->
          <div class="card" style="background:#fff;border-radius:12px;border:1px solid #e2e8f0;padding:20px;">
            <div style="display:flex;justify-content:space-between;align-items:center;margin-bottom:14px;">
              <div>
                <h3 style="margin:0;font-size:16px;font-weight:700;color:#0f172a;">Recent Pharmacy Transactions</h3>
                <p style="margin:2px 0 0 0;font-size:12px;color:#64748b;">Latest medicines dispensed & customer sales</p>
              </div>
              <button type="button" class="btn btn-outline" data-action="pharmacy-open-card-form" data-card-key="today_sales" style="font-size:12px;padding:4px 10px;border-radius:6px;" title="View all sales register in form mode">
                View All Bills →
              </button>
            </div>

            ${recentSales.length === 0 ? `
              <div style="text-align:center;padding:32px 16px;color:#94a3b8;font-size:13px;">
                <svg width="36" height="36" viewBox="0 0 24 24" fill="none" stroke="#cbd5e1" stroke-width="1.5" style="margin:0 auto 8px auto;display:block;"><rect x="1" y="4" width="22" height="16" rx="2"/><line x1="1" y1="10" x2="23" y2="10"/></svg>
                No pharmacy transactions recorded yet. Click "New Sale" to begin.
              </div>
            ` : `
              <div class="table-wrap" style="overflow-x:auto;">
                <table class="data-table" style="width:100%;font-size:13px;border-collapse:collapse;">
                  <thead>
                    <tr style="border-bottom:1px solid #e2e8f0;text-align:left;color:#64748b;font-size:11px;text-transform:uppercase;">
                      <th style="padding:8px 10px;">Bill #</th>
                      <th style="padding:8px 10px;">Date & Time</th>
                      <th style="padding:8px 10px;">Customer / Patient</th>
                      <th style="padding:8px 10px;">Items</th>
                      <th style="padding:8px 10px;">Total</th>
                      <th style="padding:8px 10px;">Status</th>
                      <th style="padding:8px 10px;text-align:right;">Receipt</th>
                    </tr>
                  </thead>
                  <tbody>
                    ${recentSales.map(sl => {
                      const payStatus = sl.payment_status || (Number(sl.balance_due || 0) > 0 ? 'Partially Paid' : 'Paid');
                      const statusColor = payStatus === 'Paid' ? '#059669' : (payStatus === 'Due' ? '#dc2626' : '#d97706');
                      const statusBg = payStatus === 'Paid' ? '#ecfdf5' : (payStatus === 'Due' ? '#fee2e2' : '#fef3c7');

                      return `
                        <tr style="border-bottom:1px solid #f1f5f9;">
                          <td style="padding:10px;font-weight:600;color:#0f172a;">${esc(sl.bill_number)}</td>
                          <td style="padding:10px;color:#64748b;font-size:12px;">
                            ${esc(sl.sale_date || '')} ${sl.created_at ? esc(sl.created_at.slice(11, 16)) : ''}
                          </td>
                          <td style="padding:10px;">
                            <div style="font-weight:600;color:#0f172a;">${esc(sl.customer_name)}</div>
                            <span style="font-size:11px;color:${sl.patient_id ? '#059669' : '#64748b'};background:${sl.patient_id ? '#ecfdf5' : '#f1f5f9'};padding:1px 6px;border-radius:4px;">
                              ${sl.patient_id ? 'Hospital Patient' : 'Walk-in'}
                            </span>
                          </td>
                          <td style="padding:10px;color:#475569;">
                            ${(sl.items || []).length} item(s)
                          </td>
                          <td style="padding:10px;font-weight:700;color:#0f172a;">${money(sl.total_amount)}</td>
                          <td style="padding:10px;">
                            <span class="badge" style="font-size:10px;font-weight:700;padding:2px 6px;border-radius:4px;background:${statusBg};color:${statusColor};">
                              ${esc(payStatus)}
                            </span>
                          </td>
                          <td style="padding:10px;text-align:right;">
                            <button type="button" class="btn btn-outline" data-action="print-pharmacy-bill" data-sale-id="${esc(sl.id)}" 
                                    style="font-size:11px;padding:3px 8px;border-radius:6px;display:inline-flex;align-items:center;gap:4px;">
                              <svg width="12" height="12" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><polyline points="6 9 6 2 18 2 18 9"/><path d="M6 18H4a2 2 0 0 1-2-2v-5a2 2 0 0 1 2-2h16a2 2 0 0 1 2 2v5a2 2 0 0 1-2 2h-2"/><rect x="6" y="14" width="12" height="8"/></svg>
                              Print
                            </button>
                          </td>
                        </tr>
                      `;
                    }).join('')}
                  </tbody>
                </table>
              </div>
            `}
          </div>

          <!-- Quick Stock Alerts -->
          <div class="card" style="background:#fff;border-radius:12px;border:1px solid #e2e8f0;padding:20px;">
            <div style="display:flex;justify-content:space-between;align-items:center;margin-bottom:14px;">
              <div>
                <h3 style="margin:0;font-size:16px;font-weight:700;color:#0f172a;">Stock Action Needed</h3>
                <p style="margin:2px 0 0 0;font-size:12px;color:#64748b;">Items requiring restock or inspection</p>
              </div>
              <button type="button" class="btn btn-outline" data-action="nav-pharmacy-sub" data-target="Pharmacy Inventory" style="font-size:12px;padding:4px 10px;border-radius:6px;">
                Manage →
              </button>
            </div>

            ${alertList.length === 0 ? `
              <div style="text-align:center;padding:32px 16px;color:#059669;font-size:13px;">
                <svg width="32" height="32" viewBox="0 0 24 24" fill="none" stroke="#10b981" stroke-width="2" style="margin:0 auto 8px auto;display:block;"><path d="M22 11.08V12a10 10 0 1 1-5.93-9.14"/><polyline points="22 4 12 14.01 9 11.01"/></svg>
                All stock levels healthy and up to date!
              </div>
            ` : `
              <div style="display:flex;flex-direction:column;gap:10px;">
                ${alertList.map(m => {
                  const expired = isExpired(m.expiry_date);
                  const low = isLowStock(m);
                  return `
                    <div style="padding:10px 12px;border-radius:8px;border:1px solid ${expired ? '#fecdd3' : '#fef3c7'};background:${expired ? '#fff1f2' : '#fffbeb'};display:flex;justify-content:space-between;align-items:center;">
                      <div>
                        <div style="font-weight:600;font-size:13px;color:#0f172a;">${esc(m.name)}</div>
                        <div style="font-size:11px;color:#64748b;margin-top:2px;">
                          ${expired ? `<span style="color:#e11d48;font-weight:700;">EXPIRED (${esc(m.expiry_date)})</span>` : ''}
                          ${low && !expired ? `<span style="color:#d97706;font-weight:700;">LOW STOCK (Qty: ${m.quantity} / Alert: ${m.low_stock_threshold})</span>` : ''}
                        </div>
                      </div>
                      <span class="badge" style="font-size:11px;padding:4px 8px;border-radius:6px;background:#fff;border:1px solid ${expired ? '#fecdd3' : '#fde68a'};color:${expired ? '#e11d48' : '#d97706'};font-weight:600;">
                        ${expired ? 'Expired' : 'Low Stock'}
                      </span>
                    </div>
                  `;
                }).join('')}
              </div>
            `}
          </div>
        </div>
      </div>
    `;
  }

  // ===========================================================================
  // 2. MEDICINE INVENTORY (Search, 5 Status Filters, Safe Delete, CRUD)
  // ===========================================================================
  function viewPharmacyInventory() {
    let allMeds = medicines().filter(m => m.active !== false);

    // Apply live search (by medicine name or batch number or category)
    if (medSearch.trim()) {
      const q = medSearch.trim().toLowerCase();
      allMeds = allMeds.filter(m => 
        (m.name || '').toLowerCase().includes(q) ||
        (m.batch_number || '').toLowerCase().includes(q) ||
        (m.category || '').toLowerCase().includes(q)
      );
    }

    // Apply category filter
    if (medCategoryFilter !== 'All') {
      allMeds = allMeds.filter(m => m.category === medCategoryFilter);
    }

    // Apply 5 status filters
    if (medStockFilter === 'In Stock') {
      allMeds = allMeds.filter(m => Number(m.quantity || 0) > Number(m.low_stock_threshold || 10) && !isExpired(m.expiry_date));
    } else if (medStockFilter === 'Low Stock') {
      allMeds = allMeds.filter(m => isLowStock(m) && Number(m.quantity || 0) > 0 && !isExpired(m.expiry_date));
    } else if (medStockFilter === 'Out of Stock') {
      allMeds = allMeds.filter(m => Number(m.quantity || 0) <= 0);
    } else if (medStockFilter === 'Expiring Soon') {
      allMeds = allMeds.filter(m => isExpiringSoon(m.expiry_date, 30));
    } else if (medStockFilter === 'Expired') {
      allMeds = allMeds.filter(m => isExpired(m.expiry_date));
    }

    const categories = ['All', 'Tablet', 'Capsule', 'Syrup', 'Injection', 'Ointment', 'Other'];
    const totalResults = allMeds.length;
    const totalPages = Math.max(1, Math.ceil(totalResults / medPageSize));
    if (medPage > totalPages) medPage = totalPages;
    const pagedMeds = allMeds.slice((medPage - 1) * medPageSize, medPage * medPageSize);

    return `
      <div class="pharmacy-container" style="padding:4px 0 24px 0;">
        <div style="display:flex;justify-content:space-between;align-items:center;margin-bottom:16px;flex-wrap:wrap;gap:12px;">
          <div>
            <h1 style="margin:0;font-size:24px;font-weight:700;color:#0f172a;">Medicine Inventory & Stock</h1>
            <p style="margin:4px 0 0 0;font-size:13px;color:#64748b;">Manage available stock, batch numbers, expiry dates, selling rates and low stock thresholds</p>
          </div>
          <div style="display:flex;gap:8px;">
            <button type="button" class="btn btn-primary" data-action="modal-pharmacy-add-med" style="display:flex;align-items:center;gap:6px;padding:8px 14px;border-radius:8px;font-weight:600;font-size:13px;">
              <svg width="15" height="15" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.5"><line x1="12" y1="5" x2="12" y2="19"/><line x1="5" y1="12" x2="19" y2="12"/></svg>
              Add Medicine
            </button>
          </div>
        </div>

        <!-- Filter & Search Toolbar -->
        <div class="card" style="background:#fff;border-radius:12px;border:1px solid #e2e8f0;padding:16px;margin-bottom:16px;">
          <div style="display:flex;gap:12px;flex-wrap:wrap;align-items:center;justify-content:space-between;">
            <div style="display:flex;gap:12px;flex-wrap:wrap;align-items:center;flex:1;min-width:280px;">
              <!-- Search box -->
              <div style="position:relative;flex:1;min-width:220px;max-width:340px;">
                <svg width="15" height="15" viewBox="0 0 24 24" fill="none" stroke="#94a3b8" stroke-width="2" style="position:absolute;left:10px;top:10px;"><circle cx="11" cy="11" r="8"/><line x1="21" y1="21" x2="16.65" y2="16.65"/></svg>
                <input type="text" id="pharmacy-med-search" placeholder="Search medicine, batch, category..." 
                       value="${esc(medSearch)}" 
                       style="padding:8px 12px 8px 32px;font-size:13px;border:1px solid #cbd5e1;border-radius:8px;width:100%;">
              </div>

              <!-- 5 Status Filters Dropdown -->
              <select id="pharmacy-med-stock-filter" style="padding:8px 12px;font-size:13px;border:1px solid #cbd5e1;border-radius:8px;background:#fff;color:#0f172a;cursor:pointer;">
                <option value="All" ${medStockFilter === 'All' ? 'selected' : ''}>All Stock Statuses</option>
                <option value="In Stock" ${medStockFilter === 'In Stock' ? 'selected' : ''}>✅ In Stock (Healthy)</option>
                <option value="Low Stock" ${medStockFilter === 'Low Stock' ? 'selected' : ''}>⚠️ Low Stock Alert (≤ Alert Threshold)</option>
                <option value="Out of Stock" ${medStockFilter === 'Out of Stock' ? 'selected' : ''}>⛔ Out of Stock (0 units)</option>
                <option value="Expiring Soon" ${medStockFilter === 'Expiring Soon' ? 'selected' : ''}>⏳ Expiring in ≤ 30 Days</option>
                <option value="Expired" ${medStockFilter === 'Expired' ? 'selected' : ''}>❌ Expired Medicines</option>
              </select>
            </div>

            <!-- Categories Bar -->
            <div style="display:flex;gap:6px;flex-wrap:wrap;align-items:center;">
              ${categories.map(cat => `
                <button type="button" class="btn ${medCategoryFilter === cat ? 'btn-primary' : 'btn-outline'}" 
                        data-action="pharmacy-filter-cat" data-category="${cat}"
                        style="padding:5px 10px;font-size:12px;border-radius:6px;">
                  ${cat}
                </button>
              `).join('')}
            </div>
          </div>
        </div>

        <!-- Medicine Table -->
        <div class="card" style="background:#fff;border-radius:12px;border:1px solid #e2e8f0;padding:16px;">
          <div style="display:flex;justify-content:space-between;align-items:center;margin-bottom:12px;">
            <div style="font-size:13px;color:#64748b;">
              Showing <strong>${pagedMeds.length}</strong> of <strong>${totalResults}</strong> medicines
            </div>
          </div>

          ${pagedMeds.length === 0 ? `
            <div style="text-align:center;padding:48px 16px;color:#94a3b8;font-size:14px;">
              No medicines matched your search and filter criteria.
            </div>
          ` : `
            <div class="table-wrap" style="overflow-x:auto;">
              <table class="data-table" style="width:100%;font-size:13px;border-collapse:collapse;">
                <thead>
                  <tr style="border-bottom:2px solid #e2e8f0;text-align:left;color:#475569;font-size:11px;text-transform:uppercase;">
                    <th style="padding:10px 12px;">Medicine Name</th>
                    <th style="padding:10px 12px;">Category</th>
                    <th style="padding:10px 12px;">Batch Number</th>
                    <th style="padding:10px 12px;">Expiry Date</th>
                    <th style="padding:10px 12px;">Stock Available</th>
                    <th style="padding:10px 12px;">Purchase Price</th>
                    <th style="padding:10px 12px;">Selling Price</th>
                    <th style="padding:10px 12px;text-align:right;">Actions</th>
                  </tr>
                </thead>
                <tbody>
                  ${pagedMeds.map(m => {
                    const expired = isExpired(m.expiry_date);
                    const expiringSoon = isExpiringSoon(m.expiry_date, 30);
                    const low = isLowStock(m);

                    let stockBg = '#ecfdf5';
                    let stockColor = '#059669';
                    let stockBadge = 'In Stock';

                    if (m.quantity <= 0) {
                      stockBg = '#fee2e2';
                      stockColor = '#dc2626';
                      stockBadge = 'Out of Stock';
                    } else if (low) {
                      stockBg = '#fef3c7';
                      stockColor = '#d97706';
                      stockBadge = 'Low Stock';
                    }

                    return `
                      <tr style="border-bottom:1px solid #f1f5f9;background:${expired ? '#fff1f2' : (low ? '#fffdf7' : 'transparent')};">
                        <td style="padding:12px;">
                          <div style="font-weight:700;color:#0f172a;font-size:14px;">${esc(m.name)}</div>
                          <span style="font-size:11px;color:#64748b;">Alert when ≤ ${m.low_stock_threshold || 10}</span>
                        </td>
                        <td style="padding:12px;">
                          <span class="badge" style="background:#f1f5f9;color:#334155;border:1px solid #e2e8f0;font-size:11px;padding:3px 8px;border-radius:6px;">
                            ${esc(m.category || 'Other')}
                          </span>
                        </td>
                        <td style="padding:12px;font-family:monospace;font-size:12px;color:#334155;font-weight:600;">
                          ${esc(m.batch_number || '—')}
                        </td>
                        <td style="padding:12px;">
                          <div style="display:flex;align-items:center;gap:6px;">
                            <span style="font-weight:600;color:${expired ? '#e11d48' : (expiringSoon ? '#d97706' : '#334155')};">
                              ${esc(m.expiry_date || '—')}
                            </span>
                            ${expired ? `<span class="badge" style="background:#fee2e2;color:#dc2626;font-size:10px;font-weight:700;padding:2px 6px;border-radius:4px;">EXPIRED</span>` : ''}
                            ${expiringSoon && !expired ? `<span class="badge" style="background:#fef3c7;color:#d97706;font-size:10px;font-weight:700;padding:2px 6px;border-radius:4px;">≤ 30 Days</span>` : ''}
                          </div>
                        </td>
                        <td style="padding:12px;">
                          <div style="display:flex;align-items:center;gap:8px;">
                            <span style="font-size:15px;font-weight:800;color:${stockColor};">
                              ${m.quantity || 0}
                            </span>
                            <span class="badge" style="background:${stockBg};color:${stockColor};font-size:10px;font-weight:700;padding:2px 6px;border-radius:4px;">
                              ${stockBadge}
                            </span>
                          </div>
                        </td>
                        <td style="padding:12px;color:#475569;">${money(m.purchase_price)}</td>
                        <td style="padding:12px;font-weight:700;color:#059669;">${money(m.selling_price)}</td>
                        <td style="padding:12px;text-align:right;">
                          <div style="display:flex;gap:6px;justify-content:flex-end;">
                            <button type="button" class="btn btn-outline" data-action="modal-pharmacy-quick-purchase" data-med-id="${esc(m.id)}" 
                                    title="Record new stock arrival" style="font-size:11px;padding:4px 8px;border-radius:6px;color:#059669;border-color:#a7f3d0;">
                              + Stock
                            </button>
                            <button type="button" class="btn btn-outline" data-action="modal-pharmacy-edit-med" data-med-id="${esc(m.id)}" 
                                    style="font-size:11px;padding:4px 8px;border-radius:6px;">
                              Edit
                            </button>
                            <button type="button" class="btn btn-outline" data-action="pharmacy-delete-med" data-med-id="${esc(m.id)}" data-med-name="${esc(m.name)}" 
                                    style="font-size:11px;padding:4px 8px;border-radius:6px;color:#ef4444;border-color:#fecdd3;" title="Safe delete or deactivate">
                              Delete
                            </button>
                          </div>
                        </td>
                      </tr>
                    `;
                  }).join('')}
                </tbody>
              </table>
            </div>

            <!-- Pagination Bar -->
            ${totalPages > 1 ? `
              <div style="display:flex;justify-content:space-between;align-items:center;margin-top:16px;border-top:1px solid #f1f5f9;padding-top:12px;">
                <button type="button" class="btn btn-outline" data-action="pharmacy-med-page" data-page="${medPage - 1}" ${medPage <= 1 ? 'disabled' : ''} style="font-size:12px;padding:4px 10px;">
                  ← Previous
                </button>
                <span style="font-size:12px;color:#64748b;">Page ${medPage} of ${totalPages}</span>
                <button type="button" class="btn btn-outline" data-action="pharmacy-med-page" data-page="${medPage + 1}" ${medPage >= totalPages ? 'disabled' : ''} style="font-size:12px;padding:4px 10px;">
                  Next →
                </button>
              </div>
            ` : ''}
          `}
        </div>
      </div>
    `;
  }

  // ===========================================================================
  // 3. PRESCRIPTION MANAGEMENT (Clinical Fetch, Pending/Dispensed/Cancelled)
  // ===========================================================================
  function viewPharmacyPrescriptions() {
    let allRx = prescriptions();

    if (rxStatusFilter !== 'All') {
      allRx = allRx.filter(r => r.status === rxStatusFilter);
    }

    if (rxSearch.trim()) {
      const q = rxSearch.trim().toLowerCase();
      allRx = allRx.filter(r => 
        (r.patient_name || '').toLowerCase().includes(q) ||
        (r.patient_code || '').toLowerCase().includes(q) ||
        (r.doctor_name || '').toLowerCase().includes(q)
      );
    }

    // Sort newest first
    allRx = [...allRx].sort((a, b) => (b.date || '').localeCompare(a.date || ''));

    const pendingCount = prescriptions().filter(r => r.status === 'Pending').length;
    const partialCount = prescriptions().filter(r => r.status === 'Partially Dispensed').length;
    const dispensedCount = prescriptions().filter(r => r.status === 'Dispensed').length;
    const cancelledCount = prescriptions().filter(r => r.status === 'Cancelled').length;

    return `
      <div class="pharmacy-container" style="padding:4px 0 24px 0;">
        <div style="display:flex;justify-content:space-between;align-items:center;margin-bottom:16px;flex-wrap:wrap;gap:12px;">
          <div>
            <h1 style="margin:0;font-size:24px;font-weight:700;color:#0f172a;">Prescription Management & Dispensing</h1>
            <p style="margin:4px 0 0 0;font-size:13px;color:#64748b;">Clinical doctor prescriptions for hospital patients. Fulfill into POS or mark dispensed.</p>
          </div>
        </div>

        <!-- Filter Toolbar -->
        <div class="card" style="background:#fff;border-radius:12px;border:1px solid #e2e8f0;padding:16px;margin-bottom:16px;">
          <div style="display:flex;gap:12px;flex-wrap:wrap;align-items:center;justify-content:space-between;">
            <!-- Status Tabs -->
            <div style="display:flex;gap:8px;flex-wrap:wrap;">
              <button type="button" class="btn ${rxStatusFilter === 'Pending' ? 'btn-primary' : 'btn-outline'}" 
                      data-action="pharmacy-rx-filter-status" data-status="Pending"
                      style="font-size:13px;padding:6px 14px;border-radius:8px;font-weight:600;display:flex;align-items:center;gap:6px;">
                Pending Dispensing
                <span style="background:${rxStatusFilter === 'Pending' ? 'rgba(255,255,255,0.3)' : '#ef4444'};color:#fff;font-size:10px;font-weight:700;padding:1px 6px;border-radius:999px;">
                  ${pendingCount}
                </span>
              </button>
              <button type="button" class="btn ${rxStatusFilter === 'Partially Dispensed' ? 'btn-primary' : 'btn-outline'}" 
                      data-action="pharmacy-rx-filter-status" data-status="Partially Dispensed"
                      style="font-size:13px;padding:6px 14px;border-radius:8px;font-weight:600;display:flex;align-items:center;gap:6px;">
                Partially Dispensed
                <span style="background:${rxStatusFilter === 'Partially Dispensed' ? 'rgba(255,255,255,0.3)' : '#3b82f6'};color:#fff;font-size:10px;font-weight:700;padding:1px 6px;border-radius:999px;">
                  ${partialCount}
                </span>
              </button>
              <button type="button" class="btn ${rxStatusFilter === 'Dispensed' ? 'btn-primary' : 'btn-outline'}" 
                      data-action="pharmacy-rx-filter-status" data-status="Dispensed"
                      style="font-size:13px;padding:6px 14px;border-radius:8px;font-weight:600;display:flex;align-items:center;gap:6px;">
                Dispensed History
                <span style="background:${rxStatusFilter === 'Dispensed' ? 'rgba(255,255,255,0.3)' : '#10b981'};color:#fff;font-size:10px;font-weight:700;padding:1px 6px;border-radius:999px;">
                  ${dispensedCount}
                </span>
              </button>
              <button type="button" class="btn ${rxStatusFilter === 'Cancelled' ? 'btn-primary' : 'btn-outline'}" 
                      data-action="pharmacy-rx-filter-status" data-status="Cancelled"
                      style="font-size:13px;padding:6px 14px;border-radius:8px;font-weight:600;display:flex;align-items:center;gap:6px;">
                Cancelled
                <span style="background:${rxStatusFilter === 'Cancelled' ? 'rgba(255,255,255,0.3)' : '#64748b'};color:#fff;font-size:10px;font-weight:700;padding:1px 6px;border-radius:999px;">
                  ${cancelledCount}
                </span>
              </button>
              <button type="button" class="btn ${rxStatusFilter === 'All' ? 'btn-primary' : 'btn-outline'}" 
                      data-action="pharmacy-rx-filter-status" data-status="All"
                      style="font-size:13px;padding:6px 14px;border-radius:8px;font-weight:600;">
                All Prescriptions
              </button>
            </div>

            <!-- Search box -->
            <div style="position:relative;width:280px;">
              <svg width="15" height="15" viewBox="0 0 24 24" fill="none" stroke="#94a3b8" stroke-width="2" style="position:absolute;left:10px;top:10px;"><circle cx="11" cy="11" r="8"/><line x1="21" y1="21" x2="16.65" y2="16.65"/></svg>
              <input type="text" id="pharmacy-rx-search" placeholder="Search patient name, ID, doctor..." 
                     value="${esc(rxSearch)}" 
                     style="padding:8px 12px 8px 32px;font-size:13px;border:1px solid #cbd5e1;border-radius:8px;width:100%;">
            </div>
          </div>
        </div>

        <!-- Prescriptions Table -->
        <div class="card" style="background:#fff;border-radius:12px;border:1px solid #e2e8f0;padding:16px;">
          ${allRx.length === 0 ? `
            <div style="text-align:center;padding:48px 16px;color:#94a3b8;font-size:14px;">
              <svg width="36" height="36" viewBox="0 0 24 24" fill="none" stroke="#cbd5e1" stroke-width="1.5" style="margin:0 auto 8px auto;display:block;"><path d="M14 2H6a2 2 0 0 0-2 2v16a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2V8z"/><polyline points="14 2 14 8 20 8"/><line x1="16" y1="13" x2="8" y2="13"/><line x1="16" y1="17" x2="8" y2="17"/></svg>
              No prescriptions found for "${rxStatusFilter}" status.
            </div>
          ` : `
            <div class="table-wrap" style="overflow-x:auto;">
              <table class="data-table" style="width:100%;font-size:13px;border-collapse:collapse;">
                <thead>
                  <tr style="border-bottom:2px solid #e2e8f0;text-align:left;color:#475569;font-size:11px;text-transform:uppercase;">
                    <th style="padding:10px 12px;">Prescription Date</th>
                    <th style="padding:10px 12px;">Patient ID & Name</th>
                    <th style="padding:10px 12px;">Prescribing Doctor</th>
                    <th style="padding:10px 12px;">Prescribed Medicines & Quantities</th>
                    <th style="padding:10px 12px;">Status</th>
                    <th style="padding:10px 12px;text-align:right;">Actions</th>
                  </tr>
                </thead>
                <tbody>
                  ${allRx.map(r => {
                    const isPend = r.status === 'Pending' || r.status === 'Partially Dispensed';
                    const isCancelled = r.status === 'Cancelled';
                    const medItems = Array.isArray(r.medicines) ? r.medicines : [];

                    let stBg = '#fef3c7';
                    let stColor = '#d97706';
                    if (r.status === 'Dispensed') { stBg = '#ecfdf5'; stColor = '#059669'; }
                    else if (r.status === 'Partially Dispensed') { stBg = '#eff6ff'; stColor = '#2563eb'; }
                    else if (r.status === 'Cancelled') { stBg = '#f1f5f9'; stColor = '#64748b'; }

                    return `
                      <tr style="border-bottom:1px solid #f1f5f9;background:${isPend ? '#f8fafc' : 'transparent'};">
                        <td style="padding:12px;color:#475569;font-weight:600;">
                          ${esc(r.date || '')}
                        </td>
                        <td style="padding:12px;">
                          <div style="font-weight:700;color:#0f172a;font-size:14px;">${esc(r.patient_name || 'Patient')}</div>
                          <span style="font-family:monospace;font-size:11px;color:#059669;background:#ecfdf5;padding:1px 6px;border-radius:4px;">
                            ${esc(r.patient_code || 'PT-' + (r.patient_id || '').slice(0, 6))}
                          </span>
                        </td>
                        <td style="padding:12px;color:#334155;">
                          ${esc(r.doctor_name || 'Medical Officer')}
                        </td>
                        <td style="padding:12px;">
                          <div style="display:flex;flex-direction:column;gap:4px;">
                            ${medItems.map(m => `
                              <div style="display:flex;align-items:center;gap:6px;font-size:12px;">
                                <strong style="color:#0f172a;">${esc(m.medicine_name)}:</strong>
                                <span style="color:#059669;font-weight:700;">Qty ${esc(m.quantity || 1)}</span>
                                <span style="color:#64748b;font-size:11px;">(${esc(m.dosage || '')} • ${esc(m.frequency || '')})</span>
                              </div>
                            `).join('')}
                          </div>
                          ${r.notes ? `<div style="font-size:11px;color:#64748b;margin-top:4px;font-style:italic;">Notes: ${esc(r.notes)}</div>` : ''}
                        </td>
                        <td style="padding:12px;">
                          <span class="badge" style="font-size:11px;font-weight:700;padding:3px 8px;border-radius:6px;background:${stBg};color:${stColor};">
                            ${esc(r.status || 'Pending')}
                          </span>
                          ${r.status === 'Dispensed' && r.dispensed_by_name ? `
                            <div style="font-size:10px;color:#64748b;margin-top:2px;">By: ${esc(r.dispensed_by_name)}</div>
                          ` : ''}
                        </td>
                        <td style="padding:12px;text-align:right;">
                          <div style="display:flex;gap:6px;justify-content:flex-end;">
                            <button type="button" class="btn btn-outline" data-action="print-pharmacy-rx" data-rx-id="${esc(r.id)}"
                                    style="font-size:11px;padding:4px 8px;border-radius:6px;">
                              Print
                            </button>
                            ${isPend ? `
                              <button type="button" class="btn btn-primary" data-action="pharmacy-dispense-to-pos" data-rx-id="${esc(r.id)}"
                                      style="font-size:12px;padding:6px 12px;border-radius:6px;font-weight:600;display:inline-flex;align-items:center;gap:4px;">
                                <svg width="12" height="12" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.5"><polyline points="20 6 9 17 4 12"/></svg>
                                Dispense & Bill
                              </button>
                              <button type="button" class="btn btn-outline" data-action="modal-pharmacy-cancel-rx" data-rx-id="${esc(r.id)}"
                                      style="font-size:11px;padding:5px 8px;border-radius:6px;color:#ef4444;border-color:#fecdd3;" title="Cancel Prescription">
                                Cancel
                              </button>
                            ` : (isCancelled ? `
                              <span style="font-size:11px;color:#94a3b8;font-weight:600;">Cancelled</span>
                            ` : `
                              <span style="font-size:12px;color:#059669;font-weight:600;">✓ Completed</span>
                            `)}
                          </div>
                        </td>
                      </tr>
                    `;
                  }).join('')}
                </tbody>
              </table>
            </div>
          `}
        </div>
      </div>
    `;
  }

  // ===========================================================================
  // 4. MEDICINE SALES & BILLING (Point-of-Sale POS & Due Balance Payments)
  // ===========================================================================
  function viewPharmacySales() {
    const medList = medicines().filter(m => m.active !== false);
    const ptList = patients();
    const saleList = sales();

    // Calculate totals for active cart
    const subtotalPaise = posCart.reduce((acc, it) => acc + (Number(it.quantity || 0) * Number(it.unit_price_paise || 0)), 0);
    const discountPaise = toPaise(posDiscountInr);
    const totalPaise = Math.max(0, subtotalPaise - discountPaise);

    // Calculate amount received & balance due
    const receivedPaise = posAmountReceivedInr !== null ? toPaise(posAmountReceivedInr) : totalPaise;
    const balanceDuePaise = Math.max(0, totalPaise - receivedPaise);
    const changeReturnPaise = Math.max(0, receivedPaise - totalPaise);

    // Filter available medicines for live picker
    let availableMeds = medList;
    if (posMedSearch.trim()) {
      const q = posMedSearch.trim().toLowerCase();
      availableMeds = availableMeds.filter(m => 
        (m.name || '').toLowerCase().includes(q) ||
        (m.category || '').toLowerCase().includes(q) ||
        (m.batch_number || '').toLowerCase().includes(q)
      );
    }

    // Pending prescriptions for selected patient if any
    const patientPendingRx = posPatientId ? prescriptions().filter(r => r.patient_id === posPatientId && (r.status === 'Pending' || r.status === 'Partially Dispensed')) : [];

    // Pending Bills calculation
    const pendingSales = saleList.filter(s => (s.payment_status === 'Partially Paid' || s.payment_status === 'Due') && Number(s.balance_due || 0) > 0);

    return `
      <div class="pharmacy-container" style="padding:4px 0 24px 0;">
        <div style="display:flex;justify-content:space-between;align-items:center;margin-bottom:16px;flex-wrap:wrap;gap:12px;">
          <div>
            <h1 style="margin:0;font-size:24px;font-weight:700;color:#0f172a;">Medicine Sales & Point of Sale (POS)</h1>
            <p style="margin:4px 0 0 0;font-size:13px;color:#64748b;">Instant billing, patient ledger sync, inventory deduction, partial dues & professional receipt printing</p>
          </div>
          ${posCart.length > 0 && posTab === 'newSale' ? `
            <button type="button" class="btn btn-outline" data-action="pharmacy-clear-cart" style="font-size:12px;color:#ef4444;border-color:#fecdd3;">
              Clear Cart
            </button>
          ` : ''}
        </div>

        <!-- 3 POS Tabs: New Sale, Sales History, Pending Bills -->
        <div style="display:flex;gap:8px;margin-bottom:16px;border-bottom:1px solid #e2e8f0;padding-bottom:10px;">
          <button type="button" class="btn ${posTab === 'newSale' ? 'btn-primary' : 'btn-outline'}" 
                  data-action="pos-set-tab" data-tab="newSale"
                  style="font-size:13px;padding:6px 14px;border-radius:8px;font-weight:600;">
            1. New Sale & Billing
          </button>
          <button type="button" class="btn ${posTab === 'history' ? 'btn-primary' : 'btn-outline'}" 
                  data-action="pos-set-tab" data-tab="history"
                  style="font-size:13px;padding:6px 14px;border-radius:8px;font-weight:600;">
            2. Sales History (${saleList.length})
          </button>
          <button type="button" class="btn ${posTab === 'pending' ? 'btn-primary' : 'btn-outline'}" 
                  data-action="pos-set-tab" data-tab="pending"
                  style="font-size:13px;padding:6px 14px;border-radius:8px;font-weight:600;display:flex;align-items:center;gap:6px;">
            3. Pending Bills & Dues
            ${pendingSales.length > 0 ? `<span style="background:${posTab === 'pending' ? 'rgba(255,255,255,0.3)' : '#ef4444'};color:#fff;font-size:10px;font-weight:700;padding:1px 6px;border-radius:999px;">${pendingSales.length}</span>` : ''}
          </button>
        </div>

        ${posTab === 'newSale' ? `
          <div style="display:grid;grid-template-columns:1.2fr 0.8fr;gap:20px;align-items:start;">
            <!-- Left Column: Customer details & Medicine selection -->
            <div style="display:flex;flex-direction:column;gap:16px;">
              <!-- Customer Selector Card -->
              <div class="card" style="background:#fff;border-radius:12px;border:1px solid #e2e8f0;padding:16px;">
                <h3 style="margin:0 0 12px 0;font-size:15px;font-weight:700;color:#0f172a;display:flex;align-items:center;gap:6px;">
                  <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="#059669" stroke-width="2"><path d="M20 21v-2a4 4 0 0 0-4-4H8a4 4 0 0 0-4 4v2"/><circle cx="12" cy="7" r="4"/></svg>
                  1. Customer & Patient Selection
                </h3>

                <div style="display:flex;gap:16px;margin-bottom:14px;">
                  <label style="display:flex;align-items:center;gap:6px;font-size:13px;font-weight:600;cursor:pointer;">
                    <input type="radio" name="pos_customer_type" value="Patient" ${posCustomerType === 'Patient' ? 'checked' : ''} data-action="pos-toggle-customer-type">
                    Hospital Patient
                  </label>
                  <label style="display:flex;align-items:center;gap:6px;font-size:13px;font-weight:600;cursor:pointer;">
                    <input type="radio" name="pos_customer_type" value="Walk-in" ${posCustomerType === 'Walk-in' ? 'checked' : ''} data-action="pos-toggle-customer-type">
                    Walk-in Customer
                  </label>
                </div>

                ${posCustomerType === 'Patient' ? `
                  <div>
                    <label style="display:block;font-size:12px;font-weight:600;color:#475569;margin-bottom:4px;">Select Registered Patient *</label>
                    <select id="pos-patient-select" style="width:100%;padding:9px 12px;font-size:13px;border:1px solid #cbd5e1;border-radius:8px;background:#fff;" data-action="pos-change-patient">
                      <option value="">-- Choose Patient --</option>
                      ${ptList.map(p => `
                        <option value="${esc(p.id)}" ${posPatientId === p.id ? 'selected' : ''}>
                          ${esc(p.patient_code || p.data?.patient_id || 'ID')}: ${esc(p.data?.name || p.name || 'Patient')} (Ph: ${esc(p.data?.phone || p.phone || '—')})
                        </option>
                      `).join('')}
                    </select>

                    ${posPatientId ? `
                      <div style="margin-top:10px;padding:10px 12px;border-radius:8px;background:#f8fafc;border:1px solid #e2e8f0;font-size:12px;display:flex;justify-content:space-between;align-items:center;">
                        <div>
                          <strong>Selected:</strong> ${esc(posCustomerName)} (Ph: ${esc(posCustomerPhone || 'N/A')})
                        </div>
                        ${patientPendingRx.length > 0 ? `
                          <button type="button" class="btn btn-primary" data-action="pos-load-patient-rx" data-rx-id="${esc(patientPendingRx[0].id)}"
                                  style="font-size:11px;padding:4px 8px;border-radius:6px;font-weight:600;">
                            + Load Prescribed Items (${patientPendingRx.length})
                          </button>
                        ` : ''}
                      </div>
                    ` : ''}
                  </div>
                ` : `
                  <div style="display:grid;grid-template-columns:1fr 1fr;gap:12px;">
                    <div>
                      <label style="display:block;font-size:12px;font-weight:600;color:#475569;margin-bottom:4px;">Customer Full Name *</label>
                      <input type="text" id="pos-walkin-name" placeholder="Enter customer name" value="${esc(posCustomerName)}" 
                             style="width:100%;padding:8px 12px;font-size:13px;border:1px solid #cbd5e1;border-radius:8px;">
                    </div>
                    <div>
                      <label style="display:block;font-size:12px;font-weight:600;color:#475569;margin-bottom:4px;">Contact Phone Number</label>
                      <input type="text" id="pos-walkin-phone" placeholder="Enter contact phone" value="${esc(posCustomerPhone)}" 
                             style="width:100%;padding:8px 12px;font-size:13px;border:1px solid #cbd5e1;border-radius:8px;">
                    </div>
                  </div>
                `}
              </div>

              <!-- Medicine Picker Card -->
              <div class="card" style="background:#fff;border-radius:12px;border:1px solid #e2e8f0;padding:16px;">
                <h3 style="margin:0 0 12px 0;font-size:15px;font-weight:700;color:#0f172a;display:flex;align-items:center;gap:6px;">
                  <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="#059669" stroke-width="2"><path d="M10.5 20.5l10-10a4.95 4.95 0 1 0-7-7l-10 10a4.95 4.95 0 1 0 7 7Z"/><path d="m8.5 8.5 7 7"/></svg>
                  2. Search & Add Medicines
                </h3>

                <div style="position:relative;margin-bottom:12px;">
                  <svg width="15" height="15" viewBox="0 0 24 24" fill="none" stroke="#94a3b8" stroke-width="2" style="position:absolute;left:10px;top:10px;"><circle cx="11" cy="11" r="8"/><line x1="21" y1="21" x2="16.65" y2="16.65"/></svg>
                  <input type="text" id="pos-med-search" placeholder="Search medicine name, batch, category..." 
                         value="${esc(posMedSearch)}" 
                         style="padding:8px 12px 8px 32px;font-size:13px;border:1px solid #cbd5e1;border-radius:8px;width:100%;">
                </div>

                <!-- Available Medicines Quick Grid -->
                <div style="max-height:260px;overflow-y:auto;border:1px solid #e2e8f0;border-radius:8px;">
                  ${availableMeds.length === 0 ? `
                    <div style="padding:24px;text-align:center;color:#94a3b8;font-size:13px;">No medicines available.</div>
                  ` : `
                    <table style="width:100%;font-size:12px;border-collapse:collapse;">
                      <thead style="background:#f8fafc;color:#64748b;text-align:left;position:sticky;top:0;">
                        <tr>
                          <th style="padding:6px 10px;">Medicine</th>
                          <th style="padding:6px 10px;">Batch</th>
                          <th style="padding:6px 10px;">Stock</th>
                          <th style="padding:6px 10px;">Price</th>
                          <th style="padding:6px 10px;text-align:right;">Action</th>
                        </tr>
                      </thead>
                      <tbody>
                        ${availableMeds.map(m => {
                          const expired = isExpired(m.expiry_date);
                          const outOfStock = Number(m.quantity || 0) <= 0;
                          const disabled = expired || outOfStock;
                          return `
                            <tr style="border-top:1px solid #f1f5f9;background:${expired ? '#fff1f2' : (outOfStock ? '#f8fafc' : 'transparent')};">
                              <td style="padding:8px 10px;">
                                <div style="font-weight:600;color:${disabled ? '#94a3b8' : '#0f172a'};">${esc(m.name)}</div>
                                <span style="font-size:10px;color:#64748b;">${esc(m.category)}</span>
                              </td>
                              <td style="padding:8px 10px;font-family:monospace;color:#64748b;">${esc(m.batch_number || '—')}</td>
                              <td style="padding:8px 10px;">
                                ${expired ? `<span style="color:#e11d48;font-weight:700;">EXPIRED</span>` : 
                                  (outOfStock ? `<span style="color:#94a3b8;">0 Units</span>` : 
                                  `<span style="color:#059669;font-weight:700;">${m.quantity} in stock</span>`)}
                              </td>
                              <td style="padding:8px 10px;font-weight:600;color:#0f172a;">${money(m.selling_price)}</td>
                              <td style="padding:8px 10px;text-align:right;">
                                <button type="button" class="btn ${disabled ? 'btn-outline' : 'btn-primary'}" 
                                        data-action="pos-add-to-cart" data-med-id="${esc(m.id)}" ${disabled ? 'disabled' : ''}
                                        style="font-size:11px;padding:3px 8px;border-radius:4px;">
                                  ${disabled ? (expired ? 'Expired' : 'No Stock') : '+ Add'}
                                </button>
                              </td>
                            </tr>
                          `;
                        }).join('')}
                      </tbody>
                    </table>
                  `}
                </div>
              </div>
            </div>

            <!-- Right Column: Current Bill / Cart -->
            <div class="card" style="background:#fff;border-radius:12px;border:1px solid #e2e8f0;padding:18px;">
              <div style="display:flex;justify-content:space-between;align-items:center;margin-bottom:12px;border-bottom:1px solid #e2e8f0;padding-bottom:10px;">
                <h3 style="margin:0;font-size:16px;font-weight:700;color:#0f172a;display:flex;align-items:center;gap:6px;">
                  <svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="#059669" stroke-width="2"><rect x="1" y="4" width="22" height="16" rx="2"/><line x1="1" y1="10" x2="23" y2="10"/></svg>
                  Current Bill (${posCart.length} Items)
                </h3>
                ${posPrescriptionId ? `
                  <span class="badge" style="background:#ecfdf5;color:#059669;font-size:11px;padding:2px 6px;border-radius:4px;font-weight:700;">
                    Rx Linked
                  </span>
                ` : ''}
              </div>

              <!-- Cart items table -->
              ${posCart.length === 0 ? `
                <div style="text-align:center;padding:40px 16px;color:#94a3b8;font-size:13px;">
                  <svg width="36" height="36" viewBox="0 0 24 24" fill="none" stroke="#cbd5e1" stroke-width="1.5" style="margin:0 auto 8px auto;display:block;"><circle cx="9" cy="21" r="1"/><circle cx="20" cy="21" r="1"/><path d="M1 1h4l2.68 13.39a2 2 0 0 0 2 1.61h9.72a2 2 0 0 0 2-1.61L23 6H6"/></svg>
                  Your bill is currently empty.<br>Add medicines from the left to start billing.
                </div>
              ` : `
                <div style="max-height:200px;overflow-y:auto;margin-bottom:14px;border-bottom:1px solid #f1f5f9;">
                  <table style="width:100%;font-size:12px;border-collapse:collapse;">
                    <thead style="color:#64748b;text-align:left;">
                      <tr style="border-bottom:1px solid #e2e8f0;">
                        <th style="padding:6px 4px;">Item</th>
                        <th style="padding:6px 4px;text-align:center;">Qty</th>
                        <th style="padding:6px 4px;text-align:right;">Rate</th>
                        <th style="padding:6px 4px;text-align:right;">Amount</th>
                        <th style="padding:6px 4px;text-align:center;"></th>
                      </tr>
                    </thead>
                    <tbody>
                      ${posCart.map((it, idx) => `
                        <tr style="border-bottom:1px solid #f8fafc;">
                          <td style="padding:8px 4px;">
                            <div style="font-weight:600;color:#0f172a;">${esc(it.name)}</div>
                            <span style="font-size:10px;color:#64748b;">Batch: ${esc(it.batch_number)} • Max: ${it.available_qty}</span>
                          </td>
                          <td style="padding:8px 4px;text-align:center;">
                            <div style="display:inline-flex;align-items:center;border:1px solid #cbd5e1;border-radius:6px;overflow:hidden;">
                              <button type="button" data-action="pos-cart-qty-delta" data-index="${idx}" data-delta="-1" 
                                      style="border:none;background:#f8fafc;padding:3px 6px;cursor:pointer;font-weight:700;">-</button>
                              <input type="number" min="1" max="${it.available_qty}" value="${it.quantity}" data-action="pos-cart-qty-change" data-index="${idx}"
                                     style="width:40px;border:none;text-align:center;font-size:12px;font-weight:600;padding:2px 0;">
                              <button type="button" data-action="pos-cart-qty-delta" data-index="${idx}" data-delta="1" 
                                      style="border:none;background:#f8fafc;padding:3px 6px;cursor:pointer;font-weight:700;">+</button>
                            </div>
                          </td>
                          <td style="padding:8px 4px;text-align:right;color:#475569;">${money(it.unit_price_paise)}</td>
                          <td style="padding:8px 4px;text-align:right;font-weight:700;color:#0f172a;">
                            ${money(it.quantity * it.unit_price_paise)}
                          </td>
                          <td style="padding:8px 4px;text-align:center;">
                            <button type="button" data-action="pos-cart-remove" data-index="${idx}" 
                                    style="border:none;background:none;color:#ef4444;cursor:pointer;padding:2px;" title="Remove">
                              <svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><polyline points="3 6 5 6 21 6"/><path d="M19 6v14a2 2 0 0 1-2 2H7a2 2 0 0 1-2-2V6m3 0V4a2 2 0 0 1 2-2h4a2 2 0 0 1 2 2v2"/></svg>
                            </button>
                          </td>
                        </tr>
                      `).join('')}
                    </tbody>
                  </table>
                </div>

                <!-- Price Breakdown -->
                <div style="display:flex;flex-direction:column;gap:8px;font-size:13px;margin-bottom:14px;background:#f8fafc;padding:12px;border-radius:8px;border:1px solid #e2e8f0;">
                  <div style="display:flex;justify-content:space-between;color:#64748b;">
                    <span>Subtotal:</span>
                    <span style="font-weight:600;color:#0f172a;">${money(subtotalPaise)}</span>
                  </div>
                  <div style="display:flex;justify-content:space-between;align-items:center;">
                    <span style="color:#64748b;">Discount (₹):</span>
                    <input type="number" id="pos-discount-input" min="0" value="${posDiscountInr}" 
                           style="width:90px;text-align:right;padding:4px 8px;font-size:13px;border:1px solid #cbd5e1;border-radius:6px;background:#fff;">
                  </div>
                  <div style="display:flex;justify-content:space-between;border-top:1.5px solid #e2e8f0;padding-top:8px;font-size:15px;">
                    <span style="font-weight:700;color:#0f172a;">Net Total Payable:</span>
                    <span style="font-weight:800;color:#059669;font-size:17px;">${money(totalPaise)}</span>
                  </div>

                  <!-- Amount Received & Balance Due -->
                  <div style="display:flex;justify-content:space-between;align-items:center;border-top:1px dashed #cbd5e1;padding-top:8px;">
                    <span style="font-weight:600;color:#334155;">Amount Received (₹):</span>
                    <input type="number" id="pos-amount-received-input" min="0" step="0.01" 
                           value="${posAmountReceivedInr !== null ? posAmountReceivedInr : fromPaise(totalPaise)}" 
                           style="width:110px;text-align:right;padding:4px 8px;font-size:13px;border:1px solid #cbd5e1;border-radius:6px;background:#fff;font-weight:700;">
                  </div>

                  <div style="display:flex;justify-content:space-between;font-size:12px;">
                    <span style="color:${balanceDuePaise > 0 ? '#dc2626' : '#64748b'};font-weight:${balanceDuePaise > 0 ? '700' : '400'};">
                      Balance Due:
                    </span>
                    <span style="color:${balanceDuePaise > 0 ? '#dc2626' : '#64748b'};font-weight:700;">
                      ${money(balanceDuePaise)}
                    </span>
                  </div>

                  ${changeReturnPaise > 0 ? `
                    <div style="display:flex;justify-content:space-between;font-size:12px;color:#059669;">
                      <span>Change to Return:</span>
                      <span style="font-weight:700;">${money(changeReturnPaise)}</span>
                    </div>
                  ` : ''}
                </div>

                <!-- Payment Method Selector -->
                <div style="margin-bottom:12px;">
                  <label style="display:block;font-size:12px;font-weight:700;color:#475569;margin-bottom:6px;">Payment Method *</label>
                  <div style="display:grid;grid-template-columns:repeat(3, 1fr);gap:8px;">
                    ${['Cash', 'UPI', 'Card'].map(m => `
                      <button type="button" class="btn ${posPaymentMethod === m ? 'btn-primary' : 'btn-outline'}" 
                              data-action="pos-select-pay-method" data-method="${m}"
                              style="padding:6px 0;font-size:12px;font-weight:600;text-align:center;border-radius:6px;">
                        ${m}
                      </button>
                    `).join('')}
                  </div>
                </div>

                <!-- Remarks -->
                <div style="margin-bottom:14px;">
                  <label style="display:block;font-size:11px;font-weight:600;color:#64748b;margin-bottom:4px;">Billing Notes / Prescription Ref</label>
                  <input type="text" id="pos-billing-notes" placeholder="Optional notes" value="${esc(posNotes)}" 
                         style="width:100%;padding:6px 10px;font-size:12px;border:1px solid #cbd5e1;border-radius:6px;">
                </div>

                <div style="display:flex;gap:8px;">
                  <button type="button" class="btn btn-outline" data-action="pharmacy-clear-cart" style="flex:1;padding:10px;font-size:13px;border-radius:8px;">
                    Reset
                  </button>
                  <button type="button" class="btn btn-primary" id="btn-complete-sale" data-action="pos-checkout"
                          style="flex:2;padding:10px;font-size:13px;font-weight:700;border-radius:8px;display:flex;align-items:center;justify-content:center;gap:6px;">
                    <svg width="15" height="15" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.5"><polyline points="20 6 9 17 4 12"/></svg>
                    Complete & Print (${money(receivedPaise)})
                  </button>
                </div>
              `}
            </div>
          </div>
        ` : ''}

        ${posTab === 'history' ? `
          <!-- Sales History Tab -->
          <div class="card" style="background:#fff;border-radius:12px;border:1px solid #e2e8f0;padding:16px;">
            <div style="display:flex;justify-content:space-between;align-items:center;margin-bottom:14px;flex-wrap:wrap;gap:10px;">
              <div style="position:relative;width:300px;">
                <svg width="15" height="15" viewBox="0 0 24 24" fill="none" stroke="#94a3b8" stroke-width="2" style="position:absolute;left:10px;top:10px;"><circle cx="11" cy="11" r="8"/><line x1="21" y1="21" x2="16.65" y2="16.65"/></svg>
                <input type="text" id="pos-history-search" placeholder="Search bill #, patient, customer..." 
                       value="${esc(posHistorySearch)}" 
                       style="padding:8px 12px 8px 32px;font-size:13px;border:1px solid #cbd5e1;border-radius:8px;width:100%;">
              </div>
              <div style="font-size:13px;color:#64748b;">
                Total <strong>${saleList.length}</strong> transaction(s) recorded
              </div>
            </div>

            ${(() => {
              let filSales = [...saleList];
              if (posHistorySearch.trim()) {
                const q = posHistorySearch.trim().toLowerCase();
                filSales = filSales.filter(s => 
                  (s.bill_number || '').toLowerCase().includes(q) ||
                  (s.customer_name || '').toLowerCase().includes(q) ||
                  (s.customer_phone || '').toLowerCase().includes(q)
                );
              }
              filSales.sort((a, b) => (b.created_at || b.sale_date || '').localeCompare(a.created_at || a.sale_date || ''));

              if (filSales.length === 0) {
                return `<div style="text-align:center;padding:48px 16px;color:#94a3b8;font-size:14px;">No sales transactions matched.</div>`;
              }

              return `
                <div class="table-wrap" style="overflow-x:auto;">
                  <table class="data-table" style="width:100%;font-size:13px;border-collapse:collapse;">
                    <thead>
                      <tr style="border-bottom:2px solid #e2e8f0;text-align:left;color:#475569;font-size:11px;text-transform:uppercase;">
                        <th style="padding:10px;">Bill #</th>
                        <th style="padding:10px;">Date & Time</th>
                        <th style="padding:10px;">Customer / Patient</th>
                        <th style="padding:10px;">Items</th>
                        <th style="padding:10px;">Total</th>
                        <th style="padding:10px;">Paid</th>
                        <th style="padding:10px;">Balance Due</th>
                        <th style="padding:10px;">Status</th>
                        <th style="padding:10px;">Mode</th>
                        <th style="padding:10px;text-align:right;">Receipt</th>
                      </tr>
                    </thead>
                    <tbody>
                      ${filSales.map(sl => {
                        const payStatus = sl.payment_status || (Number(sl.balance_due || 0) > 0 ? 'Partially Paid' : 'Paid');
                        const statusColor = payStatus === 'Paid' ? '#059669' : (payStatus === 'Due' ? '#dc2626' : '#d97706');
                        const statusBg = payStatus === 'Paid' ? '#ecfdf5' : (payStatus === 'Due' ? '#fee2e2' : '#fef3c7');

                        return `
                          <tr style="border-bottom:1px solid #f1f5f9;">
                            <td style="padding:10px;font-weight:700;color:#0f172a;">${esc(sl.bill_number)}</td>
                            <td style="padding:10px;color:#64748b;font-size:12px;">
                              ${esc(sl.sale_date || '')} ${sl.created_at ? esc(sl.created_at.slice(11, 16)) : ''}
                            </td>
                            <td style="padding:10px;">
                              <strong>${esc(sl.customer_name)}</strong>
                              <span style="font-size:11px;color:${sl.patient_id ? '#059669' : '#64748b'};background:${sl.patient_id ? '#ecfdf5' : '#f1f5f9'};padding:1px 6px;border-radius:4px;">
                                ${sl.patient_id ? 'Patient' : 'Walk-in'}
                              </span>
                            </td>
                            <td style="padding:10px;color:#475569;">${(sl.items || []).length} items</td>
                            <td style="padding:10px;font-weight:700;color:#0f172a;">${money(sl.total_amount)}</td>
                            <td style="padding:10px;color:#059669;font-weight:600;">${money(sl.amount_paid != null ? sl.amount_paid : sl.total_amount)}</td>
                            <td style="padding:10px;color:${Number(sl.balance_due || 0) > 0 ? '#dc2626' : '#64748b'};font-weight:700;">
                              ${money(sl.balance_due || 0)}
                            </td>
                            <td style="padding:10px;">
                              <span class="badge" style="font-size:10px;font-weight:700;padding:2px 6px;border-radius:4px;background:${statusBg};color:${statusColor};">
                                ${esc(payStatus)}
                              </span>
                            </td>
                            <td style="padding:10px;color:#64748b;">${esc(sl.payment_method || 'Cash')}</td>
                            <td style="padding:10px;text-align:right;">
                              <button type="button" class="btn btn-outline" data-action="print-pharmacy-bill" data-sale-id="${esc(sl.id)}" 
                                      style="font-size:11px;padding:3px 8px;border-radius:6px;display:inline-flex;align-items:center;gap:4px;">
                                <svg width="12" height="12" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><polyline points="6 9 6 2 18 2 18 9"/><path d="M6 18H4a2 2 0 0 1-2-2v-5a2 2 0 0 1 2-2h16a2 2 0 0 1 2 2v5a2 2 0 0 1-2 2h-2"/><rect x="6" y="14" width="12" height="8"/></svg>
                                Print
                              </button>
                            </td>
                          </tr>
                        `;
                      }).join('')}
                    </tbody>
                  </table>
                </div>
              `;
            })()}
          </div>
        ` : ''}

        ${posTab === 'pending' ? `
          <!-- Pending Bills Tab -->
          <div class="card" style="background:#fff;border-radius:12px;border:1px solid #e2e8f0;padding:16px;">
            <div style="margin-bottom:14px;">
              <h3 style="margin:0;font-size:16px;font-weight:700;color:#0f172a;">Pending Pharmacy Bills & Balance Collections</h3>
              <p style="margin:2px 0 0 0;font-size:12px;color:#64748b;">Collect balances on partially paid or credit sales without duplicate stock deduction</p>
            </div>

            ${pendingSales.length === 0 ? `
              <div style="text-align:center;padding:48px 16px;color:#059669;font-size:14px;">
                <svg width="36" height="36" viewBox="0 0 24 24" fill="none" stroke="#10b981" stroke-width="2" style="margin:0 auto 8px auto;display:block;"><circle cx="12" cy="12" r="10"/><polyline points="12 6 12 12 14 14"/></svg>
                Great! There are no outstanding or pending pharmacy bills.
              </div>
            ` : `
              <div class="table-wrap" style="overflow-x:auto;">
                <table class="data-table" style="width:100%;font-size:13px;border-collapse:collapse;">
                  <thead>
                    <tr style="border-bottom:2px solid #e2e8f0;text-align:left;color:#475569;font-size:11px;text-transform:uppercase;">
                      <th style="padding:10px;">Bill #</th>
                      <th style="padding:10px;">Date</th>
                      <th style="padding:10px;">Customer / Patient</th>
                      <th style="padding:10px;">Total Amount</th>
                      <th style="padding:10px;">Amount Paid</th>
                      <th style="padding:10px;">Balance Due</th>
                      <th style="padding:10px;">Status</th>
                      <th style="padding:10px;text-align:right;">Action</th>
                    </tr>
                  </thead>
                  <tbody>
                    ${pendingSales.map(sl => `
                      <tr style="border-bottom:1px solid #f1f5f9;background:#fffdf7;">
                        <td style="padding:10px;font-weight:700;color:#0f172a;">${esc(sl.bill_number)}</td>
                        <td style="padding:10px;color:#64748b;">${esc(sl.sale_date)}</td>
                        <td style="padding:10px;">
                          <strong>${esc(sl.customer_name)}</strong>
                          <span style="font-size:11px;color:${sl.patient_id ? '#059669' : '#64748b'};"> (${sl.patient_id ? 'Patient' : 'Walk-in'})</span>
                        </td>
                        <td style="padding:10px;font-weight:700;">${money(sl.total_amount)}</td>
                        <td style="padding:10px;color:#059669;">${money(sl.amount_paid != null ? sl.amount_paid : (sl.total_amount - (sl.balance_due || 0)))}</td>
                        <td style="padding:10px;color:#dc2626;font-weight:800;font-size:14px;">${money(sl.balance_due || 0)}</td>
                        <td style="padding:10px;">
                          <span class="badge" style="background:#fef3c7;color:#d97706;font-size:11px;font-weight:700;padding:2px 6px;border-radius:4px;">
                            ${esc(sl.payment_status || 'Partially Paid')}
                          </span>
                        </td>
                        <td style="padding:10px;text-align:right;">
                          <div style="display:flex;gap:6px;justify-content:flex-end;">
                            <button type="button" class="btn btn-primary" data-action="modal-pharmacy-settle-bill" data-sale-id="${esc(sl.id)}"
                                    style="font-size:12px;padding:5px 12px;border-radius:6px;font-weight:600;">
                              Settle Balance
                            </button>
                            <button type="button" class="btn btn-outline" data-action="print-pharmacy-bill" data-sale-id="${esc(sl.id)}" 
                                    style="font-size:11px;padding:5px 8px;border-radius:6px;">
                              Print
                            </button>
                          </div>
                        </td>
                      </tr>
                    `).join('')}
                  </tbody>
                </table>
              </div>
            `}
          </div>
        ` : ''}
      </div>
    `;
  }

  // ===========================================================================
  // 5. SUPPLIERS & PURCHASES (Inward Entry + Automatic Stock Increment)
  // ===========================================================================
  function viewPharmacySuppliers() {
    const supList = suppliers();
    const purList = purchases();

    return `
      <div class="pharmacy-container" style="padding:4px 0 24px 0;">
        <div style="display:flex;justify-content:space-between;align-items:center;margin-bottom:16px;flex-wrap:wrap;gap:12px;">
          <div>
            <h1 style="margin:0;font-size:24px;font-weight:700;color:#0f172a;">Suppliers & Stock Inward Purchases</h1>
            <p style="margin:4px 0 0 0;font-size:13px;color:#64748b;">Record purchases from pharmaceutical distributors; automatically increments medicine inventory stock</p>
          </div>
          <div style="display:flex;gap:8px;">
            <button type="button" class="btn btn-primary" data-action="modal-pharmacy-record-purchase" style="display:flex;align-items:center;gap:6px;padding:8px 14px;border-radius:8px;font-weight:600;font-size:13px;">
              + Record Purchase Entry
            </button>
            <button type="button" class="btn btn-outline" data-action="modal-pharmacy-add-supplier" style="display:flex;align-items:center;gap:6px;padding:8px 14px;border-radius:8px;font-weight:600;font-size:13px;">
              + Add Supplier
            </button>
          </div>
        </div>

        <!-- Tab switcher -->
        <div style="display:flex;gap:8px;margin-bottom:16px;">
          <button type="button" class="btn ${supplierTab === 'purchases' ? 'btn-primary' : 'btn-outline'}" 
                  data-action="pharmacy-supplier-tab" data-tab="purchases"
                  style="font-size:13px;padding:6px 14px;border-radius:8px;font-weight:600;">
            Purchase Inward Entries (${purList.length})
          </button>
          <button type="button" class="btn ${supplierTab === 'suppliers' ? 'btn-primary' : 'btn-outline'}" 
                  data-action="pharmacy-supplier-tab" data-tab="suppliers"
                  style="font-size:13px;padding:6px 14px;border-radius:8px;font-weight:600;">
            Supplier Directory (${supList.length})
          </button>
        </div>

        ${supplierTab === 'purchases' ? `
          <!-- Purchases Table -->
          <div class="card" style="background:#fff;border-radius:12px;border:1px solid #e2e8f0;padding:16px;">
            <div style="display:flex;justify-content:space-between;align-items:center;margin-bottom:12px;flex-wrap:wrap;gap:8px;">
              <div style="position:relative;width:280px;">
                <svg width="15" height="15" viewBox="0 0 24 24" fill="none" stroke="#94a3b8" stroke-width="2" style="position:absolute;left:10px;top:10px;"><circle cx="11" cy="11" r="8"/><line x1="21" y1="21" x2="16.65" y2="16.65"/></svg>
                <input type="text" id="pharmacy-purchase-search" placeholder="Search purchase #, supplier, med..." 
                       value="${esc(purchaseSearch)}" 
                       style="padding:8px 12px 8px 32px;font-size:13px;border:1px solid #cbd5e1;border-radius:8px;width:100%;">
              </div>
              <div style="font-size:12px;color:#64748b;">
                Every "Received" entry automatically updates medicine stock in inventory.
              </div>
            </div>

            ${(() => {
              let filPur = [...purList];
              if (purchaseSearch.trim()) {
                const q = purchaseSearch.trim().toLowerCase();
                filPur = filPur.filter(p => 
                  (p.purchase_number || '').toLowerCase().includes(q) ||
                  (p.supplier_name || '').toLowerCase().includes(q) ||
                  (p.medicine_name || '').toLowerCase().includes(q) ||
                  (p.batch_number || '').toLowerCase().includes(q)
                );
              }
              filPur.sort((a, b) => (b.purchase_date || '').localeCompare(a.purchase_date || ''));

              if (filPur.length === 0) {
                return `
                  <div style="text-align:center;padding:48px 16px;color:#94a3b8;font-size:14px;">
                    No purchase inward entries recorded yet. Click "+ Record Purchase Entry" to receive new medicine stock.
                  </div>
                `;
              }

              return `
                <div class="table-wrap" style="overflow-x:auto;">
                  <table class="data-table" style="width:100%;font-size:13px;border-collapse:collapse;">
                    <thead>
                      <tr style="border-bottom:2px solid #e2e8f0;text-align:left;color:#475569;font-size:11px;text-transform:uppercase;">
                        <th style="padding:10px 12px;">Purchase #</th>
                        <th style="padding:10px 12px;">Date</th>
                        <th style="padding:10px 12px;">Supplier</th>
                        <th style="padding:10px 12px;">Medicine</th>
                        <th style="padding:10px 12px;">Batch Number</th>
                        <th style="padding:10px 12px;">Expiry</th>
                        <th style="padding:10px 12px;">Inward Qty</th>
                        <th style="padding:10px 12px;">Unit Cost</th>
                        <th style="padding:10px 12px;">Total Cost</th>
                        <th style="padding:10px 12px;">Status</th>
                        <th style="padding:10px 12px;text-align:right;">Actions</th>
                      </tr>
                    </thead>
                    <tbody>
                      ${filPur.map(p => `
                        <tr style="border-bottom:1px solid #f1f5f9;">
                          <td style="padding:12px;font-weight:700;color:#0f172a;font-family:monospace;">${esc(p.purchase_number || 'PO-' + p.id.slice(0, 6))}</td>
                          <td style="padding:12px;color:#64748b;font-size:12px;">${esc(p.purchase_date || '')}</td>
                          <td style="padding:12px;font-weight:600;color:#334155;">${esc(p.supplier_name)}</td>
                          <td style="padding:12px;font-weight:700;color:#059669;">${esc(p.medicine_name)}</td>
                          <td style="padding:12px;font-family:monospace;font-size:12px;">${esc(p.batch_number)}</td>
                          <td style="padding:12px;color:#475569;">${esc(p.expiry_date)}</td>
                          <td style="padding:12px;">
                            <span class="badge" style="background:#ecfdf5;color:#059669;font-weight:800;font-size:12px;padding:3px 8px;border-radius:4px;">
                              +${p.quantity} Units
                            </span>
                          </td>
                          <td style="padding:12px;color:#475569;">${money(p.purchase_price)}</td>
                          <td style="padding:12px;font-weight:700;color:#0f172a;">${money(p.total_amount)}</td>
                          <td style="padding:12px;">
                            <span class="badge" style="background:#ecfdf5;color:#059669;font-size:11px;font-weight:700;padding:2px 6px;border-radius:4px;">
                              ${esc(p.status || 'Received')}
                            </span>
                          </td>
                          <td style="padding:12px;text-align:right;">
                            <button type="button" class="btn btn-outline" data-action="print-pharmacy-purchase" data-pur-id="${esc(p.id)}"
                                    style="font-size:11px;padding:4px 8px;border-radius:6px;display:inline-flex;align-items:center;gap:4px;">
                              <svg width="12" height="12" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><polyline points="6 9 6 2 18 2 18 9"/><path d="M6 18H4a2 2 0 0 1-2-2v-5a2 2 0 0 1 2-2h16a2 2 0 0 1 2 2v5a2 2 0 0 1-2 2h-2"/><rect x="6" y="14" width="12" height="8"/></svg>
                              Voucher
                            </button>
                          </td>
                        </tr>
                      `).join('')}
                    </tbody>
                  </table>
                </div>
              `;
            })()}
          </div>
        ` : `
          <!-- Supplier Directory Table -->
          <div class="card" style="background:#fff;border-radius:12px;border:1px solid #e2e8f0;padding:16px;">
            <div style="display:flex;justify-content:space-between;align-items:center;margin-bottom:12px;">
              <div style="position:relative;width:280px;">
                <svg width="15" height="15" viewBox="0 0 24 24" fill="none" stroke="#94a3b8" stroke-width="2" style="position:absolute;left:10px;top:10px;"><circle cx="11" cy="11" r="8"/><line x1="21" y1="21" x2="16.65" y2="16.65"/></svg>
                <input type="text" id="pharmacy-supplier-search" placeholder="Search supplier name, phone..." 
                       value="${esc(supplierSearch)}" 
                       style="padding:8px 12px 8px 32px;font-size:13px;border:1px solid #cbd5e1;border-radius:8px;width:100%;">
              </div>
            </div>

            ${(() => {
              let filSup = [...supList];
              if (supplierSearch.trim()) {
                const q = supplierSearch.trim().toLowerCase();
                filSup = filSup.filter(s => 
                  (s.name || '').toLowerCase().includes(q) ||
                  (s.phone || '').toLowerCase().includes(q) ||
                  (s.address || '').toLowerCase().includes(q)
                );
              }

              if (filSup.length === 0) {
                return `
                  <div style="text-align:center;padding:48px 16px;color:#94a3b8;font-size:14px;">
                    No suppliers registered. Click "+ Add Supplier" to register distributors.
                  </div>
                `;
              }

              return `
                <div class="table-wrap" style="overflow-x:auto;">
                  <table class="data-table" style="width:100%;font-size:13px;border-collapse:collapse;">
                    <thead>
                      <tr style="border-bottom:2px solid #e2e8f0;text-align:left;color:#475569;font-size:11px;text-transform:uppercase;">
                        <th style="padding:10px 12px;">Supplier Name</th>
                        <th style="padding:10px 12px;">Contact Phone</th>
                        <th style="padding:10px 12px;">Office Address</th>
                        <th style="padding:10px 12px;">Purchases Count</th>
                        <th style="padding:10px 12px;">Status</th>
                        <th style="padding:10px 12px;text-align:right;">Actions</th>
                      </tr>
                    </thead>
                    <tbody>
                      ${filSup.map(s => {
                        const supPurchases = purList.filter(p => p.supplier_id === s.id);
                        return `
                          <tr style="border-bottom:1px solid #f1f5f9;">
                            <td style="padding:12px;font-weight:700;color:#0f172a;font-size:14px;">${esc(s.name)}</td>
                            <td style="padding:12px;color:#334155;">${esc(s.phone || '—')}</td>
                            <td style="padding:12px;color:#475569;">${esc(s.address || '—')}</td>
                            <td style="padding:12px;color:#059669;font-weight:600;">${supPurchases.length} orders</td>
                            <td style="padding:12px;">
                              <span class="badge" style="background:${s.active !== false ? '#ecfdf5' : '#fee2e2'};color:${s.active !== false ? '#059669' : '#dc2626'};font-weight:700;font-size:11px;padding:2px 6px;border-radius:4px;">
                                ${s.active !== false ? 'Active' : 'Inactive'}
                              </span>
                            </td>
                            <td style="padding:12px;text-align:right;">
                              <div style="display:flex;gap:6px;justify-content:flex-end;">
                                <button type="button" class="btn btn-outline" data-action="modal-pharmacy-edit-supplier" data-sup-id="${esc(s.id)}" 
                                        style="font-size:11px;padding:4px 8px;border-radius:6px;">
                                  Edit
                                </button>
                                <button type="button" class="btn btn-outline" data-action="pharmacy-delete-supplier" data-sup-id="${esc(s.id)}" data-sup-name="${esc(s.name)}"
                                        style="font-size:11px;padding:4px 8px;border-radius:6px;color:#ef4444;border-color:#fecdd3;">
                                  Delete
                                </button>
                              </div>
                            </td>
                          </tr>
                        `;
                      }).join('')}
                    </tbody>
                  </table>
                </div>
              `;
            })()}
          </div>
        `}
      </div>
    `;
  }

  // ===========================================================================
  // 6. BASIC REPORTS (Daily Sales, Stock, Low Stock, Expiry, Purchases)
  // ===========================================================================
  function viewPharmacyReports() {
    const medList = medicines().filter(m => m.active !== false);
    const saleList = sales();
    const purList = purchases();

    return `
      <div class="pharmacy-container" style="padding:4px 0 24px 0;">
        <div style="display:flex;justify-content:space-between;align-items:center;margin-bottom:16px;flex-wrap:wrap;gap:12px;">
          <div>
            <h1 style="margin:0;font-size:24px;font-weight:700;color:#0f172a;">Pharmacy Reports & Audits</h1>
            <p style="margin:4px 0 0 0;font-size:13px;color:#64748b;">Daily sales, comprehensive stock valuation, low stock replenishment, expiry inspection and supplier purchase expenditure</p>
          </div>
          <div style="display:flex;gap:8px;">
            <button type="button" class="btn btn-outline" data-action="pharmacy-export-report-csv" 
                    style="display:flex;align-items:center;gap:6px;padding:8px 14px;border-radius:8px;font-weight:600;font-size:13px;">
              <svg width="15" height="15" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><path d="M21 15v4a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2v-4"/><polyline points="7 10 12 15 17 10"/><line x1="12" y1="15" x2="12" y2="3"/></svg>
              Export CSV
            </button>
            <button type="button" class="btn btn-primary" data-action="pharmacy-print-current-report" 
                    style="display:flex;align-items:center;gap:6px;padding:8px 14px;border-radius:8px;font-weight:600;font-size:13px;">
              <svg width="15" height="15" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><polyline points="6 9 6 2 18 2 18 9"/><path d="M6 18H4a2 2 0 0 1-2-2v-5a2 2 0 0 1 2-2h16a2 2 0 0 1 2 2v5a2 2 0 0 1-2 2h-2"/><rect x="6" y="14" width="12" height="8"/></svg>
              Print Report
            </button>
          </div>
        </div>

        <!-- Report Tabs -->
        <div style="display:flex;gap:8px;margin-bottom:16px;flex-wrap:wrap;">
          <button type="button" class="btn ${reportTab === 'dailySales' ? 'btn-primary' : 'btn-outline'}" 
                  data-action="pharmacy-report-tab" data-tab="dailySales"
                  style="font-size:13px;padding:8px 14px;border-radius:8px;font-weight:600;">
            1. Daily Sales Report
          </button>
          <button type="button" class="btn ${reportTab === 'stock' ? 'btn-primary' : 'btn-outline'}" 
                  data-action="pharmacy-report-tab" data-tab="stock"
                  style="font-size:13px;padding:8px 14px;border-radius:8px;font-weight:600;">
            2. Medicine Stock Report
          </button>
          <button type="button" class="btn ${reportTab === 'lowStock' ? 'btn-primary' : 'btn-outline'}" 
                  data-action="pharmacy-report-tab" data-tab="lowStock"
                  style="font-size:13px;padding:8px 14px;border-radius:8px;font-weight:600;">
            3. Low Stock Report
          </button>
          <button type="button" class="btn ${reportTab === 'expiry' ? 'btn-primary' : 'btn-outline'}" 
                  data-action="pharmacy-report-tab" data-tab="expiry"
                  style="font-size:13px;padding:8px 14px;border-radius:8px;font-weight:600;">
            4. Expiry Report
          </button>
          <button type="button" class="btn ${reportTab === 'purchases' ? 'btn-primary' : 'btn-outline'}" 
                  data-action="pharmacy-report-tab" data-tab="purchases"
                  style="font-size:13px;padding:8px 14px;border-radius:8px;font-weight:600;">
            5. Purchase Report
          </button>
        </div>

        ${renderSelectedReportContent(reportTab, medList, saleList, purList)}
      </div>
    `;
  }

  function renderSelectedReportContent(tab, medList, saleList, purList) {
    if (tab === 'dailySales') {
      let filteredSales = saleList.filter(s => {
        const d = s.sale_date || (s.created_at || '').slice(0, 10);
        return d >= reportStartDate && d <= reportEndDate;
      });

      if (reportSearch.trim()) {
        const q = reportSearch.trim().toLowerCase();
        filteredSales = filteredSales.filter(s => 
          (s.bill_number || '').toLowerCase().includes(q) ||
          (s.customer_name || '').toLowerCase().includes(q)
        );
      }

      const totalRevenue = filteredSales.reduce((acc, s) => acc + Number(s.total_amount || 0), 0);
      const totalDiscount = filteredSales.reduce((acc, s) => acc + Number(s.discount || 0), 0);
      const cashSales = filteredSales.filter(s => (s.payment_method || 'Cash') === 'Cash').reduce((acc, s) => acc + Number(s.total_amount || 0), 0);
      const upiSales = filteredSales.filter(s => s.payment_method === 'UPI').reduce((acc, s) => acc + Number(s.total_amount || 0), 0);
      const cardSales = filteredSales.filter(s => s.payment_method === 'Card').reduce((acc, s) => acc + Number(s.total_amount || 0), 0);

      return `
        <div>
          <!-- Date Filter Card -->
          <div class="card" style="background:#fff;border-radius:12px;border:1px solid #e2e8f0;padding:16px;margin-bottom:16px;">
            <div style="display:flex;gap:12px;align-items:center;flex-wrap:wrap;justify-content:space-between;">
              <div style="display:flex;gap:12px;align-items:center;flex-wrap:wrap;">
                <div>
                  <label style="font-size:11px;font-weight:700;color:#64748b;display:block;margin-bottom:4px;">From Date</label>
                  <input type="date" id="report-start-date" value="${reportStartDate}" style="padding:6px 10px;font-size:13px;border:1px solid #cbd5e1;border-radius:6px;">
                </div>
                <div>
                  <label style="font-size:11px;font-weight:700;color:#64748b;display:block;margin-bottom:4px;">To Date</label>
                  <input type="date" id="report-end-date" value="${reportEndDate}" style="padding:6px 10px;font-size:13px;border:1px solid #cbd5e1;border-radius:6px;">
                </div>
                <div style="align-self:flex-end;">
                  <button type="button" class="btn btn-outline" data-action="report-set-preset" data-preset="today" style="font-size:12px;padding:6px 10px;">Today</button>
                  <button type="button" class="btn btn-outline" data-action="report-set-preset" data-preset="week" style="font-size:12px;padding:6px 10px;">Last 7 Days</button>
                  <button type="button" class="btn btn-outline" data-action="report-set-preset" data-preset="month" style="font-size:12px;padding:6px 10px;">This Month</button>
                </div>
              </div>
              <div>
                <input type="text" id="report-live-search" placeholder="Search bill or customer..." value="${esc(reportSearch)}"
                       style="padding:6px 10px;font-size:13px;border:1px solid #cbd5e1;border-radius:6px;width:200px;">
              </div>
            </div>
          </div>

          <!-- Sales Metric Cards -->
          <div style="display:grid;grid-template-columns:repeat(auto-fit, minmax(200px, 1fr));gap:14px;margin-bottom:16px;">
            <div class="card" style="background:#fff;border:1px solid #e2e8f0;border-radius:10px;padding:14px;">
              <span style="font-size:11px;font-weight:700;color:#64748b;text-transform:uppercase;">Total Period Sales</span>
              <div style="font-size:22px;font-weight:800;color:#059669;margin-top:4px;">${money(totalRevenue)}</div>
              <span style="font-size:11px;color:#64748b;">${filteredSales.length} total bills</span>
            </div>
            <div class="card" style="background:#fff;border:1px solid #e2e8f0;border-radius:10px;padding:14px;">
              <span style="font-size:11px;font-weight:700;color:#64748b;text-transform:uppercase;">Cash Collections</span>
              <div style="font-size:22px;font-weight:800;color:#0f172a;margin-top:4px;">${money(cashSales)}</div>
            </div>
            <div class="card" style="background:#fff;border:1px solid #e2e8f0;border-radius:10px;padding:14px;">
              <span style="font-size:11px;font-weight:700;color:#64748b;text-transform:uppercase;">UPI Receipts</span>
              <div style="font-size:22px;font-weight:800;color:#0f172a;margin-top:4px;">${money(upiSales)}</div>
            </div>
            <div class="card" style="background:#fff;border:1px solid #e2e8f0;border-radius:10px;padding:14px;">
              <span style="font-size:11px;font-weight:700;color:#64748b;text-transform:uppercase;">Card Receipts</span>
              <div style="font-size:22px;font-weight:800;color:#0f172a;margin-top:4px;">${money(cardSales)}</div>
            </div>
          </div>

          <!-- Sales Table -->
          <div class="card" style="background:#fff;border-radius:12px;border:1px solid #e2e8f0;padding:16px;">
            <table class="data-table" style="width:100%;font-size:13px;border-collapse:collapse;">
              <thead>
                <tr style="border-bottom:2px solid #e2e8f0;text-align:left;color:#475569;font-size:11px;text-transform:uppercase;">
                  <th style="padding:10px;">Bill #</th>
                  <th style="padding:10px;">Date</th>
                  <th style="padding:10px;">Customer / Patient</th>
                  <th style="padding:10px;">Payment Mode</th>
                  <th style="padding:10px;">Subtotal</th>
                  <th style="padding:10px;">Discount</th>
                  <th style="padding:10px;">Net Amount</th>
                </tr>
              </thead>
              <tbody>
                ${filteredSales.map(sl => `
                  <tr style="border-bottom:1px solid #f1f5f9;">
                    <td style="padding:10px;font-weight:700;">${esc(sl.bill_number)}</td>
                    <td style="padding:10px;color:#64748b;">${esc(sl.sale_date)}</td>
                    <td style="padding:10px;">
                      <strong>${esc(sl.customer_name)}</strong>
                      <span style="font-size:11px;color:#64748b;"> (${sl.patient_id ? 'Patient' : 'Walk-in'})</span>
                    </td>
                    <td style="padding:10px;">${esc(sl.payment_method)}</td>
                    <td style="padding:10px;color:#475569;">${money(sl.subtotal)}</td>
                    <td style="padding:10px;color:#e11d48;">${money(sl.discount)}</td>
                    <td style="padding:10px;font-weight:700;color:#059669;">${money(sl.total_amount)}</td>
                  </tr>
                `).join('')}
              </tbody>
            </table>
          </div>
        </div>
      `;
    }

    if (tab === 'stock') {
      let filteredMeds = [...medList];
      if (reportSearch.trim()) {
        const q = reportSearch.trim().toLowerCase();
        filteredMeds = filteredMeds.filter(m => 
          (m.name || '').toLowerCase().includes(q) ||
          (m.batch_number || '').toLowerCase().includes(q)
        );
      }

      const totalValuation = filteredMeds.reduce((acc, m) => acc + (Number(m.quantity || 0) * Number(m.purchase_price || 0)), 0);
      const totalUnits = filteredMeds.reduce((acc, m) => acc + Number(m.quantity || 0), 0);

      return `
        <div>
          <div class="card" style="background:#fff;border-radius:12px;border:1px solid #e2e8f0;padding:16px;margin-bottom:16px;display:flex;justify-content:space-between;align-items:center;flex-wrap:wrap;gap:12px;">
            <div>
              <span style="font-size:12px;font-weight:700;color:#64748b;text-transform:uppercase;">Total Inventory Value (Cost)</span>
              <div style="font-size:24px;font-weight:800;color:#0f172a;margin-top:2px;">${money(totalValuation)}</div>
            </div>
            <div>
              <span style="font-size:12px;font-weight:700;color:#64748b;text-transform:uppercase;">Total Stock Units</span>
              <div style="font-size:24px;font-weight:800;color:#059669;margin-top:2px;">${totalUnits.toLocaleString('en-IN')} units</div>
            </div>
            <div>
              <input type="text" id="report-live-search" placeholder="Search medicine, batch..." value="${esc(reportSearch)}"
                     style="padding:6px 10px;font-size:13px;border:1px solid #cbd5e1;border-radius:6px;width:200px;">
            </div>
          </div>

          <div class="card" style="background:#fff;border-radius:12px;border:1px solid #e2e8f0;padding:16px;">
            <table class="data-table" style="width:100%;font-size:13px;border-collapse:collapse;">
              <thead>
                <tr style="border-bottom:2px solid #e2e8f0;text-align:left;color:#475569;font-size:11px;text-transform:uppercase;">
                  <th style="padding:10px;">Medicine Name</th>
                  <th style="padding:10px;">Category</th>
                  <th style="padding:10px;">Batch</th>
                  <th style="padding:10px;">Expiry</th>
                  <th style="padding:10px;">Qty on Hand</th>
                  <th style="padding:10px;">Unit Purchase Price</th>
                  <th style="padding:10px;">Selling Price</th>
                  <th style="padding:10px;">Stock Valuation</th>
                </tr>
              </thead>
              <tbody>
                ${filteredMeds.map(m => `
                  <tr style="border-bottom:1px solid #f1f5f9;">
                    <td style="padding:10px;font-weight:700;color:#0f172a;">${esc(m.name)}</td>
                    <td style="padding:10px;">${esc(m.category)}</td>
                    <td style="padding:10px;font-family:monospace;">${esc(m.batch_number)}</td>
                    <td style="padding:10px;">${esc(m.expiry_date)}</td>
                    <td style="padding:10px;font-weight:700;color:#059669;">${m.quantity}</td>
                    <td style="padding:10px;color:#475569;">${money(m.purchase_price)}</td>
                    <td style="padding:10px;color:#475569;">${money(m.selling_price)}</td>
                    <td style="padding:10px;font-weight:700;color:#0f172a;">${money(Number(m.quantity || 0) * Number(m.purchase_price || 0))}</td>
                  </tr>
                `).join('')}
              </tbody>
            </table>
          </div>
        </div>
      `;
    }

    if (tab === 'lowStock') {
      let lowList = medList.filter(m => isLowStock(m));
      if (reportSearch.trim()) {
        const q = reportSearch.trim().toLowerCase();
        lowList = lowList.filter(m => (m.name || '').toLowerCase().includes(q) || (m.batch_number || '').toLowerCase().includes(q));
      }

      return `
        <div>
          <div class="card" style="background:#fff;border-radius:12px;border:1px solid #fde68a;padding:16px;margin-bottom:16px;background:#fffbeb;display:flex;justify-content:space-between;align-items:center;flex-wrap:wrap;gap:12px;">
            <div>
              <div style="font-weight:700;color:#92400e;font-size:15px;margin-bottom:4px;">
                ⚠️ Low Stock Reorder Advice (${lowList.length} items flagged)
              </div>
              <p style="margin:0;font-size:13px;color:#b45309;">These medicines have fallen to or below their alert threshold and need replenishment.</p>
            </div>
            <div>
              <input type="text" id="report-live-search" placeholder="Search low stock med..." value="${esc(reportSearch)}"
                     style="padding:6px 10px;font-size:13px;border:1px solid #cbd5e1;border-radius:6px;width:200px;background:#fff;">
            </div>
          </div>

          <div class="card" style="background:#fff;border-radius:12px;border:1px solid #e2e8f0;padding:16px;">
            <table class="data-table" style="width:100%;font-size:13px;border-collapse:collapse;">
              <thead>
                <tr style="border-bottom:2px solid #e2e8f0;text-align:left;color:#475569;font-size:11px;text-transform:uppercase;">
                  <th style="padding:10px;">Medicine Name</th>
                  <th style="padding:10px;">Category</th>
                  <th style="padding:10px;">Batch</th>
                  <th style="padding:10px;">Current Stock</th>
                  <th style="padding:10px;">Alert Threshold</th>
                  <th style="padding:10px;">Recommended Order</th>
                  <th style="padding:10px;text-align:right;">Action</th>
                </tr>
              </thead>
              <tbody>
                ${lowList.map(m => `
                  <tr style="border-bottom:1px solid #f1f5f9;">
                    <td style="padding:10px;font-weight:700;color:#0f172a;">${esc(m.name)}</td>
                    <td style="padding:10px;">${esc(m.category)}</td>
                    <td style="padding:10px;font-family:monospace;">${esc(m.batch_number)}</td>
                    <td style="padding:10px;font-weight:800;color:#d97706;">${m.quantity}</td>
                    <td style="padding:10px;color:#64748b;">${m.low_stock_threshold || 10}</td>
                    <td style="padding:10px;color:#059669;font-weight:700;">+${Math.max(20, (m.low_stock_threshold || 10) * 3)} units</td>
                    <td style="padding:10px;text-align:right;">
                      <button type="button" class="btn btn-primary" data-action="modal-pharmacy-quick-purchase" data-med-id="${esc(m.id)}" 
                              style="font-size:11px;padding:4px 8px;border-radius:6px;">
                        Order Now
                      </button>
                    </td>
                  </tr>
                `).join('')}
              </tbody>
            </table>
          </div>
        </div>
      `;
    }

    if (tab === 'expiry') {
      let expList = medList.filter(m => isExpired(m.expiry_date) || isExpiringSoon(m.expiry_date, 60))
        .sort((a, b) => (a.expiry_date || '').localeCompare(b.expiry_date || ''));

      if (reportSearch.trim()) {
        const q = reportSearch.trim().toLowerCase();
        expList = expList.filter(m => (m.name || '').toLowerCase().includes(q) || (m.batch_number || '').toLowerCase().includes(q));
      }

      return `
        <div>
          <div class="card" style="background:#fff;border-radius:12px;border:1px solid #fecdd3;padding:16px;margin-bottom:16px;background:#fff1f2;display:flex;justify-content:space-between;align-items:center;flex-wrap:wrap;gap:12px;">
            <div>
              <div style="font-weight:700;color:#9f1239;font-size:15px;margin-bottom:4px;">
                ⛔ Expired & Upcoming Expiry Report (${expList.length} items flagged)
              </div>
              <p style="margin:0;font-size:13px;color:#be123c;">Expired medicines are automatically blocked from billing to ensure patient safety.</p>
            </div>
            <div>
              <input type="text" id="report-live-search" placeholder="Search expiring med..." value="${esc(reportSearch)}"
                     style="padding:6px 10px;font-size:13px;border:1px solid #cbd5e1;border-radius:6px;width:200px;background:#fff;">
            </div>
          </div>

          <div class="card" style="background:#fff;border-radius:12px;border:1px solid #e2e8f0;padding:16px;">
            <table class="data-table" style="width:100%;font-size:13px;border-collapse:collapse;">
              <thead>
                <tr style="border-bottom:2px solid #e2e8f0;text-align:left;color:#475569;font-size:11px;text-transform:uppercase;">
                  <th style="padding:10px;">Medicine Name</th>
                  <th style="padding:10px;">Category</th>
                  <th style="padding:10px;">Batch</th>
                  <th style="padding:10px;">Expiry Date</th>
                  <th style="padding:10px;">Status</th>
                  <th style="padding:10px;">Affected Stock</th>
                  <th style="padding:10px;">Expiring Value</th>
                </tr>
              </thead>
              <tbody>
                ${expList.map(m => {
                  const exp = isExpired(m.expiry_date);
                  return `
                    <tr style="border-bottom:1px solid #f1f5f9;background:${exp ? '#fff1f2' : '#fffdf7'};">
                      <td style="padding:10px;font-weight:700;color:#0f172a;">${esc(m.name)}</td>
                      <td style="padding:10px;">${esc(m.category)}</td>
                      <td style="padding:10px;font-family:monospace;">${esc(m.batch_number)}</td>
                      <td style="padding:10px;font-weight:700;color:${exp ? '#e11d48' : '#d97706'};">${esc(m.expiry_date)}</td>
                      <td style="padding:10px;">
                        <span class="badge" style="background:${exp ? '#fee2e2' : '#fef3c7'};color:${exp ? '#dc2626' : '#d97706'};font-size:11px;font-weight:700;padding:2px 6px;border-radius:4px;">
                          ${exp ? 'EXPIRED' : 'Expiring Soon'}
                        </span>
                      </td>
                      <td style="padding:10px;font-weight:700;color:#0f172a;">${m.quantity} units</td>
                      <td style="padding:10px;font-weight:700;color:${exp ? '#e11d48' : '#0f172a'};">${money(Number(m.quantity || 0) * Number(m.purchase_price || 0))}</td>
                    </tr>
                  `;
                }).join('')}
              </tbody>
            </table>
          </div>
        </div>
      `;
    }

    if (tab === 'purchases') {
      let filteredPurchases = purList.filter(p => {
        const d = p.purchase_date || (p.created_at || '').slice(0, 10);
        return d >= reportStartDate && d <= reportEndDate;
      });

      if (reportSearch.trim()) {
        const q = reportSearch.trim().toLowerCase();
        filteredPurchases = filteredPurchases.filter(p => 
          (p.purchase_number || '').toLowerCase().includes(q) ||
          (p.supplier_name || '').toLowerCase().includes(q) ||
          (p.medicine_name || '').toLowerCase().includes(q)
        );
      }

      const totalSpent = filteredPurchases.reduce((acc, p) => acc + Number(p.total_amount || 0), 0);
      const totalUnitsReceived = filteredPurchases.reduce((acc, p) => acc + Number(p.quantity || 0), 0);

      return `
        <div>
          <!-- Date Filter Card -->
          <div class="card" style="background:#fff;border-radius:12px;border:1px solid #e2e8f0;padding:16px;margin-bottom:16px;">
            <div style="display:flex;gap:12px;align-items:center;flex-wrap:wrap;justify-content:space-between;">
              <div style="display:flex;gap:12px;align-items:center;flex-wrap:wrap;">
                <div>
                  <label style="font-size:11px;font-weight:700;color:#64748b;display:block;margin-bottom:4px;">From Date</label>
                  <input type="date" id="report-start-date" value="${reportStartDate}" style="padding:6px 10px;font-size:13px;border:1px solid #cbd5e1;border-radius:6px;">
                </div>
                <div>
                  <label style="font-size:11px;font-weight:700;color:#64748b;display:block;margin-bottom:4px;">To Date</label>
                  <input type="date" id="report-end-date" value="${reportEndDate}" style="padding:6px 10px;font-size:13px;border:1px solid #cbd5e1;border-radius:6px;">
                </div>
                <div style="align-self:flex-end;">
                  <button type="button" class="btn btn-outline" data-action="report-set-preset" data-preset="today" style="font-size:12px;padding:6px 10px;">Today</button>
                  <button type="button" class="btn btn-outline" data-action="report-set-preset" data-preset="week" style="font-size:12px;padding:6px 10px;">Last 7 Days</button>
                  <button type="button" class="btn btn-outline" data-action="report-set-preset" data-preset="month" style="font-size:12px;padding:6px 10px;">This Month</button>
                </div>
              </div>
              <div>
                <input type="text" id="report-live-search" placeholder="Search purchase #, supplier..." value="${esc(reportSearch)}"
                       style="padding:6px 10px;font-size:13px;border:1px solid #cbd5e1;border-radius:6px;width:200px;">
              </div>
            </div>
          </div>

          <!-- Purchase Metric Cards -->
          <div style="display:grid;grid-template-columns:repeat(auto-fit, minmax(220px, 1fr));gap:14px;margin-bottom:16px;">
            <div class="card" style="background:#fff;border:1px solid #e2e8f0;border-radius:10px;padding:14px;">
              <span style="font-size:11px;font-weight:700;color:#64748b;text-transform:uppercase;">Total Purchase Expenditure</span>
              <div style="font-size:24px;font-weight:800;color:#0f172a;margin-top:4px;">${money(totalSpent)}</div>
            </div>
            <div class="card" style="background:#fff;border:1px solid #e2e8f0;border-radius:10px;padding:14px;">
              <span style="font-size:11px;font-weight:700;color:#64748b;text-transform:uppercase;">Stock Units Received</span>
              <div style="font-size:24px;font-weight:800;color:#059669;margin-top:4px;">+${totalUnitsReceived.toLocaleString('en-IN')} units</div>
            </div>
          </div>

          <div class="card" style="background:#fff;border-radius:12px;border:1px solid #e2e8f0;padding:16px;">
            <table class="data-table" style="width:100%;font-size:13px;border-collapse:collapse;">
              <thead>
                <tr style="border-bottom:2px solid #e2e8f0;text-align:left;color:#475569;font-size:11px;text-transform:uppercase;">
                  <th style="padding:10px;">Purchase #</th>
                  <th style="padding:10px;">Date</th>
                  <th style="padding:10px;">Supplier</th>
                  <th style="padding:10px;">Medicine</th>
                  <th style="padding:10px;">Batch</th>
                  <th style="padding:10px;">Inward Qty</th>
                  <th style="padding:10px;">Unit Rate</th>
                  <th style="padding:10px;">Total Expenditure</th>
                </tr>
              </thead>
              <tbody>
                ${filteredPurchases.map(p => `
                  <tr style="border-bottom:1px solid #f1f5f9;">
                    <td style="padding:10px;font-weight:700;font-family:monospace;">${esc(p.purchase_number || 'PO-' + p.id.slice(0, 6))}</td>
                    <td style="padding:10px;color:#64748b;">${esc(p.purchase_date)}</td>
                    <td style="padding:10px;font-weight:600;">${esc(p.supplier_name)}</td>
                    <td style="padding:10px;color:#059669;font-weight:700;">${esc(p.medicine_name)}</td>
                    <td style="padding:10px;font-family:monospace;">${esc(p.batch_number)}</td>
                    <td style="padding:10px;font-weight:700;">+${p.quantity}</td>
                    <td style="padding:10px;color:#475569;">${money(p.purchase_price)}</td>
                    <td style="padding:10px;font-weight:700;color:#0f172a;">${money(p.total_amount)}</td>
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

  // ===========================================================================
  // PRINTABLE RECEIPTS & VOUCHERS
  // ===========================================================================

  // 1. Printable Pharmacy Bill Receipt
  function printPharmacyBill(sale) {
    if (!sale) return;
    const sState = st();
    const clinicName = sState?.settings?.name || 'Restore Physiotherapy & Rehab';
    const clinicPhone = sState?.settings?.phone || '+91 98765 43210';
    const clinicAddr = sState?.settings?.address || 'Hospital Centre Road, Medical Enclave';

    const items = sale.items || [];
    const payStatus = sale.payment_status || (Number(sale.balance_due || 0) > 0 ? 'Partially Paid' : 'Paid');

    const html = `
      <div class="print-pharmacy-bill" style="font-family:'Inter',system-ui,sans-serif;max-width:680px;margin:0 auto;padding:20px;color:#0f172a;">
        <div style="text-align:center;border-bottom:2px solid #0f172a;padding-bottom:12px;margin-bottom:16px;">
          <h2 style="margin:0;font-size:20px;font-weight:800;color:#059669;text-transform:uppercase;">${esc(clinicName)}</h2>
          <p style="margin:3px 0 0 0;font-size:12px;color:#475569;">In-House Clinical Pharmacy • ${esc(clinicAddr)} • Ph: ${esc(clinicPhone)}</p>
          <div style="margin-top:6px;font-size:14px;font-weight:800;letter-spacing:1px;text-transform:uppercase;">PHARMACY TAX INVOICE / CASH BILL</div>
        </div>

        <div style="display:flex;justify-content:space-between;font-size:12px;margin-bottom:16px;border-bottom:1px solid #e2e8f0;padding-bottom:10px;">
          <div>
            <div><strong>Bill Number:</strong> ${esc(sale.bill_number)}</div>
            <div><strong>Date & Time:</strong> ${esc(sale.sale_date || '')} ${sale.created_at ? esc(sale.created_at.slice(11, 16)) : ''}</div>
            <div><strong>Pharmacist:</strong> ${esc(sale.sold_by_name || 'Staff')}</div>
          </div>
          <div style="text-align:right;">
            <div><strong>Customer Name:</strong> ${esc(sale.customer_name)}</div>
            <div><strong>Patient Type:</strong> ${sale.patient_id ? 'Registered In/Outpatient' : 'Walk-in Customer'}</div>
            <div><strong>Contact:</strong> ${esc(sale.customer_phone || '—')}</div>
          </div>
        </div>

        <table style="width:100%;font-size:12px;border-collapse:collapse;margin-bottom:16px;">
          <thead>
            <tr style="border-bottom:1.5px solid #0f172a;border-top:1.5px solid #0f172a;text-align:left;font-size:11px;">
              <th style="padding:6px 4px;">#</th>
              <th style="padding:6px 4px;">Medicine & Description</th>
              <th style="padding:6px 4px;">Batch</th>
              <th style="padding:6px 4px;text-align:center;">Qty</th>
              <th style="padding:6px 4px;text-align:right;">Rate (₹)</th>
              <th style="padding:6px 4px;text-align:right;">Amount (₹)</th>
            </tr>
          </thead>
          <tbody>
            ${items.map((it, idx) => `
              <tr style="border-bottom:1px solid #e2e8f0;">
                <td style="padding:6px 4px;">${idx + 1}</td>
                <td style="padding:6px 4px;font-weight:600;">${esc(it.medicine_name)}</td>
                <td style="padding:6px 4px;font-family:monospace;font-size:11px;">${esc(it.batch_number || '—')}</td>
                <td style="padding:6px 4px;text-align:center;">${it.quantity}</td>
                <td style="padding:6px 4px;text-align:right;">${fromPaise(it.unit_price)}</td>
                <td style="padding:6px 4px;text-align:right;font-weight:700;">${fromPaise(it.total_price)}</td>
              </tr>
            `).join('')}
          </tbody>
        </table>

        <div style="display:flex;justify-content:space-between;align-items:flex-start;font-size:12px;margin-bottom:20px;">
          <div>
            <div><strong>Payment Mode:</strong> ${esc(sale.payment_method || 'Cash')}</div>
            <div><strong>Status:</strong> <span style="color:${payStatus === 'Paid' ? '#059669' : '#dc2626'};font-weight:700;">${esc(payStatus.toUpperCase())}</span></div>
            ${sale.notes ? `<div style="margin-top:4px;color:#64748b;">Remarks: ${esc(sale.notes)}</div>` : ''}
          </div>
          <div style="text-align:right;min-width:200px;">
            <div style="display:flex;justify-content:space-between;margin-bottom:4px;">
              <span>Subtotal:</span>
              <span>${money(sale.subtotal)}</span>
            </div>
            ${sale.discount ? `
              <div style="display:flex;justify-content:space-between;margin-bottom:4px;color:#dc2626;">
                <span>Discount:</span>
                <span>-${money(sale.discount)}</span>
              </div>
            ` : ''}
            <div style="display:flex;justify-content:space-between;border-top:1.5px solid #0f172a;padding-top:4px;font-size:14px;font-weight:800;">
              <span>Grand Total:</span>
              <span>${money(sale.total_amount)}</span>
            </div>
            <div style="display:flex;justify-content:space-between;margin-top:4px;color:#059669;font-weight:700;">
              <span>Amount Paid:</span>
              <span>${money(sale.amount_paid != null ? sale.amount_paid : sale.total_amount)}</span>
            </div>
            ${Number(sale.balance_due || 0) > 0 ? `
              <div style="display:flex;justify-content:space-between;margin-top:2px;color:#dc2626;font-weight:800;">
                <span>Balance Due:</span>
                <span>${money(sale.balance_due)}</span>
              </div>
            ` : ''}
          </div>
        </div>

        <div style="margin-top:28px;display:flex;justify-content:space-between;align-items:flex-end;border-top:1px dashed #cbd5e1;padding-top:14px;font-size:11px;color:#64748b;">
          <div>
            <p style="margin:0 0 2px 0;">• Medicines once sold cannot be taken back or exchanged.</p>
            <p style="margin:0;">• Store all medicines in a cool, dry place away from direct sunlight.</p>
            <p style="margin:4px 0 0 0;font-weight:700;color:#059669;">Wishing you a speedy recovery!</p>
          </div>
          <div style="text-align:center;min-width:160px;">
            <div style="height:36px;"></div>
            <div style="border-top:1px solid #0f172a;padding-top:4px;font-weight:700;color:#0f172a;">
              Authorized Pharmacist
            </div>
          </div>
        </div>
      </div>
    `;

    if (typeof window.printDoc === 'function') {
      window.printDoc(`Pharmacy Bill #${sale.bill_number}`, html);
    } else {
      const pEl = document.getElementById('print');
      if (pEl) {
        pEl.innerHTML = html;
        window.print();
      }
    }
  }

  // 2. Printable Purchase Voucher
  function printPharmacyPurchase(pur) {
    if (!pur) return;
    const sState = st();
    const clinicName = sState?.settings?.name || 'Restore Physiotherapy & Rehab';

    const html = `
      <div class="print-custom-doc" style="font-family:'Inter',system-ui,sans-serif;max-width:680px;margin:0 auto;padding:20px;color:#0f172a;">
        <div style="text-align:center;border-bottom:2px solid #0f172a;padding-bottom:12px;margin-bottom:16px;">
          <h2 style="margin:0;font-size:20px;font-weight:800;color:#059669;text-transform:uppercase;">${esc(clinicName)}</h2>
          <p style="margin:3px 0 0 0;font-size:12px;color:#475569;">Pharmacy Inventory Inward Voucher</p>
          <div style="margin-top:6px;font-size:14px;font-weight:800;letter-spacing:1px;">STOCK RECEIPT / GOODS INWARD NOTE</div>
        </div>

        <div style="display:grid;grid-template-columns:1fr 1fr;gap:12px;font-size:12px;margin-bottom:16px;border-bottom:1px solid #e2e8f0;padding-bottom:12px;">
          <div>
            <div><strong>Purchase Order / Inward #:</strong> ${esc(pur.purchase_number || 'PO-' + pur.id.slice(0, 8))}</div>
            <div><strong>Date of Receipt:</strong> ${esc(pur.purchase_date || '')}</div>
            <div><strong>Received By:</strong> ${esc(pur.recorded_by_name || 'Staff')}</div>
          </div>
          <div>
            <div><strong>Supplier / Vendor:</strong> ${esc(pur.supplier_name)}</div>
            <div><strong>Status:</strong> <span style="color:#059669;font-weight:700;">${esc(pur.status || 'Received')}</span></div>
            ${pur.notes ? `<div><strong>Notes:</strong> ${esc(pur.notes)}</div>` : ''}
          </div>
        </div>

        <table style="width:100%;font-size:12px;border-collapse:collapse;margin-bottom:16px;">
          <thead>
            <tr style="border-bottom:1.5px solid #0f172a;border-top:1.5px solid #0f172a;text-align:left;">
              <th style="padding:6px 4px;">Medicine Name</th>
              <th style="padding:6px 4px;">Batch Number</th>
              <th style="padding:6px 4px;">Expiry Date</th>
              <th style="padding:6px 4px;text-align:center;">Quantity Inward</th>
              <th style="padding:6px 4px;text-align:right;">Purchase Cost (₹)</th>
              <th style="padding:6px 4px;text-align:right;">Total Amount (₹)</th>
            </tr>
          </thead>
          <tbody>
            <tr style="border-bottom:1px solid #e2e8f0;">
              <td style="padding:8px 4px;font-weight:700;color:#059669;">${esc(pur.medicine_name)}</td>
              <td style="padding:8px 4px;font-family:monospace;">${esc(pur.batch_number)}</td>
              <td style="padding:8px 4px;">${esc(pur.expiry_date)}</td>
              <td style="padding:8px 4px;text-align:center;font-weight:800;">+${pur.quantity} units</td>
              <td style="padding:8px 4px;text-align:right;">${fromPaise(pur.purchase_price)}</td>
              <td style="padding:8px 4px;text-align:right;font-weight:700;">${fromPaise(pur.total_amount)}</td>
            </tr>
          </tbody>
        </table>

        <div style="margin-top:40px;display:flex;justify-content:space-between;font-size:11px;color:#64748b;">
          <div>Verified By Storekeeper: _______________________</div>
          <div>Authorized By Pharmacy Lead: _______________________</div>
        </div>
      </div>
    `;

    if (typeof window.printDoc === 'function') {
      window.printDoc(`Purchase Voucher #${pur.purchase_number}`, html);
    }
  }

  // 3. Printable Prescription
  function printPharmacyPrescription(rx) {
    if (!rx) return;
    const sState = st();
    const clinicName = sState?.settings?.name || 'Restore Physiotherapy & Rehab';
    const meds = Array.isArray(rx.medicines) ? rx.medicines : [];

    const html = `
      <div style="font-family:'Inter',system-ui,sans-serif;max-width:680px;margin:0 auto;padding:24px;color:#0f172a;">
        <div style="text-align:center;border-bottom:2px solid #0f172a;padding-bottom:12px;margin-bottom:16px;">
          <h2 style="margin:0;font-size:22px;font-weight:800;color:#059669;text-transform:uppercase;">${esc(clinicName)}</h2>
          <p style="margin:3px 0 0 0;font-size:12px;color:#475569;">Department of Physical Medicine & Rehabilitation</p>
          <div style="margin-top:6px;font-size:15px;font-weight:800;letter-spacing:1px;">DOCTOR'S MEDICAL PRESCRIPTION (Rx)</div>
        </div>

        <div style="display:flex;justify-content:space-between;font-size:12px;margin-bottom:16px;border-bottom:1px solid #e2e8f0;padding-bottom:12px;">
          <div>
            <div><strong>Patient Name:</strong> ${esc(rx.patient_name || 'Patient')}</div>
            <div><strong>Patient ID:</strong> ${esc(rx.patient_code || 'PT-' + (rx.patient_id || '').slice(0, 6))}</div>
          </div>
          <div style="text-align:right;">
            <div><strong>Prescription Date:</strong> ${esc(rx.date || '')}</div>
            <div><strong>Doctor:</strong> ${esc(rx.doctor_name || 'Medical Officer')}</div>
            <div><strong>Status:</strong> ${esc(rx.status || 'Pending')}</div>
          </div>
        </div>

        <div style="font-size:20px;font-weight:800;color:#059669;margin-bottom:8px;">℞</div>
        <table style="width:100%;font-size:12px;border-collapse:collapse;margin-bottom:16px;">
          <thead>
            <tr style="border-bottom:1.5px solid #0f172a;text-align:left;">
              <th style="padding:6px 4px;">#</th>
              <th style="padding:6px 4px;">Medicine Name</th>
              <th style="padding:6px 4px;">Dosage</th>
              <th style="padding:6px 4px;">Frequency</th>
              <th style="padding:6px 4px;text-align:center;">Prescribed Qty</th>
            </tr>
          </thead>
          <tbody>
            ${meds.map((m, idx) => `
              <tr style="border-bottom:1px solid #e2e8f0;">
                <td style="padding:8px 4px;">${idx + 1}</td>
                <td style="padding:8px 4px;font-weight:700;color:#0f172a;">${esc(m.medicine_name)}</td>
                <td style="padding:8px 4px;">${esc(m.dosage || '—')}</td>
                <td style="padding:8px 4px;">${esc(m.frequency || '—')}</td>
                <td style="padding:8px 4px;text-align:center;font-weight:700;color:#059669;">${esc(m.quantity || 1)}</td>
              </tr>
            `).join('')}
          </tbody>
        </table>

        ${rx.notes ? `
          <div style="font-size:12px;background:#f8fafc;padding:10px 14px;border-radius:6px;border:1px solid #e2e8f0;margin-bottom:24px;">
            <strong>Doctor's Clinical Notes / Instructions:</strong>
            <p style="margin:4px 0 0 0;color:#475569;">${esc(rx.notes)}</p>
          </div>
        ` : ''}

        <div style="margin-top:40px;display:flex;justify-content:flex-end;">
          <div style="text-align:center;min-width:180px;">
            <div style="height:40px;"></div>
            <div style="border-top:1.5px solid #0f172a;padding-top:4px;font-weight:700;font-size:12px;">
              Doctor's Signature & Stamp
            </div>
          </div>
        </div>
      </div>
    `;

    if (typeof window.printDoc === 'function') {
      window.printDoc(`Prescription - ${rx.patient_name}`, html);
    }
  }

  // ===========================================================================
  // MODALS & FORMS
  // ===========================================================================

  // 1. Add / Edit Medicine Modal
  function showMedicineModal(med = null) {
    const isEdit = !!med;
    const categories = ['Tablet', 'Capsule', 'Syrup', 'Injection', 'Ointment', 'Other'];
    const formTitle = isEdit ? 'Edit Medicine Details' : 'Add New Pharmacy Medicine';

    const body = `
      ${isEdit ? `<input type="hidden" name="medicine_id" value="${esc(med.id)}">` : ''}
      <label>
        Medicine Name *
        <input type="text" name="name" required value="${esc(med?.name || '')}" placeholder="Enter medicine name">
      </label>
      <label>
        Category *
        <select name="category" required>
          <option value="" ${!med?.category ? 'selected disabled' : ''}>Select Category</option>
          ${categories.map(c => `<option value="${c}" ${(med?.category || '') === c ? 'selected' : ''}>${c}</option>`).join('')}
        </select>
      </label>
      <label>
        Batch Number *
        <input type="text" name="batch_number" required value="${esc(med?.batch_number || '')}" placeholder="Enter batch number">
      </label>
      <label>
        Expiry Date (YYYY-MM-DD) *
        <input type="date" name="expiry_date" required value="${esc(med?.expiry_date || '')}">
      </label>
      <label>
        ${isEdit ? 'Current Stock Quantity' : 'Initial Stock Quantity *'}
        <input type="number" min="0" name="quantity" required value="${med?.quantity != null ? med.quantity : ''}" placeholder="Enter stock quantity">
      </label>
      <label>
        Purchase Price (₹ per unit)
        <input type="number" step="0.01" min="0" name="purchase_price_inr" value="${med?.purchase_price != null ? fromPaise(med.purchase_price) : ''}" placeholder="Enter purchase price">
      </label>
      <label>
        Selling Price (₹ per unit) *
        <input type="number" step="0.01" min="0.01" name="selling_price_inr" required value="${med?.selling_price != null ? fromPaise(med.selling_price) : ''}" placeholder="Enter selling price">
      </label>
      <label>
        Low Stock Alert Quantity Threshold
        <input type="number" min="1" name="low_stock_threshold" value="${med?.low_stock_threshold != null ? med.low_stock_threshold : ''}" placeholder="Enter alert threshold">
      </label>
      <label class="wide check" style="margin-top:8px;">
        <input type="checkbox" name="active" value="true" ${med ? (med.active !== false ? 'checked' : '') : 'checked'}>
        Active (Available in Dispensary & POS)
      </label>
    `;

    window.modal(formTitle, body, isEdit ? 'pharmacyMedicineUpdate' : 'pharmacyMedicineCreate', {}, isEdit ? 'Save Changes' : 'Add Medicine', 'primary');
  }

  // 2. Record Stock Purchase Modal
  function showRecordPurchaseModal(preselectedMedId = null) {
    const medList = medicines().filter(m => m.active !== false);
    const supList = suppliers().filter(s => s.active !== false);

    if (supList.length === 0) {
      window.toast('Please register at least one supplier before recording inward purchases.');
      showSupplierModal();
      return;
    }

    const today = todayStr();
    const body = `
      <label>
        Supplier / Distributor *
        <select name="supplier_id" required>
          <option value="" selected disabled>Select Supplier</option>
          ${supList.map(s => `<option value="${esc(s.id)}">${esc(s.name)} (Ph: ${esc(s.phone || '—')})</option>`).join('')}
        </select>
      </label>
      <label>
        Medicine *
        <select name="medicine_id" required>
          <option value="" ${!preselectedMedId ? 'selected disabled' : ''}>Select Medicine</option>
          ${medList.map(m => `<option value="${esc(m.id)}" ${preselectedMedId === m.id ? 'selected' : ''}>${esc(m.name)} (Current: ${m.quantity})</option>`).join('')}
        </select>
      </label>
      <label>
        Batch Number *
        <input type="text" name="batch_number" required placeholder="Enter batch number">
      </label>
      <label>
        Expiry Date (YYYY-MM-DD) *
        <input type="date" name="expiry_date" required min="${today}">
      </label>
      <label>
        Inward Quantity *
        <input type="number" min="1" name="quantity" required placeholder="Enter quantity">
      </label>
      <label>
        Purchase Price (₹ per unit) *
        <input type="number" step="0.01" min="0.01" name="purchase_price_inr" required placeholder="Enter purchase price">
      </label>
      <label>
        Purchase Date
        <input type="date" name="purchase_date" value="${today}">
      </label>
      <label>
        Invoice / Reference Notes
        <input type="text" name="notes" placeholder="Enter invoice or reference notes">
      </label>
    `;

    window.modal('Record Medicine Purchase Inward', body, 'pharmacyPurchaseCreate', {}, 'Receive & Add Stock', 'primary');
  }

  // 3. Add / Edit Supplier Modal
  function showSupplierModal(sup = null) {
    const isEdit = !!sup;
    const body = `
      ${isEdit ? `<input type="hidden" name="supplier_id" value="${esc(sup.id)}">` : ''}
      <label class="wide">
        Supplier / Distributor Name *
        <input type="text" name="name" required value="${esc(sup?.name || '')}" placeholder="Enter supplier name">
      </label>
      <label class="wide">
        Contact Phone Number *
        <input type="text" name="phone" required value="${esc(sup?.phone || '')}" placeholder="Enter phone number">
      </label>
      <label class="wide">
        Office / Warehouse Address
        <textarea name="address" rows="2" placeholder="Enter office or warehouse address">${esc(sup?.address || '')}</textarea>
      </label>
    `;

    window.modal(isEdit ? 'Edit Supplier' : 'Register New Supplier', body, isEdit ? 'pharmacySupplierUpdate' : 'pharmacySupplierCreate', {}, isEdit ? 'Save Changes' : 'Register Supplier', 'primary');
  }

  // 4. Settle Pending Bill Modal (Balance Collection without stock deduction)
  function showSettleBillModal(sale) {
    if (!sale) return;
    const dueInr = fromPaise(sale.balance_due || 0);

    const body = `
      <input type="hidden" name="sale_id" value="${esc(sale.id)}">
      <div style="background:#f8fafc;padding:12px;border-radius:8px;border:1px solid #e2e8f0;margin-bottom:12px;font-size:13px;">
        <div><strong>Bill #:</strong> ${esc(sale.bill_number)}</div>
        <div><strong>Customer:</strong> ${esc(sale.customer_name)}</div>
        <div><strong>Total Bill Amount:</strong> ${money(sale.total_amount)}</div>
        <div><strong>Already Paid:</strong> ${money(sale.amount_paid != null ? sale.amount_paid : (sale.total_amount - (sale.balance_due || 0)))}</div>
        <div style="color:#dc2626;font-weight:700;font-size:14px;margin-top:4px;"><strong>Balance Due:</strong> ${money(sale.balance_due)}</div>
      </div>
      <label class="wide">
        Payment Amount to Collect (₹) *
        <input type="number" step="0.01" min="0.01" max="${dueInr}" name="amount_inr" required value="${dueInr}">
      </label>
      <label class="wide">
        Payment Method *
        <select name="payment_method" required>
          <option value="Cash">Cash</option>
          <option value="UPI">UPI</option>
          <option value="Card">Card</option>
        </select>
      </label>
      <label class="wide">
        Transaction Reference / Notes
        <input type="text" name="notes" placeholder="Enter payment reference / note">
      </label>
    `;

    window.modal('Collect Balance & Settle Pharmacy Bill', body, 'pharmacyBillPay', {}, 'Record Payment', 'primary');
  }

  // 5. Cancel Prescription Modal
  function showCancelPrescriptionModal(rx) {
    if (!rx) return;
    const body = `
      <input type="hidden" name="prescription_id" value="${esc(rx.id)}">
      <div style="background:#fff1f2;padding:12px;border-radius:8px;border:1px solid #fecdd3;margin-bottom:12px;font-size:13px;color:#9f1239;">
        <div><strong>Patient:</strong> ${esc(rx.patient_name)} (${esc(rx.patient_code || 'ID')})</div>
        <div><strong>Date:</strong> ${esc(rx.date)} • <strong>Doctor:</strong> ${esc(rx.doctor_name || 'Dr')}</div>
        <p style="margin:4px 0 0 0;font-size:12px;">Are you sure you want to cancel this prescription? This action will mark it cancelled in the pharmacy queue.</p>
      </div>
      <label class="wide">
        Cancellation Reason *
        <input type="text" name="reason" required placeholder="Enter cancellation reason">
      </label>
    `;

    window.modal('Cancel Prescription', body, 'pharmacyPrescriptionCancel', {}, 'Confirm Cancellation', 'danger');
  }

  // 6. Write Prescription Modal (Doctor / Clinical Lead Integration)
  function showWritePrescriptionModal(patientId = null) {
    const ptList = patients();
    const today = todayStr();
    const activePid = patientId || window.selected || null;
    const selectedPt = activePid ? ptList.find(p => p.id === activePid) : null;
    const u = curUser();
    const docName = u?.name || 'Dr. Clinical Lead';

    const patientFieldHtml = selectedPt ? `
      <label class="wide" style="font-size:12px;font-weight:600;color:#475569;">
        Patient
        <div style="margin-top:4px;padding:9px 12px;background:#f8fafc;border:1px solid #cbd5e1;border-radius:6px;font-weight:700;color:#0f172a;display:flex;align-items:center;justify-content:space-between;">
          <span>👤 ${esc(selectedPt.data?.name || selectedPt.name)} · ${esc(selectedPt.patient_code || selectedPt.data?.patient_id || selectedPt.id)}</span>
          <span class="badge" style="background:#e2e8f0;color:#475569;font-size:11px;font-weight:600;">Selected Patient</span>
        </div>
        <input type="hidden" name="patient_id" value="${esc(selectedPt.id)}">
      </label>
    ` : `
      <label class="wide">
        Patient *
        <select name="patient_id" required>
          <option value="" selected disabled>Select Patient</option>
          ${ptList.map(p => `
            <option value="${esc(p.id)}">
              ${esc(p.patient_code || p.data?.patient_id || 'ID')}: ${esc(p.data?.name || p.name || 'Patient')}
            </option>
          `).join('')}
        </select>
      </label>
    `;

    const body = `
      ${patientFieldHtml}
      <label class="wide">
        Prescribing Doctor *
        <input type="text" name="doctor_name" required value="${esc(docName)}" placeholder="Enter doctor name">
      </label>
      <label class="wide">
        Date *
        <input type="date" name="date" required value="${today}">
      </label>

      <div style="border-top:1px solid #e2e8f0;padding-top:10px;margin-top:10px;">
        <strong style="font-size:13px;color:#0f172a;">Prescribed Medicines</strong>
        <div id="rx-prescribe-items" style="display:flex;flex-direction:column;gap:8px;margin-top:8px;">
          <div style="display:grid;grid-template-columns:2fr 1fr 1fr 1fr;gap:6px;">
            <input type="text" name="med_name_0" required placeholder="Medicine Name" style="font-size:12px;">
            <input type="text" name="med_dosage_0" placeholder="Dosage" style="font-size:12px;">
            <input type="text" name="med_freq_0" placeholder="Frequency" style="font-size:12px;">
            <input type="number" min="1" name="med_qty_0" required placeholder="Qty" style="font-size:12px;">
          </div>
          <div style="display:grid;grid-template-columns:2fr 1fr 1fr 1fr;gap:6px;">
            <input type="text" name="med_name_1" placeholder="Medicine Name (Optional)" style="font-size:12px;">
            <input type="text" name="med_dosage_1" placeholder="Dosage" style="font-size:12px;">
            <input type="text" name="med_freq_1" placeholder="Frequency" style="font-size:12px;">
            <input type="number" min="1" name="med_qty_1" placeholder="Qty" style="font-size:12px;">
          </div>
        </div>
      </div>

      <label class="wide" style="margin-top:10px;">
        Clinical Instructions / Remarks
        <textarea name="notes" rows="2" placeholder="Enter clinical instructions or remarks"></textarea>
      </label>
    `;

    window.modal('Write Clinical Prescription', body, 'pharmacyPrescriptionCreateManual', {}, 'Save & Send to Pharmacy', 'primary');
  }

  // ===========================================================================
  // GLOBAL DOM EVENT LISTENERS FOR PHARMACY
  // ===========================================================================
  document.addEventListener('click', async (e) => {
    const b = e.target.closest('[data-action]');
    if (!b) return;
    const act = b.dataset.action;

    // Sub-navigation tab switch
    if (act === 'nav-pharmacy-sub') {
      const target = b.dataset.target;
      if (typeof window.hospaiSetPage === 'function') {
        window.hospaiSetPage(target);
      }
    }

    // Pharmacy Dashboard Sub-Page View Form Modals (View Mode - No Redirect)
    else if (act === 'pharmacy-open-card-form') {
      const cardKey = b.dataset.cardKey;
      openPharmacyDashboardCardForm(cardKey);
    }
    else if (act === 'pharmacy-dash-modal-filter') {
      pharmacyDashModalFilter = b.dataset.filter || 'All';
      renderPharmacyDashboardCardForm();
    }
    else if (act === 'dash-view-low-stock') {
      openPharmacyDashboardCardForm('low_stock');
    }
    else if (act === 'dash-view-expiring') {
      openPharmacyDashboardCardForm('expiring');
    }
    else if (act === 'dash-view-all-sales') {
      openPharmacyDashboardCardForm('today_sales');
    }

    // Inventory category filter
    else if (act === 'pharmacy-filter-cat') {
      medCategoryFilter = b.dataset.category || 'All';
      medPage = 1;
      window.render();
    }

    // Inventory pagination
    else if (act === 'pharmacy-med-page') {
      const p = Number(b.dataset.page || 1);
      if (p >= 1) {
        medPage = p;
        window.render();
      }
    }

    // Prescriptions status filter
    else if (act === 'pharmacy-rx-filter-status') {
      rxStatusFilter = b.dataset.status || 'Pending';
      window.render();
    }

    // POS Tab switch
    else if (act === 'pos-set-tab') {
      posTab = b.dataset.tab || 'newSale';
      window.render();
    }

    // Modals
    else if (act === 'modal-pharmacy-add-med') {
      showMedicineModal();
    }
    else if (act === 'modal-pharmacy-edit-med') {
      const mid = b.dataset.medId;
      const med = medicines().find(m => m.id === mid);
      if (med) showMedicineModal(med);
    }
    else if (act === 'modal-pharmacy-record-purchase' || act === 'modal-pharmacy-quick-purchase') {
      showRecordPurchaseModal(b.dataset.medId || null);
    }
    else if (act === 'modal-pharmacy-add-supplier') {
      showSupplierModal();
    }
    else if (act === 'modal-pharmacy-edit-supplier') {
      const sid = b.dataset.supId;
      const sup = suppliers().find(s => s.id === sid);
      if (sup) showSupplierModal(sup);
    }
    else if (act === 'modal-pharmacy-settle-bill') {
      const sid = b.dataset.saleId;
      const sale = sales().find(s => s.id === sid);
      if (sale) showSettleBillModal(sale);
    }
    else if (act === 'modal-pharmacy-cancel-rx') {
      const rxId = b.dataset.rxId;
      const rx = prescriptions().find(r => r.id === rxId);
      if (rx) showCancelPrescriptionModal(rx);
    }

    // Deactivate / Delete medicine
    else if (act === 'pharmacy-delete-med') {
      const mid = b.dataset.medId;
      const mname = b.dataset.medName;
      if (confirm(`Are you sure you want to remove or deactivate ${mname}?`)) {
        try {
          await window.transact('pharmacyMedicineDelete', { medicine_id: mid });
          window.toast(`${mname} updated in inventory.`);
        } catch (err) {
          alert(err.message || 'Error deleting medicine.');
        }
      }
    }

    // Delete supplier (safe delete / deactivate)
    else if (act === 'pharmacy-delete-supplier') {
      const sid = b.dataset.supId;
      const sname = b.dataset.supName;
      if (confirm(`Are you sure you want to delete or deactivate ${sname}?`)) {
        try {
          await window.transact('pharmacySupplierDelete', { supplier_id: sid });
          window.toast(`Supplier ${sname} removed / deactivated.`);
        } catch (err) {
          alert(err.message || 'Error deleting supplier.');
        }
      }
    }

    // Prescriptions: Dispense & Bill (sends items to POS)
    else if (act === 'pharmacy-dispense-to-pos') {
      const rxId = b.dataset.rxId;
      const rx = prescriptions().find(r => r.id === rxId);
      if (rx) {
        posCustomerType = 'Patient';
        posPatientId = rx.patient_id;
        posCustomerName = rx.patient_name;
        posPrescriptionId = rx.id;
        posCart = [];

        // Match prescribed items with non-expired inventory medicines
        const allMeds = medicines().filter(m => m.active !== false);
        (rx.medicines || []).forEach(pm => {
          const matched = allMeds.find(m => 
            (m.name.toLowerCase().includes((pm.medicine_name || '').toLowerCase()) ||
            (pm.medicine_name || '').toLowerCase().includes(m.name.toLowerCase())) &&
            !isExpired(m.expiry_date) && Number(m.quantity || 0) > 0
          );
          if (matched) {
            posCart.push({
              medicine_id: matched.id,
              name: matched.name,
              batch_number: matched.batch_number,
              available_qty: matched.quantity,
              unit_price_paise: matched.selling_price,
              quantity: Math.min(Number(pm.quantity || 1), matched.quantity)
            });
          }
        });

        posTab = 'newSale';
        posAmountReceivedInr = null;
        window.toast(`Prescription loaded into POS for ${rx.patient_name}`);
        if (typeof window.hospaiSetPage === 'function') {
          window.hospaiSetPage('Pharmacy Sales');
        }
      }
    }

    // POS: Add item to cart
    else if (act === 'pos-add-to-cart') {
      const mid = b.dataset.medId;
      const med = medicines().find(m => m.id === mid);
      if (!med) return;

      if (isExpired(med.expiry_date)) {
        alert('Cannot sell expired medicines!');
        return;
      }
      if (Number(med.quantity || 0) <= 0) {
        alert('Medicine is out of stock!');
        return;
      }

      const existing = posCart.find(it => it.medicine_id === mid);
      if (existing) {
        if (existing.quantity < med.quantity) {
          existing.quantity += 1;
        } else {
          alert(`Maximum available stock is ${med.quantity}`);
        }
      } else {
        posCart.push({
          medicine_id: med.id,
          name: med.name,
          batch_number: med.batch_number,
          available_qty: med.quantity,
          unit_price_paise: med.selling_price,
          quantity: 1
        });
      }
      posAmountReceivedInr = null;
      window.render();
    }

    // POS: Quantity spinner delta
    else if (act === 'pos-cart-qty-delta') {
      const idx = Number(b.dataset.index);
      const delta = Number(b.dataset.delta);
      if (posCart[idx]) {
        const item = posCart[idx];
        const newQty = item.quantity + delta;
        if (newQty <= 0) {
          posCart.splice(idx, 1);
        } else if (newQty > item.available_qty) {
          alert(`Only ${item.available_qty} units available in stock.`);
        } else {
          item.quantity = newQty;
        }
        posAmountReceivedInr = null;
        window.render();
      }
    }

    // POS: Remove item from cart
    else if (act === 'pos-cart-remove') {
      const idx = Number(b.dataset.index);
      posCart.splice(idx, 1);
      posAmountReceivedInr = null;
      window.render();
    }

    // POS: Clear cart
    else if (act === 'pharmacy-clear-cart') {
      if (confirm('Clear all items from the current bill?')) {
        posCart = [];
        posPrescriptionId = null;
        posDiscountInr = 0;
        posAmountReceivedInr = null;
        window.render();
      }
    }

    // POS: Customer type radio toggle
    else if (act === 'pos-toggle-customer-type') {
      posCustomerType = b.value;
      if (posCustomerType === 'Walk-in') {
        posPatientId = '';
        posPrescriptionId = null;
      }
      window.render();
    }

    // POS: Load patient prescription into POS
    else if (act === 'pos-load-patient-rx') {
      const rxId = b.dataset.rxId;
      const rx = prescriptions().find(r => r.id === rxId);
      if (rx) {
        posPrescriptionId = rx.id;
        const allMeds = medicines().filter(m => m.active !== false);
        (rx.medicines || []).forEach(pm => {
          const matched = allMeds.find(m => 
            (m.name.toLowerCase().includes((pm.medicine_name || '').toLowerCase()) ||
            (pm.medicine_name || '').toLowerCase().includes(m.name.toLowerCase())) &&
            !isExpired(m.expiry_date) && Number(m.quantity || 0) > 0
          );
          if (matched) {
            const inCart = posCart.find(it => it.medicine_id === matched.id);
            if (!inCart) {
              posCart.push({
                medicine_id: matched.id,
                name: matched.name,
                batch_number: matched.batch_number,
                available_qty: matched.quantity,
                unit_price_paise: matched.selling_price,
                quantity: Math.min(Number(pm.quantity || 1), matched.quantity)
              });
            }
          }
        });
        posAmountReceivedInr = null;
        window.toast('Prescribed medicines added to cart.');
        window.render();
      }
    }

    // POS: Select payment method
    else if (act === 'pos-select-pay-method') {
      posPaymentMethod = b.dataset.method || 'Cash';
      window.render();
    }

    // POS: Checkout / Complete Sale
    else if (act === 'pos-checkout') {
      if (posCart.length === 0) {
        alert('Please add at least one medicine item to the bill.');
        return;
      }

      let cName = posCustomerName.trim();
      let cPhone = posCustomerPhone.trim();

      if (posCustomerType === 'Patient') {
        if (!posPatientId) {
          alert('Please select a registered patient.');
          return;
        }
      } else {
        const nameInp = document.getElementById('pos-walkin-name');
        const phoneInp = document.getElementById('pos-walkin-phone');
        if (nameInp) cName = nameInp.value.trim();
        if (phoneInp) cPhone = phoneInp.value.trim();

        if (!cName) {
          alert('Please enter customer full name.');
          nameInp?.focus();
          return;
        }
      }

      const discInp = document.getElementById('pos-discount-input');
      const discountPaise = discInp ? toPaise(discInp.value) : toPaise(posDiscountInr);

      const subtotalPaise = posCart.reduce((acc, it) => acc + (Number(it.quantity || 0) * Number(it.unit_price_paise || 0)), 0);
      const totalPaise = Math.max(0, subtotalPaise - discountPaise);

      const recvInp = document.getElementById('pos-amount-received-input');
      let amountPaidPaise = totalPaise;
      if (recvInp && recvInp.value !== '') {
        amountPaidPaise = toPaise(recvInp.value);
      } else if (posAmountReceivedInr !== null) {
        amountPaidPaise = toPaise(posAmountReceivedInr);
      }

      let payStatus = 'Paid';
      if (amountPaidPaise >= totalPaise) {
        payStatus = 'Paid';
        amountPaidPaise = totalPaise; // Cap recorded payment to total
      } else if (amountPaidPaise > 0) {
        payStatus = 'Partially Paid';
      } else {
        payStatus = 'Due';
        amountPaidPaise = 0;
      }

      const notesInp = document.getElementById('pos-billing-notes');
      const billingNotes = notesInp ? notesInp.value.trim() : posNotes;

      const payload = {
        patient_id: posCustomerType === 'Patient' ? posPatientId : null,
        customer_type: posCustomerType,
        customer_name: cName,
        customer_phone: cPhone,
        prescription_id: posPrescriptionId,
        payment_method: posPaymentMethod,
        discount: discountPaise,
        amount_paid: amountPaidPaise,
        payment_status: payStatus,
        items: posCart.map(it => ({
          medicine_id: it.medicine_id,
          quantity: it.quantity,
          unit_price: it.unit_price_paise
        })),
        notes: billingNotes
      };

      const btn = document.getElementById('btn-complete-sale');
      if (btn) btn.disabled = true;

      try {
        const res = await window.transact('pharmacySaleCreate', payload);
        window.toast('Pharmacy Sale Completed Successfully!');

        // Find the created sale to trigger instant print receipt
        const updatedSales = sales();
        const createdSale = updatedSales.find(s => s.id === res.id) || updatedSales[updatedSales.length - 1];

        // Reset POS cart
        posCart = [];
        posPatientId = '';
        posCustomerName = '';
        posCustomerPhone = '';
        posPrescriptionId = null;
        posDiscountInr = 0;
        posAmountReceivedInr = null;
        posNotes = '';

        if (createdSale) {
          printPharmacyBill(createdSale);
        }
      } catch (err) {
        alert(err.message || 'Error processing pharmacy sale.');
      } finally {
        if (btn) btn.disabled = false;
      }
    }

    // Print Receipt from table
    else if (act === 'print-pharmacy-bill') {
      const saleId = b.dataset.saleId;
      const sale = sales().find(s => s.id === saleId);
      if (sale) printPharmacyBill(sale);
    }

    // Print Purchase Voucher
    else if (act === 'print-pharmacy-purchase') {
      const purId = b.dataset.purId;
      const pur = purchases().find(p => p.id === purId);
      if (pur) printPharmacyPurchase(pur);
    }

    // Print Prescription
    else if (act === 'print-pharmacy-rx') {
      const rxId = b.dataset.rxId;
      const rx = prescriptions().find(r => r.id === rxId);
      if (rx) printPharmacyPrescription(rx);
    }

    // Supplier tab switch
    else if (act === 'pharmacy-supplier-tab') {
      supplierTab = b.dataset.tab || 'purchases';
      window.render();
    }

    // Reports tab switch
    else if (act === 'pharmacy-report-tab') {
      reportTab = b.dataset.tab || 'dailySales';
      window.render();
    }

    // Reports preset filters
    else if (act === 'report-set-preset') {
      const pr = b.dataset.preset;
      const today = todayStr();
      if (pr === 'today') {
        reportStartDate = today;
        reportEndDate = today;
      } else if (pr === 'week') {
        reportStartDate = new Date(Date.now() - 6 * 86400000).toLocaleDateString('en-CA', { timeZone: 'Asia/Kolkata' });
        reportEndDate = today;
      } else if (pr === 'month') {
        reportStartDate = today.slice(0, 8) + '01';
        reportEndDate = today;
      }
      window.render();
    }

    // Print current report
    else if (act === 'pharmacy-print-current-report') {
      const repContainer = document.querySelector('.pharmacy-container');
      if (repContainer) {
        const titleMap = {
          dailySales: 'Pharmacy Daily Sales Report',
          stock: 'Pharmacy Medicine Stock Valuation Report',
          lowStock: 'Pharmacy Low Stock Reorder Report',
          expiry: 'Pharmacy Expiry & Date Inspection Report',
          purchases: 'Pharmacy Purchase Expenditure Report'
        };
        const title = titleMap[reportTab] || 'Pharmacy Report';
        if (typeof window.printDoc === 'function') {
          window.printDoc(title, repContainer.innerHTML);
        } else {
          window.print();
        }
      }
    }

    // Export current report CSV
    else if (act === 'pharmacy-export-report-csv') {
      const medList = medicines().filter(m => m.active !== false);
      const saleList = sales();
      const purList = purchases();

      if (reportTab === 'dailySales') {
        const filtered = saleList.filter(s => {
          const d = s.sale_date || (s.created_at || '').slice(0, 10);
          return d >= reportStartDate && d <= reportEndDate;
        });
        const headers = ['Bill Number', 'Date', 'Customer Name', 'Patient ID', 'Payment Method', 'Subtotal (INR)', 'Discount (INR)', 'Total Amount (INR)', 'Amount Paid (INR)', 'Balance Due (INR)', 'Payment Status'];
        const rows = filtered.map(s => [
          s.bill_number,
          s.sale_date,
          s.customer_name,
          s.patient_id || 'Walk-in',
          s.payment_method,
          fromPaise(s.subtotal),
          fromPaise(s.discount),
          fromPaise(s.total_amount),
          fromPaise(s.amount_paid != null ? s.amount_paid : s.total_amount),
          fromPaise(s.balance_due || 0),
          s.payment_status || 'Paid'
        ]);
        exportToCsv(`daily_sales_${reportStartDate}_to_${reportEndDate}.csv`, headers, rows);
      }
      else if (reportTab === 'stock') {
        const headers = ['Medicine Name', 'Category', 'Batch Number', 'Expiry Date', 'Current Stock', 'Purchase Price (INR)', 'Selling Price (INR)', 'Valuation (INR)'];
        const rows = medList.map(m => [
          m.name,
          m.category,
          m.batch_number,
          m.expiry_date,
          m.quantity,
          fromPaise(m.purchase_price),
          fromPaise(m.selling_price),
          fromPaise(Number(m.quantity || 0) * Number(m.purchase_price || 0))
        ]);
        exportToCsv(`medicine_stock_valuation_${todayStr()}.csv`, headers, rows);
      }
      else if (reportTab === 'lowStock') {
        const low = medList.filter(m => isLowStock(m));
        const headers = ['Medicine Name', 'Category', 'Batch Number', 'Current Stock', 'Alert Threshold', 'Recommended Order'];
        const rows = low.map(m => [
          m.name,
          m.category,
          m.batch_number,
          m.quantity,
          m.low_stock_threshold || 10,
          Math.max(20, (m.low_stock_threshold || 10) * 3)
        ]);
        exportToCsv(`low_stock_report_${todayStr()}.csv`, headers, rows);
      }
      else if (reportTab === 'expiry') {
        const exp = medList.filter(m => isExpired(m.expiry_date) || isExpiringSoon(m.expiry_date, 60));
        const headers = ['Medicine Name', 'Category', 'Batch Number', 'Expiry Date', 'Status', 'Current Stock', 'Cost Valuation (INR)'];
        const rows = exp.map(m => [
          m.name,
          m.category,
          m.batch_number,
          m.expiry_date,
          isExpired(m.expiry_date) ? 'EXPIRED' : 'Expiring Soon',
          m.quantity,
          fromPaise(Number(m.quantity || 0) * Number(m.purchase_price || 0))
        ]);
        exportToCsv(`expiry_inspection_report_${todayStr()}.csv`, headers, rows);
      }
      else if (reportTab === 'purchases') {
        const filtered = purList.filter(p => {
          const d = p.purchase_date || (p.created_at || '').slice(0, 10);
          return d >= reportStartDate && d <= reportEndDate;
        });
        const headers = ['Purchase Number', 'Date', 'Supplier Name', 'Medicine Name', 'Batch Number', 'Expiry Date', 'Inward Quantity', 'Unit Price (INR)', 'Total Amount (INR)', 'Status'];
        const rows = filtered.map(p => [
          p.purchase_number,
          p.purchase_date,
          p.supplier_name,
          p.medicine_name,
          p.batch_number,
          p.expiry_date,
          p.quantity,
          fromPaise(p.purchase_price),
          fromPaise(p.total_amount),
          p.status || 'Received'
        ]);
        exportToCsv(`purchase_expenditure_${reportStartDate}_to_${reportEndDate}.csv`, headers, rows);
      }
    }
  });

  // Global change / input listeners
  document.addEventListener('input', (e) => {
    if (e.target.id === 'pharmacy-med-search') {
      medSearch = e.target.value;
      medPage = 1;
      window.render();
    }
    else if (e.target.id === 'pharmacy-rx-search') {
      rxSearch = e.target.value;
      window.render();
    }
    else if (e.target.id === 'pos-med-search') {
      posMedSearch = e.target.value;
      window.render();
    }
    else if (e.target.id === 'pos-history-search') {
      posHistorySearch = e.target.value;
      window.render();
    }
    else if (e.target.id === 'pharmacy-purchase-search') {
      purchaseSearch = e.target.value;
      window.render();
    }
    else if (e.target.id === 'pharmacy-supplier-search') {
      supplierSearch = e.target.value;
      window.render();
    }
    else if (e.target.id === 'report-live-search') {
      reportSearch = e.target.value;
      window.render();
    }
    else if (e.target.id === 'pos-discount-input') {
      posDiscountInr = Number(e.target.value || 0);
      window.render();
    }
    else if (e.target.id === 'pos-amount-received-input') {
      posAmountReceivedInr = Number(e.target.value || 0);
      window.render();
    }
    else if (e.target.id === 'report-start-date') {
      reportStartDate = e.target.value;
      window.render();
    }
    else if (e.target.id === 'report-end-date') {
      reportEndDate = e.target.value;
      window.render();
    }
  });

  document.addEventListener('change', (e) => {
    if (e.target.id === 'pharmacy-med-stock-filter') {
      medStockFilter = e.target.value;
      medPage = 1;
      window.render();
    }
    else if (e.target.id === 'pos-patient-select') {
      posPatientId = e.target.value;
      const pt = patients().find(p => p.id === posPatientId);
      if (pt) {
        posCustomerName = pt.data?.name || pt.name || '';
        posCustomerPhone = pt.data?.phone || pt.phone || '';
      } else {
        posCustomerName = '';
        posCustomerPhone = '';
      }
      window.render();
    }
    else if (e.target.dataset.action === 'pos-cart-qty-change') {
      const idx = Number(e.target.dataset.index);
      const val = Math.max(1, Math.min(posCart[idx].available_qty, Number(e.target.value || 1)));
      posCart[idx].quantity = val;
      posAmountReceivedInr = null;
      window.render();
    }
  });

  // Modal form submit interceptor for Pharmacy forms
  document.addEventListener('submit', async (e) => {
    const form = e.target.closest('#form');
    if (!form) return;
    const kind = form.dataset.form;
    if (!kind || (!kind.startsWith('pharmacy') && kind !== 'pharmacyPrescriptionCreateManual')) return;

    e.preventDefault();
    const btn = form.querySelector('button[type="submit"]');
    const errEl = form.querySelector('#error');
    if (btn) btn.disabled = true;
    if (errEl) errEl.textContent = '';

    const fd = Object.fromEntries(new FormData(form).entries());

    try {
      if (kind === 'pharmacyMedicineCreate' || kind === 'pharmacyMedicineUpdate') {
        if (!fd.category) {
          window.toast('Please select a medicine category.', 'error');
          return;
        }
        if (!fd.name || !fd.name.trim()) {
          window.toast('Please enter medicine name.', 'error');
          return;
        }
        if (!fd.batch_number || !fd.batch_number.trim()) {
          window.toast('Please enter batch number.', 'error');
          return;
        }
        if (!fd.expiry_date) {
          window.toast('Please select an expiry date.', 'error');
          return;
        }
        if (fd.quantity === '' || fd.quantity === undefined || isNaN(Number(fd.quantity)) || Number(fd.quantity) < 0) {
          window.toast('Please enter a valid stock quantity (0 or greater).', 'error');
          return;
        }
        if (fd.selling_price_inr === '' || fd.selling_price_inr === undefined || isNaN(Number(fd.selling_price_inr)) || Number(fd.selling_price_inr) <= 0) {
          window.toast('Please enter a valid selling price greater than 0.', 'error');
          return;
        }

        const payload = {
          ...fd,
          quantity: Number(fd.quantity),
          purchase_price: toPaise(fd.purchase_price_inr),
          selling_price: toPaise(fd.selling_price_inr),
          low_stock_threshold: fd.low_stock_threshold ? Number(fd.low_stock_threshold) : 10,
          active: form.querySelector('[name="active"]')?.checked ?? true
        };
        delete payload.purchase_price_inr;
        delete payload.selling_price_inr;

        await window.transact(kind, payload);
        document.getElementById('dialog').close();
        window.toast(`Medicine ${payload.name || ''} saved successfully.`);
      }
      else if (kind === 'pharmacyPurchaseCreate') {
        if (!fd.supplier_id) {
          window.toast('Please select a supplier / distributor.', 'error');
          return;
        }
        if (!fd.medicine_id) {
          window.toast('Please select a medicine.', 'error');
          return;
        }
        if (!fd.batch_number || !fd.batch_number.trim()) {
          window.toast('Please enter batch number.', 'error');
          return;
        }
        if (!fd.expiry_date) {
          window.toast('Please select an expiry date.', 'error');
          return;
        }
        if (fd.quantity === '' || fd.quantity === undefined || isNaN(Number(fd.quantity)) || Number(fd.quantity) <= 0) {
          window.toast('Please enter inward quantity (1 or more).', 'error');
          return;
        }
        if (fd.purchase_price_inr === '' || fd.purchase_price_inr === undefined || isNaN(Number(fd.purchase_price_inr)) || Number(fd.purchase_price_inr) <= 0) {
          window.toast('Please enter purchase price greater than 0.', 'error');
          return;
        }

        const payload = {
          ...fd,
          quantity: Number(fd.quantity),
          purchase_price: toPaise(fd.purchase_price_inr),
          status: 'Received'
        };
        delete payload.purchase_price_inr;

        await window.transact('pharmacyPurchaseCreate', payload);
        document.getElementById('dialog').close();
        window.toast('Inward stock added and inventory quantity increased.');
      }
      else if (kind === 'pharmacySupplierCreate' || kind === 'pharmacySupplierUpdate') {
        if (!fd.name || !fd.name.trim()) {
          window.toast('Please enter supplier name.', 'error');
          return;
        }
        if (!fd.phone || !fd.phone.trim()) {
          window.toast('Please enter contact phone number.', 'error');
          return;
        }
        await window.transact(kind, fd);
        document.getElementById('dialog').close();
        window.toast('Supplier saved successfully.');
      }
      else if (kind === 'pharmacyBillPay') {
        const payload = {
          sale_id: fd.sale_id,
          amount: toPaise(fd.amount_inr),
          payment_method: fd.payment_method,
          notes: fd.notes || null
        };
        await window.transact('pharmacyBillPay', payload);
        document.getElementById('dialog').close();
        window.toast('Balance payment collected and settled successfully.');
      }
      else if (kind === 'pharmacyPrescriptionCancel') {
        await window.transact('pharmacyPrescriptionCancel', {
          prescription_id: fd.prescription_id,
          reason: fd.reason
        });
        document.getElementById('dialog').close();
        window.toast('Prescription cancelled.');
      }
      else if (kind === 'pharmacyPrescriptionCreateManual') {
        // Collect medicine items from manual prescription modal
        const meds = [];
        for (let i = 0; i < 5; i++) {
          const mName = fd[`med_name_${i}`];
          if (mName && mName.trim()) {
            meds.push({
              medicine_name: mName.trim(),
              dosage: fd[`med_dosage_${i}`] || '',
              frequency: fd[`med_freq_${i}`] || '',
              quantity: Number(fd[`med_qty_${i}`] || 1)
            });
          }
        }
        if (meds.length === 0) {
          throw new Error('Please prescribe at least one medicine.');
        }

        const payload = {
          patient_id: fd.patient_id,
          doctor_name: fd.doctor_name,
          date: fd.date,
          medicines: meds,
          notes: fd.notes || null
        };

        await window.transact('pharmacyPrescriptionCreate', payload);
        document.getElementById('dialog').close();
        window.toast('Clinical prescription created and sent to Pharmacy queue.');
      }
      else {
        await window.transact(kind, fd);
        document.getElementById('dialog').close();
        window.toast('Record updated successfully.');
      }
    } catch (err) {
      if (errEl) errEl.textContent = err.message || 'Please check the entered details.';
    } finally {
      if (btn) btn.disabled = false;
    }
  });

  // Expose global renderers & helpers
  window.viewPharmacyDashboard = viewPharmacyDashboard;
  window.viewPharmacyInventory = viewPharmacyInventory;
  window.viewPharmacyPrescriptions = viewPharmacyPrescriptions;
  window.viewPharmacySales = viewPharmacySales;
  window.viewPharmacySuppliers = viewPharmacySuppliers;
  window.viewPharmacyReports = viewPharmacyReports;
  window.viewPharmacyModule = viewPharmacyDashboard;
  window.showWritePrescriptionModal = showWritePrescriptionModal;
  window.printPharmacyBill = printPharmacyBill;
  window.printPharmacyPrescription = printPharmacyPrescription;
  window.printPharmacyPurchase = printPharmacyPurchase;
})();

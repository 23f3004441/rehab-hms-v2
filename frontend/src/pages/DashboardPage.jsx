import { useState } from 'react';
import { useNavigate } from 'react-router-dom';
import { useAppState } from '../context/AppStateContext.jsx';
import { useAuth } from '../context/AuthContext.jsx';

const today = () =>
  new Date().toLocaleDateString('en-CA', { timeZone: 'Asia/Kolkata' });

const money = (n) =>
  '₹' + (Number(n || 0) / 100).toLocaleString('en-IN', { maximumFractionDigits: 0 });

const sum = (a, k = 'amount') =>
  (a || []).reduce((n, x) => n + Number(x[k] || 0), 0);

export default function DashboardPage() {
  const { appState: s } = useAppState();
  const { user } = useAuth();
  const navigate = useNavigate();
  const [scheduleFilter, setScheduleFilter] = useState('All');

  const todayStr = today();

  // Stats
  const appointments = (s?.appointments || []).filter((a) => a.date === todayStr);
  const todayAppsCount = appointments.length;
  const completedApps = appointments.filter((a) => a.status === 'Completed').length;
  const upcomingApps = todayAppsCount - completedApps;

  const admissions = s?.admissions || [];
  const beds = s?.beds || [];
  const occBeds = admissions.filter((a) => a.status === 'Active').length;
  const totalBeds = beds.length || 20;
  const occPct = totalBeds > 0 ? Math.round((occBeds / totalBeds) * 100) : 0;

  const notes = s?.notes || [];
  const signoffs = s?.signoffs || [];
  const pendingNotes = notes.filter((n) => !signoffs.some((so) => so.note === n.id)).length;

  const plans = s?.plans || [];
  const reviewsDue = plans.filter((p) => p.status === 'Active' && p.review <= todayStr).length;

  const todayPayments = (s?.payments || []).filter((p) => p.date === todayStr);
  const cashAmount = sum(todayPayments.filter((p) => p.method === 'Cash'));
  const upiAmount = sum(todayPayments.filter((p) => p.method === 'UPI'));
  const cardAmount = sum(
    todayPayments.filter((p) => p.method === 'Card' || p.method === 'Bank transfer')
  );
  const totalColl = cashAmount + upiAmount + cardAmount;

  const patients = s?.patients || [];
  const staff = s?.staff || [];
  const handovers = (s?.shiftHandovers || []).filter((h) => h.date === todayStr);

  // Schedule rows
  const scheduleRows = appointments.map((a) => {
    const pt = patients.find((p) => p.id === a.patient);
    const th = staff.find((u) => u.id === a.therapist);
    const statusClass =
      a.status === 'Completed'
        ? 'completed'
        : a.status === 'In Progress'
        ? 'in-progress'
        : a.status === 'Arrived'
        ? 'arrived'
        : 'scheduled';
    return {
      time: a.time || '—',
      name: pt?.name || 'Patient',
      id: a.patient?.slice(0, 8).toUpperCase() || '',
      therapist: th?.name || a.therapist || 'Unassigned',
      session: a.treatment || a.service || 'Physiotherapy Session',
      status: a.status,
      statusClass,
    };
  });

  const filteredSchedule =
    scheduleFilter === 'All'
      ? scheduleRows
      : scheduleFilter === 'Completed'
      ? scheduleRows.filter((r) => r.status === 'Completed')
      : scheduleRows.filter((r) => r.status !== 'Completed');

  // Beds grid
  const occAdmissions = admissions.filter((a) => a.status === 'Active');
  const bedsData =
    beds.length > 0
      ? beds.map((b) => ({
          id: b.id,
          status: occAdmissions.some((a) => a.bed === b.id)
            ? 'occupied'
            : b.status === 'Cleaning'
            ? 'cleaning'
            : 'ready',
        }))
      : Array.from({ length: 20 }, (_, i) => ({
          id: `B-${String(i + 1).padStart(2, '0')}`,
          status: 'ready',
        }));

  const occupiedCount = bedsData.filter((b) => b.status === 'occupied').length;
  const readyCount = bedsData.filter((b) => b.status === 'ready').length;
  const cleaningCount = bedsData.filter((b) => b.status === 'cleaning').length;

  // Donut chart values
  const cCircum = 282.74;
  const cashPct = totalColl > 0 ? Math.round((cashAmount / totalColl) * 100) : 0;
  const upiPct = totalColl > 0 ? Math.round((upiAmount / totalColl) * 100) : 0;
  const cardPct = totalColl > 0 ? Math.max(0, 100 - cashPct - upiPct) : 0;
  const cashStroke = (cashPct / 100) * cCircum;
  const upiStroke = (upiPct / 100) * cCircum;
  const cardStroke = (cardPct / 100) * cCircum;

  const StatCard = ({ colorClass, icon, label, value, sub }) => (
    <div className="stat-card-modern">
      <div className={`stat-icon-circle ${colorClass}`}>{icon}</div>
      <div className="stat-content">
        <span>{label}</span>
        <strong dangerouslySetInnerHTML={{ __html: value }} />
        <small>{sub}</small>
      </div>
    </div>
  );

  return (
    <>
      {/* Banner */}
      <div className="dash-banner">
        <div className="dash-title-wrap">
          <h1>Dashboard</h1>
          <p>Today's care, capacity and collections</p>
        </div>
        <div className="dash-controls">
          <div className="date-pill">
            <svg width="15" height="15" viewBox="0 0 24 24" fill="none" stroke="#64748b" strokeWidth="2">
              <rect x="3" y="4" width="18" height="18" rx="2" />
              <line x1="16" y1="2" x2="16" y2="6" />
              <line x1="8" y1="2" x2="8" y2="6" />
              <line x1="3" y1="10" x2="21" y2="10" />
            </svg>
            {new Date().toLocaleDateString('en-GB', { day: '2-digit', month: 'short', year: 'numeric' })}
          </div>
          <button className="light" onClick={() => navigate('/scheduling')}>
            📅 Book Session
          </button>
        </div>
      </div>

      {/* 5 Stat Cards */}
      <div className="stat-grid-5">
        <StatCard
          colorClass="blue"
          label="Appointments Today"
          value={String(todayAppsCount)}
          sub={`${completedApps} completed · ${upcomingApps} upcoming`}
          icon={
            <svg width="22" height="22" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2">
              <rect x="3" y="4" width="18" height="18" rx="2" />
              <line x1="16" y1="2" x2="16" y2="6" />
              <line x1="8" y1="2" x2="8" y2="6" />
              <line x1="3" y1="10" x2="21" y2="10" />
            </svg>
          }
        />
        <StatCard
          colorClass="teal"
          label="Occupied Beds"
          value={`${occBeds} <em>/ ${totalBeds}</em>`}
          sub={`${occPct}% occupancy`}
          icon={
            <svg width="22" height="22" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2">
              <path d="M2 4v16M2 8h18a2 2 0 0 1 2 2v10M2 17h20M6 8v9" />
            </svg>
          }
        />
        <StatCard
          colorClass="amber"
          label="Pending Notes"
          value={String(pendingNotes)}
          sub="Awaiting clinician sign-off"
          icon={
            <svg width="22" height="22" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2">
              <path d="M14 2H6a2 2 0 0 0-2 2v16a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2V8z" />
              <polyline points="14 2 14 8 20 8" />
              <line x1="16" y1="13" x2="8" y2="13" />
              <line x1="16" y1="17" x2="8" y2="17" />
            </svg>
          }
        />
        <StatCard
          colorClass="purple"
          label="Reviews Due"
          value={String(reviewsDue)}
          sub="Care plans to review"
          icon={
            <svg width="22" height="22" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2">
              <circle cx="12" cy="12" r="10" />
              <polyline points="12 6 12 12 16 14" />
            </svg>
          }
        />
        <StatCard
          colorClass="green"
          label="Collections Today"
          value={money(totalColl)}
          sub="Receipts including advances"
          icon={
            <svg width="22" height="22" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2">
              <path d="M6 3h12M6 8h12M6 13l8.5 8M6 13h3a4.5 4.5 0 0 0 0-9" />
            </svg>
          }
        />
      </div>

      {/* Middle: Schedule & Beds */}
      <div className="mid-grid">
        {/* Schedule */}
        <div className="card">
          <div className="card-header-flex">
            <h3>Today's Therapy Schedule</h3>
            <div className="filter-pills">
              {['All', 'Upcoming', 'Completed'].map((f) => (
                <button
                  key={f}
                  className={scheduleFilter === f ? 'active' : ''}
                  onClick={() => setScheduleFilter(f)}
                >
                  {f}
                </button>
              ))}
            </div>
          </div>
          <table className="schedule-table">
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
              {filteredSchedule.length === 0 ? (
                <tr>
                  <td colSpan={5} style={{ textAlign: 'center', padding: 32, color: '#94a3b8' }}>
                    No appointments scheduled for today.
                  </td>
                </tr>
              ) : (
                filteredSchedule.map((r, i) => (
                  <tr key={i}>
                    <td>
                      <b>{r.time}</b>
                    </td>
                    <td>
                      <b>{r.name}</b>
                      <small>{r.id}</small>
                    </td>
                    <td>{r.therapist}</td>
                    <td>{r.session}</td>
                    <td>
                      <span className={`badge-status ${r.statusClass}`}>{r.status}</span>
                    </td>
                  </tr>
                ))
              )}
            </tbody>
          </table>
        </div>

        {/* Bed Occupancy */}
        <div className="card">
          <div className="card-header-flex">
            <h3>Bed Occupancy</h3>
            <div className="bed-legend">
              <span>
                <span className="dot occupied" /> Occupied {occupiedCount}
              </span>
              <span>
                <span className="dot ready" /> Ready {readyCount}
              </span>
              <span>
                <span className="dot cleaning" /> Cleaning {cleaningCount}
              </span>
            </div>
          </div>
          <div className="bed-matrix-20">
            {bedsData.map((b) => (
              <div
                key={b.id}
                className={`bed-tile ${b.status}`}
                title={`Bed ${b.id} (${b.status})`}
                onClick={() => navigate('/admissions-beds')}
                style={{ cursor: 'pointer' }}
              >
                <span className="bed-tile-icon">
                  <svg width="22" height="22" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2">
                    <path d="M2 4v16M2 8h18a2 2 0 0 1 2 2v10M2 17h20M6 8v9" />
                  </svg>
                </span>
                <span className="bed-tile-id">{b.id}</span>
              </div>
            ))}
          </div>
        </div>
      </div>

      {/* Bottom: Care Tasks, Collections, Quick Actions */}
      <div className="bottom-grid">
        {/* Care Tasks */}
        <div className="card">
          <div className="card-header-flex">
            <h3>Care Tasks</h3>
            <button className="text" onClick={() => navigate('/nursing-ward')} style={{ fontSize: 12, fontWeight: 600 }}>
              View all →
            </button>
          </div>
          <div className="care-task-list">
            <a className="care-task-item" onClick={() => navigate('/clinical-assessment')} style={{ cursor: 'pointer' }}>
              <div className="care-task-icon red">
                <svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2">
                  <path d="M14 2H6a2 2 0 0 0-2 2v16a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2V8z" />
                  <polyline points="14 2 14 8 20 8" />
                </svg>
              </div>
              <span className="task-text">{pendingNotes} treatment notes awaiting sign-off</span>
              <span className="task-arrow">›</span>
            </a>
            <a className="care-task-item" onClick={() => navigate('/progress-outcomes')} style={{ cursor: 'pointer' }}>
              <div className="care-task-icon blue">
                <svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2">
                  <circle cx="12" cy="12" r="10" />
                  <polyline points="9 12 12 15 16 10" />
                </svg>
              </div>
              <span className="task-text">{reviewsDue} progress reviews due</span>
              <span className="task-arrow">›</span>
            </a>
            <a className="care-task-item" onClick={() => navigate('/nursing-ward')} style={{ cursor: 'pointer' }}>
              <div className="care-task-icon orange">
                <svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2">
                  <path d="M17 21v-2a4 4 0 0 0-4-4H5a4 4 0 0 0-4 4v2" />
                  <circle cx="9" cy="7" r="4" />
                </svg>
              </div>
              <span className="task-text">{handovers.length} nursing handovers recorded today</span>
              <span className="task-arrow">›</span>
            </a>
          </div>
        </div>

        {/* Collections Donut */}
        <div className="card">
          <div className="card-header-flex">
            <h3>Collections by Method</h3>
            <span
              style={{
                fontSize: 12,
                color: '#64748b',
                background: '#f8fafc',
                border: '1px solid #e2e8f0',
                borderRadius: 6,
                padding: '3px 8px',
                fontWeight: 500,
              }}
            >
              Today ⌄
            </span>
          </div>
          <div className="donut-wrap">
            <div className="donut-svg-box">
              <svg viewBox="0 0 120 120" style={{ width: 140, height: 140, transform: 'rotate(-90deg)' }}>
                <circle cx="60" cy="60" r="45" fill="transparent" stroke="#f1f5f9" strokeWidth="16" />
                {totalColl > 0 && (
                  <>
                    {cashPct > 0 && (
                      <circle
                        cx="60" cy="60" r="45" fill="transparent"
                        stroke="#10b981" strokeWidth="16"
                        strokeDasharray={`${cashStroke} ${cCircum}`}
                        strokeDashoffset="0"
                      />
                    )}
                    {upiPct > 0 && (
                      <circle
                        cx="60" cy="60" r="45" fill="transparent"
                        stroke="#0ea5e9" strokeWidth="16"
                        strokeDasharray={`${upiStroke} ${cCircum}`}
                        strokeDashoffset={-cashStroke}
                      />
                    )}
                    {cardPct > 0 && (
                      <circle
                        cx="60" cy="60" r="45" fill="transparent"
                        stroke="#8b5cf6" strokeWidth="16"
                        strokeDasharray={`${cardStroke} ${cCircum}`}
                        strokeDashoffset={-(cashStroke + upiStroke)}
                      />
                    )}
                  </>
                )}
              </svg>
              <div style={{ position: 'absolute', inset: 0, display: 'flex', flexDirection: 'column', alignItems: 'center', justifyContent: 'center', textAlign: 'center' }}>
                <span style={{ fontSize: 11, color: '#64748b', fontWeight: 500 }}>Total</span>
                <strong style={{ fontSize: 15, fontWeight: 750, color: '#0f172a' }}>{money(totalColl)}</strong>
              </div>
            </div>
            <div className="donut-legend">
              {[
                { label: 'Cash', color: '#10b981', amt: cashAmount, pct: cashPct },
                { label: 'UPI', color: '#0ea5e9', amt: upiAmount, pct: upiPct },
                { label: 'Card', color: '#8b5cf6', amt: cardAmount, pct: cardPct },
              ].map((row) => (
                <div key={row.label} className="donut-legend-row">
                  <span className="donut-legend-label">
                    <span className="dot" style={{ background: row.color }} /> {row.label}
                  </span>
                  <span className="donut-legend-val">{money(row.amt)}</span>
                  <span className="donut-legend-pct">{row.pct}%</span>
                </div>
              ))}
            </div>
          </div>
        </div>

        {/* Quick Actions */}
        <div className="card">
          <div className="card-header-flex">
            <h3>Quick Actions</h3>
          </div>
          <div className="quick-actions-grid">
            {[
              { label: 'Assessment', to: '/clinical-assessment', icon: '🩺' },
              { label: 'Care Plan', to: '/care-planning', icon: '📋' },
              { label: 'Admit Patient', to: '/admissions-beds', icon: '🛏' },
              { label: 'Receive Payment', to: '/billing-payments', icon: '💳' },
              { label: 'Home Programme', to: '/progress-outcomes', icon: '🏠' },
              { label: 'View Reports', to: '/reports', icon: '📊' },
            ].map((qa) => (
              <button
                key={qa.label}
                type="button"
                className="quick-action-tile"
                onClick={() => navigate(qa.to)}
              >
                <span className="icon">{qa.icon}</span>
                {qa.label}
              </button>
            ))}
          </div>
        </div>
      </div>
    </>
  );
}


import { useState } from 'react';
import { useAppState } from '../context/AppStateContext.jsx';

const today = () => new Date().toLocaleDateString('en-CA', { timeZone: 'Asia/Kolkata' });

export default function SchedulingPage() {
  const { appState: s, refresh } = useAppState();
  const [dateFilter, setDateFilter] = useState(today());
  const [statusFilter, setStatusFilter] = useState('All');

  const appointments = s?.appointments || [];
  const patients = s?.patients || [];
  const staff = s?.staff || [];

  const filtered = appointments.filter((a) => {
    const matchDate = !dateFilter || a.date === dateFilter;
    const matchStatus = statusFilter === 'All' || a.status === statusFilter;
    return matchDate && matchStatus;
  });

  return (
    <>
      <div className="dash-banner">
        <div className="dash-title-wrap">
          <h1>📅 Scheduling</h1>
          <p>Manage therapy appointments and sessions</p>
        </div>
        <button className="light" onClick={refresh}>🔄 Refresh</button>
      </div>

      <div className="card" style={{ marginBottom: 20 }}>
        <div style={{ display: 'flex', gap: 12, alignItems: 'center', flexWrap: 'wrap' }}>
          <label style={{ display: 'flex', alignItems: 'center', gap: 8, fontWeight: 500, fontSize: 13 }}>
            Date:
            <input
              type="date"
              value={dateFilter}
              onChange={(e) => setDateFilter(e.target.value)}
            />
          </label>
          <div className="filter-pills">
            {['All', 'Scheduled', 'Arrived', 'In Progress', 'Completed', 'Cancelled'].map((f) => (
              <button key={f} className={statusFilter === f ? 'active' : ''} onClick={() => setStatusFilter(f)}>
                {f}
              </button>
            ))}
          </div>
          <span className="badge teal">{filtered.length} appointments</span>
        </div>
      </div>

      <div className="card" style={{ padding: 0, overflow: 'hidden', borderRadius: 10 }}>
        <table className="schedule-table">
          <thead>
            <tr>
              <th>Time</th>
              <th>Patient</th>
              <th>Therapist</th>
              <th>Service</th>
              <th>Status</th>
            </tr>
          </thead>
          <tbody>
            {filtered.length === 0 ? (
              <tr>
                <td colSpan={5} style={{ textAlign: 'center', padding: 40, color: '#94a3b8' }}>
                  No appointments for selected filters.
                </td>
              </tr>
            ) : (
              filtered.map((a) => {
                const pt = patients.find((p) => p.id === a.patient);
                const th = staff.find((u) => u.id === a.therapist);
                const cls =
                  a.status === 'Completed' ? 'completed'
                  : a.status === 'In Progress' ? 'in-progress'
                  : a.status === 'Arrived' ? 'arrived'
                  : 'scheduled';
                return (
                  <tr key={a.id}>
                    <td><b>{a.time || '—'}</b></td>
                    <td>
                      <b>{pt?.name || 'Unknown'}</b>
                      <small>{a.patient?.slice(0, 8).toUpperCase()}</small>
                    </td>
                    <td>{th?.name || 'Unassigned'}</td>
                    <td>{a.treatment || a.service || 'Physiotherapy'}</td>
                    <td><span className={`badge-status ${cls}`}>{a.status}</span></td>
                  </tr>
                );
              })
            )}
          </tbody>
        </table>
      </div>
    </>
  );
}


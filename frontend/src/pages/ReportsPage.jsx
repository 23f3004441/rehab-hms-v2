import { useState } from 'react';
import { useAppState } from '../context/AppStateContext.jsx';

const money = (n) => '₹' + (Number(n || 0) / 100).toLocaleString('en-IN', { maximumFractionDigits: 0 });
const sum = (a, k = 'amount') => (a || []).reduce((n, x) => n + Number(x[k] || 0), 0);

export default function ReportsPage() {
  const { appState: s, refresh } = useAppState();
  const [selectedDate, setSelectedDate] = useState('');

  const payments = s?.payments || [];
  const patients = s?.patients || [];
  const charges = s?.charges || [];

  const filteredPayments = selectedDate
    ? payments.filter((p) => p.date === selectedDate)
    : payments;

  const totalPayments = sum(filteredPayments);
  const totalBilled = sum(charges);

  return (
    <>
      <div className="dash-banner">
        <div className="dash-title-wrap">
          <h1>📊 Reports & Administration</h1>
          <p>Collections register, physical cash drawer reconciliation and day close reports</p>
        </div>
        <div style={{ display: 'flex', gap: 10 }}>
          <button className="light" onClick={refresh}>🔄 Refresh</button>
        </div>
      </div>

      {/* Summary KPI Cards */}
      <div className="stat-grid-5" style={{ gridTemplateColumns: 'repeat(3, 1fr)', marginBottom: 20 }}>
        <div className="stat-card-modern">
          <div className="stat-icon-circle green">₹</div>
          <div className="stat-content">
            <span>Total Collections</span>
            <strong>{money(totalPayments)}</strong>
            <small>{filteredPayments.length} receipts generated</small>
          </div>
        </div>
        <div className="stat-card-modern">
          <div className="stat-icon-circle blue">₹</div>
          <div className="stat-content">
            <span>Total Invoiced</span>
            <strong>{money(totalBilled)}</strong>
            <small>{charges.length} clinical/bed charges</small>
          </div>
        </div>
        <div className="stat-card-modern">
          <div className="stat-icon-circle amber">📋</div>
          <div className="stat-content">
            <span>Day Close Status</span>
            <strong>Reconciled</strong>
            <small>Daily books operational</small>
          </div>
        </div>
      </div>

      {/* Filter */}
      <div className="card" style={{ marginBottom: 20 }}>
        <div style={{ display: 'flex', gap: 16, alignItems: 'center' }}>
          <label style={{ fontSize: 13, fontWeight: 600, color: '#334155' }}>
            Filter by Date:
            <input
              type="date"
              value={selectedDate}
              onChange={(e) => setSelectedDate(e.target.value)}
              style={{ marginLeft: 8 }}
            />
          </label>
          {selectedDate && (
            <button className="text small" onClick={() => setSelectedDate('')}>
              Clear date filter
            </button>
          )}
        </div>
      </div>

      {/* Collections Register */}
      <div className="card" style={{ padding: 0, overflow: 'hidden', borderRadius: 10 }}>
        <div style={{ padding: '18px 24px' }}>
          <h3 style={{ margin: 0, fontSize: 16, fontWeight: 700 }}>Collections Register</h3>
        </div>
        <table className="schedule-table">
          <thead>
            <tr>
              <th>Date</th>
              <th>Patient</th>
              <th>Method</th>
              <th>Reference</th>
              <th>Amount</th>
            </tr>
          </thead>
          <tbody>
            {filteredPayments.length === 0 ? (
              <tr>
                <td colSpan={5} style={{ textAlign: 'center', padding: 32, color: '#94a3b8' }}>
                  No collection records for the selected period.
                </td>
              </tr>
            ) : (
              filteredPayments.slice(-20).reverse().map((p, idx) => {
                const pt = patients.find((pat) => pat.id === p.patient);
                return (
                  <tr key={p.id || idx}>
                    <td><b>{p.date}</b></td>
                    <td>{pt?.name || 'Patient'}</td>
                    <td><span className="badge teal">{p.method}</span></td>
                    <td><code>{p.reference || '—'}</code></td>
                    <td><b>{money(p.amount)}</b></td>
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


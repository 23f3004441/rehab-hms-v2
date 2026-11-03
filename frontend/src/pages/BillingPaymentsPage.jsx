import { useState } from 'react';
import { useAppState } from '../context/AppStateContext.jsx';

const money = (n) => '₹' + (Number(n || 0) / 100).toLocaleString('en-IN', { maximumFractionDigits: 0 });
const sum = (a, k = 'amount') => (a || []).reduce((n, x) => n + Number(x[k] || 0), 0);

export default function BillingPaymentsPage() {
  const { appState: s, refresh } = useAppState();
  const patients = s?.patients || [];
  const [selectedPatientId, setSelectedPatientId] = useState(patients[0]?.id || '');
  const [paymentMethod, setPaymentMethod] = useState('All');

  const selectedPatient = patients.find((p) => p.id === selectedPatientId) || patients[0];
  const currentPatientId = selectedPatient?.id;

  const charges = (s?.charges || []).filter((c) => !currentPatientId || c.patient === currentPatientId);
  const payments = (s?.payments || []).filter((p) => !currentPatientId || p.patient === currentPatientId);

  const totalCharges = sum(charges);
  const totalReceipts = sum(payments);
  const balance = totalCharges - totalReceipts;

  const filteredPayments = (s?.payments || []).filter((p) => {
    if (paymentMethod !== 'All' && p.method !== paymentMethod) return false;
    return true;
  });

  return (
    <>
      <div className="dash-banner">
        <div className="dash-title-wrap">
          <h1>💳 Billing & Payments</h1>
          <p>Patient accounts, invoices, collections & receipts</p>
        </div>
        <div style={{ display: 'flex', gap: 10 }}>
          <button className="light" onClick={refresh}>🔄 Refresh</button>
        </div>
      </div>

      {/* Patient Picker Toolbar */}
      <div className="card" style={{ marginBottom: 20 }}>
        <div style={{ display: 'flex', gap: 16, alignItems: 'center', flexWrap: 'wrap' }}>
          <label style={{ fontWeight: 600, fontSize: 13, color: '#334155' }}>
            Select Patient:
            <select
              style={{ marginLeft: 8, padding: '6px 12px', borderRadius: 6, border: '1px solid #cbd5e1' }}
              value={selectedPatientId}
              onChange={(e) => setSelectedPatientId(e.target.value)}
            >
              {patients.map((p) => (
                <option key={p.id} value={p.id}>
                  {p.name} ({p.id.slice(0, 8).toUpperCase()})
                </option>
              ))}
            </select>
          </label>
          {selectedPatient && (
            <span className="badge teal" style={{ padding: '6px 12px' }}>
              Phone: {selectedPatient.phone || '—'}
            </span>
          )}
        </div>
      </div>

      {/* 3 Metric cards for Billing */}
      <div className="stat-grid-5" style={{ gridTemplateColumns: 'repeat(3, 1fr)', marginBottom: 20 }}>
        <div className="stat-card-modern">
          <div className="stat-icon-circle blue">₹</div>
          <div className="stat-content">
            <span>Total Charges</span>
            <strong>{money(totalCharges)}</strong>
            <small>{charges.length} line items</small>
          </div>
        </div>
        <div className="stat-card-modern">
          <div className="stat-icon-circle green">₹</div>
          <div className="stat-content">
            <span>Total Receipts</span>
            <strong>{money(totalReceipts)}</strong>
            <small>{payments.length} payments received</small>
          </div>
        </div>
        <div className="stat-card-modern">
          <div className="stat-icon-circle purple">₹</div>
          <div className="stat-content">
            <span>Outstanding Balance</span>
            <strong style={{ color: balance > 0 ? '#dc2626' : '#16a34a' }}>{money(balance)}</strong>
            <small>{balance > 0 ? 'Due from patient' : 'Account settled'}</small>
          </div>
        </div>
      </div>

      {/* Payments History */}
      <div className="card" style={{ padding: 0, overflow: 'hidden', borderRadius: 10 }}>
        <div style={{ padding: '18px 24px', display: 'flex', justifyContent: 'space-between', alignItems: 'center' }}>
          <h3 style={{ margin: 0, fontSize: 16, fontWeight: 700 }}>Recent Transactions</h3>
          <div className="filter-pills">
            {['All', 'Cash', 'UPI', 'Card'].map((m) => (
              <button
                key={m}
                className={paymentMethod === m ? 'active' : ''}
                onClick={() => setPaymentMethod(m)}
              >
                {m}
              </button>
            ))}
          </div>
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
                  No transactions found.
                </td>
              </tr>
            ) : (
              filteredPayments.slice(-15).reverse().map((pay, idx) => {
                const pt = patients.find((p) => p.id === pay.patient);
                return (
                  <tr key={pay.id || idx}>
                    <td>{pay.date || '—'}</td>
                    <td>
                      <b>{pt?.name || 'Patient'}</b>
                    </td>
                    <td>
                      <span className="badge teal">{pay.method}</span>
                    </td>
                    <td><code>{pay.reference || '—'}</code></td>
                    <td><b>{money(pay.amount)}</b></td>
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


import { useAppState } from '../context/AppStateContext.jsx';

export default function AdmissionsBedsPage() {
  const { appState: s, refresh } = useAppState();
  const beds = s?.beds || [];
  const admissions = (s?.admissions || []).filter((a) => a.status === 'Active');
  const patients = s?.patients || [];

  const bedsData = beds.map((b) => {
    const adm = admissions.find((a) => a.bed === b.id);
    const pt = adm ? patients.find((p) => p.id === adm.patient) : null;
    return { ...b, occupied: !!adm, patient: pt };
  });

  const occupiedCount = bedsData.filter((b) => b.occupied).length;
  const readyCount = bedsData.filter((b) => !b.occupied && b.status !== 'Cleaning').length;
  const cleaningCount = bedsData.filter((b) => b.status === 'Cleaning').length;

  return (
    <>
      <div className="dash-banner">
        <div className="dash-title-wrap">
          <h1>🛏 Admissions & Beds</h1>
          <p>Ward bed management and inpatient admissions</p>
        </div>
        <button className="light" onClick={refresh}>🔄 Refresh</button>
      </div>

      {/* Summary */}
      <div className="stat-grid-5" style={{ gridTemplateColumns: 'repeat(3, 1fr)', marginBottom: 20 }}>
        {[
          { label: 'Occupied', count: occupiedCount, color: '#10b981' },
          { label: 'Ready', count: readyCount, color: '#94a3b8' },
          { label: 'Cleaning', count: cleaningCount, color: '#f59e0b' },
        ].map((item) => (
          <div key={item.label} className="stat-card-modern">
            <div
              style={{
                width: 14,
                height: 14,
                borderRadius: '50%',
                background: item.color,
                flexShrink: 0,
              }}
            />
            <div className="stat-content">
              <span>{item.label}</span>
              <strong>{item.count}</strong>
            </div>
          </div>
        ))}
      </div>

      {/* Bed Grid */}
      <div className="card">
        <div className="card-header-flex">
          <h3>Ward Overview</h3>
          <div className="bed-legend">
            <span><span className="dot occupied" /> Occupied {occupiedCount}</span>
            <span><span className="dot ready" /> Ready {readyCount}</span>
            <span><span className="dot cleaning" /> Cleaning {cleaningCount}</span>
          </div>
        </div>
        <div className="bed-matrix-20">
          {bedsData.map((b) => {
            const status = b.occupied ? 'occupied' : b.status === 'Cleaning' ? 'cleaning' : 'ready';
            return (
              <div
                key={b.id}
                className={`bed-tile ${status}`}
                title={b.patient ? `${b.id}: ${b.patient.name}` : `${b.id}: ${status}`}
              >
                <span className="bed-tile-icon">
                  <svg width="22" height="22" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2">
                    <path d="M2 4v16M2 8h18a2 2 0 0 1 2 2v10M2 17h20M6 8v9" />
                  </svg>
                </span>
                <span className="bed-tile-id">{b.id}</span>
                {b.patient && (
                  <span style={{ fontSize: 9, color: '#0c1d2e', fontWeight: 600, textAlign: 'center', lineHeight: 1.2 }}>
                    {b.patient.name.split(' ')[0]}
                  </span>
                )}
              </div>
            );
          })}
        </div>
      </div>

      {/* Active Admissions Table */}
      <div className="card" style={{ marginTop: 20, padding: 0, overflow: 'hidden', borderRadius: 10 }}>
        <div style={{ padding: '18px 24px 0' }}>
          <h3 style={{ margin: 0, fontSize: 16, fontWeight: 700 }}>Active Admissions</h3>
        </div>
        <table className="schedule-table">
          <thead>
            <tr>
              <th>Patient</th>
              <th>Bed</th>
              <th>Admitted</th>
              <th>Status</th>
            </tr>
          </thead>
          <tbody>
            {admissions.length === 0 ? (
              <tr>
                <td colSpan={4} style={{ textAlign: 'center', padding: 32, color: '#94a3b8' }}>
                  No active admissions.
                </td>
              </tr>
            ) : (
              admissions.map((a) => {
                const pt = patients.find((p) => p.id === a.patient);
                return (
                  <tr key={a.id}>
                    <td>
                      <b>{pt?.name || 'Unknown'}</b>
                    </td>
                    <td>{a.bed || '—'}</td>
                    <td>{a.date || '—'}</td>
                    <td>
                      <span className="badge-status in-progress">Active</span>
                    </td>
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


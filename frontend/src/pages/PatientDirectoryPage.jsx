import { useState } from 'react';
import { useNavigate } from 'react-router-dom';
import { useAppState } from '../context/AppStateContext.jsx';

export default function PatientDirectoryPage() {
  const { appState: s, refresh } = useAppState();
  const navigate = useNavigate();
  const [search, setSearch] = useState('');
  const [careFilter, setCareFilter] = useState('All');
  const [statusFilter, setStatusFilter] = useState('All');

  const patients = s?.patients || [];
  const admissions = s?.admissions || [];

  const filtered = patients.filter((p) => {
    const term = search.toLowerCase();
    const matchSearch =
      !term ||
      p.name?.toLowerCase().includes(term) ||
      p.phone?.includes(term) ||
      p.id?.toLowerCase().includes(term);
    const isAdmitted = admissions.some((a) => a.patient === p.id && a.status === 'Active');
    const matchCare =
      careFilter === 'All' ||
      (careFilter === 'Inpatient' && isAdmitted) ||
      (careFilter === 'Outpatient' && !isAdmitted);
    return matchSearch && matchCare;
  });

  return (
    <>
      <div className="dash-banner">
        <div className="dash-title-wrap">
          <h1>Patient Directory</h1>
          <p>{patients.length} registered patients</p>
        </div>
        <div style={{ display: 'flex', gap: 10 }}>
          <button className="light" onClick={refresh}>🔄 Refresh</button>
          <button className="primary" onClick={() => navigate('/patients/new')}>+ New Registration</button>
        </div>
      </div>

      {/* Filters */}
      <div className="card" style={{ marginBottom: 20 }}>
        <div style={{ display: 'flex', gap: 12, alignItems: 'center', flexWrap: 'wrap' }}>
          <input
            placeholder="Search by name, phone or ID…"
            value={search}
            onChange={(e) => setSearch(e.target.value)}
            style={{ flex: 1, minWidth: 220 }}
          />
          <div className="filter-pills">
            {['All', 'Outpatient', 'Inpatient'].map((f) => (
              <button key={f} className={careFilter === f ? 'active' : ''} onClick={() => setCareFilter(f)}>
                {f}
              </button>
            ))}
          </div>
          <span className="badge teal">{filtered.length} patients</span>
        </div>
      </div>

      <div className="card" style={{ padding: 0, overflow: 'hidden', borderRadius: 10 }}>
        <table className="schedule-table">
          <thead>
            <tr>
              <th>Name</th>
              <th>Age / Sex</th>
              <th>Phone</th>
              <th>Concern</th>
              <th>Care Setting</th>
              <th>Actions</th>
            </tr>
          </thead>
          <tbody>
            {filtered.length === 0 ? (
              <tr>
                <td colSpan={6} style={{ textAlign: 'center', padding: 40, color: '#94a3b8' }}>
                  No patients found.
                </td>
              </tr>
            ) : (
              filtered.map((p) => {
                const isAdmitted = admissions.some((a) => a.patient === p.id && a.status === 'Active');
                return (
                  <tr key={p.id}>
                    <td>
                      <b>{p.name}</b>
                      <small>{p.id?.slice(0, 8).toUpperCase()}</small>
                    </td>
                    <td>{p.age ? `${p.age}y` : '—'} / {p.sex || '—'}</td>
                    <td>{p.phone || '—'}</td>
                    <td style={{ maxWidth: 200, overflow: 'hidden', textOverflow: 'ellipsis', whiteSpace: 'nowrap' }}>
                      {p.concern || '—'}
                    </td>
                    <td>
                      <span className={`badge-status ${isAdmitted ? 'in-progress' : 'scheduled'}`}>
                        {isAdmitted ? 'Inpatient' : 'Outpatient'}
                      </span>
                    </td>
                    <td>
                      <button
                        className="small light"
                        onClick={() => navigate(`/patients/${p.id}`)}
                      >
                        View Profile
                      </button>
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


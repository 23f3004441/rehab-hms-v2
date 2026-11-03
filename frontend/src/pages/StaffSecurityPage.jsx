import { useState } from 'react';
import { useAppState } from '../context/AppStateContext.jsx';

const roleLabels = {
  admin: 'Centre Admin',
  reception: 'Reception Staff',
  clinical_lead: 'Clinical Lead',
  therapist: 'Physiotherapist',
  nurse: 'Nursing Staff',
  accounts: 'Accounts & Billing',
};

export default function StaffSecurityPage() {
  const { appState: s, refresh } = useAppState();
  const [activeTab, setActiveTab] = useState('users');
  const [searchTerm, setSearchTerm] = useState('');

  const staff = s?.staff || [];
  const roles = s?.roles || [];

  const filteredStaff = staff.filter((u) => {
    const term = searchTerm.toLowerCase();
    const roleName = roleLabels[u.role] || u.role;
    return (
      (u.name || '').toLowerCase().includes(term) ||
      (u.username || '').toLowerCase().includes(term) ||
      roleName.toLowerCase().includes(term)
    );
  });

  return (
    <>
      <div className="dash-banner">
        <div className="dash-title-wrap">
          <h1>🛡️ Staff & Security</h1>
          <p>User accounts, role configurations, access permissions & audit</p>
        </div>
        <div style={{ display: 'flex', gap: 10 }}>
          <button className="light" onClick={refresh}>🔄 Refresh</button>
        </div>
      </div>

      <div style={{ display: 'flex', gap: 12, marginBottom: 20 }}>
        <button
          className={activeTab === 'users' ? 'primary' : 'light'}
          onClick={() => setActiveTab('users')}
        >
          Staff Accounts ({staff.length})
        </button>
        <button
          className={activeTab === 'roles' ? 'primary' : 'light'}
          onClick={() => setActiveTab('roles')}
        >
          Roles & Permissions ({roles.length || 6})
        </button>
      </div>

      {activeTab === 'users' ? (
        <>
          <div className="card" style={{ marginBottom: 16 }}>
            <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center' }}>
              <input
                placeholder="Filter by name, username or role..."
                value={searchTerm}
                onChange={(e) => setSearchTerm(e.target.value)}
                style={{ width: 340 }}
              />
              <span className="badge teal">{filteredStaff.length} staff accounts</span>
            </div>
          </div>

          <div className="card" style={{ padding: 0, overflow: 'hidden', borderRadius: 10 }}>
            <table className="schedule-table">
              <thead>
                <tr>
                  <th>Name</th>
                  <th>Username</th>
                  <th>Role</th>
                  <th>Status</th>
                </tr>
              </thead>
              <tbody>
                {filteredStaff.length === 0 ? (
                  <tr>
                    <td colSpan={4} style={{ textAlign: 'center', padding: 32, color: '#64748b' }}>
                      No staff accounts found.
                    </td>
                  </tr>
                ) : (
                  filteredStaff.map((u) => (
                    <tr key={u.id || u.username}>
                      <td><b>{u.name}</b></td>
                      <td><code>@{u.username}</code></td>
                      <td>
                        <span className={`badge role-${u.role}`}>
                          {roleLabels[u.role] || u.role}
                        </span>
                      </td>
                      <td>
                        <span className={`badge ${u.active !== false ? 'teal' : 'inactive'}`}>
                          {u.active !== false ? 'Active' : 'Inactive'}
                        </span>
                      </td>
                    </tr>
                  ))
                )}
              </tbody>
            </table>
          </div>
        </>
      ) : (
        <div className="card" style={{ padding: 0, overflow: 'hidden', borderRadius: 10 }}>
          <div style={{ padding: '18px 24px' }}>
            <h3 style={{ margin: 0, fontSize: 16, fontWeight: 700 }}>System Roles</h3>
          </div>
          <table className="schedule-table">
            <thead>
              <tr>
                <th>Role ID</th>
                <th>Role Name</th>
                <th>Patient Scope</th>
                <th>Description</th>
              </tr>
            </thead>
            <tbody>
              {roles.length > 0 ? (
                roles.map((r) => (
                  <tr key={r.id}>
                    <td><code>{r.id}</code></td>
                    <td><b>{r.name}</b></td>
                    <td><span className="badge teal">{r.patient_scope || 'all'}</span></td>
                    <td style={{ color: '#64748b' }}>{r.description || '—'}</td>
                  </tr>
                ))
              ) : (
                Object.entries(roleLabels).map(([id, name]) => (
                  <tr key={id}>
                    <td><code>{id}</code></td>
                    <td><b>{name}</b></td>
                    <td><span className="badge teal">all</span></td>
                    <td style={{ color: '#64748b' }}>Standard system role</td>
                  </tr>
                ))
              )}
            </tbody>
          </table>
        </div>
      )}
    </>
  );
}


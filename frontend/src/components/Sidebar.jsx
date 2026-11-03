import { useState } from 'react';
import { NavLink, useNavigate } from 'react-router-dom';
import { useAuth } from '../context/AuthContext.jsx';

const NAV_ITEMS = [
  {
    id: 'dashboard',
    label: 'Dashboard',
    to: '/dashboard',
    roles: ['admin', 'reception', 'clinical_lead', 'therapist', 'nurse', 'accounts'],
    icon: (
      <svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2">
        <path d="M3 9l9-7 9 7v11a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2z" />
        <polyline points="9 22 9 12 15 12 15 22" />
      </svg>
    ),
  },
  {
    id: 'patient-management',
    label: 'Patient Management',
    roles: ['admin', 'reception', 'clinical_lead', 'therapist'],
    icon: (
      <svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2">
        <rect x="3" y="4" width="18" height="16" rx="2" />
        <path d="M7 8h10M7 12h10M7 16h6" />
      </svg>
    ),
    children: [
      { id: 'patient-dir', label: 'Patient Directory', to: '/patients' },
      { id: 'patient-new', label: 'New Registration', to: '/patients/new' },
    ],
  },
  {
    id: 'clinical-assessment',
    label: 'Clinical Assessment',
    to: '/clinical-assessment',
    roles: ['admin', 'clinical_lead', 'therapist'],
    icon: (
      <svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2">
        <path d="M16 4h2a2 2 0 0 1 2 2v14a2 2 0 0 1-2 2H6a2 2 0 0 1-2-2V6a2 2 0 0 1 2-2h2" />
        <rect x="8" y="2" width="8" height="4" rx="1" />
        <path d="M9 14l2 2 4-4" />
      </svg>
    ),
  },
  {
    id: 'care-planning',
    label: 'Care Planning',
    to: '/care-planning',
    roles: ['admin', 'clinical_lead', 'therapist'],
    icon: (
      <svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2">
        <path d="M14 2H6a2 2 0 0 0-2 2v16a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2V8z" />
        <polyline points="14 2 14 8 20 8" />
        <line x1="16" y1="13" x2="8" y2="13" />
        <line x1="16" y1="17" x2="8" y2="17" />
      </svg>
    ),
  },
  {
    id: 'scheduling',
    label: 'Scheduling',
    to: '/scheduling',
    roles: ['admin', 'reception', 'clinical_lead', 'therapist'],
    icon: (
      <svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2">
        <rect x="3" y="4" width="18" height="18" rx="2" />
        <line x1="16" y1="2" x2="16" y2="6" />
        <line x1="8" y1="2" x2="8" y2="6" />
        <line x1="3" y1="10" x2="21" y2="10" />
      </svg>
    ),
  },
  {
    id: 'therapy-sessions',
    label: 'Therapy Sessions',
    to: '/therapy-sessions',
    roles: ['admin', 'clinical_lead', 'therapist'],
    icon: (
      <svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2">
        <circle cx="12" cy="5" r="2" />
        <path d="M10 22l4-8 4 3-4-8-4 1-2 5" />
      </svg>
    ),
  },
  {
    id: 'progress-outcomes',
    label: 'Progress & Outcomes',
    to: '/progress-outcomes',
    roles: ['admin', 'clinical_lead', 'therapist'],
    icon: (
      <svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2">
        <line x1="18" y1="20" x2="18" y2="10" />
        <line x1="12" y1="20" x2="12" y2="4" />
        <line x1="6" y1="20" x2="6" y2="14" />
      </svg>
    ),
  },
  {
    id: 'admissions-beds',
    label: 'Admissions & Beds',
    to: '/admissions-beds',
    roles: ['admin', 'reception', 'clinical_lead', 'nurse'],
    icon: (
      <svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2">
        <path d="M2 4v16M2 8h18a2 2 0 0 1 2 2v10M2 17h20M6 8v9" />
      </svg>
    ),
  },
  {
    id: 'nursing-ward',
    label: 'Nursing & Ward Care',
    to: '/nursing-ward',
    roles: ['admin', 'clinical_lead', 'nurse'],
    icon: (
      <svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2">
        <path d="M22 12h-4l-3 9L9 3l-3 9H2" />
      </svg>
    ),
  },
  {
    id: 'billing-payments',
    label: 'Billing & Payments',
    to: '/billing-payments',
    roles: ['admin', 'accounts'],
    icon: (
      <svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2">
        <rect x="1" y="4" width="22" height="16" rx="2" />
        <line x1="1" y1="10" x2="23" y2="10" />
      </svg>
    ),
  },
  {
    id: 'staff-security',
    label: 'Staff & Security',
    to: '/staff-security',
    roles: ['admin'],
    icon: (
      <svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2">
        <path d="M12 22s8-4 8-10V5l-8-3-8 3v7c0 6 8 10 8 10z" />
      </svg>
    ),
  },
  {
    id: 'reports',
    label: 'Reports',
    to: '/reports',
    roles: ['admin', 'accounts'],
    icon: (
      <svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2">
        <path d="M14 2H6a2 2 0 0 0-2 2v16a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2V8z" />
        <polyline points="14 2 14 8 20 8" />
        <path d="M9 15l2 2 4-4" />
      </svg>
    ),
  },
];

export default function Sidebar() {
  const { user, logout } = useAuth();
  const navigate = useNavigate();
  const [openGroups, setOpenGroups] = useState({ 'patient-management': true });

  const role = user?.role || '';

  function toggleGroup(id) {
    setOpenGroups((prev) => ({ ...prev, [id]: !prev[id] }));
  }

  function handleLogout() {
    logout().then(() => navigate('/login'));
  }

  const visible = NAV_ITEMS.filter((item) => !item.roles || item.roles.includes(role));

  return (
    <aside>
      <div className="brand-hospai">
        <div className="brand-cross-icon">
          <img src="/hospai-cross.png" alt="" width="32" height="32" />
        </div>
        <div>
          <div className="brand-title">
            Hosp<span>AI</span>
          </div>
          <div className="brand-subtitle">Healthcare Workspace</div>
        </div>
      </div>

      <nav>
        {visible.map((item) => {
          if (item.children) {
            const open = !!openGroups[item.id];
            return (
              <div key={item.id}>
                <button
                  className="nav"
                  onClick={() => toggleGroup(item.id)}
                  style={{ width: '100%' }}
                >
                  <span>{item.icon}</span>
                  {item.label}
                  <span style={{ marginLeft: 'auto', fontSize: 10 }}>{open ? '▲' : '▼'}</span>
                </button>
                {open && (
                  <div style={{ paddingLeft: 14 }}>
                    {item.children.map((child) => (
                      <NavLink
                        key={child.id}
                        to={child.to}
                        className={({ isActive }) => 'nav' + (isActive ? ' active' : '')}
                        style={{ display: 'flex', alignItems: 'center', gap: 10, textDecoration: 'none' }}
                      >
                        <span style={{ fontSize: 14, color: '#728ea2' }}>•</span>
                        {child.label}
                      </NavLink>
                    ))}
                  </div>
                )}
              </div>
            );
          }
          return (
            <NavLink
              key={item.id}
              to={item.to}
              className={({ isActive }) => 'nav' + (isActive ? ' active' : '')}
              style={{ display: 'flex', alignItems: 'center', gap: 12, textDecoration: 'none' }}
            >
              <span>{item.icon}</span>
              {item.label}
            </NavLink>
          );
        })}
      </nav>

      <div className="sidebar-bottom">
        <div style={{ display: 'flex', alignItems: 'center', marginBottom: 10 }}>
          <span className="presence" />
          <span style={{ fontWeight: 600, color: '#c3d5e3', fontSize: 13 }}>{user?.name}</span>
        </div>
        <div style={{ color: '#64748b', fontSize: 11, marginBottom: 8 }}>
          {user?.role?.replace(/_/g, ' ').replace(/\b\w/g, (l) => l.toUpperCase())}
        </div>
        <button className="sidebar-link" onClick={handleLogout}>
          Sign out
        </button>
      </div>
    </aside>
  );
}


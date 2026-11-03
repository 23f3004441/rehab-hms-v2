import { useState } from 'react';
import { useNavigate } from 'react-router-dom';
import { useAuth } from '../context/AuthContext.jsx';
import { useAppState } from '../context/AppStateContext.jsx';

export default function Header() {
  const { user, logout } = useAuth();
  const { appState, refresh } = useAppState();
  const navigate = useNavigate();
  const [search, setSearch] = useState('');

  const centreName = appState?.settings?.name || 'Restore Physiotherapy & Rehab';
  const initials = user?.name
    ? user.name
        .split(' ')
        .slice(0, 2)
        .map((w) => w[0])
        .join('')
        .toUpperCase()
    : '?';

  function handleLogout() {
    logout().then(() => navigate('/login'));
  }

  return (
    <header>
      <div className="header-centre-name">{centreName}</div>

      <div className="header-search">
        <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="#94a3b8" strokeWidth="2">
          <circle cx="11" cy="11" r="8" />
          <line x1="21" y1="21" x2="16.65" y2="16.65" />
        </svg>
        <input
          placeholder="Search patients, staff…"
          value={search}
          onChange={(e) => setSearch(e.target.value)}
        />
      </div>

      <div className="header-right">
        <button className="header-notif" title="Notifications" onClick={refresh}>
          <svg width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2">
            <path d="M18 8A6 6 0 0 0 6 8c0 7-3 9-3 9h18s-3-2-3-9" />
            <path d="M13.73 21a2 2 0 0 1-3.46 0" />
          </svg>
        </button>

        <button className="header-user-btn" onClick={handleLogout} title="Sign out">
          <div className="user-avatar">{initials}</div>
          <div style={{ textAlign: 'left' }}>
            <div style={{ fontSize: 13, fontWeight: 600, color: '#0f172a' }}>{user?.name}</div>
            <div style={{ fontSize: 11, color: '#64748b' }}>
              {user?.role?.replace(/_/g, ' ').replace(/\b\w/g, (l) => l.toUpperCase())}
            </div>
          </div>
        </button>
      </div>
    </header>
  );
}


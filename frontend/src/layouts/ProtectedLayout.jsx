import { useEffect } from 'react';
import { Outlet, Navigate, useNavigate } from 'react-router-dom';
import { useAuth } from '../context/AuthContext.jsx';
import { useAppState } from '../context/AppStateContext.jsx';
import Sidebar from '../components/Sidebar.jsx';
import Header from '../components/Header.jsx';

export default function ProtectedLayout() {
  const { user, logout } = useAuth();
  const { refresh } = useAppState();
  const navigate = useNavigate();

  useEffect(() => {
    if (user) {
      refresh().catch(() => {
        // state endpoint failed – could be backend down; ignore for now
      });
    }
  }, [user, refresh]);

  if (!user) {
    return <Navigate to="/login" replace />;
  }

  return (
    <div style={{ display: 'flex', minHeight: '100vh' }}>
      <Sidebar />
      <div className="main">
        <Header />
        <main>
          <Outlet />
        </main>
      </div>
    </div>
  );
}


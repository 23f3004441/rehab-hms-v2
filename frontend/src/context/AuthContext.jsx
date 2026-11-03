/**
 * Auth context – JWT-based auth.
 * Token + user stored in localStorage; cleared on logout.
 */
import { createContext, useContext, useState, useCallback } from 'react';
import { apiRequest } from '../lib/api.js';

const AuthContext = createContext(null);

export function AuthProvider({ children }) {
  const [user, setUser] = useState(() => {
    try {
      const raw = localStorage.getItem('hms_user');
      return raw ? JSON.parse(raw) : null;
    } catch {
      return null;
    }
  });

  const login = useCallback(async (username, password) => {
    // POST to /api/auth/login-jwt → { token, user }
    const data = await apiRequest('/auth/login-jwt', {
      method: 'POST',
      body: JSON.stringify({ username, password }),
    });
    const { token, user: u } = data;
    localStorage.setItem('jwt_token', token);
    localStorage.setItem('hms_user', JSON.stringify(u));
    setUser(u);
    return u;
  }, []);

  const logout = useCallback(async () => {
    try {
      await apiRequest('/auth/logout-jwt', { method: 'POST' });
    } catch {
      // ignore – client always clears
    }
    localStorage.removeItem('jwt_token');
    localStorage.removeItem('hms_user');
    setUser(null);
  }, []);

  const updateUser = useCallback((updated) => {
    localStorage.setItem('hms_user', JSON.stringify(updated));
    setUser(updated);
  }, []);

  return (
    <AuthContext.Provider value={{ user, login, logout, updateUser }}>
      {children}
    </AuthContext.Provider>
  );
}

export function useAuth() {
  const ctx = useContext(AuthContext);
  if (!ctx) throw new Error('useAuth must be inside AuthProvider');
  return ctx;
}

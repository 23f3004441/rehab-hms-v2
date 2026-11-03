/**
 * AppState context – loads and caches global application state (/api/state).
 */
import { createContext, useContext, useState, useCallback } from 'react';
import { api } from '../lib/api.js';

const AppStateContext = createContext(null);

export function AppStateProvider({ children }) {
  const [appState, setAppState] = useState(null);
  const [loading, setLoading] = useState(false);

  const refresh = useCallback(async () => {
    setLoading(true);
    try {
      const data = await api.get('/state');
      setAppState(data);
    } catch (err) {
      console.error('Failed to load app state:', err);
    } finally {
      setLoading(false);
    }
  }, []);

  return (
    <AppStateContext.Provider value={{ appState, refresh, loading }}>
      {children}
    </AppStateContext.Provider>
  );
}

export function useAppState() {
  const ctx = useContext(AppStateContext);
  if (!ctx) throw new Error('useAppState must be inside AppStateProvider');
  return ctx;
}


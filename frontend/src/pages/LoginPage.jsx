import { useState } from 'react';
import { useNavigate } from 'react-router-dom';
import { useAuth } from '../context/AuthContext.jsx';

const DUMMY_ACCOUNTS = [
  { username: 'admin', password: 'Admin@123456', role: 'Centre Admin' },
  { username: 'doctor', password: 'Doctor@123456', role: 'Clinical Lead' },
  { username: 'therapist', password: 'Therapy@123456', role: 'Physiotherapist' },
  { username: 'nurse', password: 'Nurse@123456', role: 'Nursing Staff' },
  { username: 'reception', password: 'Reception@123456', role: 'Reception' },
  { username: 'accounts', password: 'Accounts@123456', role: 'Accounts & Billing' },
];

function getLandingPage(role) {
  if (role === 'admin') return '/dashboard';
  if (role === 'clinical_lead') return '/clinical-assessment';
  if (role === 'therapist') return '/therapy-sessions';
  if (role === 'nurse') return '/nursing-ward';
  if (role === 'reception') return '/patients';
  if (role === 'accounts') return '/billing-payments';
  return '/dashboard';
}

export default function LoginPage() {
  const { login } = useAuth();
  const navigate = useNavigate();
  const [username, setUsername] = useState('');
  const [password, setPassword] = useState('');
  const [error, setError] = useState('');
  const [loading, setLoading] = useState(false);

  async function handleSubmit(e) {
    e.preventDefault();
    setError('');
    setLoading(true);
    try {
      const user = await login(username.trim(), password);
      navigate(getLandingPage(user.role), { replace: true });
    } catch (err) {
      setError(err.message || 'Invalid username or password.');
    } finally {
      setLoading(false);
    }
  }

  function quickLogin(acc) {
    setUsername(acc.username);
    setPassword(acc.password);
  }

  return (
    <div className="login-shell">
      <div className="login-brand">
        <div className="login-logo-card">
          <img src="/logo-dark.png" alt="HospAI Logo" className="login-logo-img" />
        </div>
        <br />
        <span className="eyebrow" style={{ color: '#2dd4bf', fontWeight: 700, letterSpacing: 1 }}>
          HOSPAI · HEALTHCARE WORKSPACE
        </span>
        <p className="login-sub">
          Connected care · One patient record.
          <br />
          Sign in to your centre workspace.
        </p>
      </div>

      <div style={{ display: 'flex', flexDirection: 'column', gap: 16, maxWidth: 400, width: '100%' }}>
        <form className="card" onSubmit={handleSubmit}>
          <h2>Staff sign in</h2>
          <p>Use your individual credentials assigned by centre administration.</p>

          <label>
            Username
            <input
              name="username"
              autoComplete="username"
              required
              value={username}
              onChange={(e) => setUsername(e.target.value)}
            />
          </label>

          <label>
            Password
            <input
              name="password"
              type="password"
              autoComplete="current-password"
              required
              value={password}
              onChange={(e) => setPassword(e.target.value)}
            />
          </label>

          {error && (
            <p role="alert" style={{ color: '#ef4444', margin: '4px 0' }}>
              {error}
            </p>
          )}

          <button
            className="primary"
            type="submit"
            disabled={loading}
            style={{ width: '100%', padding: '11px', fontSize: 14 }}
          >
            {loading ? 'Signing in…' : 'Sign in'}
          </button>
        </form>

        {/* Demo credentials panel */}
        <div
          className="card"
          style={{ padding: '16px 20px', background: '#0c1d2e', border: '1px solid #1e3a52' }}
        >
          <p
            style={{
              margin: '0 0 10px',
              color: '#94a3b8',
              fontSize: 11,
              fontWeight: 600,
              letterSpacing: 1,
              textTransform: 'uppercase',
            }}
          >
            Demo — click to fill
          </p>
          <div style={{ display: 'flex', flexDirection: 'column', gap: 6 }}>
            {DUMMY_ACCOUNTS.map((acc) => (
              <button
                key={acc.username}
                type="button"
                onClick={() => quickLogin(acc)}
                style={{
                  display: 'flex',
                  justifyContent: 'space-between',
                  alignItems: 'center',
                  background: '#152e48',
                  border: '1px solid #1e3a52',
                  borderRadius: 8,
                  padding: '7px 12px',
                  color: '#c3d5e3',
                  fontSize: 12,
                  cursor: 'pointer',
                  textAlign: 'left',
                }}
              >
                <span style={{ fontWeight: 600 }}>{acc.username}</span>
                <span style={{ color: '#64748b' }}>{acc.role}</span>
              </button>
            ))}
          </div>
        </div>
      </div>
    </div>
  );
}


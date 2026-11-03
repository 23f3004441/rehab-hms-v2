/**
 * Generic placeholder page – used for pages not yet fully migrated.
 * Shows the page name, relevant data from appState, and a notice.
 */
import { useAppState } from '../context/AppStateContext.jsx';

export default function PlaceholderPage({ title, description, icon }) {
  const { appState: s, refresh } = useAppState();

  return (
    <>
      <div className="dash-banner">
        <div className="dash-title-wrap">
          <h1>
            {icon && <span style={{ marginRight: 8 }}>{icon}</span>}
            {title}
          </h1>
          {description && <p>{description}</p>}
        </div>
        <button className="light" onClick={refresh}>
          🔄 Refresh
        </button>
      </div>

      <div
        className="card"
        style={{
          display: 'flex',
          flexDirection: 'column',
          alignItems: 'center',
          justifyContent: 'center',
          padding: 60,
          gap: 16,
          color: '#64748b',
          textAlign: 'center',
        }}
      >
        <svg width="56" height="56" viewBox="0 0 24 24" fill="none" stroke="#cbd5e1" strokeWidth="1.5">
          <path d="M14 2H6a2 2 0 0 0-2 2v16a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2V8z" />
          <polyline points="14 2 14 8 20 8" />
          <line x1="16" y1="13" x2="8" y2="13" />
          <line x1="16" y1="17" x2="8" y2="17" />
        </svg>
        <p style={{ fontSize: 16, fontWeight: 600, color: '#334155' }}>
          {title} — Full implementation coming
        </p>
        <p style={{ maxWidth: 440, fontSize: 13 }}>
          This page is being migrated from the original vanilla JS app. Core functionality is preserved in the
          backend — connect to{' '}
          <code style={{ background: '#f1f5f9', padding: '2px 6px', borderRadius: 4 }}>
            /api/state
          </code>{' '}
          and{' '}
          <code style={{ background: '#f1f5f9', padding: '2px 6px', borderRadius: 4 }}>
            /api/actions/&lt;action&gt;
          </code>{' '}
          to wire up all actions.
        </p>
      </div>
    </>
  );
}


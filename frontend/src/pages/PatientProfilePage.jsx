import { useParams, useNavigate } from 'react-router-dom';
import { useAppState } from '../context/AppStateContext.jsx';

export default function PatientProfilePage() {
  const { id } = useParams();
  const { appState: s } = useAppState();
  const navigate = useNavigate();

  const patient = (s?.patients || []).find((p) => p.id === id);
  const admission = (s?.admissions || []).find(
    (a) => a.patient === id && a.status === 'Active'
  );
  const plans = (s?.plans || []).filter((p) => p.patient === id);
  const appointments = (s?.appointments || []).filter((a) => a.patient === id);

  if (!patient) {
    return (
      <div className="card" style={{ padding: 40, textAlign: 'center', color: '#64748b' }}>
        <p>Patient not found or still loading.</p>
        <button className="light" onClick={() => navigate('/patients')}>
          ← Back to Directory
        </button>
      </div>
    );
  }

  return (
    <>
      <div className="dash-banner">
        <div className="dash-title-wrap">
          <h1>Patient Profile</h1>
          <p>{patient.name}</p>
        </div>
        <button className="light" onClick={() => navigate('/patients')}>
          ← Back
        </button>
      </div>

      <div style={{ display: 'grid', gridTemplateColumns: '1fr 1fr', gap: 20 }}>
        {/* Demographics */}
        <div className="card profile-section-card">
          <h3 style={{ margin: '0 0 16px', fontSize: 16, fontWeight: 700 }}>Demographics</h3>
          <table className="schedule-table">
            <tbody>
              {[
                ['Full Name', patient.name],
                ['Age', patient.age ? `${patient.age} years` : '—'],
                ['Sex', patient.sex || '—'],
                ['Phone', patient.phone || '—'],
                ['Concern', patient.concern || '—'],
                ['Care Setting', admission ? 'Inpatient' : 'Outpatient'],
              ].map(([label, val]) => (
                <tr key={label}>
                  <td style={{ color: '#64748b', width: 140 }}>{label}</td>
                  <td>
                    <b>{val}</b>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>

        {/* Active Plans */}
        <div className="card profile-section-card">
          <h3 style={{ margin: '0 0 16px', fontSize: 16, fontWeight: 700 }}>Care Plans</h3>
          {plans.length === 0 ? (
            <p style={{ color: '#94a3b8', fontSize: 13 }}>No care plans recorded.</p>
          ) : (
            <table className="schedule-table">
              <thead>
                <tr>
                  <th>Goal</th>
                  <th>Status</th>
                  <th>Review</th>
                </tr>
              </thead>
              <tbody>
                {plans.map((plan) => (
                  <tr key={plan.id}>
                    <td>{plan.goal || '—'}</td>
                    <td>
                      <span className={`badge-status ${plan.status === 'Active' ? 'in-progress' : 'completed'}`}>
                        {plan.status}
                      </span>
                    </td>
                    <td>{plan.review || '—'}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          )}
        </div>

        {/* Appointments */}
        <div className="card profile-section-card" style={{ gridColumn: '1 / -1' }}>
          <h3 style={{ margin: '0 0 16px', fontSize: 16, fontWeight: 700 }}>Appointment History</h3>
          {appointments.length === 0 ? (
            <p style={{ color: '#94a3b8', fontSize: 13 }}>No appointments recorded.</p>
          ) : (
            <table className="schedule-table">
              <thead>
                <tr>
                  <th>Date</th>
                  <th>Time</th>
                  <th>Service</th>
                  <th>Status</th>
                </tr>
              </thead>
              <tbody>
                {appointments.slice(-10).reverse().map((a) => (
                  <tr key={a.id}>
                    <td>{a.date}</td>
                    <td>{a.time || '—'}</td>
                    <td>{a.treatment || a.service || 'Physiotherapy'}</td>
                    <td>
                      <span
                        className={`badge-status ${
                          a.status === 'Completed'
                            ? 'completed'
                            : a.status === 'Cancelled'
                            ? 'scheduled'
                            : 'in-progress'
                        }`}
                      >
                        {a.status}
                      </span>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          )}
        </div>
      </div>
    </>
  );
}


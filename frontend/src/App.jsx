import { BrowserRouter, Routes, Route, Navigate } from 'react-router-dom';
import { AuthProvider } from './context/AuthContext.jsx';
import { AppStateProvider } from './context/AppStateContext.jsx';
import ProtectedLayout from './layouts/ProtectedLayout.jsx';
import LoginPage from './pages/LoginPage.jsx';
import DashboardPage from './pages/DashboardPage.jsx';
import PatientDirectoryPage from './pages/PatientDirectoryPage.jsx';
import NewRegistrationPage from './pages/NewRegistrationPage.jsx';
import PatientProfilePage from './pages/PatientProfilePage.jsx';
import ClinicalAssessmentPage from './pages/ClinicalAssessmentPage.jsx';
import CarePlanningPage from './pages/CarePlanningPage.jsx';
import SchedulingPage from './pages/SchedulingPage.jsx';
import TherapySessionsPage from './pages/TherapySessionsPage.jsx';
import ProgressOutcomesPage from './pages/ProgressOutcomesPage.jsx';
import AdmissionsBedsPage from './pages/AdmissionsBedsPage.jsx';
import NursingWardPage from './pages/NursingWardPage.jsx';
import BillingPaymentsPage from './pages/BillingPaymentsPage.jsx';
import StaffSecurityPage from './pages/StaffSecurityPage.jsx';
import ReportsPage from './pages/ReportsPage.jsx';

function App() {
  return (
    <BrowserRouter>
      <AuthProvider>
        <AppStateProvider>
          <Routes>
            <Route path="/login" element={<LoginPage />} />
            <Route element={<ProtectedLayout />}>
              <Route path="/" element={<Navigate to="/dashboard" replace />} />
              <Route path="/dashboard" element={<DashboardPage />} />
              <Route path="/patients" element={<PatientDirectoryPage />} />
              <Route path="/patients/new" element={<NewRegistrationPage />} />
              <Route path="/patients/:id" element={<PatientProfilePage />} />
              <Route path="/clinical-assessment" element={<ClinicalAssessmentPage />} />
              <Route path="/care-planning" element={<CarePlanningPage />} />
              <Route path="/scheduling" element={<SchedulingPage />} />
              <Route path="/therapy-sessions" element={<TherapySessionsPage />} />
              <Route path="/progress-outcomes" element={<ProgressOutcomesPage />} />
              <Route path="/admissions-beds" element={<AdmissionsBedsPage />} />
              <Route path="/nursing-ward" element={<NursingWardPage />} />
              <Route path="/billing-payments" element={<BillingPaymentsPage />} />
              <Route path="/staff-security" element={<StaffSecurityPage />} />
              <Route path="/reports" element={<ReportsPage />} />
            </Route>
            <Route path="*" element={<Navigate to="/dashboard" replace />} />
          </Routes>
        </AppStateProvider>
      </AuthProvider>
    </BrowserRouter>
  );
}

export default App;

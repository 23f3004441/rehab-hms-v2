# HospAI • Rehab HMS (React + Vite Frontend)

This is the modernized **Vite + React** frontend for the Rehabilitation Hospital Management System (`Rehab-HMS`).

---

## 🚀 Quick Start

### 1. Install & Run Dev Server
```bash
cd react-frontend
npm install
npm run dev
```
The application will launch at `http://localhost:5173`.
Vite is pre-configured with a proxy to forward `/api` calls to `http://localhost:8000`.

### 2. Build for Production
```bash
npm run build
```
Build output is saved to `../frontend/dist/`.

---

## 🔐 Authentication & Dummy Credentials

The backend supports lightweight JWT authentication with built-in dummy credentials for development/testing:

| Role | Username | Password | Default Landing Page |
|---|---|---|---|
| **Centre Admin** | `admin` | `Admin@123456` | `/dashboard` |
| **Clinical Lead** | `doctor` | `Doctor@123456` | `/clinical-assessment` |
| **Physiotherapist** | `therapist` | `Therapy@123456` | `/therapy-sessions` |
| **Nursing Staff** | `nurse` | `Nurse@123456` | `/nursing-ward` |
| **Reception** | `reception` | `Reception@123456` | `/patients` |
| **Accounts & Billing** | `accounts` | `Accounts@123456` | `/billing-payments` |

> 💡 On the login screen, there is a **"Demo — click to fill"** quick-login panel that autofills any account with a single click.

---

## 📁 Folder Structure

```
react-frontend/
├── public/                 # Static brand assets (cross icon, hospital logos)
│   ├── hospai-cross.png
│   ├── hospai-cross.svg
│   ├── logo-dark.png
│   └── ...
├── src/
│   ├── components/         # Reusable UI components
│   │   ├── Header.jsx      # Top navigation header & user menu
│   │   ├── Sidebar.jsx     # Navigation sidebar with role-filtered links
│   │   └── PlaceholderPage.jsx
│   ├── context/            # React state & context providers
│   │   ├── AuthContext.jsx # JWT token storage & login/logout state
│   │   └── AppStateContext.jsx # Global app data sync (/api/state)
│   ├── layouts/
│   │   └── ProtectedLayout.jsx # Authenticated route wrapper & shell
│   ├── lib/
│   │   └── api.js          # Central API client with Bearer token injection
│   ├── pages/              # Clean routed page components
│   │   ├── LoginPage.jsx
│   │   ├── DashboardPage.jsx
│   │   ├── PatientDirectoryPage.jsx
│   │   ├── NewRegistrationPage.jsx
│   │   ├── PatientProfilePage.jsx
│   │   ├── ClinicalAssessmentPage.jsx
│   │   ├── CarePlanningPage.jsx
│   │   ├── SchedulingPage.jsx
│   │   ├── TherapySessionsPage.jsx
│   │   ├── ProgressOutcomesPage.jsx
│   │   ├── AdmissionsBedsPage.jsx
│   │   ├── NursingWardPage.jsx
│   │   ├── BillingPaymentsPage.jsx
│   │   ├── StaffSecurityPage.jsx
│   │   └── ReportsPage.jsx
│   ├── styles/
│   │   └── index.css       # Migrated styles and design system variables
│   ├── App.jsx             # React Router routing configuration
│   └── main.jsx            # React root mount
├── index.html
├── package.json
└── vite.config.js
```

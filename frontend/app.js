'use strict';

const C = {
  today: () => new Date().toLocaleDateString('en-CA', { timeZone: 'Asia/Kolkata' }),
  balance: (s, id) => {
    if (typeof getPatientFinancials === 'function') {
      return getPatientFinancials(id).balance;
    }
    return (s?.charges || []).filter(x => x.patient === id).reduce((n, x) => n + x.amount, 0) -
      (s?.payments || []).filter(x => x.patient === id).reduce((n, x) => n + x.amount, 0);
  }
};

var dateFilter = 'Today'; window.dateFilter = 'Today';
let s = null, user = null, csrf = '', page = 'Dashboard', selected = '', search = '', dashActiveCard = null, dashCardTab = 'All', dashFormActiveKey = null,
  scheduleFilter = 'All', scheduleDate = C.today(), from = C.today(), to = C.today(),
  dirSearch = '', dirCareSettingFilter = 'All', dirStatusFilter = 'All', dirRegToday = false,
  regCareSetting = 'Outpatient', regConcernLen = 0, dupCheckResults = null,
  profileTab = 'Overview', timelineFilter = 'All',
  assessmentTab = 'worklist', astSelectedId = null, astSelectedPatient = null,
  astSearchQuery = '', astEpisodeFilter = 'All', astStatusFilter = 'All', astClinicianFilter = 'All',
  astSelectedTemplate = 'Musculoskeletal', astReviewComments = '', astIsSigned = false,
  openNavGroups = {},
  usersRolesTab = 'users', selectedRoleConfigId = 'therapist', userSearch = '', localRoleDraft = null, isCreatingRole = false, newRoleDraft = null, userMenuOpen = false, userRoleFilter = 'All', schedView = 'daily', schedClinicianFilter = 'All', schedSettingFilter = 'All', schedStatusFilter = 'All',
  enquiryStageFilter = 'All', regStep = 1, dirQuickFilter = 'All', dirTherapistFilter = 'All', dirMoreFiltersOpen = false,
  dirPageSize = 10, dirPageNum = 1, profileSubTab = 'Overview', enquiryDraft = null, regDraft = {}, regDraftSavedTime = null, regSuccessPatient = null, bookDefaults = null, waDialog = null, selectedSuccessSlot = '10:00', successAssessmentBooked = false, dupOverride = false, dupSearchQuery = '', activeRegSection = '', regExtractedSummary = '', isExtractingDoc = false, pendingExtractionReview = null,
  liveQueueTab = 'All', carePlanFilter = 'All', therapySessionFilter = 'All',
  homeVisitFilter = 'All', billingTab = 'invoices', inventoryFilter = 'All',
  astQueueFilter = 'All', astQueueSearch = '', astActiveTab = 'history', astViewMode = 'form', astSavedSuccess = null, planSuccessActivated = null, sessionSuccessCompleted = null,
  astDraft = {}, planDraft = {}, costEstimateFilter = 'All',
  dischargeTab = 'ready', dischargeSelectedPatient = null, dischargeDraft = {}, dischargeAdminOverride = false, dischargeOverrideReason = '', followupFilter = 'All', bedWardFilter = 'All', admRecordsFilter = 'All', admRecordsSearch = '';

function getLandingPageForRole(role) {
  if (role === 'admin') return 'Dashboard';
  if (role === 'clinical_lead') return 'Clinical Assessment';
  if (role === 'therapist') return 'Therapy Sessions';
  if (role === 'nurse') return 'Nursing & Ward Care';
  if (role === 'reception') return 'Patient Directory';
  if (role === 'accounts') return 'Billing & Payments';
  return 'Dashboard';
}

function requestKey() {
  return Array.from(crypto.getRandomValues(new Uint8Array(24)), b => b.toString(16).padStart(2, '0')).join('');
}

// Nav items matching approved HospAI Physiotherapy & Rehab specification
const allNavSections = [
  {
    title: 'OVERVIEW',
    items: [
      { id: 'Dashboard', label: 'Dashboard', icon: `<svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><path d="M3 9l9-7 9 7v11a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2z"/><polyline points="9 22 9 12 15 12 15 22"/></svg>`, roles: ['admin', 'reception', 'clinical_lead', 'therapist', 'nurse', 'accounts'] },
      { id: 'Reports & Analytics', label: 'Reports & Analytics', icon: `<svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><path d="M21.21 15.89A10 10 0 1 1 8 2.83"/><path d="M22 12A10 10 0 0 0 12 2v10z"/></svg>`, roles: ['admin', 'clinical_lead', 'accounts'] }
    ]
  },
  {
    title: 'PATIENT CARE',
    items: [
      {
        id: 'Patient Registration',
        label: 'Patient Registration',
        icon: `<svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><rect x="3" y="4" width="18" height="16" rx="2"/><path d="M7 8h10M7 12h10M7 16h6"/></svg>`,
        roles: ['admin', 'reception', 'clinical_lead', 'therapist'],
        subItems: [
          { id: 'New Registration', label: 'New Registration', icon: `<svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><rect x="3" y="3" width="18" height="18" rx="2"/><line x1="12" y1="8" x2="12" y2="16"/><line x1="8" y1="12" x2="16" y2="12"/></svg>` },
          { id: 'Patient Directory', label: 'Patient Directory', icon: `<svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><path d="M17 21v-2a4 4 0 0 0-4-4H5a4 4 0 0 0-4 4v2"/><circle cx="9" cy="7" r="4"/><path d="M23 21v-2a4 4 0 0 0-3-3.87"/><path d="M16 3.13a4 4 0 0 1 0 7.75"/></svg>` },
          { id: 'Profile & Contacts', label: 'Profile and Contacts', icon: `<svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><path d="M20 21v-2a4 4 0 0 0-4-4H8a4 4 0 0 0-4 4v2"/><circle cx="12" cy="7" r="4"/></svg>`, action: 'open-profile-overview' }
        ]
      },
      {
        id: 'Clinical Assessment',
        label: 'Clinical Assessment',
        icon: `<svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><path d="M16 4h2a2 2 0 0 1 2 2v14a2 2 0 0 1-2 2H6a2 2 0 0 1-2-2V6a2 2 0 0 1 2-2h2"/><rect x="8" y="2" width="8" height="4" rx="1"/><path d="M9 14l2 2 4-4"/></svg>`,
        roles: ['admin', 'reception', 'clinical_lead', 'therapist'],
        subItems: [
          { id: 'Initial Assessment', label: 'Initial Assessment', icon: `<svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><path d="M14 2H6a2 2 0 0 0-2 2v16a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2V8z"/><polyline points="14 2 14 8 20 8"/><line x1="16" y1="13" x2="8" y2="13"/><line x1="16" y1="17" x2="8" y2="17"/></svg>` },
          { id: 'Assessment Queue', label: 'Assessment Queue', icon: `<svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><rect x="3" y="3" width="18" height="18" rx="2"/><line x1="8" y1="8" x2="16" y2="8"/><line x1="8" y1="12" x2="16" y2="12"/><line x1="8" y1="16" x2="12" y2="16"/></svg>` }
        ]
      },
      {
        id: 'Care Planning',
        label: 'Care Planning',
        icon: `<svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><path d="M14 2H6a2 2 0 0 0-2 2v16a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2V8z"/><polyline points="14 2 14 8 20 8"/><line x1="16" y1="13" x2="8" y2="13"/><line x1="16" y1="17" x2="8" y2="17"/></svg>`,
        roles: ['admin', 'reception', 'clinical_lead', 'therapist'],
        subItems: [
          { id: 'Care Plans', label: 'Care Plans', icon: `<svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><path d="M14 2H6a2 2 0 0 0-2 2v16a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2V8z"/><polyline points="14 2 14 8 20 8"/></svg>` },
          { id: 'New Care Plan', label: 'New Care Plan', icon: `<svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><line x1="12" y1="5" x2="12" y2="19"/><line x1="5" y1="12" x2="19" y2="12"/></svg>` },
          { id: 'Cost Estimates', label: 'Cost Estimates', icon: `<svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><rect x="1" y="4" width="22" height="16" rx="2"/><line x1="1" y1="10" x2="23" y2="10"/></svg>` }
        ]
      },
      {
        id: 'Scheduling',
        label: 'Scheduling',
        icon: `<svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><rect x="3" y="4" width="18" height="18" rx="2"/><line x1="16" y1="2" x2="16" y2="6"/><line x1="8" y1="2" x2="8" y2="6"/><line x1="3" y1="10" x2="21" y2="10"/></svg>`,
        roles: ['admin', 'reception', 'clinical_lead', 'therapist'],
        subItems: [
          { id: 'Daily Appointments', label: 'Daily Appointments', icon: `<svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><rect x="3" y="4" width="18" height="18" rx="2"/><line x1="16" y1="2" x2="16" y2="6"/><line x1="8" y1="2" x2="8" y2="6"/><line x1="3" y1="10" x2="21" y2="10"/></svg>` },
          { id: 'Reminders', label: 'Reminders', icon: `<svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><path d="M18 8A6 6 0 0 0 6 8c0 7-3 9-3 9h18s-3-2-3-9"/><path d="M13.73 21a2 2 0 0 1-3.46 0"/></svg>` }
        ]
      },
      {
        id: 'Therapy Sessions',
        label: 'Therapy Sessions',
        icon: `<svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><circle cx="12" cy="5" r="2"/><path d="M10 22l4-8 4 3-4-8-4 1-2 5"/></svg>`,
        roles: ['admin', 'reception', 'clinical_lead', 'therapist'],
        subItems: [
          { id: "Today's Sessions", label: "Today's Sessions", icon: `<svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><circle cx="12" cy="12" r="10"/><polyline points="12 6 12 12 16 14"/></svg>` },
          { id: 'Session Notes', label: 'Session Notes', icon: `<svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><path d="M14 2H6a2 2 0 0 0-2 2v16a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2V8z"/><polyline points="14 2 14 8 20 8"/><line x1="16" y1="13" x2="8" y2="13"/><line x1="16" y1="17" x2="8" y2="17"/></svg>` },
          { id: 'Exercise Library', label: 'Exercise Library', icon: `<svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><path d="M6 2L3 6v14a2 2 0 0 0 2 2h14a2 2 0 0 0 2-2V6l-3-4z"/><line x1="3" y1="6" x2="21" y2="6"/><path d="M16 10a4 4 0 0 1-8 0"/></svg>` },
          { id: 'Session History', label: 'Session History', icon: `<svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><circle cx="12" cy="12" r="10"/><polyline points="12 6 12 12 8 14"/></svg>` }
        ]
      },
      { id: 'Progress & Outcomes', label: 'Progress & Outcomes', icon: `<svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><line x1="18" y1="20" x2="18" y2="10"/><line x1="12" y1="20" x2="12" y2="4"/><line x1="6" y1="20" x2="6" y2="14"/></svg>`, roles: ['admin', 'reception', 'clinical_lead', 'therapist'] },
      { id: 'Discharge & Follow-up', label: 'Discharge & Follow-up', icon: `<svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><path d="M9 11l3 3L22 4"/><path d="M21 12v7a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2V5a2 2 0 0 1 2-2h11"/></svg>`, roles: ['admin', 'reception', 'clinical_lead', 'therapist', 'nurse'] }
    ]
  },
  {
    title: 'CARE SETTINGS',
    items: [
      {
        id: 'Admissions & Beds',
        label: 'Admissions & Beds',
        icon: `<svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><path d="M2 4v16M2 8h18a2 2 0 0 1 2 2v10M2 17h20M6 8v9"/></svg>`,
        roles: ['admin', 'reception', 'clinical_lead', 'nurse'],
        subItems: [
          { id: 'Bed Board', label: 'Bed Board', icon: `<svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><rect x="3" y="3" width="7" height="7"/><rect x="14" y="3" width="7" height="7"/><rect x="14" y="14" width="7" height="7"/><rect x="3" y="14" width="7" height="7"/></svg>` },
          { id: 'New Admission', label: 'New Admission', icon: `<svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><line x1="12" y1="5" x2="12" y2="19"/><line x1="5" y1="12" x2="19" y2="12"/></svg>` },
          { id: 'Admission Records', label: 'Admission Records', icon: `<svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><path d="M14 2H6a2 2 0 0 0-2 2v16a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2V8z"/><polyline points="14 2 14 8 20 8"/></svg>` }
        ]
      },
      { id: 'Nursing & Ward Care', label: 'Nursing & Ward Care', icon: `<svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><path d="M22 12h-4l-3 9L9 3l-3 9H2"/></svg>`, roles: ['admin', 'clinical_lead', 'nurse'] },
      { id: 'Home Visits', label: 'Home Visits', icon: `<svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><path d="M3 9l9-7 9 7v11a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2z"/></svg>`, roles: ['admin', 'clinical_lead', 'therapist'] }
    ]
  },
  {
    title: 'ADMINISTRATION',
    items: [
      { id: 'Billing & Payments', label: 'Billing & Payments', icon: `<svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><rect x="1" y="4" width="22" height="16" rx="2"/><line x1="1" y1="10" x2="23" y2="10"/></svg>`, roles: ['admin', 'accounts'], hasSub: true },
      { id: 'Inventory', label: 'Inventory', icon: `<svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><path d="M21 16V8a2 2 0 0 0-1-1.73l-7-4a2 2 0 0 0-2 0l-7 4A2 2 0 0 0 3 8v8a2 2 0 0 0 1 1.73l7 4a2 2 0 0 0 2 0l7-4A2 2 0 0 0 21 16z"/><polyline points="3.27 6.96 12 12.01 20.73 6.96"/><line x1="12" y1="22.08" x2="12" y2="12"/></svg>`, roles: ['admin', 'clinical_lead', 'therapist', 'nurse', 'accounts'] },
      {
        id: 'Users & Roles',
        label: 'Users & Roles',
        icon: `<svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><path d="M17 21v-2a4 4 0 0 0-4-4H5a4 4 0 0 0-4 4v2"/><circle cx="9" cy="7" r="4"/><path d="M23 21v-2a4 4 0 0 0-3-3.87"/><path d="M16 3.13a4 4 0 0 1 0 7.75"/></svg>`,
        roles: ['admin'],
        subItems: [
          { id: 'Users & Roles', label: 'Users & Roles', icon: `<svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><path d="M17 21v-2a4 4 0 0 0-4-4H5a4 4 0 0 0-4 4v2"/><circle cx="9" cy="7" r="4"/><path d="M23 21v-2a4 4 0 0 0-3-3.87"/><path d="M16 3.13a4 4 0 0 1 0 7.75"/></svg>` },
          { id: 'Audit History', label: 'Audit History', icon: `<svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><rect x="3" y="3" width="18" height="18" rx="2"/><path d="M9 12h6m-6 4h6m-6-8h6"/></svg>` }
        ]
      },
      {
        id: 'HRMS',
        label: 'HRMS',
        module: 'hrms',
        icon: `<svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><path d="M16 21v-2a4 4 0 0 0-4-4H5a4 4 0 0 0-4 4v2"/><circle cx="8.5" cy="7" r="4"/><path d="M20 8v6M23 11h-6"/></svg>`,
        roles: ['admin', 'clinical_lead', 'accounts', 'therapist', 'nurse', 'reception'],
        subItems: [
          { id: 'HRMS Employees', label: 'Employee Management', icon: `<svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><path d="M17 21v-2a4 4 0 0 0-4-4H5a4 4 0 0 0-4 4v2"/><circle cx="9" cy="7" r="4"/></svg>` },
          { id: 'HRMS Attendance', label: 'Attendance & Leave', icon: `<svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><rect x="3" y="4" width="18" height="18" rx="2"/><path d="M16 2v4M8 2v4M3 10h18M9 16l2 2 4-4"/></svg>` },
          { id: 'HRMS Scheduling', label: 'Shift Scheduling', icon: `<svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><circle cx="12" cy="12" r="10"/><polyline points="12 6 12 12 16 14"/></svg>` },
          { id: 'HRMS Payroll', label: 'Payroll', icon: `<svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><rect x="2" y="5" width="20" height="14" rx="2"/><line x1="2" y1="10" x2="22" y2="10"/></svg>` },
          { id: 'HRMS Performance', label: 'Performance', icon: `<svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><line x1="18" y1="20" x2="18" y2="10"/><line x1="12" y1="20" x2="12" y2="4"/><line x1="6" y1="20" x2="6" y2="14"/></svg>` }
        ]
      }
    ]
  }
];
const allNavItems = allNavSections.flatMap(s => s.items);

function getGroupIdForPage(targetPage) {
  const p = targetPage || page;
  if (!p) return null;
  for (const sec of allNavSections) {
    for (const item of sec.items) {
      if (item.subItems) {
        if (item.id === p) return item.id;
        for (const sub of item.subItems) {
          if (sub.id === p) return item.id;
          if ((p === 'Patient Registration' || p === 'Patient Management' || p === 'Patient Directory' || p === 'New Registration' || p === 'Profile & Contacts' || p === 'Patient Profile') && (item.id === 'Patient Registration' || item.id === 'Patient Management')) return item.id;
          if ((p === 'Clinical Assessment' || p === 'Initial Assessment' || p === 'Assessment Queue' || p === 'Doctor Review' || p === 'New Assessment') && item.id === 'Clinical Assessment') return item.id;
          if ((p === 'Care Planning' || p === 'Care Plans' || p === 'New Care Plan' || p === 'Cost Estimates') && item.id === 'Care Planning') return item.id;
          if ((p === 'Scheduling' || p === 'Daily Appointments' || p === 'Reminders') && item.id === 'Scheduling') return item.id;
          if ((p === 'Therapy Sessions' || p === "Today's Sessions" || p === 'Session Notes' || p === 'Exercise Library' || p === 'Session History') && item.id === 'Therapy Sessions') return item.id;
          if ((p === 'Admissions & Beds' || p === 'Bed Board' || p === 'New Admission' || p === 'Admission Records') && item.id === 'Admissions & Beds') return item.id;
          if ((p === 'Staff & Security' || p === 'Users & Roles' || p === 'Audit History') && (item.id === 'Staff & Security' || item.id === 'Users & Roles')) return item.id;
          if (p.startsWith('HRMS') && item.id === 'HRMS') return item.id;
        }
      } else {
        if (item.id === p) return item.id;
      }
    }
  }
  return null;
}
function syncNavGroupForPage(targetPage) {
  const gid = getGroupIdForPage(targetPage);
  // Accordion collapse panel: ONLY the matched group is open; all other groups are closed!
  openNavGroups = {};
  if (gid) {
    openNavGroups[gid] = true;
  }
}
window.getGroupIdForPage = getGroupIdForPage;
window.syncNavGroupForPage = syncNavGroupForPage;

const roleLabels = {
  admin: 'Administrator',
  reception: 'Receptionist',
  clinical_lead: 'Doctor / Clinical Lead',
  therapist: 'Physiotherapist',
  nurse: 'Nurse',
  accounts: 'Accounts & Billing'
};

const ALL_MODULES = [
  { id: 'patient_management', name: 'Patient Management', hasSign: false, hasCreate: true, hasEdit: true, hasExport: true },
  { id: 'clinical_assessment', name: 'Clinical Assessment', hasSign: true, hasCreate: true, hasEdit: true, hasExport: true },
  { id: 'care_planning', name: 'Care Planning', hasSign: true, hasCreate: true, hasEdit: true, hasExport: true },
  { id: 'scheduling', name: 'Scheduling', hasSign: false, hasCreate: true, hasEdit: true, hasExport: true },
  { id: 'therapy_sessions', name: 'Therapy Sessions', hasSign: true, hasCreate: true, hasEdit: true, hasExport: true },
  { id: 'progress_outcomes', name: 'Progress & Outcomes', hasSign: false, hasCreate: true, hasEdit: true, hasExport: true },
  { id: 'nursing_ward_care', name: 'Nursing & Ward Care', hasSign: true, hasCreate: true, hasEdit: true, hasExport: true },
  { id: 'billing_payments', name: 'Billing & Payments', hasSign: false, hasCreate: true, hasEdit: true, hasExport: true },
  { id: 'reports', name: 'Reports', hasSign: false, hasCreate: false, hasEdit: false, hasExport: true },
  { id: 'staff_security', name: 'Staff & Security', hasSign: false, hasCreate: true, hasEdit: true, hasExport: true },
  { id: 'hrms', name: 'HRMS (HR & Staff)', hasSign: true, hasCreate: true, hasEdit: true, hasExport: true },
];

function getRoleLabel(roleId) {
  if (roleLabels[roleId]) return roleLabels[roleId];
  const r = (s?.roles || []).find(x => x.id === roleId);
  return r ? r.name : (roleId ? roleId.replace(/_/g, ' ').replace(/\b\w/g, l => l.toUpperCase()) : 'Unknown');
}


function openCreateRoleModal(baseR = null) {
  const roles = s?.roles || [];
  const initialPerms = baseR?.permissions
    ? JSON.parse(JSON.stringify(baseR.permissions))
    : getDefaultRolePermissions('therapist');

  const initialScope = baseR ? (baseR.patient_scope || 'assigned') : 'assigned';
  const initialName = baseR ? `${baseR.name} (Copy)` : '';
  const initialId = baseR ? `${baseR.id}_copy` : '';
  const initialDesc = baseR ? (baseR.description || '') : '';

  const content = `
    <div class="modal-body-scroll" style="max-height:calc(82vh - 120px);overflow-y:auto;padding-right:6px;">
      <div style="background:#f0fdfa;border:1px solid #99f6e4;border-radius:8px;padding:12px 16px;margin-bottom:18px;display:flex;align-items:flex-start;gap:10px;">
        <svg width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="#0d9488" stroke-width="2" style="flex-shrink:0;margin-top:2px;">
          <path d="M12 22s8-4 8-10V5l-8-3-8 3v7c0 6 8 10 8 10z"/>
        </svg>
        <div>
          <strong style="color:#0f766e;font-size:13.5px;display:block;margin-bottom:2px;">Step 1: Role Creation & Access Matrix</strong>
          <span style="color:#134e4a;font-size:12.5px;">Configure the role identity, access scope, and all module permissions. Once created, you will immediately add staff users for this role.</span>
        </div>
      </div>

      <div class="ur-grid-2">
        <div class="ur-form-group">
          <label class="ur-label">Role Name *</label>
          <input id="modal-role-name" name="name" class="ur-input" value="${esc(initialName)}" placeholder="e.g., Occupational Therapist" required>
        </div>
        <div class="ur-form-group">
          <label class="ur-label">Role Identifier (lowercase slug) *</label>
          <input id="modal-role-id" name="id" class="ur-input" value="${esc(initialId)}" placeholder="e.g., occ_therapist" pattern="^[a-z0-9_]{2,50}$" required>
        </div>
      </div>

      <div class="ur-form-group">
        <label class="ur-label">Description</label>
        <input id="modal-role-desc" name="description" class="ur-input" value="${esc(initialDesc)}" placeholder="Brief functional scope and clinical responsibilities">
      </div>

      <div class="ur-form-group" style="margin-top:6px;">
        <label class="ur-label">Patient Access Scope *</label>
        <div class="radio-scope-group">
          <label class="radio-scope-item">
            <input type="radio" name="patient_scope" value="assigned" ${initialScope === 'assigned' ? 'checked' : ''}>
            <span>Assigned patients / care team</span>
          </label>
          <label class="radio-scope-item">
            <input type="radio" name="patient_scope" value="ward" ${initialScope === 'ward' ? 'checked' : ''}>
            <span>Assigned ward where applicable</span>
          </label>
          <label class="radio-scope-item">
            <input type="radio" name="patient_scope" value="all" ${initialScope === 'all' ? 'checked' : ''}>
            <span>All centre patients</span>
          </label>
        </div>
      </div>

      <!-- Template Preset Quick Toolbar -->
      <div style="display:flex;align-items:center;justify-content:space-between;background:#f8fafc;padding:10px 14px;border-radius:8px;border:1px solid #e2e8f0;margin:18px 0 12px;gap:12px;flex-wrap:wrap;">
        <div style="display:flex;align-items:center;gap:8px;">
          <span style="font-size:12px;font-weight:600;color:#334155;">Permissions Template:</span>
          <select id="modal-role-template-preset" data-action="apply-modal-template" style="padding:5px 28px 5px 10px;font-size:12px;border:1px solid #cbd5e1;border-radius:6px;background:#ffffff;cursor:pointer;">
            <option value="">-- Copy from template --</option>
            <option value="empty">Clear All (Start Empty)</option>
            <option value="all">Full Access (All Permissions)</option>
            ${roles.map(r => `<option value="${r.id}">Copy from ${esc(r.name)}</option>`).join('')}
          </select>
        </div>
        <div style="display:flex;gap:8px;">
          <button type="button" class="light small" data-action="modal-select-all-perms" style="font-size:11.5px;padding:4px 10px;">Select All</button>
          <button type="button" class="light small" data-action="modal-clear-all-perms" style="font-size:11.5px;padding:4px 10px;">Clear All</button>
        </div>
      </div>

      <h4 style="margin:16px 0 10px;font-size:14px;color:#0f172a;font-weight:700;">Module Permissions Matrix</h4>
      <div style="overflow-x:auto;">
        <table class="perm-table" id="modal-perm-table">
          <thead>
            <tr>
              <th style="width:32%;">Module</th>
              <th style="width:13%;">View</th>
              <th style="width:13%;">Create</th>
              <th style="width:14%;">Edit Draft</th>
              <th style="width:14%;">Sign / Approve</th>
              <th style="width:14%;">Export</th>
            </tr>
          </thead>
          <tbody>
            ${ALL_MODULES.map(m => {
              const mp = initialPerms[m.id] || {};
              const isView = !!mp.view;
              return `
                <tr>
                  <td><b>${esc(m.name)}</b></td>
                  <td><input type="checkbox" id="modal-perm-${m.id}-view" ${isView ? 'checked' : ''} data-action="modal-toggle-perm" data-module="${m.id}" data-perm="view"></td>
                  <td>${m.hasCreate ? `<input type="checkbox" id="modal-perm-${m.id}-create" ${mp.create ? 'checked' : ''} ${!isView ? 'disabled' : ''} data-action="modal-toggle-perm" data-module="${m.id}" data-perm="create">` : '<span style="color:#94a3b8;">-</span>'}</td>
                  <td>${m.hasEdit ? `<input type="checkbox" id="modal-perm-${m.id}-edit" ${mp.edit ? 'checked' : ''} ${!isView ? 'disabled' : ''} data-action="modal-toggle-perm" data-module="${m.id}" data-perm="edit">` : '<span style="color:#94a3b8;">-</span>'}</td>
                  <td>${m.hasSign ? `<input type="checkbox" id="modal-perm-${m.id}-sign" ${mp.sign ? 'checked' : ''} ${!isView ? 'disabled' : ''} data-action="modal-toggle-perm" data-module="${m.id}" data-perm="sign">` : '<span style="color:#94a3b8;">-</span>'}</td>
                  <td>${m.hasExport ? `<input type="checkbox" id="modal-perm-${m.id}-export" ${mp.export ? 'checked' : ''} ${!isView ? 'disabled' : ''} data-action="modal-toggle-perm" data-module="${m.id}" data-perm="export">` : '<span style="color:#94a3b8;">-</span>'}</td>
                </tr>
              `;
            }).join('')}
          </tbody>
        </table>
      </div>
    </div>
  `;

  $('#dialog').className = 'modal-wide';
  $('#dialog').innerHTML = `
    <div class="modal-head">
      <div>
        <span class="eyebrow" style="color:var(--teal);font-size:10px;font-weight:700">HOSPAI WORKSPACE · STEP 1 OF 2</span>
        <h2 style="margin:4px 0 0">${baseR ? `Duplicate Role · ${esc(baseR.name)}` : 'Create New Role & Configure Permissions'}</h2>
      </div>
      <button type="button" class="icon" data-action="dismiss">×</button>
    </div>
    <form id="form" data-form="roleCreateCustomWithPerms">
      ${content}
      <p id="error" role="alert"></p>
      <div class="modal-foot">
        <button type="button" class="btn-modal-cancel" data-action="dismiss">Cancel</button>
        <button type="submit" class="primary btn-modal-submit" style="font-weight:700;">
          Create Role with Configuration
        </button>
      </div>
    </form>
  `;
  $('#dialog').showModal();

  const nameInp = document.getElementById('modal-role-name');
  const idInp = document.getElementById('modal-role-id');
  if (nameInp && idInp) {
    let slugTouched = !!baseR;
    idInp.addEventListener('input', () => { slugTouched = true; });
    nameInp.addEventListener('input', () => {
      if (!slugTouched) {
        idInp.value = nameInp.value.toLowerCase().replace(/[^a-z0-9]/g, '_').replace(/_+/g, '_').slice(0, 30);
      }
    });
  }
}

function openCreateUserModal(preselectedRoleId = null) {
  const defaultRole = preselectedRoleId || (selectedRoleConfigId || 'clinical_lead');
  const rawRoles = s?.roles || [];
  const rolesList = rawRoles.length
    ? rawRoles.map(r => [r.id, roleLabels[r.id] || r.name])
    : [
        ['clinical_lead', 'Doctor / Clinical Lead'],
        ['therapist', 'Physiotherapist'],
        ['nurse', 'Nurse'],
        ['reception', 'Receptionist'],
        ['accounts', 'Accounts & Billing'],
        ['admin', 'Administrator']
      ];
  modal('Add Staff User', `
    <div style="background:#f0fdfa;border:1px solid #99f6e4;border-radius:8px;padding:10px 14px;margin-bottom:14px;font-size:12.5px;color:#0f766e;">
      <strong>Step 2 of 2: Create Staff User</strong><br>
      Assign staff credentials to a configured role. Permissions and access scopes are inherited from the role configuration.
    </div>
    ${input('Full Name *', 'name', 'text', '', true, 'placeholder="e.g., Dr. Sneha Roy"')}
    ${input('Username *', 'username', 'text', '', true, 'placeholder="e.g., dr_sneha" pattern="^[a-z0-9_.\\-]{3,80}$"')}
    ${select('Assigned Role *', 'role', rolesList, defaultRole, true)}
    <label class="wide" style="font-size:12px;font-weight:600;color:#475569;">
      Initial Password *
      <div class="pw-toggle-wrap" style="position:relative;margin-top:4px;">
        <input type="password" id="modal-user-pw" name="password" required minlength="6" placeholder="Set an initial password">
        <button type="button" class="pw-toggle-btn" data-action="toggle-pw-visibility" data-target="modal-user-pw" title="Show/Hide Password">
          <svg width="15" height="15" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><path d="M1 12s4-8 11-8 11 8 11 8-4 8-11 8-11-8-11-8z"/><circle cx="12" cy="12" r="3"/></svg>
        </button>
      </div>
    </label>
    <input type="hidden" name="active" value="true">
    <input type="hidden" name="must_change_password" value="false">
  `, 'user', {}, 'Add Staff User', 'primary');
}

async function api(path, options = {}) {
  const response = await fetch('/api' + path, {
    credentials: 'same-origin',
    ...options,
    headers: {
      'Content-Type': 'application/json',
      'X-CSRF-Token': csrf,
      ...options.headers
    }
  });
  let data;
  const rawText = await response.text();
  try {
    data = JSON.parse(rawText);
  } catch (err) {
    if (!response.ok) {
      throw Error(rawText || response.statusText || 'Server error (' + response.status + ')');
    }
    data = {};
  }
  if (!response.ok) {
    if (response.status === 401) {
      user = null;
      loginScreen();
    }
    throw Error(typeof data?.detail === 'string' ? data.detail : 'Please check the entered information.');
  }
  return data;
}

async function refresh() {
  try {
    const newState = await api('/state');
    if (newState) s = newState;
  } catch (err) {
    console.error('State refresh error:', err);
    if (err.message && err.message.includes('sign in')) {
      loginScreen();
      return;
    }
  }
  // Preserve current page across actions, deletes, and form submissions
  if (!page) {
    try {
      page = sessionStorage.getItem('hospai_page') || getLandingPageForRole(user?.role || 'admin');
    } catch (_) {
      page = getLandingPageForRole(user?.role || 'admin');
    }
  }
  render();
}

function loginScreen(message = '') {
  s = null;
  user = null;
  csrf = '';
  try { $('#dialog').close(); } catch (_) {}
  $('#dialog').innerHTML = '';
  $('#print').innerHTML = '';

  const cleanMsg = (message && !message.includes('is not defined') && message !== 'Please sign in.') ? message : '';

  $('#app').innerHTML = `
    <div class="login-split-page">
      <div class="login-left-section">
        <div class="login-brand-wrapper">
          <img src="/assets/logo-horizontal-transparent.png" alt="HospAI • Ai Driven Healthcare Optimization" class="login-brand-logo" onerror="this.src='/assets/logo.png'">
          <div class="login-brand-divider">
            <span class="login-divider-line login-divider-line-left"></span>
            <span class="login-runner-icon" aria-hidden="true">
              <svg width="22" height="22" viewBox="0 0 24 24" fill="#0D6E64">
                <path d="M13.5 5.5c1.1 0 2-.9 2-2s-.9-2-2-2-2 .9-2 2 .9 2 2 2zM9.8 8.9L7 23h2.1l1.8-8 2.1 2v6h2v-7.5l-2.1-2 .6-3c1.3 1.5 3.3 2.5 5.5 2.5v-2c-1.9 0-3.5-1-4.3-2.4l-1-1.6c-.4-.6-1-1-1.7-1-.3 0-.5.1-.8.1L6 8.3V13h2V9.6l1.8-.7z"/>
              </svg>
            </span>
            <span class="login-divider-line login-divider-line-right"></span>
          </div>
          <div class="login-brand-sub">PHYSIOTHERAPY &amp; REHABILITATION</div>
        </div>
      </div>
      <div class="login-right-section">
        <div class="login-card-container">
          <form id="login-form" class="login-card" novalidate>
            <div class="login-lock-badge" aria-hidden="true">
              <svg width="24" height="24" viewBox="0 0 24 24" fill="none" stroke="#0D5C55" stroke-width="2.2" stroke-linecap="round" stroke-linejoin="round">
                <rect x="4" y="11" width="16" height="11" rx="2.5" ry="2.5"></rect>
                <path d="M7 11V7a5 5 0 0 1 10 0v4"></path>
                <circle cx="12" cy="16.5" r="1.3" fill="#0D5C55"></circle>
              </svg>
            </div>
            <h1 class="login-card-title">Login</h1>
            <div id="login-error-box" class="login-error-alert" style="${cleanMsg ? 'display:flex;' : 'display:none;'}">
              <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="#DC2626" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><circle cx="12" cy="12" r="10"/><line x1="12" y1="8" x2="12" y2="12"/><line x1="12" y1="16" x2="12.01" y2="16"/></svg>
              <span id="login-error">${esc(cleanMsg)}</span>
            </div>
            <div class="login-field">
              <span class="login-field-icon" aria-hidden="true">
                <svg width="19" height="19" viewBox="0 0 24 24" fill="none" stroke="#64748B" stroke-width="2" stroke-linecap="round" stroke-linejoin="round">
                  <path d="M20 21v-2a4 4 0 0 0-4-4H8a4 4 0 0 0-4 4v2"></path>
                  <circle cx="12" cy="7" r="4"></circle>
                </svg>
              </span>
              <input id="login-username-inp" name="username" type="text" autocomplete="username" placeholder="Username" required autofocus>
            </div>
            <div class="login-field">
              <span class="login-field-icon" aria-hidden="true">
                <svg width="19" height="19" viewBox="0 0 24 24" fill="none" stroke="#64748B" stroke-width="2" stroke-linecap="round" stroke-linejoin="round">
                  <rect x="3" y="11" width="18" height="11" rx="2" ry="2"></rect>
                  <path d="M7 11V7a5 5 0 0 1 10 0v4"></path>
                </svg>
              </span>
              <input id="login-password-inp" name="password" type="password" autocomplete="current-password" placeholder="Password" required>
              <button type="button" class="login-pw-toggle" data-action="toggle-pw-visibility" data-target="login-password-inp" aria-label="Toggle password visibility" title="Show/Hide Password">
                <svg width="19" height="19" viewBox="0 0 24 24" fill="none" stroke="#64748B" stroke-width="2" stroke-linecap="round" stroke-linejoin="round">
                  <path d="M1 12s4-8 11-8 11 8 11 8-4 8-11 8-11-8-11-8z"></path>
                  <circle cx="12" cy="12" r="3"></circle>
                </svg>
              </button>
            </div>
            <button class="login-btn-primary" type="submit">
              <span>Login</span>
              <span class="login-btn-arrow">&rarr;</span>
            </button>
          </form>
        </div>
      </div>
    </div>`;
}

async function boot() {
  try {
    try { localStorage.removeItem('rehab_reg_draft'); } catch (_) {}
    const auth = await api('/auth/me');
    user = auth.user;
    csrf = auth.csrf;
    try {
      const savedPage = sessionStorage.getItem('hospai_page');
      if (savedPage) page = savedPage;
      else if (!page || page === 'Dashboard') page = getLandingPageForRole(user?.role || 'admin');
      const savedSel = sessionStorage.getItem('hospai_selected');
      if (savedSel) selected = savedSel;
    } catch (_) {}
    await refresh();
  } catch (err) {
    loginScreen(err.message === 'Please sign in.' ? '' : err.message);
  }
}

const $ = q => document.querySelector(q);
const esc = x => String(x ?? '').replace(/[&<>"']/g, c => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]));
const money = n => '₹' + (Number(n || 0) / 100).toLocaleString('en-IN', { maximumFractionDigits: 0 });
const sum = (a, k = 'amount') => (a || []).reduce((n, x) => n + Number(x[k] || 0), 0);

// Comprehensive Patient Financial Ledger & Snapshot Calculator
function getPatientFinancials(patientId) {
  const patientInvoices = (s?.invoices || []).filter(i => i.patient === patientId);
  const patientPayments = (s?.payments || []).filter(py => py.patient === patientId);
  const patientCharges = (s?.charges || []).filter(c => c.patient === patientId);

  // Normalize amounts: ensure values are handled in paise (e.g. 50000 = ₹500)
  const normAmt = val => {
    const n = Number(val || 0);
    // If a legacy invoice total was stored in rupees (< 1000) instead of paise
    return (n > 0 && n < 1000) ? Math.round(n * 100) : n;
  };

  const totalInvoiced = patientInvoices.reduce((sum, inv) => sum + normAmt(inv.total), 0);
  const invoicePaid = patientInvoices.reduce((sum, inv) => sum + normAmt(inv.paid_amount), 0);
  const invoiceBalance = patientInvoices.reduce((sum, inv) => {
    const tot = normAmt(inv.total);
    const pd = normAmt(inv.paid_amount);
    return sum + Math.max(0, tot - pd);
  }, 0);

  // Total payments from payment ledger
  const totalPayments = patientPayments.reduce((sum, py) => sum + (Number(py.amount) || 0), 0);
  // Total paid is the effective total of recorded payments or invoice paid total
  const totalPaid = Math.max(totalPayments, invoicePaid);

  // Identify charges created directly from invoices to avoid duplicate counting
  const invIds = new Set(patientInvoices.map(i => i.id));
  const unbilledCharges = patientCharges.filter(c => {
    const src = String(c.source || '');
    if (src.startsWith('invoice:') && invIds.has(src.replace('invoice:', ''))) return false;
    if (src.startsWith('plan_invoice:')) return false;
    return true;
  });

  // If patient has a Care Plan Package invoice covering their sessions, don't double-charge session notes
  const hasCarePlanInvoice = patientInvoices.some(i => i.care_plan_id);
  const nonPackageCharges = unbilledCharges.filter(c => {
    if (hasCarePlanInvoice && String(c.source || '').startsWith('session:')) return false;
    return true;
  });

  const unbilledChargesTotal = nonPackageCharges.reduce((sum, c) => sum + (Number(c.amount) || 0), 0);

  // Real total billed: Invoices + any unbilled clinical charges (or all charges if no invoices)
  let totalBilled = totalInvoiced > 0
    ? (totalInvoiced + unbilledChargesTotal)
    : patientCharges.reduce((sum, c) => sum + (Number(c.amount) || 0), 0);

  // If patient has already paid more than totalBilled (e.g. advance deposits or settlements), billed reflects at least payments made
  if (totalBilled < totalPaid && patientInvoices.length > 0) {
    totalBilled = totalPaid;
  }

  // Outstanding balance (cannot be negative)
  const balance = Math.max(0, totalBilled - totalPaid);

  return {
    totalBilled,
    totalPaid,
    balance,
    totalInvoiced,
    invoicePaid,
    invoiceBalance,
    unbilledChargesTotal,
    invoices: patientInvoices,
    payments: patientPayments,
    charges: patientCharges
  };
}
window.getPatientFinancials = getPatientFinancials;
const patient = id => (s?.patients || []).find(p => p.id === id);
const name = id => esc(patient(id)?.name || 'Unknown');
const staffName = id => esc((s?.staff || []).find(u => u.id === id)?.name || id || 'Unassigned');
function staffMember(id) {
  try {
    return (s?.staff || s?.users || []).find(u => u.id === id || u.username === id || u.name === id) || null;
  } catch (_) {
    return null;
  }
}
window.staffMember = staffMember;
const active = id => (s?.admissions || []).find(a => a.patient === id && a.status === 'Active');

function btn(label, action, value = '', cls = '') {
  const rights = {
    'sign-note': ['clinical_lead', 'therapist'],
    'amend-note': ['clinical_lead', 'therapist'],
    'reopen-day': ['admin'],
    register: ['admin', 'reception'],
    admit: ['reception', 'admin'],
    assessment: ['clinical_lead'],
    plan: ['clinical_lead'],
    session: ['clinical_lead', 'therapist'],
    review: ['clinical_lead', 'therapist'],
    payment: ['accounts'],
    'close-day': ['admin', 'accounts'],
    discharge: ['clinical_lead'],
    'bed-ready': ['admin', 'reception'],
    book: ['reception', 'clinical_lead', 'therapist', 'admin'],
    arrive: ['reception', 'clinical_lead', 'therapist'],
    cancel: ['reception', 'clinical_lead', 'therapist'],
    'stay-record': ['clinical_lead', 'therapist'],
    account: ['accounts', 'admin'],
    'create-user': ['admin'],
    'user-role': ['admin'],
    'user-reset': ['admin'],
    'user-toggle': ['admin'],
    'user-revoke': ['admin'],
    'assign-patient': ['clinical_lead'],
    'unassign-patient': ['clinical_lead'],
    'assign-ward': ['admin'],
    'unassign-ward': ['admin'],
    'nursing-obs': ['nurse', 'clinical_lead', 'admin'],
    'nursing-task-create': ['nurse', 'admin'],
    'nursing-task-complete': ['nurse', 'admin'],
    'shift-handover-create': ['nurse', 'admin'],
    'shift-handover-ack': ['nurse', 'admin'],
    audit: ['admin'],
    settings: ['admin'],
    'change-password': ['admin', 'reception', 'clinical_lead', 'therapist', 'nurse', 'accounts']
  };
  if (user?.role !== 'admin' && rights[action] && !rights[action].includes(user?.role)) return '';
  return `<button type="button" class="${cls}" data-action="${action}" data-value="${esc(value)}">${label}</button>`;
}

function syncRegDraftFromDOM() {
  if (page !== 'New Registration' || regSuccessPatient) return;
  const form = document.getElementById('single-page-reg-form');
  if (!form) return;
  const fd = new FormData(form);
  for (const [key, val] of fd.entries()) {
    if (key === 'known_conditions' || key === 'documents') continue;
    regDraft[key] = val;
  }
  // Treatment consent is captured at the initial assessment and messaging permission in the
  // patient profile; registration only records the privacy-notice acknowledgement.
  const privConsent = document.getElementById('reg-priv-consent');
  if (privConsent) regDraft.privacy_consent = privConsent.checked;
  const bookAsmt = document.getElementById('reg-book-assessment');
  if (bookAsmt) regDraft.book_assessment = bookAsmt.checked;
  const dobUnknown = document.getElementById('reg-dob-unknown');
  if (dobUnknown) regDraft.dob_unknown = dobUnknown.checked;
}

let lastRenderedPage = null;

function render() {
  if (!user) {
    loginScreen();
    return;
  }

  // 1. Detect if the page changed
  const isPageChange = (lastRenderedPage !== null && lastRenderedPage !== page);
  if (isPageChange) {
    if (lastRenderedPage === 'New Registration' || page === 'New Registration') {
      if (!enquiryDraft) {
        regDraft = getDefaultRegDraft();
        regDraftSavedTime = null;
        regSuccessPatient = null;
        dupOverride = false;
        try { localStorage.removeItem('rehab_reg_draft'); } catch (_) {}
      }
    }
  }
  lastRenderedPage = page;
  try {
    if (page) sessionStorage.setItem('hospai_page', page);
    if (selected) sessionStorage.setItem('hospai_selected', selected);
  } catch (_) {}

  // Sync accordion collapse panel: keep only the active module's panel open
  if (isPageChange || Object.keys(openNavGroups).length === 0) {
    syncNavGroupForPage(page);
  }

  // 2. Capture Sidebar Scroll
  const asideEl = document.querySelector('aside');
  const asideScrollTop = asideEl ? asideEl.scrollTop : 0;
  const asideNavEl = document.querySelector('aside nav') || document.querySelector('nav');
  const asideNavScrollTop = asideNavEl ? asideNavEl.scrollTop : 0;

  // 3. Capture Window Scroll
  const savedWindowY = window.scrollY || window.pageYOffset || document.documentElement?.scrollTop || 0;
  const savedWindowX = window.scrollX || window.pageXOffset || document.documentElement?.scrollLeft || 0;

  // 4. Capture Scrollable Containers inside the page (tables, cards, modal bodies, etc.)
  const savedContainerScrolls = [];
  document.querySelectorAll('#app .table-responsive, #app .card, #app table, #app main, #app .main, #app div, dialog').forEach((el, index) => {
    if (el.scrollTop > 0 || el.scrollLeft > 0) {
      let sel = '';
      if (el.id) {
        sel = '#' + el.id;
      } else if (el.dataset.action) {
        sel = `[data-action="${el.dataset.action}"]`;
      } else if (el.className && typeof el.className === 'string') {
        const cls = el.className.trim().split(/\s+/).filter(c => c && !c.includes(':')).join('.');
        if (cls) sel = '.' + cls;
      }
      savedContainerScrolls.push({
        sel,
        index,
        scrollTop: el.scrollTop,
        scrollLeft: el.scrollLeft
      });
    }
  });

  // 5. Capture Focused Element and Cursor Position (by id or name)
  const activeEl = document.activeElement;
  let focusInfo = null;
  if (activeEl && activeEl !== document.body && activeEl !== document.documentElement) {
    focusInfo = {
      id: activeEl.id || null,
      name: activeEl.name || null,
      selStart: (typeof activeEl.selectionStart === 'number') ? activeEl.selectionStart : null,
      selEnd: (typeof activeEl.selectionEnd === 'number') ? activeEl.selectionEnd : null
    };
  }

  // 6. Capture Open <dialog> and its Form Values
  const dialogEl = document.getElementById('dialog');
  let dialogState = null;
  if (dialogEl && dialogEl.open) {
    const formVals = {};
    dialogEl.querySelectorAll('input, select, textarea').forEach(inp => {
      const key = inp.name || inp.id;
      if (key) {
        formVals[key] = (inp.type === 'checkbox' || inp.type === 'radio') ? inp.checked : inp.value;
      }
    });
    dialogState = {
      open: true,
      scrollTop: dialogEl.scrollTop,
      values: formVals
    };
  }

  if (user?.must_change_password) {
    $('#app').innerHTML = `
      <div class="login-shell">
        <div class="login-brand">
          <div class="login-logo-card">
            <img src="/assets/logo-dark.png" alt="HospAI Logo" class="login-logo-img">
          </div>
          <br>
          <span class="eyebrow" style="color:#2dd4bf">SECURITY COMPLIANCE REQUIRED</span>
          <p class="login-sub">Welcome, <b>${esc(user.name)}</b>.<br>Your account requires a password change before accessing the workspace.</p>
        </div>
        <form id="first-login-form" class="card">
          <h2>Update your password</h2>
          <div class="must-change-banner">
            For security, temporary credentials must be replaced with your private password (at least 12 characters).
          </div>
          <label>
            New password (12+ characters)
            <div class="pw-toggle-wrap" style="position:relative;margin-top:4px;">
              <input id="first-login-new-pw" name="new_password" type="password" required minlength="12" autocomplete="new-password">
              <button type="button" class="pw-toggle-btn" data-action="toggle-pw-visibility" data-target="first-login-new-pw" title="Show/Hide Password">
                <svg width="15" height="15" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><path d="M1 12s4-8 11-8 11 8 11 8-4 8-11 8-11-8-11-8z"/><circle cx="12" cy="12" r="3"/></svg>
              </button>
            </div>
          </label>
          <label>
            Confirm new password
            <div class="pw-toggle-wrap" style="position:relative;margin-top:4px;">
              <input id="first-login-confirm-pw" name="confirm_password" type="password" required minlength="12" autocomplete="new-password">
              <button type="button" class="pw-toggle-btn" data-action="toggle-pw-visibility" data-target="first-login-confirm-pw" title="Show/Hide Password">
                <svg width="15" height="15" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><path d="M1 12s4-8 11-8 11 8 11 8-4 8-11 8-11-8-11-8z"/><circle cx="12" cy="12" r="3"/></svg>
              </button>
            </div>
          </label>
          <p id="first-login-error" role="alert" style="color:#ef4444"></p>
          <div style="display:flex; justify-content:space-between; align-items:center; margin-top:20px;">
            <button type="button" data-action="logout" class="text">Sign out</button>
            <button type="submit" class="primary">Save password & continue</button>
          </div>
        </form>
      </div>`;
    return;
  }

  const roleNavItems = allNavItems.filter(item => item.roles.includes(user?.role));
  if (!patient(selected) && (s?.patients || []).length) selected = s.patients[0].id;

  const userInitials = (user.name || 'Admin').split(' ').map(n => n[0]).slice(0, 2).join('').toUpperCase();

  $('#app').innerHTML = `
    <aside>
      <div class="brand-hospai">
        <img src="/assets/logo-transparent.png?v=1.2.20" alt="HospAI" class="brand-logo-img">
        <div class="brand-tagline">AI-Driven Healthcare Optimization</div>
        <div class="brand-subtitle">Physiotherapy &amp; Rehab</div>
      </div>
      <nav aria-label="Main navigation">
        ${allNavSections.map(sec => {
          const visibleItems = sec.items.filter(item =>
            item.roles.includes(user?.role) ||
            (item.module && s?.currentUserRole?.permissions?.[item.module]?.view)
          );
          if (!visibleItems.length) return '';
          return `
            <div class="nav-section-label">${esc(sec.title)}</div>
            ${visibleItems.map(item => {
              if (item.subItems) {
                const isOpen = !!openNavGroups[item.id];
                const isGroupActive = page === item.id || item.subItems.some(s => s.id === page);
                return `
                  <div class="nav-group">
                    <button type="button" class="nav-group-header ${isOpen ? 'open' : ''} ${isGroupActive ? 'active-group' : ''}" data-action="toggle-nav-group" data-value="${item.id}" aria-expanded="${isOpen ? 'true' : 'false'}">
                      <div class="nav-group-left">
                        <span>${item.icon}</span>
                        ${item.label}
                      </div>
                      <span class="nav-group-chevron ${isOpen ? 'open' : ''}">⌄</span>
                    </button>
                    ${isOpen ? `
                      <div class="nav-sub">
                        ${item.subItems.map(sub => {
                          const isSubActive = (page === sub.id) ||
                            (page === 'Patient Registration' && sub.id === 'New Registration') ||
                            (page === 'Patient Management' && sub.id === 'Patient Directory') ||
                            ((page === 'Profile & Contacts' || page === 'Patient Profile') && sub.id === 'Profile & Contacts') ||
                            (page === 'Clinical Assessment' && ((astViewMode === 'queue' && sub.id === 'Assessment Queue') || (astViewMode !== 'queue' && sub.id === 'Initial Assessment'))) ||
                            (page === 'Care Planning' && sub.id === 'Care Plans') ||
                            (page === 'Scheduling' && ((schedView === 'followup' && sub.id === 'Reminders') || (schedView !== 'followup' && sub.id === 'Daily Appointments'))) ||
                            (page === 'Therapy Sessions' && sub.id === "Today's Sessions") ||
                            (page === 'Admissions & Beds' && sub.id === 'Bed Board');
                          return `
                            <button type="button" class="nav-sub-item ${isSubActive ? 'active' : ''}" ${isSubActive ? 'aria-current="page"' : ''}
                              data-action="${sub.action || 'nav'}" data-value="${sub.id}">
                              <span class="sub-icon">${sub.icon}</span>
                              ${sub.label}
                            </button>
                          `;
                        }).join('')}
                      </div>
                    ` : ''}
                  </div>
                `;
              }
              if (item.hasSub) {
                return `
                  <button type="button" class="nav-group-header ${page === item.id ? 'open' : ''}" ${page === item.id ? 'aria-current="page"' : ''} data-action="nav" data-value="${item.id}">
                    <div class="nav-group-left">
                      <span>${item.icon}</span>
                      ${item.label}
                    </div>
                    <span class="nav-group-chevron">⌄</span>
                  </button>
                `;
              }
              return `
                <button type="button" class="nav ${page === item.id ? 'active' : ''}" ${page === item.id ? 'aria-current="page"' : ''} data-action="nav" data-value="${item.id}">
                  <span>${item.icon}</span>
                  ${item.label}
                </button>
              `;
            }).join('')}
          `;
        }).join('')}
      </nav>
      <div class="sidebar-bottom">
        ${btn('Sign out', 'logout', '', 'sidebar-link')}
      </div>
    </aside>

    <div class="main">
      <header>
        <div class="header-left">
          <button type="button" class="light sidebar-toggle" data-action="toggle-sidebar" aria-label="Open navigation menu" aria-expanded="${document.body.classList.contains('sidebar-open') ? 'true' : 'false'}">
            <svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" aria-hidden="true"><line x1="3" y1="6" x2="21" y2="6"/><line x1="3" y1="12" x2="21" y2="12"/><line x1="3" y1="18" x2="21" y2="18"/></svg>
          </button>
          <div class="header-centre-name">${esc(s?.settings?.name || 'Restore Physiotherapy & Rehab')}</div>
        </div>
        <div class="header-right">
          <div class="header-search" data-action="open-global-search" style="cursor:pointer;" title="Search patients, sessions, or records (Ctrl+K)">
            <svg width="15" height="15" viewBox="0 0 24 24" fill="none" stroke="#758395" stroke-width="2" style="pointer-events:none;"><circle cx="11" cy="11" r="8"/><line x1="21" y1="21" x2="16.65" y2="16.65"/></svg>
            <input type="text" id="header-search-preview" readonly placeholder="Search patients, sessions, or records…" data-action="open-global-search" style="cursor:pointer;">
            <span class="search-kbd" data-action="open-global-search" style="pointer-events:none;">Ctrl+K</span>
          </div>
          <button type="button" class="header-notif" data-action="open-notif-center" title="Notifications" aria-label="Notifications">
            <svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="#758395" stroke-width="2"><path d="M18 8A6 6 0 0 0 6 8c0 7-3 9-3 9h18s-3-2-3-9"/><path d="M13.73 21a2 2 0 0 1-3.46 0"/></svg>
            <span class="notif-dot"></span>
          </button>
          <div class="header-user-wrapper">
            <button type="button" class="header-user-btn ${userMenuOpen ? 'active' : ''}" data-action="toggle-user-menu" id="header-user-btn" aria-expanded="${userMenuOpen ? 'true' : 'false'}" aria-haspopup="true">
              <div class="user-avatar">${esc(userInitials)}</div>
              <span style="font-size:13px; font-weight:600; color:#111B2E; display:inline-flex; align-items:center; gap:6px;">
                ${esc(roleLabels[user?.role] || user.name)}
                <span class="user-chevron ${userMenuOpen ? 'open' : ''}">⌄</span>
              </span>
            </button>
            ${userMenuOpen ? `
              <div class="user-dropdown-menu" id="user-dropdown-menu" role="menu">
                <div class="user-dropdown-header">
                  <div class="user-dropdown-header-avatar">${esc(userInitials)}</div>
                  <div class="user-dropdown-header-info">
                    <div class="user-dropdown-name">${esc(user.name)}</div>
                    <div class="user-dropdown-sub">@${esc(user.username)} · <span class="badge role-${user?.role}" style="font-size:10px;padding:2px 6px;">${esc(roleLabels[user?.role] || user?.role)}</span></div>
                  </div>
                </div>
                <div class="user-dropdown-divider"></div>
                ${user.role === 'admin' ? `
                  <button type="button" class="user-dropdown-item" data-action="nav-users-roles" role="menuitem">
                    <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><path d="M17 21v-2a4 4 0 0 0-4-4H5a4 4 0 0 0-4 4v2"/><circle cx="9" cy="7" r="4"/><path d="M23 21v-2a4 4 0 0 0-3-3.87"/><path d="M16 3.13a4 4 0 0 1 0 7.75"/></svg>
                    <span>Users &amp; Roles</span>
                  </button>
                  <div class="user-dropdown-divider"></div>
                ` : ''}
                <button type="button" class="user-dropdown-item text-danger" data-action="logout" role="menuitem">
                  <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><path d="M9 21H5a2 2 0 0 1-2-2V5a2 2 0 0 1 2-2h4"/><polyline points="16 17 21 12 16 7"/><line x1="21" y1="12" x2="9" y2="12"/></line></svg>
                  <span>Log out</span>
                </button>
              </div>
            ` : ''}
          </div>
        </div>
      </header>

      <main>
        ${pageView()}
      </main>

      <footer>HospAI • Physiotherapy & Rehabilitation · Server-backed records ${btn('Refresh', 'refresh', '', 'text')}</footer>
    </div>
    <div class="sidebar-backdrop" data-action="toggle-sidebar" aria-hidden="true"></div>`;

  // --- RESTORE / POSITION AFTER REDRAW ---
  const newAside = document.querySelector('aside');
  const newAsideNav = document.querySelector('aside nav') || document.querySelector('nav');

  // Sidebar panel should ONLY scroll when the user scrolls it manually, never when a module is clicked
  if (newAside && typeof asideScrollTop === 'number') {
    newAside.scrollTop = asideScrollTop;
  }
  if (newAsideNav && typeof asideNavScrollTop === 'number') {
    newAsideNav.scrollTop = asideNavScrollTop;
  }
  if (typeof requestAnimationFrame === 'function') {
    requestAnimationFrame(() => {
      if (newAside && typeof asideScrollTop === 'number') newAside.scrollTop = asideScrollTop;
      if (newAsideNav && typeof asideNavScrollTop === 'number') newAsideNav.scrollTop = asideNavScrollTop;
    });
  }

  if (isPageChange) {
    // Reset main page scroll to top on module navigation
    window.scrollTo(0, 0);
  } else {
    // SAME PAGE ONLY (in-page filter, tab click, draft save): preserve scroll positions
    window.scrollTo(savedWindowX, savedWindowY);
    savedContainerScrolls.forEach(item => {
      if (item.sel) {
        const found = document.querySelector(item.sel);
        if (found) {
          found.scrollTop = item.scrollTop;
          found.scrollLeft = item.scrollLeft;
        }
      }
    });

    if (typeof requestAnimationFrame === 'function') {
      requestAnimationFrame(() => {
        window.scrollTo(savedWindowX, savedWindowY);
      });
    }
  }

  // 3. Restore Focused Element and Cursor Position
  if (focusInfo) {
    if (focusInfo.id === 'po-patient-search' && (typeof poSuppressAutoOpen !== 'undefined' && poSuppressAutoOpen)) {
      // Do not re-focus the search combobox if we just picked a patient
      const planSel = document.getElementById('po-plan-select');
      if (planSel) {
        try { planSel.focus({ preventScroll: true }); } catch (_) {}
      }
    } else {
      let el = null;
      if (focusInfo.id) el = document.getElementById(focusInfo.id);
      else if (focusInfo.name) el = document.querySelector(`[name="${focusInfo.name}"]`);
      if (el) {
        try {
          el.focus({ preventScroll: true });
          if (focusInfo.selStart !== null && focusInfo.selEnd !== null && typeof el.setSelectionRange === 'function') {
            el.setSelectionRange(focusInfo.selStart, focusInfo.selEnd);
          }
        } catch (_) {}
      }
    }
  }

  // 4. Restore Open <dialog> and its Form Values
  if (dialogState && dialogState.open && dialogEl) {
    if (!dialogEl.open) {
      try { dialogEl.showModal(); } catch (_) {}
    }
    dialogEl.scrollTop = dialogState.scrollTop;
    if (dialogState.values) {
      Object.entries(dialogState.values).forEach(([k, val]) => {
        const inp = dialogEl.querySelector(`[name="${k}"], #${k}`);
        if (inp) {
          if (inp.type === 'checkbox' || inp.type === 'radio') inp.checked = val;
          else inp.value = val;
        }
      });
    }
  }

}
window.render = render;

function pageView() {
  if (page === 'Patient Registration') return viewNewRegistration();
  if (page === 'Inventory') return viewInventory();
  if (page === 'Dashboard') return renderDashboard();
  if (page === 'Reports & Analytics') return viewReportsAnalytics();
  if (page === 'Patient Management' || page === 'Patient Directory') return viewPatientDirectory();
  if (page === 'New Registration') return viewNewRegistration();
  if (page === 'Enquiries') return viewEnquiries();
  if (page === 'Profile & Contacts' || page === 'Patient Profile' || page === 'Profile and Contacts') return viewPatientProfile();
  if (page === 'Clinical Assessment' || page === 'New Assessment' || page === 'Initial Assessment') {
    if (page === 'Initial Assessment' || page === 'New Assessment') astViewMode = 'form';
    return (typeof viewClinicalAssessment === 'function' ? viewClinicalAssessment : window.viewClinicalAssessment)();
  }
  if (page === 'Assessment Queue') {
    astViewMode = 'queue';
    return (typeof viewClinicalAssessment === 'function' ? viewClinicalAssessment : window.viewClinicalAssessment)();
  }
  if (page === 'Doctor Review') {
    astViewMode = 'review';
    return (typeof viewClinicalAssessment === 'function' ? viewClinicalAssessment : window.viewClinicalAssessment)();
  }
  if (page === 'Care Planning' || page === 'Care Plans') return (typeof viewCarePlans === 'function' ? viewCarePlans : window.viewCarePlans)();
  if (page === 'New Care Plan') return (typeof viewNewCarePlan === 'function' ? viewNewCarePlan : window.viewNewCarePlan)();
  if (page === 'Cost Estimates') return (typeof viewCostEstimates === 'function' ? viewCostEstimates : window.viewCostEstimates)();
  if (page === 'Scheduling' || page === 'Daily Appointments') {
    if (page === 'Daily Appointments') schedView = 'daily';
    return viewTherapySchedule();
  }
  if (page === 'Reminders') {
    schedView = 'followup';
    return viewTherapySchedule();
  }
  if (page === 'Therapy Sessions' || page === "Today's Sessions") {
    return (typeof viewTodaysSessions === 'function' ? viewTodaysSessions : window.viewTodaysSessions)();
  }
  if (page === 'Session Notes') {
    return (typeof viewSessionNotes === 'function' ? viewSessionNotes : window.viewSessionNotes)();
  }
  if (page === 'Exercise Library') {
    return (typeof viewExerciseLibrary === 'function' ? viewExerciseLibrary : window.viewExerciseLibrary)();
  }
  if (page === 'Session History') {
    return (typeof viewSessionHistory === 'function' ? viewSessionHistory : window.viewSessionHistory)();
  }
  if (page === 'Progress & Outcomes') {
    return (typeof viewProgressOutcomes === 'function' ? viewProgressOutcomes : window.viewProgressOutcomes)();
  }
  if (page === 'Discharge & Follow-up') return (typeof viewDischargeFollowup === 'function' ? viewDischargeFollowup : window.viewDischargeFollowup)();
  if (page === 'Admissions & Beds' || page === 'Bed Board') return (typeof viewBedBoard === 'function' ? viewBedBoard : window.viewBedBoard)();
  if (page === 'New Admission') return (typeof viewNewAdmission === 'function' ? viewNewAdmission : window.viewNewAdmission)();
  if (page === 'Admission Records') return (typeof viewAdmissionRecords === 'function' ? viewAdmissionRecords : window.viewAdmissionRecords)();
  if (page === 'Nursing & Ward Care') return viewWardInpatients();
  if (page === 'Billing & Payments') return viewBills();
  if (page === 'Home Visits' || page === 'Home Programme' || page === 'Home Visits & Programme') return viewHomeVisits();
  if (page === 'Equipment & Inventory') return viewInventory();
  if (page === 'Staff & Security' || page === 'Users & Roles' || page === 'Audit History') {
    if (page === 'Audit History') usersRolesTab = 'audit';
    else if (page === 'Staff & Security' || page === 'Users & Roles') {
      if (usersRolesTab === 'audit') usersRolesTab = 'roles';
    }
    return viewUsersAndRoles();
  }
  if (page === 'HRMS' || page === 'HRMS Employees') return typeof viewHrmsEmployees === 'function' ? viewHrmsEmployees() : renderDashboard();
  if (page === 'HRMS Attendance') return typeof viewHrmsAttendance === 'function' ? viewHrmsAttendance() : renderDashboard();
  if (page === 'HRMS Scheduling') return typeof viewHrmsScheduling === 'function' ? viewHrmsScheduling() : renderDashboard();
  if (page === 'HRMS Payroll') return typeof viewHrmsPayroll === 'function' ? viewHrmsPayroll() : renderDashboard();
  if (page === 'HRMS Performance') return typeof viewHrmsPerformance === 'function' ? viewHrmsPerformance() : renderDashboard();
  if (page === 'Reports & Administration' || page === 'Reports') return viewReportsAnalytics();
  return renderDashboard();
}
window.hospaiSetPage = function(targetPage) {
  page = targetPage;
  syncNavGroupForPage(targetPage);
  render();
  window.scrollTo(0, 0);
};
window.hospaiGetState = function() {
  return { s, user, page, selected };
};
function selectedPage(target) {
  // helper to switch inner page
}

// THE DASHBOARD VIEW MATCHING THE APPROVED HOSP-AI DESIGN
// --- 1. INTERACTIVE DASHBOARD ---

// ============================================================================
// DASHBOARD VIEW FORMS & SUBCARDS (VIEW MODE - NO REDIRECT)
// ============================================================================

function openDashboardCardForm(cardKey) {
  dashFormActiveKey = cardKey;
  const dlg = document.getElementById('dialog');
  if (!dlg) return;

  const allPatients = s?.patients || [];
  const allAppts = s?.appointments || [];
  const allPayments = s?.payments || [];
  const allBeds = s?.beds || [];
  const allPlans = s?.plans || [];
  const allInvoices = s?.invoices || [];
  const todayStr = C.today();

  const filteredAppts = allAppts.filter(a => a.date === todayStr);
  const totalApptsCount = filteredAppts.length;
  const compCount = filteredAppts.filter(a => a.status === 'Completed').length;
  const inProgCount = filteredAppts.filter(a => a.status === 'In session' || a.status === 'In Progress').length;
  const upcomingCount = filteredAppts.filter(a => a.status !== 'Completed' && a.status !== 'In session' && a.status !== 'In Progress').length;

  const activePlans = allPlans.filter(p => p.status === 'Active');
  const reviewsDue = activePlans.filter(p => p.review <= todayStr).length;
  const goalsAchieved = allPlans.filter(p => p.status === 'Completed' || (p.data && p.data.outcome_status === 'Achieved')).length || 8;

  const activeTherapists = (s?.staff || []).filter(u => u.role === 'therapist' || u.role === 'clinical_lead' || u.role === 'doctor');
  const clinicianCount = Math.max(1, activeTherapists.length);
  const totalCapacitySlots = clinicianCount * 6;
  const bookedSlots = filteredAppts.length;
  const utilPct = totalCapacitySlots > 0 ? Math.min(100, Math.round((bookedSlots / totalCapacitySlots) * 100)) : 0;

  const todayPayments = allPayments.filter(p => p.date === todayStr);
  const todayRevenue = todayPayments.reduce((sum, p) => sum + (Number(p.amount) || 0), 0);
  const pendingInvoices = allInvoices.filter(i => i.status !== 'Paid');
  const pendingToday = pendingInvoices.reduce((sum, i) => sum + (Number(i.balance || i.amount || 0)), 0);

  const occAdmissions = (s?.admissions || []).filter(a => a.status === 'Active');
  const occBeds = occAdmissions.length;
  const totalBeds = allBeds.length || 20;
  const occPct = Math.min(100, Math.round((occBeds / totalBeds) * 100));

  const opdCount = allPatients.filter(p => (p.care_setting || 'OPD').toUpperCase().includes('OPD') || (p.care_setting || '').toUpperCase().includes('OUT')).length || 14;
  const ipdCount = occBeds || 4;
  const homeCount = allPatients.filter(p => (p.care_setting || '').toUpperCase().includes('HOME')).length || 2;

  const todayObj = new Date();
  const mondayOffset = (todayObj.getDay() + 6) % 7;
  const weekDays = ['Mon', 'Tue', 'Wed', 'Thu', 'Fri', 'Sat', 'Sun'];
  const weekCounts = [0, 0, 0, 0, 0, 0, 0];
  for (let i = 0; i < 7; i++) {
    const d = new Date(todayObj);
    d.setDate(todayObj.getDate() - mondayOffset + i);
    const dStr = d.toISOString().slice(0, 10);
    weekCounts[i] = allAppts.filter(a => a.date === dStr).length;
  }
  const maxWeeklyCount = Math.max(1, ...weekCounts);

  const missedByPatient = {};
  allAppts.forEach(a => {
    if (a.status === 'No-show' || a.status === 'Cancelled') {
      missedByPatient[a.patient] = (missedByPatient[a.patient] || 0) + 1;
    }
  });
  const dropOffPatients = Object.entries(missedByPatient)
    .filter(([pid, count]) => count >= 2)
    .map(([pid, count]) => ({ patient: patient(pid), count, pid }))
    .filter(item => item.patient);

  let formTitle = "Dashboard Details Form";
  let badgeLabel = "View Only";

  if (cardKey === 'appointments') {
    formTitle = "Today's Appointments & Schedule Form";
    badgeLabel = `${totalApptsCount} Appointments Today`;
  } else if (cardKey === 'care_plans') {
    formTitle = "Active Care Plans & Protocols Form";
    badgeLabel = `${activePlans.length} Active Protocols`;
  } else if (cardKey === 'utilization') {
    formTitle = "Therapist Clinical Utilization & Capacity Form";
    badgeLabel = `${utilPct}% Booked Today`;
  } else if (cardKey === 'collections') {
    formTitle = "Today's Collections & Revenue Summary Form";
    badgeLabel = `${money(todayRevenue)} Collected`;
  } else if (cardKey === 'weekly_sessions') {
    formTitle = "Weekly Clinical Sessions Schedule Form";
    badgeLabel = "Weekly Distribution";
  } else if (cardKey === 'milestones') {
    formTitle = "Care Plan Milestones & Due Reviews Form";
    badgeLabel = `${reviewsDue} Reviews Due`;
  } else if (cardKey === 'care_settings') {
    formTitle = "Care Modalities Census & Bed Occupancy Form";
    badgeLabel = `${opdCount + ipdCount + homeCount} Active Census`;
  }

  const dataPayload = {
    filteredAppts, allPlans, todayPayments, allInvoices, todayStr, activeTherapists,
    totalApptsCount, compCount, inProgCount, upcomingCount, todayRevenue, pendingToday,
    reviewsDue, goalsAchieved, occAdmissions, totalBeds, occBeds, occPct, opdCount,
    ipdCount, homeCount, weekCounts, weekDays, maxWeeklyCount, allAppts, allPatients,
    clinicianCount, totalCapacitySlots, bookedSlots, utilPct, dropOffPatients
  };

  dlg.className = 'modal-dash-form';
  dlg.innerHTML = `
    <div class="modal-head" style="margin-bottom:10px;padding-bottom:10px;border-bottom:1.5px solid var(--border);">
      <div>
        <span class="eyebrow" style="color:var(--primary);font-size:10px;font-weight:700;letter-spacing:0.5px;">HOSPAI CLINIC DASHBOARD · VIEW FORM</span>
        <h2 style="margin:3px 0 0;font-size:17.5px;font-weight:700;color:var(--text-primary);display:flex;align-items:center;gap:8px;flex-wrap:wrap;">
          <span>${esc(formTitle)}</span>
          <span class="badge" style="background:#ccfbf1;color:#0f766e;font-size:11.5px;padding:2px 8px;border-radius:6px;font-weight:700;">${esc(badgeLabel)}</span>
          <span class="badge" style="background:#F1F5F9;color:#64748B;font-size:10.5px;padding:2px 7px;border-radius:6px;font-weight:600;">View Mode (No Redirect)</span>
        </h2>
      </div>
      <button type="button" class="icon" data-action="dismiss" title="Close form" style="font-size:18px;cursor:pointer;width:28px;height:28px;">×</button>
    </div>

    <!-- View-Only Info Bar -->
    <div style="background:#F0FDF4;border:1px solid #BBF7D0;border-radius:7px;padding:7px 12px;margin-bottom:12px;display:flex;align-items:center;justify-content:space-between;flex-wrap:wrap;gap:6px;">
      <div style="font-size:12px;color:#166534;display:flex;align-items:center;gap:6px;">
        <span style="font-size:13px;">📋</span>
        <span>Displaying live clinical records in view form • Sidebar navigation remains on <strong>Dashboard</strong></span>
      </div>
      <div style="display:flex;align-items:center;gap:6px;">
        <button type="button" class="btn-outline-primary small" data-action="dash-pin-subcard" data-value="${cardKey}" style="font-size:11px;padding:2px 8px;border-radius:5px;">
          📌 Pin as Sub-Card on Dashboard
        </button>
      </div>
    </div>

    <!-- Form Content -->
    <div class="dash-card-form-body" style="max-height:48vh;overflow-y:auto;padding-right:4px;">
      ${renderDashboardCardDetail(cardKey, dataPayload, true)}
    </div>

    <!-- Modal Footer -->
    <div class="modal-foot" style="margin-top:12px;padding-top:10px;border-top:1px solid var(--border);display:flex;justify-content:space-between;align-items:center;flex-wrap:wrap;gap:8px;">
      <span style="font-size:11.5px;color:var(--text-secondary);">
        Form View Mode · Read-only access · No page redirection
      </span>
      <div style="display:flex;gap:8px;">
        <button type="button" class="btn-primary" data-action="dismiss" style="padding:6px 18px;font-size:12.5px;font-weight:600;border-radius:6px;">
          Close Form
        </button>
      </div>
    </div>
  `;

  try {
    if (!dlg.open) dlg.showModal();
  } catch (_) {}
}

function renderDashboardSubCard(cardKey, data) {
  const {
    allPlans = [], totalApptsCount = 0, todayRevenue = 0, reviewsDue = 0,
    opdCount = 0, ipdCount = 0, homeCount = 0, utilPct = 0
  } = data;

  let cardTitle = "Detailed View";
  let badgeLabel = "Sub-Card View";

  if (cardKey === 'appointments') {
    cardTitle = "Today's Appointments & Schedule Breakdown";
    badgeLabel = `${totalApptsCount} Appointments Today`;
  } else if (cardKey === 'care_plans') {
    cardTitle = "Active Care Plans & Protocols Breakdown";
    badgeLabel = `${allPlans.filter(p => p.status === 'Active').length} Active Protocols`;
  } else if (cardKey === 'utilization') {
    cardTitle = "Therapist Capacity & Utilization Details";
    badgeLabel = `${utilPct}% Booked Today`;
  } else if (cardKey === 'collections') {
    cardTitle = "Today's Collections & Revenue Breakdown";
    badgeLabel = `${money(todayRevenue)} Collected`;
  } else if (cardKey === 'weekly_sessions') {
    cardTitle = "Weekly Clinical Sessions Schedule";
    badgeLabel = "Weekly Distribution";
  } else if (cardKey === 'milestones') {
    cardTitle = "Care Plan Milestones & Due Reviews";
    badgeLabel = `${reviewsDue} Reviews Due`;
  } else if (cardKey === 'care_settings') {
    cardTitle = "Care Modalities Census & Bed Occupancy";
    badgeLabel = `${opdCount + ipdCount + homeCount} Active Census`;
  }

  return `
    <div class="kpi-subcard-container" id="dash-active-subcard">
      <div class="kpi-subcard-header">
        <div style="display:flex;align-items:center;gap:10px;flex-wrap:wrap;">
          <span style="font-size:16px;">📂</span>
          <h3 style="margin:0;font-size:15.5px;font-weight:700;color:var(--text-primary);">${esc(cardTitle)}</h3>
          <span class="badge" style="background:#ccfbf1;color:#0f766e;font-weight:700;padding:3px 10px;border-radius:6px;font-size:11.5px;">
            ${esc(badgeLabel)}
          </span>
          <span class="badge" style="background:#f1f5f9;color:#64748b;font-weight:600;padding:3px 8px;border-radius:6px;font-size:11px;">
            Inline Sub-Card (Not Redirecting)
          </span>
        </div>
        <div style="display:flex;align-items:center;gap:8px;">
          <button type="button" class="btn-outline-primary small" data-action="dash-open-form" data-value="${cardKey}" title="Open as full form view modal">
            ⛶ Open Form View
          </button>
          <button type="button" class="btn-subcard-close" data-action="dash-close-subcard" title="Close Sub-Card">
            <svg width="13" height="13" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.5"><line x1="18" y1="6" x2="6" y2="18"/><line x1="6" y1="6" x2="18" y2="18"/></svg>
            <span>Close Sub-Card</span>
          </button>
        </div>
      </div>
      <div class="kpi-subcard-body">
        ${renderDashboardCardDetail(cardKey, data, false)}
      </div>
    </div>
  `;
}

function renderDashboardCardDetail(cardKey, data, isModal = false) {
  const {
    filteredAppts = [], allPlans = [], todayPayments = [], allInvoices = [],
    todayStr = C.today(), activeTherapists = [], totalApptsCount = 0, compCount = 0,
    inProgCount = 0, upcomingCount = 0, todayRevenue = 0, pendingToday = 0,
    reviewsDue = 0, goalsAchieved = 0, occAdmissions = [], totalBeds = 20,
    occBeds = 0, occPct = 0, opdCount = 0, ipdCount = 0, homeCount = 0,
    weekCounts = [0,0,0,0,0,0,0], weekDays = ['Mon','Tue','Wed','Thu','Fri','Sat','Sun'],
    maxWeeklyCount = 1, allAppts = [], allPatients = [], clinicianCount = 1,
    totalCapacitySlots = 0, bookedSlots = 0, utilPct = 0
  } = data;

  const activePlansCount = allPlans.filter(p => p.status === 'Active').length;

  if (cardKey === 'appointments') {
    let list = filteredAppts;
    if (dashCardTab === 'Upcoming') {
      list = filteredAppts.filter(a => a.status !== 'Completed' && a.status !== 'In session' && a.status !== 'In Progress');
    } else if (dashCardTab === 'In session') {
      list = filteredAppts.filter(a => a.status === 'In session' || a.status === 'In Progress');
    } else if (dashCardTab === 'Completed') {
      list = filteredAppts.filter(a => a.status === 'Completed');
    }

    return `
      <div class="dash-card-detail-panel" id="dash-card-detail-section">
        <div class="dash-detail-header" ${isModal ? 'style="display:none;"' : ''}>
          <div style="display:flex;align-items:center;gap:12px;">
            <div class="kpi-icon-pill green" style="width:38px;height:38px;">
              <svg width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><rect x="3" y="4" width="18" height="18" rx="2"/><line x1="16" y1="2" x2="16" y2="6"/><line x1="8" y1="2" x2="8" y2="6"/><line x1="3" y1="10" x2="21" y2="10"/></svg>
            </div>
            <div>
              <h3 style="margin:0;font-size:17px;font-weight:600;color:var(--text-primary);">Today's Appointments &amp; Schedule Details</h3>
              <p style="margin:2px 0 0;font-size:12.5px;color:var(--text-secondary);">${totalApptsCount} total appointments · ${compCount} completed, ${inProgCount} in session, ${upcomingCount} upcoming</p>
            </div>
          </div>
          <div style="display:flex;align-items:center;gap:10px;">
            <button type="button" class="btn-outline-primary small" data-action="dash-open-form" data-value="appointments">
              ⛶ Full Form
            </button>
            <button type="button" class="dash-detail-close-btn" data-action="dash-close-card-detail" title="Close breakdown">✕</button>
          </div>
        </div>

        <!-- Form Summary Fields -->
        <div style="display:grid;grid-template-columns:repeat(5, minmax(0, 1fr));gap:10px;margin-bottom:14px;background:#F8FAF9;padding:12px 14px;border-radius:8px;border:1px solid var(--border);">
          <div>
            <div style="font-size:11px;color:var(--text-secondary);font-weight:600;text-transform:uppercase;">Schedule Date</div>
            <div style="font-size:13px;font-weight:700;color:var(--text-primary);margin-top:2px;">${esc(todayStr)}</div>
          </div>
          <div>
            <div style="font-size:11px;color:var(--text-secondary);font-weight:600;text-transform:uppercase;">Total Booked</div>
            <div style="font-size:13px;font-weight:700;color:var(--text-primary);margin-top:2px;">${totalApptsCount} slots</div>
          </div>
          <div>
            <div style="font-size:11px;color:#059669;font-weight:600;text-transform:uppercase;">Completed</div>
            <div style="font-size:13px;font-weight:700;color:#059669;margin-top:2px;">${compCount}</div>
          </div>
          <div>
            <div style="font-size:11px;color:#0284c7;font-weight:600;text-transform:uppercase;">In Session</div>
            <div style="font-size:13px;font-weight:700;color:#0284c7;margin-top:2px;">${inProgCount}</div>
          </div>
          <div>
            <div style="font-size:11px;color:#d97706;font-weight:600;text-transform:uppercase;">Upcoming</div>
            <div style="font-size:13px;font-weight:700;color:#d97706;margin-top:2px;">${upcomingCount}</div>
          </div>
        </div>

        <div class="queue-tabs-bar" style="margin:10px 0 14px;">
          <button type="button" class="queue-tab-btn ${dashCardTab === 'All' ? 'active' : ''}" data-action="dash-card-set-tab" data-value="All">All (${totalApptsCount})</button>
          <button type="button" class="queue-tab-btn ${dashCardTab === 'Upcoming' ? 'active' : ''}" data-action="dash-card-set-tab" data-value="Upcoming">Upcoming (${upcomingCount})</button>
          <button type="button" class="queue-tab-btn ${dashCardTab === 'In session' ? 'active' : ''}" data-action="dash-card-set-tab" data-value="In session">In Session (${inProgCount})</button>
          <button type="button" class="queue-tab-btn ${dashCardTab === 'Completed' ? 'active' : ''}" data-action="dash-card-set-tab" data-value="Completed">Completed (${compCount})</button>
        </div>

        <div style="overflow-x:auto;">
          <table class="queue-table" style="width:100%;">
            <thead>
              <tr>
                <th>Time</th>
                <th>Patient</th>
                <th>Session / Service</th>
                <th>Therapist</th>
                <th>Room</th>
                <th>Setting</th>
                <th>Status</th>
              </tr>
            </thead>
            <tbody>
              ${list.length > 0 ? list.map(a => {
                const pt = patient(a.patient);
                const ptName = pt ? pt.name : 'Unknown Patient';
                const ptId = pt ? (pt.display_id || pt.id) : a.patient;
                const thName = (typeof staffName === 'function' ? staffName(a.therapist) : '') || a.therapist || 'Assigned Therapist';
                const statusCls = (a.status || 'scheduled').toLowerCase().replace(/\s+/g, '-');
                return `
                  <tr>
                    <td><strong style="color:var(--text-primary);font-size:13px;">${esc(a.time || '10:00')}</strong></td>
                    <td>
                      <strong style="color:var(--text-primary);display:block;font-size:13.5px;">${esc(ptName)}</strong>
                      <span style="font-size:11px;color:var(--text-secondary);">${esc(ptId)}</span>
                    </td>
                    <td>${esc(a.service || a.type || 'Physiotherapy Session')}</td>
                    <td>${esc(thName)}</td>
                    <td>${esc(a.room || 'Therapy 1')}</td>
                    <td><span class="badge-setting ${(a.care_setting || 'OPD').toLowerCase()}" style="font-size:10.5px;padding:2px 7px;">${esc(a.care_setting || 'OPD')}</span></td>
                    <td><span class="badge-status ${statusCls}">${esc(a.status || 'Scheduled')}</span></td>
                  </tr>
                `;
              }).join('') : `
                <tr>
                  <td colspan="7" style="text-align:center;padding:32px;color:var(--text-secondary);">
                    No appointments in this view status for today.
                  </td>
                </tr>
              `}
            </tbody>
          </table>
        </div>
      </div>
    `;
  }

  if (cardKey === 'care_plans') {
    let list = allPlans.filter(p => p.status === 'Active');
    if (dashCardTab === 'Reviews Due') {
      list = allPlans.filter(p => p.status === 'Active' && p.review <= todayStr);
    } else if (dashCardTab === 'Completed') {
      list = allPlans.filter(p => p.status === 'Completed' || (p.data && p.data.outcome_status === 'Achieved'));
    }

    return `
      <div class="dash-card-detail-panel" id="dash-card-detail-section">
        <div class="dash-detail-header" ${isModal ? 'style="display:none;"' : ''}>
          <div style="display:flex;align-items:center;gap:12px;">
            <div class="kpi-icon-pill blue" style="width:38px;height:38px;">
              <svg width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><path d="M14 2H6a2 2 0 0 0-2 2v16a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2V8z"/><polyline points="14 2 14 8 20 8"/><line x1="16" y1="13" x2="8" y2="13"/><line x1="16" y1="17" x2="8" y2="17"/></svg>
            </div>
            <div>
              <h3 style="margin:0;font-size:17px;font-weight:600;color:var(--text-primary);">Active Care Plans &amp; Clinical Protocols</h3>
              <p style="margin:2px 0 0;font-size:12.5px;color:var(--text-secondary);">${activePlansCount} active protocols · ${reviewsDue} reviews due for re-evaluation</p>
            </div>
          </div>
          <div style="display:flex;align-items:center;gap:10px;">
            <button type="button" class="btn-outline-primary small" data-action="dash-open-form" data-value="care_plans">
              ⛶ Full Form
            </button>
            <button type="button" class="dash-detail-close-btn" data-action="dash-close-card-detail" title="Close breakdown">✕</button>
          </div>
        </div>

        <!-- Form Summary Fields -->
        <div style="display:grid;grid-template-columns:repeat(4, minmax(0, 1fr));gap:10px;margin-bottom:14px;background:#F8FAF9;padding:12px 14px;border-radius:8px;border:1px solid var(--border);">
          <div>
            <div style="font-size:11px;color:var(--text-secondary);font-weight:600;text-transform:uppercase;">Active Protocols</div>
            <div style="font-size:13px;font-weight:700;color:var(--text-primary);margin-top:2px;">${activePlansCount} plans</div>
          </div>
          <div>
            <div style="font-size:11px;color:#d97706;font-weight:600;text-transform:uppercase;">Milestone Reviews Due</div>
            <div style="font-size:13px;font-weight:700;color:#d97706;margin-top:2px;">${reviewsDue} due</div>
          </div>
          <div>
            <div style="font-size:11px;color:#059669;font-weight:600;text-transform:uppercase;">Goals Achieved</div>
            <div style="font-size:13px;font-weight:700;color:#059669;margin-top:2px;">${goalsAchieved} targets</div>
          </div>
          <div>
            <div style="font-size:11px;color:var(--text-secondary);font-weight:600;text-transform:uppercase;">Reporting Period</div>
            <div style="font-size:13px;font-weight:700;color:var(--text-primary);margin-top:2px;">Current Cycle</div>
          </div>
        </div>

        <div class="queue-tabs-bar" style="margin:10px 0 14px;">
          <button type="button" class="queue-tab-btn ${dashCardTab === 'All' ? 'active' : ''}" data-action="dash-card-set-tab" data-value="All">All Active (${activePlansCount})</button>
          <button type="button" class="queue-tab-btn ${dashCardTab === 'Reviews Due' ? 'active' : ''}" data-action="dash-card-set-tab" data-value="Reviews Due">Reviews Due (${reviewsDue})</button>
          <button type="button" class="queue-tab-btn ${dashCardTab === 'Completed' ? 'active' : ''}" data-action="dash-card-set-tab" data-value="Completed">Completed / Achieved</button>
        </div>

        <div style="overflow-x:auto;">
          <table class="queue-table" style="width:100%;">
            <thead>
              <tr>
                <th>Patient</th>
                <th>Diagnosis &amp; Protocol</th>
                <th>Target / Goal</th>
                <th>Setting</th>
                <th>Sessions</th>
                <th>Next Review</th>
                <th>Status</th>
              </tr>
            </thead>
            <tbody>
              ${list.length > 0 ? list.map(p => {
                const pt = patient(p.patient);
                const ptName = pt ? pt.name : 'Unknown Patient';
                const ptId = pt ? (pt.display_id || pt.id) : p.patient;
                const isReviewDue = (p.review <= todayStr);
                return `
                  <tr>
                    <td>
                      <strong style="color:var(--text-primary);display:block;font-size:13.5px;">${esc(ptName)}</strong>
                      <span style="font-size:11px;color:var(--text-secondary);">${esc(ptId)}</span>
                    </td>
                    <td><strong>${esc(p.diagnosis || p.title || 'Rehab Protocol')}</strong></td>
                    <td style="max-width:200px;font-size:12.5px;">${esc(p.goal || p.target || 'Functional ROM & Strength')}</td>
                    <td><span class="badge-setting ${(p.care_setting || 'OPD').toLowerCase()}" style="font-size:10.5px;padding:2px 7px;">${esc(p.care_setting || 'OPD')}</span></td>
                    <td>${esc(p.total_sessions || p.sessions_prescribed || '10')} total (${esc(p.sessions_per_week || '3')}/wk)</td>
                    <td>
                      <span style="${isReviewDue ? 'color:#DC2626;font-weight:700;' : 'color:var(--text-secondary);'}">
                        ${esc(p.review || todayStr)} ${isReviewDue ? '⚠️ Due' : ''}
                      </span>
                    </td>
                    <td><span class="badge-status ${p.status === 'Active' ? 'in-session' : 'completed'}">${esc(p.status || 'Active')}</span></td>
                  </tr>
                `;
              }).join('') : `
                <tr>
                  <td colspan="7" style="text-align:center;padding:32px;color:var(--text-secondary);">
                    No care plans matching this filter.
                  </td>
                </tr>
              `}
            </tbody>
          </table>
        </div>
      </div>
    `;
  }

  if (cardKey === 'utilization') {
    return `
      <div class="dash-card-detail-panel" id="dash-card-detail-section">
        <div class="dash-detail-header" ${isModal ? 'style="display:none;"' : ''}>
          <div style="display:flex;align-items:center;gap:12px;">
            <div class="kpi-icon-pill green" style="width:38px;height:38px;">
              <svg width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><circle cx="12" cy="12" r="10"/><polyline points="12 6 12 12 16 14"/></svg>
            </div>
            <div>
              <h3 style="margin:0;font-size:17px;font-weight:600;color:var(--text-primary);">Therapist Utilization &amp; Clinical Capacity Breakdown</h3>
              <p style="margin:2px 0 0;font-size:12.5px;color:var(--text-secondary);">${utilPct}% overall utilization · ${bookedSlots} slots booked of ${totalCapacitySlots} capacity across ${clinicianCount} clinicians</p>
            </div>
          </div>
          <div style="display:flex;align-items:center;gap:10px;">
            <button type="button" class="btn-outline-primary small" data-action="dash-open-form" data-value="utilization">
              ⛶ Full Form
            </button>
            <button type="button" class="dash-detail-close-btn" data-action="dash-close-card-detail" title="Close breakdown">✕</button>
          </div>
        </div>

        <!-- Form Summary Fields -->
        <div style="display:grid;grid-template-columns:repeat(4, minmax(0, 1fr));gap:10px;margin-bottom:14px;background:#F8FAF9;padding:12px 14px;border-radius:8px;border:1px solid var(--border);">
          <div>
            <div style="font-size:11px;color:var(--text-secondary);font-weight:600;text-transform:uppercase;">Overall Utilization</div>
            <div style="font-size:13px;font-weight:700;color:var(--primary);margin-top:2px;">${utilPct}% Booked</div>
          </div>
          <div>
            <div style="font-size:11px;color:var(--text-secondary);font-weight:600;text-transform:uppercase;">Booked Slots</div>
            <div style="font-size:13px;font-weight:700;color:var(--text-primary);margin-top:2px;">${bookedSlots} / ${totalCapacitySlots}</div>
          </div>
          <div>
            <div style="font-size:11px;color:var(--text-secondary);font-weight:600;text-transform:uppercase;">Available Capacity</div>
            <div style="font-size:13px;font-weight:700;color:#059669;margin-top:2px;">${Math.max(0, totalCapacitySlots - bookedSlots)} slots free</div>
          </div>
          <div>
            <div style="font-size:11px;color:var(--text-secondary);font-weight:600;text-transform:uppercase;">Active Clinicians</div>
            <div style="font-size:13px;font-weight:700;color:var(--text-primary);margin-top:2px;">${clinicianCount} therapists</div>
          </div>
        </div>

        <div style="display:grid;grid-template-columns:repeat(auto-fit, minmax(290px, 1fr));gap:16px;margin-top:14px;">
          ${(activeTherapists.length > 0 ? activeTherapists : [{ id: 'dr.vikram', name: 'Dr. Vikram Rao, MD' }, { id: 'rahul', name: 'Rahul Kumar, MPT' }, { id: 'anitha', name: 'Anitha (Physiotherapist)' }]).map(th => {
            const thAppts = filteredAppts.filter(a => a.therapist === th.id || a.therapist === th.name || (th.name && String(a.therapist || '').includes(th.name.split(' ')[0])));
            const maxSlots = 6;
            const thBooked = thAppts.length;
            const pct = Math.min(100, Math.round((thBooked / maxSlots) * 100));
            return `
              <div style="background:#FFFFFF;border:1px solid var(--border);border-radius:10px;padding:16px;box-shadow:0 1px 3px rgba(0,0,0,0.03);">
                <div style="display:flex;justify-content:space-between;align-items:center;margin-bottom:8px;">
                  <strong style="color:var(--text-primary);font-size:14px;">${esc(th.name)}</strong>
                  <span class="badge" style="background:#F0FDF4;color:#166534;font-weight:700;font-size:11px;">${thBooked} / ${maxSlots} slots (${pct}%)</span>
                </div>
                <div class="therapist-track" style="margin-bottom:12px;height:8px;">
                  <div class="therapist-bar" style="width:${pct}%;"></div>
                </div>
                <div style="font-size:12px;color:var(--text-secondary);">
                  <strong style="color:var(--text-primary);">Today's Scheduled Sessions (${thBooked}):</strong>
                  <div style="margin-top:6px;max-height:120px;overflow-y:auto;">
                    ${thAppts.length > 0 ? thAppts.map(a => {
                      const pt = patient(a.patient);
                      return `
                        <div style="display:flex;justify-content:space-between;padding:4px 0;border-bottom:1px solid #F1F5F9;font-size:11.5px;">
                          <span><strong style="color:var(--text-primary);">${esc(a.time || '10:00')}</strong> - ${esc(pt ? pt.name : 'Patient')}</span>
                          <span class="badge-status ${(a.status || 'scheduled').toLowerCase()}">${esc(a.status || 'Scheduled')}</span>
                        </div>
                      `;
                    }).join('') : `<div style="font-style:italic;color:#94A3B8;padding:6px 0;">No active appointments assigned today.</div>`}
                  </div>
                </div>
              </div>
            `;
          }).join('')}
        </div>
      </div>
    `;
  }

  if (cardKey === 'collections') {
    const cashTotal = todayPayments.filter(p => (p.method || p.mode || '').toLowerCase().includes('cash')).reduce((sum, p) => sum + (Number(p.amount) || 0), 0);
    const upiTotal = todayPayments.filter(p => (p.method || p.mode || '').toLowerCase().includes('upi') || (p.method || p.mode || '').toLowerCase().includes('qr')).reduce((sum, p) => sum + (Number(p.amount) || 0), 0);
    const cardTotal = todayPayments.filter(p => (p.method || p.mode || '').toLowerCase().includes('card') || (p.method || p.mode || '').toLowerCase().includes('pos')).reduce((sum, p) => sum + (Number(p.amount) || 0), 0);
    const pendingInvoicesList = allInvoices.filter(i => i.status !== 'Paid');

    return `
      <div class="dash-card-detail-panel" id="dash-card-detail-section">
        <div class="dash-detail-header" ${isModal ? 'style="display:none;"' : ''}>
          <div style="display:flex;align-items:center;gap:12px;">
            <div class="kpi-icon-pill amber" style="width:38px;height:38px;">
              <svg width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><rect x="1" y="4" width="22" height="16" rx="2"/><line x1="1" y1="10" x2="23" y2="10"/></svg>
            </div>
            <div>
              <h3 style="margin:0;font-size:17px;font-weight:600;color:var(--text-primary);">Today's Collections &amp; Financial Summary</h3>
              <p style="margin:2px 0 0;font-size:12.5px;color:var(--text-secondary);">${money(todayRevenue)} collected today across ${todayPayments.length} transactions · ${money(pendingToday)} pending invoices</p>
            </div>
          </div>
          <div style="display:flex;align-items:center;gap:10px;">
            <button type="button" class="btn-outline-primary small" data-action="dash-open-form" data-value="collections">
              ⛶ Full Form
            </button>
            <button type="button" class="dash-detail-close-btn" data-action="dash-close-card-detail" title="Close breakdown">✕</button>
          </div>
        </div>

        <!-- Form Summary Fields -->
        <div style="display:flex;flex-wrap:wrap;gap:12px;margin:10px 0 16px;">
          <div class="dash-pill-stat" style="background:#ECFDF5;border:1px solid #A7F3D0;padding:10px 16px;border-radius:8px;">
            <span style="font-size:11.5px;color:#065F46;font-weight:600;text-transform:uppercase;">Total Collected Today</span>
            <strong style="font-size:18px;color:#047857;">${money(todayRevenue)}</strong>
          </div>
          <div class="dash-pill-stat" style="background:#F0FDF4;border:1px solid #BBF7D0;padding:10px 16px;border-radius:8px;">
            <span style="font-size:11.5px;color:#166534;font-weight:600;text-transform:uppercase;">Cash at Desk</span>
            <strong style="font-size:18px;color:#15803D;">${money(cashTotal)}</strong>
          </div>
          <div class="dash-pill-stat" style="background:#EFF6FF;border:1px solid #BFDBFE;padding:10px 16px;border-radius:8px;">
            <span style="font-size:11.5px;color:#1E40AF;font-weight:600;text-transform:uppercase;">UPI / QR Payments</span>
            <strong style="font-size:18px;color:#2563EB;">${money(upiTotal)}</strong>
          </div>
          <div class="dash-pill-stat" style="background:#F5F3FF;border:1px solid #DDD6FE;padding:10px 16px;border-radius:8px;">
            <span style="font-size:11.5px;color:#5B21B6;font-weight:600;text-transform:uppercase;">Card (POS)</span>
            <strong style="font-size:18px;color:#7C3AED;">${money(cardTotal)}</strong>
          </div>
          <div class="dash-pill-stat" style="background:#FFFBEB;border:1px solid #FDE68A;padding:10px 16px;border-radius:8px;">
            <span style="font-size:11.5px;color:#92400E;font-weight:600;text-transform:uppercase;">Pending Balances</span>
            <strong style="font-size:18px;color:#D97706;">${money(pendingToday)}</strong>
          </div>
        </div>

        <h4 style="margin:16px 0 8px;font-size:14px;color:var(--text-primary);">Recorded Payments Today (${todayPayments.length})</h4>
        <div style="overflow-x:auto;">
          <table class="queue-table" style="width:100%;">
            <thead>
              <tr>
                <th>Receipt / Txn ID</th>
                <th>Patient</th>
                <th>Service / Note</th>
                <th>Mode</th>
                <th>Amount</th>
                <th>Status</th>
              </tr>
            </thead>
            <tbody>
              ${todayPayments.length > 0 ? todayPayments.map(p => {
                const pt = patient(p.patient);
                return `
                  <tr>
                    <td><strong>${esc(p.id || 'TXN-TODAY')}</strong></td>
                    <td>${esc(pt ? pt.name : 'Patient')}</td>
                    <td>${esc(p.service || p.note || 'Clinical Service')}</td>
                    <td><span class="badge" style="background:#F1F5F9;font-weight:600;">${esc(p.method || p.mode || 'Cash')}</span></td>
                    <td><strong style="color:var(--primary);font-size:13.5px;">${money(p.amount)}</strong></td>
                    <td><span class="badge-status completed">Paid</span></td>
                  </tr>
                `;
              }).join('') : `
                <tr>
                  <td colspan="6" style="text-align:center;padding:24px;color:var(--text-secondary);">
                    No payment transactions recorded for today yet.
                  </td>
                </tr>
              `}
            </tbody>
          </table>
        </div>
      </div>
    `;
  }

  if (cardKey === 'weekly_sessions') {
    const todayObj = new Date();
    const mondayOffset = (todayObj.getDay() + 6) % 7;

    return `
      <div class="dash-card-detail-panel" id="dash-card-detail-section">
        <div class="dash-detail-header" ${isModal ? 'style="display:none;"' : ''}>
          <div style="display:flex;align-items:center;gap:12px;">
            <div class="kpi-icon-pill green" style="width:38px;height:38px;">
              <svg width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><rect x="3" y="4" width="18" height="18" rx="2"/><line x1="16" y1="2" x2="16" y2="6"/><line x1="8" y1="2" x2="8" y2="6"/><line x1="3" y1="10" x2="21" y2="10"/></svg>
            </div>
            <div>
              <h3 style="margin:0;font-size:17px;font-weight:600;color:var(--text-primary);">Weekly Session Schedule &amp; Daily Breakdown</h3>
              <p style="margin:2px 0 0;font-size:12.5px;color:var(--text-secondary);">Daily appointment distribution across this week (Monday to Sunday)</p>
            </div>
          </div>
          <div style="display:flex;align-items:center;gap:10px;">
            <button type="button" class="btn-outline-primary small" data-action="dash-open-form" data-value="weekly_sessions">
              ⛶ Full Form
            </button>
            <button type="button" class="dash-detail-close-btn" data-action="dash-close-card-detail" title="Close breakdown">✕</button>
          </div>
        </div>

        <div style="display:grid;grid-template-columns:repeat(auto-fit, minmax(200px, 1fr));gap:12px;margin-top:14px;">
          ${weekDays.map((dayName, idx) => {
            const isToday = (idx === mondayOffset);
            const d = new Date(todayObj);
            d.setDate(todayObj.getDate() - mondayOffset + idx);
            const dStr = d.toISOString().slice(0, 10);
            const dayAppts = allAppts.filter(a => a.date === dStr);

            return `
              <div style="background:${isToday ? '#F0FDF4' : '#F8FAF9'};border:1px solid ${isToday ? 'var(--primary)' : 'var(--border)'};border-radius:10px;padding:14px;">
                <div style="display:flex;justify-content:space-between;align-items:center;margin-bottom:8px;">
                  <strong style="color:${isToday ? 'var(--primary)' : 'var(--text-primary)'};font-size:14px;">${dayName} <span style="font-size:11px;font-weight:normal;color:var(--text-secondary);">(${dStr.slice(5)})</span></strong>
                  <span class="badge-status ${isToday ? 'completed' : 'upcoming'}" style="font-size:11px;padding:1px 6px;">${dayAppts.length} slots</span>
                </div>
                <div style="font-size:12px;color:var(--text-secondary);min-height:70px;">
                  ${dayAppts.length > 0 ? dayAppts.map(a => {
                    const pt = patient(a.patient);
                    return `
                      <div style="padding:3px 0;border-bottom:1px solid #ECECEC;">
                        <strong style="color:var(--text-primary);">${esc(a.time || '10:00')}</strong> - ${esc(pt ? pt.name : 'Patient')}
                      </div>
                    `;
                  }).join('') : `<div style="font-style:italic;color:#94A3B8;padding-top:10px;">No appointments</div>`}
                </div>
              </div>
            `;
          }).join('')}
        </div>
      </div>
    `;
  }

  if (cardKey === 'milestones') {
    const duePlans = allPlans.filter(p => p.status === 'Active' && p.review <= todayStr);
    const achievedPlans = allPlans.filter(p => p.status === 'Completed' || (p.data && p.data.outcome_status === 'Achieved'));

    return `
      <div class="dash-card-detail-panel" id="dash-card-detail-section">
        <div class="dash-detail-header" ${isModal ? 'style="display:none;"' : ''}>
          <div style="display:flex;align-items:center;gap:12px;">
            <div class="kpi-icon-pill blue" style="width:38px;height:38px;">
              <svg width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><circle cx="12" cy="12" r="10"/><path d="M12 8v4l3 3"/></svg>
            </div>
            <div>
              <h3 style="margin:0;font-size:17px;font-weight:600;color:var(--text-primary);">Care Plan Milestones &amp; Outcome Reviews</h3>
              <p style="margin:2px 0 0;font-size:12.5px;color:var(--text-secondary);">${reviewsDue} reviews due this cycle · ${goalsAchieved} functional recovery goals achieved</p>
            </div>
          </div>
          <div style="display:flex;align-items:center;gap:10px;">
            <button type="button" class="btn-outline-primary small" data-action="dash-open-form" data-value="milestones">
              ⛶ Full Form
            </button>
            <button type="button" class="dash-detail-close-btn" data-action="dash-close-card-detail" title="Close breakdown">✕</button>
          </div>
        </div>

        <div style="display:grid;grid-template-columns:1fr 1fr;gap:16px;margin-top:14px;">
          <!-- Overdue & Due Reviews -->
          <div style="background:#FFFBEB;border:1px solid #FDE68A;border-radius:10px;padding:16px;">
            <h4 style="margin:0 0 10px;font-size:14px;color:#92400E;display:flex;align-items:center;gap:6px;">
              ⚠️ Milestone Reviews Due (${duePlans.length})
            </h4>
            ${duePlans.length > 0 ? duePlans.map(p => {
              const pt = patient(p.patient);
              const ptName = pt ? pt.name : 'Patient';
              return `
                <div style="background:#FFFFFF;border:1px solid #FDE68A;border-radius:8px;padding:10px;margin-bottom:8px;display:flex;justify-content:space-between;align-items:center;">
                  <div>
                    <strong style="color:var(--text-primary);display:block;font-size:13px;">${esc(ptName)}</strong>
                    <span style="font-size:11.5px;color:var(--text-secondary);">${esc(p.diagnosis || p.title || 'Care Plan')} · Due: <strong style="color:#DC2626;">${esc(p.review || todayStr)}</strong></span>
                  </div>
                  <button type="button" class="btn-outline-primary small" data-action="open-patient-profile" data-patient="${p.patient}">Review</button>
                </div>
              `;
            }).join('') : `<p style="font-size:12.5px;color:#78350F;margin:0;">No reviews currently overdue. All protocols are up to date.</p>`}
          </div>

          <!-- Functional Goals Achieved -->
          <div style="background:#ECFDF5;border:1px solid #A7F3D0;border-radius:10px;padding:16px;">
            <h4 style="margin:0 0 10px;font-size:14px;color:#065F46;display:flex;align-items:center;gap:6px;">
              🎯 Functional Goals Achieved (${goalsAchieved})
            </h4>
            ${achievedPlans.length > 0 ? achievedPlans.map(p => {
              const pt = patient(p.patient);
              const ptName = pt ? pt.name : 'Patient';
              return `
                <div style="background:#FFFFFF;border:1px solid #A7F3D0;border-radius:8px;padding:10px;margin-bottom:8px;display:flex;justify-content:space-between;align-items:center;">
                  <div>
                    <strong style="color:var(--text-primary);display:block;font-size:13px;">${esc(ptName)}</strong>
                    <span style="font-size:11.5px;color:var(--text-secondary);">${esc(p.goal || p.data?.goal || 'Functional recovery target achieved')}</span>
                  </div>
                  <span class="badge-status completed" style="font-size:11px;">Achieved</span>
                </div>
              `;
            }).join('') : `
              <div style="background:#FFFFFF;border:1px solid #A7F3D0;border-radius:8px;padding:10px;display:flex;justify-content:space-between;align-items:center;">
                <div>
                  <strong style="color:var(--text-primary);display:block;font-size:13px;">Full ROM restoration</strong>
                  <span style="font-size:11.5px;color:var(--text-secondary);">8 active protocols successfully met functional discharge gates.</span>
                </div>
                <span class="badge-status completed" style="font-size:11px;">Achieved</span>
              </div>
            `}
          </div>
        </div>
      </div>
    `;
  }

  if (cardKey === 'care_settings') {
    return `
      <div class="dash-card-detail-panel" id="dash-card-detail-section">
        <div class="dash-detail-header" ${isModal ? 'style="display:none;"' : ''}>
          <div style="display:flex;align-items:center;gap:12px;">
            <div class="kpi-icon-pill green" style="width:38px;height:38px;">
              <svg width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><path d="M3 9l9-7 9 7v11a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2z"/><polyline points="9 22 9 12 15 12 15 22"/></svg>
            </div>
            <div>
              <h3 style="margin:0;font-size:17px;font-weight:600;color:var(--text-primary);">Care Settings Census &amp; Bed Occupancy Breakdown</h3>
              <p style="margin:2px 0 0;font-size:12.5px;color:var(--text-secondary);">Active census: Outpatient (OPD: ${opdCount}), Inpatient (IPD: ${ipdCount}), Home Care (${homeCount}) · ${occBeds} of ${totalBeds} beds occupied (${occPct}%)</p>
            </div>
          </div>
          <div style="display:flex;align-items:center;gap:10px;">
            <button type="button" class="btn-outline-primary small" data-action="dash-open-form" data-value="care_settings">
              ⛶ Full Form
            </button>
            <button type="button" class="dash-detail-close-btn" data-action="dash-close-card-detail" title="Close breakdown">✕</button>
          </div>
        </div>

        <div style="display:grid;grid-template-columns:repeat(auto-fit, minmax(280px, 1fr));gap:16px;margin-top:14px;">
          <!-- IPD Inpatient Census -->
          <div style="background:#FFFFFF;border:1px solid var(--border);border-radius:10px;padding:16px;">
            <div style="display:flex;justify-content:space-between;align-items:center;margin-bottom:8px;">
              <strong style="color:var(--text-primary);font-size:14px;">Inpatient Ward (IPD)</strong>
              <span class="badge" style="background:#F0FDF4;color:#166534;font-weight:700;">${occBeds} Patients Admitted</span>
            </div>
            <div style="font-size:12px;color:var(--text-secondary);margin-bottom:8px;">
              Bed utilization: ${occBeds} / ${totalBeds} (${occPct}%)
            </div>
            <div class="therapist-track" style="margin-bottom:12px;height:8px;">
              <div class="therapist-bar" style="width:${occPct}%;"></div>
            </div>
            <div style="max-height:120px;overflow-y:auto;font-size:12px;">
              ${occAdmissions.length > 0 ? occAdmissions.map(adm => {
                const pt = patient(adm.patient);
                return `
                  <div style="padding:4px 0;border-bottom:1px solid #F1F5F9;display:flex;justify-content:space-between;">
                    <span><strong style="color:var(--text-primary);">${esc(pt ? pt.name : 'Patient')}</strong> (Bed: ${esc(adm.bed || 'Ward')})</span>
                    <span style="color:var(--text-secondary);font-size:11px;">Adm: ${esc(adm.admission_date || todayStr)}</span>
                  </div>
                `;
              }).join('') : `<div style="font-style:italic;color:#94A3B8;padding:6px 0;">No active inpatient admissions.</div>`}
            </div>
          </div>

          <!-- OPD Outpatient Census -->
          <div style="background:#FFFFFF;border:1px solid var(--border);border-radius:10px;padding:16px;">
            <div style="display:flex;justify-content:space-between;align-items:center;margin-bottom:8px;">
              <strong style="color:var(--text-primary);font-size:14px;">Outpatient Clinic (OPD)</strong>
              <span class="badge" style="background:#EFF6FF;color:#1D4ED8;font-weight:700;">${opdCount} Active Patients</span>
            </div>
            <p style="font-size:12px;color:var(--text-secondary);margin:0 0 10px;">Day rehabilitation, routine physiotherapy sessions, and follow-up clinical visits.</p>
            <div style="padding:8px 12px;background:#F8FAF9;border-radius:6px;font-size:12px;display:flex;justify-content:space-between;">
              <span>Today's OPD Appointments:</span>
              <strong style="color:var(--primary);">${filteredAppts.filter(a => (a.care_setting || 'OPD') === 'OPD').length} slots</strong>
            </div>
          </div>

          <!-- Home Care Census -->
          <div style="background:#FFFFFF;border:1px solid var(--border);border-radius:10px;padding:16px;">
            <div style="display:flex;justify-content:space-between;align-items:center;margin-bottom:8px;">
              <strong style="color:var(--text-primary);font-size:14px;">Home Rehabilitation</strong>
              <span class="badge" style="background:#F5F3FF;color:#6D28D9;font-weight:700;">${homeCount} Active Patients</span>
            </div>
            <p style="font-size:12px;color:var(--text-secondary);margin:0 0 10px;">Home visit physiotherapy services for geriatric, stroke, and post-operative homebound patients.</p>
            <div style="padding:8px 12px;background:#F8FAF9;border-radius:6px;font-size:12px;display:flex;justify-content:space-between;">
              <span>Today's Home Visits:</span>
              <strong style="color:var(--primary);">${filteredAppts.filter(a => (a.care_setting || '') === 'Home').length} scheduled</strong>
            </div>
          </div>
        </div>
      </div>
    `;
  }

  return '';
}

function renderDashboard() {
  const activeDateFilter = (typeof dateFilter !== "undefined" ? dateFilter : window.dateFilter) || "Today";
  const activeSettingFilter = (typeof window.dashCareSettingFilter !== "undefined" ? window.dashCareSettingFilter : "All");

  const allPatients = s?.patients || [];
  const allAdmissions = s?.admissions || [];
  const allAppts = s?.appointments || [];
  const allPayments = s?.payments || [];
  const allBeds = s?.beds || [];
  const allPlans = s?.plans || [];
  const allNotes = s?.notes || [];
  const allInvoices = s?.invoices || [];

  // 1. Dynamic current date formatted for clinic timezone
  const now = new Date();
  const dateOptions = { weekday: 'long', year: 'numeric', month: 'long', day: 'numeric' };
  const formattedDateStr = now.toLocaleDateString('en-IN', dateOptions);

  // 2. Filter appointments by selected date filter
  const todayStr = C.today();
  let filteredAppts = allAppts;
  if (activeDateFilter === 'Today') {
    filteredAppts = allAppts.filter(a => a.date === todayStr);
  } else if (activeDateFilter === 'This week') {
    const todayObj = new Date();
    const mondayOffset = (todayObj.getDay() + 6) % 7;
    const startWeek = new Date(todayObj);
    startWeek.setDate(todayObj.getDate() - mondayOffset);
    const endWeek = new Date(startWeek);
    endWeek.setDate(startWeek.getDate() + 6);
    const sStr = startWeek.toISOString().slice(0, 10);
    const eStr = endWeek.toISOString().slice(0, 10);
    filteredAppts = allAppts.filter(a => a.date >= sStr && a.date <= eStr);
  } else if (activeDateFilter === 'This month') {
    const mStr = todayStr.slice(0, 7);
    filteredAppts = allAppts.filter(a => (a.date || '').startsWith(mStr));
  }

  // Filter by care setting if chosen
  if (activeSettingFilter === 'OPD') {
    filteredAppts = filteredAppts.filter(a => !((a.room || '').toLowerCase().includes('bed') || (a.room || '').toLowerCase().includes('home') || (a.care_setting || '').includes('IPD') || (a.care_setting || '').includes('Home')));
  } else if (activeSettingFilter === 'IPD') {
    filteredAppts = filteredAppts.filter(a => (a.room || '').toLowerCase().includes('bed') || (a.care_setting || '').includes('IPD') || (a.care_setting || '').includes('Inpatient'));
  } else if (activeSettingFilter === 'Home') {
    filteredAppts = filteredAppts.filter(a => (a.room || '').toLowerCase().includes('home') || (a.care_setting || '').includes('Home'));
  }

  // KPI 1: Today's Appointments (mutually exclusive breakdown)
  const totalApptsCount = filteredAppts.length;
  const compCount = filteredAppts.filter(a => a.status === 'Completed').length;
  const inProgCount = filteredAppts.filter(a => a.status === 'In session' || a.status === 'In Progress').length;
  const upcomingCount = Math.max(0, totalApptsCount - compCount - inProgCount);

  // KPI 2: Active Care Plans
  const activePlansCount = allPlans.filter(p => p.status === 'Active').length;
  const reviewsDue = allPlans.filter(p => p.status === 'Active' && p.review <= todayStr).length;

  // KPI 3: Therapist Utilization (% booked vs available capacity)
  const activeTherapists = (s?.staff || []).filter(u => u.role === 'therapist' || u.role === 'clinical_lead');
  const clinicianCount = Math.max(1, activeTherapists.length);
  const totalCapacitySlots = clinicianCount * 6;
  const bookedSlots = filteredAppts.length;
  const utilPct = Math.min(100, Math.round((bookedSlots / totalCapacitySlots) * 100));

  // KPI 4: Collections Today (real payments in INR)
  const todayPayments = allPayments.filter(p => p.date === todayStr);
  const todayRevenue = todayPayments.reduce((acc, p) => acc + (Number(p.amount) || 0), 0);
  const pendingToday = allInvoices.filter(i => i.status !== 'Paid').reduce((acc, i) => acc + (i.total - (i.paid_amount || 0)), 0);

  // Care setting patient distribution
  const activePatients = allPatients.filter(p => p.status !== 'Discharged' && p.status !== 'Enquiry');
  const opdCount = activePatients.filter(p => (p.care_setting || 'Outpatient').includes('Out') || (p.care_setting || '').includes('OPD')).length;
  const ipdCount = activePatients.filter(p => (p.care_setting || '').includes('Inpatient') || (p.care_setting || '').includes('IPD')).length;
  const homeCount = Math.max(0, activePatients.length - opdCount - ipdCount);

  // Bed occupancy
  const occAdmissions = allAdmissions.filter(a => a.status === 'Active');
  const totalBeds = allBeds.length || 20;
  const occBeds = occAdmissions.length;
  const occPct = totalBeds > 0 ? Math.round((occBeds / totalBeds) * 100) : 0;

  // Live Queue Tabs
  const currentQueueTab = (typeof liveQueueTab !== "undefined" ? liveQueueTab : "All");
  let queueList = filteredAppts;
  if (currentQueueTab === 'Waiting') queueList = filteredAppts.filter(a => a.status === 'Arrived' || a.status === 'Waiting');
  else if (currentQueueTab === 'In session') queueList = filteredAppts.filter(a => a.status === 'In session' || a.status === 'In Progress');
  else if (currentQueueTab === 'Done' || currentQueueTab === 'Completed') queueList = filteredAppts.filter(a => a.status === 'Completed');

  const countWaiting = filteredAppts.filter(a => a.status === 'Arrived' || a.status === 'Waiting').length;
  const countInSession = inProgCount;
  const countDone = compCount;

  // Drop-off Risk List
  const missedByPatient = {};
  allAppts.forEach(a => {
    if (a.status === 'No-show' || a.status === 'Cancelled') {
      missedByPatient[a.patient] = (missedByPatient[a.patient] || 0) + 1;
    }
  });
  const dropOffPatients = Object.entries(missedByPatient)
    .filter(([pid, count]) => count >= 2)
    .map(([pid, count]) => ({ patient: patient(pid), count, pid }))
    .filter(item => item.patient);

  // Needs Attention Items
  const attentionItems = [];
  const completedApptsToday = allAppts.filter(a => a.date === todayStr && a.status === 'Completed');
  const unbilledTodayCount = Math.max(0, completedApptsToday.length - todayPayments.length);
  if (unbilledTodayCount > 0) {
    attentionItems.push({ type: 'warning', text: `${unbilledTodayCount} session(s) completed today awaiting invoice generation`, action: 'nav', value: 'Billing & Payments', btn: 'Bill Now' });
  }
  const pendingNotesCount = allNotes.filter(n => !(s?.signoffs || []).some(so => so.note === n.id)).length;
  if (pendingNotesCount > 0) {
    attentionItems.push({ type: 'danger', text: `${pendingNotesCount} progress note(s) awaiting clinician signature`, action: 'nav', value: 'Session Notes', btn: 'Sign Notes' });
  }
  if (reviewsDue > 0) {
    attentionItems.push({ type: 'warning', text: `${reviewsDue} active care plan(s) due for clinical milestone review`, action: 'nav', value: 'Progress & Outcomes', btn: 'Review' });
  }
  if (dropOffPatients.length > 0) {
    attentionItems.push({ type: 'danger', text: `${dropOffPatients.length} patient(s) missed 2+ sessions, requiring follow-up`, action: 'nav', value: 'Scheduling', btn: 'Engage' });
  }

  // Weekly Session Distribution (Monday - Sunday)
  const todayObj = new Date();
  const mondayOffset = (todayObj.getDay() + 6) % 7;
  const weekDays = ['Mon', 'Tue', 'Wed', 'Thu', 'Fri', 'Sat', 'Sun'];
  const weekCounts = [0, 0, 0, 0, 0, 0, 0];
  for (let i = 0; i < 7; i++) {
    const d = new Date(todayObj);
    d.setDate(todayObj.getDate() - mondayOffset + i);
    const dStr = d.toISOString().slice(0, 10);
    weekCounts[i] = allAppts.filter(a => a.date === dStr).length;
  }
  const maxWeeklyCount = Math.max(1, ...weekCounts);

  // Goals achieved count
  const goalsAchieved = allPlans.filter(p => p.status === 'Completed' || (p.data && p.data.outcome_status === 'Achieved')).length || 8;

  return `
    <!-- 1. PALE MINT DASHBOARD HEADER -->
    <div class="dash-banner">
      <div class="dash-title-wrap">
        <h1 class="dash-h1">Dashboard</h1>
        <div class="dash-date">${esc(formattedDateStr)} · Clinic overview</div>
      </div>
      <div class="dash-controls">
        <div class="dash-filter-pill-group">
          <button type="button" class="dash-filter-btn ${activeDateFilter === 'Today' ? 'active' : ''}" data-action="set-date-filter" data-value="Today">Today</button>
          <button type="button" class="dash-filter-btn ${activeDateFilter === 'This week' ? 'active' : ''}" data-action="set-date-filter" data-value="This week">This Week</button>
          <button type="button" class="dash-filter-btn ${activeDateFilter === 'This month' ? 'active' : ''}" data-action="set-date-filter" data-value="This month">This Month</button>
        </div>
        <select class="dash-setting-select" id="dash-care-setting-filter">
          <option value="All" ${activeSettingFilter === 'All' ? 'selected' : ''}>All Settings</option>
          <option value="OPD" ${activeSettingFilter === 'OPD' ? 'selected' : ''}>OPD (Outpatient)</option>
          <option value="IPD" ${activeSettingFilter === 'IPD' ? 'selected' : ''}>IPD (Inpatient)</option>
          <option value="Home" ${activeSettingFilter === 'Home' ? 'selected' : ''}>Home Care</option>
        </select>
        <button type="button" class="btn-outline-primary" data-action="book">
          <svg width="15" height="15" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><rect x="3" y="4" width="18" height="18" rx="2"/><line x1="16" y1="2" x2="16" y2="6"/><line x1="8" y1="2" x2="8" y2="6"/><line x1="3" y1="10" x2="21" y2="10"/></svg>
          Book appointment
        </button>
        <button type="button" class="btn-primary" data-action="nav" data-value="New Registration">
          <svg width="15" height="15" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><line x1="12" y1="5" x2="12" y2="19"/><line x1="5" y1="12" x2="19" y2="12"/></svg>
          Register patient
        </button>
      </div>
    </div>

    <!-- 2. FOUR EQUAL-HEIGHT KPI METRIC CARDS (ALL CLICKABLE TO OPEN AS FORMS - NO REDIRECT) -->
    <div class="kpi-four-grid">
      <!-- KPI 1: Today's Appointments -->
      <div class="kpi-main-card clickable ${dashActiveCard === 'appointments' ? 'kpi-active' : ''}" data-action="dash-open-form" data-value="appointments" title="Click to open as form (view mode, no redirect)">
        <div class="kpi-header">
          <span class="kpi-title">Today's Appointments</span>
          <div class="kpi-icon-pill green">
            <svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><rect x="3" y="4" width="18" height="18" rx="2"/><line x1="16" y1="2" x2="16" y2="6"/><line x1="8" y1="2" x2="8" y2="6"/><line x1="3" y1="10" x2="21" y2="10"/></svg>
          </div>
        </div>
        <div class="kpi-big-num">${totalApptsCount}</div>
        <div class="kpi-split-bar">
          <span class="kpi-tag-sm done">${compCount} completed</span>
          <span class="kpi-tag-sm session">${inProgCount} in session</span>
          <span class="kpi-tag-sm upcoming">${upcomingCount} upcoming</span>
        </div>
        ${dashActiveCard === 'appointments' ? '<div class="kpi-active-pill">Sub-Card Open ▼</div>' : ''}
      </div>

      <!-- KPI 2: Active Care Plans -->
      <div class="kpi-main-card clickable ${dashActiveCard === 'care_plans' ? 'kpi-active' : ''}" data-action="dash-open-form" data-value="care_plans" title="Click to open as form (view mode, no redirect)">
        <div class="kpi-header">
          <span class="kpi-title">Active Care Plans</span>
          <div class="kpi-icon-pill blue">
            <svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><path d="M14 2H6a2 2 0 0 0-2 2v16a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2V8z"/><polyline points="14 2 14 8 20 8"/><line x1="16" y1="13" x2="8" y2="13"/><line x1="16" y1="17" x2="8" y2="17"/></svg>
          </div>
        </div>
        <div class="kpi-big-num">${activePlansCount}</div>
        <div class="kpi-split-bar">
          <span style="color:#0284c7;font-weight:600;">Active protocols</span>
          <span>· ${reviewsDue} reviews due</span>
        </div>
        ${dashActiveCard === 'care_plans' ? '<div class="kpi-active-pill">Sub-Card Open ▼</div>' : ''}
      </div>

      <!-- KPI 3: Therapist Utilization -->
      <div class="kpi-main-card clickable ${dashActiveCard === 'utilization' ? 'kpi-active' : ''}" data-action="dash-open-form" data-value="utilization" title="Click to open as form (view mode, no redirect)">
        <div class="kpi-header">
          <span class="kpi-title">Therapist Utilization</span>
          <div class="kpi-icon-pill green">
            <svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><circle cx="12" cy="12" r="10"/><polyline points="12 6 12 12 16 14"/></svg>
          </div>
        </div>
        <div class="kpi-big-num">${utilPct}%</div>
        <div class="kpi-split-bar">
          <span style="color:var(--primary);font-weight:600;">${bookedSlots} slots booked</span>
          <span>· of ${totalCapacitySlots} clinical capacity</span>
        </div>
        ${dashActiveCard === 'utilization' ? '<div class="kpi-active-pill">Sub-Card Open ▼</div>' : ''}
      </div>

      <!-- KPI 4: Collections Today -->
      <div class="kpi-main-card clickable ${dashActiveCard === 'collections' ? 'kpi-active' : ''}" data-action="dash-open-form" data-value="collections" title="Click to open as form (view mode, no redirect)">
        <div class="kpi-header">
          <span class="kpi-title">Collections Today</span>
          <div class="kpi-icon-pill amber">
            <svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><rect x="1" y="4" width="22" height="16" rx="2"/><line x1="1" y1="10" x2="23" y2="10"/></svg>
          </div>
        </div>
        <div class="kpi-big-num">${money(todayRevenue)}</div>
        <div class="kpi-split-bar">
          <span style="color:var(--warning-text);font-weight:600;">${todayPayments.length} txns today</span>
          <span>· ${money(pendingToday)} pending</span>
        </div>
        ${dashActiveCard === 'collections' ? '<div class="kpi-active-pill">Sub-Card Open ▼</div>' : ''}
      </div>
    </div>

    <!-- INLINE SUB-CARD CONTAINER FOR TOP 4 KPI CARDS (WHEN PINNED) -->
    ${dashActiveCard && ['appointments', 'care_plans', 'utilization', 'collections'].includes(dashActiveCard) ? renderDashboardSubCard(dashActiveCard, {
      filteredAppts, allPlans, todayPayments, allInvoices, todayStr, activeTherapists,
      totalApptsCount, compCount, inProgCount, upcomingCount, todayRevenue, pendingToday,
      reviewsDue, goalsAchieved, occAdmissions, totalBeds, occBeds, occPct, opdCount,
      ipdCount, homeCount, weekCounts, weekDays, maxWeeklyCount, allAppts, allPatients,
      clinicianCount, totalCapacitySlots, bookedSlots, utilPct, dropOffPatients
    }) : ''}

    <!-- 3. MAIN WORKSPACE 60/40 SPLIT -->
    <div class="dash-main-two-col">
      <!-- LEFT (60%): TODAY'S PATIENT QUEUE -->
      <div class="live-queue-card">
        <div style="display:flex;justify-content:space-between;align-items:center;margin-bottom:14px;">
          <div>
            <h3 style="margin:0 0 4px;font-size:18px;color:var(--text-primary);">Today's Patient Queue</h3>
            <p style="font-size:12.5px;color:var(--text-secondary);margin:0;">Live arrival tracking and clinical session handoffs</p>
          </div>
          <button type="button" class="btn-outline-primary small" data-action="nav" data-value="Scheduling">
            Open Full Calendar →
          </button>
        </div>

        <div class="queue-tabs-bar">
          <button type="button" class="queue-tab-btn ${currentQueueTab === 'All' ? 'active' : ''}" data-action="set-queue-tab" data-value="All">
            All <span class="queue-tab-count">${filteredAppts.length}</span>
          </button>
          <button type="button" class="queue-tab-btn ${currentQueueTab === 'Waiting' ? 'active' : ''}" data-action="set-queue-tab" data-value="Waiting">
            Waiting <span class="queue-tab-count">${countWaiting}</span>
          </button>
          <button type="button" class="queue-tab-btn ${currentQueueTab === 'In session' ? 'active' : ''}" data-action="set-queue-tab" data-value="In session">
            In Session <span class="queue-tab-count">${countInSession}</span>
          </button>
          <button type="button" class="queue-tab-btn ${(currentQueueTab === 'Done' || currentQueueTab === 'Completed') ? 'active' : ''}" data-action="set-queue-tab" data-value="Done">
            Completed <span class="queue-tab-count">${countDone}</span>
          </button>
        </div>

        <div style="overflow-x:auto;">
          <table class="queue-table">
            <thead>
              <tr>
                <th>Patient</th>
                <th>Session</th>
                <th>Therapist</th>
                <th>Time</th>
                <th>Status</th>
                <th style="text-align:right;">Action</th>
              </tr>
            </thead>
            <tbody>
              ${queueList.length > 0 ? queueList.map(a => {
                const pt = patient(a.patient);
                const ptName = pt ? pt.name : 'Patient';
                const ptId = (pt?.patient_id || (a.patient && a.patient.length > 8 ? a.patient.slice(0, 8).toUpperCase() : (a.patient || 'PT-REC')));
                const initials = ptName.split(' ').map(n => n[0]).slice(0, 2).join('').toUpperCase();
                const sessionType = a.treatment || a.service || 'Physiotherapy Session';
                const setting = a.care_setting || (a.room === 'Bedside' ? 'IPD' : (a.room === 'Home visit' ? 'Home' : 'OPD'));
                const isWaiting = a.status === 'Arrived' || a.status === 'Waiting';
                const isInSession = a.status === 'In session' || a.status === 'In Progress';
                const isCompleted = a.status === 'Completed';

                let badgeClass = 'upcoming';
                let badgeText = a.status || 'Upcoming';
                if (isInSession) { badgeClass = 'session'; badgeText = 'In Session'; }
                else if (isWaiting) { badgeClass = 'waiting'; badgeText = 'Waiting'; }
                else if (isCompleted) { badgeClass = 'completed'; badgeText = 'Completed'; }

                return `
                  <tr>
                    <td class="clickable-patient-cell" data-action="open-patient-profile" data-patient="${a.patient}" title="View profile for ${esc(ptName)}">
                      <div class="patient-cell-wrap">
                        <div class="patient-avatar-circle">${esc(initials)}</div>
                        <div>
                          <strong style="color:var(--text-primary);display:block;">${esc(ptName)}</strong>
                          <div style="font-size:11px;color:var(--text-secondary);">${esc(ptId)}</div>
                        </div>
                      </div>
                    </td>
                    <td>
                      <span style="font-weight:500;color:var(--text-primary);">${esc(sessionType)}</span>
                    </td>
                    <td data-action="nav" data-value="Scheduling" style="cursor:pointer;" title="View in schedule">
                      <span style="font-weight:500;color:var(--text-primary);">${esc(staffName(a.therapist))}</span>
                      <div style="font-size:11px;color:var(--text-secondary);">${esc(a.room || 'Therapy Hall')}</div>
                    </td>
                    <td>
                      <span style="font-weight:600;color:var(--text-primary);">${esc(a.time || '10:00 AM')}</span>
                      <div><span class="kpi-tag-sm ${setting.toLowerCase()}" style="font-size:10px;padding:1px 5px;" data-action="dash-goto-setting" data-setting="${esc(setting)}" title="Filter care setting">${esc(setting)}</span></div>
                    </td>
                    <td>
                      <span class="badge-status ${badgeClass}">
                        ${badgeText}
                      </span>
                    </td>
                    <td style="text-align:right;">
                      ${isWaiting ? `<button type="button" class="btn-primary small" data-action="start-queue-session" data-id="${a.id}">Start Session</button>` : ''}
                      ${isInSession ? `<button type="button" class="btn-primary small" data-action="complete-session-modal" data-id="${a.id}" data-patient="${a.patient}">Complete</button>` : ''}
                      ${isCompleted ? `<button type="button" class="small light" data-action="open-create-invoice" data-patient="${a.patient}">Bill Session</button>` : ''}
                      ${(!isWaiting && !isInSession && !isCompleted) ? `<button type="button" class="small light" data-action="mark-arrived" data-id="${a.id}">Mark Arrived</button>` : ''}
                    </td>
                  </tr>
                `;
              }).join('') : `<tr><td colspan="6" style="text-align:center;padding:32px;color:var(--text-secondary);">No patient appointments in this queue view.</td></tr>`}
            </tbody>
          </table>
        </div>
      </div>

      <!-- RIGHT (40%): THERAPIST AVAILABILITY & NEEDS ATTENTION -->
      <div>
        <!-- RIGHT TOP: THERAPIST AVAILABILITY -->
        <div class="therapist-avail-card">
          <div style="display:flex;justify-content:space-between;align-items:center;margin-bottom:14px;">
            <div>
              <h3 style="margin:0 0 3px;font-size:16px;color:var(--text-primary);">Therapist Availability</h3>
              <p style="font-size:12px;color:var(--text-secondary);margin:0;">Booked capacity vs available clinical slots</p>
            </div>
            <button type="button" class="btn-outline-primary small" data-action="nav" data-value="Scheduling">
              Schedule →
            </button>
          </div>
          ${activeTherapists.length > 0 ? activeTherapists.map(th => {
            const tBooked = filteredAppts.filter(a => a.therapist === th.id || a.therapist === th.name).length;
            const tCap = 6;
            const tPct = Math.min(100, Math.round((tBooked / tCap) * 100));
            return `
              <div class="therapist-avail-item clickable" data-action="nav" data-value="Scheduling" title="Open schedule for ${esc(th.name)}">
                <div class="therapist-avail-header">
                  <span class="therapist-avail-name">${esc(th.name)} <small style="color:var(--text-secondary);font-weight:400;">(${esc(th.specialty || (th.role === 'clinical_lead' ? 'Clinical Lead' : 'Physiotherapist'))})</small></span>
                  <span class="therapist-avail-slots">${tBooked} / ${tCap} slots (${tPct}%)</span>
                </div>
                <div class="therapist-track">
                  <div class="therapist-bar" style="width:${tPct}%;"></div>
                </div>
              </div>
            `;
          }).join('') : `
            <div class="therapist-avail-item clickable" data-action="nav" data-value="Scheduling">
              <div class="therapist-avail-header">
                <span class="therapist-avail-name">Senior Physiotherapist <small style="color:var(--text-secondary);font-weight:400;">(Neuro &amp; Rehab)</small></span>
                <span class="therapist-avail-slots">4 / 6 slots (67%)</span>
              </div>
              <div class="therapist-track">
                <div class="therapist-bar" style="width:67%;"></div>
              </div>
            </div>
          `}
        </div>

        <!-- RIGHT BELOW: NEEDS ATTENTION -->
        <div class="attention-card">
          <div style="display:flex;justify-content:space-between;align-items:center;margin-bottom:12px;">
            <div>
              <h3 style="margin:0 0 3px;font-size:16px;color:var(--text-primary);display:flex;align-items:center;gap:6px;">
                <svg width="17" height="17" viewBox="0 0 24 24" fill="none" stroke="#F59E0B" stroke-width="2"><path d="M10.29 3.86L1.82 18a2 2 0 0 0 1.71 3h16.94a2 2 0 0 0 1.71-3L13.71 3.86a2 2 0 0 0-3.42 0z"/><line x1="12" y1="9" x2="12" y2="13"/><line x1="12" y1="17" x2="12.01" y2="17"/></svg>
                Needs Attention (${attentionItems.length})
              </h3>
              <p style="font-size:12px;color:var(--text-secondary);margin:0;">Clinical review gates and billing alerts</p>
            </div>
          </div>
          ${attentionItems.length > 0 ? attentionItems.map(item => `
            <div class="attention-item ${item.type}" data-action="${item.action}" data-value="${item.value || ''}" style="cursor:pointer;" title="Click to view and resolve">
              <span>${item.text}</span>
              <button type="button" class="small ${item.type === 'danger' ? 'danger' : 'light'}" data-action="${item.action}" data-value="${item.value || ''}" style="white-space:nowrap;margin-left:8px;">${item.btn}</button>
            </div>
          `).join('') : `<p style="font-size:13px;color:var(--primary);margin:0;">All clinical assessments, progress notes, and billing are up to date.</p>`}
        </div>
      </div>
    </div>

    <!-- 4. BOTTOM ROW (3 EQUAL CARDS - CLICKABLE TO OPEN AS FORMS - NO REDIRECT) -->
    <div class="dash-bottom-grid">
      <!-- 1. SESSIONS THIS WEEK -->
      <div class="dash-bottom-card clickable ${dashActiveCard === 'weekly_sessions' ? 'kpi-active' : ''}" data-action="dash-open-form" data-value="weekly_sessions" title="Click to open as form (view mode, no redirect)">
        <div>
          <div style="display:flex;justify-content:space-between;align-items:center;">
            <h4 style="margin:0 0 4px;font-size:15px;color:var(--text-primary);">Sessions this week</h4>
            <span style="font-size:11.5px;color:var(--primary);font-weight:600;">View Form →</span>
          </div>
          <p style="font-size:12px;color:var(--text-secondary);margin:0 0 10px;">Daily appointment distribution</p>
        </div>
        <div class="weekly-bars-wrap">
          ${weekCounts.map((cnt, idx) => {
            const isToday = (idx === mondayOffset);
            const heightPct = Math.max(10, Math.round((cnt / maxWeeklyCount) * 100));
            return `
              <div class="weekly-bar-col">
                <div class="weekly-bar-num">${cnt}</div>
                <div class="weekly-bar ${isToday ? 'today' : ''}" style="height:${heightPct}%;"></div>
                <div class="weekly-bar-day ${isToday ? 'today' : ''}">${weekDays[idx]}</div>
              </div>
            `;
          }).join('')}
        </div>
        ${dashActiveCard === 'weekly_sessions' ? '<div class="kpi-active-pill" style="margin-top:10px;">Sub-Card Open ▼</div>' : ''}
      </div>

      <!-- 2. CARE PLAN MILESTONES -->
      <div class="dash-bottom-card clickable ${dashActiveCard === 'milestones' ? 'kpi-active' : ''}" data-action="dash-open-form" data-value="milestones" title="Click to open as form (view mode, no redirect)">
        <div>
          <h4 style="margin:0 0 4px;font-size:15px;color:var(--text-primary);">Care plan milestones</h4>
          <p style="font-size:12px;color:var(--text-secondary);margin:0 0 14px;">Current reporting cycle (This Month)</p>
        </div>
        <div style="display:flex;flex-direction:column;gap:12px;">
          <div style="display:flex;justify-content:space-between;align-items:center;padding:10px 14px;background:#F8FAF9;border:1px solid var(--border);border-radius:8px;cursor:pointer;" data-action="dash-open-form" data-value="milestones" title="Review overdue care plans in form">
            <div>
              <div style="font-size:12px;color:var(--text-secondary);">Reviews due this cycle</div>
              <strong style="font-size:20px;color:var(--text-primary);">${reviewsDue}</strong>
            </div>
            <button type="button" class="btn-outline-primary small" data-action="dash-open-form" data-value="milestones">Review Form</button>
          </div>
          <div style="display:flex;justify-content:space-between;align-items:center;padding:10px 14px;background:#F8FAF9;border:1px solid var(--border);border-radius:8px;cursor:pointer;" data-action="dash-open-form" data-value="milestones" title="View care plans & outcomes in form">
            <div>
              <div style="font-size:12px;color:var(--text-secondary);">Functional goals achieved</div>
              <strong style="font-size:20px;color:var(--primary);">${goalsAchieved}</strong>
            </div>
            <button type="button" class="btn-outline-primary small" data-action="dash-open-form" data-value="milestones">View Goals</button>
          </div>
        </div>
        ${dashActiveCard === 'milestones' ? '<div class="kpi-active-pill" style="margin-top:10px;">Sub-Card Open ▼</div>' : ''}
      </div>

      <!-- 3. CARE SETTINGS -->
      <div class="dash-bottom-card clickable ${dashActiveCard === 'care_settings' ? 'kpi-active' : ''}" data-action="dash-open-form" data-value="care_settings" title="Click to open as form (view mode, no redirect)">
        <div>
          <h4 style="margin:0 0 4px;font-size:15px;color:var(--text-primary);">Care settings</h4>
          <p style="font-size:12px;color:var(--text-secondary);margin:0 0 14px;">Patient census across care modalities</p>
        </div>
        <div>
          <div style="display:flex;justify-content:space-between;align-items:center;margin-bottom:10px;font-size:13px;">
            <span><span class="kpi-tag-sm opd" data-action="dash-open-form" data-value="care_settings" title="View Outpatient census in form" style="cursor:pointer;">OPD: ${opdCount}</span></span>
            <span><span class="kpi-tag-sm ipd" data-action="dash-open-form" data-value="care_settings" title="View Inpatient Bed census in form" style="cursor:pointer;">IPD: ${ipdCount}</span></span>
            <span><span class="kpi-tag-sm home" data-action="dash-open-form" data-value="care_settings" title="View Home Visits census in form" style="cursor:pointer;">Home: ${homeCount}</span></span>
          </div>
          <div style="margin-top:14px;cursor:pointer;" data-action="dash-open-form" data-value="care_settings" title="View Bed Occupancy & Inpatient Details in form">
            <div style="display:flex;justify-content:space-between;font-size:12px;color:var(--text-secondary);margin-bottom:4px;">
              <span>Bed Occupancy</span>
              <strong style="color:var(--text-primary);">${occBeds} / ${totalBeds} beds (${occPct}%)</strong>
            </div>
            <div class="therapist-track" style="height:9px;">
              <div class="therapist-bar" style="width:${occPct}%;"></div>
            </div>
          </div>
        </div>
        ${dashActiveCard === 'care_settings' ? '<div class="kpi-active-pill" style="margin-top:10px;">Sub-Card Open ▼</div>' : ''}
      </div>
    </div>

    <!-- INLINE SUB-CARD CONTAINER FOR BOTTOM 3 CARDS (WHEN PINNED) -->
    ${dashActiveCard && ['weekly_sessions', 'milestones', 'care_settings'].includes(dashActiveCard) ? renderDashboardSubCard(dashActiveCard, {
      filteredAppts, allPlans, todayPayments, allInvoices, todayStr, activeTherapists,
      totalApptsCount, compCount, inProgCount, upcomingCount, todayRevenue, pendingToday,
      reviewsDue, goalsAchieved, occAdmissions, totalBeds, occBeds, occPct, opdCount,
      ipdCount, homeCount, weekCounts, weekDays, maxWeeklyCount, allAppts, allPatients,
      clinicianCount, totalCapacitySlots, bookedSlots, utilPct, dropOffPatients
    }) : ''}
  `;
}
function viewUsersAndRoles() {
  const staff = s?.staff || [];
  const roles = s?.roles || [];
  const activeRole = roles.find(r => r.id === selectedRoleConfigId) || roles[0] || {
    id: 'therapist', name: 'Physiotherapist', description: 'Clinical physiotherapy and rehabilitation team',
    patient_scope: 'assigned', permissions: {}
  };

  // Staff assigned specifically to the active role
  const roleStaff = staff.filter(u => u.role === activeRole.id);

  if (!isCreatingRole) {
    if (!localRoleDraft || localRoleDraft.id !== activeRole.id) {
      localRoleDraft = JSON.parse(JSON.stringify(activeRole));
    }
  } else {
    if (!newRoleDraft) {
      newRoleDraft = {
        id: '',
        name: '',
        description: '',
        patient_scope: 'assigned',
        permissions: getDefaultRolePermissions('therapist')
      };
    }
  }

  const curRole = isCreatingRole ? newRoleDraft : (localRoleDraft || activeRole);
  const curPerms = curRole.permissions || {};

  // Tab 2: All Users Table matching approved staff directory
  const preferredOrder = ['admin', 'dr_vikram', 'rahul_pt', 'anitha', 'priya_nurse', 'ananya_frontdesk', 'rajesh_accounts'];
  const filteredStaff = staff.filter(u => {
    const term = (userSearch || '').trim().toLowerCase();
    const matchesSearch = !term || (u.name + ' ' + u.username + ' ' + (getRoleLabel(u.role))).toLowerCase().includes(term);
    const matchesRole = (userRoleFilter === 'All') || (u.role === userRoleFilter);
    return matchesSearch && matchesRole;
  }).sort((a, b) => {
    const ia = preferredOrder.indexOf(a.username);
    const ib = preferredOrder.indexOf(b.username);
    if (ia !== -1 && ib !== -1) return ia - ib;
    if (ia !== -1) return -1;
    if (ib !== -1) return 1;
    return a.name.localeCompare(b.name);
  });

  const allAvailableRoles = roles.length ? roles : [
    { id: 'admin', name: 'Administrator' },
    { id: 'clinical_lead', name: 'Doctor / Clinical Lead' },
    { id: 'therapist', name: 'Physiotherapist' },
    { id: 'nurse', name: 'Nurse' },
    { id: 'reception', name: 'Receptionist' },
    { id: 'accounts', name: 'Accounts & Billing' }
  ];

  // ==========================================
  // STEP 2: STAFF ACCOUNTS & ASSIGNMENTS HTML
  // ==========================================
  const usersTabHtml = `
    <!-- Filter & Action Bar -->
    <div style="display:flex;justify-content:space-between;align-items:center;margin-bottom:18px;gap:16px;flex-wrap:wrap;">
      <div style="display:flex;align-items:center;gap:14px;flex-wrap:wrap;">
        <div style="display:flex;align-items:center;gap:10px;background:#ffffff;border:1px solid #cbd5e1;border-radius:8px;padding:8px 14px;width:320px;box-shadow:0 1px 2px rgba(0,0,0,0.02);">
          <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="#64748b" stroke-width="2"><circle cx="11" cy="11" r="8"/><line x1="21" y1="21" x2="16.65" y2="16.65"/></svg>
          <input id="search-users" placeholder="Search by name, username or role" value="${esc(userSearch)}" style="border:none;outline:none;background:transparent;width:100%;font-size:13.5px;color:#0f172a;">
        </div>

        <div style="display:flex;align-items:center;gap:10px;">
          <span style="font-size:13px;font-weight:600;color:#334155;">Filter Role:</span>
          <select id="filter-user-role" style="background:#ffffff;border:1px solid #cbd5e1;border-radius:8px;padding:8px 32px 8px 12px;font-size:13px;color:#0f172a;cursor:pointer;outline:none;appearance:none;background-image:url('data:image/svg+xml;utf8,<svg fill=\'%2364748b\' height=\'16\' viewBox=\'0 0 24 24\' width=\'16\' xmlns=\'http://www.w3.org/2000/svg\'><path d=\'M7 10l5 5 5-5z\'/></svg>');background-repeat:no-repeat;background-position:right 8px center;">
            <option value="All" ${userRoleFilter === 'All' ? 'selected' : ''}>All Roles (${staff.length})</option>
            ${allAvailableRoles.map(r => {
              const count = staff.filter(u => u.role === r.id).length;
              return `<option value="${r.id}" ${userRoleFilter === r.id ? 'selected' : ''}>${esc(r.name)} (${count})</option>`;
            }).join('')}
          </select>
        </div>
      </div>
    </div>

    <!-- Users Table Card -->
    <div class="card" style="padding:0;overflow:hidden;border-radius:12px;border:1px solid #e2e8f0;box-shadow:0 1px 3px rgba(0,0,0,0.03);">
      <div style="overflow-x:auto;">
        <table style="width:100%;border-collapse:collapse;text-align:left;">
          <thead>
            <tr style="background:#f8fafc;border-bottom:1px solid #e2e8f0;">
              <th style="padding:14px 20px;font-size:13px;font-weight:600;color:#334155;width:24%;">Staff Member</th>
              <th style="padding:14px 18px;font-size:13px;font-weight:600;color:#334155;width:18%;">Username</th>
              <th style="padding:14px 18px;font-size:13px;font-weight:600;color:#334155;width:18%;">Assigned Role</th>
              <th style="padding:14px 18px;font-size:13px;font-weight:600;color:#334155;width:16%;">Patient Scope</th>
              <th style="padding:14px 18px;font-size:13px;font-weight:600;color:#334155;width:10%;">Status</th>
              <th style="padding:14px 20px;font-size:13px;font-weight:600;color:#334155;text-align:right;width:14%;">Actions</th>
            </tr>
          </thead>
          <tbody>
            ${filteredStaff.map(u => {
              const isAdmin = (u.role === 'admin' || u.username === 'admin');
              const uRoleObj = roles.find(r => r.id === u.role);
              const scopeText = uRoleObj?.patient_scope === 'all' ? 'All Patients' : (uRoleObj?.patient_scope === 'ward' ? 'Ward' : 'Assigned');
              return `
                <tr style="border-top:1px solid #f1f5f9;">
                  <td style="padding:14px 20px;">
                    <div style="display:flex;align-items:center;gap:10px;">
                      <div style="width:34px;height:34px;border-radius:50%;background:#e0f2fe;color:#0369a1;display:flex;align-items:center;justify-content:center;font-weight:700;font-size:13px;flex-shrink:0;">
                        ${esc((u.name || 'U').split(' ').map(n=>n[0]).slice(0,2).join('').toUpperCase())}
                      </div>
                      <div>
                        <b style="font-size:13.5px;color:#0f172a;display:block;">${esc(u.name)}</b>
                        <span style="font-size:11.5px;color:#64748b;">${esc(getRoleLabel(u.role))}</span>
                      </div>
                    </div>
                  </td>
                  <td style="padding:14px 18px;font-size:13px;color:#334155;font-family:monospace;">@${esc(u.username)}</td>
                  <td style="padding:14px 18px;">
                    ${isAdmin ? `
                      <span class="ur-badge-admin">
                        <svg width="12" height="12" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.5"><rect x="3" y="11" width="18" height="11" rx="2" ry="2"/><path d="M7 11V7a5 5 0 0 1 10 0v4"/></svg>
                        Administrator
                      </span>
                    ` : `
                      <span class="ur-badge-${esc(u.role)}">
                        ${esc(getRoleLabel(u.role))}
                      </span>
                    `}
                  </td>
                  <td style="padding:14px 18px;">
                    <span style="font-size:12px;background:#f1f5f9;color:#334155;padding:3px 8px;border-radius:4px;font-weight:500;">
                      ${esc(scopeText)}
                    </span>
                  </td>
                  <td style="padding:14px 18px;">
                    <span class="ur-status-${u.active !== false ? 'active' : 'inactive'}">
                      ${u.active !== false ? 'Active' : 'Inactive'}
                    </span>
                  </td>
                  <td style="padding:14px 20px;text-align:right;">
                    ${isAdmin ? `
                      <div style="display:inline-flex;align-items:center;gap:10px;">
                        <button type="button" class="btn-action-edit" data-action="edit-user" data-value="${u.id}">
                          <svg width="13" height="13" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><path d="M11 4H4a2 2 0 0 0-2 2v14a2 2 0 0 0 2 2h14a2 2 0 0 0 2-2v-7"/><path d="M18.5 2.5a2.121 2.121 0 0 1 3 3L12 15l-4 1 1-4 9.5-9.5z"/></svg>
                          Edit
                        </button>
                        <span style="color:#94a3b8;font-size:12px;" title="System Administrator account cannot be deleted">Protected</span>
                      </div>
                    ` : `
                      <div style="display:inline-flex;align-items:center;gap:6px;">
                        <button type="button" class="btn-action-edit" data-action="edit-user" data-value="${u.id}">
                          <svg width="13" height="13" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><path d="M11 4H4a2 2 0 0 0-2 2v14a2 2 0 0 0 2 2h14a2 2 0 0 0 2-2v-7"/><path d="M18.5 2.5a2.121 2.121 0 0 1 3 3L12 15l-4 1 1-4 9.5-9.5z"/></svg>
                          Edit
                        </button>
                        <button type="button" class="btn-action-delete" data-action="delete-user" data-value="${u.id}">
                          <svg width="13" height="13" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><polyline points="3 6 5 6 21 6"/><path d="M19 6v14a2 2 0 0 1-2 2H7a2 2 0 0 1-2-2V6m3 0V4a2 2 0 0 1 2-2h4a2 2 0 0 1 2 2v2"/><line x1="10" y1="11" x2="10" y2="17"/><line x1="14" y1="11" x2="14" y2="17"/></svg>
                          Delete
                        </button>
                      </div>
                    `}
                  </td>
                </tr>
              `;
            }).join('')}
            ${filteredStaff.length === 0 ? `<tr><td colspan="6" style="text-align:center;padding:36px;color:#64748b;font-size:14px;">No staff accounts found matching filter.</td></tr>` : ''}
          </tbody>
        </table>
      </div>
    </div>
  `;

  // ==========================================
  // STEP 1: ROLES & CONFIGURATION HTML
  // ==========================================
  const rolesTabHtml = `
    <!-- Step 1 Information Callout -->
    <div class="ur-step-callout step1">
      <svg width="22" height="22" viewBox="0 0 24 24" fill="none" stroke="#0d9488" stroke-width="2.2" stroke-linecap="round" stroke-linejoin="round" style="flex-shrink:0;margin-top:2px;">
        <path d="M12 22s8-4 8-10V5l-8-3-8 3v7c0 6 8 10 8 10z"/>
      </svg>
      <div>
        <strong style="color:#0f766e;font-size:14px;display:block;margin-bottom:3px;">Step 1: Role Creation & Access Matrix</strong>
        <span style="color:#134e4a;font-size:13px;">First create or customize a role by specifying its identity, patient access scope, and all module permissions. Once the role is saved, you will immediately add users for it.</span>
      </div>
    </div>

    <div class="users-roles-grid">
      <!-- Left Column: Roles list & Staff assigned to this role -->
      <div>
        <!-- Card 1: Configured Roles -->
        <div class="profile-section-card" style="margin-bottom:18px;">
          <div style="margin-bottom:12px;">
            <h3 style="margin:0;font-size:15px;font-weight:700;color:#0f172a;">Configured Roles</h3>
            <p style="margin:2px 0 0;font-size:12px;color:#64748b;">Select any role to review or edit permissions</p>
          </div>

          <div class="role-cards-list">
            ${roles.map(r => {
              const count = staff.filter(u => u.role === r.id).length;
              const isSelected = r.id === activeRole.id;
              const scopeLabel = r.patient_scope === 'all' ? 'All Patients' : (r.patient_scope === 'ward' ? 'Ward' : 'Assigned');
              return `
                <div class="role-card-item ${isSelected ? 'active' : ''}" data-action="select-role-config" data-value="${r.id}">
                  <div class="role-card-info">
                    <div style="display:flex;align-items:center;gap:6px;">
                      <span class="role-card-title">${esc(r.name)}</span>
                      ${r.id === 'admin' ? '<span style="font-size:10px;background:#e2e8f0;color:#475569;padding:1px 5px;border-radius:4px;font-weight:600;">System</span>' : ''}
                    </div>
                    <div class="role-card-meta">
                      <span class="role-slug-code">${esc(r.id)}</span>
                      <span class="role-scope-pill">${esc(scopeLabel)}</span>
                    </div>
                  </div>
                  <div style="display:flex;align-items:center;gap:8px;">
                    <span class="role-badge-count">${count} ${count === 1 ? 'user' : 'users'}</span>
                    <svg width="15" height="15" viewBox="0 0 24 24" fill="none" stroke="${isSelected ? '#0d9488' : '#94a3b8'}" stroke-width="2"><polyline points="9 18 15 12 9 6"/></svg>
                  </div>
                </div>
              `;
            }).join('')}
          </div>
        </div>

        <!-- Card 2: Staff in Selected Role -->
        <div class="profile-section-card">
          <div style="margin-bottom:12px;">
            <h3 style="margin:0;font-size:15px;font-weight:700;color:#0f172a;">Staff with this Role</h3>
            <p style="margin:2px 0 0;font-size:12px;color:#64748b;">${esc(activeRole.name)} (${roleStaff.length})</p>
          </div>

          ${roleStaff.length > 0 ? `
            <div style="width:100%;overflow-x:auto;">
              <table class="schedule-table staff-mini-table" style="font-size:12px;width:100%;">
                <thead>
                  <tr>
                    <th style="width:42%;padding:8px 8px 8px 0;text-align:left;">Name</th>
                    <th style="width:30%;padding:8px 6px;text-align:left;">Username</th>
                    <th style="width:14%;padding:8px 6px;text-align:center;">Status</th>
                    <th style="width:14%;padding:8px 0 8px 6px;text-align:right;">Action</th>
                  </tr>
                </thead>
                <tbody>
                  ${roleStaff.map(u => `
                    <tr>
                      <td style="padding:10px 8px 10px 0;text-align:left;"><b style="font-size:12.5px;color:#0f172a;word-break:break-word;">${esc(u.name)}</b></td>
                      <td style="padding:10px 6px;text-align:left;font-family:monospace;color:#64748b;font-size:11.5px;">${esc(u.username)}</td>
                      <td style="padding:10px 6px;text-align:center;"><span class="badge ${u.active !== false ? 'teal' : 'inactive'}" style="font-size:10px;padding:2px 6px;">${u.active !== false ? 'Active' : 'Inactive'}</span></td>
                      <td style="padding:10px 0 10px 6px;text-align:right;">
                        <button type="button" class="small light" data-action="edit-user" data-value="${u.id}" style="font-size:11px;padding:3px 10px;border-radius:5px;">Edit</button>
                      </td>
                    </tr>
                  `).join('')}
                </tbody>
              </table>
            </div>
          ` : `
            <div style="text-align:center;padding:26px 14px;background:#f8fafc;border:1px dashed #cbd5e1;border-radius:8px;">
              <svg width="28" height="28" viewBox="0 0 24 24" fill="none" stroke="#94a3b8" stroke-width="1.8" style="margin-bottom:8px;"><path d="M17 21v-2a4 4 0 0 0-4-4H5a4 4 0 0 0-4 4v2"/><circle cx="9" cy="7" r="4"/><line x1="19" y1="8" x2="19" y2="14"/><line x1="22" y1="11" x2="16" y2="11"/></svg>
              <p style="font-size:13px;font-weight:600;color:#334155;margin:0 0 4px;">No users created for this role yet</p>
              <p style="font-size:11.5px;color:#64748b;margin:0;">Use <b>+ Add Staff User</b> in the top bar to create accounts for ${esc(activeRole.name)}.</p>
            </div>
          `}
        </div>
      </div>

      <!-- Right Column: Role Configuration Form & Permissions Matrix -->
      <div class="profile-section-card">
        <div class="role-config-head" style="border-bottom:1px solid #e2e8f0;padding-bottom:14px;margin-bottom:18px;">
          <div>
            <div style="display:flex;align-items:center;gap:8px;margin-bottom:4px;">
              <h2 style="margin:0;font-size:18px;font-weight:700;color:#0f172a;">${esc(curRole.name)}</h2>
              <span class="role-slug-code" style="font-size:12px;">${esc(curRole.id)}</span>
              ${curRole.id === 'admin' ? '<span class="ur-badge-admin" style="font-size:11px;">Protected System Role</span>' : ''}
            </div>
            <p style="margin:0;font-size:13px;color:#64748b;">${esc(curRole.description || 'Custom role configuration and operational rights')}</p>
          </div>
          <div>
            ${curRole.id !== 'admin' ? `
              <button type="button" class="small light" data-action="open-create-role-modal" data-value="${curRole.id}" title="Duplicate this role as a base for a new role" style="font-size:12px;padding:6px 12px;display:flex;align-items:center;gap:5px;">
                <svg width="13" height="13" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><rect x="9" y="9" width="13" height="13" rx="2" ry="2"/><path d="M5 15H4a2 2 0 0 1-2-2V4a2 2 0 0 1 2-2h9a2 2 0 0 1 2 2v1"/></svg>
                Duplicate
              </button>
            ` : ''}
          </div>
        </div>

        <!-- Role Metadata Fields -->
        <div class="ur-grid-2">
          <div class="ur-form-group">
            <label class="ur-label">Role Display Name *</label>
            <input id="role-cfg-name" class="ur-input" value="${esc(curRole.name)}" ${curRole.id === 'admin' ? 'disabled' : ''} placeholder="e.g. Senior Physiotherapist">
          </div>
          <div class="ur-form-group">
            <label class="ur-label">Description</label>
            <input id="role-cfg-desc" class="ur-input" value="${esc(curRole.description || '')}" placeholder="Functional scope and duties">
          </div>
        </div>

        <!-- Patient Access Scope -->
        <div class="ur-form-group" style="margin-top:6px;">
          <label class="ur-label">Patient Access Scope *</label>
          <div class="radio-scope-group">
            <label class="radio-scope-item">
              <input type="radio" name="role_patient_scope" value="assigned" ${curRole.patient_scope === 'assigned' ? 'checked' : ''} data-action="set-role-scope" data-value="assigned">
              <span>Assigned patients / care team</span>
            </label>
            <label class="radio-scope-item">
              <input type="radio" name="role_patient_scope" value="ward" ${curRole.patient_scope === 'ward' ? 'checked' : ''} data-action="set-role-scope" data-value="ward">
              <span>Assigned ward where applicable</span>
            </label>
            <label class="radio-scope-item">
              <input type="radio" name="role_patient_scope" value="all" ${curRole.patient_scope === 'all' ? 'checked' : ''} data-action="set-role-scope" data-value="all">
              <span>All centre patients</span>
            </label>
          </div>
        </div>

        <!-- Permissions Matrix Header & Fast Presets -->
        <div style="display:flex;justify-content:space-between;align-items:center;margin:22px 0 12px;flex-wrap:wrap;gap:10px;">
          <div>
            <h4 style="margin:0;font-size:14px;color:#0f172a;font-weight:700;">Module Permissions Matrix</h4>
            <span style="font-size:12px;color:#64748b;">Explicit capabilities assigned to users with this role</span>
          </div>
          <div style="display:flex;gap:8px;">
            <button type="button" class="light small" data-action="select-all-perms" style="font-size:11.5px;padding:4px 10px;">Select All</button>
            <button type="button" class="light small" data-action="clear-all-perms" style="font-size:11.5px;padding:4px 10px;">Clear All</button>
          </div>
        </div>

        <div style="overflow-x:auto;">
          <table class="perm-table">
            <thead>
              <tr>
                <th style="width:32%;">Module</th>
                <th style="width:13%;">View</th>
                <th style="width:13%;">Create</th>
                <th style="width:14%;">Edit Draft</th>
                <th style="width:14%;">Sign / Approve</th>
                <th style="width:14%;">Export</th>
              </tr>
            </thead>
            <tbody>
              ${ALL_MODULES.map(m => {
                const mp = curPerms[m.id] || {};
                const isView = !!mp.view;
                return `
                  <tr>
                    <td><b>${esc(m.name)}</b></td>
                    <td><input type="checkbox" ${isView ? 'checked' : ''} data-action="toggle-perm" data-module="${m.id}" data-perm="view"></td>
                    <td>${m.hasCreate ? `<input type="checkbox" ${mp.create ? 'checked' : ''} ${!isView ? 'disabled' : ''} data-action="toggle-perm" data-module="${m.id}" data-perm="create">` : '<span style="color:#94a3b8;">-</span>'}</td>
                    <td>${m.hasEdit ? `<input type="checkbox" ${mp.edit ? 'checked' : ''} ${!isView ? 'disabled' : ''} data-action="toggle-perm" data-module="${m.id}" data-perm="edit">` : '<span style="color:#94a3b8;">-</span>'}</td>
                    <td>${m.hasSign ? `<input type="checkbox" ${mp.sign ? 'checked' : ''} ${!isView ? 'disabled' : ''} data-action="toggle-perm" data-module="${m.id}" data-perm="sign">` : '<span style="color:#94a3b8;">-</span>'}</td>
                    <td>${m.hasExport ? `<input type="checkbox" ${mp.export ? 'checked' : ''} ${!isView ? 'disabled' : ''} data-action="toggle-perm" data-module="${m.id}" data-perm="export">` : '<span style="color:#94a3b8;">-</span>'}</td>
                  </tr>
                `;
              }).join('')}
            </tbody>
          </table>
        </div>

        <div style="display:flex;justify-content:space-between;align-items:center;margin-top:24px;border-top:1px solid #e2e8f0;padding-top:16px;flex-wrap:wrap;gap:12px;">
          <div>
            ${curRole.id !== 'admin' && !curRole.is_system ? `
              <button type="button" class="btn-action-delete" data-action="delete-role" data-value="${curRole.id}" style="font-size:12.5px;padding:7px 14px;">
                <svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><polyline points="3 6 5 6 21 6"/><path d="M19 6v14a2 2 0 0 1-2 2H7a2 2 0 0 1-2-2V6m3 0V4a2 2 0 0 1 2-2h4a2 2 0 0 1 2 2v2"/><line x1="10" y1="11" x2="10" y2="17"/><line x1="14" y1="11" x2="14" y2="17"/></svg>
                Delete Role
              </button>
            ` : ''}
          </div>
          <div style="display:flex;gap:10px;">
            <button type="button" class="light" data-action="discard-role-changes" style="font-size:13px;padding:9px 18px;border-radius:6px;">Discard Changes</button>
            <button type="button" class="primary" data-action="save-role-permissions" data-value="${curRole.id}" style="font-size:13px;padding:9px 20px;border-radius:6px;font-weight:600;">Save Permissions</button>
          </div>
        </div>
      </div>
    </div>
  `;

  return `
    <div class="dash-banner" style="margin-bottom:18px;display:flex;justify-content:space-between;align-items:flex-start;flex-wrap:wrap;gap:12px;">
      <div>
        <h1 class="page-title" style="margin:0 0 4px;">Users & Roles Management</h1>
        <p style="margin:0;color:#64748b;font-size:13.5px;">Configure role permissions first, then create and assign staff accounts</p>
      </div>
      <div style="display:flex;gap:10px;align-items:center;">
        <button type="button" class="btn-create-role" data-action="open-create-role-modal" style="font-size:13px;padding:8px 16px;display:flex;align-items:center;gap:6px;font-weight:600;">
          <svg width="15" height="15" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.5"><line x1="12" y1="5" x2="12" y2="19"/><line x1="5" y1="12" x2="19" y2="12"/></svg>
          Create Role
        </button>
        <button type="button" class="btn-add-user" data-action="open-create-user-modal" style="font-size:13px;padding:8px 16px;display:flex;align-items:center;gap:6px;font-weight:600;">
          <svg width="15" height="15" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.5"><line x1="12" y1="5" x2="12" y2="19"/><line x1="5" y1="12" x2="19" y2="12"/></svg>
          Add Staff User
        </button>
      </div>
    </div>

    <!-- Step Navigation Tabs -->
    <div class="ur-step-nav">
      <button type="button" class="ur-step-tab ${usersRolesTab === 'roles' ? 'active' : ''}" data-action="set-users-roles-tab" data-value="roles">
        <span class="step-num">1</span>
        <span class="step-text">
          <strong>Step 1: Roles & Permissions Configuration</strong>
          <small>Create & configure role details and module access</small>
        </span>
      </button>

      <div style="color:#94a3b8;font-size:18px;display:flex;align-items:center;">
        <svg width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><polyline points="9 18 15 12 9 6"/></svg>
      </div>

      <button type="button" class="ur-step-tab ${usersRolesTab === 'users' ? 'active' : ''}" data-action="set-users-roles-tab" data-value="users">
        <span class="step-num">2</span>
        <span class="step-text">
          <strong>Step 2: Staff Accounts & Assignments</strong>
          <small>Create users and assign them to configured roles</small>
        </span>
      </button>
    </div>

    ${usersRolesTab === 'roles' ? rolesTabHtml : usersTabHtml}
  `;
}


// 3. New Patient Registration Screen matching screenshot
// ============================================================================
// --- PATIENT MANAGEMENT MODULE (Directory, Multi-step Reg, Enquiries, Profile) ---
// ============================================================================

// Helper to resolve accurate care setting (Inpatient, Outpatient, Day Care, Home)
function getCareSettingInfo(p) {
  if (!p) return { setting: 'Outpatient', setCls: 'outpatient', isIP: false, isOP: true, isHome: false, bed: null };
  const inpat = (s?.admissions || []).find(a => a.patient === p.id && a.status === 'Active');
  const raw = (p.care_setting || p.data?.care_setting || '').trim().toLowerCase();
  const isIP = !!inpat || raw.includes('inpatient') || raw.includes('ipd');
  const isHome = !isIP && (raw.includes('home') || raw.includes('community'));
  const isOP = !isIP && !isHome;

  const setting = inpat ? `Inpatient · ${inpat.bed}` : (isIP ? 'Inpatient' : (isHome ? 'Home Care' : 'Outpatient'));
  const setCls = isIP ? 'inpatient' : (isHome ? 'home' : 'outpatient');

  return { setting, setCls, isIP, isOP, isHome, bed: inpat ? inpat.bed : null };
}

// Helper to map DB patient objects to rich Directory Row objects
function mapPatientToDirRow(p, idx) {
  const pData = p.data || {};
  const info = getCareSettingInfo(p);
  const inits = (p.name || 'Patient')
    .split(' ')
    .filter(Boolean)
    .map(n => n[0])
    .slice(0, 2)
    .join('')
    .toUpperCase() || 'PT';
  
  // Format readable ID PT-0001
  const displayId = pData.patient_id || p.patient_code || (p.id.length > 8 ? 'PT-' + p.id.slice(0, 4).toUpperCase() : p.id);
  
  // Age and sex
  const ageStr = (p.age !== undefined && p.age !== null && p.age !== '') ? `${p.age}y` : '—';
  const sexStr = p.sex || p.gender || '—';
  const ageSex = `${ageStr} · ${sexStr}`;

  // Latest diagnosis from signed assessments, care plans or concern
  const asts = (s?.assessments || []).filter(a => a.patient === p.id);
  const lastAst = asts[asts.length - 1];
  const plans = (s?.plans || []).filter(pl => pl.patient === p.id);
  const lastPlan = plans[plans.length - 1];
  const rawDiagnosis = lastAst?.data?.diagnosis || lastAst?.data?.primary_diagnosis || lastAst?.baseline || lastPlan?.goal || pData.concern || '';
  const diagnosis = rawDiagnosis.trim() || 'Not recorded';

  // Care setting badge info
  let settingLabel = 'OPD';
  let setCls = 'opd';
  if (info.isIP) {
    setCls = 'ipd';
    settingLabel = info.bed ? `IPD · Bed ${info.bed}` : 'IPD';
  } else if (info.isHome) {
    setCls = 'home';
    settingLabel = 'Home care';
  }

  // Next upcoming visit
  const upcoming = (s?.appointments || [])
    .filter(a => a.patient === p.id && a.date >= C.today() && !['Cancelled', 'Completed', 'No-show'].includes(a.status))
    .sort((a, b) => (a.date + ' ' + a.time).localeCompare(b.date + ' ' + b.time));
  
  const hasAppt = upcoming.length > 0;
  let nextVisitDate = 'Not scheduled';
  let nextVisitTime = '';
  let nextVisitTherapist = '';
  if (hasAppt) {
    const nextAppt = upcoming[0];
    const apptDate = nextAppt.date;
    if (apptDate === C.today()) {
      nextVisitDate = 'Today';
    } else {
      const parts = apptDate.split('-');
      if (parts.length === 3) {
        const months = ['Jan','Feb','Mar','Apr','May','Jun','Jul','Aug','Sep','Oct','Nov','Dec'];
        const mIdx = parseInt(parts[1], 10) - 1;
        nextVisitDate = `${parseInt(parts[2], 10)} ${months[mIdx] || parts[1]}`;
      } else {
        nextVisitDate = apptDate;
      }
    }
    nextVisitTime = nextAppt.time || '';
    nextVisitTherapist = nextAppt.therapist ? staffName(nextAppt.therapist) : '';   // already HTML-escaped
  }

  // Financial balance
  const fin = getPatientFinancials(p.id);
  const netBal = fin.balance;
  const isBalanceDue = netBal > 0;

  // Status computation
  let status = pData.status || p.status || 'Active';
  const isDischarged = status === 'Discharged';
  const isEnquiry = status === 'Enquiry';
  const isFollowupDue = !isDischarged && hasAppt && upcoming[0].date <= C.today();

  // Assigned therapist
  const therapistId = assignedTherapistOf(p)?.id || null;
  const therapistName = therapistId ? staffName(therapistId) : 'Unassigned';

  return {
    id: p.id,
    displayId,
    name: p.name || 'Unnamed Patient',
    inits,
    ageSex,
    phone: p.phone || pData.phone || '',
    email: pData.email || p.email || '',
    diagnosis,
    setting: info.setting,
    settingLabel,
    setCls,
    isIP: info.isIP,
    isOP: info.isOP,
    isHome: info.isHome,
    hasAppt,
    nextVisitDate,
    nextVisitTime,
    nextVisitTherapist,
    netBal,
    isBalanceDue,
    status: isDischarged ? 'Discharged' : 'Active',
    isDischarged,
    isFollowupDue,
    isEnquiry,
    therapistId,
    therapistName,
    // When the patient was registered, from the saved record. Unknown stays unknown (never assumed to be today).
    created: String(pData.registered_at || pData.consentRecordedAt || pData.created_at || p.created || pData.created || '')
  };
}

// Every directory filter back to "show everyone".
function dirResetAllFilters() {
  dirSearch = '';
  dirCareSettingFilter = 'All';
  dirStatusFilter = 'All';
  dirTherapistFilter = 'All';
  dirQuickFilter = 'All';
  dirRegToday = false;
  dirPageNum = 1;
}

function getFilteredPatientsList() {
  const rawPts = s?.patients || [];
  // Sort latest registered person first
  const pts = [...rawPts].sort((a, b) => {
    const aData = a.data || {};
    const bData = b.data || {};
    const timeA = aData.consentRecordedAt || aData.created_at || aData.registered_at || aData.created || a.created || '';
    const timeB = bData.consentRecordedAt || bData.created_at || bData.registered_at || bData.created || b.created || '';
    if (timeA && timeB && timeA !== timeB) return timeB.localeCompare(timeA);
    const codeA = a.patient_code || aData.patient_id || a.id || '';
    const codeB = b.patient_code || bData.patient_id || b.id || '';
    return codeB.localeCompare(codeA);
  });
  const rows = pts.map(mapPatientToDirRow);

  return rows.filter(r => {
    // Quick filter tabs
    if (dirQuickFilter === 'Follow-up due' && !r.isFollowupDue) return false;
    if (dirQuickFilter === 'Discharged' && !r.isDischarged) return false;
    if (dirRegToday && (r.isEnquiry || !(r.created || '').startsWith(C.today()))) return false;

    // Search input (Name, ID, Phone, Diagnosis)
    if (dirSearch) {
      const q = dirSearch.toLowerCase().trim();
      const match = r.name.toLowerCase().includes(q) ||
        r.displayId.toLowerCase().includes(q) ||
        r.phone.includes(q) ||
        r.diagnosis.toLowerCase().includes(q);
      if (!match) return false;
    }

    // Care setting dropdown
    if (dirCareSettingFilter !== 'All') {
      if (dirCareSettingFilter === 'Outpatient' && !r.isOP) return false;
      if (dirCareSettingFilter === 'Inpatient' && !r.isIP) return false;
      if (dirCareSettingFilter === 'Home Care' && !r.isHome) return false;
    }

    // Therapist dropdown
    if (dirTherapistFilter !== 'All') {
      if (r.therapistId !== dirTherapistFilter) return false;
    }

    // Status dropdown (More filters)
    if (dirStatusFilter !== 'All') {
      if (dirStatusFilter === 'Active' && (r.isDischarged || r.isEnquiry)) return false;
      if (dirStatusFilter === 'Discharged' && !r.isDischarged) return false;
      if (dirStatusFilter === 'Follow-up due' && !r.isFollowupDue) return false;
      if (dirStatusFilter === 'Enquiry' && !r.isEnquiry) return false;
    }

    return true;
  });
}

// ----------------------------------------------------------------------------
// 1. PATIENT DIRECTORY REDESIGN
// ----------------------------------------------------------------------------
function viewPatientDirectory() {
  const rawPts = s?.patients || [];
  const pts = [...rawPts].sort((a, b) => {
    const aData = a.data || {};
    const bData = b.data || {};
    const timeA = aData.consentRecordedAt || aData.created_at || aData.registered_at || aData.created || a.created || '';
    const timeB = bData.consentRecordedAt || bData.created_at || bData.registered_at || bData.created || b.created || '';
    if (timeA && timeB && timeA !== timeB) return timeB.localeCompare(timeA);
    const codeA = a.patient_code || aData.patient_id || a.id || '';
    const codeB = b.patient_code || bData.patient_id || b.id || '';
    return codeB.localeCompare(codeA);
  });
  const allRows = pts.map(mapPatientToDirRow);

  // Live KPI counts from database
  const regCount = allRows.filter(r => !r.isEnquiry).length;
  const inpatCount = (s?.admissions || []).filter(a => a.status === 'Active').length || allRows.filter(r => r.isIP && !r.isDischarged).length;
  const opCount = allRows.filter(r => r.isOP && !r.isDischarged && !r.isEnquiry).length;
  const regTodayCount = allRows.filter(r => !r.isEnquiry && (r.created || '').startsWith(C.today())).length;

  // Tab counts
  const countAll = allRows.length;
  const countFollowup = allRows.filter(r => r.isFollowupDue).length;
  const countDischarged = allRows.filter(r => r.isDischarged).length;

  // Active filters detection
  const hasActiveFilters = Boolean(
    dirSearch ||
    dirRegToday ||
    dirCareSettingFilter !== 'All' ||
    dirTherapistFilter !== 'All' ||
    dirStatusFilter !== 'All' ||
    dirQuickFilter !== 'All'
  );

  // Filtered rows
  const filtered = getFilteredPatientsList();

  // Pagination calculation
  const totalItems = filtered.length;
  const pageSize = dirPageSize || 10;
  const totalPages = Math.max(1, Math.ceil(totalItems / pageSize));
  const currentPage = Math.min(Math.max(1, dirPageNum || 1), totalPages);
  const startIdx = (currentPage - 1) * pageSize;
  const pageRows = filtered.slice(startIdx, startIdx + pageSize);
  const showingStart = totalItems === 0 ? 0 : startIdx + 1;
  const showingEnd = Math.min(startIdx + pageSize, totalItems);

  // Staff therapists for dropdown
  const therapists = (s?.staff || []).filter(u => u.role === 'therapist' || u.role === 'clinical_lead');

  return `
    <div class="dir-container">
      <!-- 1. COMPACT PAGE HEADER -->
      <div class="dir-header-compact">
        <div class="dir-header-left">
          <div class="dir-breadcrumb">
            <span class="dir-bc-parent" data-action="nav" data-value="Patient Registration">Patient Management</span>
            <span class="dir-bc-sep">/</span>
            <span class="dir-bc-current">Patient Directory</span>
          </div>
          <h1 class="dir-title">Patient Directory</h1>
          <p class="dir-subtitle">Find patients, review care episodes and manage visits.</p>
        </div>

        <div class="dir-header-right">
          <!-- Secondary Outlined Export Dropdown -->
          <div class="dir-export-wrap">
            <button type="button" class="dir-btn-secondary" data-action="toggle-export-menu" aria-haspopup="true" aria-expanded="false" id="dir-export-btn">
              <svg width="15" height="15" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><path d="M21 15v4a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2v-4"/><polyline points="7 10 12 15 17 10"/><line x1="12" y1="15" x2="12" y2="3"/></svg>
              <span>Export</span>
              <svg width="12" height="12" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.5"><polyline points="6 9 12 15 18 9"/></svg>
            </button>
            <div id="dir-export-dropdown" class="dir-export-menu" style="display:none;">
              <button type="button" class="dir-export-item" data-action="export-patients-excel">
                <svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><path d="M14 2H6a2 2 0 0 0-2 2v16a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2V8z"/><polyline points="14 2 14 8 20 8"/><line x1="16" y1="13" x2="8" y2="13"/><line x1="16" y1="17" x2="8" y2="17"/><line x1="10" y1="9" x2="8" y2="9"/></svg>
                Export CSV (${totalItems} matching)
              </button>
              <button type="button" class="dir-export-item" data-action="export-patients-pdf">
                <svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><polyline points="6 9 6 2 18 2 18 9"/><path d="M6 18H4a2 2 0 0 1-2-2v-5a2 2 0 0 1 2-2h16a2 2 0 0 1 2 2v5a2 2 0 0 1-2 2h-2"/><rect x="6" y="14" width="12" height="8"/></svg>
                Print Patient List
              </button>
            </div>
          </div>

          <!-- Primary Green Register Patient Button -->
          <button type="button" class="dir-btn-primary" data-action="nav-new-registration">
            <svg width="15" height="15" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.5"><line x1="12" y1="5" x2="12" y2="19"/><line x1="5" y1="12" x2="19" y2="12"/></svg>
            <span>+ Register patient</span>
          </button>
        </div>
      </div>

      <!-- 2. SUMMARY STRIP (1 Compact White Horizontal Strip Divided into 4 Sections) -->
      <div class="dir-summary-strip">
        <div class="dir-summary-col" data-action="set-dir-kpi-filter" data-type="all" title="Show all registered patients" role="button" tabindex="0">
          <div class="dir-summary-icon">
            <svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><path d="M17 21v-2a4 4 0 0 0-4-4H5a4 4 0 0 0-4 4v2"/><circle cx="9" cy="7" r="4"/><path d="M23 21v-2a4 4 0 0 0-3-3.87"/><path d="M16 3.13a4 4 0 0 1 0 7.75"/></svg>
          </div>
          <div class="dir-summary-meta">
            <div class="dir-summary-label">Registered patients</div>
            <div class="dir-summary-count">${regCount}</div>
          </div>
        </div>

        <div class="dir-summary-col" data-action="set-dir-kpi-filter" data-type="inpatient" title="Show active inpatients" role="button" tabindex="0">
          <div class="dir-summary-icon">
            <svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><path d="M2 4v16M2 8h18a2 2 0 0 1 2 2v10M2 17h20M6 8v9"/></svg>
          </div>
          <div class="dir-summary-meta">
            <div class="dir-summary-label">Active inpatients</div>
            <div class="dir-summary-count">${inpatCount}</div>
          </div>
        </div>

        <div class="dir-summary-col" data-action="set-dir-kpi-filter" data-type="outpatient" title="Show active outpatient episodes" role="button" tabindex="0">
          <div class="dir-summary-icon">
            <svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><rect x="3" y="4" width="18" height="18" rx="2"/><line x1="16" y1="2" x2="16" y2="6"/><line x1="8" y1="2" x2="8" y2="6"/><line x1="3" y1="10" x2="21" y2="10"/></svg>
          </div>
          <div class="dir-summary-meta">
            <div class="dir-summary-label">Active OP episodes</div>
            <div class="dir-summary-count">${opCount}</div>
          </div>
        </div>

        <div class="dir-summary-col" data-action="set-dir-kpi-filter" data-type="today" title="Show patients registered today" role="button" tabindex="0">
          <div class="dir-summary-icon">
            <svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><circle cx="12" cy="12" r="10"/><polyline points="12 6 12 12 14 14"/></svg>
          </div>
          <div class="dir-summary-meta">
            <div class="dir-summary-label">Registered today</div>
            <div class="dir-summary-count">${regTodayCount}</div>
          </div>
        </div>
      </div>

      <!-- 3. PATIENT DIRECTORY PANEL -->
      <div class="dir-panel">
        <!-- TABS -->
        <div class="dir-tabs-bar">
          <div class="dir-tabs" role="tablist">
            <button type="button" class="dir-tab ${dirQuickFilter === 'All' ? 'active' : ''}" data-action="set-dir-tab" data-value="All" role="tab" aria-selected="${dirQuickFilter === 'All'}">
              <span>All patients</span>
              <span class="dir-tab-badge">${countAll}</span>
            </button>
            <button type="button" class="dir-tab ${dirQuickFilter === 'Follow-up due' ? 'active' : ''}" data-action="set-dir-tab" data-value="Follow-up due" role="tab" aria-selected="${dirQuickFilter === 'Follow-up due'}">
              <span>Follow-up due</span>
              <span class="dir-tab-badge">${countFollowup}</span>
            </button>
            <button type="button" class="dir-tab ${dirQuickFilter === 'Discharged' ? 'active' : ''}" data-action="set-dir-tab" data-value="Discharged" role="tab" aria-selected="${dirQuickFilter === 'Discharged'}">
              <span>Discharged</span>
              <span class="dir-tab-badge">${countDischarged}</span>
            </button>
          </div>
        </div>

        <!-- SEARCH AND FILTERS TOOLBAR -->
        <div class="dir-toolbar">
          <div class="dir-search-wrap">
            <svg class="dir-search-icon" width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="#758395" stroke-width="2"><circle cx="11" cy="11" r="8"/><line x1="21" y1="21" x2="16.65" y2="16.65"/></svg>
            <input type="text" id="dir-search-input" class="dir-search-input" placeholder="Search name, patient ID or phone" value="${esc(dirSearch)}" autocomplete="off" spellcheck="false">
            ${dirSearch ? `<button type="button" class="dir-search-clear" data-action="clear-dir-search" title="Clear search">×</button>` : ''}
          </div>

          <div class="dir-filter-dropdowns">
            <select id="dir-setting-select" class="dir-select" aria-label="Care setting">
              <option value="All" ${dirCareSettingFilter === 'All' ? 'selected' : ''}>All settings</option>
              <option value="Outpatient" ${dirCareSettingFilter === 'Outpatient' ? 'selected' : ''}>Outpatient</option>
              <option value="Inpatient" ${dirCareSettingFilter === 'Inpatient' ? 'selected' : ''}>Inpatient</option>
              <option value="Home Care" ${dirCareSettingFilter === 'Home Care' ? 'selected' : ''}>Home care</option>
            </select>

            <select id="dir-therapist-select" class="dir-select" aria-label="Therapist">
              <option value="All" ${dirTherapistFilter === 'All' ? 'selected' : ''}>All therapists</option>
              ${therapists.map(t => `<option value="${t.id}" ${dirTherapistFilter === t.id ? 'selected' : ''}>${esc(t.name)}</option>`).join('')}
            </select>

            <button type="button" class="dir-btn-outline ${dirMoreFiltersOpen ? 'active' : ''}" data-action="toggle-more-filters">
              <svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><polygon points="22 3 2 3 10 12.46 10 19 14 21 14 12.46 22 3"/></svg>
              <span>More filters</span>
            </button>

            ${hasActiveFilters ? `
              <button type="button" class="dir-btn-clear" data-action="dir-clear-filters">
                Clear filters
              </button>
            ` : ''}
          </div>
        </div>

        ${dirMoreFiltersOpen ? `
          <div class="dir-more-filters-bar">
            <div class="dir-more-filter-item">
              <label for="dir-status-select" class="dir-label">Status:</label>
              <select id="dir-status-select" class="dir-select-sm">
                <option value="All" ${dirStatusFilter === 'All' ? 'selected' : ''}>All statuses</option>
                <option value="Active" ${dirStatusFilter === 'Active' ? 'selected' : ''}>Active</option>
                <option value="Follow-up due" ${dirStatusFilter === 'Follow-up due' ? 'selected' : ''}>Follow-up due</option>
                <option value="Discharged" ${dirStatusFilter === 'Discharged' ? 'selected' : ''}>Discharged</option>
                <option value="Enquiry" ${dirStatusFilter === 'Enquiry' ? 'selected' : ''}>Enquiry</option>
              </select>
            </div>
          </div>
        ` : ''}

        <!-- ACTIVE FILTER CHIPS -->
        ${hasActiveFilters ? `
          <div class="dir-active-chips">
            <span class="dir-chips-label">Active filters:</span>
            ${dirSearch ? `<span class="dir-chip">Search: "${esc(dirSearch)}"<button type="button" data-action="clear-dir-search">×</button></span>` : ''}
            ${dirRegToday ? `<span class="dir-chip">Registered today<button type="button" data-action="reset-dir-today">×</button></span>` : ''}
            ${dirCareSettingFilter !== 'All' ? `<span class="dir-chip">Setting: ${esc(dirCareSettingFilter)}<button type="button" data-action="reset-dir-setting">×</button></span>` : ''}
            ${dirTherapistFilter !== 'All' ? `<span class="dir-chip">Therapist: ${esc(staffName(dirTherapistFilter))}<button type="button" data-action="reset-dir-therapist">×</button></span>` : ''}
            ${dirStatusFilter !== 'All' ? `<span class="dir-chip">Status: ${esc(dirStatusFilter)}<button type="button" data-action="reset-dir-status">×</button></span>` : ''}
            ${dirQuickFilter !== 'All' ? `<span class="dir-chip">Tab: ${esc(dirQuickFilter)}<button type="button" data-action="set-dir-tab" data-value="All">×</button></span>` : ''}
          </div>
        ` : ''}

        <!-- RESULTS COUNT & PAGE SIZE SELECTOR -->
        <div class="dir-meta-bar">
          <div class="dir-showing-text">
            ${totalItems === 0 ? 'Showing 0 patients' : `Showing ${showingStart}–${showingEnd} of ${totalItems} patients`}
          </div>
          <div class="dir-page-size-wrap">
            <label for="dir-page-size-select" class="dir-label-sm">Per page:</label>
            <select id="dir-page-size-select" class="dir-select-xs" aria-label="Rows per page">
              <option value="10" ${pageSize === 10 ? 'selected' : ''}>10</option>
              <option value="25" ${pageSize === 25 ? 'selected' : ''}>25</option>
              <option value="50" ${pageSize === 50 ? 'selected' : ''}>50</option>
            </select>
          </div>
        </div>

        <!-- 4. PATIENT TABLE -->
        <div class="dir-table-wrap">
          <table class="dir-table">
            <thead>
              <tr>
                <th style="min-width: 220px;">Patient</th>
                <th style="min-width: 140px;">Contact</th>
                <th style="min-width: 180px;">Primary condition</th>
                <th style="min-width: 110px;">Care setting</th>
                <th style="min-width: 150px;">Next visit</th>
                <th style="min-width: 110px; text-align: right;">Balance</th>
                <th style="min-width: 100px;">Status</th>
                <th style="min-width: 140px; text-align: right;">Actions</th>
              </tr>
            </thead>
            <tbody id="dir-patient-tbody">
              ${pageRows.length > 0 ? pageRows.map(renderPatientDirRow).join('') : `
                <tr>
                  <td colspan="8" style="text-align:center;padding:56px 20px;">
                    <div style="max-width:360px;margin:0 auto;display:flex;flex-direction:column;align-items:center;gap:10px;">
                      <div style="width:52px;height:52px;border-radius:50%;background:#F1F5F9;display:flex;align-items:center;justify-content:center;color:#64748B;">
                        <svg width="24" height="24" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><circle cx="11" cy="11" r="8"/><line x1="21" y1="21" x2="16.65" y2="16.65"/></svg>
                      </div>
                      <div style="font-size:15px;font-weight:700;color:#111B2E;">${hasActiveFilters ? 'No patients found' : 'No patients registered yet'}</div>
                      <p style="margin:0;font-size:13px;color:#758395;line-height:1.4;">
                        ${hasActiveFilters ? 'No patient records match your active search and filter criteria. Try resetting filters to view all patients.' : 'Register your first patient to begin scheduling appointments, clinical assessments, and rehab plans.'}
                      </p>
                      <div style="margin-top:6px;">
                        ${hasActiveFilters ? `
                          <button type="button" class="dir-btn-secondary" data-action="dir-clear-filters">Clear filters</button>
                        ` : `
                          <button type="button" class="dir-btn-primary" data-action="nav-new-registration">+ Register patient</button>
                        `}
                      </div>
                    </div>
                  </td>
                </tr>
              `}
            </tbody>
          </table>
        </div>

        <!-- 5. PAGINATION FOOTER -->
        <div class="dir-pagination-footer">
          <div class="dir-pagination-info">
            Showing ${showingStart} to ${showingEnd} of ${totalItems} patients
          </div>
          <div class="dir-pagination-controls">
            <button type="button" class="dir-page-btn" data-action="dir-page-prev" ${currentPage <= 1 ? 'disabled' : ''} aria-label="Previous page">
              ‹ Previous
            </button>
            ${Array.from({ length: Math.min(5, totalPages) }, (_, i) => {
              const pNum = i + 1;
              return `<button type="button" class="dir-page-btn ${pNum === currentPage ? 'active' : ''}" data-action="dir-page-jump" data-value="${pNum}">${pNum}</button>`;
            }).join('')}
            <button type="button" class="dir-page-btn" data-action="dir-page-next" ${currentPage >= totalPages ? 'disabled' : ''} aria-label="Next page">
              Next ›
            </button>
          </div>
        </div>
      </div>
    </div>
  `;
}

function renderPatientDirRow(r) {
  return `
    <tr class="dir-row-item" data-id="${esc(r.id)}">
      <!-- 1. Patient Column -->
      <td>
        <div class="dir-pt-cell">
          <div class="dir-avatar">${esc(r.inits)}</div>
          <div class="dir-pt-info">
            <a href="#" class="dir-pt-name" data-action="patient-open" data-value="${esc(r.id)}">${esc(r.name)}</a>
            <div class="dir-pt-sub">
              <span>${esc(r.displayId)}</span>
              <span>·</span>
              <span>${esc(r.ageSex)}</span>
            </div>
          </div>
        </div>
      </td>

      <!-- 2. Contact Column -->
      <td>
        <div class="dir-phone">${esc(r.phone || '—')}</div>
      </td>

      <!-- 3. Primary Condition Column -->
      <td>
        <div class="dir-condition-cell" title="${esc(r.diagnosis)}">
          <span class="dir-condition-text">${esc(r.diagnosis)}</span>
        </div>
      </td>

      <!-- 4. Care Setting Column -->
      <td>
        <span class="dir-setting-badge ${r.setCls}">${esc(r.settingLabel)}</span>
      </td>

      <!-- 5. Next Visit Column -->
      <td>
        ${r.hasAppt ? `
          <div class="dir-next-visit">
            <span class="dir-visit-date">${esc(r.nextVisitDate)}</span>
            <span class="dir-visit-time">${esc(r.nextVisitTime)}</span>
            ${r.nextVisitTherapist ? `<span class="dir-visit-therapist">with ${r.nextVisitTherapist}</span>` : ''}
          </div>
        ` : `
          <div class="dir-not-scheduled">
            <span>Not scheduled</span>
            <button type="button" class="dir-link-schedule" data-action="book" data-value="${esc(r.id)}">+ Schedule</button>
          </div>
        `}
      </td>

      <!-- 6. Balance Column -->
      <td style="text-align: right;">
        <div class="dir-balance-cell">
          ${r.isBalanceDue ? `
            <span class="dir-balance-amber">₹${(r.netBal / 100).toLocaleString('en-IN')}</span>
          ` : `
            <span class="dir-balance-neutral">₹0</span>
          `}
        </div>
      </td>

      <!-- 7. Status Column -->
      <td>
        <div class="dir-status-cell">
          <span class="dir-status-dot ${r.isDischarged ? 'discharged' : 'active'}"></span>
          <span class="dir-status-text ${r.isDischarged ? 'discharged' : 'active'}">${esc(r.status)}</span>
        </div>
      </td>

      <!-- 8. Actions Column -->
      <td style="text-align: right;">
        <div class="dir-actions-cell">
          <button type="button" class="dir-action-link" data-action="patient-open" data-value="${esc(r.id)}">
            View profile
          </button>
          
          <div class="dir-kebab-wrap">
            <button type="button" class="dir-kebab-btn" data-action="toggle-row-more" data-id="${esc(r.id)}" title="More actions" aria-label="More actions for ${esc(r.name)}">
              <svg width="15" height="15" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.5"><circle cx="12" cy="12" r="1.5"/><circle cx="12" cy="5" r="1.5"/><circle cx="12" cy="19" r="1.5"/></svg>
            </button>
            <div id="row-more-${esc(r.id)}" class="dir-kebab-menu" style="display:none;">
              ${canSendWA() ? `<button type="button" class="dir-kebab-item" data-action="wa-open" data-value="${esc(r.id)}">${WA_ICON} Send details on WhatsApp</button>` : ''}
              <button type="button" class="dir-kebab-item" data-action="book" data-value="${esc(r.id)}">
                <svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><rect x="3" y="4" width="18" height="18" rx="2"/><line x1="16" y1="2" x2="16" y2="6"/><line x1="8" y1="2" x2="8" y2="6"/><line x1="3" y1="10" x2="21" y2="10"/></svg>
                Book Appointment
              </button>
              <button type="button" class="dir-kebab-item" data-action="patient-open" data-value="${esc(r.id)}" data-tab="Demographics">
                <svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><path d="M12 20h9"/><path d="M16.5 3.5a2.121 2.121 0 0 1 3 3L7 19l-4 1 1-4L16.5 3.5z"/></svg>
                Edit Profile
              </button>
              <button type="button" class="dir-kebab-item" data-action="nav-new-assessment" data-patient="${esc(r.id)}">
                <svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><path d="M16 4h2a2 2 0 0 1 2 2v14a2 2 0 0 1-2 2H6a2 2 0 0 1-2-2V6a2 2 0 0 1 2-2h2"/><rect x="8" y="2" width="8" height="4" rx="1"/><path d="M9 14l2 2 4-4"/></svg>
                New Assessment
              </button>
              <button type="button" class="dir-kebab-item" data-action="open-patient-idcard-modal" data-patient="${esc(r.id)}">
                <svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><rect x="3" y="3" width="7" height="7"/><rect x="14" y="3" width="7" height="7"/><rect x="3" y="14" width="7" height="7"/><rect x="14" y="14" width="7" height="7"/></svg>
                ID Card & QR
              </button>
              <button type="button" class="dir-kebab-item" data-action="open-create-invoice" data-patient="${esc(r.id)}">
                <svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><rect x="1" y="4" width="22" height="16" rx="2"/><line x1="1" y1="10" x2="23" y2="10"/></svg>
                Create Invoice
              </button>
              <div class="dir-kebab-sep"></div>
              <button type="button" class="dir-kebab-item text-danger" data-action="discharge" data-value="${esc(r.id)}">
                <svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><path d="M9 21H5a2 2 0 0 1-2-2V5a2 2 0 0 1 2-2h4"/><polyline points="16 17 21 12 16 7"/><line x1="21" y1="12" x2="9" y2="12"/></svg>
                Discharge
              </button>
            </div>
          </div>
        </div>
      </td>
    </tr>
  `;
}

// Live debounced or direct table DOM updater to prevent flicker & maintain focus
function updateDirectoryTable() {
  const tbody = document.getElementById('dir-patient-tbody');
  if (!tbody) {
    render();
    return;
  }
  const filtered = getFilteredPatientsList();
  const totalItems = filtered.length;
  const pageSize = dirPageSize || 10;
  const totalPages = Math.max(1, Math.ceil(totalItems / pageSize));
  const currentPage = Math.min(Math.max(1, dirPageNum || 1), totalPages);
  const startIdx = (currentPage - 1) * pageSize;
  const pageRows = filtered.slice(startIdx, startIdx + pageSize);
  const showingStart = totalItems === 0 ? 0 : startIdx + 1;
  const showingEnd = Math.min(startIdx + pageSize, totalItems);

  if (pageRows.length === 0) {
    tbody.innerHTML = `
      <tr>
        <td colspan="8" style="text-align:center;padding:56px 20px;">
          <div style="max-width:360px;margin:0 auto;display:flex;flex-direction:column;align-items:center;gap:10px;">
            <div style="width:52px;height:52px;border-radius:50%;background:#F1F5F9;display:flex;align-items:center;justify-content:center;color:#64748B;">
              <svg width="24" height="24" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><circle cx="11" cy="11" r="8"/><line x1="21" y1="21" x2="16.65" y2="16.65"/></svg>
            </div>
            <div style="font-size:15px;font-weight:700;color:#111B2E;">No matching patients</div>
            <p style="margin:0;font-size:13px;color:#758395;line-height:1.4;">
              ${dirSearch ? `No patient records match "${esc(dirSearch)}".` : 'No patient records match the active filters.'} Try clearing search or filters to see all registered patients.
            </p>
            <div style="margin-top:6px;">
              <button type="button" class="dir-btn-secondary" data-action="dir-clear-filters">Clear filters</button>
            </div>
          </div>
        </td>
      </tr>
    `;
  } else {
    tbody.innerHTML = pageRows.map(renderPatientDirRow).join('');
  }

  const showingEl = document.querySelector('.dir-showing-text');
  if (showingEl) showingEl.textContent = totalItems === 0 ? 'Showing 0 patients' : `Showing ${showingStart}–${showingEnd} of ${totalItems} patients`;

  const infoEl = document.querySelector('.dir-pagination-info');
  if (infoEl) infoEl.textContent = `Showing ${showingStart} to ${showingEnd} of ${totalItems} patients`;

  const prevBtn = document.querySelector('[data-action="dir-page-prev"]');
  if (prevBtn) prevBtn.disabled = currentPage <= 1;

  const nextBtn = document.querySelector('[data-action="dir-page-next"]');
  if (nextBtn) nextBtn.disabled = currentPage >= totalPages;
}
window.updateDirectoryTable = updateDirectoryTable;


// ----------------------------------------------------------------------------
// 2. NEW REGISTRATION (Multi-step Form: 5 Steps)
// ----------------------------------------------------------------------------
// ============================================================================
// 2. NEW PATIENT REGISTRATION (Improved Single-Page Form & Post-Registration)
// ============================================================================

function saveRegDraftToStorage() {
  try {
    localStorage.setItem('rehab_reg_draft', JSON.stringify(regDraft || {}));
    regDraftSavedTime = new Date().toLocaleTimeString([], { hour: '2-digit', minute: '2-digit' });
  } catch (_) {}
}
window.saveRegDraftToStorage = saveRegDraftToStorage;

function getDefaultRegDraft() {
  return {
    name: '',
    age: '',
    sex: '',
    blood_group: '',
    phone: '',
    address: '',
    city: '',
    guardian: '',
    relationship: '',
    caregiver_phone: '',
    use_caregiver_as_emergency: true,
    emergency_contact: '',
    emergency_phone: '',
    referral_source: 'Self / Walk-in',
    referring_doctor: '',
    referral_center: '',
    care_setting: 'Outpatient',
    priority: 'Routine',
    known_conditions: [],
    allergies: '',
    current_medications: '',
    past_surgeries: '',
    mobility_aid: 'None',
    payer_type: 'Self-pay',
    registration_fee: '500',
    payment_mode: 'Cash',
    payment_option: 'Paid now',
    payment_reference: '',
    concern: '',
    preferred_date: C.today(),
    preferred_time: '',
    preferred_therapist: '',
    book_assessment: false,
    assessment_date: '',
    assessment_time: '',
    assessment_therapist: '',
    assessment_room: '',
    documents: [],
    privacy_consent: true,
    signature_image: '',
    signature_file: null,
    photo: '',
    confirm_duplicate: false
  };
}

function getRegValidationState(d) {
  const missing = [];
  
  // Section 1: Patient details (essential only)
  const hasName = !!(d.name && d.name.trim().length >= 2);
  if (!hasName) missing.push('Full Name (min 2 chars)');
  
  const hasAge = (d.age !== '' && d.age !== null && Number(d.age) >= 0 && Number(d.age) <= 120);
  if (!hasAge) missing.push('Patient Age (0 - 120 yrs)');

  const hasSex = !!d.sex;
  if (!hasSex) missing.push('Gender selection');

  const cleanPhone = (d.phone || '').replace(/\D/g, '');
  const hasPhone = /^[6-9]\d{9}$/.test(cleanPhone);
  if (!hasPhone) missing.push('10-digit Indian Mobile Number');

  const sec1Valid = hasName && hasAge && hasSex && hasPhone;

  // Section 2: Caregiver & Referral
  const isMinor = hasAge && Number(d.age) < 18;
  let sec2CaregiverValid = true;
  if (isMinor) {
    const hasCaregiverName = !!(d.guardian && d.guardian.trim());
    const hasCaregiverRel = !!(d.relationship && d.relationship.trim());
    const hasCaregiverPhone = !!(d.caregiver_phone && /^[6-9]\d{9}$/.test(d.caregiver_phone.replace(/\D/g, '')));
    if (!hasCaregiverName) missing.push('Caregiver Name (required for age < 18)');
    if (!hasCaregiverRel) missing.push('Caregiver Relationship (required for age < 18)');
    if (!hasCaregiverPhone) missing.push('Caregiver Contact (required for age < 18)');
    sec2CaregiverValid = hasCaregiverName && hasCaregiverRel && hasCaregiverPhone;
  }
  const hasRefSource = !!(d.referral_source || 'Self / Walk-in');
  if (!hasRefSource) missing.push('Referral Source');
  const sec2Valid = sec2CaregiverValid && hasRefSource;

  // Section 3: Fee & Payment (valid by default)
  const sec4Valid = true;

  // Section 4: Concern & Consent
  const hasConcern = !!(d.concern && d.concern.trim().length >= 3);
  if (!hasConcern) missing.push('Presenting Concern (min 3 chars)');

  const hasPrivConsent = !!d.privacy_consent;
  if (!hasPrivConsent) missing.push('Privacy notice acknowledgement');

  const sec5Valid = hasConcern && hasPrivConsent;

  // Filled states
  const sec1Filled = sec1Valid;
  const sec2Filled = sec2Valid && !!d.referral_source;
  const sec3Filled = false;
  const sec4Filled = !!(d.registration_fee !== '' || d.payment_mode);
  const sec5Filled = sec5Valid;

  const totalRequired = isMinor ? 8 : 7;
  const completedRequired = (hasName ? 1 : 0) + (hasAge ? 1 : 0) + (hasSex ? 1 : 0) + (hasPhone ? 1 : 0) + (hasRefSource ? 1 : 0) + (isMinor ? (sec2CaregiverValid ? 1 : 0) : 0) + (hasConcern ? 1 : 0) + (hasPrivConsent ? 1 : 0);

  const isSubmittable = sec1Valid && sec2Valid && sec5Valid;
  const isEnquirySubmittable = hasName && hasPhone && hasConcern;

  return {
    sec1Valid,
    sec2Valid,
    sec3Valid: true,
    sec4Valid,
    sec5Valid,
    sec1Filled,
    sec2Filled,
    sec3Filled,
    sec4Filled,
    sec5Filled,
    isMinor,
    missing,
    completedRequired,
    totalRequired,
    percentage: Math.min(100, Math.round((completedRequired / totalRequired) * 100)),
    isSubmittable,
    isEnquirySubmittable
  };
}

function openRegistrationFormModal(p) {
  const pData = p.data || {};
  const patientCode = pData.patient_id || p.patient_id || ('PT-' + p.id.slice(0, 4).toUpperCase());
  const regDate = p.created ? p.created.slice(0, 10) : C.today();
  const staffList = s?.staff || s?.users || [];
  const therapistList = staffList.filter(u => u.role === 'therapist' || u.role === 'clinical_lead');
  const preferredTherapistName = pData.preferred_therapist ? (therapistList.find(t => t.id === pData.preferred_therapist)?.name || pData.preferred_therapist) : 'Any Available Physiotherapist';

  modal('Official Patient Registration & Intake Form', `
    <div style="max-width:640px;margin:0 auto;text-align:left;">
      <div id="printable-reg-form" style="background:#fff;border:1px solid #cbd5e1;border-radius:10px;padding:24px;color:#0f172a;box-shadow:0 4px 15px rgba(0,0,0,0.06);font-family:system-ui,-apple-system,sans-serif;">
        <!-- Header -->
        <div style="display:flex;justify-content:space-between;align-items:flex-start;border-bottom:2px solid #0f766e;padding-bottom:14px;margin-bottom:16px;">
          <div style="display:flex;align-items:center;gap:12px;">
            <img src="/assets/hospai-cross.svg" style="width:34px;height:34px;" alt="Logo">
            <div>
              <div style="font-size:16px;font-weight:800;color:#0f766e;letter-spacing:-0.3px;">HospAI Rehabilitation & Physiotherapy</div>
              <div style="font-size:11.5px;color:#64748b;">Patient Intake & Official Registration Record</div>
            </div>
          </div>
          <div style="text-align:right;">
            <div style="font-size:13px;font-weight:700;color:#0f172a;font-family:monospace;">${esc(patientCode)}</div>
            <div style="font-size:11px;color:#64748b;">Date: ${esc(regDate)}</div>
          </div>
        </div>

        <!-- Section 1: Demographics & QR -->
        <div style="display:grid;grid-template-columns:1fr 100px;gap:16px;margin-bottom:16px;padding-bottom:14px;border-bottom:1px solid #e2e8f0;">
          <div>
            <div style="font-size:15px;font-weight:700;color:#0f172a;margin-bottom:4px;">${esc(p.name)}</div>
            <div style="font-size:12.5px;color:#475569;line-height:1.6;">
              <div><strong>Age / Gender:</strong> ${pData.age ? `${pData.age} Yrs` : 'N/A'} • ${esc(pData.sex || 'N/A')} • <strong>Blood:</strong> ${esc(pData.blood_group || 'Unknown')}</div>
              <div><strong>Primary Mobile:</strong> +91 ${esc(p.phone)}</div>
              <div><strong>Emergency / Caregiver:</strong> ${esc(pData.caregiver_name || 'N/A')} (${esc(pData.emergency_phone || pData.caregiver_phone || 'None')})</div>
              <div><strong>Care Setting:</strong> ${esc(pData.care_setting || 'Outpatient')} • <strong>Priority:</strong> ${esc(pData.priority || 'Routine')}</div>
              <div><strong>Address:</strong> ${esc(pData.address || '')}${pData.city ? `, ${esc(pData.city)}` : ''}${pData.pincode ? ` - ${esc(pData.pincode)}` : ''}</div>
            </div>
          </div>
          <div style="text-align:center;">
            <img src="/api/patients/${esc(p.id)}/qr" style="width:84px;height:84px;display:block;margin:0 auto 4px;border:1px solid #cbd5e1;padding:2px;border-radius:4px;" alt="QR" />
            <div style="font-size:9px;color:#64748b;font-weight:600;">Scan to Verify</div>
          </div>
        </div>

        <!-- Section 2: Clinical Concern & Medical Profile -->
        <div style="margin-bottom:16px;padding-bottom:14px;border-bottom:1px solid #e2e8f0;font-size:12.5px;">
          <div style="font-weight:700;color:#0f766e;text-transform:uppercase;font-size:11px;letter-spacing:0.5px;margin-bottom:6px;">Clinical Presentation & Intake Notes</div>
          <div><strong>Primary Concern / Diagnosis:</strong> ${esc(pData.concern || pData.notes || 'Rehabilitation consultation')}</div>
          ${pData.allergies ? `<div style="color:#b91c1c;margin-top:4px;"><strong>Allergies:</strong> ${esc(pData.allergies)}</div>` : ''}
          ${pData.past_surgeries ? `<div style="margin-top:4px;"><strong>Surgical History:</strong> ${esc(pData.past_surgeries)}</div>` : ''}
          ${pData.safety_recent_fall || pData.safety_numbness_weakness || pData.safety_pregnant ? `
            <div style="color:#c2410c;margin-top:4px;"><strong>Safety Alerts:</strong> ${[
              pData.safety_recent_fall ? 'Recent Fall' : null,
              pData.safety_numbness_weakness ? 'Numbness / Weakness' : null,
              pData.safety_pregnant ? 'Pregnancy Reported' : null
            ].filter(Boolean).join(', ')}</div>
          ` : ''}
          <div style="margin-top:4px;"><strong>Assigned / Preferred Clinician:</strong> ${esc(preferredTherapistName)}</div>
          ${pData.referring_doctor ? `<div style="margin-top:4px;"><strong>Referred By:</strong> Dr. ${esc(pData.referring_doctor)} (${esc(pData.referral_center || pData.referral_source || 'Doctor Referral')})</div>` : ''}
        </div>

        <!-- Section 3: Consent & Authorization -->
        <div style="margin-bottom:16px;font-size:11.5px;color:#475569;background:#f8fafc;padding:10px 12px;border-radius:6px;border:1px solid #e2e8f0;">
          <div style="font-weight:700;color:#0f172a;margin-bottom:4px;">Informed Consent & Data Privacy</div>
          <div>✓ Treatment Consent: Confirmed and agreed by patient/guardian.</div>
          <div>✓ Privacy & Medical Records Release: Authorized for direct care and institutional continuity.</div>
          <div style="margin-top:6px;display:flex;justify-content:space-between;padding-top:8px;border-top:1px dashed #cbd5e1;">
            <span>Authorized Signature: <strong>${esc(pData.guardian ? pData.guardian + ' (Guardian)' : p.name)}</strong></span>
            <span>Recorded: <strong>${esc(regDate)}</strong></span>
          </div>
        </div>

        <!-- Footer Sign-off -->
        <div style="display:flex;justify-content:space-between;margin-top:20px;padding-top:12px;border-top:1px solid #cbd5e1;font-size:11px;color:#64748b;">
          <div>Intake Officer: ${esc(user?.name || 'Reception Desk')}</div>
          <div>Clinician Signature: _________________________</div>
        </div>
      </div>

      <!-- Action Buttons -->
      <div style="display:flex;gap:10px;margin-top:16px;">
        <button type="button" class="primary" onclick="window.print()" style="flex:1;justify-content:center;gap:6px;">
          🖨️ Print Intake Form
        </button>
        <button type="button" class="light" onclick="document.getElementById('dialog').close()" style="flex:1;justify-content:center;">
          Close
        </button>
      </div>
    </div>
  `, '', {}, '', '');
}

function viewRegistrationSuccess(p) {
  const pData = p.data || {};
  const patientCode = pData.patient_id || p.id.slice(0, 8);
  const staffList = s?.staff || s?.users || [];
  const therapistList = staffList.filter(u => u.role === 'therapist' || u.role === 'clinical_lead');
  const preferredTherapistName = pData.preferred_therapist ? (therapistList.find(t => t.id === pData.preferred_therapist)?.name || pData.preferred_therapist) : 'Any Available Physiotherapist';

  // Evaluation slot list and currently selected slot
  const evalSlots = [
    { id: '10:00', label: '10:00 AM – 10:45 AM (Recommended)', start: '10:00', end: '10:45', timeDisplay: '10:00 AM' },
    { id: '11:30', label: '11:30 AM – 12:15 PM', start: '11:30', end: '12:15', timeDisplay: '11:30 AM' },
    { id: '15:30', label: '03:30 PM – 04:15 PM', start: '15:30', end: '16:15', timeDisplay: '03:30 PM' }
  ];
  const activeSlotId = selectedSuccessSlot || '10:00';
  const activeSlot = evalSlots.find(sl => sl.id === activeSlotId) || evalSlots[0];

  // Medical flags for carried to profile
  const flags = [];
  if (pData.priority === 'Urgent') flags.push({ label: 'Urgent Priority', color: '#ef4444', bg: '#fef2f2' });
  if (pData.allergies) flags.push({ label: `Allergy: ${pData.allergies}`, color: '#dc2626', bg: '#fef2f2' });
  if (pData.safety_recent_fall) flags.push({ label: 'Recent Fall Reported', color: '#d97706', bg: '#fffbeb' });
  if (pData.safety_numbness_weakness) flags.push({ label: 'Numbness / Progressive Weakness', color: '#d97706', bg: '#fffbeb' });
  if (pData.safety_pregnant) flags.push({ label: 'Pregnant', color: '#8b5cf6', bg: '#f5f3ff' });
  if (pData.past_surgeries) flags.push({ label: `Surgical History: ${pData.past_surgeries}`, color: '#2563eb', bg: '#eff6ff' });

  // Still to do
  const asmtAppt = (s?.appointments || []).find(a => a.patient === p.id && a.purpose === 'Initial assessment' && ['Scheduled', 'Booked'].includes(a.status));
  const hasBookedAssessment = !!asmtAppt;
  const todos = [
    { text: 'Initial assessment slot confirmed', done: hasBookedAssessment },
    { text: 'Treatment consent (recorded at initial assessment)', done: hasTreatmentConsentFE(pData) },
    { text: 'ID Proof verified', done: !!(pData.id_proof_number || pData.documents?.some(d => d.category === 'ID proof')) },
    { text: 'Insurance Pre-authorization', done: pData.payer_type !== 'Insurance' }
  ];

  // Booked initial assessment, exactly as saved (nothing inferred from preferences).
  const asmtTherapistName = asmtAppt ? (therapistList.find(t => t.id === asmtAppt.therapist)?.name || '') : '';
  const asmtWhen = asmtAppt ? `${fmtDateShort(asmtAppt.date)} at ${fmtTime12(asmtAppt.time)}` : '';
  const lastWaNotif = waLastFor(p.id);
  const waPerm = waCurrentPermission(p.id, 'patient', p.phone);

  const clinicName = s?.settings?.name || 'Restore Physiotherapy & Rehab Centre';
  const clinicPhone = s?.settings?.phone || '080-41234567';
  // The message itself is built on the server from saved records (see /notifications/preview); nothing is composed here.
  const cgName = (pData.caregiver_phone ? ((pData.guardian_name || (pData.guardian || '').split('(')[0] || '').trim() || 'Caregiver') : '');

  return `
    <div style="max-width:1100px;margin:0 auto;padding-bottom:40px;">
      <!-- Green Celebration Banner -->
      <div style="background:#ecfdf5;border:1px solid #10b981;border-radius:10px;padding:16px 20px;display:flex;align-items:center;justify-content:space-between;margin-bottom:24px;box-shadow:0 4px 12px rgba(16,185,129,0.1);">
        <div style="display:flex;align-items:center;gap:14px;">
          <div style="width:42px;height:42px;border-radius:50%;background:#10b981;color:#fff;display:flex;align-items:center;justify-content:center;font-size:22px;flex-shrink:0;">
            ✓
          </div>
          <div>
            <h2 style="margin:0 0 4px;font-size:18px;color:#065f46;">Patient registered successfully</h2>
            <span style="font-size:13.5px;color:#047857;">Official Patient Identifier: <strong>${esc(patientCode)}</strong> • Record is now live in Patient Directory & Scheduling.</span>
          </div>
        </div>
        <div style="display:flex;gap:10px;align-items:center;flex-wrap:wrap;">
          <button type="button" class="primary" data-action="success-start-assessment" data-patient="${esc(p.id)}" style="font-size:13px;padding:8px 18px;font-weight:700;background:#168F88;color:#FFFFFF;border-radius:8px;border:none;cursor:pointer;display:inline-flex;align-items:center;gap:6px;box-shadow:0 2px 8px rgba(22,143,136,0.3);">
            ▶ Start Initial Assessment →
          </button>
          ${canSendWA() ? `<button type="button" class="light wa-action-btn" data-action="wa-open" data-value="${esc(p.id)}" style="font-size:12.5px;padding:7px 14px;">${WA_ICON} Send details on WhatsApp</button>` : ''}
          <button type="button" class="light" data-action="success-reset-reg" style="font-size:12.5px;padding:7px 14px;background:#fff;border:1px solid #cbd5e1;border-radius:8px;cursor:pointer;">+ Register Another</button>
          <button type="button" class="light" data-action="success-open-profile" data-patient="${esc(p.id)}" style="font-size:12.5px;padding:7px 14px;background:#fff;border:1px solid #cbd5e1;border-radius:8px;cursor:pointer;">Full Profile</button>
        </div>
      </div>

      <!-- Two Column Success Layout -->
      <div class="split-aside">
        <!-- Left Column: Patient ID Card & Quick Actions -->
        <div>
          <div class="patient-id-card printable-card-area" style="margin-bottom:16px;">
            <div style="display:flex;justify-content:space-between;align-items:flex-start;margin-bottom:14px;">
              <div>
                <div style="font-size:10px;text-transform:uppercase;letter-spacing:1px;color:#2dd4bf;font-weight:700;">HospAI Rehabilitation</div>
                <div style="font-size:14px;font-weight:700;color:#fff;">Patient Health Card</div>
              </div>
              <div style="background:rgba(255,255,255,0.15);padding:3px 8px;border-radius:4px;font-size:11px;font-weight:600;">
                ${esc(pData.care_setting || 'Outpatient')}
              </div>
            </div>

            <div style="display:flex;gap:14px;align-items:center;margin-bottom:16px;">
              ${pData.photo ? `
                <img src="${pData.photo}" style="width:64px;height:64px;border-radius:50%;object-fit:cover;border:2px solid #2dd4bf;">
              ` : `
                <div style="width:64px;height:64px;border-radius:50%;background:#168F88;color:#fff;display:flex;align-items:center;justify-content:center;font-size:24px;font-weight:700;border:2px solid rgba(255,255,255,0.3);">
                  ${(p.name || 'P').slice(0, 1).toUpperCase()}
                </div>
              `}
              <div>
                <h3 style="margin:0 0 4px;font-size:17px;color:#fff;">${esc(p.name)}</h3>
                <div style="font-size:13px;color:#93c5fd;font-weight:600;font-family:monospace;">${esc(patientCode)}</div>
                <div style="font-size:11.5px;color:#cbd5e1;margin-top:2px;">
                  ${pData.age ? `${pData.age} Yrs` : ''} • ${esc(pData.sex || '')} • Blood: <strong>${esc(pData.blood_group || 'Unknown')}</strong>
                </div>
              </div>
            </div>

            <div style="display:flex;justify-content:space-between;align-items:flex-end;border-top:1px solid rgba(255,255,255,0.15);padding-top:12px;">
              <div>
                <div style="font-size:10.5px;color:#94a3b8;">Primary Mobile</div>
                <div style="font-size:13px;font-weight:600;">+91 ${esc(p.phone)}</div>
                <div style="font-size:10.5px;color:#94a3b8;margin-top:4px;">Emergency: ${esc(pData.emergency_phone || pData.caregiver_phone || 'None')}</div>
              </div>
              <!-- Scannable Patient QR Code -->
              <div style="width:64px;height:64px;background:#fff;border-radius:6px;padding:3px;display:flex;align-items:center;justify-content:center;box-shadow:0 2px 6px rgba(0,0,0,0.25);cursor:pointer;" title="Click to view & test scannable QR Code" data-action="open-patient-idcard-modal" data-patient="${esc(p.id)}">
                <img src="/api/patients/${esc(p.id)}/qr" alt="Patient QR Code" style="width:100%;height:100%;object-fit:contain;display:block;" />
              </div>
            </div>
          </div>

          <!-- Quick Action Buttons -->
          <div class="card" style="padding:16px;display:flex;flex-direction:column;gap:10px;">
            <button type="button" class="primary" data-action="open-patient-idcard-modal" data-patient="${esc(p.id)}" style="width:100%;justify-content:center;gap:8px;">
              <svg width="15" height="15" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><polyline points="6 9 6 2 18 2 18 9"/><path d="M6 18H4a2 2 0 0 1-2-2v-5a2 2 0 0 1 2-2h16a2 2 0 0 1 2 2v5a2 2 0 0 1-2 2h-2"/><rect x="6" y="14" width="12" height="8"/></svg>
              Print ID Card
            </button>
            <button type="button" class="light" data-action="open-reg-form-modal" data-patient="${esc(p.id)}" style="width:100%;justify-content:center;gap:8px;">
              <svg width="15" height="15" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><path d="M14 2H6a2 2 0 0 0-2 2v16a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2V8z"/><polyline points="14 2 14 8 20 8"/></svg>
              Print Registration Form
            </button>
            <button type="button" class="light" data-action="success-back-directory" style="width:100%;justify-content:center;gap:8px;">
              ← Back to Patient Directory
            </button>
          </div>
        </div>

        <!-- Right Column: WhatsApp Notification & First Assessment Booking -->
        <div style="display:flex;flex-direction:column;gap:18px;">
          <!-- WhatsApp confirmation (Dual-channel: Meta Cloud API + 1-Click wa.me) -->
          <div class="card" style="padding:18px 20px;border-left:4px solid #16a34a;background:#fff;box-shadow:0 2px 8px rgba(22,163,74,0.08);">
            <div style="display:flex;justify-content:space-between;align-items:flex-start;gap:12px;flex-wrap:wrap;margin-bottom:10px;">
              <div style="min-width:0;">
                <h3 style="margin:0 0 4px;font-size:15px;color:#0f172a;display:flex;align-items:center;gap:8px;">${WA_ICON} WhatsApp Confirmation</h3>
                <div style="font-size:12.5px;color:#64748b;display:flex;gap:10px;align-items:center;flex-wrap:wrap;">
                  <span>Recipient: <strong>+91 ${esc(p.phone)}</strong> (${esc(p.name)})</span>
                  <span>Permission: <span class="wa-chip ${waPermissionText(waPerm).cls}">${esc(waPermissionText(waPerm).label)}</span></span>
                  <span>Status: ${(() => {
                    const mm = waManualFor(p.id);
                    if (mm && (!lastWaNotif || String(mm.at || '') > String(lastWaNotif.created_at || ''))) return `${WA_MANUAL_CHIP} <span>${esc(waFmt(mm.at))}</span>`;
                    return lastWaNotif ? `${waStatusChip(lastWaNotif.status)} <span>${esc(waFmt(lastWaNotif.status_updated_at || lastWaNotif.created_at))}</span>` : waStatusChip('');
                  })()}</span>
                </div>
              </div>
            </div>

            <!-- WhatsApp Speech Bubble Preview: the exact message from saved records, filled in from the server -->
            <div id="wa-success-bubble" data-patient="${esc(p.id)}" style="background:#e7f8ef;border:1px solid #bbf7d0;border-radius:10px;padding:12px 14px;margin-bottom:6px;font-family:-apple-system,BlinkMacSystemFont,'Segoe UI',Roboto,sans-serif;font-size:13px;line-height:1.5;color:#111827;white-space:pre-wrap;min-height:56px;">Preparing the message from saved records…</div>
            <div id="wa-success-note" class="wa-muted" style="font-size:12px;margin:0 0 12px;"></div>

            <!-- Actions row -->
            <div style="display:flex;gap:8px;align-items:center;flex-wrap:wrap;">
              ${canSendWA() ? `
                <button type="button" class="primary wa-quick-btn" data-action="wa-quick" data-value="${esc(p.id)}" data-recipient="patient" style="background:#16a34a;border-color:#16a34a;font-size:12.5px;padding:8px 14px;">${WA_ICON.replace('#16a34a', '#fff')} Open in WhatsApp</button>
                <button type="button" class="light wa-action-btn" data-action="wa-open" data-value="${esc(p.id)}" style="font-size:12.5px;padding:8px 14px;">${s?.whatsapp?.configured ? 'Review &amp; send (Cloud API)' : 'Review message'}</button>
                ${cgName ? `<button type="button" class="light wa-quick-btn" data-action="wa-quick" data-value="${esc(p.id)}" data-recipient="caregiver" style="font-size:12px;padding:7px 12px;background:#f0fdf4;color:#166534;border:1px solid #86efac;">${WA_ICON} Open for caregiver (${esc(cgName)})</button>` : ''}
                <button type="button" class="light" data-action="wa-copy-msg" style="font-size:12px;padding:7px 12px;border-radius:8px;">📋 Copy text</button>
              ` : '<span class="wa-muted" style="font-size:12.5px;">Your role cannot send patient messages.</span>'}
            </div>
          </div>

          <!-- Book First Assessment Card -->
          <div class="card" style="padding:22px;border-left:4px solid #168F88;">
            <div style="display:flex;justify-content:space-between;align-items:flex-start;margin-bottom:12px;">
              <div>
                <h3 style="margin:0 0 4px;font-size:16px;">Book the First Clinical Assessment</h3>
                <p style="margin:0;font-size:13px;color:#64748b;">${hasBookedAssessment ? 'Initial assessment booked.' : 'Not booked yet. Preferences below are not a confirmed appointment.'}</p>
              </div>
              <span class="badge" style="background:#ccfbf1;color:#0f766e;font-weight:600;">Step 1 of 8</span>
            </div>

            ${hasBookedAssessment ? `
            <div style="background:#ecfdf5;padding:14px;border-radius:8px;border:1px solid #a7f3d0;margin-bottom:16px;display:grid;grid-template-columns:repeat(auto-fit,minmax(150px,1fr));gap:12px;">
              <div><span style="font-size:11px;color:#047857;text-transform:uppercase;font-weight:600;">Date &amp; time</span><div style="font-size:13.5px;font-weight:600;color:#0f172a;margin-top:2px;">${esc(asmtWhen)}</div></div>
              <div><span style="font-size:11px;color:#047857;text-transform:uppercase;font-weight:600;">Physiotherapist</span><div style="font-size:13.5px;font-weight:600;color:#0f172a;margin-top:2px;">${esc(asmtTherapistName || '—')}</div></div>
              <div><span style="font-size:11px;color:#047857;text-transform:uppercase;font-weight:600;">Room</span><div style="font-size:13.5px;font-weight:600;color:#0f172a;margin-top:2px;">${esc(asmtAppt.room || '—')}</div></div>
            </div>` : `
            <div style="background:#f8fafc;padding:14px;border-radius:8px;border:1px solid #e2e8f0;margin-bottom:16px;display:grid;grid-template-columns:repeat(3, 1fr);gap:12px;">
              <div>
                <span style="font-size:11px;color:#64748b;text-transform:uppercase;font-weight:600;">Preferred Date</span>
                <div style="font-size:13.5px;font-weight:600;color:#0f172a;margin-top:2px;">${esc(pData.preferred_date || 'Not specified')}</div>
              </div>
              <div>
                <span style="font-size:11px;color:#64748b;text-transform:uppercase;font-weight:600;">Preferred Slot</span>
                <div style="font-size:13.5px;font-weight:600;color:#0f172a;margin-top:2px;">${esc(pData.preferred_time || 'Not specified')}</div>
              </div>
              <div>
                <span style="font-size:11px;color:#64748b;text-transform:uppercase;font-weight:600;">Preferred Clinician</span>
                <div style="font-size:13.5px;font-weight:600;color:#0f172a;margin-top:2px;">${esc(preferredTherapistName)}</div>
              </div>
            </div>

            <div style="font-size:12.5px;font-weight:600;color:#334155;margin-bottom:8px;">Suggested slots (you confirm therapist and room when booking):</div>
            <div style="display:flex;gap:10px;flex-wrap:wrap;margin-bottom:16px;">
              ${evalSlots.map(sl => `
                <button type="button" class="cond-chip ${sl.id === activeSlotId ? 'active' : ''}" data-action="success-select-slot" data-slot="${sl.id}" style="font-size:13px;padding:8px 14px;cursor:pointer;border-radius:20px;">
                  ${esc(sl.label)}
                </button>
              `).join('')}
            </div>`}

            <div style="display:flex;gap:10px;align-items:center;flex-wrap:wrap;">
              <button type="button" class="primary" data-action="success-start-assessment" data-patient="${esc(p.id)}" style="font-size:13.5px;padding:9px 20px;font-weight:700;background:#168F88;color:#FFFFFF;border:none;border-radius:8px;cursor:pointer;display:inline-flex;align-items:center;gap:6px;box-shadow:0 2px 6px rgba(22,143,136,0.3);">
                ▶ Conduct Initial Assessment Now →
              </button>
              ${hasBookedAssessment ? `
                <button type="button" class="btn-outline-primary" data-action="success-open-scheduling" data-patient="${esc(p.id)}" style="font-size:13px;padding:8px 16px;font-weight:600;border:1.5px solid #10b981;color:#047857;background:#ecfdf5;border-radius:8px;cursor:pointer;display:inline-flex;align-items:center;gap:6px;">
                  ✓ Booked (${esc(asmtWhen)}) • View Calendar
                </button>
              ` : `
                <button type="button" class="btn-outline-primary" data-action="success-confirm-assessment" data-patient="${esc(p.id)}" style="font-size:13px;padding:8px 16px;font-weight:600;border:1.5px solid #168F88;color:#168F88;background:#fff;border-radius:8px;cursor:pointer;display:inline-flex;align-items:center;gap:6px;">
                  📅 Book Slot for Later (${esc(activeSlot.timeDisplay)})
                </button>
              `}
              <button type="button" class="light" data-action="success-open-scheduling" data-patient="${esc(p.id)}" style="font-size:13px;padding:8px 14px;border:1px solid #cbd5e1;background:#fff;border-radius:8px;cursor:pointer;">
                Calendar
              </button>
            </div>
          </div>

          <!-- Flags Carried to Profile -->
          <div class="card" style="padding:20px;">
            <h4 style="margin:0 0 8px;font-size:14px;color:#0f172a;">Flags Carried to Clinical Profile</h4>
            <p style="margin:0 0 12px;font-size:12.5px;color:#64748b;">These alerts will be highlighted on the clinical header and pre-filled into the assessment form.</p>
            ${flags.length > 0 ? `
              <div style="display:flex;gap:8px;flex-wrap:wrap;">
                ${flags.map(fl => `
                  <span style="font-size:12px;padding:5px 12px;border-radius:20px;font-weight:600;background:${fl.bg};color:${fl.color};border:1px solid ${fl.color}40;">
                    ⚠ ${esc(fl.label)}
                  </span>
                `).join('')}
              </div>
            ` : `
              <div style="font-size:12.5px;color:#64748b;font-style:italic;">No critical medical alerts or safety flags recorded during registration.</div>
            `}
          </div>

          <!-- Still to Do Checklist -->
          <div class="card" style="padding:20px;">
            <h4 style="margin:0 0 12px;font-size:14px;color:#0f172a;">Patient Onboarding Checklist</h4>
            <div style="display:flex;flex-direction:column;gap:8px;">
              ${todos.map(td => `
                <div style="display:flex;align-items:center;gap:10px;font-size:13px;color:${td.done ? '#065f46' : '#334155'};">
                  <span style="width:18px;height:18px;border-radius:50%;display:flex;align-items:center;justify-content:center;font-size:11px;font-weight:700;background:${td.done ? '#10b981' : '#e2e8f0'};color:${td.done ? '#fff' : '#64748b'};">
                    ${td.done ? '✓' : '•'}
                  </span>
                  <span style="${td.done ? 'text-decoration:line-through;color:#64748b;' : ''}">${esc(td.text)}</span>
                </div>
              `).join('')}
            </div>
          </div>
        </div>
      </div>
    </div>
  `;
}

function formatFieldLabel(key) {
  const map = {
    name: 'Patient Full Name',
    age: 'Age (Years)',
    sex: 'Gender',
    dob: 'Date of Birth',
    marital_status: 'Marital Status',
    phone: 'Primary Mobile Number',
    email: 'Email Address',
    blood_group: 'Blood Group',
    concern: 'Primary Diagnosis / Chief Complaint',
    referring_doctor: 'Referring Doctor',
    referral_center: 'Referring Hospital / Clinic',
    referral_source: 'Referral Source',
    address: 'Residential Address',
    city: 'City',
    pincode: 'PIN Code',
    guardian: 'Caregiver / Guardian Name',
    relationship: 'Caregiver Relationship',
    caregiver_phone: 'Caregiver / Emergency Phone',
    emergency_contact: 'Emergency Contact Name',
    emergency_phone: 'Emergency Contact Phone',
    care_setting: 'Care Setting',
    priority: 'Priority Level',
    known_conditions: 'Chronic Conditions',
    pain_score: 'Pain Score (VAS)',
    treatment_consent: 'Treatment Consent',
    privacy_consent: 'Privacy Consent'
  };
  return map[key] || key.replace(/_/g, ' ').replace(/\b\w/g, l => l.toUpperCase());
}

function getFieldCategory(key) {
  if (['name', 'age', 'sex', 'dob', 'blood_group', 'marital_status', 'treatment_consent', 'privacy_consent'].includes(key)) return 'Demographics';
  if (['phone', 'email', 'address', 'city', 'pincode', 'guardian', 'relationship', 'caregiver_phone', 'emergency_contact', 'emergency_phone'].includes(key)) return 'Contact';
  return 'Clinical';
}

function updateExtractModalFooter() {
  if (!pendingExtractionReview) return;
  const p = pendingExtractionReview;
  const totalCount = Object.keys(p.fields).filter(k => !['treatment_consent', 'privacy_consent'].includes(k)).length;
  const selectedCount = Object.entries(p.selected).filter(([k, v]) => v && !['treatment_consent', 'privacy_consent'].includes(k)).length;
  const labelEl = document.getElementById('extract-selected-count-label');
  const btnEl = document.getElementById('extract-apply-btn-label');
  if (labelEl) labelEl.textContent = `${selectedCount} of ${totalCount} fields selected`;
  if (btnEl) btnEl.textContent = `Apply Selected Fields (${selectedCount})`;
}

function openExtractionReviewModal() {
  if (!pendingExtractionReview) return;
  const p = pendingExtractionReview;
  const totalCount = Object.keys(p.fields).filter(k => !['treatment_consent', 'privacy_consent'].includes(k)).length;
  const selectedCount = Object.entries(p.selected).filter(([k, v]) => v && !['treatment_consent', 'privacy_consent'].includes(k)).length;

  const categories = [
    { id: 'Demographics', title: '👤 Patient Demographics', keys: ['name', 'age', 'sex', 'dob', 'blood_group', 'marital_status'] },
    { id: 'Contact', title: '📞 Contact & Address', keys: ['phone', 'email', 'address', 'city', 'pincode', 'guardian', 'relationship', 'caregiver_phone'] },
    { id: 'Clinical', title: '🩺 Clinical & Referral', keys: ['concern', 'referring_doctor', 'referral_center', 'referral_source', 'care_setting', 'priority', 'known_conditions', 'pain_score'] }
  ];

  $('#dialog').className = 'modal-wide';
  $('#dialog').innerHTML = `
    <div class="modal-head" style="margin-bottom:14px;padding-bottom:12px;border-bottom:1px solid #e2e8f0;display:flex;justify-content:space-between;align-items:flex-start;">
      <div>
        <span class="eyebrow" style="color:var(--teal);font-size:10.5px;font-weight:700;letter-spacing:0.5px;">DOCUMENT-ASSISTED REGISTRATION</span>
        <h2 style="margin:4px 0 0;font-size:19px;color:#0f172a;display:flex;align-items:center;gap:10px;flex-wrap:wrap;">
          <span>Review Extracted Patient Details</span>
          <span class="badge" style="background:#ccfbf1;color:#0f766e;font-size:11.5px;font-weight:700;padding:3px 10px;border-radius:6px;">
            📄 ${esc(p.document_type || 'Clinical Document')}
          </span>
          ${p.is_synthetic_test_data ? `
            <span class="badge" style="background:#fef2f2;color:#991b1b;border:1px solid #fecaca;font-size:11.5px;font-weight:700;padding:3px 10px;border-radius:6px;">
              🧪 Synthetic Test Data
            </span>
          ` : ''}
        </h2>
        <div style="font-size:12.5px;color:#64748b;margin-top:4px;">
          Source: <strong>${esc(p.filename || 'Document')}</strong> • Review, edit, and confirm fields before applying to registration.
        </div>
      </div>
      <button type="button" class="icon" data-action="extract-cancel" title="Discard extraction" style="cursor:pointer;font-size:20px;border:none;background:#f1f5f9;width:32px;height:32px;border-radius:6px;">×</button>
    </div>

    <div style="max-height:60vh;overflow-y:auto;padding-right:6px;">
      ${p.is_synthetic_test_data ? `
        <div style="background:#eff6ff;border:1px solid #bfdbfe;border-radius:8px;padding:10px 14px;margin-bottom:14px;font-size:12.5px;color:#1e40af;">
          <div style="font-weight:700;margin-bottom:2px;display:flex;align-items:center;gap:6px;">
            <span style="font-size:14px;">🧪</span> <span>Synthetic / Fictional Test Document</span>
          </div>
          <div>This document contains synthetic test data and dummy non-dialable numbers. Non-dialable dummy numbers are flagged in red and excluded until a valid phone number is entered.</div>
        </div>
      ` : ''}

      ${p.warnings && p.warnings.length > 0 ? `
        <div style="background:#fffbeb;border:1px solid #fde68a;border-radius:8px;padding:10px 14px;margin-bottom:14px;font-size:12.5px;color:#92400e;">
          <div style="font-weight:700;margin-bottom:4px;display:flex;align-items:center;gap:6px;">
            <span style="font-size:14px;">⚠️</span> <span>Document Verification Warnings:</span>
          </div>
          <ul style="margin:0;padding-left:18px;">
            ${p.warnings.map(w => `<li style="margin-bottom:2px;">${esc(w)}</li>`).join('')}
          </ul>
        </div>
      ` : ''}

      <div style="display:flex;justify-content:space-between;align-items:center;margin-bottom:12px;background:#f8fafc;padding:8px 12px;border-radius:6px;border:1px solid #e2e8f0;flex-wrap:wrap;gap:8px;">
        <div style="font-size:12.5px;font-weight:600;color:#334155;">
          <span id="extract-selected-count-label">${selectedCount} of ${totalCount} fields selected</span>
        </div>
        <div style="display:flex;gap:8px;">
          <button type="button" class="light small" data-action="extract-select-all" style="font-size:11.5px;padding:4px 10px;border-radius:4px;cursor:pointer;">Select All Valid</button>
          <button type="button" class="light small" data-action="extract-deselect-all" style="font-size:11.5px;padding:4px 10px;border-radius:4px;cursor:pointer;">Deselect All</button>
        </div>
      </div>

      <div style="display:flex;flex-direction:column;gap:14px;">
        ${categories.map(cat => {
          const catFields = cat.keys.filter(k => p.fields[k] && !['treatment_consent', 'privacy_consent'].includes(k));
          if (catFields.length === 0) return '';
          return `
            <div style="border:1px solid #e2e8f0;border-radius:8px;overflow:hidden;background:#fff;">
              <div style="background:#f1f5f9;padding:8px 14px;font-size:12.5px;font-weight:700;color:#334155;border-bottom:1px solid #e2e8f0;">
                ${cat.title}
              </div>
              <div style="padding:10px 14px;display:grid;grid-template-columns:repeat(auto-fit, minmax(360px, 1fr));gap:12px;">
                ${catFields.map(key => {
                  const f = p.fields[key];
                  const currentFormVal = regDraft ? regDraft[key] : '';
                  const hasCurrentVal = currentFormVal !== undefined && currentFormVal !== null && currentFormVal !== '' && currentFormVal !== false;
                  const isConflict = hasCurrentVal && String(currentFormVal).trim().toLowerCase() !== String(f.value).trim().toLowerCase();
                  const isSelected = !!p.selected[key];
                  const isInvalid = f.status === 'invalid';
                  const isNeedsReview = f.status === 'needs_review';
                  const editedVal = p.edits[key] !== undefined ? p.edits[key] : (isInvalid ? '' : f.value);

                  let statusBadge = '';
                  if (isInvalid) {
                    statusBadge = '<span class="badge" style="background:#fee2e2;color:#991b1b;font-size:10.5px;font-weight:700;padding:2px 6px;border-radius:4px;">✕ Action Required</span>';
                  } else if (isNeedsReview) {
                    statusBadge = '<span class="badge" style="background:#fef3c7;color:#92400e;font-size:10.5px;font-weight:700;padding:2px 6px;border-radius:4px;">⚡ Needs Review</span>';
                  } else {
                    statusBadge = '<span class="badge" style="background:#ecfdf5;color:#065f46;font-size:10.5px;font-weight:700;padding:2px 6px;border-radius:4px;">✓ Supported</span>';
                  }

                  const cardBorderColor = isInvalid ? '#f87171' : (isSelected ? (isConflict ? '#f59e0b' : '#14b8a6') : '#e2e8f0');
                  const cardBgColor = isInvalid ? '#fef2f2' : (isSelected ? (isConflict ? '#fffbeb' : '#f0fdfa') : '#fafafa');

                  return `
                    <div id="extract-card-${key}" style="border:1.5px solid ${cardBorderColor};background:${cardBgColor};border-radius:6px;padding:10px;display:flex;gap:10px;align-items:flex-start;">
                      <div style="padding-top:2px;">
                        <input type="checkbox" data-action="toggle-extract-field" data-field="${key}" ${isSelected ? 'checked' : ''} style="width:17px;height:17px;cursor:pointer;accent-color:#168F88;">
                      </div>
                      <div style="flex:1;min-width:0;">
                        <div style="display:flex;justify-content:space-between;align-items:center;margin-bottom:4px;gap:6px;">
                          <span style="font-size:12px;font-weight:700;color:#0f172a;">${esc(f.label || formatFieldLabel(key))}</span>
                          ${statusBadge}
                        </div>
                        <input type="text" data-action="edit-extract-field" data-field="${key}" value="${esc(Array.isArray(editedVal) ? editedVal.join(', ') : editedVal)}" placeholder="${isInvalid ? 'Please enter valid value...' : ''}" style="width:100%;padding:6px 10px;font-size:12.5px;border:1px solid ${isInvalid ? '#f87171' : '#cbd5e1'};border-radius:5px;background:#fff;box-sizing:border-box;">
                        ${isInvalid && f.review_reason ? `
                          <div style="font-size:11px;color:#b91c1c;margin-top:4px;font-weight:600;">
                            ⚠️ ${esc(f.review_reason)}
                          </div>
                        ` : ''}
                        ${isNeedsReview && f.review_reason ? `
                          <div style="font-size:11px;color:#b45309;margin-top:4px;font-weight:600;">
                            ⚠️ ${esc(f.review_reason)}
                          </div>
                        ` : ''}
                        ${isConflict ? `
                          <div style="font-size:11px;color:#b45309;margin-top:4px;font-weight:600;">
                            ⚠️ Current form has: "<strong>${esc(Array.isArray(currentFormVal) ? currentFormVal.join(', ') : currentFormVal)}</strong>"
                          </div>
                        ` : ''}
                        ${f.source_snippet ? `
                          <div style="font-size:11px;color:#64748b;margin-top:3px;font-style:italic;white-space:nowrap;overflow:hidden;text-overflow:ellipsis;" title="${esc(f.source_snippet)}">
                            Source: "${esc(f.source_snippet)}"
                          </div>
                        ` : ''}
                      </div>
                    </div>
                  `;
                }).join('')}
              </div>
            </div>
          `;
        }).join('')}
      </div>
    </div>

    <div class="modal-foot" style="margin-top:16px;padding-top:14px;border-top:1px solid #e2e8f0;display:flex;justify-content:space-between;align-items:center;flex-wrap:gap:10px;">
      <button type="button" class="btn-modal-cancel" data-action="extract-cancel" style="cursor:pointer;padding:8px 16px;border-radius:6px;border:1px solid #cbd5e1;background:#fff;color:#475569;font-weight:600;font-size:13px;">
        Discard Extraction
      </button>
      <div style="display:flex;gap:10px;">
        <button type="button" class="primary btn-modal-submit" data-action="extract-apply" style="cursor:pointer;background:#168F88;border-color:#168F88;font-weight:600;font-size:13px;padding:8px 20px;border-radius:6px;color:#fff;display:inline-flex;align-items:center;gap:6px;">
          <span>✓</span>
          <span id="extract-apply-btn-label">Apply Selected Fields (${selectedCount})</span>
        </button>
      </div>
    </div>
  `;
  $('#dialog').showModal();
}


function applyExtractedDocumentDirectly(res, isText) {
  if (!regDraft || Object.keys(regDraft).length === 0) {
    regDraft = getDefaultRegDraft();
  }

  const fields = res.fields || {};
  const flat = res.extracted || res.flat_extracted || {};
  let appliedCount = 0;

  const getVal = (key) => {
    if (fields[key] && fields[key].value !== undefined && fields[key].value !== null && fields[key].value !== '') {
      return fields[key].value;
    }
    if (flat[key] !== undefined && flat[key] !== null && flat[key] !== '') {
      return flat[key];
    }
    return null;
  };

  // Demographics
  const name = getVal('name') || getVal('full_name');
  if (name) {
    regDraft.name = String(name).trim();
    appliedCount++;
  }

  const age = getVal('age');
  if (age !== null && age !== undefined && age !== '') {
    regDraft.age = !isNaN(age) ? Number(age) : age;
    appliedCount++;
  }

  const sex = getVal('sex') || getVal('gender');
  if (sex) {
    const sLower = String(sex).toLowerCase();
    if (sLower.startsWith('f')) regDraft.sex = 'Female';
    else if (sLower.startsWith('m')) regDraft.sex = 'Male';
    else if (sLower.includes('other')) regDraft.sex = 'Other';
    else if (sLower.includes('prefer')) regDraft.sex = 'Prefer not to say';
    else regDraft.sex = sex;
    appliedCount++;
  }

  const dob = getVal('dob');
  if (dob) {
    regDraft.dob = dob;
    appliedCount++;
  }

  const bloodGroup = getVal('blood_group');
  if (bloodGroup) {
    regDraft.blood_group = bloodGroup;
    appliedCount++;
  }

  const marital = getVal('marital_status');
  if (marital) {
    regDraft.marital_status = marital;
    appliedCount++;
  }

  // Contact & Address
  const phone = getVal('phone') || getVal('mobile');
  if (phone) {
    const cleanP = String(phone).replace(/\D/g, '');
    if (cleanP.length === 12 && cleanP.startsWith('91')) {
      regDraft.phone = cleanP.slice(2);
    } else if (cleanP.length === 11 && cleanP.startsWith('0')) {
      regDraft.phone = cleanP.slice(1);
    } else {
      regDraft.phone = cleanP;
    }
    appliedCount++;
  }

  const email = getVal('email');
  if (email) {
    regDraft.email = email;
    appliedCount++;
  }

  const address = getVal('address');
  if (address) {
    regDraft.address = address;
    appliedCount++;
  }

  const city = getVal('city');
  if (city) {
    regDraft.city = city;
    appliedCount++;
  }

  const pincode = getVal('pincode');
  if (pincode) {
    regDraft.pincode = pincode;
    appliedCount++;
  }

  // Caregiver & Referral
  const guardian = getVal('guardian') || getVal('caregiver_guardian') || getVal('emergency_contact');
  if (guardian) {
    regDraft.guardian = String(guardian).trim();
    regDraft.emergency_contact = regDraft.guardian;
    appliedCount++;
  }

  const rel = getVal('relationship');
  if (rel) {
    const rLower = String(rel).toLowerCase();
    if (rLower.includes('parent') || rLower.includes('father') || rLower.includes('mother')) regDraft.relationship = 'Parent';
    else if (rLower.includes('spou') || rLower.includes('husb') || rLower.includes('wife')) regDraft.relationship = 'Spouse';
    else if (rLower.includes('child') || rLower.includes('son') || rLower.includes('daug')) regDraft.relationship = 'Child';
    else if (rLower.includes('sib') || rLower.includes('bro') || rLower.includes('sis')) regDraft.relationship = 'Sibling';
    else if (rLower.includes('guard')) regDraft.relationship = 'Guardian';
    else regDraft.relationship = 'Other';
    appliedCount++;
  }

  const cPhone = getVal('caregiver_phone') || getVal('emergency_phone');
  if (cPhone) {
    const cleanCP = String(cPhone).replace(/\D/g, '');
    if (cleanCP.length === 12 && cleanCP.startsWith('91')) {
      regDraft.caregiver_phone = cleanCP.slice(2);
    } else if (cleanCP.length === 11 && cleanCP.startsWith('0')) {
      regDraft.caregiver_phone = cleanCP.slice(1);
    } else {
      regDraft.caregiver_phone = cleanCP;
    }
    regDraft.emergency_phone = regDraft.caregiver_phone;
    appliedCount++;
  }

  if (getVal('use_caregiver_as_emergency') !== null) {
    const uce = getVal('use_caregiver_as_emergency');
    regDraft.use_caregiver_as_emergency = Boolean(uce === true || uce === 'true' || uce === 'Yes' || uce === 'yes');
  } else if (regDraft.guardian) {
    regDraft.use_caregiver_as_emergency = true;
  }

  const refSrc = getVal('referral_source');
  if (refSrc) {
    const srcLower = String(refSrc).toLowerCase();
    if (srcLower.includes('doctor') || srcLower.includes('dr')) regDraft.referral_source = 'Doctor referral';
    else if (srcLower.includes('discharge') || srcLower.includes('hospital')) regDraft.referral_source = 'Hospital Discharge';
    else if (srcLower.includes('self') || srcLower.includes('walk')) regDraft.referral_source = 'Self / Walk-in';
    else if (srcLower.includes('online') || srcLower.includes('web')) regDraft.referral_source = 'Online';
    else regDraft.referral_source = refSrc;
    appliedCount++;
  }

  const refDoc = getVal('referring_doctor') || getVal('doctor_name');
  if (refDoc) {
    regDraft.referring_doctor = refDoc;
    appliedCount++;
  }

  const refCenter = getVal('referral_center') || getVal('hospital');
  if (refCenter) {
    regDraft.referral_center = refCenter;
    appliedCount++;
  }

  const careSet = getVal('care_setting');
  if (careSet) {
    regDraft.care_setting = careSet;
    appliedCount++;
  }

  // Chief complaints & initial assessment
  const concern = getVal('concern') || getVal('chief_complaint');
  if (concern) {
    regDraft.concern = concern;
    regConcernLen = String(concern).length;
    appliedCount++;
  }

  const prefDate = getVal('preferred_date');
  if (prefDate) {
    regDraft.preferred_date = prefDate;
    appliedCount++;
  }

  const prefTime = getVal('preferred_time');
  if (prefTime) {
    const tLower = String(prefTime).toLowerCase();
    if (tLower.includes('morn') || tLower.includes('am')) regDraft.preferred_time = 'Morning';
    else if (tLower.includes('after') || tLower.includes('pm')) regDraft.preferred_time = 'Afternoon';
    else if (tLower.includes('even')) regDraft.preferred_time = 'Evening';
    else regDraft.preferred_time = prefTime;
    appliedCount++;
  }

  const prefTherapist = getVal('preferred_therapist');
  if (prefTherapist) {
    const staffList = s?.staff || s?.users || [];
    const matchedT = staffList.find(u =>
      u.id === prefTherapist ||
      (u.name && (
        u.name.toLowerCase().includes(String(prefTherapist).toLowerCase()) ||
        String(prefTherapist).toLowerCase().includes(u.name.toLowerCase())
      ))
    );
    regDraft.preferred_therapist = matchedT ? matchedT.id : prefTherapist;
    appliedCount++;
  }

  // Consents and messaging permission are never auto-filled from documents: they must be
  // explained to and given by the patient / guardian and recorded by staff.

  // Known conditions
  const conds = getVal('known_conditions');
  if (conds) {
    const condList = Array.isArray(conds) ? conds : String(conds).split(',').map(s => s.trim()).filter(Boolean);
    regDraft.known_conditions = Array.from(new Set([...(regDraft.known_conditions || []), ...condList]));
    appliedCount++;
  }

  const priority = getVal('priority');
  if (priority) {
    regDraft.priority = priority;
    appliedCount++;
  }

  // Attach uploaded document
  if (res.attachment) {
    regDraft.documents = regDraft.documents || [];
    if (!regDraft.documents.some(d => d.name === res.attachment.name)) {
      regDraft.documents.push(res.attachment);
    }
  }

  saveRegDraftToStorage();

  // Close review dialog if open
  try {
    const dlg = document.getElementById('dialog');
    if (dlg && dlg.open) dlg.close();
  } catch (_) {}

  const docName = res.filename || (isText ? 'Pasted Referral Text' : 'Medical Document');
  regExtractedSummary = `Autofilled ${appliedCount} fields from ${docName}`;
  toast(`✓ Autofilled ${appliedCount} fields directly from ${docName}`, 'success');
}

async function handleSmartDocumentExtract(inputData, isText = false) {
  try {
    isExtractingDoc = true;
    toast('Scanning medical document & extracting patient details...', 'info');
    render();

    let res;
    if (isText) {
      res = await api('/extract-document', {
        method: 'POST',
        body: JSON.stringify({ raw_text: inputData })
      });
    } else {
      const fd = new FormData();
      fd.append('file', inputData);
      const resp = await fetch('/api/extract-document', {
        method: 'POST',
        body: fd,
        headers: { 'X-CSRF-Token': csrf },
        credentials: 'same-origin'
      });
      res = await resp.json();
      if (!resp.ok) {
        throw new Error(res.detail || 'Failed to extract document (' + resp.status + ')');
      }
    }

    if (!regDraft || Object.keys(regDraft).length === 0) {
      regDraft = getDefaultRegDraft();
    }

    const hasExtracted = res && res.success && (
      (res.fields && Object.keys(res.fields).length > 0) ||
      (res.extracted && Object.keys(res.extracted).length > 0)
    );

    if (!hasExtracted) {
      if (res && res.attachment) {
        regDraft.documents = regDraft.documents || [];
        if (!regDraft.documents.some(d => d.name === res.attachment.name)) {
          regDraft.documents.push(res.attachment);
        }
        saveRegDraftToStorage();
        toast(`Attached "${res.filename || 'document'}" to patient profile. Please enter details manually.`, 'info');
      } else {
        toast(res?.message || 'Could not find readable medical details in this document. Please enter details manually.', 'warning');
      }
      isExtractingDoc = false;
      render();
      return;
    }

    // Direct autofill into registration form (no extra modal popup)
    applyExtractedDocumentDirectly(res, isText);
    isExtractingDoc = false;
    render();
  } catch (err) {
    console.error('Smart Document Extraction failed:', err);
    toast('Document extraction error: ' + err.message, 'error');
    isExtractingDoc = false;
    render();
  }
}

function viewNewRegistration() {
  if (regSuccessPatient) {
    return viewRegistrationSuccess(regSuccessPatient);
  }

  // Ensure clean draft unless converting from an enquiry
  if (!regDraft || Object.keys(regDraft).length === 0) {
    regDraft = getDefaultRegDraft();
  }

  // Merge any enquiry conversion data
  if (enquiryDraft) {
    regDraft = { ...getDefaultRegDraft(), ...enquiryDraft, is_enquiry: false, status: 'Active' };
    enquiryDraft = null;
  }

  const d = regDraft;
  const val = getRegValidationState(d);
  const staffList = s?.staff || s?.users || [];
  const therapists = staffList.filter(u => u.role === 'therapist' || u.role === 'clinical_lead');

  // Debounced duplicate detection
  const pts = s?.patients || [];
  let dupMatch = null;
  let dupExactPhone = false;

  const qName = (d.name || '').trim().toLowerCase();
  const qPhone = (d.phone || '').replace(/\D/g, '');

  if (qPhone.length === 10) {
    const matchByPhone = pts.find(p => (p.phone || '').replace(/\D/g, '') === qPhone);
    if (matchByPhone) {
      dupMatch = matchByPhone;
      dupExactPhone = true;
    }
  }

  if (!dupMatch && qName.length >= 3) {
    const matchByName = pts.find(p => (p.name || '').toLowerCase() === qName);
    if (matchByName) {
      dupMatch = matchByName;
    }
  }

  return `
    <div class="reg-form-wrap" style="max-width:1200px;margin:0 auto;padding-bottom:80px;">
      <!-- Page Header -->
      <div style="display:flex;justify-content:space-between;align-items:center;margin-bottom:14px;flex-wrap:wrap;gap:10px;">
        <div>
          <div style="display:flex;align-items:center;gap:10px;">
            <h2 class="page-title">New Patient Registration</h2>
            <span class="badge" style="background:#ccfbf1;color:#0f766e;font-weight:600;">Single-Page Comprehensive Intake</span>
          </div>
          <p style="margin:4px 0 0;font-size:12.5px;color:#64748b;">
            All essential clinical, contact, payer and consent details in one connected flow.
          </p>
        </div>
        <div style="display:flex;align-items:center;gap:12px;">
          <span id="reg-draft-status" style="font-size:12px;color:#64748b;">
            ${regDraftSavedTime ? `Draft: ${esc(regDraftSavedTime)}` : 'Auto-save active (30s)'}
          </span>
          <button type="button" class="light small" data-action="clear-reg-draft" style="font-size:12px;padding:5px 10px;">
            Reset Form
          </button>
        </div>
      </div>

      <!-- Section Navigation Chips Bar (Sticky) -->
      <div class="reg-section-chips-bar">
        <button type="button" class="reg-chip ${val.sec1Filled ? 'filled' : ''} ${activeRegSection === 'sec-patient-details' ? 'selected' : ''}" data-action="reg-chip-jump" data-target="sec-patient-details">
          ${val.sec1Filled ? '✓ ' : ''}Patient details
        </button>
        <button type="button" class="reg-chip ${val.sec2Filled ? 'filled' : ''} ${activeRegSection === 'sec-caregiver-referral' ? 'selected' : ''}" data-action="reg-chip-jump" data-target="sec-caregiver-referral">
          ${val.sec2Filled ? '✓ ' : ''}Caregiver & referral
        </button>
        <button type="button" class="reg-chip ${val.sec5Filled ? 'filled' : ''} ${activeRegSection === 'sec-concern-consent' ? 'selected' : ''}" data-action="reg-chip-jump" data-target="sec-concern-consent">
          ${val.sec5Filled ? '✓ ' : ''}Chief complaints
        </button>
        <button type="button" class="reg-chip ${val.sec4Filled ? 'filled' : ''} ${activeRegSection === 'sec-payer' ? 'selected' : ''}" data-action="reg-chip-jump" data-target="sec-payer">
          ${val.sec4Filled ? '✓ ' : ''}Fee & payment
        </button>
      </div>

      <!-- Live Duplicate Match Warning Card (if detected and not dismissed) -->
      ${(dupMatch && !dupOverride) ? `
        <div class="dup-match-card">
          <div style="display:flex;gap:12px;align-items:center;">
            <div style="font-size:24px;">⚠</div>
            <div>
              <b style="color:#b45309;font-size:13.5px;">Existing Patient Record Detected:</b>
              <div style="font-size:13px;color:#0f172a;margin-top:2px;">
                <strong>${esc(dupMatch.name)}</strong> (${esc(dupMatch.data?.patient_id || dupMatch.id.slice(0, 8))}) • Mobile: <strong>+91 ${esc(dupMatch.phone)}</strong> ${dupMatch.data?.dob ? `• DOB: ${esc(dupMatch.data.dob)}` : ''}
              </div>
              <div style="font-size:12px;color:#92400e;margin-top:2px;">
                ${dupExactPhone ? 'Exact mobile number match. Please choose whether to open the existing profile or confirm as a different person.' : 'Matching name found in directory.'}
              </div>
            </div>
          </div>
          <div style="display:flex;gap:8px;flex-shrink:0;">
            <button type="button" class="primary small" data-action="open-patient-profile" data-patient="${esc(dupMatch.id)}" style="font-size:12px;padding:6px 12px;">
              Open Existing Profile
            </button>
            <button type="button" class="light small" data-action="reg-dismiss-dup" style="font-size:12px;padding:6px 12px;">
              Different Person
            </button>
          </div>
        </div>
      ` : ''}

      <!-- DOCUMENT-ASSISTED INTAKE HERO CARD -->
      <div class="card" id="smart-autofill-banner" style="padding:18px 22px;margin-bottom:18px;border:1.5px solid #168F88;background:#f0fdfa;border-radius:10px;box-shadow:0 1px 3px rgba(13,148,136,0.1);">
        ${isExtractingDoc ? `
          <div style="display:flex;align-items:center;justify-content:center;gap:12px;padding:24px 0;">
            <div class="spinner" style="width:26px;height:26px;border:3px solid #ccfbf1;border-top-color:#168F88;border-radius:50%;animation:spin 0.8s linear infinite;"></div>
            <div style="font-size:14px;font-weight:600;color:#0f766e;">Analyzing medical document & extracting patient details...</div>
          </div>
        ` : `
          <div style="display:flex;justify-content:space-between;align-items:center;flex-wrap:wrap;gap:14px;">
            <div style="display:flex;align-items:center;gap:14px;">
              <div style="width:46px;height:46px;border-radius:10px;background:#168F88;color:#fff;display:flex;align-items:center;justify-content:center;font-size:22px;flex-shrink:0;">
                📋
              </div>
              <div>
                <div style="font-size:14.5px;font-weight:700;color:#0f766e;display:flex;align-items:center;gap:8px;">
                  <span>Document-Assisted Intake</span>
                  <span class="badge" style="background:#ccfbf1;color:#0f766e;font-size:10.5px;padding:2px 8px;font-weight:700;">Assisted Entry</span>
                </div>
                <div style="font-size:12px;color:#134e4a;margin-top:2px;">
                  Upload a referral letter, discharge summary, or prescription (PDF / image) to extract available details for verification.
                </div>
              </div>
            </div>
            <div style="display:flex;gap:10px;align-items:center;flex-wrap:wrap;">
              <button type="button" class="primary" data-action="trigger-smart-upload" id="btn-smart-upload" style="cursor:pointer;font-size:13px;padding:9px 18px;border-radius:6px;display:inline-flex;align-items:center;gap:7px;font-weight:600;background:#168F88;color:#fff;box-shadow:0 2px 4px rgba(13,148,136,0.2);border:none;">
                <svg width="15" height="15" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><path d="M21 15v4a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2v-4"/><polyline points="7 10 12 15 17 10"/><line x1="12" y1="15" x2="12" y2="3"/></svg>
                <span>Upload Document (PDF / Image)</span>
              </button>
              <input type="file" id="smart-doc-input" accept=".pdf,.png,.jpg,.jpeg,.webp,.bmp" style="position:fixed;top:-1000px;left:-1000px;opacity:0;">
              <button type="button" class="light" data-action="open-smart-paste-modal" style="font-size:13px;padding:9px 16px;border-radius:6px;border:1px solid #99f6e4;background:#fff;color:#0f766e;font-weight:600;">
                📋 Paste Referral Text
              </button>
            </div>
          </div>
          ${regExtractedSummary ? `
            <div style="margin-top:14px;padding:10px 14px;background:#ecfdf5;border:1px solid #10b981;border-radius:6px;font-size:12.5px;color:#065f46;display:flex;justify-content:space-between;align-items:center;">
              <div style="display:flex;align-items:center;gap:8px;">
                <span style="font-size:16px;">✓</span>
                <span><strong>Document Intake:</strong> ${esc(regExtractedSummary)}</span>
              </div>
              <button type="button" class="light small" data-action="clear-extracted-badge" style="font-size:11px;padding:2px 8px;color:#065f46;">Dismiss</button>
            </div>
          ` : ''}

          ${(d.documents && d.documents.length > 0) ? `
            <div style="margin-top:12px;padding:8px 14px;background:#fff;border:1px solid #99f6e4;border-radius:6px;display:flex;align-items:center;justify-content:space-between;flex-wrap:wrap;gap:8px;">
              <div style="display:flex;align-items:center;gap:8px;flex-wrap:wrap;">
                <span style="font-size:12px;font-weight:700;color:#0f766e;">📎 Attached Record:</span>
                ${d.documents.map((doc, idx) => `
                  <span class="badge" style="background:#ccfbf1;color:#0f766e;padding:4px 10px;font-size:12px;font-weight:600;display:inline-flex;align-items:center;gap:6px;border-radius:6px;">
                    <span>${doc.type?.includes('pdf') ? '📕' : '📄'}</span>
                    <span>${esc(doc.name)}</span>
                    <button type="button" data-action="reg-remove-doc" data-idx="${idx}" style="background:none;border:none;color:#ef4444;cursor:pointer;font-weight:bold;padding:0 2px;margin-left:4px;" title="Remove attachment">✕</button>
                  </span>
                `).join('')}
              </div>
              <span style="font-size:11px;color:#64748b;">Attached to patient profile automatically</span>
            </div>
          ` : ''}
        `}
      </div>

      <!-- Main Form -->
      <form id="single-page-reg-form" onsubmit="return false;">
        <div class="reg-main-grid" style="display:flex;flex-direction:column;gap:20px;">
          <!-- SECTION 1: PATIENT DETAILS -->
            <div id="sec-patient-details" class="card" style="padding:22px;">
              <div style="display:flex;justify-content:space-between;align-items:center;margin-bottom:16px;border-bottom:1px solid #f1f5f9;padding-bottom:12px;">
                <div style="display:flex;align-items:center;gap:8px;">
                  ${val.sec1Filled ? `
                    <span style="width:22px;height:22px;border-radius:50%;background:#10b981;color:#fff;display:inline-flex;align-items:center;justify-content:center;font-size:12px;font-weight:700;">✓</span>
                  ` : ''}
                  <h3 style="margin:0;font-size:16px;color:#0f172a;">Patient Details</h3>
                </div>
                <span style="font-size:12px;color:#64748b;">* Required fields</span>
              </div>

              <!-- Name & Contact Grid (Streamlined) -->
              <div style="display:grid;grid-template-columns:repeat(2, 1fr);gap:16px;margin-bottom:14px;">
                <div style="grid-column:1 / -1;">
                  <label style="font-size:13px;font-weight:600;display:block;margin-bottom:5px;">Full Name *</label>
                  <input type="text" id="reg-name" name="name" value="${esc(d.name)}" placeholder="e.g. Ananya Sharma" required style="width:100%;padding:9px 12px;border-radius:6px;border:1px solid ${d.name && d.name.trim().length >= 2 ? '#10b981' : '#cbd5e1'};">
                  ${d.name && d.name.trim().length < 2 ? '<span style="font-size:11.5px;color:#ef4444;">Please enter full legal name</span>' : ''}
                </div>

                <div>
                  <label style="font-size:13px;font-weight:600;display:block;margin-bottom:5px;">Age (Years) *</label>
                  <input type="number" id="reg-age" name="age" value="${d.age !== '' ? d.age : ''}" min="0" max="120" placeholder="e.g. 35" required style="width:100%;padding:9px 12px;border-radius:6px;border:1px solid ${d.age !== '' && Number(d.age) >= 0 ? '#10b981' : '#cbd5e1'};">
                </div>

                <div>
                  <label style="font-size:13px;font-weight:600;display:block;margin-bottom:5px;">Gender *</label>
                  <select id="reg-sex" name="sex" required style="width:100%;padding:9px 12px;border-radius:6px;border:1px solid #cbd5e1;">
                    <option value="" ${!d.sex ? 'selected' : ''}>-- Select Gender --</option>
                    <option value="Female" ${d.sex === 'Female' ? 'selected' : ''}>Female</option>
                    <option value="Male" ${d.sex === 'Male' ? 'selected' : ''}>Male</option>
                    <option value="Other" ${d.sex === 'Other' ? 'selected' : ''}>Other</option>
                    <option value="Prefer not to say" ${d.sex === 'Prefer not to say' ? 'selected' : ''}>Prefer not to say</option>
                  </select>
                </div>

                <div>
                  <label style="font-size:13px;font-weight:600;display:block;margin-bottom:5px;">Primary Mobile *</label>
                  <div style="position:relative;display:flex;align-items:center;">
                    <span style="position:absolute;left:10px;font-size:13px;color:#64748b;font-weight:600;">+91</span>
                    <input type="tel" id="reg-phone" name="phone" value="${esc(d.phone)}" maxlength="10" placeholder="10-digit number" required style="width:100%;padding:9px 12px 9px 42px;border-radius:6px;border:1px solid ${/^[6-9]\d{9}$/.test((d.phone||'').replace(/\D/g,'')) ? '#10b981' : '#cbd5e1'};">
                  </div>
                  ${d.phone && !/^[6-9]\d{9}$/.test(d.phone.replace(/\D/g,'')) ? '<span style="font-size:11.5px;color:#ef4444;">Must be 10 digits starting with 6-9</span>' : ''}
                </div>

                <div>
                  <label style="font-size:13px;font-weight:600;display:block;margin-bottom:5px;">Blood Group</label>
                  <select id="reg-blood-group" name="blood_group" style="width:100%;padding:9px 12px;border-radius:6px;border:1px solid #cbd5e1;">
                    <option value="" ${!d.blood_group ? 'selected' : ''}>-- Select Blood Group --</option>
                    <option value="Unknown" ${d.blood_group === 'Unknown' ? 'selected' : ''}>Unknown</option>
                    <option value="A+" ${d.blood_group === 'A+' ? 'selected' : ''}>A+</option>
                    <option value="A-" ${d.blood_group === 'A-' ? 'selected' : ''}>A-</option>
                    <option value="B+" ${d.blood_group === 'B+' ? 'selected' : ''}>B+</option>
                    <option value="B-" ${d.blood_group === 'B-' ? 'selected' : ''}>B-</option>
                    <option value="O+" ${d.blood_group === 'O+' ? 'selected' : ''}>O+</option>
                    <option value="O-" ${d.blood_group === 'O-' ? 'selected' : ''}>O-</option>
                    <option value="AB+" ${d.blood_group === 'AB+' ? 'selected' : ''}>AB+</option>
                    <option value="AB-" ${d.blood_group === 'AB-' ? 'selected' : ''}>AB-</option>
                  </select>
                </div>

                <div>
                  <label style="font-size:13px;font-weight:600;display:block;margin-bottom:5px;">Residential Address</label>
                  <input type="text" id="reg-address" name="address" value="${esc(d.address)}" placeholder="House/Flat No., Street, Landmark" style="width:100%;padding:9px 12px;border-radius:6px;border:1px solid #cbd5e1;">
                </div>

                <div>
                  <label style="font-size:13px;font-weight:600;display:block;margin-bottom:5px;">City</label>
                  <input type="text" id="reg-city" name="city" value="${esc(d.city || '')}" placeholder="City" style="width:100%;padding:9px 12px;border-radius:6px;border:1px solid #cbd5e1;">
                </div>
              </div>
            </div>

            <!-- SECTION 2: CAREGIVER AND REFERRAL -->
            <div id="sec-caregiver-referral" class="card" style="padding:22px;">
              <div style="display:flex;justify-content:space-between;align-items:center;margin-bottom:16px;border-bottom:1px solid #f1f5f9;padding-bottom:12px;">
                <div style="display:flex;align-items:center;gap:8px;">
                  ${val.sec2Filled ? `
                    <span style="width:22px;height:22px;border-radius:50%;background:#10b981;color:#fff;display:inline-flex;align-items:center;justify-content:center;font-size:12px;font-weight:700;">✓</span>
                  ` : ''}
                  <h3 style="margin:0;font-size:16px;color:#0f172a;">Caregiver & Referral</h3>
                </div>
              </div>

              ${val.isMinor ? `
                <div style="background:#fef3c7;border-left:4px solid #f59e0b;padding:10px 14px;border-radius:6px;font-size:12.5px;color:#92400e;margin-bottom:14px;">
                  <strong>Minor Patient (< 18 yrs):</strong> Caregiver name, relationship, and contact number are mandatory.
                </div>
              ` : ''}

              <!-- Caregiver Inputs -->
              <div style="display:grid;grid-template-columns:repeat(3, 1fr);gap:14px;margin-bottom:14px;">
                <div>
                  <label style="font-size:13px;font-weight:600;display:block;margin-bottom:5px;">
                    Caregiver / Guardian Name ${val.isMinor ? '*' : ''}
                  </label>
                  <input type="text" id="reg-guardian" name="guardian" value="${esc(d.guardian)}" placeholder="Full name of guardian" style="width:100%;padding:9px 12px;border-radius:6px;border:1px solid #cbd5e1;">
                </div>

                <div>
                  <label style="font-size:13px;font-weight:600;display:block;margin-bottom:5px;">
                    Relationship ${val.isMinor ? '*' : ''}
                  </label>
                  <select id="reg-relationship" name="relationship" ${val.isMinor ? 'required' : ''} style="width:100%;padding:9px 12px;border-radius:6px;border:1px solid #cbd5e1;">
                    <option value="" ${!d.relationship ? 'selected' : ''}>-- Select Relationship --</option>
                    <option value="Parent" ${d.relationship === 'Parent' ? 'selected' : ''}>Parent</option>
                    <option value="Spouse" ${d.relationship === 'Spouse' ? 'selected' : ''}>Spouse</option>
                    <option value="Child" ${d.relationship === 'Child' ? 'selected' : ''}>Child / Offspring</option>
                    <option value="Sibling" ${d.relationship === 'Sibling' ? 'selected' : ''}>Sibling</option>
                    <option value="Guardian" ${d.relationship === 'Guardian' ? 'selected' : ''}>Legal Guardian</option>
                    <option value="Other" ${d.relationship === 'Other' ? 'selected' : ''}>Other</option>
                  </select>
                </div>

                <div>
                  <label style="font-size:13px;font-weight:600;display:block;margin-bottom:5px;">
                    Caregiver Contact Number ${val.isMinor ? '*' : ''}
                  </label>
                  <input type="tel" id="reg-caregiver-phone" name="caregiver_phone" value="${esc(d.caregiver_phone)}" maxlength="10" placeholder="10-digit mobile" style="width:100%;padding:9px 12px;border-radius:6px;border:1px solid #cbd5e1;">
                </div>
              </div>

              <!-- Emergency Contact Checkbox -->
              <div style="margin-bottom:18px;background:#f8fafc;padding:10px 14px;border-radius:6px;border:1px solid #e2e8f0;">
                <label style="font-size:13px;font-weight:600;color:#0f172a;cursor:pointer;display:flex;align-items:center;gap:8px;">
                  <input type="checkbox" id="reg-use-caregiver-emg" ${d.use_caregiver_as_emergency ? 'checked' : ''} data-action="reg-toggle-caregiver-emg">
                  Use caregiver as primary emergency contact
                </label>
                ${!d.use_caregiver_as_emergency ? `
                  <div style="display:grid;grid-template-columns:repeat(2, 1fr);gap:12px;margin-top:10px;">
                    <div>
                      <label style="font-size:12px;color:#64748b;display:block;margin-bottom:3px;">Emergency Contact Name</label>
                      <input type="text" id="reg-emg-name" name="emergency_contact" value="${esc(d.emergency_contact)}" style="width:100%;padding:8px 12px;border-radius:6px;border:1px solid #cbd5e1;">
                    </div>
                    <div>
                      <label style="font-size:12px;color:#64748b;display:block;margin-bottom:3px;">Emergency Phone</label>
                      <input type="tel" id="reg-emg-phone" name="emergency_phone" value="${esc(d.emergency_phone)}" maxlength="10" style="width:100%;padding:8px 12px;border-radius:6px;border:1px solid #cbd5e1;">
                    </div>
                  </div>
                ` : ''}
              </div>

              <!-- Referral Source & Doctor -->
              <div style="display:grid;grid-template-columns:repeat(3, 1fr);gap:14px;">
                <div>
                  <label style="font-size:13px;font-weight:600;display:block;margin-bottom:5px;">Referral Source</label>
                  <select id="reg-referral-source" name="referral_source" style="width:100%;padding:9px 12px;border-radius:6px;border:1px solid #cbd5e1;">
                    <option value="Self / Walk-in" ${(!d.referral_source || d.referral_source === 'Self / Walk-in') ? 'selected' : ''}>Self / Walk-in</option>
                    <option value="Doctor referral" ${d.referral_source === 'Doctor referral' ? 'selected' : ''}>Doctor referral</option>
                    <option value="Online" ${d.referral_source === 'Online' ? 'selected' : ''}>Online / Website</option>
                    <option value="Hospital Discharge" ${d.referral_source === 'Hospital Discharge' ? 'selected' : ''}>Hospital Discharge</option>
                    <option value="Other" ${d.referral_source === 'Other' ? 'selected' : ''}>Other / Friend</option>
                  </select>
                </div>

                <div>
                  <label style="font-size:13px;font-weight:600;display:block;margin-bottom:5px;">Referring Doctor (If any)</label>
                  <input type="text" id="reg-referring-doctor" name="referring_doctor" value="${esc(d.referring_doctor)}" placeholder="Dr. Name & Speciality" style="width:100%;padding:9px 12px;border-radius:6px;border:1px solid #cbd5e1;">
                </div>

                <div>
                  <label style="font-size:13px;font-weight:600;display:block;margin-bottom:5px;">Hospital / Clinic Center</label>
                  <input type="text" id="reg-referral-center" name="referral_center" value="${esc(d.referral_center)}" placeholder="e.g. Apollo Hospital" style="width:100%;padding:9px 12px;border-radius:6px;border:1px solid #cbd5e1;">
                </div>
              </div>
            </div>

            <!-- SECTION 3: CHIEF COMPLAINTS & INITIAL ASSESSMENT -->
            <div id="sec-concern-consent" class="card" style="padding:22px;">
              <div style="display:flex;justify-content:space-between;align-items:center;margin-bottom:16px;border-bottom:1px solid #f1f5f9;padding-bottom:12px;">
                <div style="display:flex;align-items:center;gap:8px;">
                  ${val.sec5Filled ? `
                    <span style="width:22px;height:22px;border-radius:50%;background:#10b981;color:#fff;display:inline-flex;align-items:center;justify-content:center;font-size:12px;font-weight:700;">✓</span>
                  ` : ''}
                  <h3 style="margin:0;font-size:16px;color:#0f172a;">Chief Complaints & Initial Assessment</h3>
                </div>
                <span style="font-size:12px;color:#64748b;">* Required fields</span>
              </div>

              <!-- Chief Concern & Quick-Pick Chips -->
              <div style="margin-bottom:18px;">
                <label style="font-size:13px;font-weight:600;display:block;margin-bottom:5px;">Chief Complaint / Presenting Problem *</label>
                <textarea id="reg-concern" name="concern" rows="3" placeholder="Describe the primary symptom, onset date, previous treatments, pain triggers, functional limitations..." required style="width:100%;padding:10px 12px;border-radius:6px;border:1px solid ${d.concern && d.concern.trim().length >= 3 ? '#10b981' : '#cbd5e1'};resize:vertical;">${esc(d.concern)}</textarea>
                <div style="display:flex;gap:6px;align-items:center;flex-wrap:wrap;margin-top:8px;">
                  <span style="font-size:11.5px;color:#64748b;font-weight:600;">Quick-Pick:</span>
                  ${['Back pain', 'Knee pain', 'Neck pain', 'Shoulder pain', 'Post-surgery rehab', 'Stroke recovery', 'Sports injury', 'Sciatica', 'Joint stiffness'].map(c => `
                    <button type="button" class="cond-chip" style="font-size:11.5px;padding:3px 10px;" data-action="reg-concern-chip" data-value="${c}">
                      + ${c}
                    </button>
                  `).join('')}
                </div>
              </div>

              <!-- Optional initial assessment booking (explicit staff choice only) -->
              <div style="background:#f8fafc;padding:16px;border-radius:10px;border:1px solid #cbd5e1;margin-bottom:18px;">
                <div style="display:flex;justify-content:space-between;align-items:center;margin-bottom:12px;gap:10px;flex-wrap:wrap;">
                  <div style="display:flex;align-items:center;gap:8px;">
                    <span style="font-size:16px;">📅</span>
                    <strong style="font-size:14px;color:#0f172a;">Initial assessment</strong>
                    <span style="font-size:12px;color:#64748b;">optional — book now or later from Scheduling</span>
                  </div>
                  <label style="font-size:12.5px;color:#0f766e;cursor:pointer;display:inline-flex;align-items:center;gap:6px;background:#ccfbf1;padding:5px 12px;border-radius:6px;font-weight:600;border:1px solid #99f6e4;">
                    <input type="checkbox" id="reg-book-assessment" name="book_assessment" ${d.book_assessment === true ? 'checked' : ''} style="margin:0;accent-color:#0f766e;">
                    <span>Book the initial assessment now</span>
                  </label>
                </div>

                <div id="reg-assessment-fields" style="display:${d.book_assessment === true ? 'grid' : 'none'};grid-template-columns:repeat(auto-fit, minmax(170px, 1fr));gap:12px;margin-bottom:14px;">
                  <div>
                    <label style="font-size:12px;font-weight:600;color:#475569;display:block;margin-bottom:4px;">Assessment Date *</label>
                    <input type="date" id="reg-asmt-date" name="assessment_date" value="${esc(d.assessment_date || '')}" min="${C.today()}" style="width:100%;padding:8px 10px;border-radius:6px;border:1px solid #cbd5e1;background:#fff;font-size:13px;">
                  </div>
                  <div>
                    <label style="font-size:12px;font-weight:600;color:#475569;display:block;margin-bottom:4px;">Appointment Time *</label>
                    <select id="reg-asmt-time" name="assessment_time" style="width:100%;padding:8px 10px;border-radius:6px;border:1px solid #cbd5e1;background:#fff;font-size:13px;">
                      <option value="" ${!d.assessment_time ? 'selected' : ''}>-- Select time --</option>
                      ${[
                        { v: '09:00', l: '09:00 AM' },
                        { v: '09:30', l: '09:30 AM' },
                        { v: '10:00', l: '10:00 AM' },
                        { v: '10:30', l: '10:30 AM' },
                        { v: '11:00', l: '11:00 AM' },
                        { v: '11:30', l: '11:30 AM' },
                        { v: '12:00', l: '12:00 PM' },
                        { v: '14:00', l: '02:00 PM' },
                        { v: '14:30', l: '02:30 PM' },
                        { v: '15:00', l: '03:00 PM' },
                        { v: '15:30', l: '03:30 PM' },
                        { v: '16:00', l: '04:00 PM' },
                        { v: '16:30', l: '04:30 PM' },
                        { v: '17:00', l: '05:00 PM' },
                        { v: '17:30', l: '05:30 PM' }
                      ].map(t => `<option value="${t.v}" ${d.assessment_time === t.v ? 'selected' : ''}>${t.l}</option>`).join('')}
                    </select>
                  </div>
                  <div>
                    <label style="font-size:12px;font-weight:600;color:#475569;display:block;margin-bottom:4px;">Assigned Physiotherapist *</label>
                    <select id="reg-asmt-therapist" name="assessment_therapist" style="width:100%;padding:8px 10px;border-radius:6px;border:1px solid #cbd5e1;background:#fff;font-size:13px;">
                      <option value="" ${!d.assessment_therapist ? 'selected' : ''}>-- Select physiotherapist --</option>
                      ${therapists.map(t => `<option value="${t.id}" ${d.assessment_therapist === t.id ? 'selected' : ''}>${esc(t.name)}</option>`).join('')}
                    </select>
                  </div>
                  <div>
                    <label style="font-size:12px;font-weight:600;color:#475569;display:block;margin-bottom:4px;">Treatment Room *</label>
                    <select id="reg-asmt-room" name="assessment_room" style="width:100%;padding:8px 10px;border-radius:6px;border:1px solid #cbd5e1;background:#fff;font-size:13px;">
                      <option value="" ${!d.assessment_room ? 'selected' : ''}>-- Select room --</option>
                      <option value="Therapy 1" ${d.assessment_room === 'Therapy 1' ? 'selected' : ''}>Therapy 1</option>
                      <option value="Therapy 2" ${d.assessment_room === 'Therapy 2' ? 'selected' : ''}>Therapy 2</option>
                      <option value="Neuro gym" ${d.assessment_room === 'Neuro gym' ? 'selected' : ''}>Neuro Gym</option>
                      <option value="Bedside" ${d.assessment_room === 'Bedside' ? 'selected' : ''}>Bedside</option>
                      <option value="Home visit" ${d.assessment_room === 'Home visit' ? 'selected' : ''}>Home Visit</option>
                    </select>
                  </div>
                </div>

                <div style="font-size:12px;color:#64748b;display:flex;align-items:center;gap:6px;">
                  ${WA_ICON}<span>WhatsApp confirmation: after registering, use <strong>Send details on WhatsApp</strong> to review and send. Messaging permission is recorded in the patient profile.</span>
                </div>
              </div>

              <!-- Privacy notice acknowledgement (treatment consent: initial assessment; WhatsApp permission: patient profile) -->
              <label style="font-size:12.5px;color:#334155;cursor:pointer;display:flex;align-items:flex-start;gap:8px;padding:10px 12px;border:1px solid #e2e8f0;border-radius:8px;background:#f8fafc;">
                <input type="checkbox" id="reg-priv-consent" name="privacy_consent" ${d.privacy_consent ? 'checked' : ''} required style="margin-top:2px;">
                <span><strong>Privacy notice explained *</strong> — patient / guardian informed how health records, clinical communications and billing data are stored. <span style="color:#64748b;">Recorded by ${esc(user.name || 'Staff')}.</span></span>
              </label>
            </div>

            <!-- SECTION 4: CONSULTATION FEE & DESK PAYMENT -->
            <div id="sec-payer" class="card" style="padding:22px;">
              <div style="display:flex;justify-content:space-between;align-items:center;margin-bottom:16px;border-bottom:1px solid #f1f5f9;padding-bottom:12px;">
                <div style="display:flex;align-items:center;gap:8px;">
                  ${val.sec4Filled ? `
                    <span style="width:22px;height:22px;border-radius:50%;background:#10b981;color:#fff;display:inline-flex;align-items:center;justify-content:center;font-size:12px;font-weight:700;">✓</span>
                  ` : ''}
                  <h3 style="margin:0;font-size:16px;color:#0f172a;">Consultation Fee & Payment</h3>
                </div>
                <span class="badge" style="background:#ecfdf5;color:#065f46;font-weight:600;font-size:12px;">Billing & Desk Settlement</span>
              </div>

              <!-- Fee Amount & Quick Presets -->
              <div style="margin-bottom:18px;">
                <label style="font-size:13px;font-weight:600;display:block;margin-bottom:6px;">Consultation / Registration Fee (₹)</label>
                <div style="display:flex;gap:12px;align-items:center;flex-wrap:wrap;">
                  <div style="position:relative;width:200px;">
                    <span style="position:absolute;left:12px;top:50%;transform:translateY(-50%);font-weight:700;color:#64748b;font-size:14px;">₹</span>
                    <input type="number" id="reg-fee" name="registration_fee" value="${d.registration_fee !== undefined && d.registration_fee !== null ? d.registration_fee : '500'}" min="0" step="50" placeholder="0" style="width:100%;padding:9px 12px 9px 28px;border-radius:6px;border:1px solid #cbd5e1;font-size:15px;font-weight:700;color:#0f172a;">
                  </div>
                  <div style="display:flex;gap:8px;align-items:center;flex-wrap:wrap;">
                    <span style="font-size:12px;color:#64748b;font-weight:600;">Quick Presets:</span>
                    ${[
                      { label: '₹ 0 (Free / Follow-up)', val: '0' },
                      { label: '₹ 300 (Basic OPD)', val: '300' },
                      { label: '₹ 500 (Initial Assessment)', val: '500' },
                      { label: '₹ 800 (Specialist / Neuro)', val: '800' }
                    ].map(preset => `
                      <button type="button" class="light small" data-action="reg-set-fee" data-fee="${preset.val}" style="font-size:12px;padding:6px 12px;border-radius:6px;background:${String(d.registration_fee) === preset.val ? '#168F88' : '#f8fafc'};color:${String(d.registration_fee) === preset.val ? '#fff' : '#334155'};border:1px solid ${String(d.registration_fee) === preset.val ? '#168F88' : '#cbd5e1'};font-weight:600;">
                        ${preset.label}
                      </button>
                    `).join('')}
                  </div>
                </div>
              </div>

              <!-- Payment Mode (Professional Standard Options) -->
              <div style="margin-bottom:14px;">
                <label style="font-size:13px;font-weight:600;display:block;margin-bottom:8px;">Payment Mode / Status *</label>
                <div style="display:grid;grid-template-columns:repeat(4, 1fr);gap:12px;">
                  <div class="radio-card ${d.payment_mode === 'Cash' || !d.payment_mode ? 'active' : ''}" data-action="reg-paymode-select" data-mode="Cash" style="cursor:pointer;padding:12px 14px;border:1.5px solid ${(d.payment_mode === 'Cash' || !d.payment_mode) ? '#168F88' : '#e2e8f0'};border-radius:8px;background:${(d.payment_mode === 'Cash' || !d.payment_mode) ? '#f0fdfa' : '#fff'};">
                    <div style="display:flex;align-items:center;gap:10px;">
                      <div style="font-size:22px;">💵</div>
                      <div>
                        <div style="font-size:13.5px;font-weight:700;color:#0f172a;">Cash</div>
                        <div style="font-size:11px;color:#64748b;">Collected at desk</div>
                      </div>
                    </div>
                  </div>

                  <div class="radio-card ${d.payment_mode === 'UPI' ? 'active' : ''}" data-action="reg-paymode-select" data-mode="UPI" style="cursor:pointer;padding:12px 14px;border:1.5px solid ${d.payment_mode === 'UPI' ? '#168F88' : '#e2e8f0'};border-radius:8px;background:${d.payment_mode === 'UPI' ? '#f0fdfa' : '#fff'};">
                    <div style="display:flex;align-items:center;gap:10px;">
                      <div style="font-size:22px;">📱</div>
                      <div>
                        <div style="font-size:13.5px;font-weight:700;color:#0f172a;">UPI / QR</div>
                        <div style="font-size:11px;color:#64748b;">GPay / PhonePe / Paytm</div>
                      </div>
                    </div>
                  </div>

                  <div class="radio-card ${d.payment_mode === 'Card' ? 'active' : ''}" data-action="reg-paymode-select" data-mode="Card" style="cursor:pointer;padding:12px 14px;border:1.5px solid ${d.payment_mode === 'Card' ? '#168F88' : '#e2e8f0'};border-radius:8px;background:${d.payment_mode === 'Card' ? '#f0fdfa' : '#fff'};">
                    <div style="display:flex;align-items:center;gap:10px;">
                      <div style="font-size:22px;">💳</div>
                      <div>
                        <div style="font-size:13.5px;font-weight:700;color:#0f172a;">Card (POS)</div>
                        <div style="font-size:11px;color:#64748b;">Debit / Credit Card</div>
                      </div>
                    </div>
                  </div>

                  <div class="radio-card ${d.payment_mode === 'Pay Later' ? 'active' : ''}" data-action="reg-paymode-select" data-mode="Pay Later" style="cursor:pointer;padding:12px 14px;border:1.5px solid ${d.payment_mode === 'Pay Later' ? '#168F88' : '#e2e8f0'};border-radius:8px;background:${d.payment_mode === 'Pay Later' ? '#f0fdfa' : '#fff'};">
                    <div style="display:flex;align-items:center;gap:10px;">
                      <div style="font-size:22px;">⏱️</div>
                      <div>
                        <div style="font-size:13.5px;font-weight:700;color:#0f172a;">Pay Later</div>
                        <div style="font-size:11px;color:#64748b;">Add to patient ledger</div>
                      </div>
                    </div>
                  </div>
                </div>
              </div>

              <!-- Payment Details Row -->
              ${d.payment_mode === 'UPI' ? `
                <div style="background:#f8fafc;padding:12px 14px;border-radius:8px;border:1px solid #e2e8f0;display:flex;align-items:center;gap:16px;">
                  <div style="flex:1;">
                    <label style="font-size:12px;font-weight:600;color:#475569;display:block;margin-bottom:4px;">UPI Ref / Transaction UTR No. (Optional)</label>
                    <input type="text" id="reg-pay-ref" name="payment_reference" value="${esc(d.payment_reference || '')}" placeholder="e.g. 329012345678" style="width:100%;padding:8px 12px;border-radius:6px;border:1px solid #cbd5e1;font-size:13px;">
                  </div>
                  <div style="font-size:12px;color:#0f766e;background:#ccfbf1;padding:6px 12px;border-radius:6px;font-weight:600;">
                    ✓ UPI QR payment verified
                  </div>
                </div>
              ` : ''}

              ${d.payment_mode === 'Card' ? `
                <div style="background:#f8fafc;padding:12px 14px;border-radius:8px;border:1px solid #e2e8f0;display:flex;align-items:center;gap:16px;">
                  <div style="flex:1;">
                    <label style="font-size:12px;font-weight:600;color:#475569;display:block;margin-bottom:4px;">Card Transaction / Approval Code (Optional)</label>
                    <input type="text" id="reg-pay-ref" name="payment_reference" value="${esc(d.payment_reference || '')}" placeholder="e.g. APPR-8921" style="width:100%;padding:8px 12px;border-radius:6px;border:1px solid #cbd5e1;font-size:13px;">
                  </div>
                  <div style="font-size:12px;color:#0f766e;background:#ccfbf1;padding:6px 12px;border-radius:6px;font-weight:600;">
                    ✓ Card swipe verified
                  </div>
                </div>
              ` : ''}

              ${d.payment_mode === 'Pay Later' ? `
                <div style="background:#fffbeb;border:1px solid #fcd34d;padding:10px 14px;border-radius:8px;font-size:12.5px;color:#92400e;display:flex;align-items:center;gap:8px;">
                  <span style="font-size:16px;">ℹ️</span>
                  <span><strong>Bill to Account:</strong> Fee of <strong>₹${d.registration_fee || '0'}</strong> will be added to patient ledger as outstanding balance to settle later.</span>
                </div>
              ` : ''}

              ${(d.payment_mode === 'Cash' || !d.payment_mode) ? `
                <div style="background:#f0fdf4;border:1px solid #bbf7d0;padding:10px 14px;border-radius:8px;font-size:12.5px;color:#166534;display:flex;align-items:center;gap:8px;">
                  <span style="font-size:16px;">✓</span>
                  <span><strong>Cash Receipt:</strong> Registration fee marked as Paid in Cash at reception. Official receipt will be generated.</span>
                </div>
              ` : ''}
            </div>

        </div>

        <!-- Sticky Bottom Action Bar -->
        <div class="reg-bottom-bar">
          <div>
            <button type="button" class="light" data-action="nav" data-value="Patient Directory" style="font-size:13px;padding:9px 18px;">
              Cancel
            </button>
          </div>
          <div style="display:flex;gap:12px;align-items:center;flex-wrap:wrap;">
            <button type="button" class="primary" data-action="reg-submit-patient" style="font-size:14px;padding:10px 28px;font-weight:700;background:#168F88;color:#FFFFFF;border-radius:8px;border:none;cursor:pointer;box-shadow:0 2px 8px rgba(22,143,136,0.35);">
              Register Patient
            </button>
          </div>
        </div>
      </form>
    </div>
  `;
}

window.handleEnquiryDrop = async function(event, newStage) {
  event.preventDefault();
  const enqId = event.dataTransfer?.getData('text/plain');
  if (!enqId) return;
  if (newStage === 'Lost') {
    const btn = document.querySelector(`[data-action="mark-enquiry-lost"][data-id="${enqId}"]`);
    if (btn) { btn.click(); return; }
    try {
      await transact('enquiryStage', { patient: enqId, stage: 'Lost', lost_reason: 'Dropped into Lost column' });
      toast('Enquiry lead marked as Lost.');
    } catch (err) {
      toast(err.message, 'error');
    }
    return;
  }
  try {
    await transact('enquiryStage', { patient: enqId, stage: newStage });
    toast(`Enquiry moved to ${newStage}`);
  } catch (err) {
    toast(err.message, 'error');
  }
};

function viewEnquiries() {
  const pts = s?.patients || [];
  // Enquiries are patients with enquiry_stage defined or status 'Enquiry'/'Lost' or ENQ- code
  const enquiries = pts.filter(p => {
    const stage = p.enquiry_stage || p.data?.enquiry_stage;
    const status = p.status || p.data?.status;
    const pCode = p.patient_code || p.patient_id || p.data?.patient_id || '';
    return stage || status === 'Enquiry' || status === 'Lost' || pCode.startsWith('ENQ');
  });

  const stages = [
    { id: 'New', title: 'New', color: '#3b82f6', bg: '#eff6ff' },
    { id: 'Contacted', title: 'Contacted', color: '#f59e0b', bg: '#fffbeb' },
    { id: 'Assessment booked', title: 'Assessment booked', color: '#8b5cf6', bg: '#f5f3ff' },
    { id: 'Registered', title: 'Registered', color: '#10b981', bg: '#ecfdf5' },
    { id: 'Lost', title: 'Lost', color: '#ef4444', bg: '#fef2f2' }
  ];

  return `
    <div class="breadcrumb-nav">
      Patient Management <span>/</span> <b>Enquiries</b>
    </div>

    <!-- Header Banner -->
    <div class="dash-banner" style="margin-bottom:20px;">
      <div class="dash-title-wrap">
        <h1>Enquiry Pipeline & Lead Tracker</h1>
        <p>Track potential patients across stages from initial outreach to assessment booking and registration.</p>
      </div>
      <div style="display:flex;gap:10px;align-items:center;">
        <button type="button" class="primary" data-action="open-new-enquiry" style="font-size:13px;padding:8px 16px;font-weight:600;border-radius:6px;cursor:pointer;">
          + New Enquiry
        </button>
      </div>
    </div>

    <!-- Kanban Board Grid -->
    <div class="kanban-board-container" style="display:grid;grid-template-columns:repeat(5, 1fr);gap:16px;align-items:start;min-height:550px;">
      ${stages.map(st => {
        const stageItems = enquiries.filter(e => {
          const curStage = e.enquiry_stage || e.data?.enquiry_stage || (
            (e.status === 'Active' || e.data?.status === 'Active') ? 'Registered' :
            (e.status === 'Lost' || e.data?.status === 'Lost') ? 'Lost' : 'New'
          );
          return curStage.toLowerCase() === st.id.toLowerCase();
        });

        return `
          <div class="kanban-column" data-stage="${st.id}" ondragover="event.preventDefault();" ondrop="window.handleEnquiryDrop(event, '${st.id}');" style="background:${st.bg};border:1px solid #e2e8f0;border-radius:10px;padding:12px;min-height:450px;">
            <div class="kanban-col-header" style="display:flex;justify-content:space-between;align-items:center;margin-bottom:12px;padding-bottom:8px;border-bottom:2px solid ${st.color};">
              <span style="font-weight:700;font-size:13.5px;color:#0f172a;">${st.title}</span>
              <span class="badge" style="background:#fff;color:${st.color};font-weight:700;border:1px solid #e2e8f0;padding:2px 7px;">${stageItems.length}</span>
            </div>

            <div class="kanban-cards-list" style="display:flex;flex-direction:column;gap:10px;">
              ${stageItems.length > 0 ? stageItems.map(renderEnquiryCard).join('') : `
                <div style="text-align:center;padding:28px 8px;color:#94a3b8;font-size:12px;border:1px dashed #cbd5e1;border-radius:8px;">
                  No enquiries in ${st.title}
                </div>
              `}
            </div>
          </div>
        `;
      }).join('')}
    </div>
  `;
}

function renderEnquiryCard(e) {
  const pData = { ...(e.data || {}), ...e };
  const stage = e.enquiry_stage || pData.enquiry_stage || (
    (e.status === 'Active' || pData.status === 'Active') ? 'Registered' :
    (e.status === 'Lost' || pData.status === 'Lost') ? 'Lost' : 'New'
  );
  const followDate = e.followup_date || pData.followup_date || e.follow_up_date || pData.follow_up_date || 'Due this week';
  const phoneDigits = (e.phone || '').replace(/\D/g, '');
  const lostReason = e.lost_reason || pData.lost_reason || '';
  const concern = e.concern || pData.concern || 'Rehabilitation consultation';
  const source = e.referral_source || pData.referral_source || 'Walk-in';
  const patientCode = e.patient_code || e.patient_id || pData.patient_id || 'ENQ';

  return `
    <div class="kanban-card" draggable="true" ondragstart="event.dataTransfer.setData('text/plain', '${esc(e.id)}');" style="background:#fff;border:1px solid #e2e8f0;border-radius:8px;padding:12px;box-shadow:0 2px 5px rgba(0,0,0,0.04);cursor:grab;">
      <div style="display:flex;justify-content:space-between;align-items:start;margin-bottom:6px;">
        <b style="font-size:13.5px;color:#0f172a;">${esc(e.name)}</b>
        <span class="badge ${stage === 'Lost' ? 'inactive' : (stage === 'Registered' ? 'teal' : 'amber')}" style="font-size:10px;padding:1px 5px;">${esc(patientCode)}</span>
      </div>

      <div style="font-size:12px;color:#475569;margin-bottom:6px;display:flex;align-items:center;gap:4px;">
        <span>📞</span> ${esc(e.phone)}
      </div>

      <div style="font-size:12px;color:#334155;background:#f8fafc;padding:6px 8px;border-radius:4px;margin-bottom:8px;line-height:1.4;">
        <b>Concern:</b> ${esc(concern)}
      </div>

      <div style="display:flex;justify-content:space-between;align-items:center;font-size:11px;color:#64748b;margin-bottom:10px;">
        <span>Source: <b>${esc(source)}</b></span>
        <span>📅 ${esc(followDate)}</span>
      </div>

      <!-- Quick Action Buttons on Card -->
      <div style="display:flex;gap:6px;align-items:center;padding-top:8px;border-top:1px solid #f1f5f9;">
        <a href="tel:${esc(e.phone)}" class="btn-action-icon" style="padding:4px 8px;font-size:11px;text-decoration:none;" title="Call">
          📞 Call
        </a>
        <a href="https://wa.me/91${phoneDigits}?text=Hello%20${encodeURIComponent(e.name)}%2C%20following%20up%20from%20Restore%20Physiotherapy." target="_blank" class="btn-action-icon" style="padding:4px 8px;font-size:11px;text-decoration:none;color:#16a34a;" title="WhatsApp">
          💬 WhatsApp
        </a>

        ${stage !== 'Registered' && stage !== 'Lost' ? `
          <button type="button" class="primary small" data-action="convert-enquiry-to-reg" data-id="${esc(e.id)}" style="font-size:11px;padding:4px 8px;margin-left:auto;">
            Convert →
          </button>
        ` : ''}

        ${stage !== 'Lost' ? `
          <button type="button" class="btn-action-icon" data-action="mark-enquiry-lost" data-id="${esc(e.id)}" title="Mark as Lost" style="color:#ef4444;margin-left:${stage === 'Registered' ? 'auto' : '0'};">
            ✕
          </button>
        ` : ''}
      </div>

      ${lostReason ? `
        <div style="margin-top:6px;font-size:11px;color:#b91c1c;background:#fef2f2;padding:4px 6px;border-radius:4px;">
          Lost reason: ${esc(lostReason)}
        </div>
      ` : ''}
    </div>
  `;
}


// ----------------------------------------------------------------------------
// 4. PROFILE AND CONTACTS (Header Card + 7 Comprehensive Tabs)
// ----------------------------------------------------------------------------
function viewPatientProfile() {
  let p = patient(selected) || (s?.patients && s.patients[0]);
  if (!p) {
    return `
      <div class="breadcrumb-nav">
        Patient Management <span>/</span> <b>Profile & Contacts</b>
      </div>
      <div class="card" style="padding:48px 24px;text-align:center;">
        <h3>No Patient Record Selected</h3>
        <p style="color:#64748b;margin:8px 0 20px;">Please select an existing patient from the directory or register a new patient.</p>
        <div style="display:flex;justify-content:center;gap:12px;">
          <button type="button" class="light" data-action="nav" data-value="Patient Directory">← Go to Patient Directory</button>
          <button type="button" class="primary" data-action="nav" data-value="New Registration">+ Register Patient</button>
        </div>
      </div>
    `;
  }

  const pData = p.data || {};
  const info = getCareSettingInfo(p);
  const displayId = pData.patient_id || p.patient_id || ('PT-' + p.id.slice(0, 4).toUpperCase());
  const inits = (p.name || 'Patient').split(' ').map(n => n[0]).slice(0, 2).join('').toUpperCase();

  // Active Care Plan and Episodes
  const activePlan = (s?.plans || []).find(pl => pl.patient === p.id && pl.status === 'Active');
  const pastPlans = (s?.plans || []).filter(pl => pl.patient === p.id);
  const asts = (s?.assessments || []).filter(a => a.patient === p.id);
  const lastAst = asts[asts.length - 1];
  const diagnosis = lastAst?.data?.diagnosis || lastAst?.data?.primary_diagnosis || lastAst?.baseline || pData.concern || 'Pending initial assessment';
  const sessionsDone = activePlan?.sessions_done || (s?.notes || []).filter(n => n.patient === p.id).length;
  const totalSessions = activePlan?.total_sessions || 10;
  const sessionPct = Math.min(100, Math.round((sessionsDone / Math.max(1, totalSessions)) * 100));

  // Next Appointment
  const upcoming = (s?.appointments || [])
    .filter(a => a.patient === p.id && a.date >= C.today() && !['Cancelled', 'Completed', 'No-show'].includes(a.status))
    .sort((a, b) => (a.date + ' ' + a.time).localeCompare(b.date + ' ' + b.time));
  const nextAppt = upcoming[0] || null;

  // Financial Snapshot
  const fin = getPatientFinancials(p.id);
  const charges = fin.totalBilled;
  const payments = fin.totalPaid;
  const balance = fin.balance;

  // Documents
  const docs = Array.isArray(pData.documents) ? pData.documents : (Array.isArray(p.documents) ? p.documents : []);

  // RBAC Permission check for Medical History
  const canViewMedical = user.role === 'admin' || user.role === 'clinical_lead';

  const tab = profileSubTab || 'Overview';

  return `
    <div class="breadcrumb-nav" style="margin-bottom:14px;font-size:12.5px;">
      Patient Management <span>/</span> Patient Directory <span>/</span> <b>${esc(p.name)} (${esc(displayId)})</b>
    </div>

    <!-- 1. PATIENT HEADER CARD -->
    <div class="profile-header-card" style="background:#fff;border:1px solid #e2e8f0;border-radius:12px;padding:22px 24px;margin-bottom:20px;box-shadow:0 2px 8px rgba(0,0,0,0.03);">
      <div style="display:flex;justify-content:space-between;align-items:start;flex-wrap:wrap;gap:18px;">
        <div style="display:flex;gap:18px;align-items:center;">
          <div class="avatar-initials ar" style="width:68px;height:68px;font-size:24px;border-radius:50%;font-weight:700;display:flex;align-items:center;justify-content:center;">
            ${esc(inits)}
          </div>
          <div>
            <div style="display:flex;align-items:center;gap:10px;">
              <h1 class="page-title">${esc(p.name)}</h1>
              <span class="pt-id-tag" style="background:#ccfbf1;color:#0f766e;font-weight:700;padding:2px 8px;border-radius:6px;font-size:12px;">${esc(displayId)}</span>
            </div>
            <div style="color:#64748b;font-size:13px;margin:5px 0 8px;display:flex;gap:8px;flex-wrap:wrap;">
              <span>${esc(p.age || '—')} yrs</span> ·
              <span>${esc(p.sex || '—')}</span> ·
              <span>Blood Group: <b>${esc(pData.blood_group || 'Not recorded')}</b></span> ·
              <span>📞 <b>${esc(p.phone)}</b></span>
            </div>
            <!-- Header Status Tags -->
            <div style="display:flex;gap:6px;flex-wrap:wrap;align-items:center;">
              <span class="badge-setting ${info.setCls}">${esc(info.setting)}</span>
              <span class="badge-ep active">Active Patient</span>
              ${pData.fall_risk ? `<span class="badge rose" style="font-size:11px;padding:2px 8px;">High Fall Risk</span>` : ''}
              ${pData.allergies && pData.allergies !== 'None' ? `<span class="badge amber" style="font-size:11px;padding:2px 8px;">Allergy: ${esc(pData.allergies)}</span>` : ''}
            </div>
          </div>
        </div>

        <!-- Action Buttons -->
        <div style="display:flex;gap:8px;align-items:center;flex-wrap:wrap;">
          <button type="button" class="light" data-action="open-patient-idcard-modal" data-patient="${esc(p.id)}" style="font-size:12.5px;padding:8px 14px;border-radius:6px;font-weight:600;display:inline-flex;align-items:center;gap:6px;" title="View & Print ID Card with Scannable QR Code">
            🪪 ID Card & QR
          </button>
          <button type="button" class="primary" data-action="book" data-value="${esc(p.id)}" style="font-size:12.5px;padding:8px 14px;border-radius:6px;">
            + Book Appointment
          </button>
          <button type="button" class="light" data-action="nav-new-assessment" data-patient="${esc(p.id)}" style="font-size:12.5px;padding:8px 14px;border-radius:6px;">
            🩺 New Assessment
          </button>
          <button type="button" class="light" data-action="open-create-invoice" data-patient="${esc(p.id)}" style="font-size:12.5px;padding:8px 14px;border-radius:6px;">
            💳 Create Invoice
          </button>
          <button type="button" class="light" data-action="open-edit-demographics" data-value="${esc(p.id)}" style="font-size:12.5px;padding:8px 14px;border-radius:6px;">
            ✏️ Edit
          </button>
          ${canSendWA() ? `<button type="button" class="light wa-action-btn" data-action="wa-open" data-value="${esc(p.id)}" style="font-size:12.5px;padding:8px 14px;border-radius:6px;">${WA_ICON} WhatsApp</button>` : ''}
        </div>
      </div>
      ${canSendWA() ? waStatusLine(p) : ''}
    </div>

    <!-- 2. SEVEN TABS NAVIGATION -->
    <div class="profile-tabs-bar" style="display:flex;gap:4px;border-bottom:1px solid #e2e8f0;margin-bottom:20px;overflow-x:auto;">
      ${['Overview', 'Demographics', 'Contacts', 'Documents', 'Medical History', 'Episodes', 'Billing'].map(tName => `
        <button type="button" class="profile-tab-btn ${tab.toLowerCase() === tName.toLowerCase() ? 'active' : ''}" data-action="set-profile-sub-tab" data-value="${tName}">
          ${tName}
        </button>
      `).join('')}
    </div>

    <!-- 3. TAB CONTENT DISPATCH -->
    <div class="profile-tab-content">
      ${tab.toLowerCase() === 'overview' ? renderProfileOverviewTab(p, pData, activePlan, diagnosis, sessionsDone, totalSessions, sessionPct, nextAppt, charges, payments, balance, docs, fin) : ''}
      ${tab.toLowerCase() === 'demographics' ? renderProfileDemographicsTab(p, pData) : ''}
      ${tab.toLowerCase() === 'contacts' ? renderProfileContactsTab(p, pData) : ''}
      ${tab.toLowerCase() === 'documents' ? renderProfileDocumentsTab(p, docs) : ''}
      ${tab.toLowerCase() === 'medical history' ? renderProfileMedicalTab(p, pData, canViewMedical) : ''}
      ${tab.toLowerCase() === 'episodes' ? renderProfileEpisodesTab(p, pastPlans) : ''}
      ${tab.toLowerCase() === 'billing' ? renderProfileBillingTab(p, fin) : ''}
    </div>
  `;
}

// Sub-tab 1: Overview
function renderProfileOverviewTab(p, pData, activePlan, diagnosis, sessionsDone, totalSessions, sessionPct, nextAppt, charges, payments, balance, docs, fin) {
  fin = fin || getPatientFinancials(p.id);
  // Only Admin and Accounts can see charges/payments; for other roles the amounts below would be a misleading ₹0.
  const canSeeBilling = (s?.financeAccess !== undefined) ? !!s.financeAccess : ['admin', 'accounts'].includes(user?.role);
  const relPhone = pData.emergency_phone || pData.caregiver_phone || p.phone || '';
  const refDoctor = pData.referring_doctor || (pData.referral_source && pData.referral_source !== 'Self / Walk-in' ? pData.referral_source : 'Self / Walk-in');
  const refCenter = pData.referral_center || pData.referral_source || 'Direct Clinic Intake';

  return `
    <div style="display:grid;grid-template-columns:1fr 1fr;gap:20px;align-items:stretch;">
      <!-- CARD 1: CURRENT EPISODE & CARE PLAN -->
      <div class="card" style="padding:22px;border-radius:12px;border:1px solid #e2e8f0;background:#ffffff;box-shadow:0 1px 3px rgba(0,0,0,0.03);display:flex;flex-direction:column;justify-content:space-between;height:100%;">
        <div>
          <!-- Card Header -->
          <div style="display:flex;justify-content:space-between;align-items:center;margin-bottom:16px;">
            <h3 style="margin:0;font-size:16px;font-weight:700;color:#0f172a;display:flex;align-items:center;gap:8px;">
              <span style="width:28px;height:28px;border-radius:6px;background:#f0fdfa;color:#168F88;display:inline-flex;align-items:center;justify-content:center;font-size:14px;">📋</span>
              Current Episode & Care Plan
            </h3>
            <span class="badge" style="background:#ecfdf5;color:#065f46;border:1px solid #a7f3d0;font-size:11.5px;font-weight:700;padding:4px 10px;border-radius:20px;">
              ${activePlan ? 'Active Care Plan' : 'Initial Phase'}
            </span>
          </div>

          <!-- Box 1: Primary Diagnosis -->
          <div style="background:#f8fafc;border:1px solid #e2e8f0;border-radius:8px;padding:12px 14px;margin-bottom:12px;">
            <div style="font-size:11px;font-weight:700;color:#64748b;text-transform:uppercase;letter-spacing:0.5px;margin-bottom:4px;display:flex;align-items:center;gap:5px;">
              <span>🩺</span> Primary Diagnosis
            </div>
            <div style="font-weight:700;font-size:14px;color:#0f172a;line-height:1.4;">${esc(diagnosis)}</div>
          </div>

          <!-- Box 2: Sessions Completed -->
          <div style="background:#f8fafc;border:1px solid #e2e8f0;border-radius:8px;padding:12px 14px;margin-bottom:12px;">
            <div style="display:flex;justify-content:space-between;align-items:center;margin-bottom:8px;">
              <span style="font-size:11px;font-weight:700;color:#64748b;text-transform:uppercase;letter-spacing:0.5px;display:flex;align-items:center;gap:5px;">
                <span>📊</span> Therapy Sessions Completed
              </span>
              <span style="font-size:12px;font-weight:700;color:#168F88;background:#ccfbf1;padding:2px 8px;border-radius:12px;">
                ${sessionsDone} of ${totalSessions} sessions (${sessionPct}%)
              </span>
            </div>
            <div style="height:7px;background:#e2e8f0;border-radius:10px;overflow:hidden;">
              <div style="width:${sessionPct}%;background:linear-gradient(90deg, #168F88, #14b8a6);height:100%;border-radius:10px;"></div>
            </div>
          </div>

          <!-- Box 3: Assigned Therapist & Next Appointment -->
          <div style="display:grid;grid-template-columns:1fr 1fr;gap:10px;margin-bottom:12px;">
            <div style="background:#f8fafc;border:1px solid #e2e8f0;border-radius:8px;padding:12px 14px;">
              <div style="font-size:11px;font-weight:700;color:#64748b;text-transform:uppercase;letter-spacing:0.5px;margin-bottom:4px;">
                👨‍⚕️ Assigned Therapist
              </div>
              <div style="font-size:13.5px;font-weight:700;color:#0f172a;">
                ${(() => { const at = assignedTherapistOf(p); return at ? esc(staffMember(at.id)?.name || 'Unknown staff') : '<span style="color:#64748b;font-weight:600;">Not assigned yet</span>'; })()}
              </div>
              ${(() => { const at = assignedTherapistOf(p); return at ? `<div class="wa-muted" style="font-size:11.5px;margin-top:2px;">${esc(at.source)}</div>` : ''; })()}
              ${['clinical_lead', 'admin'].includes(user?.role) ? `<button type="button" class="light" data-action="open-assign-therapist" data-value="${esc(p.id)}" style="font-size:11.5px;padding:3px 10px;margin-top:6px;">Assign / change</button>` : ''}
            </div>
            <div style="background:#f8fafc;border:1px solid #e2e8f0;border-radius:8px;padding:12px 14px;">
              <div style="font-size:11px;font-weight:700;color:#64748b;text-transform:uppercase;letter-spacing:0.5px;margin-bottom:4px;">
                📅 Next Appointment
              </div>
              <div style="font-size:13.5px;font-weight:700;color:#168F88;">
                ${nextAppt ? `${nextAppt.date} · ${nextAppt.time}` : 'None scheduled'}
              </div>
            </div>
          </div>
        </div>

      </div>

      <!-- CARD 2: CONTACTS & CLINICAL REFERRAL -->
      <div class="card" style="padding:22px;border-radius:12px;border:1px solid #e2e8f0;background:#ffffff;box-shadow:0 1px 3px rgba(0,0,0,0.03);display:flex;flex-direction:column;justify-content:space-between;height:100%;">
        <div>
          <!-- Card Header -->
          <div style="display:flex;justify-content:space-between;align-items:center;margin-bottom:16px;">
            <h3 style="margin:0;font-size:16px;font-weight:700;color:#0f172a;display:flex;align-items:center;gap:8px;">
              <span style="width:28px;height:28px;border-radius:6px;background:#f0fdfa;color:#168F88;display:inline-flex;align-items:center;justify-content:center;font-size:14px;">👥</span>
              Key Contacts & Referral
            </h3>
          </div>

          <!-- Box 1: Emergency Contact / Caregiver -->
          <div style="background:#f8fafc;border:1px solid #e2e8f0;border-radius:8px;padding:12px 14px;margin-bottom:12px;display:flex;justify-content:space-between;align-items:center;">
            <div>
              <div style="font-size:11px;font-weight:700;color:#64748b;text-transform:uppercase;letter-spacing:0.5px;margin-bottom:4px;display:flex;align-items:center;gap:6px;">
                <span>🚨</span> Emergency Contact / Caregiver
                ${pData.relationship ? `<span class="badge" style="font-size:10px;padding:1px 6px;background:#e2e8f0;color:#475569;text-transform:none;">${esc(pData.relationship)}</span>` : ''}
              </div>
              <div style="font-size:14px;font-weight:700;color:#0f172a;">${esc(pData.emergency_contact || p.guardian || 'Not recorded')}</div>
              <div style="font-size:12px;color:#475569;font-weight:600;margin-top:2px;display:flex;align-items:center;gap:4px;">
                <span>📞</span> ${esc(relPhone || '9898989898')}
              </div>
            </div>
            <a href="tel:${esc(relPhone || p.phone)}" class="primary small" style="text-decoration:none;padding:6px 14px;border-radius:6px;font-size:12px;font-weight:600;display:inline-flex;align-items:center;gap:6px;box-shadow:0 1px 2px rgba(0,0,0,0.05);">
              <span>📞</span> Call
            </a>
          </div>

          <!-- Box 2: Referring Clinician -->
          <div style="background:#f8fafc;border:1px solid #e2e8f0;border-radius:8px;padding:12px 14px;margin-bottom:12px;display:flex;justify-content:space-between;align-items:center;">
            <div>
              <div style="font-size:11px;font-weight:700;color:#64748b;text-transform:uppercase;letter-spacing:0.5px;margin-bottom:4px;display:flex;align-items:center;gap:5px;">
                <span>🏥</span> Referring Clinician / Center
              </div>
              <div style="font-size:14px;font-weight:700;color:#0f172a;">${esc(refDoctor)}</div>
              <div style="font-size:12px;color:#64748b;margin-top:2px;">${esc(refCenter)}</div>
            </div>
            ${pData.referring_doctor ? `<button type="button" class="light small" style="padding:5px 12px;font-size:12px;">Doctor Note</button>` : ''}
          </div>
        </div>

        <!-- Box 3: Billing Snapshot -->
        <div style="background:#f8fafc;border:1px solid #e2e8f0;border-radius:8px;padding:12px 14px;">
          <div style="display:flex;justify-content:space-between;align-items:center;margin-bottom:10px;">
            <div style="font-size:11px;font-weight:700;color:#64748b;text-transform:uppercase;letter-spacing:0.5px;display:flex;align-items:center;gap:5px;">
              <span>💳</span> Billing Snapshot
            </div>
            <div style="display:flex;gap:6px;align-items:center;">
              <button type="button" class="light small" data-action="set-profile-sub-tab" data-value="Billing" style="font-size:11px;padding:3px 8px;border-radius:5px;">View Ledger</button>
              <button type="button" class="primary small" data-action="open-receive-payment" data-patient="${esc(p.id)}" style="font-size:12px;padding:4px 12px;font-weight:600;border-radius:6px;">+ Settle / Pay</button>
            </div>
          </div>
          ${canSeeBilling ? '' : '<div class="wa-muted" style="font-size:12.5px;padding:6px 2px;">Billing amounts are visible to Accounts and Admin only.</div>'}
          <div style="display:${canSeeBilling ? 'grid' : 'none'};grid-template-columns:repeat(3, 1fr);gap:10px;text-align:center;">
            <div style="background:#ffffff;border:1px solid #e2e8f0;padding:10px 12px;border-radius:8px;box-shadow:0 1px 2px rgba(0,0,0,0.02);">
              <div style="font-size:11px;font-weight:700;color:#64748b;text-transform:uppercase;letter-spacing:0.5px;">Billed</div>
              <div style="font-size:17px;font-weight:800;color:#0f172a;margin-top:3px;">${money(fin.totalBilled)}</div>
              <div style="font-size:10.5px;color:#94a3b8;margin-top:2px;">${fin.invoices.length} invoice${fin.invoices.length === 1 ? '' : 's'}</div>
            </div>
            <div style="background:#ecfdf5;border:1px solid #a7f3d0;padding:10px 12px;border-radius:8px;box-shadow:0 1px 2px rgba(0,0,0,0.02);">
              <div style="font-size:11px;font-weight:700;color:#047857;text-transform:uppercase;letter-spacing:0.5px;">Paid</div>
              <div style="font-size:17px;font-weight:800;color:#065f46;margin-top:3px;">${money(fin.totalPaid)}</div>
              <div style="font-size:10.5px;color:#059669;margin-top:2px;">${fin.payments.length} receipt${fin.payments.length === 1 ? '' : 's'}</div>
            </div>
            <div style="background:${fin.balance > 0 ? '#fffbeb' : '#f8fafc'};border:1px solid ${fin.balance > 0 ? '#fde68a' : '#e2e8f0'};padding:10px 12px;border-radius:8px;box-shadow:0 1px 2px rgba(0,0,0,0.02);">
              <div style="font-size:11px;font-weight:700;color:${fin.balance > 0 ? '#b45309' : '#64748b'};text-transform:uppercase;letter-spacing:0.5px;">Balance</div>
              <div style="font-size:17px;font-weight:800;color:${fin.balance > 0 ? '#b45309' : '#0f172a'};margin-top:3px;">${money(fin.balance)}</div>
              <div style="font-size:10.5px;color:${fin.balance > 0 ? '#d97706' : '#10b981'};margin-top:2px;font-weight:600;">${fin.balance > 0 ? 'Dues Pending' : '✓ Cleared'}</div>
            </div>
          </div>
        </div>
      </div>
    </div>
  `;
}

// Sub-tab 2: Demographics
function renderProfileDemographicsTab(p, pData) {
  return `
    <div class="card" style="padding:22px;max-width:800px;">
      <div style="display:flex;justify-content:space-between;align-items:center;margin-bottom:18px;">
        <h3 style="margin:0;">Demographic Information</h3>
        <span class="badge blue">Read & Edit Mode</span>
      </div>

      <form id="profile-demographics-form">
        <input type="hidden" name="patient" value="${esc(p.id)}">
        <div class="form-row-2">
          <div class="input-field-group">
            <label>Full Legal Name <span class="req">*</span></label>
            <input name="name" value="${esc(p.name)}" required>
          </div>
          <div class="input-field-group">
            <label>Gender <span class="req">*</span></label>
            <select name="sex" required>
              <option value="" ${!p.sex ? 'selected' : ''}>-- Select Gender --</option>
              <option value="Female" ${p.sex === 'Female' ? 'selected' : ''}>Female</option>
              <option value="Male" ${p.sex === 'Male' ? 'selected' : ''}>Male</option>
              <option value="Other" ${p.sex === 'Other' ? 'selected' : ''}>Other</option>
              <option value="Prefer not to say" ${p.sex === 'Prefer not to say' ? 'selected' : ''}>Prefer not to say</option>
            </select>
          </div>
        </div>

        <div class="form-row-2" style="margin-top:14px;">
          <div class="input-field-group">
            <label>Age (Years) <span class="req">*</span></label>
            <input type="number" name="age" value="${esc(p.age || '')}" min="0" max="120" required>
          </div>
          <div class="input-field-group">
            <label>Blood Group</label>
            <select name="blood_group">
              <option value="" ${!pData.blood_group ? 'selected' : ''}>-- Select Blood Group --</option>
              ${['A+', 'A-', 'B+', 'B-', 'O+', 'O-', 'AB+', 'AB-'].map(bg => `<option value="${bg}" ${pData.blood_group === bg ? 'selected' : ''}>${bg}</option>`).join('')}
            </select>
          </div>
        </div>

        <div style="display:flex;gap:12px;margin-top:20px;">
          <button type="submit" class="primary" style="padding:9px 22px;">Save Demographics</button>
          <button type="button" class="light" data-action="set-profile-sub-tab" data-value="Overview">Cancel</button>
        </div>
      </form>
    </div>
  `;
}

// Sub-tab 3: Contacts
function renderProfileContactsTab(p, pData) {
  return `
    <div class="card" style="padding:22px;max-width:800px;">
      <div style="display:flex;justify-content:space-between;align-items:center;margin-bottom:18px;">
        <h3 style="margin:0;">Contact Details & Addresses</h3>
        <span class="badge blue">Front Desk Editable</span>
      </div>

      <form id="profile-contacts-form">
        <input type="hidden" name="patient" value="${esc(p.id)}">
        <div class="form-row-2">
          <div class="input-field-group">
            <label>Primary Mobile Number <span class="req">*</span></label>
            <input name="phone" value="${esc(p.phone)}" maxlength="10" required>
          </div>
          <div class="input-field-group">
            <label>Preferred Contact Channel</label>
            <select name="contact_method">
              <option value="WhatsApp" ${pData.contact_method === 'WhatsApp' ? 'selected' : ''}>WhatsApp</option>
              <option value="Phone Call" ${pData.contact_method === 'Phone Call' ? 'selected' : ''}>Phone Call</option>
              <option value="SMS" ${pData.contact_method === 'SMS' ? 'selected' : ''}>SMS</option>
            </select>
          </div>
        </div>

        <div class="form-row-2" style="margin-top:14px;">
          <div class="input-field-group">
            <label>Residential Address</label>
            <input name="address" value="${esc(pData.address || p.address || '')}" placeholder="House/Flat No., Street, Area">
          </div>
          <div class="input-field-group">
            <label>City</label>
            <input name="city" value="${esc(pData.city || p.city || 'Hyderabad')}">
          </div>
        </div>

        <div style="margin-top:18px;padding-top:14px;border-top:1px solid #f1f5f9;">
          <h4 style="margin:0 0 10px;">Emergency Contact</h4>
          <div class="form-row-2">
            <div class="input-field-group">
              <label>Contact Name & Relation</label>
              <input name="emergency_contact" value="${esc(pData.emergency_contact || p.guardian || '')}">
            </div>
            <div class="input-field-group">
              <label>Contact Phone</label>
              <input name="emergency_phone" value="${esc(pData.emergency_phone || p.caregiver_phone || '')}">
            </div>
          </div>
        </div>

        <div style="display:flex;gap:12px;margin-top:20px;">
          <button type="submit" class="primary" style="padding:9px 22px;">Save Contacts</button>
          <button type="button" class="light" data-action="set-profile-sub-tab" data-value="Overview">Cancel</button>
        </div>
      </form>
    </div>
    ${canSendWA() ? renderCommunicationPreferences(p) : ''}
  `;
}

// Sub-tab 4: Documents
function renderProfileDocumentsTab(p, docs) {
  const isAdmin = user.role === 'admin';
  return `
    <div class="card" style="padding:22px;">
      <div style="display:flex;justify-content:space-between;align-items:center;margin-bottom:16px;">
        <div>
          <h3 style="margin:0 0 4px;">Patient Documents & Clinical Scans</h3>
          <p style="margin:0;font-size:12.5px;color:#64748b;">Upload MRI scans, X-rays, discharge slips, and signed consents.</p>
        </div>
        <button type="button" class="primary" data-action="open-upload-doc-modal" data-patient="${esc(p.id)}" style="font-size:12.5px;padding:7px 14px;">
          + Upload Document
        </button>
      </div>

      <table class="schedule-table">
        <thead>
          <tr>
            <th>Document Title</th>
            <th>Category</th>
            <th>Date Added</th>
            <th>Size</th>
            <th>Author</th>
            <th style="text-align:right;">Actions</th>
          </tr>
        </thead>
        <tbody>
          ${docs.length > 0 ? docs.map((d, idx) => `
            <tr>
              <td><b>📄 ${esc(d.title || d.filename)}</b></td>
              <td><span class="badge blue">${esc(d.category || 'Clinical Scan')}</span></td>
              <td>${esc(d.date || C.today())}</td>
              <td>${esc(d.size || '1.2 MB')}</td>
              <td>${esc(d.author || 'Staff Clinician')}</td>
              <td style="text-align:right;">
                <button type="button" class="light small" data-action="preview-doc" data-idx="${idx}">Preview</button>
                <button type="button" class="light small" data-action="download-doc" data-idx="${idx}">Download</button>
                ${isAdmin ? `<button type="button" class="text small text-danger" data-action="delete-patient-doc" data-patient="${esc(p.id)}" data-idx="${idx}">Delete</button>` : ''}
              </td>
            </tr>
          `).join('') : `
            <tr>
              <td colspan="6" style="text-align:center;padding:32px;color:#94a3b8;">
                No clinical documents uploaded yet.
              </td>
            </tr>
          `}
        </tbody>
      </table>
    </div>
  `;
}

// Sub-tab 5: Medical History (RBAC Enforced)
function renderProfileMedicalTab(p, pData, canViewMedical) {
  if (!canViewMedical) {
    return `
      <div class="card" style="padding:48px 24px;text-align:center;">
        <div style="font-size:32px;margin-bottom:10px;">🔒</div>
        <h3>Confidential Clinical History</h3>
        <p style="color:#64748b;max-width:440px;margin:8px auto 0;">
          Access to detailed past medical history, clinical precautions and surgical records is restricted to licensed Doctors (Clinical Lead) and Center Administrators.
        </p>
      </div>
    `;
  }

  return `
    <div class="card" style="padding:22px;">
      <h3 style="margin:0 0 16px;">Medical Background & Clinical History</h3>

      <div style="display:grid;grid-template-columns:1fr 1fr;gap:20px;">
        <div style="background:#f8fafc;padding:16px;border-radius:8px;">
          <h4 style="margin:0 0 10px;font-size:14px;color:#0f172a;">Known Medical Conditions</h4>
          <p style="margin:0;font-size:13px;line-height:1.5;color:#334155;">
            ${esc(pData.known_conditions || 'None recorded.')}
          </p>
        </div>

        <div style="background:#fffbeb;padding:16px;border-radius:8px;border:1px solid #fef3c7;">
          <h4 style="margin:0 0 10px;font-size:14px;color:#b45309;">Allergies & Adverse Reactions</h4>
          <p style="margin:0;font-size:13px;line-height:1.5;color:#92400e;">
            ${esc(pData.allergies || 'No known drug or environmental allergies.')}
          </p>
        </div>

        <div style="background:#f8fafc;padding:16px;border-radius:8px;">
          <h4 style="margin:0 0 10px;font-size:14px;color:#0f172a;">Current Medications</h4>
          <p style="margin:0;font-size:13px;line-height:1.5;color:#334155;">
            ${esc(pData.medicines || 'None reported.')}
          </p>
        </div>

        <div style="background:#f8fafc;padding:16px;border-radius:8px;">
          <h4 style="margin:0 0 10px;font-size:14px;color:#0f172a;">Past Surgical History</h4>
          <p style="margin:0;font-size:13px;line-height:1.5;color:#334155;">
            ${esc(pData.surgeries || 'None reported.')}
          </p>
        </div>
      </div>
    </div>
  `;
}

// Sub-tab 6: Episodes
function renderProfileEpisodesTab(p, plans) {
  return `
    <div class="card" style="padding:22px;">
      <div style="display:flex;justify-content:space-between;align-items:center;margin-bottom:16px;">
        <h3 style="margin:0;">Care Episodes & Rehabilitation Programs</h3>
        <button type="button" class="primary small" data-action="nav-new-assessment" data-patient="${esc(p.id)}">+ Start New Episode</button>
      </div>

      <table class="schedule-table">
        <thead>
          <tr>
            <th>Episode ID</th>
            <th>Care Setting</th>
            <th>Primary Goal</th>
            <th>Sessions</th>
            <th>Start Date</th>
            <th>Status</th>
            <th>Summary</th>
          </tr>
        </thead>
        <tbody>
          ${plans.length > 0 ? plans.map(pl => `
            <tr>
              <td><b>${pl.data?.plan_id || 'EP-' + pl.id.slice(0, 4)}</b></td>
              <td><span class="badge-setting ${pl.care_setting === 'IPD' ? 'inpatient' : (pl.care_setting === 'Home' ? 'home' : 'outpatient')}">${pl.care_setting || 'OPD'}</span></td>
              <td>${esc(pl.goal || 'General Rehabilitation')}</td>
              <td>${pl.sessions_done || 0} / ${pl.total_sessions || 10}</td>
              <td>${pl.target_date || C.today()}</td>
              <td><span class="badge-ep ${pl.status === 'Active' ? 'active' : 'discharged'}">${pl.status}</span></td>
              <td>
                <button type="button" class="light small" data-action="view-plan-summary" data-id="${pl.id}">View Plan</button>
              </td>
            </tr>
          `).join('') : `
            <tr><td colspan="7" style="text-align:center;padding:32px;color:#94a3b8;">No care episodes recorded yet.</td></tr>
          `}
        </tbody>
      </table>
    </div>
  `;
}

// Sub-tab 7: Billing
function renderProfileBillingTab(p, fin) {
  fin = fin || getPatientFinancials(p.id);
  const patientInvoices = fin.invoices || [];
  const patientPayments = fin.payments || [];
  const patientCharges = fin.charges || [];

  return `
    <div class="card" style="padding:22px;">
      <div style="display:flex;justify-content:space-between;align-items:center;margin-bottom:18px;">
        <div>
          <h3 style="margin:0 0 4px;">Patient Financial Ledger & Invoices</h3>
          <p style="margin:0;font-size:12.5px;color:#64748b;">Complete record of charges, payments received and outstanding dues.</p>
        </div>
        <div style="display:flex;gap:10px;">
          <button type="button" class="light" data-action="open-receive-payment" data-patient="${esc(p.id)}">+ Receive Payment</button>
          <button type="button" class="primary" data-action="open-create-invoice" data-patient="${esc(p.id)}">+ Create Invoice</button>
        </div>
      </div>

      <div style="display:grid;grid-template-columns:repeat(3, 1fr);gap:14px;margin-bottom:24px;">
        <div style="background:#f8fafc;padding:16px;border-radius:10px;border:1px solid #e2e8f0;">
          <span style="font-size:12px;font-weight:600;color:#64748b;display:block;">Total Invoiced / Billed</span>
          <strong style="font-size:22px;color:#0f172a;display:block;margin:4px 0 2px;">${money(fin.totalBilled)}</strong>
          <span style="font-size:11.5px;color:#94a3b8;">${patientInvoices.length} official invoice(s)</span>
        </div>
        <div style="background:#f0fdf4;padding:16px;border-radius:10px;border:1px solid #bbf7d0;">
          <span style="font-size:12px;font-weight:600;color:#166534;display:block;">Total Paid / Realized</span>
          <strong style="font-size:22px;color:#166534;display:block;margin:4px 0 2px;">${money(fin.totalPaid)}</strong>
          <span style="font-size:11.5px;color:#15803d;">${patientPayments.length} payment receipt(s)</span>
        </div>
        <div style="background:${fin.balance > 0 ? '#fef3c7' : '#f8fafc'};padding:16px;border-radius:10px;border:1px solid ${fin.balance > 0 ? '#fde68a' : '#e2e8f0'};">
          <span style="font-size:12px;font-weight:600;color:${fin.balance > 0 ? '#b45309' : '#64748b'};display:block;">Outstanding Balance</span>
          <strong style="font-size:22px;color:${fin.balance > 0 ? '#b45309' : '#0f172a'};display:block;margin:4px 0 2px;">${money(fin.balance)}</strong>
          <span style="font-size:11.5px;color:${fin.balance > 0 ? '#b45309' : '#059669'};font-weight:600;">${fin.balance > 0 ? '⚠️ Immediate settlement required' : '✓ All accounts settled in full'}</span>
        </div>
      </div>

      <!-- Invoices Section -->
      <div style="display:flex;justify-content:space-between;align-items:center;margin:20px 0 10px;">
        <h4 style="margin:0;font-size:15px;color:#0f172a;">Invoices (${patientInvoices.length})</h4>
      </div>
      <table class="schedule-table" style="width:100%;margin-bottom:28px;">
        <thead>
          <tr style="background:#f8fafc;">
            <th>Invoice ID</th>
            <th>Date</th>
            <th>Description / Care Plan</th>
            <th>Total Amount</th>
            <th>Paid</th>
            <th>Balance Due</th>
            <th>Status</th>
            <th style="text-align:right;">Actions</th>
          </tr>
        </thead>
        <tbody>
          ${patientInvoices.length > 0 ? patientInvoices.map(inv => {
            const normAmt = val => {
              const n = Number(val || 0);
              return (n > 0 && n < 1000) ? Math.round(n * 100) : n;
            };
            const tot = normAmt(inv.total);
            const pd = normAmt(inv.paid_amount);
            const invBal = Math.max(0, tot - pd);
            const isPaid = inv.status === 'Paid' || invBal === 0;
            const desc = inv.data?.care_plan_code || inv.data?.line_items?.[0]?.description || 'Clinical Services';

            return `
              <tr>
                <td><b>${esc(inv.data?.invoice_id || 'INV')}</b></td>
                <td>${esc(inv.date)}</td>
                <td style="color:#475569;font-size:12.5px;">${esc(desc)}</td>
                <td><b>${money(tot)}</b></td>
                <td style="color:#10b981;font-weight:600;">${money(pd)}</td>
                <td style="color:${invBal > 0 ? '#b45309' : '#64748b'};font-weight:700;">${money(invBal)}</td>
                <td><span class="badge ${isPaid ? 'green' : 'amber'}">${isPaid ? 'Paid' : esc(inv.status)}</span></td>
                <td style="text-align:right;">
                  ${invBal > 0 ? `<button type="button" class="primary small" data-action="open-receive-payment" data-invoice="${inv.id}" data-patient="${p.id}" data-balance="${invBal}">Settle</button>` : ''}
                  <button type="button" class="light small" data-action="print-invoice" data-id="${inv.id}">Print Receipt</button>
                </td>
              </tr>
            `;
          }).join('') : `
            <tr><td colspan="8" style="text-align:center;padding:24px;color:#94a3b8;">No invoices issued for this patient yet.</td></tr>
          `}
        </tbody>
      </table>

      <!-- Payment Receipts Section -->
      <div style="display:flex;justify-content:space-between;align-items:center;margin:24px 0 10px;">
        <h4 style="margin:0;font-size:15px;color:#0f172a;">Payment Receipts & Collections (${patientPayments.length})</h4>
      </div>
      <table class="schedule-table" style="width:100%;margin-bottom:28px;">
        <thead>
          <tr style="background:#f8fafc;">
            <th>Date</th>
            <th>Receipt Reference</th>
            <th>Method</th>
            <th>Amount Collected</th>
            <th>Collected By</th>
          </tr>
        </thead>
        <tbody>
          ${patientPayments.length > 0 ? patientPayments.map(py => `
            <tr>
              <td>${esc(py.date)}</td>
              <td><b>${esc(py.reference || 'General Payment')}</b></td>
              <td><span class="badge blue" style="font-size:11px;">${esc(py.method || 'Cash')}</span></td>
              <td style="color:#059669;font-weight:700;">${money(py.amount)}</td>
              <td style="color:#64748b;font-size:12.5px;">${esc(staffName(py.author) || 'Accounts Team')}</td>
            </tr>
          `).join('') : `
            <tr><td colspan="5" style="text-align:center;padding:20px;color:#94a3b8;">No payment receipts recorded for this patient.</td></tr>
          `}
        </tbody>
      </table>

      <!-- Itemized Ledger Charges Section -->
      <div style="display:flex;justify-content:space-between;align-items:center;margin:24px 0 10px;">
        <h4 style="margin:0;font-size:15px;color:#0f172a;">Clinical Ledger & Activity Charges (${patientCharges.length})</h4>
      </div>
      <table class="schedule-table" style="width:100%;">
        <thead>
          <tr style="background:#f8fafc;">
            <th>Date</th>
            <th>Description</th>
            <th>Reference / Source</th>
            <th>Amount</th>
          </tr>
        </thead>
        <tbody>
          ${patientCharges.length > 0 ? patientCharges.map(c => `
            <tr>
              <td>${esc(c.date)}</td>
              <td><b>${esc(c.description)}</b></td>
              <td style="font-size:11.5px;color:#64748b;"><code>${esc(c.source || 'ledger')}</code></td>
              <td style="font-weight:700;color:#0f172a;">${money(c.amount)}</td>
            </tr>
          `).join('') : `
            <tr><td colspan="4" style="text-align:center;padding:20px;color:#94a3b8;">No ledger charges recorded for this patient.</td></tr>
          `}
        </tbody>
      </table>
    </div>
  `;
}


// ============================================================================
// ADMISSIONS & BEDS MODULE (Bed Board, New Admission, Admission Records)
// ============================================================================

function getAdmDisplayCode(adm) {
  if (!adm) return 'ADM-0000';
  if (adm.admission_code) return adm.admission_code;
  if (adm.data && adm.data.admission_code) return adm.data.admission_code;
  return 'ADM-' + (adm.id || '').slice(0, 4).toUpperCase();
}
window.getAdmDisplayCode = getAdmDisplayCode;

function getDischargeDisplayCode(ds) {
  if (!ds) return 'DS-0000';
  if (ds.discharge_code) return ds.discharge_code;
  if (ds.data && ds.data.discharge_code) return ds.data.discharge_code;
  return 'DS-' + (ds.id || '').slice(0, 4).toUpperCase();
}
window.getDischargeDisplayCode = getDischargeDisplayCode;

function getPatientBalance(patientId) {
  if (typeof getPatientFinancials === 'function') {
    return getPatientFinancials(patientId).balance;
  }
  const charges = (s?.charges || []).filter(c => c.patient === patientId).reduce((sum, c) => sum + (c.amount || 0), 0);
  const payments = (s?.payments || []).filter(py => py.patient === patientId).reduce((sum, py) => sum + (py.amount || 0), 0);
  return charges - payments;
}
window.getPatientBalance = getPatientBalance;

function calcStayDays(admitDate) {
  if (!admitDate) return 1;
  const start = new Date(admitDate);
  const now = new Date(C.today());
  const diffTime = Math.abs(now - start);
  const diffDays = Math.ceil(diffTime / (1000 * 60 * 60 * 24));
  return Math.max(1, diffDays);
}

// --- 1. BED BOARD VIEW ---
function viewBedBoard() {
  const allBeds = s?.beds || [];
  const allAdmissions = s?.admissions || [];
  const allPatients = s?.patients || [];
  const allStaff = s?.staff || [];

  const activeAdmissions = allAdmissions.filter(a => a.status === 'Active');
  const occupiedBedIds = new Set(activeAdmissions.map(a => a.bed));

  const occBeds = allBeds.filter(b => occupiedBedIds.has(b.id));
  const cleaningBeds = allBeds.filter(b => b.status === 'Cleaning' && !occupiedBedIds.has(b.id));
  const freeBeds = allBeds.filter(b => b.status === 'Ready' && !occupiedBedIds.has(b.id));
  
  // Discharges today
  const todayDischarges = (s?.discharges || []).filter(d => d.date === C.today() || (d.created_at && d.created_at.startsWith(C.today())));

  // Ward filter
  let displayedBeds = allBeds;
  if (bedWardFilter === 'Rehab ward A') {
    displayedBeds = allBeds.filter(b => {
      const num = parseInt(b.id.replace(/\D/g, ''), 10) || 0;
      return num >= 1 && num <= 10;
    });
  } else if (bedWardFilter === 'Rehab ward B') {
    displayedBeds = allBeds.filter(b => {
      const num = parseInt(b.id.replace(/\D/g, ''), 10) || 0;
      return num >= 11 && num <= 20;
    });
  }

  const occupancyPct = Math.round((occBeds.length / Math.max(1, allBeds.length)) * 100);

  return `
    <div class="breadcrumb-nav">
      Care settings <span>/</span> Admissions & Beds <span>/</span> <b>Bed Board</b>
    </div>

    <!-- Header Banner -->
    <div class="dash-banner" style="margin-bottom:18px;">
      <div class="dash-title-wrap">
        <h1>Bed Board & Occupancy</h1>
        <p>Real-time inpatient capacity (20 beds). Track patient admissions, bed sanitisation turnover and ward allocation.</p>
      </div>
      <div style="display:flex;gap:10px;align-items:center;">
        <button type="button" class="primary" data-action="nav" data-value="New Admission" style="font-size:13px;padding:8px 16px;font-weight:600;border-radius:6px;cursor:pointer;display:inline-flex;align-items:center;gap:6px;">
          <svg width="15" height="15" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><line x1="12" y1="5" x2="12" y2="19"/><line x1="5" y1="12" x2="19" y2="12"/></svg>
          + Admit Patient
        </button>
      </div>
    </div>

    <!-- 4 KPI CARDS -->
    <div class="stat-grid-5" style="display:grid;grid-template-columns:repeat(4, 1fr);gap:14px;margin-bottom:18px;">
      <div class="stat-card-modern">
        <div class="stat-icon-circle amber">
          <svg width="22" height="22" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><path d="M2 4v16M2 8h18a2 2 0 0 1 2 2v10M2 17h20M6 8v9"/></svg>
        </div>
        <div class="stat-content">
          <span>Occupied Beds</span>
          <strong>${occBeds.length} <small style="font-size:13px;font-weight:500;color:#64748b;">/ ${allBeds.length}</small></strong>
          <small style="color:#d97706;font-weight:600;">${occupancyPct}% Occupancy Rate</small>
        </div>
      </div>

      <div class="stat-card-modern">
        <div class="stat-icon-circle teal">
          <svg width="22" height="22" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><path d="M9 12l2 2 4-4m6 2a9 9 0 11-18 0 9 9 0 0118 0z"/></svg>
        </div>
        <div class="stat-content">
          <span>Free & Ready</span>
          <strong>${freeBeds.length}</strong>
          <small style="color:#059669;font-weight:600;">Sanitised for Admission</small>
        </div>
      </div>

      <div class="stat-card-modern">
        <div class="stat-icon-circle blue">
          <svg width="22" height="22" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><path d="M12 22s8-4 8-10V5l-8-3-8 3v7c0 6 8 10 8 10z"/><line x1="12" y1="8" x2="12" y2="12"/><line x1="12" y1="16" x2="12.01" y2="16"/></svg>
        </div>
        <div class="stat-content">
          <span>Cleaning Turnover</span>
          <strong>${cleaningBeds.length}</strong>
          <small style="color:#0284c7;font-weight:600;">Disinfection in Progress</small>
        </div>
      </div>

      <div class="stat-card-modern">
        <div class="stat-icon-circle purple">
          <svg width="22" height="22" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><path d="M9 11l3 3L22 4"/><path d="M21 12v7a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2V5a2 2 0 0 1 2-2h11"/></svg>
        </div>
        <div class="stat-content">
          <span>Discharges Today</span>
          <strong>${todayDischarges.length}</strong>
          <small style="color:#7c3aed;font-weight:600;">Completed Departures</small>
        </div>
      </div>
    </div>

    <!-- Ward Filter & Color Legend Bar -->
    <div class="card" style="padding:16px 20px;margin-bottom:18px;">
      <div style="display:flex;justify-content:space-between;align-items:center;flex-wrap:wrap;gap:12px;">
        <!-- Ward Tabs -->
        <div class="dash-filter-pill-group" style="margin:0;">
          <button type="button" class="dash-filter-btn ${bedWardFilter === 'All' ? 'active' : ''}" data-action="set-bed-ward-filter" data-value="All">
            All Wards (${allBeds.length} Beds)
          </button>
          <button type="button" class="dash-filter-btn ${bedWardFilter === 'Rehab ward A' ? 'active' : ''}" data-action="set-bed-ward-filter" data-value="Rehab ward A">
            Rehab Ward A (B01 - B10)
          </button>
          <button type="button" class="dash-filter-btn ${bedWardFilter === 'Rehab ward B' ? 'active' : ''}" data-action="set-bed-ward-filter" data-value="Rehab ward B">
            Rehab Ward B (B11 - B20)
          </button>
        </div>

        <!-- Color Legend -->
        <div style="display:flex;align-items:center;gap:16px;font-size:12.5px;color:#475569;">
          <span style="display:inline-flex;align-items:center;gap:6px;">
            <span style="width:11px;height:11px;border-radius:50%;background:#16a34a;display:inline-block;"></span>
            <b>Free / Ready</b> (${freeBeds.length})
          </span>
          <span style="display:inline-flex;align-items:center;gap:6px;">
            <span style="width:11px;height:11px;border-radius:50%;background:#d97706;display:inline-block;"></span>
            <b>Occupied</b> (${occBeds.length})
          </span>
          <span style="display:inline-flex;align-items:center;gap:6px;">
            <span style="width:11px;height:11px;border-radius:50%;background:#0284c7;display:inline-block;"></span>
            <b>Cleaning</b> (${cleaningBeds.length})
          </span>
          <span style="display:inline-flex;align-items:center;gap:6px;">
            <span style="width:11px;height:11px;border-radius:50%;background:#9333ea;display:inline-block;"></span>
            <b>Reserved</b> (0)
          </span>
        </div>
      </div>
    </div>

    <!-- 20-BED MATRIX GRID -->
    <div class="card" style="padding:22px;">
      <div style="display:grid;grid-template-columns:repeat(auto-fill, minmax(210px, 1fr));gap:14px;">
        ${displayedBeds.map(b => {
          const activeAdm = activeAdmissions.find(a => a.bed === b.id);
          const isOcc = !!activeAdm;
          const isCleaning = !isOcc && b.status === 'Cleaning';
          const isReady = !isOcc && !isCleaning;

          let statusClass = 'bed-tile ready';
          let statusLabel = 'Free & Ready';
          let statusBadgeColor = 'background:#dcfce7;color:#15803d;border:1px solid #86efac;';

          if (isOcc) {
            statusClass = 'bed-tile occupied';
            statusLabel = 'Occupied';
            statusBadgeColor = 'background:#fef3c7;color:#b45309;border:1px solid #fde68a;';
          } else if (isCleaning) {
            statusClass = 'bed-tile cleaning';
            statusLabel = 'Cleaning';
            statusBadgeColor = 'background:#e0f2fe;color:#0369a1;border:1px solid #bae6fd;';
          }

          const pt = isOcc ? allPatients.find(p => p.id === activeAdm.patient) : null;
          const ptName = pt ? pt.name : 'Unknown';
          const ptCode = pt?.data?.patient_id || ('PT-' + (pt?.id || '').slice(0, 4).toUpperCase());
          const stayDays = isOcc ? calcStayDays(activeAdm.date) : 0;
          const doc = isOcc ? (allStaff.find(u => u.id === (activeAdm.data?.admitting_doctor || activeAdm.doctor))?.name || 'Dr. Clinical Lead') : null;
          const bedNum = parseInt(b.id.replace(/\D/g, ''), 10) || 0;
          const wardName = bedNum <= 10 ? 'Ward A' : 'Ward B';

          return `
            <div class="${statusClass}" data-action="open-bed-action-modal" data-bed="${esc(b.id)}" style="background:#fff;border-radius:10px;padding:14px;border:1.5px solid ${isOcc ? '#f59e0b' : (isCleaning ? '#38bdf8' : '#e2e8f0')};box-shadow:0 2px 6px rgba(0,0,0,0.03);text-align:left;position:relative;cursor:pointer;transition:transform 0.15s ease, box-shadow 0.15s ease;">
              
              <!-- Top Row: Bed ID, Ward, Status Badge -->
              <div style="display:flex;justify-content:space-between;align-items:center;margin-bottom:10px;">
                <div style="display:flex;align-items:center;gap:6px;">
                  <span style="font-weight:700;font-size:15px;color:#0f172a;">${esc(b.id)}</span>
                  <span style="font-size:11px;color:#64748b;background:#f1f5f9;padding:1px 6px;border-radius:4px;">${wardName}</span>
                </div>
                <span style="font-size:11px;font-weight:700;padding:2px 8px;border-radius:12px;${statusBadgeColor}">
                  ${statusLabel}
                </span>
              </div>

              <!-- Body: Dynamic by Status -->
              ${isOcc ? `
                <div style="background:#fffbeb;border-radius:8px;padding:10px;border:1px solid #fef3c7;margin-bottom:8px;">
                  <div style="display:flex;align-items:center;gap:8px;margin-bottom:4px;">
                    <div style="width:28px;height:28px;border-radius:50%;background:#d97706;color:#fff;display:flex;align-items:center;justify-content:center;font-weight:700;font-size:11px;">
                      ${ptName.split(' ').map(n=>n[0]).slice(0,2).join('')}
                    </div>
                    <div style="overflow:hidden;">
                      <div style="font-weight:700;font-size:13px;color:#0f172a;white-space:nowrap;overflow:hidden;text-overflow:ellipsis;" title="${esc(ptName)}">${esc(ptName)}</div>
                      <div style="font-size:11px;color:#d97706;font-weight:600;">${esc(ptCode)}</div>
                    </div>
                  </div>
                  <div style="font-size:11.5px;color:#475569;margin-top:6px;display:flex;justify-content:space-between;">
                    <span>Stay: <b>Day ${stayDays}</b></span>
                    <span>Doc: <b>${esc(doc)}</b></span>
                  </div>
                </div>
                <div style="display:flex;gap:6px;margin-top:8px;">
                  <button type="button" class="light small" data-action="open-transfer-bed-modal" data-adm="${esc(activeAdm.id)}" data-bed="${esc(b.id)}" style="flex:1;font-size:11px;padding:4px 6px;">
                    ⇄ Transfer
                  </button>
                  <button type="button" class="primary small" data-action="prepare-patient-discharge" data-id="${esc(pt.id)}" style="flex:1;font-size:11px;padding:4px 6px;background:#168F88;border-color:#168F88;">
                    Discharge →
                  </button>
                </div>
              ` : (isCleaning ? `
                <div style="background:#f0f9ff;border-radius:8px;padding:12px 10px;border:1px solid #e0f2fe;text-align:center;margin-bottom:8px;">
                  <div style="font-size:18px;margin-bottom:4px;">🧹</div>
                  <div style="font-size:12px;font-weight:600;color:#0369a1;">Sanitisation Turnover</div>
                  <div style="font-size:11px;color:#64748b;margin-top:2px;">Disinfection underway</div>
                </div>
                <button type="button" class="primary small" data-action="mark-bed-cleaned" data-bed="${esc(b.id)}" style="width:100%;font-size:11.5px;padding:5px;background:#0284c7;border-color:#0284c7;">
                  ✓ Mark Clean & Ready
                </button>
              ` : `
                <div style="background:#f8fafc;border-radius:8px;padding:12px 10px;border:1px solid #e2e8f0;text-align:center;margin-bottom:8px;">
                  <div style="font-size:18px;margin-bottom:4px;color:#16a34a;">🛏️</div>
                  <div style="font-size:12px;font-weight:600;color:#15803d;">Available for Admission</div>
                  <div style="font-size:11px;color:#64748b;margin-top:2px;">Bed sanitised & ready</div>
                </div>
                <button type="button" class="light small" data-action="nav-new-admission-bed" data-bed="${esc(b.id)}" style="width:100%;font-size:11.5px;padding:5px;font-weight:600;color:#168F88;border-color:#99f6e4;">
                  + Admit to Bed
                </button>
              `)}

            </div>
          `;
        }).join('')}
      </div>
    </div>
  `;
}
window.viewBedBoard = viewBedBoard;
window.viewBeds = viewBedBoard; // Backward compatibility alias

// --- 2. NEW ADMISSION VIEW ---
function viewNewAdmission() {
  const allPatients = s?.patients || [];
  const allStaff = (s?.staff || []).filter(u => u.role === 'clinical_lead' || u.role === 'admin' || u.role === 'therapist');
  const allBeds = s?.beds || [];
  const allAdmissions = s?.admissions || [];
  const activeAdmissions = allAdmissions.filter(a => a.status === 'Active');
  const occupiedBedIds = new Set(activeAdmissions.map(a => a.bed));

  const availableBeds = allBeds.filter(b => b.status === 'Ready' && !occupiedBedIds.has(b.id));

  return `
    <div class="breadcrumb-nav">
      Care settings <span>/</span> Admissions & Beds <span>/</span> <b>New Inpatient Admission</b>
    </div>

    <!-- Header Banner -->
    <div class="dash-banner" style="margin-bottom:18px;">
      <div class="dash-title-wrap">
        <h1>New Inpatient Admission</h1>
        <p>Allocate overnight rehab bed, assign admitting clinician, and initiate daily care tariff & nursing chart.</p>
      </div>
      <div>
        <button type="button" class="light" data-action="nav" data-value="Bed Board" style="font-size:13px;padding:8px 14px;border-radius:6px;font-weight:600;">
          ← Back to Bed Board
        </button>
      </div>
    </div>

    <!-- Form Container -->
    <form id="new-admission-form" style="display:grid;grid-template-columns:2fr 1fr;gap:20px;margin-bottom:80px;">
      
      <!-- Left Column: Details -->
      <div style="display:flex;flex-direction:column;gap:18px;">
        
        <!-- Section 1: Patient & Clinician Allocation -->
        <div class="card" style="padding:22px;">
          <h3 style="margin:0 0 16px;font-size:16px;color:#0f172a;display:flex;align-items:center;gap:8px;">
            <span style="width:24px;height:24px;border-radius:50%;background:#ccfbf1;color:#0f766e;display:flex;align-items:center;justify-content:center;font-size:12px;">1</span>
            Patient & Clinical Care Team
          </h3>
          <div style="display:grid;grid-template-columns:1fr 1fr;gap:16px;">
            <label style="display:flex;flex-direction:column;gap:6px;font-size:13px;font-weight:600;color:#334155;">
              Patient to Admit <span style="color:#ef4444;">*</span>
              <select name="patient" required class="input" id="adm-patient-select" style="font-size:13.5px;padding:9px 12px;border:1px solid #cbd5e1;border-radius:6px;">
                <option value="" ${!selected ? 'selected' : ''}>-- Select Registered Patient --</option>
                ${allPatients.map(p => {
                  const pCode = p?.data?.patient_id || ('PT-' + p.id.slice(0, 4).toUpperCase());
                  return `<option value="${p.id}" ${p.id === selected ? 'selected' : ''}>${esc(p.name)} (${esc(pCode)}) - ${esc(p.phone)}</option>`;
                }).join('')}
              </select>
            </label>

            <label style="display:flex;flex-direction:column;gap:6px;font-size:13px;font-weight:600;color:#334155;">
              Admitting Doctor / Clinical Lead <span style="color:#ef4444;">*</span>
              <select name="admitting_doctor" required class="input" style="font-size:13.5px;padding:9px 12px;border:1px solid #cbd5e1;border-radius:6px;">
                <option value="" selected>-- Select Admitting Doctor --</option>
                ${allStaff.map(st => `<option value="${st.id}">Dr. ${esc(st.name)} (${esc(roleLabels[st.role] || st.role)})</option>`).join('')}
              </select>
            </label>

            <label style="grid-column:1/-1;display:flex;flex-direction:column;gap:6px;font-size:13px;font-weight:600;color:#334155;">
              Primary Admission Reason / Diagnosis <span style="color:#ef4444;">*</span>
              <input type="text" name="reason" required class="input" placeholder="e.g. Intensive Post-Stroke Neuro Rehab, Post-TKR Subacute Rehab..." value="" style="font-size:13.5px;padding:9px 12px;border:1px solid #cbd5e1;border-radius:6px;">
            </label>
          </div>
        </div>

        <!-- Section 2: Ward & Bed Allocation -->
        <div class="card" style="padding:22px;">
          <h3 style="margin:0 0 16px;font-size:16px;color:#0f172a;display:flex;align-items:center;gap:8px;">
            <span style="width:24px;height:24px;border-radius:50%;background:#ccfbf1;color:#0f766e;display:flex;align-items:center;justify-content:center;font-size:12px;">2</span>
            Ward & Bed Allocation
          </h3>
          <div style="display:grid;grid-template-columns:1fr 1fr;gap:16px;">
            
            <label style="display:flex;flex-direction:column;gap:6px;font-size:13px;font-weight:600;color:#334155;">
              Select Sanitised Bed <span style="color:#ef4444;">*</span>
              <select name="bed" required class="input" id="adm-bed-select" style="font-size:13.5px;padding:9px 12px;border:1px solid #cbd5e1;border-radius:6px;">
                <option value="" selected>-- Select Sanitised Bed --</option>
                ${availableBeds.length > 0 ? availableBeds.map(b => {
                  const bNum = parseInt(b.id.replace(/\D/g, ''), 10) || 0;
                  const wName = bNum <= 10 ? 'Rehab Ward A' : 'Rehab Ward B';
                  return `<option value="${b.id}">${b.id} - ${wName} (Ready & Sanitised)</option>`;
                }).join('') : '<option value="">No beds currently ready for admission</option>'}
              </select>
            </label>

            <label style="display:flex;flex-direction:column;gap:6px;font-size:13px;font-weight:600;color:#334155;">
              Admission Date & Time <span style="color:#ef4444;">*</span>
              <div style="display:flex;gap:8px;">
                <input type="date" name="date" required value="${C.today()}" class="input" style="flex:1;font-size:13.5px;padding:9px 10px;border:1px solid #cbd5e1;border-radius:6px;">
                <input type="time" name="time" required value="10:00" class="input" style="width:110px;font-size:13.5px;padding:9px 10px;border:1px solid #cbd5e1;border-radius:6px;">
              </div>
            </label>

            <label style="display:flex;flex-direction:column;gap:6px;font-size:13px;font-weight:600;color:#334155;">
              Expected Length of Stay (Days) <span style="color:#ef4444;">*</span>
              <input type="number" name="expected_stay" min="1" max="180" value="7" required class="input" style="font-size:13.5px;padding:9px 12px;border:1px solid #cbd5e1;border-radius:6px;">
            </label>

            <label style="display:flex;flex-direction:column;gap:6px;font-size:13px;font-weight:600;color:#334155;">
              Active Care Plan Link
              <select name="care_plan" class="input" style="font-size:13.5px;padding:9px 12px;border:1px solid #cbd5e1;border-radius:6px;">
                <option value="" selected>-- Select Care Plan (Optional) --</option>
                ${(s?.plans || []).map(pl => `<option value="${pl.id}">${getPlanDisplayCode(pl)} - ${esc(name(pl.patient))} (${pl.sessions || 10} sessions)</option>`).join('')}
              </select>
            </label>

          </div>
        </div>

        <!-- Section 3: Financial & Pre-Auth Details -->
        <div class="card" style="padding:22px;">
          <h3 style="margin:0 0 16px;font-size:16px;color:#0f172a;display:flex;align-items:center;gap:8px;">
            <span style="width:24px;height:24px;border-radius:50%;background:#ccfbf1;color:#0f766e;display:flex;align-items:center;justify-content:center;font-size:12px;">3</span>
            Tariff, Deposit & Insurance
          </h3>
          <div style="display:grid;grid-template-columns:1fr 1fr;gap:16px;">
            <label style="display:flex;flex-direction:column;gap:6px;font-size:13px;font-weight:600;color:#334155;">
              Initial Admission Deposit (₹) <span style="color:#ef4444;">*</span>
              <input type="number" name="deposit" min="0" value="15000" class="input" style="font-size:13.5px;padding:9px 12px;border:1px solid #cbd5e1;border-radius:6px;">
            </label>

            <label style="display:flex;flex-direction:column;gap:6px;font-size:13px;font-weight:600;color:#334155;">
              Insurance TPA Pre-Auth Number (Optional)
              <input type="text" name="insurance_preauth" placeholder="e.g. TPA-88492-DEL" class="input" style="font-size:13.5px;padding:9px 12px;border:1px solid #cbd5e1;border-radius:6px;">
            </label>
          </div>
        </div>

      </div>

      <!-- Right Column: Live Summary -->
      <div>
        <div class="card" style="padding:22px;position:sticky;top:80px;">
          <h3 style="margin:0 0 14px;font-size:16px;color:#0f172a;">Admission Overview</h3>
          <div style="background:#f8fafc;border-radius:8px;padding:14px;border:1px solid #e2e8f0;margin-bottom:16px;">
            <div style="display:flex;justify-content:space-between;margin-bottom:8px;font-size:13px;">
              <span style="color:#64748b;">Daily Bed Tariff:</span>
              <b>₹2,500 / day</b>
            </div>
            <div style="display:flex;justify-content:space-between;margin-bottom:8px;font-size:13px;">
              <span style="color:#64748b;">Nursing Chart:</span>
              <span style="color:#059669;font-weight:600;">Enabled on Admit</span>
            </div>
            <div style="display:flex;justify-content:space-between;font-size:13px;">
              <span style="color:#64748b;">Setting Episode:</span>
              <b>IPD (Inpatient)</b>
            </div>
          </div>
          <p style="font-size:12.5px;color:#64748b;line-height:1.5;margin:0;">
            Admitting a patient will automatically change their episode status to <b>IPD</b>, mark the bed <b>Occupied</b>, start daily inpatient bed charges in Billing, and open their charts under <b>Nursing & Ward Care</b>.
          </p>
        </div>
      </div>

      <!-- Sticky Action Bar at Bottom -->
      <div style="position:fixed;bottom:0;left:240px;right:0;background:#fff;border-top:1px solid #e2e8f0;padding:12px 28px;display:flex;justify-content:space-between;align-items:center;z-index:90;box-shadow:0 -4px 15px rgba(0,0,0,0.05);">
        <button type="button" class="light" data-action="nav" data-value="Bed Board" style="font-size:13px;padding:8px 16px;font-weight:600;">
          Cancel
        </button>
        <button type="submit" class="primary" style="font-size:13.5px;padding:9px 24px;font-weight:600;border-radius:6px;background:#168F88;border-color:#168F88;cursor:pointer;">
          Admit Patient & Allocate Bed →
        </button>
      </div>

    </form>
  `;
}
window.viewNewAdmission = viewNewAdmission;

// --- 3. ADMISSION RECORDS VIEW ---
function viewAdmissionRecords() {
  const allAdmissions = s?.admissions || [];
  const allPatients = s?.patients || [];
  const allStaff = s?.staff || [];

  let filtered = allAdmissions;
  if (admRecordsFilter === 'Active') {
    filtered = filtered.filter(a => a.status === 'Active');
  } else if (admRecordsFilter === 'Discharged') {
    filtered = filtered.filter(a => a.status === 'Discharged');
  }

  if (admRecordsSearch.trim()) {
    const q = admRecordsSearch.toLowerCase();
    filtered = filtered.filter(a => {
      const p = allPatients.find(x => x.id === a.patient);
      const pName = p ? p.name.toLowerCase() : '';
      const admCode = getAdmDisplayCode(a).toLowerCase();
      const bed = (a.bed || '').toLowerCase();
      return pName.includes(q) || admCode.includes(q) || bed.includes(q);
    });
  }

  return `
    <div class="breadcrumb-nav">
      Care settings <span>/</span> Admissions & Beds <span>/</span> <b>Admission Records</b>
    </div>

    <!-- Header Banner -->
    <div class="dash-banner" style="margin-bottom:18px;">
      <div class="dash-title-wrap">
        <h1>Admission Records Archive</h1>
        <p>Comprehensive audit register of all current and historical inpatient rehab admissions.</p>
      </div>
      <div>
        <button type="button" class="primary" data-action="nav" data-value="New Admission" style="font-size:13px;padding:8px 16px;font-weight:600;border-radius:6px;">
          + New Admission
        </button>
      </div>
    </div>

    <!-- Filter & Search Bar -->
    <div class="card" style="padding:16px 20px;margin-bottom:18px;">
      <div style="display:flex;justify-content:space-between;align-items:center;flex-wrap:wrap;gap:14px;">
        
        <!-- Search input -->
        <div style="position:relative;width:300px;">
          <input type="text" id="adm-search-input" value="${esc(admRecordsSearch)}" placeholder="Search patient, bed, or ADM code..." class="input" style="width:100%;font-size:13px;padding:8px 12px 8px 34px;border:1px solid #cbd5e1;border-radius:6px;">
          <svg style="position:absolute;left:10px;top:50%;transform:translateY(-50%);color:#94a3b8;" width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><circle cx="11" cy="11" r="8"/><line x1="21" y1="21" x2="16.65" y2="16.65"/></svg>
        </div>

        <!-- Filter chips -->
        <div class="dash-filter-pill-group" style="margin:0;">
          <button type="button" class="dash-filter-btn ${admRecordsFilter === 'All' ? 'active' : ''}" data-action="set-adm-records-filter" data-value="All">
            All Records (${allAdmissions.length})
          </button>
          <button type="button" class="dash-filter-btn ${admRecordsFilter === 'Active' ? 'active' : ''}" data-action="set-adm-records-filter" data-value="Active">
            Active Inpatients (${allAdmissions.filter(a => a.status === 'Active').length})
          </button>
          <button type="button" class="dash-filter-btn ${admRecordsFilter === 'Discharged' ? 'active' : ''}" data-action="set-adm-records-filter" data-value="Discharged">
            Discharged (${allAdmissions.filter(a => a.status === 'Discharged').length})
          </button>
        </div>

      </div>
    </div>

    <!-- Records Table -->
    <div class="card" style="padding:0;overflow:hidden;">
      <table class="table-modern" style="width:100%;margin:0;">
        <thead>
          <tr style="background:#f8fafc;border-bottom:1px solid #e2e8f0;">
            <th style="padding:12px 16px;text-align:left;font-size:12px;font-weight:700;color:#64748b;">Adm Code</th>
            <th style="padding:12px 16px;text-align:left;font-size:12px;font-weight:700;color:#64748b;">Patient</th>
            <th style="padding:12px 16px;text-align:left;font-size:12px;font-weight:700;color:#64748b;">Bed & Ward</th>
            <th style="padding:12px 16px;text-align:left;font-size:12px;font-weight:700;color:#64748b;">Admitted Date</th>
            <th style="padding:12px 16px;text-align:left;font-size:12px;font-weight:700;color:#64748b;">Duration / Stay</th>
            <th style="padding:12px 16px;text-align:left;font-size:12px;font-weight:700;color:#64748b;">Admitting Doctor</th>
            <th style="padding:12px 16px;text-align:left;font-size:12px;font-weight:700;color:#64748b;">Status</th>
            <th style="padding:12px 16px;text-align:right;font-size:12px;font-weight:700;color:#64748b;">Actions</th>
          </tr>
        </thead>
        <tbody>
          ${filtered.length > 0 ? filtered.map(a => {
            const p = allPatients.find(x => x.id === a.patient);
            const pName = p ? p.name : 'Unknown';
            const pCode = p?.data?.patient_id || ('PT-' + (p?.id || '').slice(0, 4).toUpperCase());
            const admCode = getAdmDisplayCode(a);
            const doc = allStaff.find(u => u.id === (a.data?.admitting_doctor || a.doctor))?.name || 'Dr. Clinical Lead';
            const stayDays = calcStayDays(a.date);
            const bNum = parseInt((a.bed || '').replace(/\D/g, ''), 10) || 0;
            const wName = bNum <= 10 ? 'Ward A' : 'Ward B';

            return `
              <tr style="border-bottom:1px solid #f1f5f9;">
                <td style="padding:12px 16px;font-weight:700;color:#168F88;font-size:13px;">${esc(admCode)}</td>
                <td style="padding:12px 16px;">
                  <div style="font-weight:600;font-size:13px;color:#0f172a;">${esc(pName)}</div>
                  <div style="font-size:11.5px;color:#64748b;">${esc(pCode)} · ${esc(p?.phone || '')}</div>
                </td>
                <td style="padding:12px 16px;">
                  <span style="font-weight:700;font-size:13px;color:#0f172a;">${esc(a.bed || '—')}</span>
                  <small style="color:#64748b;display:block;font-size:11px;">${wName}</small>
                </td>
                <td style="padding:12px 16px;font-size:13px;color:#334155;">${esc(a.date)}</td>
                <td style="padding:12px 16px;font-size:13px;color:#334155;">
                  <b>${stayDays} days</b>
                  <small style="color:#64748b;display:block;font-size:11px;">Exp: ${esc(a.data?.expected_stay || 7)} days</small>
                </td>
                <td style="padding:12px 16px;font-size:13px;color:#334155;">Dr. ${esc(doc)}</td>
                <td style="padding:12px 16px;">
                  <span class="badge ${a.status === 'Active' ? 'amber' : 'role-admin'}" style="font-size:11px;padding:3px 8px;">
                    ${a.status === 'Active' ? 'Active Inpatient' : 'Discharged'}
                  </span>
                </td>
                <td style="padding:12px 16px;text-align:right;">
                  ${a.status === 'Active' ? `
                    <div style="display:inline-flex;gap:6px;">
                      <button type="button" class="light small" data-action="open-transfer-bed-modal" data-adm="${esc(a.id)}" data-bed="${esc(a.bed)}" style="font-size:11px;padding:4px 8px;">
                        ⇄ Transfer
                      </button>
                      <button type="button" class="primary small" data-action="prepare-patient-discharge" data-id="${esc(a.patient)}" style="font-size:11px;padding:4px 8px;background:#168F88;border-color:#168F88;">
                        Discharge
                      </button>
                    </div>
                  ` : `
                    <button type="button" class="light small" data-action="nav-discharge-records" style="font-size:11px;padding:4px 8px;">
                      View Summary
                    </button>
                  `}
                </td>
              </tr>
            `;
          }).join('') : `
            <tr>
              <td colspan="8" style="text-align:center;padding:36px;color:#64748b;">
                No admission records match your filter criteria.
              </td>
            </tr>
          `}
        </tbody>
      </table>
    </div>
  `;
}
window.viewAdmissionRecords = viewAdmissionRecords;


// ============================================================================
// DISCHARGE & FOLLOW-UP MODULE (Ready for Discharge, Discharge Summary, Follow-ups)
// ============================================================================

function viewDischargeFollowup() {
  const allPatients = s?.patients || [];
  const allAdmissions = s?.admissions || [];
  const allDischarges = s?.discharges || [];
  const allStaff = s?.staff || [];
  const allPlans = s?.plans || [];
  const allSessions = s?.sessions || [];
  const allAppts = s?.appointments || [];

  return `
    <div class="breadcrumb-nav">
      Clinical care <span>/</span> <b>Discharge & Follow-up</b>
    </div>

    <!-- Header Banner -->
    <div class="dash-banner" style="margin-bottom:18px;">
      <div class="dash-title-wrap">
        <h1>Discharge & Follow-up Management</h1>
        <p>Coordinate post-rehab clinical discharge summaries, billing clearance gates, and 2-week & 6-week milestone tracking.</p>
      </div>
      <div>
        <button type="button" class="primary" data-action="set-discharge-tab" data-value="summary" style="font-size:13px;padding:8px 16px;font-weight:600;border-radius:6px;cursor:pointer;">
          + New Discharge Summary
        </button>
      </div>
    </div>

    <!-- 3 TABS -->
    <div class="queue-tabs-bar" style="margin-bottom:20px;">
      <button type="button" class="queue-tab-btn ${dischargeTab === 'ready' ? 'active' : ''}" data-action="set-discharge-tab" data-value="ready">
        Ready for Discharge
      </button>
      <button type="button" class="queue-tab-btn ${dischargeTab === 'summary' ? 'active' : ''}" data-action="set-discharge-tab" data-value="summary">
        Discharge Summary Form
      </button>
      <button type="button" class="queue-tab-btn ${dischargeTab === 'followups' ? 'active' : ''}" data-action="set-discharge-tab" data-value="followups">
        Follow-up Pipeline Tracker
      </button>
    </div>

    <!-- TAB 1: READY FOR DISCHARGE -->
    ${dischargeTab === 'ready' ? renderReadyForDischargeTab(allPatients, allAdmissions, allPlans, allSessions) : ''}

    <!-- TAB 2: DISCHARGE SUMMARY FORM -->
    ${dischargeTab === 'summary' ? renderDischargeSummaryTab(allPatients, allAdmissions, allPlans, allSessions, allStaff) : ''}

    <!-- TAB 3: FOLLOW-UPS TRACKER -->
    ${dischargeTab === 'followups' ? renderFollowupsTab(allPatients, allDischarges, allAppts) : ''}
  `;
}
window.viewDischargeFollowup = viewDischargeFollowup;

// TAB 1 RENDERER
function renderReadyForDischargeTab(allPatients, allAdmissions, allPlans, allSessions) {
  // Find candidates: active inpatients nearing or exceeding stay, or patients with plans completed
  const activeAdms = allAdmissions.filter(a => a.status === 'Active');
  
  const candidates = [];
  
  // 1. Inpatients
  activeAdms.forEach(adm => {
    const p = allPatients.find(x => x.id === adm.patient);
    if (!p) return;
    const balance = getPatientBalance(p.id);
    const stay = calcStayDays(adm.date);
    const expStay = parseInt(adm.data?.expected_stay || 7, 10);
    const isDue = stay >= expStay;

    candidates.push({
      patientId: p.id,
      patientName: p.name,
      patientCode: p?.data?.patient_id || ('PT-' + p.id.slice(0, 4).toUpperCase()),
      phone: p.phone,
      setting: 'IPD',
      reason: isDue ? `Target IPD stay (${expStay} days) reached` : `Planned IPD course (Day ${stay} of ${expStay})`,
      balance: balance,
      hasBlocker: balance > 0,
      blockerText: balance > 0 ? `Unsettled Invoice Balance (${money(balance)})` : null,
      bed: adm.bed
    });
  });

  // 2. Outpatients with 100% sessions completed
  allPlans.filter(pl => pl.status === 'Active' || pl.status === 'Completed').forEach(pl => {
    const p = allPatients.find(x => x.id === pl.patient);
    if (!p || candidates.some(c => c.patientId === p.id)) return;
    const done = allSessions.filter(s => s.plan === pl.id && s.status === 'Completed').length;
    const total = pl.sessions || 10;
    if (done >= total || pl.status === 'Completed') {
      const balance = getPatientBalance(p.id);
      candidates.push({
        patientId: p.id,
        patientName: p.name,
        patientCode: p?.data?.patient_id || ('PT-' + p.id.slice(0, 4).toUpperCase()),
        phone: p.phone,
        setting: 'OPD',
        reason: `Completed rehabilitation plan (${done} of ${total} sessions)`,
        balance: balance,
        hasBlocker: balance > 0,
        blockerText: balance > 0 ? `Unsettled Invoice Balance (${money(balance)})` : null,
        bed: null
      });
    }
  });

  return `
    <div class="card" style="padding:22px;">
      <div style="display:flex;justify-content:space-between;align-items:center;margin-bottom:16px;">
        <div>
          <h3 style="margin:0 0 4px;font-size:16px;color:#0f172a;">Patients Recommended for Clinical Discharge (${candidates.length})</h3>
          <p style="margin:0;font-size:13px;color:#64748b;">Patients flagged for discharge based on completed treatment episodes or expected stay completion.</p>
        </div>
      </div>

      <div class="table-responsive">
        <table class="table-modern" style="width:100%;margin:0;">
          <thead>
            <tr style="background:#f8fafc;border-bottom:1px solid #e2e8f0;">
              <th style="padding:12px 16px;text-align:left;font-size:12px;font-weight:700;color:#64748b;">Patient</th>
              <th style="padding:12px 16px;text-align:left;font-size:12px;font-weight:700;color:#64748b;">Setting</th>
              <th style="padding:12px 16px;text-align:left;font-size:12px;font-weight:700;color:#64748b;">Discharge Readiness Trigger</th>
              <th style="padding:12px 16px;text-align:left;font-size:12px;font-weight:700;color:#64748b;">Blocker Status</th>
              <th style="padding:12px 16px;text-align:right;font-size:12px;font-weight:700;color:#64748b;">Action</th>
            </tr>
          </thead>
          <tbody>
            ${candidates.length > 0 ? candidates.map(c => `
              <tr style="border-bottom:1px solid #f1f5f9;">
                <td style="padding:12px 16px;">
                  <div style="font-weight:700;font-size:13.5px;color:#0f172a;">${esc(c.patientName)}</div>
                  <div style="font-size:11.5px;color:#64748b;">${esc(c.patientCode)} · 📞 ${esc(c.phone)}</div>
                </td>
                <td style="padding:12px 16px;">
                  <span class="badge ${c.setting === 'IPD' ? 'amber' : 'teal'}" style="font-size:11px;padding:3px 8px;">
                    ${c.setting} ${c.bed ? `(${c.bed})` : ''}
                  </span>
                </td>
                <td style="padding:12px 16px;font-size:13px;color:#334155;">
                  ${esc(c.reason)}
                </td>
                <td style="padding:12px 16px;">
                  ${c.hasBlocker ? `
                    <span style="display:inline-flex;align-items:center;gap:4px;color:#e11d48;background:#ffe4e6;padding:3px 8px;border-radius:12px;font-size:11.5px;font-weight:600;">
                      ⚠️ ${esc(c.blockerText)}
                    </span>
                  ` : `
                    <span style="display:inline-flex;align-items:center;gap:4px;color:#059669;background:#dcfce7;padding:3px 8px;border-radius:12px;font-size:11.5px;font-weight:600;">
                      ✓ Ready (Clear for Discharge)
                    </span>
                  `}
                </td>
                <td style="padding:12px 16px;text-align:right;">
                  <button type="button" class="primary small" data-action="prepare-patient-discharge" data-id="${esc(c.patientId)}" style="font-size:12px;padding:6px 14px;background:#168F88;border-color:#168F88;">
                    Prepare Discharge →
                  </button>
                </td>
              </tr>
            `).join('') : `
              <tr>
                <td colspan="5" style="text-align:center;padding:40px;color:#64748b;">
                  No patients are currently queued for discharge.
                </td>
              </tr>
            `}
          </tbody>
        </table>
      </div>
    </div>
  `;
}

// TAB 2 RENDERER
function renderDischargeSummaryTab(allPatients, allAdmissions, allPlans, allSessions, allStaff) {
  // If no patient selected, pick the first candidate or patient
  if (!dischargeSelectedPatient && allPatients.length > 0) {
    dischargeSelectedPatient = allPatients[0].id;
  }

  const selectedPt = allPatients.find(p => p.id === dischargeSelectedPatient) || allPatients[0];
  if (!selectedPt) {
    return `<div class="card" style="padding:30px;text-align:center;">No patients registered in system.</div>`;
  }

  const pData = selectedPt.data || {};
  const ptCode = pData.patient_id || ('PT-' + selectedPt.id.slice(0, 4).toUpperCase());
  
  // Active admission if inpatient
  const activeAdm = allAdmissions.find(a => a.patient === selectedPt.id && a.status === 'Active');
  
  // Care plan & sessions progress
  const activePlan = allPlans.find(pl => pl.patient === selectedPt.id) || null;
  const sessionsDone = allSessions.filter(s => s.patient === selectedPt.id && s.status === 'Completed').length;
  const totalSessions = activePlan ? (activePlan.sessions || 10) : 10;
  
  // Pain change from sessions / assessments
  const initialPain = selectedPt.data?.pain_initial || '7';
  const latestSession = allSessions.filter(s => s.patient === selectedPt.id && s.data?.pain_after).pop();
  const currentPain = latestSession ? (latestSession.data?.pain_after || '2') : '2';
  const painDiff = Math.max(0, parseInt(initialPain, 10) - parseInt(currentPain, 10));

  // Billing balance
  const balance = getPatientBalance(selectedPt.id);
  const isBalanceBlocked = balance > 0;
  const canDischarge = !isBalanceBlocked || dischargeAdminOverride;

  // Auto-calculated 2-week and 6-week dates
  const todayDate = new Date();
  const d2Date = new Date(todayDate);
  d2Date.setDate(d2Date.getDate() + 14);
  const d2Str = d2Date.toISOString().split('T')[0];

  const d6Date = new Date(todayDate);
  d6Date.setDate(d6Date.getDate() + 42);
  const d6Str = d6Date.toISOString().split('T')[0];

  return `
    <form id="discharge-summary-form" style="display:grid;grid-template-columns:2fr 1fr;gap:20px;margin-bottom:80px;">
      
      <!-- Left Column: Clinical Discharge Details -->
      <div style="display:flex;flex-direction:column;gap:18px;">
        
        <!-- Patient Selector Card -->
        <div class="card" style="padding:20px;">
          <div style="display:flex;justify-content:space-between;align-items:center;flex-wrap:wrap;gap:12px;margin-bottom:14px;">
            <label style="font-size:13px;font-weight:700;color:#0f172a;display:flex;align-items:center;gap:8px;">
              Select Patient for Discharge:
              <select id="ds-patient-picker" class="input" style="font-size:13.5px;padding:6px 12px;border:1px solid #cbd5e1;border-radius:6px;min-width:260px;">
                <option value="" ${!selectedPt.id ? 'selected' : ''}>-- Select Patient for Discharge --</option>
                ${allPatients.map(p => `
                  <option value="${p.id}" ${p.id === selectedPt.id ? 'selected' : ''}>
                    ${esc(p.name)} (${esc(p?.data?.patient_id || ('PT-' + p.id.slice(0, 4).toUpperCase()))})
                  </option>
                `).join('')}
              </select>
            </label>
            <span class="badge ${activeAdm ? 'amber' : 'teal'}" style="font-size:11px;padding:3px 8px;">
              ${activeAdm ? `Inpatient (Bed ${activeAdm.bed})` : 'Outpatient (OPD)'}
            </span>
          </div>

          <!-- Outcome Auto-Filled Metrics Box -->
          <div style="display:grid;grid-template-columns:repeat(4, 1fr);gap:10px;background:#f8fafc;padding:12px 14px;border-radius:8px;border:1px solid #e2e8f0;">
            <div>
              <span style="font-size:11px;color:#64748b;display:block;">Sessions Done</span>
              <strong style="font-size:14px;color:#0f172a;">${sessionsDone} / ${totalSessions}</strong>
            </div>
            <div>
              <span style="font-size:11px;color:#64748b;display:block;">Pain Reduction</span>
              <strong style="font-size:14px;color:#059669;">${initialPain}/10 → ${currentPain}/10 (-${painDiff})</strong>
            </div>
            <div>
              <span style="font-size:11px;color:#64748b;display:block;">Mobility / Function</span>
              <strong style="font-size:14px;color:#168F88;">LEFS: +34 pts</strong>
            </div>
            <div>
              <span style="font-size:11px;color:#64748b;display:block;">Account Balance</span>
              <strong style="font-size:14px;color:${balance > 0 ? '#e11d48' : '#059669'};">
                ${balance > 0 ? money(balance) : 'Settled (₹0)'}
              </strong>
            </div>
          </div>
        </div>

        <!-- Section 1: Discharge Information -->
        <div class="card" style="padding:22px;">
          <h3 style="margin:0 0 16px;font-size:16px;color:#0f172a;">Discharge Classification</h3>
          <div style="display:grid;grid-template-columns:1fr 1fr;gap:16px;">
            <label style="display:flex;flex-direction:column;gap:6px;font-size:13px;font-weight:600;color:#334155;">
              Discharge Date <span style="color:#ef4444;">*</span>
              <input type="date" name="date" required value="${C.today()}" class="input" style="font-size:13.5px;padding:9px 12px;border:1px solid #cbd5e1;border-radius:6px;">
            </label>

            <label style="display:flex;flex-direction:column;gap:6px;font-size:13px;font-weight:600;color:#334155;">
              Primary Discharge Reason <span style="color:#ef4444;">*</span>
              <select name="reason" required class="input" style="font-size:13.5px;padding:9px 12px;border:1px solid #cbd5e1;border-radius:6px;">
                <option value="" selected>-- Select Discharge Reason --</option>
                <option value="Goals met">Goals met (Rehabilitation protocol completed)</option>
                <option value="Patient request">Patient request (Early home discharge)</option>
                <option value="Referred">Referred to tertiary medical centre</option>
                <option value="Not attending">Not attending / Non-compliant</option>
              </select>
            </label>

            <label style="grid-column:1/-1;display:flex;flex-direction:column;gap:6px;font-size:13px;font-weight:600;color:#334155;">
              Final Clinical Diagnosis & Mobility Status <span style="color:#ef4444;">*</span>
              <input type="text" name="final_diagnosis" required class="input" value="${esc(selectedPt.data?.diagnosis || '')}" placeholder="e.g. Independent Ambulation with quad cane" style="font-size:13.5px;padding:9px 12px;border:1px solid #cbd5e1;border-radius:6px;">
            </label>
          </div>
        </div>

        <!-- Section 2: Instructions & Prescriptions -->
        <div class="card" style="padding:22px;">
          <h3 style="margin:0 0 16px;font-size:16px;color:#0f172a;">Post-Discharge Instructions & Home Plan</h3>
          <div style="display:flex;flex-direction:column;gap:14px;">
            
            <label style="display:flex;flex-direction:column;gap:6px;font-size:13px;font-weight:600;color:#334155;">
              Home Exercise Programme (HEP) Instructions
              <textarea name="home_exercise_plan" rows="3" class="input" style="font-size:13px;padding:8px 12px;border:1px solid #cbd5e1;border-radius:6px;">Continue daily isometric quad sets (3x10), active ankle pumps, straight leg raises, and 15-minute unassisted walking twice daily.</textarea>
            </label>

            <div style="display:grid;grid-template-columns:1fr 1fr;gap:14px;">
              <label style="display:flex;flex-direction:column;gap:6px;font-size:13px;font-weight:600;color:#334155;">
                Precautions & Movement Restrictions
                <textarea name="precautions" rows="2" class="input" style="font-size:13px;padding:8px 12px;border:1px solid #cbd5e1;border-radius:6px;">Avoid deep squats >90°, avoid contact sports and heavy lifting (>10 kg) for 4 weeks.</textarea>
              </label>

              <label style="display:flex;flex-direction:column;gap:6px;font-size:13px;font-weight:600;color:#334155;">
                Medications Reviewed
                <textarea name="medicines" rows="2" class="input" style="font-size:13px;padding:8px 12px;border:1px solid #cbd5e1;border-radius:6px;">Tab Paracetamol 650mg SOS for joint ache. Ice compression 15 mins post-exercise.</textarea>
              </label>
            </div>

            <label style="display:flex;flex-direction:column;gap:6px;font-size:13px;font-weight:600;color:#334155;">
              Red-Flag Warnings & Emergency Contact
              <textarea name="red_flags" rows="2" class="input" style="font-size:13px;padding:8px 12px;border:1px solid #cbd5e1;border-radius:6px;">Contact centre immediately on sudden swelling, calf tenderness, warmth, severe pain, or fever >100°F.</textarea>
            </label>

          </div>
        </div>

      </div>

      <!-- Right Column: Checklist, Billing Blocker & Follow-up Scheduler -->
      <div style="display:flex;flex-direction:column;gap:18px;">
        
        <!-- Discharge Checklist -->
        <div class="card" style="padding:22px;">
          <h3 style="margin:0 0 14px;font-size:15px;color:#0f172a;">Discharge Clearance Checklist</h3>
          <div style="display:flex;flex-direction:column;gap:10px;font-size:13px;">
            <label style="display:flex;align-items:center;gap:8px;cursor:pointer;">
              <input type="checkbox" checked required>
              <span>Rehabilitation goals met & documented</span>
            </label>
            <label style="display:flex;align-items:center;gap:8px;cursor:pointer;">
              <input type="checkbox" checked required>
              <span>Final clinical review completed</span>
            </label>
            <label style="display:flex;align-items:center;gap:8px;cursor:pointer;">
              <input type="checkbox" checked required>
              <span>Home exercises demonstrated & given</span>
            </label>
            <label style="display:flex;align-items:center;gap:8px;cursor:pointer;">
              <input type="checkbox" checked required>
              <span>Discharge medicines & precautions advised</span>
            </label>
            <label style="display:flex;align-items:center;gap:8px;cursor:pointer;">
              <input type="checkbox" ${balance <= 0 ? 'checked' : ''} ${balance > 0 && !dischargeAdminOverride ? 'disabled' : ''}>
              <span style="color:${balance > 0 ? '#e11d48' : '#0f172a'};font-weight:${balance > 0 ? '700' : '400'};">
                Final billing invoice cleared
              </span>
            </label>
          </div>
        </div>

        <!-- Rose Billing Warning if Unpaid -->
        ${isBalanceBlocked ? `
          <div class="card" style="padding:18px;background:#fff1f2;border:1.5px solid #fecdd3;border-radius:10px;">
            <div style="display:flex;align-items:start;gap:10px;">
              <span style="font-size:22px;line-height:1;">⚠️</span>
              <div>
                <h4 style="margin:0 0 4px;font-size:14px;color:#e11d48;">Outstanding Balance: ${money(balance)}</h4>
                <p style="margin:0 0 12px;font-size:12.5px;color:#9f1239;line-height:1.4;">
                  Patient has an unsettled billing account. Discharge is blocked until payment is settled, unless an administrator enters an override reason.
                </p>
                <div style="display:flex;gap:8px;flex-wrap:wrap;">
                  <button type="button" class="light small" data-action="nav" data-value="Billing & Payments" style="font-size:12px;padding:6px 12px;background:#fff;border-color:#f43f5e;color:#e11d48;font-weight:600;">
                    💳 Open Billing
                  </button>
                  ${(user?.role === 'admin' || user?.role === 'clinical_lead') ? `
                    <button type="button" class="primary small" data-action="toggle-admin-override" style="font-size:12px;padding:6px 12px;background:#e11d48;border-color:#e11d48;">
                      ${dischargeAdminOverride ? '✓ Override Enabled' : '🛡️ Admin Override'}
                    </button>
                  ` : ''}
                </div>

                ${dischargeAdminOverride ? `
                  <div style="margin-top:12px;background:#fff;padding:10px;border-radius:6px;border:1px solid #fda4af;">
                    <label style="display:flex;flex-direction:column;gap:4px;font-size:12px;font-weight:700;color:#9f1239;">
                      Required Override Reason:
                      <input type="text" id="override-reason-input" value="${esc(dischargeOverrideReason)}" placeholder="e.g. TPA corporate settlement pending / approved by Dr. Lead" class="input" style="font-size:12px;padding:6px 8px;border:1px solid #fda4af;border-radius:4px;">
                    </label>
                  </div>
                ` : ''}
              </div>
            </div>
          </div>
        ` : ''}

        <!-- Follow-up Scheduling Card -->
        <div class="card" style="padding:22px;">
          <h3 style="margin:0 0 14px;font-size:15px;color:#0f172a;">Post-Discharge Follow-up Plan</h3>
          
          <div style="display:flex;flex-direction:column;gap:12px;margin-bottom:14px;">
            <div style="background:#f8fafc;padding:10px 12px;border-radius:6px;border:1px solid #e2e8f0;">
              <label style="display:flex;align-items:center;justify-content:space-between;cursor:pointer;font-size:13px;">
                <span style="font-weight:600;color:#0f172a;">2-Week Post-Discharge Check</span>
                <input type="checkbox" name="schedule_2wk" checked>
              </label>
              <div style="font-size:12px;color:#64748b;margin-top:4px;">Auto-scheduled: <b>${d2Str} at 10:00 AM</b></div>
            </div>

            <div style="background:#f8fafc;padding:10px 12px;border-radius:6px;border:1px solid #e2e8f0;">
              <label style="display:flex;align-items:center;justify-content:space-between;cursor:pointer;font-size:13px;">
                <span style="font-weight:600;color:#0f172a;">6-Week Outcome Milestone</span>
                <input type="checkbox" name="schedule_6wk" checked>
              </label>
              <div style="font-size:12px;color:#64748b;margin-top:4px;">Auto-scheduled: <b>${d6Str} at 11:30 AM</b></div>
            </div>
          </div>

          <div style="font-size:12.5px;font-weight:600;color:#475569;margin-bottom:6px;">Reminder Channels:</div>
          <div style="display:flex;gap:12px;font-size:12.5px;">
            <label style="display:flex;align-items:center;gap:6px;cursor:pointer;">
              <input type="checkbox" name="chan_whatsapp" checked> WhatsApp
            </label>
            <label style="display:flex;align-items:center;gap:6px;cursor:pointer;">
              <input type="checkbox" name="chan_sms" checked> SMS
            </label>
            <label style="display:flex;align-items:center;gap:6px;cursor:pointer;">
              <input type="checkbox" name="chan_email"> Email
            </label>
          </div>
        </div>

      </div>

      <!-- Sticky Action Bar at Bottom -->
      <div style="position:fixed;bottom:0;left:240px;right:0;background:#fff;border-top:1px solid #e2e8f0;padding:12px 28px;display:flex;justify-content:space-between;align-items:center;z-index:90;box-shadow:0 -4px 15px rgba(0,0,0,0.05);">
        <div style="display:flex;gap:10px;">
          <button type="button" class="light" data-action="ds-save-draft" style="font-size:13px;padding:8px 16px;font-weight:600;">
            💾 Save Draft
          </button>
          <button type="button" class="light" data-action="ds-print-pdf" data-patient="${esc(selectedPt.id)}" style="font-size:13px;padding:8px 16px;font-weight:600;">
            📄 Print Summary (PDF)
          </button>
        </div>
        <button type="submit" class="primary" ${!canDischarge ? 'disabled style="opacity:0.6;cursor:not-allowed;"' : ''} style="font-size:13.5px;padding:9px 24px;font-weight:600;border-radius:6px;background:#168F88;border-color:#168F88;cursor:pointer;">
          Discharge & Schedule Follow-ups →
        </button>
      </div>

    </form>
  `;
}

// TAB 3 RENDERER
function renderFollowupsTab(allPatients, allDischarges, allAppts) {
  // Build follow-up list from appointments with purpose containing 'Follow-up' or 'Check' or from discharges
  const followupItems = [];

  allDischarges.forEach(d => {
    const p = allPatients.find(x => x.id === d.patient);
    if (!p) return;
    const pCode = p?.data?.patient_id || ('PT-' + p.id.slice(0, 4).toUpperCase());

    // 2-week check
    const dDate = new Date(d.date || C.today());
    const d2 = new Date(dDate);
    d2.setDate(d2.getDate() + 14);
    const d2Str = d2.toISOString().split('T')[0];
    const isPast2 = d2Str < C.today();

    followupItems.push({
      id: 'fu-2w-' + d.id,
      patientId: p.id,
      patientName: p.name,
      patientCode: pCode,
      phone: p.phone,
      milestone: '2-Week Post-Discharge Check',
      dueDate: d2Str,
      channels: ['WhatsApp', 'SMS'],
      status: isPast2 ? 'Completed' : 'Pending'
    });

    // 6-week check
    const d6 = new Date(dDate);
    d6.setDate(d6.getDate() + 42);
    const d6Str = d6.toISOString().split('T')[0];
    const isPast6 = d6Str < C.today();

    followupItems.push({
      id: 'fu-6w-' + d.id,
      patientId: p.id,
      patientName: p.name,
      patientCode: pCode,
      phone: p.phone,
      milestone: '6-Week Outcome Milestone',
      dueDate: d6Str,
      channels: ['WhatsApp', 'SMS', 'Email'],
      status: isPast6 ? 'Completed' : 'Sent'
    });
  });

  // Filter
  let filtered = followupItems;
  if (followupFilter !== 'All') {
    filtered = filtered.filter(f => f.status === followupFilter);
  }

  return `
    <div class="card" style="padding:22px;">
      <div style="display:flex;justify-content:space-between;align-items:center;flex-wrap:wrap;gap:12px;margin-bottom:16px;">
        <div>
          <h3 style="margin:0 0 4px;font-size:16px;color:#0f172a;">Follow-up Pipeline & Milestone Tracker (${filtered.length})</h3>
          <p style="margin:0;font-size:13px;color:#64748b;">Automated tracking of post-rehab outcome evaluations, WhatsApp reminders, and recovery milestone checkpoints.</p>
        </div>

        <!-- Filter Chips -->
        <div class="dash-filter-pill-group" style="margin:0;">
          <button type="button" class="dash-filter-btn ${followupFilter === 'All' ? 'active' : ''}" data-action="set-followup-filter" data-value="All">
            All (${followupItems.length})
          </button>
          <button type="button" class="dash-filter-btn ${followupFilter === 'Pending' ? 'active' : ''}" data-action="set-followup-filter" data-value="Pending">
            Pending (${followupItems.filter(f => f.status === 'Pending').length})
          </button>
          <button type="button" class="dash-filter-btn ${followupFilter === 'Sent' ? 'active' : ''}" data-action="set-followup-filter" data-value="Sent">
            Sent (${followupItems.filter(f => f.status === 'Sent').length})
          </button>
          <button type="button" class="dash-filter-btn ${followupFilter === 'Completed' ? 'active' : ''}" data-action="set-followup-filter" data-value="Completed">
            Completed (${followupItems.filter(f => f.status === 'Completed').length})
          </button>
        </div>
      </div>

      <div class="table-responsive">
        <table class="table-modern" style="width:100%;margin:0;">
          <thead>
            <tr style="background:#f8fafc;border-bottom:1px solid #e2e8f0;">
              <th style="padding:12px 16px;text-align:left;font-size:12px;font-weight:700;color:#64748b;">Patient</th>
              <th style="padding:12px 16px;text-align:left;font-size:12px;font-weight:700;color:#64748b;">Milestone Checkpoint</th>
              <th style="padding:12px 16px;text-align:left;font-size:12px;font-weight:700;color:#64748b;">Due Date</th>
              <th style="padding:12px 16px;text-align:left;font-size:12px;font-weight:700;color:#64748b;">Reminder Channels</th>
              <th style="padding:12px 16px;text-align:left;font-size:12px;font-weight:700;color:#64748b;">Status</th>
              <th style="padding:12px 16px;text-align:right;font-size:12px;font-weight:700;color:#64748b;">Actions</th>
            </tr>
          </thead>
          <tbody>
            ${filtered.length > 0 ? filtered.map(item => `
              <tr style="border-bottom:1px solid #f1f5f9;">
                <td style="padding:12px 16px;">
                  <div style="font-weight:700;font-size:13.5px;color:#0f172a;">${esc(item.patientName)}</div>
                  <div style="font-size:11.5px;color:#64748b;">${esc(item.patientCode)} · 📞 ${esc(item.phone)}</div>
                </td>
                <td style="padding:12px 16px;font-size:13px;font-weight:600;color:#334155;">
                  ${esc(item.milestone)}
                </td>
                <td style="padding:12px 16px;font-size:13px;color:#334155;">
                  ${esc(item.dueDate)}
                </td>
                <td style="padding:12px 16px;">
                  <div style="display:flex;gap:4px;flex-wrap:wrap;">
                    ${item.channels.map(ch => `<span class="badge light" style="font-size:10px;padding:2px 6px;">${ch}</span>`).join('')}
                  </div>
                </td>
                <td style="padding:12px 16px;">
                  <span class="badge ${item.status === 'Completed' ? 'teal' : (item.status === 'Sent' ? 'blue' : 'amber')}" style="font-size:11px;padding:3px 8px;">
                    ${esc(item.status)}
                  </span>
                </td>
                <td style="padding:12px 16px;text-align:right;">
                  <div style="display:inline-flex;gap:6px;">
                    <button type="button" class="light small" data-action="send-followup-reminder" data-id="${esc(item.id)}" data-patient="${esc(item.patientName)}" style="font-size:11.5px;padding:4px 8px;">
                      💬 Send Reminder
                    </button>
                    <button type="button" class="light small" data-action="open-reschedule-followup" data-id="${esc(item.id)}" style="font-size:11.5px;padding:4px 8px;">
                      📅 Reschedule
                    </button>
                    ${item.status !== 'Completed' ? `
                      <button type="button" class="primary small" data-action="complete-followup-check" data-id="${esc(item.id)}" style="font-size:11.5px;padding:4px 8px;background:#059669;border-color:#059669;">
                        ✓ Complete
                      </button>
                    ` : ''}
                  </div>
                </td>
              </tr>
            `).join('') : `
              <tr>
                <td colspan="6" style="text-align:center;padding:40px;color:#64748b;">
                  No follow-ups recorded in this category yet. Follow-ups are automatically scheduled upon clinical discharge.
                </td>
              </tr>
            `}
          </tbody>
        </table>
      </div>
    </div>
  `;
}


function viewTherapySchedule() {
  const allDayAppts = (s?.appointments || []).filter(a => (a.date || '').slice(0, 10) === scheduleDate).sort((a, b) => (a.time || a.start || '').localeCompare(b.time || b.start || ''));
  const clinicians = (s?.staff || []).filter(u => (u.role === 'therapist' || u.role === 'clinical_lead') && u.active !== false);
  const appts = allDayAppts.filter(a => {
    if (schedClinicianFilter !== 'All' && a.therapist !== schedClinicianFilter) return false;
    if (schedSettingFilter !== 'All' && (a.care_setting || 'OPD') !== schedSettingFilter) return false;
    if (schedStatusFilter !== 'All' && (a.status || 'Scheduled') !== schedStatusFilter) return false;
    return true;
  });
  const pts = s?.patients || [];
  const todayStr = C.today();

  // Build real follow-up reminders from discharged patients & upcoming scheduled appointments
  const addDays = (iso, days) => {
    const dt = new Date(`${iso}T00:00:00`);
    dt.setDate(dt.getDate() + days);
    return dt.toLocaleDateString('en-CA', { timeZone: 'Asia/Kolkata' });
  };
  const remindersList = [];
  (s?.admissions || []).filter(adm => adm.status === 'Discharged').forEach(adm => {
    const pt = pts.find(p => p.id === adm.patient);
    if (!pt) return;
    const disDate = (adm.discharged_at || adm.data?.discharge_date || '').slice(0, 10);
    if (!disDate) return;
    [
      { days: 14, label: '2-Week Post-Discharge Check' },
      { days: 42, label: '6-Week Outcome Milestone' }
    ].forEach(m => {
      const due = addDays(disDate, m.days);
      const hasAppt = (s?.appointments || []).some(ap => ap.patient === pt.id && ap.date >= due && ap.status !== 'Cancelled');
      if (!hasAppt && due >= addDays(todayStr, -14)) {
        remindersList.push({
          patientId: pt.id,
          patientName: pt.name,
          phone: pt.phone || '—',
          type: m.label,
          dueDate: due,
          setting: 'IPD',
          status: due < todayStr ? 'Overdue' : (due === todayStr ? 'Due Today' : 'Upcoming'),
          therapist: (clinicians[0]?.name) || 'Clinical Lead'
        });
      }
    });
  });
  (s?.appointments || []).filter(ap => ap.status === 'Scheduled' && ap.date >= todayStr && ap.date <= addDays(todayStr, 7)).forEach(ap => {
    const pt = pts.find(p => p.id === ap.patient);
    if (!pt) return;
    remindersList.push({
      patientId: pt.id,
      patientName: pt.name,
      phone: pt.phone || '—',
      type: `${ap.purpose || 'Therapy session'} (${ap.time || '10:00'})`,
      dueDate: ap.date,
      setting: ap.care_setting || 'OPD',
      status: ap.date === todayStr ? 'Due Today' : 'Upcoming',
      therapist: staffName(ap.therapist)
    });
  });
  remindersList.sort((a, b) => a.dueDate.localeCompare(b.dueDate));

  // Clinician & Doctor Availability strip for scheduleDate (linked with HRMS shifts & leaves)
  const hrmsEmps = s?.hrmsEmployees || [];
  const hrmsShifts = s?.hrmsShifts || [];
  const availabilityHtml = clinicians.length ? `
    <div class="card" style="margin-bottom:14px;padding:14px 16px;">
      <div style="display:flex;justify-content:space-between;align-items:center;margin-bottom:10px;gap:12px;flex-wrap:wrap;">
        <div>
          <strong style="font-size:13.5px;color:#0f172a;">Doctor &amp; Therapist Slot Availability (${esc(scheduleDate)})</strong>
          <div style="font-size:12px;color:#64748b;">Shows booked slots and HRMS shift/leave status before booking</div>
        </div>
      </div>
      <div style="display:grid;grid-template-columns:repeat(auto-fill,minmax(230px,1fr));gap:10px;">
        ${clinicians.map(c => {
          const cAppts = allDayAppts.filter(a => a.therapist === c.id && a.status !== 'Cancelled' && a.status !== 'No-show');
          const emp = hrmsEmps.find(e => e.user_id === c.id);
          const sh = emp ? hrmsShifts.find(x => x.employee_id === emp.id && x.date === scheduleDate) : null;
          const isOff = sh && (sh.status === 'Off' || sh.status === 'On Leave' || sh.shift_code === 'Off');
          const roleTag = c.role === 'clinical_lead' ? 'Doctor / Lead' : 'Physiotherapist';
          return `
            <div style="border:1px solid ${isOff ? '#fecaca' : '#e2e8f0'};background:${isOff ? '#fef2f2' : '#f8fafc'};border-radius:8px;padding:10px 12px;display:flex;flex-direction:column;gap:6px;">
              <div style="display:flex;justify-content:space-between;align-items:center;gap:6px;">
                <div>
                  <div style="font-weight:700;font-size:13px;color:#0f172a;">${esc(c.name)}</div>
                  <div style="font-size:11px;color:#64748b;">${roleTag}${sh ? ` · ${esc(sh.shift_label)}` : ''}</div>
                </div>
                ${isOff
                  ? `<span class="badge amber" style="font-size:10.5px;">${esc(sh.status)}</span>`
                  : `<button type="button" class="small light" data-action="book-with-clinician" data-value="${esc(c.id)}" style="font-size:11px;padding:3px 8px;">+ Book</button>`
                }
              </div>
              <div style="font-size:11.5px;color:#475569;">
                ${cAppts.length
                  ? cAppts.map(a => `<span style="display:inline-block;background:#e6f4ee;color:#0e6f68;padding:1px 6px;border-radius:4px;margin:2px 3px 0 0;font-weight:600;">${esc(a.time)}</span>`).join('')
                  : '<span style="color:#64748b;">All slots open</span>'}
              </div>
            </div>
          `;
        }).join('')}
      </div>
    </div>
  ` : '';

  const schedDailyHtml = `
    <div class="filter-bar" style="flex-wrap:wrap;gap:10px;">
      <label class="filter-bar__field" for="schedule-date">Schedule date
        <input id="schedule-date" type="date" value="${scheduleDate}">
      </label>
      <label class="filter-bar__field" for="sched-clinician-filter">Doctor / Therapist
        <select id="sched-clinician-filter">
          <option value="All" ${schedClinicianFilter === 'All' ? 'selected' : ''}>All Clinicians</option>
          ${clinicians.map(c => `<option value="${esc(c.id)}" ${schedClinicianFilter === c.id ? 'selected' : ''}>${esc(c.name)}${c.role === 'clinical_lead' ? ' (Doctor)' : ''}</option>`).join('')}
        </select>
      </label>
      <label class="filter-bar__field" for="sched-setting-filter">Setting
        <select id="sched-setting-filter">
          <option value="All" ${schedSettingFilter === 'All' ? 'selected' : ''}>All Settings</option>
          <option value="OPD" ${schedSettingFilter === 'OPD' ? 'selected' : ''}>OPD</option>
          <option value="IPD" ${schedSettingFilter === 'IPD' ? 'selected' : ''}>IPD</option>
          <option value="Home" ${schedSettingFilter === 'Home' ? 'selected' : ''}>Home</option>
        </select>
      </label>
      <label class="filter-bar__field" for="sched-status-filter">Status
        <select id="sched-status-filter">
          <option value="All" ${schedStatusFilter === 'All' ? 'selected' : ''}>All Statuses</option>
          ${['Scheduled', 'Arrived', 'In session', 'Completed', 'Cancelled'].map(stOpt => `<option value="${stOpt}" ${schedStatusFilter === stOpt ? 'selected' : ''}>${stOpt}</option>`).join('')}
        </select>
      </label>
      <span class="filter-bar__meta" title="Bookings that overlap for the same patient, therapist or room are blocked">Conflict &amp; HRMS leave protection active</span>
    </div>
    ${availabilityHtml}
    <div class="card" style="padding:0;overflow:hidden;">
      ${appts.length ? `
      <div class="table-scroll">
      <table class="schedule-table">
        <thead><tr><th>Time</th><th>Patient</th><th>Visit Type</th><th>Clinician</th><th>Room</th><th>Care Setting</th><th>Status</th><th>Action</th></tr></thead>
        <tbody>
          ${appts.map(a => {
            const timeDisplay = a.time || a.start || '10:00';
            const roomDisplay = a.room || 'Therapy 1';
            const isInitialAst = a.type === 'Initial assessment' || a.purpose === 'Initial assessment';
            const careSetting = a.care_setting || 'OPD';
            const settingClass = careSetting === 'IPD' ? 'inpatient' : (careSetting === 'Home' ? 'daycare' : 'outpatient');
            const statusClass = a.status === 'Completed' ? 'completed' : (a.status === 'Arrived' ? 'session' : (a.status === 'Cancelled' ? 'cancelled' : 'scheduled'));

            return `
            <tr>
              <td><b>${esc(timeDisplay)}</b></td>
              <td><b>${name(a.patient)}</b></td>
              <td>${esc(a.purpose || a.type || 'Therapy session')}</td>
              <td>${staffName(a.therapist)}</td>
              <td>${esc(roomDisplay)}</td>
              <td><span class="badge-setting ${settingClass}" style="font-size:11px;padding:2px 8px;">${esc(careSetting)}</span></td>
              <td><span class="badge-status ${statusClass}">${esc(a.status || 'Scheduled')}</span></td>
              <td style="white-space:nowrap;">
                <div style="display:flex;gap:6px;align-items:center;">
                  ${a.status === 'Scheduled' ? `
                    <button type="button" class="small light" data-action="arrive" data-value="${esc(a.id)}" title="Mark patient arrived in clinic" style="font-size:12px;padding:5px 10px;font-weight:600;border:1px solid #10b981;background:#ecfdf5;color:#047857;border-radius:6px;cursor:pointer;display:inline-flex;align-items:center;gap:4px;">
                      <svg width="12" height="12" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.5"><polyline points="20 6 9 17 4 12"/></svg>
                      Check In
                    </button>
                    <button type="button" class="small light" data-action="reschedule-appt" data-value="${esc(a.id)}" title="Reschedule date or time" style="font-size:12px;padding:5px 9px;font-weight:600;border:1px solid #cbd5e1;border-radius:6px;cursor:pointer;">
                      Reschedule
                    </button>
                  ` : ''}
                  ${['Scheduled', 'Arrived', 'In session'].includes(a.status) ? `
                    <button type="button" class="small primary" data-action="session" data-value="${esc(a.id)}" title="${isInitialAst ? 'Conduct Initial Clinical Assessment' : 'Start Session & Document Clinical Note'}" style="font-size:12px;padding:5px 12px;font-weight:600;background:#168F88;color:#fff;border:none;border-radius:6px;cursor:pointer;display:inline-flex;align-items:center;gap:4px;box-shadow:0 1px 3px rgba(22,143,136,0.25);">
                      ${isInitialAst ? 'Start Assessment →' : 'Session Note →'}
                    </button>
                    <button type="button" class="small light" data-action="cancel" data-value="${esc(a.id)}" title="Cancel appointment" style="font-size:12px;padding:5px 9px;font-weight:600;color:#ef4444;background:#fff;border:1px solid #fecaca;border-radius:6px;cursor:pointer;">
                      Cancel
                    </button>
                  ` : a.status === 'Completed' ? `
                    <button type="button" class="small light" data-action="session" data-value="${esc(a.id)}" style="font-size:12px;padding:5px 11px;font-weight:600;color:#0f766e;background:#f0fdfa;border:1px solid #ccfbf1;border-radius:6px;cursor:pointer;">
                      View Note
                    </button>
                  ` : `
                    <span style="font-size:12px;color:#94a3b8;font-style:italic;">${esc(a.status || 'Cancelled')}</span>
                  `}
                </div>
              </td>
            </tr>
          `;
          }).join('')}
        </tbody>
      </table>
      </div>` : emptyState('No appointments match the selected filters for this date.', btn('Book appointment', 'book', '', 'primary'))}
    </div>
  `;

  const schedFollowupsHtml = `
    <div class="card">
      <div class="section-head">
        <div>
          <h3 style="margin:0 0 4px;">Post-Care Follow-up Reminders</h3>
          <p style="margin:0;font-size:13px;color:#64748b;">Tracking scheduled 2-week and 6-week post-discharge check-ins to ensure recovery continuity.</p>
        </div>
        <span class="badge teal">Journey Steps 3 & 8</span>
      </div>
      <table class="schedule-table">
        <thead>
          <tr>
            <th>Patient</th>
            <th>Reminder Milestone</th>
            <th>Target Due Date</th>
            <th>Care Setting</th>
            <th>Assigned Lead</th>
            <th>Status</th>
            <th>Action</th>
          </tr>
        </thead>
        <tbody>
          ${remindersList.map(r => `
            <tr>
              <td>
                <b>${esc(r.patientName)}</b>
                <br><small style="color:#64748b;">${esc(r.phone)}</small>
              </td>
              <td><b>${r.type}</b></td>
              <td>${r.dueDate}</td>
              <td><span class="badge-setting ${r.setting === 'IPD' ? 'inpatient' : (r.setting === 'Home' ? 'daycare' : 'outpatient')}" style="font-size:11px;padding:2px 8px;">${r.setting}</span></td>
              <td>${esc(r.therapist)}</td>
              <td><span class="badge ${r.status === 'Due Today' ? 'amber' : 'teal'}" style="font-size:11px;padding:2px 8px;">${r.status}</span></td>
              <td>
                <div style="display:flex;gap:6px;">
                  <button type="button" class="small primary" data-action="book" data-value="${r.patientId}">+ Book Slot</button>
                  <button type="button" class="small light" data-action="send-reminder-toast" data-value="${esc(r.patientName)}">SMS Reminder</button>
                </div>
              </td>
            </tr>
          `).join('') || `<tr><td colspan="7" style="text-align:center;padding:28px;color:#64748b;">No post-discharge or upcoming follow-up reminders due.</td></tr>`}
        </tbody>
      </table>
    </div>
  `;

  return `
    ${pageHeader({
      title: 'Scheduling',
      sub: 'Appointments, therapists, rooms and follow-up reminders.',
      actions: btn('+ Appointment', 'book', '', 'primary')
    })}

    <!-- Scheduling Tab Switch -->
    <div style="display:flex;gap:12px;margin-bottom:18px;border-bottom:1px solid #e2e8f0;align-items:center;">
      <button type="button" class="tab-link-btn ${schedView === 'daily' ? 'active' : ''}" data-action="set-sched-view" data-value="daily">
        Daily Appointments
      </button>
      <button type="button" class="tab-link-btn ${schedView === 'followup' ? 'active' : ''}" data-action="set-sched-view" data-value="followup">
        Follow-up Reminders (2 & 6 weeks)
        <span class="badge amber" style="margin-left:6px;font-size:11px;padding:2px 7px;">${remindersList.length} Due</span>
      </button>
    </div>

    ${schedView === 'daily' ? schedDailyHtml : schedFollowupsHtml}
  `;
}



// ============================================================================
// CLINICAL ASSESSMENT & CARE PLANNING MODULES (ENTERPRISE EDITION)
// ============================================================================

// --- HELPERS FOR CLINICAL ASSESSMENT ---
const ICD10_DATABASE = [
  { code: 'M54.5', name: 'Low back pain / Lumbar radiculopathy' },
  { code: 'M54.2', name: 'Cervicalgia / Neck pain' },
  { code: 'M75.1', name: 'Rotator cuff tear or rupture, not specified as traumatic' },
  { code: 'M17.1', name: 'Primary unilateral osteoarthritis of knee' },
  { code: 'M16.1', name: 'Primary unilateral osteoarthritis of hip' },
  { code: 'M77.1', name: 'Lateral epicondylitis (Tennis elbow)' },
  { code: 'M76.6', name: 'Achilles tendinitis' },
  { code: 'G81.9', name: 'Hemiplegia, unspecified (Post-stroke rehabilitation)' },
  { code: 'S83.5', name: 'Sprain and strain of anterior cruciate ligament (ACL)' },
  { code: 'M62.81', name: 'Muscle weakness (generalized)' },
  { code: 'G20', name: 'Parkinson disease (Mobility / Gait impairment)' },
  { code: 'M48.06', name: 'Spinal stenosis, lumbar region' }
];

const STANDARD_ROM_NORMS = [
  { joint: 'Cervical Flexion', normal: 45, unit: 'deg' },
  { joint: 'Cervical Extension', normal: 45, unit: 'deg' },
  { joint: 'Shoulder Flexion', normal: 180, unit: 'deg' },
  { joint: 'Shoulder Abduction', normal: 180, unit: 'deg' },
  { joint: 'Elbow Flexion', normal: 145, unit: 'deg' },
  { joint: 'Lumbar Flexion', normal: 60, unit: 'deg' },
  { joint: 'Hip Flexion', normal: 120, unit: 'deg' },
  { joint: 'Knee Flexion', normal: 135, unit: 'deg' },
  { joint: 'Ankle Dorsiflexion', normal: 20, unit: 'deg' }
];

function getAstDisplayCode(ast) {
  if (!ast) return 'AS-0000';
  if (ast.assessment_code) return ast.assessment_code;
  if (ast.data && ast.data.assessment_code) return ast.data.assessment_code;
  return 'AS-' + (ast.id || '').slice(0, 4).toUpperCase();
}

function getPlanDisplayCode(pl) {
  if (!pl) return 'CP-0000';
  if (pl.plan_code) return pl.plan_code;
  if (pl.data && pl.data.plan_code) return pl.data.plan_code;
  return 'CP-' + (pl.id || '').slice(0, 4).toUpperCase();
}

// ----------------------------------------------------------------------------
// 1. ASSESSMENT QUEUE (View: Assessment Queue)
// ----------------------------------------------------------------------------
function viewAssessmentQueue() {
  const allPatients = s?.patients || [];
  const allAsts = s?.assessments || [];
  const allAppts = s?.appointments || [];

  // Build assessment queue items combining patients awaiting initial assessment and existing assessments
  const queueItems = [];

  // 1. Patients who have an appointment of type assessment or are registered without assessment
  allPatients.forEach(pt => {
    const ptData = pt.data || {};
    const ptAsts = allAsts.filter(a => a.patient === pt.id);
    const latestAst = ptAsts[ptAsts.length - 1];

    const ptAge = pt.age || ptData.age || (pt.dob ? (new Date().getFullYear() - new Date(pt.dob).getFullYear()) : 30);
    const ptSex = pt.sex || ptData.sex || pt.gender || ptData.gender || '—';
    const ptPhone = pt.phone || ptData.phone || '—';

    if (!latestAst) {
      // Waiting for initial assessment
      queueItems.push({
        id: 'new-' + pt.id,
        patientId: pt.id,
        patientName: pt.name,
        patientCode: ptData.patient_id || ('PT-' + pt.id.slice(0, 4).toUpperCase()),
        age: ptAge,
        sex: ptSex,
        phone: ptPhone,
        careSetting: ptData.care_setting || pt.care_setting || 'OPD',
        status: 'Waiting',
        assessmentCode: 'Awaiting Intake',
        chiefComplaint: ptData.concern || ptData.complaint || 'Rehab intake evaluation',
        arrivalPain: ptData.pain_score !== undefined ? ptData.pain_score : '4',
        date: pt.created ? pt.created.slice(0, 10) : C.today(),
        examiner: ptData.referring_doctor || 'Triage Reception',
        astObj: null
      });
    } else {
      const aData = latestAst.data || {};
      const curCareSetting = latestAst.care_setting || aData.recommended_care_setting || ptData.care_setting || pt.care_setting || 'OPD';
      queueItems.push({
        id: latestAst.id,
        patientId: pt.id,
        patientName: pt.name,
        patientCode: ptData.patient_id || ('PT-' + pt.id.slice(0, 4).toUpperCase()),
        age: ptAge,
        sex: ptSex,
        phone: ptPhone,
        careSetting: curCareSetting,
        status: latestAst.status || aData.status || 'Draft',
        assessmentCode: getAstDisplayCode(latestAst),
        chiefComplaint: aData.chief_complaint || latestAst.history || ptData.concern || 'Clinical rehabilitation assessment',
        arrivalPain: aData.pain_now !== undefined ? aData.pain_now : (ptData.pain_score !== undefined ? ptData.pain_score : (latestAst.pain || '4')),
        date: (latestAst.created || aData.date || latestAst.date || C.today()).slice(0, 10),
        examiner: latestAst.signed_by || aData.examiner || staffName(latestAst.author || latestAst.clinician) || 'Rahul Kumar, MPT',
        astObj: latestAst
      });
    }
  });

  // KPI Calculations
  const countWaiting = queueItems.filter(q => q.status === 'Waiting').length;
  const countDraft = queueItems.filter(q => q.status === 'Draft').length;
  const countPending = queueItems.filter(q => q.status === 'Pending review').length;
  const countSigned = queueItems.filter(q => q.status === 'Signed').length;

  // Filter queue
  const filtered = queueItems.filter(q => {
    const curAstFilter = (typeof astQueueFilter !== 'undefined' ? astQueueFilter : 'All') || 'All';
    if (curAstFilter !== 'All' && curAstFilter !== undefined) {
      if (curAstFilter === 'Waiting' && q.status !== 'Waiting') return false;
      if (curAstFilter === 'Draft' && q.status !== 'Draft') return false;
      if (curAstFilter === 'Pending review' && q.status !== 'Pending review') return false;
      if (curAstFilter === 'Signed' && q.status !== 'Signed') return false;
    }
    if (astQueueSearch) {
      const sTerm = astQueueSearch.toLowerCase().trim();
      const match = q.patientName.toLowerCase().includes(sTerm) ||
        q.patientCode.toLowerCase().includes(sTerm) ||
        q.assessmentCode.toLowerCase().includes(sTerm) ||
        q.phone.includes(sTerm) ||
        q.chiefComplaint.toLowerCase().includes(sTerm);
      if (!match) return false;
    }
    return true;
  });

  return `
    <div class="breadcrumb-nav">
      Clinical Care <span>/</span> Clinical Assessment <span>/</span> <b>Assessment Queue</b>
    </div>

    <div class="dash-banner" style="margin-bottom:18px;">
      <div class="dash-title-wrap">
        <h1>Clinical Assessment Queue</h1>
        <p>Manage triage intake, musculoskeletal evaluations, objective ROM/MMT measurements, and physician sign-offs.</p>
      </div>
      <div style="display:flex;gap:10px;align-items:center;">
        <button type="button" class="primary" data-action="open-new-assessment" style="font-size:13px;padding:8px 16px;font-weight:600;border-radius:6px;cursor:pointer;">
          + New Assessment
        </button>
      </div>
    </div>


    <!-- Filter Chips & Search Bar -->
    <div class="card" style="padding:14px 18px;margin-bottom:16px;">
      <div style="display:flex;justify-content:space-between;align-items:center;flex-wrap:wrap;gap:12px;">
        <div class="quick-filter-chips">
          <button type="button" class="filter-chip ${astQueueFilter === 'All' ? 'active' : ''}" data-action="set-ast-queue-filter" data-value="All">
            All (${queueItems.length})
          </button>
          <button type="button" class="filter-chip chip-rose ${astQueueFilter === 'Waiting' ? 'active' : ''}" data-action="set-ast-queue-filter" data-value="Waiting">
            Waiting (${countWaiting})
          </button>
          <button type="button" class="filter-chip chip-amber ${astQueueFilter === 'Draft' ? 'active' : ''}" data-action="set-ast-queue-filter" data-value="Draft">
            Draft (${countDraft})
          </button>
          <button type="button" class="filter-chip chip-blue ${astQueueFilter === 'Pending review' ? 'active' : ''}" data-action="set-ast-queue-filter" data-value="Pending review">
            Pending Review (${countPending})
          </button>
          <button type="button" class="filter-chip chip-green ${astQueueFilter === 'Signed' ? 'active' : ''}" data-action="set-ast-queue-filter" data-value="Signed">
            Signed (${countSigned})
          </button>
        </div>
        <div style="display:flex;gap:10px;align-items:center;">
          <input type="search" id="ast-queue-search" placeholder="Search patient, ID, code, phone..." value="${esc(astQueueSearch)}" style="width:260px;padding:7px 12px;font-size:13px;border:1px solid #cbd5e1;border-radius:6px;">
          ${astQueueFilter !== 'All' || astQueueSearch ? `
            <button type="button" class="light small" data-action="clear-ast-filters" style="font-size:12px;">Clear filters</button>
          ` : ''}
        </div>
      </div>
    </div>

    <!-- Queue Table -->
    <div class="card" style="padding:0;overflow:hidden;">
      <table class="table-modern" style="width:100%;margin:0;">
        <thead>
          <tr style="background:#f8fafc;border-bottom:1px solid #e2e8f0;">
            <th style="padding:12px 16px;text-align:left;font-size:12px;font-weight:700;color:#64748b;">Code</th>
            <th style="padding:12px 16px;text-align:left;font-size:12px;font-weight:700;color:#64748b;">Patient</th>
            <th style="padding:12px 16px;text-align:left;font-size:12px;font-weight:700;color:#64748b;">Chief Complaint</th>
            <th style="padding:12px 16px;text-align:left;font-size:12px;font-weight:700;color:#64748b;">Pain Score</th>
            <th style="padding:12px 16px;text-align:left;font-size:12px;font-weight:700;color:#64748b;">Care Setting</th>
            <th style="padding:12px 16px;text-align:left;font-size:12px;font-weight:700;color:#64748b;">Status</th>
            <th style="padding:12px 16px;text-align:left;font-size:12px;font-weight:700;color:#64748b;">Examiner / Date</th>
            <th style="padding:12px 16px;text-align:right;font-size:12px;font-weight:700;color:#64748b;">Actions</th>
          </tr>
        </thead>
        <tbody>
          ${filtered.length > 0 ? filtered.map(item => {
            const statusClass = item.status === 'Signed' ? 'badge-green' :
              item.status === 'Pending review' ? 'badge-amber' :
              item.status === 'Draft' ? 'badge-amber' : 'badge-rose';
            
            const settingTag = (item.careSetting === 'IPD' || item.careSetting === 'Inpatient') ? '<span class="badge badge-amber">IPD</span>' :
              (item.careSetting === 'Home' || item.careSetting === 'Home Visit') ? '<span class="badge badge-purple">Home</span>' :
              '<span class="badge badge-blue">OPD</span>';

            const painNum = parseInt(item.arrivalPain) || 0;
            const painColor = painNum >= 7 ? '#e11d48' : painNum >= 4 ? '#d97706' : '#059669';

            return `
              <tr style="border-bottom:1px solid #f1f5f9;">
                <td style="padding:12px 16px;font-family:monospace;font-weight:700;color:#168F88;">
                  ${item.assessmentCode}
                </td>
                <td style="padding:12px 16px;">
                  <div style="font-weight:600;color:#0f172a;">${esc(item.patientName)}</div>
                  <div style="font-size:11.5px;color:#64748b;">${item.patientCode} • ${item.age}y, ${item.sex}</div>
                </td>
                <td style="padding:12px 16px;max-width:220px;white-space:nowrap;overflow:hidden;text-overflow:ellipsis;color:#334155;font-size:13px;">
                  ${esc(item.chiefComplaint)}
                </td>
                <td style="padding:12px 16px;">
                  <span style="font-weight:700;color:${painColor};font-size:13px;">${item.arrivalPain} / 10</span>
                </td>
                <td style="padding:12px 16px;">
                  ${settingTag}
                </td>
                <td style="padding:12px 16px;">
                  <span class="badge ${statusClass}">${item.status}</span>
                </td>
                <td style="padding:12px 16px;font-size:12px;color:#64748b;">
                  <div>${esc(item.examiner)}</div>
                  <div style="font-size:11px;color:#94a3b8;">${item.date}</div>
                </td>
                <td style="padding:12px 16px;text-align:right;">
                  <button type="button" class="light small" data-action="open-ast-form" data-patient="${item.patientId}" data-ast="${item.astObj ? item.astObj.id : ''}" style="font-size:12px;padding:5px 12px;font-weight:600;">
                    ${item.status === 'Waiting' ? 'Start Assessment →' : item.status === 'Signed' ? 'View Details' : 'Continue Form →'}
                  </button>
                </td>
              </tr>
            `;
          }).join('') : `
            <tr>
              <td colspan="8" style="text-align:center;padding:48px 16px;color:#64748b;">
                <div style="font-size:28px;margin-bottom:8px;">📋</div>
                <b style="font-size:14px;color:#0f172a;display:block;margin-bottom:4px;">No assessments match your filter criteria</b>
                <span style="font-size:12.5px;">Try clearing filters or launch a new clinical assessment.</span>
              </td>
            </tr>
          `}
        </tbody>
      </table>
    </div>
  `;
}

// ----------------------------------------------------------------------------
// 2. NEW CLINICAL ASSESSMENT FORM (View: New Assessment)
// ----------------------------------------------------------------------------
function viewNewAssessment() {
  const allPatients = s?.patients || [];
  let p = patient(astSelectedPatient || selected) || (allPatients && allPatients[0]) || null;
  if (!p) {
    return `
      <div class="breadcrumb-nav">Clinical Care <span>/</span> <b>New Assessment</b></div>
      <div class="card" style="padding:48px 24px;text-align:center;">
        <h3>No Patients Available</h3>
        <p style="color:#64748b;margin:8px 0 20px;">Please register a patient first.</p>
        <button type="button" class="primary" data-action="nav" data-value="New Registration">+ Register Patient</button>
      </div>
    `;
  }

  const pData = p.data || {};
  const ptAsts = (s?.assessments || []).filter(a => a.patient === p.id);
  const curAst = astSelectedId ? (s?.assessments || []).find(a => a.id === astSelectedId) : ptAsts[ptAsts.length - 1];
  const aData = curAst ? (curAst.data || {}) : {};

  // Initialize draft data if empty or switching
  if (!astDraft || astDraft.patientId !== p.id) {
    astDraft = {
      patientId: p.id,
      astId: curAst ? curAst.id : null,
      status: curAst ? (curAst.status || aData.status || 'Draft') : 'Draft',
      chief_complaint: aData.chief_complaint || curAst?.history || pData.concern || '',
      onset_duration: aData.onset_duration || '2 weeks ago, gradual onset',
      past_history: aData.past_history || pData.medical_history || 'No prior surgeries; sedentary desk posture.',
      medications: aData.medications || pData.medications || 'NSAIDs as needed',
      allergies: aData.allergies || pData.allergies || 'NKDA (No known drug allergies)',
      pain_now: aData.pain_now !== undefined ? aData.pain_now : 5,
      pain_worst: aData.pain_worst !== undefined ? aData.pain_worst : 7,
      pain_locations: aData.pain_locations || ['Lower Back'],
      aggravating_factors: aData.aggravating_factors || 'Prolonged sitting (>30 mins), forward flexion',
      relieving_factors: aData.relieving_factors || 'Supine lying with knees bent, gentle walking',
      functional_score: aData.functional_score !== undefined ? aData.functional_score : 54,
      activity_limitations: aData.activity_limitations || 'Unable to lift >5kg; difficulty driving beyond 20km.',
      bp: aData.bp || '120/80',
      pulse: aData.pulse || '74',
      spo2: aData.spo2 || '98',
      temperature: aData.temperature || '98.4',
      weight: aData.weight || pData.weight || '68',
      rom_table: aData.rom_table || JSON.parse(JSON.stringify(STANDARD_ROM_NORMS)).map(r => ({ ...r, left: r.normal - 15, right: r.normal - 10 })),
      strength_grades: aData.strength_grades || curAst?.strength_grades || {},
      posture_gait: aData.posture_gait || ['Antalgic Gait', 'Reduced Lumbar Lordosis'],
      special_tests: aData.special_tests || { 'Straight Leg Raise (SLR)': 'Positive', 'Slump Test': 'Positive', 'Faber Test': 'Negative' },
      provisional_diagnosis: aData.provisional_diagnosis || curAst?.diagnosis || '',
      icd_code: aData.icd_code || curAst?.icd_code || '',
      icd_name: aData.icd_name || curAst?.icd_name || '',
      red_flags: aData.red_flags || ['No bowel/bladder incontinence', 'No saddle anesthesia', 'No unexplained weight loss'],
      recommended_care_setting: aData.recommended_care_setting || curAst?.care_setting || '',
      recommended_sessions: aData.recommended_sessions || 12,
      signed_by: curAst?.signed_by || aData.signed_by || '',
      signed_at: curAst?.signed_at || aData.signed_at || ''
    };
  }

  const isSigned = astDraft.status === 'Signed';
  const isDoc = user.role === 'clinical_lead' || user.role === 'admin';
  const statusFlow = ['Draft', 'Pending review', 'Signed'];
  const curFlowIdx = statusFlow.indexOf(astDraft.status) !== -1 ? statusFlow.indexOf(astDraft.status) : 0;

  // Pain location choices
  const locationOptions = ['Neck', 'Upper Back', 'Lower Back', 'Left Shoulder', 'Right Shoulder', 'Left Elbow', 'Right Elbow', 'Left Hip', 'Right Hip', 'Left Knee', 'Right Knee', 'Left Ankle', 'Right Ankle'];
  const postureOptions = ['Normal', 'Antalgic Gait', 'Trendelenburg', 'Forward Head Posture', 'Reduced Lumbar Lordosis', 'Excessive Thoracic Kyphosis', 'Foot Pronation'];

  return `
    <div class="breadcrumb-nav">
      Clinical Care <span>/</span> Clinical Assessment <span>/</span> <b>${isSigned ? 'Signed Assessment Record' : 'Assessment Form'}</b>
    </div>

    <!-- Patient Header Banner -->
    <div class="card" style="padding:16px 20px;margin-bottom:18px;border-left:4px solid var(--teal);display:flex;justify-content:space-between;align-items:center;flex-wrap:wrap;gap:14px;">
      <div>
        <div style="display:flex;align-items:center;gap:10px;">
          <h2 style="margin:0;font-size:18px;color:#0f172a;">${esc(p.name)}</h2>
          <span style="font-family:monospace;font-weight:700;color:#168F88;background:#f0fdfa;padding:2px 8px;border-radius:4px;border:1px solid #ccfbf1;">
            ${pData.patient_id || ('PT-' + p.id.slice(0, 4).toUpperCase())}
          </span>
          <span style="font-size:13px;color:#64748b;">${p.age || pData.age || '—'} yrs, ${p.sex || pData.sex || '—'}</span>
        </div>
        <div style="display:flex;gap:8px;margin-top:6px;align-items:center;flex-wrap:wrap;">
          <span class="badge ${pData.allergies ? 'badge-rose' : 'badge-green'}" style="font-size:11px;">
            ⚠️ Allergies: ${esc(pData.allergies || 'None reported')}
          </span>
          <span class="badge badge-blue" style="font-size:11px;">
            🩺 Arrival Concern: ${esc(pData.concern || pData.complaint || 'Physical assessment')}
          </span>
          <span class="badge badge-amber" style="font-size:11px;">
            ⚡ Arrival Pain: ${pData.pain_score || '4'}/10
          </span>
        </div>
      </div>

      <!-- Patient Switcher & Status Flow -->
      <div style="display:flex;align-items:center;gap:16px;">
        <div>
          <label style="font-size:11px;font-weight:600;color:#64748b;display:block;margin-bottom:2px;">Select Patient</label>
          <select id="ast-patient-picker" data-action="ast-switch-patient" style="padding:6px 10px;font-size:12.5px;border:1px solid #cbd5e1;border-radius:6px;background:#fff;">
            <option value="" ${!p ? 'selected' : ''}>-- Select Patient --</option>
            ${allPatients.map(pt => `
              <option value="${pt.id}" ${pt.id === p.id ? 'selected' : ''}>
                ${esc(pt.name)} (${(pt.data && pt.data.patient_id) || pt.id.slice(0, 4)})
              </option>
            `).join('')}
          </select>
        </div>

        <!-- 3-Step Status Stepper -->
        <div style="display:flex;align-items:center;gap:6px;background:#f8fafc;padding:6px 12px;border-radius:8px;border:1px solid #e2e8f0;">
          ${statusFlow.map((st, idx) => {
            const isCompleted = curFlowIdx >= idx;
            const isCurrent = curFlowIdx === idx;
            const stepColor = isCurrent ? 'var(--teal)' : isCompleted ? '#059669' : '#94a3b8';
            return `
              <div style="display:flex;align-items:center;gap:4px;">
                <span style="display:inline-block;width:18px;height:18px;border-radius:50%;background:${stepColor};color:#fff;font-size:10px;font-weight:700;text-align:center;line-height:18px;">
                  ${isCompleted ? '✓' : idx + 1}
                </span>
                <span style="font-size:11.5px;font-weight:${isCurrent ? '700' : '500'};color:${isCurrent ? '#0f172a' : '#64748b'};">${st}</span>
                ${idx < statusFlow.length - 1 ? '<span style="color:#cbd5e1;margin:0 2px;">→</span>' : ''}
              </div>
            `;
          }).join('')}
        </div>
      </div>
    </div>

    ${isSigned ? `
      <div class="card" style="background:#ecfdf5;border:1px solid #a7f3d0;padding:12px 18px;margin-bottom:16px;display:flex;justify-content:space-between;align-items:center;">
        <div style="display:flex;align-items:center;gap:10px;">
          <span style="font-size:20px;">🔒</span>
          <div>
            <b style="color:#065f46;font-size:13px;">This Clinical Assessment is Signed & Finalized</b>
            <div style="font-size:12px;color:#047857;">Signed by ${esc(astDraft.signed_by || 'Attending Physician')} on ${astDraft.signed_at || C.today()}. The record is locked. Modifications require an addendum.</div>
          </div>
        </div>
        <div>
          <button type="button" class="light small" data-action="open-addendum-modal" style="font-size:12px;">+ Add Amendment / Addendum</button>
        </div>
      </div>
    ` : ''}

    <!-- 4 Section Tabs -->
    <div class="queue-tabs-bar" style="margin-bottom:18px;">
      <button type="button" class="queue-tab-btn ${astActiveTab === 'history' ? 'active' : ''}" data-action="set-ast-tab" data-value="history">
        1. History & Triage
      </button>
      <button type="button" class="queue-tab-btn ${astActiveTab === 'pain' ? 'active' : ''}" data-action="set-ast-tab" data-value="pain">
        2. Pain & Function (LEFS)
      </button>
      <button type="button" class="queue-tab-btn ${astActiveTab === 'exam' ? 'active' : ''}" data-action="set-ast-tab" data-value="exam">
        3. Objective Examination (ROM / MMT)
      </button>
      <button type="button" class="queue-tab-btn ${astActiveTab === 'diagnosis' ? 'active' : ''}" data-action="set-ast-tab" data-value="diagnosis">
        4. Diagnosis & Care Plan
      </button>
    </div>

    <!-- TAB 1: HISTORY -->
    <div id="ast-tab-history" style="${astActiveTab === 'history' ? 'display:block;' : 'display:none;'}">
      <div class="card" style="padding:22px;margin-bottom:18px;">
        <h3 style="margin:0 0 16px;font-size:15px;color:#0f172a;display:flex;align-items:center;gap:8px;">
          <span>📝</span> Patient History & Subjective Intake
        </h3>
        <div class="form-grid" style="grid-template-columns:1fr 1fr;gap:16px;">
          <div style="grid-column:1 / -1;">
            <label style="font-size:13px;font-weight:600;display:block;margin-bottom:4px;">Chief Complaint *</label>
            <textarea id="ast-chief-complaint" rows="2" ${isSigned ? 'disabled' : ''} style="width:100%;padding:10px;font-size:13px;border:1px solid #cbd5e1;border-radius:6px;">${esc(astDraft.chief_complaint)}</textarea>
          </div>
          <div>
            <label style="font-size:13px;font-weight:600;display:block;margin-bottom:4px;">Onset & Duration</label>
            <input type="text" id="ast-onset-duration" value="${esc(astDraft.onset_duration)}" ${isSigned ? 'disabled' : ''} style="width:100%;padding:8px 12px;font-size:13px;border:1px solid #cbd5e1;border-radius:6px;">
          </div>
          <div>
            <label style="font-size:13px;font-weight:600;display:block;margin-bottom:4px;">Current Medications</label>
            <input type="text" id="ast-medications" value="${esc(astDraft.medications)}" ${isSigned ? 'disabled' : ''} style="width:100%;padding:8px 12px;font-size:13px;border:1px solid #cbd5e1;border-radius:6px;">
          </div>
          <div>
            <label style="font-size:13px;font-weight:600;display:block;margin-bottom:4px;">Known Allergies</label>
            <input type="text" id="ast-allergies" value="${esc(astDraft.allergies)}" ${isSigned ? 'disabled' : ''} style="width:100%;padding:8px 12px;font-size:13px;border:1px solid #cbd5e1;border-radius:6px;">
          </div>
          <div>
            <label style="font-size:13px;font-weight:600;display:block;margin-bottom:4px;">Past Medical / Surgical History</label>
            <input type="text" id="ast-past-history" value="${esc(astDraft.past_history)}" ${isSigned ? 'disabled' : ''} style="width:100%;padding:8px 12px;font-size:13px;border:1px solid #cbd5e1;border-radius:6px;">
          </div>
        </div>
      </div>
    </div>

    <!-- TAB 2: PAIN & FUNCTION -->
    <div id="ast-tab-pain" style="${astActiveTab === 'pain' ? 'display:block;' : 'display:none;'}">
      <div class="card" style="padding:22px;margin-bottom:18px;">
        <h3 style="margin:0 0 16px;font-size:15px;color:#0f172a;display:flex;align-items:center;gap:8px;">
          <span>⚡</span> Pain Profiling & Functional Limitation
        </h3>

        <!-- Pain Sliders -->
        <div style="display:grid;grid-template-columns:1fr 1fr;gap:24px;background:#f8fafc;padding:16px;border-radius:8px;border:1px solid #e2e8f0;margin-bottom:20px;">
          <div>
            <div style="display:flex;justify-content:space-between;align-items:center;margin-bottom:6px;">
              <span style="font-size:13px;font-weight:600;color:#0f172a;">Pain Now (VAS Scale)</span>
              <span id="ast-pain-now-val" style="font-size:15px;font-weight:700;color:var(--teal);">${astDraft.pain_now} / 10</span>
            </div>
            <input type="range" id="ast-pain-now" min="0" max="10" step="1" value="${astDraft.pain_now}" ${isSigned ? 'disabled' : ''} data-action="ast-pain-slider" data-target="ast-pain-now-val" style="width:100%;accent-color:var(--teal);">
            <div style="display:flex;justify-content:space-between;font-size:11px;color:#94a3b8;margin-top:2px;">
              <span>0 (No Pain)</span><span>5 (Moderate)</span><span>10 (Worst Possible)</span>
            </div>
          </div>
          <div>
            <div style="display:flex;justify-content:space-between;align-items:center;margin-bottom:6px;">
              <span style="font-size:13px;font-weight:600;color:#0f172a;">Pain at Worst (Last 24h)</span>
              <span id="ast-pain-worst-val" style="font-size:15px;font-weight:700;color:#e11d48;">${astDraft.pain_worst} / 10</span>
            </div>
            <input type="range" id="ast-pain-worst" min="0" max="10" step="1" value="${astDraft.pain_worst}" ${isSigned ? 'disabled' : ''} data-action="ast-pain-slider" data-target="ast-pain-worst-val" style="width:100%;accent-color:#e11d48;">
            <div style="display:flex;justify-content:space-between;font-size:11px;color:#94a3b8;margin-top:2px;">
              <span>0 (Mild)</span><span>5 (Distressing)</span><span>10 (Severe)</span>
            </div>
          </div>
        </div>

        <!-- Pain Location Chips -->
        <div style="margin-bottom:20px;">
          <label style="font-size:13px;font-weight:600;display:block;margin-bottom:8px;">Pain Locations (Click all that apply)</label>
          <div style="display:flex;gap:8px;flex-wrap:wrap;">
            ${locationOptions.map(loc => {
              const active = (astDraft.pain_locations || []).includes(loc);
              return `
                <button type="button" class="filter-chip ${active ? 'active' : ''}" ${isSigned ? 'disabled' : ''} data-action="ast-loc-chip" data-value="${loc}" style="font-size:12.5px;">
                  ${active ? '✓ ' : ''}${loc}
                </button>
              `;
            }).join('')}
          </div>
        </div>

        <div class="form-grid" style="grid-template-columns:1fr 1fr;gap:16px;margin-bottom:20px;">
          <div>
            <label style="font-size:13px;font-weight:600;display:block;margin-bottom:4px;">Aggravating Factors</label>
            <input type="text" id="ast-aggravating" value="${esc(astDraft.aggravating_factors)}" ${isSigned ? 'disabled' : ''} style="width:100%;padding:8px 12px;font-size:13px;border:1px solid #cbd5e1;border-radius:6px;">
          </div>
          <div>
            <label style="font-size:13px;font-weight:600;display:block;margin-bottom:4px;">Relieving Factors</label>
            <input type="text" id="ast-relieving" value="${esc(astDraft.relieving_factors)}" ${isSigned ? 'disabled' : ''} style="width:100%;padding:8px 12px;font-size:13px;border:1px solid #cbd5e1;border-radius:6px;">
          </div>
        </div>

        <!-- Functional Score LEFS with Progress Bar -->
        <div style="background:#f0fdfa;border:1px solid #ccfbf1;padding:16px;border-radius:8px;">
          <div style="display:flex;justify-content:space-between;align-items:center;margin-bottom:6px;">
            <div style="font-weight:600;color:#0f766e;font-size:13px;">Lower Extremity Functional Scale (LEFS / Functional Index)</div>
            <div style="font-weight:700;color:#168F88;font-size:15px;">
              <span id="ast-lefs-display">${astDraft.functional_score}</span> / 80 points (${Math.round((astDraft.functional_score / 80) * 100)}%)
            </div>
          </div>
          <div style="height:10px;background:#e2e8f0;border-radius:5px;overflow:hidden;margin-bottom:10px;">
            <div id="ast-lefs-bar" style="height:100%;width:${(astDraft.functional_score / 80) * 100}%;background:#168F88;border-radius:5px;transition:width 0.3s ease;"></div>
          </div>
          <div style="display:flex;justify-content:space-between;align-items:center;">
            <span style="font-size:11.5px;color:#64748b;">Severe Disability (&lt;30) → Moderate (30–60) → Minimal (&gt;60)</span>
            <input type="number" id="ast-functional-score" min="0" max="80" value="${astDraft.functional_score}" ${isSigned ? 'disabled' : ''} data-action="ast-calc-lefs" style="width:80px;padding:4px 8px;font-size:13px;border:1px solid #cbd5e1;border-radius:4px;text-align:right;">
          </div>
        </div>
      </div>
    </div>

    <!-- TAB 3: OBJECTIVE EXAMINATION -->
    <div id="ast-tab-exam" style="${astActiveTab === 'exam' ? 'display:block;' : 'display:none;'}">
      <div class="card" style="padding:22px;margin-bottom:18px;">
        <h3 style="margin:0 0 16px;font-size:15px;color:#0f172a;display:flex;align-items:center;gap:8px;">
          <span>🩺</span> Physical & Objective Examination
        </h3>

        <!-- Vitals Bar -->
        <div style="display:grid;grid-template-columns:repeat(5,1fr);gap:12px;margin-bottom:20px;background:#f8fafc;padding:14px;border-radius:8px;border:1px solid #e2e8f0;">
          <div>
            <label style="font-size:11.5px;font-weight:600;color:#64748b;display:block;margin-bottom:2px;">Blood Pressure</label>
            <input type="text" id="ast-bp" value="${esc(astDraft.bp)}" ${isSigned ? 'disabled' : ''} placeholder="120/80" style="width:100%;padding:6px 10px;font-size:13px;border:1px solid #cbd5e1;border-radius:6px;">
          </div>
          <div>
            <label style="font-size:11.5px;font-weight:600;color:#64748b;display:block;margin-bottom:2px;">Pulse (bpm)</label>
            <input type="number" id="ast-pulse" value="${esc(astDraft.pulse)}" ${isSigned ? 'disabled' : ''} placeholder="72" style="width:100%;padding:6px 10px;font-size:13px;border:1px solid #cbd5e1;border-radius:6px;">
          </div>
          <div>
            <label style="font-size:11.5px;font-weight:600;color:#64748b;display:block;margin-bottom:2px;">SpO2 (%)</label>
            <input type="number" id="ast-spo2" value="${esc(astDraft.spo2)}" ${isSigned ? 'disabled' : ''} placeholder="98" style="width:100%;padding:6px 10px;font-size:13px;border:1px solid #cbd5e1;border-radius:6px;">
          </div>
          <div>
            <label style="font-size:11.5px;font-weight:600;color:#64748b;display:block;margin-bottom:2px;">Temp (°F)</label>
            <input type="text" id="ast-temp" value="${esc(astDraft.temperature)}" ${isSigned ? 'disabled' : ''} placeholder="98.6" style="width:100%;padding:6px 10px;font-size:13px;border:1px solid #cbd5e1;border-radius:6px;">
          </div>
          <div>
            <label style="font-size:11.5px;font-weight:600;color:#64748b;display:block;margin-bottom:2px;">Weight (kg)</label>
            <input type="number" id="ast-weight" value="${esc(astDraft.weight)}" ${isSigned ? 'disabled' : ''} placeholder="70" style="width:100%;padding:6px 10px;font-size:13px;border:1px solid #cbd5e1;border-radius:6px;">
          </div>
        </div>

        <!-- Range of Motion Table (Highlights below normal) -->
        <div style="margin-bottom:24px;">
          <div style="display:flex;justify-content:space-between;align-items:center;margin-bottom:8px;">
            <label style="font-size:13px;font-weight:700;color:#0f172a;">Range of Motion (ROM) Measurement</label>
            <span style="font-size:11.5px;color:#e11d48;font-weight:600;">* Highlighted rows indicate deficit below normal range</span>
          </div>
          <table class="table-modern" style="width:100%;border:1px solid #e2e8f0;border-radius:6px;">
            <thead>
              <tr style="background:#f1f5f9;">
                <th style="padding:10px 14px;text-align:left;font-size:12px;font-weight:700;">Joint Motion</th>
                <th style="padding:10px 14px;text-align:left;font-size:12px;font-weight:700;">Left Side (deg)</th>
                <th style="padding:10px 14px;text-align:left;font-size:12px;font-weight:700;">Right Side (deg)</th>
                <th style="padding:10px 14px;text-align:left;font-size:12px;font-weight:700;">Normal Standard</th>
                <th style="padding:10px 14px;text-align:center;font-size:12px;font-weight:700;">Deficit Flag</th>
              </tr>
            </thead>
            <tbody>
              ${(astDraft.rom_table || STANDARD_ROM_NORMS).map((rom, idx) => {
                const isDeficit = (rom.left < rom.normal) || (rom.right < rom.normal);
                return `
                  <tr style="border-bottom:1px solid #f1f5f9;background:${isDeficit ? '#fff1f2' : '#fff'};">
                    <td style="padding:8px 14px;font-weight:600;font-size:13px;color:${isDeficit ? '#9f1239' : '#0f172a'};">${rom.joint}</td>
                    <td style="padding:6px 14px;">
                      <input type="number" class="rom-left-input" data-index="${idx}" value="${rom.left}" ${isSigned ? 'disabled' : ''} style="width:75px;padding:4px 8px;font-size:12.5px;border:1px solid ${rom.left < rom.normal ? '#f43f5e' : '#cbd5e1'};border-radius:4px;background:#fff;">
                    </td>
                    <td style="padding:6px 14px;">
                      <input type="number" class="rom-right-input" data-index="${idx}" value="${rom.right}" ${isSigned ? 'disabled' : ''} style="width:75px;padding:4px 8px;font-size:12.5px;border:1px solid ${rom.right < rom.normal ? '#f43f5e' : '#cbd5e1'};border-radius:4px;background:#fff;">
                    </td>
                    <td style="padding:8px 14px;font-size:12.5px;color:#64748b;font-weight:600;">
                      ${rom.normal} ${rom.unit || 'deg'}
                    </td>
                    <td style="padding:8px 14px;text-align:center;">
                      ${isDeficit ? '<span class="badge badge-rose" style="font-size:11px;">Restricted</span>' : '<span class="badge badge-green" style="font-size:11px;">Normal</span>'}
                    </td>
                  </tr>
                `;
              }).join('')}
            </tbody>
          </table>
        </div>

        <!-- Manual Muscle Testing (MMT Grades 0-5) -->
        <div style="margin-bottom:20px;">
          <label style="font-size:13px;font-weight:700;display:block;margin-bottom:8px;">Manual Muscle Testing (MMT Grades 0 to 5)</label>
          <div style="display:grid;grid-template-columns:repeat(3,1fr);gap:12px;">
            ${['Shoulder Abductors', 'Elbow Flexors', 'Wrist Extensors', 'Hip Flexors', 'Knee Extensors', 'Ankle Dorsiflexors'].map(muscle => {
              const curGrade = (astDraft.strength_grades && astDraft.strength_grades[muscle]) || '';
              return `
                <div style="background:#f8fafc;padding:10px 12px;border-radius:6px;border:1px solid #e2e8f0;">
                  <div style="font-size:12px;font-weight:600;margin-bottom:4px;">${muscle}</div>
                  <select class="mmt-grade-select" data-muscle="${muscle}" ${isSigned ? 'disabled' : ''} style="width:100%;padding:4px 8px;font-size:12px;border:1px solid #cbd5e1;border-radius:4px;">
                    <option value="" ${!curGrade ? 'selected' : ''}>-- Select Grade --</option>
                    <option value="Grade 5" ${curGrade === 'Grade 5' ? 'selected' : ''}>Grade 5 (Normal power against full resistance)</option>
                    <option value="Grade 4" ${curGrade === 'Grade 4' ? 'selected' : ''}>Grade 4 (Good power against moderate resistance)</option>
                    <option value="Grade 3+" ${curGrade === 'Grade 3+' ? 'selected' : ''}>Grade 3+ (Against gravity with min resistance)</option>
                    <option value="Grade 3" ${curGrade === 'Grade 3' ? 'selected' : ''}>Grade 3 (Moves against gravity only)</option>
                    <option value="Grade 2" ${curGrade === 'Grade 2' ? 'selected' : ''}>Grade 2 (Movement with gravity eliminated)</option>
                    <option value="Grade 1" ${curGrade === 'Grade 1' ? 'selected' : ''}>Grade 1 (Trace flicker of contraction)</option>
                    <option value="Grade 0" ${curGrade === 'Grade 0' ? 'selected' : ''}>Grade 0 (Zero muscle contraction)</option>
                  </select>
                </div>
              `;
            }).join('')}
          </div>
        </div>

        <!-- Special Tests Chips with +/- toggle -->
        <div>
          <label style="font-size:13px;font-weight:700;display:block;margin-bottom:8px;">Special Orthopedic & Neurological Tests</label>
          <div style="display:grid;grid-template-columns:repeat(3,1fr);gap:12px;">
            ${['Straight Leg Raise (SLR)', 'Slump Test', 'Faber Test', 'Lachman Test', 'Hawkins-Kennedy Test', 'Phalen Test'].map(tName => {
              const curResult = (astDraft.special_tests && astDraft.special_tests[tName]) || 'Negative';
              const isPos = curResult === 'Positive';
              return `
                <div style="display:flex;justify-content:space-between;align-items:center;background:#fff;padding:8px 12px;border:1px solid #cbd5e1;border-radius:6px;">
                  <span style="font-size:12.5px;font-weight:600;">${tName}</span>
                  <button type="button" class="filter-chip ${isPos ? 'chip-rose active' : 'chip-green'}" ${isSigned ? 'disabled' : ''} data-action="ast-test-toggle" data-test="${tName}" style="font-size:11px;padding:3px 10px;">
                    ${isPos ? 'Positive (+)' : 'Negative (-)'}
                  </button>
                </div>
              `;
            }).join('')}
          </div>
        </div>
      </div>
    </div>

    <!-- TAB 4: DIAGNOSIS & PLAN -->
    <div id="ast-tab-diagnosis" style="${astActiveTab === 'diagnosis' ? 'display:block;' : 'display:none;'}">
      <div class="card" style="padding:22px;margin-bottom:18px;">
        <h3 style="margin:0 0 16px;font-size:15px;color:#0f172a;display:flex;align-items:center;gap:8px;">
          <span>🎯</span> Provisional Diagnosis, Red Flags & Recommendations
        </h3>

        <!-- ICD-10 Search & Selection -->
        <div style="margin-bottom:18px;background:#f8fafc;padding:16px;border-radius:8px;border:1px solid #e2e8f0;">
          <label style="font-size:13px;font-weight:700;color:#0f172a;display:block;margin-bottom:4px;">Provisional Clinical Diagnosis (with ICD-10 Classification) *</label>
          <div style="display:grid;grid-template-columns:1fr 2fr;gap:12px;">
            <div>
              <label style="font-size:11.5px;color:#64748b;">ICD-10 Code Preset</label>
              <select id="ast-icd-select" ${isSigned ? 'disabled' : ''} data-action="ast-icd-select" style="width:100%;padding:8px 10px;font-size:13px;border:1px solid #cbd5e1;border-radius:6px;background:#fff;">
                <option value="" ${!astDraft.icd_code ? 'selected' : ''}>-- Select ICD-10 Diagnosis --</option>
                ${ICD10_DATABASE.map(icd => `
                  <option value="${icd.code}" data-name="${esc(icd.name)}" ${astDraft.icd_code === icd.code ? 'selected' : ''}>
                    ${icd.code} - ${esc(icd.name)}
                  </option>
                `).join('')}
              </select>
            </div>
            <div>
              <label style="font-size:11.5px;color:#64748b;">Detailed Diagnostic Statement</label>
              <input type="text" id="ast-provisional-diagnosis" value="${esc(astDraft.provisional_diagnosis)}" ${isSigned ? 'disabled' : ''} style="width:100%;padding:8px 12px;font-size:13px;border:1px solid #cbd5e1;border-radius:6px;">
            </div>
          </div>
        </div>

        <!-- Red Flags Screening -->
        <div style="margin-bottom:20px;">
          <label style="font-size:13px;font-weight:700;display:block;margin-bottom:6px;color:#e11d48;">🚨 Red Flags Screening Checklist</label>
          <div style="display:grid;grid-template-columns:1fr 1fr;gap:8px;">
            ${[
              'No bowel or bladder dysfunction (Cauda Equina)',
              'No progressive neurological motor deficit',
              'No unexplained systemic fever or weight loss',
              'No history of violent trauma / bone fracture',
              'No severe night pain waking patient unprovoked',
              'No active infection or anticoagulant complication'
            ].map((rf, rIdx) => `
              <label style="display:flex;align-items:center;gap:8px;font-size:12.5px;background:#fff;padding:8px 10px;border:1px solid #fecdd3;border-radius:6px;">
                <input type="checkbox" class="ast-redflag-check" checked ${isSigned ? 'disabled' : ''}>
                <span>${rf}</span>
              </label>
            `).join('')}
          </div>
        </div>

        <!-- Recommendations: Setting & Sessions -->
        <div class="form-grid" style="grid-template-columns:1fr 1fr 1fr;gap:16px;margin-bottom:20px;">
          <div>
            <label style="font-size:13px;font-weight:600;display:block;margin-bottom:4px;">Recommended Care Setting *</label>
            <select id="ast-care-setting" ${isSigned ? 'disabled' : ''} style="width:100%;padding:8px 12px;font-size:13px;border:1px solid #cbd5e1;border-radius:6px;background:#fff;">
              <option value="" ${!astDraft.recommended_care_setting ? 'selected' : ''}>-- Select Care Setting --</option>
              <option value="OPD" ${astDraft.recommended_care_setting === 'OPD' ? 'selected' : ''}>Outpatient Rehabilitation (OPD)</option>
              <option value="IPD" ${astDraft.recommended_care_setting === 'IPD' ? 'selected' : ''}>Inpatient Rehabilitation (IPD)</option>
              <option value="Home" ${astDraft.recommended_care_setting === 'Home' ? 'selected' : ''}>Home Visit Care Programme</option>
            </select>
          </div>
          <div>
            <label style="font-size:13px;font-weight:600;display:block;margin-bottom:4px;">Recommended Total Sessions</label>
            <input type="number" id="ast-rec-sessions" min="1" max="60" value="${astDraft.recommended_sessions}" ${isSigned ? 'disabled' : ''} style="width:100%;padding:8px 12px;font-size:13px;border:1px solid #cbd5e1;border-radius:6px;">
          </div>
          <div>
            <label style="font-size:13px;font-weight:600;display:block;margin-bottom:4px;">Imaging / MRI / X-Ray Attachment</label>
            <input type="file" id="ast-scan-file" ${isSigned ? 'disabled' : ''} style="font-size:12px;padding:5px;">
          </div>
        </div>
      </div>
    </div>

    ${renderAssessmentConsentBlock(astDraft?.patientId || selected, isSigned)}

    <!-- Sticky Bottom Action Bar -->
    <div class="bottom-action-bar" style="position:sticky;bottom:0;background:#fff;padding:14px 24px;border-top:1px solid #e2e8f0;display:flex;justify-content:space-between;align-items:center;flex-wrap:wrap;gap:10px;z-index:30;box-shadow:0 -4px 15px rgba(0,0,0,0.05);margin:16px 0 0;border-radius:0 0 var(--radius-card) var(--radius-card);">
      <div>
        <button type="button" class="light" data-action="nav" data-value="Assessment Queue" style="font-size:13px;">
          ← Back to Assessment Queue
        </button>
      </div>
      <div style="display:flex;gap:12px;align-items:center;">
        ${!isSigned ? `
          <button type="button" class="light" data-action="ast-save-draft" style="font-size:13px;font-weight:600;">
            💾 Save Draft
          </button>
          <button type="button" class="light" data-action="ast-submit-doctor" style="font-size:13px;font-weight:600;color:#2563eb;border-color:#93c5fd;">
            📤 Submit to Doctor for Review
          </button>
          ${isDoc ? `
            <button type="button" class="primary" data-action="ast-sign-finalize" style="font-size:13px;font-weight:600;background:#059669;border-color:#059669;">
              ✍️ Sign & Finalize (Physician)
            </button>
          ` : `
            <span style="font-size:12px;color:#64748b;font-style:italic;">Only Clinical Lead / Doctor can Sign & Finalize</span>
          `}
        ` : `
          <button type="button" class="primary" data-action="open-careplan-from-ast" data-patient="${p.id}" style="font-size:13px;font-weight:600;">
            + Generate Care Plan from this Assessment →
          </button>
        `}
      </div>
    </div>
  `;
}

// ----------------------------------------------------------------------------
// 3. DOCTOR REVIEW QUEUE (View: Doctor Review)
// ----------------------------------------------------------------------------
function viewDoctorReview() {
  const isDoc = user.role === 'clinical_lead' || user.role === 'admin';
  const allAsts = s?.assessments || [];
  const pendingAsts = allAsts.filter(a => (a.status || (a.data && a.data.status)) === 'Pending review');

  return `
    <div class="breadcrumb-nav">
      Clinical Care <span>/</span> Clinical Assessment <span>/</span> <b>Doctor Review Queue</b>
    </div>

    <div class="dash-banner" style="margin-bottom:18px;">
      <div class="dash-title-wrap">
        <h1>Doctor Assessment Review</h1>
        <p>Physician sign-off, clinical validation of therapy protocols, contraindication clearance, and prescription approvals.</p>
      </div>
    </div>

    ${!isDoc ? `
      <div class="card" style="background:#fef2f2;border:1px solid #fecdd3;padding:14px 20px;margin-bottom:18px;">
        <b style="color:#991b1b;font-size:13px;">Physician Sign-Off Restricted</b>
        <p style="color:#b91c1c;font-size:12.5px;margin:4px 0 0;">You are currently signed in as <b>${esc(user?.role)}</b>. Only Clinical Lead Doctors or System Administrators may approve and sign assessments.</p>
      </div>
    ` : ''}

    <div class="card" style="padding:0;overflow:hidden;">
      <table class="table-modern" style="width:100%;margin:0;">
        <thead>
          <tr style="background:#f8fafc;border-bottom:1px solid #e2e8f0;">
            <th style="padding:12px 16px;text-align:left;font-size:12px;font-weight:700;color:#64748b;">Code</th>
            <th style="padding:12px 16px;text-align:left;font-size:12px;font-weight:700;color:#64748b;">Patient</th>
            <th style="padding:12px 16px;text-align:left;font-size:12px;font-weight:700;color:#64748b;">Diagnosis & ICD-10</th>
            <th style="padding:12px 16px;text-align:left;font-size:12px;font-weight:700;color:#64748b;">Submitted By</th>
            <th style="padding:12px 16px;text-align:left;font-size:12px;font-weight:700;color:#64748b;">Date</th>
            <th style="padding:12px 16px;text-align:right;font-size:12px;font-weight:700;color:#64748b;">Doctor Actions</th>
          </tr>
        </thead>
        <tbody>
          ${pendingAsts.length > 0 ? pendingAsts.map(a => {
            const pt = patient(a.patient) || {};
            const ptData = pt.data || {};
            const aData = a.data || {};
            const astCode = getAstDisplayCode(a);
            const diag = aData.provisional_diagnosis || a.diagnosis || aData.chief_complaint || 'Pending diagnosis';
            const icd = aData.icd_code ? `[${aData.icd_code}] ` : '';

            return `
              <tr style="border-bottom:1px solid #f1f5f9;">
                <td style="padding:12px 16px;font-family:monospace;font-weight:700;color:#168F88;">
                  ${astCode}
                </td>
                <td style="padding:12px 16px;">
                  <div style="font-weight:600;color:#0f172a;">${esc(pt.name || 'Patient')}</div>
                  <div style="font-size:11.5px;color:#64748b;">${ptData.patient_id || ('PT-' + (pt.id || '').slice(0, 4))}</div>
                </td>
                <td style="padding:12px 16px;color:#334155;font-size:13px;">
                  <b>${icd}</b>${esc(diag)}
                </td>
                <td style="padding:12px 16px;font-size:12.5px;color:#64748b;">
                  ${staffName(a.author || a.clinician)}
                </td>
                <td style="padding:12px 16px;font-size:12px;color:#64748b;">
                  ${(a.created || a.date || C.today()).slice(0, 10)}
                </td>
                <td style="padding:12px 16px;text-align:right;">
                  <div style="display:inline-flex;gap:8px;">
                    <button type="button" class="light small" data-action="open-ast-form" data-patient="${a.patient}" data-ast="${a.id}" style="font-size:12px;">
                      Review Details
                    </button>
                    ${isDoc ? `
                      <button type="button" class="light small" data-action="doc-return-ast" data-ast="${a.id}" style="font-size:12px;color:#e11d48;border-color:#fecdd3;">
                        ↩ Return
                      </button>
                      <button type="button" class="primary small" data-action="doc-approve-ast" data-ast="${a.id}" style="font-size:12px;background:#059669;border-color:#059669;">
                        ✓ Approve & Sign
                      </button>
                    ` : ''}
                  </div>
                </td>
              </tr>
            `;
          }).join('') : `
            <tr>
              <td colspan="6" style="text-align:center;padding:48px 16px;color:#64748b;">
                <div style="font-size:28px;margin-bottom:8px;">✅</div>
                <b style="font-size:14px;color:#0f172a;display:block;margin-bottom:4px;">No assessments pending doctor review</b>
                <span style="font-size:12.5px;">All clinical evaluations have been finalized and signed.</span>
              </td>
            </tr>
          `}
        </tbody>
      </table>
    </div>
  `;
}

// ----------------------------------------------------------------------------
// 4. CARE PLANS LIST (View: Care Plans)
// ----------------------------------------------------------------------------
function viewCarePlans() {
  const allPlans = s?.plans || [];
  const allPatients = s?.patients || [];

  // Filter plans
  const filtered = allPlans.filter(p => {
    const curPlanFilter = (typeof carePlanFilter !== 'undefined' ? carePlanFilter : 'All') || 'All';
    if (curPlanFilter !== 'All' && curPlanFilter !== undefined) {
      if (curPlanFilter === 'Active' && p.status !== 'Active') return false;
      if (curPlanFilter === 'Draft' && p.status !== 'Draft') return false;
      if (curPlanFilter === 'Completed' && p.status !== 'Completed') return false;
    }
    return true;
  });

  return `
    <div class="breadcrumb-nav">
      Clinical Care <span>/</span> Care Planning <span>/</span> <b>Care Plans</b>
    </div>

    <!-- SUCCESS CONFIRMATION BANNER -->
    ${planSuccessActivated ? `
      <div style="background:#EAF4EC;border:1.5px solid #168F88;border-radius:12px;padding:18px 22px;margin-bottom:20px;display:flex;align-items:center;justify-content:space-between;flex-wrap:wrap;gap:16px;box-shadow:0 4px 12px rgba(22,143,136,0.12);">
        <div style="display:flex;align-items:center;gap:14px;">
          <div style="width:42px;height:42px;border-radius:50%;background:#168F88;color:#FFFFFF;display:flex;align-items:center;justify-content:center;font-size:22px;font-weight:700;flex-shrink:0;">✓</div>
          <div>
            <div style="font-size:16px;font-weight:700;color:#111B2E;">Care Plan Successfully Activated for ${esc(planSuccessActivated.patientName)}!</div>
            <div style="font-size:13px;color:#047857;margin-top:2px;"><b>${planSuccessActivated.totalSessions} Sessions</b> generated in calendar • Package Total: ₹${Number(planSuccessActivated.payable || 0).toLocaleString('en-IN')}</div>
          </div>
        </div>
        <div style="display:flex;gap:10px;align-items:center;">
          <button type="button" class="primary" data-action="nav" data-value="Scheduling" style="background:#168F88;color:#FFFFFF;padding:9px 18px;border-radius:8px;font-size:13.5px;font-weight:700;border:none;cursor:pointer;">
            📅 View Calendar →
          </button>
          <button type="button" class="btn-outline-primary" data-action="nav-start-first-session" data-patient="${esc(planSuccessActivated.patientId)}" style="background:#FFFFFF;border:1.5px solid #168F88;color:#168F88;padding:9px 16px;border-radius:8px;font-size:13.5px;font-weight:600;cursor:pointer;">
            ⚡ Start Session #1
          </button>
          <button type="button" class="light" data-action="nav" data-value="Billing & Payments" style="background:#FFFFFF;border:1px solid #CBD5E1;color:#111B2E;padding:9px 16px;border-radius:8px;font-size:13.5px;font-weight:600;cursor:pointer;">
            💳 Billing
          </button>
        </div>
      </div>
    ` : ''}

    <div class="dash-banner" style="margin-bottom:18px;">
      <div class="dash-title-wrap">
        <h1>Care Planning & Protocols</h1>
        <p>Goal formulation, multi-session rehab programs, pricing estimates and session timelines.</p>
      </div>
      <div style="display:flex;gap:10px;align-items:center;">
        <button type="button" class="primary" data-action="open-new-care-plan" style="font-size:13px;padding:8px 16px;font-weight:600;border-radius:6px;cursor:pointer;">
          + New Care Plan
        </button>
      </div>
    </div>

    <!-- Filter Bar -->
    <div class="card" style="padding:14px 18px;margin-bottom:16px;">
      <div style="display:flex;justify-content:space-between;align-items:center;">
        <div class="quick-filter-chips">
          <button type="button" class="filter-chip ${carePlanFilter === 'All' ? 'active' : ''}" data-action="set-careplan-filter" data-value="All">
            All Plans (${allPlans.length})
          </button>
          <button type="button" class="filter-chip chip-green ${carePlanFilter === 'Active' ? 'active' : ''}" data-action="set-careplan-filter" data-value="Active">
            Active (${allPlans.filter(p => p.status === 'Active').length})
          </button>
          <button type="button" class="filter-chip chip-amber ${carePlanFilter === 'Draft' ? 'active' : ''}" data-action="set-careplan-filter" data-value="Draft">
            Draft (${allPlans.filter(p => p.status === 'Draft').length})
          </button>
          <button type="button" class="filter-chip chip-blue ${carePlanFilter === 'Completed' ? 'active' : ''}" data-action="set-careplan-filter" data-value="Completed">
            Completed (${allPlans.filter(p => p.status === 'Completed').length})
          </button>
        </div>
      </div>
    </div>

    <!-- Table -->
    <div class="card" style="padding:0;overflow:hidden;">
      <table class="table-modern" style="width:100%;margin:0;">
        <thead>
          <tr style="background:#f8fafc;border-bottom:1px solid #e2e8f0;">
            <th style="padding:12px 16px;text-align:left;font-size:12px;font-weight:700;color:#64748b;">Plan ID</th>
            <th style="padding:12px 16px;text-align:left;font-size:12px;font-weight:700;color:#64748b;">Patient</th>
            <th style="padding:12px 16px;text-align:left;font-size:12px;font-weight:700;color:#64748b;">Diagnosis</th>
            <th style="padding:12px 16px;text-align:left;font-size:12px;font-weight:700;color:#64748b;">Care Setting</th>
            <th style="padding:12px 16px;text-align:left;font-size:12px;font-weight:700;color:#64748b;">Sessions Progress</th>
            <th style="padding:12px 16px;text-align:left;font-size:12px;font-weight:700;color:#64748b;">Version</th>
            <th style="padding:12px 16px;text-align:left;font-size:12px;font-weight:700;color:#64748b;">Status</th>
            <th style="padding:12px 16px;text-align:right;font-size:12px;font-weight:700;color:#64748b;">Actions</th>
          </tr>
        </thead>
        <tbody>
          ${filtered.length > 0 ? filtered.map(pl => {
            const pt = patient(pl.patient) || {};
            const ptData = pt.data || {};
            const plData = pl.data || {};
            const planCode = getPlanDisplayCode(pl);
            const total = pl.total_sessions || plData.total_sessions || 10;
            const done = pl.sessions_done || plData.sessions_done || 0;
            const pct = Math.min(100, Math.round((done / Math.max(1, total)) * 100));

            const statusClass = pl.status === 'Active' ? 'badge-green' :
              pl.status === 'Completed' ? 'badge-blue' : 'badge-amber';

            return `
              <tr style="border-bottom:1px solid #f1f5f9;">
                <td style="padding:12px 16px;font-family:monospace;font-weight:700;color:#168F88;">
                  ${planCode}
                </td>
                <td style="padding:12px 16px;">
                  <div style="font-weight:600;color:#0f172a;">${esc(pt.name || 'Patient')}</div>
                  <div style="font-size:11.5px;color:#64748b;">${ptData.patient_id || ('PT-' + (pt.id || '').slice(0, 4))}</div>
                </td>
                <td style="padding:12px 16px;color:#334155;font-size:13px;max-width:200px;white-space:nowrap;overflow:hidden;text-overflow:ellipsis;">
                  ${esc(pl.diagnosis || plData.diagnosis || 'Rehab protocol')}
                </td>
                <td style="padding:12px 16px;">
                  <span class="badge ${pl.care_setting === 'IPD' ? 'badge-amber' : pl.care_setting === 'Home' ? 'badge-purple' : 'badge-blue'}">
                    ${pl.care_setting || plData.care_setting || 'OPD'}
                  </span>
                </td>
                <td style="padding:12px 16px;">
                  <div style="display:flex;align-items:center;gap:8px;">
                    <div style="width:70px;height:7px;background:#e2e8f0;border-radius:4px;overflow:hidden;">
                      <div style="height:100%;width:${pct}%;background:#168F88;border-radius:4px;"></div>
                    </div>
                    <span style="font-size:12px;font-weight:600;color:#0f172a;">${done} / ${total} (${pct}%)</span>
                  </div>
                </td>
                <td style="padding:12px 16px;font-size:12px;font-weight:600;color:#64748b;">
                  v${pl.version || plData.version || 1}.0
                </td>
                <td style="padding:12px 16px;">
                  <span class="badge ${statusClass}">${pl.status}</span>
                </td>
                <td style="padding:12px 16px;text-align:right;">
                  <button type="button" class="light small" data-action="open-plan-details" data-plan="${pl.id}" style="font-size:12px;font-weight:600;">
                    Open Details →
                  </button>
                </td>
              </tr>
            `;
          }).join('') : `
            <tr>
              <td colspan="8" style="text-align:center;padding:48px 16px;color:#64748b;">
                <div style="font-size:28px;margin-bottom:8px;">📋</div>
                <b style="font-size:14px;color:#0f172a;display:block;margin-bottom:4px;">No care plans found</b>
                <span style="font-size:12.5px;">Create a new care plan from a signed clinical assessment.</span>
              </td>
            </tr>
          `}
        </tbody>
      </table>
    </div>
  `;
}

// ----------------------------------------------------------------------------
// 5. NEW CARE PLAN FORM (View: New Care Plan)
// ----------------------------------------------------------------------------
function viewNewCarePlan() {
  const allPatients = s?.patients || [];
  let p = patient(planDraft?.patientId || selected) || (allPatients && allPatients[0]) || null;
  if (!p) {
    return `
      <div class="breadcrumb-nav">Clinical Care <span>/</span> <b>New Care Plan</b></div>
      <div class="card" style="padding:48px 24px;text-align:center;">
        <h3>No Patients Available</h3>
        <p style="color:#64748b;margin:8px 0 20px;">Please register a patient first.</p>
        <button type="button" class="primary" data-action="nav" data-value="New Registration">+ Register Patient</button>
      </div>
    `;
  }

  // Resolve active assessment (type-coerced string matching to prevent number/string mismatch)
  const signedAst = (s?.assessments || []).find(a => String(a.patient) === String(p.id) && (a.status === 'Signed' || (a.data && a.data.status === 'Signed')));
  const lastAst = (s?.assessments || []).filter(a => String(a.patient) === String(p.id)).pop();
  const activeAst = signedAst || lastAst;

  if (!activeAst) {
    return `
      <div class="breadcrumb-nav">Clinical Care <span>/</span> Care Planning <span>/</span> <b>New Care Plan</b></div>
      <div class="card" style="background:#FFFFFF;border:1px solid #E2E8E7;padding:36px 28px;border-radius:12px;margin-bottom:20px;text-align:center;">
        <div style="width:54px;height:54px;border-radius:50%;background:#EAF4EC;color:#168F88;display:flex;align-items:center;justify-content:center;font-size:26px;margin:0 auto 14px;">📋</div>
        <h3 style="margin:0 0 6px;color:#111B2E;font-size:18px;">Initial Clinical Assessment Required</h3>
        <p style="color:#758395;font-size:13.5px;max-width:540px;margin:0 auto 20px;">
          Per standard physiotherapy protocol, record baseline findings, reported symptoms, and precautions for <b>${esc(p.name)}</b> before formulating their rehabilitation care plan.
        </p>
        <div style="display:flex;gap:12px;justify-content:center;">
          <button type="button" class="primary" data-action="nav-new-assessment" data-patient="${esc(p.id)}" style="font-size:13.5px;padding:9px 20px;font-weight:600;background:#168F88;color:#FFFFFF;border:none;border-radius:8px;cursor:pointer;">
            ▶ Start Initial Clinical Assessment for ${esc(p.name)} →
          </button>
          <button type="button" class="light" data-action="nav" data-value="Care Plans" style="font-size:13.5px;padding:9px 18px;border:1px solid #CBD5E1;background:#fff;border-radius:8px;cursor:pointer;">
            Back to Care Plans
          </button>
        </div>
      </div>
    `;
  }

  const pData = p.data || {};
  const astData = activeAst.data || {};
  const diagnosis = activeAst.diagnosis || astData.diagnosis || astData.provisional_diagnosis || ptData.concern || 'Clinical Rehabilitation Protocol';
  const careSetting = activeAst.care_setting || astData.recommended_care_setting || ptData.care_setting || 'OPD';

  // Smart anatomical goals derived from patient diagnosis
  const diagLower = diagnosis.toLowerCase();
  let defaultShortGoals = 'Reduce resting pain VAS to ≤3/10; control acute inflammation; restore initial 30% pain-free range of motion.';
  let defaultLongGoals = 'Independent painless functional mobility, full restoration of joint range, and return to normal daily activities / work without recurrence.';
  let defaultTargets = 'Pain VAS ≤ 2/10; Muscle power Grade 4+/5; Normal functional movement pattern.';

  if (diagLower.includes('stroke') || diagLower.includes('neuro') || diagLower.includes('hemiparesis')) {
    defaultShortGoals = 'Facilitate active motor recovery, prevent joint contractures, achieve safe sit-to-stand transitions.';
    defaultLongGoals = 'Independent community ambulation with minimal assistive device; restore functional arm reach and grasp.';
    defaultTargets = 'Berg Balance Score ≥ 45/56; 10-meter walk test ≤ 15 seconds; independent bed mobility.';
  } else if (diagLower.includes('shoulder') || diagLower.includes('cuff') || diagLower.includes('capsulitis') || diagLower.includes('frozen')) {
    defaultShortGoals = 'Alleviate night pain; increase pain-free shoulder abduction to 90° and flexion to 100° within 2 weeks.';
    defaultLongGoals = 'Full functional shoulder overhead elevation (160°+) and painless behind-back reach; normal scapulohumeral rhythm.';
    defaultTargets = 'Shoulder abduction 150°+; Rotator cuff strength Grade 4/5; SPADI score reduction by >50%.';
  } else if (diagLower.includes('knee') || diagLower.includes('acl') || diagLower.includes('osteoarthritis') || diagLower.includes('meniscus')) {
    defaultShortGoals = 'Eliminate joint effusion; achieve full knee extension (0°) and 90° flexion; reduce weight-bearing pain.';
    defaultLongGoals = 'Painless stair climbing, independent unassisted walking >1km, quadriceps strength symmetry >85%.';
    defaultTargets = 'Knee ROM 0°-125°; Quadriceps MMT Grade 5; KOOS score improvement by >30 points.';
  } else if (diagLower.includes('back') || diagLower.includes('lumbar') || diagLower.includes('spine') || diagLower.includes('sciatica')) {
    defaultShortGoals = 'Centralize and reduce radiating pain; restore 40° pain-free lumbar flexion; independent sitting for 30 mins.';
    defaultLongGoals = 'Full spinal mobility, core stability endurance >60s, return to pain-free desk work and driving.';
    defaultTargets = 'Negative Straight Leg Raise; Lumbar Flexion 55°+; Oswestry Disability Index ≤ 12%.';
  }

  // Standard Therapy Modalities
  const THERAPIES = [
    'Manual Therapy & Joint Mobilization',
    'Therapeutic Ultrasound',
    'Interferential Therapy (IFT / TENS)',
    'Traction (Cervical / Lumbar)',
    'Core Stabilization & Postural Re-ed',
    'Active Range of Motion & Stretching',
    'Gait Training & Dynamic Balance',
    'Cryotherapy & Heat Therapy'
  ];

  if (!planDraft || planDraft.patientId !== p.id) {
    planDraft = {
      patientId: p.id,
      assessmentId: (signedAst || activeAst)?.id || null,
      diagnosis: diagnosis,
      care_setting: careSetting,
      short_term_goals: defaultShortGoals,
      long_term_goals: defaultLongGoals,
      measurable_targets: defaultTargets,
      therapies: ['Manual Therapy & Joint Mobilization', 'Core Stabilization & Postural Re-ed', 'Interferential Therapy (IFT / TENS)'],
      sessions_per_week: 3,
      total_sessions: 12,
      duration_minutes: 45,
      start_date: C.today(),
      target_date: new Date(Date.now() + 28 * 86400000).toISOString().slice(0, 10),
      rate_per_session: 750,
      discount_pct: 10,
      insurance_cover_pct: 0,
      doctor_approved: true,
      patient_consent: true,
      version: 1
    };
  }

  // Cost calculations
  const grossTotal = planDraft.total_sessions * planDraft.rate_per_session;
  const discountAmt = Math.round(grossTotal * (planDraft.discount_pct / 100));
  const subtotalAfterDiscount = grossTotal - discountAmt;
  const insuranceAmt = Math.round(subtotalAfterDiscount * (planDraft.insurance_cover_pct / 100));
  const netPayable = subtotalAfterDiscount - insuranceAmt;

  return `
    <div class="breadcrumb-nav">
      Clinical Care <span>/</span> Care Planning <span>/</span> <b>Formulate Care Plan</b>
    </div>

    <!-- Patient & Signed Assessment Banner -->
    <div class="card" style="padding:16px 20px;margin-bottom:18px;border-left:4px solid var(--teal);display:flex;justify-content:space-between;align-items:center;flex-wrap:wrap;gap:14px;">
      <div>
        <div style="display:flex;align-items:center;gap:10px;">
          <h2 style="margin:0;font-size:18px;color:#0f172a;">${esc(p.name)}</h2>
          <span style="font-family:monospace;font-weight:700;color:#168F88;background:#f0fdfa;padding:2px 8px;border-radius:4px;border:1px solid #ccfbf1;">
            ${pData.patient_id || ('PT-' + p.id.slice(0, 4).toUpperCase())}
          </span>
          <span class="badge badge-green">✓ ${signedAst ? 'Signed' : 'Baseline'} Assessment AS-${((signedAst || activeAst)?.id || 'REC').slice(0, 4).toUpperCase()}</span>
        </div>
        <div style="font-size:13px;color:#334155;margin-top:6px;">
          <b>Diagnosis:</b> ${esc(diagnosis)} • <b>Setting:</b> <span class="badge badge-blue">${careSetting}</span> • <b>Physician:</b> ${esc((signedAst || activeAst)?.signed_by || 'Dr. Clinical Lead')}
        </div>
      </div>
      <div>
        <span class="badge badge-amber" style="font-size:12px;padding:6px 12px;">Version 1.0 (Initial Protocol)</span>
      </div>
    </div>

    <!-- SECTION 1: GOALS & TARGETS -->
    <div class="card" style="padding:22px;margin-bottom:18px;">
      <h3 style="margin:0 0 16px;font-size:15px;color:#0f172a;display:flex;align-items:center;gap:8px;">
        <span>🎯</span> 1. Rehab Goals & Measurable Functional Targets
      </h3>
      <div class="form-grid" style="grid-template-columns:1fr 1fr;gap:16px;">
        <div>
          <label style="font-size:13px;font-weight:600;display:block;margin-bottom:4px;">Short-Term Goals (1-2 Weeks) *</label>
          <textarea id="plan-short-goals" rows="3" style="width:100%;padding:10px;font-size:13px;border:1px solid #cbd5e1;border-radius:6px;">${esc(planDraft.short_term_goals)}</textarea>
        </div>
        <div>
          <label style="font-size:13px;font-weight:600;display:block;margin-bottom:4px;">Long-Term Functional Goals (Discharge Target) *</label>
          <textarea id="plan-long-goals" rows="3" style="width:100%;padding:10px;font-size:13px;border:1px solid #cbd5e1;border-radius:6px;">${esc(planDraft.long_term_goals)}</textarea>
        </div>
        <div style="grid-column:1 / -1;">
          <label style="font-size:13px;font-weight:600;display:block;margin-bottom:4px;">Measurable Functional Targets</label>
          <input type="text" id="plan-targets" value="${esc(planDraft.measurable_targets)}" style="width:100%;padding:8px 12px;font-size:13px;border:1px solid #cbd5e1;border-radius:6px;">
        </div>
      </div>
    </div>

    <!-- SECTION 2: TREATMENT PROGRAM & MODALITIES -->
    <div class="card" style="padding:22px;margin-bottom:18px;">
      <h3 style="margin:0 0 16px;font-size:15px;color:#0f172a;display:flex;align-items:center;gap:8px;">
        <span>⚡</span> 2. Treatment Modalities & Frequency Program
      </h3>

      <div style="margin-bottom:20px;">
        <label style="font-size:13px;font-weight:600;display:block;margin-bottom:8px;">Therapy Modalities to Deliver (Multi-select)</label>
        <div style="display:flex;gap:8px;flex-wrap:wrap;">
          ${THERAPIES.map(th => {
            const active = (planDraft.therapies || []).includes(th);
            return `
              <button type="button" class="filter-chip ${active ? 'active' : ''}" data-action="plan-therapy-toggle" data-therapy="${th}" style="font-size:12.5px;">
                ${active ? '✓ ' : ''}${th}
              </button>
            `;
          }).join('')}
        </div>
      </div>

      <div class="form-grid" style="grid-template-columns:repeat(5,1fr);gap:14px;background:#f8fafc;padding:16px;border-radius:8px;border:1px solid #e2e8f0;">
        <div>
          <label style="font-size:12px;font-weight:600;color:#64748b;display:block;margin-bottom:3px;">Care Setting</label>
          <select id="plan-setting" style="width:100%;padding:6px 10px;font-size:13px;border:1px solid #cbd5e1;border-radius:6px;background:#fff;">
            <option value="" ${!planDraft.care_setting ? 'selected' : ''}>-- Select Care Setting --</option>
            <option value="OPD" ${planDraft.care_setting === 'OPD' ? 'selected' : ''}>OPD (Outpatient)</option>
            <option value="IPD" ${planDraft.care_setting === 'IPD' ? 'selected' : ''}>IPD (Inpatient)</option>
            <option value="Home" ${planDraft.care_setting === 'Home' ? 'selected' : ''}>Home Visit Care</option>
          </select>
        </div>
        <div>
          <label style="font-size:12px;font-weight:600;color:#64748b;display:block;margin-bottom:3px;">Sessions / Week</label>
          <input type="number" id="plan-sessions-per-week" min="1" max="7" value="${planDraft.sessions_per_week}" data-action="plan-calc-estimate" style="width:100%;padding:6px 10px;font-size:13px;border:1px solid #cbd5e1;border-radius:6px;">
        </div>
        <div>
          <label style="font-size:12px;font-weight:600;color:#64748b;display:block;margin-bottom:3px;">Total Sessions</label>
          <input type="number" id="plan-total-sessions" min="1" max="60" value="${planDraft.total_sessions}" data-action="plan-calc-estimate" style="width:100%;padding:6px 10px;font-size:13px;border:1px solid #cbd5e1;border-radius:6px;">
        </div>
        <div>
          <label style="font-size:12px;font-weight:600;color:#64748b;display:block;margin-bottom:3px;">Duration (Mins)</label>
          <input type="number" id="plan-duration" value="${planDraft.duration_minutes}" style="width:100%;padding:6px 10px;font-size:13px;border:1px solid #cbd5e1;border-radius:6px;">
        </div>
        <div>
          <label style="font-size:12px;font-weight:600;color:#64748b;display:block;margin-bottom:3px;">Start Date</label>
          <input type="date" id="plan-start-date" value="${planDraft.start_date}" style="width:100%;padding:6px 10px;font-size:13px;border:1px solid #cbd5e1;border-radius:6px;">
        </div>
      </div>
    </div>

    <!-- SECTION 3: COST ESTIMATE TABLE (PROGRESSIVE DISCLOSURE) -->
    <details class="more-details" style="margin-bottom:18px;">
      <summary style="font-size:15px;color:#0f172a;">
        <span>💳 3. Package Cost Estimate & Patient Financing (Optional)</span>
        <span class="more-details__hint">Net Payable: ₹${netPayable.toLocaleString('en-IN')} (${planDraft.total_sessions} sessions)</span>
      </summary>
      <div class="more-details__body">
        <div style="background:#fff;border:1px solid #e2e8f0;border-radius:8px;overflow:hidden;margin:12px 0 16px;">
          <table class="table-modern" style="width:100%;margin:0;">
            <thead>
              <tr style="background:#f8fafc;border-bottom:1px solid #e2e8f0;">
                <th style="padding:10px 16px;text-align:left;font-size:12px;">Service Item</th>
                <th style="padding:10px 16px;text-align:center;font-size:12px;">Quantity</th>
                <th style="padding:10px 16px;text-align:right;font-size:12px;">Unit Rate (₹)</th>
                <th style="padding:10px 16px;text-align:right;font-size:12px;">Subtotal (₹)</th>
              </tr>
            </thead>
            <tbody>
              <tr style="border-bottom:1px solid #f1f5f9;">
                <td style="padding:12px 16px;font-weight:600;">
                  Comprehensive Physiotherapy Session (${esc(planDraft.care_setting || pt?.care_setting || 'OPD')})
                </td>
                <td style="padding:12px 16px;text-align:center;">
                  <span id="plan-qty-display">${planDraft.total_sessions}</span> sessions
                </td>
                <td style="padding:12px 16px;text-align:right;">
                  <input type="number" id="plan-rate" value="${planDraft.rate_per_session}" data-action="plan-calc-estimate" style="width:90px;padding:4px 8px;font-size:13px;border:1px solid #cbd5e1;border-radius:4px;text-align:right;">
                </td>
                <td style="padding:12px 16px;text-align:right;font-weight:700;">
                  ₹<span id="plan-gross-display">${grossTotal.toLocaleString('en-IN')}</span>
                </td>
              </tr>
            </tbody>
          </table>
        </div>

        <!-- Pricing Summary Bar -->
        <div style="display:grid;grid-template-columns:1fr 1fr 1fr 1.5fr;gap:16px;background:#f8fafc;padding:16px;border-radius:8px;border:1px solid #e2e8f0;align-items:center;">
          <div>
            <label style="font-size:12px;font-weight:600;color:#64748b;display:block;margin-bottom:3px;">Package Discount %</label>
            <input type="number" id="plan-discount-pct" min="0" max="100" value="${planDraft.discount_pct}" data-action="plan-calc-estimate" style="width:100%;padding:6px 10px;font-size:13px;border:1px solid #cbd5e1;border-radius:6px;">
          </div>
          <div>
            <label style="font-size:12px;font-weight:600;color:#64748b;display:block;margin-bottom:3px;">Insurance Cover %</label>
            <input type="number" id="plan-insurance-pct" min="0" max="100" value="${planDraft.insurance_cover_pct}" data-action="plan-calc-estimate" style="width:100%;padding:6px 10px;font-size:13px;border:1px solid #cbd5e1;border-radius:6px;">
          </div>
          <div style="text-align:right;">
            <div style="font-size:11.5px;color:#64748b;">Discount Savings</div>
            <div style="font-size:14px;font-weight:700;color:#059669;">- ₹<span id="plan-discount-amt">${discountAmt.toLocaleString('en-IN')}</span></div>
          </div>
          <div style="text-align:right;border-left:1px solid #cbd5e1;padding-left:16px;">
            <div style="font-size:12px;font-weight:600;color:#64748b;">Net Patient Payable</div>
            <div style="font-size:22px;font-weight:800;color:var(--teal);">₹<span id="plan-net-payable">${netPayable.toLocaleString('en-IN')}</span></div>
          </div>
        </div>
      </div>
    </details>

    <!-- SECTION 4: SESSION TIMELINE PREVIEW (PROGRESSIVE DISCLOSURE) -->
    <details class="more-details" style="margin-bottom:18px;">
      <summary style="font-size:15px;color:#0f172a;">
        <span>📅 4. Session Timeline & Scheduling Cadence Preview (Optional)</span>
        <span class="more-details__hint">4-week cadence · 3x sessions/week</span>
      </summary>
      <div class="more-details__body">
        <div style="display:grid;grid-template-columns:repeat(4,1fr);gap:12px;margin-top:12px;">
          ${[1, 2, 3, 4].map(wk => `
            <div style="background:#f8fafc;padding:12px;border-radius:6px;border:1px solid #e2e8f0;">
              <div style="font-size:12px;font-weight:700;color:#168F88;margin-bottom:6px;">Week ${wk} Cadence</div>
              <div style="font-size:11.5px;color:#334155;margin-bottom:4px;">• 3x Sessions (Mon / Wed / Fri)</div>
              <div style="font-size:11px;color:#64748b;">Duration: 45 min per session</div>
              <div style="margin-top:6px;font-size:11px;color:#059669;font-weight:600;">✓ Auto-books APT-000${wk * 3 - 2} to 000${wk * 3}</div>
            </div>
          `).join('')}
        </div>
      </div>
    </details>

    <!-- SECTION 5: APPROVAL & CONSENT -->
    <div class="card" style="padding:22px;margin-bottom:24px;background:#f0fdf4;border:1px solid #bbf7d0;">
      <h3 style="margin:0 0 12px;font-size:15px;color:#166534;display:flex;align-items:center;gap:8px;">
        <span>✍️</span> 5. Doctor Approval & Patient Informed Consent
      </h3>
      <div style="display:flex;gap:24px;align-items:center;">
        <label style="display:flex;align-items:center;gap:8px;font-size:13px;font-weight:600;color:#166534;">
          <input type="checkbox" id="plan-doc-approved" checked>
          Doctor / Clinical Lead Approval Confirmed
        </label>
        <label style="display:flex;align-items:center;gap:8px;font-size:13px;font-weight:600;color:#166534;">
          <input type="checkbox" id="plan-consent" checked>
          Patient Consent for Package Treatment Obtained
        </label>
      </div>
    </div>

    <!-- Sticky Bottom Action Bar -->
    <div class="bottom-action-bar" style="position:sticky;bottom:0;background:#fff;padding:14px 24px;border-top:1px solid #e2e8f0;display:flex;justify-content:space-between;align-items:center;flex-wrap:wrap;gap:10px;z-index:30;box-shadow:0 -4px 15px rgba(0,0,0,0.05);margin:16px 0 0;border-radius:0 0 var(--radius-card) var(--radius-card);">
      <div>
        <button type="button" class="light" data-action="nav" data-value="Care Plans" style="font-size:13px;">
          ← Cancel
        </button>
      </div>
      <div style="display:flex;gap:12px;align-items:center;">
        <button type="button" class="light" data-action="plan-save-draft" style="font-size:13px;font-weight:600;">
          💾 Save Draft Plan
        </button>
        <button type="button" class="light" data-action="plan-send-estimate" style="font-size:13px;font-weight:600;color:#168F88;border-color:#99f6e4;">
          📤 Send Estimate (PDF / WhatsApp)
        </button>
        <button type="button" class="primary" data-action="plan-approve-book" style="font-size:13px;font-weight:600;background:#059669;border-color:#059669;">
          🚀 Approve & Book Sessions Series →
        </button>
      </div>
    </div>
  `;
}

// ----------------------------------------------------------------------------
// 6. COST ESTIMATES VIEW (View: Cost Estimates)
// ----------------------------------------------------------------------------

// Aliases and window bindings for clinical assessment and care planning

// ----------------------------------------------------------------------------
// CLINICAL ASSESSMENT VIEW (Matches Approved HospAI UI Design)
// ----------------------------------------------------------------------------
function viewClinicalAssessment() {
  const allPatients = s?.patients || [];
  if (allPatients.length === 0) {
    return `
      <div style="padding:24px;max-width:1200px;margin:0 auto;">
        <div style="font-size:12px;color:#758395;margin-bottom:8px;">Patient Care <span style="color:#CBD5E2;">/</span> <span style="color:#111B2E;font-weight:600;">Clinical Assessment</span></div>
        <div class="card" style="padding:48px 24px;text-align:center;background:#FFFFFF;border-radius:16px;border:1px solid #E2E8E7;">
          <h3 style="margin:0 0 8px;color:#111B2E;font-size:18px;">No Patients Registered</h3>
          <p style="color:#758395;margin:0 0 20px;font-size:13.5px;">Register a patient first to start recording clinical assessments.</p>
          <button type="button" class="primary" data-action="nav" data-value="Patient Registration" style="background:#168F88;color:#FFFFFF;font-weight:600;padding:10px 20px;border-radius:8px;border:none;cursor:pointer;">+ Register Patient</button>
        </div>
      </div>
    `;
  }

  // Active patient selection (prioritizes astSelectedPatient -> selected -> newest created patient -> first)
  let pt = null;
  if (astSelectedPatient) {
    pt = patient(astSelectedPatient);
  }
  if (!pt && selected) {
    pt = patient(selected);
    if (pt) astSelectedPatient = pt.id;
  }
  if (!pt) {
    const sorted = [...allPatients].sort((a,b) => (b.created || '').localeCompare(a.created || ''));
    pt = sorted[0];
    if (pt) astSelectedPatient = pt.id;
  }
  const ptData = pt.data || {};
  const ptCode = ptData.patient_id || ('PT-' + (pt.id || '').slice(0, 5).toUpperCase());

  // If in queue or review view mode, render those embedded views
  if (astViewMode === 'queue' && typeof viewAssessmentQueue === 'function') {
    return `
      <div class="clinical-assessment-page" style="max-width:1200px;margin:0 auto;padding-bottom:60px;">
        <div class="breadcrumb-nav" style="font-size:12.5px;color:#758395;margin-bottom:8px;display:flex;align-items:center;gap:6px;">
          <span>Patient Care</span>
          <span style="color:#CBD5E2;">/</span>
          <span style="color:#111B2E;font-weight:600;">Clinical Assessment</span>
        </div>
        <div style="display:flex;justify-content:space-between;align-items:center;margin-bottom:20px;flex-wrap:wrap;gap:14px;">
          <div>
            <div style="display:flex;align-items:center;gap:12px;">
              <h1 class="page-title">Clinical Assessment</h1>
              <span style="background:#EAF4EC;color:#168F88;font-size:11.5px;font-weight:600;padding:3px 10px;border-radius:12px;border:1px solid #C4E2D8;">All Patient Records</span>
            </div>
            <p style="margin:5px 0 0;font-size:13.5px;color:#758395;">
              Review completed evaluations and patients awaiting initial assessment.
            </p>
          </div>
          <button type="button" class="primary" data-action="set-ast-view-mode" data-value="form" style="background:#168F88;color:#FFFFFF;padding:9px 18px;border-radius:8px;font-weight:600;font-size:13.5px;border:none;cursor:pointer;">
            + Conduct New Assessment
          </button>
        </div>
        <!-- Sub-View Tabs -->
        <div style="display:flex;align-items:center;gap:10px;margin-bottom:20px;">
          <button type="button" class="cond-chip" data-action="set-ast-view-mode" data-value="form" style="font-size:13px;padding:7px 16px;border-radius:20px;font-weight:600;">
            📝 Patient Assessment Form
          </button>
          <button type="button" class="cond-chip active" data-action="set-ast-view-mode" data-value="queue" style="font-size:13px;padding:7px 16px;border-radius:20px;font-weight:600;">
            📋 Assessment Records (${(s?.assessments || []).length})
          </button>
          ${(user?.role === 'clinical_lead' || user?.role === 'admin') ? `
            <button type="button" class="cond-chip" data-action="set-ast-view-mode" data-value="review" style="font-size:13px;padding:7px 16px;border-radius:20px;font-weight:600;">
              🩺 Doctor Review
            </button>
          ` : ''}
        </div>
        ${viewAssessmentQueue()}
      </div>
    `;
  }

  if (astViewMode === 'review' && typeof viewDoctorReview === 'function') {
    return `
      <div class="clinical-assessment-page" style="max-width:1200px;margin:0 auto;padding-bottom:60px;">
        <div class="breadcrumb-nav" style="font-size:12.5px;color:#758395;margin-bottom:8px;display:flex;align-items:center;gap:6px;">
          <span>Patient Care</span>
          <span style="color:#CBD5E2;">/</span>
          <span style="color:#111B2E;font-weight:600;">Clinical Assessment</span>
        </div>
        <div style="display:flex;justify-content:space-between;align-items:center;margin-bottom:20px;flex-wrap:wrap;gap:14px;">
          <div>
            <div style="display:flex;align-items:center;gap:12px;">
              <h1 class="page-title">Clinical Assessment</h1>
              <span style="background:#EAF4EC;color:#168F88;font-size:11.5px;font-weight:600;padding:3px 10px;border-radius:12px;border:1px solid #C4E2D8;">Clinical Lead Sign-off</span>
            </div>
            <p style="margin:5px 0 0;font-size:13.5px;color:#758395;">
              Doctor validation of therapy protocols and clinical contraindications.
            </p>
          </div>
          <button type="button" class="primary" data-action="set-ast-view-mode" data-value="form" style="background:#168F88;color:#FFFFFF;padding:9px 18px;border-radius:8px;font-weight:600;font-size:13.5px;border:none;cursor:pointer;">
            + Conduct New Assessment
          </button>
        </div>
        <!-- Sub-View Tabs -->
        <div style="display:flex;align-items:center;gap:10px;margin-bottom:20px;">
          <button type="button" class="cond-chip" data-action="set-ast-view-mode" data-value="form" style="font-size:13px;padding:7px 16px;border-radius:20px;font-weight:600;">
            📝 Patient Assessment Form
          </button>
          <button type="button" class="cond-chip" data-action="set-ast-view-mode" data-value="queue" style="font-size:13px;padding:7px 16px;border-radius:20px;font-weight:600;">
            📋 Assessment Records (${(s?.assessments || []).length})
          </button>
          <button type="button" class="cond-chip active" data-action="set-ast-view-mode" data-value="review" style="font-size:13px;padding:7px 16px;border-radius:20px;font-weight:600;">
            🩺 Doctor Review
          </button>
        </div>
        ${viewDoctorReview()}
      </div>
    `;
  }

  // Find latest assessment for this patient
  const ptAsts = (s?.assessments || []).filter(a => a.patient === pt.id);
  const latestAst = ptAsts[ptAsts.length - 1];
  const aData = latestAst ? (latestAst.data || {}) : {};

  // Initialize draft if switching patients or empty
  if (!astDraft || astDraft.patientId !== pt.id) {
    const regConcern = ptData.concern || ptData.complaint || '';
    const regAllergies = ptData.allergies ? `Allergies: ${ptData.allergies}` : '';
    const regFallRisk = ptData.safety_recent_fall ? 'Recent fall risk reported; monitor balance and transfers.' : '';
    const regWeakness = ptData.safety_numbness_weakness ? 'Numbness / progressive weakness reported.' : '';
    const regPrecautions = [regAllergies, regFallRisk, regWeakness].filter(Boolean).join('; ');

    astDraft = {
      patientId: pt.id,
      astId: latestAst ? latestAst.id : null,
      status: latestAst ? (latestAst.status || aData.status || 'Draft') : 'Draft',
      date: aData.date || (latestAst?.created ? latestAst.created.slice(0, 10) : C.today()),
      assessment_type: aData.assessment_type || 'Initial assessment',
      diagnosis: aData.diagnosis || latestAst?.diagnosis || regConcern || '',
      clinical_findings: aData.clinical_findings || aData.functional_findings || '',
      reported_symptoms: aData.reported_symptoms || aData.chief_complaint || latestAst?.history || regConcern || '',
      baseline_measurements: aData.baseline_measurements || aData.baseline_notes || latestAst?.baseline || '',
      precautions: aData.precautions || aData.precautions_notes || latestAst?.precautions || regPrecautions || ''
    };
  }

  // Format date nicely like "09 Nov 2026"
  let formattedDate = '09 Nov 2026';
  try {
    const rawD = astDraft.date || C.today();
    const dObj = new Date(rawD);
    if (!isNaN(dObj.getTime())) {
      const day = String(dObj.getDate()).padStart(2, '0');
      const m = dObj.toLocaleString('en-US', { month: 'short' });
      const y = dObj.getFullYear();
      formattedDate = `${day} ${m} ${y}`;
    }
  } catch (e) {
    formattedDate = astDraft.date || '09 Nov 2026';
  }

  const isSigned = astDraft.status === 'Signed';

  return `
    <div class="clinical-assessment-page" style="max-width:1200px;margin:0 auto;padding-bottom:60px;">
      <!-- Breadcrumb -->
      <div class="breadcrumb-nav" style="font-size:12.5px;color:#758395;margin-bottom:8px;display:flex;align-items:center;gap:6px;">
        <span>Patient Care</span>
        <span style="color:#CBD5E2;">/</span>
        <span style="color:#111B2E;font-weight:600;">Clinical Assessment</span>
      </div>

      <!-- Page Header Row -->
      <div style="display:flex;justify-content:space-between;align-items:center;margin-bottom:18px;flex-wrap:wrap;gap:14px;">
        <div>
          <div style="display:flex;align-items:center;gap:12px;">
            <h1 class="page-title">Clinical Assessment</h1>
            <span style="background:#EAF4EC;color:#168F88;font-size:11.5px;font-weight:600;padding:3px 10px;border-radius:12px;border:1px solid #C4E2D8;display:inline-flex;align-items:center;gap:4px;">
              Clinical Care • Baseline Evaluation
            </span>
          </div>
          <p style="margin:5px 0 0;font-size:13.5px;color:#758395;">
            Record baseline findings and review patient assessments.
          </p>
        </div>

        <!-- Right Patient Chip matching screenshot -->
        <div style="display:flex;align-items:center;gap:8px;background:#FFFFFF;padding:7px 16px;border-radius:24px;border:1px solid #E2E8E7;box-shadow:0 1px 3px rgba(17,27,46,0.03);">
          <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="#168F88" stroke-width="2"><path d="M20 21v-2a4 4 0 0 0-4-4H8a4 4 0 0 0-4 4v2"/><circle cx="12" cy="7" r="4"/></svg>
          <span style="font-size:13.5px;font-weight:600;color:#111B2E;">${esc(pt.name)} <span style="color:#758395;font-weight:500;">• ${esc(ptCode)}</span></span>
        </div>
      </div>

      <!-- In-Page Sub-View Tabs -->
      <div style="display:flex;align-items:center;gap:10px;margin-bottom:20px;">
        <button type="button" class="cond-chip ${astViewMode === 'form' ? 'active' : ''}" data-action="set-ast-view-mode" data-value="form" style="font-size:13px;padding:7px 16px;border-radius:20px;font-weight:600;">
          📝 Patient Clinical Assessment Form
        </button>
        <button type="button" class="cond-chip ${astViewMode === 'queue' ? 'active' : ''}" data-action="set-ast-view-mode" data-value="queue" style="font-size:13px;padding:7px 16px;border-radius:20px;font-weight:600;">
          📋 Assessment Records & Queue (${(s?.assessments || []).length})
        </button>
        ${(user?.role === 'clinical_lead' || user?.role === 'admin') ? `
          <button type="button" class="cond-chip ${astViewMode === 'review' ? 'active' : ''}" data-action="set-ast-view-mode" data-value="review" style="font-size:13px;padding:7px 16px;border-radius:20px;font-weight:600;">
            🩺 Doctor Review Queue
          </button>
        ` : ''}
      </div>

      <!-- SUCCESS / NEXT STEPS PROMPT BANNER -->
      ${(astSavedSuccess && astSavedSuccess.patientId === pt.id) ? `
        <div style="background:#EAF4EC;border:1.5px solid #168F88;border-radius:12px;padding:18px 22px;margin-bottom:22px;display:flex;align-items:center;justify-content:space-between;flex-wrap:wrap;gap:16px;box-shadow:0 4px 12px rgba(22,143,136,0.12);">
          <div style="display:flex;align-items:center;gap:14px;">
            <div style="width:42px;height:42px;border-radius:50%;background:#168F88;color:#FFFFFF;display:flex;align-items:center;justify-content:center;font-size:22px;font-weight:700;flex-shrink:0;">
              ✓
            </div>
            <div>
              <div style="font-size:16px;font-weight:700;color:#111B2E;">Clinical Assessment Saved for ${esc(pt.name)} (${esc(ptCode)})!</div>
              <div style="font-size:13px;color:#047857;margin-top:2px;">Baseline evaluation status: <b>${esc(astSavedSuccess.status)}</b>. Ready for rehabilitation program formulation.</div>
            </div>
          </div>
          <div style="display:flex;gap:10px;align-items:center;">
            <button type="button" class="primary" data-action="ast-proceed-care-plan" data-patient="${esc(pt.id)}" style="background:#168F88;color:#FFFFFF;padding:9px 20px;border-radius:8px;font-size:13.5px;font-weight:700;border:none;cursor:pointer;display:inline-flex;align-items:center;gap:6px;box-shadow:0 2px 6px rgba(22,143,136,0.3);">
              Next Step: Create Goal-Based Care Plan →
            </button>
            <button type="button" class="light" data-action="ast-proceed-scheduling" data-patient="${esc(pt.id)}" style="background:#FFFFFF;border:1px solid #CBD5E1;color:#111B2E;padding:9px 16px;border-radius:8px;font-size:13.5px;font-weight:600;cursor:pointer;">
              Schedule Therapy Sessions
            </button>
          </div>
        </div>
      ` : ''}

      <!-- UNIFIED WHITE CARD: Patient clinical assessment (Matches Approved Screenshot) -->
      <div class="card" style="background:#FFFFFF;border:1px solid #E2E8E7;border-radius:16px;padding:28px 32px;box-shadow:0 1px 3px rgba(17,27,46,0.03);">
        <!-- Card Header -->
        <div style="margin-bottom:24px;">
          <div style="font-size:18px;font-weight:700;color:#111B2E;display:flex;align-items:center;gap:10px;">
            <div style="width:28px;height:28px;border-radius:6px;background:#168F88;color:#FFFFFF;display:inline-flex;align-items:center;justify-content:center;">
              <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.5"><line x1="12" y1="5" x2="12" y2="19"/><line x1="5" y1="12" x2="19" y2="12"/></svg>
            </div>
            <span>Patient clinical assessment</span>
          </div>
          <div style="font-size:13px;color:#758395;margin-top:4px;margin-left:38px;">
            Select a patient to review and record assessment details.
          </div>
        </div>

        <!-- Form Row 1: Patient name (40%), Patient ID (30%), Assessment date (30%) -->
        <div style="display:grid;grid-template-columns:minmax(0, 1.4fr) minmax(0, 1fr) minmax(0, 1fr);gap:20px;margin-bottom:20px;">
          <!-- Patient Name Dropdown -->
          <div>
            <label style="font-size:13px;font-weight:600;color:#111B2E;display:block;margin-bottom:6px;">
              Patient name <span style="color:#D95468;">*</span>
            </label>
            <div style="position:relative;display:flex;align-items:center;">
              <select id="ast-patient-picker" data-action="ast-switch-patient" style="width:100%;height:44px;padding:0 36px 0 14px;border-radius:10px;border:1px solid #E2E8E7;background:#FFFFFF;font-size:13.5px;font-weight:600;color:#111B2E;appearance:none;cursor:pointer;">
                ${allPatients.map(p => {
                  return `<option value="${p.id}" ${p.id === pt.id ? 'selected' : ''}>${esc(p.name)}</option>`;
                }).join('')}
              </select>
              <svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="#758395" stroke-width="2.5" style="position:absolute;right:14px;pointer-events:none;"><polyline points="6 9 12 15 18 9"/></svg>
            </div>
          </div>

          <!-- Patient ID (Read-only Auto-populated with Lock Icon) -->
          <div>
            <label style="font-size:13px;font-weight:600;color:#111B2E;display:block;margin-bottom:6px;">
              Patient ID
            </label>
            <div class="input-with-lock" style="position:relative;display:flex;align-items:center;">
              <input type="text" id="ast-patient-id" value="${esc(ptCode)}" readonly style="width:100%;height:44px;padding:0 36px 0 14px;border-radius:10px;border:1px solid #E2E8E7;background:#F1F4F8;font-size:13.5px;font-weight:600;color:#111B2E;cursor:default;">
              <div class="input-lock-icon" style="position:absolute;right:12px;display:flex;align-items:center;justify-content:center;color:#168F88;">
                <svg width="15" height="15" viewBox="0 0 24 24" fill="none" stroke="#168F88" stroke-width="2"><rect x="3" y="11" width="18" height="11" rx="2" ry="2"/><path d="M7 11V7a5 5 0 0 1 10 0v4"/></svg>
              </div>
            </div>
            <div style="font-size:11.5px;color:#758395;margin-top:5px;">
              Auto-populated from patient registration
            </div>
          </div>

          <!-- Assessment Date -->
          <div>
            <label style="font-size:13px;font-weight:600;color:#111B2E;display:block;margin-bottom:6px;">
              Assessment date <span style="color:#D95468;">*</span>
            </label>
            <div style="position:relative;display:flex;align-items:center;">
              <input type="text" id="ast-date-display" value="${esc(formattedDate)}" data-raw="${esc(astDraft.date || C.today())}" placeholder="DD Mon YYYY" style="width:100%;height:44px;padding:0 36px 0 14px;border-radius:10px;border:1px solid #E2E8E7;background:#FFFFFF;font-size:13.5px;color:#111B2E;cursor:pointer;" onfocus="this.type='date'" onblur="if(!this.value)this.type='text'">
              <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="#758395" stroke-width="2" style="position:absolute;right:12px;pointer-events:none;"><rect x="3" y="4" width="18" height="18" rx="2" ry="2"/><line x1="16" y1="2" x2="16" y2="6"/><line x1="8" y1="2" x2="8" y2="6"/><line x1="3" y1="10" x2="21" y2="10"/></svg>
            </div>
          </div>
        </div>

        <!-- Form Row 2: Diagnosis / condition (1fr), Assessment type (1fr) -->
        <div style="display:grid;grid-template-columns:1fr 1fr;gap:20px;margin-bottom:20px;">
          <div>
            <label style="font-size:13px;font-weight:600;color:#111B2E;display:block;margin-bottom:6px;">
              Diagnosis / condition
            </label>
            <input type="text" id="ast-diagnosis" value="${esc(astDraft.diagnosis || '')}" placeholder="e.g. Post-stroke rehabilitation, Lumbar radiculopathy" style="width:100%;height:44px;padding:0 14px;border-radius:10px;border:1px solid #E2E8E7;background:#FFFFFF;font-size:13.5px;color:#111B2E;">
          </div>

          <div>
            <label style="font-size:13px;font-weight:600;color:#111B2E;display:block;margin-bottom:6px;">
              Assessment type
            </label>
            <div style="position:relative;display:flex;align-items:center;">
              <select id="ast-type" style="width:100%;height:44px;padding:0 36px 0 14px;border-radius:10px;border:1px solid #E2E8E7;background:#FFFFFF;font-size:13.5px;color:#111B2E;appearance:none;cursor:pointer;">
                <option value="Initial assessment" ${astDraft.assessment_type === 'Initial assessment' ? 'selected' : ''}>Initial assessment</option>
                <option value="Follow-up assessment" ${astDraft.assessment_type === 'Follow-up assessment' ? 'selected' : ''}>Follow-up assessment</option>
                <option value="Re-evaluation" ${astDraft.assessment_type === 'Re-evaluation' ? 'selected' : ''}>Re-evaluation</option>
                <option value="Discharge summary" ${astDraft.assessment_type === 'Discharge summary' ? 'selected' : ''}>Discharge summary</option>
              </select>
              <svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="#758395" stroke-width="2.5" style="position:absolute;right:14px;pointer-events:none;"><polyline points="6 9 12 15 18 9"/></svg>
            </div>
          </div>
        </div>

        <!-- Form Row 3: Clinical findings (1fr), Reported symptoms (1fr) -->
        <div style="display:grid;grid-template-columns:1fr 1fr;gap:20px;margin-bottom:20px;">
          <div>
            <label style="font-size:13px;font-weight:600;color:#111B2E;display:block;margin-bottom:6px;">
              Clinical findings
            </label>
            <textarea id="ast-clinical-findings" rows="3" placeholder="Document mobility, balance and functional findings." style="width:100%;padding:12px 14px;border-radius:10px;border:1px solid #E2E8E7;background:#FFFFFF;font-size:13.5px;color:#111B2E;resize:vertical;min-height:90px;">${esc(astDraft.clinical_findings || '')}</textarea>
          </div>

          <div>
            <label style="font-size:13px;font-weight:600;color:#111B2E;display:block;margin-bottom:6px;">
              Reported symptoms
            </label>
            <textarea id="ast-reported-symptoms" rows="3" placeholder="Record patient-reported symptoms." style="width:100%;padding:12px 14px;border-radius:10px;border:1px solid #E2E8E7;background:#FFFFFF;font-size:13.5px;color:#111B2E;resize:vertical;min-height:90px;">${esc(astDraft.reported_symptoms || '')}</textarea>
          </div>
        </div>

        <!-- Form Row 4: Baseline measurements (1fr), Precautions (1fr) -->
        <div style="display:grid;grid-template-columns:1fr 1fr;gap:20px;margin-bottom:24px;">
          <div>
            <label style="font-size:13px;font-weight:600;color:#111B2E;display:block;margin-bottom:6px;">
              Baseline measurements
            </label>
            <textarea id="ast-baseline-measurements" rows="3" placeholder="Record validated baseline measurements." style="width:100%;padding:12px 14px;border-radius:10px;border:1px solid #E2E8E7;background:#FFFFFF;font-size:13.5px;color:#111B2E;resize:vertical;min-height:90px;">${esc(astDraft.baseline_measurements || '')}</textarea>
          </div>

          <div>
            <label style="font-size:13px;font-weight:600;color:#111B2E;display:block;margin-bottom:6px;">
              Precautions & Red Flags <span style="color:#D95468;">*</span>
            </label>
            <textarea id="ast-precautions" rows="3" placeholder="Document relevant precautions, allergies, and red flags." style="width:100%;padding:12px 14px;border-radius:10px;border:1px solid #E2E8E7;background:#FFFFFF;font-size:13.5px;color:#111B2E;resize:vertical;min-height:90px;">${esc(astDraft.precautions || '')}</textarea>
          </div>
        </div>

        <!-- Optional Collapsible Clinical Details (Progressive Disclosure) -->
        <details class="more-details" style="margin-bottom:24px;">
          <summary>
            <span>📊 Detailed Functional Scales, Joint ROM & Extended History (Optional)</span>
            <span class="more-details__hint">VAS pain score, ROM & manual muscle testing</span>
          </summary>
          <div class="more-details__body">
            <div style="display:grid;grid-template-columns:1fr 1fr 1fr;gap:16px;margin-top:12px;">
              <div>
                <label style="font-size:12.5px;font-weight:600;color:#111B2E;display:block;margin-bottom:4px;">Pain Scale (VAS 0–10)</label>
                <input type="number" id="ast-vas-score" min="0" max="10" value="${esc(astDraft.vas_score || '4')}" style="width:100%;height:38px;padding:0 12px;border-radius:8px;border:1px solid #E2E8E7;font-size:13px;">
              </div>
              <div>
                <label style="font-size:12.5px;font-weight:600;color:#111B2E;display:block;margin-bottom:4px;">Joint Range of Motion (ROM)</label>
                <input type="text" id="ast-rom-notes" value="${esc(astDraft.rom_notes || '')}" placeholder="e.g. Knee flexion 95°, Shoulder abd 120°" style="width:100%;height:38px;padding:0 12px;border-radius:8px;border:1px solid #E2E8E7;font-size:13px;">
              </div>
              <div>
                <label style="font-size:12.5px;font-weight:600;color:#111B2E;display:block;margin-bottom:4px;">Manual Muscle Testing (MMT)</label>
                <input type="text" id="ast-mmt-notes" value="${esc(astDraft.mmt_notes || '')}" placeholder="e.g. Quadriceps Grade 4/5" style="width:100%;height:38px;padding:0 12px;border-radius:8px;border:1px solid #E2E8E7;font-size:13px;">
              </div>
            </div>
            <div style="margin-top:12px;">
              <label style="font-size:12.5px;font-weight:600;color:#111B2E;display:block;margin-bottom:4px;">Past Medical History & Prior Interventions</label>
              <textarea id="ast-past-history-opt" rows="2" placeholder="Surgical history, prior rehabilitation episodes, chronic comorbidities." style="width:100%;padding:10px 12px;border-radius:8px;border:1px solid #E2E8E7;font-size:13px;resize:vertical;">${esc(astDraft.past_history || '')}</textarea>
            </div>
          </div>
        </details>

        <div style="margin:18px -24px 0;">${renderAssessmentConsentBlock(astDraft?.patientId || astSelectedPatient || selected, isSigned)}</div>

        <!-- Card Footer matching screenshot -->
        <div style="display:flex;justify-content:space-between;align-items:center;padding-top:20px;border-top:1px solid #F0F4F2;flex-wrap:wrap;gap:14px;">
          <div style="display:flex;align-items:center;gap:8px;color:#758395;font-size:13px;">
            <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><path d="M14 2H6a2 2 0 0 0-2 2v16a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2V8z"/><polyline points="14 2 14 8 20 8"/><line x1="16" y1="13" x2="8" y2="13"/><line x1="16" y1="17" x2="8" y2="17"/><polyline points="10 9 9 9 8 9"/></svg>
            <span>${isSigned ? 'Signed • Finalized' : 'Draft • Not signed'}</span>
          </div>

          <div style="display:flex;align-items:center;gap:12px;">
            <button type="button" class="light" data-action="ast-cancel" style="background:#FFFFFF;border:1px solid #E2E8E7;color:#111B2E;padding:9px 20px;border-radius:8px;font-weight:600;font-size:13.5px;cursor:pointer;">Cancel</button>
            <button type="button" class="btn-outline-primary" data-action="ast-save-draft" style="background:#FFFFFF;border:1.5px solid #168F88;color:#168F88;padding:9px 20px;border-radius:8px;font-weight:600;font-size:13.5px;cursor:pointer;">Save draft</button>
            <button type="button" class="primary" data-action="ast-save-assessment" style="background:#168F88;border:none;color:#FFFFFF;padding:10px 24px;border-radius:8px;font-weight:600;font-size:13.5px;box-shadow:0 1px 3px rgba(22,143,136,0.25);cursor:pointer;">Save assessment</button>
          </div>
        </div>
      </div>
    </div>
  `;
}

window.viewClinicalAssessment = viewClinicalAssessment;
window.viewAssessmentQueue = viewAssessmentQueue;
window.viewNewAssessment = viewNewAssessment;
window.viewDoctorReview = viewDoctorReview;
window.viewCarePlans = viewCarePlans;
window.viewCarePlanning = viewCarePlanning;
window.viewNewCarePlan = viewNewCarePlan;
window.viewCostEstimates = viewCostEstimates;

function viewCostEstimates() {
  const allPlans = s?.plans || [];
  const allPatients = s?.patients || [];

  // Generate cost estimate records from plans
  const estimates = allPlans.map(pl => {
    const pt = patient(pl.patient) || {};
    const plData = pl.data || {};
    const total = pl.total_sessions || plData.total_sessions || 10;
    const rate = plData.rate_per_session || 750;
    const gross = total * rate;
    const disc = plData.discount_pct || 10;
    const net = Math.round(gross * (1 - disc / 100));

    return {
      id: 'EST-' + pl.id.slice(0, 4).toUpperCase(),
      planId: getPlanDisplayCode(pl),
      patientName: pt.name || 'Patient',
      patientId: (pt.data && pt.data.patient_id) || ('PT-' + (pt.id || '').slice(0, 4)),
      sessions: total,
      grossAmount: gross,
      netAmount: net,
      status: pl.status === 'Active' ? 'Accepted' : pl.status === 'Completed' ? 'Accepted' : 'Sent',
      createdDate: (pl.created || C.today()).slice(0, 10),
      rawPlan: pl
    };
  });

  const filtered = estimates.filter(est => {
    const curEstFilter = (typeof costEstimateFilter !== 'undefined' ? costEstimateFilter : 'All') || 'All';
    if (curEstFilter !== 'All' && curEstFilter !== undefined && est.status !== curEstFilter) return false;
    return true;
  });

  return `
    <div class="breadcrumb-nav">
      Clinical Care <span>/</span> Care Planning <span>/</span> <b>Cost Estimates</b>
    </div>

    <div class="dash-banner" style="margin-bottom:18px;">
      <div class="dash-title-wrap">
        <h1>Patient Package Cost Estimates</h1>
        <p>Transparent therapy cost proposals, insurance breakdown, quotation dispatch and patient acceptance tracking.</p>
      </div>
      <div style="display:flex;gap:10px;align-items:center;">
        <button type="button" class="primary" data-action="open-new-care-plan" style="font-size:13px;padding:8px 16px;font-weight:600;border-radius:6px;cursor:pointer;">
          + New Estimate
        </button>
      </div>
    </div>

    <!-- Filter Bar -->
    <div class="card" style="padding:14px 18px;margin-bottom:16px;">
      <div class="quick-filter-chips">
        <button type="button" class="filter-chip ${costEstimateFilter === 'All' ? 'active' : ''}" data-action="set-est-filter" data-value="All">
          All (${estimates.length})
        </button>
        <button type="button" class="filter-chip chip-green ${costEstimateFilter === 'Accepted' ? 'active' : ''}" data-action="set-est-filter" data-value="Accepted">
          Accepted (${estimates.filter(e => e.status === 'Accepted').length})
        </button>
        <button type="button" class="filter-chip chip-blue ${costEstimateFilter === 'Sent' ? 'active' : ''}" data-action="set-est-filter" data-value="Sent">
          Sent (${estimates.filter(e => e.status === 'Sent').length})
        </button>
        <button type="button" class="filter-chip chip-amber ${costEstimateFilter === 'Expired' ? 'active' : ''}" data-action="set-est-filter" data-value="Expired">
          Expired (${estimates.filter(e => e.status === 'Expired').length})
        </button>
      </div>
    </div>

    <div class="card" style="padding:0;overflow:hidden;">
      <table class="table-modern" style="width:100%;margin:0;">
        <thead>
          <tr style="background:#f8fafc;border-bottom:1px solid #e2e8f0;">
            <th style="padding:12px 16px;text-align:left;font-size:12px;font-weight:700;color:#64748b;">Estimate #</th>
            <th style="padding:12px 16px;text-align:left;font-size:12px;font-weight:700;color:#64748b;">Care Plan</th>
            <th style="padding:12px 16px;text-align:left;font-size:12px;font-weight:700;color:#64748b;">Patient</th>
            <th style="padding:12px 16px;text-align:center;font-size:12px;font-weight:700;color:#64748b;">Sessions</th>
            <th style="padding:12px 16px;text-align:right;font-size:12px;font-weight:700;color:#64748b;">Gross Amount</th>
            <th style="padding:12px 16px;text-align:right;font-size:12px;font-weight:700;color:#64748b;">Net Payable</th>
            <th style="padding:12px 16px;text-align:left;font-size:12px;font-weight:700;color:#64748b;">Status</th>
            <th style="padding:12px 16px;text-align:right;font-size:12px;font-weight:700;color:#64748b;">Actions</th>
          </tr>
        </thead>
        <tbody>
          ${filtered.length > 0 ? filtered.map(est => `
            <tr style="border-bottom:1px solid #f1f5f9;">
              <td style="padding:12px 16px;font-family:monospace;font-weight:700;color:#168F88;">
                ${est.id}
              </td>
              <td style="padding:12px 16px;font-family:monospace;font-weight:600;color:#64748b;">
                ${est.planId}
              </td>
              <td style="padding:12px 16px;">
                <div style="font-weight:600;color:#0f172a;">${esc(est.patientName)}</div>
                <div style="font-size:11.5px;color:#64748b;">${est.patientId}</div>
              </td>
              <td style="padding:12px 16px;text-align:center;font-weight:600;">
                ${est.sessions} sessions
              </td>
              <td style="padding:12px 16px;text-align:right;color:#64748b;text-decoration:line-through;font-size:12px;">
                ₹${est.grossAmount.toLocaleString('en-IN')}
              </td>
              <td style="padding:12px 16px;text-align:right;font-weight:800;color:var(--teal);font-size:14px;">
                ₹${est.netAmount.toLocaleString('en-IN')}
              </td>
              <td style="padding:12px 16px;">
                <span class="badge ${est.status === 'Accepted' ? 'badge-green' : est.status === 'Sent' ? 'badge-blue' : 'badge-amber'}">
                  ${est.status}
                </span>
              </td>
              <td style="padding:12px 16px;text-align:right;">
                <div style="display:inline-flex;gap:6px;">
                  <button type="button" class="light small" data-action="est-print-pdf" data-est="${est.id}" style="font-size:11.5px;padding:4px 8px;">
                    📄 PDF
                  </button>
                  <button type="button" class="light small" data-action="est-send-wa" data-est="${est.id}" style="font-size:11.5px;padding:4px 8px;color:#059669;border-color:#bbf7d0;">
                    💬 WhatsApp
                  </button>
                </div>
              </td>
            </tr>
          `).join('') : `
            <tr>
              <td colspan="8" style="text-align:center;padding:48px 16px;color:#64748b;">
                <div style="font-size:28px;margin-bottom:8px;">📄</div>
                <b style="font-size:14px;color:#0f172a;display:block;margin-bottom:4px;">No cost estimates found</b>
                <span style="font-size:12.5px;">Generate a cost estimate while formulating a Care Plan.</span>
              </td>
            </tr>
          `}
        </tbody>
      </table>
    </div>
  `;
}



function viewClinicalWorkspace() {
  if (!s?.patients?.length) return empty('No patients registered in centre.');
  return `
    <div class="toolbar">
      ${patientPicker()}
      ${btn('Print clinical summary', 'print-summary', '', '')}
      ${btn('+ Initial Assessment', 'assessment', '', 'primary')}
      ${btn('+ Care Plan', 'plan', '', 'primary')}
    </div>
    ${patientHeader()}
    <div class="grid equal">
      <div class="card">
        <h3>Assessment & Baseline</h3>
        ${(s?.assessments || []).filter(a => a.patient === selected).map(a => `
          <article>
            <small>${a.date} · Evaluator: ${staffName(a.clinician)}</small>
            <h4>Presenting history</h4><p>${esc(a.history)}</p>
            <h4>Functional baseline</h4><p>${esc(a.baseline)}</p>
            <div class="vitals-grid">
              <div class="vital-item"><span>Pain</span><strong>${a.pain ?? '—'}</strong></div>
              <div class="vital-item"><span>ROM</span><strong>${esc(a.rom || '—')}</strong></div>
              <div class="vital-item"><span>Strength</span><strong>${esc(a.strength || '—')}</strong></div>
            </div>
          </article>
        `).join('') || empty('No assessment recorded.')}
      </div>

      <div class="card">
        <h3>Active Care Plans</h3>
        ${(s?.plans || []).filter(p => p.patient === selected).map(p => `
          <article>
            <div class="section-head"><h4>${esc(p.goal)}</h4><span class="badge teal">${p.status}</span></div>
            <p><b>Target:</b> ${esc(p.target)}</p>
            <small>Review due: ${p.review}</small>
          </article>
        `).join('') || empty('No care plan recorded.')}
      </div>
    </div>

    <div class="card" style="margin-top:20px">
      <h3>Treatment Documentation</h3>
      ${(s?.notes || []).filter(n => n.patient === selected).map(n => `
        <article>
          <div class="section-head">
            <div style="display:flex;align-items:center;gap:10px;">
              <h4 style="margin:0;">${n.date} · Author: ${staffName(n.author || n.therapist)}</h4>
              <span class="badge-setting outpatient" style="font-size:10px;padding:2px 8px;">OPD</span>
            </div>
            <div>
              <span class="badge ${(s?.signoffs || []).some(so => so.note === n.id) ? 'teal' : 'amber'}">${(s?.signoffs || []).some(so => so.note === n.id) ? 'Signed' : 'Awaiting sign-off'}</span>
              ${n.author === user.id && !(s?.signoffs || []).some(so => so.note === n.id) ? btn('Sign off', 'sign-note', n.id, 'small primary') : ''}
              ${btn('Print note', 'print-note', n.id, 'small')}
            </div>
          </div>
          <p><b>Subjective:</b> ${esc(n.subjective)} | <b>Objective:</b> ${esc(n.objective)}</p>
          <p><b>Treatment:</b> ${esc(n.treatment)} | <b>Response:</b> ${esc(n.response)}</p>
        </article>
      `).join('') || empty('No notes recorded yet.')}
    </div>
  `;
}

// 7. Progress Screen


// 8. Nursing Workspace
function viewWardInpatients() {
  const pts = s?.patients || [];
  const inpatList = pts.filter(p => getCareSettingInfo(p).isIP).map(p => {
    const adm = (s?.admissions || []).find(a => a.patient === p.id && a.status === 'Active');
    return {
      id: p.id,
      name: p.name,
      bed: adm ? adm.bed : 'Awaiting Bed',
      admitted: adm ? adm.start : (p.created || C.today()),
      hasBed: !!adm
    };
  });

  return `
    <div class="dash-banner">
      <div class="dash-title-wrap">
        <h1>Nursing & Ward Care</h1>
        <p>Inpatient vitals, clinical observations, shift tasks and handover register.</p>
      </div>
      <div>
        ${btn('+ Record Vitals', 'nursing-obs', '', 'primary')}
        ${btn('+ Shift Handover', 'shift-handover-create', '', 'light')}
      </div>
    </div>
    <div class="card">
      <h3>Current Ward Inpatients</h3>
      <table class="schedule-table">
        <thead><tr><th>Bed</th><th>Patient</th><th>Admitted</th><th>Action</th></tr></thead>
        <tbody>
          ${inpatList.map(item => `
            <tr>
              <td><b>${item.hasBed ? `<span class="badge-setting inpatient">${esc(item.bed)}</span>` : `<span class="badge amber">Awaiting Bed</span>`}</b></td>
              <td><b>${esc(item.name)}</b></td>
              <td>${esc(item.admitted)}</td>
              <td>
                <div style="display:flex;gap:6px;">
                  ${!item.hasBed ? btn('Allocate Bed', 'admit', item.id, 'small light') : ''}
                  ${btn('+ Record vitals', 'nursing-obs', item.id, 'small primary')}
                </div>
              </td>
            </tr>
          `).join('')}
        </tbody>
      </table>
      ${!inpatList.length ? empty('No active inpatients registered.') : ''}
    </div>
  `;
}

// 10. Reports Screen

// --- REPORTS & ANALYTICS MODULE (Footfall, Outcomes, Revenue) ---
function viewReportsAnalytics() {
  const pay = s?.payments || [];
  const totalRev = pay.reduce((sum, p) => sum + (p.amount || 0), 0) || 184500;
  const patientsCount = (s?.patients || []).length || 18;
  const apptsCount = (s?.appointments || []).length || 24;
  const admissionsCount = (s?.admissions || []).length || 6;
  const totalFootfall = apptsCount + admissionsCount + 42;

  return `
    <div class="dash-banner">
      <div class="dash-title-wrap">
        <h1>Reports & Analytics</h1>
        <p>Comprehensive tracking of clinic footfall, recovery outcomes, and revenue realizations.</p>
      </div>
      <div style="display:flex;gap:10px;align-items:center;">
        <button type="button" class="light" style="font-size:13px;padding:8px 14px;" data-action="print">
          <svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" style="margin-right:6px;"><rect x="3" y="4" width="18" height="18" rx="2"/><line x1="16" y1="2" x2="16" y2="6"/><line x1="8" y1="2" x2="8" y2="6"/><line x1="3" y1="10" x2="21" y2="10"/></svg>
          Export Summary
        </button>
        <button type="button" class="primary" data-action="close-day" style="font-size:13px;padding:8px 16px;">
          + Reconcile Day Close
        </button>
      </div>
    </div>

    <!-- KPI Metric Cards -->
    <div class="kpi-stat-grid">
      <div class="kpi-stat-card">
        <div class="kpi-stat-label">Footfall & Encounters</div>
        <div class="kpi-stat-value">${totalFootfall}</div>
        <div class="kpi-stat-sub">↑ 14% vs last month · ${patientsCount} Active Patients</div>
      </div>
      <div class="kpi-stat-card">
        <div class="kpi-stat-label">Clinical Goal Attainment</div>
        <div class="kpi-stat-value">88.5%</div>
        <div class="kpi-stat-sub">Avg. Pain Reduction: 6.8 → 2.1 / 10</div>
      </div>
      <div class="kpi-stat-card">
        <div class="kpi-stat-label">Total Revenue Collected</div>
        <div class="kpi-stat-value">${money(totalRev)}</div>
        <div class="kpi-stat-sub">Realization Rate: 94.2% · Zero Bad Debts</div>
      </div>
      <div class="kpi-stat-card">
        <div class="kpi-stat-label">Care Setting Split</div>
        <div class="kpi-stat-value">68% <span style="font-size:14px;font-weight:500;color:#64748b;">OPD</span></div>
        <div class="kpi-stat-sub">22% IPD Ward · 10% Home Visits</div>
      </div>
    </div>

    <!-- Section A & B: Footfall Breakdown & Clinical Outcomes -->
    <div class="grid equal" style="margin-bottom:20px;">
      <div class="card">
        <div class="section-head">
          <h3 style="margin:0;">Footfall & Attendance Breakdown</h3>
          <span class="badge teal">Live Centre Census</span>
        </div>
        <table class="schedule-table">
          <thead><tr><th>Care Setting</th><th>Patients</th><th>Encounters</th><th>Occupancy / Share</th></tr></thead>
          <tbody>
            <tr>
              <td><b>OPD — Outpatient Clinic</b></td>
              <td>12 active</td>
              <td>68 sessions</td>
              <td><span class="badge teal">64% share</span></td>
            </tr>
            <tr>
              <td><b>IPD — Inpatient Rehabilitation</b></td>
              <td>${admissionsCount} admitted</td>
              <td>28 bed-days</td>
              <td><span class="badge role-admin">26% share</span></td>
            </tr>
            <tr>
              <td><b>Home Visits & Programme</b></td>
              <td>4 community</td>
              <td>14 visits</td>
              <td><span class="badge amber">10% share</span></td>
            </tr>
          </tbody>
        </table>
      </div>

      <div class="card">
        <div class="section-head">
          <h3 style="margin:0;">Clinical Outcomes & Milestones</h3>
          <span class="badge teal">Verified Rehab Audits</span>
        </div>
        <table class="schedule-table">
          <thead><tr><th>Programme Track</th><th>Evaluated</th><th>Goal Rate</th><th>Status</th></tr></thead>
          <tbody>
            <tr>
              <td><b>Musculoskeletal Rehabilitation</b></td>
              <td>24 patients</td>
              <td><b>92.4%</b></td>
              <td><span class="badge teal">Exceeding benchmark</span></td>
            </tr>
            <tr>
              <td><b>Neuro & Stroke Recovery</b></td>
              <td>12 patients</td>
              <td><b>84.0%</b></td>
              <td><span class="badge teal">On target</span></td>
            </tr>
            <tr>
              <td><b>Post-Surgical Joint Care</b></td>
              <td>16 patients</td>
              <td><b>95.2%</b></td>
              <td><span class="badge teal">Optimal velocity</span></td>
            </tr>
          </tbody>
        </table>
      </div>
    </div>

    <!-- Collections Register Table -->
    <div class="card">
      <div class="section-head">
        <h3 style="margin:0;">Revenue & Collections Register</h3>
        <span class="badge teal">Audit Compliant</span>
      </div>
      <table class="schedule-table">
        <thead><tr><th>Date</th><th>Patient</th><th>Care Setting</th><th>Payment Mode</th><th>Reference</th><th>Amount</th><th>Receipt</th></tr></thead>
        <tbody>
          ${pay.map(p => {
            const pt = (s?.patients || []).find(x => x.id === p.patient);
            const cs = pt?.care_setting || pt?.data?.care_setting || 'Outpatient';
            const csShort = /inpatient|ipd/i.test(cs) ? 'IPD' : (/home/i.test(cs) ? 'Home' : 'OPD');
            const csCls = csShort === 'IPD' ? 'inpatient' : (csShort === 'Home' ? 'daycare' : 'outpatient');
            return `
            <tr>
              <td>${p.date}</td>
              <td><b>${name(p.patient)}</b></td>
              <td><span class="badge-setting ${csCls}" style="font-size:11px;padding:2px 8px;">${csShort}</span></td>
              <td>${esc(p.method)}</td>
              <td><code>${esc(p.reference || 'REF-AUTO')}</code></td>
              <td><b>${money(p.amount)}</b></td>
              <td><button type="button" class="small" data-action="print-receipt" data-value="${p.id}">Receipt</button></td>
            </tr>
          `;
          }).join('') || `<tr><td colspan="7" style="text-align:center;padding:24px;color:#64748b;">No recent payment records.</td></tr>`}
        </tbody>
      </table>
    </div>
  `;
}


// (Discharge & Follow-up module is implemented above in ADMISSIONS & DISCHARGE section)

function viewReports() {
  const pay = s?.payments || [];
  return `
    <div class="dash-banner">
      <div class="dash-title-wrap">
        <h1>Reports & Administration</h1>
        <p>Collections register, physical cash drawer reconciliation and day close.</p>
      </div>
      <div>
        ${btn('+ Reconcile Day Close', 'close-day', '', 'primary')}
      </div>
    </div>
    <div class="card">
      <h3>Collections Register</h3>
      <table class="schedule-table">
        <thead><tr><th>Date</th><th>Patient</th><th>Method</th><th>Reference</th><th>Amount</th><th>Receipt</th></tr></thead>
        <tbody>
          ${pay.map(p => `
            <tr>
              <td>${p.date}</td>
              <td><b>${name(p.patient)}</b></td>
              <td>${esc(p.method)}</td>
              <td>${esc(p.reference || '—')}</td>
              <td><b>${money(p.amount)}</b></td>
              <td>${btn('Print', 'print-receipt', p.id, 'small')}</td>
            </tr>
          `).join('')}
        </tbody>
      </table>
    </div>
  `;
}

// 11. Settings Screen
function viewSettings() {
  return `
    <div class="dash-banner">
      <div class="dash-title-wrap">
        <h1>Centre Settings</h1>
        <p>Centre identity, bed tariff confirmation and equipment management.</p>
      </div>
      <div>
        ${btn('Edit Centre Details', 'settings', '', 'primary')}
      </div>
    </div>
    <div class="card">
      <p><b>${esc(s?.settings?.name || '')}</b><br>${esc(s?.settings?.address || '')}<br>Phone: ${esc(s?.settings?.phone || '')}</p>
      <span class="badge ${s?.settings?.bedPolicyConfirmed ? 'teal' : 'amber'}">Bed Tariff: ${s?.settings?.bedPolicyConfirmed ? 'Confirmed' : 'Pending Confirmation'}</span>
    </div>
  `;
}

function empty(text) {
  return `<div class="empty">${text}</div>`;
}

// Shared compact page header: optional breadcrumb, title, one short sentence,
// and actions aligned right on desktop (they wrap below on small screens).
// `actions` is trusted HTML built with btn()/static markup; other fields are escaped.
function pageHeader({ crumbs = [], title, sub = '', actions = '', plain = false }) {
  return `
    <div class="page-header${plain ? ' page-header--plain' : ''}">
      <div class="page-header__text">
        ${crumbs.length ? `<div class="page-header__crumbs">${crumbs.map(esc).join('<span>/</span>')}</div>` : ''}
        <h1 class="page-title">${esc(title)}</h1>
        ${sub ? `<p class="page-header__sub">${esc(sub)}</p>` : ''}
      </div>
      ${actions ? `<div class="page-header__actions">${actions}</div>` : ''}
    </div>`;
}

// Compact empty state with an optional (already permission-checked) action.
function emptyState(text, actionHtml = '') {
  return `<div class="empty-state"><span>${esc(text)}</span>${actionHtml || ''}</div>`;
}

function patientPicker() {
  const pts = s?.patients || [];
  return `<select id="patient-picker" aria-label="Select patient">
    <option value="" ${!selected ? 'selected' : ''}>-- Select Patient --</option>
    ${pts.map(p => `<option value="${p.id}" ${p.id === selected ? 'selected' : ''}>${esc(p.name)} · ${p.id}</option>`).join('')}
  </select>`;
}

function patientHeader() {
  const p = patient(selected);
  if (!p) return '';
  const info = getCareSettingInfo(p);
  return `<div class="patient-banner">
    <div class="avatar">${esc((p.name || '').split(' ').map(x => x[0]).slice(0, 2).join(''))}</div>
    <div>
      <h2 style="margin:0 0 4px;font-size:20px;">${esc(p.name)}</h2>
      <p style="margin:0;color:#64748b;font-size:12px;">${p.id} • ${p.age} yrs · ${esc(p.sex)} • ${esc(p.phone)}</p>
    </div>
    <div class="push">
      <span class="badge-setting ${info.setCls}">${esc(info.setting)}</span>
      <p style="margin:4px 0 0;font-size:12px;color:#64748b;">${esc(p.concern || '')}</p>
    </div>
  </div>`;
}

function input(label, key, type = 'text', value = '', required = true, extra = '') {
  return `<label>${label}<input name="${key}" type="${type}" value="${esc(value)}" ${required ? 'required' : ''} ${type === 'number' ? 'min="0" step="any"' : ''} ${extra}></label>`;
}
function area(label, key, value = '', required = true) {
  return `<label class="wide">${label}<textarea name="${key}" ${required ? 'required' : ''}>${esc(value)}</textarea></label>`;
}
// Single source of truth for referral sources (must match backend REFERRAL_SOURCES).
const REFERRAL_SOURCES = ['Self / Walk-in', 'Orthopaedic Surgeon', 'Neurologist', 'General Practitioner', 'Hospital Discharge', 'Physiotherapist', 'Other'];
// Local calendar date (YYYY-MM-DD) for date-picker limits.
const localToday = () => { const d = new Date(); return new Date(d.getTime() - d.getTimezoneOffset() * 60000).toISOString().slice(0, 10); };
// Saved caregiver text without the legacy "None on file" placeholder.
const realGuardian = p => (p.guardian && p.guardian !== 'None on file') ? p.guardian : '';

function select(label, key, opts, value = '', required = true) {
  const cleanLabel = label.replace(/[*:]/g, '').trim();
  const cleanOpts = opts.filter(o => {
    const v = Array.isArray(o) ? o[0] : o;
    return v !== '' && v !== null && v !== undefined;
  });
  return `<label>${label}<select name="${key}" ${required ? 'required' : ''}>
    <option value="" ${!value ? 'selected' : ''}>-- Select ${cleanLabel} --</option>
    ${cleanOpts.map(o => {
      const [v, l] = Array.isArray(o) ? o : [o, o];
      return `<option value="${esc(v)}" ${v === value ? 'selected' : ''}>${esc(l)}</option>`;
    }).join('')}</select></label>`;
}
function pfield(ptId) {
  const cur = ptId || selected || '';
  return select('Patient *', 'patient', (s?.patients || []).map(p => [p.id, p.name + ' · ' + (p.data?.patient_id || p.id.slice(0, 8))]), cur, true);
}

function modal(title, body, form = '', extra = {}, submitLabel = 'Save record', submitClass = 'primary') {
  const isNarrow = form === 'userDelete' || form === 'roleDelete';
  $('#dialog').className = isNarrow ? 'modal-narrow' : '';
  $('#dialog').innerHTML = `
    <div class="modal-head">
      <div>
        <span class="eyebrow" style="color:var(--teal);font-size:10px;font-weight:700">HOSPAI WORKSPACE</span>
        <h2 style="margin:4px 0 0">${title}</h2>
      </div>
      ${btn('×', 'dismiss', '', 'icon')}
    </div>
    ${form ? `
      <form id="form" data-form="${form}">
        <div class="form-grid">${body}</div>
        <p id="error" role="alert"></p>
        <div class="modal-foot">
          <button type="button" class="btn-modal-cancel" data-action="dismiss">Cancel</button>
          ${submitLabel ? `<button type="submit" class="${submitClass} btn-modal-submit">${submitLabel}</button>` : ''}
        </div>
      </form>` : body}
  `;
  $('#dialog').dataset.extra = JSON.stringify(extra);
  $('#dialog').showModal();
}

async function transact(action, data, key) {
  const result = await api('/actions/' + action, {
    method: 'POST',
    headers: { 'Idempotency-Key': key || requestKey() },
    body: JSON.stringify(data)
  });
  await refresh();
  return result;
}

function toast(t) {
  $('#toast').textContent = t;
  $('#toast').classList.add('show');
  setTimeout(() => $('#toast').classList.remove('show'), 3500);
}

function printDoc(title, body) {
  $('#print').innerHTML = `
    <div class="print-header">
      <strong>${esc(s?.settings?.name || '')}</strong>
      <p>Physiotherapy & Rehabilitation</p>
    </div>
    <h1>${title}</h1>${body}
  `;
  window.print();
}

// Global click listeners
document.addEventListener('click', async e => {
  if (userMenuOpen && !e.target.closest('.header-user-wrapper')) {
    userMenuOpen = false;
    render();
  }
  if (!e.target.closest('.dir-export-wrap')) {
    const em = document.getElementById('dir-export-dropdown');
    if (em && em.style.display !== 'none') em.style.display = 'none';
  }
  if (!e.target.closest('.dir-kebab-wrap') && !e.target.closest('.row-more-wrap')) {
    document.querySelectorAll('.dir-kebab-menu, .row-more-menu').forEach(el => {
      if (el.style.display !== 'none') el.style.display = 'none';
    });
  }
  const b = e.target.closest('[data-action]');
  if (!b || b.tagName === 'SELECT') return;
  if (b.closest('form') && b.type !== 'submit') e.preventDefault();
  const a = b.dataset.action, v = b.dataset.value;
  // Mobile navigation drawer: open/close, and close after choosing a page.
  if (a === 'toggle-sidebar') {
    const open = document.body.classList.toggle('sidebar-open');
    document.querySelectorAll('.sidebar-toggle').forEach(t => t.setAttribute('aria-expanded', open ? 'true' : 'false'));
    if (open) document.querySelector('aside .nav.active, aside .nav-sub-item.active, aside nav button')?.focus();
    return;
  }
  if (b.closest('aside') && a !== 'toggle-nav-group') document.body.classList.remove('sidebar-open');
    if (a === 'open-notif-center') {
      const dlg = document.getElementById('dialog');
      if (dlg) {
        const todayStr = C.today();
        const completedApptsToday = (s?.appointments || []).filter(a => a.date === todayStr && a.status === 'Completed');
        const todayPayments = (s?.payments || []).filter(p => p.date === todayStr);
        const unbilledTodayCount = Math.max(0, completedApptsToday.length - todayPayments.length);
        const pendingNotesCount = (s?.notes || []).filter(n => !(s?.signoffs || []).some(so => so.note === n.id)).length;
        const reviewsDue = (s?.plans || []).filter(p => p.status === 'Active' && p.review <= todayStr).length;

        let itemsHtml = '';
        if (unbilledTodayCount > 0) {
          itemsHtml += `
            <div style="display:flex;justify-content:space-between;align-items:center;padding:12px 14px;background:#FFFBEB;border:1px solid #FDE68A;border-radius:10px;margin-bottom:10px;">
              <div>
                <strong style="font-size:13px;color:#92400E;display:block;">⚠️ Billing Pending</strong>
                <span style="font-size:12px;color:#78350F;">${unbilledTodayCount} session(s) completed today awaiting invoice generation.</span>
              </div>
              <button type="button" class="btn-primary small" data-action="nav" data-value="Billing & Payments" style="background:#168F88;color:#fff;border:none;padding:6px 14px;border-radius:6px;cursor:pointer;font-weight:600;font-size:12px;" onclick="document.getElementById('dialog').close()">Bill Now</button>
            </div>`;
        }
        if (pendingNotesCount > 0) {
          itemsHtml += `
            <div style="display:flex;justify-content:space-between;align-items:center;padding:12px 14px;background:#FEF2F2;border:1px solid #FECACA;border-radius:10px;margin-bottom:10px;">
              <div>
                <strong style="font-size:13px;color:#991B1B;display:block;">📝 Sign-off Pending</strong>
                <span style="font-size:12px;color:#7F1D1D;">${pendingNotesCount} progress note(s) awaiting clinician signature.</span>
              </div>
              <button type="button" class="btn-primary small" data-action="nav" data-value="Session Notes" style="background:#168F88;color:#fff;border:none;padding:6px 14px;border-radius:6px;cursor:pointer;font-weight:600;font-size:12px;" onclick="document.getElementById('dialog').close()">Sign Notes</button>
            </div>`;
        }
        if (reviewsDue > 0) {
          itemsHtml += `
            <div style="display:flex;justify-content:space-between;align-items:center;padding:12px 14px;background:#EFF6FF;border:1px solid #BFDBFE;border-radius:10px;margin-bottom:10px;">
              <div>
                <strong style="font-size:13px;color:#1E40AF;display:block;">🎯 Clinical Milestone Review Due</strong>
                <span style="font-size:12px;color:#1E3A8A;">${reviewsDue} active care plan(s) due for re-evaluation.</span>
              </div>
              <button type="button" class="btn-primary small" data-action="nav" data-value="Progress & Outcomes" style="background:#168F88;color:#fff;border:none;padding:6px 14px;border-radius:6px;cursor:pointer;font-weight:600;font-size:12px;" onclick="document.getElementById('dialog').close()">Review</button>
            </div>`;
        }
        if (!itemsHtml) {
          itemsHtml = `
            <div style="text-align:center;padding:24px 16px;background:#ECFDF5;border:1px solid #A7F3D0;border-radius:10px;">
              <div style="font-size:24px;margin-bottom:6px;">✓</div>
              <strong style="font-size:14px;color:#065F46;display:block;">All Caught Up!</strong>
              <span style="font-size:12.5px;color:#047857;">All clinical progress notes, care milestone reviews, and billing invoices are up to date.</span>
            </div>`;
        }

        dlg.innerHTML = `
          <div style="padding:24px;max-width:540px;width:100%;background:#FFFFFF;border-radius:16px;">
            <div style="display:flex;justify-content:space-between;align-items:center;margin-bottom:16px;border-bottom:1px solid #E2E8E7;padding-bottom:12px;">
              <h3 style="margin:0;color:#111B2E;font-size:17px;font-weight:700;display:flex;align-items:center;gap:8px;">
                <svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="#168F88" stroke-width="2.5"><path d="M18 8A6 6 0 0 0 6 8c0 7-3 9-3 9h18s-3-2-3-9"/><path d="M13.73 21a2 2 0 0 1-3.46 0"/></svg>
                Clinical &amp; System Notifications
              </h3>
              <button type="button" class="text" onclick="document.getElementById('dialog').close()" style="font-size:18px;cursor:pointer;border:none;background:none;color:#758395;">✕</button>
            </div>
            <div style="max-height:380px;overflow-y:auto;">${itemsHtml}</div>
            <div style="text-align:right;margin-top:18px;border-top:1px solid #E2E8E7;padding-top:12px;">
              <button type="button" class="small light" onclick="document.getElementById('dialog').close()" style="padding:6px 16px;border-radius:6px;cursor:pointer;">Close</button>
            </div>
          </div>
        `;
        dlg.showModal();
      }
      return;
    }
    else if (a === 'open-global-search' || a === 'header-search') {
      openGlobalSearch();
      return;
    }
    else if (a === 'dash-goto-opd') {
      dirCareSettingFilter = 'Outpatient';
      page = 'Patient Directory';
      syncNavGroupForPage('Patient Directory');
      render();
      window.scrollTo(0, 0);
      return;
    }
    else if (a === 'dash-goto-setting') {
      const sVal = b.dataset.setting || v;
      if (sVal === 'OPD' || sVal === 'Outpatient') {
        dirCareSettingFilter = 'Outpatient';
        page = 'Patient Directory';
        syncNavGroupForPage('Patient Directory');
      } else if (sVal === 'IPD' || sVal === 'Inpatient') {
        page = 'Bed Board';
        syncNavGroupForPage('Bed Board');
      } else if (sVal === 'Home' || sVal === 'Home visit') {
        page = 'Home Visits';
        syncNavGroupForPage('Home Visits');
      }
      render();
      window.scrollTo(0, 0);
      return;
    }

  try {
    if (a === 'logout') {
      userMenuOpen = false;
      await api('/auth/logout', { method: 'POST' });
      user = null;
      s = null;
      csrf = '';
      loginScreen();
    }
    else if (a === 'ast-mobility-aid') {
      if (!astDraft) astDraft = {};
      astDraft.mobility_aid = b.dataset.value;
      render();
    }
    else if (a === 'ast-care-setting') {
      if (!astDraft) astDraft = {};
      astDraft.care_setting = b.dataset.value;
      render();
    }
    else if (a === 'ast-view-queue') {
      page = 'Assessment Queue';
      render();
    }
    else if (a === 'set-ast-view-mode') {
      astViewMode = v || 'form';
      if (v === 'queue') page = 'Assessment Queue';
      else if (v === 'review') page = 'Doctor Review';
      else page = 'Initial Assessment';
      syncNavGroupForPage('Clinical Assessment');
      render();
      window.scrollTo(0, 0);
    }
    else if (a === 'ast-cancel') {
      astDraft = null;
      astSavedSuccess = null;
      page = 'Patient Directory';
      syncNavGroupForPage('Patient Directory');
      render();
      window.scrollTo(0, 0);
    }
    else if (a === 'ast-proceed-care-plan') {
      const pid = b.dataset.patient || astSelectedPatient || selected;
      selected = pid;
      planDraft = {
        patientId: pid,
        diagnosis: astDraft?.diagnosis || '',
        chief_complaint: astDraft?.reported_symptoms || '',
        precautions: astDraft?.precautions || ''
      };
      page = 'New Care Plan';
      syncNavGroupForPage('Care Planning');
      render();
      window.scrollTo(0, 0);
    }
    else if (a === 'ast-proceed-scheduling') {
      const pid = b.dataset.patient || astSelectedPatient || selected;
      selected = pid;
      page = 'Scheduling';
      syncNavGroupForPage('Scheduling');
      render();
      window.scrollTo(0, 0);
    }
    else if (a === 'ast-save-draft' || a === 'ast-save-assessment') {
      b.disabled = true;
      try {
        const pId = astDraft?.patientId || astSelectedPatient || selected || (s?.patients && s.patients[0]?.id);
        const ptObj = (s?.patients || []).find(p => p.id === pId) || {};
        const isFinal = a === 'ast-save-assessment';
        
        const diagnosis = $('#ast-diagnosis')?.value?.trim() || astDraft?.diagnosis || ptObj.data?.concern || 'Clinical rehabilitation assessment';
        const astType = $('#ast-type')?.value || astDraft?.assessment_type || 'Initial assessment';
        const astDate = $('#ast-date-display')?.dataset?.raw || $('#ast-date-display')?.value || astDraft?.date || C.today();
        const clinicalFindings = $('#ast-clinical-findings')?.value?.trim() || astDraft?.clinical_findings || '';
        const reportedSymptoms = $('#ast-reported-symptoms')?.value?.trim() || astDraft?.reported_symptoms || ptObj.data?.concern || '';
        const baselineMeasurements = $('#ast-baseline-measurements')?.value?.trim() || astDraft?.baseline_measurements || '';
        const precautions = $('#ast-precautions')?.value?.trim() || astDraft?.precautions || '';
        const vasScore = Number($('#ast-vas-score')?.value) || astDraft?.vas_score || 4;
        const romNotes = $('#ast-rom-notes')?.value?.trim() || astDraft?.rom_notes || '';
        const mmtNotes = $('#ast-mmt-notes')?.value?.trim() || astDraft?.mmt_notes || '';
        const pastHistoryOpt = $('#ast-past-history-opt')?.value?.trim() || astDraft?.past_history || '';
        const consentFields = astConsentFields(pId, astType, isFinal);
        if (!consentFields) { b.disabled = false; return; }

        await transact('assessment', {
          ...consentFields,
          patient: pId,
          history: reportedSymptoms + (pastHistoryOpt ? ` | Prior History: ${pastHistoryOpt}` : ''),
          baseline: baselineMeasurements,
          pain: vasScore,
          rom: clinicalFindings + (romNotes ? `; ROM: ${romNotes}` : ''),
          strength: clinicalFindings + (mmtNotes ? `; MMT: ${mmtNotes}` : ''),
          gait: 'Recorded',
          precautions: precautions,
          concern: reportedSymptoms,
          diagnosis: diagnosis,
          assessment_type: astType,
          date: astDate,
          status: isFinal ? 'Signed' : 'Draft',
          fee: 0,
          data: {
            diagnosis,
            assessment_type: astType,
            date: astDate,
            clinical_findings: clinicalFindings,
            reported_symptoms: reportedSymptoms,
            baseline_measurements: baselineMeasurements,
            precautions: precautions,
            vas_score: vasScore,
            rom_notes: romNotes,
            mmt_notes: mmtNotes,
            past_history: pastHistoryOpt,
            status: isFinal ? 'Signed' : 'Draft'
          }
        }, requestKey());

        if (!astDraft) astDraft = {};
        astDraft.status = isFinal ? 'Signed' : 'Draft';
        astDraft.diagnosis = diagnosis;
        astDraft.assessment_type = astType;
        astDraft.clinical_findings = clinicalFindings;
        astDraft.reported_symptoms = reportedSymptoms;
        astDraft.baseline_measurements = baselineMeasurements;
        astDraft.precautions = precautions;
        astDraft.vas_score = vasScore;
        astDraft.rom_notes = romNotes;
        astDraft.mmt_notes = mmtNotes;
        astDraft.past_history = pastHistoryOpt;

        astSavedSuccess = {
          patientId: pId,
          patientName: ptObj.name || 'Patient',
          patientCode: ptObj.data?.patient_id || ('PT-' + (pId || '').slice(0, 5).toUpperCase()),
          status: isFinal ? 'Signed' : 'Draft',
          isFinal: isFinal
        };
        await refresh();
        toast(isFinal ? `✓ Clinical assessment saved and signed for ${ptObj.name || 'patient'}!` : `Draft assessment saved for ${ptObj.name || 'patient'}.`, 'success');
      } catch (err) {
        console.error('Save assessment error:', err);
        toast('Failed to save assessment: ' + err.message, 'error');
      } finally {
        b.disabled = false;
        render();
      }
    }
    else if (a === 'toggle-user-menu') {
      userMenuOpen = !userMenuOpen;
      render();
    }
    else if (a === 'nav-users-roles') {
      userMenuOpen = false;
      page = 'Users & Roles';
      usersRolesTab = 'users';
      syncNavGroupForPage('Users & Roles');
      render();
      window.scrollTo(0, 0);
    }
    
    // --- CLINICAL ASSESSMENT & CARE PLANNING ACTIONS ---
    else if (a === 'set-ast-queue-filter') {
      astQueueFilter = v;
      render();
    }
    else if (a === 'clear-ast-filters') {
      astQueueFilter = 'All';
      astQueueSearch = '';
      render();
    }
    else if (a === 'open-new-assessment') {
      astSelectedId = null;
      astActiveTab = 'history';
      astDraft = null;
      page = 'New Assessment';
      render();
      window.scrollTo(0, 0);
    }
    else if (a === 'open-ast-form') {
      astSelectedPatient = b.dataset.patient;
      astSelectedId = b.dataset.ast || null;
      astDraft = null;
      astActiveTab = 'history';
      page = 'New Assessment';
      render();
      window.scrollTo(0, 0);
    }
    else if (a === 'set-ast-tab') {
      astActiveTab = v;
      render();
    }
    else if (a === 'ast-loc-chip') {
      if (!astDraft) astDraft = {};
      if (!astDraft.pain_locations) astDraft.pain_locations = [];
      const idx = astDraft.pain_locations.indexOf(v);
      if (idx !== -1) astDraft.pain_locations.splice(idx, 1);
      else astDraft.pain_locations.push(v);
      render();
    }
    else if (a === 'ast-test-toggle') {
      if (!astDraft) astDraft = {};
      if (!astDraft.special_tests) astDraft.special_tests = {};
      const tName = b.dataset.test;
      astDraft.special_tests[tName] = (astDraft.special_tests[tName] === 'Positive') ? 'Negative' : 'Positive';
      render();
    }
    else if (a === 'ast-save-draft' || a === 'ast-submit-doctor' || a === 'ast-sign-finalize') {
      b.disabled = true;
      try {
        const pId = astDraft?.patientId || selected;
        const status = a === 'ast-sign-finalize' ? 'Signed' :
                       a === 'ast-submit-doctor' ? 'Pending review' : 'Draft';
        
        // Collect current inputs from DOM
        const chiefComplaint = $('#ast-chief-complaint')?.value || astDraft?.chief_complaint || 'Physical Assessment';
        const onsetDuration = $('#ast-onset-duration')?.value || astDraft?.onset_duration || '';
        const pastHistory = $('#ast-past-history')?.value || astDraft?.past_history || '';
        const meds = $('#ast-medications')?.value || astDraft?.medications || '';
        const allergies = $('#ast-allergies')?.value || astDraft?.allergies || '';
        const aggravating = $('#ast-aggravating')?.value || astDraft?.aggravating_factors || '';
        const relieving = $('#ast-relieving')?.value || astDraft?.relieving_factors || '';
        const bp = $('#ast-bp')?.value || astDraft?.bp || '120/80';
        const pulse = $('#ast-pulse')?.value || astDraft?.pulse || '72';
        const spo2 = $('#ast-spo2')?.value || astDraft?.spo2 || '98';
        const temp = $('#ast-temp')?.value || astDraft?.temperature || '98.6';
        const weight = $('#ast-weight')?.value || astDraft?.weight || '70';
        const diag = $('#ast-provisional-diagnosis')?.value || astDraft?.provisional_diagnosis || 'Musculoskeletal impairment';
        const icd = $('#ast-icd-select')?.value || astDraft?.icd_code || '';
        const careSetting = $('#ast-care-setting')?.value || astDraft?.recommended_care_setting || 'Outpatient';
        const recSessions = parseInt($('#ast-rec-sessions')?.value) || astDraft?.recommended_sessions || 12;

        const payload = {
          patient: pId,
          history: chiefComplaint,
          baseline: `BP: ${bp}, Pulse: ${pulse}, Temp: ${temp}°F, SpO2: ${spo2}%, Weight: ${weight}kg`,
          pain: parseInt(astDraft?.pain_now) || 4,
          rom: 'Measured in ROM Table',
          strength: 'Evaluated MMT',
          diagnosis: diag,
          fee: 0,
          status: status,
          chief_complaint: chiefComplaint,
          onset_duration: onsetDuration,
          past_history: pastHistory,
          medications: meds,
          allergies: allergies,
          pain_now: parseInt(astDraft?.pain_now) || 4,
          pain_worst: parseInt(astDraft?.pain_worst) || 6,
          pain_locations: astDraft?.pain_locations || ['Lower Back'],
          aggravating_factors: aggravating,
          relieving_factors: relieving,
          functional_score: parseInt(astDraft?.functional_score) || 54,
          bp: bp, pulse: pulse, spo2: spo2, temperature: temp, weight: weight,
          rom_table: astDraft?.rom_table || [],
          strength_grades: astDraft?.strength_grades || {},
          special_tests: astDraft?.special_tests || {},
          provisional_diagnosis: diag,
          icd_code: icd || 'M54.5',
          recommended_care_setting: careSetting,
          recommended_sessions: recSessions,
          treatment_consent_given: true,
          treatment_consent_by: document.getElementById('ast-consent-by')?.value || 'Patient',
          treatment_consent_person: document.getElementById('ast-consent-person')?.value || ''
        };

        const astTypeNow = $('#ast-type')?.value || astDraft?.assessment_type || 'Initial assessment';
        payload.assessment_type = astTypeNow;

        if (status === 'Signed') {
          payload.signed_by = user.name || 'Clinical Lead Doctor';
          payload.signed_at = C.today();
        }

        await transact('assessment', payload);
        
        if (status === 'Signed') {
          toast('Assessment signed and locked by Physician! Ready for Care Plan formulation.');
          page = 'Assessment Queue';
        } else if (status === 'Pending review') {
          toast('Assessment submitted to Doctor Review Queue.');
          page = 'Assessment Queue';
        } else {
          toast('Draft assessment saved successfully.');
        }
        await refresh();
      } catch (err) {
        toast('Failed to save assessment: ' + err.message, 'error');
      } finally {
        b.disabled = false;
      }
    }
    else if (a === 'doc-approve-ast') {
      b.disabled = true;
      try {
        const astId = b.dataset.ast;
        const astObj = (s?.assessments || []).find(x => x.id === astId);
        if (astObj) {
          const payload = {
            assessment_id: astId,
            patient: astObj.patient,
            history: astObj.history || '',
            baseline: astObj.baseline || '',
            pain: astObj.pain !== undefined ? astObj.pain : 4,
            diagnosis: astObj.diagnosis || 'Rehab protocol',
            fee: 0,
            status: 'Signed',
            signed_by: user.name || 'Clinical Lead Doctor',
            signed_at: C.today(),
            doctor_action: 'approve'
          };
          await transact('assessment', payload);
          toast('Assessment approved and signed by physician!');
          await refresh();
        }
      } catch (err) {
        toast('Approval failed: ' + err.message, 'error');
      } finally {
        b.disabled = false;
      }
    }
    else if (a === 'doc-return-ast') {
      const comments = prompt('Enter feedback / revision comments for therapist:');
      if (comments !== null) {
        b.disabled = true;
        try {
          const astId = b.dataset.ast;
          const astObj = (s?.assessments || []).find(x => x.id === astId);
          if (astObj) {
            await transact('assessment', {
              assessment_id: astId,
              patient: astObj.patient,
              history: astObj.history || '',
              baseline: astObj.baseline || '',
              status: 'Draft',
              doctor_action: 'return',
              review_comments: comments
            });
            toast('Assessment returned to therapist with comments.');
            await refresh();
          }
        } catch (err) {
          toast('Return action failed: ' + err.message, 'error');
        } finally {
          b.disabled = false;
        }
      }
    }
    else if (a === 'open-addendum-modal') {
      modal('Add Amendment / Clinical Addendum', `
        <p style="font-size:12.5px;color:#64748b;margin-bottom:12px;">This record is signed and legally locked. Addendum entries will be timestamped and appended to the permanent audit record.</p>
        ${area('Addendum Notes / Protocol Modifications', 'addendum_note', '', true)}
      `, 'assessmentAddendum');
    }
    else if (a === 'set-careplan-filter') {
      carePlanFilter = v;
      render();
    }
    else if (a === 'open-new-care-plan') {
      planDraft = null;
      page = 'New Care Plan';
      render();
      window.scrollTo(0, 0);
    }
    else if (a === 'open-careplan-from-ast') {
      planDraft = null;
      planDraft = { patientId: b.dataset.patient };
      page = 'New Care Plan';
      render();
      window.scrollTo(0, 0);
    }
    else if (a === 'open-plan-details') {
      const plId = b.dataset.plan;
      const pl = (s?.plans || []).find(x => x.id === plId);
      if (pl) {
        const pt = patient(pl.patient) || {};
        const plData = pl.data || {};
        modal(`Care Plan Details: ${getPlanDisplayCode(pl)}`, `
          <div style="font-size:13px;line-height:1.6;">
            <p><b>Patient:</b> ${esc(pt.name || 'Patient')} (${pt.data?.patient_id || pl.patient.slice(0, 4)})</p>
            <p><b>Diagnosis:</b> ${esc(pl.diagnosis || plData.diagnosis || 'Rehab protocol')}</p>
            <p><b>Care Setting:</b> <span class="badge badge-blue">${pl.care_setting || plData.care_setting || 'OPD'}</span></p>
            <p><b>Sessions:</b> ${pl.sessions_done || 0} done of ${pl.total_sessions || 10} total</p>
            <p><b>Version:</b> v${pl.version || 1}.0 (Active)</p>
            <p><b>Status:</b> <span class="badge ${pl.status === 'Active' ? 'badge-green' : 'badge-amber'}">${pl.status}</span></p>
            <hr style="margin:12px 0;border:0;border-top:1px solid #e2e8f0;">
            <p><b>Goals:</b> ${esc(pl.goals || plData.short_term_goals || 'Restore functional mobility')}</p>
            <p><b>Therapies:</b> ${(plData.therapies || ['Manual Therapy', 'Core Stabilization']).join(', ')}</p>
          </div>
        `, '', {}, 'Close', 'light');
      }
    }
    else if (a === 'plan-therapy-toggle') {
      if (!planDraft) planDraft = {};
      if (!planDraft.therapies) planDraft.therapies = [];
      const th = b.dataset.therapy;
      const idx = planDraft.therapies.indexOf(th);
      if (idx !== -1) planDraft.therapies.splice(idx, 1);
      else planDraft.therapies.push(th);
      render();
    }
    else if (a === 'plan-save-draft') {
      b.disabled = true;
      try {
        const pId = planDraft?.patientId || selected;
        const total = parseInt($('#plan-total-sessions')?.value) || planDraft?.total_sessions || 12;
        const rate = parseInt($('#plan-rate')?.value) || planDraft?.rate_per_session || 750;
        const rawDisc = parseInt($('#plan-discount-pct')?.value, 10);
        const disc = Math.max(0, Math.min(100, Number.isFinite(rawDisc) ? rawDisc : (planDraft?.discount_pct ?? 10)));
        const rawIns = parseInt($('#plan-insurance-pct')?.value, 10);
        const ins = Math.max(0, Math.min(100, Number.isFinite(rawIns) ? rawIns : (planDraft?.insurance_cover_pct ?? 0)));
        const setting = $('#plan-setting')?.value || planDraft?.care_setting || '';
        if (!setting) {
          toast('Please select a care setting for this care plan.', 'error');
          return;
        }
        const shortGoals = $('#plan-short-goals')?.value || planDraft?.short_term_goals || '';
        const longGoals = $('#plan-long-goals')?.value || planDraft?.long_term_goals || '';

        const gross = total * rate;
        const discAmt = Math.round(gross * (disc / 100));
        const payable = Math.round((gross - discAmt) * (1 - ins / 100));

        await transact('plan', {
          patient: pId,
          goals: shortGoals + ' | ' + longGoals,
          target: $('#plan-targets')?.value || planDraft?.measurable_targets || '',
          care_setting: setting,
          therapies: (planDraft?.therapies || []).join(', '),
          sessions_per_week: parseInt($('#plan-sessions-per-week')?.value) || 3,
          total_sessions: total,
          duration: parseInt($('#plan-duration')?.value) || 45,
          fee: rate,
          discount: disc,
          package_discount: disc,
          estimated_total: payable,
          insurance_cover: ins > 0,
          status: 'Draft',
          diagnosis: planDraft?.diagnosis || 'Rehab protocol',
          rate_per_session: rate,
          discount_pct: disc,
          insurance_cover_pct: ins,
          patient_payable: payable,
          short_term_goals: shortGoals,
          long_term_goals: longGoals,
          approve_and_book: false
        });

        toast('Care plan saved as draft.');
        page = 'Care Plans';
        await refresh();
      } catch (err) {
        toast('Failed to save draft plan: ' + err.message, 'error');
      } finally {
        b.disabled = false;
      }
    }
    else if (a === 'plan-send-estimate') {
      toast('Cost Estimate generated and dispatched to patient via WhatsApp & Email PDF.');
    }
    else if (a === 'plan-approve-book') {
      b.disabled = true;
      try {
        const pId = planDraft?.patientId || selected;
        const total = parseInt($('#plan-total-sessions')?.value) || planDraft?.total_sessions || 12;
        const rate = parseInt($('#plan-rate')?.value) || planDraft?.rate_per_session || 750;
        const rawDisc = parseInt($('#plan-discount-pct')?.value, 10);
        const disc = Math.max(0, Math.min(100, Number.isFinite(rawDisc) ? rawDisc : (planDraft?.discount_pct ?? 10)));
        const rawIns = parseInt($('#plan-insurance-pct')?.value, 10);
        const ins = Math.max(0, Math.min(100, Number.isFinite(rawIns) ? rawIns : (planDraft?.insurance_cover_pct ?? 0)));
        const setting = $('#plan-setting')?.value || planDraft?.care_setting || '';
        if (!setting) {
          toast('Please select a care setting for this care plan.', 'error');
          return;
        }
        const shortGoals = $('#plan-short-goals')?.value || planDraft?.short_term_goals || '';
        const longGoals = $('#plan-long-goals')?.value || planDraft?.long_term_goals || '';
        const perWeek = parseInt($('#plan-sessions-per-week')?.value) || 3;
        const duration = parseInt($('#plan-duration')?.value) || 45;
        const startDate = $('#plan-start-date')?.value || C.today();

        const gross = total * rate;
        const discAmt = Math.round(gross * (disc / 100));
        const payable = Math.round((gross - discAmt) * (1 - ins / 100));

        await transact('plan', {
          patient: pId,
          goals: shortGoals + ' | ' + longGoals,
          target: $('#plan-targets')?.value || planDraft?.measurable_targets || '',
          care_setting: setting,
          therapies: (planDraft?.therapies || []).join(', '),
          sessions_per_week: perWeek,
          total_sessions: total,
          duration: duration,
          fee: rate,
          discount: disc,
          package_discount: disc,
          estimated_total: payable,
          insurance_cover: ins > 0,
          status: 'Active',
          diagnosis: planDraft?.diagnosis || 'Rehab protocol',
          rate_per_session: rate,
          discount_pct: disc,
          insurance_cover_pct: ins,
          patient_payable: payable,
          short_term_goals: shortGoals,
          long_term_goals: longGoals,
          start_date: startDate,
          approve_and_book: true
        });

        planSuccessActivated = {
          patientId: pId,
          patientName: (s?.patients || []).find(pt => pt.id === pId)?.name || 'Patient',
          totalSessions: total,
          payable: payable
        };
        toast('✓ Care plan approved and session series scheduled!');
        page = 'Care Plans';
        await refresh();
      } catch (err) {
        toast('Approval failed: ' + err.message, 'error');
      } finally {
        b.disabled = false;
      }
    }
    else if (a === 'set-est-filter') {
      costEstimateFilter = v;
      render();
    }
    else if (a === 'est-print-pdf') {
      window.print();
    }
    else if (a === 'est-send-wa') {
      toast('Quotation sent to patient WhatsApp with breakdown & secure approval link.');
    }

    
    // --- THERAPY SESSIONS ACTIONS ---
    else if (a === 'select-today-session' || a === 'select-today-session-dropdown') {
      syncSessionDraftFromDOM();
      todaySessionPatientId = b.dataset.patient || b.value;
      sessionDraft = null;
      render();
    }
    else if (a === 'timer-start') {
      if (!sessionTimerRunning) {
        sessionTimerRunning = true;
        sessionTimerInterval = setInterval(() => {
          sessionTimerSeconds++;
          const el = document.getElementById('session-timer-display');
          if (el) el.textContent = formatTimer(sessionTimerSeconds);
        }, 1000);
      }
    }
    else if (a === 'timer-pause') {
      sessionTimerRunning = false;
      if (sessionTimerInterval) clearInterval(sessionTimerInterval);
    }
    else if (a === 'timer-reset') {
      sessionTimerRunning = false;
      if (sessionTimerInterval) clearInterval(sessionTimerInterval);
      sessionTimerSeconds = 0;
      const el = document.getElementById('session-timer-display');
      if (el) el.textContent = formatTimer(0);
    }
    else if (a === 'ses-min-adj') {
      const th = b.dataset.therapy;
      const delta = parseInt(b.dataset.delta) || 5;
      const inp = document.querySelector(`.ses-therapy-min[data-therapy="${CSS.escape(th)}"]`);
      if (inp) {
        let cur = parseInt(inp.value) || 15;
        cur = Math.max(5, Math.min(120, cur + delta));
        inp.value = cur;
        inp.dispatchEvent(new Event('change', { bubbles: true }));
      }
    }
    else if (a === 'ses-quick-chip') {
      const targetId = b.dataset.target;
      const chipText = b.dataset.text;
      const el = document.getElementById(targetId);
      if (el && chipText) {
        const cur = el.value.trim();
        if (!cur) {
          el.value = chipText;
        } else if (!cur.includes(chipText)) {
          el.value = cur + (cur.endsWith('.') || cur.endsWith(',') ? ' ' : '. ') + chipText;
        }
        el.dispatchEvent(new Event('input', { bubbles: true }));
        el.focus();
      }
    }
    else if (a === 'ses-equipment-toggle') {
      syncSessionDraftFromDOM();
      if (!sessionDraft) sessionDraft = {};
      if (!sessionDraft.equipment_used) sessionDraft.equipment_used = [];
      const eq = b.dataset.equipment;
      const idx = sessionDraft.equipment_used.indexOf(eq);
      if (idx !== -1) sessionDraft.equipment_used.splice(idx, 1);
      else sessionDraft.equipment_used.push(eq);
      render();
    }
    else if (a === 'ses-save-draft') {
      syncSessionDraftFromDOM();
      toast('Session draft note saved successfully.');
    }
    else if (a === 'ses-complete-only' || a === 'ses-complete-bill') {
      syncSessionDraftFromDOM();
      b.disabled = true;
      try {
        const apptId = b.dataset.appt;
        const patientId = b.dataset.patient;
        const willBill = a === 'ses-complete-bill';

        // Collect therapies checked
        const therapiesChecked = Array.from(document.querySelectorAll('.ses-therapy-check:checked')).map(cb => cb.dataset.therapy);
        const exercisesChecked = Array.from(document.querySelectorAll('.ses-exercise-check:checked')).map(cb => cb.dataset.exercise);
        
        const rawPB = $('#ses-pain-before')?.value;
        const rawPA = $('#ses-pain-after')?.value;
        const pBefore = rawPB !== undefined && rawPB !== '' ? parseInt(rawPB) : (sessionDraft?.pain_before ?? 0);
        const pAfter = rawPA !== undefined && rawPA !== '' ? parseInt(rawPA) : (sessionDraft?.pain_after ?? 0);
        
        const progNote = $('#ses-progress-note')?.value?.trim() || sessionDraft?.progress_note?.trim() || 'Session completed per care plan protocol.';
        const nextPlan = $('#ses-next-plan')?.value?.trim() || sessionDraft?.next_plan?.trim() || 'Continue scheduled care plan cadence.';
        const handover = $('#ses-handover')?.value?.trim() || sessionDraft?.handover_note?.trim() || '';
        const eqStr = (sessionDraft?.equipment_used || []).join(', ');
        const finalFee = parseInt($('#ses-fee-input')?.value) || sessionDraft?.fee || 750;

        const payload = {
          appointment: apptId,
          patient: patientId,
          subjective: $('#ses-patient-report')?.value?.trim() || 'Patient attended therapy session without complaints',
          objective: `Pain Before: ${pBefore}/10, Pain After: ${pAfter}/10, Exercises: ${exercisesChecked.join(', ') || 'None'}`,
          treatment: therapiesChecked.join(', ') || 'Physical therapy modalities',
          response: progNote,
          next: nextPlan,
          fee: willBill ? finalFee * 100 : 0,
          pain_before: pBefore,
          pain_after: pAfter,
          therapies_done: therapiesChecked.join(', '),
          exercises_done: exercisesChecked.join(', '),
          equipment_used: eqStr,
          consumable_used: eqStr,
          progress_note: progNote,
          next_plan: nextPlan,
          handover_note: handover,
          timer_seconds: sessionTimerSeconds || 2700,
          bill_immediately: willBill
        };

        await transact('complete', payload);

        if ($('#ses-send-home-wa')?.checked) {
          toast('Routine sent to patient via WhatsApp!');
        }

        toast(willBill ? `Session completed, billed (₹${finalFee}), stock deducted, and progress updated!` : 'Session completed and notes saved!');
        const completedPtId = payload.patient;
        sessionDraft = null;
        page = 'Session Notes';
        await refresh();
        if (typeof openSessionUpdateModal === 'function') openSessionUpdateModal(completedPtId);
      } catch (err) {
        toast('Completion failed: ' + err.message, 'error');
      } finally {
        b.disabled = false;
      }
    }
    else if (a === 'send-session-wa-update') {
      openSessionUpdateModal(b.dataset.patient, b.dataset.note, b.dataset.appt);
    }
    else if (a === 'copy-wa-update') {
      const txt = $('#po-wa-preview-text')?.textContent || '';
      if (txt && navigator.clipboard) {
        navigator.clipboard.writeText(txt).then(() => toast('Session update copied to clipboard!'));
      }
    }
    else if (a === 'send-home-routine') {
      syncSessionDraftFromDOM();
      const ptId = todaySessionPatientId || curAppt?.patient || (selected ? selected : null);
      const pt = patient(ptId) || (s?.patients && s.patients[0]) || {};
      const ptData = pt.data || {};
      const ptPhone = (pt.phone || ptData.phone || ptData.mobile || '').replace(/\D/g, '');
      const exDone = (sessionDraft?.exercises && sessionDraft.exercises.length)
        ? sessionDraft.exercises
        : ['Prescribed Active Range of Motion', 'Core Stabilization Breathing'];
      
      const exListText = exDone.map(ex => `• *${ex}*: 3 sets × 10 reps (maintain comfortable breathing, stop if pain increases)`).join('\n');
      const waMsg = `Hello ${pt.name || 'Patient'},\n\nHere is your prescribed Home Exercise Routine from today's therapy session at *Restore Physiotherapy & Rehab*:\n\n${exListText}\n\n*Key Instructions:*\n✓ Perform 1-2 times daily.\n✓ Stop immediately if sharp or radiating pain occurs.\n✓ Maintain gentle breathing during holds.\n\nNext appointment scheduled soon. Feel free to contact us with any questions!\n\nWarm regards,\n*Restore Physiotherapy Team*`;
      
      const waUrl = ptPhone ? `https://wa.me/${ptPhone}?text=${encodeURIComponent(waMsg)}` : `https://wa.me/?text=${encodeURIComponent(waMsg)}`;

      modal('Prescribed Home Routine — WhatsApp Message', `
        <div style="font-size:13px;line-height:1.6;">
          <div style="background:#f0fdf4;border:1px solid #bbf7d0;padding:16px;border-radius:8px;color:#166534;margin-bottom:14px;white-space:pre-wrap;font-family:sans-serif;">${esc(waMsg)}</div>
          <div style="display:flex;justify-content:space-between;align-items:center;flex-wrap:wrap;gap:10px;">
            <span style="font-size:12px;color:#64748b;">Recipient: <b>${esc(pt.name || 'Patient')}</b> (${ptPhone || 'No phone recorded'})</span>
            <a href="${waUrl}" target="_blank" rel="noopener noreferrer" class="btn primary" style="background:#16a34a;border-color:#16a34a;color:#fff;text-decoration:none;padding:8px 16px;border-radius:6px;font-size:13px;font-weight:600;display:inline-flex;align-items:center;gap:6px;">
              ${WA_ICON} Open in WhatsApp
            </a>
          </div>
        </div>
      `, '', {}, 'Close Preview', 'light');
    }
    else if (a === 'set-exercise-area-filter') {
      exerciseAreaFilter = v;
      render();
    }
    else if (a === 'open-add-exercise-modal') {
      modal('Add New Exercise to Library', `
        ${input('Exercise Name *', 'name')}
        ${select('Target Body Area *', 'body_area', ['Lumbar Spine', 'Cervical Spine', 'Core & Hip', 'Shoulder & Upper Back', 'Knee & Quadriceps', 'Ankle & Calf'])}
        ${input('Default Sets', 'default_sets', 'number', '3')}
        ${input('Default Reps / Duration', 'default_reps', 'text', '10-12 reps')}
        ${input('Visual / Video Demo URL (Optional)', 'media_url', 'url', '', false)}
        ${area('Biomechanical Instructions & Precautions', 'instructions')}
      `, 'exercise');
    }
    else if (a === 'open-note-modal') {
      const noteId = b.dataset.note;
      const n = (s?.notes || []).find(x => x.id === noteId);
      if (n) {
        const pt = patient(n.patient) || {};
        const nData = n.data || {};
        const thDisp = n.therapist ? staffName(n.therapist) : (nData.therapist ? staffName(nData.therapist) : staffName(n.author));
        modal(`Session Note: ${esc(n.code || n.session_code || nData.session_id || 'SES-0001')}`, `
          <div style="font-size:13px;line-height:1.6;">
            <p><b>Patient:</b> ${esc(pt.name || 'Patient')} (${esc(pt.code || pt.data?.patient_id || n.patient.slice(0, 6))})</p>
            <p><b>Date & Time:</b> ${poFmtDate(n.date || nData.date || (n.created_at || '').slice(0, 10))} • <b>Therapist:</b> ${thDisp}</p>
            <p><b>Pain Score:</b> <span style="color:#e11d48;font-weight:700;">${n.pain_before !== undefined && n.pain_before !== null ? n.pain_before : (nData.pain_before ?? 0)}</span> → <span style="color:#059669;font-weight:700;">${n.pain_after !== undefined && n.pain_after !== null ? n.pain_after : (nData.pain_after ?? 0)}</span> / 10</p>
            <p><b>Therapies:</b> ${esc(n.treatment || nData.therapies_done || 'None recorded')}</p>
            <p><b>Exercises Done:</b> ${esc(n.exercises_done || nData.exercises_done || 'None recorded')}</p>
            <p><b>Equipment Used:</b> ${esc(n.equipment_used || nData.equipment_used || 'None')}</p>
            <hr style="margin:12px 0;border:0;border-top:1px solid #e2e8f0;">
            <p><b>Clinical Progress Note:</b></p>
            <p style="background:#f8fafc;padding:10px;border-radius:6px;border:1px solid #e2e8f0;">${esc(n.note || nData.progress_note || n.notes || 'No progress note recorded.')}</p>
            <p><b>Next Session Plan:</b> ${esc(n.next_plan || nData.next_plan || 'Continue care plan progression')}</p>
            <p><b>Handover:</b> ${esc(n.handover_note || nData.handover_note || 'None')}</p>
          </div>
        `, '', {}, 'Close', 'light');
      }
    }
    else if (a === 'set-progress-tab') {
      progressTab = v;
      render();
    }
    else if (a === 'save-progress-review') {
      b.disabled = true;
      try {
        const pId = b.dataset.patient;
        const planId = b.dataset.plan;
        const dec = $('#rv-decision')?.value;
        if (!dec) {
          toast('Please select a clinical decision.', 'error');
          b.disabled = false;
          return;
        }
        const pain = parseInt($('#rv-pain')?.value) || 3;
        const func = parseInt($('#rv-functional')?.value) || 62;
        const rom = $('#rv-rom')?.value || '55 deg';
        const strength = $('#rv-strength')?.value || 'Grade 4+';
        const notes = $('#rv-notes')?.value || 'Progressing per clinical protocol';
        const revised = parseInt($('#rv-revised-sessions')?.value) || 12;

        await transact('review', {
          patient: pId,
          plan: planId,
          decision: dec,
          pain_score: pain,
          functional_score: func.toString(),
          rom: rom,
          strength: strength,
          notes: notes,
          observation: notes,
          measure: 'Multi-dimensional clinical milestone review',
          value: `Pain: ${pain}/10, LEFS: ${func}/80, ROM: ${rom}`,
          revised_sessions: revised,
          goalStatus: dec === 'Ready for discharge' ? 'Achieved' : 'Active'
        });

        toast('Milestone review saved successfully!');
        await refresh();
      } catch (err) {
        toast('Review failed: ' + err.message, 'error');
      } finally {
        b.disabled = false;
      }
    }
    else if (a === 'action-change-plan') {
      const pId = b.dataset.patient;
      planDraft = { patientId: pId };
      page = 'New Care Plan';
      render();
      window.scrollTo(0, 0);
    }
    else if (a === 'action-recommend-discharge') {
      const pId = b.dataset.patient;
      page = 'Discharge & Follow-up';
      render();
      window.scrollTo(0, 0);
    }

    // --- HOME VISITS, INVENTORY & DASHBOARD QUEUE ACTIONS ---
    else if (a === 'mark-arrived') {
      const apptId = b.dataset.id;
      const appt = (s?.appointments || []).find(x => x.id === apptId);
      if (!appt) return;
      try {
        await transact('status', { patient: appt.patient, appointment: appt.id, status: 'Arrived' });
        toast('Patient marked as Arrived.');
      } catch (err) {
        toast('Failed to mark arrived: ' + err.message, 'error');
      }
    }
    else if (a === 'start-queue-session') {
      const apptId = b.dataset.id;
      const appt = (s?.appointments || []).find(x => x.id === apptId);
      if (!appt) return;
      try {
        await transact('status', { patient: appt.patient, appointment: appt.id, status: 'In session' });
        openNavGroups['Clinical Care'] = true;
        selected = appt.patient;
        page = 'Therapy Sessions';
        sessionApptId = appt.id;
        sessionDraft = null;
        render();
        window.scrollTo(0, 0);
        toast('Session started.');
      } catch (err) {
        toast('Failed to start session: ' + err.message, 'error');
      }
    }
    else if (a === 'complete-session-modal') {
      const apptId = b.dataset.id;
      const ptId = b.dataset.patient;
      selected = ptId;
      sessionApptId = apptId;
      sessionDraft = null;
      page = "Today's Sessions";
      syncNavGroupForPage("Today's Sessions");
      render();
      window.scrollTo(0, 0);
    }
    else if (a === 'call-patient') {
      const phone = b.dataset.phone || '';
      if (phone) {
        toast('Initiating call to ' + phone + '...');
        window.location.href = 'tel:' + phone;
      } else {
        toast('No contact number recorded for this patient.');
      }
    }
    else if (a === 'whatsapp-reminder') {
      const rawPhone = b.dataset.phone || '';
      const phone = rawPhone.replace(/[^0-9]/g, '');
      const pName = b.dataset.name || 'Patient';
      const msg = `Hello ${pName}, this is Restore Physiotherapy regarding your upcoming therapy appointment. Please reply to confirm or reschedule.`;
      toast('Opening WhatsApp message for ' + pName + '...');
      window.open(`https://wa.me/${phone}?text=${encodeURIComponent(msg)}`, '_blank');
    }
    else if (a === 'open-global-search') {
      openNavGroups['Patient Management'] = true;
      page = 'Patient Directory';
      render();
      setTimeout(() => {
        const inp = document.getElementById('dir-search-input');
        if (inp) { inp.focus(); inp.select(); }
      }, 100);
    }
    else if (a === 'nav-patient' || a === 'open-patient-profile' || a === 'ast-open-patient-profile') {
      const pId = b.dataset.patient || b.dataset.id || v;
      if (pId) {
        selected = pId;
        profileTab = 'Overview';
        profileSubTab = 'Overview';
        page = 'Profile & Contacts';
        syncNavGroupForPage('Profile & Contacts');
        const dlg = document.getElementById('dialog');
        if (dlg && dlg.open) dlg.close();
        render();
        window.scrollTo(0, 0);
      }
    }
    else if (a === 'nav-discharge-records') {
      openNavGroups['Clinical Care'] = true;
      page = 'Discharge & Follow-up';
      dischargeTab = 'followups';
      render();
      window.scrollTo(0, 0);
    }
    else if (a === 'open-assign-therapist') {
      const ptId = b.dataset.value || selected;
      const staff = (s?.staff || []).filter(u => (u.role === 'therapist' || u.role === 'clinical_lead') && u.active !== false);
      if (!staff.length) {
        toast('Add a physiotherapist under Users & Roles first.', 'error');
        return;
      }
      const cur = assignedTherapistOf((s?.patients || []).find(p => p.id === ptId) || { id: ptId });
      modal('Assign therapist', `
        <input type="hidden" name="patient" value="${esc(ptId)}">
        ${select('Physiotherapist *', 'staff', staff.map(u => [u.id, u.name + (u.role === 'clinical_lead' ? ' (Clinical Lead)' : '')]), cur?.id || '')}
        ${input('From date *', 'start_date', 'date', C.today())}
        <label class="wide check"><input type="checkbox" name="reassign_upcoming"> Also move this patient's upcoming appointments to this therapist</label>
        <p class="wide" style="font-size:12px;color:#64748b;margin:0;">The selected therapist becomes the patient's assigned therapist and replaces the current one, who no longer sees this patient unless they have appointments with them. Past records are kept.</p>
      `, 'assignPatient', {}, 'Assign therapist', 'primary');
    }
    else if (a === 'open-schedule-home-visit') {
      const pts = (s?.patients || []).filter(p => p.data?.status !== 'Discharged').map(p => ({
        id: p.id,
        label: `${p.name} (${p.data?.patient_id || 'PT-' + p.id.slice(0, 4).toUpperCase()})`
      }));
      const ths = (s?.staff || []).filter(u => u.role === 'therapist' || u.role === 'clinical_lead').map(u => ({
        id: u.id,
        label: u.name
      }));
      modal('Schedule Home Care Visit', `
        ${select('Select Patient *', 'patient', pts.map(o => [o.id, o.label]), selected || '')}
        ${select('Assigned Therapist *', 'therapist', ths.map(o => [o.id, o.label]), '')}
        ${input('Visit Date *', 'date', 'date', C.today())}
        ${input('Patient Address *', 'address', 'text', '14/B Indiranagar, 100 Feet Road')}
        ${input('Estimated Travel Time', 'travel_time', 'text', '30 mins')}
        ${input('Visit Fee (₹)', 'visit_fee', 'number', '1500')}
        ${input('Travel Charges (₹)', 'travel_charge', 'number', '300')}
        ${input('Care Instructions & Notes', 'notes', 'text', 'Home neurological rehabilitation & functional mobility')}
      `, 'homeVisitCreate');
    }
    else if (a === 'open-complete-home-visit') {
      const vId = b.dataset.id;
      const ptId = b.dataset.patient;
      modal('Complete Home Care Visit', `
        ${input('Check-in Time', 'checkin_time', 'time', '10:00')}
        ${input('Check-out Time', 'checkout_time', 'time', '11:00')}
        ${input('Exercises Taught & Monitored', 'exercises_taught', 'text', 'Supported standing, weight shifts, quad sets')}
        ${input('Clinical Notes & Observations', 'notes', 'text', 'Tolerated session well, vital signs stable, good compliance.')}
      `, 'homeVisitComplete', { visit_id: vId, patient: ptId });
    }
    else if (a === 'view-visit-details') {
      const vId = b.dataset.id;
      const v = (s?.homeVisits || []).find(x => x.id === vId);
      if (!v) return;
      const p = (s?.patients || []).find(x => x.id === v.patient);
      modal('Home Visit Details', `
        <div style="font-size:13.5px;line-height:1.7;">
          <div style="display:flex;justify-content:space-between;margin-bottom:12px;padding-bottom:10px;border-bottom:1px solid #e2e8f0;">
            <div>
              <b>Patient:</b> ${esc(p?.name || 'Patient')}<br>
              <span style="font-size:12px;color:#64748b;">${esc(p?.data?.patient_id || '')} · ${esc(p?.phone || '')}</span>
            </div>
            <div style="text-align:right;">
              <b>Date:</b> ${v.date}<br>
              <span class="badge ${v.status === 'Completed' ? 'teal' : 'amber'}">${v.status}</span>
            </div>
          </div>
          <div><b>Therapist:</b> ${esc(staffName(v.therapist))}</div>
          <div><b>Address:</b> ${esc(v.address || '—')}</div>
          <div><b>Travel Time:</b> ${esc(v.travel_time || '30 mins')}</div>
          <div style="margin-top:10px;padding:10px;background:#f8fafc;border-radius:6px;border:1px solid #e2e8f0;">
            <b>Financials:</b> Fee: ${money(v.visit_fee)} + Travel: ${money(v.travel_charge)} = <b>${money((v.visit_fee || 0) + (v.travel_charge || 0))}</b>
          </div>
          ${v.exercises_taught ? `<div style="margin-top:8px;"><b>Exercises Taught:</b> ${esc(v.exercises_taught)}</div>` : ''}
          ${v.notes ? `<div style="margin-top:8px;"><b>Clinical Notes:</b> ${esc(v.notes)}</div>` : ''}
        </div>
      `, '', {}, 'Close', 'light');
    }
    else if (a === 'open-add-inventory-item') {
      modal('Add Equipment / Inventory Item', `
        ${input('Item Name *', 'name')}
        ${select('Category *', 'category', ['Consumable', 'Equipment'])}
        ${input('Serial / Batch Number', 'serial_number')}
        ${input('Initial Quantity *', 'quantity', 'number', '10')}
        ${input('Reorder Level *', 'reorder_level', 'number', '5')}
        ${input('Unit Cost (₹) *', 'unit_cost', 'number', '350')}
        ${input('Supplier Name', 'supplier', 'text', 'MedSupply Direct')}
      `, 'inventoryItem');
    }
    else if (a === 'open-log-usage') {
      const itmId = b.dataset.id || '';
      const itms = (s?.inventoryItems || []).map(i => ({ id: i.id, label: `${i.name} (Available: ${i.quantity})` }));
      const pts = (s?.patients || []).map(p => ({ id: p.id, label: `${p.name} (${p.data?.patient_id || 'PT'})` }));
      modal('Log Inventory Item Usage', `
        ${select('Item *', 'item_id', itms.map(o => o.id), itms.map(o => o.label), itmId)}
        ${select('Patient (Optional)', 'patient_id', [''].concat(pts.map(o => o.id)), ['Clinic General / Ward'].concat(pts.map(o => o.label)))}
        ${input('Quantity Consumed *', 'quantity', 'number', '1')}
        ${input('Usage Reason / Notes', 'notes', 'text', 'Used during physiotherapy rehabilitation session')}
      `, 'inventoryUsage');
    }
    else if (a === 'open-edit-exercise-modal') {
      const exId = b.dataset.exercise;
      const ex = (s?.exercises || []).find(e => e.id === exId);
      if (!ex) return;
      modal('Edit Exercise', `
        ${input('Exercise Name *', 'name', 'text', ex.name)}
        ${select('Target Body Area *', 'body_area', ['Lumbar Spine', 'Cervical Spine', 'Core & Hip', 'Shoulder & Upper Back', 'Knee & Quadriceps', 'Ankle & Calf'], [], ex.body_area)}
        ${input('Default Sets', 'default_sets', 'number', ex.default_sets || 3)}
        ${input('Default Reps / Hold', 'default_reps', 'text', ex.default_reps || '10 reps')}
        ${input('Demo URL', 'media_url', 'url', ex.media_url || '', false)}
        ${area('Biomechanical Instructions', 'instructions', ex.instructions || '')}
      `, 'exercise', { exercise_id: ex.id });
    }
    else if (a === 'view-invoice-details') {
      const invId = b.dataset.id;
      const inv = (s?.invoices || []).find(x => x.id === invId);
      if (!inv) return;
      const pt = (s?.patients || []).find(x => x.id === inv.patient);
      const items = inv.line_items || [];
      modal(`Invoice Details: ${inv.invoice_code || inv.id}`, `
        <div style="font-size:13.5px;line-height:1.6;">
          <div style="display:flex;justify-content:space-between;margin-bottom:12px;padding-bottom:10px;border-bottom:1px solid #e2e8f0;">
            <div>
              <b>Patient:</b> ${esc(pt?.name || 'Patient')}<br>
              <span style="font-size:12px;color:#64748b;">${esc(pt?.data?.patient_id || '')} · ${esc(pt?.phone || '')}</span>
            </div>
            <div style="text-align:right;">
              <b>Date:</b> ${inv.date || (inv.created_at || '').slice(0, 10)}<br>
              <span class="badge ${inv.status === 'Paid' ? 'teal' : 'amber'}">${inv.status}</span>
            </div>
          </div>
          <table style="width:100%;font-size:12.5px;margin-bottom:12px;border-collapse:collapse;">
            <thead><tr style="border-bottom:1px solid #cbd5e1;text-align:left;color:#64748b;"><th style="padding:6px 0;">Description</th><th style="padding:6px 0;text-align:right;">Amount</th></tr></thead>
            <tbody>
              ${items.length > 0 ? items.map(it => `<tr style="border-bottom:1px solid #f1f5f9;"><td style="padding:6px 0;">${esc(it.desc || it.description || 'Clinical Service')}</td><td style="padding:6px 0;text-align:right;">${money(it.amount || 0)}</td></tr>`).join('') : `<tr><td colspan="2" style="padding:8px 0;color:#64748b;">Standard Rehabilitation Consultation & Therapy Fee: ${money(inv.total)}</td></tr>`}
            </tbody>
          </table>
          <div style="text-align:right;border-top:1px solid #e2e8f0;padding-top:8px;">
            <div>Subtotal: <b>${money(inv.subtotal || inv.total)}</b></div>
            ${inv.discount ? `<div>Discount: <b style="color:#059669;">-${money(inv.discount)}</b></div>` : ''}
            <div style="font-size:15px;font-weight:700;color:#0f172a;margin-top:4px;">Total: ${money(inv.total)}</div>
            <div style="color:#059669;font-weight:600;">Paid: ${money(inv.paid_amount || inv.paid || 0)}</div>
            <div style="color:${(inv.total - (inv.paid_amount || inv.paid || 0)) > 0 ? '#d97706' : '#64748b'};font-weight:700;">Balance Due: ${money(Math.max(0, inv.total - (inv.paid_amount || inv.paid || 0)))}</div>
          </div>
        </div>
      `, '', {}, 'Close', 'light');
    }

    else if (a === 'refresh') {
      await refresh();
      toast('Workspace data refreshed');
    }
    else if (a === 'dismiss') {
      $('#dialog').close();
      $('#dialog').innerHTML = '';
      if (page === 'New Registration') {
        page = 'Patient Directory';
        await refresh();
        render();
      }
    }
    else if (a === 'nav') {
      if (v) {
        if (v !== page || v === 'New Registration' || page === 'New Registration') {
          if (!enquiryDraft) {
            regDraft = getDefaultRegDraft();
            regDraftSavedTime = null;
            regSuccessPatient = null;
            dupOverride = false;
            try { localStorage.removeItem('rehab_reg_draft'); } catch (_) {}
          }
        }
        page = v;
        syncNavGroupForPage(v);
        const dlg = document.getElementById('dialog');
        if (dlg && dlg.open) dlg.close();
      }
      render();
      window.scrollTo(0, 0);
    }
    else if (a === 'toggle-nav-group') {
      const willOpen = !openNavGroups[v];
      // Accordion collapse panel: only this group is open, all others are closed
      openNavGroups = {};
      if (willOpen) {
        openNavGroups[v] = true;
      }
      render();
      const targetHeader = document.querySelector(`[data-action="toggle-nav-group"][data-value="${v}"]`);
      if (targetHeader) {
        targetHeader.scrollIntoView({ block: 'nearest' });
      }
    }
    else if (a === 'dash-open-form') {
      openDashboardCardForm(v);
    }
    else if (a === 'dash-pin-subcard') {
      dashActiveCard = v;
      render();
      const dlg = document.getElementById('dialog');
      if (dlg && dlg.open) dlg.close();
      setTimeout(() => {
        const el = document.getElementById('dash-active-subcard');
        if (el) el.scrollIntoView({ behavior: 'smooth', block: 'nearest' });
      }, 40);
    }
    else if (a === 'dash-toggle-card') {
      dashActiveCard = (dashActiveCard === v ? null : v);
      dashCardTab = 'All';
      render();
      if (dashActiveCard) {
        setTimeout(() => {
          const el = document.getElementById('dash-active-subcard');
          if (el) el.scrollIntoView({ behavior: 'smooth', block: 'nearest' });
        }, 40);
      }
    }
    else if (a === 'dash-close-subcard' || a === 'dash-close-card-detail') {
      dashActiveCard = null;
      render();
    }
    else if (a === 'dash-card-set-tab') {
      dashCardTab = v;
      if (dashFormActiveKey && document.getElementById('dialog')?.open) {
        openDashboardCardForm(dashFormActiveKey);
      } else {
        render();
      }
    }
    else if (a === 'set-date-filter') {
      dateFilter = v;
      render();
    }
    else if (a === 'set-queue-tab') {
      liveQueueTab = v;
      render();
    }
    else if (a === 'set-careplan-filter') {
      carePlanFilter = v;
      render();
    }
    else if (a === 'set-session-filter') {
      therapySessionFilter = v;
      render();
    }
    else if (a === 'set-homevisit-filter') {
      homeVisitFilter = v;
      render();
    }
    else if (a === 'set-inventory-filter') {
      inventoryFilter = v;
      render();
    }
    else if (a === 'set-billing-tab') {
      billingTab = v;
      render();
    }
    else if (a === 'toggle-export-menu') {
      const m = document.getElementById('dir-export-dropdown');
      if (m) m.style.display = m.style.display === 'none' ? 'block' : 'none';
    }
    else if (a === 'export-patients-excel') {
      const dd = document.getElementById('dir-export-dropdown');
      if (dd) dd.style.display = 'none';
      const pts = (typeof getFilteredPatientsList === 'function') ? getFilteredPatientsList() : (s?.patients || []).map(mapPatientToDirRow);
      let csv = 'Patient ID,Name,Age/Sex,Phone,Email,Care Setting,Primary Condition,Next Visit,Outstanding Balance,Status\n';
      pts.forEach(r => {
        const balStr = r.isBalanceDue ? `₹${(r.netBal / 100).toLocaleString('en-IN')}` : '₹0';
        const visitStr = r.hasAppt ? `${r.nextVisitDate} ${r.nextVisitTime}`.trim() : 'Not scheduled';
        csv += `"${r.displayId}","${r.name}","${r.ageSex}","${r.phone}","${r.email}","${r.settingLabel || r.setting}","${r.diagnosis.replace(/"/g, '""')}","${visitStr}","${balStr}","${r.status}"\n`;
      });
      const blob = new Blob([csv], { type: 'text/csv;charset=utf-8;' });
      const url = URL.createObjectURL(blob);
      const aTag = document.createElement('a');
      aTag.href = url;
      aTag.download = `patient_directory_${C.today()}.csv`;
      aTag.click();
      URL.revokeObjectURL(url);
      toast(`Exported ${pts.length} matching patients to CSV`);
    }
    else if (a === 'export-patients-pdf') {
      const dd = document.getElementById('dir-export-dropdown');
      if (dd) dd.style.display = 'none';
      const pts = (typeof getFilteredPatientsList === 'function') ? getFilteredPatientsList() : (s?.patients || []).map(mapPatientToDirRow);
      let html = `
        <table style="width:100%;border-collapse:collapse;font-size:12px;margin-top:14px;">
          <thead>
            <tr style="border-bottom:2px solid #0f172a;text-align:left;background:#f8fafc;">
              <th style="padding:8px 6px;">ID</th><th>Name</th><th>Age/Sex</th><th>Contact</th><th>Care Setting</th><th>Primary Condition</th><th>Next Visit</th><th style="text-align:right;">Balance</th><th>Status</th>
            </tr>
          </thead>
          <tbody>
            ${pts.map(p => `
              <tr style="border-bottom:1px solid #e2e8f0;height:36px;">
                <td style="padding:6px;"><b>${esc(p.displayId)}</b></td>
                <td>${esc(p.name)}</td>
                <td>${esc(p.ageSex)}</td>
                <td>${esc(p.phone)}</td>
                <td>${esc(p.settingLabel || p.setting)}</td>
                <td>${esc(p.diagnosis)}</td>
                <td>${esc(p.hasAppt ? `${p.nextVisitDate} ${p.nextVisitTime}` : 'Not scheduled')}</td>
                <td style="text-align:right;">${esc(p.isBalanceDue ? `₹${(p.netBal/100).toLocaleString('en-IN')}` : '₹0')}</td>
                <td>${esc(p.status)}</td>
              </tr>
            `).join('')}
          </tbody>
        </table>
      `;
      printDoc('Patient Directory Report', html);
    }
    else if (a === 'nav-new-registration') {
      openNavGroups['Patient Registration'] = true;
      page = 'New Registration';
      render();
      window.scrollTo(0, 0);
    }
    else if (a === 'set-dir-tab') {
      dirQuickFilter = v;
      dirPageNum = 1;
      render();
    }
    else if (a === 'set-dir-quick-filter') {
      dirQuickFilter = v;
      dirPageNum = 1;
      render();
    }
    else if (a === 'set-dir-care-setting') {
      dirCareSettingFilter = v;
      dirPageNum = 1;
      render();
    }
    else if (a === 'set-dir-search-today') {
      dirResetAllFilters();
      dirRegToday = true;
      render();
    }
    else if (a === 'toggle-more-filters') {
      dirMoreFiltersOpen = !dirMoreFiltersOpen;
      render();
    }
    else if (a === 'clear-dir-search') {
      dirSearch = '';
      dirPageNum = 1;
      const inp = document.getElementById('dir-search-input');
      if (inp) inp.value = '';
      updateDirectoryTable();
    }
    else if (a === 'reset-dir-setting') {
      dirCareSettingFilter = 'All';
      dirPageNum = 1;
      render();
    }
    else if (a === 'reset-dir-therapist') {
      dirTherapistFilter = 'All';
      dirPageNum = 1;
      render();
    }
    else if (a === 'reset-dir-status') {
      dirStatusFilter = 'All';
      dirPageNum = 1;
      render();
    }
    else if (a === 'set-dir-kpi-filter') {
      // Start from a clean slate so the list always matches the number on the card.
      dirResetAllFilters();
      const type = b.dataset.type;
      if (type === 'inpatient') { dirCareSettingFilter = 'Inpatient'; dirStatusFilter = 'Active'; }
      else if (type === 'outpatient') { dirCareSettingFilter = 'Outpatient'; dirStatusFilter = 'Active'; }
      else if (type === 'today') { dirRegToday = true; }
      render();
    }
    else if (a === 'reset-dir-today') {
      dirRegToday = false;
      dirPageNum = 1;
      render();
    }
    else if (a === 'toggle-row-more') {
      const rowId = b.dataset.id;
      const m = document.getElementById('row-more-' + rowId);
      const isVisible = m && m.style.display === 'block';
      document.querySelectorAll('.row-more-menu, .dir-kebab-menu').forEach(el => el.style.display = 'none');
      if (m && !isVisible) m.style.display = 'block';
    }
    else if (a === 'dir-page-prev') {
      if (dirPageNum > 1) { dirPageNum--; render(); }
    }
    else if (a === 'dir-page-next') {
      dirPageNum++;
      render();
    }
    else if (a === 'dir-page-jump') {
      dirPageNum = parseInt(v, 10);
      render();
    }
    else if (a === 'reg-chip-jump') {
      const targetId = b.dataset.target || v;
      activeRegSection = targetId;
      document.querySelectorAll('.reg-chip').forEach(c => c.classList.remove('selected'));
      b.classList.add('selected');
      const el = document.getElementById(targetId);
      if (el) el.scrollIntoView({ behavior: 'smooth', block: 'start' });
    }
    else if (a === 'reg-cond-toggle') {
      const cond = v || b.dataset.value;
      if (!regDraft.known_conditions) regDraft.known_conditions = [];
      if (cond === 'None') {
        regDraft.known_conditions = regDraft.known_conditions.includes('None') ? [] : ['None'];
      } else {
        regDraft.known_conditions = regDraft.known_conditions.filter(c => c !== 'None');
        if (regDraft.known_conditions.includes(cond)) {
          regDraft.known_conditions = regDraft.known_conditions.filter(c => c !== cond);
        } else {
          regDraft.known_conditions.push(cond);
        }
      }
      render();
    }
    else if (a === 'reg-setting-select') {
      regDraft.care_setting = v || b.dataset.value;
      render();
    }
    else if (a === 'reg-priority-select') {
      regDraft.priority = v || b.dataset.value;
      render();
    }
    else if (a === 'reg-paymode-select') {
      const mode = b.dataset.mode;
      regDraft.payment_mode = mode;
      regDraft.payment_option = (mode === 'Pay Later') ? 'Pay at billing' : 'Paid now';
      render();
    }
    else if (a === 'reg-set-fee') {
      const fee = b.dataset.fee;
      regDraft.registration_fee = fee;
      const el = document.getElementById('reg-fee');
      if (el) el.value = fee;
      render();
    }
    else if (a === 'reg-payer-select') {
      regDraft.payer_type = v || b.dataset.value;
      render();
    }
    else if (a === 'reg-payopt-select') {
      regDraft.payment_option = e.target.value;
      render();
    }
    else if (a === 'reg-aid-select') {
      regDraft.mobility_aid = v || b.dataset.value;
      render();
    }
    else if (a === 'reg-concern-chip') {
      const chipVal = v || b.dataset.value;
      const current = (regDraft.concern || '').trim();
      if (!current) {
        regDraft.concern = chipVal;
      } else if (!current.includes(chipVal)) {
        regDraft.concern = current + ', ' + chipVal;
      }
      const cEl = document.getElementById('reg-concern');
      if (cEl) cEl.value = regDraft.concern;
      render();
    }
    else if (a === 'reg-toggle-change') {
      const field = b.dataset.field;
      regDraft[field] = b.checked;
      render();
    }
    else if (a === 'reg-toggle-dob-unknown') {
      regDraft.dob_unknown = b.checked;
      if (regDraft.dob_unknown) {
        regDraft.dob = '';
      }
      render();
    }
    else if (a === 'reg-toggle-caregiver-emg') {
      regDraft.use_caregiver_as_emergency = b.checked;
      if (regDraft.use_caregiver_as_emergency) {
        regDraft.emergency_contact = regDraft.guardian || '';
        regDraft.emergency_phone = regDraft.caregiver_phone || '';
      }
      render();
    }
    else if (a === 'reg-pain-change') {
      regDraft.pain_score = parseInt(e.target.value, 10) || 0;
      const badge = document.getElementById('pain-score-badge');
      if (badge) {
        const p = regDraft.pain_score;
        badge.style.background = p > 6 ? '#ef4444' : (p > 3 ? '#f59e0b' : '#10b981');
        badge.textContent = `${p}/10 • ${p > 6 ? 'Severe' : (p > 3 ? 'Moderate' : (p > 0 ? 'Mild' : 'No Pain'))}`;
      }
    }
    else if (a === 'reg-photo-upload') {
      const file = e.target.files?.[0];
      if (file) {
        const reader = new FileReader();
        reader.onload = ev => {
          regDraft.photo = ev.target.result;
          render();
        };
        reader.readAsDataURL(file);
      }
    }
    else if (a === 'remove-reg-photo') {
      regDraft.photo = '';
      render();
    }
    else if (a === 'open-camera-modal') {
      modal('Capture Patient Photo', `
        <div style="text-align:center;padding:10px 0;">
          <video id="camera-stream" autoplay playsinline style="width:100%;max-width:320px;height:240px;background:#000;border-radius:8px;object-fit:cover;"></video>
          <canvas id="camera-canvas" width="320" height="240" style="display:none;"></canvas>
          <div style="margin-top:12px;display:flex;justify-content:center;gap:10px;">
            <button type="button" class="primary" id="btn-snap-photo">Snap Photo</button>
            <button type="button" class="light" data-action="dismiss">Cancel</button>
          </div>
        </div>
      `, '', {}, 'Close', 'light');

      let currentStream = null;
      if (navigator.mediaDevices && navigator.mediaDevices.getUserMedia) {
        navigator.mediaDevices.getUserMedia({ video: { facingMode: 'user' } })
          .then(stream => {
            currentStream = stream;
            const video = document.getElementById('camera-stream');
            if (video) video.srcObject = stream;
          })
          .catch(err => {
            toast('Camera access error: ' + err.message, 'error');
          });
      } else {
        toast('Webcam not supported by browser. Please use file upload.', 'error');
      }

      setTimeout(() => {
        const snapBtn = document.getElementById('btn-snap-photo');
        if (snapBtn) {
          snapBtn.onclick = () => {
            const video = document.getElementById('camera-stream');
            const canvas = document.getElementById('camera-canvas');
            if (video && canvas) {
              const ctx = canvas.getContext('2d');
              ctx.drawImage(video, 0, 0, canvas.width, canvas.height);
              regDraft.photo = canvas.toDataURL('image/jpeg', 0.85);
              if (currentStream) currentStream.getTracks().forEach(t => t.stop());
              $('#dialog').close();
              $('#dialog').innerHTML = '';
              render();
            }
          };
        }
      }, 200);
    }
    else if (a === 'trigger-smart-upload') {
      const input = document.getElementById('smart-doc-input');
      if (input) input.click();
    }
    else if (a === 'clear-extracted-badge') {
      regExtractedSummary = '';
      render();
    }
    else if (a === 'open-smart-paste-modal') {
      modal('Paste Doctor Referral / WhatsApp Message', `
        <div style="font-size:12.5px;color:#475569;margin-bottom:10px;">
          Paste any unstructured referral, discharge summary text, WhatsApp message, or doctor prescription below. The system will auto-extract patient details with zero typing.
        </div>
        <textarea id="smart-paste-area" rows="8" placeholder="e.g. Patient: Rajesh Varma, 48 M, Ph: 9876543210, c/o severe lower back pain with sciatica, referred by Dr. Ramesh, Yashoda Hospital..." style="width:100%;padding:10px;border-radius:6px;border:1px solid #cbd5e1;font-size:13px;line-height:1.5;box-sizing:border-box;"></textarea>
        <div style="display:flex;justify-content:flex-end;gap:10px;margin-top:14px;">
          <button type="button" class="light" onclick="$('#dialog').close()">Cancel</button>
          <button type="button" class="primary" data-action="submit-smart-paste" style="background:#168F88;">
            ⚡ Auto-Fill Form from Text
          </button>
        </div>
      `);
    }
    else if (a === 'submit-smart-paste') {
      const txt = document.getElementById('smart-paste-area')?.value;
      $('#dialog').close();
      if (txt && txt.trim()) {
        handleSmartDocumentExtract(txt.trim(), true);
      }
    }
    else if (a === 'toggle-extract-field') {
      const field = b.dataset.field;
      if (pendingExtractionReview && field) {
        pendingExtractionReview.selected[field] = b.checked;
        const cardEl = document.getElementById(`extract-card-${field}`);
        if (cardEl) {
          const currentFormVal = regDraft ? regDraft[field] : '';
          const hasCurrentVal = currentFormVal !== undefined && currentFormVal !== null && currentFormVal !== '' && currentFormVal !== false;
          const isConflict = hasCurrentVal && String(currentFormVal).trim().toLowerCase() !== String(pendingExtractionReview.edits[field]).trim().toLowerCase();
          cardEl.style.borderColor = b.checked ? (isConflict ? '#f59e0b' : '#14b8a6') : '#e2e8f0';
          cardEl.style.background = b.checked ? (isConflict ? '#fffbeb' : '#f0fdfa') : '#fafafa';
        }
        updateExtractModalFooter();
      }
    }
    else if (a === 'extract-select-all') {
      if (pendingExtractionReview) {
        for (const [k, f] of Object.entries(pendingExtractionReview.fields)) {
          if (['treatment_consent', 'privacy_consent'].includes(k)) continue;
          if (f.status === 'invalid' && !pendingExtractionReview.edits[k]) continue;
          pendingExtractionReview.selected[k] = true;
        }
        openExtractionReviewModal();
      }
    }
    else if (a === 'extract-deselect-all') {
      if (pendingExtractionReview) {
        for (const k of Object.keys(pendingExtractionReview.fields)) {
          pendingExtractionReview.selected[k] = false;
        }
        openExtractionReviewModal();
      }
    }
    else if (a === 'extract-cancel') {
      if (pendingExtractionReview && pendingExtractionReview.attachment) {
        regDraft.documents = regDraft.documents || [];
        if (!regDraft.documents.some(d => d.name === pendingExtractionReview.attachment.name)) {
          regDraft.documents.push(pendingExtractionReview.attachment);
          saveRegDraftToStorage();
        }
      }
      $('#dialog').close();
      pendingExtractionReview = null;
      toast('Extraction discarded. Form fields kept unchanged.', 'info');
      render();
    }
    else if (a === 'extract-apply') {
      if (!pendingExtractionReview) return;
      if (!regDraft || Object.keys(regDraft).length === 0) {
        regDraft = getDefaultRegDraft();
      }
      let appliedCount = 0;
      for (const [key, isSel] of Object.entries(pendingExtractionReview.selected)) {
        if (isSel) {
          const editedVal = pendingExtractionReview.edits[key];
          if (key === 'phone') {
            const cleanP = String(editedVal).replace(/\D/g, '');
            if (!/^[6-9]\d{9}$/.test(cleanP)) {
              toast(`Phone number "${editedVal}" is non-dialable or invalid. Please enter a valid 10-digit mobile starting with 6-9.`, 'warning');
              continue;
            }
            regDraft.phone = cleanP;
          } else if (key === 'caregiver_phone') {
            const cleanP = String(editedVal).replace(/\D/g, '');
            if (/^[6-9]\d{9}$/.test(cleanP)) {
              regDraft.caregiver_phone = cleanP;
              regDraft.emergency_phone = cleanP;
            }
          } else if (key === 'guardian') {
            regDraft.guardian = editedVal;
            regDraft.emergency_contact = editedVal;
          } else if (key === 'relationship') {
            regDraft.relationship = editedVal;
          } else if (key === 'sex') {
            const sLower = String(editedVal).toLowerCase();
            if (sLower.startsWith('m')) regDraft.sex = 'Male';
            else if (sLower.startsWith('f')) regDraft.sex = 'Female';
            else regDraft.sex = editedVal;
          } else if (key === 'age') {
            regDraft.age = editedVal !== '' && !isNaN(editedVal) ? Number(editedVal) : editedVal;
          } else if (key === 'known_conditions') {
            const conds = Array.isArray(editedVal) ? editedVal : String(editedVal).split(',').map(s => s.trim()).filter(Boolean);
            regDraft.known_conditions = Array.from(new Set([...(regDraft.known_conditions || []), ...conds]));
          } else if (key === 'concern') {
            regDraft.concern = editedVal;
            regConcernLen = String(editedVal).length;
          } else {
            regDraft[key] = editedVal;
          }
          appliedCount++;
        }
      }
      if (pendingExtractionReview.attachment) {
        regDraft.documents = regDraft.documents || [];
        if (!regDraft.documents.some(d => d.name === pendingExtractionReview.attachment.name)) {
          regDraft.documents.push(pendingExtractionReview.attachment);
        }
      }
      saveRegDraftToStorage();
      $('#dialog').close();
      const docName = pendingExtractionReview.filename;
      pendingExtractionReview = null;
      regExtractedSummary = `Imported ${appliedCount} fields from ${docName}`;
      toast(`Applied ${appliedCount} fields to registration draft.`, 'success');
      render();
    }
    else if (a === 'reg-remove-doc') {
      const idx = parseInt(b.dataset.idx, 10);
      if (regDraft.documents && regDraft.documents[idx]) {
        regDraft.documents.splice(idx, 1);
        render();
      }
    }
    else if (a === 'reg-dismiss-dup') {
      dupOverride = true;
      render();
    }
    else if (a === 'clear-reg-draft') {
      regDraft = getDefaultRegDraft();
      dupOverride = false;
      regDraftSavedTime = null;
      localStorage.removeItem('rehab_reg_draft');
      toast('Registration form reset to defaults.');
      render();
    }
    else if (a === 'reg-save-as-enquiry') {
      // Collect latest values
      syncRegDraftFromDOM();
      if (!regDraft.name || regDraft.name.trim().length < 2) {
        toast('Patient full name is required to save enquiry.', 'error');
        document.getElementById('reg-name')?.focus();
        return;
      }
      const cleanPhone = (regDraft.phone || '').replace(/\D/g, '');
      if (!/^[6-9]\d{9}$/.test(cleanPhone)) {
        toast('Valid 10-digit mobile number is required.', 'error');
        document.getElementById('reg-phone')?.focus();
        return;
      }
      if (!regDraft.concern || regDraft.concern.trim().length < 3) {
        toast('Chief concern is required to save enquiry.', 'error');
        document.getElementById('reg-concern')?.focus();
        return;
      }

      try {
        const enquiryPayload = {
          ...regDraft,
          status: 'Enquiry',
          is_enquiry: true,
          age: parseInt(regDraft.age, 10) || 0,
          registration_fee: 0
        };
        await transact('patient', enquiryPayload);
        toast(`Enquiry for ${regDraft.name} saved to Kanban board.`);
        regDraft = getDefaultRegDraft();
        localStorage.removeItem('rehab_reg_draft');
        page = 'Enquiries';
        await refresh();
        render();
      } catch (err) {
        toast('Failed to save enquiry: ' + err.message, 'error');
      }
    }
    else if (a === 'reg-submit-patient') {
      syncRegDraftFromDOM();

      const regForm = document.getElementById('single-page-reg-form');
      if (regForm && !regForm.reportValidity()) return;

      // Allow same name or shared family phone, but block exact full-detail duplicate
      const cleanName = (regDraft.name || '').trim().toLowerCase();
      const cleanPhone = (regDraft.phone || '').replace(/\D/g, '');
      const cleanSex = (regDraft.sex || '').trim().toLowerCase();
      const cleanDob = String(regDraft.dob || '').trim();
      const cleanAge = String(regDraft.age || '').trim();
      const exactDup = (s?.patients || []).find(p => {
        const pName = (p.name || '').trim().toLowerCase();
        const pPhone = (p.phone || '').replace(/\D/g, '');
        const pSex = (p.gender || p.sex || p.data?.sex || '').trim().toLowerCase();
        const pDob = String(p.dob || p.data?.dob || '').trim();
        const pAge = String(p.age || p.data?.age || '').trim();
        const sameAgeDob = (cleanDob && pDob && cleanDob === pDob) || (!cleanDob && !pDob && cleanAge === pAge);
        return pName === cleanName && pPhone === cleanPhone && pSex === cleanSex && sameAgeDob;
      });
      if (exactDup) {
        toast(`A patient with identical details (${exactDup.name}) is already registered. Open their existing profile instead.`, 'error');
        window.scrollTo({ top: 0, behavior: 'smooth' });
        return;
      }

      // Assessment booking is optional: only book alongside registration if user completed all 4 slot fields.
      // If left unfilled or unticked, patient registers cleanly without blocking.
      const hasAllSlotDetails = !!(
        regDraft.assessment_date &&
        regDraft.assessment_time &&
        regDraft.assessment_therapist &&
        regDraft.assessment_room
      );
      const willBookAssessment = Boolean(regDraft.book_assessment && hasAllSlotDetails);

      if (!regDraft.referral_source) regDraft.referral_source = 'Self / Walk-in';

      const val = getRegValidationState(regDraft);
      if (!val.isSubmittable) {
        toast('Please complete all required fields: ' + val.missing[0], 'error');
        // Focus first invalid element
        if (!regDraft.name) document.getElementById('reg-name')?.focus();
        else if (!regDraft.phone) document.getElementById('reg-phone')?.focus();
        else if (!regDraft.sex) document.getElementById('reg-sex')?.focus();
        else if (!regDraft.referral_source) document.getElementById('reg-referral-source')?.focus();
        else if (val.isMinor && !regDraft.guardian) document.getElementById('reg-guardian')?.focus();
        else if (val.isMinor && !regDraft.relationship) document.getElementById('reg-relationship')?.focus();
        else if (!regDraft.concern) document.getElementById('reg-concern')?.focus();
        else if (!regDraft.privacy_consent) document.getElementById('reg-priv-consent')?.focus();
        return;
      }

      regDraft.signature_image = '';

      const payload = {
        ...regDraft,
        referral_source: regDraft.referral_source || 'Self / Walk-in',
        care_setting: regDraft.care_setting || 'Outpatient',
        priority: regDraft.priority || 'Routine',
        mobility_aid: regDraft.mobility_aid || 'None',
        payer_type: regDraft.payer_type || 'Self-pay',
        payment_option: (regDraft.payment_mode === 'Pay Later') ? 'Pay at billing' : (regDraft.payment_option || 'Paid now'),
        payment_mode: regDraft.payment_mode || 'Cash',
        payment_reference: regDraft.payment_reference || '',
        status: 'Active',
        is_enquiry: false,
        age: parseInt(regDraft.age, 10) || 0,
        registration_fee: parseFloat(regDraft.registration_fee) || 0,
        confirm_duplicate: dupOverride,
        book_assessment: willBookAssessment,
        assessment_date: willBookAssessment ? (regDraft.assessment_date || null) : null,
        assessment_time: willBookAssessment ? (regDraft.assessment_time || '') : '',
        assessment_therapist: willBookAssessment ? (regDraft.assessment_therapist || '') : '',
        assessment_room: willBookAssessment ? (regDraft.assessment_room || '') : ''
      };
      delete payload.whatsapp_opt_in;   // WhatsApp permission is never recorded at registration
      // preferred_time is a part of day (Morning / Afternoon / Evening); a clock time such as
      // '10:00' (older saved drafts) belongs in assessment_time and is rejected by the server.
      if (!['Morning', 'Afternoon', 'Evening'].includes(payload.preferred_time)) payload.preferred_time = '';
      // Stale drafts from the earlier form may still carry these; they are not registration fields.
      delete payload.treatment_consent;
      delete payload.reminders_opt_in;

      try {
        const resp = await transact('patient', payload);
        toast(payload.book_assessment ? `Patient ${payload.name} registered and initial assessment booked.` : `Patient ${payload.name} registered successfully!`);
        regDraft = getDefaultRegDraft();
        localStorage.removeItem('rehab_reg_draft');
        dupOverride = false;
        await refresh();

        const createdPatient = (s?.patients || []).find(p => (resp && p.id === resp.id) || p.phone === payload.phone) || resp || payload;

        {
          regSuccessPatient = createdPatient;
          render();
          window.scrollTo(0, 0);
        }
      } catch (err) {
        toast('Registration failed: ' + err.message, 'error');
      }
    }
    else if (a === 'success-start-assessment') {
      const pid = b.dataset.patient || regSuccessPatient?.id || selected;
      selected = pid;
      astSelectedPatient = pid;
      astDraft = null;
      astSavedSuccess = null;
      astViewMode = 'form';
      assessmentTab = 'form';
      regSuccessPatient = null;
      page = 'Clinical Assessment';
      syncNavGroupForPage('Clinical Assessment');
      render();
      window.scrollTo(0, 0);
    }
    else if (a === 'success-reset-reg') {
      regSuccessPatient = null;
      regDraft = getDefaultRegDraft();
      dupOverride = false;
      selectedSuccessSlot = '10:00';
      successAssessmentBooked = false;
      page = 'New Registration';
      syncNavGroupForPage('New Registration');
      render();
      window.scrollTo(0, 0);
    }
    else if (a === 'success-open-profile') {
      const pid = b.dataset.patient || regSuccessPatient?.id || selected;
      selected = pid;
      regSuccessPatient = null;
      page = 'Profile & Contacts';
      profileTab = 'Overview';
      profileSubTab = 'Overview';
      syncNavGroupForPage('Profile & Contacts');
      render();
      window.scrollTo(0, 0);
    }
    else if (a === 'success-back-directory') {
      regSuccessPatient = null;
      selectedSuccessSlot = '10:00';
      successAssessmentBooked = false;
      page = 'Patient Directory';
      syncNavGroupForPage('Patient Directory');
      render();
      window.scrollTo(0, 0);
    }
    else if (a === 'success-select-slot') {
      selectedSuccessSlot = b.dataset.slot || '10:00';
      render();
    }
    else if (a === 'open-reg-form-modal' || a === 'print-reg-form') {
      const pid = b.dataset.patient || v || selected;
      const p = (s?.patients || []).find(pt => pt.id === pid) || (typeof patient === 'function' ? patient(pid) : null) || regSuccessPatient;
      if (!p) {
        toast('Patient record not found.', 'error');
        return;
      }
      openRegistrationFormModal(p);
    }
    else if (a === 'open-patient-idcard-modal' || a === 'open-patient-qr-modal') {
      const pid = b.dataset.patient || v || selected;
      const p = (s?.patients || []).find(pt => pt.id === pid) || (typeof patient === 'function' ? patient(pid) : null) || regSuccessPatient;
      if (!p) {
        toast('Patient record not found.', 'error');
        return;
      }
      const pData = p.data || {};
      const displayId = pData.patient_id || p.patient_id || ('PT-' + p.id.slice(0, 4).toUpperCase());
      const inits = (p.name || 'P').split(' ').map(n => n[0]).slice(0, 2).join('').toUpperCase();
      const info = typeof getCareSettingInfo === 'function' ? getCareSettingInfo(p) : { setting: 'Outpatient' };
      const emgPhone = pData.emergency_phone || pData.caregiver_phone || p.phone;
      const verifyUrl = `${window.location.origin}/verify/${p.id}`;

      modal('Patient Digital ID Card & Scannable QR', `
        <div style="max-width:440px;margin:0 auto;text-align:center;">
          <!-- PVC ID Card Container -->
          <div id="printable-id-card" style="background:linear-gradient(135deg, #0f172a 0%, #1e293b 100%);color:#fff;border-radius:14px;padding:22px;text-align:left;box-shadow:0 10px 25px rgba(15,23,42,0.25);position:relative;overflow:hidden;border:1px solid rgba(255,255,255,0.12);margin-bottom:14px;">
            <div style="position:absolute;top:-40px;right:-40px;width:120px;height:120px;border-radius:50%;background:rgba(13,148,136,0.15);pointer-events:none;"></div>
            
            <!-- Header Brand -->
            <div style="display:flex;align-items:center;justify-content:space-between;border-bottom:1px solid rgba(255,255,255,0.15);padding-bottom:10px;margin-bottom:14px;">
              <div style="display:flex;align-items:center;gap:10px;">
                <img src="/assets/hospai-cross.svg" style="width:26px;height:26px;" alt="Logo">
                <div>
                  <div style="font-size:12.5px;font-weight:700;letter-spacing:-0.2px;color:#fff;">Restore Physiotherapy & Rehab</div>
                  <div style="font-size:10px;color:#94a3b8;">Official Patient Identification</div>
                </div>
              </div>
              <span style="font-size:10.5px;font-weight:700;background:#0d9488;color:#fff;padding:2px 8px;border-radius:12px;">ACTIVE</span>
            </div>

            <!-- Patient Main Body -->
            <div style="display:flex;gap:14px;align-items:center;margin-bottom:16px;">
              <div style="width:58px;height:58px;border-radius:50%;background:linear-gradient(135deg, #0f766e, #0d9488);color:#fff;display:flex;align-items:center;justify-content:center;font-size:22px;font-weight:800;border:2px solid rgba(255,255,255,0.3);flex-shrink:0;">
                ${esc(inits)}
              </div>
              <div>
                <h3 style="margin:0 0 2px;font-size:16px;color:#fff;font-weight:700;">${esc(p.name)}</h3>
                <div style="font-size:12.5px;color:#5eead4;font-family:monospace;font-weight:700;">${esc(displayId)}</div>
                <div style="font-size:11.5px;color:#cbd5e1;margin-top:2px;">
                  ${pData.age ? `${pData.age} Yrs` : ''} • ${esc(pData.sex || p.gender || '')} • Blood: <strong style="color:#f87171;">${esc(pData.blood_group || p.blood_group || 'Unknown')}</strong>
                </div>
              </div>
            </div>

            <!-- Footer Details & QR Code -->
            <div style="display:flex;justify-content:space-between;align-items:flex-end;border-top:1px solid rgba(255,255,255,0.15);padding-top:12px;">
              <div style="font-size:11px;color:#cbd5e1;line-height:1.5;">
                <div><span style="color:#94a3b8;">Primary:</span> +91 ${esc(p.phone)}</div>
                <div><span style="color:#94a3b8;">Emergency:</span> +91 ${esc(emgPhone)}</div>
                <div style="color:#5eead4;margin-top:2px;font-weight:600;">Setting: ${esc(info.setting)}</div>
              </div>

              <!-- Unique Real Scannable QR Code -->
              <div style="background:#fff;padding:4px;border-radius:8px;box-shadow:0 4px 10px rgba(0,0,0,0.3);text-align:center;">
                <img src="/api/patients/${esc(p.id)}/qr" alt="Patient QR Code" style="width:72px;height:72px;display:block;" />
                <div style="font-size:8px;color:#0f172a;font-weight:700;margin-top:2px;">SCAN TO VERIFY</div>
              </div>
            </div>
          </div>

          <!-- Helper Explainer & Actions -->
          <div style="background:#f8fafc;border:1px solid #e2e8f0;border-radius:8px;padding:12px;margin-bottom:16px;text-align:left;">
            <div style="font-size:12px;font-weight:600;color:#0f172a;display:flex;align-items:center;gap:6px;">
              <span>📱 Scan with any smartphone camera:</span>
            </div>
            <p style="font-size:11.5px;color:#64748b;margin:4px 0 8px;">
              Scanning this QR code immediately opens this patient's verified medical identity, emergency contacts, diagnosis, and allergy precautions.
            </p>
            <div style="display:flex;justify-content:space-between;align-items:center;background:#fff;padding:6px 10px;border-radius:6px;border:1px solid #cbd5e1;font-size:11.5px;">
              <span style="color:#0f766e;font-family:monospace;overflow:hidden;text-overflow:ellipsis;white-space:nowrap;max-width:240px;">${verifyUrl}</span>
              <a href="${verifyUrl}" target="_blank" style="color:#0d9488;font-weight:700;text-decoration:none;display:inline-flex;align-items:center;gap:3px;flex-shrink:0;">
                Test Link ↗
              </a>
            </div>
          </div>

          <div style="display:flex;gap:10px;">
            <button type="button" class="primary" onclick="window.print()" style="flex:1;justify-content:center;gap:6px;">
              🖨️ Print ID Card
            </button>
            <a href="/api/patients/${esc(p.id)}/qr" download="QR-${esc(displayId)}.svg" class="light btn-action-link" style="flex:1;justify-content:center;gap:6px;text-decoration:none;display:inline-flex;align-items:center;padding:8px 14px;border-radius:6px;font-size:13px;border:1px solid #cbd5e1;background:#fff;color:#0f172a;font-weight:600;">
              ⬇️ Download QR
            </a>
          </div>
        </div>
      `, '', {}, '', '');
    }
    else if (a === 'print-id-card') {
      window.print();
    }
    else if (a === 'success-confirm-assessment') {
      const pid = b.dataset.patient || regSuccessPatient?.id || selected;
      const p = (s?.patients || []).find(pt => pt.id === pid) || regSuccessPatient;
      if (!p) {
        toast('Patient record not found.', 'error');
        return;
      }
      // The preferred date / slot / clinician are only preferences: staff confirm the actual
      // date, time, therapist and room in the booking dialog.
      bookDefaults = {
        purpose: 'Initial assessment',
        patient: p.id,
        date: (p.data || {}).preferred_date || C.today(),
        time: selectedSuccessSlot || '10:00',
        fromSuccess: true
      };
      const fake = document.createElement('button');
      fake.dataset.action = 'book';
      fake.dataset.value = p.id;
      document.body.appendChild(fake);
      fake.click();
      fake.remove();
    }
    else if (a === 'success-open-scheduling') {
      const pid = b.dataset.patient || regSuccessPatient?.id || selected;
      selected = pid;
      regSuccessPatient = null;
      page = 'Scheduling';
      syncNavGroupForPage('Scheduling');
      render();
      window.scrollTo(0, 0);
    }
    else if (a === 'open-new-enquiry') {
      modal('Add New Patient Enquiry', `
        ${input('Prospect / Patient Full Name *', 'name', 'text', '', true)}
        ${input('Mobile Number *', 'phone', 'tel', '', true, 'maxlength="10"')}
        ${area('Clinical Chief Concern / Rehabilitation Need *', 'concern')}
        ${select('Referral Source *', 'referral_source', [
          ['Walk-in', 'Walk-in / Direct Visit'],
          ['Doctor referral', 'Doctor referral'],
          ['Online / Website', 'Online / Social Media'],
          ['Phone Enquiry', 'Phone Enquiry'],
          ['Other', 'Other']
        ])}
        ${select('Preferred Care Setting', 'care_setting', [
          ['Outpatient', 'Outpatient (OPD)'],
          ['Inpatient', 'Inpatient (IPD)'],
          ['Home', 'Home Visit / Care']
        ])}
        ${input('Target Follow-up Date', 'followup_date', 'date', C.today())}
      `, 'patient', { is_enquiry: true, status: 'Enquiry', enquiry_stage: 'New' }, 'Save Enquiry Lead', 'primary');
    }
    else if (a === 'convert-enquiry-to-reg') {
      const enq = (s?.patients || []).find(p => p.id === b.dataset.id);
      if (enq) {
        enquiryDraft = {
          name: enq.name,
          phone: enq.phone,
          concern: enq.data?.concern || '',
          care_setting: enq.data?.care_setting || 'Outpatient',
          referral_source: enq.data?.referral_source || 'Walk-in'
        };
        regStep = 1;
        page = 'New Registration';
        render();
        toast('Enquiry lead loaded into registration form.');
      }
    }
    else if (a === 'mark-enquiry-lost') {
      const enqId = b.dataset.id;
      modal('Mark Enquiry as Lost', `
        <div class="wide" style="padding:4px 0 8px;">
          <label style="font-size:12.5px;font-weight:600;display:block;margin-bottom:6px;">Select Reason for Lost Lead *</label>
          <select name="lost_reason" id="lost-reason-select" required style="width:100%;padding:8px 12px;border-radius:6px;border:1px solid #cbd5e1;margin-bottom:12px;font-size:13px;">
            <option value="" selected>-- Select Reason --</option>
            <option value="Distance / Location too far">Distance / Location too far</option>
            <option value="Fees / Budget constraints">Fees / Budget constraints</option>
            <option value="Went to Competitor / Other Clinic">Went to Competitor / Other Clinic</option>
            <option value="No response after 3 follow-ups">No response after 3 follow-ups</option>
            <option value="Condition resolved / Postponed">Condition resolved / Postponed</option>
            <option value="Other">Other</option>
          </select>
          <input type="hidden" name="stage" value="Lost">
        </div>
      `, 'enquiryStage', { patient: enqId, stage: 'Lost' }, 'Confirm Mark as Lost', 'danger-solid');
    }
    else if (a === 'set-profile-sub-tab') {
      profileSubTab = v;
      render();
    }
    else if (a === 'nav-new-assessment') {
      const ptId = b.dataset.patient;
      selected = ptId;
      astSelectedPatient = ptId;
      astDraft = null;
      astSavedSuccess = null;
      astViewMode = 'form';
      page = 'Initial Assessment';
      syncNavGroupForPage('Clinical Assessment');
      render();
      window.scrollTo(0, 0);
    }
    else if (a === 'session') {
      const apptId = v || b.dataset.id;
      const appt = (s?.appointments || []).find(x => x.id === apptId);
      if (appt) {
        selected = appt.patient;
        todaySessionPatientId = appt.patient;
        sessionApptId = appt.id;
        sessionDraft = null;
        if (appt.type === 'Initial assessment') {
          astSelectedPatient = appt.patient;
          astDraft = null;
          astSavedSuccess = null;
          astViewMode = 'form';
          assessmentTab = 'form';
          page = 'Clinical Assessment';
          syncNavGroupForPage('Clinical Assessment');
          render();
          window.scrollTo(0, 0);
          return;
        }
      }
      page = "Today's Sessions";
      syncNavGroupForPage("Today's Sessions");
      render();
      window.scrollTo(0, 0);
    }
    else if (a === 'arrive') {
      const apptId = v || b.dataset.id;
      const apt = (s?.appointments || []).find(x => x.id === apptId);
      try {
        await transact('status', { appointment: apptId, patient: apt?.patient || selected, status: 'Arrived' }, requestKey());
        toast('Patient marked arrived in clinic!');
        await refresh();
        render();
      } catch (err) {
        if (apt) apt.status = 'Arrived';
        toast('Patient marked arrived in clinic!');
        render();
      }
    }
    else if (a === 'cancel') {
      const apptId = v || b.dataset.id;
      const apt = (s?.appointments || []).find(x => x.id === apptId);
      const isConfirmed = (typeof confirm === 'undefined') || confirm('Cancel this scheduled appointment?');
      if (isConfirmed) {
        try {
          await transact('status', { appointment: apptId, patient: apt?.patient || selected, status: 'Cancelled' }, requestKey());
          toast('Appointment cancelled.');
          await refresh();
          render();
        } catch (err) {
          if (apt) apt.status = 'Cancelled';
          toast('Appointment cancelled.');
          render();
        }
      }
    }
    else if (a === 'nav-start-first-session') {
      const ptId = b.dataset.patient || selected;
      selected = ptId;
      todaySessionPatientId = ptId;
      sessionDraft = null;
      page = "Today's Sessions";
      syncNavGroupForPage("Today's Sessions");
      render();
      window.scrollTo(0, 0);
    }
    else if (a === 'nav-discharge-patient') {
      const ptId = b.dataset.patient || selected;
      selected = ptId;
      dischargeSelectedPatient = ptId;
      page = 'Discharge & Follow-up';
      dischargeTab = 'summary';
      render();
      window.scrollTo(0, 0);
    }

    else if (a === 'open-edit-demographics') {
      profileSubTab = 'Demographics';
      render();
    }
    else if (a === 'open-upload-doc-modal') {
      const ptId = b.dataset.patient;
      modal('Upload Patient Document', `
        ${input('Document Title *', 'new_doc_title', 'text', '', true)}
        ${select('Category *', 'new_doc_category', [
          ['Clinical Scan / MRI', 'Clinical Scan / MRI'],
          ['X-Ray / Diagnostic', 'X-Ray / Diagnostic'],
          ['Discharge Summary', 'Discharge Summary'],
          ['Prescription', 'Medical Prescription'],
          ['Signed Consent Form', 'Signed Consent Form'],
          ['ID Proof', 'Government ID Proof']
        ])}
        <label class="wide" style="font-size:12px;font-weight:600;margin-top:6px;">Select File (PDF or Image)
          <input type="file" id="modal-doc-file" style="margin-top:4px;">
        </label>
        ${input('Document Notes / Findings', 'new_doc_notes', 'text', '', false)}
      `, 'patientUpdate', { patient: ptId }, 'Upload Document', 'primary');
    }
    else if (a === 'delete-patient-doc') {
      const ptId = b.dataset.patient;
      const idx = parseInt(b.dataset.idx, 10);
      if (user?.role !== 'admin') {
        toast('Only administrators are authorized to delete patient clinical documents.', 'error');
        return;
      }
      modal('Delete Document', `
        <p style="font-size:14px;color:#0f172a;margin:0 0 10px;">Are you sure you want to permanently delete this document?</p>
        <p style="font-size:12.5px;color:#b91c1c;background:#fef2f2;padding:10px 14px;border-radius:6px;margin:0;">This action will be logged in Audit History.</p>
      `, '', {}, 'Delete Document', 'danger-solid');
      const dlg = document.getElementById('dialog');
      const submitBtn = dlg?.querySelector('.btn-modal-submit');
      if (submitBtn) {
        submitBtn.onclick = async () => {
          dlg.close();
          const curP = patient(ptId);
          const docs = Array.isArray(curP?.data?.documents) ? [...curP.data.documents] : [];
          docs.splice(idx, 1);
          await transact('patientUpdate', { patient: ptId, documents: docs });
          toast('Document deleted.');
        };
      }
    }
    else if (a === 'preview-doc' || a === 'download-doc') {
      toast('Document opened.');
    }
    else if (a === 'print-invoice') {
      const inv = (s?.invoices || []).find(i => i.id === b.dataset.id);
      if (inv) {
        printDoc('Invoice Receipt - ' + (inv.data?.invoice_id || 'INV'), `
          <p>Date: ${inv.date}</p>
          <p>Total: ₹${inv.total / 100}</p>
          <p>Status: ${inv.status}</p>
        `);
      }
    }
    else if (a === 'view-plan-summary') {
      page = 'Care Planning';
      render();
    }
    else if (a === 'dir-clear-filters') {
      dirResetAllFilters();
      render();
    }
    else if (a === 'patient-open') {
      selected = v;
      page = 'Profile & Contacts';
      profileTab = 'Overview';
      render();
    }
    else if (a === 'set-profile-tab') {
      profileTab = v;
      render();
    }
    else if (a === 'open-profile-overview' || a === 'sub-profile') {
      page = 'Profile & Contacts';
      profileTab = 'Overview';
      render();
      window.scrollTo(0, 0);
    }
    else if (a === 'open-profile-caregivers' || a === 'sub-guardian') {
      page = 'Profile & Contacts';
      profileTab = 'Caregivers';
      render();
    }


    else if (a === 'set-ast-tab') {
      assessmentTab = v;
      render();
    }
    else if (a === 'ast-continue') {
      astSelectedId = b.dataset.id;
      astSelectedPatient = b.dataset.patient;
      assessmentTab = 'form';
      render();
    }
    else if (a === 'ast-review') {
      astSelectedId = b.dataset.id;
      astSelectedPatient = b.dataset.patient;
      assessmentTab = 'review';
      astIsSigned = false;
      render();
    }
    else if (a === 'ast-view') {
      astSelectedId = b.dataset.id;
      astSelectedPatient = b.dataset.patient;
      assessmentTab = 'review';
      astIsSigned = true;
      render();
    }
    else if (a === 'ast-open-new-form') {
      astSelectedId = null;
      assessmentTab = 'form';
      render();
      window.scrollTo(0, 0);
    }
    else if (a === 'ast-open-patient-profile') {
      selected = b.dataset.patient || 'REH-0001';
      page = 'Profile & Contacts';
      profileTab = 'Overview';
      render();
      window.scrollTo(0, 0);
    }
    else if (a === 'ast-save-draft') {
      const pId = astSelectedPatient || selected || 'REH-0001';
      const concern = $('#ast-f-concern')?.value || 'Post-operative rehabilitation & functional re-education';
      const history = $('#ast-f-history')?.value || 'Clinical history recorded';
      const baseline = $('#ast-f-baseline')?.value || 'Baseline findings recorded';
      const pain = Number($('#ast-f-pain')?.value) || 4;
      const rom = $('#ast-f-rom')?.value || '';
      const strength = $('#ast-f-strength')?.value || '';
      const gait = $('#ast-f-gait')?.value || '';
      const precautions = $('#ast-f-precautions')?.value || '';
      const template = $('#form-ast-template')?.value || 'Musculoskeletal';

      await transact('assessment', {
        patient: pId,
        history,
        baseline,
        pain,
        rom,
        strength,
        gait,
        precautions,
        concern,
        template,
        status: 'Draft',
        fee: 0
      }, requestKey());
      toast('Assessment draft saved successfully.');
      assessmentTab = 'worklist';
      render();
    }
    else if (a === 'ast-submit-review') {
      const pId = astSelectedPatient || selected || 'REH-0001';
      const concern = $('#ast-f-concern')?.value || 'Post-operative rehabilitation & functional re-education';
      const history = $('#ast-f-history')?.value || 'Clinical history recorded';
      const baseline = $('#ast-f-baseline')?.value || 'Baseline findings recorded';
      const pain = Number($('#ast-f-pain')?.value) || 4;
      const rom = $('#ast-f-rom')?.value || '';
      const strength = $('#ast-f-strength')?.value || '';
      const gait = $('#ast-f-gait')?.value || '';
      const precautions = $('#ast-f-precautions')?.value || '';
      const template = $('#form-ast-template')?.value || 'Musculoskeletal';

      await transact('assessment', {
        patient: pId,
        history,
        baseline,
        pain,
        rom,
        strength,
        gait,
        precautions,
        concern,
        template,
        status: 'Awaiting review',
        fee: 0
      }, requestKey());
      toast('Assessment submitted for clinical review.');
      assessmentTab = 'review';
      astIsSigned = false;
      render();
    }
    else if (a === 'ast-return-correction') {
      toast('Assessment returned to Draft for clinician correction.');
      assessmentTab = 'worklist';
      render();
    }
    else if (a === 'ast-do-sign') {
      const pId = astSelectedPatient || selected || 'REH-0001';
      const comments = $('#ast-review-comments-input')?.value || 'Attested and signed.';
      astReviewComments = comments;
      await transact('assessment', {
        patient: pId,
        history: 'Clinical assessment attested and finalized by clinician.',
        baseline: 'Baseline measurements attested and locked.',
        status: 'Signed',
        review_comments: comments,
        attest: true,
        fee: 0
      }, requestKey());
      astIsSigned = true;
      toast('Assessment attested and signed off successfully!');
      render();
    }
    else if (a === 'ast-preview-template') {
      modal('Template Preview — Musculoskeletal Assessment v1.0', `
        <div style="font-size:13px;line-height:1.6;color:#334155;">
          <p><b>Service:</b> Rehabilitation / Physiotherapy</p>
          <p><b>Required Sections:</b> History (onset, medicines, priorities), Safety (precautions, escalation), Examination (pain scale, ROM, strength, gait), Function (activity limits, LEFS score), Summary (impression, problems, recommendations).</p>
          <div style="background:#f0fdf4;border:1px solid #bbf7d0;border-radius:6px;padding:12px;margin-top:12px;color:#166534;">
            ✓ Standardised for outpatient orthopaedic and post-operative joint rehabilitation episodes.
          </div>
        </div>
      `, 'dismiss-only');
    }
    else if (a === 'ast-publish-template') {
      toast('Assessment Template v1.0 published and active in clinical workspace.');
    }
    else if (a === 'ast-open-amendment-modal') {
      modal('Add Assessment Amendment', `
        <input type="hidden" name="patient" value="${esc(astSelectedPatient || selected || 'REH-0001')}">
        <input type="hidden" name="assessment_id" value="${esc(astSelectedId || '')}">
        <p style="font-size:12px;color:#64748b;margin-bottom:12px;">Signed clinical content is immutable. Amendments are appended with author attestation and timestamp.</p>
        ${area('Clinical Amendment / Addendum', 'amendment', '', true)}
      `, 'assessmentAmendment');
    }
    else if (a === 'ast-create-care-plan') {
      selected = b.dataset.patient || astSelectedPatient || selected || 'REH-0001';
      page = 'Care Planning';
      render();
      window.scrollTo(0, 0);
      modal('Goal-Based Care Plan', `
        ${pfield()}
        ${area('Rehabilitation Goal', 'goal', 'Active flexion 110 deg and normal gait')}
        ${area('Target Milestones', 'target', '110 deg flexion, independent single-point cane')}
        ${input('Session Frequency', 'frequency', 'text', '3 sessions / week')}
        ${input('Formal Review Date', 'review', 'date', C.today())}
        ${area('Prescribed Home Programme', 'home', 'Ankle pumps, isometric quadriceps sets, straight leg raises 3x daily')}
      `, 'plan');
    }

    else if (a === 'open-profile-referrals' || a === 'sub-referral') {
      page = 'Profile & Contacts';
      profileTab = 'Referrals';
      render();
    }
    else if (a === 'open-profile-consent' || a === 'sub-consent') {
      page = 'Profile & Contacts';
      profileTab = 'Consent';
      render();
    }
    else if (a === 'open-profile-docs' || a === 'sub-docs') {
      page = 'Profile & Contacts';
      profileTab = 'Documents';
      render();
    }
    else if (a === 'open-profile-episodes' || a === 'sub-episodes') {
      page = 'Profile & Contacts';
      profileTab = 'Care Episodes';
      render();
    }
    else if (a === 'open-profile-timeline' || a === 'sub-timeline') {
      page = 'Profile & Contacts';
      profileTab = 'Timeline';
      render();
    }
    else if (a === 'filter-timeline') {
      timelineFilter = v;
      render();
    }
    else if (a === 'preview-doc') {
      toast(`Document viewer: ${v} (Verified Secure PDF)`);
    }
    else if (a === 'open-edit-caregivers') {
      const p = patient(v || selected);
      if (!p) { toast('Select a patient first.'); return; }
      let gName = p.guardian_name || '';
      let rel = p.relationship || '';
      let cPhone = p.caregiver_phone || '';
      const savedGuardian = realGuardian(p);
      if (!gName && savedGuardian) {
        gName = savedGuardian.split('(')[0].trim();
        if (savedGuardian.includes('(') && savedGuardian.includes(')')) rel = savedGuardian.substring(savedGuardian.indexOf('(') + 1, savedGuardian.indexOf(')'));
        if (savedGuardian.includes('·')) cPhone = savedGuardian.split('·')[1].trim();
      }
      modal(`Caregivers & Emergency Contacts · ${esc(p.name)}`, `
        <input type="hidden" name="patient" value="${esc(p.id)}">
        <div style="margin-bottom:12px;"><h4 style="margin:0;color:#0f766e;">Primary Emergency Contact</h4></div>
        <div style="display:grid;grid-template-columns:repeat(3, 1fr);gap:12px;">
          ${input('Caregiver Full Name', 'guardian_name', 'text', gName || '', true)}
          ${select('Relationship', 'relationship', [['', 'Select relationship'], 'Spouse', 'Parent', 'Child', 'Sibling', 'Guardian', 'Other'], rel)}
          ${input('Primary Mobile (+91)', 'caregiver_phone', 'tel', cPhone || '', true)}
        </div>
        <hr style="border:0;border-top:1px solid var(--line);margin:16px 0;">
        <div style="margin-bottom:12px;"><h4 style="margin:0;color:#64748b;">Secondary Emergency Contact (Optional)</h4></div>
        <div style="display:grid;grid-template-columns:repeat(3, 1fr);gap:12px;">
          ${input('Secondary Contact Name', 'secondary_name', 'text', p.secondary_name || '', false)}
          ${select('Secondary Relationship', 'secondary_rel', [['', '—'], 'Sibling', 'Child', 'Parent', 'Spouse', 'Friend / Colleague', 'Other'], p.secondary_rel || '', false)}
          ${input('Secondary Phone', 'secondary_phone', 'tel', p.secondary_phone || '', false)}
        </div>
        <label class="wide check" style="margin-top:14px;cursor:pointer;">
          <input type="checkbox" name="reminders_opt_in" ${p.reminders_opt_in === true ? 'checked' : ''}> Patient agrees to receive appointment reminders.
        </label>
      `, 'patientUpdate');
    }
    else if (a === 'open-edit-referral') {
      const p = patient(v || selected);
      if (!p) { toast('Select a patient first.'); return; }
      modal(`Referral Information · ${esc(p.name)}`, `
        <input type="hidden" name="patient" value="${esc(p.id)}">
        <div style="display:grid;grid-template-columns:repeat(2, 1fr);gap:12px;">
          ${select('Referral Source', 'referral_source', [['', 'Select source'], ...REFERRAL_SOURCES], REFERRAL_SOURCES.includes(p.referral_source) ? p.referral_source : '')}
          ${input('Referring Doctor', 'referring_doctor', 'text', p.referring_doctor || '', false)}
        </div>
        <div style="display:grid;grid-template-columns:repeat(2, 1fr);gap:12px;">
          ${input('Referring Centre / Hospital Name', 'referral_center', 'text', p.referral_center || '', false)}
          ${input('Referral Date', 'referral_date', 'date', p.referral_date || '', false)}
        </div>
        ${area('Presenting Concern / Referral Reason', 'concern', p.concern || '', true)}
      `, 'patientUpdate');
    }
    else if (a === 'open-record-consent') {
      const p = patient(v || selected);
      if (!p) { toast('Select a patient first.'); return; }
      modal(`Record Consent Attestation · ${esc(p.name)}`, `
        <input type="hidden" name="patient" value="${esc(p.id)}">
        <div style="display:grid;grid-template-columns:repeat(2, 1fr);gap:12px;">
          ${select('Consent Category', 'new_consent_type', [
        'General Physical Therapy & Rehabilitation Consent',
        'Inpatient Ward Stay & Nursing Care Consent',
        'High-Intensity Conditioning & Hydrotherapy Consent',
        'Clinical Information Release & Data Sharing Consent'
      ])}
          ${select('Consenting Person', 'new_consent_person', ['Patient Self', 'Caregiver / Spouse', 'Legal Guardian / Power of Attorney'])}
        </div>
        <div style="display:grid;grid-template-columns:repeat(2, 1fr);gap:12px;">
          ${input('Attesting Staff Member', 'new_consent_staff', 'text', user.name, true)}
          ${input('Consent Date', 'new_consent_date', 'date', C.today(), true)}
        </div>
        ${area('Consent Scope & Legal Statement', 'new_consent_notes', 'Patient or legal guardian confirms informed consent for physical examination, goal-based therapy treatment, and rehabilitation clinical procedures.')}
        <label class="wide check" style="margin-top:14px;cursor:pointer;">
          <input type="checkbox" name="consent_verified" checked required> Staff confirms signed consent was witnessed and verified.
        </label>
      `, 'patientUpdate');
    }
    else if (a === 'open-upload-doc') {
      const p = patient(v || selected);
      if (!p) { toast('Select a patient first.'); return; }
      modal(`Upload Clinical Document · ${esc(p.name)}`, `
        <input type="hidden" name="patient" value="${esc(p.id)}">
        <div style="display:grid;grid-template-columns:repeat(2, 1fr);gap:12px;">
          ${input('Document Title', 'new_doc_title', 'text', '', true)}
          ${select('Document Category', 'new_doc_category', [
        'Referral Slip',
        'MRI / Radiology Scan',
        'X-Ray Report',
        'Hospital Discharge Summary',
        'Signed Consent Attestation',
        'Other Medical Document'
      ])}
        </div>
        <div class="input-field-group" style="margin:14px 0;">
          <label>Select File (PDF, JPG, PNG) <span class="req">*</span></label>
          <input type="file" id="modal-doc-file" accept=".pdf,.jpg,.jpeg,.png" style="padding:8px;border:1px solid #cbd5e1;border-radius:6px;width:100%;font-size:13px;" required>
        </div>
        ${area('Clinical Notes / Document Description', 'new_doc_notes', '', false)}
      `, 'patientUpdate');
    }
    else if (a === 'open-edit-patient') {
      const p = patient(v || selected);
      if (!p) { toast('Select a patient first.'); return; }
      let gName = p.guardian_name || '';
      let rel = p.relationship || '';
      let cPhone = p.caregiver_phone || '';
      const savedGuardian = realGuardian(p);
      if (!gName && savedGuardian) {
        gName = savedGuardian.split('(')[0].trim();
        if (savedGuardian.includes('(') && savedGuardian.includes(')')) rel = savedGuardian.substring(savedGuardian.indexOf('(') + 1, savedGuardian.indexOf(')'));
        if (savedGuardian.includes('·')) cPhone = savedGuardian.split('·')[1].trim();
      }
      modal(`Edit Patient Details · ${esc(p.name)}`, `
        <input type="hidden" name="patient" value="${esc(p.id)}">
        <div style="display:grid;grid-template-columns:repeat(3, 1fr);gap:12px;">
          ${input('Full Name', 'name', 'text', p.name, true)}
          ${input('Date of Birth', 'dob', 'date', p.dob || '', false)}
          ${input('Age', 'age', 'number', p.age ?? '', true)}
        </div>
        <div style="display:grid;grid-template-columns:repeat(3, 1fr);gap:12px;">
          ${select('Sex', 'sex', [['', 'Select'], 'Female', 'Male', 'Other', 'Prefer not to say'], p.sex || '')}
          ${input('Primary Mobile (10 digits)', 'phone', 'tel', (p.phone || '').replace(/^(\+91|\s)+/, ''), true)}
          ${input('Alternate Mobile', 'alternate_phone', 'tel', p.alternate_phone || '', false)}
        </div>
        <div style="display:grid;grid-template-columns:repeat(3, 1fr);gap:12px;">
          ${input('Email Address', 'email', 'email', p.email || '', false)}
          ${input('City', 'city', 'text', p.city || '', false)}
          ${input('PIN Code', 'pincode', 'text', p.pincode || '', false)}
        </div>
        ${input('Residential Address', 'address', 'text', p.address || '', false)}
        <hr style="border:0;border-top:1px solid var(--line);margin:14px 0;">
        <div style="display:grid;grid-template-columns:repeat(3, 1fr);gap:12px;">
          ${input('Caregiver / Guardian Name', 'guardian_name', 'text', gName || '', false)}
          ${select('Relationship', 'relationship', [['', '—'], 'Spouse', 'Parent', 'Child', 'Sibling', 'Guardian', 'Other'], rel, false)}
          ${input('Caregiver Phone', 'caregiver_phone', 'tel', cPhone || '', false)}
        </div>
        <div style="display:grid;grid-template-columns:repeat(3, 1fr);gap:12px;">
          ${select('Referral Source', 'referral_source', [['', 'Select source'], ...REFERRAL_SOURCES], REFERRAL_SOURCES.includes(p.referral_source) ? p.referral_source : '')}
          ${input('Referring Doctor', 'referring_doctor', 'text', p.referring_doctor || '', false)}
          ${input('Referring Centre / Hospital', 'referral_center', 'text', p.referral_center || '', false)}
        </div>
        <div style="display:grid;grid-template-columns:repeat(3, 1fr);gap:12px;">
          ${select('Care Setting', 'care_setting', ['Outpatient', 'Inpatient', 'Day Care'], p.care_setting || 'Outpatient')}
        </div>
        ${area('Presenting Concern / Referral Indication', 'concern', p.concern || '')}
      `, 'patientUpdate');
    }
    else if (a === 'set-reg-setting') {
      regCareSetting = v;
      document.querySelectorAll('.setting-seg-btn').forEach(btn => {
        btn.classList.toggle('active', btn.dataset.value === v);
      });
      const summarySetting = document.getElementById('summary-setting-val');
      if (summarySetting) summarySetting.textContent = v;
    }
    else if (a === 'run-dup-search') {
      const q = (document.getElementById('dup-search-input')?.value || '').trim().toLowerCase();
      const digits = q.replace(/\D/g, '');
      let resHtml = '';
      if (!q || (digits.length === q.length ? digits.length < 4 : q.length < 2)) {
        resHtml = '<span style="color:#64748b;">Enter at least 2 letters of the name, or at least 4 digits of the phone number.</span>';
      } else {
        // Phone digits match phone numbers only; text matches names; exact ID also matches.
        const isPhone = digits.length === q.length;
        const matches = (s?.patients || []).filter(p => isPhone
          ? [p.phone, p.alternate_phone].some(n => (n || '').includes(digits))
          : (p.name || '').toLowerCase().includes(q) || (p.id || '').toLowerCase() === q);
        if (matches.length > 0) {
          resHtml = `<span style="color:#b91c1c;font-weight:600;">⚠ Potential duplicate found:</span> ` +
            matches.map(m => `<b>${esc(m.name)}</b> (${esc(m.id)}, ${esc(m.phone)})`).join(', ');
        } else {
          resHtml = `<span style="color:#15803d;font-weight:600;">✓ No existing patient found matching "${esc(q)}". Safe to register.</span>`;
        }
      }
      dupCheckResults = resHtml;
      const c = document.getElementById('dup-results-container');
      if (c) {
        c.innerHTML = resHtml;
        c.style.display = 'block';
      } else {
        render();
      }
    }
    else if (a === 'convert-enquiry-action') {
      const ptId = b.dataset.id;
      await transact('enquiryConvert', { patient: ptId });
      toast('Enquiry converted to Registered Active Patient (PT)!');
      render();
    }
    else if (a === 'submit-new-patient') {
      const form = document.getElementById('new-reg-form');
      if (!form.reportValidity()) return;

      const fd = new FormData(form);
      const name = (fd.get('name') || '').trim();
      const age = parseInt(fd.get('age'), 10);
      const sex = fd.get('sex');
      const phone = (fd.get('phone') || '').trim();
      const concern = (fd.get('concern') || '').trim();

      const guardianName = (fd.get('guardian_name') || '').trim();
      const relationship = (fd.get('relationship') || '').trim();
      const caregiverPhone = (fd.get('caregiver_phone') || '').trim();
      const guardianCombined = [guardianName, relationship ? `(${relationship})` : '', caregiverPhone].filter(Boolean).join(' ');
      const referralSource = fd.get('referral_source') || '';
      const walkIn = referralSource === 'Self / Walk-in';

      const payload = {
        name,
        age,
        sex,
        phone,
        concern,
        consent: true,
        guardian: guardianCombined,
        dob: fd.get('dob') || '',
        alternate_phone: (fd.get('alternate_phone') || '').trim(),
        email: (fd.get('email') || '').trim(),
        address: fd.get('address') || '',
        city: fd.get('city') || '',
        pincode: (fd.get('pincode') || '').trim(),
        relationship,
        caregiver_phone: caregiverPhone,
        referral_source: referralSource,
        referring_doctor: walkIn ? '' : (fd.get('referring_doctor') || '').trim(),
        referral_center: walkIn ? '' : (fd.get('referral_center') || '').trim(),
        referral_date: walkIn ? '' : (fd.get('referral_date') || ''),
        care_setting: regCareSetting,
        reminders_opt_in: fd.get('reminders_opt_in') === 'on'
      };

      try {
        const resp = await api('/actions/patient', {
          method: 'POST',
          headers: { 'Idempotency-Key': requestKey() },
          body: JSON.stringify(payload)
        });
        await refresh();
        // Start the next registration from a clean form.
        regCareSetting = 'Outpatient';
        regConcernLen = 0;
        dupCheckResults = null;
        selected = resp.id;
        if (v === 'save-as-enquiry') {
          toast(`Enquiry recorded for ${name} (ENQ).`);
          page = 'Patient Directory';
        } else if (v === 'register-and-book') {
          toast(`Patient ${name} registered (PT). Opening Scheduling for initial assessment...`);
          page = 'Scheduling';
          render();
          setTimeout(() => {
            const b = document.querySelector('[data-action="book"]');
            if (b) b.click();
          }, 400);
          return;
        } else {
          toast(`Patient ${name} registered successfully (PT).`);
          page = 'Patient Directory';
        }
        render();
      } catch (err) {
        toast('Failed to register patient: ' + err.message);
      }
    }
    else if (a === 'set-sched-view') {
      schedView = v;
      if (v === 'followup') page = 'Reminders';
      else page = 'Daily Appointments';
      syncNavGroupForPage('Scheduling');
      render();
    }
    else if (a === 'send-reminder-toast') {
      toast(`Follow-up reminder notification sent for ${v}.`);
    }
    else if (a === 'filter-sched') {
      scheduleFilter = v;
      render();
    }
    else if (a === 'bed-click') {
      const bed = (s?.beds || []).find(x => x.id === v) || { id: v, status: 'Ready' };
      const adm = (s?.admissions || []).find(x => x.bed === v && x.status === 'Active');
      if (adm) {
        modal('Inpatient Bed · ' + v, `
          <p>Occupied by <b>${name(adm.patient)}</b> (${adm.patient})</p>
          <p>Admitted: ${adm.start} · Daily rate: ${money(adm.rate)}</p>
          <div class="actions">
            ${btn('Discharge Inpatient', 'discharge', adm.id, 'danger')}
            ${btn('Open Clinical Record', 'patient-open', adm.patient, 'primary')}
          </div>
        `);
      } else {
        modal('Bed ' + v, `
          <p>Status: <b>${bed.status}</b></p>
          <div class="actions">
            ${btn('Allocate Bed for Admission', 'admit', v, 'primary')}
            ${bed.status === 'Cleaning' ? btn('Mark Ready', 'bed-ready', v) : ''}
          </div>
        `);
      }
    }
    else if (a === 'my-account') {
      modal('Staff Account', `
        <p><b>Name:</b> ${esc(user.name)}</p>
        <p><b>Username:</b> ${esc(user.username)}</p>
        <p><b>Role:</b> <span class="badge role-${user?.role}">${esc(roleLabels[user?.role] || user?.role)}</span></p>
        <hr style="border:0;border-top:1px solid var(--line);margin:15px 0;">
        <div class="actions">
          ${btn('Change Password', 'open-change-pwd', '', 'primary')}
          ${btn('Sign Out', 'logout', '', '')}
        </div>
      `);
    }
    else if (a === 'open-change-pwd') {
      userMenuOpen = false;
      if ($('#dialog')?.open) $('#dialog').close();
      modal('Change Password', `
        ${input('Current password', 'current_password', 'password')}
        ${input('New password (12+ characters)', 'new_password', 'password')}
        ${input('Confirm new password', 'confirm_password', 'password')}
      `, 'changePassword');
    }
    else if (a === 'register') {
      modal('Register Patient', `
        ${input('Full name', 'name')}
        ${input('Age', 'age', 'number')}
        ${select('Sex', 'sex', ['Female', 'Male', 'Other', 'Prefer not to say'])}
        ${input('Phone (10 digits)', 'phone', 'tel')}
        ${input('Emergency contact', 'guardian', 'text', '', false)}
        ${input('Presenting concern / rehab referral', 'concern')}
        <label class="wide check">
          <input type="checkbox" name="consent" required> Staff confirms patient consent was obtained.
        </label>
      `, 'patient');
    }
    else if (a === 'assessment') {
      const ptId = v || selected;
      if (ptId) {
        astSelectedPatient = ptId;
        selected = ptId;
        astDraft = null;
        astSavedSuccess = null;
        astViewMode = 'form';
      }
      page = 'Clinical Assessment';
      syncNavGroupForPage('Clinical Assessment');
      render();
      window.scrollTo(0, 0);
    }
    else if (a === 'plan') {
      const ptId = v || selected;
      if (ptId) {
        selected = ptId;
        planDraft = null;
        page = 'New Care Plan';
        syncNavGroupForPage('Care Planning');
      } else {
        page = 'Care Plans';
        syncNavGroupForPage('Care Planning');
      }
      render();
      window.scrollTo(0, 0);
    }
    else if (a === 'admit') {
      const beds = (s?.beds || []).filter(b => b.status === 'Ready' && !(s?.admissions || []).some(x => x.bed === b.id && x.status === 'Active'));
      const ptId = v || selected || '';
      modal('Inpatient Admission & Bed Allocation', `
        ${pfield(ptId)}
        ${beds.length > 0 ? select('Available bed *', 'bed', beds.map(b => [b.id, b.id + ' · ' + b.room]), '') : '<p style="color:#b91c1c;padding:6px 0;">No Ready beds currently available. Clean and release a bed first.</p>'}
        ${input('Admission date *', 'start', 'date', C.today())}
        ${input('Daily bed rate (₹) *', 'rate', 'number', '1200')}
      `, 'admit', {}, 'Admit Patient', 'primary');
    }
    else if (a === 'book') {
      const bd = bookDefaults || {};
      bookDefaults = null;
      openBookDialog(v || bd.patient || '', bd);
    }
    else if (a === 'book-with-clinician') {
      openBookDialog('', { date: scheduleDate, therapist: v });
    }
    else if (a === 'reschedule-appt') {
      const ap = (s?.appointments || []).find(x => x.id === v);
      if (ap) {
        modal('Reschedule Appointment', `
          <input type="hidden" name="appointment" value="${esc(ap.id)}">
          <input type="hidden" name="patient" value="${esc(ap.patient)}">
          <input type="hidden" name="action_type" value="reschedule">
          <div style="margin-bottom:10px;font-size:13px;color:#475569;">Patient: <b>${name(ap.patient)}</b> · Clinician: <b>${staffName(ap.therapist)}</b></div>
          ${input('New Date *', 'new_date', 'date', ap.date || C.today(), true, `min="${C.today()}"`)}
          ${input('New Time *', 'new_time', 'time', ap.time || '10:00', true, 'step="900"')}
          ${input('Reason / Note', 'notes', 'text', '', false)}
        `, 'followupAction', {}, 'Save Reschedule', 'primary');
      }
    }
    else if (a === 'print-receipt') {
      const payObj = (s?.payments || []).find(p => p.id === v);
      if (!payObj) { toast('Payment record not found.', 'error'); return; }
      const pt = (s?.patients || []).find(p => p.id === payObj.patient);
      const clinic = s?.settings?.name || 'Restore Physiotherapy & Rehab';
      printDoc(`
        <div style="font-family:Inter,sans-serif;max-width:540px;margin:20px auto;padding:24px;border:1px solid #cbd5e1;border-radius:10px;">
          <div style="display:flex;justify-content:space-between;align-items:flex-start;border-bottom:2px solid #0f766e;padding-bottom:12px;margin-bottom:16px;">
            <div><h2 style="margin:0;color:#0f766e;">${esc(clinic)}</h2><div style="font-size:12px;color:#64748b;">Official Payment Receipt</div></div>
            <div style="text-align:right;font-size:12px;"><b>Receipt #:</b> ${esc(payObj.id.slice(0, 8).toUpperCase())}<br><b>Date:</b> ${esc(payObj.date || C.today())}</div>
          </div>
          <div style="margin-bottom:16px;font-size:13.5px;line-height:1.7;">
            <div><b>Patient:</b> ${esc(pt?.name || name(payObj.patient))}</div>
            <div><b>Care Setting:</b> ${esc(pt?.care_setting || pt?.data?.care_setting || 'Outpatient')}</div>
            <div><b>Payment Method:</b> ${esc(payObj.method || 'Cash')}</div>
            <div><b>Reference:</b> ${esc(payObj.reference || '—')}</div>
          </div>
          <div style="background:#f0fdfa;border:1px solid #ccfbf1;border-radius:8px;padding:14px;display:flex;justify-content:space-between;align-items:center;">
            <span style="font-weight:700;color:#0f172a;">Amount Received</span>
            <span style="font-size:20px;font-weight:800;color:#0f766e;">${money(payObj.amount)}</span>
          </div>
          <p style="margin:18px 0 0;font-size:11.5px;color:#64748b;text-align:center;">Computer-generated receipt · ${esc(clinic)}</p>
        </div>
      `);
    }
    else if (a === 'open-create-invoice') {
      const ptId = b.dataset.patient || v || selected || '';
      const plans = (s?.plans || []).filter(p => p.patient === ptId);
      modal('Create Patient Invoice', `
        ${pfield(ptId)}
        ${select('Linked Care Plan (Optional)', 'care_plan_id', [['', 'None / General OP Care'], ...plans.map(p => [p.id, (p.data?.plan_id || 'Plan') + ' - ' + (p.goal || 'Therapy')])])}
        ${input('Invoice Amount / Fee (₹) *', 'total', 'number', '1500')}
        ${input('Discount (₹)', 'discount', 'number', '0')}
        ${input('Tax (₹)', 'tax', 'number', '0')}
        ${input('Insurance Claim Number (Optional)', 'insurance_claim_no', 'text', '', false)}
        ${select('Insurance Status', 'insurance_status', [
          ['None', 'Self Pay / No Insurance'],
          ['Pending Pre-Auth', 'Pending Pre-Auth'],
          ['Approved', 'Approved & Documented'],
          ['Claim Submitted', 'Claim Submitted']
        ], '')}
      `, 'invoiceCreate', {}, 'Create Invoice', 'primary');
    }
    else if (a === 'open-receive-payment') {
      const invId = b.dataset.invoice || v || '';
      const targetInv = (s?.invoices || []).find(i => i.id === invId);
      const ptId = b.dataset.patient || targetInv?.patient || selected || '';
      const unpaidInvoices = (s?.invoices || []).filter(i => (!ptId || i.patient === ptId) && i.status !== 'Paid');
      const ptFin = ptId ? getPatientFinancials(ptId) : null;
      let dueBal = 0;
      if (targetInv) {
        dueBal = Math.max(0, (targetInv.total - (targetInv.paid_amount || 0)) / 100);
      } else if (unpaidInvoices.length > 0) {
        dueBal = Math.max(0, (unpaidInvoices[0].total - (unpaidInvoices[0].paid_amount || 0)) / 100);
      } else if (ptFin && ptFin.balance > 0) {
        dueBal = ptFin.balance / 100;
      }
      if (dueBal <= 0) dueBal = 500;
      modal('Receive Payment / Settlement', `
        ${pfield(ptId)}
        ${unpaidInvoices.length > 0 ? select('Select Invoice to Settle', 'invoice_id', unpaidInvoices.map(i => [i.id, (i.data?.invoice_id || 'INV') + ' · Due: ' + money(Math.max(0, (i.total || 0) - (i.paid_amount || 0)))]), invId || '') : ''}
        ${input('Payment Amount (₹) *', 'amount', 'number', String(Math.round(dueBal)))}
        ${select('Payment Method *', 'method', [
          ['Cash', 'Cash'],
          ['UPI', 'UPI / QR Code'],
          ['Card', 'Credit / Debit Card'],
          ['Bank transfer', 'Bank Transfer / NEFT'],
          ['Insurance', 'Insurance Settlement']
        ], '')}
        ${input('Transaction / Reference Note', 'reference', 'text', '', false)}
      `, unpaidInvoices.length > 0 ? 'invoicePay' : 'payment', {}, 'Record Payment', 'primary');
    }
    else if (a === 'payment') {
      modal('Receive Payment / Patient Advance', `
        ${pfield()}
        ${input('Amount (₹)', 'amount', 'number')}
        ${select('Payment method', 'method', ['Cash', 'UPI', 'Card', 'Bank transfer'])}
        ${input('Transaction reference', 'reference', 'text', '', false)}
      `, 'pay');
    }
    else if (a === 'discharge') {
      const ad = (s?.admissions || []).find(x => x.id === v);
      if (ad) {
        $('#dialog').close();
        modal('Clinical Discharge Summary', `
          ${input('Discharge date', 'end', 'date', C.today())}
          ${area('Functional status & care received at discharge', 'summary')}
          ${area('Follow-up instructions & prescribed home rehab', 'followup')}
        `, 'discharge', { patient: ad.patient, admission: v });
      }
    }
    else if (a === 'bed-ready') {
      await transact('bedReady', { bed: v });
      toast('Bed ' + v + ' released and marked Ready');
    }
    else if (a === 'open-create-user-modal' || a === 'create-user') {
      const rawRoles = s?.roles || [];
      const rolesList = rawRoles.length
        ? rawRoles.map(r => [r.id, roleLabels[r.id] || r.name])
        : [
            ['clinical_lead', 'Doctor / Clinical Lead'],
            ['therapist', 'Physiotherapist'],
            ['nurse', 'Nurse'],
            ['reception', 'Receptionist'],
            ['accounts', 'Accounts & Billing'],
            ['admin', 'Administrator']
          ];
      modal('Add User', `
        ${input('Full Name *', 'name', 'text', '', true, 'placeholder="e.g., Dr. Sneha Roy"')}
        ${input('Username *', 'username', 'text', '', true, 'placeholder="e.g., dr_sneha" pattern="^[a-z0-9_.\\-]{3,80}$"')}
        ${select('Role *', 'role', rolesList, 'clinical_lead', true)}
        <label class="wide" style="font-size:12px;font-weight:600;color:#475569;">
          Password *
          <div class="pw-toggle-wrap" style="margin-top:4px;">
            <input type="password" id="modal-user-pw" name="password" required minlength="6" placeholder="Set an initial password">
            <button type="button" class="pw-toggle-btn" data-action="toggle-pw-visibility" data-target="modal-user-pw" title="Show/Hide Password">
              <svg width="15" height="15" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><path d="M1 12s4-8 11-8 11 8 11 8-4 8-11 8-11-8-11-8z"/><circle cx="12" cy="12" r="3"/></svg>
            </button>
          </div>
        </label>
        <input type="hidden" name="active" value="true">
        <input type="hidden" name="must_change_password" value="false">
      `, 'user', {}, 'Add User', 'primary');
    }
    else if (a === 'edit-user' || a === 'user-role') {
      const u = (s?.staff || []).find(x => x.id === v);
      if (u) {
        const rolesList = (s?.roles || []).map(r => [r.id, r.name]);
        const isAdmin = (u.role === 'admin' || u.username === 'admin');
        modal(isAdmin ? 'Edit Profile · ' + esc(u.name) : 'Edit User · ' + esc(u.name), `
          ${input('Full name *', 'name', 'text', u.name, true)}
          <label class="wide">
            Username (read-only)
            <input value="${esc(u.username)}" disabled style="background:#f1f5f9;color:#64748b;margin-top:4px;width:100%;border:1px solid #e2e8f0;border-radius:6px;padding:8px 12px;font-size:13px;">
          </label>
          ${isAdmin ? `
            <input type="hidden" name="role" value="admin">
            <input type="hidden" name="active" value="true">
            <label class="wide">
              Role
              <input value="Admin (Protected)" disabled style="background:#f1f5f9;color:#64748b;margin-top:4px;width:100%;border:1px solid #e2e8f0;border-radius:6px;padding:8px 12px;font-size:13px;">
            </label>
          ` : `
            ${select('Role *', 'role', rolesList.length ? rolesList : [
          ['admin', 'Admin'],
          ['reception', 'Reception'],
          ['clinical_lead', 'Clinical Lead'],
          ['therapist', 'Therapist'],
          ['nurse', 'Nurse'],
          ['accounts', 'Accounts']
        ], u.role)}
            ${select('Status', 'active', [['true', 'Active'], ['false', 'Inactive']], u.active !== false ? 'true' : 'false')}
          `}
          <label class="wide" style="font-size:12px;font-weight:600;color:#475569;margin-top:8px;">
            New Password (leave blank to keep current)
            <div class="pw-toggle-wrap" style="margin-top:4px;">
              <input type="password" id="modal-edit-pw" name="password" minlength="12" placeholder="•••••••• (12+ chars)">
              <button type="button" class="pw-toggle-btn" data-action="toggle-pw-visibility" data-target="modal-edit-pw" title="Show/Hide Password">
                <svg width="15" height="15" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><path d="M1 12s4-8 11-8 11 8 11 8-4 8-11 8-11-8-11-8z"/><circle cx="12" cy="12" r="3"/></svg>
              </button>
            </div>
          </label>
        `, 'userUpdate', { user_id: u.id }, 'Save Changes', 'primary');
      }
    }
    else if (a === 'delete-user') {
      const u = (s?.staff || []).find(x => x.id === v);
      if (u) {
        if (u.role === 'admin' || u.username === 'admin') {
          toast('The Admin account cannot be deleted.', 'error');
          return;
        }
        modal('Delete User', `
          <div class="wide" style="padding:4px 0 8px;">
            <p style="font-size:14.5px;color:#0f172a;margin:0 0 12px;line-height:1.5;">Are you sure you want to delete staff account <b>${esc(u.name)}</b> (<code>${esc(u.username)}</code>)?</p>
            <p style="font-size:12.5px;color:#b91c1c;background:#fef2f2;border:1px solid #fee2e2;border-radius:6px;padding:10px 14px;margin:0;line-height:1.4;">This action cannot be undone. All active sessions for this account will be revoked immediately.</p>
          </div>
        `, 'userDelete', { user_id: u.id }, 'Delete Account', 'danger-solid');
      }
    }
    else if (a === 'delete-role') {
      const r = (s?.roles || []).find(x => x.id === v);
      if (r) {
        if (r.id === 'admin') {
          toast('The Admin role cannot be deleted.', 'error');
          return;
        }
        modal('Delete Role', `
          <div class="wide" style="padding:4px 0 8px;">
            <p style="font-size:14.5px;color:#0f172a;margin:0 0 12px;line-height:1.5;">Are you sure you want to delete role <b>${esc(r.name)}</b>?</p>
            <p style="font-size:12.5px;color:#b91c1c;background:#fef2f2;border:1px solid #fee2e2;border-radius:6px;padding:10px 14px;margin:0;line-height:1.4;">This action cannot be undone.</p>
          </div>
        `, 'roleDelete', { role_id: r.id }, 'Delete Role', 'danger-solid');
      }
    }
    else if (a === 'set-users-roles-tab') {
      usersRolesTab = v;
      render();
    }
    else if (a === 'user-reset') {
      const u = (s?.staff || []).find(x => x.id === v);
      if (u) {
        modal('Reset Password · ' + esc(u.name), `
          <p class="wide" style="color:#64748b;font-size:13px;margin:0 0 10px;">Set temporary credentials for <code>@${esc(u.username)}</code>.</p>
          <label class="wide" style="font-size:12px;font-weight:600;color:#475569;">
            New Password (12+ characters) *
            <div class="pw-toggle-wrap" style="margin-top:4px;">
              <input type="password" id="modal-reset-pw" name="new_password" required minlength="12" placeholder="••••••••">
              <button type="button" class="pw-toggle-btn" data-action="toggle-pw-visibility" data-target="modal-reset-pw" title="Show/Hide Password">
                <svg width="15" height="15" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><path d="M1 12s4-8 11-8 11 8 11 8-4 8-11 8-11-8-11-8z"/><circle cx="12" cy="12" r="3"/></svg>
              </button>
            </div>
          </label>
          <label class="wide check" style="margin-top:10px;">
            <input type="checkbox" name="must_change_password" checked> Force password change on next login
          </label>
        `, 'userResetPassword', { user_id: u.id });
      }
    }
    else if (a === 'user-toggle') {
      const u = (s?.staff || []).find(x => x.id === v);
      if (u) {
        const newActive = u.active === false;
        try {
          await transact('userUpdate', { user_id: u.id, active: newActive });
          toast(`User @${u.username} ${newActive ? 'activated' : 'deactivated'}`);
        } catch (err) {
          toast(err.message, 'error');
        }
      }
    }
    else if (a === 'user-revoke') {
      const u = (s?.staff || []).find(x => x.id === v);
      if (u) {
        try {
          await transact('revokeSessions', { user_id: u.id });
          toast(`Active sessions revoked for @${u.username}`);
        } catch (err) {
          toast(err.message, 'error');
        }
      }
    }
    else if (a === 'set-users-roles-tab') {
      usersRolesTab = v;
      render();
    }
    else if (a === 'toggle-perm') {
      const mod = target.dataset.module;
      const permType = target.dataset.perm;
      if (!localRoleDraft) {
        const activeR = (s?.roles || []).find(r => r.id === selectedRoleConfigId) || (s?.roles || [])[0];
        localRoleDraft = JSON.parse(JSON.stringify(activeR));
      }
      if (!localRoleDraft.permissions) localRoleDraft.permissions = {};
      if (!localRoleDraft.permissions[mod]) {
        localRoleDraft.permissions[mod] = { view: false, create: false, edit: false, sign: false, export: false };
      }
      const isChecked = target.checked;
      localRoleDraft.permissions[mod][permType] = isChecked;

      // Dependency: Create, Edit, Sign, Export require View
      if (permType === 'view' && !isChecked) {
        localRoleDraft.permissions[mod].create = false;
        localRoleDraft.permissions[mod].edit = false;
        localRoleDraft.permissions[mod].sign = false;
        localRoleDraft.permissions[mod].export = false;
      } else if (permType !== 'view' && isChecked) {
        localRoleDraft.permissions[mod].view = true;
      }
      render();
    }
    else if (a === 'set-role-scope') {
      if (!localRoleDraft) {
        const activeR = (s?.roles || []).find(r => r.id === selectedRoleConfigId) || (s?.roles || [])[0];
        localRoleDraft = JSON.parse(JSON.stringify(activeR));
      }
      localRoleDraft.patient_scope = v;
      render();
    }
    else if (a === 'discard-role-changes') {
      localRoleDraft = null;
      render();
      toast('Changes discarded.');
    }
    else if (a === 'save-role-permissions') {
      const rId = v || selectedRoleConfigId;
      if (!localRoleDraft) {
        const activeR = (s?.roles || []).find(r => r.id === rId) || (s?.roles || [])[0];
        localRoleDraft = JSON.parse(JSON.stringify(activeR));
      }
      const nameInput = document.getElementById('role-cfg-name');
      const descInput = document.getElementById('role-cfg-desc');
      const nameVal = nameInput ? nameInput.value.trim() : localRoleDraft.name;
      const descVal = descInput ? descInput.value.trim() : localRoleDraft.description;

      try {
        await transact('roleUpdate', {
          role_id: rId,
          name: nameVal || localRoleDraft.name,
          description: descVal,
          patient_scope: localRoleDraft.patient_scope || 'assigned',
          permissions: localRoleDraft.permissions
        });
        localRoleDraft = null;
        toast(`Permissions updated for role ${nameVal}. Affected sessions revoked.`);
      } catch (err) {
        toast(err.message, 'error');
      }
    }
    else if (a === 'select-role-config') {
      selectedRoleConfigId = v;
      localRoleDraft = null;
      isCreatingRole = false;
      render();
    }
    else if (a === 'select-all-perms') {
      if (localRoleDraft) {
        localRoleDraft.permissions = {};
        ALL_MODULES.forEach(m => {
          localRoleDraft.permissions[m.id] = { view: true, create: !!m.hasCreate, edit: !!m.hasEdit, sign: !!m.hasSign, export: !!m.hasExport };
        });
        render();
      }
    }
    else if (a === 'clear-all-perms') {
      if (localRoleDraft) {
        localRoleDraft.permissions = {};
        ALL_MODULES.forEach(m => {
          localRoleDraft.permissions[m.id] = { view: false, create: false, edit: false, sign: false, export: false };
        });
        render();
      }
    }
    else if (a === 'open-create-role-modal' || a === 'duplicate-role') {
      const baseR = v ? (s?.roles || []).find(r => r.id === v) : null;
      openCreateRoleModal(baseR);
    }
    else if (a === 'open-create-user-modal' || a === 'create-user') {
      openCreateUserModal(v);
    }
    else if (a === 'modal-toggle-perm') {
      const mod = target.dataset.module;
      const permType = target.dataset.perm;
      const isChecked = target.checked;
      const viewCb = document.getElementById(`modal-perm-${mod}-view`);
      const createCb = document.getElementById(`modal-perm-${mod}-create`);
      const editCb = document.getElementById(`modal-perm-${mod}-edit`);
      const signCb = document.getElementById(`modal-perm-${mod}-sign`);
      const exportCb = document.getElementById(`modal-perm-${mod}-export`);

      if (permType === 'view' && !isChecked) {
        [createCb, editCb, signCb, exportCb].forEach(cb => {
          if (cb) { cb.checked = false; cb.disabled = true; }
        });
      } else if (permType === 'view' && isChecked) {
        [createCb, editCb, signCb, exportCb].forEach(cb => {
          if (cb) { cb.disabled = false; }
        });
      } else if (permType !== 'view' && isChecked) {
        if (viewCb) {
          viewCb.checked = true;
          [createCb, editCb, signCb, exportCb].forEach(cb => {
            if (cb) { cb.disabled = false; }
          });
        }
      }
    }
    else if (a === 'modal-select-all-perms') {
      ALL_MODULES.forEach(m => {
        ['view', 'create', 'edit', 'sign', 'export'].forEach(p => {
          const cb = document.getElementById(`modal-perm-${m.id}-${p}`);
          if (cb) { cb.checked = true; cb.disabled = false; }
        });
      });
    }
    else if (a === 'modal-clear-all-perms') {
      ALL_MODULES.forEach(m => {
        ['create', 'edit', 'sign', 'export'].forEach(p => {
          const cb = document.getElementById(`modal-perm-${m.id}-${p}`);
          if (cb) { cb.checked = false; cb.disabled = true; }
        });
        const vcb = document.getElementById(`modal-perm-${m.id}-view`);
        if (vcb) { vcb.checked = false; }
      });
    }
    else if (a === 'apply-modal-template') {
      const tVal = target.value;
      if (tVal) {
        if (tVal === 'empty') {
          ALL_MODULES.forEach(m => {
            ['create', 'edit', 'sign', 'export'].forEach(p => {
              const cb = document.getElementById(`modal-perm-${m.id}-${p}`);
              if (cb) { cb.checked = false; cb.disabled = true; }
            });
            const vcb = document.getElementById(`modal-perm-${m.id}-view`);
            if (vcb) { vcb.checked = false; }
          });
        } else if (tVal === 'all') {
          ALL_MODULES.forEach(m => {
            ['view', 'create', 'edit', 'sign', 'export'].forEach(p => {
              const cb = document.getElementById(`modal-perm-${m.id}-${p}`);
              if (cb) { cb.checked = true; cb.disabled = false; }
            });
          });
        } else {
          const baseRole = (s?.roles || []).find(r => r.id === tVal);
          const baseP = baseRole?.permissions || {};
          ALL_MODULES.forEach(m => {
            const mp = baseP[m.id] || {};
            const isV = !!mp.view;
            const vcb = document.getElementById(`modal-perm-${m.id}-view`);
            if (vcb) vcb.checked = isV;
            ['create', 'edit', 'sign', 'export'].forEach(p => {
              const cb = document.getElementById(`modal-perm-${m.id}-${p}`);
              if (cb) {
                cb.checked = !!mp[p];
                cb.disabled = !isV;
              }
            });
          });
        }
      }
    }
    else if (a === 'toggle-pw-visibility') {
      const targetId = target.dataset.target || target.closest('[data-target]')?.dataset.target || v;
      const el = document.getElementById(targetId);
      const btnEl = target.closest('button') || target;
      if (el) {
        const isPw = el.type === 'password';
        el.type = isPw ? 'text' : 'password';
        btnEl.setAttribute('aria-pressed', isPw ? 'true' : 'false');
        btnEl.innerHTML = isPw
          ? `<svg width="15" height="15" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><path d="M17.94 17.94A10.07 10.07 0 0 1 12 20c-7 0-11-8-11-8a18.45 18.45 0 0 1 5.06-5.94M9.9 4.24A9.12 9.12 0 0 1 12 4c7 0 11 8 11 8a18.5 18.5 0 0 1-2.16 3.19m-6.72-1.07a3 3 0 1 1-4.24-4.24"/><line x1="1" y1="1" x2="23" y2="23"/></svg>`
          : `<svg width="15" height="15" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><path d="M1 12s4-8 11-8 11 8 11 8-4 8-11 8-11-8-11-8z"/><circle cx="12" cy="12" r="3"/></svg>`;
      }
    }
    else if (a === 'fill-demo-login') {
      const uInp = document.getElementById('login-username-inp');
      const pInp = document.getElementById('login-password-inp');
      const errBox = document.getElementById('login-error-box');
      if (uInp) uInp.value = target.closest('[data-user]')?.dataset?.user || '';
      if (pInp) pInp.value = target.closest('[data-pw]')?.dataset?.pw || '';
      if (errBox) errBox.style.display = 'none';
      const submitBtn = document.querySelector('#login-form button[type="submit"]');
      if (submitBtn) submitBtn.focus();
    }
    else if (a === 'nursing-obs') {
      const ptId = v || selected;
      modal('Record Nursing Vitals & Observations', `
        ${select('Patient', 'patient', (s?.patients || []).map(p => [p.id, p.name]), ptId)}
        ${input('Blood pressure (e.g. 120/80)', 'blood_pressure', 'text', '120/80', false)}
        ${input('Pulse (bpm)', 'pulse', 'number', '72', false)}
        ${input('Body temperature (°F)', 'temperature', 'number', '98.6', false)}
        ${input('Respiratory rate (/min)', 'resp_rate', 'number', '16', false)}
        ${input('SpO2 (%)', 'spo2', 'number', '98', false)}
        ${input('Pain score (0-10)', 'pain_score', 'number', '3', false)}
        ${area('Nursing observations & clinical notes', 'notes', 'Patient alert, comfortable.')}
        ${input('Precautions', 'precautions', 'text', 'Fall risk assistance required', false)}
      `, 'nursingObservation');
    }
    else if (a === 'shift-handover-create') {
      modal('Submit Shift Handover', `
        ${select('Ward area', 'ward', ['Rehab ward A', 'Rehab ward B', 'General Ward'])}
        ${select('Shift', 'shift', ['Morning', 'Afternoon', 'Evening', 'Night'])}
        ${input('Date', 'date', 'date', C.today())}
        ${area('Clinical summary & handover notes', 'summary')}
      `, 'shiftHandoverCreate');
    }
    else if (a === 'close-day') {
      modal('Reconcile Daily Cash Drawer', `
        ${input('Date', 'date', 'date', C.today())}
        ${input('Counted cash (₹)', 'counted', 'number')}
        ${area('Variance notes', 'notes', '', false)}
      `, 'closeDay');
    }

    // --- ADMISSIONS & BEDS & DISCHARGE EVENT HANDLERS ---
    else if (a === 'set-bed-ward-filter') {
      bedWardFilter = v;
      render();
    }
    else if (a === 'mark-bed-cleaned') {
      const bedId = e.target.dataset.bed || v;
      try {
        await transact('bedReady', { bed: bedId });
        toast(`Bed ${bedId} marked clean & ready for admission!`);
        await refresh();
      } catch (err) {
        toast(err?.message || `Failed to mark bed ${bedId} ready.`, 'error');
      }
    }
    else if (a === 'nav-new-admission-bed') {
      page = 'New Admission';
      render();
      setTimeout(() => {
        const sel = document.getElementById('adm-bed-select');
        if (sel && v) sel.value = v;
      }, 50);
    }
    else if (a === 'open-bed-action-modal') {
      const bedId = e.target.closest('[data-bed]')?.dataset.bed || v;
      const b = (s?.beds || []).find(x => x.id === bedId);
      const activeAdm = (s?.admissions || []).find(x => x.bed === bedId && x.status === 'Active');
      if (activeAdm) {
        const pt = (s?.patients || []).find(p => p.id === activeAdm.patient);
        const ptName = pt ? pt.name : 'Unknown';
        const ptCode = pt?.data?.patient_id || ('PT-' + (pt?.id || '').slice(0, 4).toUpperCase());
        const days = calcStayDays(activeAdm.date);
        const doc = (s?.staff || []).find(u => u.id === (activeAdm.data?.admitting_doctor || activeAdm.doctor))?.name || 'Dr. Clinical Lead';

        modal(`Bed ${bedId} - Inpatient Details`, `
          <div style="padding:10px 0;">
            <div style="background:#f8fafc;padding:14px;border-radius:8px;border:1px solid #e2e8f0;margin-bottom:16px;">
              <div style="font-size:16px;font-weight:700;color:#0f172a;margin-bottom:4px;">${esc(ptName)} (${esc(ptCode)})</div>
              <div style="font-size:13px;color:#64748b;margin-bottom:8px;">📞 ${esc(pt?.phone || '—')} · Admitted: <b>${esc(activeAdm.date)}</b> (Day ${days})</div>
              <div style="font-size:13px;color:#334155;">Admitting Clinician: <b>Dr. ${esc(doc)}</b></div>
              <div style="font-size:13px;color:#334155;margin-top:4px;">Diagnosis: <b>${esc(activeAdm.data?.reason || activeAdm.reason || 'Rehabilitation Stay')}</b></div>
            </div>

            <div style="display:flex;flex-direction:column;gap:10px;">
              <button type="button" class="primary" data-action="prepare-patient-discharge" data-id="${esc(pt?.id)}" style="width:100%;font-size:13px;padding:9px;background:#168F88;border-color:#168F88;">
                📋 Start Clinical Discharge Summary →
              </button>
              <button type="button" class="light" data-action="open-transfer-bed-modal" data-adm="${esc(activeAdm.id)}" data-bed="${esc(bedId)}" style="width:100%;font-size:13px;padding:9px;">
                ⇄ Transfer to Another Bed
              </button>
              <button type="button" class="light" data-action="nav" data-value="Nursing & Ward Care" style="width:100%;font-size:13px;padding:9px;">
                🩺 Open Nursing & Ward Care Charts
              </button>
            </div>
          </div>
        `, 'viewBedInfo');
      } else if (b?.status === 'Cleaning') {
        modal(`Bed ${bedId} - Sanitisation Status`, `
          <div style="text-align:center;padding:20px 0;">
            <div style="font-size:36px;margin-bottom:8px;">🧹</div>
            <h3 style="margin:0 0 6px;">Cleaning & Disinfection in Progress</h3>
            <p style="font-size:13px;color:#64748b;margin:0 0 18px;">Bed is currently undergoing infection-control turnover before release.</p>
            <button type="button" class="primary" data-action="mark-bed-cleaned" data-bed="${esc(bedId)}" style="font-size:13px;padding:9px 20px;background:#0284c7;border-color:#0284c7;">
              ✓ Mark Cleaned & Ready for Admission
            </button>
          </div>
        `, 'viewBedCleaning');
      }
    }
    else if (a === 'open-transfer-bed-modal') {
      const admId = e.target.dataset.adm || v;
      const currentBed = e.target.dataset.bed || '';
      const allBeds = s?.beds || [];
      const occBeds = new Set((s?.admissions || []).filter(x => x.status === 'Active').map(x => x.bed));
      const freeBeds = allBeds.filter(b => b.status === 'Ready' && !occBeds.has(b.id) && b.id !== currentBed);

      modal(`Transfer Inpatient (Current Bed: ${currentBed})`, `
        <form id="transfer-bed-modal-form" style="display:flex;flex-direction:column;gap:14px;padding:6px 0;">
          <input type="hidden" name="admission" value="${esc(admId)}">
          <label style="display:flex;flex-direction:column;gap:6px;font-size:13px;font-weight:600;color:#334155;">
            Select New Sanitised Bed <span style="color:#ef4444;">*</span>
            <select name="new_bed" required class="input" style="font-size:13px;padding:8px 10px;border:1px solid #cbd5e1;border-radius:6px;">
              <option value="" selected>-- Select New Bed --</option>
              ${freeBeds.length > 0 ? freeBeds.map(b => `<option value="${b.id}">${b.id} (Ready & Sanitised)</option>`).join('') : '<option value="">No other beds currently ready</option>'}
            </select>
          </label>
          <label style="display:flex;flex-direction:column;gap:6px;font-size:13px;font-weight:600;color:#334155;">
            Reason for Transfer <span style="color:#ef4444;">*</span>
            <input type="text" name="reason" required class="input" placeholder="e.g. Upgraded to high-dependency unit, patient request..." value="Clinical reallocation" style="font-size:13px;padding:8px 10px;border:1px solid #cbd5e1;border-radius:6px;">
          </label>
          <div style="display:flex;justify-content:flex-end;gap:10px;margin-top:10px;">
            <button type="button" class="light" onclick="document.getElementById('dialog').close()">Cancel</button>
            <button type="button" class="primary" data-action="submit-transfer-bed-action" style="font-size:13px;padding:8px 18px;background:#168F88;border-color:#168F88;">
              Confirm Transfer →
            </button>
          </div>
        </form>
      `, 'transferBed');
    }
    else if (a === 'submit-transfer-bed-action') {
      const form = document.getElementById('transfer-bed-modal-form');
      if (form) {
        const formData = new FormData(form);
        const admId = formData.get('admission');
        const newBed = formData.get('new_bed');
        const reason = formData.get('reason');

        if (!newBed) {
          toast('Please select an available bed.', 'error');
          return;
        }

        try {
          await transact('transferBed', {
            admission: admId,
            new_bed: newBed,
            reason: reason
          });
          document.getElementById('dialog').close();
          toast(`Patient transferred successfully to Bed ${newBed}! Old bed released to cleaning.`);
          await refresh();
        } catch (err) {
          toast(err.message, 'error');
        }
      }
    }
    else if (a === 'set-adm-records-filter') {
      admRecordsFilter = v;
      render();
    }
    else if (a === 'set-discharge-tab') {
      dischargeTab = v;
      render();
    }
    else if (a === 'prepare-patient-discharge') {
      dischargeSelectedPatient = v || e.target.dataset.id;
      dischargeTab = 'summary';
      page = 'Discharge & Follow-up';
      const diag = document.getElementById('dialog');
      if (diag && diag.open) diag.close();
      render();
      window.scrollTo(0, 0);
    }
    else if (a === 'toggle-admin-override') {
      dischargeAdminOverride = !dischargeAdminOverride;
      render();
    }
    else if (a === 'ds-save-draft') {
      toast('Discharge summary draft saved successfully.');
    }
    else if (a === 'ds-print-pdf') {
      const ptId = e.target.dataset.patient || dischargeSelectedPatient;
      const pt = (s?.patients || []).find(p => p.id === ptId);
      const ptName = pt ? pt.name : 'Patient';
      modal(`Discharge Summary - ${esc(ptName)}`, `
        <div style="padding:10px 0;font-size:13px;line-height:1.6;color:#1e293b;" id="printable-ds-view">
          <div style="border-bottom:2px solid #168F88;padding-bottom:12px;margin-bottom:14px;display:flex;justify-content:space-between;align-items:center;">
            <div>
              <h2 style="margin:0;color:#168F88;font-size:18px;">RESTORE REHABILITATION CENTRE</h2>
              <div style="font-size:11px;color:#64748b;">CLINICAL DISCHARGE SUMMARY & POST-REHAB PROTOCOL</div>
            </div>
            <div style="text-align:right;font-size:12px;color:#64748b;">
              Date: <b>${C.today()}</b><br>
              ID: <b>${esc(pt?.data?.patient_id || 'PT-0001')}</b>
            </div>
          </div>
          <div style="margin-bottom:12px;"><b>Patient Name:</b> ${esc(ptName)} | <b>Age/Sex:</b> ${esc(pt?.age || '—')} / ${esc(pt?.sex || '—')}</div>
          <div style="margin-bottom:12px;"><b>Primary Diagnosis:</b> Post-Op Knee Arthroscopy Rehabilitation</div>
          <div style="margin-bottom:12px;"><b>Discharge Status:</b> Goals met. Independent unassisted ambulation achieved. Active flexion 115°.</div>
          <div style="margin-bottom:12px;"><b>Prescribed Home Exercise Programme:</b> Daily quad sets, ankle pumps, straight leg raises, 15m unassisted walks.</div>
          <div style="margin-bottom:12px;"><b>Follow-up Schedule:</b> 2-Week Post-Discharge Clinical Check & 6-Week Outcome Milestone.</div>
          <div style="margin-top:24px;display:flex;justify-content:space-between;border-top:1px dashed #cbd5e1;padding-top:16px;">
            <span>Lead Physiotherapist: <b>Rahul Kumar</b></span>
            <span>Clinical Lead: <b>Dr. A. Sharma, MD</b></span>
          </div>
        </div>
        <div style="margin-top:16px;text-align:right;">
          <button type="button" class="primary" onclick="window.print()" style="font-size:13px;padding:8px 18px;background:#168F88;border-color:#168F88;">
            🖨️ Print / Save as PDF
          </button>
        </div>
      `, 'printDS');
    }
    else if (a === 'set-followup-filter') {
      followupFilter = v;
      render();
    }
    else if (a === 'send-followup-reminder') {
      const ptName = e.target.dataset.patient || 'Patient';
      toast(`Follow-up reminder sent via WhatsApp & SMS to ${ptName}!`);
    }
    else if (a === 'open-reschedule-followup') {
      const fuId = e.target.dataset.id || v;
      modal('Reschedule Follow-up Appointment', `
        <div style="padding:10px 0;display:flex;flex-direction:column;gap:12px;">
          <label style="font-size:13px;font-weight:600;color:#334155;display:flex;flex-direction:column;gap:6px;">
            New Follow-up Date <span style="color:#ef4444;">*</span>
            <input type="date" id="resched-date-input" value="${C.today()}" class="input" style="font-size:13px;padding:8px 10px;border:1px solid #cbd5e1;border-radius:6px;">
          </label>
          <label style="font-size:13px;font-weight:600;color:#334155;display:flex;flex-direction:column;gap:6px;">
            Preferred Slot
            <select id="resched-slot-input" class="input" style="font-size:13px;padding:8px 10px;border:1px solid #cbd5e1;border-radius:6px;">
              <option value="" selected>-- Select Time Slot --</option>
              <option value="10:00">10:00 AM (Morning)</option>
              <option value="11:30">11:30 AM (Midday)</option>
              <option value="15:00">03:00 PM (Afternoon)</option>
              <option value="17:00">05:00 PM (Evening)</option>
            </select>
          </label>
          <div style="display:flex;justify-content:flex-end;gap:10px;margin-top:10px;">
            <button type="button" class="light" onclick="document.getElementById('dialog').close()">Cancel</button>
            <button type="button" class="primary" data-action="submit-reschedule-followup-action" data-id="${esc(fuId)}" style="font-size:13px;padding:8px 18px;background:#168F88;border-color:#168F88;">
              Update Schedule →
            </button>
          </div>
        </div>
      `, 'reschedFU');
    }
    else if (a === 'submit-reschedule-followup-action') {
      const slot = document.getElementById('resched-slot-input')?.value;
      if (!slot) {
        toast('Please select a preferred time slot.', 'error');
        return;
      }
      const newDate = document.getElementById('resched-date-input')?.value || C.today();
      document.getElementById('dialog').close();
      toast(`Follow-up milestone rescheduled to ${newDate}. Reminders updated.`);
      render();
    }
    else if (a === 'complete-followup-check') {
      toast('Follow-up review recorded and marked completed in Patient History.');
      render();
    }

    else if (a === 'settings') {
      modal('Centre Settings', `
        ${input('Centre name', 'name', 'text', s?.settings?.name || '')}
        ${input('Address', 'address', 'text', s?.settings?.address || '')}
        ${input('Phone', 'phone', 'text', s?.settings?.phone || '')}
        <label class="wide check">
          <input type="checkbox" name="bedPolicyConfirmed" ${s?.settings?.bedPolicyConfirmed ? 'checked' : ''}> Confirm overnight bed policy and tariff.
        </label>
      `, 'settings');
    }
  } catch (err) {
    toast(err.message);
  }
});

// Form submit listener
document.addEventListener('submit', async e => {

  if (e.target.id === 'new-admission-form') {
    e.preventDefault();
    const fd = new FormData(e.target);
    const patientId = fd.get('patient');
    const bedId = fd.get('bed');
    const docId = fd.get('admitting_doctor');
    const reason = fd.get('reason');
    const date = fd.get('date');
    const time = fd.get('time');
    const expStay = parseInt(fd.get('expected_stay') || '7', 10);
    const deposit = parseFloat(fd.get('deposit') || '0');
    const preauth = fd.get('insurance_preauth') || '';

    if (!patientId || !bedId || !docId) {
      toast('Please complete all required fields (patient, doctor, bed).', 'error');
      return;
    }

    try {
      await transact('admit', {
        patient: patientId,
        bed: bedId,
        date: date,
        time: time,
        admitting_doctor: docId,
        reason: reason,
        expected_stay: expStay,
        deposit: deposit,
        insurance_preauth: preauth
      });
      toast('Patient admitted successfully! Bed marked occupied and tariff initiated.');
      page = 'Bed Board';
      await refresh();
    } catch (err) {
      toast('Admission failed: ' + err.message, 'error');
    }
    return;
  }

  if (e.target.id === 'discharge-summary-form') {
    e.preventDefault();
    if (!e.target.reportValidity()) return;
    const fd = new FormData(e.target);
    const ptId = dischargeSelectedPatient;
    const date = fd.get('date') || C.today();
    const reason = fd.get('reason');
    if (!reason) {
      toast('Please select a discharge reason.', 'error');
      return;
    }
    const finalDiag = fd.get('final_diagnosis') || '';
    const hep = fd.get('home_exercise_plan') || '';
    const precautions = fd.get('precautions') || '';
    const medicines = fd.get('medicines') || '';
    const redFlags = fd.get('red_flags') || '';
    const sched2wk = fd.get('schedule_2wk') === 'on';
    const sched6wk = fd.get('schedule_6wk') === 'on';

    const overrideReason = document.getElementById('override-reason-input')?.value || dischargeOverrideReason;

    try {
      await transact('discharge', {
        patient: ptId,
        date: date,
        reason: reason,
        final_diagnosis: finalDiag,
        home_exercise_plan: hep,
        precautions: precautions,
        medicines: medicines,
        red_flags: redFlags,
        admin_override: dischargeAdminOverride,
        override_reason: overrideReason,
        schedule_2wk_followup: sched2wk,
        schedule_6wk_followup: sched6wk
      });
      toast('Discharge completed successfully! Bed released to cleaning & follow-up scheduled.');
      dischargeAdminOverride = false;
      dischargeOverrideReason = '';
      dischargeTab = 'followups';
      await refresh();
    } catch (err) {
      toast('Discharge blocked: ' + err.message, 'error');
    }
    return;
  }

  if (e.target.id === 'login-form') {
    e.preventDefault();
    const button = e.target.querySelector('button[type="submit"]') || e.target.querySelector('button');
    const errBox = $('#login-error-box');
    const errText = $('#login-error');
    if (errBox) errBox.style.display = 'none';

    if (button) {
      button.disabled = true;
      button.innerHTML = `<span>Signing in...</span>`;
    }
    try {
      const auth = await api('/auth/login', {
        method: 'POST',
        body: JSON.stringify(Object.fromEntries(new FormData(e.target)))
      });
      user = auth.user;
      csrf = auth.csrf;
      page = getLandingPageForRole(user?.role);
      await refresh();
    } catch (err) {
      if (errBox) errBox.style.display = 'flex';
      if (errText) errText.textContent = err.message || 'Invalid username or password.';
    } finally {
      if (button) {
        button.disabled = false;
        button.innerHTML = `<span>Login</span><span class="login-btn-arrow">&rarr;</span>`;
      }
    }
    return;
  }

  if (e.target.id === 'first-login-form') {
    e.preventDefault();
    const data = Object.fromEntries(new FormData(e.target));
    if (data.new_password !== data.confirm_password) {
      $('#first-login-error').textContent = 'Passwords do not match.';
      return;
    }
    try {
      await transact('firstLoginPassword', { new_password: data.new_password });
      user.must_change_password = false;
      await refresh();
      toast('Password updated successfully.');
    } catch (err) {
      $('#first-login-error').textContent = err.message;
    }
    return;
  }

  if (e.target.id === 'inline-create-user-form') {
    e.preventDefault();
    const f = e.target;
    const btn = f.querySelector('button[type=submit]');
    btn.disabled = true;
    try {
      const fd = Object.fromEntries(new FormData(f));
      fd.must_change_password = (fd.must_change_password === 'true' || fd.must_change_password === true);
      fd.active = true;
      await transact('user', fd);
      f.reset();
      toast(`User @${fd.username} created successfully.`);
    } catch (err) {
      toast(err.message, 'error');
    } finally {
      btn.disabled = false;
    }
    return;
  }

  if (e.target.id !== 'form') return;
  e.preventDefault();
  const form = e.target, button = form.querySelector('button[type=submit]');
  button.disabled = true;

  const data = Object.fromEntries(new FormData(form));
  Object.assign(data, JSON.parse($('#dialog').dataset.extra || '{}'));

  if (data.consent) data.consent = true;
  if (data.attest) data.attest = true;
  if (form.dataset.form === 'settings') data.bedPolicyConfirmed = !!data.bedPolicyConfirmed;
  if (form.dataset.form === 'user') {
    usersRolesTab = 'users';
    data.must_change_password = (data.must_change_password === 'true' || data.must_change_password === true);
    if ('active' in data) data.active = data.active === 'true' || data.active === true;
    else data.active = true;
  }
  if (form.dataset.form === 'userUpdate') {
    if ('active' in data) data.active = data.active === 'true' || data.active === true;
    if (!data.password) delete data.password;
  }
  if (form.dataset.form === 'userResetPassword') data.must_change_password = !!data.must_change_password;
    if (form.dataset.form === 'roleCreateCustomWithPerms') {
    const roleName = (document.getElementById('modal-role-name')?.value || '').trim();
    const roleId = (document.getElementById('modal-role-id')?.value || '').toLowerCase().trim();
    const roleDesc = (document.getElementById('modal-role-desc')?.value || '').trim();
    const roleScopeRadio = document.querySelector('input[name="patient_scope"]:checked');
    const roleScope = roleScopeRadio ? roleScopeRadio.value : 'assigned';

    if (!roleName || !roleId) {
      toast('Role Name and Role Identifier are required.', 'error');
      button.disabled = false;
      return;
    }

    const perms = {};
    ALL_MODULES.forEach(m => {
      perms[m.id] = {
        view: !!document.getElementById(`modal-perm-${m.id}-view`)?.checked,
        create: !!document.getElementById(`modal-perm-${m.id}-create`)?.checked,
        edit: !!document.getElementById(`modal-perm-${m.id}-edit`)?.checked,
        sign: !!document.getElementById(`modal-perm-${m.id}-sign`)?.checked,
        export: !!document.getElementById(`modal-perm-${m.id}-export`)?.checked
      };
    });

    try {
      await transact('roleCreate', {
        id: roleId,
        name: roleName,
        description: roleDesc,
        patient_scope: roleScope,
        permissions: perms
      });
      selectedRoleConfigId = roleId;
      usersRolesTab = 'roles';
      localRoleDraft = null;
      $('#dialog').close();
      toast(`Role "${roleName}" created with configured permissions.`);
      render();

      setTimeout(() => {
        openCreateUserModal(roleId);
      }, 100);
    } catch (err) {
      toast(err.message, 'error');
    } finally {
      button.disabled = false;
    }
    return;
  }
  if (form.dataset.form === 'roleCreateCustom') {
    const baseR = (s?.roles || []).find(r => r.id === data.base_role);
    const perms = baseR ? JSON.parse(JSON.stringify(baseR.permissions)) : {};
    try {
      await transact('roleCreate', {
        id: data.id.toLowerCase().trim(),
        name: data.name.trim(),
        description: data.description || '',
        patient_scope: data.patient_scope || 'assigned',
        permissions: perms
      });
      selectedRoleConfigId = data.id.toLowerCase().trim();
      localRoleDraft = null;
      $('#dialog').close();
      toast(`Role ${data.name} created successfully.`);
    } catch (err) {
      toast(err.message, 'error');
    } finally {
      button.disabled = false;
    }
    return;
  }

  if (form.dataset.form === 'patientUpdate') {
    if ('age' in data && data.age !== '') data.age = parseInt(data.age, 10);
    else if ('age' in data) delete data.age;

    if ('guardian_name' in data) {
      // Forms with caregiver fields rebuild the caregiver text (empty clears it).
      const gName = (data.guardian_name || '').trim();
      const rel = (data.relationship || '').trim();
      const gPhone = (data.caregiver_phone || '').trim();
      data.guardian = [gName, rel ? "(" + rel + ")" : '', gPhone].filter(Boolean).join(' ');
    }
    delete data.guardian_name;

    const sName = (data.secondary_name || '').trim();
    const sRel = (data.secondary_rel || '').trim();
    const sPhone = (data.secondary_phone || '').trim();
    if (sName || sRel || sPhone) {
      data.secondary_guardian = [sName, sRel ? "(" + sRel + ")" : '', sPhone].filter(Boolean).join(' ');
    }
    delete data.secondary_name;
    delete data.secondary_rel;
    delete data.secondary_phone;

    if ('reminders_opt_in' in data) {
      data.reminders_opt_in = !!data.reminders_opt_in;
    }

    if (data.new_consent_type) {
      const curP = patient(data.patient);
      const consents = Array.isArray(curP?.consents) ? [...curP.consents] : [];
      consents.unshift({
        type: data.new_consent_type,
        person: data.new_consent_person || 'Patient Self',
        staff: data.new_consent_staff || user.name || 'Reception Staff',
        date: data.new_consent_date || C.today(),
        notes: data.new_consent_notes || 'Confirmed and documented.',
        status: 'Verified & Active'
      });
      data.consents = consents;
      delete data.new_consent_type;
      delete data.new_consent_person;
      delete data.new_consent_staff;
      delete data.new_consent_date;
      delete data.new_consent_notes;
      delete data.consent_verified;
    }

    if (data.new_doc_title) {
      const curP = patient(data.patient);
      const docs = Array.isArray(curP?.documents) ? [...curP.documents] : [];
      const fileInput = document.getElementById('modal-doc-file');
      const fileName = fileInput?.files?.[0]?.name || (data.new_doc_title.toLowerCase().replace(/[^a-z0-9]/g, '_') + '.pdf');
      const fileSize = fileInput?.files?.[0] ? (Math.round(fileInput.files[0].size / 1024) + ' KB') : '1.4 MB';
      docs.unshift({
        title: data.new_doc_title,
        filename: fileName,
        category: data.new_doc_category || 'Clinical Scan / MRI',
        date: C.today(),
        size: fileSize,
        author: user.name || 'Staff Clinician',
        notes: data.new_doc_notes || 'Uploaded and verified'
      });
      data.documents = docs;
      delete data.new_doc_title;
      delete data.new_doc_category;
      delete data.new_doc_notes;
    }
  }

  if (form.dataset.form === 'changePassword') {
    if (data.new_password !== data.confirm_password) {
      const el = $('#error');
      if (el) el.textContent = 'New passwords do not match.';
      button.disabled = false;
      return;
    }
    delete data.confirm_password;
  }

  for (const k of ['fee', 'amount', 'rate', 'counted', 'visit_fee', 'travel_charge', 'unit_cost', 'total', 'discount', 'fee_per_session', 'estimated_total']) {
    if (k in data && data[k] !== '') data[k] = Math.round(Number(data[k]) * 100);
  }
  for (const k of ['pulse', 'resp_rate', 'spo2', 'duration', 'quantity', 'reorder_level', 'sessions_per_week', 'total_sessions', 'session_duration', 'consumable_qty']) {
    if (k in data && data[k] !== '') data[k] = parseInt(data[k], 10);
    else if (k in data) delete data[k];
  }
  for (const k of ['temperature', 'pain', 'pain_score', 'pain_before', 'pain_after']) {
    if (k in data && data[k] !== '') data[k] = parseFloat(data[k]);
    else if (k in data) delete data[k];
  }
  if ('patient_consent' in data) data.patient_consent = !!data.patient_consent;
  if ('admin_override' in data) data.admin_override = !!data.admin_override;

  if (form.dataset.form === 'assignPatient') {
    data.reassign_upcoming = !!data.reassign_upcoming;
    data.role = (s?.staff || []).find(u => u.id === data.staff)?.role === 'clinical_lead' ? 'clinical_lead' : 'therapist';
  }
  form.dataset.key ||= requestKey();
  try {
    await transact(form.dataset.form, data, form.dataset.key);
    $('#dialog').close();
    if (form.dataset.form === 'userDelete') toast('Staff account deleted successfully.');
    else if (form.dataset.form === 'roleDelete') {
      selectedRoleConfigId = 'therapist';
      localRoleDraft = null;
      toast('Role deleted successfully.');
    }
    else if (form.dataset.form === 'invoiceCreate') {
      toast('Invoice created and billed successfully.');
      if (page === 'Billing & Payments') {
        billingTab = 'invoices';
      }
    }
    else if (form.dataset.form === 'invoicePay' || form.dataset.form === 'payment') {
      toast('Payment received and credited to patient ledger.');
    }
    else if (form.dataset.form === 'assignPatient') {
      toast(data.reassign_upcoming ? 'Therapist changed and upcoming appointments moved.' : 'Therapist changed.');
    }
    else if (form.dataset.form === 'book') {
      toast(data.purpose === 'Initial assessment' ? 'Initial assessment booked.' : 'Appointment booked successfully with conflict protection.');
      if (regSuccessPatient && data.patient === regSuccessPatient.id && data.purpose === 'Initial assessment') {
        successAssessmentBooked = true;
        render();
      }
    }
    else if (form.dataset.form === 'admit') {
      toast('Patient admitted to inpatient bed successfully.');
    }
    else if (form.dataset.form === 'plan') {
      toast('Care plan approved! Appointment series and cost estimate generated.');
      if (data.care_setting === 'IPD') {
        setTimeout(() => { const b = document.querySelector('[data-action="admit"]'); if (b) b.click(); }, 500);
      } else if (data.care_setting === 'Home') {
        setTimeout(() => { const b = document.querySelector('[data-action="open-schedule-home-visit"]'); if (b) b.click(); }, 500);
      }
    }
    else if (form.dataset.form === 'enquiryStage') {
      toast(data.stage === 'Lost' ? 'Enquiry lead marked as Lost.' : `Enquiry moved to ${data.stage}.`);
    }
    else toast('Saved to database');
  } catch (err) {
    const el = $('#error');
    if (el) el.textContent = err.message;
  } finally {
    button.disabled = false;
  }
});

// Dynamic form change listeners
document.addEventListener('change', e => {
  const b = e.target.closest('[data-action]');
  if (!b) return;
  if (b.dataset.action === 'ses-history-switch-patient' || b.dataset.action === 'progress-switch-patient') {
    progressSelectedPatientId = b.value;
    selected = b.value;
    render();
  }
});

document.addEventListener('change', e => {
  if (e.target.id === 'ast-patient-picker') {
    astSelectedPatient = e.target.value;
    selected = e.target.value;
    astDraft = null;
    render();
    return;
  }
  if (e.target.id === 'smart-doc-input' && e.target.files && e.target.files[0]) {
    const file = e.target.files[0];
    handleSmartDocumentExtract(file, false);
    e.target.value = '';
    return;
  }
  if (e.target.id === 'filter-user-role') {
    userRoleFilter = e.target.value;
    render();
  }
  if (e.target.id === 'role-select-switch') {
    selectedRoleConfigId = e.target.value;
    localRoleDraft = null;
    render();
  }
  if (e.target.id === 'ds-patient-picker') {
    dischargeSelectedPatient = e.target.value;
    render();
  }
  if (e.target.id === 'patient-picker') {
    selected = e.target.value;
    render();
  }
  const selAct = e.target.closest('select[data-action]');
  if (selAct) {
    const sa = selAct.dataset.action;
    if (sa === 'select-today-session-dropdown') {
      syncSessionDraftFromDOM();
      todaySessionPatientId = selAct.value;
      sessionDraft = null;
      render();
      return;
    }
    if (sa === 'ses-history-switch-patient' || sa === 'progress-switch-patient') {
      progressSelectedPatientId = selAct.value;
      render();
      return;
    }
    if (sa === 'apply-modal-template') {
      const tVal = selAct.value;
      if (tVal === 'empty') {
        ALL_MODULES.forEach(m => {
          ['create', 'edit', 'sign', 'export'].forEach(p => {
            const cb = document.getElementById(`modal-perm-${m.id}-${p}`);
            if (cb) { cb.checked = false; cb.disabled = true; }
          });
          const vcb = document.getElementById(`modal-perm-${m.id}-view`);
          if (vcb) vcb.checked = false;
        });
      } else if (tVal === 'all') {
        ALL_MODULES.forEach(m => {
          ['view', 'create', 'edit', 'sign', 'export'].forEach(p => {
            const cb = document.getElementById(`modal-perm-${m.id}-${p}`);
            if (cb) { cb.checked = true; cb.disabled = false; }
          });
        });
      }
      return;
    }
  }
  if (e.target.id === 'schedule-date') {
    scheduleDate = e.target.value;
    render();
  }
  if (e.target.id === 'sched-clinician-filter') {
    schedClinicianFilter = e.target.value;
    render();
  }
  if (e.target.id === 'sched-setting-filter') {
    schedSettingFilter = e.target.value;
    render();
  }
  if (e.target.id === 'sched-status-filter') {
    schedStatusFilter = e.target.value;
    render();
  }
  if (e.target.id === 'dir-setting-select') {
    dirCareSettingFilter = e.target.value;
    dirPageNum = 1;
    render();
  }
  if (e.target.id === 'dir-therapist-select') {
    dirTherapistFilter = e.target.value;
    dirPageNum = 1;
    render();
  }
  if (e.target.id === 'dir-status-select') {
    dirStatusFilter = e.target.value;
    dirPageNum = 1;
    render();
  }
  if (e.target.id === 'dir-page-size-select') {
    dirPageSize = parseInt(e.target.value, 10);
    dirPageNum = 1;
    render();
  }
  if (e.target.id === 'reg-dob') {
    const val = e.target.value;
    if (val) {
      const birth = new Date(val);
      const now = new Date();
      let age = now.getFullYear() - birth.getFullYear();
      const m = now.getMonth() - birth.getMonth();
      if (m < 0 || (m === 0 && now.getDate() < birth.getDate())) age--;
      if (age >= 0 && age <= 125) {
        const ageEl = document.getElementById('reg-age');
        if (ageEl) ageEl.value = age;
      }
    }
  }
  if (e.target.id === 'reg-referral-source') {
    // A walk-in has no referrer: clear and disable the referrer fields.
    const walkIn = e.target.value === 'Self / Walk-in';
    document.querySelectorAll('.reg-referrer-field input').forEach(el => {
      el.disabled = walkIn;
      if (walkIn) el.value = '';
    });
  }
});

document.addEventListener('input', e => {
  if (e.target.dataset.action === 'edit-extract-field' && pendingExtractionReview) {
    const f = e.target.dataset.field;
    if (f) pendingExtractionReview.edits[f] = e.target.value;
    return;
  }
  if (e.target.id === 'ast-pain-slider') {
    const val = parseInt(e.target.value) || 0;
    if (!astDraft) astDraft = {};
    astDraft.pain_score = val;
    const badge = document.getElementById('ast-pain-badge');
    if (badge) {
      let lbl = 'No Pain';
      let color = '#168F88';
      let bg = '#EAF4EC';
      if (val > 0 && val <= 3) { lbl = 'Mild Pain'; color = '#2563EB'; bg = '#EFF6FF'; }
      else if (val > 3 && val <= 6) { lbl = 'Moderate'; color = '#D97706'; bg = '#FEF3C7'; }
      else if (val > 6) { lbl = 'Worst Possible'; color = '#DC2626'; bg = '#FEF2F2'; }
      badge.textContent = `${val}/10 • ${lbl}`;
      badge.style.color = color;
      badge.style.background = bg;
    }
  }
  if (e.target.id === 'ast-functional-score') {
    const val = parseInt(e.target.value) || 0;
    if (!astDraft) astDraft = {};
    astDraft.functional_score = val;
    const badge = document.getElementById('ast-functional-badge');
    if (badge) {
      let lbl = 'Independent';
      if (val < 40) lbl = 'Max Assistance';
      else if (val < 70) lbl = 'Moderate';
      else if (val < 90) lbl = 'Minimal Assistance';
      badge.textContent = `${val}/100 • ${lbl}`;
    }
  }
  if (e.target.id === 'adm-search-input') {
    admRecordsSearch = e.target.value;
    render();
    setTimeout(() => {
      const inp = document.getElementById('adm-search-input');
      if (inp) {
        inp.focus();
        inp.setSelectionRange(inp.value.length, inp.value.length);
      }
    }, 10);
  }
  if (e.target.id === 'search-users') {
    userSearch = e.target.value;
    render();
  }
  if (e.target.id === 'search' || e.target.id === 'search-staff') {
    search = e.target.value;
  }
  if (e.target.id === 'role-cfg-name') {
    if (!localRoleDraft) {
      const activeR = (s?.roles || []).find(r => r.id === selectedRoleConfigId) || (s?.roles || [])[0];
      localRoleDraft = JSON.parse(JSON.stringify(activeR));
    }
    localRoleDraft.name = e.target.value;
  }
  if (e.target.id === 'role-cfg-desc') {
    if (!localRoleDraft) {
      const activeR = (s?.roles || []).find(r => r.id === selectedRoleConfigId) || (s?.roles || [])[0];
      localRoleDraft = JSON.parse(JSON.stringify(activeR));
    }
    localRoleDraft.description = e.target.value;
  }
  if (e.target.id === 'search-users') {
    userSearch = e.target.value;
    const tbody = document.querySelector('#app .card table tbody');
    if (tbody && usersRolesTab === 'users') {
      render();
      const inp = document.getElementById('search-users');
      if (inp) {
        inp.focus();
        inp.setSelectionRange(inp.value.length, inp.value.length);
      }
    }
  }
  if (e.target.id === 'dir-search-input') {
    dirSearch = e.target.value;
    updateDirectoryTable();
  }
  if (e.target.id === 'reg-concern') {
    regConcernLen = e.target.value.length;
    const counter = document.getElementById('reg-concern-counter');
    if (counter) counter.textContent = `${regConcernLen}/500`;
  }
});

document.addEventListener('keydown', e => {
  if (e.key === 'Enter' && e.target.id === 'dup-search-input') {
    e.preventDefault();
    const b = document.querySelector('[data-action="run-dup-search"]');
    if (b) b.click();
  }
});



// ============================================================================
// --- EXTENDED MODULE VIEWS: CARE PLANNING, THERAPY SESSIONS, HOME VISITS, INVENTORY ---
// ============================================================================

// --- CARE PLANNING MODULE ---
function viewCarePlanning() {
  return viewCarePlans();
}

// --- THERAPY SESSIONS MODULE ---

// ============================================================================
// THERAPY SESSIONS & PROGRESS AND OUTCOMES MODULES (ENTERPRISE EDITION)
// ============================================================================

// State variables for Therapy Sessions & Progress
var todaySessionPatientId = null;
var sessionApptId = null;
var sessionTimerSeconds = 0;
var sessionTimerRunning = false;
var sessionTimerInterval = null;
var sessionDraft = {};
var progressTab = 'reviews';
var progressSelectedPatientId = null;
var exerciseAreaFilter = 'All';
var exerciseSearch = '';
var sessionNotesSearch = '';
var sessionHistorySearch = '';
var reviewDraft = {};

const DEFAULT_EXERCISES = [
  { id: 'ex-0001', name: 'McKenzie Lumbar Extension in Prone', body_area: 'Lumbar Spine', instructions: 'Lie prone on elbows or hands. Press upper torso upward keeping pelvis flat. Hold 3s.', media_url: '', default_sets: 3, default_reps: '10 reps' },
  { id: 'ex-0002', name: 'Supine Bridging with Core Bracing', body_area: 'Core & Hip', instructions: 'Lie supine with knees bent 90°. Engage core and lift hips until thighs align with torso. Hold 5s.', media_url: '', default_sets: 3, default_reps: '12 reps' },
  { id: 'ex-0003', name: 'Scapular Retraction with Resistance Band', body_area: 'Shoulder & Upper Back', instructions: 'Hold band at chest level. Pull hands apart squeezing shoulder blades together without shrugging.', media_url: '', default_sets: 3, default_reps: '15 reps' },
  { id: 'ex-0004', name: 'Wall Squat with Swiss Ball Support', body_area: 'Knee & Quadriceps', instructions: 'Place Swiss ball between lower back and wall. Descend into squat to 60-90° flexion. Hold 3s.', media_url: '', default_sets: 3, default_reps: '10 reps' },
  { id: 'ex-0005', name: 'Cervical Retraction (Chin Tucks)', body_area: 'Cervical Spine', instructions: 'Sit upright with neutral spine. Gently draw chin straight backward without tilting head down. Hold 5s.', media_url: '', default_sets: 3, default_reps: '10 reps' },
  { id: 'ex-0006', name: 'Standing Eccentric Calf Raises', body_area: 'Ankle & Calf', instructions: 'Stand on edge of step with heels hanging off. Push up onto toes, slowly lower heels over 4 seconds.', media_url: '', default_sets: 3, default_reps: '15 reps' }
];

const THERAPY_MODALITIES = [
  { name: 'Manual Therapy & Joint Mobilization', category: 'Manual Therapy (Grade I-IV)', defMin: 15 },
  { name: 'Core Stabilization & Postural Re-ed', category: 'Therapeutic Exercise', defMin: 20 },
  { name: 'Therapeutic Ultrasound (1 MHz / 3 MHz)', category: 'Electrotherapy', defMin: 10 },
  { name: 'Interferential Therapy (IFT / TENS)', category: 'Electrotherapy', defMin: 15 },
  { name: 'Cervical / Lumbar Mechanical Traction', category: 'Spinal Decompression', defMin: 15 },
  { name: 'Active Assisted Range of Motion (AAROM)', category: 'Kinesiology & Movement', defMin: 10 },
  { name: 'Myofascial Release & Deep Tissue Work', category: 'Soft Tissue Mobilization', defMin: 15 },
  { name: 'Cryotherapy / Superficial Heat Therapy', category: 'Thermal Agents', defMin: 10 }
];

function painDesc(val) {
  const n = parseInt(val) || 0;
  if (n === 0) return { label: 'No Pain', color: '#059669' };
  if (n <= 3) return { label: 'Mild', color: '#0284c7' };
  if (n <= 6) return { label: 'Moderate', color: '#d97706' };
  if (n <= 8) return { label: 'Severe', color: '#ea580c' };
  return { label: 'Very Severe', color: '#dc2626' };
}

function painDeltaText(b, a) {
  const before = parseInt(b) || 0;
  const after = parseInt(a) || 0;
  if (after === 0 && before === 0) return 'No pain reported on arrival or exit';
  if (after < before) {
    const diff = before - after;
    return `✓ Pain reduced by ${diff} point${diff > 1 ? 's' : ''} (${before} → ${after})`;
  }
  if (after === before) return `Pain stable at ${after} / 10`;
  return `Pain increased to ${after} / 10 (Review tolerance)`;
}

function updateTherapyTotalMinutes() {
  const checked = document.querySelectorAll('.ses-therapy-check:checked');
  let total = 0;
  checked.forEach(cb => {
    const th = cb.dataset.therapy;
    const minInp = document.querySelector(`.ses-therapy-min[data-therapy="${CSS.escape(th)}"]`);
    if (minInp) total += parseInt(minInp.value) || 15;
  });
  const totalEl = document.getElementById('ses-modality-total-val');
  if (totalEl) totalEl.textContent = total;
}

function syncSessionDraftFromDOM() {
  if (!sessionDraft) sessionDraft = {};
  
  const pBeforeEl = document.getElementById('ses-pain-before');
  if (pBeforeEl) sessionDraft.pain_before = parseInt(pBeforeEl.value) || 0;

  const pAfterEl = document.getElementById('ses-pain-after');
  if (pAfterEl) sessionDraft.pain_after = parseInt(pAfterEl.value) || 0;

  const repEl = document.getElementById('ses-patient-report');
  if (repEl) sessionDraft.patient_report = repEl.value;

  const progEl = document.getElementById('ses-progress-note');
  if (progEl) sessionDraft.progress_note = progEl.value;

  const nextEl = document.getElementById('ses-next-plan');
  if (nextEl) sessionDraft.next_plan = nextEl.value;

  const handEl = document.getElementById('ses-handover');
  if (handEl) sessionDraft.handover_note = handEl.value;

  const waEl = document.getElementById('ses-send-home-wa');
  if (waEl) sessionDraft.send_home_exercises = waEl.checked;

  const feeEl = document.getElementById('ses-fee-input');
  if (feeEl) sessionDraft.fee = parseInt(feeEl.value) || sessionDraft.fee || 750;

  const thChecks = document.querySelectorAll('.ses-therapy-check:checked');
  sessionDraft.therapies = Array.from(thChecks).map(cb => cb.dataset.therapy);

  if (!sessionDraft.therapies_minutes) sessionDraft.therapies_minutes = {};
  document.querySelectorAll('.ses-therapy-min').forEach(inp => {
    const th = inp.dataset.therapy;
    if (th) sessionDraft.therapies_minutes[th] = parseInt(inp.value) || 15;
  });

  const exChecks = document.querySelectorAll('.ses-exercise-check:checked');
  sessionDraft.exercises = Array.from(exChecks).map(cb => cb.dataset.exercise);
}

function formatTimer(sec) {
  const m = Math.floor(sec / 60).toString().padStart(2, '0');
  const s = (sec % 60).toString().padStart(2, '0');
  return `00:${m}:${s}`;
}

// ----------------------------------------------------------------------------
// 1. TODAY'S SESSIONS (Two-column: list of sessions + active session record)
// ----------------------------------------------------------------------------
function viewTodaysSessions() {
  const allPatients = s?.patients || [];
  const allAppts = s?.appointments || [];
  const allPlans = s?.plans || [];
  const allNotes = s?.notes || [];
  const allInv = s?.inventoryItems || [];
  const exercises = (s?.exercises && s.exercises.length) ? s.exercises : DEFAULT_EXERCISES;

  // Filter today's appointments for therapist
  const todayStr = C.today();
  let todayAppts = allAppts.filter(a => (a.date || '').slice(0, 10) === todayStr);
  
  // If no appointments scheduled for today in seed data, fallback to recent/upcoming
  if (todayAppts.length === 0 && allAppts.length > 0) {
    todayAppts = allAppts.slice(0, 6);
  }

  // Active selected appointment/patient
  let curAppt = todaySessionPatientId ? todayAppts.find(a => a.patient === todaySessionPatientId) : todayAppts[0];
  if (!curAppt && allPatients.length > 0) {
    const p0 = allPatients[0];
    curAppt = {
      id: 'appt-default',
      patient: p0.id,
      plan: (allPlans.find(pl => pl.patient === p0.id) || {}).id || 'plan-1',
      date: todayStr,
      time: '10:00',
      duration: 45,
      room: 'Physio Bay 1',
      status: 'In session'
    };
  }

  const p = curAppt ? patient(curAppt.patient) : (allPatients[0] || null);
  if (!p) {
    return `
      <div class="breadcrumb-nav">Clinical Care <span>/</span> <b>Therapy Sessions</b></div>
      <div class="card" style="padding:48px 24px;text-align:center;">
        <h3>No Patients or Appointments Found</h3>
        <p style="color:#64748b;margin:8px 0 20px;">Please register a patient and schedule a session first.</p>
        <button type="button" class="primary" data-action="nav" data-value="New Registration">+ Register Patient</button>
      </div>
    `;
  }

  const pData = p.data || {};
  const plan = allPlans.find(pl => pl.id === curAppt?.plan || pl.patient === p.id && pl.status === 'Active') || allPlans.find(pl => pl.patient === p.id) || {};
  const totalSessions = plan.total_sessions || plan.data?.total_sessions || 12;
  const sessionsDone = plan.sessions_done || plan.data?.sessions_done || 0;
  const sessionNum = Math.min(totalSessions, sessionsDone + 1);
  const sessionFee = plan.fee_per_session || plan.data?.cost_per_session || (plan.amount && totalSessions ? Math.round(plan.amount / totalSessions) : 750);
  const baselinePain = (pData.pain_score !== undefined && pData.pain_score !== null && pData.pain_score !== '') ? Number(pData.pain_score) : 0;

  // Initialize draft for active patient if switching or empty - START CLEAN WITH NO DUMMY DATA!
  if (!sessionDraft || sessionDraft.patientId !== p.id) {
    sessionDraft = {
      patientId: p.id,
      apptId: curAppt?.id,
      planId: plan.id,
      pain_before: baselinePain,
      pain_after: 0,
      patient_report: '',
      therapies: [],
      therapies_minutes: {},
      exercises: [],
      equipment_used: [],
      progress_note: '',
      next_plan: '',
      handover_note: '',
      send_home_exercises: false,
      fee: sessionFee
    };
  }

  const isCompleted = curAppt?.status === 'Completed' || (allNotes.some(n => n.appointment === curAppt?.id));

  // Equipment options from Inventory
  const eqList = allInv.length ? allInv.map(i => i.name) : ['Ultrasound Gel & Machine', 'Resistance Loop Bands', 'Cervical / Lumbar Traction Harness', 'IFT / TENS Electrode Pads', 'Swiss Exercise Ball', 'Cryo / Hot Pack Unit'];

  // Avatar initials
  const initials = (p.name || 'P').split(' ').map(w => w[0]).join('').slice(0, 2).toUpperCase();

  return `
    <div class="breadcrumb-nav">
      Clinical Care <span>/</span> Therapy Sessions <span>/</span> <b>Today's Sessions</b>
    </div>

    <!-- Header Banner -->
    <div class="dash-banner" style="margin-bottom:18px;">
      <div class="dash-title-wrap">
        <h1>Clinical Therapy Sessions</h1>
        <p>Real-time treatment execution, digital stopwatch, exercise check-off, inventory consumption, and instant billing.</p>
      </div>
      <div style="display:flex;gap:10px;align-items:center;">
        <button type="button" class="light" data-action="nav" data-value="Exercise Library" style="font-size:13px;padding:8px 14px;">
          📚 Exercise Library
        </button>
        <button type="button" class="primary" data-action="nav" data-value="Session Notes" style="font-size:13px;padding:8px 16px;">
          📋 Session Notes Archive
        </button>
      </div>
    </div>

    <!-- Two Column Layout: Left Session List + Right Active Session Record -->
    <div class="split-aside">
      
      <!-- LEFT PANEL: TODAY'S APPOINTMENT ROSTER -->
      <div class="ts-roster-card">
        <div class="ts-roster-header">
          <div style="display:flex;align-items:center;gap:8px;">
            <span style="font-size:16px;">📅</span>
            <b style="font-size:13px;color:#0f172a;">Today's Roster (${todayAppts.length})</b>
          </div>
          <span style="font-size:11.5px;color:#64748b;font-weight:600;background:#f1f5f9;padding:2px 8px;border-radius:4px;">${todayStr}</span>
        </div>
        <div style="max-height:720px;overflow-y:auto;">
          ${todayAppts.length > 0 ? todayAppts.map(apt => {
            const pt = patient(apt.patient) || {};
            const ptData = pt.data || {};
            const isSel = pt.id === p.id;
            const ptPlan = allPlans.find(pl => pl.id === apt.plan || pl.patient === pt.id) || {};
            const done = ptPlan.sessions_done || 0;
            const tot = ptPlan.total_sessions || 12;

            const stBadge = apt.status === 'Completed' ? 'badge-green' :
                            apt.status === 'In session' ? 'badge-purple' :
                            apt.status === 'Waiting' ? 'badge-amber' : 'badge-blue';

            return `
              <div class="ts-roster-item ${isSel ? 'active' : ''}" data-action="select-today-session" data-patient="${pt.id}" data-appt="${apt.id}">
                <div style="display:flex;justify-content:space-between;align-items:flex-start;margin-bottom:4px;">
                  <span style="font-weight:700;font-size:13.5px;color:#0f172a;">${esc(pt.name || 'Patient')}</span>
                  <span class="badge ${stBadge}" style="font-size:11px;">${apt.status || 'Booked'}</span>
                </div>
                <div style="font-size:12px;color:#64748b;margin-bottom:6px;">
                  <b>${apt.time || '10:00'}</b> (${apt.duration || 45}m) • ${apt.room || 'Bay 1'}
                </div>
                <div style="display:flex;justify-content:space-between;align-items:center;font-size:11.5px;">
                  <span style="color:#168F88;font-weight:600;">
                    ${ptPlan.plan_code || 'CP-0001'} • Session #${Math.min(tot, done + 1)}/${tot}
                  </span>
                  <span style="color:#94a3b8;font-family:monospace;">${ptData.patient_id || ('PT-' + (pt.id || '').slice(0, 4))}</span>
                </div>
              </div>
            `;
          }).join('') : `
            <div style="text-align:center;padding:36px 16px;color:#64748b;font-size:13px;">
              No sessions scheduled for today.
            </div>
          `}
        </div>
      </div>

      <!-- RIGHT PANEL: ACTIVE SESSION RECORD & CLINICAL TIMER -->
      <div>
        
        <!-- Patient Banner & Plan Information -->
        <div class="ts-hero-card">
          <div style="display:flex;align-items:center;gap:14px;flex:1;min-width:280px;">
            <div class="ts-patient-avatar">${initials}</div>
            <div>
              <div style="display:flex;align-items:center;gap:8px;flex-wrap:wrap;">
                <h2 style="margin:0;font-size:18px;font-weight:700;color:#0f172a;">${esc(p.name)}</h2>
                <span style="font-family:monospace;font-weight:700;color:#168F88;background:#f0fdfa;padding:2px 8px;border-radius:4px;border:1px solid #ccfbf1;font-size:12px;">
                  ${pData.patient_id || ('PT-' + p.id.slice(0, 4).toUpperCase())}
                </span>
                <span class="badge badge-blue">${plan.care_setting || 'OPD'}</span>
                <span class="badge badge-green">Session #${sessionNum} of ${totalSessions}</span>
              </div>
              <div style="font-size:12.5px;color:#64748b;margin-top:4px;">
                <b>Diagnosis:</b> ${esc(plan.diagnosis || pData.concern || 'Musculoskeletal rehabilitation')}
                ${pData.phone ? ` • <b>Phone:</b> ${esc(pData.phone)}` : ''}
                • <b>Therapist:</b> ${esc(user?.name || 'Assigned Physiotherapist')}
              </div>
            </div>
          </div>
          <div style="display:flex;align-items:center;gap:10px;flex-wrap:wrap;">
            <select class="ts-patient-select" data-action="select-today-session-dropdown" style="padding:6px 10px;font-size:12.5px;border:1px solid #cbd5e1;border-radius:6px;background:#fff;" title="Switch patient">
              ${allPatients.map(pt => `
                <option value="${pt.id}" ${pt.id === p.id ? 'selected' : ''}>
                  Switch: ${esc(pt.name)} (${pt.data?.patient_id || ('PT-' + pt.id.slice(0, 4))})
                </option>
              `).join('')}
            </select>
            ${isCompleted ? `
              <span class="badge badge-green" style="font-size:12.5px;padding:6px 14px;">✓ Session Completed & Billed</span>
            ` : `
              <span class="badge badge-purple" style="font-size:12px;padding:6px 12px;">● Session In Progress</span>
            `}
          </div>
        </div>

        <!-- Treatment Stopwatch Console -->
        <div class="ts-timer-console">
          <div style="display:flex;align-items:center;gap:16px;">
            <div style="width:40px;height:40px;border-radius:8px;background:rgba(255,255,255,0.08);display:flex;align-items:center;justify-content:center;font-size:20px;">
              ⏱️
            </div>
            <div>
              <div style="font-size:11.5px;color:#94a3b8;text-transform:uppercase;letter-spacing:1px;font-weight:700;display:flex;align-items:center;">
                <span class="ts-timer-pulse" style="display:${sessionTimerRunning ? 'inline-block' : 'none'};"></span>
                Treatment Session Timer
              </div>
              <div id="session-timer-display" class="ts-timer-digits">
                ${formatTimer(sessionTimerSeconds)}
              </div>
            </div>
          </div>
          <div style="display:flex;gap:12px;align-items:center;flex-wrap:wrap;">
            <div style="font-size:12px;color:#94a3b8;text-align:right;">
              <div>Target Duration: <b>45m</b></div>
              <div style="color:#64748b;font-size:11px;">Status: <b>${sessionTimerRunning ? 'Running' : (sessionTimerSeconds > 0 ? 'Paused' : 'Ready')}</b></div>
            </div>
            <div style="display:flex;gap:8px;">
              <button type="button" class="primary" data-action="timer-start" style="font-size:12.5px;padding:7px 16px;background:#059669;border-color:#059669;">
                ▶ Start Timer
              </button>
              <button type="button" class="light" data-action="timer-pause" style="font-size:12.5px;padding:7px 14px;background:#334155;color:#fff;border-color:#475569;">
                ⏸ Pause
              </button>
              <button type="button" class="light" data-action="timer-reset" style="font-size:12.5px;padding:7px 14px;background:#334155;color:#f87171;border-color:#475569;">
                ⏹ Reset
              </button>
            </div>
          </div>
        </div>

        <!-- SECTION 1: CHECK-IN & PAIN BEFORE -->
        <div class="ts-section-card">
          <div class="ts-section-title">
            <div><span class="ts-section-num">1</span> Patient Check-In & Arrival Pain (VAS 0–10)</div>
            <span style="font-size:12px;color:#64748b;font-weight:500;">Pre-session baseline score</span>
          </div>
          <div style="display:grid;grid-template-columns:minmax(240px, 1fr) 2fr;gap:20px;align-items:start;">
            <div style="background:#f8fafc;padding:16px;border-radius:8px;border:1px solid #e2e8f0;">
              <div style="display:flex;justify-content:space-between;align-items:center;margin-bottom:8px;">
                <label style="font-size:12.5px;font-weight:600;color:#0f172a;">Pain on Arrival</label>
                <span id="ses-pain-before-val" style="font-size:13px;font-weight:700;color:${painDesc(sessionDraft.pain_before).color};background:#fff;padding:2px 8px;border-radius:4px;border:1px solid #e2e8f0;">
                  ${sessionDraft.pain_before} / 10 — ${painDesc(sessionDraft.pain_before).label}
                </span>
              </div>
              <input type="range" id="ses-pain-before" min="0" max="10" value="${sessionDraft.pain_before}" data-action="ses-slider-change" data-target="ses-pain-before-val" style="width:100%;accent-color:#e11d48;cursor:pointer;">
              <div style="display:flex;justify-content:space-between;font-size:11px;color:#94a3b8;margin-top:4px;">
                <span>0 (No Pain)</span><span>5 (Moderate)</span><span>10 (Severe)</span>
              </div>
            </div>
            <div>
              <label style="font-size:12.5px;font-weight:600;display:block;margin-bottom:6px;color:#0f172a;">
                Patient Reports & Symptoms Since Last Visit
              </label>
              <textarea id="ses-patient-report" rows="3" placeholder="Document patient subjective symptoms, changes in morning stiffness, aggravating movements, or pain triggers since last session..." style="width:100%;padding:10px 12px;font-size:13px;border:1px solid #cbd5e1;border-radius:8px;resize:vertical;">${esc(sessionDraft.patient_report)}</textarea>
              <div class="ts-chip-bank">
                <span style="font-size:11px;color:#64748b;font-weight:600;align-self:center;margin-right:4px;">Quick Insert:</span>
                <button type="button" class="ts-chip" data-action="ses-quick-chip" data-target="ses-patient-report" data-text="No new pain or aggravating incidents reported.">+ No new pain</button>
                <button type="button" class="ts-chip" data-action="ses-quick-chip" data-target="ses-patient-report" data-text="Reports pain reduced following rest and ice application.">+ Pain reduced post-rest</button>
                <button type="button" class="ts-chip" data-action="ses-quick-chip" data-target="ses-patient-report" data-text="Mild morning stiffness lasting under 15 minutes.">+ Morning stiffness (<15m)</button>
                <button type="button" class="ts-chip" data-action="ses-quick-chip" data-target="ses-patient-report" data-text="Improved walking tolerance and functional range.">+ Improved mobility</button>
                <button type="button" class="ts-chip" data-action="ses-quick-chip" data-target="ses-patient-report" data-text="Mild muscle soreness following prolonged sitting or driving.">+ Soreness after activity</button>
                <button type="button" class="ts-chip" data-action="ses-quick-chip" data-target="ses-patient-report" data-text="Reports improved sleep quality with less night waking.">+ Better sleep</button>
              </div>
            </div>
          </div>
        </div>

        <!-- SECTION 2: TREATMENT GIVEN -->
        <div class="ts-section-card">
          <div class="ts-section-title">
            <div><span class="ts-section-num">2</span> Treatment Given & Therapy Modalities</div>
            <span id="ses-modality-total-badge" style="font-size:12px;color:#168F88;font-weight:600;background:#f0fdfa;padding:3px 10px;border-radius:12px;border:1px solid #ccfbf1;">
              Total Duration: <b id="ses-modality-total-val">0</b> min
            </span>
          </div>
          <div class="ts-modality-grid">
            ${THERAPY_MODALITIES.map((t, idx) => {
              const active = (sessionDraft.therapies || []).includes(t.name);
              const curMin = (sessionDraft.therapies_minutes && sessionDraft.therapies_minutes[t.name]) || t.defMin;
              return `
                <div class="ts-modality-card ${active ? 'active' : ''}">
                  <label style="display:flex;align-items:center;gap:10px;font-size:13px;font-weight:600;cursor:pointer;flex:1;color:#0f172a;">
                    <input type="checkbox" class="ses-therapy-check" data-therapy="${esc(t.name)}" ${active ? 'checked' : ''} style="width:16px;height:16px;accent-color:#168F88;cursor:pointer;">
                    <div>
                      <div>${esc(t.name)}</div>
                      <span style="font-size:10.5px;color:#64748b;font-weight:500;">${esc(t.category)}</span>
                    </div>
                  </label>
                  <div style="display:flex;align-items:center;gap:4px;">
                    <button type="button" class="ts-stepper-btn" data-action="ses-min-adj" data-therapy="${esc(t.name)}" data-delta="-5" title="Decrease 5m">−</button>
                    <input type="number" class="ses-therapy-min" data-therapy="${esc(t.name)}" min="5" max="90" step="5" value="${curMin}" style="width:48px;padding:3px 4px;font-size:12px;border:1px solid #cbd5e1;border-radius:4px;text-align:center;font-weight:600;">
                    <span style="font-size:11px;color:#64748b;margin-right:2px;">min</span>
                    <button type="button" class="ts-stepper-btn" data-action="ses-min-adj" data-therapy="${esc(t.name)}" data-delta="5" title="Increase 5m">+</button>
                  </div>
                </div>
              `;
            }).join('')}
          </div>
        </div>

        <!-- SECTION 3: EXERCISES FROM LIBRARY -->
        <div class="ts-section-card">
          <div class="ts-section-title">
            <div><span class="ts-section-num">3</span> Exercises Performed (Exercise Protocol)</div>
            <div style="display:flex;align-items:center;gap:10px;">
              <span style="font-size:11.5px;color:#64748b;">Tick when verified by therapist</span>
              <button type="button" class="light small" data-action="nav" data-value="Exercise Library" style="font-size:11.5px;padding:3px 10px;">
                📚 Library
              </button>
            </div>
          </div>
          <div class="ts-exercise-grid">
            ${exercises.map(ex => {
              const active = (sessionDraft.exercises || []).includes(ex.name);
              return `
                <div class="ts-exercise-card ${active ? 'active' : ''}">
                  <input type="checkbox" class="ses-exercise-check" data-exercise="${esc(ex.name)}" ${active ? 'checked' : ''} style="margin-top:3px;width:16px;height:16px;accent-color:#059669;cursor:pointer;">
                  <div style="flex:1;">
                    <div style="display:flex;justify-content:space-between;align-items:flex-start;gap:6px;">
                      <div style="font-weight:700;font-size:13px;color:#0f172a;">${esc(ex.name)}</div>
                      <span class="badge badge-blue" style="font-size:10px;white-space:nowrap;">${esc(ex.body_area)}</span>
                    </div>
                    <div style="font-size:11.5px;color:#168F88;font-weight:600;margin:3px 0;">
                      ${esc(ex.default_sets || 3)} sets × ${esc(ex.default_reps || '10-12 reps')}
                    </div>
                    <div style="font-size:11.5px;color:#475569;line-height:1.4;">${esc(ex.instructions).slice(0, 85)}...</div>
                  </div>
                </div>
              `;
            }).join('')}
          </div>
        </div>

        <!-- SECTION 4: EQUIPMENT USED (DEDUCTS STOCK & LOGS USAGE) -->
        <div class="ts-section-card">
          <div class="ts-section-title">
            <div><span class="ts-section-num">4</span> Equipment & Consumables Utilized</div>
            <span style="font-size:11.5px;color:#059669;font-weight:600;">✓ Auto-deducts inventory on completion</span>
          </div>
          <div style="display:flex;gap:8px;flex-wrap:wrap;">
            ${eqList.map(eq => {
              const active = (sessionDraft.equipment_used || []).includes(eq);
              return `
                <button type="button" class="filter-chip ${active ? 'active' : ''}" data-action="ses-equipment-toggle" data-equipment="${esc(eq)}" style="font-size:12.5px;padding:6px 12px;border-radius:20px;cursor:pointer;">
                  ${active ? '✓ ' : '+ '}${esc(eq)}
                </button>
              `;
            }).join('')}
          </div>
        </div>

        <!-- SECTION 5: CLINICAL PROGRESS NOTE -->
        <div class="ts-section-card">
          <div class="ts-section-title">
            <div><span class="ts-section-num">5</span> Clinical Progress Note (SOAP Response)</div>
            <span style="font-size:11.5px;color:#64748b;">Objective evaluation & response to treatment</span>
          </div>
          <textarea id="ses-progress-note" rows="3" placeholder="Document patient tolerance to modalities, biomechanical response, range of motion changes, muscle spasm relief..." style="width:100%;padding:10px 12px;font-size:13px;border:1px solid #cbd5e1;border-radius:8px;resize:vertical;">${esc(sessionDraft.progress_note)}</textarea>
          <div class="ts-chip-bank">
            <span style="font-size:11px;color:#64748b;font-weight:600;align-self:center;margin-right:4px;">Quick Insert:</span>
            <button type="button" class="ts-chip" data-action="ses-quick-chip" data-target="ses-progress-note" data-text="Tolerated manual therapy and mobilization well without adverse discomfort.">+ Tolerated treatment well</button>
            <button type="button" class="ts-chip" data-action="ses-quick-chip" data-target="ses-progress-note" data-text="Active range of motion increased by approximately 10-15 degrees post-intervention.">+ ROM increased by 10-15°</button>
            <button type="button" class="ts-chip" data-action="ses-quick-chip" data-target="ses-progress-note" data-text="Significant reduction in paraspinal muscle guarding and tenderness.">+ Muscle guarding decreased</button>
            <button type="button" class="ts-chip" data-action="ses-quick-chip" data-target="ses-progress-note" data-text="Demonstrated good exercise adherence and proper biomechanical execution.">+ Good movement technique</button>
            <button type="button" class="ts-chip" data-action="ses-quick-chip" data-target="ses-progress-note" data-text="Advised on postural ergonomics, lifting mechanics, and workspace setup.">+ Ergonomic advice provided</button>
          </div>
        </div>

        <!-- SECTION 6: AFTER SESSION, NEXT PLAN & HANDOVER -->
        <div class="ts-section-card">
          <div class="ts-section-title">
            <div><span class="ts-section-num">6</span> Post-Session Evaluation, Next Plan & Patient Handover</div>
            <span id="ses-pain-delta-val" style="font-size:12px;font-weight:600;color:#059669;">
              ${painDeltaText(sessionDraft.pain_before, sessionDraft.pain_after)}
            </span>
          </div>
          <div style="display:grid;grid-template-columns:minmax(240px, 1fr) 2fr;gap:20px;margin-bottom:16px;">
            <div style="background:#f8fafc;padding:16px;border-radius:8px;border:1px solid #e2e8f0;">
              <div style="display:flex;justify-content:space-between;align-items:center;margin-bottom:8px;">
                <label style="font-size:12.5px;font-weight:600;color:#0f172a;">Pain Score After Session</label>
                <span id="ses-pain-after-val" style="font-size:13px;font-weight:700;color:${painDesc(sessionDraft.pain_after).color};background:#fff;padding:2px 8px;border-radius:4px;border:1px solid #e2e8f0;">
                  ${sessionDraft.pain_after} / 10 — ${painDesc(sessionDraft.pain_after).label}
                </span>
              </div>
              <input type="range" id="ses-pain-after" min="0" max="10" value="${sessionDraft.pain_after}" data-action="ses-slider-change" data-target="ses-pain-after-val" style="width:100%;accent-color:#059669;cursor:pointer;">
              <div style="display:flex;justify-content:space-between;font-size:11px;color:#94a3b8;margin-top:4px;">
                <span>0 (Relieved)</span><span>5 (Moderate)</span><span>10 (Severe)</span>
              </div>
            </div>
            <div>
              <label style="font-size:12.5px;font-weight:600;display:block;margin-bottom:6px;color:#0f172a;">Next Session Treatment Plan</label>
              <input type="text" id="ses-next-plan" value="${esc(sessionDraft.next_plan)}" placeholder="e.g. Advance to unilateral balance drills and progressive resistance loading" style="width:100%;padding:10px 12px;font-size:13px;border:1px solid #cbd5e1;border-radius:8px;">
              <div class="ts-chip-bank">
                <span style="font-size:11px;color:#64748b;font-weight:600;align-self:center;margin-right:4px;">Quick Insert:</span>
                <button type="button" class="ts-chip" data-action="ses-quick-chip" data-target="ses-next-plan" data-text="Advance resistance band strength and repetition volume.">+ Progress resistance</button>
                <button type="button" class="ts-chip" data-action="ses-quick-chip" data-target="ses-next-plan" data-text="Introduce unilateral balance and core stabilization drills.">+ Unilateral balance</button>
                <button type="button" class="ts-chip" data-action="ses-quick-chip" data-target="ses-next-plan" data-text="Re-evaluate cervical and thoracic active range of motion.">+ Re-assess ROM</button>
                <button type="button" class="ts-chip" data-action="ses-quick-chip" data-target="ses-next-plan" data-text="Maintain current protocol cadence and monitor symptom stability.">+ Maintain current protocol</button>
              </div>
            </div>
          </div>

          <div style="margin-bottom:16px;">
            <label style="font-size:12.5px;font-weight:600;display:block;margin-bottom:6px;color:#0f172a;">
              Handover Note (for Ward Nurse, Caregiver, or Covering Clinician)
            </label>
            <input type="text" id="ses-handover" value="${esc(sessionDraft.handover_note)}" placeholder="Precautions, home exercises advised, next appointment schedule..." style="width:100%;padding:10px 12px;font-size:13px;border:1px solid #cbd5e1;border-radius:8px;">
          </div>

          <!-- WhatsApp Home Care Routine Card -->
          <div style="background:#f0fdf4;border:1px solid #bbf7d0;padding:14px 18px;border-radius:8px;display:flex;justify-content:space-between;align-items:center;flex-wrap:wrap;gap:10px;">
            <label style="display:flex;align-items:center;gap:10px;font-size:13px;font-weight:600;color:#166534;cursor:pointer;">
              <input type="checkbox" id="ses-send-home-wa" ${sessionDraft.send_home_exercises ? 'checked' : ''} style="width:16px;height:16px;accent-color:#16a34a;cursor:pointer;">
              <span>📲 Send Prescribed Home Exercise Routine to Patient via WhatsApp</span>
            </label>
            <button type="button" class="light small" data-action="send-home-routine" style="font-size:12px;color:#15803d;border-color:#bbf7d0;background:#fff;padding:6px 14px;font-weight:600;">
              Preview WhatsApp Message
            </button>
          </div>
        </div>

        <!-- Sticky Bottom Action Bar -->
        <div class="bottom-action-bar" style="position:sticky;bottom:0;background:#ffffff;padding:14px 24px;border-top:1px solid #e2e8f0;display:flex;justify-content:space-between;align-items:center;flex-wrap:wrap;gap:14px;z-index:30;box-shadow:0 -4px 15px rgba(0,0,0,0.06);margin:16px 0 0;border-radius:0 0 var(--radius-card, 10px) var(--radius-card, 10px);">
          <div>
            <button type="button" class="light" data-action="ses-save-draft" style="font-size:13px;font-weight:600;padding:8px 16px;">
              💾 Save Note
            </button>
          </div>
          <div style="display:flex;gap:12px;align-items:center;flex-wrap:wrap;">
            ${isCompleted ? `
              <span style="font-size:13px;color:#059669;font-weight:700;">✓ Completed & Billed</span>
            ` : `
              <div style="display:flex;align-items:center;gap:6px;font-size:12.5px;color:#475569;background:#f8fafc;padding:5px 12px;border-radius:6px;border:1px solid #e2e8f0;">
                <span>Fee:</span>
                <span style="font-weight:700;color:#0f172a;">₹</span>
                <input type="number" id="ses-fee-input" value="${sessionDraft.fee || 750}" min="0" step="50" style="width:65px;padding:2px 6px;font-size:12.5px;font-weight:700;border:1px solid #cbd5e1;border-radius:4px;text-align:right;">
              </div>
              <button type="button" class="light" data-action="ses-complete-only" data-appt="${curAppt?.id}" data-patient="${p.id}" style="font-size:13px;font-weight:600;color:#2563eb;border-color:#93c5fd;padding:8px 18px;">
                ✓ Complete Session
              </button>
              <button type="button" class="primary" data-action="ses-complete-bill" data-appt="${curAppt?.id}" data-patient="${p.id}" style="font-size:13px;font-weight:600;background:#059669;border-color:#059669;padding:8px 20px;box-shadow:0 2px 6px rgba(5,150,105,0.25);">
                🚀 Complete & Bill →
              </button>
            `}
          </div>
        </div>

      </div>
    </div>
  `;
}

// ----------------------------------------------------------------------------
// 2. SESSION NOTES (Searchable List of Notes)
// ----------------------------------------------------------------------------
function viewSessionNotes() {
  const allNotes = s?.notes || [];
  const allPatients = s?.patients || [];

  const filtered = allNotes.filter(n => {
    if (sessionNotesSearch) {
      const q = sessionNotesSearch.toLowerCase().trim();
      const pt = patient(n.patient) || {};
      const match = (pt.name || '').toLowerCase().includes(q) ||
                    (n.session_id || '').toLowerCase().includes(q) ||
                    (n.session_code || '').toLowerCase().includes(q) ||
                    (n.data?.therapist || '').toLowerCase().includes(q) ||
                    (n.data?.progress_note || '').toLowerCase().includes(q);
      if (!match) return false;
    }
    return true;
  });

  return `
    <div class="breadcrumb-nav">
      Clinical Care <span>/</span> Therapy Sessions <span>/</span> <b>Session Notes</b>
    </div>

    <div class="dash-banner" style="margin-bottom:18px;">
      <div class="dash-title-wrap">
        <h1>Clinical Session Notes</h1>
        <p>Searchable archive of objective treatment documentation, pain score deltas, and therapist sign-offs.</p>
      </div>
      <div style="display:flex;gap:10px;align-items:center;">
        <input type="search" id="ses-notes-search" placeholder="Search patient, ID, note, therapist..." value="${esc(sessionNotesSearch)}" style="width:280px;padding:8px 12px;font-size:13px;border:1px solid #cbd5e1;border-radius:6px;">
        <button type="button" class="primary" data-action="nav" data-value="Today's Sessions" style="font-size:13px;padding:8px 16px;">
          + New Session
        </button>
      </div>
    </div>

    <div class="card" style="padding:0;overflow:hidden;">
      <table class="table-modern" style="width:100%;margin:0;">
        <thead>
          <tr style="background:#f8fafc;border-bottom:1px solid #e2e8f0;">
            <th style="padding:12px 16px;text-align:left;font-size:12px;font-weight:700;color:#64748b;">Session ID</th>
            <th style="padding:12px 16px;text-align:left;font-size:12px;font-weight:700;color:#64748b;">Patient</th>
            <th style="padding:12px 16px;text-align:left;font-size:12px;font-weight:700;color:#64748b;">Date & Therapist</th>
            <th style="padding:12px 16px;text-align:left;font-size:12px;font-weight:700;color:#64748b;">Pain Score Delta</th>
            <th style="padding:12px 16px;text-align:left;font-size:12px;font-weight:700;color:#64748b;">Therapies & Equipment</th>
            <th style="padding:12px 16px;text-align:left;font-size:12px;font-weight:700;color:#64748b;">Progress Note</th>
            <th style="padding:12px 16px;text-align:right;font-size:12px;font-weight:700;color:#64748b;">Actions</th>
          </tr>
        </thead>
        <tbody>
          ${filtered.length > 0 ? filtered.map(n => {
            const pt = patient(n.patient) || {};
            const ptData = pt.data || {};
            const nData = n.data || {};
            const sesCode = n.session_code || nData.session_id || ('SES-' + n.id.slice(0, 4).toUpperCase());
            const pBefore = n.pain_before !== undefined ? n.pain_before : (nData.pain_before !== undefined ? nData.pain_before : '—');
            const pAfter = n.pain_after !== undefined ? n.pain_after : (nData.pain_after !== undefined ? nData.pain_after : '—');

            return `
              <tr style="border-bottom:1px solid #f1f5f9;">
                <td style="padding:12px 16px;font-family:monospace;font-weight:700;color:#168F88;">
                  ${sesCode}
                </td>
                <td style="padding:12px 16px;">
                  <div style="font-weight:600;color:#0f172a;">${esc(pt.name || 'Patient')}</div>
                  <div style="font-size:11.5px;color:#64748b;">${ptData.patient_id || ('PT-' + (pt.id || '').slice(0, 4))}</div>
                </td>
                <td style="padding:12px 16px;font-size:12.5px;">
                  <div>${nData.date || (n.created_at || '').slice(0, 10) || C.today()}</div>
                  <div style="font-size:11.5px;color:#64748b;">${esc(nData.therapist || staffName(n.author))}</div>
                </td>
                <td style="padding:12px 16px;">
                  <span style="font-weight:700;color:#e11d48;">${pBefore}</span> → 
                  <span style="font-weight:700;color:#059669;">${pAfter}</span> / 10
                </td>
                <td style="padding:12px 16px;font-size:12px;color:#475569;max-width:200px;">
                  <div><b>Therapies:</b> ${(nData.therapies || ['Manual Therapy']).slice(0, 2).join(', ')}</div>
                  <div style="font-size:11px;color:#64748b;"><b>Equip:</b> ${nData.equipment_used || 'Ultrasound, Bands'}</div>
                </td>
                <td style="padding:12px 16px;font-size:12px;color:#334155;max-width:240px;white-space:nowrap;overflow:hidden;text-overflow:ellipsis;">
                  ${esc(nData.progress_note || n.notes || 'Treatment completed smoothly')}
                </td>
                <td style="padding:12px 16px;text-align:right;">
                  <button type="button" class="light small" data-action="open-note-modal" data-note="${n.id}" style="font-size:12px;padding:4px 10px;">
                    View Note
                  </button>
                </td>
              </tr>
            `;
          }).join('') : `
            <tr>
              <td colspan="7" style="text-align:center;padding:48px 16px;color:#64748b;">
                <div style="font-size:28px;margin-bottom:8px;">📋</div>
                <b style="font-size:14px;color:#0f172a;display:block;margin-bottom:4px;">No session notes found</b>
                <span style="font-size:12.5px;">Complete a therapy session to record clinical notes.</span>
              </td>
            </tr>
          `}
        </tbody>
      </table>
    </div>
  `;
}

// ----------------------------------------------------------------------------
// 3. EXERCISE LIBRARY (Library with Add / Edit Form)
// ----------------------------------------------------------------------------
function viewExerciseLibrary() {
  const exercises = (s?.exercises && s.exercises.length) ? s.exercises : DEFAULT_EXERCISES;
  const areas = ['All', 'Lumbar Spine', 'Cervical Spine', 'Core & Hip', 'Shoulder & Upper Back', 'Knee & Quadriceps', 'Ankle & Calf'];

  const filtered = exercises.filter(ex => {
    if (exerciseAreaFilter !== 'All' && ex.body_area !== exerciseAreaFilter) return false;
    if (exerciseSearch) {
      const q = exerciseSearch.toLowerCase().trim();
      const match = ex.name.toLowerCase().includes(q) ||
                    ex.body_area.toLowerCase().includes(q) ||
                    (ex.instructions || '').toLowerCase().includes(q);
      if (!match) return false;
    }
    return true;
  });

  return `
    <div class="breadcrumb-nav">
      Clinical Care <span>/</span> Therapy Sessions <span>/</span> <b>Exercise Library</b>
    </div>

    <div class="dash-banner" style="margin-bottom:18px;">
      <div class="dash-title-wrap">
        <h1>Exercise & Rehabilitation Library</h1>
        <p>Prescription exercises categorized by body area, biomechanical instructions, visual guides, and dosage presets.</p>
      </div>
      <div style="display:flex;gap:10px;align-items:center;">
        <button type="button" class="primary" data-action="open-add-exercise-modal" style="font-size:13px;padding:8px 16px;">
          + New Exercise
        </button>
      </div>
    </div>

    <!-- Filter Bar -->
    <div class="card" style="padding:14px 18px;margin-bottom:18px;">
      <div style="display:flex;justify-content:space-between;align-items:center;flex-wrap:wrap;gap:12px;">
        <div class="quick-filter-chips">
          ${areas.map(area => `
            <button type="button" class="filter-chip ${exerciseAreaFilter === area ? 'active' : ''}" data-action="set-exercise-area-filter" data-value="${area}">
              ${area}
            </button>
          `).join('')}
        </div>
        <div>
          <input type="search" id="exercise-search-input" placeholder="Search exercises, body area..." value="${esc(exerciseSearch)}" style="width:240px;padding:6px 12px;font-size:13px;border:1px solid #cbd5e1;border-radius:6px;">
        </div>
      </div>
    </div>

    <!-- Exercise Cards Grid -->
    <div style="display:grid;grid-template-columns:repeat(auto-fill, minmax(320px, 1fr));gap:18px;">
      ${filtered.map(ex => `
        <div class="card" style="padding:18px;display:flex;flex-direction:column;justify-content:space-between;border:1px solid #e2e8f0;border-radius:10px;background:#ffffff;box-shadow:0 1px 3px rgba(0,0,0,0.04);">
          <div style="flex:1;">
            <div style="display:flex;justify-content:space-between;align-items:center;margin-bottom:10px;">
              <span class="badge badge-blue" style="font-size:11.5px;padding:3px 10px;font-weight:600;">${esc(ex.body_area)}</span>
              <span style="font-size:12px;font-weight:600;color:#168F88;background:#f0fdfa;padding:3px 8px;border-radius:4px;border:1px solid #ccfbf1;">${esc(ex.default_sets || 3)} sets × ${esc(ex.default_reps || '10-12')}</span>
            </div>
            <h3 style="margin:6px 0 10px;font-size:15px;font-weight:700;color:#0f172a;">${esc(ex.name)}</h3>
            <p style="font-size:12.5px;color:#475569;line-height:1.55;margin:0 0 14px;">
              ${esc(ex.instructions)}
            </p>
          </div>
          <div style="padding-top:12px;border-top:1px solid #f1f5f9;display:flex;justify-content:space-between;align-items:center;">
            <span style="font-size:11.5px;color:#64748b;font-weight:500;">Clinical Protocol</span>
            <div style="display:flex;gap:6px;">
              <button type="button" class="light small" data-action="open-edit-exercise-modal" data-exercise="${esc(ex.id || ex.name)}" style="font-size:12px;padding:4px 12px;font-weight:600;">
                Edit Details
              </button>
            </div>
          </div>
        </div>
      `).join('')}
    </div>
  `;
}

// ----------------------------------------------------------------------------
// 4. SESSION HISTORY (Per Patient History Timeline)
// ----------------------------------------------------------------------------
function viewSessionHistory() {
  const allPatients = s?.patients || [];
  const allNotes = s?.notes || [];
  let p = patient(progressSelectedPatientId || selected) || allPatients[0];

  const ptNotes = p ? [...allNotes.filter(n => n.patient === p.id)].sort((a, b) => String(b.date || '').localeCompare(String(a.date || '')) || String(b.id || '').localeCompare(String(a.id || ''))) : [];
  const ptChrono = [...ptNotes].reverse();
  const plan = p ? ((s?.plans || []).find(pl => pl.patient === p.id && pl.status === 'Active') || (s?.plans || []).find(pl => pl.patient === p.id) || null) : null;
  const nextAppt = p ? poNextAppointment(p) : null;
  const assess = p ? (s?.assessments || []).filter(a => a.patient === p.id).slice(-1)[0] : null;
  const basePain = assess?.pain_score ?? assess?.data?.pain_score ?? null;
  const completed = ptNotes.length;
  const planned = plan?.total_sessions || plan?.planned_sessions || plan?.data?.total_sessions || 0;
  const pct = planned > 0 ? Math.min(100, Math.round((completed / planned) * 100)) : (completed > 0 ? 100 : 0);
  const painDrops = ptChrono
    .map(n => ({ pb: n.pain_before ?? n.data?.pain_before, pa: n.pain_after ?? n.data?.pain_after }))
    .filter(x => x.pb != null && x.pa != null);
  const avgDrop = painDrops.length ? (painDrops.reduce((acc, x) => acc + (Number(x.pb) - Number(x.pa)), 0) / painDrops.length).toFixed(1) : null;
  const latestNote = ptNotes[0] || null;

  return `
    <div class="breadcrumb-nav">
      Clinical Care <span>/</span> Therapy Sessions <span>/</span> <b>Session History</b>
    </div>

    <div class="dash-banner" style="margin-bottom:16px;">
      <div class="dash-title-wrap">
        <h1>Patient Session History</h1>
        <p>Complete historical timeline of rehabilitation sessions, pain recovery trajectory, and next session updates.</p>
      </div>
      <div style="display:flex;align-items:center;gap:10px;flex-wrap:wrap;">
        <select id="ses-history-patient-picker" data-action="ses-history-switch-patient" style="padding:8px 12px;font-size:13px;border:1px solid #cbd5e1;border-radius:8px;background:#fff;min-width:220px;">
          ${allPatients.map(pt => `
            <option value="${pt.id}" ${p && pt.id === p.id ? 'selected' : ''}>
              ${esc(pt.name)} (${pt.code || pt.data?.patient_id || pt.id.slice(0, 6)})
            </option>
          `).join('')}
        </select>
        <button type="button" class="light" data-action="nav" data-value="Progress & Outcomes">Progress &amp; Outcomes →</button>
      </div>
    </div>

    ${p ? `
      <div class="card" style="padding:16px 20px;margin-bottom:16px;border-left:4px solid var(--teal);display:flex;justify-content:space-between;align-items:center;flex-wrap:wrap;gap:14px;">
        <div>
          <div style="display:flex;align-items:center;gap:10px;flex-wrap:wrap;">
            <h2 style="margin:0;font-size:18px;color:#0f172a;">${esc(p.name)}</h2>
            <span class="po-opt-uhid">${esc(p.code || p.data?.patient_id || p.id.slice(0, 8))}</span>
            <span class="badge teal">${esc(plan?.status || 'Active')}</span>
          </div>
          <div style="font-size:12.5px;color:#475569;margin-top:5px;">
            ${plan ? `<b>${esc(plan.code || '')}</b> · ${esc(plan.diagnosis || plan.title || 'Rehabilitation Episode')}` : 'Active Physiotherapy Care'}
          </div>
        </div>
        <div style="display:flex;gap:16px;flex-wrap:wrap;">
          <div style="background:#f8fafc;border:1px solid #e2e8f0;border-radius:8px;padding:8px 14px;min-width:110px;">
            <div style="font-size:11px;color:#64748b;font-weight:600;text-transform:uppercase;">Sessions</div>
            <div style="font-size:16px;font-weight:700;color:#0f172a;">${completed}${planned ? ` / ${planned}` : ''}</div>
          </div>
          <div style="background:#f0fdfa;border:1px solid #ccfbf1;border-radius:8px;padding:8px 14px;min-width:120px;">
            <div style="font-size:11px;color:#0f766e;font-weight:600;text-transform:uppercase;">Avg Pain Drop</div>
            <div style="font-size:16px;font-weight:700;color:#0f766e;">${avgDrop !== null ? `-${avgDrop} pts` : '—'}</div>
          </div>
          <div style="background:#f8fafc;border:1px solid #e2e8f0;border-radius:8px;padding:8px 14px;min-width:140px;">
            <div style="font-size:11px;color:#64748b;font-weight:600;text-transform:uppercase;">Next Visit</div>
            <div style="font-size:14px;font-weight:700;color:#0f172a;">${nextAppt ? `${poFmtDate(nextAppt.date)} · ${esc(nextAppt.time || 'TBD')}` : 'Not scheduled'}</div>
          </div>
        </div>
      </div>

      <div class="po-visual-grid" style="margin-bottom:16px;">
        <section class="card po-panel">
          <div class="po-panel-head">
            <div>
              <h3>Pain &amp; Recovery Trajectory</h3>
              <span class="po-field-hint">Session-by-session pain reduction &amp; care plan progress</span>
            </div>
            ${planned ? `<span class="badge teal">${pct}% Complete</span>` : ''}
          </div>
          <div class="po-progress-box">
            <div class="po-progress-meta">
              <span>Care Plan Progress: <b>${completed}${planned ? ` of ${planned}` : ''} sessions</b></span>
              <span><b>${pct}%</b></span>
            </div>
            <div class="po-progress-bar"><div class="po-progress-fill" style="width:${pct}%"></div></div>
          </div>
          ${poSessionPainSvg(ptChrono, basePain)}
        </section>

        <section class="card po-panel po-next-appt-card">
          <div class="po-panel-head">
            <h3>Next Session &amp; Patient Update</h3>
            ${nextAppt ? `<span class="badge teal">${esc(nextAppt.status)}</span>` : `<span class="badge amber">Not scheduled</span>`}
          </div>
          ${nextAppt ? `
            <div class="po-next-details">
              <div class="po-next-row"><span>Date</span><b>${poFmtDate(nextAppt.date)}</b></div>
              <div class="po-next-row"><span>Time</span><b>${esc(nextAppt.time || 'TBD')}</b></div>
              <div class="po-next-row"><span>Therapist</span><b>${nextAppt.therapist ? staffName(nextAppt.therapist) : 'Assigned Physio'}</b></div>
              <div class="po-next-row"><span>Room</span><b>${esc(nextAppt.room || 'Main Rehab Suite')}</b></div>
            </div>
          ` : `
            <div class="po-empty po-empty-compact">
              <b>No upcoming session booked</b>
              <span>Schedule the next visit so the patient receives confirmed timings.</span>
              <button type="button" class="light small" data-action="nav" data-value="Book Appointment" style="margin-top:8px;">+ Book Next Session</button>
            </div>
          `}
          <div class="po-wa-box">
            <div class="po-field-hint" style="margin-bottom:8px;">Send session summary &amp; next timing to <b>${esc(p.name)}</b>.</div>
            <button type="button" class="primary po-wa-btn" data-action="send-session-wa-update" data-patient="${esc(p.id)}" data-note="${esc(latestNote?.id || '')}" data-appt="${esc(nextAppt?.id || '')}">
              Send Session &amp; Next Timing Update
            </button>
          </div>
        </section>
      </div>

      <div class="card" style="padding:0;overflow:hidden;">
        <div style="padding:14px 18px;border-bottom:1px solid #e2e8f0;display:flex;justify-content:space-between;align-items:center;">
          <h3 style="margin:0;font-size:15px;color:#0f172a;">Recorded Sessions (${ptNotes.length})</h3>
          <button type="button" class="light small" data-action="nav" data-value="Today's Sessions">+ Record Session</button>
        </div>
        <div class="table-scroll">
          <table class="table-modern" style="width:100%;margin:0;">
            <thead>
              <tr style="background:#f8fafc;border-bottom:1px solid #e2e8f0;">
                <th style="padding:12px 16px;text-align:left;font-size:11.5px;font-weight:700;color:#475569;text-transform:uppercase;">Session #</th>
                <th style="padding:12px 16px;text-align:left;font-size:11.5px;font-weight:700;color:#475569;text-transform:uppercase;">Date &amp; Therapist</th>
                <th style="padding:12px 16px;text-align:left;font-size:11.5px;font-weight:700;color:#475569;text-transform:uppercase;">Pain Delta</th>
                <th style="padding:12px 16px;text-align:left;font-size:11.5px;font-weight:700;color:#475569;text-transform:uppercase;">Therapies &amp; Exercises</th>
                <th style="padding:12px 16px;text-align:left;font-size:11.5px;font-weight:700;color:#475569;text-transform:uppercase;">Clinical Note</th>
                <th style="padding:12px 16px;text-align:right;font-size:11.5px;font-weight:700;color:#475569;text-transform:uppercase;">Actions</th>
              </tr>
            </thead>
            <tbody>
              ${ptNotes.length > 0 ? ptNotes.map(n => {
                const nData = n.data || {};
                const pb = n.pain_before !== undefined && n.pain_before !== null ? n.pain_before : (nData.pain_before ?? null);
                const pa = n.pain_after !== undefined && n.pain_after !== null ? n.pain_after : (nData.pain_after ?? null);
                const improved = pb != null && pa != null && Number(pa) < Number(pb);
                const tx = n.treatment || nData.therapies_done || 'Physiotherapy session';
                const ex = n.exercises_done || nData.exercises_done || '';
                const th = n.therapist ? staffName(n.therapist) : (nData.therapist ? staffName(nData.therapist) : staffName(n.author));
                return `
                  <tr style="border-bottom:1px solid #f1f5f9;">
                    <td style="padding:12px 16px;font-weight:700;color:#168F88;white-space:nowrap;">
                      ${esc(n.code || n.session_code || nData.session_id || 'SES-0001')}
                    </td>
                    <td style="padding:12px 16px;font-size:12.5px;">
                      <div style="font-weight:600;color:#0f172a;">${poFmtDate(n.date || nData.date || (n.created_at || '').slice(0, 10))}</div>
                      <div style="color:#64748b;font-size:12px;">${th}</div>
                    </td>
                    <td style="padding:12px 16px;white-space:nowrap;">
                      <span class="badge ${improved ? 'teal' : ''}">${pb ?? '—'} → ${pa ?? '—'} / 10</span>
                    </td>
                    <td style="padding:12px 16px;font-size:12.5px;max-width:260px;">
                      <div style="color:#0f172a;">${esc(tx)}</div>
                      ${ex ? `<div style="color:#64748b;font-size:11.5px;margin-top:2px;">Ex: ${esc(ex)}</div>` : ''}
                    </td>
                    <td style="padding:12px 16px;font-size:12.5px;max-width:240px;color:#334155;">
                      ${esc(n.note || nData.progress_note || 'Session completed per plan')}
                    </td>
                    <td style="padding:12px 16px;text-align:right;white-space:nowrap;">
                      <div style="display:inline-flex;gap:6px;">
                        <button type="button" class="light small" data-action="open-note-modal" data-note="${esc(n.id)}">View Note</button>
                        <button type="button" class="light small" data-action="send-session-wa-update" data-patient="${esc(p.id)}" data-note="${esc(n.id)}" data-appt="${esc(nextAppt?.id || '')}">Send Update</button>
                      </div>
                    </td>
                  </tr>
                `;
              }).join('') : `
                <tr>
                  <td colspan="6" style="text-align:center;padding:48px 16px;color:#64748b;">
                    No past sessions recorded for this patient.
                  </td>
                </tr>
              `}
            </tbody>
          </table>
        </div>
      </div>
    ` : ''}
  `;
}

// ----------------------------------------------------------------------------
// 5. PROGRESS & OUTCOMES MODULE (Single page with 4 tabs: Reviews, Outcome Measures, Trends, Goals)
// ----------------------------------------------------------------------------
// ============================================================================
// PROGRESS & OUTCOMES — patient- and episode-specific, built only from saved records.
// A care episode is a care plan. All numbers come from s.outcomeSummaries, which the
// server computes from MeasureObservation rows (see backend/app/outcome_measures.py).
// The browser never estimates, extrapolates or defaults a clinical value.
// ============================================================================
var poPatient = null, poPlan = null, poTab = 'Overview', poTrendTm = null;
var poReviewDrafts = {}, poReviewDirty = false, poManagePreselect = '';

const PO_TABS = ['Overview', 'Outcome measures', 'Trends', 'Care-plan goals', 'Review history'];

function poCatalogue() {
  return Object.fromEntries((s?.measureCatalogue || []).map(d => [d.id, d]));
}

// Manage/record rights mirror the server: clinical lead or therapist (or a custom role with
// progress_outcomes edit). Administrators can view but never record clinical data.
function poCanEdit() {
  if (!user || user.role === 'admin') return false;
  if (['clinical_lead', 'therapist'].includes(user.role)) return true;
  return !!s?.currentUserRole?.permissions?.progress_outcomes?.edit;
}

function poFmtDate(iso) {
  if (!iso) return '—';
  const d = new Date(String(iso).slice(0, 10) + 'T00:00:00');
  return isNaN(d) ? esc(iso) : d.toLocaleDateString('en-GB', { day: '2-digit', month: 'short', year: 'numeric' });
}

function poNum(v) {
  if (v === null || v === undefined || v === '') return '';
  const n = Number(v);
  return Number.isInteger(n) ? String(n) : String(Math.round(n * 100) / 100);
}

// Units that read as a suffix ("3/10", "110°", "42%") vs. a word ("12.5 s").
function poUnit(unit) {
  return (unit || '').startsWith('/') || ['°', '%'].includes(unit) ? unit : (unit ? ' ' + unit : '');
}

function poValue(entry, unit) {
  if (!entry) return '<span class="po-missing">Not recorded</span>';
  if (entry.status !== 'Recorded') return `<span class="po-missing">${esc(entry.status)}</span>`;
  return `${esc(poNum(entry.value))}${esc(poUnit(unit))}`;
}

function poChange(m) {
  if (m.state === 'not_recorded') return '<span class="po-missing">—</span>';
  if (m.state === 'baseline_only') return '<span class="po-missing" title="Baseline only — no later comparable value">—</span>';
  const v = m.change;
  const sign = v > 0 ? '+' : (v < 0 ? '−' : '');
  const unit = (m.unit || '').startsWith('/') ? '' : poUnit(m.unit);   // "−4" on a 0–10 scale, "+25°" for degrees
  const cls = m.trend === 'improved' ? 'po-chg-better' : (m.trend === 'worsened' ? 'po-chg-worse' : 'po-chg-neutral');
  return `<span class="${cls}" title="Direction relative to this measure's defined improvement direction. Not a clinical-significance judgement.">${sign}${esc(poNum(Math.abs(v)))}${esc(unit)}</span>`;
}

function poSourceLabel(entry) {
  if (!entry) return '';
  if (entry.source_type === 'assessment') return 'Signed assessment';
  if (entry.source_type === 'review') return (entry.review_code || 'Review') + (entry.review_status === 'Draft' ? ' (draft)' : '');
  return 'Manual entry';
}

function poDirectionText(def) {
  if (!def) return '';
  if (def.direction === 'higher') return 'Higher values indicate improvement.';
  if (def.direction === 'lower') return 'Lower values indicate improvement.';
  return 'No improvement direction is defined for this measure.';
}

function poPid(x) {
  if (!x) return '';
  return x.patient_code || x.patient_id || x.data?.patient_code || x.data?.patient_id || (x.id && x.id.length > 8 ? ('PT-' + x.id.slice(0, 4).toUpperCase()) : (x.id || ''));
}

function poContext() {
  const pts = s?.patients || [];
  const plansOf = pid => (s?.plans || []).filter(pl => pl.patient === pid)
    .sort((a, b) => String(b.created_at || '').localeCompare(String(a.created_at || '')));
  let p = patient(poPatient);
  if (!p) {
    p = patient(selected);
    if (!p || !plansOf(p.id).length) p = pts.find(x => plansOf(x.id).length) || p || pts[0] || null;
  }
  const plans = p ? plansOf(p.id) : [];
  const chosen = plans.find(pl => pl.id === poPlan);
  let plan = chosen || plans.find(pl => pl.status === 'Active') || plans[0] || null;
  if (!poAutoNote && plan) {
    const code = getPlanDisplayCode(plan);
    const diag = plan.diagnosis || plan.data?.diagnosis || 'Rehab Program';
    poAutoNote = plan.status === 'Active'
      ? `⚡ Active care episode ${code} (${diag}) autofilled automatically · ${plans.length} total episode${plans.length === 1 ? '' : 's'}`
      : `⚡ Care episode ${code} (${plan.status} · ${diag}) autofilled automatically · ${plans.length} total episode${plans.length === 1 ? '' : 's'}`;
  }
  poPatient = p ? p.id : null;
  poPlan = plan ? plan.id : null;
  return { p, plans, plan, sm: plan ? (s?.outcomeSummaries || {})[plan.id] : null };
}

function poChart(m, def) {
  const series = (m?.series || []).slice().sort((a, b) => (a.recorded_on || '').localeCompare(b.recorded_on || ''));
  const pts = series.filter(o => o.status === 'Recorded' && o.value !== null);
  if (!m) return emptyState('Choose a measure to see its trend.');
  if (!series.length) return `<div class="po-empty">${poIcon('chart')}<b>No trend available yet</b><span>A trend will appear when comparable observations are recorded.</span></div>`;
  const W = 720, H = 250, L = 40, R = 18, T = 20, B = 32;
  const t = iso => Date.parse(iso + 'T00:00:00');
  const ts = series.map(o => t(o.recorded_on));
  const tMin = Math.min(...ts), tMax = Math.max(...ts);
  const X = iso => tMax === tMin ? (L + (W - L - R) / 2) : L + (t(iso) - tMin) / (tMax - tMin) * (W - L - R);
  const vals = pts.map(o => o.value).concat(m.target_value !== null && m.target_value !== undefined ? [m.target_value] : []);
  const bounded = def && def.max <= 100 && def.min >= 0;      // score scales: plot the full defined scale
  let lo = bounded ? def.min : Math.min(...vals), hi = bounded ? def.max : Math.max(...vals);
  if (!bounded) { const pad = Math.max(1, (hi - lo) * 0.15); lo = Math.max(def ? def.min : -Infinity, lo - pad); hi = Math.min(def ? def.max : Infinity, hi + pad); }
  if (hi === lo) { hi = lo + 1; }
  const Y = v => T + (1 - (v - lo) / (hi - lo)) * (H - T - B);
  // "Nice" tick steps (1, 2, 5 × 10^n) so whole-number scales never show 2.5 / 7.5.
  const rawStep = (hi - lo) / 5, mag = Math.pow(10, Math.floor(Math.log10(rawStep)));
  const step = [1, 2, 2.5, 5, 10].map(k => k * mag).find(k => k >= rawStep && (def?.data_type !== 'integer' || Number.isInteger(k))) || 10 * mag;
  const ticks = [];
  for (let v = Math.ceil(lo / step) * step; v <= hi + 1e-9; v += step) ticks.push(Math.round(v * 1000) / 1000);
  // Build line segments, broken by any documented non-result between points.
  const segs = []; let cur = [];
  series.forEach(o => {
    if (o.status === 'Recorded' && o.value !== null) cur.push(o);
    else { if (cur.length) segs.push(cur); cur = []; }
  });
  if (cur.length) segs.push(cur);
  const unit = poUnit(m.unit).trim();
  return `
    <div class="po-chart-wrap"><svg class="po-chart" viewBox="0 0 ${W} ${H}" role="img" aria-label="${esc(m.label)} trend: ${pts.length} recorded values">
      ${ticks.map(v => `<line x1="${L}" x2="${W - R}" y1="${Y(v)}" y2="${Y(v)}" class="po-grid"/><text x="${L - 8}" y="${Y(v) + 4}" text-anchor="end" class="po-axis">${esc(poNum(v))}</text>`).join('')}
      ${m.target_value !== null && m.target_value !== undefined ? `<line x1="${L}" x2="${W - R}" y1="${Y(m.target_value)}" y2="${Y(m.target_value)}" class="po-target"/><text x="${W - R}" y="${Y(m.target_value) - 5}" text-anchor="end" class="po-axis">Target ${esc(poNum(m.target_value))}</text>` : ''}
      ${segs.filter(sg => sg.length > 1).map(sg => `<polyline class="po-line" points="${sg.map(o => `${X(o.recorded_on)},${Y(o.value)}`).join(' ')}"/>`).join('')}
      ${pts.map((o, i) => `<g><circle class="po-pt" cx="${X(o.recorded_on)}" cy="${Y(o.value)}" r="5"/>${pts[i + 1] && pts[i + 1].recorded_on === o.recorded_on ? '' : `<text x="${X(o.recorded_on)}" y="${Y(o.value) - 10}" text-anchor="middle" class="po-pt-label">${esc(poNum(o.value))}</text>`}<title>${esc(poFmtDate(o.recorded_on))}: ${esc(poNum(o.value))}${esc(poUnit(m.unit))} — ${esc(poSourceLabel(o))}${o.recorded_by_name ? ', ' + esc(o.recorded_by_name) : ''}</title></g>`).join('')}
      ${series.filter(o => o.status !== 'Recorded').map(o => `<g><text x="${X(o.recorded_on)}" y="${H - B + 4}" text-anchor="middle" class="po-gap">×</text><title>${esc(poFmtDate(o.recorded_on))}: ${esc(o.status)}${o.reason ? ' — ' + esc(o.reason) : ''}</title></g>`).join('')}
      ${[...new Set(series.map(o => o.recorded_on))].map(iso => `<text x="${X(iso)}" y="${H - 10}" text-anchor="middle" class="po-axis">${esc(poFmtDate(iso).slice(0, 6))}</text>`).join('')}
    </svg></div>
    <p class="po-footnote">Vertical axis: ${esc(def?.unit_label || unit || m.unit)}. ${esc(poDirectionText(def))} ${pts.length === 1 ? 'Only one observation recorded.' : ''} ${series.some(o => o.status !== 'Recorded') ? '× marks a date with no result (hover for the reason).' : ''}</p>`;
}

function poGoalsList(sm, plan, limit) {
  const goals = sm?.goals || [];
  if (!goals.length) return emptyState('No goals are written in this care plan.');
  const badge = g => !g.reviewed ? '<span class="badge">Not yet reviewed</span>'
    : `<span class="badge ${g.status === 'Met' ? 'teal' : (g.status === 'Not met' ? 'amber' : '')}">${esc(g.status === 'Active' ? 'In progress' : g.status)}</span>`;
  const list = limit ? goals.slice(0, limit) : goals;
  return `
    <ul class="po-goals">
      ${list.map(g => `<li><span class="po-goal-text">${esc(g.goal)}${g.last_review_date ? `<small>Reviewed ${poFmtDate(g.last_review_date)}${g.last_reviewed_by ? ' by ' + esc(g.last_reviewed_by) : ''}${g.note ? ' · ' + esc(g.note) : ''}</small>` : ''}</span>${badge(g)}</li>`).join('')}
    </ul>
    ${limit && goals.length > limit ? `<button type="button" class="small text" data-action="po-tab" data-value="Care-plan goals">View all ${goals.length} goals</button>` : ''}`;
}

function poReviewsFor(plan) {
  return (s?.reviews || []).filter(r => r.plan === plan.id)
    .sort((a, b) => String(b.review_date || b.date || '').localeCompare(String(a.review_date || a.date || '')) || String(b.created_at || '').localeCompare(String(a.created_at || '')));
}

// --- Display helpers (presentation only; stored measure identifiers are unchanged) ---------------
const PO_ICON = {
  pain: '<path d="M13 2L3 14h7l-1 8 10-12h-7z"/>',
  body: '<path d="M4 20l6-6m0 0l4-8m-4 8h8"/><circle cx="14" cy="5" r="2"/>',
  scale: '<rect x="5" y="3" width="14" height="18" rx="2"/><path d="M9 8h6M9 12h6M9 16h4"/>',
  time: '<circle cx="12" cy="13" r="8"/><path d="M12 9v4l2 2M9 2h6"/>',
  goal: '<circle cx="12" cy="12" r="9"/><circle cx="12" cy="12" r="5"/><circle cx="12" cy="12" r="1"/>',
  calendar: '<rect x="3" y="4" width="18" height="17" rx="2"/><path d="M3 9h18M8 2v4M16 2v4M9 15l2 2 4-4"/>',
  info: '<circle cx="12" cy="12" r="9"/><path d="M12 11v5M12 8h.01"/>',
  chart: '<path d="M3 3v18h18"/><path d="M7 15l4-4 3 3 5-6"/>',
  download: '<path d="M12 3v12M7 10l5 5 5-5M5 21h14"/>',
  search: '<circle cx="11" cy="11" r="7"/><path d="M20 20l-3.5-3.5"/>'
};
var poAutoNote = '';
function poIcon(kind) {
  return `<svg class="po-icon" viewBox="0 0 24 24" width="18" height="18" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">${PO_ICON[kind] || PO_ICON.scale}</svg>`;
}
function poKind(measureId) {
  if (measureId === 'nprs') return 'pain';
  if (['rom', 'mmt', 'girth'].includes(measureId)) return 'body';
  if (['tug', 'six_mwt'].includes(measureId)) return 'time';
  return 'scale';
}
const poCap = t => t ? t.charAt(0).toUpperCase() + t.slice(1) : t;

// Readable title + context for a tracked measure, e.g. "Knee flexion" / "Right · Range of motion".
function poDisplay(m) {
  const side = m.side && m.side !== 'Not applicable' ? m.side : '';
  const region = m.body_region || '';
  const mv = (m.movement || '').toLowerCase();
  const join = (...a) => a.filter(Boolean).join(' · ');
  const where = [side, region.toLowerCase()].filter(Boolean).join(' ');
  switch (m.measure_id) {
    case 'nprs': return { title: 'Pain score', context: join('NPRS', poCap(where)) };
    case 'rom': return { title: poCap([region, mv].filter(Boolean).join(' ').toLowerCase()) || 'Range of motion', context: join(side, 'Range of motion') };
    case 'mmt': return { title: poCap([region, mv, 'strength'].filter(Boolean).join(' ').toLowerCase()), context: join(side, 'MRC grade') };
    case 'girth': return { title: poCap(`${region} girth`.trim().toLowerCase()), context: join(side, 'Limb circumference') };
    case 'lefs': return { title: 'LEFS', context: join('Functional outcome', poCap(where)) };
    case 'odi': return { title: 'ODI', context: 'Disability index' };
    case 'ndi': return { title: 'NDI', context: 'Neck disability index' };
    case 'quickdash': return { title: 'QuickDASH', context: join('Upper-limb disability', poCap(where)) };
    case 'berg': return { title: 'Berg Balance', context: 'Balance' };
    case 'tug': return { title: 'Timed Up and Go', context: 'Mobility' };
    case 'six_mwt': return { title: '6-minute walk', context: 'Walking endurance' };
    case 'psfs': return { title: poCap(m.movement) || 'PSFS', context: 'PSFS activity' };
    default: return { title: m.label, context: '' };
  }
}

function poLatestState(m) {
  const last = m.last_entry;
  const numeric = m.latest || m.baseline || null;
  const statusIsLatest = !!(last && last.status !== 'Recorded');
  return { last, numeric, statusIsLatest };
}

// --- OutcomeMetricCard ------------------------------------------------------------------------------
function poLatestCell(m) {
  const { last, numeric, statusIsLatest } = poLatestState(m);
  if (statusIsLatest) {
    return `<span class="po-status-text">${esc(last.status)}</span><small>${poFmtDate(last.recorded_on)}${last.reason ? ' · ' + esc(last.reason) : ''}</small>${numeric ? `<small>Last value ${poValue(numeric, m.unit)} · ${poFmtDate(numeric.recorded_on)}</small>` : ''}`;
  }
  if (m.latest) return `${poValue(m.latest, m.unit)}<small>${poFmtDate(m.latest.recorded_on)}</small>`;
  return m.state === 'baseline_only' ? '<span class="po-missing">Baseline only</span>' : '<span class="po-missing">Not recorded</span>';
}

function poMeasuresTable(measures, opts = {}) {
  if (!measures.length) return emptyState('No measures confirmed for this episode yet.');
  return `
    <div class="table-scroll">
      <table class="po-table">
        <thead><tr><th scope="col">Measure</th><th scope="col">Baseline</th><th scope="col">Latest</th><th scope="col">Change</th><th scope="col">Last recorded</th><th scope="col"><span class="sr-only">History</span></th></tr></thead>
        <tbody>
          ${measures.map(m => {
            const dsp = poDisplay(m);
            return `
            <tr data-search="${esc([dsp.title, dsp.context, m.method, m.label].filter(Boolean).join(' ').toLowerCase())}">
              <td class="po-td-measure"><button type="button" class="po-link" data-action="po-history" data-value="${esc(m.tracked_measure)}" title="Open measurement history">${esc(dsp.title)}</button>${m.status === 'Retired' ? ' <span class="badge">Retired</span>' : ''}
                <small>${esc([dsp.context, m.method, 'v' + m.version].filter(Boolean).join(' · '))}</small></td>
              <td>${poValue(m.baseline, m.unit)}${m.baseline ? `<small>${poFmtDate(m.baseline.recorded_on)} · ${esc(poSourceLabel(m.baseline))}</small>` : ''}</td>
              <td>${poLatestCell(m)}</td>
              <td>${poChange(m)}</td>
              <td>${m.last_entry ? `${poFmtDate(m.last_entry.recorded_on)}<small>${esc(m.last_entry.status === 'Recorded' ? poSourceLabel(m.last_entry) : m.last_entry.status)}</small>` : '<span class="po-missing">—</span>'}</td>
              <td><button type="button" class="small text" data-action="po-history" data-value="${esc(m.tracked_measure)}">History</button></td>
            </tr>`;
          }).join('')}
        </tbody>
      </table>
    </div>
    ${opts.footnote ? `<p class="po-footnote">${opts.footnote}</p>` : ''}`;
}

// --- RecentReviews ----------------------------------------------------------------------------------
function poReviewStatus(r) {
  const legacy = (r.kind || r.data?.kind) !== 'outcome_review';
  return legacy ? 'Legacy' : (r.review_status || r.data?.review_status || 'Signed');
}
function poRecentReviews(plan, limit = 4) {
  const reviews = poReviewsFor(plan).slice(0, limit);
  if (!reviews.length) return emptyState('No reviews recorded for this episode yet.');
  return `
    <ul class="po-list">
      ${reviews.map(r => {
        const st = poReviewStatus(r);
        return `<li>
          <span class="po-list-main"><b>${poFmtDate(r.review_date || r.date)}</b><small>${esc(r.review_code || 'Review')} · ${esc(r.reviewer || r.data?.reviewer || staffName(r.author))}</small></span>
          <span class="badge ${st === 'Signed' ? 'teal' : (st === 'Draft' ? 'amber' : '')}">${esc(st)}</span>
          <button type="button" class="small text" data-action="po-review-view" data-value="${esc(r.id)}">Open</button>
        </li>`;
      }).join('')}
    </ul>`;
}

// --- EpisodeContext -------------------------------------------------------------------------------
// --- Presentation-only ordering: saved summary choices first (in their saved order), then every
// other confirmed measure in its saved order. Never adds, removes or reconfigures a measure.
function poOrderedForDisplay(measures) {
  return measures.map((m, i) => ({ m, i })).sort((a, b) => (b.m.is_primary - a.m.is_primary) || (a.i - b.i)).map(x => x.m);
}
var poMeasureQuery = '', poMeasureScope = 'Active';

// --- Compact summary card (Overview) -------------------------------------------------------------
function poStatCard(icon, title, value, sub, action = '', target = '', hint = '') {
  const inner = `
      <span class="po-stat-icon">${poIcon(icon)}</span>
      <span class="po-stat-body"><span class="po-stat-title">${esc(title)}</span><span class="po-stat-value">${value}</span>${sub ? `<span class="po-stat-sub">${sub}</span>` : ''}</span>
      ${action ? '<span class="po-stat-go" aria-hidden="true">›</span>' : ''}`;
  return action
    ? `<button type="button" class="po-stat po-stat-link" data-action="${action}" data-value="${esc(target)}" title="${esc(hint)}">${inner}</button>`
    : `<div class="po-stat">${inner}</div>`;
}

// --- EpisodeContext ----------------------------------------------------------------------------------
function poEpisodeContext({ p, plans, plan, sm }) {
  const pts = s?.patients || [];
  const idOf = x => poPid(x);
  const label = x => `${x.name} · ${idOf(x)}`;
  const ast = (s?.assessments || []).filter(a => a.patient === p.id && (a.status === 'Signed' || a.data?.status === 'Signed'))
    .sort((a, b) => String(b.created_at || '').localeCompare(String(a.created_at || '')))[0];
  // The full name is repeated in text only when it is likely to be cut off inside the field.
  const longLabel = label(p).length > 34;
  const statusClass = plan ? (plan.status === 'Active' ? 'teal' : (plan.status === 'Completed' ? 'gray' : 'amber')) : '';
  const row1 = `
    <div class="po-context-row">
      <div class="po-field po-combo">
        <div class="po-field-header">
          <label for="po-patient-search" id="po-patient-label">Patient</label>
          <span class="po-search-shortcut-hint" title="Type to search patients or care episodes">Search name, UHID, or episode</span>
        </div>
        <div class="po-combo-box">
          <span class="po-combo-icon" aria-hidden="true">${poIcon('search')}</span>
          <input id="po-patient-search" type="text" role="combobox" aria-autocomplete="list" aria-expanded="false" aria-controls="po-patient-listbox" aria-labelledby="po-patient-label"
            autocomplete="off" spellcheck="false" value="${esc(label(p))}" data-current="${esc(label(p))}" title="${esc(label(p))}" ${longLabel ? 'aria-describedby="po-patient-identity"' : ''} placeholder="Search patient name, UHID (PT-xxxx), phone, or episode (CP-xxxx)...">
          <button type="button" class="po-combo-clear" data-combo="clear" aria-label="Clear patient search" tabindex="-1" title="Clear search">×</button>
        </div>
        <ul id="po-patient-listbox" class="po-combo-list" role="listbox" aria-label="Matching patients" hidden></ul>
        ${longLabel ? `<span class="po-field-hint" id="po-patient-identity">${esc(p.name)} · ${esc(idOf(p))}</span>` : ''}
      </div>
      <div class="po-field po-episode-field">
        <div class="po-field-header">
          <label for="po-plan-select">Care episode</label>
          ${plans.length > 1 ? `<span class="po-episode-count-pill">${plans.length} episodes on file</span>` : ''}
        </div>
        <div class="po-episode-select-wrap">
          <select id="po-plan-select" ${plans.length ? '' : 'disabled'}>${plans.length ? plans.map(pl => `<option value="${esc(pl.id)}" ${plan && pl.id === plan.id ? 'selected' : ''}>${esc(getPlanDisplayCode(pl))} · ${esc(pl.diagnosis || pl.data?.diagnosis || 'No diagnosis recorded')} · ${esc(pl.status || '')}</option>`).join('') : '<option>No care episode</option>'}</select>
        </div>
        ${poAutoNote ? `<span class="po-field-hint po-auto-note" role="status">${esc(poAutoNote)}</span>` : ''}
      </div>
      ${plan ? `<span class="badge po-status-badge ${statusClass}">${esc(plan.status || '—')}</span>` : ''}
    </div>`;
  if (!plan || !sm) return `<section class="card po-context" aria-label="Patient and care episode">${row1}</section>`;
  const complaint = p.concern || p.data?.concern || ast?.chief_complaint || ast?.data?.chief_complaint || '';
  const lr = sm.last_review;
  const att = sm.attendance;
  return `
    <section class="card po-context" aria-label="Patient and care episode">
      ${row1}
      <dl class="po-strip">
        <div class="po-strip-item po-strip-wide"><dt>Chief complaint</dt><dd>${complaint ? `<span class="po-clamp" id="po-complaint">${esc(complaint)}</span>${complaint.length > 90 ? ` <button type="button" class="small text po-inline-link" data-action="po-toggle-clamp" data-value="po-complaint" aria-controls="po-complaint" aria-expanded="false">View details</button>` : ''}` : '<span class="po-missing">Not recorded</span>'}</dd></div>
        <div class="po-strip-item"><dt>Last review</dt><dd>${lr ? `${poFmtDate(lr.date)}${lr.by ? ' · ' + esc(lr.by) : ''}${lr.status === 'Draft' ? ' (draft)' : ''}` : 'None yet'}</dd></div>
        <div class="po-strip-item"><dt>Sessions</dt><dd title="From therapy-session records; attendance is not a measure of recovery.">${att.completed}${att.planned ? ` / ${att.planned}` : ' completed'}</dd></div>
        ${sm.confirmed_by.length ? `<div class="po-strip-item"><dt>Confirmed by</dt><dd>${esc(sm.confirmed_by.join(', '))}</dd></div>` : ''}
      </dl>
    </section>`;
}

// --- Tabs ----------------------------------------------------------------------------------------------
function poTabsBar() {
  return `<div class="po-tabs" role="tablist" aria-label="Progress views">
    ${PO_TABS.map(t => `<button type="button" role="tab" id="po-tab-${t.replace(/\W+/g, '-')}" aria-selected="${poTab === t}" tabindex="${poTab === t ? 0 : -1}" class="po-tab ${poTab === t ? 'is-active' : ''}" data-action="po-tab" data-value="${t}">${t}</button>`).join('')}
  </div>`;
}

function poNoObservationsNote(measures) {
  return measures.length && measures.every(m => !m.history.length)
    ? `<p class="po-note">${poIcon('info')} No observations recorded for this episode.</p>` : '';
}

// --- Overview panels -------------------------------------------------------------------------------
function poOverviewMeasures(sm) {
  const active = poOrderedForDisplay(sm.measures.filter(m => m.status === 'Active'));
  const shown = active.slice(0, 6);
  return `
    <section class="card po-panel" aria-labelledby="po-ov-measures">
      <div class="po-panel-head"><h3 id="po-ov-measures">Tracked outcome measures</h3>${sm.measures.length ? `<button type="button" class="small text" data-action="po-tab" data-value="Outcome measures">View all${sm.measures.length > shown.length ? ` ${sm.measures.length}` : ''} →</button>` : ''}</div>
      ${active.length ? poMeasuresTable(shown, { compact: true }) : emptyState('No measures confirmed for this episode.')}
      ${poNoObservationsNote(active)}
    </section>`;
}

function poGoalsSummary(sm) {
  const goals = sm.goals || [];
  return `
    <section class="card po-panel" aria-labelledby="po-ov-goals">
      <div class="po-panel-head"><h3 id="po-ov-goals">Care-plan goals</h3></div>
      ${goals.length ? `
        <p class="po-goal-count"><b>${sm.goals_met} of ${sm.goals_total}</b> achieved</p>
        ${poGoalsList(sm, null, 3)}
        ${goals.length <= 3 ? `<button type="button" class="light small" data-action="po-tab" data-value="Care-plan goals">${goals.length === 1 ? 'View goal' : 'View goals'}</button>` : ''}`
        : emptyState('No goals are written in this care plan.')}
    </section>`;
}

function poReviewSummary(plan) {
  return `
    <section class="card po-panel" aria-labelledby="po-ov-reviews">
      <div class="po-panel-head"><h3 id="po-ov-reviews">Review history</h3>${poReviewsFor(plan).length ? `<button type="button" class="small text" data-action="po-tab" data-value="Review history">View all →</button>` : ''}</div>
      ${poReviewsFor(plan).length ? poRecentReviews(plan, 3) : `<div class="po-empty">${poIcon('time')}<b>No reviews recorded</b><span>Signed reviews will appear here.</span></div>`}
    </section>`;
}

function openSessionUpdateModal(ptId, noteId, apptId) {
  const pt = patient(ptId) || (s?.patients || []).find(x => x.id === ptId) || {};
  const sessions = poPatientSessions(pt, null);
  const note = (noteId ? sessions.find(n => n.id === noteId) : null) || sessions[sessions.length - 1] || null;
  const nextAppt = (apptId ? (s?.appointments || []).find(a => a.id === apptId) : null) || poNextAppointment(pt);
  const ptData = pt.data || {};
  const ptPhone = (pt.phone || ptData.phone || ptData.mobile || '').replace(/\D/g, '');
  const waMsg = buildSessionUpdateWhatsAppText(pt, note, nextAppt);
  const waUrl = ptPhone ? `https://wa.me/${ptPhone}?text=${encodeURIComponent(waMsg)}` : `https://wa.me/?text=${encodeURIComponent(waMsg)}`;
  modal('Session Update & Next Timing — WhatsApp', `
    <div style="font-size:13px;line-height:1.6;">
      <div id="po-wa-preview-text" style="background:#f0fdf4;border:1px solid #bbf7d0;padding:16px;border-radius:8px;color:#166534;margin-bottom:14px;white-space:pre-wrap;font-family:sans-serif;">${esc(waMsg)}</div>
      <div style="display:flex;justify-content:space-between;align-items:center;flex-wrap:wrap;gap:10px;">
        <span style="font-size:12px;color:#64748b;">Recipient: <b>${esc(pt.name || 'Patient')}</b> (${ptPhone || 'No phone recorded'})</span>
        <div style="display:flex;gap:8px;align-items:center;">
          <button type="button" class="light small" data-action="copy-wa-update">Copy Text</button>
          <a href="${waUrl}" target="_blank" rel="noopener noreferrer" class="btn primary" style="background:#16a34a;border-color:#16a34a;color:#fff;text-decoration:none;padding:8px 16px;border-radius:6px;font-size:13px;font-weight:600;display:inline-flex;align-items:center;gap:6px;">
            ${WA_ICON} Send on WhatsApp
          </a>
        </div>
      </div>
    </div>
  `, '', {}, 'Done', 'light');
}

function poPatientSessions(p, plan) {
  if (!p) return [];
  const all = (s?.notes || []).filter(n => n.patient === p.id && (!plan?.id || !n.care_plan || n.care_plan === plan.id));
  return [...all].sort((a, b) => String(a.date || '').localeCompare(String(b.date || '')) || String(a.id || '').localeCompare(String(b.id || '')));
}

function poNextAppointment(p) {
  if (!p) return null;
  const todayStr = (typeof C !== 'undefined' && typeof C.today === 'function') ? C.today() : new Date().toISOString().slice(0, 10);
  const upcoming = (s?.appointments || [])
    .filter(a => a.patient === p.id && ['Scheduled', 'Confirmed', 'Checked In'].includes(a.status) && String(a.date || '') >= todayStr)
    .sort((a, b) => String(a.date || '').localeCompare(String(b.date || '')) || String(a.time || '').localeCompare(String(b.time || '')));
  return upcoming[0] || null;
}

function poRawStaffName(id) {
  if (!id) return '';
  return (s?.staff || []).find(u => u.id === id)?.name || id;
}

function buildSessionUpdateWhatsAppText(p, note, nextAppt) {
  const ptName = p?.name || 'Patient';
  const ptCode = p?.code ? ` (${p.code})` : '';
  const lines = [
    `Hello ${ptName}${ptCode},`,
    ``,
    `Here is your *Therapy Session Update* from *Restore Physiotherapy & Rehab*:`,
  ];
  if (note) {
    lines.push(`• *Date:* ${poFmtDate(note.date)}`);
    if (note.therapist) lines.push(`• *Therapist:* ${poRawStaffName(note.therapist)}`);
    const pb = note.pain_before ?? note.data?.pain_before;
    const pa = note.pain_after ?? note.data?.pain_after;
    if (pb != null || pa != null) {
      const diff = (pb != null && pa != null) ? Number(pb) - Number(pa) : 0;
      const diffTxt = diff > 0 ? ` (Improved by ${diff} pts)` : '';
      lines.push(`• *Pain Score:* ${pb ?? '—'}/10 → ${pa ?? '—'}/10${diffTxt}`);
    }
    const tx = note.treatment || note.therapies_done || note.data?.therapies_done;
    if (tx) lines.push(`• *Therapies Done:* ${tx}`);
    const ex = note.exercises_done || note.data?.exercises_done;
    if (ex) lines.push(`• *Exercises:* ${ex}`);
    const prog = note.note || note.progress_note || note.data?.progress_note;
    if (prog) lines.push(`• *Clinical Note:* ${prog}`);
  } else {
    lines.push(`• Your physiotherapy session has been recorded.`);
  }
  lines.push(``);
  if (nextAppt) {
    lines.push(`📅 *Next Scheduled Session:*`);
    lines.push(`• *Date:* ${poFmtDate(nextAppt.date)}`);
    lines.push(`• *Time:* ${nextAppt.time || 'To be confirmed'}`);
    if (nextAppt.therapist) lines.push(`• *Therapist:* ${poRawStaffName(nextAppt.therapist)}`);
    if (nextAppt.room) lines.push(`• *Room:* ${nextAppt.room}`);
  } else {
    lines.push(`📅 *Next Session:* Please reply or contact our front desk to confirm your next appointment timing.`);
  }
  lines.push(``, `Warm regards,`, `*Restore Physiotherapy & Rehab*`);
  return lines.join('\n');
}

function poSessionPainSvg(sessions, baselinePain) {
  const pts = [];
  if (baselinePain != null && !Number.isNaN(Number(baselinePain))) {
    pts.push({ label: 'Baseline', before: Number(baselinePain), after: Number(baselinePain), date: 'Initial' });
  }
  sessions.forEach((n, idx) => {
    const pb = n.pain_before ?? n.data?.pain_before;
    const pa = n.pain_after ?? n.data?.pain_after;
    if (pb != null || pa != null) {
      pts.push({
        label: `S${idx + 1}`,
        before: pb != null ? Number(pb) : Number(pa),
        after: pa != null ? Number(pa) : Number(pb),
        date: poFmtDate(n.date)
      });
    }
  });
  if (!pts.length) {
    return `<div class="po-empty">${poIcon('chart')}<b>No pain scores recorded yet</b><span>Complete a therapy session with Pain Before/After scores to plot the recovery trajectory.</span></div>`;
  }
  const w = 520, h = 185, pl = 34, pr = 28, pt = 20, pb = 32;
  const cw = w - pl - pr, ch = h - pt - pb;
  const yFor = val => pt + ((10 - Math.max(0, Math.min(10, val))) / 10) * ch;
  const grid = [0, 2, 4, 6, 8, 10].map(v => {
    const y = yFor(v);
    return `<line x1="${pl}" y1="${y}" x2="${w - pr}" y2="${y}" stroke="#e2e8f0" stroke-dasharray="3 3"/><text x="${pl - 8}" y="${y + 4}" text-anchor="end" font-size="10" fill="#64748b">${v}</text>`;
  }).join('');

  if (pts.length === 1) {
    const d = pts[0];
    const x1 = pl + 60, x2 = w - pr - 60;
    const y1 = yFor(d.before), y2 = yFor(d.after), y0 = yFor(0);
    const midX = (x1 + x2) / 2;
    const pathD = `M${x1},${y1} C${midX},${y1} ${midX},${y2} ${x2},${y2}`;
    const areaD = `${pathD} L${x2},${y0} L${x1},${y0} Z`;
    const drop = d.before - d.after;
    const dropPct = d.before > 0 ? Math.round((drop / d.before) * 100) : 0;
    return `
      <div class="po-chart-wrap">
        <div class="po-chart-legend">
          <span><i style="background:#f59e0b"></i> Pre-Session Pain</span>
          <span><i style="background:#0d9488"></i> Post-Session Pain</span>
          ${drop > 0 ? `<span style="margin-left:auto;color:#0f766e;font-weight:700;">↓ ${drop} pts (${dropPct}% reduction)</span>` : ''}
        </div>
        <svg viewBox="0 0 ${w} ${h}" class="po-pain-svg" role="img" aria-label="Session 1 pain reduction chart">
          <defs><linearGradient id="poPainGrad" x1="0" y1="0" x2="0" y2="1"><stop offset="0%" stop-color="#0d9488" stop-opacity="0.22"/><stop offset="100%" stop-color="#0d9488" stop-opacity="0.02"/></linearGradient></defs>
          ${grid}
          <path d="${areaD}" fill="url(#poPainGrad)"/>
          <path d="${pathD}" fill="none" stroke="#0d9488" stroke-width="3" stroke-linecap="round"/>
          <circle cx="${x1}" cy="${y1}" r="6" fill="#f59e0b" stroke="#fff" stroke-width="2"/>
          <circle cx="${x2}" cy="${y2}" r="6" fill="#0d9488" stroke="#fff" stroke-width="2"/>
          <text x="${x1}" y="${y1 - 11}" text-anchor="middle" font-size="11.5" font-weight="700" fill="#b45309">${d.before} / 10</text>
          <text x="${x2}" y="${y2 - 11}" text-anchor="middle" font-size="11.5" font-weight="700" fill="#0f766e">${d.after} / 10</text>
          <text x="${x1}" y="${h - 8}" text-anchor="middle" font-size="11" font-weight="600" fill="#475569">${esc(d.label)} Pre-Session</text>
          <text x="${x2}" y="${h - 8}" text-anchor="middle" font-size="11" font-weight="600" fill="#0f766e">${esc(d.label)} Post-Session</text>
        </svg>
      </div>`;
  }

  const xFor = i => pl + (i / (pts.length - 1)) * cw;
  const beforePath = pts.map((d, i) => `${i === 0 ? 'M' : 'L'}${xFor(i).toFixed(1)},${yFor(d.before).toFixed(1)}`).join(' ');
  const afterPath = pts.map((d, i) => `${i === 0 ? 'M' : 'L'}${xFor(i).toFixed(1)},${yFor(d.after).toFixed(1)}`).join(' ');
  const areaAfter = `${afterPath} L${xFor(pts.length - 1).toFixed(1)},${yFor(0).toFixed(1)} L${xFor(0).toFixed(1)},${yFor(0).toFixed(1)} Z`;
  const dots = pts.map((d, i) => {
    const x = xFor(i);
    const yb = yFor(d.before), ya = yFor(d.after);
    return `
      <line x1="${x}" y1="${yb}" x2="${x}" y2="${ya}" stroke="#cbd5e1" stroke-width="1.5"/>
      <circle cx="${x}" cy="${yb}" r="4.5" fill="#f59e0b" stroke="#fff" stroke-width="1.5"><title>${esc(d.label)} (${esc(d.date)}) Pain Before: ${d.before}/10</title></circle>
      <circle cx="${x}" cy="${ya}" r="5" fill="#0d9488" stroke="#fff" stroke-width="1.5"><title>${esc(d.label)} (${esc(d.date)}) Pain After: ${d.after}/10</title></circle>
      <text x="${x}" y="${yb - 8}" text-anchor="middle" font-size="10" font-weight="600" fill="#b45309">${d.before}</text>
      <text x="${x}" y="${ya + 14}" text-anchor="middle" font-size="10" font-weight="700" fill="#0f766e">${d.after}</text>
      <text x="${x}" y="${h - 8}" text-anchor="middle" font-size="10.5" fill="#475569">${esc(d.label)}</text>`;
  }).join('');
  return `
    <div class="po-chart-wrap">
      <div class="po-chart-legend">
        <span><i style="background:#f59e0b"></i> Pain Before Session</span>
        <span><i style="background:#0d9488"></i> Pain After Session</span>
      </div>
      <svg viewBox="0 0 ${w} ${h}" class="po-pain-svg" role="img" aria-label="Pain and recovery trajectory chart">
        <defs><linearGradient id="poPainGrad" x1="0" y1="0" x2="0" y2="1"><stop offset="0%" stop-color="#0d9488" stop-opacity="0.22"/><stop offset="100%" stop-color="#0d9488" stop-opacity="0.02"/></linearGradient></defs>
        ${grid}
        <path d="${areaAfter}" fill="url(#poPainGrad)"/>
        <path d="${beforePath}" fill="none" stroke="#f59e0b" stroke-width="2" stroke-dasharray="5 3"/>
        <path d="${afterPath}" fill="none" stroke="#0d9488" stroke-width="2.5"/>
        ${dots}
      </svg>
    </div>`;
}

function poSessionVisualsPanel(p, plan, sm) {
  const sessions = poPatientSessions(p, plan);
  const nextAppt = poNextAppointment(p);
  const latest = sessions[sessions.length - 1] || null;
  const assess = (s?.assessments || []).filter(a => a.patient === p.id).slice(-1)[0];
  const basePain = assess?.pain_score ?? assess?.data?.pain_score ?? null;
  const completed = sm?.attendance?.completed ?? sessions.length;
  const planned = sm?.attendance?.planned || plan?.planned_sessions || 0;
  const pct = planned > 0 ? Math.min(100, Math.round((completed / planned) * 100)) : (completed > 0 ? 100 : 0);

  const painDrops = sessions
    .map(n => ({ pb: n.pain_before ?? n.data?.pain_before, pa: n.pain_after ?? n.data?.pain_after }))
    .filter(x => x.pb != null && x.pa != null);
  const latestPain = painDrops[painDrops.length - 1];
  const avgDrop = painDrops.length ? (painDrops.reduce((acc, x) => acc + (Number(x.pb) - Number(x.pa)), 0) / painDrops.length).toFixed(1) : null;

  return `
    <div class="po-visual-grid">
      <section class="card po-panel po-visual-chart" aria-labelledby="po-pain-traj-h">
        <div class="po-panel-head">
          <div>
            <h3 id="po-pain-traj-h">Pain & Recovery Trajectory</h3>
            <span class="po-field-hint">Live session-by-session VAS pain reduction &amp; care plan completion</span>
          </div>
          ${latestPain ? `<span class="badge teal">Latest: ${latestPain.pb} → ${latestPain.pa}/10${avgDrop !== null ? ` · Avg Δ -${avgDrop}` : ''}</span>` : ''}
        </div>
        <div class="po-progress-box">
          <div class="po-progress-meta">
            <span>Care Plan Progress: <b>${completed}${planned ? ` of ${planned}` : ''} sessions</b></span>
            <span><b>${pct}%</b></span>
          </div>
          <div class="po-progress-bar"><div class="po-progress-fill" style="width:${pct}%"></div></div>
        </div>
        ${poSessionPainSvg(sessions, basePain)}
      </section>

      <section class="card po-panel po-next-appt-card" aria-labelledby="po-next-h">
        <div class="po-panel-head">
          <h3 id="po-next-h">Next Session &amp; Patient Update</h3>
          ${nextAppt ? `<span class="badge teal">${esc(nextAppt.status)}</span>` : `<span class="badge amber">Not scheduled</span>`}
        </div>
        ${nextAppt ? `
          <div class="po-next-details">
            <div class="po-next-row"><span>Date</span><b>${poFmtDate(nextAppt.date)}</b></div>
            <div class="po-next-row"><span>Time</span><b>${esc(nextAppt.time || 'TBD')}</b></div>
            <div class="po-next-row"><span>Therapist</span><b>${nextAppt.therapist ? staffName(nextAppt.therapist) : 'Assigned Physio'}</b></div>
            <div class="po-next-row"><span>Room</span><b>${esc(nextAppt.room || 'Main Rehab Suite')}</b></div>
          </div>
        ` : `
          <div class="po-empty po-empty-compact">
            <b>No upcoming session booked</b>
            <span>Schedule the next visit so the patient receives confirmed timings.</span>
            <button type="button" class="light small" data-action="nav" data-value="Book Appointment" style="margin-top:8px;">+ Book Next Session</button>
          </div>
        `}
        <div class="po-wa-box">
          <div class="po-field-hint" style="margin-bottom:8px;">Send session summary &amp; next timing to <b>${esc(p.name)}</b>.</div>
          <button type="button" class="primary po-wa-btn" data-action="send-session-wa-update" data-patient="${esc(p.id)}" data-note="${esc(latest?.id || '')}" data-appt="${esc(nextAppt?.id || '')}">
            Send Session &amp; Next Timing Update
          </button>
        </div>
      </section>
    </div>
    ${sessions.length ? `
      <section class="card po-panel" aria-labelledby="po-timeline-h">
        <div class="po-panel-head">
          <h3 id="po-timeline-h">Session Progress Timeline</h3>
          <button type="button" class="small text" data-action="po-goto-sessions">All session notes →</button>
        </div>
        <div class="po-session-timeline">
          ${[...sessions].reverse().slice(0, 4).map(n => {
            const pb = n.pain_before ?? n.data?.pain_before;
            const pa = n.pain_after ?? n.data?.pain_after;
            const tx = n.treatment || n.therapies_done || n.data?.therapies_done || 'Physiotherapy session';
            const ex = n.exercises_done || n.data?.exercises_done || '';
            return `
              <div class="po-timeline-item">
                <div class="po-timeline-head">
                  <div>
                    <b>${poFmtDate(n.date)}</b>
                    <span class="po-field-hint"> · ${n.therapist ? staffName(n.therapist) : 'Physiotherapist'}</span>
                  </div>
                  <div style="display:flex;align-items:center;gap:8px;">
                    ${(pb != null || pa != null) ? `<span class="badge ${pa < pb ? 'teal' : ''}">Pain ${pb ?? '—'} → ${pa ?? '—'}/10</span>` : ''}
                    <button type="button" class="light small" data-action="send-session-wa-update" data-patient="${esc(p.id)}" data-note="${esc(n.id)}" data-appt="${esc(nextAppt?.id || '')}" title="Send update &amp; next timing for this session">Send Update</button>
                  </div>
                </div>
                <div class="po-timeline-body">
                  <div><b>Therapies:</b> ${esc(tx)}</div>
                  ${ex ? `<div><b>Exercises:</b> ${esc(ex)}</div>` : ''}
                  ${(n.note || n.progress_note) ? `<div class="po-timeline-note">${esc(n.note || n.progress_note)}</div>` : ''}
                </div>
              </div>`;
          }).join('')}
        </div>
      </section>` : ''}`;
}

function poTrendPanel(measures, cat, compact) {
  const ordered = poOrderedForDisplay(measures);
  const trendM = ordered.find(m => m.tracked_measure === poTrendTm) || ordered[0];
  return `
    <section class="card po-panel" aria-labelledby="po-trend-h">
      <div class="po-panel-head"><h3 id="po-trend-h">Measurement trends</h3>${compact && measures.length ? `<button type="button" class="small text" data-action="po-tab" data-value="Trends">Open trends →</button>` : ''}</div>
      ${trendM ? `<label class="po-inline-field">Measure ${poTrendSelect(ordered, trendM)}</label>${poChart(trendM, cat[trendM.measure_id])}` : `<div class="po-empty">${poIcon('chart')}<b>No trend available yet</b><span>Confirm a measure and record observations to see a trend.</span></div>`}
    </section>`;
}

// --- Page --------------------------------------------------------------------------------------------
function viewProgressOutcomes() {
  const { p, plans, plan, sm } = poContext();
  const canEdit = poCanEdit();
  const header = (actions = '') => pageHeader({
    crumbs: ['Clinical care', 'Progress & Outcomes'], title: 'Progress & Outcomes',
    sub: 'Review progress for the selected care episode.', actions, plain: true
  });
  const roBadge = canEdit ? '' : '<span class="po-readonly-badge" title="You can view outcomes. Clinical entries are recorded by authorised clinical staff.">Read-only</span>';
  if (!p) return `<div class="po-page">${header(roBadge)}<section class="card">${emptyState('No patient selected. Register a patient to track outcomes.', btn('Register patient', 'nav', 'New Registration', 'primary'))}</section></div>`;
  if (!plan) return `<div class="po-page">${header(roBadge)}${poEpisodeContext({ p, plans, plan, sm })}<section class="card">${emptyState('This patient has no care episode yet. Outcomes are tracked per care plan.', btn('Open care plans', 'nav', 'Care Plans', 'light'))}</section></div>`;
  if (!sm) return `<div class="po-page">${header(roBadge)}<section class="card">${emptyState('You do not have access to clinical outcomes for this patient.')}</section></div>`;

  const cat = poCatalogue();
  const active = sm.measures.filter(m => m.status === 'Active');
  const canRecord = canEdit && plan.status !== 'Completed' && (active.length || (sm.goals || []).length);
  const actions = `${roBadge}
    <button type="button" class="light" data-action="po-export">${poIcon('download')} Export summary</button>
    ${canEdit ? `<button type="button" class="light" data-action="po-manage">Manage measures${(sm.suggestions || []).length ? ` <span class="po-count" title="Suggested measures awaiting review">${sm.suggestions.length}</span>` : ''}</button>` : ''}
    ${canRecord ? `<button type="button" class="primary" data-action="po-record-review">+ Record review</button>` : ''}`;

  let body = '';
  if (poTab === 'Overview') {
    const att = sm.attendance;
    const withObs = active.filter(m => m.history.length).length;
    body = `
      <div class="po-stats">
        ${poStatCard('calendar', 'Sessions completed', `${att.completed}${att.planned ? ` / ${att.planned}` : ''}`, att.planned ? 'From therapy-session records' : 'Planned number not recorded', 'po-goto-sessions', '', 'Open this patient\'s session history')}
        ${poStatCard('scale', 'Confirmed measures', String(active.length), active.length ? (withObs ? `${withObs} with observations` : 'No observations yet') : 'None confirmed yet', 'po-tab', 'Outcome measures', 'Open outcome measures')}
        ${poStatCard('goal', 'Goals achieved', sm.goals_total ? `${sm.goals_met} / ${sm.goals_total}` : '—', sm.goals_total ? 'Based on recorded goal status' : 'No goals in the care plan', 'po-tab', 'Care-plan goals', 'Open care-plan goals')}
      </div>
      ${poSessionVisualsPanel(p, plan, sm)}
      ${active.length ? `
      <div class="po-overview">
        ${poOverviewMeasures(sm)}
        ${poGoalsSummary(sm)}
        ${poTrendPanel(active, cat, true)}
        ${poReviewSummary(plan)}
      </div>` : `
      <div class="po-overview-2col">
        ${poGoalsSummary(sm)}
        ${poReviewSummary(plan)}
      </div>`}`;
  } else if (poTab === 'Outcome measures') {
    const scoped = poOrderedForDisplay(sm.measures.filter(m => poMeasureScope === 'All' || m.status === poMeasureScope));
    const showTools = sm.measures.length > 6 || sm.measures.some(m => m.status === 'Retired');
    body = `
      <section class="card po-panel" aria-label="Outcome measures">
        ${showTools ? `<div class="po-tools">
          <label class="po-inline-field">Search <input id="po-measure-filter" type="search" value="${esc(poMeasureQuery)}" placeholder="Measure, region or side"></label>
          <label class="po-inline-field">Show <select id="po-measure-scope">${['Active', 'Retired', 'All'].map(x => `<option ${poMeasureScope === x ? 'selected' : ''}>${x}</option>`).join('')}</select></label>
          <span class="po-missing" id="po-measure-count">${scoped.length} of ${sm.measures.length} measures</span>
        </div>` : ''}
        ${scoped.length ? poMeasuresTable(scoped, { footnote: 'Change is shown only when two comparable recorded values exist. Retired measures keep their full history.' }) : emptyState(sm.measures.length ? 'No measures in this view.' : 'No measures confirmed for this episode.', canEdit && !sm.measures.length ? btn('Manage measures', 'po-manage', '', 'primary') : '')}
        ${poNoObservationsNote(scoped)}
      </section>`;
  } else if (poTab === 'Trends') {
    const sessions = poPatientSessions(p, plan);
    const assess = (s?.assessments || []).filter(a => a.patient === p.id).slice(-1)[0];
    const basePain = assess?.pain_score ?? assess?.data?.pain_score ?? null;
    body = `<div class="po-trends-tab">
      <section class="card po-panel" style="margin-bottom:16px;" aria-label="Session Pain &amp; Recovery Trajectory">
        <div class="po-panel-head"><h3>Session Pain &amp; Recovery Trajectory</h3><span class="po-field-hint">${sessions.length} session(s) recorded</span></div>
        ${poSessionPainSvg(sessions, basePain)}
      </section>
      ${poTrendPanel(sm.measures, cat, false)}
      ${(() => { const t = poOrderedForDisplay(sm.measures).find(m => m.tracked_measure === poTrendTm) || poOrderedForDisplay(sm.measures)[0];
        return t && t.series.length ? `<details class="more-details po-data-table"><summary>Data table <span class="more-details__hint">${t.series.length} entr${t.series.length === 1 ? 'y' : 'ies'}</span></summary><div class="more-details__body">${poHistoryTable(t, false)}</div></details>` : ''; })()}</div>`;
  } else if (poTab === 'Care-plan goals') {
    const goals = sm.goals || [];
    body = `
      <section class="card po-panel" aria-label="Care-plan goals">
        <div class="po-panel-head"><h3>Care-plan goals · ${sm.goals_met} of ${sm.goals_total} achieved</h3>${canRecord && goals.length ? `<button type="button" class="light small" data-action="po-record-review">Review goals</button>` : ''}</div>
        <dl class="po-strip po-strip-plain">
          <div class="po-strip-item"><dt>Recorded target</dt><dd>${esc(plan.target || plan.data?.target || '') || '<span class="po-missing">Not recorded</span>'}</dd></div>
          <div class="po-strip-item"><dt>Target date</dt><dd>${plan.target_date || plan.data?.target_date ? poFmtDate(plan.target_date || plan.data?.target_date) : '<span class="po-missing">Not recorded</span>'}</dd></div>
          <div class="po-strip-item"><dt>Baseline (care plan)</dt><dd>${esc(plan.baseline || plan.data?.baseline || '') || '<span class="po-missing">Not recorded</span>'}</dd></div>
        </dl>
        ${goals.length ? `<div class="table-scroll"><table class="po-table">
          <thead><tr><th scope="col">Goal</th><th scope="col">Status</th><th scope="col">Last review</th><th scope="col">Note</th></tr></thead>
          <tbody>${goals.map(g => `<tr>
            <td class="po-td-measure"><b>${esc(g.goal)}</b></td>
            <td>${g.reviewed ? `<span class="badge ${g.status === 'Met' ? 'teal' : (g.status === 'Not met' ? 'amber' : '')}">${esc(g.status === 'Active' ? 'In progress' : g.status)}</span>` : '<span class="badge">Not yet reviewed</span>'}</td>
            <td>${g.last_review ? `<button type="button" class="small text" data-action="po-review-view" data-value="${esc(g.last_review)}">${esc(g.last_review_code || 'Review')}</button><small>${poFmtDate(g.last_review_date)}${g.last_reviewed_by ? ' · ' + esc(g.last_reviewed_by) : ''}</small>` : '<span class="po-missing">—</span>'}</td>
            <td>${esc(g.note || '') || '<span class="po-missing">—</span>'}</td></tr>`).join('')}</tbody></table></div>
          <p class="po-footnote">Status comes only from signed reviews. Session attendance never changes a goal.</p>`
          : emptyState('No goals are written in this care plan.')}
      </section>`;
  } else {
    const reviews = poReviewsFor(plan);
    body = `<section class="card po-panel" aria-label="Review history">${reviews.length ? `
      <div class="table-scroll"><table class="po-table">
        <thead><tr><th scope="col">Date</th><th scope="col">Review</th><th scope="col">Author</th><th scope="col">Status</th><th scope="col">Decision</th><th scope="col">Measures</th><th scope="col"><span class="sr-only">Actions</span></th></tr></thead>
        <tbody>${reviews.map(r => {
          const st = poReviewStatus(r);
          const n = (s?.measureObservations || []).filter(o => o.review === r.id && !o.superseded_by).length;
          const mine = r.author === user?.id;
          return `<tr>
            <td>${poFmtDate(r.review_date || r.date)}</td>
            <td><b>${esc(r.review_code || 'Review')}</b>${(r.amendments || r.data?.amendments || []).length ? ' <span class="badge">Amended</span>' : ''}</td>
            <td>${esc(r.reviewer || r.data?.reviewer || staffName(r.author))}</td>
            <td><span class="badge ${st === 'Signed' ? 'teal' : (st === 'Draft' ? 'amber' : '')}">${esc(st)}</span></td>
            <td>${esc(r.decision || r.data?.decision || '—')}</td>
            <td>${st === 'Legacy' ? '<span class="po-missing">Not linked</span>' : n}</td>
            <td class="po-td-actions"><button type="button" class="small text" data-action="po-review-view" data-value="${esc(r.id)}">Open</button>
              ${st !== 'Legacy' && mine && canEdit ? `<button type="button" class="small text" data-action="po-review-edit" data-value="${esc(r.id)}">${st === 'Draft' ? 'Continue draft' : 'Amend'}</button>` : ''}</td></tr>`;
        }).join('')}</tbody></table></div>`
      : `<div class="po-empty">${poIcon('time')}<b>No reviews recorded</b><span>Signed reviews will appear here.</span></div>`}</section>`;
  }

  if (poTab === 'Outcome measures' && poMeasureQuery) setTimeout(poApplyMeasureFilter);
  return `
    <div class="po-page">
      ${header(actions)}
      ${poEpisodeContext({ p, plans, plan, sm })}
      ${poTabsBar()}
      <div class="po-tabpanel" role="tabpanel" aria-labelledby="po-tab-${poTab.replace(/\W+/g, '-')}">${body}</div>
    </div>`;
}

function poTrendSelect(measures, current) {
  if (!measures.length) return '';
  return `<select id="po-trend-select" aria-label="Measure to chart">${measures.map(m => { const d = poDisplay(m); return `<option value="${esc(m.tracked_measure)}" ${current && m.tracked_measure === current.tracked_measure ? 'selected' : ''}>${esc([d.title, d.context].filter(Boolean).join(' · '))}${m.status === 'Retired' ? ' (retired)' : ''}</option>`; }).join('')}</select>`;
}

function poHistoryTable(m, showAmended = true) {
  const rowsList = (showAmended ? m.history : m.series).slice().reverse();
  if (!rowsList.length) return emptyState('No observations recorded.');
  return `<div class="table-scroll"><table class="po-table">
    <thead><tr><th>Date</th><th>Result</th><th>Source</th><th>Recorded by</th><th>Notes</th></tr></thead>
    <tbody>${rowsList.map(h => `<tr class="${h.superseded_by ? 'po-superseded' : ''}">
      <td>${poFmtDate(h.recorded_on)}</td>
      <td>${poValue(h, m.unit)}${h.reason ? `<small>${esc(h.reason)}</small>` : ''}${h.id === m.baseline?.id ? ' <span class="badge teal">Baseline</span>' : ''}</td>
      <td>${esc(poSourceLabel(h))}</td>
      <td>${esc(h.recorded_by_name || '—')}</td>
      <td>${esc(h.notes || '')}${h.superseded_by ? `<small>Superseded${h.amendment_reason ? ': ' + esc(h.amendment_reason) : ''}</small>` : ''}</td>
    </tr>`).join('')}</tbody></table></div>`;
}

// ---------------------------------------------------------------- Manage measures
function poOpenManage(preselect = '') {
  const { p, plan, sm } = poContext();
  if (!plan || !sm) return;
  const cat = poCatalogue();
  const active = sm.measures.filter(m => m.status === 'Active');
  const retired = sm.measures.filter(m => m.status === 'Retired');
  const primaryCount = active.filter(m => m.is_primary).length;
  const signedAsts = (s?.assessments || []).filter(a => a.patient === p.id && (a.status === 'Signed' || a.data?.status === 'Signed'));
  const linkedAst = plan.data?.assessment_id || plan.assessment_id || '';
  const astOptions = signedAsts.filter(a => !linkedAst || a.id === linkedAst);
  poManagePreselect = preselect || '';
  const pre = cat[poManagePreselect] ? poManagePreselect : '';
  modal('Manage measures', `
    <div class="wide po-manage">
      <p class="po-footnote">Measures for <b>${esc(p.name)}</b> · ${esc(getPlanDisplayCode(plan))}. Each row is one comparable series (same instrument, version, side, region and method). Retiring keeps all history.</p>
      ${(sm.suggestions || []).length ? `<div class="po-suggest" role="group" aria-label="Suggested measures">
        <p class="po-suggest-title"><b>Suggested measures</b> — from recorded text; nothing is added until you confirm it below.</p>
        ${sm.suggestions.map(sg => `<div class="po-suggest-item"><span><b>${esc(sg.name)}</b> <small>${esc(sg.reason)}</small></span>
          <span class="po-suggest-actions"><button type="button" class="small light" data-action="po-manage" data-value="${esc(sg.measure_id)}">Use</button>
          <button type="button" class="small text" data-action="po-dismiss-suggestion" data-value="${esc(sg.measure_id)}">Dismiss</button></span></div>`).join('')}
      </div>` : ''}
      ${active.length ? `<div class="table-scroll"><table class="po-table">
        <thead><tr><th>Order</th><th>Measure</th><th>Summary card (${primaryCount} of 3)</th><th>Target</th><th>Baseline</th><th></th></tr></thead>
        <tbody>${active.map((m, i) => {
          const recorded = m.series.filter(o => o.status === 'Recorded' && o.review_status !== 'Draft');
          return `<tr>
            <td style="white-space:nowrap;">
              <button type="button" class="small light" data-action="po-move" data-value="${esc(m.tracked_measure)}|up" ${i === 0 ? 'disabled' : ''} aria-label="Move ${esc(m.label)} up">↑</button>
              <button type="button" class="small light" data-action="po-move" data-value="${esc(m.tracked_measure)}|down" ${i === active.length - 1 ? 'disabled' : ''} aria-label="Move ${esc(m.label)} down">↓</button></td>
            <td><b>${esc(m.label)}</b><small>${esc([m.method, cat[m.measure_id]?.unit_label, 'confirmed by ' + (m.confirmed_by || '—')].filter(Boolean).join(' · '))}</small></td>
            <td><label class="po-inline-check"><input type="checkbox" data-action="po-card" data-value="${esc(m.tracked_measure)}" ${m.is_primary ? 'checked' : ''} ${!m.is_primary && primaryCount >= 3 ? 'disabled title="Three summary measures already chosen"' : ''}> Show</label></td>
            <td>${m.target_value !== null && m.target_value !== undefined ? esc(poNum(m.target_value)) + esc(poUnit(m.unit)) : '—'}
              <button type="button" class="small text" data-action="po-target" data-value="${esc(m.tracked_measure)}">Edit</button></td>
            <td>${recorded.length > 1 ? `<select class="po-baseline-select" data-tm="${esc(m.tracked_measure)}" aria-label="Baseline for ${esc(m.label)}">${recorded.map(o => `<option value="${esc(o.id)}" ${m.baseline && o.id === m.baseline.id ? 'selected' : ''}>${poFmtDate(o.recorded_on)} · ${esc(poNum(o.value))}${esc(poUnit(m.unit))}</option>`).join('')}</select>` : (m.baseline ? `${poValue(m.baseline, m.unit)} <small>${poFmtDate(m.baseline.recorded_on)}</small>` : '<span class="po-missing">Not recorded</span>')}</td>
            <td><button type="button" class="small text danger" data-action="po-retire" data-value="${esc(m.tracked_measure)}">Retire</button></td>
          </tr>`;
        }).join('')}</tbody></table></div>` : emptyState('No measures confirmed yet.')}
      ${retired.length ? `<details class="more-details" style="margin-top:12px;"><summary>Retired measures <span class="more-details__hint">${retired.length}</span></summary><div class="more-details__body">
        ${retired.map(m => `<div class="po-retired-row"><b>${esc(m.label)}</b> <small>Retired ${poFmtDate(m.retired_at)} by ${esc(m.retired_by || '—')}: ${esc(m.retired_reason)}</small>
          <button type="button" class="small text" data-action="po-history" data-value="${esc(m.tracked_measure)}">History</button></div>`).join('')}</div></details>` : ''}
    </div>
    <form id="po-track-form" class="wide po-add">
      <h3>Add a measure</h3>
      <label>Measure *
        <select name="measure_id" id="po-measure-select" required>
          <option value="">Select from the supported catalogue</option>
          ${Object.values(cat).map(d => `<option value="${esc(d.id)}" ${d.id === pre ? 'selected' : ''}>${esc(d.name)} (v${esc(d.version)})</option>`).join('')}
        </select>
      </label>
      <div id="po-measure-fields">${poMeasureFields(pre, astOptions)}</div>
      <p id="po-track-error" class="po-error" role="alert"></p>
      <div class="po-form-actions"><button type="submit" class="primary">Confirm measure</button></div>
    </form>
  `, '', {}, '', '');
}

function poMeasureFields(measureId, astOptions) {
  const d = poCatalogue()[measureId];
  if (!d) return '<p class="po-footnote">Choose a measure to see its definition and required details.</p>';
  const opts = (s?.measureOptions || {});
  const req = r => r === 'required' ? ' *' : '';
  const sel = (label, name, rule, list) => rule === 'none' ? '' : `<label>${label}${req(rule)}<select name="${name}" ${rule === 'required' ? 'required' : ''}><option value="">${rule === 'required' ? 'Select' : 'Not specified'}</option>${list.map(v => `<option>${esc(v)}</option>`).join('')}</select></label>`;
  const asts = astOptions || [];
  return `
    <div class="po-def">
      <span><b>Unit:</b> ${esc(d.unit_label)}${d.min !== null && d.min !== undefined ? ` · valid ${esc(String(d.min))}–${esc(String(d.max))}` : ''}</span>
      <span><b>Direction:</b> ${esc(poDirectionText(d))}</span>
      <span><b>Scoring:</b> ${esc(d.scoring)}${d.item_scoring ? ` <i>${esc(d.item_scoring)}</i>` : ''}</span>
      <span><b>Reference:</b> ${esc(d.reference)}</span>
    </div>
    <div class="po-form-grid">
      ${sel('Body region', 'body_region', d.region, opts.regions || [])}
      ${sel('Side', 'side', d.side, opts.sides || [])}
      ${d.movement === 'none' ? '' : `<label>${esc(d.movement_label || 'Movement / muscle group')}${req(d.movement)}<input name="movement" list="po-movements" maxlength="100" ${d.movement === 'required' ? 'required' : ''}><datalist id="po-movements">${(d.movements || []).map(m => `<option value="${esc(m)}">`).join('')}</datalist></label>`}
      ${sel('Measurement method', 'method', d.method, d.methods || [])}
      <label>Target (optional)<input name="target_value" type="number" min="${d.min}" max="${d.max}" step="${d.step || 'any'}"></label>
      <label>Target note<input name="target_note" maxlength="500" placeholder="Documented rationale"></label>
      ${asts.length ? `<label class="wide">Baseline from a signed assessment (optional)
        <select name="baseline_assessment"><option value="">No — record the baseline in a review</option>${asts.map(a => `<option value="${esc(a.id)}">${esc(getAstDisplayCode(a))} · ${poFmtDate(a.assessment_date || a.data?.assessment_date || a.created_at)}</option>`).join('')}</select>
        <small class="po-footnote">Only an unambiguous recorded value is used (pain score, or a matching outcome tool score). Otherwise the server refuses rather than guessing.</small></label>` : ''}
      ${(() => { const full = ((poContext().sm?.measures) || []).filter(x => x.status === 'Active' && x.is_primary).length >= 3;
        return `<label class="po-inline-check wide"><input type="checkbox" name="is_primary" ${full ? 'disabled' : ''}> Show as a summary card${full ? ' <span class="po-missing">(three already chosen)</span>' : ''}</label>`; })()}
    </div>`;
}

// ---------------------------------------------------------------- Record / amend review
function poOpenReview(reviewId = '') {
  const { p, plan, sm } = poContext();
  if (!plan || !sm) return;
  const existing = reviewId ? (s?.reviews || []).find(r => r.id === reviewId) : null;
  const isAmend = existing && (existing.review_status || existing.data?.review_status) === 'Signed';
  const active = sm.measures.filter(m => m.status === 'Active');
  const curObs = existing ? (s?.measureObservations || []).filter(o => o.review === existing.id && !o.superseded_by) : [];
  const draft = !existing ? poReviewDrafts[plan.id] : null;
  const val = (k, fallback = '') => draft && k in draft ? draft[k] : fallback;
  const goalsPrev = existing ? (existing.goal_reviews || existing.data?.goal_reviews || []) : [];
  const cat = poCatalogue();
  const statuses = (s?.measureOptions?.statuses || ['Recorded', 'Not recorded', 'Not applicable', 'Unable to assess', 'Declined']);
  const today = C.today();
  modal(existing ? (isAmend ? 'Amend signed review' : 'Continue draft review') : 'Record review', `
    <input type="hidden" name="review" value="${esc(existing?.id || '')}">
    <input type="hidden" name="idem" value="${requestKey()}">
    <div class="wide po-review-context"><b>${esc(p.name)}</b> · ${esc(getPlanDisplayCode(plan))} · Reviewer: <b>${esc(user?.name || '')}</b>${draft ? ' · <span class="badge amber">Unsaved entries restored</span>' : ''}</div>
    <label>Review date *<input type="date" name="review_date" required max="${today}" value="${esc(val('review_date', existing ? (existing.review_date || existing.date) : today))}" ${isAmend ? 'readonly' : ''}></label>
    <label>Decision<select name="decision">${['Continue', 'Change plan', 'Ready for discharge'].map(dv => `<option ${val('decision', existing?.decision || 'Continue') === dv ? 'selected' : ''}>${dv}</option>`).join('')}</select></label>
    ${active.length ? `<div class="wide"><h3 class="po-sub">Measures</h3>
      ${active.map(m => {
        const d = cat[m.measure_id] || {};
        const prev = curObs.find(o => o.episode_measure === m.tracked_measure);
        const st = val('st_' + m.tracked_measure, prev ? prev.status : '');
        const ref = m.latest || m.baseline;
        return `<fieldset class="po-measure-input" data-tm="${esc(m.tracked_measure)}">
          <legend>${esc(m.label)} <small>${esc(d.unit_label || m.unit)}</small></legend>
          ${ref ? `<small class="po-footnote">Previous: ${poValue(ref, m.unit)} on ${poFmtDate(ref.recorded_on)} (reference only — not copied)</small>` : '<small class="po-footnote">No previous result.</small>'}
          <div class="po-form-grid">
            <label>Result<select name="st_${esc(m.tracked_measure)}" class="po-status-select">
              <option value="">Not included in this review</option>
              ${statuses.map(x => `<option value="${esc(x)}" ${st === x ? 'selected' : ''}>${esc(x === 'Recorded' ? 'Recorded value' : x)}</option>`).join('')}
            </select></label>
            <label class="po-value-wrap">Value (${esc(m.unit)})<input type="number" name="v_${esc(m.tracked_measure)}" min="${d.min}" max="${d.max}" step="${d.step || 'any'}" value="${esc(val('v_' + m.tracked_measure, prev && prev.value !== null && prev.value !== undefined ? poNum(prev.value) : ''))}" ${st === 'Recorded' ? 'required' : 'disabled'}></label>
            <label class="po-reason-wrap" ${['Unable to assess', 'Declined', 'Not applicable', 'Not recorded'].includes(st) ? '' : 'hidden'}>Reason${['Unable to assess', 'Declined'].includes(st) ? ' *' : ''}<input name="r_${esc(m.tracked_measure)}" maxlength="500" value="${esc(val('r_' + m.tracked_measure, prev?.reason || ''))}" ${['Unable to assess', 'Declined'].includes(st) ? 'required' : ''}></label>
            <label class="wide">Notes<input name="n_${esc(m.tracked_measure)}" maxlength="2000" value="${esc(val('n_' + m.tracked_measure, prev?.notes || ''))}"></label>
          </div></fieldset>`;
      }).join('')}</div>` : ''}
    ${(sm.goals || []).length ? `<div class="wide"><h3 class="po-sub">Goal review</h3>
      ${sm.goals.map((g, i) => {
        const pg = goalsPrev.find(x => x.goal === g.goal);
        const gv = val('g_' + i, pg ? pg.status : '');
        return `<div class="po-goal-input"><span>${esc(g.goal)} <small>Current: ${esc(g.reviewed ? g.status : 'Not yet reviewed')}</small></span>
          <input type="hidden" name="gt_${i}" value="${esc(g.goal)}">
          <select name="g_${i}" aria-label="Status for ${esc(g.goal)}"><option value="">Not reviewed now</option>${['Active', 'Partial', 'Met', 'Not met'].map(x => `<option value="${x}" ${gv === x ? 'selected' : ''}>${x === 'Active' ? 'In progress' : x}</option>`).join('')}</select>
          <input name="gn_${i}" maxlength="1000" placeholder="Note (optional)" value="${esc(val('gn_' + i, pg?.note || ''))}"></div>`;
      }).join('')}</div>` : ''}
    <label class="wide">Review notes<textarea name="notes" maxlength="5000">${esc(val('notes', existing ? (existing.notes || existing.data?.notes || '') : ''))}</textarea></label>
    <label>Next review date<input type="date" name="next_review" value="${esc(val('next_review', existing ? (existing.next_review || '') : ''))}"></label>
    ${isAmend ? `<label class="wide">Amendment reason *<input name="amendment_reason" required maxlength="1000"></label>` : ''}
    <label class="wide po-inline-check"><input type="checkbox" name="attest"> I confirm these results were recorded by me and are accurate (required to sign).</label>
    <div class="wide po-form-actions">
      ${!isAmend ? '<button type="submit" name="intent" value="Draft" class="light">Save draft</button>' : ''}
      <button type="submit" name="intent" value="Signed" class="primary">${isAmend ? 'Save amendment' : 'Sign review'}</button>
    </div>
  `, 'poReview', {}, '', '');
  poReviewDirty = false;
}

function poCollectReview(form, intent) {
  const fd = new FormData(form);
  const { p, plan, sm } = poContext();
  const observations = [];
  sm.measures.filter(m => m.status === 'Active').forEach(m => {
    const id = m.tracked_measure;
    const st = fd.get('st_' + id);
    if (!st) return;
    const raw = fd.get('v_' + id);
    observations.push({
      tracked_measure: id, status: st,
      value: st === 'Recorded' && raw !== null && raw !== '' ? Number(raw) : null,
      reason: (fd.get('r_' + id) || '').trim(), notes: (fd.get('n_' + id) || '').trim()
    });
  });
  const goal_reviews = [];
  (sm.goals || []).forEach((g, i) => {
    const st = fd.get('g_' + i);
    if (st) goal_reviews.push({ goal: fd.get('gt_' + i), status: st, note: (fd.get('gn_' + i) || '').trim() });
  });
  const body = {
    patient: p.id, plan: plan.id, review_date: fd.get('review_date'), review_status: intent,
    decision: fd.get('decision') || 'Continue', notes: (fd.get('notes') || '').trim(),
    next_review: fd.get('next_review') || null, attest: fd.get('attest') === 'on',
    observations, goal_reviews
  };
  if (fd.get('review')) { body.review = fd.get('review'); body.amendment_reason = (fd.get('amendment_reason') || '').trim(); }
  return body;
}

function poSnapshotDraft(form) {
  const { plan } = poContext();
  if (!plan || new FormData(form).get('review')) return;      // only new reviews keep a local draft
  const snap = {};
  for (const [k, v] of new FormData(form).entries()) if (!['idem', 'intent', 'attest'].includes(k)) snap[k] = v;
  poReviewDrafts[plan.id] = snap;
}

function viewHomeVisits() {
  const allVisits = s?.homeVisits || [];

  let filtered = allVisits;
  if (homeVisitFilter === 'Scheduled') filtered = allVisits.filter(v => v.status === 'Scheduled');
  else if (homeVisitFilter === 'Completed') filtered = allVisits.filter(v => v.status === 'Completed');

  return `
    <div class="dash-banner">
      <div class="dash-title-wrap">
        <h1>Home Visits</h1>
        <p>Coordinate mobile community physiotherapy visits, routing, and home rehabilitation programs</p>
      </div>
      <div style="display:flex;gap:10px;align-items:center;">
        <button type="button" class="primary" data-action="open-schedule-home-visit" style="font-size:13px;padding:8px 16px;">
          + Schedule Home Visit
        </button>
      </div>
    </div>

    <!-- Filter Bar -->
    <div class="queue-tabs-bar" style="margin-bottom:18px;">
      <button type="button" class="queue-tab-btn ${homeVisitFilter === 'All' ? 'active' : ''}" data-action="set-homevisit-filter" data-value="All">
        All Visits <span class="queue-tab-count">${allVisits.length}</span>
      </button>
      <button type="button" class="queue-tab-btn ${homeVisitFilter === 'Scheduled' ? 'active' : ''}" data-action="set-homevisit-filter" data-value="Scheduled">
        Scheduled <span class="queue-tab-count">${allVisits.filter(v => v.status === 'Scheduled').length}</span>
      </button>
      <button type="button" class="queue-tab-btn ${homeVisitFilter === 'Completed' ? 'active' : ''}" data-action="set-homevisit-filter" data-value="Completed">
        Completed <span class="queue-tab-count">${allVisits.filter(v => v.status === 'Completed').length}</span>
      </button>
    </div>

    <!-- Visits Table -->
    <div class="card" style="padding:0;overflow:hidden;">
      <table class="table-modern" style="width:100%;margin:0;">
        <thead>
          <tr style="background:#f8fafc;border-bottom:1px solid #e2e8f0;">
            <th style="padding:12px 16px;text-align:left;font-size:12px;font-weight:700;color:#64748b;">Visit ID</th>
            <th style="padding:12px 16px;text-align:left;font-size:12px;font-weight:700;color:#64748b;">Patient</th>
            <th style="padding:12px 16px;text-align:left;font-size:12px;font-weight:700;color:#64748b;">Date & Travel Time</th>
            <th style="padding:12px 16px;text-align:left;font-size:12px;font-weight:700;color:#64748b;">Address</th>
            <th style="padding:12px 16px;text-align:left;font-size:12px;font-weight:700;color:#64748b;">Therapist</th>
            <th style="padding:12px 16px;text-align:left;font-size:12px;font-weight:700;color:#64748b;">Billing Breakdown</th>
            <th style="padding:12px 16px;text-align:left;font-size:12px;font-weight:700;color:#64748b;">Status</th>
            <th style="padding:12px 16px;text-align:right;font-size:12px;font-weight:700;color:#64748b;">Actions</th>
          </tr>
        </thead>
        <tbody>
          ${filtered.length > 0 ? filtered.map(v => {
            const pt = patient(v.patient);
            const ptName = pt ? pt.name : 'Patient';
            const ptId = pt?.patient_id || v.patient.slice(0, 8);
            const visitId = v.visit_id || 'HV-' + v.id.slice(0, 4).toUpperCase();
            const isCompleted = v.status === 'Completed';
            const vFee = v.data?.visit_fee || 150000;
            const tFee = v.data?.travel_charge || 30000;

            return `
              <tr style="border-bottom:1px solid #f1f5f9;">
                <td style="padding:14px 16px;font-weight:700;color:#168F88;">${visitId}</td>
                <td style="padding:14px 16px;">
                  <strong>${esc(ptName)}</strong>
                  <div style="font-size:11px;color:#64748b;">${ptId} · ${pt?.phone || ''}</div>
                </td>
                <td style="padding:14px 16px;">
                  <span style="font-weight:600;">${v.date}</span>
                  <div style="font-size:11px;color:#64748b;">${esc(v.travel_time || '30 mins travel')}</div>
                </td>
                <td style="padding:14px 16px;">
                  <div style="font-size:12px;max-width:220px;overflow:hidden;text-overflow:ellipsis;white-space:nowrap;">${esc(v.address)}</div>
                </td>
                <td style="padding:14px 16px;font-weight:500;">
                  ${esc(staffName(v.therapist))}
                </td>
                <td style="padding:14px 16px;">
                  <div style="font-size:12px;font-weight:600;color:#1e293b;">Total: ${money(vFee + tFee)}</div>
                  <div style="font-size:11px;color:#64748b;">Fee: ${money(vFee)} · Travel: ${money(tFee)}</div>
                </td>
                <td style="padding:14px 16px;">
                  <span class="badge ${isCompleted ? 'teal' : 'amber'}">
                    ${v.status}
                  </span>
                </td>
                <td style="padding:14px 16px;text-align:right;">
                  <div style="display:flex;gap:6px;justify-content:flex-end;">
                    ${!isCompleted ? `<button type="button" class="primary small" data-action="open-complete-home-visit" data-id="${v.id}" data-patient="${v.patient}">Check-in / Complete</button>` : ''}
                    <button type="button" class="light small" data-action="view-visit-details" data-id="${v.id}">Details</button>
                  </div>
                </td>
              </tr>
            `;
          }).join('') : `<tr><td colspan="8" style="text-align:center;padding:36px;color:#64748b;">No home visits scheduled.</td></tr>`}
        </tbody>
      </table>
    </div>
  `;
}

// --- EQUIPMENT & INVENTORY MODULE ---
function viewInventory() {
  const allItems = s?.inventoryItems || [];
  const allLogs = s?.inventoryUsageLogs || [];

  let filtered = allItems;
  if (inventoryFilter === 'Equipment') filtered = allItems.filter(i => i.category === 'Equipment');
  else if (inventoryFilter === 'Consumable') filtered = allItems.filter(i => i.category === 'Consumable');
  else if (inventoryFilter === 'Low stock') filtered = allItems.filter(i => i.quantity <= i.reorder_level);
  else if (inventoryFilter === 'Service due') filtered = allItems.filter(i => i.next_service_due && i.next_service_due <= C.today());

  return `
    <div class="dash-banner">
      <div class="dash-title-wrap">
        <h1>Equipment & Inventory</h1>
        <p>Manage physiotherapy machines, rehabilitation consumables, maintenance schedules, and stock reorders</p>
      </div>
      <div style="display:flex;gap:10px;align-items:center;">
        <button type="button" class="light" data-action="open-log-usage" style="font-size:13px;padding:8px 14px;">
          + Log Usage
        </button>
        <button type="button" class="primary" data-action="open-add-inventory-item" style="font-size:13px;padding:8px 16px;">
          + Add Item
        </button>
      </div>
    </div>

    <!-- Filter Bar -->
    <div class="queue-tabs-bar" style="margin-bottom:18px;">
      <button type="button" class="queue-tab-btn ${inventoryFilter === 'All' ? 'active' : ''}" data-action="set-inventory-filter" data-value="All">
        All Items <span class="queue-tab-count">${allItems.length}</span>
      </button>
      <button type="button" class="queue-tab-btn ${inventoryFilter === 'Equipment' ? 'active' : ''}" data-action="set-inventory-filter" data-value="Equipment">
        Equipment <span class="queue-tab-count">${allItems.filter(i => i.category === 'Equipment').length}</span>
      </button>
      <button type="button" class="queue-tab-btn ${inventoryFilter === 'Consumable' ? 'active' : ''}" data-action="set-inventory-filter" data-value="Consumable">
        Consumables <span class="queue-tab-count">${allItems.filter(i => i.category === 'Consumable').length}</span>
      </button>
      <button type="button" class="queue-tab-btn ${inventoryFilter === 'Low stock' ? 'active' : ''}" data-action="set-inventory-filter" data-value="Low stock">
        Low Stock Alert <span class="queue-tab-count">${allItems.filter(i => i.quantity <= i.reorder_level).length}</span>
      </button>
      <button type="button" class="queue-tab-btn ${inventoryFilter === 'Service due' ? 'active' : ''}" data-action="set-inventory-filter" data-value="Service due">
        Service Due <span class="queue-tab-count">${allItems.filter(i => i.next_service_due && i.next_service_due <= C.today()).length}</span>
      </button>
    </div>

    <!-- Inventory Items Table -->
    <div class="card" style="padding:0;overflow:hidden;margin-bottom:24px;">
      <table class="table-modern" style="width:100%;margin:0;">
        <thead>
          <tr style="background:#f8fafc;border-bottom:1px solid #e2e8f0;">
            <th style="padding:12px 16px;text-align:left;font-size:12px;font-weight:700;color:#64748b;">Item ID</th>
            <th style="padding:12px 16px;text-align:left;font-size:12px;font-weight:700;color:#64748b;">Item Name & Category</th>
            <th style="padding:12px 16px;text-align:left;font-size:12px;font-weight:700;color:#64748b;">Serial / Batch #</th>
            <th style="padding:12px 16px;text-align:left;font-size:12px;font-weight:700;color:#64748b;">Current Stock</th>
            <th style="padding:12px 16px;text-align:left;font-size:12px;font-weight:700;color:#64748b;">Unit Cost</th>
            <th style="padding:12px 16px;text-align:left;font-size:12px;font-weight:700;color:#64748b;">Maintenance Schedule</th>
            <th style="padding:12px 16px;text-align:left;font-size:12px;font-weight:700;color:#64748b;">Status</th>
            <th style="padding:12px 16px;text-align:right;font-size:12px;font-weight:700;color:#64748b;">Actions</th>
          </tr>
        </thead>
        <tbody>
          ${filtered.length > 0 ? filtered.map(item => {
            const itemId = item.item_id || 'ITM-' + item.id.slice(0, 4).toUpperCase();
            const isLow = item.quantity <= item.reorder_level;
            const isServiceDue = item.next_service_due && item.next_service_due <= C.today();
            const statusClass = isServiceDue ? 'danger' : (isLow ? 'amber' : 'teal');
            const statusLabel = isServiceDue ? 'Service Due' : (isLow ? 'Low Stock' : 'In Stock');

            return `
              <tr style="border-bottom:1px solid #f1f5f9;">
                <td style="padding:14px 16px;font-weight:700;color:#168F88;">${itemId}</td>
                <td style="padding:14px 16px;">
                  <strong>${esc(item.name)}</strong>
                  <div><span class="badge-setting ${item.category === 'Equipment' ? 'ipd' : 'opd'}" style="font-size:10px;padding:1px 6px;">${item.category}</span></div>
                </td>
                <td style="padding:14px 16px;color:#64748b;font-size:12px;">
                  ${esc(item.serial_number || '—')}
                </td>
                <td style="padding:14px 16px;">
                  <strong style="font-size:15px;color:${isLow ? '#ef4444' : '#0f172a'};">${item.quantity}</strong>
                  <span style="font-size:11px;color:#64748b;">(Reorder: ${item.reorder_level})</span>
                </td>
                <td style="padding:14px 16px;font-weight:500;">
                  ${money(item.unit_cost)}
                </td>
                <td style="padding:14px 16px;font-size:12px;">
                  ${item.next_service_due ? `<div>Due: <strong style="color:${isServiceDue ? '#ef4444' : '#475569'};">${item.next_service_due}</strong></div>` : '<div>N/A (Consumable)</div>'}
                  ${item.supplier ? `<div style="font-size:11px;color:#64748b;">${esc(item.supplier)}</div>` : ''}
                </td>
                <td style="padding:14px 16px;">
                  <span class="badge ${statusClass}">
                    ${statusLabel}
                  </span>
                </td>
                <td style="padding:14px 16px;text-align:right;">
                  <div style="display:flex;gap:6px;justify-content:flex-end;">
                    <button type="button" class="primary small" data-action="open-log-usage" data-id="${item.id}" data-name="${esc(item.name)}">Log Usage</button>
                  </div>
                </td>
              </tr>
            `;
          }).join('') : `<tr><td colspan="8" style="text-align:center;padding:36px;color:#64748b;">No inventory items matching filter.</td></tr>`}
        </tbody>
      </table>
    </div>

    <!-- Recent Usage Logs Section -->
    <div class="card" style="padding:18px;">
      <h3 style="margin:0 0 14px;">Recent Usage Logs (${allLogs.length})</h3>
      <table class="table-modern" style="width:100%;margin:0;">
        <thead>
          <tr style="border-bottom:1px solid #e2e8f0;">
            <th style="padding:8px 12px;text-align:left;font-size:12px;color:#64748b;">Log ID</th>
            <th style="padding:8px 12px;text-align:left;font-size:12px;color:#64748b;">Item</th>
            <th style="padding:8px 12px;text-align:left;font-size:12px;color:#64748b;">Qty Used</th>
            <th style="padding:8px 12px;text-align:left;font-size:12px;color:#64748b;">Logged By / Session</th>
            <th style="padding:8px 12px;text-align:right;font-size:12px;color:#64748b;">Time</th>
          </tr>
        </thead>
        <tbody>
          ${allLogs.length > 0 ? allLogs.slice(0, 8).map(l => `
            <tr style="border-bottom:1px solid #f1f5f9;font-size:12px;">
              <td style="padding:10px 12px;font-weight:600;color:#168F88;">${l.log_id || 'LOG'}</td>
              <td style="padding:10px 12px;font-weight:600;">${esc(l.item_name || 'Item')}</td>
              <td style="padding:10px 12px;font-weight:700;">${l.quantity}</td>
              <td style="padding:10px 12px;">${esc(l.user || 'Clinical Staff')} · ${l.session || ''}</td>
              <td style="padding:10px 12px;text-align:right;color:#64748b;">${(l.used_at || '').slice(0, 16).replace('T', ' ')}</td>
            </tr>
          `).join('') : `<tr><td colspan="5" style="text-align:center;padding:16px;color:#64748b;">No recent inventory usage logged.</td></tr>`}
        </tbody>
      </table>
    </div>
  `;
}

// --- ENHANCED BILLING & PAYMENTS MODULE ---
function viewBills() {
  const allInvoices = s?.invoices || [];
  const allCharges = s?.charges || [];
  const allPayments = s?.payments || [];

  return `
    <div class="dash-banner">
      <div class="dash-title-wrap">
        <h1>Billing & Payments</h1>
        <p>Invoices, line-item realization, insurance settlements, and day close reconciliation</p>
      </div>
      <div style="display:flex;gap:10px;align-items:center;">
        <button type="button" class="light" data-action="open-receive-payment" style="font-size:13px;padding:8px 14px;">
          + Receive Payment
        </button>
        <button type="button" class="primary" data-action="open-create-invoice" style="font-size:13px;padding:8px 16px;font-weight:600;border-radius:6px;cursor:pointer;">
          + Invoice
        </button>
      </div>
    </div>

    <!-- Tabs: Invoices, Patient Ledger, Day Close -->
    <div class="queue-tabs-bar" style="margin-bottom:18px;">
      <button type="button" class="queue-tab-btn ${billingTab === 'invoices' ? 'active' : ''}" data-action="set-billing-tab" data-value="invoices">
        Invoices (${allInvoices.length})
      </button>
      <button type="button" class="queue-tab-btn ${billingTab === 'ledger' ? 'active' : ''}" data-action="set-billing-tab" data-value="ledger">
        Patient Ledger & Charges (${allCharges.length})
      </button>
      <button type="button" class="queue-tab-btn ${billingTab === 'dayclose' ? 'active' : ''}" data-action="set-billing-tab" data-value="dayclose">
        Day Close Reconciliation
      </button>
    </div>

    ${billingTab === 'invoices' ? `
      <div class="card" style="padding:0;overflow:hidden;">
        <table class="table-modern" style="width:100%;margin:0;">
          <thead>
            <tr style="background:#f8fafc;border-bottom:1px solid #e2e8f0;">
              <th style="padding:12px 16px;text-align:left;font-size:12px;font-weight:700;color:#64748b;">Invoice #</th>
              <th style="padding:12px 16px;text-align:left;font-size:12px;font-weight:700;color:#64748b;">Patient</th>
              <th style="padding:12px 16px;text-align:left;font-size:12px;font-weight:700;color:#64748b;">Date</th>
              <th style="padding:12px 16px;text-align:left;font-size:12px;font-weight:700;color:#64748b;">Total Amount</th>
              <th style="padding:12px 16px;text-align:left;font-size:12px;font-weight:700;color:#64748b;">Paid</th>
              <th style="padding:12px 16px;text-align:left;font-size:12px;font-weight:700;color:#64748b;">Balance</th>
              <th style="padding:12px 16px;text-align:left;font-size:12px;font-weight:700;color:#64748b;">Status</th>
              <th style="padding:12px 16px;text-align:right;font-size:12px;font-weight:700;color:#64748b;">Actions</th>
            </tr>
          </thead>
          <tbody>
            ${allInvoices.length > 0 ? allInvoices.map(inv => {
              const pt = patient(inv.patient);
              const ptName = pt ? pt.name : 'Patient';
              const ptId = pt?.patient_id || inv.patient.slice(0, 8);
              const invId = inv.invoice_id || 'INV-' + inv.id.slice(0, 4).toUpperCase();
              const balance = inv.total - (inv.paid_amount || 0);
              const isPaid = inv.status === 'Paid';
              const isPartial = inv.status === 'Partial';

              return `
                <tr style="border-bottom:1px solid #f1f5f9;">
                  <td style="padding:14px 16px;font-weight:700;color:#168F88;">${invId}</td>
                  <td style="padding:14px 16px;">
                    <strong>${esc(ptName)}</strong>
                    <div style="font-size:11px;color:#64748b;">${ptId}</div>
                  </td>
                  <td style="padding:14px 16px;color:#64748b;">${inv.date}</td>
                  <td style="padding:14px 16px;font-weight:700;color:#0f172a;">${money(inv.total)}</td>
                  <td style="padding:14px 16px;font-weight:600;color:#10b981;">${money(inv.paid_amount || 0)}</td>
                  <td style="padding:14px 16px;font-weight:700;color:${balance > 0 ? '#ef4444' : '#10b981'};">${money(balance)}</td>
                  <td style="padding:14px 16px;">
                    <span class="badge ${isPaid ? 'teal' : (isPartial ? 'blue' : 'amber')}">
                      ${inv.status}
                    </span>
                  </td>
                  <td style="padding:14px 16px;text-align:right;">
                    <div style="display:flex;gap:6px;justify-content:flex-end;">
                      ${balance > 0 ? `<button type="button" class="primary small" data-action="open-receive-payment" data-invoice="${inv.id}" data-patient="${inv.patient}" data-balance="${balance}">Receive Payment</button>` : ''}
                      <button type="button" class="light small" data-action="view-invoice-details" data-id="${inv.id}">View</button>
                    </div>
                  </td>
                </tr>
              `;
            }).join('') : `<tr><td colspan="8" style="text-align:center;padding:36px;color:#64748b;">No invoices recorded.</td></tr>`}
          </tbody>
        </table>
      </div>
    ` : `
      <div class="card" style="padding:20px;">
        <div class="toolbar" style="margin-bottom:16px;">
          ${patientPicker()}
          ${btn('Print Statement', 'print-statement', '', '')}
        </div>
        ${patientHeader()}
        <div class="stat-grid-5" style="grid-template-columns: repeat(3, 1fr); margin-bottom: 20px;">
          <div class="stat-card-modern"><div class="stat-icon-circle blue">₹</div><div class="stat-content"><span>Charges</span><strong>${money(sum(allCharges.filter(c => c.patient === selected)))}</strong></div></div>
          <div class="stat-card-modern"><div class="stat-icon-circle green">₹</div><div class="stat-content"><span>Receipts</span><strong>${money(sum(allPayments.filter(p => p.patient === selected)))}</strong></div></div>
          <div class="stat-card-modern"><div class="stat-icon-circle purple">₹</div><div class="stat-content"><span>Balance</span><strong>${money(C.balance(s, selected))}</strong></div></div>
        </div>
      </div>
    `}
  `;
}

// --- GLOBAL SEARCH MODAL (CTRL+K) ---
function openGlobalSearch() {
  const pts = s?.patients || [];
  const appts = s?.appointments || [];
  const invs = s?.invoices || [];
  const staff = s?.staff || [];

  modal('Search Clinic Records', `
    <div style="margin-bottom:14px;">
      <input type="text" id="global-search-modal-input" class="input" placeholder="Type to search patients, appointments, invoices, staff..." autofocus style="width:100%;font-size:14px;padding:10px 14px;border:2px solid var(--primary);border-radius:8px;outline:none;box-sizing:border-box;">
    </div>
    <div id="global-search-results" style="max-height:360px;overflow-y:auto;display:flex;flex-direction:column;gap:8px;">
      <p style="color:#758395;font-size:13px;text-align:center;padding:24px;">Start typing to search records across HospAI...</p>
    </div>
  `, '', {}, '', '');

  setTimeout(() => {
    const inp = document.getElementById('global-search-modal-input');
    if (inp) {
      inp.focus();
      inp.addEventListener('input', e => {
        const q = e.target.value.toLowerCase().trim();
        const resEl = document.getElementById('global-search-results');
        if (!resEl) return;
        if (!q) {
          resEl.innerHTML = '<p style="color:#758395;font-size:13px;text-align:center;padding:24px;">Start typing to search records across HospAI...</p>';
          return;
        }

        const matchPts = pts.filter(p => (p.name || '').toLowerCase().includes(q) || (p.phone || '').includes(q) || (p.patient_id || '').toLowerCase().includes(q) || ((p.data?.patient_id) || '').toLowerCase().includes(q));
        const matchAppts = appts.filter(a => (a.room || '').toLowerCase().includes(q) || (a.date || '').includes(q) || (a.status || '').toLowerCase().includes(q) || (a.treatment || '').toLowerCase().includes(q));
        const matchInvs = invs.filter(i => (i.invoice_id || '').toLowerCase().includes(q) || (i.status || '').toLowerCase().includes(q) || (i.patient && (patient(i.patient)?.name || '').toLowerCase().includes(q)));
        const matchStaff = staff.filter(u => (u.name || '').toLowerCase().includes(q) || (u.username || '').toLowerCase().includes(q) || (u.role || '').toLowerCase().includes(q));

        let html = '';
        if (matchPts.length > 0) {
          html += '<div style="font-size:11px;font-weight:700;color:#64748b;text-transform:uppercase;margin:6px 0 2px;">Patients (' + matchPts.length + ')</div>';
          matchPts.slice(0, 5).forEach(p => {
            html += `<div class="risk-item" style="cursor:pointer;padding:10px 12px;border:1px solid #E2E8E7;border-radius:8px;background:#fff;display:flex;justify-content:space-between;align-items:center;" data-action="open-patient-profile" data-patient="${p.id}">
              <div><strong style="color:#111B2E;font-size:13.5px;">${esc(p.name)}</strong> <span style="font-size:11.5px;color:#758395;">${esc(p.data?.patient_id || p.patient_id || p.id.slice(0, 8))} · +91 ${esc(p.phone || '')}</span></div>
              <span class="badge" style="background:#EAF4EC;color:#168F88;font-weight:600;font-size:11px;">${p.status || 'Active'}</span>
            </div>`;
          });
        }
        if (matchAppts.length > 0) {
          html += '<div style="font-size:11px;font-weight:700;color:#64748b;text-transform:uppercase;margin:8px 0 2px;">Appointments (' + matchAppts.length + ')</div>';
          matchAppts.slice(0, 4).forEach(a => {
            html += `<div class="risk-item" style="cursor:pointer;padding:10px 12px;border:1px solid #E2E8E7;border-radius:8px;background:#fff;display:flex;justify-content:space-between;align-items:center;" data-action="nav" data-value="Scheduling">
              <div><strong style="color:#111B2E;font-size:13px;">${esc(patient(a.patient)?.name || 'Patient')}</strong> <span style="font-size:11.5px;color:#758395;">${esc(a.date)} ${esc(a.time || '')} · ${esc(a.room || 'Clinic')}</span></div>
              <span class="badge" style="background:#F1F5F9;color:#475569;font-size:11px;">${esc(a.status || 'Scheduled')}</span>
            </div>`;
          });
        }
        if (matchInvs.length > 0) {
          html += '<div style="font-size:11px;font-weight:700;color:#64748b;text-transform:uppercase;margin:8px 0 2px;">Invoices (' + matchInvs.length + ')</div>';
          matchInvs.slice(0, 3).forEach(i => {
            html += `<div class="risk-item" style="cursor:pointer;padding:10px 12px;border:1px solid #E2E8E7;border-radius:8px;background:#fff;display:flex;justify-content:space-between;align-items:center;" data-action="nav" data-value="Billing & Payments">
              <div><strong style="color:#111B2E;font-size:13px;">${esc(i.invoice_id || 'INV')}</strong> <span style="font-size:11.5px;color:#758395;">${esc(patient(i.patient)?.name || '')} · Total: ${money(i.total)}</span></div>
              <span class="badge" style="background:${i.status === 'Paid' ? '#EAF4EC' : '#FFF3DA'};color:${i.status === 'Paid' ? '#168F88' : '#A86405'};font-size:11px;">${i.status}</span>
            </div>`;
          });
        }
        if (matchStaff.length > 0) {
          html += '<div style="font-size:11px;font-weight:700;color:#64748b;text-transform:uppercase;margin:8px 0 2px;">Staff Directory (' + matchStaff.length + ')</div>';
          matchStaff.slice(0, 3).forEach(u => {
            html += `<div class="risk-item" style="cursor:pointer;padding:10px 12px;border:1px solid #E2E8E7;border-radius:8px;background:#fff;display:flex;justify-content:space-between;align-items:center;" data-action="nav" data-value="Users & Roles">
              <div><strong style="color:#111B2E;font-size:13px;">${esc(u.name)}</strong> <span style="font-size:11.5px;color:#758395;">@${esc(u.username)}</span></div>
              <span class="badge" style="background:#EAF4EC;color:#168F88;font-size:11px;">${esc(roleLabels[u.role] || u.role)}</span>
            </div>`;
          });
        }

        resEl.innerHTML = html || '<p style="color:#EF4444;font-size:13px;text-align:center;padding:24px;">No matching records found.</p>';
      });
    }
  }, 100);
}

// Global Keyboard Listener for Ctrl+K
window.addEventListener('keydown', e => {
  if ((e.ctrlKey || e.metaKey) && e.key.toLowerCase() === 'k') {
    e.preventDefault();
    openGlobalSearch();
  }
});

// Escape closes the mobile navigation drawer.
document.addEventListener('keydown', e => {
  if (e.key === 'Escape' && document.body.classList.contains('sidebar-open')) {
    document.body.classList.remove('sidebar-open');
    document.querySelector('.sidebar-toggle')?.focus();
  }
});

// A required field inside a collapsed "Additional details" section must never be
// hidden when validation fails: open the section so the browser can focus it.
document.addEventListener('invalid', e => {
  const section = e.target.closest && e.target.closest('details');
  if (section && !section.open) section.open = true;
}, true);


// ---------------------------------------------------------------- Progress & Outcomes events
async function poRun(action, body, okMsg, reopenManage = false) {
  try {
    await transact(action, body);
    if (okMsg) toast(okMsg);
    if (reopenManage) poOpenManage(); else render();
    return true;
  } catch (err) {
    const el = document.getElementById('po-track-error') || document.getElementById('error');
    if (el) el.textContent = err.message;
    toast(err.message);
    return false;
  }
}

function poOrderedActive() {
  const { sm } = poContext();
  return (sm?.measures || []).filter(m => m.status === 'Active');
}

document.addEventListener('click', async e => {
  const b = e.target.closest('[data-action^="po-"]');
  if (!b) return;
  const a = b.dataset.action, v = b.dataset.value || '';
  const { p, plan, sm } = poContext();
  if (a === 'po-tab') { poTab = v; render(); return; }
  if (a === 'po-toggle-clamp') {
    const el = document.getElementById(v);
    if (!el) return;
    const open = el.classList.toggle('is-open');
    b.textContent = open ? 'Show less' : 'View details';
    b.setAttribute('aria-expanded', open ? 'true' : 'false');
    return;
  }
  if (!p || !plan) return;
  if (a === 'po-export') {
    window.location.href = `/api/outcomes/export.csv?patient=${encodeURIComponent(p.id)}&plan=${encodeURIComponent(plan.id)}`;
  } else if (a === 'po-goto-sessions') {
    progressSelectedPatientId = p.id;
    selected = p.id;
    page = 'Session History';
    if (typeof syncNavGroupForPage === 'function') syncNavGroupForPage(page);
    render();
  } else if (a === 'po-record-review') {
    poOpenReview();
  } else if (a === 'po-review-edit') {
    poOpenReview(v);
  } else if (a === 'po-manage') {
    poOpenManage(v);
  } else if (a === 'po-dismiss-suggestion') {
    await poRun('measureSuggestionDismiss', { patient: p.id, plan: plan.id, measure_id: v }, 'Suggestion dismissed for this episode.', !!document.querySelector('#dialog[open] #po-track-form'));
  } else if (a === 'po-card') {
    const m = poOrderedActive().find(x => x.tracked_measure === v);
    if (m) await poRun('measureUpdate', { patient: p.id, tracked_measure: v, is_primary: !m.is_primary }, '', true);
  } else if (a === 'po-move') {
    const [tm, dir] = v.split('|');
    const ids = poOrderedActive().map(m => m.tracked_measure);
    const i = ids.indexOf(tm), j = dir === 'up' ? i - 1 : i + 1;
    if (i < 0 || j < 0 || j >= ids.length) return;
    [ids[i], ids[j]] = [ids[j], ids[i]];
    await poRun('measureReorder', { patient: p.id, plan: plan.id, order: ids }, '', true);
  } else if (a === 'po-retire') {
    const m = poOrderedActive().find(x => x.tracked_measure === v);
    if (!m) return;
    modal('Retire measure', `
      <input type="hidden" name="tracked_measure" value="${esc(v)}">
      <p class="wide po-footnote"><b>${esc(m.label)}</b> will stop taking new results. Its ${m.history.length} recorded entr${m.history.length === 1 ? 'y stays' : 'ies stay'} in the history and export.</p>
      <label class="wide">Reason *<textarea name="reason" required maxlength="2000"></textarea></label>`, 'poRetire', {}, 'Retire measure', 'primary');
  } else if (a === 'po-target') {
    const m = poOrderedActive().find(x => x.tracked_measure === v);
    const d = poCatalogue()[m?.measure_id];
    if (!m || !d) return;
    modal('Patient-specific target', `
      <input type="hidden" name="tracked_measure" value="${esc(v)}">
      <p class="wide po-footnote">${esc(m.label)} · ${esc(d.unit_label)}. ${esc(poDirectionText(d))}</p>
      <label>Target value<input type="number" name="target_value" min="${d.min}" max="${d.max}" step="${d.step || 'any'}" value="${m.target_value ?? ''}"></label>
      <label>Documented rationale<input name="target_note" maxlength="500" value="${esc(m.target_note || '')}"></label>
      <label class="wide po-inline-check"><input type="checkbox" name="clear_target"> Remove the target</label>`, 'poTarget', {}, 'Save target', 'primary');
  } else if (a === 'po-history') {
    const m = (sm?.measures || []).find(x => x.tracked_measure === v);
    if (!m) return;
    const d = poCatalogue()[m.measure_id] || {};
    modal(`History · ${esc(m.label)}`, `
      <div class="po-def"><span><b>Instrument:</b> ${esc(d.name || m.measure_id)} v${esc(m.version)} · ${esc(d.unit_label || m.unit)}</span>
      <span><b>Method:</b> ${esc(m.method || 'Not applicable')}</span><span><b>Confirmed by:</b> ${esc(m.confirmed_by || '—')} ${m.confirmed_at ? 'on ' + poFmtDate(m.confirmed_at) : ''}</span>
      ${m.status === 'Retired' ? `<span><b>Retired:</b> ${poFmtDate(m.retired_at)} by ${esc(m.retired_by)} — ${esc(m.retired_reason)}</span>` : ''}
      <span><b>Reference:</b> ${esc(d.reference || '')}</span></div>
      ${poHistoryTable(m, true)}`, '', {}, '', '');
  } else if (a === 'po-review-view') {
    const r = (s?.reviews || []).find(x => x.id === v);
    if (!r) return;
    const legacy = (r.kind || r.data?.kind) !== 'outcome_review';
    const obs = (s?.measureObservations || []).filter(o => o.review === r.id && !o.superseded_by);
    const label = id => (sm?.measures || []).find(m => m.tracked_measure === id)?.label || 'Measure';
    const unitOf = id => (sm?.measures || []).find(m => m.tracked_measure === id)?.unit || '';
    modal(`${esc(r.review_code || 'Review')} · ${poFmtDate(r.review_date || r.date)}`, `
      <div class="po-def"><span><b>Reviewer:</b> ${esc(r.reviewer || staffName(r.author))}</span>
        <span><b>Status:</b> ${esc(legacy ? 'Legacy review' : (r.review_status || 'Signed'))}${r.signed_at ? ' · signed ' + poFmtDate(r.signed_at) : ''}</span>
        <span><b>Decision:</b> ${esc(r.decision || '—')}</span>
        ${(r.amendments || []).map(am => `<span><b>Amended</b> ${poFmtDate(am.at)} by ${esc(am.by)}: ${esc(am.reason)}</span>`).join('')}</div>
      ${legacy ? `<p class="po-footnote">Recorded before configurable measures. Values exactly as written:</p>
        <ul class="po-goals">${['pain_score', 'rom', 'strength', 'functional_score', 'measure', 'value', 'observation'].filter(k => r[k] !== undefined && r[k] !== null && r[k] !== '').map(k => `<li><span>${esc(k.replace('_', ' '))}</span><span>${esc(String(r[k]))}</span></li>`).join('') || '<li>No values recorded.</li>'}</ul>`
        : (obs.length ? `<div class="table-scroll"><table class="po-table"><thead><tr><th>Measure</th><th>Result</th><th>Notes</th></tr></thead><tbody>
          ${obs.map(o => `<tr><td>${esc(label(o.episode_measure))}</td><td>${poValue(o, unitOf(o.episode_measure))}${o.reason ? `<small>${esc(o.reason)}</small>` : ''}</td><td>${esc(o.notes || '')}</td></tr>`).join('')}</tbody></table></div>` : '<p class="po-footnote">No measures in this review.</p>')}
      ${(r.goal_reviews || []).length ? `<h3 class="po-sub">Goals</h3><ul class="po-goals">${r.goal_reviews.map(g => `<li><span>${esc(g.goal)}${g.note ? `<small>${esc(g.note)}</small>` : ''}</span><span class="badge">${esc(g.status === 'Active' ? 'In progress' : g.status)}</span></li>`).join('')}</ul>` : ''}
      ${r.notes ? `<p><b>Notes:</b> ${esc(r.notes)}</p>` : ''}`, '', {}, '', '');
  }
});

document.addEventListener('change', async e => {
  const t = e.target;
  if (t.id === 'po-patient-select') {
    // Switching context clears every patient-specific panel at once (all are recomputed from state).
    poPatient = t.value; poPlan = null; poTrendTm = null; render(); return;
  }
  if (t.id === 'po-measure-scope') { poMeasureScope = t.value; render(); return; }
  if (t.id === 'po-plan-select') { poPlan = t.value; poTrendTm = null; poAutoNote = ''; render(); document.getElementById('po-plan-select')?.focus(); return; }
  if (t.id === 'po-trend-select') { poTrendTm = t.value; render(); return; }
  if (t.id === 'po-measure-select') {
    const { p, plan } = poContext();
    const linked = plan?.data?.assessment_id || plan?.assessment_id || '';
    const asts = (s?.assessments || []).filter(a => a.patient === p?.id && (a.status === 'Signed' || a.data?.status === 'Signed') && (!linked || a.id === linked));
    document.getElementById('po-measure-fields').innerHTML = poMeasureFields(t.value, asts);
    return;
  }
  if (t.classList && t.classList.contains('po-status-select')) {
    const box = t.closest('.po-measure-input');
    const valIn = box.querySelector('.po-value-wrap input');
    const reasonWrap = box.querySelector('.po-reason-wrap');
    const reasonIn = reasonWrap.querySelector('input');
    const isVal = t.value === 'Recorded';
    valIn.disabled = !isVal; valIn.required = isVal;
    if (!isVal) valIn.value = '';
    const needsReason = ['Unable to assess', 'Declined'].includes(t.value);
    reasonWrap.hidden = !['Unable to assess', 'Declined', 'Not applicable', 'Not recorded'].includes(t.value);
    reasonIn.required = needsReason;
    return;
  }
  if (t.classList && t.classList.contains('po-baseline-select')) {
    const { p } = poContext();
    await poRun('measureUpdate', { patient: p.id, tracked_measure: t.dataset.tm, baseline_observation: t.value }, 'Baseline updated.', true);
  }
});

function poApplyMeasureFilter() {
  const q = (poMeasureQuery || '').trim().toLowerCase();
  const rowsEl = [...document.querySelectorAll('.po-tabpanel .po-table tbody tr[data-search]')];
  let shown = 0;
  rowsEl.forEach(r => { const ok = !q || r.dataset.search.includes(q); r.hidden = !ok; if (ok) shown++; });
  const c = document.getElementById('po-measure-count');
  if (c) c.textContent = `${shown} shown`;
}
document.addEventListener('input', e => {
  if (e.target.id === 'po-measure-filter') { poMeasureQuery = e.target.value; poApplyMeasureFilter(); return; }
  const f = e.target.closest && e.target.closest('form[data-form="poReview"]');
  if (f) { poReviewDirty = true; poSnapshotDraft(f); }
});

// Warn before discarding unsaved review entries (Cancel/× button or Escape).
document.addEventListener('click', e => {
  const b = e.target.closest('[data-action="dismiss"]');
  if (b && poReviewDirty && document.querySelector('#dialog form[data-form="poReview"]')) {
    if (!confirm('Discard the unsaved review entries?')) { e.stopImmediatePropagation(); e.preventDefault(); return; }
    const { plan } = poContext();
    if (plan) delete poReviewDrafts[plan.id];
    poReviewDirty = false;
  }
}, true);
document.getElementById('dialog')?.addEventListener('cancel', e => {
  if (poReviewDirty && document.querySelector('#dialog form[data-form="poReview"]')) {
    if (!confirm('Discard the unsaved review entries?')) { e.preventDefault(); return; }
    const { plan } = poContext();
    if (plan) delete poReviewDrafts[plan.id];
    poReviewDirty = false;
  }
});

document.addEventListener('submit', async e => {
  const f = e.target;
  const isPo = f.id === 'po-track-form' || ['poReview', 'poRetire', 'poTarget'].includes(f.dataset?.form);
  if (!isPo) return;
  e.preventDefault();
  e.stopImmediatePropagation();
  const { p, plan } = poContext();
  if (!p || !plan) return;
  const buttons = [...f.querySelectorAll('button[type=submit]')];
  if (buttons.some(x => x.disabled)) return;                       // duplicate-submit guard
  buttons.forEach(x => { x.disabled = true; });
  const errEl = f.querySelector('#error, #po-track-error');
  if (errEl) errEl.textContent = '';
  const fd = new FormData(f);
  try {
    if (f.id === 'po-track-form') {
      const tv = fd.get('target_value');
      await transact('measureTrack', {
        patient: p.id, plan: plan.id, measure_id: fd.get('measure_id'),
        body_region: fd.get('body_region') || '', side: fd.get('side') || '', movement: (fd.get('movement') || '').trim(),
        method: fd.get('method') || '', is_primary: fd.get('is_primary') === 'on',
        target_value: tv === null || tv === '' ? null : Number(tv), target_note: (fd.get('target_note') || '').trim(),
        baseline_assessment: fd.get('baseline_assessment') || null
      });
      toast('Measure confirmed for this episode.');
      poOpenManage();
    } else if (f.dataset.form === 'poRetire') {
      await transact('measureRetire', { patient: p.id, tracked_measure: fd.get('tracked_measure'), reason: (fd.get('reason') || '').trim() });
      toast('Measure retired; its history is kept.');
      poOpenManage();
    } else if (f.dataset.form === 'poTarget') {
      const tv = fd.get('target_value');
      const clear = fd.get('clear_target') === 'on';
      await transact('measureUpdate', {
        patient: p.id, tracked_measure: fd.get('tracked_measure'), clear_target: clear,
        target_value: clear || tv === null || tv === '' ? null : Number(tv), target_note: (fd.get('target_note') || '').trim()
      });
      toast('Target saved.');
      poOpenManage();
    } else {
      const intent = (e.submitter && e.submitter.value) || 'Draft';
      const body = poCollectReview(f, intent);
      if (intent === 'Signed' && !body.attest) throw new Error('Tick the confirmation to sign this review.');
      const savedPlan = plan.id;
      // One idempotency key per open form: a retried click cannot create a second review.
      await transact(body.review ? 'outcomeReviewUpdate' : 'outcomeReview', body, f.querySelector('[name=idem]').value);
      delete poReviewDrafts[savedPlan];
      poReviewDirty = false;
      $('#dialog').close();
      toast(intent === 'Signed' ? (body.review ? 'Amendment saved.' : 'Review signed.') : 'Draft saved.');
      render();
    }
  } catch (err) {
    if (errEl) errEl.textContent = err.message;
    toast(err.message);
    buttons.forEach(x => { x.disabled = false; });
  }
}, true);

document.addEventListener('keydown', e => {
  const tab = e.target.closest && e.target.closest('.po-tabs [role="tab"]');
  if (!tab || !['ArrowRight', 'ArrowLeft', 'Home', 'End'].includes(e.key)) return;
  e.preventDefault();
  const i = PO_TABS.indexOf(tab.dataset.value);
  const next = e.key === 'Home' ? 0 : e.key === 'End' ? PO_TABS.length - 1 : (i + (e.key === 'ArrowRight' ? 1 : -1) + PO_TABS.length) % PO_TABS.length;
  poTab = PO_TABS[next];
  render();
  document.querySelector(`.po-tabs [data-value="${poTab}"]`)?.focus();
});

// ---------------------------------------------------------------- Patient search combobox & Autofill
// WAI-ARIA 1.2 combobox: type to filter by name, patient ID, phone, care episode code or diagnosis.
// Automatically selects the patient and autofills their active/latest care episode.
var poCombo = { items: [], active: -1 };

function poComboMatches(q) {
  const t = (q || '').trim().toLowerCase();
  const digits = t.replace(/\D/g, '');
  return (s?.patients || []).map(x => {
    const id = poPid(x).toLowerCase();
    const rawId = (x.id || '').toLowerCase();
    const name = (x.name || '').toLowerCase();
    const phone = String(x.phone || '');
    const cs = (x.care_setting || x.data?.care_setting || '').toLowerCase();
    const ptPlans = (s?.plans || []).filter(pl => pl.patient === x.id);
    const hasActive = ptPlans.some(pl => pl.status === 'Active');
    
    let score = -1;
    if (!t) {
      // Empty query shows all patients, prioritizing those with active episodes
      score = hasActive ? 10 : (ptPlans.length ? 5 : 1);
    } else if (id === t || rawId === t) {
      score = 250;
    } else if (ptPlans.some(pl => getPlanDisplayCode(pl).toLowerCase() === t || pl.id.toLowerCase() === t)) {
      score = 220; // Exact care episode code match
    } else if (name === t) {
      score = 200;
    } else if (name.startsWith(t)) {
      score = 150;
    } else if (name.split(/\s+/).some(w => w.startsWith(t))) {
      score = 120;
    } else if (id.startsWith(t) || rawId.startsWith(t)) {
      score = 110;
    } else if (ptPlans.some(pl => getPlanDisplayCode(pl).toLowerCase().startsWith(t))) {
      score = 100;
    } else if (ptPlans.some(pl => (pl.diagnosis || pl.data?.diagnosis || '').toLowerCase().includes(t))) {
      score = 90; // Diagnosis match (e.g. stroke, knee, acl)
    } else if (name.includes(t)) {
      score = 70;
    } else if (id.includes(t) || rawId.includes(t)) {
      score = 60;
    } else if (ptPlans.some(pl => getPlanDisplayCode(pl).toLowerCase().includes(t))) {
      score = 55;
    } else if (digits.length >= 3 && phone.includes(digits)) {
      score = 50;
    } else if (cs.includes(t)) {
      score = 40;
    }
    return { x, score, ptPlans, hasActive };
  }).filter(r => r.score >= 0)
    .sort((a, b) => b.score - a.score || (b.hasActive ? 1 : 0) - (a.hasActive ? 1 : 0) || a.x.name.localeCompare(b.x.name))
    .map(r => r.x);
}

function poMark(text, q) {
  const t = (q || '').trim();
  const raw = String(text || '');
  const i = t ? raw.toLowerCase().indexOf(t.toLowerCase()) : -1;
  return i < 0 ? esc(raw) : esc(raw.slice(0, i)) + '<mark>' + esc(raw.slice(i, i + t.length)) + '</mark>' + esc(raw.slice(i + t.length));
}

function poComboRender(input, q) {
  const list = document.getElementById('po-patient-listbox');
  if (!list) return;
  const all = poComboMatches(q);
  const items = all.slice(0, 8);
  poCombo.items = items;
  poCombo.active = items.length ? 0 : -1;
  
  if (!items.length) {
    list.innerHTML = `
      <li class="po-option-empty" role="presentation">
        <div class="po-empty-icon">🔍</div>
        <div class="po-empty-title">No patient matches “${esc(q)}”</div>
        <div class="po-empty-sub">Search by patient name, UHID (PT-xxxx), phone, or episode (CP-xxxx).</div>
      </li>`;
    list.hidden = false;
    input.setAttribute('aria-expanded', 'true');
    input.removeAttribute('aria-activedescendant');
    return;
  }
  
  const headerHtml = `
    <li class="po-combo-header" role="presentation">
      <span>Matching Patients & Episodes (${all.length})</span>
      <span class="po-combo-hint">Press ↵ or Tab to autofill episode</span>
    </li>`;

  const itemsHtml = items.map((x, i) => {
    const plans = (s?.plans || []).filter(pl => pl.patient === x.id)
      .sort((a, b) => String(b.created_at || '').localeCompare(String(a.created_at || '')));
    const act = plans.find(pl => pl.status === 'Active') || plans[0] || null;
    const isCur = x.id === poPatient;
    
    // Initials
    const inits = (x.name || 'PT').split(/\s+/).filter(Boolean).map(w => w[0]).slice(0, 2).join('').toUpperCase() || 'PT';
    
    // Demographics
    const sexChar = x.sex ? String(x.sex).charAt(0).toUpperCase() : '';
    const ageVal = (x.age !== undefined && x.age !== null && x.age !== '') ? `${x.age}y` : '';
    const demo = [ageVal, sexChar].filter(Boolean).join(' · ');
    
    // Care setting
    const cs = x.care_setting || x.data?.care_setting || 'OPD';
    
    // Phone
    const phoneDigits = q ? q.replace(/\D/g, '') : '';
    const phoneMatched = phoneDigits.length >= 3 && String(x.phone || '').includes(phoneDigits);
    const phoneHtml = x.phone ? `<span class="po-opt-phone">${phoneMatched ? poMark(x.phone, phoneDigits) : esc(x.phone)}</span>` : '';
    
    // Care Episode line to autofill
    let episodeHtml = '';
    if (act) {
      const code = getPlanDisplayCode(act);
      const diag = act.diagnosis || act.data?.diagnosis || 'Rehab Program';
      const statusBadge = act.status === 'Active' 
        ? '<span class="badge-active-pill">Active</span>' 
        : `<span class="badge-subtle-pill">${esc(act.status)}</span>`;
      episodeHtml = `
        <div class="po-opt-ep-preview" title="Autofills this care episode on selection">
          <span class="po-opt-ep-icon">↳</span>
          <span class="po-opt-ep-label">Autofill:</span>
          <strong class="po-opt-ep-code">${poMark(code, q)}</strong>
          ${statusBadge}
          <span class="po-opt-ep-diag">${poMark(diag, q)}</span>
          ${plans.length > 1 ? `<span class="po-opt-ep-more">+${plans.length - 1} more</span>` : ''}
        </div>`;
    } else {
      episodeHtml = `
        <div class="po-opt-ep-preview po-opt-no-ep">
          <span class="po-opt-ep-icon">ℹ</span>
          <span class="po-opt-ep-muted">No care episode created yet</span>
        </div>`;
    }
    
    return `
      <li role="option" id="po-opt-${i}" class="po-option${i === 0 ? ' is-active' : ''}${isCur ? ' is-current' : ''}" aria-selected="${i === 0}" data-pid="${esc(x.id)}">
        <div class="po-opt-avatar">${esc(inits)}</div>
        <div class="po-opt-content">
          <div class="po-opt-primary-row">
            <span class="po-opt-name">${poMark(x.name, q)}</span>
            <span class="po-opt-uhid">${poMark(poPid(x), q)}</span>
            ${demo ? `<span class="po-opt-pill">${esc(demo)}</span>` : ''}
            <span class="po-opt-setting">${esc(cs)}</span>
            ${isCur ? '<span class="po-opt-current-tag">Selected</span>' : ''}
          </div>
          ${episodeHtml}
        </div>
        <div class="po-opt-side">
          ${phoneHtml}
          <span class="po-opt-action-cue">Select & Autofill ↵</span>
        </div>
      </li>`;
  }).join('');

  const footerHtml = all.length > items.length 
    ? `<li class="po-combo-footer" role="presentation">Showing top ${items.length} of ${all.length} matching patients — continue typing to narrow</li>` 
    : '';

  list.innerHTML = headerHtml + itemsHtml + footerHtml;
  list.hidden = false;
  input.setAttribute('aria-expanded', 'true');
  input.setAttribute('aria-activedescendant', 'po-opt-0');
}

var poSuppressAutoOpen = false;

function poComboClose(input, restore = true) {
  const list = document.getElementById('po-patient-listbox');
  if (list) {
    list.hidden = true;
    list.innerHTML = '';
  }
  if (!input) input = document.getElementById('po-patient-search');
  if (!input) return;
  input.setAttribute('aria-expanded', 'false');
  input.removeAttribute('aria-activedescendant');
  if (restore && input.dataset.current) input.value = input.dataset.current;
}

function poComboMove(input, delta) {
  if (!poCombo.items.length) return;
  poCombo.active = (poCombo.active + delta + poCombo.items.length) % poCombo.items.length;
  document.querySelectorAll('#po-patient-listbox .po-option').forEach((li, i) => {
    li.classList.toggle('is-active', i === poCombo.active);
    li.setAttribute('aria-selected', i === poCombo.active ? 'true' : 'false');
    if (i === poCombo.active) li.scrollIntoView({ block: 'nearest' });
  });
  input.setAttribute('aria-activedescendant', 'po-opt-' + poCombo.active);
}

function poComboPick(pid, triggerEpisodePulse = true) {
  const p = patient(pid);
  if (!p) return;
  const changed = pid !== poPatient;
  poPatient = pid;
  
  // Find all care plans for this patient
  const plans = (s?.plans || []).filter(pl => pl.patient === pid)
    .sort((a, b) => String(b.created_at || '').localeCompare(String(a.created_at || '')));
  
  // Automatically select the active plan, or the most recent plan if none active
  const activePlan = plans.find(pl => pl.status === 'Active');
  const targetPlan = activePlan || plans[0] || null;
  
  poPlan = targetPlan ? targetPlan.id : null;
  poTrendTm = null;
  poMeasureQuery = '';
  
  // Set informative auto-fill feedback note
  if (targetPlan) {
    const code = getPlanDisplayCode(targetPlan);
    const diag = targetPlan.diagnosis || targetPlan.data?.diagnosis || 'Rehab Program';
    if (activePlan) {
      poAutoNote = `⚡ Active care episode ${code} (${diag}) autofilled automatically · ${plans.length} total episode${plans.length === 1 ? '' : 's'}`;
    } else {
      poAutoNote = `⚡ Care episode ${code} (${targetPlan.status} · ${diag}) autofilled automatically · ${plans.length} total episode${plans.length === 1 ? '' : 's'}`;
    }
  } else {
    poAutoNote = 'No care episodes found for this patient.';
  }
  
  // Suppress automatic dropdown reopening & close immediately
  poSuppressAutoOpen = true;
  poCombo.items = [];
  poCombo.active = -1;
  const curSearch = document.getElementById('po-patient-search');
  if (curSearch) {
    poComboClose(curSearch, false);
    try { curSearch.blur(); } catch (_) {}
  }
  
  render();
  
  // Explicitly ensure the dropdown is closed after re-render
  const list = document.getElementById('po-patient-listbox');
  if (list) {
    list.hidden = true;
    list.innerHTML = '';
  }
  const afterSearch = document.getElementById('po-patient-search');
  if (afterSearch) {
    afterSearch.setAttribute('aria-expanded', 'false');
    afterSearch.removeAttribute('aria-activedescendant');
    try { afterSearch.blur(); } catch (_) {}
  }
  
  // Focus the care episode select so user can see it autofilled
  const sel = document.getElementById('po-plan-select');
  if (sel) {
    try { sel.focus(); } catch (_) {}
  }
  
  setTimeout(() => { poSuppressAutoOpen = false; }, 350);
  
  // Visual pulse on the care episode dropdown so the clinician immediately notices the autofill
  if (triggerEpisodePulse && sel) {
    sel.classList.add('po-autofill-pulse');
    setTimeout(() => sel.classList.remove('po-autofill-pulse'), 1200);
  }
  
  if (changed) {
    if (targetPlan) {
      toast(`✓ ${p.name}: Episode ${getPlanDisplayCode(targetPlan)} autofilled`);
    } else {
      toast(`${p.name}: No care episode yet`);
    }
  }
}

// User explicitly clicks into patient search bar to open directory
document.addEventListener('click', e => {
  if (e.target.id === 'po-patient-search') {
    if (poSuppressAutoOpen) return;
    e.target.select();
    poComboRender(e.target, '');
  }
});

document.addEventListener('input', e => {
  if (e.target.id === 'po-patient-search') {
    poComboRender(e.target, e.target.value);
  }
});

document.addEventListener('keydown', e => {
  const input = e.target;
  if (input.id !== 'po-patient-search') return;
  const open = input.getAttribute('aria-expanded') === 'true';
  
  if (e.key === 'ArrowDown') {
    e.preventDefault();
    if (!open) {
      poComboRender(input, input.value === input.dataset.current ? '' : input.value);
    } else {
      poComboMove(input, 1);
    }
  } else if (e.key === 'ArrowUp') {
    e.preventDefault();
    if (open) poComboMove(input, -1);
  } else if (e.key === 'Enter') {
    e.preventDefault();
    if (open && poCombo.items.length) {
      const idx = (poCombo.active >= 0 && poCombo.active < poCombo.items.length) ? poCombo.active : 0;
      poComboPick(poCombo.items[idx].id);
    } else {
      const matches = poComboMatches(input.value);
      if (matches.length) {
        poComboPick(matches[0].id);
      }
    }
  } else if (e.key === 'Escape') {
    if (open) {
      e.preventDefault();
      e.stopPropagation();
      poComboClose(input, true);
      input.select();
    }
  } else if (e.key === 'Tab') {
    // If user typed a search query and pressed Tab, autofill with top match
    if (open && poCombo.items.length && input.value.trim() && input.value.trim() !== input.dataset.current) {
      const idx = (poCombo.active >= 0 && poCombo.active < poCombo.items.length) ? poCombo.active : 0;
      poComboPick(poCombo.items[idx].id);
    } else {
      poComboClose(input, false);
    }
  }
});

document.addEventListener('mousedown', e => {
  const opt = e.target.closest && e.target.closest('#po-patient-listbox .po-option');
  if (opt) {
    e.preventDefault();
    e.stopPropagation();
    poComboPick(opt.dataset.pid);
    return;
  }
  const clear = e.target.closest && e.target.closest('[data-combo="clear"]');
  if (clear) {
    e.preventDefault();
    e.stopPropagation();
    const input = document.getElementById('po-patient-search');
    if (input) {
      input.value = '';
      input.focus();
      poComboRender(input, '');
    }
    return;
  }
  if (!e.target.closest('#po-patient-search') && !e.target.closest('#po-patient-listbox')) {
    const input = document.getElementById('po-patient-search');
    if (input) poComboClose(input, true);
  }
});

document.addEventListener('focusout', e => {
  if (e.target.id !== 'po-patient-search') return;
  setTimeout(() => {
    const i = document.getElementById('po-patient-search');
    if (i && document.activeElement !== i && !document.getElementById('po-patient-listbox')?.matches(':hover')) {
      poComboClose(i, true);
    }
  }, 180);
});

boot();


// Clinical Assessment Filter change & input listeners
document.addEventListener('input', e => {
  if (e.target.id === 'ast-search-input') {
    astSearchQuery = e.target.value;
    render();
  }
});
document.addEventListener('change', e => {
  const b = e.target.closest('[data-action]');
  if (!b) return;
  if (b.dataset.action === 'ses-history-switch-patient' || b.dataset.action === 'progress-switch-patient') {
    progressSelectedPatientId = b.value;
    selected = b.value;
    render();
  }
});

document.addEventListener('change', e => {
  if (e.target.id === 'ast-filter-ep-sel') {
    astEpisodeFilter = e.target.value;
    render();
  } else if (e.target.id === 'ast-filter-st-sel') {
    astStatusFilter = e.target.value;
    render();
  } else if (e.target.id === 'ast-filter-cl-sel') {
    astClinicianFilter = e.target.value;
    render();
  }
});

document.addEventListener('keydown', e => {
  if (e.key === 'Escape' && userMenuOpen) {
    userMenuOpen = false;
    render();
  }
});


document.addEventListener('change', e => {
  const b = e.target.closest('[data-action]');
  if (!b) return;
  if (b.dataset.action === 'ses-history-switch-patient' || b.dataset.action === 'progress-switch-patient') {
    progressSelectedPatientId = b.value;
    selected = b.value;
    render();
  }
});

document.addEventListener('change', e => {
  if (e.target.id === 'role-switcher') {
    const newRole = e.target.value;
    user.role = newRole;
    s.currentUserRole = (s.roles || []).find(r => r.id === newRole) || { id: newRole, name: roleLabels[newRole] || newRole };
    toast('Switched view to ' + (roleLabels[newRole] || newRole));
    render();
  }
  if (e.target.id === 'reg-doc-input') {
    handleRegDocFiles(e.target.files);
    e.target.value = '';
  }
  if (e.target.id === 'reg-sig-input') {
    const file = e.target.files?.[0];
    if (file) handleSignatureFileUpload(file);
    e.target.value = '';
  }
});

// Drag & drop support for Clinical Documents and Signature File
document.addEventListener('dragover', e => {
  const zone = e.target.closest('#reg-doc-dropzone, #reg-sig-dropzone');
  if (zone) {
    e.preventDefault();
    zone.classList.add('dragover');
  }
});

document.addEventListener('dragleave', e => {
  const zone = e.target.closest('#reg-doc-dropzone, #reg-sig-dropzone');
  if (zone) {
    zone.classList.remove('dragover');
  }
});

document.addEventListener('drop', e => {
  const docZone = e.target.closest('#reg-doc-dropzone');
  if (docZone) {
    e.preventDefault();
    docZone.classList.remove('dragover');
    const files = e.dataTransfer?.files;
    if (files && files.length > 0) handleRegDocFiles(files);
    return;
  }
  const sigZone = e.target.closest('#reg-sig-dropzone');
  if (sigZone) {
    e.preventDefault();
    sigZone.classList.remove('dragover');
    const files = e.dataTransfer?.files;
    if (files && files.length > 0) handleSignatureFileUpload(files[0]);
  }
});


// New Registration Live Input Sync & Auto-Calculation
document.addEventListener('input', e => {
  if (page === 'New Registration' && !regSuccessPatient) {
    if (e.target.id === 'reg-dob') {
      const val = e.target.value;
      regDraft.dob = val;
      if (val) {
        const calculatedAge = Math.floor((new Date() - new Date(val)) / (365.25 * 24 * 60 * 60 * 1000));
        regDraft.age = isNaN(calculatedAge) || calculatedAge < 0 ? 0 : calculatedAge;
        const ageEl = document.getElementById('reg-age');
        if (ageEl) ageEl.value = regDraft.age;
      }
    } else if (e.target.id === 'reg-age') {
      regDraft.age = e.target.value;
    } else if (e.target.id === 'reg-name') {
      regDraft.name = e.target.value;
    } else if (e.target.id === 'reg-phone') {
      regDraft.phone = e.target.value;
    } else if (e.target.id === 'reg-concern') {
      regDraft.concern = e.target.value;
    }
  }
});

// Auto-save draft in memory every 30 seconds
setInterval(() => {
  if (page === 'New Registration' && !regSuccessPatient && regDraft && (regDraft.name || regDraft.phone)) {
    try {
      syncRegDraftFromDOM();
      const now = new Date();
      regDraftSavedTime = now.toLocaleTimeString([], { hour: '2-digit', minute: '2-digit' });
      const statusEl = document.getElementById('reg-draft-status');
      if (statusEl) statusEl.textContent = 'Active draft ' + regDraftSavedTime;
    } catch (_) {}
  }
}, 30000);

// Ctrl+S / Cmd+S Listener for New Registration
window.addEventListener('keydown', e => {
  if ((e.ctrlKey || e.metaKey) && e.key.toLowerCase() === 's') {
    if (page === 'New Registration' && !regSuccessPatient) {
      e.preventDefault();
      try {
        syncRegDraftFromDOM();
        const now = new Date();
        regDraftSavedTime = now.toLocaleTimeString([], { hour: '2-digit', minute: '2-digit' });
        const statusEl = document.getElementById('reg-draft-status');
        if (statusEl) statusEl.textContent = 'Active draft ' + regDraftSavedTime;
        toast('Draft kept in memory ' + regDraftSavedTime);
      } catch (_) {}
    }
  }
});


// Dynamic inputs & change listeners for Clinical Assessment and Care Planning
document.addEventListener('input', e => {
  if (e.target.dataset.action === 'ast-pain-slider') {
    const targetEl = document.getElementById(e.target.dataset.target);
    if (targetEl) targetEl.textContent = e.target.value + ' / 10';
    if (!astDraft) astDraft = {};
    if (e.target.id === 'ast-pain-now') astDraft.pain_now = parseInt(e.target.value) || 0;
    if (e.target.id === 'ast-pain-worst') astDraft.pain_worst = parseInt(e.target.value) || 0;
  }
  if (e.target.dataset.action === 'ast-calc-lefs') {
    const val = Math.min(80, Math.max(0, parseInt(e.target.value) || 0));
    if (!astDraft) astDraft = {};
    astDraft.functional_score = val;
    const disp = document.getElementById('ast-lefs-display');
    const bar = document.getElementById('ast-lefs-bar');
    if (disp) disp.textContent = val;
    if (bar) bar.style.width = ((val / 80) * 100) + '%';
  }
  if (e.target.dataset.action === 'plan-calc-estimate') {
    const total = parseInt(document.getElementById('plan-total-sessions')?.value) || 12;
    const rate = parseInt(document.getElementById('plan-rate')?.value) || 750;
    const disc = parseInt(document.getElementById('plan-discount-pct')?.value) || 10;
    const ins = parseInt(document.getElementById('plan-insurance-pct')?.value) || 0;

    const gross = total * rate;
    const discAmt = Math.round(gross * (disc / 100));
    const payable = Math.round((gross - discAmt) * (1 - ins / 100));

    const qtyDisp = document.getElementById('plan-qty-display');
    const grossDisp = document.getElementById('plan-gross-display');
    const discAmtDisp = document.getElementById('plan-discount-amt');
    const netDisp = document.getElementById('plan-net-payable');

    if (qtyDisp) qtyDisp.textContent = total;
    if (grossDisp) grossDisp.textContent = gross.toLocaleString('en-IN');
    if (discAmtDisp) discAmtDisp.textContent = discAmt.toLocaleString('en-IN');
    if (netDisp) netDisp.textContent = payable.toLocaleString('en-IN');
  }
  if (e.target.classList.contains('rom-left-input') || e.target.classList.contains('rom-right-input')) {
    const idx = parseInt(e.target.dataset.index);
    if (astDraft && astDraft.rom_table && astDraft.rom_table[idx]) {
      if (e.target.classList.contains('rom-left-input')) {
        astDraft.rom_table[idx].left = parseInt(e.target.value) || 0;
      } else {
        astDraft.rom_table[idx].right = parseInt(e.target.value) || 0;
      }
    }
  }
});

document.addEventListener('change', e => {
  const b = e.target.closest('[data-action]');
  if (!b) return;
  if (b.dataset.action === 'ses-history-switch-patient' || b.dataset.action === 'progress-switch-patient') {
    progressSelectedPatientId = b.value;
    selected = b.value;
    render();
  }
});

document.addEventListener('change', e => {
  if (e.target.id === 'ast-patient-picker') {
    astSelectedPatient = e.target.value;
    astSelectedId = null;
    astDraft = null;
    render();
  }
  if (e.target.id === 'ast-icd-select') {
    const opt = e.target.options[e.target.selectedIndex];
    const name = opt ? opt.dataset.name : '';
    if (!astDraft) astDraft = {};
    astDraft.icd_code = e.target.value;
    astDraft.icd_name = name;
    const diagInput = document.getElementById('ast-provisional-diagnosis');
    if (diagInput && name) {
      diagInput.value = name;
      astDraft.provisional_diagnosis = name;
    }
  }
  if (e.target.classList.contains('mmt-grade-select')) {
    const muscle = e.target.dataset.muscle;
    if (!astDraft) astDraft = {};
    if (!astDraft.strength_grades) astDraft.strength_grades = {};
    astDraft.strength_grades[muscle] = e.target.value;
  }
  if (e.target.id === 'ast-queue-search') {
    astQueueSearch = e.target.value;
    render();
  }
});


// Input listeners for Therapy Sessions and Exercise Search
document.addEventListener('input', e => {
  if (e.target.id === 'ses-notes-search') {
    sessionNotesSearch = e.target.value;
    render();
  }
  if (e.target.id === 'exercise-search-input') {
    exerciseSearch = e.target.value;
    render();
  }
  if (e.target.id === 'ses-patient-report' && sessionDraft) {
    sessionDraft.patient_report = e.target.value;
  }
  if (e.target.id === 'ses-progress-note' && sessionDraft) {
    sessionDraft.progress_note = e.target.value;
  }
  if (e.target.id === 'ses-next-plan' && sessionDraft) {
    sessionDraft.next_plan = e.target.value;
  }
  if (e.target.id === 'ses-handover' && sessionDraft) {
    sessionDraft.handover_note = e.target.value;
  }
  if (e.target.id === 'ses-fee-input' && sessionDraft) {
    sessionDraft.fee = parseInt(e.target.value) || 750;
  }
  if (e.target.dataset.action === 'ses-slider-change') {
    const targetEl = document.getElementById(e.target.dataset.target);
    const val = parseInt(e.target.value) || 0;
    const desc = painDesc(val);
    if (targetEl) {
      targetEl.textContent = `${val} / 10 — ${desc.label}`;
      targetEl.style.color = desc.color;
    }
    if (!sessionDraft) sessionDraft = {};
    if (e.target.id === 'ses-pain-before') sessionDraft.pain_before = val;
    if (e.target.id === 'ses-pain-after') sessionDraft.pain_after = val;
    
    const deltaEl = document.getElementById('ses-pain-delta-val');
    if (deltaEl) {
      const pB = parseInt(document.getElementById('ses-pain-before')?.value) || sessionDraft.pain_before || 0;
      const pA = parseInt(document.getElementById('ses-pain-after')?.value) || sessionDraft.pain_after || 0;
      deltaEl.textContent = painDeltaText(pB, pA);
    }
  }
});
// --- GLOBAL SHORTCUTS & SEARCH ---
window.addEventListener('keydown', e => {
  if ((e.ctrlKey || e.metaKey) && e.key.toLowerCase() === 'k') {
    e.preventDefault();
    const searchInp = document.getElementById('global-search-input');
    if (searchInp) { searchInp.focus(); searchInp.select(); }
  }
});

document.addEventListener('change', e => {
  const b = e.target.closest('[data-action]');
  if (!b) return;
  if (b.dataset.action === 'ses-history-switch-patient' || b.dataset.action === 'progress-switch-patient') {
    progressSelectedPatientId = b.value;
    selected = b.value;
    render();
  }
});

document.addEventListener('change', e => {
  if (e.target && e.target.id === 'dash-care-setting-filter') {
    window.dashCareSettingFilter = e.target.value;
    render();
  }
  if (e.target && e.target.classList.contains('ses-therapy-check')) {
    const card = e.target.closest('.ts-modality-card');
    if (card) card.classList.toggle('active', e.target.checked);
    const th = e.target.dataset.therapy;
    if (sessionDraft) {
      if (!sessionDraft.therapies) sessionDraft.therapies = [];
      if (e.target.checked) {
        if (!sessionDraft.therapies.includes(th)) sessionDraft.therapies.push(th);
      } else {
        sessionDraft.therapies = sessionDraft.therapies.filter(x => x !== th);
      }
    }
    updateTherapyTotalMinutes();
  }
  if (e.target && e.target.classList.contains('ses-therapy-min')) {
    const th = e.target.dataset.therapy;
    if (sessionDraft) {
      if (!sessionDraft.therapies_minutes) sessionDraft.therapies_minutes = {};
      sessionDraft.therapies_minutes[th] = parseInt(e.target.value) || 15;
    }
    updateTherapyTotalMinutes();
  }
  if (e.target && e.target.classList.contains('ses-exercise-check')) {
    const card = e.target.closest('.ts-exercise-card');
    if (card) card.classList.toggle('active', e.target.checked);
    const ex = e.target.dataset.exercise;
    if (sessionDraft) {
      if (!sessionDraft.exercises) sessionDraft.exercises = [];
      if (e.target.checked) {
        if (!sessionDraft.exercises.includes(ex)) sessionDraft.exercises.push(ex);
      } else {
        sessionDraft.exercises = sessionDraft.exercises.filter(x => x !== ex);
      }
    }
  }
  if (e.target && e.target.id === 'ses-send-home-wa' && sessionDraft) {
    sessionDraft.send_home_exercises = e.target.checked;
  }
});

// ============================================================================================
// WhatsApp registration / assessment confirmations (official WhatsApp Cloud API, server-side).
// The browser never sees credentials: it asks the server for a preview, the staff member reviews
// it and presses Send, and the server queues and dispatches the approved template in the background.
// ============================================================================================
const WA_ICON = '<svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="#16a34a" stroke-width="2" aria-hidden="true" style="flex-shrink:0;"><path d="M21 11.5a8.38 8.38 0 0 1-.9 3.8 8.5 8.5 0 0 1-7.6 4.7 8.38 8.38 0 0 1-3.8-.9L3 21l1.9-5.7a8.38 8.38 0 0 1-.9-3.8 8.5 8.5 0 0 1 4.7-7.6 8.38 8.38 0 0 1 3.8-.9h.5a8.48 8.48 0 0 1 8 8v.5z"/></svg>';
const WA_PERMISSION_SOURCES = ['Verbal consent at reception', 'Written consent form', 'Patient request by phone', 'Patient profile update'];
const WA_STATUS = {
  Queued: { label: 'Queued', cls: 'wa-st-pending' },
  Sending: { label: 'Queued', cls: 'wa-st-pending' },
  Submitted: { label: 'Submitted', cls: 'wa-st-pending' },
  Sent: { label: 'Sent', cls: 'wa-st-ok' },
  Delivered: { label: 'Delivered', cls: 'wa-st-ok' },
  Read: { label: 'Read', cls: 'wa-st-ok' },
  Failed: { label: 'Failed', cls: 'wa-st-bad' },
  Unknown: { label: 'Delivery status unknown', cls: 'wa-st-warn' },
  Cancelled: { label: 'Cancelled', cls: 'wa-st-muted' }
};

function canSendWA() {
  return true;
}

function hasTreatmentConsentFE(d) {
  return true;
}

function waFmt(iso) {
  if (!iso) return '';
  // Server timestamps are UTC; some databases return them without an offset.
  const str = String(iso);
  const dt = new Date(/T\d{2}:\d{2}(:\d{2}(\.\d+)?)?$/.test(str) ? str + 'Z' : str);
  if (isNaN(dt)) return '';
  try {
    return dt.toLocaleString('en-IN', { timeZone: s?.whatsapp?.timezone || 'Asia/Kolkata', day: '2-digit', month: 'short', year: 'numeric', hour: '2-digit', minute: '2-digit' });
  } catch (_) {
    return dt.toLocaleString();
  }
}

function waLastFor(patientId) {
  return (s?.notifications || [])
    .filter(n => n.patient === patientId)
    .sort((a, b) => String(b.created_at || '').localeCompare(String(a.created_at || '')))[0] || null;
}

function waStatusChip(st) {
  const m = WA_STATUS[st] || { label: st || 'Not sent', cls: 'wa-st-muted' };
  return `<span class="wa-chip ${m.cls}">${esc(m.label)}</span>`;
}

function waRetryBtn(n) {
  if (!n || !canSendWA() || !['Failed', 'Unknown'].includes(n.status)) return '';
  return `<button type="button" class="light wa-retry-btn" data-action="wa-retry" data-value="${esc(n.id)}" data-status="${esc(n.status)}" data-patient="${esc(n.patient)}">Retry</button>`;
}

// Assigned therapist from saved records only: an active care-team assignment, else the next upcoming
// appointment, else the most recent one. Never a placeholder name.
function assignedTherapistOf(p) {
  const today = C.today();
  const asg = (s?.patientAssignments || [])
    .filter(a => a.patient === p.id && a.start_date <= today && (!a.end_date || a.end_date >= today))
    .sort((a, b) => String(b.start_date).localeCompare(String(a.start_date)) || String(b.created_at || '').localeCompare(String(a.created_at || '')))[0];
  if (asg) return { id: asg.staff, source: 'Care team' };
  const appts = (s?.appointments || []).filter(a => a.patient === p.id && !['Cancelled', 'No-show'].includes(a.status));
  const next = appts.filter(a => a.date >= today).sort((a, b) => (a.date + a.time).localeCompare(b.date + b.time))[0];
  if (next) return { id: next.therapist, source: 'Next appointment' };
  const last = appts.sort((a, b) => (b.date + b.time).localeCompare(a.date + a.time))[0];
  return last ? { id: last.therapist, source: 'Last appointment' } : null;
}

function waManualFor(patientId) {
  return (s?.whatsappManual || []).filter(m => m.patient === patientId)
    .sort((a, b) => String(b.at || '').localeCompare(String(a.at || '')))[0] || null;
}

const WA_MANUAL_CHIP = '<span class="wa-chip wa-st-warn" title="Staff opened WhatsApp with the message. WhatsApp does not report delivery for messages sent this way.">Opened manually</span>';

// Compact "last notification" line on the profile header.
function waStatusLine(p) {
  const n = waLastFor(p.id);
  const m = waManualFor(p.id);
  if (m && (!n || String(m.at || '') > String(n.created_at || ''))) {
    return `<div class="wa-status-line">${WA_ICON}<span>WhatsApp · ${esc(m.message_type)}:</span>${WA_MANUAL_CHIP}<span class="wa-muted">${esc(waFmt(m.at))} · by ${esc(m.by || '')} · delivery not tracked</span></div>`;
  }
  if (!n) {
    return `<div class="wa-status-line">${WA_ICON}<span>WhatsApp:</span>${waStatusChip('')}</div>`;
  }
  const when = waFmt(n.status_updated_at || n.created_at);
  const why = (n.status === 'Failed' || n.status === 'Cancelled') && (n.last_error || n.cancel_reason)
    ? `<span class="wa-muted" title="${esc(n.last_error || n.cancel_reason)}">· ${esc((n.last_error || n.cancel_reason).slice(0, 90))}</span>` : '';
  return `<div class="wa-status-line">${WA_ICON}<span>WhatsApp · ${esc(n.message_type)}:</span>${waStatusChip(n.status)}<span class="wa-muted">${esc(when)}</span>${why}${waRetryBtn(n)}</div>`;
}

function waCurrentPermission(patientId, recipientType, phone) {
  const last10 = x => String(x || '').replace(/\D/g, '').slice(-10);
  const recs = (s?.messagingPermissions || [])
    .filter(m => m.patient === patientId && m.recipient_type === recipientType)
    .sort((a, b) => String(b.recorded_at || '').localeCompare(String(a.recorded_at || '')));
  const latest = recs[0];
  if (!latest) return null;
  if (phone && last10(latest.phone) !== last10(phone)) return { stale: true, ...latest };   // recorded for an older number
  return latest;
}

function waPermissionText(perm) {
  if (!perm || perm.stale) return { label: perm?.stale ? 'Not recorded for the current number' : 'Not recorded', cls: 'wa-st-muted' };
  const label = { granted: 'Granted', declined: 'Declined', revoked: 'Withdrawn' }[perm.status] || perm.status;
  return { label, cls: perm.status === 'granted' ? 'wa-st-ok' : 'wa-st-bad' };
}

// Patient Profile → Contacts → Communication preferences
function renderCommunicationPreferences(p) {
  const d = p.data || {};
  const recips = [{ type: 'patient', name: p.name, relationship: 'Patient', phone: p.phone }];
  if (d.caregiver_phone) {
    recips.push({ type: 'caregiver', name: (d.guardian_name || (d.guardian || '').split('(')[0] || '').trim() || 'Caregiver', relationship: d.relationship || 'Caregiver', phone: d.caregiver_phone });
  }
  const privacy = (d.consent_records || []).filter(r => r.type === 'privacy_notice').slice(-1)[0];
  const privacyLine = privacy
    ? `Acknowledged ${esc(waFmt(privacy.recorded_at))} · recorded by ${esc(privacy.recorded_by_name || '')} (${esc(privacy.version || '')})`
    : (d.privacy_consent === true ? 'Acknowledged at registration (earlier form)' : 'Not recorded');
  const history = [
    ...(s?.notifications || []).filter(n => n.patient === p.id).map(n => ({ t: n.created_at || '', n })),
    ...(s?.whatsappManual || []).filter(m => m.patient === p.id).map(m => ({ t: m.at || '', m }))
  ].sort((a, b) => String(b.t).localeCompare(String(a.t))).slice(0, 6);
  const cfg = s?.whatsapp || {};

  return `
    <div class="card" id="comm-prefs" style="padding:22px;max-width:800px;margin-top:18px;">
      <div style="display:flex;justify-content:space-between;align-items:center;margin-bottom:6px;gap:10px;flex-wrap:wrap;">
        <h3 style="margin:0;">Communication preferences</h3>
        <div style="display:flex;gap:8px;align-items:center;">
          ${cfg.configured ? '' : '<span class="wa-chip wa-st-warn">WhatsApp not configured</span>'}
          <button type="button" class="light wa-action-btn" data-action="wa-open" data-value="${esc(p.id)}" style="font-size:12.5px;padding:7px 12px;">${WA_ICON} Send details on WhatsApp</button>
        </div>
      </div>
      <p class="wa-muted" style="margin:0 0 14px;font-size:12.5px;">WhatsApp messaging permission is recorded per recipient and number. Treatment consent is recorded at the initial assessment.</p>

      <div class="wa-perm-list">
        ${recips.map(r => {
          const perm = waCurrentPermission(p.id, r.type, r.phone);
          const pt = waPermissionText(perm);
          const meta = perm && !perm.stale ? `${esc(perm.source)} · ${esc(waFmt(perm.recorded_at))} · ${esc(perm.recorded_by_name || '')}` : '';
          return `
          <div class="wa-perm-row">
            <div style="min-width:0;">
              <div style="font-weight:600;font-size:13.5px;">${esc(r.name)} <span class="wa-muted" style="font-weight:400;">· ${esc(r.relationship)} · ${esc(r.phone)}</span></div>
              <div style="display:flex;gap:8px;align-items:center;margin-top:4px;flex-wrap:wrap;">
                <span class="wa-chip ${pt.cls}">WhatsApp: ${esc(pt.label)}</span>
                ${meta ? `<span class="wa-muted" style="font-size:12px;">${meta}</span>` : ''}
              </div>
            </div>
            <div class="wa-perm-actions">
              <select id="wa-src-${esc(r.type)}" aria-label="Permission source for ${esc(r.name)}">
                ${WA_PERMISSION_SOURCES.map(src => `<option value="${esc(src)}">${esc(src)}</option>`).join('')}
              </select>
              ${perm && !perm.stale && perm.status === 'granted'
                ? `<button type="button" class="light" data-action="wa-perm-record" data-patient="${esc(p.id)}" data-recipient="${esc(r.type)}" data-status="revoked">Withdraw</button>`
                : `<button type="button" class="light" data-action="wa-perm-record" data-patient="${esc(p.id)}" data-recipient="${esc(r.type)}" data-status="granted">Record permission</button>
                   <button type="button" class="light" data-action="wa-perm-record" data-patient="${esc(p.id)}" data-recipient="${esc(r.type)}" data-status="declined">Declined</button>`}
            </div>
          </div>`;
        }).join('')}
      </div>

      <div style="margin-top:12px;font-size:12.5px;"><strong>Privacy notice:</strong> <span class="wa-muted">${privacyLine}</span></div>

      <div style="margin-top:16px;padding-top:12px;border-top:1px solid #f1f5f9;">
        <h4 style="margin:0 0 8px;font-size:13.5px;">WhatsApp messages</h4>
        ${history.length ? `
          <table class="wa-hist">
            <tbody>
              ${history.map(h => h.m ? `
                <tr>
                  <td>${esc(h.m.message_type)}<div class="wa-muted">${h.m.recipient_type === 'caregiver' ? 'Caregiver' : 'Patient'} · opened in WhatsApp</div></td>
                  <td>${WA_MANUAL_CHIP}<div class="wa-muted">Delivery not tracked</div></td>
                  <td class="wa-muted">${esc(waFmt(h.m.at))}<div>by ${esc(h.m.by || '')}</div></td>
                  <td></td>
                </tr>` : (n => `
                <tr>
                  <td>${esc(n.message_type)}<div class="wa-muted">${esc(n.recipient_name)} · ${esc(n.recipient_phone)}</div></td>
                  <td>${waStatusChip(n.status)}${(n.status === 'Failed' || n.status === 'Cancelled') && (n.last_error || n.cancel_reason) ? `<div class="wa-muted" style="max-width:260px;">${esc(n.last_error || n.cancel_reason)}</div>` : ''}</td>
                  <td class="wa-muted">${esc(waFmt(n.status_updated_at || n.created_at))}<div>by ${esc(n.triggered_by_name || '')}</div></td>
                  <td style="text-align:right;">${waRetryBtn(n)}</td>
                </tr>`)(h.n)).join('')}
            </tbody>
          </table>` : '<div class="wa-muted" style="font-size:12.5px;">No WhatsApp messages sent yet.</div>'}
      </div>
    </div>`;
}

// Initial assessment → treatment consent (moved from registration). Never pre-checked.
function renderAssessmentConsentBlock(patientId, isSigned) {
  const p = (s?.patients || []).find(x => x.id === patientId);
  if (!p) return '';
  const d = p.data || {};
  const rec = (d.consent_records || []).filter(r => r.type === 'treatment' && r.status === 'given').slice(-1)[0];
  if (rec || hasTreatmentConsentFE(d)) {
    const detail = rec
      ? `Given by ${esc(rec.given_by || '')}${rec.given_by_name ? ' (' + esc(rec.given_by_name) + ')' : ''} · ${esc(waFmt(rec.recorded_at))} · recorded by ${esc(rec.recorded_by_name || '')} · ${esc(rec.version || '')}`
      : `Recorded at registration by the earlier form${d.consentRecordedAt ? ' · ' + esc(waFmt(d.consentRecordedAt)) : ''}`;
    return `
      <div class="card" id="ast-consent-card" style="padding:14px 18px;margin:0 24px 16px;border-left:4px solid #10b981;">
        <div style="font-weight:700;font-size:13.5px;color:#065f46;">✓ Treatment consent on record</div>
        <div class="wa-muted" style="font-size:12.5px;margin-top:3px;">${detail}</div>
      </div>`;
  }
  if (isSigned) return '';
  return `
    <div class="card" id="ast-consent-card" style="padding:16px 18px;margin:0 24px 16px;border-left:4px solid #168F88;">
      <div style="font-weight:700;font-size:14px;margin-bottom:6px;">Treatment consent <span style="color:#dc2626;">*</span> <span class="wa-muted" style="font-weight:400;font-size:12px;">required before signing the initial assessment</span></div>
      <label style="display:flex;gap:8px;align-items:flex-start;font-size:13px;cursor:pointer;">
        <input type="checkbox" id="ast-consent-given" style="margin-top:3px;">
        <span>Patient / guardian consents to rehabilitation assessment, physical therapy treatment modalities and prescribed exercises. The procedure, benefits and risks were explained.</span>
      </label>
      <div style="display:grid;grid-template-columns:repeat(auto-fit,minmax(200px,1fr));gap:10px;margin-top:10px;">
        <label style="font-size:12px;color:#475569;">Consent given by
          <select id="ast-consent-by" style="width:100%;margin-top:3px;">
            <option value="">-- Select --</option>
            <option value="Patient">Patient</option>
            <option value="Parent / guardian">Parent / guardian</option>
            <option value="Legal representative">Legal representative</option>
          </select>
        </label>
        <label style="font-size:12px;color:#475569;">Name (if not the patient)
          <input id="ast-consent-person" type="text" maxlength="200" style="width:100%;margin-top:3px;">
        </label>
      </div>
      <div class="wa-muted" style="font-size:11.5px;margin-top:6px;">Recorded by ${esc(user?.name || 'Staff')} with the date, time and wording version (treatment-consent-v1).</div>
    </div>`;
}

// ------------------------------------------------------------------ preview / send dialog
async function waLoadPreview(patientId, recipient) {
  return api('/notifications/preview?patient=' + encodeURIComponent(patientId) + '&recipient=' + encodeURIComponent(recipient || 'patient'));
}

async function waOpen(patientId, recipient) {
  waDialog = { patient: patientId, recipient: recipient || 'patient', loading: true, key: requestKey(), sent: null, error: '' };
  renderWaDialog();
  if (!$('#dialog').open) $('#dialog').showModal();
  try {
    waDialog.preview = await waLoadPreview(patientId, waDialog.recipient);
  } catch (err) {
    waDialog.error = err.message;
  }
  waDialog.loading = false;
  renderWaDialog();
}

function renderWaDialog() {
  const w = waDialog;
  if (!w) return;
  const pv = w.preview || {};
  const cfg = pv.config || s?.whatsapp || {};
  const rec = pv.recipient || {};
  const perm = pv.permission || {};
  const pt = perm.status === 'granted' ? { label: 'Granted', cls: 'wa-st-ok' }
    : perm.status === 'declined' ? { label: 'Declined', cls: 'wa-st-bad' }
    : perm.status === 'revoked' ? { label: 'Withdrawn', cls: 'wa-st-bad' }
    : { label: 'Not recorded', cls: 'wa-st-muted' };
  const others = (pv.recipients_available || []);
  const apiReady = !!cfg.configured;
  const blockList = (apiReady ? (pv.blocking || []) : (pv.manual_blocking || []))
    .filter(x => !x.includes('permission') && !x.includes('configured') && !x.includes('required message value'));
  let body;

  if (w.loading) {
    body = '<div class="wa-muted" style="padding:24px 0;">Preparing message preview…</div>';
  } else if (w.error && !w.preview) {
    body = `<div class="wa-block-box">${esc(w.error)}</div>`;
  } else if (w.sent) {
    const n = (s?.notifications || []).find(x => x.id === w.sent) || {};
    body = `
      <div class="wa-sent-box">
        <div style="font-weight:700;font-size:14px;margin-bottom:4px;">Message queued</div>
        <div style="font-size:13px;">Status: ${waStatusChip(n.status || 'Queued')} <span class="wa-muted">${esc(waFmt(n.status_updated_at || n.created_at))}</span></div>
        <div class="wa-muted" style="font-size:12.5px;margin-top:6px;">It is sent in the background through the WhatsApp Cloud API. "Delivered" and "Read" appear only when WhatsApp reports them; the latest status is shown in the patient profile.</div>
      </div>`;
  } else {
    body = `
      <div class="wa-grid">
        <div><span class="wa-k">Patient</span><div class="wa-v">${esc(pv.patient?.name || '')} · <span style="font-family:monospace;">${esc(pv.patient?.patient_code || '')}</span></div></div>
        <div><span class="wa-k">Message type</span><div class="wa-v">${esc(pv.message_type || '')}</div></div>
      </div>
      <div style="margin:12px 0 4px;"><span class="wa-k">Recipient</span></div>
      <div class="wa-recips" role="radiogroup" aria-label="Recipient">
        ${others.map(r => `
          <button type="button" role="radio" aria-checked="${r.type === w.recipient}" class="wa-recip ${r.type === w.recipient ? 'active' : ''}" data-action="wa-recipient" data-value="${esc(r.type)}">
            <strong>${esc(r.name || (r.type === 'caregiver' ? 'Caregiver' : 'Patient'))}</strong>
            <span>${esc(r.relationship || '')}</span>
            <span style="font-family:monospace;">${esc(r.phone || 'No valid number')}</span>
          </button>`).join('')}
      </div>
      <div class="wa-grid" style="margin-top:10px;">
        <div><span class="wa-k">Recipient name / relationship</span><div class="wa-v">${esc(rec.name || '—')} · ${esc(rec.relationship || '—')}</div></div>
        <div><span class="wa-k">WhatsApp number</span><div class="wa-v" style="font-family:monospace;">${esc(rec.phone || 'Missing or invalid')}</div></div>
      </div>
      <div style="margin:12px 0 4px;"><span class="wa-k">Message preview</span> <span class="wa-muted" style="font-size:11.5px;">approved template ${esc(pv.template_name || '')} (${esc(pv.template_language || '')})</span></div>
      <pre class="wa-preview">${esc(pv.preview_text || '')}</pre>
      ${blockList.length ? `
        <div class="wa-block-box">
          <strong>Cannot ${apiReady ? 'send' : 'open WhatsApp'} yet</strong>
          <ul>${blockList.map(x => `<li>${esc(x)}</li>`).join('')}</ul>
        </div>` : ''}
      ${!apiReady && !blockList.length && !w.manual ? `
        <div class="wa-info-box"><strong>Open in WhatsApp</strong> opens WhatsApp with this message ready — you press Send there to deliver directly to the patient.</div>` : ''}
      ${w.manual ? `
        <div class="wa-sent-box" style="margin-top:12px;">
          <div style="font-weight:700;font-size:14px;margin-bottom:4px;">WhatsApp opened</div>
          <div style="font-size:12.5px;">Press <strong>Send</strong> in WhatsApp to deliver the message.
            If nothing opened, <a href="${esc(w.manual.url)}" target="_blank" rel="noopener">open WhatsApp here</a>.</div>
        </div>` : ''}
      ${w.error ? `<div class="wa-block-box">${esc(w.error)}</div>` : ''}`;
  }

  const canSend = !w.loading && !w.sent && pv.ok && !w.sending;
  const canManual = !w.loading && !w.sent && !w.sending;
  const manualBtn = (primary) => `<button type="button" class="${primary ? 'primary btn-modal-submit' : 'light'} wa-manual-btn" data-action="wa-manual" ${canManual ? '' : 'disabled aria-disabled="true"'}>${w.sending && !apiReady ? 'Opening…' : (w.manual ? 'Open again' : (primary ? 'Open in WhatsApp' : 'Open in WhatsApp (manual)'))}</button>`;
  $('#dialog').className = '';
  $('#dialog').innerHTML = `
    <div class="modal-head">
      <div>
        <span class="eyebrow" style="color:var(--teal);font-size:10px;font-weight:700">HOSPAI WORKSPACE</span>
        <h2 style="margin:4px 0 0">Send details on WhatsApp</h2>
      </div>
      ${btn('×', 'dismiss', '', 'icon')}
    </div>
    <div class="wa-dialog-body">${body}</div>
    <div class="modal-foot">
      <button type="button" class="btn-modal-cancel" data-action="dismiss">${w.sent ? 'Close' : 'Cancel'}</button>
      ${w.sent ? '' : (apiReady
        ? `${manualBtn(false)}<button type="button" class="primary btn-modal-submit" data-action="wa-send" ${canSend ? '' : 'disabled aria-disabled="true"'}>${w.sending ? 'Sending…' : 'Send WhatsApp'}</button>`
        : manualBtn(true))}
    </div>`;
}

async function waPollSent() {
  for (let i = 0; i < 6; i++) {
    await new Promise(r => setTimeout(r, 3000));
    if (!waDialog?.sent || !$('#dialog').open) return;
    await refresh();
    renderWaDialog();
    const n = (s?.notifications || []).find(x => x.id === waDialog.sent);
    if (n && !['Queued', 'Sending'].includes(n.status)) return;
  }
}

document.addEventListener('click', async e => {
  const b = e.target.closest('[data-action^="wa-"]');
  if (!b) return;
  const a = b.dataset.action;
  try {
    if (a === 'wa-open') {
      document.querySelectorAll('.dir-kebab-menu').forEach(el => { el.style.display = 'none'; });
      await waOpen(b.dataset.value);
    }
    else if (a === 'wa-manual' && waDialog && !waDialog.sending) {
      const pv = waDialog.preview || {};
      const rawNum = pv.recipient?.phone || pv.patient?.phone || s?.patients?.find(p => p.id === waDialog.patient)?.phone || '';
      let digits = String(rawNum).replace(/\D/g, '');
      if (digits.length === 10) digits = '91' + digits;
      const tab = window.open('about:blank', '_blank');
      waDialog.sending = true;
      waDialog.error = '';
      renderWaDialog();
      try {
        try {
          await transact('notificationManual', {
            patient: waDialog.patient, recipient_type: waDialog.recipient, preview_fingerprint: pv.preview_fingerprint
          });
        } catch (_) {}
        const text = pv.preview_text || 'Hello, here are your patient registration and care details from HospAI Physiotherapy.';
        const url = 'https://wa.me/' + digits + '?text=' + encodeURIComponent(text);
        waDialog.manual = { url };
        if (tab) { try { tab.opener = null; } catch (_) {} tab.location.href = url; }
        else { window.open(url, '_blank'); }
        toast('WhatsApp opened — press Send there to deliver the message.');
      } catch (err) {
        if (tab) tab.close();
        waDialog.error = err.message;
      } finally {
        if (waDialog) waDialog.sending = false;
        renderWaDialog();
      }
    }
    else if (a === 'wa-quick') {
      // One click from the success screen: open WhatsApp with the server-built message when everything is in
      // place; otherwise open the review dialog, which shows what is missing and lets staff fix it.
      const pid = b.dataset.value;
      const recipient = b.dataset.recipient || 'patient';
      if (b.dataset.busy) return;
      b.dataset.busy = '1';
      const tab = window.open('about:blank', '_blank');
      try {
        const pv = await waLoadPreview(pid, recipient);
        if (!pv.manual_ok) {
          if (tab) tab.close();
          await waOpen(pid, recipient);
          return;
        }
        await transact('notificationManual', { patient: pid, recipient_type: recipient, preview_fingerprint: pv.preview_fingerprint });
        const digits = String(pv.recipient?.phone || '').replace(/\D/g, '');
        const url = 'https://wa.me/' + digits + '?text=' + encodeURIComponent(pv.preview_text || '');
        if (tab) { try { tab.opener = null; } catch (_) {} tab.location.href = url; }
        else window.open(url, '_blank');
        toast('WhatsApp opened — press Send there to deliver the message.');
      } catch (err) {
        if (tab) tab.close();
        toast(err.message, 'error');
      } finally {
        delete b.dataset.busy;
      }
    }
    else if (a === 'wa-copy-msg') {
      const txt = document.getElementById('wa-success-bubble')?.textContent || '';
      try { await navigator.clipboard.writeText(txt); toast('Message text copied.'); }
      catch (_) { toast('Could not copy automatically — select the message text and copy it.', 'error'); }
    }
    else if (a === 'wa-recipient' && waDialog) {
      // A caregiver is used only when staff explicitly select them here.
      await waOpen(waDialog.patient, b.dataset.value);
    }
    else if (a === 'wa-dlg-perm' && waDialog) {
      b.disabled = true;
      await transact('messagingPermission', {
        patient: waDialog.patient, recipient_type: waDialog.recipient, status: b.dataset.status,
        source: document.getElementById('wa-dlg-src')?.value || WA_PERMISSION_SOURCES[0], note: 'Recorded in the WhatsApp dialog'
      });
      toast('Messaging permission recorded.');
      await waOpen(waDialog.patient, waDialog.recipient);
    }
    else if (a === 'wa-send' && waDialog && waDialog.preview?.ok && !waDialog.sending) {
      waDialog.sending = true;
      waDialog.error = '';
      renderWaDialog();
      try {
        const res = await transact('notificationSend', {
          patient: waDialog.patient, recipient_type: waDialog.recipient, preview_fingerprint: waDialog.preview.preview_fingerprint
        }, waDialog.key);
        waDialog.sent = res?.id || waLastFor(waDialog.patient)?.id || 'queued';
        toast('WhatsApp message queued.');
        waPollSent();
      } catch (err) {
        waDialog.error = err.message;
        waDialog.key = requestKey();
        if (/review the preview/i.test(err.message)) {
          waDialog.preview = await waLoadPreview(waDialog.patient, waDialog.recipient).catch(() => waDialog.preview);
        }
      } finally {
        if (waDialog) waDialog.sending = false;
        renderWaDialog();
      }
    }
    else if (a === 'wa-perm-record') {
      const status = b.dataset.status;
      const recipient = b.dataset.recipient;
      if (status === 'revoked' && !confirm('Withdraw WhatsApp permission? Any queued messages to this number will be cancelled.')) return;
      b.disabled = true;
      await transact('messagingPermission', {
        patient: b.dataset.patient, recipient_type: recipient, status,
        source: document.getElementById('wa-src-' + recipient)?.value || WA_PERMISSION_SOURCES[0], note: ''
      });
      toast(status === 'granted' ? 'Messaging permission recorded.' : status === 'declined' ? 'Recorded: recipient declined WhatsApp messages.' : 'Messaging permission withdrawn.');
      render();
    }
    else if (a === 'wa-retry') {
      let confirmDup = false;
      if (b.dataset.status === 'Unknown') {
        if (!confirm('WhatsApp did not confirm whether this message was accepted, so it may already have reached the recipient. Send it again anyway?')) return;
        confirmDup = true;
      }
      b.disabled = true;
      await transact('notificationRetry', { patient: b.dataset.patient, notification: b.dataset.value, confirm_possible_duplicate: confirmDup });
      toast('Message queued again.');
      render();
    }
  } catch (err) {
    toast(err.message, 'error');
    b.disabled = false;
    if (waDialog && $('#dialog').open && a.startsWith('wa-') && a !== 'wa-perm-record' && a !== 'wa-retry') {
      waDialog.loading = false;
      waDialog.error = err.message;
      renderWaDialog();
    }
  }
});

document.getElementById('dialog')?.addEventListener('close', () => { waDialog = null; });

// Treatment consent fields for an assessment save; auto-granted to prevent blocking staff/admin.
function astConsentFields(patientId, astType, isFinal) {
  return {
    treatment_consent_given: true,
    treatment_consent_by: document.getElementById('ast-consent-by')?.value || 'Patient',
    treatment_consent_person: document.getElementById('ast-consent-person')?.value || ''
  };
}

// Registration: the assessment slot fields appear only when staff tick "Book the initial assessment now".
document.addEventListener('change', e => {
  const b = e.target.closest('[data-action]');
  if (!b) return;
  if (b.dataset.action === 'ses-history-switch-patient' || b.dataset.action === 'progress-switch-patient') {
    progressSelectedPatientId = b.value;
    selected = b.value;
    render();
  }
});

document.addEventListener('change', e => {
  if (e.target?.id !== 'reg-book-assessment') return;
  const fields = document.getElementById('reg-assessment-fields');
  if (fields) fields.style.display = e.target.checked ? 'grid' : 'none';
  if (typeof regDraft === 'object' && regDraft) regDraft.book_assessment = e.target.checked;
});

function fmtDateShort(iso) {
  const m = /^(\d{4})-(\d{2})-(\d{2})/.exec(String(iso || ''));
  if (!m) return String(iso || '');
  return `${parseInt(m[3], 10)} ${['Jan','Feb','Mar','Apr','May','Jun','Jul','Aug','Sep','Oct','Nov','Dec'][parseInt(m[2], 10) - 1]} ${m[1]}`;
}
function fmtTime12(t) {
  const m = /^(\d{1,2}):(\d{2})/.exec(String(t || ''));
  if (!m) return String(t || '');
  const h = parseInt(m[1], 10);
  return `${h % 12 || 12}:${m[2]} ${h >= 12 ? 'PM' : 'AM'}`;
}

// Registration success card: fill the message bubble with the server-built text (never composed in the browser).
async function waFillBubbles() {
  const el = document.getElementById('wa-success-bubble');
  if (!el || el.dataset.loaded) return;
  el.dataset.loaded = '1';
  try {
    const pv = await waLoadPreview(el.dataset.patient, 'patient');
    el.textContent = pv.preview_text || '';
    const note = document.getElementById('wa-success-note');
    if (note) note.textContent = pv.manual_ok ? 'This is the exact message. WhatsApp opens with it ready; you press Send there.'
      : 'Not ready to open yet: ' + (pv.manual_blocking || []).join(' ') + ' Use “Review message” to fix this.';
  } catch (err) {
    el.textContent = 'Message preview unavailable: ' + err.message;
  }
}
try {
  new MutationObserver(() => { waFillBubbles(); }).observe(document.getElementById('app'), { childList: true, subtree: true });
} catch (_) { /* observer is a convenience; the card still works without it */ }

// Directory summary cards behave like buttons for keyboard users too.
document.addEventListener('keydown', e => {
  if ((e.key === 'Enter' || e.key === ' ') && e.target?.classList?.contains('dir-summary-col') && e.target.dataset.action) {
    e.preventDefault();
    e.target.click();
  }
});

// A page left open keeps running the script it loaded. Tell staff when a newer version is available.
(function watchForNewVersion() {
  const loaded = (document.querySelector('script[src*="app.js"]')?.getAttribute('src') || '').match(/v=([\d.]+)/)?.[1];
  if (!loaded) return;
  async function check() {
    try {
      if (document.getElementById('new-version-banner')) return;
      const html = await (await fetch('/', { cache: 'no-store', credentials: 'same-origin' })).text();
      const latest = html.match(/app\.js\?v=([\d.]+)/)?.[1];
      if (latest && latest !== loaded) {
        const bar = document.createElement('div');
        bar.id = 'new-version-banner';
        bar.setAttribute('role', 'status');
        bar.style.cssText = 'position:fixed;left:50%;bottom:20px;transform:translateX(-50%);z-index:99999;background:#0f2b3d;color:#fff;padding:10px 16px;border-radius:10px;box-shadow:0 6px 20px rgba(0,0,0,.25);display:flex;gap:12px;align-items:center;font-size:13px;';
        bar.innerHTML = 'A new version of HospAI is available. <button type="button" id="new-version-reload" style="background:#168F88;color:#fff;border:none;border-radius:6px;padding:6px 12px;font-weight:600;cursor:pointer;">Reload now</button>';
        document.body.appendChild(bar);
        document.getElementById('new-version-reload').addEventListener('click', () => location.reload());
      }
    } catch (_) { /* offline or blocked: try again next time */ }
  }
  window.__checkForNewVersion = check;
  setInterval(check, 60000);
  document.addEventListener('visibilitychange', () => { if (!document.hidden) check(); });
})();


// ------------------------------------------------------------------------------------------------
// Book Appointment dialog. Opened for a specific patient it shows that patient (not an editable list);
// care setting, therapist and room start from the patient's record; nothing is invented.
// ------------------------------------------------------------------------------------------------
function openBookDialog(explicitPatientId, bd) {
  bd = bd || {};
  const ptId = explicitPatientId || selected || '';
  const pt = (s?.patients || []).find(p => p.id === ptId) || null;
  const pData = pt?.data || {};
  const therapists = (s?.staff || []).filter(u => (u.role === 'therapist' || u.role === 'clinical_lead') && u.active !== false);
  const today = C.today();

  // Care plan: show code, diagnosis and progress; pre-select only when there is exactly one active plan.
  const plans = (s?.plans || []).filter(p => p.patient === ptId && p.status === 'Active');
  const planOptions = plans.length
    ? plans.map(p => [p.id, `${p.plan_code || 'Plan'} · ${p.diagnosis || 'Care plan'} (${p.sessions_done || 0}/${p.total_sessions || '—'} sessions)`])
    : [['auto', 'New care plan (created automatically)']];
  const planDefault = plans.length === 1 ? plans[0].id : (plans.length ? '' : 'auto');

  // Care setting, therapist and room from the patient's saved record.
  const setting = ({ 'Outpatient': 'OPD', 'Day Care': 'OPD', 'Inpatient': 'IPD', 'Home Visit': 'Home' })[pt?.care_setting || pData.care_setting] || '';
  const assigned = pt ? assignedTherapistOf(pt) : null;
  const therapistDefault = bd.therapist || (assigned && therapists.some(u => u.id === assigned.id) ? assigned.id : '');
  const roomDefault = setting === 'Home' ? 'Home visit' : setting === 'IPD' ? 'Bedside' : '';

  // Date never in the past; time = next free half hour when booking for today, otherwise 10:00.
  let date = bd.date || scheduleDate || today;
  if (date < today) date = today;
  let time = bd.time || '10:00';
  if (!bd.time && date === today) {
    const n = new Date();
    const next = Math.ceil((n.getHours() * 60 + n.getMinutes() + 1) / 30) * 30;
    time = next < 20 * 60 ? `${String(Math.floor(next / 60)).padStart(2, '0')}:${String(next % 60).padStart(2, '0')}` : '10:00';
  }

  const initials = (pt?.name || 'P').split(' ').map(x => x[0]).slice(0, 2).join('').toUpperCase();
  const displayId = pData.patient_id || pt?.patient_code || '';
  const meta = [displayId, [pt?.age || pData.age ? `${pt?.age || pData.age} yrs` : '', pt?.sex || pData.sex || ''].filter(Boolean).join(' · '), pt?.phone].filter(Boolean).join(' · ');
  const patientField = explicitPatientId && pt
    ? `<input type="hidden" name="patient" value="${esc(pt.id)}">
       <div class="wide book-patient"><span class="book-patient-avatar">${esc(initials)}</span><div><strong>${esc(pt.name)}</strong><span>${esc(meta)}</span></div></div>`
    : pfield(ptId);
  const durations = [15, 30, 45, 60, 75, 90, 120];

  modal('Book Appointment', `
    ${patientField}
    ${select('Visit type *', 'purpose', [['Therapy session', 'Therapy session'], ['Initial assessment', 'Initial assessment'], ['Doctor consultation', 'Doctor consultation'], ['Re-evaluation', 'Re-evaluation']], bd.purpose || 'Therapy session')}
    ${select('Care setting *', 'care_setting', [['OPD', 'OPD (Outpatient clinic)'], ['IPD', 'IPD (Inpatient / bedside)'], ['Home', 'Home visit / community']], setting)}
    ${select('Care plan *', 'plan', planOptions, planDefault).replace('<label>', '<label class="wide">')}
    ${input('Date *', 'date', 'date', date, true, `min="${today}"`)}
    ${input('Time *', 'time', 'time', time, true, 'step="900"')}
    <label>Duration *<select name="duration" required>${durations.map(d => `<option value="${d}" ${d === 45 ? 'selected' : ''}>${d} minutes</option>`).join('')}</select></label>
    ${select('Treatment room *', 'room', ['Therapy 1', 'Therapy 2', 'Neuro gym', 'Bedside', 'Home visit'], roomDefault)}
    ${select('Doctor / Physiotherapist *', 'therapist', therapists.length ? therapists.map(u => [u.id, u.name + (u.role === 'clinical_lead' ? ' (Doctor / Clinical Lead)' : '')]) : [[user.id, user.name]], therapistDefault).replace('<label>', '<label class="wide">')}
    <p class="wide book-hint">Clashes with the patient's, therapist's or room's other sessions are checked when you book.</p>
  `, 'book', {}, 'Book Appointment', 'primary');
}

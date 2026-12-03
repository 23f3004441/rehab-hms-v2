# HosPAI Rehab v2 Frontend Conventions

## 1. File Layout (`v2/frontend/`)

- `index.html`: Authenticated workspace shell (left 9-item navigation, top bar with branch/user/account menu, drawer/modal/toast roots). Loads `/css/tokens.css`, `/css/app.css`, and ES module `/js/shell.js`.
- `login.html`: Standalone sign-in screen loading `/css/tokens.css`, `/css/app.css`, and ES module `/js/login.js`.
- `css/tokens.css`: All palette and typography CSS custom properties.
- `css/app.css`: Layout, cards, tables, drawers, modals, tabs, form fields, badges, and empty/error states.
- `js/api.js`: `apiRequest(path, options)` fetch wrapper adding `X-Requested-With: hospai` on state-changing requests (`POST`, `PUT`, `PATCH`, `DELETE`), sending same-origin credentials, redirecting to `/login.html` on `401`, and throwing `ApiError(status, code, message)` parsed from `{"error": {"code", "message"}}`.
- `js/ui.js`: Shared DOM helpers (`el`, `clear`, `showToast`, `renderLoading`, `renderEmpty`, `renderError`, `createTable`, `createFormField`, `createMoreMenu`, `openDrawer`, `closeDrawer`, `openModal`, `confirmDialog`).
- `js/shell.js`: Loads `GET /api/me`, renders branch badge, user summary, account menu (`Change password`, `Log out`), server-computed 9-item sidebar, and enforces `must_change_password` before unlocking workspace screens.
- `js/login.js`: Form handler for `/api/auth/login`.
- `js/screens/`:
  - `home.js` (`Home`)
  - `placeholder.js` (`Patients`, `Calendar`, `Inpatient`, `Billing`, `Pharmacy`, `Lab`, `Reports`, and Admin `Time and pay`)
  - `change_password.js` (voluntary and forced password change)
  - `admin.js` (permission-filtered Admin tab host)
  - `admin_staff.js` (`Staff` tab: search, status filter, add modal, edit drawer, temp password one-time banner, More -> Reset password / Deactivate / Reactivate)
  - `admin_roles.js` (`Roles` tab: role list, permission grid by area, read-only lock on `Admin`, custom role create/edit/deactivate)
  - `admin_catalogues.js` (`Catalogues` tab: 10-list picker, rupee display/input, side-drawer edit, More -> Deactivate/Reactivate)
  - `admin_setup.js` (`Setup` tab: grouped settings cards, branch holidays, autocorrect shortcuts)
  - `admin_audit.js` (`Audit log` tab: filters, 50/page pagination, expandable before/after key-value snapshot rows)

## 2. CSS Tokens (`css/tokens.css`)

| Token | Value | Usage |
|---|---|---|
| `--primary` | `#0F6E9E` | Primary action button fill |
| `--primary-hover` | `#0B5A82` | Primary hover and active nav text |
| `--accent` | `#14B8C4` | Brand indicator and keyboard focus ring |
| `--bg` | `#F4F9FC` | Page background |
| `--card` | `#FFFFFF` | Card, sidebar, drawer, and modal surface |
| `--soft` | `#DCEBF7` | Selected row, table headers, branch pill, active tab |
| `--notice` | `#FFE5DA` | Temporary password / notice callout surface |
| `--notice-border` | `#F2C1AE` | Notice callout border |
| `--chart-2` | `#C98FAE` | Secondary chart series |
| `--success-bg` | `#DDF2EC` | Active badge and success toast fill |
| `--success-text` | `#1E6B57` | Active badge and success toast text |
| `--danger-bg` | `#FFE4E8` | Error box and inactive badge fill |
| `--danger-text` | `#B3263F` | Error box and inactive badge text |
| `--text` | `#1F2D3A` | Primary readable body text (15px base) |
| `--muted` | `#5C6B79` | Secondary labels and helper text |
| `--border` | `#D6E0E8` | Card, input, and table borders |

## 3. UI Rules & Security Hygiene

1. **No inline scripts, inline styles, CDNs, or em dashes**: Every script is a static ES module under `/js/`, all styling lives in `/css/`, system fonts only, and no `\u2014` characters appear anywhere in `v2/frontend/`.
2. **One primary button per screen**: Each view or active drawer has a single `.btn-primary` action; secondary/destructive actions (reset password, deactivate, edit role details) live inside `createMoreMenu(...)` or confirmation modals, and actions are never duplicated in two places.
3. **All three states everywhere**: Every screen/tab renders loading (`renderLoading`), empty (`renderEmpty` or table `emptyText`), and error (`renderError` with retry) states.
4. **Server-driven options and menus**: Dropdown choices come from `/api/catalogues/options` and `/api/catalogues/ref-items`, and sidebar items come strictly from `/api/me.menu`.

## 4. Adding a Later Module Screen & Menu Rule

1. **Backend permission & menu rule**: Ensure the permission key exists in `v2/scripts/bootstrap.py` (`PERMISSION_CATALOGUE`) and its visibility check is mapped inside `compute_menu()` in `v2/backend/app/core/permissions.py` (preserving the canonical 9-item order: `Home, Patients, Calendar, Inpatient, Billing, Pharmacy, Lab, Reports, Admin`).
2. **Backend router**: Create `v2/backend/app/schemas/<module>.py` and `v2/backend/app/routers/<module>.py` with `dependencies=[Depends(enforce_csrf)]`, `require_permission(...)` / `visible_patient_filter(ctx)` enforcement, and `write_audit(...)` inside the same transaction. Mount the router in `v2/backend/app/main.py`.
3. **Frontend screen**: Add `v2/frontend/js/screens/<module>.js` exporting `render<Module>Screen(container, ctx)` using `apiRequest` and `ui.js` helpers, then replace the corresponding entry in `SCREEN_REGISTRY` inside `v2/frontend/js/shell.js`.

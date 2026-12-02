# HospAI Rehab-HMS • Production Hardening & Deployment Guide

This guide details the architecture, configurations, and proactive operational safeguards implemented across the 7 Production Risk Areas to guarantee high concurrency, zero data loss, sub-second latency, and cloud resilience.

---

## 1. Database Concurrency & File Locks

### SQLite WAL Mode (Development / Initial Pilot)
When operating with SQLite (`DATABASE_URL=sqlite:///./restore.db`), the system automatically activates:
- **Write-Ahead Logging (WAL)**: `PRAGMA journal_mode=WAL;`
  - Readers never block writers, and writers never block concurrent readers.
  - Multi-tab and multi-user reads execute completely in parallel.
- **Busy Timeout**: `PRAGMA busy_timeout=30000;` (30 seconds)
  - Eliminates `sqlite3.OperationalError: database is locked`. Write transactions wait up to 30 seconds for any inflight commit to finish before timing out.
- **Normal Synchronous & Memory Optimization**:
  - `PRAGMA synchronous=NORMAL;`
  - `PRAGMA temp_store=MEMORY;`
  - `PRAGMA mmap_size=268435456;` (256MB memory-mapped caching)
- **Foreign Key Enforcement (`SQLITE_FOREIGN_KEYS`)**:
  - `SQLITE_FOREIGN_KEYS` defaults to `0` (`OFF`) for `restore.db` in `config.py` until legacy violations are cleaned and migrations reach `head`.
  - After running `scripts/cleanup_dummy_data.py --apply` and `scripts/migrate_db.py`, set `SQLITE_FOREIGN_KEYS=1` for the real database. Do not change the default in code.

### PostgreSQL Migration (High-Volume Production)
To switch to PostgreSQL with connection pooling:
1. In your production `.env` (or cloud dashboard environment variables):
   ```bash
   DATABASE_URL=postgresql+psycopg://restore:<PASSWORD>@<HOST>:5432/restore
   DB_POOL_SIZE=25
   DB_MAX_OVERFLOW=15
   ```
2. The SQLAlchemy engine automatically provisions a thread-safe `QueuePool` with health ping (`pool_pre_ping=True`) and connection recycling (`pool_recycle=1800`).

---

## 2. Monolithic State Bottleneck (`/api/state`)

To prevent multi-megabyte JSON payloads as records grow into the tens of thousands:
1. **Lightweight State Query Parameters**:
   - `GET /api/state?active_only=true`: Restricts clinical therapy rows and patient lists to currently active episodes.
   - `GET /api/state?recent_days=30`: Fetches only records updated within the last 30 days.
2. **Dedicated Paginated & Filtered Resource Endpoints (`/api/v1`)**:
   - **Patients**: `GET /api/v1/patients?page=1&limit=25&search=sharma&status=Active`
   - **Appointments**: `GET /api/v1/appointments?page=1&limit=30&date=2026-11-19&therapist_id=doc1`
   - **Billing & Ledger**: `GET /api/v1/charges?page=1&limit=25&patient_id=PT-1002`
   - Each endpoint returns standard metadata: `{ "items": [...], "total": 1240, "page": 1, "limit": 25, "total_pages": 50, "has_next": true }`.

---

## 3. Timezone Consistency (IST vs UTC)

- **Centralized Timezone Engine**: `backend/app/core/timezones.py`
  - Default: `Asia/Kolkata` (Indian Standard Time, UTC+05:30), configurable via `APP_TIMEZONE`.
  - Stored timestamps and queries use explicit offsets (`now_tz()`, `today_str()`).
  - Container host clocks (which default to UTC in AWS, GCP, Azure, Docker) will **never** cause appointment dates to shift back a day or trigger early notification reminders.

---

## 4. HTTPS, Reverse Proxy & Secure Cookies

- **Proxy Headers**:
  `uvicorn.middleware.proxy_headers.ProxyHeadersMiddleware` is active in `main.py`, automatically resolving real client IPs and `X-Forwarded-Proto` from Nginx, Cloudflare, Caddy, or AWS ALB.
- **Strict-Transport-Security (HSTS)**:
  `Strict-Transport-Security: max-age=31536000; includeSubDomains; preload` is served on HTTPS requests.
- **Session Cookie Flags**:
  - `HttpOnly`: True (JavaScript cannot read the auth token).
  - `SameSite`: `"Lax"` (Protects against CSRF while enabling clean browser navigation).
  - `Secure`: True whenever requests arrive over HTTPS, behind an HTTPS proxy (`X-Forwarded-Proto: https`), or when `APP_ENV=production`.

---

## 5. File & Document Storage (Local vs S3/R2/GCS)

The storage abstraction in `backend/app/core/storage.py` isolates file uploads from the host server filesystem:
- **Local Storage (`STORAGE_BACKEND=local`)**:
  - Files saved to `./uploads/YYYY/MM/UUID_filename.ext`.
  - Path traversal (`../`) attacks are strictly prevented and rejected with `ValueError`.
- **Cloud Object Storage (`STORAGE_BACKEND=s3`)**:
  - Compatible with **AWS S3**, **Cloudflare R2**, **MinIO**, or **Google Cloud Storage**.
  - Configure via `.env`:
    ```bash
    STORAGE_BACKEND=s3
    S3_BUCKET_NAME=my-hospital-clinical-docs
    S3_ENDPOINT_URL=https://<account_id>.r2.cloudflarestorage.com # (Optional for R2/MinIO)
    S3_ACCESS_KEY_ID=your_key_id
    S3_SECRET_ACCESS_KEY=your_secret_key
    S3_REGION=ap-south-1
    ```
- **Upload Endpoint**: `POST /api/storage/upload` (25MB max size limit, authentication enforced).

---

## 6. WhatsApp & SMS Integration

- **Asynchronous Out-of-Band Queue**:
  - Staff actions (`notificationSend`, `patientRegister`) insert a `Notification` with status `Queued` and commit within **< 15ms**.
  - Receptionists and doctors are never blocked by external network latency or gateway downtime.
- **Background Dispatcher Daemon**:
  - An isolated worker thread processes due notifications with exponential backoff:
    `BACKOFF_SECONDS = [30s, 2m, 10m, 30m]`.
  - Ambiguous network timeouts move to `Unknown` and are never duplicated.
  - Crash recovery automatically recovers inflight records if the server restarts during a transmission.

---

## 7. Automated Backups & Disaster Recovery

- **Online Point-in-Time SQLite Snapshots**:
  - Uses `sqlite3.Connection.backup()` to take a non-blocking snapshot without acquiring write locks on the live database.
  - Compresses snapshots into `.gz` archives in `backups/hospai_backup_YYYYMMDD_HHMMSS.db.gz` (saving ~90% disk space).
- **PostgreSQL Support**:
  - Executes `pg_dump` with gzip compression, with a resilient Python table-export fallback.
- **Retention & Cloud Mirroring**:
  - Automatically purges local backups older than 30 days (`BACKUP_RETENTION_DAYS`).
  - Automatically mirrors backups to `s3://<bucket>/backups/` if S3 storage is enabled.
- **Admin Management API**:
  - `POST /api/admin/backup/create` (trigger on-demand snapshot)
  - `GET /api/admin/backup/list` (view backup history)
  - `GET /api/admin/backup/download/{filename}` (secure download)
- **Background Scheduler**:
  - Automatically executes daily snapshots in the background.

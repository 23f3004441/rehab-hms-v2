# Development deployment and eventual release checklist

This archive is a development foundation. The Docker configuration and PostgreSQL runtime have not been executed in this environment. Verify them on a development host first.

For local setup, follow README.md. Run migrations explicitly before starting the new application version. Do not auto-create or drop tables on API startup. `init-centre` is idempotent and adds only missing settings/beds; it does not insert patients.

Before any real patient data:

- Complete the outstanding clinical and account workflows and obtain centre acceptance.
- Use a private development/staging environment until approved. Do not expose unauthenticated development documentation publicly.
- Place the API behind a trusted HTTPS reverse proxy, set `APP_ENV=production`, keep the DB private and use non-default secrets. Configure proxy rate limits/body limits and trusted forwarding appropriately.
- Pin reviewed image digests and review dependency advisories. `requirements.lock` records the full tested Python environment; runtime direct requirements are pinned separately.
- Use a least-privilege runtime DB role separate from the migration/backup role. Compose's single DB role is a development convenience.
- Establish backups, restore drills, retention policy, monitoring, access review and incident handling. Audit entries are not independently tamper-evident.
- Run the full test suite against PostgreSQL and validate concurrency with multiple API workers.
- Inspect print/PDF pagination, all centre addresses and clinician sign-off needs on the actual printers.

## Backup

Run `sh scripts/backup.sh` from the project root. This uses PostgreSQL custom-format pg_dump and writes a restricted-permission file under backups/. It does not include attachments; attachments are not implemented yet. Do not place backups in the source repository or web root.

## Restore drill

Create a separate empty restore-test database using your database administrator's process. Restore the dump into that database with pg_restore --no-owner --no-acl. Run migrations and verify row counts, application sign-in and sample accounts against that restored database. Never test restore over the live DB, and do not use --clean against a database whose contents must be kept.

The backup script itself is included but has not been exercised against a PostgreSQL server here. The release must not be called production-ready until a fresh-host setup and restore drill pass.

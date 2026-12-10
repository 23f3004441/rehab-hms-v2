# Test checklist for DB-2A (finance and MIS schema)

Plain steps for the tester. Run the commands in PowerShell. Replace `<password>` with a password you choose.

## Set up

1. Fetch and switch to the branch, from the project root:
   `git fetch origin`
   `git checkout v2/db-2a`
   `git pull`
2. Delete your old dev database if you have one (it is not in git): delete `v2\hospai_v2.db` and any `hospai_v2.db-wal` and `hospai_v2.db-shm` next to it.
3. Build the database. From `v2\backend`:
   `..\..\.venv\Scripts\python.exe -m alembic upgrade head`
   `..\..\.venv\Scripts\python.exe ..\scripts\bootstrap.py`
   Both must finish without a red error. Bootstrap should print "Bootstrap complete".
4. Create your admin login. From `v2\backend`:
   `..\..\.venv\Scripts\python.exe ..\scripts\create_admin.py --username admin --full-name "Test Admin" --password <password>`
   It should print "Created admin user". (Bootstrap does not create a login, this command does. Running it twice with the same username is refused.)
5. Start the app. From `v2\backend`:
   `..\..\.venv\Scripts\python.exe -m uvicorn app.main:create_app --factory --port 8010`
   Open http://127.0.0.1:8010 in the browser.

## Automatic tests

From the project root: `.\.venv\Scripts\python.exe -m pytest .\v2\backend\tests -q`
Expected: `283 passed, 7 skipped` (about 5 minutes). The 7 skipped are placeholders and are normal. Any failure: send the last 30 lines.

## By-eye checklist

- [ ] Login page opens and you can sign in as admin with the password you chose.
- [ ] No red errors appear in the browser console (press F12, Console tab) after signing in.
- [ ] Open the roles list (Admin area). It shows these roles besides Admin, Doctor, Therapist, Nurse, Reception, Pharmacist, Lab technician: Finance Manager, HR Manager, Operations Manager, Clinical Head, Department Head, Management.
- [ ] Open Admin catalogues or settings: the page loads with no error.
- [ ] Create a doctor with working hours, register a patient, book an appointment, then reschedule it to a later time the same day. It moves and shows the new time.
- [ ] The black terminal running the app shows no "Traceback" and no lines ending in 500.
- [ ] Stop the app with Ctrl+C.

Report pass or the failing step, with a screenshot of any red error.

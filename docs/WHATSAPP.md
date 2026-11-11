# WhatsApp registration and assessment confirmations

HospAI can send patients a WhatsApp message confirming their registration, or confirming an
initial assessment once it is booked. It uses the official **WhatsApp Cloud API** (Meta) and
**approved utility templates**. It does not use WhatsApp Web automation, and a `wa.me` link is never
presented as API sending. Where the Cloud API is not set up yet, staff can use the clearly labelled
**Open in WhatsApp** hand-off (see below). It is never recorded as Sent or Delivered.

## How it works

1. A staff member clicks **Send details on WhatsApp**. The button appears in three places: the
   registration success screen, the Patient Directory row menu, and the Patient Profile (header,
   plus Contacts → Communication preferences).
2. The server builds the exact message from saved records (`GET /api/notifications/preview`). It
   also returns every reason the message cannot be sent yet: a missing or invalid number, missing
   permission, WhatsApp not configured, or a placeholder clinic name or phone.
3. Staff review the recipient, the number, the permission status and the message text, then click
   **Send WhatsApp**. The server re-checks everything, saves a `Queued` notification and returns at
   once. Nothing is ever sent automatically, and nothing is sent before the patient record is saved.
4. A background dispatcher in the API process submits queued messages to the Cloud API.
5. Meta's signed webhooks move the status forward: `Sent` → `Delivered` → `Read`, or `Failed`.

### Open in WhatsApp (manual hand-off)

When the Cloud API is **not configured** (or when staff prefer it), **Open in WhatsApp** opens
`https://wa.me/<number>` with the exact message from the preview already filled in. Staff press **Send**
inside WhatsApp themselves.

- The message is the same server-built text as the tracked path. Nothing is composed in the browser,
  and no placeholder or guessed value is ever inserted.
- The same checks apply: valid number, recorded messaging permission, real clinic name and phone,
  and a preview that has not changed. Without permission the button is disabled and the dialog offers
  **Record permission**. The caregiver is used only when explicitly selected.
- The server records an audit entry (who, when, which recipient and message type). It is **not** a
  notification: it never appears as Sent, Delivered or Read. The profile shows **Opened manually**
  with a note that delivery is not tracked.
- On the registration success screen the green **Open in WhatsApp** button does this in one click when
  everything is in place. Otherwise it opens the review dialog, which shows what is missing.
- When the Cloud API **is** configured, the dialog offers the tracked **Send WhatsApp** as the primary
  action, with the manual hand-off as a secondary button.

### Statuses

| Status | Meaning |
|---|---|
| (none) | Not sent |
| Queued | Saved; waiting for the dispatcher (shown as "Queued" while it is being sent) |
| Submitted | Cloud API accepted the request and returned a message id. This is not proof of delivery. |
| Sent / Delivered / Read | Reported by a WhatsApp webhook. They are never assumed. |
| Failed | Rejected (permanent error), or transient errors ran out of retries |
| Delivery status unknown | The request timed out after it may have reached Meta. It is never resent automatically. |
| Cancelled | Cancelled before it was sent, because permission was withdrawn, the number changed, the appointment changed or was cancelled, or an assessment was booked after a registration-only message was queued |

**Retry** appears for `Failed` and `Delivery status unknown`. It needs the same permission as
sending. Retrying an "unknown" message asks for confirmation first, because the patient may
already have received it.

### Which template is used

| Situation | Template key | Approved template name |
|---|---|---|
| No confirmed initial assessment | `registration` | `hospai_registration_confirmation` |
| Assessment with both therapist and room | `assessment_full` | `hospai_assessment_confirmation_full` |
| Assessment with therapist only | `assessment_therapist` | `hospai_assessment_confirmation_therapist` |
| Assessment with room only | `assessment_room` | `hospai_assessment_confirmation_room` |
| Assessment with neither | `assessment_basic` | `hospai_assessment_confirmation_basic` |

A **confirmed assessment** is an upcoming appointment that staff booked with **Visit type =
Initial assessment** and status Scheduled/Booked. The following are not treated as a confirmed
assessment:

- the preferred date or slot from registration
- the preferred therapist
- the registration time
- a therapy-session booking

A Home visit has no room line. All dates and times use `CLINIC_TIMEZONE`.

## Templates to create in WhatsApp Manager

Create each template with these settings:

- **Category: Utility**
- **Language: English (`en`)**, or whatever language you set in `WHATSAPP_TEMPLATE_LANGUAGE`
- Body variables are **positional** (`{{1}}`, `{{2}}`, …) and must keep the order shown
- No header, buttons, clinical content or payment content

The server sends the variables as `body` text parameters in this order. It refuses to send if any
value is empty or a placeholder.

### `hospai_registration_confirmation`
```
Hello {{1}},
Your registration at {{2}} is complete.

Patient ID: {{3}}
Registered on: {{4}} at {{5}}

Your assessment appointment has not yet been confirmed.
For assistance, contact {{6}}.
```
1 patient name · 2 clinic name · 3 patient ID · 4 registration date · 5 registration time · 6 clinic phone

### `hospai_assessment_confirmation_full`
```
Hello {{1}},
Your registration at {{2}} is complete.

Patient ID: {{3}}
Assessment: {{4}} at {{5}}
Therapist: {{6}}
Room: {{7}}

Please be ready for your assessment at the scheduled time.
For assistance, contact {{8}}.
```
1 patient name · 2 clinic name · 3 patient ID · 4 appointment date · 5 appointment time · 6 assigned therapist · 7 assigned room · 8 clinic phone

### `hospai_assessment_confirmation_therapist`
Same as the full template without the `Room:` line. Variables: 1 name · 2 clinic · 3 patient ID ·
4 date · 5 time · 6 therapist · 7 clinic phone.

### `hospai_assessment_confirmation_room`
Same as the full template without the `Therapist:` line. Variables: 1 name · 2 clinic · 3 patient
ID · 4 date · 5 time · 6 room · 7 clinic phone.

### `hospai_assessment_confirmation_basic`
Same as the full template without the `Therapist:` and `Room:` lines. Variables: 1 name ·
2 clinic · 3 patient ID · 4 date · 5 time · 6 clinic phone.

If WhatsApp Manager approves a template under a different name, set
`WHATSAPP_TEMPLATE_<KEY>` (for example `WHATSAPP_TEMPLATE_REGISTRATION=...`). If you change the
wording, increase the template `version` in `backend/app/messaging.py` and update the preview text.

## Environment variables (server only)

| Variable | Default | Purpose |
|---|---|---|
| `WHATSAPP_ENABLED` | `false` | Master switch. The UI shows "WhatsApp not configured" until this is `true` and the next two are set |
| `WHATSAPP_PHONE_NUMBER_ID` | – | Cloud API phone-number ID (not the phone number itself) |
| `WHATSAPP_ACCESS_TOKEN` | – | System-user access token with `whatsapp_business_messaging` permission |
| `WHATSAPP_APP_SECRET` | – | Meta app secret; used to check `X-Hub-Signature-256` on webhooks |
| `WHATSAPP_WEBHOOK_VERIFY_TOKEN` | – | A random string you choose; Meta echoes it during webhook verification |
| `WHATSAPP_API_VERSION` | `v24.0` | Graph API version |
| `WHATSAPP_GRAPH_BASE_URL` | `https://graph.facebook.com` | Change only to point at a local mock during testing |
| `WHATSAPP_TEMPLATE_LANGUAGE` | `en` | Language code of the approved templates |
| `WHATSAPP_DEFAULT_COUNTRY_CODE` | `91` | Added to 10-digit mobile numbers. Only Indian mobiles (`6-9` + 9 digits) or full `+`-prefixed numbers are accepted |
| `CLINIC_TIMEZONE` | `Asia/Kolkata` | Timezone for message dates and times |
| `WHATSAPP_DISPATCHER` | `on` | Set to `off` to stop the in-process background sender |

Put real values only in the server `.env` file or the deployment secret store. They are never
sent to the browser, never written to logs, and never included in `/api/state`. Only a
secret-free "configured / missing variable names" status is exposed.

The clinic **name** and **contact phone** come from Settings → Centre Settings. The placeholder
"Configure contact number" blocks sending.

## Webhook setup

1. Expose the API over **public HTTPS** (for example `https://<your-domain>/api/whatsapp/webhook`).
2. In the Meta app dashboard, go to **WhatsApp → Configuration → Webhook**:
   - Callback URL: `https://<your-domain>/api/whatsapp/webhook`
   - Verify token: the value of `WHATSAPP_WEBHOOK_VERIFY_TOKEN`
   - Click **Verify and save**. The server answers `GET` with `hub.challenge` only when the token
     matches.
3. Subscribe to the **`messages`** webhook field. This field carries both message statuses and
   inbound messages.
4. Make sure `WHATSAPP_APP_SECRET` is set. Every `POST` is checked against
   `X-Hub-Signature-256` (HMAC-SHA256 of the raw body):
   - an invalid signature gets `401`
   - a missing secret gets `503`, so events are never accepted unauthenticated

How webhook events are processed:

- **Deduplicated**: each `(message id, status, timestamp)` is stored once in `whatsapp_webhook_events`.
- **Out-of-order safe**: status only moves forward. `Read` is not downgraded by a late
  `Delivered`. A `read` without a `delivered` does not invent a delivery time.
- **Opt-out**: an inbound `STOP` / `UNSUBSCRIBE` / `OPT OUT` / `CANCEL` from a known number
  records a withdrawn permission and cancels that number's queued messages.

## Permissions and consent

Treatment consent, the privacy notice and WhatsApp permission are separate, and each is recorded
on its own:

- **Treatment consent** is recorded at the **initial assessment**. That assessment cannot be signed
  until consent is on record. Registration no longer captures it. Consent recorded under the earlier
  registration form is kept exactly as it was.
- **Privacy notice**: a compact acknowledgement at registration, shown in the profile.
- **WhatsApp permission** is recorded per recipient and number, in Patient Profile → Contacts →
  Communication preferences, or with the small action inside the WhatsApp dialog. Each record
  stores its source, timestamp, number and the staff member who recorded it. Records are
  append-only and the latest one applies. Registration still works if the patient declines.
- The old `reminders_opt_in` flag is **not** treated as WhatsApp permission.
- The patient's own number is the default recipient. A caregiver is used only when staff
  explicitly select them in the dialog.

Who can send: reception, clinical lead and admin, or custom roles with Patient Management → Edit.
The server enforces this and the patient scope; therapists cannot send.

## Reliability rules

- **Idempotent**: one notification per patient + template version + recipient + appointment
  snapshot. A double-click or a repeated request returns the existing record.
- **Stale previews are rejected**: if the data changes after the preview, staff must review again.
- **Bounded retries**: connection failures, HTTP 429 and 5xx are retried after 30 s, 2 min, 10 min
  and 30 min (5 attempts), then marked `Failed`. Other 4xx responses fail immediately.
- **Ambiguous timeout** (the request may have reached Meta): marked `Delivery status unknown`. It
  is never resent automatically.
- **Re-checked just before dispatch**:
  - the patient still exists
  - permission is still granted for the same number
  - the linked appointment is unchanged and still scheduled
  - a registration-only message has not been superseded by an assessment booking
- A dispatcher restart moves rows stuck in `Sending` to `Delivery status unknown`.

## Database migration

Migration `e3b5c7d9f201_whatsapp_notifications` is additive only. It adds:

- `appointments.purpose`
- `messaging_permissions`
- `notifications`
- `whatsapp_webhook_events`

**Back up PostgreSQL first**, then run:
```
pg_dump -Fc -f restore_before_whatsapp.dump <database>
cd backend && alembic upgrade head
```

## Testing

Use mocks or authorised test recipients only. Never use real patient numbers.
`backend/tests/test_whatsapp.py` exercises the full flow against a mock provider and signed mock
webhooks:

```
cd backend && python -m pytest tests/test_whatsapp.py -q
```

For a manual end-to-end check, point `WHATSAPP_GRAPH_BASE_URL` at a local mock server, use a
Meta test number with an allow-listed test recipient, and post signed sample webhooks.

## Remaining setup dependencies

- A Meta Business account, a WhatsApp Business Account and a registered phone number. These
  provide the phone-number ID and a system-user token.
- Approval of the five utility templates listed above, in the configured language.
- A public HTTPS URL for the webhook, the app secret, and the verify token.
- The clinic name and contact number set in Centre Settings.
- The migration applied to the production database, after a backup.

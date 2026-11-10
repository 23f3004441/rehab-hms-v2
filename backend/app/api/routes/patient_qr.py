"""
Patient QR Code Generation & Clinical Verification Service
Provides standards-compliant ISO QR codes and emergency verification cards for patients.
"""
import io
import html
import socket
from datetime import datetime
from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.responses import HTMLResponse, Response
from sqlalchemy.orm import Session

import qrcode
import qrcode.image.svg

from ...models import Admission, Assessment, Patient, Plan
from ..deps import get_db

router = APIRouter(tags=["Patient QR & Verification"])


def get_lan_ip():
    try:
        s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        s.connect(('8.8.8.8', 80))
        ip = s.getsockname()[0]
        s.close()
        return ip
    except Exception:
        return '127.0.0.1'


def get_patient_verification_summary(p: Patient, db: Session):
    data = p.data or {}
    patient_code = p.patient_code or data.get('patient_id') or ('PT-' + p.id[:4].upper())

    # Active admission / bed
    adm = db.query(Admission).filter(Admission.patient == p.id, Admission.status == 'Active').first()
    bed_name = adm.bed if adm else None

    # Care setting
    raw_setting = data.get('care_setting') or p.care_setting or 'Outpatient'
    care_setting = f"Inpatient (Bed: {bed_name})" if bed_name else raw_setting

    # Latest diagnosis from signed assessments
    ast = db.query(Assessment).filter(Assessment.patient == p.id).order_by(Assessment.created_at.desc()).first()
    diagnosis = None
    if ast and ast.data:
        diagnosis = ast.data.get('diagnosis') or ast.data.get('chief_complaint')
    if not diagnosis:
        diagnosis = data.get('concern') or 'Physiotherapy & Rehabilitation Evaluation'

    # Active Plan
    plan = db.query(Plan).filter(Plan.patient == p.id).order_by(Plan.created_at.desc()).first()
    plan_info = None
    if plan and plan.data:
        plan_info = plan.data.get('goals') or plan.data.get('target') or plan.data.get('frequency')

    # Allergies and precautions
    allergies = data.get('allergies', '').strip()
    precautions = []
    if data.get('safety_recent_fall'):
        precautions.append('Recent Fall Reported / Fall Risk Precaution')
    if data.get('safety_numbness_weakness'):
        precautions.append('Neurological Weakness / Sensory Deficit')
    if data.get('safety_pregnant'):
        precautions.append('Pregnancy Precautions')
    if data.get('mobility_aid') and data.get('mobility_aid') != 'None':
        precautions.append(f"Mobility Aid Required: {data.get('mobility_aid')}")
    if data.get('past_surgeries'):
        precautions.append(f"Surgical History: {data.get('past_surgeries')}")

    # Emergency contact
    emg_name = data.get('emergency_contact') or data.get('guardian') or 'Designated Emergency Contact'
    emg_phone = data.get('emergency_phone') or data.get('caregiver_phone') or p.phone

    reg_date = data.get('created') or ''
    if not reg_date and hasattr(p, 'created_at') and p.created_at:
        reg_date = p.created_at.strftime('%d %b %Y')

    return {
        "id": p.id,
        "patient_code": patient_code,
        "name": p.name,
        "phone": p.phone,
        "age": data.get('age', ''),
        "sex": data.get('sex') or p.gender or 'Not Specified',
        "blood_group": data.get('blood_group') or p.blood_group or 'Unknown',
        "address": data.get('address') or '',
        "city": data.get('city') or '',
        "pincode": data.get('pincode') or '',
        "emergency_contact": emg_name,
        "emergency_phone": emg_phone,
        "caregiver_relation": data.get('relationship') or 'Primary Caregiver',
        "care_setting": care_setting,
        "bed": bed_name,
        "diagnosis": diagnosis,
        "concern": data.get('concern', ''),
        "allergies": allergies,
        "precautions": precautions,
        "payer_type": data.get('payer_type') or 'Self-pay',
        "insurance_provider": data.get('insurance_provider') or '',
        "registered_on": reg_date or datetime.now().strftime('%d %b %Y'),
        "plan_info": plan_info
    }


@router.get("/patients/{patient_id}/qr")
def generate_patient_qr(patient_id: str, request: Request, db: Session = Depends(get_db)):
    """
    Generates a genuine, ISO standards-compliant SVG QR Code unique to each patient.
    Scanning the QR code immediately loads the patient verification details card.
    """
    p = db.get(Patient, patient_id)
    if not p:
        raise HTTPException(status_code=404, detail="Patient not found.")

    host = request.headers.get("host", "")
    port = request.url.port or 8000
    scheme = request.url.scheme or "http"
    if any(h in host for h in ["127.0.0.1", "localhost"]):
        base_url = f"{scheme}://{get_lan_ip()}:{port}"
    else:
        base_url = str(request.base_url).rstrip('/')

    verify_url = f"{base_url}/verify/{patient_id}"

    qr = qrcode.QRCode(
        version=None,
        error_correction=qrcode.constants.ERROR_CORRECT_M,
        box_size=10,
        border=2,
        image_factory=qrcode.image.svg.SvgPathImage
    )
    qr.add_data(verify_url)
    qr.make(fit=True)

    img = qr.make_image(attrib={'class': 'patient-qr-svg'})
    buf = io.BytesIO()
    img.save(buf)

    return Response(
        content=buf.getvalue(),
        media_type="image/svg+xml",
        headers={"Cache-Control": "public, max-age=3600"}
    )


@router.get("/patients/{patient_id}/verify-data")
def get_patient_verification_json(patient_id: str, db: Session = Depends(get_db)):
    """API endpoint to get patient verification data as JSON."""
    p = db.get(Patient, patient_id)
    if not p:
        raise HTTPException(status_code=404, detail="Patient not found.")
    return get_patient_verification_summary(p, db)


def render_verification_html(info: dict, request: Request) -> str:
    """Renders a beautiful, mobile-friendly clinical verification document."""
    esc = html.escape
    name = esc(info["name"])
    code = esc(info["patient_code"])
    phone = esc(info["phone"])
    emg_phone = esc(info["emergency_phone"])
    emg_name = esc(info["emergency_contact"])
    relation = esc(info["caregiver_relation"])
    age = esc(str(info["age"]))
    sex = esc(info["sex"])
    blood = esc(info["blood_group"])
    setting = esc(info["care_setting"])
    diagnosis = esc(info["diagnosis"])
    allergies = esc(info["allergies"])
    address = esc(f"{info['address']}, {info['city']} {info['pincode']}".strip(', '))
    reg_date = esc(info["registered_on"])
    base_url = str(request.base_url).rstrip('/')

    initials = "".join([part[0] for part in info["name"].split()[:2]]).upper()

    precautions_html = ""
    if info["precautions"]:
        items = "".join([f"<li style='margin-bottom:4px;'>{esc(p)}</li>" for p in info["precautions"]])
        precautions_html = f"""
        <div class="alert-box alert-warning">
          <div class="alert-title">⚠️ Clinical Precautions & Fall Alerts</div>
          <ul style="margin:4px 0 0 18px;padding:0;">{items}</ul>
        </div>
        """

    allergies_html = ""
    if allergies:
        allergies_html = f"""
        <div class="alert-box alert-danger">
          <div class="alert-title">🚨 KNOWN DRUG & SUBSTANCE ALLERGIES</div>
          <div style="font-weight:700;font-size:15px;margin-top:2px;">{allergies}</div>
        </div>
        """

    return f"""<!DOCTYPE html>
<html lang="en">
<head>
  <meta charset="UTF-8">
  <meta name="viewport" content="width=device-width, initial-scale=1.0">
  <title>{name} ({code}) - Patient Verification | Restore Physiotherapy & Rehab</title>
  <link rel="icon" type="image/png" href="/assets/favicon.png">
  <style>
    :root {{
      --primary: #0f766e;
      --primary-dark: #115e59;
      --navy: #0f172a;
      --bg: #f8fafc;
      --card: #ffffff;
      --border: #e2e8f0;
      --text: #0f172a;
      --muted: #64748b;
    }}
    * {{ box-sizing: border-box; margin: 0; padding: 0; font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, "Helvetica Neue", Arial, sans-serif; }}
    body {{ background: var(--bg); color: var(--text); padding: 16px; line-height: 1.5; }}
    .container {{ max-width: 680px; margin: 0 auto; }}
    
    .header {{
      background: linear-gradient(135deg, #0f172a 0%, #1e293b 100%);
      color: #fff;
      padding: 20px 24px;
      border-radius: 12px 12px 0 0;
      display: flex;
      justify-content: space-between;
      align-items: center;
      box-shadow: 0 4px 12px rgba(15,23,42,0.15);
    }}
    .brand {{ display: flex; align-items: center; gap: 12px; }}
    .brand img {{ width: 36px; height: 36px; object-fit: contain; }}
    .brand-title {{ font-size: 16px; font-weight: 700; letter-spacing: -0.2px; }}
    .brand-sub {{ font-size: 11.5px; color: #94a3b8; }}
    
    .badge-verified {{
      background: #0d9488;
      color: #fff;
      font-size: 11.5px;
      font-weight: 700;
      padding: 5px 12px;
      border-radius: 20px;
      display: inline-flex;
      align-items: center;
      gap: 6px;
      box-shadow: 0 2px 6px rgba(13,148,136,0.3);
    }}
    
    .content {{
      background: #fff;
      border: 1px solid var(--border);
      border-top: none;
      border-radius: 0 0 12px 12px;
      padding: 24px;
      box-shadow: 0 4px 16px rgba(0,0,0,0.05);
    }}
    
    .patient-hero {{
      display: flex;
      gap: 16px;
      align-items: center;
      padding-bottom: 20px;
      border-bottom: 1px solid var(--border);
      margin-bottom: 20px;
    }}
    .avatar {{
      width: 72px;
      height: 72px;
      border-radius: 50%;
      background: linear-gradient(135deg, #0f766e, #0d9488);
      color: #fff;
      display: flex;
      align-items: center;
      justify-content: center;
      font-size: 26px;
      font-weight: 800;
      flex-shrink: 0;
      box-shadow: 0 4px 10px rgba(15,118,110,0.25);
    }}
    .patient-meta h1 {{ font-size: 22px; color: #0f172a; margin-bottom: 4px; }}
    .patient-tags {{ display: flex; flex-wrap: wrap; gap: 8px; align-items: center; }}
    .tag {{
      display: inline-block;
      padding: 3px 8px;
      border-radius: 5px;
      font-size: 12px;
      font-weight: 600;
    }}
    .tag-id {{ background: #eff6ff; color: #1d4ed8; font-family: monospace; font-size: 13px; }}
    .tag-blood {{ background: #fef2f2; color: #b91c1c; border: 1px solid #fecaca; }}
    .tag-active {{ background: #ecfdf5; color: #047857; }}
    
    .section-title {{
      font-size: 13px;
      font-weight: 700;
      text-transform: uppercase;
      letter-spacing: 0.5px;
      color: var(--muted);
      margin-bottom: 12px;
      display: flex;
      align-items: center;
      gap: 6px;
    }}
    
    .grid-2 {{
      display: grid;
      grid-template-columns: repeat(2, 1fr);
      gap: 14px;
      margin-bottom: 20px;
    }}
    @media (max-width: 520px) {{
      .grid-2 {{ grid-template-columns: 1fr; }}
      .patient-hero {{ flex-direction: column; text-align: center; }}
      .patient-tags {{ justify-content: center; }}
    }}
    
    .info-card {{
      background: #f8fafc;
      padding: 12px 14px;
      border-radius: 8px;
      border: 1px solid #e2e8f0;
    }}
    .info-label {{ font-size: 11.5px; color: var(--muted); margin-bottom: 2px; }}
    .info-val {{ font-size: 14px; font-weight: 600; color: #0f172a; }}
    
    .emergency-card {{
      background: #fff1f2;
      border: 1px solid #fecdd3;
      border-radius: 10px;
      padding: 16px;
      margin-bottom: 20px;
    }}
    .btn-call {{
      display: inline-flex;
      align-items: center;
      justify-content: center;
      gap: 8px;
      width: 100%;
      background: #e11d48;
      color: #fff;
      text-decoration: none;
      padding: 12px;
      border-radius: 8px;
      font-size: 14px;
      font-weight: 700;
      margin-top: 10px;
      box-shadow: 0 4px 10px rgba(225,29,72,0.25);
    }}
    
    .alert-box {{
      padding: 14px 16px;
      border-radius: 8px;
      margin-bottom: 20px;
      font-size: 13px;
      line-height: 1.5;
    }}
    .alert-danger {{ background: #fef2f2; border: 1px solid #f87171; color: #991b1b; }}
    .alert-warning {{ background: #fffbeb; border: 1px solid #fcd34d; color: #92400e; }}
    .alert-title {{ font-weight: 700; font-size: 13.5px; margin-bottom: 4px; }}
    
    .actions-bar {{
      display: flex;
      gap: 10px;
      margin-top: 24px;
      padding-top: 18px;
      border-top: 1px solid var(--border);
    }}
    .btn {{
      flex: 1;
      padding: 11px 16px;
      border-radius: 8px;
      font-size: 13.5px;
      font-weight: 600;
      text-decoration: none;
      display: inline-flex;
      align-items: center;
      justify-content: center;
      gap: 8px;
      border: 1px solid #cbd5e1;
      background: #fff;
      color: #0f172a;
      cursor: pointer;
    }}
    .btn-primary {{ background: var(--primary); color: #fff; border-color: var(--primary); }}
    
    .footer-note {{
      text-align: center;
      font-size: 11.5px;
      color: var(--muted);
      margin-top: 16px;
    }}
    
    @media print {{
      body {{ background: #fff; padding: 0; }}
      .actions-bar, .footer-note {{ display: none; }}
      .container {{ max-width: 100%; box-shadow: none; }}
    }}
  </style>
</head>
<body>
  <div class="container">
    <div class="header">
      <div class="brand">
        <img src="/assets/hospai-cross.svg" alt="Restore HMS Logo">
        <div>
          <div class="brand-title">Restore Physiotherapy & Rehab</div>
          <div class="brand-sub">Hospital Management System · Patient Verification</div>
        </div>
      </div>
      <div class="badge-verified">
        ✓ VERIFIED PATIENT
      </div>
    </div>
    
    <div class="content">
      <div class="patient-hero">
        <div class="avatar">{initials}</div>
        <div class="patient-meta">
          <h1>{name}</h1>
          <div class="patient-tags">
            <span class="tag tag-id">{code}</span>
            <span class="tag tag-blood">🩸 Blood: {blood}</span>
            <span class="tag tag-active">● Active Record</span>
          </div>
        </div>
      </div>
      
      {allergies_html}
      {precautions_html}

      <div class="section-title">👤 Patient Information</div>
      <div class="grid-2">
        <div class="info-card">
          <div class="info-label">Age & Gender</div>
          <div class="info-val">{age} Years • {sex}</div>
        </div>
        <div class="info-card">
          <div class="info-label">Care Setting</div>
          <div class="info-val" style="color:var(--primary);">{setting}</div>
        </div>
        <div class="info-card">
          <div class="info-label">Primary Mobile</div>
          <div class="info-val">
            <a href="tel:{phone}" style="color:inherit;text-decoration:none;">+91 {phone}</a>
          </div>
        </div>
        <div class="info-card">
          <div class="info-label">Registration Date</div>
          <div class="info-val">{reg_date}</div>
        </div>
      </div>

      <div class="emergency-card">
        <div class="section-title" style="color:#9f1239;margin-bottom:8px;">🚨 Emergency & Caregiver Contact</div>
        <div style="font-size:14px;color:#881337;">
          <strong>{emg_name}</strong> ({relation})
        </div>
        <a href="tel:{emg_phone}" class="btn-call">
          📞 Call Emergency Contact (+91 {emg_phone})
        </a>
      </div>

      <div class="section-title">📋 Clinical Diagnosis & Care Details</div>
      <div class="info-card" style="margin-bottom:14px;background:#f0fdfa;border-color:#ccfbf1;">
        <div class="info-label" style="color:#0f766e;">Chief Concern & Diagnosis</div>
        <div class="info-val" style="color:#065f46;font-size:14.5px;">{diagnosis}</div>
      </div>

      {f'<div class="info-card" style="margin-bottom:14px;"><div class="info-label">Residential Address</div><div class="info-val">{address}</div></div>' if address else ''}

      <div class="actions-bar">
        <a href="{base_url}/" class="btn btn-primary">
          🔐 Staff Portal Login
        </a>
        <button type="button" class="btn" onclick="window.print()">
          🖨️ Print Verification Card
        </button>
      </div>

      <div class="footer-note">
        This is an official verification record generated by Restore Physiotherapy & Rehab HMS.<br>
        Verified timestamp: {datetime.now().strftime('%d %b %Y, %I:%M %p')}
      </div>
    </div>
  </div>
</body>
</html>"""


@router.get("/verify/{patient_id}", response_class=HTMLResponse)
def verify_patient_view(patient_id: str, request: Request, db: Session = Depends(get_db)):
    """
    Publicly accessible patient verification endpoint reached by scanning the patient's QR code.
    Displays complete patient demographics, emergency contact, allergies, and clinical setting.
    """
    p = db.get(Patient, patient_id)
    if not p:
        # Try finding by patient_code
        p = db.query(Patient).filter(Patient.patient_code == patient_id).first()

    if not p:
        return HTMLResponse(
            content="""<!DOCTYPE html>
<html>
<head>
  <meta name="viewport" content="width=device-width, initial-scale=1.0">
  <title>Patient Not Found</title>
  <style>
    body { font-family: -apple-system, sans-serif; background: #f8fafc; padding: 24px; text-align: center; }
    .card { max-width: 450px; margin: 40px auto; background: #fff; padding: 32px; border-radius: 12px; box-shadow: 0 4px 12px rgba(0,0,0,0.06); }
    h1 { color: #e11d48; font-size: 20px; margin-bottom: 8px; }
    p { color: #64748b; font-size: 14px; margin-bottom: 20px; }
    a { display: inline-block; background: #0f766e; color: #fff; padding: 10px 20px; text-decoration: none; border-radius: 6px; font-weight: 600; }
  </style>
</head>
<body>
  <div class="card">
    <h1>Patient Record Not Found</h1>
    <p>The scanned QR code does not match an active patient in the Restore HMS system. Please check with hospital reception.</p>
    <a href="/">Go to Hospital Portal</a>
  </div>
</body>
</html>""",
            status_code=404
        )

    info = get_patient_verification_summary(p, db)
    return HTMLResponse(content=render_verification_html(info, request))

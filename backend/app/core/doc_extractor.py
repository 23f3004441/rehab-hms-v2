"""
Smart Medical Document Extraction Engine for Rehab-HMS
Extracts structured patient demographic, clinical, and referral data from
Hospital Discharge Summaries, Doctor Prescriptions, Referral Letters, and Scans.
Supports digital PDFs via PyMuPDF and Scanned Images via Windows Media OCR.
Implements Assisted Data Entry: Upload -> Extract -> Validate -> Preview -> User Confirmation -> Save.
Strictly separates entity roles (Patient, Emergency Contact, Referring Doctor, Referring Institution, Referral).
"""
import re
import os
import json
import logging
import tempfile
import subprocess
from datetime import date, datetime
from typing import Dict, Any, Optional, List, Tuple

logger = logging.getLogger("rehab_hms.doc_extractor")

MONTH_MAP = {
    'january': 1, 'february': 2, 'march': 3, 'april': 4, 'may': 5, 'june': 6,
    'july': 7, 'august': 8, 'september': 9, 'october': 10, 'november': 11, 'december': 12,
    'jan': 1, 'feb': 2, 'mar': 3, 'apr': 4, 'jun': 6, 'jul': 7, 'aug': 8, 'sep': 9, 'oct': 10, 'nov': 11, 'dec': 12
}

DISALLOWED_PATIENT_NAMES = {
    'doctor referral', 'referral', 'doctor', 'patient', 'discharge summary',
    'medical record', 'clinical record', 'rehabilitation referral', 'prescription',
    'outpatient', 'inpatient', 'emergency', 'consultant', 'hospital', 'clinic',
    'rehabilitation', 'chief complaint', 'primary diagnosis', 'provisional diagnosis',
    'medical officer', 'registered medical practitioner', 'guardian', 'caregiver',
    'attendant', 'clinician', 'physiotherapist', 'intake notes', 'clinical notes',
    'patient/guardian', 'patient details', 'caregiver & referral', 'chief complaints',
    'consent', 'authorized signature', 'intake officer', 'hospai rehabilitation'
}


def extract_text_from_pdf(file_bytes: bytes) -> str:
    """Extract full text from a PDF file using PyMuPDF (fitz) or pypdf."""
    text = ""
    try:
        try:
            import fitz  # PyMuPDF
        except ImportError:
            import pymupdf as fitz
        with fitz.open(stream=file_bytes, filetype="pdf") as doc:
            for page in doc:
                text += page.get_text() + "\n"
        if text.strip():
            return text
    except Exception as e:
        logger.warning(f"PyMuPDF extraction failed or empty: {e}")

    try:
        import pypdf
        import io
        reader = pypdf.PdfReader(io.BytesIO(file_bytes))
        for page in reader.pages:
            t = page.extract_text()
            if t:
                text += t + "\n"
    except Exception as e:
        logger.warning(f"pypdf extraction failed: {e}")

    return text


def extract_text_from_image_ocr(file_bytes: bytes, ext: str = ".jpg") -> str:
    """Extract text from an image using Windows native Media.Ocr engine with layout line-clustering."""
    tmp_path = None
    try:
        with tempfile.NamedTemporaryFile(suffix=ext, delete=False) as tmp:
            tmp.write(file_bytes)
            tmp_path = tmp.name

        worker_script = os.path.join(os.path.dirname(__file__), "ocr_worker.ps1")
        if not os.path.exists(worker_script):
            logger.warning(f"OCR worker script not found at {worker_script}")
            return ""

        powershell_exe = "powershell.exe"
        proc = subprocess.run(
            [
                powershell_exe,
                "-NoProfile",
                "-NonInteractive",
                "-ExecutionPolicy",
                "Bypass",
                "-File",
                worker_script,
                "-ImagePath",
                tmp_path,
            ],
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=30,
        )
        if proc.returncode == 0 and proc.stdout.strip():
            return proc.stdout.strip()
        else:
            logger.warning(f"OCR worker returned code {proc.returncode}: {proc.stderr}")
    except Exception as err:
        logger.warning(f"Windows OCR failed: {err}")
    finally:
        if tmp_path and os.path.exists(tmp_path):
            try:
                os.remove(tmp_path)
            except Exception:
                pass
    return ""


def clean_name(raw: str) -> str:
    """Clean extracted person name from titles, parenthetical notes, numbers and casing."""
    if not raw:
        return ""
    # Strip parenthetical annotations like "(fictional)" or "(fictional test diagnosis)"
    s = re.sub(r'\(.*?\)', '', raw).strip()
    s = re.sub(r'^(?:Mr\.|Mrs\.|Ms\.|Miss|Master|Shri|Smt\.|Patient|Pt\.?)\s+', '', s, flags=re.I)
    s = re.sub(r'[\d_#\*\:]', '', s)
    tokens = [t.strip() for t in s.split() if t.strip()]
    cleaned = []
    for t in tokens:
        if len(t) <= 2 and t.endswith('.'):
            cleaned.append(t.upper())
        elif len(t) == 1:
            cleaned.append(t.upper() + '.')
        else:
            cleaned.append(t.capitalize())
    return " ".join(cleaned)


def parse_iso_date(date_str: str) -> Optional[str]:
    """Parse natural-language dates ('18 April 1984', '18-Apr-1984') or standard ISO/numeric dates."""
    if not date_str:
        return None
    s = re.sub(r'\(.*?\)', '', date_str).strip()
    s = s.replace('/', '-').replace('.', '-')
    
    # 18 April 1984 or 18-Apr-1984
    m = re.search(r'(\d{1,2})(?:st|nd|rd|th)?[\s\-]+([A-Za-z]+)[\s\-]+(\d{4})', s)
    if m:
        day = int(m.group(1))
        mon_str = m.group(2).lower()
        year = int(m.group(3))
        if mon_str in MONTH_MAP:
            return f"{year:04d}-{MONTH_MAP[mon_str]:02d}-{day:02d}"

    # April 18, 1984
    m = re.search(r'([A-Za-z]+)[\s\-]+(\d{1,2})(?:st|nd|rd|th)?(?:,)?[\s\-]+(\d{4})', s)
    if m:
        mon_str = m.group(1).lower()
        day = int(m.group(2))
        year = int(m.group(3))
        if mon_str in MONTH_MAP:
            return f"{year:04d}-{MONTH_MAP[mon_str]:02d}-{day:02d}"

    for fmt in ('%d-%m-%Y', '%Y-%m-%d', '%m-%d-%Y', '%d-%m-%y'):
        try:
            d = datetime.strptime(s, fmt).date()
            if d <= date.today():
                return d.isoformat()
        except ValueError:
            pass
    return None


def calc_age(dob_iso: str, ref_date: Optional[date] = None) -> Optional[int]:
    """Calculate age in complete years from an ISO DOB string."""
    if not dob_iso:
        return None
    try:
        d = datetime.strptime(dob_iso, '%Y-%m-%d').date()
        target = ref_date or date.today()
        return target.year - d.year - ((target.month, target.day) < (d.month, d.day))
    except Exception:
        return None


def normalize_blood_group(raw: str) -> Optional[str]:
    """Normalize blood group strings to standard options ('A+', 'O-', etc.)."""
    if not raw:
        return None
    s = raw.strip().upper()
    s = s.replace('POSITIVE', '+').replace('NEGATIVE', '-').replace('VE', '').replace(' ', '')
    if s in ('A+', 'A-', 'B+', 'B-', 'O+', 'O-', 'AB+', 'AB-'):
        return s
    return None


def normalize_gender(raw: str) -> Optional[str]:
    """Normalize gender strings to destination select options ('Male', 'Female', 'Other', 'Prefer not to say')."""
    if not raw:
        return None
    s = raw.strip().lower()
    if s.startswith('m'):
        return 'Male'
    elif s.startswith('f'):
        return 'Female'
    elif 'other' in s:
        return 'Other'
    elif 'prefer not' in s:
        return 'Prefer not to say'
    return None


def normalize_relationship(raw: str) -> str:
    """Normalize relationship strings to destination select options ('Parent', 'Spouse', 'Child', 'Sibling', 'Guardian', 'Other')."""
    if not raw:
        return ""
    s = raw.strip().lower()
    if any(k in s for k in ('parent', 'father', 'mother', 'dad', 'mom', 's/o', 'd/o')):
        return 'Parent'
    elif any(k in s for k in ('spouse', 'husband', 'wife', 'partner', 'w/o')):
        return 'Spouse'
    elif any(k in s for k in ('child', 'son', 'daughter', 'kid', 'offspring')):
        return 'Child'
    elif any(k in s for k in ('sibling', 'brother', 'sister')):
        return 'Sibling'
    elif any(k in s for k in ('guardian', 'legal guardian', 'custodian')):
        return 'Guardian'
    return 'Other'


def normalize_referral_source(raw: str) -> str:
    """Normalize referral source to destination select options ('Doctor referral', 'Self / Walk-in', 'Online', 'Hospital Discharge', 'Other')."""
    if not raw:
        return 'Doctor referral'
    s = raw.strip().lower()
    if any(k in s for k in ('doctor', 'physician', 'dr', 'clinician', 'consultant', 'referral letter')):
        return 'Doctor referral'
    elif any(k in s for k in ('discharge', 'hospital discharge', 'inpatient', 'ipd', 'ward')):
        return 'Hospital Discharge'
    elif any(k in s for k in ('self', 'walk-in', 'walkin', 'direct', 'own')):
        return 'Self / Walk-in'
    elif any(k in s for k in ('online', 'web', 'internet', 'google', 'app', 'website')):
        return 'Online'
    elif 'other' in s or 'friend' in s:
        return 'Other'
    return 'Doctor referral'


def normalize_preferred_time(raw: str) -> Optional[str]:
    """Normalize time slot preference to destination select options ('Morning', 'Afternoon', 'Evening')."""
    if not raw:
        return None
    s = raw.strip().lower()
    if 'morning' in s:
        return 'Morning'
    elif 'afternoon' in s:
        return 'Afternoon'
    elif 'evening' in s:
        return 'Evening'
    tm = re.search(r'(\d{1,2})(?::(\d{2}))?\s*(am|pm)?', s)
    if tm:
        hr = int(tm.group(1))
        merid = tm.group(3)
        if merid == 'pm' and hr < 12:
            hr += 12
        elif merid == 'am' and hr == 12:
            hr = 0
        if 8 <= hr < 13:
            return 'Morning'
        elif 13 <= hr < 17:
            return 'Afternoon'
        elif 17 <= hr <= 21:
            return 'Evening'
    return None


def validate_phone(raw_phone: str) -> Tuple[str, str, Optional[str]]:
    """
    Validates phone number and flags invalid or dummy test numbers.
    Returns (cleaned_number, status, review_reason)
    Status: 'supported' | 'invalid' | 'not_found'
    """
    if not raw_phone:
        return ("", "not_found", "No phone number found in document")
    
    lower_raw = raw_phone.lower()
    is_dummy_hint = any(w in lower_raw for w in ['dummy', 'test number', 'not dialable', 'fake', 'sample'])
    
    digits = re.sub(r'\D', '', raw_phone)
    if digits.startswith('91') and len(digits) == 12:
        digits = digits[2:]
    elif digits.startswith('0') and len(digits) == 11:
        digits = digits[1:]
        
    # Check if number is dummy or fails Indian mobile rules
    if (
        is_dummy_hint
        or len(digits) != 10
        or digits[0] not in '6789'
        or len(set(digits)) <= 2
        or digits in ('0000000000', '0000000001', '1234567890', '9876543210')
    ):
        reason = (
            "Invalid / dummy test number (non-dialable). A valid 10-digit mobile starting with 6-9 must be entered manually."
            if (is_dummy_hint or digits.startswith('0'))
            else "Phone must be a valid 10-digit Indian mobile starting with 6-9."
        )
        return (digits, "invalid", reason)
        
    return (digits, "supported", None)


def classify_document_type(text: str) -> str:
    """Classify clinical document into standard healthcare record categories."""
    if not text:
        return "Clinical Record"
    t = text.lower()
    if any(k in t for k in ["rehabilitation referral", "physiotherapy referral", "referral letter", "reason for referral", "referred to"]):
        return "Rehabilitation Referral"
    if any(k in t for k in ["discharge summary", "discharge ticket", "discharge card", "date of discharge", "condition at discharge", "hospital course"]):
        return "Discharge Summary"
    if any(k in t for k in ["prescription", "rx:", "medications prescribed", "tab.", "cap.", "syp.", "dosage", "sig:"]) or re.search(r'\brx\b', t):
        return "Doctor Prescription"
    if any(k in t for k in ["mri", "ct scan", "x-ray", "radiology", "ultrasound", "imaging report", "sonography"]):
        return "Diagnostic / Imaging Report"
    if any(k in t for k in ["laboratory report", "biochemistry", "hematology", "pathology report"]):
        return "Laboratory Report"
    return "Clinical Record"


def extract_structured_document(text: str) -> Dict[str, Any]:
    """
    Parses clinical document text with verified assisted data extraction.
    Strictly separates entity roles (Patient, Emergency Contact, Doctor, Referral).
    Reconciles DOB and stated age. Detects dummy numbers and synthetic test records.
    Returns:
      - document_type: str
      - is_synthetic_test_data: bool
      - roles: Dict of entity-separated field objects
      - fields: Dict of form-mapped field objects with provenance, status, and confidence
      - flat_extracted: Flat dict of valid key-values for backwards compatibility
      - warnings: List of clinical alerts and data validation reasons
      - summary: Concise human-readable extraction summary
    """
    fields: Dict[str, Dict[str, Any]] = {}
    warnings: List[str] = []
    
    if not text or not text.strip():
        return {
            "document_type": "Unknown Document",
            "is_synthetic_test_data": False,
            "roles": {},
            "fields": {},
            "flat_extracted": {},
            "warnings": ["No readable text content found in document."],
            "summary": "Document contained no readable text."
        }
        
    clean_text = text.replace('\r', '')
    doc_type = classify_document_type(clean_text)
    
    # Check synthetic / test disclaimer
    is_synthetic = bool(re.search(
        r'\b(?:FICTIONAL\s*SAMPLE|FOR\s*SOFTWARE\s*TESTING\s*ONLY|TEST-REF|TEST-DOCTOR|dummy\s*test\s*number|identities[,\s]+clinical\s*details\s*and\s*identifiers\s*are\s*synthetic)\b',
        clean_text,
        re.I
    ))
    if is_synthetic:
        warnings.append("Synthetic test document detected: contains fictional test identifiers and dummy numbers.")

    # -------------------------------------------------------------------------
    # Parse Two-Line Structured Layout Blocks
    # -------------------------------------------------------------------------
    lines = [ln.strip() for ln in clean_text.split('\n') if ln.strip()]
    
    label_norm_map = {
        'rehabilitation intake': 'skip_header',
        'new patient registration': 'skip_header',
        'fictional test record for document-assisted intake': 'skip_header',
        'patient details': 'skip_header',
        'caregiver & referral': 'skip_header',
        'chief complaints & initial assessment': 'skip_header',
        'consultation fee & payment': 'skip_header',
        'consultation fee and payment': 'skip_header',
        'full name': 'full_name',
        'patient name': 'full_name',
        'name of patient': 'full_name',
        'date of birth / age': 'dob_age',
        'dob / age': 'dob_age',
        'date of birth': 'dob',
        'dob': 'dob',
        'age (years)': 'age',
        'age': 'age',
        'sex / marital status': 'sex_marital',
        'gender / marital status': 'sex_marital',
        'sex': 'sex',
        'gender': 'sex',
        'marital status': 'marital_status',
        'primary mobile': 'phone',
        'mobile number': 'phone',
        'mobile': 'phone',
        'phone': 'phone',
        'email address': 'email',
        'email': 'email',
        'residential address': 'address',
        'address': 'address',
        'city / state / pin / country': 'city_state_pin_country',
        'city / state / pin': 'city_state_pin',
        'city': 'city',
        'occupation / language': 'occupation_language',
        'blood group': 'blood_group',
        'emergency contact': 'emergency_contact',
        'caregiver / guardian name': 'caregiver_guardian',
        'caregiver/guardian name': 'caregiver_guardian',
        'caregiver / guardian': 'caregiver_guardian',
        'caregiver name': 'caregiver_guardian',
        'guardian name': 'caregiver_guardian',
        'caregiver': 'caregiver_guardian',
        'guardian': 'caregiver_guardian',
        'relationship': 'relationship',
        'relationship with patient': 'relationship',
        'caregiver contact number': 'caregiver_phone',
        'caregiver contact': 'caregiver_phone',
        'caregiver phone': 'caregiver_phone',
        'guardian contact number': 'caregiver_phone',
        'guardian contact': 'caregiver_phone',
        'guardian phone': 'caregiver_phone',
        'use caregiver as primary emergency contact': 'use_caregiver_as_emergency',
        'care setting / referral source': 'care_setting_referral_source',
        'care setting': 'care_setting',
        'referral source': 'referral_source',
        'doctor name': 'doctor_name',
        'specialty / institution': 'specialty_institution',
        'registration identifier': 'doctor_reg_id',
        'contact email': 'doctor_email',
        'reason for referral': 'reason_for_referral',
        'provisional diagnosis': 'provisional_diagnosis',
        'primary diagnosis': 'primary_diagnosis',
        'diagnosis': 'diagnosis',
        'history / symptoms': 'history_symptoms',
        'requested service': 'requested_service',
        'allergies / medications': 'allergies_medications',
        'precautions / priority': 'precautions_priority',
        'caregiver / emergency': 'emergency_contact',
        'emergency / caregiver': 'emergency_contact',
        'emergency contact / caregiver': 'emergency_contact',
        'referring doctor (if any)': 'referring_doctor',
        'referring doctor (if any):': 'referring_doctor',
        'referring doctor': 'referring_doctor',
        'referred by': 'referring_doctor',
        'hospital / clinic center': 'referral_center',
        'hospital / clinic': 'referral_center',
        'hospital': 'referral_center',
        'clinic': 'referral_center',
        'chief complaint / presenting problem': 'chief_complaint',
        'chief complaints / presenting problem': 'chief_complaint',
        'chief complaint': 'chief_complaint',
        'chief complaints': 'chief_complaint',
        'presenting problem': 'chief_complaint',
        'primary concern / diagnosis': 'primary_concern',
        'primary concern': 'primary_concern',
        'preferred initial assessment slot': 'pref_slot',
        'preferred therapist / doctor': 'preferred_therapist',
        'assigned / preferred clinician': 'preferred_therapist',
        'preferred clinician': 'preferred_therapist',
        'preferred therapist': 'preferred_therapist',
        'assigned clinician': 'preferred_therapist',
        'assigned therapist': 'preferred_therapist',
        'preferred date': 'preferred_date',
        'preferred time window': 'preferred_time',
        'preferred time': 'preferred_time',
        'treatment consent': 'treatment_consent',
        'data privacy consent': 'privacy_consent',
        'privacy consent': 'privacy_consent',
        'privacy & medical records release': 'privacy_consent',
        'informed consent': 'treatment_consent',
        'whatsapp & sms opt-in': 'reminders_opt_in',
        'whatsapp & sms opt in': 'reminders_opt_in',
        'opt-in for whatsapp & sms appointment reminders and home exercise follow-ups': 'reminders_opt_in',
        'opt-in for whatsapp & sms appointment reminders': 'reminders_opt_in',
        'consultation / registration fee (₹)': 'consultation_fee',
        'consultation / registration fee': 'consultation_fee',
        'consultation fee': 'consultation_fee',
        'fee category': 'fee_category',
        'payment mode / status': 'payment_mode',
        'payment mode': 'payment_mode'
    }
    
    parsed_pairs: Dict[str, Dict[str, Any]] = {}
    i = 0
    while i < len(lines):
        line = lines[i]
        l_clean = re.sub(r'[\s:/-]+$', '', line.lower().strip())
        matched_key = None
        for pat_str, norm_k in label_norm_map.items():
            if l_clean == pat_str or re.sub(r'[\s:/-]+$', '', pat_str) == l_clean:
                matched_key = norm_k
                break
                
        if matched_key == 'skip_header':
            i += 1
            continue

        if matched_key and i + 1 < len(lines):
            val_lines = []
            i += 1
            while i < len(lines):
                next_l = lines[i]
                next_clean = re.sub(r'[\s:/-]+$', '', next_l.lower().strip())
                if (
                    any(next_clean == k or re.sub(r'[\s:/-]+$', '', k) == next_clean for k in label_norm_map.keys())
                    or re.match(r'^\d+\.\s+[A-Za-z\s]+', next_l)
                    or next_l.startswith("Referring clinician:")
                    or next_l.startswith("All identities, clinical details")
                    or next_l.startswith("All names, contact numbers")
                ):
                    break
                val_lines.append(next_l)
                if matched_key in (
                    'full_name', 'dob_age', 'dob', 'age', 'sex_marital', 'sex', 'marital_status',
                    'phone', 'email', 'address', 'blood_group', 'emergency_contact',
                    'caregiver_guardian', 'relationship', 'caregiver_phone', 'use_caregiver_as_emergency',
                    'care_setting_referral_source', 'care_setting', 'referral_source',
                    'doctor_name', 'specialty_institution', 'doctor_reg_id', 'doctor_email',
                    'referring_doctor', 'referral_center', 'city', 'pincode',
                    'preferred_date', 'preferred_time', 'preferred_therapist',
                    'treatment_consent', 'privacy_consent', 'reminders_opt_in',
                    'consultation_fee', 'fee_category', 'payment_mode'
                ):
                    i += 1
                    break
                i += 1
            val_text = " ".join(val_lines).strip()
            parsed_pairs[matched_key] = {
                "raw_label": line,
                "raw_val": val_text,
                "line_no": i
            }
        else:
            i += 1

    # Also capture inline single-line "Key: Value" pairs if not already present
    for line in lines:
        if ':' in line:
            parts = line.split(':', 1)
            k_cand = parts[0].strip().lower()
            v_cand = parts[1].strip()
            if k_cand in label_norm_map and v_cand:
                norm_k = label_norm_map[k_cand]
                if norm_k not in parsed_pairs:
                    parsed_pairs[norm_k] = {
                        "raw_label": parts[0].strip(),
                        "raw_val": v_cand,
                        "line_no": -1
                    }

    # Extract referral date and referral ID from document header
    ref_date_m = re.search(r'Referral\s*date\s*[:/-]?\s*([0-9A-Za-z\s,\-]+?)(?=\s*Referral\s*ID|\s*$)', clean_text, re.I)
    referral_date_iso = parse_iso_date(ref_date_m.group(1).strip()) if ref_date_m else None
    
    ref_id_m = re.search(r'Referral\s*ID\s*[:/-]?\s*([A-Za-z0-9_\-]+)', clean_text, re.I)
    referral_id_val = ref_id_m.group(1).strip() if ref_id_m else None

    # -------------------------------------------------------------------------
    # 1. Patient Name Extraction & Strict Negative Rules
    # -------------------------------------------------------------------------
    pat_name_raw = None
    pat_name_src = None
    if 'full_name' in parsed_pairs:
        pat_name_raw = parsed_pairs['full_name']['raw_val']
        pat_name_src = f"{parsed_pairs['full_name']['raw_label']}\n{pat_name_raw}"
    else:
        name_patterns = [
            (r'\b(?:Full\s*Name|Patient(?:\s*Name)?|Pt\.?(?:\s*Name)?|Name\s*of\s*Patient)\s*[:]\s*([A-Za-z\t .\',\-]+?)(?=\s*(?:\n|,|Age|Sex|Gender|UHID|IP|OPD|MRN|DOB|Date|Phone|Mobile|$))', "high"),
            (r'\bName\s*[:]\s*([A-Za-z\t .\',\-]+?)(?=\s*(?:\n|,|Age|Sex|Gender|UHID|IP|DOB|Date|Phone|Mobile|$))', "medium"),
            (r'\b(?:Mr\.|Mrs\.|Ms\.|Shri|Smt\.)\s+([A-Za-z\t .\',\-]+?)(?=\s*(?:\n|,|Age|Sex|Gender|UHID|IP|Phone|$))', "medium"),
        ]
        for pat, conf in name_patterns:
            m = re.search(pat, clean_text, re.I)
            if m:
                cand = clean_name(m.group(1))
                cand_lower = cand.lower()
                if len(cand) >= 2 and cand_lower not in DISALLOWED_PATIENT_NAMES:
                    pat_name_raw = cand
                    pat_name_src = m.group(0).strip()
                    break

        if not pat_name_raw:
            for idx, line in enumerate(lines):
                l_lower = line.lower()
                if (
                    l_lower.startswith('age / gender')
                    or l_lower.startswith('age:')
                    or l_lower.startswith('age /')
                    or l_lower.startswith('dob /')
                    or l_lower.startswith('primary mobile')
                ):
                    if idx > 0:
                        cand_line = lines[idx - 1].strip()
                        cand_c = clean_name(cand_line)
                        if (
                            len(cand_c) >= 3
                            and len(cand_c.split()) in (2, 3, 4)
                            and cand_c.lower() not in DISALLOWED_PATIENT_NAMES
                            and not any(w in cand_c.lower() for w in ('rehab', 'hospital', 'clinic', 'record', 'date', 'intake', 'patient', 'pt-', 'hospai', 'official'))
                        ):
                            pat_name_raw = cand_c
                            pat_name_src = cand_line
                            break

    if pat_name_raw:
        cand_name = clean_name(pat_name_raw)
        if cand_name.lower() in DISALLOWED_PATIENT_NAMES:
            warnings.append(f"Excluded document title or role phrase '{pat_name_raw}' from patient name.")
        else:
            fields["name"] = {
                "key": "name",
                "label": "Patient Full Name",
                "raw_value": pat_name_raw,
                "value": cand_name,
                "normalized_value": cand_name,
                "entity_role": "patient",
                "source_page": 1,
                "source_text": pat_name_src or pat_name_raw,
                "source_snippet": pat_name_src or pat_name_raw,
                "extraction_method": "structured_layout" if 'full_name' in parsed_pairs else "regex_pattern",
                "confidence": "high",
                "status": "supported",
                "review_reason": None,
                "category": "Demographics"
            }

    # -------------------------------------------------------------------------
    # 2. Date of Birth & Age Reconciliation
    # -------------------------------------------------------------------------
    dob_raw = None
    dob_src = None
    age_raw = None
    age_src = None
    
    if 'dob_age' in parsed_pairs:
        raw_val = parsed_pairs['dob_age']['raw_val']
        dob_src = f"{parsed_pairs['dob_age']['raw_label']}\n{raw_val}"
        age_src = dob_src
        parts = [p.strip() for p in raw_val.split('/')]
        if len(parts) >= 1:
            dob_raw = parts[0]
        if len(parts) >= 2:
            age_raw = parts[1]
    else:
        if 'dob' in parsed_pairs:
            dob_raw = parsed_pairs['dob']['raw_val']
            dob_src = f"{parsed_pairs['dob']['raw_label']}\n{dob_raw}"
        if 'age' in parsed_pairs:
            age_raw = parsed_pairs['age']['raw_val']
            age_src = f"{parsed_pairs['age']['raw_label']}\n{age_raw}"

    # Combined Age/Sex regex pattern check (e.g. "Age/Sex: 58 Years / Male")
    sex_from_age_pat = None
    if not age_raw:
        age_sex_patterns = [
            r'\bAge\s*(?:/\s*(?:Sex|Gender))?\s*[:/]?\s*(\d{1,3})\s*(?:Y|Yrs|Years)?\s*[\u2022•/,\-|\s]+\s*(Male|Female|Other|M|F)\b',
            r'(?:,\s*|\bAge\s*[/:]?\s*(?:Sex|Gender)?\s*[:/]?\s*)(\d{1,3})\s*(?:Y|Yrs|Years)?\s*(?:[/,•|\-]\s*|\s+)(Male|Female|Other|M|F)\b',
            r'\bAge\s*[:/]?\s*(\d{1,3})\s*(?:Y|Yrs|Years)?.*?Gender\s*[:/]?\s*(Male|Female|Other|M|F)\b',
            r'(\d{1,3})\s*(?:Y|Yrs|Years)\s*[/,•|\-]\s*(Male|Female|Other|M|F)\b',
        ]
        for pat in age_sex_patterns:
            m = re.search(pat, clean_text, re.I)
            if m:
                age_raw = m.group(1).strip()
                sex_from_age_pat = m.group(2).strip()
                age_src = m.group(0).strip()
                break

    # DOB and Age fallbacks
    if not dob_raw:
        dob_m = re.search(r'\b(?:DOB|Date\s*of\s*Birth|Birth\s*Date)\s*[:/-]?\s*([0-9A-Za-z\s,\.\-]+?)(?=\s*(?:\n|,|Age|Sex|Gender|UHID|IP|Phone|$))', clean_text, re.I)
        if dob_m:
            dob_raw = dob_m.group(1).strip()
            dob_src = dob_m.group(0).strip()
            
    if not age_raw:
        age_m = re.search(r'\bAge\s*[:/-]?\s*(\d{1,3})\s*(?:Y|Yrs|Years)?\b', clean_text, re.I)
        if age_m:
            age_raw = age_m.group(1).strip()
            age_src = age_m.group(0).strip()

    parsed_dob = parse_iso_date(dob_raw) if dob_raw else None
    parsed_age = None
    if age_raw:
        am = re.search(r'\b(\d{1,3})\b', age_raw)
        if am:
            parsed_age = int(am.group(1))

    # Cross-verify Stated Age vs Calculated Age from DOB
    target_date = datetime.strptime(referral_date_iso, '%Y-%m-%d').date() if referral_date_iso else date.today()
    calc_age_val = calc_age(parsed_dob, target_date) if parsed_dob else None
    
    dob_status = "supported"
    dob_reason = None
    age_status = "supported"
    age_reason = None
    
    if parsed_age is not None and calc_age_val is not None:
        if abs(parsed_age - calc_age_val) > 1:
            age_status = "needs_review"
            dob_status = "needs_review"
            age_reason = f"Stated age ({parsed_age}) differs from calculated age ({calc_age_val}) based on DOB ({parsed_dob})."
            dob_reason = age_reason
            warnings.append(age_reason)
    elif parsed_age is None and calc_age_val is not None:
        parsed_age = calc_age_val
        age_src = f"Derived from DOB ({parsed_dob})"
        age_status = "supported"

    if parsed_dob:
        fields["dob"] = {
            "key": "dob",
            "label": "Date of Birth",
            "raw_value": dob_raw,
            "value": parsed_dob,
            "normalized_value": parsed_dob,
            "entity_role": "patient",
            "source_page": 1,
            "source_text": dob_src or dob_raw,
            "source_snippet": dob_src or dob_raw,
            "extraction_method": "structured_layout" if 'dob_age' in parsed_pairs else "regex_pattern",
            "confidence": "high",
            "status": dob_status,
            "review_reason": dob_reason,
            "category": "Demographics"
        }

    if parsed_age is not None:
        fields["age"] = {
            "key": "age",
            "label": "Age (Years)",
            "raw_value": age_raw or str(parsed_age),
            "value": parsed_age,
            "normalized_value": parsed_age,
            "entity_role": "patient",
            "source_page": 1,
            "source_text": age_src or str(parsed_age),
            "source_snippet": age_src or str(parsed_age),
            "extraction_method": "structured_layout" if 'dob_age' in parsed_pairs else "regex_pattern",
            "confidence": "high",
            "status": age_status,
            "review_reason": age_reason,
            "category": "Demographics"
        }

    # -------------------------------------------------------------------------
    # 3. Gender / Sex & Marital Status
    # -------------------------------------------------------------------------
    sex_raw = sex_from_age_pat
    marital_raw = None
    sex_src = None
    
    if 'sex_marital' in parsed_pairs:
        raw_val = parsed_pairs['sex_marital']['raw_val']
        sex_src = f"{parsed_pairs['sex_marital']['raw_label']}\n{raw_val}"
        parts = [p.strip() for p in raw_val.split('/')]
        if len(parts) >= 1:
            sex_raw = parts[0]
        if len(parts) >= 2:
            marital_raw = parts[1]
    else:
        if 'sex' in parsed_pairs:
            sex_raw = parsed_pairs['sex']['raw_val']
            sex_src = f"{parsed_pairs['sex']['raw_label']}\n{sex_raw}"
        elif not sex_raw:
            sm = re.search(r'\b(?:Sex|Gender)\s*[:/-]?\s*(Male|Female|Other|M|F)\b', clean_text, re.I)
            if sm:
                sex_raw = sm.group(1)
                sex_src = sm.group(0)

    norm_gender = normalize_gender(sex_raw)
    if norm_gender:
        fields["sex"] = {
            "key": "sex",
            "label": "Gender",
            "raw_value": sex_raw,
            "value": norm_gender,
            "normalized_value": norm_gender,
            "entity_role": "patient",
            "source_page": 1,
            "source_text": sex_src or sex_raw,
            "source_snippet": sex_src or sex_raw,
            "extraction_method": "structured_layout" if 'sex_marital' in parsed_pairs else "regex_pattern",
            "confidence": "high",
            "status": "supported",
            "review_reason": None,
            "category": "Demographics"
        }

    if marital_raw:
        fields["marital_status"] = {
            "key": "marital_status",
            "label": "Marital Status",
            "raw_value": marital_raw,
            "value": marital_raw.capitalize(),
            "normalized_value": marital_raw.capitalize(),
            "entity_role": "patient",
            "source_page": 1,
            "source_text": sex_src or marital_raw,
            "source_snippet": sex_src or marital_raw,
            "extraction_method": "structured_layout",
            "confidence": "high",
            "status": "supported",
            "review_reason": None,
            "category": "Demographics"
        }

    # -------------------------------------------------------------------------
    # 4. Mobile / Phone Number & Strict Dummy Detection
    # -------------------------------------------------------------------------
    phone_raw = None
    phone_src = None
    if 'phone' in parsed_pairs:
        phone_raw = parsed_pairs['phone']['raw_val']
        phone_src = f"{parsed_pairs['phone']['raw_label']}\n{phone_raw}"
    else:
        pm = re.search(r'\b(?:Patient\s*(?:Mobile|Phone|Contact)|Mobile(?:\s*No\.?)?|Cell)\s*[:/-]?\s*([0-9\+\-\s\(\)]+)', clean_text, re.I)
        if pm:
            phone_raw = pm.group(1).strip()
            phone_src = pm.group(0).strip()
        else:
            # Check secondary generic Phone, ensuring not hospital PBX
            sec_m = re.search(r'\b(?:Phone|Mobile|Contact)\s*[:/-]?\s*(?:\+?91[\s\-]*)?([0-9]{10})\b', clean_text, re.I)
            if sec_m:
                start_p = max(0, sec_m.start() - 60)
                ctx = clean_text[start_p:sec_m.start()].lower()
                if not any(k in ctx for k in ['hospital', 'clinic', 'reception', 'enquiry', 'desk', 'epabx']):
                    phone_raw = sec_m.group(1)
                    phone_src = sec_m.group(0)

    if phone_raw:
        num, stat, r_reason = validate_phone(phone_raw)
        fields["phone"] = {
            "key": "phone",
            "label": "Primary Mobile",
            "raw_value": phone_raw,
            "value": num,
            "normalized_value": num,
            "entity_role": "patient",
            "source_page": 1,
            "source_text": phone_src or phone_raw,
            "source_snippet": phone_src or phone_raw,
            "extraction_method": "structured_layout" if 'phone' in parsed_pairs else "regex_pattern",
            "confidence": "high" if stat == "supported" else "low",
            "status": stat,
            "review_reason": r_reason,
            "category": "Contact"
        }
        if stat == "invalid":
            warnings.append(f"Patient Phone: {r_reason}")
    else:
        warnings.append("Patient mobile number not specified in document. Please verify with patient.")

    # -------------------------------------------------------------------------
    # 5. Email Address
    # -------------------------------------------------------------------------
    email_raw = None
    email_src = None
    if 'email' in parsed_pairs:
        email_raw = parsed_pairs['email']['raw_val']
        email_src = f"{parsed_pairs['email']['raw_label']}\n{email_raw}"
    else:
        em = re.search(r'\b([A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,})\b', clean_text)
        if em and not any(k in em.group(1).lower() for k in ['referral', 'clinic', 'hospital', 'doctor']):
            email_raw = em.group(1)
            email_src = em.group(0)

    if email_raw:
        fields["email"] = {
            "key": "email",
            "label": "Email Address",
            "raw_value": email_raw,
            "value": email_raw.lower().strip(),
            "normalized_value": email_raw.lower().strip(),
            "entity_role": "patient",
            "source_page": 1,
            "source_text": email_src or email_raw,
            "source_snippet": email_src or email_raw,
            "extraction_method": "structured_layout" if 'email' in parsed_pairs else "regex_pattern",
            "confidence": "high",
            "status": "supported",
            "review_reason": None,
            "category": "Contact"
        }

    # -------------------------------------------------------------------------
    # 6. Residential Address, City, State, PIN, Country
    # -------------------------------------------------------------------------
    addr_raw = None
    addr_src = None
    if 'address' in parsed_pairs:
        addr_raw = parsed_pairs['address']['raw_val']
        addr_src = f"{parsed_pairs['address']['raw_label']}\n{addr_raw}"
    else:
        am = re.search(r'\b(?:Patient\s*Address|Res\.\s*Address|Permanent\s*Address|Address)\s*[:/-]\s*([^\n\r]+)', clean_text, re.I)
        if am:
            addr_raw = am.group(1).strip()
            addr_src = am.group(0).strip()

    if addr_raw:
        fields["address"] = {
            "key": "address",
            "label": "Residential Address",
            "raw_value": addr_raw,
            "value": addr_raw,
            "normalized_value": addr_raw,
            "entity_role": "patient",
            "source_page": 1,
            "source_text": addr_src or addr_raw,
            "source_snippet": addr_src or addr_raw,
            "extraction_method": "structured_layout" if 'address' in parsed_pairs else "regex_pattern",
            "confidence": "high",
            "status": "supported",
            "review_reason": None,
            "category": "Contact"
        }

    city_val = None
    state_val = None
    pin_val = None
    c_src = clean_text[:80]
    if 'city_state_pin_country' in parsed_pairs:
        raw_val = parsed_pairs['city_state_pin_country']['raw_val']
        parts = [p.strip() for p in raw_val.split('/')]
        if len(parts) >= 1: city_val = parts[0]
        if len(parts) >= 2: state_val = parts[1]
        if len(parts) >= 3: pin_val = parts[2]
        c_src = f"{parsed_pairs['city_state_pin_country']['raw_label']}\n{raw_val}"
    elif 'city' in parsed_pairs:
        city_val = parsed_pairs['city']['raw_val']
        c_src = f"{parsed_pairs['city']['raw_label']}\n{city_val}"
    else:
        pin_m = re.search(r'\b([1-9]\d{5})\b', addr_raw or clean_text)
        if pin_m:
            pin_val = pin_m.group(1)
        major_cities = ['Hyderabad', 'Secunderabad', 'Bangalore', 'Bengaluru', 'Chennai', 'Mumbai', 'Delhi', 'Kolkata', 'Pune', 'Vijayawada', 'Visakhapatnam', 'Kochi']
        for c in major_cities:
            if re.search(rf'\b{c}\b', addr_raw or clean_text, re.I):
                city_val = c
                break

    if city_val:
        fields["city"] = {
            "key": "city",
            "label": "City",
            "raw_value": city_val,
            "value": city_val,
            "normalized_value": city_val,
            "entity_role": "patient",
            "source_page": 1,
            "source_text": c_src,
            "source_snippet": c_src,
            "extraction_method": "structured_layout",
            "confidence": "high",
            "status": "supported",
            "review_reason": None,
            "category": "Contact"
        }

    if pin_val:
        fields["pincode"] = {
            "key": "pincode",
            "label": "Postal PIN Code",
            "raw_value": pin_val,
            "value": pin_val,
            "normalized_value": pin_val,
            "entity_role": "patient",
            "source_page": 1,
            "source_text": c_src,
            "source_snippet": c_src,
            "extraction_method": "structured_layout",
            "confidence": "high",
            "status": "supported",
            "review_reason": None,
            "category": "Contact"
        }

    # -------------------------------------------------------------------------
    # 7. Blood Group Normalization
    # -------------------------------------------------------------------------
    bg_raw = None
    bg_src = None
    if 'blood_group' in parsed_pairs:
        bg_raw = parsed_pairs['blood_group']['raw_val']
        bg_src = f"{parsed_pairs['blood_group']['raw_label']}\n{bg_raw}"
    else:
        bg_m = re.search(r'\b(?:Blood(?:\s*Group)?|BG)\s*[:/-]?\s*([ABOab0]{1,2}\s*[+-]|\b(?:AB|A|B|O)\s*[\+\-](?:ve)?\b|(?:AB|A|B|O)\s*(?:positive|negative))(?:\s|$|[,\u2022|])', clean_text, re.I)
        if bg_m:
            bg_raw = bg_m.group(1)
            bg_src = bg_m.group(0)

    if bg_raw:
        norm_bg = normalize_blood_group(bg_raw)
        if norm_bg:
            fields["blood_group"] = {
                "key": "blood_group",
                "label": "Blood Group",
                "raw_value": bg_raw,
                "value": norm_bg,
                "normalized_value": norm_bg,
                "entity_role": "patient",
                "source_page": 1,
                "source_text": bg_src or bg_raw,
                "source_snippet": bg_src or bg_raw,
                "extraction_method": "structured_layout" if 'blood_group' in parsed_pairs else "regex_pattern",
                "confidence": "high",
                "status": "supported",
                "review_reason": None,
                "category": "Demographics"
            }

    # -------------------------------------------------------------------------
    # 8. Emergency Contact / Caregiver (Separated Entity Role)
    # -------------------------------------------------------------------------
    emg_raw = None
    emg_src = None
    if 'caregiver_guardian' in parsed_pairs:
        emg_raw = parsed_pairs['caregiver_guardian']['raw_val']
        emg_src = f"{parsed_pairs['caregiver_guardian']['raw_label']}\n{emg_raw}"
    elif 'emergency_contact' in parsed_pairs:
        emg_raw = parsed_pairs['emergency_contact']['raw_val']
        emg_src = f"{parsed_pairs['emergency_contact']['raw_label']}\n{emg_raw}"
    else:
        c_pats = [
            r'\b(?:Emergency\s*/\s*Caregiver|Caregiver\s*(?:/\s*Guardian)?|Guardian|Emergency\s*Contact(?:\s*Name)?)\s*[:]\s*([^\n\r]+)',
            r'\bAuthorized\s*Signature\s*[:]\s*([^\n\r]+)',
            r'\b(?:Attendant|S/o|D/o|W/o)\s*[:/-]?\s*(?:Mr\.|Shri)?\s*([A-Za-z\t .\',\-]+?)(?=\s*(?:\n|\r|,|Age|Sex|Phone|Address|$))'
        ]
        for c_pat in c_pats:
            cm = re.search(c_pat, clean_text, re.I)
            if cm:
                emg_raw = cm.group(1).strip()
                emg_src = cm.group(0).strip()
                break

    emg_phone = ""
    emg_rel = ""
    if 'relationship' in parsed_pairs:
        emg_rel = parsed_pairs['relationship']['raw_val']
    if 'caregiver_phone' in parsed_pairs:
        emg_phone = parsed_pairs['caregiver_phone']['raw_val']

    if emg_raw:
        emg_name = emg_raw

        if not emg_phone:
            pm = re.search(r'(?:\(?\+?91[\s\-]?)?([6-9]\d{9})\b|(?:\()(\d{10})(?:\))', emg_raw)
            if not pm:
                pm = re.search(r'\b(\d{10})\b', emg_raw)
            if pm:
                emg_phone = pm.group(1) or pm.group(2)
                emg_name = re.sub(r'\(?\+?91[\s\-]?' + re.escape(emg_phone) + r'\)?|\(' + re.escape(emg_phone) + r'\)', '', emg_name).strip(' -:|')

        if not emg_rel:
            if '|' in emg_raw:
                parts = [p.strip() for p in emg_raw.split('|')]
                emg_name = parts[0]
                if len(parts) >= 2: emg_rel = parts[1]
                if len(parts) >= 3 and not emg_phone: emg_phone = parts[2]
            else:
                rel_m = re.search(r'\((Parent|Father|Mother|Spouse|Husband|Wife|Child|Son|Daughter|Sibling|Brother|Sister|Guardian|Legal Guardian)\)', emg_raw, re.I)
                if rel_m:
                    emg_rel = rel_m.group(1)
                    emg_name = re.sub(r'\(' + re.escape(emg_rel) + r'\)', '', emg_name).strip(' -:|')

        clean_g_name = clean_name(emg_name)
        if clean_g_name.lower() in DISALLOWED_PATIENT_NAMES:
            clean_g_name = ""

        if clean_g_name:
            fields["guardian"] = {
                "key": "guardian",
                "label": "Caregiver / Guardian Name",
                "raw_value": emg_name,
                "value": clean_g_name,
                "normalized_value": clean_g_name,
                "entity_role": "emergency_contact",
                "source_page": 1,
                "source_text": emg_src or emg_name,
                "source_snippet": emg_src or emg_name,
                "extraction_method": "structured_layout" if ('emergency_contact' in parsed_pairs or 'caregiver_guardian' in parsed_pairs) else "regex_pattern",
                "confidence": "high",
                "status": "supported",
                "review_reason": None,
                "category": "Contact"
            }

        norm_rel = normalize_relationship(emg_rel)
        if not norm_rel and clean_g_name:
            if fields.get("age", {}).get("value") and isinstance(fields["age"]["value"], (int, float)) and fields["age"]["value"] < 18:
                norm_rel = "Guardian"
        if norm_rel:
            fields["relationship"] = {
                "key": "relationship",
                "label": "Relationship",
                "raw_value": emg_rel or norm_rel,
                "value": norm_rel,
                "normalized_value": norm_rel,
                "entity_role": "emergency_contact",
                "source_page": 1,
                "source_text": parsed_pairs['relationship']['raw_val'] if 'relationship' in parsed_pairs else (emg_src or norm_rel),
                "source_snippet": parsed_pairs['relationship']['raw_val'] if 'relationship' in parsed_pairs else (emg_src or norm_rel),
                "extraction_method": "structured_layout" if 'relationship' in parsed_pairs else "rule_based",
                "confidence": "high",
                "status": "supported",
                "review_reason": None,
                "category": "Contact"
            }

    if 'relationship' not in fields:
        if 'relationship' in parsed_pairs:
            r_val = parsed_pairs['relationship']['raw_val']
            norm_r = normalize_relationship(r_val)
            if norm_r:
                fields["relationship"] = {
                    "key": "relationship",
                    "label": "Relationship",
                    "raw_value": r_val,
                    "value": norm_r,
                    "normalized_value": norm_r,
                    "entity_role": "emergency_contact",
                    "source_page": 1,
                    "source_text": r_val,
                    "source_snippet": r_val,
                    "extraction_method": "structured_layout",
                    "confidence": "high",
                    "status": "supported",
                    "review_reason": None,
                    "category": "Contact"
                }
        elif fields.get("guardian"):
            sig_rel = re.search(r'\bAuthorized\s*Signature\s*[:][^(]+\(([^)\n\r]+)\)', clean_text, re.I)
            if sig_rel:
                norm_r = normalize_relationship(sig_rel.group(1))
                if norm_r:
                    fields["relationship"] = {
                        "key": "relationship",
                        "label": "Relationship",
                        "raw_value": sig_rel.group(1),
                        "value": norm_r,
                        "normalized_value": norm_r,
                        "entity_role": "emergency_contact",
                        "source_page": 1,
                        "source_text": sig_rel.group(0),
                        "source_snippet": sig_rel.group(0),
                        "extraction_method": "regex_pattern",
                        "confidence": "high",
                        "status": "supported",
                        "review_reason": None,
                        "category": "Contact"
                    }

    if not emg_phone and 'caregiver_phone' in parsed_pairs:
        emg_phone = parsed_pairs['caregiver_phone']['raw_val']
    if emg_phone:
        c_num, c_stat, c_reason = validate_phone(emg_phone)
        fields["caregiver_phone"] = {
            "key": "caregiver_phone",
            "label": "Caregiver / Emergency Phone",
            "raw_value": emg_phone,
            "value": c_num,
            "normalized_value": c_num,
            "entity_role": "emergency_contact",
            "source_page": 1,
            "source_text": parsed_pairs['caregiver_phone']['raw_val'] if 'caregiver_phone' in parsed_pairs else (emg_src or emg_phone),
            "source_snippet": parsed_pairs['caregiver_phone']['raw_val'] if 'caregiver_phone' in parsed_pairs else (emg_src or emg_phone),
            "extraction_method": "structured_layout" if 'caregiver_phone' in parsed_pairs else "regex_pattern",
            "confidence": "high" if c_stat == "supported" else "low",
            "status": c_stat,
            "review_reason": c_reason,
            "category": "Contact"
        }
        if c_stat == "invalid":
            warnings.append(f"Caregiver Phone: {c_reason}")

    if 'use_caregiver_as_emergency' in parsed_pairs:
        raw_uce = parsed_pairs['use_caregiver_as_emergency']['raw_val']
        is_uce = any(w in raw_uce.lower() for w in ('yes', 'true', 'agree', 'checked', '1'))
        fields["use_caregiver_as_emergency"] = {
            "key": "use_caregiver_as_emergency",
            "label": "Use Caregiver as Emergency Contact",
            "raw_value": raw_uce,
            "value": is_uce,
            "normalized_value": is_uce,
            "entity_role": "emergency_contact",
            "source_page": 1,
            "source_text": raw_uce,
            "source_snippet": raw_uce,
            "extraction_method": "structured_layout",
            "confidence": "high",
            "status": "supported",
            "review_reason": None,
            "category": "Contact"
        }

    # -------------------------------------------------------------------------
    # 9. Referring Doctor & Institution (Separated Entity Role)
    # -------------------------------------------------------------------------
    doc_name_raw = None
    doc_name_src = None
    inst_from_doc = None

    if 'referring_doctor' in parsed_pairs:
        doc_name_raw = parsed_pairs['referring_doctor']['raw_val']
        doc_name_src = f"{parsed_pairs['referring_doctor']['raw_label']}\n{doc_name_raw}"
    elif 'doctor_name' in parsed_pairs:
        doc_name_raw = parsed_pairs['doctor_name']['raw_val']
        doc_name_src = f"{parsed_pairs['doctor_name']['raw_label']}\n{doc_name_raw}"
    else:
        dm = re.search(r'\b(?:Treating\s*(?:Doctor|Neurologist|Physician|Surgeon)|Consultant|Referred\s*By|Referring\s*Doctor)\s*[:/-]?\s*(Dr\.?\s*[A-Za-z\t .\',\-]+?)(?=\s*(?:\(|\n|\r|,|MD|DM|MS|MBBS|Reg|$))', clean_text, re.I)
        if dm:
            doc_name_raw = dm.group(1).strip()
            doc_name_src = dm.group(0).strip()
            im = re.search(r'\b(?:Referred\s*By|Referring\s*Doctor)\s*[:/-]?\s*Dr\.?[^(\n\r]+\(([^)\n\r]+)\)', clean_text, re.I)
            if im:
                inst_from_doc = im.group(1).strip()

    if doc_name_raw and not inst_from_doc:
        im = re.search(r'\(([^)\n\r]+)\)', doc_name_raw)
        if im and any(w in im.group(1).lower() for w in ('hospital', 'clinic', 'institute', 'centre', 'center', 'med', 'health')):
            inst_from_doc = im.group(1).strip()

    if doc_name_raw:
        clean_doc = clean_name(re.sub(r'\(.*?\)', '', doc_name_raw))
        if not clean_doc.startswith('Dr.'):
            clean_doc = 'Dr. ' + clean_doc
        fields["referring_doctor"] = {
            "key": "referring_doctor",
            "label": "Referring Doctor",
            "raw_value": doc_name_raw,
            "value": clean_doc,
            "normalized_value": clean_doc,
            "entity_role": "referring_doctor",
            "source_page": 1,
            "source_text": doc_name_src or doc_name_raw,
            "source_snippet": doc_name_src or doc_name_raw,
            "extraction_method": "structured_layout" if ('doctor_name' in parsed_pairs or 'referring_doctor' in parsed_pairs) else "regex_pattern",
            "confidence": "high",
            "status": "supported",
            "review_reason": None,
            "category": "Referral"
        }

    inst_raw = inst_from_doc
    if not inst_raw and 'referral_center' in parsed_pairs:
        inst_raw = parsed_pairs['referral_center']['raw_val']
    elif not inst_raw and 'specialty_institution' in parsed_pairs:
        raw_val = parsed_pairs['specialty_institution']['raw_val']
        parts = [p.strip() for p in raw_val.split('/')]
        if len(parts) >= 2:
            inst_raw = parts[1]
    elif not inst_raw:
        hm = re.search(r'\b(?:Hospital\s*(?:/\s*Clinic\s*(?:Center)?)?|Clinic(?:\s*Center)?|Medical\s*Center)\s*[:]\s*([^\n\r,]+)', clean_text, re.I)
        if hm:
            inst_raw = hm.group(1).strip()
        else:
            for line in lines[:10]:
                if any(w in line.upper() for w in ['HOSPITAL', 'CLINIC', 'INSTITUTE', 'MEDICAL CENTRE']):
                    cand_h = re.sub(r'^(?:At|From|To)\s+', '', line.strip(), flags=re.I)
                    if len(cand_h) >= 4 and not any(w in cand_h.lower() for w in ('hospai', 'patient intake')):
                        inst_raw = cand_h
                        break

    if inst_raw:
        cand_inst = ' '.join(inst_raw.split())
        if cand_inst.isupper():
            cand_inst = cand_inst.title()
        fields["referral_center"] = {
            "key": "referral_center",
            "label": "Referring Hospital / Clinic",
            "raw_value": inst_raw,
            "value": cand_inst,
            "normalized_value": cand_inst,
            "entity_role": "referring_institution",
            "source_page": 1,
            "source_text": inst_raw,
            "source_snippet": inst_raw,
            "extraction_method": "structured_layout" if 'referral_center' in parsed_pairs else "regex_pattern",
            "confidence": "high",
            "status": "supported",
            "review_reason": None,
            "category": "Referral"
        }

    # -------------------------------------------------------------------------
    # 10. Care Setting & Referral Source
    # -------------------------------------------------------------------------
    care_set_val = 'Outpatient'
    ref_src_val = 'Doctor referral' if ('referring_doctor' in fields or 'referral' in doc_type.lower()) else 'Self / Walk-in'
    
    if 'referral_source' in parsed_pairs:
        ref_src_val = normalize_referral_source(parsed_pairs['referral_source']['raw_val'])
    elif 'care_setting_referral_source' in parsed_pairs:
        raw_val = parsed_pairs['care_setting_referral_source']['raw_val']
        parts = [p.strip() for p in raw_val.split('/')]
        if len(parts) >= 1 and parts[0]:
            care_set_val = parts[0]
        if len(parts) >= 2 and parts[1]:
            ref_src_val = normalize_referral_source(parts[1])
    else:
        csm = re.search(r'\bCare\s*Setting\s*[:]\s*(Outpatient|Inpatient|IPD|OPD|Day\s*Care|Home)\b', clean_text, re.I)
        if csm:
            cs_cand = csm.group(1).title()
            if cs_cand in ('Ipd', 'Inpatient'): care_set_val = 'Inpatient'
            elif cs_cand in ('Opd', 'Outpatient'): care_set_val = 'Outpatient'
            elif 'Home' in cs_cand: care_set_val = 'Home'
        rsm = re.search(r'\bReferral\s*Source\s*[:]\s*([^\n\r,•|]+)', clean_text, re.I)
        if rsm:
            ref_src_val = normalize_referral_source(rsm.group(1))

    if 'care_setting' in parsed_pairs:
        cs_cand = parsed_pairs['care_setting']['raw_val'].strip().title()
        if cs_cand in ('Ipd', 'Inpatient'): care_set_val = 'Inpatient'
        elif cs_cand in ('Opd', 'Outpatient'): care_set_val = 'Outpatient'
        elif 'Home' in cs_cand: care_set_val = 'Home'

    fields["care_setting"] = {
        "key": "care_setting",
        "label": "Care Setting",
        "raw_value": care_set_val,
        "value": care_set_val,
        "normalized_value": care_set_val,
        "entity_role": "referral",
        "source_page": 1,
        "source_text": care_set_val,
        "source_snippet": care_set_val,
        "extraction_method": "rule_based",
        "confidence": "high",
        "status": "supported",
        "review_reason": None,
        "category": "Clinical"
    }

    fields["referral_source"] = {
        "key": "referral_source",
        "label": "Referral Source",
        "raw_value": ref_src_val,
        "value": ref_src_val,
        "normalized_value": ref_src_val,
        "entity_role": "referral",
        "source_page": 1,
        "source_text": ref_src_val,
        "source_snippet": ref_src_val,
        "extraction_method": "rule_based",
        "confidence": "high",
        "status": "supported",
        "review_reason": None,
        "category": "Referral"
    }

    # -------------------------------------------------------------------------
    # 11. Chief Complaint / Clinical Concern / Diagnosis
    # -------------------------------------------------------------------------
    concern_text = ""
    if 'chief_complaint' in parsed_pairs:
        concern_text = parsed_pairs['chief_complaint']['raw_val'].strip(' .')
    elif 'primary_concern' in parsed_pairs:
        concern_text = parsed_pairs['primary_concern']['raw_val'].strip(' .')
    elif 'provisional_diagnosis' in parsed_pairs:
        diag = re.sub(r'\(.*?\)', '', parsed_pairs['provisional_diagnosis']['raw_val']).strip(' .')
        concern_text += diag
    elif 'primary_diagnosis' in parsed_pairs:
        concern_text += parsed_pairs['primary_diagnosis']['raw_val'].strip(' .')
    else:
        cm = re.search(r'\b(?:Primary\s*Concern\s*(?:/\s*Diagnosis)?|Chief\s*Complaint(?:s)?(?:\s*/\s*Presenting\s*Problem)?|Presenting\s*(?:Problem|Complaint|Symptom)(?:s)?|Reason\s*for\s*(?:Referral|Visit)|PRIMARY\s*DIAGNOSIS|FINAL\s*DIAGNOSIS|PROVISIONAL\s*DIAGNOSIS|DIAGNOSIS)\s*[:]\s*([^\n\r]+)', clean_text, re.I)
        if cm:
            concern_text = cm.group(1).strip(' .')

    if 'reason_for_referral' in parsed_pairs:
        reason = parsed_pairs['reason_for_referral']['raw_val'].strip(' .')
        if concern_text and reason.lower() not in concern_text.lower():
            concern_text += ". " + reason
        elif not concern_text:
            concern_text = reason

    if concern_text:
        fields["concern"] = {
            "key": "concern",
            "label": "Chief Complaint / Presenting Problem",
            "raw_value": concern_text,
            "value": concern_text[:350],
            "normalized_value": concern_text[:350],
            "entity_role": "referral",
            "source_page": 1,
            "source_text": concern_text[:120],
            "source_snippet": concern_text[:120],
            "extraction_method": "structured_layout" if ('chief_complaint' in parsed_pairs or 'primary_concern' in parsed_pairs or 'provisional_diagnosis' in parsed_pairs) else "regex_pattern",
            "confidence": "high",
            "status": "supported",
            "review_reason": None,
            "category": "Clinical"
        }

    # -------------------------------------------------------------------------
    # 12. Priority & Pain Score
    # -------------------------------------------------------------------------
    priority_val = "Routine"
    if 'precautions_priority' in parsed_pairs:
        raw_val = parsed_pairs['precautions_priority']['raw_val']
        parts = [p.strip() for p in raw_val.split('/')]
        if len(parts) >= 2:
            p_text = parts[1].lower()
            if 'urgent' in p_text: priority_val = 'Urgent'
            elif 'routine' in p_text: priority_val = 'Routine'
            
    fields["priority"] = {
        "key": "priority",
        "label": "Priority Level",
        "raw_value": priority_val,
        "value": priority_val,
        "normalized_value": priority_val,
        "entity_role": "referral",
        "source_page": 1,
        "source_text": priority_val,
        "source_snippet": priority_val,
        "extraction_method": "rule_based",
        "confidence": "high",
        "status": "supported",
        "review_reason": None,
        "category": "Clinical"
    }

    # -------------------------------------------------------------------------
    # 13. Preferred Initial Assessment Slot (Clinician, Date, Time Window)
    # -------------------------------------------------------------------------
    pref_clinician_raw = None
    if 'preferred_therapist' in parsed_pairs:
        pref_clinician_raw = parsed_pairs['preferred_therapist']['raw_val']
    else:
        tm = re.search(r'\b(?:Assigned\s*/\s*Preferred\s*Clinician|Preferred\s*(?:Therapist|Clinician|Doctor)|Assigned\s*(?:Clinician|Therapist))\s*[:]\s*([^\n\r]+)', clean_text, re.I)
        if tm:
            pref_clinician_raw = tm.group(1).strip()

    if pref_clinician_raw:
        clean_clinician = clean_name(re.sub(r'\(.*?\)', '', pref_clinician_raw))
        if not clean_clinician.startswith('Dr.') and any(k in pref_clinician_raw.lower() for k in ('dr', 'doctor', 'md', 'mpt')):
            clean_clinician = 'Dr. ' + clean_clinician
        fields["preferred_therapist"] = {
            "key": "preferred_therapist",
            "label": "Preferred Therapist / Clinician",
            "raw_value": pref_clinician_raw,
            "value": clean_clinician,
            "normalized_value": clean_clinician,
            "entity_role": "referral",
            "source_page": 1,
            "source_text": pref_clinician_raw,
            "source_snippet": pref_clinician_raw,
            "extraction_method": "regex_pattern",
            "confidence": "high",
            "status": "supported",
            "review_reason": None,
            "category": "Clinical"
        }

    pref_date_iso = None
    if 'preferred_date' in parsed_pairs:
        pref_date_iso = parse_iso_date(parsed_pairs['preferred_date']['raw_val'])
    if not pref_date_iso and referral_date_iso:
        pref_date_iso = referral_date_iso
    if not pref_date_iso:
        pdm = re.search(r'\b(?:Preferred\s*Date|Date)\s*[:]\s*(\d{4}-\d{2}-\d{2}|\d{2}[-/]\d{2}[-/]\d{4}|[0-9]{1,2}\s+[A-Za-z]+\s+[0-9]{4})\b', clean_text, re.I)
        if pdm:
            pref_date_iso = parse_iso_date(pdm.group(1))

    if pref_date_iso:
        fields["preferred_date"] = {
            "key": "preferred_date",
            "label": "Preferred Assessment Date",
            "raw_value": pref_date_iso,
            "value": pref_date_iso,
            "normalized_value": pref_date_iso,
            "entity_role": "referral",
            "source_page": 1,
            "source_text": pref_date_iso,
            "source_snippet": pref_date_iso,
            "extraction_method": "rule_based",
            "confidence": "high",
            "status": "supported",
            "review_reason": None,
            "category": "Clinical"
        }

    pref_time_val = None
    if 'preferred_time' in parsed_pairs:
        pref_time_val = normalize_preferred_time(parsed_pairs['preferred_time']['raw_val'])
    if not pref_time_val:
        ptm = re.search(r'\b(?:Preferred\s*Time(?:\s*Window)?|Slot)\s*[:]\s*([^\n\r]+)', clean_text, re.I)
        if ptm:
            pref_time_val = normalize_preferred_time(ptm.group(1))

    if pref_time_val:
        fields["preferred_time"] = {
            "key": "preferred_time",
            "label": "Preferred Time Window",
            "raw_value": pref_time_val,
            "value": pref_time_val,
            "normalized_value": pref_time_val,
            "entity_role": "referral",
            "source_page": 1,
            "source_text": pref_time_val,
            "source_snippet": pref_time_val,
            "extraction_method": "rule_based",
            "confidence": "high",
            "status": "supported",
            "review_reason": None,
            "category": "Clinical"
        }

    # -------------------------------------------------------------------------
    # 14. Informed Consents & Communication Opt-Ins
    # -------------------------------------------------------------------------
    has_treatment_consent = False
    if 'treatment_consent' in parsed_pairs:
        raw_tc = parsed_pairs['treatment_consent']['raw_val']
        has_treatment_consent = any(w in raw_tc.lower() for w in ('yes', 'true', 'confirmed', 'agree', '1'))
    if not has_treatment_consent:
        has_treatment_consent = bool(re.search(
            r'(?:Treatment\s*Consent\s*[:]\s*(?:Confirmed|Agreed|Yes|True)|✓\s*Treatment\s*Consent|consents\s*to\s*rehabilitation|Informed\s*Consent\s*[:]\s*(?:Confirmed|Agreed|Yes))',
            clean_text,
            re.I
        ))
    if has_treatment_consent:
        fields["treatment_consent"] = {
            "key": "treatment_consent",
            "label": "Treatment Consent",
            "raw_value": parsed_pairs.get('treatment_consent', {}).get('raw_val', 'Confirmed'),
            "value": True,
            "normalized_value": True,
            "entity_role": "referral",
            "source_page": 1,
            "source_text": "Treatment Consent Confirmed",
            "source_snippet": "Treatment Consent Confirmed",
            "extraction_method": "structured_layout" if 'treatment_consent' in parsed_pairs else "rule_based",
            "confidence": "high",
            "status": "supported",
            "review_reason": None,
            "category": "Clinical"
        }

    has_privacy_consent = False
    if 'privacy_consent' in parsed_pairs:
        raw_pc = parsed_pairs['privacy_consent']['raw_val']
        has_privacy_consent = any(w in raw_pc.lower() for w in ('yes', 'true', 'confirmed', 'authorized', 'agree', '1'))
    if not has_privacy_consent:
        has_privacy_consent = bool(re.search(
            r'(?:Privacy(?:\s*&\s*Medical\s*Records\s*Release)?\s*[:]\s*(?:Authorized|Confirmed|Yes|True)|Data\s*Privacy\s*Consent\s*[:]\s*(?:Authorized|Confirmed|Yes)|✓\s*Privacy)',
            clean_text,
            re.I
        ))
    if has_privacy_consent:
        fields["privacy_consent"] = {
            "key": "privacy_consent",
            "label": "Data Privacy Consent",
            "raw_value": parsed_pairs.get('privacy_consent', {}).get('raw_val', 'Authorized'),
            "value": True,
            "normalized_value": True,
            "entity_role": "referral",
            "source_page": 1,
            "source_text": "Data Privacy Consent Authorized",
            "source_snippet": "Data Privacy Consent Authorized",
            "extraction_method": "structured_layout" if 'privacy_consent' in parsed_pairs else "rule_based",
            "confidence": "high",
            "status": "supported",
            "review_reason": None,
            "category": "Clinical"
        }

    has_reminders_opt = False
    if 'reminders_opt_in' in parsed_pairs:
        raw_ro = parsed_pairs['reminders_opt_in']['raw_val']
        has_reminders_opt = any(w in raw_ro.lower() for w in ('yes', 'true', 'agree', 'confirmed', '1'))
    if not has_reminders_opt:
        has_reminders_opt = bool(re.search(
            r'(?:Opt-in\s*for\s*WhatsApp|Reminders\s*(?:Opt-in)?\s*[:]\s*(?:Yes|True|Agreed))',
            clean_text,
            re.I
        ))
    if has_reminders_opt:
        fields["reminders_opt_in"] = {
            "key": "reminders_opt_in",
            "label": "Reminders Opt-in",
            "raw_value": parsed_pairs.get('reminders_opt_in', {}).get('raw_val', 'Yes'),
            "value": True,
            "normalized_value": True,
            "entity_role": "referral",
            "source_page": 1,
            "source_text": "Opt-in for WhatsApp & SMS reminders",
            "source_snippet": "Opt-in for WhatsApp & SMS reminders",
            "extraction_method": "structured_layout" if 'reminders_opt_in' in parsed_pairs else "rule_based",
            "confidence": "high",
            "status": "supported",
            "review_reason": None,
            "category": "Clinical"
        }

    pain_m = re.search(r'\b(?:PAIN\s*SCORE(?:\s*\(VAS\))?|VAS|Pain(?:\s*Score)?)\s*[:/-]?\s*(\d{1,2})\s*(?:/\s*10)?\b', clean_text, re.I)
    if pain_m:
        try:
            ps = int(pain_m.group(1))
            if 0 <= ps <= 10:
                fields["pain_score"] = {
                    "key": "pain_score",
                    "label": "Pain Score (VAS 0-10)",
                    "raw_value": pain_m.group(1),
                    "value": ps,
                    "normalized_value": ps,
                    "entity_role": "patient",
                    "source_page": 1,
                    "source_text": pain_m.group(0),
                    "source_snippet": pain_m.group(0),
                    "extraction_method": "regex_pattern",
                    "confidence": "high",
                    "status": "supported",
                    "review_reason": None,
                    "category": "Clinical"
                }
        except ValueError:
            pass

    # Build Structured Roles (Entity Separation)
    roles: Dict[str, Dict[str, Any]] = {
        "patient": {},
        "emergency_contact": {},
        "referring_doctor": {},
        "referring_institution": {},
        "referral": {}
    }
    for k, f in fields.items():
        role_k = f.get("entity_role", "patient")
        if role_k not in roles:
            roles[role_k] = {}
        roles[role_k][k] = {
            "raw_value": f.get("raw_value"),
            "normalized_value": f.get("normalized_value"),
            "entity_role": role_k,
            "source_page": f.get("source_page", 1),
            "source_text": f.get("source_text"),
            "status": f.get("status"),
            "review_reason": f.get("review_reason")
        }

    # Flat dict for backward compatibility (excluding invalid values from silent population)
    flat_extracted: Dict[str, Any] = {}
    for k, f in fields.items():
        if f.get("status") in ("supported", "needs_review"):
            flat_extracted[k] = f.get("value")
        else:
            flat_extracted[k] = ""

    pat_name_disp = fields.get("name", {}).get("value", "Patient")
    supported_cnt = sum(1 for f in fields.values() if f.get("status") == "supported")
    review_cnt = sum(1 for f in fields.values() if f.get("status") in ("needs_review", "invalid"))
    
    summary = f"Extracted {len(fields)} fields ({supported_cnt} supported, {review_cnt} needing review) for {pat_name_disp} from {doc_type}."

    return {
        "document_type": doc_type,
        "is_synthetic_test_data": is_synthetic,
        "roles": roles,
        "fields": fields,
        "flat_extracted": flat_extracted,
        "warnings": warnings,
        "summary": summary
    }


def parse_medical_document_text(text: str) -> Dict[str, Any]:
    """Parses clinical document text and returns flat dictionary for backward compatibility."""
    res = extract_structured_document(text)
    return res.get("flat_extracted", {})

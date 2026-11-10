"""
Smart Medical Document Extraction Engine for Rehab-HMS
Extracts structured patient demographic, clinical, and referral data from
Hospital Discharge Summaries, Doctor Prescriptions, Referral Letters, and Scans.
Supports digital PDFs via PyMuPDF and Scanned Images via Windows Media OCR / Heuristics.
Implements Assisted Data Entry: Upload -> Extract -> Validate -> Preview -> User Confirmation -> Save.
"""
import re
import os
import json
import logging
import tempfile
import subprocess
from datetime import date, datetime
from typing import Dict, Any, Optional, List

logger = logging.getLogger("rehab_hms.doc_extractor")


def extract_text_from_pdf(file_bytes: bytes) -> str:
    """Extract full text from a PDF file using PyMuPDF (fitz) or pypdf."""
    text = ""
    try:
        import fitz  # PyMuPDF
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


def clean_name(raw_name: str) -> str:
    """Clean extracted patient name from titles, extra noise, and casing."""
    raw = re.sub(r'^(?:Mr\.|Mrs\.|Ms\.|Miss|Master|Shri|Smt\.|Dr\.|Patient|Pt\.?)\s+', '', raw_name, flags=re.I)
    raw = re.sub(r'[\d_#\*\(\)]', '', raw)
    tokens = [t.strip() for t in raw.split() if len(t.strip()) > 0]
    cleaned_tokens = []
    for t in tokens:
        if len(t) <= 2 and t.endswith('.'):
            cleaned_tokens.append(t.upper())
        elif len(t) == 1:
            cleaned_tokens.append(t.upper() + '.')
        else:
            cleaned_tokens.append(t.capitalize())
    return ' '.join(cleaned_tokens)


def classify_document_type(text: str) -> str:
    """Classify the clinical document into a standard medical record category."""
    if not text:
        return "Clinical Record"
    t = text.lower()
    if any(k in t for k in ["discharge summary", "discharge ticket", "discharge card", "date of discharge", "condition at discharge", "hospital course"]):
        return "Discharge Summary"
    if any(k in t for k in ["prescription", "rx:", "medications prescribed", "tab.", "cap.", "syp.", "dosage", "sig:"]) or re.search(r'\brx\b', t):
        return "Doctor Prescription"
    if any(k in t for k in ["referral letter", "referred to", "kindly evaluate", "physiotherapy referral", "rehabilitation referral", "to whom it may concern"]):
        return "Referral Letter"
    if any(k in t for k in ["mri", "ct scan", "x-ray", "radiology", "ultrasound", "imaging report", "sonography"]):
        return "Diagnostic / Imaging Report"
    if any(k in t for k in ["laboratory report", "biochemistry", "hematology", "pathology report"]):
        return "Laboratory Report"
    return "Clinical Record"


def extract_structured_document(text: str) -> Dict[str, Any]:
    """
    Parses clinical document text with verified assisted data extraction.
    Returns:
      - document_type: Standard document category
      - fields: Dict of structured field objects with confidence, source_snippet, category
      - flat_extracted: Flat dict of key-value pairs (backward compatible)
      - warnings: List of clinical alerts or missing critical items
      - summary: Concise human-readable extraction summary
    """
    fields: Dict[str, Dict[str, Any]] = {}
    warnings: List[str] = []
    
    if not text or not text.strip():
        return {
            "document_type": "Unknown Document",
            "fields": {},
            "flat_extracted": {},
            "warnings": ["No readable text content found in document."],
            "summary": "Document contained no text."
        }

    clean_text = text.replace('\r', '')
    lines = [ln.strip() for ln in clean_text.split('\n') if ln.strip()]
    doc_type = classify_document_type(clean_text)

    # -------------------------------------------------------------------------
    # 1. Patient Name
    # -------------------------------------------------------------------------
    name_patterns = [
        (r'(?:Patient(?:\s*Name)?|Pt\.?(?:\s*Name)?|Name\s*of\s*Patient)\s*[:/-]\s*([A-Za-z\t .\',\-]+?)(?=\s*(?:\n|,|Age|Sex|Gender|UHID|IP|OPD|MRN|DOB|Date|Phone|Mobile|$))', "high"),
        (r'Name\s*[:/-]\s*([A-Za-z\t .\',\-]+?)(?=\s*(?:\n|,|Age|Sex|Gender|UHID|IP|DOB|Date|Phone|Mobile|$))', "medium"),
        (r'(?:Mr\.|Mrs\.|Ms\.|Shri|Smt\.)\s+([A-Za-z\t .\',\-]+?)(?=\s*(?:\n|,|Age|Sex|Gender|UHID|IP|Phone|$))', "medium"),
    ]
    for pat, conf in name_patterns:
        m = re.search(pat, clean_text, re.I)
        if m:
            cand = clean_name(m.group(1))
            cand_lower = cand.lower()
            if (
                len(cand) >= 2 
                and not any(w in cand_lower for w in ['hospital', 'report', 'discharge', 'department', 'prescription', 'radiology'])
            ):
                snippet = m.group(0).strip()
                fields["name"] = {
                    "key": "name",
                    "label": "Patient Name",
                    "value": cand,
                    "confidence": conf,
                    "source_snippet": snippet[:100],
                    "category": "Demographics"
                }
                break

    # -------------------------------------------------------------------------
    # 2. Age & Gender
    # -------------------------------------------------------------------------
    age_sex_patterns = [
        r'(?:,\s*|\bAge\s*[/:]?\s*(?:Sex)?\s*[:/]?\s*)(\d{1,3})\s*(?:Y|Yrs|Years)?\s*(?:[/,]\s*|\s+)(Male|Female|Other|M|F)\b',
        r'Age\s*[:/]?\s*(\d{1,3})\s*(?:Y|Yrs|Years)?.*?Gender\s*[:/]?\s*(Male|Female|Other|M|F)\b',
        r'(\d{1,3})\s*(?:Y|Yrs|Years)\s*[/,]\s*(Male|Female|Other|M|F)\b',
        r'(?:Sex|Gender)\s*[:/]?\s*(Male|Female|Other|M|F).*?Age\s*[:/]?\s*(\d{1,3})',
    ]
    age_val = None
    sex_val = None
    age_sex_snippet = ""
    for pat in age_sex_patterns:
        m = re.search(pat, clean_text, re.I | re.S)
        if m:
            g1, g2 = m.group(1), m.group(2)
            age_sex_snippet = m.group(0).strip()
            if g1.isdigit():
                age_val = int(g1)
                sex_str = g2.upper()
                sex_val = 'Male' if sex_str in ('M', 'MALE') else ('Female' if sex_str in ('F', 'FEMALE') else 'Other')
            elif g2.isdigit():
                age_val = int(g2)
                sex_str = g1.upper()
                sex_val = 'Male' if sex_str in ('M', 'MALE') else ('Female' if sex_str in ('F', 'FEMALE') else 'Other')
            break

    if age_val is None:
        m = re.search(r'\bAge\s*[:/-]?\s*(\d{1,3})\s*(?:Y|Yrs|Years)?\b', clean_text, re.I)
        if m and 0 <= int(m.group(1)) <= 120:
            age_val = int(m.group(1))
            age_sex_snippet = m.group(0)

    if sex_val is None:
        m = re.search(r'\b(?:Sex|Gender)\s*[:/-]?\s*(Male|Female|Other|M|F)\b', clean_text, re.I)
        if m:
            sex_str = m.group(1).upper()
            sex_val = 'Male' if sex_str in ('M', 'MALE') else ('Female' if sex_str in ('F', 'FEMALE') else 'Other')
            if not age_sex_snippet:
                age_sex_snippet = m.group(0)

    if age_val is not None and 0 <= age_val <= 120:
        fields["age"] = {
            "key": "age",
            "label": "Age",
            "value": age_val,
            "confidence": "high",
            "source_snippet": age_sex_snippet[:80],
            "category": "Demographics"
        }

    if sex_val:
        fields["sex"] = {
            "key": "sex",
            "label": "Gender",
            "value": sex_val,
            "confidence": "high",
            "source_snippet": age_sex_snippet[:80],
            "category": "Demographics"
        }

    # -------------------------------------------------------------------------
    # 3. Date of Birth (DOB) - ONLY if explicitly written in document
    # -------------------------------------------------------------------------
    dob_match = re.search(r'\b(?:DOB|Date\s*of\s*Birth|Birth\s*Date)\s*[:/-]?\s*(\d{1,2}[-/\.]\d{1,2}[-/\.]\d{2,4})\b', clean_text, re.I)
    if dob_match:
        dob_raw = dob_match.group(1).replace('.', '-').replace('/', '-')
        for fmt in ('%d-%m-%Y', '%Y-%m-%d', '%m-%d-%Y', '%d-%m-%y'):
            try:
                parsed_dob = datetime.strptime(dob_raw, fmt).date()
                if parsed_dob <= date.today():
                    iso_dob = parsed_dob.isoformat()
                    fields["dob"] = {
                        "key": "dob",
                        "label": "Date of Birth",
                        "value": iso_dob,
                        "confidence": "high",
                        "source_snippet": dob_match.group(0),
                        "category": "Demographics"
                    }
                    if "age" not in fields:
                        today = date.today()
                        calc_age = today.year - parsed_dob.year - ((today.month, today.day) < (parsed_dob.month, parsed_dob.day))
                        fields["age"] = {
                            "key": "age",
                            "label": "Age",
                            "value": calc_age,
                            "confidence": "high",
                            "source_snippet": f"Derived from DOB: {iso_dob}",
                            "category": "Demographics"
                        }
                    break
            except ValueError:
                pass

    # -------------------------------------------------------------------------
    # 4. Mobile / Phone Number - Strict patient contact validation
    # -------------------------------------------------------------------------
    # Rule: Only accept phone numbers clearly associated with the patient.
    # Exclude hospital reception, doctor clinic numbers, invoice/bill numbers.
    patient_phone_match = re.search(
        r'(?:Patient\s*(?:Mobile|Phone|Contact|Cell|Tel)|Pt\.?\s*(?:Mob|Phone)|Mobile(?:\s*No\.?)?|Cell(?:\s*No\.?)?|WhatsApp)\s*[:/-]?\s*(?:\+?91[\s\-]*)?([6-9]\d{9})\b',
        clean_text,
        re.I
    )
    if patient_phone_match:
        cand_phone = patient_phone_match.group(1)
        fields["phone"] = {
            "key": "phone",
            "label": "Mobile Phone",
            "value": cand_phone,
            "confidence": "high",
            "source_snippet": patient_phone_match.group(0),
            "category": "Contact"
        }
    else:
        # Check secondary generic Phone: label, ensuring it is not hospital contact
        sec_match = re.search(r'\b(?:Phone|Contact|Tel)\s*[:/-]?\s*(?:\+?91[\s\-]*)?([6-9]\d{9})\b', clean_text, re.I)
        if sec_match:
            cand_phone = sec_match.group(1)
            # Check context before the match
            start_pos = max(0, sec_match.start() - 60)
            context = clean_text[start_pos:sec_match.start()].lower()
            if not any(k in context for k in ['hospital', 'clinic', 'reception', 'enquiry', 'desk', 'board', 'emergency', 'help']):
                fields["phone"] = {
                    "key": "phone",
                    "label": "Mobile Phone",
                    "value": cand_phone,
                    "confidence": "medium",
                    "source_snippet": sec_match.group(0),
                    "category": "Contact"
                }
            else:
                warnings.append("Hospital telephone detected and excluded from patient phone.")
        
        if "phone" not in fields:
            warnings.append("Patient mobile number not specified in document. Please verify with patient.")

    # -------------------------------------------------------------------------
    # 5. Blood Group
    # -------------------------------------------------------------------------
    bg_match = re.search(r'\b(?:Blood\s*Group|BG)\s*[:/-]?\s*([ABOab0][+-]|\b[ABOab0]\s*[\+\-](?:ve)?\b)', clean_text, re.I)
    if bg_match:
        bg = bg_match.group(1).replace(' ', '').replace('ve', '').upper()
        if bg in ('A+', 'A-', 'B+', 'B-', 'O+', 'O-', 'AB+', 'AB-'):
            fields["blood_group"] = {
                "key": "blood_group",
                "label": "Blood Group",
                "value": bg,
                "confidence": "high",
                "source_snippet": bg_match.group(0),
                "category": "Demographics"
            }

    # -------------------------------------------------------------------------
    # 6. Clinical Concern / Primary Diagnosis
    # -------------------------------------------------------------------------
    diag_patterns = [
        (r'(?:PRIMARY\s*DIAGNOSIS|FINAL\s*DIAGNOSIS|DIAGNOSIS|PROVISIONAL\s*DIAGNOSIS)\s*[:/-]?\s*([^\n\r]+)', "high"),
        (r'(?:IMPRESSION|CHIEF\s*COMPLAINTS?|REASON\s*FOR\s*(?:ADMISSION|REFERRAL)|c/o)\s*[:/-]?\s*([^\n\r]+)', "medium"),
        (r'PROCEDURE(?:\s*PERFORMED)?\s*[:/-]?\s*([^\n\r]+)', "medium"),
    ]
    for pat, conf in diag_patterns:
        m = re.search(pat, clean_text, re.I)
        if m:
            clean_diag = ' '.join(m.group(1).strip().split())
            clean_diag = re.sub(r'^(?:1[\.\)]|-|\*|:)\s*', '', clean_diag)
            if (
                len(clean_diag) >= 4 
                and not clean_diag.lower().startswith(('date', 'time', 'dr.', 'bill', 'category', 'age', 'sex'))
            ):
                fields["concern"] = {
                    "key": "concern",
                    "label": "Primary Diagnosis / Clinical Concern",
                    "value": clean_diag[:300],
                    "confidence": conf,
                    "source_snippet": m.group(0)[:120],
                    "category": "Clinical"
                }
                break

    if "concern" not in fields:
        warnings.append("No explicit diagnosis found in document. Physical therapy assessment required.")

    # -------------------------------------------------------------------------
    # 7. Referring Doctor
    # -------------------------------------------------------------------------
    doc_patterns = [
        (r'(?:REFERRED\s*BY|CONSULTANT(?:\s*INCHARGE)?|TREATING\s*(?:DOCTOR|NEUROLOGIST|PHYSICIAN|SURGEON|SPECIALIST)|OPERATING\s*SURGEON|SURGEON)\s*[:/-]?\s*(Dr\.?\s*[A-Za-z\t .\',\-]+?)(?=\s*(?:\n|\r|,|Category|Department|Speciality|Reg|MBBS|MS|MD|DNB|Consultant|$))', "high"),
        (r'(?:Doctor(?:\s*Name)?)\s*[:/-]?\s*(Dr\.?\s*[A-Za-z\t .\',\-]+?)(?=\s*(?:\n|\r|,|Category|Department|Speciality|Reg|MBBS|MS|MD|DNB|Consultant|$))', "medium"),
        (r'\b(Dr\.?\s+(?:[A-Z]\.?\s*){1,3}[A-Za-z]+)\b', "medium"),
    ]
    for pat, conf in doc_patterns:
        m = re.search(pat, clean_text, re.I)
        if m:
            doc_raw = m.group(1).strip()
            doc_clean = re.sub(r'^(?:Dr)\.?\s*', 'Dr. ', doc_raw, flags=re.I)
            tokens = doc_clean.split()
            formatted = []
            for t in tokens:
                if t.lower().startswith('dr'):
                    formatted.append('Dr.')
                elif len(t) <= 2 and t.endswith('.'):
                    formatted.append(t.upper())
                else:
                    formatted.append(t.capitalize())
            doc_str = ' '.join(formatted)[:80]
            # Verify it is not the patient name
            if fields.get("name", {}).get("value", "").lower() not in doc_str.lower():
                fields["referring_doctor"] = {
                    "key": "referring_doctor",
                    "label": "Referring Doctor",
                    "value": doc_str,
                    "confidence": conf,
                    "source_snippet": m.group(0)[:100],
                    "category": "Referral"
                }
                break

    # -------------------------------------------------------------------------
    # 8. Referring Hospital / Healthcare Facility
    # -------------------------------------------------------------------------
    # Match strictly line by line to prevent multiline regex bridging
    for line in lines:
        h_match = re.search(r'\b([A-Za-z0-9\t .\',\-&]+\b(?:HOSPITAL|HOSPITALS|CLINIC|INSTITUTE|HEALTHCARE|MEDICAL\s*CENTRE|CARE\s*CENTER)\b(?:\s+(?:PRIVATE\s*LIMITED|PVT\s*LTD))?)', line, re.I)
        if h_match:
            cand_hosp = ' '.join(h_match.group(1).split()).title()
            # Clean leading prepositions
            cand_hosp = re.sub(r'^(?:At|From|To|In)\s+', '', cand_hosp, flags=re.I)
            if 4 <= len(cand_hosp) <= 80 and not cand_hosp.lower().startswith(('dr.', 'date', 'bill', 'category', 'patient')):
                fields["referral_center"] = {
                    "key": "referral_center",
                    "label": "Referring Hospital / Clinic",
                    "value": cand_hosp,
                    "confidence": "medium",
                    "source_snippet": line[:100],
                    "category": "Referral"
                }
                break

    # -------------------------------------------------------------------------
    # 9. Referral Source Specialty
    # -------------------------------------------------------------------------
    ortho_keywords = [r'\bortho\w*', r'\bfracture\b', r'\bacl\b', r'\barthro\w*', r'\bmeniscus\b', r'knee replacement', r'\btkr\b', r'\bthr\b', r'\bspine\b', r'\bdisc\s+(?:prolapse|bulge|herniation)\b']
    neuro_keywords = [r'\bneuro\w*', r'\bstroke\b', r'\bcva\b', r'\bhemi\w*', r'\bparalysis\b', r'\bparkinson\w*', r'\bneuropathy\b']
    
    if any(re.search(kw, clean_text, re.I) for kw in neuro_keywords):
        ref_source = 'Neurologist'
    elif any(re.search(kw, clean_text, re.I) for kw in ortho_keywords):
        ref_source = 'Orthopaedic Surgeon'
    elif doc_type == 'Discharge Summary':
        ref_source = 'Hospital Discharge'
    elif 'referring_doctor' in fields:
        ref_source = 'Doctor referral'
    else:
        ref_source = 'Walk-in / Direct'

    fields["referral_source"] = {
        "key": "referral_source",
        "label": "Referral Source",
        "value": ref_source,
        "confidence": "high" if "referring_doctor" in fields or doc_type == 'Discharge Summary' else "medium",
        "source_snippet": f"Inferred from document context: {doc_type}",
        "category": "Referral"
    }

    # -------------------------------------------------------------------------
    # 10. Patient Address, City & Pincode (STRICT: from patient address block ONLY)
    # -------------------------------------------------------------------------
    addr_match = re.search(r'(?:Patient\s*Address|Res\.\s*Address|Permanent\s*Address|Address)\s*[:/-]\s*([^\n\r]+)', clean_text, re.I)
    if addr_match:
        cand_addr = addr_match.group(1).strip()
        cand_addr = re.sub(r'\b(?:PIN|Phone|Mob|Tel|Diagnosis|UHID|IP|DOB|Bill)\b.*$', '', cand_addr, flags=re.I).strip(' ,-')
        if len(cand_addr) >= 5:
            fields["address"] = {
                "key": "address",
                "label": "Residential Address",
                "value": cand_addr,
                "confidence": "high",
                "source_snippet": addr_match.group(0)[:120],
                "category": "Contact"
            }
            # Search PIN inside address block
            pin_m = re.search(r'\b([1-9]\d{5})\b', addr_match.group(0))
            if pin_m:
                fields["pincode"] = {
                    "key": "pincode",
                    "label": "Postal PIN Code",
                    "value": pin_m.group(1),
                    "confidence": "high",
                    "source_snippet": pin_m.group(0),
                    "category": "Contact"
                }

            # Search city within patient address block ONLY
            major_cities = ['Hyderabad', 'Secunderabad', 'Bangalore', 'Bengaluru', 'Chennai', 'Mumbai', 'Delhi', 'Kolkata', 'Pune', 'Vijayawada', 'Visakhapatnam', 'Kochi', 'Warangal', 'Guntur']
            for c in major_cities:
                if re.search(rf'\b{c}\b', cand_addr, re.I):
                    fields["city"] = {
                        "key": "city",
                        "label": "City",
                        "value": c,
                        "confidence": "high",
                        "source_snippet": f"Found in address: {cand_addr}",
                        "category": "Contact"
                    }
                    break

    # -------------------------------------------------------------------------
    # 11. Caregiver / Guardian (S/o, D/o, W/o)
    # -------------------------------------------------------------------------
    guard_match = re.search(r'\b(?:S/o|D/o|W/o|Guardian)\s*[:/-]?\s*(?:Mr\.|Shri)?\s*([A-Za-z\t .\',\-]+?)(?=\s*(?:\n|\r|,|Age|Sex|Phone|Address|$))', clean_text, re.I)
    if guard_match:
        g_name = clean_name(guard_match.group(1))
        if len(g_name) >= 3 and not any(w in g_name.lower() for w in ['hospital', 'dr.', 'doctor']):
            fields["guardian"] = {
                "key": "guardian",
                "label": "Caregiver / Guardian",
                "value": g_name,
                "confidence": "high",
                "source_snippet": guard_match.group(0),
                "category": "Contact"
            }

    # -------------------------------------------------------------------------
    # 12. Known Chronic Conditions
    # -------------------------------------------------------------------------
    known: List[str] = []
    condition_map = {
        'Diabetes': ['diabetes', 'dm type 2', 't2dm', 'hyperglycemia'],
        'Hypertension': ['hypertension', 'htn', 'high bp', 'blood pressure'],
        'Heart disease': ['cad', 'coronary artery', 'myocardial', 'angioplasty', 'cabg', 'stent'],
        'Asthma': ['asthma', 'wheezing', 'copd', 'bronchitis'],
        'Thyroid': ['hypothyroid', 'hyperthyroid', 'thyroiditis'],
        'Osteoporosis': ['osteoporosis', 'osteopenia'],
        'Epilepsy': ['epilepsy', 'seizure', 'convulsion']
    }
    for label, keywords in condition_map.items():
        if any(re.search(rf'\b{kw}\b', clean_text, re.I) for kw in keywords):
            known.append(label)
    if known:
        fields["known_conditions"] = {
            "key": "known_conditions",
            "label": "Chronic Health Conditions",
            "value": known,
            "confidence": "high",
            "source_snippet": f"Identified conditions: {', '.join(known)}",
            "category": "Clinical"
        }

    # -------------------------------------------------------------------------
    # 13. Vitals & Pain Score (VAS)
    # -------------------------------------------------------------------------
    pain_match = re.search(r'\b(?:PAIN\s*SCORE(?:\s*\(VAS\))?|VAS|Pain(?:\s*Score)?)\s*[:/-]?\s*(\d{1,2})\s*(?:/\s*10)?\b', clean_text, re.I)
    if pain_match:
        try:
            ps = int(pain_match.group(1))
            if 0 <= ps <= 10:
                fields["pain_score"] = {
                    "key": "pain_score",
                    "label": "Pain Score (VAS 0-10)",
                    "value": ps,
                    "confidence": "high",
                    "source_snippet": pain_match.group(0),
                    "category": "Clinical"
                }
        except ValueError:
            pass

    # -------------------------------------------------------------------------
    # 14. Care Setting & Priority
    # -------------------------------------------------------------------------
    care_setting = 'Inpatient' if ('admission' in clean_text.lower() and ('bed' in clean_text.lower() or 'ward' in clean_text.lower())) else 'Outpatient'
    priority = 'Urgent' if any(w in clean_text.lower() for w in ['urgent', 'emergency', 'acute stroke', 'acute fracture', 'stat']) else 'Routine'

    fields["care_setting"] = {
        "key": "care_setting",
        "label": "Care Setting",
        "value": care_setting,
        "confidence": "medium",
        "source_snippet": f"Derived from document type: {doc_type}",
        "category": "Clinical"
    }

    fields["priority"] = {
        "key": "priority",
        "label": "Priority Level",
        "value": priority,
        "confidence": "medium",
        "source_snippet": f"Assessment priority based on acute clinical indicators",
        "category": "Clinical"
    }

    # -------------------------------------------------------------------------
    # 15. Mandatory System Consent Defaults
    # -------------------------------------------------------------------------
    fields["treatment_consent"] = {
        "key": "treatment_consent",
        "label": "Treatment Consent",
        "value": True,
        "confidence": "high",
        "source_snippet": "Default standard consent check",
        "category": "Demographics"
    }
    fields["privacy_consent"] = {
        "key": "privacy_consent",
        "label": "Privacy Consent",
        "value": True,
        "confidence": "high",
        "source_snippet": "Default standard consent check",
        "category": "Demographics"
    }

    # Flat dict representation for backwards compatibility
    flat_extracted = {k: v["value"] for k, v in fields.items()}

    # Concise human summary
    name_str = fields.get("name", {}).get("value", "Patient")
    field_cnt = len(fields)
    summary = f"Extracted {field_cnt} fields for {name_str} from {doc_type}."

    return {
        "document_type": doc_type,
        "fields": fields,
        "flat_extracted": flat_extracted,
        "warnings": warnings,
        "summary": summary
    }


def parse_medical_document_text(text: str) -> Dict[str, Any]:
    """
    Parses clinical document text and extracts patient registration fields.
    Maintains backward compatibility by returning the flat dictionary.
    """
    res = extract_structured_document(text)
    return res.get("flat_extracted", {})

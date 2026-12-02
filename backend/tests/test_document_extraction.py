"""
Comprehensive Regression Tests for Clinical Document Extraction & Autofill
Validates:
- Correct patient identity without contamination from doctor, institution, or document title
- Accurate natural language date-of-birth and age reconciliation (avoiding day-of-birth as age)
- Detection and flagging of dummy/test phone numbers (non-dialable)
- Entity role separation (Patient, Emergency Contact, Referring Doctor, Referral)
- Enum normalization (Gender, Blood group, Care setting, Referral source)
- Synthetic document identification
"""
import os
import pytest
from app.core.doc_extractor import (
    extract_structured_document,
    extract_text_from_pdf,
    clean_name,
    parse_iso_date,
    calc_age,
    normalize_blood_group,
    normalize_gender,
    validate_phone,
)

FIXTURE_PDF = os.path.join(os.path.dirname(__file__), "fixtures", "Sample_Rehab_Referral.pdf")


def test_sample_rehab_referral_pdf_extraction():
    assert os.path.exists(FIXTURE_PDF), f"Fixture not found at {FIXTURE_PDF}"
    with open(FIXTURE_PDF, "rb") as f:
        file_bytes = f.read()

    text = extract_text_from_pdf(file_bytes)
    assert len(text.strip()) > 0, "PDF extraction produced empty text"

    res = extract_structured_document(text)

    # 1. Document Classification & Synthetic Badge
    assert res["document_type"] == "Rehabilitation Referral"
    assert res["is_synthetic_test_data"] is True, "Expected synthetic test document to be flagged"

    fields = res["fields"]
    roles = res["roles"]

    # 2. Patient Identity (No 'Doctor Referral' bug!)
    assert fields["name"]["value"] == "Nikhil Varun Rao"
    assert fields["name"]["status"] == "supported"
    assert fields["name"]["entity_role"] == "patient"
    assert "Doctor Referral" not in fields["name"]["value"]
    assert "Meera Dev" not in fields["name"]["value"]
    assert roles["patient"]["name"]["normalized_value"] == "Nikhil Varun Rao"

    # 3. DOB and Age (No '18' day-of-birth bug!)
    assert fields["dob"]["value"] == "1984-04-18"
    assert fields["dob"]["status"] == "supported"
    assert fields["age"]["value"] == 42
    assert fields["age"]["status"] == "supported"
    assert fields["age"]["value"] != 18, "Age was mistakenly extracted as day of birth 18"
    assert roles["patient"]["dob"]["normalized_value"] == "1984-04-18"
    assert roles["patient"]["age"]["normalized_value"] == 42

    # 4. Gender & Marital Status
    assert fields["sex"]["value"] == "Male"
    assert fields["sex"]["status"] == "supported"
    assert fields["marital_status"]["value"] == "Married"

    # 5. Dummy Phone Validation (0000000000 must be flagged invalid)
    assert fields["phone"]["value"] == "0000000000"
    assert fields["phone"]["status"] == "invalid"
    assert "dummy" in fields["phone"]["review_reason"].lower() or "non-dialable" in fields["phone"]["review_reason"].lower()
    # Ensure invalid phone is omitted from flat_extracted so it does not auto-populate invalid draft
    assert res["flat_extracted"]["phone"] == ""

    # 6. Email, Address, City, PIN
    assert fields["email"]["value"] == "nikhil.rao@example.com"
    assert fields["address"]["value"] == "Flat 302, Demo Residency, Sample Lane, Manikonda"
    assert fields["city"]["value"] == "Hyderabad"
    assert fields["pincode"]["value"] == "500089"

    # 7. Blood Group Normalization ('O positive' -> 'O+')
    assert fields["blood_group"]["value"] == "O+"
    assert fields["blood_group"]["status"] == "supported"

    # 8. Emergency Contact / Caregiver Role Separation
    assert fields["guardian"]["value"] == "Kavya Rao"
    assert fields["guardian"]["entity_role"] == "emergency_contact"
    assert fields["relationship"]["value"] == "Spouse"
    assert fields["relationship"]["entity_role"] == "emergency_contact"
    assert fields["caregiver_phone"]["value"] == "0000000001"
    assert fields["caregiver_phone"]["status"] == "invalid"
    assert fields["caregiver_phone"]["entity_role"] == "emergency_contact"
    # Never map caregiver phone to patient phone
    assert fields["phone"]["value"] != "0000000001"

    # 9. Referring Doctor & Institution Role Separation
    assert fields["referring_doctor"]["value"] == "Dr. Meera Dev"
    assert fields["referring_doctor"]["entity_role"] == "referring_doctor"
    assert fields["referral_center"]["value"] == "Demo Meridian Orthopaedic Clinic"
    assert fields["referral_center"]["entity_role"] == "referring_institution"
    # Doctor name must never be mapped to patient name
    assert fields["name"]["value"] != fields["referring_doctor"]["value"]

    # 10. Care Setting & Referral Source
    assert fields["care_setting"]["value"] == "Outpatient"
    assert fields["referral_source"]["value"] == "Doctor referral"

    # 11. Clinical Concern
    assert "osteoarthritis" in fields["concern"]["value"].lower()
    assert "knee pain" in fields["concern"]["value"].lower()

    # 12. Warnings and Summary
    assert len(res["warnings"]) >= 2
    assert any("Synthetic" in w for w in res["warnings"])
    assert any("Patient Phone" in w for w in res["warnings"])
    assert "Nikhil Varun Rao" in res["summary"]


def test_disallowed_patient_name_rejection():
    # Negative test: ensure "Doctor Referral", "Discharge Summary" are strictly disallowed as patient name
    sample_text = """
    REHABILITATION REFERRAL
    Care setting / Referral source
    Outpatient / Doctor referral
    Full name
    Doctor referral
    Date of birth
    15-05-1990
    """
    res = extract_structured_document(sample_text)
    # The name candidate "Doctor referral" must be rejected or not matched
    assert res.get("fields", {}).get("name", {}).get("value") != "Doctor referral"
    assert any("Excluded document title" in w for w in res["warnings"])


def test_age_dob_discrepancy_detection():
    # If stated age is 50 but DOB is 2000 (age ~26), flag for review
    sample_text = """
    Patient Name: Rahul Mehta
    DOB: 15-05-2000
    Age: 50 Years
    Mobile: 9876543210
    """
    res = extract_structured_document(sample_text)
    assert res["fields"]["age"]["status"] == "needs_review"
    assert res["fields"]["dob"]["status"] == "needs_review"
    assert "differs from calculated age" in res["fields"]["age"]["review_reason"]
    assert any("differs from calculated age" in w for w in res["warnings"])


def test_patient_registration_summary_extraction():
    summary_text = """
    HospAI Rehabilitation & Physiotherapy
    Patient Intake & Official Registration Record
    PT-0022
    Date: 2026-11-10

    Sanvi Sharma
    Age / Gender: 16 Yrs • Female • Blood: B+
    Primary Mobile: +91 9988989898
    Emergency / Caregiver: Rajesh Sharma (9876543222)
    Care Setting: Outpatient • Priority: Routine
    Address: Flat 402, Green Valley Apartments, Banjara Hills, Hyderabad - 500034

    Clinical Presentation & Intake Notes
    Primary Concern / Diagnosis: Post ACL reconstruction rehabilitation, knee stiffness, pain during weight bearing
    Allergies: Penicillin
    Surgical History: Right knee ACL reconstruction
    Assigned / Preferred Clinician: Dr. Vikram Rao, MD
    Referred By: Dr. Ramesh Kumar (Apollo Hospital)

    Informed Consent & Data Privacy
    Treatment Consent: Confirmed and agreed by patient/guardian.
    Privacy & Medical Records Release: Authorized for direct care and institutional continuity.
    Authorized Signature: Rajesh Sharma (Guardian)
    Recorded: 2026-11-10
    """
    res = extract_structured_document(summary_text)
    f = res["fields"]

    # 1. Patient Details
    assert f["name"]["value"] == "Sanvi Sharma"
    assert f["age"]["value"] == 16
    assert f["sex"]["value"] == "Female"
    assert f["blood_group"]["value"] == "B+"
    assert f["phone"]["value"] == "9988989898"
    assert "Flat 402" in f["address"]["value"]
    assert f["city"]["value"] == "Hyderabad"
    assert f["pincode"]["value"] == "500034"

    # 2. Caregiver & Referral
    assert f["guardian"]["value"] == "Rajesh Sharma"
    assert f["relationship"]["value"] == "Guardian"
    assert f["caregiver_phone"]["value"] == "9876543222"
    assert f["referring_doctor"]["value"] == "Dr. Ramesh Kumar"
    assert f["referral_center"]["value"] == "Apollo Hospital"
    assert f["referral_source"]["value"] == "Doctor referral"
    assert f["care_setting"]["value"] == "Outpatient"

    # 3. Chief Complaints & Initial Assessment
    assert "Post ACL reconstruction" in f["concern"]["value"]
    assert f["preferred_date"]["value"] == "2026-11-10"
    assert "Vikram Rao" in f["preferred_therapist"]["value"]
    assert f["treatment_consent"]["value"] is True
    assert f["privacy_consent"]["value"] is True


def test_aadhaar_extraction_and_validation():
    sample_text = """
    Patient Details:
    Full Name: Rajesh Goud
    Aadhaar Number: 5678 1234 9876
    Age: 45
    Gender: Male
    Mobile: 9876543210
    """
    res = extract_structured_document(sample_text)
    assert res["fields"]["aadhaar_number"]["value"] == "5678 1234 9876"
    assert res["fields"]["aadhaar_number"]["status"] == "supported"
    assert res["patient"]["aadhaar_number"] == "5678 1234 9876"
    assert res["flat_extracted"]["aadhaar_number"] == "5678 1234 9876"

    # Test invalid / malformed Aadhaar
    bad_text = """
    Full Name: Ananya Sen
    Aadhaar: 12345
    Mobile: 9876543210
    """
    res2 = extract_structured_document(bad_text)
    assert res2["fields"]["aadhaar_number"]["status"] == "invalid"
    assert res2["flat_extracted"]["aadhaar_number"] == ""


def test_baseline_vitals_extraction_and_bmi_derivation():
    clinical_text = """
    REHABILITATION INTAKE RECORD
    Full Name: Devendra Verma
    Mobile: 9910853064
    Age: 52
    Gender: Male

    Baseline Intake Vitals (Clinical Triage):
    Blood Pressure: 130/85 mmHg
    Pulse Rate: 76 bpm
    Oxygen Saturation: 99% on room air
    Temperature: 37.0 °C
    Respiratory Rate: 16 breaths/min
    Height: 1.72 m
    Weight: 75.0 kg
    Vitals recorded on: 26-11-2026

    Chief Complaint: Severe lower back pain radiating to left leg for 3 weeks
    Consultation Fee: ₹500
    Payment Mode: UPI
    UTR: 432109876543
    """
    res = extract_structured_document(clinical_text)
    f = res["fields"]
    v = res["vitals"]

    # Vitals values
    assert f["bp"]["value"] == "130/85"
    assert f["bp_systolic"]["value"] == 130
    assert f["bp_diastolic"]["value"] == 85
    assert f["pulse"]["value"] == 76
    assert f["spo2"]["value"] == 99
    # 37.0 C must be converted to 98.6 F
    assert f["temperature"]["value"] == "98.6"
    assert f["respiratory_rate"]["value"] == 16
    # 1.72 m must be converted to 172 cm
    assert f["height"]["value"] == 172
    assert f["weight"]["value"] == 75.0
    # BMI: 75 / (1.72 * 1.72) = 25.4 (Overweight)
    assert "25.4" in f["bmi"]["value"]
    assert "Overweight" in f["bmi"]["value"]
    assert f["vitals_date"]["value"] == "2026-11-26"

    # Structured sections
    assert v["bp"] == "130/85"
    assert v["temperature"] == "98.6"
    assert v["height"] == 172
    assert v["weight"] == 75.0
    assert "25.4" in v["bmi"]

    # Billing section
    b = res["billing"]
    assert b["registration_fee"] == 500
    assert b["payment_mode"] == "UPI"
    assert b["payment_reference"] == "432109876543"
    assert b["payment_status"] == "Paid"


def test_structured_response_sections_completeness():
    text = """
    Patient: Sangeetha Nair
    Age: 38
    Sex: Female
    Phone: 9849012345
    Caregiver / Guardian: Mohan Nair
    Relationship: Spouse
    Caregiver Phone: 9849054321
    Referring Doctor: Dr. K. S. Murthy
    Hospital: Apollo Health City
    Chief Complaint: Cervical radiculopathy with neck stiffness
    """
    res = extract_structured_document(text)
    assert "patient" in res
    assert "caregiver" in res
    assert "referral" in res
    assert "clinical" in res
    assert "vitals" in res
    assert "billing" in res

    assert res["patient"]["name"] == "Sangeetha Nair"
    assert res["caregiver"]["guardian"] == "Mohan Nair"
    assert res["caregiver"]["relationship"] == "Spouse"
    assert res["referral"]["referring_doctor"] == "Dr. K. S. Murthy"
    assert res["referral"]["referral_center"] == "Apollo Health City"
    assert "Cervical radiculopathy" in res["clinical"]["chief_complaint"]


def test_hospai_demo_patient_test_02_pdf_extraction():
    # Tests the multi-line layout with parenthesized units and numbered section headers
    demo_pdf_path = os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(__file__))), "test_kavya.pdf")
    if not os.path.exists(demo_pdf_path):
        return
    with open(demo_pdf_path, "rb") as f:
        file_bytes = f.read()

    text = extract_text_from_pdf(file_bytes)
    assert len(text.strip()) > 0
    res = extract_structured_document(text)

    # Patient Details
    assert res["patient"]["name"] == "Kavya Demo Reddy"
    assert res["patient"]["aadhaar_number"] == "4827 1936 5208"
    assert res["patient"]["age"] == 38
    assert res["patient"]["gender"] == "Female"
    assert res["patient"]["phone"] == "7864932051"
    assert res["patient"]["blood_group"] == "O+"
    assert res["patient"]["address"] == "24 Sample Lane, Demo Colony"
    assert res["patient"]["city"] == "Hyderabad"

    # Caregiver & Referral
    assert res["caregiver"]["guardian"] == "Arun Demo Reddy"
    assert res["caregiver"]["relationship"] == "Spouse"
    assert res["caregiver"]["caregiver_phone"] == "8692751043"
    assert res["referral"]["referring_doctor"] == "Dr. Nila Demo"
    assert res["referral"]["referral_center"] == "Sample Orthopedic Clinic"

    # Clinical
    assert "Lower back pain for 4 weeks" in res["clinical"]["chief_complaint"]

    # Baseline Vitals
    v = res["vitals"]
    assert v["bp"] == "118/76"
    assert v["pulse"] == 74
    assert v["spo2"] == 98
    assert v["temperature"] == "98.4"
    assert v["respiratory_rate"] == 16
    assert v["height"] == 165
    assert v["weight"] == 64.0
    assert "23.5" in v["bmi"]

    # Billing
    b = res["billing"]
    assert b["consultation_fee"] == 500
    assert b["payment_mode"] == "Cash"
    assert b["payment_status"] == "Paid"




def test_sample_rehab_patient_registration_pdf():
    pdf_path = os.path.join(os.path.dirname(__file__), "fixtures", "Sample_Rehab_Patient_Registration.pdf")
    assert os.path.exists(pdf_path), f"File not found: {pdf_path}"
    with open(pdf_path, "rb") as f:
        file_bytes = f.read()

    text = extract_text_from_pdf(file_bytes)
    assert len(text.strip()) > 0

    res = extract_structured_document(text)
    f = res["fields"]

    # Demographics
    assert f["name"]["value"] == "Kavya Reddy"
    assert f["age"]["value"] == 42
    assert f["sex"]["value"] == "Female"
    assert f["blood_group"]["value"] == "B+"
    assert f["address"]["value"] == "Flat 302, Example Residency, Kondapur"
    assert f["city"]["value"] == "Hyderabad"

    # Caregiver & Referral
    assert f["guardian"]["value"] == "Nikhil Reddy"
    assert f["relationship"]["value"] == "Spouse"
    assert f["caregiver_phone"]["value"] == "0000000242"
    assert f["use_caregiver_as_emergency"]["value"] is True
    assert f["referral_source"]["value"] == "Doctor referral"
    assert f["referring_doctor"]["value"] == "Dr. Sahana Varma, Orthopaedics"
    assert f["referral_center"]["value"] == "Example Orthopaedic Clinic"

    # Complaints & Preferences
    assert "Left shoulder pain for four weeks" in f["concern"]["value"]
    assert "difficulty dressing" in f["concern"]["value"]
    assert f["preferred_date"]["value"] == "2026-11-14"
    assert f["preferred_time"]["value"] == "Morning"
    assert "Priya Menon" in f["preferred_therapist"]["value"]
    assert f["treatment_consent"]["value"] is True
    assert f["privacy_consent"]["value"] is True


def test_aadhaar_extraction_and_validation():
    sample_text = """
    Patient Details:
    Full Name: Rajesh Goud
    Aadhaar Number: 5678 1234 9876
    Age: 45
    Gender: Male
    Mobile: 9876543210
    """
    res = extract_structured_document(sample_text)
    assert res["fields"]["aadhaar_number"]["value"] == "5678 1234 9876"
    assert res["fields"]["aadhaar_number"]["status"] == "supported"
    assert res["patient"]["aadhaar_number"] == "5678 1234 9876"
    assert res["flat_extracted"]["aadhaar_number"] == "5678 1234 9876"

    # Test invalid / malformed Aadhaar
    bad_text = """
    Full Name: Ananya Sen
    Aadhaar: 12345
    Mobile: 9876543210
    """
    res2 = extract_structured_document(bad_text)
    assert res2["fields"]["aadhaar_number"]["status"] == "invalid"
    assert res2["flat_extracted"]["aadhaar_number"] == ""


def test_baseline_vitals_extraction_and_bmi_derivation():
    clinical_text = """
    REHABILITATION INTAKE RECORD
    Full Name: Devendra Verma
    Mobile: 9910853064
    Age: 52
    Gender: Male

    Baseline Intake Vitals (Clinical Triage):
    Blood Pressure: 130/85 mmHg
    Pulse Rate: 76 bpm
    Oxygen Saturation: 99% on room air
    Temperature: 37.0 °C
    Respiratory Rate: 16 breaths/min
    Height: 1.72 m
    Weight: 75.0 kg
    Vitals recorded on: 26-11-2026

    Chief Complaint: Severe lower back pain radiating to left leg for 3 weeks
    Consultation Fee: ₹500
    Payment Mode: UPI
    UTR: 432109876543
    """
    res = extract_structured_document(clinical_text)
    f = res["fields"]
    v = res["vitals"]

    # Vitals values
    assert f["bp"]["value"] == "130/85"
    assert f["bp_systolic"]["value"] == 130
    assert f["bp_diastolic"]["value"] == 85
    assert f["pulse"]["value"] == 76
    assert f["spo2"]["value"] == 99
    # 37.0 C must be converted to 98.6 F
    assert f["temperature"]["value"] == "98.6"
    assert f["respiratory_rate"]["value"] == 16
    # 1.72 m must be converted to 172 cm
    assert f["height"]["value"] == 172
    assert f["weight"]["value"] == 75.0
    # BMI: 75 / (1.72 * 1.72) = 25.4 (Overweight)
    assert "25.4" in f["bmi"]["value"]
    assert "Overweight" in f["bmi"]["value"]
    assert f["vitals_date"]["value"] == "2026-11-26"

    # Structured sections
    assert v["bp"] == "130/85"
    assert v["temperature"] == "98.6"
    assert v["height"] == 172
    assert v["weight"] == 75.0
    assert "25.4" in v["bmi"]

    # Billing section
    b = res["billing"]
    assert b["registration_fee"] == 500
    assert b["payment_mode"] == "UPI"
    assert b["payment_reference"] == "432109876543"
    assert b["payment_status"] == "Paid"


def test_structured_response_sections_completeness():
    text = """
    Patient: Sangeetha Nair
    Age: 38
    Sex: Female
    Phone: 9849012345
    Caregiver / Guardian: Mohan Nair
    Relationship: Spouse
    Caregiver Phone: 9849054321
    Referring Doctor: Dr. K. S. Murthy
    Hospital: Apollo Health City
    Chief Complaint: Cervical radiculopathy with neck stiffness
    """
    res = extract_structured_document(text)
    assert "patient" in res
    assert "caregiver" in res
    assert "referral" in res
    assert "clinical" in res
    assert "vitals" in res
    assert "billing" in res

    assert res["patient"]["name"] == "Sangeetha Nair"
    assert res["caregiver"]["guardian"] == "Mohan Nair"
    assert res["caregiver"]["relationship"] == "Spouse"
    assert res["referral"]["referring_doctor"] == "Dr. K. S. Murthy"
    assert res["referral"]["referral_center"] == "Apollo Health City"
    assert "Cervical radiculopathy" in res["clinical"]["chief_complaint"]


def test_hospai_demo_patient_test_02_pdf_extraction():
    # Tests the multi-line layout with parenthesized units and numbered section headers
    demo_pdf_path = os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(__file__))), "test_kavya.pdf")
    if not os.path.exists(demo_pdf_path):
        return
    with open(demo_pdf_path, "rb") as f:
        file_bytes = f.read()

    text = extract_text_from_pdf(file_bytes)
    assert len(text.strip()) > 0
    res = extract_structured_document(text)

    # Patient Details
    assert res["patient"]["name"] == "Kavya Demo Reddy"
    assert res["patient"]["aadhaar_number"] == "4827 1936 5208"
    assert res["patient"]["age"] == 38
    assert res["patient"]["gender"] == "Female"
    assert res["patient"]["phone"] == "7864932051"
    assert res["patient"]["blood_group"] == "O+"
    assert res["patient"]["address"] == "24 Sample Lane, Demo Colony"
    assert res["patient"]["city"] == "Hyderabad"

    # Caregiver & Referral
    assert res["caregiver"]["guardian"] == "Arun Demo Reddy"
    assert res["caregiver"]["relationship"] == "Spouse"
    assert res["caregiver"]["caregiver_phone"] == "8692751043"
    assert res["referral"]["referring_doctor"] == "Dr. Nila Demo"
    assert res["referral"]["referral_center"] == "Sample Orthopedic Clinic"

    # Clinical
    assert "Lower back pain for 4 weeks" in res["clinical"]["chief_complaint"]

    # Baseline Vitals
    v = res["vitals"]
    assert v["bp"] == "118/76"
    assert v["pulse"] == 74
    assert v["spo2"] == 98
    assert v["temperature"] == "98.4"
    assert v["respiratory_rate"] == 16
    assert v["height"] == 165
    assert v["weight"] == 64.0
    assert "23.5" in v["bmi"]

    # Billing
    b = res["billing"]
    assert b["consultation_fee"] == 500
    assert b["payment_mode"] == "Cash"
    assert b["payment_status"] == "Paid"






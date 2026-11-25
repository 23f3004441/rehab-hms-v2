import sys
import requests

try:
    resp = requests.post("http://localhost:8000/api/auth/login", json={"username": "admin", "password": "admin123"})
    if resp.status_code != 200:
        print("Login failed:", resp.status_code, resp.text)
        sys.exit(1)
    cookies = resp.cookies
    user = resp.json().get("user")
    print(f"Logged in successfully as {user['name']} ({user['role']})")
    
    st_resp = requests.get("http://localhost:8000/api/state", cookies=cookies)
    if st_resp.status_code != 200:
        print("Failed to get state:", st_resp.status_code, st_resp.text)
        sys.exit(1)
    st = st_resp.json()
    cd = st.get("clinicalDashboard", {})
    print("\nClinical Dashboard Stats:")
    for k, v in cd.items():
        print(f"  {k}: {v}")
    print("\nTotal Patients:", len(st.get("patients", [])))
    print("Total Episodes:", len(st.get("episodes", [])))
    print("Total Appointments:", len(st.get("appointments", [])))
    print("Total Care Plans (plans):", len(st.get("plans", [])))
except Exception as e:
    import traceback
    traceback.print_exc()
    sys.exit(1)

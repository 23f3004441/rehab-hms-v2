"""HRMS Domain Services: Employees, Attendance, Leave, Shifts, Payroll, Performance & Training."""
from datetime import datetime, date, timedelta
from zoneinfo import ZoneInfo
from fastapi import HTTPException
from sqlalchemy import select
from .models import (
    User, RoleDefinition,
    HrmsEmployee, HrmsAttendance, HrmsLeaveRequest,
    HrmsShift, HrmsPayroll, HrmsPerformance, HrmsTraining,
)

HRMS_ACTIONS = {
    'hrmsEmployeeCreate', 'hrmsEmployeeUpdate', 'hrmsEmployeeStatus', 'hrmsEmployeeDocument',
    'hrmsAttendanceMark', 'hrmsAttendanceCheckIn', 'hrmsAttendanceCheckOut',
    'hrmsLeaveRequest', 'hrmsLeaveReview',
    'hrmsShiftCreate', 'hrmsShiftUpdate', 'hrmsShiftDelete',
    'hrmsPayrollGenerate', 'hrmsPayrollUpdate', 'hrmsPayrollProcess',
    'hrmsPerformanceCreate', 'hrmsPerformanceUpdate',
    'hrmsTrainingCreate', 'hrmsTrainingUpdate',
}

_DEPT_FOR_ROLE = {
    'admin': 'Administration',
    'clinical_lead': 'Clinical Care',
    'therapist': 'Rehabilitation',
    'nurse': 'Nursing',
    'reception': 'Administration',
    'accounts': 'Accounts & Billing',
}

_DESIG_FOR_ROLE = {
    'admin': 'System Administrator',
    'clinical_lead': 'Doctor / Clinical Lead',
    'therapist': 'Physiotherapist',
    'nurse': 'Staff Nurse',
    'reception': 'Front Desk Executive',
    'accounts': 'Accounts & Billing Officer',
}


def _today_str() -> str:
    return datetime.now(ZoneInfo('Asia/Kolkata')).date().isoformat()


def _now_dt() -> datetime:
    return datetime.now(ZoneInfo('Asia/Kolkata'))


def _now_hhmm() -> str:
    return _now_dt().strftime('%H:%M')


def _require(ok: bool, message: str, status: int = 409):
    if not ok:
        raise HTTPException(status, message)


def _calc_work_minutes(in_time: str, out_time: str) -> int:
    if not in_time or not out_time or ':' not in in_time or ':' not in out_time:
        return 0
    try:
        ih, im = map(int, in_time.strip()[:5].split(':'))
        oh, om = map(int, out_time.strip()[:5].split(':'))
        t1 = ih * 60 + im
        t2 = oh * 60 + om
        if t2 < t1:
            t2 += 24 * 60
        return max(0, min(24 * 60, t2 - t1))
    except Exception:
        return 0


def _role_perms(db, actor: User) -> dict:
    rd = db.get(RoleDefinition, actor.role)
    return (rd.permissions or {}) if rd else {}


def is_hrms_manager(db, actor: User) -> bool:
    if actor.role in {'super_admin', 'admin', 'clinical_lead', 'hrms_manager'}:
        return True
    perms = _role_perms(db, actor).get('hrms') or {}
    return bool(perms.get('view') and (perms.get('edit') or perms.get('sign')))


def is_hrms_payroll(db, actor: User) -> bool:
    if actor.role in {'super_admin', 'admin', 'accounts', 'hrms_manager'}:
        return True
    all_p = _role_perms(db, actor)
    hrms_p = all_p.get('hrms') or {}
    bill_p = all_p.get('billing_payments') or {}
    return bool(hrms_p.get('sign') and bill_p.get('view'))


def _next_emp_code(db) -> str:
    existing = set(db.scalars(select(HrmsEmployee.emp_code)))
    idx = 1
    while f"EMP{idx:03d}" in existing:
        idx += 1
    return f"EMP{idx:03d}"


def sync_users_to_hrms_employees(db) -> None:
    """Idempotently creates linked HrmsEmployee records for existing hospital staff Users."""
    users = list(db.scalars(select(User)))
    linked_user_ids = {
        uid for uid in db.scalars(select(HrmsEmployee.user_id)) if uid is not None
    }
    today_s = _today_str()
    for u in users:
        if u.role in ('admin', 'super_admin'):
            continue
        if u.id in linked_user_ids:
            continue
        emp = HrmsEmployee(
            emp_code=_next_emp_code(db),
            user_id=u.id,
            name=u.name,
            email='',
            phone='',
            department=_DEPT_FOR_ROLE.get(u.role, 'Administration'),
            designation=_DESIG_FOR_ROLE.get(u.role, u.role.replace('_', ' ').title()),
            employment_type='Full-time',
            join_date=today_s,
            status='Active' if u.active else 'Inactive',
            weekly_off='Sunday',
            basic_salary=0,
            allowances=0,
            default_deductions=0,
            salary_components={'hra': 0, 'conveyance': 0, 'medical': 0, 'other_allowance': 0, 'deduction_items': []},
            documents=[],
            data={},
        )
        db.add(emp)
        db.flush()


def _shift_label_for(code: str, start_time: str, end_time: str, custom_label: str = '') -> str:
    if custom_label:
        return custom_label
    if code == 'A':
        return 'A (9 AM - 5 PM)'
    if code == 'B':
        return 'B (1 PM - 9 PM)'
    if code == 'C':
        return 'C (9 PM - 7 AM)'
    if code == 'Off':
        return 'Weekly Off'
    return f"{start_time} - {end_time}" if start_time and end_time else 'Custom Shift'


_SHIFT_PRESET_TIMES = {
    'A': ('09:00', '17:00'),
    'B': ('13:00', '21:00'),
    'C': ('21:00', '07:00'),
}


def _shift_times_for(code: str, start_time: str, end_time: str) -> tuple[str, str]:
    if code == 'Off':
        return '', ''
    def_st, def_et = _SHIFT_PRESET_TIMES.get(code, ('09:00', '17:00'))
    return (start_time or def_st), (end_time or def_et)


def _normalize_shift_code(code: str, start_time: str, end_time: str) -> str:
    if code == 'Off':
        return 'Off'
    for p_code, (p_st, p_et) in _SHIFT_PRESET_TIMES.items():
        if start_time == p_st and end_time == p_et:
            return p_code
    return 'Custom'


def _sync_leave_effects(db, lv: HrmsLeaveRequest, actor: User) -> None:
    """Propagates approved leave across Attendance, Duty Shifts & current Employee status."""
    s_dt = date.fromisoformat(lv.start_date)
    e_dt = date.fromisoformat(lv.end_date)
    cur = s_dt
    today_s = _today_str()
    while cur <= e_dt:
        d_str = cur.isoformat()
        att = db.scalar(
            select(HrmsAttendance).where(HrmsAttendance.employee_id == lv.employee_id, HrmsAttendance.date == d_str)
        )
        sh = db.scalar(
            select(HrmsShift).where(HrmsShift.employee_id == lv.employee_id, HrmsShift.date == d_str)
        )
        sh_name = sh.shift_label if sh else ''
        if att:
            att.status = 'On Leave'
            att.in_time = ''
            att.out_time = ''
            att.work_minutes = 0
            att.shift_name = sh_name
            att.notes = f"Approved {lv.leave_type}: {lv.reason}"[:500]
            att.marked_by = actor.id
        else:
            db.add(HrmsAttendance(
                employee_id=lv.employee_id,
                date=d_str,
                status='On Leave',
                shift_name=sh_name,
                in_time='',
                out_time='',
                work_minutes=0,
                notes=f"Approved {lv.leave_type}: {lv.reason}"[:500],
                marked_by=actor.id,
            ))
        if sh and sh.status == 'Scheduled':
            sh.status = 'On Leave'
            sh.notes = f"Leave adjustment ({lv.leave_type})"
        cur += timedelta(days=1)

    emp = db.get(HrmsEmployee, lv.employee_id)
    if emp and emp.status != 'Inactive' and lv.start_date <= today_s <= lv.end_date:
        emp.status = 'On Leave'


def _find_shift_label(db, emp_id: str, d_str: str) -> str:
    sh = db.scalar(select(HrmsShift).where(HrmsShift.employee_id == emp_id, HrmsShift.date == d_str))
    return sh.shift_label if sh else ''


def _calculate_payroll_row(db, emp: HrmsEmployee, month: str, working_days: int) -> dict:
    att_rows = list(db.scalars(
        select(HrmsAttendance).where(
            HrmsAttendance.employee_id == emp.id,
            HrmsAttendance.date.like(f"{month}-%"),
        )
    ))
    present_days = sum(1 for a in att_rows if a.status in ('Present', 'Late'))
    late_days = sum(1 for a in att_rows if a.status == 'Late')
    half_days = sum(1 for a in att_rows if a.status == 'Half Day')
    leave_days = sum(1 for a in att_rows if a.status == 'On Leave')
    absent_days = sum(1 for a in att_rows if a.status == 'Absent')

    # Unpaid Leave (Loss of Pay) dates in this month
    lop_leaves = list(db.scalars(
        select(HrmsLeaveRequest).where(
            HrmsLeaveRequest.employee_id == emp.id,
            HrmsLeaveRequest.status == 'Approved',
            HrmsLeaveRequest.leave_type == 'Loss of Pay',
        )
    ))
    lop_days = 0
    for lv in lop_leaves:
        try:
            s_dt = date.fromisoformat(lv.start_date)
            e_dt = date.fromisoformat(lv.end_date)
            c_dt = s_dt
            while c_dt <= e_dt:
                if c_dt.isoformat().startswith(month):
                    lop_days += 1
                c_dt += timedelta(days=1)
        except Exception:
            pass

    basic = int(emp.basic_salary or 0)
    allowances = int(emp.allowances or 0)
    gross = basic + allowances
    unpaid_days = absent_days + lop_days + (half_days * 0.5)
    att_deduction = int(round((gross / max(1, working_days)) * unpaid_days)) if (gross > 0 and unpaid_days > 0) else 0
    config_deduction = int(emp.default_deductions or 0)
    total_deductions = config_deduction + att_deduction
    net = max(0, gross - total_deductions)

    return {
        'working_days': working_days,
        'present_days': present_days + half_days,
        'leave_days': leave_days,
        'absent_days': absent_days,
        'late_days': late_days,
        'basic_salary': basic,
        'allowances': allowances,
        'gross_salary': gross,
        'attendance_deduction': att_deduction,
        'deductions': total_deductions,
        'net_salary': net,
        'components': {
            **(emp.salary_components or {}),
            'configured_deductions': config_deduction,
            'attendance_deduction': att_deduction,
            'unpaid_days': unpaid_days,
        },
    }


def apply_hrms_action(db, action: str, x, data: dict, actor: User):
    mgr = is_hrms_manager(db, actor)
    pay_priv = is_hrms_payroll(db, actor)

    if action == 'hrmsEmployeeCreate':
        _require(mgr, 'Only HR managers or administrators can create employees.', 403)
        if x.user_id:
            u = db.get(User, x.user_id)
            _require(u is not None, 'Linked user account not found.', 404)
            dup = db.scalar(select(HrmsEmployee.id).where(HrmsEmployee.user_id == x.user_id))
            _require(not dup, 'This user account is already linked to another employee record.', 409)
        emp = HrmsEmployee(
            emp_code=_next_emp_code(db),
            user_id=x.user_id or None,
            name=x.name,
            email=x.email or '',
            phone=x.phone or '',
            department=x.department,
            designation=x.designation,
            employment_type=x.employment_type,
            join_date=data['join_date'],
            status=x.status,
            weekly_off=x.weekly_off or 'Sunday',
            basic_salary=int(x.basic_salary or 0) if pay_priv else 0,
            allowances=int(x.allowances or 0) if pay_priv else 0,
            default_deductions=int(x.default_deductions or 0) if pay_priv else 0,
            salary_components=x.salary_components if pay_priv else {},
            documents=[],
            data={
                'address': x.address or '',
                'emergency_contact': x.emergency_contact or '',
                'qualifications': x.qualifications or '',
            },
        )
        return emp

    if action == 'hrmsEmployeeUpdate':
        _require(mgr or pay_priv, 'Not authorised to update employee records.', 403)
        emp = db.get(HrmsEmployee, x.employee_id)
        _require(emp is not None, 'Employee not found.', 404)
        if x.name is not None:
            emp.name = x.name
        if x.email is not None:
            emp.email = x.email
        if x.phone is not None:
            emp.phone = x.phone
        if x.department is not None:
            emp.department = x.department
        if x.designation is not None:
            emp.designation = x.designation
        if x.employment_type is not None:
            emp.employment_type = x.employment_type
        if x.join_date is not None:
            emp.join_date = data['join_date']
        if x.status is not None:
            emp.status = x.status
        if x.weekly_off is not None:
            emp.weekly_off = x.weekly_off
        if x.user_id is not None:
            if x.user_id == '':
                emp.user_id = None
            else:
                u = db.get(User, x.user_id)
                _require(u is not None, 'Linked user account not found.', 404)
                dup = db.scalar(select(HrmsEmployee.id).where(HrmsEmployee.user_id == x.user_id, HrmsEmployee.id != emp.id))
                _require(not dup, 'This user account is already linked to another employee.', 409)
                emp.user_id = x.user_id

        # Confidential salary structure changes require Payroll/Admin permission
        if any(v is not None for v in (x.basic_salary, x.allowances, x.default_deductions, x.salary_components)):
            _require(pay_priv, 'Only Accounts or Admin can modify salary structures.', 403)
            if x.basic_salary is not None:
                emp.basic_salary = int(x.basic_salary)
            if x.allowances is not None:
                emp.allowances = int(x.allowances)
            if x.default_deductions is not None:
                emp.default_deductions = int(x.default_deductions)
            if x.salary_components is not None:
                emp.salary_components = dict(x.salary_components)

        cur_data = dict(emp.data or {})
        if x.address is not None:
            cur_data['address'] = x.address
        if x.emergency_contact is not None:
            cur_data['emergency_contact'] = x.emergency_contact
        if x.qualifications is not None:
            cur_data['qualifications'] = x.qualifications
        emp.data = cur_data
        return emp

    if action == 'hrmsEmployeeStatus':
        _require(mgr, 'Only HR managers or administrators can change employee status.', 403)
        emp = db.get(HrmsEmployee, x.employee_id)
        _require(emp is not None, 'Employee not found.', 404)
        emp.status = x.status
        return emp

    if action == 'hrmsEmployeeDocument':
        _require(mgr, 'Only HR managers or administrators can manage employee documents.', 403)
        emp = db.get(HrmsEmployee, x.employee_id)
        _require(emp is not None, 'Employee not found.', 404)
        docs = list(emp.documents or [])
        if x.remove_doc_id:
            docs = [d for d in docs if d.get('id') != x.remove_doc_id]
        else:
            from .models import uid
            docs.append({
                'id': uid(),
                'name': x.doc_name,
                'doc_type': x.doc_type,
                'file_size': x.file_size,
                'content': x.content,
                'notes': x.notes,
                'uploaded_by': actor.name,
                'uploaded_at': _now_dt().isoformat(),
            })
        emp.documents = docs
        return emp

    if action == 'hrmsAttendanceMark':
        _require(mgr, 'Only HR managers or administrators can mark team attendance.', 403)
        emp = db.get(HrmsEmployee, x.employee_id)
        _require(emp is not None, 'Employee not found.', 404)
        d_str = data['date']
        att = db.scalar(select(HrmsAttendance).where(HrmsAttendance.employee_id == emp.id, HrmsAttendance.date == d_str))
        in_t = '' if x.status in ('Absent', 'On Leave') else (x.in_time or '')
        out_t = '' if x.status in ('Absent', 'On Leave') else (x.out_time or '')
        mins = _calc_work_minutes(in_t, out_t)
        sh_name = _find_shift_label(db, emp.id, d_str)
        if att:
            att.status = x.status
            att.in_time = in_t
            att.out_time = out_t
            att.work_minutes = mins
            att.shift_name = sh_name
            att.notes = x.notes or ''
            att.marked_by = actor.id
            return att
        return HrmsAttendance(
            employee_id=emp.id,
            date=d_str,
            status=x.status,
            shift_name=sh_name,
            in_time=in_t,
            out_time=out_t,
            work_minutes=mins,
            notes=x.notes or '',
            marked_by=actor.id,
        )

    if action == 'hrmsAttendanceCheckIn':
        emp = db.get(HrmsEmployee, x.employee_id)
        _require(emp is not None, 'Employee not found.', 404)
        _require(mgr or emp.user_id == actor.id, 'You can only check in for your own profile.', 403)
        _require(emp.status != 'Inactive', 'Inactive employees cannot check in.', 409)
        d_str = data.get('date') or _today_str()
        t_str = x.time_str or _now_hhmm()
        sh_name = _find_shift_label(db, emp.id, d_str)
        # Determine Late if scheduled shift start_time + 15m < check-in
        sh = db.scalar(select(HrmsShift).where(HrmsShift.employee_id == emp.id, HrmsShift.date == d_str))
        status = 'Present'
        if sh and sh.start_time:
            try:
                sh_m = int(sh.start_time.split(':')[0]) * 60 + int(sh.start_time.split(':')[1])
                in_m = int(t_str.split(':')[0]) * 60 + int(t_str.split(':')[1])
                if in_m > sh_m + 15:
                    status = 'Late'
            except Exception:
                pass
        att = db.scalar(select(HrmsAttendance).where(HrmsAttendance.employee_id == emp.id, HrmsAttendance.date == d_str))
        if att:
            att.in_time = t_str
            att.status = status
            att.shift_name = sh_name
            att.work_minutes = _calc_work_minutes(t_str, att.out_time)
            if x.notes:
                att.notes = x.notes
            att.marked_by = actor.id
            return att
        return HrmsAttendance(
            employee_id=emp.id,
            date=d_str,
            status=status,
            shift_name=sh_name,
            in_time=t_str,
            out_time='',
            work_minutes=0,
            notes=x.notes or '',
            marked_by=actor.id,
        )

    if action == 'hrmsAttendanceCheckOut':
        emp = db.get(HrmsEmployee, x.employee_id)
        _require(emp is not None, 'Employee not found.', 404)
        _require(mgr or emp.user_id == actor.id, 'You can only check out for your own profile.', 403)
        d_str = data.get('date') or _today_str()
        t_str = x.time_str or _now_hhmm()
        att = db.scalar(select(HrmsAttendance).where(HrmsAttendance.employee_id == emp.id, HrmsAttendance.date == d_str))
        _require(att is not None and bool(att.in_time), 'Check-in record not found for this date.', 409)
        att.out_time = t_str
        att.work_minutes = _calc_work_minutes(att.in_time, t_str)
        if x.notes:
            att.notes = x.notes
        att.marked_by = actor.id
        return att

    if action == 'hrmsLeaveRequest':
        emp = db.get(HrmsEmployee, x.employee_id)
        _require(emp is not None, 'Employee not found.', 404)
        _require(mgr or emp.user_id == actor.id, 'You can only submit leave requests for yourself.', 403)
        _require(emp.status != 'Inactive', 'Inactive employees cannot apply for leave.', 409)
        days = (x.end_date - x.start_date).days + 1
        return HrmsLeaveRequest(
            employee_id=emp.id,
            leave_type=x.leave_type,
            start_date=data['start_date'],
            end_date=data['end_date'],
            days=days,
            reason=x.reason,
            status='Pending',
            created_by=actor.id,
        )

    if action == 'hrmsLeaveReview':
        lv = db.get(HrmsLeaveRequest, x.leave_id)
        _require(lv is not None, 'Leave request not found.', 404)
        emp = db.get(HrmsEmployee, lv.employee_id)
        if x.status == 'Cancelled':
            _require(mgr or (emp and emp.user_id == actor.id), 'Not authorised to cancel this leave request.', 403)
            _require(lv.status == 'Pending', 'Only pending leave requests can be cancelled.', 409)
        else:
            _require(mgr, 'Only HR managers or administrators can approve or reject leave requests.', 403)
            _require(lv.status == 'Pending', 'Leave request has already been reviewed.', 409)
        lv.status = x.status
        lv.review_note = x.review_note or ''
        lv.reviewed_by = actor.id
        lv.reviewed_at = _now_dt()
        if x.status == 'Approved':
            _sync_leave_effects(db, lv, actor)
        return lv

    if action == 'hrmsShiftCreate':
        _require(mgr, 'Only HR managers or administrators can assign shifts.', 403)
        emp = db.get(HrmsEmployee, x.employee_id)
        _require(emp is not None, 'Employee not found.', 404)
        _require(emp.status != 'Inactive', 'Inactive employees cannot receive new shift assignments.', 409)

        s_dt = x.date
        e_dt = x.end_date or x.date
        _require(e_dt >= s_dt, 'End date cannot be earlier than start date.', 422)
        _require((e_dt - s_dt).days <= 31, 'Bulk shift assignment cannot exceed 31 days at once.', 422)

        st, et = _shift_times_for(x.shift_code, x.start_time, x.end_time)
        eff_code = _normalize_shift_code(x.shift_code, st, et)
        lbl = _shift_label_for(eff_code, st, et, x.shift_label)
        sh_status = 'Off' if eff_code == 'Off' else x.status

        # Check approved leaves on those dates
        approved_leaves = list(db.scalars(
            select(HrmsLeaveRequest).where(HrmsLeaveRequest.employee_id == emp.id, HrmsLeaveRequest.status == 'Approved')
        ))

        cur = s_dt
        last_entity = None
        while cur <= e_dt:
            d_str = cur.isoformat()
            on_leave = any(lv.start_date <= d_str <= lv.end_date for lv in approved_leaves)
            eff_status = 'On Leave' if (on_leave and sh_status == 'Scheduled') else sh_status
            if on_leave and s_dt == e_dt and x.status == 'Scheduled':
                raise HTTPException(409, f'{emp.name} has an approved leave on {d_str}. Adjust leave before assigning a shift.')

            existing = db.scalar(select(HrmsShift).where(HrmsShift.employee_id == emp.id, HrmsShift.date == d_str))
            if existing:
                existing.shift_code = eff_code
                existing.shift_label = lbl
                existing.start_time = st
                existing.end_time = et
                existing.department = emp.department
                existing.duty_area = x.duty_area or ''
                existing.status = eff_status
                existing.notes = x.notes or ''
                existing.assigned_by = actor.id
                last_entity = existing
            else:
                sh = HrmsShift(
                    employee_id=emp.id,
                    date=d_str,
                    shift_code=eff_code,
                    shift_label=lbl,
                    start_time=st,
                    end_time=et,
                    department=emp.department,
                    duty_area=x.duty_area or '',
                    status=eff_status,
                    notes=x.notes or '',
                    assigned_by=actor.id,
                )
                db.add(sh)
                db.flush()
                last_entity = sh
            cur += timedelta(days=1)
        return last_entity

    if action == 'hrmsShiftUpdate':
        _require(mgr, 'Only HR managers or administrators can update shifts.', 403)
        sh = db.get(HrmsShift, x.shift_id)
        _require(sh is not None, 'Shift assignment not found.', 404)
        req_code = x.shift_code if x.shift_code is not None else sh.shift_code
        req_st = x.start_time if x.start_time is not None else ('' if req_code == 'Off' else sh.start_time)
        req_et = x.end_time if x.end_time is not None else ('' if req_code == 'Off' else sh.end_time)
        st, et = _shift_times_for(req_code, req_st, req_et)
        sh.shift_code = _normalize_shift_code(req_code, st, et)
        sh.start_time = st
        sh.end_time = et
        if x.shift_label is not None or x.shift_code is not None or x.start_time is not None or x.end_time is not None:
            sh.shift_label = _shift_label_for(sh.shift_code, st, et, x.shift_label or '')
        if x.duty_area is not None:
            sh.duty_area = x.duty_area
        if x.status is not None:
            sh.status = x.status
        elif sh.shift_code == 'Off':
            sh.status = 'Off'
        if x.notes is not None:
            sh.notes = x.notes
        return sh

    if action == 'hrmsShiftDelete':
        _require(mgr, 'Only HR managers or administrators can remove shifts.', 403)
        sh = db.get(HrmsShift, x.shift_id)
        _require(sh is not None, 'Shift assignment not found.', 404)
        sid = sh.id
        db.delete(sh)
        db.flush()
        return None

    if action == 'hrmsPayrollGenerate':
        _require(pay_priv, 'Only Accounts or Administrators can generate payroll.', 403)
        if x.employee_id:
            emps = [db.get(HrmsEmployee, x.employee_id)]
            _require(emps[0] is not None, 'Employee not found.', 404)
        else:
            emps = [e for e in db.scalars(select(HrmsEmployee)) if e.status != 'Inactive']

        last_row = None
        for emp in emps:
            calc = _calculate_payroll_row(db, emp, x.month, x.working_days)
            existing = db.scalar(
                select(HrmsPayroll).where(HrmsPayroll.employee_id == emp.id, HrmsPayroll.month == x.month)
            )
            if existing:
                if existing.status == 'Processed' and not x.employee_id:
                    last_row = existing
                    continue
                _require(existing.status != 'Processed', 'Processed payroll cannot be overwritten.', 409)
                for k, v in calc.items():
                    setattr(existing, k, v)
                last_row = existing
            else:
                pr = HrmsPayroll(
                    employee_id=emp.id,
                    month=x.month,
                    status='Pending',
                    **calc,
                )
                db.add(pr)
                db.flush()
                last_row = pr
        return last_row

    if action == 'hrmsPayrollUpdate':
        _require(pay_priv, 'Only Accounts or Administrators can update payroll entries.', 403)
        pr = db.get(HrmsPayroll, x.payroll_id)
        _require(pr is not None, 'Payroll record not found.', 404)
        if pr.status == 'Processed' and x.status != 'Pending':
            _require(False, 'Processed payroll record is locked. Move to Pending before editing.', 409)
        if x.basic_salary is not None:
            pr.basic_salary = int(x.basic_salary)
        if x.allowances is not None:
            pr.allowances = int(x.allowances)
        if x.attendance_deduction is not None:
            pr.attendance_deduction = int(x.attendance_deduction)
        if x.deductions is not None:
            pr.deductions = int(x.deductions)
        if x.components is not None:
            pr.components = dict(x.components)
        if x.notes is not None:
            pr.notes = x.notes
        if x.status is not None:
            pr.status = x.status
            if x.status == 'Processed':
                pr.processed_by = actor.id
                pr.processed_at = _now_dt()
        pr.gross_salary = int(pr.basic_salary) + int(pr.allowances)
        pr.net_salary = max(0, pr.gross_salary - int(pr.deductions))
        return pr

    if action == 'hrmsPayrollProcess':
        _require(pay_priv, 'Only Accounts or Administrators can process payroll.', 403)
        if x.payroll_id:
            pr = db.get(HrmsPayroll, x.payroll_id)
            _require(pr is not None, 'Payroll record not found.', 404)
            pr.status = x.status
            if x.status == 'Processed':
                pr.processed_by = actor.id
                pr.processed_at = _now_dt()
            return pr
        _require(bool(x.month), 'Month is required for batch payroll processing.', 422)
        rows_m = list(db.scalars(select(HrmsPayroll).where(HrmsPayroll.month == x.month, HrmsPayroll.status == 'Pending')))
        last_pr = None
        for pr in rows_m:
            pr.status = x.status
            if x.status == 'Processed':
                pr.processed_by = actor.id
                pr.processed_at = _now_dt()
            last_pr = pr
        return last_pr

    if action == 'hrmsPerformanceCreate':
        _require(mgr, 'Only HR managers or administrators can create performance reviews.', 403)
        emp = db.get(HrmsEmployee, x.employee_id)
        _require(emp is not None, 'Employee not found.', 404)
        r_int = int(round(float(x.rating or 0.0) * 10))
        return HrmsPerformance(
            employee_id=emp.id,
            review_period=x.review_period,
            goal_title=x.goal_title or '',
            goal_status=x.goal_status,
            rating=r_int,
            status=x.status,
            outcome_band=x.outcome_band,
            goals=x.goals or [],
            feedback=x.feedback or '',
            appraisal_note=x.appraisal_note or '',
            reviewer_id=actor.id,
            reviewed_at=_now_dt() if x.status == 'Completed' else None,
        )

    if action == 'hrmsPerformanceUpdate':
        _require(mgr, 'Only HR managers or administrators can update performance reviews.', 403)
        pf = db.get(HrmsPerformance, x.perf_id)
        _require(pf is not None, 'Performance record not found.', 404)
        if x.review_period is not None:
            pf.review_period = x.review_period
        if x.goal_title is not None:
            pf.goal_title = x.goal_title
        if x.goal_status is not None:
            pf.goal_status = x.goal_status
        if x.rating is not None:
            pf.rating = int(round(float(x.rating) * 10))
        if x.status is not None:
            pf.status = x.status
            if x.status == 'Completed' and not pf.reviewed_at:
                pf.reviewed_at = _now_dt()
        if x.outcome_band is not None:
            pf.outcome_band = x.outcome_band
        if x.goals is not None:
            pf.goals = list(x.goals)
        if x.feedback is not None:
            pf.feedback = x.feedback
        if x.appraisal_note is not None:
            pf.appraisal_note = x.appraisal_note
        return pf

    if action == 'hrmsTrainingCreate':
        _require(mgr, 'Only HR managers or administrators can record training and certifications.', 403)
        emp = db.get(HrmsEmployee, x.employee_id)
        _require(emp is not None, 'Employee not found.', 404)
        return HrmsTraining(
            employee_id=emp.id,
            title=x.title,
            provider=x.provider or '',
            category=x.category,
            training_date=data['training_date'],
            expiry_date=data.get('expiry_date') or '',
            status=x.status,
            notes=x.notes or '',
            recorded_by=actor.id,
        )

    if action == 'hrmsTrainingUpdate':
        _require(mgr, 'Only HR managers or administrators can update training records.', 403)
        tr = db.get(HrmsTraining, x.training_id)
        _require(tr is not None, 'Training record not found.', 404)
        if x.status is not None:
            tr.status = x.status
        if x.expiry_date is not None:
            tr.expiry_date = data.get('expiry_date') or ''
        if x.notes is not None:
            tr.notes = x.notes
        return tr

    raise HTTPException(404, 'Unknown HRMS action.')


def _ser_row(obj) -> dict:
    res = {}
    for col in obj.__table__.columns:
        v = getattr(obj, col.name)
        res[col.name] = v.isoformat() if isinstance(v, datetime) else v
    return res


def hrms_state_payload(db, actor: User) -> dict:
    """Returns role-scoped HRMS state. Prevents salary/confidential leaks to unauthorised staff."""
    mgr = is_hrms_manager(db, actor)
    pay_priv = is_hrms_payroll(db, actor)

    all_emps = list(db.scalars(select(HrmsEmployee).order_by(HrmsEmployee.emp_code)))
    my_emp = next((e for e in all_emps if e.user_id == actor.id), None)
    my_emp_id = my_emp.id if my_emp else None

    emp_out = []
    for e in all_emps:
        d = _ser_row(e)
        is_self = (e.id == my_emp_id)
        # Salary details are confidential: visible only to Payroll/Admin or the employee themselves
        if not (pay_priv or is_self):
            d['basic_salary'] = None
            d['allowances'] = None
            d['default_deductions'] = None
            d['salary_components'] = {}
        if not (mgr or pay_priv or is_self):
            d['documents'] = []
            d['data'] = {}
        emp_out.append(d)

    # Attendance & Leave
    att_rows = list(db.scalars(select(HrmsAttendance)))
    lv_rows = list(db.scalars(select(HrmsLeaveRequest).order_by(HrmsLeaveRequest.created_at.desc())))
    if not mgr:
        att_rows = [a for a in att_rows if a.employee_id == my_emp_id]
        lv_rows = [l for l in lv_rows if l.employee_id == my_emp_id]

    # Shifts: visible to staff so everyone knows team duty roster; scoped edit in apply_hrms_action
    shift_rows = list(db.scalars(select(HrmsShift)))

    # Payroll: strictly confidential -> Admin/Accounts or own payslips only
    pr_rows = list(db.scalars(select(HrmsPayroll)))
    if not pay_priv:
        pr_rows = [p for p in pr_rows if p.employee_id == my_emp_id]

    # Performance & Training: managers see all; staff see only their own
    perf_rows = list(db.scalars(select(HrmsPerformance).order_by(HrmsPerformance.created_at.desc())))
    train_rows = list(db.scalars(select(HrmsTraining).order_by(HrmsTraining.training_date.desc())))
    if not mgr:
        perf_rows = [p for p in perf_rows if p.employee_id == my_emp_id]
        train_rows = [t for t in train_rows if t.employee_id == my_emp_id]

    return {
        'hrmsAccess': {
            'isManager': mgr,
            'isPayroll': pay_priv,
            'myEmployeeId': my_emp_id,
        },
        'hrmsEmployees': emp_out,
        'hrmsAttendance': [_ser_row(r) for r in att_rows],
        'hrmsLeaves': [_ser_row(r) for r in lv_rows],
        'hrmsShifts': [_ser_row(r) for r in shift_rows],
        'hrmsPayroll': [_ser_row(r) for r in pr_rows],
        'hrmsPerformance': [
            {**_ser_row(r), 'rating_float': round((r.rating or 0) / 10.0, 1)}
            for r in perf_rows
        ],
        'hrmsTraining': [_ser_row(r) for r in train_rows],
    }


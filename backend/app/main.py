import hashlib, json, os
from pathlib import Path
from datetime import timedelta
from fastapi import FastAPI, Request, Response, HTTPException
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from pydantic import ValidationError
from sqlalchemy import select, func, text
from sqlalchemy.exc import IntegrityError
from .database import make_engine, factory
from .models import User, LoginAttempt, LoginSession, Command, Audit, RoleDefinition, now
from .schemas import LoginInput, SCHEMAS, ROLES
from .security import identity, create_session, verify, digest, hasher
from .services import apply, state, lock_writes



ACTION_PERMISSIONS = {
    'patient': ('patient_management', 'create'),
    'patientUpdate': ('patient_management', 'edit'),
    'assessment': ('clinical_assessment', 'create'),
    'plan': ('care_planning', 'create'),
    'discharge': ('care_planning', 'sign'),
    'assignPatient': ('care_planning', 'create'),
    'unassignPatient': ('care_planning', 'create'),
    'book': ('scheduling', 'create'),
    'status': ('scheduling', 'edit'),
    'complete': ('therapy_sessions', 'create'),
    'signNote': ('therapy_sessions', 'sign'),
    'amendNote': ('therapy_sessions', 'sign'),
    'review': ('progress_outcomes', 'create'),
    'admit': ('nursing_ward_care', 'create'),
    'bedReady': ('nursing_ward_care', 'edit'),
    'assignWard': ('staff_security', 'edit'),
    'unassignWard': ('staff_security', 'edit'),
    'nursingObservation': ('nursing_ward_care', 'create'),
    'nursingTaskCreate': ('nursing_ward_care', 'create'),
    'nursingTaskComplete': ('nursing_ward_care', 'edit'),
    'shiftHandoverCreate': ('nursing_ward_care', 'create'),
    'shiftHandoverAck': ('nursing_ward_care', 'sign'),
    'pay': ('billing_payments', 'create'),
    'closeDay': ('billing_payments', 'create'),
    'settings': ('staff_security', 'edit'),
    'reopenDay': ('staff_security', 'edit'),
    'user': ('staff_security', 'create'),
    'userUpdate': ('staff_security', 'edit'),
    'userResetPassword': ('staff_security', 'edit'),
    'revokeSessions': ('staff_security', 'edit'),
    'roleCreate': ('staff_security', 'create'),
    'roleUpdate': ('staff_security', 'edit'),
}

def create_app(engine=None):
    engine = engine or make_engine()
    sessions = factory(engine)
    app = FastAPI(
        title='Restore Rehabilitation API',
        version='0.4.0',
        docs_url='/api/docs' if os.getenv('APP_ENV') != 'production' else None,
        redoc_url=None,
        openapi_url='/openapi.json' if os.getenv('APP_ENV') != 'production' else None
    )
    app.state.engine = engine
    app.state.sessions = sessions
    secure = os.getenv('APP_ENV', 'production') != 'development' and os.getenv('APP_ENV') != 'test'
    dummy_hash = hasher.hash('not-a-valid-password-for-any-account')

    @app.middleware('http')
    async def headers(request, call_next):
        response = await call_next(request)
        response.headers['X-Content-Type-Options'] = 'nosniff'
        response.headers['Referrer-Policy'] = 'same-origin'
        response.headers['X-Frame-Options'] = 'DENY'
        response.headers['Content-Security-Policy'] = "default-src 'self'; script-src 'self'; style-src 'self'; img-src 'self' data:; connect-src 'self'; frame-ancestors 'none'; base-uri 'self'; form-action 'self'"
        if request.url.path.startswith('/api') or request.url.path.endswith('.js') or request.url.path.endswith('.css') or request.url.path == '/':
            response.headers['Cache-Control'] = 'no-cache, no-store, must-revalidate, max-age=0'
            response.headers['Pragma'] = 'no-cache'
            response.headers['Expires'] = '0'
        return response

    @app.exception_handler(IntegrityError)
    async def conflict(request, exc):
        return JSONResponse({'detail': 'This operation conflicts with an existing record. Refresh and retry.'}, status_code=409)

    @app.get('/api/health')
    def health():
        with engine.connect() as conn:
            conn.execute(text('SELECT 1'))
        return {'status': 'ok'}

    @app.post('/api/auth/login')
    def login(body: LoginInput, request: Request, response: Response):
        ip = request.client.host if request.client else 'unknown'
        keys = [digest(ip), digest(ip + ':' + body.username.lower())]
        with sessions() as db, db.begin():
            lock_writes(db)
            cutoff = now() - timedelta(minutes=15)
            for i, key in enumerate(keys):
                count = db.scalar(select(func.count()).select_from(LoginAttempt).where(LoginAttempt.key == key, LoginAttempt.at > cutoff))
                if count >= (50 if i == 0 else 10):
                    raise HTTPException(429, 'Too many attempts. Try again later.')
            user = db.scalar(select(User).where(User.username == body.username.lower()))
            valid = verify(body.password, user.password_hash if user else dummy_hash)
            if not user or not user.active or not valid:
                for key in keys:
                    db.add(LoginAttempt(key=key))
                invalid = True
            else:
                invalid = False
                token, login_session = create_session(db, user)
                db.add(Audit(actor=user.id, action='login', entity_id=user.id))
        if invalid:
            raise HTTPException(401, 'Invalid username or password.')
        response.set_cookie('restore_session', token, httponly=True, secure=secure, samesite='strict', max_age=28800, path='/')
        return {
            'user': {
                'id': user.id,
                'username': user.username,
                'name': user.name,
                'role': user.role,
                'must_change_password': user.must_change_password
            },
            'csrf': login_session.csrf
        }

    @app.get('/api/auth/me')
    def me(request: Request):
        with sessions() as db:
            user, login_session = identity(db, request, allow_must_change_password=True)
            return {
                'user': {
                    'id': user.id,
                    'username': user.username,
                    'name': user.name,
                    'role': user.role,
                    'must_change_password': user.must_change_password
                },
                'csrf': login_session.csrf
            }

    @app.post('/api/auth/logout')
    def logout(request: Request, response: Response):
        with sessions() as db, db.begin():
            _, login_session = identity(db, request, True, allow_must_change_password=True)
            db.delete(login_session)
        response.delete_cookie('restore_session', path='/')
        return {'ok': True}

    @app.get('/api/state')
    def get_state(request: Request):
        with sessions() as db, db.begin():
            user, _ = identity(db, request)
            lock_writes(db)
            return state(db, user)

    @app.post('/api/actions/{action}')
    def command(action: str, body: dict, request: Request):
        if action not in SCHEMAS:
            raise HTTPException(404, 'Unknown action.')
        try:
            payload = SCHEMAS[action].model_validate(body)
        except ValidationError as exc:
            raise HTTPException(422, '; '.join('.'.join(map(str, e['loc'])) + ': ' + e['msg'] for e in exc.errors()))
        key = request.headers.get('Idempotency-Key', '')
        if not 16 <= len(key) <= 100:
            raise HTTPException(422, 'A valid Idempotency-Key is required.')

        # Strip password from idempotency digest for safety
        safe_dump = payload.model_dump(mode='json')
        for pw_field in ('password', 'new_password', 'current_password'):
            if pw_field in safe_dump:
                safe_dump[pw_field] = '***'
        fingerprint = hashlib.sha256((action + json.dumps(safe_dump, sort_keys=True)).encode()).hexdigest()

        with sessions() as db:
            allow_pw_only = action in {'firstLoginPassword', 'changePassword'}
            user, _ = identity(db, request, True, allow_must_change_password=allow_pw_only)
            has_perm = False
            if allow_pw_only:
                has_perm = True
            elif action in ROLES.get(user.role, set()):
                has_perm = True
            else:
                role_def = db.get(RoleDefinition, user.role)
                if role_def and role_def.permissions:
                    req = ACTION_PERMISSIONS.get(action)
                    if req:
                        mod, ptype = req
                        mperms = role_def.permissions.get(mod, {})
                        if mperms.get(ptype, False) and mperms.get('view', False):
                            has_perm = True

            # Clinical isolation: Admin alone NEVER has clinical signing authority
            if user.role == 'admin' and action in {'assessment', 'plan', 'complete', 'review', 'signNote', 'amendNote'}:
                has_perm = False

            if not has_perm:
                with sessions() as audit_db, audit_db.begin():
                    audit_db.add(Audit(actor=user.id, action='access_denied', entity_id=action))
                raise HTTPException(403, 'Your role cannot perform this action.')

        with sessions() as db, db.begin():
            allow_pw_only = action in {'firstLoginPassword', 'changePassword'}
            user, _ = identity(db, request, True, allow_must_change_password=allow_pw_only)
            lock_writes(db)
            prior = db.get(Command, key)
            if prior:
                if prior.actor != user.id or prior.digest != fingerprint:
                    raise HTTPException(409, 'Request key already used for another operation.')
                return prior.result
            result = apply(db, action, payload, user)
            db.add(Command(key=key, actor=user.id, digest=fingerprint, result=result))
        return result

    @app.get('/api/audit')
    def audit(request: Request):
        with sessions() as db:
            user, _ = identity(db, request)
            if user.role != 'admin':
                raise HTTPException(403, 'Administrator access required.')
            return [
                {'id': a.id, 'actor': a.actor, 'action': a.action, 'entity': a.entity_id, 'at': a.at.isoformat()}
                for a in db.scalars(select(Audit).order_by(Audit.at.desc()).limit(500))
            ]

    frontend = Path(__file__).resolve().parents[2] / 'frontend'
    if not frontend.exists():
        frontend = Path(__file__).resolve().parents[2].parent / 'frontend'
    app.mount('/assets', StaticFiles(directory=frontend), name='assets')

    @app.get('/')
    def index():
        return FileResponse(frontend / 'index.html')

    return app

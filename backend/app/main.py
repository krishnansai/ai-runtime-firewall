import time
from uuid import uuid4
from fastapi import FastAPI, Depends, HTTPException, Query, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse, HTMLResponse
from fastapi.security import HTTPBearer, HTTPAuthorizationCredentials
from sqlalchemy import select, text
from sqlalchemy.exc import SQLAlchemyError
from .db import Session, transaction
from .models import User, SessionToken, Agent, State, Policy, Decision, Approval, Event, Resource
from .schemas import Login, AgentInput, PolicyInput, DryRun, ActionRequest, Review, Mode
from .security import digest, issue_token, verify, DUMMY_HASH
from .service import decide, decision_json, audit
from .policy import evaluate

app = FastAPI(docs_url=None, redoc_url=None, title='AI Runtime Firewall — Mock Gateway', version='0.1.0', description='Private synthetic prototype. All execution targets are mock resources.')
app.state.session_factory = Session
bearer = HTTPBearer(auto_error=False)

def tx():
    return transaction(app.state.session_factory)

def credential(auth: HTTPAuthorizationCredentials | None = Depends(bearer)):
    if not auth or auth.scheme.lower() != 'bearer':
        raise HTTPException(401, 'Bearer credential required')
    return digest(auth.credentials)

def current_user(token=Depends(credential)):
    with app.state.session_factory() as db:
        session = db.get(SessionToken, token)
        if not session or session.expires_at <= time.time():
            raise HTTPException(401, 'Session missing or expired')
        user = db.get(User, session.username)
        if not user:
            raise HTTPException(401, 'User unavailable')
        return {'username': user.username, 'role': user.role}

def roles(*allowed):
    def check(user=Depends(current_user)):
        if user['role'] not in allowed:
            raise HTTPException(403, 'Role not permitted')
        return user
    return check

@app.middleware('http')
async def security_headers(request: Request, call_next):
    # A fixed cap avoids accepting accidental large payloads. Deployment proxy also caps bodies.
    length = request.headers.get('content-length')
    if length and (not length.isdigit() or int(length) > 65536):
        return JSONResponse(status_code=413, content={'detail': 'Request body too large'})
    correlation = str(uuid4())
    request.state.correlation_id = correlation
    response = await call_next(request)
    response.headers['X-Correlation-ID'] = correlation
    response.headers['X-Content-Type-Options'] = 'nosniff'
    response.headers['Cache-Control'] = 'no-store'
    return response

@app.exception_handler(RequestValidationError)
async def validation_error(request, exc):
    # Pydantic's default response echoes submitted values, potentially including secrets.
    return JSONResponse(status_code=422, content={'detail': [{'loc': e['loc'], 'type': e['type'], 'msg': e['msg']} for e in exc.errors()]})

@app.exception_handler(SQLAlchemyError)
async def database_error(request, exc):
    return JSONResponse(status_code=503, content={'detail': 'Storage unavailable; no execution committed'})

@app.get('/api/health')
def health():
    with app.state.session_factory() as db:
        db.execute(text('SELECT 1'))
        state = db.get(State, 1)
        if not state or not db.get(Policy, state.policy_version):
            raise HTTPException(503, 'Initialize database and seed policies')
    return {'status': 'ok', 'executor': 'mock-only'}

@app.post('/api/auth/login')
def login(body: Login):
    with tx() as db:
        user = db.get(User, body.username)
        valid = verify(user.password_hash if user else DUMMY_HASH, body.password)
        if not valid or not user:
            raise HTTPException(401, 'Invalid username or password')
        token = issue_token()
        db.add(SessionToken(digest=digest(token), username=user.username, expires_at=time.time() + 3600))
        audit(db, user.username, 'login', str(uuid4()), {'role': user.role})
        return {'token': token, 'role': user.role, 'username': user.username, 'expires_in': 3600}

@app.get('/api/auth/me')
def me(user=Depends(current_user)):
    return user

@app.post('/api/auth/logout')
def logout(token=Depends(credential), user=Depends(current_user)):
    with tx() as db:
        db.delete(db.get(SessionToken, token))
    return {'status': 'signed_out'}

@app.get('/api/agents')
def agents(user=Depends(current_user)):
    with app.state.session_factory() as db:
        return [{'id': a.id, 'environments': a.environments, 'actions': a.actions, 'resources': a.resources, 'active': a.active} for a in db.scalars(select(Agent))]

@app.post('/api/agents', status_code=201)
def register(body: AgentInput, user=Depends(roles('administrator'))):
    with tx() as db:
        if db.get(Agent, body.id):
            raise HTTPException(409, 'Agent already exists')
        token = issue_token()
        db.add(Agent(**body.model_dump(), credential_hash=digest(token)))
        audit(db, user['username'], 'agent_registered', str(uuid4()), {'agent_id': body.id})
        return {'id': body.id, 'credential': token, 'notice': 'Shown once; store securely'}

@app.delete('/api/agents/{agent_id}')
def revoke(agent_id: str, user=Depends(roles('administrator'))):
    with tx() as db:
        agent = db.get(Agent, agent_id)
        if not agent:
            raise HTTPException(404, 'Agent not found')
        agent.active = False
        audit(db, user['username'], 'agent_revoked', str(uuid4()), {'agent_id': agent_id})
    return {'active': False}

@app.get('/api/policies')
def policies(user=Depends(current_user)):
    with app.state.session_factory() as db:
        state = db.get(State, 1)
        return {'active_version': state.policy_version, 'mode': state.mode, 'versions': [{'version': p.version, 'rules': p.rules, 'created_by': p.created_by, 'created_at': p.created_at} for p in db.scalars(select(Policy).order_by(Policy.version.desc()))]}

@app.post('/api/policies')
def publish(body: PolicyInput, user=Depends(roles('administrator'))):
    with tx() as db:
        state = db.get(State, 1)
        if state.policy_version != body.base_version:
            raise HTTPException(409, 'Policy changed; reload before publishing')
        state.policy_version += 1
        db.add(Policy(version=state.policy_version, rules=[r.model_dump() for r in body.rules], created_by=user['username'], created_at=time.time()))
        # Invalidate even if a later change restores the same mode/rules.
        for a in db.scalars(select(Approval).where(Approval.status.in_(['pending', 'approved']))):
            a.status = 'invalidated'
        audit(db, user['username'], 'policy_published', str(uuid4()), {'version': state.policy_version})
        return {'version': state.policy_version}

@app.post('/api/policies/simulate')
def simulate(body: DryRun, user=Depends(current_user)):
    with app.state.session_factory() as db:
        state = db.get(State, 1)
        rules = [r.model_dump() for r in body.rules] if body.rules is not None else db.get(Policy, state.policy_version).rules
        outcome, reason = evaluate(body.request, rules)
        return {'outcome': outcome, 'reason': reason, 'dry_run': True, 'executed': False, 'policy_version': state.policy_version, 'scope_checked': False}

@app.put('/api/mode')
def set_mode(body: Mode, user=Depends(roles('administrator'))):
    with tx() as db:
        state = db.get(State, 1)
        if state.mode != body.mode:
            for a in db.scalars(select(Approval).where(Approval.status.in_(['pending', 'approved']))):
                a.status = 'invalidated'
        state.mode = body.mode
        audit(db, user['username'], 'mode_changed', str(uuid4()), {'mode': body.mode, 'environments': ['mock-dev', 'mock-prod']})
    return body.model_dump()

@app.post('/api/decisions')
def gateway(body: ActionRequest, token=Depends(credential)):
    with tx() as db:
        agent = db.scalar(select(Agent).where(Agent.credential_hash == token, Agent.active.is_(True)))
        if not agent:
            raise HTTPException(401, 'Agent credential missing or revoked')
        return decide(db, body, agent)

@app.get('/api/decisions')
def decisions(user=Depends(current_user), limit: int = Query(100, ge=1, le=500)):
    with app.state.session_factory() as db:
        return [decision_json(db, d) for d in db.scalars(select(Decision).order_by(Decision.created_at.desc()).limit(limit))]

@app.get('/api/approvals')
def approvals(user=Depends(current_user)):
    with app.state.session_factory() as db:
        rows = db.scalars(select(Approval).order_by(Approval.expires_at.desc()).limit(200))
        return [{'id': a.id, 'request_id': a.decision_id, 'policy_version': a.policy_version,
                 'status': 'expired' if a.expires_at <= time.time() and a.status in ('pending', 'approved') else a.status,
                 'expires_at': a.expires_at, 'reviewer': a.reviewer, 'request': db.get(Decision, a.decision_id).request} for a in rows]

@app.post('/api/approvals/{approval_id}/review')
def review(approval_id: str, body: Review, user=Depends(roles('reviewer', 'administrator'))):
    with tx() as db:
        a = db.get(Approval, approval_id)
        if not a:
            raise HTTPException(404, 'Approval not found')
        if a.status != 'pending' or a.expires_at <= time.time():
            raise HTTPException(409, 'Approval is no longer pending or has expired')
        if a.policy_version != db.get(State, 1).policy_version:
            raise HTTPException(409, 'Policy changed; submit a new request')
        a.status = 'approved' if body.approve else 'rejected'
        a.reviewer = user['username']
        audit(db, user['username'], 'approval_reviewed', a.decision_id, {'approval_id': a.id, 'status': a.status})
        return {'status': a.status, 'notice': 'Agent must resubmit the exact original request to execute'}

@app.get('/api/events')
def events(user=Depends(current_user), correlation_id: str | None = None, kind: str | None = None, before: int | None = None, limit: int = Query(100, ge=1, le=500)):
    with app.state.session_factory() as db:
        query = select(Event)
        if correlation_id:
            query = query.where(Event.correlation_id == correlation_id)
        if kind:
            query = query.where(Event.kind == kind)
        if before:
            query = query.where(Event.id < before)
        return [{'id': e.id, 'correlation_id': e.correlation_id, 'timestamp': e.timestamp, 'actor': e.actor, 'kind': e.kind, 'payload': e.payload} for e in db.scalars(query.order_by(Event.id.desc()).limit(limit))]

@app.get('/api/resources')
def resources(user=Depends(current_user)):
    with app.state.session_factory() as db:
        return [{'id': r.id, 'revision': r.revision, 'deleted': r.deleted, 'mock': True} for r in db.scalars(select(Resource))]

@app.get('/docs', include_in_schema=False, response_class=HTMLResponse)
def offline_api_docs():
    import html
    import json
    schema = app.openapi()
    endpoints = ''.join('<li><b>' + method.upper() + '</b> <code>' + html.escape(path) + '</code> — ' + html.escape(operation.get('summary', '')) + '</li>' for path, methods in schema['paths'].items() for method, operation in methods.items())
    return '<!doctype html><html lang="en"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>Runtime Firewall API</title><body><h1>Runtime Firewall API</h1><p>Local synthetic gateway. Bearer authentication required except login, health and schema. Human sessions and agent credentials are separate.</p><p><a href="/openapi.json">Download OpenAPI 3.1 schema</a></p><ul>' + endpoints + '</ul><details><summary>Complete request and response schema</summary><pre>' + html.escape(json.dumps(schema, indent=2)) + '</pre></details></body></html>'

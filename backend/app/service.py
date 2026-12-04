import hashlib
import json
import time
from uuid import uuid4
from fastapi import HTTPException
from sqlalchemy import select
from .models import State, Policy, Decision, Approval, Resource, Event
from .policy import evaluate

APPROVAL_TTL = 300

def audit(db, actor, kind, correlation, payload):
    # Callers pass only allowlisted metadata, never raw HTTP bodies or credentials.
    db.add(Event(actor=actor, kind=kind, correlation_id=correlation, timestamp=time.time(), payload=payload))
    db.flush()  # Audit failures prevent all mock writes; transaction rollback is mandatory.

def execute_mock(db, request):
    resource = db.get(Resource, request.resource)
    if not resource or resource.deleted:
        return {'mock': True, 'status': 'not_found'}
    if request.action == 'delete_resource':
        resource.deleted = True
    elif request.action in ('modify_resource', 'deploy_change'):
        resource.revision = request.revision
    return {'mock': True, 'status': 'ok', 'revision': resource.revision,
            'deleted': resource.deleted, 'value': '[REDACTED]' if request.action == 'access_secret' else resource.value}

def decision_json(db, d, deduplicated=False):
    a = db.scalar(select(Approval).where(Approval.decision_id == d.id))
    return {'request_id': d.id, 'agent_id': d.agent_id, 'outcome': d.outcome, 'reason': d.reason,
            'policy_version': d.policy_version, 'mode': d.mode, 'executed': d.executed,
            'result': d.result, 'approval_id': a.id if a else None, 'deduplicated': deduplicated,
            'latency_ms': d.latency_ms, 'request': d.request}

def decide(db, request, agent):
    start = time.perf_counter()
    body = request.model_dump(mode='json')
    fingerprint = hashlib.sha256(json.dumps(body, sort_keys=True, separators=(',', ':')).encode()).hexdigest()
    rid = str(request.request_id)
    if request.agent_id != agent.id:
        raise HTTPException(403, 'Agent identity mismatch')
    if (request.environment not in agent.environments or request.action not in agent.actions
        or request.resource not in agent.resources):
        audit(db, agent.id, 'scope_denied', rid, {'outcome': 'deny'})
        return {'request_id': rid, 'outcome': 'deny', 'reason': 'credential-scope', 'executed': False}
    state = db.get(State, 1)
    previous = db.get(Decision, rid)
    if previous:
        if previous.agent_id != agent.id or previous.fingerprint != fingerprint:
            raise HTTPException(409, 'Idempotency key bound to another exact request')
        if previous.executed or previous.outcome != 'approval_required':
            return decision_json(db, previous, True)
    elif abs(time.time() - request.timestamp.timestamp()) > 300:
        raise HTTPException(422, 'New request timestamp must be within five minutes')
    try:
        policy = db.get(Policy, state.policy_version)
        outcome, reason = evaluate(request, policy.rules)
    except Exception:
        outcome, reason = 'deny', 'policy-unavailable'
    if previous:
        approval = db.scalar(select(Approval).where(Approval.decision_id == rid))
        if (approval.policy_version != state.policy_version or previous.mode != state.mode):
            approval.status = 'invalidated'
            previous.outcome, previous.reason = 'deny', 'approval-context-changed'
        elif approval.expires_at <= time.time():
            approval.status = 'expired'
            previous.outcome, previous.reason = 'deny', 'approval-expired'
        elif outcome == 'deny':
            previous.outcome, previous.reason = outcome, reason
            approval.status = 'invalidated'
        elif approval.status == 'approved' and approval.fingerprint == fingerprint:
            audit(db, agent.id, 'execution_authorized', rid, {'policy_version': state.policy_version, 'approval_id': approval.id})
            previous.result = execute_mock(db, request)
            previous.executed = True
            previous.outcome, previous.reason = 'allow', 'reviewer-approved'
            approval.status = 'consumed'
        elif approval.status == 'invalidated':
            previous.outcome, previous.reason = 'deny', 'approval-context-changed'
        elif approval.status == 'rejected':
            previous.outcome, previous.reason = 'deny', 'reviewer-rejected'
        audit(db, agent.id, 'decision', rid, {'outcome': previous.outcome, 'reason': previous.reason, 'executed': previous.executed, 'mode': state.mode})
        previous.latency_ms = (time.perf_counter() - start) * 1000
        return decision_json(db, previous, not previous.executed)
    # A dependency failure is never bypassed by monitor mode.
    monitor = state.mode == 'monitor' and reason != 'policy-unavailable'
    d = Decision(id=rid, agent_id=agent.id, fingerprint=fingerprint, request=body,
                 outcome=('would_' + outcome if monitor and outcome != 'allow' else outcome),
                 reason=reason, policy_version=state.policy_version, mode=state.mode,
                 executed=False, created_at=time.time())
    db.add(d)
    audit(db, agent.id, 'decision', rid, {'outcome': d.outcome, 'reason': reason,
          'resource': request.resource, 'action': request.action, 'environment': request.environment,
          'policy_version': state.policy_version, 'mode': state.mode})
    if outcome == 'allow' or monitor:
        d.result = execute_mock(db, request)
        d.executed = True
        audit(db, agent.id, 'mock_executed', rid, {'outcome': d.outcome, 'mock': True})
    elif outcome == 'approval_required':
        db.add(Approval(id=str(uuid4()), decision_id=rid, fingerprint=fingerprint,
                        policy_version=state.policy_version, expires_at=time.time() + APPROVAL_TTL))
    db.flush()
    d.latency_ms = (time.perf_counter() - start) * 1000
    return decision_json(db, d)

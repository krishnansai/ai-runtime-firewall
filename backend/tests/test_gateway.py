import time
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
from uuid import uuid4
import pytest
from sqlalchemy import select, text
from sqlalchemy.exc import OperationalError, DBAPIError
from app import service
from app.models import Approval, Resource, Decision, Event, Agent
from app.seed import RULES

def body(action='read_resource', **kwargs):
    return dict(agent_id='demo-agent', action=action, environment='mock-prod', resource='mock://mock-prod/service/catalog', request_id=str(uuid4()), timestamp=datetime.now(timezone.utc).isoformat(), **kwargs)

def send(setup, payload):
    client, h, _ = setup
    return client.post('/api/decisions', json=payload, headers=h['agent'])

def test_allowed_read_and_blocked_delete(setup):
    assert send(setup, body()).json()['executed'] is True
    r = send(setup, body('delete_resource')).json()
    assert r['outcome'] == 'deny' and not r['executed']
    with setup[2]() as db:
        assert not db.get(Resource, 'mock://mock-prod/service/catalog').deleted

def test_exact_single_use_approval_and_reviewer_roles(setup):
    c, h, factory = setup
    payload = body('deploy_change', revision=7)
    first = send(setup, payload).json()
    assert first['outcome'] == 'approval_required'
    url = '/api/approvals/' + first['approval_id'] + '/review'
    assert c.post(url, json={'approve': True}, headers=h['viewer']).status_code == 403
    assert c.post(url, json={'approve': True}, headers=h['reviewer']).status_code == 200
    assert send(setup, {**payload, 'revision': 8}).status_code == 409
    result = send(setup, payload).json()
    assert result['executed'] and result['result']['revision'] == 7
    assert send(setup, payload).json()['deduplicated']
    assert c.post(url, json={'approve': True}, headers=h['reviewer']).status_code == 409
    with factory() as db:
        assert db.get(Approval, first['approval_id']).status == 'consumed'
        assert len(list(db.scalars(select(Event).where(Event.kind == 'execution_authorized')))) == 1

def test_expired_approval(setup):
    c, h, factory = setup
    payload = body('deploy_change')
    result = send(setup, payload).json()
    with factory.begin() as db:
        db.get(Approval, result['approval_id']).expires_at = time.time() - 1
    assert c.post('/api/approvals/' + result['approval_id'] + '/review', json={'approve': True}, headers=h['reviewer']).status_code == 409
    assert send(setup, payload).json()['reason'] == 'approval-expired'

@pytest.mark.parametrize('change', [{'action': 'shell'}, {'resource': 'mock://mock-prod/service/../catalog'}, {'environment': 'production'}, {'timestamp': '2000-01-01T00:00:00Z'}, {'secret': 'VERY-SECRET'}])
def test_malformed_requests(setup, change):
    r = send(setup, {**body(), **change})
    assert r.status_code == 422
    assert 'VERY-SECRET' not in r.text

def test_scope_and_identity(setup):
    assert send(setup, {**body(), 'agent_id': 'another-agent'}).status_code == 403
    assert send(setup, {**body(), 'resource': 'mock://mock-prod/service/other'}).json()['reason'] == 'credential-scope'
    assert setup[0].post('/api/decisions', json=body(), headers=setup[1]['administrator']).status_code == 401

def test_policy_outage_fails_closed_even_monitor(setup, monkeypatch):
    c, h, factory = setup
    c.put('/api/mode', json={'mode': 'monitor'}, headers=h['administrator'])
    def unavailable(*args):
        raise RuntimeError('synthetic policy outage')
    monkeypatch.setattr(service, 'evaluate', unavailable)
    result = send(setup, body('delete_resource')).json()
    assert result['reason'] == 'policy-unavailable' and not result['executed']
    events = c.get('/api/events', headers=h['viewer']).json()
    assert any(e['payload'].get('reason') == 'policy-unavailable' for e in events)
    with factory() as db:
        assert not db.get(Resource, 'mock://mock-prod/service/catalog').deleted

def test_audit_failure_rolls_back_execution(setup, monkeypatch):
    c, h, _ = setup
    c.post('/api/policies', json={'base_version': 1, 'rules': [{**RULES[0], 'actions': ['modify_resource']}]}, headers=h['administrator'])
    original = service.audit
    def fail_final(db, actor, kind, correlation, payload):
        if kind == 'mock_executed':
            raise OperationalError('synthetic audit outage', {}, Exception())
        original(db, actor, kind, correlation, payload)
    monkeypatch.setattr(service, 'audit', fail_final)
    payload = body('modify_resource', revision=99)
    assert send(setup, payload).status_code == 503
    with setup[2]() as db:
        assert db.get(Decision, payload['request_id']) is None
        assert db.get(Resource, payload['resource']).revision == 0

def test_policy_version_change_invalidates_approval(setup):
    c, h, _ = setup
    payload = body('deploy_change')
    first = send(setup, payload).json()
    c.post('/api/approvals/' + first['approval_id'] + '/review', json={'approve': True}, headers=h['reviewer'])
    assert c.post('/api/policies', json={'base_version': 1, 'rules': RULES}, headers=h['administrator']).status_code == 200
    assert c.post('/api/policies', json={'base_version': 1, 'rules': RULES}, headers=h['administrator']).status_code == 409
    assert send(setup, payload).json()['reason'] == 'approval-context-changed'

def test_monitor_and_dry_run(setup):
    c, h, factory = setup
    payload = body('delete_resource')
    result = c.post('/api/policies/simulate', json={'request': payload}, headers=h['viewer']).json()
    assert result['outcome'] == 'deny' and not result['executed']
    c.put('/api/mode', json={'mode': 'monitor'}, headers=h['administrator'])
    r = send(setup, payload).json()
    assert r['outcome'] == 'would_deny' and r['executed']
    with factory() as db:
        assert db.get(Resource, payload['resource']).deleted

def test_concurrent_duplicate_executes_once(setup):
    payload = body()
    with ThreadPoolExecutor(max_workers=4) as pool:
        results = list(pool.map(lambda _: send(setup, payload).json(), range(8)))
    assert sum(not r['deduplicated'] for r in results) == 1
    with setup[2]() as db:
        assert len(list(db.scalars(select(Event).where(Event.correlation_id == payload['request_id'], Event.kind == 'mock_executed')))) == 1

def test_append_only_audit_and_redaction(setup):
    c, h, factory = setup
    r = c.post('/api/policies', json={'base_version': 1, 'rules': [{**RULES[0], 'actions': ['access_secret']}]}, headers=h['administrator'])
    assert r.status_code == 200
    result = send(setup, body('access_secret')).json()
    assert result['result']['value'] == '[REDACTED]'
    for sql in ('DELETE FROM events', "UPDATE events SET actor='tampered'"):
        with pytest.raises(DBAPIError), factory.begin() as db:
            db.execute(text(sql))
    events = c.get('/api/events', headers=h['viewer']).text
    assert 'test-password-only' not in events and 'test-agent-token' not in events

def test_revoke_and_logout(setup):
    c, h, _ = setup
    assert c.delete('/api/agents/demo-agent', headers=h['viewer']).status_code == 403
    assert c.delete('/api/agents/demo-agent', headers=h['administrator']).status_code == 200
    assert send(setup, body()).status_code == 401
    assert c.post('/api/auth/logout', headers=h['viewer']).status_code == 200
    assert c.get('/api/events', headers=h['viewer']).status_code == 401

def test_rejected_and_mode_changed_approval(setup):
    c, h, _ = setup
    payload = body('deploy_change')
    first = send(setup, payload).json()
    c.post('/api/approvals/' + first['approval_id'] + '/review', json={'approve': False}, headers=h['reviewer'])
    assert send(setup, payload).json()['reason'] == 'reviewer-rejected'
    payload = body('deploy_change')
    first = send(setup, payload).json()
    c.post('/api/approvals/' + first['approval_id'] + '/review', json={'approve': True}, headers=h['reviewer'])
    c.put('/api/mode', json={'mode': 'monitor'}, headers=h['administrator'])
    c.put('/api/mode', json={'mode': 'enforce'}, headers=h['administrator'])
    assert not send(setup, payload).json()['executed']

def test_concurrent_approved_request_consumed_once(setup):
    c, h, factory = setup
    payload = body('deploy_change', revision=9)
    first = send(setup, payload).json()
    c.post('/api/approvals/' + first['approval_id'] + '/review', json={'approve': True}, headers=h['reviewer'])
    with ThreadPoolExecutor(max_workers=4) as pool:
        results = list(pool.map(lambda _: send(setup, payload).json(), range(8)))
    assert sum(not r['deduplicated'] for r in results) == 1
    with factory() as db:
        assert db.get(Approval, first['approval_id']).status == 'consumed'
        assert len(list(db.scalars(select(Event).where(Event.kind == 'execution_authorized')))) == 1

def test_monitor_never_overrides_credential_scope(setup):
    c, h, _ = setup
    c.put('/api/mode', json={'mode': 'monitor'}, headers=h['administrator'])
    result = send(setup, {**body(), 'resource': 'mock://mock-prod/service/out-of-scope'}).json()
    assert result['reason'] == 'credential-scope' and not result['executed']

def test_register_scoped_agent_and_session_expiry(setup):
    from app.models import SessionToken
    from app.security import digest
    c, h, factory = setup
    registration = {'id': 'scoped-agent', 'environments': ['mock-prod'], 'actions': ['read_resource'], 'resources': ['mock://mock-prod/service/catalog']}
    assert c.post('/api/agents', json=registration, headers=h['viewer']).status_code == 403
    created = c.post('/api/agents', json=registration, headers=h['administrator'])
    assert created.status_code == 201
    token = created.json()['credential']
    assert token not in c.get('/api/agents', headers=h['viewer']).text
    auth = {'Authorization': 'Bearer ' + token}
    assert c.post('/api/decisions', json={**body(), 'agent_id': 'scoped-agent'}, headers=auth).json()['executed']
    assert c.post('/api/decisions', json={**body('delete_resource'), 'agent_id': 'scoped-agent'}, headers=auth).json()['reason'] == 'credential-scope'
    with factory.begin() as db:
        db.get(SessionToken, digest(h['viewer']['Authorization'][7:])).expires_at = time.time() - 1
    assert c.get('/api/events', headers=h['viewer']).status_code == 401

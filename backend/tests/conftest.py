import time
import pytest
from alembic import command
from alembic.config import Config
from fastapi.testclient import TestClient
from sqlalchemy.orm import sessionmaker
from app.db import make_engine
from app.main import app
from app.models import User, Agent, State, Policy, Resource
from app.seed import RULES, ACTIONS, RESOURCES
from app.security import digest, password_hasher

@pytest.fixture
def setup(tmp_path, monkeypatch):
    url = 'sqlite:///' + str(tmp_path / 'test.db')
    monkeypatch.setenv('DATABASE_URL', url)
    command.upgrade(Config('backend/alembic.ini'), 'head')
    engine = make_engine(url)
    factory = sessionmaker(engine, expire_on_commit=False)
    app.state.session_factory = factory
    with factory.begin() as db:
        db.add(State(id=1, policy_version=1, mode='enforce'))
        db.add(Policy(version=1, rules=RULES, created_by='test', created_at=time.time()))
        for role in ('administrator', 'reviewer', 'viewer'):
            db.add(User(username=role, role=role, password_hash=password_hasher.hash('test-password-only')))
        db.add(Agent(id='demo-agent', credential_hash=digest('test-agent-token'), environments=['mock-dev', 'mock-prod'], actions=ACTIONS, resources=RESOURCES))
        for rid in RESOURCES:
            db.add(Resource(id=rid, revision=0, deleted=False))
    with TestClient(app) as client:
        headers = {}
        for role in ('administrator', 'reviewer', 'viewer'):
            response = client.post('/api/auth/login', json={'username': role, 'password': 'test-password-only'})
            assert response.status_code == 200
            headers[role] = {'Authorization': 'Bearer ' + response.json()['token']}
        headers['agent'] = {'Authorization': 'Bearer test-agent-token'}
        yield client, headers, factory
    engine.dispose()

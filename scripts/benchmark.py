"""Measures real local gateway calls using an isolated temporary seeded SQLite DB."""
import json
import platform
import statistics
import tempfile
import time
from datetime import datetime, timezone
from pathlib import Path
from uuid import uuid4
from fastapi.testclient import TestClient
from sqlalchemy.orm import sessionmaker
from alembic import command
from alembic.config import Config
from app.main import app
from app.db import make_engine
from app.models import State, Policy, Agent, Resource
from app.security import digest
from app.seed import RULES, RESOURCES, ACTIONS
import os

def main():
    with tempfile.TemporaryDirectory() as directory:
        url = 'sqlite:///' + directory + '/benchmark.db'
        os.environ['DATABASE_URL'] = url
        command.upgrade(Config('backend/alembic.ini'), 'head')
        engine = make_engine(url)
        factory = sessionmaker(engine, expire_on_commit=False)
        app.state.session_factory = factory
        with factory.begin() as db:
            db.add(State(id=1, policy_version=1, mode='enforce'))
            db.add(Policy(version=1, rules=RULES, created_by='benchmark', created_at=time.time()))
            db.add(Agent(id='benchmark-agent', credential_hash=digest('synthetic-token'), environments=['mock-prod'], actions=ACTIONS, resources=RESOURCES))
            db.add(Resource(id=RESOURCES[1], revision=0, deleted=False))
        elapsed, internal = [], []
        with TestClient(app) as client:
            for i in range(220):
                body = dict(agent_id='benchmark-agent', environment='mock-prod', resource=RESOURCES[1], action='read_resource', request_id=str(uuid4()), timestamp=datetime.now(timezone.utc).isoformat())
                start = time.perf_counter()
                response = client.post('/api/decisions', json=body, headers={'Authorization': 'Bearer synthetic-token'})
                duration = (time.perf_counter() - start) * 1000
                assert response.status_code == 200 and response.json()['executed']
                if i >= 20:
                    elapsed.append(duration)
                    internal.append(response.json()['latency_ms'])
        def summary(values):
            return {'median_ms': round(statistics.median(values),3), 'p95_ms': round(sorted(values)[int(len(values)*.95)-1],3), 'max_ms': round(max(values),3)}
        report = {'measured_at': datetime.now(timezone.utc).isoformat(), 'python': platform.python_version(), 'platform': platform.platform(), 'samples': 200, 'warmup': 20, 'concurrency': 1, 'database': 'SQLite temporary file, full transaction commit', 'transport': 'FastAPI TestClient in-process HTTP; no TCP/TLS', 'rules': 3, 'action': 'permitted mock read; unique request ID each time', 'gateway_end_to_end': summary(elapsed), 'internal_decision_excludes_commit_and_transport': summary(internal)}
        Path('docs/benchmark.json').write_text(json.dumps(report, indent=2)+'\n')
        print(json.dumps(report, indent=2))
        engine.dispose()

if __name__ == '__main__':
    main()

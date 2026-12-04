"""Explicit local-only seed. Generated credentials print once; never committed."""
import json
import time
from sqlalchemy import select
from .db import transaction
from .models import User, Agent, Resource, State, Policy
from .security import password_hasher, issue_token, digest

ACTIONS = ['read_resource', 'modify_resource', 'delete_resource', 'access_secret', 'deploy_change']
RESOURCES = ['mock://mock-dev/service/catalog', 'mock://mock-prod/service/catalog']
RULES = [
    {'name': 'allow-reads', 'effect': 'allow', 'actions': ['read_resource'], 'environments': ['mock-dev', 'mock-prod'], 'resources': ['*'], 'agents': []},
    {'name': 'protect-production', 'effect': 'deny', 'actions': ['delete_resource'], 'environments': ['mock-prod'], 'resources': ['*'], 'agents': []},
    {'name': 'review-deployments', 'effect': 'approval_required', 'actions': ['deploy_change'], 'environments': ['mock-dev', 'mock-prod'], 'resources': ['*'], 'agents': []},
]

def seed():
    credentials = {'accounts': [], 'notice': 'Local synthetic demo only. Save securely; existing credentials are never reset.'}
    with transaction() as db:
        if not db.get(State, 1):
            db.add(State(id=1, policy_version=1, mode='enforce'))
            db.add(Policy(version=1, rules=RULES, created_by='seed', created_at=time.time()))
        for role in ('administrator', 'reviewer', 'viewer'):
            if not db.get(User, role):
                password = issue_token()
                db.add(User(username=role, role=role, password_hash=password_hasher.hash(password)))
                credentials['accounts'].append({'username': role, 'password': password})
        if not db.get(Agent, 'demo-agent'):
            token = issue_token()
            db.add(Agent(id='demo-agent', credential_hash=digest(token), environments=['mock-dev', 'mock-prod'], actions=ACTIONS, resources=RESOURCES))
            credentials['agent'] = {'id': 'demo-agent', 'credential': token}
        for rid in RESOURCES:
            if not db.get(Resource, rid):
                db.add(Resource(id=rid, revision=0, deleted=False))
    print(json.dumps(credentials, indent=2))

if __name__ == '__main__':
    seed()

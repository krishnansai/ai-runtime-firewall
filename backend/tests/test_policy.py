from datetime import datetime, timezone
from uuid import uuid4
import pytest
from pydantic import ValidationError
from app.schemas import ActionRequest
from app.policy import evaluate
from app.seed import RULES

def req(**kwargs):
    return ActionRequest.model_validate(dict(agent_id='demo-agent', environment='mock-prod', resource='mock://mock-prod/service/catalog', action='read_resource', request_id=str(uuid4()), timestamp=datetime.now(timezone.utc).isoformat(), **kwargs))

def test_default_and_precedence():
    request = req()
    assert evaluate(request, [])[0] == 'deny'
    allow = RULES[0]
    deny = {**allow, 'effect': 'deny', 'name': 'deny'}
    approval = {**allow, 'effect': 'approval_required', 'name': 'review'}
    assert evaluate(request, [allow, approval])[0] == 'approval_required'
    assert evaluate(request, [allow, approval, deny])[0] == 'deny'
    assert evaluate(request, [deny, allow])[0] == 'deny'

@pytest.mark.parametrize('resource', ['mock://mock-prod/service/../catalog', 'https://example.com', 'mock://mock-prod/service/%63atalog', 'mock://MOCK-PROD/service/catalog'])
def test_canonical_resources(resource):
    data = req().model_dump()
    data['resource'] = resource
    with pytest.raises(ValidationError):
        ActionRequest.model_validate(data)

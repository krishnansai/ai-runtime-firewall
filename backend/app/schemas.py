import re
from datetime import datetime
from typing import Literal, Annotated
from uuid import UUID
from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

Action = Literal['read_resource', 'modify_resource', 'delete_resource', 'access_secret', 'deploy_change']
Environment = Literal['mock-dev', 'mock-prod']
Identifier = Annotated[str, Field(pattern=r'^[a-z][a-z0-9-]{0,47}$')]
RESOURCE = re.compile(r'^mock://(mock-dev|mock-prod)/[a-z][a-z0-9-]{0,47}/[a-z][a-z0-9-]{0,47}$')

def canonical(value):
    if not RESOURCE.fullmatch(value):
        raise ValueError('Expected canonical mock://mock-dev|mock-prod/type/name identifier')
    return value

class StrictModel(BaseModel):
    model_config = ConfigDict(extra='forbid')

class ActionRequest(StrictModel):
    agent_id: Identifier
    environment: Environment
    resource: str = Field(max_length=180)
    action: Action
    request_id: UUID
    timestamp: datetime
    # No free-form secrets or commands accepted. A revision number is the entire mock change.
    revision: int = Field(default=1, ge=1, le=1000000, strict=True)

    @field_validator('resource')
    @classmethod
    def valid_resource(cls, v):
        return canonical(v)

    @model_validator(mode='after')
    def consistent(self):
        if self.resource.split('/')[2] != self.environment:
            raise ValueError('Resource environment mismatch')
        if self.timestamp.tzinfo is None:
            raise ValueError('Timestamp must include timezone')
        return self

class Rule(StrictModel):
    name: Identifier
    effect: Literal['allow', 'deny', 'approval_required']
    actions: list[Action] = Field(min_length=1, max_length=5)
    environments: list[Environment] = Field(min_length=1, max_length=2)
    resources: list[str] = Field(default=['*'], min_length=1, max_length=50)
    agents: list[Identifier] = Field(default=[], max_length=50)

    @field_validator('resources')
    @classmethod
    def valid_resources(cls, values):
        for v in values:
            if v != '*':
                canonical(v)
        return values

class PolicyInput(StrictModel):
    base_version: int = Field(ge=1)
    rules: list[Rule] = Field(max_length=100)

class DryRun(StrictModel):
    request: ActionRequest
    rules: list[Rule] | None = Field(default=None, max_length=100)

class AgentInput(StrictModel):
    id: Identifier
    environments: list[Environment] = Field(min_length=1, max_length=2)
    actions: list[Action] = Field(min_length=1, max_length=5)
    resources: list[str] = Field(min_length=1, max_length=50)
    _resources = field_validator('resources')(Rule.valid_resources.__func__)

class Login(StrictModel):
    username: str = Field(min_length=1, max_length=64)
    password: str = Field(min_length=1, max_length=256)

class Review(StrictModel):
    approve: bool

class Mode(StrictModel):
    mode: Literal['enforce', 'monitor']

from .schemas import Rule

def evaluate(request, rules):
    matching = []
    for raw in rules:
        rule = Rule.model_validate(raw)
        if (request.action in rule.actions and request.environment in rule.environments
            and ('*' in rule.resources or request.resource in rule.resources)
            and (not rule.agents or request.agent_id in rule.agents)):
            matching.append(rule)
    for effect in ('deny', 'approval_required', 'allow'):
        for rule in matching:
            if rule.effect == effect:
                return effect, rule.name
    return 'deny', 'default-deny'

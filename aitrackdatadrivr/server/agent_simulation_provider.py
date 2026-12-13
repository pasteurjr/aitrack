"""Triagem por regras em simulação, baseada no incidente persistido."""

from dataclasses import replace

from .agent_decision_schema import SCHEMA_VERSION, canonical_decision
from .agent_dispatch import LOCAL_MODEL, LOCAL_PROVIDER
from .ai_provider import DecisionResult
from .ai_resilience import SafeHumanFallbackProvider


class SimulationRulesProvider:
    provider_code = LOCAL_PROVIDER

    def generate_decision(self, request):
        if review := request.context.get('crossing_review'):
            decision = {
                'schema_version': SCHEMA_VERSION, 'classification': 'insufficient_evidence',
                'confidence': 0.5,
                'summary': 'A evidência de cerca exige confirmação por contexto adicional.',
                'risk': {'level': 'medium', 'score': 50,
                         'rationale': 'GPS e velocidade isolados admitem erro e saída real.'},
                'evidence': [{'source': review['source_code'], 'type': 'geofence_crossing_review',
                              'ref': str(review['id']), 'summary': 'Cruzamento incerto persistido na fonte.'}],
                'proposed_actions': [],
                'human_review': {'required': True, 'reason': 'Revisão humana aguardando comprovação adicional.'},
            }
            canonical, digest = canonical_decision(decision)
            return DecisionResult(
                provider=LOCAL_PROVIDER, model=LOCAL_MODEL, provider_request_id=None,
                decision=decision, canonical_json=canonical, decision_sha256=digest,
                input_tokens=0, output_tokens=0, cost_usd=0,
            )
        incident = request.input
        snapshot = request.context.get('incident_snapshot') or {}
        severity = incident['severity']
        review = severity in {'high', 'critical'}
        source = incident['primary_source']
        event_type = incident['incident_type']
        summary = f'Incidente {event_type} de severidade {severity} recebido de {source}.'
        decision = {
            'schema_version': SCHEMA_VERSION,
            'classification': 'suspected_incident' if review else 'attention',
            'confidence': 0.5,
            'summary': summary,
            'risk': {
                'level': severity,
                'score': {'low': 25, 'medium': 50, 'high': 75, 'critical': 100}[severity],
                'rationale': 'A triagem por regras preserva a severidade persistida.',
            },
            'evidence': [{
                'source': source, 'type': 'incident',
                'ref': f"incident:{incident['incident_id']}", 'summary': summary,
            }],
            'proposed_actions': [{
                'type': 'notify_operator', 'priority': 'high' if review else 'normal',
                'rationale': 'Registrar a proposta de notificação na trilha da simulação.',
                'requires_approval': review,
            }],
            'human_review': {
                'required': review,
                'reason': 'Severidade exige triagem humana.' if review else
                          'A proposta permanece restrita à simulação.',
            },
        }
        if snapshot.get('source') in {'tracker', 'dirijabem'} and snapshot.get('source_record_id'):
            decision['evidence'].append({
                'source': snapshot['source'], 'type': 'telemetry',
                'ref': str(snapshot['source_record_id']),
                'summary': 'Registro de origem associado ao episódio persistido.',
            })
        canonical, digest = canonical_decision(decision)
        return DecisionResult(
            provider=LOCAL_PROVIDER, model=LOCAL_MODEL, provider_request_id=None,
            decision=decision, canonical_json=canonical, decision_sha256=digest,
            input_tokens=0, output_tokens=0, cost_usd=0,
        )


class SimulationFallbackProvider:
    def __init__(self, provider_code):
        self.provider_code = provider_code

    def generate_decision(self, request):
        result = SafeHumanFallbackProvider().generate_decision(request)
        return replace(
            result, fallback_used=True, fallback_reason='PROVIDER_DISABLED_IN_SIMULATION',
            primary_provider=self.provider_code,
        )

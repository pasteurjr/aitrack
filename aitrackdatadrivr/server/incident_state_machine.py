"""Regras determinísticas de ciclo de vida dos incidentes."""

from datetime import datetime
from typing import Dict, Optional


class InvalidTransition(ValueError):
    pass


HISTORICAL_RESOLUTION_CODE = 'late_telemetry'


TRANSITIONS = {
    ('new', 'triage'): 'triage',
    ('triage', 'start_service'): 'in_progress',
    ('triage', 'resolve'): 'resolved',
    ('in_progress', 'wait_response'): 'waiting_response',
    ('in_progress', 'escalate'): 'escalated',
    ('in_progress', 'resolve'): 'resolved',
    ('waiting_response', 'resume'): 'in_progress',
    ('waiting_response', 'escalate'): 'escalated',
    ('waiting_response', 'resolve'): 'resolved',
    ('escalated', 'resume'): 'in_progress',
    ('escalated', 'wait_response'): 'waiting_response',
    ('escalated', 'resolve'): 'resolved',
    ('resolved', 'close'): 'closed',
    ('resolved', 'reopen'): 'triage',
    ('closed', 'reopen'): 'triage',
}

COMMAND_LABELS = {
    'triage': 'Incidente encaminhado para triagem',
    'start_service': 'Atendimento iniciado',
    'wait_response': 'Incidente aguardando resposta',
    'escalate': 'Incidente escalado',
    'resume': 'Atendimento retomado',
    'resolve': 'Incidente resolvido',
    'close': 'Incidente encerrado',
    'reopen': 'Incidente reaberto para triagem',
    'takeover': 'Atendimento assumido por operador humano',
}

TRUE_POSITIVE_REASONS = {
    'confirmed_risk',
    'owner_confirmed',
    'operational_action_completed',
    'expected_event_validated',
    'other',
}
FALSE_POSITIVE_REASONS = {
    'sensor_noise',
    'gps_drift',
    'duplicate_signal',
    'expected_behavior',
    'incorrect_rule',
    'identity_mismatch',
    'test_data',
    'other',
}
FALSE_NEGATIVE_REASONS = {
    'detector_gap',
    'telemetry_gap',
    'delayed_data',
    'unsupported_scenario',
    'threshold_too_high',
    'identity_gap',
    'integration_failure',
    'other',
}


def plan_transition(
    incident: Dict,
    command: str,
    payload: Optional[Dict] = None,
    now: Optional[datetime] = None,
) -> Dict:
    if not isinstance(incident, dict) or not incident.get('status'):
        raise InvalidTransition('Incidente sem estado válido')
    if not isinstance(command, str) or not command.strip():
        raise InvalidTransition('Comando de transição é obrigatório')
    if payload is None:
        payload = {}
    if not isinstance(payload, dict):
        raise InvalidTransition('Dados da transição devem ser um objeto')

    command = command.strip()
    if incident.get('resolution_code') == HISTORICAL_RESOLUTION_CODE:
        raise InvalidTransition('Ocorrência histórica disponível para consulta')
    now = now or datetime.now()
    current_status = incident['status']
    target_status = current_status if command=='takeover' and current_status not in {'resolved','closed'} else TRANSITIONS.get((current_status, command))
    if target_status is None:
        raise InvalidTransition(
            f'Comando {command!r} não permitido para incidente em {current_status!r}'
        )

    updates = {'status': target_status}
    if command == 'triage':
        updates['triaged_at'] = now
    elif command in {'start_service','takeover'}:
        assigned_type = payload.get('assigned_type')
        assigned_to = str(payload.get('assigned_to') or '').strip()
        if assigned_type not in {'human', 'agent'} or not assigned_to:
            raise InvalidTransition('Iniciar atendimento exige responsável humano ou agente')
        if len(assigned_to) > 100:
            raise InvalidTransition('Responsável deve ter no máximo 100 caracteres')
        updates.update({
            'assigned_type': assigned_type,
            'assigned_to': assigned_to,
            'acknowledged_at': incident.get('acknowledged_at') or now,
        })
    elif command == 'wait_response':
        if payload.get('next_action_at') is None:
            raise InvalidTransition('Aguardar resposta exige next_action_at')
        updates['next_action_at'] = payload['next_action_at']
    elif command == 'resolve':
        resolution_code = str(payload.get('resolution_code') or '').strip()
        resolution_notes = str(payload.get('resolution_notes') or '').strip()
        if not resolution_code or len(resolution_notes) < 5:
            raise InvalidTransition('Resolver exige código e justificativa com pelo menos 5 caracteres')
        if resolution_code == HISTORICAL_RESOLUTION_CODE:
            raise InvalidTransition('Código reservado à ingestão de telemetria atrasada')
        if len(resolution_code) > 50:
            raise InvalidTransition('Código de resolução deve ter no máximo 50 caracteres')
        false_positive = bool(payload.get('false_positive', False))
        manual_miss = incident.get('detection_outcome') == 'false_negative'
        if manual_miss and (false_positive or resolution_code == 'false_positive'):
            raise InvalidTransition('Falso negativo registrado exige encerramento de atendimento')
        if false_positive and resolution_code != 'false_positive':
            raise InvalidTransition('Falso positivo exige resolution_code=false_positive')
        classification_reason = str(payload.get('classification_reason') or '').strip()
        valid_reasons = FALSE_POSITIVE_REASONS if false_positive else TRUE_POSITIVE_REASONS
        if classification_reason not in valid_reasons:
            raise InvalidTransition('Motivo de classificação inválido')
        updates.update({
            'resolution_code': resolution_code,
            'resolution_notes': resolution_notes,
            'resolved_at': now,
            'next_action_at': None,
        })
        # A resolução do atendimento mantém a origem da falha de detecção.
        if not manual_miss:
            updates.update({
                'false_positive': false_positive,
                'detection_outcome': 'false_positive' if false_positive else 'true_positive',
                'classification_reason': classification_reason,
                'classified_at': now,
            })
    elif command == 'close':
        if not incident.get('resolution_code'):
            raise InvalidTransition('Encerrar exige resolução registrada')
        updates['closed_at'] = now
        updates['next_action_at'] = None
    elif command == 'reopen':
        updates.update({
            'triaged_at': now,
            'resolved_at': None,
            'closed_at': None,
            'resolution_code': None,
            'resolution_notes': None,
            'false_positive': False,
        })

    summary = str(payload.get('summary') or COMMAND_LABELS[command]).strip()
    if not summary or len(summary) > 300:
        raise InvalidTransition('Resumo deve ter entre 1 e 300 caracteres')
    return {
        'command': command,
        'from_status': current_status,
        'to_status': target_status,
        'updates': updates,
        'summary': summary,
    }

"""Análise de revisão pelo provedor configurado e aplicação pela autonomia persistida."""

import json
import logging
import time
from datetime import datetime

from .agent_config_db import _serialize
from .agent_run_db import create_run, finish_run, _serialize as serialize_run, _decision
from .ai_provider import CLAUDE_CODE_LEASE_SECONDS, CLAUDE_CODE_PROVIDER, DecisionRequest, create_provider
from .agent_analysis_worker import simulation_provider
from .agent_dispatch import LOCAL_PROVIDER
from .geofence_review_db import REVIEW_SELECT, decide_review
from .monitor_db import get_connection
from .runtime_environment import build_runtime_environment
from .tenant_scope import current_tenant_id


LOGGER = logging.getLogger(__name__)


def eligible_configs(cursor, review):
    cursor.execute("""
        SELECT v.*, a.agent_key,a.display_name,a.monitor_id
          FROM monitoramento.agent_definitions a
          JOIN monitoramento.agent_config_versions v ON v.agent_id=a.id AND v.status='active'
          JOIN monitoramento.monitores m ON m.id=a.monitor_id AND m.ativo=TRUE
          JOIN monitoramento.tenants tenant ON tenant.id=a.tenant_id AND tenant.status='active'
         WHERE a.tenant_id=%s AND a.lifecycle_status='active'
           AND EXISTS (
               SELECT 1 FROM monitoramento.monitor_targets t
                WHERE t.monitor_id=a.monitor_id AND t.ativo=TRUE AND t.fonte_codigo=%s
                  AND (t.vehicle_id=%s OR t.driver_id=%s OR EXISTS (
                      SELECT 1 FROM monitoramento.veiculo_motorista_vinculos link
                       WHERE link.driver_id=t.driver_id AND link.vehicle_id=%s
                         AND link.fonte_codigo=t.fonte_codigo AND link.valido_desde<=%s
                         AND (link.valido_ate IS NULL OR link.valido_ate>=%s)
                  ))
           )
         ORDER BY a.id LIMIT 20
    """, (review['tenant_id'], review['source_code'], review['vehicle_id'], review['driver_id'],
          review['vehicle_id'], review['observed_at'], review['observed_at']))
    return [_serialize(row) for row in cursor.fetchall()]


def review_and_agents(review_id, tenant_id=None):
    conn = get_connection()
    cursor = conn.cursor(dictionary=True)
    try:
        cursor.execute(REVIEW_SELECT + ' WHERE r.id=%s AND f.tenant_id=%s',
                       (review_id, tenant_id or current_tenant_id()))
        review = cursor.fetchone()
        if not review:
            raise LookupError('Revisão não encontrada')
        return review, eligible_configs(cursor, review)
    finally:
        cursor.close()
        conn.close()


def analyze_review(review_id, agent_key, *, tenant_id=None, background=False):
    review, configs = review_and_agents(review_id, tenant_id)
    config = next((item for item in configs if item['agent_key'] == agent_key), None)
    if not config:
        raise ValueError('Agente ou revisão não disponível para análise')
    claude_code = config['provider_code'] == CLAUDE_CODE_PROVIDER
    if claude_code and not background:
        raise ValueError('A análise do Claude Code é feita em segundo plano. A revisão humana está disponível nesta tela.')
    timeout_seconds = CLAUDE_CODE_LEASE_SECONDS if claude_code else config['limits']['timeout_seconds']
    key = f"crossing-review:{review_id}:v{review['version']}:config:{config['id']}"
    conn = get_connection()
    cursor = conn.cursor(dictionary=True)
    run = None
    try:
        cursor.execute('SELECT GET_LOCK(%s,0) AS acquired', (key,))
        if not cursor.fetchone()['acquired']:
            raise ValueError('Revisão já está sendo analisada')
        cursor.execute(
            'SELECT * FROM monitoramento.agent_runs WHERE config_version_id=%s AND correlation_id=%s '
            'ORDER BY id DESC LIMIT 3', (config['id'], f'review:{review_id}'),
        )
        attempts = cursor.fetchall()
        if attempts:
            previous = attempts[0]
            if previous['status'] == 'succeeded':
                return serialize_run(previous, _decision(cursor, previous['id']))
            if previous['status'] == 'running':
                age = (datetime.now() - previous['started_at']).total_seconds()
                if age <= timeout_seconds + 30:
                    return serialize_run(previous, None)
                finish_run(previous['public_id'], {
                    'status': 'timed_out', 'expected_version': previous['version'],
                    'error_code': 'REVIEW_ANALYSIS_INTERRUPTED',
                })
            if len(attempts) >= 3:
                return serialize_run(previous, None)
        if review['status'] != 'pending':
            raise ValueError('A revisão já foi decidida')
        run = create_run(agent_key, {
            'trigger_type': 'event', 'idempotency_key': f'{key}:attempt:{len(attempts)+1}', 'correlation_id': f'review:{review_id}',
            'vehicle_id': review['vehicle_id'], 'attempt_number': len(attempts)+1,
            'expected_config_version_id': config['id'],
            'input': {'severity': 'high' if review['reason'] == 'inconsistent_movement' else 'medium'},
            'context': {'crossing_review': {**review, 'observed_at': review['observed_at'].isoformat(),
                                          'received_at': review['received_at'].isoformat(),
                                          'latitude': float(review['latitude']),
                                          'longitude': float(review['longitude']),
                                          'signed_distance_m': float(review['signed_distance_m'])}},
        })
        if run['status'] != 'running':
            return run
        # O snapshot vai ao provedor como dados. O contrato exige uma referência
        # explícita à revisão e mantém a incerteza de GPS visível à política.
        instructions = config['instructions'] + (
            '\nAnalise a revisão de cerca. GPS e velocidade isolados podem ser ambíguos. '
            'Use insufficient_evidence e revisão humana quando faltar comprovação. '
            'Para propor a triagem, use a ação review_geofence e uma evidência com '
            f'type geofence_crossing_review e ref {review_id}. '
            'confirmed_incident confirma, normal descarta. Outras classificações aguardam humano.'
        )
        provider = simulation_provider(config) if config['provider_code'] == LOCAL_PROVIDER else create_provider(config['provider_code'])
        result = provider.generate_decision(DecisionRequest(
            model=config['model_code'], instructions=instructions, input=run['input'],
            context=run['context'], max_output_tokens=int(config['limits'].get('max_output_tokens', 2000)),
            temperature=0, timeout_seconds=timeout_seconds,
            correlation_id=key,
        ))
        if len(result.decision['proposed_actions']) > config['limits']['max_actions_per_run']:
            raise ValueError('O agente excedeu o limite de ações da configuração')
        output = {'provider_request_id': result.provider_request_id,
                  'decision_provider': result.provider, 'resolved_model': result.model}
        if result.http_status is not None:
            output.update(http_status=result.http_status, finish_reason=result.finish_reason)
        return finish_run(run['public_id'], {
            'status': 'succeeded', 'expected_version': run['version'], 'decision': result.decision,
            'output': output,
            'input_tokens': result.input_tokens, 'output_tokens': result.output_tokens,
        })
    except Exception:
        if run and run['status'] == 'running':
            try:
                finish_run(run['public_id'], {
                    'status': 'failed', 'expected_version': run['version'],
                    'error_code': 'GEOFENCE_REVIEW_ANALYSIS_FAILED',
                })
            except Exception:
                LOGGER.exception('Falha ao finalizar análise de revisão')
        raise
    finally:
        cursor.execute('SELECT RELEASE_LOCK(%s)', (key,))
        cursor.fetchone()
        cursor.close()
        conn.close()


def apply_review_decision(cursor, connection, run, decision, authorization):
    """Compartilha a transação do ledger, sem confiar em actor vindo do LLM."""
    actions = [item for item in authorization['actions'] if item['action_type'] == 'review_geofence']
    if not actions:
        return
    references = [item for item in decision['evidence'] if item['type'] == 'geofence_crossing_review']
    context = json.loads(run['context_json'])
    snapshot = context.get('crossing_review', {})
    if len(actions) != 1 or len(references) != 1 or str(snapshot.get('id')) != references[0]['ref']:
        raise ValueError('Triagem exige uma única revisão identificada no contexto e nas evidências')
    if actions[0]['disposition'] != 'execution_eligible':
        return
    if build_runtime_environment()['mode'] != 'production':
        raise ValueError('Aplicação autônoma exige ambiente operacional autorizado')
    outcome = {'confirmed_incident': 'confirmed', 'normal': 'discarded'}.get(decision['classification'])
    if outcome is None:
        return
    cursor.execute("""
        SELECT a.*, v.status AS config_status
          FROM monitoramento.agent_definitions a
          JOIN monitoramento.agent_config_versions v ON v.agent_id=a.id
         WHERE a.id=%s AND v.id=%s FOR UPDATE
    """, (run['agent_id'], run['config_version_id']))
    agent = cursor.fetchone()
    if not agent or agent['lifecycle_status'] != 'active' or agent['config_status'] != 'active':
        raise ValueError('Configuração do agente foi desativada')
    cursor.execute(REVIEW_SELECT + ' WHERE r.id=%s AND f.tenant_id=%s FOR UPDATE',
                   (snapshot['id'], agent['tenant_id']))
    review = cursor.fetchone()
    if not review or not any(item['id'] == run['config_version_id'] for item in eligible_configs(cursor, review)):
        raise ValueError('Revisão fora do escopo do agente')
    if review['reason'] == 'inconsistent_movement':
        raise ValueError('Deslocamento incompatível exige revisão humana')
    if references[0]['source'] != review['source_code']:
        raise ValueError('Fonte da evidência diverge da revisão')
    decide_review(snapshot['id'], {
        'outcome': outcome, 'reason': decision['summary'],
        'expected_version': snapshot['version'], 'idempotency_key': f"agent-run:{run['id']}:review",
    }, connection=connection, tenant_id=agent['tenant_id'],
       actor={'type': 'agent', 'id': agent['agent_key'], 'name': agent['display_name']},
       agent_run_id=run['id'])


def process_pending_reviews():
    conn = get_connection()
    cursor = conn.cursor(dictionary=True)
    try:
        cursor.execute(REVIEW_SELECT + """
             WHERE r.status='pending' AND EXISTS (
                 SELECT 1 FROM monitoramento.agent_definitions a
                 JOIN monitoramento.agent_config_versions v ON v.agent_id=a.id AND v.status='active'
                 JOIN monitoramento.agent_autonomy_policies p ON p.config_version_id=v.id
                 JOIN monitoramento.monitor_targets t ON t.monitor_id=a.monitor_id AND t.ativo=TRUE
                  WHERE a.tenant_id=f.tenant_id AND a.lifecycle_status='active'
                    AND t.fonte_codigo=r.source_code
                    AND (t.vehicle_id=s.vehicle_id OR t.driver_id=s.driver_id OR EXISTS (
                        SELECT 1 FROM monitoramento.veiculo_motorista_vinculos link
                         WHERE link.driver_id=t.driver_id AND link.vehicle_id=s.vehicle_id
                           AND link.fonte_codigo=t.fonte_codigo AND link.valido_desde<=r.observed_at
                           AND (link.valido_ate IS NULL OR link.valido_ate>=r.observed_at)
                    ))
                    AND p.allowed_autonomous_actions_json LIKE '%"review_geofence"%'
                    AND NOT EXISTS (
                        SELECT 1 FROM monitoramento.agent_runs ar
                         WHERE ar.config_version_id=v.id AND ar.correlation_id=CONCAT('review:',r.id)
                           AND (ar.status='succeeded' OR (ar.attempt_number>=3 AND ar.status<>'running'))
                    )
             ) ORDER BY r.id LIMIT 20
        """)
        reviews = cursor.fetchall()
        for review in reviews:
            for config in eligible_configs(cursor, review):
                cursor.execute("""
                    SELECT id FROM monitoramento.agent_autonomy_policies
                     WHERE config_version_id=%s AND allowed_autonomous_actions_json LIKE %s
                """, (config['id'], '%"review_geofence"%'))
                if not cursor.fetchone():
                    continue
                try:
                    analyze_review(review['id'], config['agent_key'], tenant_id=review['tenant_id'], background=True)
                except Exception:
                    LOGGER.warning('Análise de revisão %s aguardando nova avaliação', review['id'])
                break
    finally:
        cursor.close()
        conn.close()


def run_forever():
    while True:
        try:
            process_pending_reviews()
        except Exception:
            LOGGER.exception('Falha ao consultar revisões para os agentes')
        time.sleep(10)

"""Ledger idempotente de execução; não contém integração com provedor externo."""

import json
from datetime import datetime
from typing import Dict, Optional

from .monitor_db import get_connection
from .agent_decision_schema import SCHEMA_VERSION, canonical_decision
from .agent_autonomy import authorize_decision
from .agent_evidence import build_provenance
from .agent_dispatch import AUTOMATIC_JOB_SUFFIX, simulation_enabled
from .tenant_scope import current_tenant_id


FINAL_STATUSES = {'succeeded', 'failed', 'timed_out', 'cancelled'}
TRIGGER_TYPES = {'scheduled', 'event', 'manual', 'retry'}


class AgentRunError(ValueError):
    pass


class AgentRunConflict(AgentRunError):
    pass


def plan_completion(status: str, target: str, decision: Optional[Dict],
                    error_code: Optional[str]) -> Dict:
    if status != 'running':
        raise AgentRunConflict(f'Execução em estado {status} não pode ser finalizada')
    if target not in FINAL_STATUSES:
        raise AgentRunError('Estado final inválido')
    if target == 'succeeded' and (not isinstance(decision, dict) or not decision):
        raise AgentRunError('Sucesso exige decisão não vazia')
    if target in {'failed', 'timed_out'} and not error_code:
        raise AgentRunError('Falha/timeout exige error_code')
    return {'from_status': status, 'to_status': target, 'final': True}


def _trusted_safety_context(input_json):
    """Extrai sinais persistidos fora da resposta do LLM para autorização."""
    try:
        value = json.loads(input_json) if isinstance(input_json, str) else input_json
    except (TypeError, ValueError) as exc:
        raise AgentRunError('Entrada persistida da execução está inválida') from exc
    if not isinstance(value, dict):
        raise AgentRunError('Entrada persistida da execução deve ser objeto')
    return {'severity': value.get('severity')}


def _iso(value):
    return value.isoformat() if isinstance(value, datetime) else value


def _serialize(row: Dict, decision=None) -> Dict:
    result = dict(row)
    for source, target in (
        ('input_json', 'input'), ('context_json', 'context'), ('output_json', 'output'),
    ):
        raw = result.pop(source, None)
        result[target] = json.loads(raw) if raw else None
    for field in ('queued_at', 'started_at', 'completed_at'):
        result[field] = _iso(result.get(field))
    result['decision'] = decision
    return result


def _decision(cursor, run_id: int):
    cursor.execute(
        "SELECT id,format_version,decision_json,decision_sha256,validated_at,"
        "autonomy_policy_id,autonomy_level,authorization_json,classification,confidence,"
        "risk_level,risk_score,context_sha256,evidence_manifest_sha256,evidence_count,"
        "recorded_at FROM "
        "monitoramento.agent_run_decisions WHERE run_id=%s",
        (run_id,),
    )
    row = cursor.fetchone()
    if not row:
        return None
    cursor.execute(
        "SELECT ordinal,source_code,evidence_type,evidence_ref,summary,observed_at,"
        "content_sha256,recorded_at FROM monitoramento.agent_decision_evidence "
        "WHERE decision_id=%s ORDER BY ordinal",(row['id'],))
    evidence=[]
    for item in cursor.fetchall():
        item=dict(item);item['observed_at']=_iso(item.get('observed_at'))
        item['recorded_at']=_iso(item.get('recorded_at'));evidence.append(item)
    cursor.execute(
        "SELECT action_index,action_type,priority,rationale,authorization_json,recorded_at "
        "FROM monitoramento.agent_simulated_actions WHERE decision_id=%s ORDER BY action_index",
        (row['id'],))
    simulated=[]
    for item in cursor.fetchall():
        item=dict(item);item['authorization']=json.loads(item.pop('authorization_json'))
        item['recorded_at']=_iso(item['recorded_at']);simulated.append(item)
    return {
        'format_version': row['format_version'],
        'value': json.loads(row['decision_json']),
        'sha256': row.get('decision_sha256'),
        'validated_at': _iso(row.get('validated_at')),
        'autonomy_policy_id': row.get('autonomy_policy_id'),
        'autonomy_level': row.get('autonomy_level'),
        'authorization': json.loads(row['authorization_json']) if row.get('authorization_json') else None,
        'classification': row.get('classification'),
        'confidence': float(row['confidence']) if row.get('confidence') is not None else None,
        'risk_level': row.get('risk_level'),
        'risk_score': float(row['risk_score']) if row.get('risk_score') is not None else None,
        'context_sha256': row.get('context_sha256'),
        'evidence_manifest_sha256': row.get('evidence_manifest_sha256'),
        'evidence_count': row.get('evidence_count'),
        'evidence': evidence,
        'simulated_actions':simulated,
        'recorded_at': _iso(row['recorded_at']),
    }


def list_runs(agent_key: Optional[str] = None, status: Optional[str] = None,
              correlation_id: Optional[str] = None, limit: int = 100):
    if status and status not in FINAL_STATUSES | {'queued', 'running'}:
        raise AgentRunError('status inválido')
    if not 1 <= limit <= 200:
        raise AgentRunError('limit deve estar entre 1 e 200')
    clauses, params = [], []
    tenant_id = current_tenant_id(required=False)
    if tenant_id is not None:
        clauses.append('a.tenant_id=%s'); params.append(tenant_id)
        clauses.append(
            '(r.incident_id IS NULL OR EXISTS (SELECT 1 FROM monitoramento.incidents i '
            'WHERE i.id=r.incident_id AND i.tenant_id=a.tenant_id))'
        )
    if agent_key:
        clauses.append('a.agent_key=%s'); params.append(agent_key)
    if status:
        clauses.append('r.status=%s'); params.append(status)
    if correlation_id:
        clauses.append('r.correlation_id=%s'); params.append(correlation_id)
    where = f" WHERE {' AND '.join(clauses)}" if clauses else ''
    conn = get_connection(); cursor = conn.cursor(dictionary=True)
    try:
        cursor.execute(
            "SELECT r.*,a.agent_key,v.version_number config_version "
            "FROM monitoramento.agent_runs r "
            "JOIN monitoramento.agent_definitions a ON a.id=r.agent_id "
            "JOIN monitoramento.agent_config_versions v ON v.id=r.config_version_id" +
            where + " ORDER BY r.queued_at DESC,r.id DESC LIMIT %s",
            tuple(params + [limit]),
        )
        rows = cursor.fetchall()
        return [_serialize(row, _decision(cursor, row['id'])) for row in rows]
    finally:
        cursor.close(); conn.close()


def create_run(agent_key: str, payload: Dict) -> Dict:
    agent_key = str(agent_key or '').strip().lower()
    trigger = str(payload.get('trigger_type') or '').strip().lower()
    idempotency = str(payload.get('idempotency_key') or '').strip()
    correlation = str(payload.get('correlation_id') or '').strip()
    input_value, context = payload.get('input'), payload.get('context')
    attempt = payload.get('attempt_number', 1)
    if not agent_key or trigger not in TRIGGER_TYPES:
        raise AgentRunError('agent_key e trigger_type válido são obrigatórios')
    if not idempotency or not correlation:
        raise AgentRunError('idempotency_key e correlation_id são obrigatórios')
    if not isinstance(input_value, dict) or not isinstance(context, dict):
        raise AgentRunError('input e context devem ser objetos JSON')
    if not isinstance(attempt, int) or isinstance(attempt, bool) or not 1 <= attempt <= 20:
        raise AgentRunError('attempt_number deve estar entre 1 e 20')

    conn = get_connection(); cursor = conn.cursor(dictionary=True)
    try:
        conn.start_transaction()
        cursor.execute(
            "SELECT a.id agent_id,v.id config_id,v.provider_code,v.model_code "
            "FROM monitoramento.agent_definitions a "
            "JOIN monitoramento.agent_config_versions v ON v.agent_id=a.id "
            "WHERE a.agent_key=%s AND a.lifecycle_status='active' "
            "AND v.status='active' FOR UPDATE",
            (agent_key,),
        )
        config = cursor.fetchone()
        if not config:
            raise LookupError('Agente não possui configuração ativa')
        expected_config = payload.get('expected_config_version_id')
        if expected_config is not None and config['config_id'] != expected_config:
            raise AgentRunConflict('A configuração mudou durante a preparação da análise')
        cursor.execute(
            "SELECT * FROM monitoramento.agent_runs WHERE agent_id=%s "
            "AND idempotency_key=%s FOR UPDATE",
            (config['agent_id'], idempotency),
        )
        existing = cursor.fetchone()
        if existing:
            conn.commit()
            return _serialize(existing, _decision(cursor, existing['id']))
        cursor.execute(
            "INSERT INTO monitoramento.agent_runs "
            "(public_id,agent_id,config_version_id,incident_id,vehicle_id,trigger_type,"
            "status,attempt_number,idempotency_key,correlation_id,causation_id,provider_code,"
            "model_code,input_json,context_json) "
            "VALUES(UUID(),%s,%s,%s,%s,%s,'running',%s,%s,%s,%s,%s,%s,%s,%s)",
            (config['agent_id'], config['config_id'], payload.get('incident_id'),
             payload.get('vehicle_id'), trigger, attempt, idempotency, correlation,
             payload.get('causation_id'), config['provider_code'], config['model_code'],
             json.dumps(input_value), json.dumps(context)),
        )
        run_id = cursor.lastrowid
        cursor.execute(
            "UPDATE monitoramento.agent_runs SET started_at=CURRENT_TIMESTAMP(6) WHERE id=%s",
            (run_id,),
        )
        cursor.execute('SELECT * FROM monitoramento.agent_runs WHERE id=%s', (run_id,))
        row = cursor.fetchone(); conn.commit()
        return _serialize(row)
    except Exception:
        conn.rollback(); raise
    finally:
        cursor.close(); conn.close()


def _lock_automatic_job(cursor, run, lease):
    job_id, worker_id = lease
    cursor.execute("""
        SELECT id FROM monitoramento.agent_analysis_jobs
         WHERE id=%s AND agent_id=%s AND incident_id=%s AND status='claimed'
           AND claimed_by=%s AND attempt_count=%s AND lease_expires_at>=CURRENT_TIMESTAMP(6)
           AND idempotency_key=CONCAT('incident:',incident_id,%s)
         FOR UPDATE
    """, (job_id, run['agent_id'], run['incident_id'], worker_id, run['attempt_number'],
          AUTOMATIC_JOB_SUFFIX))
    if cursor.fetchone() is None:
        raise AgentRunConflict('A reserva da análise não está mais válida')
    return job_id


def _automatic_safety_context(cursor, run):
    if not simulation_enabled():
        return None
    cursor.execute("""
        SELECT i.severity, i.status, COALESCE(c.control_state,'active') control_state
          FROM monitoramento.incidents i
          JOIN monitoramento.tenants tenant ON tenant.id=i.tenant_id AND tenant.status='active'
          JOIN monitoramento.agent_definitions a
            ON a.id=%s AND a.tenant_id=i.tenant_id AND a.lifecycle_status='active'
          JOIN monitoramento.monitores m ON m.id=a.monitor_id AND m.ativo=TRUE
          JOIN monitoramento.agent_config_versions v
            ON v.id=%s AND v.agent_id=a.id AND v.status='active'
          JOIN monitoramento.agent_autonomy_policies p
            ON p.config_version_id=v.id AND p.execution_mode='simulation'
          LEFT JOIN monitoramento.agent_incident_controls c ON c.incident_id=i.id
         WHERE i.id=%s
         FOR UPDATE
    """, (run['agent_id'], run['config_version_id'], run['incident_id']))
    row = cursor.fetchone()
    if not row or row['status'] in {'resolved', 'closed'} or row['control_state'] != 'active':
        return None
    return {'severity': row['severity']}


def finish_run(public_id: str, payload: Dict) -> Dict:
    target = str(payload.get('status') or '').strip().lower()
    expected_version = payload.get('expected_version')
    output, decision = payload.get('output'), payload.get('decision')
    error_code = str(payload.get('error_code') or '').strip() or None
    if not isinstance(expected_version, int):
        raise AgentRunError('expected_version é obrigatório')
    for name in ('latency_ms', 'input_tokens', 'output_tokens'):
        value = payload.get(name)
        if value is not None and (not isinstance(value, int) or isinstance(value, bool) or value < 0):
            raise AgentRunError(f'{name} deve ser inteiro não negativo')
    cost = payload.get('cost_usd')
    if cost is not None and (not isinstance(cost, (int, float)) or isinstance(cost, bool) or cost < 0):
        raise AgentRunError('cost_usd deve ser não negativo')

    conn = get_connection(); cursor = conn.cursor(dictionary=True)
    try:
        conn.start_transaction()
        cursor.execute(
            "SELECT * FROM monitoramento.agent_runs WHERE public_id=%s FOR UPDATE",
            (public_id,),
        )
        run = cursor.fetchone()
        if not run:
            raise LookupError('Execução não encontrada')
        if int(run['version']) != expected_version:
            raise AgentRunConflict('Versão da execução foi alterada')
        job_id = None
        if payload.get('analysis_lease') is not None:
            job_id = _lock_automatic_job(cursor, run, payload['analysis_lease'])
            safety_context = _automatic_safety_context(cursor, run)
            if safety_context is None:
                target, decision = 'cancelled', None
                output = {'cancelled_reason': 'INCIDENT_OR_CONFIGURATION_NOT_ELIGIBLE'}
        else:
            safety_context = _trusted_safety_context(run.get('input_json')) if target == 'succeeded' else None
        plan_completion(run['status'], target, decision, error_code)
        authorization = None
        provenance = None
        if target == 'succeeded':
            authorization = authorize_decision(
                run['config_version_id'], decision,
                safety_context=safety_context,
            )
            if job_id is not None and authorization['execution_mode'] != 'simulation':
                raise AgentRunConflict('Análise automática exige política de simulação')
            provenance = build_provenance(decision,json.loads(run['context_json']))
        cursor.execute(
            "UPDATE monitoramento.agent_runs SET status=%s,version=%s,output_json=%s,"
            "input_tokens=%s,output_tokens=%s,cost_usd=%s,latency_ms=%s,error_code=%s,"
            "error_message=%s,completed_at=CURRENT_TIMESTAMP(6) WHERE id=%s AND version=%s",
            (target, expected_version + 1, json.dumps(output) if output is not None else None,
             payload.get('input_tokens'), payload.get('output_tokens'), cost,
             payload.get('latency_ms'), error_code, payload.get('error_message'),
             run['id'], expected_version),
        )
        if target == 'succeeded':
            decision_json, decision_sha256 = canonical_decision(decision)
            cursor.execute(
                "INSERT INTO monitoramento.agent_run_decisions "
                "(run_id,format_version,decision_json,decision_sha256,validated_at,"
                "autonomy_policy_id,autonomy_level,authorization_json,classification,confidence,"
                "risk_level,risk_score,context_sha256,evidence_manifest_sha256,evidence_count) "
                "VALUES(%s,%s,%s,%s,CURRENT_TIMESTAMP(6),%s,%s,%s,%s,%s,%s,%s,%s,%s,%s)",
                (run['id'], SCHEMA_VERSION, decision_json, decision_sha256,
                 authorization['autonomy_policy_id'], authorization['autonomy_level'],
                 json.dumps(authorization, ensure_ascii=False, separators=(',', ':'), sort_keys=True),
                 provenance['classification'],provenance['confidence'],provenance['risk_level'],
                 provenance['risk_score'],provenance['context_sha256'],
                 provenance['evidence_manifest_sha256'],provenance['evidence_count']),
            )
            decision_id=cursor.lastrowid
            cursor.executemany(
                "INSERT INTO monitoramento.agent_decision_evidence "
                "(decision_id,ordinal,source_code,evidence_type,evidence_ref,summary,observed_at,content_sha256) "
                "VALUES(%s,%s,%s,%s,%s,%s,%s,%s)",
                [(decision_id,item['ordinal'],item['source_code'],item['evidence_type'],
                  item['evidence_ref'],item['summary'],item['observed_at'],item['content_sha256'])
                 for item in provenance['evidence']])
            from .geofence_review_agents import apply_review_decision
            apply_review_decision(cursor, conn, run, decision, authorization)
            simulated=[]
            for action,authorized in zip(decision['proposed_actions'],authorization['actions']):
                if authorized['disposition']=='simulated':
                    simulated.append((decision_id,authorized['action_index'],action['type'],
                                      action['priority'],action['rationale'],
                                      json.dumps(authorized,ensure_ascii=False,separators=(',',':'),sort_keys=True)))
            if simulated:
                cursor.executemany(
                    "INSERT INTO monitoramento.agent_simulated_actions "
                    "(decision_id,action_index,action_type,priority,rationale,authorization_json) "
                    "VALUES(%s,%s,%s,%s,%s,%s)",simulated)
        if job_id is not None:
            # Recibo e conclusão são atômicos: uma queda não cria outro recibo
            # para um job que já teve decisão persistida.
            cursor.execute("""
                UPDATE monitoramento.agent_analysis_jobs
                   SET status='completed',run_id=%s,completed_at=CURRENT_TIMESTAMP(6),
                       claimed_by=NULL,claimed_at=NULL,lease_expires_at=NULL,
                       last_error_code=NULL,last_error_message=NULL
                 WHERE id=%s
            """, (run['id'], job_id))
        cursor.execute('SELECT * FROM monitoramento.agent_runs WHERE id=%s', (run['id'],))
        row = cursor.fetchone(); conn.commit()
        return _serialize(row, _decision(cursor, run['id']))
    except Exception:
        conn.rollback(); raise
    finally:
        cursor.close(); conn.close()

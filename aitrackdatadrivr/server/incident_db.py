"""Consultas e transições atômicas de incidentes operacionais."""

import hashlib
import json
from datetime import date, datetime
from decimal import Decimal
from typing import Dict, List, Optional, Tuple

from .monitor_db import get_connection
from .identity_db import configured_read_mode
from .incident_state_machine import FALSE_NEGATIVE_REASONS, HISTORICAL_RESOLUTION_CODE, plan_transition
from .incident_sla import deadline_for, enrich_sla
from .action_queue_db import list_incident_action_timeline
from .tenant_access import binding_exists, vehicle_scope
from .tenant_scope import current_tenant_id
from .audit_service import record_event


class IncidentNotFound(Exception):
    pass


class IncidentConflict(Exception):
    pass


INCIDENT_SELECT = """
    SELECT i.*,
           (SELECT vi.valor_externo
              FROM monitoramento.veiculo_identidades vi
             WHERE vi.vehicle_id = v.id AND vi.fonte_codigo = 'tracker'
               AND vi.tipo_identidade = 'device_id' AND vi.ativo = TRUE{tracker_binding}
             ORDER BY vi.principal DESC, vi.id LIMIT 1) AS device_id,
           (SELECT CAST(mi.valor_externo AS UNSIGNED)
              FROM monitoramento.veiculo_motorista_vinculos vmv
              JOIN monitoramento.motorista_identidades mi
                ON mi.driver_id = vmv.driver_id
               AND mi.fonte_codigo = 'dirijabem'
               AND mi.tipo_identidade = 'user_id' AND mi.ativo = TRUE
             WHERE vmv.vehicle_id = v.id{driver_binding}
             ORDER BY COALESCE(vmv.valido_ate, '9999-12-31') DESC,
                      vmv.valido_desde DESC LIMIT 1) AS codusu,
           v.placa, v.descricao AS vehicle_name,
           CASE
             WHEN EXISTS (
               SELECT 1 FROM monitoramento.veiculo_identidades vi
                WHERE vi.vehicle_id = v.id AND vi.fonte_codigo = 'tracker'
                  AND vi.ativo = TRUE{tracker_binding}
             ) AND EXISTS (
               SELECT 1 FROM monitoramento.veiculo_motorista_vinculos vmv
                JOIN monitoramento.motorista_identidades mi ON mi.driver_id=vmv.driver_id
                WHERE vmv.vehicle_id=v.id AND vmv.fonte_codigo='dirijabem'
                  AND mi.fonte_codigo='dirijabem' AND mi.tipo_identidade='user_id'
                  AND mi.ativo=TRUE{driver_binding}
             ) THEN 'both'
             WHEN EXISTS (
               SELECT 1 FROM monitoramento.veiculo_identidades vi
                WHERE vi.vehicle_id = v.id AND vi.fonte_codigo = 'tracker'
                  AND vi.ativo = TRUE{tracker_binding}
             ) THEN 'tracker_only' ELSE 'app_only'
           END AS vehicle_identity_type,
           m.nome AS monitor_name,
           (SELECT COUNT(*)
              FROM monitoramento.incident_timeline it
             WHERE it.incident_id = i.id) AS timeline_entries
      FROM monitoramento.incidents i
      JOIN monitoramento.veiculos v ON v.id = i.vehicle_id
 LEFT JOIN monitoramento.monitores m ON m.id = i.monitor_id{monitor_binding}
"""


def _incident_select(tenant):
    if tenant is None:
        return INCIDENT_SELECT.format(tracker_binding='', driver_binding='', monitor_binding='')
    return INCIDENT_SELECT.format(
        tracker_binding=" AND vi.tipo_identidade='device_id' AND " + binding_exists(
            'tracker', 'device_id', 'vi.valor_externo', tenant_expression='i.tenant_id',
        ),
        driver_binding=' AND ' + binding_exists(
            'dirijabem', 'user_id', 'mi.valor_externo', tenant_expression='i.tenant_id',
        ),
        monitor_binding=' AND m.tenant_id=i.tenant_id',
    )


def serialize_record(record: Dict) -> Dict:
    """Converte tipos do conector MySQL para um contrato JSON estável."""
    serialized = {}
    for key, value in record.items():
        if isinstance(value, (datetime, date)):
            serialized[key] = value.isoformat()
        elif isinstance(value, Decimal):
            serialized[key] = float(value)
        elif key in {'context_snapshot', 'details'} and isinstance(value, str):
            try:
                serialized[key] = json.loads(value)
            except json.JSONDecodeError:
                serialized[key] = None
        elif key == 'false_positive' and value is not None:
            serialized[key] = bool(value)
        else:
            serialized[key] = value
    return serialized


def _where_clause(filters: Dict, tenant_id=None) -> Tuple[str, List]:
    clauses = ['i.tenant_id = %s'] if tenant_id is not None else []
    params: List = [tenant_id] if tenant_id is not None else []
    field_map = {
        'status': 'i.status',
        'severity': 'i.severity',
        'incident_type': 'i.incident_type',
        'primary_source': 'i.primary_source',
        'vehicle_id': 'i.vehicle_id',
        'monitor_id': 'i.monitor_id',
        'assigned_to': 'i.assigned_to',
    }
    for key, column in field_map.items():
        if filters.get(key) is not None:
            clauses.append(f'{column} = %s')
            params.append(filters[key])
    if filters.get('historical_only'):
        clauses.append("i.status = 'closed' AND i.resolution_code = %s")
        params.append(HISTORICAL_RESOLUTION_CODE)
    if filters.get('open_only'):
        clauses.append("i.status NOT IN ('resolved', 'closed')")
    return (' WHERE ' + ' AND '.join(clauses) if clauses else ''), params


def list_incidents(filters: Dict, limit: int, offset: int, tenant_id=None) -> Tuple[List[Dict], int]:
    tenant_id = tenant_id or current_tenant_id(required=False)
    where_sql, params = _where_clause(filters, tenant_id)
    conn = get_connection()
    cursor = conn.cursor(dictionary=True)
    try:
        cursor.execute(
            f'SELECT COUNT(*) AS total FROM monitoramento.incidents i{where_sql}',
            tuple(params),
        )
        total = int(cursor.fetchone()['total'])
        cursor.execute(
            _incident_select(tenant_id) + where_sql
            + " ORDER BY CASE"
              " WHEN i.status NOT IN ('resolved', 'closed') AND i.sla_due_at < CURRENT_TIMESTAMP(6) THEN 0"
              " WHEN i.status = 'escalated' THEN 1 ELSE 2 END,"
              " i.sla_due_at IS NULL, i.sla_due_at ASC, i.updated_at DESC, i.id DESC"
              " LIMIT %s OFFSET %s",
            tuple([*params, limit, offset]),
        )
        return [serialize_record(enrich_sla(row)) for row in cursor.fetchall()], total
    finally:
        cursor.close()
        conn.close()


def get_incident(incident_id: int, timeline_limit: int, tenant_id=None) -> Optional[Dict]:
    tenant_id = tenant_id or current_tenant_id(required=False)
    conn = get_connection()
    cursor = conn.cursor(dictionary=True)
    try:
        tenant_sql = ' AND i.tenant_id = %s' if tenant_id is not None else ''
        params = (incident_id, tenant_id) if tenant_id is not None else (incident_id,)
        cursor.execute(_incident_select(tenant_id) + ' WHERE i.id = %s' + tenant_sql, params)
        incident = cursor.fetchone()
        if not incident:
            return None

        cursor.execute(
            'SELECT COUNT(*) AS total FROM monitoramento.incident_timeline WHERE incident_id = %s',
            (incident_id,),
        )
        timeline_total = int(cursor.fetchone()['total'])
        cursor.execute("""
            SELECT id, incident_id, idempotency_key, entry_type,
                   actor_type, actor_id, actor_name, from_status, to_status,
                   summary, details, event_id, evidence_type, evidence_ref,
                   correlation_id, causation_id, visibility,
                   occurred_at, recorded_at
              FROM monitoramento.incident_timeline
             WHERE incident_id = %s
             ORDER BY occurred_at DESC, id DESC
             LIMIT %s
        """, (incident_id, timeline_limit))
        timeline = [serialize_record(row) for row in reversed(cursor.fetchall())]
        result = serialize_record(enrich_sla(incident))
        result['timeline'] = timeline
        result['timeline_total'] = timeline_total
        result['timeline_truncated'] = timeline_total > len(timeline)
        action_timeline, action_total, action_truncated = list_incident_action_timeline(
            incident_id, timeline_limit, connection=conn,
        )
        result['action_timeline'] = action_timeline
        result['action_timeline_total'] = action_total
        result['action_timeline_truncated'] = action_truncated
        return result
    finally:
        cursor.close()
        conn.close()


def transition_incident(
    incident_id: int,
    command: str,
    payload: Dict,
    actor: Dict,
    expected_version: int,
    idempotency_key: str,
    connection=None,
    tenant_id=None,
) -> Dict:
    """Altera estado e grava timeline atomicamente com concorrência otimista."""
    tenant_id = tenant_id or current_tenant_id(required=False)
    if not isinstance(expected_version, int) or isinstance(expected_version, bool) or expected_version < 1:
        raise ValueError('expected_version deve ser inteiro positivo')
    if not isinstance(idempotency_key, str) or not 1 <= len(idempotency_key.strip()) <= 150:
        raise ValueError('idempotency_key deve ter entre 1 e 150 caracteres')
    if not isinstance(actor, dict) or actor.get('type') not in {
        'system', 'human', 'agent', 'integration',
    }:
        raise ValueError('actor.type inválido')
    if not actor.get('id') and not actor.get('name'):
        raise ValueError('Ator deve possuir id ou nome')
    if len(str(actor.get('id') or '')) > 100 or len(str(actor.get('name') or '')) > 150:
        raise ValueError('Identificação do ator excede o limite')
    if not isinstance(payload, dict):
        raise ValueError('payload deve ser um objeto')
    if len(str(payload.get('correlation_id') or '')) > 100:
        raise ValueError('correlation_id deve ter no máximo 100 caracteres')

    idempotency_key = idempotency_key.strip()
    owns_connection = connection is None
    conn = connection or get_connection()
    cursor = conn.cursor(dictionary=True)
    try:
        tenant_sql = ' AND tenant_id = %s' if tenant_id is not None else ''
        params = (incident_id, tenant_id) if tenant_id is not None else (incident_id,)
        cursor.execute(
            'SELECT * FROM monitoramento.incidents WHERE id = %s' + tenant_sql + ' FOR UPDATE',
            params,
        )
        incident = cursor.fetchone()
        if not incident:
            raise IncidentNotFound()
        # O lock do incidente vem antes da consulta de idempotência. Assim,
        # retries simultâneos aguardam a primeira transação e enxergam sua
        # timeline, em vez de falharem artificialmente por versão obsoleta.
        cursor.execute(
            'SELECT incident_id FROM monitoramento.incident_timeline WHERE idempotency_key = %s',
            (idempotency_key,),
        )
        replay = cursor.fetchone()
        if replay:
            if int(replay['incident_id']) != incident_id:
                raise IncidentConflict('Chave de idempotência pertence a outro incidente')
            result = serialize_record(incident)
            result['idempotent_replay'] = True
            return result
        if int(incident['version']) != expected_version:
            raise IncidentConflict(
                f'Versão divergente: atual={incident["version"]}, esperada={expected_version}'
            )

        plan = plan_transition(incident, command, payload)
        if 'detection_outcome' in plan['updates']:
            plan['updates']['classified_by'] = str(actor.get('id') or '')[:100]
        assignments = [f'{field} = %s' for field in plan['updates']]
        values = list(plan['updates'].values())
        assignments.extend(['version = version + 1', 'updated_at = CURRENT_TIMESTAMP(6)'])
        cursor.execute(
            f'UPDATE monitoramento.incidents SET {", ".join(assignments)} '
            'WHERE id = %s AND version = %s' + tenant_sql,
            tuple([*values, incident_id, expected_version] + ([tenant_id] if tenant_id is not None else [])),
        )
        if cursor.rowcount != 1:
            raise IncidentConflict('Incidente foi alterado por outro processo')

        details = {
            'command': command,
            'expected_version': expected_version,
            'new_version': expected_version + 1,
            **{key: value for key, value in payload.items() if key != 'resolution_notes'},
        }
        cursor.execute("""
            INSERT INTO monitoramento.incident_timeline
                (incident_id, idempotency_key, entry_type, actor_type,
                 actor_id, actor_name, from_status, to_status,
                 summary, details, correlation_id, occurred_at)
            VALUES (%s, %s, 'status_changed', %s, %s, %s, %s, %s,
                    %s, %s, %s, CURRENT_TIMESTAMP(6))
        """, (
            incident_id, idempotency_key, actor['type'], actor.get('id'),
            actor.get('name'), plan['from_status'], plan['to_status'],
            plan['summary'], json.dumps(details, default=str),
            payload.get('correlation_id'),
        ))
        cursor.execute('SELECT * FROM monitoramento.incidents WHERE id = %s', (incident_id,))
        after_row = cursor.fetchone()
        result = serialize_record(after_row)
        result['idempotent_replay'] = False
        if tenant_id is not None:
            record_event({
                'tenant_id': tenant_id, 'actor_type': actor['type'],
                'actor_public_id': actor.get('id'), 'actor_display': actor.get('name'),
                'action': f'incident.{command}', 'resource_type': 'incident',
                'resource_public_id': str(incident_id), 'before': incident,
                'after': after_row, 'reason': payload.get('summary'),
                'correlation_id': payload.get('correlation_id'),
                'metadata': {'idempotency_key': idempotency_key},
            }, connection=conn)
        if owns_connection:
            conn.commit()
        return result
    except Exception:
        if owns_connection:
            conn.rollback()
        raise
    finally:
        cursor.close()
        if owns_connection:
            conn.close()


def add_incident_comment(
    incident_id: int,
    comment: str,
    actor: Dict,
    expected_version: int,
    idempotency_key: str,
    connection=None,
    tenant_id=None,
) -> Dict:
    """Acrescenta comentário auditável e atualiza a versão atomicamente."""
    tenant_id = tenant_id or current_tenant_id(required=False)
    comment = str(comment or '').strip()
    if not 2 <= len(comment) <= 2000:
        raise ValueError('Comentário deve ter entre 2 e 2000 caracteres')
    if not isinstance(expected_version, int) or isinstance(expected_version, bool) or expected_version < 1:
        raise ValueError('expected_version deve ser inteiro positivo')
    if not isinstance(idempotency_key, str) or not 1 <= len(idempotency_key.strip()) <= 150:
        raise ValueError('idempotency_key deve ter entre 1 e 150 caracteres')
    if not isinstance(actor, dict) or actor.get('type') != 'human':
        raise ValueError('Comentário operacional exige ator humano')
    if not actor.get('id') or not actor.get('name'):
        raise ValueError('Ator deve possuir id e nome')

    idempotency_key = idempotency_key.strip()
    owns_connection = connection is None
    conn = connection or get_connection()
    cursor = conn.cursor(dictionary=True)
    try:
        tenant_sql = ' AND tenant_id = %s' if tenant_id is not None else ''
        params = (incident_id, tenant_id) if tenant_id is not None else (incident_id,)
        cursor.execute('SELECT * FROM monitoramento.incidents WHERE id = %s' + tenant_sql + ' FOR UPDATE', params)
        incident = cursor.fetchone()
        if not incident:
            raise IncidentNotFound()
        cursor.execute(
            'SELECT incident_id FROM monitoramento.incident_timeline WHERE idempotency_key = %s',
            (idempotency_key,),
        )
        replay = cursor.fetchone()
        if replay:
            if int(replay['incident_id']) != incident_id:
                raise IncidentConflict('Chave de idempotência pertence a outro incidente')
            result = serialize_record(incident)
            result['idempotent_replay'] = True
            return result
        if int(incident['version']) != expected_version:
            raise IncidentConflict(
                f'Versão divergente: atual={incident["version"]}, esperada={expected_version}'
            )

        cursor.execute(
            'UPDATE monitoramento.incidents SET version = version + 1, '
            'updated_at = CURRENT_TIMESTAMP(6) WHERE id = %s AND version = %s',
            (incident_id, expected_version),
        )
        if cursor.rowcount != 1:
            raise IncidentConflict('Incidente foi alterado por outro processo')
        cursor.execute("""
            INSERT INTO monitoramento.incident_timeline
                (incident_id, idempotency_key, entry_type, actor_type,
                 actor_id, actor_name, summary, details, occurred_at)
            VALUES (%s, %s, 'comment', 'human', %s, %s, %s, %s,
                    CURRENT_TIMESTAMP(6))
        """, (
            incident_id, idempotency_key, str(actor['id'])[:100],
            str(actor['name'])[:150], comment[:300],
            json.dumps({'comment': comment}, ensure_ascii=False),
        ))
        cursor.execute('SELECT * FROM monitoramento.incidents WHERE id = %s', (incident_id,))
        result = serialize_record(cursor.fetchone())
        result['idempotent_replay'] = False
        if owns_connection:
            conn.commit()
        return result
    except Exception:
        if owns_connection:
            conn.rollback()
        raise
    finally:
        cursor.close()
        if owns_connection:
            conn.close()


def _resolve_input_vehicle_id(cursor, provided_id: int) -> int:
    """Converte ID legado da UI ou confirma ID canônico após a virada."""
    if configured_read_mode() == 'operational':
        cursor.execute(
            'SELECT id FROM monitoramento.veiculos '
            'WHERE id = %s AND ativo = TRUE AND merged_into_id IS NULL',
            (provided_id,),
        )
        vehicle = cursor.fetchone()
        if not vehicle:
            raise ValueError('Veículo operacional ativo não encontrado')
        return int(vehicle['id'])

    cursor.execute(
        'SELECT device_id, placa FROM tracker.veiculo_unificado '
        'WHERE id = %s AND ativo = TRUE',
        (provided_id,),
    )
    legacy = cursor.fetchone()
    if legacy and legacy.get('device_id'):
        cursor.execute("""
            SELECT vehicle_id AS id
              FROM monitoramento.veiculo_identidades
             WHERE fonte_codigo = 'tracker'
               AND tipo_identidade = 'device_id'
               AND valor_externo = %s AND ativo = TRUE
        """, (legacy['device_id'],))
    elif legacy and legacy.get('placa'):
        normalized_plate = ''.join(
            char for char in str(legacy['placa']).upper() if char.isalnum()
        )
        cursor.execute(
            'SELECT id FROM monitoramento.veiculos '
            'WHERE placa = %s AND ativo = TRUE AND merged_into_id IS NULL',
            (normalized_plate,),
        )
    else:
        raise ValueError('Veículo unificado ativo não encontrado')
    matches = cursor.fetchall()
    if len(matches) != 1:
        raise ValueError('Identidade operacional do veículo não é única')
    return int(matches[0]['id'])


def create_false_negative(data: Dict, actor: Dict, idempotency_key: str, connection=None, tenant_id=None) -> Dict:
    """Registra fato real que não foi detectado automaticamente."""
    tenant_id = tenant_id or current_tenant_id(required=False)
    vehicle_id = data.get('vehicle_id')
    if not isinstance(vehicle_id, int) or isinstance(vehicle_id, bool) or vehicle_id < 1:
        raise ValueError('vehicle_id deve ser inteiro positivo')
    incident_type = str(data.get('incident_type') or '').strip()
    title = str(data.get('title') or '').strip()
    notes = str(data.get('notes') or '').strip()
    severity = data.get('severity')
    reason = data.get('classification_reason')
    occurred_at = data.get('occurred_at')
    if not 1 <= len(incident_type) <= 50:
        raise ValueError('incident_type deve ter entre 1 e 50 caracteres')
    if not 3 <= len(title) <= 200:
        raise ValueError('title deve ter entre 3 e 200 caracteres')
    if not 10 <= len(notes) <= 4000:
        raise ValueError('notes deve ter entre 10 e 4000 caracteres')
    if severity not in {'low', 'medium', 'high', 'critical'}:
        raise ValueError('severity inválida')
    if reason not in FALSE_NEGATIVE_REASONS:
        raise ValueError('Motivo de falso negativo inválido')
    if not isinstance(occurred_at, datetime):
        raise ValueError('occurred_at deve ser datetime')
    if not isinstance(actor, dict) or actor.get('type') != 'human' or not actor.get('id') or not actor.get('name'):
        raise ValueError('Registro de falso negativo exige ator humano identificado')
    if not isinstance(idempotency_key, str) or not 1 <= len(idempotency_key.strip()) <= 150:
        raise ValueError('idempotency_key deve ter entre 1 e 150 caracteres')

    idempotency_key = idempotency_key.strip()
    legacy_key = idempotency_key
    if tenant_id is not None:
        digest = hashlib.sha256(f'{tenant_id}:{idempotency_key}'.encode()).hexdigest()
        idempotency_key = f'false-negative:{digest}'
    correlation_key = f'false-negative:{idempotency_key}'
    if len(correlation_key) > 150:
        digest = hashlib.sha256(correlation_key.encode('utf-8')).hexdigest()
        correlation_key = f'false-negative:{digest}'
    owns_connection = connection is None
    conn = connection or get_connection()
    cursor = conn.cursor(dictionary=True)
    try:
        if tenant_id is None:
            cursor.execute(
                'SELECT incident_id FROM monitoramento.incident_timeline WHERE idempotency_key = %s',
                (idempotency_key,),
            )
        else:
            cursor.execute("""
                SELECT i.id AS incident_id FROM monitoramento.incident_timeline t
                  JOIN monitoramento.incidents i ON i.id=t.incident_id
                 WHERE i.tenant_id=%s AND t.entry_type='false_negative_reported'
                   AND t.idempotency_key IN (%s,%s)
            """, (tenant_id, idempotency_key, legacy_key))
        replay = cursor.fetchone()
        if replay:
            tenant_sql = ' AND tenant_id = %s' if tenant_id is not None else ''
            params = ((replay['incident_id'], tenant_id) if tenant_id is not None
                      else (replay['incident_id'],))
            cursor.execute(
                'SELECT * FROM monitoramento.incidents WHERE id = %s' + tenant_sql,
                params,
            )
            row = cursor.fetchone()
            if not row:
                raise IncidentNotFound()
            result = serialize_record(row)
            result['idempotent_replay'] = True
            return result

        if tenant_id is not None:
            # A frota autenticada devolve IDs canônicos em todos os modos de leitura.
            cursor.execute(f"""SELECT v.id FROM monitoramento.veiculos v WHERE v.id=%s
                               AND v.ativo=TRUE AND v.merged_into_id IS NULL
                               AND {vehicle_scope('v.id')}""", (vehicle_id, tenant_id, tenant_id))
            if not cursor.fetchone():
                raise IncidentNotFound()
            operational_vehicle_id = vehicle_id
        else:
            operational_vehicle_id = _resolve_input_vehicle_id(cursor, vehicle_id)
        cursor.execute("""
            INSERT INTO monitoramento.incidents
                (tenant_id, correlation_key, vehicle_id, legacy_vehicle_id,
                 incident_type, title, summary,
                 status, severity, primary_source, opened_at, triaged_at,
                 detection_outcome, classification_reason, classified_by,
                 classified_at, sla_due_at, version)
            VALUES (%s, %s, %s, %s, %s, %s, %s, 'triage', %s, 'system', %s,
                    CURRENT_TIMESTAMP(6), 'false_negative', %s, %s,
                    CURRENT_TIMESTAMP(6), %s, 1)
        """, (
            tenant_id, correlation_key, operational_vehicle_id, vehicle_id,
            incident_type, title, notes, severity,
            occurred_at, reason, str(actor['id'])[:100], deadline_for(severity),
        ))
        incident_id = cursor.lastrowid
        cursor.execute("""
            INSERT INTO monitoramento.incident_timeline
                (incident_id, idempotency_key, entry_type, actor_type,
                 actor_id, actor_name, summary, details, occurred_at)
            VALUES (%s, %s, 'false_negative_reported', 'human', %s, %s,
                    %s, %s, %s)
        """, (
            incident_id, idempotency_key, str(actor['id'])[:100],
            str(actor['name'])[:150], f'Falso negativo reportado: {title}'[:300],
            json.dumps({
                'classification_reason': reason,
                'notes': notes,
                'incident_type': incident_type,
                'severity': severity,
            }, ensure_ascii=False), occurred_at,
        ))
        cursor.execute('SELECT * FROM monitoramento.incidents WHERE id = %s', (incident_id,))
        result = serialize_record(cursor.fetchone())
        result['idempotent_replay'] = False
        if owns_connection:
            conn.commit()
        return result
    except Exception:
        if owns_connection:
            conn.rollback()
        raise
    finally:
        cursor.close()
        if owns_connection:
            conn.close()

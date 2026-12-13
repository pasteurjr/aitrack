"""Triagem transacional das evidências de cerca, com autoria confiável."""

import json
from uuid import NAMESPACE_URL, uuid5

from .audit_service import record_event
from .incident_correlator import correlate_geofence_event
from .incident_db import serialize_record
from .monitor_db import get_connection
from .tenant_scope import current_tenant_id, trusted_actor


class ReviewConflict(ValueError):
    pass


REVIEW_SELECT = """
    SELECT r.*, f.tenant_id, f.nome AS fence_name, COALESCE(r.rule_applied,f.regra) AS regra,
           f.id AS geofence_id, s.assignment_id, s.vehicle_id, s.driver_id,
           s.subject_type, v.placa
      FROM monitoramento.geofence_crossing_reviews r
      JOIN monitoramento.geofence_target_states s ON s.id=r.state_id
      JOIN monitoramento.geofences f ON f.id=(
          SELECT geofence_id FROM monitoramento.geofence_versions WHERE id=r.geometry_version_id
      )
 LEFT JOIN monitoramento.veiculos v ON v.id=s.vehicle_id
"""


def list_reviews(status='pending', limit=100):
    if status not in {'pending', 'confirmed', 'discarded', 'all'}:
        raise ValueError('Estado de revisão inválido')
    if not 1 <= limit <= 200:
        raise ValueError('Limite de revisões inválido')
    conn = get_connection()
    cursor = conn.cursor(dictionary=True)
    try:
        filters = ' WHERE f.tenant_id=%s'
        params = [current_tenant_id()]
        if status != 'all':
            filters += ' AND r.status=%s'
            params.append(status)
        cursor.execute(REVIEW_SELECT + filters + ' ORDER BY r.id DESC LIMIT %s', (*params, limit))
        return [serialize_record(row) for row in cursor.fetchall()]
    finally:
        cursor.close()
        conn.close()


def decide_review(review_id, payload, *, connection=None, tenant_id=None, actor=None, agent_run_id=None):
    outcome = payload.get('outcome')
    reason = str(payload.get('reason') or '').strip()
    key = str(payload.get('idempotency_key') or '').strip()
    version = payload.get('expected_version')
    if outcome not in {'confirmed', 'discarded'} or not 5 <= len(reason) <= 1000:
        raise ValueError('Informe decisão e motivo com 5 a 1000 caracteres')
    if not key or len(key) > 150 or type(version) is not int or version < 1:
        raise ValueError('Chave de idempotência e versão são obrigatórias')
    tenant_id = tenant_id or current_tenant_id()
    actor = actor or trusted_actor()
    owns = connection is None
    conn = connection or get_connection()
    cursor = conn.cursor(dictionary=True)
    try:
        if owns:
            conn.start_transaction()
        cursor.execute(REVIEW_SELECT + ' WHERE r.id=%s AND f.tenant_id=%s FOR UPDATE', (review_id, tenant_id))
        review = cursor.fetchone()
        if not review:
            raise LookupError('Revisão não encontrada')
        if review['status'] != 'pending':
            if (review['decision_key'] == key and review['status'] == outcome
                    and review['decision_reason'] == reason and review['decided_by'] == actor['id']):
                return {**serialize_record(review), 'idempotent_replay': True}
            raise ReviewConflict('A revisão já foi decidida. Atualize a lista.')
        if review['version'] != version:
            raise ReviewConflict('A revisão foi atualizada. Recarregue a lista.')
        vehicle_id = review['vehicle_id']
        if outcome == 'confirmed' and vehicle_id is None:
            cursor.execute("""
                SELECT vehicle_id FROM monitoramento.veiculo_motorista_vinculos
                 WHERE driver_id=%s AND valido_desde<=%s
                   AND (valido_ate IS NULL OR valido_ate>=%s)
                 LIMIT 2
            """, (review['driver_id'], review['observed_at'], review['observed_at']))
            links = cursor.fetchall()
            if len(links) != 1:
                raise ValueError('Vínculo do motorista com o veículo exige revisão cadastral')
            vehicle_id = links[0]['vehicle_id']
        incident_id = None
        if outcome == 'confirmed':
            if review['rule_applied'] is None:
                raise ValueError('Evidência antiga sem regra registrada exige nova comprovação')
            event_id = str(uuid5(NAMESPACE_URL, f'aitrack:crossing-review:{review_id}'))
            result = correlate_geofence_event(cursor, {
                'public_id': event_id, 'violation_episode_id': event_id,
                'vehicle_id': vehicle_id, 'driver_id': review['driver_id'],
                'assignment_id': review['assignment_id'], 'geofence_id': review['geofence_id'],
                'geometry_version_id': review['geometry_version_id'], 'source': review['source_code'],
                'event_type': 'geofence_exit' if review['regra'] == 'allowed' else 'geofence_entry',
                'crossing_direction': 'inside_to_outside' if review['regra'] == 'allowed' else 'outside_to_inside',
                'rule_applied': review['regra'], 'subject_type': review['subject_type'],
                'latitude': float(review['latitude']), 'longitude': float(review['longitude']),
                'observed_at': review['observed_at'], 'review_id': review_id,
                'confirmation_actor_type': actor['type'], 'confirmation_reason': reason,
            })
            if result['status'] != 'correlated':
                raise ValueError('Não foi possível vincular a revisão ao incidente')
            incident_id = result['incident_id']
            cursor.execute("""
                INSERT INTO monitoramento.incident_timeline
                    (incident_id,idempotency_key,entry_type,actor_type,actor_id,actor_name,
                     summary,details,occurred_at)
                VALUES (%s,%s,'crossing_review_decided',%s,%s,%s,%s,%s,CURRENT_TIMESTAMP(6))
            """, (incident_id, f'crossing-review:{review_id}:decision', actor['type'], actor['id'],
                  actor['name'], 'Evidência de cerca confirmada após revisão',
                  json.dumps({'review_id': review_id, 'reason': reason, 'agent_run_id': agent_run_id})))
        cursor.execute("""
            UPDATE monitoramento.geofence_crossing_reviews
               SET status=%s, version=version+1, decision_reason=%s, decided_by=%s,
                   decided_name=%s, decided_type=%s, decided_at=CURRENT_TIMESTAMP(6),
                   incident_id=%s, agent_run_id=%s, decision_key=%s
             WHERE id=%s AND version=%s
        """, (outcome, reason, actor['id'], actor['name'], actor['type'], incident_id,
              agent_run_id, key, review_id, version))
        cursor.execute(REVIEW_SELECT + ' WHERE r.id=%s AND f.tenant_id=%s', (review_id, tenant_id))
        result = serialize_record(cursor.fetchone())
        record_event({
            'tenant_id': tenant_id, 'actor_type': actor['type'],
            'actor_public_id': actor['id'], 'actor_display': actor['name'],
            'action': f'geofence.review.{outcome}', 'resource_type': 'geofence_review',
            'resource_public_id': str(review_id), 'before': review, 'after': result,
            'reason': reason, 'correlation_id': f'crossing-review:{review_id}',
        }, connection=conn)
        if owns:
            conn.commit()
        return {**result, 'idempotent_replay': False}
    except Exception:
        if owns:
            conn.rollback()
        raise
    finally:
        cursor.close()
        if owns:
            conn.close()

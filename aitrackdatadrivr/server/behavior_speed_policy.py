"""Limite operacional cadastrado por empresa e veículo canônico."""

import json
import logging

from .incident_correlator import find_behavior_vehicles
from .tenant_access import source_tenant


POLICY_KEY = 'vehicle-speed-limit'
DETECTOR_TYPE = 'speeding'
logger = logging.getLogger(__name__)


def validate_limit(value):
    if isinstance(value, bool) or not isinstance(value, (int, float)) or not 5 <= value <= 250:
        raise ValueError('limit_kmh deve estar entre 5 e 250')
    return float(value)


def load_vehicle_speed_limit(cursor, source, telemetry):
    external_id = telemetry.get('device_id') if source == 'tracker' else telemetry.get('codusu')
    if not external_id:
        return None
    tenant = source_tenant(cursor, source, external_id)
    if tenant is None:
        return None
    vehicles = find_behavior_vehicles(cursor, telemetry, source, active_at=telemetry['timestamp'])
    if len(vehicles) != 1:
        return None
    scope_ref = f'{tenant}:{vehicles[0]["id"]}'
    cursor.execute("""
        SELECT id,version_number,parameters_json FROM monitoramento.detector_policies
         WHERE active_key=%s AND detector_type=%s
    """, (f'{POLICY_KEY}:vehicle:{scope_ref}', DETECTOR_TYPE))
    policy = cursor.fetchone()
    if not policy:
        return None
    try:
        limit = validate_limit(json.loads(policy['parameters_json']).get('limit_kmh'))
    except (AttributeError, ValueError):
        logger.warning('Limite operacional inválido na política %s', policy['id'])
        return None
    return {
        'speed_limit': limit,
        'speed_limit_policy_id': policy['id'],
        'speed_limit_policy_version': policy['version_number'],
    }

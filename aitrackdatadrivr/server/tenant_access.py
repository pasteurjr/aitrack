"""Restrições para comparar identificadores persistidos com vínculos da empresa."""

import mysql.connector

from .db_config import database_config
from .tenant_scope import current_tenant_id


def binding_exists(source, external_type, expression, *, tenant_expression='%s'):
    # As expressões são aliases SQL definidos pelo chamador, nunca dados HTTP.
    fields = {
        'tracker': ('tracker', 'device_id'),
        'dirijabem': ('dirijabem', 'user_id'),
    }
    if (source, external_type) != fields[source]:
        raise ValueError('Tipo de vínculo inválido')
    return f"""EXISTS (
        SELECT 1 FROM monitoramento.tenant_source_bindings ownership
         WHERE ownership.tenant_id={tenant_expression} AND ownership.source_code='{source}'
           AND ownership.external_type='{external_type}' AND ownership.status='active'
           AND ownership.external_value=CONVERT({expression} USING utf8mb4) COLLATE utf8mb4_unicode_ci
    )"""


def driver_scope(expression):
    return f"""EXISTS (
        SELECT 1 FROM monitoramento.motorista_identidades mi_scope
         WHERE mi_scope.driver_id={expression} AND mi_scope.fonte_codigo='dirijabem'
           AND mi_scope.tipo_identidade='user_id' AND mi_scope.ativo=TRUE
           AND {binding_exists('dirijabem', 'user_id', 'mi_scope.valor_externo')}
    )"""


def vehicle_scope(expression, source=None):
    tracker = f"""EXISTS (
        SELECT 1 FROM monitoramento.veiculo_identidades vi_scope
         WHERE vi_scope.vehicle_id={expression} AND vi_scope.fonte_codigo='tracker'
           AND vi_scope.tipo_identidade='device_id' AND vi_scope.ativo=TRUE
           AND {binding_exists('tracker', 'device_id', 'vi_scope.valor_externo')}
    )"""
    driver = f"""EXISTS (
        SELECT 1 FROM monitoramento.veiculo_motorista_vinculos vmv_scope
         WHERE vmv_scope.vehicle_id={expression} AND vmv_scope.fonte_codigo='dirijabem'
           AND vmv_scope.valido_desde<=CURRENT_TIMESTAMP(6)
           AND (vmv_scope.valido_ate IS NULL OR vmv_scope.valido_ate>=CURRENT_TIMESTAMP(6))
           AND {driver_scope('vmv_scope.driver_id')}
    )"""
    if source == 'tracker':
        return tracker
    if source == 'dirijabem':
        return driver
    return f'({tracker} OR {driver})'


def tracker_devices_for_request():
    tenant_id = current_tenant_id(required=False)
    if tenant_id is None:
        return None
    with mysql.connector.connect(**database_config()) as conn, conn.cursor() as cursor:
        cursor.execute("""
            SELECT external_value FROM monitoramento.tenant_source_bindings
             WHERE tenant_id=%s AND source_code='tracker' AND external_type='device_id'
               AND status='active'
        """, (tenant_id,))
        return {row[0] for row in cursor.fetchall()}


def source_id_visible(source, external_id):
    tenant_id = current_tenant_id(required=False)
    if tenant_id is None:
        return True
    external_type = 'device_id' if source == 'tracker' else 'user_id'
    with mysql.connector.connect(**database_config()) as conn, conn.cursor() as cursor:
        cursor.execute(f"SELECT {binding_exists(source, external_type, '%s')}",
                       (tenant_id, str(external_id)))
        return bool(cursor.fetchone()[0])


def canonical_vehicle_visible(vehicle_id, source=None):
    tenant_id = current_tenant_id(required=False)
    if tenant_id is None:
        return True
    with mysql.connector.connect(**database_config()) as conn, conn.cursor() as cursor:
        cursor.execute(f"""SELECT 1 FROM monitoramento.veiculos v
                             WHERE v.id=%s AND v.ativo=TRUE AND v.merged_into_id IS NULL
                               AND {vehicle_scope('v.id', source)}""",
                       (vehicle_id, *((tenant_id,) if source else (tenant_id, tenant_id))))
        return cursor.fetchone() is not None


def source_tenant(cursor, source, external_id):
    """Resolve o vínculo ativo da identidade externa na transação da ingestão."""
    if external_id is None:
        return None
    identity_type = 'device_id' if source == 'tracker' else 'user_id'
    identity = str(external_id)
    cursor.execute("""
        SELECT binding.tenant_id
          FROM monitoramento.tenant_source_bindings binding
          JOIN monitoramento.tenants tenant ON tenant.id = binding.tenant_id
         WHERE binding.source_code = %s AND binding.external_type = %s
           AND binding.external_value = %s AND binding.status = 'active'
           AND tenant.status = 'active'
         LOCK IN SHARE MODE
    """, (source, identity_type, identity))
    row = cursor.fetchone()
    return row['tenant_id'] if row else None

"""Leitura gradual da identidade operacional com fallback observável."""

import logging
import os
import re
from typing import Callable, Dict, List, Optional

from .monitor_db import get_connection
from .tenant_access import binding_exists
from .tenant_scope import current_tenant_id


logger = logging.getLogger(__name__)
VALID_READ_MODES = {'legacy', 'shadow', 'operational'}


def configured_read_mode() -> str:
    mode = os.getenv('AITRACK_IDENTITY_READ_MODEL', 'operational').strip().lower()
    if mode not in VALID_READ_MODES:
        logger.warning(
            'AITRACK_IDENTITY_READ_MODEL=%r inválido; usando operational', mode,
        )
        return 'operational'
    return mode


def legacy_vehicle_records() -> List[Dict]:
    conn = get_connection()
    cursor = conn.cursor(dictionary=True)
    try:
        cursor.execute("""
            SELECT vu.id, vu.device_id, v.VEICOD AS veicod, vu.codusu,
                   vu.placa, vu.tipo, vu.descricao, vu.ativo
              FROM tracker.veiculo_unificado vu
         LEFT JOIN tracker.veiculos v ON v.VEI_DEVICE_ID = vu.device_id
             WHERE vu.ativo = TRUE
             ORDER BY vu.placa, vu.id
        """)
        return cursor.fetchall()
    finally:
        cursor.close()
        conn.close()


def operational_vehicle_records() -> List[Dict]:
    conn = get_connection()
    cursor = conn.cursor(dictionary=True)
    try:
        cursor.execute("""
            SELECT v.id,
                   (SELECT vi.valor_externo
                      FROM monitoramento.veiculo_identidades vi
                     WHERE vi.vehicle_id = v.id
                       AND vi.fonte_codigo = 'tracker'
                       AND vi.tipo_identidade = 'device_id'
                       AND vi.ativo = TRUE
                     ORDER BY vi.principal DESC, vi.id
                     LIMIT 1) AS device_id,
                   (SELECT CAST(vi.valor_externo AS UNSIGNED)
                      FROM monitoramento.veiculo_identidades vi
                     WHERE vi.vehicle_id = v.id
                       AND vi.fonte_codigo = 'tracker'
                       AND vi.tipo_identidade = 'vehicle_id'
                       AND vi.ativo = TRUE
                     ORDER BY vi.principal DESC, vi.id
                     LIMIT 1) AS veicod,
                   (SELECT CAST(mi.valor_externo AS UNSIGNED)
                      FROM monitoramento.veiculo_motorista_vinculos vmv
                      JOIN monitoramento.motorista_identidades mi
                        ON mi.driver_id = vmv.driver_id
                       AND mi.fonte_codigo = 'dirijabem'
                       AND mi.tipo_identidade = 'user_id'
                       AND mi.ativo = TRUE
                     WHERE vmv.vehicle_id = v.id
                     ORDER BY COALESCE(vmv.valido_ate, '9999-12-31') DESC,
                              vmv.valido_desde DESC, vmv.id DESC
                     LIMIT 1) AS codusu,
                   v.placa,
                   CASE
                     WHEN EXISTS (
                       SELECT 1 FROM monitoramento.veiculo_identidades vi
                        WHERE vi.vehicle_id = v.id
                          AND vi.fonte_codigo = 'tracker'
                          AND vi.ativo = TRUE
                     ) AND EXISTS (
                       SELECT 1 FROM monitoramento.veiculo_motorista_vinculos vmv
                        WHERE vmv.vehicle_id = v.id
                          AND vmv.fonte_codigo = 'dirijabem'
                     ) THEN 'both'
                     WHEN EXISTS (
                       SELECT 1 FROM monitoramento.veiculo_identidades vi
                        WHERE vi.vehicle_id = v.id
                          AND vi.fonte_codigo = 'tracker'
                          AND vi.ativo = TRUE
                     ) THEN 'tracker_only'
                     ELSE 'app_only'
                   END AS tipo,
                   v.descricao,
                   v.ativo
              FROM monitoramento.veiculos v
             WHERE v.ativo = TRUE AND v.merged_into_id IS NULL
             ORDER BY v.placa, v.id
        """)
        return cursor.fetchall()
    finally:
        cursor.close()
        conn.close()


def _normalized_plates(records: List[Dict]) -> set:
    return {
        re.sub(r'[^A-Z0-9]', '', str(record['placa']).upper())
        for record in records
        if record.get('placa')
    }


def tenant_vehicle_records(tenant_id):
    """Projeta apenas as identidades autorizadas, inclusive em um veículo misto."""
    with get_connection() as conn, conn.cursor(dictionary=True) as cursor:
        cursor.execute(f"""
            SELECT v.id, v.placa, v.descricao, v.ativo,
                   (SELECT vi.valor_externo FROM monitoramento.veiculo_identidades vi
                     WHERE vi.vehicle_id=v.id AND vi.fonte_codigo='tracker'
                       AND vi.tipo_identidade='device_id' AND vi.ativo=TRUE
                       AND {binding_exists('tracker', 'device_id', 'vi.valor_externo')}
                     ORDER BY vi.principal DESC, vi.id LIMIT 1) device_id,
                   (SELECT CAST(mi.valor_externo AS UNSIGNED)
                      FROM monitoramento.veiculo_motorista_vinculos vmv
                      JOIN monitoramento.motorista_identidades mi ON mi.driver_id=vmv.driver_id
                      JOIN monitoramento.motoristas m ON m.id=mi.driver_id AND m.ativo=TRUE
                     WHERE vmv.vehicle_id=v.id AND vmv.fonte_codigo='dirijabem'
                       AND vmv.valido_desde<=CURRENT_TIMESTAMP(6)
                       AND (vmv.valido_ate IS NULL OR vmv.valido_ate>=CURRENT_TIMESTAMP(6))
                       AND mi.fonte_codigo='dirijabem' AND mi.tipo_identidade='user_id' AND mi.ativo=TRUE
                       AND {binding_exists('dirijabem', 'user_id', 'mi.valor_externo')}
                     ORDER BY vmv.valido_desde DESC, vmv.id DESC, mi.id LIMIT 1) codusu
              FROM monitoramento.veiculos v
             WHERE v.ativo=TRUE AND v.merged_into_id IS NULL
            HAVING device_id IS NOT NULL OR codusu IS NOT NULL
             ORDER BY v.placa,v.id
        """, (tenant_id, tenant_id))
        records = cursor.fetchall()
        for record in records:
            device = record['device_id']
            record['tipo'] = ('both' if record['codusu'] else 'tracker_only') if device else 'app_only'
            record['veicod'] = None
        devices = [record['device_id'] for record in records if record['device_id']]
        if devices:
            placeholders = ','.join(['%s'] * len(devices))
            cursor.execute(f"""SELECT VEI_DEVICE_ID, MIN(VEICOD) AS veicod
                                 FROM tracker.veiculos WHERE VEI_DEVICE_ID IN ({placeholders})
                                GROUP BY VEI_DEVICE_ID""", tuple(devices))
            legacy_ids = {row['VEI_DEVICE_ID']: row['veicod'] for row in cursor.fetchall()}
            for record in records:
                record['veicod'] = legacy_ids.get(record['device_id'])
        return records


def compare_read_models(legacy: List[Dict], operational: List[Dict]) -> Dict:
    legacy_plates = _normalized_plates(legacy)
    operational_plates = _normalized_plates(operational)
    return {
        'legacy_total': len(legacy),
        'operational_total': len(operational),
        'common_plates': len(legacy_plates & operational_plates),
        'only_legacy': len(legacy_plates - operational_plates),
        'only_operational': len(operational_plates - legacy_plates),
    }


def get_unified_vehicle_records(
    mode: Optional[str] = None,
    legacy_loader: Callable[[], List[Dict]] = legacy_vehicle_records,
    operational_loader: Callable[[], List[Dict]] = operational_vehicle_records,
) -> List[Dict]:
    """Seleciona o read model sem esconder falhas ou quebrar contratos legados."""
    tenant_id = current_tenant_id(required=False)
    if tenant_id is not None:
        return tenant_vehicle_records(tenant_id)
    mode = mode or configured_read_mode()
    if mode not in VALID_READ_MODES:
        raise ValueError(f'Modo de identidade inválido: {mode}')
    if mode == 'legacy':
        return legacy_loader()

    try:
        operational = operational_loader()
    except Exception:
        if mode == 'operational' and os.getenv(
            'AITRACK_IDENTITY_ALLOW_FALLBACK', '0',
        ).strip().lower() not in {'1', 'true', 'yes'}:
            raise
        logger.exception(
            'Read model operacional indisponível; usando identidade legada',
        )
        return legacy_loader()

    if mode == 'operational':
        return operational

    legacy = legacy_loader()
    comparison = compare_read_models(legacy, operational)
    logger.info('Comparação dos read models de identidade: %s', comparison)
    return legacy

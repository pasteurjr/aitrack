"""Consome posições Dirija Bem para cercas e detecção comportamental."""

import logging
from math import isfinite
import os
import time
from datetime import datetime

from .behavioral_engine import HARSH_ACCEL_THRESHOLD_MS2, HARSH_BRAKE_THRESHOLD_MS2
from .geofence_engine import evaluate_dirijabem_position
from .incident_correlator import correlate_episode
from .monitor_db import get_connection
from .offline_detector import record_source_success


LOGGER = logging.getLogger(__name__)
SOURCE = 'dirijabem'
STREAM = 'localizacaodados_geofences'
POLL_SECONDS = max(0.2, float(os.getenv('DIRIJABEM_GEOFENCE_POLL_SECONDS', '1')))
BATCH_SIZE = max(1, min(1000, int(os.getenv('DIRIJABEM_GEOFENCE_BATCH_SIZE', '200'))))
REWIND_IDS = max(BATCH_SIZE, int(os.getenv('DIRIJABEM_GEOFENCE_REWIND_IDS', '10000')))
MAX_FAILURE_ATTEMPTS = max(1, int(os.getenv('DIRIJABEM_GEOFENCE_MAX_FAILURES', '3')))


def rewind_start(offset: int, window: int = REWIND_IDS) -> int:
    """Watermark conservador para capturar commits fora da ordem do AUTO_INCREMENT."""
    return max(0, int(offset) - max(1, int(window)))


def _load_or_initialize_offset(cursor) -> int:
    cursor.execute("""
        SELECT last_external_id
          FROM monitoramento.source_ingestion_offsets
         WHERE source_code = %s AND stream_name = %s
    """, (SOURCE, STREAM))
    row = cursor.fetchone()
    if row:
        return int(row['last_external_id'])
    # O cursor começa no maior ID; a leitura abaixo limita a revisão ao
    # intervalo de sobreposição reservado a commits fora de ordem.
    cursor.execute(
        'SELECT COALESCE(MAX(LOCDADCOD), 0) AS latest_id '
        'FROM dirijabem.localizacaodados',
    )
    offset = int(cursor.fetchone()['latest_id'])
    cursor.execute("""
        INSERT INTO monitoramento.source_ingestion_offsets
            (source_code, stream_name, last_external_id)
        VALUES (%s, %s, %s)
    """, (SOURCE, STREAM, offset))
    return offset


def _behavior_event(row):
    # VELATU é km/h. A unidade dos acelerômetros legados ainda não foi
    # confirmada. Usa-se a diferença de velocidade em duas amostras da viagem.
    if not row['recent_sample'] or row['previous_at'] is None:
        return None
    if row['speed_kmh'] is None or row['previous_speed_kmh'] is None:
        return None
    speed = float(row['speed_kmh'])
    previous_speed = float(row['previous_speed_kmh'])
    if not all(isfinite(v) and 0 <= v <= 250 for v in (speed, previous_speed)):
        return None
    elapsed = (row['observed_at'] - row['previous_at']).total_seconds()
    if not 1 <= elapsed <= 10:
        return None
    delta = speed - previous_speed
    acceleration = delta / 3.6 / elapsed
    if delta >= 10 and acceleration > HARSH_ACCEL_THRESHOLD_MS2:
        event_type = 'harsh_accel'
    elif delta <= -10 and acceleration < -HARSH_BRAKE_THRESHOLD_MS2:
        event_type = 'harsh_brake'
    else:
        return None
    return {
        'source': SOURCE,
        'source_record_id': row['position_id'],
        'episode_id': f"dirijabem:{row['position_id']}:{event_type}",
        'trip_id': row['trip_id'],
        'codusu': row['user_id'],
        'placa': row['plate'],
        'type': event_type,
        'severity': 'high' if abs(delta) >= 30 else 'medium',
        'timestamp': row['observed_at'],
        'lat': row['latitude'],
        'lon': row['longitude'],
        'speed_before': previous_speed,
        'speed_after': speed,
        'elapsed_seconds': elapsed,
        'acceleration_ms2': round(acceleration, 3),
    }


def poll_once() -> int:
    """Processa um lote em ordem de PK e retorna a quantidade consumida."""
    conn = get_connection()
    cursor = conn.cursor(dictionary=True)
    try:
        offset = _load_or_initialize_offset(cursor)
        conn.commit()
        start_id = rewind_start(offset)
        cursor.execute("""
            SELECT l.LOCDADCOD AS position_id, l.DATAHORA AS observed_at,
                   ST_X(l.coords) AS longitude, ST_Y(l.coords) AS latitude,
                   v.CODUSU AS user_id, v.PLACA AS plate, l.CODVIA AS trip_id,
                   l.VELATU AS speed_kmh, p.VELATU AS previous_speed_kmh,
                   p.DATAHORA AS previous_at,
                   l.DATAHORA BETWEEN NOW() - INTERVAL 5 MINUTE
                                  AND NOW() + INTERVAL 30 SECOND AS recent_sample
              FROM dirijabem.localizacaodados l
              JOIN dirijabem.viagem v ON v.CODVIA = l.CODVIA
         LEFT JOIN dirijabem.localizacaodados p
                ON p.LOCDADCOD = (
                    SELECT prior.LOCDADCOD FROM dirijabem.localizacaodados prior
                     WHERE prior.CODVIA = l.CODVIA AND prior.LOCDADCOD < l.LOCDADCOD
                     ORDER BY prior.LOCDADCOD DESC LIMIT 1
                )
         LEFT JOIN monitoramento.source_position_receipts r
                ON r.source_code = %s
               AND r.external_position_id =
                   (CAST(l.LOCDADCOD AS CHAR) COLLATE utf8mb4_unicode_ci)
             WHERE l.LOCDADCOD > %s AND l.coords IS NOT NULL
               AND r.external_position_id IS NULL
             ORDER BY l.LOCDADCOD
             LIMIT %s
        """, (SOURCE, start_id, BATCH_SIZE))
        rows = cursor.fetchall()
        conn.commit()
        last_processed = offset
        last_success = None
        for row in rows:
            received_at = datetime.now()
            try:
                event = _behavior_event(row)
                if event is not None:
                    result = correlate_episode(cursor, event)
                    # A cerca usa outra conexão. Confirma a evidência antes
                    # de ela gravar o recibo compartilhado da posição.
                    conn.commit()
                    if result['status'] == 'ignored':
                        LOGGER.info('Posição Dirija Bem %s sem incidente: %s',
                                    row['position_id'], result['reason'])
                evaluate_dirijabem_position(
                    user_id=row['user_id'],
                    longitude=row['longitude'],
                    latitude=row['latitude'],
                    observed_at=row['observed_at'],
                    plate=row['plate'],
                    received_at=received_at,
                    external_position_id=row['position_id'],
                    speed_kmh=row['speed_kmh'],
                )
                cursor.execute("""
                    INSERT INTO monitoramento.source_position_receipts
                        (source_code, external_position_id, received_at)
                    VALUES (%s, %s, %s)
                    ON DUPLICATE KEY UPDATE external_position_id = external_position_id
                """, (SOURCE, str(row['position_id']), received_at))
                cursor.execute("""
                    DELETE FROM monitoramento.source_ingestion_failures
                     WHERE source_code = %s AND stream_name = %s
                       AND external_position_id = %s
                """, (SOURCE, STREAM, str(row['position_id'])))
                if row['recent_sample']:
                    last_success = received_at
            except Exception as error:
                conn.rollback()
                LOGGER.exception('Posição Dirija Bem %s falhou', row['position_id'])
                cursor.execute("""
                    INSERT INTO monitoramento.source_ingestion_failures
                        (source_code, stream_name, external_position_id, last_error)
                    VALUES (%s, %s, %s, %s)
                    ON DUPLICATE KEY UPDATE
                        attempts = attempts + 1,
                        last_error = VALUES(last_error),
                        last_failed_at = CURRENT_TIMESTAMP(6)
                """, (SOURCE, STREAM, str(row['position_id']), str(error)[:1000]))
                cursor.execute("""
                    SELECT attempts FROM monitoramento.source_ingestion_failures
                     WHERE source_code = %s AND stream_name = %s
                       AND external_position_id = %s
                """, (SOURCE, STREAM, str(row['position_id'])))
                if int(cursor.fetchone()['attempts']) >= MAX_FAILURE_ATTEMPTS:
                    cursor.execute("""
                        UPDATE monitoramento.source_ingestion_failures
                           SET status = 'quarantined'
                         WHERE source_code = %s AND stream_name = %s
                           AND external_position_id = %s
                    """, (SOURCE, STREAM, str(row['position_id'])))
                    cursor.execute("""
                        INSERT INTO monitoramento.source_position_receipts
                            (source_code, external_position_id, received_at)
                        VALUES (%s, %s, %s)
                        ON DUPLICATE KEY UPDATE external_position_id = external_position_id
                    """, (SOURCE, str(row['position_id']), received_at))
            conn.commit()
            last_processed = max(last_processed, int(row['position_id']))
        if last_success is not None:
            record_source_success(cursor, SOURCE, last_success)
        if last_processed != offset:
            cursor.execute("""
                UPDATE monitoramento.source_ingestion_offsets
                   SET last_external_id = %s
                 WHERE source_code = %s AND stream_name = %s
                   AND last_external_id <= %s
            """, (last_processed, SOURCE, STREAM, last_processed))
        cursor.execute("""
            DELETE FROM monitoramento.source_position_receipts
             WHERE source_code = %s
               AND external_position_id REGEXP '^[0-9]+$'
               AND CAST(external_position_id AS UNSIGNED) <= %s
        """, (SOURCE, rewind_start(last_processed)))
        conn.commit()
        return len(rows)
    except Exception:
        conn.rollback()
        raise
    finally:
        cursor.close()
        conn.close()


def run_forever() -> None:
    LOGGER.info('Ingestor de cercas Dirija Bem iniciado')
    while True:
        try:
            processed = poll_once()
            if processed >= BATCH_SIZE:
                continue
        except Exception:
            LOGGER.exception('Falha no consumo de posições Dirija Bem; nova tentativa agendada')
        time.sleep(POLL_SECONDS)

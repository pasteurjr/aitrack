"""Consome posições Dirija Bem para cercas e detecção comportamental."""

import logging
from math import isfinite
import os
import time
from datetime import datetime
from dataclasses import dataclass

from .behavioral_engine import (
    HARSH_ACCEL_THRESHOLD_MS2, HARSH_BRAKE_THRESHOLD_MS2,
    SHARP_TURN_THRESHOLD_DEG_PER_SEC, speed_release_limit, valid_speed,
)
from .behavior_speed_policy import load_vehicle_speed_limit
from .geofence_engine import evaluate_dirijabem_position
from .incident_correlator import correlate_episode
from .monitor_db import get_connection
from .offline_detector import record_source_success
from .runtime_environment import build_runtime_environment


LOGGER = logging.getLogger(__name__)
SOURCE = 'dirijabem'
STREAM = 'localizacaodados_geofences'
POLL_SECONDS = max(0.2, float(os.getenv('DIRIJABEM_GEOFENCE_POLL_SECONDS', '1')))
BATCH_SIZE = max(1, min(1000, int(os.getenv('DIRIJABEM_GEOFENCE_BATCH_SIZE', '200'))))
REWIND_IDS = max(BATCH_SIZE, int(os.getenv('DIRIJABEM_GEOFENCE_REWIND_IDS', '10000')))
IDLE_SECONDS = max(5.0, float(os.getenv('DIRIJABEM_GEOFENCE_IDLE_SECONDS', '10')))
REPLAY_SECONDS = max(30.0, float(os.getenv('DIRIJABEM_GEOFENCE_REPLAY_SECONDS', '60')))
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
    if row['previous_at'] is None:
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
    return _event(row, event_type, 'high' if abs(delta) >= 30 else 'medium', {
        'speed_before': previous_speed, 'speed_after': speed,
        'elapsed_seconds': elapsed, 'acceleration_ms2': round(acceleration, 3),
    })


def _historical_behavior(cursor, row):
    # A ordem de gravação pode divergir da ordem das observações na viagem.
    cursor.execute("""
        SELECT VELATU AS previous_speed_kmh, DATAHORA AS previous_at
          FROM dirijabem.localizacaodados
         WHERE CODVIA=%s AND DATAHORA >= %s - INTERVAL 10 SECOND AND DATAHORA < %s
         ORDER BY DATAHORA DESC, LOCDADCOD DESC LIMIT 1
    """, (row['trip_id'], row['observed_at'], row['observed_at']))
    previous = cursor.fetchone()
    return _behavior_event({**row, **previous}) if previous else None


def _event(row, event_type, severity, measurements):
    return {
        'source': SOURCE, 'source_record_id': row['position_id'],
        'episode_id': f"dirijabem:{row['position_id']}:{event_type}",
        'trip_id': row['trip_id'], 'codusu': row['user_id'], 'placa': row['plate'],
        'type': event_type, 'severity': severity, 'timestamp': row['observed_at'],
        'lat': row['latitude'], 'lon': row['longitude'], **measurements,
    }


def _speeding_event(cursor, row, rule):
    if rule is None or not row['recent_sample']:
        return None
    speed = valid_speed(row['speed_kmh'])
    limit = rule['speed_limit']
    if speed is None or speed <= limit:
        return None
    previous = valid_speed(row.get('previous_speed_kmh'))
    previous_at = row.get('previous_at')
    if previous_at is not None:
        elapsed = (row['observed_at'] - previous_at).total_seconds()
        if elapsed <= 0 or (previous is not None and previous > limit):
            return None
        release = speed_release_limit(limit)
        if previous is not None and release <= previous <= limit:
            # Determina o lado anterior da banda diretamente pela viagem
            # persistida, inclusive quando o worker reinicia durante a faixa.
            cursor.execute("""
                SELECT VELATU AS speed_kmh FROM dirijabem.localizacaodados
                 WHERE CODVIA=%s AND LOCDADCOD<%s AND DATAHORA<%s
                   AND DATAHORA >= %s - INTERVAL 5 MINUTE
                   AND (VELATU<%s OR VELATU>%s)
                 ORDER BY LOCDADCOD DESC LIMIT 1
            """, (row['trip_id'], row['position_id'], row['observed_at'],
                  row['observed_at'], release, limit))
            last_outside_band = cursor.fetchone()
            if last_outside_band and last_outside_band['speed_kmh'] > limit:
                return None
    excess = speed - limit
    return _event(row, 'speeding', 'critical' if excess > 30 else 'high', {
        **rule, 'speed': speed, 'excess': excess,
    })


def _turn_rate(variation, start, end):
    if variation is None or start is None or end is None:
        return None
    angle = abs(float(variation))
    elapsed = (end - start).total_seconds()
    if not 0 <= angle <= 180 or not 1 <= elapsed <= 10:
        return None
    return angle / elapsed


def _simulated_turn_event(row):
    # VARDIRATU é variação em graus no simulador. As unidades do aparelho
    # Dirija Bem em campo ainda precisam de comprovação por protocolo.
    if not row['recent_sample']:
        return None
    speed = valid_speed(row['speed_kmh'])
    rate = _turn_rate(row['direction_variation'], row['previous_at'], row['observed_at'])
    if speed is None or speed <= 30 or rate is None or rate <= SHARP_TURN_THRESHOLD_DEG_PER_SEC:
        return None
    previous_speed = valid_speed(row['previous_speed_kmh'])
    previous_rate = _turn_rate(row['previous_direction_variation'], row['previous_previous_at'], row['previous_at'])
    if (previous_speed is not None and previous_speed > 30 and previous_rate is not None
            and previous_rate > SHARP_TURN_THRESHOLD_DEG_PER_SEC):
        return None
    angle = abs(float(row['direction_variation']))
    return _event(row, 'sharp_turn', 'high' if angle > 90 else 'medium', {
        'speed': speed, 'heading_change': angle, 'turn_rate_deg_per_sec': round(rate, 2),
        'direction_measurement': 'dirijabem_simulator_variation_deg',
    })


@dataclass
class ReplayState:
    next_at: float = 0
    cursor: int | None = None
    upper: int = 0


def _page_ids(cursor, after, upper=None):
    bound = ' AND LOCDADCOD <= %s' if upper is not None else ''
    params = (after, upper, BATCH_SIZE) if upper is not None else (after, BATCH_SIZE)
    cursor.execute(
        'SELECT LOCDADCOD AS scan_id FROM dirijabem.localizacaodados '
        'WHERE LOCDADCOD > %s' + bound + ' ORDER BY LOCDADCOD LIMIT %s',
        params,
    )
    return [int(row['scan_id']) for row in cursor.fetchall()]


def _pending_ids(cursor, ids):
    if not ids:
        return []
    placeholders = ','.join(['%s'] * len(ids))
    cursor.execute(
        'SELECT external_position_id FROM monitoramento.source_position_receipts '
        'WHERE source_code=%s AND external_position_id IN (' + placeholders + ')',
        (SOURCE, *(str(value) for value in ids)),
    )
    received = {int(row['external_position_id']) for row in cursor.fetchall()}
    return [value for value in ids if value not in received]


def poll_once(replay_state=None) -> int:
    """Processa um lote em ordem de PK e retorna a quantidade consumida."""
    conn = get_connection()
    cursor = conn.cursor(dictionary=True)
    try:
        offset = _load_or_initialize_offset(cursor)
        conn.commit()
        started = time.monotonic()
        ids = _page_ids(cursor, offset)
        replay = False
        if not ids:
            cursor.execute(
                'SELECT external_position_id FROM monitoramento.source_ingestion_failures '
                "WHERE source_code=%s AND stream_name=%s AND status='retry' "
                'ORDER BY last_failed_at LIMIT %s', (SOURCE, STREAM, BATCH_SIZE),
            )
            ids = sorted(int(row['external_position_id']) for row in cursor.fetchall())
        if not ids and replay_state is not None:
            now = time.monotonic()
            if replay_state.cursor is None and now >= replay_state.next_at:
                replay_state.cursor = rewind_start(offset)
                replay_state.upper = offset
            if replay_state.cursor is not None:
                # Forward progress may have pruned older receipts since this
                # replay started. Never replay outside the retained window.
                replay_state.cursor = max(replay_state.cursor, rewind_start(offset))
                replay = True
                ids = _page_ids(cursor, replay_state.cursor, replay_state.upper)
        pending = _pending_ids(cursor, ids)
        rows = []
        if pending:
            placeholders = ','.join(['%s'] * len(pending))
            cursor.execute("""
                SELECT l.LOCDADCOD AS position_id, l.DATAHORA AS observed_at,
                       ST_X(l.coords) AS longitude, ST_Y(l.coords) AS latitude,
                       v.CODUSU AS user_id, v.PLACA AS plate, l.CODVIA AS trip_id,
                       l.VELATU AS speed_kmh, p.VELATU AS previous_speed_kmh,
                       p.DATAHORA AS previous_at, pp.DATAHORA AS previous_previous_at,
                       l.VARDIRATU AS direction_variation, p.VARDIRATU AS previous_direction_variation,
                       l.DATAHORA BETWEEN NOW() - INTERVAL 5 MINUTE
                                      AND NOW() + INTERVAL 30 SECOND AS recent_sample,
                       l.DATAHORA >= NOW() - INTERVAL 24 HOUR
                         AND l.DATAHORA < NOW() - INTERVAL 5 MINUTE AS historical_sample
                  FROM dirijabem.localizacaodados l
                  JOIN dirijabem.viagem v ON v.CODVIA = l.CODVIA
             LEFT JOIN dirijabem.localizacaodados p
                    ON p.LOCDADCOD = (
                        SELECT prior.LOCDADCOD FROM dirijabem.localizacaodados prior
                         WHERE prior.CODVIA = l.CODVIA AND prior.LOCDADCOD < l.LOCDADCOD
                         ORDER BY prior.LOCDADCOD DESC LIMIT 1
                    )
             LEFT JOIN dirijabem.localizacaodados pp
                    ON pp.LOCDADCOD = (
                        SELECT prior.LOCDADCOD FROM dirijabem.localizacaodados prior
                         WHERE prior.CODVIA = l.CODVIA AND prior.LOCDADCOD < p.LOCDADCOD
                         ORDER BY prior.LOCDADCOD DESC LIMIT 1
                    )
                 WHERE l.LOCDADCOD IN (""" + placeholders + """) AND l.coords IS NOT NULL
                 ORDER BY l.LOCDADCOD
            """, tuple(pending))
            rows = cursor.fetchall()
        conn.commit()
        last_processed = offset
        last_success = None
        simulated_direction = build_runtime_environment()['mode'] == 'simulation'
        for row in rows:
            received_at = datetime.now()
            try:
                events = []
                if row['recent_sample']:
                    events.append(_behavior_event(row))
                    rule = load_vehicle_speed_limit(cursor, SOURCE, {
                        'codusu': row['user_id'], 'placa': row['plate'], 'timestamp': row['observed_at'],
                    })
                    events.append(_speeding_event(cursor, row, rule))
                    if simulated_direction:
                        events.append(_simulated_turn_event(row))
                elif row['historical_sample']:
                    events.append(_historical_behavior(cursor, row))
                for event in events:
                    if event is not None:
                        result = correlate_episode(
                            cursor, event,
                            historical_received_at=received_at if row['historical_sample'] else None,
                        )
                        if result['status'] == 'ignored':
                            LOGGER.info('Posição Dirija Bem %s sem incidente: %s',
                                        row['position_id'], result['reason'])
                # A cerca usa outra conexão e grava o recibo da posição.
                conn.commit()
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
        if ids and not replay:
            last_processed = max(last_processed, max(ids))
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
                 WHERE source_code=%s AND external_position_id REGEXP '^[0-9]+$'
                   AND CAST(external_position_id AS UNSIGNED) <= %s
            """, (SOURCE, rewind_start(last_processed)))
        conn.commit()
        if replay and replay_state is not None:
            if ids:
                replay_state.cursor = max(ids)
            if not ids or len(ids) < BATCH_SIZE or replay_state.cursor >= replay_state.upper:
                replay_state.cursor = None
                replay_state.next_at = time.monotonic() + REPLAY_SECONDS
        LOGGER.info(
            'DirijaBem poll offset=%s scanned=%s pending=%s processed=%s replay=%s elapsed_ms=%.1f',
            offset, len(ids), len(pending), len(rows), replay,
            (time.monotonic() - started) * 1000,
        )
        return len(rows)
    except Exception:
        conn.rollback()
        raise
    finally:
        cursor.close()
        conn.close()


def run_forever() -> None:
    LOGGER.info('Ingestor de cercas Dirija Bem iniciado')
    replay_state = ReplayState()
    while True:
        delay = IDLE_SECONDS
        try:
            processed = poll_once(replay_state)
            if processed >= BATCH_SIZE:
                delay = POLL_SECONDS
        except Exception:
            LOGGER.exception('Falha no consumo de posições Dirija Bem; nova tentativa agendada')
        time.sleep(delay)

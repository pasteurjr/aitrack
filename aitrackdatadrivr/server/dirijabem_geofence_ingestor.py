"""Consome posições Dirija Bem para cercas e detecção comportamental.

O consumo segue o cursor ``LOCDADCOD > último processado`` pela chave
primária, em lotes. IDs que ficaram para trás por commits fora de ordem
(buracos no AUTO_INCREMENT) e posições com falha são reconsultados só pelo
próprio ID. Os dois pontos anteriores de cada viagem ficam em memória, e o
intervalo entre consultas cresce enquanto não houver posição nova.
"""

from collections import OrderedDict
import logging
from math import isfinite
import os
import time
from datetime import datetime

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
MAX_IDLE_SECONDS = max(POLL_SECONDS, float(os.getenv('DIRIJABEM_GEOFENCE_MAX_IDLE_SECONDS', '10')))
BATCH_SIZE = max(1, min(1000, int(os.getenv('DIRIJABEM_GEOFENCE_BATCH_SIZE', '200'))))
MAX_FAILURE_ATTEMPTS = max(1, int(os.getenv('DIRIJABEM_GEOFENCE_MAX_FAILURES', '3')))
# Buraco de ID: tempo em que um ID pulado ainda pode aparecer por commit atrasado.
GAP_WINDOW_SECONDS = max(1.0, float(os.getenv('DIRIJABEM_GEOFENCE_GAP_WINDOW_SECONDS', '120')))
MAX_TRACKED_GAP = 1000
# Na partida, revisa os últimos IDs para recuperar buracos perdidos no reinício.
STARTUP_OVERLAP_IDS = max(0, int(os.getenv('DIRIJABEM_GEOFENCE_STARTUP_OVERLAP_IDS', '500')))
MAX_CACHED_TRIPS = 5000
RECEIPT_RETENTION_DAYS = max(1, int(os.getenv('DIRIJABEM_GEOFENCE_RECEIPT_DAYS', '7')))
RECEIPT_PURGE_SECONDS = 3600


class IngestorState:
    """Estado em memória de um consumidor contínuo; recriável sem perda."""

    def __init__(self):
        self.started = False
        self.next_expected = None
        self.gaps = {}
        self.trips = OrderedDict()
        self.batch_full = False

    def track_gaps(self, position_id: int, now: float) -> None:
        if self.next_expected is not None and position_id > self.next_expected:
            missing = range(self.next_expected, position_id)
            if len(missing) > MAX_TRACKED_GAP:
                LOGGER.warning('Salto de %s IDs antes de %s; só os %s últimos serão reconsultados',
                               len(missing), position_id, MAX_TRACKED_GAP)
                missing = range(position_id - MAX_TRACKED_GAP, position_id)
            for missing_id in missing:
                self.gaps.setdefault(missing_id, now)
        if self.next_expected is None or position_id >= self.next_expected:
            self.next_expected = position_id + 1

    def open_gaps(self, now: float):
        for gap_id, first_seen in list(self.gaps.items()):
            if now - first_seen > GAP_WINDOW_SECONDS:
                del self.gaps[gap_id]
        return sorted(self.gaps)

    def remember(self, trip_id, sample) -> None:
        self.trips[trip_id] = sample
        self.trips.move_to_end(trip_id)
        while len(self.trips) > MAX_CACHED_TRIPS:
            self.trips.popitem(last=False)


def _load_or_initialize_offset(cursor):
    """Retorna (offset, criado_agora)."""
    cursor.execute("""
        SELECT last_external_id
          FROM monitoramento.source_ingestion_offsets
         WHERE source_code = %s AND stream_name = %s
    """, (SOURCE, STREAM))
    row = cursor.fetchone()
    if row:
        return int(row['last_external_id']), False
    # O cursor começa no maior ID: o histórico anterior não é reprocessado.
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
    return offset, True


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




_POSITION_SELECT = """
    SELECT l.LOCDADCOD AS position_id, l.DATAHORA AS observed_at,
           ST_X(l.coords) AS longitude, ST_Y(l.coords) AS latitude,
           l.coords IS NOT NULL AS has_coords,
           v.CODUSU AS user_id, v.PLACA AS plate, l.CODVIA AS trip_id,
           l.VELATU AS speed_kmh, l.VARDIRATU AS direction_variation,
           l.DATAHORA BETWEEN NOW() - INTERVAL 5 MINUTE
                          AND NOW() + INTERVAL 30 SECOND AS recent_sample,
           l.DATAHORA >= NOW() - INTERVAL 24 HOUR
             AND l.DATAHORA < NOW() - INTERVAL 5 MINUTE AS historical_sample
      FROM dirijabem.localizacaodados l
 LEFT JOIN dirijabem.viagem v ON v.CODVIA = l.CODVIA
"""


def _placeholders(values) -> str:
    return ','.join(['%s'] * len(values))


def _positions_by_id(cursor, position_ids):
    if not position_ids:
        return []
    cursor.execute(
        _POSITION_SELECT + f' WHERE l.LOCDADCOD IN ({_placeholders(position_ids)})',
        tuple(position_ids),
    )
    return cursor.fetchall()


def _retry_ids(cursor):
    cursor.execute("""
        SELECT external_position_id FROM monitoramento.source_ingestion_failures
         WHERE source_code = %s AND stream_name = %s AND status = 'retry'
         ORDER BY last_failed_at LIMIT %s
    """, (SOURCE, STREAM, BATCH_SIZE))
    return [int(row['external_position_id']) for row in cursor.fetchall()
            if str(row['external_position_id']).isdigit()]


def _receipted(cursor, rows):
    ids = [str(row['position_id']) for row in rows]
    if not ids:
        return set()
    cursor.execute(f"""
        SELECT external_position_id FROM monitoramento.source_position_receipts
         WHERE source_code = %s AND external_position_id IN ({_placeholders(ids)})
    """, (SOURCE, *ids))
    return {int(row['external_position_id']) for row in cursor.fetchall()}


def _sample(row):
    return {'id': int(row['position_id']), 'at': row['observed_at'],
            'speed_kmh': row['speed_kmh'], 'direction_variation': row['direction_variation']}


def _attach_previous(cursor, state, row) -> None:
    """Anexa os dois pontos anteriores da viagem, pela memória ou pelo índice."""
    trip_id, position_id = row['trip_id'], int(row['position_id'])
    cached = state.trips.get(trip_id)
    if cached and cached[-1]['id'] < position_id:
        previous = cached[-1]
        before_previous = cached[-2] if len(cached) > 1 else None
    else:
        cursor.execute("""
            SELECT LOCDADCOD AS id, DATAHORA AS at, VELATU AS speed_kmh,
                   VARDIRATU AS direction_variation
              FROM dirijabem.localizacaodados
             WHERE CODVIA = %s AND LOCDADCOD < %s
             ORDER BY LOCDADCOD DESC LIMIT 2
        """, (trip_id, position_id))
        prior = cursor.fetchall()
        previous = prior[0] if prior else None
        before_previous = prior[1] if len(prior) > 1 else None
    row.update(
        previous_speed_kmh=previous['speed_kmh'] if previous else None,
        previous_at=previous['at'] if previous else None,
        previous_direction_variation=previous['direction_variation'] if previous else None,
        previous_previous_at=before_previous['at'] if before_previous else None,
    )
    if cached and cached[-1]['id'] > position_id:
        # Posição atrasada no meio da viagem: a memória deixa de ser contígua.
        state.trips.pop(trip_id, None)
    else:
        state.remember(trip_id, [item for item in (previous, _sample(row)) if item])


def _process_row(conn, cursor, row, simulated_direction):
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
        conn.commit()
        return received_at if row['recent_sample'] else None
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
        return None


def poll_once(conn=None, state=None) -> int:
    """Processa posições novas, buracos e retentativas; retorna as processadas.

    Sem ``conn``/``state`` abre uma conexão própria e um estado novo, como uma
    partida do consumidor. O cursor só avança depois do commit de cada posição.
    """
    own_connection = conn is None
    conn = conn or get_connection()
    state = state or IngestorState()
    cursor = conn.cursor(dictionary=True)
    try:
        offset, created = _load_or_initialize_offset(cursor)
        conn.commit()
        now = time.monotonic()
        extra = []
        if not state.started:
            state.started = True
            state.next_expected = offset + 1
            if not created:
                # Buracos anteriores ao reinício não estão na memória.
                cursor.execute(
                    _POSITION_SELECT + ' WHERE l.LOCDADCOD > %s AND l.LOCDADCOD <= %s',
                    (max(0, offset - STARTUP_OVERLAP_IDS), offset),
                )
                extra = cursor.fetchall()
        extra += _positions_by_id(cursor, state.open_gaps(now))
        extra += _positions_by_id(cursor, _retry_ids(cursor))
        cursor.execute(
            _POSITION_SELECT + ' WHERE l.LOCDADCOD > %s ORDER BY l.LOCDADCOD LIMIT %s',
            (offset, BATCH_SIZE),
        )
        fresh = cursor.fetchall()
        state.batch_full = len(fresh) >= BATCH_SIZE
        for row in fresh:
            state.track_gaps(int(row['position_id']), now)
        candidates = {int(row['position_id']): row for row in extra + fresh}
        for position_id in candidates:
            state.gaps.pop(position_id, None)
        done = _receipted(cursor, list(candidates.values()))
        conn.commit()
        simulated_direction = build_runtime_environment()['mode'] == 'simulation'
        processed = 0
        last_success = None
        for position_id in sorted(candidates):
            row = candidates[position_id]
            if position_id in done:
                continue
            # Posição sem coordenada ou viagem não é consumida, mas conta como
            # ponto anterior da viagem para as próximas.
            if row['trip_id'] is not None:
                _attach_previous(cursor, state, row)
            if not row['has_coords'] or row['user_id'] is None:
                continue
            success = _process_row(conn, cursor, row, simulated_direction)
            if success is not None:
                last_success = success
            processed += 1
        if last_success is not None:
            record_source_success(cursor, SOURCE, last_success)
        last_seen = max([offset] + [int(row['position_id']) for row in fresh])
        if last_seen != offset:
            cursor.execute("""
                UPDATE monitoramento.source_ingestion_offsets
                   SET last_external_id = %s
                 WHERE source_code = %s AND stream_name = %s
                   AND last_external_id <= %s
            """, (last_seen, SOURCE, STREAM, last_seen))
        conn.commit()
        return processed
    except Exception:
        conn.rollback()
        raise
    finally:
        cursor.close()
        if own_connection:
            conn.close()


def purge_receipts(conn) -> int:
    """Remove recibos antigos pelo índice de processamento, em fatias."""
    cursor = conn.cursor()
    try:
        cursor.execute("""
            DELETE FROM monitoramento.source_position_receipts
             WHERE source_code = %s
               AND processed_at < NOW(6) - INTERVAL %s DAY
             LIMIT 10000
        """, (SOURCE, RECEIPT_RETENTION_DAYS))
        conn.commit()
        return cursor.rowcount
    finally:
        cursor.close()


def run_forever() -> None:
    LOGGER.info('Ingestor de cercas Dirija Bem iniciado')
    state = IngestorState()
    conn = None
    idle = POLL_SECONDS
    next_purge = 0.0
    while True:
        try:
            if conn is None or not conn.is_connected():
                conn = get_connection()
            had_backlog = state.batch_full
            processed = poll_once(conn, state)
            if time.monotonic() >= next_purge:
                purge_receipts(conn)
                next_purge = time.monotonic() + RECEIPT_PURGE_SECONDS
            if state.batch_full:
                idle = POLL_SECONDS
                continue
            # Sem posição nova, o intervalo dobra até MAX_IDLE_SECONDS.
            idle = POLL_SECONDS if processed or had_backlog else min(MAX_IDLE_SECONDS, idle * 2)
        except Exception:
            LOGGER.exception('Falha no consumo de posições Dirija Bem; nova tentativa agendada')
            try:
                if conn is not None:
                    conn.close()
            except Exception:
                pass
            conn = None
            idle = MAX_IDLE_SECONDS
        time.sleep(idle)

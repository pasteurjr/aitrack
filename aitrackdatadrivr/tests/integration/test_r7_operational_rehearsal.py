"""Mede incidentes a partir dos simuladores e exercita a fila com sessões reais."""

from collections import Counter
from contextlib import contextmanager
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
import hashlib
from http.client import HTTPConnection
from http.cookies import SimpleCookie
import json
import os
from pathlib import Path
from secrets import token_hex
from shutil import which
import socketserver
import subprocess
from threading import Barrier, Thread
from time import monotonic

import mysql.connector
import pytest

from scripts.run_local_recovery_drill import Database, PROJECT, api, health
from server.score_evaluation import wilson_interval
from test_simulator_flow_isolated_mysql import BASE_SCHEMA, SEED
from test_tenant_homologation_isolated_mysql import Session


CENTER = (-46.63330, -23.55050)
INSIDE_EDGE = (-46.63085, -23.55050)
OUTSIDE_EDGE = (-46.62985, -23.55050)
OUTCOMES = ('tp', 'fp', 'fn', 'tn')


@dataclass(frozen=True)
class Scenario:
    name: str
    incident_type: str
    expected: bool
    label_basis: str
    speeds: tuple
    step_seconds: int = 1
    headings: tuple = ()
    coordinates: tuple = ()
    geometry: str = ''
    speed_limit: int | None = None
    delay_minutes: int = 0
    severity: str = 'medium'
    control: bool = False

    def telemetry(self):
        coordinates = self.coordinates or tuple(
            (CENTER[0] + index * 0.00012, CENTER[1]) for index in range(len(self.speeds))
        )
        return zip(coordinates, self.speeds, self.headings or (90,) * len(self.speeds), strict=True)


# Rótulos expressam as condições do roteiro, antes de consultar qualquer
# detector. Em cerca, distinguem o movimento real do erro de GPS injetado.
BEHAVIOR_SCENARIOS = (
    Scenario('brake-dense', 'harsh_brake', True, 'Frenagem de 66 para 31 km/h em 1 s.',
             (70, 66, 31), severity='high', control=True),
    Scenario('brake-sparse', 'harsh_brake', True, 'Frenagem de 65 para 28 km/h em 2 s. Só duas amostras.',
             (65, 28), step_seconds=2, severity='high'),
    Scenario('brake-smooth', 'harsh_brake', False, 'Desaceleração suave de 3 km/h em 2 s.',
             (55, 53, 52), control=True),
    Scenario('accel-dense', 'harsh_accel', True, 'Aceleração de 25 para 60 km/h em 1 s.',
             (20, 25, 60), severity='high', control=True),
    Scenario('accel-sparse', 'harsh_accel', True, 'Aceleração de 18 para 49 km/h em 2 s. Só duas amostras.',
             (18, 49), step_seconds=2, severity='high'),
    Scenario('accel-smooth', 'harsh_accel', False, 'Aceleração suave de 3 km/h em 2 s.',
             (28, 30, 31), control=True),
    Scenario('speed-over-80', 'speeding', True, '95 km/h sustentados em via de 80 km/h.',
             (95, 95, 95), step_seconds=3, speed_limit=80, severity='high'),
    Scenario('speed-below-100', 'speeding', False, '86 km/h sustentados em via de 100 km/h.',
             (86, 86, 86), step_seconds=3, speed_limit=100),
    Scenario('speed-over-30', 'speeding', True, '48 km/h sustentados em via de 30 km/h.',
             (48, 48, 48), step_seconds=3, speed_limit=30, severity='high'),
    Scenario('speed-below-80', 'speeding', False, '69 km/h sustentados em via de 80 km/h.',
             (69, 69, 69), step_seconds=3, speed_limit=80, control=True),
    Scenario('turn-at-speed', 'sharp_turn', True, 'Mudança de 90° em 4 s a 60 km/h.',
             (60,) * 5, headings=(0, 15, 43, 67, 90), severity='high'),
    Scenario('turn-north-wrap', 'sharp_turn', False, 'Curva suave de 4° cruzando o norte.',
             (45,) * 5, headings=(358, 359, 0, 1, 2), control=True),
    Scenario('turn-sparse', 'sharp_turn', True, 'Mudança de 90° em 3 s a 60 km/h. Só quatro amostras.',
             (60,) * 4, headings=(0, 30, 58, 90), severity='high'),
)

GEOFENCE_SCENARIOS = (
    Scenario('circle-exit', 'geofence_violation', True, 'Veículo sai do círculo e permanece fora.',
             (33,) * 4, step_seconds=10, coordinates=(INSIDE_EDGE, OUTSIDE_EDGE, OUTSIDE_EDGE, OUTSIDE_EDGE),
             geometry='circle', severity='critical', control=True),
    Scenario('polygon-exit', 'geofence_violation', True, 'Veículo sai do polígono e permanece fora.',
             (33,) * 4, step_seconds=10, coordinates=(INSIDE_EDGE, OUTSIDE_EDGE, OUTSIDE_EDGE, OUTSIDE_EDGE),
             geometry='polygon', severity='critical', control=True),
    Scenario('fence-single-gps-jump', 'geofence_violation', False, 'Veículo permanece dentro. Uma fixação GPS indica saída.',
             (25,) * 4, step_seconds=10, coordinates=(INSIDE_EDGE, OUTSIDE_EDGE, INSIDE_EDGE, INSIDE_EDGE),
             geometry='circle', control=True),
    Scenario('fence-double-gps-jump', 'geofence_violation', False, 'Veículo permanece dentro. Duas fixações consecutivas indicam saída.',
             (25,) * 5, step_seconds=10, coordinates=(INSIDE_EDGE, OUTSIDE_EDGE, OUTSIDE_EDGE, INSIDE_EDGE, INSIDE_EDGE),
             geometry='circle'),
    Scenario('fence-brief-exit', 'geofence_violation', True, 'Veículo realmente cruza a cerca e retorna antes da segunda amostra fora.',
             (33,) * 4, step_seconds=10, coordinates=(INSIDE_EDGE, OUTSIDE_EDGE, INSIDE_EDGE, INSIDE_EDGE),
             geometry='polygon', severity='critical'),
)
DELAYED_DIRIJABEM = Scenario(
    'brake-delayed', 'harsh_brake', True, 'Frenagem de 66 para 31 km/h em 1 s, recebida oito minutos depois.',
    (70, 66, 31), delay_minutes=8, severity='high',
)


@pytest.fixture(scope='module')
def r7(tmp_path_factory):
    if not all(which(name) for name in ('mariadb-install-db', 'mariadbd', 'mariadb')):
        pytest.skip('binários MariaDB local indisponíveis')
    db = Database(tmp_path_factory.mktemp('r7-rehearsal') / 'mariadb')
    with db.start(), pytest.MonkeyPatch.context() as patch:
        patch.chdir(PROJECT)
        for setting in ('OPERATION', 'TRACKER', 'DIRIJABEM'):
            patch.setenv(f'AITRACK_{setting}_MODE', 'simulation')
        patch.setenv('AITRACK_COOKIE_SECURE', 'false')
        db.sql(BASE_SCHEMA.encode())
        for number in (3, 6, *range(10, 71)):
            migration, = (PROJECT / 'migrations').glob(f'{number:03}_*.sql')
            db.sql((b'USE tracker;\n' if number == 3 else b'') + migration.read_bytes())
        db.sql(SEED.encode())
        original_connect = mysql.connector.connect

        def connect_private(**config):
            schema = config.get('database') or 'tracker'
            assert schema in {'tracker', 'monitoramento', 'dirijabem'}
            return original_connect(database=schema, user=db.user, unix_socket=str(db.socket),
                                    use_pure=True, connection_timeout=3)

        patch.setattr(mysql.connector, 'connect', connect_private)
        patch.setattr(mysql.connector.pooling, 'connect', connect_private)
        from server import db_handler
        from server.api import app
        from server.auth_service import create_user

        class PrivatePool:
            def get_connection(self):
                return connect_private(database='tracker')

        patch.setattr(db_handler, 'cnx_pool', PrivatePool())
        patch.setattr(db_handler, 'USE_FILE_STORAGE', False)
        password = 'Isolada-' + token_hex(16)
        for user, role in (('op1', 'operator'), ('op2', 'operator'), ('supervisor', 'supervisor'),
                           ('configurator', 'configurator')):
            create_user(f'{user}@homologacao.invalid', f'Ensaio {user}', password, 'ensaio', role)
        yield db, app, password


def _register_vehicle(db, source, vehicle):
    tracker_id, driver_id = f'R7-TRK-{vehicle}', 9000 + vehicle
    plate = f'R7A{vehicle:04d}' if source == 'tracker' else f'SIMD{vehicle}'
    with db.connect() as conn, conn.cursor() as cursor:
        cursor.execute('INSERT INTO monitoramento.veiculos (id,public_id,placa) VALUES (%s,UUID(),%s)',
                       (vehicle, plate))
        if source == 'tracker':
            cursor.execute('INSERT INTO tracker.veiculos VALUES (%s,%s,%s)', (vehicle, plate, tracker_id))
            cursor.executemany("""
                INSERT INTO monitoramento.veiculo_identidades
                    (vehicle_id,fonte_codigo,tipo_identidade,valor_externo) VALUES (%s,'tracker',%s,%s)
            """, [(vehicle, 'device_id', tracker_id), (vehicle, 'vehicle_id', str(vehicle))])
            external_type, external_id = 'device_id', tracker_id
        else:
            cursor.execute('INSERT INTO dirijabem.usuario VALUES (%s,%s)', (driver_id, f'Motorista {vehicle}'))
            cursor.execute('INSERT INTO monitoramento.motoristas(id,public_id) VALUES (%s,UUID())', (driver_id,))
            cursor.execute("""
                INSERT INTO monitoramento.motorista_identidades
                    (driver_id,fonte_codigo,tipo_identidade,valor_externo) VALUES (%s,'dirijabem','user_id',%s)
            """, (driver_id, str(driver_id)))
            cursor.execute("""
                INSERT INTO monitoramento.veiculo_motorista_vinculos
                    (vehicle_id,driver_id,fonte_codigo,valido_desde) VALUES (%s,%s,'dirijabem','2020-01-01')
            """, (vehicle, driver_id))
            external_type, external_id = 'user_id', driver_id
        cursor.execute("""
            INSERT INTO monitoramento.tenant_source_bindings
                (tenant_id,source_code,external_type,external_value) VALUES (42,%s,%s,%s)
        """, (source, external_type, str(external_id)))
        conn.commit()
    return external_id


def _register_fence(vehicle, geometry):
    from server import geofence_assignment_db, geofence_db
    from server.geofence_geometry import normalize_geometry

    if geometry == 'circle':
        shape = {'type': 'Circle', 'center': list(CENTER), 'radius_meters': 300}
    else:
        shape = {'type': 'Polygon', 'coordinates': [[
            [-46.6370, -23.5530], [-46.6303, -23.5530], [-46.6303, -23.5480],
            [-46.6370, -23.5480], [-46.6370, -23.5530],
        ]]}
    fence = geofence_db.create_geofence({
        'nome': f'Cerca R7 {vehicle}', 'regra': 'allowed', 'status': 'active',
        'actor_id': 'r7-facilitador', 'change_reason': 'Cenário sintético R7',
    }, normalize_geometry(shape), tenant_id=42)
    geofence_assignment_db.assign_target(fence['public_id'], {
        'target_type': 'vehicle', 'target_id': vehicle, 'actor_id': 'r7-facilitador',
    })


def _send_tracker(receiver, external_id, scenario, start):
    from simulator import get_suntech_packet
    from tracker_scenario_simulator import send_packet

    for index, ((lon, lat), speed, heading) in enumerate(scenario.telemetry()):
        observed = start + timedelta(seconds=index * scenario.step_seconds)
        send_packet(get_suntech_packet(external_id, lat, lon, speed, heading, 1, 13.8,
                                       observed_at=observed), *receiver.server_address)
        receiver.handle_request()


def _send_dirijabem(patch, vehicle, external_id, scenario, start, *, offsets=None):
    from dirijabem_continuous_simulator import VirtualDriver

    driver = VirtualDriver(vehicle, external_id, profile='excellent')
    points = []
    previous_heading = None
    for coords, speed, heading in scenario.telemetry():
        delta = 0.0 if previous_heading is None else (heading - previous_heading + 180) % 360 - 180
        points.append({'coords': coords, 'VELATU': speed, 'ACELLINATU': 0.0, 'VARDIRATU': delta})
        previous_heading = heading
    with patch.context() as scoped:
        scoped.setattr(driver.route_generator, 'generate_route', lambda **_: points)
        scoped.setattr(driver.route_generator, 'inject_realistic_events', lambda values, **_: values)
        driver.start_new_trip()
        assert driver.current_codvia is not None
        if offsets is None:
            offsets = [index * scenario.step_seconds for index in range(len(points))]
        assert len(offsets) == len(points)
        for seconds in offsets:
            assert driver.emit_next_point(observed_at=start + timedelta(seconds=seconds))


def _metrics(rows):
    counts = Counter(row['outcome'] for row in rows)
    metrics = {key: counts[key] for key in OUTCOMES}
    for rate, error, comparator in (('fpr', 'fp', 'tn'), ('fnr', 'fn', 'tp')):
        total = counts[error] + counts[comparator]
        metrics[rate] = counts[error] / total if total else None
        metrics[rate + '_ci95'] = wilson_interval(counts[error], total)
    return metrics


def _write_evidence(name, data):
    directory = os.getenv('AITRACK_R7_EVIDENCE')
    if directory:
        target = Path(directory)
        target.mkdir(parents=True, exist_ok=True)
        (target / f'{name}.json').write_text(json.dumps(data, indent=2, ensure_ascii=False) + '\n')


class TrackerReceiver(socketserver.BaseRequestHandler):
    def handle(self):
        from server import socket_server
        socket_server.handle_connection(self.request, self.client_address)


def test_detector_matrix_from_persisted_simulator_telemetry(r7, monkeypatch):
    from server import behavioral_engine, dirijabem_geofence_ingestor, geofence_engine
    from server.auth_service import create_user

    db, app, password = r7
    supervisor = Session(app, 'supervisor', password)
    configurator = Session(app, 'configurator', password)
    policy_sample = {
        'policy_key': 'vehicle-speed-limit', 'detector_type': 'speeding',
        'scope_type': 'vehicle', 'change_reason': 'Limite operacional do cenário sintético R7',
    }
    create_user('other-config@homologacao.invalid', 'Outra empresa', password, 'externa', 'configurator')
    outside_company = Session(app, 'other-config', password)
    limits = {}
    behavioral_engine.reset_all()
    geofence_engine.clear_assignment_cache()
    monkeypatch.setattr(geofence_engine, 'CONFIRMATION_SAMPLES', 2)
    scenarios = [(source, scenario) for source in ('tracker', 'dirijabem')
                 for scenario in (*BEHAVIOR_SCENARIOS, *GEOFENCE_SCENARIOS)]
    scenarios.append(('dirijabem', DELAYED_DIRIJABEM))
    counts = Counter()
    try:
        assert dirijabem_geofence_ingestor.poll_once() == 0
        with socketserver.TCPServer(('127.0.0.1', 0), TrackerReceiver) as receiver:
            receiver.timeout = 4
            for vehicle_id, (source, scenario) in enumerate(scenarios, 100):
                external_id = _register_vehicle(db, source, vehicle_id)
                if scenario.geometry:
                    _register_fence(vehicle_id, scenario.geometry)
                if scenario.speed_limit is not None:
                    policy = configurator.post('/api/detector-policies', {
                        **policy_sample, 'scope_ref': str(vehicle_id),
                        'parameters': {'limit_kmh': scenario.speed_limit},
                    })
                    activation = configurator.post(f"/api/detector-policies/{policy['id']}/activate", {
                        'reason': 'Ativação da regra para replay controlado',
                    }, 200)
                    assert activation['status'] == 'active'
                    assert activation['scope_ref'] == f'42:{vehicle_id}'
                    limits[vehicle_id] = (activation['id'], activation['version_number'])
                start = datetime.now().replace(microsecond=0) - timedelta(
                    seconds=50, minutes=scenario.delay_minutes,
                )
                if source == 'tracker':
                    _send_tracker(receiver, external_id, scenario, start)
                else:
                    _send_dirijabem(monkeypatch, vehicle_id, external_id, scenario, start)
                counts[source] += len(scenario.speeds)
        assert dirijabem_geofence_ingestor.poll_once() == counts['dirijabem']
        vehicle_id, (policy_id, _) = next(iter(limits.items()))
        outside_company.post('/api/detector-policies', {
            **policy_sample, 'scope_ref': str(vehicle_id), 'parameters': {'limit_kmh': 50},
        }, 400)
        outside_company.post(f'/api/detector-policies/{policy_id}/activate', {'reason': 'Ensaio'}, 404)
        assert not any(item['policy_key'] == 'vehicle-speed-limit'
                       for item in outside_company.get('/api/detector-policies')['policies'])
        queue = supervisor.get('/api/incidents?limit=100')
        assert queue['total'] == len(queue['incidents'])
        open_incidents = supervisor.get('/api/incidents?limit=100&open_only=true')['incidents']
        historical = supervisor.get('/api/incidents?historical_only=true')['incidents']
        assert len(historical) == 1
        archived = historical[0]
        assert archived['primary_source'] == 'dirijabem'
        assert archived['incident_type'] == 'harsh_brake'
        assert archived['status'] == 'closed' and archived['historical']
        assert archived['sla_due_at'] is None and archived['sla_status'] == 'not_set'
        assert archived['id'] not in {incident['id'] for incident in open_incidents}
        now = datetime.now()
        start = (now - timedelta(days=1)).date()
        end = (now + timedelta(days=1)).date()
        metrics = supervisor.get(f'/api/analytics/operations?from={start}&to={end}&timezone=UTC')
        assert metrics['incident_count'] == len(open_incidents)
        detail = supervisor.get(f"/api/incidents/{archived['id']}")['incident']
        assert detail['timeline_total'] == 1 and detail['action_timeline_total'] == 0
        assert detail['timeline'][0]['details']['delay_seconds'] > 480
        assert detail['timeline'][0]['details']['received_at'] == archived['opened_at']
        assert outside_company.get('/api/incidents?historical_only=true')['incidents'] == []
        supervisor.post(f"/api/incidents/{archived['id']}/acknowledge", {
            'expected_version': archived['version'], 'idempotency_key': 'r7-historical-ack',
        }, 422)
        supervisor.post('/api/internal-notifications', {
            'incident_id': archived['id'], 'recipient_ref': 'operations',
            'title': 'Teste de histórico', 'body': 'Ocorrência histórica no ensaio local',
            'idempotency_key': 'r7-historical-notice', 'correlation_id': 'r7-historical-notice',
        }, 400)
        before = {i['id']: i['event_count'] for i in queue['incidents']}
        assert dirijabem_geofence_ingestor.poll_once() == 0
        assert {i['id']: i['event_count'] for i in supervisor.get('/api/incidents?limit=100')['incidents']} == before

        with db.connect() as connection, connection.cursor() as cursor:
            cursor.execute('SELECT COUNT(*) FROM tracker.localizacao WHERE FK_VEICOD >= 100')
            assert cursor.fetchone()[0] == counts['tracker']
            cursor.execute('SELECT COUNT(*) FROM dirijabem.localizacaodados')
            assert cursor.fetchone()[0] == counts['dirijabem']
            cursor.execute("SELECT COUNT(*) FROM monitoramento.source_position_receipts WHERE source_code='dirijabem'")
            assert cursor.fetchone()[0] == counts['dirijabem']
            cursor.execute('SELECT COUNT(*) FROM monitoramento.action_queue')
            assert cursor.fetchone()[0] == 0
            cursor.execute('SELECT COUNT(*) FROM monitoramento.agent_analysis_jobs WHERE incident_id=%s',
                           (archived['id'],))
            assert cursor.fetchone()[0] == 0
            cursor.execute("""
                SELECT s.vehicle_id,r.reason FROM monitoramento.geofence_crossing_reviews r
                  JOIN monitoramento.geofence_target_states s ON s.id=r.state_id
                 WHERE s.vehicle_id >= 100 ORDER BY r.id
            """)
            reviews = {}
            for vehicle_id, reason in cursor.fetchall():
                reviews.setdefault(vehicle_id, []).append(reason)

        live = supervisor.get('/api/geofences/live-state')['geofences']
        rendered_reviews = {t['subject_id']: t['crossing_review']['reason']
                            for fence in live for t in fence['targets'] if t.get('crossing_review')}
        by_vehicle = {}
        for incident in queue['incidents']:
            by_vehicle.setdefault(incident['vehicle_id'], []).append(incident)
        rows = []
        for vehicle_id, (source, scenario) in enumerate(scenarios, 100):
            observed = by_vehicle.get(vehicle_id, [])
            assert all(i['primary_source'] == source for i in observed)
            detections = [i for i in observed if i['incident_type'] == scenario.incident_type]
            detected = bool(detections)
            if scenario.control or scenario.speed_limit or scenario.name in {
                'brake-sparse', 'accel-sparse', 'turn-at-speed', 'turn-sparse', 'brake-delayed',
            }:
                assert detected == scenario.expected, (source, scenario.name)
                if detected:
                    assert len(detections) == 1, (source, scenario.name)
            if detected and vehicle_id in limits:
                context = detections[0]['context_snapshot']
                assert context['speed_limit'] == scenario.speed_limit
                assert (context['speed_limit_policy_id'], context['speed_limit_policy_version']) == limits[vehicle_id]
            expected_review = {
                'fence-single-gps-jump': 'inconsistent_movement',
                'fence-double-gps-jump': 'inconsistent_movement',
                'fence-brief-exit': 'unconfirmed_crossing',
            }.get(scenario.name)
            if expected_review:
                assert not detected, (source, scenario.name)
                assert reviews[vehicle_id] == [expected_review], (source, scenario.name, reviews)
                assert rendered_reviews[vehicle_id] == expected_review, (source, scenario.name)
            historical_ids = [i['id'] for i in detections if i['historical']]
            live_detection = any(not i['historical'] for i in detections)
            outcome = ('tp' if detected else 'fn') if scenario.expected else ('fp' if detected else 'tn')
            live_outcome = ('tp' if live_detection else 'fn') if scenario.expected else ('fp' if live_detection else 'tn')
            rows.append({
                'case_id': f'{source}:{scenario.name}', 'source': source,
                'incident_type': scenario.incident_type, 'expected_event': scenario.expected,
                'severity': scenario.severity, 'label_basis': scenario.label_basis,
                'speed_kmh': scenario.speeds, 'cadence_seconds': scenario.step_seconds,
                'heading_deg': scenario.headings, 'coordinates': scenario.coordinates,
                'speed_rule': ({'policy_id': limits[vehicle_id][0], 'version': limits[vehicle_id][1]}
                               if vehicle_id in limits else None),
                'geometry': scenario.geometry or None, 'scenario_speed_limit_kmh': scenario.speed_limit,
                'delay_minutes': scenario.delay_minutes,
                'incident_ids': [i['id'] for i in detections],
                'historical_incident_ids': historical_ids,
                'live_outcome': live_outcome,
                'all_observed_incident_types': dict(Counter(i['incident_type'] for i in observed)),
                'crossing_review_reasons': reviews.get(vehicle_id, []),
                'outcome': outcome,
            })

        _write_evidence('deteccao', {
            'schema_version': 'r7-detector-rehearsal.v2', 'case_count': len(rows),
            'transport': {'tracker': 'Suntech TCP loopback', 'dirijabem': 'VirtualDriver e polling MariaDB'},
            'generated_at': datetime.now(timezone.utc).isoformat(), 'source_points': dict(counts),
            'dirijabem_points_on_second_poll': 0, 'automatic_incident_count': len(before),
            'historical_incident_count': len(historical),
            'live_incident_count': len(open_incidents),
            'external_deliveries': 0, 'metrics': _metrics(rows),
            'live_metrics': _metrics([{**row, 'outcome': row['live_outcome']} for row in rows]),
            'by_source': {source: _metrics([row for row in rows if row['source'] == source])
                          for source in ('tracker', 'dirijabem')},
            'by_source_and_class': {
                f'{source}:{kind}': _metrics([row for row in rows
                                             if row['source'] == source and row['incident_type'] == kind])
                for source in ('tracker', 'dirijabem')
                for kind in sorted({row['incident_type'] for row in rows})
            },
            'cases': rows,
        })
        if os.getenv('AITRACK_R7_FRONTEND_DIST'):
            _check_detection_in_browser(app, password)
    finally:
        behavioral_engine.reset_all()
        geofence_engine.clear_assignment_cache()


def test_delayed_dirijabem_brake_uses_observation_order_and_survives_retry(r7, monkeypatch):
    from server.dirijabem_geofence_ingestor import ReplayState, poll_once

    db, app, password = r7
    supervisor = Session(app, 'supervisor', password)
    vehicle_id = 290
    driver_id = _register_vehicle(db, 'dirijabem', vehicle_id)
    archived_url = f'/api/incidents?vehicle_id={vehicle_id}&historical_only=true'
    brake = Scenario('out-of-order', 'harsh_brake', True, 'Frenagem entregue após o próximo ponto.', (66, 30, 31))
    now = datetime.now()
    _send_dirijabem(monkeypatch, vehicle_id, driver_id, brake, now - timedelta(minutes=8),
                   offsets=(0, 2, 1))
    _send_dirijabem(monkeypatch, vehicle_id, driver_id, DELAYED_DIRIJABEM,
                   now - timedelta(hours=25))
    _send_dirijabem(monkeypatch, vehicle_id, driver_id, DELAYED_DIRIJABEM,
                   now + timedelta(minutes=2))
    assert poll_once() == 9
    assert supervisor.get(f'/api/incidents?vehicle_id={vehicle_id}&open_only=true')['total'] == 0
    incidents = supervisor.get(archived_url)['incidents']
    assert len(incidents) == 1
    incident = incidents[0]
    context = incident['context_snapshot']
    assert (context['speed_before'], context['speed_after'], context['elapsed_seconds']) == (66, 31, 1)

    # Reprocessamento após falha entre persistir a evidência e gravar o recibo.
    with db.connect() as connection, connection.cursor() as cursor:
        cursor.execute(
            "DELETE FROM monitoramento.source_position_receipts WHERE source_code='dirijabem' "
            "AND external_position_id=%s", (str(context['source_record_id']),),
        )
        assert cursor.rowcount == 1
        connection.commit()
    # O worker recupera recibos faltantes abaixo do cursor pela releitura
    # periódica. Um poll avulso sem estado só lê novos IDs e retries marcados.
    replay = ReplayState()
    assert poll_once(replay) == 1
    assert poll_once(replay) == 0
    after = supervisor.get(f"/api/incidents/{incident['id']}")['incident']
    assert after['version'] == incident['version'] and after['event_count'] == 1
    assert after['timeline_total'] == 1 and after['sla_due_at'] is None
    _write_evidence('frenagem-historica', {
        'schema_version': 'dirijabem-late-brake.v1',
        'source': 'dirijabem', 'out_of_order_observation_offsets_seconds': [0, 2, 1],
        'before_kmh': context['speed_before'], 'after_kmh': context['speed_after'],
        'braking_duration_seconds': context['elapsed_seconds'],
        'observed_at': after['position_observed_at'], 'received_at': context['received_at'],
        'delay_seconds': context['delay_seconds'], 'status': after['status'],
        'historical': after['historical'], 'sla_due_at': after['sla_due_at'],
        'evidence_entries_after_retry': after['event_count'], 'excluded_future_and_old_trips': 2,
        'automatic_actions': after['action_timeline_total'],
    })


@contextmanager
def _r7_browser(app, password):
    from playwright.sync_api import sync_playwright
    from werkzeug.middleware.shared_data import SharedDataMiddleware
    from werkzeug.serving import make_server

    static = SharedDataMiddleware(app, {'/': os.environ['AITRACK_R7_FRONTEND_DIST']})

    def serve(environ, start_response):
        if environ['PATH_INFO'] == '/':
            environ['PATH_INFO'] = '/index.html'
        return static(environ, start_response)

    with make_server('127.0.0.1', 0, serve, threaded=True) as server:
        thread = Thread(target=server.serve_forever, daemon=True)
        thread.start()
        origin = f'http://127.0.0.1:{server.server_port}'
        try:
            with sync_playwright() as playwright, playwright.chromium.launch() as browser:
                page = browser.new_page(viewport={'width': 1440, 'height': 960}, locale='pt-BR')
                page.route('**/*', lambda route: (
                    route.continue_() if route.request.url.startswith(origin + '/') else route.abort()
                ))
                page.goto(origin)
                page.get_by_label('E-mail').fill('supervisor@homologacao.invalid')
                page.get_by_label('Senha', exact=True).fill(password)
                page.get_by_role('button', name='Entrar', exact=True).click()
                yield page
        finally:
            server.shutdown()
            thread.join(timeout=5)


def _check_detection_in_browser(app, password):
    from playwright.sync_api import expect

    with _r7_browser(app, password) as page:
        panel = page.get_by_role('region', name='Estado ao vivo das cercas')
        short = panel.get_by_text('Cruzamento breve sem confirmação', exact=False)
        suspect = panel.get_by_text('Deslocamento incompatível com a velocidade', exact=False)
        expect(short).to_have_count(2)
        expect(suspect).to_have_count(4)
        expect(panel.get_by_text('Dentro · revisar evidência', exact=True)).to_have_count(6)
        short.first.scroll_into_view_if_needed()
        if directory := os.getenv('AITRACK_R7_EVIDENCE'):
            page.screenshot(path=Path(directory) / 'evidencia-cerca-revisao.png')
        page.get_by_role('button', name='Incidentes', exact=False).click()
        limit_details = page.get_by_text(
            'Velocidade de 48 km/h acima do limite operacional de 30 km/h.', exact=True,
        )
        expect(limit_details).to_have_count(2)
        limit_details.first.scroll_into_view_if_needed()
        if directory:
            page.screenshot(path=Path(directory) / 'incidentes-limite-operacional.png')
        panel.get_by_role('button', name='Ocultar estado das cercas').click()
        page.get_by_label('Estado', exact=True).select_option('historical')
        expect(page.get_by_text('Histórico', exact=True)).to_be_visible()
        page.get_by_role('button', name='Frenagem brusca detectada').click()
        expect(page.get_by_text('Ocorrido em', exact=True)).to_be_visible()
        expect(page.get_by_text('Recebido em', exact=True)).to_be_visible()
        expect(page.get_by_text('Telemetria atrasada registrada no histórico', exact=True)).to_be_visible()
        expect(page.get_by_text('Prazo do SLA', exact=True)).to_have_count(0)
        expect(page.get_by_role('heading', name='Ações do operador')).to_have_count(0)
        expect(page.get_by_role('heading', name='Ações automáticas (0)', exact=True)).to_be_visible()
        if directory:
            page.screenshot(path=Path(directory) / 'frenagem-historica.png')


def _resolve_manual_miss_in_browser(app, password, incident):
    from playwright.sync_api import expect

    with _r7_browser(app, password) as page:
        page.get_by_role('button', name='Incidentes', exact=False).click()
        page.get_by_role('button', name=incident['title'], exact=True).click()
        expect(page.get_by_role('heading', name='Encerrar atendimento')).to_be_visible()
        expect(page.get_by_role('button', name='Classificar como falso positivo')).to_have_count(0)
        page.get_by_label('Motivo do encerramento').select_option('expected_event_validated')
        page.get_by_label('Justificativa do encerramento').fill('Fato confirmado e enviado para revisão.')
        close_task = page.get_by_role('button', name='Concluir atendimento')
        close_task.scroll_into_view_if_needed()
        if directory := os.getenv('AITRACK_R7_EVIDENCE'):
            page.screenshot(path=Path(directory) / 'encerramento-falso-negativo.png')
        with page.expect_response(lambda res: res.url.endswith(
            f"/api/incidents/{incident['id']}/resolve"
        ) and res.request.method == 'POST') as response:
            close_task.click()
        assert response.value.status == 200, response.value.text()
        expect(page.get_by_role('heading', name='Encerrar atendimento')).to_have_count(0)
        expect(page.get_by_text('Falso negativo', exact=True)).to_be_visible()
        return response.value.json()['incident']


def test_concurrent_authenticated_operators_and_supervisor_review(r7):
    from server.incident_correlator import correlate_episode

    db, app, password = r7
    session = {role: Session(app, role, password) for role in ('op1', 'op2', 'supervisor')}
    supervisor = session['supervisor']
    now = datetime.now(timezone.utc)
    with db.connect() as connection, connection.cursor(dictionary=True) as cursor:
        manual_review = correlate_episode(cursor, {
            'source': 'tracker', 'device_id': 'SIM-A02', 'episode_id': 'r7-operator-fp',
            'type': 'speeding', 'timestamp': now, 'severity': 'high',
            'speed_limit': 80, 'speed': 86,
        })
        incident_id = manual_review['incident_id']
        assert manual_review['incident_created']
        connection.commit()
    incident_path = f'/api/incidents/{incident_id}'
    concurrent_path = incident_path + '/acknowledge'
    new = supervisor.get(incident_path)['incident']
    barrier = Barrier(2)

    def acknowledge(operator):
        current = session[operator]
        token = current.client.get_cookie('aitrack_csrf').value
        payload = {'expected_version': new['version'], 'idempotency_key': f'r7-ack:{operator}'}
        barrier.wait(timeout=8)
        start = monotonic()
        response = current.client.post(concurrent_path, json=payload, headers={'X-CSRF-Token': token})
        return operator, response.status_code, response.get_json(), round((monotonic() - start) * 1000, 3)

    with ThreadPoolExecutor(max_workers=2) as executor:
        results = list(executor.map(acknowledge, ('op1', 'op2')))
    assert sorted(result[1] for result in results) == [200, 409]
    winner, _, accepted, _ = next(row for row in results if row[1] == 200)
    loser, _, rejected, _ = next(row for row in results if row[1] == 409)
    assert rejected['code'] == 'INCIDENT_VERSION_CONFLICT'
    assert accepted['incident']['version'] == new['version'] + 1
    retry = session[winner].post(concurrent_path, {
        'expected_version': new['version'], 'idempotency_key': f'r7-ack:{winner}',
    }, 200)['incident']
    assert retry['idempotent_replay']
    reloaded = session[loser].get(incident_path)['incident']
    transitions = [entry for entry in reloaded['timeline'] if entry['entry_type'] == 'status_changed']
    assert len(transitions) == 1
    assert transitions[0]['actor_id'] == session[winner].me['user']['public_id']
    assert reloaded['version'] == retry['version'] and reloaded['status'] == 'triage'

    review = {'expected_version': reloaded['version'], 'idempotency_key': 'r7-supervisor-fp',
              'classification_reason': 'incorrect_rule',
              'resolution_notes': 'Via sintética tem limite de 100 km/h. Velocidade registrada: 86 km/h.'}
    session[loser].post(incident_path + '/false-positive', review, 403)
    fp = supervisor.post(incident_path + '/false-positive', review, 200)['incident']
    assert fp['detection_outcome'] == 'false_positive' and fp['status'] == 'resolved'
    assert fp['classified_by'] == supervisor.me['user']['public_id']

    report = {
        'vehicle_id': 2, 'incident_type': 'sharp_turn', 'title': 'Curva de risco ausente da fila',
        'notes': 'Gabarito do cenário Dirija Bem confirma a curva a 60 km/h.',
        'severity': 'high', 'classification_reason': 'unsupported_scenario',
        'occurred_at': now.isoformat(), 'idempotency_key': 'r7-supervisor-fn',
    }
    fn = supervisor.post('/api/incidents/false-negatives', report)['incident']
    assert fn['detection_outcome'] == 'false_negative' and fn['status'] == 'triage'
    assert supervisor.post('/api/incidents/false-negatives', report)['incident']['idempotent_replay']
    fn_path = f"/api/incidents/{fn['id']}"
    rejected_review = supervisor.post(fn_path + '/false-positive', {
        **review, 'expected_version': fn['version'], 'idempotency_key': 'r7-fn-as-fp',
    }, 422)
    assert rejected_review['code'] == 'INVALID_INCIDENT_TRANSITION'
    used_browser = bool(os.getenv('AITRACK_R7_FRONTEND_DIST'))
    if used_browser:
        result = _resolve_manual_miss_in_browser(app, password, fn)
    else:
        result = supervisor.post(fn_path + '/resolve', {
            'expected_version': fn['version'], 'idempotency_key': 'r7-supervisor-close-fn',
            'classification_reason': 'expected_event_validated',
            'resolution_code': 'no_further_action', 'resolution_notes': 'Fato confirmado e enviado para revisão.',
        }, 200)['incident']
    assert result['status'] == 'resolved'
    assert result['detection_outcome'] == 'false_negative'
    assert result['classification_reason'] == 'unsupported_scenario'
    assert result['classified_at'] == fn['classified_at']
    assert result['classified_by'] == fn['classified_by']

    with db.connect() as connection, connection.cursor() as cursor:
        cursor.execute('SELECT COUNT(*) FROM monitoramento.action_queue')
        assert cursor.fetchone()[0] == 0
    _write_evidence('operacao', {
        'schema_version': 'r7-operator-technical-rehearsal.v1',
        'generated_at': datetime.now(timezone.utc).isoformat(),
        'participants': 'três sessões de ensaio comandadas pelo teste',
        'race': [{'session': op, 'http_status': status, 'request_elapsed_ms': elapsed}
                 for op, status, _, elapsed in results],
        'persisted_acknowledgements': 1, 'idempotent_acknowledgement_replay': True,
        'second_operator_reloaded_version': reloaded['version'],
        'classification': {'false_positive_id': fp['id'], 'false_negative_id': fn['id'],
                           'false_negative_preserved_after_resolution': True},
        'closed_manual_miss_on_chromium': used_browser, 'external_deliveries': 0,
    })


def test_tracker_source_outage_does_not_open_vehicle_offline_episodes(r7):
    from server import behavioral_engine, detector_policy_db, offline_detector, security_state_db

    db, app, _ = r7
    targets = (180, 181)
    for vehicle in targets:
        _register_vehicle(db, 'tracker', vehicle)
    db.sql(b"""
        INSERT INTO monitoramento.vehicle_security_state (
            vehicle_id, changed_by_type, changed_by_id, changed_by_name, authorization_basis, reason
        ) VALUES (180,'system','r7','R7','migration','Fixture R7'),
                 (181,'system','r7','R7','migration','Fixture R7');
        UPDATE monitoramento.health_components SET status='healthy' WHERE critical=TRUE;
        UPDATE monitoramento.integration_health SET status='healthy',last_success_at=NOW(6);
    """)
    with db.connect() as conn, conn.cursor() as cursor:
        cursor.execute("SELECT id FROM monitoramento.detector_policies WHERE policy_key='vehicle-offline'")
        policy_id, = cursor.fetchone()
    detector_policy_db.activate_policy(policy_id, 'r7-facilitador', 'Exercício isolado R7')
    for vehicle in targets:
        transition = security_state_db.transition(vehicle, {
            'target_state': 'armed', 'actor': {'type': 'system', 'id': 'r7', 'name': 'Exercício R7'},
            'authorization_basis': 'scheduled_policy', 'reason': 'Armar apenas ativos do ensaio',
            'correlation_id': f'r7-arming:{vehicle}', 'expected_version': 1,
        })
        assert transition['state'] == 'armed'

    sample = Scenario('r7-source-outage', 'offline', False, 'A integração está indisponível.', (35,))
    behavioral_engine.reset_all()
    try:
        with socketserver.TCPServer(('127.0.0.1', 0), TrackerReceiver) as receiver:
            receiver.timeout = 4
            for vehicle in targets:
                _send_tracker(receiver, f'R7-TRK-{vehicle}', sample, datetime.now())
            live = datetime.now()
            db.sql(b"""
                UPDATE monitoramento.integration_health
                   SET last_success_at=NOW(6)-INTERVAL 181 SECOND
                 WHERE source_code='tracker';
            """)
            # A queda é simulada recuando o relógio no banco; numa queda real
            # já se passaram 120 s sem pacote e o espaçamento de 15 s expirou.
            offline_detector.reset_source_success_throttle()
            suppressions = []
            for second in (0, 5):
                evaluated = offline_detector.evaluate_due(now=live + timedelta(seconds=second))
                selected = [row for row in evaluated if row['vehicle_id'] in targets]
                assert len(selected) == 2
                assert all(row['suppressed'] == 'integration_outage' and row['action'] is None
                           for row in selected)
                suppressions.extend(selected)
            stale = app.test_client().get('/api/health/ready')
            assert stale.status_code == 503
            not_ready = stale.get_json()
            assert (not_ready['status'], not_ready['database'], not_ready['blocker_count']) == (
                'not_ready', True, 1,
            )
            for vehicle in targets:
                _send_tracker(receiver, f'R7-TRK-{vehicle}', sample, datetime.now())
            ready = app.test_client().get('/api/health/ready')
            assert ready.status_code == 200 and ready.get_json()['blocker_count'] == 0
            recovered = [row for row in offline_detector.evaluate_due(now=live + timedelta(seconds=6))
                         if row['vehicle_id'] in targets]
            assert len(recovered) == 2 and all(row['state'] == 'normal' for row in recovered)

        with db.connect() as conn, conn.cursor() as cursor:
            cursor.execute("""
                SELECT COUNT(*) FROM monitoramento.detector_episodes
                 WHERE episode_type='offline' AND vehicle_id IN (180,181)
            """)
            assert cursor.fetchone()[0] == 0
            cursor.execute("""
                SELECT COUNT(*) FROM monitoramento.incidents WHERE vehicle_id IN (180,181)
            """)
            assert cursor.fetchone()[0] == 0
        _write_evidence('origem-tracker', {
            'schema_version': 'r7-source-outage-rehearsal.v1',
            'generated_at': datetime.now(timezone.utc).isoformat(), 'armed_vehicles': len(targets),
            'consecutive_checks': 2, 'suppression_count': len(suppressions),
            'reported_source_age_seconds': 181,
            'readiness_http_when_stale': stale.status_code, 'readiness_http_after_new_packets': ready.status_code,
            'offline_vehicle_episodes': 0, 'incidents_for_these_vehicles': 0,
            'normal_vehicles_after_new_packets': len(recovered),
        })
    finally:
        behavioral_engine.reset_all()


def test_dirijabem_freshness_and_recovery_use_accepted_positions(r7, monkeypatch):
    from server.auth_service import create_user
    from server.dirijabem_geofence_ingestor import poll_once
    from server.offline_detector import record_source_success

    db, app, password = r7
    create_user('r7-auditor@homologacao.invalid', 'Auditor R7', password, 'ensaio', 'auditor')
    auditor = Session(app, 'r7-auditor', password)
    driver_vehicle = 182
    driver = _register_vehicle(db, 'dirijabem', driver_vehicle)
    trip_sample = Scenario('r7-source-lag', 'source_lag', False, 'Posição de controle.', (40, 40, 40))

    def component():
        health = auditor.get('/api/health/integrations')
        return next(item for item in health['components'] if item['component_key'] == 'dirijabem_ingestion')

    db.sql(b"""
        UPDATE monitoramento.health_components SET status='healthy' WHERE critical=TRUE;
        UPDATE monitoramento.integration_health SET status='healthy',last_success_at=NOW(6) WHERE source_code='tracker';
        UPDATE monitoramento.integration_health SET status='unknown',last_success_at=NULL WHERE source_code='dirijabem';
    """)
    assert auditor.get('/api/health/ready', 503)['blocker_count'] == 1
    assert component()['status'] == 'unknown'
    assert poll_once() == 0

    db.sql(b"""
        UPDATE monitoramento.integration_health SET status='healthy',
               last_success_at=NOW(6)-INTERVAL 75 SECOND WHERE source_code='dirijabem';
    """)
    assert component()['reason_code'] == 'SOURCE_TELEMETRY_LATE'
    assert auditor.get('/api/health/ready')['blocker_count'] == 0
    db.sql(b"""
        UPDATE monitoramento.integration_health SET last_success_at=NOW(6)-INTERVAL 181 SECOND
         WHERE source_code='dirijabem';
    """)
    stale = component()
    assert stale['status'] == 'outage' and stale['lag_seconds'] >= 181
    assert auditor.get('/api/health/ready', 503)['blocker_count'] == 1

    # Se uma escrita mais antiga terminar depois, o relógio da fonte não regride.
    with db.connect() as conn, conn.cursor(dictionary=True) as cursor:
        record_source_success(cursor, 'dirijabem', datetime.now() - timedelta(minutes=8))
        conn.commit()
    assert component()['last_success_at'] == stale['last_success_at']

    _send_dirijabem(monkeypatch, driver_vehicle, driver, trip_sample,
                   datetime.now() - timedelta(minutes=8))
    assert poll_once() == 3
    assert component()['last_success_at'] == stale['last_success_at']
    assert auditor.get('/api/health/ready', 503)['blocker_count'] == 1

    _send_dirijabem(monkeypatch, driver_vehicle, driver, trip_sample,
                   datetime.now() - timedelta(seconds=4))
    assert poll_once() == 3
    recovered = component()
    assert recovered['status'] == 'healthy' and 0 <= recovered['lag_seconds'] < 60
    assert datetime.fromisoformat(recovered['last_success_at']).tzinfo is not None
    assert auditor.get('/api/health/ready')['blocker_count'] == 0
    assert poll_once() == 0
    assert component()['last_success_at'] == recovered['last_success_at']
    _write_evidence('frescor-dirijabem', {
        'schema_version': 'dirijabem-freshness-rehearsal.v1',
        'generated_at': datetime.now(timezone.utc).isoformat(),
        'source': 'dirijabem', 'initial_ready_http': 503, 'degraded_ready_http': 200,
        'outage_ready_http': 503, 'outage_age_seconds': stale['lag_seconds'],
        'delayed_trip_start_minutes': 8, 'delayed_points': 3, 'ready_http_after_delayed_trip': 503,
        'new_points_for_recovery': 3, 'ready_http_after_recovery': 200, 'replayed_points': 0,
    })


def _local_request(port, path, *, expected=200, method='GET', payload=None, session_cookie=None):
    headers = {'Content-Type': 'application/json'}
    if session_cookie:
        headers['Cookie'] = session_cookie
    connection = HTTPConnection('127.0.0.1', port, timeout=5)
    try:
        connection.request(method, path, body=json.dumps(payload) if payload else None, headers=headers)
        response = connection.getresponse()
        body = json.loads(response.read())
        assert response.status == expected, (path, response.status, body)
        cookies = SimpleCookie()
        for key, value in response.getheaders():
            if key.lower() == 'set-cookie':
                cookies.load(value)
        return body, cookies
    finally:
        connection.close()


def _recovery_login(port, password):
    _, cookies = _local_request(port, '/api/auth/login', method='POST', payload={
        'email': 'supervisor@homologacao.invalid', 'password': password,
    })
    return f"aitrack_session={cookies['aitrack_session'].value}"


def _recovered_application_state(port, session_cookie, tracker_id, driver_vehicle, driver_id):
    def read(path):
        return _local_request(port, path, session_cookie=session_cookie)[0]

    actor = read('/api/auth/me')
    assert actor['tenant']['slug'] == 'ensaio' and actor['roles'] == ['supervisor']
    fleet = {row['vehicle_id']: row for row in read('/api/v1/vehicles')['vehicles']}
    fleet = {key: fleet[key] for key in (tracker_id, driver_vehicle)}
    incidents = {}
    for key in (tracker_id, driver_vehicle):
        rows = read(f'/api/incidents?vehicle_id={key}')['incidents']
        incidents[key] = [(row['id'], row['incident_type'], row['primary_source'], row['event_count']) for row in rows]
    # Frescor é calculado na leitura e avança durante backup/restauração.
    # A igualdade da recuperação compara os campos persistidos da telemetria.
    route = read(f'/api/dirijabem/user/{driver_id}/route?source=simulation')
    route = [{key: value for key, value in point.items() if key not in {'age_seconds', 'is_recent'}}
             for point in route]
    return {
        'operator': actor['user']['public_id'],
        'fleet': fleet, 'incidents': incidents,
        'tracker_positions': read(f'/api/positions/history/{tracker_id}'),
        'dirijabem_route': route,
    }


def test_restore_three_databases_and_reopen_authenticated_application(r7, tmp_path, monkeypatch):
    """Copia e restaura as três bases, conferindo suas linhas e a API via HTTP real."""
    from server import behavioral_engine, dirijabem_geofence_ingestor

    primary, _, password = r7
    tracker_id, driver_vehicle = 190, 191
    tracker_device = _register_vehicle(primary, 'tracker', tracker_id)
    driver_id = _register_vehicle(primary, 'dirijabem', driver_vehicle)
    brake = next(case for case in BEHAVIOR_SCENARIOS if case.name == 'brake-dense')
    speed = next(case for case in BEHAVIOR_SCENARIOS if case.name == 'speed-over-80')
    behavioral_engine.reset_all()
    try:
        assert dirijabem_geofence_ingestor.poll_once() == 0
        with socketserver.TCPServer(('127.0.0.1', 0), TrackerReceiver) as receiver:
            receiver.timeout = 4
            _send_tracker(receiver, tracker_device, speed, datetime.now() - timedelta(seconds=15))
        _send_dirijabem(monkeypatch, driver_vehicle, driver_id, brake, datetime.now() - timedelta(seconds=15))
        assert dirijabem_geofence_ingestor.poll_once() == 3
    finally:
        behavioral_engine.reset_all()

    primary.sql(b"UPDATE monitoramento.health_components SET status='healthy' WHERE critical=TRUE;")
    schemas = ('tracker', 'dirijabem', 'monitoramento')
    with api(PROJECT, primary, *schemas) as port:
        health(port, 'ready', 200)
        session_cookie = _recovery_login(port, password)
        baseline = _recovered_application_state(port, session_cookie, tracker_id, driver_vehicle, driver_id)
        assert len(baseline['tracker_positions']) == len(baseline['dirijabem_route']) == 3
        assert [row[1:3] for row in baseline['incidents'][tracker_id]] == [('speeding', 'tracker')]
        assert [row[1:3] for row in baseline['incidents'][driver_vehicle]] == [('harsh_brake', 'dirijabem')]
    backup = primary.dump(*schemas)

    # Compara linhas (inclusive evidência e posições) diretamente pelo socket
    # de cada instância, antes de a primeira leitura autenticada renovar a sessão.
    queries = {
        'tracker_positions': "SELECT LOCCOD,FK_VEICOD,ST_AsText(LOCLATLONG),DATAHORA,VELATU "
                             "FROM tracker.localizacao ORDER BY LOCCOD",
        'dirijabem_positions': "SELECT LOCDADCOD,CODVIA,ST_AsText(coords),DATAHORA,VELATU "
                               "FROM dirijabem.localizacaodados ORDER BY LOCDADCOD",
        'dirijabem_trips': "SELECT * FROM dirijabem.viagem ORDER BY CODVIA",
        'operational_incidents': "SELECT * FROM monitoramento.incidents ORDER BY id",
        'incident_timeline': "SELECT * FROM monitoramento.incident_timeline ORDER BY id",
        'geofence_reviews': "SELECT * FROM monitoramento.geofence_crossing_reviews ORDER BY id",
        'action_queue': "SELECT * FROM monitoramento.action_queue ORDER BY id",
        'ingestion_receipts': "SELECT * FROM monitoramento.source_position_receipts "
                              "ORDER BY source_code,external_position_id",
        'release_schema_triggers': "SELECT TRIGGER_NAME,ACTION_STATEMENT FROM information_schema.TRIGGERS "
                                   "WHERE TRIGGER_SCHEMA='monitoramento' ORDER BY TRIGGER_NAME",
    }

    def snapshots(database):
        return {
            key: subprocess.check_output([*database.client(), '--batch', '--skip-column-names', '-e', sql], timeout=5)
            for key, sql in queries.items()
        }

    original = snapshots(primary)
    restored = Database(tmp_path / 'r7-restore')
    started = monotonic()
    with restored.start():
        restored.sql(backup)
        assert snapshots(restored) == original
        with api(PROJECT, restored, *schemas) as port:
            health(port, 'live', 200)
            health(port, 'ready', 200)
            _local_request(port, '/api/v1/vehicles', expected=401)
            assert _recovered_application_state(port, session_cookie, tracker_id, driver_vehicle, driver_id) == baseline
            recovered_seconds = monotonic() - started
            fresh = _recovery_login(port, password)
            assert _recovered_application_state(port, fresh, tracker_id, driver_vehicle, driver_id) == baseline

    _write_evidence('restauro-tres-bases', {
        'schema_version': 'r7-three-database-restore.v1',
        'generated_at': datetime.now(timezone.utc).isoformat(),
        'database_schemas': schemas, 'migration_max': 70, 'backup_bytes': len(backup),
        'backup_sha256': hashlib.sha256(backup).hexdigest(),
        'compared_snapshots': list(queries), 'snapshots_match': True,
        'seconds_to_authenticated_read': round(recovered_seconds, 3),
        'previous_session_valid': True, 'new_login_valid': True, 'anonymous_access_status': 401,
        'verified_positions': {'tracker': 3, 'dirijabem': 3},
        'verified_incidents': {'tracker': 1, 'dirijabem': 1},
    })


def test_geofence_boundary_cases_with_both_persisted_simulators(r7, monkeypatch):
    """Gabarito físico difere da telemetria recebida nos controles de GPS."""
    from math import cos, radians
    from server import behavioral_engine, dirijabem_geofence_ingestor, geofence_engine

    db, app, password = r7
    supervisor = Session(app, 'supervisor', password)
    # Metros a leste da borda. Negativo fica dentro. Os pares com a mesma
    # telemetria e rótulos opostos medem a ambiguidade observável.
    cases = (
        ('inside', False, (-70, -60, -50, -40), 5, 60, None, False),
        ('edge-noise', False, (-40, -5, 5, -5, -40), 5, 60, None, False),
        ('brief-slow', True, (-40, 40, -40, -40), 10, 33, 'unconfirmed_crossing', False),
        ('brief-fast', True, (-40, 40, -40, -40), 1, 33, 'inconsistent_movement', False),
        ('brief-plausible', True, (-40, 40, -40, -40), 5, 60, 'unconfirmed_crossing', False),
        ('noise-matched-brief', False, (-40, 40, -40, -40), 5, 60, 'unconfirmed_crossing', False),
        ('sustained-exit', True, (-40, 40, 40, 40), 5, 60, None, True),
        ('persistent-gps-bias', False, (-40, 40, 40, 40), 5, 60, None, True),
        ('large-gps-jump', False, (-40, 180, -40, -40), 1, 10, 'inconsistent_movement', False),
        ('exit-in-neutral-band', True, (-40, -10, 10, -10, -40), 5, 60, None, False),
    )
    before_total = supervisor.get('/api/incidents?limit=200')['total']
    rows = []
    vehicle = 400
    behavioral_engine.reset_all()
    geofence_engine.clear_assignment_cache()
    try:
        with socketserver.TCPServer(('127.0.0.1', 0), TrackerReceiver) as receiver:
            receiver.timeout = 4
            for source in ('tracker', 'dirijabem'):
                for geometry in ('circle', 'polygon'):
                    # Conversão independente da função de distância do motor.
                    meters_per_degree = 111195 * cos(radians(CENTER[1]))
                    edge = CENTER[0] + 300 / meters_per_degree if geometry == 'circle' else -46.6303
                    for name, expected, offsets, step, speed, review, confirmed in cases:
                        external_id = _register_vehicle(db, source, vehicle)
                        _register_fence(vehicle, geometry)
                        coords = tuple((edge + offset / meters_per_degree, CENTER[1]) for offset in offsets)
                        scenario = Scenario(
                            name, 'geofence_violation', expected,
                            'Saída física rotulada' if expected else 'Permanência dentro com ruído GPS rotulado',
                            (speed,) * len(offsets), step_seconds=step, coordinates=coords, geometry=geometry,
                        )
                        start = datetime.now().replace(microsecond=0) - timedelta(seconds=70)
                        if source == 'tracker':
                            _send_tracker(receiver, external_id, scenario, start)
                        else:
                            _send_dirijabem(monkeypatch, vehicle, external_id, scenario, start)
                        rows.append({
                            'case_id': f'{source}:{geometry}:{name}', 'source': source, 'geometry': geometry,
                            'vehicle_id': vehicle, 'expected_event': expected, 'offsets_m': offsets,
                            'coordinates': coords, 'speed_kmh': speed, 'cadence_seconds': step,
                            'expected_review': review, 'expected_detector_confirmation': confirmed,
                        })
                        vehicle += 1
        assert dirijabem_geofence_ingestor.poll_once() == 84
        assert dirijabem_geofence_ingestor.poll_once() == 0
        live = supervisor.get('/api/geofences/live-state')['geofences']
        targets = {target['subject_id']: target for fence in live for target in fence['targets']}
        queue = supervisor.get('/api/incidents?limit=200')['incidents']
        for row in rows:
            incidents = [item for item in queue if item['vehicle_id'] == row['vehicle_id']]
            assert all(item['incident_type'] == 'geofence_violation' for item in incidents)
            assert len(incidents) == int(row['expected_detector_confirmation']), row['case_id']
            target = targets[row['vehicle_id']]
            review = target['crossing_review']
            reason = review['reason'] if review else None
            assert reason == row['expected_review'], row['case_id']
            row.update(
                incident_ids=[item['id'] for item in incidents], review_reason=reason,
                stable_state=target['stable_state'], hysteresis_meters=target['hysteresis_meters'],
                last_signed_distance_m=target['last_position']['signed_distance_m'],
                outcome=('tp' if incidents else 'fn') if row['expected_event'] else ('fp' if incidents else 'tn'),
            )
        assert supervisor.get('/api/incidents?limit=200')['total'] == before_total + 8
        for source in ('tracker', 'dirijabem'):
            for geometry in ('circle', 'polygon'):
                group = {row['case_id'].split(':')[-1]: row for row in rows
                         if row['source'] == source and row['geometry'] == geometry}
                for first, second in (('brief-plausible', 'noise-matched-brief'),
                                      ('sustained-exit', 'persistent-gps-bias')):
                    assert group[first]['coordinates'] == group[second]['coordinates']
                    assert group[first]['review_reason'] == group[second]['review_reason']
                    assert bool(group[first]['incident_ids']) == bool(group[second]['incident_ids'])
        with db.connect() as connection, connection.cursor() as cursor:
            cursor.execute('SELECT COUNT(*) FROM tracker.localizacao WHERE FK_VEICOD BETWEEN 400 AND 439')
            assert cursor.fetchone()[0] == 84
            cursor.execute('SELECT COUNT(*) FROM dirijabem.localizacaodados l JOIN dirijabem.viagem v '
                           'ON v.CODVIA=l.CODVIA WHERE v.CODUSU BETWEEN 9400 AND 9439')
            assert cursor.fetchone()[0] == 84
            cursor.execute('SELECT COUNT(*) FROM monitoramento.action_queue q JOIN monitoramento.incidents i '
                           'ON i.id=q.incident_id WHERE i.vehicle_id BETWEEN 400 AND 439')
            assert cursor.fetchone()[0] == 0
        _write_evidence('bordas-cercas', {
            'schema_version': 'geofence-boundary-rehearsal.v1',
            'generated_at': datetime.now(timezone.utc).isoformat(),
            'case_count': len(rows), 'source_points': {'tracker': 84, 'dirijabem': 84},
            'metrics': _metrics(rows),
            'by_source_and_geometry': {
                f'{source}:{geometry}': _metrics([row for row in rows
                    if row['source'] == source and row['geometry'] == geometry])
                for source in ('tracker', 'dirijabem') for geometry in ('circle', 'polygon')
            },
            'review_count': sum(row['review_reason'] is not None for row in rows),
            'external_deliveries': 0, 'cases': rows,
        })
        if os.getenv('AITRACK_R7_FRONTEND_DIST'):
            from playwright.sync_api import expect
            with _r7_browser(app, password) as page:
                panel = page.get_by_role('region', name='Estado ao vivo das cercas')
                for vehicle_id, text in ((402, 'Cruzamento breve sem confirmação'),
                                          (406, 'Fora · violação'), (407, 'Fora · violação'), (409, 'Dentro')):
                    card = panel.get_by_role('button').filter(
                        has=page.get_by_text(f'R7A{vehicle_id:04d}', exact=True))
                    expect(card.get_by_text(text, exact=False)).to_be_visible()
                card = panel.get_by_role('button').filter(has=page.get_by_text('R7A0402', exact=True))
                card.scroll_into_view_if_needed()
                if directory := os.getenv('AITRACK_R7_EVIDENCE'):
                    page.screenshot(path=Path(directory) / 'bordas-cercas.png')
    finally:
        behavioral_engine.reset_all()
        geofence_engine.clear_assignment_cache()


def test_crossing_review_decisions_and_agents(r7):
    from server.agent_config_db import create_configuration, activate_configuration
    from server.agent_autonomy import add_autonomy_policy
    from server.geofence_review_agents import process_pending_reviews

    db, app, password = r7
    supervisor = Session(app, 'supervisor', password)
    op1, op2 = Session(app, 'op1', password), Session(app, 'op2', password)
    from server.auth_service import create_user
    create_user('review-outside@homologacao.invalid', 'Operador externo', password, 'externa', 'operator')
    outsider = Session(app, 'review-outside', password)
    pending = supervisor.get('/api/geofences/crossing-reviews')['reviews']
    by_vehicle = {row['vehicle_id']: row for row in pending}
    target = by_vehicle[402]
    body = {'outcome': 'confirmed', 'reason': 'Saída física confirmada pelo roteiro operacional.',
            'expected_version': target['version'], 'idempotency_key': 'review-confirm'}
    barrier = Barrier(2)

    def decide(session, key):
        barrier.wait(timeout=10)
        token = session.client.get_cookie('aitrack_csrf')
        return session.client.post(f"/api/geofences/crossing-reviews/{target['id']}/decision",
            json={**body, 'idempotency_key': key}, headers={'X-CSRF-Token': token.value})

    with ThreadPoolExecutor(max_workers=2) as executor:
        first = executor.submit(decide, op1, 'review-op1-confirm')
        second = executor.submit(decide, op2, 'review-op2-confirm')
        responses = [first.result(), second.result()]
    assert sorted(response.status_code for response in responses) == [200, 409]
    winner = next(response.get_json()['review'] for response in responses if response.status_code == 200)
    session = op1 if winner['decision_key'] == 'review-op1-confirm' else op2
    replay = session.post(f"/api/geofences/crossing-reviews/{target['id']}/decision",
        {**body, 'idempotency_key': winner['decision_key']}, 200)['review']
    assert replay['idempotent_replay'] and replay['incident_id'] == winner['incident_id']
    assert winner['decided_type'] == 'human' and winner['decided_name'].startswith('Ensaio op')
    detail = supervisor.get(f"/api/incidents/{winner['incident_id']}")['incident']
    assert detail['event_count'] == 1
    assert len([e for e in detail['timeline'] if e['entry_type'] == 'crossing_review_decided']) == 1
    outsider.post(f"/api/geofences/crossing-reviews/{target['id']}/decision", body, 404)
    assert outsider.get('/api/geofences/crossing-reviews')['reviews'] == []
    noise = by_vehicle[405]
    discarded = op1.post(f"/api/geofences/crossing-reviews/{noise['id']}/decision", {
        'outcome': 'discarded', 'reason': 'Erro de GPS confirmado no roteiro sintético.',
        'expected_version': noise['version'], 'idempotency_key': 'review-noise-discard',
    }, 200)['review']
    assert discarded['incident_id'] is None and discarded['status'] == 'discarded'
    live = supervisor.get('/api/geofences/live-state')['geofences']
    states = {t['subject_id']: t for fence in live for t in fence['targets']}
    assert states[402]['crossing_review'] is None and states[405]['crossing_review'] is None
    assert states[402]['stable_state'] == 'inside'
    with db.connect() as conn, conn.cursor() as cursor:
        cursor.execute("SELECT COUNT(*) FROM monitoramento.audit_events "
                       "WHERE resource_type='geofence_review' AND resource_public_id=%s",
                       (str(target['id']),))
        assert cursor.fetchone()[0] == 1

    with db.connect() as conn, conn.cursor() as cursor:
        cursor.execute("INSERT INTO monitoramento.monitores(id,nome,tenant_id) VALUES (500,'Revisor de cercas',42)")
        cursor.execute("""INSERT INTO monitoramento.monitor_targets
            (monitor_id,target_type,vehicle_id,fonte_codigo) VALUES
            (500,'vehicle',404,'tracker')""")
        cursor.execute("""INSERT INTO monitoramento.monitor_targets
            (monitor_id,target_type,driver_id,fonte_codigo) VALUES
            (500,'driver',9424,'dirijabem')""")
        cursor.execute("""INSERT INTO monitoramento.agent_definitions
            (id,tenant_id,agent_key,display_name,monitor_id)
            VALUES (500,42,'review-local','Revisor de cercas simulado',500)""")
        conn.commit()
    config = create_configuration({
        'agent_key': 'review-local', 'objective': 'Analisar evidências de saída de cerca.',
        'instructions': 'Avalie a incerteza dos sinais e peça revisão quando faltar comprovação.',
        'provider_code': 'simulation-rules', 'model_code': 'rules-v1', 'created_by': 'ensaio',
        'change_reason': 'Verificar o fluxo de revisão de cerca', 'decision_policy': {'temperature': 0},
        'limits': {'timeout_seconds': 5, 'max_context_events': 10, 'max_actions_per_run': 1},
    })
    add_autonomy_policy(config['id'], {
        'autonomy_level': 'execute', 'max_autonomous_risk': 'medium',
        'allowed_autonomous_actions': ['review_geofence'], 'execution_mode': 'simulation',
    }, 'ensaio', 'Triagem restrita à simulação')
    activate_configuration(config['id'], 'ensaio', 'Ativar revisão simulada')
    review = by_vehicle[404]
    run = op1.post(f"/api/geofences/crossing-reviews/{review['id']}/analyze",
                   {'agent_key': 'review-local'}, 200)['run']
    assert run['status'] == 'succeeded' and run['provider_code'] == 'simulation-rules'
    assert run['decision']['classification'] == 'insufficient_evidence'
    assert run['decision']['authorization']['human_review_required']
    repeat = op1.post(f"/api/geofences/crossing-reviews/{review['id']}/analyze",
                      {'agent_key': 'review-local'}, 200)['run']
    assert repeat['public_id'] == run['public_id']
    op1.post(f"/api/geofences/crossing-reviews/{by_vehicle[403]['id']}/analyze",
             {'agent_key': 'review-local'}, 400)
    process_pending_reviews()
    process_pending_reviews()
    with db.connect() as conn, conn.cursor() as cursor:
        cursor.execute('SELECT COUNT(*) FROM monitoramento.agent_runs WHERE config_version_id=%s', (config['id'],))
        assert cursor.fetchone()[0] == 2
    _write_evidence('triagem-revisoes', {
        'schema_version': 'crossing-review-triage.v1', 'concurrent_http_statuses': [200, 409],
        'confirmed_incident_id': winner['incident_id'], 'confirmed_actor_type': winner['decided_type'],
        'idempotent_replay': replay['idempotent_replay'], 'discarded_incident_id': None,
        'agent_provider': run['provider_code'], 'agent_model': run['model_code'],
        'agent_classification': run['decision']['classification'],
        'human_review_required': True, 'autonomous_external_actions': 0, 'agent_runs': 2,
    })
    if os.getenv('AITRACK_R7_FRONTEND_DIST'):
        from playwright.sync_api import expect
        with _r7_browser(app, password) as page:
            page.get_by_role('button', name='Revisões de cerca', exact=True).click()
            dialog = page.get_by_role('dialog', name='Revisões de cerca')
            dialog.get_by_role('button', name=f"Revisão #{by_vehicle[415]['id']} ·", exact=False).click()
            dialog.get_by_label('Motivo da decisão').fill('GPS deslocado conforme o roteiro sintético de validação.')
            dialog.get_by_role('button', name='Descartar evidência', exact=True).click()
            expect(dialog.get_by_text('GPS deslocado conforme o roteiro sintético de validação.', exact=True)).to_be_visible()
            dialog.get_by_role('button', name=f"Revisão #{review['id']} ·", exact=False).click()
            dialog.get_by_label('Agente para análise').select_option('review-local')
            dialog.get_by_role('button', name='Analisar com agente', exact=True).click()
            analysis = dialog.get_by_role('status').filter(has_text='simulation-rules / rules-v1')
            expect(analysis).to_be_visible()
            analysis.scroll_into_view_if_needed()
            if directory := os.getenv('AITRACK_R7_EVIDENCE'):
                page.screenshot(path=Path(directory) / 'triagem-analise-agente.png')
            dialog.get_by_label('Estado da revisão').select_option('confirmed')
            dialog.get_by_role('button', name=f"Revisão #{target['id']} ·", exact=False).click()
            expect(dialog.get_by_text(f"Incidente #{winner['incident_id']}", exact=True)).to_be_visible()
            if directory := os.getenv('AITRACK_R7_EVIDENCE'):
                page.screenshot(path=Path(directory) / 'triagem-revisoes.png')


def test_agent_review_application_obeys_policy_and_records_agent_actor(r7, monkeypatch):
    from server import geofence_review_agents
    from server.agent_config_db import create_configuration, activate_configuration
    from server.agent_autonomy import add_autonomy_policy
    from server.ai_provider import DecisionResult
    from server.agent_decision_schema import canonical_decision

    db, app, password = r7
    supervisor = Session(app, 'supervisor', password)
    pending = supervisor.get('/api/geofences/crossing-reviews')['reviews']
    review = next(row for row in pending if row['vehicle_id'] == 424)
    config = create_configuration({
        'agent_key': 'review-local', 'objective': 'Validar a autorização da triagem de cercas.',
        'instructions': 'Use a evidência persistida para validar a ação na base isolada.',
        'provider_code': 'openai', 'model_code': 'isolated-provider-harness', 'created_by': 'ensaio',
        'change_reason': 'Exercitar a aplicação da autorização sem acesso externo',
        'decision_policy': {'temperature': 0},
        'limits': {'timeout_seconds': 5, 'max_context_events': 10, 'max_actions_per_run': 1},
    })
    add_autonomy_policy(config['id'], {
        'autonomy_level': 'execute', 'max_autonomous_risk': 'medium',
        'allowed_autonomous_actions': ['review_geofence'], 'execution_mode': 'live',
    }, 'ensaio', 'Exercício somente em MariaDB descartável')
    activate_configuration(config['id'], 'ensaio', 'Ativar provedor do harness')
    requests = []

    class ProviderHarness:
        def generate_decision(self, request):
            requests.append(request)
            assert request.context['crossing_review']['id'] == review['id']
            decision = {
                'schema_version': 'vehicle-monitoring-decision.v1',
                'classification': 'confirmed_incident', 'confidence': 0.9,
                'summary': 'Saída confirmada pela comprovação adicional do roteiro isolado.',
                'risk': {'level': 'medium', 'score': 50, 'rationale': 'Gabarito físico conhecido do ensaio.'},
                'evidence': [{'source': 'dirijabem', 'type': 'geofence_crossing_review',
                              'ref': str(review['id']), 'summary': 'Revisão persistida para o veículo do ensaio.'}],
                'proposed_actions': [{'type': 'review_geofence', 'priority': 'normal',
                                     'rationale': 'Confirmar a evidência do roteiro.', 'requires_approval': False}],
                'human_review': {'required': False, 'reason': 'Comprovação fornecida pelo roteiro de teste.'},
            }
            canonical, digest = canonical_decision(decision)
            return DecisionResult('openai', request.model, None, decision, canonical, digest, 0, 0)

    monkeypatch.setattr(geofence_review_agents, 'create_provider', lambda code: ProviderHarness())
    # A primeira análise é bloqueada pelo modo global de simulação, mesmo
    # quando a versão cadastrada pede execução live.
    with pytest.raises(ValueError, match='ambiente operacional'):
        geofence_review_agents.analyze_review(review['id'], 'review-local', tenant_id=42)
    assert next(row for row in supervisor.get('/api/geofences/crossing-reviews')['reviews']
                if row['id'] == review['id'])['status'] == 'pending'
    monkeypatch.setattr(geofence_review_agents, 'build_runtime_environment', lambda: {'mode': 'production'})
    run = geofence_review_agents.analyze_review(review['id'], 'review-local', tenant_id=42)
    assert run['status'] == 'succeeded'
    confirmed = next(row for row in supervisor.get('/api/geofences/crossing-reviews?status=confirmed')['reviews']
                     if row['id'] == review['id'])
    assert confirmed['decided_type'] == 'agent' and confirmed['decided_by'] == 'review-local'
    assert confirmed['agent_run_id'] == run['id'] and confirmed['incident_id']
    repeated = geofence_review_agents.analyze_review(review['id'], 'review-local', tenant_id=42)
    assert repeated['public_id'] == run['public_id'] and len(requests) == 2
    detail = supervisor.get(f"/api/incidents/{confirmed['incident_id']}")['incident']
    assert any(row['actor_type'] == 'agent' and row['entry_type'] == 'crossing_review_decided'
               for row in detail['timeline'])
    _write_evidence('triagem-agente-autorizacao', {
        'schema_version': 'crossing-review-agent-authorization.v1',
        'provider_transport': 'isolated in-process harness', 'external_llm_called': False,
        'global_simulation_blocked_live_policy': True, 'retry_after_block_succeeded': True,
        'actor_type': confirmed['decided_type'], 'agent_run_id': run['id'],
        'incident_id': confirmed['incident_id'], 'repeated_run_id': repeated['id'],
        'external_actions': 0,
    })

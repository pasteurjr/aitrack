"""Ensaio dos dois simuladores com API autenticada e MariaDB por socket privado."""

from datetime import datetime, timedelta
import json
import os
from pathlib import Path
from shutil import which
import socketserver
import threading

import mysql.connector
import pytest

from scripts.run_local_recovery_drill import Database, PROJECT


INSIDE = (-46.6333, -23.5505)
OUTSIDE = (-46.6200, -23.5470)
EMAIL = 'operador@ensaio.invalid'
PASSWORD = 'SenhaDeEnsaio123'
DEVICE = 'SIM-A02'
DRIVER = 992

BASE_SCHEMA = """
CREATE DATABASE tracker CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci;
CREATE TABLE tracker.veiculos (
    VEICOD INT PRIMARY KEY AUTO_INCREMENT, VEIPLACA VARCHAR(20), VEI_DEVICE_ID VARCHAR(50)
);
CREATE TABLE tracker.localizacao (
    LOCCOD INT PRIMARY KEY AUTO_INCREMENT, FK_VEICOD INT, LOCLATLONG POINT,
    DATAHORA DATETIME, VELATU FLOAT, ALTITUDE FLOAT, ORIENT VARCHAR(10)
);
INSERT INTO tracker.veiculos VALUES (1,'SIMT02','SIM-A02');
CREATE DATABASE dirijabem CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci;
CREATE TABLE dirijabem.usuario (CODUSU INT PRIMARY KEY, NOMUSU VARCHAR(100));
CREATE TABLE dirijabem.viagem (
    CODVIA INT PRIMARY KEY AUTO_INCREMENT, CODUSU INT, DATAHORINI DATETIME,
    DATAHORFIN DATETIME, PLACA VARCHAR(20), SCORE FLOAT
);
CREATE TABLE dirijabem.localizacaodados (
    LOCDADCOD INT PRIMARY KEY AUTO_INCREMENT, CODVIA INT, DATAHORA DATETIME,
    coords POINT, VELATU FLOAT, ACELLINATU FLOAT, VARDIRATU FLOAT, KEY (CODVIA)
);
INSERT INTO dirijabem.usuario VALUES (992,'Motorista sintético'), (993,'Outra empresa');
"""

SEED = """
INSERT INTO monitoramento.tenants(id,public_id,slug,name)
VALUES (42,UUID(),'ensaio','Ensaio'), (43,UUID(),'externa','Outra empresa');
INSERT INTO monitoramento.veiculos(id,public_id,placa)
VALUES (1,UUID(),'SIMT02'), (2,UUID(),'SIMD99');
INSERT INTO monitoramento.veiculo_identidades (vehicle_id,fonte_codigo,tipo_identidade,valor_externo)
VALUES (1,'tracker','device_id','SIM-A02'), (1,'tracker','vehicle_id','1'),
       (2,'dirijabem','plate','SIMD99');
INSERT INTO monitoramento.motoristas(id,public_id) VALUES (2,UUID()), (3,UUID());
INSERT INTO monitoramento.motorista_identidades (driver_id,fonte_codigo,tipo_identidade,valor_externo)
VALUES (2,'dirijabem','user_id','992'), (3,'dirijabem','user_id','993');
INSERT INTO monitoramento.veiculo_motorista_vinculos (vehicle_id,driver_id,fonte_codigo,valido_desde)
VALUES (2,2,'dirijabem','2020-01-01');
INSERT INTO monitoramento.tenant_source_bindings (tenant_id,source_code,external_type,external_value)
VALUES (42,'tracker','device_id','SIM-A02'), (42,'dirijabem','user_id','992'),
       (43,'dirijabem','user_id','993');
"""


def _publish_tracker(socket_server, protocol, send_packet, positions, base_time):
    class Handler(socketserver.BaseRequestHandler):
        def handle(self):
            socket_server.handle_connection(self.request, self.client_address)

    with socketserver.TCPServer(('127.0.0.1', 0), Handler) as receiver:
        receiver.timeout = 5
        for index, ((lon, lat), speed) in enumerate(positions):
            packet = protocol(
                DEVICE, lat, lon, speed, 90, 1, 13.8,
                observed_at=base_time + timedelta(seconds=index * 2),
            )
            send_packet(packet, *receiver.server_address)
            receiver.handle_request()


def _check_browser(app, assets, evidence, expected_driver):
    from playwright.sync_api import expect, sync_playwright
    from werkzeug.middleware.shared_data import SharedDataMiddleware
    from werkzeug.serving import make_server

    static = SharedDataMiddleware(app, {'/': str(assets)})

    def serve(environ, start_response):
        if environ['PATH_INFO'] == '/':
            environ['PATH_INFO'] = '/index.html'
        return static(environ, start_response)

    with make_server('127.0.0.1', 0, serve, threaded=True) as server:
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()
        origin = f'http://127.0.0.1:{server.server_port}'
        try:
            with sync_playwright() as playwright, playwright.chromium.launch() as browser:
                page = browser.new_page(viewport={'width': 1440, 'height': 950})
                page.route('**/*', lambda route: (
                    route.continue_() if route.request.url.startswith(origin + '/') else route.abort()
                ))
                mutations = []
                page.on('request', lambda req: mutations.append(req.url)
                        if req.method == 'POST' and '/api/dirijabem/' in req.url else None)
                page.goto(origin)
                page.get_by_label('E-mail').fill(EMAIL)
                page.get_by_label('Senha', exact=True).fill(PASSWORD)
                page.get_by_role('button', name='Entrar', exact=True).click()
                tracker = page.get_by_label('Veículo Tracker')
                expect(tracker.get_by_role('option', name='SIMT02 (SIM-A02)')).to_have_count(1)
                with page.expect_response(lambda res: res.url.endswith('/api/positions/latest/1')) as latest:
                    tracker.select_option(DEVICE)
                assert latest.value.status == 200
                users = page.get_by_label('Motorista Dirija Bem')
                expect(users.get_by_role('option', name=expected_driver)).to_have_count(1)
                expect(users.get_by_role('option', name='Outra empresa')).to_have_count(0)
                with page.expect_response(lambda res: '/api/dirijabem/user/992/route' in res.url) as route:
                    users.select_option(str(DRIVER))
                assert len(route.value.json()) == 1
                expect(page.locator('.dirijabem-marker')).to_be_visible()
                assert mutations == []
                if evidence:
                    page.screenshot(path=evidence / 'rota-dirijabem.png')
                page.get_by_role('button', name='Incidentes', exact=False).click()
                expect(page.get_by_text('Frenagem brusca detectada', exact=True).first).to_be_visible()
                expect(page.get_by_text('Excesso de velocidade detectado', exact=True).first).to_be_visible()
                if evidence:
                    page.screenshot(path=evidence / 'incidentes-duas-fontes.png')
        finally:
            server.shutdown()
            thread.join(timeout=5)


def test_tracker_and_dirijabem_feed_incidents_and_live_api(tmp_path, monkeypatch, capsys):
    if not all(which(name) for name in ('mariadb-install-db', 'mariadbd', 'mariadb')):
        pytest.skip('binários MariaDB local indisponíveis')
    monkeypatch.chdir(PROJECT)
    monkeypatch.setenv('AITRACK_OPERATION_MODE', 'simulation')
    monkeypatch.setenv('AITRACK_TRACKER_MODE', 'simulation')
    monkeypatch.setenv('AITRACK_DIRIJABEM_MODE', 'simulation')
    monkeypatch.setenv('AITRACK_COOKIE_SECURE', 'false')
    db = Database(tmp_path / 'mariadb')
    with db.start():
        db.sql(BASE_SCHEMA.encode())
        for number in (3, 6, *range(10, 71)):
            migration, = (PROJECT / 'migrations').glob(f'{number:03}_*.sql')
            db.sql((b'USE tracker;\n' if number == 3 else b'') + migration.read_bytes())
        db.sql(SEED.encode())

        original_connect = mysql.connector.connect

        def connect_private(**config):
            schema = config.get('database') or 'tracker'
            assert schema in {'tracker', 'monitoramento', 'dirijabem'}
            return original_connect(database=schema, user=db.user,
                                    unix_socket=str(db.socket), use_pure=True,
                                    connection_timeout=3)

        monkeypatch.setattr(mysql.connector, 'connect', connect_private)
        monkeypatch.setattr(mysql.connector.pooling, 'connect', connect_private)
        from server import behavioral_engine, db_handler, dirijabem_geofence_ingestor
        from server import geofence_assignment_db, geofence_db, geofence_engine, socket_server
        from server.api import app
        from server.auth_service import create_user
        from server.geofence_geometry import normalize_geometry
        from dirijabem_continuous_simulator import VirtualDriver
        from simulator import get_suntech_packet
        from tracker_scenario_simulator import send_packet

        class PrivatePool:
            def get_connection(self):
                return connect_private(database='tracker')

        monkeypatch.setattr(db_handler, 'cnx_pool', PrivatePool())
        monkeypatch.setattr(db_handler, 'USE_FILE_STORAGE', False)
        monkeypatch.setattr(geofence_engine, 'CONFIRMATION_SAMPLES', 2)
        behavioral_engine.reset_all()
        geofence_engine.clear_assignment_cache()
        try:
            create_user(EMAIL, 'Operador de ensaio', PASSWORD, 'ensaio', 'platform_admin')
            create_user('externa@ensaio.invalid', 'Outro operador', PASSWORD, 'externa', 'platform_admin')
            for vehicle_id in (1, 2):
                fence = geofence_db.create_geofence({
                    'nome': f'Cerca sintética {vehicle_id}', 'regra': 'allowed',
                    'status': 'active', 'actor_id': 'ensaio', 'change_reason': 'Ensaio integrado',
                }, normalize_geometry({
                    'type': 'Circle', 'center': list(INSIDE), 'radius_meters': 300,
                }), tenant_id=42)
                geofence_assignment_db.assign_target(fence['public_id'], {
                    'target_type': 'vehicle', 'target_id': vehicle_id, 'actor_id': 'ensaio',
                })

            base_time = datetime.now().replace(microsecond=0) - timedelta(seconds=25)
            _publish_tracker(socket_server, get_suntech_packet, send_packet, [
                (INSIDE, 79), (OUTSIDE, 85), (OUTSIDE, 85), (OUTSIDE, 85),
            ], base_time)
            assert dirijabem_geofence_ingestor.poll_once() == 0

            driver = VirtualDriver(99, DRIVER, profile='excellent')
            points = [
                {'coords': point, 'VELATU': speed, 'ACELLINATU': 0.0, 'VARDIRATU': 0.0}
                for point, speed in [(INSIDE, 60), (OUTSIDE, 25), (OUTSIDE, 25), (OUTSIDE, 45)]
            ]
            monkeypatch.setattr(driver.route_generator, 'generate_route', lambda **kw: points)
            monkeypatch.setattr(driver.route_generator, 'inject_realistic_events', lambda p, **kw: p)
            driver.start_new_trip()
            for i in range(len(points)):
                assert driver.emit_next_point(observed_at=base_time + timedelta(seconds=2*i))
            assert dirijabem_geofence_ingestor.poll_once() == 4
            assert dirijabem_geofence_ingestor.poll_once() == 0

            with app.test_client() as client:
                def get(path):
                    response = client.get(path)
                    assert response.status_code == 200, (path, response.status_code, response.get_json())
                    return response.get_json()

                assert client.post('/api/auth/login', json={'email': EMAIL, 'password': PASSWORD}).status_code == 200
                assert get('/api/dirijabem/users') == [{'codusu': DRIVER, 'name': 'Motorista sintético'}]
                db.sql("UPDATE dirijabem.usuario SET NOMUSU='Motorista atualizado' WHERE CODUSU=992".encode())
                assert get('/api/dirijabem/users') == [{'codusu': DRIVER, 'name': 'Motorista atualizado'}]
                assert len(get('/api/dirijabem/user/992/route?source=simulation')) == 4
                assert get('/api/dirijabem/user/992/position?source=simulation')['codvia'] == driver.current_codvia
                assert get('/api/posicoes')[0]['VEI_DEVICE_ID'] == DEVICE
                incidents = get('/api/incidents?limit=20')['incidents']
                assert {(i['primary_source'], i['incident_type']) for i in incidents} == {
                    ('tracker', 'speeding'), ('tracker', 'geofence_violation'),
                    ('dirijabem', 'harsh_brake'), ('dirijabem', 'harsh_accel'),
                    ('dirijabem', 'geofence_violation'),
                }
                assert len(incidents) == 5
                output = capsys.readouterr().out
                assert 'SUCESSO: Posição salva' not in output
                assert 'Behavioral Score:' not in output
                assert '[API-ROUTE]' not in output
                assert client.post('/api/auth/login', json={
                    'email': 'externa@ensaio.invalid', 'password': PASSWORD,
                }).status_code == 200
                assert get('/api/dirijabem/users') == [{'codusu': 993, 'name': 'Outra empresa'}]
                assert get('/api/incidents?limit=20')['total'] == 0

            with db.connect() as conn, conn.cursor() as cursor:
                for table, count in (
                    ('tracker.localizacao', 4), ('tracker.eventos', 1),
                    ('dirijabem.viagem', 1), ('dirijabem.localizacaodados', 4),
                    ('monitoramento.geofence_events', 2), ('monitoramento.incidents', 5),
                    ('monitoramento.incident_timeline', 5),
                ):
                    cursor.execute(f'SELECT COUNT(*) FROM {table}')
                    assert cursor.fetchone()[0] == count, table
                cursor.execute("""SELECT source_code FROM monitoramento.integration_health
                                   WHERE status='healthy' ORDER BY source_code""")
                assert cursor.fetchall() == [('dirijabem',), ('tracker',)]

            db.sql(b"""
                INSERT INTO dirijabem.viagem(CODUSU,DATAHORINI,DATAHORFIN,PLACA)
                VALUES(992,NOW(),'1900-01-01','LIVE992');
                INSERT INTO dirijabem.localizacaodados(CODVIA,DATAHORA,coords,VELATU)
                SELECT LAST_INSERT_ID(),NOW(),POINT(-46.6200,-23.5470),35;
            """)
            assets = os.getenv('AITRACK_DRILL_FRONTEND_DIST')
            if assets:
                evidence_dir = os.getenv('AITRACK_DRILL_EVIDENCE')
                evidence = Path(evidence_dir) if evidence_dir else None
                if evidence:
                    evidence.mkdir(parents=True, exist_ok=True)
                _check_browser(app, Path(assets), evidence, 'Motorista atualizado')
                if evidence:
                    (evidence / 'resultado.json').write_text(json.dumps({
                        'tracker_positions': 4, 'tracker_events': 1, 'dirijabem_trips': 2,
                        'dirijabem_points': 5, 'geofence_events': 2, 'incidents': 5,
                        'reingested_dirijabem_points': 0, 'browser_validated': True,
                    }, indent=2) + '\n')
        finally:
            behavioral_engine.reset_all()
            geofence_engine.clear_assignment_cache()

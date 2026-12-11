"""Homologação autenticada com duas empresas em um MariaDB por socket privado."""

from datetime import datetime, timedelta, timezone
import json
import os
import re
from pathlib import Path
from secrets import token_hex
from shutil import which
import threading

import mysql.connector
import pytest

from scripts.run_local_recovery_drill import Database, PROJECT
from test_simulator_flow_isolated_mysql import BASE_SCHEMA, SEED


SCENARIO = """
INSERT INTO tracker.veiculos VALUES (2,'SIMBET2','SIM-BETA');
INSERT INTO tracker.localizacao(FK_VEICOD,LOCLATLONG,DATAHORA,VELATU,ALTITUDE,ORIENT)
VALUES (1,POINT(-23.5505,-46.6333),NOW(),43,800,'90'),
       (2,POINT(-23.5670,-46.6400),NOW(),32,805,'95');
INSERT INTO tracker.eventos(tipo_evento_id,veicod,device_id,timestamp,severidade)
VALUES (1,1,'SIM-A02',UTC_TIMESTAMP(),'high'), (3,2,'SIM-BETA',UTC_TIMESTAMP(),'high'),
       (3,2,'SIM-BETA',UTC_TIMESTAMP(),'high');
INSERT INTO monitoramento.veiculos(id,public_id,placa) VALUES (3,UUID(),'SIMBET2');
INSERT INTO monitoramento.veiculo_identidades(vehicle_id,fonte_codigo,tipo_identidade,valor_externo)
VALUES (3,'tracker','device_id','SIM-BETA'), (3,'tracker','vehicle_id','2');
INSERT INTO monitoramento.veiculo_motorista_vinculos(vehicle_id,driver_id,fonte_codigo,valido_desde)
VALUES (1,3,'dirijabem','2020-01-01');
INSERT INTO monitoramento.tenant_source_bindings(tenant_id,source_code,external_type,external_value)
VALUES (43,'tracker','device_id','SIM-BETA');
INSERT INTO monitoramento.incidents(id,tenant_id,correlation_key,vehicle_id,incident_type,
  title,summary,severity,primary_source)
VALUES (501,42,'alpha-incident',1,'speeding','Excesso Alfa','Evidência sintética Alfa','high','tracker'),
       (502,43,'beta-incident',3,'harsh_brake','Frenagem Beta','Evidência sintética Beta','high','tracker');
INSERT INTO monitoramento.monitores(id,tenant_id,nome,tipo_monitor)
VALUES (501,42,'Monitor Alfa','safety'), (502,43,'Monitor Beta','safety'),
       (503,NULL,'Monitor sem dono verificado','safety');
INSERT INTO monitoramento.agent_definitions(tenant_id,agent_key,monitor_id,display_name)
VALUES (42,'alpha-agent',501,'Agente Alfa'), (43,'beta-agent',502,'Agente Beta');
"""

ROLES = {
    'viewer': 'ensaio', 'operator': 'ensaio', 'configurator': 'ensaio',
    'supervisor': 'ensaio', 'auditor': 'ensaio', 'beta': 'externa',
}


@pytest.fixture(scope='module')
def homologation(tmp_path_factory):
    if not all(which(name) for name in ('mariadb-install-db', 'mariadbd', 'mariadb')):
        pytest.skip('binários MariaDB local indisponíveis')
    db = Database(tmp_path_factory.mktemp('tenant-homologation') / 'mariadb')
    with db.start(), pytest.MonkeyPatch.context() as patch:
        patch.chdir(PROJECT)
        for setting in ('OPERATION', 'TRACKER', 'DIRIJABEM'):
            patch.setenv(f'AITRACK_{setting}_MODE', 'simulation')
        patch.setenv('AITRACK_COOKIE_SECURE', 'false')
        db.sql(BASE_SCHEMA.encode())
        for number in (3, 6, *range(10, 70), 68, 69):
            migration, = (PROJECT / 'migrations').glob(f'{number:03}_*.sql')
            db.sql((b'USE tracker;\n' if number == 3 else b'') + migration.read_bytes())
        db.sql((SEED + SCENARIO).encode())
        original_connect = mysql.connector.connect

        def connect_private(**config):
            schema = config.get('database') or 'tracker'
            assert schema in {'tracker', 'monitoramento', 'dirijabem'}
            return original_connect(database=schema, user=db.user, unix_socket=str(db.socket),
                                    use_pure=True, connection_timeout=3)

        patch.setattr(mysql.connector, 'connect', connect_private)
        patch.setattr(mysql.connector.pooling, 'connect', connect_private)
        from server.api import app
        from server.auth_service import create_user

        password = 'Isolada-' + token_hex(16)
        for role, tenant in ROLES.items():
            create_user(f'{role}@homologacao.invalid', f'Conta {role}', password, tenant,
                        'platform_admin' if role == 'beta' else role)
        yield app, db, password


class Session:
    def __init__(self, app, role, password):
        self.client = app.test_client()
        self.me = self.call('POST', '/api/auth/login', 200, csrf=False, body={
            'email': f'{role}@homologacao.invalid', 'password': password,
        })

    def call(self, method, path, status=200, body=None, csrf=True):
        token = self.client.get_cookie('aitrack_csrf')
        headers = {'X-CSRF-Token': token.value} if token and csrf else {}
        response = self.client.open(path, method=method, json=body, headers=headers)
        data = response.get_json()
        assert response.status_code == status, (method, path, response.status_code, data)
        return data

    def get(self, path, status=200):
        return self.call('GET', path, status)

    def post(self, path, body, status=201):
        return self.call('POST', path, status, body=body)


def test_scope_and_roles(homologation):
    app, db, password = homologation
    alpha = Session(app, 'viewer', password)
    beta = Session(app, 'beta', password)
    configurator = Session(app, 'configurator', password)
    operator = Session(app, 'operator', password)
    assert app.test_client().get('/api/v1/vehicles').status_code == 401

    assert {v['vehicle_id'] for v in alpha.get('/api/v1/vehicles')['vehicles']} == {1, 2}
    assert {v['vehicle_id'] for v in beta.get('/api/v1/vehicles')['vehicles']} == {1, 3}
    assert 'SIM-A02' not in str(beta.get('/api/v1/vehicles'))
    assert '993' not in str(alpha.get('/api/v1/vehicles'))
    assert {p['VEI_DEVICE_ID'] for p in alpha.get('/api/posicoes')} == {'SIM-A02'}
    assert {p['VEI_DEVICE_ID'] for p in beta.get('/api/posicoes')} == {'SIM-BETA'}
    alpha.get('/api/positions/latest/1')
    alpha.get('/api/positions/latest/2', 404)
    assert {u['codusu'] for u in alpha.get('/api/dirijabem/users')} == {992}
    assert {u['codusu'] for u in beta.get('/api/dirijabem/users')} == {993}
    alpha.get('/api/dirijabem/user/993/route', 404)
    alpha.get('/api/vehicles/3/sensors', 404)
    beta.get('/api/vehicles/1/commands', 404)
    assert {i['id'] for i in alpha.get('/api/incidents')['incidents']} == {501}
    assert {i['id'] for i in beta.get('/api/incidents')['incidents']} == {502}
    assert alpha.get('/api/incidents/501')['incident']['codusu'] is None
    assert alpha.get('/api/incidents/501')['incident']['device_id'] == 'SIM-A02'
    assert {m['id'] for m in alpha.get('/api/monitors')} == {501}
    assert {m['id'] for m in beta.get('/api/monitors')} == {502}
    alpha.get('/api/monitors/502', 404)
    alpha.get('/api/agent-configurations/agents', 403)
    assert {a['agent_key'] for a in configurator.get('/api/agent-configurations/agents')['agents']} == {'alpha-agent'}
    assert {a['agent_key'] for a in beta.get('/api/agent-configurations/agents')['agents']} == {'beta-agent'}
    assert alpha.get('/api/agent-controls/501')['control']['control_state'] == 'active'
    alpha.get('/api/agent-controls/502', 404)
    change = {'expected_version': 1, 'reason': 'Pausa validada pelo operador',
              'idempotency_key': 'homologation-pause', 'actor_id': 'ignorado', 'actor_name': 'ignorado'}
    assert operator.call('POST', '/api/agent-controls/501/pause', 403, csrf=False, body=change)['code'] == 'CSRF_INVALID'
    alpha.post('/api/agent-controls/501/pause', change, 403)
    operator.post('/api/agent-controls/502/pause', change, 404)
    assert operator.post('/api/agent-controls/501/pause', change, 200)['control']['control_state'] == 'paused'
    assert operator.post('/api/agent-controls/501/pause', change, 200)['control']['idempotent_replay']
    beta.get('/api/agent-controls/501', 404)
    configurator.post('/api/monitors/501/vehicles', {'veicod': 2, 'device_id': 'SIM-BETA'}, 404)
    configurator.post('/api/monitors/502/vehicles', {'veicod': 1, 'device_id': 'SIM-A02'}, 404)
    configurator.post('/api/monitors/501/vehicles', {'veicod': 1, 'device_id': 'SIM-A02'})
    assert configurator.get('/api/monitors/501/vehicles')[0]['device_id'] == 'SIM-A02'
    configurator.get('/api/monitors/501/vehicles/unified')
    assert alpha.get('/api/monitors/stats')['total_monitores'] == 1

    with db.connect() as connection, connection.cursor() as cursor:
        cursor.execute('SELECT actor_id,actor_name FROM monitoramento.agent_incident_control_audit WHERE incident_id=501')
        assert cursor.fetchall() == [(operator.me['user']['public_id'], 'Conta operator')]


def test_geofences_notifications_and_reports(homologation):
    app, db, password = homologation
    configurator = Session(app, 'configurator', password)
    operator = Session(app, 'operator', password)
    auditor = Session(app, 'auditor', password)
    beta = Session(app, 'beta', password)

    fence = {'nome': 'Cerca Alfa', 'regra': 'allowed', 'status': 'active',
             'geometry': {'type': 'Circle', 'center': [-46.6333, -23.5505], 'radius_meters': 300}}
    operator.post('/api/geofences', fence, 403)
    a = configurator.post('/api/geofences', fence)['geofence']
    b = beta.post('/api/geofences', {**fence, 'nome': 'Cerca Beta'})['geofence']
    ap, bp = f"/api/geofences/{a['public_id']}", f"/api/geofences/{b['public_id']}"
    assert set(v['id'] for v in configurator.get('/api/geofences/assignment-options')['vehicles']) == {1, 2}
    configurator.get(bp + '/assignments', 404)
    configurator.post(bp + '/assignments', {'target_type': 'vehicle', 'target_id': 1}, 404)
    configurator.post(ap + '/assignments', {'target_type': 'vehicle', 'target_id': 3}, 400)
    configurator.post(ap + '/assignments', {'target_type': 'vehicle', 'target_id': 1})
    configurator.post('/api/geofences/monitoring-groups', {'nome': 'Grupo inválido', 'vehicle_ids': [3]}, 400)
    group = configurator.post('/api/geofences/monitoring-groups', {'nome': 'Grupo Alfa', 'driver_ids': [2]})['group']
    configurator.post(ap + '/assignments', {'target_type': 'group', 'target_id': group['id']})
    beta.post(bp + '/assignments', {'target_type': 'group', 'target_id': group['id']}, 400)
    assert len(configurator.get(ap + '/assignments')['assignments']) == 2
    assert {f['public_id'] for f in configurator.get('/api/geofences/live-state')['geofences']} == {a['public_id']}
    assert {f['public_id'] for f in beta.get('/api/geofences/live-state')['geofences']} == {b['public_id']}

    note = {'incident_id': 501, 'recipient_ref': 'operations', 'title': 'Mensagem teste',
            'body': 'Notificação interna de homologação', 'idempotency_key': 'note',
            'correlation_id': 'homologation-note'}
    operator.post('/api/internal-notifications', {**note, 'incident_id': 502}, 404)
    n1 = operator.post('/api/internal-notifications', note)
    n2 = beta.post('/api/internal-notifications', {**note, 'incident_id': 502})
    assert n1['public_id'] != n2['public_id']
    assert [row['public_id'] for row in operator.get('/api/internal-notifications')['notifications']] == [n1['public_id']]
    read_path = f"/api/internal-notifications/{n1['public_id']}/read"
    command = {'expected_version': 1, 'idempotency_key': 'read'}
    beta.post(read_path, command, 404)
    assert not operator.post(read_path, command, 200)['unread']

    now = datetime.now(timezone.utc)
    period = {'from': (now - timedelta(hours=1)).isoformat(), 'to': (now + timedelta(hours=1)).isoformat(),
              'timezone': 'UTC', 'mode': 'unified'}
    from server.incident_correlator import correlate_episode

    with db.connect() as connection, connection.cursor(dictionary=True) as cursor:
        incident = correlate_episode(cursor, {
            'source': 'dirijabem', 'codusu': 992, 'plate': 'SIMD99',
            'episode_id': 'test-homologation-dirijabem', 'type': 'harsh_accel',
            'timestamp': now, 'severity': 'high',
        })
        assert incident['incident_created']
        connection.commit()
    report_a = auditor.post('/api/reports/behavior', period)
    report_b = beta.post('/api/reports/behavior', period)
    assert report_a['public_id'] != report_b['public_id']
    assert {r['event_type'] for r in report_a['summary']['rows']} == {'harsh_brake', 'harsh_accel'}
    assert {r['event_type'] for r in report_b['summary']['rows']} == {'speeding'}
    export = {**period, 'idempotency_key': 'same-export-key', 'format': 'json'}
    operator.post('/api/report-exports', export, 403)
    export_a = auditor.post('/api/report-exports', export)
    export_b = beta.post('/api/report-exports', export)
    assert export_a['public_id'] != export_b['public_id']
    for export_result, tracker_total, driver_total in ((export_a, 1, 1), (export_b, 2, 0)):
        rows = json.loads(export_result['content'])['rows']
        assert {row['source']: row['event_count'] for row in rows} == {
            'tracker': tracker_total, 'dirijabem': driver_total,
        }
    assert auditor.post('/api/report-exports', export)['idempotent_replay']


def test_routes_and_false_negative(homologation):
    from server.route_detection_db import evaluate_tracker_position

    app, db, password = homologation
    configurator = Session(app, 'configurator', password)
    supervisor = Session(app, 'supervisor', password)
    beta = Session(app, 'beta', password)
    now = datetime.now(timezone.utc)
    start = (now - timedelta(minutes=10)).isoformat()
    end = (now + timedelta(hours=1)).isoformat()
    route = {
        'name': 'Rota de homologação', 'actor_id': 'identidade legada',
        'reason': 'Homologação de acesso à rota', 'corridor_meters': 100,
        'geometry': {'type': 'LineString', 'coordinates': [[-46.6333, -23.5505], [-46.6300, -23.5490]]},
    }
    ra = configurator.post('/api/routes', route)['route']
    rb = beta.post('/api/routes', route)['route']
    root_a = f"/api/routes/{ra['public_id']}"
    root_b = f"/api/routes/{rb['public_id']}"
    assignment = {'vehicle_id': 1, 'timezone_name': 'UTC', 'valid_from': start, 'valid_until': end}
    configurator.post(root_b + '/assignments', assignment, 404)
    configurator.post(root_a + '/assignments', {**assignment, 'vehicle_id': 3}, 404)
    aa = configurator.post(root_a + '/assignments', assignment)['assignment']
    # O mesmo canônico tem um Tracker da Alfa e um motorista da Beta.
    ab = beta.post(root_b + '/assignments', assignment)['assignment']
    create_a = f"/api/routes/assignments/{aa['public_id']}/executions"
    create_b = f"/api/routes/assignments/{ab['public_id']}/executions"
    execution = {'planned_start_at': start, 'planned_end_at': end, 'idempotency_key': 'route-ensaio'}
    configurator.post(create_b, execution, 404)
    ea = configurator.post(create_a, execution)['execution']
    eb = beta.post(create_b, execution)['execution']
    assert ea['public_id'] != eb['public_id']
    assert configurator.post(create_a, execution)['execution']['idempotent_replay']
    execution_a = f"/api/routes/executions/{ea['public_id']}"
    execution_b = f"/api/routes/executions/{eb['public_id']}"
    start_command = {'expected_version': 1, 'idempotency_key': 'route-start'}
    configurator.post(execution_b + '/start', start_command, 404)
    configurator.post(execution_a + '/start', start_command, 200)
    beta.post(execution_b + '/start', start_command, 200)
    configurator.get(execution_b + '/replay', 404)
    beta.get(execution_a + '/replay', 404)
    evaluate_tracker_position(
        'SIM-A02', 1, longitude=-46.6333, latitude=-23.5505, speed_kmh=32,
        observed_at=now.replace(tzinfo=None), accuracy_m=5, external_position_id='homologation-route-point',
    )
    with db.connect() as connection, connection.cursor() as cursor:
        cursor.execute('SELECT execution_id,source FROM monitoramento.route_position_receipts')
        assert cursor.fetchall() == [(ea['id'], 'tracker')]
    assert configurator.get(execution_a + '/replay')['mode'] == 'replay'

    report = {
        'vehicle_id': 3, 'incident_type': 'geofence_exit', 'title': 'Saída informada pelo supervisor',
        'notes': 'Ocorrência sintética conferida na portaria', 'severity': 'high',
        'classification_reason': 'detector_gap', 'occurred_at': now.isoformat(), 'idempotency_key': 'observacao-ensaio',
    }
    supervisor.post('/api/incidents/false-negatives', report, 404)
    created = supervisor.post('/api/incidents/false-negatives', {**report, 'vehicle_id': 1})['incident']
    assert created['detection_outcome'] == 'false_negative'
    assert supervisor.post('/api/incidents/false-negatives', {**report, 'vehicle_id': 1})['incident']['idempotent_replay']
    assert beta.post('/api/incidents/false-negatives', report)['incident']['id'] != created['id']


def test_geofence_source_boundaries(homologation):
    from server.geofence_engine import clear_assignment_cache, evaluate_dirijabem_position, evaluate_tracker_position

    app, db, password = homologation
    alpha = Session(app, 'configurator', password)
    beta = Session(app, 'beta', password)
    for operator, name in ((alpha, 'Cerca mista Alfa'), (beta, 'Cerca mista Beta')):
        created = operator.post('/api/geofences', {
            'nome': name, 'regra': 'allowed', 'status': 'active',
            'geometry': {'type': 'Circle', 'center': [-46.6333, -23.5505], 'radius_meters': 350},
        })['geofence']
        operator.post(f"/api/geofences/{created['public_id']}/assignments",
                      {'target_type': 'vehicle', 'target_id': 1})
    clear_assignment_cache()
    try:
        evaluate_tracker_position('SIM-A02', 1, -46.6333, -23.5505,
                                  external_position_id='boundary-tracker')
        evaluate_dirijabem_position(993, -46.6333, -23.5505,
                                   external_position_id='boundary-dirijabem')
        with db.connect() as connection, connection.cursor() as cursor:
            cursor.execute("""
                SELECT f.nome,s.last_source FROM monitoramento.geofence_target_states s
                JOIN monitoramento.geofence_assignments a ON a.id=s.assignment_id
                JOIN monitoramento.geofences f ON f.id=a.geofence_id
                WHERE f.nome IN ('Cerca mista Alfa', 'Cerca mista Beta')
            """)
            assert set(cursor.fetchall()) == {('Cerca mista Alfa', 'tracker'), ('Cerca mista Beta', 'dirijabem')}
    finally:
        clear_assignment_cache()


def test_browser_keyboard_homologation(homologation):
    assets = os.environ.get('AITRACK_HOMOLOGATION_DIST')
    if not assets:
        pytest.skip('informe AITRACK_HOMOLOGATION_DIST para executar Chromium')
    from playwright.sync_api import expect, sync_playwright
    from werkzeug.middleware.shared_data import SharedDataMiddleware
    from werkzeug.serving import make_server

    app, db, password = homologation
    static = SharedDataMiddleware(app, {'/': assets})
    evidence_dir = os.environ.get('AITRACK_HOMOLOGATION_EVIDENCE')
    evidence = Path(evidence_dir) if evidence_dir else None
    if evidence:
        evidence.mkdir(parents=True, exist_ok=True)

    def serve(environ, start_response):
        if environ['PATH_INFO'] == '/':
            environ['PATH_INFO'] = '/index.html'
        return static(environ, start_response)

    def keyboard_focus(page, target):
        expect(target).to_be_visible()
        for _ in range(130):
            if target.evaluate('(element) => document.activeElement === element'):
                return
            page.keyboard.press('Tab')
        expect(target).to_be_focused()

    def press(page, target, key='Enter'):
        keyboard_focus(page, target)
        page.keyboard.press(key)

    def enter_text(page, target, value):
        keyboard_focus(page, target)
        page.keyboard.press('Control+a')
        page.keyboard.insert_text(value)

    def login(page, origin, role):
        page.goto(origin)
        enter_text(page, page.get_by_label('E-mail'), f'{role}@homologacao.invalid')
        enter_text(page, page.get_by_label('Senha', exact=True), password)
        press(page, page.get_by_role('button', name='Entrar', exact=True))

    def screenshot(page, name):
        if evidence:
            page.screenshot(path=evidence / (name + '.png'))

    with make_server('127.0.0.1', 0, serve, threaded=True) as server:
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()
        origin = f'http://127.0.0.1:{server.server_port}'
        try:
            with sync_playwright() as playwright, playwright.chromium.launch() as browser:
                def page_for_role():
                    page = browser.new_page(viewport={'width': 1440, 'height': 960}, locale='pt-BR')
                    page.set_default_timeout(5000)
                    page.route('**/*', lambda route: (
                        route.continue_() if route.request.url.startswith(origin + '/') else route.abort()
                    ))
                    return page

                viewer = page_for_role()
                login(viewer, origin, 'viewer')
                nav = viewer.get_by_role('navigation', name='Navegação principal')
                fleet = viewer.get_by_role('region', name='FROTA UNIFICADA')
                tracker = fleet.get_by_role('button', name=re.compile('SIMT02'))
                press(viewer, tracker, 'Space')
                expect(tracker).to_have_attribute('aria-pressed', 'true')
                expect(fleet.get_by_role('button', name=re.compile('SIMBET2'))).to_have_count(0)
                expect(viewer.get_by_role('button', name='Criar cerca', exact=False)).to_have_count(0)
                expect(nav.get_by_role('button', name='Agentes', exact=False)).to_have_count(0)
                expect(nav.get_by_role('button', name='Saúde', exact=False)).to_have_count(0)

                press(viewer, nav.get_by_role('button', name='Incidentes', exact=False))
                expect(viewer.get_by_role('heading', name='Fila de incidentes')).to_be_visible()
                expect(viewer.get_by_role('button', name='Registrar falso negativo')).to_have_count(0)
                opener = viewer.get_by_role('button', name='Excesso Alfa', exact=True)
                press(viewer, opener)
                expect(viewer.get_by_role('heading', name='Timeline auditável', exact=False)).to_be_visible()
                expect(viewer.get_by_role('heading', name='Ações do operador')).to_have_count(0)
                back = viewer.get_by_role('button', name='Voltar à fila', exact=False)
                expect(back).to_be_focused()
                screenshot(viewer, 'incidente-leitura-foco-voltar')
                viewer.keyboard.press('Enter')
                expect(opener).to_be_focused()
                viewer.close()

                configurator = page_for_role()
                login(configurator, origin, 'configurator')
                launcher = configurator.get_by_role('button', name='Criar cerca', exact=False)
                press(configurator, launcher)
                panel = configurator.get_by_role('region', name='Desenhar cerca eletrônica')
                close = panel.get_by_role('button', name='Fechar desenho de cerca')
                expect(close).to_be_focused()

                def point(lat, lon):
                    enter_text(configurator, panel.get_by_label('Latitude do ponto da cerca'), lat)
                    enter_text(configurator, panel.get_by_label('Longitude do ponto da cerca'), lon)

                def save_fence(name, geometry_type):
                    enter_text(configurator, panel.get_by_label('Nome da cerca'), name)
                    enter_text(configurator, panel.get_by_label('Operador responsável pela cerca'), 'Conta configurator')
                    with configurator.expect_response(lambda resp: (
                        resp.url.endswith('/api/geofences') and resp.request.method == 'POST'
                    )) as response:
                        press(configurator, panel.get_by_role('button', name='Salvar cerca', exact=True))
                    assert response.value.status == 201, response.value.text()
                    body = response.value.json()['geofence']
                    assert body['geometry']['type'] == geometry_type
                    expect(panel.get_by_role('status')).to_contain_text(f'Cerca “{name}” salva')
                    return body['public_id']

                point('-23.5505', '-46.6333')
                enter_text(configurator, panel.get_by_label('Raio do círculo em metros'), '350')
                press(configurator, panel.get_by_role('button', name='Definir círculo por coordenadas'))
                screenshot(configurator, 'cerca-circular-teclado')
                circle_id = save_fence('Círculo por teclado', 'Circle')

                vertex = panel.get_by_role('button', name='Adicionar vértice por coordenadas')
                for lat, lon in (('-23.5505','-46.6333'), ('-23.5490','-46.6333'), ('-23.5490','-46.6310')):
                    point(lat, lon)
                    press(configurator, vertex)
                press(configurator, panel.get_by_role('button', name='Concluir polígono'))
                screenshot(configurator, 'cerca-poligonal-teclado')
                polygon_id = save_fence('Polígono por teclado', 'Polygon')
                press(configurator, close)
                expect(launcher).to_be_focused()
                configurator.close()

                auditor = page_for_role()
                login(auditor, origin, 'auditor')
                db.sql(b"""
                    UPDATE monitoramento.integration_health
                       SET status='healthy',last_success_at=NOW(6)-INTERVAL 181 SECOND WHERE source_code='tracker';
                    UPDATE monitoramento.integration_health
                       SET status='healthy',last_success_at=NOW(6)-INTERVAL 75 SECOND WHERE source_code='dirijabem';
                """)
                press(auditor, auditor.get_by_role('button', name='Saúde', exact=False))
                expect(auditor.get_by_role('heading', name='Saúde e integrações')).to_be_visible()
                expect(auditor.get_by_role('region', name='Integrações monitoradas')).to_be_visible()
                tracker = auditor.get_by_role('article', name='Tracker: Indisponível')
                expect(tracker).to_contain_text('Última recepção')
                expect(tracker).to_contain_text('Tempo sem dados')
                expect(tracker).to_contain_text('A fonte está indisponível por falta de telemetria recente.')
                expect(auditor.get_by_role('article', name='Dirija Bem: Degradado')).to_be_visible()
                screenshot(auditor, 'saude-fontes-atrasadas')
                db.sql(b"UPDATE monitoramento.integration_health SET last_success_at=NOW(6);")
                press(auditor, auditor.get_by_role('button', name='Dashboard', exact=False))
                press(auditor, auditor.get_by_role('button', name='Saúde', exact=False))
                expect(auditor.get_by_role('article', name='Tracker: Saudável')).to_be_visible()
                expect(auditor.get_by_role('article', name='Dirija Bem: Saudável')).to_be_visible()
                screenshot(auditor, 'saude-perfil-auditor')
                auditor.close()

                with db.connect() as connection, connection.cursor() as cursor:
                    cursor.execute("""
                        SELECT f.public_id, f.tenant_id, v.geometry_type
                        FROM monitoramento.geofences f JOIN monitoramento.geofence_versions v ON v.geofence_id=f.id
                        WHERE f.public_id IN (%s,%s)
                    """, (circle_id, polygon_id))
                    assert set(cursor.fetchall()) == {(circle_id, 42, 'circle'), (polygon_id, 42, 'polygon')}
        finally:
            server.shutdown()
            thread.join(timeout=5)

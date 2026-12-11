"""Incidente → job → decisão → recibo, com o worker real e MariaDB descartável."""

from datetime import datetime
import json
import os
from pathlib import Path
from shutil import which
from threading import Event, Thread
from time import monotonic, sleep

import mysql.connector
import pytest

from scripts.run_local_recovery_drill import Database, PROJECT


SEED = """
INSERT INTO monitoramento.tenants(id,public_id,slug,name)
VALUES (42,UUID(),'ensaio','Ensaio'), (43,UUID(),'externa','Outra empresa');
INSERT INTO monitoramento.veiculos(id,public_id,placa)
VALUES (1,UUID(),'SIMT03'), (2,UUID(),'SIMDB03');
INSERT INTO monitoramento.veiculo_identidades(vehicle_id,fonte_codigo,tipo_identidade,valor_externo)
VALUES (1,'tracker','device_id','SIM3');
INSERT INTO monitoramento.motoristas(id,public_id) VALUES (2,UUID());
INSERT INTO monitoramento.motorista_identidades(driver_id,fonte_codigo,tipo_identidade,valor_externo)
VALUES (2,'dirijabem','user_id','303');
INSERT INTO monitoramento.veiculo_motorista_vinculos(vehicle_id,driver_id,fonte_codigo,valido_desde)
VALUES (2,2,'dirijabem','2020-01-01');
INSERT INTO monitoramento.tenant_source_bindings(tenant_id,source_code,external_type,external_value)
VALUES (42,'tracker','device_id','SIM3'), (42,'dirijabem','user_id','303');
INSERT INTO monitoramento.monitores(id,nome) VALUES (1,'Tracker regras'), (2,'Dirija fallback'), (3,'Outro tenant');
INSERT INTO monitoramento.monitor_targets(monitor_id,target_type,vehicle_id,driver_id,fonte_codigo)
VALUES (1,'vehicle',1,NULL,'tracker'), (2,'driver',NULL,2,'dirijabem'), (3,'vehicle',1,NULL,'tracker');
INSERT INTO monitoramento.agent_definitions(id,tenant_id,agent_key,display_name,monitor_id)
VALUES (1,42,'local','Agente local',1), (2,42,'fallback','Agente fallback',2),
       (3,43,'externa','Agente externo à empresa',3);
"""


def _read(db, sql, params=()):
    with db.connect() as conn, conn.cursor(dictionary=True) as cursor:
        cursor.execute(sql, params)
        return cursor.fetchall()


@pytest.fixture
def agent_db(tmp_path, monkeypatch):
    if not all(which(name) for name in ('mariadb-install-db', 'mariadbd', 'mariadb')):
        pytest.skip('binários MariaDB local indisponíveis')
    monkeypatch.chdir(PROJECT)
    monkeypatch.setenv('AITRACK_OPERATION_MODE', 'simulation')
    monkeypatch.setenv('AITRACK_TRACKER_MODE', 'simulation')
    monkeypatch.setenv('AITRACK_DIRIJABEM_MODE', 'simulation')
    monkeypatch.setenv('AITRACK_COOKIE_SECURE', 'false')
    db = Database(tmp_path / 'mariadb')
    with db.start():
        db.sql(b"""
            CREATE DATABASE tracker;
            CREATE TABLE tracker.veiculos (VEICOD INT PRIMARY KEY, VEIPLACA VARCHAR(20), VEI_DEVICE_ID VARCHAR(50));
            CREATE TABLE tracker.localizacao (FK_VEICOD INT, LOCLATLONG POINT, DATAHORA DATETIME, VELATU FLOAT);
            CREATE DATABASE dirijabem;
            CREATE TABLE dirijabem.usuario (CODUSU INT PRIMARY KEY, NOMUSU VARCHAR(100));
        """)
        db.sql(b'USE tracker;\n' + (PROJECT / 'migrations' / '003_create_eventos_table.sql').read_bytes())
        for number in range(10, 69):
            migration, = (PROJECT / 'migrations').glob(f'{number:03}_*.sql')
            db.sql(migration.read_bytes())
        db.sql(SEED.encode())
        connect = mysql.connector.connect

        def private_connect(**config):
            schema = config.get('database') or 'tracker'
            assert schema in {'tracker', 'dirijabem', 'monitoramento'}
            return connect(database=schema, user=db.user,
                           unix_socket=str(db.socket), use_pure=True, connection_timeout=3)

        monkeypatch.setattr(mysql.connector, 'connect', private_connect)
        from server.agent_autonomy import add_autonomy_policy
        from server.agent_config_db import activate_configuration, create_configuration

        for key, provider, model in (
            ('local', 'simulation-rules', 'rules-v1'), ('fallback', 'openai', 'disabled-in-test'),
            ('externa', 'simulation-rules', 'rules-v1'),
        ):
            config = create_configuration({
                'agent_key': key, 'objective': 'Analisar a telemetria recebida.',
                'instructions': 'Use apenas o incidente e as evidências autorizadas.',
                'provider_code': provider, 'model_code': model,
                'created_by': 'ensaio', 'change_reason': 'Configuração sintética',
                'decision_policy': {'temperature': 0},
                'limits': {'timeout_seconds': 5, 'max_context_events': 10, 'max_actions_per_run': 1},
            })
            add_autonomy_policy(config['id'], {
                'autonomy_level': 'execute', 'max_autonomous_risk': 'medium',
                'allowed_autonomous_actions': ['notify_operator'], 'execution_mode': 'simulation',
            }, 'ensaio', 'Registrar proposta simulada')
            activate_configuration(config['id'], 'ensaio', 'Ativar cenário de ensaio')
        yield db


def _publish(db, name, *, severity='medium', source='tracker'):
    from server.incident_correlator import correlate_episode

    event = {
        'episode_id': name, 'source_record_id': name,
        'type': 'speeding', 'severity': severity, 'source': source,
        'timestamp': datetime.now(), 'lat': -23.55, 'lon': -46.63,
    }
    event.update({'device_id': 'SIM3'} if source == 'tracker' else {'codusu': 303, 'placa': 'SIMDB03'})
    with db.connect() as conn, conn.cursor(dictionary=True) as cursor:
        result = correlate_episode(cursor, event)
        conn.commit()
        return result


def _wait_for_completed(db, count):
    deadline = monotonic() + 10
    while monotonic() < deadline:
        rows = _read(db, "SELECT * FROM monitoramento.agent_analysis_jobs WHERE status='completed' ORDER BY id")
        if len(rows) == count:
            return rows
        sleep(0.05)
    pytest.fail('Worker não completou os jobs submetidos')


def _show_receipt_in_browser(app, assets, screenshot, incident_id):
    from playwright.sync_api import expect, sync_playwright
    from werkzeug.middleware.shared_data import SharedDataMiddleware
    from werkzeug.serving import make_server

    static = SharedDataMiddleware(app, {'/': str(assets)})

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
                page = browser.new_page(viewport={'width': 1600, 'height': 950})
                page.route('**/*', lambda route: (
                    route.continue_() if route.request.url.startswith(origin + '/') else route.abort()
                ))
                page.goto(origin)
                page.get_by_label('E-mail').fill('operador@ensaio.invalid')
                page.get_by_label('Senha', exact=True).fill('SenhaEnsaio123')
                page.get_by_role('button', name='Entrar', exact=True).click()
                with page.expect_response(lambda res: '/api/agent-runs?' in res.url) as ledger:
                    page.get_by_role('button', name='Execuções IA').click()
                assert ledger.value.status == 200
                page.get_by_text(f'event · tentativa 1 · incident:{incident_id}', exact=True).click()
                receipt = page.get_by_role('region', name='Recibos simulados')
                expect(receipt).to_contain_text('notify_operator')
                if screenshot:
                    screenshot.parent.mkdir(parents=True, exist_ok=True)
                    page.screenshot(path=screenshot)
        finally:
            server.shutdown()
            thread.join(timeout=5)


def test_worker_dispatches_only_matching_agents_and_persists_one_receipt(agent_db, monkeypatch):
    from server.agent_analysis_worker import run_agent_analysis
    from server.auth_service import create_user
    from server.api import app
    from server.geofence_assignment_db import assign_target
    from server.geofence_db import create_geofence
    from server.geofence_geometry import normalize_geometry
    from server.incident_correlator import correlate_geofence_event

    create_user('operador@ensaio.invalid', 'Operador de ensaio', 'SenhaEnsaio123',
                'ensaio', 'platform_admin')
    create_user('externa@ensaio.invalid', 'Operador externo', 'SenhaEnsaio123',
                'externa', 'platform_admin')
    first = _publish(agent_db, 'tracker-medium')
    repeated = _publish(agent_db, 'tracker-medium')
    assert repeated['incident_id'] == first['incident_id']
    assert not repeated['evidence_added']
    fence = create_geofence({
        'nome': 'Cerca sintética', 'regra': 'allowed', 'status': 'active',
        'actor_id': 'ensaio', 'change_reason': 'Cerca do ensaio',
    }, normalize_geometry({
        'type': 'Circle', 'center': [-46.63, -23.55], 'radius_meters': 300,
    }), tenant_id=42)
    assignment = assign_target(fence['public_id'], {
        'target_type': 'vehicle', 'target_id': 1, 'actor_id': 'ensaio',
    })
    geometry = _read(agent_db, 'SELECT id FROM monitoramento.geofence_versions WHERE geofence_id=%s',
                     (fence['id'],))[0]
    with agent_db.connect() as conn, conn.cursor(dictionary=True) as cursor:
        critical = correlate_geofence_event(cursor, {
            'geofence_id': fence['id'], 'geometry_version_id': geometry['id'],
            'assignment_id': assignment['id'], 'public_id': 'tracker-critical',
            'vehicle_id': 1, 'source': 'tracker', 'event_type': 'geofence_exit',
            'crossing_direction': 'inside_to_outside', 'rule_applied': 'allowed',
            'observed_at': datetime.now(), 'violation_episode_id': 'tracker-critical',
        })
        conn.commit()
    fallback = _publish(agent_db, 'dirijabem-medium', source='dirijabem')
    jobs = _read(agent_db, "SELECT agent_id,incident_id FROM monitoramento.agent_analysis_jobs ORDER BY id")
    assert [(j['agent_id'], j['incident_id']) for j in jobs] == [
        (1, first['incident_id']), (1, critical['incident_id']), (2, fallback['incident_id']),
    ]
    # O launcher normal usa este mesmo loop. Uma chamada externa indicaria regressão.
    def no_external_provider(*_, **__):
        pytest.fail('SDK externo não pode ser usado em simulação')

    monkeypatch.setattr('server.agent_analysis_worker.create_provider', no_external_provider)
    stop = Event()
    thread = Thread(target=run_agent_analysis, args=(stop,), kwargs={'poll_seconds': 0.05}, daemon=True)
    thread.start()
    try:
        completed = _wait_for_completed(agent_db, 3)
    finally:
        stop.set()
        thread.join(timeout=5)
    assert not thread.is_alive()
    assert all(j['attempt_count'] == 1 for j in completed)
    assert len({j['run_id'] for j in completed}) == 3

    with app.test_client() as client:
        assert client.post('/api/auth/login', json={
            'email': 'operador@ensaio.invalid', 'password': 'SenhaEnsaio123',
        }).status_code == 200
        response = client.get('/api/agent-runs')
        assert response.status_code == 200
        runs = {r['incident_id']: r for r in response.get_json()['runs']}
        medium_decision = runs[first['incident_id']]['decision']
        assert medium_decision['evidence'][0]['source_code'] == 'tracker'
        assert medium_decision['simulated_actions'][0]['action_type'] == 'notify_operator'
        assert medium_decision['authorization']['actions'][0]['disposition'] == 'simulated'
        critical_decision = runs[critical['incident_id']]['decision']
        assert critical_decision['authorization']['human_review_required']
        assert critical_decision['authorization']['actions'][0]['disposition'] == 'approval_required'
        assert critical_decision['simulated_actions'] == []
        fallback_run = runs[fallback['incident_id']]
        assert fallback_run['output']['fallback_reason'] == 'PROVIDER_DISABLED_IN_SIMULATION'
        assert fallback_run['decision']['authorization']['human_review_required']
        assert fallback_run['decision']['simulated_actions'] == []
        assert client.post('/api/auth/login', json={
            'email': 'externa@ensaio.invalid', 'password': 'SenhaEnsaio123',
        }).status_code == 200
        assert client.get('/api/agent-runs').get_json()['count'] == 0

    assert _read(agent_db, 'SELECT COUNT(*) AS n FROM monitoramento.agent_simulated_actions') == [{'n': 1}]
    assert _read(agent_db, 'SELECT COUNT(*) AS n FROM monitoramento.action_queue') == [{'n': 0}]
    if assets := os.getenv('AITRACK_AGENT_DRILL_FRONTEND_DIST'):
        screenshot = os.getenv('AITRACK_AGENT_DRILL_SCREENSHOT')
        _show_receipt_in_browser(app, Path(assets), Path(screenshot) if screenshot else None,
                                 first['incident_id'])


def test_worker_defers_pause_cancels_takeover_and_reclaims_expired_lease(agent_db, monkeypatch):
    from server.agent_analysis_worker import AgentAnalysisWorker, simulation_provider
    from server.agent_control_db import transition_control
    from server.agent_run_db import create_run

    paused_id = _publish(agent_db, 'pause-before')['incident_id']

    def control(incident_id, command, version):
        return transition_control(incident_id, command, {
            'expected_version': version, 'actor_id': 'operador-sim',
            'actor_name': 'Operador de ensaio', 'reason': 'Validação operacional',
            'idempotency_key': f'{incident_id}:{command}',
        })

    control(paused_id, 'pause', 1)
    worker = AgentAnalysisWorker('isolated', provider_factory=simulation_provider, automatic_only=True)
    assert worker.process_one()['status'] == 'deferred'
    assert _read(agent_db, 'SELECT status,attempt_count FROM monitoramento.agent_analysis_jobs') == [
        {'status': 'pending', 'attempt_count': 0},
    ]
    control(paused_id, 'resume', 2)
    agent_db.sql(b"UPDATE monitoramento.agent_analysis_jobs SET available_at=NOW(6)")
    assert worker.process_one()['status'] == 'completed'

    takeover_id = _publish(agent_db, 'takeover-during')['incident_id']

    class TakeoverWhileDeciding:
        def generate_decision(self, request):
            assert request.input['incident_id'] == takeover_id
            control(takeover_id, 'takeover', 1)
            return simulation_provider({'provider_code': 'simulation-rules'}).generate_decision(request)

    takeover_worker = AgentAnalysisWorker(
        'override', provider_factory=lambda _: TakeoverWhileDeciding(), automatic_only=True,
    )
    assert takeover_worker.process_one()['status'] == 'cancelled'
    cancelled = _read(agent_db, 'SELECT status,output_json FROM monitoramento.agent_runs WHERE incident_id=%s',
                      (takeover_id,))[0]
    assert cancelled['status'] == 'cancelled'
    assert json.loads(cancelled['output_json'])['cancelled_reason'] == 'INCIDENT_OR_CONFIGURATION_NOT_ELIGIBLE'
    assert _read(agent_db, """SELECT COUNT(*) AS n FROM monitoramento.agent_run_decisions d
        JOIN monitoramento.agent_runs r ON r.id=d.run_id WHERE r.incident_id=%s""", (takeover_id,)) == [{'n': 0}]

    lease_id = _publish(agent_db, 'expired-lease')['incident_id']
    abandoned = worker.repository.claim('worker-interrompido', automatic_only=True)
    assert abandoned['incident_id'] == lease_id
    abandoned_run = create_run('local', {
        'incident_id': lease_id, 'vehicle_id': 1, 'trigger_type': 'event',
        'idempotency_key': f"{abandoned['idempotency_key']}:attempt:1",
        'correlation_id': abandoned['correlation_id'], 'input': {}, 'context': {},
    })
    agent_db.sql(b"""UPDATE monitoramento.agent_analysis_jobs
        SET lease_expires_at=NOW(6)-INTERVAL 1 SECOND WHERE claimed_by='worker-interrompido'""")
    assert worker.process_one()['status'] == 'completed'
    assert worker.process_one() is None
    assert _read(agent_db, 'SELECT status,error_code FROM monitoramento.agent_runs WHERE id=%s',
                 (abandoned_run['id'],)) == [{'status': 'cancelled', 'error_code': 'LEASE_EXPIRED'}]
    assert _read(agent_db, 'SELECT attempt_count FROM monitoramento.agent_analysis_jobs WHERE incident_id=%s',
                 (lease_id,)) == [{'attempt_count': 2}]
    assert _read(agent_db, 'SELECT COUNT(*) AS n FROM monitoramento.agent_simulated_actions') == [{'n': 2}]

    monkeypatch.setenv('AITRACK_OPERATION_MODE', 'production')
    _publish(agent_db, 'outside-simulation')
    assert worker.process_one() is None
    assert _read(agent_db, 'SELECT COUNT(*) AS n FROM monitoramento.agent_analysis_jobs') == [{'n': 3}]

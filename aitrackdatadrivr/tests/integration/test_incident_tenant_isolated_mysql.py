"""Regressão da migration 064 em MariaDB descartável, sem acesso ao banco compartilhado."""

from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta
from shutil import which

import mysql.connector
import pytest

from scripts.run_local_recovery_drill import Database, PROJECT
from server import (
    behavioral_engine, geofence_assignment_db, geofence_db, geofence_engine,
    geofence_incident_worker,
)
from server.geofence_geometry import normalize_geometry
from server.incident_correlator import correlate_episode


NOW = datetime(2026, 12, 10, 12)
INSIDE = (-46.6333, -23.5505)
OUTSIDE = (-46.6200, -23.5505)


@pytest.fixture(scope='module')
def isolated_db(tmp_path_factory):
    if not all(which(name) for name in ('mariadb-install-db', 'mariadbd', 'mariadb')):
        pytest.skip('binários MariaDB local indisponíveis')
    db = Database(tmp_path_factory.mktemp('incidents') / 'mariadb')
    with db.start():
        db.sql(b"""
            CREATE DATABASE tracker;
            CREATE TABLE tracker.veiculos (VEICOD INT NOT NULL PRIMARY KEY);
            INSERT INTO tracker.veiculos VALUES (1), (2);
        """)
        for number in (3, 6, *range(10, 66), 69, 70):
            migration, = (PROJECT / 'migrations').glob(f'{number:03}_*.sql')
            prefix = b'USE tracker;\n' if number == 3 else b''
            db.sql(prefix + migration.read_bytes())
        db.sql(b"""
            INSERT INTO monitoramento.tenants(id,public_id,slug,name)
            VALUES (42,UUID(),'ensaio-a','Ensaio A'), (43,UUID(),'ensaio-b','Ensaio B');
            INSERT INTO monitoramento.veiculos(id,public_id,placa)
            VALUES (1,UUID(),'SIMA01'), (2,UUID(),'SIMA02');
            INSERT INTO monitoramento.veiculo_identidades
                (vehicle_id,fonte_codigo,tipo_identidade,valor_externo)
            VALUES (1,'tracker','device_id','SIM-A01'), (1,'tracker','vehicle_id','1'),
                   (2,'tracker','device_id','SIM-A02');
            INSERT INTO monitoramento.motoristas(id,public_id) VALUES (1,UUID());
            INSERT INTO monitoramento.motorista_identidades
                (driver_id,fonte_codigo,tipo_identidade,valor_externo)
            VALUES (1,'dirijabem','user_id','100');
            INSERT INTO monitoramento.veiculo_motorista_vinculos
                (vehicle_id,driver_id,fonte_codigo,valido_desde)
            VALUES (1,1,'dirijabem','2020-01-01');
            INSERT INTO monitoramento.tenant_source_bindings
                (tenant_id,source_code,external_type,external_value)
            VALUES (42,'tracker','device_id','SIM-A01'), (42,'dirijabem','user_id','100');
        """)
        yield db


def test_tracker_persists_and_fuses_only_with_the_resolved_tenant(isolated_db, monkeypatch):
    db = isolated_db
    monkeypatch.setattr(behavioral_engine, 'database_config', lambda: {
        'database': 'tracker', 'unix_socket': str(db.socket), 'user': db.user,
        'use_pure': True, 'connection_timeout': 2,
    })
    event = {
        'episode_id': 'behavior-1', 'source': 'tracker', 'device_id': 'SIM-A01',
        'timestamp': NOW.isoformat(), 'type': 'speeding', 'severity': 'medium',
        'tenant_id': 43,
    }
    unbound_event = {**event, 'episode_id': 'no-binding', 'device_id': 'SIM-A02'}
    behavioral_engine.save_event_to_db(event, 1, 90)
    behavioral_engine.save_event_to_db(unbound_event, 2, 85)
    assert unbound_event['_incident_id'] is None

    with db.connect() as conn, conn.cursor(dictionary=True) as cursor:
        cursor.execute('SELECT COUNT(*) AS n FROM tracker.eventos')
        assert cursor.fetchone()['n'] == 2
        cursor.execute('SELECT COUNT(*) AS n FROM tracker.behavioral_scores')
        assert cursor.fetchone()['n'] == 2
        replay = correlate_episode(cursor, event, tracker_event_id=event['_persisted_event_id'])
        assert replay['incident_id'] == event['_incident_id']
        assert not replay['evidence_added']
        dirijabem = {
            'episode_id': 'dirija-1', 'correlation_group': 'behavior-1',
            'source_record_id': 'dirija-evidence-1', 'source': 'dirijabem', 'codusu': 100,
            'timestamp': NOW, 'type': 'speeding', 'severity': 'high',
        }
        assert correlate_episode(cursor, dirijabem)['incident_id'] == event['_incident_id']
        cursor.execute("""UPDATE monitoramento.tenant_source_bindings SET tenant_id=43
                          WHERE source_code='dirijabem' AND external_value='100'""")
        assert correlate_episode(cursor, {**dirijabem, 'source_record_id': 'other-tenant'}) == {
            'status': 'ignored', 'reason': 'incident_tenant_mismatch',
        }
        cursor.execute("""SELECT tenant_id, primary_source, event_count
                            FROM monitoramento.incidents WHERE id=%s""", (event['_incident_id'],))
        assert cursor.fetchone() == {'tenant_id': 42, 'primary_source': 'fused', 'event_count': 2}
        cursor.execute("""SELECT COUNT(*) AS n FROM monitoramento.incident_timeline
                           WHERE incident_id=%s""", (event['_incident_id'],))
        assert cursor.fetchone()['n'] == 2
        conn.rollback()


def test_geofence_on_both_sources_and_retry_uses_persisted_fence_owner(isolated_db, monkeypatch):
    db = isolated_db
    for module in (geofence_db, geofence_assignment_db, geofence_engine, geofence_incident_worker):
        monkeypatch.setattr(module, 'get_connection', db.connect)
    monkeypatch.setattr(geofence_engine, 'CONFIRMATION_SAMPLES', 2)
    geofence_engine.clear_assignment_cache()
    fence = geofence_db.create_geofence({
        'nome': 'Cerca sintética', 'regra': 'allowed', 'status': 'active',
        'actor_id': 'ensaio', 'change_reason': 'Teste da migration 064',
    }, normalize_geometry({
        'type': 'Circle', 'center': list(INSIDE), 'radius_meters': 300,
    }), tenant_id=42)
    geofence_assignment_db.assign_target(fence['public_id'], {
        'target_type': 'vehicle', 'target_id': 1, 'actor_id': 'ensaio',
        'notify_on_entry': True,
    })

    def tracker(position, second):
        at = NOW + timedelta(seconds=second)
        return geofence_engine.evaluate_tracker_position(
            'SIM-A01', 1, *position, at, received_at=at, external_position_id=f't:{second}',
        )

    def dirijabem(position, second):
        at = NOW + timedelta(seconds=second)
        return geofence_engine.evaluate_dirijabem_position(
            100, *position, at, plate='SIMA01', received_at=at, external_position_id=f'd:{second}',
        )

    def reproduce_old_error(*_):
        raise mysql.connector.Error(errno=1364, msg="Field 'tenant_id' doesn't have a default value")

    assert tracker(INSIDE, 0) == []
    assert tracker(OUTSIDE, 1) == []
    with monkeypatch.context() as patch:
        patch.setattr(geofence_engine, 'correlate_geofence_event', reproduce_old_error)
        pending, = tracker(OUTSIDE, 2)
    assert pending['incident_id'] is None
    with ThreadPoolExecutor(max_workers=2) as workers:
        jobs = [workers.submit(geofence_incident_worker.process_pending_once) for _ in range(2)]
        assert sorted(job.result(timeout=10) for job in jobs) == [0, 1]
    assert geofence_incident_worker.process_pending_once() == 0

    assert tracker(INSIDE, 3) == []
    recovery, = tracker(INSIDE, 4)
    assert recovery['incident_id'] is not None
    assert dirijabem(OUTSIDE, 5) == []
    exit_event, = dirijabem(OUTSIDE, 6)
    assert exit_event['incident_id'] != recovery['incident_id']
    assert dirijabem(OUTSIDE, 6) == []

    with db.connect() as conn, conn.cursor(dictionary=True) as cursor:
        cursor.execute("""
            SELECT e.source_code, e.correlation_status, i.tenant_id, i.event_count
              FROM monitoramento.geofence_events e
              JOIN monitoramento.incidents i ON i.id=e.incident_id
             WHERE e.geofence_id=%s ORDER BY e.id
        """, (fence['id'],))
        assert [
            (r['source_code'], r['correlation_status'], r['tenant_id'], r['event_count'])
            for r in cursor.fetchall()
        ] == [
            ('tracker', 'correlated', 42, 2),
            ('tracker', 'correlated', 42, 2),
            ('dirijabem', 'correlated', 42, 1),
        ]
    geofence_engine.clear_assignment_cache()

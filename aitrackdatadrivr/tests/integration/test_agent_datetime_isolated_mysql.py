"""Persiste horários de evidência vindos de modelos externos em MariaDB real."""
from datetime import datetime
from test_r7_operational_rehearsal import r7
from server.agent_decision_schema import SCHEMA_VERSION


def test_external_decision_with_offset_is_persisted_without_changing_original_json(r7):
    db, _, _ = r7
    from server.agent_config_db import create_configuration, activate_configuration
    from server.agent_autonomy import add_autonomy_policy
    from server.agent_run_db import create_run, finish_run
    with db.connect() as conn, conn.cursor() as cursor:
        cursor.execute("INSERT INTO monitoramento.monitores(id,tenant_id,nome) VALUES(707,42,'Horários das evidências')")
        cursor.execute("INSERT INTO monitoramento.agent_definitions(tenant_id,agent_key,display_name,monitor_id) VALUES(42,'datetime-test','Horários',707)")
        conn.commit()
    config = create_configuration({
        'agent_key': 'datetime-test', 'objective': 'Validar evidências de telemetria.',
        'instructions': 'Avalie apenas os dados persistidos e seus horários.',
        'provider_code': 'deepseek', 'model_code': 'deepseek-flash',
        'decision_policy': {'temperature': 0},
        'limits': {'timeout_seconds': 20, 'max_context_events': 10, 'max_actions_per_run': 1},
        'created_by': 'teste', 'change_reason': 'Regressão de evidências ISO com fuso',
    })
    add_autonomy_policy(config['id'], {'autonomy_level': 'recommend', 'execution_mode': 'simulation',
        'max_autonomous_risk': 'none', 'allowed_autonomous_actions': []}, 'teste', 'Análise sem envio')
    activate_configuration(config['id'], 'teste', 'Regressão de horários')
    run = create_run('datetime-test', {'trigger_type': 'manual', 'input': {'severity': 'medium'},
        'context': {'synthetic': True}, 'idempotency_key': 'datetime-offset', 'correlation_id': 'datetime-offset'})
    value = {
        'schema_version': SCHEMA_VERSION, 'classification': 'attention', 'confidence': 0.8,
        'summary': 'Posição persistida requer acompanhamento.',
        'risk': {'level': 'medium', 'score': 50, 'rationale': 'Teste de evidência de telemetria.'},
        'evidence': [{'source': 'tracker', 'type': 'position', 'ref': 'position:1',
                      'summary': 'Posição sintética do teste de integração.',
                      'observed_at': '2026-12-16T15:00:00-03:00'}],
        'proposed_actions': [], 'human_review': {'required': False, 'reason': 'Acompanhamento do teste.'},
    }
    saved = finish_run(run['public_id'], {'status': 'succeeded', 'expected_version': run['version'], 'decision': value})
    assert saved['status'] == 'succeeded'
    with db.connect() as conn, conn.cursor(dictionary=True) as cursor:
        cursor.execute('SELECT e.observed_at,d.decision_json FROM monitoramento.agent_decision_evidence e '
            'JOIN monitoramento.agent_run_decisions d ON d.id=e.decision_id WHERE d.run_id=%s', (saved['id'],))
        row = cursor.fetchone()
    assert row['observed_at'] == datetime(2026, 12, 16, 18, 0)
    assert '2026-12-16T15:00:00-03:00' in row['decision_json']

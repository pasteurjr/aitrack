"""Enfileira uma análise simulada na mesma transação do incidente."""

from .runtime_environment import build_runtime_environment


SEVERITY_PRIORITY = {'critical': 100, 'high': 80, 'medium': 50, 'low': 20}
AUTOMATIC_JOB_SUFFIX = ':auto-simulation'
LOCAL_PROVIDER = 'simulation-rules'
LOCAL_MODEL = 'rules-v1'


def simulation_enabled():
    return build_runtime_environment()['mode'] == 'simulation'


def enqueue_incident_analysis(cursor, incident_id, source, severity, observed_at, driver_id=None):
    if not simulation_enabled():
        return
    # O alvo e a empresa vêm do cadastro. A chave única por agente impede
    # reaproveitar a mesma abertura de incidente como um novo disparo.
    cursor.execute("""
        INSERT INTO monitoramento.agent_analysis_jobs
            (public_id, agent_id, incident_id, priority, idempotency_key, correlation_id)
        SELECT UUID(), a.id, i.id, %s, %s, CONCAT('incident:', i.id)
          FROM monitoramento.incidents i
          JOIN monitoramento.tenants tenant ON tenant.id=i.tenant_id AND tenant.status='active'
          JOIN monitoramento.agent_definitions a
            ON a.tenant_id=i.tenant_id AND a.lifecycle_status='active'
          JOIN monitoramento.monitores m ON m.id=a.monitor_id AND m.ativo=TRUE
          JOIN monitoramento.agent_config_versions v ON v.agent_id=a.id AND v.status='active'
          JOIN monitoramento.agent_autonomy_policies p
            ON p.config_version_id=v.id AND p.execution_mode='simulation'
         WHERE i.id=%s AND i.status='new'
           AND EXISTS (
               SELECT 1 FROM monitoramento.monitor_targets t
                WHERE t.monitor_id=m.id AND t.ativo=TRUE AND t.fonte_codigo=%s
                  AND (t.vehicle_id=i.vehicle_id OR (t.driver_id=%s AND EXISTS (
                      SELECT 1 FROM monitoramento.veiculo_motorista_vinculos l
                       WHERE l.vehicle_id=i.vehicle_id AND l.driver_id=t.driver_id
                         AND l.fonte_codigo=t.fonte_codigo AND l.valido_desde<=%s
                         AND (l.valido_ate IS NULL OR l.valido_ate>=%s)
                  )))
           )
        ON DUPLICATE KEY UPDATE idempotency_key=VALUES(idempotency_key)
    """, (
        SEVERITY_PRIORITY[severity], f'incident:{incident_id}{AUTOMATIC_JOB_SUFFIX}',
        incident_id, source, driver_id, observed_at, observed_at,
    ))

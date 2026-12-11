-- Raízes sem proprietário inequívoco ficam fora do escopo de sessões.
ALTER TABLE monitoramento.monitores
  ADD COLUMN IF NOT EXISTS tenant_id BIGINT UNSIGNED NULL,
  ADD INDEX IF NOT EXISTS idx_monitor_tenant (tenant_id,id);
ALTER TABLE monitoramento.monitoring_groups
  ADD COLUMN IF NOT EXISTS tenant_id BIGINT UNSIGNED NULL,
  ADD INDEX IF NOT EXISTS idx_group_tenant (tenant_id,id);

UPDATE monitoramento.monitores m
JOIN monitoramento.agent_definitions a ON a.monitor_id=m.id
SET m.tenant_id=a.tenant_id WHERE m.tenant_id IS NULL;

UPDATE monitoramento.monitoring_groups g
JOIN (
  SELECT a.group_id, MIN(f.tenant_id) AS tenant_id
    FROM monitoramento.geofence_assignments a JOIN monitoramento.geofences f ON f.id=a.geofence_id
   WHERE a.group_id IS NOT NULL
   GROUP BY a.group_id HAVING COUNT(DISTINCT f.tenant_id)=1
) owners ON owners.group_id=g.id
SET g.tenant_id=owners.tenant_id WHERE g.tenant_id IS NULL;

SET @sole_tenant=(SELECT MIN(id) FROM monitoramento.tenants HAVING COUNT(*)=1);
UPDATE monitoramento.monitores SET tenant_id=@sole_tenant WHERE tenant_id IS NULL AND @sole_tenant IS NOT NULL;
UPDATE monitoramento.monitoring_groups SET tenant_id=@sole_tenant WHERE tenant_id IS NULL AND @sole_tenant IS NOT NULL;

ALTER TABLE monitoramento.report_definitions
  DROP INDEX IF EXISTS uq_report_definition,
  ADD UNIQUE INDEX IF NOT EXISTS uq_report_definition_tenant (tenant_id,report_key,version_no);

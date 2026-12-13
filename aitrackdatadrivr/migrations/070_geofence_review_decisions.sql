-- Decisão final por evidência, com versão para concorrência entre humano e agente.
ALTER TABLE monitoramento.geofence_crossing_reviews
  ADD COLUMN IF NOT EXISTS rule_applied ENUM('allowed','forbidden') NULL,
  ADD COLUMN IF NOT EXISTS status ENUM('pending','confirmed','discarded') NOT NULL DEFAULT 'pending',
  ADD COLUMN IF NOT EXISTS version INT UNSIGNED NOT NULL DEFAULT 1,
  ADD COLUMN IF NOT EXISTS decision_reason VARCHAR(1000) NULL,
  ADD COLUMN IF NOT EXISTS decided_by VARCHAR(100) NULL,
  ADD COLUMN IF NOT EXISTS decided_name VARCHAR(150) NULL,
  ADD COLUMN IF NOT EXISTS decided_type ENUM('human','agent') NULL,
  ADD COLUMN IF NOT EXISTS decided_at DATETIME(6) NULL,
  ADD COLUMN IF NOT EXISTS incident_id BIGINT UNSIGNED NULL,
  ADD COLUMN IF NOT EXISTS agent_run_id BIGINT UNSIGNED NULL,
  ADD COLUMN IF NOT EXISTS decision_key VARCHAR(150) NULL,
  ADD INDEX IF NOT EXISTS idx_review_status (status,id);

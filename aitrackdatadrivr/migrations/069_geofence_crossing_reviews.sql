-- Guarda a hora da amostra e a velocidade para comparar segmentos da mesma fonte.
ALTER TABLE monitoramento.geofence_target_states
  ADD COLUMN IF NOT EXISTS last_telemetry_at DATETIME(6) NULL,
  ADD COLUMN IF NOT EXISTS last_speed_kmh DECIMAL(6,2) NULL,
  ADD COLUMN IF NOT EXISTS last_geometry_version_id BIGINT UNSIGNED NULL;

-- Evidências para revisão humana, separadas de violações confirmadas.
CREATE TABLE IF NOT EXISTS monitoramento.geofence_crossing_reviews (
  id BIGINT UNSIGNED NOT NULL AUTO_INCREMENT,
  state_id BIGINT UNSIGNED NOT NULL,
  geometry_version_id BIGINT UNSIGNED NOT NULL,
  source_code ENUM('tracker','dirijabem') NOT NULL,
  reason ENUM('inconsistent_movement','unconfirmed_crossing') NOT NULL,
  observed_at DATETIME(6) NOT NULL,
  received_at DATETIME(6) NOT NULL,
  latitude DECIMAL(10,7) NOT NULL,
  longitude DECIMAL(10,7) NOT NULL,
  signed_distance_m DECIMAL(12,3) NOT NULL,
  PRIMARY KEY (id),
  UNIQUE KEY uq_geofence_review_observation (state_id,geometry_version_id,source_code,observed_at),
  KEY idx_geofence_review_latest (state_id,source_code,id),
  CONSTRAINT fk_geofence_review_state FOREIGN KEY (state_id)
    REFERENCES monitoramento.geofence_target_states(id) ON DELETE CASCADE,
  CONSTRAINT fk_geofence_review_geometry FOREIGN KEY (geometry_version_id)
    REFERENCES monitoramento.geofence_versions(id) ON DELETE RESTRICT
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

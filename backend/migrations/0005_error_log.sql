-- Error log for ingest runs: a tiny key/value settings table (the log on/off switch) and a source + time on each logged error.
CREATE TABLE IF NOT EXISTS app_settings (k VARCHAR(60) NOT NULL PRIMARY KEY, v VARCHAR(500) NOT NULL DEFAULT '') ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;
ALTER TABLE content_rejects ADD COLUMN source VARCHAR(20) NOT NULL DEFAULT 'row', ADD COLUMN created_at DATETIME NULL;
INSERT INTO app_settings (k, v) VALUES ('error_log_enabled', '1') ON DUPLICATE KEY UPDATE v = v;

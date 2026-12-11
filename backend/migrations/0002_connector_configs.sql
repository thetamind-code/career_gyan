-- API connector settings (Apify, Meta Graph API). One row per connector. Secrets are stored encrypted (Fernet).
CREATE TABLE connector_configs (
  kind VARCHAR(20) NOT NULL PRIMARY KEY,                 -- apify / meta_api
  enabled TINYINT(1) NOT NULL DEFAULT 0,
  config JSON NULL,                                      -- non-secret settings
  secret_enc TEXT NULL,                                  -- API token / access token, encrypted
  secret_hint VARCHAR(20) NULL,                          -- last 4 characters, for display
  last_test_at DATETIME NULL,
  last_test_ok TINYINT(1) NULL,
  last_test_msg VARCHAR(1000) NULL,
  last_test_detail JSON NULL,
  last_run_at DATETIME NULL,
  last_batch_id INT NULL,
  updated_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

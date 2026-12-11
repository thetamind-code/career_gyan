-- Instaveda schema, MySQL 8 (utf8mb4). Applied once by `python -m app.migrate`; add new changes as 0002_*.sql, 0003_*.sql ...
CREATE TABLE admin_users (
  id INT AUTO_INCREMENT PRIMARY KEY,
  email VARCHAR(190) NOT NULL,
  name VARCHAR(120) NOT NULL DEFAULT '',
  password_hash VARCHAR(300) NOT NULL,
  created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
  UNIQUE KEY uq_admin_email (email)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

CREATE TABLE ingest_batches (
  id INT AUTO_INCREMENT PRIMARY KEY,
  source VARCHAR(30) NOT NULL DEFAULT 'file',            -- file / apify / meta_api / youtube_api
  filename VARCHAR(255) NOT NULL DEFAULT '',
  dataset_type VARCHAR(30) NOT NULL DEFAULT 'viral_discovery',
  data_collected_at DATETIME NULL,
  rows_total INT NOT NULL DEFAULT 0,
  rows_loaded INT NOT NULL DEFAULT 0,
  rows_rejected INT NOT NULL DEFAULT 0,
  rows_duplicate INT NOT NULL DEFAULT 0,
  status VARCHAR(20) NOT NULL DEFAULT 'queued',          -- queued / running / done / failed
  message TEXT NOT NULL,
  stats JSON NULL,                                       -- per-platform counts, duration
  created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

CREATE TABLE brand_entities (
  id INT AUTO_INCREMENT PRIMARY KEY,
  name VARCHAR(150) NOT NULL,
  UNIQUE KEY uq_brand_name (name)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

CREATE TABLE accounts (
  id INT AUTO_INCREMENT PRIMARY KEY,
  platform VARCHAR(20) NOT NULL,
  creator VARCHAR(190) NOT NULL,
  entity_id INT NULL,
  followers BIGINT NULL,
  following BIGINT NULL,
  posts_count BIGINT NULL,
  bio TEXT NOT NULL,
  is_verified TINYINT(1) NOT NULL DEFAULT 0,
  account_type VARCHAR(30) NOT NULL DEFAULT 'other',
  home_country VARCHAR(60) NOT NULL DEFAULT '',
  is_tracked TINYINT(1) NOT NULL DEFAULT 0,
  is_own TINYINT(1) NOT NULL DEFAULT 0,
  added_on DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
  updated_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
  UNIQUE KEY uq_account (platform, creator),
  KEY ix_acc_entity (entity_id),
  CONSTRAINT fk_acc_entity FOREIGN KEY (entity_id) REFERENCES brand_entities (id) ON DELETE SET NULL
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

CREATE TABLE account_snapshots (
  id INT AUTO_INCREMENT PRIMARY KEY,
  account_id INT NOT NULL,
  captured_at DATETIME NOT NULL,
  followers BIGINT NULL,
  posts_count BIGINT NULL,
  UNIQUE KEY uq_acc_snap (account_id, captured_at),
  CONSTRAINT fk_snap_acc FOREIGN KEY (account_id) REFERENCES accounts (id) ON DELETE CASCADE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

CREATE TABLE contents (
  id BIGINT AUTO_INCREMENT PRIMARY KEY,
  platform VARCHAR(20) NOT NULL,
  external_id VARCHAR(100) NOT NULL,
  content_type VARCHAR(20) NOT NULL DEFAULT 'reel',
  is_short_form TINYINT(1) NOT NULL DEFAULT 1,
  content_url VARCHAR(500) NOT NULL,
  account_id INT NULL,
  title VARCHAR(500) NULL,
  caption TEXT NOT NULL,
  published_date DATETIME NOT NULL,
  views BIGINT NOT NULL DEFAULT 0,
  likes BIGINT NULL,
  likes_basis VARCHAR(15) NOT NULL DEFAULT 'likes',      -- likes | reactions
  likes_hidden TINYINT(1) NOT NULL DEFAULT 0,
  comments BIGINT NULL,
  shares BIGINT NULL,
  saves BIGINT NULL,
  country_topic VARCHAR(80) NULL,
  content_category VARCHAR(80) NULL,
  language VARCHAR(40) NULL,
  data_collected_at DATETIME NOT NULL,
  first_seen_date DATETIME NOT NULL,                     -- set once, never changed
  last_updated_date DATETIME NOT NULL,
  dataset_type VARCHAR(30) NOT NULL DEFAULT 'viral_discovery',
  source VARCHAR(30) NOT NULL DEFAULT 'file',
  ingest_batch_id INT NULL,
  like_rate DOUBLE NULL,
  comment_rate DOUBLE NULL,
  total_engagement_rate DOUBLE NULL,
  keyword_score DOUBLE NOT NULL DEFAULT 0,
  is_relevant TINYINT(1) NOT NULL DEFAULT 0,
  suspect TINYINT(1) NOT NULL DEFAULT 0,
  suspect_reason VARCHAR(200) NULL,
  description TEXT NULL,
  reactions_total BIGINT NULL,
  duration_sec INT NULL,
  hashtags TEXT NULL,
  tags TEXT NULL,
  mentions TEXT NULL,
  transcript MEDIUMTEXT NULL,
  audio_title VARCHAR(255) NULL,
  thumbnail_url VARCHAR(500) NULL,
  follower_count BIGINT NULL,
  is_collab TINYINT(1) NULL,
  is_paid_partnership TINYINT(1) NULL,
  UNIQUE KEY uq_content (platform, external_id),
  KEY ix_c_plat_pub_views (platform, published_date, views),
  KEY ix_c_acc_pub (account_id, published_date),
  KEY ix_c_ds_pub (dataset_type, published_date),
  KEY ix_c_ds_seen (dataset_type, first_seen_date),
  KEY ix_c_plat_likes (platform, likes),
  KEY ix_c_batch (ingest_batch_id),
  CONSTRAINT fk_c_acc FOREIGN KEY (account_id) REFERENCES accounts (id),
  CONSTRAINT fk_c_batch FOREIGN KEY (ingest_batch_id) REFERENCES ingest_batches (id) ON DELETE SET NULL
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

CREATE TABLE content_metrics_snapshots (
  id BIGINT AUTO_INCREMENT PRIMARY KEY,
  content_id BIGINT NOT NULL,
  captured_at DATETIME NOT NULL,
  views BIGINT NULL,
  likes BIGINT NULL,
  comments BIGINT NULL,
  UNIQUE KEY uq_content_snap (content_id, captured_at),
  KEY ix_snap_captured (captured_at),
  CONSTRAINT fk_cms_content FOREIGN KEY (content_id) REFERENCES contents (id) ON DELETE CASCADE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

CREATE TABLE content_enrichment (
  content_id BIGINT NOT NULL PRIMARY KEY,
  prompt_version VARCHAR(30) NOT NULL,
  is_relevant TINYINT(1) NOT NULL DEFAULT 0,
  relevance_score DOUBLE NOT NULL DEFAULT 0,
  relevance_reason VARCHAR(400) NOT NULL DEFAULT '',
  country_auto VARCHAR(80) NULL,
  category_auto VARCHAR(80) NULL,
  language_auto VARCHAR(40) NULL,
  audience VARCHAR(10) NULL,                             -- student / parent / both
  hook_type VARCHAR(40) NULL,
  hook_text VARCHAR(400) NULL,
  storytelling_format VARCHAR(60) NULL,
  cta_type VARCHAR(40) NULL,
  sentiment VARCHAR(20) NULL,
  model VARCHAR(80) NOT NULL DEFAULT '',
  created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
  KEY ix_enr_version (prompt_version),
  CONSTRAINT fk_enr_content FOREIGN KEY (content_id) REFERENCES contents (id) ON DELETE CASCADE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

CREATE TABLE content_topics (
  id BIGINT AUTO_INCREMENT PRIMARY KEY,
  content_id BIGINT NOT NULL,
  topic VARCHAR(80) NOT NULL,
  UNIQUE KEY uq_topic (content_id, topic),
  CONSTRAINT fk_topic_content FOREIGN KEY (content_id) REFERENCES contents (id) ON DELETE CASCADE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

CREATE TABLE content_themes (
  id BIGINT AUTO_INCREMENT PRIMARY KEY,
  content_id BIGINT NOT NULL,
  theme VARCHAR(80) NOT NULL,
  confidence DOUBLE NOT NULL DEFAULT 1,
  UNIQUE KEY uq_theme (content_id, theme),
  CONSTRAINT fk_theme_content FOREIGN KEY (content_id) REFERENCES contents (id) ON DELETE CASCADE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

CREATE TABLE ref_audience_themes (
  theme VARCHAR(80) NOT NULL PRIMARY KEY,
  audience VARCHAR(10) NOT NULL                          -- student / parent
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

CREATE TABLE content_rejects (
  id BIGINT AUTO_INCREMENT PRIMARY KEY,
  batch_id INT NOT NULL,
  row_num INT NOT NULL,
  raw_row JSON NULL,
  reason VARCHAR(300) NOT NULL,
  KEY ix_rej_batch (batch_id),
  CONSTRAINT fk_rej_batch FOREIGN KEY (batch_id) REFERENCES ingest_batches (id) ON DELETE CASCADE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

CREATE TABLE contents_raw (
  id BIGINT AUTO_INCREMENT PRIMARY KEY,
  batch_id INT NOT NULL,
  payload JSON NULL,
  KEY ix_raw_batch (batch_id),
  CONSTRAINT fk_raw_batch FOREIGN KEY (batch_id) REFERENCES ingest_batches (id) ON DELETE CASCADE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

CREATE TABLE ref_countries (
  id INT AUTO_INCREMENT PRIMARY KEY,
  country VARCHAR(80) NOT NULL,
  alias VARCHAR(80) NOT NULL,
  UNIQUE KEY uq_alias (alias)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

CREATE TABLE ref_keywords (
  id INT AUTO_INCREMENT PRIMARY KEY,
  keyword VARCHAR(80) NOT NULL,
  weight DOUBLE NOT NULL DEFAULT 1,
  UNIQUE KEY uq_keyword (keyword)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

CREATE TABLE filter_presets (
  name VARCHAR(30) NOT NULL PRIMARY KEY,                 -- strict / relaxed
  min_views BIGINT NOT NULL DEFAULT 500000,
  window_days INT NOT NULL DEFAULT 7
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

CREATE TABLE platform_settings (
  platform VARCHAR(20) NOT NULL PRIMARY KEY,
  min_views BIGINT NOT NULL DEFAULT 500000,
  window_days INT NOT NULL DEFAULT 7,
  include_long_form TINYINT(1) NOT NULL DEFAULT 0
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

CREATE TABLE analysis_runs (
  id INT AUTO_INCREMENT PRIMARY KEY,
  exercise VARCHAR(20) NOT NULL,                         -- A / B / C / D / concepts
  params JSON NULL,
  data_as_of DATETIME NULL,
  result JSON NULL,
  llm_output JSON NULL,
  created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
  KEY ix_run_ex (exercise, id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

CREATE TABLE concept_ideas (
  id INT AUTO_INCREMENT PRIMARY KEY,
  title VARCHAR(200) NOT NULL,
  platform VARCHAR(30) NOT NULL,                         -- instagram / facebook / youtube / cross-platform
  format VARCHAR(30) NOT NULL,
  hook TEXT NOT NULL,
  visual_cue TEXT NOT NULL,
  outline TEXT NOT NULL,
  cta VARCHAR(300) NOT NULL DEFAULT '',
  target_country VARCHAR(80) NOT NULL DEFAULT '',
  audience VARCHAR(10) NOT NULL DEFAULT 'student',
  rationale TEXT NOT NULL,
  repurpose_on VARCHAR(120) NOT NULL DEFAULT '',
  analysis_run_id INT NULL,
  status VARCHAR(20) NOT NULL DEFAULT 'idea',
  created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
  KEY ix_concept_run (analysis_run_id),
  CONSTRAINT fk_concept_run FOREIGN KEY (analysis_run_id) REFERENCES analysis_runs (id) ON DELETE SET NULL
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

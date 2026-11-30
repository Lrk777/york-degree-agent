-- V002: rule data (reviewed like code), operational tables, read views for the API, and grants.

-- ---------------------------------------------------------------- rule data
CREATE TABLE rules.bucket_rule (
  bucket_id  text PRIMARY KEY,
  name       text NOT NULL,
  match_text text NOT NULL,
  spec       jsonb NOT NULL,
  updated_at timestamptz NOT NULL DEFAULT now()
);
COMMENT ON TABLE rules.bucket_rule IS 'Hand-checked rules for free-text requirements (rules/buckets.yaml), with sources in spec.';

CREATE TABLE rules.rule_list (
  list_name   text PRIMARY KEY CHECK (list_name ~ '^[a-z_]+$'),
  kind        text NOT NULL CHECK (kind IN ('set', 'mapping', 'multimap')),
  description text NOT NULL,
  source      text NOT NULL,
  checked_on  date NOT NULL,
  updated_at  timestamptz NOT NULL DEFAULT now()
);
COMMENT ON TABLE rules.rule_list IS 'A reference list a rule depends on (rules/lists.yaml), e.g. foundational_science. checked_on = when the source was last verified.';

CREATE TABLE rules.rule_list_item (
  list_name  text NOT NULL REFERENCES rules.rule_list ON DELETE CASCADE,
  item_key   text NOT NULL,
  item_value text NOT NULL DEFAULT ''
);
CREATE UNIQUE INDEX rule_list_item_uq ON rules.rule_list_item (list_name, item_key, item_value);
COMMENT ON TABLE rules.rule_list_item IS 'Items of a reference list. set: item_key only; mapping: key -> value; multimap: one row per value.';

-- ---------------------------------------------------------------- operations
CREATE TABLE ops.pipeline_run (
  run_id      bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
  started_at  timestamptz NOT NULL DEFAULT now(),
  finished_at timestamptz,
  status      text NOT NULL DEFAULT 'running' CHECK (status IN ('running', 'succeeded', 'failed')),
  git_sha     text,
  trigger     text,
  years       text[] NOT NULL DEFAULT '{}',
  row_counts  jsonb NOT NULL DEFAULT '{}',
  CHECK (finished_at IS NULL OR finished_at >= started_at)
);
COMMENT ON TABLE ops.pipeline_run IS 'One load of calendar data into the warehouse (who, when, what, how many rows).';

CREATE TABLE ops.dq_result (
  run_id     bigint NOT NULL REFERENCES ops.pipeline_run ON DELETE CASCADE,
  year_code  text NOT NULL,
  check_name text NOT NULL,
  severity   text NOT NULL CHECK (severity IN ('hard', 'soft')),
  passed     boolean NOT NULL,
  detail     jsonb NOT NULL DEFAULT '{}',
  PRIMARY KEY (run_id, year_code, check_name)
);
COMMENT ON TABLE ops.dq_result IS 'Data-quality checks per run and year. A failed hard check fails the run and nothing is published.';

-- ---------------------------------------------------------------- read views (the API's contract)
CREATE SCHEMA IF NOT EXISTS api;
COMMENT ON SCHEMA api IS 'Read-only views the API service queries. Tables can change behind them without an API change.';

CREATE VIEW api.year_summary AS
SELECT y.year_code, y.loaded_at,
       (SELECT count(*) FROM ref.program p WHERE p.year_code = y.year_code) AS programs,
       (SELECT count(*) FROM ref.course c WHERE c.year_code = y.year_code) AS courses
FROM ref.calendar_year y;

CREATE VIEW api.program_list AS
SELECT year_code, kuali_pid, program_code, title, faculty_name, credential FROM ref.program;

CREATE VIEW api.rule_list_rows AS
SELECT l.list_name, l.kind, i.item_key, NULLIF(i.item_value, '') AS item_value
FROM rules.rule_list l JOIN rules.rule_list_item i USING (list_name);

CREATE VIEW api.latest_dq AS
SELECT r.run_id, r.finished_at, d.year_code, d.check_name, d.severity, d.passed, d.detail
FROM ops.dq_result d JOIN ops.pipeline_run r USING (run_id)
WHERE r.run_id = (SELECT max(run_id) FROM ops.pipeline_run WHERE status = 'succeeded');

-- ---------------------------------------------------------------- grants
GRANT USAGE ON SCHEMA ref, rules, api TO ydn_api;
GRANT SELECT ON ALL TABLES IN SCHEMA ref, rules, api TO ydn_api;
GRANT USAGE ON SCHEMA ops TO ydn_api;
GRANT SELECT ON ops.pipeline_run, ops.dq_result TO ydn_api;
GRANT USAGE ON SCHEMA ref, rules, ops, api TO ydn_etl;
GRANT SELECT, INSERT, UPDATE, DELETE ON ALL TABLES IN SCHEMA ref, rules, ops TO ydn_etl;
GRANT SELECT ON ALL TABLES IN SCHEMA api TO ydn_etl;
GRANT USAGE ON ALL SEQUENCES IN SCHEMA ops TO ydn_etl;

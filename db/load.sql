-- Load one staging directory (written by `python -m ydn.cli stage`) into the warehouse.
-- Run by db/load.sh from inside the staging directory, as one transaction:
--   * each staged calendar year is replaced as a whole (readers keep seeing the old version until COMMIT)
--   * rule lists and bucket rules are upserted
--   * courses that exist only in another year are pulled in (labelled with origin_year)
--   * data-quality checks are recorded; a failed hard check raises, and the whole load rolls back
\set ON_ERROR_STOP 1
BEGIN;
SET CONSTRAINTS ALL DEFERRED;

INSERT INTO ops.pipeline_run (git_sha, trigger) VALUES (:'git_sha', :'trigger') RETURNING run_id \gset

CREATE TEMP TABLE stg_calendar_year (year_code text, kuali_catalog_id text, starts_on text, ends_on text) ON COMMIT DROP;
CREATE TEMP TABLE stg_subject (year_code text, subject_code text, description text) ON COMMIT DROP;
CREATE TEMP TABLE stg_course (year_code text, course_full text, course_key text, faculty_code text, subject text,
  number text, level text, credits text, title text, description text, prereq_raw text, prereq text,
  gen_ed_flag text, kuali_pid text) ON COMMIT DROP;
CREATE TEMP TABLE stg_course_equivalence (year_code text, course_full text, other_course_full text, kind text) ON COMMIT DROP;
CREATE TEMP TABLE stg_program (year_code text, kuali_pid text, program_code text, title text, faculty_name text,
  credential text, policy text) ON COMMIT DROP;
CREATE TEMP TABLE stg_requirement (year_code text, kuali_pid text, node_no text, parent_node_no text, position text,
  kind text, mode text, label text, section text, rule_id text, credits text, rule_text text) ON COMMIT DROP;
CREATE TEMP TABLE stg_requirement_course (year_code text, kuali_pid text, node_no text, position text,
  course_full text, credits text) ON COMMIT DROP;
CREATE TEMP TABLE stg_calendar_text (year_code text, source text, section text, chunk_no text, body text, url text) ON COMMIT DROP;
CREATE TEMP TABLE stg_rule_list (list_name text, kind text, description text, source text, checked_on text) ON COMMIT DROP;
CREATE TEMP TABLE stg_rule_list_item (list_name text, item_key text, item_value text) ON COMMIT DROP;
CREATE TEMP TABLE stg_bucket_rule (bucket_id text, name text, match_text text, spec text) ON COMMIT DROP;

\copy stg_calendar_year FROM 'calendar_year.csv' WITH (FORMAT csv, HEADER true)
\copy stg_subject FROM 'subject.csv' WITH (FORMAT csv, HEADER true)
\copy stg_course FROM 'course.csv' WITH (FORMAT csv, HEADER true)
\copy stg_course_equivalence FROM 'course_equivalence.csv' WITH (FORMAT csv, HEADER true)
\copy stg_program FROM 'program.csv' WITH (FORMAT csv, HEADER true)
\copy stg_requirement FROM 'requirement.csv' WITH (FORMAT csv, HEADER true)
\copy stg_requirement_course FROM 'requirement_course.csv' WITH (FORMAT csv, HEADER true)
\copy stg_calendar_text FROM 'calendar_text.csv' WITH (FORMAT csv, HEADER true)
\copy stg_rule_list FROM 'rule_list.csv' WITH (FORMAT csv, HEADER true)
\copy stg_rule_list_item FROM 'rule_list_item.csv' WITH (FORMAT csv, HEADER true)
\copy stg_bucket_rule FROM 'bucket_rule.csv' WITH (FORMAT csv, HEADER true)

-- ---------------------------------------------------------------- calendar years: replace as a whole
DELETE FROM ref.calendar_year WHERE year_code IN (SELECT year_code FROM stg_calendar_year);
INSERT INTO ref.calendar_year (year_code, kuali_catalog_id, starts_on, ends_on)
SELECT year_code, kuali_catalog_id, NULLIF(starts_on, '')::date, NULLIF(ends_on, '')::date FROM stg_calendar_year;

INSERT INTO ref.subject SELECT year_code, subject_code, description FROM stg_subject ON CONFLICT DO NOTHING;

INSERT INTO ref.course (year_code, course_full, course_key, faculty_code, subject, number, level, credits, title,
                        description, prereq_raw, prereq, gen_ed_flag, kuali_pid)
SELECT year_code, course_full, course_key, faculty_code, subject, number, level::smallint,
       COALESCE(NULLIF(credits, '')::numeric, 0), title, description, prereq_raw, NULLIF(prereq, '')::jsonb,
       COALESCE(gen_ed_flag::boolean, false), kuali_pid
FROM stg_course;

INSERT INTO ref.course_equivalence SELECT DISTINCT year_code, course_full, other_course_full, kind FROM stg_course_equivalence;

INSERT INTO ref.program (year_code, kuali_pid, program_code, title, faculty_name, credential, policy)
SELECT year_code, kuali_pid, program_code, title, faculty_name, credential, COALESCE(NULLIF(policy, '')::jsonb, '{}'::jsonb)
FROM stg_program;

INSERT INTO ref.requirement (year_code, kuali_pid, node_no, parent_node_no, position, kind, mode, label, section,
                             rule_id, credits, rule_text)
SELECT year_code, kuali_pid, node_no::int, NULLIF(parent_node_no, '')::int, position::int, kind, COALESCE(NULLIF(mode, ''), 'all'),
       COALESCE(label, ''), COALESCE(section, ''), COALESCE(rule_id, ''), COALESCE(NULLIF(credits, '')::numeric, 0),
       COALESCE(rule_text, '')
FROM stg_requirement;

INSERT INTO ref.requirement_course
SELECT year_code, kuali_pid, node_no::int, position::int, course_full, NULLIF(credits, '')::numeric FROM stg_requirement_course;

INSERT INTO ref.calendar_text SELECT year_code, source, section, chunk_no::int, body, NULLIF(url, '') FROM stg_calendar_text;

-- Courses that exist only in another calendar year (e.g. required by an older calendar but listed only from a newer
-- one, or retired but still on transcripts): add the most recent version to each loaded year, labelled origin_year.
INSERT INTO ref.course (year_code, course_full, course_key, faculty_code, subject, number, level, credits, title,
                        description, prereq_raw, prereq, gen_ed_flag, kuali_pid, origin_year)
SELECT DISTINCT ON (y.year_code, c.course_full)
       y.year_code, c.course_full, c.course_key, c.faculty_code, c.subject, c.number, c.level, c.credits, c.title,
       c.description, c.prereq_raw, c.prereq, c.gen_ed_flag, c.kuali_pid, c.year_code
FROM stg_calendar_year y
JOIN ref.course c ON c.year_code <> y.year_code AND c.origin_year IS NULL
WHERE NOT EXISTS (SELECT 1 FROM ref.course h WHERE h.year_code = y.year_code AND h.course_full = c.course_full)
ORDER BY y.year_code, c.course_full, c.year_code DESC;

INSERT INTO ref.course_equivalence (year_code, course_full, other_course_full, kind)
SELECT c.year_code, e.course_full, e.other_course_full, e.kind
FROM ref.course c JOIN ref.course_equivalence e ON e.year_code = c.origin_year AND e.course_full = c.course_full
WHERE c.year_code IN (SELECT year_code FROM stg_calendar_year) AND c.origin_year IS NOT NULL
ON CONFLICT DO NOTHING;

-- ---------------------------------------------------------------- rule data: upsert
INSERT INTO rules.rule_list (list_name, kind, description, source, checked_on)
SELECT list_name, kind, description, source, checked_on::date FROM stg_rule_list
ON CONFLICT (list_name) DO UPDATE SET kind = EXCLUDED.kind, description = EXCLUDED.description,
  source = EXCLUDED.source, checked_on = EXCLUDED.checked_on, updated_at = now();
DELETE FROM rules.rule_list_item WHERE list_name IN (SELECT list_name FROM stg_rule_list);
INSERT INTO rules.rule_list_item SELECT list_name, item_key, COALESCE(item_value, '') FROM stg_rule_list_item;

INSERT INTO rules.bucket_rule (bucket_id, name, match_text, spec)
SELECT bucket_id, name, match_text, spec::jsonb FROM stg_bucket_rule
ON CONFLICT (bucket_id) DO UPDATE SET name = EXCLUDED.name, match_text = EXCLUDED.match_text, spec = EXCLUDED.spec,
  updated_at = now();

-- ---------------------------------------------------------------- data quality
INSERT INTO ops.dq_result (run_id, year_code, check_name, severity, passed, detail)
SELECT :run_id, y.year_code, chk.name, chk.severity, chk.passed, chk.detail
FROM stg_calendar_year y
CROSS JOIN LATERAL (VALUES
  ('courses_loaded', 'hard',
   (SELECT count(*) FROM ref.course c WHERE c.year_code = y.year_code AND c.origin_year IS NULL) > 0,
   jsonb_build_object('courses', (SELECT count(*) FROM ref.course c WHERE c.year_code = y.year_code))),
  ('programs_loaded', 'hard',
   (SELECT count(*) FROM ref.program p WHERE p.year_code = y.year_code) > 0,
   jsonb_build_object('programs', (SELECT count(*) FROM ref.program p WHERE p.year_code = y.year_code))),
  ('every_program_has_a_root', 'hard',
   NOT EXISTS (SELECT 1 FROM ref.program p WHERE p.year_code = y.year_code AND NOT EXISTS (
     SELECT 1 FROM ref.requirement r WHERE (r.year_code, r.kuali_pid, r.node_no) = (p.year_code, p.kuali_pid, 0))),
   '{}'::jsonb),
  ('reference_lists_present', 'hard',
   (SELECT count(*) FROM rules.rule_list) >= 8, jsonb_build_object('lists', (SELECT count(*) FROM rules.rule_list))),
  ('requirement_courses_not_in_any_calendar', 'soft',
   NOT EXISTS (SELECT 1 FROM ref.requirement_course rc WHERE rc.year_code = y.year_code AND NOT EXISTS (
     SELECT 1 FROM ref.course c WHERE c.year_code = y.year_code AND c.course_full = rc.course_full)),
   jsonb_build_object('missing', (SELECT count(DISTINCT rc.course_full) FROM ref.requirement_course rc
     WHERE rc.year_code = y.year_code AND NOT EXISTS (SELECT 1 FROM ref.course c
       WHERE c.year_code = y.year_code AND c.course_full = rc.course_full)))),
  ('courses_with_zero_credits', 'soft',
   NOT EXISTS (SELECT 1 FROM ref.course c WHERE c.year_code = y.year_code AND c.credits = 0),
   jsonb_build_object('count', (SELECT count(*) FROM ref.course c WHERE c.year_code = y.year_code AND c.credits = 0)))
) AS chk(name, severity, passed, detail);

DO $$
DECLARE bad text;
BEGIN
  SELECT string_agg(year_code || ':' || check_name, ', ') INTO bad FROM ops.dq_result
  WHERE run_id = (SELECT max(run_id) FROM ops.pipeline_run) AND severity = 'hard' AND NOT passed;
  IF bad IS NOT NULL THEN RAISE EXCEPTION 'hard data-quality checks failed: %', bad; END IF;
END $$;

UPDATE ops.pipeline_run SET status = 'succeeded', finished_at = now(),
  years = (SELECT array_agg(year_code ORDER BY year_code) FROM stg_calendar_year),
  row_counts = jsonb_build_object(
    'courses', (SELECT count(*) FROM ref.course WHERE year_code IN (SELECT year_code FROM stg_calendar_year)),
    'programs', (SELECT count(*) FROM stg_program),
    'requirements', (SELECT count(*) FROM stg_requirement),
    'equivalences', (SELECT count(*) FROM ref.course_equivalence WHERE year_code IN (SELECT year_code FROM stg_calendar_year)),
    'rule_list_items', (SELECT count(*) FROM stg_rule_list_item))
WHERE run_id = :run_id;

COMMIT;
SELECT run_id, status, years, row_counts FROM ops.pipeline_run WHERE run_id = :run_id;

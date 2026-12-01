-- V001: schemas, roles and the reference model (York's public calendar, one version per academic year).
-- Applied by db/migrate.sh in a single transaction. Never edit an applied migration: add V00N instead.

CREATE SCHEMA IF NOT EXISTS ref;    -- calendar data: years, courses, programs, requirement trees
CREATE SCHEMA IF NOT EXISTS rules;  -- reviewed rule data: bucket specs, reference lists
CREATE SCHEMA IF NOT EXISTS ops;    -- pipeline runs and data-quality results

COMMENT ON SCHEMA ref IS 'York public Academic Calendar data, one version per academic year (loaded by the pipeline).';
COMMENT ON SCHEMA rules IS 'Rule data reviewed like code (rules/*.yaml): bucket specs and reference lists.';
COMMENT ON SCHEMA ops IS 'Operational metadata: pipeline runs and data-quality results.';

-- Roles: the API only reads; the pipeline writes. Passwords are set outside migrations (secrets).
DO $$
BEGIN
  IF NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'ydn_api') THEN CREATE ROLE ydn_api NOLOGIN; END IF;
  IF NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'ydn_etl') THEN CREATE ROLE ydn_etl NOLOGIN; END IF;
END $$;

-- ---------------------------------------------------------------- calendar years
CREATE TABLE ref.calendar_year (
  year_code        text PRIMARY KEY CHECK (year_code ~ '^FW[0-9]{2}/[0-9]{2}$'),
  kuali_catalog_id text NOT NULL UNIQUE,
  starts_on        date,
  ends_on          date,
  loaded_at        timestamptz NOT NULL DEFAULT now(),
  CHECK (ends_on IS NULL OR starts_on IS NULL OR ends_on > starts_on)
);
COMMENT ON TABLE ref.calendar_year IS 'One Academic Calendar version. Students follow the calendar of the year they entered.';
COMMENT ON COLUMN ref.calendar_year.year_code IS 'Fall/Winter session code, e.g. FW23/24.';
COMMENT ON COLUMN ref.calendar_year.kuali_catalog_id IS 'Catalog id in York''s Kuali calendar API.';

CREATE TABLE ref.subject (
  year_code    text NOT NULL REFERENCES ref.calendar_year ON DELETE CASCADE,
  subject_code text NOT NULL CHECK (subject_code ~ '^[A-Z]{2}/[A-Z]{2,4}$'),
  description  text,
  PRIMARY KEY (year_code, subject_code)
);
COMMENT ON TABLE ref.subject IS 'Faculty-qualified subject codes (e.g. AP/ANTH) and their calendar names.';

-- ---------------------------------------------------------------- courses
CREATE TABLE ref.course (
  year_code    text NOT NULL REFERENCES ref.calendar_year ON DELETE CASCADE,
  course_full  text NOT NULL CHECK (course_full ~ '^[A-Z]{2}/[A-Z]{2,4} [0-9]{4}[A-Z]?$'),
  course_key   text NOT NULL,
  faculty_code char(2) NOT NULL,
  subject      text NOT NULL,
  number       text NOT NULL,
  level        smallint NOT NULL CHECK (level BETWEEN 0 AND 9000),
  credits      numeric(4,2) NOT NULL DEFAULT 0 CHECK (credits >= 0 AND credits <= 30),
  title        text,
  description  text,
  prereq_raw   text,
  prereq       jsonb,
  gen_ed_flag  boolean NOT NULL DEFAULT false,
  kuali_pid    text,
  origin_year  text,
  PRIMARY KEY (year_code, course_full)
);
CREATE INDEX course_key_idx ON ref.course (year_code, course_key);
CREATE INDEX course_subject_idx ON ref.course (year_code, faculty_code, subject);
COMMENT ON TABLE ref.course IS 'A course as listed in one calendar year.';
COMMENT ON COLUMN ref.course.course_full IS 'Faculty-qualified code, e.g. SC/MATH 2030.';
COMMENT ON COLUMN ref.course.course_key IS 'Code without faculty, e.g. MATH 2030 (transcripts often omit the faculty).';
COMMENT ON COLUMN ref.course.prereq IS 'Parsed prerequisites: {"clauses": [[course,...],...], "conditions": [...], "min_grade": ...}.';
COMMENT ON COLUMN ref.course.origin_year IS 'Set when the course exists only in a newer calendar and was pulled into this year because a program here requires it.';

CREATE TABLE ref.course_equivalence (
  year_code         text NOT NULL,
  course_full       text NOT NULL,
  other_course_full text NOT NULL,
  kind              text NOT NULL CHECK (kind IN ('crosslisted', 'exclusion')),
  PRIMARY KEY (year_code, course_full, other_course_full, kind),
  FOREIGN KEY (year_code, course_full) REFERENCES ref.course ON DELETE CASCADE,
  CHECK (course_full <> other_course_full)
);
COMMENT ON TABLE ref.course_equivalence IS 'Cross-listings (the same course) and course credit exclusions (interchangeable for requirements, confirm with an advisor), as the calendar states them.';

-- ---------------------------------------------------------------- programs and requirement trees
CREATE TABLE ref.program (
  year_code    text NOT NULL REFERENCES ref.calendar_year ON DELETE CASCADE,
  kuali_pid    text NOT NULL,
  program_code text,
  title        text NOT NULL,
  faculty_name text,
  credential   text,
  PRIMARY KEY (year_code, kuali_pid)
);
COMMENT ON TABLE ref.program IS 'A program version (degree + type, e.g. Data Science - Bachelor of Science - Honours) in one calendar year.';

CREATE TABLE ref.requirement (
  year_code      text NOT NULL,
  kuali_pid      text NOT NULL,
  node_no        integer NOT NULL CHECK (node_no >= 0),
  parent_node_no integer,
  position       integer NOT NULL DEFAULT 0,
  kind           text NOT NULL CHECK (kind IN ('group', 'all_of', 'credits_from', 'bucket', 'upper_level', 'total', 'note')),
  mode           text NOT NULL DEFAULT 'all' CHECK (mode = 'all' OR mode ~ '^[0-9]+$'),
  label          text NOT NULL DEFAULT '',
  section        text NOT NULL DEFAULT '',
  rule_id        text NOT NULL DEFAULT '',
  credits        numeric(5,2) NOT NULL DEFAULT 0 CHECK (credits >= 0),
  rule_text      text NOT NULL DEFAULT '',
  PRIMARY KEY (year_code, kuali_pid, node_no),
  FOREIGN KEY (year_code, kuali_pid) REFERENCES ref.program ON DELETE CASCADE,
  FOREIGN KEY (year_code, kuali_pid, parent_node_no) REFERENCES ref.requirement (year_code, kuali_pid, node_no)
    ON DELETE CASCADE DEFERRABLE INITIALLY DEFERRED,
  CHECK ((node_no = 0) = (parent_node_no IS NULL))
);
CREATE INDEX requirement_parent_idx ON ref.requirement (year_code, kuali_pid, parent_node_no);
COMMENT ON TABLE ref.requirement IS 'Program requirement tree, one row per node. Node 0 is the root. kind: group (children, mode all or choose n), all_of (every listed course), credits_from (n credits from listed courses), bucket (free-text rule read by the interpreter), upper_level, total, note.';
COMMENT ON COLUMN ref.requirement.mode IS 'For groups: all, or the number of children to choose (e.g. 1 for a stream).';
COMMENT ON COLUMN ref.requirement.rule_id IS 'Stable id used by the API and the page (section:path).';

CREATE TABLE ref.requirement_course (
  year_code   text NOT NULL,
  kuali_pid   text NOT NULL,
  node_no     integer NOT NULL,
  position    integer NOT NULL,
  course_full text NOT NULL,
  credits     numeric(4,2),
  PRIMARY KEY (year_code, kuali_pid, node_no, position),
  FOREIGN KEY (year_code, kuali_pid, node_no) REFERENCES ref.requirement ON DELETE CASCADE
);
COMMENT ON TABLE ref.requirement_course IS 'Courses named by an all_of or credits_from requirement, in calendar order. Not a foreign key to ref.course: programs can name retired or newer-calendar courses.';

CREATE TABLE ref.calendar_text (
  year_code text NOT NULL REFERENCES ref.calendar_year ON DELETE CASCADE,
  source    text NOT NULL,
  section   text NOT NULL,
  chunk_no  integer NOT NULL,
  body      text NOT NULL,
  url       text,
  PRIMARY KEY (year_code, source, section, chunk_no)
);
COMMENT ON TABLE ref.calendar_text IS 'Calendar text chunks for the year-scoped search used by the optional assistant.';

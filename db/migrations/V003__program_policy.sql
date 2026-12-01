-- Program-wide rules that the requirement tree doesn't carry: graduation and continuing (GPA) rules, the
-- residency rule and the program's course substitutes table. Added after the 2026-12-01 evaluation found the
-- checker silently skipped them.
ALTER TABLE ref.program ADD COLUMN policy jsonb NOT NULL DEFAULT '{}'::jsonb;

COMMENT ON COLUMN ref.program.policy IS
  'Program-wide rules from the calendar: {"graduation": text, "continuing": text, "residency": text, '
  '"substitutes": {"PSYC 2020": [["AP/ECON 2500", "AP/ECON 3500"], ...]}}. Read by the engine''s degree checks.';

# Data dictionary

Generated from the database comments by tools/data_dictionary.sql. Schemas: `ref` (calendar data), `rules` (reviewed rule data), `ops` (pipeline runs, data quality), `api` (read views the API uses).


## api.latest_dq (view)

| Column | Type | Key | Null | Description |
|---|---|---|---|---|
| run_id | bigint |  | yes |  |
| finished_at | timestamp with time zone |  | yes |  |
| year_code | text |  | yes |  |
| check_name | text |  | yes |  |
| severity | text |  | yes |  |
| passed | boolean |  | yes |  |
| detail | jsonb |  | yes |  |

## api.program_list (view)

| Column | Type | Key | Null | Description |
|---|---|---|---|---|
| year_code | text |  | yes |  |
| kuali_pid | text |  | yes |  |
| program_code | text |  | yes |  |
| title | text |  | yes |  |
| faculty_name | text |  | yes |  |
| credential | text |  | yes |  |

## api.rule_list_rows (view)

| Column | Type | Key | Null | Description |
|---|---|---|---|---|
| list_name | text |  | yes |  |
| kind | text |  | yes |  |
| item_key | text |  | yes |  |
| item_value | text |  | yes |  |

## api.year_summary (view)

| Column | Type | Key | Null | Description |
|---|---|---|---|---|
| year_code | text |  | yes |  |
| loaded_at | timestamp with time zone |  | yes |  |
| programs | bigint |  | yes |  |
| courses | bigint |  | yes |  |

## ops.dq_result

Data-quality checks per run and year. A failed hard check fails the run and nothing is published.

| Column | Type | Key | Null | Description |
|---|---|---|---|---|
| run_id | bigint | PK | no |  |
| year_code | text | PK | no |  |
| check_name | text | PK | no |  |
| severity | text |  | no |  |
| passed | boolean |  | no |  |
| detail | jsonb |  | no |  |

## ops.pipeline_run

One load of calendar data into the warehouse (who, when, what, how many rows).

| Column | Type | Key | Null | Description |
|---|---|---|---|---|
| run_id | bigint | PK | no |  |
| started_at | timestamp with time zone |  | no |  |
| finished_at | timestamp with time zone |  | yes |  |
| status | text |  | no |  |
| git_sha | text |  | yes |  |
| trigger | text |  | yes |  |
| years | text[] |  | no |  |
| row_counts | jsonb |  | no |  |

## ops.schema_migration

| Column | Type | Key | Null | Description |
|---|---|---|---|---|
| version | text | PK | no |  |
| filename | text |  | no |  |
| checksum | text |  | no |  |
| applied_at | timestamp with time zone |  | no |  |

## ref.calendar_text

Calendar text chunks for the year-scoped search used by the optional assistant.

| Column | Type | Key | Null | Description |
|---|---|---|---|---|
| year_code | text | PK | no |  |
| source | text | PK | no |  |
| section | text | PK | no |  |
| chunk_no | integer | PK | no |  |
| body | text |  | no |  |
| url | text |  | yes |  |

## ref.calendar_year

One Academic Calendar version. Students follow the calendar of the year they entered.

| Column | Type | Key | Null | Description |
|---|---|---|---|---|
| year_code | text | PK | no | Fall/Winter session code, e.g. FW23/24. |
| kuali_catalog_id | text |  | no | Catalog id in York's Kuali calendar API. |
| starts_on | date |  | yes |  |
| ends_on | date |  | yes |  |
| loaded_at | timestamp with time zone |  | no |  |

## ref.course

A course as listed in one calendar year.

| Column | Type | Key | Null | Description |
|---|---|---|---|---|
| year_code | text | PK | no |  |
| course_full | text | PK | no | Faculty-qualified code, e.g. SC/MATH 2030. |
| course_key | text |  | no | Code without faculty, e.g. MATH 2030 (transcripts often omit the faculty). |
| faculty_code | character(2) |  | no |  |
| subject | text |  | no |  |
| number | text |  | no |  |
| level | smallint |  | no |  |
| credits | numeric(4,2) |  | no |  |
| title | text |  | yes |  |
| description | text |  | yes |  |
| prereq_raw | text |  | yes |  |
| prereq | jsonb |  | yes | Parsed prerequisites: {"clauses": [[course,...],...], "conditions": [...], "min_grade": ...}. |
| gen_ed_flag | boolean |  | no |  |
| kuali_pid | text |  | yes |  |
| origin_year | text |  | yes | Set when the course exists only in a newer calendar and was pulled into this year because a program here requires it. |

## ref.course_equivalence

Cross-listings (the same course) and course credit exclusions (interchangeable for requirements, confirm with an advisor), as the calendar states them.

| Column | Type | Key | Null | Description |
|---|---|---|---|---|
| year_code | text | PK | no |  |
| course_full | text | PK | no |  |
| other_course_full | text | PK | no |  |
| kind | text | PK | no |  |

## ref.program

A program version (degree + type, e.g. Data Science - Bachelor of Science - Honours) in one calendar year.

| Column | Type | Key | Null | Description |
|---|---|---|---|---|
| year_code | text | PK | no |  |
| kuali_pid | text | PK | no |  |
| program_code | text |  | yes |  |
| title | text |  | no |  |
| faculty_name | text |  | yes |  |
| credential | text |  | yes |  |
| policy | jsonb |  | no | Program-wide rules from the calendar: {"graduation": text, "continuing": text, "residency": text, "substitutes": {"PSYC 2020": [["AP/ECON 2500", "AP/ECON 3500"], ...]}}. Read by the engine's degree checks. |

## ref.requirement

Program requirement tree, one row per node. Node 0 is the root. kind: group (children, mode all or choose n), all_of (every listed course), credits_from (n credits from listed courses), bucket (free-text rule read by the interpreter), upper_level, total, note.

| Column | Type | Key | Null | Description |
|---|---|---|---|---|
| year_code | text | PK | no |  |
| kuali_pid | text | PK | no |  |
| node_no | integer | PK | no |  |
| parent_node_no | integer |  | yes |  |
| position | integer |  | no |  |
| kind | text |  | no |  |
| mode | text |  | no | For groups: all, or the number of children to choose (e.g. 1 for a stream). |
| label | text |  | no |  |
| section | text |  | no |  |
| rule_id | text |  | no | Stable id used by the API and the page (section:path). |
| credits | numeric(5,2) |  | no |  |
| rule_text | text |  | no |  |

## ref.requirement_course

Courses named by an all_of or credits_from requirement, in calendar order. Not a foreign key to ref.course: programs can name retired or newer-calendar courses.

| Column | Type | Key | Null | Description |
|---|---|---|---|---|
| year_code | text | PK | no |  |
| kuali_pid | text | PK | no |  |
| node_no | integer | PK | no |  |
| position | integer | PK | no |  |
| course_full | text |  | no |  |
| credits | numeric(4,2) |  | yes |  |

## ref.subject

Faculty-qualified subject codes (e.g. AP/ANTH) and their calendar names.

| Column | Type | Key | Null | Description |
|---|---|---|---|---|
| year_code | text | PK | no |  |
| subject_code | text | PK | no |  |
| description | text |  | yes |  |

## rules.bucket_rule

Hand-checked rules for free-text requirements (rules/buckets.yaml), with sources in spec.

| Column | Type | Key | Null | Description |
|---|---|---|---|---|
| bucket_id | text | PK | no |  |
| name | text |  | no |  |
| match_text | text |  | no |  |
| spec | jsonb |  | no |  |
| updated_at | timestamp with time zone |  | no |  |

## rules.rule_list

A reference list a rule depends on (rules/lists.yaml), e.g. foundational_science. checked_on = when the source was last verified.

| Column | Type | Key | Null | Description |
|---|---|---|---|---|
| list_name | text | PK | no |  |
| kind | text |  | no |  |
| description | text |  | no |  |
| source | text |  | no |  |
| checked_on | date |  | no |  |
| updated_at | timestamp with time zone |  | no |  |

## rules.rule_list_item

Items of a reference list. set: item_key only; mapping: key -> value; multimap: one row per value.

| Column | Type | Key | Null | Description |
|---|---|---|---|---|
| list_name | text |  | no |  |
| item_key | text |  | no |  |
| item_value | text |  | no |  |

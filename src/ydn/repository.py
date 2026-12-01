"""Read side of the warehouse: the SQL the API runs, against any DB-API connection (psycopg in production).

The API loads one calendar year at a time into memory (reference data changes weekly at most), so a request
never waits on the database: the degree check is pure computation over that snapshot.
"""
from __future__ import annotations

from . import reference
from .warehouse import snapshot

QUERIES = {
    "years": "SELECT year_code, loaded_at, programs, courses FROM api.year_summary ORDER BY year_code",
    "rule_lists": "SELECT list_name, kind, item_key, item_value FROM api.rule_list_rows ORDER BY list_name, item_key",
    "bucket_rules": "SELECT spec FROM rules.bucket_rule ORDER BY bucket_id",
    "courses": "SELECT course_full, title, credits, description, prereq_raw, prereq, gen_ed_flag, kuali_pid, origin_year "
               "FROM ref.course WHERE year_code = %(year)s ORDER BY course_full",
    "equivalences": "SELECT course_full, other_course_full, kind FROM ref.course_equivalence "
                    "WHERE year_code = %(year)s ORDER BY 1, 2, 3",
    "subjects": "SELECT subject_code, description FROM ref.subject WHERE year_code = %(year)s ORDER BY 1",
    "programs": "SELECT kuali_pid, program_code, title, faculty_name, credential, policy FROM ref.program "
                "WHERE year_code = %(year)s ORDER BY title",
    "requirements": "SELECT kuali_pid, node_no, parent_node_no, position, kind, mode, label, rule_id, credits, rule_text "
                    "FROM ref.requirement WHERE year_code = %(year)s ORDER BY kuali_pid, node_no",
    "requirement_courses": "SELECT kuali_pid, node_no, position, course_full, credits FROM ref.requirement_course "
                           "WHERE year_code = %(year)s ORDER BY kuali_pid, node_no, position",
    "chunks": "SELECT source, section, body, url FROM ref.calendar_text WHERE year_code = %(year)s "
              "ORDER BY source, section, chunk_no",
    "latest_run": "SELECT max(run_id) FROM ops.pipeline_run WHERE status = 'succeeded'",
    "ping": "SELECT 1",
}


def fetch(conn, name: str, **params) -> list[tuple]:
    with conn.cursor() as cur:
        cur.execute(QUERIES[name], params)
        return [tuple(r) for r in cur.fetchall()]


def latest_run(conn) -> int | None:
    """Id of the newest successful pipeline run: the API reloads its cache when this changes."""
    return fetch(conn, "latest_run")[0][0]


def years(conn) -> list[dict]:
    return [{"year": y, "loaded_at": str(t), "programs": p, "courses": c} for y, t, p, c in fetch(conn, "years")]


def rules_document(conn) -> dict:
    """Bucket rules + reference lists, the same document the static site gets as rules.json."""
    import json
    specs = [s if isinstance(s, dict) else json.loads(s) for (s,) in fetch(conn, "bucket_rules")]
    return {"buckets": specs, "lists": reference.from_rows(fetch(conn, "rule_lists"))}


def year_documents(conn, year: str) -> dict:
    """Everything the engine needs for one calendar year."""
    q = {name: fetch(conn, name, year=year) for name in
         ("courses", "equivalences", "subjects", "programs", "requirements", "requirement_courses", "chunks")}
    return snapshot(year, **q)

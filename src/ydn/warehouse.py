"""The Postgres warehouse: staging files in, engine snapshots out.

    pipeline (Kuali -> SQLite)  --stage()-->  CSV files  --db/load.sh-->  Postgres (ref, rules, ops)
    Postgres rows  --snapshot()-->  the same documents the engine and the static site use

Everything here is plain Python (no database driver), so it is unit-tested without a server; the SQL side
(db/load.sql) is tested against a real Postgres in CI.
"""
from __future__ import annotations

import csv
import json
from pathlib import Path

from . import reference

STAGING_FILES = {
    "calendar_year": ["year_code", "kuali_catalog_id", "starts_on", "ends_on"],
    "subject": ["year_code", "subject_code", "description"],
    "course": ["year_code", "course_full", "course_key", "faculty_code", "subject", "number", "level", "credits",
               "title", "description", "prereq_raw", "prereq", "gen_ed_flag", "kuali_pid"],
    "course_equivalence": ["year_code", "course_full", "other_course_full", "kind"],
    "program": ["year_code", "kuali_pid", "program_code", "title", "faculty_name", "credential", "policy"],
    "requirement": ["year_code", "kuali_pid", "node_no", "parent_node_no", "position", "kind", "mode", "label",
                    "section", "rule_id", "credits", "rule_text"],
    "requirement_course": ["year_code", "kuali_pid", "node_no", "position", "course_full", "credits"],
    "calendar_text": ["year_code", "source", "section", "chunk_no", "body", "url"],
    "rule_list": ["list_name", "kind", "description", "source", "checked_on"],
    "rule_list_item": ["list_name", "item_key", "item_value"],
    "bucket_rule": ["bucket_id", "name", "match_text", "spec"],
}


def flatten_tree(tree: dict) -> tuple[list[dict], list[dict]]:
    """Rule tree (nested dicts) -> requirement rows (node_no, parent_node_no, ...) and requirement_course rows."""
    nodes, courses = [], []

    def visit(n: dict, parent: int | None, position: int):
        no = len(nodes)
        rid = n.get("rule_id", "")
        nodes.append({"node_no": no, "parent_node_no": parent, "position": position, "kind": n["kind"],
                      "mode": n.get("mode", "all") if n["kind"] == "group" else "all",
                      "label": n.get("label", ""), "section": rid.split(":", 1)[0] if ":" in rid else "",
                      "rule_id": rid, "credits": n.get("credits", 0) or 0, "rule_text": n.get("text", "")})
        for i, full in enumerate(n.get("courses", [])):
            code, _, cr = full.rpartition(" ")
            if "." in cr:
                courses.append({"node_no": no, "position": i, "course_full": code, "credits": float(cr)})
            else:
                courses.append({"node_no": no, "position": i, "course_full": full, "credits": None})
        for i, c in enumerate(n.get("children", [])):
            visit(c, no, i)

    visit(tree, None, 0)
    return nodes, courses


def build_tree(nodes: list[dict], courses: list[dict]) -> dict:
    """Inverse of flatten_tree."""
    by_no = {}
    for n in sorted(nodes, key=lambda n: n["node_no"]):
        d = {"kind": n["kind"], "label": n["label"], "rule_id": n["rule_id"]}
        if n["kind"] == "group":
            d.update(mode=str(n["mode"]), credits=float(n["credits"]), children=[])
        else:
            d.update(credits=float(n["credits"]), text=n["rule_text"], courses=[])
        by_no[n["node_no"]] = (n, d)
    for c in sorted(courses, key=lambda c: (c["node_no"], c["position"])):
        cr = c.get("credits")
        by_no[c["node_no"]][1]["courses"].append(c["course_full"] + (f" {float(cr):.2f}" if cr not in (None, "") else ""))
    root = None
    for n, d in sorted(by_no.values(), key=lambda t: (-1 if t[0]["parent_node_no"] is None else t[0]["parent_node_no"],
                                                   t[0]["position"])):
        if n["parent_node_no"] is None:
            root = d
        else:
            by_no[n["parent_node_no"]][1]["children"].append(d)
    return root


def stage(con, out: Path, rules_dir: Path, years: list[str] | None = None) -> dict:
    """Write the staging CSVs from the pipeline's SQLite store. Returns row counts per file."""
    import yaml
    out.mkdir(parents=True, exist_ok=True)
    rows: dict[str, list] = {k: [] for k in STAGING_FILES}
    rejected = 0
    want = years or [y for (y,) in con.execute("SELECT year FROM catalogs ORDER BY year")]
    for y in want:
        cid, start, end = con.execute("SELECT catalog_id, start_date, end_date FROM catalogs WHERE year=?", (y,)).fetchone()
        rows["calendar_year"].append([y, cid, start, end])
        rows["subject"] += [[y, s, d] for s, d in con.execute("SELECT subject, description FROM subjects WHERE year=?", (y,))
                            if "/" in s]
        for (full, key, fac, subj, num, lvl, cr, title, desc, praw, pj, ej, xj, ge, pid) in con.execute(
                "SELECT course_full, course_key, faculty, subject, number, level, credits, title, description, prereq_raw, "
                "prereq_json, exclusions_json, crosslisted_json, gen_ed_flag, kuali_pid FROM courses WHERE year=?", (y,)):
            if "/" not in full or not fac:          # no faculty prefix: can't be keyed; counted, not loaded
                rejected += 1
                continue
            rows["course"].append([y, full, key, fac, subj, num, lvl, cr or 0, title, desc, praw, pj or None,
                                   "true" if ge else "false", pid])
            for kind, lst in (("exclusion", ej), ("crosslisted", xj)):
                for other in sorted(set(json.loads(lst or "[]"))):
                    if other != full:
                        rows["course_equivalence"].append([y, full, other, kind])
        for pid, code, title, fac, cred, tree, pol in con.execute(
                "SELECT pid, code, title, faculty, credential, rule_tree_json, policy_json FROM programs WHERE year=?", (y,)):
            rows["program"].append([y, pid, code, title, fac, cred, pol or "{}"])
            nodes, courses = flatten_tree(json.loads(tree))
            rows["requirement"] += [[y, pid, n["node_no"], n["parent_node_no"], n["position"], n["kind"], n["mode"],
                                     n["label"], n["section"], n["rule_id"], n["credits"], n["rule_text"]] for n in nodes]
            rows["requirement_course"] += [[y, pid, c["node_no"], c["position"], c["course_full"], c["credits"]]
                                           for c in courses]
        rows["calendar_text"] += [[y, s, sec, no, t, u] for s, sec, no, t, u in con.execute(
            "SELECT source, section, chunk_no, text, url FROM calendar_text WHERE year=?", (y,))]
    lists = yaml.safe_load((rules_dir / "lists.yaml").read_text())["lists"]
    rows["rule_list"] = [[n, s["kind"], s["description"], s["source"], str(s["checked"])] for n, s in lists.items()]
    rows["rule_list_item"] = [[n, k, v or ""] for n, k, v in reference.to_rows(lists)]
    buckets = yaml.safe_load((rules_dir / "buckets.yaml").read_text())["buckets"]
    rows["bucket_rule"] = [[b["id"], b["name"], b["match"], json.dumps(b, default=str)] for b in buckets]
    counts = {}
    for name, cols in STAGING_FILES.items():
        with open(out / f"{name}.csv", "w", newline="") as f:
            w = csv.writer(f)
            w.writerow(cols)
            w.writerows(rows[name])
        counts[name] = len(rows[name])
    counts["rejected_courses_without_faculty"] = rejected
    return counts


def snapshot(year: str, courses, equivalences, subjects, programs, requirements, requirement_courses, chunks) -> dict:
    """Database rows for one year -> the documents the engine loads (same shape as the static export).

    courses: (course_full, title, credits, description, prereq_raw, prereq(json|dict), gen_ed, kuali_pid, origin_year)
    equivalences: (course_full, other_course_full, kind)
    programs: (kuali_pid, program_code, title, faculty_name, credential, policy(json|dict))
    requirements: (kuali_pid, node_no, parent_node_no, position, kind, mode, label, rule_id, credits, rule_text)
    requirement_courses: (kuali_pid, node_no, position, course_full, credits)
    chunks: (source, section, body, url)
    """
    eq: dict[str, dict[str, list]] = {}
    for full, other, kind in equivalences:
        eq.setdefault(full, {"exclusion": [], "crosslisted": []})[kind].append(other)
    out = []
    for full, title, cr, desc, praw, pq, ge, pid, origin in courses:
        cr = float(cr or 0)
        pq = json.loads(pq) if isinstance(pq, str) else (pq or {})
        rec = {"c": f"{full} {cr:.2f}", "t": title, "cr": cr, "d": (desc or "")[:700], "pid": pid}
        if pq.get("clauses"):
            rec["pq"] = pq["clauses"]
        if pq.get("conditions"):
            rec["pc"] = pq["conditions"]
        if pq.get("min_grade"):
            rec["pg"] = pq["min_grade"]
        if praw:
            rec["pr"] = praw[:300]
        e = eq.get(full, {})
        if e.get("exclusion"):
            rec["ex"] = sorted(e["exclusion"])
        if e.get("crosslisted"):
            rec["xl"] = sorted(e["crosslisted"])
        if ge:
            rec["ge"] = 1
        if origin:
            rec["y"] = origin
            rec["t"] = f"{title} (listed in the {origin} calendar)"
        out.append(rec)
    nodes: dict[str, list] = {}
    for pid, no, parent, pos, kind, mode, label, rid, cr, text in requirements:
        nodes.setdefault(pid, []).append({"node_no": no, "parent_node_no": parent, "position": pos, "kind": kind,
                                          "mode": mode, "label": label, "rule_id": rid, "credits": cr, "rule_text": text})
    rcs: dict[str, list] = {}
    for pid, no, pos, full, cr in requirement_courses:
        rcs.setdefault(pid, []).append({"node_no": no, "position": pos, "course_full": full, "credits": cr})
    progs = {pid: {"code": code, "title": title, "faculty": fac, "credential": cred,
                   "tree": build_tree(nodes.get(pid, []), rcs.get(pid, [])),
                   "policy": json.loads(pol) if isinstance(pol, str) else (pol or {})}
             for pid, code, title, fac, cred, pol in programs if nodes.get(pid)}
    return {"courses": {"year": year, "courses": out, "subjects": dict(subjects), "offerings": {}, "offerings_year": None},
            "programs": progs,
            "chunks": [{"text": t, "source": s, "section": sec, "url": u or ""} for s, sec, t, u in chunks]}

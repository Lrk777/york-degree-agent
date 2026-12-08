"""Parse York's Kuali requirement HTML into a rule tree.

The calendar API returns each program's requirements as rendered HTML:

  <section><header><h2>General Education</h2> 18 Total Credits</header>
    <ul><div><span class=rules_groupHeader_..>Non-Science Requirement</span>
      <li><span>Complete all of the following</span>
        <ul><li data-test="ruleView-A.1.1"><div data-test="ruleView-A.1.1-result">
            Completed at least 12 credits from the following types of courses: ...

Leaf rules seen in the 2025-26 calendar:
  "Passed the following: <courses>"                       -> all_of
  "Earned at least N credits from the following: <list>"  -> credits_from
  "Completed at least N credits from the following types of courses: <text>"
        -> credits_from when the text is only course codes, otherwise bucket
           (free text such as non-science or electives; rules/*.yaml turns it into a filter)
  "A minimum of N credits must be at the 3000 level ..."  -> upper_level
  "As required for an overall total of at least N credits" -> total
  "Completed all courses from the following: <courses>"   -> all_of
  "Completed at least N courses from the following: ..."  -> choose-N group of one-course rules
  "Met the following conditions: <embedded rule set>"     -> group holding the embedded set's rules
  anything else                                           -> note
"""
from __future__ import annotations

import re
from typing import Optional

from bs4 import BeautifulSoup, Tag

from .codes import CourseCode, find_codes
from .tree import Node  # noqa: F401  (re-exported)

_NUM = r"(\d+(?:\.\d+)?)"


def _clean(s: str) -> str:
    return re.sub(r"\s+", " ", s or "").strip()


def _leaf(li: Tag, label: str) -> Node:
    rid = li.get("data-test", "").replace("ruleView-", "")
    res = li.find(attrs={"data-test": re.compile(r"-result$")}) or li
    text = _clean(res.get_text(" "))
    # Course codes: prefer link text (Kuali links each course), else parse the text.
    linked = [find_codes(_clean(a.get_text(" "))) for a in res.find_all("a")]
    courses = [c[0] for c in linked if c] or find_codes(text)

    if re.match(r"Met the following conditions", text, re.I):
        g = _embedded_rules(res, label, rid)
        if g is not None:
            return g

    m = re.match(r"Passed the following", text, re.I)
    if m:
        return Node("all_of", label, rid, courses=courses, text=text,
                    credits=sum(c.credits or 0 for c in courses))
    m = re.match(rf"Earned at least {_NUM} credits from the following", text, re.I)
    if m:
        return Node("credits_from", label, rid, credits=float(m.group(1)), courses=courses, text=text)
    m = re.match(rf"Completed at least {_NUM} credits from the following types of courses:?\s*(.*)",
                 text, re.I)
    if m:
        rest = m.group(2)
        if re.search(r"total of at least|which meet the faculty's degree", rest, re.I):
            tm = re.search(rf"(?:total of )?at least {_NUM} credits", rest, re.I)
            return Node("total", label, rid, credits=float(tm.group(1)) if tm else float(m.group(1)), text=rest)
        # "LE/EECS 2011 - Fundamentals of Data Structures (3.00)" is really a course rule;
        # "in science disciplines outside the major" or "additional elective credits" is a bucket.
        generic = re.search(r"\b(electives?|outside|areas?|level|disciplines?|approved|any|types?|"
                            r"different|non-?science|general education)\b", rest, re.I)
        if courses and not generic:
            return Node("credits_from", label, rid, credits=float(m.group(1)), courses=courses, text=text)
        return Node("bucket", label, rid, credits=float(m.group(1)), text=rest or text)
    m = re.match(r"Completed all courses from the following", text, re.I)
    if m and courses:
        return Node("all_of", label, rid, courses=courses, text=text, credits=sum(c.credits or 0 for c in courses))
    m = re.match(r"Completed at least (\d+) courses? from the following", text, re.I)
    if m and courses:
        # "n of these courses": a choose-n group of one-course rules, the same shape as
        # "Complete 1 of the following" > "Passed the following: <course>"
        return Node("group", label, rid, mode=m.group(1), text=text,
                    children=[Node("all_of", "", f"{rid}.{i + 1}", courses=[c], text=c.full,
                                   credits=c.credits or 0) for i, c in enumerate(courses)])
    m = re.search(rf"minimum of {_NUM} credits must be at the (\d)000 level", text, re.I)
    if m:
        return Node("upper_level", label, rid, credits=float(m.group(1)), text=text)
    m = re.search(rf"overall total of at least {_NUM} credits", text, re.I)
    if m:
        return Node("total", label, rid, credits=float(m.group(1)), text=text)
    return Node("note", label, rid, text=text)


def _embedded_rules(res: Tag, label: str, rid: str) -> Optional[Node]:
    """A "Met the following conditions: General Education - LA&PS" rule embeds a whole shared rule set (its own
    sections, groups and rules) inside one rule. Read each embedded set like a calendar section, so its
    rules are checked instead of the whole set becoming one unread note (FW22/23 general education)."""
    # the embedded sets themselves, not the course-set boxes nested inside them
    top = [s for s in res.find_all("section")
           if not any(p.name == "section" for p in s.parents if p is not res and res in p.parents)]
    if not top:
        return None
    g = Node("group", label=label, rule_id=rid, mode="all")
    for sec in top:
        header = sec.find("header")
        title = ""
        if header:
            t = header.find(attrs={"data-test": "courseSetTitle"})
            title = _clean((t or header).get_text(" ").replace("arrow_drop_down", ""))
        sub = Node("group", label=title, mode="all")
        for ul in sec.find_all("ul"):
            li = ul.find_parent("li")
            if li is None or sec not in li.parents:      # this set's top-level lists only
                sub.children.extend(_parse_list(ul))
        if sub.children:
            g.children.append(sub)
    if not g.children:
        return None
    # the embedded set has its own rule ids ("A.1", "B.1"): keep them unique under this rule
    for n in g.walk():
        if n is not g and n.rule_id:
            n.rule_id = f"{rid}/{n.rule_id}"
    return g


def _group_from_li(li: Tag, label: str) -> Optional[Node]:
    span = li.find("span", recursive=False)
    head = _clean(span.get_text(" ")) if span else ""
    m = re.match(r"Complete (all|\d+) of the following", head, re.I)
    if not m:
        return None
    g = Node("group", label=label, mode=m.group(1).lower())
    ul = li.find("ul", recursive=False)
    if ul is not None:
        g.children = _parse_list(ul)
    return g


def _parse_div(div: Tag, label: str = "") -> list[Node]:
    """A heading block: its own header span, then rules and, sometimes, further heading blocks.
    Kuali nests them, e.g. "Program Core" > "The program core is defined as ..." > the rules (Computer
    Science BSc). Reading only the block's direct rules used to drop everything one level down."""
    hdr = div.find("span", class_=re.compile(r"rules_groupHeader"), recursive=False)
    own = _clean(hdr.get_text(" ")) if hdr else ""
    # a short header names the block; a long one is a description of the block named above it
    if own and (not label or len(own) <= 60):
        label = own
    out: list[Node] = []
    for child in div.find_all(["div", "li"], recursive=False):
        if child.name == "div":
            out.extend(_parse_div(child, label))
        else:
            out.append(_parse_li(child, label))
    return out


def _parse_list(ul: Tag) -> list[Node]:
    out: list[Node] = []
    for child in ul.find_all(["div", "li"], recursive=False):
        if child.name == "div":
            out.extend(_parse_div(child))
        else:
            out.append(_parse_li(child, ""))
    return [n for n in out if n is not None]


def _parse_li(li: Tag, label: str) -> Optional[Node]:
    if li.get("data-test", "").startswith("ruleView-"):
        return _leaf(li, label)
    g = _group_from_li(li, label)
    if g is not None:
        return g
    # plain list item (e.g. a bare course) – treat as note so nothing is lost
    return Node("note", label, text=_clean(li.get_text(" ")))


def parse_requirements(html: str) -> Node:
    """Whole program → root group with one child group per calendar section."""
    soup = BeautifulSoup(html or "", "html.parser")
    root = Node("group", label="Program", mode="all")
    for sec in soup.find_all("section"):
        if sec.find_parent("li") is not None:     # a course-set box or embedded rule set inside a rule
            continue
        h2 = sec.find("h2")
        name = _clean(h2.get_text(" ")) if h2 else "Requirements"
        total = None
        header = sec.find("header")
        if header:
            m = re.search(rf"{_NUM}\s*Total Credits", _clean(header.get_text(" ")))
            total = float(m.group(1)) if m else None
        group = Node("group", label=name, mode="all", credits=total or 0.0)
        for ul in sec.find_all("ul", recursive=True):
            if ul.find_parent("li") is None:      # top-level lists of this section only
                group.children.extend(_parse_list(ul))
        # Kuali rule ids repeat across sections ("A.1" appears several times): make them unique.
        for n in group.walk():
            if n.rule_id:
                n.rule_id = f"{name}:{n.rule_id}"
        root.children.append(group)
    return root


# ---------------------------------------------------------------- program-level rules ("policy")
POLICY_FIELDS = {"graduation": "graduationRequirements", "continuing": "continuingRequirements",
                 "residency": "universityWideRequirement"}


def parse_substitutes(html: str) -> dict[str, list[list[str]]]:
    """A program's "Course Substitutes" table -> {required course key: [[course, ...], ...]}.

    Each alternative is a set of courses that together replace the required one:
      HH/PSYC 2020 6.00 | AP/ECON 2500 3.00 and AP/ECON 3500 3.00 / HH/PSYC 2021 3.00 and HH/PSYC 2022 3.00 ...
    Lines without "and" list single-course alternatives ("AK/PSYC 2410 6.00, GL/PSYC 2510 6.00")."""
    out: dict[str, list[list[str]]] = {}
    if not html or "substitut" not in html.lower():
        return out
    soup = BeautifulSoup(html, "html.parser")
    for table in soup.find_all("table"):
        if "substitut" not in table.get_text(" ").lower():
            continue
        for tr in table.find_all("tr"):
            tds = tr.find_all("td")
            if len(tds) < 2:
                continue
            req = find_codes(_clean(tds[0].get_text(" ")))
            if not req:
                continue
            for br in tds[1].find_all("br"):
                br.replace_with("\n")
            for p in tds[1].find_all("p"):
                p.insert_after("\n")
            alts = []
            for line in tds[1].get_text("").split("\n"):
                line = re.sub(r"PROGRAM COURSE.*$", "", _clean(line), flags=re.I)
                codes = find_codes(line)
                if not codes:
                    continue
                if re.search(r"\band\b", line, re.I):
                    alts.append([c.full for c in codes])
                else:
                    alts += [[c.full] for c in codes]
            if alts:
                out.setdefault(req[0].key, []).extend(a for a in alts if a not in out.get(req[0].key, []))
    return out


def program_policy(spec: dict, detail: Optional[dict] = None) -> dict:
    """Program-wide rules the requirement tree doesn't carry: graduation and continuing (GPA) rules, the
    residency rule, and the course substitutes table. Plain text (rules) + parsed substitutes."""
    detail = detail or {}
    out = {}
    for key, field in POLICY_FIELDS.items():
        html = spec.get(field) or detail.get(field) or ""
        txt = _clean(BeautifulSoup(html, "html.parser").get_text(" ")) if html else ""
        if txt:
            out[key] = txt
    subs = parse_substitutes(spec.get("additionalNotes") or detail.get("additionalNotes") or "")
    if subs:
        out["substitutes"] = subs
    return out

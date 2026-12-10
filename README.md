# Degree Navigator (working name): an unofficial degree planner for York University

**Live:** https://lrk777.github.io/york-degree-agent/ (published by GitHub Actions)

Four steps: pick your entry year and program, choose your stream or option first (or let it suggest one
from your courses), upload your grade report (PDF, screenshot, photo, CSV or text; several files at once),
check what was read, and see:

- **done vs still to do**: green for requirements and courses done, red for what's left, with the exact courses
  to take and links to each course's Fall/Winter and Summer timetable page (sections and instructors) and to
  Rate My Professors for York
- **equivalent courses**: a cross-listed course or a course credit exclusion fills the requirement, marked so you
  can confirm it (e.g. EECS 1028 for MATH 1019)
- **where you stand**: every requirement marked done, in progress, still needed, or *ask an advisor*
- **graduation rules**: the program-wide rules from the calendar (grade point average to graduate and to
  continue, credits taken at York, upper-level credits, minimum grades), with your estimated average if you
  enter letter grades; rules the tool can't read are listed as *not checked*, never skipped
- **transfer credits**: courses from another school, AP, IB or A-levels, including generic credit like `ECON 1XXX`
- **which courses count**: for each open requirement, real courses from any faculty or subject code, why
  each one counts, whether you meet the prerequisites, and whether it also
  helps another requirement (e.g. a 3000-level elective that also fills upper-level credits)
- **does this course count?**: type any course and see every requirement it would or wouldn't fill
- **a summary for your advisor**: what looks open and which rules need a human answer
- **an optional AI assistant**: answers questions only through the tools above, using your own Anthropic key

> Not affiliated with York University. The Academic Calendar for the year you entered your program is
> the official source; this tool can be wrong. Confirm decisions with your Faculty's advising office.

## Why

Requirements are spread across the Academic Calendar (one version per year), program checklists,
faculty general-education pages and course pages. Elective and breadth rules mix subject codes,
faculties and levels. Students must follow *the calendar of the year they entered*. York's Degree
Progress Report covers single-major programs only.

## How it works

```
York calendar API (Kuali: one catalog per year, ~10k courses, ~155 programs)  ─┐
York Courses Website (2026–27 term offerings)                                  ─┼─► pipeline (GitHub Actions, weekly)
                                                                               ─┘      │  SQLite → data-quality checks → JSON
                                                                                       ▼
                     web page (GitHub Pages) ── Pyodide runs the same Python engine in the browser
                     transcript never leaves the tab   ── rules engine → course finder → optional AI agent (tools only)
```

| Part | What it does |
|---|---|
| `kuali.py`, `pipeline.py` | Public calendar API client: 1 request/s, retries with backoff, disk cache, re-fetches a course only when its version id changes; idempotent SQLite upserts; a missing course is logged, not fatal |
| `offerings.py` | Term offerings from the York Courses Website's stateless per-course URL; polite, cached, sharded |
| `transcript.py` | Reads a course list in any layout: finds every course code, then the credits, grade and session around it. York's grade report (section letter after the credits, `F NCR`, blank grade = in progress), session headings, wrapped titles, CSV with any column order, transfer credit (`1XXX`), OCR slips (`MATH 1O13`, `At` → A+, `3,0`, `APIHIST`). Repeats: the latest attempt counts; W/NCR never replace a real attempt |
| `web/ocr.js` | In the browser: text PDFs read with pdf.js; scanned PDFs and screenshots cleaned (dark mode, table borders erased, upscaled) and read with Tesseract.js |
| `codes.py` | One key for `SC/MATH2030 Cr=3.00 EN`, `SC/MATH 2030 3.00`, `SC MATH 2030`, `MATH 2030` |
| `reqparse.py`, `tree.py` | Program requirement HTML → rule tree (`all_of`, `credits_from`, free-text `bucket`, `upper_level`, `total`, `note`) |
| `freetext.py` | Interprets free-text rules ("additional credits at the 3000 or 4000 level in anthropology", "outside the major", "non-MATH credits", "free electives", "science disciplines outside the major") into course filters, using the section, the program's major subject and York's 229 subject names. Unknown wording or lists we don't have (approved general-education lists, language groups) → *ask an advisor*, never a guess |
| `rules/buckets.yaml` | Hand-checked rules with sources (Faculty of Science non-science requirement, science breadth) |
| `audit.py` | Deterministic audit: named courses → lists → free-text rules (electives last) → upper-level and total credits; streams; repeats (latest attempt counts); pass/fail; 2-area rule; major subject inferred and editable |
| `suggest.py` | Course finder + "does it count?" with prerequisite, exclusion, double-count and offering checks |
| `webapi.py` planning | **Plan your next terms**: courses per term, each one's prerequisites checked against passed courses and *earlier* planned terms (same-term prerequisites flagged), then the program re-checked with the plan done. **What if I switched programs?**: the same courses against a second program, side by side. **Look up a course**: prerequisites against your courses, exclusions, the courses it leads to, and where it would count. **Can I take it?**: every course in the calendar year sorted by whether your courses meet its prerequisites. **GPA**: York's 9-point scale and the average needed to reach a target. Plans are downloaded as a file, never stored |
| `retrieval.py` | Pure-Python TF-IDF search scoped to the student's calendar year |
| `agent.py`, `webapi.py` | Tool-using assistant (4 tools) and the JSON API the page calls |
| `export.py` | Per-year JSON for the page, plus a **coverage report**: share of all program rules the engine can check |

## Platform (v1)

The same engine also runs behind a backend, so it can serve many students at once and be handed over:

| Layer | What |
|---|---|
| Warehouse | Postgres 16; DDL as versioned migrations (`db/migrations`), roles (`ydn_etl` writes, `ydn_api` reads), read views (`api.*`), [data dictionary](docs/data-dictionary.md) |
| Pipeline | Kuali -> SQLite cache -> staging CSV -> `db/load.sh` (one transaction, idempotent, data-quality checks, run log in `ops.*`) |
| Rule data | `rules/buckets.yaml`, `rules/lists.yaml` (sources + check dates) loaded into `rules.*`: no lists in the code |
| API | FastAPI in Docker (`backend/`), stateless, calendar years cached in memory, per-request isolation, `/docs` (OpenAPI) |
| CI | lint, unit, integration against Postgres, API contract tests, image build, 500-user load test with a p95 budget |
| Docs | [architecture](docs/architecture.md), [ADRs](docs/adr), [runbook](docs/runbook.md), [contributing](CONTRIBUTING.md) |

Run it: `docker compose up --build`, then open http://localhost:8080/docs. The backend is not hosted; the live page
runs the same engine in the browser, so no server ever holds a student's grades.

## Transcript reader: how it was tested

No real transcripts are in this repo. `tests/transcript_gen.py` makes synthetic students (retakes, withdrawals,
NCR, summer, transfer credit, in-progress) in 12 layouts, with an answer key, then `tools/eval_reader.py` and
`tools/eval_ocr.py` score the reader.

| Input | Rows checked | Courses found | Wrong extras | Grade right |
|---|---|---|---|---|
| Text and CSV, 12 layouts, clean and noisy (960 transcripts) | 21,052 | 100% | 0 | 100% |
| Screenshots rendered and OCR'd (24 images: web table, York-style bordered table, dark mode, 1x and retina) | 554 | 99.3% | 0 | 99.3% |

The `Check what we read` table lets the student fix anything before the check runs.

## How a release is checked

Every change runs CI (lint, unit tests including real calendar sentences, Postgres integration, API image, a
500-user load test). Changes to how rules are read are also checked against every program in every calendar
year before release: the old and new engines run the same test students (an empty record, a typical one, and a
messy one with transfer credit, a repeat, a failure, a withdrawal, NCR and unknown codes), every page function
is called, and the differences are reviewed by hand. A completeness check compares every course code linked in
York's requirement pages with the published data (97.6% in checked rules, 2.3% in notes shown as "not checked",
under 0.01% missing). These checks stopped a crash on 4 programs and found rules missing from about a third of
program versions in December 2026; both were fixed. Results: [evaluation](docs/evaluation-2026-12-01.md).

## Use it from Claude or another AI assistant (MCP)

Degree Navigator also runs as an [MCP](https://modelcontextprotocol.io) server, so Claude (or any MCP client)
can check a degree for you in a chat. It uses the same engine and the same weekly data as the website.

| Tool | What it does |
|---|---|
| `list_years` | Calendar years covered and the date the data was rebuilt |
| `search_programs` | Find a program by name; returns its `program_id` and York calendar link |
| `get_program` | The program's requirements as the calendar states them |
| `audit_degree_public` | Check a list of courses: credits done, every requirement still to do, graduation rules |
| `does_course_count` | Would a course count, and toward which requirement |
| `get_course` | One course: prerequisites (checked against completed courses if given), exclusions, the courses it leads to |
| `check_plan` | A term-by-term plan: prerequisites in order, and what the plan finishes |
| `compare_programs` | What-if: the same courses against two programs |

Every answer carries `citation_url` (the program's page in York's Academic Calendar), `data_as_of` and an
"unofficial, confirm with your advising office" note, plus structured JSON with a text fallback. The tools are
stateless: course lists are checked and forgotten, nothing is stored or logged.

Run it on your own computer (no account, nothing to host):

```bash
git clone https://github.com/Lrk777/york-degree-agent && cd york-degree-agent
pip install -r requirements.txt "mcp>=2.3,<3"
claude mcp add degree-navigator -e PYTHONPATH=$PWD/src -- python3 -m ydn.mcp_server   # Claude Code
```

For the Claude desktop app, add the same command under `mcpServers` in its config file with
`"env": {"PYTHONPATH": "<repo>/src"}`. Set `YDN_DATA` to a folder to use locally built data instead of the
published files. Machine-readable summary for AI tools: [`llms.txt`](https://lrk777.github.io/york-degree-agent/llms.txt).

## Privacy

The transcript is read inside the browser tab. Student numbers, names, emails and addresses are removed
first; nothing is uploaded or stored. With the optional assistant, questions and tool results go only to
Anthropic, using the student's own key. Tests use made-up students.

## Limits (honest list)

- **Accuracy hasn't been measured against real advisor audits.** "Checked automatically" means the tool could
  read the rule, not that the answer is right. Confirm with your advisor before you enrol or apply to graduate.
- Some rules can't be read automatically (unusual wording, rules that depend on your minor, averages within the
  major or a certificate, enrolment rules). They are listed as *ask an advisor* or *not checked*.
- Averages are estimates from the letter grades you type in; your official GPA is on your York record.
- Minors and double majors: the second program isn't combined yet.
- Prerequisites with non-course conditions ("24 credits completed", "permission of the instructor") are
  shown for a human check.
- Transfer credit is read (including generic credit like `ECON 1XXX`) and counted against residency, but
  petitions and course substitutions granted to you personally aren't known to the tool.
- Term offerings and instructors aren't shown in the page. York's Courses Website sits behind bot protection,
  and the pipeline doesn't try to get around it, so each course links to its York timetable page (Fall/Winter
  and Summer) and to Rate My Professors instead.
- Calendars: York's online calendar starts with 2022-23, so earlier entry years aren't available. Some
  programs (e.g. Data Science BSc) start later than 2022-23.

## Run locally

```bash
pip install -r requirements.txt
pytest -q                                                    # offline tests
PYTHONPATH=src python -m ydn.cli sync --years FW25/26 --programs all
PYTHONPATH=src python -m ydn.cli export --out site/data
```

# Buyer's evaluation, 1 December 2026, and what changed

A test of the live site and the platform code written from a York reviewer's point of view ("would York buy
this?"). Students were synthetic; every result was checked against the official calendar entry.

## Findings and fixes

| # | Finding | Fix | Test |
|---|---|---|---|
| C1 | A requirement could show **done** when it wasn't: HH/PSYC 2021 (3 cr) filled HH/PSYC 2020 (6 cr) through a course credit exclusion. | An exclusion only stands in for a course worth no more credits. Each program's own course substitutes table (e.g. 2021 **and** 2022, or ECON 2500 **and** 3500) is read and applied. | `test_half_of_a_two_course_substitute_is_not_done`, `test_program_substitutes_table_is_used` |
| C2 | Graduation rules were silently skipped: cumulative GPA, year-level GPA to stay in Honours, residency, upper-level notes, minimum grades. | New program-wide rules (`ref.program.policy`, migration V003) and `audit.degree_checks`. Every binding note the tool can't read is listed as **not checked**. | `test_gpa_to_graduate_and_to_continue`, `test_residency_counts_transfer_credits`, `test_upper_level_note_is_checked`, `test_unhandled_binding_notes_are_listed_not_hidden` |
| C3 | The coverage figure left calendar notes out. | Binding notes now count; unreadable ones count as not checked. The page says checked automatically isn't checked correctly. | coverage in `export.py` |
| C4 | Dropping grades would make GPA rules impossible. | The page shows a result (passed, in progress, failed, withdrawn, NCR, transfer); a letter grade is optional and used only to estimate the average. | `test_gpa_unknown_without_letter_grades` |
| H1 | "Credits outside the major may be used to fulfil upper-level credits" was read as a 3000/4000 filter; "3000 level or 4000 level" was read as 3000 only. | Permission clauses are not filters; both level spellings read correctly. | `test_permission_clause_is_not_a_level_filter`, `test_3000_level_or_4000_level_reads_both_levels` |
| H2 | Searching "psychology" showed only Glendon bilingual programs. | Ranked search (the program name first), faculty shown on every result, more results. | page |
| H3 | Transfer credits were flagged as misread codes. | Transfer credits are recognised; a transfer-credit step asks directly; residency is checked. | page, `test_residency_counts_transfer_credits` |
| H4 | The phone layout overflowed. | Tables scroll inside their box; long text wraps. | page |
| H5 | Accessibility gaps (labels, announcements, H1, contrast). | Labels on every field, live regions, H1, keyboard-operable steps, focus outlines, contrast fixed. | page |
| H6 | Outside libraries loaded with no integrity check and no CSP. | Subresource Integrity on Pyodide, pdf.js and Tesseract.js; a Content-Security-Policy. | page |
| H7 | The AI chat's data use wasn't disclosed. | The page says what the chat sends and where; calendar text loads only when the chat is used. | page |
| M1 | Unpinned dependencies with deploy rights. | Pinned Python packages and action commits; only the deploy job can publish. | workflows |
| M2 | API: no rate limit; size check trusted a header; raw transcript endpoint open. | Per-address rate limit, Content-Length required on bodies, transcript endpoint off by default, `DATABASE_URL` required. | `backend/tests/test_api.py` |
| M4 | An equivalent course appeared twice. | Each course shows once per requirement. | `test_equivalent_is_not_shown_twice` |
| M5 | Timetable links hard-coded 2026. | The academic year is worked out from today's date. | page |

## Still open
* An answer key of real, anonymised audits from advisors (the only way to measure correctness).
* A full-calendar load test; WCAG 2.0 AA audit with a screen reader; a privacy review by York.
* Averages within the major, certificate GPAs and enrolment rules are listed as not checked.

## Release check, 2 December 2026

Run on the live site with the deployed engine and data.

* **Every program, every calendar year:** 4,974 programs (FW22/23 865, FW23/24 1,170, FW24/25 986, FW25/26 986,
  FW26/27 967), 0 errors. Each program was checked with three made-up students (an empty record, a typical
  record, and a messy one with transfer credit, a repeated course, a failure, a withdrawal, NCR, an in-progress
  course and unknown codes), and every function the page calls was exercised (stream options, reading the
  courses, the check, the advisor summary, the "what counts where" list; course lists, stream suggestion and
  "does it count" on every tenth program).
* **Rules the tool can't list courses for** (it answers "ask an advisor" instead of guessing): 105 of the
  ~500 first general requirements sampled.
* **Speed:** about 0.1–0.2 s of engine time per program for the three students together; the slowest single
  step a student waits for is about 0.6 s (the full course list for a broad elective rule).
* **Page load:** ready in 5.6 s with a warm browser cache; about 6 s on a first visit on a fast connection
  (all downloads took 0.8 s); the page says 5–15 seconds. Pyodide startup (about 2 s) and reading the
  calendar (about 1.2 s) are the main costs.
* **Failure handling:** a failed calendar download now shows what failed and recovers when the year is
  picked again (tested on the live page by blocking one download).
* **Crash found and fixed before release:** the rule-reading changes crashed on 4 programs ("6.00 credits
  from SOSC … at the 3000 level or above"); fixed in #4 and re-checked.

## Completeness check and fixes, 4–8 December 2026

A student reported that the checker "doesn't work for all programs". The 2 December release check only looked
for crashes, so it could not see rules that were silently missing. A completeness check was added: every course
code linked in York's requirement pages (read from the calendar API at 1 request/second) must appear in the
published data, either in a rule the checker evaluates or in a note it shows as "not checked".

**What it found and what was fixed**

| # | Problem | Scale | Fix |
|---|---|---|---|
| #8 | A heading block inside another heading block was skipped (e.g. Computer Science BSc Honours: "Program Core" › description › rules, so the whole core was missing). | 120 of 1,168 FW23/24 program versions in 44 programs; 412 program versions over 5 years got courses back (10,210 course entries). | Heading blocks are read at any depth. |
| #9 | "Met the following conditions: General Education - LA&PS" embeds a whole shared rule set in one rule; it became one unread note. "Completed all / at least N courses from the following" were notes too. | 1,644 program versions over 5 years got courses back into checked rules (317,092 course entries), e.g. LA&PS general education in FW22/23 and FW24/25–FW26/27, Engineering and Biochemistry course lists in FW23/24. | Embedded rule sets are read like calendar sections; the two course-count rules become an all-of rule and a choose-N group. |
| #10 | Program pages were cached forever, so York's later edits to published calendars never reached the site. | 6 FW22/23 programs differed from York's current pages. | Program pages are re-read on every build (about 155 requests per year); 4 of the 6 now match; the other 2 were changing on York's side during the check. |

**Final check on the live site (8 December 2026, data built 2026-12-08)**

* **Nothing lost:** old and new parsers run on the same York pages for all 4,975 program versions: 0 course
  codes lost.
* **Completeness:** 532,323 linked course codes; 519,801 (97.6%) are in rules the checker evaluates
  (FW22/23 98.1%, FW23/24 93.3%, FW24/25 98.2%, FW25/26 98.8%, FW26/27 98.8%); 12,492 (2.3%) are in notes shown as
  "not checked" (mostly "not taken any of the following" exclusions and "minimum grade of C+ in at least one of"
  rules); 30 (under 0.01%) are missing: zero-level practicum codes such as HH/PKIN 0761 in two certificates,
  which the course-code reader does not accept.
* **Every program, every year:** 4,974 programs × 3 test students = 14,922 checks, plus stream options, the
  "what counts where" list and the advisor summary for each: 0 errors. Engine time per check (sample of
  540 programs, no other load): median 19 ms, 95th percentile under 40 ms, slowest 150 ms.
* **Spot checks:** Computer Science BSc Honours (FW23/24) now lists the program core still to take (EECS 1019,
  1022, 2001, 2021, 2031, 2101, 3101, 3311, MATH 1090, 1310); Economics BA (FW22/23) now checks LA&PS general
  education (NATS 6 of 6 credits, social science 6 of 9).
* **Page load:** ready in 5.8 s.

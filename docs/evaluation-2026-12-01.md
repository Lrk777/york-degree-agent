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

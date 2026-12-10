# Product

<!-- impeccable:product-schema 1 -->

## Platform

web

## Users
York University undergraduates (every faculty, entry years FW22/23 to FW26/27) checking where they stand against their program's rules: before booking or between advisor appointments that keep getting rescheduled, when picking next term's courses, and when thinking about switching programs. Secondary: recruiters and interviewers who open the live site from the builder's portfolio.

## Product Purpose
An unofficial degree checker and planner built on York's public Academic Calendar. A student picks their program and entry year, uploads their own grade report (read in the browser, never uploaded), and sees what is done, what is left, which courses fill each elective and breadth rule, and notes to take to an advisor. Success: a student walks into an advisor meeting already knowing what to ask.

## Positioning
York's own Degree Progress Report covers only some single-major programs. Degree Navigator covers every program version in five calendar years, decides "met" with a deterministic rules engine (never an AI), lists unreadable rules as "ask an advisor" instead of guessing, and runs the whole engine in the student's browser, so the transcript never leaves the tab.

## Operating Context
Students use it on a laptop or phone, often late, with their York grade report (PDF or screenshot) open in another tab. Results are confirmed with a Faculty advising office. Inspiration for features and feel: scarletsync.app (a Rutgers planner), named by the builder as the reference to match and exceed; its brand (name, logo, crimson) is not ours.

## Capabilities and Constraints
- Degree check (requirements, streams, equivalents, transfer credit, graduation rules), every eligible course per elective rule, suggested next courses, course lookup, term-by-term plan with prerequisite ordering, what-if against another program, calendar-wide "can I take it" explorer, GPA on York's 9-point scale, optional bring-your-own-key AI assistant, advisor summary, MCP connector tools.
- No accounts, no York sign-in (never handles Passport York credentials), no cookies, no analytics; plans are downloaded as a file.
- No live seats, schedule builder or instructor data: York's timetable sits behind bot protection that is never bypassed; courses link to York's timetable and Rate My Professors instead.
- Static site on GitHub Pages; Python engine runs in the browser with Pyodide; strict Content-Security-Policy (self-hosted fonts and scripts only, plus the pinned CDN).

## Brand Commitments
- Name: Degree Navigator. Always labelled unofficial and "not a York University website".
- No York logos, crest, or York red as branding. No ScarletSync name, logo or crimson.
- Accent: electric orange (chosen by the builder 2026-12-10).
- Look: dark, bold, ScarletSync-style app (near-black ground, giant condensed headlines, icon rail, live prerequisite graph), pushed further (builder, 2026-12-10).

## Evidence on Hand
Real numbers come from the loaded calendar data (program versions, courses, prerequisite links) and from the project's test reports. No testimonials, user counts or endorsements exist; none may be invented.

## Product Principles
- The rules engine decides; the AI only explains.
- Show unknown as unknown: "ask an advisor" and "not checked" are answers, not failures.
- The student's file never leaves their browser.
- Every number on screen is computed from real calendar data.

## Accessibility & Inclusion
Keyboard reachable steps and views, visible focus, live regions for results, contrast at WCAG AA, 16px inputs on phones, reduced-motion respected.

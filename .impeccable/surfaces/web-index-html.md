---
version: 1
slug: "web-index-html"
primary_target: "web/index.html"
related_targets: []
---

# Surface: Degree Navigator web app (web/index.html)

Mode: Persuade for the home hero; Operate for every app view (check, plan, what-if, courses, GPA, ask, advisor).
Audience/job: York undergrads checking progress and planning terms; recruiters opening the live demo.
Action: find your program from the hero search, upload a grade report, see done/left; then plan.
Constraints: unofficial label always visible; no York or ScarletSync branding; CSP self-hosted assets; all existing features kept.

## Direction contract

THESIS: A degree is a graph of courses, so the page opens on the graph itself: York's real prerequisite chains drawn live behind a giant condensed headline. Refuses the category default of a form-first "upload your transcript" page with a stepper and white cards.

OWN-WORLD: Warm near-black ground (#0E0C0B) with two raised layers, hairline borders in warm white at 8%, one electric orange (#FF5B14) for actions, selection and the live path only. Anton for display and view titles, Fira Sans for all UI and data, Anonymous Pro only for course codes. Status vocabulary: green done, amber in progress, rose missing, violet ask-an-advisor, always with a text label.

STORY: The visitor sees their university's course web, understands it covers every program, finds their program in the hero search, lands in the check, gets done/left, then plans terms on a board, compares a switch, finds courses they can take now, and leaves with advisor notes.

FIRST VIEWPORT: Left icon rail (60px). Full-height canvas graph. Headline at ~9rem: "EVERY YORK PROGRAM." solid, "ONE CHECK." outlined, left-aligned at the lower third. Under it a working program search field with instant results and a secondary "Try a sample student". Below the fold edge: a ticker of live calendar numbers.

FORM: Pinned by the builder ("the front end should look like [ScarletSync] and more crazy"); seed: none (pinned), "i want you to replicate those features and the front end should look like and more crazy with the features". First surface confirmed by the builder (2026-12-10): "Big hero, then the app" (giant condensed headline over a live prerequisite graph you can hover, real stats ticker, then the icon-rail app).

Signature interaction: hover or tap a course node and every course that leads to it lights orange back to its roots; the term board recolours each course chip by prerequisite status as you drag it between terms.

FINISH: unreviewed and undocumented is unfinished; this build ends with the finish review, the verdict, DESIGN.md, and every shipping raster carrying its provenance

# 0004 No automated sign-in to York systems

Status: accepted (2026-11-30)

## Context
It was proposed that the tool sign in to York on the student's behalf to fetch their records and transfer credits.
That means handling Passport York credentials and automating pages protected against bots.

## Decision
The tool never asks for, stores or uses York credentials, and never automates York's sign-in or student systems.
Students download their own grade report and upload it; a transfer-credit step asks directly and reads the
transfer section of the file. If York IT ever approves an integration, it would use York's own single sign-on and
an official data feed, with York's agreement. It would plug in as one more way to produce the course list the
API already accepts, so nothing else would change.

## Consequences
* One extra step for students (download, then upload), with clear instructions in the page.
* No credential risk, and no dependence on York pages that can change without notice.

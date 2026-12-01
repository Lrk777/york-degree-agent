# 0003 Process and forget student data

Status: accepted (2026-11-30)

## Context
Grade reports are personal. Storing them would need consent, retention limits, deletion on request and security
reviews (FIPPA/PIPEDA), for no benefit to the core use: one check, now.

## Decision
Files are read in the browser. The API receives only a course list, uses it for one request and keeps nothing:
no student tables, no body logging, no analytics on course lists. The API returns no echo of the document.

## Consequences
* No accounts or saved checks. A student re-uploads to check again.
* Usage can be measured only by counts and timings (request logs), not by content.

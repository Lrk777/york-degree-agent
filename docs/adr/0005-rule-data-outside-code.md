# 0005 Rule data outside the code

Status: accepted (2026-11-30)

## Context
Approved general-education lists, lab-course lists and similar change independently of the code, and the people
who know them (advisors) aren't developers.

## Decision
Rule data lives in `rules/buckets.yaml` and `rules/lists.yaml` with a source and a `checked` date per list, is
reviewed through pull requests (CODEOWNERS), loaded into `rules.*` tables by the pipeline, and reaches the engine
through `ydn.reference.configure()`. The engine has no hard-coded lists.

## Consequences
* Changing a list is a data change with review, not a code change.
* Lists are not yet versioned per calendar year; when York changes one mid-way, add effective dates
  (planned: `effective_from` / `effective_to` on `rules.rule_list`).

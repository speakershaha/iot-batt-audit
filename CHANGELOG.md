# Changelog

## Unreleased

- Add software citation metadata, bilingual quick starts and explicit Python 3.12 and 3.13 CI coverage.

## 0.2.0 · 2026-12-12

- Added `audit-batch` and the Python function `audit_batch(path)`. Read UTF-8 CSV, count C1–C9 coverage and blockers, and export Markdown, JSON or standalone HTML. Exit codes distinguish comparable batches (0), completed audits with blocked rows (1) and errors (2).
- Added reviewer-declared conflicts, an audit-only `rf_only` boundary and a CSV duration option in days. The existing `audit-pair` command retains its exit behavior.
- Added three public-literature replays with DOI references, a reproducible sensitivity SVG and a standalone Chinese demo with six sliders and nine review prompts.
- Added `--version`, batch and literature regression tests, and a dependency-free Node check for the embedded demo script. Extended CI and documentation.
- Protected inputs against output paths pointing to the same file via a hard link.

## 0.1.0

- Introduced lifetime estimates, one-at-a-time sensitivity, pair checks, offline reports and three synthetic profiles.

# Schema Documentation (v8.4.1)

**Last Updated:** December 17, 2026

## Purpose

LC-TAA transforms publicly accessible litigation tracker data from Just Security into a canonical dataset for visualization and analysis through Streamlit.

As of v8.4, data is collected through structured JSON ingestion rather than browser based HTML web scraping.

## Source

**[Just Security Litigation Tracker](https://www.justsecurity.org/107087/tracker-litigation-legal-challenges-trump-administration/)**

**[Structured JSON Endpoint](https://www.justsecurity.org/wp-content/uploads/js-tracker/index.json)**

The JSON endpoint is publicly accessible but is not a guaranteed public API.

---

## Primary Data Artifact

### data/processed/cases.csv

- One row per source case record.
- Ten canonical columns.
- Encoding: UTF-8 with BOM (`utf-8-sig`).
- Consumed by the Streamlit dashboard.
- The original nine colun names and order are preserved.
- The 'outcome_group' column is appended a the tenth column.
- Legacy nine-column datasets are accepted for historical baseline comparison.
- Newly generated datasets must conform to the ten-column schema.

| Column | Type | JSON Source | Description |
|---|---|---|---|
| `case_name` | string | `name`, `court`, `dockets` | Case name, court and selected docket number when available |
| `case_url` | string (URL) | `dockets[].url` | Normalized primary docket URL, when available |
| `filings` | string | `filings[]` | Filing labels and available filing dates |
| `filed_date` | date (YYYY-MM-DD) | `filed` | Date the case was originally filed |
| `state_ags` | string | `state_ag[]` | State Attorney General participation classifications |
| `case_status` | string | `status` | Current case status as reported by the source |
| `issue_area` | string | `issue` | Top-level issue classification |
| `executive_action` | string | `topic` | Classification of the challenged government action |
| `last_case_update` | date (YYYY-MM-DD) | `last` | Most recent case update date reported by the source |
| `outcome_group` | string (enum) | 'group' | Source-defined case outcome classification: plaintiff, government, or neutral |

---

## Field Conventions

### Case Identification

- Source-provided case IDs are used to validate record uniqueness during ingestion.
- Source IDs are not currently stored in the production CSV.
- Case names and docket URLs are not assumed to be unique identifiers.
- Distinct source records sharing the same docket URL are retained.
- Primary dockets are prioritized. If no primary docket is designated, the first available docket record is selected.
- Missing primary docket URLs are not replaced with appeal URLs.

### URL Normalization

Recognized CourtListener docket URLs are normalized by:

- Removing unnecessary tracking and query parameters.
- Resolving recognized Google redirect wrappers.
- Correcting malformed HTML-encoded tracking suffixes.
- Normalizing HTTP to HTTPS.

Unrelated URLs are not rewritten.

### Date Formats

- `filed_date` and `last_case_update` use ISO calendar dates (`YYYY-MM-DD`).
- Invalid required date values cause ingestion to fail before publication.

### State Attorney General Classifications

The following source values are normalized to preserve historical compatibility:

| Source Value | Canonical Value |
|---|---|
| State A.G. Plaintiffs | State A.G. Plaintiffs |
| State Amicus Brief for Plaintiffs | Plaintiff-side State Amicus |
| State Amicus Brief for Defendants | Defendant-side State Amicus |
| State-Intervenor Plaintiff | State-intervenor-Plaintiff |
| State-Intervenor Defendant | State-intervenor-Defendant |

Multiple classifications are stored as comma-separated strings in a consistent order.

Historical nonbreaking spaces are preserved in the State Amicus labels.

### Issue Area and Executive Action

- Each source record contains one issue area and one topic classification.
- The JSON `topic` field maps to the existing `executive_action` column.
- Known truncated topic labels are restored through version-controlled normalization mappings.
- The source `directives` field is not currently included in the canonical CSV.

### Case Status

Case status values are retained from the upstream data source.

Status classifications are not independently interpreted or assigned by LC-TAA. Available status values may evolve as Just Security updates its tracker.

### Outcome Classification

Introduced in v8.4.1, `outcome_group` preserves Just Security's native outcome classification without independent interpretation by LC-TAA.

| Source Value | Dashboard Classification |
|---|---|
| `plaintiff` | Plaintiff Wins |
| `government` | Government Wins |
| `neutral` | Pending & Other |

The neutral classification includes pending decisions, mixed rulings, split outcomes, and closed cases without a clear winner.

Outcome classifications reflect the current reported status of each case and do not necessarily represent final legal judgments.

#### Dashboard Metric Definitions

- Total Cases = Plaintiff Wins + Government Wins + Pending & Other
- Plaintiff Win Rate = Plaintiff Wins / (Plaintiff Wins + Government Wins)
- Government Win Rate = Government Wins / (Plaintiff Wins + Government Wins)

Win rates exclude neutral classifications and are displayed as rounded percentages.

When no plaintiff or government wins exist within the selected dataset, both win rates are displayed as 0%.

All scorecard calculations respond dynamically to dashboard filters and keyword searches.

### Missing Values

Missing optional information is represented by an empty string.

Historical values are not automatically carried forward when absent from the current source.

---

## Supporting Data Artifacts

### data/processed/filters.json

Lookup file containing sorted, unique, nonempty filter values generated from the canonical dataset.

The existing JSON structure is preserved.

Example:

    {
      "State AGs": ["State A.G. Plaintiffs"],
      "Case Status": ["Decision Pending"],
      "Issue": ["Civil Liberties and Rights"],
      "Executive Action": ["Accessibility"]
    }

Actual filter values are generated dynamically from the current dataset.

### data/processed/last_run.txt

Records the local timestamp associated with the successful generation of the processed dataset.

Format: `YYYY-MM-DD HH:MM:SS`

The timestamp represents pipeline execution time, not the upstream source publication time.

---

## Data Integrity and Validation

The v8.4.1 ingestion pipeline includes:

- Source schema validation.
- Source-reported record count validation.
- Unique source case ID validation.
- Required field and date validation.
- Classification normalization.
- CSV and JSON round-trip validation.
- Historical regression reporting.
- Protection against unexpected decreases in case count.
- Staged file writes and rollback protection for ordinary file replacement failures.

Failed ingestion runs return a nonzero exit code, preventing automated GitHub synchronization through update.bat.

Individual file replacements are atomic, but the complete multi-file update is not a crash-proof transaction.

---

## Migration Validation

Validation results based on the December 15, 2026 source snapshot.

**Source version:** `2374d6b4bb26`

| Metric | Result |
|---|---|
| Historical dataset | 1,014 records |
| Source records retrieved | 1,015 |
| Unique source IDs | 1,015 |
| Issue areas | 12 |
| Executive action classifications | 163 |
| Historical records matched | 1,007 |
| Historical matching rate | 99.31% |
| Unmatched historical records | 7 |
| Executive action differences among matched records | 0 |
| Substantive State AG differences among matched records | 0 |
| Automated unit tests | 14/14 passed |
| Streamlit dashboard compatibility | Passed |

### v8.4.1 - Outcome Classification Validation

Validation results based on the December 17, 2026 source snapshot.

**Source version:** `228e7d266ac8`

**Source updated:** `2026-12-17T17:20:38+00:00`

| Metric | Result |
|---|---|
| Source records retrieved | 1,015 |
| Unique source IDs | 1,015 |
| Outcome group coverage | 100% |
| Plaintiff classifications | 332 |
| Government classifications | 169 |
| Neutral classifications | 514 |
| Total outcome classifications | 1,015 |
| Plaintiff win rate | 66% |
| Government win rate | 34% |
| Historical records matched | 1,011 |
| Historical matching rate | 99.61% |
| Unmatched historical records | 4 |
| Automated unit tests | 21/21 passed |
| Source-to-CSV outcome reconciliation | Passed |
| Local dashboard numerical reconciliation | Passed |
| Filtered scorecard validation | Passed |
| Legacy schema compatibility | Passed |

Outcome totals are validated dynamically against the retrieved source snapshot rather than hardcoded historical counts.

## Known Data Limitations

- Twenty-two previously populated filing entries are absent from the new upstream JSON.
- Three source records lack usable docket URLs.
- Seven historical records remain unmatched due to missing docket information or ambiguous case identities.
- Source formatting and classification labels may change over time.
- The structured JSON endpoint remains an external implementation dependency.

---

## Attribution

All source data is attributed to Just Security.

LC-TAA transforms structured case metadata for visualization and analysis and does not make independent legal or political judgments.

---

## Version History

### v8 — Legacy Schema

- Browser-based data collection using Playwright.
- Issue and executive action classifications extracted through repeated filter selection.

### v8.4 — Structured Data Ingestion Migration

- Replaced browser-based scraping with direct JSON ingestion.
- Introduced stronger normalization and data integrity validation.
- Preserved the existing nine-column canonical CSV schema.
- Retained compatibility with the Streamlit v8.3 dashboard.

### v8.4.1 - Outcome Classification Alignment

- Extended the canonical CSV schema from nine to ten columns.
- Added the source-defined `outcome_group` field.
- Replaced hardcoded dashboard outcome mappings with native source classifications.
- Introduced source-to-output outcome reconciliation.
- Renamed the Awaiting Ruling scorecard to Pending & Other.
- Preserved backward compatibility for historical baseline comparisons.
- Expanded automated unit test coverage from 14 to 21 tests.
- Preserved existing automation interfaces and supporting data artifacts.

### v8.4.1 - Windows Permission Compatibility

- Introduced platform-aware staging directory creation.
- Preserved normal Windows NTFS permission inheritance.
- Retained atomic file replacement and rollback protection.
- Validated file accessibility from non-elevated Windows sessions.

Future schema expansions will be versioned and evaluated for downstream compatibility.
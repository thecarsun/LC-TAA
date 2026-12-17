# LC-TAA (Legal Challenges against the Trump Administration Actions)
**Current Release:** v8.4.1 (12.17.26)
**Release Date:** December 17, 2026

**BACKGROUND/MOTIVATION**

It's hard to keep up with all the legal litigations and challenges against the Trump Administration's many actions.
I've been following the tracker created by [Just Security.Org](https://www.justsecurity.org/107087/tracker-litigation-legal-challenges-trump-administration/).

My motivation is to build a automated visual dashboard to help me keep track of all the cases/statuses/outcomes and to get
a better understanding of the trends in the different areas over time.


### WHAT

**This project will touch:**

- Structured data collection and ingestion
- Automated ETL (Extract, Transform, Load)
- Data normalization and integrity validation
- Change detection
- Data visualization and analytics
- Canonical data model
- Automated outputs (reports and dashboards)
- Automated scheduling and GitHub synchronization
- Unit and regression testing

**Ethical and Responsible Data Use**
- This project only uses **publicly available data** displayed on [Just Security.Org](https://www.justsecurity.org/107087/tracker-litigation-legal-challenges-trump-administration/) litigation tracker page
- Scraping, data collection is conducted with respect to the site terms of use AND checking with [robots.txt](https://www.justsecurity.org/robots.txt) to ensure compliance with their guidelines
- Please consider supporting the [Just Security.Org](https://www.justsecurity.org/donate/) if you find their work valuable
- Data is not republished as raw content; it is structured and automated for visualization and analysis
- This project does **not make legal or political judgments** about the content of cases
- Data used in this project is credited to [Just Security. Org](https://www.justsecurity.org/) as the original source of the tracker data
- Data is transformed into a structured dataset for visualization and analysis. Full case summaries and legal documents are not republished.

![robots.txt](https://github.com/thecarsun/LC-TAA/blob/main/images/robotstxt.png)


### PIPELINE

```
               +-------------+
               | Justice Org |
               +-------------+
                      |
                      v
        +---------------------------+
        | Python Ingestion - v8.4.1 |
        +---------------------------+
                      |
                      v
       +-----------------------------+
       | Data Normalization - v8.4.1 |
       +-----------------------------+
                      |
                      v
        +---------------------------+
        | Data Integrity Validation |
        +---------------------------+
                      |
                      v
+-----------+ +-------------+ +-------------+
| Cases.csv | | Filters.json| | Last run.txt|
+-----------+ +-------------+ +-------------+
                      |
                      v
             +----------------+
             |     GitHub     |
             +----------------+
                      |
                      v
   +--------------------------------------+
   | output to live dashboard (streamlit) |
   +--------------------------------------+
```


### TECH

**Depricated v8.4 - replaced with structured JSON ingestion**
**Web Scraping**

- Playwright (headless Chromium)
- Tried BeautifulSoup - did not obtain results desired

**Data Collection & Ingestion**
- Python
- urllib — HTTP data retrieval
- JSON — Structured source data

**Data Processing & Validation**
- Pandas
- Data normalization and schema validation
- Python uni test - automated unit and regression testing

**Visualization & Dashboard**
- Streamlit.io
- Plotly

**Automation & Version Control**
- Windows Task Scheduler
- Windows batch scripting
- Git/GitHub

### LEARNINGS

#### Legacy Implementation (Pre-v8.4)

- JustSecurity renders the table via JavaScript — requests/BeautifulSoup
  cannot see it; a headless browser (Playwright) works instead.
- GitHub Actions cloud IPs are blocked by some sites — scraping must run locally from my computer
  part of the automation will be scheduled to run locally.
- Python version matters — Playwright requires 3.9-3.12; avoid 3.13/3.14 *Note to self: remember this*.
- Playwright dependencies (playwright) must not be in requirements.txt for Streamlit Cloud.
- Filter values (Issue, Executive Action) are not table columns — they are
  stored in dropdown widgets and must be scraped separately per filter value.

#### General Engineering Learnings

- UTF-8 encoding must be declared explicitly (utf-8-sig) for cross-platform CSV compatibility. I had gone through many many
  painful hours troubleshooting this error and resulting in - grey hairs.
- Automation success is not the same as pipeline success. Windows Task Scheduler may report a successful run even when a Python subprocess fails,
  unless the batch script explicitly checks and propagates exit codes. Adding failure handling prevents incomplete scraping runs from being silently treated as
  successful updates.

#### v8.4 - Structured Data Ingestion

- External data sources can change without notice. Hardcoded HTML selectors introduce architectural dependencies that can break an otherwise functional pipeline.
- Investigate the underlying data source before attempting to repair a broken web scraper. Structured JSON ingestion can significantly reduce unnecessary browser automation and processing overhead.
- Successful data retrieval does not necessarily guarantee data integrity. Validate source-reported record counts, unique identifiers, required fields, and output schema before publishing.
- Historical regression testing is important when migrating between data sources, particularly when field formatting and classification labels change.
- Case names and docket URLs are not always reliable unique identifiers. Source-provided case IDs offer a more reliable way to validate record uniqueness.
- Missing upstream information should be documented rather than silently supplemented with potentially outdated historical data.
- Git worktrees provide isolated development and testing environments without disrupting an existing automated production pipeline.
- Backward compatibility allows significant architectural changes to be introduced without requiring unnecessary changes to downstream applications.

#### v8.4.1 - Outcome Classification and End-to-End Data Integrity

- Successful ingestion and accurate record counts do not necessarily guarantee accurate downstream analytics.
- Schema compatibility and semantic compatibility are different. A downstream application may continue to function while producing incorrect analytical results.
- Hardcoded classifications introduce unnecessary dependencies on upstream terminology and classification methodologies.
- Preserve source-defined classifications whenever available rather than independently interpreting source status descriptions.
- Source-to-CSV and CSV-to-dashboard numerical reconciliation should be mandatory acceptance criteria for data pipeline migrations.
- Dashboard validation should include both filtered and unfiltered metric calculations.
- New schema fields should be introduced with explicit migration handling and regression testing.
- Failed data reconciliation should prevent publication rather than silently produce inaccurate results.

### STATUS

Dashboard: Live at [LC-TAA](https://lc-taa.streamlit.app/)

Note: the dashboard is updated automatically at 8 AM Pacific Time

**Updates**

`2.28.26`:
- Updated the scorecards to respond to filters and adjusted some charts and some of the very tiny default font sizes

`3.04.26`:
- Streamlit Cache behavior fix. `@st.cache_data` caches the CSV in memory so it doesn't re-read it on every interaction.
  But when new data gets pushed to GitHub and Streamlit redeploys, the cache needs to be cleared to pick up the fresh CSV.
  Fix: add `ttl`(time to live) to `@st.cache_data`to automatically expire and reread the CSV after a set time.

`10.28.26`:

**v8.1 - Scraper Reliability & Automation Error Handling:**
  - Improved Playwright page loading by replacing *networkidle* with *domcontentloaded* to reduce unnecessary navigation timeouts.
  - Enhanced existing rety logic with better error reporting and browser page cleanup after failed attempts.
  - Improved resilience against intermittent website latency while preserving the existing scraping workflow and data structure.
  - Updated update.bat to validate scraper execution and Git command exit codes, preventing failed scraping runs from proceeding to GitHub synchronization.
  - Added Git change detection to skip unnecessary commits when no dataset changes are found.
  - Improved automatoon logging and failture reporting so Windows Task Scheduler can accurately distinguish successful runs from failed executions.

`12.16.26`:

#### **v8.4 - Structured Data Ingestion Migration:**

##### **Background:**
Just Security migrated its litigation tracker (around 12.09.26) to a new website architecture, rendering the existing TablePress-based scraping implementation incompatible
with the upstream data source.

v8.4 addresses this change by replacing browser-based scraping with direct structured JSON ingestion, reducing architectural complexity and improving pipeline
reliability while maintaining backward compatibility with the existing Streamlit dashboard.

##### **Key Improvements:**
- Replaced Playwright based scraping with direct HTTP and JSON ingestion using Python's standard library.
- Eliminated repeated browser navigation and filter-based data extraction.
- Introduced source schema, record count, and unique case ID validation.
- Implemented CourtListener URL normalization.
- Preserved historical executive action classifications through normalization mappings.
- Standardized State Attorney General classification formatting.
- Introduced staged file writes and rollback protection.
- Added protection against unexpected decreases in case count.
- Improved diagnostic logging and historical regression reporting.
- Preserved the existing nine column CSV schema and downstream dashboard compatibility

##### **Background Compatibility:**
- The exisitng CSV schema, filter JSON strucutre, last run timestamp format, and Stremlit v8.3 dashboard remains.
- Existing Windows Task Scheduler and batch automation interfaces are unchanged.

**Post-release finding:**

Although v8.4 preserved the existing CSV schema and dashboard rendering compatibility, subsequent numerical reconciliation revealed that the legacy dashboard outcome mappings were no longer aligned with the upstream classification methodology.

This issue was addressed in v8.4.1.

`12.17.26`:

#### **v8.4.1 - Outcome Classification Alignment**

##### **Background:**

Following the v8.4 structured JSON ingestion migration, the total case count reconciled successfully with Just Security. However, the dashboard's plaintiff and government win metrics did not reconcile with the source.

Root cause analysis identified legacy hardcoded case status mappings in the Streamlit application that were incompatible with the upstream outcome classification methodology.

##### **Key Improvements:**

- Added the source-defined outcome_group field to the canonical dataset.
- Extended the CSV schema from nine to ten columns.
- Removed hardcoded outcome status mappings from the Streamlit application.
- Aligned dashboard scorecards with Just Security's native outcome classifications.
- Renamed Awaiting Ruling to Pending & Other to accurately represent neutral outcomes.
- Added dynamic reconciliation against source-reported outcome totals.
- Added safeguards against publishing inconsistent outcome data.
- Preserved backward compatibility with legacy datasets for historical regression comparison.
- Expanded automated unit test coverage from 14 to 21 tests.
- Resolved Windows NTFS permission inheritance issues associated with elevated scheduled execution.
- Introduced platform-aware staging directory creation.
- Configured Task Scheduler to run with limited privileges.
- Passed cross-privilege file accessibility testing.
- Preserved existing staged writes and rollback protection.

##### **Validation Results:**

- 21/21 automated unit tests passed.
- 1,015 source records retrieved and validated.
- 100% outcome classification coverage.
- Source-to-CSV outcome reconciliation passed.
- Local Streamlit scorecard reconciliation passed.
- Filtered dashboard validation passed.

##### **Backward Compatibility:**

- The original nine CSV columns retain their existing names and order.
- The new outcome_group field is appended as the tenth column.
- Existing filters.json and last_run.txt formats remain unchanged.
- Windows Task Scheduler and batch automation interfaces remain unchanged.
- The v8.4.1 dashboard requires a dataset containing the new outcome_group column.

**Future**
- More to come

### MOOD

Happy :)

*If you like this project and want to see more, please let me know! Feel free to reach out with any feedback/questions/suggestions. Thank you*
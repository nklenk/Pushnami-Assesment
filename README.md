# Pushnami Data Engineer Technical Assessment

**Candidate:** Neil Klenk
**Date:** February 18, 2026

## Quick Start for Evaluators

The two key deliverables to review first:

| Deliverable | Path | Description |
|---|---|---|
| **Executive Report (PDF)** | [`solutions/06_executive_report.pdf`](solutions/06_executive_report.pdf) | A narrative-driven strategic report for the VP of Operations covering business performance, partner analysis, risks, and prioritized recommendations — backed by charts and data from all prior challenges. |
| **Chat History** | [`solutions/chat_history.json`](solutions/chat_history.json) | Complete transcript of the Claude Code session used to develop this assessment, demonstrating AI-assisted workflow, iterative planning, and quality review loops. |

## Project Overview

This assessment covers 6 challenges that build on each other sequentially — from raw data profiling through to an executive-ready PDF report. All solutions were developed using **Claude Code** as an AI-first development workflow, with deliberate planning phases and validation passes between each challenge.

## Challenge Solutions

### Challenge 1: Data Profiling & Quality Audit
**Deliverable:** [`solutions/01_data_discovery_report.md`](solutions/01_data_discovery_report.md)

Profiled 5 datasets (2M notifications, 102K subscribers, 500 campaigns, 200K revenue events, 50 partner sites) spanning Jan 2023 – Jun 2024. Identified 10 data quality issues (4 Critical, 2 High, 3 Medium, 1 Low) including orphaned FKs, duplicate subscribers, timezone inconsistencies, and multi-currency revenue. Proposed a monitoring framework with specific checks, frequencies, and tooling.

**Supporting script:** [`solutions/01_data_profiler.py`](solutions/01_data_profiler.py)

### Challenge 2: Dimensional Model Design
**Deliverables:**
- [`solutions/02_data_model.sql`](solutions/02_data_model.sql) — Star schema DDL (7 dimensions + 2 fact tables)
- [`solutions/02_design_decisions.md`](solutions/02_design_decisions.md) — Design rationale and 8 business metric definitions

### Challenge 3: SQL Analysis
**Deliverables:**
- [`solutions/03_sql_analysis.sql`](solutions/03_sql_analysis.sql) — 6 analytical queries (cohort retention, multi-touch attribution, anomaly detection, partner ranking, funnel analysis, query optimization)
- [`solutions/03_commentary.md`](solutions/03_commentary.md) — Analysis commentary and trend observations

### Challenge 4: Pipeline Design & Implementation
**Deliverables:**
- [`solutions/04_architecture.md`](solutions/04_architecture.md) — AWS pipeline architecture with Mermaid diagram
- [`solutions/04_pipeline/`](solutions/04_pipeline/) — Working ETL pipeline (Extract → Transform → Load → Validate)

```bash
# Run the pipeline
python solutions/04_pipeline/etl.py

# Incremental load
python solutions/04_pipeline/etl.py --since "2024-06-01"
```

The pipeline applies all 10 data quality fixes identified in Challenge 1 and loads into a star-schema SQLite warehouse (`pushnami_warehouse.db`) with 9 tables.

### Challenge 5: Business Automation
**Deliverables:**
- [`solutions/05_anomaly_detector.py`](solutions/05_anomaly_detector.py) — Metric anomaly detection with simulated Slack alerts ([output](solutions/05_anomaly_alerts.json))
- [`solutions/05_executive_summary.py`](solutions/05_executive_summary.py) — Automated weekly summary generator ([text output](solutions/05_executive_summary.txt), [HTML output](solutions/05_executive_summary.html))

Both scripts run against the warehouse database produced by Challenge 4.

### Challenge 6: Executive Report
**Deliverables:**
- [`solutions/06_executive_report.pdf`](solutions/06_executive_report.pdf) — Polished strategic report for VP of Operations
- [`solutions/06_report_generator.py`](solutions/06_report_generator.py) — Report generation script

The report answers four strategic questions: overall business health, partner/channel performance drivers, risks and opportunities, and prioritized investment recommendations — all supported by visualizations and data-backed insights.

## Data Flow

```
Raw CSVs (output/)
    │
    ├── Challenge 1: Profile & audit ──→ Quality issues documented
    ├── Challenge 2: Design schema ────→ Star schema DDL
    ├── Challenge 3: SQL analysis ─────→ Business insights (raw DB)
    │
    ▼
Challenge 4: ETL Pipeline
    │  (applies all DQ fixes)
    ▼
Warehouse DB (pushnami_warehouse.db)
    │
    ├── Challenge 5: Anomaly detector ─→ Slack alerts
    ├── Challenge 5: Executive summary ─→ Weekly report
    │
    ▼
Challenge 6: Executive Report (PDF)
```

## Development Approach

This project was developed using an **AI-first workflow with Claude Code**, emphasizing:

- **Planning before execution** — entered plan mode before each challenge to align on approach
- **Sequential dependency awareness** — each challenge built on prior work (e.g., DQ issues from Ch.1 became pipeline fixes in Ch.4)
- **Iterative validation** — ran multiple review passes against exam requirements, verifying data accuracy and fixing discrepancies
- **Narrative-driven final output** — the executive report was iterated from a data-heavy layout to a story-driven document after feedback

The full development conversation is preserved in [`solutions/chat_history.json`](solutions/chat_history.json).

## Requirements

- Python 3.10+
- pandas, numpy, matplotlib

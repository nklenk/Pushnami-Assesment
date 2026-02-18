# Challenge 4: Pipeline Design & Implementation

## Objective

Design a production data pipeline architecture AND build a working implementation that transforms the raw data into your dimensional model.

## Part A — Architecture Design

Design an ETL/ELT pipeline architecture for processing Pushnami's notification data in AWS.

### Scenario

Assume the production environment has:
- Raw event data landing in **S3** as JSON files (partitioned by date)
- ~2M new notification events per day, ~200K revenue events
- New partner sites and subscriber data arriving via API calls
- A data warehouse (Redshift or Athena) serving a BI tool (Looker)
- A data science team that needs clean, queryable data for modeling
- An ops team that needs near-real-time alerting on delivery rate drops

### Deliverables

1. **Architecture diagram** (Mermaid format) showing:
   - Data sources and ingestion points
   - Processing/transformation layer(s)
   - Storage layer(s)
   - Serving/consumption layer(s)

2. **Written explanation** covering:
   - **Data flow**: How data moves from source to consumption
   - **Scheduling**: What runs when, and what triggers it (time-based vs. event-based)
   - **Error handling**: What happens when a step fails? Retries? Dead-letter queues?
   - **Monitoring**: What do you monitor? How do you know the pipeline is healthy?
   - **Backfill strategy**: How do you reprocess historical data when logic changes?
   - **Cost considerations**: What are the main cost drivers and how do you control them?
   - **Data quality integration**: Where do quality checks from Challenge 1 fit in?

---

## Part B — Working Implementation

Build a Python pipeline script that transforms the raw CSVs into your dimensional model from Challenge 2.

### Requirements

Your script must:

1. **Read** all 5 raw CSV files from the `output/` directory
2. **Apply data quality fixes** you identified in Challenge 1:
   - Deduplicate subscribers
   - Fix timezone inconsistencies
   - Handle orphaned revenue events
   - Normalize the campaign ID format
   - Handle null opt-in dates
   - Flag/fix negative revenue
   - Any other fixes you identified
3. **Transform** into your dimensional model (fact + dimension tables)
4. **Load** into a SQLite database (`pushnami_warehouse.db`)
5. **Support incremental loading**: Process only new data based on timestamps
   - Accept a `--since` parameter (datetime) to process only records after that timestamp
   - Without `--since`, process all data (full load)
6. **Be idempotent**: Safe to re-run without creating duplicates or corrupting data
7. **Include proper logging**: Use Python's `logging` module, not print statements
8. **Include data validation**: Verify record counts, referential integrity, and key metrics after loading
9. **Output a run summary**: Print a structured summary at the end showing:
   - Records read / transformed / loaded per table
   - Data quality fixes applied (counts)
   - Validation results (pass/fail)
   - Execution time

### Script Structure Suggestion

```
pipeline/
├── etl.py            # Main entry point
├── extract.py        # CSV reading and initial validation
├── transform.py      # Data quality fixes and transformations
├── load.py           # SQLite loading with upsert logic
└── validate.py       # Post-load validation checks
```

You may use a single file or multiple files — whatever you think is appropriate for production quality code.

### Allowed Libraries

- Python standard library
- pandas
- sqlite3 (built-in)
- Any other standard data engineering libraries (no heavy frameworks like Airflow — just the transform logic)

## Deliverables

- `solutions/04_architecture.md` — Architecture diagram and written explanation (Part A)
- `solutions/04_pipeline/` — Your pipeline code (Part B)
  - Must be runnable: `python solutions/04_pipeline/etl.py`
  - Include a brief README if your pipeline has multiple files

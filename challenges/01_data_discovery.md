# Challenge 1: Data Profiling & Quality Audit

## Objective

You've just joined Pushnami as a Senior Data Engineer. Your first task is to understand the data you're inheriting and assess its quality before building anything on top of it.

## Setup

Run the data generation script to produce the raw datasets:

```bash
cd data
python generate_data.py --output-dir ../output
```

This will create 5 CSV files in the `output/` directory:

| File | Description | Expected Scale |
|------|-------------|----------------|
| `partner_sites.csv` | Publisher/partner information | ~50 rows |
| `subscribers.csv` | Subscriber profiles | ~100K rows |
| `campaigns.csv` | Campaign metadata | ~500 rows |
| `notifications.csv` | Event-level notification data | ~2M rows |
| `revenue_events.csv` | Monetization events | ~200K rows |

## Tasks

### Part A — Data Profiling

For each of the 5 tables, produce a profile that includes:

1. **Schema overview**: Column names, data types, sample values
2. **Completeness**: Null/empty rates for every column
3. **Cardinality**: Unique value counts, distributions for categorical fields
4. **Ranges**: Min/max/mean for numeric and date fields
5. **Referential integrity**: Do foreign keys actually match parent tables?
6. **Volume patterns**: Row counts over time — are there unexpected spikes or gaps?

You may use pandas, SQL (via SQLite), or any tooling you prefer.

### Part B — Data Quality Audit

Document **every** data quality issue you discover. For each issue, provide:

| Field | Description |
|-------|-------------|
| **Issue ID** | Sequential (DQ-001, DQ-002, ...) |
| **Severity** | Critical / High / Medium / Low |
| **Table(s) Affected** | Which dataset(s) |
| **Description** | What exactly is wrong |
| **Records Affected** | Count or percentage |
| **Business Impact** | How this could affect reporting or decisions |
| **Proposed Fix** | What you'd do to remediate (in the pipeline) |
| **Prevention** | How to prevent recurrence |

Be thorough. There are multiple categories of issues — duplicates, referential integrity violations, format inconsistencies, suspicious values, temporal anomalies, and more.

### Part C — Data Quality Monitoring Framework

Propose a lightweight but effective data quality monitoring system. Address:

1. **What to check**: List specific data quality checks you'd implement (at least 10)
2. **When to check**: Frequency for each check (real-time, hourly, daily, weekly)
3. **How to alert**: Thresholds and escalation logic
4. **Where to implement**: At what stage of the pipeline (ingestion, transformation, serving)
5. **Tools**: What tools or frameworks you'd use (Great Expectations, dbt tests, custom scripts, etc.)

## Deliverables

Create a file `solutions/01_data_discovery_report.md` (or `.ipynb` if you prefer a notebook) containing:

- Your profiling results (Part A)
- Your quality audit table (Part B)
- Your monitoring framework proposal (Part C)

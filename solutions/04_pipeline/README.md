# Pushnami ETL Pipeline

Transforms raw CSV data into a dimensional star-schema warehouse (SQLite).

## Quick Start

```bash
# Full load (default)
python solutions/04_pipeline/etl.py

# Incremental load (records after a given date)
python solutions/04_pipeline/etl.py --since "2024-06-01"

# Custom paths
python solutions/04_pipeline/etl.py --output-dir ./output --db-path ./warehouse.db

# Verbose logging
python solutions/04_pipeline/etl.py -v
```

## Pipeline Stages

| Stage | Module | Description |
|-------|--------|-------------|
| Extract | `extract.py` | Reads 5 raw CSVs with optional `--since` filtering |
| Transform | `transform.py` | Applies all 10 DQ fixes, builds 7 dimensions + 2 fact tables |
| Load | `load.py` | Writes to SQLite with indexes; supports full/incremental mode |
| Validate | `validate.py` | Runs 13 post-load checks (row counts, FK integrity, metric sanity) |

## DQ Fixes Implemented

| Fix | Description | Transform Function |
|-----|-------------|-------------------|
| FIX-01 | Sentinel row for phantom partners | `build_dim_partner()` |
| FIX-02 | Subscriber dedup by email_hash | `build_dim_subscriber()` |
| FIX-03 | Impute null opt_in_date from earliest notification | `build_dim_subscriber()` |
| FIX-04 | Campaign surrogate keys (numeric→UUID migration) | `build_dim_campaign()` |
| FIX-05 | Timezone correction (Jun-Aug 2023, CST→UTC +6h) | `build_fact_notification()` |
| FIX-07 | Flag orphaned revenue events | `build_fact_revenue()` |
| FIX-08 | Flag refunds (negative amounts) | `build_fact_revenue()` |
| FIX-09 | Currency normalization to USD | `build_fact_revenue()` |
| FIX-10 | Categorical field normalization | `build_dim_subscriber()` |

## Output

- **Database**: `solutions/pushnami_warehouse.db` (9 tables)
- **Tables**: dim_date, dim_partner, dim_subscriber, dim_campaign, dim_channel, dim_device, dim_region, fact_notification, fact_revenue

## Requirements

- Python 3.10+
- pandas, numpy

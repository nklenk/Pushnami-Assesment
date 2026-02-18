# Pipeline Architecture Design — Challenge 4, Part A

## Architecture Diagram

```mermaid
flowchart TB
    subgraph Sources["Data Sources"]
        S3Raw["S3: Raw JSON Events<br/>(partitioned by date)"]
        API["Partner & Subscriber APIs"]
        S3Files["S3: Batch File Drops<br/>(CSV/Parquet)"]
    end

    subgraph Ingestion["Ingestion Layer"]
        Firehose["Kinesis Data Firehose<br/>(notification events)"]
        Lambda_Ingest["Lambda: API Ingestion<br/>(partners, subscribers)"]
        EventBridge["EventBridge<br/>(S3 event triggers)"]
    end

    subgraph Bronze["Bronze Layer (Raw)"]
        S3Bronze["S3: s3://pushnami-data/bronze/<br/>├── notifications/ (JSON, date-partitioned)<br/>├── revenue_events/ (JSON, date-partitioned)<br/>├── subscribers/ (JSON, daily snapshots)<br/>├── campaigns/ (JSON, daily snapshots)<br/>└── partner_sites/ (JSON, daily snapshots)"]
    end

    subgraph DQ_Bronze["DQ Gate: Bronze → Silver"]
        GE_Bronze["Great Expectations<br/>• Schema validation<br/>• Null completeness<br/>• FK existence checks<br/>• Volume reasonableness"]
    end

    subgraph Processing["Processing Layer"]
        StepFn["AWS Step Functions<br/>(orchestration)"]
        Glue["AWS Glue / Spark<br/>(batch transforms)"]
        Lambda_RT["Lambda: Real-Time<br/>(delivery rate monitor)"]
    end

    subgraph Silver["Silver Layer (Cleaned)"]
        S3Silver["S3: s3://pushnami-data/silver/<br/>├── notifications/ (Parquet, deduped, TZ-fixed)<br/>├── revenue_events/ (Parquet, USD-normalized)<br/>├── subscribers/ (Parquet, deduped)<br/>├── campaigns/ (Parquet, surrogate keys)<br/>└── partner_sites/ (Parquet)"]
    end

    subgraph DQ_Silver["DQ Gate: Silver → Gold"]
        dbt_tests["dbt Tests<br/>• Referential integrity<br/>• Unique constraints<br/>• Metric baselines<br/>• Accepted values"]
    end

    subgraph Gold["Gold Layer (Dimensional Model)"]
        Redshift["Amazon Redshift<br/>├── dim_date<br/>├── dim_partner<br/>├── dim_subscriber (SCD2)<br/>├── dim_campaign<br/>├── dim_channel / dim_device / dim_region<br/>├── fact_notification<br/>└── fact_revenue"]
    end

    subgraph Serving["Serving / Consumption Layer"]
        Looker["Looker<br/>(BI dashboards)"]
        Athena["Athena<br/>(ad-hoc queries, DS team)"]
        SNS["SNS/Slack<br/>(alerts)"]
        Lambda_Alert["Lambda: Anomaly Detector<br/>(hourly metric checks)"]
    end

    %% Connections
    S3Raw --> Firehose
    API --> Lambda_Ingest
    S3Files --> EventBridge

    Firehose --> S3Bronze
    Lambda_Ingest --> S3Bronze
    EventBridge --> S3Bronze

    S3Bronze --> GE_Bronze
    GE_Bronze -->|Pass| Processing
    GE_Bronze -->|Fail| DLQ["Dead Letter Queue<br/>(S3 + SNS alert)"]

    StepFn --> Glue
    Glue --> S3Silver

    S3Bronze --> Lambda_RT
    Lambda_RT --> SNS

    S3Silver --> DQ_Silver
    DQ_Silver -->|Pass| Gold
    DQ_Silver -->|Fail| DLQ

    Glue --> Redshift

    Redshift --> Looker
    S3Silver --> Athena
    Redshift --> Lambda_Alert
    Lambda_Alert --> SNS
    SNS --> Slack["Slack #data-alerts"]
```

## Written Explanation

### 1. Data Flow

Data moves through a **medallion architecture** (Bronze → Silver → Gold):

**Bronze (Raw):** Raw event data lands in S3 via three paths:
- **Notification and revenue events**: Streamed via Kinesis Data Firehose from the application layer. Firehose buffers events (5-minute window or 128MB, whichever comes first) and writes date-partitioned JSON to S3.
- **Partner and subscriber data**: API calls land in Lambda functions that write to S3 as daily snapshots.
- **Batch file drops**: External partner data files land in S3 and trigger EventBridge rules.

**Silver (Cleaned):** AWS Glue jobs (Spark) process Bronze data and apply all DQ fixes identified in Challenge 1:
- Subscriber deduplication by email_hash
- Timezone normalization for Jun-Aug 2023 notifications
- Campaign surrogate key assignment
- Currency normalization to USD
- Orphaned record flagging
- Categorical field normalization

Output is Parquet format (columnar, compressed) partitioned by date.

**Gold (Dimensional):** Silver data is transformed into the star schema (Challenge 2 DDL) and loaded into Redshift. This is the single source of truth for analytics.

### 2. Scheduling

| Pipeline | Trigger | Frequency | Technology |
|----------|---------|-----------|------------|
| Notification ingestion | Event-driven | Continuous (5-min micro-batches) | Kinesis Firehose |
| Bronze → Silver transform | Time-based | Daily at 02:00 UTC | Step Functions → Glue |
| Silver → Gold load | Time-based | Daily at 04:00 UTC (after Silver completes) | Step Functions → Glue → Redshift COPY |
| Delivery rate monitor | Event-driven | On each Bronze S3 write | Lambda (triggered by S3 event) |
| DQ validation | Time-based | Runs as part of each transform stage | Great Expectations / dbt |
| Anomaly detection | Time-based | Hourly | Lambda (reads from Redshift) |

Step Functions provides the orchestration, with dependencies between steps ensuring Silver completes before Gold begins. Each step is idempotent — safe to retry or rerun.

### 3. Error Handling

**Retry strategy:**
- Glue jobs: 3 automatic retries with exponential backoff (1min, 5min, 15min).
- Lambda: 2 retries built-in; dead-letter queue (SQS) for failures.
- Firehose: Automatic retry with backup S3 bucket for delivery failures.

**Dead Letter Queue (DLQ):**
- Failed records from DQ gates are routed to a dedicated S3 prefix (`s3://pushnami-data/dlq/`) with the original record, error details, and timestamp.
- An SNS notification is sent for each DLQ batch.
- DLQ records are reviewed and reprocessed daily during triage.

**Circuit breaker:**
- If DQ validation fails on >5% of a batch, the entire batch is rejected and an alert fires. This prevents corrupt data from reaching the Gold layer.

**Alerting escalation:**
- DQ failure → Slack #data-quality (immediate)
- Pipeline failure → PagerDuty (15-min SLA for Critical)
- Repeated failures (3+ in 24h) → escalate to Engineering Lead

### 4. Monitoring

| Metric | Target | Alert Threshold | Tool |
|--------|--------|----------------|------|
| Pipeline completion time | <2 hours | >3 hours | CloudWatch Alarm |
| Record count per table | Within 20% of prior day | >50% deviation | Custom Lambda |
| DQ check pass rate | 100% | <95% | Great Expectations |
| Delivery rate (near-real-time) | ~92% | <85% | Lambda + SNS |
| Redshift query latency (p95) | <5s | >15s | CloudWatch |
| S3 storage growth | ~10GB/day | >50GB/day spike | CloudWatch |
| Glue job DPU utilization | <80% | >90% sustained | CloudWatch |

**Health dashboard:** A Looker dashboard shows pipeline health metrics (last successful run, record counts, DQ pass rates, processing times) for the data engineering team.

### 5. Backfill Strategy

When transformation logic changes (e.g., new DQ fix, metric calculation update):

1. **Identify affected date range**: Determine which date partitions need reprocessing.
2. **Run Silver reprocess**: Trigger Glue job with `--start-date` and `--end-date` parameters against Bronze data. Bronze is immutable — it always contains the original raw data.
3. **Run Gold reload**: Truncate affected Gold tables and reload from Silver. Redshift supports `DELETE WHERE date_key BETWEEN ...` followed by `COPY` for targeted reloads.
4. **Validate**: Run full DQ suite against reprocessed data.
5. **Notify**: Alert downstream consumers (Looker, DS team) that historical data was updated.

**Key design principle:** Bronze data is never modified. This means we can always reprocess from the original source, even years later.

### 6. Cost Considerations

| Cost Driver | Estimated Monthly Cost | Optimization |
|------------|----------------------|-------------|
| **S3 Storage** (Bronze + Silver + Gold) | ~$50-100 (assuming ~300GB total with lifecycle policies) | S3 Intelligent Tiering for Bronze (rarely re-read after 30 days). Parquet compression for Silver (~5x reduction). Lifecycle policy: move Bronze >90 days to Glacier. |
| **Kinesis Firehose** | ~$30-50 (2M records/day × 1KB avg) | Batch size optimization (larger buffers = fewer PUT requests). |
| **AWS Glue** (Spark transforms) | ~$100-200 (2 DPU × 2 hours/day) | Right-size DPU allocation. Use Glue auto-scaling. Process only incremental data (not full reprocess daily). |
| **Redshift** | ~$200-400 (dc2.large reserved, 2 nodes) | Reserved instances (3-year = 75% savings). Redshift Serverless for bursty workloads. Materialized views for frequently-queried aggregations. |
| **Lambda** | ~$5-10 (real-time alerts, low volume) | Already minimal. |

**Total estimated: ~$400-750/month** for the described architecture.

**Cost control levers:**
- Incremental processing (only new data) vs full reprocess
- Parquet over JSON (5-10x storage savings, faster queries)
- S3 lifecycle policies for cold data
- Redshift reserved instances
- Glue auto-scaling instead of fixed DPU allocation

### 7. Data Quality Integration

DQ checks from Challenge 1 are integrated at two boundaries:

**Bronze → Silver Gate (Great Expectations):**
- MON-01: FK integrity (subscribers → partners)
- MON-03: Null completeness on critical fields
- MON-05: Timestamp timezone validation
- MON-08: Negative revenue flagging
- MON-13: Schema drift detection
- MON-14: Row count reasonableness

**Silver → Gold Gate (dbt tests):**
- MON-02: Duplicate detection (post-dedup verification)
- MON-04: Campaign ID format validation
- MON-07: Orphaned revenue reconciliation
- MON-09: Currency distribution drift

**Serving Layer (Lambda / anomaly detector):**
- MON-06: Volume anomaly detection
- MON-10: Delivery rate baseline monitoring
- MON-11: CTR baseline by campaign type
- MON-12: Revenue per notification baseline

This three-tier approach ensures that data issues are caught as early as possible, with the most critical checks (schema, null, FK) at ingestion and statistical checks at the serving layer where historical context is available.

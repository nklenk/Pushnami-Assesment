# Dimensional Model Design Decisions

## 1. Star Schema vs. Snowflake

**Decision: Star schema** with minor denormalization.

**Rationale:**
- Pushnami's analytics workload is primarily aggregation-heavy (CTR, delivery rates, RPM) — star schema's flat dimension tables minimize JOINs and maximize query performance for these patterns.
- The data is not large enough or complex enough to benefit from snowflake normalization. With only 50 partners, 500 campaigns, and ~100K subscribers, dimension tables are small and fit comfortably in memory.
- BI tools (Looker, mentioned in Challenge 4) work best with star schemas — they expect a clear fact-dimension separation with single-hop joins.
- Snowflake would be warranted if we had deep hierarchies (e.g., partner → advertiser → agency → holding company) — we don't.

**One hybrid element:** `dim_subscriber` holds a `partner_key` foreign key back to `dim_partner`, creating a mini-snowflake. This is intentional — subscriber-to-partner mapping is a critical analytical relationship that would otherwise require routing through the fact table.

## 2. Campaign ID Format Change

**Problem:** Campaign IDs are numeric integers before 2023-09-15 and UUIDs after. This is a system migration artifact (DQ-004).

**Solution:**
- `dim_campaign` uses a **surrogate integer key** (`campaign_key` via SERIAL) as the primary key.
- The original campaign ID is stored in `source_campaign_id` (VARCHAR(50)) for traceability.
- A `campaign_id_format` column ('numeric' or 'uuid') flags the era for any analyst who needs to distinguish.
- All fact tables reference `campaign_key`, never the source ID.

**Why not normalize old IDs to UUIDs?** Backfilling would create synthetic UUIDs that never existed in the source system, breaking auditability. Surrogate keys cleanly decouple the warehouse from source system ID decisions.

## 3. Late-Arriving Facts

**Problem:** Revenue events may arrive hours or days after the associated conversion. A campaign marked 'completed' might still accumulate revenue.

**Solution:**
- **Fact table design:** `fact_revenue.notification_key` is a nullable foreign key. Revenue events are loaded even if their associated notification hasn't been processed yet (the key is set to NULL and updated via a reconciliation job).
- **Idempotent loading:** The pipeline uses `revenue_id` as a natural key with UPSERT semantics (INSERT ON CONFLICT UPDATE). Re-running the pipeline for a date range updates existing records rather than duplicating them.
- **Campaign ROI metric:** Campaigns with status = 'active' or 'scheduled' are flagged with `is_complete = FALSE` so analysts know the ROI figure is provisional.
- **Grace period:** For reporting purposes, a campaign's revenue window extends 7 days past its scheduled send date to capture late-arriving conversions.

## 4. Timezone Inconsistency

**Problem:** ~5% of notifications during June-August 2023 have `sent_at` timestamps recorded in US/Central (UTC-6) instead of UTC, with no timezone indicator (DQ-005).

**Solution:**
- **Detection at ETL:** During pipeline transformation, notifications in the Jun-Aug 2023 window are checked by comparing `sent_at` against the campaign's `scheduled_send`. Records where `sent_at` is approximately 6 hours before `scheduled_send` (with tolerance) are identified as CST.
- **Correction:** Affected records have 6 hours added to normalize to UTC.
- **Transparency:** `fact_notification.tz_corrected` (BOOLEAN) is set to TRUE for all corrected records. This allows analysts to filter or flag these records in time-sensitive analyses.
- **Downstream impact:** All dimensional model timestamps are in UTC. The `dim_date` join key is derived from the corrected `sent_at`.

**Why not store both raw and corrected timestamps?** For a warehouse model, a single source of truth is cleaner. The raw data remains in the source CSVs for audit. The `tz_corrected` flag provides the audit trail.

## 5. Grain Decisions

### fact_notification
- **Grain:** One row per notification sent.
- **Why:** This is the natural transactional grain of the notification platform. Each notification is a distinct event with its own delivery funnel (sent → delivered → clicked → converted).
- **Alternative considered:** Aggregating to subscriber-campaign grain. Rejected because it loses the temporal precision needed for time-of-day analysis (Challenge 3, Q5), cohort retention (Q1), and attribution modeling (Q2).

### fact_revenue
- **Grain:** One row per revenue event (monetization event).
- **Why:** Multiple revenue events can be associated with a single notification (upsells, cross-sells). A notification-level grain would require aggregation that loses revenue type detail.
- **Relationship:** Many-to-one with fact_notification (multiple revenue events per notification is valid). The `notification_key` foreign key allows joining back to the notification for funnel analysis.

## 6. SCD Type Decisions

| Dimension | SCD Type | Rationale |
|-----------|----------|-----------|
| `dim_partner` | Type 1 (overwrite) | Partner attributes (status, tier, monthly_uniques) change infrequently. Historical partner states are not needed for current analytics. If a partner churns and returns, the current status is what matters. |
| `dim_subscriber` | Type 2 (versioned rows) | Subscriber status transitions (active → inactive → unsubscribed) are analytically significant. We need to know how many subscribers were active at a given point in time for accurate churn and retention analysis. `dw_effective_from/to` and `dw_is_current` columns track history. |
| `dim_campaign` | Type 1 (overwrite) | Campaign attributes are set at creation and rarely change. Status transitions (scheduled → active → completed) could warrant Type 2, but the fact tables capture the temporal behavior through timestamps. |
| `dim_channel`, `dim_device`, `dim_region` | Type 0 (static) | These are conformed dimensions with fixed, known values. They don't change. |
| `dim_date` | Type 0 (static) | Standard calendar dimension, pre-populated. |

## 7. Data Quality Accommodations

The dimensional model explicitly handles each DQ issue from Challenge 1:

| DQ Issue | Model Accommodation |
|----------|-------------------|
| DQ-001: Phantom partners | Sentinel row `partner_key = -1` ('Unknown Partner') in `dim_partner`. Orphaned subscribers point here. |
| DQ-002: Duplicate subscribers | Pipeline deduplicates by `email_hash`, keeping the record with the most complete data (preferring non-null opt-in dates, then earliest subscriber_id). ~2,000 duplicates removed. |
| DQ-003: Null opt-in dates | `opt_in_date` is nullable in `dim_subscriber`. Metrics that depend on opt-in (LTV, cohort analysis) explicitly exclude these records. |
| DQ-004: Campaign ID format | `source_campaign_id` (VARCHAR) stores either format. `campaign_key` (surrogate) is used for all joins. |
| DQ-005: Timezone confusion | `tz_corrected` flag in `fact_notification`. Timestamps are normalized to UTC. |
| DQ-006: Volume spike | No model change needed — this is a legitimate business event. Documented for analyst awareness. |
| DQ-007: Orphaned revenue | `is_orphaned` flag in `fact_revenue`. `notification_key` is nullable. Sentinel dimension rows handle unknown campaign/subscriber/partner. |
| DQ-008: Negative revenue | `is_refund` flag in `fact_revenue`. `amount_original` stores the actual value (negative for refunds). Metrics can calculate gross vs. net. |
| DQ-009: Multi-currency | `amount_usd` column in `fact_revenue` stores normalized USD value. `amount_original` + `currency` preserved for audit. |
| DQ-010: Case/whitespace | Normalized during ETL before loading dimensions. `dim_device.device_type` is always lowercase; `dim_region.region_code` uses canonical casing. |

## 8. Metric Design Philosophy

The 8 metrics follow these principles:

1. **Explicit denominator documentation** — every metric specifies exactly what is included/excluded in the denominator, because ambiguous denominators are the #1 source of metric disagreements.

2. **DQ-aware exclusions** — metrics exclude orphaned, duplicate, or null records where they would distort results, with explicit documentation of these exclusions.

3. **Gross vs. net distinction** — RPM provides both gross (excluding refunds) and net (including refunds) variants. Campaign ROI uses net (including refunds) because ROI should reflect actual return.

4. **Behavioral churn definition** — for push notifications, there's no explicit unsubscribe for the "churn" metric. We define churn as 60 days of click inactivity, which:
   - Is long enough to avoid false positives from vacation or seasonal patterns
   - Is short enough to be actionable for re-engagement campaigns
   - Is consistent between the churn metric (#7) and reactivation metric (#8)

5. **Window-based LTV** — rather than a single LTV number, we provide 30/60/90-day windows that let stakeholders see the revenue accumulation curve and choose the appropriate horizon for their decision (e.g., 30-day LTV for evaluating acquisition spend payback).

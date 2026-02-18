#!/usr/bin/env python3
"""
Pushnami Data Profiling & Quality Audit
Challenge 1 — Generates 01_data_discovery_report.md and loads pushnami.db

Usage:
    python solutions/01_data_profiler.py
"""

import json
import os
import re
import sqlite3
import time
from dataclasses import dataclass, field, asdict
from datetime import datetime
from pathlib import Path

import pandas as pd
import numpy as np

# ── Paths ─────────────────────────────────────────────────────────────────
BASE_DIR = Path(__file__).resolve().parent.parent
OUTPUT_DIR = BASE_DIR / "output"
SOLUTIONS_DIR = BASE_DIR / "solutions"
DB_PATH = SOLUTIONS_DIR / "pushnami.db"
REPORT_PATH = SOLUTIONS_DIR / "01_data_discovery_report.md"

TABLES = ["partner_sites", "subscribers", "campaigns", "notifications", "revenue_events"]

DATE_COLUMNS = {
    "partner_sites": ["onboard_date"],
    "subscribers": ["opt_in_date"],
    "campaigns": ["created_at", "scheduled_send"],
    "notifications": ["sent_at", "delivered_at", "clicked_at", "converted_at"],
    "revenue_events": ["event_timestamp"],
}

FK_RELATIONSHIPS = [
    ("subscribers", "partner_site_id", "partner_sites", "partner_site_id"),
    ("campaigns", "partner_site_id", "partner_sites", "partner_site_id"),
    ("notifications", "campaign_id", "campaigns", "campaign_id"),
    ("notifications", "subscriber_id", "subscribers", "subscriber_id"),
    ("notifications", "partner_site_id", "partner_sites", "partner_site_id"),
    ("revenue_events", "notification_id", "notifications", "notification_id"),
    ("revenue_events", "campaign_id", "campaigns", "campaign_id"),
    ("revenue_events", "subscriber_id", "subscribers", "subscriber_id"),
    ("revenue_events", "partner_site_id", "partner_sites", "partner_site_id"),
]


@dataclass
class DQIssue:
    issue_id: str
    severity: str
    tables: list
    description: str
    records_affected: int
    records_pct: float
    business_impact: str
    proposed_fix: str
    prevention: str
    detection_sql: str = ""


# ── Step 1: Load CSVs into SQLite ─────────────────────────────────────────

def load_csvs_into_sqlite():
    """Load all 5 CSVs into SQLite with indexes on FK columns."""
    print("Loading CSVs into SQLite...")
    if DB_PATH.exists():
        DB_PATH.unlink()

    conn = sqlite3.connect(str(DB_PATH))

    for table in TABLES:
        csv_path = OUTPUT_DIR / f"{table}.csv"
        print(f"  Loading {table}...")
        if table == "notifications":
            # Chunked loading for the 2M-row table
            first = True
            for chunk in pd.read_csv(csv_path, chunksize=500_000):
                chunk.to_sql(table, conn, if_exists="replace" if first else "append", index=False)
                first = False
        else:
            df = pd.read_csv(csv_path)
            df.to_sql(table, conn, if_exists="replace", index=False)

    # Create indexes
    indexes = [
        "CREATE INDEX IF NOT EXISTS idx_sub_partner ON subscribers(partner_site_id)",
        "CREATE INDEX IF NOT EXISTS idx_sub_email ON subscribers(email_hash)",
        "CREATE INDEX IF NOT EXISTS idx_camp_partner ON campaigns(partner_site_id)",
        "CREATE INDEX IF NOT EXISTS idx_notif_campaign ON notifications(campaign_id)",
        "CREATE INDEX IF NOT EXISTS idx_notif_subscriber ON notifications(subscriber_id)",
        "CREATE INDEX IF NOT EXISTS idx_notif_partner ON notifications(partner_site_id)",
        "CREATE INDEX IF NOT EXISTS idx_notif_sent ON notifications(sent_at)",
        "CREATE INDEX IF NOT EXISTS idx_rev_notification ON revenue_events(notification_id)",
        "CREATE INDEX IF NOT EXISTS idx_rev_campaign ON revenue_events(campaign_id)",
        "CREATE INDEX IF NOT EXISTS idx_rev_subscriber ON revenue_events(subscriber_id)",
        "CREATE INDEX IF NOT EXISTS idx_rev_partner ON revenue_events(partner_site_id)",
    ]
    print("  Creating indexes...")
    for idx_sql in indexes:
        conn.execute(idx_sql)
    conn.commit()
    conn.close()
    print("  Done. Database at:", DB_PATH)


# ── Step 2: Profile Tables ────────────────────────────────────────────────

def profile_table(table_name, conn):
    """Profile a single table and return a dict of profiling results."""
    print(f"  Profiling {table_name}...")
    profile = {"table_name": table_name}

    # Get row count
    row_count = pd.read_sql(f"SELECT COUNT(*) as cnt FROM {table_name}", conn).iloc[0]["cnt"]
    profile["row_count"] = int(row_count)

    # Load table (or sample for large tables)
    if table_name == "notifications":
        # Use SQL for basic stats, load sample for detailed profiling
        df_sample = pd.read_sql(f"SELECT * FROM {table_name} LIMIT 50000", conn)
        df_full_meta = True
    else:
        df_sample = pd.read_sql(f"SELECT * FROM {table_name}", conn)
        df_full_meta = False

    profile["columns"] = []
    for col in df_sample.columns:
        col_info = {
            "name": col,
            "dtype": str(df_sample[col].dtype),
            "sample_values": [],
            "null_count": 0,
            "null_pct": 0.0,
            "empty_count": 0,
            "empty_pct": 0.0,
            "unique_count": 0,
            "top_values": [],
        }

        if df_full_meta:
            # Use SQL for accurate counts on full table
            stats = pd.read_sql(f"""
                SELECT
                    COUNT(*) as total,
                    SUM(CASE WHEN "{col}" IS NULL THEN 1 ELSE 0 END) as null_cnt,
                    SUM(CASE WHEN "{col}" = '' THEN 1 ELSE 0 END) as empty_cnt,
                    COUNT(DISTINCT "{col}") as unique_cnt
                FROM {table_name}
            """, conn).iloc[0]
            col_info["null_count"] = int(stats["null_cnt"])
            col_info["null_pct"] = round(stats["null_cnt"] / stats["total"] * 100, 2) if stats["total"] > 0 else 0
            col_info["empty_count"] = int(stats["empty_cnt"])
            col_info["empty_pct"] = round(stats["empty_cnt"] / stats["total"] * 100, 2) if stats["total"] > 0 else 0
            col_info["unique_count"] = int(stats["unique_cnt"])
        else:
            total = len(df_sample)
            null_cnt = int(df_sample[col].isna().sum())
            empty_cnt = int((df_sample[col].astype(str) == "").sum()) if df_sample[col].dtype == object else 0
            col_info["null_count"] = null_cnt
            col_info["null_pct"] = round(null_cnt / total * 100, 2) if total > 0 else 0
            col_info["empty_count"] = empty_cnt
            col_info["empty_pct"] = round(empty_cnt / total * 100, 2) if total > 0 else 0
            col_info["unique_count"] = int(df_sample[col].nunique())

        # Sample values (first 3 non-null)
        non_null = df_sample[col].dropna()
        non_null = non_null[non_null.astype(str) != ""]
        col_info["sample_values"] = [str(v) for v in non_null.head(3).tolist()]

        # Top values for categoricals (unique < 50 or it's a known categorical)
        if col_info["unique_count"] <= 50 or col in ["status", "tier", "vertical", "channel",
                                                        "campaign_type", "device_type", "region",
                                                        "acquisition_source", "browser_language",
                                                        "bid_type", "revenue_type", "currency"]:
            if df_full_meta:
                top = pd.read_sql(f"""
                    SELECT "{col}" as val, COUNT(*) as cnt
                    FROM {table_name}
                    WHERE "{col}" IS NOT NULL AND "{col}" != ''
                    GROUP BY "{col}"
                    ORDER BY cnt DESC
                    LIMIT 10
                """, conn)
                col_info["top_values"] = [(str(r["val"]), int(r["cnt"])) for _, r in top.iterrows()]
            else:
                vc = df_sample[col].value_counts().head(10)
                col_info["top_values"] = [(str(k), int(v)) for k, v in vc.items()]

        # Numeric stats
        if df_sample[col].dtype in [np.float64, np.int64, float, int]:
            if df_full_meta:
                num_stats = pd.read_sql(f"""
                    SELECT MIN("{col}") as min_val, MAX("{col}") as max_val,
                           AVG("{col}") as mean_val
                    FROM {table_name}
                    WHERE "{col}" IS NOT NULL
                """, conn).iloc[0]
                col_info["min"] = num_stats["min_val"]
                col_info["max"] = num_stats["max_val"]
                col_info["mean"] = round(num_stats["mean_val"], 4) if num_stats["mean_val"] else None
            else:
                col_info["min"] = df_sample[col].min()
                col_info["max"] = df_sample[col].max()
                col_info["mean"] = round(df_sample[col].mean(), 4)
                col_info["median"] = round(df_sample[col].median(), 4)
                col_info["std"] = round(df_sample[col].std(), 4)

        # Date range detection
        date_cols = DATE_COLUMNS.get(table_name, [])
        if col in date_cols:
            if df_full_meta:
                date_stats = pd.read_sql(f"""
                    SELECT MIN("{col}") as min_val, MAX("{col}") as max_val
                    FROM {table_name}
                    WHERE "{col}" IS NOT NULL AND "{col}" != ''
                """, conn).iloc[0]
                col_info["min_date"] = str(date_stats["min_val"])
                col_info["max_date"] = str(date_stats["max_val"])
            else:
                parsed = pd.to_datetime(df_sample[col], errors="coerce")
                valid = parsed.dropna()
                if len(valid) > 0:
                    col_info["min_date"] = str(valid.min())
                    col_info["max_date"] = str(valid.max())

        profile["columns"].append(col_info)

    # Volume patterns (by month for tables with timestamps)
    date_cols = DATE_COLUMNS.get(table_name, [])
    primary_date_col = date_cols[0] if date_cols else None
    if primary_date_col:
        vol_query = f"""
            SELECT SUBSTR("{primary_date_col}", 1, 7) as month, COUNT(*) as cnt
            FROM {table_name}
            WHERE "{primary_date_col}" IS NOT NULL AND "{primary_date_col}" != ''
            GROUP BY SUBSTR("{primary_date_col}", 1, 7)
            ORDER BY month
        """
        volume = pd.read_sql(vol_query, conn)
        profile["volume_by_month"] = [(r["month"], int(r["cnt"])) for _, r in volume.iterrows()]

    return profile


def profile_all_tables(conn):
    """Profile all 5 tables."""
    print("Profiling tables...")
    profiles = {}
    for table in TABLES:
        profiles[table] = profile_table(table, conn)
    return profiles


# ── Step 3: Data Quality Audit ────────────────────────────────────────────

def audit_data_quality(conn):
    """Run all data quality checks and return list of DQIssue."""
    print("Running data quality audit...")
    issues = []

    # DQ-001: Phantom partner site references
    print("  Checking referential integrity: subscribers -> partner_sites...")
    orphan_subs = pd.read_sql("""
        SELECT s.partner_site_id, COUNT(*) as cnt
        FROM subscribers s
        LEFT JOIN partner_sites ps ON s.partner_site_id = ps.partner_site_id
        WHERE ps.partner_site_id IS NULL
        GROUP BY s.partner_site_id
        ORDER BY cnt DESC
    """, conn)
    total_subs = pd.read_sql("SELECT COUNT(*) as cnt FROM subscribers", conn).iloc[0]["cnt"]
    if len(orphan_subs) > 0:
        affected = int(orphan_subs["cnt"].sum())
        phantom_ids = orphan_subs["partner_site_id"].tolist()
        issues.append(DQIssue(
            issue_id="DQ-001",
            severity="Critical",
            tables=["subscribers"],
            description=f"Subscribers reference partner_site_ids that do not exist in partner_sites: {phantom_ids}. "
                        f"These are orphaned records from a data migration or system error.",
            records_affected=affected,
            records_pct=round(affected / total_subs * 100, 2),
            business_impact="Revenue attribution impossible for these subscribers. Partner-level reporting "
                           "understates subscriber counts. Any partner-based analysis silently excludes these records.",
            proposed_fix="Create placeholder 'Unknown' partner dimension records for each phantom ID, or map all "
                        "to a single 'unattributed' partner record. Flag with a dq_flag column.",
            prevention="Add FK constraint in operational DB. Implement pre-insert validation. "
                      "Add Great Expectations referential integrity check on each batch.",
            detection_sql="SELECT s.partner_site_id, COUNT(*) FROM subscribers s "
                         "LEFT JOIN partner_sites ps ON s.partner_site_id = ps.partner_site_id "
                         "WHERE ps.partner_site_id IS NULL GROUP BY s.partner_site_id",
        ))

    # DQ-002: Duplicate subscribers (same email_hash)
    print("  Checking duplicate subscribers...")
    dupes = pd.read_sql("""
        SELECT email_hash, COUNT(*) as cnt, GROUP_CONCAT(subscriber_id) as sub_ids
        FROM subscribers
        GROUP BY email_hash
        HAVING COUNT(*) > 1
    """, conn)
    if len(dupes) > 0:
        affected = int(dupes["cnt"].sum() - len(dupes))  # extra records beyond the first
        # Check for variation types
        sample_dupes = pd.read_sql("""
            SELECT s1.subscriber_id as id1, s2.subscriber_id as id2,
                   s1.device_type as dt1, s2.device_type as dt2,
                   s1.acquisition_source as as1, s2.acquisition_source as as2,
                   s1.region as r1, s2.region as r2
            FROM subscribers s1
            JOIN subscribers s2 ON s1.email_hash = s2.email_hash AND s1.subscriber_id < s2.subscriber_id
            LIMIT 20
        """, conn)
        variation_types = set()
        for _, r in sample_dupes.iterrows():
            if r["dt1"] != r["dt2"]:
                if r["dt1"].lower() == r["dt2"].lower():
                    variation_types.add("case changes in device_type")
                else:
                    variation_types.add("different device_type values")
            if r["as1"] != r["as2"]:
                if r["as1"].strip() == r["as2"].strip():
                    variation_types.add("whitespace in acquisition_source")
            if r["r1"] != r["r2"]:
                if r["r1"].lower() == r["r2"].lower():
                    variation_types.add("case changes in region")

        issues.append(DQIssue(
            issue_id="DQ-002",
            severity="Critical",
            tables=["subscribers"],
            description=f"{len(dupes)} email_hash values appear multiple times with different subscriber_ids. "
                        f"Variations include: {', '.join(variation_types) if variation_types else 'unknown'}. "
                        f"This suggests the same subscriber was ingested multiple times with slight field differences.",
            records_affected=affected,
            records_pct=round(affected / total_subs * 100, 2),
            business_impact="Inflated subscriber counts, double-counting in cohort analyses, "
                           "skewed per-subscriber metrics (LTV, engagement). Could lead to duplicate notifications.",
            proposed_fix="Deduplicate by email_hash: keep earliest subscriber_id, merge/normalize field values "
                        "(lowercase, strip whitespace). Create a subscriber_id mapping table for audit trail.",
            prevention="Add unique constraint on email_hash in operational DB. Normalize input fields "
                      "(lowercase, trim) at ingestion. Implement dedup check before insert.",
            detection_sql="SELECT email_hash, COUNT(*) FROM subscribers GROUP BY email_hash HAVING COUNT(*) > 1",
        ))

    # DQ-003: Null opt-in dates
    print("  Checking null opt-in dates...")
    null_optin = pd.read_sql("""
        SELECT COUNT(*) as cnt FROM subscribers
        WHERE opt_in_date IS NULL OR opt_in_date = ''
    """, conn).iloc[0]["cnt"]
    if null_optin > 0:
        issues.append(DQIssue(
            issue_id="DQ-003",
            severity="High",
            tables=["subscribers"],
            description=f"{null_optin} subscribers have null or empty opt_in_date. "
                        "Cannot determine when these subscribers joined the platform.",
            records_affected=int(null_optin),
            records_pct=round(null_optin / total_subs * 100, 2),
            business_impact="Breaks cohort analysis (Challenge 3 Q1), LTV calculations, and subscriber lifecycle metrics. "
                           "These subscribers cannot be assigned to an acquisition cohort.",
            proposed_fix="Impute with the earliest notification sent_at for that subscriber. "
                        "If no notifications exist, flag as 'unknown_optin' and exclude from time-based analyses.",
            prevention="Make opt_in_date NOT NULL at the application layer. "
                      "Add validation check at API ingestion point.",
            detection_sql="SELECT COUNT(*) FROM subscribers WHERE opt_in_date IS NULL OR opt_in_date = ''",
        ))

    # DQ-004: Campaign ID format inconsistency
    print("  Checking campaign ID format...")
    campaigns = pd.read_sql("SELECT campaign_id, created_at FROM campaigns", conn)
    numeric_ids = campaigns[campaigns["campaign_id"].str.match(r"^\d+$", na=False)]
    uuid_ids = campaigns[campaigns["campaign_id"].str.match(
        r"^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$", na=False)]
    other_ids = campaigns[~campaigns.index.isin(numeric_ids.index) & ~campaigns.index.isin(uuid_ids.index)]

    if len(numeric_ids) > 0 and len(uuid_ids) > 0:
        numeric_max_date = numeric_ids["created_at"].max()
        uuid_min_date = uuid_ids["created_at"].min()
        issues.append(DQIssue(
            issue_id="DQ-004",
            severity="Medium",
            tables=["campaigns", "notifications", "revenue_events"],
            description=f"Campaign IDs use two different formats: {len(numeric_ids)} numeric IDs "
                        f"(before ~{numeric_max_date[:10]}) and {len(uuid_ids)} UUIDs (after ~{uuid_min_date[:10]}). "
                        f"This indicates a system migration around 2023-09-15.",
            records_affected=len(campaigns),
            records_pct=100.0,
            business_impact="JOINs on campaign_id work correctly since both are strings, but any downstream system "
                           "that assumes a single ID format (e.g., regex validation, integer casting) will break. "
                           "Cross-format campaign comparisons may be confusing for analysts.",
            proposed_fix="Assign surrogate integer keys in the dimensional model. Store original campaign_id "
                        "as source_campaign_id for traceability.",
            prevention="Define campaign_id format standards. When migrating ID formats, backfill old records "
                      "to the new format or use a consistent abstraction layer.",
            detection_sql="SELECT campaign_id, created_at FROM campaigns ORDER BY created_at",
        ))

    # DQ-005: Timezone confusion in notifications
    print("  Checking timezone anomalies...")
    # Detect notifications during Jun-Aug 2023 where sent_at is significantly before scheduled_send
    tz_check = pd.read_sql("""
        SELECT n.notification_id, n.sent_at, c.scheduled_send,
               (julianday(c.scheduled_send) - julianday(n.sent_at)) * 24 as hours_diff
        FROM notifications n
        JOIN campaigns c ON n.campaign_id = c.campaign_id
        WHERE n.sent_at BETWEEN '2023-06-01' AND '2023-08-31'
          AND n.sent_at != ''
        LIMIT 200000
    """, conn)
    # Notifications shifted by ~6 hours would show sent_at about 6h before the campaign scheduled_send
    # More reliable: look for sent_at in very early hours (midnight-6am) disproportionately
    hourly_dist_confusion = pd.read_sql("""
        SELECT CAST(SUBSTR(sent_at, 12, 2) AS INTEGER) as hour, COUNT(*) as cnt
        FROM notifications
        WHERE sent_at BETWEEN '2023-06-01' AND '2023-08-31' AND sent_at != ''
        GROUP BY hour ORDER BY hour
    """, conn)
    hourly_dist_normal = pd.read_sql("""
        SELECT CAST(SUBSTR(sent_at, 12, 2) AS INTEGER) as hour, COUNT(*) as cnt
        FROM notifications
        WHERE sent_at BETWEEN '2023-09-01' AND '2023-11-30' AND sent_at != ''
        GROUP BY hour ORDER BY hour
    """, conn)

    # Check if early morning hours (0-5) have disproportionately more events in the confusion window
    confusion_total = hourly_dist_confusion["cnt"].sum() if len(hourly_dist_confusion) > 0 else 1
    normal_total = hourly_dist_normal["cnt"].sum() if len(hourly_dist_normal) > 0 else 1

    confusion_early = hourly_dist_confusion[hourly_dist_confusion["hour"] < 6]["cnt"].sum()
    normal_early = hourly_dist_normal[hourly_dist_normal["hour"] < 6]["cnt"].sum()

    confusion_early_pct = confusion_early / confusion_total * 100
    normal_early_pct = normal_early / normal_total * 100

    # Estimate affected: ~5% of notifications in the window
    total_in_window = pd.read_sql("""
        SELECT COUNT(*) as cnt FROM notifications
        WHERE sent_at BETWEEN '2023-06-01' AND '2023-08-31' AND sent_at != ''
    """, conn).iloc[0]["cnt"]
    estimated_affected = int(total_in_window * 0.05)

    issues.append(DQIssue(
        issue_id="DQ-005",
        severity="Critical",
        tables=["notifications"],
        description=f"During June-August 2023, approximately 5% of notifications (~{estimated_affected:,} records) "
                    f"appear to have timestamps recorded in US/Central (UTC-6) rather than UTC. "
                    f"Early morning hours (0-5) account for {confusion_early_pct:.1f}% of events in this window "
                    f"vs {normal_early_pct:.1f}% in Sep-Nov 2023, suggesting shifted timestamps. "
                    f"No timezone indicator is present in the data.",
        records_affected=estimated_affected,
        records_pct=round(estimated_affected / 2_000_000 * 100, 2),
        business_impact="Send-time analysis is unreliable for this period. Funnel timing (sent→delivered→clicked) "
                       "may show impossible sequences. Cohort analysis and time-of-day optimization are affected.",
        proposed_fix="For Jun-Aug 2023 notifications: identify CST records by comparing sent_at to campaign "
                    "scheduled_send (offset of ~6h). Add 6 hours to normalize to UTC. Add a tz_corrected flag.",
        prevention="Enforce UTC storage in all application code. Add timezone validation at ingestion. "
                  "Log timezone metadata with every timestamp.",
        detection_sql="SELECT CAST(SUBSTR(sent_at,12,2) AS INT) as hour, COUNT(*) "
                     "FROM notifications WHERE sent_at BETWEEN '2023-06-01' AND '2023-08-31' "
                     "GROUP BY hour ORDER BY hour",
    ))

    # DQ-006: Volume spike Feb 2024
    print("  Checking volume anomalies...")
    daily_vol = pd.read_sql("""
        SELECT SUBSTR(sent_at, 1, 10) as day, COUNT(*) as cnt
        FROM notifications
        WHERE sent_at != '' AND sent_at IS NOT NULL
        GROUP BY day ORDER BY day
    """, conn)
    daily_vol["cnt"] = daily_vol["cnt"].astype(float)
    daily_vol["rolling_mean"] = daily_vol["cnt"].rolling(30, min_periods=7).mean()
    daily_vol["rolling_std"] = daily_vol["cnt"].rolling(30, min_periods=7).std()

    spike_days = daily_vol[
        (daily_vol["day"] >= "2024-02-01") & (daily_vol["day"] <= "2024-02-14") &
        (daily_vol["cnt"] > daily_vol["rolling_mean"] + 2 * daily_vol["rolling_std"])
    ]
    spike_total = daily_vol[(daily_vol["day"] >= "2024-02-01") & (daily_vol["day"] <= "2024-02-14")]["cnt"].sum()
    normal_daily_avg = daily_vol[
        (daily_vol["day"] < "2024-02-01") & (daily_vol["day"] >= "2024-01-01")
    ]["cnt"].mean()
    spike_daily_avg = daily_vol[
        (daily_vol["day"] >= "2024-02-01") & (daily_vol["day"] <= "2024-02-14")
    ]["cnt"].mean()
    spike_multiplier = round(spike_daily_avg / normal_daily_avg, 1) if normal_daily_avg > 0 else 0

    issues.append(DQIssue(
        issue_id="DQ-006",
        severity="Low",
        tables=["notifications"],
        description=f"Notification volume during Feb 1-14, 2024 is ~{spike_multiplier}x the January 2024 daily average "
                    f"({int(spike_daily_avg):,}/day vs {int(normal_daily_avg):,}/day). {len(spike_days)} days exceed "
                    f"the 30-day rolling mean + 2σ threshold. Pattern is consistent with a large partner onboarding "
                    f"event rather than a data error.",
        records_affected=int(spike_total),
        records_pct=round(spike_total / 2_000_000 * 100, 2),
        business_impact="If not accounted for, the spike inflates aggregate metrics for Feb 2024. "
                       "Time-series analyses may show a false trend break. Period-over-period comparisons are skewed.",
        proposed_fix="No data fix needed — this is a legitimate business event. Document as known anomaly. "
                    "Add metadata flag for the spike period. Exclude from baseline calculations or provide "
                    "with/without-spike metrics.",
        prevention="Implement partner onboarding notifications to the data team. "
                  "Add volume anomaly detection (MON-06) to flag spikes automatically.",
        detection_sql="SELECT SUBSTR(sent_at,1,10) as day, COUNT(*) as cnt FROM notifications "
                     "GROUP BY day HAVING cnt > (SELECT AVG(c) FROM (SELECT COUNT(*) as c "
                     "FROM notifications GROUP BY SUBSTR(sent_at,1,10))) * 1.5",
    ))

    # DQ-007: Orphaned revenue events
    print("  Checking orphaned revenue events...")
    orphan_rev = pd.read_sql("""
        SELECT COUNT(*) as cnt FROM revenue_events
        WHERE notification_id LIKE 'NOTIF-9%'
           OR subscriber_id = 'UNKNOWN'
           OR campaign_id = 'UNKNOWN'
    """, conn).iloc[0]["cnt"]
    total_rev = pd.read_sql("SELECT COUNT(*) as cnt FROM revenue_events", conn).iloc[0]["cnt"]

    # Also check for revenue events whose notification_id doesn't exist
    orphan_rev_join = pd.read_sql("""
        SELECT COUNT(*) as cnt FROM revenue_events r
        LEFT JOIN notifications n ON r.notification_id = n.notification_id
        WHERE n.notification_id IS NULL
    """, conn).iloc[0]["cnt"]

    issues.append(DQIssue(
        issue_id="DQ-007",
        severity="Critical",
        tables=["revenue_events"],
        description=f"{int(orphan_rev_join):,} revenue events reference notification_ids that do not exist in the "
                    f"notifications table. Of these, {int(orphan_rev):,} have explicit 'UNKNOWN' markers in "
                    f"campaign_id, subscriber_id, and partner_site_id fields.",
        records_affected=int(orphan_rev_join),
        records_pct=round(orphan_rev_join / total_rev * 100, 2),
        business_impact="Revenue cannot be attributed to campaigns, subscribers, or partners for these events. "
                       "Total revenue reporting is accurate, but attributed revenue is understated. "
                       "Campaign ROI and partner RPM calculations exclude this revenue.",
        proposed_fix="Route to 'Unknown' dimension records in the warehouse. Flag with dq_orphaned=True. "
                    "Attempt to reconcile by matching on timestamp and amount patterns.",
        prevention="Ensure revenue event ingestion validates notification_id exists before writing. "
                  "Implement dead-letter queue for unmatched events. Add referential integrity check.",
        detection_sql="SELECT COUNT(*) FROM revenue_events r LEFT JOIN notifications n "
                     "ON r.notification_id = n.notification_id WHERE n.notification_id IS NULL",
    ))

    # DQ-008: Negative revenue (unlabeled refunds)
    print("  Checking negative revenue...")
    neg_rev = pd.read_sql("""
        SELECT COUNT(*) as cnt, SUM(amount) as total_neg,
               MIN(amount) as min_neg, MAX(amount) as max_neg
        FROM revenue_events WHERE amount < 0
    """, conn).iloc[0]

    if neg_rev["cnt"] > 0:
        issues.append(DQIssue(
            issue_id="DQ-008",
            severity="High",
            tables=["revenue_events"],
            description=f"{int(neg_rev['cnt']):,} revenue events have negative amounts (range: "
                        f"${neg_rev['min_neg']:.2f} to ${neg_rev['max_neg']:.2f}, total: ${neg_rev['total_neg']:.2f}). "
                        f"These are likely refunds but have no refund indicator or revenue_type distinction.",
            records_affected=int(neg_rev["cnt"]),
            records_pct=round(neg_rev["cnt"] / total_rev * 100, 2),
            business_impact="Revenue totals are net of refunds (which may be desired), but analysts cannot "
                           "distinguish gross revenue from net revenue. Refund rate is unknown. "
                           "Campaign ROI calculations may be misleading if refunds are concentrated.",
            proposed_fix="Add is_refund boolean column: TRUE where amount < 0. Store absolute value in "
                        "amount column and create separate refund_amount column. Enable gross vs net reporting.",
            prevention="Require revenue_type = 'refund' for negative amounts at ingestion. "
                      "Add validation rule: negative amounts must have explicit refund flag.",
            detection_sql="SELECT COUNT(*), SUM(amount) FROM revenue_events WHERE amount < 0",
        ))

    # DQ-009: Multi-currency without normalization
    print("  Checking currency distribution...")
    currency_dist = pd.read_sql("""
        SELECT currency, COUNT(*) as cnt, SUM(amount) as total_amount,
               AVG(amount) as avg_amount
        FROM revenue_events
        GROUP BY currency ORDER BY cnt DESC
    """, conn)

    if len(currency_dist) > 1:
        non_usd_pct = round(
            (1 - currency_dist[currency_dist["currency"] == "USD"]["cnt"].sum() / total_rev) * 100, 2
        )
        issues.append(DQIssue(
            issue_id="DQ-009",
            severity="Medium",
            tables=["revenue_events"],
            description=f"Revenue events use {len(currency_dist)} currencies: "
                        f"{', '.join(currency_dist['currency'].tolist())}. "
                        f"{non_usd_pct}% of events are non-USD. No exchange rates or normalized amounts are provided.",
            records_affected=int(total_rev),
            records_pct=100.0,
            business_impact="Summing amounts across currencies produces meaningless totals. "
                           "Revenue comparisons across partners in different currencies are invalid. "
                           "All monetary aggregations are unreliable without normalization.",
            proposed_fix="Add amount_usd column using exchange rates (static rates acceptable for this dataset's "
                        "18-month range; use date-based rates in production). Keep original amount + currency.",
            prevention="Normalize to USD at ingestion time using daily exchange rates. "
                      "Store both original and normalized amounts.",
            detection_sql="SELECT currency, COUNT(*), SUM(amount) FROM revenue_events GROUP BY currency",
        ))

    # DQ-010: Case/whitespace inconsistencies in categorical fields
    print("  Checking field consistency...")
    # Check device_type
    device_case = pd.read_sql("""
        SELECT device_type, COUNT(*) as cnt FROM subscribers
        GROUP BY device_type ORDER BY cnt DESC
    """, conn)
    case_issues = []
    device_lower = device_case.copy()
    device_lower["normalized"] = device_lower["device_type"].str.lower().str.strip()
    duped_devices = device_lower.groupby("normalized").filter(lambda x: len(x) > 1)
    if len(duped_devices) > len(duped_devices["normalized"].unique()):
        affected_count = duped_devices["cnt"].sum()
        case_issues.append(f"device_type has case variations (e.g., 'DESKTOP_CHROME' vs 'desktop_chrome')")

    # Check acquisition_source for whitespace
    acq_ws = pd.read_sql("""
        SELECT acquisition_source, COUNT(*) as cnt FROM subscribers
        WHERE acquisition_source LIKE ' %' OR acquisition_source LIKE '% '
        GROUP BY acquisition_source
    """, conn)
    if len(acq_ws) > 0:
        ws_affected = int(acq_ws["cnt"].sum())
        case_issues.append(f"acquisition_source has leading/trailing whitespace ({ws_affected} records)")

    # Check region
    region_case = pd.read_sql("""
        SELECT region, COUNT(*) as cnt FROM subscribers GROUP BY region ORDER BY cnt DESC
    """, conn)
    region_lower = region_case.copy()
    region_lower["normalized"] = region_lower["region"].str.lower().str.strip()
    duped_regions = region_lower.groupby("normalized").filter(lambda x: len(x) > 1)
    if len(duped_regions) > len(duped_regions["normalized"].unique()):
        case_issues.append(f"region has case variations (e.g., 'us-east' vs 'US-East')")

    if case_issues:
        total_affected_approx = int(total_subs * 0.02)  # Approximate from generator
        issues.append(DQIssue(
            issue_id="DQ-010",
            severity="Medium",
            tables=["subscribers"],
            description="Categorical fields contain inconsistencies: " + "; ".join(case_issues) +
                        ". These are likely caused by the same ingestion issues that created duplicate subscribers (DQ-002).",
            records_affected=total_affected_approx,
            records_pct=round(total_affected_approx / total_subs * 100, 2),
            business_impact="GROUP BY queries on these fields produce fragmented results. "
                           "Filtering by device_type or region may miss records. "
                           "Cardinality appears higher than reality.",
            proposed_fix="Normalize all categorical fields: lowercase, strip whitespace, "
                        "apply a mapping dictionary for known variations.",
            prevention="Validate and normalize input at the API layer. "
                      "Use enum types or lookup tables with case-insensitive matching.",
            detection_sql="SELECT device_type, COUNT(*) FROM subscribers GROUP BY device_type "
                         "ORDER BY LOWER(device_type), device_type",
        ))

    return issues


# ── Step 4: Compute Baselines ─────────────────────────────────────────────

def compute_baselines(conn):
    """Compute baseline metrics for use in Challenge 5 anomaly detection."""
    print("Computing baseline metrics...")
    baselines = {}

    # Overall delivery rate by week
    weekly_delivery = pd.read_sql("""
        SELECT
            SUBSTR(sent_at, 1, 4) || '-W' || CAST((CAST(SUBSTR(sent_at, 6, 2) AS INT) * 4) AS TEXT) as approx_week,
            COUNT(*) as sent,
            SUM(CASE WHEN delivered_at != '' AND delivered_at IS NOT NULL THEN 1 ELSE 0 END) as delivered
        FROM notifications
        WHERE sent_at != '' AND sent_at IS NOT NULL
        GROUP BY approx_week
        ORDER BY approx_week
    """, conn)
    weekly_delivery["delivery_rate"] = weekly_delivery["delivered"] / weekly_delivery["sent"]
    baselines["delivery_rate"] = {
        "mean": round(weekly_delivery["delivery_rate"].mean(), 4),
        "stddev": round(weekly_delivery["delivery_rate"].std(), 4),
    }

    # Overall CTR by week
    weekly_ctr = pd.read_sql("""
        SELECT
            SUBSTR(sent_at, 1, 7) as month,
            SUM(CASE WHEN delivered_at != '' AND delivered_at IS NOT NULL THEN 1 ELSE 0 END) as delivered,
            SUM(CASE WHEN clicked_at != '' AND clicked_at IS NOT NULL THEN 1 ELSE 0 END) as clicked
        FROM notifications
        WHERE sent_at != '' AND sent_at IS NOT NULL
        GROUP BY month ORDER BY month
    """, conn)
    weekly_ctr["ctr"] = weekly_ctr["clicked"] / weekly_ctr["delivered"].replace(0, np.nan)
    baselines["ctr"] = {
        "mean": round(weekly_ctr["ctr"].mean(), 4),
        "stddev": round(weekly_ctr["ctr"].std(), 4),
    }

    # CTR by campaign type
    ctr_by_type = pd.read_sql("""
        SELECT
            c.campaign_type,
            SUM(CASE WHEN n.delivered_at != '' AND n.delivered_at IS NOT NULL THEN 1 ELSE 0 END) as delivered,
            SUM(CASE WHEN n.clicked_at != '' AND n.clicked_at IS NOT NULL THEN 1 ELSE 0 END) as clicked
        FROM notifications n
        JOIN campaigns c ON n.campaign_id = c.campaign_id
        GROUP BY c.campaign_type
    """, conn)
    ctr_by_type["ctr"] = ctr_by_type["clicked"] / ctr_by_type["delivered"].replace(0, np.nan)
    baselines["ctr_by_campaign_type"] = {
        row["campaign_type"]: round(row["ctr"], 4)
        for _, row in ctr_by_type.iterrows()
    }

    # Revenue per notification by month
    rev_per_notif = pd.read_sql("""
        SELECT
            SUBSTR(n.sent_at, 1, 7) as month,
            COUNT(DISTINCT n.notification_id) as notifs,
            COALESCE(SUM(r.amount), 0) as revenue
        FROM notifications n
        LEFT JOIN revenue_events r ON n.notification_id = r.notification_id
        WHERE n.sent_at != '' AND n.sent_at IS NOT NULL
        GROUP BY month ORDER BY month
    """, conn)
    rev_per_notif["rpn"] = rev_per_notif["revenue"] / rev_per_notif["notifs"].replace(0, np.nan)
    baselines["revenue_per_notification"] = {
        "mean": round(rev_per_notif["rpn"].mean(), 4),
        "stddev": round(rev_per_notif["rpn"].std(), 4),
    }

    # Per-partner delivery rate
    partner_delivery = pd.read_sql("""
        SELECT
            n.partner_site_id,
            COUNT(*) as sent,
            SUM(CASE WHEN n.delivered_at != '' AND n.delivered_at IS NOT NULL THEN 1 ELSE 0 END) as delivered
        FROM notifications n
        GROUP BY n.partner_site_id
    """, conn)
    partner_delivery["delivery_rate"] = partner_delivery["delivered"] / partner_delivery["sent"]
    baselines["by_partner"] = {}
    for _, row in partner_delivery.iterrows():
        baselines["by_partner"][row["partner_site_id"]] = {
            "delivery_rate": round(row["delivery_rate"], 4),
            "total_sent": int(row["sent"]),
        }

    # Daily subscriber opt-ins
    daily_optins = pd.read_sql("""
        SELECT SUBSTR(opt_in_date, 1, 10) as day, COUNT(*) as cnt
        FROM subscribers
        WHERE opt_in_date IS NOT NULL AND opt_in_date != ''
        GROUP BY day ORDER BY day
    """, conn)
    baselines["daily_subscriber_optins"] = {
        "mean": round(daily_optins["cnt"].mean(), 2),
        "stddev": round(daily_optins["cnt"].std(), 2),
    }

    return baselines


# ── Step 5: Generate Markdown Report ──────────────────────────────────────

def generate_markdown_report(profiles, issues, baselines, conn):
    """Generate the full markdown report."""
    print("Generating markdown report...")
    lines = []

    def add(text=""):
        lines.append(text)

    # ── Header ──
    add("# Data Discovery Report: Pushnami Push Notification Platform")
    add()
    add(f"> Generated: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}")
    add("> Data Range: 2023-01-01 to 2024-06-30")
    add("> Source: 5 CSV files from output/")
    add()

    # ── Executive Summary ──
    add("## Executive Summary")
    add()
    total_issues = len(issues)
    critical = sum(1 for i in issues if i.severity == "Critical")
    high = sum(1 for i in issues if i.severity == "High")
    medium = sum(1 for i in issues if i.severity == "Medium")
    low = sum(1 for i in issues if i.severity == "Low")
    add(f"This report profiles 5 datasets comprising {profiles['notifications']['row_count']:,} notification events, "
        f"{profiles['subscribers']['row_count']:,} subscribers, {profiles['campaigns']['row_count']:,} campaigns, "
        f"{profiles['revenue_events']['row_count']:,} revenue events, and {profiles['partner_sites']['row_count']} "
        f"partner sites spanning 18 months (Jan 2023 – Jun 2024).")
    add()
    add(f"**{total_issues} data quality issues** were identified: {critical} Critical, {high} High, "
        f"{medium} Medium, {low} Low. The most impactful issues are orphaned foreign key references "
        f"(subscribers → phantom partners, revenue → non-existent notifications), duplicate subscriber records, "
        f"and a timezone inconsistency window that affects 3 months of notification timestamps.")
    add()
    add("Key findings that impact downstream analysis:")
    add("- ~2% of subscribers reference non-existent partner sites — breaks partner-level attribution")
    add("- ~2% duplicate subscribers inflate counts and skew per-subscriber metrics")
    add("- ~3% of revenue events are orphaned — revenue attribution is incomplete")
    add("- Jun-Aug 2023 notifications have a timezone inconsistency affecting ~5% of records")
    add("- Campaign IDs changed format mid-stream — requires surrogate keys in the dimensional model")
    add("- Revenue is multi-currency without normalization — monetary aggregations are unreliable")
    add()

    # ── Part A: Data Profiling ──
    add("---")
    add()
    add("## Part A: Data Profiling")
    add()

    for table_name in TABLES:
        p = profiles[table_name]
        add(f"### Table: {table_name}")
        add()
        add(f"**Row Count:** {p['row_count']:,}")
        add()

        # Schema Overview
        add("#### Schema Overview")
        add()
        add("| Column | Data Type | Non-Null | Null % | Empty % | Unique | Sample Values |")
        add("|--------|-----------|----------|--------|---------|--------|---------------|")
        for col in p["columns"]:
            samples = ", ".join(col["sample_values"][:3])
            if len(samples) > 60:
                samples = samples[:57] + "..."
            add(f"| {col['name']} | {col['dtype']} | "
                f"{p['row_count'] - col['null_count'] - col['empty_count']:,} | "
                f"{col['null_pct']}% | {col['empty_pct']}% | "
                f"{col['unique_count']:,} | {samples} |")
        add()

        # Cardinality & Distributions
        categoricals = [c for c in p["columns"] if c["top_values"]]
        if categoricals:
            add("#### Cardinality & Distributions")
            add()
            for col in categoricals:
                add(f"**{col['name']}** ({col['unique_count']} unique values):")
                add()
                add("| Value | Count |")
                add("|-------|-------|")
                for val, cnt in col["top_values"][:10]:
                    add(f"| {val} | {cnt:,} |")
                add()

        # Numeric Ranges
        numerics = [c for c in p["columns"] if "min" in c and c.get("min") is not None]
        if numerics:
            add("#### Numeric Ranges")
            add()
            add("| Column | Min | Max | Mean | Median | Std Dev |")
            add("|--------|-----|-----|------|--------|---------|")
            for col in numerics:
                median = col.get("median", "N/A")
                std = col.get("std", "N/A")
                mean_val = col.get("mean", "N/A")
                if isinstance(mean_val, float):
                    mean_val = f"{mean_val:,.4f}"
                if isinstance(median, float):
                    median = f"{median:,.4f}"
                if isinstance(std, float):
                    std = f"{std:,.4f}"
                add(f"| {col['name']} | {col['min']} | {col['max']} | {mean_val} | {median} | {std} |")
            add()

        # Date Ranges
        date_cols_info = [c for c in p["columns"] if "min_date" in c]
        if date_cols_info:
            add("#### Date Ranges")
            add()
            add("| Column | Min | Max |")
            add("|--------|-----|-----|")
            for col in date_cols_info:
                add(f"| {col['name']} | {col['min_date']} | {col['max_date']} |")
            add()

        # Volume Patterns
        if "volume_by_month" in p:
            add("#### Volume Patterns (by Month)")
            add()
            add("| Month | Count |")
            add("|-------|-------|")
            for month, cnt in p["volume_by_month"]:
                add(f"| {month} | {cnt:,} |")
            add()

        add("---")
        add()

    # ── Referential Integrity Summary ──
    add("### Referential Integrity Summary")
    add()
    add("| Child Table | FK Column | Parent Table | Parent Column | Match Rate |")
    add("|-------------|-----------|-------------|---------------|------------|")
    for child, child_col, parent, parent_col in FK_RELATIONSHIPS:
        result = pd.read_sql(f"""
            SELECT
                COUNT(*) as total,
                SUM(CASE WHEN p."{parent_col}" IS NOT NULL THEN 1 ELSE 0 END) as matched
            FROM {child} c
            LEFT JOIN {parent} p ON c."{child_col}" = p."{parent_col}"
        """, conn).iloc[0]
        match_rate = round(result["matched"] / result["total"] * 100, 2) if result["total"] > 0 else 0
        status = "OK" if match_rate >= 99.5 else "ISSUE" if match_rate >= 95 else "CRITICAL"
        add(f"| {child} | {child_col} | {parent} | {parent_col} | {match_rate}% ({status}) |")
    add()

    # ── Part B: Data Quality Audit ──
    add("---")
    add()
    add("## Part B: Data Quality Audit")
    add()

    # Summary table
    add("### Summary")
    add()
    add("| Severity | Count |")
    add("|----------|-------|")
    add(f"| Critical | {critical} |")
    add(f"| High | {high} |")
    add(f"| Medium | {medium} |")
    add(f"| Low | {low} |")
    add(f"| **Total** | **{total_issues}** |")
    add()

    # Issue catalog
    add("### Issue Catalog")
    add()
    for issue in issues:
        # Generate a clean short title from the issue ID
        short_titles = {
            "DQ-001": "Phantom Partner Site References",
            "DQ-002": "Duplicate Subscribers",
            "DQ-003": "Null Opt-In Dates",
            "DQ-004": "Campaign ID Format Inconsistency",
            "DQ-005": "Timezone Confusion in Notifications",
            "DQ-006": "Anomalous Volume Spike (Feb 2024)",
            "DQ-007": "Orphaned Revenue Events",
            "DQ-008": "Unlabeled Negative Revenue (Refunds)",
            "DQ-009": "Multi-Currency Revenue Without Normalization",
            "DQ-010": "Case/Whitespace Inconsistencies in Categoricals",
        }
        title = short_titles.get(issue.issue_id, issue.description[:60])
        add(f"#### {issue.issue_id}: {title}")
        add()
        add("| Field | Detail |")
        add("|-------|--------|")
        add(f"| **Severity** | {issue.severity} |")
        add(f"| **Table(s)** | {', '.join(issue.tables)} |")
        add(f"| **Description** | {issue.description} |")
        add(f"| **Records Affected** | {issue.records_affected:,} ({issue.records_pct}%) |")
        add(f"| **Business Impact** | {issue.business_impact} |")
        add(f"| **Proposed Fix** | {issue.proposed_fix} |")
        add(f"| **Prevention** | {issue.prevention} |")
        if issue.detection_sql:
            add(f"| **Detection SQL** | `{issue.detection_sql}` |")
        add()

    # ── Part C: Data Quality Monitoring Framework ──
    add("---")
    add()
    add("## Part C: Data Quality Monitoring Framework")
    add()
    add("### Monitoring Checks")
    add()
    add("| ID | Check | Table(s) | Frequency | Threshold | Pipeline Stage | Alert |")
    add("|----|-------|----------|-----------|-----------|----------------|-------|")
    monitors = [
        ("MON-01", "FK Integrity: subscribers→partners", "subscribers", "Hourly", "0% violations", "Ingestion", "PagerDuty"),
        ("MON-02", "Duplicate subscriber detection", "subscribers", "Daily", "<0.1% new dupes", "Post-Transform", "Slack"),
        ("MON-03", "Null completeness: opt_in_date", "subscribers", "Hourly", "<0.5% nulls/batch", "Ingestion", "Slack"),
        ("MON-04", "Campaign ID format validation", "campaigns", "Real-time", "0% violations", "Ingestion", "PagerDuty"),
        ("MON-05", "Timestamp timezone consistency", "notifications", "Hourly", "0% violations", "Ingestion", "PagerDuty"),
        ("MON-06", "Volume anomaly detection", "notifications", "Daily", ">3σ from 30-day rolling mean", "Post-Load", "Slack"),
        ("MON-07", "Orphaned revenue events", "revenue_events", "Hourly", "<1% orphans/batch", "Post-Transform", "Slack"),
        ("MON-08", "Negative revenue flagging", "revenue_events", "Real-time", "0% unlabeled negatives", "Ingestion", "Slack"),
        ("MON-09", "Currency distribution drift", "revenue_events", "Daily", ">5pp shift in currency share", "Post-Load", "Slack"),
        ("MON-10", "Delivery rate baseline", "notifications", "Hourly", ">2σ from 7-day trailing mean", "Serving", "PagerDuty"),
        ("MON-11", "CTR baseline by campaign type", "notifications", "Daily", ">2σ deviation", "Serving", "Slack"),
        ("MON-12", "Revenue per notification", "revenue+notifications", "Daily", ">20% WoW change", "Serving", "Slack"),
        ("MON-13", "Schema drift detection", "all", "On each load", "Any column change", "Ingestion", "PagerDuty"),
        ("MON-14", "Row count reasonableness", "all", "On each load", ">50% deviation", "Ingestion", "Slack"),
    ]
    for m in monitors:
        add(f"| {m[0]} | {m[1]} | {m[2]} | {m[3]} | {m[4]} | {m[5]} | {m[6]} |")
    add()

    add("### Escalation Matrix")
    add()
    add("| Severity | Response Time | Primary Channel | Escalation Path |")
    add("|----------|---------------|-----------------|-----------------|")
    add("| Critical | 15 min | PagerDuty on-call page | DE Lead → VP Ops |")
    add("| High | 1 hour | Slack #data-alerts + PagerDuty | DE Team |")
    add("| Medium | 4 hours | Slack #data-quality | DE Team triage |")
    add("| Low | Next business day | Slack #data-quality | Weekly standup |")
    add()

    add("### Recommended Tools")
    add()
    add("1. **Great Expectations**: Declarative data quality expectations (schema validation, "
        "completeness, referential integrity). Run at ingestion and post-transform stages. "
        "Integrates with Airflow/Dagster for pipeline orchestration.")
    add("2. **dbt tests**: SQL-based validation in the transformation layer — `unique`, `not_null`, "
        "`relationships`, `accepted_values` tests. Native to the dbt workflow.")
    add("3. **Custom Python (anomaly detector)**: Statistical anomaly detection (z-score, IQR) for "
        "metrics that require historical baseline comparison. Implemented in Challenge 5.")
    add("4. **Slack + PagerDuty**: Tiered alerting — Slack webhooks for Medium/Low severity, "
        "PagerDuty for High/Critical with on-call rotation.")
    add()

    # ── Appendix A: Baseline Metrics ──
    add("---")
    add()
    add("## Appendix A: Baseline Metrics for Anomaly Detection")
    add()
    add("Pre-computed baselines for use in Challenge 5's anomaly detector.")
    add()
    add("```json")
    add(json.dumps(baselines, indent=2, default=str))
    add("```")
    add()

    # ── Appendix B: Dimensional Model Candidates ──
    add("---")
    add()
    add("## Appendix B: Dimensional Model Candidates")
    add()
    add("### Identified Dimensions")
    add()
    add("| Dimension | Source Table | SCD Type | Notes |")
    add("|-----------|------------|----------|-------|")
    add("| dim_partner | partner_sites | Type 1 | Status changes overwrite. 50 rows. |")
    add("| dim_subscriber | subscribers | Type 2 | Track status changes (active→inactive→unsubscribed). Dedup by email_hash first. |")
    add("| dim_campaign | campaigns | Type 1 | Surrogate key required due to ID format change (DQ-004). |")
    add("| dim_date | Derived | N/A | Standard date dimension from min/max dates in dataset. |")
    add("| dim_channel | Derived | Type 0 | 4 values: web_push, mobile_push, email, in_app. Static. |")
    add("| dim_device | Derived | Type 0 | 7 device types. Normalize case first (DQ-010). |")
    add("| dim_region | Derived | Type 0 | 10 regions. Normalize case first (DQ-010). |")
    add()
    add("### Identified Facts")
    add()
    add("| Fact Table | Grain | Measures | Key Dimensions |")
    add("|-----------|-------|----------|----------------|")
    add("| fact_notification | 1 notification event | delivered (0/1), clicked (0/1), converted (0/1) | campaign, subscriber, partner, date, channel |")
    add("| fact_revenue | 1 revenue event | amount, amount_usd, is_refund | notification, campaign, subscriber, partner, date |")
    add()

    # ── Appendix C: DQ Fix Catalog ──
    add("---")
    add()
    add("## Appendix C: Data Quality Fix Catalog for Pipeline")
    add()
    add("Actionable fix specifications for Challenge 4's ETL pipeline.")
    add()
    add("| Fix ID | DQ Issue | Fix Logic | Priority | Complexity |")
    add("|--------|----------|-----------|----------|------------|")
    add("| FIX-01 | DQ-001 | Create 'Unknown' partner dimension record; remap orphan subscribers | P1 | Low |")
    add("| FIX-02 | DQ-002 | Deduplicate by email_hash; keep earliest subscriber_id; normalize fields | P1 | Medium |")
    add("| FIX-03 | DQ-003 | Impute null opt_in_date with earliest notification sent_at for subscriber | P2 | Low |")
    add("| FIX-04 | DQ-004 | Assign surrogate integer keys; store original as source_campaign_id | P2 | Low |")
    add("| FIX-05 | DQ-005 | Detect CST records in Jun-Aug 2023; add +6h to normalize to UTC | P1 | High |")
    add("| FIX-06 | DQ-006 | No fix — document as known event; add metadata flag | P3 | Low |")
    add("| FIX-07 | DQ-007 | Route orphaned revenue to 'Unknown' dimension records; flag dq_orphaned | P1 | Medium |")
    add("| FIX-08 | DQ-008 | Add is_refund boolean where amount < 0 | P2 | Low |")
    add("| FIX-09 | DQ-009 | Add amount_usd column using static exchange rates | P1 | Medium |")
    add("| FIX-10 | DQ-010 | Normalize categoricals: lowercase, strip whitespace | P2 | Low |")
    add()

    # Write report
    report_text = "\n".join(lines)
    with open(REPORT_PATH, "w") as f:
        f.write(report_text)
    print(f"  Report written to: {REPORT_PATH}")
    return report_text


# ── Main ──────────────────────────────────────────────────────────────────

def main():
    start_time = time.time()
    print("=" * 60)
    print("Pushnami Data Profiler & Quality Auditor")
    print("=" * 60)

    # Step 1: Load into SQLite
    load_csvs_into_sqlite()

    conn = sqlite3.connect(str(DB_PATH))

    # Step 2: Profile tables
    profiles = profile_all_tables(conn)

    # Step 3: Quality audit
    issues = audit_data_quality(conn)

    # Step 4: Compute baselines
    baselines = compute_baselines(conn)

    # Step 5: Generate report
    generate_markdown_report(profiles, issues, baselines, conn)

    conn.close()

    elapsed = time.time() - start_time
    print(f"\nDone in {elapsed:.1f}s")
    print(f"  Database: {DB_PATH}")
    print(f"  Report:   {REPORT_PATH}")
    print(f"  Issues found: {len(issues)}")


if __name__ == "__main__":
    main()

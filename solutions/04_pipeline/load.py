"""Load module — Write transformed DataFrames to SQLite warehouse."""

import logging
import sqlite3
from pathlib import Path

import pandas as pd

logger = logging.getLogger(__name__)

# Table load order (dimensions before facts for FK integrity)
LOAD_ORDER = [
    "dim_date", "dim_partner", "dim_channel", "dim_device", "dim_region",
    "dim_subscriber", "dim_campaign", "fact_notification", "fact_revenue",
]


def create_indexes(conn: sqlite3.Connection):
    """Create indexes for query performance."""
    indexes = [
        "CREATE INDEX IF NOT EXISTS idx_dim_sub_id ON dim_subscriber(subscriber_id)",
        "CREATE INDEX IF NOT EXISTS idx_dim_sub_email ON dim_subscriber(email_hash)",
        "CREATE INDEX IF NOT EXISTS idx_dim_sub_partner ON dim_subscriber(partner_key)",
        "CREATE INDEX IF NOT EXISTS idx_dim_camp_source ON dim_campaign(source_campaign_id)",
        "CREATE INDEX IF NOT EXISTS idx_dim_camp_partner ON dim_campaign(partner_key)",
        "CREATE INDEX IF NOT EXISTS idx_fn_notif_id ON fact_notification(notification_id)",
        "CREATE INDEX IF NOT EXISTS idx_fn_date ON fact_notification(date_key)",
        "CREATE INDEX IF NOT EXISTS idx_fn_campaign ON fact_notification(campaign_key)",
        "CREATE INDEX IF NOT EXISTS idx_fn_subscriber ON fact_notification(subscriber_key)",
        "CREATE INDEX IF NOT EXISTS idx_fn_partner ON fact_notification(partner_key)",
        "CREATE INDEX IF NOT EXISTS idx_fn_sent ON fact_notification(sent_at)",
        "CREATE INDEX IF NOT EXISTS idx_fr_rev_id ON fact_revenue(revenue_id)",
        "CREATE INDEX IF NOT EXISTS idx_fr_date ON fact_revenue(date_key)",
        "CREATE INDEX IF NOT EXISTS idx_fr_campaign ON fact_revenue(campaign_key)",
        "CREATE INDEX IF NOT EXISTS idx_fr_subscriber ON fact_revenue(subscriber_key)",
        "CREATE INDEX IF NOT EXISTS idx_fr_partner ON fact_revenue(partner_key)",
        "CREATE INDEX IF NOT EXISTS idx_fr_notification ON fact_revenue(notification_key)",
    ]
    logger.info("Creating indexes...")
    for sql in indexes:
        conn.execute(sql)
    conn.commit()


def load_all(tables: dict, db_path: Path, full_load: bool = True) -> dict:
    """Load all tables to SQLite. Returns dict of row counts loaded."""
    logger.info("=" * 50)
    logger.info("LOAD PHASE")
    logger.info("=" * 50)
    logger.info(f"Database: {db_path}")

    conn = sqlite3.connect(str(db_path))
    counts = {}

    for table_name in LOAD_ORDER:
        if table_name not in tables:
            continue

        df = tables[table_name]
        if_exists = "replace" if full_load else "append"

        logger.info(f"  Loading {table_name} ({len(df):,} rows, mode={if_exists})...")

        # For large tables, use chunked loading
        if len(df) > 500_000:
            # Drop and recreate for full load
            if full_load:
                conn.execute(f"DROP TABLE IF EXISTS {table_name}")
            chunk_size = 100_000
            for i in range(0, len(df), chunk_size):
                chunk = df.iloc[i:i + chunk_size]
                mode = "replace" if (full_load and i == 0) else "append"
                chunk.to_sql(table_name, conn, if_exists=mode, index=False)
        else:
            df.to_sql(table_name, conn, if_exists=if_exists, index=False)

        counts[table_name] = len(df)

    create_indexes(conn)
    conn.close()
    logger.info("Load complete.")
    return counts

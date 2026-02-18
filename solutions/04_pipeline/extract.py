"""Extract module — Read raw CSVs and apply optional incremental filtering."""

import logging
from pathlib import Path
from datetime import datetime

import pandas as pd

logger = logging.getLogger(__name__)

# Primary timestamp column for each table (used for --since filtering)
TIMESTAMP_COLUMNS = {
    "partner_sites": "onboard_date",
    "subscribers": "opt_in_date",
    "campaigns": "created_at",
    "notifications": "sent_at",
    "revenue_events": "event_timestamp",
}

TABLES = ["partner_sites", "subscribers", "campaigns", "notifications", "revenue_events"]


def read_csv(table_name: str, output_dir: Path, since: datetime | None = None) -> pd.DataFrame:
    """Read a single CSV, optionally filtering by --since timestamp."""
    csv_path = output_dir / f"{table_name}.csv"
    logger.info(f"Reading {csv_path}...")

    if table_name == "notifications":
        # Chunked reading for the 2M-row table
        chunks = []
        for chunk in pd.read_csv(csv_path, chunksize=500_000):
            if since:
                ts_col = TIMESTAMP_COLUMNS[table_name]
                chunk = chunk[
                    (chunk[ts_col].notna()) & (chunk[ts_col] != "") &
                    (chunk[ts_col] >= since.strftime("%Y-%m-%d %H:%M:%S"))
                ]
            chunks.append(chunk)
        df = pd.concat(chunks, ignore_index=True)
    else:
        df = pd.read_csv(csv_path)
        if since:
            ts_col = TIMESTAMP_COLUMNS[table_name]
            mask = (df[ts_col].notna()) & (df[ts_col] != "")
            mask = mask & (df[ts_col] >= since.strftime("%Y-%m-%d %H:%M:%S"))
            df = df[mask]

    logger.info(f"  Read {len(df):,} rows from {table_name}")
    return df


def extract_all(output_dir: Path, since: datetime | None = None) -> dict[str, pd.DataFrame]:
    """Read all 5 CSVs and return as dict of DataFrames."""
    logger.info("=" * 50)
    logger.info("EXTRACT PHASE")
    logger.info("=" * 50)
    if since:
        logger.info(f"Incremental mode: --since {since}")
    else:
        logger.info("Full load mode")

    raw = {}
    for table in TABLES:
        raw[table] = read_csv(table, output_dir, since)

    return raw

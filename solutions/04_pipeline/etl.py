"""ETL Pipeline — Main entry point for the Pushnami data warehouse pipeline.

Usage:
    python solutions/04_pipeline/etl.py                          # Full load
    python solutions/04_pipeline/etl.py --since "2024-06-01"     # Incremental
    python solutions/04_pipeline/etl.py --output-dir ./output     # Custom data dir
"""

import argparse
import logging
import sys
import time
from datetime import datetime
from pathlib import Path

from extract import extract_all
from transform import transform_all, DQCounters
from load import load_all
from validate import validate_all

logger = logging.getLogger(__name__)

# Defaults
DEFAULT_OUTPUT_DIR = Path(__file__).resolve().parent.parent.parent / "output"
DEFAULT_DB_PATH = Path(__file__).resolve().parent.parent / "pushnami_warehouse.db"


def setup_logging(verbose: bool = False):
    """Configure logging for the pipeline."""
    level = logging.DEBUG if verbose else logging.INFO
    fmt = "%(asctime)s [%(levelname)s] %(name)s: %(message)s"
    logging.basicConfig(level=level, format=fmt, datefmt="%Y-%m-%d %H:%M:%S")


def print_summary(
    mode: str,
    start_time: float,
    end_time: float,
    raw: dict,
    counters: DQCounters,
    load_counts: dict,
    validation_results: list,
):
    """Print a structured run summary."""
    duration = end_time - start_time
    started = datetime.fromtimestamp(start_time).strftime("%Y-%m-%d %H:%M:%S")
    finished = datetime.fromtimestamp(end_time).strftime("%Y-%m-%d %H:%M:%S")

    passed = sum(1 for r in validation_results if r[0])
    total = len(validation_results)

    summary = f"""
{'=' * 55}
PIPELINE RUN SUMMARY
{'=' * 55}
Mode:     {mode}
Started:  {started}
Finished: {finished}
Duration: {duration:.1f}s

Records Read:
  partner_sites:   {len(raw.get('partner_sites', [])):>10,}
  subscribers:     {len(raw.get('subscribers', [])):>10,}
  campaigns:       {len(raw.get('campaigns', [])):>10,}
  notifications:   {len(raw.get('notifications', [])):>10,}
  revenue_events:  {len(raw.get('revenue_events', [])):>10,}

DQ Fixes Applied:
  Subscribers deduped:       {counters.subscribers_deduped:>8,}
  Null opt-in imputed:       {counters.null_optin_imputed:>8,}
  TZ corrections:            {counters.tz_corrections:>8,}
  Orphaned revenue flagged:  {counters.orphaned_revenue_flagged:>8,}
  Refunds flagged:           {counters.refunds_flagged:>8,}
  Currency normalized:       {counters.currency_normalized:>8,}
  Categoricals normalized:   {counters.categoricals_normalized:>8,}
  Phantom partners handled:  {counters.phantom_partners_handled:>8,}

Records Loaded:"""

    for table_name, count in load_counts.items():
        summary += f"\n  {table_name + ':':25s}{count:>10,}"

    summary += f"""

Validation: {passed}/{total} checks passed
{'=' * 55}"""

    logger.info(summary)


def main():
    parser = argparse.ArgumentParser(
        description="Pushnami ETL Pipeline — Transform raw CSVs into a dimensional warehouse."
    )
    parser.add_argument(
        "--output-dir",
        type=Path,
        default=DEFAULT_OUTPUT_DIR,
        help=f"Directory containing raw CSV files (default: {DEFAULT_OUTPUT_DIR})",
    )
    parser.add_argument(
        "--db-path",
        type=Path,
        default=DEFAULT_DB_PATH,
        help=f"Path for the SQLite warehouse database (default: {DEFAULT_DB_PATH})",
    )
    parser.add_argument(
        "--since",
        type=str,
        default=None,
        help="Incremental load: only process records after this timestamp (YYYY-MM-DD or YYYY-MM-DD HH:MM:SS)",
    )
    parser.add_argument(
        "--verbose", "-v",
        action="store_true",
        help="Enable debug logging",
    )
    args = parser.parse_args()

    setup_logging(args.verbose)
    start_time = time.time()

    since = None
    mode = "Full Load"
    if args.since:
        since = datetime.strptime(args.since, "%Y-%m-%d %H:%M:%S" if " " in args.since else "%Y-%m-%d")
        mode = f"Incremental (since {args.since})"

    logger.info("=" * 55)
    logger.info("PUSHNAMI ETL PIPELINE")
    logger.info("=" * 55)
    logger.info(f"Mode: {mode}")
    logger.info(f"Data directory: {args.output_dir}")
    logger.info(f"Database: {args.db_path}")

    # Verify data directory exists
    if not args.output_dir.exists():
        logger.error(f"Data directory not found: {args.output_dir}")
        sys.exit(1)

    # --- EXTRACT ---
    raw = extract_all(args.output_dir, since=since)

    # --- TRANSFORM ---
    counters = DQCounters()
    tables = transform_all(raw, counters)

    # --- LOAD ---
    full_load = since is None
    load_counts = load_all(tables, args.db_path, full_load=full_load)

    # --- VALIDATE ---
    validation_results = validate_all(args.db_path)

    # --- SUMMARY ---
    end_time = time.time()
    print_summary(mode, start_time, end_time, raw, counters, load_counts, validation_results)

    # Exit with error if any validation failed
    failures = [r for r in validation_results if not r[0]]
    if failures:
        logger.warning(f"{len(failures)} validation check(s) failed — review above")
        sys.exit(1)

    logger.info("Pipeline completed successfully.")


if __name__ == "__main__":
    main()

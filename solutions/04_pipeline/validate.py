"""Validate module — Post-load data quality and integrity checks."""

import logging
import sqlite3
from pathlib import Path

import pandas as pd

logger = logging.getLogger(__name__)


def run_check(conn: sqlite3.Connection, name: str, sql: str, expected_fn) -> tuple[bool, str]:
    """Run a single validation check. Returns (passed, message)."""
    result = pd.read_sql(sql, conn).iloc[0, 0]
    passed = expected_fn(result)
    status = "PASS" if passed else "FAIL"
    msg = f"  [{status}] {name}: {result}"
    if passed:
        logger.info(msg)
    else:
        logger.warning(msg)
    return passed, msg


def validate_all(db_path: Path) -> list[tuple[bool, str]]:
    """Run all validation checks against the warehouse database."""
    logger.info("=" * 50)
    logger.info("VALIDATE PHASE")
    logger.info("=" * 50)

    conn = sqlite3.connect(str(db_path))
    results = []

    # Check 1: Row counts are reasonable
    results.append(run_check(
        conn, "fact_notification row count",
        "SELECT COUNT(*) FROM fact_notification",
        lambda x: x >= 1_900_000,  # Should be ~2M
    ))

    results.append(run_check(
        conn, "fact_revenue row count",
        "SELECT COUNT(*) FROM fact_revenue",
        lambda x: x >= 190_000,  # Should be ~200K
    ))

    # Check 2: Referential integrity — all FK values exist in dimensions
    results.append(run_check(
        conn, "fact_notification → dim_campaign FK integrity",
        """SELECT COUNT(*) FROM fact_notification fn
           LEFT JOIN dim_campaign dc ON fn.campaign_key = dc.campaign_key
           WHERE dc.campaign_key IS NULL""",
        lambda x: x == 0,
    ))

    results.append(run_check(
        conn, "fact_notification → dim_subscriber FK integrity",
        """SELECT COUNT(*) FROM fact_notification fn
           LEFT JOIN dim_subscriber ds ON fn.subscriber_key = ds.subscriber_key
           WHERE ds.subscriber_key IS NULL""",
        lambda x: x == 0,
    ))

    results.append(run_check(
        conn, "fact_notification → dim_partner FK integrity",
        """SELECT COUNT(*) FROM fact_notification fn
           LEFT JOIN dim_partner dp ON fn.partner_key = dp.partner_key
           WHERE dp.partner_key IS NULL""",
        lambda x: x == 0,
    ))

    results.append(run_check(
        conn, "fact_revenue → dim_campaign FK integrity",
        """SELECT COUNT(*) FROM fact_revenue fr
           LEFT JOIN dim_campaign dc ON fr.campaign_key = dc.campaign_key
           WHERE dc.campaign_key IS NULL""",
        lambda x: x == 0,
    ))

    # Check 3: No duplicate primary keys
    results.append(run_check(
        conn, "dim_subscriber no duplicate subscriber_keys",
        """SELECT COUNT(*) - COUNT(DISTINCT subscriber_key) FROM dim_subscriber""",
        lambda x: x == 0,
    ))

    results.append(run_check(
        conn, "fact_notification no duplicate notification_ids",
        """SELECT COUNT(*) - COUNT(DISTINCT notification_id) FROM fact_notification""",
        lambda x: x == 0,
    ))

    # Check 4: Key metrics sanity
    results.append(run_check(
        conn, "Delivery rate between 85% and 98%",
        """SELECT ROUND(100.0 * SUM(is_delivered) / COUNT(*), 1) FROM fact_notification""",
        lambda x: 85.0 <= x <= 98.0,
    ))

    results.append(run_check(
        conn, "CTR between 1% and 10%",
        """SELECT ROUND(100.0 * SUM(is_clicked) / NULLIF(SUM(is_delivered), 0), 1)
           FROM fact_notification""",
        lambda x: 1.0 <= x <= 10.0,
    ))

    # Check 5: DQ fix verification
    results.append(run_check(
        conn, "No duplicate email_hashes in current dim_subscriber",
        """SELECT COUNT(*) FROM (
             SELECT email_hash FROM dim_subscriber
             WHERE dw_is_current = 1 AND email_hash != 'UNKNOWN'
             GROUP BY email_hash HAVING COUNT(*) > 1
           )""",
        lambda x: x == 0,
    ))

    results.append(run_check(
        conn, "Orphaned revenue flagged correctly",
        """SELECT COUNT(*) FROM fact_revenue WHERE is_orphaned = 1""",
        lambda x: x > 5000,  # Should be ~5,974
    ))

    results.append(run_check(
        conn, "All amount_usd values populated",
        """SELECT COUNT(*) FROM fact_revenue WHERE amount_usd IS NULL""",
        lambda x: x == 0,
    ))

    conn.close()

    passed = sum(1 for r in results if r[0])
    total = len(results)
    logger.info(f"\nValidation: {passed}/{total} checks passed")
    return results

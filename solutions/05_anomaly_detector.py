"""Metric Anomaly Detector — Monitors key Pushnami metrics and generates Slack alerts.

Usage:
    python solutions/05_anomaly_detector.py
    python solutions/05_anomaly_detector.py --lookback-days 14 --threshold 1.5
    python solutions/05_anomaly_detector.py --output solutions/05_anomaly_alerts.json
"""

import argparse
import json
import logging
import sqlite3
import sys
from datetime import datetime
from pathlib import Path

import pandas as pd
import numpy as np

logger = logging.getLogger(__name__)

DEFAULT_DB = Path(__file__).resolve().parent / "pushnami_warehouse.db"


# ---------------------------------------------------------------------------
# Data retrieval
# ---------------------------------------------------------------------------

def get_daily_metrics(conn: sqlite3.Connection) -> pd.DataFrame:
    """Get daily aggregated notification metrics."""
    return pd.read_sql("""
        SELECT
            dd.full_date AS date,
            COUNT(*)                                          AS notifications_sent,
            SUM(fn.is_delivered)                              AS delivered,
            SUM(fn.is_clicked)                                AS clicked,
            SUM(fn.is_converted)                              AS converted,
            ROUND(100.0 * SUM(fn.is_delivered) / COUNT(*), 4) AS delivery_rate,
            ROUND(100.0 * SUM(fn.is_clicked) / NULLIF(SUM(fn.is_delivered), 0), 4) AS ctr
        FROM fact_notification fn
        JOIN dim_date dd ON fn.date_key = dd.date_key
        GROUP BY dd.full_date
        ORDER BY dd.full_date
    """, conn, parse_dates=["date"])


def get_daily_metrics_by_partner(conn: sqlite3.Connection) -> pd.DataFrame:
    """Get daily notification metrics grouped by partner."""
    return pd.read_sql("""
        SELECT
            dd.full_date AS date,
            dp.partner_site_id,
            dp.site_name,
            dp.tier,
            COUNT(*)                                          AS notifications_sent,
            SUM(fn.is_delivered)                              AS delivered,
            SUM(fn.is_clicked)                                AS clicked,
            ROUND(100.0 * SUM(fn.is_delivered) / COUNT(*), 4) AS delivery_rate
        FROM fact_notification fn
        JOIN dim_date dd ON fn.date_key = dd.date_key
        JOIN dim_partner dp ON fn.partner_key = dp.partner_key
        WHERE dp.partner_key != -1
        GROUP BY dd.full_date, dp.partner_site_id
        ORDER BY dd.full_date
    """, conn, parse_dates=["date"])


def get_daily_metrics_by_campaign_type(conn: sqlite3.Connection) -> pd.DataFrame:
    """Get daily CTR by campaign type."""
    return pd.read_sql("""
        SELECT
            dd.full_date AS date,
            dc.campaign_type,
            COUNT(*)                                          AS notifications_sent,
            SUM(fn.is_delivered)                              AS delivered,
            SUM(fn.is_clicked)                                AS clicked,
            ROUND(100.0 * SUM(fn.is_clicked) / NULLIF(SUM(fn.is_delivered), 0), 4) AS ctr
        FROM fact_notification fn
        JOIN dim_date dd ON fn.date_key = dd.date_key
        JOIN dim_campaign dc ON fn.campaign_key = dc.campaign_key
        WHERE dc.campaign_key != -1
        GROUP BY dd.full_date, dc.campaign_type
        ORDER BY dd.full_date
    """, conn, parse_dates=["date"])


def get_daily_revenue_by_partner(conn: sqlite3.Connection) -> pd.DataFrame:
    """Get daily revenue per notification by partner."""
    return pd.read_sql("""
        SELECT
            dd.full_date AS date,
            dp.partner_site_id,
            dp.site_name,
            fn_agg.notifications_sent,
            COALESCE(rev_agg.total_revenue_usd, 0) AS total_revenue_usd,
            CASE WHEN fn_agg.notifications_sent > 0
                 THEN ROUND(COALESCE(rev_agg.total_revenue_usd, 0) / fn_agg.notifications_sent, 6)
                 ELSE 0 END AS revenue_per_notification
        FROM (
            SELECT date_key, partner_key, COUNT(*) AS notifications_sent
            FROM fact_notification
            GROUP BY date_key, partner_key
        ) fn_agg
        JOIN dim_date dd ON fn_agg.date_key = dd.date_key
        JOIN dim_partner dp ON fn_agg.partner_key = dp.partner_key
        LEFT JOIN (
            SELECT date_key, partner_key, SUM(amount_usd) AS total_revenue_usd
            FROM fact_revenue
            WHERE is_refund = 0
            GROUP BY date_key, partner_key
        ) rev_agg ON fn_agg.date_key = rev_agg.date_key
                  AND fn_agg.partner_key = rev_agg.partner_key
        WHERE dp.partner_key != -1
        ORDER BY dd.full_date
    """, conn, parse_dates=["date"])


def get_daily_subscriber_optins(conn: sqlite3.Connection) -> pd.DataFrame:
    """Get daily new subscriber opt-ins."""
    return pd.read_sql("""
        SELECT
            substr(opt_in_date, 1, 10) AS date,
            COUNT(*) AS new_subscribers
        FROM dim_subscriber
        WHERE opt_in_date IS NOT NULL
          AND subscriber_key != -1
        GROUP BY substr(opt_in_date, 1, 10)
        ORDER BY date
    """, conn, parse_dates=["date"])


# ---------------------------------------------------------------------------
# Anomaly detection
# ---------------------------------------------------------------------------

def detect_anomalies_zscore(
    series: pd.Series,
    lookback: int,
    threshold: float,
    min_periods: int = 5,
) -> list[dict]:
    """Detect anomalies using z-score against a trailing mean/std.

    Returns list of dicts with index, value, z_score, mean, std for each anomaly.
    """
    rolling_mean = series.rolling(window=lookback, min_periods=min_periods).mean().shift(1)
    rolling_std = series.rolling(window=lookback, min_periods=min_periods).std().shift(1)

    # Avoid division by zero — require minimum std
    rolling_std = rolling_std.clip(lower=1e-6)

    z_scores = (series - rolling_mean) / rolling_std

    anomalies = []
    for idx in z_scores.index:
        z = z_scores.loc[idx]
        if pd.notna(z) and abs(z) >= threshold:
            anomalies.append({
                "index": idx,
                "value": float(series.loc[idx]),
                "z_score": round(float(z), 2),
                "baseline_mean": round(float(rolling_mean.loc[idx]), 4),
                "baseline_std": round(float(rolling_std.loc[idx]), 4),
                "direction": "above" if z > 0 else "below",
            })
    return anomalies


# ---------------------------------------------------------------------------
# Alert generation
# ---------------------------------------------------------------------------

def make_slack_alert(
    metric_name: str,
    dimension: str,
    dimension_value: str,
    date: str,
    current_value: float,
    baseline_mean: float,
    z_score: float,
    direction: str,
    context: str,
    severity: str = "warning",
) -> dict:
    """Build a simulated Slack alert JSON object."""
    emoji = ":red_circle:" if severity == "critical" else ":warning:"
    direction_arrow = ":arrow_up:" if direction == "above" else ":arrow_down:"
    pct_change = ((current_value - baseline_mean) / baseline_mean * 100) if baseline_mean else 0

    return {
        "channel": "#data-alerts",
        "username": "Pushnami Anomaly Bot",
        "icon_emoji": emoji,
        "ts": datetime.now().isoformat(),
        "anomaly": {
            "metric": metric_name,
            "dimension": dimension,
            "dimension_value": dimension_value,
            "date": date,
            "current_value": round(current_value, 4),
            "baseline_mean": round(baseline_mean, 4),
            "z_score": z_score,
            "pct_change": round(pct_change, 1),
            "direction": direction,
            "severity": severity,
        },
        "context": context,
        "text": (
            f"{emoji} *Anomaly Detected: {metric_name}* {direction_arrow}\n"
            f"*{dimension}:* {dimension_value}\n"
            f"*Date:* {date}\n"
            f"*Current:* {current_value:.4f}  |  *Baseline:* {baseline_mean:.4f}  "
            f"({pct_change:+.1f}%)\n"
            f"*Z-Score:* {z_score:.2f} ({severity})\n"
            f"*Context:* {context}"
        ),
    }


def classify_severity(z_score: float, threshold: float) -> str:
    """Classify alert severity based on z-score magnitude."""
    if abs(z_score) >= threshold * 1.5:
        return "critical"
    return "warning"


# ---------------------------------------------------------------------------
# Monitoring checks
# ---------------------------------------------------------------------------

def check_overall_delivery_rate(daily: pd.DataFrame, lookback: int, threshold: float) -> list[dict]:
    """Check overall delivery rate for anomalies."""
    anomalies = detect_anomalies_zscore(daily["delivery_rate"], lookback, threshold)
    alerts = []
    for a in anomalies:
        date = str(daily.loc[a["index"], "date"].date())
        alerts.append(make_slack_alert(
            metric_name="Delivery Rate (Overall)",
            dimension="overall", dimension_value="all",
            date=date,
            current_value=a["value"],
            baseline_mean=a["baseline_mean"],
            z_score=a["z_score"],
            direction=a["direction"],
            context="Overall delivery rate deviation — check for provider issues or partner-level drops.",
            severity=classify_severity(a["z_score"], threshold),
        ))
    return alerts


def check_partner_delivery_rate(by_partner: pd.DataFrame, lookback: int, threshold: float) -> list[dict]:
    """Check delivery rate per partner, flag the worst offenders."""
    alerts = []
    for pid, group in by_partner.groupby("partner_site_id"):
        group = group.sort_values("date").reset_index(drop=True)
        if len(group) < lookback:
            continue
        anomalies = detect_anomalies_zscore(group["delivery_rate"], lookback, threshold)
        for a in anomalies:
            date = str(group.loc[a["index"], "date"].date())
            site_name = group.loc[a["index"], "site_name"]
            tier = group.loc[a["index"], "tier"]
            alerts.append(make_slack_alert(
                metric_name="Delivery Rate (Partner)",
                dimension="partner", dimension_value=f"{pid} ({site_name})",
                date=date,
                current_value=a["value"],
                baseline_mean=a["baseline_mean"],
                z_score=a["z_score"],
                direction=a["direction"],
                context=f"Partner tier: {tier}. Investigate subscriber list quality or send frequency changes.",
                severity=classify_severity(a["z_score"], threshold),
            ))
    return alerts


def check_ctr_by_campaign_type(by_type: pd.DataFrame, lookback: int, threshold: float) -> list[dict]:
    """Check CTR per campaign type for anomalies."""
    alerts = []
    for ctype, group in by_type.groupby("campaign_type"):
        group = group.sort_values("date").reset_index(drop=True)
        if len(group) < lookback:
            continue
        anomalies = detect_anomalies_zscore(group["ctr"], lookback, threshold)
        for a in anomalies:
            date = str(group.loc[a["index"], "date"].date())
            alerts.append(make_slack_alert(
                metric_name="CTR (Campaign Type)",
                dimension="campaign_type", dimension_value=ctype,
                date=date,
                current_value=a["value"],
                baseline_mean=a["baseline_mean"],
                z_score=a["z_score"],
                direction=a["direction"],
                context=f"CTR anomaly for '{ctype}' campaigns — review creative or targeting changes.",
                severity=classify_severity(a["z_score"], threshold),
            ))
    return alerts


def check_revenue_per_notification(rev_by_partner: pd.DataFrame, lookback: int, threshold: float) -> list[dict]:
    """Check revenue per notification overall for anomalies."""
    daily_rev = rev_by_partner.groupby("date").agg(
        total_revenue_usd=("total_revenue_usd", "sum"),
        notifications_sent=("notifications_sent", "sum"),
    ).reset_index()
    daily_rev["rpn"] = daily_rev["total_revenue_usd"] / daily_rev["notifications_sent"].clip(lower=1)
    daily_rev = daily_rev.sort_values("date").reset_index(drop=True)

    anomalies = detect_anomalies_zscore(daily_rev["rpn"], lookback, threshold)
    alerts = []
    for a in anomalies:
        date = str(daily_rev.loc[a["index"], "date"].date())
        # Find which partner contributed most to the deviation
        day_data = rev_by_partner[rev_by_partner["date"] == daily_rev.loc[a["index"], "date"]]
        if not day_data.empty:
            top_contrib = day_data.sort_values("revenue_per_notification", ascending=(a["direction"] == "below")).iloc[0]
            context = (
                f"Largest contributor: {top_contrib['partner_site_id']} ({top_contrib['site_name']}) "
                f"with RPN={top_contrib['revenue_per_notification']:.4f}."
            )
        else:
            context = "No partner-level detail available."
        alerts.append(make_slack_alert(
            metric_name="Revenue per Notification (Overall)",
            dimension="overall", dimension_value="all",
            date=date,
            current_value=a["value"],
            baseline_mean=a["baseline_mean"],
            z_score=a["z_score"],
            direction=a["direction"],
            context=context,
            severity=classify_severity(a["z_score"], threshold),
        ))
    return alerts


def check_subscriber_optin_rate(optins: pd.DataFrame, lookback: int, threshold: float) -> list[dict]:
    """Check daily subscriber opt-in volume vs trailing average."""
    optins = optins.sort_values("date").reset_index(drop=True)
    anomalies = detect_anomalies_zscore(optins["new_subscribers"], lookback, threshold)
    alerts = []
    for a in anomalies:
        date = str(optins.loc[a["index"], "date"].date())
        alerts.append(make_slack_alert(
            metric_name="Subscriber Opt-in Rate",
            dimension="overall", dimension_value="all",
            date=date,
            current_value=a["value"],
            baseline_mean=a["baseline_mean"],
            z_score=a["z_score"],
            direction=a["direction"],
            context="Daily new subscriber volume anomaly — check partner onboarding or acquisition campaigns.",
            severity=classify_severity(a["z_score"], threshold),
        ))
    return alerts


# ---------------------------------------------------------------------------
# Main
# ---------------------------------------------------------------------------

def run_anomaly_detection(db_path: Path, lookback_days: int, threshold: float) -> list[dict]:
    """Run all anomaly checks and return list of alerts."""
    conn = sqlite3.connect(str(db_path))

    logger.info("Loading daily metrics...")
    daily = get_daily_metrics(conn)
    by_partner = get_daily_metrics_by_partner(conn)
    by_campaign_type = get_daily_metrics_by_campaign_type(conn)
    rev_by_partner = get_daily_revenue_by_partner(conn)
    optins = get_daily_subscriber_optins(conn)
    conn.close()

    logger.info(f"Data range: {daily['date'].min().date()} to {daily['date'].max().date()}")
    logger.info(f"Lookback: {lookback_days} days, Threshold: {threshold} std devs")

    all_alerts = []

    logger.info("Checking overall delivery rate...")
    all_alerts.extend(check_overall_delivery_rate(daily, lookback_days, threshold))

    logger.info("Checking partner-level delivery rate...")
    all_alerts.extend(check_partner_delivery_rate(by_partner, lookback_days, threshold))

    logger.info("Checking CTR by campaign type...")
    all_alerts.extend(check_ctr_by_campaign_type(by_campaign_type, lookback_days, threshold))

    logger.info("Checking revenue per notification...")
    all_alerts.extend(check_revenue_per_notification(rev_by_partner, lookback_days, threshold))

    logger.info("Checking subscriber opt-in rate...")
    all_alerts.extend(check_subscriber_optin_rate(optins, lookback_days, threshold))

    # Sort alerts by severity (critical first), then by date descending
    severity_order = {"critical": 0, "warning": 1}
    all_alerts.sort(key=lambda a: (severity_order.get(a["anomaly"]["severity"], 2), a["anomaly"]["date"]))

    return all_alerts


def main():
    parser = argparse.ArgumentParser(description="Pushnami Metric Anomaly Detector")
    parser.add_argument("--db-path", type=Path, default=DEFAULT_DB, help="Path to warehouse database")
    parser.add_argument("--lookback-days", type=int, default=7, help="Trailing window for baseline (default: 7)")
    parser.add_argument("--threshold", type=float, default=2.0, help="Z-score threshold for anomalies (default: 2.0)")
    parser.add_argument("--output", type=str, default=None, help="Output file path (default: stdout + solutions/05_anomaly_alerts.json)")
    parser.add_argument("--verbose", "-v", action="store_true", help="Enable debug logging")
    args = parser.parse_args()

    level = logging.DEBUG if args.verbose else logging.INFO
    logging.basicConfig(level=level, format="%(asctime)s [%(levelname)s] %(message)s", datefmt="%Y-%m-%d %H:%M:%S")

    if not args.db_path.exists():
        logger.error(f"Database not found: {args.db_path}")
        sys.exit(1)

    alerts = run_anomaly_detection(args.db_path, args.lookback_days, args.threshold)

    # Summary
    critical = sum(1 for a in alerts if a["anomaly"]["severity"] == "critical")
    warning = len(alerts) - critical
    logger.info(f"\nDetected {len(alerts)} anomalies: {critical} critical, {warning} warning")

    # Output
    output_data = {
        "run_timestamp": datetime.now().isoformat(),
        "config": {
            "lookback_days": args.lookback_days,
            "threshold": args.threshold,
            "database": str(args.db_path),
        },
        "summary": {
            "total_alerts": len(alerts),
            "critical": critical,
            "warning": warning,
        },
        "alerts": alerts,
    }

    output_json = json.dumps(output_data, indent=2, default=str)

    output_path = args.output or str(Path(__file__).resolve().parent / "05_anomaly_alerts.json")
    Path(output_path).write_text(output_json)
    logger.info(f"Alerts written to {output_path}")

    # Also print to stdout
    print(output_json)


if __name__ == "__main__":
    main()

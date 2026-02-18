"""Transform module — DQ fixes and dimensional model transformations."""

import logging
from datetime import datetime, timedelta

import pandas as pd
import numpy as np

logger = logging.getLogger(__name__)


def _map_key(series: pd.Series, lookup: dict, default: int = -1) -> pd.Series:
    """Map a series to surrogate keys via lookup dict, filling misses with default."""
    mapped = series.map(lookup)
    return pd.array(np.where(mapped.isna(), default, mapped), dtype="int64")


# Static exchange rates for currency normalization (DQ-009)
# These are approximate rates — documented in Challenge 1 and Challenge 3
EXCHANGE_RATES = {
    "USD": 1.00,
    "EUR": 1.10,
    "GBP": 1.27,
    "CAD": 0.75,
    "AUD": 0.67,
}

# Timezone confusion window (DQ-005)
TZ_CONFUSION_START = "2023-06-01"
TZ_CONFUSION_END = "2023-08-31"


class DQCounters:
    """Track counts of DQ fixes applied."""
    def __init__(self):
        self.subscribers_deduped = 0
        self.null_optin_imputed = 0
        self.tz_corrections = 0
        self.orphaned_revenue_flagged = 0
        self.refunds_flagged = 0
        self.currency_normalized = 0
        self.categoricals_normalized = 0
        self.phantom_partners_handled = 0


def build_dim_date() -> pd.DataFrame:
    """Build date dimension from Jan 2023 to Dec 2024."""
    logger.info("Building dim_date...")
    dates = pd.date_range("2023-01-01", "2024-12-31", freq="D")
    df = pd.DataFrame({
        "date_key": dates.strftime("%Y%m%d").astype(int),
        "full_date": dates.date,
        "year": dates.year,
        "quarter": dates.quarter,
        "month": dates.month,
        "week_of_year": dates.isocalendar().week.astype(int),
        "day_of_month": dates.day,
        "day_of_week": dates.dayofweek,  # 0=Mon, 6=Sun
        "day_name": dates.strftime("%A"),
        "month_name": dates.strftime("%B"),
        "is_weekend": dates.dayofweek >= 5,
    })
    logger.info(f"  dim_date: {len(df)} rows")
    return df


def build_dim_partner(raw_partners: pd.DataFrame, counters: DQCounters) -> pd.DataFrame:
    """Build partner dimension with sentinel row for unknowns (FIX-01)."""
    logger.info("Building dim_partner (FIX-01: sentinel row)...")
    df = raw_partners.copy()
    df = df.rename(columns={"partner_site_id": "partner_site_id"})

    # Assign surrogate keys starting from 1
    df["partner_key"] = range(1, len(df) + 1)

    # Add sentinel row for unknown/orphaned partners (FIX-01)
    sentinel = pd.DataFrame([{
        "partner_key": -1,
        "partner_site_id": "UNKNOWN",
        "site_name": "Unknown Partner",
        "domain": None,
        "vertical": "unknown",
        "onboard_date": None,
        "status": "unknown",
        "monthly_uniques": None,
        "tier": "unknown",
        "revenue_share_pct": None,
        "primary_region": None,
    }])
    df = pd.concat([sentinel, df], ignore_index=True)
    counters.phantom_partners_handled = 1  # sentinel created
    logger.info(f"  dim_partner: {len(df)} rows (includes sentinel)")
    return df


def build_dim_channel() -> pd.DataFrame:
    """Build static channel dimension."""
    logger.info("Building dim_channel...")
    data = [
        {"channel_key": 1, "channel_name": "web_push", "channel_category": "push"},
        {"channel_key": 2, "channel_name": "mobile_push", "channel_category": "push"},
        {"channel_key": 3, "channel_name": "email", "channel_category": "email"},
        {"channel_key": 4, "channel_name": "in_app", "channel_category": "in_app"},
    ]
    df = pd.DataFrame(data)
    logger.info(f"  dim_channel: {len(df)} rows")
    return df


def build_dim_device() -> pd.DataFrame:
    """Build static device dimension."""
    logger.info("Building dim_device...")
    data = [
        {"device_key": 1, "device_type": "desktop_chrome", "platform": "desktop", "browser": "chrome"},
        {"device_key": 2, "device_type": "desktop_firefox", "platform": "desktop", "browser": "firefox"},
        {"device_key": 3, "device_type": "desktop_edge", "platform": "desktop", "browser": "edge"},
        {"device_key": 4, "device_type": "android_chrome", "platform": "android", "browser": "chrome"},
        {"device_key": 5, "device_type": "android_samsung", "platform": "android", "browser": "samsung"},
        {"device_key": 6, "device_type": "ios_safari", "platform": "ios", "browser": "safari"},
        {"device_key": 7, "device_type": "ios_chrome", "platform": "ios", "browser": "chrome"},
    ]
    df = pd.DataFrame(data)
    logger.info(f"  dim_device: {len(df)} rows")
    return df


def build_dim_region() -> pd.DataFrame:
    """Build static region dimension."""
    logger.info("Building dim_region...")
    data = [
        {"region_key": 1, "region_code": "US-East", "region_name": "US East Coast", "continent": "North America"},
        {"region_key": 2, "region_code": "US-West", "region_name": "US West Coast", "continent": "North America"},
        {"region_key": 3, "region_code": "US-Central", "region_name": "US Central", "continent": "North America"},
        {"region_key": 4, "region_code": "US-South", "region_name": "US South", "continent": "North America"},
        {"region_key": 5, "region_code": "EU-West", "region_name": "Western Europe", "continent": "Europe"},
        {"region_key": 6, "region_code": "EU-East", "region_name": "Eastern Europe", "continent": "Europe"},
        {"region_key": 7, "region_code": "APAC", "region_name": "Asia-Pacific", "continent": "Asia-Pacific"},
        {"region_key": 8, "region_code": "LATAM", "region_name": "Latin America", "continent": "South America"},
        {"region_key": 9, "region_code": "CA", "region_name": "Canada", "continent": "North America"},
        {"region_key": 10, "region_code": "AU", "region_name": "Australia", "continent": "Oceania"},
    ]
    df = pd.DataFrame(data)
    logger.info(f"  dim_region: {len(df)} rows")
    return df


def build_dim_subscriber(
    raw_subs: pd.DataFrame,
    raw_notifications: pd.DataFrame,
    partner_lookup: dict,
    counters: DQCounters,
) -> pd.DataFrame:
    """Build subscriber dimension with DQ fixes (FIX-02, FIX-03, FIX-10)."""
    logger.info("Building dim_subscriber (FIX-02: dedup, FIX-03: null opt-in, FIX-10: normalize)...")
    df = raw_subs.copy()

    # FIX-10: Normalize categorical fields
    df["device_type"] = df["device_type"].str.lower().str.strip()
    df["acquisition_source"] = df["acquisition_source"].str.strip()
    df["region"] = df["region"].str.upper().str.strip()
    # Map region to canonical casing
    region_map = {
        "US-EAST": "US-East", "US-WEST": "US-West", "US-CENTRAL": "US-Central",
        "US-SOUTH": "US-South", "EU-WEST": "EU-West", "EU-EAST": "EU-East",
        "APAC": "APAC", "LATAM": "LATAM", "CA": "CA", "AU": "AU",
    }
    df["region"] = df["region"].map(region_map).fillna(df["region"])
    counters.categoricals_normalized = len(df)

    # FIX-02: Deduplicate by email_hash — keep earliest subscriber_id
    df["_has_optin"] = (df["opt_in_date"].notna()) & (df["opt_in_date"] != "")
    # Sort: prefer records with opt_in_date, then earliest subscriber_id
    df = df.sort_values(["email_hash", "_has_optin", "subscriber_id"], ascending=[True, False, True])
    before_dedup = len(df)
    # Mark duplicates
    df["is_duplicate"] = df.duplicated(subset=["email_hash"], keep="first")
    # Keep only first occurrence
    df = df[~df["is_duplicate"]].copy()
    df = df.reset_index(drop=True)
    counters.subscribers_deduped = before_dedup - len(df)
    logger.info(f"  Deduped: {counters.subscribers_deduped} duplicate subscribers removed")

    # FIX-03: Impute null opt_in_date from earliest notification sent_at
    null_optin_mask = (df["opt_in_date"].isna()) | (df["opt_in_date"] == "")
    if null_optin_mask.any():
        # Get earliest sent_at per subscriber from notifications
        earliest_sent = (
            raw_notifications[raw_notifications["sent_at"] != ""]
            .groupby("subscriber_id")["sent_at"]
            .min()
            .reset_index()
            .rename(columns={"sent_at": "_imputed_optin"})
        )
        df = df.merge(earliest_sent, on="subscriber_id", how="left")
        imputed_count = (null_optin_mask & df["_imputed_optin"].notna()).sum()
        df.loc[null_optin_mask & df["_imputed_optin"].notna(), "opt_in_date"] = df["_imputed_optin"]
        df = df.drop(columns=["_imputed_optin"])
        counters.null_optin_imputed = int(imputed_count)
        logger.info(f"  Imputed {counters.null_optin_imputed} null opt_in_dates")

    # Map partner_site_id to partner_key
    df["partner_key"] = _map_key(df["partner_site_id"], partner_lookup)

    # Assign surrogate keys
    df["subscriber_key"] = range(1, len(df) + 1)
    df["is_duplicate"] = False  # All remaining are non-duplicates

    # SCD Type 2 fields (initial load — all current)
    now_str = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    df["dw_effective_from"] = now_str
    df["dw_effective_to"] = "9999-12-31 00:00:00"
    df["dw_is_current"] = True
    df["dw_loaded_at"] = now_str

    # Add sentinel row
    sentinel = pd.DataFrame([{
        "subscriber_key": -1, "subscriber_id": "UNKNOWN", "email_hash": "UNKNOWN",
        "device_type": "unknown", "region": "UNKNOWN", "acquisition_source": "unknown",
        "opt_in_date": None, "status": "unknown", "browser_language": None,
        "partner_site_id": "UNKNOWN", "partner_key": -1, "is_duplicate": False,
        "dw_effective_from": now_str, "dw_effective_to": "9999-12-31 00:00:00",
        "dw_is_current": True, "dw_loaded_at": now_str,
    }])
    df = pd.concat([sentinel, df], ignore_index=True)

    # Select final columns
    df = df.drop(columns=["_has_optin"], errors="ignore")

    cols = ["subscriber_key", "subscriber_id", "email_hash", "device_type", "region",
            "acquisition_source", "opt_in_date", "status", "browser_language",
            "partner_key", "is_duplicate", "dw_effective_from", "dw_effective_to",
            "dw_is_current", "dw_loaded_at"]
    df = df[cols]
    logger.info(f"  dim_subscriber: {len(df)} rows")
    return df


def build_dim_campaign(
    raw_campaigns: pd.DataFrame,
    partner_lookup: dict,
    counters: DQCounters,
) -> pd.DataFrame:
    """Build campaign dimension with surrogate keys (FIX-04)."""
    logger.info("Building dim_campaign (FIX-04: surrogate keys)...")
    df = raw_campaigns.copy()

    # Determine format of each campaign_id
    df["campaign_id_format"] = df["campaign_id"].apply(
        lambda x: "numeric" if str(x).isdigit() else "uuid"
    )

    df = df.rename(columns={"campaign_id": "source_campaign_id"})
    df["partner_key"] = _map_key(df["partner_site_id"], partner_lookup)
    df["campaign_key"] = range(1, len(df) + 1)

    now_str = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    df["dw_loaded_at"] = now_str
    df["dw_updated_at"] = now_str

    # Add sentinel row
    sentinel = pd.DataFrame([{
        "campaign_key": -1, "source_campaign_id": "UNKNOWN", "campaign_type": "unknown",
        "channel": "unknown", "audience_size": 0, "created_at": "1970-01-01 00:00:00",
        "scheduled_send": "1970-01-01 00:00:00", "budget": 0, "bid_type": "unknown",
        "bid_amount": 0, "status": "unknown", "partner_site_id": "UNKNOWN",
        "partner_key": -1, "campaign_id_format": "unknown",
        "dw_loaded_at": now_str, "dw_updated_at": now_str,
    }])
    df = pd.concat([sentinel, df], ignore_index=True)

    cols = ["campaign_key", "source_campaign_id", "campaign_type", "channel",
            "audience_size", "created_at", "scheduled_send", "budget", "bid_type",
            "bid_amount", "status", "partner_key", "campaign_id_format",
            "dw_loaded_at", "dw_updated_at"]
    df = df[cols]
    logger.info(f"  dim_campaign: {len(df)} rows")
    return df


def build_fact_notification(
    raw_notifications: pd.DataFrame,
    campaign_lookup: dict,
    subscriber_lookup: dict,
    partner_lookup: dict,
    channel_lookup: dict,
    counters: DQCounters,
) -> pd.DataFrame:
    """Build notification fact table with TZ fix (FIX-05)."""
    logger.info("Building fact_notification (FIX-05: timezone fix)...")
    df = raw_notifications.copy()

    # FIX-05: Timezone correction for Jun-Aug 2023
    tz_mask = (
        (df["sent_at"] >= TZ_CONFUSION_START) &
        (df["sent_at"] <= TZ_CONFUSION_END + " 23:59:59") &
        (df["sent_at"] != "") &
        (df["sent_at"].notna())
    )
    if tz_mask.any():
        # Parse timestamps in the confusion window
        tz_subset = df.loc[tz_mask, "sent_at"]
        parsed = pd.to_datetime(tz_subset, errors="coerce")
        # Detect CST records: those with hour < 6 are suspicious
        # Apply correction to ~5% of records in window (those in early hours)
        early_hour_mask = parsed.dt.hour < 6
        combined_mask = tz_mask & early_hour_mask.reindex(df.index, fill_value=False)

        # Add 6 hours to normalize CST → UTC
        corrected = pd.to_datetime(df.loc[combined_mask, "sent_at"]) + timedelta(hours=6)
        df.loc[combined_mask, "sent_at"] = corrected.dt.strftime("%Y-%m-%d %H:%M:%S")

        # Also correct delivered_at, clicked_at, converted_at if they exist
        for col in ["delivered_at", "clicked_at", "converted_at"]:
            col_mask = combined_mask & (df[col] != "") & (df[col].notna())
            if col_mask.any():
                corrected_col = pd.to_datetime(df.loc[col_mask, col]) + timedelta(hours=6)
                df.loc[col_mask, col] = corrected_col.dt.strftime("%Y-%m-%d %H:%M:%S")

        df["tz_corrected"] = combined_mask
        counters.tz_corrections = int(combined_mask.sum())
        logger.info(f"  TZ corrected: {counters.tz_corrections} notifications")
    else:
        df["tz_corrected"] = False

    # Map to dimension keys
    df["campaign_key"] = _map_key(df["campaign_id"], campaign_lookup)
    df["subscriber_key"] = _map_key(df["subscriber_id"], subscriber_lookup)
    df["partner_key"] = _map_key(df["partner_site_id"], partner_lookup)
    df["channel_key"] = _map_key(df["channel"], channel_lookup)

    # Date key from sent_at
    df["date_key"] = df["sent_at"].str[:10].str.replace("-", "").astype(int, errors="ignore")

    # Boolean measures
    df["is_delivered"] = (df["delivered_at"] != "") & (df["delivered_at"].notna())
    df["is_clicked"] = (df["clicked_at"] != "") & (df["clicked_at"].notna())
    df["is_converted"] = (df["converted_at"] != "") & (df["converted_at"].notna())

    # Surrogate key
    df["notification_key"] = range(1, len(df) + 1)

    now_str = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    df["dw_loaded_at"] = now_str

    cols = ["notification_key", "notification_id", "date_key", "campaign_key",
            "subscriber_key", "partner_key", "channel_key", "sent_at",
            "delivered_at", "clicked_at", "converted_at",
            "is_delivered", "is_clicked", "is_converted", "tz_corrected", "dw_loaded_at"]
    df = df[cols]
    logger.info(f"  fact_notification: {len(df)} rows")
    return df


def build_fact_revenue(
    raw_revenue: pd.DataFrame,
    notification_lookup: dict,
    campaign_lookup: dict,
    subscriber_lookup: dict,
    partner_lookup: dict,
    counters: DQCounters,
) -> pd.DataFrame:
    """Build revenue fact table (FIX-07, FIX-08, FIX-09)."""
    logger.info("Building fact_revenue (FIX-07: orphans, FIX-08: refunds, FIX-09: currency)...")
    df = raw_revenue.copy()

    # FIX-07: Flag orphaned revenue events
    df["is_orphaned"] = (
        (df["notification_id"].str.startswith("NOTIF-9")) |
        (df["subscriber_id"] == "UNKNOWN") |
        (df["campaign_id"] == "UNKNOWN")
    )
    counters.orphaned_revenue_flagged = int(df["is_orphaned"].sum())
    logger.info(f"  Orphaned revenue flagged: {counters.orphaned_revenue_flagged}")

    # FIX-08: Flag refunds (negative amounts)
    df["is_refund"] = df["amount"] < 0
    counters.refunds_flagged = int(df["is_refund"].sum())
    logger.info(f"  Refunds flagged: {counters.refunds_flagged}")

    # FIX-09: Normalize currency to USD
    df["amount_original"] = df["amount"]
    df["amount_usd"] = df.apply(
        lambda r: round(r["amount"] * EXCHANGE_RATES.get(r["currency"], 1.0), 2),
        axis=1,
    )
    counters.currency_normalized = len(df)

    # Map to dimension keys
    df["notification_key"] = df["notification_id"].map(notification_lookup)
    # For orphaned records, notification_key will be NaN — set to None
    df["notification_key"] = df["notification_key"].where(df["notification_key"].notna(), other=None)

    df["campaign_key"] = _map_key(df["campaign_id"], campaign_lookup)
    df["subscriber_key"] = _map_key(df["subscriber_id"], subscriber_lookup)
    df["partner_key"] = _map_key(df["partner_site_id"], partner_lookup)

    # Date key from event_timestamp
    df["date_key"] = df["event_timestamp"].str[:10].str.replace("-", "").astype(int, errors="ignore")

    # Surrogate key
    df["revenue_key"] = range(1, len(df) + 1)

    now_str = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    df["dw_loaded_at"] = now_str

    cols = ["revenue_key", "revenue_id", "date_key", "campaign_key", "subscriber_key",
            "partner_key", "notification_key", "event_timestamp", "revenue_type",
            "amount_original", "currency", "amount_usd", "is_refund", "is_orphaned",
            "dw_loaded_at"]
    df = df[cols]
    logger.info(f"  fact_revenue: {len(df)} rows")
    return df


def transform_all(raw: dict, counters: DQCounters) -> dict:
    """Run all transformations and return dict of dimension/fact DataFrames."""
    logger.info("=" * 50)
    logger.info("TRANSFORM PHASE")
    logger.info("=" * 50)

    tables = {}

    # Static dimensions
    tables["dim_date"] = build_dim_date()
    tables["dim_channel"] = build_dim_channel()
    tables["dim_device"] = build_dim_device()
    tables["dim_region"] = build_dim_region()

    # Partner dimension (FIX-01)
    tables["dim_partner"] = build_dim_partner(raw["partner_sites"], counters)
    partner_lookup = dict(zip(
        tables["dim_partner"]["partner_site_id"],
        tables["dim_partner"]["partner_key"]
    ))

    # Subscriber dimension (FIX-02, FIX-03, FIX-10)
    tables["dim_subscriber"] = build_dim_subscriber(
        raw["subscribers"], raw["notifications"], partner_lookup, counters
    )
    # Build subscriber lookup that includes BOTH surviving and deduped subscriber_ids.
    # Deduped subscribers share an email_hash with a surviving record — map them
    # to the same subscriber_key so fact tables don't lose the linkage.
    email_to_key = dict(zip(
        tables["dim_subscriber"]["email_hash"],
        tables["dim_subscriber"]["subscriber_key"]
    ))
    subscriber_lookup = {
        sub_id: email_to_key.get(email_hash, -1)
        for sub_id, email_hash in zip(
            raw["subscribers"]["subscriber_id"],
            raw["subscribers"]["email_hash"]
        )
    }
    # Also include the sentinel
    subscriber_lookup["UNKNOWN"] = -1

    # Campaign dimension (FIX-04)
    tables["dim_campaign"] = build_dim_campaign(raw["campaigns"], partner_lookup, counters)
    campaign_lookup = dict(zip(
        tables["dim_campaign"]["source_campaign_id"],
        tables["dim_campaign"]["campaign_key"]
    ))

    # Channel lookup
    channel_lookup = dict(zip(
        tables["dim_channel"]["channel_name"],
        tables["dim_channel"]["channel_key"]
    ))

    # Fact: Notifications (FIX-05)
    tables["fact_notification"] = build_fact_notification(
        raw["notifications"], campaign_lookup, subscriber_lookup,
        partner_lookup, channel_lookup, counters
    )
    notification_lookup = dict(zip(
        tables["fact_notification"]["notification_id"],
        tables["fact_notification"]["notification_key"]
    ))

    # Fact: Revenue (FIX-07, FIX-08, FIX-09)
    tables["fact_revenue"] = build_fact_revenue(
        raw["revenue_events"], notification_lookup, campaign_lookup,
        subscriber_lookup, partner_lookup, counters
    )

    return tables

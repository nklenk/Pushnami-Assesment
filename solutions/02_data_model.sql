-- ============================================================================
-- Pushnami Analytics Data Warehouse — Dimensional Model
-- Challenge 2: Data Model Design
-- ============================================================================
-- PostgreSQL dialect
-- Star schema with 7 dimensions and 2 fact tables
-- ============================================================================

-- ============================================================================
-- ENTITY-RELATIONSHIP DIAGRAM (Mermaid)
-- ============================================================================
/*
```mermaid
erDiagram
    dim_date {
        int date_key PK
        date full_date
        int year
        int quarter
        int month
        int week_of_year
        int day_of_month
        int day_of_week
        varchar day_name
        varchar month_name
        boolean is_weekend
    }

    dim_partner {
        int partner_key PK
        varchar partner_site_id
        varchar site_name
        varchar domain
        varchar vertical
        date onboard_date
        varchar status
        int monthly_uniques
        varchar tier
        numeric revenue_share_pct
        varchar primary_region
        timestamp dw_loaded_at
        timestamp dw_updated_at
    }

    dim_subscriber {
        int subscriber_key PK
        varchar subscriber_id
        varchar email_hash
        varchar device_type
        varchar region
        varchar acquisition_source
        timestamp opt_in_date
        varchar status
        varchar browser_language
        int partner_key FK
        boolean is_duplicate
        timestamp dw_effective_from
        timestamp dw_effective_to
        boolean dw_is_current
        timestamp dw_loaded_at
    }

    dim_campaign {
        int campaign_key PK
        varchar source_campaign_id
        varchar campaign_type
        varchar channel
        int audience_size
        timestamp created_at
        timestamp scheduled_send
        numeric budget
        varchar bid_type
        numeric bid_amount
        varchar status
        int partner_key FK
        varchar campaign_id_format
        timestamp dw_loaded_at
        timestamp dw_updated_at
    }

    dim_channel {
        int channel_key PK
        varchar channel_name
        varchar channel_category
    }

    dim_device {
        int device_key PK
        varchar device_type
        varchar platform
        varchar browser
    }

    dim_region {
        int region_key PK
        varchar region_code
        varchar region_name
        varchar continent
    }

    fact_notification {
        bigint notification_key PK
        varchar notification_id
        int date_key FK
        int campaign_key FK
        int subscriber_key FK
        int partner_key FK
        int channel_key FK
        timestamp sent_at
        timestamp delivered_at
        timestamp clicked_at
        timestamp converted_at
        boolean is_delivered
        boolean is_clicked
        boolean is_converted
        boolean tz_corrected
        timestamp dw_loaded_at
    }

    fact_revenue {
        bigint revenue_key PK
        varchar revenue_id
        int date_key FK
        int campaign_key FK
        int subscriber_key FK
        int partner_key FK
        bigint notification_key FK
        timestamp event_timestamp
        varchar revenue_type
        numeric amount_original
        varchar currency
        numeric amount_usd
        boolean is_refund
        boolean is_orphaned
        timestamp dw_loaded_at
    }

    fact_notification }o--|| dim_date : "date_key"
    fact_notification }o--|| dim_campaign : "campaign_key"
    fact_notification }o--|| dim_subscriber : "subscriber_key"
    fact_notification }o--|| dim_partner : "partner_key"
    fact_notification }o--|| dim_channel : "channel_key"

    fact_revenue }o--|| dim_date : "date_key"
    fact_revenue }o--|| dim_campaign : "campaign_key"
    fact_revenue }o--|| dim_subscriber : "subscriber_key"
    fact_revenue }o--|| dim_partner : "partner_key"
    fact_revenue }o--o| fact_notification : "notification_key"

    dim_subscriber }o--|| dim_partner : "partner_key"
    dim_campaign }o--|| dim_partner : "partner_key"
```
*/


-- ============================================================================
-- DIMENSION TABLES
-- ============================================================================

-- ────────────────────────────────────────────────────────────────────────────
-- dim_date — Standard date dimension (Type 0, static)
-- Grain: One row per calendar date
-- ────────────────────────────────────────────────────────────────────────────
CREATE TABLE dim_date (
    date_key        INTEGER PRIMARY KEY,           -- YYYYMMDD format
    full_date       DATE NOT NULL UNIQUE,
    year            SMALLINT NOT NULL,
    quarter         SMALLINT NOT NULL,
    month           SMALLINT NOT NULL,
    week_of_year    SMALLINT NOT NULL,
    day_of_month    SMALLINT NOT NULL,
    day_of_week     SMALLINT NOT NULL,             -- 0=Mon, 6=Sun (ISO)
    day_name        VARCHAR(9) NOT NULL,
    month_name      VARCHAR(9) NOT NULL,
    is_weekend      BOOLEAN NOT NULL DEFAULT FALSE
);

-- ────────────────────────────────────────────────────────────────────────────
-- dim_partner — Publisher/partner site dimension (SCD Type 1)
-- Grain: One row per partner site; overwrites on update
-- Note: Includes a sentinel row (partner_key = -1) for unknown/orphaned refs
-- ────────────────────────────────────────────────────────────────────────────
CREATE TABLE dim_partner (
    partner_key         SERIAL PRIMARY KEY,
    partner_site_id     VARCHAR(10) NOT NULL,
    site_name           VARCHAR(100) NOT NULL,
    domain              VARCHAR(200),
    vertical            VARCHAR(50) NOT NULL,
    onboard_date        DATE,
    status              VARCHAR(20) NOT NULL DEFAULT 'unknown',
    monthly_uniques     INTEGER,
    tier                VARCHAR(20) NOT NULL DEFAULT 'unknown',
    revenue_share_pct   NUMERIC(5,2),
    primary_region      VARCHAR(20),
    -- DW metadata
    dw_loaded_at        TIMESTAMP NOT NULL DEFAULT NOW(),
    dw_updated_at       TIMESTAMP NOT NULL DEFAULT NOW()
);

CREATE UNIQUE INDEX idx_dim_partner_site_id ON dim_partner(partner_site_id);

-- Sentinel row for orphaned references (DQ-001)
INSERT INTO dim_partner (partner_key, partner_site_id, site_name, vertical, status, tier, dw_loaded_at, dw_updated_at)
VALUES (-1, 'UNKNOWN', 'Unknown Partner', 'unknown', 'unknown', 'unknown', NOW(), NOW());

-- ────────────────────────────────────────────────────────────────────────────
-- dim_subscriber — Subscriber dimension (SCD Type 2)
-- Grain: One row per subscriber per version (status changes tracked)
-- Deduplication: Resolved by email_hash; original subscriber_id preserved
-- ────────────────────────────────────────────────────────────────────────────
CREATE TABLE dim_subscriber (
    subscriber_key      SERIAL PRIMARY KEY,
    subscriber_id       VARCHAR(15) NOT NULL,       -- Original source ID
    email_hash          VARCHAR(16) NOT NULL,        -- Dedup key
    device_type         VARCHAR(30) NOT NULL,        -- Normalized: lowercase
    region              VARCHAR(20) NOT NULL,         -- Normalized: uppercase
    acquisition_source  VARCHAR(30) NOT NULL,         -- Normalized: trimmed
    opt_in_date         TIMESTAMP,                    -- Null for ~1% (DQ-003)
    status              VARCHAR(20) NOT NULL,
    browser_language    VARCHAR(10),
    partner_key         INTEGER NOT NULL REFERENCES dim_partner(partner_key),
    is_duplicate        BOOLEAN NOT NULL DEFAULT FALSE,
    -- SCD Type 2 tracking
    dw_effective_from   TIMESTAMP NOT NULL DEFAULT NOW(),
    dw_effective_to     TIMESTAMP DEFAULT '9999-12-31'::TIMESTAMP,
    dw_is_current       BOOLEAN NOT NULL DEFAULT TRUE,
    dw_loaded_at        TIMESTAMP NOT NULL DEFAULT NOW()
);

CREATE INDEX idx_dim_subscriber_id ON dim_subscriber(subscriber_id);
CREATE INDEX idx_dim_subscriber_email ON dim_subscriber(email_hash);
CREATE INDEX idx_dim_subscriber_partner ON dim_subscriber(partner_key);
CREATE INDEX idx_dim_subscriber_current ON dim_subscriber(dw_is_current) WHERE dw_is_current = TRUE;

-- Sentinel row for unknown subscribers (DQ-007 orphaned revenue)
INSERT INTO dim_subscriber (subscriber_key, subscriber_id, email_hash, device_type, region,
    acquisition_source, status, partner_key, is_duplicate, dw_is_current, dw_loaded_at)
VALUES (-1, 'UNKNOWN', 'UNKNOWN', 'unknown', 'UNKNOWN', 'unknown', 'unknown', -1, FALSE, TRUE, NOW());

-- ────────────────────────────────────────────────────────────────────────────
-- dim_campaign — Campaign dimension (SCD Type 1)
-- Grain: One row per campaign
-- Note: source_campaign_id stores original format (numeric or UUID, DQ-004)
-- ────────────────────────────────────────────────────────────────────────────
CREATE TABLE dim_campaign (
    campaign_key        SERIAL PRIMARY KEY,
    source_campaign_id  VARCHAR(50) NOT NULL,        -- Original ID (numeric or UUID)
    campaign_type       VARCHAR(30) NOT NULL,
    channel             VARCHAR(20) NOT NULL,
    audience_size       INTEGER,
    created_at          TIMESTAMP NOT NULL,
    scheduled_send      TIMESTAMP NOT NULL,
    budget              NUMERIC(12,2) NOT NULL DEFAULT 0,
    bid_type            VARCHAR(10) NOT NULL,
    bid_amount          NUMERIC(10,4) NOT NULL DEFAULT 0,
    status              VARCHAR(20) NOT NULL,
    partner_key         INTEGER NOT NULL REFERENCES dim_partner(partner_key),
    campaign_id_format  VARCHAR(10) NOT NULL DEFAULT 'uuid',  -- 'numeric' or 'uuid'
    -- DW metadata
    dw_loaded_at        TIMESTAMP NOT NULL DEFAULT NOW(),
    dw_updated_at       TIMESTAMP NOT NULL DEFAULT NOW()
);

CREATE UNIQUE INDEX idx_dim_campaign_source_id ON dim_campaign(source_campaign_id);
CREATE INDEX idx_dim_campaign_partner ON dim_campaign(partner_key);
CREATE INDEX idx_dim_campaign_type ON dim_campaign(campaign_type);

-- Sentinel row for unknown campaigns (DQ-007 orphaned revenue)
INSERT INTO dim_campaign (campaign_key, source_campaign_id, campaign_type, channel,
    created_at, scheduled_send, bid_type, status, partner_key, dw_loaded_at, dw_updated_at)
VALUES (-1, 'UNKNOWN', 'unknown', 'unknown',
    '1970-01-01'::TIMESTAMP, '1970-01-01'::TIMESTAMP, 'unknown', 'unknown', -1, NOW(), NOW());

-- ────────────────────────────────────────────────────────────────────────────
-- dim_channel — Notification channel dimension (Type 0, static)
-- Grain: One row per channel
-- ────────────────────────────────────────────────────────────────────────────
CREATE TABLE dim_channel (
    channel_key         SERIAL PRIMARY KEY,
    channel_name        VARCHAR(20) NOT NULL UNIQUE,
    channel_category    VARCHAR(20) NOT NULL          -- 'push', 'email', 'in_app'
);

INSERT INTO dim_channel (channel_name, channel_category) VALUES
    ('web_push', 'push'),
    ('mobile_push', 'push'),
    ('email', 'email'),
    ('in_app', 'in_app');

-- ────────────────────────────────────────────────────────────────────────────
-- dim_device — Device type dimension (Type 0, static after normalization)
-- Grain: One row per device type
-- ────────────────────────────────────────────────────────────────────────────
CREATE TABLE dim_device (
    device_key          SERIAL PRIMARY KEY,
    device_type         VARCHAR(30) NOT NULL UNIQUE,  -- Normalized lowercase
    platform            VARCHAR(20) NOT NULL,          -- 'desktop', 'android', 'ios'
    browser             VARCHAR(20) NOT NULL           -- 'chrome', 'firefox', 'edge', 'safari', 'samsung'
);

INSERT INTO dim_device (device_type, platform, browser) VALUES
    ('desktop_chrome', 'desktop', 'chrome'),
    ('desktop_firefox', 'desktop', 'firefox'),
    ('desktop_edge', 'desktop', 'edge'),
    ('android_chrome', 'android', 'chrome'),
    ('android_samsung', 'android', 'samsung'),
    ('ios_safari', 'ios', 'safari'),
    ('ios_chrome', 'ios', 'chrome');

-- ────────────────────────────────────────────────────────────────────────────
-- dim_region — Geographic region dimension (Type 0, static after normalization)
-- Grain: One row per region
-- ────────────────────────────────────────────────────────────────────────────
CREATE TABLE dim_region (
    region_key          SERIAL PRIMARY KEY,
    region_code         VARCHAR(20) NOT NULL UNIQUE,   -- Normalized to consistent case
    region_name         VARCHAR(50) NOT NULL,
    continent           VARCHAR(20) NOT NULL
);

INSERT INTO dim_region (region_code, region_name, continent) VALUES
    ('US-East', 'US East Coast', 'North America'),
    ('US-West', 'US West Coast', 'North America'),
    ('US-Central', 'US Central', 'North America'),
    ('US-South', 'US South', 'North America'),
    ('EU-West', 'Western Europe', 'Europe'),
    ('EU-East', 'Eastern Europe', 'Europe'),
    ('APAC', 'Asia-Pacific', 'Asia-Pacific'),
    ('LATAM', 'Latin America', 'South America'),
    ('CA', 'Canada', 'North America'),
    ('AU', 'Australia', 'Oceania');


-- ============================================================================
-- FACT TABLES
-- ============================================================================

-- ────────────────────────────────────────────────────────────────────────────
-- fact_notification — Notification event fact table
-- Grain: One row per notification sent
-- This is a transaction fact table tracking the full delivery funnel:
--   sent → delivered → clicked → converted
-- ────────────────────────────────────────────────────────────────────────────
CREATE TABLE fact_notification (
    notification_key    BIGSERIAL PRIMARY KEY,
    notification_id     VARCHAR(20) NOT NULL,
    -- Dimension keys
    date_key            INTEGER NOT NULL REFERENCES dim_date(date_key),
    campaign_key        INTEGER NOT NULL REFERENCES dim_campaign(campaign_key),
    subscriber_key      INTEGER NOT NULL REFERENCES dim_subscriber(subscriber_key),
    partner_key         INTEGER NOT NULL REFERENCES dim_partner(partner_key),
    channel_key         INTEGER NOT NULL REFERENCES dim_channel(channel_key),
    -- Timestamps (degenerate dimensions / for precise time analysis)
    sent_at             TIMESTAMP NOT NULL,
    delivered_at        TIMESTAMP,
    clicked_at          TIMESTAMP,
    converted_at        TIMESTAMP,
    -- Boolean measures for efficient aggregation
    is_delivered        BOOLEAN NOT NULL DEFAULT FALSE,
    is_clicked          BOOLEAN NOT NULL DEFAULT FALSE,
    is_converted        BOOLEAN NOT NULL DEFAULT FALSE,
    -- DQ flags
    tz_corrected        BOOLEAN NOT NULL DEFAULT FALSE,  -- True if timestamp was adjusted for CST (DQ-005)
    -- DW metadata
    dw_loaded_at        TIMESTAMP NOT NULL DEFAULT NOW()
);

CREATE UNIQUE INDEX idx_fact_notif_id ON fact_notification(notification_id);
CREATE INDEX idx_fact_notif_date ON fact_notification(date_key);
CREATE INDEX idx_fact_notif_campaign ON fact_notification(campaign_key);
CREATE INDEX idx_fact_notif_subscriber ON fact_notification(subscriber_key);
CREATE INDEX idx_fact_notif_partner ON fact_notification(partner_key);
CREATE INDEX idx_fact_notif_sent ON fact_notification(sent_at);

-- ────────────────────────────────────────────────────────────────────────────
-- fact_revenue — Revenue event fact table
-- Grain: One row per revenue event (monetization event)
-- Note: Multiple revenue events can map to a single notification (upsells)
-- ────────────────────────────────────────────────────────────────────────────
CREATE TABLE fact_revenue (
    revenue_key         BIGSERIAL PRIMARY KEY,
    revenue_id          VARCHAR(15) NOT NULL,
    -- Dimension keys
    date_key            INTEGER NOT NULL REFERENCES dim_date(date_key),
    campaign_key        INTEGER NOT NULL REFERENCES dim_campaign(campaign_key),
    subscriber_key      INTEGER NOT NULL REFERENCES dim_subscriber(subscriber_key),
    partner_key         INTEGER NOT NULL REFERENCES dim_partner(partner_key),
    notification_key    BIGINT REFERENCES fact_notification(notification_key),  -- Nullable for orphans
    -- Measures
    event_timestamp     TIMESTAMP NOT NULL,
    revenue_type        VARCHAR(20) NOT NULL,
    amount_original     NUMERIC(12,2) NOT NULL,       -- Original amount in source currency
    currency            VARCHAR(3) NOT NULL DEFAULT 'USD',
    amount_usd          NUMERIC(12,2) NOT NULL,       -- Normalized to USD (DQ-009)
    -- DQ flags
    is_refund           BOOLEAN NOT NULL DEFAULT FALSE, -- True if amount < 0 (DQ-008)
    is_orphaned         BOOLEAN NOT NULL DEFAULT FALSE, -- True if notification_id was unmatched (DQ-007)
    -- DW metadata
    dw_loaded_at        TIMESTAMP NOT NULL DEFAULT NOW()
);

CREATE UNIQUE INDEX idx_fact_rev_id ON fact_revenue(revenue_id);
CREATE INDEX idx_fact_rev_date ON fact_revenue(date_key);
CREATE INDEX idx_fact_rev_campaign ON fact_revenue(campaign_key);
CREATE INDEX idx_fact_rev_subscriber ON fact_revenue(subscriber_key);
CREATE INDEX idx_fact_rev_partner ON fact_revenue(partner_key);
CREATE INDEX idx_fact_rev_notification ON fact_revenue(notification_key);
CREATE INDEX idx_fact_rev_timestamp ON fact_revenue(event_timestamp);


-- ============================================================================
-- PART B: METRIC DEFINITIONS
-- ============================================================================
-- Each metric includes:
--   - Business Definition
--   - SQL Definition (runnable against the dimensional model above)
--   - Denominator Logic
--   - Edge Cases
--   - Assumptions
-- ============================================================================


-- ────────────────────────────────────────────────────────────────────────────
-- METRIC 1: Subscriber Acquisition Cost by Channel
-- ────────────────────────────────────────────────────────────────────────────
/*
BUSINESS DEFINITION:
  The average cost to acquire one new subscriber through each notification
  channel. Cost is derived from campaign budgets, allocated proportionally
  to the subscribers acquired during that campaign's active period.

DENOMINATOR LOGIC:
  Count of distinct subscribers whose opt_in_date falls within the campaign's
  active window (created_at to end of scheduled send day), grouped by channel.
  Excludes subscribers with null opt_in_date (cannot attribute to a campaign).

EDGE CASES:
  - Subscribers acquired organically (no matching campaign) have zero cost
  - Campaigns with zero new subscribers produce infinite cost per sub — excluded
  - A subscriber may be exposed to campaigns on multiple channels — attributed
    to the channel of the first campaign they were exposed to before opt-in
  - Shared campaign costs: budget is the total spend; we divide by subscribers
    acquired, not subscribers targeted

ASSUMPTIONS:
  - Campaign budget represents actual spend (not just allocated budget)
  - Subscriber attribution: a subscriber is attributed to a channel based on
    the partner_site_id match and temporal overlap with campaign schedule
  - Campaigns with status = 'cancelled' are excluded (no spend assumed)
*/

-- Metric 1 SQL:
SELECT
    dc.channel                                   AS channel,
    COUNT(DISTINCT ds.subscriber_key)             AS subscribers_acquired,
    SUM(dc.budget)                                AS total_spend,
    ROUND(
        SUM(dc.budget) / NULLIF(COUNT(DISTINCT ds.subscriber_key), 0),
        2
    )                                             AS cost_per_subscriber
FROM dim_campaign dc
JOIN dim_subscriber ds
    ON ds.partner_key = dc.partner_key
    AND ds.opt_in_date BETWEEN dc.created_at AND dc.scheduled_send + INTERVAL '1 day'
    AND ds.dw_is_current = TRUE
WHERE dc.status != 'cancelled'
  AND ds.opt_in_date IS NOT NULL
GROUP BY dc.channel
ORDER BY cost_per_subscriber;


-- ────────────────────────────────────────────────────────────────────────────
-- METRIC 2: Notification Delivery Rate
-- ────────────────────────────────────────────────────────────────────────────
/*
BUSINESS DEFINITION:
  The percentage of sent notifications that were successfully delivered to the
  subscriber's device. A core platform health metric — drops indicate technical
  issues with browser compatibility, service workers, or device tokens.

DENOMINATOR LOGIC:
  All notifications in fact_notification where sent_at IS NOT NULL.
  Numerator: notifications where is_delivered = TRUE.
  Excludes no records — every sent notification is counted.

EDGE CASES:
  - Notifications with NULL delivered_at are counted as NOT delivered (is_delivered = FALSE)
  - Timezone-corrected records (tz_corrected = TRUE) are included — timestamps
    have been normalized, so delivery status is reliable
  - The Feb 2024 volume spike inflates the denominator — consider filtering
    or providing with/without-spike views

ASSUMPTIONS:
  - A non-null delivered_at timestamp is a reliable signal of delivery
  - Platform-level delivery (to device) does not guarantee user visibility
    (notification may be dismissed by OS)
*/

-- Metric 2 SQL: Overall
SELECT
    COUNT(*) AS total_sent,
    SUM(CASE WHEN is_delivered THEN 1 ELSE 0 END) AS total_delivered,
    ROUND(
        100.0 * SUM(CASE WHEN is_delivered THEN 1 ELSE 0 END) / COUNT(*),
        2
    ) AS delivery_rate_pct
FROM fact_notification;

-- Metric 2 SQL: By partner and month
SELECT
    dp.site_name,
    dp.tier,
    d.year,
    d.month,
    COUNT(*) AS total_sent,
    SUM(CASE WHEN fn.is_delivered THEN 1 ELSE 0 END) AS total_delivered,
    ROUND(
        100.0 * SUM(CASE WHEN fn.is_delivered THEN 1 ELSE 0 END) / COUNT(*),
        2
    ) AS delivery_rate_pct
FROM fact_notification fn
JOIN dim_partner dp ON fn.partner_key = dp.partner_key
JOIN dim_date d ON fn.date_key = d.date_key
GROUP BY dp.site_name, dp.tier, d.year, d.month
ORDER BY d.year, d.month, dp.site_name;


-- ────────────────────────────────────────────────────────────────────────────
-- METRIC 3: Click-Through Rate (CTR)
-- ────────────────────────────────────────────────────────────────────────────
/*
BUSINESS DEFINITION:
  The percentage of successfully delivered notifications that result in a
  subscriber click. Measures content relevance and targeting effectiveness.

DENOMINATOR LOGIC:
  Denominator = notifications where is_delivered = TRUE.
  We use "delivered" not "sent" because:
  (1) Undelivered notifications never reached the user — including them
      would conflate delivery issues with engagement issues
  (2) Industry standard for push notification CTR uses delivered as base

EDGE CASES:
  - Campaigns with 0 delivered notifications produce NULL CTR — excluded
  - A subscriber who clicks multiple times on the same notification is still
    counted as 1 click (single is_clicked flag per notification)
  - Timezone-corrected records included (engagement status is reliable)

ASSUMPTIONS:
  - clicked_at timestamp indicates at least one user-initiated click
  - Bot/automated clicks are not distinguished (would need user-agent filtering)
*/

-- Metric 3 SQL: Overall
SELECT
    SUM(CASE WHEN is_delivered THEN 1 ELSE 0 END) AS total_delivered,
    SUM(CASE WHEN is_clicked THEN 1 ELSE 0 END) AS total_clicked,
    ROUND(
        100.0 * SUM(CASE WHEN is_clicked THEN 1 ELSE 0 END)
        / NULLIF(SUM(CASE WHEN is_delivered THEN 1 ELSE 0 END), 0),
        2
    ) AS ctr_pct
FROM fact_notification;

-- Metric 3 SQL: By campaign type
SELECT
    dc.campaign_type,
    SUM(CASE WHEN fn.is_delivered THEN 1 ELSE 0 END) AS total_delivered,
    SUM(CASE WHEN fn.is_clicked THEN 1 ELSE 0 END) AS total_clicked,
    ROUND(
        100.0 * SUM(CASE WHEN fn.is_clicked THEN 1 ELSE 0 END)
        / NULLIF(SUM(CASE WHEN fn.is_delivered THEN 1 ELSE 0 END), 0),
        2
    ) AS ctr_pct
FROM fact_notification fn
JOIN dim_campaign dc ON fn.campaign_key = dc.campaign_key
GROUP BY dc.campaign_type
ORDER BY ctr_pct DESC;


-- ────────────────────────────────────────────────────────────────────────────
-- METRIC 4: Revenue Per Mille (RPM) by Partner
-- ────────────────────────────────────────────────────────────────────────────
/*
BUSINESS DEFINITION:
  Revenue generated per 1,000 notifications sent, broken down by partner site.
  The primary monetization efficiency metric — tells us which partners generate
  the most revenue relative to notification volume.

DENOMINATOR LOGIC:
  Total notifications sent per partner (from fact_notification).
  Revenue uses amount_usd (normalized to USD via DQ-009 fix) to enable
  cross-partner comparison.
  Negative revenue (refunds) is EXCLUDED from the numerator — RPM should
  reflect gross monetization efficiency. Net RPM is provided as a secondary metric.

EDGE CASES:
  - Orphaned revenue events (is_orphaned = TRUE) cannot be attributed to a
    partner — excluded from partner-level RPM but included in overall RPM
  - Partners with very few notifications (<1,000) produce unreliable RPM
  - Multi-currency: all amounts normalized to USD

ASSUMPTIONS:
  - Static exchange rates are acceptable for this 18-month dataset
  - RPM is based on sent (not delivered) to align with industry convention
    for ad-tech RPM metrics
*/

-- Metric 4 SQL:
SELECT
    dp.partner_site_id,
    dp.site_name,
    dp.tier,
    dp.vertical,
    COUNT(DISTINCT fn.notification_key) AS notifications_sent,
    COALESCE(SUM(fr.amount_usd) FILTER (WHERE NOT fr.is_refund AND NOT fr.is_orphaned), 0) AS gross_revenue_usd,
    COALESCE(SUM(fr.amount_usd) FILTER (WHERE NOT fr.is_orphaned), 0) AS net_revenue_usd,
    ROUND(
        1000.0 * COALESCE(SUM(fr.amount_usd) FILTER (WHERE NOT fr.is_refund AND NOT fr.is_orphaned), 0)
        / NULLIF(COUNT(DISTINCT fn.notification_key), 0),
        2
    ) AS gross_rpm,
    ROUND(
        1000.0 * COALESCE(SUM(fr.amount_usd) FILTER (WHERE NOT fr.is_orphaned), 0)
        / NULLIF(COUNT(DISTINCT fn.notification_key), 0),
        2
    ) AS net_rpm
FROM fact_notification fn
JOIN dim_partner dp ON fn.partner_key = dp.partner_key
LEFT JOIN fact_revenue fr ON fn.notification_key = fr.notification_key
WHERE dp.partner_key != -1  -- Exclude unknown partner
GROUP BY dp.partner_site_id, dp.site_name, dp.tier, dp.vertical
ORDER BY gross_rpm DESC;


-- ────────────────────────────────────────────────────────────────────────────
-- METRIC 5: Subscriber Lifetime Value (LTV) — 30, 60, 90 day windows
-- ────────────────────────────────────────────────────────────────────────────
/*
BUSINESS DEFINITION:
  The cumulative revenue attributed to a subscriber within 30, 60, and 90 days
  of their opt-in date. Measures the monetary value each subscriber generates
  over time — critical for evaluating acquisition channel effectiveness and
  setting acceptable acquisition cost thresholds.

DENOMINATOR LOGIC:
  All current subscribers (dw_is_current = TRUE) with a non-null opt_in_date
  who have been on the platform for at least N days (to ensure a complete window).
  Revenue is attributed via fact_revenue → subscriber_key linkage.
  Uses amount_usd for cross-currency consistency.

EDGE CASES:
  - Subscribers with null opt_in_date are EXCLUDED (cannot define window)
  - Duplicate subscribers (is_duplicate = TRUE) are excluded to prevent
    double-counting
  - Refunds (is_refund = TRUE) are included in LTV (net value)
  - Orphaned revenue is excluded (cannot reliably attribute)
  - Subscribers who haven't reached the N-day mark yet are excluded from
    that window's calculation (survivorship alignment)

ASSUMPTIONS:
  - Revenue is attributed at the subscriber level via the dimensional model
  - A subscriber's LTV window starts at opt_in_date, not first notification
  - LTV includes all revenue types (purchase, subscription, ad_click, lead)
*/

-- Metric 5 SQL: Average LTV at 30, 60, 90 days by acquisition channel
SELECT
    ds.acquisition_source,
    COUNT(DISTINCT ds.subscriber_key) FILTER (
        WHERE ds.opt_in_date + INTERVAL '30 days' <= CURRENT_DATE
    ) AS subs_30d_eligible,
    ROUND(
        SUM(fr.amount_usd) FILTER (
            WHERE fr.event_timestamp <= ds.opt_in_date + INTERVAL '30 days'
              AND NOT fr.is_orphaned
              AND ds.opt_in_date + INTERVAL '30 days' <= CURRENT_DATE
        ) / NULLIF(COUNT(DISTINCT ds.subscriber_key) FILTER (
            WHERE ds.opt_in_date + INTERVAL '30 days' <= CURRENT_DATE
        ), 0),
        2
    ) AS avg_ltv_30d,
    COUNT(DISTINCT ds.subscriber_key) FILTER (
        WHERE ds.opt_in_date + INTERVAL '60 days' <= CURRENT_DATE
    ) AS subs_60d_eligible,
    ROUND(
        SUM(fr.amount_usd) FILTER (
            WHERE fr.event_timestamp <= ds.opt_in_date + INTERVAL '60 days'
              AND NOT fr.is_orphaned
              AND ds.opt_in_date + INTERVAL '60 days' <= CURRENT_DATE
        ) / NULLIF(COUNT(DISTINCT ds.subscriber_key) FILTER (
            WHERE ds.opt_in_date + INTERVAL '60 days' <= CURRENT_DATE
        ), 0),
        2
    ) AS avg_ltv_60d,
    COUNT(DISTINCT ds.subscriber_key) FILTER (
        WHERE ds.opt_in_date + INTERVAL '90 days' <= CURRENT_DATE
    ) AS subs_90d_eligible,
    ROUND(
        SUM(fr.amount_usd) FILTER (
            WHERE fr.event_timestamp <= ds.opt_in_date + INTERVAL '90 days'
              AND NOT fr.is_orphaned
              AND ds.opt_in_date + INTERVAL '90 days' <= CURRENT_DATE
        ) / NULLIF(COUNT(DISTINCT ds.subscriber_key) FILTER (
            WHERE ds.opt_in_date + INTERVAL '90 days' <= CURRENT_DATE
        ), 0),
        2
    ) AS avg_ltv_90d
FROM dim_subscriber ds
LEFT JOIN fact_revenue fr ON ds.subscriber_key = fr.subscriber_key
WHERE ds.dw_is_current = TRUE
  AND ds.opt_in_date IS NOT NULL
  AND ds.is_duplicate = FALSE
  AND ds.subscriber_key != -1
GROUP BY ds.acquisition_source
ORDER BY avg_ltv_90d DESC NULLS LAST;


-- ────────────────────────────────────────────────────────────────────────────
-- METRIC 6: Campaign ROI
-- ────────────────────────────────────────────────────────────────────────────
/*
BUSINESS DEFINITION:
  Return on investment for each campaign: (Revenue - Cost) / Cost × 100.
  Measures whether a campaign's revenue justifies its spend. A positive ROI
  means the campaign generated more revenue than it cost.

DENOMINATOR LOGIC:
  Cost = campaign budget from dim_campaign.
  Revenue = sum of amount_usd from fact_revenue linked to that campaign.
  Only completed or active campaigns with budget > 0 are included.

EDGE CASES:
  - Campaigns still in flight (status = 'active' or 'scheduled'): revenue is
    incomplete. Flagged with is_complete = FALSE.
  - Campaigns with $0 budget: ROI is undefined — excluded
  - Revenue may arrive days after conversion (late-arriving facts): campaigns
    marked 'completed' may still accumulate revenue. Use a 7-day grace period
    after last scheduled send.
  - Refunds reduce ROI — included in revenue sum (net basis)
  - Orphaned revenue excluded (cannot attribute to campaign)

ASSUMPTIONS:
  - Campaign budget = total actual spend (not just allocated)
  - Revenue attribution is via campaign_key in fact_revenue
  - Cancelled campaigns had zero effective spend (excluded)
*/

-- Metric 6 SQL:
SELECT
    dc.campaign_key,
    dc.source_campaign_id,
    dc.campaign_type,
    dc.channel,
    dp.site_name,
    dc.budget AS cost,
    COALESCE(SUM(fr.amount_usd) FILTER (WHERE NOT fr.is_orphaned), 0) AS revenue_usd,
    ROUND(
        100.0 * (COALESCE(SUM(fr.amount_usd) FILTER (WHERE NOT fr.is_orphaned), 0) - dc.budget)
        / NULLIF(dc.budget, 0),
        2
    ) AS roi_pct,
    CASE
        WHEN dc.status IN ('completed') THEN TRUE
        ELSE FALSE
    END AS is_complete
FROM dim_campaign dc
JOIN dim_partner dp ON dc.partner_key = dp.partner_key
LEFT JOIN fact_revenue fr ON dc.campaign_key = fr.campaign_key
WHERE dc.status != 'cancelled'
  AND dc.budget > 0
GROUP BY dc.campaign_key, dc.source_campaign_id, dc.campaign_type,
         dc.channel, dp.site_name, dc.budget, dc.status
ORDER BY roi_pct DESC NULLS LAST;


-- ────────────────────────────────────────────────────────────────────────────
-- METRIC 7: Churn Rate
-- ────────────────────────────────────────────────────────────────────────────
/*
BUSINESS DEFINITION:
  The percentage of subscribers who become inactive over a given period. For
  push notification subscribers, there is no explicit "cancel" event, so we
  define churn based on inactivity: a subscriber is churned if they received
  at least one notification but had zero clicks in the trailing 60 days.

  Churn Definition:
  - "At risk" = subscriber was active (had at least 1 click ever) AND has been
    on the platform for at least 60 days
  - "Churned" = at-risk subscriber with zero clicks in the most recent 60 days
  - Measured monthly for trending

DENOMINATOR LOGIC:
  All subscribers who:
  (1) Have opt_in_date at least 60 days before the measurement date
  (2) Had at least 1 click at any point (excludes never-engaged subscribers)
  (3) Are not duplicates
  (4) Have non-null opt_in_date

EDGE CASES:
  - Newly acquired subscribers (< 60 days) are excluded — not enough data
  - Subscribers who never clicked are not "churned" — they never engaged.
    These are a separate "never-activated" segment.
  - Seasonal patterns (holidays, summer) may cause temporary inactivity
    that looks like churn but isn't
  - The 60-day window is configurable; shorter windows increase sensitivity
    but also false positives

ASSUMPTIONS:
  - Click activity is the engagement signal (not just delivery)
  - 60 days is an appropriate inactivity threshold for push notifications
    (industry benchmarks suggest 30-90 days)
  - Unsubscribed subscribers (status = 'unsubscribed') are excluded —
    they explicitly left, which is different from inactivity-based churn
*/

-- Metric 7 SQL: Monthly churn rate
WITH monthly_activity AS (
    SELECT
        ds.subscriber_key,
        ds.opt_in_date,
        DATE_TRUNC('month', fn.sent_at) AS activity_month,
        MAX(CASE WHEN fn.is_clicked THEN 1 ELSE 0 END) AS had_click
    FROM dim_subscriber ds
    JOIN fact_notification fn ON ds.subscriber_key = fn.subscriber_key
    WHERE ds.dw_is_current = TRUE
      AND ds.is_duplicate = FALSE
      AND ds.opt_in_date IS NOT NULL
      AND ds.status != 'unsubscribed'
    GROUP BY ds.subscriber_key, ds.opt_in_date, DATE_TRUNC('month', fn.sent_at)
),
subscriber_ever_clicked AS (
    SELECT subscriber_key
    FROM monthly_activity
    WHERE had_click = 1
    GROUP BY subscriber_key
),
churn_by_month AS (
    SELECT
        m.activity_month AS measurement_month,
        COUNT(DISTINCT m.subscriber_key) AS at_risk_subscribers,
        COUNT(DISTINCT m.subscriber_key) FILTER (
            WHERE m.subscriber_key NOT IN (
                SELECT ma2.subscriber_key
                FROM monthly_activity ma2
                WHERE ma2.had_click = 1
                  AND ma2.activity_month BETWEEN m.activity_month - INTERVAL '60 days'
                                              AND m.activity_month
            )
        ) AS churned_subscribers
    FROM monthly_activity m
    JOIN subscriber_ever_clicked sec ON m.subscriber_key = sec.subscriber_key
    WHERE m.opt_in_date <= m.activity_month - INTERVAL '60 days'
    GROUP BY m.activity_month
)
SELECT
    measurement_month,
    at_risk_subscribers,
    churned_subscribers,
    ROUND(100.0 * churned_subscribers / NULLIF(at_risk_subscribers, 0), 2) AS churn_rate_pct
FROM churn_by_month
ORDER BY measurement_month;


-- ────────────────────────────────────────────────────────────────────────────
-- METRIC 8: Reactivation Rate
-- ────────────────────────────────────────────────────────────────────────────
/*
BUSINESS DEFINITION:
  The percentage of previously churned subscribers who re-engage (click on a
  notification) after being classified as churned. Measures the effectiveness
  of re-engagement campaigns and platform stickiness.

  Consistent with Metric 7's churn definition:
  - "Churned" = had prior click activity, then 60 days with no clicks
  - "Reactivated" = churned subscriber who subsequently clicked at least
    one notification

DENOMINATOR LOGIC:
  All subscribers who were classified as churned at any point.
  Numerator: churned subscribers who had at least 1 click after their
  churn date (the date they crossed the 60-day inactivity threshold).

EDGE CASES:
  - A subscriber can churn and reactivate multiple times — each churn
    episode is counted separately
  - Re-engagement campaign notifications that are sent but not clicked
    do not count as reactivation
  - Reactivation may be driven by seasonal content, not campaign
    effectiveness — consider controlling for campaign type

ASSUMPTIONS:
  - Consistent with Metric 7: 60-day inactivity window
  - Reactivation = at least 1 click after the churn threshold date
  - Only subscribers who were genuinely churned (had prior engagement
    then went silent) are in the denominator
*/

-- Metric 8 SQL: Reactivation rate by quarter
WITH subscriber_clicks AS (
    SELECT
        ds.subscriber_key,
        fn.sent_at,
        fn.is_clicked,
        fn.clicked_at
    FROM dim_subscriber ds
    JOIN fact_notification fn ON ds.subscriber_key = fn.subscriber_key
    WHERE ds.dw_is_current = TRUE
      AND ds.is_duplicate = FALSE
      AND ds.opt_in_date IS NOT NULL
),
click_gaps AS (
    SELECT
        subscriber_key,
        clicked_at,
        LAG(clicked_at) OVER (PARTITION BY subscriber_key ORDER BY clicked_at) AS prev_click,
        clicked_at - LAG(clicked_at) OVER (PARTITION BY subscriber_key ORDER BY clicked_at) AS gap
    FROM subscriber_clicks
    WHERE is_clicked = TRUE
),
churn_events AS (
    SELECT
        subscriber_key,
        prev_click AS last_click_before_churn,
        clicked_at AS reactivation_click,
        DATE_TRUNC('quarter', clicked_at) AS reactivation_quarter
    FROM click_gaps
    WHERE gap > INTERVAL '60 days'
),
churn_counts AS (
    SELECT
        reactivation_quarter,
        COUNT(*) AS total_churn_events,
        COUNT(reactivation_click) AS reactivated
    FROM churn_events
    GROUP BY reactivation_quarter
)
SELECT
    reactivation_quarter,
    total_churn_events,
    reactivated,
    ROUND(100.0 * reactivated / NULLIF(total_churn_events, 0), 2) AS reactivation_rate_pct
FROM churn_counts
ORDER BY reactivation_quarter;

-- ============================================================================
-- Pushnami SQL Analysis — Challenge 3
-- ============================================================================
-- All queries run against SQLite (raw CSV data loaded into pushnami.db)
-- Data quality caveats are noted per query
-- ============================================================================


-- ============================================================================
-- QUESTION 1: Cohort Retention Analysis
-- ============================================================================
-- Definition of "active": subscriber clicked at least 1 notification in the
-- given month.
--
-- DQ Caveats:
-- - Subscribers with null/empty opt_in_date are EXCLUDED (~1%, DQ-003)
-- - Duplicate subscribers (~2%, DQ-002) are present in raw data; not deduped
--   here as cleaning is deferred to the pipeline (Challenge 4). This slightly
--   inflates cohort sizes.
-- - Later cohorts may not have 6 full months of data — shown as NULL.
-- ============================================================================

WITH cohorts AS (
    SELECT
        subscriber_id,
        SUBSTR(opt_in_date, 1, 7) AS cohort_month,
        opt_in_date
    FROM subscribers
    WHERE opt_in_date IS NOT NULL AND opt_in_date != ''
),
monthly_clicks AS (
    SELECT DISTINCT
        n.subscriber_id,
        SUBSTR(n.clicked_at, 1, 7) AS click_month
    FROM notifications n
    WHERE n.clicked_at IS NOT NULL AND n.clicked_at != ''
),
cohort_sizes AS (
    SELECT
        cohort_month,
        COUNT(*) AS subscribers
    FROM cohorts
    GROUP BY cohort_month
),
retention AS (
    SELECT
        c.cohort_month,
        mc.click_month,
        -- Calculate month offset: (click_year - cohort_year) * 12 + (click_month - cohort_month)
        (CAST(SUBSTR(mc.click_month, 1, 4) AS INTEGER) - CAST(SUBSTR(c.cohort_month, 1, 4) AS INTEGER)) * 12
        + (CAST(SUBSTR(mc.click_month, 6, 2) AS INTEGER) - CAST(SUBSTR(c.cohort_month, 6, 2) AS INTEGER)) AS month_offset,
        COUNT(DISTINCT c.subscriber_id) AS active_subscribers
    FROM cohorts c
    JOIN monthly_clicks mc ON c.subscriber_id = mc.subscriber_id
    GROUP BY c.cohort_month, mc.click_month
)
SELECT
    cs.cohort_month,
    cs.subscribers,
    ROUND(100.0 * MAX(CASE WHEN r.month_offset = 1 THEN r.active_subscribers END) / cs.subscribers, 1) AS month_1,
    ROUND(100.0 * MAX(CASE WHEN r.month_offset = 2 THEN r.active_subscribers END) / cs.subscribers, 1) AS month_2,
    ROUND(100.0 * MAX(CASE WHEN r.month_offset = 3 THEN r.active_subscribers END) / cs.subscribers, 1) AS month_3,
    ROUND(100.0 * MAX(CASE WHEN r.month_offset = 4 THEN r.active_subscribers END) / cs.subscribers, 1) AS month_4,
    ROUND(100.0 * MAX(CASE WHEN r.month_offset = 5 THEN r.active_subscribers END) / cs.subscribers, 1) AS month_5,
    ROUND(100.0 * MAX(CASE WHEN r.month_offset = 6 THEN r.active_subscribers END) / cs.subscribers, 1) AS month_6
FROM cohort_sizes cs
LEFT JOIN retention r ON cs.cohort_month = r.cohort_month
WHERE cs.cohort_month >= '2023-01' AND cs.cohort_month <= '2024-06'
GROUP BY cs.cohort_month, cs.subscribers
ORDER BY cs.cohort_month;


-- ============================================================================
-- QUESTION 2: Multi-Touch Revenue Attribution
-- ============================================================================
-- Two models: last-touch and linear attribution.
-- Only subscribers with 2+ distinct campaign touches before first conversion.
--
-- Revenue is linked via revenue_events.subscriber_id (denormalized in source).
-- Revenue associated with "UNKNOWN" subscriber_id is excluded (orphaned, DQ-007).
--
-- DQ Caveats:
-- - Campaign ID format change (DQ-004) does not affect JOINs since both
--   formats are strings; matching works correctly.
-- - Orphaned revenue (campaign_id = 'UNKNOWN') is excluded.
-- ============================================================================

WITH first_conversions AS (
    -- Find the first conversion timestamp per subscriber
    SELECT
        subscriber_id,
        MIN(converted_at) AS first_conversion_at
    FROM notifications
    WHERE converted_at IS NOT NULL AND converted_at != ''
    GROUP BY subscriber_id
),
pre_conversion_touches AS (
    -- All distinct campaigns that touched (sent notification to) each subscriber
    -- before their first conversion
    SELECT DISTINCT
        n.subscriber_id,
        n.campaign_id,
        n.sent_at,
        fc.first_conversion_at
    FROM notifications n
    JOIN first_conversions fc ON n.subscriber_id = fc.subscriber_id
    WHERE n.sent_at < fc.first_conversion_at
      AND n.campaign_id != 'UNKNOWN'
),
multi_touch_subs AS (
    -- Only subscribers with 2+ distinct campaign touches
    SELECT subscriber_id, first_conversion_at
    FROM pre_conversion_touches
    GROUP BY subscriber_id
    HAVING COUNT(DISTINCT campaign_id) >= 2
),
last_touch AS (
    -- For each multi-touch subscriber, find the last campaign before conversion
    SELECT
        pct.subscriber_id,
        pct.campaign_id,
        ROW_NUMBER() OVER (PARTITION BY pct.subscriber_id ORDER BY pct.sent_at DESC) AS rn
    FROM pre_conversion_touches pct
    JOIN multi_touch_subs mts ON pct.subscriber_id = mts.subscriber_id
),
last_touch_campaign AS (
    SELECT subscriber_id, campaign_id
    FROM last_touch
    WHERE rn = 1
),
touch_counts AS (
    -- Count distinct campaigns per subscriber for linear attribution
    SELECT
        pct.subscriber_id,
        COUNT(DISTINCT pct.campaign_id) AS num_campaigns
    FROM pre_conversion_touches pct
    JOIN multi_touch_subs mts ON pct.subscriber_id = mts.subscriber_id
    GROUP BY pct.subscriber_id
),
subscriber_revenue AS (
    -- Revenue associated with each multi-touch subscriber's first conversion
    -- Use revenue events near the conversion timestamp
    SELECT
        r.subscriber_id,
        SUM(r.amount) AS total_revenue
    FROM revenue_events r
    JOIN multi_touch_subs mts ON r.subscriber_id = mts.subscriber_id
    WHERE r.subscriber_id != 'UNKNOWN'
      AND r.event_timestamp <= datetime(mts.first_conversion_at, '+1 hour')
      AND r.event_timestamp >= mts.first_conversion_at
    GROUP BY r.subscriber_id
),
-- Last-touch attribution: 100% credit to last campaign
lt_attribution AS (
    SELECT
        ltc.campaign_id,
        SUM(sr.total_revenue) AS last_touch_revenue
    FROM last_touch_campaign ltc
    JOIN subscriber_revenue sr ON ltc.subscriber_id = sr.subscriber_id
    GROUP BY ltc.campaign_id
),
-- Linear attribution: equal credit across all touching campaigns
linear_per_sub AS (
    SELECT
        pct.subscriber_id,
        pct.campaign_id,
        sr.total_revenue * 1.0 / tc.num_campaigns AS linear_share
    FROM pre_conversion_touches pct
    JOIN multi_touch_subs mts ON pct.subscriber_id = mts.subscriber_id
    JOIN subscriber_revenue sr ON pct.subscriber_id = sr.subscriber_id
    JOIN touch_counts tc ON pct.subscriber_id = tc.subscriber_id
    GROUP BY pct.subscriber_id, pct.campaign_id, sr.total_revenue, tc.num_campaigns
),
lin_attribution AS (
    SELECT
        campaign_id,
        SUM(linear_share) AS linear_revenue
    FROM linear_per_sub
    GROUP BY campaign_id
)
SELECT
    lin.campaign_id,
    c.campaign_type,
    ROUND(COALESCE(lt.last_touch_revenue, 0), 2) AS last_touch_revenue,
    ROUND(lin.linear_revenue, 2) AS linear_revenue,
    ROUND(COALESCE(lt.last_touch_revenue, 0) - lin.linear_revenue, 2) AS difference,
    CASE
        WHEN lin.linear_revenue = 0 THEN NULL
        ELSE ROUND(100.0 * (COALESCE(lt.last_touch_revenue, 0) - lin.linear_revenue)
             / lin.linear_revenue, 1)
    END AS difference_pct
-- SQLite does not support FULL OUTER JOIN. Since every last-touch campaign is also
-- a linear-touch campaign, LEFT JOIN from linear covers all campaigns.
FROM lin_attribution lin
LEFT JOIN lt_attribution lt ON lt.campaign_id = lin.campaign_id
LEFT JOIN campaigns c ON lin.campaign_id = c.campaign_id
ORDER BY COALESCE(lt.last_touch_revenue, 0) DESC
LIMIT 20;


-- ============================================================================
-- QUESTION 3: Anomaly Detection — Unusual Campaign CTRs
-- ============================================================================
-- CTR = clicks / delivered (NOT clicks / sent)
-- Statistics computed per campaign_type
-- Minimum 100 delivered notifications per campaign
-- Z-score = (campaign_ctr - type_mean) / type_stddev
--
-- DQ Caveats:
-- - Timezone issues (DQ-005) don't affect click/delivery boolean status,
--   only timestamps. CTR calculation is reliable.
-- ============================================================================

WITH campaign_stats AS (
    SELECT
        n.campaign_id,
        c.campaign_type,
        SUM(CASE WHEN n.delivered_at IS NOT NULL AND n.delivered_at != '' THEN 1 ELSE 0 END) AS delivered,
        SUM(CASE WHEN n.clicked_at IS NOT NULL AND n.clicked_at != '' THEN 1 ELSE 0 END) AS clicks
    FROM notifications n
    JOIN campaigns c ON n.campaign_id = c.campaign_id
    GROUP BY n.campaign_id, c.campaign_type
    HAVING SUM(CASE WHEN n.delivered_at IS NOT NULL AND n.delivered_at != '' THEN 1 ELSE 0 END) >= 100
),
campaign_ctr AS (
    SELECT
        campaign_id,
        campaign_type,
        delivered,
        clicks,
        1.0 * clicks / delivered AS ctr
    FROM campaign_stats
),
type_stats AS (
    SELECT
        campaign_type,
        AVG(ctr) AS type_mean_ctr,
        -- Sample standard deviation
        CASE
            WHEN COUNT(*) > 1 THEN
                SQRT(SUM((ctr - (SELECT AVG(cc2.ctr) FROM campaign_ctr cc2 WHERE cc2.campaign_type = campaign_ctr.campaign_type)) *
                         (ctr - (SELECT AVG(cc3.ctr) FROM campaign_ctr cc3 WHERE cc3.campaign_type = campaign_ctr.campaign_type)))
                     / (COUNT(*) - 1))
            ELSE 0
        END AS type_stddev
    FROM campaign_ctr
    GROUP BY campaign_type
),
z_scores AS (
    SELECT
        cc.campaign_id,
        cc.campaign_type,
        cc.delivered,
        cc.clicks,
        ROUND(cc.ctr, 6) AS ctr,
        ROUND(ts.type_mean_ctr, 6) AS type_mean_ctr,
        ROUND(ts.type_stddev, 6) AS type_stddev,
        CASE
            WHEN ts.type_stddev = 0 THEN NULL
            ELSE ROUND((cc.ctr - ts.type_mean_ctr) / ts.type_stddev, 2)
        END AS z_score
    FROM campaign_ctr cc
    JOIN type_stats ts ON cc.campaign_type = ts.campaign_type
)
SELECT
    campaign_id,
    campaign_type,
    delivered,
    clicks,
    ctr,
    type_mean_ctr,
    type_stddev,
    z_score,
    CASE
        WHEN z_score > 2.0 THEN 'HIGH'
        WHEN z_score < -2.0 THEN 'LOW'
        ELSE NULL
    END AS anomaly_direction
FROM z_scores
WHERE z_score > 2.0 OR z_score < -2.0
ORDER BY ABS(z_score) DESC;


-- ============================================================================
-- QUESTION 4: Partner Composite Ranking
-- ============================================================================
-- Composite score = Revenue (40%) + Engagement (35%) + Growth (25%)
-- Each component normalized to 0-100 via min-max scaling
-- Confidence discount for partners with < 1,000 total notifications
--
-- Currency handling: revenue amounts converted to USD using approximate
-- static exchange rates. These are ASSUMED rates — not sourced from a
-- live feed. Used for relative ranking purposes only.
--   EUR → USD: 1.10
--   GBP → USD: 1.27
--   CAD → USD: 0.75
--   AUD → USD: 0.67
--   USD → USD: 1.00
-- Any unexpected currency not listed defaults to 1.00 (assumed USD equivalent).
--
-- DQ Caveats:
-- - Orphaned revenue (partner_site_id = 'UNKNOWN') excluded from partner ranking
-- - Negative revenue (refunds, DQ-008) included in net revenue
-- - Partners with only 1 month of subscriber data get growth_rate = 0
-- ============================================================================

WITH partner_revenue AS (
    SELECT
        r.partner_site_id,
        SUM(
            r.amount * CASE r.currency
                WHEN 'USD' THEN 1.00
                WHEN 'EUR' THEN 1.10
                WHEN 'GBP' THEN 1.27
                WHEN 'CAD' THEN 0.75
                WHEN 'AUD' THEN 0.67
                ELSE 1.00  -- Assumed USD equivalent for unexpected currencies
            END
        ) AS total_revenue_usd
    FROM revenue_events r
    WHERE r.partner_site_id != 'UNKNOWN'
    GROUP BY r.partner_site_id
),
partner_engagement AS (
    SELECT
        n.partner_site_id,
        COUNT(*) AS total_notifications,
        SUM(CASE WHEN n.delivered_at IS NOT NULL AND n.delivered_at != '' THEN 1 ELSE 0 END) AS delivered,
        SUM(CASE WHEN n.clicked_at IS NOT NULL AND n.clicked_at != '' THEN 1 ELSE 0 END) AS clicks,
        CASE
            WHEN SUM(CASE WHEN n.delivered_at IS NOT NULL AND n.delivered_at != '' THEN 1 ELSE 0 END) = 0 THEN 0
            ELSE 1.0 * SUM(CASE WHEN n.clicked_at IS NOT NULL AND n.clicked_at != '' THEN 1 ELSE 0 END)
                 / SUM(CASE WHEN n.delivered_at IS NOT NULL AND n.delivered_at != '' THEN 1 ELSE 0 END)
        END AS ctr
    FROM notifications n
    GROUP BY n.partner_site_id
),
monthly_subs AS (
    SELECT
        s.partner_site_id,
        SUBSTR(s.opt_in_date, 1, 7) AS month,
        COUNT(*) AS new_subs
    FROM subscribers s
    WHERE s.opt_in_date IS NOT NULL AND s.opt_in_date != ''
    GROUP BY s.partner_site_id, SUBSTR(s.opt_in_date, 1, 7)
),
partner_growth AS (
    SELECT
        ms.partner_site_id,
        CASE
            WHEN COUNT(DISTINCT ms.month) <= 1 THEN 0
            ELSE AVG(
                CASE
                    WHEN prev.new_subs IS NOT NULL AND prev.new_subs > 0
                    THEN 1.0 * (ms.new_subs - prev.new_subs) / prev.new_subs
                    ELSE NULL
                END
            )
        END AS avg_mom_growth
    FROM monthly_subs ms
    LEFT JOIN monthly_subs prev
        ON ms.partner_site_id = prev.partner_site_id
        AND prev.month = SUBSTR(DATE(ms.month || '-01', '-1 month'), 1, 7)
    GROUP BY ms.partner_site_id
),
raw_scores AS (
    SELECT
        ps.partner_site_id,
        ps.site_name,
        ps.tier,
        ps.vertical,
        COALESCE(pr.total_revenue_usd, 0) AS revenue,
        COALESCE(pe.ctr, 0) AS engagement,
        COALESCE(pg.avg_mom_growth, 0) AS growth,
        COALESCE(pe.total_notifications, 0) AS total_notifications
    FROM partner_sites ps
    LEFT JOIN partner_revenue pr ON ps.partner_site_id = pr.partner_site_id
    LEFT JOIN partner_engagement pe ON ps.partner_site_id = pe.partner_site_id
    LEFT JOIN partner_growth pg ON ps.partner_site_id = pg.partner_site_id
),
min_max AS (
    SELECT
        MIN(revenue) AS min_rev, MAX(revenue) AS max_rev,
        MIN(engagement) AS min_eng, MAX(engagement) AS max_eng,
        MIN(growth) AS min_grw, MAX(growth) AS max_grw
    FROM raw_scores
),
normalized AS (
    SELECT
        rs.*,
        -- Min-max normalization to 0-100; handle min=max with NULLIF
        COALESCE(100.0 * (rs.revenue - mm.min_rev) / NULLIF(mm.max_rev - mm.min_rev, 0), 0) AS revenue_score,
        COALESCE(100.0 * (rs.engagement - mm.min_eng) / NULLIF(mm.max_eng - mm.min_eng, 0), 0) AS engagement_score,
        COALESCE(100.0 * (rs.growth - mm.min_grw) / NULLIF(mm.max_grw - mm.min_grw, 0), 0) AS growth_score,
        -- Confidence factor: 1.0 if >= 1000 notifications, n/1000 otherwise
        CASE
            WHEN rs.total_notifications >= 1000 THEN 1.0
            ELSE 1.0 * rs.total_notifications / 1000
        END AS confidence_factor
    FROM raw_scores rs
    CROSS JOIN min_max mm
)
SELECT
    partner_site_id,
    site_name,
    tier,
    vertical,
    ROUND(revenue_score, 1) AS revenue_score,
    ROUND(engagement_score, 1) AS engagement_score,
    ROUND(growth_score, 1) AS growth_score,
    ROUND(confidence_factor, 3) AS confidence_factor,
    ROUND(
        (0.40 * revenue_score + 0.35 * engagement_score + 0.25 * growth_score)
        * confidence_factor,
        1
    ) AS composite_score,
    RANK() OVER (
        ORDER BY (0.40 * revenue_score + 0.35 * engagement_score + 0.25 * growth_score)
                 * confidence_factor DESC
    ) AS rank
FROM normalized
ORDER BY rank;


-- ============================================================================
-- QUESTION 5: Full Funnel Analysis by Send Time
-- ============================================================================
-- Funnel: sent → delivered → clicked → converted → revenue
-- Grouped by day of week and hour of day (from sent_at)
--
-- DQ Caveat (DQ-005): ~5% of notifications during Jun-Aug 2023 have sent_at
-- timestamps shifted by -6 hours (CST vs UTC). This means hour-of-day analysis
-- for that period has ~5% of records assigned to incorrect hours (shifted
-- earlier by 6 hours). This primarily inflates the midnight-6am bucket and
-- deflates the 6am-noon bucket for that window. The overall impact on the
-- full dataset is modest (~2-3% of total records) but should be noted when
-- interpreting early-morning send patterns.
-- ============================================================================

WITH funnel AS (
    SELECT
        CAST(strftime('%w', n.sent_at) AS INTEGER) AS day_of_week,  -- 0=Sun, 6=Sat
        CAST(SUBSTR(n.sent_at, 12, 2) AS INTEGER) AS hour_of_day,
        COUNT(*) AS sent,
        SUM(CASE WHEN n.delivered_at IS NOT NULL AND n.delivered_at != '' THEN 1 ELSE 0 END) AS delivered,
        SUM(CASE WHEN n.clicked_at IS NOT NULL AND n.clicked_at != '' THEN 1 ELSE 0 END) AS clicked,
        SUM(CASE WHEN n.converted_at IS NOT NULL AND n.converted_at != '' THEN 1 ELSE 0 END) AS converted
    FROM notifications n
    WHERE n.sent_at IS NOT NULL AND n.sent_at != ''
    GROUP BY day_of_week, hour_of_day
),
revenue_by_time AS (
    SELECT
        CAST(strftime('%w', n.sent_at) AS INTEGER) AS day_of_week,
        CAST(SUBSTR(n.sent_at, 12, 2) AS INTEGER) AS hour_of_day,
        SUM(
            r.amount * CASE r.currency
                WHEN 'USD' THEN 1.00
                WHEN 'EUR' THEN 1.10
                WHEN 'GBP' THEN 1.27
                WHEN 'CAD' THEN 0.75
                WHEN 'AUD' THEN 0.67
                ELSE 1.00
            END
        ) AS revenue_usd
    FROM notifications n
    JOIN revenue_events r ON n.notification_id = r.notification_id
    WHERE n.sent_at IS NOT NULL AND n.sent_at != ''
      AND r.amount > 0  -- Exclude refunds for funnel analysis
    GROUP BY day_of_week, hour_of_day
)
SELECT
    f.day_of_week,
    CASE f.day_of_week
        WHEN 0 THEN 'Sun' WHEN 1 THEN 'Mon' WHEN 2 THEN 'Tue'
        WHEN 3 THEN 'Wed' WHEN 4 THEN 'Thu' WHEN 5 THEN 'Fri'
        WHEN 6 THEN 'Sat'
    END AS day_name,
    f.hour_of_day,
    f.sent,
    f.delivered,
    f.clicked,
    f.converted,
    COALESCE(ROUND(rbt.revenue_usd, 2), 0) AS revenue_usd,
    -- Rates
    ROUND(100.0 * f.delivered / f.sent, 2) AS delivery_rate_pct,
    ROUND(100.0 * f.clicked / NULLIF(f.delivered, 0), 2) AS ctr_pct,
    ROUND(100.0 * f.converted / NULLIF(f.clicked, 0), 2) AS conversion_rate_pct,
    ROUND(1.0 * COALESCE(rbt.revenue_usd, 0) / f.sent, 4) AS revenue_per_sent
FROM funnel f
LEFT JOIN revenue_by_time rbt
    ON f.day_of_week = rbt.day_of_week AND f.hour_of_day = rbt.hour_of_day
ORDER BY f.day_of_week, f.hour_of_day;

-- Top 5 by conversion rate (minimum 1000 sent to avoid small-sample noise)
SELECT
    f.day_of_week,
    CASE f.day_of_week
        WHEN 0 THEN 'Sun' WHEN 1 THEN 'Mon' WHEN 2 THEN 'Tue'
        WHEN 3 THEN 'Wed' WHEN 4 THEN 'Thu' WHEN 5 THEN 'Fri'
        WHEN 6 THEN 'Sat'
    END AS day_name,
    f.hour_of_day,
    f.sent,
    f.converted,
    ROUND(100.0 * f.converted / NULLIF(f.clicked, 0), 2) AS conversion_rate_pct
FROM funnel f
WHERE f.sent >= 1000
ORDER BY conversion_rate_pct DESC
LIMIT 5;

-- Top 5 by revenue per notification sent
SELECT
    f.day_of_week,
    CASE f.day_of_week
        WHEN 0 THEN 'Sun' WHEN 1 THEN 'Mon' WHEN 2 THEN 'Tue'
        WHEN 3 THEN 'Wed' WHEN 4 THEN 'Thu' WHEN 5 THEN 'Fri'
        WHEN 6 THEN 'Sat'
    END AS day_name,
    f.hour_of_day,
    f.sent,
    COALESCE(ROUND(rbt.revenue_usd, 2), 0) AS revenue_usd,
    ROUND(1.0 * COALESCE(rbt.revenue_usd, 0) / f.sent, 4) AS revenue_per_sent
FROM funnel f
LEFT JOIN revenue_by_time rbt
    ON f.day_of_week = rbt.day_of_week AND f.hour_of_day = rbt.hour_of_day
WHERE f.sent >= 1000
ORDER BY revenue_per_sent DESC
LIMIT 5;


-- ============================================================================
-- QUESTION 6: Query Optimization Challenge
-- ============================================================================
-- Original query: reference/slow_query.sql
-- See 03_commentary.md for detailed explanation of each optimization.
-- ============================================================================

-- ── OPTIMIZED QUERY ──────────────────────────────────────────────────────

SELECT
    c.campaign_id,
    c.campaign_type,
    c.channel,
    c.budget,
    c.status AS campaign_status,
    ps.site_name,
    ps.vertical,
    n_agg.total_sent,
    n_agg.total_delivered,
    n_agg.total_clicked,
    n_agg.total_converted,
    CASE
        WHEN n_agg.total_sent = 0 THEN 0
        ELSE ROUND(100.0 * n_agg.total_delivered / n_agg.total_sent, 2)
    END AS delivery_rate_pct,
    CASE
        WHEN n_agg.total_delivered = 0 THEN 0
        ELSE ROUND(100.0 * n_agg.total_clicked / n_agg.total_delivered, 2)
    END AS click_through_rate_pct,
    COALESCE(r_agg.total_revenue, 0) AS total_revenue,
    CASE
        WHEN c.budget = 0 THEN 0
        ELSE ROUND(100.0 * (COALESCE(r_agg.total_revenue, 0) - c.budget) / c.budget, 2)
    END AS roi_pct,
    n_agg.unique_subscribers_reached
FROM campaigns c
-- JOIN instead of correlated subquery for partner info
JOIN partner_sites ps ON ps.partner_site_id = c.partner_site_id
-- Pre-aggregate notifications once instead of 8+ separate subqueries
JOIN (
    SELECT
        campaign_id,
        COUNT(*) AS total_sent,
        SUM(CASE WHEN delivered_at IS NOT NULL AND delivered_at != '' THEN 1 ELSE 0 END) AS total_delivered,
        SUM(CASE WHEN clicked_at IS NOT NULL AND clicked_at != '' THEN 1 ELSE 0 END) AS total_clicked,
        SUM(CASE WHEN converted_at IS NOT NULL AND converted_at != '' THEN 1 ELSE 0 END) AS total_converted,
        COUNT(DISTINCT subscriber_id) AS unique_subscribers_reached
    FROM notifications
    GROUP BY campaign_id
) n_agg ON n_agg.campaign_id = c.campaign_id
-- Pre-aggregate revenue once instead of 3 separate subqueries
LEFT JOIN (
    SELECT
        campaign_id,
        SUM(amount) AS total_revenue
    FROM revenue_events
    GROUP BY campaign_id
) r_agg ON r_agg.campaign_id = c.campaign_id
WHERE c.status IN ('completed', 'active')
  AND SUBSTR(c.created_at, 1, 7) >= '2023-01'
ORDER BY COALESCE(r_agg.total_revenue, 0) DESC;

-- ── SUGGESTED INDEXES ────────────────────────────────────────────────────
-- These indexes would further improve performance in a production database:
--
-- CREATE INDEX idx_notifications_campaign_id ON notifications(campaign_id);
-- CREATE INDEX idx_revenue_events_campaign_id ON revenue_events(campaign_id);
-- CREATE INDEX idx_campaigns_status ON campaigns(status);
-- CREATE INDEX idx_campaigns_created_at ON campaigns(created_at);
--
-- The first two are critical: they allow the subquery aggregations to use
-- index scans instead of full table scans on the 2M-row notifications table
-- and 200K-row revenue_events table.

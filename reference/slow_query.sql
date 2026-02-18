-- ============================================================================
-- SLOW QUERY — Campaign Performance Report
-- ============================================================================
-- This query produces a campaign performance summary with subscriber counts,
-- delivery/click/conversion rates, total revenue, and partner information.
-- It returns correct results but is deliberately inefficient.
--
-- Your task (Challenge 03, Part 6): Rewrite this query for optimal performance
-- and explain each optimization you apply.
-- ============================================================================

SELECT DISTINCT
    c.campaign_id,
    c.campaign_type,
    c.channel,
    c.budget,
    c.status AS campaign_status,
    (SELECT ps.site_name
     FROM partner_sites ps
     WHERE ps.partner_site_id = c.partner_site_id) AS site_name,
    (SELECT ps.vertical
     FROM partner_sites ps
     WHERE ps.partner_site_id = c.partner_site_id) AS vertical,
    (SELECT COUNT(*)
     FROM notifications n1
     WHERE n1.campaign_id = c.campaign_id) AS total_sent,
    (SELECT COUNT(*)
     FROM notifications n2
     WHERE n2.campaign_id = c.campaign_id
       AND n2.delivered_at IS NOT NULL
       AND n2.delivered_at != '') AS total_delivered,
    (SELECT COUNT(*)
     FROM notifications n3
     WHERE n3.campaign_id = c.campaign_id
       AND n3.clicked_at IS NOT NULL
       AND n3.clicked_at != '') AS total_clicked,
    (SELECT COUNT(*)
     FROM notifications n4
     WHERE n4.campaign_id = c.campaign_id
       AND n4.converted_at IS NOT NULL
       AND n4.converted_at != '') AS total_converted,
    CASE
        WHEN (SELECT COUNT(*) FROM notifications n5
              WHERE n5.campaign_id = c.campaign_id) = 0
        THEN 0
        ELSE ROUND(
            CAST((SELECT COUNT(*) FROM notifications n6
                  WHERE n6.campaign_id = c.campaign_id
                    AND n6.delivered_at IS NOT NULL
                    AND n6.delivered_at != '') AS FLOAT) /
            CAST((SELECT COUNT(*) FROM notifications n7
                  WHERE n7.campaign_id = c.campaign_id) AS FLOAT) * 100,
            2)
    END AS delivery_rate_pct,
    CASE
        WHEN (SELECT COUNT(*) FROM notifications n8
              WHERE n8.campaign_id = c.campaign_id
                AND n8.delivered_at IS NOT NULL
                AND n8.delivered_at != '') = 0
        THEN 0
        ELSE ROUND(
            CAST((SELECT COUNT(*) FROM notifications n9
                  WHERE n9.campaign_id = c.campaign_id
                    AND n9.clicked_at IS NOT NULL
                    AND n9.clicked_at != '') AS FLOAT) /
            CAST((SELECT COUNT(*) FROM notifications n10
                  WHERE n10.campaign_id = c.campaign_id
                    AND n10.delivered_at IS NOT NULL
                    AND n10.delivered_at != '') AS FLOAT) * 100,
            2)
    END AS click_through_rate_pct,
    (SELECT COALESCE(SUM(r.amount), 0)
     FROM revenue_events r
     WHERE r.campaign_id = c.campaign_id) AS total_revenue,
    CASE
        WHEN c.budget = 0 THEN 0
        ELSE ROUND(
            ((SELECT COALESCE(SUM(r2.amount), 0)
              FROM revenue_events r2
              WHERE r2.campaign_id = c.campaign_id) - c.budget) / c.budget * 100,
            2)
    END AS roi_pct,
    (SELECT COUNT(DISTINCT n11.subscriber_id)
     FROM notifications n11
     WHERE n11.campaign_id = c.campaign_id) AS unique_subscribers_reached
FROM campaigns c
WHERE c.status IN ('completed', 'active')
  AND SUBSTR(c.created_at, 1, 4) || SUBSTR(c.created_at, 6, 2) >= '202301'
ORDER BY
    (SELECT COALESCE(SUM(r3.amount), 0)
     FROM revenue_events r3
     WHERE r3.campaign_id = c.campaign_id) DESC;

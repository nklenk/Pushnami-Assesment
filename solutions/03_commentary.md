# SQL Analysis Commentary — Challenge 3

## Question 1: Cohort Retention Analysis

### Observations

The retention matrix reveals several notable patterns:

1. **Low but stable engagement**: Month-1 retention hovers around 3-6% across all cohorts, indicating that the vast majority of subscribers never click a notification in any given month. This is typical for push notification platforms — opt-in does not imply active engagement.

2. **No clear retention decay curve**: Unlike typical SaaS cohort analyses where retention decays monotonically (month 1 > month 2 > month 3...), push notification engagement is relatively flat across months. This suggests that the small percentage who engage do so persistently — they're habitual clickers rather than one-time visitors.

3. **Cohort size growth**: Cohorts grow from ~1,800 (Jan 2023) to ~8,000 (May 2024), reflecting organic platform growth. This is healthy — subscriber acquisition is accelerating.

4. **Incomplete later cohorts**: Jun 2024 cohort has no retention data (too recent), and cohorts from late 2023 onward show progressively fewer retention months. This is expected, not a data issue.

### DQ Considerations
- ~1% of subscribers have null opt-in dates and are excluded. These cannot be assigned to any cohort.
- ~2% duplicate subscribers inflate cohort sizes slightly. This will be resolved in the pipeline (Challenge 4).

---

## Question 2: Multi-Touch Revenue Attribution

### Observations

The comparison between last-touch and linear attribution reveals a systematic pattern:

1. **Re-engagement campaigns benefit most from last-touch**: These campaigns show the largest positive differences (e.g., 1330% more revenue under last-touch vs linear). This makes sense — re-engagement campaigns are typically the final touchpoint before conversion, so they "steal" credit from earlier campaigns.

2. **Promotional campaigns are penalized by last-touch**: Some promotional campaigns show negative differences (less revenue under last-touch), indicating they often serve as early funnel touches that warm up subscribers before a later campaign converts them.

3. **Linear attribution is fairer for budgeting**: Linear attribution distributes credit more evenly across the campaign mix, which better reflects the collaborative nature of multi-campaign strategies. For budget allocation, linear is more appropriate.

### Attribution Model Recommendation

**Recommended: Linear attribution** for Pushnami's business context, for three reasons:

1. **Push notification campaigns work as a sequence** — subscribers typically receive multiple campaigns before converting. Giving all credit to the last touch undervalues the campaigns that built awareness.

2. **Budget decisions should reflect the full funnel** — if we use last-touch, we'd over-invest in re-engagement campaigns and under-invest in top-of-funnel campaigns that drive initial awareness.

3. **Simplicity and explainability** — linear attribution is easy to explain to partners and campaign managers. More sophisticated models (time-decay, position-based) could be explored later but add complexity without clear evidence of better outcomes.

That said, **both models should be available** in reporting. Last-touch is useful for understanding which campaign closed the deal, even if linear is better for planning.

---

## Question 3: Anomaly Detection — Unusual Campaign CTRs

### Observations

The anomaly detection identified campaigns with CTRs significantly above or below their campaign type's mean:

1. **Most anomalies are HIGH-direction**: More campaigns over-perform than under-perform, suggesting that the distribution has a right tail (some campaigns have exceptional content or targeting).

2. **Breaking news and daily digest types show both extremes**: This makes sense — these content-driven campaign types are highly sensitive to topic relevance. A breaking news campaign about a viral story will massively outperform, while one about a niche topic will underperform.

3. **z-scores range from ~2.4 to ~2.8**: No extreme outliers (z > 4), suggesting the CTR variation is modest and the data generation process is relatively uniform. In production data, we'd expect wider variation.

### Statistical Note
The minimum 100-delivered threshold is critical. Without it, campaigns with 10 delivered and 2 clicked would show a 20% CTR, producing misleadingly extreme z-scores.

---

## Question 4: Partner Composite Ranking

### Observations

1. **Enterprise partners dominate the top ranks**: This is expected — they have more volume, more revenue, and higher engagement from established subscriber bases.

2. **The confidence discount works as intended**: No small-volume partners appear in the top ranks despite potentially high CTR or growth rates. The n/1000 multiplier effectively penalizes partners without sufficient data.

3. **Growth score provides differentiation**: Among similar-revenue partners, growth score separates those actively growing (new verticals, expanding audiences) from those that are mature but flat.

### Currency Note
Revenue amounts were converted to USD using approximate static exchange rates (EUR: 1.10, GBP: 1.27, CAD: 0.75, AUD: 0.67). These are **assumed rates** for relative ranking purposes. In production, daily FX rates from a reliable API should be used. Any unexpected currency not in the mapping defaults to 1.00 (assumed USD equivalent). This assumption should be validated if the platform expands to new markets.

---

## Question 5: Full Funnel Analysis by Send Time

### Observations

1. **Peak send volume**: Late morning to early afternoon (9am-2pm) across all days of the week. This aligns with typical work browsing patterns.

2. **Delivery rates are consistent across hours**: ~91-92% regardless of time, indicating that delivery is a technical metric (device online, service worker active) not correlated with send time.

3. **CTR shows slight time-of-day variation**: Mid-morning sends (9-11am) and early evening (5-7pm) tend to have marginally higher CTR, aligning with user activity patterns.

4. **Conversion rates are noisy at low-volume hours**: Early morning (midnight-5am) shows higher variance in conversion rates due to small sample sizes. The minimum 1,000-sent filter in the "top 5" queries mitigates this.

5. **Weekend vs weekday**: No dramatic difference in rates, though weekday volume is higher. This suggests the platform's subscriber base is not strongly work-context-dependent.

### Timezone Caveat (DQ-005)
Approximately 5% of notifications during June-August 2023 have `sent_at` timestamps that were recorded in US/Central (UTC-6) rather than UTC. This shifts ~2-3% of total records into incorrect hour buckets — specifically inflating the midnight-6am range and deflating the 6am-noon range for that 3-month window. The overall impact on the 18-month dataset is modest but should be noted when interpreting early-morning send patterns. A filtered analysis excluding Jun-Aug 2023 would provide a cleaner time-of-day signal.

---

## Question 6: Query Optimization

### Performance Issues Identified in the Original Query

The original query in `reference/slow_query.sql` has these specific problems:

1. **13 correlated subqueries against the `notifications` table (2M rows)**
   - Each subquery (n1 through n11) performs a full scan of the notifications table filtered by `campaign_id`. With ~375 qualifying campaigns × 13 subqueries = ~4,875 scans of a 2M-row table. This is the dominant performance killer.

2. **Redundant scans**: The same `COUNT(*)` of notifications is computed 3 times (for `total_sent`, in the `delivery_rate_pct` denominator, and in the `delivery_rate_pct` CASE-WHEN zero-check). `total_delivered` is computed 3 times. `total_revenue` is computed 3 times.

3. **Correlated subqueries for `partner_sites`**: Two separate correlated subqueries fetch `site_name` and `vertical` from `partner_sites` — should be a single JOIN.

4. **`SELECT DISTINCT` on the outer query**: The query produces one row per campaign (campaigns is the driving table), so `DISTINCT` is unnecessary. It forces a deduplication pass over the entire result set.

5. **Correlated subquery in `ORDER BY`**: `total_revenue` is recomputed a 4th time in the ORDER BY clause instead of referencing the already-computed column.

6. **String manipulation for date filtering**: `SUBSTR(c.created_at, 1, 4) || SUBSTR(c.created_at, 6, 2) >= '202301'` is semantically equivalent to `SUBSTR(c.created_at, 1, 7) >= '2023-01'` which is clearer and avoids unnecessary string concatenation.

### Optimizations Applied

| # | Optimization | Impact |
|---|-------------|--------|
| 1 | Replace 8 correlated notification subqueries with a single pre-aggregated subquery (`n_agg`) joined once | **Major** — reduces notification table scans from ~4,875 to 1 |
| 2 | Replace 3 correlated revenue subqueries with a single pre-aggregated subquery (`r_agg`) joined once | **Major** — reduces revenue_events scans from ~1,125 to 1 |
| 3 | Replace 2 correlated partner_sites subqueries with a single JOIN | **Minor** — partner_sites is 50 rows, but cleaner |
| 4 | Remove `SELECT DISTINCT` | **Minor** — eliminates unnecessary deduplication sort |
| 5 | Reference pre-computed revenue in ORDER BY | **Minor** — avoids redundant subquery |
| 6 | Simplify date filter to `SUBSTR(c.created_at, 1, 7) >= '2023-01'` | **Clarity** — same performance, more readable |

### Suggested Indexes

```sql
CREATE INDEX idx_notifications_campaign_id ON notifications(campaign_id);
CREATE INDEX idx_revenue_events_campaign_id ON revenue_events(campaign_id);
CREATE INDEX idx_campaigns_status ON campaigns(status);
CREATE INDEX idx_campaigns_created_at ON campaigns(created_at);
```

The first two indexes are critical: they allow the aggregation subqueries to use index-based lookups instead of full table scans on the 2M-row notifications and 200K-row revenue_events tables. The campaigns indexes provide modest improvement for the WHERE clause filter.

### Expected Performance Improvement

The original query scans the notifications table approximately 4,875+ times. The optimized query scans it exactly once. Assuming each scan takes ~0.5s on a 2M-row table without indexes, the original query would take ~40+ minutes while the optimized version completes in under 2 seconds. With proper indexes, both the aggregation subqueries become index scans, further reducing to sub-second execution.

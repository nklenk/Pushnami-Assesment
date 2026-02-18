# Challenge 3: SQL Analysis

## Objective

Answer 5 complex business questions using SQL, then optimize a poorly-written query. All queries should run against SQLite (load the CSVs into a SQLite database if you haven't already).

## Setup

If you haven't already, load the generated CSV data into SQLite:

```python
import sqlite3
import pandas as pd

db = sqlite3.connect("pushnami.db")
for table in ["partner_sites", "subscribers", "campaigns", "notifications", "revenue_events"]:
    df = pd.read_csv(f"output/{table}.csv")
    df.to_sql(table, db, if_exists="replace", index=False)
db.close()
```

## Business Questions

### Question 1: Cohort Retention Analysis

Build a monthly cohort retention matrix showing the percentage of subscribers who remain "active" (clicked at least one notification) at months 1 through 6 after their opt-in month.

**Expected output format:**

| cohort_month | subscribers | month_1 | month_2 | month_3 | month_4 | month_5 | month_6 |
|---|---|---|---|---|---|---|---|
| 2023-01 | 4,521 | 32.1% | 24.5% | 19.8% | ... | ... | ... |
| 2023-02 | 5,102 | 30.8% | 23.1% | ... | ... | ... | ... |

**Requirements:**
- Define "active" clearly (at least one click in the given month)
- Handle subscribers with null opt-in dates explicitly (exclude with a note)
- Show actual subscriber counts per cohort, not just percentages
- Comment on any trends you observe in the results

---

### Question 2: Multi-Touch Revenue Attribution

For subscribers who received notifications from **multiple campaigns** before their first conversion, calculate revenue attribution using two models:

1. **Last-touch attribution**: 100% of revenue credited to the last campaign that sent a notification before conversion
2. **Linear attribution**: Revenue split equally among all campaigns that touched the subscriber before conversion

**Expected output format:**

| campaign_id | campaign_type | last_touch_revenue | linear_revenue | difference | difference_pct |
|---|---|---|---|---|---|
| ... | promotional | $12,450 | $8,230 | $4,220 | 33.9% |

**Requirements:**
- Only include subscribers with 2+ campaign touches before first conversion
- "Before conversion" means the notification was sent before the conversion timestamp
- Show top 20 campaigns by last-touch revenue
- Briefly explain which attribution model you'd recommend for this business and why

---

### Question 3: Anomaly Detection — Unusual Campaign CTRs

Identify campaigns with statistically unusual click-through rates — specifically, campaigns whose CTR is more than 2 standard deviations from the mean CTR for their campaign type.

**Requirements:**
- Calculate CTR as clicks / delivered (not clicks / sent)
- Group statistics by `campaign_type` (each type has its own mean and std dev)
- **Account for sample size**: Exclude campaigns with fewer than 100 delivered notifications (small samples produce unreliable rates)
- Flag whether each anomaly is unusually HIGH or unusually LOW
- Include the campaign's CTR, the type's mean CTR, std dev, and z-score

**Expected output columns:**
`campaign_id, campaign_type, delivered, clicks, ctr, type_mean_ctr, type_stddev, z_score, anomaly_direction`

---

### Question 4: Partner Composite Ranking

Rank all partner sites by a composite score that combines three factors:

1. **Revenue score** (40% weight): Total revenue generated
2. **Engagement score** (35% weight): Subscriber click-through rate
3. **Growth score** (25% weight): Month-over-month subscriber acquisition growth rate

**Requirements:**
- Normalize each factor to a 0-100 scale using min-max normalization within the dataset
- Handle new partners with small sample sizes: if a partner has fewer than 1,000 total notifications, apply a confidence discount (multiply their score by `n/1000`)
- Show the final composite score and rank, along with each component score
- Include the partner's tier and vertical for context

**Expected output columns:**
`partner_site_id, site_name, tier, vertical, revenue_score, engagement_score, growth_score, confidence_factor, composite_score, rank`

---

### Question 5: Full Funnel Analysis by Send Time

Calculate the complete notification funnel — sent → delivered → clicked → converted → revenue — broken down by **day of week** and **hour of day**.

**Requirements:**
- Use `sent_at` as the reference timestamp
- Calculate absolute counts AND rates at each funnel stage
- Identify the optimal send times (top 5 day+hour combinations) by:
  - Highest conversion rate
  - Highest revenue per notification sent
- Note any patterns you observe (e.g., weekday vs. weekend, morning vs. evening)

---

### Question 6: Query Optimization Challenge

Review the query in `reference/slow_query.sql`. This query produces correct results but is extremely inefficient.

**Your task:**
1. **Identify** every performance issue in the query (list them)
2. **Rewrite** the query to be as efficient as possible while producing identical results
3. **Explain** each optimization and why it improves performance
4. If applicable, **suggest indexes** that would further improve performance in a production database

## Deliverables

Create `solutions/03_sql_analysis.sql` containing all your queries with clear comments, plus `solutions/03_commentary.md` with your analysis, trend observations, and query optimization explanations.

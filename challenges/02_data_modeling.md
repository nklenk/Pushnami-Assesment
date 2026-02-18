# Challenge 2: Dimensional Model Design

## Objective

Design an analytics-ready dimensional model (star or snowflake schema) from the raw operational data. Then define 8 key business metrics with precision.

## Context

The raw data you profiled in Challenge 1 represents an operational system. For analytics and reporting, you need a proper dimensional model that:

- Separates facts from dimensions
- Handles slowly-changing dimensions where appropriate
- Makes common analytical queries simple and fast
- Accommodates the data quality issues you found (by fixing them at the transformation layer)

## Tasks

### Part A — Dimensional Model

Design a complete dimensional model. Your deliverable should include:

1. **Entity-relationship diagram** (Mermaid, ASCII art, or any visual format)
2. **Complete DDL** in PostgreSQL dialect for all tables:
   - Fact tables (with proper grain documentation)
   - Dimension tables (with SCD type noted where relevant)
   - Include primary keys, foreign keys, NOT NULL constraints, and appropriate indexes
3. **Design decisions document** explaining:
   - Why you chose star vs. snowflake (or hybrid)
   - How you handle the campaign ID format change
   - How you deal with late-arriving facts (e.g., revenue that arrives days after conversion)
   - How you handle the timezone inconsistency
   - What you chose as the grain for each fact table and why

### Part B — Metric Definitions

Define the following 8 business metrics with **precision**. For each metric, provide:

| Field | Description |
|-------|-------------|
| **Metric Name** | As stated below |
| **Business Definition** | Plain-English explanation a VP would understand |
| **SQL Definition** | Complete, runnable SQL against your dimensional model |
| **Denominator Logic** | Exactly what's included/excluded in the denominator |
| **Edge Cases** | Scenarios that could produce misleading results |
| **Assumptions** | What you're assuming and why |

#### The 8 Metrics

1. **Subscriber Acquisition Cost by Channel**
   - How much does it cost to acquire a subscriber through each channel?
   - Consider: What constitutes "cost"? How do you handle shared campaign costs?

2. **Notification Delivery Rate**
   - What percentage of sent notifications are successfully delivered?
   - Consider: How do you handle notifications with null delivery timestamps?

3. **Click-Through Rate (CTR)**
   - What percentage of delivered notifications result in a click?
   - Consider: Should the denominator be "sent" or "delivered"? Why?

4. **Revenue Per Mille (RPM) by Partner**
   - Revenue generated per 1,000 notifications sent, broken by partner site
   - Consider: How do you handle currency differences? Negative revenue?

5. **Subscriber Lifetime Value (LTV)** — 30, 60, and 90 day windows
   - Cumulative revenue attributed to a subscriber within N days of opt-in
   - Consider: What about subscribers with null opt-in dates? Multi-currency?

6. **Campaign ROI**
   - (Revenue - Cost) / Cost for each campaign
   - Consider: Time lag between spend and revenue. How do you handle campaigns still in flight?

7. **Churn Rate**
   - What percentage of subscribers become inactive over a given period?
   - Consider: How do you *define* "churned" for push notification subscribers? There's no explicit cancel event — you must define inactivity.

8. **Reactivation Rate**
   - What percentage of churned subscribers re-engage?
   - Consider: This depends on your churn definition. Be consistent.

## Deliverables

Create `solutions/02_data_model.sql` containing your DDL and metric SQL, plus `solutions/02_design_decisions.md` with your explanations and assumptions.

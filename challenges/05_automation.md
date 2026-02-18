# Challenge 5: Business Automation

## Objective

Build two working automation scripts that demonstrate your ability to create practical, business-valuable tools from data.

---

## Automation 1: Metric Anomaly Detector

### Background

Pushnami's ops team currently monitors dashboards manually. When a delivery rate drops or CTR spikes unexpectedly, they often don't notice until a partner complains. You need to automate this.

### Requirements

Build a Python script (`solutions/05_anomaly_detector.py`) that:

1. **Connects** to the SQLite database (or reads CSVs directly)
2. **Calculates current-period metrics** for a configurable lookback window:
   - Notification delivery rate (overall and by partner)
   - Click-through rate (overall and by campaign type)
   - Revenue per notification (overall and by partner)
   - Subscriber opt-in rate (new subscribers per day vs. trailing average)
3. **Detects anomalies** using a statistical or algorithmic method of your choice:
   - Z-score vs. trailing average
   - IQR-based outlier detection
   - Percentage change threshold
   - Or something more sophisticated — your call
4. **Generates a simulated Slack alert** as a JSON object for each anomaly detected:

```json
{
    "channel": "#data-alerts",
    "username": "Metric Monitor",
    "icon_emoji": ":chart_with_upwards_trend:",
    "blocks": [
        {
            "type": "header",
            "text": {"type": "plain_text", "text": "⚠️ Anomaly Detected: Delivery Rate Drop"}
        },
        {
            "type": "section",
            "fields": [
                {"type": "mrkdwn", "text": "*Metric:* Delivery Rate"},
                {"type": "mrkdwn", "text": "*Current:* 84.2%"},
                {"type": "mrkdwn", "text": "*Expected:* 91.5% ± 2.1%"},
                {"type": "mrkdwn", "text": "*Severity:* HIGH"}
            ]
        },
        {
            "type": "section",
            "text": {
                "type": "mrkdwn",
                "text": "*Likely Cause:* Partner site PS-0023 (SportsPulse) showing 62% delivery rate vs 90% baseline. Started ~2 hours ago. Possible browser update or site change affecting service worker."
            }
        }
    ]
}
```

5. **Include context in alerts**: Don't just say "metric is anomalous" — identify the most likely contributing factor (which partner, which campaign type, which time period)

### Configuration

The script should accept parameters:
- `--lookback-days` (default: 7) — how many days of history to use as baseline
- `--threshold` (default: 2.0) — sensitivity (in standard deviations or equivalent)
- `--output` (default: stdout) — where to write the alerts (file path or stdout)

---

## Automation 2: Automated Executive Summary

### Background

Every Monday morning, the VP of Ops asks "how did last week go?" The data team spends 2 hours pulling numbers manually. Automate this.

### Requirements

Build a Python script (`solutions/05_executive_summary.py`) that:

1. **Generates a weekly summary** for the most recent complete week in the data
2. **Includes the following sections:**

   **a. Key Metrics Dashboard**
   - Total notifications sent, delivery rate, CTR, conversion rate
   - Total revenue, average revenue per conversion
   - New subscribers, net subscriber growth (new minus unsubscribed)
   - Week-over-week change for each metric (with up/down indicators)

   **b. Top & Bottom Performers**
   - Top 5 partners by revenue
   - Bottom 5 partners by delivery rate (with minimum volume threshold)
   - Top 3 campaigns by ROI
   - Top 3 campaign types by CTR

   **c. Trends & Observations**
   - Any metric that changed >15% week-over-week (flagged as notable)
   - Subscriber acquisition trend (growing, stable, or declining)
   - Revenue concentration risk (% of revenue from top 3 partners)

   **d. One Actionable Insight**
   - Generate one specific, data-driven recommendation
   - This should be derived from the data patterns, not generic advice
   - Example: "Partner X's CTR dropped 40% this week — their top campaign shifted from promotional to re-engagement. Recommend reviewing their campaign mix."

3. **Output format**: Generate the summary as formatted HTML suitable for email, AND as a plain-text version suitable for Slack. Write both to files.

### Example output structure (plain text):

```
═══════════════════════════════════════════════════
Pushnami WEEKLY BUSINESS SUMMARY
Week of June 17 – June 23, 2024
═══════════════════════════════════════════════════

📊 KEY METRICS
─────────────────────────────────────────────
  Notifications Sent:    1,234,567    (+3.2% WoW)
  Delivery Rate:         91.4%        (-0.8% WoW)  ⚠️
  Click-Through Rate:    4.2%         (+0.1% WoW)
  Conversion Rate:       0.51%        (+0.03% WoW)
  Total Revenue:         $48,291      (+7.1% WoW)
  New Subscribers:       12,456       (-2.1% WoW)

🏆 TOP PERFORMERS
─────────────────────────────────────────────
  1. TechHub          $8,412 revenue   (+12%)
  2. NewsFlash        $6,891 revenue   (+3%)
  ...

⚠️ NEEDS ATTENTION
─────────────────────────────────────────────
  1. GameZone         72.1% delivery   (vs 91% avg)
  2. TravelNow        1.2% CTR         (vs 4.1% avg)
  ...

💡 INSIGHT
─────────────────────────────────────────────
  Revenue concentration risk is increasing: top 3
  partners now account for 47% of total revenue
  (up from 39% last month). Recommend accelerating
  partner diversification efforts.

═══════════════════════════════════════════════════
```

## Deliverables

- `solutions/05_anomaly_detector.py` — Working anomaly detection script
- `solutions/05_executive_summary.py` — Working summary generation script
- Both should be runnable: `python solutions/05_anomaly_detector.py` and `python solutions/05_executive_summary.py`
- Both should produce their output to the `solutions/` directory

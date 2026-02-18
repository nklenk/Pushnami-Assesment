# Data Discovery Report: Pushnami Push Notification Platform

> Generated: 2026-02-18 03:50:44
> Data Range: 2023-01-01 to 2024-06-30
> Source: 5 CSV files from output/

## Executive Summary

This report profiles 5 datasets comprising 2,000,000 notification events, 102,000 subscribers, 500 campaigns, 200,000 revenue events, and 50 partner sites spanning 18 months (Jan 2023 – Jun 2024).

**10 data quality issues** were identified: 4 Critical, 2 High, 3 Medium, 1 Low. The most impactful issues are orphaned foreign key references (subscribers → phantom partners, revenue → non-existent notifications), duplicate subscriber records, and a timezone inconsistency window that affects 3 months of notification timestamps.

Key findings that impact downstream analysis:
- ~2% of subscribers reference non-existent partner sites — breaks partner-level attribution
- ~2% duplicate subscribers inflate counts and skew per-subscriber metrics
- ~3% of revenue events are orphaned — revenue attribution is incomplete
- Jun-Aug 2023 notifications have a timezone inconsistency affecting ~5% of records
- Campaign IDs changed format mid-stream — requires surrogate keys in the dimensional model
- Revenue is multi-currency without normalization — monetary aggregations are unreliable

---

## Part A: Data Profiling

### Table: partner_sites

**Row Count:** 50

#### Schema Overview

| Column | Data Type | Non-Null | Null % | Empty % | Unique | Sample Values |
|--------|-----------|----------|--------|---------|--------|---------------|
| partner_site_id | object | 50 | 0.0% | 0.0% | 50 | PS-0001, PS-0002, PS-0003 |
| site_name | object | 50 | 0.0% | 0.0% | 44 | NewsWire, TechWire, BestCentral |
| domain | object | 50 | 0.0% | 0.0% | 49 | www.newswire.org, www.techwire.com, www.bestcentral.io |
| vertical | object | 50 | 0.0% | 0.0% | 10 | ecommerce, gaming, news |
| onboard_date | object | 50 | 0.0% | 0.0% | 47 | 2023-07-10, 2023-06-19, 2023-08-05 |
| status | object | 50 | 0.0% | 0.0% | 3 | active, active, paused |
| monthly_uniques | int64 | 50 | 0.0% | 0.0% | 50 | 4584866, 232599, 1349319 |
| tier | object | 50 | 0.0% | 0.0% | 3 | enterprise, starter, professional |
| revenue_share_pct | float64 | 50 | 0.0% | 0.0% | 26 | 0.18, 0.32, 0.36 |
| primary_region | object | 50 | 0.0% | 0.0% | 10 | APAC, CA, EU-East |

#### Cardinality & Distributions

**partner_site_id** (50 unique values):

| Value | Count |
|-------|-------|
| PS-0001 | 1 |
| PS-0038 | 1 |
| PS-0028 | 1 |
| PS-0029 | 1 |
| PS-0030 | 1 |
| PS-0031 | 1 |
| PS-0032 | 1 |
| PS-0033 | 1 |
| PS-0034 | 1 |
| PS-0035 | 1 |

**site_name** (44 unique values):

| Value | Count |
|-------|-------|
| HealthBase | 2 |
| TechWire | 2 |
| StreamWire | 2 |
| NewsWorld | 2 |
| CoreZone | 2 |
| QuickCentral | 2 |
| ShopNow | 1 |
| GameWorld | 1 |
| FreshZone | 1 |
| SportsBase | 1 |

**domain** (49 unique values):

| Value | Count |
|-------|-------|
| www.quickcentral.net | 2 |
| www.newswire.org | 1 |
| www.streamcentral.org | 1 |
| www.gameworld.com | 1 |
| www.freshzone.net | 1 |
| www.streamwire.com | 1 |
| www.sportsbase.net | 1 |
| www.healthflash.co | 1 |
| www.financecentral.org | 1 |
| www.dailywatch.co | 1 |

**vertical** (10 unique values):

| Value | Count |
|-------|-------|
| news | 7 |
| travel | 6 |
| finance | 6 |
| education | 6 |
| sports | 6 |
| technology | 5 |
| health | 5 |
| entertainment | 4 |
| ecommerce | 3 |
| gaming | 2 |

**onboard_date** (47 unique values):

| Value | Count |
|-------|-------|
| 2023-02-24 | 2 |
| 2023-02-23 | 2 |
| 2023-05-28 | 2 |
| 2023-07-10 | 1 |
| 2023-01-07 | 1 |
| 2023-05-10 | 1 |
| 2023-10-31 | 1 |
| 2023-08-19 | 1 |
| 2024-03-29 | 1 |
| 2023-01-31 | 1 |

**status** (3 unique values):

| Value | Count |
|-------|-------|
| active | 38 |
| paused | 9 |
| churned | 3 |

**monthly_uniques** (50 unique values):

| Value | Count |
|-------|-------|
| 4584866 | 1 |
| 784255 | 1 |
| 2402843 | 1 |
| 4868516 | 1 |
| 1330641 | 1 |
| 3397114 | 1 |
| 4906198 | 1 |
| 2526557 | 1 |
| 4520004 | 1 |
| 3685758 | 1 |

**tier** (3 unique values):

| Value | Count |
|-------|-------|
| enterprise | 27 |
| professional | 20 |
| starter | 3 |

**revenue_share_pct** (26 unique values):

| Value | Count |
|-------|-------|
| 0.17 | 4 |
| 0.32 | 4 |
| 0.21 | 3 |
| 0.19 | 3 |
| 0.41 | 3 |
| 0.37 | 3 |
| 0.23 | 2 |
| 0.35 | 2 |
| 0.43 | 2 |
| 0.22 | 2 |

**primary_region** (10 unique values):

| Value | Count |
|-------|-------|
| CA | 9 |
| US-South | 7 |
| EU-East | 6 |
| EU-West | 6 |
| US-West | 6 |
| US-Central | 4 |
| US-East | 4 |
| APAC | 3 |
| LATAM | 3 |
| AU | 2 |

#### Numeric Ranges

| Column | Min | Max | Mean | Median | Std Dev |
|--------|-----|-----|------|--------|---------|
| monthly_uniques | 24187 | 4906198 | 2,343,042.7000 | 2,374,439.5000 | 1,391,304.5360 |
| revenue_share_pct | 0.16 | 0.45 | 0.2960 | 0.3000 | 0.0928 |

#### Date Ranges

| Column | Min | Max |
|--------|-----|-----|
| onboard_date | 2023-01-07 00:00:00 | 2024-03-29 00:00:00 |

#### Volume Patterns (by Month)

| Month | Count |
|-------|-------|
| 2023-01 | 2 |
| 2023-02 | 5 |
| 2023-03 | 4 |
| 2023-04 | 2 |
| 2023-05 | 5 |
| 2023-06 | 2 |
| 2023-07 | 4 |
| 2023-08 | 2 |
| 2023-09 | 3 |
| 2023-10 | 2 |
| 2023-11 | 2 |
| 2023-12 | 5 |
| 2024-01 | 5 |
| 2024-02 | 3 |
| 2024-03 | 4 |

---

### Table: subscribers

**Row Count:** 102,000

#### Schema Overview

| Column | Data Type | Non-Null | Null % | Empty % | Unique | Sample Values |
|--------|-----------|----------|--------|---------|--------|---------------|
| subscriber_id | object | 102,000 | 0.0% | 0.0% | 102,000 | SUB-0000001, SUB-0000002, SUB-0000003 |
| partner_site_id | object | 102,000 | 0.0% | 0.0% | 53 | PS-0020, PS-0025, PS-0038 |
| device_type | object | 102,000 | 0.0% | 0.0% | 14 | android_samsung, ios_safari, android_samsung |
| region | object | 102,000 | 0.0% | 0.0% | 20 | EU-West, US-Central, EU-East |
| acquisition_source | object | 102,000 | 0.0% | 0.0% | 14 | email_campaign, partner_cross_promo, referral |
| opt_in_date | object | 101,002 | 0.98% | 0.0% | 98,904 | 2023-10-15 23:13:13, 2023-12-30 06:21:37, 2023-11-01 06:0... |
| status | object | 102,000 | 0.0% | 0.0% | 3 | active, unsubscribed, inactive |
| email_hash | object | 102,000 | 0.0% | 0.0% | 100,000 | 77f460c93c4f4952, 8685239dedd249f3, 42195ccd839d4d38 |
| browser_language | object | 102,000 | 0.0% | 0.0% | 7 | en-US, en-US, fr-FR |

#### Cardinality & Distributions

**device_type** (14 unique values):

| Value | Count |
|-------|-------|
| desktop_firefox | 14,679 |
| ios_safari | 14,586 |
| ios_chrome | 14,456 |
| android_chrome | 14,417 |
| android_samsung | 14,410 |
| desktop_chrome | 14,391 |
| desktop_edge | 14,381 |
| DESKTOP_FIREFOX | 113 |
| DESKTOP_CHROME | 108 |
| IOS_CHROME | 106 |

**region** (20 unique values):

| Value | Count |
|-------|-------|
| EU-West | 10,375 |
| APAC | 10,254 |
| US-South | 10,198 |
| US-East | 10,179 |
| US-Central | 10,164 |
| LATAM | 10,082 |
| US-West | 10,072 |
| CA | 10,054 |
| AU | 10,005 |
| EU-East | 9,944 |

**acquisition_source** (14 unique values):

| Value | Count |
|-------|-------|
| partner_cross_promo | 14,703 |
| organic | 14,698 |
| email_campaign | 14,465 |
| direct | 14,426 |
| referral | 14,420 |
| social_media | 14,352 |
| paid_search | 14,289 |
|  direct | 109 |
|  organic | 101 |
|  referral | 96 |

**status** (3 unique values):

| Value | Count |
|-------|-------|
| active | 61,902 |
| inactive | 24,254 |
| unsubscribed | 15,844 |

**browser_language** (7 unique values):

| Value | Count |
|-------|-------|
| en-US | 56,245 |
| en-GB | 10,324 |
| es-ES | 10,100 |
| pt-BR | 8,189 |
| ja-JP | 6,988 |
| fr-FR | 5,165 |
| de-DE | 4,989 |

#### Date Ranges

| Column | Min | Max |
|--------|-----|-----|
| opt_in_date | 2023-01-01 04:24:59 | 2024-06-22 23:58:48 |

#### Volume Patterns (by Month)

| Month | Count |
|-------|-------|
| 2023-01 | 1,794 |
| 2023-02 | 2,477 |
| 2023-03 | 3,597 |
| 2023-04 | 4,096 |
| 2023-05 | 4,576 |
| 2023-06 | 4,852 |
| 2023-07 | 5,447 |
| 2023-08 | 5,829 |
| 2023-09 | 5,851 |
| 2023-10 | 6,281 |
| 2023-11 | 6,371 |
| 2023-12 | 6,867 |
| 2024-01 | 7,214 |
| 2024-02 | 6,828 |
| 2024-03 | 7,543 |
| 2024-04 | 7,608 |
| 2024-05 | 7,962 |
| 2024-06 | 5,809 |

---

### Table: campaigns

**Row Count:** 500

#### Schema Overview

| Column | Data Type | Non-Null | Null % | Empty % | Unique | Sample Values |
|--------|-----------|----------|--------|---------|--------|---------------|
| campaign_id | object | 500 | 0.0% | 0.0% | 500 | 10000, c14384a0-0826-40d2-96ee-dca1f712a792, afc2097c-fa3... |
| partner_site_id | object | 500 | 0.0% | 0.0% | 50 | PS-0020, PS-0006, PS-0013 |
| campaign_type | object | 500 | 0.0% | 0.0% | 6 | transactional, promotional, daily_digest |
| channel | object | 500 | 0.0% | 0.0% | 4 | web_push, in_app, mobile_push |
| audience_size | int64 | 500 | 0.0% | 0.0% | 500 | 16480, 44812, 20975 |
| created_at | object | 500 | 0.0% | 0.0% | 500 | 2023-06-03 03:32:42, 2024-06-23 22:48:57, 2023-10-19 01:0... |
| scheduled_send | object | 500 | 0.0% | 0.0% | 500 | 2023-06-07 18:23:42, 2024-06-27 09:23:57, 2023-10-22 07:3... |
| budget | float64 | 500 | 0.0% | 0.0% | 499 | 2933.7, 4769.97, 2605.41 |
| bid_type | object | 500 | 0.0% | 0.0% | 3 | cpm, cpm, cpc |
| bid_amount | float64 | 500 | 0.0% | 0.0% | 495 | 2.0333, 1.3924, 0.9702 |
| status | object | 500 | 0.0% | 0.0% | 5 | paused, completed, completed |

#### Cardinality & Distributions

**partner_site_id** (50 unique values):

| Value | Count |
|-------|-------|
| PS-0044 | 21 |
| PS-0047 | 15 |
| PS-0048 | 15 |
| PS-0042 | 15 |
| PS-0046 | 14 |
| PS-0006 | 14 |
| PS-0016 | 13 |
| PS-0021 | 13 |
| PS-0026 | 12 |
| PS-0040 | 12 |

**campaign_type** (6 unique values):

| Value | Count |
|-------|-------|
| daily_digest | 93 |
| promotional | 91 |
| re_engagement | 81 |
| onboarding | 80 |
| breaking_news | 79 |
| transactional | 76 |

**channel** (4 unique values):

| Value | Count |
|-------|-------|
| in_app | 136 |
| web_push | 129 |
| mobile_push | 121 |
| email | 114 |

**bid_type** (3 unique values):

| Value | Count |
|-------|-------|
| cpm | 180 |
| cpa | 162 |
| cpc | 158 |

**status** (5 unique values):

| Value | Count |
|-------|-------|
| completed | 255 |
| active | 120 |
| paused | 63 |
| scheduled | 39 |
| cancelled | 23 |

#### Numeric Ranges

| Column | Min | Max | Mean | Median | Std Dev |
|--------|-----|-----|------|--------|---------|
| audience_size | 648 | 49970 | 25,781.5700 | 26,649.0000 | 14,447.0445 |
| budget | 50.64 | 4987.94 | 2,626.5523 | 2,734.3650 | 1,438.7167 |
| bid_amount | 0.0173 | 2.4981 | 1.2838 | 1.3577 | 0.7354 |

#### Date Ranges

| Column | Min | Max |
|--------|-----|-----|
| created_at | 2023-01-01 17:13:35 | 2024-06-25 16:32:56 |
| scheduled_send | 2023-01-02 07:44:57 | 2024-06-27 19:43:13 |

#### Volume Patterns (by Month)

| Month | Count |
|-------|-------|
| 2023-01 | 39 |
| 2023-02 | 27 |
| 2023-03 | 35 |
| 2023-04 | 27 |
| 2023-05 | 30 |
| 2023-06 | 31 |
| 2023-07 | 24 |
| 2023-08 | 24 |
| 2023-09 | 30 |
| 2023-10 | 24 |
| 2023-11 | 26 |
| 2023-12 | 23 |
| 2024-01 | 25 |
| 2024-02 | 19 |
| 2024-03 | 29 |
| 2024-04 | 26 |
| 2024-05 | 38 |
| 2024-06 | 23 |

---

### Table: notifications

**Row Count:** 2,000,000

#### Schema Overview

| Column | Data Type | Non-Null | Null % | Empty % | Unique | Sample Values |
|--------|-----------|----------|--------|---------|--------|---------------|
| notification_id | object | 2,000,000 | 0.0% | 0.0% | 2,000,000 | NOTIF-00000001, NOTIF-00000002, NOTIF-00000003 |
| campaign_id | object | 2,000,000 | 0.0% | 0.0% | 500 | c6c1d05b-9d94-477a-a98a-8140c218ae6c, fbb7bc7b-d228-411b-... |
| subscriber_id | object | 2,000,000 | 0.0% | 0.0% | 102,000 | SUB-0006841, SUB-0025316, SUB-0065776 |
| partner_site_id | object | 2,000,000 | 0.0% | 0.0% | 50 | PS-0025, PS-0007, PS-0002 |
| channel | object | 2,000,000 | 0.0% | 0.0% | 4 | mobile_push, web_push, in_app |
| sent_at | object | 2,000,000 | 0.0% | 0.0% | 1,548,602 | 2024-06-03 15:01:27, 2024-03-01 17:20:41, 2024-04-19 13:3... |
| delivered_at | object | 1,840,157 | 7.99% | 0.0% | 1,453,350 | 2024-06-03 15:01:46, 2024-03-01 17:21:10, 2024-04-19 13:3... |
| clicked_at | object | 83,165 | 95.84% | 0.0% | 82,350 | 2024-04-19 14:37:57, 2023-01-13 08:04:11, 2023-06-26 11:5... |
| converted_at | object | 10,140 | 99.49% | 0.0% | 10,132 | 2023-09-26 21:29:19, 2023-01-21 17:37:01, 2023-12-24 03:4... |

#### Cardinality & Distributions

**partner_site_id** (50 unique values):

| Value | Count |
|-------|-------|
| PS-0044 | 84,252 |
| PS-0042 | 59,969 |
| PS-0047 | 59,928 |
| PS-0048 | 59,836 |
| PS-0046 | 56,142 |
| PS-0006 | 55,779 |
| PS-0021 | 52,118 |
| PS-0016 | 52,031 |
| PS-0026 | 48,113 |
| PS-0040 | 48,091 |

**channel** (4 unique values):

| Value | Count |
|-------|-------|
| in_app | 544,190 |
| web_push | 515,436 |
| mobile_push | 484,141 |
| email | 456,233 |

#### Date Ranges

| Column | Min | Max |
|--------|-----|-----|
| sent_at | 2023-01-02 07:44:59 | 2024-06-27 21:44:11 |
| delivered_at | 2023-01-02 07:45:05 | 2024-06-27 21:44:30 |
| clicked_at | 2023-01-02 07:51:55 | 2024-06-27 22:38:25 |
| converted_at | 2023-01-02 08:28:01 | 2024-06-27 23:15:59 |

#### Volume Patterns (by Month)

| Month | Count |
|-------|-------|
| 2023-01 | 141,474 |
| 2023-02 | 110,279 |
| 2023-03 | 126,284 |
| 2023-04 | 102,878 |
| 2023-05 | 118,644 |
| 2023-06 | 110,720 |
| 2023-07 | 99,543 |
| 2023-08 | 92,010 |
| 2023-09 | 114,673 |
| 2023-10 | 84,462 |
| 2023-11 | 91,614 |
| 2023-12 | 95,568 |
| 2024-01 | 95,627 |
| 2024-02 | 166,204 |
| 2024-03 | 110,400 |
| 2024-04 | 98,909 |
| 2024-05 | 129,922 |
| 2024-06 | 110,789 |

---

### Table: revenue_events

**Row Count:** 200,000

#### Schema Overview

| Column | Data Type | Non-Null | Null % | Empty % | Unique | Sample Values |
|--------|-----------|----------|--------|---------|--------|---------------|
| revenue_id | object | 200,000 | 0.0% | 0.0% | 200,000 | REV-0000001, REV-0000002, REV-0000003 |
| notification_id | object | 200,000 | 0.0% | 0.0% | 16,114 | NOTIF-01865292, NOTIF-00366413, NOTIF-00790342 |
| campaign_id | object | 200,000 | 0.0% | 0.0% | 501 | ba23d6de-753d-4c09-8e99-eca978227821, 203cadaf-d890-4c52-... |
| subscriber_id | object | 200,000 | 0.0% | 0.0% | 9,655 | SUB-0068596, SUB-0001725, SUB-0014933 |
| partner_site_id | object | 200,000 | 0.0% | 0.0% | 51 | PS-0039, PS-0044, PS-0012 |
| event_timestamp | object | 200,000 | 0.0% | 0.0% | 190,521 | 2024-01-05 12:01:36, 2024-05-26 11:45:26, 2023-11-01 12:3... |
| revenue_type | object | 200,000 | 0.0% | 0.0% | 4 | subscription, subscription, ad_click |
| amount | float64 | 200,000 | 0.0% | 0.0% | 24,502 | 29.99, 29.99, 1.92 |
| currency | object | 200,000 | 0.0% | 0.0% | 5 | EUR, USD, USD |

#### Cardinality & Distributions

**revenue_type** (4 unique values):

| Value | Count |
|-------|-------|
| purchase | 69,934 |
| ad_click | 60,099 |
| subscription | 49,859 |
| lead | 20,108 |

**currency** (5 unique values):

| Value | Count |
|-------|-------|
| USD | 140,291 |
| EUR | 23,887 |
| GBP | 15,961 |
| CAD | 10,069 |
| AUD | 9,792 |

#### Numeric Ranges

| Column | Min | Max | Mean | Median | Std Dev |
|--------|-----|-----|------|--------|---------|
| amount | -249.64 | 250.0 | 52.7226 | 16.5400 | 70.4793 |

#### Date Ranges

| Column | Min | Max |
|--------|-----|-----|
| event_timestamp | 2023-01-01 00:41:36 | 2024-06-29 21:39:43 |

#### Volume Patterns (by Month)

| Month | Count |
|-------|-------|
| 2023-01 | 13,895 |
| 2023-02 | 10,916 |
| 2023-03 | 13,349 |
| 2023-04 | 10,216 |
| 2023-05 | 12,009 |
| 2023-06 | 10,719 |
| 2023-07 | 9,629 |
| 2023-08 | 9,791 |
| 2023-09 | 10,743 |
| 2023-10 | 8,732 |
| 2023-11 | 9,453 |
| 2023-12 | 9,500 |
| 2024-01 | 10,508 |
| 2024-02 | 15,533 |
| 2024-03 | 11,216 |
| 2024-04 | 9,845 |
| 2024-05 | 12,908 |
| 2024-06 | 11,038 |

---

### Referential Integrity Summary

| Child Table | FK Column | Parent Table | Parent Column | Match Rate |
|-------------|-----------|-------------|---------------|------------|
| subscribers | partner_site_id | partner_sites | partner_site_id | 98.02% (ISSUE) |
| campaigns | partner_site_id | partner_sites | partner_site_id | 100.0% (OK) |
| notifications | campaign_id | campaigns | campaign_id | 100.0% (OK) |
| notifications | subscriber_id | subscribers | subscriber_id | 100.0% (OK) |
| notifications | partner_site_id | partner_sites | partner_site_id | 100.0% (OK) |
| revenue_events | notification_id | notifications | notification_id | 97.01% (ISSUE) |
| revenue_events | campaign_id | campaigns | campaign_id | 97.01% (ISSUE) |
| revenue_events | subscriber_id | subscribers | subscriber_id | 97.01% (ISSUE) |
| revenue_events | partner_site_id | partner_sites | partner_site_id | 97.01% (ISSUE) |

---

## Part B: Data Quality Audit

### Summary

| Severity | Count |
|----------|-------|
| Critical | 4 |
| High | 2 |
| Medium | 3 |
| Low | 1 |
| **Total** | **10** |

### Issue Catalog

#### DQ-001: Phantom Partner Site References

| Field | Detail |
|-------|--------|
| **Severity** | Critical |
| **Table(s)** | subscribers |
| **Description** | Subscribers reference partner_site_ids that do not exist in partner_sites: ['PS-0077', 'PS-0088', 'PS-0091']. These are orphaned records from a data migration or system error. |
| **Records Affected** | 2,021 (1.98%) |
| **Business Impact** | Revenue attribution impossible for these subscribers. Partner-level reporting understates subscriber counts. Any partner-based analysis silently excludes these records. |
| **Proposed Fix** | Create placeholder 'Unknown' partner dimension records for each phantom ID, or map all to a single 'unattributed' partner record. Flag with a dq_flag column. |
| **Prevention** | Add FK constraint in operational DB. Implement pre-insert validation. Add Great Expectations referential integrity check on each batch. |
| **Detection SQL** | `SELECT s.partner_site_id, COUNT(*) FROM subscribers s LEFT JOIN partner_sites ps ON s.partner_site_id = ps.partner_site_id WHERE ps.partner_site_id IS NULL GROUP BY s.partner_site_id` |

#### DQ-002: Duplicate Subscribers

| Field | Detail |
|-------|--------|
| **Severity** | Critical |
| **Table(s)** | subscribers |
| **Description** | 1981 email_hash values appear multiple times with different subscriber_ids. Variations include: whitespace in acquisition_source, case changes in region, case changes in device_type. This suggests the same subscriber was ingested multiple times with slight field differences. |
| **Records Affected** | 2,000 (1.96%) |
| **Business Impact** | Inflated subscriber counts, double-counting in cohort analyses, skewed per-subscriber metrics (LTV, engagement). Could lead to duplicate notifications. |
| **Proposed Fix** | Deduplicate by email_hash: keep earliest subscriber_id, merge/normalize field values (lowercase, strip whitespace). Create a subscriber_id mapping table for audit trail. |
| **Prevention** | Add unique constraint on email_hash in operational DB. Normalize input fields (lowercase, trim) at ingestion. Implement dedup check before insert. |
| **Detection SQL** | `SELECT email_hash, COUNT(*) FROM subscribers GROUP BY email_hash HAVING COUNT(*) > 1` |

#### DQ-003: Null Opt-In Dates

| Field | Detail |
|-------|--------|
| **Severity** | High |
| **Table(s)** | subscribers |
| **Description** | 998 subscribers have null or empty opt_in_date. Cannot determine when these subscribers joined the platform. |
| **Records Affected** | 998 (0.98%) |
| **Business Impact** | Breaks cohort analysis (Challenge 3 Q1), LTV calculations, and subscriber lifecycle metrics. These subscribers cannot be assigned to an acquisition cohort. |
| **Proposed Fix** | Impute with the earliest notification sent_at for that subscriber. If no notifications exist, flag as 'unknown_optin' and exclude from time-based analyses. |
| **Prevention** | Make opt_in_date NOT NULL at the application layer. Add validation check at API ingestion point. |
| **Detection SQL** | `SELECT COUNT(*) FROM subscribers WHERE opt_in_date IS NULL OR opt_in_date = ''` |

#### DQ-004: Campaign ID Format Inconsistency

| Field | Detail |
|-------|--------|
| **Severity** | Medium |
| **Table(s)** | campaigns, notifications, revenue_events |
| **Description** | Campaign IDs use two different formats: 247 numeric IDs (before ~2023-09-14) and 253 UUIDs (after ~2023-09-16). This indicates a system migration around 2023-09-15. |
| **Records Affected** | 500 (100.0%) |
| **Business Impact** | JOINs on campaign_id work correctly since both are strings, but any downstream system that assumes a single ID format (e.g., regex validation, integer casting) will break. Cross-format campaign comparisons may be confusing for analysts. |
| **Proposed Fix** | Assign surrogate integer keys in the dimensional model. Store original campaign_id as source_campaign_id for traceability. |
| **Prevention** | Define campaign_id format standards. When migrating ID formats, backfill old records to the new format or use a consistent abstraction layer. |
| **Detection SQL** | `SELECT campaign_id, created_at FROM campaigns ORDER BY created_at` |

#### DQ-005: Timezone Confusion in Notifications

| Field | Detail |
|-------|--------|
| **Severity** | Critical |
| **Table(s)** | notifications |
| **Description** | During June-August 2023, approximately 5% of notifications (~15,113 records) appear to have timestamps recorded in US/Central (UTC-6) rather than UTC. Early morning hours (0-5) account for 4.4% of events in this window vs 6.8% in Sep-Nov 2023, suggesting shifted timestamps. No timezone indicator is present in the data. |
| **Records Affected** | 15,113 (0.76%) |
| **Business Impact** | Send-time analysis is unreliable for this period. Funnel timing (sent→delivered→clicked) may show impossible sequences. Cohort analysis and time-of-day optimization are affected. |
| **Proposed Fix** | For Jun-Aug 2023 notifications: identify CST records by comparing sent_at to campaign scheduled_send (offset of ~6h). Add 6 hours to normalize to UTC. Add a tz_corrected flag. |
| **Prevention** | Enforce UTC storage in all application code. Add timezone validation at ingestion. Log timezone metadata with every timestamp. |
| **Detection SQL** | `SELECT CAST(SUBSTR(sent_at,12,2) AS INT) as hour, COUNT(*) FROM notifications WHERE sent_at BETWEEN '2023-06-01' AND '2023-08-31' GROUP BY hour ORDER BY hour` |

#### DQ-006: Anomalous Volume Spike (Feb 2024)

| Field | Detail |
|-------|--------|
| **Severity** | Low |
| **Table(s)** | notifications |
| **Description** | Notification volume during Feb 1-14, 2024 is ~1.8x the January 2024 daily average (8,883/day vs 5,033/day). 2 days exceed the 30-day rolling mean + 2σ threshold. Pattern is consistent with a large partner onboarding event rather than a data error. |
| **Records Affected** | 124,370 (6.22%) |
| **Business Impact** | If not accounted for, the spike inflates aggregate metrics for Feb 2024. Time-series analyses may show a false trend break. Period-over-period comparisons are skewed. |
| **Proposed Fix** | No data fix needed — this is a legitimate business event. Document as known anomaly. Add metadata flag for the spike period. Exclude from baseline calculations or provide with/without-spike metrics. |
| **Prevention** | Implement partner onboarding notifications to the data team. Add volume anomaly detection (MON-06) to flag spikes automatically. |
| **Detection SQL** | `SELECT SUBSTR(sent_at,1,10) as day, COUNT(*) as cnt FROM notifications GROUP BY day HAVING cnt > (SELECT AVG(c) FROM (SELECT COUNT(*) as c FROM notifications GROUP BY SUBSTR(sent_at,1,10))) * 1.5` |

#### DQ-007: Orphaned Revenue Events

| Field | Detail |
|-------|--------|
| **Severity** | Critical |
| **Table(s)** | revenue_events |
| **Description** | 5,974 revenue events reference notification_ids that do not exist in the notifications table. Of these, 5,974 have explicit 'UNKNOWN' markers in campaign_id, subscriber_id, and partner_site_id fields. |
| **Records Affected** | 5,974 (2.99%) |
| **Business Impact** | Revenue cannot be attributed to campaigns, subscribers, or partners for these events. Total revenue reporting is accurate, but attributed revenue is understated. Campaign ROI and partner RPM calculations exclude this revenue. |
| **Proposed Fix** | Route to 'Unknown' dimension records in the warehouse. Flag with dq_orphaned=True. Attempt to reconcile by matching on timestamp and amount patterns. |
| **Prevention** | Ensure revenue event ingestion validates notification_id exists before writing. Implement dead-letter queue for unmatched events. Add referential integrity check. |
| **Detection SQL** | `SELECT COUNT(*) FROM revenue_events r LEFT JOIN notifications n ON r.notification_id = n.notification_id WHERE n.notification_id IS NULL` |

#### DQ-008: Unlabeled Negative Revenue (Refunds)

| Field | Detail |
|-------|--------|
| **Severity** | High |
| **Table(s)** | revenue_events |
| **Description** | 998 revenue events have negative amounts (range: $-249.64 to $-0.06, total: $-51298.79). These are likely refunds but have no refund indicator or revenue_type distinction. |
| **Records Affected** | 998 (0.5%) |
| **Business Impact** | Revenue totals are net of refunds (which may be desired), but analysts cannot distinguish gross revenue from net revenue. Refund rate is unknown. Campaign ROI calculations may be misleading if refunds are concentrated. |
| **Proposed Fix** | Add is_refund boolean column: TRUE where amount < 0. Store absolute value in amount column and create separate refund_amount column. Enable gross vs net reporting. |
| **Prevention** | Require revenue_type = 'refund' for negative amounts at ingestion. Add validation rule: negative amounts must have explicit refund flag. |
| **Detection SQL** | `SELECT COUNT(*), SUM(amount) FROM revenue_events WHERE amount < 0` |

#### DQ-009: Multi-Currency Revenue Without Normalization

| Field | Detail |
|-------|--------|
| **Severity** | Medium |
| **Table(s)** | revenue_events |
| **Description** | Revenue events use 5 currencies: USD, EUR, GBP, CAD, AUD. 29.85% of events are non-USD. No exchange rates or normalized amounts are provided. |
| **Records Affected** | 200,000 (100.0%) |
| **Business Impact** | Summing amounts across currencies produces meaningless totals. Revenue comparisons across partners in different currencies are invalid. All monetary aggregations are unreliable without normalization. |
| **Proposed Fix** | Add amount_usd column using exchange rates (static rates acceptable for this dataset's 18-month range; use date-based rates in production). Keep original amount + currency. |
| **Prevention** | Normalize to USD at ingestion time using daily exchange rates. Store both original and normalized amounts. |
| **Detection SQL** | `SELECT currency, COUNT(*), SUM(amount) FROM revenue_events GROUP BY currency` |

#### DQ-010: Case/Whitespace Inconsistencies in Categoricals

| Field | Detail |
|-------|--------|
| **Severity** | Medium |
| **Table(s)** | subscribers |
| **Description** | Categorical fields contain inconsistencies: device_type has case variations (e.g., 'DESKTOP_CHROME' vs 'desktop_chrome'); acquisition_source has leading/trailing whitespace (647 records); region has case variations (e.g., 'us-east' vs 'US-East'). These are likely caused by the same ingestion issues that created duplicate subscribers (DQ-002). |
| **Records Affected** | 2,040 (2.0%) |
| **Business Impact** | GROUP BY queries on these fields produce fragmented results. Filtering by device_type or region may miss records. Cardinality appears higher than reality. |
| **Proposed Fix** | Normalize all categorical fields: lowercase, strip whitespace, apply a mapping dictionary for known variations. |
| **Prevention** | Validate and normalize input at the API layer. Use enum types or lookup tables with case-insensitive matching. |
| **Detection SQL** | `SELECT device_type, COUNT(*) FROM subscribers GROUP BY device_type ORDER BY LOWER(device_type), device_type` |

---

## Part C: Data Quality Monitoring Framework

### Monitoring Checks

| ID | Check | Table(s) | Frequency | Threshold | Pipeline Stage | Alert |
|----|-------|----------|-----------|-----------|----------------|-------|
| MON-01 | FK Integrity: subscribers→partners | subscribers | Hourly | 0% violations | Ingestion | PagerDuty |
| MON-02 | Duplicate subscriber detection | subscribers | Daily | <0.1% new dupes | Post-Transform | Slack |
| MON-03 | Null completeness: opt_in_date | subscribers | Hourly | <0.5% nulls/batch | Ingestion | Slack |
| MON-04 | Campaign ID format validation | campaigns | Real-time | 0% violations | Ingestion | PagerDuty |
| MON-05 | Timestamp timezone consistency | notifications | Hourly | 0% violations | Ingestion | PagerDuty |
| MON-06 | Volume anomaly detection | notifications | Daily | >3σ from 30-day rolling mean | Post-Load | Slack |
| MON-07 | Orphaned revenue events | revenue_events | Hourly | <1% orphans/batch | Post-Transform | Slack |
| MON-08 | Negative revenue flagging | revenue_events | Real-time | 0% unlabeled negatives | Ingestion | Slack |
| MON-09 | Currency distribution drift | revenue_events | Daily | >5pp shift in currency share | Post-Load | Slack |
| MON-10 | Delivery rate baseline | notifications | Hourly | >2σ from 7-day trailing mean | Serving | PagerDuty |
| MON-11 | CTR baseline by campaign type | notifications | Daily | >2σ deviation | Serving | Slack |
| MON-12 | Revenue per notification | revenue+notifications | Daily | >20% WoW change | Serving | Slack |
| MON-13 | Schema drift detection | all | On each load | Any column change | Ingestion | PagerDuty |
| MON-14 | Row count reasonableness | all | On each load | >50% deviation | Ingestion | Slack |

### Escalation Matrix

| Severity | Response Time | Primary Channel | Escalation Path |
|----------|---------------|-----------------|-----------------|
| Critical | 15 min | PagerDuty on-call page | DE Lead → VP Ops |
| High | 1 hour | Slack #data-alerts + PagerDuty | DE Team |
| Medium | 4 hours | Slack #data-quality | DE Team triage |
| Low | Next business day | Slack #data-quality | Weekly standup |

### Recommended Tools

1. **Great Expectations**: Declarative data quality expectations (schema validation, completeness, referential integrity). Run at ingestion and post-transform stages. Integrates with Airflow/Dagster for pipeline orchestration.
2. **dbt tests**: SQL-based validation in the transformation layer — `unique`, `not_null`, `relationships`, `accepted_values` tests. Native to the dbt workflow.
3. **Custom Python (anomaly detector)**: Statistical anomaly detection (z-score, IQR) for metrics that require historical baseline comparison. Implemented in Challenge 5.
4. **Slack + PagerDuty**: Tiered alerting — Slack webhooks for Medium/Low severity, PagerDuty for High/Critical with on-call rotation.

---

## Appendix A: Baseline Metrics for Anomaly Detection

Pre-computed baselines for use in Challenge 5's anomaly detector.

```json
{
  "delivery_rate": {
    "mean": 0.9201,
    "stddev": 0.0009
  },
  "ctr": {
    "mean": 0.0452,
    "stddev": 0.0007
  },
  "ctr_by_campaign_type": {
    "breaking_news": 0.0447,
    "daily_digest": 0.0451,
    "onboarding": 0.045,
    "promotional": 0.0458,
    "re_engagement": 0.0452,
    "transactional": 0.0453
  },
  "revenue_per_notification": {
    "mean": 5.1251,
    "stddev": 0.2178
  },
  "by_partner": {
    "PS-0001": {
      "delivery_rate": 0.9201,
      "total_sent": 36126
    },
    "PS-0002": {
      "delivery_rate": 0.9206,
      "total_sent": 48008
    },
    "PS-0003": {
      "delivery_rate": 0.9177,
      "total_sent": 39817
    },
    "PS-0004": {
      "delivery_rate": 0.9195,
      "total_sent": 43765
    },
    "PS-0005": {
      "delivery_rate": 0.9165,
      "total_sent": 32186
    },
    "PS-0006": {
      "delivery_rate": 0.9198,
      "total_sent": 55779
    },
    "PS-0007": {
      "delivery_rate": 0.9194,
      "total_sent": 43840
    },
    "PS-0008": {
      "delivery_rate": 0.9191,
      "total_sent": 32240
    },
    "PS-0009": {
      "delivery_rate": 0.9183,
      "total_sent": 27951
    },
    "PS-0010": {
      "delivery_rate": 0.9199,
      "total_sent": 35698
    },
    "PS-0011": {
      "delivery_rate": 0.9185,
      "total_sent": 31960
    },
    "PS-0012": {
      "delivery_rate": 0.923,
      "total_sent": 39612
    },
    "PS-0013": {
      "delivery_rate": 0.92,
      "total_sent": 23922
    },
    "PS-0014": {
      "delivery_rate": 0.9209,
      "total_sent": 24310
    },
    "PS-0015": {
      "delivery_rate": 0.9209,
      "total_sent": 39988
    },
    "PS-0016": {
      "delivery_rate": 0.92,
      "total_sent": 52031
    },
    "PS-0017": {
      "delivery_rate": 0.9235,
      "total_sent": 27664
    },
    "PS-0018": {
      "delivery_rate": 0.921,
      "total_sent": 28057
    },
    "PS-0019": {
      "delivery_rate": 0.9193,
      "total_sent": 35939
    },
    "PS-0020": {
      "delivery_rate": 0.9209,
      "total_sent": 47538
    },
    "PS-0021": {
      "delivery_rate": 0.9193,
      "total_sent": 52118
    },
    "PS-0022": {
      "delivery_rate": 0.921,
      "total_sent": 44104
    },
    "PS-0023": {
      "delivery_rate": 0.9203,
      "total_sent": 48042
    },
    "PS-0024": {
      "delivery_rate": 0.9225,
      "total_sent": 27870
    },
    "PS-0025": {
      "delivery_rate": 0.9175,
      "total_sent": 24179
    },
    "PS-0026": {
      "delivery_rate": 0.9205,
      "total_sent": 48113
    },
    "PS-0027": {
      "delivery_rate": 0.9213,
      "total_sent": 36080
    },
    "PS-0028": {
      "delivery_rate": 0.9218,
      "total_sent": 32154
    },
    "PS-0029": {
      "delivery_rate": 0.9216,
      "total_sent": 19946
    },
    "PS-0030": {
      "delivery_rate": 0.9226,
      "total_sent": 23979
    },
    "PS-0031": {
      "delivery_rate": 0.9206,
      "total_sent": 32112
    },
    "PS-0032": {
      "delivery_rate": 0.9214,
      "total_sent": 36009
    },
    "PS-0033": {
      "delivery_rate": 0.9196,
      "total_sent": 28136
    },
    "PS-0034": {
      "delivery_rate": 0.9197,
      "total_sent": 35928
    },
    "PS-0035": {
      "delivery_rate": 0.9195,
      "total_sent": 31529
    },
    "PS-0036": {
      "delivery_rate": 0.9182,
      "total_sent": 47775
    },
    "PS-0037": {
      "delivery_rate": 0.9191,
      "total_sent": 44264
    },
    "PS-0038": {
      "delivery_rate": 0.9202,
      "total_sent": 44106
    },
    "PS-0039": {
      "delivery_rate": 0.9217,
      "total_sent": 28242
    },
    "PS-0040": {
      "delivery_rate": 0.9206,
      "total_sent": 48091
    },
    "PS-0041": {
      "delivery_rate": 0.9187,
      "total_sent": 36030
    },
    "PS-0042": {
      "delivery_rate": 0.9205,
      "total_sent": 59969
    },
    "PS-0043": {
      "delivery_rate": 0.9206,
      "total_sent": 40295
    },
    "PS-0044": {
      "delivery_rate": 0.919,
      "total_sent": 84252
    },
    "PS-0045": {
      "delivery_rate": 0.9204,
      "total_sent": 43939
    },
    "PS-0046": {
      "delivery_rate": 0.919,
      "total_sent": 56142
    },
    "PS-0047": {
      "delivery_rate": 0.9211,
      "total_sent": 59928
    },
    "PS-0048": {
      "delivery_rate": 0.9202,
      "total_sent": 59836
    },
    "PS-0049": {
      "delivery_rate": 0.9201,
      "total_sent": 40116
    },
    "PS-0050": {
      "delivery_rate": 0.9198,
      "total_sent": 40285
    }
  },
  "daily_subscriber_optins": {
    "mean": 187.39,
    "stddev": 59.69
  }
}
```

---

## Appendix B: Dimensional Model Candidates

### Identified Dimensions

| Dimension | Source Table | SCD Type | Notes |
|-----------|------------|----------|-------|
| dim_partner | partner_sites | Type 1 | Status changes overwrite. 50 rows. |
| dim_subscriber | subscribers | Type 2 | Track status changes (active→inactive→unsubscribed). Dedup by email_hash first. |
| dim_campaign | campaigns | Type 1 | Surrogate key required due to ID format change (DQ-004). |
| dim_date | Derived | N/A | Standard date dimension from min/max dates in dataset. |
| dim_channel | Derived | Type 0 | 4 values: web_push, mobile_push, email, in_app. Static. |
| dim_device | Derived | Type 0 | 7 device types. Normalize case first (DQ-010). |
| dim_region | Derived | Type 0 | 10 regions. Normalize case first (DQ-010). |

### Identified Facts

| Fact Table | Grain | Measures | Key Dimensions |
|-----------|-------|----------|----------------|
| fact_notification | 1 notification event | delivered (0/1), clicked (0/1), converted (0/1) | campaign, subscriber, partner, date, channel |
| fact_revenue | 1 revenue event | amount, amount_usd, is_refund | notification, campaign, subscriber, partner, date |

---

## Appendix C: Data Quality Fix Catalog for Pipeline

Actionable fix specifications for Challenge 4's ETL pipeline.

| Fix ID | DQ Issue | Fix Logic | Priority | Complexity |
|--------|----------|-----------|----------|------------|
| FIX-01 | DQ-001 | Create 'Unknown' partner dimension record; remap orphan subscribers | P1 | Low |
| FIX-02 | DQ-002 | Deduplicate by email_hash; keep earliest subscriber_id; normalize fields | P1 | Medium |
| FIX-03 | DQ-003 | Impute null opt_in_date with earliest notification sent_at for subscriber | P2 | Low |
| FIX-04 | DQ-004 | Assign surrogate integer keys; store original as source_campaign_id | P2 | Low |
| FIX-05 | DQ-005 | Detect CST records in Jun-Aug 2023; add +6h to normalize to UTC | P1 | High |
| FIX-06 | DQ-006 | No fix — document as known event; add metadata flag | P3 | Low |
| FIX-07 | DQ-007 | Route orphaned revenue to 'Unknown' dimension records; flag dq_orphaned | P1 | Medium |
| FIX-08 | DQ-008 | Add is_refund boolean where amount < 0 | P2 | Low |
| FIX-09 | DQ-009 | Add amount_usd column using static exchange rates | P1 | Medium |
| FIX-10 | DQ-010 | Normalize categoricals: lowercase, strip whitespace | P2 | Low |

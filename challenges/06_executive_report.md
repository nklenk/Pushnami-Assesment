# Challenge 6: Executive Report (PDF)

## Objective

Create a polished PDF report for Pushnami's VP of Operations that synthesizes your findings from all previous challenges into a strategic business document.

## Context

This is NOT a technical report. Your audience is a VP who:
- Understands the business deeply but doesn't write SQL
- Cares about trends, risks, and opportunities — not methodology
- Wants specific recommendations, not vague suggestions
- Has 15 minutes to read this — be concise and visual

## Required Content

Your report must answer these four strategic questions:

### 1. How is our notification business performing overall?
- Key health metrics with trends
- Are we growing, stable, or declining? In which dimensions?
- How do we compare period-over-period?

### 2. Which partners and channels are driving growth vs. declining?
- Revenue and engagement breakdown by partner tier and vertical
- Channel performance comparison (web push vs. mobile push vs. email vs. in-app)
- Partner lifecycle analysis — are we retaining, growing, or losing partners?

### 3. What are the biggest risks and opportunities in the data?
- Data quality risks and their business implications
- Revenue concentration (dependency on a few large partners)
- Engagement trend concerns (any declining segments?)
- Untapped opportunities (underperforming segments with high potential)

### 4. What should we invest in next quarter?
- Specific, prioritized recommendations (at least 3)
- Each recommendation should have: what to do, expected impact, effort estimate (High/Medium/Low)
- Back each recommendation with data from your analysis

## Requirements

- **Format**: PDF (generated via any method — matplotlib, reportlab, LaTeX, HTML-to-PDF, etc.)
- **Length**: 4–8 pages
- **Visualizations**: Include at least 4 charts/graphs:
  - At least one time-series chart
  - At least one comparison chart (bar, grouped bar, etc.)
  - At least one breakdown chart (pie, treemap, stacked bar, etc.)
  - At least one chart of your choice that tells a compelling story
- **Design**: Clean and professional. Charts should have proper titles, labels, and legends. Use color purposefully.
- **Tone**: Executive-friendly. No jargon. Lead with insights, not data.

## Anti-Patterns (What NOT to Do)

- Don't dump every metric you calculated — curate what matters
- Don't use technical terms without context ("z-score", "SCD Type 2", "CTEs")
- Don't make recommendations without data backing
- Don't present data without interpreting what it means
- Don't use default matplotlib styling without any customization

## Deliverables

- `solutions/06_executive_report.pdf` — The final report
- `solutions/06_report_generator.py` (or `.ipynb`) — The code that generates the report

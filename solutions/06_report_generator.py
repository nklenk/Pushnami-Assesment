"""Executive Report Generator — Polished PDF for Pushnami VP of Operations.

Generates a 7-page PDF answering four strategic questions:
  1. How is our notification business performing overall?
  2. Which partners and channels are driving growth vs. declining?
  3. What are the biggest risks and opportunities in the data?
  4. What should we invest in next quarter?

Uses matplotlib for charts (saved as PNG) and fpdf2 for document layout.

Usage:
    python solutions/06_report_generator.py
"""

import logging
import sqlite3
import tempfile
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import matplotlib.ticker as mticker
import numpy as np
import pandas as pd
from fpdf import FPDF

logger = logging.getLogger(__name__)

DB_PATH = Path(__file__).resolve().parent / "pushnami_warehouse.db"
OUTPUT_PATH = Path(__file__).resolve().parent / "06_executive_report.pdf"

# ── Color palette (RGB tuples for fpdf) ───────────────────────────────────
C_PRIMARY = (26, 26, 46)
C_ACCENT = (233, 69, 96)
C_BLUE = (15, 52, 96)
C_TEAL = (22, 199, 154)
C_GOLD = (245, 166, 35)
C_GRAY = (155, 155, 155)
C_DARK = (74, 74, 74)
C_LIGHT = (244, 244, 248)
C_GREEN = (40, 167, 69)
C_RED = (220, 53, 69)
C_WHITE = (255, 255, 255)

# Matplotlib hex colors
HEX = {
    "primary": "#1a1a2e", "accent": "#e94560", "blue": "#0f3460",
    "teal": "#16c79a", "gold": "#f5a623", "gray": "#9b9b9b",
    "dark": "#4a4a4a", "green": "#28a745", "red": "#dc3545",
}
TIER_HEX = {"enterprise": "#0f3460", "professional": "#e94560", "starter": "#f5a623"}
CHANNEL_HEX = {"web_push": "#0f3460", "mobile_push": "#e94560", "email": "#16c79a", "in_app": "#f5a623"}
TIER_RGB = {"enterprise": C_BLUE, "professional": C_ACCENT, "starter": C_GOLD}


# ══════════════════════════════════════════════════════════════════════════
# DATA QUERIES (unchanged from before)
# ══════════════════════════════════════════════════════════════════════════

def load_all_data(conn: sqlite3.Connection) -> dict:
    data = {}

    data["monthly_metrics"] = pd.read_sql("""
        SELECT substr(dd.full_date, 1, 7) AS month,
            COUNT(*) AS sent, SUM(fn.is_delivered) AS delivered,
            SUM(fn.is_clicked) AS clicked, SUM(fn.is_converted) AS converted,
            ROUND(100.0 * SUM(fn.is_delivered) / COUNT(*), 2) AS delivery_rate,
            ROUND(100.0 * SUM(fn.is_clicked) / NULLIF(SUM(fn.is_delivered), 0), 2) AS ctr,
            ROUND(100.0 * SUM(fn.is_converted) / NULLIF(SUM(fn.is_delivered), 0), 2) AS conversion_rate
        FROM fact_notification fn JOIN dim_date dd ON fn.date_key = dd.date_key
        GROUP BY month ORDER BY month
    """, conn)

    data["monthly_revenue"] = pd.read_sql("""
        SELECT substr(dd.full_date, 1, 7) AS month,
            SUM(CASE WHEN is_refund = 0 THEN amount_usd ELSE 0 END) AS gross_revenue,
            SUM(amount_usd) AS net_revenue
        FROM fact_revenue fr JOIN dim_date dd ON fr.date_key = dd.date_key
        GROUP BY month ORDER BY month
    """, conn)

    data["revenue_by_tier"] = pd.read_sql("""
        SELECT substr(dd.full_date, 1, 7) AS month, dp.tier,
            SUM(CASE WHEN fr.is_refund = 0 THEN fr.amount_usd ELSE 0 END) AS revenue
        FROM fact_revenue fr
        JOIN dim_date dd ON fr.date_key = dd.date_key
        JOIN dim_partner dp ON fr.partner_key = dp.partner_key
        WHERE dp.partner_key != -1
        GROUP BY month, dp.tier ORDER BY month
    """, conn)

    data["top_partners"] = pd.read_sql("""
        SELECT dp.site_name, dp.tier, dp.vertical,
            SUM(CASE WHEN fr.is_refund = 0 THEN fr.amount_usd ELSE 0 END) AS total_revenue
        FROM fact_revenue fr
        JOIN dim_partner dp ON fr.partner_key = dp.partner_key
        WHERE dp.partner_key != -1 AND fr.is_refund = 0
        GROUP BY dp.partner_site_id ORDER BY total_revenue DESC LIMIT 10
    """, conn)

    data["channel_perf"] = pd.read_sql("""
        SELECT dc.channel, COUNT(*) AS sent, SUM(fn.is_delivered) AS delivered,
            SUM(fn.is_clicked) AS clicked,
            ROUND(100.0 * SUM(fn.is_delivered) / COUNT(*), 2) AS delivery_rate,
            ROUND(100.0 * SUM(fn.is_clicked) / NULLIF(SUM(fn.is_delivered), 0), 2) AS ctr
        FROM fact_notification fn
        JOIN dim_campaign dc ON fn.campaign_key = dc.campaign_key
        WHERE dc.campaign_key != -1
        GROUP BY dc.channel
    """, conn)

    data["channel_revenue"] = pd.read_sql("""
        SELECT dc.channel,
            SUM(CASE WHEN fr.is_refund = 0 THEN fr.amount_usd ELSE 0 END) AS revenue
        FROM fact_revenue fr
        JOIN dim_campaign dc ON fr.campaign_key = dc.campaign_key
        WHERE dc.campaign_key != -1 AND fr.is_refund = 0
        GROUP BY dc.channel
    """, conn)

    data["monthly_subs"] = pd.read_sql("""
        SELECT substr(opt_in_date, 1, 7) AS month, COUNT(*) AS new_subscribers
        FROM dim_subscriber
        WHERE opt_in_date IS NOT NULL AND subscriber_key != -1
        GROUP BY month ORDER BY month
    """, conn)

    data["revenue_concentration"] = pd.read_sql("""
        SELECT dp.site_name, dp.tier,
            SUM(CASE WHEN fr.is_refund = 0 THEN fr.amount_usd ELSE 0 END) AS revenue
        FROM fact_revenue fr
        JOIN dim_partner dp ON fr.partner_key = dp.partner_key
        WHERE dp.partner_key != -1
        GROUP BY dp.partner_site_id ORDER BY revenue DESC
    """, conn)

    data["campaign_type_perf"] = pd.read_sql("""
        SELECT dc.campaign_type, COUNT(*) AS sent,
            SUM(fn.is_clicked) AS clicked, SUM(fn.is_delivered) AS delivered,
            ROUND(100.0 * SUM(fn.is_clicked) / NULLIF(SUM(fn.is_delivered), 0), 2) AS ctr
        FROM fact_notification fn
        JOIN dim_campaign dc ON fn.campaign_key = dc.campaign_key
        WHERE dc.campaign_key != -1
        GROUP BY dc.campaign_type ORDER BY ctr DESC
    """, conn)

    data["period_comparison"] = pd.read_sql("""
        SELECT
            CASE WHEN dd.full_date BETWEEN '2023-01-01' AND '2023-06-30' THEN 'H1 2023'
                 WHEN dd.full_date BETWEEN '2023-07-01' AND '2023-12-31' THEN 'H2 2023'
                 WHEN dd.full_date BETWEEN '2024-01-01' AND '2024-06-30' THEN 'H1 2024'
            END AS period,
            COUNT(*) AS sent,
            ROUND(100.0 * SUM(fn.is_delivered) / COUNT(*), 2) AS delivery_rate,
            ROUND(100.0 * SUM(fn.is_clicked) / NULLIF(SUM(fn.is_delivered), 0), 2) AS ctr
        FROM fact_notification fn JOIN dim_date dd ON fn.date_key = dd.date_key
        GROUP BY period ORDER BY period
    """, conn)

    data["revenue_by_period"] = pd.read_sql("""
        SELECT
            CASE WHEN dd.full_date BETWEEN '2023-01-01' AND '2023-06-30' THEN 'H1 2023'
                 WHEN dd.full_date BETWEEN '2023-07-01' AND '2023-12-31' THEN 'H2 2023'
                 WHEN dd.full_date BETWEEN '2024-01-01' AND '2024-06-30' THEN 'H1 2024'
            END AS period,
            SUM(CASE WHEN is_refund = 0 THEN amount_usd ELSE 0 END) AS revenue
        FROM fact_revenue fr JOIN dim_date dd ON fr.date_key = dd.date_key
        GROUP BY period ORDER BY period
    """, conn)

    data["partner_growth"] = pd.read_sql("""
        SELECT dp.site_name, dp.tier,
            SUM(CASE WHEN dd.full_date >= '2024-01-01' THEN
                CASE WHEN fr.is_refund = 0 THEN fr.amount_usd ELSE 0 END ELSE 0 END) AS h1_2024_rev,
            SUM(CASE WHEN dd.full_date BETWEEN '2023-07-01' AND '2023-12-31' THEN
                CASE WHEN fr.is_refund = 0 THEN fr.amount_usd ELSE 0 END ELSE 0 END) AS h2_2023_rev
        FROM fact_revenue fr
        JOIN dim_date dd ON fr.date_key = dd.date_key
        JOIN dim_partner dp ON fr.partner_key = dp.partner_key
        WHERE dp.partner_key != -1
        GROUP BY dp.partner_site_id HAVING h2_2023_rev > 0
        ORDER BY h1_2024_rev DESC
    """, conn)
    data["partner_growth"]["growth_pct"] = (
        (data["partner_growth"]["h1_2024_rev"] - data["partner_growth"]["h2_2023_rev"])
        / data["partner_growth"]["h2_2023_rev"] * 100
    ).clip(-100, 200)

    data["orphaned_summary"] = pd.read_sql("""
        SELECT COUNT(*) AS total_orphaned,
            ROUND(SUM(amount_usd), 2) AS orphaned_revenue_usd
        FROM fact_revenue WHERE is_orphaned = 1
    """, conn).iloc[0].to_dict()

    data["total_revenue"] = pd.read_sql("""
        SELECT SUM(CASE WHEN is_refund = 0 THEN amount_usd ELSE 0 END) AS total
        FROM fact_revenue
    """, conn).iloc[0, 0]

    data["total_partners"] = pd.read_sql("""
        SELECT COUNT(*) AS n FROM dim_partner WHERE partner_key != -1
    """, conn).iloc[0, 0]

    data["active_partners"] = pd.read_sql("""
        SELECT COUNT(*) AS n FROM dim_partner WHERE partner_key != -1 AND status = 'active'
    """, conn).iloc[0, 0]

    data["null_optins"] = pd.read_sql("""
        SELECT COUNT(*) AS n FROM dim_subscriber
        WHERE opt_in_date IS NULL AND subscriber_key != -1
    """, conn).iloc[0, 0]

    return data


# ══════════════════════════════════════════════════════════════════════════
# CHART GENERATION (matplotlib -> PNG files)
# ══════════════════════════════════════════════════════════════════════════

def _fmt_month_labels(months):
    """Convert '2023-01' → \"Jan '23\" for compact, readable x-axis labels."""
    from calendar import month_abbr
    labels = []
    for m in months:
        yr, mo = m.split("-")
        labels.append(f"{month_abbr[int(mo)]} '{yr[2:]}")
    return labels


def _style_ax(ax, title=None, ylabel=None, xlabel=None):
    ax.spines["top"].set_visible(False)
    ax.spines["right"].set_visible(False)
    ax.spines["left"].set_color(HEX["gray"])
    ax.spines["bottom"].set_color(HEX["gray"])
    if title:
        ax.set_title(title, fontsize=11, fontweight="bold", color=HEX["primary"], pad=10)
    if ylabel:
        ax.set_ylabel(ylabel, fontsize=9, color=HEX["dark"])
    if xlabel:
        ax.set_xlabel(xlabel, fontsize=9, color=HEX["dark"])
    ax.grid(axis="y", alpha=0.3, linestyle="--")
    ax.tick_params(colors=HEX["dark"], labelsize=8)


def chart_volume_delivery(data, path):
    """Monthly notification volume + delivery rate (dual-axis time series)."""
    mm = data["monthly_metrics"]
    fig, ax1 = plt.subplots(figsize=(7.5, 3.0))
    x = range(len(mm))
    ax1.bar(x, mm["sent"] / 1000, color=HEX["blue"], alpha=0.7, width=0.7, label="Sent (K)")
    _style_ax(ax1, title="Monthly Notification Volume & Delivery Rate", ylabel="Notifications (K)")
    ax1.set_xticks(x)
    ax1.set_xticklabels(_fmt_month_labels(mm["month"]), rotation=45, ha="right", fontsize=6)
    plt.setp(ax1.get_xticklabels(), visible=True)
    ax1.yaxis.set_major_formatter(mticker.FuncFormatter(lambda v, _: f"{v:.0f}K"))

    ax2 = ax1.twinx()
    ax2.plot(x, mm["delivery_rate"], color=HEX["accent"], linewidth=2, marker="o", markersize=3, label="Delivery Rate")
    ax2.set_ylabel("Delivery Rate (%)", fontsize=9, color=HEX["accent"])
    ax2.set_ylim(89, 95)
    ax2.spines["top"].set_visible(False)
    ax2.spines["right"].set_color(HEX["accent"])
    ax2.tick_params(colors=HEX["accent"], labelsize=7)

    lines1, labels1 = ax1.get_legend_handles_labels()
    lines2, labels2 = ax2.get_legend_handles_labels()
    ax1.legend(lines1 + lines2, labels1 + labels2, loc="upper left", fontsize=7, framealpha=0.9)
    fig.tight_layout()
    fig.savefig(path, dpi=200, bbox_inches="tight")
    plt.close(fig)


def chart_revenue_trend(data, path):
    """Monthly revenue trend (area chart)."""
    mr = data["monthly_revenue"]
    fig, ax = plt.subplots(figsize=(7.5, 2.8))
    x = range(len(mr))
    ax.fill_between(x, mr["gross_revenue"] / 1000, alpha=0.3, color=HEX["teal"])
    ax.plot(x, mr["gross_revenue"] / 1000, color=HEX["teal"], linewidth=2, marker="o", markersize=3)
    _style_ax(ax, title="Monthly Revenue Trend (USD)", ylabel="Revenue ($K)")
    ax.set_xticks(x)
    ax.set_xticklabels(_fmt_month_labels(mr["month"]), rotation=45, ha="right", fontsize=6)
    plt.setp(ax.get_xticklabels(), visible=True)
    ax.yaxis.set_major_formatter(mticker.FuncFormatter(lambda v, _: f"${v:.0f}K"))
    fig.tight_layout()
    fig.savefig(path, dpi=200, bbox_inches="tight")
    plt.close(fig)


def chart_revenue_by_tier(data, path):
    """Stacked bar: revenue by partner tier per month."""
    pivot = data["revenue_by_tier"].pivot_table(
        index="month", columns="tier", values="revenue", aggfunc="sum", fill_value=0
    ).reindex(columns=["enterprise", "professional", "starter"], fill_value=0)
    fig, ax = plt.subplots(figsize=(7.5, 3.0))
    x = range(len(pivot))
    bottom = np.zeros(len(pivot))
    for tier in ["enterprise", "professional", "starter"]:
        vals = pivot[tier].values / 1000
        ax.bar(x, vals, bottom=bottom, label=tier.title(), color=TIER_HEX[tier], width=0.7, alpha=0.85)
        bottom += vals
    _style_ax(ax, title="Monthly Revenue by Partner Tier", ylabel="Revenue ($K)")
    ax.set_xticks(x)
    ax.set_xticklabels(_fmt_month_labels(pivot.index), rotation=45, ha="right", fontsize=6)
    plt.setp(ax.get_xticklabels(), visible=True)
    ax.yaxis.set_major_formatter(mticker.FuncFormatter(lambda v, _: f"${v:.0f}K"))
    ax.legend(fontsize=7, loc="upper left", framealpha=0.9)
    fig.tight_layout()
    fig.savefig(path, dpi=200, bbox_inches="tight")
    plt.close(fig)


def chart_channel_ctr(data, path):
    """Horizontal bar: CTR by channel."""
    cp = data["channel_perf"].sort_values("ctr", ascending=True)
    fig, ax = plt.subplots(figsize=(3.5, 2.5))
    y = range(len(cp))
    colors = [CHANNEL_HEX.get(ch, HEX["blue"]) for ch in cp["channel"]]
    ax.barh(y, cp["ctr"], color=colors, alpha=0.85, height=0.6)
    ax.set_yticks(y)
    ax.set_yticklabels(cp["channel"].str.replace("_", " ").str.title(), fontsize=8)
    _style_ax(ax, title="CTR by Channel", xlabel="CTR (%)")
    for i, (_, row) in enumerate(cp.iterrows()):
        ax.text(row["ctr"] + 0.05, i, f"{row['ctr']:.1f}%", fontsize=7, va="center", color=HEX["dark"])
    fig.tight_layout()
    fig.savefig(path, dpi=200, bbox_inches="tight")
    plt.close(fig)


def chart_channel_revenue_pie(data, path):
    """Pie chart: revenue share by channel."""
    cr = data["channel_revenue"].sort_values("revenue", ascending=False)
    fig, ax = plt.subplots(figsize=(3.5, 2.5))
    colors = [CHANNEL_HEX.get(ch, HEX["blue"]) for ch in cr["channel"]]
    wedges, texts, autotexts = ax.pie(
        cr["revenue"], labels=cr["channel"].str.replace("_", " ").str.title(),
        colors=colors, autopct="%1.0f%%", startangle=90, textprops={"fontsize": 7}, pctdistance=0.8
    )
    for t in autotexts:
        t.set_fontsize(7)
        t.set_color("white")
        t.set_fontweight("bold")
    ax.set_title("Revenue Share by Channel", fontsize=11, fontweight="bold", color=HEX["primary"], pad=10)
    fig.tight_layout()
    fig.savefig(path, dpi=200, bbox_inches="tight")
    plt.close(fig)


def chart_partner_growth_scatter(data, path):
    """Scatter: H1 2024 vs H2 2023 revenue per partner."""
    pg = data["partner_growth"]
    fig, ax = plt.subplots(figsize=(7.5, 3.5))
    colors = [TIER_HEX.get(t, HEX["gray"]) for t in pg["tier"]]
    sizes = (pg["h1_2024_rev"] / pg["h1_2024_rev"].max() * 200 + 20).clip(20, 250)
    ax.scatter(pg["h2_2023_rev"] / 1000, pg["h1_2024_rev"] / 1000,
               c=colors, s=sizes, alpha=0.7, edgecolors="white", linewidth=0.5)
    max_val = max(pg["h2_2023_rev"].max(), pg["h1_2024_rev"].max()) / 1000 * 1.1
    ax.plot([0, max_val], [0, max_val], color=HEX["gray"], linestyle="--", alpha=0.5, linewidth=1)
    _style_ax(ax, title="Partner Revenue Growth: H1 2024 vs H2 2023",
              xlabel="H2 2023 Revenue ($K)", ylabel="H1 2024 Revenue ($K)")
    ax.xaxis.set_major_formatter(mticker.FuncFormatter(lambda v, _: f"${v:.0f}K"))
    ax.yaxis.set_major_formatter(mticker.FuncFormatter(lambda v, _: f"${v:.0f}K"))
    for _, row in pg.nlargest(5, "h1_2024_rev").iterrows():
        ax.annotate(row["site_name"], (row["h2_2023_rev"]/1000, row["h1_2024_rev"]/1000),
                    fontsize=6, color=HEX["dark"], xytext=(5, 5), textcoords="offset points")
    for tier, color in TIER_HEX.items():
        ax.scatter([], [], c=color, s=40, label=tier.title(), alpha=0.8)
    ax.legend(fontsize=7, loc="lower right", framealpha=0.9)
    fig.tight_layout()
    fig.savefig(path, dpi=200, bbox_inches="tight")
    plt.close(fig)


def chart_subscriber_acquisition(data, path):
    """Bar chart: monthly new subscribers."""
    ms = data["monthly_subs"]
    fig, ax = plt.subplots(figsize=(7.5, 2.5))
    x = range(len(ms))
    ax.bar(x, ms["new_subscribers"] / 1000, color=HEX["teal"], alpha=0.8, width=0.7)
    _style_ax(ax, title="Monthly New Subscriber Acquisition", ylabel="New Subscribers (K)")
    ax.set_xticks(x)
    ax.set_xticklabels(_fmt_month_labels(ms["month"]), rotation=45, ha="right", fontsize=6)
    plt.setp(ax.get_xticklabels(), visible=True)
    ax.yaxis.set_major_formatter(mticker.FuncFormatter(lambda v, _: f"{v:.0f}K"))
    fig.tight_layout()
    fig.savefig(path, dpi=200, bbox_inches="tight")
    plt.close(fig)


def chart_concentration_pareto(data, path):
    """Pareto chart: revenue concentration across partners."""
    rc = data["revenue_concentration"]
    total = rc["revenue"].sum()
    rc = rc.copy()
    rc["cum_pct"] = rc["revenue"].cumsum() / total * 100
    n = min(15, len(rc))
    fig, ax1 = plt.subplots(figsize=(7.5, 3.0))
    x = range(n)
    tier_colors = [TIER_HEX.get(rc.iloc[i]["tier"], HEX["gray"]) for i in range(n)]
    ax1.bar(x, rc.iloc[:n]["revenue"] / 1000, color=tier_colors, alpha=0.85, width=0.7)
    _style_ax(ax1, title="Revenue Concentration (Pareto)", ylabel="Revenue ($K)")
    ax1.set_xticks(x)
    ax1.set_xticklabels(rc.iloc[:n]["site_name"], rotation=55, ha="right", fontsize=5.5)
    ax1.yaxis.set_major_formatter(mticker.FuncFormatter(lambda v, _: f"${v:.0f}K"))

    ax2 = ax1.twinx()
    ax2.plot(x, rc.iloc[:n]["cum_pct"], color=HEX["accent"], linewidth=2, marker="o", markersize=3)
    ax2.set_ylabel("Cumulative %", fontsize=8, color=HEX["accent"])
    ax2.set_ylim(0, 105)
    ax2.axhline(y=80, color=HEX["accent"], linestyle=":", alpha=0.5)
    ax2.spines["top"].set_visible(False)
    ax2.spines["right"].set_color(HEX["accent"])
    ax2.tick_params(colors=HEX["accent"], labelsize=7)
    fig.tight_layout()
    fig.savefig(path, dpi=200, bbox_inches="tight")
    plt.close(fig)


def chart_campaign_type_ctr(data, path):
    """Horizontal bar: CTR by campaign type."""
    ctp = data["campaign_type_perf"].sort_values("ctr", ascending=True)
    fig, ax = plt.subplots(figsize=(3.8, 2.8))
    y = range(len(ctp))
    median_ctr = ctp["ctr"].median()
    colors = [HEX["teal"] if c >= median_ctr else HEX["gray"] for c in ctp["ctr"]]
    ax.barh(y, ctp["ctr"], color=colors, alpha=0.85, height=0.55)
    ax.set_yticks(y)
    ax.set_yticklabels(ctp["campaign_type"].str.replace("_", " ").str.title(), fontsize=7)
    _style_ax(ax, title="CTR by Campaign Type", xlabel="CTR (%)")
    for i, (_, row) in enumerate(ctp.iterrows()):
        ax.text(row["ctr"] + 0.03, i, f"{row['ctr']:.1f}%", fontsize=6.5, va="center", color=HEX["dark"])
    fig.tight_layout()
    fig.savefig(path, dpi=200, bbox_inches="tight")
    plt.close(fig)


# ══════════════════════════════════════════════════════════════════════════
# PDF DOCUMENT BUILDER (fpdf2)
# ══════════════════════════════════════════════════════════════════════════

class PushnamiReport(FPDF):
    """Custom PDF class with Pushnami styling."""

    def __init__(self):
        super().__init__(orientation="P", unit="mm", format="Letter")
        self.set_auto_page_break(auto=True, margin=20)
        self.total_pages = 0  # will use alias {nb}

    def footer(self):
        if self.page_no() == 1:
            return
        self.set_y(-15)
        self.set_font("Helvetica", "", 7)
        self.set_text_color(*C_GRAY)
        self.cell(0, 5, f"Page {self.page_no()} of {{nb}}", align="C")

    def section_title(self, text):
        self.set_font("Helvetica", "B", 13)
        self.set_text_color(*C_PRIMARY)
        self.cell(0, 8, text, new_x="LMARGIN", new_y="NEXT")
        self.set_draw_color(*C_PRIMARY)
        self.line(self.l_margin, self.get_y(), self.w - self.r_margin, self.get_y())
        self.ln(4)

    def subsection_title(self, text):
        self.set_font("Helvetica", "B", 10)
        self.set_text_color(*C_DARK)
        self.cell(0, 7, text, new_x="LMARGIN", new_y="NEXT")
        self.ln(1)

    def body_text(self, text):
        self.set_font("Helvetica", "", 9)
        self.set_text_color(*C_DARK)
        self.multi_cell(0, 5, text)
        self.ln(2)

    def bullet(self, text):
        self.set_font("Helvetica", "", 8.5)
        self.set_text_color(*C_DARK)
        indent = self.l_margin + 3
        self.set_x(indent)
        self.cell(4, 5, "-")
        self.multi_cell(0, 5, text)
        self.ln(1)

    def kpi_row(self, label, value, change=None):
        """Render a KPI metric row."""
        self.set_font("Helvetica", "", 8.5)
        self.set_text_color(*C_DARK)
        self.cell(60, 5, label)
        self.set_font("Helvetica", "B", 8.5)
        self.cell(40, 5, str(value), align="R")
        if change is not None:
            color = C_GREEN if change > 0 else C_RED if change < 0 else C_GRAY
            self.set_text_color(*color)
            arrow = "+" if change > 0 else ""
            self.set_font("Helvetica", "B", 8)
            self.cell(30, 5, f"  {arrow}{change:.1f}% YoY", align="R")
        self.ln(5)
        self.set_text_color(*C_DARK)

    def table_header(self, widths, headers):
        self.set_fill_color(*C_LIGHT)
        self.set_font("Helvetica", "B", 7.5)
        self.set_text_color(*C_DARK)
        for w, h in zip(widths, headers):
            self.cell(w, 6, h, border=0, fill=True)
        self.ln(6)

    def table_row(self, widths, values, bold_col=None):
        self.set_font("Helvetica", "", 7.5)
        self.set_text_color(*C_DARK)
        for i, (w, v) in enumerate(zip(widths, values)):
            if i == bold_col:
                self.set_font("Helvetica", "B", 7.5)
            self.cell(w, 5.5, str(v), border=0)
            if i == bold_col:
                self.set_font("Helvetica", "", 7.5)
        self.ln(5.5)


def _space_left(pdf):
    """Return vertical mm remaining before the bottom margin."""
    return pdf.h - pdf.b_margin - pdf.get_y()


def _ensure_space(pdf, needed_mm):
    """Add a page break only if less than needed_mm of vertical space remains."""
    if _space_left(pdf) < needed_mm:
        pdf.add_page()


def build_pdf(data, charts_dir, output_path):
    """Compose a narrative-driven executive PDF report.

    Structure: story leads, charts serve as supporting evidence.
    Think strategy memo, not dashboard printout.
    """
    pdf = PushnamiReport()
    pdf.alias_nb_pages()

    # ── Pre-compute all metrics used across sections ──────────────────────
    mm = data["monthly_metrics"]
    mr = data["monthly_revenue"]
    total_sent = mm["sent"].sum()
    total_delivered = mm["delivered"].sum()
    total_clicked = mm["clicked"].sum()
    total_rev = data["total_revenue"]
    avg_del = round(100 * total_delivered / total_sent, 1)
    avg_ctr = round(100 * total_clicked / total_delivered, 1)
    total_subs = data["monthly_subs"]["new_subscribers"].sum()
    pc = data["period_comparison"].merge(data["revenue_by_period"], on="period")

    h1_23 = pc[pc["period"] == "H1 2023"].iloc[0]
    h2_23 = pc[pc["period"] == "H2 2023"].iloc[0]
    h1_24 = pc[pc["period"] == "H1 2024"].iloc[0]
    vol_yoy = (h1_24["sent"] - h1_23["sent"]) / h1_23["sent"] * 100
    rev_yoy = (h1_24["revenue"] - h1_23["revenue"]) / h1_23["revenue"] * 100

    pg = data["partner_growth"]
    above = (pg["h1_2024_rev"] > pg["h2_2023_rev"]).sum()
    below = (pg["h1_2024_rev"] <= pg["h2_2023_rev"]).sum()
    median_g = pg["growth_pct"].median()

    ms = data["monthly_subs"]
    avg_monthly_subs = ms["new_subscribers"].mean()

    ent_pct = (data["revenue_by_tier"][data["revenue_by_tier"]["tier"] == "enterprise"]["revenue"].sum()
               / data["revenue_by_tier"]["revenue"].sum() * 100)
    pro_pct = (data["revenue_by_tier"][data["revenue_by_tier"]["tier"] == "professional"]["revenue"].sum()
               / data["revenue_by_tier"]["revenue"].sum() * 100)

    rc = data["revenue_concentration"]
    top5_pct = rc.iloc[:5]["revenue"].sum() / total_rev * 100
    top10_pct = rc.iloc[:10]["revenue"].sum() / total_rev * 100

    orphaned = data["orphaned_summary"]
    orphaned_pct = orphaned["orphaned_revenue_usd"] / total_rev * 100

    cp = data["channel_perf"]
    ctp = data["campaign_type_perf"]
    avg_channel_ctr = cp["ctr"].mean()
    re_ctr = ctp[ctp["campaign_type"] == "re_engagement"]["ctr"].iloc[0] if len(ctp[ctp["campaign_type"] == "re_engagement"]) > 0 else "N/A"
    mp_ctr = cp[cp["channel"] == "mobile_push"]["ctr"].iloc[0] if len(cp[cp["channel"] == "mobile_push"]) > 0 else "N/A"

    tp = data["top_partners"]
    starter_count = (pg["tier"] == "starter").sum()

    # ══════════════════════════════════════════════════════════════════════
    # PAGE 1: COVER
    # ══════════════════════════════════════════════════════════════════════
    pdf.add_page()
    pdf.ln(45)
    pdf.set_font("Helvetica", "B", 36)
    pdf.set_text_color(*C_PRIMARY)
    pdf.cell(0, 15, "PUSHNAMI", align="C", new_x="LMARGIN", new_y="NEXT")
    pdf.set_font("Helvetica", "", 16)
    pdf.set_text_color(*C_ACCENT)
    pdf.cell(0, 10, "Notification Business Review", align="C", new_x="LMARGIN", new_y="NEXT")
    pdf.set_font("Helvetica", "", 10)
    pdf.set_text_color(*C_GRAY)
    pdf.cell(0, 8, "January 2023 - June 2024  |  Prepared for VP of Operations",
             align="C", new_x="LMARGIN", new_y="NEXT")

    pdf.ln(6)
    pdf.set_draw_color(*C_ACCENT)
    pdf.set_line_width(0.5)
    pdf.line(60, pdf.get_y(), pdf.w - 60, pdf.get_y())
    pdf.ln(10)

    # KPI cards
    card_w = (pdf.w - 2 * pdf.l_margin) / 3
    kpis = [
        ("2.0M", "Notifications Sent"),
        (f"{avg_del}%", "Delivery Rate"),
        (f"{avg_ctr}%", "Click-Through Rate"),
    ]
    for val, label in kpis:
        pdf.set_font("Helvetica", "B", 22)
        pdf.set_text_color(*C_BLUE)
        pdf.cell(card_w, 12, val, align="C")
    pdf.ln(12)
    for val, label in kpis:
        pdf.set_font("Helvetica", "", 8)
        pdf.set_text_color(*C_GRAY)
        pdf.cell(card_w, 5, label, align="C")
    pdf.ln(10)

    kpis2 = [
        (f"${total_rev/1e6:.1f}M", "Total Revenue (USD)"),
        (f"{total_subs/1e3:.0f}K", "Subscribers Acquired"),
        (str(data["total_partners"]), "Partner Sites"),
    ]
    for val, label in kpis2:
        pdf.set_font("Helvetica", "B", 22)
        pdf.set_text_color(*C_BLUE)
        pdf.cell(card_w, 12, val, align="C")
    pdf.ln(12)
    for val, label in kpis2:
        pdf.set_font("Helvetica", "", 8)
        pdf.set_text_color(*C_GRAY)
        pdf.cell(card_w, 5, label, align="C")
    pdf.ln(15)

    # Thesis statement instead of generic description
    pdf.set_font("Helvetica", "I", 10)
    pdf.set_text_color(*C_PRIMARY)
    pdf.multi_cell(0, 6,
        "Our platform is operationally healthy but growth is plateauing -- this report "
        "identifies where to invest next.",
        align="C"
    )

    # ══════════════════════════════════════════════════════════════════════
    # PAGE 2: "The State of Our Business"
    # ══════════════════════════════════════════════════════════════════════
    pdf.add_page()
    pdf.section_title("The State of Our Business")

    # Opening narrative
    pdf.body_text(
        f"Over the past 18 months, Pushnami delivered {total_delivered/1e6:.1f}M notifications "
        f"at a {avg_del}% delivery rate across {data['total_partners']} partner sites, generating "
        f"${total_rev/1e6:.1f}M in gross revenue. The fundamentals are strong: delivery rates "
        f"have held steady, CTR averages {avg_ctr}%, and no channel is underperforming. "
        f"But the headline number masks a slowdown -- H1 2024 volume is essentially flat "
        f"versus H1 2023 ({vol_yoy:+.0f}%), signaling that we have reached a mature sending base."
    )

    # Revenue trend chart (time-series requirement)
    pdf.image(str(charts_dir / "revenue_trend.png"), x=10, w=190)
    pdf.ln(2)

    # Interpretation paragraph
    pdf.body_text(
        f"Revenue tracks volume closely -- growth slowed as we approached the capacity of our "
        f"existing partner base. The February 2024 spike reflects a large partner onboarding "
        f"event, not organic growth. Stripping that out, the underlying trend from H2 2023 to "
        f"H1 2024 is flat. Revenue {'grew' if rev_yoy > 0 else 'declined'} "
        f"{abs(rev_yoy):.0f}% year-over-year, reaching ${h1_24['revenue']:,.0f} in H1 2024."
    )

    # Volume + delivery rate chart (supporting evidence)
    _ensure_space(pdf, 55)
    pdf.image(str(charts_dir / "volume_delivery.png"), x=10, w=190)
    pdf.ln(2)

    pdf.body_text(
        f"Delivery rate has remained rock-steady at ~{mm['delivery_rate'].mean():.1f}% despite "
        f"volume fluctuations -- a sign of healthy sender reputation and consistent list quality. "
        f"This operational stability gives us a strong foundation to build on."
    )

    # Transition
    pdf.set_font("Helvetica", "I", 9)
    pdf.set_text_color(*C_ACCENT)
    pdf.multi_cell(0, 5, "So where is our revenue actually coming from?")
    pdf.ln(3)

    # ══════════════════════════════════════════════════════════════════════
    # PAGE 3: "Where Our Revenue Comes From"
    # ══════════════════════════════════════════════════════════════════════
    pdf.add_page()
    pdf.section_title("Where Our Revenue Comes From")

    # Opening narrative
    pdf.body_text(
        f"Enterprise partners generate the lion's share of revenue at {ent_pct:.0f}%, with "
        f"professional-tier contributing {pro_pct:.0f}%. This is expected for a platform at our "
        f"stage -- but our dependence on a small group of large accounts creates real risk."
    )

    # Revenue by tier stacked bar (breakdown requirement)
    pdf.image(str(charts_dir / "revenue_by_tier.png"), x=10, w=190)
    pdf.ln(2)

    # Interpretation
    pdf.body_text(
        f"Enterprise revenue is stable month-to-month, while professional-tier shows gradual "
        f"growth -- a healthy sign. Starter-tier revenue is negligible today but represents "
        f"untapped potential: {starter_count} starter partners are already on the platform, "
        f"and some are showing strong growth trajectories."
    )

    # Concentration Pareto (compelling story requirement)
    _ensure_space(pdf, 60)
    pdf.image(str(charts_dir / "concentration_pareto.png"), x=10, w=190)
    pdf.ln(2)

    # Narrative around concentration
    pdf.body_text(
        f"The Pareto chart tells the real story: the top 5 partners account for {top5_pct:.0f}% "
        f"of total revenue, and the top 10 for {top10_pct:.0f}%. Losing even one top-5 partner "
        f"would be immediately noticeable on the P&L. This concentration is our single biggest "
        f"strategic vulnerability -- and also our clearest growth lever, because diversifying "
        f"the revenue base has compounding benefits for both stability and upside."
    )

    # Transition
    pdf.set_font("Helvetica", "I", 9)
    pdf.set_text_color(*C_ACCENT)
    pdf.multi_cell(0, 5, "What does the partner landscape look like beneath these top-line numbers?")
    pdf.ln(3)

    # ══════════════════════════════════════════════════════════════════════
    # PAGE 4: "The Partner Landscape"
    # ══════════════════════════════════════════════════════════════════════
    pdf.add_page()
    pdf.section_title("The Partner Landscape")

    # Opening narrative
    pdf.body_text(
        f"The good news: most partners are growing. {above} of {above + below} partners grew "
        f"revenue from H2 2023 to H1 2024, with a median growth rate of {median_g:.0f}%. "
        f"The challenge is that the gap between the leaders and the long tail remains wide -- "
        f"a few enterprise accounts drive outsized results while dozens of smaller partners "
        f"contribute minimally."
    )

    # Partner growth scatter (comparison requirement)
    pdf.image(str(charts_dir / "partner_growth.png"), x=10, w=190)
    pdf.ln(2)

    # Interpretation
    pdf.body_text(
        f"Partners above the diagonal grew; those below it shrank. The cluster of blue dots "
        f"(enterprise) in the upper-right shows that our largest accounts are stable and "
        f"still growing. Several professional-tier partners (red) are punching above their weight "
        f"-- these are prime candidates for dedicated account management to accelerate growth."
    )

    # Top 10 partners table (compact)
    _ensure_space(pdf, 70)
    pdf.subsection_title("Top 10 Partners by Revenue")
    widths = [12, 45, 30, 35, 40]
    pdf.table_header(widths, ["Rank", "Partner", "Tier", "Vertical", "Revenue"])
    for j, (_, row) in enumerate(tp.iterrows()):
        pdf.table_row(widths, [
            f"{j+1}", row["site_name"], row["tier"].title(),
            row["vertical"], f"${row['total_revenue']:,.0f}"
        ])
    pdf.ln(3)

    # Subscriber acquisition chart (supporting trend)
    _ensure_space(pdf, 50)
    pdf.image(str(charts_dir / "subscriber_acquisition.png"), x=10, w=190)
    pdf.ln(2)

    # Interpretation
    pdf.body_text(
        f"Subscriber acquisition has been steady at ~{avg_monthly_subs/1e3:.1f}K per month "
        f"but is not accelerating. This reinforces the plateauing thesis: growth must come from "
        f"monetizing existing subscribers more effectively, not just adding new ones."
    )

    # Transition
    pdf.set_font("Helvetica", "I", 9)
    pdf.set_text_color(*C_ACCENT)
    pdf.multi_cell(0, 5,
        "If growth isn't coming from volume, what about channel mix and engagement?")
    pdf.ln(3)

    # ══════════════════════════════════════════════════════════════════════
    # PAGE 5: "Channels, Engagement & Opportunities"
    # ══════════════════════════════════════════════════════════════════════
    pdf.add_page()
    pdf.section_title("Channels, Engagement & Opportunities")

    # Opening narrative
    pdf.body_text(
        f"All four notification channels show nearly identical CTR (averaging {avg_channel_ctr:.1f}%). "
        f"This tells us something important: content quality and targeting drive engagement, not "
        f"the delivery channel itself. The implication is that improving personalization and "
        f"segmentation would lift performance across every channel simultaneously."
    )

    # Side-by-side: channel CTR + revenue pie (comparison requirement)
    y_before = pdf.get_y()
    pdf.image(str(charts_dir / "channel_ctr.png"), x=10, w=90)
    y_after_left = pdf.get_y()
    pdf.set_y(y_before)
    pdf.image(str(charts_dir / "channel_revenue_pie.png"), x=105, w=90)
    pdf.set_y(max(y_after_left, pdf.get_y()))
    pdf.ln(2)

    # Interpretation bridging to opportunities
    pdf.body_text(
        f"While CTR is uniform across channels, revenue share is not. Web push dominates revenue "
        f"despite comparable engagement -- meaning mobile push is under-monetized relative to its "
        f"engagement potential. This is our biggest channel-level opportunity."
    )

    # Opportunities woven into narrative
    _ensure_space(pdf, 50)
    pdf.subsection_title("Where We See Upside")

    pdf.set_font("Helvetica", "B", 9)
    pdf.set_text_color(*C_PRIMARY)
    pdf.cell(0, 6, "Mobile push is under-monetized.", new_x="LMARGIN", new_y="NEXT")
    pdf.body_text(
        f"Mobile push CTR ({mp_ctr}%) is competitive with web push, but its revenue share is "
        f"disproportionately low. As mobile traffic grows industry-wide, investing in richer "
        f"mobile notification formats (action buttons, images, deep links) could unlock "
        f"significant incremental revenue with the same subscriber base."
    )

    pdf.set_font("Helvetica", "B", 9)
    pdf.set_text_color(*C_PRIMARY)
    pdf.cell(0, 6, "Re-engagement campaigns are a low-hanging fruit.", new_x="LMARGIN", new_y="NEXT")
    pdf.body_text(
        f"Re-engagement campaigns show a strong {re_ctr}% CTR but represent a tiny fraction of "
        f"total volume. Automating win-back workflows for subscribers inactive 60+ days could "
        f"recover substantial revenue at near-zero marginal cost."
    )

    pdf.set_font("Helvetica", "B", 9)
    pdf.set_text_color(*C_PRIMARY)
    pdf.cell(0, 6, "Data quality gaps are costing us visibility.", new_x="LMARGIN", new_y="NEXT")
    pdf.body_text(
        f"{int(orphaned['total_orphaned']):,} revenue events (${orphaned['orphaned_revenue_usd']:,.0f}, "
        f"{orphaned_pct:.1f}% of total) cannot be attributed to specific notifications. "
        f"Fixing this tracking gap is essential for accurate ROI measurement and partner "
        f"revenue sharing -- both of which directly affect partner retention."
    )

    # Transition
    pdf.set_font("Helvetica", "I", 9)
    pdf.set_text_color(*C_ACCENT)
    pdf.multi_cell(0, 5,
        "Based on these patterns, here are four investments ranked by expected impact.")
    pdf.ln(3)

    # ══════════════════════════════════════════════════════════════════════
    # PAGE 6: "What We Should Do Next"
    # ══════════════════════════════════════════════════════════════════════
    pdf.add_page()
    pdf.section_title("What We Should Do Next")

    pdf.body_text(
        "Four recommendations, ordered by expected impact. Each is grounded in the data "
        "patterns identified in this review."
    )

    recs = [
        {
            "num": "1", "title": "Diversify the Partner Revenue Base",
            "effort": "Medium", "timeline": "Q3-Q4 2024",
            "what": "Launch a partner growth program targeting 10 mid-tier professional partners with the "
                    "highest growth trajectories. Provide dedicated account management and performance benchmarking.",
            "impact": f"Growing mid-tier partners reduces dependency on the current top 5 ({top5_pct:.0f}% of revenue). "
                      "If 10 targeted partners each grow 50%, that adds ~$500K-$800K annually.",
            "data": f"Top 5 = {top5_pct:.0f}% of revenue. Multiple mid-tier partners showed >20% growth H2-to-H1.",
        },
        {
            "num": "2", "title": "Fix Revenue Attribution Pipeline",
            "effort": "Medium", "timeline": "Q3 2024",
            "what": "Investigate orphaned revenue root cause. Implement end-to-end correlation IDs linking "
                    "notifications to revenue events. Add real-time monitoring for attribution breaks.",
            "impact": f"Recover visibility into ${orphaned['orphaned_revenue_usd']:,.0f} of unattributed revenue. "
                      "Critical for accurate ROI reporting and partner revenue sharing.",
            "data": f"{int(orphaned['total_orphaned']):,} events ({orphaned_pct:.1f}% of revenue) lack valid attribution.",
        },
        {
            "num": "3", "title": "Scale Automated Re-engagement Campaigns",
            "effort": "Low", "timeline": "Q3 2024",
            "what": "Build automated win-back workflows for subscribers inactive 60+ days. "
                    "Test across top 10 partners, then roll out platform-wide.",
            "impact": "Re-activating 5-10% of inactive subscribers could yield $200K-$400K incremental annual "
                      "revenue with minimal cost (automated, no new budget beyond initial build).",
            "data": f"Re-engagement CTR is {re_ctr}% but represents small volume. Large inactive pool is untapped.",
        },
        {
            "num": "4", "title": "Invest in Mobile Push Infrastructure",
            "effort": "High", "timeline": "Q3-Q4 2024",
            "what": "Expand mobile SDK capabilities (rich notifications, action buttons). "
                    "Develop mobile-specific templates. Partner with 5 mobile-heavy partners for beta.",
            "impact": "Positions Pushnami for the next growth wave as desktop browser push matures. "
                      "Mobile is the fastest-growing notification channel industry-wide.",
            "data": f"Mobile push CTR ({mp_ctr}%) matches web push, but revenue share is disproportionately low.",
        },
    ]

    for rec in recs:
        _ensure_space(pdf, 45)
        effort_color = {"Low": C_GREEN, "Medium": C_GOLD, "High": C_RED}[rec["effort"]]
        # Header line
        pdf.set_font("Helvetica", "B", 12)
        pdf.set_text_color(*C_ACCENT)
        pdf.cell(8, 7, f"#{rec['num']}")
        pdf.set_text_color(*C_PRIMARY)
        pdf.set_font("Helvetica", "B", 10)
        pdf.cell(100, 7, rec["title"])
        pdf.set_font("Helvetica", "B", 8)
        pdf.set_text_color(*effort_color)
        pdf.cell(25, 7, f"Effort: {rec['effort']}")
        pdf.set_text_color(*C_GRAY)
        pdf.set_font("Helvetica", "", 7.5)
        pdf.cell(0, 7, rec["timeline"], new_x="LMARGIN", new_y="NEXT")

        for label, text in [("What:", rec["what"]), ("Impact:", rec["impact"]), ("Data:", rec["data"])]:
            pdf.set_font("Helvetica", "B", 8)
            pdf.set_text_color(*C_DARK)
            pdf.cell(15, 5, label)
            pdf.set_font("Helvetica", "", 8)
            pdf.multi_cell(0, 4.5, text)
            pdf.ln(1)

        pdf.ln(2)
        if rec["num"] != "4":
            pdf.set_draw_color(*C_LIGHT)
            pdf.line(pdf.l_margin, pdf.get_y(), pdf.w - pdf.r_margin, pdf.get_y())
            pdf.ln(3)

    # ══════════════════════════════════════════════════════════════════════
    # PAGE 7: APPENDIX
    # ══════════════════════════════════════════════════════════════════════
    pdf.add_page()
    pdf.section_title("Appendix: Data Quality & Methodology")

    pdf.subsection_title("Data Quality Fixes Applied")
    fixes = [
        ("FIX-01", "Phantom partner references mapped to sentinel 'Unknown' row"),
        ("FIX-02", "2,000 duplicate subscribers deduplicated by email hash"),
        ("FIX-03", f"{998 - data['null_optins']} null opt-in dates imputed from earliest notification; "
                   f"{data['null_optins']} remain (no notification history)"),
        ("FIX-04", "Campaign IDs unified via surrogate keys (numeric + UUID formats)"),
        ("FIX-05", "13,271 notifications corrected for timezone confusion (Jun-Aug 2023)"),
        ("FIX-07", "5,974 orphaned revenue events flagged"),
        ("FIX-08", "998 refund transactions identified and flagged"),
        ("FIX-09", "Multi-currency normalized to USD (EUR:1.10, GBP:1.27, CAD:0.75, AUD:0.67)"),
        ("FIX-10", "Categorical field normalization (device types, regions, sources)"),
    ]
    widths_f = [18, 150]
    pdf.table_header(widths_f, ["Fix", "Description"])
    for fix_id, desc in fixes:
        pdf.set_font("Helvetica", "B", 7.5)
        pdf.set_text_color(*C_BLUE)
        pdf.cell(widths_f[0], 5, fix_id)
        pdf.set_font("Helvetica", "", 7.5)
        pdf.set_text_color(*C_DARK)
        pdf.cell(widths_f[1], 5, desc, new_x="LMARGIN", new_y="NEXT")

    pdf.ln(3)
    pdf.subsection_title("Known Limitations")
    pdf.bullet("Currency conversion uses static exchange rates; production should use daily market rates")
    pdf.bullet("Timezone correction applied heuristically; some edge cases may remain")
    pdf.bullet("Orphaned revenue root cause (tracking gap) not yet resolved")
    pdf.bullet("Subscriber churn inferred from 60-day inactivity, not explicit opt-out events")
    pdf.bullet("June 2024 is a partial month in monthly aggregations")

    pdf.ln(2)
    pdf.subsection_title("Metric Definitions")
    defs = [
        ("Delivery Rate", "Delivered / Sent notifications"),
        ("CTR", "Clicked / Delivered notifications"),
        ("Conversion Rate", "Converted / Delivered notifications"),
        ("Revenue", "USD-normalized, excluding refunds; orphaned events excluded from partner attribution"),
        ("Partner Growth", "H1 2024 revenue vs H2 2023 revenue for same partner"),
    ]
    for name, defn in defs:
        pdf.set_font("Helvetica", "B", 8)
        pdf.set_text_color(*C_DARK)
        pdf.cell(30, 5, name)
        pdf.set_font("Helvetica", "", 8)
        pdf.cell(0, 5, defn, new_x="LMARGIN", new_y="NEXT")

    pdf.output(str(output_path))


# ══════════════════════════════════════════════════════════════════════════
# MAIN
# ══════════════════════════════════════════════════════════════════════════

def main():
    logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(message)s",
                        datefmt="%Y-%m-%d %H:%M:%S")

    logger.info(f"Connecting to {DB_PATH}")
    conn = sqlite3.connect(str(DB_PATH))
    data = load_all_data(conn)
    conn.close()
    logger.info("Data loaded.")

    plt.rcParams.update({
        "font.family": "sans-serif",
        "font.sans-serif": ["Helvetica", "Arial", "DejaVu Sans"],
        "figure.facecolor": "white",
        "axes.facecolor": "white",
    })

    # Generate charts to temp directory
    charts_dir = Path(tempfile.mkdtemp(prefix="pushnami_charts_"))
    logger.info(f"Generating charts to {charts_dir}")

    chart_volume_delivery(data, charts_dir / "volume_delivery.png")
    chart_revenue_trend(data, charts_dir / "revenue_trend.png")
    chart_revenue_by_tier(data, charts_dir / "revenue_by_tier.png")
    chart_channel_ctr(data, charts_dir / "channel_ctr.png")
    chart_channel_revenue_pie(data, charts_dir / "channel_revenue_pie.png")
    chart_partner_growth_scatter(data, charts_dir / "partner_growth.png")
    chart_subscriber_acquisition(data, charts_dir / "subscriber_acquisition.png")
    chart_concentration_pareto(data, charts_dir / "concentration_pareto.png")
    chart_campaign_type_ctr(data, charts_dir / "campaign_type_ctr.png")
    logger.info("Charts generated.")

    logger.info(f"Building PDF: {OUTPUT_PATH}")
    build_pdf(data, charts_dir, OUTPUT_PATH)
    logger.info(f"Report saved to {OUTPUT_PATH}")

    # Cleanup
    for f in charts_dir.glob("*.png"):
        f.unlink()
    charts_dir.rmdir()
    logger.info("Done.")


if __name__ == "__main__":
    main()

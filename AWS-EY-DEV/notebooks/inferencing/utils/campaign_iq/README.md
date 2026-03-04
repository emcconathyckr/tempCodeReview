# campaign_iq

**Campaign effectiveness analytics for Snowflake data, with interactive Streamlit visuals and Prophet-based counterfactuals.**

`campaign_iq` helps growth, CRM, and analytics teams evaluate promotions using a consistent before/during/after framework, ROI calculations, frequency segmentation, and optional time-series forecasting to estimate baselines.

---

## Key Features

- **Before/During/After analysis** of visits, sales (gross & net), discounts, and average ticket, with deltas vs. the *Before* period.
- **ROI metrics** computed primarily on **NET_SALES** plus breakdowns and metric cards for executive-friendly summaries.
- **Prophet forecasting** to build counterfactual baselines (sales & visits), confidence intervals, and impact/consistency diagnostics.
- **User frequency segmentation** (0, 1–3, 4–6, 7–12, 12+ visits over prior 6 months) with offered/redeemed counts and redemption rates.
- **Interactive Streamlit charts** (before/during/after trends; Prophet forecast with CIs) and one-click CSV exports.
- **Data hygiene & performance**: anomaly interpolation, continuous daily series generation, large user-list handling, and future end-date guardrails.

---

## Package Structure

```
campaign_iq/
├─ primary_utils.py
├─ forecast_utils.py
├─ visual_utils.py
├─ data_processing_utils.py
├─ helper_utils.py
└─ data_query_utils.py
```

- **primary_utils.py** – Top-level workflows for promotion analysis, Prophet analysis, recent-campaign retrieval, cluster user fetches, and a metrics-only batch interface.
- **forecast_utils.py** – Prophet training & inference helper that forecasts from promo start through an extra comparison window; clips negatives and adapts seasonality.
- **visual_utils.py** – Matplotlib plotting for before/during/after series and Prophet (actuals + forecast + CI) visuals.
- **data_processing_utils.py** – Time-based segmentation, anomaly interpolation, comparison-days logic, and period day counts.
- **helper_utils.py** – Metric aggregation, delta math, formatting/styling, tickets, and period summaries.
- **data_query_utils.py** – Snowflake SQL builders (counts, duration, full campaign joins, recent campaigns, user frequency breakdown) and safe campaign name retrieval.

---

## Data Sources & Assumptions

The package expects access to Snowflake tables (schemas can be adjusted in your environment):

- `EY.DIM.CAMPAIGN` – Campaign metadata (name, start/end dates, strategy).
- `EY.REPORTING.OFFER_REDEMPTION` – Offer targeting & redemption context, including Punchh user IDs.
- `EY.FACT.SALES_ORDER_EXTENDED` – Daily sales and discounts by user for visit & revenue metrics.
- `EY.ADMIN."10_2_clusters"` – Cluster membership for user cohort analysis.

> Queries are constructed dynamically and assume a Snowflake-compatible `Session` with `.sql(...).collect()`/`.to_pandas()` semantics. Sanitize inputs if any parameters come from end-users.

---

## Installation & Prerequisites

- Libraries used: `pandas`, `numpy`, `matplotlib`, `streamlit`, `prophet`, `scipy`, and `snowflake.snowpark`.

> Prophet is used only if you call Prophet workflows; otherwise the classic analysis runs without it.

---

## Quick Start

### 1) Establish a Snowflake session

```python
from snowflake.snowpark import Session
session = Session.builder.configs({...}).create()
```

### 2) Analyze one or more campaigns interactively

```python
import streamlit as st
from campaign_iq.primary_utils import analyze_campaigns

results = analyze_campaigns(
    session=session,
    campaign_ids=["12345", "67890"],
    sales_metric="GROSS_SALES",      # or "NET_SALES"
    show_basic_plots=True,
    predict_plots=True,
    comparison_time_period=None      # defaults to promo duration
)
```

This runs the before/during/after summary, then (if enough pre-promo history exists) a Prophet forecast with ROI vs. the counterfactual baseline, showing Streamlit charts and metric cards.

### 3) Produce a metrics dataframe (no visuals)

```python
from campaign_iq.primary_utils import get_campaign_metrics_dataframe

df_metrics = get_campaign_metrics_dataframe(
    session=session,
    campaign_ids=["12345", "67890"],
    include_user_breakdown=True
)
df_metrics.to_csv("campaign_metrics.csv", index=False)
```

This returns one row per campaign with period metrics, deltas vs. *Before*, ROI (net-sales based when discounts available), and optional user frequency segmentation columns.

---

## Core Workflows

### `analyze_promo_from_query(...)`

- Inputs an **aggregated daily dataframe** (already grouped by day) for a single campaign, derives before/during/after segments, computes per-day metrics and deltas vs. *Before*, and (optionally) renders Streamlit plots & tables.
- Performs ROI calculations using **NET_SALES** and promotion discount totals when present.

### `analyze_campaigns(...)`

- End-to-end campaign analysis: loads Snowflake data, aggregates by day, interpolates known anomaly dates, runs the **before/during/after** view, then performs **Prophet** forecasting (if sufficient *pre* history) to quantify incremental sales/visits and ROI vs. baseline with confidence diagnostics.

### `get_campaign_metrics_dataframe(...)`

- Batch, **non-visual** extraction that returns a single dataframe covering campaign info, period metrics, deltas, ROI, and optional **user frequency breakdown** columns (offered, redeemed, redemption rate per bucket).

### `get_recent_campaigns(...)`

- Finds recent qualifying campaigns (min users, sane durations, excludes birthday/daily-appy, ended ≥7 days ago). Optional date windows—by *ended before*, *started after*, or *active within* a period.

### `get_cluster_users(...)`

- Returns Punchh User IDs for a given cluster from `EY.ADMIN."10_2_clusters"`.

---

## Visualization

- **Before/During/After charts**: show actuals across segments (visits, sales, or average ticket), shaded promo window, and optional baseline handling when *Before* data is sparse.
- **Prophet visualization**: overlays actuals with forecasted `yhat` and confidence bands from promo start forward.

---

## Forecasting (Prophet)

- Trains on **pre-promo** observations (`df['ds'] < promo_start`) with conservative changepoints and additive seasonality; adds monthly seasonality when there are >60 training days; yearly seasonality if >365 training days.
- Forecast horizon spans the promo window **plus** an extra comparison period; negative predictions are clipped to zero.
- Returns a dataframe with `ds`, `yhat`, `yhat_lower`, `yhat_upper` for downstream ROI and lift calculations.

---

## Data Processing & Quality

- **Segmentation** into before/during/after windows from campaign start/end.
- **Comparison window** defaults to max(promo duration, 30) unless overridden.
- **Anomaly smoothing** via interpolation from surrounding days (e.g., known FBD anomalies).
- **Continuous daily series** creation prior to forecasting.

---

## Configuration Tips

- **Sales metric choice**: Most visuals default to **GROSS_SALES**; however, ROI uses **NET_SALES** where discount leakage matters. Choose `sales_metric="NET_SALES"` to align visuals with ROI logic when desired.
- **Comparison windows**: Pass `comparison_time_period` to align *Before*/*After* windows across campaigns with different durations. Defaults to the campaign duration (min 30 if duration < 30).
- **Known anomaly dates**: Provide a list of anomaly dates per brand/data source to smooth spikes.

---

## Example: Recent Campaigns → Batch Metrics

```python
from campaign_iq.primary_utils import get_recent_campaigns, get_campaign_metrics_dataframe

recent_ids = get_recent_campaigns(session, num=10, min_offers=100_000)
metrics_df = get_campaign_metrics_dataframe(session, recent_ids, include_user_breakdown=True)
print(metrics_df.head(3))
```

This pipeline fetches recent qualifying campaigns and produces a sortable dataframe (e.g., by `roi_ratio`) for portfolio-level ranking.

---

## Troubleshooting

- **“Prophet Analysis Skipped”** — Not enough pre-promo history (`min_training_days`); either reduce the threshold or pick campaigns with more history.
- **Empty results** — Ensure the campaign truly exists for the selected brand and that date filters are correct; the recent campaigns filter also enforces ≥7 days after end date and minimum offered users.
- **No ROI** — Requires `DISCOUNT_AMOUNT` to be present; update queries to include discount data.

---

## API Surface (by module)

### `primary_utils.py`
- `analyze_promo_from_query(df, session, campaign, ..., comparison_time_period=None, ...) -> dict[str, pd.DataFrame]`
- `analyze_campaigns(session, campaign_ids, ..., comparison_time_period=None, ...) -> dict[str, dict[str, Any]]`
- `get_recent_campaigns(session, num=5, start_date=None, end_date=None, brand_name="Carl''s Jr.", min_offers=100000) -> list[str]`
- `get_cluster_users(session, cluster_number, cluster_db="EY", cluster_schema="ADMIN", cluster_table="10_2_clusters") -> list[str]`
- `get_campaign_metrics_dataframe(session, campaign_ids, ..., include_user_breakdown=True, ...) -> pd.DataFrame`

### `forecast_utils.py`
- `run_prophet_analysis(df, promo_start, promo_end, min_training_days, comparison_time_period) -> Optional[pd.DataFrame]`

### `visual_utils.py`
- `plot_before_during_after(ax, before_df, during_df, after_df, label, sales_col, days_back, threshold_days, start_promo, end_promo, campaign_name, ...) -> None`
- `visualize_prophet_results(ax, df, promo_start, promo_end, campaign_name, y_label, ...) -> None`

### `data_processing_utils.py`
- `interpolate_from_surrounding_values(df, anomaly_date, date_col="ds", numeric_cols=None) -> pd.DataFrame`
- `get_before_during_after_df(df, promo_start_date, promo_end_date, date_col="ds") -> tuple[pd.DataFrame, pd.DataFrame, pd.DataFrame]`
- `get_comparision_days(promo_duration, comparison_time_period) -> int`
- `get_before_during_after_days(start_promo, end_promo, comparison_days) -> tuple[int, int, int]`

### `helper_utils.py`
- Delta math: `delta_abs`, `delta_pct`
- Formatting: `fmt_num`, `fmt_intish`, `fmt_currency`, `fmt_delta`, `fmt_pct`, `highlight_deltas`
- Sales helpers: `resolve_sales_col`, `sales_label_for_display`, `calc_daily_ticket`
- Aggregation: `period_metrics` (visits, sales, discounts, avg ticket per period)

### `data_query_utils.py`
- `get_full_campaign_name(campaign_id, session) -> str`
- `construct_count_query(session, campaign_id, brand_name, user_filter_condition)`
- `get_campaign_duration(campaign_id, session) -> (int, Any, Any)`
- `construct_full_campaign_query(campaign_id, brand_name, user_filter_condition) -> str`
- `construct_promotion_query(num=5, start_date=None, end_date=None, brand_name="Carl''s Jr.", min_offers=100000) -> str`
- `construct_user_breakdown_query(campaign_id, brand_name, user_filter_condition) -> str`

---

## License & Attribution

Internal analytics toolkit—license and distribution per your organization’s policy.

---

## Changelog

- **v3.0 (Nov 2025)** – Consolidated Prophet analysis & ROI details; added interpolation for known anomaly dates; expanded frequency segmentation and portfolio-level metrics export.

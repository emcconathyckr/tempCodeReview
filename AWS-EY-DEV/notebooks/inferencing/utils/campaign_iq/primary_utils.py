from . import data_query_utils as data_query
from . import helper_utils as hlp
from . import data_processing_utils as data_processing
from . import visual_utils as viz
from . import forecast_utils as fcst

import pandas as pd
import numpy as np
import matplotlib.pyplot as plt
import logging
import streamlit as st
import random
from typing import Optional, List, Union, Dict, Any, Tuple
from datetime import datetime, date
from snowflake.snowpark import Session

# Supress cmdstanpy log messages from Prophet
logger = logging.getLogger('cmdstanpy')
logger.addHandler(logging.NullHandler())
logger.propagate = False
logger.setLevel(logging.CRITICAL)

pd.set_option("future.no_silent_downcasting", True)


def analyze_promo_from_query(
    df: pd.DataFrame,
    session,
    campaign: str,
    redeemable: str,
    redeemable_key: str,
    total_discount_amount: float,
    total_net_sales_amount: float,
    sales_metric: str = "GROSS_SALES",
    show_plots: bool = True,
    table_title: str = "Promotion Effectiveness Summary",
    predict_plots: bool = True,
    comparison_time_period=None,
) -> Dict[str, pd.DataFrame]:
    """
    Analyze campaign performance from an aggregated daily dataset and (optionally) visualize results.

    This function performs a traditional before/during/after analysis on an aggregated
    daily dataset for a single campaign, computes summary metrics (visits, sales,
    discount, average ticket), calculates deltas versus the *Before* period, and
    optionally renders Streamlit tables and Matplotlib charts.

    Parameters
    ----------
    df : pandas.DataFrame
        Input dataframe containing campaign-and-day level metrics with (at minimum) the columns:
        ``['ds', 'CAMPAIGN_ID', 'VISITS', 'GROSS_SALES', 'NET_SALES',
        'DISCOUNT_AMOUNT', 'START_DATE', 'END_DATE']``. The function will also handle
        an uppercase ``'DS'`` column by renaming it to ``'ds'``.
    session : snowflake.snowpark.Session
        Active Snowflake session used for metadata lookups (e.g., campaign duration/name).
    campaign : str
        The campaign identifier to analyze (must exist in ``df['CAMPAIGN_ID']``).
    sales_metric : str, optional
        Sales column to use for value/average-ticket metrics.
        One of ``{'GROSS_SALES', 'NET_SALES'}``. Default is ``'GROSS_SALES'``.
    show_plots : bool, optional
        If ``True``, shows Streamlit chart(s) and metrics. Default is ``True``.
    table_title : str, optional
        Title shown above the summary table inside a Streamlit expander. Default is
        ``"Promotion Effectiveness Summary"``.
    predict_plots : bool, optional
        If ``True``, creates Matplotlib figures for display in Streamlit; set to ``False``
        to skip figure generation for faster runs. Default is ``True``.
    comparison_time_period : Optional[int], optional
        Number of days to use for *Before/After* comparison windows. If ``None``,
        the window defaults to the campaign duration. Default is ``None``.

    Returns
    -------
    dict[str, pandas.DataFrame]
        A dictionary keyed by campaign ID (``str``) with each value a summary dataframe
        containing period-wise metrics and deltas. When used interactively, metrics and
        plots are also rendered via Streamlit.

    Notes
    -----
    - Automatically:
      - Standardizes date columns (``DS`` → ``ds``).
      - Derives Before/During/After periods from campaign dates.
      - Calculates ROI (using *NET* sales) when discount data is provided.
      - Highlights delta significance in tables via styling helpers.
    - Visualization is skipped for very short promotions (< 7 days).

    See Also
    --------
    get_campaign_metrics_dataframe : Non-visual, multi-campaign metrics extractor.
    analyze_campaigns : Full workflow including Prophet-based counterfactuals.

    Examples
    --------
    >>> _ = analyze_promo_from_query(
    ...     df=df_daily, session=session, campaign="CMP_2024_01",
    ...     sales_metric="NET_SALES", show_plots=True, predict_plots=True
    ... )
    """
    # ======================
    # BASIC DATA PREP
    # ======================
    df = data_processing.prepare_date_columns(df)
    if campaign is None:
        st.error("Must pass in a valid campaign id")
    results_by_campaign = {}
    df_campaign = df[df["CAMPAIGN_ID"] == campaign].copy()
    redeemable_condition = redeemable
    if df_campaign.empty:
        st.warning(f"No data found for campaign {campaign}")
    sales_col = hlp.resolve_sales_col(df_campaign, sales_metric)
    sales_display = hlp.sales_label_for_display(sales_metric)
    start_promo = df_campaign["START_DATE"].iloc[0]
    end_promo = df_campaign["END_DATE"].iloc[0]
    before_df, during_df, after_df = data_processing.get_before_during_after_df(
        df,
        start_promo,
        end_promo
    )

    promo_duration, _, _ = data_query.get_campaign_duration(
        campaign, redeemable_condition, session)
    comparison_days = data_processing.get_comparision_days(
        promo_duration, comparison_time_period)
    before_days, during_days, after_days = data_processing.get_before_during_after_days(
        start_promo, end_promo, comparison_days)
    safe_campaign_name = data_query.get_full_campaign_name(campaign, session)
    safe_redeemable_name = data_query.get_full_redeemable_name(
        campaign, redeemable, session)
    # If before_df is not empty, only view the comparison days number of days before the campaign started
    if not before_df.empty:
        before_start = start_promo - pd.Timedelta(days=comparison_days)
        before_df = before_df[before_df["ds"] >= before_start]
        comparison_period_label = f"Last {comparison_days} Days"
    else:
        comparison_period_label = "Before"
    if not after_df.empty:
        after_end = end_promo + pd.Timedelta(days=comparison_days)
        after_df = after_df[after_df["ds"] <= after_end]
    # For each period, calculate summary stats
    periods = [("Before", before_df, before_days), ("During",
                                                    during_df, during_days), ("After", after_df, after_days)]
    summary_df = pd.DataFrame([hlp.period_metrics(label, df_p, days)
                               for label, df_p, days in periods])
    # ======================
    # ADD Δ VS BEFORE (DURING/AFTER)
    # ======================
    # TODO double check this logic
    for col in [
        "visits_per_day",
        f"{sales_display.lower().replace(' ', '_')}_per_day",
        f"{sales_display.lower().replace(' ', '_')}_avg_ticket_per_day"
    ]:
        before_val = (
            summary_df.loc[
                summary_df["period"] == "Before", col
            ].values[0]
            if not summary_df.empty
            else np.nan
        )
        deltas = []
        deltas_pct = []
        for _, row in summary_df.iterrows():
            if row["period"] == "Before":
                deltas.append(np.nan)
                deltas_pct.append(np.nan)
            else:
                deltas.append(hlp.delta_abs(before_val, row[col]))
                deltas_pct.append(hlp.delta_pct(before_val, row[col]))
        summary_df[f"Δ {col} vs Before"] = deltas
        summary_df[f"Δ% {col} vs Before"] = deltas_pct
    # ======================
    # PROMOTION ROI CALCULATIONS
    # ======================
    if not before_df.empty:
        before_sales_per_day = summary_df.loc[summary_df["period"]
                                              == "Before", "net_sales_per_day"].values[0]
        during_sales_per_day = summary_df.loc[summary_df["period"]
                                              == "During", "net_sales_per_day"].values[0]
        before_visits_per_day = summary_df.loc[summary_df["period"]
                                               == "Before", "visits_per_day"].values[0]
        during_visits_per_day = summary_df.loc[summary_df["period"]
                                               == "During", "visits_per_day"].values[0]
        incremental_net_sales_per_day = during_sales_per_day - before_sales_per_day
        incremental_visits_per_day = during_visits_per_day - before_visits_per_day
        total_incremental_net_sales = incremental_net_sales_per_day * promo_duration

        promotion_cost = total_discount_amount
        avg_discount_amount = (total_discount_amount / (total_net_sales_amount +
                               total_discount_amount)) * 100 if total_net_sales_amount > 0 else 0

        if promotion_cost > 0:
            roi_ratio = (
                (total_incremental_net_sales - promotion_cost) / promotion_cost
                if promotion_cost > 0
                else np.nan
            )
            roi_percentage = (
                (total_incremental_net_sales - promotion_cost)
                / promotion_cost
            ) * 100
            st.markdown("""
            <style>
            div[data-testid="metric-container"] {
              background-color: rgba(28, 131, 225, 0.1);
              border: 1px solid rgba(28, 131, 225, 0.1);
              padding: 2px 4px;
              border-radius: 3px;
              margin: 1px;
            }
            div[data-testid="metric-container"] > div {
              font-size: 8px;
            }
            div[data-testid="metric-container"] > div[data-testid="metric-value"] {
              font-size: 12px;
              font-weight: 600;
            }
            div[data-testid="metric-container"] > div > div {
              font-size: 7px;
            }
            </style>
            """, unsafe_allow_html=True)
            roi_col1, roi_col2, roi_col3, roi_col4 = st.columns(4)
            roi_col1.metric(
                "Discount ROI",
                f"{roi_ratio:.2f}x",
                f"{roi_percentage:+.1f}%"
            )
            roi_col2.metric(
                "Incremental Net Sales",
                f"${total_incremental_net_sales:,.0f}",
                f"{incremental_net_sales_per_day:,.0f}/day"
            )
            roi_col3.metric(
                "Discount Cost",
                f"${promotion_cost:,.0f}"
            )
            roi_col4.metric(
                "Average Discount",
                f"{avg_discount_amount:.1f}%"
            )
            with st.expander("ROI Calculation Details"):
                roi_breakdown = pd.DataFrame({
                    "Component": [
                        f"{comparison_period_label} Net Sales/Day",
                        "During Period Net Sales/Day",
                        "Daily Net Sales Lift",
                        "Total Incremental Net Sales (Lift × Promo Days)",
                        f"{comparison_period_label} Gross Sales/Day",
                        "During Period Gross Sales/Day",
                        "Total Promotion Cost (Discounts)",
                        "Average Discount",
                        "ROI Ratio (Incremental Net ÷ Discounts)",
                        "ROI Percentage ((Net ÷ Discounts - 1) × 100)",
                        "--- VISITS METRICS ---",
                        f"{comparison_period_label} Visits/Day",
                        "During Period Visits/Day",
                        "Daily Visit Lift",
                        "Incremental Visits (Lift × Promo Days)",
                        "Cost per Incremental Visit"
                    ],
                    "Value": [
                        f"${before_sales_per_day:,.0f}",
                        f"${during_sales_per_day:,.0f}",
                        f"${incremental_net_sales_per_day:+,.0f}",
                        f"${total_incremental_net_sales:,.0f}",
                        f"${summary_df.loc[summary_df['period'] == 'Before', 'gross_sales_per_day'].values[0]:,.0f}" if "gross_sales_per_day" in summary_df.columns else "N/A",
                        f"${summary_df.loc[summary_df['period'] == 'During', 'gross_sales_per_day'].values[0]:,.0f}" if "gross_sales_per_day" in summary_df.columns else "N/A",
                        f"${promotion_cost:,.0f}",
                        f"${avg_discount_amount:.1f}%",
                        f"{roi_ratio:.2f}x",
                        f"{roi_percentage:+.1f}%",
                        "",
                        f"{before_visits_per_day:,.1f}",
                        f"{during_visits_per_day:,.1f}",
                        f"{incremental_visits_per_day:+,.1f}",
                        f"{incremental_visits_per_day * promo_duration:,.0f}",
                        f"${promotion_cost / (incremental_visits_per_day * promo_duration):,.2f}" if incremental_visits_per_day > 0 else "N/A"
                    ]
                })
                st.dataframe(roi_breakdown, use_container_width=True)
            roi_metrics_data = {col: pd.NA for col in summary_df.columns}
            roi_metrics_row = pd.DataFrame([roi_metrics_data])
            roi_metrics_row = roi_metrics_row.dropna(axis=1, how='all')
            if (
                roi_metrics_row is not None
                and not roi_metrics_row.empty
                and not roi_metrics_row.isna().all(axis=None)
            ):
                summary_df = pd.concat(
                    [summary_df, roi_metrics_row], ignore_index=True)
        else:
            st.warning(
                "No discount amounts found for this campaign - ROI cannot be calculated")
    # ======================
    # ADDITIONAL PLOTS
    # ======================
    if show_plots and predict_plots:
        chart_display_option = st.selectbox(
            f"Choose charts to display for {df_campaign['EA_CAMPAIGN_NAME'].iloc[0]}:",
            ["All 3 Charts", "Visits Only", "Sales Only", "Average Ticket Only"],
            key=f"chart_display_{campaign}{redeemable_key}"
        )
        if chart_display_option == "All 3 Charts":
            fig, axes = plt.subplots(3, 1, figsize=(8, 8))
            show_visits = show_sales = show_ticket = True
            axes_list = [axes[0], axes[1], axes[2]]
        elif chart_display_option == "Visits Only":
            fig, ax = plt.subplots(1, 1, figsize=(8, 3))
            show_visits, show_sales, show_ticket = True, False, False
            axes_list = [ax]
        elif chart_display_option == "Sales Only":
            fig, ax = plt.subplots(1, 1, figsize=(8, 3))
            show_visits, show_sales, show_ticket = False, True, False
            axes_list = [ax]
        else:
            fig, ax = plt.subplots(1, 1, figsize=(8, 3))
            show_visits, show_sales, show_ticket = False, False, True
            axes_list = [ax]
        chart_idx = 0
        # Visits
        if show_visits:
            current_ax = axes_list[chart_idx]
            viz.plot_before_during_after(
                ax=current_ax,
                before_df=before_df,
                during_df=during_df,
                after_df=after_df,
                label="VISITS",
                sales_col=sales_col,
                comparison_days=comparison_days,
                start_promo=start_promo,
                end_promo=end_promo,
                campaign_name=safe_campaign_name,
                redeemable_name=safe_redeemable_name
            )
            chart_idx += 1
        # Sales
        if show_sales:
            # Select the next subplot axis for the sales chart
            current_ax = axes_list[chart_idx]
            viz.plot_before_during_after(
                ax=current_ax,
                before_df=before_df,
                during_df=during_df,
                after_df=after_df,
                label=sales_col,
                sales_col=sales_col,
                comparison_days=comparison_days,
                start_promo=start_promo,
                end_promo=end_promo,
                campaign_name=safe_campaign_name,
                redeemable_name=safe_redeemable_name
            )
            chart_idx += 1
        # Avg Ticket
        if show_ticket:
            current_ax = axes_list[chart_idx]
            viz.plot_before_during_after(
                ax=current_ax,
                before_df=before_df,
                during_df=during_df,
                after_df=after_df,
                label="ticket",
                sales_col=sales_col,
                comparison_days=comparison_days,
                start_promo=start_promo,
                end_promo=end_promo,
                campaign_name=safe_campaign_name,
                redeemable_name=safe_redeemable_name
            )

        plt.tight_layout()
        st.pyplot(fig)
        plt.close()
    elif show_plots and predict_plots and promo_duration < 7:
        st.info(
            f"Visualization skipped for short promotion ({promo_duration} days).")
    # Column selection and manipulation
    value_cols = [
        "visits_per_day",
        f"{sales_display.lower().replace(' ', '_')}_per_day",
        f"{sales_display.lower().replace(' ', '_')}_avg_ticket_per_day",
    ]
    delta_abs_cols = [f"Δ {c} vs Before" for c in value_cols]
    delta_pct_cols = [f"Δ% {c} vs Before" for c in value_cols]
    format_map = {
        "period": "{}",
        "days": hlp.fmt_intish,
        "visits_per_day": hlp.fmt_num,
        f"{sales_display.lower().replace(' ', '_')}_per_day": hlp.fmt_currency,
        f"{sales_display.lower().replace(' ', '_')}_avg_ticket_per_day": hlp.fmt_currency,
    }
    for c in delta_abs_cols:
        format_map[c] = hlp.fmt_delta
    for c in delta_pct_cols:
        format_map[c] = hlp.fmt_pct
    ordered_cols = [
        "period", "days",
        "visits_per_day", f"Δ {value_cols[0]} vs Before", f"Δ% {value_cols[0]} vs Before",
        f"{sales_display.lower().replace(' ', '_')}_per_day", f"Δ {value_cols[1]} vs Before", f"Δ% {value_cols[1]} vs Before",
        f"{sales_display.lower().replace(' ', '_')}_avg_ticket_per_day", f"Δ {value_cols[2]} vs Before", f"Δ% {value_cols[2]} vs Before",
    ]
    ordered_cols = [
        col for col in ordered_cols if col in summary_df.columns]
    show_df = summary_df[ordered_cols].copy()
    with st.expander(f"{table_title}: {df_campaign['CAMPAIGN_FULL_NAME'].iloc[0]} - See detailed table"):
        styled = (
            show_df
            .style
            .format(format_map, na_rep="—")
            .apply(hlp.highlight_deltas, subset=delta_abs_cols, axis=0)
            .apply(hlp.highlight_deltas, subset=delta_pct_cols, axis=0)
        )
        st.dataframe(styled, use_container_width=True)
    # Calculate true deltas
    if not before_df.empty:
        st.caption("Δ vs Before (During / After)")
        cols = st.columns(3)
        for i, metric in enumerate(["visits_per_day", f"{sales_display.lower().replace(' ', '_')}_per_day", f"{sales_display.lower().replace(' ', '_')}_avg_ticket_per_day"]):
            during_val = summary_df.loc[summary_df["period"]
                                        == "During", metric].values[0]
            after_val = (
                summary_df.loc[summary_df["period"]
                               == "After", metric].values[0]
                if "After" in summary_df["period"].values
                else np.nan
            )
            before_val = summary_df.loc[summary_df["period"]
                                        == "Before", metric].values[0]
            d_abs, d_pct = hlp.delta_abs(before_val, during_val), hlp.delta_pct(
                before_val, during_val)
            a_abs, a_pct = hlp.delta_abs(before_val, after_val), hlp.delta_pct(
                before_val, after_val)
            label = metric.replace("/Day", "")
            with cols[i]:
                st.metric(
                    label=f"During — {label}",
                    value=hlp.fmt_num(during_val)
                    if metric == "visits_per_day"
                    else (
                        hlp.fmt_currency(during_val)
                        if "Sales" in metric or "Ticket" in metric
                        else hlp.fmt_num(during_val)
                    ),
                    delta=f"{hlp.fmt_delta(d_abs)} ({hlp.fmt_pct(d_pct)})",
                )
                if not pd.isna(after_val):
                    st.metric(
                        label=f"After — {label}",
                        value=hlp.fmt_num(after_val)
                        if metric == "visits_per_day"
                        else (
                            hlp.fmt_currency(after_val)
                            if "Sales" in metric or "Ticket" in metric
                            else hlp.fmt_num(after_val)
                        ),
                        delta=f"{hlp.fmt_delta(a_abs)} ({hlp.fmt_pct(a_pct)})",
                    )
    elif summary_df.empty:
        st.warning("ROI calculation requires 'Before' period for comparison")
    else:
        st.warning(
            "DISCOUNT_AMOUNT column not available - please update your query to include discount data")
    return results_by_campaign



def analyze_campaigns(
    session: Session,
    campaign_ids: Union[List[str], str, int],
    sales_metric: str = "GROSS_SALES",
    min_training_days: int = 60,
    punchh_user_ids: Optional[List[str]] = None,
    show_basic_plots: bool = True,
    predict_plots: bool = True,
    comparison_time_period=None,
    anomaly_dates=["2025-02-10", "2024-02-12", "2023-02-13"],
    duration_metrics=30,
    show_forecast_plot: bool = False
) -> Dict[str, Dict[str, Any]]:
    """
    Run a full pipeline analysis for one or more campaigns, including Prophet-based counterfactuals.

    Combines a traditional Before/During/After analysis with Prophet forecasts to
    estimate counterfactual baselines for both sales and visits. Produces interactive
    Streamlit visualizations, ROI metrics (Prophet-based and actual), and a downloadable
    CSV of detailed metrics.

    Parameters
    ----------
    session : snowflake.snowpark.Session
        Active Snowflake session for data retrieval.
    campaign_ids : list[str] | str | int
        One or more campaign IDs to analyze. A single value is accepted and will be
        coerced to a list internally.
    sales_metric : str, optional
        Sales metric for Prophet + visualization, one of
        ``{'GROSS_SALES', 'NET_SALES'}``. Default ``'GROSS_SALES'``.
    min_training_days : int, optional
        Minimum number of pre-campaign training days required for Prophet. Default ``60``.
    punchh_user_ids : Optional[list[str]], optional
        If provided, restricts analysis to these Punchh User IDs. Default ``None``.
    show_basic_plots : bool, optional
        If ``True``, shows the Before/During/After visualizations. Default ``True``.
    predict_plots : bool, optional
        If ``True``, generates any charts (including Prophet). Disable for maximum speed.
        Default ``True``.
    comparison_time_period : Optional[int], optional
        Number of days used for comparison windows (*Before*/*After*). When ``None``,
        defaults to the campaign duration. Default ``None``.
    anomaly_dates : list[str], optional
        Dates to be smoothed/interpolated due to known anomalies (YYYY-MM-DD). Default is
        ``["2025-02-10", "2024-02-12", "2023-02-13"]``.

    Returns
    -------
    dict[str, dict[str, Any]]
        Mapping of campaign ID to a dictionary that may contain:
        - ``'data'``: (pandas.DataFrame) processed daily data
        - ``'forecast'``: (dict) forecast outputs if retained by downstream utilities
        - ``'metrics'``: (pandas.DataFrame) the Prophet-based metric table
        (Note: the exact structure of the payload is determined by downstream usage.)

    Notes
    -----
    - Future *END_DATE* values are truncated to *today* and rows after *today* are removed.
    - Daily series are densified to continuous dates prior to Prophet.
    - Prophet plots and ROI (counterfactual) are displayed when forecasts are available.

    See Also
    --------
    analyze_promo_from_query : Computes and visualizes Before/During/After metrics.
    get_campaign_metrics_dataframe : Batch, non-visual metrics output for many campaigns.

    Examples
    --------
    >>> results = analyze_campaigns(session, ["CMP_001", "CMP_002"], min_training_days=45)
    >>> # Access per-campaign metrics
    >>> # (Exact keys depend on downstream storage within this function)
    """
    if isinstance(campaign_ids, (int, str)):
        campaign_ids = [campaign_ids]
    results = {}

    temp_table_name = None
    # Build the user filter condition
    user_filter_condition = ""
    if punchh_user_ids:
        st.info(
            f"Filtering to {len(punchh_user_ids)} specific Punchh User IDs")
        if len(punchh_user_ids) > 200000:
            # Write punchh ids to temp table
            temp_table_name = f"TEMP_USER_FILTER_{random.randint(10000, 99999)}"

            user_df = session.create_dataframe(
                [(uid,) for uid in punchh_user_ids],
                schema=["PUNCHH_USER_ID"]
            )
            user_df.write.mode("overwrite").save_as_table(
                temp_table_name, table_type="temporary")

            user_filter_condition = f"AND EXISTS (SELECT 1 FROM {temp_table_name} t WHERE t.PUNCHH_USER_ID = o.PUNCHH_USER_ID)"
        else:
            user_ids_str = "', '".join(str(uid)
                                       for uid in punchh_user_ids)
            user_filter_condition = f"AND o.PUNCHH_USER_ID IN ('{user_ids_str}')"

    for campaign_id in campaign_ids:
        USE_CONTROL_GROUP = False
        redeemables_campaign = data_query.get_redeemables_for_campaign(
            session, campaign_id)
        brand_name = data_query.get_brand_name(session, campaign_id)
        # Campaign name
        safe_campaign_name = data_query.get_full_campaign_name(
            campaign_id, session)
        control_exists, control_group_df = data_query.get_control_group(
            campaign_id, session, user_filter_condition)
        if control_exists:
            USE_CONTROL_GROUP = True
            control_group_size = control_group_df.count()
            control_group_metrics_df = data_processing.get_control_group_metrics(
                control_group_df,
                brand_name,
                session
            ).to_pandas()

        for redeemable_id in redeemables_campaign:
            st.markdown("---")
            st.markdown("<br>", unsafe_allow_html=True)
            st.header(
                f"Campaign Analysis: {safe_campaign_name} - {campaign_id}")
            safe_redeemable_name = data_query.get_full_redeemable_name(
                campaign_id, redeemable_id, session)
            st.subheader(
                f"Redeemable: {safe_redeemable_name} - {redeemable_id}")
            redeemable_key = f"_{redeemable_id}"

            redeemable_condition = redeemable_id

            # Display users offered, redeemed, and redemption rate
            user_count_df = data_query.construct_count_query(
                session, campaign_id, brand_name, user_filter_condition, redeemable_condition).collect()
            user_count = user_count_df[0]["USER_COUNT"]
            redeemed_users = user_count_df[0]["REDEEMED_USERS"]
            redemption_rate = user_count_df[0]["REDEMPTION_RATE_PCT"]
            total_redemptions = user_count_df[0]["TOTAL_REDEMPTIONS"]

            promo_duration, _, _ = data_query.get_campaign_duration(
                campaign_id, redeemable_condition, session)
            comparison_days = data_processing.get_comparision_days(
                promo_duration, comparison_time_period)
            full_query = data_query.construct_full_campaign_query(
                campaign_id,
                brand_name,
                user_filter_condition,
                redeemable_condition
            )
            discount_amount_query = data_query.get_discount_amounts_loyalty_redemption_query(
                campaign_id,
                user_filter_condition,
                redeemable_condition
            )
            try:
                df = session.sql(full_query).to_pandas()
                discount_df = session.sql(discount_amount_query).to_pandas()
                if df.empty:
                    st.error(f"No data found for campaign {campaign_id}")
                    continue
            except Exception as e:
                st.error(
                    f"Error executing query for campaign {campaign_id}: {e}")
                continue

            total_discount_amount = discount_df.loc[0, "DISCOUNT_AMOUNT"]
            total_net_sales_amount = discount_df.loc[0, "NET_SALES_AMOUNT"]

            avg_discount_amount = (total_discount_amount / (total_net_sales_amount +
                                                            total_discount_amount)) * 100 if total_net_sales_amount > 0 else 0

            if USE_CONTROL_GROUP:
                st.markdown(f"""
                    **Users Offered:** {user_count:,} \
                    **Total Redemptions:** {total_redemptions:,} \
                    **Redemption Rate:** {redemption_rate:.1f}%
                    **Users in Control Group:** {control_group_size:,} \
                    **Average Discount Amount:** {avg_discount_amount:.1f}%
                """)
            else:
                st.markdown(
                    f"""**Users Offered:** {user_count:,} \
                    **Users Redeemed:** {redeemed_users:,} \
                    **Total Redemptions:** {total_redemptions:,} \
                    **Redemption Rate:** {redemption_rate:.1f}% \
                    **Average Discount Amount:** {avg_discount_amount:.1f}%
                """
                )

            # Data preparation
            df.rename(columns={"DS": "ds"}, inplace=True)
            df["ds"] = pd.to_datetime(df["ds"], errors="coerce")

            if USE_CONTROL_GROUP:
                control_group_metrics_df.rename(
                    columns={"DS": "ds"}, inplace=True)
                control_group_metrics_df["ds"] = pd.to_datetime(
                    control_group_metrics_df["ds"], errors="coerce")

            df["START_DATE"] = pd.to_datetime(
                df["START_DATE"], errors="coerce")
            df["END_DATE"] = pd.to_datetime(df["END_DATE"], errors="coerce")
            today = pd.Timestamp.now().normalize()
            df["END_DATE"] = df["END_DATE"].fillna(
                pd.Timestamp(datetime.today()))
            # Check if any end dates are in the future
            future_end_dates = df["END_DATE"] > today
            if future_end_dates.any():
                # Update all END_DATE values to today if they're in the future
                df.loc[future_end_dates, "END_DATE"] = today
                # Also filter out any sales data beyond today
                df = df[df["ds"] <= today].copy()

            # Get aggregated data for redeemed vs not redeemed customers
            df_redeemed = (
                df[df['IS_REDEEMED']].groupby("ds", as_index=False)
                .agg({
                    "VISITS": "sum",
                    "GROSS_SALES": "sum",
                    "NET_SALES": "sum",
                    "CAMPAIGN_ID": "first",
                    "CAMPAIGN_NAME": "first",
                    "EA_CAMPAIGN_NAME": "first",
                    "CAMPAIGN_FULL_NAME": "first",
                    "START_DATE": "min",
                    "END_DATE": "max"
                })
                .sort_values("ds")
            )

            df_not_redeemed = (
                df[~df['IS_REDEEMED']].groupby("ds", as_index=False)
                .agg({
                    "VISITS": "sum",
                    "GROSS_SALES": "sum",
                    "NET_SALES": "sum",
                    "CAMPAIGN_ID": "first",
                    "CAMPAIGN_NAME": "first",
                    "EA_CAMPAIGN_NAME": "first",
                    "CAMPAIGN_FULL_NAME": "first",
                    "START_DATE": "min",
                    "END_DATE": "max"
                })
                .sort_values("ds")
            )
            # Aggregate by day
            df = (
                df.groupby("ds", as_index=False)
                .agg({
                    "VISITS": "sum",
                    "GROSS_SALES": "sum",
                    "NET_SALES": "sum",
                    "CAMPAIGN_ID": "first",
                    "CAMPAIGN_NAME": "first",
                    "EA_CAMPAIGN_NAME": "first",
                    "CAMPAIGN_FULL_NAME": "first",
                    "START_DATE": "min",
                    "END_DATE": "max"
                })
                .sort_values("ds")
            )
            for date in anomaly_dates:
                # Handle FBDs anomalies
                df = data_processing.interpolate_from_surrounding_values(
                    df,
                    anomaly_date=date,
                    date_col="ds",
                    numeric_cols=["VISITS", "GROSS_SALES", "NET_SALES"]
                )
                df_redeemed = data_processing.interpolate_from_surrounding_values(
                    df_redeemed,
                    anomaly_date=date,
                    date_col="ds",
                    numeric_cols=["VISITS", "GROSS_SALES", "NET_SALES"]
                )
                df_not_redeemed = data_processing.interpolate_from_surrounding_values(
                    df_not_redeemed,
                    anomaly_date=date,
                    date_col="ds",
                    numeric_cols=["VISITS", "GROSS_SALES", "NET_SALES"]
                )
                if USE_CONTROL_GROUP:
                    control_group_metrics_df = data_processing.interpolate_from_surrounding_values(
                        control_group_metrics_df,
                        anomaly_date=date,
                        date_col="ds",
                        numeric_cols=["VISITS", "GROSS_SALES", "NET_SALES"]
                    )

            campaign_name = df["CAMPAIGN_FULL_NAME"].iloc[0]
            non_redeemed_users = user_count - redeemed_users
            if len(df_redeemed) > 0:
                before_ticket_redeemed, during_ticket_redeemed, after_ticket_redeemed = get_before_during_after_check(
                    df_redeemed,
                    campaign=campaign_id,
                    redeemable=redeemable_id,
                    sales_metric=sales_metric,
                )
                before_ticket_offered, during_ticket_offered, after_ticket_offered = get_before_during_after_check(
                    df,
                    campaign=campaign_id,
                    redeemable=redeemable_id,
                    sales_metric=sales_metric,
                )
                
                if USE_CONTROL_GROUP:
                    metrics_df = analyze_control_group_campaign(
                        df,
                        user_count,
                        df_redeemed,
                        redeemed_users,
                        df_not_redeemed,
                        non_redeemed_users,
                        control_group_metrics_df,
                        control_group_size,
                        campaign_id,
                        redeemable_id,
                        total_discount_amount,
                        total_net_sales_amount,
                        comparison_time_period,
                        session,
                        before_ticket_redeemed,
                        during_ticket_redeemed,
                        after_ticket_redeemed,
                        before_ticket_offered,
                        during_ticket_offered,
                        after_ticket_offered,
                        sales_metric=sales_metric
                    )
                else:
                    # ============================================================
                    # RUN BEFORE/DURING/AFTER ANALYSIS FIRST
                    # ============================================================
                    # st.subheader("Before/During/After Analysis")
                    
                    # ===============================================================
                    # RUN BEFORE/DURING/AFTER ANALYSIS FOR REDEEMED VS. NOT REDEEMED
                    # ===============================================================
                    # with st.expander("See Redeemed vs. Not Redeemed Visuals"):
                    #     st.subheader(
                    #         "Before/During/After Analysis Redeemed vs. Not Redeemed")
                    #     analyze_promo_redemption(
                    #         df,
                    #         df_redeemed,
                    #         df_not_redeemed,
                    #         session,
                    #         campaign=campaign_id,
                    #         redeemable=redeemable_id,
                    #         redeemable_key=redeemable_key,
                    #         sales_metric=sales_metric,
                    #         show_plots=show_basic_plots,
                    #         predict_plots=predict_plots,
                    #         comparison_time_period=comparison_time_period
                    #     )

                    # ============================================================
                    # PROPHET ANALYSIS - MOVED TO AFTER ROI ANALYSIS
                    # ============================================================
                    # Ensure continuous daily series for Prophet
                    # Use only the redeemers for Prophet analysis
                    all_days = pd.date_range(
                        df_redeemed["ds"].min(), df_redeemed["ds"].max())
                    df_redeemed = df_redeemed.set_index("ds").reindex(all_days).fillna(
                        0).reset_index().rename(columns={"index": "ds"})
                    campaign_start = df_redeemed["START_DATE"].replace(
                        {0: pd.NaT}).infer_objects(copy=False).min()
                    campaign_end = df_redeemed["END_DATE"].replace(
                        {0: pd.NaT}).infer_objects(copy=False).max()
                    # Choose which sales metric to use for Prophet analysis
                    sales_df = df_redeemed.copy()
                    sales_df.rename(columns={sales_metric: "y"}, inplace=True)
                    sales_forecast = fcst.run_prophet_analysis(
                        sales_df,
                        campaign_start,
                        campaign_end,
                        min_training_days
                    )
                    sales_result = fcst.run_prophet_accuracy(
                        sales_df,
                        campaign_start,
                        campaign_end,
                        min_training_days,
                        duration_metrics
                    )

                    # Visits metrics
                    before_visits_person_redeemed, during_visits_person_redeemed, after_visits_person_redeemed = get_before_during_after_visits_person(
                        df_redeemed,
                        campaign=campaign_id,
                        redeemable=redeemable_id,
                        user_count=redeemed_users,
                    )
                    before_visits_person_offered, during_visits_person_offered, after_visits_person_offered = get_before_during_after_visits_person(
                        df,
                        campaign=campaign_id,
                        redeemable=redeemable_id,
                        user_count=user_count,
                    )

                    if sales_result:
                        if show_forecast_plot:
                            metrics = sales_result["metrics"]
                            st.subheader("Prophet Model Accuracy")
                            col1, col2, col3 = st.columns(3)
                            col1.metric("MAE", f"{metrics['MAE']:.2f}")
                            col2.metric("RMSE", f"{metrics['RMSE']:.2f}")
                            col3.metric("MAPE", f"{metrics['MAPE']:.2f}%")

                            merged_valid = sales_result["data"]
                            st.subheader(
                                "Forecast vs Actual (30 Days Before Promo)")
                            fig, ax = plt.subplots(figsize=(10, 5))
                            ax.plot(merged_valid["ds"], merged_valid["y"],
                                    label="Actual", color="black", linewidth=2)
                            ax.plot(merged_valid["ds"], merged_valid["yhat"],
                                    label="Forecast", color="blue", linestyle="--")

                            ax.fill_between(
                                merged_valid["ds"],
                                merged_valid["yhat_lower"],
                                merged_valid["yhat_upper"],
                                color="blue",
                                alpha=0.2,
                                label="Confidence Interval"
                            )
                            ax.set_title(
                                f"Forecast vs Actual for {safe_campaign_name}")
                            ax.set_xlabel("Date")
                            ax.set_ylabel(sales_metric)
                            ax.legend()
                            ax.grid(alpha=0.3)

                            st.pyplot(fig)

                    visits_df = df_redeemed.copy()
                    visits_df.rename(columns={"VISITS": "y"}, inplace=True)
                    visits_forecast = fcst.run_prophet_analysis(
                        visits_df,
                        campaign_start,
                        campaign_end,
                        min_training_days
                    )
                    if sales_forecast is not None and visits_forecast is not None:
                        st.subheader("Forecast Analysis")
                        c1, c2, c3 = st.columns(3)
                        c1.metric("Before Period Average Ticket", f"${before_ticket_redeemed:.2f}")
                        c2.metric("During Period Average Ticket", f"${during_ticket_redeemed:.2f}")
                        c3.metric("After Period Average Ticket", f"${after_ticket_redeemed:.2f}")
                        # Combine actuals and forecasts
                        actual_predicted_sales_df = pd.merge(
                            sales_df, sales_forecast, on="ds", how="left")
                        actual_predicted_visits_df = pd.merge(
                            visits_df, visits_forecast, on="ds", how="left")
                        # ============================================================
                        # VISUALIZATION
                        # ============================================================
                        # Add selectbox for choosing which metric to visualize
                        if predict_plots:
                            chart_option = st.selectbox(
                                "Choose forecast to display:",
                                ["Sales", "Visits"],
                                key=f"chart_option_{campaign_id}{redeemable_key}"
                            )
                            fig, ax = plt.subplots(1, 1, figsize=(10, 5))
                            ax.axvline(campaign_start, color="blue",
                                    linestyle="--", linewidth=2, label="Promo Start")
                            ax.axvline(campaign_end, color="orange",
                                    linestyle="--", linewidth=2, label="Promo End")
                            ax.axvspan(campaign_start, campaign_end,
                                    color="blue", alpha=0.1)
                            ax.set_xlabel("Date", fontsize=8)
                            ax.grid(True, alpha=0.3)
                            ax.tick_params(axis="both", which="major", labelsize=7)
                            # Define a 180-day visualization window prior to the campaign start.
                            # The 180-day subset (df_visualize) is used only for plotting purposes
                            visualization_start_date = campaign_start - \
                                pd.Timedelta(days=comparison_days)
                            # define df_for_prophet_train to use data in plot
                            sales_df_visualize = actual_predicted_sales_df[actual_predicted_sales_df["ds"]
                                                                        >= visualization_start_date]
                            visits_df_visualize = actual_predicted_visits_df[
                                actual_predicted_visits_df["ds"] >= visualization_start_date]
                            if chart_option == "Sales":
                                # SALES VISUALIZATION
                                viz.visualize_prophet_results(
                                    ax,
                                    sales_df_visualize,
                                    campaign_start,
                                    campaign_end,
                                    safe_campaign_name,
                                    safe_redeemable_name,
                                    sales_metric
                                )
                            else:
                                # VISITS VISUALIZATION
                                viz.visualize_prophet_results(
                                    ax,
                                    visits_df_visualize,
                                    campaign_start,
                                    campaign_end,
                                    safe_campaign_name,
                                    safe_redeemable_name,
                                    "Visits"
                                )
                            ax.legend(fontsize=8)
                            fig.tight_layout()
                            st.pyplot(fig)
                            plt.close()
                        else:
                            st.info("Plot generation is disabled.")
                        # ============================================================
                        # PROPHET METRICS FOR PROMOTION ANALYSIS
                        # ============================================================
                        # Get visits data for the same period
                        sales_promo_period = actual_predicted_sales_df[
                            (actual_predicted_sales_df["ds"] >= campaign_start) &
                            (actual_predicted_sales_df["ds"] <= campaign_end)
                        ]
                        total_days = len(sales_promo_period)
                        actual_sales_total = sales_promo_period["y"].sum()
                        predicted_sales_total = sales_promo_period["yhat"].sum()
                        incremental_sales = actual_sales_total - predicted_sales_total
                        incremental_pct = (incremental_sales / predicted_sales_total) * \
                            100 if predicted_sales_total != 0 else 0
                        # ============================================================
                        # ROI BASED ON PROPHET METRICS
                        # ============================================================
                        # Use incremental net sales derived from Prophet (actual - predicted)
                        # and the discount cost from during-promo period in the main df
                        try:
                            discount_cost_prophet = total_discount_amount
                            if discount_cost_prophet > 0:
                                roi_ratio_prophet = (incremental_sales - discount_cost_prophet) / discount_cost_prophet
                                roi_pct_prophet = (
                                    (incremental_sales - discount_cost_prophet) / discount_cost_prophet) * 100
                            else:
                                roi_ratio_prophet = np.nan
                                roi_pct_prophet = np.nan
                            st.markdown("### Forecast-based ROI Calculation")
                            col1, col2, col3 = st.columns(3)
                            col1.metric("ROI Ratio", f"{roi_ratio_prophet:.2f}x")

                            if predicted_sales_total and predicted_sales_total != 0:
                                net_sales_change_prophet = (
                                    (actual_sales_total - predicted_sales_total) / predicted_sales_total) * 100
                            else:
                                net_sales_change_prophet = 0
                                st.warning(
                                    "Predicted sales total is zero; setting Net Sales Change to 0.")
                            col2.metric("Net Sales Change (%)",
                                        f"{net_sales_change_prophet:+.1f}%")
                            col3.metric("Discount Cost",
                                        f"${discount_cost_prophet:,.0f}")
                        except Exception as e:
                            st.warning(f"Could not calculate Forecast ROI: {e}")
                        # Visits analysis
                        # Get visits data for the same period
                        visits_promo_period = actual_predicted_visits_df[
                            (actual_predicted_visits_df["ds"] >= campaign_start) &
                            (actual_predicted_visits_df["ds"] <= campaign_end)
                        ]
                        actual_total_visits = visits_promo_period["y"].sum()
                        predicted_total_visits = visits_promo_period["yhat"].sum()
                        incremental_visits = actual_total_visits - predicted_total_visits
                        incremental_visits_pct = (
                            incremental_visits / predicted_total_visits) * 100 if predicted_total_visits > 0 else 0
                        # Prophet metrics
                        daily_lift = sales_promo_period["y"] - \
                            sales_promo_period["yhat"]
                        avg_daily_lift = daily_lift.mean()
                        # Visit frequency analysis
                        daily_visits_lift = visits_promo_period["y"] - \
                            visits_promo_period["yhat"]
                        avg_daily_visits_lift = daily_visits_lift.mean()
                        # Effect size and consistency
                        lift_std = daily_lift.std()
                        lift_consistency = 1 - \
                            (lift_std / abs(avg_daily_lift)
                            ) if avg_daily_lift != 0 else 0
                        strong_positive_days = (
                            daily_lift > daily_lift.std()).sum()
                        strong_negative_days = (
                            daily_lift < -daily_lift.std()).sum()
                        # Visit lift consistency
                        visits_lift_std = daily_visits_lift.std()
                        visits_lift_consistency = 1 - \
                            (visits_lift_std / abs(avg_daily_visits_lift)
                            ) if avg_daily_visits_lift != 0 else 0
                        strong_positive_visit_days = (
                            daily_visits_lift > daily_visits_lift.std()).sum()
                        strong_negative_visit_days = (
                            daily_visits_lift < -daily_visits_lift.std()).sum()
                        # Statistical measures for both sales and visits
                        days_outside_ci = ((sales_promo_period["y"] > sales_promo_period["yhat_upper"]) |
                                        (sales_promo_period["y"] < sales_promo_period["yhat_lower"])).sum()

                        pct_days_outside_ci = (days_outside_ci / total_days) * 100
                        # Visits confidence intervals
                        visits_days_outside_ci = ((visits_promo_period["y"].values > visits_promo_period["yhat_upper"].values) |
                                                (visits_promo_period["y"].values < visits_promo_period["yhat_lower"].values)).sum()
                        visits_pct_days_outside_ci = (
                            visits_days_outside_ci / total_days) * 100
                        metrics = pd.DataFrame({
                            "Metric": [
                                "Campaign Period",
                                "Total Campaign Days",
                                "--- SALES ANALYSIS ---",
                                "Actual Total Sales",
                                "Prophet Predicted Total Sales",
                                "Total Incremental Sales",
                                "Incremental Sales %",
                                "Average Daily Sales Lift",
                                "--- VISITS ANALYSIS ---",
                                "Actual Total Visits",
                                "Prophet Predicted Total Visits",
                                "Total Incremental Visits",
                                "Incremental Visits %",
                                "Average Daily Visits Lift",
                                "Before Visits per Person Redeemed",
                                "During Visits per Person Redeemed",
                                "After Visits per Person Redeemed",
                                "Before Visits per Person Population",
                                "During Visits per Person Population",
                                "After Visits per Person Population",
                                "--- AVERAGE CHECK ---",
                                "Before Average Ticket Redeemed",
                                "During Average Ticket Redeemed",
                                "After Average Ticket Redeemed",
                                "Before Average Ticket Population",
                                "During Average Ticket Population",
                                "After Average Ticket Population",
                                "--- IMPACT PATTERNS ---",
                                "Days with Strong Positive Sales Impact",
                                "Days with Strong Negative Sales Impact",
                                "Days with Strong Positive Visit Impact",
                                "Days with Strong Negative Visit Impact",
                                "Sales Impact Consistency Score",
                                "Visit Impact Consistency Score",
                                "--- STATISTICAL SIGNIFICANCE ---",
                                "Sales Days Outside Confidence Interval",
                                "% Sales Days Outside CI",
                                "Visit Days Outside Confidence Interval",
                                "% Visit Days Outside CI",
                                "--- ROI METRICS ---",
                                "ROI Ratio (Prophet)",
                                "ROI % (Prophet)",
                            ],
                            "Value": [
                                f"{campaign_start.date()} → {campaign_end.date()}",
                                f"{total_days} days",
                                "",
                                f"${actual_sales_total:,.0f}",
                                f"${predicted_sales_total:,.0f}",
                                f"${incremental_sales:,.0f}",
                                f"{incremental_pct:+.1f}%",
                                f"${avg_daily_lift:+,.0f}",
                                "",
                                f"{actual_total_visits:,.0f}",
                                f"{predicted_total_visits:,.0f}",
                                f"{incremental_visits:,.0f}",
                                f"{incremental_visits_pct:+.1f}%",
                                f"{avg_daily_visits_lift:+,.1f}",
                                
                                f"{before_visits_person_redeemed:,.2f}",
                                f"{during_visits_person_redeemed:,.2f}",
                                f"{after_visits_person_redeemed:,.2f}",
                                f"{before_visits_person_offered:,.2f}",
                                f"{during_visits_person_offered:,.2f}",
                                f"{after_visits_person_offered:,.2f}",
                                "",
                                f"${before_ticket_redeemed:,.2f}",
                                f"${during_ticket_redeemed:,.2f}",
                                f"${after_ticket_redeemed:,.2f}",
                                f"${before_ticket_offered:,.2f}",
                                f"${during_ticket_offered:,.2f}",
                                f"${after_ticket_offered:,.2f}",
                                "",
                                f"{strong_positive_days}/{total_days} ({strong_positive_days/total_days*100:.1f}%)",
                                f"{strong_negative_days}/{total_days} ({strong_negative_days/total_days*100:.1f}%)",
                                f"{strong_positive_visit_days}/{total_days} ({strong_positive_visit_days/total_days*100:.1f}%)",
                                f"{strong_negative_visit_days}/{total_days} ({strong_negative_visit_days/total_days*100:.1f}%)",
                                f"{lift_consistency:.2f}" if lift_consistency >= 0 else "Inconsistent",
                                f"{visits_lift_consistency:.2f}" if visits_lift_consistency >= 0 else "Inconsistent",
                                "",
                                f"{days_outside_ci}/{total_days}",
                                f"{pct_days_outside_ci:.1f}%",
                                f"{visits_days_outside_ci}/{total_days}",
                                f"{visits_pct_days_outside_ci:.1f}%",
                                "",
                                f"{roi_ratio_prophet:.2f}",
                                f"{roi_pct_prophet:.1f}%",
                            ]
                        })
                        st.markdown("Campaign Performance vs Forecast Baseline")
                        st.markdown("## During Promotion Analysis")
                        c1, c2, c3, c4 = st.columns(4)
                        c1.metric("Incremental Sales",
                                f"${incremental_sales:,.0f}")
                        c2.metric("Incremental Visits",
                                f"{incremental_visits:,.0f}")
                        c3.metric("Daily Sales Lift",
                                f"${avg_daily_lift:+,.0f}")
                        c4.metric("Daily Visits Lift",
                                f"{avg_daily_visits_lift:+,.1f}")
                        st.markdown("## After Promotion Analysis")
                        c1, c2, c3, c4 = st.columns(4)
                        sales_after_promo_period = actual_predicted_sales_df[(
                            actual_predicted_sales_df["ds"] > campaign_end)]
                        visits_after_promo_period = actual_predicted_visits_df[(
                            actual_predicted_visits_df["ds"] > campaign_end)]
                        # Incremental sales after promo
                        after_actual_total_sales = sales_after_promo_period["y"].sum(
                        )
                        after_predicted_total_sales = sales_after_promo_period["yhat"].sum(
                        )
                        after_incremental_sales = after_actual_total_sales - after_predicted_total_sales
                        after_incremental_sales_pct = (
                            after_incremental_sales / after_predicted_total_sales) * 100 if after_predicted_total_sales > 0 else 0
                        # Incremental visits after promo
                        after_actual_total_visits = visits_after_promo_period["y"].sum(
                        )
                        after_predicted_total_visits = visits_after_promo_period["yhat"].sum(
                        )
                        after_incremental_visits = after_actual_total_visits - after_predicted_total_visits
                        after_incremental_visits_pct = (
                            after_incremental_visits / after_predicted_total_visits) * 100 if after_predicted_total_visits > 0 else 0
                        # Daily sales lift after promo
                        after_daily_lift = sales_after_promo_period["y"] - \
                            sales_after_promo_period["yhat"]
                        after_avg_daily_lift = after_daily_lift.mean()
                        # Daily visits lift after promo
                        after_daily_visits_lift = visits_after_promo_period["y"] - \
                            visits_after_promo_period["yhat"]
                        after_avg_daily_visits_lift = after_daily_visits_lift.mean()
                        c1.metric("Incremental Sales",
                                f"${after_incremental_sales:,.0f}")
                        c2.metric("Incremental Visits",
                                f"{after_incremental_visits:,.0f}")
                        c3.metric("Daily Sales Lift",
                                f"${after_avg_daily_lift:+,.0f}")
                        c4.metric("Daily Visits Lift",
                                f"{after_avg_daily_visits_lift:+,.1f}")
                        with st.expander("See detailed metrics table"):
                            st.dataframe(metrics, use_container_width=True)
                        safe_name = "".join(c if c.isalnum() or c in (
                            "-", "_") else "_" for c in str(safe_campaign_name))
                        st.download_button(
                            label=f"Download metrics — {campaign_name}",
                            data=metrics.to_csv(index=False).encode("utf-8"),
                            file_name=f"prophet_metrics_{campaign_id}_{safe_name}.csv",
                            mime="text/csv",
                            key=f"dl_metrics_{campaign_id}{redeemable_key}"
                        )
                    else:
                        st.warning("Insufficent training data for forecast model - using before/during/after metrics")
                        st.subheader("Before/During/After Analysis")
                        analyze_promo_from_query(
                            df_redeemed,
                            session,
                            campaign=campaign_id,
                            redeemable=redeemable_id,
                            redeemable_key=redeemable_key,
                            total_discount_amount=total_discount_amount,
                            total_net_sales_amount=total_net_sales_amount,
                            sales_metric=sales_metric,
                            show_plots=show_basic_plots,
                            predict_plots=predict_plots,
                            comparison_time_period=comparison_time_period
                        )
            else:
                st.warning(f"No data for redeemers in campaign {campaign_id}.")

    if temp_table_name:
        try:
            session.sql(
                f"DROP TABLE IF EXISTS {temp_table_name}").collect()
        except Exception as e:
            st.error(
                f"Failed to clean up temporary table {temp_table_name}: {str(e)}")
            raise e
    return results


def get_cluster_users(
    session: Session,
    cluster_number: int,
    cluster_db: str = "EY",
    cluster_schema: str = "ADMIN",
    cluster_table: str = "10_2_clusters"
) -> List[str]:
    """
    Retrieve all Punchh User IDs for a specific customer cluster.

    Parameters
    ----------
    session : snowflake.snowpark.Session
        Active Snowflake session used to execute the query.
    cluster_number : int
        Cluster identifier to filter users on.
    cluster_db : str, optional
        Database containing the clustering table. Default ``"EY"``.
    cluster_schema : str, optional
        Schema containing the clustering table. Default ``"ADMIN"``.
    cluster_table : str, optional
        Name of the clustering table (quoted for special characters). Default ``"10_2_clusters"``.

    Returns
    -------
    list[str]
        A list of Punchh User IDs (as strings) belonging to the specified cluster.

    Notes
    -----
    Displays a Streamlit info message with the number of users found.

    Examples
    --------
    >>> user_ids = get_cluster_users(session, cluster_number=2)
    >>> len(user_ids)
    15423
    """
    query = f"""
    SELECT PUNCHH_USER_ID
    FROM {cluster_db}.{cluster_schema}."{cluster_table}"
    WHERE CLUSTER = {cluster_number}
    """
    df = session.sql(query).to_pandas()
    user_ids = df["PUNCHH_USER_ID"].astype(str).tolist()
    st.info(f"Found {len(user_ids)} users in cluster {cluster_number}")
    return user_ids


def get_recent_campaigns(
    session: Session,
    num: int = 5,
    start_date: Optional[str] = None,
    end_date: Optional[str] = None,
    brand_name: str = "Carl''s Jr.",  # Escape single quote for SQL
    min_offers: int = 100000
) -> List[str]:
    """
    Fetch recent qualifying campaigns from Snowflake with optional date filters.

    Returns a list of campaign IDs based on recent `END_DATE` values or campaigns
    running within a specified date range. Enforces minimum user-offers thresholds
    and excludes known non-qualifying campaign categories.

    Parameters
    ----------
    session : snowflake.snowpark.Session
        Active Snowflake session for executing queries.
    num : int, optional
        Maximum number of campaigns to return when dates are not supplied. Default ``5``.
    start_date : Optional[str], optional
        Start date (YYYY-MM-DD). If supplied with `end_date`, returns campaigns
        that ran during that period. If supplied alone, returns campaigns with
        `START_DATE >= start_date`. Default ``None``.
    end_date : Optional[str], optional
        End date (YYYY-MM-DD). If supplied alone, returns campaigns with
        `END_DATE <= end_date`. Default ``None``.
    brand_name : str, optional
        Brand name filter. Default ``"Carl''s Jr."``.
    min_offers : int, optional
        Minimum required number of offered users. Default ``100000``.

    Returns
    -------
    list[str]
        Campaign IDs that meet the criteria.

    Notes
    -----
    Automatically excludes:
      - Campaigns with "birthday" or "daily-appy" in the name
      - Campaigns longer than 100 days
      - Campaigns with fewer than `min_offers` users
      - Campaigns that ended fewer than 7 days ago

    Date-filter behavior:
      - `start_date` and `end_date`: campaigns active during the window
      - `end_date` only: campaigns ended on/before `end_date`
      - `start_date` only: campaigns started on/after `start_date`
      - neither: most recent by end date (limited by `num`)

    Examples
    --------
    >>> recent = get_recent_campaigns(session, num=10)
    >>> len(recent) <= 10
    True
    """
    if brand_name == "Carl's Jr.":
        brand_name = brand_name.replace("'", "''")
    elif brand_name == "Hardee's":
        brand_name = brand_name.replace("'", "''")

    query = data_query.construct_promotion_query(
        num,
        start_date,
        end_date,
        brand_name,
        min_offers
    )
    result = session.sql(query).collect()
    st.info(
        f"Found {len(result)} qualifying campaigns (with ≥ {min_offers} users)")
    if result:
        st.info(f"Most recent qualifying campaign ended on: {result[0][2]}")
    return [row[0] for row in result]

def get_campaign_metrics_dataframe(
    session: Session,
    campaign_ids: Union[List[str], str, int],
    sales_metric: str = "GROSS_SALES",
    min_training_days: int = 60,
    punchh_user_ids: Optional[List[str]] = None,
    include_user_breakdown: bool = True,
    comparison_time_period: Optional[int] = None,
    anomaly_dates=["2025-02-10", "2024-02-12", "2023-02-13"]
) -> pd.DataFrame:
    """
    Produce a comprehensive, non-visual metrics dataframe for one or more campaigns.

    Performs daily aggregation, cleans/normalizes fields, computes period-level
    metrics (Before/During/After), calculates absolute/percentage deltas, derives
    ROI (using *NET* sales where available), and optionally appends user-frequency
    breakdown statistics. Suitable for programmatic analysis and export.

    Parameters
    ----------
    session : snowflake.snowpark.Session
        Active Snowflake session for data retrieval.
    campaign_ids : list[str] | str | int
        Campaign identifier(s). A single value is accepted and coerced to a list.
    punchh_user_ids : Optional[list[str]], optional
        If provided, restricts the analysis to these users (uses an IN filter). Default ``None``.
    include_user_breakdown : bool, optional
        If ``True``, fetches and merges user-frequency bucket metrics. Default ``True``.
    comparison_time_period : Optional[int], optional
        Size (days) of Before/After comparison windows. If ``None``, uses campaign duration.
        Default ``None``.
    anomaly_dates : list[str], optional
        Dates to interpolate due to known anomalies (YYYY-MM-DD). Default
        ``["2025-02-10", "2024-02-12", "2023-02-13"]``.

    Returns
    -------
    pandas.DataFrame
        A dataframe with one row per campaign containing:
        - Basic info: ID, name, type, category, strategy, dates, duration
        - User metrics: offered, redeemed, redemption rate
        - Period metrics: visits/sales/ticket/discount (Before/During/After)
        - Deltas: absolute and percentage vs *Before*
        - ROI metrics (net-based) when discount data is present
        - Frequency bucket columns when `include_user_breakdown=True`

    Notes
    -----
    - Future *END_DATE* values are truncated to *today*.
    - Known anomaly dates are interpolated.
    - Large user lists (>200k) can be optimized by constructing temp tables upstream.
    - Sorting preference: by `roi_ratio` descending when present, else by `end_date` descending.

    See Also
    --------
    analyze_promo_from_query : Visual single-campaign summary.
    analyze_campaigns : Adds Prophet forecasts and interactive visuals.

    Examples
    --------
    >>> df_metrics = get_campaign_metrics_dataframe(session, ["CMP_01", "CMP_02"])
    >>> df_metrics.columns.tolist()[:5]
    ['campaign_id', 'campaign_name', 'campaign_type', 'campaign_category', 'campaign_strategy']
    """
    if isinstance(campaign_ids, (int, str)):
        campaign_ids = [campaign_ids]

    all_campaign_data = []
    for campaign_id in campaign_ids:

        temp_table_name = None
        # Build the user filter condition
        user_filter_condition = ""
        if punchh_user_ids:
            st.info(
                f"Filtering to {len(punchh_user_ids)} specific Punchh User IDs")
            if len(punchh_user_ids) > 200000:
                # Write punchh ids to temp table
                temp_table_name = f"TEMP_USER_FILTER_{random.randint(10000, 99999)}"
    
                user_df = session.create_dataframe(
                    [(uid,) for uid in punchh_user_ids],
                    schema=["PUNCHH_USER_ID"]
                )
                user_df.write.mode("overwrite").save_as_table(
                    temp_table_name, table_type="temporary")
    
                user_filter_condition = f"AND EXISTS (SELECT 1 FROM {temp_table_name} t WHERE t.PUNCHH_USER_ID = o.PUNCHH_USER_ID)"
            else:
                user_ids_str = "', '".join(str(uid)
                                           for uid in punchh_user_ids)
                user_filter_condition = f"AND o.PUNCHH_USER_ID IN ('{user_ids_str}')"
        USE_CONTROL_GROUP = False
        redeemables_campaign = data_query.get_redeemables_for_campaign(
            session, campaign_id)
        brand_name = data_query.get_brand_name(session, campaign_id)
        # Campaign name
        safe_campaign_name = data_query.get_full_campaign_name(
            campaign_id, session)
        control_exists, control_group_df = data_query.get_control_group(
            campaign_id, session, user_filter_condition)

        if control_exists:
            USE_CONTROL_GROUP = True
            control_group_metrics_df = data_processing.get_control_group_metrics(
                control_group_df,
                brand_name,
                session
            ).to_pandas()
        for redeemable_id in redeemables_campaign:
            safe_redeemable_name = data_query.get_full_redeemable_name(
                campaign_id, redeemable_id, session)
            redeemable_condition = redeemable_id
    
            # Get user count and redemption metrics WITH FREQUENCY BREAKDOWN
            if include_user_breakdown:
                count_query = data_query.construct_user_breakdown_query(
                    campaign_id,
                    brand_name,
                    user_filter_condition
                )
                user_breakdown_df = session.sql(count_query).to_pandas()
            else:
                user_breakdown_df = pd.DataFrame()
            # Display users offered, redeemed, and redemption rate
            user_count_df = data_query.construct_count_query(
                session,
                campaign_id,
                brand_name,
                user_filter_condition,
                redeemable_condition
            ).collect()
            user_count = user_count_df[0]["USER_COUNT"]
            redeemed_users = user_count_df[0]["REDEEMED_USERS"]
            redemption_rate = user_count_df[0]["REDEMPTION_RATE_PCT"]
            total_redemptions = user_count_df[0]["TOTAL_REDEMPTIONS"]
            promo_duration, start_promo, end_promo = data_query.get_campaign_duration(
                campaign_id,
                redeemable_condition,
                session
            )
            comparison_days = data_processing.get_comparision_days(
                promo_duration, comparison_time_period
            )
            query = data_query.construct_full_campaign_query(
                campaign_id,
                brand_name,
                user_filter_condition,
                redeemable_condition
            )
    
            discount_amount_query = data_query.get_discount_amounts_loyalty_redemption_query(
                campaign_id,
                user_filter_condition,
                redeemable_condition
            )
    
            try:
                df = session.sql(query).to_pandas()
                discount_df = session.sql(discount_amount_query).to_pandas()
                # Split EA_CAMPAIGN_NAME back into individual columns
                if "EA_CAMPAIGN_NAME" in df.columns:
                    split_cols = df["EA_CAMPAIGN_NAME"].str.split(
                        "_", expand=True)
                    if split_cols.shape[1] >= 4:
                        df["CAMPAIGN_NAME_CLEAN"] = split_cols[0].str.strip()
                        df["CAMPAIGN_TYPE"] = split_cols[1].replace(
                            "", "Unknown Type")
                        df["CAMPAIGN_CATEGORY"] = split_cols[2].replace(
                            "", "Unknown Category")
                        df["CAMPAIGN_STRATEGY"] = split_cols[3].replace(
                            "", "Unknown Strategy")
                    else:
                        df["CAMPAIGN_NAME_CLEAN"] = df["EA_CAMPAIGN_NAME"]
                        df["CAMPAIGN_TYPE"] = "Unknown Type"
                        df["CAMPAIGN_CATEGORY"] = "Unknown Category"
                        df["CAMPAIGN_STRATEGY"] = "Unknown Strategy"
                for col, default in [
                    ("CAMPAIGN_TYPE", "Unknown Type"),
                    ("CAMPAIGN_CATEGORY", "Unknown Category"),
                    ("CAMPAIGN_STRATEGY", "Unknown Strategy")
                ]:
                    df.loc[df[col].astype(str).str.strip().isin(
                        ["", "_", "None", "nan"]), col] = default
                if df.empty:
                    continue
            except Exception as e:
                st.error(f"{e}")
                continue
    
            total_discount_amount = discount_df.loc[0, "DISCOUNT_AMOUNT"]
            total_net_sales_amount = discount_df.loc[0, "NET_SALES_AMOUNT"]
    
            avg_discount_amount = (total_discount_amount / (total_net_sales_amount +
                                                            total_discount_amount)) * 100 if total_net_sales_amount > 0 else 0
    
            # Data preparation
            df.rename(columns={"DS": "ds"}, inplace=True)
            df["ds"] = pd.to_datetime(df["ds"], errors="coerce")
    
            if USE_CONTROL_GROUP:
                control_group_metrics_df.rename(
                    columns={"DS": "ds"}, inplace=True)
                control_group_metrics_df["ds"] = pd.to_datetime(
                    control_group_metrics_df["ds"], errors="coerce")
    
            df["START_DATE"] = pd.to_datetime(
                df["START_DATE"], errors="coerce")
            df["END_DATE"] = pd.to_datetime(df["END_DATE"], errors="coerce")
            today = pd.Timestamp.now().normalize()
            df["END_DATE"] = df["END_DATE"].fillna(
                pd.Timestamp(datetime.today()))
            # Handle future end dates
            future_end_dates = df["END_DATE"] > today
            if future_end_dates.any():
                df.loc[future_end_dates, "END_DATE"] = today
                df = df[df["ds"] <= today].copy()
    
            # Get aggregated data for redeemed vs not redeemed customers
            df_redeemed = (
                df[df['IS_REDEEMED']].groupby("ds", as_index=False)
                .agg({
                    "VISITS": "sum",
                    "GROSS_SALES": "sum",
                    "NET_SALES": "sum",
                    "CAMPAIGN_ID": "first",
                    "CAMPAIGN_NAME": "first",
                    "EA_CAMPAIGN_NAME": "first",
                    "CAMPAIGN_FULL_NAME": "first",
                    "START_DATE": "min",
                    "END_DATE": "max"
                })
                .sort_values("ds")
            )
    
            df_not_redeemed = (
                df[~df['IS_REDEEMED']].groupby("ds", as_index=False)
                .agg({
                    "VISITS": "sum",
                    "GROSS_SALES": "sum",
                    "NET_SALES": "sum",
                    "CAMPAIGN_ID": "first",
                    "CAMPAIGN_NAME": "first",
                    "EA_CAMPAIGN_NAME": "first",
                    "CAMPAIGN_FULL_NAME": "first",
                    "START_DATE": "min",
                    "END_DATE": "max"
                })
                .sort_values("ds")
            )
    
            # Aggregate by day
            df = (
                df.groupby("ds", as_index=False)
                .agg({
                    "VISITS": "sum",
                    "GROSS_SALES": "sum",
                    "NET_SALES": "sum",
                    "CAMPAIGN_ID": "first",
                    "CAMPAIGN_NAME": "first",
                    "EA_CAMPAIGN_NAME": "first",
                    "CAMPAIGN_TYPE": "first",
                    "CAMPAIGN_CATEGORY": "first",
                    "CAMPAIGN_STRATEGY": "first",
                    "CAMPAIGN_FULL_NAME": "first",
                    "START_DATE": "min",
                    "END_DATE": "max"
                })
                .sort_values("ds")
            )
            # Get campaign info
    
            campaign_name = df["EA_CAMPAIGN_NAME"].iloc[0]
            campaign_type = df["CAMPAIGN_TYPE"].iloc[0]
            campaign_category = df["CAMPAIGN_CATEGORY"].iloc[0]
            campaign_strategy = df["CAMPAIGN_STRATEGY"].iloc[0]
            start_date = df["START_DATE"].iloc[0]
            end_date = df["END_DATE"].iloc[0]
    
            for date in anomaly_dates:
                # Handle FBDs anomalies
                df = data_processing.interpolate_from_surrounding_values(
                    df,
                    anomaly_date=date,
                    date_col="ds",
                    numeric_cols=["VISITS", "GROSS_SALES", "NET_SALES"]
                )
                df_redeemed = data_processing.interpolate_from_surrounding_values(
                    df_redeemed,
                    anomaly_date=date,
                    date_col="ds",
                    numeric_cols=["VISITS", "GROSS_SALES", "NET_SALES"]
                )
                df_not_redeemed = data_processing.interpolate_from_surrounding_values(
                    df_not_redeemed,
                    anomaly_date=date,
                    date_col="ds",
                    numeric_cols=["VISITS", "GROSS_SALES", "NET_SALES"]
                )
                if USE_CONTROL_GROUP:
                    control_group_metrics_df = data_processing.interpolate_from_surrounding_values(
                        control_group_metrics_df,
                        anomaly_date=date,
                        date_col="ds",
                        numeric_cols=["VISITS", "GROSS_SALES", "NET_SALES"]
                    )
            non_redeemed_users = user_count - redeemed_users
            if len(df_redeemed)>0:
                before_ticket_redeemed, during_ticket_redeemed, after_ticket_redeemed = get_before_during_after_check(
                    df_redeemed,
                    campaign=campaign_id,
                    redeemable=redeemable_id,
                    sales_metric=sales_metric,
                )
            else:
                before_ticket_redeemed = None
                during_ticket_redeemed = None
                after_ticket_redeemed = None

            before_ticket_offered, during_ticket_offered, after_ticket_offered = get_before_during_after_check(
                df,
                campaign=campaign_id,
                redeemable=redeemable_id,
                sales_metric=sales_metric,
            )
            
            if USE_CONTROL_GROUP:

                summary_df = {
                    "campaign_id": campaign_id,
                    "redeemable_id": redeemable_id,
                    "brand_name": brand_name,
                    "campaign_name": campaign_name,
                    "redeemable_name": safe_redeemable_name,
                    "campaign_type": campaign_type,
                    "campaign_category": campaign_category,
                    "campaign_strategy": campaign_strategy,
                    "start_date": start_date,
                    "end_date": end_date,
                    "promo_duration_days": promo_duration,
                    "users_offered": user_count,
                    "control_group_size": control_group_df.count(),
                    "redemption_rate_pct": redemption_rate,
                    "total_redemptions": total_redemptions,
                    "before_period_check_redeemed": before_ticket_redeemed,
                    "during_period_check_redeemed": during_ticket_redeemed,
                    "after_period_check_redeemed": after_ticket_redeemed,
                    "before_period_check_offered": before_ticket_offered,
                    "during_period_check_offered": during_ticket_offered,
                    "after_period_check_offered": after_ticket_offered
                }
                metrics_df = analyze_control_group_campaign(
                    df,
                    user_count,
                    df_redeemed,
                    redeemed_users,
                    df_not_redeemed,
                    non_redeemed_users,
                    control_group_metrics_df,
                    control_group_df.count(),
                    campaign_id,
                    redeemable_id,
                    total_discount_amount,
                    total_net_sales_amount,
                    comparison_time_period,
                    session,
                    sales_metric=sales_metric,
                    show_charts=False
                )
                summary_df.update(metrics_df)
                all_campaign_data.append(summary_df)
            else:
                if len(df_redeemed) > 0:
                    # Visits metrics
                    before_visits_person_redeemed, during_visits_person_redeemed, after_visits_person_redeemed = get_before_during_after_visits_person(
                        df_redeemed,
                        campaign=campaign_id,
                        redeemable=redeemable_id,
                        user_count=redeemed_users,
                    )
                    before_visits_person_offered, during_visits_person_offered, after_visits_person_offered = get_before_during_after_visits_person(
                        df,
                        campaign=campaign_id,
                        redeemable=redeemable_id,
                        user_count=user_count,
                    )
                    
                    # Prophet Analysis
                    sales_df = df_redeemed.copy()
                    all_days = pd.date_range(
                        sales_df["ds"].min(), sales_df["ds"].max())
                    sales_df = sales_df.set_index("ds").reindex(all_days).fillna(
                        0).reset_index().rename(columns={"index": "ds"})
                    campaign_start = sales_df["START_DATE"].replace(
                        {0: pd.NaT}).infer_objects(copy=False).min()
                    campaign_end = sales_df["END_DATE"].replace(
                        {0: pd.NaT}).infer_objects(copy=False).max()
                    # Choose which sales metric to use for Prophet analysis
        
                    sales_df.rename(columns={sales_metric: "y"}, inplace=True)
        
                    sales_forecast = fcst.run_prophet_analysis(
                        sales_df,
                        campaign_start,
                        campaign_end,
                        min_training_days
                    )
                    roi_ratio_prophet, net_sales_change_prophet, discount_cost_prophet, incremental_net_sales_prophet = (
                        np.nan,) * 4
                    if sales_forecast is not None:
                        use_prophet_roi = True
                        # Combine actuals and forecasts
                        actual_predicted_sales_df = pd.merge(
                            sales_df, sales_forecast, on="ds", how="left")
                        # ============================================================
                        # PROPHET METRICS FOR PROMOTION ANALYSIS
                        # ============================================================
                        # Get visits data for the same period
                        sales_promo_period = actual_predicted_sales_df[
                            (actual_predicted_sales_df["ds"] >= campaign_start) &
                            (actual_predicted_sales_df["ds"] <= campaign_end)
                        ]
                        sales_post_promo = actual_predicted_sales_df[
                            actual_predicted_sales_df["ds"] > campaign_end
                        ]
                        
                        actual_sales_total = sales_promo_period["y"].sum()
                        predicted_sales_total = sales_promo_period["yhat"].sum()

                        post_actual_sales_total = sales_post_promo["y"].sum()
                        post_predicted_sales_total = sales_post_promo["yhat"].sum()
                        
                        incremental_net_sales_prophet = actual_sales_total - predicted_sales_total
                        post_incremantal_net_sales_prophet = post_actual_sales_total - post_predicted_sales_total
                        
                        if predicted_sales_total and predicted_sales_total != 0:
                            net_sales_change_prophet = (
                                (actual_sales_total - predicted_sales_total) / predicted_sales_total) * 100
                        else:
                            net_sales_change_prophet = 0
                            st.warning(
                                "Predicted sales total is zero; setting Net Sales Change to 0.")
        
                        # ============================================================
                        # ROI BASED ON PROPHET METRICS
                        # ============================================================
                        # Use incremental net sales derived from Prophet (actual - predicted)
                        # and the discount cost from during-promo period in the main df
                        try:
                            discount_cost_prophet = total_discount_amount
                            if discount_cost_prophet > 0:
                                roi_ratio_prophet = (incremental_net_sales_prophet - discount_cost_prophet) / discount_cost_prophet
                            else:
                                roi_ratio_prophet = None
                                use_prophet_roi = False
                        except Exception as e:
                            st.warning(f"Could not calculate Prophet ROI: {e}")
                    else:
                        use_prophet_roi = False
                    
                    # Define periods
                    before_df, during_df, after_df = data_processing.get_before_during_after_df(
                        df_redeemed,
                        start_date,
                        end_date
                    )
                    if not before_df.empty:
                        before_start = start_date - \
                            pd.Timedelta(days=comparison_days)
                        before_df = before_df[before_df["ds"] >= before_start]
                        comparison_period_label = f"Last {comparison_days} Days"
                    else:
                        comparison_period_label = "Before"
                    if not after_df.empty:
                        after_end = end_date + \
                            pd.Timedelta(days=comparison_days)
                        after_df = after_df[after_df["ds"] <= after_end]
                    before_days, during_days, after_days = data_processing.get_before_during_after_days(
                        start_date,
                        end_date,
                        comparison_days
                    )
        
                    before_metrics = hlp.period_metrics(
                        "Before", before_df, before_days) if not before_df.empty else {}
                    during_metrics = hlp.period_metrics(
                        "During", during_df, during_days)
                    after_metrics = hlp.period_metrics(
                        "After", after_df, after_days) if not after_df.empty else {}
        
                    # ROI calculations (using NET sales for ROI)
                    roi_metrics = {}
        
                    # Calculate net sales metrics for ROI
                    before_net_total = before_metrics.get("total_net_sales", 0)
                    during_net_total = during_metrics.get("total_net_sales", 0)
                    after_net_total = after_metrics.get("total_net_sales", 0)
                    before_net_sales_per_day = before_net_total / \
                        before_days if before_days > 0 else 0
                    during_net_sales_per_day = during_net_total / \
                        during_days if during_days > 0 else 0
                    after_net_sales_per_day = after_net_total / \
                        after_days if after_days > 0 else 0
                    
                    incremental_net_sales_per_day = during_net_sales_per_day - before_net_sales_per_day
                    after_incremental_sales = (after_net_sales_per_day - during_net_sales_per_day) * after_days
                    
                    total_incremental_net_sales = incremental_net_sales_per_day * promo_duration
                    promotion_cost = total_discount_amount
                    if promotion_cost > 0:
                        # Net sales ROI
                        roi_ratio = (total_incremental_net_sales - promotion_cost) / promotion_cost
                        roi_percentage = (roi_ratio - 1.0) * 100
                    else:
                        roi_ratio, roi_percentage = (np.nan,) * 2
                    
                    if use_prophet_roi:
                        roi_metrics = {
                            "discount_cost": promotion_cost,
                            "during_incremental_sales": incremental_net_sales_prophet,
                            "after_incremental_sales": post_incremantal_net_sales_prophet,
                            "roi_ratio": roi_ratio_prophet,
                            "avg_discount_amount_percent": avg_discount_amount
                        }
                    else:
                        roi_metrics = {
                            "discount_cost": promotion_cost,
                            "during_incremental_sales": total_incremental_net_sales,
                            "after_incremental_sales": after_incremental_sales,
                            "roi_ratio": roi_ratio,
                            "avg_discount_amount_percent": avg_discount_amount
                        }
                    safe_redeemable_name = data_query.get_full_redeemable_name(
                        campaign_id, redeemable_id, session)
                    # Compile all metrics for this campaign
                    campaign_data = {
                        "campaign_id": campaign_id,
                        "campaign_name": safe_campaign_name,
                        "redeemable_id": redeemable_id,
                        "redeemable_name": safe_redeemable_name,
                        "campaign_type": campaign_type,
                        "campaign_category": campaign_category,
                        "campaign_strategy": campaign_strategy,
                        "brand_name": brand_name,
                        "start_date": start_promo,
                        "end_date": end_promo,
                        "promo_duration_days": promo_duration,
                        "users_offered": user_count,
                        "total_redemptions": total_redemptions,
                        "redemption_rate_pct": redemption_rate,
                        "before_period_check_redeemed": before_ticket_redeemed,
                        "during_period_check_redeemed": during_ticket_redeemed,
                        "after_period_check_redeemed": after_ticket_redeemed,
                        "before_period_check_offered": before_ticket_offered,
                        "during_period_check_offered": during_ticket_offered,
                        "after_period_check_offered": after_ticket_offered,
                        "before_redeemed_visits_per_person": before_visits_person_redeemed,
                        "during_redeemed_visits_per_person": during_visits_person_redeemed,
                        "after_redeemed_visits_per_person": after_visits_person_redeemed,
                        "before_offered_visits_per_person": before_visits_person_offered,
                        "during_offered_visits_per_person": during_visits_person_offered,
                        "after_offered_visits_per_person": after_visits_person_offered,
                    }
                        
                    # Add ROI metrics
                    campaign_data.update(roi_metrics)
                else:
                    st.warning(f"No data for redeemers in campaign {campaign_id}.")
                    campaign_data = {
                            "campaign_id": campaign_id,
                            "redeemable_id": redeemable_id,
                            "brand_name": brand_name,
                            "campaign_name": safe_campaign_name,
                            "redeemable_name": safe_redeemable_name,
                            "campaign_type": campaign_type,
                            "campaign_category": campaign_category,
                            "campaign_strategy": campaign_strategy,
                            "start_date": start_promo,
                            "end_date": end_promo,
                            "promo_duration_days": promo_duration,
                            "users_offered": user_count,
                            "total_redemptions": total_redemptions,
                            "redemption_rate_pct": redemption_rate,
                        }
                     
                all_campaign_data.append(campaign_data)
    if temp_table_name:
        try:
            session.sql(
                f"DROP TABLE IF EXISTS {temp_table_name}").collect()
        except Exception as e:
            st.error(
                f"Failed to clean up temporary table {temp_table_name}: {str(e)}")
            raise e
    # Convert to DataFrame
    if all_campaign_data:                    
        results_df = pd.DataFrame(all_campaign_data)
        results_df["start_date"] = pd.to_datetime(results_df["start_date"], errors="coerce")
        results_df["end_date"] = pd.to_datetime(results_df["end_date"], errors="coerce")
        # Sort by ROI if available, otherwise by end date
        if "roi_ratio" in results_df.columns:
            results_df = results_df.sort_values(
                "roi_ratio", ascending=False, na_position="last")
        else:
            results_df = results_df.sort_values("end_date", ascending=False)
        return results_df
    else:
        st.write("all_campaign_data is empty")
        return pd.DataFrame()  # Return empty dataframe if no data

def get_campaign_metrics_dataframe_cluster(
    session: Session,
    campaign_ids: Union[List[str], str, int],
    segments_list: List[str],
    sales_metric: str = "GROSS_SALES",
    min_training_days: int = 60,
    punchh_user_ids: Optional[List[str]] = None,
    include_user_breakdown: bool = True,
    comparison_time_period: Optional[int] = None,
    anomaly_dates=["2025-02-10", "2024-02-12", "2023-02-13"]
) -> pd.DataFrame:
    """
    Produce a comprehensive, non-visual metrics dataframe for one or more campaigns by cluster.

    Performs daily aggregation, cleans/normalizes fields, computes period-level
    metrics (Before/During/After), calculates absolute/percentage deltas, derives
    ROI (using *NET* sales where available), and optionally appends user-frequency
    breakdown statistics. Suitable for programmatic analysis and export.

    Parameters
    ----------
    session : snowflake.snowpark.Session
        Active Snowflake session for data retrieval.
    campaign_ids : list[str] | str | int
        Campaign identifier(s). A single value is accepted and coerced to a list.
    segments_list: List[str]
        List of clusters segments to be analyzed.
    punchh_user_ids : Optional[list[str]], optional
        If provided, restricts the analysis to these users (uses an IN filter). Default ``None``.
    include_user_breakdown : bool, optional
        If ``True``, fetches and merges user-frequency bucket metrics. Default ``True``.
    comparison_time_period : Optional[int], optional
        Size (days) of Before/After comparison windows. If ``None``, uses campaign duration.
        Default ``None``.
    anomaly_dates : list[str], optional
        Dates to interpolate due to known anomalies (YYYY-MM-DD). Default
        ``["2025-02-10", "2024-02-12", "2023-02-13"]``.

    Returns
    -------
    pandas.DataFrame
        A dataframe with one row per campaign containing:
        - Basic info: ID, name, type, category, strategy, dates, duration
        - User metrics: offered, redeemed, redemption rate
        - Period metrics: visits/sales/ticket/discount (Before/During/After)
        - Deltas: absolute and percentage vs *Before*
        - ROI metrics (net-based) when discount data is present
        - Frequency bucket columns when `include_user_breakdown=True`

    Notes
    -----
    - Future *END_DATE* values are truncated to *today*.
    - Known anomaly dates are interpolated.
    - Large user lists (>200k) can be optimized by constructing temp tables upstream.
    - Sorting preference: by `roi_ratio` descending when present, else by `end_date` descending.

    See Also
    --------
    analyze_promo_from_query : Visual single-campaign summary.
    analyze_campaigns : Adds Prophet forecasts and interactive visuals.

    Examples
    --------
    >>> df_metrics = get_campaign_metrics_dataframe(session, ["CMP_01", "CMP_02"])
    >>> df_metrics.columns.tolist()[:5]
    ['campaign_id', 'campaign_name', 'campaign_type', 'campaign_category', 'campaign_strategy']
    """
    if isinstance(campaign_ids, (int, str)):
        campaign_ids = [campaign_ids]
    try:
        clusters_dict = data_query.create_temp_cluster_segments(segments_list, session)
        clusters = data_query.get_clusters(session)
        clusters_list = sorted(clusters["CLUSTER"].unique().tolist())
    except Exception as e:
        st.error(f"Clusters not found: {str(e)}")
        return  None
    
    all_campaign_data = []
    for campaign_id in campaign_ids:

        temp_table_name = None
        # Build the user filter condition
        user_filter_condition = ""
        if punchh_user_ids:
            st.info(
                f"Filtering to {len(punchh_user_ids)} specific Punchh User IDs")
            if len(punchh_user_ids) > 200000:
                # Write punchh ids to temp table
                temp_table_name = f"TEMP_USER_FILTER_{random.randint(10000, 99999)}"
    
                user_df = session.create_dataframe(
                    [(uid,) for uid in punchh_user_ids],
                    schema=["PUNCHH_USER_ID"]
                )
                user_df.write.mode("overwrite").save_as_table(
                    temp_table_name, table_type="temporary")
    
                user_filter_condition = f"AND EXISTS (SELECT 1 FROM {temp_table_name} t WHERE t.PUNCHH_USER_ID = o.PUNCHH_USER_ID)"
            else:
                user_ids_str = "', '".join(str(uid)
                                           for uid in punchh_user_ids)
                user_filter_condition = f"AND o.PUNCHH_USER_ID IN ('{user_ids_str}')"

        redeemables_campaign = data_query.get_redeemables_for_campaign(
            session, campaign_id)
        brand_name = data_query.get_brand_name(session, campaign_id)
        # Campaign name
        safe_campaign_name = data_query.get_full_campaign_name(
            campaign_id, session)

        for redeemable_id in redeemables_campaign:
            safe_redeemable_name = data_query.get_full_redeemable_name(
                campaign_id, redeemable_id, session)
            redeemable_condition = redeemable_id
    
            promo_duration, start_promo, end_promo = data_query.get_campaign_duration(
                campaign_id,
                redeemable_condition,
                session
            )
            comparison_days = data_processing.get_comparision_days(
                promo_duration, comparison_time_period
            )
            query = data_query.construct_full_campaign_query(
                campaign_id,
                brand_name,
                user_filter_condition,
                redeemable_condition
            )
    
            try:
                df_all = session.sql(query).to_pandas()

                # Split EA_CAMPAIGN_NAME back into individual columns
                if "EA_CAMPAIGN_NAME" in df_all.columns:
                    split_cols = df_all["EA_CAMPAIGN_NAME"].str.split(
                        "_", expand=True)
                    if split_cols.shape[1] >= 4:
                        df_all["CAMPAIGN_NAME_CLEAN"] = split_cols[0].str.strip()
                        df_all["CAMPAIGN_TYPE"] = split_cols[1].replace(
                            "", "Unknown Type")
                        df_all["CAMPAIGN_CATEGORY"] = split_cols[2].replace(
                            "", "Unknown Category")
                        df_all["CAMPAIGN_STRATEGY"] = split_cols[3].replace(
                            "", "Unknown Strategy")
                    else:
                        df_all["CAMPAIGN_NAME_CLEAN"] = df_all["EA_CAMPAIGN_NAME"]
                        df_all["CAMPAIGN_TYPE"] = "Unknown Type"
                        df_all["CAMPAIGN_CATEGORY"] = "Unknown Category"
                        df_all["CAMPAIGN_STRATEGY"] = "Unknown Strategy"
                for col, default in [
                    ("CAMPAIGN_TYPE", "Unknown Type"),
                    ("CAMPAIGN_CATEGORY", "Unknown Category"),
                    ("CAMPAIGN_STRATEGY", "Unknown Strategy")
                ]:
                    df_all.loc[df_all[col].astype(str).str.strip().isin(
                        ["", "_", "None", "nan"]), col] = default
                if df_all.empty:
                    continue
            except Exception as e:
                st.error(f"{e}")
                continue

            for cluster_id in clusters_list:

                df = df_all.copy()
                cluster_users = clusters[clusters["CLUSTER"]==cluster_id]
                df = pd.merge(df,cluster_users, on = "PUNCHH_USER_ID", how = "inner")

                if len(df)>0:

                    USE_CONTROL_GROUP = False
                    control_exists, control_group_df = data_query.get_control_group_cluster(
                        campaign_id, 
                        session, 
                        cluster_id,
                        user_filter_condition)
                    if control_exists:
                        USE_CONTROL_GROUP = True
                        control_group_metrics_df = data_processing.get_control_group_metrics(
                            control_group_df,
                            brand_name,
                            session
                        ).to_pandas()

                    # Get user count and redemption metrics WITH FREQUENCY BREAKDOWN
                    if include_user_breakdown:
                        count_query = data_query.construct_user_breakdown_query_cluster(
                            campaign_id,
                            brand_name,
                            user_filter_condition,
                            cluster_id,
                        )
                        user_breakdown_df = session.sql(count_query).to_pandas()
                    else:
                        user_breakdown_df = pd.DataFrame()
                    # Display users offered, redeemed, and redemption rate
                    user_count_df = data_query.construct_count_query_cluster(
                        session,
                        campaign_id,
                        brand_name,
                        user_filter_condition,
                        redeemable_condition,
                        cluster_id,
                    ).collect()
                    user_count = user_count_df[0]["USER_COUNT"]
                    redeemed_users = user_count_df[0]["REDEEMED_USERS"]
                    redemption_rate = user_count_df[0]["REDEMPTION_RATE_PCT"]
                    total_redemptions = user_count_df[0]["TOTAL_REDEMPTIONS"]

                    discount_amount_query = data_query.get_discount_amounts_loyalty_redemption_query_cluster(
                        campaign_id,
                        user_filter_condition,
                        redeemable_condition,
                        cluster_id,
                    )
                    try:
                        discount_df = session.sql(discount_amount_query).to_pandas()
                        if discount_df.empty:
                            st.error(f"No discount data found for cluster {cluster_id}")
                            continue
                    except Exception as e:
                        st.error(
                                f"Error executing discount query for cluster {cluster_id}: {e}")
                        continue

                    total_discount_amount = discount_df.loc[0, "DISCOUNT_AMOUNT"]
                    total_net_sales_amount = discount_df.loc[0, "NET_SALES_AMOUNT"]
            
                    avg_discount_amount = (total_discount_amount / (total_net_sales_amount +
                                                                    total_discount_amount)) * 100 if total_net_sales_amount > 0 else 0
            
                    # Data preparation
                    df.rename(columns={"DS": "ds"}, inplace=True)
                    df["ds"] = pd.to_datetime(df["ds"], errors="coerce")
            
                    if USE_CONTROL_GROUP:
                        control_group_metrics_df.rename(
                            columns={"DS": "ds"}, inplace=True)
                        control_group_metrics_df["ds"] = pd.to_datetime(
                            control_group_metrics_df["ds"], errors="coerce")
            
                    df["START_DATE"] = pd.to_datetime(
                        df["START_DATE"], errors="coerce")
                    df["END_DATE"] = pd.to_datetime(df["END_DATE"], errors="coerce")
                    today = pd.Timestamp.now().normalize()
                    df["END_DATE"] = df["END_DATE"].fillna(
                        pd.Timestamp(datetime.today()))
                    # Handle future end dates
                    future_end_dates = df["END_DATE"] > today
                    if future_end_dates.any():
                        df.loc[future_end_dates, "END_DATE"] = today
                        df = df[df["ds"] <= today].copy()
            
                    # Get aggregated data for redeemed vs not redeemed customers
                    df_redeemed = (
                        df[df['IS_REDEEMED']].groupby("ds", as_index=False)
                        .agg({
                            "VISITS": "sum",
                            "GROSS_SALES": "sum",
                            "NET_SALES": "sum",
                            "CAMPAIGN_ID": "first",
                            "CAMPAIGN_NAME": "first",
                            "EA_CAMPAIGN_NAME": "first",
                            "CAMPAIGN_FULL_NAME": "first",
                            "START_DATE": "min",
                            "END_DATE": "max"
                        })
                        .sort_values("ds")
                    )
            
                    df_not_redeemed = (
                        df[~df['IS_REDEEMED']].groupby("ds", as_index=False)
                        .agg({
                            "VISITS": "sum",
                            "GROSS_SALES": "sum",
                            "NET_SALES": "sum",
                            "CAMPAIGN_ID": "first",
                            "CAMPAIGN_NAME": "first",
                            "EA_CAMPAIGN_NAME": "first",
                            "CAMPAIGN_FULL_NAME": "first",
                            "START_DATE": "min",
                            "END_DATE": "max"
                        })
                        .sort_values("ds")
                    )
            
                    # Aggregate by day
                    df = (
                        df.groupby("ds", as_index=False)
                        .agg({
                            "VISITS": "sum",
                            "GROSS_SALES": "sum",
                            "NET_SALES": "sum",
                            "CAMPAIGN_ID": "first",
                            "CAMPAIGN_NAME": "first",
                            "EA_CAMPAIGN_NAME": "first",
                            "CAMPAIGN_TYPE": "first",
                            "CAMPAIGN_CATEGORY": "first",
                            "CAMPAIGN_STRATEGY": "first",
                            "CAMPAIGN_FULL_NAME": "first",
                            "START_DATE": "min",
                            "END_DATE": "max"
                        })
                        .sort_values("ds")
                    )
                    # Get campaign info
            
                    campaign_name = df["EA_CAMPAIGN_NAME"].iloc[0]
                    campaign_type = df["CAMPAIGN_TYPE"].iloc[0]
                    campaign_category = df["CAMPAIGN_CATEGORY"].iloc[0]
                    campaign_strategy = df["CAMPAIGN_STRATEGY"].iloc[0]
                    start_date = df["START_DATE"].iloc[0]
                    end_date = df["END_DATE"].iloc[0]
            
                    for date in anomaly_dates:
                        # Handle FBDs anomalies
                        df = data_processing.interpolate_from_surrounding_values(
                            df,
                            anomaly_date=date,
                            date_col="ds",
                            numeric_cols=["VISITS", "GROSS_SALES", "NET_SALES"]
                        )
                        df_redeemed = data_processing.interpolate_from_surrounding_values(
                            df_redeemed,
                            anomaly_date=date,
                            date_col="ds",
                            numeric_cols=["VISITS", "GROSS_SALES", "NET_SALES"]
                        )
                        df_not_redeemed = data_processing.interpolate_from_surrounding_values(
                            df_not_redeemed,
                            anomaly_date=date,
                            date_col="ds",
                            numeric_cols=["VISITS", "GROSS_SALES", "NET_SALES"]
                        )
                        if USE_CONTROL_GROUP:
                            control_group_metrics_df = data_processing.interpolate_from_surrounding_values(
                                control_group_metrics_df,
                                anomaly_date=date,
                                date_col="ds",
                                numeric_cols=["VISITS", "GROSS_SALES", "NET_SALES"]
                            )
                    non_redeemed_users = user_count - redeemed_users
                    if len(df_redeemed) > 0:
                        before_ticket_redeemed, during_ticket_redeemed, after_ticket_redeemed = get_before_during_after_check(
                            df_redeemed,
                            campaign=campaign_id,
                            redeemable=redeemable_id,
                            sales_metric=sales_metric,
                        )
                    else:
                        before_ticket_redeemed = None
                        during_ticket_redeemed = None
                        after_ticket_redeemed = None
                        
                    before_ticket_offered, during_ticket_offered, after_ticket_offered = get_before_during_after_check(
                        df,
                        campaign=campaign_id,
                        redeemable=redeemable_id,
                        sales_metric=sales_metric,
                    )
                    if USE_CONTROL_GROUP:

                        summary_df = {
                            "campaign_id": campaign_id,
                            "cluster_id": cluster_id,
                            "cluster_name": clusters_dict[cluster_id],
                            "redeemable_id": redeemable_id,
                            "brand_name": brand_name,
                            "campaign_name": campaign_name,
                            "redeemable_name": safe_redeemable_name,
                            "campaign_type": campaign_type,
                            "campaign_category": campaign_category,
                            "campaign_strategy": campaign_strategy,
                            "start_date": start_date,
                            "end_date": end_date,
                            "promo_duration_days": promo_duration,
                            "users_offered": user_count,
                            "control_group_size": control_group_df.count(),
                            "redemption_rate_pct": redemption_rate,
                            "total_redemptions": total_redemptions,
                            "before_period_check_redeemed": before_ticket_redeemed,
                            "during_period_check_redeemed": during_ticket_redeemed,
                            "after_period_check_redeemed": after_ticket_redeemed,
                            "before_period_check_offered": before_ticket_offered,
                            "during_period_check_offered": during_ticket_offered,
                            "after_period_check_offered": after_ticket_offered
                        }
                        metrics_df = analyze_control_group_campaign(
                            df,
                            user_count,
                            df_redeemed,
                            redeemed_users,
                            df_not_redeemed,
                            non_redeemed_users,
                            control_group_metrics_df,
                            control_group_df.count(),
                            campaign_id,
                            redeemable_id,
                            total_discount_amount,
                            total_net_sales_amount,
                            comparison_time_period,
                            session,
                            sales_metric=sales_metric,
                            show_charts=False
                        )
                        summary_df.update(metrics_df)
                        all_campaign_data.append(summary_df)
                    else:
                        if len(df_redeemed) > 0:

                            # Visits metrics
                            before_visits_person_redeemed, during_visits_person_redeemed, after_visits_person_redeemed = get_before_during_after_visits_person(
                                df_redeemed,
                                campaign=campaign_id,
                                redeemable=redeemable_id,
                                user_count=redeemed_users,
                            )
                            before_visits_person_offered, during_visits_person_offered, after_visits_person_offered = get_before_during_after_visits_person(
                                df,
                                campaign=campaign_id,
                                redeemable=redeemable_id,
                                user_count=user_count,
                            )
                            # Prophet Analysis
                            sales_df = df_redeemed.copy()
                            all_days = pd.date_range(
                                sales_df["ds"].min(), sales_df["ds"].max())
                            sales_df = sales_df.set_index("ds").reindex(all_days).fillna(
                                0).reset_index().rename(columns={"index": "ds"})
                            campaign_start = sales_df["START_DATE"].replace(
                                {0: pd.NaT}).infer_objects(copy=False).min()
                            campaign_end = sales_df["END_DATE"].replace(
                                {0: pd.NaT}).infer_objects(copy=False).max()
                            # Choose which sales metric to use for Prophet analysis
                
                            sales_df.rename(columns={sales_metric: "y"}, inplace=True)
                
                            sales_forecast = fcst.run_prophet_analysis(
                                sales_df,
                                campaign_start,
                                campaign_end,
                                min_training_days
                            )
                            roi_ratio_prophet, net_sales_change_prophet, discount_cost_prophet, incremental_net_sales_prophet = (
                                np.nan,) * 4
                            if sales_forecast is not None:
                                use_prophet_roi = True
                                # Combine actuals and forecasts
                                actual_predicted_sales_df = pd.merge(
                                    sales_df, sales_forecast, on="ds", how="left")
                                # ============================================================
                                # PROPHET METRICS FOR PROMOTION ANALYSIS
                                # ============================================================
                                # Get visits data for the same period
                                sales_promo_period = actual_predicted_sales_df[
                                    (actual_predicted_sales_df["ds"] >= campaign_start) &
                                    (actual_predicted_sales_df["ds"] <= campaign_end)
                                ]
                                sales_post_promo = actual_predicted_sales_df[
                                    actual_predicted_sales_df["ds"] > campaign_end
                                ]
                                
                                actual_sales_total = sales_promo_period["y"].sum()
                                predicted_sales_total = sales_promo_period["yhat"].sum()

                                post_actual_sales_total = sales_post_promo["y"].sum()
                                post_predicted_sales_total = sales_post_promo["yhat"].sum()
                                
                                incremental_net_sales_prophet = actual_sales_total - predicted_sales_total
                                post_incremantal_net_sales_prophet = post_actual_sales_total - post_predicted_sales_total
                                
                                if predicted_sales_total and predicted_sales_total != 0:
                                    net_sales_change_prophet = (
                                        (actual_sales_total - predicted_sales_total) / predicted_sales_total) * 100
                                else:
                                    net_sales_change_prophet = 0
                                    st.warning(
                                        "Predicted sales total is zero; setting Net Sales Change to 0.")
                
                                # ============================================================
                                # ROI BASED ON PROPHET METRICS
                                # ============================================================
                                # Use incremental net sales derived from Prophet (actual - predicted)
                                # and the discount cost from during-promo period in the main df
                                try:
                                    discount_cost_prophet = total_discount_amount
                                    if discount_cost_prophet > 0:
                                        roi_ratio_prophet = (incremental_net_sales_prophet - discount_cost_prophet) / discount_cost_prophet
                                    else:
                                        roi_ratio_prophet = None
                                        use_prophet_roi = False
                                except Exception as e:
                                    st.warning(f"Could not calculate Prophet ROI: {e}")
                            else:
                                use_prophet_roi = False
                            
                            # Define periods
                            before_df, during_df, after_df = data_processing.get_before_during_after_df(
                                df_redeemed,
                                start_date,
                                end_date
                            )
                            if not before_df.empty:
                                before_start = start_date - \
                                    pd.Timedelta(days=comparison_days)
                                before_df = before_df[before_df["ds"] >= before_start]
                                comparison_period_label = f"Last {comparison_days} Days"
                            else:
                                comparison_period_label = "Before"
                            if not after_df.empty:
                                after_end = end_date + \
                                    pd.Timedelta(days=comparison_days)
                                after_df = after_df[after_df["ds"] <= after_end]
                            before_days, during_days, after_days = data_processing.get_before_during_after_days(
                                start_date,
                                end_date,
                                comparison_days
                            )
                
                            before_metrics = hlp.period_metrics(
                                "Before", before_df, before_days) if not before_df.empty else {}
                            during_metrics = hlp.period_metrics(
                                "During", during_df, during_days)
                            after_metrics = hlp.period_metrics(
                                "After", after_df, after_days) if not after_df.empty else {}
                
                            # ROI calculations (using NET sales for ROI)
                            roi_metrics = {}
                
                            # Calculate net sales metrics for ROI
                            before_net_total = before_metrics.get("total_net_sales", 0)
                            during_net_total = during_metrics.get("total_net_sales", 0)
                            after_net_total = after_metrics.get("total_net_sales", 0)
                            before_net_sales_per_day = before_net_total / \
                                before_days if before_days > 0 else 0
                            during_net_sales_per_day = during_net_total / \
                                during_days if during_days > 0 else 0
                            after_net_sales_per_day = after_net_total / \
                                after_days if after_days > 0 else 0
                            
                            incremental_net_sales_per_day = during_net_sales_per_day - before_net_sales_per_day
                            after_incremental_sales = (after_net_sales_per_day - during_net_sales_per_day) * after_days
                            
                            total_incremental_net_sales = incremental_net_sales_per_day * promo_duration
                            promotion_cost = total_discount_amount
                            if promotion_cost > 0:
                                # Net sales ROI
                                roi_ratio = (total_incremental_net_sales - promotion_cost) / promotion_cost
                                roi_percentage = (roi_ratio - 1.0) * 100
                            else:
                                roi_ratio, roi_percentage = (np.nan,) * 2

                            if use_prophet_roi:
                                roi_metrics = {
                                    "discount_cost": promotion_cost,
                                    "during_incremental_sales": incremental_net_sales_prophet,
                                    "after_incremental_sales": post_incremantal_net_sales_prophet,
                                    "roi_ratio": roi_ratio_prophet,
                                    "avg_discount_amount_percent": avg_discount_amount
                                }
                            else:
                                roi_metrics = {
                                    "discount_cost": promotion_cost,
                                    "during_incremental_sales": total_incremental_net_sales,
                                    "after_incremental_sales": after_incremental_sales,
                                    "roi_ratio": roi_ratio,
                                    "avg_discount_amount_percent": avg_discount_amount
                                }
                            safe_redeemable_name = data_query.get_full_redeemable_name(
                                campaign_id, redeemable_id, session)
                            # Compile all metrics for this campaign
                            campaign_data = {
                                "campaign_id": campaign_id,
                                "cluster_id": cluster_id,
                                "cluster_name": clusters_dict[cluster_id],
                                "redeemable_id": redeemable_id,
                                "brand_name": brand_name,
                                "campaign_name": safe_campaign_name,
                                "redeemable_name": safe_redeemable_name,
                                "campaign_type": campaign_type,
                                "campaign_category": campaign_category,
                                "campaign_strategy": campaign_strategy,
                                "start_date": start_promo,
                                "end_date": end_promo,
                                "promo_duration_days": promo_duration,
                                "users_offered": user_count,
                                "total_redemptions": total_redemptions,
                                "redemption_rate_pct": redemption_rate,
                                "before_period_check_redeemed": before_ticket_redeemed,
                                "during_period_check_redeemed": during_ticket_redeemed,
                                "after_period_check_redeemed": after_ticket_redeemed,
                                "before_period_check_offered": before_ticket_offered,
                                "during_period_check_offered": during_ticket_offered,
                                "after_period_check_offered": after_ticket_offered,
                                "before_redeemed_visits_per_person": before_visits_person_redeemed,
                                "during_redeemed_visits_per_person": during_visits_person_redeemed,
                                "after_redeemed_visits_per_person": after_visits_person_redeemed,
                                "before_offered_visits_per_person": before_visits_person_offered,
                                "during_offered_visits_per_person": during_visits_person_offered,
                                "after_offered_visits_per_person": after_visits_person_offered,
                            }
                                
                            # Add ROI metrics
                            campaign_data.update(roi_metrics)                        

                        else:
                            st.warning(f"No data for redeemers in cluster {cluster_id} of campaign {campaign_id}.")
                            campaign_data = {
                                "campaign_id": campaign_id,
                                "cluster_id": cluster_id,
                                "cluster_name": clusters_dict[cluster_id],
                                "redeemable_id": redeemable_id,
                                "brand_name": brand_name,
                                "campaign_name": safe_campaign_name,
                                "redeemable_name": safe_redeemable_name,
                                "campaign_type": campaign_type,
                                "campaign_category": campaign_category,
                                "campaign_strategy": campaign_strategy,
                                "start_date": start_promo,
                                "end_date": end_promo,
                                "promo_duration_days": promo_duration,
                                "users_offered": user_count,
                                "total_redemptions": total_redemptions,
                                "redemption_rate_pct": redemption_rate,
                            }
                            
                        all_campaign_data.append(campaign_data)
    if temp_table_name:
        try:
            session.sql(
                f"DROP TABLE IF EXISTS {temp_table_name}").collect()
        except Exception as e:
            st.error(
                f"Failed to clean up temporary table {temp_table_name}: {str(e)}")
            raise e
    # Convert to DataFrame
    if all_campaign_data:                    
        results_df = pd.DataFrame(all_campaign_data)
        results_df["start_date"] = pd.to_datetime(results_df["start_date"], errors="coerce")
        results_df["end_date"] = pd.to_datetime(results_df["end_date"], errors="coerce")
        # Sort by ROI if available, otherwise by end date
        if "roi_ratio" in results_df.columns:
            results_df = results_df.sort_values(
                "roi_ratio", ascending=False, na_position="last")
        else:
            results_df = results_df.sort_values("end_date", ascending=False)
        return results_df
    else:
        st.write("all_campaign_data is empty")
        return pd.DataFrame()  # Return empty dataframe if no data


def analyze_control_group_campaign(
    df,
    offer_count,
    redeem_df,
    redeem_user_count,
    non_redeem_df,
    non_redeem_user_count,
    control_df,
    control_user_count,
    campaign_id,
    redeemable_id,
    total_discount_amount,
    total_net_sales_amount,
    comparison_time_period,
    session,
    before_ticket_redeemed=None,
    during_ticket_redeemed=None,
    after_ticket_redeemed=None,
    before_ticket_offered=None,
    during_ticket_offered=None,
    after_ticket_offered=None,    
    sales_metric="GROSS_SALES",
    show_charts=True,
    limit_metrics=True
):
    df = data_processing.prepare_date_columns(df)
    redeem_df = data_processing.prepare_date_columns(redeem_df)
    non_redeem_df = data_processing.prepare_date_columns(non_redeem_df)

    sales_col = hlp.resolve_sales_col(df, sales_metric)
    start_promo = df["START_DATE"].iloc[0]
    end_promo = df["END_DATE"].iloc[0]

    before_df, during_df, after_df = data_processing.get_before_during_after_df(
        df,
        start_promo,
        end_promo
    )

    before_redeem_df, during_redeem_df, after_redeem_df = data_processing.get_before_during_after_df(
        redeem_df,
        start_promo,
        end_promo
    )

    before_non_redeem_df, during_non_redeem_df, after_non_redeem_df = data_processing.get_before_during_after_df(
        non_redeem_df,
        start_promo,
        end_promo
    )

    before_control_df, during_control_df, after_control_df = data_processing.get_before_during_after_df(
        control_df,
        start_promo,
        end_promo
    )

    promo_duration, _, _ = data_query.get_campaign_duration(
        campaign_id,
        redeemable_id,
        session
    )
    comparison_days = data_processing.get_comparision_days(
        promo_duration,
        comparison_time_period
    )

    if not before_df.empty and not before_control_df.empty:
        before_start = start_promo - pd.Timedelta(days=comparison_days)

        before_redeem_df = before_redeem_df[before_redeem_df["ds"]
                                            >= before_start]
        before_non_redeem_df = before_non_redeem_df[before_non_redeem_df["ds"] >= before_start]
        before_df = before_df[before_df["ds"] >= before_start]
        before_control_df = before_control_df[before_control_df["ds"]
                                              >= before_start]

    if not after_df.empty and not after_control_df.empty:
        after_end = end_promo + pd.Timedelta(days=comparison_days)

        after_redeem_df = after_redeem_df[after_redeem_df["ds"] <= after_end]
        after_non_redeem_df = after_non_redeem_df[after_non_redeem_df["ds"] <= after_end]
        after_df = after_df[after_df["ds"] <= after_end]
        after_control_df = after_control_df[after_control_df["ds"] <= after_end]

    # Metric calculation
    promotion_cost = total_discount_amount
    avg_discount_amount = (total_discount_amount / (total_net_sales_amount +
                                                    total_discount_amount)) * 100 if total_net_sales_amount > 0 else 0

    redeem_metrics = data_processing.get_summary_control_group_metrics(
        before_redeem_df,
        during_redeem_df,
        after_redeem_df,
        during_control_df,
        after_control_df,
        redeem_user_count,
        control_user_count,
        sales_col,
        promotion_cost,
        avg_discount_amount
    )

    non_redeem_metrics = data_processing.get_summary_control_group_metrics(
        during_non_redeem_df,
        during_non_redeem_df,
        after_non_redeem_df,
        during_control_df,
        after_control_df,
        non_redeem_user_count,
        control_user_count,
        sales_col,
        promotion_cost,
        avg_discount_amount
    )

    population_metrics = data_processing.get_summary_control_group_metrics(
        before_df,
        during_df,
        after_df,
        during_control_df,
        after_control_df,
        offer_count,
        control_user_count,
        sales_col,
        promotion_cost,
        avg_discount_amount
    )

    during_incremental_sales = redeem_metrics["during_incremental_sales"]
    after_incremental_sales = redeem_metrics["after_incremental_sales"]
    roi_ratio = redeem_metrics["roi_ratio"]

    delta_discount_cost = redeem_metrics["delta_discount_cost"]
    during_control_discount_cost = redeem_metrics["during_control_discount_cost"]

    treatement_avg_discount_percent = redeem_metrics["treatment_avg_discount_percent"]
    control_avg_discount_percent = redeem_metrics["control_avg_discount_percent"]

    if show_charts:
        c1, c2, c3 = st.columns(3)
        c1.metric("Before Period Average Ticket Redeemed", f"${before_ticket_redeemed:.2f}")
        c2.metric("During Period Average Ticket Redeemed", f"${during_ticket_redeemed:.2f}")
        c3.metric("After Period Average Ticket Redeemed", f"${after_ticket_redeemed:.2f}")

        c1, c2, c3 = st.columns(3)
        c1.metric("Before Period Average Ticket Offered", f"${before_ticket_offered:.2f}")
        c2.metric("During Period Average Ticket Offered", f"${during_ticket_offered:.2f}")
        c3.metric("After Period Average Ticket_Offered", f"${after_ticket_offered:.2f}")
        
        col1, col2, col3 = st.columns(3)
        col1.metric(
            "Discount ROI",
            f"{roi_ratio:.2f}x"
        )
        col2.metric(
            "Incremental Sales (During)",
            f"${during_incremental_sales:,.0f}",
        )
        col3.metric(
            "Incremental Sales (After)",
            f"${after_incremental_sales:,.0f}",
        )

        col1, col2, col3 = st.columns(3)
        col1.metric(
            "Discount Cost",
            f"${delta_discount_cost:,.0f}",
        )
        col2.metric(
            "Treatment Average Discount(%)",
            f"{treatement_avg_discount_percent * 100:.2f}%"
        )
        col3.metric(
            "Control Average Discount(%)",
            f"{control_avg_discount_percent * 100:.2f}%"
        )
        col1, col2, col3 = st.columns(3)
        col1.metric(
            "Before Visits/Person Redeemed",
            f"{redeem_metrics['treatment_before_visits']/redeem_user_count:,.2f}"
        )
        col2.metric(
            "During Visits/Person Redeemed",
            f"{redeem_metrics['treatment_during_visits']/redeem_user_count:.2f}"
        )
        col3.metric(
            "After Visits/Person Redeemed",
            f"{redeem_metrics['treatment_after_visits']/redeem_user_count:.2f}"
        ) 
        col1, col2, col3 = st.columns(3)
        col1.metric(
            "Before Visits/Person Offered",
            f"{population_metrics['treatment_before_visits']/offer_count:,.2f}"
        )
        col2.metric(
            "During Visits/Person Offered",
            f"{population_metrics['treatment_during_visits']/offer_count:.2f}"
        )
        col3.metric(
            "After Visits/Person Offered",
            f"{population_metrics['treatment_after_visits']/offer_count:.2f}"
        ) 
        
    safe_campaign_name = data_query.get_full_campaign_name(
        campaign_id, session)
    safe_redeemable_name = data_query.get_full_redeemable_name(
        campaign_id, redeemable_id, session)

    fig, axes = plt.subplots(3, 1, figsize=(8, 8))
    axes_list = [axes[0], axes[1], axes[2]]

    if show_charts:
        for i, label in enumerate(["VISITS", sales_col, "ticket"]):
            current_ax = axes_list[i]
            viz.plot_control_group_visual(
                num_redeemed=redeem_user_count,
                num_control=control_user_count,
                ax=current_ax,
                before_df=before_redeem_df.copy(),
                during_df=during_redeem_df.copy(),
                after_df=after_redeem_df.copy(),
                before_control_df=before_control_df.copy(),
                during_control_df=during_control_df.copy(),
                after_control_df=after_control_df.copy(),
                label=label,
                sales_col=sales_col,
                start_promo=start_promo,
                end_promo=end_promo,
                campaign_name=safe_campaign_name,
                redeemable_name=safe_redeemable_name,
                normalization_num="population"
            )

        plt.tight_layout()
        st.pyplot(fig)
        plt.close()

        with st.expander("Population vs Control"):
            fig, axes = plt.subplots(3, 1, figsize=(8, 8))
            axes_list = [axes[0], axes[1], axes[2]]
            st.markdown("## Population vs Control Group")
            for i, label in enumerate(["VISITS", sales_col, "ticket"]):
                current_ax = axes_list[i]
                viz.plot_control_group_visual(
                    num_redeemed=offer_count,
                    num_control=control_user_count,
                    ax=current_ax,
                    before_df=before_df.copy(),
                    during_df=during_df.copy(),
                    after_df=after_df.copy(),
                    before_control_df=before_control_df.copy(),
                    during_control_df=during_control_df.copy(),
                    after_control_df=after_control_df.copy(),
                    label=label,
                    sales_col=sales_col,
                    start_promo=start_promo,
                    end_promo=end_promo,
                    campaign_name=safe_campaign_name,
                    redeemable_name=safe_redeemable_name,
                    normalization_num="population"
                )
            plt.tight_layout()
            st.pyplot(fig)
            plt.close()

        with st.expander("Non-Redeemers vs Control"):
            fig, axes = plt.subplots(3, 1, figsize=(8, 8))
            axes_list = [axes[0], axes[1], axes[2]]
            st.markdown("## Non-Redeemers vs Control Group")
            for i, label in enumerate(["VISITS", sales_col, "ticket"]):
                current_ax = axes_list[i]
                viz.plot_control_group_visual(
                    num_redeemed=non_redeem_user_count,
                    num_control=control_user_count,
                    ax=current_ax,
                    before_df=before_non_redeem_df.copy(),
                    during_df=during_non_redeem_df.copy(),
                    after_df=after_non_redeem_df.copy(),
                    before_control_df=before_control_df.copy(),
                    during_control_df=during_control_df.copy(),
                    after_control_df=after_control_df.copy(),
                    label=label,
                    sales_col=sales_col,
                    start_promo=start_promo,
                    end_promo=end_promo,
                    campaign_name=safe_campaign_name,
                    redeemable_name=safe_redeemable_name,
                    normalization_num="population"
                )
            plt.tight_layout()
            st.pyplot(fig)
            plt.close()

    # Detailed metrics table
    if limit_metrics:
        metrics = {
            "roi_ratio": roi_ratio,
            "discount_cost": promotion_cost,
            "avg_discount_amount_percent": avg_discount_amount,
            "during_incremental_sales": during_incremental_sales,
            "after_incremental_sales": after_incremental_sales,
            "before_redeemed_visits_per_person": redeem_metrics["treatment_before_visits"]/redeem_user_count,
            "during_redeemed_visits_per_person": redeem_metrics["treatment_during_visits"]/redeem_user_count,
            "after_redeemed_visits_per_person": redeem_metrics["treatment_after_visits"]/redeem_user_count,
            "before_offered_visits_per_person": population_metrics["treatment_before_visits"]/offer_count,
            "during_offered_visits_per_person": population_metrics["treatment_during_visits"]/offer_count,
            "after_offered_visits_per_person": population_metrics["treatment_after_visits"]/offer_count,
        }
    else:
        metrics = {
            "roi_ratio": roi_ratio,
            "discount_cost": promotion_cost,
            "avg_discount_amount_percent": avg_discount_amount,
            "during_incremental_sales": during_incremental_sales,
            "after_incremental_sales": after_incremental_sales,
            "during_incremental_sales_non_redeem_vs_control": non_redeem_metrics["during_incremental_sales"],
            "after_incremental_sales_non_redeem_vs_control": non_redeem_metrics["after_incremental_sales"],
            "during_incremental_sales_population_vs_control": population_metrics["during_incremental_sales"],
            "after_incremental_sales_population_vs_control": population_metrics["after_incremental_sales"],
            "during_redeem_sales": redeem_metrics["treatment_during_sales"],
            "during_non_redeem_sales": non_redeem_metrics["treatment_during_sales"],
            "during_population_sales": population_metrics["treatment_during_sales"],
            "during_control_sales": redeem_metrics["control_during_sales"],
            "after_redeem_sales": redeem_metrics["treatment_after_sales"],
            "after_non_redeem_sales": non_redeem_metrics["treatment_after_sales"],
            "after_population_sales": population_metrics["treatment_after_sales"],
            "after_control_sales": redeem_metrics["control_after_sales"],
            "during_redeem_visits": redeem_metrics["treatment_during_visits"],
            "during_non_redeem_visits": non_redeem_metrics["treatment_during_visits"],
            "during_population_visits": population_metrics["treatment_during_visits"],
            "during_control_visits": redeem_metrics["control_during_visits"],
            "after_redeem_visits": redeem_metrics["treatment_after_visits"],
            "after_non_redeem_visits": non_redeem_metrics["treatment_after_visits"],
            "after_population_visits": population_metrics["treatment_after_visits"],
            "after_control_visits": redeem_metrics["control_after_visits"],
            "before_redeemed_visits_per_person": redeem_metrics["treatment_before_visits"]/redeem_user_count,
            "during_redeemed_visits_per_person": redeem_metrics["treatment_during_visits"]/redeem_user_count,
            "after_redeemed_visits_per_person": redeem_metrics["treatment_after_visits"]/redeem_user_count,
            "before_offered_visits_per_person": population_metrics["treatment_before_visits"]/offer_count,
            "during_offered_visits_per_person": population_metrics["treatment_during_visits"]/offer_count,
            "after_offered_visits_per_person": population_metrics["treatment_after_visits"]/offer_count,

        }

    return metrics

def get_before_during_after_check(
    df: pd.DataFrame,
    campaign: str,
    redeemable: str,
    sales_metric: str = "GROSS_SALES",
) -> Dict[str, pd.DataFrame]:
    
    # ======================
    # BASIC DATA PREP
    # ======================
    df = data_processing.prepare_date_columns(df)
    if campaign is None:
        st.error("Must pass in a valid campaign id")
    df_campaign = df[df["CAMPAIGN_ID"] == campaign].copy()
    if df_campaign.empty:
        st.warning(f"No data found for campaign {campaign}")
    sales_col = hlp.resolve_sales_col(df_campaign, sales_metric)
    start_promo = df_campaign["START_DATE"].iloc[0]
    end_promo = df_campaign["END_DATE"].iloc[0]
    before_df, during_df, after_df = data_processing.get_before_during_after_df(
        df,
        start_promo,
        end_promo
    )

    before_ticket = hlp.calc_daily_ticket(before_df, sales_col).mean()
    during_ticket = hlp.calc_daily_ticket(during_df, sales_col).mean()
    after_ticket = hlp.calc_daily_ticket(after_df, sales_col).mean()

    return before_ticket, during_ticket, after_ticket

def get_before_during_after_visits_person(
    df: pd.DataFrame,
    campaign: str,
    redeemable: str,
    user_count: int,
) -> Dict[str, pd.DataFrame]:
    
    # ======================
    # BASIC DATA PREP
    # ======================
    df = data_processing.prepare_date_columns(df)
    if campaign is None:
        st.error("Must pass in a valid campaign id")
    df_campaign = df[df["CAMPAIGN_ID"] == campaign].copy()
    if df_campaign.empty:
        st.warning(f"No data found for campaign {campaign}")
    start_promo = df_campaign["START_DATE"].iloc[0]
    end_promo = df_campaign["END_DATE"].iloc[0]
    before_df, during_df, after_df = data_processing.get_before_during_after_df(
        df,
        start_promo,
        end_promo
    )

    before_visits_person = before_df["VISITS"].sum()/user_count
    during_visits_person = during_df["VISITS"].sum()/user_count
    after_visits_person = after_df["VISITS"].sum()/user_count

    return before_visits_person, during_visits_person, after_visits_person
    
def get_monthly_campaigns(
    session: Session,
    exclude_low_offers: Optional[bool] = False,
    min_offers: Optional[int] = 100000
) -> List[str]:
    """
    Fetch recent qualifying campaigns from Snowflake with optional date filters.

    Returns a list of campaign IDs based on recent `END_DATE` values or campaigns
    running within a specified date range. Enforces minimum user-offers thresholds
    and excludes known non-qualifying campaign categories.

    Parameters
    ----------
    session : snowflake.snowpark.Session
        Active Snowflake session for executing queries.
    exclude_low_offers : bool, optional. Default: False
        Boolean value to decide to exclude low offer campaigns.
    min_offers : int, optional
        Minimum required number of offered users. Default ``100000``.

    Returns
    -------
    list[str]
        Campaign IDs that meet the criteria.

    Notes
    -----
    Automatically excludes:
      - Campaigns with "birthday" or "daily-appy" in the name
      - Campaigns longer than 100 days
      - Campaigns with fewer than `min_offers` users
      - Campaigns that ended fewer than 7 days ago


    Examples
    --------
    >>> monthly_campaigns = get_recent_campaigns(session)
        Gets all campaigns active or that ended in the last month
    >>> monthly_campaigns = get_recent_campaigns(session, exclude_low_offers=True, min_offers=20000)
        Gets all the campaigns with at least min_offers, in this case 20,000
    """

    query = data_query.construct_monthly_promotion_query(
        exclude_low_offers,
        min_offers
    )
    result = session.sql(query).collect()
    if exclude_low_offers:
        st.info(
            f"Found {len(result)} qualifying campaigns (with ≥ {min_offers} users)")
    else:
        st.info(
            f"Found {len(result)} qualifying campaigns")
    return [row[0] for row in result]

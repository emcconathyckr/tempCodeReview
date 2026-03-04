import pandas as pd
import numpy as np
import matplotlib.pyplot as plt
import streamlit as st
import altair as alt
from prophet import Prophet
from scipy import stats
from snowflake.snowpark import functions as F
from snowflake.snowpark.context import get_active_session
import pandas as pd


pd.set_option('future.no_silent_downcasting', True)

def analyze_promo_from_query(
    df,
    campaign_list=None,
    sales_metric='GROSS_SALES',
    show_plots=True,  
    table_title="Promotion Effectiveness Summary",
    generate_plots=True  # New parameter
):
    """
    Analyze one or multiple campaigns using aggregated daily data and display
    a Streamlit table with clean formatting and deltas vs 'Before' for:
      - Visits per day
      - Sales per day
      - Avg Ticket per day (mean of daily (sales/visits))
      - ROI calculations using actual numbers
    
    Parameters:
    -----------
    generate_plots : bool, optional
        Whether to generate matplotlib plots. Set to False for faster execution.
    """
    # ======================
    # Basic data preparation
    # ======================
    if 'DS' in df.columns:
        df = df.rename(columns={'DS': 'ds'})

    df['ds'] = pd.to_datetime(df['ds'])
    df['START_DATE'] = pd.to_datetime(df['START_DATE'])
    df['END_DATE'] = pd.to_datetime(df['END_DATE'])

    if campaign_list is None:
        campaign_list = df['CAMPAIGN_ID'].dropna().unique().tolist()

    results_by_campaign = {}

    def safe_mean(series):
        s = series.replace([np.inf, -np.inf], np.nan)
        return s.mean()

    def delta_abs(before, current):
        if pd.isna(before) or pd.isna(current):
            return np.nan
        return current - before

    def delta_pct(before, current):
        if pd.isna(before) or before == 0 or pd.isna(current):
            return np.nan
        return (current / before) - 1.0  

    # Choose sales column (fallback to GROSS)
    def resolve_sales_col(df_campaign):
        if sales_metric in df_campaign.columns:
            return sales_metric
        return 'GROSS_SALES'

    def sales_label_for_display():
        return 'Net Sales' if sales_metric == 'NET_SALES' else 'Gross Sales'

    
    def highlight_deltas(
        s: pd.Series,
        pos_color: str = "#0b8a42",   # green
        neg_color: str = "#d62728",   # red
        zero_color: str = "#6c757d",  # gray
        threshold: float = 1e-12
    ):
        """
        Style a column of delta values.
        Positive -> green bold, negative -> red bold, near-zero -> gray, NaN -> no style.
        Use with DataFrame.style.apply(..., axis=0).
        """
        styles = []
        for v in s:
            if pd.isna(v):
                styles.append("") 
            else:
                if abs(v) <= threshold:
                    styles.append(f"color: {zero_color};")
                elif v > 0:
                    styles.append(f"color: {pos_color}; font-weight: 600;")
                else:
                    styles.append(f"color: {neg_color}; font-weight: 600;")
        return styles
    
    results_by_campaign = {}
    campaign_summary_rows = []


    # ======================
    # Loop through each campaign
    # ======================
    for campaign in campaign_list:
        df_campaign = df[df['CAMPAIGN_ID'] == campaign].copy()
        if df_campaign.empty:
            st.warning(f"No data found for campaign {campaign}")
            continue

        start_promo = df_campaign['START_DATE'].iloc[0]
        end_promo = df_campaign['END_DATE'].iloc[0]
        sales_col = resolve_sales_col(df_campaign)
        sales_display = sales_label_for_display()

        # ======================
        # Define periods using full available data
        # ======================
        before_df = df_campaign[df_campaign['ds'] < start_promo]
        during_df = df_campaign[(df_campaign['ds'] >= start_promo) & (df_campaign['ds'] <= end_promo)]
        after_df = df_campaign[df_campaign['ds'] > end_promo]

        # Calculate promotion duration for comparison periods
        promo_duration = (end_promo - start_promo).days + 1 

        # Create comparison before period based on promo duration
        if not before_df.empty:
            if promo_duration < 30:
                # Use last 30 days (1 month) for short promotions
                equal_before_start = start_promo - pd.Timedelta(days=30)
                comparison_period_label = "Last 30 Days"
            else:
                # Use equal-length period for longer promotions
                equal_before_start = start_promo - pd.Timedelta(days=promo_duration)
                comparison_period_label = f"Last {promo_duration} Days"
            
            equal_before_df = df_campaign[
                (df_campaign['ds'] >= equal_before_start) & 
                (df_campaign['ds'] < start_promo)
            ]
        else:
            equal_before_df = before_df
            comparison_period_label = "Before"
        
        # Create equal-length after period (same duration as promotion) 
        if not after_df.empty:
            equal_after_end = end_promo + pd.Timedelta(days=promo_duration)
            equal_after_df = df_campaign[
                (df_campaign['ds'] > end_promo) & 
                (df_campaign['ds'] <= equal_after_end)
            ]
        else:
            equal_after_df = after_df  

        # Which periods to summarize (using equal-length periods)
        periods = [("Before", equal_before_df), ("During", during_df), ("After", equal_after_df)]
        have_before = not equal_before_df.empty
        
        # ======================
        # Metrics per period (per day)
        # ======================
        def period_metrics(df_period, label):
            total_days = df_period['ds'].nunique()
            total_visits = df_period["VISITS"].sum()
            total_sales = df_period[sales_col].sum()
            total_discount = df_period["DISCOUNT_AMOUNT"].sum() if "DISCOUNT_AMOUNT" in df_period.columns else 0

            visits_per_day = total_visits / total_days if total_days > 0 else np.nan
            sales_per_day = total_sales / total_days if total_days > 0 else np.nan
            discount_per_day = total_discount / total_days if total_days > 0 else np.nan
            
            # Avg Ticket per day = mean of (sales/visits) per day
            daily_avg_tickets = (df_period[sales_col] / df_period['VISITS'].replace(0, np.nan))
            avg_ticket = safe_mean(daily_avg_tickets)

            return {
                "Period": label,
                "Days": int(total_days) if total_days == total_days else 0,  
                "Visits/Day": visits_per_day,
                f"{sales_display}/Day": sales_per_day,
                "Avg Ticket/Day": avg_ticket,
                "Discount/Day": discount_per_day,
                "Total Visits": total_visits,
                "Total Sales": total_sales,
                "Total Discount": total_discount,
            }

        summary_df = pd.DataFrame([period_metrics(df_p, label) for label, df_p in periods])

        # ======================
        # Add Δ vs Before (During/After)
        # ======================
        for col in ["Visits/Day", f"{sales_display}/Day", "Avg Ticket/Day", "Discount/Day"]:
            before_val = summary_df.loc[summary_df["Period"] == "Before", col].values[0] if have_before else np.nan
            deltas = []
            deltas_pct = []
            for _, row in summary_df.iterrows():
                if row["Period"] == "Before":
                    deltas.append(np.nan)
                    deltas_pct.append(np.nan)
                else:
                    deltas.append(delta_abs(before_val, row[col]))
                    deltas_pct.append(delta_pct(before_val, row[col]))
            summary_df[f"Δ {col} vs Before"] = deltas
            summary_df[f"Δ% {col} vs Before"] = deltas_pct

        # ======================
        # PROMOTION ROI CALCULATION 
        # ======================
        if have_before and 'DISCOUNT_AMOUNT' in df_campaign.columns:

            # Get values from summary - ALWAYS USE NET_SALES for ROI calculations
            before_sales_per_day = summary_df.loc[summary_df["Period"] == "Before", "Net Sales/Day" if "Net Sales/Day" in summary_df.columns else f"{sales_display}/Day"].values[0]
            during_sales_per_day = summary_df.loc[summary_df["Period"] == "During", "Net Sales/Day" if "Net Sales/Day" in summary_df.columns else f"{sales_display}/Day"].values[0]
            before_visits_per_day = summary_df.loc[summary_df["Period"] == "Before", "Visits/Day"].values[0]
            during_visits_per_day = summary_df.loc[summary_df["Period"] == "During", "Visits/Day"].values[0]
            
            # If we don't have Net Sales columns in summary, calculate directly from the campaign data
            if "Net Sales/Day" not in summary_df.columns:
                # Calculate net spend per day for each period using NET_SALES column
                before_net_total = equal_before_df["NET_SALES"].sum() if not equal_before_df.empty else 0
                during_net_total = during_df["NET_SALES"].sum() if not during_df.empty else 0
                before_days = equal_before_df['ds'].nunique() if not equal_before_df.empty else 1
                during_days = during_df['ds'].nunique() if not during_df.empty else 1
                
                before_sales_per_day = before_net_total / before_days if before_days > 0 else 0
                during_sales_per_day = during_net_total / during_days if during_days > 0 else 0
            
            # Calculate incremental metrics using NET sales
            incremental_sales_per_day = during_sales_per_day - before_sales_per_day
            incremental_visits_per_day = during_visits_per_day - before_visits_per_day
            
            # Total incremental for the entire promotion period
            total_incremental_sales = incremental_sales_per_day * promo_duration
            total_incremental_visits = incremental_visits_per_day * promo_duration
            
            # Get promotion cost (total discounts during campaign)
            promotion_cost = summary_df.loc[summary_df["Period"] == "During", "Total Discount"].values[0]
            
            if promotion_cost > 0:
                # Calculate ROI metrics
                net_profit = total_incremental_sales - promotion_cost
                roi_percentage = (net_profit / promotion_cost) * 100
                roi_ratio = total_incremental_sales / promotion_cost
                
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
                
                # Display key metrics
                roi_col1, roi_col2, roi_col3, roi_col4 = st.columns(4)
                
                roi_col1.metric(
                    "Discount ROI",
                    f"{roi_ratio:.2f}x",
                    f"{roi_percentage:+.1f}%"
                )
                roi_col2.metric(
                    "Incremental Net Sales",  
                    f"${total_incremental_sales:,.0f}",
                    f"{incremental_sales_per_day:,.0f}/day"
                )
                roi_col3.metric(
                    "Net Profit",
                    f"${net_profit:,.0f}",
                    None
                )
                roi_col4.metric(
                    "Discount Cost",
                    f"${promotion_cost:,.0f}"
                )
                
                # Detailed ROI breakdown
                with st.expander("ROI Calculation Details"):
                    roi_breakdown = pd.DataFrame({
                        "Component": [
                            f"{comparison_period_label} Net Sales/Day",  # Updated labels
                            "During Period Net Sales/Day", 
                            "Daily Net Sales Lift",
                            "Total Incremental Net Sales (Daily Lift × Days)",
                            "Total Promotion Cost (Discounts)",
                            "Net Profit (Incremental Net Sales - Discounts)",
                            "ROI Ratio (Incremental Net Sales ÷ Discounts)",
                            "ROI Percentage ((Net Sales - Discounts) ÷ Discounts × 100)",
                            "--- VISIT METRICS ---",
                            f"{comparison_period_label} Visits/Day",
                            "During Period Visits/Day",
                            "Daily Visit Lift", 
                            "Total Incremental Visits",
                            "Cost per Incremental Visit",
                            "Visits Lift %"
                        ],
                        "Value": [
                            f"${before_sales_per_day:,.0f}",
                            f"${during_sales_per_day:,.0f}",
                            f"${incremental_sales_per_day:+,.0f}",
                            f"${total_incremental_sales:,.0f}",
                            f"${promotion_cost:,.0f}",
                            f"${net_profit:,.0f}",
                            f"{roi_ratio:.2f}x",
                            f"{roi_percentage:+.1f}%",
                            "",
                            f"{before_visits_per_day:,.1f}",
                            f"{during_visits_per_day:,.1f}",
                            f"{incremental_visits_per_day:+,.1f}",
                            f"{total_incremental_visits:,.0f}",
                            f"${promotion_cost/total_incremental_visits:,.2f}" if total_incremental_visits > 0 else "N/A",
                            f"{(incremental_visits_per_day/before_visits_per_day)*100:+.1f}%" if before_visits_per_day > 0 else "N/A"
                        ]
                    })
                    st.dataframe(roi_breakdown, use_container_width=True)
                
                # Add ROI metrics to results
                roi_metrics_data = {}
                for col in summary_df.columns:
                    if col == "Period":
                        roi_metrics_data[col] = "--- ROI METRICS ---"
                    elif col == "Days":
                        roi_metrics_data[col] = pd.NA 
                    elif col in ["Visits/Day", "Total Visits"]:
                        roi_metrics_data[col] = pd.NA 
                    else:
                        roi_metrics_data[col] = pd.NA 
                
                roi_metrics_row = pd.DataFrame([roi_metrics_data])
                
                for col in summary_df.columns:
                    if col in roi_metrics_row.columns:
                        if summary_df[col].dtype in ['int64', 'float64']:
                            roi_metrics_row[col] = roi_metrics_row[col].replace({pd.NA: np.nan}).astype('float64')
                
                summary_df = pd.concat([summary_df, roi_metrics_row], ignore_index=True)
                
            else:
                st.warning("No discount amounts found for this campaign - ROI cannot be calculated")
        
        elif not have_before:
            st.info("ROI calculation requires 'Before' period for comparison")
        else:
            st.warning("DISCOUNT_AMOUNT column not available - please update your query to include discount data")

        results_by_campaign[campaign] = summary_df.copy()

        # ======================
        # COLLECT CAMPAIGN SUMMARY DATA
        # ======================
        campaign_name = df_campaign['CAMPAIGN_NAME'].iloc[0]
        start_date = df_campaign['START_DATE'].iloc[0]
        end_date = df_campaign['END_DATE'].iloc[0]
        
        # Get user count for this campaign
        num_users = df_campaign['PUNCHH_USER_ID'].nunique() if 'PUNCHH_USER_ID' in df_campaign.columns else None
        
        # Initialize summary row with basic info
        summary_row = {
            'Campaign ID': campaign,
            'Campaign Name': campaign_name,
            'Start Date': start_date,
            'End Date': end_date,
            'Number of Users': num_users,
            'Promotion ROI': None,
            'Incremental Net Sales': None,
            'Net Profit': None,
            'Promotion Cost': None
        }
        
        # Add ROI metrics if available
        if have_before and 'DISCOUNT_AMOUNT' in df_campaign.columns:
            # Use the same ROI calculation logic from existing code
            before_net_total = equal_before_df["NET_SALES"].sum() if not equal_before_df.empty else 0
            during_net_total = during_df["NET_SALES"].sum() if not during_df.empty else 0
            before_days = equal_before_df['ds'].nunique() if not equal_before_df.empty else 1
            during_days = during_df['ds'].nunique() if not during_df.empty else 1
            
            before_sales_per_day = before_net_total / before_days if before_days > 0 else 0
            during_sales_per_day = during_net_total / during_days if during_days > 0 else 0
            
            incremental_sales_per_day = during_sales_per_day - before_sales_per_day
            total_incremental_sales = incremental_sales_per_day * promo_duration
            promotion_cost = summary_df.loc[summary_df["Period"] == "During", "Total Discount"].values[0]
            
            if promotion_cost > 0:
                net_profit = total_incremental_sales - promotion_cost
                roi_ratio = total_incremental_sales / promotion_cost
                
                summary_row.update({
                    'Promotion ROI': roi_ratio,
                    'Incremental Net Sales': total_incremental_sales,
                    'Net Profit': net_profit,
                    'Promotion Cost': promotion_cost
                })
        
        campaign_summary_rows.append(summary_row)

        # ======================
        # Additional plots 
        # ======================

        if show_plots and generate_plots and promo_duration >= 7:
            # Add selectbox for choosing which charts to display
            chart_display_option = st.selectbox(
                f"Choose charts to display for {df_campaign['CAMPAIGN_NAME'].iloc[0]}:",
                ["All 3 Charts", "Visits Only", "Sales Only", "Average Ticket Only"],
                key=f"chart_display_{campaign}"
            )
            
            if chart_display_option == "All 3 Charts":
                fig, axes = plt.subplots(3, 1, figsize=(8, 8))  # Reduced from (12, 15)
                show_visits = show_sales = show_ticket = True
                axes_list = [axes[0], axes[1], axes[2]]
            elif chart_display_option == "Visits Only":
                fig, ax = plt.subplots(1, 1, figsize=(8, 3))  # Reduced from (12, 5)
                show_visits, show_sales, show_ticket = True, False, False
                axes_list = [ax]
            elif chart_display_option == "Sales Only":
                fig, ax = plt.subplots(1, 1, figsize=(8, 3))  # Reduced from (12, 5)
                show_visits, show_sales, show_ticket = False, True, False
                axes_list = [ax]
            else:  # Average Ticket Only
                fig, ax = plt.subplots(1, 1, figsize=(8, 3))  # Reduced from (12, 5)
                show_visits, show_sales, show_ticket = False, False, True
                axes_list = [ax]

            chart_idx = 0

            # VISITS
            if show_visits:
                current_ax = axes_list[chart_idx]
                if not before_df.empty:
                    current_ax.plot(before_df['ds'], before_df['VISITS'], color="gray", label="Before Promo", alpha=0.6)
                current_ax.plot(during_df['ds'], during_df['VISITS'], color="red", label="During Promo", linewidth=2)
                if not after_df.empty:
                    current_ax.plot(after_df['ds'], after_df['VISITS'], color="green", label="After Promo", linewidth=2)
                current_ax.axvspan(start_promo, end_promo, color='red', alpha=0.1, label='Promo Period')
                safe_campaign_name = df_campaign['CAMPAIGN_NAME'].iloc[0].replace('$', r'\$')
                current_ax.set_title(f"Daily Visits — {safe_campaign_name}", fontsize=8)
                current_ax.set_xlabel("Date", fontsize=8)
                current_ax.set_ylabel("Visits", fontsize=8)
                current_ax.legend(fontsize=8)
                current_ax.grid(alpha=0.3)
                current_ax.tick_params(axis='both', which='major', labelsize=7)
                chart_idx += 1

            # SALES
            if show_sales:
                current_ax = axes_list[chart_idx]
                if not before_df.empty:
                    current_ax.plot(before_df['ds'], before_df[sales_col], color="gray", label="Before Promo", alpha=0.6)
                current_ax.plot(during_df['ds'], during_df[sales_col], color="red", label="During Promo", linewidth=2)
                if not after_df.empty:
                    current_ax.plot(after_df['ds'], after_df[sales_col], color="green", label="After Promo", linewidth=2)
                current_ax.axvspan(start_promo, end_promo, color='red', alpha=0.1)
                safe_campaign_name = df_campaign['CAMPAIGN_NAME'].iloc[0].replace('$', r'\$')
                current_ax.set_title(f"Daily {sales_display} — {safe_campaign_name}", fontsize=8)
                current_ax.set_xlabel("Date", fontsize=8)
                current_ax.set_ylabel(sales_display, fontsize=8)
                current_ax.legend(fontsize=8)
                current_ax.grid(alpha=0.3)
                current_ax.tick_params(axis='both', which='major', labelsize=7)
                chart_idx += 1

            # AVG TICKET
            if show_ticket:
                current_ax = axes_list[chart_idx]
                
                def daily_ticket(df_period):
                    return df_period[sales_col] / df_period['VISITS'].replace(0, np.nan)

                if not before_df.empty:
                    b = daily_ticket(before_df)
                    current_ax.plot(before_df['ds'], b, color="gray", alpha=0.6, label="Before Promo")
                    current_ax.axhline(y=b.mean(), color='gray', linestyle=':', alpha=0.8, label=f'Before Avg: ${b.mean():.2f}')
                d = daily_ticket(during_df)
                current_ax.plot(during_df['ds'], d, color="red", linewidth=2, label="During Promo")
                current_ax.axhline(y=d.mean(), color='red', linestyle=':', alpha=0.8, label=f'During Avg: ${d.mean():.2f}')
                if not after_df.empty:
                    a = daily_ticket(after_df)
                    current_ax.plot(after_df['ds'], a, color="green", linewidth=2, label="After Promo")
                    current_ax.axhline(y=a.mean(), color='green', linestyle=':', alpha=0.8, label=f'After Avg: ${a.mean():.2f}')
                current_ax.axvspan(start_promo, end_promo, color='red', alpha=0.1)
                safe_campaign_name = df_campaign['CAMPAIGN_NAME'].iloc[0].replace('$', r'\$')
                current_ax.set_title(f"Daily Avg Ticket — {safe_campaign_name}", fontsize=8)
                current_ax.set_xlabel("Date", fontsize=8)
                current_ax.set_ylabel("Avg Ticket ($)", fontsize=8)
                current_ax.legend(fontsize=8)
                current_ax.grid(alpha=0.3)
                current_ax.tick_params(axis='both', which='major', labelsize=7)

            
            plt.tight_layout()
            st.pyplot(fig)
            plt.close()

        elif show_plots and generate_plots and promo_duration < 7:
            st.info(f"Visualization skipped for short promotion ({promo_duration} days). Charts are only shown for promotions ≥7 days.")

        # ======================
        # Streamlit table 
        # ======================
        currency_cols = [f"{sales_display}/Day", "Avg Ticket/Day", "Discount/Day",
                         f"Δ {sales_display}/Day vs Before",
                         f"Δ Avg Ticket/Day vs Before", 
                         f"Δ Discount/Day vs Before"]
        value_cols = ["Visits/Day", f"{sales_display}/Day", "Avg Ticket/Day", "Discount/Day"]
        delta_abs_cols = [f"Δ {c} vs Before" for c in value_cols]
        delta_pct_cols = [f"Δ% {c} vs Before" for c in value_cols]

        # Build formatters
        def fmt_num(x): 
            return "—" if pd.isna(x) else f"{x:,.2f}"
        def fmt_intish(x):
            return "—" if pd.isna(x) else f"{x:,.0f}"
        def fmt_currency(x):
            return "—" if pd.isna(x) else f"${x:,.2f}"
        def fmt_delta(x):
            return "—" if pd.isna(x) else f"{x:+,.2f}"
        def fmt_pct(x):
            return "—" if pd.isna(x) else f"{x:+.1%}"

        format_map = {
            "Period": "{}",
            "Days": fmt_intish,
            "Visits/Day": fmt_num,
            f"{sales_display}/Day": fmt_currency,
            "Avg Ticket/Day": fmt_currency,
            "Discount/Day": fmt_currency,
        }
        for c in delta_abs_cols:
            if "Visits/Day" in c:
                format_map[c] = fmt_delta
            else:
                format_map[c] = fmt_delta
        for c in delta_pct_cols: 
            format_map[c] = fmt_pct

        ordered_cols = [
            "Period", "Days",
            "Visits/Day", f"Δ {value_cols[0]} vs Before", f"Δ% {value_cols[0]} vs Before",
            f"{sales_display}/Day", f"Δ {value_cols[1]} vs Before", f"Δ% {value_cols[1]} vs Before",
            "Avg Ticket/Day", f"Δ {value_cols[2]} vs Before", f"Δ% {value_cols[2]} vs Before",
            "Discount/Day", f"Δ {value_cols[3]} vs Before", f"Δ% {value_cols[3]} vs Before",
        ]
        
        ordered_cols = [col for col in ordered_cols if col in summary_df.columns]
        show_df = summary_df[ordered_cols].copy()

        with st.expander(f"{table_title}: {df_campaign['CAMPAIGN_NAME'].iloc[0]} - See detailed table"):
            styled = (
                show_df
                .style
                .format(format_map, na_rep="—")
                .apply(highlight_deltas, subset=delta_abs_cols, axis=0)
                .apply(highlight_deltas, subset=delta_pct_cols, axis=0)
            )
            st.dataframe(styled, use_container_width=True)

        if have_before:
            st.caption("Δ vs Before (During / After)")
            cols = st.columns(3)
            for i, metric in enumerate(["Visits/Day", f"{sales_display}/Day", "Avg Ticket/Day"]):
                during_val = summary_df.loc[summary_df["Period"] == "During", metric].values[0]
                after_val  = summary_df.loc[summary_df["Period"] == "After",  metric].values[0] if "After" in summary_df["Period"].values else np.nan
                before_val = summary_df.loc[summary_df["Period"] == "Before", metric].values[0]
                d_abs, d_pct = delta_abs(before_val, during_val), delta_pct(before_val, during_val)
                a_abs, a_pct = delta_abs(before_val, after_val),  delta_pct(before_val, after_val)

                label = metric.replace("/Day", "")
                with cols[i]:
                    st.metric(
                        label=f"During — {label}",
                        value=fmt_num(during_val) if metric=="Visits/Day" else (fmt_currency(during_val) if "Sales" in metric or "Ticket" in metric else fmt_num(during_val)),
                        delta=f"{fmt_delta(d_abs)} ({fmt_pct(d_pct)})"
                    )
                    if not pd.isna(after_val):
                        st.metric(
                            label=f"After — {label}",
                            value=fmt_num(after_val) if metric=="Visits/Day" else (fmt_currency(after_val) if "Sales" in metric or "Ticket" in metric else fmt_num(after_val)),
                            delta=f"{fmt_delta(a_abs)} ({fmt_pct(a_pct)})"
                        )

    return results_by_campaign # campaign_summary_df


def analyze_campaigns(session, campaign_ids, sales_metric='GROSS_SALES', brand_name=None, min_training_days=60,
                      punchh_user_ids=None, show_basic_plots=True, generate_plots=True):  
    """
    Runs the full analysis for one or multiple campaign_ids.
    Prophet only runs if there are at least `min_training_days`
    of valid (non-zero) days before the promo period.
    
    Parameters:
    -----------
    punchh_user_ids : list, optional
        List of specific Punchh User IDs to analyze. If None, analyzes all users
        in the campaign. 
    show_basic_plots : bool, optional
        Whether to show the basic before/during/after plots from analyze_promo_from_query
    generate_plots : bool, optional
        Whether to generate any plots at all. Set to False for fastest execution.
    """

    if isinstance(campaign_ids, (int, str)):
        campaign_ids = [campaign_ids]

    if brand_name is None:
        brand_name = "Carl''s Jr."

    results = {}

    for campaign_id in campaign_ids:
        st.markdown("---")
        st.markdown("<br>", unsafe_allow_html=True)
        
        # Get campaign name 
        name_query = f"""
        SELECT CAMPAIGN_NAME 
        FROM EY.DIM.CAMPAIGN 
        WHERE CAMPAIGN_ID = '{campaign_id}'
        """
        
        try:
            name_result = session.sql(name_query).collect()
            campaign_name = name_result[0][0] if name_result else f"Campaign {campaign_id}"
        except:
            campaign_name = f"Campaign {campaign_id}"

        safe_campaign_name = campaign_name.replace('$', r'\$')
        st.header(f"Campaign Analysis: {safe_campaign_name} - {campaign_id}")
        if punchh_user_ids:
            st.info(f"Filtering to {len(punchh_user_ids)} specific Punchh User IDs")

        # ============================================================
        # HANDLE LARGE USER ID LISTS
        # ============================================================
        
        # Build the user filter condition
        user_filter_condition = ""
        temp_table_name = None
        
        if punchh_user_ids:
            if len(punchh_user_ids) > 200000:
                # For very large lists, create a temporary table
                st.info(f"Large user list ({len(punchh_user_ids)} users) - creating temporary table...")
                
                import random
                temp_table_name = f"TEMP_USER_FILTER_{random.randint(10000, 99999)}"
                
                user_df = session.create_dataframe(
                    [(uid,) for uid in punchh_user_ids], 
                    schema=["PUNCHH_USER_ID"]
                )
                user_df.write.mode("overwrite").save_as_table(temp_table_name, table_type="temporary")
                
                # Use JOIN instead of IN clause
                user_filter_condition = f"AND EXISTS (SELECT 1 FROM {temp_table_name} t WHERE t.PUNCHH_USER_ID = o.PUNCHH_USER_ID)"
                
            else:
                # For smaller lists, use traditional IN clause
                user_ids_str = "', '".join(str(uid) for uid in punchh_user_ids)
                user_filter_condition = f"AND o.PUNCHH_USER_ID IN ('{user_ids_str}')"

        count_query = f"""
        WITH campaign_stats AS (
            SELECT 
                COUNT(DISTINCT o.PUNCHH_USER_ID) AS USER_COUNT,
                COUNT(DISTINCT CASE WHEN o.IS_REDEEMED = TRUE THEN o.PUNCHH_USER_ID END) AS REDEEMED_USERS
            FROM EY.REPORTING.OFFER_REDEMPTION o
            JOIN EY.DIM.CAMPAIGN c ON o.CAMPAIGN_ID = c.CAMPAIGN_ID
            WHERE o.CAMPAIGN_ID = '{campaign_id}'
              AND o.BRAND_NAME = '{brand_name}'
              {user_filter_condition}
        )
        SELECT 
            USER_COUNT,
            REDEEMED_USERS,
            CASE 
                WHEN USER_COUNT > 0 THEN (REDEEMED_USERS::FLOAT / USER_COUNT::FLOAT) * 100 
                ELSE 0 
            END AS REDEMPTION_RATE_PCT
        FROM campaign_stats
        """
        
        user_count_df = session.sql(count_query).collect()
        user_count = user_count_df[0]["USER_COUNT"]
        redeemed_users = user_count_df[0]["REDEEMED_USERS"]
        redemption_rate = user_count_df[0]["REDEMPTION_RATE_PCT"]
        
        st.markdown(f"""
        **Users Offered:** {user_count:,} | **Users Redeemed:** {redeemed_users:,} | **Redemption Rate:** {redemption_rate:.1f}%
        """)
        
        query = f"""
        WITH campaign_dates AS (
            SELECT 
                CAMPAIGN_ID,
                CAMPAIGN_NAME,
                START_DATE AS CAMPAIGN_START_DATE,
                END_DATE AS CAMPAIGN_DEFAULT_END_DATE
            FROM EY.DIM.CAMPAIGN
            WHERE CAMPAIGN_ID = '{campaign_id}'
        ),
        offer_with_corrected_dates AS (
            SELECT DISTINCT 
                o.PUNCHH_USER_ID,
                o.BRAND_NAME,
                o.CAMPAIGN_ID,
                o.CAMPAIGN_NAME,
                o.REDEEMABLE_NAME,
                cd.CAMPAIGN_START_DATE AS START_DATE,
                COALESCE(o.END_DATE, cd.CAMPAIGN_DEFAULT_END_DATE) AS END_DATE
            FROM EY.REPORTING.OFFER_REDEMPTION o
            JOIN campaign_dates cd 
                ON o.CAMPAIGN_ID = cd.CAMPAIGN_ID
            WHERE o.CAMPAIGN_ID = '{campaign_id}'
              AND o.BRAND_NAME = '{brand_name}'
              {user_filter_condition}
        ),
        sales_agg AS (
            SELECT
                PUNCHH_USER_ID,
                BRAND_NAME,
                BUSINESS_DATE,
                SUM(NET_FOOD_SALES_AMOUNT + DISCOUNT_AMOUNT) AS GROSS_SALES,
                SUM(NET_FOOD_SALES_AMOUNT) AS NET_SALES,
                SUM(DISCOUNT_AMOUNT) AS DISCOUNT_AMOUNT,
                COUNT(*) AS VISITS
            FROM EY.FACT.SALES_ORDER_EXTENDED
            GROUP BY PUNCHH_USER_ID, BRAND_NAME, BUSINESS_DATE
        )
        SELECT
            ow.PUNCHH_USER_ID,
            ow.CAMPAIGN_ID,
            ow.CAMPAIGN_NAME,
            ow.REDEEMABLE_NAME,
            ow.START_DATE,
            ow.END_DATE,
            s.BUSINESS_DATE AS DS,
            COALESCE(s.VISITS, 0) AS VISITS,
            COALESCE(s.GROSS_SALES, 0) AS GROSS_SALES,
            COALESCE(s.NET_SALES, 0) AS NET_SALES,
            COALESCE(s.DISCOUNT_AMOUNT, 0) AS DISCOUNT_AMOUNT
        FROM offer_with_corrected_dates ow
        LEFT JOIN sales_agg s
          ON ow.PUNCHH_USER_ID = s.PUNCHH_USER_ID
          AND ow.BRAND_NAME = s.BRAND_NAME
          AND s.BUSINESS_DATE BETWEEN DATEADD(month, -6, ow.START_DATE)
                                   AND DATEADD(month, 1, ow.END_DATE)
        ORDER BY ow.PUNCHH_USER_ID, s.BUSINESS_DATE
        """

        try:
            df = session.sql(query).to_pandas()
            
            if temp_table_name:
                try:
                    session.sql(f"DROP TABLE IF EXISTS {temp_table_name}").collect()
                    st.success(f"Cleaned up temporary table {temp_table_name}")
                except:
                    pass  
                    
            if df.empty:
                st.error(f"No data found for campaign {campaign_id}")
                continue

        except Exception as e:
            if temp_table_name:
                try:
                    session.sql(f"DROP TABLE IF EXISTS {temp_table_name}").collect()
                except:
                    pass
            st.error(f"Error executing query for campaign {campaign_id}: {e}")
            continue
        
        # Data preparation
        df.rename(columns={"DS": "ds"}, inplace=True)
        df['ds'] = pd.to_datetime(df['ds'], errors='coerce')
        df['START_DATE'] = pd.to_datetime(df['START_DATE'], errors='coerce')
        df['END_DATE'] = pd.to_datetime(df['END_DATE'], errors='coerce')

        today = pd.Timestamp.now().normalize()  
    
        # Check if any end dates are in the future
        future_end_dates = df['END_DATE'] > today
        if future_end_dates.any():
            original_end_date = df['END_DATE'].iloc[0]
            st.info(f"Campaign end date ({original_end_date.date()}) is in the future. Adjusting to today ({today.date()}) for analysis.")
            
            # Update all END_DATE values to today if they're in the future
            df.loc[future_end_dates, 'END_DATE'] = today
            
            # Also filter out any sales data beyond today
            df = df[df['ds'] <= today].copy()

        # Aggregate by day
        df = (
            df.groupby('ds', as_index=False)
            .agg({
                'VISITS': 'sum',
                'GROSS_SALES': 'sum',
                'NET_SALES': 'sum',
                'DISCOUNT_AMOUNT': 'sum',
                'CAMPAIGN_ID': 'first',
                'CAMPAIGN_NAME': 'first',
                'START_DATE': 'min',
                'END_DATE': 'max'
            })
            .sort_values('ds')
        )
       
        # ============================================================
        # HANDLE FEBRUARY 10TH FREE BURGER ANOMALY
        # ============================================================
        anomaly_date = pd.to_datetime('2025-02-10')
        
        if anomaly_date in df['ds'].values:
            
            # Get the index of the anomaly date
            anomaly_idx = df[df['ds'] == anomaly_date].index[0]
            
            # Get indices for day before and day after
            day_before_idx = anomaly_idx - 1
            day_after_idx = anomaly_idx + 1
            
            # Check if we have valid data for both surrounding days
            if day_before_idx >= 0 and day_after_idx < len(df):
                # Calculate averages for numeric columns
                for col in ['VISITS', 'GROSS_SALES', 'NET_SALES']:
                    if col in df.columns:
                        day_before_val = df.loc[day_before_idx, col]
                        day_after_val = df.loc[day_after_idx, col]
                        
                        # Calculate average (handle NaN values)
                        if pd.notna(day_before_val) and pd.notna(day_after_val):
                            avg_val = (day_before_val + day_after_val) / 2
                            df.loc[anomaly_idx, col] = avg_val
                        elif pd.notna(day_before_val):
                            df.loc[anomaly_idx, col] = day_before_val
                        elif pd.notna(day_after_val):
                            df.loc[anomaly_idx, col] = day_after_val
            else:
                st.warning("  Cannot interpolate - missing surrounding days") 

        # ============================================================
        # RUN BEFORE/DURING/AFTER ANALYSIS FIRST
        # ============================================================
        st.subheader("Before/During/After Analysis")
        promo_results = analyze_promo_from_query(
            df, 
            campaign_list=[campaign_id], 
            sales_metric=sales_metric, 
            show_plots=show_basic_plots,
            generate_plots=generate_plots,
        )

        # ============================================================
        # PROPHET ANALYSIS - MOVED TO AFTER ROI ANALYSIS
        # ============================================================

        # Ensure continuous daily series for Prophet
        all_days = pd.date_range(df['ds'].min(), df['ds'].max())
        df = df.set_index('ds').reindex(all_days).fillna(0).reset_index().rename(columns={'index': 'ds'})

        # Choose which sales metric to use for Prophet analysis
        df_for_prophet = df.copy()
        df_for_prophet.rename(columns={sales_metric: 'y'}, inplace=True)

        campaign_start = df['START_DATE'].replace({0: pd.NaT}).infer_objects(copy=False).min()
        campaign_end = df['END_DATE'].replace({0: pd.NaT}).infer_objects(copy=False).max()

        # Check if sufficient before data exists
        before_period = df_for_prophet[df_for_prophet['ds'] < campaign_start]
        
        skip_prophet = len(before_period) < min_training_days
        
        # ============================================================
        # PROPHET TRAINING WITH CONDITIONAL EXECUTION
        # ============================================================
        
        if not skip_prophet:
            st.subheader("Prophet Forecast Analysis")
            
            # Use all available pre-campaign data for training (up to 6 months from query)
            df_train = df_for_prophet[df_for_prophet["ds"] < campaign_start].copy()
            
            if len(df_train) < min_training_days:
                st.warning(
                    f"Only {len(df_train)} training days available (min {min_training_days}). Results may be unreliable."
                )
            
            st.write(f"Training period: **{df_train['ds'].min().date()} → {df_train['ds'].max().date()}**")
            
            if len(df_train) < 30:
                st.warning(f"Only {len(df_train)} days available for training. Results may be unreliable.")
            
            # ============================================================
            # CONFIGURE PROPHET
            # ============================================================
            promo_start_date = campaign_start
            promo_end_date = campaign_end
            after_promo_duration = 60
            promo_duration = int((promo_end_date - promo_start_date).days)
            forecast_period = promo_duration + after_promo_duration
            m = Prophet(
                changepoint_prior_scale=0.05,    # More conservative changepoints
                seasonality_prior_scale=10,      # Standard seasonality
                weekly_seasonality=True,         # Enable weekly patterns
                daily_seasonality=False,         # Disable daily seasonality for daily data
                yearly_seasonality=True if len(df_train) > 365 else False,  
                seasonality_mode='additive',     
                interval_width=0.80              # 80% confidence intervals
            )
            
            # Add custom seasonalities if we have enough data
            if len(df_train) > 60:
                m.add_seasonality(name='monthly', period=30.5, fourier_order=5)
            
            # Fit the model
            m.fit(df_train)

            # Train separate Prophet model for visits 
            df_visits = df.copy()
            df_visits.rename(columns={'VISITS': 'y'}, inplace=True)
            df_visits_train = df_visits[df_visits["ds"] < campaign_start].copy()

            m_visits = Prophet(
                changepoint_prior_scale=0.05,
                seasonality_prior_scale=10,
                weekly_seasonality=True,
                daily_seasonality=False,
                yearly_seasonality=True if len(df_visits_train) > 365 else False,
                seasonality_mode='additive',
                interval_width=0.80
            )

            if len(df_visits_train) > 60:
                m_visits.add_seasonality(name='monthly', period=30.5, fourier_order=5)

            m_visits.fit(df_visits_train)

            # Create forecast for visits
            future_visits = pd.DataFrame({
                'ds': pd.date_range(start=promo_start_date, periods=forecast_period, freq='D')
            })
            forecast_visits = m_visits.predict(future_visits)
            
            # Create future dataframe starting from campaign start
            future = pd.DataFrame({
                'ds': pd.date_range(start=promo_start_date, periods=forecast_period, freq='D')
            })
            
            forecast = m.predict(future)
            
            # ============================================================
            # VISUALIZATION 
            # ============================================================
            
            # Add selectbox for choosing which metric to visualize
            if generate_plots: 
                chart_option = st.selectbox(
                    "Choose Prophet forecast to display:",
                    ["Sales", "Visits"],
                    key=f"chart_option_{campaign_id}"
                )
            
                fig, ax = plt.subplots(1, 1, figsize=(8, 3))  
            
                ax.axvline(promo_start_date, color='red', linestyle='--', linewidth=2, label='Promo Start')
                ax.axvline(promo_end_date, color='green', linestyle='--', linewidth=2, label='Promo End')
                ax.axvspan(promo_start_date, promo_end_date, color='red', alpha=0.1)
                
                campaign_name = df_for_prophet.get('CAMPAIGN_NAME', pd.Series(['Campaign'])).iloc[0]
                # Escape dollar signs in campaign name for matplotlib
                safe_campaign_name = campaign_name.replace('$', r'\$')
                ax.set_xlabel("Date", fontsize=8)
                ax.legend(fontsize=8)
                ax.grid(True, alpha=0.3)
                ax.tick_params(axis='both', which='major', labelsize=7)
                
                if chart_option == "Sales":
                    # SALES VISUALIZATION
                    mask_before = df_for_prophet['ds'] < promo_start_date
                    mask_during = (df_for_prophet['ds'] >= promo_start_date) & (df_for_prophet['ds'] <= promo_end_date)
                    mask_after = df_for_prophet['ds'] > promo_end_date
                    
                    ax.plot(df_for_prophet.loc[mask_before, 'ds'], df_for_prophet.loc[mask_before, 'y'], 
                            color='gray', label='Before Promo', alpha=0.7)
                    ax.plot(df_for_prophet.loc[mask_during, 'ds'], df_for_prophet.loc[mask_during, 'y'], 
                            color='red', label='During Promo', linewidth=2)
                    ax.plot(df_for_prophet.loc[mask_after, 'ds'], df_for_prophet.loc[mask_after, 'y'], 
                            color='green', label='After Promo', linewidth=2)
                    
                    # Forecast
                    ax.plot(forecast['ds'], forecast['yhat'], label='Forecast (Counterfactual)', 
                            color='blue', linestyle='--', linewidth=2)
                    ax.fill_between(forecast['ds'], forecast['yhat_lower'], forecast['yhat_upper'], 
                                    alpha=0.2, color='blue', label='Forecast Confidence')
                    
                    ax.set_ylabel(f"{sales_metric}", fontsize=8)
                    ax.set_title(f"Sales Analysis with Prophet Forecast — {safe_campaign_name}", fontsize=8)
                
                else:  # Visits
                    # VISITS VISUALIZATION
                    mask_before = df['ds'] < promo_start_date
                    mask_during = (df['ds'] >= promo_start_date) & (df['ds'] <= promo_end_date)
                    mask_after = df['ds'] > promo_end_date
                    
                    ax.plot(df.loc[mask_before, 'ds'], df.loc[mask_before, 'VISITS'], 
                            color='gray', label='Before Promo', alpha=0.7)
                    ax.plot(df.loc[mask_during, 'ds'], df.loc[mask_during, 'VISITS'], 
                            color='red', label='During Promo', linewidth=2)
                    ax.plot(df.loc[mask_after, 'ds'], df.loc[mask_after, 'VISITS'], 
                            color='green', label='After Promo', linewidth=2)
                    
                    # Visits forecast
                    ax.plot(forecast_visits['ds'], forecast_visits['yhat'], label='Forecast (Counterfactual)', 
                            color='blue', linestyle='--', linewidth=2)
                    ax.fill_between(forecast_visits['ds'], forecast_visits['yhat_lower'], forecast_visits['yhat_upper'], 
                                    alpha=0.2, color='blue', label='Forecast Confidence')
                    
                    ax.set_ylabel("Visits", fontsize=8)
                    ax.set_title(f"Visits Analysis with Prophet Forecast — {safe_campaign_name}", fontsize=8)
                
                
                fig.tight_layout()
                st.pyplot(fig)
                plt.close() 

            else:
                st.info("Plot generation is disabled.")
            
            # ============================================================
            # PROPHET METRICS FOR PROMOTION ANALYSIS
            # ============================================================
            df_eval = pd.merge(df_for_prophet, forecast[['ds', 'yhat', 'yhat_lower', 'yhat_upper']], on='ds', how='left')
            mask = (df_eval['ds'] >= promo_start_date) & (df_eval['ds'] <= promo_end_date)
            promo_period = df_eval.loc[mask]
            
            # Get visits data for the same period and merge with visits forecast
            visits_promo_period = df.loc[mask]
            forecast_visits_period = forecast_visits[forecast_visits['ds'].isin(promo_period['ds'])]
            
            total_days = len(promo_period)
            actual_total = promo_period['y'].sum()
            predicted_total = promo_period['yhat'].sum()
            incremental_sales = actual_total - predicted_total
            incremental_pct = (incremental_sales / predicted_total) * 100 if predicted_total != 0 else 0
            
            # Visits analysis
            actual_total_visits = visits_promo_period['VISITS'].sum()
            predicted_total_visits = forecast_visits_period['yhat'].sum()
            incremental_visits = actual_total_visits - predicted_total_visits
            incremental_visits_pct = (incremental_visits / predicted_total_visits) * 100 if predicted_total_visits > 0 else 0
            
            # Prophet metrics
            daily_lift = promo_period['y'] - promo_period['yhat']
            avg_daily_lift = daily_lift.mean()
            positive_lift_days = (daily_lift > 0).sum()
            negative_lift_days = (daily_lift < 0).sum()
            
            # Visit frequency analysis
            daily_visits_lift = visits_promo_period['VISITS'].values - forecast_visits_period['yhat'].values
            avg_daily_visits_lift = daily_visits_lift.mean()
            positive_visit_days = (daily_visits_lift > 0).sum()
            negative_visit_days = (daily_visits_lift < 0).sum()
            
            # Effect size and consistency
            lift_std = daily_lift.std()
            lift_consistency = 1 - (lift_std / abs(avg_daily_lift)) if avg_daily_lift != 0 else 0
            strong_positive_days = (daily_lift > daily_lift.std()).sum()
            strong_negative_days = (daily_lift < -daily_lift.std()).sum()
            
            # Visit lift consistency
            visits_lift_std = daily_visits_lift.std()
            visits_lift_consistency = 1 - (visits_lift_std / abs(avg_daily_visits_lift)) if avg_daily_visits_lift != 0 else 0
            strong_positive_visit_days = (daily_visits_lift > daily_visits_lift.std()).sum()
            strong_negative_visit_days = (daily_visits_lift < -daily_visits_lift.std()).sum()
            
            # Statistical measures for both sales and visits
            days_outside_ci = ((promo_period['y'] > promo_period['yhat_upper']) | 
                               (promo_period['y'] < promo_period['yhat_lower'])).sum()
            pct_days_outside_ci = (days_outside_ci / total_days) * 100
            
            # Visits confidence intervals
            visits_days_outside_ci = ((visits_promo_period['VISITS'].values > forecast_visits_period['yhat_upper'].values) | 
                                      (visits_promo_period['VISITS'].values < forecast_visits_period['yhat_lower'].values)).sum()
            visits_pct_days_outside_ci = (visits_days_outside_ci / total_days) * 100
            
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
                    "--- IMPACT PATTERNS ---",
                    "Days with Positive Sales Impact",
                    "Days with Negative Sales Impact",
                    "Days with Positive Visit Impact", 
                    "Days with Negative Visit Impact",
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
                    "% Visit Days Outside CI"
                ],
                "Value": [
                    f"{promo_start_date.date()} → {promo_end_date.date()}",
                    f"{total_days} days",
                    "",
                    f"${actual_total:,.0f}",
                    f"${predicted_total:,.0f}",
                    f"${incremental_sales:,.0f}",
                    f"{incremental_pct:+.1f}%",
                    f"${avg_daily_lift:+,.0f}",
                    "",
                    f"{actual_total_visits:,.0f}",
                    f"{predicted_total_visits:,.0f}",
                    f"{incremental_visits:,.0f}",
                    f"{incremental_visits_pct:+.1f}%",
                    f"{avg_daily_visits_lift:+,.1f}",
                    "",
                    f"{positive_lift_days}/{total_days} ({positive_lift_days/total_days*100:.1f}%)",
                    f"{negative_lift_days}/{total_days} ({negative_lift_days/total_days*100:.1f}%)",
                    f"{positive_visit_days}/{total_days} ({positive_visit_days/total_days*100:.1f}%)",
                    f"{negative_visit_days}/{total_days} ({negative_visit_days/total_days*100:.1f}%)",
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
                    f"{visits_pct_days_outside_ci:.1f}%"
                ]
            })
            
            st.markdown("Campaign Performance vs Prophet Baseline")
            c1, c2, c3, c4, c5, c6 = st.columns(6)
            c1.metric("Incremental Sales", f"${incremental_sales:,.0f}", f"{incremental_pct:+.1f}%")
            c2.metric("Incremental Visits", f"{incremental_visits:,.0f}", f"{incremental_visits_pct:+.1f}%")
            c3.metric("Daily Sales Lift", f"${avg_daily_lift:+,.0f}")  
            c4.metric("Daily Visits Lift", f"{avg_daily_visits_lift:+,.1f}")
            c5.metric("Positive Sales Days", f"{positive_lift_days}/{total_days}", f"{positive_lift_days/total_days*100:.0f}%")
            c6.metric("Positive Visit Days", f"{positive_visit_days}/{total_days}", f"{positive_visit_days/total_days*100:.0f}%")
            
            with st.expander("See detailed metrics table"):
                st.dataframe(metrics, use_container_width=True)
            
            safe_name = "".join(c if c.isalnum() or c in ("-", "_") else "_" for c in str(campaign_name))
            st.download_button(
                label=f"Download metrics — {campaign_name}",
                data=metrics.to_csv(index=False).encode('utf-8'),
                file_name=f"prophet_metrics_{campaign_id}_{safe_name}.csv",
                mime="text/csv",
                key=f"dl_metrics_{campaign_id}"
            )
            
            results[campaign_id] = {"data": df_for_prophet, "forecast": forecast, "metrics": metrics}

        else:
            # ============================================================
            # VISUALIZATION WHEN PROPHET IS SKIPPED
            # ============================================================
            st.markdown("Prophet Analysis Skipped")
            st.warning(f"Only {len(before_period)} days before campaign (min {min_training_days} required)")
            
            fig2, ax2 = plt.subplots(figsize=(8, 3))
            ax2.plot(df_for_prophet['ds'], df_for_prophet['y'], color="blue", label="Sales")
            ax2.axvspan(campaign_start, campaign_end, color='red', alpha=0.1, label='Promo Period')
            ax2.axvline(campaign_start, color='red', linestyle='--', linewidth=2, label='Promo Start')
            ax2.axvline(campaign_end, color='green', linestyle='--', linewidth=2, label='Promo End')
            campaign_name = df_for_prophet.get('CAMPAIGN_NAME', pd.Series(['Campaign'])).iloc[0]
            safe_campaign_name = campaign_name.replace('$', r'\$')
            ax2.set_title(f"Daily Sales Trend — {safe_campaign_name} (Prophet Skipped)", fontsize=10)
            ax2.set_xlabel("Date", fontsize=8)
            ax2.set_ylabel("Sales (y)", fontsize=8)
            ax2.legend()
            ax2.grid(True)
            st.pyplot(fig2)
            plt.close()  

    return results, campaign_summary_df # if 'campaign_summary_df' in locals() else None

def get_cluster_users(session, cluster_number):
    """
    Get list of Punchh User IDs for a specific cluster.
    """
    
    query = f"""
    SELECT PUNCHH_USER_ID 
    FROM EY.ADMIN."10_2_clusters"
    WHERE CLUSTER = {cluster_number}
    """
    
    df = session.sql(query).to_pandas()
    user_ids = df['PUNCHH_USER_ID'].astype(str).tolist()
    
    st.info(f"Found {len(user_ids)} users in cluster {cluster_number}")
    
    return user_ids

def get_recent_campaigns(session, num=5, start_date=None, end_date=None, brand_name="Carl''s Jr."):
    """
    Get recent campaigns from Snowflake based on END_DATE or campaigns running during a specific period.
    Only returns campaigns that ended at least 7 days before today to ensure sufficient post-campaign data.
    Excludes campaigns with "birthday" or "daily-appy" in the name and campaigns longer than 100 days.
    Also excludes campaigns with fewer than 100,000 users.
    """
    
    base_filters = f"""
        BRAND_NAME = '{brand_name}'
        AND CAMPAIGN_NAME IS NOT NULL 
        AND CAMPAIGN_NAME != ''
        AND TRIM(CAMPAIGN_NAME) != ''
        AND START_DATE IS NOT NULL
        AND END_DATE IS NOT NULL
        AND START_DATE <= END_DATE
        AND END_DATE <= DATEADD('day', -7, CURRENT_DATE())
        AND UPPER(CAMPAIGN_NAME) NOT LIKE '%BIRTHDAY%'
        AND UPPER(CAMPAIGN_NAME) NOT LIKE '%DAILY-APPY%'
        AND DATEDIFF('day', START_DATE, END_DATE) <= 100
    """
    
    if start_date is not None and end_date is not None:
        # Get campaigns running during the specified period (with 7-day buffer)
        query = f"""
        WITH campaign_candidates AS (
            SELECT CAMPAIGN_ID, CAMPAIGN_NAME, END_DATE
            FROM EY.DIM.CAMPAIGN
            WHERE {base_filters}
              AND START_DATE <= '{end_date}'
              AND END_DATE >= '{start_date}'
        ),
        campaign_user_counts AS (
            SELECT 
                c.CAMPAIGN_ID,
                c.CAMPAIGN_NAME,
                c.END_DATE,
                COUNT(DISTINCT o.PUNCHH_USER_ID) AS USER_COUNT
            FROM campaign_candidates c
            JOIN EY.REPORTING.OFFER_REDEMPTION o 
                ON c.CAMPAIGN_ID = o.CAMPAIGN_ID
                AND o.BRAND_NAME = '{brand_name}'
            GROUP BY c.CAMPAIGN_ID, c.CAMPAIGN_NAME, c.END_DATE
        )
        SELECT CAMPAIGN_ID, CAMPAIGN_NAME, END_DATE
        FROM campaign_user_counts
        WHERE USER_COUNT >= 100000
        ORDER BY END_DATE DESC
        """
    elif end_date is not None:
        # Get campaigns that ended on or before the specified end_date (with 7-day buffer)
        query = f"""
        WITH campaign_candidates AS (
            SELECT CAMPAIGN_ID, CAMPAIGN_NAME, END_DATE
            FROM EY.DIM.CAMPAIGN
            WHERE {base_filters}
              AND END_DATE <= '{end_date}'
            ORDER BY END_DATE DESC
        ),
        campaign_user_counts AS (
            SELECT 
                c.CAMPAIGN_ID,
                c.CAMPAIGN_NAME,
                c.END_DATE,
                COUNT(DISTINCT o.PUNCHH_USER_ID) AS USER_COUNT,
                ROW_NUMBER() OVER (ORDER BY c.END_DATE DESC) as rn
            FROM campaign_candidates c
            JOIN EY.REPORTING.OFFER_REDEMPTION o 
                ON c.CAMPAIGN_ID = o.CAMPAIGN_ID
                AND o.BRAND_NAME = '{brand_name}'
            GROUP BY c.CAMPAIGN_ID, c.CAMPAIGN_NAME, c.END_DATE
        )
        SELECT CAMPAIGN_ID, CAMPAIGN_NAME, END_DATE
        FROM campaign_user_counts
        WHERE USER_COUNT >= 100000
        ORDER BY END_DATE DESC
        LIMIT {num}
        """
    elif start_date is not None:
        # Get campaigns that started on or after the specified start_date (with 7-day buffer)
        query = f"""
        WITH campaign_candidates AS (
            SELECT CAMPAIGN_ID, CAMPAIGN_NAME, END_DATE
            FROM EY.DIM.CAMPAIGN
            WHERE {base_filters}
              AND START_DATE >= '{start_date}'
        ),
        campaign_user_counts AS (
            SELECT 
                c.CAMPAIGN_ID,
                c.CAMPAIGN_NAME,
                c.END_DATE,
                COUNT(DISTINCT o.PUNCHH_USER_ID) AS USER_COUNT
            FROM campaign_candidates c
            JOIN EY.REPORTING.OFFER_REDEMPTION o 
                ON c.CAMPAIGN_ID = o.CAMPAIGN_ID
                AND o.BRAND_NAME = '{brand_name}'
            GROUP BY c.CAMPAIGN_ID, c.CAMPAIGN_NAME, c.END_DATE
        )
        SELECT CAMPAIGN_ID, CAMPAIGN_NAME, END_DATE
        FROM campaign_user_counts
        WHERE USER_COUNT >= 100000
        ORDER BY END_DATE DESC
        LIMIT {num}
        """
    else:
        # Get most recent campaigns based on END_DATE (with 7-day buffer)
        query = f"""
        WITH campaign_candidates AS (
            SELECT CAMPAIGN_ID, CAMPAIGN_NAME, END_DATE
            FROM EY.DIM.CAMPAIGN
            WHERE {base_filters}
        ),
        campaign_user_counts AS (
            SELECT 
                c.CAMPAIGN_ID,
                c.CAMPAIGN_NAME,
                c.END_DATE,
                COUNT(DISTINCT o.PUNCHH_USER_ID) AS USER_COUNT
            FROM campaign_candidates c
            JOIN EY.REPORTING.OFFER_REDEMPTION o 
                ON c.CAMPAIGN_ID = o.CAMPAIGN_ID
                AND o.BRAND_NAME = '{brand_name}'
            GROUP BY c.CAMPAIGN_ID, c.CAMPAIGN_NAME, c.END_DATE
        )
        SELECT CAMPAIGN_ID, CAMPAIGN_NAME, END_DATE
        FROM campaign_user_counts
        WHERE USER_COUNT >= 100000
        ORDER BY END_DATE DESC
        LIMIT {num}
        """
    
    result = session.sql(query).collect()
    
    st.info(f"Found {len(result)} qualifying campaigns (with ≥100,000 users)")
    if result:
        st.info(f"Most recent qualifying campaign ended on: {result[0][2]}")
    
    return [row[0] for row in result]

def get_campaign_metrics_dataframe(
    session, 
    campaign_ids, 
    brand_name=None,
    punchh_user_ids=None
):
    """
    Get comprehensive campaign metrics for one or multiple campaigns without any visualization.
    Returns a dataframe with all metrics for analysis including both gross and net sales.
    
    Parameters:
    -----------
    session : snowflake session
    campaign_ids : list or int/str
        Campaign IDs to analyze
    brand_name : str
        Brand name filter
    punchh_user_ids : list, optional
        List of specific Punchh User IDs to analyze
    
    Returns:
    --------
    pd.DataFrame
        Comprehensive dataframe with all campaign metrics for both gross and net sales
    """
    
    if isinstance(campaign_ids, (int, str)):
        campaign_ids = [campaign_ids]

    if brand_name is None:
        brand_name = "Carl''s Jr."

    all_campaign_data = []

    for campaign_id in campaign_ids:
        
        # Build the user filter condition
        user_filter_condition = ""
        temp_table_name = None
        
        if punchh_user_ids:
            if len(punchh_user_ids) > 200000:
                # For very large lists, create a temporary table
                import random
                temp_table_name = f"TEMP_USER_FILTER_{random.randint(10000, 99999)}"
                
                user_df = session.create_dataframe(
                    [(uid,) for uid in punchh_user_ids], 
                    schema=["PUNCHH_USER_ID"]
                )
                user_df.write.mode("overwrite").save_as_table(temp_table_name, table_type="temporary")
                
                user_filter_condition = f"AND EXISTS (SELECT 1 FROM {temp_table_name} t WHERE t.PUNCHH_USER_ID = o.PUNCHH_USER_ID)"
                
            else:
                user_ids_str = "', '".join(str(uid) for uid in punchh_user_ids)
                user_filter_condition = f"AND o.PUNCHH_USER_ID IN ('{user_ids_str}')"

        # Get user count and redemption metrics
        count_query = f"""
        WITH campaign_stats AS (
            SELECT 
                COUNT(DISTINCT o.PUNCHH_USER_ID) AS USER_COUNT,
                COUNT(DISTINCT CASE WHEN o.IS_REDEEMED = TRUE THEN o.PUNCHH_USER_ID END) AS REDEEMED_USERS
            FROM EY.REPORTING.OFFER_REDEMPTION o
            JOIN EY.DIM.CAMPAIGN c ON o.CAMPAIGN_ID = c.CAMPAIGN_ID
            WHERE o.CAMPAIGN_ID = '{campaign_id}'
              AND o.BRAND_NAME = '{brand_name}'
              {user_filter_condition}
        )
        SELECT 
            USER_COUNT,
            REDEEMED_USERS,
            CASE 
                WHEN USER_COUNT > 0 THEN (REDEEMED_USERS::FLOAT / USER_COUNT::FLOAT) * 100 
                ELSE 0 
            END AS REDEMPTION_RATE_PCT
        FROM campaign_stats
        """
        
        user_count_df = session.sql(count_query).collect()
        user_count = user_count_df[0]["USER_COUNT"]
        redeemed_users = user_count_df[0]["REDEEMED_USERS"]
        redemption_rate = user_count_df[0]["REDEMPTION_RATE_PCT"]

        # Main data query
        query = f"""
        WITH campaign_dates AS (
            SELECT 
                CAMPAIGN_ID,
                CAMPAIGN_NAME,
                START_DATE AS CAMPAIGN_START_DATE,
                END_DATE AS CAMPAIGN_DEFAULT_END_DATE
            FROM EY.DIM.CAMPAIGN
            WHERE CAMPAIGN_ID = '{campaign_id}'
        ),
        offer_with_corrected_dates AS (
            SELECT DISTINCT 
                o.PUNCHH_USER_ID,
                o.BRAND_NAME,
                o.CAMPAIGN_ID,
                o.CAMPAIGN_NAME,
                o.REDEEMABLE_NAME,
                cd.CAMPAIGN_START_DATE AS START_DATE,
                COALESCE(o.END_DATE, cd.CAMPAIGN_DEFAULT_END_DATE) AS END_DATE
            FROM EY.REPORTING.OFFER_REDEMPTION o
            JOIN campaign_dates cd 
                ON o.CAMPAIGN_ID = cd.CAMPAIGN_ID
            WHERE o.CAMPAIGN_ID = '{campaign_id}'
              AND o.BRAND_NAME = '{brand_name}'
              {user_filter_condition}
        ),
        sales_agg AS (
            SELECT
                PUNCHH_USER_ID,
                BRAND_NAME,
                BUSINESS_DATE,
                SUM(NET_FOOD_SALES_AMOUNT + DISCOUNT_AMOUNT) AS GROSS_SALES,
                SUM(NET_FOOD_SALES_AMOUNT) AS NET_SALES,
                SUM(DISCOUNT_AMOUNT) AS DISCOUNT_AMOUNT,
                COUNT(*) AS VISITS
            FROM EY.FACT.SALES_ORDER_EXTENDED
            GROUP BY PUNCHH_USER_ID, BRAND_NAME, BUSINESS_DATE
        )
        SELECT
            ow.PUNCHH_USER_ID,
            ow.CAMPAIGN_ID,
            ow.CAMPAIGN_NAME,
            ow.REDEEMABLE_NAME,
            ow.START_DATE,
            ow.END_DATE,
            s.BUSINESS_DATE AS DS,
            COALESCE(s.VISITS, 0) AS VISITS,
            COALESCE(s.GROSS_SALES, 0) AS GROSS_SALES,
            COALESCE(s.NET_SALES, 0) AS NET_SALES,
            COALESCE(s.DISCOUNT_AMOUNT, 0) AS DISCOUNT_AMOUNT
        FROM offer_with_corrected_dates ow
        LEFT JOIN sales_agg s
          ON ow.PUNCHH_USER_ID = s.PUNCHH_USER_ID
          AND ow.BRAND_NAME = s.BRAND_NAME
          AND s.BUSINESS_DATE BETWEEN DATEADD(month, -6, ow.START_DATE)
                                   AND DATEADD(month, 1, ow.END_DATE)
        ORDER BY ow.PUNCHH_USER_ID, s.BUSINESS_DATE
        """

        try:
            df = session.sql(query).to_pandas()
            
            if temp_table_name:
                try:
                    session.sql(f"DROP TABLE IF EXISTS {temp_table_name}").collect()
                except:
                    pass  
                    
            if df.empty:
                continue

        except Exception as e:
            if temp_table_name:
                try:
                    session.sql(f"DROP TABLE IF EXISTS {temp_table_name}").collect()
                except:
                    pass
            continue
        
        # Data preparation
        df.rename(columns={"DS": "ds"}, inplace=True)
        df['ds'] = pd.to_datetime(df['ds'], errors='coerce')
        df['START_DATE'] = pd.to_datetime(df['START_DATE'], errors='coerce')
        df['END_DATE'] = pd.to_datetime(df['END_DATE'], errors='coerce')

        today = pd.Timestamp.now().normalize()
        
        # Handle future end dates
        future_end_dates = df['END_DATE'] > today
        if future_end_dates.any():
            df.loc[future_end_dates, 'END_DATE'] = today
            df = df[df['ds'] <= today].copy()

        # Aggregate by day
        df = (
            df.groupby('ds', as_index=False)
            .agg({
                'VISITS': 'sum',
                'GROSS_SALES': 'sum',
                'NET_SALES': 'sum',
                'DISCOUNT_AMOUNT': 'sum',
                'CAMPAIGN_ID': 'first',
                'CAMPAIGN_NAME': 'first',
                'START_DATE': 'min',
                'END_DATE': 'max'
            })
            .sort_values('ds')
        )

        # Handle February 10th anomaly
        anomaly_date = pd.to_datetime('2025-02-10')
        if anomaly_date in df['ds'].values:
            anomaly_idx = df[df['ds'] == anomaly_date].index[0]
            day_before_idx = anomaly_idx - 1
            day_after_idx = anomaly_idx + 1
            

            if day_before_idx >= 0 and day_after_idx < len(df):
                for col in ['VISITS', 'GROSS_SALES', 'NET_SALES']:
                    if col in df.columns:
                        day_before_val = df.loc[day_before_idx, col]
                        day_after_val = df.loc[day_after_idx, col]
            
                        if pd.notna(day_before_val) and pd.notna(day_after_val):
                            avg_val = (day_before_val + day_after_val) / 2
            
                            # Check and cast column to float if it's currently int
                            if np.issubdtype(df[col].dtype, np.integer):
                                df[col] = df[col].astype(float)
            
                            df.loc[anomaly_idx, col] = avg_val


        # Get campaign info
        campaign_name = df['CAMPAIGN_NAME'].iloc[0]
        start_promo = df['START_DATE'].iloc[0]
        end_promo = df['END_DATE'].iloc[0]
        
        # Calculate promotion duration
        promo_duration = (end_promo - start_promo).days + 1

        # Define periods
        before_df = df[df['ds'] < start_promo]
        during_df = df[(df['ds'] >= start_promo) & (df['ds'] <= end_promo)]
        after_df = df[df['ds'] > end_promo]

        # Create comparison periods
        if not before_df.empty:
            if promo_duration < 30:
                equal_before_start = start_promo - pd.Timedelta(days=30)
                comparison_period_label = "Last 30 Days"
            else:
                equal_before_start = start_promo - pd.Timedelta(days=promo_duration)
                comparison_period_label = f"Last {promo_duration} Days"
            
            equal_before_df = df[
                (df['ds'] >= equal_before_start) & 
                (df['ds'] < start_promo)
            ]
        else:
            equal_before_df = before_df
            comparison_period_label = "Before"
        
        if not after_df.empty:
            equal_after_end = end_promo + pd.Timedelta(days=promo_duration)
            equal_after_df = df[
                (df['ds'] > end_promo) & 
                (df['ds'] <= equal_after_end)
            ]
        else:
            equal_after_df = after_df

        # Calculate metrics for both gross and net sales
        def safe_mean(series):
            s = series.replace([np.inf, -np.inf], np.nan)
            return s.mean()

        def period_metrics(df_period, label):
            total_days = df_period['ds'].nunique()
            total_visits = df_period["VISITS"].sum()
            total_gross_sales = df_period["GROSS_SALES"].sum()
            total_net_sales = df_period["NET_SALES"].sum()
            total_discount = df_period["DISCOUNT_AMOUNT"].sum()

            visits_per_day = total_visits / total_days if total_days > 0 else np.nan
            gross_sales_per_day = total_gross_sales / total_days if total_days > 0 else np.nan
            net_sales_per_day = total_net_sales / total_days if total_days > 0 else np.nan
            discount_per_day = total_discount / total_days if total_days > 0 else np.nan
            
            # Average tickets for both gross and net
            daily_gross_avg_tickets = (df_period["GROSS_SALES"] / df_period['VISITS'].replace(0, np.nan))
            daily_net_avg_tickets = (df_period["NET_SALES"] / df_period['VISITS'].replace(0, np.nan))
            gross_avg_ticket = safe_mean(daily_gross_avg_tickets)
            net_avg_ticket = safe_mean(daily_net_avg_tickets)

            return {
                "period": label,
                "days": int(total_days) if total_days == total_days else 0,
                "visits_per_day": visits_per_day,
                "gross_sales_per_day": gross_sales_per_day,
                "net_sales_per_day": net_sales_per_day,
                "gross_avg_ticket_per_day": gross_avg_ticket,
                "net_avg_ticket_per_day": net_avg_ticket,
                "discount_per_day": discount_per_day,
                "total_visits": total_visits,
                "total_gross_sales": total_gross_sales,
                "total_net_sales": total_net_sales,
                "total_discount": total_discount,
            }

        # Calculate period metrics
        periods = [("Before", equal_before_df), ("During", during_df), ("After", equal_after_df)]
        have_before = not equal_before_df.empty
        
        before_metrics = period_metrics(equal_before_df, "Before") if have_before else {}
        during_metrics = period_metrics(during_df, "During")
        after_metrics = period_metrics(equal_after_df, "After") if not equal_after_df.empty else {}

        # Calculate deltas
        def delta_abs(before, current):
            if pd.isna(before) or pd.isna(current):
                return np.nan
            return current - before

        def delta_pct(before, current):
            if pd.isna(before) or before == 0 or pd.isna(current):
                return np.nan
            return (current / before) - 1.0

        # ROI calculations (using NET sales for ROI as per original logic)
        roi_metrics = {}
        if have_before and 'DISCOUNT_AMOUNT' in df.columns:
            # Calculate net sales metrics for ROI
            before_net_total = equal_before_df["NET_SALES"].sum() if not equal_before_df.empty else 0
            during_net_total = during_df["NET_SALES"].sum() if not during_df.empty else 0
            before_days = equal_before_df['ds'].nunique() if not equal_before_df.empty else 1
            during_days = during_df['ds'].nunique() if not during_df.empty else 1
            
            before_net_sales_per_day = before_net_total / before_days if before_days > 0 else 0
            during_net_sales_per_day = during_net_total / during_days if during_days > 0 else 0
            
            incremental_net_sales_per_day = during_net_sales_per_day - before_net_sales_per_day
            total_incremental_net_sales = incremental_net_sales_per_day * promo_duration
            
            # Also calculate gross sales ROI metrics
            before_gross_total = equal_before_df["GROSS_SALES"].sum() if not equal_before_df.empty else 0
            during_gross_total = during_df["GROSS_SALES"].sum() if not during_df.empty else 0
            
            before_gross_sales_per_day = before_gross_total / before_days if before_days > 0 else 0
            during_gross_sales_per_day = during_gross_total / during_days if during_days > 0 else 0
            
            incremental_gross_sales_per_day = during_gross_sales_per_day - before_gross_sales_per_day
            total_incremental_gross_sales = incremental_gross_sales_per_day * promo_duration
            
            promotion_cost = during_metrics.get("total_discount", 0)
            
            if promotion_cost > 0:
                # Net sales ROI
                net_profit = total_incremental_net_sales - promotion_cost
                net_roi_ratio = total_incremental_net_sales / promotion_cost
                net_roi_percentage = (net_profit / promotion_cost) * 100
                
                # Gross sales ROI
                gross_profit = total_incremental_gross_sales - promotion_cost
                gross_roi_ratio = total_incremental_gross_sales / promotion_cost
                gross_roi_percentage = (gross_profit / promotion_cost) * 100
                
                roi_metrics = {
                    "promotion_cost": promotion_cost,
                    
                    # Net sales ROI metrics
                    "incremental_net_sales": total_incremental_net_sales,
                    "net_profit": net_profit,
                    "net_roi_ratio": net_roi_ratio,
                    "net_roi_percentage": net_roi_percentage,
                    "before_net_sales_per_day": before_net_sales_per_day,
                    "during_net_sales_per_day": during_net_sales_per_day,
                    "incremental_net_sales_per_day": incremental_net_sales_per_day,
                    
                    # Gross sales ROI metrics
                    "incremental_gross_sales": total_incremental_gross_sales,
                    "gross_profit": gross_profit,
                    "gross_roi_ratio": gross_roi_ratio,
                    "gross_roi_percentage": gross_roi_percentage,
                    "before_gross_sales_per_day": before_gross_sales_per_day,
                    "during_gross_sales_per_day": during_gross_sales_per_day,
                    "incremental_gross_sales_per_day": incremental_gross_sales_per_day
                }

        # Compile all metrics for this campaign
        campaign_data = {
            "campaign_id": campaign_id,
            "campaign_name": campaign_name,
            "start_date": start_promo,
            "end_date": end_promo,
            "promo_duration": promo_duration,
            "number_of_users": user_count,
            "number_of_redeemed_users": redeemed_users,
            "redemption_rate_percent": redemption_rate,
            "comparison_period_label": comparison_period_label,
            
            # Before period metrics (both gross and net)
            "before_days": before_metrics.get("days", np.nan),
            "before_visits_per_day": before_metrics.get("visits_per_day", np.nan),
            "before_gross_sales_per_day": before_metrics.get("gross_sales_per_day", np.nan),
            "before_net_sales_per_day": before_metrics.get("net_sales_per_day", np.nan),
            "before_gross_avg_ticket_per_day": before_metrics.get("gross_avg_ticket_per_day", np.nan),
            "before_net_avg_ticket_per_day": before_metrics.get("net_avg_ticket_per_day", np.nan),
            "before_discount_per_day": before_metrics.get("discount_per_day", np.nan),
            "before_total_visits": before_metrics.get("total_visits", np.nan),
            "before_total_gross_sales": before_metrics.get("total_gross_sales", np.nan),
            "before_total_net_sales": before_metrics.get("total_net_sales", np.nan),
            "before_total_discount": before_metrics.get("total_discount", np.nan),
            
            # During period metrics (both gross and net)
            "during_days": during_metrics.get("days", np.nan),
            "during_visits_per_day": during_metrics.get("visits_per_day", np.nan),
            "during_gross_sales_per_day": during_metrics.get("gross_sales_per_day", np.nan),
            "during_net_sales_per_day": during_metrics.get("net_sales_per_day", np.nan),
            "during_gross_avg_ticket_per_day": during_metrics.get("gross_avg_ticket_per_day", np.nan),
            "during_net_avg_ticket_per_day": during_metrics.get("net_avg_ticket_per_day", np.nan),
            "during_discount_per_day": during_metrics.get("discount_per_day", np.nan),
            "during_total_visits": during_metrics.get("total_visits", np.nan),
            "during_total_gross_sales": during_metrics.get("total_gross_sales", np.nan),
            "during_total_net_sales": during_metrics.get("total_net_sales", np.nan),
            "during_total_discount": during_metrics.get("total_discount", np.nan),
            
            # After period metrics (both gross and net)
            "after_days": after_metrics.get("days", np.nan),
            "after_visits_per_day": after_metrics.get("visits_per_day", np.nan),
            "after_gross_sales_per_day": after_metrics.get("gross_sales_per_day", np.nan),
            "after_net_sales_per_day": after_metrics.get("net_sales_per_day", np.nan),
            "after_gross_avg_ticket_per_day": after_metrics.get("gross_avg_ticket_per_day", np.nan),
            "after_net_avg_ticket_per_day": after_metrics.get("net_avg_ticket_per_day", np.nan),
            "after_discount_per_day": after_metrics.get("discount_per_day", np.nan),
            "after_total_visits": after_metrics.get("total_visits", np.nan),
            "after_total_gross_sales": after_metrics.get("total_gross_sales", np.nan),
            "after_total_net_sales": after_metrics.get("total_net_sales", np.nan),
            "after_total_discount": after_metrics.get("total_discount", np.nan),
        }

        # Add delta calculations if we have before period
        if have_before:
            before_visits = before_metrics.get("visits_per_day", np.nan)
            before_gross_sales = before_metrics.get("gross_sales_per_day", np.nan)
            before_net_sales = before_metrics.get("net_sales_per_day", np.nan)
            before_gross_ticket = before_metrics.get("gross_avg_ticket_per_day", np.nan)
            before_net_ticket = before_metrics.get("net_avg_ticket_per_day", np.nan)
            before_discount = before_metrics.get("discount_per_day", np.nan)
            
            # During vs Before deltas
            campaign_data.update({
                # Visits deltas
                "delta_visits_during_vs_before_abs": delta_abs(before_visits, during_metrics.get("visits_per_day", np.nan)),
                "delta_visits_during_vs_before_pct": delta_pct(before_visits, during_metrics.get("visits_per_day", np.nan)),
                
                # Gross sales deltas
                "delta_gross_sales_during_vs_before_abs": delta_abs(before_gross_sales, during_metrics.get("gross_sales_per_day", np.nan)),
                "delta_gross_sales_during_vs_before_pct": delta_pct(before_gross_sales, during_metrics.get("gross_sales_per_day", np.nan)),
                
                # Net sales deltas
                "delta_net_sales_during_vs_before_abs": delta_abs(before_net_sales, during_metrics.get("net_sales_per_day", np.nan)),
                "delta_net_sales_during_vs_before_pct": delta_pct(before_net_sales, during_metrics.get("net_sales_per_day", np.nan)),
                
                # Gross ticket deltas
                "delta_gross_ticket_during_vs_before_abs": delta_abs(before_gross_ticket, during_metrics.get("gross_avg_ticket_per_day", np.nan)),
                "delta_gross_ticket_during_vs_before_pct": delta_pct(before_gross_ticket, during_metrics.get("gross_avg_ticket_per_day", np.nan)),
                
                # Net ticket deltas
                "delta_net_ticket_during_vs_before_abs": delta_abs(before_net_ticket, during_metrics.get("net_avg_ticket_per_day", np.nan)),
                "delta_net_ticket_during_vs_before_pct": delta_pct(before_net_ticket, during_metrics.get("net_avg_ticket_per_day", np.nan)),
                
                # Discount deltas
                "delta_discount_during_vs_before_abs": delta_abs(before_discount, during_metrics.get("discount_per_day", np.nan)),
                "delta_discount_during_vs_before_pct": delta_pct(before_discount, during_metrics.get("discount_per_day", np.nan)),
            })
            
            # After vs Before deltas (if we have after period)
            if after_metrics:
                campaign_data.update({
                    # Visits deltas
                    "delta_visits_after_vs_before_abs": delta_abs(before_visits, after_metrics.get("visits_per_day", np.nan)),
                    "delta_visits_after_vs_before_pct": delta_pct(before_visits, after_metrics.get("visits_per_day", np.nan)),
                    
                    # Gross sales deltas
                    "delta_gross_sales_after_vs_before_abs": delta_abs(before_gross_sales, after_metrics.get("gross_sales_per_day", np.nan)),
                    "delta_gross_sales_after_vs_before_pct": delta_pct(before_gross_sales, after_metrics.get("gross_sales_per_day", np.nan)),
                    
                    # Net sales deltas
                    "delta_net_sales_after_vs_before_abs": delta_abs(before_net_sales, after_metrics.get("net_sales_per_day", np.nan)),
                    "delta_net_sales_after_vs_before_pct": delta_pct(before_net_sales, after_metrics.get("net_sales_per_day", np.nan)),
                    
                    # Gross ticket deltas
                    "delta_gross_ticket_after_vs_before_abs": delta_abs(before_gross_ticket, after_metrics.get("gross_avg_ticket_per_day", np.nan)),
                    "delta_gross_ticket_after_vs_before_pct": delta_pct(before_gross_ticket, after_metrics.get("gross_avg_ticket_per_day", np.nan)),
                    
                    # Net ticket deltas
                    "delta_net_ticket_after_vs_before_abs": delta_abs(before_net_ticket, after_metrics.get("net_avg_ticket_per_day", np.nan)),
                    "delta_net_ticket_after_vs_before_pct": delta_pct(before_net_ticket, after_metrics.get("net_avg_ticket_per_day", np.nan)),
                    
                    # Discount deltas
                    "delta_discount_after_vs_before_abs": delta_abs(before_discount, after_metrics.get("discount_per_day", np.nan)),
                    "delta_discount_after_vs_before_pct": delta_pct(before_discount, after_metrics.get("discount_per_day", np.nan)),
                })

        # Add ROI metrics
        campaign_data.update(roi_metrics)
        
        all_campaign_data.append(campaign_data)

    # Convert to DataFrame
    if all_campaign_data:
        results_df = pd.DataFrame(all_campaign_data)
        
        # Sort by net ROI if available, otherwise by end date
        if 'net_roi_ratio' in results_df.columns:
            results_df = results_df.sort_values('net_roi_ratio', ascending=False, na_position='last')
        else:
            results_df = results_df.sort_values('end_date', ascending=False)
            
        return results_df
    else:
        return pd.DataFrame()  # Return empty dataframe if no data

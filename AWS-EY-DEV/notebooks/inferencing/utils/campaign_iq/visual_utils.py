"""
Visualization utilities for campaign performance and Prophet forecast analysis.

This module provides:
- Plotting of before, during, and after campaign metrics on a Matplotlib axis.
- Visualization of Prophet forecast results (yhat with confidence intervals) alongside actuals.

Notes
-----
- Assumes input DataFrames contain a ``ds`` column (datetime-like) and relevant numeric columns.
- Uses helper functions from ``helper_utils`` for ticket calculations and sales label formatting.
- Designed to render into a Matplotlib-like axis (`ax`) that supports standard plotting methods.
"""

import pandas as pd
import matplotlib.dates as mdates
from . import helper_utils as hlp
from typing import Any


# Visualization functions
def plot_before_during_after(
    ax: Any,
    before_df: pd.DataFrame,
    during_df: pd.DataFrame,
    after_df: pd.DataFrame,
    label: str,
    sales_col: str,
    comparison_days: int,
    start_promo: pd.Timestamp,
    end_promo: pd.Timestamp,
    campaign_name: str,
    redeemable_name: str,
    during_color: str = "blue",
    after_color: str = "orange"
) -> None:
    """
    Plot before, during, and after promo metrics on a Matplotlib axis.

    When ``label != "ticket"``, the function plots the values of the specified column
    directly (with NaNs filled as zeros for consistent lines). When ``label == "ticket"``,
    it computes and plots the daily ticket value as ``sales_col / VISITS`` using
    :func:`helper_utils.calc_daily_ticket`, and overlays horizontal lines for segment
    averages.

    Parameters
    ----------
    ax : matplotlib.axes.Axes
        Axis to draw the plot on.
    before_df : pandas.DataFrame
        Data for the period before the promotion. Expects columns ``ds`` and the target ``label``.
    during_df : pandas.DataFrame
        Data for the period during the promotion.
    after_df : pandas.DataFrame
        Data for the period after the promotion.
    label : str
        Column name to plot (e.g., ``"VISITS"``, ``"GROSS_SALES"``, or ``"ticket"``).
    sales_col : str
        Sales column to use when computing ticket values (only used if ``label == "ticket"``).
    comparison_days: int
        Time window period where if before_df is empty, to backfill the dataframe with zeros
    start_promo : pandas.Timestamp
        Promotion start date.
    end_promo : pandas.Timestamp
        Promotion end date.
    campaign_name : str
        Name of the campaign for chart titling.
    during_color : str, default "blue"
        Line color for the "during promo" segment.
    after_color : str, default "orange"
        Line color for the "after promo" segment.

    Returns
    -------
    None
        The function modifies the provided axis in place.

    Notes
    -----
    - Shades the promo period using ``ax.axvspan(start_promo, end_promo, ...)``.
    - Applies grid, legend, and tick label sizing for compact visuals.
    - For ticket plots, draws dotted horizontal lines indicating average ticket
      per segment (before/during/after) when available.
    """
    if label != "ticket":
        before_df.loc[:, label] = before_df[label].fillna(0)
        during_df.loc[:, label] = during_df[label].fillna(0)
        after_df.loc[:, label] = after_df[label].fillna(0)

        # If there are not enough valid days (less than threshold) or no data at all,
        # create a zero baseline to maintain chart consistency
        if before_df.empty:
            before_index = pd.date_range(
                end=start_promo - pd.Timedelta(days=1), periods=comparison_days, freq="D")
            before_line = pd.Series(0.0, index=before_index)
            ax.plot(
                before_line.index,
                before_line.values,
                color="gray",
                label="Before Promo",
                alpha=0.6
            )
        else:
            # Plot actual "before promo" data if sufficient data points exist
            ax.plot(
                before_df["ds"],
                before_df[label],
                color="gray",
                label="Before Promo",
                alpha=0.6
            )

        # Plot during data
        ax.plot(
            during_df["ds"],
            during_df[label],
            color=during_color,
            label="During Promo",
            linewidth=2
        )

        # Plot after data
        if not after_df.empty:
            ax.plot(
                after_df["ds"],
                after_df[label],
                color=after_color,
                label="After Promo",
                linewidth=2
            )
        ax.axvspan(
            start_promo,
            end_promo,
            color=during_color,
            alpha=0.1,
            label="Promo Period"
        )

        ax.set_title(
            f"{label} — {campaign_name}\nRedeemable: {redeemable_name}", fontsize=8)
        ax.set_xlabel("Date", fontsize=8)
        ax.set_ylabel(f"{label}", fontsize=8)

    else:
        if not before_df.empty:
            before_ticket = hlp.calc_daily_ticket(before_df, sales_col)
            ax.plot(
                before_df["ds"],
                before_ticket,
                color="gray",
                alpha=0.6,
                label="Before Promo"
            )
            ax.axhline(
                y=before_ticket.mean(),
                color="gray",
                linestyle=":",
                alpha=0.8,
                label=f"Before Avg: ${before_ticket.mean():.2f}"
            )
        during_ticket = hlp.calc_daily_ticket(during_df, sales_col)
        ax.plot(
            during_df["ds"],
            during_ticket,
            color=during_color,
            linewidth=2,
            label="During Promo"
        )
        ax.axhline(
            y=during_ticket.mean(),
            color=during_color,
            linestyle=":",
            alpha=0.8,
            label=f"During Avg: ${during_ticket.mean():.2f}"
        )

        if not after_df.empty:
            after_ticket = hlp.calc_daily_ticket(after_df, sales_col)
            ax.plot(
                after_df["ds"],
                after_ticket,
                color=after_color,
                linewidth=2,
                label="After Promo"
            )
            ax.axhline(
                y=after_ticket.mean(),
                color=after_color,
                linestyle=":",
                alpha=0.8,
                label=f"After Avg: ${after_ticket.mean():.2f}"
            )
        ax.set_title(
            f"Daily {hlp.sales_label_for_display(sales_col)} Avg Ticket — {campaign_name}\nRedeemable: {redeemable_name}", fontsize=8)
        ax.set_xlabel("Date", fontsize=8)
        ax.set_ylabel(
            f"{hlp.sales_label_for_display(sales_col)} Avg Ticket ($)", fontsize=8)

    ax.legend(fontsize=8)
    ax.grid(alpha=0.3)
    ax.tick_params(axis="both", which="major", labelsize=7)


def plot_before_during_after_redemption(
    ax: Any,
    before_df_redeemed: pd.DataFrame,
    during_df_redeemed: pd.DataFrame,
    after_df_redeemed: pd.DataFrame,
    before_df_not_redeemed: pd.DataFrame,
    during_df_not_redeemed: pd.DataFrame,
    after_df_not_redeemed: pd.DataFrame,
    label: str,
    sales_col: str,
    comparison_days: int,
    start_promo: pd.Timestamp,
    end_promo: pd.Timestamp,
    campaign_name: str,
    redeemable_name: str,
    during_color: str = "blue",
    after_color: str = "orange"
) -> None:
    """
    Plot before, during, and after promo metrics on a Matplotlib axis.
    Plot separate lines for customers who redeemed the promotion vs. they who dit not.

    When ``label != "ticket"``, the function plots the values of the specified column
    directly (with NaNs filled as zeros for consistent lines). When ``label == "ticket"``,
    it computes and plots the daily ticket value as ``sales_col / VISITS`` using
    :func:`helper_utils.calc_daily_ticket`.

    Parameters
    ----------
    ax : matplotlib.axes.Axes
        Axis to draw the plot on.
    before_df_redeemed : pandas.DataFrame
        Data for the period before the promotion for customers who redeemed it. 
        Expects columns ``ds`` and the target ``label``.
    during_df_redeemed : pandas.DataFrame
        Data for the period during the promotion for customers who redeemed it.
        Expects columns ``ds`` and the target ``label``.
    after_df_redeemed : pandas.DataFrame
        Data for the period after the promotion for customers who redeemed it.
        Expects columns ``ds`` and the target ``label``.
    before_df_not_redeemed : pandas.DataFrame
        Data for the period before the promotion for customers who did not redeem it. 
        Expects columns ``ds`` and the target ``label``.
    during_df_not_redeemed : pandas.DataFrame
        Data for the period during the promotion for customers who did not redeem it.
        Expects columns ``ds`` and the target ``label``.
    after_df_not_redeemed : pandas.DataFrame
        Data for the period after the promotion for customers who did not redeem it.
        Expects columns ``ds`` and the target ``label``.
    label : str
        Column name to plot (e.g., ``"VISITS"``, ``"GROSS_SALES"``, or ``"ticket"``).
    sales_col : str
        Sales column to use when computing ticket values (only used if ``label == "ticket"``).
    comparison_days: int
        Time window period where if before_df is empty, to backfill the dataframe with zeros
    start_promo : pandas.Timestamp
        Promotion start date.
    end_promo : pandas.Timestamp
        Promotion end date.
    campaign_name : str
        Name of the campaign for chart titling.
    during_color : str, default "blue"
        Line color for the "during promo" segment.
    after_color : str, default "orange"
        Line color for the "after promo" segment.

    Returns
    -------
    None
        The function modifies the provided axis in place.

    Notes
    -----
    - Shades the promo period using ``ax.axvspan(start_promo, end_promo, ...)``.
    - Applies grid, legend, and tick label sizing for compact visuals.
    - For ticket plots, draws dotted horizontal lines indicating average ticket
      per segment (before/during/after) when available.
    """
    if label != "ticket":
        before_line_redeemed = before_df_redeemed[label].fillna(0)
        during_line_redeemed = during_df_redeemed[label].fillna(0)
        after_line_redeemed = after_df_redeemed[label].fillna(0)
        before_line_not_redeemed = before_df_not_redeemed[label].fillna(0)
        during_line_not_redeemed = during_df_not_redeemed[label].fillna(0)
        after_line_not_redeemed = after_df_not_redeemed[label].fillna(0)

        ax_title = f"{label} — {campaign_name}"
        ax_ylabel = f"{label}"
    else:
        before_line_redeemed = hlp.calc_daily_ticket(
            before_df_redeemed, sales_col)
        during_line_redeemed = hlp.calc_daily_ticket(
            during_df_redeemed, sales_col)
        after_line_redeemed = hlp.calc_daily_ticket(
            after_df_redeemed, sales_col)
        before_line_not_redeemed = hlp.calc_daily_ticket(
            before_df_not_redeemed, sales_col)
        during_line_not_redeemed = hlp.calc_daily_ticket(
            during_df_not_redeemed, sales_col)
        after_line_not_redeemed = hlp.calc_daily_ticket(
            after_df_not_redeemed, sales_col)

        ax_title = f"Daily {hlp.sales_label_for_display(sales_col)} Avg Ticket — {campaign_name}\nRedeemable: {redeemable_name}"
        ax_ylabel = f"{hlp.sales_label_for_display(sales_col)} Avg Ticket ($)"

    if not before_df_redeemed.empty:
        # Plot actual "before promo" data if sufficient data points exist
        ax.plot(
            before_df_redeemed["ds"],
            before_line_redeemed,
            color="gray",
            label="Redeemed",
            alpha=0.6
        )
    else:
        # If there are not enough valid days (less than threshold) or no data at all,
        # create a zero baseline to maintain chart consistency
        if label != "ticket":
            before_index = pd.date_range(
                end=start_promo - pd.Timedelta(days=1), periods=comparison_days, freq="D")
            before_line = pd.Series(0.0, index=before_index)
            ax.plot(
                before_line.index,
                before_line.values,
                color="gray",
                label="Redeemed",
                alpha=0.6
            )
    if not before_df_not_redeemed.empty:
        # Plot actual "before promo" data if sufficient data points exist
        ax.plot(
            before_df_not_redeemed["ds"],
            before_line_not_redeemed,
            color="gray",
            label="Not Redeemed",
            alpha=0.6,
            linestyle="--"
        )
    else:
        # If there are not enough valid days (less than threshold) or no data at all,
        # create a zero baseline to maintain chart consistency
        if label != "ticket":
            before_index = pd.date_range(
                end=start_promo - pd.Timedelta(days=1), periods=comparison_days, freq="D")
            before_line = pd.Series(0.0, index=before_index)
            ax.plot(
                before_line.index,
                before_line.values,
                color="gray",
                label="Not Redeemed",
                alpha=0.6,
                linestyle="--"
            )

    # Plot during data
    ax.plot(
        during_df_redeemed["ds"],
        during_line_redeemed,
        color=during_color,
        label="Redeemed",
        linewidth=2
    )
    ax.plot(
        during_df_not_redeemed["ds"],
        during_line_not_redeemed,
        color=during_color,
        label="Not Redeemed",
        linewidth=2,
        linestyle="--"
    )
    # Plot after data
    if not after_df_redeemed.empty:
        ax.plot(
            after_df_redeemed["ds"],
            after_line_redeemed,
            color=after_color,
            label="Redeemed",
            linewidth=2
        )
    if not after_df_not_redeemed.empty:
        ax.plot(
            after_df_not_redeemed["ds"],
            after_line_not_redeemed,
            color=after_color,
            label="Not Redeemed",
            linewidth=2,
            linestyle="--"
        )
    ax.axvspan(
        start_promo,
        end_promo,
        color=during_color,
        alpha=0.1,
        label="Promo Period"
    )

    ax.set_title(ax_title, fontsize=8)
    ax.set_xlabel("Date", fontsize=8)
    ax.set_ylabel(ax_ylabel, fontsize=8)
    ax.legend(fontsize=8)
    ax.grid(alpha=0.3)
    ax.tick_params(axis="both", which="major", labelsize=7)


def visualize_prophet_results(
    ax: Any,
    df: pd.DataFrame,
    promo_start: pd.Timestamp,
    promo_end: pd.Timestamp,
    campaign_name: str,
    redeemable_name: str,
    y_label: str,
    during_color: str = "blue",
    after_color: str = "orange"
) -> None:
    """
    Visualize actuals and Prophet forecasts with confidence intervals.

    The plot segments actuals into before/during/after promo windows and overlays
    Prophet forecasts (``yhat``) and their confidence intervals beginning at
    ``promo_start``.

    Parameters
    ----------
    ax : matplotlib.axes.Axes
        Axis to draw the plot on.
    df : pandas.DataFrame
        DataFrame with columns:
        - ``ds`` : datetime-like
        - ``y`` : actual values
        - ``yhat``, ``yhat_lower``, ``yhat_upper`` : forecast and confidence bounds
    promo_start : pandas.Timestamp
        Promotion start date.
    promo_end : pandas.Timestamp
        Promotion end date.
    campaign_name : str
        Campaign name for the chart title.
    y_label : str
        Label for the y-axis (e.g., "Gross Sales").
    during_color : str, default "blue"
        Color for "during promo" actuals.
    after_color : str, default "orange"
        Color for "after promo" actuals.

    Returns
    -------
    None
        The function modifies the provided axis in place.

    Notes
    -----
    - Uses boolean masks to segment the time periods.
    - Fills the forecast confidence band using ``ax.fill_between``.
    """
    mask_before = df["ds"] <= promo_start
    mask_during = (df["ds"] >= promo_start) & (df["ds"] <= promo_end)
    mask_after = df["ds"] >= promo_end

    # Plot actuals
    # Before
    ax.plot(
        df.loc[mask_before, "ds"],
        df.loc[mask_before, "y"],
        color="gray",
        label="Before Promo",
        alpha=0.7
    )
    # During
    ax.plot(
        df.loc[mask_during, "ds"],
        df.loc[mask_during, "y"],
        color=during_color,
        label="During Promo",
        linewidth=2
    )
    # After
    ax.plot(
        df.loc[mask_after, "ds"],
        df.loc[mask_after, "y"],
        color=after_color,
        label="After Promo",
        linewidth=2
    )

    forecast_mask = df["ds"] >= promo_start
    # Plot forecast
    ax.plot(
        df.loc[forecast_mask, "ds"],
        df.loc[forecast_mask, "yhat"],
        label="Forecast",
        color="green",
        linestyle="--",
        linewidth=2
    )
    ax.fill_between(
        df.loc[forecast_mask, "ds"],
        df.loc[forecast_mask, "yhat_lower"],
        df.loc[forecast_mask, "yhat_upper"],
        label="Forecast Confidence",
        alpha=0.2,
        color="green"
    )

    ax.set_ylabel(f"{y_label}", fontsize=8)
    ax.set_title(
        f"Prophet Analysis - {campaign_name}\nRedeemable: {redeemable_name}", fontsize=8)


def plot_control_group_visual(
    num_redeemed,
    num_control,
    ax,
    before_df,
    during_df,
    after_df,
    before_control_df,
    during_control_df,
    after_control_df,
    label,
    sales_col,
    start_promo,
    end_promo,
    campaign_name,
    redeemable_name,
    normalize=True,
    normalization_num=1000,
    during_color: str = "blue",
    after_color: str = "orange"
):
    before_df = before_df.set_index("ds", drop=False)
    before_control_df = before_control_df.set_index("ds", drop=False)

    full_index = pd.date_range(
        start=before_control_df.index.min(),
        end=before_control_df.index.max(),
        freq="D"
    )

    before_df = before_df.reindex(full_index)
    before_df["ds"] = before_df.index
    if label != "ticket":
        before_df[label] = before_df[label].fillna(0.0)
        if normalize:
            if normalization_num == "population":
                before_df[label] = ((before_df[label] / num_redeemed) * 1000).astype(float)
                during_df[label] = ((during_df[label] / num_redeemed) * 1000).astype(float)
                after_df[label] = ((after_df[label] / num_redeemed) * 1000).astype(float)

                before_control_df[label] = ((before_control_df[label] / num_control) * 1000).astype(float)
                during_control_df[label] = ((during_control_df[label] / num_control) * 1000).astype(float)
                after_control_df[label] = ((after_control_df[label] / num_control) * 1000).astype(float)
            else:
                before_df[label] = (before_df[label] / normalization_num).astype(float)
                during_df[label] = (during_df[label] / normalization_num).astype(float)
                after_df[label] = (after_df[label] / normalization_num).astype(float)

                before_control_df[label] = (before_control_df[label] / normalization_num).astype(float)
                during_control_df[label] = (during_control_df[label] / normalization_num).astype(float)
                after_control_df[label] = (after_control_df[label] / normalization_num).astype(float)

        if not before_df.empty and not before_control_df.empty:
            # Plot actual "before promo" data if sufficient data points exist
            ax.plot(
                before_df["ds"],
                before_df[label],
                color="gray",
                label="Before Promo - Treatment",
                alpha=0.6
            )

            ax.plot(
                before_df["ds"],
                before_control_df[label],
                color="gray",
                linestyle="--",
                label="Before Promo - Control",
                alpha=0.6
            )

        # Plot during data
        ax.plot(
            during_df["ds"],
            during_df[label],
            color=during_color,
            label="During Promo - Treatment",
            linewidth=2
        )

        ax.plot(
            during_control_df["ds"],
            during_control_df[label],
            color=during_color,
            linestyle="--",
            label="During Promo - Control",
            linewidth=2
        )

        if not after_df.empty and not after_control_df.empty:
            ax.plot(
                after_df["ds"],
                after_df[label],
                color=after_color,
                label="After Promo - Treatment",
                linewidth=2
            )

            ax.plot(
                after_control_df["ds"],
                after_control_df[label],
                color=after_color,
                linestyle="--",
                label="After Promo - Control",
                linewidth=2
            )

        ax.axvspan(
            start_promo,
            end_promo,
            color=during_color,
            alpha=0.1,
            label="Promo Period"
        )

        ax.set_title(
            f"{label} — {campaign_name}\nRedeemable: {redeemable_name}", fontsize=8)
        if normalize:
            ax.set_ylabel(
                f"{label} / population * 1000", fontsize=8)
        else:
            ax.set_ylabel(f"{label}", fontsize=8)
        ax.set_xlabel("Date", fontsize=8)

    else:
        before_df[sales_col] = before_df[sales_col].fillna(0.0)
        if not before_df.empty and not before_control_df.empty:
            before_ticket = hlp.calc_daily_ticket(before_df, sales_col)
            ax.plot(
                before_df["ds"],
                before_ticket,
                color="gray",
                label="Before Promo - Treatment",
                alpha=0.6
            )

            before_control_ticket = hlp.calc_daily_ticket(
                before_control_df, sales_col)
            ax.plot(
                before_control_df["ds"],
                before_control_ticket,
                color="gray",
                label="Before Promo - Control",
                linestyle="--",
                alpha=0.6
            )
        during_ticket = hlp.calc_daily_ticket(during_df, sales_col)
        during_control_ticket = hlp.calc_daily_ticket(
            during_control_df, sales_col)
        ax.plot(
            during_df["ds"],
            during_ticket,
            color=during_color,
            linewidth=2,
            label="During Promo - Treatment"
        )
        ax.plot(
            during_control_df["ds"],
            during_control_ticket,
            color=during_color,
            linestyle="--",
            linewidth=2,
            label="During Promo - Control"
        )
        if not after_df.empty and not after_control_df.empty:
            after_ticket = hlp.calc_daily_ticket(after_df, sales_col)
            ax.plot(
                after_df["ds"],
                after_ticket,
                color=after_color,
                linewidth=2,
                label="After Promo - Treatment"
            )
            after_control_ticket = hlp.calc_daily_ticket(
                after_control_df, sales_col)
            ax.plot(
                after_control_df["ds"],
                after_control_ticket,
                color=after_color,
                linestyle="--",
                linewidth=2,
                label="After Promo - Control"
            )
        ax.axvspan(
            start_promo,
            end_promo,
            color=during_color,
            alpha=0.1,
            label="Promo Period"
        )
        ax.set_title(
            f"Daily {hlp.sales_label_for_display(sales_col)} Avg Ticket — {campaign_name}\nRedeemable: {redeemable_name}", fontsize=8)
        ax.set_xlabel("Date", fontsize=8)
        ax.set_ylabel(
            f"{hlp.sales_label_for_display(sales_col)} Avg Ticket ($)", fontsize=8)

    ax.legend(fontsize=8)
    ax.grid(alpha=0.3)
    ax.tick_params(axis="both", which="major", labelsize=7)
    ax.xaxis.set_minor_locator(mdates.DayLocator(interval=1))
    ax.tick_params(axis='x', which='minor', length=3) 
    ax.tick_params(
        axis='x',
        which='major',
        length=8,      
        width=1.5,     
        pad=6          
    )

"""
Utility functions for campaign metrics, formatting, and delta calculations.

This module provides:
- Safe statistical operations (e.g., mean ignoring infinities).
- Delta calculations (absolute and percentage).
- Helpers for resolving sales columns and display labels.
- Styling functions for highlighting positive/negative changes.
- Formatting utilities for numbers, currency, percentages, and deltas.
- Functions for calculating daily ticket values and summarizing period metrics.

Functions
---------
safe_mean : Compute mean of a Series, replacing infinities with NaN.
delta_abs : Compute absolute difference between two values.
delta_pct : Compute percentage change between two values.
resolve_sales_col : Resolve which sales column to use in a DataFrame.
sales_label_for_display : Return a human-readable label for a sales metric.
highlight_deltas : Generate CSS styles for highlighting deltas in a Series.
fmt_num : Format a number with two decimal places or em dash for NaN.
fmt_intish : Format a number as integer-like or em dash for NaN.
fmt_currency : Format a number as currency or em dash for NaN.
fmt_delta : Format a delta with sign and two decimal places or em dash for NaN.
fmt_pct : Format a number as percentage with sign or em dash for NaN.
calc_daily_ticket : Calculate daily ticket value (sales per visit).
period_metrics : Compute aggregated metrics for a given period.
"""

import numpy as np
import pandas as pd
from typing import Optional, Dict


def safe_mean(series: pd.Series) -> float:
    """
    Compute the mean of a Series, replacing infinities with NaN.

    Parameters
    ----------
    series : pandas.Series
        Input numeric Series.

    Returns
    -------
    float
        Mean of the Series after replacing infinities with NaN.
    """
    s = series.replace([np.inf, -np.inf], np.nan)
    return s.mean()


def delta_abs(before: float, current: float) -> float:
    """
    Compute the absolute difference between two values.

    Parameters
    ----------
    before : float
        Previous value.
    current : float
        Current value.

    Returns
    -------
    float
        Difference (current - before), or NaN if either value is missing.
    """
    if pd.isna(before) or pd.isna(current):
        return np.nan
    return current - before


def delta_pct(before: float, current: float) -> float:
    """
    Compute the percentage change between two values.

    Parameters
    ----------
    before : float
        Previous value.
    current : float
        Current value.

    Returns
    -------
    float
        Percentage change ((current / before) - 1), or NaN if invalid.
    """
    if pd.isna(before) or before == 0 or pd.isna(current):
        return np.nan
    return (current / before) - 1.0


def resolve_sales_col(df_campaign: pd.DataFrame, sales_metric: str) -> str:
    """
    Resolve which sales column to use in a DataFrame.

    Parameters
    ----------
    df_campaign : pandas.DataFrame
        DataFrame containing sales columns.
    sales_metric : str
        Preferred sales metric column name.

    Returns
    -------
    str
        Column name to use (sales_metric if present, else "GROSS_SALES").
    """
    if sales_metric in df_campaign.columns:
        return sales_metric
    return "GROSS_SALES"


def sales_label_for_display(sales_metric: str) -> str:
    """
    Return a human-readable label for a sales metric.

    Parameters
    ----------
    sales_metric : str
        Column name for sales metric.

    Returns
    -------
    str
        "Net Sales" if metric is NET_SALES, else "Gross Sales".
    """
    return "Net Sales" if sales_metric == "NET_SALES" else "Gross Sales"


def highlight_deltas(
    s: pd.Series,
    pos_color: str = "#0b8a42",
    neg_color: str = "#d62728",
    zero_color: str = "#6c757d",
    threshold: float = 1e-12,
) -> list[str]:
    """
    Generate CSS styles for highlighting deltas in a Series.

    Parameters
    ----------
    s : pandas.Series
        Series of numeric deltas.
    pos_color : str, default "#0b8a42"
        Color for positive values.
    neg_color : str, default "#d62728"
        Color for negative values.
    zero_color : str, default "#6c757d"
        Color for near-zero values.
    threshold : float, default 1e-12
        Threshold for treating a value as zero.

    Returns
    -------
    list of str
        CSS style strings for each value in the Series.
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


def fmt_num(x: Optional[float]) -> str:
    """
    Format a number with two decimal places or em dash for NaN.

    Parameters
    ----------
    x : float or None
        Numeric value.

    Returns
    -------
    str
        Formatted string.
    """
    return "—" if pd.isna(x) else f"{x:,.2f}"


def fmt_intish(x: Optional[float]) -> str:
    """
    Format a number as integer-like or em dash for NaN.

    Parameters
    ----------
    x : float or None
        Numeric value.

    Returns
    -------
    str
        Formatted string.
    """
    return "—" if pd.isna(x) else f"{x:,.0f}"


def fmt_currency(x: Optional[float]) -> str:
    """
    Format a number as currency or em dash for NaN.

    Parameters
    ----------
    x : float or None
        Numeric value.

    Returns
    -------
    str
        Formatted currency string.
    """
    return "—" if pd.isna(x) else f"${x:,.2f}"


def fmt_delta(x: Optional[float]) -> str:
    """
    Format a delta with sign and two decimal places or em dash for NaN.

    Parameters
    ----------
    x : float or None
        Numeric delta.

    Returns
    -------
    str
        Formatted delta string.
    """
    return "—" if pd.isna(x) else f"{x:+,.2f}"


def fmt_pct(x: Optional[float]) -> str:
    """
    Format a number as percentage with sign or em dash for NaN.

    Parameters
    ----------
    x : float or None
        Numeric value.

    Returns
    -------
    str
        Formatted percentage string.
    """
    return "—" if pd.isna(x) else f"{x:+.1%}"


def calc_daily_ticket(df: pd.DataFrame, sales_col: str) -> pd.Series:
    """
    Calculate daily ticket value (sales per visit).

    Parameters
    ----------
    df : pandas.DataFrame
        DataFrame containing sales and visit columns.
    sales_col : str
        Column name for sales metric.

    Returns
    -------
    pandas.Series
        Series of daily ticket values.
    """
    if df.empty:
        return pd.Series(dtype=float)

    return (df[sales_col] / df["VISITS"].replace(0, np.nan)).fillna(0.0)


def period_metrics(label: str, df_period: pd.DataFrame, total_days: int) -> Dict[str, float]:
    """
    Compute aggregated metrics for a given period.

    Parameters
    ----------
    label : str
        Label for the period (e.g., "Before", "During", "After").
    df_period : pandas.DataFrame
        DataFrame containing period data.
    total_days : int
        Number of days in the period.

    Returns
    -------
    dict
        Dictionary of aggregated metrics including visits, sales, discounts,
        and average ticket values.
    """
    total_visits = df_period["VISITS"].sum()
    total_gross_sales = df_period["GROSS_SALES"].sum(
    ) if "GROSS_SALES" in df_period.columns else 0
    total_net_sales = df_period["NET_SALES"].sum(
    ) if "NET_SALES" in df_period.columns else 0

    visits_per_day = total_visits / total_days if total_days > 0 else np.nan
    gross_sales_per_day = total_gross_sales / \
        total_days if total_days > 0 else np.nan
    net_sales_per_day = total_net_sales / total_days if total_days > 0 else np.nan

    daily_gross_sales_avg_tickets = (
        df_period["GROSS_SALES"] / df_period["VISITS"].replace(0, np.nan)
    ) if "GROSS_SALES" in df_period.columns else pd.Series([np.nan])
    daily_net_sales_avg_tickets = (
        df_period["NET_SALES"] / df_period["VISITS"].replace(0, np.nan)
    ) if "NET_SALES" in df_period.columns else pd.Series([np.nan])
    gross_sales_avg_ticket_per_day = safe_mean(daily_gross_sales_avg_tickets)
    net_sales_avg_ticket_per_day = safe_mean(daily_net_sales_avg_tickets)

    return {
        "period": label,
        "days": int(total_days) if total_days == total_days else 0,
        "visits_per_day": visits_per_day,
        "gross_sales_per_day": gross_sales_per_day,
        "net_sales_per_day": net_sales_per_day,
        "gross_sales_avg_ticket_per_day": gross_sales_avg_ticket_per_day,
        "net_sales_avg_ticket_per_day": net_sales_avg_ticket_per_day,
        "total_visits": total_visits,
        "total_gross_sales": total_gross_sales,
        "total_net_sales": total_net_sales,
    }

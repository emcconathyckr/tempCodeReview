"""
Prophet-based forecasting utilities for promotion analysis.

This module provides a helper function to train a Prophet model on
pre-promotion data and generate forecasts that span the promotion period
plus an additional comparison window.

Notes
-----
- Assumes the input DataFrame follows Prophet's required schema:
  a ``ds`` column (datetime-like) and a ``y`` column (numeric target).
- The function uses Streamlit for user feedback (subheaders and warnings).
- The Prophet configuration favors conservative changepoints and additive
  seasonality. Monthly seasonality is added when sufficient history exists.
"""

import streamlit as st
from prophet import Prophet
import pandas as pd
from typing import Optional
from sklearn.metrics import mean_absolute_error, mean_absolute_percentage_error, root_mean_squared_error
import numpy as np

def init_prophet_model():
    m = Prophet(
        changepoint_prior_scale=0.01,    # More conservative changepoints
        seasonality_prior_scale=10,      # Standard seasonality
        weekly_seasonality=True,         # Enable weekly patterns
        daily_seasonality=False,         # Disable daily seasonality for daily data
        seasonality_mode="additive",
        interval_width=0.80              # 80% confidence intervals
    )
    return m
    
def run_prophet_analysis(
    df: pd.DataFrame,
    promo_start: pd.Timestamp,
    promo_end: pd.Timestamp,
    min_training_days: int
) -> Optional[pd.DataFrame]:
    """
    Train a Prophet model on pre-promotion data and forecast through the promo window.

    The function:
    1) Filters the training data to rows where ``df['ds'] < promo_start``.
    2) If there are at least ``min_training_days`` observations, fits a Prophet model
       with additive seasonality, weekly and (optionally) yearly components, and
       an 80% interval width.
    3) Adds monthly seasonality when there are more than 60 training days.
    4) Forecasts from ``promo_start`` forward for
       ``(promo_end - promo_start).days + comparison_time_period`` days.
    5) Clips negative predictions in ``yhat``, ``yhat_lower``, and ``yhat_upper`` to 0.

    Streamlit output:
    - Displays a subheader when the analysis is performed.
    - Shows a warning and returns ``None`` if there are insufficient training days.

    Parameters
    ----------
    df : pandas.DataFrame
        Time series data with columns:
        - ``ds`` : datetime-like, required by Prophet.
        - ``y`` : numeric target variable.
    promo_start : pandas.Timestamp
        Start date (inclusive) of the promotion period.
    promo_end : pandas.Timestamp
        End date (inclusive) of the promotion period.
    min_training_days : int
        Minimum number of pre-promo observations required to train Prophet.

    Returns
    -------
    pandas.DataFrame or None
        Prophet forecast DataFrame (including columns like ``ds``, ``yhat``,
        ``yhat_lower``, ``yhat_upper``) if training proceeds; otherwise ``None``.

    Notes
    -----
    - Yearly seasonality is enabled only when there are more than 365 training days.
    - The model uses:
        * ``changepoint_prior_scale=0.05`` (conservative)
        * ``seasonality_prior_scale=10``
        * weekly seasonality enabled
        * daily seasonality disabled
        * additive seasonality
        * ``interval_width=0.80``
    - The function does **not** mutate the input DataFrame.

    Examples
    --------
    >>> forecast = run_prophet_analysis(
    ...     df,
    ...     promo_start=pd.Timestamp("2025-02-01"),
    ...     promo_end=pd.Timestamp("2025-02-14"),
    ...     min_training_days=60
    ... )
    >>> isinstance(forecast, pd.DataFrame) or forecast is None
    True
    """
    # Attempt to use all available data prior to the start of the campaign for training
    df_train = df[df["ds"] <= promo_start]

    if len(df_train) >= min_training_days:
        m = init_prophet_model()

        # Add custom seasonalities if we have enough data
        if len(df_train) > 365:
            m.add_seasonality(name="yearly", period=365.25, fourier_order=10)
        if len(df_train) > 60:
            m.add_seasonality(name="monthly", period=30.5, fourier_order=5)

        # Fit the model
        m.fit(df_train)

        # Create future dataframe from the start of the campaign
        future = df.loc[df["ds"] >= promo_start, ["ds"]]
        forecast = m.predict(future)

        forecast[["yhat", "yhat_lower", "yhat_upper"]] = forecast[[
            "yhat", "yhat_lower", "yhat_upper"]].clip(lower=0)

        return forecast
    else:
        return None
def run_prophet_accuracy(
    df: pd.DataFrame,
    promo_start: pd.Timestamp,
    promo_end: pd.Timestamp,
    min_training_days: int,
    duration_metrics: int
) -> Optional[dict]:
    """
    Train a Prophet model and compute accuracy metrics (MAE, RMSE, MAPE) for the promo period.
    Returns a dictionary with accuracy scores only.
    """
    # Training data: 30 days before promo_start
    df_train = df[df["ds"] < (promo_start - pd.Timedelta(days=duration_metrics))]

    if len(df_train) >= min_training_days:

        # Initialize Prophet model
        m = init_prophet_model()

        # Add monthly seasonality if enough data
        if len(df_train) > 60:
            m.add_seasonality(name="monthly", period=30.5, fourier_order=5)
        if len(df_train) > 365:
            m.add_seasonality(name="yearly", period=365.25, fourier_order=10)
            
        # Fit model
        m.fit(df_train)

        # Create future dataframe
        future = pd.DataFrame({
            "ds": pd.date_range(start=promo_start - pd.Timedelta(days=duration_metrics), end=promo_start - pd.Timedelta(days=1), freq="D")
        })
        forecast = m.predict(future)
        forecast[["yhat", "yhat_lower", "yhat_upper"]] = forecast[[
            "yhat", "yhat_lower", "yhat_upper"]].clip(lower=0)
        actuals = df[(df["ds"] < promo_end)]
        merged = forecast.merge(actuals, on="ds", how="left")

        # Compute accuracy metrics only where actuals exist
        merged_valid = merged.dropna(subset=["y"])
        y_true = merged_valid["y"]
        y_pred = merged_valid["yhat"]
    
        mask = (y_true != 0) & (~y_true.isna())
        y_true_filtered = y_true[mask]
        y_pred_filtered = y_pred[mask]
        
        mae = mean_absolute_error(y_true_filtered, y_pred_filtered)
        rmse = root_mean_squared_error(y_true_filtered, y_pred_filtered)
        mape = mean_absolute_percentage_error(y_true_filtered, y_pred_filtered)


        return {
            "metrics": {"MAE": mae, "RMSE": rmse, "MAPE": mape},
            "data": merged_valid
        }

    else:
        return None
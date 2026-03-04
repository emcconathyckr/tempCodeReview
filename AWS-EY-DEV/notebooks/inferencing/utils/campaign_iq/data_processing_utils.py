"""
Module for handling time-based segmentation and anomaly interpolation in Pandas DataFrames.

This module provides:
- Interpolation of numeric values for a specific anomaly date using surrounding values.
- Splitting a DataFrame into before, during, and after segments based on a promo period.
- Calculation of comparison days for promo analysis.
- Calculation of day counts for before, during, and after windows.

Functions
---------
interpolate_from_surrounding_values : Interpolates numeric columns for a given anomaly date.
get_before_during_after_df : Splits a DataFrame into before, during, and after promo windows.
get_comparision_days : Determines comparison days based on promo duration and optional override.
get_before_during_after_days : Calculates day counts for before, during, and after windows.
"""

from typing import List, Optional, Tuple
from snowflake.snowpark import functions as F
import pandas as pd
import numpy as np


def interpolate_from_surrounding_values(
    df: pd.DataFrame,
    anomaly_date: str,
    date_col: str = "ds",
    numeric_cols: Optional[List[str]] = None
) -> pd.DataFrame:
    """
    Interpolate numeric values for a given anomaly date using surrounding days.

    Parameters
    ----------
    df : pandas.DataFrame
        Input DataFrame containing a date column and numeric columns.
    anomaly_date : str
        The date for which interpolation should be applied.
    date_col : str, default "ds"
        Name of the date column in the DataFrame.
    numeric_cols : list of str, optional
        List of numeric columns to interpolate. Defaults to ["VISITS", "GROSS_SALES", "NET_SALES"].

    Returns
    -------
    pandas.DataFrame
        A copy of the DataFrame with interpolated values for the anomaly date.

    Notes
    -----
    - If both surrounding days have valid values, the anomaly date value is set to their average.
    - If only one surrounding day has a valid value, that value is used.
    - If neither surrounding day has a valid value, the anomaly date remains unchanged.
    """
    if numeric_cols is None:
        numeric_cols = ["VISITS", "GROSS_SALES", "NET_SALES"]

    df_copy = df.copy()
    anomaly_date = pd.to_datetime(anomaly_date)

    if anomaly_date not in df_copy[date_col].values:
        return df_copy

    anomaly_idx = df_copy[df_copy[date_col] == anomaly_date].index[0]
    day_before_idx = anomaly_idx - 1
    day_after_idx = anomaly_idx + 1

    if day_before_idx >= 0 and day_after_idx < len(df_copy):
        for col in numeric_cols:
            if col in df_copy.columns:
                day_before_val = df_copy.loc[day_before_idx, col]
                day_after_val = df_copy.loc[day_after_idx, col]

                if pd.notna(day_before_val) and pd.notna(day_after_val):
                    avg_val = (day_before_val + day_after_val) / 2
                    if np.issubdtype(df_copy[col].dtype, np.integer):
                        df_copy[col] = df_copy[col].astype(float)
                    df_copy.loc[anomaly_idx, col] = avg_val
                elif pd.notna(day_before_val):
                    df_copy.loc[anomaly_idx, col] = day_before_val
                elif pd.notna(day_after_val):
                    df_copy.loc[anomaly_idx, col] = day_after_val

    return df_copy


def prepare_date_columns(df: pd.DataFrame) -> pd.DataFrame:
    """
    Prepare date columns in the DataFrame for analysis.

    This function checks for the presence of a column named 'DS' and renames it to 'ds'.
    It also converts the 'ds', 'START_DATE', and 'END_DATE' columns to datetime format.

    Parameters
    ----------
    df : pandas.DataFrame
        DataFrame containing date columns to be processed.

    Returns
    -------
    pandas.DataFrame
        DataFrame with processed date columns.
    """
    df_copy = df.copy()
    if "DS" in df_copy.columns:
        df_copy = df_copy.rename(columns={"DS": "ds"})

    df_copy["ds"] = pd.to_datetime(df_copy["ds"])
    df_copy["START_DATE"] = pd.to_datetime(df_copy["START_DATE"])
    df_copy["END_DATE"] = pd.to_datetime(df_copy["END_DATE"])

    return df_copy


def get_before_during_after_df(
    df: pd.DataFrame,
    promo_start_date: str,
    promo_end_date: str,
    date_col: str = "ds"
) -> Tuple[pd.DataFrame, pd.DataFrame, pd.DataFrame]:
    """
    Split a DataFrame into before, during, and after segments based on promo dates.

    Parameters
    ----------
    df : pandas.DataFrame
        Input DataFrame containing a date column.
    promo_start_date : str
        Start date of the promo period.
    promo_end_date : str
        End date of the promo period.
    date_col : str, default "ds"
        Name of the date column in the DataFrame.

    Returns
    -------
    tuple of pandas.DataFrame
        (before_df, during_df, after_df) corresponding to rows before, during, and after the promo period.
    """
    before_df = df[df[date_col] <= promo_start_date]
    during_df = df[(df[date_col] >= promo_start_date)
                   & (df[date_col] <= promo_end_date)]
    after_df = df[df[date_col] >= promo_end_date]

    return before_df, during_df, after_df


def get_comparision_days(
    promo_duration: int,
    comparison_time_period: Optional[int]
) -> int:
    """
    Determine the number of comparison days for promo analysis.

    Parameters
    ----------
    promo_duration : int
        Duration of the promo period in days.
    comparison_time_period : int, optional
        Custom comparison period in days. If None, defaults to 30 if promo_duration < 30, else promo_duration.

    Returns
    -------
    int
        Number of comparison days.
    """
    if comparison_time_period is None:
        if promo_duration < 30:
            comparison_days = 30
        else:
            comparison_days = promo_duration
    else:
        comparison_days = comparison_time_period

    return comparison_days


def get_before_during_after_days(
    start_promo: str,
    end_promo: str,
    comparison_days: int
) -> Tuple[int, int, int]:
    """
    Calculate the number of days in before, during, and after segments.

    Parameters
    ----------
    start_promo : str
        Start date of the promo period.
    end_promo : str
        End date of the promo period.
    comparison_days : int
        Number of days for before and after segments.

    Returns
    -------
    tuple of int
        (before_days, during_days, after_days) representing the day counts for each segment.
    """
    after_end = pd.to_datetime(end_promo) + \
        pd.Timedelta(days=comparison_days - 1)
    before_start = pd.to_datetime(
        start_promo) - pd.Timedelta(days=comparison_days - 1)

    before_days = (pd.to_datetime(start_promo) - before_start).days + 1
    during_days = (pd.to_datetime(end_promo) -
                   pd.to_datetime(start_promo)).days + 1
    after_days = (after_end - pd.to_datetime(end_promo)).days + 1

    return before_days, during_days, after_days


def get_control_group_metrics(
    control_group_df,
    brand_name,
    session,
    database="EY",
    schema="FACT",
    table="SALES_ORDER_EXTENDED"
):
    soe_df = session.table(f"{database}.{schema}.{table}").filter(
        (F.col("BRAND_NAME") == brand_name.replace("''", "'")) &
        (F.col("PUNCHH_USER_ID").is_not_null())
    ).select(
        "PUNCHH_USER_ID",
        "DISCOUNT_AMOUNT",
        F.col("BUSINESS_DATE").alias("ds"),
        (F.col("NET_FOOD_SALES_AMOUNT") + F.col("DISCOUNT_AMOUNT")).alias("GROSS_SALES"),
        F.col("NET_FOOD_SALES_AMOUNT").alias("NET_SALES"),
        F.lit(1).alias("VISITS")
    ).join(control_group_df, ["PUNCHH_USER_ID"], "inner")

    agg_control_df = soe_df.group_by("ds").agg(
        F.sum("VISITS").alias("VISITS"),
        F.sum("GROSS_SALES").alias("GROSS_SALES"),
        F.sum("NET_SALES").alias("NET_SALES"),
        F.sum("DISCOUNT_AMOUNT").alias("DISCOUNT_AMOUNT")
    ).order_by("ds")

    return agg_control_df


def get_summary_control_group_metrics(
    before_df,
    during_df,
    after_df,
    during_control_df,
    after_control_df,
    num_df,
    num_control,
    sales_col,
    promotion_cost,
    avg_discount_amount
):
    treatment_during_sales = during_df[sales_col].sum()
    treatment_after_sales = after_df[sales_col].sum()

    control_during_sales = during_control_df[sales_col].sum()
    control_after_sales = after_control_df[sales_col].sum()

    treatment_before_visits = before_df["VISITS"].sum()
    treatment_during_visits = during_df["VISITS"].sum()
    treatment_after_visits = after_df["VISITS"].sum()

    control_during_visits = during_control_df["VISITS"].sum()
    control_after_visits = after_control_df["VISITS"].sum()

    treatment_during_sales_person = treatment_during_sales / num_df
    treatment_after_sales_person = treatment_after_sales / num_df

    control_during_sales_person = control_during_sales / num_control
    control_after_sales_person = control_after_sales / num_control

    treatment_during_visits_person = treatment_during_visits / num_df
    treatment_after_visits_person = treatment_after_visits / num_df

    control_during_visits_person = control_during_visits / num_control
    control_after_visits_person = control_after_visits / num_control

    during_incremental_sales = (
        treatment_during_sales_person - control_during_sales_person) * num_df
    after_incremental_sales = (
        treatment_after_sales_person - control_after_sales_person) * num_df

    # Not used, but keeping for reference later
    during_incremental_visits = (
        treatment_during_visits_person - control_during_visits_person) * num_df
    after_incremental_visits = (
        treatment_after_visits_person - control_after_visits_person) * num_df

    during_control_discount_amount = during_control_df["DISCOUNT_AMOUNT"].sum()
    treatment_avg_discount_amount = avg_discount_amount / 100

    control_avg_discount_amount = (during_control_discount_amount / (control_during_sales + during_control_discount_amount))
    
    # NOTE if we look at population vs control, then we need to calc this delta_discount_cost
    # If we are looking at redeemers vs control, then the promotion cost is sufficient
    #delta_discount_cost = (treatement_avg_discount_amount - control_avg_discount_amount) * treatment_during_sales
    delta_discount_cost = promotion_cost
    
    
    roi_ratio = ((during_incremental_sales - delta_discount_cost) / delta_discount_cost) if delta_discount_cost != 0 else None

    return {
        "roi_ratio": roi_ratio,
        "delta_discount_cost": delta_discount_cost,
        "treatment_avg_discount_percent": treatment_avg_discount_amount,
        "control_avg_discount_percent": control_avg_discount_amount,
        "during_control_discount_cost": during_control_discount_amount,
        "treatment_during_sales": treatment_during_sales,
        "treatment_after_sales": treatment_after_sales,
        "control_during_sales": control_during_sales,
        "control_after_sales": control_after_sales,
        "treatment_before_visits": treatment_before_visits,
        "treatment_during_visits": treatment_during_visits,
        "treatment_after_visits": treatment_after_visits,
        "control_during_visits": control_during_visits,
        "control_after_visits": control_after_visits,
        "during_incremental_sales": during_incremental_sales,
        "after_incremental_sales": after_incremental_sales,
        "during_incremental_visits": during_incremental_visits,
        "after_incremental_visits": after_incremental_visits
    }

def upsert_monthly_campaigns_table(
    session,
    df,
    DATABASE,
    SCHEMA,
    TABLE
)-> pd.DataFrame:

    """
    Upsert monthly campaign records into a Snowflake table via MERGE, keyed by campaign and redeemable IDs.

    Parameters
    ----------
    session : snowflake.snowpark.session.Session
        Active Snowflake Snowpark session used to execute SQL statements.
    df : snowflake.snowpark.dataframe.DataFrame
        DataFrame with the results of the campaigns
    DATABASE : str
        Name of the target database.
    SCHEMA : str
        Name of the target schema.
    TABLE : str,
        Name of the target table within the schema.

    Returns
    -------
    pandas.DataFrame
        A pandas DataFrame containing the merge operation summary sourced from
        `RESULT_SCAN(LAST_QUERY_ID())`. Typical columns include action counters
        such as number of rows inserted and updated, depending on Snowflake's MERGE output.

    Notes
    -----
    - The function normalizes all input `df` column names to uppercase and removes surrounding quotes.
    - It creates the target table if it does not exist, using the structure of the input DataFrame
      (empty table initialized via `CREATE TABLE IF NOT EXISTS ... AS SELECT * FROM temp_view WHERE 1=0`).
    - The MERGE is performed using a composite key:
      - `"CAMPAIGN_ID"` and `"REDEEMABLE_ID"`.
    - When a match is found on the composite key, all non-key columns are updated.
      When no match is found, a full-row insert is performed.
    - A temporary view is created (and replaced if existing) for the source DataFrame to drive the MERGE.

    Raises
    ------
    ValueError
        If the required key columns are missing from the input DataFrame.
        Required columns: {"CAMPAIGN_ID", "REDEEMABLE_ID"}.

    Examples
    --------
    >>> # Assuming `campaign_metrics_df` is a local pandas DataFrame
    >>> # and `session` is an active Snowpark Session:
    >>> df_sf = session.create_dataframe(campaign_metrics_df)
    >>> summary_df = upsert_monthly_campaigns_table(
    ...     session=session,
    ...     df=df_sf,
    ...     DATABASE="EY",
    ...     SCHEMA="ADMIN",
    ...     TABLE="SALES_ORDER_EXTENDED"
    ... )
    >>> print(summary_df)
    """

    def norm(name: str) -> str:
        return str(name).strip().strip('"').strip("'").upper()
    target_table = f"{DATABASE}.{SCHEMA}.{TABLE}"

    temp_view = f'__cm_src_vw_{TABLE}'
            
    norm_map = {c: norm(c) for c in df.schema.names}
    df_norm = df.select([F.col(c).alias(norm_map[c]) for c in df.schema.names])
    df_norm.create_or_replace_temp_view(temp_view)
    
    # Ensure the target table exists
    session.sql(
        f"CREATE TABLE IF NOT EXISTS {target_table} AS SELECT * FROM {temp_view} WHERE 1=0"
    ).collect()
    
    cols = [c.strip().strip('"').strip("'").upper() for c in df.schema.names]
    required_keys = {"CAMPAIGN_ID", "REDEEMABLE_ID"}
    missing = required_keys - set(cols)
    
    if missing:
        raise ValueError(f"Missing required key columns in DataFrame: {sorted(missing)}")
    
    non_key_cols = [c for c in cols if c not in required_keys]
    q = lambda c: f'"{c}"'
    update_set = ", ".join([f't.{q(c)} = s.{q(c)}' for c in non_key_cols]) if non_key_cols else ""
    insert_cols = ", ".join([q(c) for c in cols])
    insert_vals = ", ".join([f's.{q(c)}' for c in cols])
    
    
    # 5) Build the MERGE SQL with composite key
    on_clause = ' AND '.join([
        't."CAMPAIGN_ID" = s."CAMPAIGN_ID"',
        't."REDEEMABLE_ID" = s."REDEEMABLE_ID"'
    ])
    
    merge_sql = f"""
        MERGE INTO {target_table} AS t
        USING {temp_view} AS s
          ON {on_clause}
        {"WHEN MATCHED THEN UPDATE SET " + update_set if update_set else ""}
        WHEN NOT MATCHED THEN INSERT ({insert_cols})
          VALUES ({insert_vals})
    """
    
    # Merge
    session.sql(merge_sql).collect()
    
    result_scan_sql = "SELECT * FROM TABLE(RESULT_SCAN(LAST_QUERY_ID()))"
    merge_summary_df = session.sql(result_scan_sql).to_pandas()
    return merge_summary_df
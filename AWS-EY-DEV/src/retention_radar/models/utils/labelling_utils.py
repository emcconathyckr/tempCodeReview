# Imports
from snowflake.snowpark import functions as F
from snowflake.snowpark import DataFrame as SnowparkDataFrame

import numpy as np
import pandas as pd

def label_data(orders_df: SnowparkDataFrame,
               features_df: SnowparkDataFrame,
               BRAND: str,
               start_date: str,
               end_date: str,
               target: str = "DORMANT") -> SnowparkDataFrame:
    
    """
    Labels customer data based on their order history within a given date range.

    Parameters:
    -------
    orders_df : SnowparkDataFrame
        A DataFrame containing order data with customer IDs
    features_df : SnowparkDataFrame
        A DataFrame containing model features by customer.
    BRAND : str 
        The brand name to filter the orders. Must be either "Carl's Jr." or "Hardee's".
    start_date : str 
        The start date for filtering orders in 'YYYY-MM-DD' format.
    end_date : str
        The end date for filtering orders in 'YYYY-MM-DD' format.
    target: str
        The name of the target column to be added to the DataFrame. Default is "DORMANT".

    Returns:
    -------
    SnowparkDataFrame
        A DataFrame containing the original features with an additional `target` column 
        indicating whether the user has placed any orders within the specified date range.

    """
    
    # Validate brand name:
    if BRAND not in ["Carl's Jr.", "Hardee's"]:
        raise ValueError(f"{BRAND} not a supported brand.")
    
    orders_df = (
        orders_df
        .filter(F.col("BRAND_NAME") == BRAND)
        .filter(F.col("PUNCHH_USER_ID").is_not_null())
        .filter(F.col("NET_FOOD_SALES_AMOUNT") >= 0)
        .filter(F.col("BUSINESS_DATE") >= start_date)
        .filter(F.col("BUSINESS_DATE") < end_date)
        .group_by("PUNCHH_USER_ID")
        .agg(F.count("BUSINESS_DATE").alias("ORDERS_TARGET"))
    )
    
    df_model = (
        features_df
        .join(orders_df, on = "PUNCHH_USER_ID", how = "left")
        .with_column(target, F.when(F.col("ORDERS_TARGET") > 0, F.lit(0))
                                    .otherwise(F.lit(1)))
        .drop("ORDERS_TARGET")
    )

    return df_model
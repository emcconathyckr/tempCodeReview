# Imports
from snowflake.snowpark import functions as F
from snowflake.snowpark.window import Window as W
from snowflake.snowpark import DataFrame as SnowparkDataFrame
from datetime import datetime, timedelta
from typing import List, Tuple

import numpy as np
import pandas as pd

#========================================================================================
# Pre-processing data functions
#========================================================================================

def process_data(df: SnowparkDataFrame, 
                 df_time: SnowparkDataFrame,
                 BRAND: str, 
                 start_date: str,
                 end_date: str) -> SnowparkDataFrame:
    """
    This function filters the orders DataFrame to include only records for the selected brands, 
    ensures that users are non-null and sales amounts are non-negative, and limits the data 
    to orders made on or before the specified end date. 
    It then joins filters the orders data to include only those records where the BUSINESS_DATE 
    falls within the specified training period. 
    Additionally, it retains only those customers whose first order date is on or before the 
    start of the training period.

    Parameters:
    ----------
    df : SnowparkDataFrame
        The DataFrame containing sales order data.
    df_time : SnowparkDataFrame
        The DataFrame containing time-related data, including TIME_KEY and DAYPART_LEVEL1.
    BRAND : str
        THE brand name to filter the orders data. It must be either "Carl's Jr." or "Hardee's"
    start_date : str
        The start date for filtering orders in 'YYYY-MM-DD' format.
    end_date : str
        The end date for filtering orders in 'YYYY-MM-DD' format.

    Returns:
    -------
    SnowparkDataFrame
        A DataFrame containing filtered and processed orders data.
    """
    # Validate brand name:
    if BRAND not in ["Carl's Jr.","Hardee's"]:
        raise ValueError(f"{BRAND} not a supported brand.")
    
    # Filter dataframe
    df = df.filter(F.col("BRAND_NAME") == BRAND)
    df = df.filter(F.col("PUNCHH_USER_ID").is_not_null())
    df = df.filter(F.col("NET_FOOD_SALES_AMOUNT") >= 0)
    
    # Join data with day part
    df = (
        df
        .join(df_time, df["TIME_KEY"] == df_time["TIME_KEY"], how="left")
    )
    
    # Select columns
    order_df = (
        df
        .select("PUNCHH_USER_ID", 
                "SALES_ORDER_EXTENDED_KEY",
                "BUSINESS_DATE",
                "DAYPART_LEVEL1",
                F.coalesce(F.col("NET_FOOD_SALES_AMOUNT"), F.lit(0)).alias("ORDER_TOTAL"),
                F.coalesce(F.col("DISCOUNT_AMOUNT"), F.lit(0)).alias("DISCOUNT_AMOUNT"),
                F.coalesce(F.col("REDEMPTION_AMOUNT"), F.lit(0)).alias("REDEMPTION_AMOUNT"),
                F.coalesce(F.col("REDEMPTION_COUNT"), F.lit(0)).alias("REDEMPTION_COUNT")
        )
    )

    # Get first order of every customer
    first_orders_df = (
        order_df
        .group_by("PUNCHH_USER_ID")
        .agg(F.min("BUSINESS_DATE").alias("FIRST_ORDER_DATE"))
    )
    
    order_df = (
        order_df
        .join(first_orders_df, on="PUNCHH_USER_ID", how="inner")
        .with_column(
            "DAYS_SINCE_FIRST",
            F.datediff("day", F.col("FIRST_ORDER_DATE"), F.col("BUSINESS_DATE")))
            )
    
    # Filter data
    order_window_df = (
        order_df
        .filter(F.col("BUSINESS_DATE")>=start_date)
        .filter(F.col("BUSINESS_DATE")<end_date)
        .filter(F.col("FIRST_ORDER_DATE")<=start_date)
    )

    return order_window_df

#========================================================================================
# Feature engineering functions
#========================================================================================

def create_features_data(order_window_df: SnowparkDataFrame, 
                         start_date: str, 
                         end_date: str,
                         features: List[str]) -> SnowparkDataFrame:
    """
    Creates a features dataset by consolidating various order-related metrics.

    This function generates a features dataset by calculating and combining multiple 
    order-related features. It computes metrics such as active days, interpurchase days, 
    weekly slope, and streaks of purchases, and consolidates them into a single DataFrame.

    Parameters:
    ----------
    order_window_df : SnowparkDataFrame
        The DataFrame containing filtered orders data for the training window.
    start_date : str
        The start date for the analysis period in 'YYYY-MM-DD' format.
    end_date : str
        The end date for the analysis period in 'YYYY-MM-DD' format.
    features : List[str]
        List of features to include in the dataset.

    Returns:
    -------
    SnowparkDataFrame
        A DataFrame containing the consolidated features dataset.
    """

    # Validate list of features
    available_features = [
        "ORDERS", "ORDERS_LAST_30D_WINDOW", "SPEND", 
        "AVG_TICKET", "MAX_TICKET", "REDEMPTION",
        "REDEMPTION_COUNT", "AVG_REDEMPTION", "MAX_REDEMPTION",
        "DAYPART_BREAKFAST_PCT", "DAYPART_LUNCH_PCT", "DAYPART_DINNER_PCT",
        "ORDERS_PER_DAY", "SHARE_REDEMPTION", "DAYS_SINCE_FIRST",
        "DAYS_SINCE_LAST", "SHARE_LAST_30D", "ACTIVE_DAYS",
        "ACTIVE_WEEKS", "WEEKLY_SLOPE", "DAYS_STREAK_MAX",
        "DAYS_STREAK_LATEST", "INTERPURCHASE_MEAN", "INTERPURCHASE_STD"
    ]
    
    for feature in features:
        if feature not in available_features:
            raise ValueError(f"{feature} is not an available feature. List of available features: {available_features}")

    train_window = (end_date - start_date).days
    order_features_df = calculate_order_features(order_window_df, end_date, train_window)
    active_days = calculate_active_days(order_window_df)
    interpurchase_days = calculate_interpurchase_days(order_window_df)
    weekly_slope = calculate_weekly_slope(order_window_df)
    streaks = calculate_days_streaks(order_window_df)

    features_df = (
        order_features_df
            .join(active_days, on = "PUNCHH_USER_ID", how = "left")
            .join(interpurchase_days, on = "PUNCHH_USER_ID", how = "left")
            .join(weekly_slope, on = "PUNCHH_USER_ID", how = "left")
            .join(streaks, on = "PUNCHH_USER_ID", how = "left")
            
            .with_column("INTERPURCHASE_MEAN",F.coalesce(F.col("INTERPURCHASE_MEAN"),F.lit(1000)))
            .with_column("INTERPURCHASE_STD",F.coalesce(F.col("INTERPURCHASE_STD"),F.lit(-1)))
        )
    
    df_final = features_df.select(["PUNCHH_USER_ID"] + features)
    
    return df_final

def calculate_order_features(order_window_df: SnowparkDataFrame, 
                             end_date: str, 
                             train_window: int) -> SnowparkDataFrame:
    """
    Calculates various order-related features from the provided orders DataFrame.

    This function computes a range of metrics related to customer orders, including total 
    orders, total spend, average ticket size, maximum ticket size, redemption amounts, 
    and more. It also calculates the share of orders from the last 30 days of the training 
    window and the number of days since the first and last orders.

    Parameters:
    ----------
    order_window_df : SnowparkDataFrame
        The DataFrame containing filtered orders data for the training window.
    end_date : str
        The end date for the analysis period in 'YYYY-MM-DD' format.
    train_window : int
        The length of the training window in days, used to calculate averages and rates.

    Returns:
    -------
    SnowparkDataFrame
        A DataFrame containing the calculated order-related features.
    """

    last_30d_date = end_date - timedelta(days=30)

    order_features_df = (
        order_window_df
        .with_column("DAYPART_BREAKFAST", F.when(F.col("DAYPART_LEVEL1")=="BREAKFAST", 
                                                 F.lit(1)).otherwise(F.lit(0)))
        .with_column("DAYPART_LUNCH", F.when(F.col("DAYPART_LEVEL1")=="LUNCH", 
                                             F.lit(1)).otherwise(F.lit(0)))
        .with_column("DAYPART_DINNER", F.when(F.col("DAYPART_LEVEL1")=="DINNER", 
                                              F.lit(1)).otherwise(F.lit(0)))
        .with_column("ORDER_LAST_30D_WINDOW", F.when(F.col("BUSINESS_DATE")>=last_30d_date, 
                                               F.lit(1)).otherwise(F.lit(0)))
        .group_by("PUNCHH_USER_ID")
        .agg(
            F.count(F.lit(1)).alias("ORDERS"),
            F.sum(F.col("ORDER_LAST_30D_WINDOW")).alias("ORDERS_LAST_30D_WINDOW"),
    
            F.sum(F.col("ORDER_TOTAL")).alias("SPEND"),
            F.avg(F.col("ORDER_TOTAL")).alias("AVG_TICKET"),
            F.max(F.col("ORDER_TOTAL")).alias("MAX_TICKET"),
    
            F.sum(F.col("REDEMPTION_AMOUNT")).alias("REDEMPTION"),
            F.sum(F.col("REDEMPTION_COUNT")).alias("REDEMPTION_COUNT"),
            F.avg(F.col("REDEMPTION_AMOUNT")).alias("AVG_REDEMPTION"),
            F.max(F.col("REDEMPTION_AMOUNT")).alias("MAX_REDEMPTION"),
    
            F.min(F.col("FIRST_ORDER_DATE")).alias("FIRST_ORDER_DATE"),
            F.max(F.col("BUSINESS_DATE")).alias("LAST_ORDER_DATE"),
    
            F.avg(F.col("DAYPART_BREAKFAST")).alias("DAYPART_BREAKFAST_PCT"),
            F.avg(F.col("DAYPART_LUNCH")).alias("DAYPART_LUNCH_PCT"),
            F.avg(F.col("DAYPART_DINNER")).alias("DAYPART_DINNER_PCT"), 
            
        )
        .with_column("ORDERS_PER_DAY",F.col("ORDERS")/F.lit(train_window))
        .with_column("SHARE_REDEMPTION", F.when(F.col("SPEND")>0,
            F.col("REDEMPTION")/(F.col("REDEMPTION") + F.col("SPEND")))
            .otherwise(F.lit(0)))
        .with_column(
            "DAYS_SINCE_FIRST",
            F.datediff("day", F.col("FIRST_ORDER_DATE"), F.lit(end_date))
        )
            .with_column(
            "DAYS_SINCE_LAST",
            F.datediff("day", F.col("LAST_ORDER_DATE"), F.lit(end_date))
        )
        .with_column("SHARE_LAST_30D", F.col("ORDERS_LAST_30D_WINDOW")/F.col("ORDERS"))
        .drop("FIRST_ORDER_DATE","LAST_ORDER_DATE")
        
    )

    return order_features_df

def calculate_active_days(order_window_df: SnowparkDataFrame) -> SnowparkDataFrame:
    """
    Calculates the total number of active days for each user in the training window.

    Parameters:
    ----------
    order_window_df : SnowparkDataFrame
        The DataFrame containing filtered orders data for the training window.

    Returns:
    -------
    SnowparkDataFrame
        A DataFrame containing the total active days for each user.
    """

    active_days = (
        order_window_df
            .select("PUNCHH_USER_ID","BUSINESS_DATE")
            .distinct()
            .groupBy("PUNCHH_USER_ID")
            .agg(F.count("BUSINESS_DATE").alias("ACTIVE_DAYS"))
    )

    return active_days

def calculate_interpurchase_days(order_window_df: SnowparkDataFrame) -> SnowparkDataFrame:
    """
    Calculates the mean and standard deviation of interpurchase days for each user.

    Interpurchase days are defined as the difference in days between the current order 
    and the previous order.

    Parameters:
    ----------
    order_window_df : SnowparkDataFrame
        The DataFrame containing filtered orders data for the training window.

    Returns:
    -------
    SnowparkDataFrame
        A DataFrame containing the calculated interpurchase metrics for each user.
    """
    
    win = W.partition_by("PUNCHH_USER_ID").order_by("DAYS_SINCE_FIRST")
    
    interpurchase_days = (
        order_window_df
            .with_column("LAG_DAYS_SINCE_FIRST", F.lag("DAYS_SINCE_FIRST").over(win))
            .with_column("INTERPURCHASE_DAYS", F.col("DAYS_SINCE_FIRST") - F.col("LAG_DAYS_SINCE_FIRST"))
            .filter(F.col("INTERPURCHASE_DAYS").is_not_null() & F.col("INTERPURCHASE_DAYS") > 0)
            .group_by("PUNCHH_USER_ID")
            .agg(
                F.avg("INTERPURCHASE_DAYS").alias("INTERPURCHASE_MEAN"),
                F.stddev("INTERPURCHASE_DAYS").alias("INTERPURCHASE_STD"),
            )
    )

    return interpurchase_days

def calculate_weekly_slope(order_window_df: SnowparkDataFrame) -> SnowparkDataFrame:
    """
    Calculates the weekly trend slope for customers with orders in multiple weeks.
    It identifies customers who have placed orders in at least two different weeks 
    and calculates the slope of their weekly order trend. 
    The slope is set to 0 for users with orders in fewer than two weeks.

    Parameters:
    ----------
    order_window_df : SnowparkDataFrame
        The DataFrame containing filtered orders data for the training window.

    Returns:
    -------
    SnowparkDataFrame
        A DataFrame containing the calculated weekly trend metrics for each user.
    """

    # Weekly trend slope
    weekly_slope = (
        order_window_df
            .with_column("WEEK_IDX",F.floor((F.col("DAYS_SINCE_FIRST") - F.lit(1)) / F.lit(7)) + F.lit(1))
            .group_by("PUNCHH_USER_ID", "WEEK_IDX")
            .agg(F.count(F.lit(1)).alias("ORDERS_WK"))
            .group_by("PUNCHH_USER_ID")
            .agg(
                F.count(F.lit(1)).alias("ACTIVE_WEEKS"),
                F.sum(F.col("WEEK_IDX")).alias("SUM_X"),
                F.sum(F.col("ORDERS_WK")).alias("SUM_Y"),
                F.sum(F.col("WEEK_IDX") * F.col("WEEK_IDX")).alias("SUM_XX"),
                F.sum(F.col("WEEK_IDX") * F.col("ORDERS_WK")).alias("SUM_XY"),
            )
            .with_column("NUM_SLOPE", F.col("ACTIVE_WEEKS") * F.col("SUM_XY") - F.col("SUM_X") * F.col("SUM_Y"))
            .with_column("DEN_SLOPE", F.col("ACTIVE_WEEKS") * F.col("SUM_XX") - F.col("SUM_X") * F.col("SUM_X"))
            .with_column("WEEKLY_SLOPE", 
                         F.when(F.col("ACTIVE_WEEKS")>=2, F.col("NUM_SLOPE")/F.col("DEN_SLOPE"))
                            .otherwise(F.lit(0)))
            .select("PUNCHH_USER_ID","ACTIVE_WEEKS","WEEKLY_SLOPE")
    )

    return weekly_slope

def calculate_days_streaks(order_window_df: SnowparkDataFrame) -> SnowparkDataFrame:
    """
    Calculates the maximum and latest streak length of consecutive days with orders.

    Parameters:
    ----------
    order_window_df : SnowparkDataFrame
        The DataFrame containing filtered orders data for the training window.

    Returns:
    -------
    SnowparkDataFrame
        A DataFrame containing the calculated streak metrics for each user.
    """

    # Streaks
    win = W.partition_by("PUNCHH_USER_ID").order_by("DAYS_SINCE_FIRST")
    win_user = W.partition_by("PUNCHH_USER_ID").order_by(F.desc("CONSEC_GRP"))
    
    streaks = (
        order_window_df
            .select("PUNCHH_USER_ID","BUSINESS_DATE","DAYS_SINCE_FIRST")
            .distinct()
            .with_column("RN", F.row_number().over(win))
            .with_column("CONSEC_GRP", F.col("DAYS_SINCE_FIRST") - F.col("RN") + 1)
            .group_by("PUNCHH_USER_ID","CONSEC_GRP")
            .agg(F.count(F.lit(1)).alias("STREAK_LEN"))
            .with_column("RANK_CONSEC_GRP", F.row_number().over(win_user))
            .with_column("LATEST_STREAK", F.when(F.col("RANK_CONSEC_GRP")==1,F.col("STREAK_LEN"))
                                                .otherwise(F.lit(0)))
            .group_by("PUNCHH_USER_ID")
            .agg(F.max("STREAK_LEN").alias("DAYS_STREAK_MAX"),
                 F.max("LATEST_STREAK").alias("DAYS_STREAK_LATEST"))
        )

    return streaks

def save_dataframe(df: SnowparkDataFrame, 
                   OUTPUT_DATABASE: str, 
                   OUTPUT_SCHEMA: str, 
                   OUTPUT_TABLE: str) -> bool:
    """
    Saves a Snowpark DataFrame to a specified table in a Snowflake database.

    Parameters:
    ----------
    df : SnowparkDataFrame
        The DataFrame to be saved to the Snowflake table.
    OUTPUT_DATABASE : str
        The name of the Snowflake database where the table will be created or overwritten.
    OUTPUT_SCHEMA : str
        The name of the schema within the database where the table will be created or overwritten.
    OUTPUT_TABLE : str
        The name of the table where the DataFrame will be saved.

    Returns:
    -------
    bool
        True if the DataFrame was saved successfully, False otherwise.
    """
    
    try:
        df.write.save_as_table(f"{OUTPUT_DATABASE}.{OUTPUT_SCHEMA}.{OUTPUT_TABLE}", 
                                mode="overwrite")
        return True
    except Exception as e:
        print(f"Error saving DataFrame: {e}")
        return False
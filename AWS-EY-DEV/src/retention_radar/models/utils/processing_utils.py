# Imports
from snowflake.snowpark import DataFrame as SnowparkDataFrame

import numpy as np
import pandas as pd


def data_model_to_pandas(df_model: SnowparkDataFrame) -> pd.DataFrame:
    """
    This function converts the input Snowpark DataFrame into a Pandas DataFrame, 
    checks for any missing values in the resulting DataFrame, and raises an error 
    if any missing values are found.

    Parameters:
    ----------
    df_model : SnowparkDataFrame
        The Snowpark DataFrame containing the data to be transformed.

    Returns:
    -------
    pd.DataFrame
        A Pandas DataFrame containing the transformed data.
    """

    # Transform data to pandas dataframe
    pdf = df_model.to_pandas()

    # Check for missing values
    missing_columns = pdf.columns[pdf.isnull().any()].tolist()

    if missing_columns:
        raise ValueError(f"Missing values found in columns: {', '.join(missing_columns)}")
    
    return pdf

def drop_outliers(pdf: pd.DataFrame, 
                  column: str, 
                  limit: float = None, 
                  iqr: bool = False) -> pd.DataFrame:
    """
    Drops outliers in a specified column of a Pandas DataFrame.

    This function removes outliers from the given column using either a specified 
    limit, the Interquartile Range (IQR) method, or values above the 99th percentile. 

    Parameters:
    ----------
    pdf : pd.DataFrame
        The Pandas DataFrame from which to drop outliers.
    column : str
        The name of the column in which to identify and drop outliers.
    limit : float, optional
        A specified upper limit for outlier detection. If None, the IQR method 
        or the 99th percentile will be used.
    iqr : bool, optional
        If True, the IQR method will be used to determine the upper limit for 
        outlier detection. If False, the 99th percentile will be used. Default is False.

    Returns:
    -------
    pd.DataFrame
        A Pandas DataFrame with outliers removed from the specified column.
    """

    if limit == None:

        Q1 = pdf[column].quantile(0.25)
        Q3 = pdf[column].quantile(0.75)
        IQR = Q3 - Q1
        
        upper_iqr = Q3 + 1.5 * IQR
        p99 = pdf[column].quantile(0.99)        
        
        # Define upper limit
        if iqr:
            upper_limit = upper_iqr
        else:
            upper_limit = p99
    else:
        upper_limit = limit

    # Drop outliers
    pdf = pdf[pdf[column] <= upper_limit]

    print(f"Outliers were dropped from {column} using an upper limit of {upper_limit}.")

    return pdf
# Imports
from snowflake.snowpark import functions as F
from snowflake.snowpark.window import Window as W
from snowflake.snowpark import DataFrame as SnowparkDataFrame
from snowflake.snowpark import Session
from snowflake.ml.registry import Registry
from xgboost import XGBClassifier
from typing import Tuple, List, Union
from datetime import datetime, timedelta, timezone
from snowflake.snowpark.functions import udf
from snowflake.snowpark.types import FloatType


import re
import pandas as pd

import feature_creation_utils as fcu


def get_users_table(session: Session,
                    DATABASE: str,
                    SCHEMA: str,
                    TABLE_USER_IDS: str) -> SnowparkDataFrame:
    """
    Retrieves a DataFrame of user IDs from a specified database table.

    Parameters:
    ----------
    session : Session
        The Snowflake session object used to connect to the database.
    DATABASE : str
        The name of the database containing the user IDs.
    SCHEMA : str
        The name of the schema within the database that contains the user IDs table.
    TABLE_USER_IDS : str
        The name of the table containing the user IDs.

    Returns:
    -------
    SnowparkDataFrame
        A DataFrame of user IDs retrieved from the specified table.
    """

    df = session.table(
        f"{DATABASE}.{SCHEMA}.{TABLE_USER_IDS}")

    if "PUNCHH_USER_ID" not in df.schema.names:
        raise ValueError(
            "The DataFrame does not contain a 'PUNCHH_USER_ID' column.")

    df_users = df.select("PUNCHH_USER_ID").distinct()

    return df_users


def load_model(session: Session,
               DATABASE: str,
               SCHEMA: str,
               BRAND: str,
               VERSION: str = None) -> Tuple:
    """
    This function retrieves the latest version of a trained model from the model registry,
    and extracts the model's features from its signature.

    Parameters:
    ----------
    session : Session
        The Snowflake session object used to connect to the model registry.
    DATABASE : str
        The name of the database where the model is registered.
    SCHEMA : str
        The name of the schema within the database for model administration.
    BRAND : str
        The brand name associated with the model. Supported brands are "Carl's Jr." and "Hardee's".
    VERSION : str, optional
        Optional model version to load. When supplied, the function attempts 
        to retrieve that exact version from the registry and raises an error 
        if it is not available. When omitted, the function loads the most 
        recent model version ("LAST").
    Returns:
    -------
    Tuple
        A tuple containing the loaded model and a list of its features.
    """

    # Validate brand name
    if BRAND not in ["Carl's Jr.", "Hardee's"]:
        raise ValueError(f"{BRAND} not a supported brand.")

    if BRAND == "Carl's Jr.":
        brand_name = "CARLSJR"
    else:
        brand_name = "HARDEES"

    reg = Registry(session=session,
                   database_name=DATABASE,
                   schema_name=SCHEMA)

    model_name = reg.get_model(f"RETENTION_RADAR_{brand_name}")
    # error check no model registered
    if model_name is None:
        raise ValueError(
            f"No model registered as RETENTION_RADAR_{brand_name} "
            f"in DATABASE='{DATABASE}', SCHEMA='{SCHEMA}'."
        )

    # Load the correct version
    if VERSION:
        try:
            model = model_name.version(VERSION)
        except Exception:
            raise ValueError(
                f"Requested version '{VERSION}' does not exist for "
                f"RETENTION_RADAR_{brand_name}."
            )
    else:
        # No version provided: prefer the DEFAULT alias; if not set, fall back to LAST
        model_version = None
        # Try DEFAULT alias first
        try:
            model_version = model_name.version("LAST")
        except Exception:
            # DEFAULT alias not present; fall back to LAST
            try:
                model_version = model_name.version("DEFAULT")
            except Exception:
                raise ValueError(
                    f"No default or latest version found for RETENTION_RADAR_{brand_name}."
                )

    sig_text = str(model.show_functions()[0]["signature"])

    # The model signature text contains feature definitions in the form: name='feature_name'
    # This regex extracts all feature names inside those name='...' occurrences.
    features = re.findall(r"name='([^']+)'", sig_text)

    # The output column ("output_feature_0") is included in the signature,
    # but we remove it because we only want the input features used by the model.
    features.remove("output_feature_0")

    return model, features


def feature_creation(session: Session,
                     DATABASE: str,
                     FACT_SCHEMA: str,
                     DIM_SCHEMA: str,
                     BRAND: str,
                     start_date: str,
                     end_date: str,
                     punchh_user_ids: Union[List, SnowparkDataFrame],
                     features: List) -> SnowparkDataFrame:
    """
    This function generates feature data for the specified brand based on the provided user IDs.

    Parameters:
    ----------
    session : Session
        The Snowflake session object used to connect to the database.
    DATABASE : str
        The name of the database containing the sales order and time dimension data.
    FACT_SCHEMA : str
        The name of the schema within the database that contains the sales order data.
    DIM_SCHEMA : str
        The name of the schema within the database that contains the time dimension data.
    BRAND : str
        The brand name for which features are being created.
    start_date : str
        The start date for the feature creation period (format: 'YYYY-MM-DD').
    end_date : str
        The end date for the feature creation period (format: 'YYYY-MM-DD').
    punchh_user_ids : Union[List, SnowparkDataFrame]
        A list of user IDs or a Snowpark DataFrame containing user IDs to filter the sales order data.
    features : List
        A list of feature names to be generated.

    Returns:
    -------
    DataFrame
        A DataFrame containing the generated features for the specified brand and date range.
    """

    # Load and process data
    df = session.table(
        f"{DATABASE}.{FACT_SCHEMA}.SALES_ORDER_EXTENDED"
    )

    df_time = session.table(
        f"{DATABASE}.{DIM_SCHEMA}.TIME"
    ).select("TIME_KEY", "DAYPART_LEVEL1")

    # Check the type of punchh_user_ids and filter accordingly
    if isinstance(punchh_user_ids, list):
        df = df.filter(F.col("PUNCHH_USER_ID").isin(punchh_user_ids))
    elif isinstance(punchh_user_ids, SnowparkDataFrame):
        df = df.join(punchh_user_ids, on="PUNCHH_USER_ID", how="inner")

    # Validate resulting user set
    if df.count() == 0:
        raise ValueError(
            "No matching users found for the provided punchh_user_ids. "
            "Please verify the IDs are valid."
        )

    order_window_df = fcu.process_data(
        df, df_time, BRAND, start_date, end_date)

    # Generate features data
    features_df = fcu.create_features_data(
        order_window_df, start_date, end_date, features)

    return features_df


def make_predictions(model,
                     pdf: pd.DataFrame,
                     features: List,
                     cutoff: float = 0.5) -> pd.DataFrame:
    """
    Makes predictions using a trained model on a given DataFrame.

    This function loads a trained model and uses it to predict the probability of dormancy 
    for each entry in the provided DataFrame. It also classifies entries as dormant or not 
    based on a specified cutoff probability.

    Parameters:
    ----------
    model : Any
        The trained model to be used for making predictions. 
        It should have a `predict_proba` method.
    pdf : pd.DataFrame
        A DataFrame containing the input data for making predictions.
    features : List
        A list of feature names to be used for predictions.
    cutoff : float, optional
        The probability threshold for classifying an entry as dormant. Default is 0.5.

    Returns:
    -------
    pd.DataFrame
        A DataFrame containing the original data along with the predicted dormancy probability 
        and a binary classification of dormancy.
    """

    xgb_obj = model.load(force=True)
    pred = xgb_obj.predict_proba(pdf[features])[:, 1]

    df_pred = pdf.copy()
    df_pred["DORMANCY_PROB"] = pred
    df_pred["DORMANT_PRED"] = (pred >= cutoff).astype(int)

    # Add string representation of prediction:
    df_pred["DORMANT_LABEL"] = df_pred["DORMANT_PRED"].apply(
        lambda x: "DORMANT" if x == 1 else "NON-DORMANT"
    )

    return df_pred


def save_predictions(session: Session,
                     pdf: pd.DataFrame,
                     OUTPUT_DATABASE: str,
                     OUTPUT_SCHEMA: str,
                     BRAND: str,
                     OUTPUT_TABLE: str = None) -> bool:
    """
    Saves prediction results to a specified database and schema.

    Parameters:
    ----------
    session : Session
        The Snowflake session object used to connect to the database.
    pdf : pd.DataFrame
        A DataFrame containing the prediction results to be saved.
    OUTPUT_DATABASE : str
        The name of the database where the predictions will be stored.
    OUTPUT_SCHEMA : str
        The name of the schema within the database for storing the predictions.
    BRAND : str
        The brand name associated with the predictions. 
        Supported brands are "Carl's Jr." and "Hardee's".
    OUTPUT_TABLE : str, optional
        Optional name of the output table. If not provided, a timestamped table
        name will be automatically generated.

    Returns:
    -------
    bool
        True if the predictions were saved successfully, False otherwise.
    """

    # Validate brand name
    if BRAND not in ["Carl's Jr.", "Hardee's"]:
        raise ValueError(f"{BRAND} not a supported brand.")

    if BRAND == "Carl's Jr.":
        brand_name = "CARLSJR"
    else:
        brand_name = "HARDEES"

    # If no table name is provided, generate one with UTC timestamp
    if OUTPUT_TABLE is None:
        utc_timestamp = datetime.now(timezone.utc).strftime("%Y%m%d_%H%M%S")
        OUTPUT_TABLE = f"RETENTION_RADAR_PREDICTIONS_{brand_name}_{utc_timestamp}"

    df = session.create_dataframe(pdf)
    output = fcu.save_dataframe(
        df, OUTPUT_DATABASE, OUTPUT_SCHEMA, OUTPUT_TABLE)
    return output


def create_model_udf(session: Session,
                     DATABASE: str,
                     SCHEMA: str,
                     BRAND: str,
                     VERSION: str = None,
                     STAGE: str = "@ML_STAGE",
                     UDF_NAME: str = "PREDICT_RETENTION") -> bool:
    """
    Creates a permanent Snowflake UDF that serves the trained model for SQL inference.

    Parameters
    ----------
    session : Session
        Snowflake session.
    DATABASE : str
        Database where the model is registered.
    SCHEMA : str
        Schema where the model is registered.
    BRAND : str
        Brand name ("Carl's Jr." or "Hardee's").
    VERSION : str, optional
        Model version to load. If None, loads "LAST".
    STAGE : str
        Internal stage for storing UDF artifacts.
    UDF_NAME : str
        Name of the SQL UDF.

    Returns
    -------
    bool
        A bool containing:
        - True
        - False
    """
    try:
        # Ensure stage exists
        session.sql(
            f"CREATE STAGE IF NOT EXISTS {DATABASE}.{SCHEMA}.{STAGE}").collect()

        # Load model and get features
        model, features = load_model(session, DATABASE, SCHEMA, BRAND, VERSION)

        # Needed so UDF can access the underlying XGBoost model object
        xgb_model = model.load(force=True)

        @udf(
            name=UDF_NAME,
            is_permanent=True,
            replace=True,
            stage_location=STAGE,
            packages=["snowflake-ml-python", "pandas", "xgboost"],
            return_type=FloatType(),
            input_types=[FloatType()] * len(features)
        )
        def predict_udf(*cols):
            import pandas as pd

           # Build input DF with same order as model features
            df = pd.DataFrame([cols], columns=features)

            # Output probability of dormancy (class 1)
            pred = xgb_model.predict_proba(df)[0, 1]
            return float(pred)

        return True

    except Exception as e:
        print(f"Error creating UDF:", e)
        return False

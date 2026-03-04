import pandas as pd


def construct_init_training_df(
    database: str,
    schema: str,
    table_name: str,
    session
) -> tuple[pd.DataFrame, list[str]]:
    """
    Construct an initial training DataFrame from a database table.

    Parameters
    ----------
    database : str
        The name of the database.
    schema : str
        The schema within the database.
    table_name : str
        The name of the table to read from.
    session : Any
        The session object to interact with the database.

    Returns
    -------
    tuple[pd.DataFrame, list[str]]
        A DataFrame containing the training data and a list of training column names.
    """
    features_df = session.table(f"{database}.{schema}.{table_name}")
    training_cols = features_df.columns

    # Filter out any column containing "365" or "loyalty" (case-insensitive)
    training_cols = [
        c for c in training_cols
        if ("365" not in c.lower()) and ("loyalty" not in c.lower()) and ("punchh" not in c.lower()) and ("cluster" not in c.lower())
    ]
    pdf = features_df.to_pandas().copy()
    pdf = pdf[pdf["SPEND_FUTURE_365D"].notna() & pdf["ORDERS_365D"].notna()]
    pdf[training_cols] = pdf[training_cols].fillna(0.0)

    return pdf, training_cols


def get_xgboost_model_params() -> dict:
    """
    Retrieve default parameters for XGBoost model training.

    Returns
    -------
    dict
        A dictionary containing default parameters for XGBoost.
    """
    return {
        "objective": "count:poisson",
        "eval_metric": ["poisson-nloglik", "mae"],
        "tree_method": "hist",
        "device": "cuda",
        "grow_policy": "lossguide",
        "subsample": 0.6,
        "colsample_bytree": 1,
        "random_state": 42,
        "eta": 0.02,
        "max_leaves": "48",
        "max_depth": "6",
        "min_child_weight": 10,
        "gamma": 0.5,
        "colsample_bylevel": 1,
        "lambda": 1,
        "alpha": 0.5,
        "max_bin": "128"
    }


def get_brand_table_name(
        input_brand,
        brand_options=["Carl's Jr.", "Hardee's"]
):
    if input_brand not in brand_options:
        raise ValueError(
            f"{input_brand} not a supported brand, must be in {brand_options}")

    if input_brand == "Carl's Jr.":
        return "CARLSJR"
    else:
        return "HARDEES"

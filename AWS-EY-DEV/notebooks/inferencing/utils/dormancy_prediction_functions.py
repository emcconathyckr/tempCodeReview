# Imports
from snowflake.snowpark import functions as F
from snowflake.snowpark.window import Window as W
from datetime import datetime, timedelta

import numpy as np
import pandas as pd

from sklearn.ensemble import RandomForestClassifier
from sklearn.model_selection import train_test_split, GridSearchCV, StratifiedKFold
from sklearn.metrics import classification_report, accuracy_score, roc_auc_score
from sklearn.metrics import precision_score, recall_score, f1_score
from xgboost import XGBClassifier 

#========================================================================================
# Main Function
#========================================================================================

def run_pipeline(
        DATABASE,
        FACT,
        DIM,
        brand,
        train_window,
        target_window,
        cutoff,
        current_date,
        start_train_date, 
        end_train_date,
        start_pred_date,
        end_pred_date,
        session
):
    """
    Runs the dormancy prediction pipeline:
    1. Data processing
    2. Model training and evaluation
    3. Future dormancy prediction
    """
    # Process data
    order_df, order_window_df, df_model = process_data(
                                            session, DATABASE, FACT, 
                                            DIM, brand, current_date, 
                                            start_train_date, end_train_date, 
                                            train_window)
    
    # Modeling
    features = get_features_names()
    X_train, X_test, model, dict_results, orders_limit = train_evaluate_model(features, 
                                                                              df_model,
                                                                              cutoff)
    
    # Future dormancy prediction
    X_pred_final = predict_future_dormancy(order_df, start_pred_date, end_pred_date, 
                            train_window, orders_limit, model, features, cutoff)

    return X_pred_final


#========================================================================================
# Cohesive functions
#========================================================================================

def process_data(session, DATABASE, FACT, DIM, brand, 
                 current_date, start_date, end_date, train_window):
    """
    Executes data processing by loading the data, filtering and selecting order data, 
    filtering the training window data, and creating the input data for the predictive model.
    """

    df, df_time = load_data(session, DATABASE, FACT, DIM)
    order_df = get_orders_data(df, df_time, brand, current_date)
    order_window_df = get_train_window_data(order_df,start_date, end_date)
    df_model = create_model_data(order_df, start_date, end_date, train_window)

    return order_df, order_window_df, df_model

def train_evaluate_model(features, df_model, cutoff):
    """
    Trains and evaluates the predictive model.
    """
    
    pdf, orders_limit = preprocess_model_data(df_model)
    X_train, X_test, y_train, y_test = create_train_test_data(pdf, features)
    
    params = {'colsample_bytree': 0.7, 
                   'learning_rate': 0.05, 
                   'max_depth': 5, 
                   'n_estimators': 200, 
                   'reg_lambda': 10, 
                   'subsample': 0.8} 
    
    model = fit_model(X_train, y_train, params = params)
    y_pred, y_pred_proba = generate_prediction(X_test, model, cutoff)
    dict_results = evaluate_model(y_test, y_pred)

    return X_train, X_test, model, dict_results, orders_limit

def predict_future_dormancy(order_df, start_date, end_date, 
                        train_window, orders_limit, 
                        model, features, cutoff):
    """
    Predicts customer dormancy in the following period given historical data between `start_date` and `end_date`.
    """
    
    # Create input data
    predict_data = get_train_window_data(order_df,start_date, end_date)
    predict_features = create_features_data(predict_data, end_date, train_window)
    predict_pdf = data_model_to_pandas(predict_features)
    predict_pdf,orders_limit = drop_outliers(predict_pdf,"ORDERS", limit = orders_limit)
    X_pred = create_predict_data(predict_pdf, features)
    
    # Predict data
    y_pred_new, y_proba_new = generate_prediction(X_pred, model, cutoff)

    # Get final results
    predict_pdf["DORMANCY_PROB"] = y_proba_new
    predict_pdf["DORMANT_PRED"] = y_pred_new
    X_pred_final = predict_pdf[["PUNCHH_USER_ID","DORMANCY_PROB","DORMANT_PRED"]]

    return X_pred_final

#========================================================================================
# Pre-processing data functions
#========================================================================================

def load_data(session, DATABASE, FACT, DIM):
    """
    Loads data from the SALES_ORDER_EXTENDED and TIME tables.
    """

    # Loading data
    df = session.table(
        f"{DATABASE}.{FACT}.SALES_ORDER_EXTENDED")

    df_time = session.table(
        f"{DATABASE}.{DIM}.TIME"
    ).select("TIME_KEY", "DAYPART_LEVEL1")

    return df, df_time

def get_orders_data(df, df_time, brand, current_date):
    """
    Gets orders data by filtering the orders table for selected brands, non-null users, and non-negative sales.
    Then, it joins the orders data with time to obtain day part time information,
    selects relevant columns for the analysis, and identifies the first order for each customer.
    """
    
    # Filter dataframe
    df = df.filter(F.col("BRAND_NAME").isin(brand))
    df = df.filter(F.col("PUNCHH_USER_ID").is_not_null())
    df = df.filter(F.col("NET_FOOD_SALES_AMOUNT") >= 0)
    df = df.filter(F.col("BUSINESS_DATE")<=current_date)
    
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

    return order_df

def get_train_window_data(order_df,start_date, end_date):
    """
    Gets training window data by filtering orders data between `start_date` and `end_date`.
    Keeps customers whose first order was at the beginning of the training period or earlier.
    """

    # Filter data
    order_window_df = (
        order_df
        .filter(F.col("BUSINESS_DATE")>=start_date)
        .filter(F.col("BUSINESS_DATE")<end_date)
        .filter(F.col("FIRST_ORDER_DATE")<=start_date)
    )

    return order_window_df

def get_target_data(order_df,start_date, end_date):
    """
    Gets the target by filtering data for the 90 days following the training period,
    grouping the data by PUNCHH_USER_ID, and defining the target variable as:
    1 when the customer has no orders in the target period,
    0 otherwise.
    """

    # Filter data
    order_target_df = (
        order_df
        .filter(F.col("FIRST_ORDER_DATE")<=start_date)
        .with_column("ORDER_TARGET", F.when(F.col("BUSINESS_DATE")>end_date, F.lit(1))
                                        .otherwise(F.lit(0)))
    )

    # Flag customers as dormants 
    customer_labeled_df = (
        order_target_df
        .group_by("PUNCHH_USER_ID")
        .agg(
            F.sum(F.col("ORDER_TARGET")).alias("ORDERS_TARGET"),
        )
        .with_column("DORMANT",F.when(F.col("ORDERS_TARGET")==0,F.lit(1))
                    .otherwise((F.lit(0))))
        .drop("ORDERS_TARGET")   
        )

    return customer_labeled_df

def create_model_data(order_df, start_date, end_date, train_window):
    """
    Creates model data by joining the features dataset with the target data using PUNCHH_USER_ID.
    """
    
    order_window_df = get_train_window_data(order_df,start_date, end_date)
    customer_labeled_df = get_target_data(order_df,start_date, end_date)
    features_df = create_features_data(order_window_df, end_date, train_window)

    df_model = (
        features_df
        .join(customer_labeled_df, on = "PUNCHH_USER_ID", how = "left")
    )
    
    return df_model

#========================================================================================
# Feature engineering functions
#========================================================================================

def create_features_data(order_window_df, end_date, train_window):
    """
    Creates a features dataset by consolidating order-related features, active days,
    interpurchase days, weekly slope, and days streaks.
    """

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
    
    return features_df

def calculate_order_features(order_window_df, end_date, train_window):
    """
    Calculates order-related features such as total orders, spend, average ticket,
    max ticket, redemption amount, redemption share, orders per day, 
    days since first order, days since last order,
    and share of orders from the last 30 days of the training window.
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

def calculate_active_days(order_window_df):
    """
    Calculates the total active days in the training window.
    """

    active_days = (
        order_window_df
            .select("PUNCHH_USER_ID","BUSINESS_DATE")
            .distinct()
            .groupBy("PUNCHH_USER_ID")
            .agg(F.count("BUSINESS_DATE").alias("ACTIVE_DAYS"))
    )

    return active_days

def calculate_interpurchase_days(order_window_df):
    """
    Calculates the mean and standard deviation of the interpurchase days,
    which are the days between orders.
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

def calculate_weekly_slope(order_window_df):
    """
    Calculates the weekly trend, taking into account customers with orders 
    in at least two different weeks during the training period.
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

def calculate_days_streaks(order_window_df):
    """
    Calculates the maximum and latest streak length, which are consecutive days with orders. 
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

#========================================================================================
# Modelling functions
#========================================================================================

def preprocess_model_data(df_model):
    """
    Pre-processes model data by transforming it from a Spark table 
    to a Pandas DataFrame and dropping outliers in the ORDERS column.
    """
    
    pdf = data_model_to_pandas(df_model)
    pdf, orders_limit = drop_outliers(pdf,"ORDERS")
    
    return pdf, orders_limit

def data_model_to_pandas(df_model):
    """
    Transforms data from a Spark table to a Pandas DataFrame.
    """
    
    # Transform data to pandas dataframe
    
    pdf = df_model.to_pandas()
    na_values = pdf.isna().sum().sum()

    return pdf

def drop_outliers(pdf, column, limit = None, iqr = False):
    """
    Drops outliers in a given `column`. The outliers are removed using either
    a `limit` specified as a parameter, the IQR method, or values above the 99th percentile.
    """

    if limit == None:

        Q1 = pdf[column].quantile(0.25)
        Q3 = pdf[column].quantile(0.75)
        IQR = Q3 - Q1
        
        lower_iqr = Q1 - 1.5 * IQR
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
    pdf = pdf[pdf[column]<=upper_limit]
    return pdf, upper_limit

def get_features_names():
    """
    Returns a list of the features for the model.
    """

    features = [
        "ORDERS",
        "SPEND", 
        "AVG_TICKET", 
        "MAX_TICKET", 
        "REDEMPTION", 
        "REDEMPTION_COUNT", 
        "AVG_REDEMPTION", 
        "MAX_REDEMPTION", 
        "DAYPART_LUNCH_PCT", 
        "DAYPART_DINNER_PCT", 
        "ORDERS_PER_DAY", 
        "SHARE_REDEMPTION",
        "DAYS_SINCE_FIRST", 
        "DAYS_SINCE_LAST", 
        "SHARE_LAST_30D", 
        "ACTIVE_DAYS", 
        "ACTIVE_WEEKS", 
        "WEEKLY_SLOPE", 
        "DAYS_STREAK_MAX", 
        "DAYS_STREAK_LATEST", 
        "INTERPURCHASE_MEAN", 
        "INTERPURCHASE_STD"
    ]

    return features

def create_train_test_data(pdf, features, test_size = 0.2, random_state = 42):
    """
    Creates train and test data by selecting features from the input DataFrame, 
    selecting the target column, and
    splitting the data into two random samples based on a `test_size` parameter.
    """
    
    target = "DORMANT"
    
    X = pdf[features].copy()
    y = pdf[target]

    # Split data into train and test
    X_train, X_test, y_train, y_test = train_test_split(
        X, y, test_size = test_size, random_state = random_state, stratify = y
    )

    return X_train, X_test, y_train, y_test

def create_predict_data(pdf, features):
    """
    Creates data for prediction by selecting features from the input DataFrame.
    """
    X_pred = pdf[features].copy()
    
    return X_pred

def fit_model(X_train, y_train,
               random_state = 42, params = {}):
    """
    Fits a XGBoost classifier on the training dataset provided as a parameter.
    """

    model = XGBClassifier(**params,
        objective='binary:logistic',
        eval_metric='logloss',
        random_state=random_state
    )
    model.fit(X_train, y_train)

    return model

def generate_prediction(data, model, cutoff):
    """
    Generates predictions on the provided `data` using the fitted `model`.
    """
    
    y_pred_proba = model.predict_proba(data)[:,1]
    y_pred = (y_pred_proba >= cutoff).astype(int)
    
    return y_pred, y_pred_proba

def evaluate_model(y_test, y_pred):
    """
    Evaluates the model's performance by calculating various metrics, 
    including Accuracy, F1 Score, AUC, Precision, Recall, and a classification report. 
    These metrics are based on the true and predicted values for the target, 
    which are provided as parameters.
    """

    accuracy = accuracy_score(y_test, y_pred)
    f1 = f1_score(y_test, y_pred)
    report = classification_report(y_test, y_pred)
    auc = roc_auc_score(y_test, y_pred)
    precision = precision_score(y_test, y_pred)
    recall = recall_score(y_test, y_pred)
    
    print("Report on test set:")
    print(f"\tAccuracy: {accuracy:.4f}")
    print(f"\tF1-score: {f1:.4f}")
    print(f"\tAUC: {auc:.4f}")
    print(f"\tPrecision: {precision:.4f}")
    print(f"\tRecall: {recall:.4f}")
    print(report)

    dict_results = {
        "accuracy":accuracy,
        "f1":f1,
        "auc":auc,
        "precision":precision,
        "recall":recall  
    }

    return dict_results
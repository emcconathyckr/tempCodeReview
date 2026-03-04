# Imports
from snowflake.snowpark import functions as F
from snowflake.snowpark.window import Window as W
from snowflake.ml.registry import Registry
from snowflake.ml.model import model_signature
from snowflake.snowpark import DataFrame as SnowparkDataFrame
from snowflake.snowpark import Session
from datetime import datetime, timedelta
from typing import Dict, Tuple

import numpy as np
import pandas as pd

from sklearn.model_selection import train_test_split, GridSearchCV, StratifiedKFold
from sklearn.metrics import classification_report, accuracy_score, roc_auc_score
from sklearn.metrics import precision_score, recall_score, f1_score
from xgboost import XGBClassifier


def train_model(pdf: pd.DataFrame,
                tuning: bool,
                target: str = "DORMANT",) -> Dict:
    """
    Trains and evaluates the predictive model using the provided DataFrame.

    This function splits the input DataFrame into training and testing datasets, 
    optionally tunes hyperparameters if specified, fits the model on the training data, 
    and returns the training results.

    Parameters:
    ----------
    pdf : pd.DataFrame
        The DataFrame containing the data to be used for training the model.
    tuning : bool
        A flag indicating whether to perform hyperparameter tuning. If True, 
        hyperparameters will be optimized; otherwise, default parameters will be used.
    target: str
        The name of the target column. Default is "DORMANT".

    Returns:
    -------
    Dict
        A dictionary containing the training and testing datasets, the fitted model, 
        and the parameters used for training.
    """

    X_train, X_test, y_train, y_test = create_train_test_data(pdf, target)

    if tuning:
        params = tune_hyperparameters(X_train, y_train)
    else:
        params = {'n_estimators': 200,
                  'max_depth': 5,
                  'learning_rate': 0.05,
                  'subsample': 0.8,
                  'colsample_bytree': 0.7,
                  'reg_lambda': 10,
                  }

    model = fit_model(X_train, y_train, params=params)

    results = {
        "X_train": X_train,
        "X_test": X_test,
        "y_train": y_train,
        "y_test": y_test,
        "model": model,
        "params": params
    }

    return results


def evaluate_model(model,
                   X_test: pd.DataFrame,
                   y_test: pd.Series,
                   cutoff: float = 0.5) -> Dict:
    """
    This function generates predictions from the provided model on the test data, 
    and calculates evaluation metrics based on the true labels.

    Parameters:
    ----------
    model : Any
        The trained model to be evaluated.
    X_test : pd.DataFrame
        The DataFrame containing the features of the test dataset.
    y_test : pd.Series
        The Series containing the true labels for the test dataset.
    cutoff : float, optional
        The threshold for classifying predictions. Default is 0.5.

    Returns:
    -------
    Dict
        A dictionary containing the evaluation metrics of the model.
    """

    y_pred = generate_prediction(model, X_test, cutoff)
    model_metrics = calculate_metrics(y_test, y_pred)

    return model_metrics


def create_train_test_data(pdf: pd.DataFrame,
                           target: str,
                           test_size: float = 0.2,
                           random_state: int = 42) -> Tuple:
    """
    Creates train and test datasets from the input Pandas DataFrame.

    Parameters:
    ----------
    pdf : pd.DataFrame
        The Pandas DataFrame containing the data to be split into train and test sets.
    TARGET: str
        The name of the target column.
    test_size : float, optional
        The proportion of the dataset to include in the test split. Default is 0.2.
    random_state : int, optional
        Controls the shuffling applied to the data before applying the split.
        Default is 42 for reproducibility. 

    Returns:
    -------
    Tuple
        A tuple containing four elements: 
        - X_train: Features for the training set.
        - X_test: Features for the testing set.
        - y_train: Target values for the training set.
        - y_test: Target values for the testing set.
    """

    X = pdf.copy().drop(columns=[target, "PUNCHH_USER_ID"])
    y = pdf[target]

    # Split data into train and test
    X_train, X_test, y_train, y_test = train_test_split(
        X, y, test_size=test_size, random_state=random_state, stratify=y
    )

    return X_train, X_test, y_train, y_test


def tune_hyperparameters(X_train: pd.DataFrame,
                         y_train: pd.Series,
                         random_state: int = 42,
                         cv: int = 3) -> Dict:
    """
    Tunes hyperparameters for an XGBoost classifier using grid search and cross-
    validation to find the best combination of parameters based on the training data.

    Parameters:
    ----------
    X_train : pd.DataFrame
        The features of the training dataset.
    y_train : pd.Series
        The target values of the training dataset.
    random_state : int, optional
        Controls the randomness of the estimator. Default is 42 for reproducibility.
    cv : int, optional
        The number of cross-validation folds to use in the grid search. Default is 3.

    Returns:
    -------
    Dict
        A dictionary containing the best hyperparameters found during the cross-validation.
    """

    # Create an XGBoost classifier
    model = XGBClassifier(use_label_encoder=False,
                          eval_metric='mlogloss',
                          random_state=random_state)

    # Define the parameter grid
    param_grid = {
        'n_estimators': [100, 200],
        'max_depth': [3, 5, 7],
        'learning_rate': [0.05, 0.1],
        'subsample': [0.8, 1.0],
        'colsample_bytree': [0.5, 0.7],
        'reg_lambda': [5, 10]
    }

    # Set up the grid search
    grid_search = GridSearchCV(estimator=model,
                               param_grid=param_grid,
                               scoring='accuracy',
                               cv=cv,
                               verbose=0,
                               n_jobs=-1)

    # Fit the grid search to the data
    grid_search.fit(X_train, y_train)
    best_params = grid_search.best_params_
    print("Best parameters found: ", best_params)

    return best_params


def fit_model(X_train: pd.DataFrame,
              y_train: pd.Series,
              params: Dict = {},
              random_state: int = 42) -> XGBClassifier:
    """
    Fits an XGBoost classifier on the provided training dataset.

    Parameters:
    ----------
    X_train : pd.DataFrame
        The features of the training dataset.
    y_train : pd.Series
        The target values of the training dataset.
    params : Dict, optional
        A dictionary of hyperparameters to initialize the XGBoost classifier. 
        Default is an empty dictionary.
    random_state : int, optional
        Controls the randomness of the estimator. Default is 42 for reproducibility.

    Returns:
    -------
    XGBClassifier
        The fitted XGBoost classifier model.
    """

    model = XGBClassifier(**params,
                          objective='binary:logistic',
                          eval_metric='logloss',
                          random_state=random_state
                          )
    model.fit(X_train, y_train)

    return model


def generate_prediction(model,
                        df: pd.DataFrame,
                        cutoff: float) -> pd.Series:
    """
    This function computes the predicted probabilities for the positive class 
    using the fitted model and applies a cutoff to classify the predictions.

    Parameters:
    ----------
    model : Any
        The fitted model used to generate predictions. It should have a 
        `predict_proba` method.
    df : pd.DataFrame
        The DataFrame containing the features for which predictions are to be made.
    cutoff : float
        The threshold for classifying predictions. Values greater than or equal 
        to the cutoff are classified as 1 (positive class), and values below 
        are classified as 0 (negative class).

    Returns:
    -------
    pd.Series
        A Pandas Series containing the predicted class labels (0 or 1) for the input data.
    """

    y_pred_proba = model.predict_proba(df)[:, 1]
    y_pred = (y_pred_proba >= cutoff).astype(int)

    return y_pred


def calculate_metrics(y_test: pd.Series,
                      y_pred: pd.Series) -> Dict:
    """
    Evaluates the model's performance by calculating several metrics, 
    including Accuracy, F1 Score, AUC, Precision, Recall, and a classification report, 
    based on the true and predicted values for the target.

    Parameters:
    ----------
    y_test : pd.Series
        The true labels for the test dataset.
    y_pred : pd.Series
        The predicted labels generated by the model.

    Returns:
    -------
    Dict
        A dictionary containing the calculated metrics:
        - accuracy: The accuracy of the model.
        - f1: The F1 score of the model.
        - auc: The area under the ROC curve.
        - precision: The precision of the model.
        - recall: The recall of the model.
    """

    accuracy = accuracy_score(y_test, y_pred)
    f1 = f1_score(y_test, y_pred)
    report = classification_report(y_test, y_pred)
    auc = roc_auc_score(y_test, y_pred)
    precision = precision_score(y_test, y_pred)
    recall = recall_score(y_test, y_pred)

    print(f"Accuracy: {accuracy:.4f}")
    print(f"F1-score: {f1:.4f}")
    print(f"AUC: {auc:.4f}")
    print(f"Precision: {precision:.4f}")
    print(f"Recall: {recall:.4f}")
    print(report)

    dict_results = {
        "accuracy": accuracy,
        "f1": f1,
        "auc": auc,
        "precision": precision,
        "recall": recall
    }

    return dict_results


def register_model(session: Session,
                   model,
                   sample_df: pd.DataFrame,
                   BRAND: str,
                   DATABASE: str,
                   SCHEMA: str,
                   TEST_WINDOW: int) -> bool:
    """
    Registers a trained model in a specified database and schema.

    This function logs a trained model to a model registry, inferring the model's 
    signature from a sample input DataFrame and storing it along with the model's 
    metadata.

    Parameters:
    ----------
    session : Session
        The Snowflake session object used to connect to the model registry.
    model : Any
        The trained model to be registered. It should have a `predict_proba` method.
    sample_df : pd.DataFrame
        A DataFrame containing sample input data for the model.
    BRAND : str
        The brand name associated with the model, used to determine the model name.
    DATABASE : str
        The name of the database where the model will be registered.
    SCHEMA : str
        The name of the schema within the database for model registration.
    TEST_WINDOW : int
        The time window (in days) for which the model predicts customer dormancy risk.

    Returns:
    -------
    bool
        True if the model was registered successfully, False otherwise.
    """

    try:
        y_sample = model.predict_proba(sample_df)[:, 1]

        # Validate brand name
        if BRAND not in ["Carl's Jr.", "Hardee's"]:
            raise ValueError(f"{BRAND} not a supported brand.")

        if BRAND == "Carl's Jr.":
            brand_name = "CARLSJR"
        else:
            brand_name = "HARDEES"

        # Create/open a registry in a schema
        reg = Registry(session=session,
                       database_name=DATABASE,
                       schema_name=SCHEMA)

        # Infer and store the model signature
        sig = model_signature.infer_signature(sample_df,
                                              output_data=y_sample)

        # Log the model
        mv = reg.log_model(
            model=model,
            model_name=f"RETENTION_RADAR_{brand_name}",
            sample_input_data=sample_df,
            signatures={"predict": sig},
            conda_dependencies=["xgboost==2.1.4"],
            comment=f"Predicts the risk of customers becoming dormant in the next {TEST_WINDOW} days for {BRAND}."
        )

        return True

    except Exception as e:
        print(f"Error registering model: {e}")
        return False

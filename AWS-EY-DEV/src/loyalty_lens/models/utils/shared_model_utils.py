import pandas as pd
import numpy as np
import xgboost as xgb

import shared_config_utils as cu


def train_xgboost_model(
    dtrain: xgb.DMatrix,
    dtest: xgb.DMatrix,
    num_boost_round: int = 4000,
    early_stopping_rounds: int = 100,
    verbose_eval: bool = False,
    params: dict = None
) -> xgb.Booster:
    """
    Train an XGBoost model with specified parameters.

    Parameters
    ----------
    dtrain : xgb.DMatrix
        Training data.
    dtest : xgb.DMatrix
        Validation data.
    num_boost_round : int, optional
        Number of boosting rounds (default is 4000).
    early_stopping_rounds : int, optional
        Number of rounds for early stopping (default is 100).
    verbose_eval : bool, optional
        If True, prints evaluation results during training (default is False).
    params: dict, optional
        Parameters for XGBoost training (default is None, which uses default params from config utils).

    Returns
    -------
    xgb.Booster
        Trained XGBoost model.
    """
    if params is None:
        params = cu.get_xgboost_model_params()

    trained_model = xgb.train(
        params,
        dtrain,
        num_boost_round=num_boost_round,
        evals=[(dtrain, "train"), (dtest, "valid")],
        early_stopping_rounds=early_stopping_rounds,
        verbose_eval=verbose_eval
    )

    return trained_model


def log_model_to_registry(
    model,
    registry,
    model_name: str,
    sample_input: dict,
    signature: dict,
    version_name: str | None = None,
    comment: str = "",
    conda_dependencies: list[str] = ["xgboost==2.1.4"]
) -> bool:
    """
    Log a trained model to a registry.

    Parameters
    ----------
    model : Any
        The trained model to log.
    registry : Any
        The registry to log the model to.
    model_name : str
        Name of the model.
    sample_input : dict
        Sample input data for the model.
    signature : dict
        Signature for the model's predict function.
    version_name : str or None, optional
        Version name for the model (default is None).
    comment : str, optional
        Comment for the model log (default is "").
    conda_dependencies : list[str], optional
        List of conda dependencies (default is ["xgboost==2.1.4"]).

    Returns
    -------
    bool
        True if logging was successful, False otherwise.
    """
    try:
        if version_name:
            mv = registry.log_model(
                model,
                model_name=model_name,
                version_name=version_name,
                sample_input_data=sample_input,
                signatures={"predict": signature},
                comment=comment,
                conda_dependencies=conda_dependencies
            )
        else:
            mv = registry.log_model(
                model,
                model_name=model_name,
                sample_input_data=sample_input,
                signatures={"predict": signature},
                comment=comment,
                conda_dependencies=conda_dependencies
            )

        return True
    except Exception as e:
        print(f"\n=== ERROR OCCURRED ===")
        print(f"Error message: {e}")
        print(f"Error type: {type(e)}")
        import traceback
        print("\nFull traceback:")
        traceback.print_exc()
        return False


def select_by_cumulative_impact(
    shap_vals: np.ndarray,
    feature_names: np.ndarray,
    threshold: float = 0.60,
    min_features: int = 1,
    max_features: int | None = None,
    agg: str = "mean_abs"
) -> tuple[list[str], pd.DataFrame]:
    """
    Pick the smallest prefix of features whose cumulative impact >= threshold.

    Parameters
    ----------
    shap_vals : np.ndarray
        SHAP values array of shape (n_samples, n_features) for one stage.
    feature_names : np.ndarray
        Array of feature names.
    threshold : float, optional
        Cumulative impact threshold (default is 0.60).
    min_features : int, optional
        Minimum number of features to select (default is 1).
    max_features : int or None, optional
        Maximum number of features to select (default is None).
    agg : str, optional
        Aggregation method for SHAP values ('mean_abs' or 'median_abs', default is 'mean_abs').

    Returns
    -------
    tuple[list[str], pd.DataFrame]
        Selected feature names and a DataFrame with detailed impact information.
    """
    feature_names = np.array(feature_names)

    if agg == "mean_abs":
        imp = np.nanmean(np.abs(shap_vals), axis=0)
    elif agg == "median_abs":
        imp = np.nanmedian(np.abs(shap_vals), axis=0)
    else:
        raise ValueError("agg must be 'mean_abs' or 'median_abs'")

    # Handle degenerate case
    total = np.nansum(imp)
    order = np.argsort(-imp)  # descending
    imp_sorted = imp[order]
    names_sorted = feature_names[order]

    if not np.isfinite(total) or total <= 0:
        k = max(min_features, 1)
        if max_features is not None:
            k = min(k, max_features)
        details = pd.DataFrame({
            "feature": names_sorted,
            "impact": imp_sorted,
            "impact_pct": np.zeros_like(imp_sorted),
            "cum_impact_pct": np.zeros_like(imp_sorted),
        })
        return names_sorted[:k].tolist(), details

    cum = np.cumsum(imp_sorted) / total
    k = np.searchsorted(cum, threshold, side="left") + 1
    k = max(k, min_features)
    if max_features is not None:
        k = min(k, max_features)

    details = pd.DataFrame({
        "feature": names_sorted,
        "impact": imp_sorted,
        "impact_pct": imp_sorted / total,
        "cum_impact_pct": cum,
    })

    return names_sorted[:k].tolist(), details

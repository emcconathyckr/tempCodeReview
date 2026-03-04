import pandas as pd
import numpy as np
import xgboost as xgb
import shap
from sklearn.model_selection import StratifiedShuffleSplit


def create_xgboost_training_split(
    x: pd.DataFrame,
    y: pd.Series
) -> tuple[pd.DataFrame, pd.DataFrame, pd.Series, pd.Series]:
    """
    Create a stratified training and testing split.

    Parameters
    ----------
    x : pd.DataFrame
        Features DataFrame.
    y : pd.Series
        Target variable.

    Returns
    -------
    tuple[pd.DataFrame, pd.DataFrame, pd.Series, pd.Series]
        Training and testing splits for features and target variable.
    """
    # Stratified split by tiers
    bins = [-0.1, 0.5, 1.5, 5.5, 12.5, float("inf")]
    labels = ["0", "1", "2-5", "6-12", "13+"]
    y_bins = pd.cut(y, bins=bins, labels=labels, right=True)

    sss = StratifiedShuffleSplit(n_splits=1, test_size=0.2, random_state=42)
    train_idx, test_idx = next(sss.split(x, y_bins))

    X_train, X_test = x.iloc[train_idx], x.iloc[test_idx]
    y_train, y_test = y.iloc[train_idx], y.iloc[test_idx]

    return X_train, X_test, y_train, y_test


def construct_sample_training_weight(
    X_train: pd.DataFrame,
    y_train: pd.Series,
    cutoff: int
) -> np.ndarray:
    """
    Construct sample weights for training based on order tiers.

    Parameters
    ----------
    X_train : pd.DataFrame
        Training features DataFrame.
    y_train : pd.Series
        Training target variable.
    cutoff : int
        Cutoff for day counts.

    Returns
    -------
    np.ndarray
        Array of sample weights for training.
    """
    ord90_tr = X_train[f"ORDERS_{cutoff}D"].astype(int).to_numpy()
    tiers_tr = np.array([loyalty_tier_for_weights(o90, yv)
                        for o90, yv in zip(ord90_tr, y_train)], dtype=object)

    vals, counts = np.unique(tiers_tr, return_counts=True)
    freq = {v: c/len(tiers_tr) for v, c in zip(vals, counts)}

    alpha = .5  # 1.0 = full inverse-frequency, 0.5 = gentler (sqrt-inverse)
    invw = {v: (1.0 / max(1e-9, p))**alpha for v, p in freq.items()}
    w_base = np.array([invw[t] for t in tiers_tr], dtype=float)
    w_base /= w_base.mean()  # normalize to mean 1

    # Light extra emphasis on upper tiers
    boost = np.where(y_train.values >= 13, 3, np.where(
        y_train.values >= 6, 2, np.where(y_train.values >= 2, 1.3, 1)))
    sample_weight_tr = (w_base * boost).astype(float)

    return sample_weight_tr


def loyalty_tier_for_weights(
    o90: int,
    o365: int,
    pl_lower: int = 2,
    pl_upper: int = 5,
    l_lower: int = 6,
    l_upper: int = 12,
    sl_lower: int = 13
) -> str:
    """
    Determine loyalty tier based on order counts.

    Parameters
    ----------
    o90 : int
        Number of orders in the last 90 days.
    o365 : int
        Number of orders in the last 365 days.
    pl_lower : int, optional
        Lower bound for "PL" tier (default is 2).
    pl_upper : int, optional
        Upper bound for "PL" tier (default is 5).
    l_lower : int, optional
        Lower bound for "L" tier (default is 6).
    l_upper : int, optional
        Upper bound for "L" tier (default is 12).
    sl_lower : int, optional
        Lower bound for "SL" tier (default is 13).

    Returns
    -------
    str
        The loyalty tier as a string.
    """
    o365 = int(o365)
    if (int(o90) >= 1) and (o365 == 0):
        return "dormant"
    if (o365 == 1):
        return "one-and-dones"
    if pl_lower <= o365 <= pl_upper:
        return "PL"
    if l_lower <= o365 <= l_upper:
        return "L"
    if o365 >= sl_lower:
        return "SL"
    return "other"


def get_final_xgboost_features(
    trained_model: xgb.Booster,
    X_train: pd.DataFrame,
    X_test: pd.DataFrame,
    IMPACT_THRESHOLD: float = 0.90,  # Set to 0.50 for literal "majority"
    MIN_FEATS: int = 1,
    MAX_FEATS: int | None = None,
    start_idx: int = 0,
) -> tuple[pd.DataFrame, dict]:
    """
    Get final features based on SHAP values from a trained model.

    Parameters
    ----------
    trained_model : xgb.Booster
        Trained XGBoost model.
    X_train : pd.DataFrame
        Training data features.
    X_test : pd.DataFrame
        Test data features.
    IMPACT_THRESHOLD : float, optional
        Threshold for feature impact (default is 0.90).
    MIN_FEATS : int, optional
        Minimum number of features to select (default is 1).
    MAX_FEATS : int or None, optional
        Maximum number of features to select (default is None).
    start_idx : int, optional
        Starting index for stages (default is 0).

    Returns
    -------
    tuple[pd.DataFrame, dict]
        DataFrame of feature importances and dictionary of top features for each stage.
    """
    explainer = shap.TreeExplainer(trained_model)
    shap_values = explainer.shap_values(X_test)
    feature_importance = np.abs(shap_values).mean(axis=0)

    # Construct dataframe of feature importances
    feature_importance_df = pd.DataFrame({
        "feature": X_test.columns,
        "mean_abs_shap": feature_importance
    }).sort_values("mean_abs_shap", ascending=False)

    shap_values_list = []
    shap_values_list.append(shap_values)

    stage_top_features = {}
    stage_details = {}

    for i, shap_vals in enumerate(shap_values_list, start=start_idx):
        sel, det = select_by_cumulative_impact(
            shap_vals=shap_vals,
            feature_names=X_train.columns,
            threshold=IMPACT_THRESHOLD,
            min_features=MIN_FEATS,
            max_features=MAX_FEATS,
            agg="mean_abs"
        )
        stage_top_features[i] = sel
        stage_details[i] = det

    return feature_importance_df, stage_top_features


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

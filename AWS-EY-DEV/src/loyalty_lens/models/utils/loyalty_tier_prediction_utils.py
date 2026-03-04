import pandas as pd
import numpy as np
import xgboost as xgb

from sklearn.model_selection import StratifiedShuffleSplit
from typing import Tuple, Union, Optional


def stage_preds_calibrated(models: list, calibrators: list, X_frame: pd.DataFrame, top_features=None) -> list[np.ndarray]:
    """
    Get calibrated predictions for each stage.

    Parameters
    ----------
    models : list
        List of trained XGBoost models.
    calibrators : list
        List of IsotonicRegression calibrators aligned with models.
    X_frame : pd.DataFrame
        DataFrame of input features.

    Returns
    -------
    list[np.ndarray]
        List of calibrated predictions for each model.
    """
    ps = []
    if top_features:
        for i, (bst, iso) in enumerate(zip(models, calibrators), start=1):
            cols = top_features[i]  # NOTE: i is 1-based in your dict
            dX = xgb.DMatrix(X_frame[cols])
            p_raw = bst.predict(dX, iteration_range=(
                0, bst.best_iteration + 1))
            p_cal = iso.transform(p_raw)
            ps.append(p_cal)
        return ps
    else:
        dX = xgb.DMatrix(X_frame)
        for bst, iso in zip(models, calibrators):
            p = bst.predict(dX, iteration_range=(0, bst.best_iteration + 1))
            ps.append(iso.transform(p))
        return ps  # list of 4 arrays (n,)


def cumulative_to_class_probs(p_list: list[np.ndarray]) -> np.ndarray:
    """
    Convert cumulative probabilities to class probabilities.

    Parameters
    ----------
    p_list : list[np.ndarray]
        List of cumulative probabilities for each stage.

    Returns
    -------
    np.ndarray
        Array of class probabilities.
    """
    P = np.vstack(p_list).T  # shape (n,4), each column = P(y >= k)
    # enforce non-increasing across stages
    P = np.minimum.accumulate(P, axis=1)
    p1, p2, p3, p4 = (P[:, 0], P[:, 1], P[:, 2], P[:, 3])
    p0c = 1.0 - p1
    p1c = p1 - p2
    p2c = p2 - p3
    p3c = p3 - p4
    p4c = p4
    probs = np.vstack([p0c, p1c, p2c, p3c, p4c]).T
    probs = np.clip(probs, 0, 1)
    probs /= probs.sum(axis=1, keepdims=True)
    return probs


def cumulative_to_class_probs_soft(p_list: list[np.ndarray], margin: float = 0.98, eps: float = 1e-8) -> np.ndarray:
    """
    Softly convert cumulative probabilities to class probabilities.

    Parameters
    ----------
    p_list : list[np.ndarray]
        List of cumulative probabilities for each stage.
    margin : float, optional
        Softens the monotonic clamp (default is 0.98).
    eps : float, optional
        Small value to avoid division by zero (default is 1e-8).

    Returns
    -------
    np.ndarray
        Array of class probabilities.
    """
    # stack and clip to (eps, 1-eps)
    P = np.clip(np.vstack(p_list).T, eps, 1.0 - eps)  # (n,4)

    # soft monotonicity: ensure non-increasing without crushing uppers
    for j in range(1, P.shape[1]):
        P[:, j] = np.minimum(P[:, j-1] * margin, P[:, j])
    # enforce final non-increasing (numerical safety)
    P = np.minimum.accumulate(P, axis=1)

    p1, p2, p3, p4 = P.T  # each shape (n,)

    # proper gaps -> class probabilities
    c0 = 1.0 - p1
    c1 = p1 - p2
    c2 = p2 - p3
    c3 = p3 - p4
    c4 = p4

    probs = np.column_stack([c0, c1, c2, c3, c4])
    # numeric tidy-up
    probs = np.maximum(probs, 0.0)
    row_sum = probs.sum(axis=1, keepdims=True)
    probs = probs / np.maximum(row_sum, eps)
    return probs


def predict_with_utility(probs: np.ndarray, utility: np.ndarray | None = None) -> np.ndarray:
    """
    Predict classes based on utility values.

    Parameters
    ----------
    probs : np.ndarray
        Array of class probabilities of shape (n, 5).
    utility : np.ndarray or None, optional
        Utility values of shape (5,) or (5, 5). If None, defaults to identity argmax.

    Returns
    -------
    np.ndarray
        Predicted class indices.
    """
    if utility is None:
        return probs.argmax(axis=1)
    U = np.asarray(utility)
    if U.ndim == 1:
        return (probs * U.reshape(1, -1)).argmax(axis=1)
    elif U.ndim == 2:
        # here we just choose the pred that maximizes expected utility per row
        return (probs @ U.T).argmax(axis=1)
    else:
        raise ValueError("utility must be 1D or 2D")


def per_stage_params(stage: int, y_binary: np.ndarray) -> dict:
    """
    Calculate parameters for each stage based on binary outcomes.

    Parameters
    ----------
    stage : int
        Current stage index.
    y_binary : np.ndarray
        Binary outcome array.

    Returns
    -------
    dict
        Updated parameters for the stage.
    """
    pos = float((y_binary == 1).sum())
    neg = float((y_binary == 0).sum())
    spw = max(1.0, neg / max(1.0, pos))
    p = get_base_stage_params()
    p.update(get_base_stage_override().get(stage, {}))
    p["scale_pos_weight"] = spw * 2
    return p


def get_base_stage_params() -> dict:
    return dict(
        objective="binary:logistic",
        eval_metric=["auc", "logloss", "rmse"],
        tree_method="gpu_hist",   # <- ensure GPU
        grow_policy="lossguide",
        subsample=0.7,
        colsample_bytree=0.9,
        random_state=42,
        eta=0.01,
        max_depth=6,
        min_child_weight=8,
        gamma=0.5,
        reg_lambda=1.0,
        reg_alpha=0.5,
        max_bin=256,
    )


def get_base_stage_override() -> dict:
    return {
        1: {'objective': 'binary:logistic', 'eval_metric': ['auc', 'logloss'], 'tree_method': 'gpu_hist', 'random_state': 8176, 'scale_pos_weight': 1.7872199920963414, 'eta': 0.03, 'max_depth': 4, 'min_child_weight': 10, 'subsample': 0.599254188584851, 'colsample_bytree': 0.6050214965968582, 'lambda': 5.0, 'alpha': 1.0, 'gamma': 1.0, 'max_delta_step': 1, 'max_bin': 256, 'grow_policy': 'lossguide'},
        2: {'objective': 'binary:logistic', 'eval_metric': ['auc', 'logloss'], 'tree_method': 'gpu_hist', 'random_state': 4042, 'scale_pos_weight': 5.471489454176678, 'eta': 0.03, 'max_depth': 7, 'min_child_weight': 10, 'subsample': 0.6575506973533847, 'colsample_bytree': 0.9036067313966178, 'lambda': 1.0, 'alpha': 0.6, 'gamma': 0.0, 'max_delta_step': 0, 'max_bin': 384, 'grow_policy': 'lossguide'},
        3: {'objective': 'binary:logistic', 'eval_metric': ['auc', 'logloss'], 'tree_method': 'gpu_hist', 'random_state': 4333, 'scale_pos_weight': 14.741424879595913, 'eta': 0.02, 'max_depth': 7, 'min_child_weight': 10, 'subsample': 0.6221564280206934, 'colsample_bytree': 0.6288033396036683, 'lambda': 3.0, 'alpha': 0.6, 'gamma': 0.0, 'max_delta_step': 2, 'max_bin': 384, 'grow_policy': 'lossguide'},
        4: {'objective': 'binary:logistic', 'eval_metric': ['auc', 'logloss'], 'tree_method': 'gpu_hist', 'random_state': 8439, 'scale_pos_weight': 39.933715158457424, 'eta': 0.01, 'max_depth': 5, 'min_child_weight': 8, 'subsample': 0.8025003870818084, 'colsample_bytree': 0.7486350723903136, 'lambda': 1.0, 'alpha': 0.0, 'gamma': 1.0, 'max_delta_step': 1, 'max_bin': 256, 'grow_policy': 'lossguide'},
    }


def cumulative_targets(y: np.ndarray, stages: np.ndarray = [1, 2, 3, 4]) -> list[np.ndarray]:
    """
    Generate binary targets for multiple stages.

    Parameters
    ----------
    y : np.ndarray
        Array of target values.
    stages : np.ndarray
        Array of stage thresholds.

    Returns
    -------
    list[np.ndarray]
        List of binary arrays for each stage.
    """
    return [(y >= s).astype(int) for s in stages]



def get_stratified_split(
    x: pd.DataFrame,
    y: Union[pd.Series, pd.DataFrame],
    test_size: Union[float, int],
    random_state: Optional[int] = 42
) -> Tuple[pd.DataFrame, pd.DataFrame, pd.Series, pd.Series]:
    """
    Perform a stratified train/test split on labeled data, preserving class
    proportions in both splits.

    Parameters
    ----------
    x : pandas.DataFrame
        Feature matrix with samples as rows and features as columns.
        Must support integer-location based indexing via ``.iloc``.
    y : pandas.Series or pandas.DataFrame
        Target labels used for stratification. If a DataFrame is provided,
        it should contain a single column representing the labels. Must
        support integer-location based indexing via ``.iloc``.
    test_size : float or int
        If float, should be between 0.0 and 1.0 and represents the proportion
        of the dataset to include in the test split. If int, represents the
        absolute number of test samples.
    random_state : int, optional
        Controls the randomness of the split for reproducibility. Defaults to 42.

    Returns
    -------
    x_tr : pandas.DataFrame
        Training subset of the features.
    x_te : pandas.DataFrame
        Test subset of the features.
    y_tr : pandas.Series
        Training subset of the labels.
    y_te : pandas.Series
        Test subset of the labels.

    Notes
    -----
    This function uses ``sklearn.model_selection.StratifiedShuffleSplit`` to ensure
    that the class distribution in ``y`` is approximately preserved in both the
    training and test sets. It performs a single split (``n_splits=1``).

    Raises
    ------
    ValueError
        If ``test_size`` is not a valid proportion or count, or if stratification
        is not possible (e.g., a class has fewer members than the number required
        for the split).

    Examples
    --------
    >>> import pandas as pd
    >>> from sklearn.datasets import load_iris
    >>> data = load_iris(as_frame=True)
    >>> X, y = data.data, data.target
    >>> x_tr, x_te, y_tr, y_te = get_stratified_split(X, y, test_size=0.2, random_state=123)

    See Also
    --------
    sklearn.model_selection.StratifiedShuffleSplit
        The underlying splitter used by this function.
    """
    sss = StratifiedShuffleSplit(
        n_splits=1,
        test_size=test_size,
        random_state=random_state
    )
    tr_idx, te_idx = next(sss.split(x, y if isinstance(y, pd.Series) else y.squeeze()))

    x_tr, x_te = x.iloc[tr_idx], x.iloc[te_idx]

    # Ensure y outputs are Series for consistent downstream behavior
    if isinstance(y, pd.DataFrame):
        y_series = y.squeeze()
    else:
        y_series = y

    y_tr, y_te = y_series.iloc[tr_idx], y_series.iloc[te_idx]

    return x_tr, x_te, y_tr, y_te

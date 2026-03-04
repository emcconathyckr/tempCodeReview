from snowflake.snowpark import functions as F
from snowflake.snowpark.window import Window as W
from snowflake.snowpark import DataFrame

import math


def safe_share(cnt_col: str, cutoff: int) -> F.Column:
    """
    Calculate the safe share of a count column over a cutoff.

    Parameters
    ----------
    cnt_col : str
        The name of the count column to be used in the calculation.
    cutoff : int
        The cutoff value for the calculation.

    Returns
    -------
    F.Column
        A column representing the safe share.
    """
    return F.when(F.col(f"ORDERS_{cutoff}D_CHAN_TMP") > 0,
                  F.col(cnt_col).cast("double") /
                  F.col(f"ORDERS_{cutoff}D_CHAN_TMP")
                  ).otherwise(F.lit(0.0))


def plnp(cnt_col: str, cutoff: int) -> F.Column:
    """
    Calculate the natural logarithm of a normalized count column.

    Parameters
    ----------
    cnt_col : str
        The name of the count column to be normalized.
    cutoff : int
        The cutoff value for the calculation.

    Returns
    -------
    F.Column
        A column representing the logarithmic normalization.
    """
    p = F.when(F.col(cnt_col) > 0,
               F.col(cnt_col).cast("double") /
               F.col(f"ORDERS_{cutoff}D_CHAN_TMP")
               ).otherwise(F.lit(0.0))
    return F.when(p > 0, p * F.ln(p)).otherwise(F.lit(0.0))


def filter_to_training_window_days(
    df: DataFrame,
    first_orders_df: DataFrame,
    training_time: int,
    user_col: str = "PUNCHH_USER_ID",
    cal_key_col: str = "CALENDAR_KEY"
) -> DataFrame:
    """
    Filter the DataFrame to include only the training window days.

    Parameters
    ----------
    df : DataFrame
        The main DataFrame to filter.
    first_orders_df : DataFrame
        DataFrame containing the first orders for users.
    training_time : int
        The number of days to include in the training window.
    user_col : str, optional
        The column name for user identification (default is "PUNCHH_USER_ID").
    cal_key_col : str, optional
        The column name for calendar key (default is "CALENDAR_KEY").

    Returns
    -------
    DataFrame
        A filtered DataFrame containing only the relevant training window days.
    """
    # Compute window end = FIRST_ORDER_DATE + FULL_TIME days
    first_with_end = first_orders_df.with_column(
        "WINDOW_END",
        F.dateadd("day", F.lit(training_time), F.col("FIRST_ORDER_DATE"))
    )

    # Join to keep only users in first_orders_df; convert CALENDAR_KEY (YYYYMMDD int) -> DATE
    joined = (
        df.join(first_with_end, user_col, "left")
          .with_column(
              "CALENDAR_DATE",
              F.to_date(F.col(cal_key_col).cast("string"), F.lit("YYYYMMDD"))
        )
    )

    # Filter to inclusive window [FIRST_ORDER_DATE, WINDOW_END]
    filtered = joined.filter(
        (F.col("CALENDAR_DATE") >= F.col("FIRST_ORDER_DATE")) &
        (F.col("CALENDAR_DATE") <= F.col("WINDOW_END"))
    )

    # Optional cleanup
    return filtered.drop("CALENDAR_DATE", "WINDOW_END")


def calc_spend_features(
    orders_labeled_df: DataFrame,
    cutoff: int,
    full_time: int
) -> DataFrame:
    """
    Calculate spending features based on labeled orders.

    Parameters
    ----------
    orders_labeled_df : DataFrame
        DataFrame containing labeled orders.
    cutoff : int
        The cutoff value for calculating features.
    full_time : int
        The full time period for future spending calculations.

    Returns
    -------
    DataFrame
        A DataFrame containing calculated spending features.
    """
    df = (
        orders_labeled_df
        .group_by("PUNCHH_USER_ID")
        .agg(
            # Features (0..90 days)
            F.sum(F.when(F.col("DAYS_SINCE_FIRST") <= cutoff, F.col(
                "ORDER_TOTAL")).otherwise(0)).alias(f"SPEND_{cutoff}D"),
            F.sum(F.when(F.col("DAYS_SINCE_FIRST") <= cutoff, F.lit(
                1)).otherwise(0)).alias(f"ORDERS_{cutoff}D"),
            F.avg(F.when(F.col("DAYS_SINCE_FIRST") <= cutoff, F.col(
                "ORDER_TOTAL"))).alias(f"AVG_TICKET_{cutoff}D"),

            F.sum(F.when(F.col("DAYS_SINCE_FIRST") <= cutoff, F.col(
                "REDEMPTION_AMOUNT")).otherwise(0)).alias(f"REDEMPTION_{cutoff}D"),
            F.sum(F.when(F.col("DAYS_SINCE_FIRST") <= cutoff, F.col(
                "REDEMPTION_COUNT")).otherwise(0)).alias(f"REDEMPTION_COUNT_{cutoff}D"),
            F.avg(F.when(F.col("DAYS_SINCE_FIRST") <= cutoff, F.col(
                "REDEMPTION_AMOUNT"))).alias(f"AVG_REDEMPTION_{cutoff}D"),

            # Target: spend in the next 365 days after day 90 (i.e., days 91..455)
            F.sum(
                F.when(
                    (F.col("DAYS_SINCE_FIRST") > cutoff) & (
                        F.col("DAYS_SINCE_FIRST") <= full_time),
                    F.col("ORDER_TOTAL")
                ).otherwise(0)
            ).alias("SPEND_FUTURE_365D"),
            F.sum(F.when(((F.col("DAYS_SINCE_FIRST") > cutoff) & (F.col(
                "DAYS_SINCE_FIRST") <= full_time)), F.lit(1)).otherwise(0)).alias("ORDERS_365D"),

            # Derived Ratios
            F.when(F.col(f"SPEND_{cutoff}D") > 0, F.col(f"REDEMPTION_{cutoff}D") / (F.col(f"SPEND_{cutoff}D") + F.col(
                f"REDEMPTION_{cutoff}D"))).otherwise(0).alias(f"SHARE_OF_SPEND_REDEEMED_{cutoff}D"),
            (F.col(f"ORDERS_{cutoff}D") / F.lit(cutoff)
             ).alias(f"ORDERS_PER_DAY_{cutoff}D")
        )
    )
    return df


def calc_offer_features(
    df: DataFrame,
    cutoff: int
) -> DataFrame:
    """
    Calculate offer-related features based on user transactions.

    Parameters
    ----------
    df : DataFrame
        DataFrame containing transaction data.
    cutoff : int
        The cutoff value for calculating features.

    Returns
    -------
    DataFrame
        A DataFrame containing calculated offer features.
    """
    # Count offers shown (not redeemed)
    offer_counts_df = (
        df
        .filter(~F.col("IS_REDEEMED"))
        .group_by("PUNCHH_USER_ID")
        .agg(F.count("CAMPAIGN_ID").alias("OFFERS_SHOWN"))
    )

    # Count offers redeemed
    redemption_counts_df = (
        df
        .filter(F.col("IS_REDEEMED"))
        .group_by("PUNCHH_USER_ID")
        .agg(F.count("CAMPAIGN_ID").alias(f"OFFER_ACCEPT_COUNT_{cutoff}D"))
    )

    # Outer join to preserve all users
    user_offer_df_training = (
        offer_counts_df.join(redemption_counts_df, ["PUNCHH_USER_ID"], "outer")
        # Fill missing counts with 0
        .fillna({"OFFERS_SHOWN": 0, f"OFFER_ACCEPT_COUNT_{cutoff}D": 0})
        # Compute ratio safely (avoid divide-by-zero)
        .with_column(
            f"OFFER_ACCEPT_RATIO_{cutoff}D",
            F.when(F.col("OFFERS_SHOWN") > 0, F.col(
                f"OFFER_ACCEPT_COUNT_{cutoff}D") / F.col("OFFERS_SHOWN"))
             .otherwise(0)
        )
    )

    return user_offer_df_training


def calc_daypart_features(
    df: DataFrame,
    cutoff: int
) -> DataFrame:
    """
    Calculate daypart-related features based on user transactions.

    Parameters
    ----------
    df : DataFrame
        DataFrame containing transaction data.
    cutoff : int
        The cutoff value for calculating features.

    Returns
    -------
    DataFrame
        A DataFrame containing calculated daypart features.
    """
    # Build daypart shares within the first days
    daypart_shares = (
        df
        .filter(F.col("DAYS_SINCE_FIRST") <= cutoff)
        .select(
            "PUNCHH_USER_ID",
            F.upper(F.col("DAYPART_LEVEL1")).alias("DAYPART_L1_NORM")
        )
        .group_by("PUNCHH_USER_ID")
        .agg(
            # total orders
            F.count(F.lit(1)).alias(f"ORDERS_{cutoff}D_TMP"),
            # counts by daypart (only these three)
            F.sum(F.when(F.col("DAYPART_L1_NORM") == F.lit(
                "BREAKFAST"), 1).otherwise(0)).alias("CNT_BREAKFAST"),
            F.sum(F.when(F.col("DAYPART_L1_NORM") == F.lit(
                "LUNCH"),     1).otherwise(0)).alias("CNT_LUNCH"),
            F.sum(F.when(F.col("DAYPART_L1_NORM") == F.lit(
                "DINNER"),    1).otherwise(0)).alias("CNT_DINNER"),
        )
        .select(
            "PUNCHH_USER_ID",
            F.when(F.col(f"ORDERS_{cutoff}D_TMP") > 0,
                   F.col("CNT_BREAKFAST").cast("double") /
                   F.col(f"ORDERS_{cutoff}D_TMP")
                   ).otherwise(F.lit(0.0)).alias("DAYPART_BREAKFAST_PCNT"),
            F.when(F.col(f"ORDERS_{cutoff}D_TMP") > 0,
                   F.col("CNT_LUNCH").cast("double") /
                   F.col(f"ORDERS_{cutoff}D_TMP")
                   ).otherwise(F.lit(0.0)).alias("DAYPART_LUNCH_PCNT"),
            F.when(F.col(f"ORDERS_{cutoff}D_TMP") > 0,
                   F.col("CNT_DINNER").cast("double") /
                   F.col(f"ORDERS_{cutoff}D_TMP")
                   ).otherwise(F.lit(0.0)).alias("DAYPART_DINNER_PCNT")
        )
    )

    return daypart_shares


def calc_slope_features(
    df: DataFrame,
    cutoff: int,
    recency_cutoff: int
) -> DataFrame:
    """
    Calculate slope features based on user order history.

    Parameters
    ----------
    df : DataFrame
        DataFrame containing order data.
    cutoff : int
        The cutoff value for calculating features.
    recency_cutoff : int
        The recency cutoff for calculating momentum.

    Returns
    -------
    DataFrame
        A DataFrame containing calculated slope features.
    """
    # Base slice: first training data days
    orders_0_end = df.filter(F.col("DAYS_SINCE_FIRST") <= cutoff)

    # Helper: per-user stats (count + max day) to drive defaults
    stats = (
        orders_0_end.group_by("PUNCHH_USER_ID")
        .agg(
            F.count(F.lit(1)).alias(f"ORDERS_{cutoff}D_BASE"),
            F.max("DAYS_SINCE_FIRST").alias(f"MAX_DSF_{cutoff}D"),
        )
    )

    # Momentum: last 1/3 of training data
    orders_last_third = (
        orders_0_end.filter(F.col("DAYS_SINCE_FIRST") > recency_cutoff)
        .group_by("PUNCHH_USER_ID")
        .agg(F.count(F.lit(1)).alias(f"ORDERS_LAST{cutoff-recency_cutoff}_{cutoff}D"))
    )

    # Left-join so users with 0 orders in last30 are retained; fill 0
    momentum = (
        stats.join(orders_last_third, "PUNCHH_USER_ID", "left")
        .with_column(f"ORDERS_LAST{cutoff-recency_cutoff}_{cutoff}D", F.coalesce(F.col(f"ORDERS_LAST{cutoff-recency_cutoff}_{cutoff}D"), F.lit(0)))
        .with_column(
            f"LAST{cutoff-recency_cutoff}_SHARE_{cutoff}D",
            F.when(F.col(f"ORDERS_{cutoff}D_BASE") > 0,
                   F.col(
                       f"ORDERS_LAST{cutoff-recency_cutoff}_{cutoff}D") / F.col(f"ORDERS_{cutoff}D_BASE")
                   ).otherwise(F.lit(0.0))
        )
        .select("PUNCHH_USER_ID", f"ORDERS_{cutoff}D_BASE", f"ORDERS_LAST{cutoff-recency_cutoff}_{cutoff}D", f"LAST{cutoff-recency_cutoff}_SHARE_{cutoff}D", f"MAX_DSF_{cutoff}D")
    )

    # Weekly trend slope across weeks
    wk = (
        orders_0_end
        .select(
            "PUNCHH_USER_ID",
            (F.floor((F.col("DAYS_SINCE_FIRST") - F.lit(1)) /
             F.lit(7)) + F.lit(1)).alias("WEEK_IDX")
        )
        .group_by("PUNCHH_USER_ID", "WEEK_IDX")
        .agg(F.count(F.lit(1)).alias("ORDERS_WK"))
    )

    wk_agg = (
        wk.group_by("PUNCHH_USER_ID")
        .agg(
            F.count(F.lit(1)).alias("NWK"),
            F.sum("WEEK_IDX").alias("SUM_X"),
            F.sum("ORDERS_WK").alias("SUM_Y"),
            F.sum(F.col("WEEK_IDX") * F.col("WEEK_IDX")).alias("SUM_XX"),
            F.sum(F.col("WEEK_IDX") * F.col("ORDERS_WK")).alias("SUM_XY"),
        )
    )

    wk_slope = wk_agg.select(
        "PUNCHH_USER_ID",
        F.when(
            # Need at least 2 distinct weeks; denominator must be non-zero
            (F.col("NWK") >= 2) & (
                (F.col("NWK") * F.col("SUM_XX") - F.col("SUM_X") * F.col("SUM_X")) != 0),
            (F.col("NWK") * F.col("SUM_XY") - F.col("SUM_X") * F.col("SUM_Y")) /
            (F.col("NWK") * F.col("SUM_XX") - F.col("SUM_X") * F.col("SUM_X"))
        ).otherwise(F.lit(0.0)).alias(f"WEEKLY_SLOPE_{cutoff}D")
    )

    # Days active (distinct order days)
    days_active = (
        orders_0_end
        .select("PUNCHH_USER_ID", "DAYS_SINCE_FIRST").distinct()
        .group_by("PUNCHH_USER_ID").agg(F.count(F.lit(1)).alias(f"DAYS_ACTIVE_{cutoff}D"))
    )

    # Interpurchase stats (handle n=1 by defaults later)
    # Low CV = Regular cadence
    # Suggests habitual or routine customers (e.g., same breakfast every Monday).
    # Likely to have stable visit patterns in the future.

    # High CV = Irregular cadence
    # Suggests sporadic or impulse buyers.
    # Harder to predict; may need a special retention strategy.
    win = W.partition_by("PUNCHH_USER_ID").order_by("DAYS_SINCE_FIRST")
    with_gaps = orders_0_end.select(
        "PUNCHH_USER_ID",
        "DAYS_SINCE_FIRST",
        (F.col("DAYS_SINCE_FIRST") -
         F.lag("DAYS_SINCE_FIRST").over(win)).alias("GAP_DAYS")
    )

    gaps = (
        with_gaps
        .filter(F.col("GAP_DAYS").is_not_null() & (F.col("GAP_DAYS") > 0))
        .group_by("PUNCHH_USER_ID")
        .agg(
            F.avg("GAP_DAYS").alias(f"INTERPURCHASE_MEAN_{cutoff}D"),
            F.stddev("GAP_DAYS").alias(f"INTERPURCHASE_STD_{cutoff}D"),
        )
        .select(
            "PUNCHH_USER_ID",
            f"INTERPURCHASE_MEAN_{cutoff}D",
            F.when(F.col(f"INTERPURCHASE_MEAN_{cutoff}D") > 0,
                   F.col(f"INTERPURCHASE_STD_{cutoff}D") /
                   F.col(f"INTERPURCHASE_MEAN_{cutoff}D")
                   ).otherwise(F.lit(0.0)).alias(f"INTERPURCHASE_CV_{cutoff}D"),
        )
    )

    # Assemble + apply one-order defaults (no NULLs for 1-order users)
    new_feats_raw = (
        momentum
        .join(wk_slope, "PUNCHH_USER_ID", "left")
        .join(days_active, "PUNCHH_USER_ID", "left")
        .join(gaps, "PUNCHH_USER_ID", "left")
    )

    # Defaults:
    # - If ORDERS_{cutoff}D_BASE == 1:
    #   WEEKLY_SLOPE_{cutoff}D = 0
    #   DAYS_ACTIVE_{cutoff}D  = 1
    #   INTERPURCHASE_MEAN_{cutoff}D = 90
    #   INTERPURCHASE_CV_{cutoff}D   = 0
    # - Ensure ORDERS_LAST30_{cutoff}D is correctly 0/1 using MAX_DSF_{cutoff}D
    orders_last_third_expr = (
        F.when((F.col(f"ORDERS_{cutoff}D_BASE") == 1) & (
            F.col(f"MAX_DSF_{cutoff}D") > F.lit(recency_cutoff)), F.lit(1))
         .when((F.col(f"ORDERS_{cutoff}D_BASE") == 1) & (F.col(f"MAX_DSF_{cutoff}D") <= F.lit(recency_cutoff)), F.lit(0))
         .otherwise(F.col(f"ORDERS_LAST{cutoff-recency_cutoff}_{cutoff}D"))
    )

    last30_share_expr = F.when(
        F.col(f"ORDERS_{cutoff}D_BASE") > 0,
        orders_last_third_expr / F.col(f"ORDERS_{cutoff}D_BASE")
    ).otherwise(F.lit(0.0))

    new_feats = (
        new_feats_raw.with_columns(
            [f"WEEKLY_SLOPE_{cutoff}D",
             f"DAYS_ACTIVE_{cutoff}D",
             f"INTERPURCHASE_MEAN_{cutoff}D",
             f"INTERPURCHASE_CV_{cutoff}D",
             f"ORDERS_LAST{cutoff-recency_cutoff}_{cutoff}D",
             f"LAST{cutoff-recency_cutoff}_SHARE_{cutoff}D"],
            [
                F.when(F.col(f"ORDERS_{cutoff}D_BASE") == 1, F.lit(0.0))
                .otherwise(F.coalesce(F.col(f"WEEKLY_SLOPE_{cutoff}D"), F.lit(0.0))),
                F.when(F.col(f"ORDERS_{cutoff}D_BASE") == 1, F.lit(1))
                .otherwise(F.coalesce(F.col(f"DAYS_ACTIVE_{cutoff}D"), F.lit(0))),
                F.when(F.col(f"ORDERS_{cutoff}D_BASE") == 1, F.lit(90.0))
                .otherwise(F.coalesce(F.col(f"INTERPURCHASE_MEAN_{cutoff}D"), F.lit(90.0))),
                F.when(F.col(f"ORDERS_{cutoff}D_BASE") == 1, F.lit(0.0))
                .otherwise(F.coalesce(F.col(f"INTERPURCHASE_CV_{cutoff}D"), F.lit(0.0))),
                orders_last_third_expr,
                last30_share_expr,
            ]
        ).drop(f"MAX_DSF_{cutoff}D")
    )

    return new_feats


def calc_decay_features(
    df: DataFrame,
    training_time: int,
    half_lives: list = [30, 60]
) -> DataFrame:
    """
    Calculate decay features based on order history.

    Parameters
    ----------
    df : DataFrame
        DataFrame containing order data.
    training_time : int
        The training time period for decay calculations.
    half_lives : list, optional
        List of half-lives to use for decay calculations (default is [30, 60]).

    Returns
    -------
    DataFrame
        A DataFrame containing calculated decay features.
    """
    # Precompute lambdas in Python, inject as literals into expressions
    decay_lambas = {hl: math.log(2) / hl for hl in half_lives}
    # Base strings
    def orders_decay_col(hl): return f"ORDERS_EW_DECAY_L{hl}_{training_time}D"
    def spend_decay_col(hl): return f"SPEND_EW_DECAY_L{hl}_{training_time}D"
    def decay_share_col(
        hl): return f"DECAY_TO_BASE_ORDERS_L{hl}_{training_time}D"

    orders_0_end = df.filter(F.col("DAYS_SINCE_FIRST") <= training_time)
    stats = (
        orders_0_end.group_by("PUNCHH_USER_ID")
        .agg(
            F.count(F.lit(1)).alias(f"ORDERS_{training_time}D_BASE"),
            F.max("DAYS_SINCE_FIRST").alias(f"MAX_DSF_{training_time}D"),
        )
    )

    # Compute weighted sums per half-life
    decay_inputs = orders_0_end.select(
        "PUNCHH_USER_ID",
        "ORDER_TOTAL",
        F.col("DAYS_SINCE_FIRST").alias("DSF"),
        *[
            F.exp(F.lit(-decay_lambas[hl]) * F.col("DSF")).alias(f"W_L{hl}")
            for hl in half_lives
        ],
    )

    # Aggregate to per-user features
    agg_exprs = []
    for hl in half_lives:
        agg_exprs.append(F.sum(F.col(f"W_L{hl}")).alias(orders_decay_col(hl)))
        agg_exprs.append(F.sum(F.col("ORDER_TOTAL") *
                         F.col(f"W_L{hl}")).alias(spend_decay_col(hl)))

    decay_df = decay_inputs.group_by("PUNCHH_USER_ID").agg(*agg_exprs)

    # Add normalized shares vs base orders
    decay_feats = decay_df.join(stats, "PUNCHH_USER_ID", "left")

    for hl in half_lives:
        decay_feats = decay_feats.with_column(
            decay_share_col(hl),
            F.when(F.col(f"ORDERS_{training_time}D_BASE") > 0,
                   F.col(orders_decay_col(hl)) / F.col(f"ORDERS_{training_time}D_BASE")).otherwise(F.lit(0.0))
        )

    keep_cols = ["PUNCHH_USER_ID"] + \
                [orders_decay_col(hl) for hl in half_lives] + \
                [spend_decay_col(hl) for hl in half_lives] + \
                [decay_share_col(hl) for hl in half_lives]

    return decay_feats.select(*keep_cols)


def calc_habit_features(
    df: DataFrame,
    cutoff: int
) -> DataFrame:
    """
    Calculate habit-related features based on user order history.

    Parameters
    ----------
    df : DataFrame
        DataFrame containing order data.
    cutoff : int
        The cutoff value for calculating features.

    Returns
    -------
    DataFrame
        A DataFrame containing calculated habit features.
    """
    orders_0_end = df.filter(F.col("DAYS_SINCE_FIRST") <= cutoff)

    window_end = (
        df
        .group_by("PUNCHH_USER_ID")
        .agg(F.min("FIRST_ORDER_DATE").alias("FIRST_ORDER_DATE"))
        .select(
            "PUNCHH_USER_ID",
            F.dateadd("day", F.lit(cutoff-1), F.col("FIRST_ORDER_DATE")
                      ).alias(f"WINDOW_END_{cutoff}D")
        )
    )

    # Last order date within the first days
    last_order = (
        orders_0_end
        .group_by("PUNCHH_USER_ID")
        .agg(F.max("BUSINESS_DATE").alias(f"LAST_ORDER_DATE_{cutoff}D"))
    )

    # DAYS_SINCE_LAST_ORDER_{cutoff}D = days from last {cutoff}D order to the window end
    days_since_last = (
        last_order
        .join(window_end, on="PUNCHH_USER_ID", how="inner")
        .select(
            "PUNCHH_USER_ID",
            F.greatest(
                F.lit(0),
                F.datediff("day", F.col(f"LAST_ORDER_DATE_{cutoff}D"), F.col(
                    f"WINDOW_END_{cutoff}D"))
            ).alias(f"DAYS_SINCE_LAST_ORDER_{cutoff}D")
        )
    )

    # Longest run of consecutive active days in the {cutoff}D window.
    w_user_day = W.partition_by("PUNCHH_USER_ID").order_by("DAYS_SINCE_FIRST")

    distinct_days = (
        orders_0_end
        .select("PUNCHH_USER_ID", "DAYS_SINCE_FIRST")
        .distinct()
        .with_column("RN", F.row_number().over(w_user_day))
        .with_column("CONSEC_GRP", F.col("DAYS_SINCE_FIRST") - F.col("RN"))
    )

    streaks = (
        distinct_days
        .group_by("PUNCHH_USER_ID", "CONSEC_GRP")
        .agg(F.count(F.lit(1)).alias("STREAK_LEN"))
    )

    consecutive_streak_max = (
        streaks
        .group_by("PUNCHH_USER_ID")
        .agg(F.max("STREAK_LEN").alias("CONSECUTIVE_ORDER_STREAK_MAX"))
    )

    # Share of orders placed on Saturday/Sunday within the {cutoff}D window.
    weekend_pcnt = (
        orders_0_end
        .group_by("PUNCHH_USER_ID")
        .agg(
            F.avg(
                F.when(F.dayofweek(F.col("BUSINESS_DATE")).isin(
                    [6, 7]), F.lit(1)).otherwise(F.lit(0))
            ).alias("WEEKEND_ORDER_PCNT")
        )
    )

    # Simpson-based diversity: 1 - sum(p_i^2) across DAYPART_LEVEL1 (e.g., Breakfast/Lunch/Dinner).
    dp_counts = (
        orders_0_end
        .group_by("PUNCHH_USER_ID", "DAYPART_LEVEL1")
        .agg(F.count(F.lit(1)).alias("CNT"))
    )

    # Total orders per user
    dp_totals = (
        dp_counts
        .group_by("PUNCHH_USER_ID")
        .agg(F.sum("CNT").alias("TOTAL_CNT"))
    )

    # Join, compute p_i^2, then aggregate
    dp_pi2 = (
        dp_counts
        .join(dp_totals, on="PUNCHH_USER_ID", how="inner")
        .with_column("P_SQ", F.pow(F.col("CNT") / F.col("TOTAL_CNT"), F.lit(2)))
        .group_by("PUNCHH_USER_ID")
        .agg(
            (F.lit(1) - F.sum("P_SQ")).alias("DAYPART_DIVERSITY_SCORE")
        )
    )

    features_habits = (
        days_since_last
        .join(consecutive_streak_max, on="PUNCHH_USER_ID", how="left")
        .join(weekend_pcnt, on="PUNCHH_USER_ID", how="left")
        .join(dp_pi2, on="PUNCHH_USER_ID", how="left")
    )

    return features_habits


def calc_transaction_item_features(
    txn_df: DataFrame,
    orders_df: DataFrame,
    cutoff: int
) -> DataFrame:
    """
    Calculate transaction item features based on user transactions.

    Parameters
    ----------
    txn_df : DataFrame
        DataFrame containing transaction data.
    orders_df : DataFrame
        DataFrame containing order data.
    cutoff : int
        The cutoff value for calculating features.

    Returns
    -------
    DataFrame
        A DataFrame containing calculated transaction item features.
    """
    cat_clean = F.upper(
        F.when(F.trim(F.col("CATEGORY_DESC")).is_null() | (F.trim(F.col("CATEGORY_DESC")) == F.lit("")),
               F.when(F.trim(F.col("MASTER_DESCRIPTION")).is_null() | (F.trim(F.col("MASTER_DESCRIPTION")) == F.lit("")),
                      F.lit("UNKNOWN")
                      ).otherwise(F.trim(F.col("MASTER_DESCRIPTION")))
               ).otherwise(F.trim(F.col("CATEGORY_DESC")))
    ).alias("CATEGORY")

    txn_items_clean = (
        txn_df
        .select(
            "TRANSACTION_KEY",
            "MENU_ITEM_ID",
            cat_clean
        )
    )

    txn_counts = (
        txn_items_clean
        .group_by("TRANSACTION_KEY")
        .agg(
            F.count(F.lit(1)).alias("N_ITEMS_IN_TXN"),
            F.count_distinct("CATEGORY").alias("N_CATEGORIES_IN_TXN")
        )
    )

    # Bring those counts back to orders for user/time context
    orders_with_counts = (
        orders_df
        .join(txn_counts, ["TRANSACTION_KEY"], "left")
        .with_column("N_ITEMS_IN_TXN", F.coalesce(F.col("N_ITEMS_IN_TXN"), F.lit(1)))
        .with_column("N_CATEGORIES_IN_TXN", F.coalesce(F.col("N_CATEGORIES_IN_TXN"), F.lit(1)))
    )

    items_per_txn = (
        orders_with_counts
        .filter(F.col("DAYS_SINCE_FIRST") <= cutoff)
        .group_by("PUNCHH_USER_ID")
        .agg(
            F.avg("N_ITEMS_IN_TXN").alias(f"AVG_ITEMS_PER_TXN_{cutoff}D"),
            F.avg("N_CATEGORIES_IN_TXN").alias(
                f"AVG_CATEGORIES_PER_TXN_{cutoff}D"),
        )
    )

    return items_per_txn


def calc_category_features(
    txn_df: DataFrame,
    orders_df: DataFrame,
    cutoff: int
) -> DataFrame:
    """
    Calculate category-related features based on user transactions.

    Parameters
    ----------
    txn_df : DataFrame
        DataFrame containing transaction data.
    orders_df : DataFrame
        DataFrame containing order data.
    cutoff : int
        The cutoff value for calculating features.

    Returns
    -------
    DataFrame
        A DataFrame containing calculated category features.
    """
    cat_clean = F.upper(
        F.when(F.trim(F.col("CATEGORY_DESC")).is_null() | (F.trim(F.col("CATEGORY_DESC")) == F.lit("")),
               F.when(F.trim(F.col("MASTER_DESCRIPTION")).is_null() | (F.trim(F.col("MASTER_DESCRIPTION")) == F.lit("")),
                      F.lit("UNKNOWN")
                      ).otherwise(F.trim(F.col("MASTER_DESCRIPTION")))
               ).otherwise(F.trim(F.col("CATEGORY_DESC")))
    ).alias("CATEGORY")

    txn_items_clean = (
        txn_df
        .select(
            "TRANSACTION_KEY",
            "MENU_ITEM_ID",
            cat_clean
        )
    )

    items = (
        txn_items_clean
        .join(
            orders_df.select("TRANSACTION_KEY",
                             "PUNCHH_USER_ID", "DAYS_SINCE_FIRST"),
            ["TRANSACTION_KEY"],
            "inner"
        )
        .filter(F.col("DAYS_SINCE_FIRST") <= cutoff)
        .select("PUNCHH_USER_ID", "CATEGORY")
    )

    # Count of each CATEGORY per user
    user_cat_counts = (
        items
        .group_by("PUNCHH_USER_ID", "CATEGORY")
        .agg(F.count(F.lit(1)).alias("CNT_CAT"))
    )

    # Totals per user
    user_cat_totals = (
        user_cat_counts
        .group_by("PUNCHH_USER_ID")
        .agg(
            F.sum("CNT_CAT").alias(f"TOTAL_ITEMS_{cutoff}D"),
            F.count_distinct("CATEGORY").alias(f"UNIQUE_CATEGORIES_{cutoff}D")
        )
    )

    # Shares per category and entropy components
    user_cat_stats = (
        user_cat_counts
        .join(user_cat_totals, ["PUNCHH_USER_ID"], "inner")
        .select(
            "PUNCHH_USER_ID",
            "CATEGORY",
            "CNT_CAT",
            f"TOTAL_ITEMS_{cutoff}D",
            f"UNIQUE_CATEGORIES_{cutoff}D",
            (F.col("CNT_CAT").cast("double") /
             F.col(f"TOTAL_ITEMS_{cutoff}D")).alias("P_CAT")
        )
    )

    category_features = (
        user_cat_stats
        .group_by("PUNCHH_USER_ID")
        .agg(
            # top category share
            F.max("P_CAT").alias(f"TOP_CATEGORY_SHARE_{cutoff}D"),
            # entropy part: -Σ p ln p  (sum p*ln p, then negate)
            F.sum(
                F.when(F.col("P_CAT") > 0, F.col("P_CAT") *
                       F.ln(F.col("P_CAT"))).otherwise(F.lit(0.0))
            ).alias("SUM_P_LNP"),
            F.max(f"UNIQUE_CATEGORIES_{cutoff}D").alias(
                f"UNIQUE_CATEGORIES_{cutoff}D"),
            F.max(f"TOTAL_ITEMS_{cutoff}D").alias(f"TOTAL_ITEMS_{cutoff}D")
        )
        .select(
            "PUNCHH_USER_ID",
            f"UNIQUE_CATEGORIES_{cutoff}D",
            f"TOTAL_ITEMS_{cutoff}D",
            f"TOP_CATEGORY_SHARE_{cutoff}D",
            # normalize entropy by ln(U) to get 0..1; handle degenerate U<=1
            F.when(F.col(f"UNIQUE_CATEGORIES_{cutoff}D") > 1,
                   (-1.0) * F.col("SUM_P_LNP") /
                   F.ln(F.col(f"UNIQUE_CATEGORIES_{cutoff}D").cast("double"))
                   ).otherwise(F.lit(0.0)).alias(f"CATEGORY_DIVERSITY_SCORE_{cutoff}D")
        )
    )

    # All users with at least one order in first cutoff days
    users = (
        orders_df
        .filter(F.col("DAYS_SINCE_FIRST") <= cutoff)
        .select("PUNCHH_USER_ID")
        .distinct()
    )

    # Ensure defaults for missing rows:
    # UNIQUE_CATEGORIES_{cutoff}D=1, TOTAL_ITEMS_{cutoff}D=1, TOP_CATEGORY_SHARE_{cutoff}D=1.0, DIVERSITY=0.0
    category_features_filled = (
        users
        .join(category_features, ["PUNCHH_USER_ID"], "left")
        .select(
            "PUNCHH_USER_ID",
            F.coalesce(F.col(f"UNIQUE_CATEGORIES_{cutoff}D"), F.lit(
                1)).alias(f"UNIQUE_CATEGORIES_{cutoff}D"),
            F.coalesce(F.col(f"TOTAL_ITEMS_{cutoff}D"), F.lit(
                1)).alias(f"TOTAL_ITEMS_{cutoff}D"),
            F.coalesce(F.col(f"TOP_CATEGORY_SHARE_{cutoff}D"), F.lit(
                1.0)).alias(f"TOP_CATEGORY_SHARE_{cutoff}D"),
            F.coalesce(F.col(f"CATEGORY_DIVERSITY_SCORE_{cutoff}D"), F.lit(
                0.0)).alias(f"CATEGORY_DIVERSITY_SCORE_{cutoff}D"),
        )
    )

    return category_features_filled


def calc_chan_features(
    df: DataFrame,
    cutoff: int
) -> DataFrame:
    """
    Calculate channel-related features based on user transactions.

    Parameters
    ----------
    df : DataFrame
        DataFrame containing transaction data.
    cutoff : int
        The cutoff value for calculating features.

    Returns
    -------
    DataFrame
        A DataFrame containing calculated channel features.
    """
    # First X days, project only what we need
    chan = (
        df
        .filter(F.col("DAYS_SINCE_FIRST") <= cutoff)
        .select("PUNCHH_USER_ID", "ORDER_CHANNEL_NAME")
    )

    # Counts per user by channel
    chan_counts = (
        chan
        .group_by("PUNCHH_USER_ID")
        .agg(
            F.count(F.lit(1)).alias(f"ORDERS_{cutoff}D_CHAN_TMP"),
            F.sum(F.when(F.col("ORDER_CHANNEL_NAME") == F.lit(
                "Digital First Party"), 1).otherwise(0)).alias("CNT_DIGITAL_FIRST"),
            F.sum(F.when(F.col("ORDER_CHANNEL_NAME") == F.lit(
                "Digital Third Party"), 1).otherwise(0)).alias("CNT_DIGITAL_THIRD"),
            F.sum(F.when(F.col("ORDER_CHANNEL_NAME") == F.lit(
                "Drive Thru"),            1).otherwise(0)).alias("CNT_DRIVE_THRU"),
            F.sum(F.when(F.col("ORDER_CHANNEL_NAME") == F.lit(
                "In Restaurant"),         1).otherwise(0)).alias("CNT_IN_RESTAURANT"),
            F.count_distinct("ORDER_CHANNEL_NAME").alias(
                f"CHANNELS_USED_{cutoff}D")
        )
    )

    # Shares + normalized entropy (0..1). Entropy is 0 if only one channel used.
    chan_features = (
        chan_counts.select(
            "PUNCHH_USER_ID",
            safe_share("CNT_DIGITAL_FIRST", cutoff).alias(
                f"DIGITAL_FIRST_PARTY_PCNT_{cutoff}D"),
            safe_share("CNT_DIGITAL_THIRD", cutoff).alias(
                f"DIGITAL_THIRD_PARTY_PCNT_{cutoff}D"),
            safe_share("CNT_DRIVE_THRU", cutoff).alias(
                f"DRIVE_THRU_PCNT_{cutoff}D"),
            safe_share("CNT_IN_RESTAURANT", cutoff).alias(
                f"IN_RESTAURANT_PCNT_{cutoff}D"),
            F.col(f"CHANNELS_USED_{cutoff}D"),
            (
                F.when(
                    F.col(f"CHANNELS_USED_{cutoff}D") > 1,
                    (-1.0) * (
                        plnp("CNT_DIGITAL_FIRST", cutoff)
                        + plnp("CNT_DIGITAL_THIRD", cutoff)
                        + plnp("CNT_DRIVE_THRU", cutoff)
                        + plnp("CNT_IN_RESTAURANT", cutoff)
                    ) / F.ln(F.col(f"CHANNELS_USED_{cutoff}D").cast("double"))
                ).otherwise(F.lit(0.0))
            ).alias(f"CHANNEL_DIVERSITY_SCORE_{cutoff}D")
        )
    )

    return chan_features


def save_dataframe(df: DataFrame,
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

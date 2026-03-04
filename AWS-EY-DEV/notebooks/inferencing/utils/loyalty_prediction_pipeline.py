from snowflake.snowpark.context import get_active_session
from snowflake.snowpark import functions as F
from snowflake.snowpark import Window as W
from snowflake.snowpark.window import Window
from snowflake.snowpark.dataframe import DataFrame
from datetime import datetime, timedelta
import math
import re
from snowflake.ml.registry import Registry
import xgboost as xgb
import numpy as np
import pandas as pd
from sklearn.preprocessing import LabelEncoder

"""
───────────────────────────────────────────────────────────────────────────────
Feature Summary: Loyalty Modeling Dataset ({data_cutoff}D Behavior + Future 365D Target)
───────────────────────────────────────────────────────────────────────────────

Identifier
-----------
PUNCHH_USER_ID                 : Unique loyalty program user identifier.

Transactional Behavior ({self.data_cutoff}D)
-----------------------------
SPEND_{self.data_cutoff}D                     : Total customer spend in the {self.data_cutoff}-day observation window.
ORDERS_{self.data_cutoff}D                    : Total number of transactions within the {self.data_cutoff} days.
AVG_TICKET_{self.data_cutoff}D                : Average order value (SPEND_{self.data_cutoff}D / ORDERS_{self.data_cutoff}D).
REDEMPTION_{self.data_cutoff}D                : Total discount or redeemed value in dollars over {self.data_cutoff} days.
REDEMPTION_COUNT_{self.data_cutoff}D          : Number of redeemed offers or discounts.
AVG_REDEMPTION_{self.data_cutoff}D            : Average redemption amount per transaction.
SHARE_OF_SPEND_REDEEMED_{self.data_cutoff}D   : Fraction of total spend attributed to redeemed offers.
ORDERS_PER_DAY_{self.data_cutoff}D            : Average frequency of transactions per calendar day active.
OFFER_ACCEPT_RATIO_{self.data_cutoff}D        : % of offers accepted vs. total offers received.

Future Behavior (Target / Label)
--------------------------------
SPEND_FUTURE_365D              : Total spend in the 365 days following the training window.
ORDERS_365D                    : Total number of future orders in the next 365 days.

Temporal & Recency Features
----------------------------
ORDERS_LAST{self.recency_cutoff}_{self.data_cutoff}D             : Orders placed in the most recent {self.recency_cutoff} days of the {self.data_cutoff}-day period.
LAST{self.recency_cutoff}_SHARE_{self.data_cutoff}D              : Share of recent activity (last {self.recency_cutoff} days / total {self.data_cutoff} days).
WEEKLY_SLOPE_{self.data_cutoff}D              : Linear slope of weekly order trend (positive = increasing activity).
DAYS_ACTIVE_{self.data_cutoff}D               : Number of distinct days with at least one order.
INTERPURCHASE_MEAN_{self.data_cutoff}D        : Average gap (in days) between consecutive purchases.
INTERPURCHASE_CV_{self.data_cutoff}D          : Coefficient of variation of purchase gaps — consistency metric.
ORDERS_EW_DECAY_L30_{self.data_cutoff}D       : Exponentially weighted recent (30-day) order rate.
ORDERS_EW_DECAY_L60_{self.data_cutoff}D       : Exponentially weighted recent (60-day) order rate.
SPEND_EW_DECAY_L30_{self.data_cutoff}D        : Exponentially weighted recent (30-day) spend level.
SPEND_EW_DECAY_L60_{self.data_cutoff}D        : Exponentially weighted recent (60-day) spend level.
DECAY_TO_BASE_ORDERS_L30_{self.data_cutoff}D  : Ratio of recent (L30) order decay to baseline order rate.
DECAY_TO_BASE_ORDERS_L60_{self.data_cutoff}D  : Ratio of recent (L60) order decay to baseline order rate.
DAYS_SINCE_LAST_ORDER_{self.data_cutoff}D     : Days elapsed since last recorded purchase.
CONSECUTIVE_ORDER_STREAK_MAX   : Longest consecutive day streak of purchases.
WEEKEND_ORDER_PCNT             : % of orders occurring on weekends (behavioral skew).
DAYPART_DIVERSITY_SCORE        : Entropy score of daypart mix — reflects time-of-day variety.

Menu Composition & Category Behavior
------------------------------------
AVG_ITEMS_PER_TXN_{self.data_cutoff}D         : Mean number of items per transaction.
AVG_CATEGORIES_PER_TXN_{self.data_cutoff}D    : Mean number of unique menu categories per order.
UNIQUE_CATEGORIES_{self.data_cutoff}D         : Count of distinct menu categories purchased.
TOTAL_ITEMS_{self.data_cutoff}D               : Total number of individual items purchased.
TOP_CATEGORY_SHARE_{self.data_cutoff}D        : % of spend concentrated in top category (specialization measure).
CATEGORY_DIVERSITY_SCORE_{self.data_cutoff}D  : Entropy-based diversity across menu categories.

Channel & Visit Context
-----------------------
DIGITAL_FIRST_PARTY_PCNT_{self.data_cutoff}D  : % of transactions via owned digital channels (app/web).
DIGITAL_THIRD_PARTY_PCNT_{self.data_cutoff}D  : % via third-party delivery apps (DoorDash, UberEats, etc.).
DRIVE_THRU_PCNT_{self.data_cutoff}D           : % of orders placed through drive-thru.
IN_RESTAURANT_PCNT_{self.data_cutoff}D        : % of dine-in or counter service orders.
CHANNELS_USED_{self.data_cutoff}D             : Count of unique channels a user transacted through.
CHANNEL_DIVERSITY_SCORE_{self.data_cutoff}D   : Entropy of channel mix — higher = more omnichannel behavior.

Customer Segmentation & Labels
------------------------------
LOYALTY_TIER                   : Loyalty tier from traditional CKE classification (0-1, 2-5,6-12,13+)
LOYALTY_TIER_CUSTOM            : Customer loyalty tier classification with super duper loyalist tier (0-1,2-7,8-17,18-32,33+).
CLUSTER                        : Cluster or behavioral segment ID (e.g., frequency vs. spender type).

───────────────────────────────────────────────────────────────────────────────
Purpose:  
These features describe short-term purchase behavior ({self.data_cutoff} days) to predict a 
loyalty members, loyalty tiers, and behavioral 
segments in the next 365D. Together they capture frequency, monetary value, recency, diversity, 
and channel preference signals.
───────────────────────────────────────────────────────────────────────────────
"""


class LoyaltyPredictionPipeline:
    """Loyalty Prediction Feature Engineering Pipeline"""

    def __init__(self, data_cutoff: int, brand: str) -> None:
        self.database = "EY"
        self.fact = "FACT"
        self.dim = "DIM"
        self.reporting = "REPORTING"
        self.admin = "ADMIN"
        self.data_cutoff = data_cutoff
        self.brand = brand
        self.recency_cutoff = int(data_cutoff * 0.667)
        self.session = get_active_session()
        self.raw_df = self.setup_initial_df()
        self.reg = Registry(self.session, schema_name="ADMIN")
        if brand == "Carl's Jr.":
            self.model_brand = "CARLS"
        else:
            self.model_brand = "HARDEES"



    def setup_initial_df(self) -> DataFrame:
        """setup initial dataframe from sales order extended table

        Returns
        -------
        DataFrame
            snowpark dataframe
        """
        df = self.session.table(f"{self.database}.{self.fact}.SALES_ORDER_EXTENDED")
        df_time = self.session.table(f"{self.database}.{self.dim}.TIME").select(
            "TIME_KEY", "DAYPART_LEVEL1"
        )
        df = df.filter(F.col("BRAND_NAME").isin([self.brand]))
        df = df.filter(F.col("PUNCHH_USER_ID").is_not_null())
        df = df.filter(F.col("NET_FOOD_SALES_AMOUNT") >= 0)
        df = df.join(df_time, df["TIME_KEY"] == df_time["TIME_KEY"], how="left")
        return df

    def filter_to_training_window_days(
        self,
        df,
        first_orders_df,
        date_filter,
        user_col="PUNCHH_USER_ID",
        cal_key_col="CALENDAR_KEY",
    ) -> DataFrame:
        """Filter dataframe to training window days

        Parameters
        ----------
        df : DataFrame
            target dataframe to filter
        first_orders_df : DataFrame
            dataframe containing first order dates per user
        date_filter : str
            date filter in YYYYMMDD format
        user_col : str, optional
            user column name, by default "PUNCHH_USER_ID"
        cal_key_col : str, optional
            time key column name, by default "CALENDAR_KEY"

        Returns
        -------
        DataFrame
            filtered dataframe
        """
        joined = df.join(first_orders_df, user_col, "left").with_column(
            "CALENDAR_DATE",
            F.to_date(F.col(cal_key_col).cast("string"), F.lit("YYYYMMDD")),
        )

        # Filter to inclusive window [FIRST_ORDER_DATE, WINDOW_END]
        filtered = joined.filter((F.col("CALENDAR_DATE") >= F.lit(date_filter)))

        # Cleanup
        return filtered.drop("CALENDAR_DATE")

    def compute_feature_df(self):
        df = self.raw_df
        current_date = datetime.now()
        oldest_date = current_date - timedelta(days=self.data_cutoff)
        date_filter = oldest_date.strftime("%Y%m%d")
        order_lines_df = df.select(
            "PUNCHH_USER_ID",
            "SALES_ORDER_EXTENDED_KEY",
            "BUSINESS_DATE",
            "DAYPART_LEVEL1",
            "TRANSACTION_KEY",
            "ORDER_CHANNEL_NAME",
            F.coalesce(F.col("NET_FOOD_SALES_AMOUNT"), F.lit(0)).alias("ORDER_TOTAL"),
            F.coalesce(F.col("DISCOUNT_AMOUNT"), F.lit(0)).alias("DISCOUNT_AMOUNT"),
            F.coalesce(F.col("REDEMPTION_AMOUNT"), F.lit(0)).alias("REDEMPTION_AMOUNT"),
            F.coalesce(F.col("REDEMPTION_COUNT"), F.lit(0)).alias("REDEMPTION_COUNT"),
        )
        first_orders_df = order_lines_df.group_by("PUNCHH_USER_ID").agg(
            F.min("BUSINESS_DATE").alias("FIRST_ORDER_DATE")
        )
        # Make sure users have enough data
        first_orders_df = first_orders_df.filter(
            F.col("FIRST_ORDER_DATE") <= oldest_date
        )

        orders_labeled_df = order_lines_df.join(
            first_orders_df, on="PUNCHH_USER_ID", how="inner"
        ).with_column(
            "DAYS_SINCE_FIRST",
            F.datediff("day", F.col("FIRST_ORDER_DATE"), F.col("BUSINESS_DATE")),
        )
        menu_item_df = self.session.table(
            f"{self.database}.{self.dim}.MENU_ITEM"
        ).select("MENU_ITEM_ID", "MASTER_DESCRIPTION", "MENU_ITEM_KEY", "CATEGORY_DESC")
        sales_order_df = self.session.table(
            f"{self.database}.{self.fact}.SALES_ORDER_ITEM"
        ).select("TRANSACTION_KEY", "MENU_ITEM_ID", "CALENDAR_KEY")
        category_types = [
            "FRIES & SIDES",
            "MISC",
            "BURGERS",
            "BREAKFAST OTHER",
            "DUAL BRAND",
            "L/D VALUE",
            "CHICKEN TENDERS",
            "BURRITOS & SANDWICHES",
            "DESSERTS",
            "PLATTERS",
            "BOWLS & BNG",
            "L/D SPECIALTY ENTREES",
            "OTHER BISCUITS",
            "DRINKS",
            "BREAKFAST SIDES",
            "L/D OTHER",
            "CHICKEN SANDWICHES",
            "CORE EDV BISCUITS",
        ]

        transactions_w_menu_counts = (
            sales_order_df.join(menu_item_df, ["MENU_ITEM_ID"], "inner")
            .select(
                "TRANSACTION_KEY", "MENU_ITEM_ID", "MASTER_DESCRIPTION", "CATEGORY_DESC"
            )
            .filter(F.col("CATEGORY_DESC").isin(category_types))
        )
        # Basic aggregates within the first 90 days
        features_df = orders_labeled_df.group_by("PUNCHH_USER_ID").agg(
            F.sum(
                F.when(
                    F.col("BUSINESS_DATE") >= oldest_date, F.col("ORDER_TOTAL")
                ).otherwise(0)
            ).alias(f"SPEND_{self.data_cutoff}D"),
            F.sum(
                F.when(F.col("BUSINESS_DATE") >= oldest_date, F.lit(1)).otherwise(0)
            ).alias(f"ORDERS_{self.data_cutoff}D"),
            F.avg(
                F.when(F.col("BUSINESS_DATE") >= oldest_date, F.col("ORDER_TOTAL"))
            ).alias(f"AVG_TICKET_{self.data_cutoff}D"),
            F.sum(
                F.when(
                    F.col("BUSINESS_DATE") >= oldest_date, F.col("REDEMPTION_AMOUNT")
                ).otherwise(0)
            ).alias(f"REDEMPTION_{self.data_cutoff}D"),
            F.sum(
                F.when(
                    F.col("BUSINESS_DATE") >= oldest_date, F.col("REDEMPTION_COUNT")
                ).otherwise(0)
            ).alias(f"REDEMPTION_COUNT_{self.data_cutoff}D"),
            F.avg(
                F.when(
                    F.col("BUSINESS_DATE") >= oldest_date, F.col("REDEMPTION_AMOUNT")
                )
            ).alias(f"AVG_REDEMPTION_{self.data_cutoff}D"),
            F.when(
                F.col(f"SPEND_{self.data_cutoff}D") > 0,
                F.col(f"REDEMPTION_{self.data_cutoff}D")
                / (
                    F.col(f"SPEND_{self.data_cutoff}D")
                    + F.col(f"REDEMPTION_{self.data_cutoff}D")
                ),
            )
            .otherwise(0)
            .alias(f"SHARE_OF_SPEND_REDEEMED_{self.data_cutoff}D"),
            (F.col(f"ORDERS_{self.data_cutoff}D") / F.lit(self.data_cutoff)).alias(
                f"ORDERS_PER_DAY_{self.data_cutoff}D"
            ),
        )
        offer_redemption_training_df = self.session.table(
            f"{self.database}.{self.reporting}.OFFER_REDEMPTION"
        ).filter((F.col("BRAND_NAME") == self.brand))

        offer_redemption_training_df = self.filter_to_training_window_days(
            df=offer_redemption_training_df,
            first_orders_df=first_orders_df,
            date_filter=date_filter,
            cal_key_col="CALENDAR_KEY_OFFER",
        )
        # Count offers shown (not redeemed)
        offer_counts_df = (
            offer_redemption_training_df.filter(~F.col("IS_REDEEMED"))
            .group_by("PUNCHH_USER_ID")
            .agg(F.count("CAMPAIGN_ID").alias("OFFERS_SHOWN"))
        )

        # Count offers redeemed
        redemption_counts_df = (
            offer_redemption_training_df.filter(F.col("IS_REDEEMED"))
            .group_by("PUNCHH_USER_ID")
            .agg(
                F.count("CAMPAIGN_ID").alias(f"OFFER_ACCEPT_COUNT_{self.data_cutoff}D")
            )
        )

        # Outer join to preserve all users
        user_offer_df_training = (
            offer_counts_df.join(redemption_counts_df, ["PUNCHH_USER_ID"], "outer")
            # Fill missing counts with 0
            .fillna({"OFFERS_SHOWN": 0, f"OFFER_ACCEPT_COUNT_{self.data_cutoff}D": 0})
            # Compute ratio safely (avoid divide-by-zero)
            .with_column(
                f"OFFER_ACCEPT_RATIO_{self.data_cutoff}D",
                F.when(
                    F.col("OFFERS_SHOWN") > 0,
                    F.col(f"OFFER_ACCEPT_COUNT_{self.data_cutoff}D")
                    / F.col("OFFERS_SHOWN"),
                ).otherwise(0),
            )
        )
        features_df = features_df.join(
            user_offer_df_training.select(
                ["PUNCHH_USER_ID", f"OFFER_ACCEPT_RATIO_{self.data_cutoff}D"]
            ),
            on="PUNCHH_USER_ID",
            how="left",
        )
        # Build daypart shares within the first 90 days
        daypart_shares = (
            orders_labeled_df.filter(F.col("BUSINESS_DATE") >= oldest_date)
            .select(
                "PUNCHH_USER_ID",
                F.upper(F.col("DAYPART_LEVEL1")).alias("DAYPART_L1_NORM"),
            )
            .group_by("PUNCHH_USER_ID")
            .agg(
                F.count(F.lit(1)).alias(f"ORDERS_{self.data_cutoff}D_TMP"),
                F.sum(
                    F.when(F.col("DAYPART_L1_NORM") == F.lit("BREAKFAST"), 1).otherwise(
                        0
                    )
                ).alias("CNT_BREAKFAST"),
                F.sum(
                    F.when(F.col("DAYPART_L1_NORM") == F.lit("LUNCH"), 1).otherwise(0)
                ).alias("CNT_LUNCH"),
                F.sum(
                    F.when(F.col("DAYPART_L1_NORM") == F.lit("DINNER"), 1).otherwise(0)
                ).alias("CNT_DINNER"),
            )
            .select(
                "PUNCHH_USER_ID",
                F.when(
                    F.col(f"ORDERS_{self.data_cutoff}D_TMP") > 0,
                    F.col("CNT_BREAKFAST").cast("double")
                    / F.col(f"ORDERS_{self.data_cutoff}D_TMP"),
                )
                .otherwise(F.lit(0.0))
                .alias("DAYPART_BREAKFAST_PCNT"),
                F.when(
                    F.col(f"ORDERS_{self.data_cutoff}D_TMP") > 0,
                    F.col("CNT_LUNCH").cast("double")
                    / F.col(f"ORDERS_{self.data_cutoff}D_TMP"),
                )
                .otherwise(F.lit(0.0))
                .alias("DAYPART_LUNCH_PCNT"),
                F.when(
                    F.col(f"ORDERS_{self.data_cutoff}D_TMP") > 0,
                    F.col("CNT_DINNER").cast("double")
                    / F.col(f"ORDERS_{self.data_cutoff}D_TMP"),
                )
                .otherwise(F.lit(0.0))
                .alias("DAYPART_DINNER_PCNT"),
            )
        )

        # Join onto existing features
        features_df = features_df.join(daypart_shares, on="PUNCHH_USER_ID", how="left")

        # Momentum and interpurchase features
        orders_0_end = orders_labeled_df.filter(F.col("BUSINESS_DATE") >= oldest_date)

        # Helper: per-user stats (count + max day) to drive defaults
        stats = orders_0_end.group_by("PUNCHH_USER_ID").agg(
            F.count(F.lit(1)).alias(f"ORDERS_{self.data_cutoff}D_BASE"),
            F.max("DAYS_SINCE_FIRST").alias(f"MAX_DSF_{self.data_cutoff}D"),
        )

        # Momentum: last 1/3 of training data
        orders_last_third = (
            orders_0_end.filter(F.col("DAYS_SINCE_FIRST") > self.recency_cutoff)
            .group_by("PUNCHH_USER_ID")
            .agg(
                F.count(F.lit(1)).alias(
                    f"ORDERS_LAST{self.data_cutoff-self.recency_cutoff}_{self.data_cutoff}D"
                )
            )
        )

        # Left-join so users with 0 orders in last X are retained; fill 0
        momentum = (
            stats.join(orders_last_third, "PUNCHH_USER_ID", "left")
            .with_column(
                f"ORDERS_LAST{self.data_cutoff-self.recency_cutoff}_{self.data_cutoff}D",
                F.coalesce(
                    F.col(
                        f"ORDERS_LAST{self.data_cutoff-self.recency_cutoff}_{self.data_cutoff}D"
                    ),
                    F.lit(0),
                ),
            )
            .with_column(
                f"LAST{self.data_cutoff-self.recency_cutoff}_SHARE_{self.data_cutoff}D",
                F.when(
                    F.col(f"ORDERS_{self.data_cutoff}D_BASE") > 0,
                    F.col(
                        f"ORDERS_LAST{self.data_cutoff-self.recency_cutoff}_{self.data_cutoff}D"
                    )
                    / F.col(f"ORDERS_{self.data_cutoff}D_BASE"),
                ).otherwise(F.lit(0.0)),
            )
            .select(
                "PUNCHH_USER_ID",
                f"ORDERS_{self.data_cutoff}D_BASE",
                f"ORDERS_LAST{self.data_cutoff-self.recency_cutoff}_{self.data_cutoff}D",
                f"LAST{self.data_cutoff-self.recency_cutoff}_SHARE_{self.data_cutoff}D",
                f"MAX_DSF_{self.data_cutoff}D",
            )
        )

        # Weekly trend slope across weeks
        wk = (
            orders_0_end.select(
                "PUNCHH_USER_ID",
                (
                    F.floor((F.col("DAYS_SINCE_FIRST") - F.lit(1)) / F.lit(7))
                    + F.lit(1)
                ).alias("WEEK_IDX"),
            )
            .group_by("PUNCHH_USER_ID", "WEEK_IDX")
            .agg(F.count(F.lit(1)).alias("ORDERS_WK"))
        )

        wk_agg = wk.group_by("PUNCHH_USER_ID").agg(
            F.count(F.lit(1)).alias("NWK"),
            F.sum("WEEK_IDX").alias("SUM_X"),
            F.sum("ORDERS_WK").alias("SUM_Y"),
            F.sum(F.col("WEEK_IDX") * F.col("WEEK_IDX")).alias("SUM_XX"),
            F.sum(F.col("WEEK_IDX") * F.col("ORDERS_WK")).alias("SUM_XY"),
        )

        wk_slope = wk_agg.select(
            "PUNCHH_USER_ID",
            F.when(
                # Need at least 2 distinct weeks; denominator must be non-zero
                (F.col("NWK") >= 2)
                & (
                    (F.col("NWK") * F.col("SUM_XX") - F.col("SUM_X") * F.col("SUM_X"))
                    != 0
                ),
                (F.col("NWK") * F.col("SUM_XY") - F.col("SUM_X") * F.col("SUM_Y"))
                / (F.col("NWK") * F.col("SUM_XX") - F.col("SUM_X") * F.col("SUM_X")),
            )
            .otherwise(F.lit(0.0))
            .alias(f"WEEKLY_SLOPE_{self.data_cutoff}D"),
        )

        # Days active (distinct order days)
        days_active = (
            orders_0_end.select("PUNCHH_USER_ID", "DAYS_SINCE_FIRST")
            .distinct()
            .group_by("PUNCHH_USER_ID")
            .agg(F.count(F.lit(1)).alias(f"DAYS_ACTIVE_{self.data_cutoff}D"))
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
            (F.col("DAYS_SINCE_FIRST") - F.lag("DAYS_SINCE_FIRST").over(win)).alias(
                "GAP_DAYS"
            ),
        )

        gaps = (
            with_gaps.filter(F.col("GAP_DAYS").is_not_null() & (F.col("GAP_DAYS") > 0))
            .group_by("PUNCHH_USER_ID")
            .agg(
                F.avg("GAP_DAYS").alias(f"INTERPURCHASE_MEAN_{self.data_cutoff}D"),
                F.stddev("GAP_DAYS").alias(f"INTERPURCHASE_STD_{self.data_cutoff}D"),
            )
            .select(
                "PUNCHH_USER_ID",
                f"INTERPURCHASE_MEAN_{self.data_cutoff}D",
                F.when(
                    F.col(f"INTERPURCHASE_MEAN_{self.data_cutoff}D") > 0,
                    F.col(f"INTERPURCHASE_STD_{self.data_cutoff}D")
                    / F.col(f"INTERPURCHASE_MEAN_{self.data_cutoff}D"),
                )
                .otherwise(F.lit(0.0))
                .alias(f"INTERPURCHASE_CV_{self.data_cutoff}D"),
            )
        )

        # Assemble + apply one-order defaults (no NULLs for 1-order users)
        new_feats_raw = (
            momentum.join(wk_slope, "PUNCHH_USER_ID", "left")
            .join(days_active, "PUNCHH_USER_ID", "left")
            .join(gaps, "PUNCHH_USER_ID", "left")
        )

        # Defaults:
        # - If ORDERS_{self.data_cutoff}D_BASE == 1:
        #   WEEKLY_SLOPE_{self.data_cutoff}D = 0
        #   DAYS_ACTIVE_{self.data_cutoff}D  = 1
        #   INTERPURCHASE_MEAN_{self.data_cutoff}D = 90
        #   INTERPURCHASE_CV_{self.data_cutoff}D   = 0
        # - Ensure ORDERS_LAST30_{self.data_cutoff}D is correctly 0/1 using MAX_DSF_{self.data_cutoff}D
        orders_last_third_expr = (
            F.when(
                (F.col(f"ORDERS_{self.data_cutoff}D_BASE") == 1)
                & (F.col(f"MAX_DSF_{self.data_cutoff}D") > F.lit(self.recency_cutoff)),
                F.lit(1),
            )
            .when(
                (F.col(f"ORDERS_{self.data_cutoff}D_BASE") == 1)
                & (F.col(f"MAX_DSF_{self.data_cutoff}D") <= F.lit(self.recency_cutoff)),
                F.lit(0),
            )
            .otherwise(
                F.col(
                    f"ORDERS_LAST{self.data_cutoff-self.recency_cutoff}_{self.data_cutoff}D"
                )
            )
        )

        last30_share_expr = F.when(
            F.col(f"ORDERS_{self.data_cutoff}D_BASE") > 0,
            orders_last_third_expr / F.col(f"ORDERS_{self.data_cutoff}D_BASE"),
        ).otherwise(F.lit(0.0))

        new_feats = new_feats_raw.with_columns(
            [
                f"WEEKLY_SLOPE_{self.data_cutoff}D",
                f"DAYS_ACTIVE_{self.data_cutoff}D",
                f"INTERPURCHASE_MEAN_{self.data_cutoff}D",
                f"INTERPURCHASE_CV_{self.data_cutoff}D",
                f"ORDERS_LAST{self.data_cutoff-self.recency_cutoff}_{self.data_cutoff}D",
                f"LAST{self.data_cutoff-self.recency_cutoff}_SHARE_{self.data_cutoff}D",
            ],
            [
                F.when(
                    F.col(f"ORDERS_{self.data_cutoff}D_BASE") == 1, F.lit(0.0)
                ).otherwise(
                    F.coalesce(F.col(f"WEEKLY_SLOPE_{self.data_cutoff}D"), F.lit(0.0))
                ),
                F.when(
                    F.col(f"ORDERS_{self.data_cutoff}D_BASE") == 1, F.lit(0)
                ).otherwise(
                    F.coalesce(F.col(f"DAYS_ACTIVE_{self.data_cutoff}D"), F.lit(0))
                ),
                F.when(
                    F.col(f"ORDERS_{self.data_cutoff}D_BASE") == 1,
                    F.lit(self.data_cutoff),
                ).otherwise(
                    F.coalesce(
                        F.col(f"INTERPURCHASE_MEAN_{self.data_cutoff}D"),
                        F.lit(self.data_cutoff),
                    )
                ),
                F.when(
                    F.col(f"ORDERS_{self.data_cutoff}D_BASE") == 1, F.lit(0.0)
                ).otherwise(
                    F.coalesce(
                        F.col(f"INTERPURCHASE_CV_{self.data_cutoff}D"), F.lit(0.0)
                    )
                ),
                orders_last_third_expr,
                last30_share_expr,
            ],
        ).drop("MAX_DSF_{self.data_cutoff}D")

        features_df = features_df.join(
            new_feats.select(
                "PUNCHH_USER_ID",
                f"ORDERS_LAST{self.data_cutoff-self.recency_cutoff}_{self.data_cutoff}D",
                f"LAST{self.data_cutoff-self.recency_cutoff}_SHARE_{self.data_cutoff}D",
                f"WEEKLY_SLOPE_{self.data_cutoff}D",
                f"DAYS_ACTIVE_{self.data_cutoff}D",
                f"INTERPURCHASE_MEAN_{self.data_cutoff}D",
                f"INTERPURCHASE_CV_{self.data_cutoff}D",
            ),
            "PUNCHH_USER_ID",
            "left",
        )

        # Exponential decay features
        T = self.data_cutoff
        ORDERS_BASE = f"ORDERS_{T}D_BASE"
        HALF_LIVES = [30, 60]  # expand as needed
        DECAY_LAMBDAS = {hl: math.log(2) / hl for hl in HALF_LIVES}

        # Base strings
        ORDERS_DECAY_COL = lambda hl: f"ORDERS_EW_DECAY_L{hl}_{T}D"
        SPEND_DECAY_COL = lambda hl: f"SPEND_EW_DECAY_L{hl}_{T}D"
        DECAY_SHARE_COL = lambda hl: f"DECAY_TO_BASE_ORDERS_L{hl}_{T}D"

        # Compute weighted sums per half-life
        decay_inputs = orders_0_end.select(
            "PUNCHH_USER_ID",
            "ORDER_TOTAL",
            F.col("DAYS_SINCE_FIRST").alias("DSF"),
            *[
                F.exp(F.lit(-DECAY_LAMBDAS[hl]) * F.col("DSF")).alias(f"W_L{hl}")
                for hl in HALF_LIVES
            ],
        )

        # Aggregate to per-user features
        agg_exprs = []
        for hl in HALF_LIVES:
            agg_exprs.append(F.sum(F.col(f"W_L{hl}")).alias(ORDERS_DECAY_COL(hl)))
            agg_exprs.append(
                F.sum(F.col("ORDER_TOTAL") * F.col(f"W_L{hl}")).alias(
                    SPEND_DECAY_COL(hl)
                )
            )

        decay_df = decay_inputs.group_by("PUNCHH_USER_ID").agg(*agg_exprs)

        # Add normalized shares vs base orders
        decay_feats = decay_df.join(stats, "PUNCHH_USER_ID", "left")

        for hl in HALF_LIVES:
            decay_feats = decay_feats.with_column(
                DECAY_SHARE_COL(hl),
                F.when(
                    F.col(ORDERS_BASE) > 0,
                    F.col(ORDERS_DECAY_COL(hl)) / F.col(ORDERS_BASE),
                ).otherwise(F.lit(0.0)),
            )

        # (Optional) keep only the columns you want to expose
        keep_cols = (
            ["PUNCHH_USER_ID"]
            + [ORDERS_DECAY_COL(hl) for hl in HALF_LIVES]
            + [SPEND_DECAY_COL(hl) for hl in HALF_LIVES]
            + [DECAY_SHARE_COL(hl) for hl in HALF_LIVES]
        )

        decay_feats = decay_feats.select(*keep_cols)

        features_df = (
            features_df
            # .join(gaps_dispersion_feats, "PUNCHH_USER_ID", "left")
            .join(decay_feats, "PUNCHH_USER_ID", "left")
        )

        # Habits and diversity features
        window_end = (
            orders_labeled_df.group_by("PUNCHH_USER_ID")
            .agg(
                F.min("FIRST_ORDER_DATE").alias("FIRST_ORDER_DATE")
            )  # min/max are equivalent here
            .select(
                "PUNCHH_USER_ID",
                F.dateadd(
                    "day", F.lit(self.data_cutoff - 1), F.col("FIRST_ORDER_DATE")
                ).alias(f"WINDOW_END_{self.data_cutoff}D"),
            )
        )

        # 2) Last order date within the first 90 days
        last_order = orders_0_end.group_by("PUNCHH_USER_ID").agg(
            F.max("BUSINESS_DATE").alias(f"LAST_ORDER_DATE_{self.data_cutoff}D")
        )

        # 3) DAYS_SINCE_LAST_ORDER_{self.data_cutoff}D = days from last {self.data_cutoff}D order to the window end
        days_since_last = last_order.join(
            window_end, on="PUNCHH_USER_ID", how="inner"
        ).select(
            "PUNCHH_USER_ID",
            F.greatest(
                F.lit(0),
                F.datediff(
                    "day",
                    F.col(f"LAST_ORDER_DATE_{self.data_cutoff}D"),
                    F.current_date(),
                ),
            ).alias(f"DAYS_SINCE_LAST_ORDER_{self.data_cutoff}D"),
        )

        # Longest run of consecutive active days in the {self.data_cutoff}D window.
        w_user_day = Window.partition_by("PUNCHH_USER_ID").order_by("DAYS_SINCE_FIRST")

        distinct_days = (
            orders_0_end.select("PUNCHH_USER_ID", "DAYS_SINCE_FIRST")
            .distinct()
            .with_column("RN", F.row_number().over(w_user_day))
            .with_column("CONSEC_GRP", F.col("DAYS_SINCE_FIRST") - F.col("RN"))
        )

        streaks = distinct_days.group_by("PUNCHH_USER_ID", "CONSEC_GRP").agg(
            F.count(F.lit(1)).alias("STREAK_LEN")
        )

        consecutive_streak_max = streaks.group_by("PUNCHH_USER_ID").agg(
            F.max("STREAK_LEN").alias("CONSECUTIVE_ORDER_STREAK_MAX")
        )

        # Share of orders placed on Saturday/Sunday within the {self.data_cutoff}D window.
        weekend_pcnt = orders_0_end.group_by("PUNCHH_USER_ID").agg(
            F.avg(
                F.when(
                    F.dayofweek(F.col("BUSINESS_DATE")).isin([6, 7]), F.lit(1)
                ).otherwise(F.lit(0))
            ).alias("WEEKEND_ORDER_PCNT")
        )
        dp_counts = orders_0_end.group_by("PUNCHH_USER_ID", "DAYPART_LEVEL1").agg(
            F.count(F.lit(1)).alias("CNT")
        )
        dp_totals = dp_counts.group_by("PUNCHH_USER_ID").agg(
            F.sum("CNT").alias("TOTAL_CNT")
        )

        # Join, compute p_i^2, then aggregate
        dp_pi2 = (
            dp_counts.join(dp_totals, on="PUNCHH_USER_ID", how="inner")
            .with_column("P_SQ", F.pow(F.col("CNT") / F.col("TOTAL_CNT"), F.lit(2)))
            .group_by("PUNCHH_USER_ID")
            .agg((F.lit(1) - F.sum("P_SQ")).alias("DAYPART_DIVERSITY_SCORE"))
        )

        features_habits = (
            days_since_last.join(
                consecutive_streak_max, on="PUNCHH_USER_ID", how="left"
            )
            .join(weekend_pcnt, on="PUNCHH_USER_ID", how="left")
            .join(dp_pi2, on="PUNCHH_USER_ID", how="left")
        )
        features_df = features_df.join(features_habits, "PUNCHH_USER_ID", "left")
        # Category diversity features

        txn_keys = orders_labeled_df.select("TRANSACTION_KEY").distinct().cache_result()

        # Line-item grain with category fields, filtered to valid transactions
        txn_items = transactions_w_menu_counts.join(
            txn_keys, ["TRANSACTION_KEY"], "left_semi"
        ).select(
            "TRANSACTION_KEY", "MENU_ITEM_ID", "MASTER_DESCRIPTION", "CATEGORY_DESC"
        )

        cat_clean = F.upper(
            F.when(
                F.trim(F.col("CATEGORY_DESC")).is_null()
                | (F.trim(F.col("CATEGORY_DESC")) == F.lit("")),
                F.when(
                    F.trim(F.col("MASTER_DESCRIPTION")).is_null()
                    | (F.trim(F.col("MASTER_DESCRIPTION")) == F.lit("")),
                    F.lit("UNKNOWN"),
                ).otherwise(F.trim(F.col("MASTER_DESCRIPTION"))),
            ).otherwise(F.trim(F.col("CATEGORY_DESC")))
        ).alias("CATEGORY")
        txn_items_clean = txn_items.select("TRANSACTION_KEY", "MENU_ITEM_ID", cat_clean)
        txn_counts = txn_items_clean.group_by("TRANSACTION_KEY").agg(
            F.count(F.lit(1)).alias("N_ITEMS_IN_TXN"),
            F.count_distinct("CATEGORY").alias("N_CATEGORIES_IN_TXN"),
        )

        # Bring those counts back to orders for user/time context
        orders_with_counts = (
            orders_labeled_df.join(txn_counts, ["TRANSACTION_KEY"], "left")
            .with_column(
                "N_ITEMS_IN_TXN", F.coalesce(F.col("N_ITEMS_IN_TXN"), F.lit(1))
            )
            .with_column(
                "N_CATEGORIES_IN_TXN",
                F.coalesce(F.col("N_CATEGORIES_IN_TXN"), F.lit(1)),
            )
        )

        items_per_txn = (
            orders_with_counts.filter(F.col("DAYS_SINCE_FIRST") <= self.data_cutoff)
            .group_by("PUNCHH_USER_ID")
            .agg(
                F.avg("N_ITEMS_IN_TXN").alias(f"AVG_ITEMS_PER_TXN_{self.data_cutoff}D"),
                F.avg("N_CATEGORIES_IN_TXN").alias(
                    f"AVG_CATEGORIES_PER_TXN_{self.data_cutoff}D"
                ),
            )
        )

        features_df = features_df.join(items_per_txn, on="PUNCHH_USER_ID", how="left")

        # {self.data_cutoff}D user-category rows
        items = (
            txn_items_clean.join(
                orders_labeled_df.select(
                    "TRANSACTION_KEY", "PUNCHH_USER_ID", "DAYS_SINCE_FIRST"
                ),
                ["TRANSACTION_KEY"],
                "inner",
            )
            .filter(F.col("DAYS_SINCE_FIRST") <= self.data_cutoff)
            .select("PUNCHH_USER_ID", "CATEGORY")
        )

        # Count of each CATEGORY per user
        user_cat_counts = items.group_by("PUNCHH_USER_ID", "CATEGORY").agg(
            F.count(F.lit(1)).alias("CNT_CAT")
        )

        # Totals per user
        user_cat_totals = user_cat_counts.group_by("PUNCHH_USER_ID").agg(
            F.sum("CNT_CAT").alias(f"TOTAL_ITEMS_{self.data_cutoff}D"),
            F.count_distinct("CATEGORY").alias(
                f"UNIQUE_CATEGORIES_{self.data_cutoff}D"
            ),
        )

        # Shares per category and entropy components
        user_cat_stats = user_cat_counts.join(
            user_cat_totals, ["PUNCHH_USER_ID"], "inner"
        ).select(
            "PUNCHH_USER_ID",
            "CATEGORY",
            "CNT_CAT",
            f"TOTAL_ITEMS_{self.data_cutoff}D",
            f"UNIQUE_CATEGORIES_{self.data_cutoff}D",
            (
                F.col("CNT_CAT").cast("double")
                / F.col(f"TOTAL_ITEMS_{self.data_cutoff}D")
            ).alias("P_CAT"),
        )

        category_features = (
            user_cat_stats.group_by("PUNCHH_USER_ID")
            .agg(
                # top category share
                F.max("P_CAT").alias(f"TOP_CATEGORY_SHARE_{self.data_cutoff}D"),
                # entropy part: -Σ p ln p  (sum p*ln p, then negate)
                F.sum(
                    F.when(
                        F.col("P_CAT") > 0, F.col("P_CAT") * F.ln(F.col("P_CAT"))
                    ).otherwise(F.lit(0.0))
                ).alias("SUM_P_LNP"),
                F.max(f"UNIQUE_CATEGORIES_{self.data_cutoff}D").alias(
                    f"UNIQUE_CATEGORIES_{self.data_cutoff}D"
                ),
                F.max(f"TOTAL_ITEMS_{self.data_cutoff}D").alias(
                    f"TOTAL_ITEMS_{self.data_cutoff}D"
                ),
            )
            .select(
                "PUNCHH_USER_ID",
                f"UNIQUE_CATEGORIES_{self.data_cutoff}D",
                f"TOTAL_ITEMS_{self.data_cutoff}D",
                f"TOP_CATEGORY_SHARE_{self.data_cutoff}D",
                # normalize entropy by ln(U) to get 0..1; handle degenerate U<=1
                F.when(
                    F.col(f"UNIQUE_CATEGORIES_{self.data_cutoff}D") > 1,
                    (-1.0)
                    * F.col("SUM_P_LNP")
                    / F.ln(
                        F.col(f"UNIQUE_CATEGORIES_{self.data_cutoff}D").cast("double")
                    ),
                )
                .otherwise(F.lit(0.0))
                .alias(f"CATEGORY_DIVERSITY_SCORE_{self.data_cutoff}D"),
            )
        )

        # All users with at least one order in first 90 days
        users = (
            orders_labeled_df.filter(F.col("BUSINESS_DATE") >= oldest_date)
            .select("PUNCHH_USER_ID")
            .distinct()
        )

        # Ensure defaults for missing rows:
        # UNIQUE_CATEGORIES_{self.data_cutoff}D=1, TOTAL_ITEMS_{self.data_cutoff}D=1, TOP_CATEGORY_SHARE_{self.data_cutoff}D=1.0, DIVERSITY=0.0
        category_features_filled = users.join(
            category_features, ["PUNCHH_USER_ID"], "left"
        ).select(
            "PUNCHH_USER_ID",
            F.coalesce(F.col(f"UNIQUE_CATEGORIES_{self.data_cutoff}D"), F.lit(1)).alias(
                f"UNIQUE_CATEGORIES_{self.data_cutoff}D"
            ),
            F.coalesce(F.col(f"TOTAL_ITEMS_{self.data_cutoff}D"), F.lit(1)).alias(
                f"TOTAL_ITEMS_{self.data_cutoff}D"
            ),
            F.coalesce(
                F.col(f"TOP_CATEGORY_SHARE_{self.data_cutoff}D"), F.lit(1.0)
            ).alias(f"TOP_CATEGORY_SHARE_{self.data_cutoff}D"),
            F.coalesce(
                F.col(f"CATEGORY_DIVERSITY_SCORE_{self.data_cutoff}D"), F.lit(0.0)
            ).alias(f"CATEGORY_DIVERSITY_SCORE_{self.data_cutoff}D"),
        )

        features_df = features_df.join(
            category_features_filled, on="PUNCHH_USER_ID", how="left"
        )
        # Channel features
        chan = orders_labeled_df.filter(F.col("BUSINESS_DATE") >= oldest_date).select(
            "PUNCHH_USER_ID", "ORDER_CHANNEL_NAME"
        )

        # Counts per user by channel
        chan_counts = chan.group_by("PUNCHH_USER_ID").agg(
            F.count(F.lit(1)).alias(f"ORDERS_{self.data_cutoff}D_CHAN_TMP"),
            F.sum(
                F.when(
                    F.col("ORDER_CHANNEL_NAME") == F.lit("Digital First Party"), 1
                ).otherwise(0)
            ).alias("CNT_DIGITAL_FIRST"),
            F.sum(
                F.when(
                    F.col("ORDER_CHANNEL_NAME") == F.lit("Digital Third Party"), 1
                ).otherwise(0)
            ).alias("CNT_DIGITAL_THIRD"),
            F.sum(
                F.when(F.col("ORDER_CHANNEL_NAME") == F.lit("Drive Thru"), 1).otherwise(
                    0
                )
            ).alias("CNT_DRIVE_THRU"),
            F.sum(
                F.when(
                    F.col("ORDER_CHANNEL_NAME") == F.lit("In Restaurant"), 1
                ).otherwise(0)
            ).alias("CNT_IN_RESTAURANT"),
            F.count_distinct("ORDER_CHANNEL_NAME").alias(
                f"CHANNELS_USED_{self.data_cutoff}D"
            ),
        )

        # Helpers
        def safe_share(cnt_col: str):
            return F.when(
                F.col(f"ORDERS_{self.data_cutoff}D_CHAN_TMP") > 0,
                F.col(cnt_col).cast("double")
                / F.col(f"ORDERS_{self.data_cutoff}D_CHAN_TMP"),
            ).otherwise(F.lit(0.0))

        def plnp(cnt_col: str):
            p = F.when(
                F.col(cnt_col) > 0,
                F.col(cnt_col).cast("double")
                / F.col(f"ORDERS_{self.data_cutoff}D_CHAN_TMP"),
            ).otherwise(F.lit(0.0))
            return F.when(p > 0, p * F.ln(p)).otherwise(F.lit(0.0))

        # Shares + normalized entropy (0..1). Entropy is 0 if only one channel used.
        chan_features = chan_counts.select(
            "PUNCHH_USER_ID",
            safe_share("CNT_DIGITAL_FIRST").alias(
                f"DIGITAL_FIRST_PARTY_PCNT_{self.data_cutoff}D"
            ),
            safe_share("CNT_DIGITAL_THIRD").alias(
                f"DIGITAL_THIRD_PARTY_PCNT_{self.data_cutoff}D"
            ),
            safe_share("CNT_DRIVE_THRU").alias(f"DRIVE_THRU_PCNT_{self.data_cutoff}D"),
            safe_share("CNT_IN_RESTAURANT").alias(
                f"IN_RESTAURANT_PCNT_{self.data_cutoff}D"
            ),
            F.col(f"CHANNELS_USED_{self.data_cutoff}D"),
            (
                F.when(
                    F.col(f"CHANNELS_USED_{self.data_cutoff}D") > 1,
                    (-1.0)
                    * (
                        plnp("CNT_DIGITAL_FIRST")
                        + plnp("CNT_DIGITAL_THIRD")
                        + plnp("CNT_DRIVE_THRU")
                        + plnp("CNT_IN_RESTAURANT")
                    )
                    / F.ln(F.col(f"CHANNELS_USED_{self.data_cutoff}D").cast("double")),
                ).otherwise(F.lit(0.0))
            ).alias(f"CHANNEL_DIVERSITY_SCORE_{self.data_cutoff}D"),
        )

        features_df = features_df.join(chan_features, on="PUNCHH_USER_ID", how="left")
        features_df = features_df.filter(F.col(f"ORDERS_{self.data_cutoff}D") > 0)
        # Loyalty tiering
        features_df = features_df.with_column(
            f"CURRENT_LOYALTY_TIER_{self.data_cutoff}D",
            F.when(
                (F.col(f"ORDERS_{self.data_cutoff}D") <= 1), "Dormants/One-and-Dones"
            )
            .when(
                (F.col(f"ORDERS_{self.data_cutoff}D") >= 2)
                & (F.col(f"ORDERS_{self.data_cutoff}D") <= 7),
                "Potential Loyalists",
            )
            .when(
                (F.col(f"ORDERS_{self.data_cutoff}D") >= 8)
                & (F.col(f"ORDERS_{self.data_cutoff}D") <= 17),
                "Loyalists",
            )
            .when(
                (F.col(f"ORDERS_{self.data_cutoff}D") >= 18)
                & (F.col(f"ORDERS_{self.data_cutoff}D") <= 32),
                "Super Loyalists",
            )
            .when(F.col(f"ORDERS_{self.data_cutoff}D") >= 33, "Super Duper Loyalists")
            .otherwise("Dormants/One-and-Dones"),
        )
        features_df = features_df.to_pandas()
        return features_df

    def compute_features_df_new_members(self, buffer_chunk_days: int = 30) -> DataFrame:
        """Compute features for users who joined recently and received new member offers.

        Parameters
        ----------
        buffer_chunk_days : int, optional
            Buffer window to group new users as a cohort (i.e everyone who joined within 30 days of the data cutoff), by default 30

        Returns
        -------
        DataFrame
            DataFrame containing computed features for new members.
        """
        df = self.raw_df
        current_date = datetime.now()
        # eg 120 days ago
        begin_start_date = current_date - timedelta(
            days=(self.data_cutoff + buffer_chunk_days)
        )
        # eg 90 days ago
        end_start_date = current_date - timedelta(days=self.data_cutoff)
        # Get all orders from sales order extended and limit to people who made their first order within the period and also got offered new joiner offers
        order_lines_df = df.select(
            "PUNCHH_USER_ID",
            "SALES_ORDER_EXTENDED_KEY",
            "BUSINESS_DATE",
            "DAYPART_LEVEL1",
            "TRANSACTION_KEY",
            "ORDER_CHANNEL_NAME",
            F.coalesce(F.col("NET_FOOD_SALES_AMOUNT"), F.lit(0)).alias("ORDER_TOTAL"),
            F.coalesce(F.col("DISCOUNT_AMOUNT"), F.lit(0)).alias("DISCOUNT_AMOUNT"),
            F.coalesce(F.col("REDEMPTION_AMOUNT"), F.lit(0)).alias("REDEMPTION_AMOUNT"),
            F.coalesce(F.col("REDEMPTION_COUNT"), F.lit(0)).alias("REDEMPTION_COUNT"),
        )
        offer_redemption_df = self.session.table(
            f"{self.database}.{self.reporting}.OFFER_REDEMPTION"
        )
        offer_redemption_df = offer_redemption_df.filter(
            F.col("BRAND_NAME").isin([self.brand])
        )
        offer_redemption_df = offer_redemption_df.filter(
            F.col("PUNCHH_USER_ID").is_not_null()
        )
        offer_redemption_df = offer_redemption_df.filter(
            ~(F.col("EA_CAMPAIGN_NAME").like("%Daily%"))
        )
        offer_redemption_df = offer_redemption_df.filter(
            (F.col("OFFER_DATE") >= begin_start_date)
            & (F.col("OFFER_DATE") <= end_start_date)
            & (F.col("EA_CAMPAIGN_TYPE") == "SignupCampaign")
        )
        first_orders_df = order_lines_df.group_by("PUNCHH_USER_ID").agg(
            F.min("BUSINESS_DATE").alias("FIRST_ORDER_DATE")
        )
        first_orders_df = first_orders_df.filter(
            (F.col("FIRST_ORDER_DATE") <= end_start_date)
            & (F.col("FIRST_ORDER_DATE") >= begin_start_date)
        )
        orders_labeled_df = order_lines_df.join(
            first_orders_df, on="PUNCHH_USER_ID", how="inner"
        ).with_column(
            "DAYS_SINCE_FIRST",
            F.datediff("day", F.col("FIRST_ORDER_DATE"), F.col("BUSINESS_DATE")),
        )
        valid_ids = offer_redemption_df.select("PUNCHH_USER_ID").distinct()
        orders_labeled_df = orders_labeled_df.filter(
            F.col("PUNCHH_USER_ID").isin(valid_ids)
        )
        menu_item_df = self.session.table(
            f"{self.database}.{self.dim}.MENU_ITEM"
        ).select("MENU_ITEM_ID", "MASTER_DESCRIPTION", "MENU_ITEM_KEY", "CATEGORY_DESC")
        sales_order_df = self.session.table(
            f"{self.database}.{self.fact}.SALES_ORDER_ITEM"
        ).select("TRANSACTION_KEY", "MENU_ITEM_ID", "CALENDAR_KEY")
        category_types = [
            "FRIES & SIDES",
            "MISC",
            "BURGERS",
            "BREAKFAST OTHER",
            "DUAL BRAND",
            "L/D VALUE",
            "CHICKEN TENDERS",
            "BURRITOS & SANDWICHES",
            "DESSERTS",
            "PLATTERS",
            "BOWLS & BNG",
            "L/D SPECIALTY ENTREES",
            "OTHER BISCUITS",
            "DRINKS",
            "BREAKFAST SIDES",
            "L/D OTHER",
            "CHICKEN SANDWICHES",
            "CORE EDV BISCUITS",
        ]

        transactions_w_menu_counts = (
            sales_order_df.join(menu_item_df, ["MENU_ITEM_ID"], "inner")
            .select(
                "TRANSACTION_KEY", "MENU_ITEM_ID", "MASTER_DESCRIPTION", "CATEGORY_DESC"
            )
            .filter(F.col("CATEGORY_DESC").isin(category_types))
        )
        # General aggregate features within the first self.data_cutoff days for each user
        features_df = orders_labeled_df.group_by("PUNCHH_USER_ID").agg(
            F.sum(
                F.when(
                    F.col("DAYS_SINCE_FIRST") <= self.data_cutoff, F.col("ORDER_TOTAL")
                ).otherwise(0)
            ).alias(f"SPEND_{self.data_cutoff}D"),
            F.sum(
                F.when(
                    F.col("DAYS_SINCE_FIRST") <= self.data_cutoff, F.lit(1)
                ).otherwise(0)
            ).alias(f"ORDERS_{self.data_cutoff}D"),
            F.avg(
                F.when(
                    F.col("DAYS_SINCE_FIRST") <= self.data_cutoff, F.col("ORDER_TOTAL")
                )
            ).alias(f"AVG_TICKET_{self.data_cutoff}D"),
            F.sum(
                F.when(
                    F.col("DAYS_SINCE_FIRST") <= self.data_cutoff,
                    F.col("REDEMPTION_AMOUNT"),
                ).otherwise(0)
            ).alias(f"REDEMPTION_{self.data_cutoff}D"),
            F.sum(
                F.when(
                    F.col("DAYS_SINCE_FIRST") <= self.data_cutoff,
                    F.col("REDEMPTION_COUNT"),
                ).otherwise(0)
            ).alias(f"REDEMPTION_COUNT_{self.data_cutoff}D"),
            F.avg(
                F.when(
                    F.col("DAYS_SINCE_FIRST") <= self.data_cutoff,
                    F.col("REDEMPTION_AMOUNT"),
                )
            ).alias(f"AVG_REDEMPTION_{self.data_cutoff}D"),
            F.when(
                F.col(f"SPEND_{self.data_cutoff}D") > 0,
                F.col(f"REDEMPTION_{self.data_cutoff}D")
                / (
                    F.col(f"SPEND_{self.data_cutoff}D")
                    + F.col(f"REDEMPTION_{self.data_cutoff}D")
                ),
            )
            .otherwise(0)
            .alias(f"SHARE_OF_SPEND_REDEEMED_{self.data_cutoff}D"),
            (F.col(f"ORDERS_{self.data_cutoff}D") / F.lit(self.data_cutoff)).alias(
                f"ORDERS_PER_DAY_{self.data_cutoff}D"
            ),
        )

        # Offer redemption features
        offer_redemption_training_df = self.session.table(
            f"{self.database}.{self.reporting}.OFFER_REDEMPTION"
        ).filter((F.col("BRAND_NAME") == self.brand))
        first_with_end = first_orders_df.with_column(
            "WINDOW_END",
            F.dateadd("day", F.lit(self.data_cutoff), F.col("FIRST_ORDER_DATE")),
        )
        joined = offer_redemption_training_df.join(
            first_with_end, "PUNCHH_USER_ID", "left"
        ).with_column(
            "CALENDAR_DATE",
            F.to_date(F.col("CALENDAR_KEY_OFFER").cast("string"), F.lit("YYYYMMDD")),
        )

        # Filter to inclusive window [FIRST_ORDER_DATE, WINDOW_END]
        filtered = joined.filter(
            (F.col("CALENDAR_DATE") >= F.col("FIRST_ORDER_DATE"))
            & (F.col("CALENDAR_DATE") <= F.col("WINDOW_END"))
        )
        offer_redemption_training_df = filtered.drop("CALENDAR_DATE", "WINDOW_END")
        # Count offers shown (not redeemed)
        offer_counts_df = (
            offer_redemption_training_df.filter(~F.col("IS_REDEEMED"))
            .group_by("PUNCHH_USER_ID")
            .agg(F.count("CAMPAIGN_ID").alias("OFFERS_SHOWN"))
        )

        # Count offers redeemed
        redemption_counts_df = (
            offer_redemption_training_df.filter(F.col("IS_REDEEMED"))
            .group_by("PUNCHH_USER_ID")
            .agg(
                F.count("CAMPAIGN_ID").alias(f"OFFER_ACCEPT_COUNT_{self.data_cutoff}D")
            )
        )

        # Outer join to preserve all users
        user_offer_df_training = (
            offer_counts_df.join(redemption_counts_df, [
                                 "PUNCHH_USER_ID"], "outer")
            # Fill missing counts with 0
            .fillna({"OFFERS_SHOWN": 0, f"OFFER_ACCEPT_COUNT_{self.data_cutoff}D": 0})
            # Compute ratio safely (avoid divide-by-zero)
            .with_column(
                f"OFFER_ACCEPT_RATIO_{self.data_cutoff}D",
                F.when(
                    F.col("OFFERS_SHOWN") > 0,
                    F.col(f"OFFER_ACCEPT_COUNT_{self.data_cutoff}D")
                    / F.col("OFFERS_SHOWN"),
                ).otherwise(0),
            )
        )
        features_df = features_df.join(
            user_offer_df_training.select(
                ["PUNCHH_USER_ID", f"OFFER_ACCEPT_RATIO_{self.data_cutoff}D"]
            ),
            on="PUNCHH_USER_ID",
            how="left",
        )

        # Daypart order shares within first self.data_cutoff days
        daypart_shares = (
            orders_labeled_df.filter(F.col("DAYS_SINCE_FIRST") <= self.data_cutoff)
            .select(
                "PUNCHH_USER_ID",
                F.upper(F.col("DAYPART_LEVEL1")).alias("DAYPART_L1_NORM"),
            )
            .group_by("PUNCHH_USER_ID")
            .agg(
                # total orders in 0–90d
                F.count(F.lit(1)).alias(f"ORDERS_{self.data_cutoff}D_TMP"),
                # counts by daypart (only these three)
                F.sum(
                    F.when(F.col("DAYPART_L1_NORM") == F.lit("BREAKFAST"), 1).otherwise(
                        0
                    )
                ).alias("CNT_BREAKFAST"),
                F.sum(
                    F.when(F.col("DAYPART_L1_NORM") == F.lit("LUNCH"), 1).otherwise(0)
                ).alias("CNT_LUNCH"),
                F.sum(
                    F.when(F.col("DAYPART_L1_NORM") == F.lit("DINNER"), 1).otherwise(0)
                ).alias("CNT_DINNER"),
            )
            .select(
                "PUNCHH_USER_ID",
                F.when(
                    F.col(f"ORDERS_{self.data_cutoff}D_TMP") > 0,
                    F.col("CNT_BREAKFAST").cast("double")
                    / F.col(f"ORDERS_{self.data_cutoff}D_TMP"),
                )
                .otherwise(F.lit(0.0))
                .alias("DAYPART_BREAKFAST_PCNT"),
                F.when(
                    F.col(f"ORDERS_{self.data_cutoff}D_TMP") > 0,
                    F.col("CNT_LUNCH").cast("double")
                    / F.col(f"ORDERS_{self.data_cutoff}D_TMP"),
                )
                .otherwise(F.lit(0.0))
                .alias("DAYPART_LUNCH_PCNT"),
                F.when(
                    F.col(f"ORDERS_{self.data_cutoff}D_TMP") > 0,
                    F.col("CNT_DINNER").cast("double")
                    / F.col(f"ORDERS_{self.data_cutoff}D_TMP"),
                )
                .otherwise(F.lit(0.0))
                .alias("DAYPART_DINNER_PCNT"),
            )
        )

        features_df = features_df.join(daypart_shares, on="PUNCHH_USER_ID", how="left")

        # Momentum and interpurchase features within first self.data_cutoff days
        orders_0_end = orders_labeled_df.filter(
            F.col("DAYS_SINCE_FIRST") <= self.data_cutoff
        )

        stats = orders_0_end.group_by("PUNCHH_USER_ID").agg(
            F.count(F.lit(1)).alias(f"ORDERS_{self.data_cutoff}D_BASE"),
            F.max("DAYS_SINCE_FIRST").alias(f"MAX_DSF_{self.data_cutoff}D"),
        )

        orders_last_third = (
            orders_0_end.filter(F.col("DAYS_SINCE_FIRST")
                                > self.recency_cutoff)
            .group_by("PUNCHH_USER_ID")
            .agg(
                F.count(F.lit(1)).alias(
                    f"ORDERS_LAST{self.data_cutoff-self.recency_cutoff}_{self.data_cutoff}D"
                )
            )
        )

        momentum = (
            stats.join(orders_last_third, "PUNCHH_USER_ID", "left")
            .with_column(
                f"ORDERS_LAST{self.data_cutoff-self.recency_cutoff}_{self.data_cutoff}D",
                F.coalesce(
                    F.col(
                        f"ORDERS_LAST{self.data_cutoff-self.recency_cutoff}_{self.data_cutoff}D"
                    ),
                    F.lit(0),
                ),
            )
            .with_column(
                f"LAST{self.data_cutoff-self.recency_cutoff}_SHARE_{self.data_cutoff}D",
                F.when(
                    F.col(f"ORDERS_{self.data_cutoff}D_BASE") > 0,
                    F.col(
                        f"ORDERS_LAST{self.data_cutoff-self.recency_cutoff}_{self.data_cutoff}D"
                    )
                    / F.col(f"ORDERS_{self.data_cutoff}D_BASE"),
                ).otherwise(F.lit(0.0)),
            )
            .select(
                "PUNCHH_USER_ID",
                f"ORDERS_{self.data_cutoff}D_BASE",
                f"ORDERS_LAST{self.data_cutoff-self.recency_cutoff}_{self.data_cutoff}D",
                f"LAST{self.data_cutoff-self.recency_cutoff}_SHARE_{self.data_cutoff}D",
                f"MAX_DSF_{self.data_cutoff}D",
            )
        )

        wk = (
            orders_0_end.select(
                "PUNCHH_USER_ID",
                (
                    F.floor((F.col("DAYS_SINCE_FIRST") - F.lit(1)) / F.lit(7))
                    + F.lit(1)
                ).alias("WEEK_IDX"),
            )
            .group_by("PUNCHH_USER_ID", "WEEK_IDX")
            .agg(F.count(F.lit(1)).alias("ORDERS_WK"))
        )

        wk_agg = wk.group_by("PUNCHH_USER_ID").agg(
            F.count(F.lit(1)).alias("NWK"),
            F.sum("WEEK_IDX").alias("SUM_X"),
            F.sum("ORDERS_WK").alias("SUM_Y"),
            F.sum(F.col("WEEK_IDX") * F.col("WEEK_IDX")).alias("SUM_XX"),
            F.sum(F.col("WEEK_IDX") * F.col("ORDERS_WK")).alias("SUM_XY"),
        )

        wk_slope = wk_agg.select(
            "PUNCHH_USER_ID",
            F.when(
                # Need at least 2 distinct weeks; denominator must be non-zero
                (F.col("NWK") >= 2)
                & (
                    (F.col("NWK") * F.col("SUM_XX") - F.col("SUM_X") * F.col("SUM_X"))
                    != 0
                ),
                (F.col("NWK") * F.col("SUM_XY") - F.col("SUM_X") * F.col("SUM_Y"))
                / (F.col("NWK") * F.col("SUM_XX") - F.col("SUM_X") * F.col("SUM_X")),
            )
            .otherwise(F.lit(0.0))
            .alias(f"WEEKLY_SLOPE_{self.data_cutoff}D"),
        )

        days_active = (
            orders_0_end.select("PUNCHH_USER_ID", "DAYS_SINCE_FIRST")
            .distinct()
            .group_by("PUNCHH_USER_ID")
            .agg(F.count(F.lit(1)).alias(f"DAYS_ACTIVE_{self.data_cutoff}D"))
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
            (F.col("DAYS_SINCE_FIRST") - F.lag("DAYS_SINCE_FIRST").over(win)).alias(
                "GAP_DAYS"
            ),
        )

        gaps = (
            with_gaps.filter(F.col("GAP_DAYS").is_not_null() & (F.col("GAP_DAYS") > 0))
            .group_by("PUNCHH_USER_ID")
            .agg(
                F.avg("GAP_DAYS").alias(
                    f"INTERPURCHASE_MEAN_{self.data_cutoff}D"),
                F.stddev("GAP_DAYS").alias(
                    f"INTERPURCHASE_STD_{self.data_cutoff}D"),
            )
            .select(
                "PUNCHH_USER_ID",
                f"INTERPURCHASE_MEAN_{self.data_cutoff}D",
                F.when(
                    F.col(f"INTERPURCHASE_MEAN_{self.data_cutoff}D") > 0,
                    F.col(f"INTERPURCHASE_STD_{self.data_cutoff}D")
                    / F.col(f"INTERPURCHASE_MEAN_{self.data_cutoff}D"),
                )
                .otherwise(F.lit(0.0))
                .alias(f"INTERPURCHASE_CV_{self.data_cutoff}D"),
            )
        )

        new_feats_raw = (
            momentum.join(wk_slope, "PUNCHH_USER_ID", "left")
            .join(days_active, "PUNCHH_USER_ID", "left")
            .join(gaps, "PUNCHH_USER_ID", "left")
        )

        # Defaults:
        # - If ORDERS_{self.data_cutoff}D_BASE == 1:
        #   WEEKLY_SLOPE_{self.data_cutoff}D = 0
        #   DAYS_ACTIVE_{self.data_cutoff}D  = 1
        #   INTERPURCHASE_MEAN_{self.data_cutoff}D = 90
        #   INTERPURCHASE_CV_{self.data_cutoff}D   = 0
        # - Ensure ORDERS_LAST30_{self.data_cutoff}D is correctly 0/1 using MAX_DSF_{self.data_cutoff}D
        orders_last_third_expr = (
            F.when(
                (F.col(f"ORDERS_{self.data_cutoff}D_BASE") == 1)
                & (F.col(f"MAX_DSF_{self.data_cutoff}D") > F.lit(self.recency_cutoff)),
                F.lit(1),
            )
            .when(
                (F.col(f"ORDERS_{self.data_cutoff}D_BASE") == 1)
                & (F.col(f"MAX_DSF_{self.data_cutoff}D") <= F.lit(self.recency_cutoff)),
                F.lit(0),
            )
            .otherwise(
                F.col(
                    f"ORDERS_LAST{self.data_cutoff-self.recency_cutoff}_{self.data_cutoff}D"
                )
            )
        )

        last30_share_expr = F.when(
            F.col(f"ORDERS_{self.data_cutoff}D_BASE") > 0,
            orders_last_third_expr / F.col(f"ORDERS_{self.data_cutoff}D_BASE"),
        ).otherwise(F.lit(0.0))

        new_feats = new_feats_raw.with_columns(
            [
                f"WEEKLY_SLOPE_{self.data_cutoff}D",
                f"DAYS_ACTIVE_{self.data_cutoff}D",
                f"INTERPURCHASE_MEAN_{self.data_cutoff}D",
                f"INTERPURCHASE_CV_{self.data_cutoff}D",
                f"ORDERS_LAST{self.data_cutoff-self.recency_cutoff}_{self.data_cutoff}D",
                f"LAST{self.data_cutoff-self.recency_cutoff}_SHARE_{self.data_cutoff}D",
            ],
            [
                F.when(
                    F.col(f"ORDERS_{self.data_cutoff}D_BASE") == 1, F.lit(0.0)
                ).otherwise(
                    F.coalesce(F.col(f"WEEKLY_SLOPE_{self.data_cutoff}D"), F.lit(0.0))
                ),
                F.when(
                    F.col(f"ORDERS_{self.data_cutoff}D_BASE") == 1, F.lit(1)
                ).otherwise(
                    F.coalesce(F.col(f"DAYS_ACTIVE_{self.data_cutoff}D"), F.lit(0))
                ),
                F.when(
                    F.col(f"ORDERS_{self.data_cutoff}D_BASE") == 1, F.lit(90.0)
                ).otherwise(
                    F.coalesce(
                        F.col(f"INTERPURCHASE_MEAN_{self.data_cutoff}D"), F.lit(90.0)
                    )
                ),
                F.when(
                    F.col(f"ORDERS_{self.data_cutoff}D_BASE") == 1, F.lit(0.0)
                ).otherwise(
                    F.coalesce(
                        F.col(f"INTERPURCHASE_CV_{self.data_cutoff}D"), F.lit(0.0)
                    )
                ),
                orders_last_third_expr,
                last30_share_expr,
            ],
        ).drop("MAX_DSF_{self.data_cutoff}D")

        features_df = features_df.join(
            new_feats.select(
                "PUNCHH_USER_ID",
                f"ORDERS_LAST{self.data_cutoff-self.recency_cutoff}_{self.data_cutoff}D",
                f"LAST{self.data_cutoff-self.recency_cutoff}_SHARE_{self.data_cutoff}D",
                f"WEEKLY_SLOPE_{self.data_cutoff}D",
                f"DAYS_ACTIVE_{self.data_cutoff}D",
                f"INTERPURCHASE_MEAN_{self.data_cutoff}D",
                f"INTERPURCHASE_CV_{self.data_cutoff}D",
            ),
            "PUNCHH_USER_ID",
            "left",
        )

        # Exponential decay features
        T = self.data_cutoff
        ORDERS_BASE = f"ORDERS_{T}D_BASE"
        HALF_LIVES = [30, 60]  # expand as needed
        # Precompute lambdas in Python, inject as literals into expressions
        DECAY_LAMBDAS = {hl: math.log(2) / hl for hl in HALF_LIVES}

        # Base strings
        ORDERS_DECAY_COL = lambda hl: f"ORDERS_EW_DECAY_L{hl}_{T}D"
        SPEND_DECAY_COL = lambda hl: f"SPEND_EW_DECAY_L{hl}_{T}D"
        DECAY_SHARE_COL = lambda hl: f"DECAY_TO_BASE_ORDERS_L{hl}_{T}D"

        # Compute weighted sums per half-life
        decay_inputs = orders_0_end.select(
            "PUNCHH_USER_ID",
            "ORDER_TOTAL",
            F.col("DAYS_SINCE_FIRST").alias("DSF"),
            *[
                F.exp(F.lit(-DECAY_LAMBDAS[hl]) *
                      F.col("DSF")).alias(f"W_L{hl}")
                for hl in HALF_LIVES
            ],
        )

        # Aggregate to per-user features
        agg_exprs = []
        for hl in HALF_LIVES:
            agg_exprs.append(F.sum(F.col(f"W_L{hl}")).alias(ORDERS_DECAY_COL(hl)))
            agg_exprs.append(
                F.sum(F.col("ORDER_TOTAL") * F.col(f"W_L{hl}")).alias(
                    SPEND_DECAY_COL(hl)
                )
            )

        decay_df = decay_inputs.group_by("PUNCHH_USER_ID").agg(*agg_exprs)

        # Add normalized shares vs base orders
        decay_feats = decay_df.join(stats, "PUNCHH_USER_ID", "left")

        for hl in HALF_LIVES:
            decay_feats = decay_feats.with_column(
                DECAY_SHARE_COL(hl),
                F.when(
                    F.col(ORDERS_BASE) > 0,
                    F.col(ORDERS_DECAY_COL(hl)) / F.col(ORDERS_BASE),
                ).otherwise(F.lit(0.0)),
            )

        keep_cols = (
            ["PUNCHH_USER_ID"]
            + [ORDERS_DECAY_COL(hl) for hl in HALF_LIVES]
            + [SPEND_DECAY_COL(hl) for hl in HALF_LIVES]
            + [DECAY_SHARE_COL(hl) for hl in HALF_LIVES]
        )

        decay_feats = decay_feats.select(*keep_cols)
        features_df = features_df.join(decay_feats, "PUNCHH_USER_ID", "left")

        # Habits features
        window_end = (
            orders_labeled_df.group_by("PUNCHH_USER_ID")
            .agg(
                F.min("FIRST_ORDER_DATE").alias("FIRST_ORDER_DATE")
            )  # min/max are equivalent here
            .select(
                "PUNCHH_USER_ID",
                F.dateadd(
                    "day", F.lit(self.data_cutoff - 1), F.col("FIRST_ORDER_DATE")
                ).alias(f"WINDOW_END_{self.data_cutoff}D"),
            )
        )

        last_order = orders_0_end.group_by("PUNCHH_USER_ID").agg(
            F.max("BUSINESS_DATE").alias(f"LAST_ORDER_DATE_{self.data_cutoff}D")
        )

        days_since_last = last_order.join(
            window_end, on="PUNCHH_USER_ID", how="inner"
        ).select(
            "PUNCHH_USER_ID",
            F.greatest(
                F.lit(0),
                F.datediff(
                    "day",
                    F.col(f"LAST_ORDER_DATE_{self.data_cutoff}D"),
                    F.col(f"WINDOW_END_{self.data_cutoff}D"),
                ),
            ).alias(f"DAYS_SINCE_LAST_ORDER_{self.data_cutoff}D"),
        )

        w_user_day = Window.partition_by("PUNCHH_USER_ID").order_by("DAYS_SINCE_FIRST")

        distinct_days = (
            orders_0_end.select("PUNCHH_USER_ID", "DAYS_SINCE_FIRST")
            .distinct()
            .with_column("RN", F.row_number().over(w_user_day))
            .with_column("CONSEC_GRP", F.col("DAYS_SINCE_FIRST") - F.col("RN"))
        )

        streaks = distinct_days.group_by("PUNCHH_USER_ID", "CONSEC_GRP").agg(
            F.count(F.lit(1)).alias("STREAK_LEN")
        )

        consecutive_streak_max = streaks.group_by("PUNCHH_USER_ID").agg(
            F.max("STREAK_LEN").alias("CONSECUTIVE_ORDER_STREAK_MAX")
        )

        weekend_pcnt = orders_0_end.group_by("PUNCHH_USER_ID").agg(
            F.avg(
                F.when(
                    F.dayofweek(F.col("BUSINESS_DATE")).isin([6, 7]), F.lit(1)
                ).otherwise(F.lit(0))
            ).alias("WEEKEND_ORDER_PCNT")
        )

        dp_counts = orders_0_end.group_by("PUNCHH_USER_ID", "DAYPART_LEVEL1").agg(
            F.count(F.lit(1)).alias("CNT")
        )

        dp_totals = dp_counts.group_by("PUNCHH_USER_ID").agg(
            F.sum("CNT").alias("TOTAL_CNT")
        )

        dp_pi2 = (
            dp_counts.join(dp_totals, on="PUNCHH_USER_ID", how="inner")
            .with_column("P_SQ", F.pow(F.col("CNT") / F.col("TOTAL_CNT"), F.lit(2)))
            .group_by("PUNCHH_USER_ID")
            .agg((F.lit(1) - F.sum("P_SQ")).alias("DAYPART_DIVERSITY_SCORE"))
        )

        features_habits = (
            days_since_last.join(
                consecutive_streak_max, on="PUNCHH_USER_ID", how="left"
            )
            .join(weekend_pcnt, on="PUNCHH_USER_ID", how="left")
            .join(dp_pi2, on="PUNCHH_USER_ID", how="left")
        )
        features_df = features_df.join(features_habits, "PUNCHH_USER_ID", "left")

        # Items per transaction and category diversity features
        txn_keys = orders_labeled_df.select("TRANSACTION_KEY").distinct().cache_result()

        txn_items = transactions_w_menu_counts.join(
            txn_keys, ["TRANSACTION_KEY"], "left_semi"
        ).select(
            "TRANSACTION_KEY", "MENU_ITEM_ID", "MASTER_DESCRIPTION", "CATEGORY_DESC"
        )
        cat_clean = F.upper(
            F.when(
                F.trim(F.col("CATEGORY_DESC")).is_null()
                | (F.trim(F.col("CATEGORY_DESC")) == F.lit("")),
                F.when(
                    F.trim(F.col("MASTER_DESCRIPTION")).is_null()
                    | (F.trim(F.col("MASTER_DESCRIPTION")) == F.lit("")),
                    F.lit("UNKNOWN"),
                ).otherwise(F.trim(F.col("MASTER_DESCRIPTION"))),
            ).otherwise(F.trim(F.col("CATEGORY_DESC")))
        ).alias("CATEGORY")
        txn_items_clean = txn_items.select("TRANSACTION_KEY", "MENU_ITEM_ID", cat_clean)
        txn_counts = txn_items_clean.group_by("TRANSACTION_KEY").agg(
            F.count(F.lit(1)).alias("N_ITEMS_IN_TXN"),
            F.count_distinct("CATEGORY").alias("N_CATEGORIES_IN_TXN"),
        )

        orders_with_counts = (
            orders_labeled_df.join(txn_counts, ["TRANSACTION_KEY"], "left")
            .with_column(
                "N_ITEMS_IN_TXN", F.coalesce(F.col("N_ITEMS_IN_TXN"), F.lit(1))
            )
            .with_column(
                "N_CATEGORIES_IN_TXN",
                F.coalesce(F.col("N_CATEGORIES_IN_TXN"), F.lit(1)),
            )
        )
        items_per_txn = (
            orders_with_counts.filter(F.col("DAYS_SINCE_FIRST") <= self.data_cutoff)
            .group_by("PUNCHH_USER_ID")
            .agg(
                F.avg("N_ITEMS_IN_TXN").alias(f"AVG_ITEMS_PER_TXN_{self.data_cutoff}D"),
                F.avg("N_CATEGORIES_IN_TXN").alias(
                    f"AVG_CATEGORIES_PER_TXN_{self.data_cutoff}D"
                ),
            )
        )

        features_df = features_df.join(
            items_per_txn, on="PUNCHH_USER_ID", how="left")

        # Category and item diversity features
        items = (
            txn_items_clean.join(
                orders_labeled_df.select(
                    "TRANSACTION_KEY", "PUNCHH_USER_ID", "DAYS_SINCE_FIRST"
                ),
                ["TRANSACTION_KEY"],
                "inner",
            )
            .filter(F.col("DAYS_SINCE_FIRST") <= self.data_cutoff)
            .select("PUNCHH_USER_ID", "CATEGORY")
        )

        user_cat_counts = items.group_by("PUNCHH_USER_ID", "CATEGORY").agg(
            F.count(F.lit(1)).alias("CNT_CAT")
        )

        user_cat_totals = user_cat_counts.group_by("PUNCHH_USER_ID").agg(
            F.sum("CNT_CAT").alias(f"TOTAL_ITEMS_{self.data_cutoff}D"),
            F.count_distinct("CATEGORY").alias(
                f"UNIQUE_CATEGORIES_{self.data_cutoff}D"
            ),
        )

        user_cat_stats = user_cat_counts.join(
            user_cat_totals, ["PUNCHH_USER_ID"], "inner"
        ).select(
            "PUNCHH_USER_ID",
            "CATEGORY",
            "CNT_CAT",
            f"TOTAL_ITEMS_{self.data_cutoff}D",
            f"UNIQUE_CATEGORIES_{self.data_cutoff}D",
            (
                F.col("CNT_CAT").cast("double")
                / F.col(f"TOTAL_ITEMS_{self.data_cutoff}D")
            ).alias("P_CAT"),
        )

        category_features = (
            user_cat_stats.group_by("PUNCHH_USER_ID")
            .agg(
                F.max("P_CAT").alias(f"TOP_CATEGORY_SHARE_{self.data_cutoff}D"),
                F.sum(
                    F.when(
                        F.col("P_CAT") > 0, F.col("P_CAT") * F.ln(F.col("P_CAT"))
                    ).otherwise(F.lit(0.0))
                ).alias("SUM_P_LNP"),
                F.max(f"UNIQUE_CATEGORIES_{self.data_cutoff}D").alias(
                    f"UNIQUE_CATEGORIES_{self.data_cutoff}D"
                ),
                F.max(f"TOTAL_ITEMS_{self.data_cutoff}D").alias(
                    f"TOTAL_ITEMS_{self.data_cutoff}D"
                ),
            )
            .select(
                "PUNCHH_USER_ID",
                f"UNIQUE_CATEGORIES_{self.data_cutoff}D",
                f"TOTAL_ITEMS_{self.data_cutoff}D",
                f"TOP_CATEGORY_SHARE_{self.data_cutoff}D",
                # normalize entropy by ln(U) to get 0..1; handle degenerate U<=1
                F.when(
                    F.col(f"UNIQUE_CATEGORIES_{self.data_cutoff}D") > 1,
                    (-1.0)
                    * F.col("SUM_P_LNP")
                    / F.ln(
                        F.col(f"UNIQUE_CATEGORIES_{self.data_cutoff}D").cast("double")
                    ),
                )
                .otherwise(F.lit(0.0))
                .alias(f"CATEGORY_DIVERSITY_SCORE_{self.data_cutoff}D"),
            )
        )

        users = (
            orders_labeled_df.filter(F.col("DAYS_SINCE_FIRST") <= self.data_cutoff)
            .select("PUNCHH_USER_ID")
            .distinct()
        )

        # Ensure defaults for missing rows:
        # UNIQUE_CATEGORIES_{self.data_cutoff}D=1, TOTAL_ITEMS_{self.data_cutoff}D=1, TOP_CATEGORY_SHARE_{self.data_cutoff}D=1.0, DIVERSITY=0.0
        category_features_filled = users.join(
            category_features, ["PUNCHH_USER_ID"], "left"
        ).select(
            "PUNCHH_USER_ID",
            F.coalesce(F.col(f"UNIQUE_CATEGORIES_{self.data_cutoff}D"), F.lit(1)).alias(
                f"UNIQUE_CATEGORIES_{self.data_cutoff}D"
            ),
            F.coalesce(F.col(f"TOTAL_ITEMS_{self.data_cutoff}D"), F.lit(1)).alias(
                f"TOTAL_ITEMS_{self.data_cutoff}D"
            ),
            F.coalesce(
                F.col(f"TOP_CATEGORY_SHARE_{self.data_cutoff}D"), F.lit(1.0)
            ).alias(f"TOP_CATEGORY_SHARE_{self.data_cutoff}D"),
            F.coalesce(
                F.col(f"CATEGORY_DIVERSITY_SCORE_{self.data_cutoff}D"), F.lit(0.0)
            ).alias(f"CATEGORY_DIVERSITY_SCORE_{self.data_cutoff}D"),
        )

        features_df = features_df.join(
            category_features_filled, on="PUNCHH_USER_ID", how="left"
        )

        # Order channel features
        chan = orders_labeled_df.filter(
            F.col("DAYS_SINCE_FIRST") <= self.data_cutoff
        ).select("PUNCHH_USER_ID", "ORDER_CHANNEL_NAME")

        chan_counts = chan.group_by("PUNCHH_USER_ID").agg(
            F.count(F.lit(1)).alias(f"ORDERS_{self.data_cutoff}D_CHAN_TMP"),
            F.sum(
                F.when(
                    F.col("ORDER_CHANNEL_NAME") == F.lit("Digital First Party"), 1
                ).otherwise(0)
            ).alias("CNT_DIGITAL_FIRST"),
            F.sum(
                F.when(
                    F.col("ORDER_CHANNEL_NAME") == F.lit("Digital Third Party"), 1
                ).otherwise(0)
            ).alias("CNT_DIGITAL_THIRD"),
            F.sum(
                F.when(F.col("ORDER_CHANNEL_NAME") == F.lit("Drive Thru"), 1).otherwise(
                    0
                )
            ).alias("CNT_DRIVE_THRU"),
            F.sum(
                F.when(
                    F.col("ORDER_CHANNEL_NAME") == F.lit("In Restaurant"), 1
                ).otherwise(0)
            ).alias("CNT_IN_RESTAURANT"),
            F.count_distinct("ORDER_CHANNEL_NAME").alias(
                f"CHANNELS_USED_{self.data_cutoff}D"
            ),
        )

        # Helpers
        def safe_share(cnt_col: str):
            return F.when(
                F.col(f"ORDERS_{self.data_cutoff}D_CHAN_TMP") > 0,
                F.col(cnt_col).cast("double")
                / F.col(f"ORDERS_{self.data_cutoff}D_CHAN_TMP"),
            ).otherwise(F.lit(0.0))

        def plnp(cnt_col: str):
            p = F.when(
                F.col(cnt_col) > 0,
                F.col(cnt_col).cast("double")
                / F.col(f"ORDERS_{self.data_cutoff}D_CHAN_TMP"),
            ).otherwise(F.lit(0.0))
            return F.when(p > 0, p * F.ln(p)).otherwise(F.lit(0.0))

        chan_features = chan_counts.select(
            "PUNCHH_USER_ID",
            safe_share("CNT_DIGITAL_FIRST").alias(
                f"DIGITAL_FIRST_PARTY_PCNT_{self.data_cutoff}D"
            ),
            safe_share("CNT_DIGITAL_THIRD").alias(
                f"DIGITAL_THIRD_PARTY_PCNT_{self.data_cutoff}D"
            ),
            safe_share("CNT_DRIVE_THRU").alias(f"DRIVE_THRU_PCNT_{self.data_cutoff}D"),
            safe_share("CNT_IN_RESTAURANT").alias(
                f"IN_RESTAURANT_PCNT_{self.data_cutoff}D"
            ),
            F.col(f"CHANNELS_USED_{self.data_cutoff}D"),
            (
                F.when(
                    F.col(f"CHANNELS_USED_{self.data_cutoff}D") > 1,
                    (-1.0)
                    * (
                        plnp("CNT_DIGITAL_FIRST")
                        + plnp("CNT_DIGITAL_THIRD")
                        + plnp("CNT_DRIVE_THRU")
                        + plnp("CNT_IN_RESTAURANT")
                    )
                    / F.ln(F.col(f"CHANNELS_USED_{self.data_cutoff}D").cast("double")),
                ).otherwise(F.lit(0.0))
            ).alias(f"CHANNEL_DIVERSITY_SCORE_{self.data_cutoff}D"),
        )

        features_df = features_df.join(chan_features, on="PUNCHH_USER_ID", how="left")
        # Loyalty tier labeling
        features_df = features_df.filter(F.col(f"ORDERS_{self.data_cutoff}D") > 0)
        features_df = features_df.with_column(
            f"CURRENT_LOYALTY_TIER_{self.data_cutoff}D",
            F.when(
                (F.col(f"ORDERS_{self.data_cutoff}D") <= 1), "Dormants/One-and-Dones"
            )
            .when(
                (F.col(f"ORDERS_{self.data_cutoff}D") >= 2)
                & (F.col(f"ORDERS_{self.data_cutoff}D") <= 7),
                "Potential Loyalists",
            )
            .when(
                (F.col(f"ORDERS_{self.data_cutoff}D") >= 8)
                & (F.col(f"ORDERS_{self.data_cutoff}D") <= 17),
                "Loyalists",
            )
            .when(
                (F.col(f"ORDERS_{self.data_cutoff}D") >= 18)
                & (F.col(f"ORDERS_{self.data_cutoff}D") <= 32),
                "Super Loyalists",
            )
            .when(F.col(f"ORDERS_{self.data_cutoff}D") >= 33, "Super Duper Loyalists")
            .otherwise("Dormants/One-and-Dones"),
        )
        features_df = features_df.to_pandas()
        return features_df

    def run_orders_predictions(self, pdf: pd.DataFrame) -> pd.DataFrame:
        """Runs the order prediction model on the provided pandas DataFrame.

        Parameters
        ----------
        pdf : pd.DataFrame
            Input features as a pandas DataFrame.

        Returns
        -------
        pd.DataFrame
            DataFrame with predicted order scores.
        """
        model_name = self.reg.get_model(
            f"FUTURE_ORDER_PREDICTION_{self.data_cutoff}D_{self.model_brand}"
        )  # your model name
        model = model_name.version("LAST")
        sig_text = str(model.show_functions()[0]["signature"])
        feature_cols = re.findall(r"name='([^']+)'", sig_text)
        feature_cols.remove("output_feature_0")
        xgb_obj = model.load(force=True)  # original XGBoost model object
        pred = xgb_obj.predict(xgb.DMatrix(pdf[feature_cols]))
        pred_df = pd.DataFrame(pred, columns=["PREDICTED_VISITS_365D"])
        final = pd.concat([pdf.reset_index(drop=True), pred_df], axis=1)
        features_with_pred = self.session.create_dataframe(final)
        return features_with_pred

    def run_loyalty_tier_predictions(self, pdf: pd.DataFrame) -> pd.DataFrame:
        """Loads multiple XGBoost models and their calibrators to predict loyalty tiers.

        Parameters
        ----------
        pdf : pd.DataFrame
            Input features as a pandas DataFrame.

        Returns
        -------
        pd.DataFrame
            DataFrame with predicted loyalty tiers.
        """
        models = []
        calibrators = []
        stage_top_features = {}
        utility_array = []
        for i in range(4):
            model_name = self.reg.get_model(
                f"FUTURE_LOYALTY_TIER_PREDICTION_{self.data_cutoff}D_MODEL{i+1}_{self.model_brand}"
            )
            model = model_name.version("LAST")
            sig_text = str(model.show_functions()[0]["signature"])
            feature_cols = re.findall(r"'([^']+)'", sig_text)
            feature_cols.remove("output_feature_0")
            stage_top_features[i + 1] = feature_cols
            xgb_obj = model.load(force=True)
            models.append(xgb_obj)
        for i in range(4):
            calibrator_name = self.reg.get_model(
                f"FUTURE_LOYALTY_TIER_PREDICTION_CALIBRATOR_{self.data_cutoff}D_MODEL{i+1}_{self.model_brand}"
            )
            calibrator = calibrator_name.version("LAST")
            iso = calibrator.load(force=True)
            calibrators.append(iso)
        match self.data_cutoff:
            case 90:
                utility_array = [0.17, 0.8, 1.6, 2.5, 3.6]
            case 120:
                utility_array = [0.13, 0.8, 1.6, 2.3, 3.6]
            case 180:
                utility_array = [0.18, 0.8, 1.6, 2.2, 3.6]

        # pdf = features_df.to_pandas()
        def stage_preds_calibrated(models, calibrators, X_frame, top_features):
            """
            models: list[(booster, ...)] or list[booster]
            calibrators: list[IsotonicRegression] aligned with models
            top_features: dict[int -> list[str]] keyed 1..K (stage index)
            returns list of arrays [p1, p2, p3, p4] of calibrated P(y>=k)
            """
            ps = []
            for i, (bst, iso) in enumerate(zip(models, calibrators), start=1):
                cols = top_features[i]  # NOTE: i is 1-based in your dict
                dX = xgb.DMatrix(X_frame[cols])
                p_raw = bst.predict(dX, iteration_range=(
                    0, bst.best_iteration + 1))
                p_cal = iso.transform(p_raw)
                ps.append(p_cal)
            return ps

        def cumulative_to_class_probs_soft(p_list, margin=0.98, eps=1e-8):
            """
            p_list: [p1, p2, p3, p4] where pk = P(y >= k)
            margin: <1.0 softens the monotonic clamp; 0.95–0.99 is typical
            returns: probs (n,5) for classes 0..4
            """
            # stack and clip to (eps, 1-eps)
            P = np.clip(np.vstack(p_list).T, eps, 1.0 - eps)  # (n,4)

            # soft monotonicity: ensure non-increasing without crushing uppers
            for j in range(1, P.shape[1]):
                P[:, j] = np.minimum(P[:, j - 1] * margin, P[:, j])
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

        # Predict with utility matrix/vector
        def predict_with_utility(probs, utility=None):
            """
            probs: (n,5)
            utility: (5,) or (5,5). If None, defaults to identity argmax.
            - If 1D length-5: multiplies class probs by utility and argmax.
            - If 2D 5x5: expected utility under confusion costs (row true, col predicted).
            """
            if utility is None:
                return probs.argmax(axis=1)
            U = np.asarray(utility)
            if U.ndim == 1:
                return (probs * U.reshape(1, -1)).argmax(axis=1)
            elif U.ndim == 2:
                # If you know/estimate true priors by tier, you can left-multiply;
                # here we just choose the pred that maximizes expected utility per row
                return (probs @ U.T).argmax(axis=1)
            else:
                raise ValueError("utility must be 1D or 2D")

        p1_t, p2_t, p3_t, p4_t = stage_preds_calibrated(
            models, calibrators, pdf, stage_top_features
        )
        # lower margin = more upward bias survives
        probs_te = cumulative_to_class_probs_soft([p1_t, p2_t, p3_t, p4_t], margin=0.90)
        # predict with weighted utility
        utility_vec = np.array(utility_array)
        pred_te = predict_with_utility(probs_te, utility=utility_vec)
        pred_df = pd.DataFrame(
            pred_te, columns=["PREDICTED_TIER"]
        )  # or your column names
        class_map = {
            0: "Dormant/One-and-Dones",
            1: "Potential Loyalist",
            2: "Loyalist",
            3: "Super Loyalist",
            4: "Super Duper Loyalist",
        }
        pred_df["PREDICTED_TIER"] = pred_df["PREDICTED_TIER"].map(class_map)
        final = pd.concat([pdf.reset_index(drop=True), pred_df], axis=1)
        features_with_pred = self.session.create_dataframe(final)
        return features_with_pred

    def run_cluster_predictions(self, pdf: pd.DataFrame) -> pd.DataFrame:
        """Run cluster predictions on the provided pandas DataFrame.

        Parameters
        ----------
        pdf : pd.DataFrame
            Input pandas DataFrame containing features for prediction.

        Returns
        -------
        pd.DataFrame
            pandas DataFrame with an additional column for predicted cluster labels.
        """
        CLASS_NAMES = [
            "Super Frequentist",  # Cluster 3
            "Frequentist",  # Cluster 2
            "Spender",  # Cluster 0
            "Frugal",  # Cluster 1
            "Dormant",  # separate fifth bucket
        ]
        le = LabelEncoder()
        le.fit(CLASS_NAMES)
        model_name = self.reg.get_model(
            f"FUTURE_CLUSTER_PREDICTION_{self.data_cutoff}D_{self.model_brand}"
        )
        model = model_name.version("LAST")
        sig_text = str(model.show_functions()[0]["signature"])
        feature_cols = re.findall(r"name='([^']+)'", sig_text)
        feature_cols.remove("output_feature_0")
        xgb_obj = model.load(force=True)  # original XGBoost model object
        pred = xgb_obj.predict_proba(pdf[feature_cols])
        pred_te = np.argmax(pred, axis=1)
        pred_df = pd.DataFrame(
            le.inverse_transform(pred_te), columns=["PREDICTED_CLUSTER"]
        )
        final = pd.concat([pdf.reset_index(drop=True), pred_df], axis=1)
        features_with_pred = self.session.create_dataframe(final)
        return features_with_pred

    def run_prediction(self, pdf, choice: str) -> pd.DataFrame:
        """Run the selected prediction model on the provided DataFrame.

        Parameters
        ----------
        pdf : pd.DataFrame
            Input pandas DataFrame containing features for prediction.
        choice : str
            The type of prediction to run. Options are "Order Prediction", "Loyalty Tier Prediction", or "Cluster Prediction".

        Returns
        -------
        pd.DataFrame
            pandas DataFrame with prediction results.
        """
        if choice == "Order Prediction":
            features_df = self.run_orders_predictions(pdf)
        elif choice == "Loyalty Tier Prediction":
            features_df = self.run_loyalty_tier_predictions(pdf)
        elif choice == "Cluster Prediction":
            features_df = self.run_cluster_predictions(pdf)
        return features_df

    def make_current_vs_predicted_df(
        self,
        sdf: DataFrame,
        current_status_col: str,
        prediction_col: str,
        user_col: str = "PUNCHH_USER_ID",
    ) -> DataFrame:
        """
        Make a DataFrame aggregating user counts by current status and prediction.

        Args
        ----
        sdf : snowflake.snowpark.dataframe.DataFrame
            Snowpark DataFrame containing `user_col`, `current_status_col`, `prediction_col`.
        current_status_col : str
            Column name for "current status" (x-axis categories).
        prediction_col : str
            Column name for predicted class/category, or a continuous value.
        user_col : str, default "PUNCHH_USER_ID"
            Unique user identifier to count.

        Returns
        -------
        DataFrame
        """
        # --- Validate presence of required columns ---
        cols_needed = {user_col, current_status_col, prediction_col}
        missing = cols_needed - set(c.name for c in sdf.schema.fields)
        if missing:
            raise ValueError(f"Missing columns in DataFrame: {missing}")

        cur = F.coalesce(
            F.col(current_status_col).cast("string"), F.lit("Unknown")
        ).alias("CURRENT_STATUS")

        # Treat prediction as categorical; coalesce nulls to "Unknown".
        pred_cat = F.coalesce(
            F.col(prediction_col).cast("string"), F.lit("Unknown")
        ).alias("PRED_BUCKET")
        agg_df = (
            sdf.select(cur, pred_cat, F.col(user_col))
            .group_by("CURRENT_STATUS", "PRED_BUCKET")
            .agg(F.count_distinct(user_col).alias("USER_COUNT"))
        )

        return agg_df
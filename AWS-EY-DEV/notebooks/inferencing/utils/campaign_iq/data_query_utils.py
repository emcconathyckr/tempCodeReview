"""
SQL query construction and retrieval utilities for campaign analytics.

This module provides helper functions to:
- Retrieve human-readable campaign names safely for display contexts.
- Construct parameterized SQL queries for counts, campaign time windows, and user breakdowns.
- Build a full campaign query that assembles sales and redemption context.
- Compute campaign duration from start and end dates.

Notes
-----
- These functions assume a `session` object compatible with `.sql(...).collect()` and
  Snowflake SQL dialect features (e.g., `DATEADD`, `DATEDIFF`, casting with `::FLOAT`).
- String interpolation is used directly inside the SQL strings; ensure that inputs
  (`campaign_id`, `brand_name`, `user_filter_condition`, dates) are sanitized if they
  originate from user input.

Functions
---------
get_full_campaign_name : Retrieve full campaign display name and escape dollar signs.
construct_count_query : Build a redemption/unique user count SQL query.
get_campaign_duration : Fetch start/end dates and compute inclusive day duration.
construct_full_campaign_query : Build a full, user/day-level campaign query.
construct_promotion_query : Build candidate promotion query with optional date filters.
construct_user_breakdown_query : Build user frequency bucket breakdown query.
"""

# SQL Query functions
import streamlit as st
from datetime import date
from typing import Any, Optional, Tuple
from snowflake.snowpark import functions as F
import pandas as pd


def get_full_campaign_name(campaign_id: str, session: Any) -> str:
    """
    Retrieve the full campaign name for display and escape dollar signs.

    The query fetches `EA_CAMPAIGN_NAME` for the given campaign ID. If the name
    cannot be retrieved, a fallback of `"Campaign_{campaign_id}"` is used.
    Dollar signs are escaped to be safe for downstream display contexts.

    Parameters
    ----------
    campaign_id : str
        Unique identifier of the campaign.
    session : Any
        Database session object supporting `.sql(query).collect()`.

    Returns
    -------
    str
        Display-safe campaign name (with `$` escaped as `\$`).
    """
    name_query = f"""
        SELECT 
            EA_CAMPAIGN_NAME
        FROM EY.DIM.CAMPAIGN 
        WHERE CAMPAIGN_ID = '{campaign_id}'
    """
    try:
        name_result = session.sql(name_query).collect()
        if name_result:
            row = name_result[0]
            campaign_name = f"{row['EA_CAMPAIGN_NAME']}"
        else:
            campaign_name = f"Campaign_{campaign_id}"
    except Exception as e:
        campaign_name = f"Campaign_{campaign_id}"

    safe_campaign_name = campaign_name.replace("$", r"\$")

    return safe_campaign_name


def get_full_redeemable_name(campaign_id, redeemable_id: str, session: Any) -> str:
    """
    Retrieve the full campaign name for display and escape dollar signs.

    The query fetches `REDEEMABLE_NAME` for the given redeemable ID. If the name
    cannot be retrieved, a fallback of `"Redeemable_{redeemable_id}"` is used.
    Dollar signs are escaped to be safe for downstream display contexts.

    Parameters
    ----------
    campaign_id : str
        Unique identifier of the campaign.
    redeemable_id : str
        Unique identifier of the redeemable.
    session : Any
        Database session object supporting `.sql(query).collect()`.

    Returns
    -------
    str
        Display-safe redeemable name (with `$` escaped as `\$`).
    """
    name_query = f"""
        SELECT 
            REDEEMABLE_NAME
        FROM EY.REPORTING.OFFER_REDEMPTION
        WHERE CAMPAIGN_ID = '{campaign_id}' AND REDEEMABLE_ID = '{redeemable_id}'
    """
    try:
        name_result = session.sql(name_query).collect()
        if name_result:
            row = name_result[0]
            redeemable_name = f"{row['REDEEMABLE_NAME']}"
        else:
            redeemable_name = f"Redeemable_{redeemable_id}"
    except Exception as e:
        redeemable_name = f"Redeemable_{redeemable_id}"

    safe_redeemable_name = redeemable_name.replace("$", r"\$")

    return safe_redeemable_name


def construct_count_query(
    session: Any,
    campaign_id: str,
    brand_name: str,
    user_filter_condition: str,
    redeemable_condition: str
) -> Any:
    """
    Construct and return a SQL query object to count users and redemption rate.

    The query computes:
    - DISTINCT users offered (`USER_COUNT`)
    - DISTINCT users redeemed (`REDEEMED_USERS`)
    - Redemption rate percentage (`REDEMPTION_RATE_PCT`) as 100 * redeemed / users

    Parameters
    ----------
    session : Any
        Database session object supporting `.sql(query)`.
    campaign_id : str
        Campaign identifier to filter rows.
    brand_name : str
        Brand name to filter rows.
    user_filter_condition : str
        Additional SQL predicate lines injected into the WHERE clause
        (e.g., "AND some_column = 'X'").

    Returns
    -------
    Any
        The session SQL object (e.g., Snowpark DataFrame) for further chaining.
    """
    count_query = f"""
    WITH campaign_stats AS (
        SELECT 
            o.CAMPAIGN_ID,
            COUNT(DISTINCT o.PUNCHH_USER_ID) AS USER_COUNT,
            COUNT(DISTINCT CASE WHEN o.IS_REDEEMED = TRUE THEN o.PUNCHH_USER_ID END) AS REDEEMED_USERS
        FROM EY.REPORTING.OFFER_REDEMPTION o
        JOIN EY.DIM.CAMPAIGN c ON o.CAMPAIGN_ID = c.CAMPAIGN_ID
        WHERE o.CAMPAIGN_ID = '{campaign_id}'
          AND o.REDEEMABLE_ID = '{redeemable_condition}'
          AND o.BRAND_NAME = '{brand_name}'
          AND o.REDEEMABLE_ID = '{redeemable_condition}'
          {user_filter_condition}
        GROUP BY o.CAMPAIGN_ID
    ),
    loyalty_redemption AS (
        SELECT 
            o.CAMPAIGN_ID,
            COUNT(*) AS TOTAL_REDEMPTIONS
        FROM EY.REPORTING.LOYALTY_REDEMPTION o
        WHERE o.CAMPAIGN_ID = '{campaign_id}'
          AND o.BRAND_NAME = '{brand_name}'
          AND o.REDEEMABLE_ID = '{redeemable_condition}'
          {user_filter_condition}
        GROUP BY o.CAMPAIGN_ID
    )
    SELECT 
        cs.USER_COUNT,
        cs.REDEEMED_USERS,
        COALESCE(lr.TOTAL_REDEMPTIONS, 0) AS TOTAL_REDEMPTIONS,
        CASE 
            WHEN USER_COUNT > 0 THEN (REDEEMED_USERS::FLOAT / USER_COUNT::FLOAT) * 100 
            ELSE 0 
        END AS REDEMPTION_RATE_PCT
    FROM campaign_stats cs
    LEFT JOIN loyalty_redemption lr
    ON cs.CAMPAIGN_ID = lr.CAMPAIGN_ID
    """
    count_df = session.sql(count_query)

    return count_df


def get_campaign_duration(campaign_id: str, redeemable_condition: str, session: Any) -> Tuple[int, Any, Any]:
    """
    Retrieve campaign start and end dates and compute inclusive duration in days.

    Duration is calculated as `(END_DATE - START_DATE).days + 1`.

    Parameters
    ----------
    campaign_id : str
        Unique identifier of the campaign.
    session : Any
        Database session object supporting `.sql(query).collect()`.

    Returns
    -------
    tuple of (int, Any, Any)
        A 3-tuple of `(promo_duration, start_date, end_date)` where:
        - promo_duration : int
            Inclusive duration in days.
        - start_date : Any
            Raw value returned by the session (usually a date/datetime).
        - end_date : Any
            Raw value returned by the session (usually a date/datetime).

    Notes
    -----
    - If no rows are found, an error is shown via `streamlit.error` and the
      variables will be referenced as-is by the caller.
    """
    duration_query = f"""
    SELECT
        min(o.START_DATE) as START_DATE,
        max(o.END_DATE) as END_DATE
    FROM EY.REPORTING.OFFER_REDEMPTION o
    WHERE CAMPAIGN_ID = '{campaign_id}'
    AND REDEEMABLE_ID = '{redeemable_condition}'
    """
    duration_result = session.sql(duration_query).collect()
    if duration_result:
        start_date = duration_result[0]["START_DATE"]
        end_date = duration_result[0]["END_DATE"]

        if start_date is None or end_date is None:
            # Fallback to dim.campaign if offer redemption dates are NULL
            duration_query = f"""
            SELECT
                START_DATE,
                END_DATE
            FROM EY.DIM.CAMPAIGN
            WHERE CAMPAIGN_ID = '{campaign_id}'
            """
            st.warning(
                "Start/End dates missing in OFFER_REDEMPTION; falling back to DIM.CAMPAIGN")
            duration_result = session.sql(duration_query).collect()
            start_date = duration_result[0]["START_DATE"]
            end_date = duration_result[0]["END_DATE"]
            if end_date is None:
                st.warning(
                    f"{campaign_id} does not have a end date in offer redemption table or campaign table; using current date instead.")
                end_date = date.today()

        promo_duration = (end_date - start_date).days + 1
    else:
        st.error(f"Could not retrieve campaign dates for {campaign_id}")

    return promo_duration, start_date, end_date


def construct_full_campaign_query(
    campaign_id: str,
    brand_name: str,
    user_filter_condition: str,
    redeemable_condition: str
) -> str:
    """
    Build a SQL query that returns daily sales and offer context for campaign users.

    The returned SQL string:
    - Resolves campaign metadata and corrected date windows.
    - Aggregates gross/net sales, discount amount, and visits per user per day.
    - Joins sales to campaign users and returns a row per user-business_date.

    Parameters
    ----------
    campaign_id : str
        Campaign identifier.
    brand_name : str
        Brand name filter.
    user_filter_condition : str
        Additional SQL predicate lines injected into the WHERE clause
        (e.g., "AND some_column = 'X'").

    Returns
    -------
    str
        The complete SQL query string.
    """
    query = f"""
        WITH campaign_dates AS (
            SELECT 
                CAMPAIGN_ID,
                EA_CAMPAIGN_NAME,
                CAMPAIGN_NAME,
                CAMPAIGN_TYPE,
                CAMPAIGN_CATEGORY,
                CAMPAIGN_STRATEGY,
                START_DATE AS CAMPAIGN_START_DATE,
                END_DATE AS CAMPAIGN_DEFAULT_END_DATE
            FROM EY.DIM.CAMPAIGN
            WHERE CAMPAIGN_ID = '{campaign_id}'
        ),
        offer_with_corrected_dates AS (
            SELECT DISTINCT 
                o.PUNCHH_USER_ID,
                o.BRAND_NAME,
                COALESCE(o.CAMPAIGN_NAME, '') || '_' ||
                COALESCE(cd.CAMPAIGN_TYPE, '') || '_' ||
                COALESCE(cd.CAMPAIGN_CATEGORY, '') || '_' ||
                COALESCE(cd.CAMPAIGN_STRATEGY, '') AS CAMPAIGN_FULL_NAME,
                o.CAMPAIGN_ID,
                o.CAMPAIGN_NAME,
                o.EA_CAMPAIGN_NAME,
                o.REDEEMABLE_NAME,
                cd.CAMPAIGN_TYPE,
                cd.CAMPAIGN_CATEGORY,
                cd.CAMPAIGN_STRATEGY,
                cd.CAMPAIGN_START_DATE AS START_DATE,
                COALESCE(o.END_DATE, cd.CAMPAIGN_DEFAULT_END_DATE) AS END_DATE
            FROM EY.REPORTING.OFFER_REDEMPTION o
            JOIN campaign_dates cd 
                ON o.CAMPAIGN_ID = cd.CAMPAIGN_ID
            WHERE o.CAMPAIGN_ID = '{campaign_id}'
              AND o.BRAND_NAME = '{brand_name}'
              AND o.REDEEMABLE_ID = '{redeemable_condition}'
                 {user_filter_condition}
        ),
        --recipe_cost AS (
        --    SELECT 
        --        S.TRANSACTION_KEY,
        --        SUM(R.WEIGHTED_RECIPE_COST) AS TRANSACTION_RECIPE_COST
        --    FROM EY.FACT.SALES_ORDER_ITEM S
        --    LEFT JOIN EY.DIM.CALENDAR C
        --        ON S.CALENDAR_KEY = C.CALENDAR_KEY
        --    LEFT JOIN EY.DIM.RECIPE_COST_BY_PERIOD R
        --        ON S.MENU_ITEM_KEY = R.MENU_ITEM_KEY
        --        AND C.FISCAL_PERIOD_ID = R.FISCAL_PERIOD_ID
        --    GROUP BY S.TRANSACTION_KEY
        --),
        sales_agg AS (
            SELECT
                s.PUNCHH_USER_ID,
                s.BRAND_NAME,
                s.BUSINESS_DATE,
                SUM(s.NET_FOOD_SALES_AMOUNT + s.DISCOUNT_AMOUNT) AS GROSS_SALES,
                SUM(s.NET_FOOD_SALES_AMOUNT) AS NET_SALES,
                COUNT(*) AS VISITS,
                MAX(o.IS_REDEEMED) AS IS_REDEEMED
                --MAX(o.IS_REDEEMED) AS IS_REDEEMED,
                --SUM(r.TRANSACTION_RECIPE_COST) AS TRANSACTION_RECIPE_COST
            FROM EY.FACT.SALES_ORDER_EXTENDED s
            LEFT JOIN EY.REPORTING.OFFER_REDEMPTION o 
                ON s.PUNCHH_USER_ID = o.PUNCHH_USER_ID
                AND o.CAMPAIGN_ID = '{campaign_id}'
                AND o.REDEEMABLE_ID = '{redeemable_condition}'
            --LEFT JOIN recipe_cost r
            --    ON s.TRANSACTION_KEY = r.TRANSACTION_KEY
            GROUP BY s.PUNCHH_USER_ID, s.BRAND_NAME, S.BUSINESS_DATE
        )
        SELECT
            ow.PUNCHH_USER_ID,
            ow.CAMPAIGN_ID,
            ow.CAMPAIGN_NAME,
            ow.CAMPAIGN_FULL_NAME,
            ow.EA_CAMPAIGN_NAME,
            ow.CAMPAIGN_TYPE,
            ow.CAMPAIGN_CATEGORY,
            ow.CAMPAIGN_STRATEGY,
            ow.REDEEMABLE_NAME,
            ow.START_DATE,
            ow.END_DATE,
            s.BUSINESS_DATE AS DS,
            COALESCE(s.VISITS, 0) AS VISITS,
            COALESCE(s.GROSS_SALES, 0) AS GROSS_SALES,
            COALESCE(s.NET_SALES, 0) AS NET_SALES,
            COALESCE(s.IS_REDEEMED, FALSE) AS IS_REDEEMED,
            --COALESCE(s.TRANSACTION_RECIPE_COST, 0) AS TRANSACTION_RECIPE_COST
        FROM offer_with_corrected_dates ow
        LEFT JOIN sales_agg s
          ON ow.PUNCHH_USER_ID = s.PUNCHH_USER_ID
          AND ow.BRAND_NAME = s.BRAND_NAME
          AND s.BUSINESS_DATE <= CURRENT_DATE
        ORDER BY ow.PUNCHH_USER_ID, s.BUSINESS_DATE
        """

    return query


def get_discount_amounts_loyalty_redemption_query(
    campaign_id: str,
    user_filter_condition: str,
    redeemable_condition: str
):
    query = f"""
        SELECT 
            SUM(REDEMPTION_AMOUNT) as DISCOUNT_AMOUNT,
            SUM(NET_SALES_AMOUNT) as NET_SALES_AMOUNT
        FROM EY.REPORTING.LOYALTY_REDEMPTION o
        WHERE o.CAMPAIGN_ID = '{campaign_id}'
        AND o.REDEEMABLE_ID = '{redeemable_condition}'
        {user_filter_condition}
    """

    return query


def construct_promotion_query(
    num: int = 5,
    start_date: Optional[str] = None,
    end_date: Optional[str] = None,
    brand_name: str = "Carl''s Jr.",
    min_offers: int = 100000
) -> str:
    """
    Build a query to identify candidate campaigns based on dates and activity.

    The base filters enforce valid names, non-null dates, reasonable durations, and
    exclude certain campaign name patterns. Depending on provided date parameters,
    the query returns campaigns:
    - Overlapping a given window (both `start_date` and `end_date`),
    - Ending on/before `end_date`,
    - Starting on/after `start_date`,
    - Or the most recent ones by `END_DATE` if no dates are provided.

    Parameters
    ----------
    num : int, default 5
        Max number of rows to return in date-specific branches.
    start_date : str, optional
        Lower bound (inclusive) for campaign start or overlap logic.
    end_date : str, optional
        Upper bound (inclusive) for campaign end or overlap logic.
    brand_name : str, default "Carl''s Jr."
        Brand name filter (escaped single quote for SQL).
    min_offers : int, default 100000
        Minimum number of distinct offered users required.

    Returns
    -------
    str
        The complete SQL query string.
    """
    base_filters = f"""
        BRAND_NAME = '{brand_name}'
        AND CAMPAIGN_NAME IS NOT NULL 
        AND CAMPAIGN_NAME != ''
        AND TRIM(CAMPAIGN_NAME) != ''
        AND START_DATE IS NOT NULL
        AND END_DATE IS NOT NULL
        AND START_DATE <= END_DATE
        AND END_DATE <= DATEADD('day', -7, CURRENT_DATE())
        AND UPPER(CAMPAIGN_NAME) NOT LIKE '%BIRTHDAY%'
        AND UPPER(CAMPAIGN_NAME) NOT LIKE '%DAILY-APPY%'
        AND DATEDIFF('day', START_DATE, END_DATE) <= 100
    """

    if start_date is not None and end_date is not None:
        # Get campaigns running during the specified period
        query = f"""
        WITH campaign_candidates AS (
            SELECT CAMPAIGN_ID, CAMPAIGN_NAME, END_DATE
            FROM EY.DIM.CAMPAIGN
            WHERE {base_filters}
              AND START_DATE <= '{end_date}'
              AND END_DATE >= '{start_date}'
        ),
        campaign_user_counts AS (
            SELECT 
                c.CAMPAIGN_ID,
                c.CAMPAIGN_NAME,
                c.END_DATE,
                COUNT(DISTINCT o.PUNCHH_USER_ID) AS USER_COUNT
            FROM campaign_candidates c
            JOIN EY.REPORTING.OFFER_REDEMPTION o 
                ON c.CAMPAIGN_ID = o.CAMPAIGN_ID
                AND o.BRAND_NAME = '{brand_name}'
            GROUP BY c.CAMPAIGN_ID, c.CAMPAIGN_NAME, c.END_DATE
        )
        SELECT CAMPAIGN_ID, CAMPAIGN_NAME, END_DATE
        FROM campaign_user_counts
        WHERE USER_COUNT >= {min_offers}
        ORDER BY END_DATE DESC
        """
    elif end_date is not None:
        # Get campaigns that ended on or before the specified end_date
        query = f"""
        WITH campaign_candidates AS (
            SELECT CAMPAIGN_ID, CAMPAIGN_NAME, END_DATE
            FROM EY.DIM.CAMPAIGN
            WHERE {base_filters}
              AND END_DATE <= '{end_date}'
            ORDER BY END_DATE DESC
        ),
        campaign_user_counts AS (
            SELECT 
                c.CAMPAIGN_ID,
                c.CAMPAIGN_NAME,
                c.END_DATE,
                COUNT(DISTINCT o.PUNCHH_USER_ID) AS USER_COUNT,
                ROW_NUMBER() OVER (ORDER BY c.END_DATE DESC) as rn
            FROM campaign_candidates c
            JOIN EY.REPORTING.OFFER_REDEMPTION o 
                ON c.CAMPAIGN_ID = o.CAMPAIGN_ID
                AND o.BRAND_NAME = '{brand_name}'
            GROUP BY c.CAMPAIGN_ID, c.CAMPAIGN_NAME, c.END_DATE
        )
        SELECT CAMPAIGN_ID, CAMPAIGN_NAME, END_DATE
        FROM campaign_user_counts
        WHERE USER_COUNT >= {min_offers}
        ORDER BY END_DATE DESC
        LIMIT {num}
        """
    elif start_date is not None:
        # Get campaigns that started on or after the specified start_date
        query = f"""
        WITH campaign_candidates AS (
            SELECT CAMPAIGN_ID, CAMPAIGN_NAME, END_DATE
            FROM EY.DIM.CAMPAIGN
            WHERE {base_filters}
              AND START_DATE >= '{start_date}'
        ),
        campaign_user_counts AS (
            SELECT 
                c.CAMPAIGN_ID,
                c.CAMPAIGN_NAME,
                c.END_DATE,
                COUNT(DISTINCT o.PUNCHH_USER_ID) AS USER_COUNT
            FROM campaign_candidates c
            JOIN EY.REPORTING.OFFER_REDEMPTION o 
                ON c.CAMPAIGN_ID = o.CAMPAIGN_ID
                AND o.BRAND_NAME = '{brand_name}'
            GROUP BY c.CAMPAIGN_ID, c.CAMPAIGN_NAME, c.END_DATE
        )
        SELECT CAMPAIGN_ID, CAMPAIGN_NAME, END_DATE
        FROM campaign_user_counts
        WHERE USER_COUNT >= {min_offers}
        ORDER BY END_DATE DESC
        LIMIT {num}
        """
    else:
        # Get most recent campaigns based on END_DATE
        query = f"""
        WITH campaign_candidates AS (
            SELECT CAMPAIGN_ID, CAMPAIGN_NAME, END_DATE
            FROM EY.DIM.CAMPAIGN
            WHERE {base_filters}
        ),
        campaign_user_counts AS (
            SELECT 
                c.CAMPAIGN_ID,
                c.CAMPAIGN_NAME,
                c.END_DATE,
                COUNT(DISTINCT o.PUNCHH_USER_ID) AS USER_COUNT
            FROM campaign_candidates c
            JOIN EY.REPORTING.OFFER_REDEMPTION o 
                ON c.CAMPAIGN_ID = o.CAMPAIGN_ID
                AND o.BRAND_NAME = '{brand_name}'
            GROUP BY c.CAMPAIGN_ID, c.CAMPAIGN_NAME, c.END_DATE
        )
        SELECT CAMPAIGN_ID, CAMPAIGN_NAME, END_DATE
        FROM campaign_user_counts
        WHERE USER_COUNT >= {min_offers}
        ORDER BY END_DATE DESC
        LIMIT {num}
        """
    return query


def construct_user_breakdown_query(
    campaign_id: str,
    brand_name: str,
    user_filter_condition: str
) -> str:
    """
    Build a query to compute user counts and redemption rates by frequency bucket.

    The frequency buckets are derived from distinct visit days in the 6 months
    prior to the campaign start date:
    - 0_visits
    - 1_3_visits
    - 4_6_visits
    - 7_12_visits
    - gt12_visits

    Parameters
    ----------
    campaign_id : str
        Campaign identifier.
    brand_name : str
        Brand name filter.
    user_filter_condition : str
        Additional SQL predicate lines injected into the WHERE clause.

    Returns
    -------
    str
        The complete SQL query string.
    """
    count_query = f"""
        WITH campaign_users AS (
            SELECT DISTINCT
                o.PUNCHH_USER_ID,
                o.IS_REDEEMED,
                c.START_DATE
            FROM EY.REPORTING.OFFER_REDEMPTION o
            JOIN EY.DIM.CAMPAIGN c ON o.CAMPAIGN_ID = c.CAMPAIGN_ID
            WHERE o.CAMPAIGN_ID = '{campaign_id}'
                AND o.BRAND_NAME = '{brand_name}'
                {user_filter_condition}
        ),
        user_visit_counts AS (
            SELECT 
                cu.PUNCHH_USER_ID,
                cu.IS_REDEEMED,
                COUNT(DISTINCT s.BUSINESS_DATE) AS visit_count_6m
            FROM campaign_users cu
            LEFT JOIN EY.FACT.SALES_ORDER_EXTENDED s
                ON cu.PUNCHH_USER_ID = s.PUNCHH_USER_ID
                AND s.BRAND_NAME = '{brand_name}'
                AND s.BUSINESS_DATE BETWEEN DATEADD(month, -6, cu.START_DATE) AND cu.START_DATE
            GROUP BY cu.PUNCHH_USER_ID, cu.IS_REDEEMED
        ),
        frequency_buckets AS (
            SELECT 
                PUNCHH_USER_ID,
                IS_REDEEMED,
                visit_count_6m,
                CASE 
                    WHEN visit_count_6m = 0 THEN '0_visits'
                    WHEN visit_count_6m BETWEEN 1 AND 3 THEN '1_3_visits'
                    WHEN visit_count_6m BETWEEN 4 AND 6 THEN '4_6_visits'
                    WHEN visit_count_6m BETWEEN 7 AND 12 THEN '7_12_visits'
                    ELSE 'gt12_visits'
                END AS frequency_bucket
            FROM user_visit_counts
        )
        SELECT 
            frequency_bucket,
            COUNT(DISTINCT PUNCHH_USER_ID) AS users_offered,
            COUNT(DISTINCT CASE WHEN IS_REDEEMED = TRUE THEN PUNCHH_USER_ID END) AS users_redeemed,
            CASE 
                WHEN COUNT(DISTINCT PUNCHH_USER_ID) > 0 
                THEN (COUNT(DISTINCT CASE WHEN IS_REDEEMED = TRUE THEN PUNCHH_USER_ID END)::FLOAT / COUNT(DISTINCT PUNCHH_USER_ID)::FLOAT) * 100 
                ELSE 0 
            END AS redemption_rate_pct
        FROM frequency_buckets
        GROUP BY frequency_bucket
        ORDER BY 
            CASE frequency_bucket
                WHEN '0_visits' THEN 1
                WHEN '1_3_visits' THEN 2
                WHEN '4_6_visits' THEN 3
                WHEN '7_12_visits' THEN 4
                WHEN 'gt12_visits' THEN 5
            END
        """
    return count_query


def get_multiple_redeemable_campaigns(
    session: Any
):
    """
    Returns a list of CAMPAIGN_ID values that have more than one distinct REDEEMABLE_ID.
    Excludes CAMPAIGN_ID '-2' and '-1'.

    Parameters:
        connection: A valid database connection object.

    Returns:
        List of CAMPAIGN_IDs.
    """
    query = """
        SELECT CAMPAIGN_ID
        FROM EY.REPORTING.OFFER_REDEMPTION
        WHERE CAMPAIGN_ID NOT IN ('-2', '-1')
        GROUP BY CAMPAIGN_ID
        HAVING COUNT(DISTINCT REDEEMABLE_ID) > 1
    """
    campaign_list = []
    campaigns = session.sql(query).collect()
    if campaigns:
        campaign_list = [row[0] for row in campaigns]
    else:
        st.error(f"Error fetching campaings with more than one redeemable")

    return campaign_list


def get_redeemables_for_campaign(
    session: Any,
    campaign_id: str
):
    """
    Returns a list of distinct REDEEMABLE_ID values for a given CAMPAIGN_ID.
    Excludes CAMPAIGN_ID '-2' and '-1' (though passing those will return an empty list).

    Parameters:
        session: A valid database session object.
        campaign_id: The CAMPAIGN_ID to filter on.

    Returns:
        List[str]: List of distinct REDEEMABLE_IDs for the given campaign.
    """
    query = f"""
        SELECT DISTINCT REDEEMABLE_ID
        FROM EY.REPORTING.OFFER_REDEMPTION
        WHERE CAMPAIGN_ID = '{campaign_id}'
          AND CAMPAIGN_ID NOT IN ('-2', '-1')
    """

    redeemable_list = []
    rows = session.sql(query).collect()

    if rows:
        redeemable_list = [row[0] for row in rows]
    else:
        st.warning(f"No redeemable IDs found for campaign_id: {campaign_id}")

    return redeemable_list


def get_brand_name(
    session: Any,
    campaign_id: str
):
    """
    Returns the BRAND_NAME of a given CAMPAIGN_ID.

    Parameters:
        session: A valid database session object.
        campaign_id: The CAMPAIGN_ID to filter on.

    Returns:
        Str: Brand name of the campaign_id
    """
    query = f"""
        SELECT DISTINCT BRAND_NAME
        FROM EY.REPORTING.OFFER_REDEMPTION
        WHERE CAMPAIGN_ID = '{campaign_id}'
    """
    result = session.sql(query).collect()

    if result:
        brand_name = str(result[0]["BRAND_NAME"])
    else:
        st.warning(f"No brand name found for campaign_id: {campaign_id}")
        brand_name = ""
    if brand_name == "Carl's Jr.":
        brand_name = brand_name.replace("'", "''")
    elif brand_name == "Hardee's":
        brand_name = brand_name.replace("'", "''")
    else:
        brand_name = ''
    return brand_name


def get_control_group(campaign_id, session, user_filter_condition=None, database="EY", schema="ADMIN", table="CAMPAIGN_CONTROL_GROUPS"):
    query = f"""
        SELECT DISTINCT PUNCHH_USER_ID
        FROM {database}.{schema}.{table} o
        WHERE CAMPAIGN_ID = '{campaign_id}'
        {user_filter_condition}
    """
    df = session.sql(query)

    if df.count():
        return True, df
    else:
        return False, None


def get_clusters(session,
                 cluster_table: str = "TEMP_CLUSTERS_SEGMENTS",
                 cluster_schema: str = "ADMIN",
                 cluster_column="CLUSTER"):
    """
    Retrieve clusters from a specified table in a database.

    This function executes a SQL query to select user IDs and their corresponding cluster values 
    from a specified table within a given schema. The results are returned as a Pandas DataFrame.

    Parameters:
    session: 
        The database session object used to execute the SQL query.
    cluster_table : str 
        The name of the table from which to retrieve cluster data.
    cluster_schema : str, optional 
        The schema in which the cluster table resides. Defaults to "ADMIN".
    cluster_column : str, optional 
        The name of the column that contains cluster information. Defaults to "CLUSTER".

    Returns:
    pd.DataFrame: A DataFrame containing the user IDs and their associated cluster values.
    """

    query = f"""SELECT PUNCHH_USER_ID, 
                {cluster_column} AS CLUSTER
                FROM EY.{cluster_schema}.{cluster_table}
            """
    df_clusters = session.sql(query).to_pandas()

    return df_clusters


def construct_count_query_cluster(
    session: Any,
    campaign_id: str,
    brand_name: str,
    user_filter_condition: str,
    redeemable_condition: str,
    cluster_id: int,
    cluster_table: str = "TEMP_CLUSTERS_SEGMENTS",
    cluster_schema: str = "ADMIN"
) -> Any:
    """
    Construct and return a SQL query object to count users and redemption rate for a specific cluster.

    The query computes:
    - DISTINCT users offered (`USER_COUNT`)
    - DISTINCT users redeemed (`REDEEMED_USERS`)
    - Redemption rate percentage (`REDEMPTION_RATE_PCT`) as 100 * redeemed / users

    Parameters
    ----------
    session : Any
        Database session object supporting `.sql(query)`.
    campaign_id : str
        Campaign identifier to filter rows.
    brand_name : str
        Brand name to filter rows.
    user_filter_condition : str
        Additional SQL predicate lines injected into the WHERE clause
        (e.g., "AND some_column = 'X'").
    cluster_table: str
        Name of cluster table containing CLUSTER and PUNCHH_USER_ID columns.
    cluster_id: int
        Cluster id for filtering the data.
    cluster_schema: str
        Schema containing the clustering table.

    Returns
    -------
    Any
        The session SQL object (e.g., Snowpark DataFrame) for further chaining.
    """
    count_query = f"""
    WITH campaign_stats AS (
        SELECT 
            o.CAMPAIGN_ID,
            COUNT(DISTINCT o.PUNCHH_USER_ID) AS USER_COUNT,
            COUNT(DISTINCT CASE WHEN o.IS_REDEEMED = TRUE THEN o.PUNCHH_USER_ID END) AS REDEEMED_USERS
        FROM EY.REPORTING.OFFER_REDEMPTION o
        JOIN EY.DIM.CAMPAIGN c ON o.CAMPAIGN_ID = c.CAMPAIGN_ID
        JOIN EY.{cluster_schema}.{cluster_table} cl ON o.PUNCHH_USER_ID = cl.PUNCHH_USER_ID
        WHERE o.CAMPAIGN_ID = '{campaign_id}'
          AND o.REDEEMABLE_ID = '{redeemable_condition}'
          AND o.BRAND_NAME = '{brand_name}'
          AND cl.CLUSTER = {cluster_id}
          {user_filter_condition}
        GROUP BY o.CAMPAIGN_ID
    ),
    loyalty_redemption AS (
        SELECT 
            o.CAMPAIGN_ID,
            COUNT(*) AS TOTAL_REDEMPTIONS
        FROM EY.REPORTING.LOYALTY_REDEMPTION o
        JOIN EY.{cluster_schema}.{cluster_table} cl ON o.PUNCHH_USER_ID = cl.PUNCHH_USER_ID
        WHERE o.CAMPAIGN_ID = '{campaign_id}'
          AND o.BRAND_NAME = '{brand_name}'
          AND o.REDEEMABLE_ID = '{redeemable_condition}'
          AND cl.CLUSTER = {cluster_id}
          {user_filter_condition}
        GROUP BY o.CAMPAIGN_ID
    )
    SELECT 
        cs.USER_COUNT,
        cs.REDEEMED_USERS,
        COALESCE(lr.TOTAL_REDEMPTIONS, 0) AS TOTAL_REDEMPTIONS,
        CASE 
            WHEN USER_COUNT > 0 THEN (REDEEMED_USERS::FLOAT / USER_COUNT::FLOAT) * 100 
            ELSE 0 
        END AS REDEMPTION_RATE_PCT
    FROM campaign_stats cs
    LEFT JOIN loyalty_redemption lr
    ON cs.CAMPAIGN_ID = lr.CAMPAIGN_ID
    """
    count_df = session.sql(count_query)

    return count_df


def get_discount_amounts_loyalty_redemption_query_cluster(
    campaign_id: str,
    user_filter_condition: str,
    redeemable_condition: str,
    cluster_id,
    cluster_table: str = "TEMP_CLUSTERS_SEGMENTS",
    cluster_schema: str = "ADMIN"
):
    query = f"""
        SELECT 
            SUM(r.REDEMPTION_AMOUNT) as DISCOUNT_AMOUNT,
            SUM(r.NET_SALES_AMOUNT) as NET_SALES_AMOUNT
        FROM EY.REPORTING.LOYALTY_REDEMPTION r
        JOIN EY.{cluster_schema}.{cluster_table} cl ON r.PUNCHH_USER_ID = cl.PUNCHH_USER_ID
        WHERE CAMPAIGN_ID = '{campaign_id}'
        AND REDEEMABLE_ID = '{redeemable_condition}'
        AND cl.CLUSTER = {cluster_id}
        {user_filter_condition}
    """

    return query


def construct_user_breakdown_query_cluster(
    campaign_id: str,
    brand_name: str,
    user_filter_condition: str,
    cluster_id: int,
    cluster_table: str = "TEMP_CLUSTERS_SEGMENTS",
    cluster_schema: str = "ADMIN"
) -> str:
    """
    Build a query to compute user counts and redemption rates by frequency bucket for a specific cluster.

    The frequency buckets are derived from distinct visit days in the 6 months
    prior to the campaign start date:
    - 0_visits
    - 1_3_visits
    - 4_6_visits
    - 7_12_visits
    - gt12_visits

    Parameters
    ----------
    campaign_id : str
        Campaign identifier.
    brand_name : str
        Brand name filter.
    user_filter_condition : str
        Additional SQL predicate lines injected into the WHERE clause.
    cluster_table: str
        Name of cluster table containing CLUSTER and PUNCHH_USER_ID columns.
    cluster_id: int
        Cluster id for filtering the data.
    cluster_schema: str
        Schema containing the clustering table.

    Returns
    -------
    str
        The complete SQL query string.
    """
    count_query = f"""
        WITH campaign_users AS (
            SELECT DISTINCT
                o.PUNCHH_USER_ID,
                o.IS_REDEEMED,
                c.START_DATE
            FROM EY.REPORTING.OFFER_REDEMPTION o
            JOIN EY.DIM.CAMPAIGN c ON o.CAMPAIGN_ID = c.CAMPAIGN_ID
            JOIN EY.{cluster_schema}.{cluster_table} cl ON o.PUNCHH_USER_ID = cl.PUNCHH_USER_ID
            WHERE o.CAMPAIGN_ID = '{campaign_id}'
                AND o.BRAND_NAME = '{brand_name}'
                AND cl.CLUSTER = {cluster_id}
                {user_filter_condition}
        ),
        user_visit_counts AS (
            SELECT 
                cu.PUNCHH_USER_ID,
                cu.IS_REDEEMED,
                COUNT(DISTINCT s.BUSINESS_DATE) AS visit_count_6m
            FROM campaign_users cu
            LEFT JOIN EY.FACT.SALES_ORDER_EXTENDED s
                ON cu.PUNCHH_USER_ID = s.PUNCHH_USER_ID
                AND s.BRAND_NAME = '{brand_name}'
                AND s.BUSINESS_DATE BETWEEN DATEADD(month, -6, cu.START_DATE) AND cu.START_DATE
            GROUP BY cu.PUNCHH_USER_ID, cu.IS_REDEEMED
        ),
        frequency_buckets AS (
            SELECT 
                PUNCHH_USER_ID,
                IS_REDEEMED,
                visit_count_6m,
                CASE 
                    WHEN visit_count_6m = 0 THEN '0_visits'
                    WHEN visit_count_6m BETWEEN 1 AND 3 THEN '1_3_visits'
                    WHEN visit_count_6m BETWEEN 4 AND 6 THEN '4_6_visits'
                    WHEN visit_count_6m BETWEEN 7 AND 12 THEN '7_12_visits'
                    ELSE 'gt12_visits'
                END AS frequency_bucket
            FROM user_visit_counts
        )
        SELECT 
            frequency_bucket,
            COUNT(DISTINCT PUNCHH_USER_ID) AS users_offered,
            COUNT(DISTINCT CASE WHEN IS_REDEEMED = TRUE THEN PUNCHH_USER_ID END) AS users_redeemed,
            CASE 
                WHEN COUNT(DISTINCT PUNCHH_USER_ID) > 0 
                THEN (COUNT(DISTINCT CASE WHEN IS_REDEEMED = TRUE THEN PUNCHH_USER_ID END)::FLOAT / COUNT(DISTINCT PUNCHH_USER_ID)::FLOAT) * 100 
                ELSE 0 
            END AS redemption_rate_pct
        FROM frequency_buckets
        GROUP BY frequency_bucket
        ORDER BY 
            CASE frequency_bucket
                WHEN '0_visits' THEN 1
                WHEN '1_3_visits' THEN 2
                WHEN '4_6_visits' THEN 3
                WHEN '7_12_visits' THEN 4
                WHEN 'gt12_visits' THEN 5
            END
        """
    return count_query


def get_control_group_cluster(campaign_id, session,
                              cluster_id: int,
                              user_filter_condition,
                              cluster_table: str = "TEMP_CLUSTERS_SEGMENTS",
                              cluster_schema: str = "ADMIN",
                              database="EY",
                              schema="ADMIN",
                              table="CAMPAIGN_CONTROL_GROUPS"):
    query = f"""
       SELECT DISTINCT o.PUNCHH_USER_ID
        FROM {database}.{schema}.{table} o
        JOIN {database}.{cluster_schema}.{cluster_table} cl 
        ON o.PUNCHH_USER_ID = cl.PUNCHH_USER_ID
        WHERE o.CAMPAIGN_ID = '{campaign_id}'
        AND cl.CLUSTER = {cluster_id}
        {user_filter_condition}
    """
    df = session.sql(query)

    if df.count():
        return True, df
    else:
        return False, None


def construct_monthly_promotion_query(
    exclude_low_campaigns,
    min_offers
) -> str:
    """
    Build a query to identify monthly campaigns

    The base filters enforce valid names, non-null dates, reasonable durations, and
    exclude certain campaign name patterns. Depending on the boolean value exclude_low_campaigns,
    this query returns:
    - Campaigns that are currently active and campaigns that ended in the last month
    - If the value is exclude_low_campaigns is set to True, it excludes campaigns with less that the min_offers value
    Birthday and daily appy hour campaigns are removed due to being always on campaigns and is not necessary to analize their results.
    Parameters
    ----------
    exclude_low_campaigns : bool, optional
        Exclude low count offers or not
    min_offers : int, default 100000
        Minimum number of distinct offered users required.

    Returns
    -------
    str
        The complete SQL query string.
    """

    base_filters = f"""
        CAMPAIGN_NAME IS NOT NULL
        AND CAMPAIGN_NAME != ''
        AND TRIM(CAMPAIGN_NAME) != ''
        AND START_DATE IS NOT NULL
        AND END_DATE IS NOT NULL
        AND START_DATE <= END_DATE
        AND UPPER(CAMPAIGN_NAME) NOT LIKE '%BIRTHDAY%'
        AND UPPER(CAMPAIGN_NAME) NOT LIKE '%DAILY-APPY%'
        AND (
            END_DATE >= DATEADD('day', -30, CURRENT_DATE()) AND END_DATE < CURRENT_DATE
        )
    """

    if exclude_low_campaigns:
        # Get most recent campaigns based on END_DATE
        query = f"""
        WITH campaign_candidates AS (
            SELECT DISTINCT CAMPAIGN_ID, CAMPAIGN_NAME, END_DATE
            FROM EY.DIM.CAMPAIGN
            WHERE {base_filters}
        ),
        campaign_user_counts AS (
            SELECT 
                c.CAMPAIGN_ID,
                c.CAMPAIGN_NAME,
                c.END_DATE,
                COUNT(DISTINCT o.PUNCHH_USER_ID) AS USER_COUNT
            FROM campaign_candidates c
            JOIN EY.REPORTING.OFFER_REDEMPTION o 
                ON c.CAMPAIGN_ID = o.CAMPAIGN_ID
            GROUP BY c.CAMPAIGN_ID, c.CAMPAIGN_NAME, c.END_DATE
        )
        SELECT CAMPAIGN_ID, CAMPAIGN_NAME, END_DATE
        FROM campaign_user_counts
        WHERE USER_COUNT >= {min_offers}
        ORDER BY END_DATE DESC
        """
    else:
        query = f"""
            SELECT DISTINCT CAMPAIGN_ID, CAMPAIGN_NAME, END_DATE
            FROM EY.DIM.CAMPAIGN
            WHERE {base_filters}
        """
    return query


def create_temp_cluster_segments(segments_list,
                                 session,
                                 DATABASE="EY",
                                 SCHEMA_ADMIN="ADMIN",
                                 SCHEMA_EXPORT="EXPORT"):
    """
    Creates a temporary clusters table based on a list of cluster names.

    Parameters:
    session : snowflake.snowpark.session.Session
        Active Snowflake Snowpark session used to execute SQL statements.
    segments : list 
        A list of segments names to be processed.
    DATABASE : str 
        The name of the database to use. Defaults to "EY".
    SCHEMA_ADMIN : str 
        The schema name for administrative purposes. Defaults to "ADMIN".
    SCHEMA_EXPORT : str
        The schema name for export purposes. Defaults to "EXPORT".

    Returns:
    dict: A dictionary mapping the index of each cluster to its corresponding name.
    """

    available_clusters = session.table(
        f"{DATABASE}.{SCHEMA_ADMIN}.SEG360_CLUSTER_CREATION_REQUEST"
    )
    all_cluster_users = session.table(
        f"{DATABASE}.{SCHEMA_EXPORT}.SEG360_CLUSTER_USER"
    )
    clusters_list = []
    cluster_names = {}

    for index, segment_cluster_name in enumerate(segments_list):

        segment_cluster_key = [
            row["SEGMENT_CLUSTER_KEY"] for row in
            available_clusters.filter(
                F.col("SEGMENT_CLUSTER_NAME") == segment_cluster_name).collect()
        ][0]
        cluster_users = all_cluster_users.filter(
            F.col("SEGMENT_CLUSTER_KEY") == segment_cluster_key
        ).select("PUNCHH_USER_ID", "SEGMENT_CLUSTER_KEY"
                 ).withColumn("CLUSTER_NAME", F.lit(segment_cluster_name)
                              ).withColumn("CLUSTER", F.lit(index)
                                           ).withColumn("PUNCHH_USER_ID", F.col("PUNCHH_USER_ID").cast("string"))

        pdf_cluster = cluster_users.to_pandas()
        clusters_list.append(pdf_cluster)
        cluster_names[index] = segment_cluster_name

    df_clusters = pd.concat(clusters_list)
    df_final = session.create_dataframe(df_clusters)
    df_final.write.save_as_table(f"{DATABASE}.{SCHEMA_ADMIN}.TEMP_CLUSTERS_SEGMENTS",
                                 mode="overwrite")

    return cluster_names

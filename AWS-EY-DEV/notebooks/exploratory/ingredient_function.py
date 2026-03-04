"""
Module for building historical ingredient-level datasets from item-level sales
and recipe definitions.

This module provides utilities to:
- Aggregate daily item-level sales from SALES_ORDER_ITEM.
- Decompose item sales into ingredient-level usage using recipe JSON definitions.
- Support multiple recipes / PLUs in a single execution.
- Produce ingredient datasets in LONG (canonical) or WIDE (pivoted) formats.
- Expose a unified, parameterized entry point to control filtering and output format.

The resulting datasets are intended to support ingredient demand forecasting,
supply planning, and operational analysis.
"""

from snowflake.snowpark import Row
from typing import Optional
from snowflake.snowpark import functions as F

from snowflake.snowpark.functions import col, regexp_replace, upper
import json
import pandas as pd

def build_sales_df_from_sales_order_item(
    session,
    start_date: str,
    menu_item_id: Optional[int] = None,
    store_number: Optional[int] = None
):
    """
    Build a Snowpark DataFrame with item sales (date + PLU + quantity),
    optionally filtered by a specific store. Uses LOCAL_TIMESTAMP as the time filter.

    Parameters
    ----------
    session : snowflake.snowpark.Session
        Active Snowpark session.
    start_date : str
        Start date (inclusive) used to filter sales records. 'YYYY-MM-DD'.
    menu_item_id : int | None, optional
        Optional menu item / PLU filter. If provided, only that item is returned.
    store_number : int | None, optional
        Optional filter for a specific store number. If None, the function
        only reads EY.FACT.SALES_ORDER_ITEM and returns STORE_NUMBER as NULL.

    Returns
    -------
    snowflake.snowpark.DataFrame with columns:
        - TRANSACTION_KEY   : string
        - TRANSACTION_DATE  : date
        - PLU               : int
        - ITEM_QUANTITY     : numeric
        - STORE_NUMBER      : int (NULL when store_number is None)
    """

    # Base item table
    i = session.table("EY.FACT.SALES_ORDER_ITEM")

    # -----------------------------
    # Fast path: no store constraint
    # -----------------------------
    if store_number is None:
        i_filtered = (
            i.filter(F.col("LOCAL_TIMESTAMP") >= F.to_timestamp(F.lit(start_date)))
        )
        if menu_item_id is not None:
            i_filtered = i_filtered.filter(F.col("MENU_ITEM_ID") == F.lit(menu_item_id))

        out_df = (
            i_filtered
            .select(
                F.col("TRANSACTION_KEY"),
                F.to_date(F.col("LOCAL_TIMESTAMP")).alias("TRANSACTION_DATE"),
                F.col("MENU_ITEM_ID").alias("PLU"),
                F.col("ITEM_QUANTITY")
            )
        )

        result = (
            out_df.group_by("TRANSACTION_DATE", "PLU")
              .agg(F.sum(F.col("ITEM_QUANTITY")).alias("ITEM_QUANTITY"))
        )

        return result

    # ----------------------------------------
    # Store-filtered path: derive STORE_NUMBER
    # ----------------------------------------
    s = session.table("EY.FACT.SALES_ORDER_EXTENDED")
    l = session.table("EY.REPORTING.LOYALTY_ORDER")

    # Filter items early
    i_filtered = i.filter(F.col("LOCAL_TIMESTAMP") >= F.to_timestamp(F.lit(start_date)))
    if menu_item_id is not None:
        i_filtered = i_filtered.filter(F.col("MENU_ITEM_ID") == F.lit(menu_item_id))

    s_map = (
        s.group_by("TRANSACTION_KEY")
         .agg(F.min(F.to_varchar(F.col("UNIT_KEY"))).alias("UNIT_KEY"))
    )
    l_map = (
        l.group_by("UNIT_KEY")
         .agg(F.min(F.col("STORE_NUMBER")).alias("STORE_NUMBER"))
    )

    # Apply the requested store filter (cast for safety)
    l_map = l_map.filter(
        F.col("STORE_NUMBER").cast("int") == F.lit(int(store_number))
    )

    # 3) TRANSACTION_KEY -> STORE_NUMBER mapping
    tx_to_store = (
        s_map.join(
            l_map,
            F.to_varchar(s_map["UNIT_KEY"]) == F.to_varchar(l_map["UNIT_KEY"]),
            how="inner",
        )
        .select(s_map["TRANSACTION_KEY"], l_map["STORE_NUMBER"])
        .group_by("TRANSACTION_KEY")
        .agg(F.min(F.col("STORE_NUMBER")).alias("STORE_NUMBER"))
    )

    # 4) Left join mapping back to items (preserve items, avoid explosion)
    out_df = (
        i_filtered.join(
            tx_to_store,
            F.to_varchar(i_filtered["TRANSACTION_KEY"]) == F.to_varchar(tx_to_store["TRANSACTION_KEY"]),
            how="left",
        )
        .select(
            F.to_date(i_filtered['LOCAL_TIMESTAMP']).alias("TRANSACTION_DATE"),
            i_filtered["MENU_ITEM_ID"].alias("PLU"),
            i_filtered["ITEM_QUANTITY"]
            # F.col("STORE_NUMBER")
        )
    )
    result = (
        out_df.group_by("TRANSACTION_DATE", "PLU")
          .agg(F.sum(F.col("ITEM_QUANTITY")).alias("ITEM_QUANTITY"))
    )

    return result


def build_historical_ingredient_dataset_multi_recipe(
    session,
    recipe_json: list,
    sales_df,
    date_column: str,
    plu_column: str,
    quantity_column: str,
    item_name: str
):
    """
    Build a LONG, ingredient-level historical dataset by combining item-level
    sales with recipe definitions.

    This function supports multiple recipes / PLUs contained in a single
    recipe JSON file.

    Parameters
    ----------
    session : snowflake.snowpark.Session
        Active Snowpark session.
    recipe_json : list
        Parsed recipe JSON containing one or more recipe objects with
        `recipeEnhancedHeaderDetails` and `recipeEnhancedComponentDetails`.
    sales_df : snowflake.snowpark.DataFrame
        Snowpark DataFrame containing daily item-level sales.
    date_column : str
        Name of the date column in `sales_df`.
    plu_column : str
        Name of the PLU / menu item column in `sales_df`.
    quantity_column : str
        Name of the quantity-sold column in `sales_df`.
    item_name: str
        Name of the item, used for the result
    Returns
    -------
    snowflake.snowpark.DataFrame
        LONG-format ingredient dataset with the following schema:

        - date : date  
        - plu : int  
        - recipe_name : str  
        - ingredient_name : str  
        - unit : str  
        - {item_name} : numeric  
        - quantity_used : numeric  

        Each row represents the quantity of a specific ingredient used on
        a given date for a given PLU.
    """

    all_results = []

    for recipe in recipe_json:
        plu = recipe["recipeEnhancedHeaderDetails"]["pluNumber"]
        recipe_name = recipe["recipeEnhancedHeaderDetails"]["name"]

        recipe_rows = [
            Row(
                plu=plu,
                recipe_name=recipe_name,
                ingredient_name=i["name"],
                qty_per_unit=float(i["quantity"]),
                unit=i["recipePackage"]
            )
            for i in recipe["recipeEnhancedComponentDetails"]
        ]

        recipe_df = session.create_dataframe(recipe_rows)

        sales_agg_df = (
            sales_df
            .select(
                col(date_column).cast("date").alias("date"),
                col(plu_column).alias("plu"),
                col(quantity_column).alias("quantity")
            )
            .filter(col("plu") == plu)
            .group_by("date", "plu")
            .sum("quantity")
            .with_column_renamed("SUM(QUANTITY)", item_name)
            
        )

        result_df = (
            sales_agg_df
            .join(recipe_df, "plu")
            .with_column(
                "quantity_used",
                col(item_name) * col("qty_per_unit")
            )
            .select(
                *["date", "plu", "recipe_name", "ingredient_name", "unit"],   
                F.col(item_name).alias(item_name),                            
                F.col("quantity_used")
            )
        )


        all_results.append(result_df)

    final_df = all_results[0]
    for df in all_results[1:]:
        final_df = final_df.union_all(df)

    return final_df


def build_wide_ingredient_dataset(long_df, item_name):
    """
    Convert a LONG ingredient-level dataset into a WIDE, pivoted format.

    Parameters
    ----------
    long_df : snowflake.snowpark.DataFrame
        LONG-format ingredient dataset produced by
        `build_historical_ingredient_dataset_multi_recipe`.

    Returns
    -------
    snowflake.snowpark.DataFrame
        WIDE-format dataset where each ingredient is represented as a
        separate column, aggregated by date and PLU.
    """

    wide_prep_df = (
        long_df
        .with_column(
            "ingredient_col",
            upper(
                regexp_replace(
                    col("ingredient_name"),
                    "[^A-Za-z0-9]+",
                    "_"
                )
            )
        )
    )

    wide_df = (
        wide_prep_df
        .group_by("date", item_name, "plu")
        .pivot("ingredient_col")
        .sum("quantity_used")
    )

    return wide_df


def build_ingredient_dataset(
    session,
    recipe_json: list,
    start_date: str,
    date_column: str,
    plu_column: str,
    quantity_column: str,
    item_name: str,
    menu_item_id: int | None = None,
    store_number_id: int | None = None,
    pivot_output: bool = False
):
    """
    Orchestrate the full ingredient dataset pipeline and return either
    a LONG or WIDE dataset.

    Parameters
    ----------
    session : snowflake.snowpark.Session
        Active Snowpark session.
    recipe_json : list
        Parsed recipe JSON containing one or more recipe objects.
    start_date : str
        Start date (inclusive) for sales extraction.
        Expected format: 'YYYY-MM-DD'.
    date_column : str
        Name of the date column in the sales DataFrame.
    plu_column : str
        Name of the PLU / menu item column in the sales DataFrame.
    quantity_column : str
        Name of the quantity-sold column in the sales DataFrame.
    menu_item_id : int | None, optional
        Optional menu item / PLU filter. If None, all items are processed.
    pivot_output : bool, optional
        If True, returns a WIDE dataset.
        If False (default), returns a LONG dataset.

    Returns
    -------
    snowflake.snowpark.DataFrame
        Ingredient-level dataset in either LONG or WIDE format,
        depending on the value of `pivot_output`.
    """

    sales_df = build_sales_df_from_sales_order_item(
        session=session,
        start_date=start_date,
        menu_item_id=menu_item_id,
        store_number=store_number_id
    )

    long_df = build_historical_ingredient_dataset_multi_recipe(
        session=session,
        recipe_json=recipe_json,
        sales_df=sales_df,
        date_column=date_column,
        plu_column=plu_column,
        quantity_column=quantity_column,
        item_name=item_name
    )

    if pivot_output:
        return build_wide_ingredient_dataset(long_df, item_name)

    return long_df

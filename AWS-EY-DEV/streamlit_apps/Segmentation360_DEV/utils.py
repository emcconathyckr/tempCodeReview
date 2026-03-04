import pandas as pd
import numpy as np
import json
import yaml
import matplotlib.pyplot as plt
import matplotlib.colors as mcolors
import streamlit as st
from datetime import date
from snowflake.snowpark import functions as F
from sklearn.pipeline import Pipeline
from sklearn.impute import SimpleImputer
from sklearn.preprocessing import StandardScaler
from sklearn.compose import ColumnTransformer
from sklearn.cluster import KMeans

CKE_colors = {
    "light_blue": "#5b9bd5",
    "red": "#cd2038",
    "yellow": "#febe28",
    "orange": "#fc5422",
    "light_green": "#70ad47",
}

# Load presets from YAML file


@st.cache_data
def load_presets(yaml_path: str = "preset_config.yml") -> dict:
    """Load preset configurations from a YAML file.

    Parameters
    ----------
    yaml_path : str, optional
        The path to the YAML file (default is "preset_config.yml").

    Returns
    -------
    dict
        The loaded presets as a dictionary.
    """
    try:
        with open(yaml_path, 'r') as f:
            return yaml.safe_load(f)
    except FileNotFoundError:
        st.error(f"Presets file '{yaml_path}' not found!")
        return {}


def get_cluster_profiles(
    df: pd.DataFrame,
    always_df: pd.DataFrame,
    features: list[str],
    cluster_col: str = "CLUSTER"
) -> dict:
    """Get profiles for each cluster in the DataFrame.

    Parameters
    ----------
    df : pd.DataFrame
        The DataFrame containing the data.
    always_df : pd.DataFrame
        The DataFrame containing information for each users spend and frequency.
    features : list[str]
        List of feature names to calculate averages for.
    cluster_col : str, optional
        The name of the column containing cluster labels (default is "CLUSTER").

    Returns
    -------
    dict
        A dictionary containing cluster profiles.
    """
    cluster_profiles = {}
    for cluster_id in sorted(df[cluster_col].unique()):
        cluster_data = df[df[cluster_col] == cluster_id]

        cluster_summary_data = pd.merge(
            cluster_data, always_df, on="PUNCHH_USER_ID", how="inner")

        # Handle the case when total_transactions is used as a feature
        if "TOTAL_TRANSACTIONS_x" in cluster_summary_data.columns:
            visit_col = "TOTAL_TRANSACTIONS_x"
        else:
            visit_col = "TOTAL_TRANSACTIONS"

        # Handle the case when avg_sales_per_transaction is used as a feature
        if "AVG_SALES_PER_TRANSACTION_x" in cluster_summary_data.columns:
            check_col = "AVG_SALES_PER_TRANSACTION_x"
        else:
            check_col = "AVG_SALES_PER_TRANSACTION"

        profile = {
            "SIZE": len(cluster_data),
            "PERCENTAGE": round(len(cluster_data) / len(df) * 100, 2),
            "AVG_VISITS": round(cluster_summary_data[visit_col].mean(), 2),
            "AVG_SPEND_PER_VISIT": round(cluster_summary_data[check_col].mean(), 2)
        }

        for col in features:
            profile[f"{col}_cluster_avg"] = round(cluster_data[col].mean(), 2)
            profile[f"{col}_cluster_median"] = round(
                cluster_data[col].median(), 2)
            # profile[f"{col}_cluster_min"] = round(
            #     cluster_data[col].min(), 2)
            # profile[f"{col}_cluster_max"] = round(
            #     cluster_data[col].max(), 2)

        cluster_profiles[f"Cluster_{cluster_id}"] = profile

    return cluster_profiles


def create_feature_scatter(df: pd.DataFrame, x_col: str, y_col: str, z_col: str = None, sample_frac: float = None) -> plt.Figure:
    """Create a scatter plot of features colored by cluster.

    Parameters
    ----------
    df : pd.DataFrame
        The DataFrame containing the data.
    x_col : str
        The name of the column for the x-axis.
    y_col : str
        The name of the column for the y-axis.
    z_col : str, optional
        The name of the column for the z-axis (default is None for 2D scatter).
    sample_frac : float, optional
        Fraction of the data to sample (default is None for no sampling).

    Returns
    -------
    plt.Figure
        The matplotlib figure object.
    """
    if sample_frac:
        df = df.sample(frac=sample_frac)

    unique_clusters = sorted(df["CLUSTER"].unique())
    colors = [CKE_colors[color] for color in CKE_colors.keys()]

    # Only 5 CKE colors
    if len(unique_clusters) > len(colors):
        cmap = plt.cm.get_cmap("tab20", len(unique_clusters))
        colors = [mcolors.rgb2hex(cmap(i))
                  for i in range(len(unique_clusters))]

    fig = plt.figure(figsize=(10, 10))

    if z_col:
        ax = fig.add_subplot(111, projection="3d")
        for i, cluster in enumerate(unique_clusters):
            cluster_data = df[df["CLUSTER"] == cluster]
            ax.scatter3D(
                xs=cluster_data[x_col],
                ys=cluster_data[y_col],
                zs=cluster_data[z_col],
                c=[colors[i]],
                label=f"Cluster {cluster}",
                s=1
            )
        ax.set_xlabel(x_col)
        ax.set_ylabel(y_col)
        ax.set_zlabel(z_col)
    else:
        for i, cluster in enumerate(unique_clusters):
            cluster_data = df[df["CLUSTER"] == cluster]
            plt.scatter(
                x=cluster_data[x_col],
                y=cluster_data[y_col],
                c=[colors[i]],
                label=f"Cluster {cluster}",
                s=1
            )
        plt.xlabel(f"{x_col}")
        plt.ylabel(f"{y_col}")

    plt.legend(markerscale=6)
    plt.tight_layout()
    plt.title(f"Feature Analysis by Cluster")
    plt.show()

    return plt


def create_clustering_pipeline(features: list[str], num_clusters: int) -> Pipeline:
    """Create a clustering pipeline with preprocessing and KMeans.

    Parameters
    ----------
    features : list[str]
        List of feature names to be processed.
    num_clusters : int
        The number of clusters for KMeans.

    Returns
    -------
    Pipeline
        The constructed sklearn pipeline.
    """
    numeric_transformer = Pipeline([
        ("imputer", SimpleImputer(strategy="mean")),
        ("scaler", StandardScaler())
    ])

    preprocessor = ColumnTransformer(
        transformers=[
            ("num", numeric_transformer, features)
        ]
    )
    pipeline = Pipeline([
        ("preprocessor", preprocessor),
        ("kmeans", KMeans(n_clusters=num_clusters, random_state=42))
    ])

    return pipeline


def create_holdout(df: pd.DataFrame, holdout_pct: float,
                   cluster_col: str = "CLUSTER", random_state: int = 42) -> Pipeline:
    """
    Creates a holdout group within each cluster, appending '-HOLDOUT' to the cluster label.

    Parameters
    ----------
    df : pd.DataFrame
        The DataFrame conteining the cluster column.
    holdout_pct : float
        Percentage of customers to holdout from the clusters.
    cluster_col : str
        Name of the column that identifies the cluster.
    random_state : int
        Seed for reproducibility.

    Returns
    -------
    df : pd.DataFrame
        The DataFrame with the updated cluster column.
    """
    df = df.copy()
    df[cluster_col] = df[cluster_col].astype(str)

    holdout_indices = []

    # Sample holdout indices for each cluster
    for cluster_val, cluster_df in df.groupby(cluster_col):
        holdout_sample = cluster_df.sample(
            frac=holdout_pct, random_state=random_state)
        holdout_indices.extend(holdout_sample.index)

    # Update cluster labels for holdout rows
    df.loc[holdout_indices, cluster_col] = df.loc[holdout_indices,
                                                  cluster_col].astype(str) + "-HOLDOUT"

    return df


def insert_into_segment_table(
    session,
    segment_name,
    brand_key,
    current_user,
    output_schema="EXPORT"
):
    result = session.sql(
        f"""
        INSERT INTO {output_schema}.SEG360_SEGMENT (
            SEGMENT_NAME,
            BRAND_KEY,
            CREATED_BY
        )
        VALUES (?, ?, ?)
        """,
        params=[segment_name, brand_key, current_user]
    ).collect()

    segment_key = session.sql(
        f"""
        SELECT SEGMENT_KEY
        FROM {output_schema}.SEG360_SEGMENT
        WHERE SEGMENT_NAME = ?
        AND BRAND_KEY = ?
        ORDER BY CREATED_AT DESC
        LIMIT 1
        """,
        params=[segment_name, brand_key]
    ).collect()[0]["SEGMENT_KEY"]

    return segment_key


def insert_into_cluster_table(
    session,
    segment_key,
    segment_name,
    cluster_names,
    current_user,
    output_schema="EXPORT"
):
    formatted_date = date.today().strftime("%m%d%Y")
    keys = {}
    for id, desc in cluster_names.items():
        segment_cluster_name = f"{segment_name}_0{id}_{desc}"
        result = session.sql(
            f"""
            INSERT INTO {output_schema}.SEG360_CLUSTER (
                SEGMENT_KEY,
                CLUSTER_VALUE,
                CLUSTER_DESC,
                SEGMENT_CLUSTER_NAME,
                CREATED_BY
            )
            VALUES (?, ?, ?, ?, ?)
            """,
            params=[segment_key, id, desc,
                    segment_cluster_name, current_user]
        ).collect()

        segment_cluster_key = session.sql(
            f"""
            SELECT SEGMENT_CLUSTER_KEY
            FROM {output_schema}.SEG360_CLUSTER
            WHERE SEGMENT_KEY = ?
            AND CLUSTER_VALUE = ?
            ORDER BY CREATED_AT DESC
            LIMIT 1
            """,
            params=[segment_key, id]
        ).collect()[0]["SEGMENT_CLUSTER_KEY"]

        keys[id] = segment_cluster_key
    return keys


def insert_into_feature_table(
    session,
    segment_key,
    features,
    current_user,
    output_schema="EXPORT"
):
    keys = {}
    for i, feature in enumerate(features):
        result = session.sql(
            f"""
            INSERT INTO {output_schema}.SEG360_FEATURE (
                SEGMENT_KEY,
                FEATURE_DESC,
                CREATED_BY
            )
            VALUES (?, ?, ?)
            """,
            params=[segment_key, feature, current_user]
        ).collect()

        segment_feature_key = session.sql(
            f"""
            SELECT SEGMENT_FEATURE_KEY
            FROM {output_schema}.SEG360_FEATURE
            WHERE SEGMENT_KEY = ?
            AND FEATURE_DESC = ?
            ORDER BY CREATED_AT DESC
            LIMIT 1
            """,
            params=[segment_key, feature]
        ).collect()[0]["SEGMENT_FEATURE_KEY"]

        keys[feature] = segment_feature_key
    return keys


def insert_into_cluster_user_table(
    session,
    cluster_names,
    snowpark_df,
    keys,
    current_user,
    database="EY",
    admin_schema="ADMIN",
    output_schema="EXPORT"

):
    for id, desc in cluster_names.items():
        try:
            cluster_df = snowpark_df.filter(F.col("CLUSTER") == F.lit(id)).select(
                F.lit(keys["segment_cluster_keys"][id]).alias(
                    "SEGMENT_CLUSTER_KEY"),
                "PUNCHH_USER_ID",
                F.lit(current_user).alias("CREATED_BY")
            )

            # TODO update with proper table name
            user_emails_df = session.table(f"{database}.DIM.CUSTOMER_STATS").select(
                "PUNCHH_USER_ID",
                "EMAIL"
            )

            cluster_df = cluster_df.join(
                user_emails_df, ["PUNCHH_USER_ID"], "inner")
            # Write to temp table to insert into SEG360_CLUSTER_USER table
            cluster_df.write.mode("overwrite").save_as_table(
                f"{admin_schema}.TEMP_INSERT")

            # Insert into SEG360_CLUSTER_USER table from temp table
            result = session.sql(
                f"""
                INSERT INTO {output_schema}.SEG360_CLUSTER_USER (
                    SEGMENT_CLUSTER_KEY,
                    PUNCHH_USER_ID,
                    EMAIL,
                    CREATED_BY
                )
                SELECT 
                    SEGMENT_CLUSTER_KEY,
                    PUNCHH_USER_ID,
                    EMAIL,
                    CREATED_BY
                FROM {admin_schema}.TEMP_INSERT
                """
            ).collect()
        except Exception as e:
            st.error(f"Error inserting cluster users for cluster {id}: {e}")
            return False

        # Cleanup temp table
        finally:
            session.sql(
                f"DROP TABLE IF EXISTS {admin_schema}.TEMP_INSERT").collect()

    return True


def insert_into_feature_user_table(
    session,
    features,
    snowpark_df,
    keys,
    current_user,
    database="EY",
    admin_schema="ADMIN",
    output_schema="EXPORT"
):
    for feature in features:
        try:
            cur_feature_df = snowpark_df.select(
                "PUNCHH_USER_ID",
                F.coalesce(F.col(feature), F.lit(0)
                           ).alias("FEATURE_VALUE"),
                F.lit(keys["segment_feature_keys"][feature]).alias(
                    "SEGMENT_FEATURE_KEY"),
                F.lit(current_user).alias("CREATED_BY")
            )

            cur_feature_df.write.mode("overwrite").save_as_table(
                f"{admin_schema}.TEMP_INSERT")

            # Insert into SEG360_CLUSTER_USER table from temp table
            result = session.sql(
                f"""
                INSERT INTO {output_schema}.SEG360_FEATURE_USER (
                    SEGMENT_FEATURE_KEY,
                    PUNCHH_USER_ID,
                    FEATURE_VALUE,
                    CREATED_BY
                )
                SELECT 
                    SEGMENT_FEATURE_KEY,
                    PUNCHH_USER_ID,
                    FEATURE_VALUE,
                    CREATED_BY
                FROM {admin_schema}.TEMP_INSERT
                """
            ).collect()

        except Exception as e:
            st.error(
                f"Error inserting feature users for feature {feature}: {e}")
            return False

        # Cleanup temp table
        finally:
            session.sql(
                f"DROP TABLE IF EXISTS {admin_schema}.TEMP_INSERT").collect()
    return True


def insert_into_cluster_creation_request_table(
    session,
    segment_name,
    cluster_names,
    keys,
    row_counts,
    brand_key,
    current_user,
    summary_stats=None,
    admin_schema="ADMIN"
):
    formatted_date = date.today().strftime("%m%d%Y")
    returns = {}
    for id, desc in cluster_names.items():
        returns[id] = {}
        segment_key = keys["segment_key"]
        segment_cluster_key = keys["segment_cluster_keys"][id]
        row_count = row_counts[id]
        status = "READY"
        if summary_stats:
            check = summary_stats[id]["check"]
            frequency = summary_stats[id]["frequency"]
        else:
            check = -1
            frequency = -1

        segment_cluster_name = f"{segment_name}_0{id}_{desc}"

        result = session.sql(
            f"""
            INSERT INTO {admin_schema}.SEG360_CLUSTER_CREATION_REQUEST (
                SEGMENT_KEY,
                SEGMENT_NAME,
                SEGMENT_CLUSTER_KEY,
                SEGMENT_CLUSTER_NAME,
                STATUS,
                ROW_COUNT,
                BRAND_KEY,
                CREATED_BY,
                AVG_CHECK_YTD,
                AVG_VISITS_YTD
            )
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            params=[segment_key, segment_name, segment_cluster_key,
                    segment_cluster_name, status, row_count, brand_key, current_user, check, frequency]
        ).collect()
        
        returns[id]["segment_cluster_name"] = segment_cluster_name
        returns[id]["segment_cluster_key"] = segment_cluster_key
        returns[id]["segment_key"] = segment_key
        

    return returns

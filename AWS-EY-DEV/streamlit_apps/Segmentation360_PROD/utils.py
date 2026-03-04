import pandas as pd
import numpy as np
import json
import yaml
import matplotlib.pyplot as plt
import matplotlib.colors as mcolors
import streamlit as st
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

        cluster_summary_data = pd.merge(cluster_data, always_df, on="PUNCHH_USER_ID", how="inner")
        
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
            profile[f"{col}_cluster_median"] = round(cluster_data[col].median(), 2)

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
        colors = [mcolors.rgb2hex(cmap(i)) for i in range(len(unique_clusters))]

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

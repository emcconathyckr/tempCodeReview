# Data handling imports
import pandas as pd
import numpy as np

# Graph imports
import matplotlib.pyplot as plt

import warnings

warnings.filterwarnings("ignore")

def analyze_fixed_buckets_per_cluster(df, cluster, metric='transactions', min_users=1000, bucket_size=10):
    """
    Analyze offer buckets for a given customer cluster to identify the optimal number of offers.

    Parameters
    ----------
    df : pandas.DataFrame
        A DataFrame containing user-level data with columns "TOTAL_OFFERS", "TOTAL_TRANSACTIONS" or "TOTAL_SPENT", 
        and "PUNCHH_USER_ID".
    cluster : int or str
        The identifier for the customer cluster being analyzed.
    metric : str, optional
        Metric to analyze against offers: "transactions" or "spent" (default is "transactions").
    min_users : int, optional
        Minimum number of users required in a bucket to be considered valid (default is 1000).
    bucket_size : int, optional
        Width of each offer bucket in number of offers (default is 10).

    Returns
    -------
    dict
        A dictionary with the cluster identifier and analysis results.
    """
    metric_column = "TOTAL_TRANSACTIONS" if metric == "transactions" else "TOTAL_SPENT"
    delta_column = "delta_transactions" if metric == "transactions" else "delta_spent"

    if df.empty or df[metric_column].sum() == 0:
        print(f"Cluster {cluster} has no {metric}. Skipping analysis.")
        return {
            "CLUSTER": cluster,
            "OPTIMAL_OFFER_BUCKET": None,
            "CORRELATION": None,
            "USERS_ABOVE_OPTIMAL": None,
        }

    min_offer = df["TOTAL_OFFERS"].min()
    max_offer = df["TOTAL_OFFERS"].max()
    bins = list(range(int(min_offer), int(max_offer) + bucket_size, bucket_size))
    df["offer_bucket"] = pd.cut(df["TOTAL_OFFERS"], bins=bins)

    try:
        correlation = df["TOTAL_OFFERS"].corr(df[metric_column])
    except Exception:
        correlation = None

    agg = (
        df.groupby("offer_bucket", observed=True)
        .agg({
            metric_column: "mean",
            "TOTAL_OFFERS": "mean",
            "PUNCHH_USER_ID": "count"
        })
        .reset_index()
    )

    agg = agg[agg["PUNCHH_USER_ID"] >= min_users]
    agg[delta_column] = agg[metric_column].diff()
    agg["delta_offers"] = agg["TOTAL_OFFERS"].diff()

    agg["marginal_return"] = agg.apply(
        lambda row: row[delta_column] / row["delta_offers"]
        if row["delta_offers"] not in [0, None, np.nan] else np.nan,
        axis=1
    )

    if not agg["marginal_return"].isna().all():
        max_return_idx = agg["marginal_return"].idxmax()
        max_return_bucket = agg.loc[max_return_idx]["offer_bucket"]
        upper_threshold = max_return_bucket.right

        users_above = df[df["TOTAL_OFFERS"] > upper_threshold]
        users_above_optimal = users_above.shape[0]

        return {
            "CLUSTER": cluster,
            "OPTIMAL_OFFER_BUCKET": max_return_bucket,
            "CORRELATION": correlation,
            "USERS_ABOVE_OPTIMAL": users_above_optimal,
        }
    else:
        return {
            "CLUSTER": cluster,
            "OPTIMAL_OFFER_BUCKET": None,
            "CORRELATION": correlation,
            "USERS_ABOVE_OPTIMAL": None,
        }
def plot_customer_offers_by_tier(df_loyalty, df_results, colors, cluster_labels, cluster_name, title):
    """
    Visualize customer offer distribution by loyalty tier, highlighting the optimal offer bucket per cluster.

    This function generates a horizontal scatter plot where each point represents a user, grouped by their 
    proposed loyalty tier. It overlays shaded rectangles to indicate the optimal offer bucket for each cluster.

    Parameters
    ----------
    df_loyalty : pandas.DataFrame
        A DataFrame containing user-level data with columns "PROPOSED_LOYALTY_TIER" and "TOTAL_OFFERS".
    df_results : pandas.DataFrame
        A DataFrame containing the results of the optimal offer analysis, including the column "OPTIMAL_OFFER_BUCKET".
    colors : list
        A list of colors to use for each cluster in the visualization. Must match the number of clusters.
    cluster_labels : dict
        A dictionary mapping cluster identifiers (e.g., "Tier 1") to display labels (e.g., "Between 1 and 7 visits").
    cluster_name: str
        The name of the column containing the clusters.
    title : str
        The title to display at the top of the plot.

    Returns
    -------
    None
        Displays a matplotlib plot showing user distribution and optimal offer buckets.

    Notes
    -----
    - Only clusters defined in "cluster_labels" are included in the plot.
    - Each cluster is plotted on a separate horizontal line with its own color.
    - The optimal offer bucket is shown as a shaded rectangle for each cluster.
    """
    
    # Filter only the tiers defined in cluster_labels
    df_loyalty_graph = df_loyalty[df_loyalty[cluster_name].isin(cluster_labels.keys())]
    clusters = sorted(df_loyalty_graph[cluster_name].unique())
    cluster_y_positions = {cluster: i for i, cluster in enumerate(clusters)}

    plt.figure(figsize=(12, 6))

    for i, cluster in enumerate(clusters):
        df_cluster = df_loyalty_graph[df_loyalty_graph[cluster_name] == cluster]
        y_pos = cluster_y_positions[cluster]

        plt.scatter(
            df_cluster["TOTAL_OFFERS"],
            [y_pos] * len(df_cluster),
            color=colors[i],
            label=cluster_labels.get(cluster, cluster),
            alpha=0.5,
            s=10
        )

        bucket = df_results[df_results["CLUSTER"] == cluster]["OPTIMAL_OFFER_BUCKET"].values[0]
        if pd.notnull(bucket):
            plt.fill_betweenx(
                y=[y_pos - 0.3, y_pos + 0.3],
                x1=bucket.left,
                x2=bucket.right,
                color=colors[i],
                alpha=0.2
            )

    plt.yticks(list(cluster_y_positions.values()), [cluster_labels.get(c, c) for c in clusters])
    plt.xlabel("Number of Offers")
    plt.title(title)
    plt.legend(loc="upper right")
    plt.tight_layout()
    plt.show()
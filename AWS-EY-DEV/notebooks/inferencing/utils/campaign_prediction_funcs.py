import math
import numpy as np
import pandas as pd
import streamlit as st

# Graph imports
import matplotlib.pyplot as plt
from matplotlib.lines import Line2D
import seaborn as sns


def find_roi_from_matching_campaigns(
    df: pd.DataFrame,
    audience: str,
    min_disc_percent: float,
    max_disc_percent: float,
    num_users: int,
    duration: int,
    category: str,
    num_users_buffer: float = 0.2,
    duration_buffer: float = 0.2,
    display_matching_campaigns: bool = False
) -> pd.DataFrame:
    """
    Calculate the ROI from matching campaigns based on various filters.

    Parameters
    ----------
    df : pd.DataFrame
        DataFrame containing campaign data.
    audience : str
        The column name representing the audience.
    min_disc_percent : float
        Minimum discount percentage to filter campaigns.
    max_disc_percent : float
        Maximum discount percentage to filter campaigns.
    num_users : int
        Target number of users for the campaign.
    duration : int
        Duration of the campaign in days.
    category : str
        Category of the campaign to filter.
    num_users_buffer : float, optional
        Buffer percentage for the number of users (default is 0.2).
    duration_buffer : float, optional
        Buffer percentage for the duration (default is 0.2).

    Returns
    -------
    pd.DataFrame
        Summary DataFrame containing incremental net sales, total discount amount, ROI ratio, and ROI percentage.
    """
    # Discount percentage filter
    df = df[df["disc_percent"].apply(lambda x: min_disc_percent <= x <= max_disc_percent)]

    # Audience filter
    df = df[df[audience].notna()]

    # Audience size filter
    min_users = num_users * (1 - num_users_buffer)
    max_users = num_users * (1 + num_users_buffer)
    df = df[
        (df["number_of_users"] >= min_users) &
        (df["number_of_users"] <= max_users)
    ]

    # Duration filter
    duration_min = math.floor(duration * (1 - duration_buffer))
    duration_max = math.ceil(duration * (1 + duration_buffer))
    df = df[
        (df["promo_duration"] >= duration_min) &
        (df["promo_duration"] <= duration_max)
    ]

    # Category filter
    df = df[df["campaign_category"] == category]

    df = df.reset_index(drop=True)

    if df.empty:
        return "No matching campaigns for input params"
    else:
        if display_matching_campaigns:
            st.dataframe(df)
        # Calculate final stats
        incremental_total_net_sales = df["incremental_net_sales_per_day"].median() * duration if not df.empty else np.nan
        total_disc_amount = df["during_discount_per_day"].median() * duration if not df.empty else np.nan

        roi_ratio = incremental_total_net_sales / total_disc_amount if total_disc_amount and total_disc_amount != 0 else np.nan
        roi_percent = (roi_ratio - 1) * 100 if roi_ratio is not None else None

        summary_df = pd.DataFrame({
            "incremental_net_sales": [incremental_total_net_sales],
            "during_total_disc_amount": [total_disc_amount],
            "roi_ratio": [roi_ratio],
            "roi_percent": [roi_percent]
        })

        return summary_df


def get_conf_matrix_accuracy(df: pd.DataFrame) -> None:
    """
    Generate and visualize the confusion matrix and calculate prediction accuracy.

    Parameters
    ----------
    df : pd.DataFrame
        DataFrame containing real and predicted ROI ratios.

    Returns
    -------
    None
    """
    df['real_label'] = df['real_roi_ratio'].apply(lambda x: 'Real ROI ≥ 1' if x >= 1 else 'Real ROI < 1')
    df['predicted_label'] = df['predicted_roi_ratio'].apply(lambda x: 'Predicted ROI ≥ 1' if x >= 1 else 'Predicted ROI < 1')
    
    # Confusion Matrix
    conf_matrix = pd.crosstab(df['real_label'], df['predicted_label'])
    conf_matrix = conf_matrix[['Predicted ROI ≥ 1', 'Predicted ROI < 1']]  # reorder columns
    conf_matrix = conf_matrix.reindex(['Real ROI < 1', 'Real ROI ≥ 1'])    # reorder rows
    
    plt.figure(figsize=(6, 5))
    sns.heatmap(conf_matrix, annot=True, fmt='d', cmap='Blues', cbar=False)
    
    plt.title('Confusion Matrix: Real vs Predicted ROI')
    plt.xlabel('Predicted ROI')
    plt.ylabel('Real ROI')
    
    plt.tight_layout()
    plt.show()

    df['real_label'] = df['real_roi_ratio'].apply(lambda x: 1 if x >= 1 else 0)
    df['predicted_label'] = df['predicted_roi_ratio'].apply(lambda x: 1 if x >= 1 else 0)
    
    # Calculate accuracy
    correct_predictions = (df['real_label'] == df['predicted_label']).sum()
    total_predictions = len(df)
    accuracy = correct_predictions / total_predictions
    
    print(f"Overall prediction accuracy: {accuracy:.2%}")


def visualize_predictions(
    df: pd.DataFrame,
    acceptance_interval: float = 2,
    break_even_point: float = 1,
    real_col_name: str = "real_roi_ratio",
    predicted_col_name: str = "predicted_roi_ratio",
) -> None:
    """
    Visualize the predictions against the real ROI ratios with a scatter plot.

    Parameters
    ----------
    df : pd.DataFrame
        DataFrame containing real and predicted ROI ratios.
    acceptance_interval : float, optional
        The interval within which predictions are considered acceptable (default is 2).
    break_even_point : float, optional
        The break-even point for ROI (default is 1).
    real_col_name : str, optional
        The column name for real ROI ratios (default is "real_roi_ratio").
    predicted_col_name : str, optional
        The column name for predicted ROI ratios (default is "predicted_roi_ratio").

    Returns
    -------
    None
    """
    x = df[real_col_name]
    y = df[predicted_col_name]
    
    # Create scatter plot
    plt.figure(figsize=(10, 6))
    
    # Plot y=x and positive campaign zone
    min_val = min(x.min(), y.min())
    max_val = max(x.max(), y.max())
    plt.plot([min_val, max_val], [min_val, max_val], color='black', linestyle='--', label='Perfect Prediction (y = x)')
    x_min, x_max = plt.xlim()
    plt.axvspan(1, max_val, color='lightgreen', alpha=0.3, label='ROI > 1 Region')
    
    plt.fill_between(
        [min_val, max_val],
        [min_val - acceptance_interval, max_val - acceptance_interval],
        [min_val + acceptance_interval, max_val + acceptance_interval],
        color='gray', alpha=0.2, label=f'±{acceptance_interval} Acceptance Interval'
    )
    
    # Classify points and count categories
    colors = []
    green_count = red_count = blue_count = purple_count = 0
    
    for real, calc in zip(x, y):
        diff = calc - real
        if abs(diff) <= acceptance_interval:
            colors.append('blue')  # within interval
            blue_count += 1
        else:
            if (real >= break_even_point and calc >= break_even_point) or (real < break_even_point and calc < break_even_point):
                colors.append('green') 
                green_count += 1
            else:
                colors.append('red') 
                red_count += 1
    
    plt.scatter(x, y, c=colors, alpha=0.7)
    
    # Add labels and title
    plt.xlabel("Real ROI Ratio")
    plt.ylabel("Predicted ROI Ratio")
    plt.title("Real vs Predicted ROI Ratio")
    
    # Legend
    legend_elements = [
        Line2D([0], [0], marker='o', color='w', label='Within Acceptance Interval', markerfacecolor='blue', markersize=10),
        Line2D([0], [0], marker='o', color='w', label='Predicted ROI Sentiment Correct', markerfacecolor='green', markersize=10),
        Line2D([0], [0], marker='o', color='w', label='Predicted ROI Sentiment Incorrect', markerfacecolor='red', markersize=10),
        Line2D([0], [0], color='black', linestyle='--', label='Perfect Prediction (y = x)'),
        Line2D([0], [0], color='lightgreen', alpha=0.3, linewidth=10, label='Positive ROI Ratio Campaign'),
        Line2D([0], [0], color='gray', alpha=0.2, linewidth=10, label=f'±{acceptance_interval} Acceptance Interval')
    ]
    
    plt.legend(handles=legend_elements)
    
    plt.grid(True)
    plt.tight_layout()
    plt.show()
    
    print("Campaign Prediction Categories:")
    print(f"Within ±{acceptance_interval} interval (blue): {blue_count}")
    print(f"Overpredicted (green): {green_count}")
    print(f"Underpredicted (red): {red_count}")

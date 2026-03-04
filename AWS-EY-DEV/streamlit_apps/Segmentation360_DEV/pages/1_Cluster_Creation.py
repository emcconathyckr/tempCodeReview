# Import python packages
import streamlit as st
from snowflake.snowpark.context import get_active_session

import pandas as pd
import numpy as np
import operator
import matplotlib.pyplot as plt

from datetime import date
from functools import reduce
from snowflake.snowpark import functions as F

import uuid

# Import custom utils
import utils

if "filters" not in st.session_state:
    st.session_state.filters = []
if "filtered_df" not in st.session_state:
    st.session_state.filtered_df = None
if "limit_transaction_check" not in st.session_state:
    st.session_state.limit_transaction_check = None


# Write directly to the app
st.title("Cluster Creation")
st.write(
    """This page can be used to create customer clusters.
  """
)


# Get the current credentials
session = get_active_session()

current_user = st.user.user_name

# Constants
#####################################################
# NOTE: this is where to adjust input feature table
#####################################################
DATABASE = "EY"
INFERENCE_SCHEMA = "INFERENCE"
ADMIN_SCHEMA = "ADMIN"
DIM_SCHEMA = "DIM"
OUTPUT_SCHEMA = "EXPORT"
SEGMENT_TABLE_NAME = "SEG360_SEGMENT_NAME"

MIN_K = 1
MAX_K = 20

all_segment_names = [
    i[0] for i in session.table(f"{DATABASE}.{OUTPUT_SCHEMA}.SEG360_SEGMENT").select(
        "SEGMENT_NAME"
    ).collect()
]

all_dim_segment_names = [
    i[0] for i in session.table(f"{DATABASE}.{DIM_SCHEMA}.SEG360_SEGMENT").select(
        "SEGMENT_NAME"
    ).collect()
]

all_cluster_names = [
    i[0] for i in session.table(f"{DATABASE}.{OUTPUT_SCHEMA}.SEG360_CLUSTER").select(
        "CLUSTER_DESC"
    ).collect()
]

st.divider()
cluster_type = st.radio(
    "Do you want to create new clusters or use an existing table for segments?",
    ["New Clusters", "Existing Table"]
)
st.divider()
if cluster_type == "Existing Table":
    brand_selection = st.radio(
        "Which brand is this custom clustering for?",
        ["Hardee's", "Carl's Jr."]
    )

    if brand_selection == "Hardee's":
        FEATURE_TABLE = "UPDATED_CLUSTERING_FEATURES_HARDEES"
        brand_key = 2
    else:
        FEATURE_TABLE = "UPDATED_CLUSTERING_FEATURES_CARLS"
        brand_key = 1

    names_valid = True

    # Get table name from user
    segment_name = st.text_input(
        "Enter a unique name for this custom segment table").strip().replace(" ", "_").upper()
    formatted_date = date.today().strftime("%m%d%Y")
    segment_name = f"SF_{formatted_date}_{segment_name}"

    if segment_name in all_segment_names or segment_name in all_dim_segment_names:
        st.error(f"{segment_name} already exists, try another name")
        st.stop()
    else:
        
        # Get number of clusters to include in segment
        num_clusters = st.number_input("How many clusters exist in this segment?", value=1)
        st.info("Each cluster should have a unique table name")
        if segment_name:
            with st.form("custom_cluster_naming"):
                custom_cluster_names = {}
                custom_cluster_tables = {}
                cur_cluster_names = []
                has_error = False
        
                for i in range(num_clusters):
            
                    # Get name of cluster from user
                    custom_cluster_name = st.text_input(
                        f"Enter a unique name for cluster {i}", key=i).strip().replace(" ", "_").upper()
    
                    # Get name of table for cluster
                    cluster_table_name = st.text_input(
                        f"Enter table name for custom cluster {i}", key=i+1*104
                    ).strip().replace(" ", "_").upper()
            
                    if not custom_cluster_name:
                        st.error(f"A name is required for cluster {i}")
                        has_error = True
                    else:
                        custom_cluster_names[i] = custom_cluster_name
    
                    
    
                    if custom_cluster_name in cur_cluster_names:
                        st.error(f"Duplicate name: {custom_cluster_name}")
                        has_error = True
                    elif not cluster_table_name:
                        st.error(f"A table name is required for cluster {i}")
                        has_error = True
                    else:
                        cur_cluster_names.append(custom_cluster_name)
                        custom_cluster_names[i] = custom_cluster_name
                        custom_cluster_tables[i] = cluster_table_name
            
        
                submitted = st.form_submit_button("Continue")
                
                if has_error:
                    st.warning(
                        "Please provide a unique name for every cluster before continuing.")
                    st.stop()
        
                if submitted:
                    if has_error:
                        st.warning(
                            "Please provide a unique name for every cluster before continuing.")
                        st.stop()
                    else:
                        st.success("All cluster names properly provided.")
            custom_snowpark_dfs = []
            custom_summary_stats = {}
            for i, key in custom_cluster_names.items():
                custom_summary_stats[i] = {}
                table_name = custom_cluster_tables[i]
                custom_cluster_name = custom_cluster_names[i]
    
                st.write(f"Input Table Name: {table_name}")
                st.write(f"Custom Cluster Name: {custom_cluster_name}")

                try:
                    custom_segment_df = session.table(
                        f"{DATABASE}.{INFERENCE_SCHEMA}.{table_name}")
                except:
                    st.error(
                        f"Error reading table: {DATABASE}.{INFERENCE_SCHEMA}.{table_name}. Ensure table exists")
    
                custom_segment_df = custom_segment_df.join(
                    session.table(f"{DATABASE}.{INFERENCE_SCHEMA}.{FEATURE_TABLE}"),
                    ["PUNCHH_USER_ID"],
                    "left"
                ).select(
                    "PUNCHH_USER_ID",
                    F.col("TOTAL_TRANSACTIONS").alias("YTD_TRANSACTIONS"),
                    F.col("AVG_SALES_PER_TRANSACTION").alias("YTD_AVG_CHECK")
                )

                feature_cols = [
                     col for col in custom_segment_df.columns if col != "PUNCHH_USER_ID"]

                try:
                    avg_frequency = float(
                        custom_segment_df
                            .agg(F.avg(F.col("YTD_TRANSACTIONS")).alias("AVG_YTD_TRANSACTIONS"))
                            .collect()[0]["AVG_YTD_TRANSACTIONS"]
                    )
                    
                    avg_check = float(
                        custom_segment_df
                            .agg(F.avg(F.col("YTD_AVG_CHECK")).alias("AVG_YTD_AVG_CHECK"))
                            .collect()[0]["AVG_YTD_AVG_CHECK"]
                    )
                except Exception as e:
                    avg_frequency = 0
                    avg_check = 0

                custom_summary_stats[i]["frequency"] = avg_frequency
                custom_summary_stats[i]["check"] = avg_check

                custom_segment_df = custom_segment_df.with_column("CLUSTER", F.lit(i))

                custom_snowpark_dfs.append(custom_segment_df)

                

            custom_snowpark_df = reduce(lambda a, b: a.union_all(b), custom_snowpark_dfs) if custom_snowpark_dfs else None

            
            
            keys = {}
            row_counts = {}
            for id, desc in custom_cluster_names.items():
                row_count = custom_snowpark_df.filter(
                    F.col("CLUSTER") == F.lit(id)).count()
                row_counts[id] = row_count

            # Insert into table
            if st.button("Save Custom Segment Table") and names_valid:
                ####### SEG360_SEGMENT #######
                segment_key = utils.insert_into_segment_table(
                    session,
                    segment_name,
                    brand_key,
                    current_user
                )

                keys["segment_key"] = segment_key

                st.success("SEG360_SEGMENT Updated")

                ####### SEG360_CLUSTER #######
                keys["segment_cluster_keys"] = utils.insert_into_cluster_table(
                    session,
                    keys["segment_key"],
                    segment_name,
                    custom_cluster_names,
                    current_user
                )

                st.success("SEG360_CLUSTER Updated")

                ####### SEG360_FEATURE #######
                keys["segment_feature_keys"] = utils.insert_into_feature_table(
                    session,
                    keys["segment_key"],
                    feature_cols,
                    current_user
                )
                st.success("SEG360_FEATURE Updated")

                ####### SEG360_CLUSTER_USER #######
                utils.insert_into_cluster_user_table(
                    session,
                    custom_cluster_names,
                    custom_snowpark_df,
                    keys,
                    current_user
                )
                st.success("SEG360_CLUSTER_USER Updated")

                ####### SEG360_FEATURE_USER #######
                utils.insert_into_feature_user_table(
                    session,
                    feature_cols,
                    custom_snowpark_df,
                    keys,
                    current_user
                )
                st.success("SEG360_FEATURE_USER Updated")

                ####### SEG360_CLUSTER_CREATION_REQUEST #######
                cluster_info = utils.insert_into_cluster_creation_request_table(
                    session,
                    segment_name,
                    custom_cluster_names,
                    keys,
                    row_counts,
                    brand_key,
                    current_user,
                    custom_summary_stats
                )
                st.success("SEG360_CLUSTER_CREATION_REQUEST Updated")
                st.write("Cluster Info in SEG360_CLUSTER_CREATION_REQUEST table:")
                st.json(cluster_info)
        

else:
    brand_selection = st.radio(
        "Which brand do you want to create clusters for?",
        ["Hardee's", "Carl's Jr."]
    )

    if brand_selection == "Hardee's":
        FEATURE_TABLE = "UPDATED_CLUSTERING_FEATURES_HARDEES"
        brand_key = 2
    else:
        FEATURE_TABLE = "UPDATED_CLUSTERING_FEATURES_CARLS"
        brand_key = 1

    st.divider()
    # Feature reading
    full_loyalty_df = session.table(
        f"{DATABASE}.{INFERENCE_SCHEMA}.{FEATURE_TABLE}"
    )
    st.info(f"num rows: {full_loyalty_df.count()}")
    if st.session_state.filtered_df is None:
        st.session_state.filtered_df = full_loyalty_df

    if st.session_state.limit_transaction_check is None:
        st.session_state.limit_transactions_check = True

    # Load presets
    presets = utils.load_presets("preset_config.yml")

    preset_names = list(presets.keys())

    st.write("⚙️ Select cluster configuration mode. Custom mode allows user to control pre-filtering, features to be included, and number of clusters to create.")
    config_mode = st.radio(
        "Cluster configuration mode",
        ["Preset", "Custom"]
    )
    st.divider()
    if config_mode == "Preset":
        st.header("Preset Mode")
        selected_preset = st.selectbox(
            "Select a preset configuration",
            preset_names
        )

        with st.expander("View details on preset configurations"):
            st.markdown(
                """
                **Available Pre-Set Clustering Configurations**:
                
              📊 **Transaction Based Clusters**: 
              - Features used: 
                - Total transactions YTD
                - Average sales per transaction
                - Total sales YTD
                - Average number of days between purchases
                - Days since last purchase
                - Number of offers accepted
                - Ratio of offers redeemed  
                - Average number of items in an order
              - Four clusters created
    
              🍗🍔 **Chicken vs Burger Clusters**:
              - Features used:
                - Burger order ratio
                - Chicken tender order ratio
                - Chicken sandwich order ratio
              - Three clusters created
                """
            )

        preset = presets[selected_preset]
        idx = preset.get("num_clusters", "None")
        features = preset.get("features", [])
        transaction_limit = preset.get("transaction_filter", "None")

        if transaction_limit != "None":
            st.session_state.limit_transaction_check = True
            big_spenders_df = full_loyalty_df.filter(
                F.col("TOTAL_TRANSACTIONS") > transaction_limit
            )

            full_loyalty_df = full_loyalty_df.filter(
                F.col("TOTAL_TRANSACTIONS") <= transaction_limit
            )
        else:
            st.session_state.limit_transaction_check = False
    else:
        st.header("Custom Mode")

        want_filter = st.radio(
            "Do you want to pre-filter the input features?",
            ["No", "Yes"]
        )

        if want_filter == "Yes":
            st.subheader("Create filters before creating clusters")
            with st.expander("➕ Filtering Details", expanded=True):
                st.markdown(
                    """
                    Filters can be used to create distinct user groups before passing them through the K-Means clustering engine. A few examples of when it may be good to filter can be found below. 
                    Adding filters here removes users from the input feature set before clustering.
        
                    ##### Creating Clusters of Only In Store Customers
                    1. `MOBILE_COUNT == 0`
                    2. `ONLINEORDER_COUNT == 0`
    
                    ##### Creating Clusters of Customers who Have Tried a New Item
                    1. `TRIED_NEW_ITEM == 0`
    
                    ##### Creating Clusters of Customers who Only Eat Breakfast
                    1. `LUNCH_COUNT == 0`
                    2. `AFTERNOON_COUNT == 0`
                    3. `DINNER_COUNT == 0`
                    4. `LATE_NIGHT_COUNT == 0`
                    5. `GRAVEYARD_COUNT == 0`
                    """
                )
            st.info(
                "**NOTE**: Any rows filtered out as part of pre-filtering will NOT become a separate cluster.")

            operators = {
                '==': operator.eq,
                '!=': operator.ne,
                '<': operator.lt,
                '>': operator.gt,
                '<=': operator.le,
                '>=': operator.ge
            }

            with st.expander("➕ Add New Filter", expanded=True):
                col1, col2, col3 = st.columns([2, 1, 2])

                with col1:
                    filter_column = st.selectbox(
                        "Select Column",
                        options=full_loyalty_df.columns,
                        key="new_filter_column"
                    )

                with col2:
                    filter_operator = st.selectbox(
                        "Operator",
                        options=list(operators.keys()),
                        key="new_filter_operator"
                    )

                with col3:
                    filter_value = st.text_input(
                        "Value",
                        value=0,
                        key='new_filter_value'
                    )

                if st.button("Add Filter"):
                    new_filter = {
                        "column": filter_column,
                        "operator": filter_operator,
                        "value": filter_value
                    }
                    st.session_state.filters.append(new_filter)
                    st.rerun()

            if st.session_state.filters:
                st.subheader("Active filters")

                for i, filter_item in enumerate(st.session_state.filters):
                    col1, col2 = st.columns([4, 1])

                    with col1:
                        st.write(
                            f"**Filter {i+1}**: `{filter_item['column']}` {filter_item['operator']} `{filter_item['value']}`")
                    with col2:
                        if st.button("Remove", key=f"remove_{i}"):
                            st.session_state.filters.pop(i)
                            st.rerun()

            col1, col2, = st.columns([1, 1])

            with col1:
                apply_filters = st.button(
                    "✅ Apply Filters", type="primary", use_container_width=True)
            with col2:
                clear_filters = st.button(
                    "🗑️ Clear All Filters", use_container_width=True)

            if apply_filters:
                for filter_item in st.session_state.filters:
                    column = filter_item["column"]
                    op = filter_item["operator"]
                    value = filter_item["value"]

                    if op == "==":
                        filtered_df = full_loyalty_df.filter(
                            F.col(column) == value)
                    elif op == "!=":
                        filtered_df = full_loyalty_df.filter(
                            F.col(column) != value)
                    elif op == "<":
                        filtered_df = full_loyalty_df.filter(
                            F.col(column) < value)
                    elif op == ">":
                        filtered_df = full_loyalty_df.filter(
                            F.col(column) > value)
                    elif op == ">=":
                        filtered_df = full_loyalty_df.filter(
                            F.col(column) >= value)
                    elif op == "<=":
                        filtered_df = full_loyalty_df.filter(
                            F.col(column) <= value)

                st.session_state.filtered_df = filtered_df
                st.success(
                    f"Filters applied. Using {filtered_df.count()} of {full_loyalty_df.count()} rows.")

            if clear_filters:
                st.session_state.filters = []
                st.session_state.filtered_df = None
                st.rerun()

            st.divider()

        if want_filter == "Yes":
            full_loyalty_df = st.session_state.filtered_df

        # Capture user inputs
        st.info(f"DEBUG: Input dataframe has {full_loyalty_df.count()} rows.")
        bool_limit_transactions = st.radio(
            "Do you want to filter out users with high transaction counts before creating clusters?",
            ["Yes", "No"]
        )
        st.info(f"**NOTE**: Any users filtered out here WILL become their own cluster")
        if bool_limit_transactions == "No":
            st.session_state.limit_transaction_check = False
        else:
            st.session_state.limit_transaction_check = True

        # Limit transactions for cluster creation
        if st.session_state.limit_transaction_check:
            transaction_limit = st.number_input(
                "Filter out loyalty customers with transactions greater than:",
                min_value=1,
                max_value=200,
                value=25,
                step=5
            )

            big_spenders_df = full_loyalty_df.filter(
                F.col("TOTAL_TRANSACTIONS") > transaction_limit
            )

            full_loyalty_df = full_loyalty_df.filter(
                F.col("TOTAL_TRANSACTIONS") <= transaction_limit
            )

        # Features to use
        features = st.multiselect(
            "Choose features to include in clustering:", full_loyalty_df.columns)

        # Number of clusters
        num_clusters = st.radio(
            "Do you know how many customer clusters you would like, or should the app use the elbow method to dynamically determine it?",
            ["I know how many clusters I want", "Determine for me"]
        )

        # Convert to pandas
        train_pd = full_loyalty_df.to_pandas()
        user_ids = train_pd["PUNCHH_USER_ID"]
        df_pandas = train_pd[features]

        if st.session_state.limit_transaction_check:
            big_spenders_pd = big_spenders_df.to_pandas()
            big_spender_ids = big_spenders_pd["PUNCHH_USER_ID"]
            big_spenders_features = big_spenders_pd[features]

        if num_clusters == "I know how many clusters I want":
            idx = st.number_input(
                "Select a number of clusters",
                min_value=MIN_K,
                max_value=MAX_K,
                value=4,
                step=1
            )
        else:
            # Calculate optimal number of clusters with elbow method
            wcss_values = []
            k_values = [i for i in range(MIN_K, MAX_K+1)]
            for k in k_values:
                pipeline = utils.create_clustering_pipeline(features, k)
                pipeline.fit(df_pandas)
                wcss_values.append(pipeline.named_steps["kmeans"].inertia_)

            # Find optimal k
            ks = np.array(k_values)
            ws = np.array(wcss_values)

            # Line between first and last point
            p1 = np.array([ks[0], ws[0]])
            p2 = np.array([ks[-1], ws[-1]])

            # Distances from line
            distances = []
            for i in range(len(ks)):
                p = np.array([ks[i], ws[i]])
                d = np.abs(np.cross(p2 - p1, p1 - p)) / np.linalg.norm(p2 - p1)
                distances.append(d)

            # Elbow is at the max distance
            idx = np.argmax(distances)
        st.markdown(
            """
            If selecting the 'Determine for me' option, this tool will automatically select the optimal number of clusters based on the input features using a statistical approach called the elbow method. The elbow method minimizes the distances between points and their cluster centroids.
    
            For additional information on what the elbow method is and how it works, visit this [link](https://www.geeksforgeeks.org/machine-learning/elbow-method-for-optimal-value-of-k-in-kmeans/).
            """
        )

    st.divider()
    # Convert to pandas
    train_pd = full_loyalty_df.to_pandas()
    user_ids = train_pd["PUNCHH_USER_ID"]
    df_pandas = train_pd[features]

    if st.session_state.limit_transaction_check:
        big_spenders_pd = big_spenders_df.to_pandas()
        big_spender_ids = big_spenders_pd["PUNCHH_USER_ID"]
        big_spenders_features = big_spenders_pd[features]

    # Run clustering
    if len(features) > 0:
        pipeline = utils.create_clustering_pipeline(features, idx)

        pipeline.fit(df_pandas)
        clusters = pipeline.predict(df_pandas)
        df_pandas["CLUSTER"] = clusters

        # Create the cluster of filtered out customers
        if st.session_state.limit_transaction_check:
            big_spenders_features["CLUSTER"] = idx

        df_pandas["PUNCHH_USER_ID"] = user_ids
        if st.session_state.limit_transaction_check:
            big_spenders_features["PUNCHH_USER_ID"] = big_spender_ids
            final_df = pd.concat(
                [df_pandas, big_spenders_features], ignore_index=True)
        else:
            final_df = df_pandas

        # Display cluster attributes
        always_calc_features = ["PUNCHH_USER_ID",
                                "TOTAL_TRANSACTIONS", "AVG_SALES_PER_TRANSACTION"]
        # Get the full user df without any filters
        always_on_df = session.table(
            f"{DATABASE}.{INFERENCE_SCHEMA}.{FEATURE_TABLE}"
        ).to_pandas()[always_calc_features]
        cluster_profiles = utils.get_cluster_profiles(
            final_df, always_on_df, features
        )

        st.header("Clustering Results")
        st.markdown(
            """
            Clusters are created using an unsupervised machine learning algorithm that groups points into clusters based on attributes, called K-means clustering.
    
            For additional information on what K-means clustering is and how it works, visit this [link](https://www.geeksforgeeks.org/machine-learning/k-means-clustering-introduction/).
            """
        )
        st.info("Cluster information in each table represents the averages and medians for all features used in cluster creation.")
        summary_stats = {}
        for cluster, profile in cluster_profiles.items():
            cluster_id = cluster.split("_")[1]
            summary_stats[cluster_id] = {}
            
            st.subheader(f"{cluster} Attributes")
            # Format values before building DataFrame
            formatted_items = []
            for k, v in profile.items():
                if isinstance(v, int):
                    formatted_items.append((k, f"{v:d}"))
                elif isinstance(v, float):
                    formatted_items.append((k, f"{v:.2f}"))
                else:
                    formatted_items.append((k, v))

            # Get the always on items for each cluster
            size = formatted_items[0][1]
            percentage = formatted_items[1][1]
            frequency = formatted_items[2][1]
            check = formatted_items[3][1]

            summary_stats[cluster_id]["frequency"] = frequency
            summary_stats[cluster_id]["check"] = check

            # Remove always on items
            del formatted_items[0]
            del formatted_items[0]
            del formatted_items[0]
            del formatted_items[0]

            st.markdown(
                f"""
                - Number of Customers in Cluster: **{size}**
                - Percentage of Total in Cluster: **{percentage}%**
                - Average YTD Transactions in Cluster: **{frequency}**
                - Average YTD Spend per Transaction in Cluster: **{check}**
                """
            )
            df = pd.DataFrame(formatted_items, columns=["Attribute", "Value"])
            st.table(df)

        # Visualize clusters
        if len(features) > 1:
            projection = st.radio(
                "Visualize with a 2D or 3D scatter plot?", ["2D", "3D"])
            if "TOTAL_TRANSACTIONS" in features and "AVG_SALES_PER_TRANSACTION" in features:
                # Filter out outliers for better visualization
                plotting_df = final_df[(final_df["TOTAL_TRANSACTIONS"] < 100) & (
                    final_df["AVG_SALES_PER_TRANSACTION"] < 125)]
            else:
                plotting_df = final_df

            if projection == "2D":
                x_axis = st.selectbox(
                    "Choose a feature to visualize on the x-axis:", features, index=0)
                y_axis = st.selectbox(
                    "Choose a feature to visualize on the y-axis:", features, index=1)

                if x_axis and y_axis:
                    plt = utils.create_feature_scatter(
                        plotting_df,
                        x_axis,
                        y_axis,
                        sample_frac=0.1
                    )
                    st.pyplot(plt)
            else:
                x_axis = st.selectbox(
                    "Choose a feature to visualize on the x-axis:", features, index=0)
                y_axis = st.selectbox(
                    "Choose a feature to visualize on the y-axis:", features, index=1)
                z_axis = st.selectbox(
                    "Choose a feature to visualize on the z-axis:", features, index=2)

                if x_axis and y_axis and z_axis:
                    plt = utils.create_feature_scatter(
                        plotting_df,
                        x_axis,
                        z_axis,
                        y_axis,
                        sample_frac=0.1
                    )
                    st.pyplot(plt)


        st.divider()
        snowpark_df = session.create_dataframe(final_df)

        

        st.header("Save Cluster Results")

        download_clusters = st.radio(
            "Do you want to download the Punchh user ID's in each cluster as a CSV file?", ["No", "Yes"])
        if download_clusters == "Yes":
            unique_clusters = sorted(final_df["CLUSTER"].unique())
            clusters_to_download = st.multiselect(
                "What clusters do you want to download?", unique_clusters)

            for cluster in clusters_to_download:
                df = final_df[final_df["CLUSTER"] == cluster]["PUNCHH_USER_ID"]

                csv = df.to_csv(index=False).encode("utf-8")

                st.download_button(
                    label=f"Download cluster {cluster} user data as CSV",
                    data=csv,
                    file_name=f"{cluster}_punchh_user_ids.csv",
                    mime="text/csv",
                )
        
        save_result = st.radio(
            "Do you want to save the clustering results back into Snowflake?", ["No", "Yes"])
        if save_result == "Yes":

            # NOTE must be unique
            segment_name = st.text_input(
                "Enter a unique name for this group of clusters").strip().replace(" ", "_").upper()
            formatted_date = date.today().strftime("%m%d%Y")
            segment_name = f"SF_{formatted_date}_{segment_name}"
            if segment_name not in all_segment_names:
                st.write(f"Segmentation name: {segment_name}")
            else:
                has_error = True
            

            with st.form("cluster_naming"):
                cluster_names = {}
                cur_cluster_names = []
                has_error = False

                for cluster in cluster_profiles:
                    cluster_id = cluster.split("_")[1]
                    name = (
                        st.text_input(
                            f"Enter a name for {cluster}", key=cluster_id)
                        .strip()
                        .replace(" ", "_")
                        .upper()
                    )

                    if not name:
                        st.error(f"A name is required for {cluster}")
                        has_error = True
                    else:
                        cluster_names[cluster_id] = name

                    if name in cur_cluster_names:
                        st.error(f"Duplicate name: {name}")
                        has_error = True
                    else:
                        cur_cluster_names.append(name)
                        cluster_names[cluster_id] = name

                submitted = st.form_submit_button("Continue")
                if has_error:
                    st.warning(
                        "Please provide a unique name for every cluster before continuing.")
                    st.stop()

                if submitted:
                    if has_error:
                        st.warning(
                            "Please provide a unique name for every cluster before continuing.")
                        st.stop()
                    else:
                        st.success("All cluster names properly provided.")

            keys = {}
            row_counts = {}
            for id, desc in cluster_names.items():
                row_count = snowpark_df.filter(
                    F.col("CLUSTER") == F.lit(id)).count()
                row_counts[id] = row_count

            # Insert into table
            if st.button("Save into Snowflake tables"):
                ####### SEG360_SEGMENT #######
                segment_key = utils.insert_into_segment_table(
                    session,
                    segment_name,
                    brand_key,
                    current_user
                )

                keys["segment_key"] = segment_key

                st.success("SEG360_SEGMENT Updated")

                ####### SEG360_CLUSTER #######
                keys["segment_cluster_keys"] = utils.insert_into_cluster_table(
                    session,
                    keys["segment_key"],
                    segment_name,
                    cluster_names,
                    current_user
                )

                st.success("SEG360_CLUSTER Updated")

                ####### SEG360_FEATURE #######
                keys["segment_feature_keys"] = utils.insert_into_feature_table(
                    session,
                    keys["segment_key"],
                    features,
                    current_user
                )
                st.success("SEG360_FEATURE Updated")

                ####### SEG360_CLUSTER_USER #######
                utils.insert_into_cluster_user_table(
                    session,
                    cluster_names,
                    snowpark_df,
                    keys,
                    current_user
                )
                st.success("SEG360_CLUSTER_USER Updated")

                ####### SEG360_FEATURE_USER #######
                utils.insert_into_feature_user_table(
                    session,
                    features,
                    snowpark_df,
                    keys,
                    current_user
                )
                st.success("SEG360_FEATURE_USER Updated")

                ####### SEG360_CLUSTER_CREATION_REQUEST #######
                cluster_info = utils.insert_into_cluster_creation_request_table(
                    session,
                    segment_name,
                    cluster_names,
                    keys,
                    row_counts,
                    brand_key,
                    current_user,
                    summary_stats
                )
                st.success("SEG360_CLUSTER_CREATION_REQUEST Updated")
                st.write("Cluster Info in SEG360_CLUSTER_CREATION_REQUEST table:")
                st.json(cluster_info)

    else:
        st.warning(
            "⚠️ Please select at least one feature to be used for clustering")

# Import python packages
import streamlit as st
import pandas as pd
import time

from snowflake.snowpark.context import get_active_session

from snowflake.snowpark import functions as F

# Import custom utils
import utils


# Write directly to the app
st.title("Export to Punchh")
st.write(
  """This page can be used send created customer segments to Punchh.
  """
)

# Get the current credentials
session = get_active_session()

# Constants
##################################################### 
# NOTE: this is where to adjust input feature table
#####################################################
DATABASE = "EY"
ADMIN_SCHEMA = "ADMIN"
OUTPUT_SCHEMA = "EXPORT"
TASK_NAME = "SEG360_PROCESS_SEGMENT_CLUSTER_CREATION_TASK"

st.markdown("Export created clusters to Punchh here")

available_segment_df = session.table(f"{DATABASE}.{ADMIN_SCHEMA}.SEG360_CLUSTER_CREATION_REQUEST").filter(
    F.col("PUNCHH_CUSTOM_SEGMENT_ID").is_null()
).select(
    F.col("STATUS"),
    F.col("SEGMENT_CLUSTER_NAME"),
    F.col("ROW_COUNT")
).to_pandas()

available_segment_df.insert(0, "SELECTED", False)


# Display editable dataframe
# TODO only display clickable checkmark only if the status is ready
selected_df = st.data_editor(
    available_segment_df,
    column_config={
        "SELECTED": st.column_config.CheckboxColumn(
            "SELECTED",
            help="Check to proceed with this row (only available for READY status)",
            default=False,
        )
    },
    disabled=["STATUS", "SEGMENT_CLUSTER_NAME", "ROW_COUNT"],
    hide_index=True,
    use_container_width=True
)

# Get selected rows
selected_rows = selected_df[
    (selected_df["SELECTED"] == True) & 
    (selected_df["STATUS"] == "READY")
]

if not selected_rows.empty:
    st.info("If a segment has already been selected by a previous process, it will not show up in the table below.")
    st.write("Selected rows:")
    st.dataframe(selected_rows, hide_index=True)
    segments_to_punchh = selected_rows["SEGMENT_CLUSTER_NAME"]

if st.button("Queue selected segments for Punchh"):
    segments_to_punchh_list = "', '".join(segments_to_punchh)
    result = session.sql(
        f"""
        UPDATE {ADMIN_SCHEMA}.SEG360_CLUSTER_CREATION_REQUEST
        SET STATUS = 'REQUESTED'
        WHERE SEGMENT_CLUSTER_NAME in ('{segments_to_punchh_list}')
        """
    ).collect()

    session.sql(f"EXECUTE TASK {OUTPUT_SCHEMA}.{TASK_NAME}").collect()

    st.success("Punchh task executed sucessfully")

    time.sleep(2)
    st.rerun()
    
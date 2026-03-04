# Import python packages
import streamlit as st

st.set_page_config(page_title="Main Navigation", initial_sidebar_state="expanded")

# Write directly to the app
st.title("Segmentation360")
st.markdown(
  """
  ### Overview
  This app can be used to create customer clusters for targeted promotions.This tool uses unsupervised machine learning to group customer features into common clusters. 

  ### Navigation
  To navigate between pages, use the sidebar toggle in the top left.

  **Cluster Creation**: Where users can experiment with different configurations, create clusters, and save their results into Snowflake.
  
  **Punchh Exports**: Where users can export created segments into Punchh, so they can be used downstream as part of campaigns.
  """
)

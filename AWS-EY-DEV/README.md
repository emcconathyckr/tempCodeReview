# AWS-EY Project Sizzle Platform

A comprehensive customer analytics platform featuring machine learning models and interactive applications for customer segmentation, campaign optimization, and behavior analysis.

## Repository Structure

### `/notebooks`
Jupyter notebooks for exploratory data analysis and model development:

- **`exploratory/`**: Initial research and analysis notebooks

- **`inferencing/`**: Production inference notebooks
  - [CampaignIQ](notebooks/inferencing/campaign_effectiveness.ipynb)
  - [LoyaltyLens](notebooks/inferencing/future_loyalty_prediction.ipynb)
  - [RetentionRadar](notebooks/inferencing/dormancy_prediction.ipynb)
  - [Segmentation360](notebooks/inferencing/cluster_feature_creation.ipynb)
  - [CampaignPredict](notebooks/inferencing/campaign_predict.ipynb)
  - [OfferOptimizer](notebooks/inferencing/optimal_offers.ipynb)
  

### `/src`
Core Python modules and ML models:
This area will populated over the coming months and will house production code for the above models and notebooks. Each model will have the following folder structure:
```
/src
├── /campaign_iq
│   ├── /features
│   ├── /models
│   ├── /inference
│   └── utils.py
├── /loyalty_lens
│   ├── /features
│   ├── /models
│   ├── /inference
│   └── utils.py
└── /retention_radar
    ├── /features
    ├── /models
    ├── /inference
    └── utils.py
...
```

See [src/README.md](src/README.md) for detailed module documentation.

### `/streamlit_apps`
Interactive web applications:

- **`Segmentation360_DEV/`**: Development environment for customer segmentation dashboard
- **`Segmentation360_PROD/`**: Production customer segmentation application

## Getting Started

1. Clone the repository
3. Explore notebooks in [notebooks/exploratory/](notebooks/exploratory/)
4. Run Streamlit apps from [streamlit_apps/](streamlit_apps/)

## Features

- **Customer Segmentation**: RFM analysis and behavioral clustering
- **Dormancy Detection**: Identify at-risk customers
- **Campaign Analytics**: Performance prediction and optimization
- **Loyalty Analysis**: Discount usage and program effectiveness
- **Interactive Dashboards**: Real-time analytics via Streamlit

## Contributing

Follow the development workflow established in the exploratory notebooks and ensure all modules in [src/](src/) are properly documented.
"""
    Configs for handler.
"""

from decouple import Choices, config
from secret_config import get_secret

# Decouple always searches for Options in this order:
# - Environment variables ->
# - Repository: ini or .env file ->
# - Default argument passed to config
# Whichever is found first takes priority


# Environment Settings
# dev, test, prod are accepted values (used in snowflake query)
DEPLOY_ENV = config("DEPLOY_ENV", cast=Choices(["dev", "test", "prod"]))

# Logging Settings
LOGLEVEL = config("LOGLEVEL", default="INFO")

# Project Configs
ETL_DYNAMODB_TABLE = config("ETL_DYNAMODB_TABLE")
PROJECT_NAME = config("PROJECT_NAME")

# Avoid exposing sensitive secrets, use Secrets Manager
SECRETNAME_SHARED = config("SECRETNAME_SHARED")
SECRETNAME_UNIQUE = config("SECRETNAME_UNIQUE")
_secret_shared = get_secret(SECRETNAME_SHARED)[DEPLOY_ENV]
_secret_unique = get_secret(SECRETNAME_UNIQUE)[DEPLOY_ENV]

# Below are examples of how to get variables from the flattened files
# Snowflake vars from the shared config - remove if not using snowflake
SNOWFLAKE_USERNAME = _secret_shared[f"{DEPLOY_ENV}.snowflake.SNOWFLAKE_USERNAME"]
SNOWFLAKE_PASSWORD = _secret_shared[f"{DEPLOY_ENV}.snowflake.SNOWFLAKE_PASSWORD"]
SNOWFLAKE_ACCOUNT = _secret_shared[f"{DEPLOY_ENV}.snowflake.SNOWFLAKE_ACCOUNT"]
SNOWFLAKE_ROLE = _secret_shared[f"{DEPLOY_ENV}.snowflake.SNOWFLAKE_ROLE"]
SNOWFLAKE_WAREHOUSE = _secret_shared[f"{DEPLOY_ENV}.snowflake.SNOWFLAKE_WAREHOUSE"]
SNOWFLAKE_DATABASE = _secret_unique[f"{DEPLOY_ENV}.snowflake.SNOWFLAKE_DATABASE"]
SNOWFLAKE_SCHEMA = _secret_unique[f"{DEPLOY_ENV}.snowflake.SNOWFLAKE_SCHEMA"]
SNOWFLAKE_TABLE = _secret_unique[f"{DEPLOY_ENV}.snowflake.SNOWFLAKE_TABLE"]
QUERY_BATCH_SIZE = _secret_unique[f"{DEPLOY_ENV}.snowflake.QUERY_BATCH_SIZE"]

# API Called within Container
PUNCHH_API_HOST = _secret_unique[f"{DEPLOY_ENV}.punchh.PUNCHH_API"]
PUNCHH_APIKEY = _secret_unique[f"{DEPLOY_ENV}.punchh.PUNCHH_APIKEY"]

# ECS Configurations
CLUSTER = _secret_unique[f"{DEPLOY_ENV}.vpc.CLUSTER"]
TASK_DEFINITION = _secret_unique[f"{DEPLOY_ENV}.fargate.TASK_DEFINITION"]
SUBNETS = _secret_unique[f"{DEPLOY_ENV}.vpc.subnets.SUBNET1"]
SECURITY_GROUPS = _secret_unique[f"{DEPLOY_ENV}.vpc.security_groups.SG1"]
CONTAINER_NAME = _secret_unique[f"{DEPLOY_ENV}.fargate.CONTAINER_NAME"]

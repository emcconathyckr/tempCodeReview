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

# Project Configs
ETL_DYNAMODB_TABLE = config("ETL_DYNAMODB_TABLE")
PROJECT_NAME = config("PROJECT_NAME")

# Avoid exposing sensitive secrets, use Secrets Manager
SECRETNAME_SHARED = config("SECRETNAME_SHARED")
SECRETNAME_UNIQUE = config("SECRETNAME_UNIQUE")
_secret_shared = get_secret(SECRETNAME_SHARED)
_secret_unique = get_secret(SECRETNAME_UNIQUE)

# Below are examples of how to get variables from the flattened files
# Snowflake vars from the shared config - remove if not using snowflake
SNOWFLAKE_USERNAME = _secret_shared[f"{DEPLOY_ENV}.snowflake.SNOWFLAKE_USERNAME"]
SNOWFLAKE_PASSWORD = _secret_shared[f"{DEPLOY_ENV}.snowflake.SNOWFLAKE_PASSWORD"]
SNOWFLAKE_ACCOUNT = _secret_shared[f"{DEPLOY_ENV}.snowflake.SNOWFLAKE_ACCOUNT"]
SNOWFLAKE_ROLE = _secret_shared[f"{DEPLOY_ENV}.snowflake.SNOWFLAKE_ROLE"]
SNOWFLAKE_WAREHOUSE = _secret_shared[f"{DEPLOY_ENV}.snowflake.SNOWFLAKE_WAREHOUSE"]
SNOWFLAKE_DATABASE = _secret_shared[f"{DEPLOY_ENV}.snowflake.SNOWFLAKE_DATABASE"]
SNOWFLAKE_SCHEMA = _secret_shared[f"{DEPLOY_ENV}.snowflake.SNOWFLAKE_SCHEMA"]

# Source Configs are flattened - remove if not using source
SOURCE_HOST = _secret_unique[f"{DEPLOY_ENV}.source.SOURCE_HOST"]
SOURCE_PORT = int(_secret_unique[f"{DEPLOY_ENV}.source.SOURCE_PORT"])
SOURCE_USERNAME = _secret_unique[f"{DEPLOY_ENV}.source.SOURCE_USERNAME"]
SOURCE_PASSWORD = _secret_unique[f"{DEPLOY_ENV}.source.SOURCE_PASSWORD"]

# Firehose config - remove if you're not using Firehose
ETL_FIREHOSE_STREAM = config("ETL_FIREHOSE_STREAM")

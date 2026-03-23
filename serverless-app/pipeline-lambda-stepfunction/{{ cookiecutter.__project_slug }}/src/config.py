"""
    Configs for handler.
"""

from decouple import Choices, config
from helper import get_secret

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

# Source Configs
SOURCE_HOST = _secret_unique["source"]["SOURCE_HOST"]
SOURCE_PORT = int(_secret_unique["source"]["SOURCE_PORT"])
SOURCE_USERNAME = _secret_unique["source"]["SOURCE_USERNAME"]
SOURCE_PASSWORD = _secret_unique["source"]["SOURCE_PASSWORD"]

# FIXME: Remove if not needed
SNOWFLAKE_USERNAME = _secret_shared["snowflake"]["SNOWFLAKE_USERNAME"]
SNOWFLAKE_PASSWORD = _secret_shared["snowflake"]["SNOWFLAKE_PASSWORD"]
SNOWFLAKE_ACCOUNT = _secret_shared["snowflake"]["SNOWFLAKE_ACCOUNT"]
SNOWFLAKE_ROLE = _secret_shared["snowflake"]["SNOWFLAKE_ROLE"]
SNOWFLAKE_WAREHOUSE = _secret_shared["snowflake"]["SNOWFLAKE_WAREHOUSE"]
SNOWFLAKE_DATABASE = _secret_shared["snowflake"]["SNOWFLAKE_DATABASE"]
SNOWFLAKE_SCHEMA = _secret_shared["snowflake"]["SNOWFLAKE_SCHEMA"]
SNOWFLAKE_TABLE = _secret_shared["snowflake"]["SNOWFLAKE_TABLE"]


# SRC API Configs
CLIENT_ID = config("CLIENT_ID")
CLIENT_SECRET = config("CLIENT_SECRET")

# SRC SFTP Configs
STFP_HOST = config("STFP_HOST")
STFP_PORT = config("STFP_PORT", cast=int)
STFP_USERNAME = config("STFP_USERNAME")
STFP_PASSWORD = config("STFP_PASSWORD")

# SRC Snowflake Configs
SNOWFLAKE_USERNAME = config("SNOWFLAKE_USERNAME")
SNOWFLAKE_PASSWORD = config("SNOWFLAKE_PASSWORD")
SNOWFLAKE_ACCOUNT = config("SNOWFLAKE_ACCOUNT")
SNOWFLAKE_ROLE = config("SNOWFLAKE_ROLE")
SNOWFLAKE_WAREHOUSE = config("SNOWFLAKE_WAREHOUSE")
SNOWFLAKE_DATABASE = config("SNOWFLAKE_DATABASE")
SNOWFLAKE_SCHEMA = config("SNOWFLAKE_SCHEMA")
SNOWFLAKE_TABLE = config("SNOWFLAKE_TABLE")

# Environment Settings
# dev, test, prod are accepted values (used in snowflake query)
DEPLOY_ENV = config("DEPLOY_ENV", cast=Choices(["dev", "test", "prod"]))

# Logging Settings
LOGLEVEL = config("LOGLEVEL", default="INFO")

# Project Configs
ETL_DYNAMODB_TABLE = config("ETL_DYNAMODB_TABLE")
ETL_S3_BUCKET = config("ETL_S3_BUCKET")
PROJECT_NAME = config("PROJECT_NAME")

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
ETL_S3_BUCKET = config("ETL_S3_BUCKET")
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

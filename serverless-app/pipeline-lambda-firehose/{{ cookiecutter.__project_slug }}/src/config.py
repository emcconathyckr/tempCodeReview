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


# API General Settings
CLIENT_API_ID = config("CLIENT_API_ID")
CLIENT_API_SECRET = config("CLIENT_API_SECRET")

# Environment Settings
# dev, test, prod are accepted values (used in snowflake query)
DEPLOY_ENV = config("DEPLOY_ENV", cast=Choices(["dev", "test", "prod"]))

# Logging Settings
LOGLEVEL = config("LOGLEVEL", default="INFO")

# Project Configs
ETL_DYNAMODB_TABLE = config("ETL_DYNAMODB_TABLE")
ETL_FIREHOSE_STREAM = config("ETL_FIREHOSE_STREAM")
PROJECT_NAME = config("PROJECT_NAME")

# Avoid exposing sensitive secrets, use Secrets Manager
SECRETNAME_SHARED = config("SECRETNAME_SHARED")
SECRETNAME_UNIQUE = config("SECRETNAME_UNIQUE")
_secret_shared = get_secret(SECRETNAME_SHARED)[DEPLOY_ENV]
_secret_unique = get_secret(SECRETNAME_UNIQUE)[DEPLOY_ENV]

# Source Configs
CLIENT_1_API_ID = _secret_unique["client"]["CLIENT_1_API_ID"]
CLIENT_1_API_SECRET = _secret_unique["client"]["CLIENT_1_API_SECRET"]
CLIENT_2_API_ID = _secret_unique["client"]["CLIENT_2_API_ID"]
CLIENT_2_API_SECRET = _secret_unique["client"]["CLIENT_2_API_SECRET"]


# Constructed Configs
CLIENT_MAPPING = {
    "carlsjr": {
        "client_id": CLIENT_1_API_ID,
        "client_secret": CLIENT_1_API_SECRET,
    },
    "hardees": {
        "client_id": CLIENT_2_API_ID,
        "client_secret": CLIENT_2_API_SECRET,
    },
}

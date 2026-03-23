"""
Configs for handler.
"""

import sys

from decouple import Choices, config
from logger import log
from secret_config import get_secret

# Decouple always searches for Options in this order:
# - Environment variables ->
# - Repository: ini or .env file ->
# - Default argument passed to config
# Whichever is found first takes priority


# Environment Settings
# dev, test, prod are accepted values
try:
    DEPLOY_ENV = config("DEPLOY_ENV", cast=Choices(["dev", "test", "prod"]))
except Exception as e:
    log.error(f"Failed to load DEPLOY_ENV: {e}")
    sys.exit(1)

# Project Configs
try:
    ETL_DYNAMODB_TABLE = config("ETL_DYNAMODB_TABLE")
    PROJECT_NAME = config("PROJECT_NAME", "{{ cookiecutter.__project_slug }}")
except Exception as e:
    log.error(f"Failed to load required project configs: {e}")
    sys.exit(1)

# Avoid exposing sensitive secrets, use Secrets Manager
try:
    SECRETNAME_SHARED = config("SECRETNAME_SHARED")
    SECRETNAME_UNIQUE = config("SECRETNAME_UNIQUE")
    _secret_shared = get_secret(SECRETNAME_SHARED)
    _secret_unique = get_secret(SECRETNAME_UNIQUE)
except Exception as e:
    log.error(f"Failed to load secrets: {e}")
    sys.exit(1)

# Exaples of how to get variables from the flattened files - remove if not needed
# Snowflake vars from the shared config - remove if not using snowflake
try:
    SNOWFLAKE_USERNAME = _secret_shared[f"{DEPLOY_ENV}.snowflake.SNOWFLAKE_USERNAME"]
    SNOWFLAKE_PASSWORD = _secret_shared[f"{DEPLOY_ENV}.snowflake.SNOWFLAKE_PASSWORD"]
    SNOWFLAKE_ACCOUNT = _secret_shared[f"{DEPLOY_ENV}.snowflake.SNOWFLAKE_ACCOUNT"]
    SNOWFLAKE_ROLE = _secret_shared[f"{DEPLOY_ENV}.snowflake.SNOWFLAKE_ROLE"]
    SNOWFLAKE_WAREHOUSE = _secret_shared[f"{DEPLOY_ENV}.snowflake.SNOWFLAKE_WAREHOUSE"]
    SNOWFLAKE_DATABASE = _secret_shared[f"{DEPLOY_ENV}.snowflake.SNOWFLAKE_DATABASE"]
    SNOWFLAKE_SCHEMA = _secret_shared[f"{DEPLOY_ENV}.snowflake.SNOWFLAKE_SCHEMA"]
except KeyError as e:
    log.error(f"Missing Snowflake configuration key: {e}")
    sys.exit(1)

# Source Configs are flattened - remove if not using source
try:
    SOURCE_HOST = _secret_unique[f"{DEPLOY_ENV}.source.SOURCE_HOST"]
    SOURCE_PORT = int(_secret_unique[f"{DEPLOY_ENV}.source.SOURCE_PORT"])
    SOURCE_USERNAME = _secret_unique[f"{DEPLOY_ENV}.source.SOURCE_USERNAME"]
    SOURCE_PASSWORD = _secret_unique[f"{DEPLOY_ENV}.source.SOURCE_PASSWORD"]
except KeyError as e:
    log.error(f"Missing source configuration key: {e}")
    sys.exit(1)
except ValueError as e:
    log.error(f"Invalid source configuration value: {e}")
    sys.exit(1)

# Firehose config - remove if you're not using Firehose
try:
    ETL_FIREHOSE_STREAM = config("ETL_FIREHOSE_STREAM")
except Exception as e:
    log.error(f"Failed to load Firehose configuration: {e}")
    sys.exit(1)

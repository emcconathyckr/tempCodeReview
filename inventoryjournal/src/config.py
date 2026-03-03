"""
Configs for handler.
"""

from decouple import Choices, config

# Decouple always searches for Options in this order:
# - Environment variables ->
# - Repository: ini or .env file ->
# - Default argument passed to config

# Environment Settings
# dev, test, prod are accepted values (used in snowflake query)
DEPLOY_ENV = config("DEPLOY_ENV", cast=Choices(["dev", "test", "prod"]))

# Logging Settings
LOGLEVEL = config("LOGLEVEL", default="INFO")

# Project Configs
ETL_DYNAMODB_TABLE = config("ETL_DYNAMODB_TABLE")
ETL_FIREHOSE_GL_STREAM = config("ETL_FIREHOSE_GL_STREAM")
ETL_FIREHOSE_CP_STREAM = config("ETL_FIREHOSE_CP_STREAM")
ETL_FIREHOSE_PO_STREAM = config("ETL_FIREHOSE_PO_STREAM")
ETL_FIREHOSE_LO_STREAM = config("ETL_FIREHOSE_LO_STREAM")
ETL_FIREHOSE_CG_STREAM = config("ETL_FIREHOSE_CG_STREAM")
ETL_FIREHOSE_VPP_STREAM = config("ETL_FIREHOSE_VPP_STREAM")
PROJECT_NAME = config("PROJECT_NAME")

# Avoid exposing sensitive secrets, use Secrets Manager
SECRETNAME_SHARED = config("SECRETNAME_SHARED")
SECRETNAME_UNIQUE = config("SECRETNAME_UNIQUE")

import os

import snowflake.connector as sf
from snowflake.connector.errors import DatabaseError
from src.config import (
    QUERY_BATCH_SIZE,
    SNOWFLAKE_ACCOUNT,
    SNOWFLAKE_DATABASE,
    SNOWFLAKE_PASSWORD,
    SNOWFLAKE_ROLE,
    SNOWFLAKE_SCHEMA,
    SNOWFLAKE_USERNAME,
    SNOWFLAKE_WAREHOUSE,
)
from src.logger import log


def lambda_handler(event, context):
    batch_size = int(QUERY_BATCH_SIZE)
    print("starting lambda")
    # Connect to Snowflake
    try:
        conn = sf.connect(
            user=SNOWFLAKE_USERNAME,
            password=SNOWFLAKE_PASSWORD,
            account=SNOWFLAKE_ACCOUNT,
            role=SNOWFLAKE_ROLE,
            warehouse=SNOWFLAKE_WAREHOUSE,
            database=SNOWFLAKE_DATABASE,
            schema=SNOWFLAKE_SCHEMA,
        )

    except DatabaseError as err:
        if err.errno == 250001:
            log_to_cloudwatch("Incorrect username or password")
        else:
            raise err
    except Exception as err:
        log_to_cloudwatch(err)
        raise err

    print("Successfully connected to Snowflake for select")

    cursor = conn.cursor()
    cursor.execute("SELECT COUNT(*) FROM loyalty_campaign_expire")
    total_records = cursor.fetchone()[0]

    # Generate offset/limit query plans
    plans = []
    for offset in range(0, total_records, batch_size):
        plans.append(
            {
                "offset": f"{offset}",
                "limit": f"{batch_size}",
                "jobId": f"job-{offset}-{batch_size}",
            }
        )

    cursor.close()
    conn.close()
    print(f"Plans::: {plans}")
    return plans


def log_to_cloudwatch(message):
    print(message)

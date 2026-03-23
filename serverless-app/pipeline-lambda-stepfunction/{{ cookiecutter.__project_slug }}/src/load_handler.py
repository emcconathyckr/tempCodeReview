"""
    AWS lambda to load for {{ cookiecutter.project_name}}
"""

from typing import Any

from config import PROJECT_NAME
from helper import get_s3_data, insert_sql_data, record_job_status
from logger import log


def lambda_handler(
    event: dict[dict[Any, str]], context: dict[dict[Any, str]]
) -> dict[str, Any]:
    """Load into raw Snowflake Tables.

    :dict event: Stepfunction InputPath Payload passed from extract
    :dict context: Provide info about lambda execution environment
    :returns: JSON message dict with body response
    """
    job_id = event["job"]["id"]
    job_history = event["job"]["history"]
    error_list = event["detail"]["errors"]

    # TODO: Decouple this by passing workflow processing to Stepfunction
    if event["detail"]["statusCode"] == 400 or event["detail"]["statusCode"] == 422:
        job_history.append(f"load.{PROJECT_NAME}.skipped")
        return event

    try:
        s3_info = event["detail"]["body"]["s3_info"]
        s3_bucket = s3_info["bucket"]
        s3_key = s3_info["key"]
        file_type = s3_info["filetype"]
        data = get_s3_data(s3_bucket, s3_key, file_type)

        # Get vendor ID requests from Snowflake
        tbl = f"XXXXX.XXXXXX.XXXXX"
        result = load_into_tables(tbl, data)

    except Exception as err:
        status_code = 400
        job_history.append(f"load.{PROJECT_NAME}.failed")
        error_list.append(f"Unexpected {err}, {type(err)}")
    else:
        status_code = 200
        job_history.append(f"load.{PROJECT_NAME}.succeeded")
        event["detail"]["body"]["result"] = result
    finally:
        event["detail"]["statusCode"] = status_code
        # Record the job status in DynamoDB
        # Send the updated event as a message to next step
        log.info(event)
        record_job_status(job_id, "loaded")
        return event


def load_into_tables(tbl: str, data: list[dict[str, Any]]) -> int:
    """
    Load data into tables.

    :str tbl: Snowflake schema and table name
    :list data: Rows to insert into the provided table
    :returns: Number of inserted rows
    """
    query = f"""
        insert into {tbl} (xxx, xxxx, xxxxx)
        select $1, $2, parse_json($3)
        from values (%s, %s, %s)
    """
    data = insert_sql_data(query, data)
    return data


if __name__ == "__main__":
    import json
    import sys

    event_path = sys.argv[1]
    with open(event_path, "r") as f:
        event = json.load(f)
        lambda_handler(event, {})

"""
    AWS lambda to extract data from {{ cookiecutter.project_name}}.
"""

import json
from typing import Any

from config import PROJECT_NAME
from helper import load_sftp_data, record_job_status


def lambda_handler(
    event: dict[dict[Any, str]], context: dict[dict[Any, str]]
) -> dict[str, Any]:
    """Extract and Transform data for eventual load into raw Snowflake Tables.

    :events.APIGatewayProxyEventV2 event: POST data from AWS Api Gateway V2
    :context_.Context context: Provide info about lambda execution environment
    :returns: JSON message dict with a body containing s3_info: bucket, key
    """
    # Lambda Proxy Integration, body is a JSON-Document
    event_body = json.loads(event.get("body"))

    job_id = event_body["job"]["id"]
    job_history = event_body["job"]["history"]
    error_list = event_body["detail"]["errors"]

    # If incorrect action submitted, exit job
    if event_body["detail"]["action"] != "run":
        # 422 Unprocessable Content
        status_code = 422
        event_body["detail"]["statusCode"] = status_code
        job_history.append(f"extract.{PROJECT_NAME}.skipped")
        job_history.append(f"load.{PROJECT_NAME}.skipped")
        error_list.append(f"{status_code} Unprocessable Content Action")

        outgoing_event = create_outgoing_message(status_code, event_body)
        return outgoing_event

    # Start processing
    try:
        # Extract data from sftp and send to s3 for loading to snowflake
        extracted_data = load_sftp_data()
        record_job_status(job_id, "extracted")

    except Exception as err:
        status_code = 500
        job_history.append(f"extract.{PROJECT_NAME}.failed")
        job_history.append(f"load.{PROJECT_NAME}.failed")
        error_list.append(f"Unexpected: {err}, {type(err)}")
    else:
        status_code = 200
        event_body["detail"]["body"] = {"result": len(extracted_data)}
        # Currently check the len of data_info to see if load was successful
        if len(extracted_data) > 0:
            job_history.append(f"load.{PROJECT_NAME}.succeeded")
            record_job_status(job_id, "loaded")
    finally:
        event_body["detail"]["statusCode"] = status_code
        outgoing_event = create_outgoing_message(status_code, event_body)
        return outgoing_event


def create_outgoing_message(status_code: int, body: dict) -> dict:
    """
    Create and format expected aws proxy lambda outgoing message.

    :str status_code: Response status code to be sent
    :dict body: Body of message to be sent to as response
    :returns: dict containing statuscode, headers, body
    """
    outgoing_event = {
        "statusCode": status_code,
        "headers": {
            "Content-Type": "application/json",
            "Access-Control-Allow-Origin": "*",
        },
        "body": json.dumps(body),
        "isBase64Encoded": False,
    }
    return outgoing_event


if __name__ == "__main__":
    import json
    import sys

    event_path = sys.argv[1]
    with open(event_path, "r") as f:
        event = json.load(f)
        event["body"] = json.dumps(event["body"])
        print(lambda_handler(event, {}))

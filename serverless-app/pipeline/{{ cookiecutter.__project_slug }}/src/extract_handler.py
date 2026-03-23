"""
AWS lambda to extract data from {{ cookiecutter.project_name}}.
"""

import json
from typing import Any

from config import PROJECT_NAME
from helper import record_job_status


def lambda_handler(event: dict[dict[Any, str]]) -> dict[str, Any]:
    """Extract and load data into raw Snowflake Tables.

    :events.APIGatewayProxyEventV2 event: POST data from AWS Api Gateway V2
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
        # Extract data from source and send to db
        extracted_data = extract_source_data()
        record_job_status(job_id, "extracted")
        job_result = load_extracted_data(extracted_data)

    except Exception as err:
        status_code = 500
        job_history.append(f"extract.{PROJECT_NAME}.failed")
        job_history.append(f"load.{PROJECT_NAME}.failed")
        error_list.append(f"Unexpected: {err}, {type(err)}")
    else:
        status_code = 200
        event_body["detail"]["body"] = {"result": job_result}
        # Currently check the len of job_result to see if load was successful
        if job_result > 0:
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


def extract_source_data() -> list:
    """Extract data from source.

    :returns: list of data info
    """
    extracted_data = []
    # FIXME: Implement data extraction logic here
    # Call source API or any other data source
    # JSON and get data back as list of dicts etc

    return extracted_data


def load_extracted_data(extracted_data) -> int:
    """Load data from extracted source.

    :returns: int of resulting load into db
    """
    result = len(extracted_data)
    # FIXME: Implement data loading logic here
    # Do some logic to load data into db and get result

    return result


if __name__ == "__main__":
    import json
    import sys

    event_path = sys.argv[1]
    with open(event_path, "r") as f:
        event = json.load(f)
        event["body"] = json.dumps(event["body"])
        print(lambda_handler(event, {}))

"""
AWS lambda to extract data from {{ cookiecutter.project_name}}.
"""

import json
import sys
from typing import Any, Dict, Optional

from config import PROJECT_NAME
from helper import record_job_status
from logger import log

# HTTP Status Codes
HTTP_OK = 200
HTTP_UNPROCESSABLE = 422
HTTP_SERVER_ERROR = 500


def lambda_handler(
    event: Dict[str, Any], context: Optional[Any] = None
) -> Dict[str, Any]:
    """Extract and load data into raw Snowflake Tables.

    :param event: POST data from AWS Api Gateway V2 or direct invocation
    :param context: Lambda context object (unused but required by AWS)
    :returns: JSON message dict with a body containing result info
    """
    try:
        # Lambda Proxy Integration, body is a JSON-Document
        body = event.get("body")
        if body is None:
            raise ValueError("Missing 'body' in event")

        # Handle both string and dict body formats
        if isinstance(body, str):
            event_body = json.loads(body)
        elif isinstance(body, dict):
            event_body = body
        else:
            raise ValueError(f"Invalid body type: {type(body)}")
    except (json.JSONDecodeError, ValueError) as e:
        log.error(f"Failed to parse event body: {e}")
        return create_error_response(
            HTTP_UNPROCESSABLE, f"Invalid request body: {str(e)}"
        )

    # Validate required fields
    try:
        job_id = event_body["job"]["id"]
        job_history = event_body["job"]["history"]
        error_list = event_body["detail"]["errors"]
        action = event_body["detail"]["action"]
    except KeyError as e:
        log.error(f"Missing required field in event body: {e}")
        return create_error_response(
            HTTP_UNPROCESSABLE, f"Missing required field: {str(e)}"
        )

    log.info(f"Processing job {job_id} with action '{action}'")

    # If incorrect action submitted, exit job
    if action != "run":
        log.warning(f"Invalid action '{action}' for job {job_id}")
        event_body["detail"]["statusCode"] = HTTP_UNPROCESSABLE
        job_history.append(f"extract.{PROJECT_NAME}.skipped")
        job_history.append(f"load.{PROJECT_NAME}.skipped")
        error_list.append(f"Unprocessable action: expected 'run', got '{action}'")

        return create_outgoing_message(HTTP_UNPROCESSABLE, event_body)

    # Start processing
    status_code = HTTP_SERVER_ERROR
    try:
        log.info(f"Starting extraction for job {job_id}")
        extracted_data = extract_source_data()

        log.info(f"Recording extraction status for job {job_id}")
        record_job_status(job_id, "extracted")

        log.info(f"Starting load for job {job_id}")
        job_result = load_extracted_data(extracted_data)

        status_code = HTTP_OK
        event_body["detail"]["body"] = {"result": job_result}

        if job_result > 0:
            job_history.append(f"load.{PROJECT_NAME}.succeeded")
            record_job_status(job_id, "loaded")
            log.info(f"Successfully loaded {job_result} records for job {job_id}")
        else:
            log.info(f"No records to load for job {job_id}")

    except ValueError as err:
        log.error(f"Validation error in job {job_id}: {err}")
        job_history.append(f"extract.{PROJECT_NAME}.failed")
        job_history.append(f"load.{PROJECT_NAME}.failed")
        error_list.append(f"Validation error: {str(err)}")
        status_code = HTTP_UNPROCESSABLE

    except Exception as err:
        log.exception(f"Unexpected error in job {job_id}: {err}")
        job_history.append(f"extract.{PROJECT_NAME}.failed")
        job_history.append(f"load.{PROJECT_NAME}.failed")
        error_list.append(f"Unexpected error: {str(err)}")
        status_code = HTTP_SERVER_ERROR

    finally:
        event_body["detail"]["statusCode"] = status_code
        outgoing_event = create_outgoing_message(status_code, event_body)
        return outgoing_event


def create_outgoing_message(status_code: int, body: Dict[str, Any]) -> Dict[str, Any]:
    """Create and format expected AWS proxy lambda outgoing message.

    :param status_code: Response status code to be sent
    :param body: Body of message to be sent as response
    :returns: dict containing statuscode, headers, body
    """
    return {
        "statusCode": status_code,
        "headers": {
            "Content-Type": "application/json",
            "Access-Control-Allow-Origin": "*",
        },
        "body": json.dumps(body),
        "isBase64Encoded": False,
    }


def create_error_response(status_code: int, error_message: str) -> Dict[str, Any]:
    """Create a standardized error response.

    :param status_code: HTTP status code
    :param error_message: Error message to return
    :returns: Formatted error response
    """
    body = {
        "detail": {
            "statusCode": status_code,
            "errors": [error_message],
        }
    }
    return create_outgoing_message(status_code, body)


def extract_source_data() -> list:
    """Extract data from source.

    :returns: list of data records
    :raises: ValueError if extraction fails validation
    :raises: Exception for other extraction errors
    """
    extracted_data = []
    # FIXME: Implement data extraction logic here
    # Call source API or any other data source
    # Example:
    # try:
    #     response = requests.get(SOURCE_URL, timeout=30)
    #     response.raise_for_status()
    #     extracted_data = response.json()
    # except requests.exceptions.RequestException as e:
    #     log.error(f"Failed to extract data: {e}")
    #     raise

    log.info(f"Extracted {len(extracted_data)} records")
    return extracted_data


def load_extracted_data(extracted_data: list) -> int:
    """Load data from extracted source.

    :param extracted_data: List of records to load
    :returns: Number of records successfully loaded
    :raises: ValueError if data validation fails
    :raises: Exception for other loading errors
    """
    if not isinstance(extracted_data, list):
        raise ValueError(f"Expected list, got {type(extracted_data)}")

    result = len(extracted_data)
    # FIXME: Implement data loading logic here
    # Example:
    # try:
    #     loaded_count = database.bulk_insert(extracted_data)
    #     log.info(f"Loaded {loaded_count} records to database")
    #     return loaded_count
    # except Exception as e:
    #     log.error(f"Failed to load data: {e}")
    #     raise

    log.info(f"Loaded {result} records")
    return result


if __name__ == "__main__":
    """Allow running as standalone script for ECS or local testing."""
    if len(sys.argv) < 2:
        log.error("Usage: python lambda_handler.py <event_json_file>")
        sys.exit(1)

    event_path = sys.argv[1]

    try:
        with open(event_path, "r") as f:
            event = json.load(f)

        # Ensure body is a string for Lambda proxy integration format
        if "body" in event and isinstance(event["body"], dict):
            event["body"] = json.dumps(event["body"])

        log.info(f"Processing event from {event_path}")
        result = lambda_handler(event, None)

        print(json.dumps(result, indent=2))

        # Exit with appropriate code based on status
        status_code = result.get("statusCode", 500)
        sys.exit(0 if status_code == HTTP_OK else 1)

    except FileNotFoundError:
        log.error(f"Event file not found: {event_path}")
        sys.exit(1)
    except json.JSONDecodeError as e:
        log.error(f"Invalid JSON in event file: {e}")
        sys.exit(1)
    except Exception as e:
        log.exception(f"Unexpected error: {e}")
        sys.exit(1)

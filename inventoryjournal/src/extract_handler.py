import asyncio
import json
from typing import Any, Dict
from requests.exceptions import Timeout, RequestException, HTTPError

from config import PROJECT_NAME
from ct_api_processing import (
    extract_and_load_paginated_api,
    extract_and_load_purchase_order_details,
    extract_api_data,
)
from ct_firehose_retry import send_to_firehose_with_retry
from helper import record_job_status
from logger import log
from secret_config import (
    API_CONFIG_DELTA,
    API_CONFIG_HIST,
    API_TYPE_MAP,
    PAGINATED_APIS,
)


def lambda_handler(event, context):
    """AWS Lambda wrapper to run async function correctly"""
    return asyncio.run(async_lambda_handler(event, context))


async def async_lambda_handler(
    event: dict[dict[Any, str]], context: dict[dict[Any, str]]
) -> dict[str, Any]:
    """Extract and Load data for eventual load into raw Snowflake Tables."""
    # Lambda Proxy Integration, body is a JSON-Document
    event_body = json.loads(event.get("body"))

    media_type = "application/json"
    job_id = event_body["job"]["id"]
    job_history = event_body["job"]["history"]
    error_list = event_body["detail"]["errors"]
    extracted_data_items = []
    loaded_data_items = []
    result = None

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

    api_type_code = event_body.get("detail", {}).get("apiType")
    load_type = event_body.get("detail", {}).get("loadType", "hist")

    log.info(f"Received API type code: {api_type_code}, Load type: {load_type}")

    api_type = API_TYPE_MAP.get(api_type_code, api_type_code)

    # Select the appropriate API config based on load type
    API_CONFIG = API_CONFIG_HIST if load_type.lower() == "hist" else API_CONFIG_DELTA

    if api_type not in API_CONFIG:
        log.error(f"Unknown API type: {api_type}")
        status_code = 400
        job_history.append(f"extract.{PROJECT_NAME}.failed")
        job_history.append(f"load.{PROJECT_NAME}.skipped")
        error_list.append(f"Unknown API type: {api_type}")

        outgoing_event = create_outgoing_message(status_code, event_body)
        return outgoing_event

    log.info(f"Using API type: {api_type} with {load_type} configuration")

    # Start processing
    try:
        # Special handling for purchase orders with delta load type
        if api_type == "purchase_orders" and load_type.lower() == "delta":
            # Get the API config for purchase orders
            api_config = API_CONFIG.get("purchase_orders", {})
            minutes_since_update = api_config.get("params", {}).get(
                "minutesSinceUpdate", 2880
            )

            log.info(
                f"Processing purchase orders with minutesSinceUpdate: {minutes_since_update}"
            )

            # Use the detailed purchase order extraction logic
            load_result = await extract_and_load_purchase_order_details(
                job_id, media_type, minutes_since_update
            )
            job_history.append(f"extract.{PROJECT_NAME}.{api_type}.succeeded")
            job_history.append(f"load.{PROJECT_NAME}.{api_type}.succeeded")
            record_job_status(job_id, f"{api_type}_loaded")

            total_records = load_result.get("loaded_records", 0)
            total_invoices = load_result.get("total_invoices", 0)
            result = f"{total_records} records processed across {total_invoices} invoices for {api_type}"

            event_body["detail"]["body"] = load_result
            event_body["detail"]["body"]["result"] = result
            status_code = 200

        # Special handling for purchase orders with hist load type
        elif api_type == "purchase_orders" and load_type.lower() == "hist":
            # Get the API config for purchase orders
            api_config = API_CONFIG.get("purchase_orders", {})
            minutes_since_update = api_config.get("params", {}).get(
                "minutesSinceUpdate", 10080
            )

            log.info(
                f"Processing purchase orders (hist) with minutesSinceUpdate: {minutes_since_update}"
            )

            # Use the detailed purchase order extraction logic for hist as well
            load_result = await extract_and_load_purchase_order_details(
                job_id, media_type, minutes_since_update
            )
            job_history.append(f"extract.{PROJECT_NAME}.{api_type}.succeeded")
            job_history.append(f"load.{PROJECT_NAME}.{api_type}.succeeded")
            record_job_status(job_id, f"{api_type}_loaded")

            total_records = load_result.get("loaded_records", 0)
            total_invoices = load_result.get("total_invoices", 0)
            result = f"{total_records} records processed across {total_invoices} invoices for {api_type}"

            event_body["detail"]["body"] = load_result
            event_body["detail"]["body"]["result"] = result
            status_code = 200

        # Determine if this API requires pagination (for hist loads)
        elif api_type in PAGINATED_APIS and load_type.lower() == "hist":
            # Handle paginated APIs
            load_result = await extract_and_load_paginated_api(
                api_type, job_id, media_type, API_CONFIG
            )
            job_history.append(f"extract.{PROJECT_NAME}.{api_type}.succeeded")
            job_history.append(f"load.{PROJECT_NAME}.{api_type}.succeeded")
            record_job_status(job_id, f"{api_type}_loaded")

            total_records = load_result.get("total_records", 0)
            total_pages = load_result.get("total_pages", 0)
            result = f"{total_records} records processed across {total_pages} pages for {api_type}"

            event_body["detail"]["body"] = load_result
            event_body["detail"]["body"]["result"] = result
            status_code = 200
        else:
            # Handle non-paginated APIs
            extracted_data_items = extract_api_data(api_type, API_CONFIG)
            job_history.append(f"extract.{PROJECT_NAME}.{api_type}.succeeded")
            record_job_status(job_id, f"{api_type}_extracted")

            # Send to Load (Firehose)
            loaded_data_items = await send_to_firehose_with_retry(
                extracted_data_items, media_type, api_type
            )
            log.debug(f"Loaded: {loaded_data_items}")

            # Check Firehose output to see if load was successful
            if loaded_data_items.get("failed_put_count") == 0:
                job_history.append(f"load.{PROJECT_NAME}.{api_type}.succeeded")
                record_job_status(job_id, f"{api_type}_loaded")

                records_loaded = loaded_data_items.get("successful_records", 0)
                result = f"{records_loaded} records processed for {api_type}"

                event_body["detail"]["body"] = loaded_data_items
                event_body["detail"]["body"]["result"] = result
                status_code = 200
            else:
                status_code = 500
                job_history.append(f"load.{PROJECT_NAME}.{api_type}.failed")
                error_list.append(
                    f"Failed to load some records: {loaded_data_items.get('failed_put_count')} failures"
                )
    except HTTPError as e:
        # HTTP errors from the API
        status_code = e.response.status_code if e.response else 500
        
        error_map = {
            400: "validation_error",
            401: "authorization_failed",
            404: "not_found",
            500: "api_internal_error",
            503: "api_maintenance",
            504: "api_timeout",
        }
        
        error_type = error_map.get(status_code, "http_error")
        
        job_history.append(f"extract.{PROJECT_NAME}.{api_type}.{error_type}")
        job_history.append(f"load.{PROJECT_NAME}.{api_type}.skipped")
        
        error_message = f"HTTP {status_code}: {str(e)}"
        error_list.append(error_message)
        
        log.error(f"HTTP Error for {api_type}: {error_message}")
        
        # For 404, treat as "no data" rather than failure
        if status_code == 404:
            status_code = 200
            result = f"No data found for {api_type} (404 response)"
            event_body["detail"]["body"] = {"result": result}
        
    except Timeout as e:
        # Timeout errors
        status_code = 504
        job_history.append(f"extract.{PROJECT_NAME}.{api_type}.timeout")
        job_history.append(f"load.{PROJECT_NAME}.{api_type}.skipped")
        error_message = f"Request timeout for {api_type}: {str(e)}"
        error_list.append(error_message)
        log.error(error_message)
        
    except RequestException as e:
        # General request errors (network, connection, etc.)
        status_code = 502
        job_history.append(f"extract.{PROJECT_NAME}.{api_type}.request_failed")
        job_history.append(f"load.{PROJECT_NAME}.{api_type}.skipped")
        error_message = f"Request failed for {api_type}: {str(e)}"
        error_list.append(error_message)
        log.error(error_message)
        
    except json.JSONDecodeError as e:
        # API returned invalid JSON
        status_code = 502
        job_history.append(f"extract.{PROJECT_NAME}.{api_type}.invalid_response")
        job_history.append(f"load.{PROJECT_NAME}.{api_type}.skipped")
        error_message = f"Invalid JSON response from {api_type}: {str(e)}"
        error_list.append(error_message)
        log.error(error_message)
        
    except Exception as err:
        # Catch-all for unexpected errors
        status_code = 500
        job_history.append(f"extract.{PROJECT_NAME}.{api_type}.failed")
        job_history.append(f"load.{PROJECT_NAME}.{api_type}.failed")
        error_message = f"Unexpected error: {err}, {type(err).__name__}"
        error_list.append(error_message)
        log.error(error_message)
        
    finally:
        event_body["detail"]["statusCode"] = status_code

        if result:
            event_body["result"] = result

        outgoing_event = create_outgoing_message(status_code, event_body)
        return outgoing_event


def create_outgoing_message(status_code: int, body: dict) -> dict:
    """Create and format expected AWS proxy lambda outgoing message."""
    try:
        body = json.dumps(body)
    except TypeError as e:
        body = json.dumps({"error": f"Failed to serialize response: {str(e)}"})

    return {
        "statusCode": status_code,
        "headers": {
            "Content-Type": "application/json",
            "Access-Control-Allow-Origin": "*",
        },
        "body": body,
        "isBase64Encoded": False,
    }


if __name__ == "__main__":
    import json
    import sys

    event_path = sys.argv[1]
    with open(event_path, "r") as f:
        event = json.load(f)
        event["body"] = json.dumps(event["body"])
        lambda_handler(event, {})

"""
    AWS lambda to extract data from API source for "{{ cookiecutter.project_name }}".
"""

import asyncio
import base64
import hashlib
import hmac
import json
import time
from typing import Any

import aiohttp
from aiohttp import ClientSession
from config import CLIENT_MAPPING, PROJECT_NAME
from helper import coro_flattened_result_generator, record_job_status, send_data_stream
from logger import log


def lambda_handler(
    event: dict[dict[Any, str]], context: dict[dict[Any, str]]
) -> dict[str, Any]:
    """Extract and Load data for eventual load into raw Snowflake Tables.

    :events.APIGatewayProxyEventV2 event: POST data from AWS Api Gateway V2
    :context_.Context context: Provide info about lambda execution environment
    :returns: JSON message dict with a body containing status, header, body
    """
    # Lambda Proxy Integration, body is a JSON-Document
    event_body = json.loads(event.get("body"))

    file_type = "json"
    job_id = event_body["job"]["id"]
    job_history = event_body["job"]["history"]
    error_list = event_body["detail"]["errors"]
    extracted_data_items = []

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
        # Extract data (and send to Firehose)
        data_info = asyncio.run(main())
        job_history.append(f"extract.{PROJECT_NAME}.succeeded")
        record_job_status(job_id, "extracted")
    except Exception as err:
        status_code = 500
        job_history.append(f"extract.{PROJECT_NAME}.failed")
        job_history.append(f"load.{PROJECT_NAME}.failed")
        error_list.append(f"Unexpected: {err}, {type(err)}")
    else:
        status_code = 200
        event_body["detail"]["body"] = data_info

        # Check to firehose output to see if load was successful
        if data_info.get("failed_put_count") == 0:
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


def create_signature(string_to_sign: list[str], client_secret: str) -> str:
    """
    Construct sha256 hmac signature for message authentication.

    :list string_to_sign: Constructed string from required OLO params
    :str client_secret: Client secret required by OLO Api
    :returns: base64 encoded auth signature required by OLO Api
    """
    signature = hmac.new(
        key=bytes(client_secret, "utf-8"),
        msg=bytes(string_to_sign, "utf-8"),
        digestmod=hashlib.sha256,
    ).digest()
    return base64.b64encode(signature).decode()


def get_current_gmt_date() -> str:
    """
    Get date properly formatted for request header.

    :returns: str of current date e.g. "Mon, 12 Feb 2024 20:00:24 GMT"
    """
    date_time = time.strftime("%a, %d %b %Y %H:%M:%S %Z", time.gmtime())
    return f"{date_time}"


# FIXME: Update remove the unused code below if not needed
# TODO: Replace with proper api_root, auth_bearer_token, request_path
def create_request(
    client_id: str,
    client_secret: str,
    payload: dict = {},
) -> list[str, Any]:
    """
    Construct request using client id, secrets, and auth.

    :str client_id: Brand specific api client id
    :str client_secret: Brand specific api client secret
    :dict payload: Payload to send to API if provided
    :returns: List of request params needed for successful request
    """
    api_root = "https://xxxx.api.xxx.xxxx"
    auth_bearer_token = "ClientSignature"
    content_type = "application/json"
    request_date = get_current_gmt_date()
    request_method = "GET"
    request_path = f"/vX.X/xxxxxxx/xxxxxx/xxxxxxxxx"

    payload_body = str(payload) if payload else ""
    body = base64.b64encode(
        hashlib.sha256(payload_body.encode("utf-8")).digest()
    ).decode()
    string_to_sign = "\n".join(
        [client_id, request_method, content_type, body, request_path, request_date]
    )
    signature = create_signature(string_to_sign, client_secret)

    auth = f"{auth_bearer_token} {client_id}:{signature}"
    headers = {
        "Authorization": auth,
        "Date": request_date,
        "Content-Type": content_type,
    }
    # Request path already includes the forward slash
    url = api_root + request_path
    log.debug(f"signature: {signature}")

    request_params = [url, headers, payload]
    return request_params


async def get_response_async(
    request_params: list,
    session: aiohttp.ClientSession,
    sem: asyncio.Semaphore,
) -> dict[str, Any]:
    """
    Get data from API (ASYNC).

    :list request_params: List request params for complete request
        eg.: url, headers, payload
    :ClientSession session: aiohttp.ClientSession
    :Semaphore sem: asyncio.Semaphore
    :returns: dict of response with number and id
    """
    url, headers, payload = request_params
    response_body = {}

    async with sem, session.request(
        method="GET", url=url, headers=headers, data=payload
    ) as response:
        try:
            assert response.status == 200
            response_body = await response.json()
        except Exception as err:
            log.error(f"Generic error occurred for GET request: {err}")
    return {"response_body": response_body}


# TODO: Redo according to use case if multi-clients or brand creds
async def main():
    """Extract data asynchronously via requests.

    :dict event: POST data from AWS Api Gateway V2
    :dict context: Provide info about lambda execution environment
    :returns: JSON message dict with a body containing data_info
    """
    all_requests = []
    request_batch_size = 500

    for k in CLIENT_MAPPING.keys():
        client_id = CLIENT_MAPPING[k]["client_id"]
        client_secret = CLIENT_MAPPING[k]["client_secret"]
        all_requests.append(create_request(client_id, client_secret))

    sem = asyncio.Semaphore(request_batch_size)
    async with ClientSession() as session:
        coroutines = [
            get_response_async(req_package, session, sem)
            for req_package in all_requests
        ]
        response_stream = coro_flattened_result_generator(coroutines)
        return await send_data_stream(response_stream, "json")


if __name__ == "__main__":
    import json
    import sys

    event_path = sys.argv[1]
    with open(event_path, "r") as f:
        event = json.load(f)
        event["body"] = json.dumps(event["body"])
        lambda_handler(event, {})

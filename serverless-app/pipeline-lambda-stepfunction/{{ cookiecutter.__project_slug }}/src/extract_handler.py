"""
    AWS lambda to extract data for  {{ cookiecutter.project_name}}
"""

import asyncio
import base64
import hashlib
import hmac
import time
from typing import Any

import aiohttp
from aiohttp import ClientSession
from config import (
    CLIENT_ID,
    CLIENT_SECRET,
    DEPLOY_ENV,
    PROJECT_NAME,
    SNOWFLAKE_DATABASE,
    SNOWFLAKE_SCHEMA,
    SNOWFLAKE_TABLE,
)
from helper import get_sql_data, record_job_status, store_s3_data
from logger import log


def lambda_handler(
    event: dict[dict[Any, str]], context: dict[dict[Any, str]]
) -> dict[str, Any]:
    """Extract and Transform 'removed menu item' data
    for eventual load into raw Snowflake Tables.

    :events.APIGatewayProxyEventV2 event: POST data from AWS Api Gateway V2
    :context_.Context context: Provide info about lambda execution environment
    :returns: JSON message dict with a body containing s3_info: bucket, key
    """
    job_id = event["job"]["id"]
    job_history = event["job"]["history"]
    error_list = event["detail"]["errors"]

    # If incorrect action submitted, exit job
    if event["detail"]["action"] != "run":
        # 422 Unprocessable Content
        status_code = 422
        event["detail"]["statusCode"] = status_code
        job_history.append(f"extract.{PROJECT_NAME}.skipped")
        error_list.append(f"{status_code} Unprocessable Content Action")
        return event

    all_86ed_items = []
    try:
        all_86ed_items = asyncio.run(main())
        print(all_86ed_items)
        file_type = "json"
        s3_info = store_s3_data(all_86ed_items, file_type)
    except Exception as err:
        status_code = 400
        job_history.append(f"extract.{PROJECT_NAME}.failed")
        error_list.append(f"Unexpected {err}, {type(err)}")
    else:
        status_code = 200
        job_history.append(f"extract.{PROJECT_NAME}.succeeded")
        event["detail"]["body"] = {}
        event["detail"]["body"]["s3_info"] = s3_info
    finally:
        event["detail"]["statusCode"] = status_code
        # Send the updated event as a message to next step
        log.info(event)
        record_job_status(job_id, "extracted")
        return event


def get_vendor_identifiers(fixme_var) -> list[tuple[str, Any]]:
    """
    Get ids from Snowflake for all brands.

    :str fixme_var: FIXME
    :returns: Table results returned
    """
    env = DEPLOY_ENV
    # FIXME: Removed if unneeded
    query = (
        f"-- {fixme_var} "
        f"select 1"
        f"from {SNOWFLAKE_DATABASE}.{SNOWFLAKE_SCHEMA}.{SNOWFLAKE_TABLE} tbl"
    )
    data = get_sql_data(query)
    return data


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


# Async Run
def create_request(
    vendor_id: str,
    client_id: str,
    client_secret: str,
    payload: dict = {},
) -> tuple[str, Any]:
    """
    Get data from API using a sequential call.

    :str unit_number: Restaurant unit id to associate with request
    :str vendor_id: Restaurant vendor id to get items
    :str client_id: Brand specific api client id
    :str client_secret: Brand specific api client secret
    :dict payload: Payload to send to API if provided
    :returns: List of request params needed for successful request
    """
    content_type = "application/json"
    request_date = get_current_gmt_date()
    request_method = "GET"
    request_path = f"/v1.1/FIXME/{vendor_id}"
    request_root_url = "https://XXXXXXXXXXXXXXXXXXXXXXXXXXXX.com"
    request_root_signature = ""

    payload_body = str(payload) if payload else ""
    body = base64.b64encode(
        hashlib.sha256(payload_body.encode("utf-8")).digest()
    ).decode()
    string_to_sign = "\n".join(
        [client_id, request_method, content_type, body, request_path, request_date]
    )
    signature = create_signature(string_to_sign, client_secret)

    auth = f"{request_root_signature} {client_id}:{signature}"
    headers = {
        "Authorization": auth,
        "Date": request_date,
        "Content-Type": content_type,
    }
    # Request path already includes the forward slash
    url = request_root_url + request_path
    log.debug(f"signature: {signature}")

    request_params = [url, headers, payload]
    return request_params


async def get_response_async(
    request_params: list,
    session: aiohttp.ClientSession,
    sem: asyncio.Semaphore,
) -> list[str, Any]:
    """
    Get data from API (ASYNC).

    :list request_params: List request params for complete request
    :ClientSession session: aiohttp.ClientSession
    :Semaphore sem: asyncio.Semaphore
    :returns: tuple of response with number and id
    """
    url, headers, payload, vendor_id = request_params
    response_body = {}

    async with sem:
        async with session.request(
            method="GET", url=url, headers=headers, data=payload
        ) as response:
            try:
                assert response.status == 200
                response_body = await response.text()
            except Exception as err:
                log.error(f"Generic error occurred for vendor {vendor_id}: {err}")

    return (str(vendor_id), response_body)


async def main():
    """Extract data asynchronously.

    :dict event: POST data from AWS Api Gateway V2
    :dict context: Provide info about lambda execution environment
    :returns: JSON message dict with a body containing s3_info: bucket, key
    """
    all_requests = []
    request_batch_size = 500

    client_id = CLIENT_ID
    client_secret = CLIENT_SECRET
    vendor_identifiers = get_vendor_identifiers("FIXME")

    for vendor_id in vendor_identifiers:
        all_requests.append(create_request(vendor_id, client_id, client_secret))

    sem = asyncio.Semaphore(request_batch_size)
    async with ClientSession() as session:
        coroutines = [
            asyncio.create_task(get_response_async(req_package, session, sem))
            for req_package in all_requests
        ]
        responses = await asyncio.gather(*coroutines, return_exceptions=True)
    return responses


if __name__ == "__main__":
    import json
    import sys

    event_path = sys.argv[1]
    with open(event_path, "r") as f:
        event = json.load(f)
        lambda_handler(event, {})

#!/usr/bin/env python3
"""
runapi.py - for project {{ cookiecutter.project_name }}
Trigger script used by scheduler to RUN the job via API Gateway.
Also polls long running job status via API Gateway.
"""

import logging
import os
import sys
import time
import timeit
import uuid
from typing import Any, Dict

import requests
from requests.adapters import HTTPAdapter
from urllib3.util import Retry

# Constants
# 900 for the MAX_POLL_TIME is in the case of a lambda handler
# This is the 15min max polling time for a lambda to complete
HTTP_TIMEOUT = 30
POLL_INTERVAL = 30
MAX_POLL_TIME = 900
MAX_RETRIES = 3
BACKOFF_FACTOR = 0.5
BACKOFF_MULTIPLIER = 1.5
MAX_BACKOFF_WAIT = 60

# HTTP Status Codes
HTTP_OK = 200
HTTP_UNPROCESSABLE = 422
HTTP_SERVER_ERROR = 500

# Logging setup
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s - %(levelname)s - %(message)s",
    handlers=[logging.StreamHandler(sys.stdout)],
)
logger = logging.getLogger(__name__)


def validate_env_vars() -> Dict[str, str]:
    """Validate and return required environment variables."""
    required_vars = [
        "DEPLOY_API_ID",
        "DEPLOY_REGION",
        "DEPLOY_STAGE",
        "PROJECT_NAME",
        "JOB_API_KEY",
    ]
    env_vars = {}

    for var in required_vars:
        value = os.getenv(var)
        if not value:
            raise ValueError(f"Missing required environment variable: {var}")
        env_vars[var] = value.strip()

    return env_vars


def get_session() -> requests.Session:
    """Create requests session with retry logic."""
    session = requests.Session()
    retry_strategy = Retry(
        total=MAX_RETRIES,
        backoff_factor=BACKOFF_FACTOR,
        status_forcelist=[429, 500, 502, 503, 504],
        allowed_methods=["GET", "POST"],
    )
    adapter = HTTPAdapter(max_retries=retry_strategy)
    session.mount("https://", adapter)
    return session


def build_api_key(env_vars: Dict[str, str]) -> str:
    """Build API key from environment variables."""
    return (
        f"{env_vars['JOB_API_KEY']}{env_vars['PROJECT_NAME']}{env_vars['DEPLOY_STAGE']}"
    )


def main() -> int:
    """Run the job after generating job id."""
    env_vars = validate_env_vars()
    job_id = str(uuid.uuid4())

    logger.info(f"Starting job: {env_vars['PROJECT_NAME']} with ID: {job_id}")

    session = get_session()
    resp = post_request(session, job_id, env_vars)
    exit_status = parse_response(session, resp, job_id, env_vars)

    return exit_status


def post_request(
    session: requests.Session, job_id: str, env_vars: Dict[str, str]
) -> Dict[str, Any]:
    """Post job run request to API Gateway."""
    api_key = build_api_key(env_vars)

    headers = {
        "Content-Type": "application/json",
        "X-Api-Key": api_key,
    }

    json_data = {
        "detail-type": "runJob",
        "source": "JAMSscheduler",
        "job": {
            "type": "AWS {{ cookiecutter.__project_pipeline }}",
            "history": [],
            "id": job_id,
        },
        "detail": {
            "action": "run",
            "statusCode": 100,
            "errors": [],
        },
    }

    url = (
        f"https://{env_vars['DEPLOY_API_ID']}.execute-api.{env_vars['DEPLOY_REGION']}.amazonaws.com/"
        f"{env_vars['DEPLOY_STAGE']}/jams/run/{env_vars['PROJECT_NAME']}"
    )

    try:
        response = session.post(
            url, headers=headers, json=json_data, timeout=HTTP_TIMEOUT
        )
        response.raise_for_status()
        return response.json()
    except requests.exceptions.Timeout:
        logger.error(f"Request timed out after {HTTP_TIMEOUT} seconds")
        raise
    except requests.exceptions.HTTPError as e:
        logger.error(
            f"HTTP error occurred: {e.response.status_code} - {e.response.text}"
        )
        raise
    except requests.exceptions.RequestException as e:
        logger.error(f"Request failed: {str(e)}")
        raise
    except ValueError as e:
        logger.error(f"Invalid JSON response: {str(e)}")
        raise


def get_request(
    session: requests.Session, job_id: str, env_vars: Dict[str, str]
) -> Dict[str, Any]:
    """Get job status request from API Gateway."""
    api_key = build_api_key(env_vars)

    headers = {
        "Content-Type": "application/json",
        "X-Api-Key": api_key,
    }

    url = (
        f"https://{env_vars['DEPLOY_API_ID']}.execute-api.{env_vars['DEPLOY_REGION']}.amazonaws.com/"
        f"{env_vars['DEPLOY_STAGE']}/jams/status/{env_vars['PROJECT_NAME']}/{job_id}"
    )

    try:
        response = session.get(url, headers=headers, timeout=HTTP_TIMEOUT)
        response.raise_for_status()
        return response.json()
    except requests.exceptions.Timeout:
        logger.error(f"Status check timed out after {HTTP_TIMEOUT} seconds")
        raise
    except requests.exceptions.HTTPError as e:
        logger.error(
            f"HTTP error occurred: {e.response.status_code} - {e.response.text}"
        )
        raise
    except requests.exceptions.RequestException as e:
        logger.error(f"Request failed: {str(e)}")
        raise
    except ValueError as e:
        logger.error(f"Invalid JSON response: {str(e)}")
        raise


def poll_api(session: requests.Session, job_id: str, env_vars: Dict[str, str]) -> int:
    """Poll API Gateway for job status for jobs longer than 30 seconds."""
    expected_status = "loaded"
    elapsed_time = 0
    attempt = 0

    logger.info(f"Polling API for job {job_id}")

    while elapsed_time < MAX_POLL_TIME:
        try:
            resp = get_request(session, job_id, env_vars)

            if (
                resp.get("job")
                and isinstance(resp["job"], list)
                and len(resp["job"]) > 0
            ):
                job_data = resp["job"][0]
                returned_jobid = job_data.get("jobId")
                returned_jobstatus = job_data.get("jobStatus")

                if returned_jobid == job_id:
                    if returned_jobstatus == expected_status:
                        logger.info(f"Successfully completed job {job_id}")
                        return 0
                    elif returned_jobstatus == "extracted":
                        logger.info(f"Nothing to load from source for job {job_id}")
                        return 0
                    elif returned_jobstatus in ["failed", "error"]:
                        logger.error(
                            f"Job {job_id} failed with status: {returned_jobstatus}"
                        )
                        return 1

            # Exponential backoff with cap
            wait_time = min(
                POLL_INTERVAL * (BACKOFF_MULTIPLIER**attempt), MAX_BACKOFF_WAIT
            )
            time.sleep(wait_time)
            elapsed_time += wait_time
            attempt += 1

        except requests.exceptions.RequestException as e:
            logger.error(f"Network error polling job status: {str(e)}")
            return 1
        except (KeyError, IndexError, TypeError) as e:
            logger.error(f"Invalid response structure: {str(e)}")
            return 1

    logger.error(
        f"Polling API for job {job_id} timed out after {MAX_POLL_TIME} seconds"
    )
    return 1


def parse_response(
    session: requests.Session,
    resp: Dict[str, Any],
    job_id: str,
    env_vars: Dict[str, str],
) -> int:
    """Parse API Gateway response and return proper script exit status."""
    detail = resp.get("detail", {})
    statuscode = detail.get("statusCode")
    result = detail.get("body", {}).get("result")
    errors = detail.get("errors", [])
    message = resp.get("message", "")

    job_id = resp.get("job", {}).get("id") or job_id

    logger.info(
        f"Parsed response: statuscode={statuscode}, result={result}, errors={errors}"
    )

    if statuscode:
        try:
            statuscode = int(statuscode)

            if statuscode == HTTP_OK:
                if result is not None:
                    result = int(result)
                    if result == 0:
                        logger.info("No updates or new or closed results from source")
                        return 0
                    elif result > 0:
                        logger.info(
                            f"Successfully extracted {result} results from source"
                        )
                        return 0

            if statuscode in [HTTP_UNPROCESSABLE, HTTP_SERVER_ERROR]:
                logger.error(f"ERROR: {errors}")
                return 1

        except (ValueError, TypeError) as e:
            logger.error(f"Invalid status code or result format: {str(e)}")
            return 1

    if message and "timed" in str(message).lower():
        logger.warning(f"Long running job detected (over {POLL_INTERVAL} seconds)")
        return poll_api(session, job_id, env_vars)

    logger.error(f"Unknown response format for job {job_id}: {resp}")
    return 1


if __name__ == "__main__":
    starttime = timeit.default_timer()
    exit_status = 1

    try:
        exit_status = main()
    except ValueError as e:
        logger.error(f"Configuration error: {str(e)}")
    except requests.exceptions.RequestException as e:
        logger.error(f"Network error: {str(e)}")
    except Exception as e:
        logger.exception(f"Unexpected error: {str(e)}")
    finally:
        elapsed = timeit.default_timer() - starttime
        logger.info(
            f"Job completed in {elapsed:.2f} seconds with exit status {exit_status}"
        )
        sys.exit(exit_status)

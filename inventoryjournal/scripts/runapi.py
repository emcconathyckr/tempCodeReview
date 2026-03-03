#!/usr/bin/env python3

"""
runapi.py - for project inventoryjournal
Trigger script used by scheduler to RUN the job via API Gateway.
Also polls long running job status via API Gateway.
"""

import os
import time
import timeit
import uuid

import requests

DEPLOY_API_ID = os.getenv("DEPLOY_API_ID", "")
DEPLOY_REGION = os.getenv("DEPLOY_REGION", "")
DEPLOY_STAGE = os.getenv("DEPLOY_STAGE", "")
PROJECT_NAME = os.getenv("PROJECT_NAME", "")
JOB_API_KEY = os.getenv("JOB_API_KEY", "")
API_TYPE = os.getenv("API_TYPE", "") 
LOAD_TYPE = os.getenv("LOAD_TYPE", "") 
API_MAP = os.getenv("API_MAP", "")

COMPLETE_JOB_API_KEY = JOB_API_KEY + PROJECT_NAME + DEPLOY_STAGE


def main():
    """Run the job after generating job id."""
    job_id = str(uuid.uuid4())
    resp = post_request(job_id)
    exit_status = parse_response(resp, job_id)
    return exit_status


def post_request(job_id):
    """Post job run request to API Gateway."""
    headers = {
        "Content-Type": "application/json",
        "X-Api-Key": COMPLETE_JOB_API_KEY,
    }

    json_data = {
        "detail-type": "runJob",
        "source": "JAMSscheduler",
        "job": {
            "type": "AWS basic",
            "history": [],
            "id": job_id,
        },
        "detail": {
            "action": "run",
            "statusCode": 100,
            "errors": [],
            "apiType": API_TYPE,  # Added API type parameter from environment variable
            "loadType": LOAD_TYPE,  # Added Load type parameter from environment variable
        },
    }

    url = f"https://{DEPLOY_API_ID}.execute-api.{DEPLOY_REGION}.amazonaws.com/{DEPLOY_STAGE}/jams/run/{PROJECT_NAME}"
    try:
        response = requests.post(url, headers=headers, json=json_data)
    except Exception as err:
        raise err

    return response.json()


def get_request(job_id):
    """Get job status request from API Gateway."""
    headers = {
        "Content-Type": "application/json",
        "X-Api-Key": COMPLETE_JOB_API_KEY,
    }
    url = f"https://{DEPLOY_API_ID}.execute-api.{DEPLOY_REGION}.amazonaws.com/{DEPLOY_STAGE}/jams/status/{PROJECT_NAME}/{job_id}"
    try:
        response = requests.get(url, headers=headers)
    except Exception as err:
        raise err

    return response.json()


def poll_api(job_id):
    """Poll API Gateway for job status for jobs longer that 30secs."""
    exit_status = 0
    expected_status = API_MAP+"_loaded"
    count = 0
    wait_time = 30
    max_wait_time = 900
    returned_jobid = None
    returned_jobstatus = None

    print(f"Polling API for job {job_id}")
    while True:
        count += 1

        # Poll and get job status and id
        resp = get_request(job_id)
        if resp.get("job"):
            returned_jobid = resp.get("job")[0].get("jobId")
            returned_jobstatus = resp.get("job")[0].get("jobStatus")

        # If job status is the expected status, exit successfully
        if returned_jobid == job_id and returned_jobstatus == expected_status:
            print(f"Successfully completed job {job_id}")
            exit_status = 0
            break

        # If job still has not returned a proper status after a max time
        # exit with error
        elif (count * wait_time) >= max_wait_time:
            # Check if there is an extracted message, meaning nothing to load
            if returned_jobid == job_id and returned_jobstatus == "extracted":
                print(f"Nothing to load from source for job {job_id}")
                exit_status = 0
                break
            else:
                print(f"Polling API for job {job_id} timed out")
                exit_status = 1
                break
        # Wait a few seconds before polling again
        else:
            time.sleep(wait_time)

    return exit_status


def parse_response(resp, job_id):
    """Parse API Gateway response and return proper script exit status."""
    exit_status = 0

    detail = resp.get("detail", {})
    statuscode = detail.get("statusCode")
    result = detail.get("body", {}).get("result")
    errors = detail.get("body", {}).get("errors")
    

    job_id = resp.get("job", {}).get("id") or job_id
    message = resp.get("message", {})

    if statuscode and statuscode == 200 and result:
        print(f"Successfully loaded {result} results to snowflake")

    elif statuscode and (statuscode == 422 or statuscode == 500) and errors:
        print(f"ERROR: {errors}")

    elif message and "timed" in message:
        print("WARN: This is a long running job (over 30secs)")
        # Start polling
        exit_status = poll_api(job_id)

    else:
        print(f"UNKNOWN: server returned non-status code error for job {job_id}")
        print(resp)
        exit_status = 1

    return exit_status


if __name__ == "__main__":
    # Set a timer to measure how long the job takes
    starttime = timeit.default_timer()
    exit_status = 0

    try:
        print(f"Starting job: {PROJECT_NAME}")
        exit_status = main()

    except Exception as err:
        print(f"Exception: {err}")
        exit_status = 1

    finally:
        print("Time taken: ", timeit.default_timer() - starttime)
        exit(exit_status)
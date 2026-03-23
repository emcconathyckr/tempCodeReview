import argparse
import asyncio
import os
import sys
from datetime import datetime

import aiohttp
import config
import psutil
import snowflake.connector as sf
from aiohttp import ClientConnectionError, ServerDisconnectedError
from botocore.exceptions import ClientError
from snowflake.connector.errors import DatabaseError

# from src.logger import log

# Global counters
success_count = 0
fail_count = 0
skipped_count = 0
rate_limited_count = 0
bad_gateway_count = 0
connection_error_count = 0
min_concurrency_during_429 = None
min_concurrency_during_502 = None
max_concurrency = 0
max_cpu = 0
lock = asyncio.Lock()
semaphore = asyncio.Semaphore(250)


def log_to_cloudwatch(message):
    print(message)


### CALL TO API --- PLEASE UPDATE NAME OF FUNCTION IF CALLING ANOTHER API
async def call_api(session, reward, auth_header):
    global success_count, fail_count, skipped_count, rate_limited_count
    global bad_gateway_count, connection_error_count, max_concurrency, max_cpu
    reward_id, user_id = reward

    ### RETRIEVES API HOST FROM ENVIRONMENT VARIABLES
    url = os.getenv("API_HOST")
    # print(f"user_id: {user_id},  reward_id: {reward_id}")

    ### UPDATE THIS PAYLOAD FOR YOUR API
    payload = {
        "user_id": str(user_id),
        "redemption": {
            "force_redemption_type": "points_redemption",
            "requested_punches": 1,
            "force_message": "Removal of points",
            "reward_id": str(reward_id),
        },
    }

    ### THIS WILL TRACK CONCURRENCY AND SPU USAGE
    async with lock:
        current_concurrency = len(asyncio.all_tasks())
        cpu = psutil.cpu_percent(interval=None)
        if cpu > max_cpu:
            max_cpu = cpu
        if current_concurrency > max_concurrency:
            max_concurrency = current_concurrency

    for attempt in range(5):
        try:

            ### ATTEMPT THE API CALL WITH RETRIES AND TIMEOUT
            async with session.post(
                url, json=payload, headers=auth_header, timeout=30
            ) as response:
                text = await response.text()
                if response.status == 200:
                    success_count += 1

                    ### THIS RETURNS RESPONSE DATA TO SEND BACK TO SNOWFLAKE
                    return {
                        "reward_id": reward_id,
                        "user_id": user_id,
                        "response": text,
                        "status": response.status,
                        "processed_at": datetime.utcnow().isoformat(),
                    }
                elif response.status == 422 and "expired" in text:
                    skipped_count += 1

                    ### THIS RETURNS RESPONSE DATA TO SEND BACK TO SNOWFLAKE
                    return {
                        "reward_id": reward_id,
                        "user_id": user_id,
                        "response": text,
                        "status": response.status,
                        "processed_at": datetime.utcnow().isoformat(),
                    }
                elif response.status == 429:

                    ### RATE LIMIT --- RECORD MIN CONCURRENCY AND BACK OFF
                    rate_limited_count += 1
                    async with lock:
                        current_concurrency = len(asyncio.all_tasks())
                        global min_concurrency_during_429
                        if (
                            min_concurrency_during_429 is None
                            or current_concurrency < min_concurrency_during_429
                        ):
                            min_concurrency_during_429 = current_concurrency
                    log_to_cloudwatch(
                        f"Rate limited (429) on reward {reward_id}, attempt {attempt+1}"
                    )
                    await asyncio.sleep(5)
                elif response.status == 502:

                    ### BAD GATEWAY --- RECORD AND BACK OFF
                    bad_gateway_count += 1
                    async with lock:
                        current_concurrency = len(asyncio.all_tasks())
                        global min_concurrency_during_502
                        if (
                            min_concurrency_during_502 is None
                            or current_concurrency < min_concurrency_during_502
                        ):
                            min_concurrency_during_502 = current_concurrency
                    log_to_cloudwatch(
                        f"Bad gateway (502) on reward {reward_id}, attempt {attempt+1}"
                    )
                    await asyncio.sleep(5)
                else:

                    ### ANY OTHER HTTP ERRORS WILL FAIL
                    fail_count += 1
                    log_to_cloudwatch(
                        f"HTTP error {response.status} for reward {reward_id}: {text}"
                    )

                    ### THIS RETURNS RESPONSE DATA TO SEND BACK TO SNOWFLAKE
                    return {
                        "reward_id": reward_id,
                        "user_id": user_id,
                        "response": text,
                        "status": response.status,
                        "processed_at": datetime.utcnow().isoformat(),
                    }
        except (
            ClientConnectionError,
            ServerDisconnectedError,
            asyncio.TimeoutError,
        ) as e:

            ### NETWORK ERRORS WILL RETRY
            connection_error_count += 1
            log_to_cloudwatch(
                f"Connection error on reward {reward_id}, attempt {attempt+1}: {e}"
            )
        except Exception as e:

            ### ANY UNEXPECTED EXCEPTION WILL FAIL
            fail_count += 1
            log_to_cloudwatch(f"Unexpected exception on reward {reward_id}: {e}")

            ### THIS RETURNS RESPONSE DATA TO SEND BACK TO SNOWFLAKE
            return {
                "reward_id": reward_id,
                "user_id": user_id,
                "response": str(e),
                "status": "exception",
                "processed_at": datetime.utcnow().isoformat(),
            }

        await asyncio.sleep(2**attempt)  # Exponential backoff

    fail_count += 1
    log_to_cloudwatch(f"Final failure after retries for reward {reward_id}")

    ### THIS RETURNS RESPONSE DATA TO SEND BACK TO SNOWFLAKE
    return {
        "reward_id": reward_id,
        "user_id": user_id,
        "response": "Failed after retries",
        "status": "retry_failed",
        "processed_at": datetime.utcnow().isoformat(),
    }


### MAKES A CALL TO API WITHIN A SEMAPHORE LOCK TO LIMIT CONCURRENT REQUESTS
### THIS ENSURES THAT NO MORE THAN A FIXED NUMBER OF CALLS RUN AT ONCE
### HELPS PREVENT OVERWHELMING THE API
async def throttled_call(session, reward, auth_header):
    async with semaphore:
        return await call_api(session, reward, auth_header)


### THIS FUNCTION WILL CALL THE API WITH THE DATA RETURNED FROM SNOWFLAKE AND THEN WRITE BACK TO SNOWFLAKE
async def process_all(rewards, authorization, initial_batch_size):
    global success_count, fail_count, skipped_count
    global rate_limited_count, bad_gateway_count, connection_error_count
    global min_concurrency_during_429, min_concurrency_during_502
    global max_concurrency, max_cpu

    connector = aiohttp.TCPConnector(limit=0)
    auth_header = {"Authorization": authorization}

    ### THIS WILL ALL BE RAN ASYNCHRONOUSLY
    async with aiohttp.ClientSession(connector=connector) as session:
        index = 0
        total = len(rewards)
        batch_size = initial_batch_size
        results = []

        ### USING BATCHING TO CALL THE API
        while index < total:

            ### GET FIRST BATCH
            current_batch = rewards[index : index + batch_size]
            try:

                ### CALL TO API
                responses = await asyncio.gather(
                    *[
                        throttled_call(session, reward, auth_header)
                        for reward in current_batch
                    ]
                )
                results.extend([r for r in responses if r])
                index += batch_size
                cpu = psutil.cpu_percent(interval=None)
                if rate_limited_count > 0 or bad_gateway_count > 0:
                    batch_size = max(250, batch_size // 2)
                    log_to_cloudwatch(
                        f"⬇️ Throttling due to errors. New batch size: {batch_size}"
                    )
                    await asyncio.sleep(5)
                    # Reset counts
                    rate_limited_count = 0
                    bad_gateway_count = 0
                elif cpu < 50:
                    batch_size = min(batch_size + 250, 4000)
                    log_to_cloudwatch(f"⬆️ Scaling up batch size to: {batch_size}")
            except Exception as e:
                log_to_cloudwatch(f"❌ Error processing batch: {e}")
                batch_size = max(250, batch_size // 2)
                await asyncio.sleep(5)
        if results:
            BATCH_SIZE = 1000
            for i in range(0, len(results), BATCH_SIZE):
                batch = results[i : i + BATCH_SIZE]
                write_results_to_snowflake(batch)
                log_to_cloudwatch(f"✅ Wrote {len(results)} results to Snowflake.")
        else:
            log_to_cloudwatch("⚠️ No results to write to Snowflake.")


def fetch_data_from_snowflake(offset, limit):
    try:
        conn = sf.connect(
            user=config.SNOWFLAKE_USERNAME,
            password=config.SNOWFLAKE_PASSWORD,
            account=config.SNOWFLAKE_ACCOUNT,
            role=config.SNOWFLAKE_ROLE,
            warehouse=config.SNOWFLAKE_WAREHOUSE,
            database=config.SNOWFLAKE_DATABASE,
            schema=config.SNOWFLAKE_SCHEMA,
        )

    except DatabaseError as err:
        if err.errno == 250001:
            log_to_cloudwatch("Incorrect username or password")
        else:
            raise err
    except Exception as err:
        log_to_cloudwatch(err)
        raise err

    log_to_cloudwatch("Successfully connected to Snowflake for select")

    query = """
        ### UPDATE THIS QUERY TO GRAB FROM SNOWFLAKE ###
        LIMIT %s OFFSET %s 
    """
    try:
        with conn.cursor() as cursor:
            cursor.execute(query, (limit, offset))
            rows = cursor.fetchall()
            print(len(rows))
            return rows
    finally:
        conn.close()


def write_results_to_snowflake(results):
    conn = sf.connect(
        user=config.SNOWFLAKE_USERNAME,
        password=config.SNOWFLAKE_PASSWORD,
        account=config.SNOWFLAKE_ACCOUNT,
        role=config.SNOWFLAKE_ROLE,
        warehouse=config.SNOWFLAKE_WAREHOUSE,
        database=config.SNOWFLAKE_DATABASE,
        schema=config.SNOWFLAKE_SCHEMA,
    )
    cursor = conn.cursor()

    update_query = """
        UPDATE loyalty_campaign_expire
        SET 
            processed_response = %s,
            processed_timestamp = %s
        WHERE 
            id = %s AND user_id = %s
    """

    log_to_cloudwatch("Writing Back to Snowflake")
    cursor.executemany(
        update_query,
        [
            (
                (r["response"]),  # processed_response
                r["processed_at"],  # processed_timestamp
                r["reward_id"],  # WHERE id
                r["user_id"],  # WHERE user_id
            )
            for r in results
        ],
    )
    log_to_cloudwatch("Successfully Wrote Back to Snowflake")

    conn.commit()
    cursor.close()
    conn.close()


async def main():

    ### THIS SCRIPT IS SET UP TO RECEIVE OFFSET AND LIMITS TO HANDLE THOUSANDS OF RECORDS AND SPLIT THEM UP INTO RANGES

    ### BELOW IS HOW IT GRABS THE OFFSET AND LIMITS FROM ENVIRONMENT VARIABLES

    offset = int(os.getenv("OFFSET", 0))
    limit = int(os.getenv("LIMIT", 1000))

    ### FOR THIS EXAMPLE - IT IS GRABBING APIKEY TO CALL API ENDPOINT
    key = str(os.getenv("AUTHORIZATION"))

    ### SET THIS TO THE BATCH SIZE OF YOUR CHOOSING
    initial_batch_size = 250

    ### THIS WILL FETCH THE DATA FROM SNOWFLAKE -- IF NOT USING SNOWFLAKE, REMOVE OR UPDATE FUNCTION
    rows = fetch_data_from_snowflake(offset, limit)
    if not rows:
        log_to_cloudwatch(f"ℹ️ No rows found at offset {offset}")
        return

    log_to_cloudwatch(f"📦 Processing {len(rows)} records from offset {offset}")

    ### THIS FUNCTION WILL CALL THE API WITH THE DATA RETURNED FROM SNOWFLAKE AND THEN WRITE BACK TO SNOWFLAKE
    await process_all(rows, key, initial_batch_size)

    # Final metrics log
    log_to_cloudwatch(
        f"""
✅ Finished batch:
  Success: {success_count}
  Failures: {fail_count}
  Skipped: {skipped_count}
  Rate limited: {rate_limited_count}
  502 errors: {bad_gateway_count}
  Conn errors: {connection_error_count}
  Max CPU: {max_cpu}%
  Max concurrency: {max_concurrency}
  Min concurrency on 429: {min_concurrency_during_429}
  Min concurrency on 502: {min_concurrency_during_502}
"""
    )


if __name__ == "__main__":
    asyncio.run(main())

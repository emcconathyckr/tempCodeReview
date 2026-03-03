import asyncio
import json
import random
from typing import Any, Dict, List

from helper import MAX_FIREHOSE_BATCH_BYTES, firehose_batched, send_data_stream
from logger import log
from secret_config import get_firehose_stream

# Setting MAX_FIREHOSE_RECORD_SIZE for this module
MAX_FIREHOSE_RECORD_SIZE = 950000


async def send_to_firehose_with_retry(
    data_items, media_type, api_type, max_retries=5, base_delay=1, max_delay=30
):
    """
    Wrapper for send_data_stream with retry logic for throttling issues.
    Fixed to properly handle retries across all batches.
    """
    if not data_items:
        return {
            "successful_records": 0,
            "failed_put_count": 0,
            "total_records": 0,
            "retries_performed": 0,
        }

    total_records = len(data_items)
    successful_records = 0
    failed_put_count = 0
    total_retries = 0  
    oversized_records = 0 

    # Get the actual Firehose stream name from the mapping
    firehose_stream = get_firehose_stream(api_type)
    log.info(f"Using Firehose stream: {firehose_stream} for API type: {api_type}")

    try:
        batch_number = 0  
        
        for records in firehose_batched(data_items):
            batch_number += 1
            
            # Check batch size
            batch_size = len(json.dumps(records).encode())
            if batch_size > MAX_FIREHOSE_BATCH_BYTES:
                log.error(
                    f"Batch {batch_number} too big for Firehose: {batch_size} bytes "
                    f"(limit: {MAX_FIREHOSE_BATCH_BYTES})"
                )
                failed_put_count += len(records)
                continue

            # Filter oversized individual records
            valid_records = []
            for i, record in enumerate(records):
                record_size = len(json.dumps(record).encode())
                if record_size > MAX_FIREHOSE_RECORD_SIZE:
                    log.error(
                        f"Batch {batch_number}, Record {i+1}: Too large - {record_size} bytes "
                        f"(limit: {MAX_FIREHOSE_RECORD_SIZE})"
                    )
                    oversized_records += 1
                    failed_put_count += 1
                else:
                    valid_records.append(record)

            if not valid_records:
                log.warning(f"Batch {batch_number}: No valid records after size filtering")
                continue

            batch_success = False
            batch_retry_count = 0  # Track retries for THIS batch only
            
            log.debug(
                f"Batch {batch_number}: Sending {len(valid_records)} records to Firehose"
            )

            while not batch_success and batch_retry_count <= max_retries:
                try:
                    resp = await send_data_stream(valid_records, media_type, api_type)
                    current_failures = resp.get("failed_put_count", 0)
                    current_successes = resp.get("successful_records", 0)

                    if current_failures == 0:
                        # All records in batch succeeded
                        successful_records += len(valid_records)
                        batch_success = True
                        log.debug(
                            f"Batch {batch_number}: All {len(valid_records)} records succeeded"
                        )
                        
                    elif batch_retry_count < max_retries:
                        # Some failures, retry the batch
                        batch_retry_count += 1
                        total_retries += 1
                        
                        delay = min(
                            base_delay * (2 ** (batch_retry_count - 1)) * (0.5 + 0.5 * random.random()),
                            max_delay,
                        )
                        
                        log.warning(
                            f"Batch {batch_number}: Throttling detected - "
                            f"{current_failures} of {len(valid_records)} records failed. "
                            f"Retrying after {delay:.2f}s "
                            f"(batch attempt {batch_retry_count + 1}/{max_retries + 1})"
                        )
                        
                        await asyncio.sleep(delay)
                        # Continue loop to retry
                        
                    else:
                        # Max retries reached for this batch
                        log.error(
                            f"Batch {batch_number}: Max retries ({max_retries}) reached. "
                            f"{current_failures} records failed permanently, "
                            f"{current_successes} succeeded."
                        )
                        successful_records += current_successes
                        failed_put_count += current_failures
                        batch_success = True

                except Exception as err:
                    log.error(f"Batch {batch_number}: Error in send_data_stream: {err}")

                    if batch_retry_count < max_retries:
                        batch_retry_count += 1
                        total_retries += 1
                        
                        delay = min(
                            base_delay * (2 ** (batch_retry_count - 1)) * (0.5 + 0.5 * random.random()),
                            max_delay,
                        )
                        
                        log.warning(
                            f"Batch {batch_number}: Exception occurred. "
                            f"Retrying after {delay:.2f}s "
                            f"(batch attempt {batch_retry_count + 1}/{max_retries + 1})"
                        )
                        
                        await asyncio.sleep(delay)
                    else:
                        # Out of retries
                        log.error(
                            f"Batch {batch_number}: Max retries ({max_retries}) reached after exception. "
                            f"All {len(valid_records)} records failed permanently."
                        )
                        failed_put_count += len(valid_records)
                        batch_success = True

        # Final summary
        log.info(
            f"Firehose processing complete: "
            f"{successful_records} records succeeded, "
            f"{failed_put_count} records failed "
            f"({oversized_records} oversized), "
            f"{total_retries} total retries across {batch_number} batches"
        )

    except Exception as e:
        log.error(f"Unexpected error in send_to_firehose_with_retry: {str(e)}")
        failed_put_count = total_records

    return {
        "firehose_stream": firehose_stream,
        "failed_put_count": failed_put_count,
        "successful_records": successful_records,
        "total_records": total_records,
        "retries_performed": total_retries,  # FIXED: Return total retries
        "oversized_records": oversized_records,  # ADDED: Track oversized records
    }
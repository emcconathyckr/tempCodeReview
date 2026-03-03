import asyncio
import json
from typing import Any, Dict, List

import httpx
import requests
from requests.exceptions import Timeout, RequestException

from ct_apiresponse_chunks import (
    chunk_array_data,
    chunk_by_identifier,
    get_current_timestamp,
    handle_oversized_item,
)
from ct_firehose_retry import send_to_firehose_with_retry
from helper import record_job_status
from logger import log
from secret_config import (
    API_CHUNKING_IDENTIFIERS,
    API_CREDENTIALS,
    API_RESPONSE_FIELDS,
    PURCHASE_ORDER_URL,
    get_api_token,
)

# Constants
MAX_FIREHOSE_RECORD_SIZE = 950000
CONCURRENT_REQUESTS = 75
BATCH_SIZE = 100
REQUEST_TIMEOUT = 20


def get_response_field_name(api_type):
    """
    Get the field name where records are located in the API response.
    
    """
    return API_RESPONSE_FIELDS.get(api_type, "items")


def get_api_headers(api_type):
    """
    Prepare standard API headers with authentication token.

    """
    token = get_api_token(api_type)
    return {
        "authenticationtoken": token,
        "sitename": API_CREDENTIALS["sitename"],
        "userid": API_CREDENTIALS["userid"],
        "password": API_CREDENTIALS["password"],
    }

def retry_api_request(
    url: str, 
    headers: dict, 
    params: dict, 
    api_type: str,
    max_retries: int = 3,
    timeout: int = REQUEST_TIMEOUT
) -> requests.Response:
    """
    Make API request with retry logic ONLY for transient failures.
    Raises exceptions for non-retryable errors (400, 401, 404).
    
    """
    # Only retry these status codes
    RETRY_STATUS_CODES = {500, 503, 504}
    
    for attempt in range(max_retries):
        try:
            log.info(f"API call to {api_type} (attempt {attempt + 1}/{max_retries})")
            
            response = requests.get(
                url, 
                headers=headers, 
                params=params,
                timeout=timeout
            )
            
            # Check if to retry based on status code
            if response.status_code in RETRY_STATUS_CODES:
                if attempt < max_retries - 1:
                    wait_time = 2 ** attempt  # Exponential backoff: 1s, 2s, 4s
                    log.warning(
                        f"Received {response.status_code} from {api_type}. "
                        f"Retrying in {wait_time}s... (attempt {attempt + 1}/{max_retries})"
                    )
                    import time
                    time.sleep(wait_time)
                    continue
            
            # For all other status codes (including 400, 401, 404), 
            response.raise_for_status()
            
            # Success
            log.info(f"Successfully received response from {api_type} API")
            return response
            
        except Timeout:
            log.warning(
                f"Timeout after {timeout}s for {api_type} "
                f"(attempt {attempt + 1}/{max_retries})"
            )
            if attempt == max_retries - 1:
                log.error(f"All {max_retries} attempts timed out for {api_type}")
                raise
            import time
            time.sleep(2 ** attempt)
            
        except requests.exceptions.ConnectionError as e:
            log.warning(
                f"Connection error for {api_type}: {str(e)} "
                f"(attempt {attempt + 1}/{max_retries})"
            )
            if attempt == max_retries - 1:
                log.error(f"All {max_retries} connection attempts failed for {api_type}")
                raise
            import time
            time.sleep(2 ** attempt)
            
        except requests.exceptions.HTTPError as e:
            if e.response and 400 <= e.response.status_code < 500:
                log.error(
                    f"Client error {e.response.status_code} for {api_type} - "
                    f"not retrying"
                )
                raise
            if attempt == max_retries - 1:
                raise
            import time
            time.sleep(2 ** attempt)
    
    raise RequestException(f"Failed after {max_retries} attempts for {api_type}")


async def extract_and_load_paginated_api(
    api_type: str, job_id: str, media_type: str, api_config_map: Dict
) -> Dict[str, Any]:
    """
    Extract data from a paginated API (company_products, purchase_orders, etc.) page by page
    and load into Firehose immediately to prevent exceeding the Firehose record size limit.
    Uses chunking for large responses based on configurable chunk fields.
    """
    # Get API configuration
    api_config = api_config_map[api_type]
    url = api_config["base_url"]
    source_name = api_config.get("source_name", f"{api_type}_export")

    chunk_field = API_CHUNKING_IDENTIFIERS.get(api_type)

    headers = get_api_headers(api_type)

    params = api_config.get("params", {}).copy()

    if "pageNumber" not in params:
        params["pageNumber"] = "1"

    current_page = int(params["pageNumber"])
    total_pages = None
    total_records = 0
    total_loaded_records = 0
    failed_records = 0

    extraction_timestamp = get_current_timestamp()

    records_field = get_response_field_name(api_type)

    while True:
        # Update page number
        params["pageNumber"] = str(current_page)

        log.info(f"Fetching {api_type} page {current_page}")

        try:
            response = retry_api_request(url, headers, params, api_type)
            response_data = response.json()

            # Get total pages if not already set
            if total_pages is None:
                total_pages = response_data.get("totalPages", 1)
                log.info(f"Total pages reported by API: {total_pages}")

            # Check if response has records
            records = response_data.get(records_field, [])

            if not records:
                log.info(f"No more records found on page {current_page}")
                break

            # Count records by page
            record_count = len(records)
            log.info(f"Found {record_count} records on page {current_page}")
            total_records += record_count

            # Determine whether to chunk by configured field or just by size
            field_based_chunks = {}

            # Try to chunk by the configured field if provided
            can_chunk_by_field = chunk_field and all(
                isinstance(record, dict) and chunk_field in record for record in records
            )

            if can_chunk_by_field:
                # Group records by configured field value
                field_based_chunks = {}
                for record in records:
                    field_value = record[chunk_field]
                    if field_value not in field_based_chunks:
                        field_based_chunks[field_value] = []
                    field_based_chunks[field_value].append(record)

                log.info(
                    f"Grouped page {current_page} data into {len(field_based_chunks)} {chunk_field}-based chunks"
                )

                # Process each field-based chunk
                chunk_number = 0
                for field_value, field_records in field_based_chunks.items():
                    chunk_number += 1

                    # Create chunk info
                    chunk_info = {
                        "page": current_page,
                        "total_pages": total_pages,
                        f"{chunk_field}": field_value,
                        "chunk_number": chunk_number,
                        "total_chunks": len(field_based_chunks),
                        "record_count": len(field_records),
                    }

                    # Create chunk data structure
                    chunk_data = {
                        "extraction_timestamp": extraction_timestamp,
                        **chunk_info,
                        "api_response": field_records,
                    }

                    # Check if this field chunk is small enough
                    chunk_json = json.dumps(chunk_data)
                    chunk_size = len(chunk_json.encode("utf-8"))

                    if chunk_size < MAX_FIREHOSE_RECORD_SIZE:
                        data_file = json.dumps(
                            {
                                "source_file": f"{source_name}_page_{current_page}_{chunk_field}_{field_value}",
                                "json_data": chunk_json,
                            }
                        )

                        # Load this field chunk
                        load_result = await send_to_firehose_with_retry(
                            [data_file], media_type, api_type
                        )

                        if load_result.get("failed_put_count", 0) == 0:
                            log.info(
                                f"Successfully loaded page {current_page} {chunk_field} {field_value} chunk to Firehose"
                            )
                            total_loaded_records += len(field_records)
                            record_job_status(
                                job_id,
                                f"{api_type}_loaded_page_{current_page}_{chunk_field}_{field_value}",
                            )
                        else:
                            log.error(
                                f"Failed to load page {current_page} {chunk_field} {field_value} chunk to Firehose"
                            )
                            failed_records += len(field_records)
                    else:
                        # Field chunk too large, need to sub-chunk by size
                        log.info(
                            f"{chunk_field} {field_value} chunk too large: {chunk_size} bytes. Dividing further."
                        )

                        # Create size-based chunks for this field's records
                        size_chunks = chunk_array_data(field_records)

                        # Process each size-based chunk
                        for i, size_chunk in enumerate(size_chunks):
                            # Create chunk info for size-based chunk
                            size_chunk_info = {
                                "page": current_page,
                                "total_pages": total_pages,
                                f"{chunk_field}": field_value,
                                "chunk_number": f"{chunk_number}-{i+1}",
                                "total_chunks": f"{len(field_based_chunks)}-{len(size_chunks)}",
                                "record_count": len(size_chunk),
                            }

                            size_chunk_data = {
                                "extraction_timestamp": extraction_timestamp,
                                **size_chunk_info,
                                "api_response": size_chunk,
                            }

                            # Create data file
                            size_data_file = json.dumps(
                                {
                                    "source_file": f"{source_name}_page_{current_page}_{chunk_field}_{field_value}_subchunk_{i+1}",
                                    "json_data": json.dumps(size_chunk_data),
                                }
                            )

                            size_load_result = await send_to_firehose_with_retry(
                                [size_data_file], media_type, api_type
                            )

                            if size_load_result.get("failed_put_count", 0) == 0:
                                log.info(
                                    f"Successfully loaded page {current_page} {chunk_field} {field_value} subchunk {i+1} to Firehose"
                                )
                                total_loaded_records += len(size_chunk)
                                record_job_status(
                                    job_id,
                                    f"{api_type}_loaded_page_{current_page}_{chunk_field}_{field_value}_subchunk_{i+1}",
                                )
                            else:
                                log.error(
                                    f"Failed to load page {current_page} {chunk_field} {field_value} subchunk {i+1} to Firehose"
                                )
                                failed_records += len(size_chunk)
            else:

                log.info(
                    f"No valid chunking field provided for {api_type} or missing data. Using size-based chunking only."
                )

                # Create chunks based on size
                size_chunks = chunk_array_data(records)

                # Process each size-based chunk
                for i, chunk in enumerate(size_chunks):
                    chunk_info = {
                        "page": current_page,
                        "total_pages": total_pages,
                        "chunk_number": i + 1,
                        "total_chunks": len(size_chunks),
                        "record_count": len(chunk),
                    }

                    chunk_data = {
                        "extraction_timestamp": extraction_timestamp,
                        **chunk_info,
                        "api_response": chunk,
                    }

                    data_file = json.dumps(
                        {
                            "source_file": f"{source_name}_page_{current_page}_chunk_{i+1}",
                            "json_data": json.dumps(chunk_data),
                        }
                    )

                    load_result = await send_to_firehose_with_retry(
                        [data_file], media_type, api_type
                    )

                    if load_result.get("failed_put_count", 0) == 0:
                        log.info(
                            f"Successfully loaded page {current_page} chunk {i+1} to Firehose"
                        )
                        total_loaded_records += len(chunk)
                        record_job_status(
                            job_id, f"{api_type}_loaded_page_{current_page}_chunk_{i+1}"
                        )
                    else:
                        log.error(
                            f"Failed to load page {current_page} chunk {i+1} to Firehose"
                        )
                        failed_records += len(chunk)

            # Check if there are more pages
            if current_page >= total_pages:
                log.info(f"Processed all {total_pages} pages for {api_type}")
                break

            # Move to next page
            current_page += 1

        except requests.exceptions.RequestException as e:
            log.error(f"API request failed for page {current_page}: {str(e)}")
            failed_records += 1
            break
        except Exception as e:
            log.error(f"Error processing page {current_page}: {str(e)}")
            failed_records += 1
            break

    result = {
        "api_type": api_type,
        "total_pages": total_pages,
        "pages_processed": current_page,
        "total_records": total_records,
        "loaded_records": total_loaded_records,
        "failed_records": failed_records,
        "extraction_timestamp": extraction_timestamp,
    }

    log.info(f"Paginated API extraction complete: {result}")
    return result


def extract_api_data(api_type: str, api_config_map: Dict) -> List[str]:
    """
    Extract data from a non-paginated API and prepare for Firehose loading.

    """
    # Get API configuration
    api_config = api_config_map[api_type]
    url = api_config["base_url"]
    source_name = api_config.get("source_name", f"{api_type}_export")

    headers = get_api_headers(api_type)

    params = api_config.get("params", {}).copy()

    log.info(f"Extracting data from {api_type} API at {url}")
    
    response = retry_api_request(url, headers, params, api_type)
    response_data = response.json()

    response.raise_for_status()

    log.debug(f"API response type: {type(response_data)}")

    records_field = get_response_field_name(api_type)

    # Handle direct list responses
    if isinstance(response_data, list):
        log.info(f"API returned a list of {len(response_data)} items directly")
        records = response_data  # The list itself is the records
        is_list_response = True
    else:
        # Original code for dictionary responses
        records = response_data.get(records_field, [])
        is_list_response = False

    if not records:
        log.info(f"No records found for {api_type}")
        return []

    record_count = len(records)
    log.info(f"Found {record_count} records for {api_type}")

    # Get chunking configuration from API_CHUNKING_IDENTIFIERS
    chunk_field = API_CHUNKING_IDENTIFIERS.get(api_type)

    # Prepare data for Firehose
    data_files = []
    extraction_timestamp = get_current_timestamp()

    # Modified condition to account for list responses
    if (
        chunk_field
        and (not is_list_response)
        and all(
            isinstance(record, dict) and chunk_field in record for record in records
        )
    ):
        # Group records by configured field value
        field_based_chunks = chunk_by_identifier(records, chunk_field)

        log.info(
            f"Grouped {api_type} data into {len(field_based_chunks)} {chunk_field}-based chunks"
        )

        # Process each field-based chunk
        for field_value, field_records in field_based_chunks.items():
            log.debug(
                f"Processing {chunk_field} chunk: {field_value} with {len(field_records)} records"
            )

            chunk_data = {
                "extraction_timestamp": extraction_timestamp,
                f"{chunk_field}": field_value,
                "record_count": len(field_records),
                "api_response": field_records,
            }

            chunk_json = json.dumps(chunk_data)
            chunk_size = len(chunk_json.encode("utf-8"))

            if chunk_size < MAX_FIREHOSE_RECORD_SIZE:
                data_file = json.dumps(
                    {
                        "source_file": f"{source_name}_{chunk_field}_{field_value}",
                        "json_data": chunk_json,
                    }
                )
                data_files.append(data_file)
            else:

                log.info(
                    f"{chunk_field} {field_value} chunk too large: {chunk_size} bytes. Dividing further."
                )

                sub_chunks = handle_oversized_item(
                    chunk_data,
                    chunk_field,
                    field_value,
                    extraction_timestamp,
                    source_name,
                    0,
                )

                for i, sub_chunk in enumerate(sub_chunks):

                    sub_data_file = json.dumps(
                        {
                            "source_file": f"{source_name}_{chunk_field}_{field_value}_subchunk_{i+1}",
                            "json_data": sub_chunk,
                        }
                    )
                    data_files.append(sub_data_file)
    else:
        # No field chunking available, chunk by size only
        log.info(
            f"No valid chunking field provided for {api_type} or missing data. Using size-based chunking only."
        )

        SAFETY_BUFFER = 50000
        
        full_data = {
            "extraction_timestamp": extraction_timestamp,
            "record_count": record_count,
            "api_response": records,
        }

        full_json = json.dumps(full_data)
        full_size = len(full_json.encode("utf-8"))
        
        estimated_wrapped_size = full_size + len(json.dumps({
            "source_file": source_name,
            "json_data": ""
        }).encode("utf-8"))

        if estimated_wrapped_size < (MAX_FIREHOSE_RECORD_SIZE - SAFETY_BUFFER):
            data_file = json.dumps(
                {
                    "source_file": source_name,
                    "json_data": full_json,
                }
            )
            data_files.append(data_file)
        else:
            log.info(
                f"Full response too large: {full_size} bytes (estimated wrapped: {estimated_wrapped_size} bytes). Creating chunks."
            )

            chunks = chunk_array_data(records)

            for i, chunk in enumerate(chunks):
                chunk_data = {
                    "extraction_timestamp": extraction_timestamp,
                    "chunk_number": i + 1,
                    "total_chunks": len(chunks),
                    "record_count": len(chunk),
                    "api_response": chunk,
                }

                chunk_json = json.dumps(chunk_data)

                data_file = json.dumps(
                    {
                        "source_file": f"{source_name}_chunk_{i+1}",
                        "json_data": chunk_json,
                    }
                )
                data_files.append(data_file)

    log.info(f"Prepared {len(data_files)} data files for {api_type}")
    return data_files


def get_purchase_order_headers():
    token = get_api_token("purchase_orders")
    return {
        "authenticationtoken": token,
        "sitename": API_CREDENTIALS["sitename"],
        "userid": API_CREDENTIALS["userid"],
        "password": API_CREDENTIALS["password"],
    }


def chunk_list(lst, chunk_size):
    for i in range(0, len(lst), chunk_size):
        yield lst[i : i + chunk_size]


async def fetch_vendor_invoice_numbers(minutes_since_update: int) -> List[str]:
    headers = get_purchase_order_headers()
    params = {"minutesSinceUpdate": minutes_since_update}

    async with httpx.AsyncClient(timeout=REQUEST_TIMEOUT) as client:
        try:
            response = await client.get(
                PURCHASE_ORDER_URL, headers=headers, params=params
            )
            response.raise_for_status()
            data = response.json()
            records = data if isinstance(data, list) else data.get("items", [])
            return list(
                {
                    r.get("invoiceNumber")
                    for r in records
                    if isinstance(r, dict) and r.get("invoiceNumber")
                }
            )
        except Exception as e:
            log.error(f"Error fetching vendorInvoiceNumbers: {e}")
            return []


async def process_invoice(
    client,
    invoice_number: str,
    headers,
    minutes_since_update: int,
    media_type: str,
    extraction_timestamp: str,
    job_id: str,
) -> Dict[str, int]:
    """
    Process a single invoice and return detailed results.

    Returns:
        Dict with keys: 'loaded_records', 'failed_records'
    """
    params = {
        "minutesSinceUpdate": minutes_since_update,
        "includeDetails": "true",
        "vendorInvoiceNumber": invoice_number,
    }
    try:
        response = await client.get(PURCHASE_ORDER_URL, headers=headers, params=params)
        response.raise_for_status()
        data = response.json()
        records = data if isinstance(data, list) else data.get("items", [])

        if not records:
            log.warning(f"No records found for invoice {invoice_number}")
            return {"loaded_records": 0, "failed_records": 0}

        record_count = len(records)
        log.debug(f"Processing {record_count} records for invoice {invoice_number}")

        payload = json.dumps(
            {
                "source_file": f"purchase_orders_{invoice_number}",
                "json_data": json.dumps(
                    {
                        "extraction_timestamp": extraction_timestamp,
                        "vendorInvoiceNumber": invoice_number,
                        "record_count": record_count,
                        "api_response": records,
                    }
                ),
            }
        )

        result = await send_to_firehose_with_retry(
            [payload], media_type, "purchase_orders"
        )

        failed_count = result.get("failed_put_count", 0)
        successful_count = result.get("successful_records", 0)

        if failed_count == 0:
            log.info(
                f"Successfully loaded {record_count} records for invoice {invoice_number}"
            )
            record_job_status(job_id, f"purchase_orders_loaded_{invoice_number}")
            return {"loaded_records": record_count, "failed_records": 0}
        else:
            log.error(
                f"Firehose failed for invoice {invoice_number}: {failed_count} records failed, {successful_count} succeeded"
            )
            # If some records succeeded, record partial success
            if successful_count > 0:
                record_job_status(job_id, f"purchase_orders_partial_{invoice_number}")
            return {"loaded_records": successful_count, "failed_records": failed_count}

    except Exception as e:
        log.error(f"Error processing invoice {invoice_number}: {e}")
        # When we can't process an invoice at all, we don't know how many records it would have had
        # So we'll return 0 loaded and 1 failed (representing the failed invoice processing)
        return {"loaded_records": 0, "failed_records": 1}


async def extract_and_load_purchase_order_details(
    job_id: str, media_type: str, minutes_since_update: int
) -> Dict[str, Any]:
    """
    Extract and load purchase order details with improved error tracking.
    """
    log.info("Starting optimized extract_and_load_purchase_order_details")
    extraction_timestamp = get_current_timestamp()
    headers = get_purchase_order_headers()

    # Fetch all invoice numbers
    invoice_numbers = await fetch_vendor_invoice_numbers(minutes_since_update)

    if not invoice_numbers:
        log.info("No invoice numbers found for the specified time period")
        return {
            "api_type": "purchase_orders",
            "total_invoices": 0,
            "processed_invoices": 0,
            "failed_invoices": 0,
            "loaded_records": 0,
            "failed_records": 0,
            "extraction_timestamp": extraction_timestamp,
        }

    log.info(f"Found {len(invoice_numbers)} unique invoice numbers to process")

    total_loaded_records = 0
    total_failed_records = 0
    processed_invoices = 0
    failed_invoices = 0
    batch_delay_seconds = 5.0

    async with httpx.AsyncClient(timeout=REQUEST_TIMEOUT) as client:
        #Batch number for delay logic
        batches = list(chunk_list(invoice_numbers, BATCH_SIZE))
        total_batches = len(batches)
        
        for batch_num, batch in enumerate(batches, 1):
            log.info(f"Processing batch {batch_num}/{total_batches} of {len(batch)} invoices")
            sem = asyncio.Semaphore(CONCURRENT_REQUESTS)

            async def bounded_process(inv):
                async with sem:
                    return await process_invoice(
                        client,
                        inv,
                        headers,
                        minutes_since_update,
                        media_type,
                        extraction_timestamp,
                        job_id,
                    )

            # Process the batch
            results = await asyncio.gather(
                *(bounded_process(inv) for inv in batch), return_exceptions=True
            )

            # Process results
            for i, result in enumerate(results):
                if isinstance(result, Exception):
                    log.error(f"Exception processing invoice {batch[i]}: {result}")
                    failed_invoices += 1
                    total_failed_records += (
                        1  # Count as 1 failed record for the failed invoice
                    )
                elif isinstance(result, dict):
                    processed_invoices += 1
                    total_loaded_records += result.get("loaded_records", 0)
                    total_failed_records += result.get("failed_records", 0)

                    # Count failed invoices (those that had failures)
                    if (
                        result.get("failed_records", 0) > 0
                        and result.get("loaded_records", 0) == 0
                    ):
                        failed_invoices += 1
                else:
                    log.error(
                        f"Unexpected result type for invoice {batch[i]}: {type(result)}"
                    )
                    failed_invoices += 1
                    total_failed_records += 1
            
            if batch_num < total_batches: 
                log.info(f"Waiting {batch_delay_seconds}s before next batch...")
                await asyncio.sleep(batch_delay_seconds)

    # Final summary
    total_invoices = len(invoice_numbers)
    log.info(f"Purchase order processing complete:")
    log.info(f"  Total invoices: {total_invoices}")
    log.info(f"  Processed invoices: {processed_invoices}")
    log.info(f"  Failed invoices: {failed_invoices}")
    log.info(f"  Total loaded records: {total_loaded_records}")
    log.info(f"  Total failed records: {total_failed_records}")

    return {
        "api_type": "purchase_orders",
        "total_invoices": total_invoices,
        "processed_invoices": processed_invoices,
        "failed_invoices": failed_invoices,
        "loaded_records": total_loaded_records,
        "failed_records": total_failed_records,
        "extraction_timestamp": extraction_timestamp,
    }
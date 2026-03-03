import json
from datetime import datetime
from typing import Any, Dict, List

from logger import log

# Constants
MAX_FIREHOSE_RECORD_SIZE = 950000


def get_current_timestamp():
    """Get current timestamp in ISO format."""
    return datetime.now().isoformat()


def chunk_array_data(
    array_data, max_size_bytes=MAX_FIREHOSE_RECORD_SIZE, max_items_per_chunk=50
):
    """
    Recursively chunk array data until all chunks are below the size limit.

    """
    if not array_data:
        return []

    # Start with the requested chunk size
    items_per_chunk = min(max_items_per_chunk, len(array_data))

    while items_per_chunk > 0:
        # Try chunking with current size
        chunks = [
            array_data[i : i + items_per_chunk]
            for i in range(0, len(array_data), items_per_chunk)
        ]
        valid_chunks = True

        for chunk in chunks:
            # Create a test structure similar to what would be sent to Firehose
            test_chunk = {
                "extraction_timestamp": "2023-01-01T00:00:00",
                "api_response": chunk,
            }

            # Check if this chunk would be under the size limit
            chunk_size = len(json.dumps(test_chunk).encode("utf-8"))
            if chunk_size >= max_size_bytes:
                valid_chunks = False
                log.info(
                    f"Chunk with {len(chunk)} items is {chunk_size} bytes, reducing size"
                )
                break

        if valid_chunks:
            return chunks

        # Reduce items per chunk and re-try
        items_per_chunk = max(1, items_per_chunk // 2)

    # If we get here with items_per_chunk=1, even single items are too large
    if items_per_chunk == 0:
        log.warning("Unable to chunk array - individual items may be too large")
        return [[item] for item in array_data[:10]]

    return chunks


def chunk_by_identifier(data, identifier_field):
    """
    Group data items by a specific identifier field.

    """
    chunks_by_id = {}

    for item in data:

        if identifier_field not in item:
            continue

        field_value = item[identifier_field]
        if field_value not in chunks_by_id:
            chunks_by_id[field_value] = []

        chunks_by_id[field_value].append(item)

    # Return list of chunks
    return list(chunks_by_id.values())


def create_chunk_record(data, source_name, chunk_info=None, timestamp=None):
    """
    Create a properly formatted record for Firehose with metadata.

    """
    if timestamp is None:
        timestamp = get_current_timestamp()

    # Build file name
    file_name = source_name
    if chunk_info:
        # Add chunk information to file name
        for key, value in chunk_info.items():
            if key != "data":  # Skip the actual data
                file_name += f"_{key}_{value}"

    # Build data structure
    chunk_data = {"extraction_timestamp": timestamp, "api_response": data}

    if chunk_info:
        for key, value in chunk_info.items():
            if key != "data" and key not in chunk_data:
                chunk_data[key] = value

    # Create the full record
    return json.dumps({"source_file": file_name, "json_data": json.dumps(chunk_data)})


def create_metadata_record(metadata, source_name, suffix="metadata"):
    """
    Create a metadata record for when data is too large or for summaries.

    """
    if "extraction_timestamp" not in metadata:
        metadata["extraction_timestamp"] = get_current_timestamp()

    return json.dumps(
        {"source_file": f"{source_name}_{suffix}", "json_data": json.dumps(metadata)}
    )


def handle_oversized_item(
    item, chunk_field, field_value, extraction_timestamp, source_name, index
):
    """
    Create metadata record for items too large for Firehose.
    """
    try:
        # Extract only high-level metadata
        meta_record = {
            "extraction_timestamp": extraction_timestamp,
            "record_index": index,
            "metadata_only": True,
        }

        if chunk_field and field_value is not None:
            meta_record[chunk_field] = field_value

        # Add size information
        try:
            item_size = len(json.dumps(item).encode("utf-8"))
            meta_record["size_bytes"] = item_size
        except:
            pass

        return json.dumps(
            {
                "source_file": f"{source_name}_record_{index}_meta",
                "json_data": json.dumps(meta_record),
            }
        )
    except Exception as e:
        log.error(f"Failed to create metadata for oversized item: {e}")
        return None


def process_chunks_for_firehose(
    chunks, source_name, api_type, job_id=None, chunk_info=None
):
    """
    Process size-based chunks and prepare records for Firehose.

    """
    extraction_timestamp = get_current_timestamp()
    result_records = []

    for chunk_idx, chunk in enumerate(chunks, 1):
        # Build chunk data
        chunk_data = {
            "extraction_timestamp": extraction_timestamp,
            "chunk_number": chunk_idx,
            "total_chunks": len(chunks),
            "record_count": len(chunk),
            "api_response": chunk,
        }

        # Add any additional chunk info
        if chunk_info:
            for key, value in chunk_info.items():
                if key not in chunk_data:  # Don't overwrite existing keys
                    chunk_data[key] = value

        # Check size
        chunk_json = json.dumps(chunk_data)
        chunk_size = len(chunk_json.encode("utf-8"))

        if chunk_size < MAX_FIREHOSE_RECORD_SIZE:
            # Create the record
            data_file = json.dumps(
                {
                    "source_file": f"{source_name}_chunk_{chunk_idx}",
                    "json_data": chunk_json,
                }
            )

            result_records.append(data_file)

            # Record progress if job_id provided
            if job_id:
                from helper import record_job_status

                record_job_status(job_id, f"{api_type}_processed_chunk_{chunk_idx}")
        else:
            log.warning(f"Chunk {chunk_idx} too large: {chunk_size} bytes")
            metadata = {
                "extraction_timestamp": extraction_timestamp,
                "chunk_number": chunk_idx,
                "error": "Chunk too large for Firehose",
                "size_bytes": chunk_size,
                "items_count": len(chunk),
            }

            log.info(f"Metadata for oversized chunk: {json.dumps(metadata)}")

    summary = {
        "extraction_timestamp": extraction_timestamp,
        "total_chunks": len(chunks),
        "chunking_method": "size",
        "total_items": sum(len(chunk) for chunk in chunks),
    }

    log.info(f"Summary for {source_name}: {json.dumps(summary)}")

    return result_records

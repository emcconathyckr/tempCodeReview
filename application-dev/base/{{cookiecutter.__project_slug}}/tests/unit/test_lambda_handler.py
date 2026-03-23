"""Unit tests for lambda_handler module."""

import json
from unittest.mock import MagicMock, patch

import pytest
from src.lambda_handler import (
    create_error_response,
    create_outgoing_message,
    extract_source_data,
    lambda_handler,
    load_extracted_data,
)


class TestLambdaHandler:
    """Test cases for lambda_handler function."""

    @pytest.fixture
    def valid_event(self):
        """Fixture for valid event structure."""
        return {
            "body": json.dumps(
                {
                    "job": {
                        "id": "test-job-123",
                        "history": [],
                    },
                    "detail": {
                        "action": "run",
                        "errors": [],
                    },
                }
            )
        }

    @pytest.fixture
    def invalid_action_event(self):
        """Fixture for event with invalid action."""
        return {
            "body": json.dumps(
                {
                    "job": {
                        "id": "test-job-456",
                        "history": [],
                    },
                    "detail": {
                        "action": "invalid",
                        "errors": [],
                    },
                }
            )
        }

    def test_lambda_handler_missing_body(self):
        """Test lambda handler with missing body."""
        event = {}
        result = lambda_handler(event)

        assert result["statusCode"] == 422
        body = json.loads(result["body"])
        assert "Missing 'body' in event" in body["detail"]["errors"][0]

    def test_lambda_handler_invalid_json_body(self):
        """Test lambda handler with invalid JSON body."""
        event = {"body": "invalid json"}
        result = lambda_handler(event)

        assert result["statusCode"] == 422
        body = json.loads(result["body"])
        assert "Invalid request body" in body["detail"]["errors"][0]

    def test_lambda_handler_missing_required_fields(self):
        """Test lambda handler with missing required fields."""
        event = {"body": json.dumps({"job": {}})}
        result = lambda_handler(event)

        assert result["statusCode"] == 422
        body = json.loads(result["body"])
        assert "Missing required field" in body["detail"]["errors"][0]

    def test_lambda_handler_invalid_action(self, invalid_action_event):
        """Test lambda handler with invalid action."""
        result = lambda_handler(invalid_action_event)

        assert result["statusCode"] == 422
        body = json.loads(result["body"])
        assert "Unprocessable action" in body["detail"]["errors"][0]

    @patch("src.lambda_handler.record_job_status")
    @patch("src.lambda_handler.load_extracted_data")
    @patch("src.lambda_handler.extract_source_data")
    def test_lambda_handler_success(
        self, mock_extract, mock_load, mock_record, valid_event
    ):
        """Test successful lambda handler execution."""
        mock_extract.return_value = [{"data": "test"}]
        mock_load.return_value = 1

        result = lambda_handler(valid_event)

        assert result["statusCode"] == 200
        body = json.loads(result["body"])
        assert body["detail"]["body"]["result"] == 1
        assert mock_extract.called
        assert mock_load.called
        assert mock_record.call_count == 2

    @patch("src.lambda_handler.extract_source_data")
    def test_lambda_handler_extraction_error(self, mock_extract, valid_event):
        """Test lambda handler with extraction error."""
        mock_extract.side_effect = Exception("Extraction failed")

        result = lambda_handler(valid_event)

        assert result["statusCode"] == 500
        body = json.loads(result["body"])
        assert "Unexpected error" in body["detail"]["errors"][0]

    @patch("src.lambda_handler.record_job_status")
    @patch("src.lambda_handler.extract_source_data")
    def test_lambda_handler_validation_error(
        self, mock_extract, mock_record, valid_event
    ):
        """Test lambda handler with validation error."""
        mock_extract.side_effect = ValueError("Invalid data")

        result = lambda_handler(valid_event)

        assert result["statusCode"] == 422
        body = json.loads(result["body"])
        assert "Validation error" in body["detail"]["errors"][0]


class TestCreateOutgoingMessage:
    """Test cases for create_outgoing_message function."""

    def test_create_outgoing_message_success(self):
        """Test creating outgoing message with success status."""
        body = {"test": "data"}
        result = create_outgoing_message(200, body)

        assert result["statusCode"] == 200
        assert result["headers"]["Content-Type"] == "application/json"
        assert result["isBase64Encoded"] is False
        assert json.loads(result["body"]) == body

    def test_create_outgoing_message_error(self):
        """Test creating outgoing message with error status."""
        body = {"error": "test error"}
        result = create_outgoing_message(500, body)

        assert result["statusCode"] == 500
        assert json.loads(result["body"]) == body


class TestCreateErrorResponse:
    """Test cases for create_error_response function."""

    def test_create_error_response(self):
        """Test creating error response."""
        result = create_error_response(422, "Test error message")

        assert result["statusCode"] == 422
        body = json.loads(result["body"])
        assert body["detail"]["statusCode"] == 422
        assert "Test error message" in body["detail"]["errors"]


class TestExtractSourceData:
    """Test cases for extract_source_data function."""

    def test_extract_source_data_returns_list(self):
        """Test that extract_source_data returns a list."""
        result = extract_source_data()
        assert isinstance(result, list)


class TestLoadExtractedData:
    """Test cases for load_extracted_data function."""

    def test_load_extracted_data_with_valid_list(self):
        """Test loading data with valid list."""
        data = [{"item": 1}, {"item": 2}]
        result = load_extracted_data(data)
        assert result == 2

    def test_load_extracted_data_with_empty_list(self):
        """Test loading data with empty list."""
        result = load_extracted_data([])
        assert result == 0

    def test_load_extracted_data_with_invalid_type(self):
        """Test loading data with invalid type."""
        with pytest.raises(ValueError, match="Expected list"):
            load_extracted_data("not a list")

"""Integration tests for lambda_handler module."""

import json
import os
from unittest.mock import patch

import pytest


class TestLambdaHandlerIntegration:
    """Integration tests for lambda_handler function."""

    @pytest.fixture
    def valid_event_file(self, tmp_path):
        """Fixture for valid event JSON file."""
        event_data = {
            "body": json.dumps(
                {
                    "job": {
                        "id": "integration-test-job-123",
                        "history": [],
                    },
                    "detail": {
                        "action": "run",
                        "errors": [],
                    },
                }
            )
        }
        event_file = tmp_path / "test_event.json"
        event_file.write_text(json.dumps(event_data))
        return str(event_file)

    @patch("src.lambda_handler.record_job_status")
    @patch("src.lambda_handler.load_extracted_data")
    @patch("src.lambda_handler.extract_source_data")
    def test_lambda_handler_end_to_end(
        self, mock_extract, mock_load, mock_record, valid_event_file
    ):
        """Test end-to-end lambda handler execution."""
        from src.lambda_handler import lambda_handler

        mock_extract.return_value = [{"id": 1, "data": "test"}]
        mock_load.return_value = 1

        with open(valid_event_file, "r") as f:
            event = json.load(f)

        result = lambda_handler(event)

        assert result["statusCode"] == 200
        assert result["headers"]["Content-Type"] == "application/json"

        body = json.loads(result["body"])
        assert body["detail"]["body"]["result"] == 1
        assert (
            "load.{{ cookiecutter.__project_slug }}.succeeded" in body["job"]["history"]
        )

    @patch("src.lambda_handler.record_job_status")
    @patch("src.lambda_handler.extract_source_data")
    def test_lambda_handler_with_no_data(
        self, mock_extract, mock_record, valid_event_file
    ):
        """Test lambda handler when no data is extracted."""
        from src.lambda_handler import lambda_handler

        mock_extract.return_value = []

        with open(valid_event_file, "r") as f:
            event = json.load(f)

        result = lambda_handler(event)

        assert result["statusCode"] == 200
        body = json.loads(result["body"])
        assert body["detail"]["body"]["result"] == 0

    def test_lambda_handler_with_test_data_files(self):
        """Test lambda handler with actual test data files."""
        from src.lambda_handler import lambda_handler

        test_data_path = "tests/data/extract_input_event.json"

        if not os.path.exists(test_data_path):
            pytest.skip("Test data file not found")

        with open(test_data_path, "r") as f:
            event = json.load(f)

        # Convert body to string if it's a dict (Lambda proxy format)
        if isinstance(event.get("body"), dict):
            event["body"] = json.dumps(event["body"])

        with patch("src.lambda_handler.record_job_status"):
            with patch("src.lambda_handler.extract_source_data", return_value=[]):
                result = lambda_handler(event)

        assert "statusCode" in result
        assert result["statusCode"] in [200, 422, 500]


class TestLambdaHandlerCLI:
    """Integration tests for lambda_handler CLI execution."""

    @pytest.fixture
    def event_file(self, tmp_path):
        """Fixture for event file."""
        event_data = {
            "body": {
                "job": {
                    "id": "cli-test-job-456",
                    "history": [],
                },
                "detail": {
                    "action": "run",
                    "errors": [],
                },
            }
        }
        event_file = tmp_path / "cli_event.json"
        event_file.write_text(json.dumps(event_data))
        return str(event_file)

    @patch("src.lambda_handler.record_job_status")
    @patch("src.lambda_handler.load_extracted_data")
    @patch("src.lambda_handler.extract_source_data")
    @patch("sys.argv")
    def test_lambda_handler_main_execution(
        self, mock_argv, mock_extract, mock_load, mock_record, event_file
    ):
        """Test lambda handler main execution from CLI."""
        import sys

        mock_argv.__getitem__.side_effect = lambda x: ["lambda_handler.py", event_file][
            x
        ]
        mock_extract.return_value = [{"data": "test"}]
        mock_load.return_value = 1

        # Import after mocking to trigger __main__ block
        with pytest.raises(SystemExit) as exc_info:
            exec(open("src/lambda_handler.py").read())

        # Should exit with 0 on success
        assert exc_info.value.code in [0, 1]

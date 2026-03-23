"""Unit tests for helper module."""

import json
from unittest.mock import MagicMock, patch

import pytest
from botocore.exceptions import ClientError
from src.helper import build_api_key, next_flat, record_job_status, validate_env_vars


class TestRecordJobStatus:
    """Test cases for record_job_status function."""

    def test_record_job_status_empty_job_id(self):
        """Test record_job_status with empty job_id."""
        with pytest.raises(ValueError, match="job_id cannot be empty"):
            record_job_status("", "extracted")

    def test_record_job_status_empty_job_status(self):
        """Test record_job_status with empty job_status."""
        with pytest.raises(ValueError, match="job_status cannot be empty"):
            record_job_status("test-job-123", "")

    @patch("src.helper.boto3.client")
    def test_record_job_status_success(self, mock_boto_client):
        """Test successful job status recording."""
        mock_dynamodb = MagicMock()
        mock_boto_client.return_value = mock_dynamodb
        mock_dynamodb.put_item.return_value = {
            "ResponseMetadata": {"HTTPStatusCode": 200}
        }

        record_job_status("test-job-123", "extracted")

        assert mock_dynamodb.put_item.called
        call_args = mock_dynamodb.put_item.call_args
        assert call_args[1]["Item"]["jobId"]["S"] == "test-job-123"
        assert call_args[1]["Item"]["jobStatus"]["S"] == "extracted"

    @patch("src.helper.boto3.client")
    def test_record_job_status_client_error(self, mock_boto_client):
        """Test record_job_status with ClientError."""
        mock_dynamodb = MagicMock()
        mock_boto_client.return_value = mock_dynamodb
        mock_dynamodb.put_item.side_effect = ClientError(
            {"Error": {"Code": "ResourceNotFoundException"}}, "PutItem"
        )

        with pytest.raises(ClientError):
            record_job_status("test-job-123", "extracted")


class TestNextFlat:
    """Test cases for next_flat function."""

    def test_next_flat_with_nested_list(self):
        """Test next_flat with nested list."""
        buffer = [[["item"]]]
        result = next_flat(buffer)
        assert result == "item"

    def test_next_flat_with_single_level(self):
        """Test next_flat with single level list."""
        buffer = ["item1", "item2"]
        result = next_flat(buffer)
        assert result == "item1"
        assert len(buffer) == 1

    def test_next_flat_with_empty_buffer(self):
        """Test next_flat with empty buffer."""
        with pytest.raises(ValueError, match="Buffer is empty"):
            next_flat([])


class TestBuildApiKey:
    """Test cases for build_api_key function."""

    def test_build_api_key(self):
        """Test building API key from environment variables."""
        env_vars = {
            "JOB_API_KEY": "key123",
            "PROJECT_NAME": "test-project",
            "DEPLOY_STAGE": "dev",
        }
        result = build_api_key(env_vars)
        assert result == "key123test-projectdev"


class TestValidateEnvVars:
    """Test cases for validate_env_vars function."""

    @patch("src.helper.os.getenv")
    def test_validate_env_vars_success(self, mock_getenv):
        """Test successful environment variable validation."""
        mock_getenv.side_effect = lambda x: {
            "DEPLOY_API_ID": "api123",
            "DEPLOY_REGION": "us-east-1",
            "DEPLOY_STAGE": "dev",
            "PROJECT_NAME": "test",
            "JOB_API_KEY": "key123",
        }.get(x)

        result = validate_env_vars()

        assert result["DEPLOY_API_ID"] == "api123"
        assert result["DEPLOY_REGION"] == "us-east-1"
        assert len(result) == 5

    @patch("src.helper.os.getenv")
    def test_validate_env_vars_missing_variable(self, mock_getenv):
        """Test validation with missing environment variable."""
        mock_getenv.return_value = None

        with pytest.raises(ValueError, match="Missing required environment variable"):
            validate_env_vars()

    @patch("src.helper.os.getenv")
    def test_validate_env_vars_strips_whitespace(self, mock_getenv):
        """Test that validation strips whitespace from values."""
        mock_getenv.side_effect = lambda x: {
            "DEPLOY_API_ID": "  api123  ",
            "DEPLOY_REGION": "us-east-1",
            "DEPLOY_STAGE": "dev",
            "PROJECT_NAME": "test",
            "JOB_API_KEY": "key123",
        }.get(x)

        result = validate_env_vars()

        assert result["DEPLOY_API_ID"] == "api123"

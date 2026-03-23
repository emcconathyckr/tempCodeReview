"""Unit tests for runapi module."""

from unittest.mock import MagicMock, patch

import pytest
import requests
from scripts.jams.runapi import (
    build_api_key,
    get_request,
    get_session,
    parse_response,
    poll_api,
    post_request,
    validate_env_vars,
)


class TestValidateEnvVars:
    """Test cases for validate_env_vars function."""

    @patch("scripts.jams.runapi.os.getenv")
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
        assert len(result) == 5

    @patch("scripts.jams.runapi.os.getenv")
    def test_validate_env_vars_missing_variable(self, mock_getenv):
        """Test validation with missing environment variable."""
        mock_getenv.return_value = None

        with pytest.raises(ValueError, match="Missing required environment variable"):
            validate_env_vars()


class TestGetSession:
    """Test cases for get_session function."""

    def test_get_session_returns_session(self):
        """Test that get_session returns a requests Session."""
        session = get_session()
        assert isinstance(session, requests.Session)

    def test_get_session_has_retry_adapter(self):
        """Test that session has retry adapter mounted."""
        session = get_session()
        adapter = session.get_adapter("https://example.com")
        assert adapter is not None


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


class TestPostRequest:
    """Test cases for post_request function."""

    @pytest.fixture
    def env_vars(self):
        """Fixture for environment variables."""
        return {
            "DEPLOY_API_ID": "api123",
            "DEPLOY_REGION": "us-east-1",
            "DEPLOY_STAGE": "dev",
            "PROJECT_NAME": "test",
            "JOB_API_KEY": "key123",
        }

    def test_post_request_success(self, env_vars):
        """Test successful POST request."""
        mock_session = MagicMock()
        mock_response = MagicMock()
        mock_response.json.return_value = {"detail": {"statusCode": 200}}
        mock_session.post.return_value = mock_response

        result = post_request(mock_session, "job-123", env_vars)

        assert result == {"detail": {"statusCode": 200}}
        assert mock_session.post.called

    def test_post_request_timeout(self, env_vars):
        """Test POST request with timeout."""
        mock_session = MagicMock()
        mock_session.post.side_effect = requests.exceptions.Timeout()

        with pytest.raises(requests.exceptions.Timeout):
            post_request(mock_session, "job-123", env_vars)

    def test_post_request_http_error(self, env_vars):
        """Test POST request with HTTP error."""
        mock_session = MagicMock()
        mock_response = MagicMock()
        mock_response.raise_for_status.side_effect = requests.exceptions.HTTPError()
        mock_session.post.return_value = mock_response

        with pytest.raises(requests.exceptions.HTTPError):
            post_request(mock_session, "job-123", env_vars)


class TestGetRequest:
    """Test cases for get_request function."""

    @pytest.fixture
    def env_vars(self):
        """Fixture for environment variables."""
        return {
            "DEPLOY_API_ID": "api123",
            "DEPLOY_REGION": "us-east-1",
            "DEPLOY_STAGE": "dev",
            "PROJECT_NAME": "test",
            "JOB_API_KEY": "key123",
        }

    def test_get_request_success(self, env_vars):
        """Test successful GET request."""
        mock_session = MagicMock()
        mock_response = MagicMock()
        mock_response.json.return_value = {
            "job": [{"jobId": "job-123", "jobStatus": "loaded"}]
        }
        mock_session.get.return_value = mock_response

        result = get_request(mock_session, "job-123", env_vars)

        assert result["job"][0]["jobStatus"] == "loaded"
        assert mock_session.get.called


class TestPollApi:
    """Test cases for poll_api function."""

    @pytest.fixture
    def env_vars(self):
        """Fixture for environment variables."""
        return {
            "DEPLOY_API_ID": "api123",
            "DEPLOY_REGION": "us-east-1",
            "DEPLOY_STAGE": "dev",
            "PROJECT_NAME": "test",
            "JOB_API_KEY": "key123",
        }

    @patch("scripts.jams.runapi.get_request")
    @patch("scripts.jams.runapi.time.sleep")
    def test_poll_api_success(self, mock_sleep, mock_get_request, env_vars):
        """Test successful polling."""
        mock_get_request.return_value = {
            "job": [{"jobId": "job-123", "jobStatus": "loaded"}]
        }
        mock_session = MagicMock()

        result = poll_api(mock_session, "job-123", env_vars)

        assert result == 0
        assert mock_get_request.called

    @patch("scripts.jams.runapi.get_request")
    @patch("scripts.jams.runapi.time.sleep")
    def test_poll_api_extracted_status(self, mock_sleep, mock_get_request, env_vars):
        """Test polling with extracted status."""
        mock_get_request.return_value = {
            "job": [{"jobId": "job-123", "jobStatus": "extracted"}]
        }
        mock_session = MagicMock()

        result = poll_api(mock_session, "job-123", env_vars)

        assert result == 0

    @patch("scripts.jams.runapi.get_request")
    @patch("scripts.jams.runapi.time.sleep")
    def test_poll_api_failed_status(self, mock_sleep, mock_get_request, env_vars):
        """Test polling with failed status."""
        mock_get_request.return_value = {
            "job": [{"jobId": "job-123", "jobStatus": "failed"}]
        }
        mock_session = MagicMock()

        result = poll_api(mock_session, "job-123", env_vars)

        assert result == 1

    @patch("scripts.jams.runapi.get_request")
    @patch("scripts.jams.runapi.time.sleep")
    @patch("scripts.jams.runapi.MAX_POLL_TIME", 1)
    def test_poll_api_timeout(self, mock_sleep, mock_get_request, env_vars):
        """Test polling timeout."""
        mock_get_request.return_value = {
            "job": [{"jobId": "job-123", "jobStatus": "running"}]
        }
        mock_session = MagicMock()

        result = poll_api(mock_session, "job-123", env_vars)

        assert result == 1


class TestParseResponse:
    """Test cases for parse_response function."""

    @pytest.fixture
    def env_vars(self):
        """Fixture for environment variables."""
        return {
            "DEPLOY_API_ID": "api123",
            "DEPLOY_REGION": "us-east-1",
            "DEPLOY_STAGE": "dev",
            "PROJECT_NAME": "test",
            "JOB_API_KEY": "key123",
        }

    def test_parse_response_success_with_results(self, env_vars):
        """Test parsing successful response with results."""
        mock_session = MagicMock()
        response = {
            "detail": {
                "statusCode": 200,
                "body": {"result": 5},
                "errors": [],
            }
        }

        result = parse_response(mock_session, response, "job-123", env_vars)

        assert result == 0

    def test_parse_response_success_no_results(self, env_vars):
        """Test parsing successful response with no results."""
        mock_session = MagicMock()
        response = {
            "detail": {
                "statusCode": 200,
                "body": {"result": 0},
                "errors": [],
            }
        }

        result = parse_response(mock_session, response, "job-123", env_vars)

        assert result == 0

    def test_parse_response_error_422(self, env_vars):
        """Test parsing 422 error response."""
        mock_session = MagicMock()
        response = {
            "detail": {
                "statusCode": 422,
                "errors": ["Validation error"],
            }
        }

        result = parse_response(mock_session, response, "job-123", env_vars)

        assert result == 1

    def test_parse_response_error_500(self, env_vars):
        """Test parsing 500 error response."""
        mock_session = MagicMock()
        response = {
            "detail": {
                "statusCode": 500,
                "errors": ["Server error"],
            }
        }

        result = parse_response(mock_session, response, "job-123", env_vars)

        assert result == 1

    @patch("scripts.jams.runapi.poll_api")
    def test_parse_response_long_running_job(self, mock_poll_api, env_vars):
        """Test parsing response for long running job."""
        mock_session = MagicMock()
        mock_poll_api.return_value = 0
        response = {"message": "Job timed out, polling required"}

        result = parse_response(mock_session, response, "job-123", env_vars)

        assert result == 0
        assert mock_poll_api.called

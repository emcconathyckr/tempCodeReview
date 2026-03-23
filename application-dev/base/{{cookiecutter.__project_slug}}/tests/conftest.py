"""Shared pytest fixtures and configuration."""

import json
import os
import sys
from pathlib import Path

import pytest

# Add src directory to Python path for imports
src_path = Path(__file__).parent.parent / "src"
sys.path.insert(0, str(src_path))

# Add scripts directory to Python path
scripts_path = Path(__file__).parent.parent / "scripts"
sys.path.insert(0, str(scripts_path))


@pytest.fixture
def mock_env_vars(monkeypatch):
    """Fixture to set mock environment variables."""
    env_vars = {
        "DEPLOY_ENV": "dev",
        "ETL_DYNAMODB_TABLE": "test-dynamodb-table",
        "PROJECT_NAME": "test-project",
        "SECRETNAME_SHARED": "test/shared/secret",
        "SECRETNAME_UNIQUE": "test/unique/secret",
        "ETL_FIREHOSE_STREAM": "test-firehose-stream",
        "LOGLEVEL": "INFO",
        "DEPLOY_API_ID": "test-api-id",
        "DEPLOY_REGION": "us-east-2",
        "DEPLOY_STAGE": "dev",
        "JOB_API_KEY": "test-api-key",
    }

    for key, value in env_vars.items():
        monkeypatch.setenv(key, value)

    return env_vars


@pytest.fixture
def sample_job_id():
    """Fixture for sample job ID."""
    return "test-job-12345"


@pytest.fixture
def sample_event_body():
    """Fixture for sample event body."""
    return {
        "detail-type": "runJob",
        "source": "JAMSscheduler",
        "job": {
            "type": "AWS Pipeline",
            "history": [],
            "id": "test-job-12345",
        },
        "detail": {
            "action": "run",
            "statusCode": 100,
            "errors": [],
        },
    }


@pytest.fixture
def sample_lambda_event(sample_event_body):
    """Fixture for sample Lambda event."""
    return {
        "statusCode": 200,
        "headers": {
            "Content-Type": "application/json",
            "Access-Control-Allow-Origin": "*",
        },
        "body": json.dumps(sample_event_body),
        "isBase64Encoded": False,
    }


@pytest.fixture
def test_data_dir():
    """Fixture for test data directory path."""
    return Path(__file__).parent / "data"


@pytest.fixture
def load_test_data(test_data_dir):
    """Fixture factory to load test data files."""

    def _load(filename):
        filepath = test_data_dir / filename
        if not filepath.exists():
            pytest.skip(f"Test data file not found: {filename}")

        with open(filepath, "r") as f:
            return json.load(f)

    return _load


@pytest.fixture
def mock_boto3_clients(monkeypatch):
    """Fixture to mock boto3 clients."""
    from unittest.mock import MagicMock

    mock_dynamodb = MagicMock()
    mock_secrets = MagicMock()
    mock_firehose = MagicMock()

    def mock_client(service_name, **kwargs):
        if service_name == "dynamodb":
            return mock_dynamodb
        elif service_name == "secretsmanager":
            return mock_secrets
        elif service_name == "firehose":
            return mock_firehose
        return MagicMock()

    import boto3

    monkeypatch.setattr(boto3, "client", mock_client)

    return {
        "dynamodb": mock_dynamodb,
        "secretsmanager": mock_secrets,
        "firehose": mock_firehose,
    }


@pytest.fixture
def mock_secrets_response():
    """Fixture for mock secrets manager response."""
    return {
        "dev.snowflake.SNOWFLAKE_USERNAME": "test_user",
        "dev.snowflake.SNOWFLAKE_PASSWORD": "test_pass",
        "dev.snowflake.SNOWFLAKE_ACCOUNT": "test_account",
        "dev.snowflake.SNOWFLAKE_ROLE": "test_role",
        "dev.snowflake.SNOWFLAKE_WAREHOUSE": "test_warehouse",
        "dev.snowflake.SNOWFLAKE_DATABASE": "test_db",
        "dev.snowflake.SNOWFLAKE_SCHEMA": "test_schema",
        "dev.source.SOURCE_HOST": "localhost",
        "dev.source.SOURCE_PORT": "5432",
        "dev.source.SOURCE_USERNAME": "test_user",
        "dev.source.SOURCE_PASSWORD": "test_pass",
    }


# Pytest hooks
def pytest_configure(config):
    """Configure pytest with custom settings."""
    config.addinivalue_line("markers", "unit: mark test as a unit test")
    config.addinivalue_line("markers", "integration: mark test as an integration test")
    config.addinivalue_line("markers", "slow: mark test as slow running")
    config.addinivalue_line("markers", "aws: mark test as requiring AWS services")


def pytest_collection_modifyitems(config, items):
    """Modify test collection to add markers automatically."""
    for item in items:
        # Auto-mark tests based on their location
        if "unit" in str(item.fspath):
            item.add_marker(pytest.mark.unit)
        elif "integration" in str(item.fspath):
            item.add_marker(pytest.mark.integration)

        # Mark AWS-related tests
        if "aws" in item.nodeid.lower() or "boto" in item.nodeid.lower():
            item.add_marker(pytest.mark.aws)

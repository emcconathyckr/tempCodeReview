"""Integration tests for AWS services."""

import json
import time
from unittest.mock import patch

import boto3
import pytest
from botocore.exceptions import ClientError


@pytest.mark.integration
class TestDynamoDBIntegration:
    """Integration tests for DynamoDB operations."""

    @pytest.fixture
    def dynamodb_client(self):
        """Fixture for DynamoDB client."""
        return boto3.client("dynamodb", region_name="us-east-2")

    @patch("src.helper.config.ETL_DYNAMODB_TABLE", "test-table")
    @patch("src.helper.config.PROJECT_NAME", "test-project")
    def test_record_job_status_integration(self, dynamodb_client):
        """Test recording job status to DynamoDB (mocked)."""
        from src.helper import record_job_status

        job_id = f"integration-test-{int(time.time())}"

        with patch("src.helper.boto3.client", return_value=dynamodb_client):
            with patch.object(dynamodb_client, "put_item") as mock_put:
                mock_put.return_value = {"ResponseMetadata": {"HTTPStatusCode": 200}}

                record_job_status(job_id, "extracted")

                assert mock_put.called
                call_args = mock_put.call_args[1]
                assert call_args["Item"]["jobId"]["S"] == job_id
                assert call_args["Item"]["jobStatus"]["S"] == "extracted"


@pytest.mark.integration
class TestSecretsManagerIntegration:
    """Integration tests for Secrets Manager operations."""

    @pytest.fixture
    def secrets_client(self):
        """Fixture for Secrets Manager client."""
        return boto3.client("secretsmanager", region_name="us-east-2")

    def test_get_secret_integration(self, secrets_client):
        """Test retrieving secret from Secrets Manager (mocked)."""
        from src.secret_config import get_secret

        secret_name = "test/secret"
        expected_secret = {"key": "value"}

        with patch.object(secrets_client, "get_secret_value") as mock_get:
            mock_get.return_value = {"SecretString": json.dumps(expected_secret)}

            with patch("src.secret_config.boto3.client", return_value=secrets_client):
                result = get_secret(secret_name)

                assert result == expected_secret
                assert mock_get.called


@pytest.mark.integration
class TestFirehoseIntegration:
    """Integration tests for Kinesis Firehose operations."""

    @pytest.fixture
    def firehose_client(self):
        """Fixture for Firehose client."""
        return boto3.client("firehose", region_name="us-east-2")

    @pytest.mark.asyncio
    @patch("src.helper.config.ETL_FIREHOSE_STREAM", "test-stream")
    async def test_send_data_stream_integration(self, firehose_client):
        """Test sending data to Firehose (mocked)."""
        from src.helper import send_data_stream

        test_data = [
            {"id": 1, "data": "test1"},
            {"id": 2, "data": "test2"},
        ]

        with patch("src.helper.boto3.client", return_value=firehose_client):
            with patch.object(firehose_client, "put_record_batch") as mock_put:
                mock_put.return_value = {
                    "FailedPutCount": 0,
                    "RequestResponses": [{"RecordId": "1"}, {"RecordId": "2"}],
                }

                result = await send_data_stream(test_data, "json")

                assert result["result"] == 2
                assert result["failed_put_count"] == 0
                assert mock_put.called


@pytest.mark.integration
class TestAWSErrorHandling:
    """Integration tests for AWS error handling."""

    def test_dynamodb_client_error_handling(self):
        """Test handling of DynamoDB ClientError."""
        from src.helper import record_job_status

        with patch("src.helper.boto3.client") as mock_client:
            mock_dynamodb = mock_client.return_value
            mock_dynamodb.put_item.side_effect = ClientError(
                {
                    "Error": {
                        "Code": "ResourceNotFoundException",
                        "Message": "Table not found",
                    }
                },
                "PutItem",
            )

            with pytest.raises(ClientError) as exc_info:
                record_job_status("test-job", "extracted")

            assert (
                exc_info.value.response["Error"]["Code"] == "ResourceNotFoundException"
            )

    def test_secrets_manager_error_handling(self):
        """Test handling of Secrets Manager errors."""
        from src.secret_config import get_secret

        with patch("src.secret_config.boto3.client") as mock_client:
            mock_secrets = mock_client.return_value
            mock_secrets.get_secret_value.side_effect = ClientError(
                {
                    "Error": {
                        "Code": "ResourceNotFoundException",
                        "Message": "Secret not found",
                    }
                },
                "GetSecretValue",
            )

            with pytest.raises(ClientError) as exc_info:
                get_secret("nonexistent/secret")

            assert (
                exc_info.value.response["Error"]["Code"] == "ResourceNotFoundException"
            )


@pytest.mark.integration
class TestEndToEndWorkflow:
    """End-to-end integration tests."""

    @pytest.mark.asyncio
    @patch("src.helper.config.ETL_DYNAMODB_TABLE", "test-table")
    @patch("src.helper.config.ETL_FIREHOSE_STREAM", "test-stream")
    @patch("src.helper.config.PROJECT_NAME", "test-project")
    async def test_complete_etl_workflow(self):
        """Test complete ETL workflow from extraction to loading."""
        from src.helper import record_job_status, send_data_stream
        from src.lambda_handler import lambda_handler

        event = {
            "body": json.dumps(
                {
                    "job": {
                        "id": "e2e-test-job",
                        "history": [],
                    },
                    "detail": {
                        "action": "run",
                        "errors": [],
                    },
                }
            )
        }

        test_data = [{"id": i, "value": f"test{i}"} for i in range(10)]

        with patch("src.lambda_handler.extract_source_data", return_value=test_data):
            with patch("src.lambda_handler.record_job_status"):
                with patch(
                    "src.lambda_handler.load_extracted_data",
                    return_value=len(test_data),
                ):
                    result = lambda_handler(event)

        assert result["statusCode"] == 200
        body = json.loads(result["body"])
        assert body["detail"]["body"]["result"] == 10

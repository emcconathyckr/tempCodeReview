# {{ cookiecutter.project_name }}

Python application process to get data from {{ cookiecutter.project_name }} source.

## Table of Contents

- [Setup](#setup)
  - [Prerequisites](#prerequisites)
  - [AWS Configuration](#aws-configuration)
- [Usage](#usage)
  - [AWS Credentials](#aws-credentials)
  - [Python Environment](#python-environment)
- [Project Structure](#project-structure)
- [Development](#development)
- [Testing](#testing)
  - [Environment Setup](#environment-setup)
  - [Run Tests](#run-tests)
  - [Secrets Manager](#secrets-manager)
- [Examples](#examples)
- [Deployment](#deployment)
  - [GitHub Secrets](#github-secrets)
- [Troubleshooting](#troubleshooting)

## Setup

> [!NOTE]
> This setup section only needs to be done when you setup your first AWS project. Suggestion to run in VScode powered WSL 2 environment for easier development.

### Prerequisites

- Install VScode and WSL Ubuntu and properly setup your dev environment
- Install AWS CLI (skip if already installed)

Install AWS CLI in your home directory:

```bash
cd ~/
curl "https://awscli.amazonaws.com/awscli-exe-linux-x86_64.zip" -o "awscliv2.zip"
unzip awscliv2.zip
sudo ./aws/install
```

### AWS Configuration

> [!IMPORTANT]
> Only configure AWS globally if you have never setup an AWS process before.

Create or update `~/.aws/config`:

```bash
# Replace <go-get-aws-dev-tenet-id> with the DEV tenant account-id
[default]
region = us-east-2
output = json

[profile CKE_DEV]
sso_session = cke-sso
sso_account_id = <go-get-aws-dev-tenet-id>
sso_role_name = CKE_DEV
region = us-east-2
output = json
```

Create or update `~/.aws/credentials`:

```bash
[default]
aws_access_key_id =
aws_secret_access_key =
aws_session_token =

[CKE_DEV]
region = us-east-2
```

## Usage

### AWS Credentials

Get the proper AWS credentials from the console or setup them up locally. Use the [AWS SSO guide](https://docs.aws.amazon.com/cli/latest/userguide/sso-configure-profile-token.html#sso-configure-profile-token-auto-sso).

Login to your SSO via the browser:

```bash
# Setup your AWS SSO account and use the dev cross account profile
# Use CKE_DEV_ADMIN if you have access
export AWS_PROFILE=CKE_DEV
aws sso login --profile CKE_DEV

# Confirm you are using the right profile
aws sts get-caller-identity

# Or validate using make
make validate/aws
```

Alternatively, use temporary credentials from your AWS access portal:

```bash
export AWS_ACCESS_KEY_ID=AWS_ACCESS_KEY_ID
export AWS_SECRET_ACCESS_KEY=AWS_SECRET_ACCESS_KEY
export AWS_SESSION_TOKEN=AWS_SESSION_TOKEN
```

### Python Environment

Create virtual environment for dependency management:

```bash
python -m venv $PWD/.venv
source $PWD/.venv/bin/activate
```

Update your `requirements.in` file with the correct dependencies for your project, then install:

```bash
make setup/python
```

Optionally, setup pre-commit hooks for automatic code quality checks:

```bash
make setup/pre-commit
```

> [!TIP]
> Always activate the venv before coding via `source $PWD/.venv/bin/activate`.

## Development

### Available Make Commands

View all available commands:

```bash
make help
```

### Code Quality

Format python code before committing:

```bash
make format/code
```

Run linting checks:

```bash
make lint
```

Run type checking:

```bash
make type-check
```

Run all code quality checks:

```bash
make check
```

> [!WARNING]
> Pre-commits will enforce code formatting, so run `make format/code` before committing.

## Testing

### Environment Setup

Setup the `.env` file for local python runs and testing:

```bash
cp .env.example .env
# Update the configs with actual values
```

### Run Tests

Run all tests with coverage:

```bash
make test
```

Run only unit tests:

```bash
make test/unit
```

Run only integration tests:

```bash
make test/integration
```

Run tests with specific markers:

```bash
# Run only unit tests
pytest -m unit

# Run only integration tests
pytest -m integration

# Run all except slow tests
pytest -m "not slow"

# Run AWS-related tests
pytest -m aws

# Run with verbose output
pytest -v

# Run specific test file
pytest tests/unit/test_lambda_handler.py

# Run specific test function
pytest tests/unit/test_lambda_handler.py::TestLambdaHandler::test_lambda_handler_success
```

Test the Lambda handler locally:

```bash
make run/lambda

# Or run directly
python src/lambda_handler.py scripts/json/event.json
```

### Secrets Manager

Validate secrets JSON files before deployment:

```bash
make validate/secrets
```

Update the unique project flattened credentials JSON file structure:

```json
{
  "dev.source.SOURCE_HOST": "XXXXXXXX",
  "dev.source.SOURCE_PORT": "22",
  "dev.source.SOURCE_USERNAME": "XXXXXXXX",
  "dev.source.SOURCE_PASSWORD": "XXXXXXXX"
}
```

Deploy secrets to AWS Secrets Manager:

```bash
# Create new secrets (first time only)
make deploy/secrets/dev/create

# Update existing secrets
make deploy/secrets/dev/update

# For shared secrets
make deploy/secrets/shared/dev/create
make deploy/secrets/shared/dev/update
```

### Cleanup

Remove generated files and caches:

```bash
make clean
```


## Project Structure

```
.
├── src/
│   ├── lambda_handler.py      # Main Lambda handler entry point
│   ├── config.py               # Configuration and environment variables
│   ├── helper.py               # Helper functions for AWS services
│   ├── logger.py               # Logging configuration
│   └── secret_config.py        # Secrets Manager integration
├── scripts/
│   ├── jams/
│   │   └── runapi.py          # JAMS scheduler trigger script
│   └── json/
│       └── event.json         # Sample Lambda event for testing
├── tests/
│   ├── unit/                   # Unit tests
│   │   ├── test_lambda_handler.py
│   │   ├── test_helper.py
│   │   └── test_runapi.py
│   ├── integration/            # Integration tests
│   │   ├── test_lambda_handler_integration.py
│   │   └── test_aws_integration.py
│   ├── data/                   # Test data files
│   │   └── extract_input_event.json
│   ├── conftest.py            # Shared test fixtures
│   └── pytest.ini             # Pytest configuration
├── requirements.in             # Direct dependencies
├── requirements.txt            # Pinned dependencies (generated)
├── requirements-dev.txt        # Development dependencies
├── .env.example                # Environment variables template
├── .env                        # Local environment variables (gitignored)
├── Makefile                    # Common development tasks
└── README.md                   # This file
```

## Examples

### Basic Lambda Invocation

```python
# Example event structure for Lambda handler
event = {
    "source": "{{ cookiecutter.project_name }}",
    "action": "extract",
    "parameters": {
        "start_date": "2024-01-01",
        "end_date": "2024-01-31"
    }
}
```

### Local Testing

```bash
# Test with sample event using make
make run/lambda

# Or test directly with Python
python src/lambda_handler.py scripts/json/event.json
```

### Using Secrets Manager

```python
import boto3
import json

def get_secrets():
    client = boto3.client('secretsmanager', region_name='us-east-2')
    secret_value = client.get_secret_value(SecretId='CKE/integrations/pipeline/unique/{{ cookiecutter.__project_slug }}/config')
    return json.loads(secret_value['SecretString'])

# Access secrets
secrets = get_secrets()
host = secrets['dev.source.SOURCE_HOST']
username = secrets['dev.source.SOURCE_USERNAME']
```

## Deployment

Infrastructure and CI/CD for this project is handled in `CKERestaurants/Integration-Centralized-Deployments`.

### Secrets Deployment

Deploy secrets to different environments:

```bash
# Development environment
make deploy/secrets/dev/create      # First time
make deploy/secrets/dev/update      # Updates

# Test environment
make deploy/secrets/test/create
make deploy/secrets/test/update

# Production environment
make deploy/secrets/prod/create
make deploy/secrets/prod/update
```

### GitHub Secrets

> [!NOTE]
> These secrets should already be setup, but verify if needed.

Add these secrets to your GitHub repository:

1. Go to **Settings** → **Secrets and variables** → **Actions**
2. Add three repository secrets:

| Name | Secret |
|------|--------|
| `AWS_ACCOUNT_ID_DEV` | `<go-get-aws-dev-tenet-id>` |
| `AWS_ACCOUNT_ID_TEST` | `<go-get-aws-test-tenet-id>` |
| `AWS_ACCOUNT_ID_PROD` | `<go-get-aws-prod-tenet-id>` |

## Troubleshooting

### AWS SSO Login Issues

**Problem:** `aws sso login` fails or times out

```bash
# Clear SSO cache and retry
rm -rf ~/.aws/sso/cache/
aws sso login --profile CKE_DEV
```

**Problem:** "Error loading SSO Token" or expired session

```bash
# Re-authenticate with SSO
aws sso logout
aws sso login --profile CKE_DEV
```

### Permission Denied Errors

**Problem:** Access denied when accessing AWS resources

```bash
# Verify your current identity
aws sts get-caller-identity

# Check if you're using the correct profile
echo $AWS_PROFILE

# Switch to the correct profile
export AWS_PROFILE=CKE_DEV
```

### Virtual Environment Issues

**Problem:** Module not found errors

```bash
# Ensure venv is activated
source $PWD/.venv/bin/activate

# Reinstall dependencies
make setup/python

# Or manually
pip install -r requirements.txt
```

**Problem:** Python version mismatch

```bash
# Check Python version (should be {{cookiecutter.__project_slug}}+)
python --version

# Recreate venv with correct Python version
rm -rf .venv
python{{cookiecutter.__project_slug}} -m venv .venv
source .venv/bin/activate
make setup/python
```

### Secrets Manager Issues

**Problem:** Unable to retrieve secrets

```bash
# Verify secret exists
aws secretsmanager list-secrets --region us-east-2

# Test secret retrieval
aws secretsmanager get-secret-value \
  --secret-id dev/{{ cookiecutter.project_name }} \
  --region us-east-2
```

**Problem:** Invalid secret format

> [!TIP]
> Ensure your secret is stored as a JSON string with the correct key format: `dev.source.SOURCE_KEY`

### Common Development Issues

**Problem:** Pre-commit hooks failing

```bash
# Run formatting manually
make format/code

# Update pre-commit hooks
pre-commit autoupdate
pre-commit run --all-files
```

**Problem:** Lambda handler not executing locally

```bash
# Check .env file exists and has correct values
cat .env

# Verify event JSON structure
cat scripts/json/event.json | python -m json.tool

# Use make command instead
make run/lambda
```

**Problem:** Want to see all available commands

```bash
# Display help with all available make targets
make help
```

**Problem:** Need to clean up project files

```bash
# Remove all generated files and caches
make clean
```

### Getting Help

If you continue to experience issues:

1. Check the [Integration-Centralized-Deployments](https://github.com/CKERestaurants/Integration-Centralized-Deployments) repository
2. Review the [AWS Integrations Pipeline Documentation](https://ckecorp.atlassian.net/wiki/spaces/IICS/)
3. Contact the integrations team for support


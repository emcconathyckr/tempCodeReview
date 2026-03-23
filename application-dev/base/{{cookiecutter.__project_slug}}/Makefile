.PHONY: help deploy/secrets format/code lint setup/python test clean run/lambda validate/secrets
.DEFAULT_GOAL := help

# VARS ################################
PYTHON := python3
PIP := pip3
SRC_DIR := src
SCRIPTS_DIR := scripts
TESTS_DIR := tests

ENV_UPPER = $(shell echo '$(EnvName)' | tr '[:lower:]' '[:upper:]')
ACCOUNT_ID = $(shell aws secretsmanager get-secret-value --output text --secret-id "CKE/integrations/pipeline/shared/config" --query SecretString 2>/dev/null | jq -r '.dev.cicd.$(ENV_UPPER)_ID')
ACCESS_VARS = @$(shell aws sts assume-role --role-arn arn:aws:iam::$(ACCOUNT_ID):role/cross-account-role-serverless-deployment --role-session-name makefile-session 2>/dev/null | jq -r '.Credentials | "AWS_ACCESS_KEY_ID=\(.AccessKeyId) AWS_SECRET_ACCESS_KEY=\(.SecretAccessKey) AWS_SESSION_TOKEN=\(.SessionToken)"')

# HELP ################################
help: ## Show this help message
	@echo "Usage: make [target]"
	@echo ""
	@echo "Available targets:"
	@grep -E '^[a-zA-Z_/-]+:.*?## .*$$' $(MAKEFILE_LIST) | sort | awk 'BEGIN {FS = ":.*?## "}; {printf "  \033[36m%-30s\033[0m %s\n", $$1, $$2}'

# SETUP ################################
setup/python: ## Install Python dependencies and compile requirements
	@echo "Installing development dependencies..."
	$(PIP) install -r requirements-dev.txt
	@echo "Compiling requirements..."
	pip-compile --quiet
	@echo "Installing production dependencies..."
	$(PIP) install -r requirements.txt
	@echo "Setup complete!"

setup/pre-commit: ## Install pre-commit hooks
	@echo "Installing pre-commit hooks..."
	pre-commit install
	@echo "Pre-commit hooks installed!"

# CODE QUALITY ################################
format/code: ## Format code with isort and black
	@echo "Formatting code with isort..."
	isort --profile black $(SRC_DIR) $(SCRIPTS_DIR)
	@echo "Formatting code with black..."
	black $(SRC_DIR) $(SCRIPTS_DIR)
	@echo "Code formatting complete!"

lint: ## Lint code with flake8 and pylint
	@echo "Linting with flake8..."
	flake8 $(SRC_DIR) $(SCRIPTS_DIR) --max-line-length=120 --extend-ignore=E203,W503 || true
	@echo "Linting with pylint..."
	pylint $(SRC_DIR) --disable=C0111,C0103 || true
	@echo "Linting complete!"

type-check: ## Type check with mypy
	@echo "Type checking with mypy..."
	mypy $(SRC_DIR) --ignore-missing-imports || true
	@echo "Type checking complete!"

check: format/code lint type-check ## Run all code quality checks

# TESTING ################################
test: ## Run tests with pytest
	@echo "Running tests..."
	pytest $(TESTS_DIR) -v --cov=$(SRC_DIR) --cov-report=term-missing

test/unit: ## Run unit tests only
	@echo "Running unit tests..."
	pytest $(TESTS_DIR)/unit -v

test/integration: ## Run integration tests only
	@echo "Running integration tests..."
	pytest $(TESTS_DIR)/integration -v

# RUN ################################
run/lambda: ## Run lambda handler locally with test event
	@if [ ! -f scripts/json/event.json ]; then \
		echo "Error: scripts/json/event.json not found"; \
		exit 1; \
	fi
	@echo "Running lambda handler..."
	cd $(SRC_DIR) && $(PYTHON) lambda_handler.py ../scripts/json/event.json

# VALIDATION ################################
validate/secrets: ## Validate secrets JSON files
	@echo "Validating secrets files..."
	@for env in dev test prod; do \
		if [ -f $${env}uniqueconfig.json ]; then \
			echo "Validating $${env}uniqueconfig.json..."; \
			jq empty $${env}uniqueconfig.json || exit 1; \
		fi; \
		if [ -f $${env}sharedconfig.json ]; then \
			echo "Validating $${env}sharedconfig.json..."; \
			jq empty $${env}sharedconfig.json || exit 1; \
		fi; \
	done
	@echo "All secrets files are valid JSON!"

validate/aws: ## Validate AWS credentials and access
	@echo "Validating AWS credentials..."
	@aws sts get-caller-identity > /dev/null && echo "AWS credentials valid!" || (echo "AWS credentials invalid!"; exit 1)

# CLEANUP ################################
clean: ## Clean up generated files and caches
	@echo "Cleaning up..."
	find . -type d -name "__pycache__" -exec rm -rf {} + 2>/dev/null || true
	find . -type f -name "*.pyc" -delete 2>/dev/null || true
	find . -type f -name "*.pyo" -delete 2>/dev/null || true
	find . -type d -name "*.egg-info" -exec rm -rf {} + 2>/dev/null || true
	find . -type d -name ".pytest_cache" -exec rm -rf {} + 2>/dev/null || true
	find . -type d -name ".mypy_cache" -exec rm -rf {} + 2>/dev/null || true
	find . -type f -name ".coverage" -delete 2>/dev/null || true
	@echo "Cleanup complete!"

# SECRETS DEPLOYMENT ################################
# Internal logic for deploying secrets. DO NOT call this directly.
_deploy/secrets/create:
	@if [ ! -f $(EnvName)uniqueconfig.json ]; then \
		echo "Error: $(EnvName)uniqueconfig.json not found"; \
		exit 1; \
	fi
	@echo "Validating JSON..."
	@jq empty $(EnvName)uniqueconfig.json
	@echo "Creating secret for $(EnvName)..."
	$(ACCESS_VARS) aws secretsmanager create-secret \
	--name "CKE/integrations/pipeline/unique/{{ cookiecutter.__project_slug }}/config" \
	--description "Unique Project Pipeline Configs" \
	--secret-string file://$(EnvName)uniqueconfig.json \
	--tags '[{"Key":"ResourceType","Value":"Parameter Store"},{"Key":"Project", "Value":"{{ cookiecutter.__project_slug }}"},{"Key":"Owner", "Value":"Corporate Applications"},{"Key":"ProjectExpiration", "Value":"12/31/9999"},{"Key":"CostCenter", "Value":"Corporate Applications"},{"Key":"Environment", "Value":"$(EnvName)"},{"Key":"SupportPartner", "Value":"Integrations Team"},{"Key":"Function", "Value":"Security"},{"Key":"Team", "Value":"Integrations"},{"Key":"CreatedBy", "Value":"{{ cookiecutter.project_author }}"}]'
	@echo "Secret created successfully!"

_deploy/secrets/update:
	@if [ ! -f $(EnvName)uniqueconfig.json ]; then \
		echo "Error: $(EnvName)uniqueconfig.json not found"; \
		exit 1; \
	fi
	@echo "Validating JSON..."
	@jq empty $(EnvName)uniqueconfig.json
	@echo "Updating secret for $(EnvName)..."
	$(ACCESS_VARS) aws secretsmanager update-secret \
	--secret-id "CKE/integrations/pipeline/unique/{{ cookiecutter.__project_slug }}/config" \
	--secret-string file://$(EnvName)uniqueconfig.json
	@echo "Secret updated successfully!"

_deploy/secrets/shared/create:
	@if [ ! -f $(EnvName)sharedconfig.json ]; then \
		echo "Error: $(EnvName)sharedconfig.json not found"; \
		exit 1; \
	fi
	@echo "Validating JSON..."
	@jq empty $(EnvName)sharedconfig.json
	@echo "Creating shared secret for $(EnvName)..."
	$(ACCESS_VARS) aws secretsmanager create-secret \
	--name "CKE/integrations/pipeline/shared/config" \
	--description "Shared Project Pipeline Configs" \
	--secret-string file://$(EnvName)sharedconfig.json \
	--tags '[{"Key":"ResourceType","Value":"Parameter Store"},{"Key":"Project", "Value":"SharedIntegrationsCred"},{"Key":"Owner", "Value":"Corporate Applications"},{"Key":"ProjectExpiration", "Value":"12/31/9999"},{"Key":"CostCenter", "Value":"Corporate Applications"},{"Key":"Environment", "Value":"$(EnvName)"},{"Key":"SupportPartner", "Value":"Integrations Team"},{"Key":"Function", "Value":"Security"},{"Key":"Team", "Value":"Integrations"},{"Key":"CreatedBy", "Value":"{{ cookiecutter.project_author }}"}]'
	@echo "Shared secret created successfully!"

_deploy/secrets/shared/update:
	@if [ ! -f $(EnvName)sharedconfig.json ]; then \
		echo "Error: $(EnvName)sharedconfig.json not found"; \
		exit 1; \
	fi
	@echo "Validating JSON..."
	@jq empty $(EnvName)sharedconfig.json
	@echo "Updating shared secret for $(EnvName)..."
	$(ACCESS_VARS) aws secretsmanager update-secret \
	--secret-id "CKE/integrations/pipeline/shared/config" \
	--secret-string file://$(EnvName)sharedconfig.json
	@echo "Shared secret updated successfully!"

# NOTE: Only use this if infra is not managing the resource
# DEV ENVIRONMENT ################################
deploy/secrets/dev/create: ## Create dev unique secrets
	$(MAKE) _deploy/secrets/create EnvName=dev

deploy/secrets/dev/update: ## Update dev unique secrets
	$(MAKE) _deploy/secrets/update EnvName=dev

# TEST ENVIRONMENT ################################
deploy/secrets/test/create: ## Create test unique secrets
	$(MAKE) _deploy/secrets/create EnvName=test

deploy/secrets/test/update: ## Update test unique secrets
	$(MAKE) _deploy/secrets/update EnvName=test

# PROD ENVIRONMENT ################################
deploy/secrets/prod/create: ## Create prod unique secrets
	$(MAKE) _deploy/secrets/create EnvName=prod

deploy/secrets/prod/update: ## Update prod unique secrets
	$(MAKE) _deploy/secrets/update EnvName=prod

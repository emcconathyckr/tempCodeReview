default: help

# VARS ################################

ENV_UPPER = $(shell echo '$(EnvName)' | tr '[:lower:]' '[:upper:]')
ACCOUNT_ID = $(shell aws secretsmanager get-secret-value --output text --secret-id "CKE/integrations/pipeline/shared/config" --query SecretString | jq -r '.dev.cicd.$(ENV_UPPER)_ID')
ACCESS_VARS = @$(shell aws sts assume-role --role-arn arn:aws:iam::$(ACCOUNT_ID):role/cross-account-role-serverless-deployment --role-session-name test | jq -r '.Credentials | "AWS_ACCESS_KEY_ID=\(.AccessKeyId) AWS_SECRET_ACCESS_KEY=\(.SecretAccessKey) AWS_SESSION_TOKEN=\(.SessionToken)"')

.PHONY : help deploy deploy/only/code deploy/secrets format/code setup/python setup/serverless 
# HELP ################################
help:
	@echo "help                         Show this help"
	@echo "deploy                       Deploy entire infra stack and code to DEV environment"
	@echo "deploy/cicd                  Deploy cicd infra stack and code to DEV environment"
	@echo "deploy/only/code             Deploy only lambda code changes to DEV environment"
	@echo "deploy/secrets/ENV/create    Deploy secrets config to AWS Secrets manager"
	@echo "deploy/secrets/ENV/update    Deploy updated secrets config to AWS Secrets manager"
	@echo "format/code                  Use isort and black to auto-format python code in src and script dirs"
	@echo "setup/python                 Setup python code requirements"
	@echo "setup/serverless             Setup serverless plugin requirements"


# MAIN ################################
setup/python:
	pip install -r requirements-dev.txt && pip-compile
	pip install -r requirements.txt


setup/serverless:
	serverless plugin install -n serverless-better-credentials
	serverless plugin install -n serverless-plugin-resource-tagging
	serverless plugin install -n serverless-plugin-utils
	serverless plugin install -n serverless-python-requirements
	serverless plugin install -n serverless-stack-output
	export AWS_SDK_LOAD_CONFIG=1


# This is a manual deploy to DEV env
deploy:
	serverless package --stage dev --package artifacts/dev/{{ cookiecutter.__project_slug }} && SLS_DEBUG=1 serverless deploy --stage dev --region us-east-2 --package artifacts/dev/{{ cookiecutter.__project_slug }} --verbose


deploy/only/code:
	serverless deploy function --function extractData --stage dev --region us-east-2


# This deploys all of our AWS CodePipeline and CodeBuilds to the DEV env
deploy/cicd:
	cd infra/cicd && serverless package --stage dev --package artifacts/dev/{{ cookiecutter.__project_slug }}cicd && serverless deploy --stage dev --region us-east-2 --package artifacts/dev/{{ cookiecutter.__project_slug }}cicd


# Internal logic for deploying secrets. DO NOT call this directly. See below for details of individual envs.
_deploy/secrets/create:
	$(ACCESS_VARS) aws secretsmanager create-secret \
	--name "CKE/integrations/pipeline/unique/{{ cookiecutter.__project_slug }}/config" \
	--description "Unique Project Pipeline Configs" \
	--secret-string file://$(EnvName)uniqueconfig.json \
	--tags '[{"Key":"ResourceType","Value":"Parameter Store"},{"Key":"Project", "Value":"{{ cookiecutter.__project_slug }}"},{"Key":"Owner", "Value":"Corporate Applications"},{"Key":"ProjectExpiration", "Value":"12/31/9999"},{"Key":"CostCenter", "Value":"Corporate Applications"},{"Key":"Environment", "Value":"$(EnvName)"},{"Key":"SupportPartner", "Value":"Integrations Team"},{"Key":"Function", "Value":"Security"},{"Key":"Team", "Value":"Integrations"},{"Key":"CreatedBy", "Value":"{{ cookiecutter.project_author }}"}]'


_deploy/secrets/update:
	$(ACCESS_VARS) aws secretsmanager update-secret \
	--secret-id "CKE/integrations/pipeline/unique/{{ cookiecutter.__project_slug }}/config" \
	--secret-string file://$(EnvName)uniqueconfig.json


_deploy/secrets/shared/create:
	$(ACCESS_VARS) aws secretsmanager create-secret \
	--name "CKE/integrations/pipeline/shared/config" \
	--description "Shared Project Pipeline Configs" \
	--secret-string file://$(EnvName)sharedconfig.json \
	--tags '[{"Key":"ResourceType","Value":"Parameter Store"},{"Key":"Project", "Value":"SharedIntegrationsCred"},{"Key":"Owner", "Value":"Corporate Applications"},{"Key":"ProjectExpiration", "Value":"12/31/9999"},{"Key":"CostCenter", "Value":"Corporate Applications"},{"Key":"Environment", "Value":"$(EnvName)"},{"Key":"SupportPartner", "Value":"Integrations Team"},{"Key":"Function", "Value":"Security"},{"Key":"Team", "Value":"Integrations"},{"Key":"CreatedBy", "Value":"{{ cookiecutter.project_author }}"}]'


_deploy/secrets/shared/update:
	$(ACCESS_VARS) aws secretsmanager update-secret \
	--secret-id "CKE/integrations/pipeline/shared/config" \
	--secret-string file://$(EnvName)sharedconfig.json

# This is a secrets deploy to the env
# DEV ENV
# touch devuniqueconfig.json
# touch devsharedconfig.json
deploy/secrets/dev/create:
	$(MAKE) _deploy/secrets/create EnvName=dev

deploy/secrets/dev/update:
	$(MAKE) _deploy/secrets/update EnvName=dev

deploy/secrets/shared/dev/create:
	$(MAKE) _deploy/secrets/shared/create EnvName=dev

deploy/secrets/shared/dev/update:
	$(MAKE) _deploy/secrets/shared/update EnvName=dev


# TEST ENV
# touch testuniqueconfig.json
# touch testsharedconfig.json
deploy/secrets/test/create:
	$(MAKE) _deploy/secrets/create EnvName=test

deploy/secrets/test/update:
	$(MAKE) _deploy/secrets/update EnvName=test

deploy/secrets/shared/test/create:
	$(MAKE) _deploy/secrets/shared/create EnvName=test

deploy/secrets/shared/test/update:
	$(MAKE) _deploy/secrets/shared/update EnvName=test


# PROD ENV
# touch produniqueconfig.json
# touch prodsharedconfig.json
deploy/secrets/prod/create:
	$(MAKE) _deploy/secrets/create EnvName=prod

deploy/secrets/prod/update:
	$(MAKE) _deploy/secrets/update EnvName=prod

deploy/secrets/shared/prod/create:
	$(MAKE) _deploy/secrets/shared/create EnvName=prod

deploy/secrets/shared/prod/update:
	$(MAKE) _deploy/secrets/shared/update EnvName=prod


# Format and lint code
format/code:
	isort src/*.py && black src/*.py
	isort scripts/*.py && black scripts/*.py


# Run extract handler using local code
run/python/extract_handler:
	cd src/ && python extract_handler.py tests/data/extract_input_event.json

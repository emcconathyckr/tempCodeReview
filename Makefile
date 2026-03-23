.PHONY: help base future deprecated pipeline pipeline-ecs pipeline-kinesis pipeline-lambda-firehose pipeline-lambda-s3 pipeline-stepfunction pipeline-stepfunction-fargate

# Deprecated Serverless pipelines can still be accessed
help:
	@echo "Available templates:"
	@echo "  make base                          - Base App (baseline Python tooling)"
	@echo "  make future                        - Future App (modern Python testing & standards)"
	@echo ""
	@echo "Deprecated Serverless Pipelines:"
	@echo "  make pipeline                      - Pipeline (base)"
	@echo "  make pipeline-ecs                  - Pipeline ECS Fargate"
	@echo "  make pipeline-kinesis              - Pipeline Kinesis Firehose"
	@echo "  make pipeline-lambda-firehose      - Pipeline Lambda Firehose"
	@echo "  make pipeline-lambda-s3            - Pipeline Lambda S3"
	@echo "  make pipeline-stepfunction         - Pipeline Lambda StepFunction"
	@echo "  make pipeline-stepfunction-fargate - Pipeline Lambda StepFunction Fargate"

base:
	cookiecutter application-dev/base/

future:
	cookiecutter application-dev/future/

pipeline:
	cookiecutter serverless-app/pipeline/

pipeline-ecs:
	cookiecutter serverless-app/pipeline-ecs-fargate/

pipeline-kinesis:
	cookiecutter serverless-app/pipeline-kinesis-firehose/

pipeline-lambda-firehose:
	cookiecutter serverless-app/pipeline-lambda-firehose/

pipeline-lambda-s3:
	cookiecutter serverless-app/pipeline-lambda-s3/

pipeline-stepfunction:
	cookiecutter serverless-app/pipeline-lambda-stepfunction/

pipeline-stepfunction-fargate:
	cookiecutter serverless-app/pipeline-lambda-stepfunction-fargate/

deprecated: help

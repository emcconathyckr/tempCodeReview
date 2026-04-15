.PHONY: help init plan apply destroy fmt validate lint docs clean create-project update-project

PROJECT ?=
ENV ?= dev
GH_REPO ?=
PROJECT_NAME ?=

help: ## Show this help message
	@echo "Usage: make [target] PROJECT=<project> ENV=<environment>"
	@echo ""
	@echo "Targets:"
	@grep -E '^[a-zA-Z_-]+:.*?## .*$$' $(MAKEFILE_LIST) | sort | awk 'BEGIN {FS = ":.*?## "}; {printf "\033[36m%-20s\033[0m %s\n", $$1, $$2}'

init: ## Initialize Terraform for a project
	@if [ -z "$(PROJECT)" ]; then echo "PROJECT is required"; exit 1; fi
	cd projects/$(PROJECT) && terraform init -backend-config=config/$(ENV).config

plan: ## Run Terraform plan for a project
	@if [ -z "$(PROJECT)" ]; then echo "PROJECT is required"; exit 1; fi
	cd projects/$(PROJECT) && terraform plan -var-file=environments/$(ENV)/$(ENV).tfvars

apply: ## Apply Terraform changes for a project
	@if [ -z "$(PROJECT)" ]; then echo "PROJECT is required"; exit 1; fi
	cd projects/$(PROJECT) && terraform apply -var-file=environments/$(ENV)/$(ENV).tfvars

destroy: ## Destroy Terraform resources for a project
	@if [ -z "$(PROJECT)" ]; then echo "PROJECT is required"; exit 1; fi
	cd projects/$(PROJECT) && terraform destroy -var-file=environments/$(ENV)/$(ENV).tfvars

fmt: ## Format Terraform files
	terraform fmt -recursive

validate: ## Validate Terraform configuration
	@for dir in projects/*/; do \
		echo "Validating $$dir..."; \
		cd $$dir && terraform validate && cd ../..; \
	done

lint: ## Run TFLint on all projects
	@for dir in projects/*/; do \
		echo "Linting $$dir..."; \
		cd $$dir && tflint --init && tflint && cd ../..; \
	done

docs: ## Generate documentation for all modules
	@for dir in modules/*/; do \
		echo "Generating docs for $$dir..."; \
		terraform-docs markdown table --output-file README.md --output-mode inject $$dir; \
	done

clean: ## Clean up temporary files
	find . -type d -name ".terraform" -exec rm -rf {} + 2>/dev/null || true
	find . -type f -name "*.tfstate.backup" -delete 2>/dev/null || true
	find . -type f -name ".terraform.lock.hcl" -delete 2>/dev/null || true

state-list: ## List resources in state for a project
	@if [ -z "$(PROJECT)" ]; then echo "PROJECT is required"; exit 1; fi
	cd projects/$(PROJECT) && terraform state list

state-show: ## Show a resource in state
	@if [ -z "$(PROJECT)" ]; then echo "PROJECT is required"; exit 1; fi
	@if [ -z "$(RESOURCE)" ]; then echo "RESOURCE is required"; exit 1; fi
	cd projects/$(PROJECT) && terraform state show $(RESOURCE)

import: ## Import a resource into state
	@if [ -z "$(PROJECT)" ]; then echo "PROJECT is required"; exit 1; fi
	@if [ -z "$(RESOURCE)" ]; then echo "RESOURCE is required"; exit 1; fi
	@if [ -z "$(ID)" ]; then echo "ID is required"; exit 1; fi
	cd projects/$(PROJECT) && terraform import $(RESOURCE) $(ID)

create-project: ## Create a new project from template (GH_REPO=<folder> PROJECT_NAME=<name>)
	@if [ -z "$(GH_REPO)" ]; then echo "GH_REPO is required (e.g., AWS-MyProject)"; exit 1; fi
	@if [ -z "$(PROJECT_NAME)" ]; then echo "PROJECT_NAME is required (e.g., myproject)"; exit 1; fi
	./scripts/create_project.sh $(GH_REPO) $(PROJECT_NAME)

update-project: ## Clean, format, and validate project for GitHub (PROJECT=<folder>)
	@if [ -z "$(PROJECT)" ]; then echo "PROJECT is required"; exit 1; fi
	@echo "Formatting $(PROJECT)..."
	cd projects/$(PROJECT) && terraform fmt -recursive
	@echo "Validating $(PROJECT)..."
	cd projects/$(PROJECT) && terraform init -backend=false 2>/dev/null || true
	cd projects/$(PROJECT) && terraform validate
	@echo "Cleaning temporary files..."
	find projects/$(PROJECT) -type d -name ".terraform" -exec rm -rf {} + 2>/dev/null || true
	find projects/$(PROJECT) -type f -name "*.tfstate.backup" -delete 2>/dev/null || true
	find projects/$(PROJECT) -type f -name ".terraform.lock.hcl" -delete 2>/dev/null || true
	@echo ""
	@echo "Project $(PROJECT) is ready to push to GitHub!"

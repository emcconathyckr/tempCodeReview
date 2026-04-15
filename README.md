# Integration-Centralized-Deployments

Centralized Deployments - Terraform Migration Guide  
A centralized Terraform deployment framework for managing AWS integration projects.

## Table of Contents

- [Overview](#overview)
  - [Current Projects](#current-projects)
- [Architecture](#architecture)
- [Getting Started](#getting-started)
- [Project Structure](#project-structure)
- [Usage](#usage)
  - [Creating a New Project](#creating-a-new-project)
  - [Working with Existing Projects](#working-with-existing-projects)
- [Available Modules](#available-modules)
- [Variable Management](#variable-management)
- [Deployment](#deployment)
- [Best Practices](#best-practices)
- [Contributing](#contributing)
- [Troubleshooting](#troubleshooting)

---

## Overview

This repository consolidates AWS infrastructure management for the Integrations team. Instead of managing infrastructure through CloudFormation or Serverless Framework in individual repositories, all Terraform code lives here, providing a single source of truth. This approach provides:

- **Reusable modules** across multiple projects
- **Consistent naming and tagging** standards
- **Centralized state management** with S3 backend
- **Environment isolation** (dev, test, prod)

### Current Projects

| Project                      | Purpose                     | Project Name (Key)       | AWS Resources                                          |
| ---------------------------- | --------------------------- | ------------------------ | ------------------------------------------------------ |
| AWS-Punchh                   | Loyalty program integration | awspunchh                | Lambda, API Gateway, EventBridge, Firehose → Snowflake |
| AWS-Emplifi                  | Social media analytics      | emplifi                  | ECS Fargate, EventBridge                               |
| aws-transunion-customer-data | Customer data integration   | transunion-customer-data | Lambda, API Gateway, Firehose                          |
| shared-resources             | Shared infrastructure       | shared                   | API Gateway, DynamoDB, ECS Cluster, EventBridge        |
| terraform-infrastructure     | Base infrastructure         | terraform-infrastructure | Core AWS resources                                     |

---

## Architecture

### High-Level Flowchart

```
┌───────────────────────────────────────────────────────────────────┐
│                        Shared Resources                           │
│  ┌──────────────┐      ┌──────────────┐     ┌────────────────┐    │
│  │ API Gateway  │      │  EventBridge │     │  DynamoDB      │    │
│  │ (JAMS API)   │  →   │ (Event Bus)  │     │ (Job Status)   │    │
│  └──────────────┘      └──────┬───────┘     └────────────────┘    │
│                               │                                   │
│                               ▼                                   │
│   ┌───────────────────────────────────────────────────────────┐   │
│   │                    ECS Job Runner                         │   │
│   │                   (Fargate Cluster)                       │   │
│   └────┬─────────────────┬─────────────────┬───────────────┬──┘   │
└────────┼─────────────────┼─────────────────┼───────────────┼──────┘
         ▼                 ▼                 ▼               ▼
┌───────────┐    ┌─────────────┐    ┌─────────────┐    ┌────────────┐
│  Punchh   │    │   Emplifi   │    │  TransUnion │    │ <Project>  |
│  Lambda   │    │  ECS Task   │    │   Lambda    │    | ECS/Lambda |
└────┬──────┘    └─────────────┘    └─────────────┘    └─────┬──────┘
     │                                                       │
     ▼                                                       ▼
┌─────────────┐                                      ┌──────────────┐
│   Firehose  │                                      │   Firehose   │
│ → Snowflake │                                      │ → Snowflake  │
└─────────────┘                                      └──────────────┘
```

### Event-Driven Architecture

1. **API Gateway** receives requests to `/jams/run/{project_name}`
2. **EventBridge** routes events to the appropriate project target
3. **Targets** (Lambda, ECS) aws service used to process the code
4. **DynamoDB** tracks job completion status, used mainly by the JAMS scheduler
5. **Firehose** streams data to Snowflake `DB.STREAM.RAW_PROJECT or DB.STAGE.RAW_PROJECT` Raw Tables

---

## Getting Started

### Prerequisites

- **Terraform**: Install via apt-get package manager
- **AWS CLI**: Configured with appropriate credentials
- **git**: Access to CKERestaurants GitHub org, ssh setup
- **jq**: For running and verifying import scripts

### Installation (WSL2 / Ubuntu)

```bash
# Update packages
sudo apt-get update

# Install Terraform
sudo apt-get install -y terraform

# Verify installation
terraform -v

# Add HashiCorp repository (for latest version of terraform if needed)
sudo apt-get install gnupg software-properties-common
wget -O- https://apt.releases.hashicorp.com/gpg | sudo gpg --dearmor -o /usr/share/keyrings/hashicorp-archive-keyring.gpg
echo "deb [signed-by=/usr/share/keyrings/hashicorp-archive-keyring.gpg] https://apt.releases.hashicorp.com $(lsb_release -cs) main" | sudo tee /etc/apt/sources.list.d/hashicorp.list
sudo apt update
sudo apt install terraform
```

### Clone the Repository

```bash
# For local development and adding a new project
git clone git@github.com:CKERestaurants/Integration-Centralized-Deployments.git
cd Integration-Centralized-Deployments
```

---

## Project Structure

```
Integration-Centralized-Deployments/
├── .github/
│   └── workflows/
│       └── terraform-deploy.yml    # CI/CD workflow
├── modules/                        ## Reusable Terraform modules
│   ├── apigateway/                 # REST API Gateway
│   ├── common/                     # Centralized variables and standard tags
│   ├── dynamodb/                   # DynamoDB tables
│   ├── ecs/                        # ECS Fargate clusters
│   ├── eventbridge/                # EventBridge buses and rules
│   ├── firehose/                   # Kinesis Firehose → Snowflake
│   ├── iam/                        # IAM roles & policies
│   ├── lambda/                     # Lambda functions
│   ├── naming/                     # Consistent resource name generation
│   └── secretsmanager/             # Secrets Manager data sources
├── projects/                       ## Individual project deployments
│   ├── AWS-Projectname/
│   │   ├── main.tf                 # Primary resource definitions
│   │   ├── variables.tf            # Variable declarations
│   │   ├── outputs.tf              # Output values to reuse created resources
│   │   ├── backend.tf              # Defaulted S3 backend configuration
│   │   ├── config/                 # Backend config files per environment
│   │   │   ├── dev.config
│   │   │   ├── test.config
│   │   │   └── prod.config
│   │   ├── environments/           # Environment-specific tfvars
│   │   │   ├── dev/dev.tfvars
│   │   │   ├── test/test.tfvars
│   │   │   └── prod/prod.tfvars
│   │   └── scripts/                # Import scripts for this project
│   └── shared-resources/           # Shared infrastructure
├── scripts/                        ## Global utility scripts
│   ├── create_project.sh           # New project creation script
│   ├── migrate_project.sh          # Legacy project scaffolding script
│   ├── run_imports.sh              # Resource import script from sls resources
│   └── import_ids.json             # Import ID template for run imports
└── README.md                       # This current README.md file
```

---

## Usage

### Creating a New Project

#### Option 1: Using create-project (Recommended way to build)

```bash
make create-project GH_REPO=AWS-MyProject PROJECT_NAME="my new project"
```

**Interactive prompts:**
1. Select resource type:
   - Lambda (serverless function)
   - ECS Task (Fargate container)
2. Include Firehose for Snowflake streaming? (y/n)

**The script automatically creates:**
- Project folder structure using new naming pattern
- `main.tf`, `variables.tf`, `outputs.tf`, `backend.tf`
- Common module integration
- EventBridge integration with shared Event Routing Bus
- Backend config files for each environment
- Environment-specific `tfvars` files

#### Option 2: Using migrate_project.sh (Legacy)

```bash
cd scripts
./migrate_project.sh
```

**The script will prompt you for:**
- Project name (e.g., `aws-myproject`)
- Resources to include (e.g., `lambda apigateway dynamodb eventbridge firehose`)

**The script automatically creates:**
- Project folder structure
- `main.tf`, `variables.tf`, `outputs.tf`, `backend.tf`
- Module blocks for selected resources
- Backend config files for each environment
- Environment-specific `tfvars` files with placeholders
- Import helper scripts

### After Creating a Project

1. **Configure variables**:
   ```bash
   cd projects/AWS-MyProject
   # Edit environments/dev/dev.tfvars with your values
   ```

2. **Initialize and validate**:
   ```bash
   make init PROJECT=AWS-MyProject ENV=dev
   make plan PROJECT=AWS-MyProject ENV=dev
   ```

3. **Deploy via GitHub Actions**:
   - Push your branch to GitHub
   - Go to **Actions** → **Terraform-Deploy**
   - Click **Run workflow**
   - Select branch, project, environment, and action

### Working with Existing Projects

#### Initialize a Project

```bash
cd projects/AWS-Punchh

# Initialize with environment backend
make init PROJECT=AWS-Punchh ENV=dev
```

#### View Current State

```bash
# List all resources
make state-list PROJECT=AWS-Punchh

# Show specific resource
make state-show PROJECT=AWS-Punchh RESOURCE=module.lambda.aws_lambda_function.lambda
```

#### Make Changes

```bash
# Edit main.tf or variables.tf
vim projects/AWS-Punchh/main.tf

# Preview changes
make plan PROJECT=AWS-Punchh ENV=dev

# Apply changes (preferably via GitHub Actions)
make apply PROJECT=AWS-Punchh ENV=dev
```

#### Prepare for GitHub

```bash
# Clean, format, and validate
make update-project PROJECT=AWS-Punchh
```

This will:
- Format all Terraform files
- Validate configuration
- Clean temporary files
- Confirm project is ready to push

---


## Available Modules

### 1. Lambda (`modules/lambda/`)

Deploy Lambda functions with automatic source code cloning and dependency management.

**Features:**
- ZIP-based or container-based deployments
- Automatic GitHub repo cloning
- Python requirements layer building
- Environment variable configuration

**Usage:**
```hcl
module "lambda" {
  source = "../../modules/lambda"

  function_name             = "my-function"
  handler                   = "src.handler.lambda_handler"
  runtime                   = "python3.11"
  lambda_source_repo        = "my-repo"
  lambda_source_code_branch = "main"
  lambda_source_code_path   = "src/lambda"
  role_arn                  = var.lambda_role_arn
  environment_variables = {
    LOGLEVEL = "INFO"
  }
}
```

### 2. API Gateway (`modules/apigateway/`)

Create REST APIs for JAMS job triggering and status checking.

**Features:**
- Default routes: `/jams/run/{project}` and `/jams/status/{project}/{job_id}`
- EventBridge integration for async processing
- API keys and usage plans
- Custom domain support
- Lambda authorizer support

**Usage:**
```hcl
module "apigateway" {
  source = "../../modules/apigateway"

  project_name                 = var.project_name
  enable_default_methods       = true
  include_usage_plan_api_key   = true
  stage_name                   = var.environment
}
```

### 3. DynamoDB (`modules/dynamodb/`)

Create tables for job status tracking.

**Features:**
- Provisioned throughput
- TTL support
- Consistent tagging

**Usage:**
```hcl
module "dynamodb" {
  source = "../../modules/dynamodb"

  table_name     = "my-job-status"
  hash_key       = "jobId"
  read_capacity  = 5
  write_capacity = 5
}
```

### 4. EventBridge (`modules/eventbridge/`)

Set up event buses and rules for event-driven workflows.

**Features:**
- Custom event buses
- Event pattern matching
- Target configuration (Firehose, ECS, Lambda)

**Usage:**
```hcl
module "eventbridge" {
  source = "../../modules/eventbridge"

  event_bus_name       = "my-event-bus"
  event_bus_rule_name  = "my-rule"
  event_rule_source    = "api.my-source"
  delivery_stream_arn  = module.firehose.delivery_stream_arn
  firehose_role_arn    = module.iam.role_arn
}
```

### 5. Firehose (`modules/firehose/`)

Stream data to Snowflake with S3 backup.

**Features:**
- Snowflake destination with buffering
- S3 backup for failed records
- CloudWatch logging
- Configurable data loading options

**Usage:**
```hcl
module "firehose" {
  source = "../../modules/firehose"

  delivery_stream_name     = "my-stream"
  snowflake_account_url    = var.snowflake_url
  snowflake_database       = var.snowflake_db
  snowflake_table          = var.snowflake_table
  role_arn                 = var.firehose_role_arn
  firehose_s3_bucket       = "my-firehose-bucket"
}
```

### 6. IAM (`modules/iam/`)

Create IAM roles with inline policies.

**Features:**
- Configurable trust relationships
- Inline policy generation
- Service principal support

**Usage:**
```hcl
module "iam_role" {
  source = "../../modules/iam"

  role_name                  = "my-role"
  assume_role_principal_type = "Service"
  assume_role_principals     = ["lambda.amazonaws.com"]
  policy_name                = "my-policy"
  policy_actions             = ["s3:GetObject"]
  policy_resources           = ["arn:aws:s3:::my-bucket/*"]
}
```

### 7. ECS (`modules/ecs/`)

Deploy ECS Fargate clusters for containerized jobs.

**Features:**
- FARGATE and FARGATE_SPOT capacity providers
- CloudWatch logging
- Security group creation
- Task definition management

**Usage:**
```hcl
module "ecs" {
  source = "../../modules/ecs"

  cluster_name    = "my-cluster"
  task_cpu        = 512
  task_memory     = 1024
  container_image = "my-ecr-image:latest"
  vpc_id          = var.vpc_id
  subnet_ids      = var.private_subnet_ids
}
```

### 8. Secrets Manager (`modules/secretsmanager/`)

Retrieve secrets from AWS Secrets Manager.

**Usage:**
```hcl
module "secrets" {
  source      = "../../modules/secretsmanager"
  secret_name = "CKE/integrations/pipeline/shared/flatconfig"
}

# Access secrets
module.secrets.secret_json["dev.snowflake.SNOWFLAKE_ACCOUNT_URL"]
```

---

## Variable Management

### Variable Hierarchy (Highest → Lowest Priority)

```
1. Environment tfvars     (projects/{project}/environments/{env}/{env}.tfvars)
         ↑
2. Project variables.tf   (projects/{project}/variables.tf)
         ↑
3. Module variables.tf    (modules/{module}/variables.tf)
```

### Environment-Specific Values

Always define environment-specific values in `tfvars` files:

```hcl
# environments/dev/dev.tfvars
environment = "dev"
region      = "us-east-2"
account_id  = AWS_ACCOUNT_ID_DEV

lambda_source_code_branch = "DEV"

tags = {
  Environment = "dev"
  Team        = "Integrations"
}
```

### Shared vs Unique Secrets

- **Shared secrets**: Common across all projects
  ```hcl
  secret_name = "CKE/integrations/pipeline/shared/flatconfig"
  ```
  Contains: Snowflake credentials, GitHub tokens, cross-account role names

- **Unique secrets**: Project-specific configuration
  ```hcl
  secret_name = "CKE/integrations/pipeline/unique/${var.project_name}/config"
  ```
  Contains: Project-specific Snowflake schema/table, custom config

### Accessing Secrets

```hcl
module "shared_secrets" {
  source      = "../../modules/secretsmanager"
  secret_name = "${var.company}/${var.team}/pipeline/shared/flatconfig"
}

# Use in other modules
snowflake_account_url = module.shared_secrets.secret_json["${var.environment}.snowflake.SNOWFLAKE_ACCOUNT_URL"]
```

---

## Deployment

### GitHub Actions Workflow

The repository includes a CI/CD workflow at `.github/workflows/terraform-deploy.yml`.

**To deploy:**

1. Push your changes to a branch
2. Navigate to **Actions** tab in GitHub
3. Select **Terraform-Deploy** workflow
4. Click **Run workflow**
5. Configure:
   - **Branch**: Your feature branch
   - **Project**: Select from dropdown
   - **Environment**: `dev`, `test`, or `prod`
   - **Action**: 
     - `plan` - Preview changes (safe)
     - `apply` - Execute changes (use carefully)
     - `destroy` - Remove resources (extreme caution)

### Manual Deployment (Local)

```bash
cd projects/aws-myproject

# Initialize
terraform init -backend-config="config/dev.config"

# Plan
terraform plan -var-file="./environments/dev/dev.tfvars"

# Apply
terraform apply -var-file="./environments/dev/dev.tfvars"
```

### State Management

- **Backend**: S3 bucket with DynamoDB locking
- **State files**: Stored per project per environment
  ```
  s3://devcke-integrations-terraform-state/{project}/dev/terraform.tfstate
  s3://testcke-integrations-terraform-state/{project}/test/terraform.tfstate
  s3://cke-integrations-terraform-state/{project}/prod/terraform.tfstate
  ```

---

## Best Practices

### Naming Conventions

Resources follow this pattern:
```
{company}-{team}-{project_name}-{resource_type}
```

**Examples:**
- `CKE-integrations-awspunchh-pipeline-jobstatus` (DynamoDB table)
- `CKE-integrations-awspunchh-streamloaddata` (Firehose stream)

### Tagging Standards

Apply consistent tags to all resources:

```hcl
tags = {
  Owner             = "Corporate Applications"
  ProjectExpiration = "12/31/9999"
  CostCenter        = "Corporate Applications"
  Environment       = "dev"
  SupportPartner    = "AWS"
  Function          = "Compute"
  Team              = "Integrations"
  CreatedBy         = "Integrations-Centralized-Deployments"
}
```

### Lambda Source Code

- **Keep source code in the AWS GitHub repository**, not here
- Terraform clones the code during deployment
- Include `requirements.txt` in the same folder as source code
- Specify repo name and branch per environment in `tfvars`

---

## Simplified Variable Management

Added helper modules to reduce boilerplate and enforce consistent naming conventions.

### Naming Module (`modules/naming/`)

Generates consistent resource names following the pattern `{company}-{team}-{project_name}-{suffix}`. Only project_name and suffix require changes.

**Usage:**
```hcl
module "naming" {
  source = "../../modules/naming"

  company      = "CKE"
  team         = "integrations"
  project_name = "awspunchh"
  environment  = "dev"
  suffix       = "jobstatus"
}

# Use generated names
module.naming.name                  # CKE-integrations-awspunchh-jobstatus
module.naming.dynamodb_table        # CKE-integrations-awspunchh-pipeline-jobstatus
module.naming.lambda_function       # CKE-integrations-awspunchh-jobstatus
module.naming.iam_role              # CKE-integrations-jobstatus
module.naming.api_gateway           # dev-CKE-awspunchh
```

### Common Module (`modules/common/`)

Centralizes shared variables and provides standard tags.

**Usage:**
```hcl
module "common" {
  source = "../../modules/common"

  company      = var.company
  team         = var.team
  project_name = var.project_name
  environment  = var.environment
  tags         = var.tags
}

# Access common outputs
module.common.project_service       # CKE-integrations-awspunchh
module.common.standard_tags         # { Environment = "dev", Team = "integrations", ... }
module.common.shared_secret_path    # CKE/integrations/pipeline/shared/flatconfig
module.common.unique_secret_path    # CKE/integrations/pipeline/unique/awspunchh/config
module.common.prefix                # CKE-integrations-awspunchh
module.common.company_team          # CKE-integrations
```

### Simplified Module Usage

Modules now support a simplified pattern using `name_suffix` and `common`:

**Simplified Common Configs:**
```hcl
module "common" {
  source      = "../../modules/common"
  company     = var.company
  team        = var.team
  project_name = var.project_name
  environment  = var.environment
  tags         = var.tags
}

module "dynamodb" {
  source      = "../../modules/dynamodb"
  name_suffix = "jobstatus"
  hash_key    = "jobId"
  common      = module.common
}

module "lambda" {
  source      = "../../modules/lambda"
  name_suffix = "lambda-authorizer"
  handler     = "src.lambda_authorizer.lambda_handler"
  runtime     = "python3.11"
  common      = module.common
  # Only project specific config needed now
}
```

#### Benefits

- **Consistent Naming**: All resources automatically follow `{company}-{team}-{project_name}-{type}` pattern
- **Single Source of Truth**: company/team/environment pattern defined once
- **Easier Project Onboarding**: Devs just need set `project_name`


### State File Safety

- **Never** manually edit state files
- **Never** commit state files to Git
- Use `terraform state` commands for state manipulation  

[!NOTE] Always use remote backend for team collaboration (Enabled by default via GitHub Actions)

### Testing Changes

1. **Always test in `dev` first**
2. Run `terraform plan` and review output carefully
3. Verify the plan shows only expected changes
4. Use GitHub Actions for deployments (not local `apply`)
5. Monitor CloudWatch logs after deployment

### Resource Lifecycle

Some resources have `prevent_destroy` enabled:
```hcl
lifecycle {
  prevent_destroy = true
}
```

This prevents accidental deletion of critical resources. To destroy these resources, you must first remove this block.

---

## Contributing

### Workflow

1. **Create a feature branch** from `main`:
   ```bash
   git checkout -b feature/IN-1234-my-feature-jira-ticket-title
   ```

2. **Make your changes** following the patterns in existing projects

3. **Test locally** (optional):
   ```bash
   cd projects/your-project
   terraform init -backend-config="config/dev.config"
   terraform plan -var-file="./environments/dev/dev.tfvars"
   ```

4. **Push and create PR**:
   ```bash
   git push origin feature/IN-1234-my-feature-jira-ticket-title
   ```

5. **Deploy via GitHub Actions** to validate in `dev` environment

6. **Request review** and merge after approval

### Adding a New Module

1. Create directory under `modules/`
2. Add `main.tf`, `variables.tf`, and optionally `outputs.tf`
3. Follow existing module patterns (see IAM module for reference)
4. Add documentation in module's `main.tf` header
5. Update this README with usage examples

### Modifying Existing Projects

1. Update `main.tf` with new resources or changes
2. Add any new variables to `variables.tf`
3. Update all environment `tfvars` files with values
4. Test with `terraform plan` before applying
5. Document significant changes in PR description

### Importing Existing Resources (Least often used)

For resources that already exist in AWS but aren't in Terraform:

1. Add the resource configuration to `main.tf`
2. Get the resource ID from AWS Console or CLI
3. Add the ID to `scripts/environments/{env}_import_ids.json`
4. Run `./scripts/run_imports.sh {env}`
5. Verify with `terraform plan` (should show no changes)

---

## Code Review Checklist

- [ ] Resource names follow naming conventions
- [ ] All resources have proper tags
- [ ] Variables have descriptions
- [ ] Sensitive values use Secrets Manager, not hardcoded
- [ ] Changes tested in `dev` environment
- [ ] `terraform plan` shows only expected changes
- [ ] No state file modifications
- [ ] Documentation updated if needed

---

## Troubleshooting

### Common Issues

**Error: "Backend configuration changed"**
```bash
terraform init -backend-config="config/dev.config" -reconfigure
```

**Error: "Resource already exists"**
```bash
# Import the existing resource
terraform import aws_resource.name resource-id
```

**Error: "State lock acquired"**
```bash
# Force unlock (use with caution)
terraform force-unlock LOCK_ID

# Also go look in the DynamoDB lock table and delete that lock
```

**Lambda deployment fails:**
- Verify GitHub token has repo access
- Check `lambda_source_code_path` points to correct directory
- Ensure `requirements.txt` exists in source path

### Getting Help

- Check existing project implementations (use `AWS-Punchh` as reference)
- Review module documentation in `modules/{module}/main.tf`
- Reach out to the Integrations team

---

## Quick Reference

### Common Commands

```bash
# Initialize project
terraform init -backend-config="config/dev.config"

# Preview changes
terraform plan -var-file="./environments/dev/dev.tfvars"

# Apply changes
terraform apply -var-file="./environments/dev/dev.tfvars"

# List state resources
terraform state list

# Import resource
terraform import aws_resource.name resource-id

# Show resource details
terraform state show aws_resource.name
```

### Environment Accounts

| Environment | Account ID       | Region    |
| ----------- | ---------------- | --------- |
| dev         | CKE-DATA-DEV-ID  | us-east-2 |
| test        | CKE-DATA-TEST-ID | us-east-2 |
| prod        | CKE-DATA-ID      | us-east-2 |

### Backend Buckets

| Environment | S3 Bucket                            |
| ----------- | ------------------------------------ |
| dev         | devcke-integrations-terraform-state  |
| test        | testcke-integrations-terraform-state |
| prod        | cke-integrations-terraform-state     |
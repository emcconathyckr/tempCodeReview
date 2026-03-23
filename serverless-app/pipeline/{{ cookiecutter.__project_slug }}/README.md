# {{ cookiecutter.project_name }}

## Overview

AWS process to get data from {{ cookiecutter.project_name }} source.

AWS orchestrated {{ cookiecutter.__project_pipeline }} process to get source data into Snowflake.  
*JAMs scheduler* is used to run the trigger script to kick-off the job via a POST run pathway to API Gateway.  
This script then begins polling the GET status pathway to get the job status every 30secs up to 90secs (by default).  

- Uses Lambda for the extract and Kinesis Firehouse to load into snowflake
  * Extract source data from source
  * Loaded into snowflake via load process

This project uses [serverless framework](https://www.serverless.com/framework/docs) to setup the AWS infrastructure.  
AWS Infra: API Gateway, Lambda, S3, DynamoDB, CloudWatch

## Setup

Suggestion to run in VScode powered WSL 2 environment for easier development.

- Install VScode and WSL Ubuntu and properly setup your dev environment
- Install `AWS CLI` if you have not prior:
```bash
  curl "https://awscli.amazonaws.com/awscli-exe-linux-x86_64.zip" -o "awscliv2.zip"
  unzip awscliv2.zip
  sudo ./aws/install
```

## Usage

First step is to get the proper AWS credentials from the console or setup them up locally. Use the [AWS SSO guide here](https://docs.aws.amazon.com/cli/latest/userguide/sso-configure-profile-token.html#sso-configure-profile-token-auto-sso).

#### Use Correct AWS credentials:
Login to your SSO via the browser and the use the following:
```bash
# Setup your AWS SSO account prior, and as an example
# To use the dev cross account profile you named CKE_DEV use the following:
# Or if you have access to CKE_DEV_ADMIN use that
export AWS_PROFILE=CKE_DEV
aws sso login --profile CKE_DEV

# To confirm you are using the right profile use:
aws sts get-caller-identity

# Alternatively you can use the temp creds from your AWS access portal
export AWS_ACCESS_KEY_ID=AWS_ACCESS_KEY_ID;
export AWS_SECRET_ACCESS_KEY=AWS_SECRET_ACCESS_KEY;
export AWS_SESSION_TOKEN=AWS_SESSION_TOKEN;
```

#### Install python requirements after activating VENV:
Activate venv, and install python reqs via:
```bash
# On an intital project creation, create the
# virtual enviroment for dependency management
python -m venv $PWD/.venv
```

Update your requirements.in file with the correct dependencies for your project
```bash
# Now activate that using:
source $PWD/.venv/bin/activate
make setup/python
# Note: Make sure to always activate the venv before coding
```

#### Pre-req install serverless and required plugins:
Serverless requires node package manager (npm) to install via nodejs. Only needed if not installed before.
```bash
sudo apt update
sudo apt install nodejs
```

Then install [serverless](https://www.serverless.com/framework/docs/getting-started) via npm and install the required plugins via:
```bash
npm install -g serverless@3.38.0
make setup/serverless
```


## Development
All the development work is done withing the `src` and `scripts` directories. Resource infrastructure is built using `serverless.yaml`.
CI/CD infrastructure is built using `infra/cicd/serverless.yaml`.

Format python code using:
```bash
# Run this successfully before git committing your code
make format/code
```

Validate the serverless YAML file via:
```bash
# Run this successfully before git committing your code
serverless package --stage dev --package artifacts/dev/{{ cookiecutter.__project_slug }}
```

## Testing
Setup the `.env` file for local python runs and testing:
```bash
cp .env.example .env

# Update the configs with actual values
```

Test the functions using only python invoke file via:
```bash
python src/extract_handler.py src/tests/data/extract_input_event.json
```

Test the deployed functions using serverless invoke file via (only if you have already deployed the stack first):
```bash
serverless invoke local --function extractData --stage dev --region us-east-2 --path src/tests/data/extract_input_event.json
```


## Deployment
Next step is to use the following sls (serverless framework) commands to deploy to dev.  

#### Deploy the secrets to secret manager:
The unique project flattened creds JSON file looks something like:
```json
{
  "dev.source.SOURCE_HOST": "XXXXXXXX",
  "dev.source.SOURCE_PORT": "22",
  "dev.source.SOURCE_USERNAME": "XXXXXXXX",
  "dev.source.SOURCE_PASSWORD": "XXXXXXXX"
}
```

Push up the secrets and creds needed for your project via:
```bash
# Create the proper json secrets creds first:
cp devuniqueconfig.json.example devuniqueconfig.json

# Update with the proper creds and keys/properties
# And then use the following only after making sure the format is correct
# Note: Can only be run by CKE_DEV_ADMIN account
make deploy/secrets/dev/create
```  
Pay attention to the flattened file structure, and proper JSON formatting.


#### Deploying to DEV via CICD:
The CICD infra is setup via:
```bash
# Can only be run by CKE_DEV_ADMIN account
make deploy/cicd

# Afterwards merge in the branch you would like to deploy
``` 

CI/CD for this project is AWS CodePipeline, which auto-deploys the commit on successful merge into DEV, TEST, main branches.  
If deploying a feature branch with CICD update the deployment source to point to that feature branch in CodePipeline.

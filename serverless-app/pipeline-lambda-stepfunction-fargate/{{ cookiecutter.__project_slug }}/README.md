# AWS-Force-Redeem-Rewards

## Overview

AWS process to get data from AWS-Force-Redeem-Rewards source.

AWS orchestrated lambda-stepfunction process to get source data into Snowflake.  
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
# Or make it a venv, if you don't have one using the following comment command:
# python -m venv $PWD/.venv
# Now activate that using:
source $PWD/.venv/bin/activate
make setup/python
```

#### Install serverless and required plugins:
Serverless requires node package manager (npm) to install via nodejs.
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
All the development work is done withing the `src` and `scripts` directories. Infrastructure is build up using `serverless.yaml`.

Auto-format python code using:
```bash
make format/code
```

Validate the serverless YAML file via:
```bash
serverless package --stage dev --package artifacts/dev/awsforceredeemreward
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
The unique project creds JSON file looks something like:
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
# Either `cp devuniqueconfig.json.example devuniqueconfig.json`
# or use  `touch devuniqueconfig.json`
# Update then with the proper creds and keys/properties
# And then use the following only after making sure the format is correct!
make deploy/secrets/dev/create

# Note: the shared secrets can updated via:
# touch sharedconfig.json
# Update those creds and then do:
# make deploy/secrets/shared/dev/update
```  
The secrets json is nested inside a key that is the ENV name. Always inculde it.


#### Deploying to DEV manually:
After making sure all your creds are correct use deploy the ENTIRE stack via:
```bash
# Depending on AWS IAM permissions, might require CKE_DEV_ADMIN perms
make deploy
```

To only deploy a lambda function after any code updates use:
```bash
# Depending on AWS IAM permissions, might require CKE_DEV_ADMIN perms.
make deploy/only/code
```


#### Deploying to DEV via CICD:
CICD should already be initialized and created, but you can do so via:
```bash
# Depending on AWS IAM permissions, might require CKE_DEV_ADMIN perms
make deploy/cicd

# Afterwards merge in the branch you would like to deploy
``` 

CI/CD is used via AWS CodePipeline to auto-deploy your commit on a merge into DEV, TEST, main branches.  
Use the automated deploys for DEV, TEST and prod. If deploying a feature branch with CICD update the deployment source to point to that feature branch in CodePipeline (or reach of if you do not have the perms).


### How to validate any cloudformation resources locally

Run these commands in order:

cd into your repo -- ensure you are within python env and have aws credentials 

1. pip install cfn-lint

2. sls package --package cf_generated

3. cd cf_generated

4. cfn-lint cloudformation-template*.json -a cfn_lint_serverless.rules

-- the cloudformation generated files will be located within /cf_generated
-- the last command will show Wxxx(warnings) or Exxx(errors)


####  Steps to set up Fargate ECS

In 'severless.yaml'

1. This template requires an image and ECS task to be created seperately.
      - files required are within /src/containers/

      - to create an ECS task follow these steps:
            1. build image locally:
                  - need docker desktop installed locally
                  - need aws cli locally
                  - command:   docker build -t {name_of_image}
            2. tag image:
                  - find the name of image you just created by running: docker images
                  -  command:   docker tag {image_name:latest} {new_tag--follow-ecr-name-protocols}
            3. make sure local docker env is authenticated with AWS ECR
                  - aws ecr get-login-password --region us-east-2 --profile {profile_name} 
                  - docker login --username AWS --password-stdin {password_from_above_command}
            4. push to ECR
                  - docker push {name_of_image}
            5.register task definition:
                  - aws ecs register-task-definition --cli-input-json {path_to_json_file} --profile {profile_name} --region {region}
            6. Launch Task:
                  - aws ecs run-task ^
                    --cluster {cluster} ^
                    --launch-type FARGATE ^
                    --network-configuration "awsvpcConfiguration={subnets=[{subents}],securityGroups=[{secruity_groups}],assignPublicIp=ENABLED}" ^
                    --task-definition {name_of_task_def} ^
                    --enable-execute-command ^
                    --overrides "{\"containerOverrides\":[{\"name\":\"{container_name}\",\"command\":[ {command to run when executing task}]}" ^
                    --profile DevAdmin ^
                    --region us-east-2

# CookieCutterTemplates

## Overview
[Cookiecutter](https://cookiecutter.readthedocs.io/en/stable/README.html) is a tool for creating projects from cookiecutters (project templates).  

Cookiecutter templates for the following extraction layers pipelines: [Pipeline Documentation](https://ckecorp.atlassian.net/wiki/spaces/IICS/pages/1918599172/AWS+Integrations+Pipeline+Architecture+Overview)

* AWS Integration Pipelines Examples:
  * Pipeline (Default) - Empty resources for any AWS resources. This pipeline serves as the base which the others inherit from.
  * Pipeline Kinesis Firehose - AWS Kinesis into Firehose extraction layer into Snowflake
  * Pipeline Lambda - AWS Lambda extraction layer into Snowflake directly
  * Pipeline Lambda Firehose - AWS Lambda into Firehose extraction layer into Snowflake
  * Pipeline Lambda S3 - AWS Lambda extraction layer into S3 LandzingZone into Snowflake via stored procedure
  * Pipeline Lambda Stepfunction - AWS Stepfunction extraction layer into Snowflake directly

## Installation
Install pipx using apt in Ubuntu:
```bash
sudo apt update && sudo apt install pipx
pipx ensurepath

# Alternatively use pip to install it
# pip install pipx
```

Install cookiecutter using pipx or pip package manager:
```bash
# Use pipx to install cookiecutter
pipx install cookiecutter

# Alternatively use pip install instead
# pip install --user cookiecutter
```

## Usage
#### Install the template via the cookiecutter tool:
Once cookiecutter is installed, go to the directory you want to start your project in.  
Make sure you have the proper github access to CKE repos first, and then:
```bash
# Creating a workspace directory in your home directory is recommended
# Something like ~/code would work to store these projects

# Point cookiecutter to the GitHub path, this creates the new project and directory
# Choose from one of the three project templates:
# pipeline (updated) *Recommended for clean start*
# pipeline-kinesis-firehose (updated)
# pipeline-lambda (updated)
# pipeline-lambda-firehose (updated)
# pipeline-lambda-s3 (updated)
# pipeline-lambda-stepfunction (updated)
cookiecutter https://github.com/CKERestaurants/CookieCutterTemplates.git
```

If the above does not work, git clone the repo locally and then use the following with that cloned path:
```bash
# Change the path to the folder to where your folder is located
# e.g.: /code/team/integrations/repos/ -> <whatever/path/you/git/cloned/to>
cookiecutter ~/code/team/integrations/repos/CookieCutterTemplates
```

Either way, after a brief wait it will prompt you to select the pipeline template you wish to use.

#### Enter project details:
Complete the prompts for the following fields:
* _project_name_ (enter in name under 20 chars)
* _project_python_version_ (select version, usually **1**)
* _project_nodejs_version_ (select version, usually **1**)
* _project_description_ (enter in a short description)
* _project_repo_ (enter in project's github repo)
* _project_author_ (enter in your email)


Afterward cookiecutter will use this input to fill missing values and create the selected pipeline.  

Note: Use `CTRL+F` to look for the "TODO:" or "FIXME:" prompts placed throughout the serverless yml and the python code in the src directory.  
The `helper.py` contains code to help access the Boto3 client resources, and other sources. 
Refactor, remove and reuse the unused code per project.

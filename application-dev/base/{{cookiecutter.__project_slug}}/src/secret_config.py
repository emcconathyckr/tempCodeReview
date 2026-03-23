"""
Secrets Manager Configs via boto3.
"""

import base64
import json

import boto3
from botocore.exceptions import ClientError
from config import *
from logger import log


def get_secret(secretname: str) -> dict:
    """
    Get the contents of the encrypted fields SecretString
    or SecretBinary from the secret.

    :str secretname: ARN or name of the secret to retrieve
    return: dict from json loaded values
    """
    try:
        secretsmanager = boto3.client("secretsmanager")
        response = secretsmanager.get_secret_value(SecretId=secretname)
        if "SecretString" in response:
            secret = response["SecretString"]
        else:
            secret = base64.b64decode(response["SecretBinary"])
        secret = json.loads(secret)

    except ClientError as err:
        log.error(err)
        raise err
    except Exception as err:
        log.error(err)
        raise err

    return secret

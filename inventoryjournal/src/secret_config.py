import base64
import json

import boto3
from botocore.exceptions import ClientError

from config import *
from logger import log

# This has to be separate from config to avoid a circular dependency with logger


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
        log.debug(f"get_secret.{PROJECT_NAME}.succeeded")

    except ClientError as err:
        log.error(err)
        raise err
    except Exception as err:
        log.error(err)
        raise err

    return secret


# Uncomment if needed
# _secret_shared = get_secret(SECRETNAME_SHARED)
secret_unique = get_secret(SECRETNAME_UNIQUE)

# API General Settings
GENERAL_LEDGER_TOKEN = secret_unique[DEPLOY_ENV + ".client_ct.GENERAL_LEDGER_TOKEN"]
COMPANY_PRODUCTS_TOKEN = secret_unique[DEPLOY_ENV + ".client_ct.COMPANY_PRODUCTS_TOKEN"]
PURCHASE_ORDERS_TOKEN = secret_unique[DEPLOY_ENV + ".client_ct.PURCHASE_ORDERS_TOKEN"]
LOCATIONS_TOKEN = secret_unique[DEPLOY_ENV + ".client_ct.LOCATIONS_TOKEN"]
CATEGORIES_TOKEN = secret_unique[DEPLOY_ENV + ".client_ct.CATEGORIES_TOKEN"]
PRODUCT_PRICING_TOKEN = secret_unique[DEPLOY_ENV + ".client_ct.PRODUCT_PRICING_TOKEN"]
API_PASSWORD = secret_unique[DEPLOY_ENV + ".client_ct.API_PASSWORD"]
JOB_API_KEY = secret_unique[DEPLOY_ENV + ".jobapi.JOB_API_KEY"]


PURCHASE_ORDER_URL = (
    "https://webservices.net-chef.com/purchaseorder/v1/getAllPurchaseOrders"
)

# API Type mapping (short codes to full names)
API_TYPE_MAP = {
    "GL": "general_ledger",
    "CP": "company_products",
    "PO": "purchase_orders",
    "LO": "locations",
    "CG": "categories",
    "VPP": "vendor_product_pricing",
    # Add new mappings here as needed
}

# Define API groups for similar handling
PAGINATED_APIS = ["company_products"]
NON_PAGINATED_APIS = [
    "general_ledger",
    "company_products",
    "purchase_orders",
    "categories",
    "locations",
    "vendor_product_pricing",
]

# API response field mappings
API_RESPONSE_FIELDS = {
    "company_products": "companyProductEnhancedDetails",
    "purchase_orders": "purchaseOrders",
    "general_ledger": "generalLedgers",
    "categories": "categories",
    # Default field name will be "items" if not specified here
}


# API chunking identifier fields for specific API types
# These fields are used to intelligently chunk large API responses
# by grouping related records together
API_CHUNKING_IDENTIFIERS = {
    "general_ledger": "glCode",
    "company_products": "productId",
    "purchase_orders": "purchaseOrderId",
    "locations": "locationCode",
    "categories": "categoryId",
    # Add more identifier fields for other API types as needed
}


# Firehose stream mapping for different API types
FIREHOSE_STREAM_MAP = {
    "general_ledger": ETL_FIREHOSE_GL_STREAM,
    "company_products": ETL_FIREHOSE_CP_STREAM,
    "purchase_orders": ETL_FIREHOSE_PO_STREAM,
    "locations": ETL_FIREHOSE_LO_STREAM,
    "categories": ETL_FIREHOSE_CG_STREAM,
    "vendor_product_pricing": ETL_FIREHOSE_VPP_STREAM,
    # Add new stream mappings here as needed
}

# API Configuration for different data sources - Historical loads
API_CONFIG_HIST = {
    "general_ledger": {
        "base_url": "https://webservices.net-chef.com/generalledger/v1/getAllGeneralLedgers",
        "auth_token": GENERAL_LEDGER_TOKEN,
        "params": {"includeNull": "true"},
        "method": "GET",
        "source_name": "general_ledger_export",
    },
    "company_products": {
        "base_url": "https://webservices.net-chef.com/companyproduct/v1/getCompanyProductsEnhancedByPage",
        "auth_token": COMPANY_PRODUCTS_TOKEN,
        "params": {
            "includeNull": "true",
            "includeDetails": "false",
            "pageNumber": "1",
        },
        "method": "GET",
        "source_name": "company_products_export",
    },
    "purchase_orders": {
        "base_url": "https://webservices.net-chef.com/purchaseorder/v1/getAllPurchaseOrders",
        "auth_token": PURCHASE_ORDERS_TOKEN,
        "params": {"minutesSinceUpdate": "10080"},
        "method": "GET",
        "source_name": "purchase_orders_export",
    },
    "locations": {
        "base_url": "https://webservices.net-chef.com/location/v1/getAllLocations",
        "auth_token": LOCATIONS_TOKEN,
        "params": {"activeFlag": "true", "corporate": "false"},
        "method": "GET",
        "source_name": "locations_export",
    },
    "categories": {
        "base_url": "https://webservices.net-chef.com/category/v1/getAllCategories",
        "auth_token": CATEGORIES_TOKEN,
        "params": {"includeNull": "true"},
        "method": "GET",
        "source_name": "categories_export",
    },
    "vendor_product_pricing": {
        "base_url": "https://webservices.net-chef.com/vendorproductpricing/v1/getAllVendorProductPricing",
        "auth_token": PRODUCT_PRICING_TOKEN,
        "params": {"includeNull": "true"},
        "method": "GET",
        "source_name": "product_pricing_export",
    },
}


# API Configuration for different data sources - Delta loads
API_CONFIG_DELTA = {
    "general_ledger": {
        "base_url": "https://webservices.net-chef.com/generalledger/v1/getAllGeneralLedgers",
        "auth_token": GENERAL_LEDGER_TOKEN,
        "params": {"includeNull": "true"},
        "method": "GET",
        "source_name": "general_ledger_export",
    },
    "company_products": {
        "base_url": "https://webservices.net-chef.com/companyproduct/v1/getAllCompanyProductsEnhanced",
        "auth_token": COMPANY_PRODUCTS_TOKEN,
        "params": {"minutesSinceUpdate": "2880"},
        "method": "GET",
        "source_name": "company_products_export",
    },
    "purchase_orders": {
        "base_url": "https://webservices.net-chef.com/purchaseorder/v1/getAllPurchaseOrders",
        "auth_token": PURCHASE_ORDERS_TOKEN,
        "params": {"minutesSinceUpdate": "2880"},
        "method": "GET",
        "source_name": "purchase_orders_export",
    },
    "locations": {
        "base_url": "https://webservices.net-chef.com/location/v1/getAllLocations",
        "auth_token": LOCATIONS_TOKEN,
        "params": {"activeFlag": "true", "corporate": "false"},
        "method": "GET",
        "source_name": "locations_export",
    },
    "categories": {
        "base_url": "https://webservices.net-chef.com/category/v1/getAllCategories",
        "auth_token": CATEGORIES_TOKEN,
        "params": {"includeNull": "true"},
        "method": "GET",
        "source_name": "categories_export",
    },
    "vendor_product_pricing": {
        "base_url": "https://webservices.net-chef.com/vendorproductpricing/v1/getAllVendorProductPricing",
        "auth_token": PRODUCT_PRICING_TOKEN,
        "params": {"includeNull": "true", "minutesSinceUpdate": "2880"},
        "method": "GET",
        "source_name": "product_pricing_export",
    },
}

# Common API credentials
API_CREDENTIALS = {
    "userid": "INTEGRATIONTEAM",
    "password": API_PASSWORD,
    "sitename": "cke",
}


# Helper function to get token for a specific API type
def get_api_token(api_type):
    """Get the appropriate authentication token for the given API type"""
    TOKEN_MAP = {
        "general_ledger": GENERAL_LEDGER_TOKEN,
        "company_products": COMPANY_PRODUCTS_TOKEN,
        "purchase_orders": PURCHASE_ORDERS_TOKEN,
        "locations": LOCATIONS_TOKEN,
        "categories": CATEGORIES_TOKEN,
        "vendor_product_pricing": PRODUCT_PRICING_TOKEN,
        # Add new token mappings here
    }

    return TOKEN_MAP.get(api_type) or API_CONFIG_HIST.get(api_type, {}).get(
        "auth_token"
    )


def get_firehose_stream(api_type: str) -> str:
    """
    Determine which Firehose stream to use based on API type.

    :param api_type: Type of API (general_ledger, company_products, etc.)
    :return: Name of the Firehose stream to use
    """
    # Get from mapping or use GL stream as default
    return FIREHOSE_STREAM_MAP.get(api_type, ETL_FIREHOSE_GL_STREAM)

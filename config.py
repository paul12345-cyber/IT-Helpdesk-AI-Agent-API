import os
from dotenv import load_dotenv

load_dotenv()


# Azure AI Content Understanding
endpoint =os.environ["endpoint"]
agent_name = os.environ["agent_name"]

# Microsoft Entra ID configuration
entra_tenant_id = os.environ["entra_tenant_id"]
entra_client_id = os.environ["entra_client_id"]
entra_api_client_id= os.environ["entra_api_client_id"]
api_scope = os.environ["entra_api_scope"]

entra_issuer = f"https://login.microsoftonline.com/{entra_tenant_id}/v2.0"
entra_jwks_url = f"https://login.microsoftonline.com/{entra_tenant_id}/discovery/v2.0/keys"

# Authorisation requirements
required_scope = "access_as_user"
analyst_role = "ITSupport.Analyst"


# Azure SQL Database configuration
azure_sql_server = os.environ["azure_sql_server"]
azure_sql_database = os.environ["azure_sql_database"]
azure_sql_driver = os.environ.get("azure_sql_driver", "ODBC Driver 18 for SQL Server")
azure_sql_scope="https://database.windows.net/.default" #The azure_sql_scope specifies that the access token being requested is intended for Azure SQL Database.
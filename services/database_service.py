
import struct
import pyodbc

from azure.identity import DefaultAzureCredential

from config import (
    azure_sql_server,
    azure_sql_database,
    azure_sql_driver,
    azure_sql_scope
)


# Microsoft Entra ID credential
credential = DefaultAzureCredential()


# ODBC attribute for access token authentication
SQL_COPT_SS_ACCESS_TOKEN = 1256


def get_db_connection():

    # Obtain an access token for Azure SQL Database
    access_token = credential.get_token(
        azure_sql_scope
    ).token

    # Convert token into the format required by ODBC
    token_bytes = access_token.encode("utf-16-le")

    token_struct = struct.pack(
        f"<I{len(token_bytes)}s",
        len(token_bytes),
        token_bytes
    )

    # Azure SQL connection string
    connection_string = (
        f"Driver={{{azure_sql_driver}}};"
        f"Server=tcp:{azure_sql_server},1433;"
        f"Database={azure_sql_database};"
        "Encrypt=yes;"
        "TrustServerCertificate=no;"
        "Connection Timeout=30;"
    )

    # Establish an authenticated database connection
    connection = pyodbc.connect(
        connection_string,
        attrs_before={
            SQL_COPT_SS_ACCESS_TOKEN: token_struct
        }
    )

    return connection

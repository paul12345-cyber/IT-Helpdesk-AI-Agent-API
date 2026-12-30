import os
import msal
from config import entra_tenant_id, entra_client_id, api_scope




# Construct the Microsoft Entra ID authority URL.
# This specifies the tenant responsible for authenticating the user.
AUTHORITY = f"https://login.microsoftonline.com/{entra_tenant_id}"

# Create an MSAL public client application.
# A public client authenticates users without using a client secret.
app = msal.PublicClientApplication(
    client_id=entra_client_id,
    authority=AUTHORITY
)

# Initiate interactive user authentication.
# This opens a browser for the user to sign in to Microsoft Entra ID.
# After successful authentication and authorisation,
# Entra ID issues an access token for the requested API scope.
result = app.acquire_token_interactive(scopes=[api_scope])

# Check whether Microsoft Entra ID returned an access token
if "access_token" in result:
    print("\nAuthentication successful.")
    print("\nAccess token:\n")
    print(result["access_token"])

else:
    print("\nAuthentication failed.")
    print(result.get("error"))
    print(result.get("error_description"))
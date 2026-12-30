# IT Help Desk AI Agent API

An enterprise-oriented IT help desk AI agent integrating **Microsoft Foundry, Foundry IQ (RAG), Work IQ MCP and Azure SQL Database** through a secure Flask REST API. The agent retrieves IT support knowledge and Microsoft 365 information to recommend troubleshooting procedures, priorities and escalation requirements.

The API implements Microsoft Entra ID authentication, JWT validation, role-based access control (RBAC), multi-user conversation isolation and human-in-the-loop (HITL) approval for MCP tool invocations when required.

## Key features

- Retrieval-augmented generation (RAG) using Foundry IQ and Azure AI Search.
- SQL-backed IT support knowledge base with 15 troubleshooting articles.
- Microsoft 365 information retrieval across Teams, SharePoint, OneDrive and Outlook through Work IQ MCP.
- Combined RAG and MCP retrieval for contextual IT support recommendations.
- Microsoft Entra ID authentication and delegated OAuth 2.0 access.
- Interactive OAuth 2.0 consent handling for Microsoft 365 access.
- Secure REST API authentication using OAuth 2.0 access tokens and JWT validation.
- JWT signature, issuer, audience, expiration and tenant validation.
- Role-based access control (RBAC) and delegated scope validation.
- Multi-user conversation isolation and ownership verification using Azure SQL Database.
- Human-in-the-loop (HITL) approval for MCP tool invocations.
- SQL-backed MCP approval tracking, ownership verification and duplicate approval prevention.
- Flask REST API with input validation, error handling and automated tests.
- API health check endpoint and Gunicorn configuration for cloud deployment.

## Implementation

### 1. Microsoft Foundry and Work IQ MCP

1. Set up a Microsoft 365 tenant and Azure subscription. Create a resource group, Microsoft Foundry resource and project.
2. Deploy an LLM (GPT-4.1-mini in this project) and create a Foundry agent.
3. Register a single-tenant application in Microsoft Entra ID: **App registrations → New registration**.
4. Under **Certificates & secrets → Client secrets**, create a secret and securely retain its value. Never commit it to GitHub.
5. Provision the Work IQ service principal in the tenant using Azure CLI:

```powershell
az logout
az login --tenant YOUR_TENANT_ID
az ad sp create --id fdcc1f02-fc51-4226-8753-f668596af7f7
```

6. Configure Work IQ API permissions. Under the app registration's **API permissions**, add the Work IQ delegated permission `WorkIQAgent.Ask` and grant administrator consent.
7. In Foundry, navigate to **Tools → Connect a tool → Catalog**, select Work IQ MCP (Remote MCP) and create a connection using the application client ID, client secret and tenant-specific OAuth URLs.
8. Copy the Foundry-generated redirect URI and register it under **App registrations → Authentication → Add redirect URI → Web**.
9. Attach the Work IQ MCP connection to the agent and save it.
10. Create an Entra security group and add the intended users. In the Microsoft 365 admin centre, navigate to **Copilot → Cost management → Configuration → Create policy** and configure Work IQ API billing for the group using an Azure subscription.
11. Authenticate the MCP connection in the agent playground, grant user consent and approve tool invocations when prompted.

See the [Microsoft Work IQ MCP Foundry quickstart](https://learn.microsoft.com/en-us/microsoft-365/copilot/extensibility/work-iq/mcp/quickstart/foundry) for provider-specific prerequisites and configuration.

### 2. Foundry IQ RAG

1. Create an Azure SQL Database and populate the `ITSupportKnowledge` table with 15 sample IT support articles.
2. Enable the Azure AI Search managed identity and grant it SQL read access.
3. Configure an Azure SQL data source, indexer and vector-enabled search index using the article content.
4. Create a Foundry IQ knowledge source and knowledge base using the search index, then connect the knowledge base to the agent.
5. Configure agent instructions to use the knowledge base for troubleshooting, Work IQ for Microsoft 365 retrieval, and both sources when required. Require source references and prohibit fabricated information.

**Azure AI Search retrieval test:** The VPN query ranks article KB001 first among the returned results.

![Azure AI Search index and VPN retrieval test](images/Built_index_from_SQL_DB.png)

### 3. OAuth 2.0 consent for Microsoft 365 access

The Work IQ MCP connection supports delegated OAuth 2.0 authorisation through Microsoft Entra ID to access Microsoft 365 resources under the identity associated with the authorised connection.

When authorisation is required, the agent may return an OAuth consent request.

#### Example response

```json
{
    "status": "authentication_required",
    "message": "Open the consent link, sign in and resubmit your question.",
    "consent_link": "https://<oauth-consent-url>",
    "conversation_id": "conv_xxxxx",
    "response_id": "resp_xxxxx"
}
```

#### Completing OAuth consent

1. Copy the `consent_link` from the API response.
2. Open the link in a web browser.
3. Sign in using the appropriate Microsoft 365 account.
4. Review and accept the requested permissions.
5. Resubmit the original request to the `/api/chat` endpoint with the returned conversation ID and a valid API access token.

Subsequent requests may reuse the established OAuth connection unless reauthorisation is required.

OAuth consent establishes delegated access to Microsoft 365 resources, while human-in-the-loop (HITL) approval controls individual MCP tool invocations when required.

**Current limitation:** Per-user Microsoft 365 identity isolation through OAuth Identity Passthrough is planned but has not yet been implemented and verified. REST API authentication and conversation isolation do not independently guarantee Microsoft 365 identity isolation. Microsoft 365 retrieval should therefore remain restricted to trusted testing.

### 4. REST API authentication and authorisation

The Flask REST API implements Microsoft Entra ID authentication using OAuth 2.0 bearer access tokens and JWT validation.

#### Microsoft Entra ID configuration

1. Register a single-tenant application named `IT-Helpdesk-Flask-API`.
2. Under **Expose an API**, configure the application ID URI and expose the delegated permission `access_as_user`.
3. Configure the API to accept version 2.0 access tokens.
4. Create an application role named `ITSupport.Analyst` and assign authorised users.
5. Register a separate public client application named `IT-Helpdesk-Client`.
6. Configure the client application with the redirect URI `http://localhost` under **Mobile and desktop applications**.
7. Grant the client application delegated access to the Flask API through the `access_as_user` permission and grant administrator consent.
8. Use Microsoft Authentication Library (MSAL) to acquire an access token through interactive user authentication.

#### JWT validation

The `auth_service.py` module validates incoming access tokens using PyJWT and Microsoft Entra ID public signing keys retrieved through the JSON Web Key Set (JWKS) endpoint.

The authentication and authorisation mechanisms validate:

- JWT signature using Microsoft's public signing keys.
- Token expiration and validity period.
- Token issuer (`iss`).
- Token audience (`aud`).
- Tenant identifier (`tid`).
- User object identifier (`oid`).
- Authorised client application (`azp`).
- Delegated permission (`scp`).
- Application role (`roles`).
- Access token version.

Protected endpoints require the `access_as_user` scope and `ITSupport.Analyst` role.

Invalid or missing access tokens return HTTP 401, while insufficient permissions return HTTP 403.

### 5. Multi-user conversation isolation

Azure SQL Database is used to persist conversation ownership and MCP approval records.

When an authenticated user initiates a new conversation, the API creates a Foundry conversation and associates its identifier with the user's Entra object ID and tenant ID.

The API verifies conversation ownership before allowing users to continue existing conversations or approve MCP tool invocations.

#### Database tables

| Table | Purpose |
| --- | --- |
| `dbo.Conversations` | Stores conversation identifiers, user object IDs, tenant IDs and creation timestamps |
| `dbo.MCPApprovals` | Stores MCP approval request identifiers, associated conversations, approval statuses and processing timestamps |

The `conversation_service.py` module implements:

- Conversation registration.
- Conversation ownership verification.
- MCP approval request registration.
- Atomic claiming of pending approval requests.
- MCP approval status updates.

Conversation ownership is determined using the authenticated user's `oid` and `tid` claims rather than user-supplied identity information.

Unauthorised attempts to access another user's conversation return HTTP 403.

### 6. REST API and human-in-the-loop approval

The Flask API uses `DefaultAzureCredential` and `AIProjectClient` to communicate with the Foundry agent.

When an MCP approval request is returned, the API registers the pending approval in Azure SQL Database and exposes the conversation ID and approval request details to the client.

Before processing an approval decision, the API verifies conversation ownership and atomically claims the pending approval request. This prevents the same approval request from being processed multiple times.

Approval records support the following statuses:

- `pending`
- `processing`
- `approved`
- `rejected`
- `failed`

#### API endpoints

| Endpoint | Method | Authentication | Purpose |
| --- | --- | --- | --- |
| `/api/health` | GET | Not required | Check API availability |
| `/api/chat` | POST | Bearer access token | Initiate or continue a conversation |
| `/api/approve` | POST | Bearer access token | Approve or reject an MCP tool invocation |

#### HTTP response codes

| Status code | Description |
| --- | --- |
| 200 | Response without pending MCP approval |
| 202 | MCP approval required |
| 400 | Invalid request input |
| 401 | Missing or invalid access token |
| 403 | Insufficient permissions or unauthorised conversation access |
| 409 | Invalid or previously processed approval request |
| 500 | Server-side exception |
| 503 | Authentication signing-key service unavailable |

Additional MCP approvals or OAuth consent may be required during a conversation. Clients should inspect the response status field as well as the HTTP status code.

### 7. Azure SQL Database authentication

The `database_service.py` module uses `DefaultAzureCredential` to acquire a Microsoft Entra ID access token for Azure SQL Database.

The access token is passed to the Microsoft ODBC Driver 18 through `pyodbc`, enabling passwordless database authentication.

Database connections use encrypted transport and parameterised SQL queries.

The database stores conversation ownership and approval metadata independently of the IT support knowledge base used for RAG.

## Local setup

Prerequisites:

- Python and uv.
- Azure CLI.
- Microsoft ODBC Driver 18 for SQL Server.
- A configured Microsoft Foundry agent.
- Azure SQL Database with the required knowledge base, conversation and approval tables.
- Appropriate Azure resource permissions.
- Configured Microsoft Entra ID API and client applications.
- Authorised Microsoft 365 access for Work IQ MCP testing.

Create the virtual environment and install dependencies:

```powershell
uv venv
.\.venv\Scripts\Activate.ps1
uv pip install -r requirements.txt
Copy-Item .env.example .env
```

Set the following variables in `.env`:

```env
endpoint=your_foundry_project_endpoint
agent_name=your_agent_name

entra_tenant_id=your_tenant_id
entra_client_id=your_client_application_id
entra_api_client_id=your_api_application_id
entra_api_scope=api://your_api_application_id/access_as_user

azure_sql_server=your_sql_server.database.windows.net
azure_sql_database=ITSupportKnowledge
azure_sql_driver=ODBC Driver 18 for SQL Server
```

The `.env` file must not be committed to GitHub.

Authenticate to Azure and start the API:

```powershell
az login --tenant YOUR_TENANT_ID --scope "https://ai.azure.com/.default"
python app.py
```

The authenticated Azure identity must have appropriate permissions to access Microsoft Foundry and Azure SQL Database.

## API testing

Run the following commands in a second Windows PowerShell terminal.

### 1. Acquire an API access token

Use the MSAL-based authentication script to acquire a Microsoft Entra ID access token:

```powershell
python get_token.py
```

Sign in using an authorised account assigned the `ITSupport.Analyst` application role.

Store the returned access token in a PowerShell variable:

```powershell
$token = Read-Host "Paste your access token"
```

Access tokens must not be committed to GitHub or included in application logs.

### 2. Health check

```powershell
curl.exe -i http://127.0.0.1:5000/api/health
```

### 3. RAG-based troubleshooting

```powershell
@{message = "My corporate VPN keeps disconnecting every five minutes. What troubleshooting procedures should I follow?"} | ConvertTo-Json | curl.exe -i -X POST http://127.0.0.1:5000/api/chat -H "Authorization: Bearer $token" -H "Content-Type: application/json" --data-binary "@-"
```

### 4. Microsoft 365 information retrieval

```powershell
@{message = 'Retrieve and summarise the email with the subject "IT Help Desk Test Email" from my Outlook mailbox.'} | ConvertTo-Json | curl.exe -i -X POST http://127.0.0.1:5000/api/chat -H "Authorization: Bearer $token" -H "Content-Type: application/json" --data-binary "@-"
```

### 5. Combined RAG and MCP retrieval

```powershell
@{message = "Retrieve the email with the subject IT Help Desk Test Email from Outlook and use the IT support knowledge base to recommend troubleshooting procedures, priority and escalation requirements."} | ConvertTo-Json | curl.exe -i -X POST http://127.0.0.1:5000/api/chat -H "Authorization: Bearer $token" -H "Content-Type: application/json" --data-binary "@-"
```

### 6. Continue an existing conversation

```powershell
@{message = "What should I do if the issue persists?"; conversation_id = "YOUR_CONVERSATION_ID"} | ConvertTo-Json | curl.exe -i -X POST http://127.0.0.1:5000/api/chat -H "Authorization: Bearer $token" -H "Content-Type: application/json" --data-binary "@-"
```

Replace `YOUR_CONVERSATION_ID` with the conversation ID returned by the previous API response.

The authenticated user must own the conversation.

### 7. Approve an MCP invocation

```powershell
@{conversation_id = "YOUR_CONVERSATION_ID"; approval_request_id = "YOUR_MCP_REQUEST_ID"; approve = $true} | ConvertTo-Json | curl.exe -i -X POST http://127.0.0.1:5000/api/approve -H "Authorization: Bearer $token" -H "Content-Type: application/json" --data-binary "@-"
```

Replace the placeholders with IDs from the chat response (`conversation_id` and `approval_requests[].id`). Set `approve` to `$false` to reject the invocation.

A frontend could extract these IDs automatically and present approval controls to the user.

### 8. Test unauthenticated access

```powershell
@{message = "How do I troubleshoot VPN issues?"} | ConvertTo-Json | curl.exe -i -X POST http://127.0.0.1:5000/api/chat -H "Content-Type: application/json" --data-binary "@-"
```

Expected response: HTTP 401 Unauthorized.

## Evaluation and testing

Manual testing covers RAG-only queries, Microsoft 365 retrieval and combined RAG/MCP queries. RAG quality can be assessed through context relevance, groundedness and answer relevance.

Automated tests use pytest, Flask's test client, simulated RSA-signed JWTs and mocked external service operations to evaluate API functionality, authentication, authorisation and conversation isolation.

### Automated test coverage

| Test module | Test scenarios | Purpose |
| --- | --- | --- |
| `test_api.py` | 8 | API functionality, input validation, MCP approval and error handling |
| `test_auth.py` | 14 | JWT authentication, scope validation and RBAC |
| `test_conversation.py` | 15 | Conversation ownership, approval tracking and duplicate approval prevention |
| `test_health.py` | 1 | API health check |
| **Total** | **38** | |

Run the complete automated test suite:

```powershell
python -m pytest test/ -v
```

Individual test modules can also be executed independently:

```powershell
python -m pytest test/test_api.py -v
python -m pytest test/test_auth.py -v
python -m pytest test/test_conversation.py -v
python -m pytest test/test_health.py -v
```

**Testing status:** Full regression testing is in progress following the implementation of API authentication and conversation isolation.

These automated tests validate application behaviour using simulated tokens and mocked service operations. They do not independently establish live retrieval quality, database concurrency guarantees or Microsoft 365 identity isolation.

## Cloud deployment

The application is being prepared for deployment to Azure App Service on Linux using Gunicorn and GitHub Actions.

### Gunicorn startup command

```bash
gunicorn --bind 0.0.0.0:8000 --workers 1 --threads 4 --timeout 600 app:app
```

The initial Gunicorn configuration uses one worker process and four threads to accommodate the limited computing resources of the Azure App Service Free F1 tier.

Application configuration is provided through Azure App Service environment variables rather than uploading the local `.env` file.


## Technology stack

**AI and agentic AI:** Microsoft Foundry · GPT-4.1-mini · Foundry IQ · Work IQ MCP · RAG

**Backend development:** Python · Flask · REST API · Gunicorn · Azure SDK

**Data and retrieval:** Azure AI Search · Azure SQL Database · pyodbc · Microsoft ODBC Driver 18

**Identity and security:** Microsoft Entra ID · OAuth 2.0 · JWT · JWKS · RBAC · MSAL · PyJWT · Azure Identity

**Testing and development:** pytest · unittest.mock · uv · Git · GitHub

**Cloud deployment (in progress):** Azure App Service · GitHub Actions · Managed Identity
# IT Help Desk AI Agent API

An enterprise IT help desk AI agent integrating **Microsoft Foundry, Foundry IQ (RAG), Work IQ MCP and Azure SQL Database** through a Flask REST API. The agent retrieves IT support knowledge and Microsoft 365 information to recommend troubleshooting procedures, priorities and escalation requirements, with human-in-the-loop approval for MCP tool calls when required.

## Architecture

```mermaid
flowchart TD
    C[Client / curl] <-->|JSON requests and responses| API[Flask REST API]
    API <-->|Microsoft Entra ID authentication| A[Microsoft Foundry Agent / GPT-4.1-mini]
    A <-->|Knowledge retrieval| K[Foundry IQ Knowledge Base]
    K <-->|Search| S[Azure AI Search Index]
    DB[(Azure SQL Database)] -->|Indexer and vectorisation| S
    A <-->|MCP tool calls| M[Work IQ MCP]
    M <-->|Delegated OAuth access| MS[Microsoft 365: Outlook, Teams, OneDrive, SharePoint]
    A -->|Approval request when required| API
    API -->|HTTP 202 and approval IDs| C
    C -->|POST /api/approve: approve or reject| API
```

## Key features

- Retrieval-augmented generation (RAG) using Foundry IQ and Azure AI Search.
- SQL-backed IT support knowledge base with 15 troubleshooting articles.
- Microsoft 365 information retrieval through Work IQ MCP.
- Combined RAG and MCP retrieval for contextual IT support recommendations.
- Human-in-the-loop (HITL) approval for MCP invocations.
- Microsoft Entra ID authentication and delegated OAuth access.
- Flask REST API with input validation, error handling and automated tests.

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

6. Under the app registration's **API permissions**, add the Work IQ delegated permission `WorkIQAgent.Ask` and grant administrator consent.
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

### 3. REST API and human-in-the-loop approval

The Flask API uses `DefaultAzureCredential` and `AIProjectClient` to communicate with the Foundry agent. When an MCP approval request is returned, the API exposes the conversation ID and approval request details to the client. The client submits the user's decision to resume the conversation.

| Endpoint | Method | Purpose |
| --- | --- | --- |
| `/api/chat` | POST | Submit a question to the agent |
| `/api/approve` | POST | Approve or reject an MCP tool invocation |

HTTP 202 indicates pending approval; HTTP 200 indicates a response without pending approval. Additional approvals may be required. HTTP 400 indicates invalid input and HTTP 500 indicates a server-side exception.

## Local setup

Prerequisites: Python, uv, Azure CLI, a configured Foundry agent and authorised Microsoft 365 access.

```powershell
uv venv
.\.venv\Scripts\Activate.ps1
uv pip install -r requirements.txt
Copy-Item .env.example .env
```

Set the following variables in `.env`:

```env
AZURE_AI_PROJECT_ENDPOINT=your_foundry_project_endpoint
AZURE_AI_AGENT_NAME=your_agent_name
```

Authenticate and start the API:

```powershell
az login --tenant YOUR_TENANT_ID --scope "https://ai.azure.com/.default"
python app.py
```

## API testing

Run the following commands in a second Windows PowerShell terminal.

**RAG and MCP combined:**

```powershell
curl.exe --% -X POST http://127.0.0.1:5000/api/chat -H "Content-Type: application/json" -d "{\"message\":\"Retrieve the email with the subject IT Help Desk Test Email from Outlook and use the IT support knowledge base to recommend troubleshooting procedures, priority and escalation requirements.\"}"
```

**Approve an MCP invocation:**

```powershell
curl.exe --% -X POST http://127.0.0.1:5000/api/approve -H "Content-Type: application/json" -d "{\"conversation_id\":\"YOUR_CONVERSATION_ID\",\"approval_request_id\":\"YOUR_MCP_REQUEST_ID\",\"approve\":true}"
```

Replace the placeholders with IDs from the chat response (`conversation_id` and `approval_requests[].id`). Set `approve` to `false` to reject. A frontend could extract these IDs automatically and present approval controls to the user.

## Evaluation and testing

Manual testing covers RAG-only queries, Microsoft 365 retrieval and combined RAG/MCP queries. RAG quality can be assessed through context relevance (search results), groundedness (agreement with retrieved articles) and answer relevance (response to the original question).

Automated Flask API tests use mocked agent responses to verify normal responses, pending approval, approval and rejection, invalid input and error handling.

```powershell
python -m pytest -v
```

**Results: 8/8 automated tests passed.** These tests validate API behaviour, not live retrieval quality or Microsoft 365 permissions.

![Eight automated pytest tests passed](images/Automated_test_results.png)

## Technology stack

Python · Flask · Microsoft Foundry · GPT-4.1-mini · Foundry IQ · Work IQ MCP · Azure AI Search · Azure SQL Database · Microsoft Entra ID · Microsoft 365 · Azure SDK · pytest


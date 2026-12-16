from azure.identity import DefaultAzureCredential
from azure.ai.projects import AIProjectClient

from config import endpoint, agent_name


# Submit a question to the agent
def ask_agent(user_message):

    with (
        DefaultAzureCredential() as credential,
        AIProjectClient(
            endpoint=endpoint,
            credential=credential,
            allow_preview=True,
        ) as project_client,
    ):

        openai_client = project_client.get_openai_client(
            agent_name=agent_name
        )

        conversation = openai_client.conversations.create()

        response = openai_client.responses.create(
            conversation=conversation.id,
            input=[
                {
                    "role": "user",
                    "content": user_message,
                }
            ],
        )

        return process_response(response, conversation.id)


# Approve or reject an MCP tool invocation
def approve_mcp(conversation_id, approval_request_id, approve):

    with (
        DefaultAzureCredential() as credential,
        AIProjectClient(
            endpoint=endpoint,
            credential=credential,
            allow_preview=True,
        ) as project_client,
    ):

        openai_client = project_client.get_openai_client(
            agent_name=agent_name
        )

        response = openai_client.responses.create(
            conversation=conversation_id,
            input=[
                {
                    "type": "mcp_approval_response",
                    "approval_request_id": approval_request_id,
                    "approve": approve,
                }
            ],
        )

        return process_response(response, conversation_id)


# Process agent responses
def process_response(response, conversation_id):

    approval_requests = []

    for item in response.output:
        if item.type == "mcp_approval_request":
            approval_requests.append(item.model_dump())
#if approval is required, i.e., MCP requiring approval
    if approval_requests:
        return {
            "status": "approval_required",
            "conversation_id": conversation_id,
            "response_id": response.id,
            "approval_requests": approval_requests,
        }
# if approval_request is empty,i.e., "content": user_message,, execute function below
    return {
        "status": response.status or "unknown",
        "conversation_id": conversation_id,
        "response_id": response.id,
        "response": response.output_text,
    }
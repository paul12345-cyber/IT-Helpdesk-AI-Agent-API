
from azure.identity import DefaultAzureCredential
from azure.ai.projects import AIProjectClient

from config import endpoint, agent_name


# Create a new Foundry conversation
def create_conversation():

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

        return conversation.id


# Submit a question to the agent
def ask_agent(user_message, conversation_id):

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
                    "role": "user",
                    "content": user_message,
                }
            ],
        )

        return process_response(response, conversation_id)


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

        # Return the sign-in link when Microsoft 365 needs user consent
        if item.type == "oauth_consent_request":
            return {
                "status": "authentication_required",
                "message": "Open the consent link, sign in and resubmit your question.",
                "consent_link": item.consent_link,
                "conversation_id": conversation_id,
                "response_id": response.id,
            }

        if item.type == "mcp_approval_request":
            approval_requests.append(item.model_dump())

    # Return any MCP requests that need human approval
    if approval_requests:
        return {
            "status": "approval_required",
            "conversation_id": conversation_id,
            "response_id": response.id,
            "approval_requests": approval_requests,
        }

    # Return the agent's answer
    return {
        "status": response.status,
        "conversation_id": conversation_id,
        "response_id": response.id,
        "response": response.output_text,
    }

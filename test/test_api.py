from unittest.mock import patch

import pytest

from app import app
from config import (
    entra_tenant_id,
    entra_client_id,
    analyst_role
)


CONVERSATION_ID = "conv_test"
APPROVAL_ID = "mcpr_test"
USER_ID = "11111111-1111-4111-8111-111111111111"

HEADERS = {
    "Authorization": "Bearer simulated-access-token"
}


@pytest.fixture
def client():
    app.config["TESTING"] = True

    with app.test_client() as client:
        yield client


@pytest.fixture(autouse=True)
def mock_services():

    claims = {
        "oid": USER_ID,
        "tid": entra_tenant_id,
        "azp": entra_client_id,
        "scp": "access_as_user",
        "roles": [analyst_role],
        "ver": "2.0"
    }

    with (
        patch(
            "services.auth_service.validate_token",
            return_value=claims
        ),
        patch(
            "app.create_conversation",
            return_value=CONVERSATION_ID
        ),
        patch("app.register_conversation"),
        patch(
            "app.verify_conversation_owner",
            return_value=True
        ),
        patch("app.register_approval"),
        patch(
            "app.claim_approval",
            return_value=True
        ),
        patch(
            "app.complete_approval",
            return_value=True
        )
    ):
        yield


def test_rag_response(client):

    with patch("app.ask_agent") as mock_agent:

        mock_agent.return_value = {
            "status": "completed",
            "conversation_id": CONVERSATION_ID,
            "response_id": "resp_test",
            "response": "Restart the VPN client."
        }

        response = client.post(
            "/api/chat",
            headers=HEADERS,
            json={"message": "How do I fix VPN issues?"}
        )

        assert response.status_code == 200
        assert response.json["status"] == "completed"

        mock_agent.assert_called_once_with(
            "How do I fix VPN issues?",
            CONVERSATION_ID
        )


def test_mcp_approval_required(client):

    with patch("app.ask_agent") as mock_agent:

        mock_agent.return_value = {
            "status": "approval_required",
            "conversation_id": CONVERSATION_ID,
            "response_id": "resp_test",
            "approval_requests": [
                {"id": APPROVAL_ID}
            ]
        }

        response = client.post(
            "/api/chat",
            headers=HEADERS,
            json={"message": "Search my OneDrive."}
        )

        assert response.status_code == 202
        assert response.json["status"] == "approval_required"


def test_mcp_approval(client):

    with patch("app.approve_mcp") as mock_approve:

        mock_approve.return_value = {
            "status": "completed",
            "conversation_id": CONVERSATION_ID,
            "response": "Document retrieved."
        }

        response = client.post(
            "/api/approve",
            headers=HEADERS,
            json={
                "conversation_id": CONVERSATION_ID,
                "approval_request_id": APPROVAL_ID,
                "approve": True
            }
        )

        assert response.status_code == 200

        mock_approve.assert_called_once_with(
            CONVERSATION_ID,
            APPROVAL_ID,
            True
        )


def test_mcp_rejection(client):

    with patch("app.approve_mcp") as mock_approve:

        mock_approve.return_value = {
            "status": "completed",
            "conversation_id": CONVERSATION_ID,
            "response": "Tool invocation rejected."
        }

        response = client.post(
            "/api/approve",
            headers=HEADERS,
            json={
                "conversation_id": CONVERSATION_ID,
                "approval_request_id": APPROVAL_ID,
                "approve": False
            }
        )

        assert response.status_code == 200

        mock_approve.assert_called_once_with(
            CONVERSATION_ID,
            APPROVAL_ID,
            False
        )


def test_empty_message(client):

    response = client.post(
        "/api/chat",
        headers=HEADERS,
        json={"message": ""}
    )

    assert response.status_code == 400


def test_invalid_approval(client):

    response = client.post(
        "/api/approve",
        headers=HEADERS,
        json={
            "conversation_id": CONVERSATION_ID,
            "approval_request_id": APPROVAL_ID,
            "approve": "yes"
        }
    )

    assert response.status_code == 400


def test_missing_approval_id(client):

    response = client.post(
        "/api/approve",
        headers=HEADERS,
        json={
            "conversation_id": CONVERSATION_ID,
            "approve": True
        }
    )

    assert response.status_code == 400


def test_agent_failure(client):

    with patch("app.ask_agent") as mock_agent:

        mock_agent.side_effect = Exception("Agent error")

        response = client.post(
            "/api/chat",
            headers=HEADERS,
            json={"message": "Test question"}
        )

        assert response.status_code == 500

        mock_agent.assert_called_once_with(
            "Test question",
            CONVERSATION_ID
        )
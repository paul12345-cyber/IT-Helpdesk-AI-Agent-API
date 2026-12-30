
import time

from types import SimpleNamespace
from unittest.mock import patch

import jwt
import pytest

from cryptography.hazmat.primitives.asymmetric import rsa

from app import app

from config import (
    entra_tenant_id,
    entra_api_client_id,
    entra_client_id,
    entra_issuer,
    analyst_role
)


# Generate RSA keys for simulated Entra ID tokens
PRIVATE_KEY = rsa.generate_private_key(
    public_exponent=65537,
    key_size=2048
)

PUBLIC_KEY = PRIVATE_KEY.public_key()


# Simulated authenticated users
PAUL_ID = "11111111-1111-4111-8111-111111111111"
ALEX_ID = "22222222-2222-4222-8222-222222222222"

CONVERSATION_ID = "conv_test_001"
APPROVAL_ID = "mcpr_test_001"


# Create Flask test client
@pytest.fixture
def client():

    app.config["TESTING"] = True

    with app.test_client() as client:
        yield client


# Mock Microsoft's public signing key retrieval
@pytest.fixture(autouse=True)
def mock_jwks():

    with patch(
        "services.auth_service.jwks_client.get_signing_key_from_jwt",
        return_value=SimpleNamespace(key=PUBLIC_KEY)
    ):
        yield


# Generate a simulated JWT for a specific user
def create_token(user_object_id):

    now = int(time.time())

    claims = {
        "aud": entra_api_client_id,
        "iss": entra_issuer,
        "tid": entra_tenant_id,
        "azp": entra_client_id,
        "oid": user_object_id,
        "scp": "access_as_user",
        "roles": [analyst_role],
        "ver": "2.0",
        "iat": now,
        "nbf": now,
        "exp": now + 3600
    }

    return jwt.encode(
        claims,
        PRIVATE_KEY,
        algorithm="RS256",
        headers={"kid": "test-key"}
    )


# Generate HTTP authentication headers
def auth_headers(user_object_id):

    token = create_token(user_object_id)

    return {
        "Authorization": f"Bearer {token}"
    }


# Simulated successful agent response
def completed_response():

    return {
        "status": "completed",
        "conversation_id": CONVERSATION_ID,
        "response_id": "resp_test_001",
        "response": "Check your VPN configuration."
    }


# Simulated MCP approval response
def approval_response(approval_id=APPROVAL_ID):

    return {
        "status": "approval_required",
        "conversation_id": CONVERSATION_ID,
        "response_id": "resp_test_002",
        "approval_requests": [
            {
                "id": approval_id,
                "type": "mcp_approval_request"
            }
        ]
    }


# Simulated approval request body
def approval_body(decision=True):

    return {
        "conversation_id": CONVERSATION_ID,
        "approval_request_id": APPROVAL_ID,
        "approve": decision
    }


# Test 1: Create and register a new conversation
def test_create_conversation(client):

    with (
        patch(
            "app.create_conversation",
            return_value=CONVERSATION_ID
        ) as mock_create,

        patch(
            "app.register_conversation"
        ) as mock_register,

        patch(
            "app.ask_agent",
            return_value=completed_response()
        ) as mock_agent
    ):

        response = client.post(
            "/api/chat",
            json={"message": "My VPN keeps disconnecting."},
            headers=auth_headers(PAUL_ID)
        )

        assert response.status_code == 200

        mock_create.assert_called_once()

        mock_register.assert_called_once_with(
            CONVERSATION_ID,
            PAUL_ID,
            entra_tenant_id
        )

        mock_agent.assert_called_once_with(
            "My VPN keeps disconnecting.",
            CONVERSATION_ID
        )


# Test 2: Continue an owned conversation
def test_continue_owned_conversation(client):

    with (
        patch(
            "app.verify_conversation_owner",
            return_value=True
        ) as mock_verify,

        patch(
            "app.create_conversation"
        ) as mock_create,

        patch(
            "app.ask_agent",
            return_value=completed_response()
        ) as mock_agent
    ):

        response = client.post(
            "/api/chat",
            json={
                "conversation_id": CONVERSATION_ID,
                "message": "Explain the previous step."
            },
            headers=auth_headers(PAUL_ID)
        )

        assert response.status_code == 200

        mock_verify.assert_called_once_with(
            CONVERSATION_ID,
            PAUL_ID,
            entra_tenant_id
        )

        mock_create.assert_not_called()

        mock_agent.assert_called_once_with(
            "Explain the previous step.",
            CONVERSATION_ID
        )


# Test 3: Prevent cross-user conversation access
def test_cross_user_conversation_access(client):

    with (
        patch(
            "app.verify_conversation_owner",
            return_value=False
        ) as mock_verify,

        patch("app.ask_agent") as mock_agent
    ):

        response = client.post(
            "/api/chat",
            json={
                "conversation_id": CONVERSATION_ID,
                "message": "Show the previous conversation."
            },
            headers=auth_headers(ALEX_ID)
        )

        assert response.status_code == 403

        mock_verify.assert_called_once_with(
            CONVERSATION_ID,
            ALEX_ID,
            entra_tenant_id
        )

        mock_agent.assert_not_called()


# Test 4: Prevent access to an unknown conversation
def test_unknown_conversation(client):

    with (
        patch(
            "app.verify_conversation_owner",
            return_value=False
        ),

        patch("app.ask_agent") as mock_agent
    ):

        response = client.post(
            "/api/chat",
            json={
                "conversation_id": "unknown_conversation",
                "message": "Continue conversation."
            },
            headers=auth_headers(PAUL_ID)
        )

        assert response.status_code == 403

        mock_agent.assert_not_called()


# Test 5: Reject invalid conversation IDs
def test_invalid_conversation_id(client):

    with patch("app.ask_agent") as mock_agent:

        response = client.post(
            "/api/chat",
            json={
                "conversation_id": 12345,
                "message": "Continue conversation."
            },
            headers=auth_headers(PAUL_ID)
        )

        assert response.status_code == 400

        mock_agent.assert_not_called()


# Test 6: Register a pending MCP approval
def test_register_mcp_approval(client):

    with (
        patch(
            "app.create_conversation",
            return_value=CONVERSATION_ID
        ),

        patch("app.register_conversation"),

        patch(
            "app.ask_agent",
            return_value=approval_response()
        ),

        patch(
            "app.register_approval"
        ) as mock_register
    ):

        response = client.post(
            "/api/chat",
            json={"message": "Retrieve my Outlook email."},
            headers=auth_headers(PAUL_ID)
        )

        assert response.status_code == 202

        mock_register.assert_called_once_with(
            CONVERSATION_ID,
            APPROVAL_ID
        )


# Test 7: Approve an owned MCP request
def test_approve_owned_mcp_request(client):

    with (
        patch(
            "app.verify_conversation_owner",
            return_value=True
        ),

        patch(
            "app.claim_approval",
            return_value=True
        ) as mock_claim,

        patch(
            "app.approve_mcp",
            return_value=completed_response()
        ) as mock_approve,

        patch(
            "app.complete_approval",
            return_value=True
        ) as mock_complete
    ):

        response = client.post(
            "/api/approve",
            json=approval_body(True),
            headers=auth_headers(PAUL_ID)
        )

        assert response.status_code == 200

        mock_claim.assert_called_once_with(
            CONVERSATION_ID,
            APPROVAL_ID,
            PAUL_ID,
            entra_tenant_id
        )

        mock_approve.assert_called_once_with(
            CONVERSATION_ID,
            APPROVAL_ID,
            True
        )

        mock_complete.assert_called_once_with(
            CONVERSATION_ID,
            APPROVAL_ID,
            "approved"
        )


# Test 8: Reject an owned MCP request
def test_reject_owned_mcp_request(client):

    with (
        patch(
            "app.verify_conversation_owner",
            return_value=True
        ),

        patch(
            "app.claim_approval",
            return_value=True
        ),

        patch(
            "app.approve_mcp",
            return_value=completed_response()
        ) as mock_approve,

        patch(
            "app.complete_approval",
            return_value=True
        ) as mock_complete
    ):

        response = client.post(
            "/api/approve",
            json=approval_body(False),
            headers=auth_headers(PAUL_ID)
        )

        assert response.status_code == 200

        mock_approve.assert_called_once_with(
            CONVERSATION_ID,
            APPROVAL_ID,
            False
        )

        mock_complete.assert_called_once_with(
            CONVERSATION_ID,
            APPROVAL_ID,
            "rejected"
        )


# Test 9: Prevent cross-user MCP approval
def test_cross_user_mcp_approval(client):

    with (
        patch(
            "app.verify_conversation_owner",
            return_value=False
        ) as mock_verify,

        patch("app.claim_approval") as mock_claim,

        patch("app.approve_mcp") as mock_approve
    ):

        response = client.post(
            "/api/approve",
            json=approval_body(),
            headers=auth_headers(ALEX_ID)
        )

        assert response.status_code == 403

        mock_verify.assert_called_once_with(
            CONVERSATION_ID,
            ALEX_ID,
            entra_tenant_id
        )

        mock_claim.assert_not_called()

        mock_approve.assert_not_called()


# Test 10: Prevent duplicate MCP approvals
def test_duplicate_mcp_approval(client):

    with (
        patch(
            "app.verify_conversation_owner",
            return_value=True
        ),

        patch(
            "app.claim_approval",
            side_effect=[True, False]
        ),

        patch(
            "app.approve_mcp",
            return_value=completed_response()
        ) as mock_approve,

        patch(
            "app.complete_approval",
            return_value=True
        )
    ):

        first_response = client.post(
            "/api/approve",
            json=approval_body(),
            headers=auth_headers(PAUL_ID)
        )

        second_response = client.post(
            "/api/approve",
            json=approval_body(),
            headers=auth_headers(PAUL_ID)
        )

        assert first_response.status_code == 200

        assert second_response.status_code == 409

        mock_approve.assert_called_once()


# Test 11: Register a subsequent MCP approval
def test_subsequent_mcp_approval(client):

    next_approval_id = "mcpr_test_002"

    with (
        patch(
            "app.verify_conversation_owner",
            return_value=True
        ),

        patch(
            "app.claim_approval",
            return_value=True
        ),

        patch(
            "app.approve_mcp",
            return_value=approval_response(
                next_approval_id
            )
        ),

        patch(
            "app.complete_approval",
            return_value=True
        ) as mock_complete,

        patch(
            "app.register_approval"
        ) as mock_register
    ):

        response = client.post(
            "/api/approve",
            json=approval_body(),
            headers=auth_headers(PAUL_ID)
        )

        assert response.status_code == 202

        mock_complete.assert_called_once_with(
            CONVERSATION_ID,
            APPROVAL_ID,
            "approved"
        )

        mock_register.assert_called_once_with(
            CONVERSATION_ID,
            next_approval_id
        )


# Test 12: Database registration failure
def test_database_registration_failure(client):

    with (
        patch(
            "app.create_conversation",
            return_value=CONVERSATION_ID
        ),

        patch(
            "app.register_conversation",
            side_effect=RuntimeError(
                "Database unavailable"
            )
        ),

        patch("app.ask_agent") as mock_agent
    ):

        response = client.post(
            "/api/chat",
            json={"message": "Troubleshoot my VPN."},
            headers=auth_headers(PAUL_ID)
        )

        assert response.status_code == 500

        mock_agent.assert_not_called()


# Test 13: Foundry approval failure
def test_foundry_approval_failure(client):

    with (
        patch(
            "app.verify_conversation_owner",
            return_value=True
        ),

        patch(
            "app.claim_approval",
            return_value=True
        ),

        patch(
            "app.approve_mcp",
            side_effect=RuntimeError(
                "Foundry unavailable"
            )
        ),

        patch(
            "app.complete_approval",
            return_value=True
        ) as mock_complete
    ):

        response = client.post(
            "/api/approve",
            json=approval_body(),
            headers=auth_headers(PAUL_ID)
        )

        assert response.status_code == 500

        mock_complete.assert_called_once_with(
            CONVERSATION_ID,
            APPROVAL_ID,
            "failed"
        )


# Test 14: Handle OAuth consent requests
def test_oauth_consent_required(client):

    consent_response = {
        "status": "authentication_required",
        "message": "Open the consent link and sign in.",
        "consent_link": "https://example.com/consent",
        "conversation_id": CONVERSATION_ID,
        "response_id": "resp_test_003"
    }

    with (
        patch(
            "app.create_conversation",
            return_value=CONVERSATION_ID
        ),

        patch("app.register_conversation"),

        patch(
            "app.ask_agent",
            return_value=consent_response
        ),

        patch(
            "app.register_approval"
        ) as mock_register
    ):

        response = client.post(
            "/api/chat",
            json={"message": "Retrieve my Outlook email."},
            headers=auth_headers(PAUL_ID)
        )

        assert response.status_code == 200

        assert response.get_json()["status"] == (
            "authentication_required"
        )

        assert response.get_json()["consent_link"] == (
            consent_response["consent_link"]
        )

        mock_register.assert_not_called()


# Test 15: Register multiple pending MCP approvals
def test_multiple_mcp_approvals(client):

    result = approval_response()

    result["approval_requests"].append({
        "id": "mcpr_test_002",
        "type": "mcp_approval_request"
    })

    with (
        patch(
            "app.create_conversation",
            return_value=CONVERSATION_ID
        ),

        patch("app.register_conversation"),

        patch(
            "app.ask_agent",
            return_value=result
        ),

        patch(
            "app.register_approval"
        ) as mock_register
    ):

        response = client.post(
            "/api/chat",
            json={
                "message": "Retrieve my Outlook and Teams information."
            },
            headers=auth_headers(PAUL_ID)
        )

        assert response.status_code == 202

        assert mock_register.call_count == 2

        mock_register.assert_any_call(
            CONVERSATION_ID,
            APPROVAL_ID
        )

        mock_register.assert_any_call(
            CONVERSATION_ID,
            "mcpr_test_002"
        )

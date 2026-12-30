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


# Generate RSA keys for simulated JWT access tokens
PRIVATE_KEY = rsa.generate_private_key(
    public_exponent=65537,
    key_size=2048
)

PUBLIC_KEY = PRIVATE_KEY.public_key()


# Test identifiers
USER_ID = "11111111-1111-4111-8111-111111111111"
CONVERSATION_ID = "test-conversation"
APPROVAL_ID = "test-approval"


# Flask test client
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


# Generate a simulated Entra ID access token
def create_token(overrides=None, signing_key=None):

    now = int(time.time())

    claims = {
        "aud": entra_api_client_id,
        "iss": entra_issuer,
        "tid": entra_tenant_id,
        "azp": entra_client_id,
        "oid": USER_ID,
        "scp": "access_as_user",
        "roles": [analyst_role],
        "ver": "2.0",
        "iat": now,
        "nbf": now,
        "exp": now + 3600
    }

    if overrides:
        claims.update(overrides)

    return jwt.encode(
        claims,
        signing_key or PRIVATE_KEY,
        algorithm="RS256",
        headers={"kid": "test-key"}
    )


# Construct the HTTP Authorization header
def auth_headers(token):

    return {
        "Authorization": f"Bearer {token}"
    }


# --------------------------------------------------
# 1. Missing access token
# --------------------------------------------------

def test_missing_token(client):

    with patch("app.ask_agent") as mock_agent:

        response = client.post(
            "/api/chat",
            json={"message": "Test question"}
        )

        assert response.status_code == 401

        mock_agent.assert_not_called()


# --------------------------------------------------
# 2. Invalid access token
# --------------------------------------------------

def test_invalid_token(client):

    with patch("app.ask_agent") as mock_agent:

        response = client.post(
            "/api/chat",
            headers=auth_headers("invalid-token"),
            json={"message": "Test question"}
        )

        assert response.status_code == 401

        mock_agent.assert_not_called()


# --------------------------------------------------
# 3. Expired access token
# --------------------------------------------------

def test_expired_token(client):

    now = int(time.time())

    token = create_token(
        overrides={
            "iat": now - 7200,
            "nbf": now - 7200,
            "exp": now - 3600
        }
    )

    with patch("app.ask_agent") as mock_agent:

        response = client.post(
            "/api/chat",
            headers=auth_headers(token),
            json={"message": "Test question"}
        )

        assert response.status_code == 401

        mock_agent.assert_not_called()


# --------------------------------------------------
# 4. Invalid JWT signature
# --------------------------------------------------

def test_invalid_signature(client):

    invalid_private_key = rsa.generate_private_key(
        public_exponent=65537,
        key_size=2048
    )

    token = create_token(
        signing_key=invalid_private_key
    )

    with patch("app.ask_agent") as mock_agent:

        response = client.post(
            "/api/chat",
            headers=auth_headers(token),
            json={"message": "Test question"}
        )

        assert response.status_code == 401

        mock_agent.assert_not_called()


# --------------------------------------------------
# 5. Invalid token audience
# --------------------------------------------------

def test_invalid_audience(client):

    token = create_token(
        overrides={
            "aud": "invalid-api-client-id"
        }
    )

    with patch("app.ask_agent") as mock_agent:

        response = client.post(
            "/api/chat",
            headers=auth_headers(token),
            json={"message": "Test question"}
        )

        assert response.status_code == 401

        mock_agent.assert_not_called()


# --------------------------------------------------
# 6. Invalid token issuer
# --------------------------------------------------

def test_invalid_issuer(client):

    token = create_token(
        overrides={
            "iss": "https://invalid-issuer.example.com/v2.0"
        }
    )

    with patch("app.ask_agent") as mock_agent:

        response = client.post(
            "/api/chat",
            headers=auth_headers(token),
            json={"message": "Test question"}
        )

        assert response.status_code == 401

        mock_agent.assert_not_called()


# --------------------------------------------------
# 7. Invalid tenant
# --------------------------------------------------

def test_invalid_tenant(client):

    token = create_token(
        overrides={
            "tid": "22222222-2222-4222-8222-222222222222"
        }
    )

    with patch("app.ask_agent") as mock_agent:

        response = client.post(
            "/api/chat",
            headers=auth_headers(token),
            json={"message": "Test question"}
        )

        assert response.status_code == 401

        mock_agent.assert_not_called()


# --------------------------------------------------
# 8. Unauthorised client application
# --------------------------------------------------

def test_unauthorised_client(client):

    token = create_token(
        overrides={
            "azp": "unauthorised-client-id"
        }
    )

    with patch("app.ask_agent") as mock_agent:

        response = client.post(
            "/api/chat",
            headers=auth_headers(token),
            json={"message": "Test question"}
        )

        assert response.status_code == 403

        mock_agent.assert_not_called()


# --------------------------------------------------
# 9. Missing required delegated scope
# --------------------------------------------------

def test_missing_scope(client):

    token = create_token(
        overrides={
            "scp": ""
        }
    )

    with patch("app.ask_agent") as mock_agent:

        response = client.post(
            "/api/chat",
            headers=auth_headers(token),
            json={"message": "Test question"}
        )

        assert response.status_code == 403

        mock_agent.assert_not_called()


# --------------------------------------------------
# 10. Missing IT Support Analyst role
# --------------------------------------------------

def test_missing_analyst_role(client):

    token = create_token(
        overrides={
            "roles": []
        }
    )

    with patch("app.ask_agent") as mock_agent:

        response = client.post(
            "/api/chat",
            headers=auth_headers(token),
            json={"message": "Test question"}
        )

        assert response.status_code == 403

        mock_agent.assert_not_called()


# --------------------------------------------------
# 11. Successful authenticated chat request
# --------------------------------------------------

def test_authenticated_chat(client):

    token = create_token()

    mock_result = {
        "status": "completed",
        "conversation_id": CONVERSATION_ID,
        "response_id": "test-response",
        "response": "Check your VPN configuration."
    }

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
            return_value=mock_result
        ) as mock_agent
    ):

        response = client.post(
            "/api/chat",
            headers=auth_headers(token),
            json={
                "message": "My VPN keeps disconnecting."
            }
        )

        assert response.status_code == 200
        assert response.get_json() == mock_result

        mock_create.assert_called_once_with()

        mock_register.assert_called_once_with(
            CONVERSATION_ID,
            USER_ID,
            entra_tenant_id
        )

        mock_agent.assert_called_once_with(
            "My VPN keeps disconnecting.",
            CONVERSATION_ID
        )


# --------------------------------------------------
# 12. Unauthenticated MCP approval
# --------------------------------------------------

def test_unauthenticated_mcp_approval(client):

    with (
        patch(
            "app.verify_conversation_owner"
        ) as mock_verify,

        patch(
            "app.claim_approval"
        ) as mock_claim,

        patch(
            "app.approve_mcp"
        ) as mock_approve
    ):

        response = client.post(
            "/api/approve",
            json={
                "conversation_id": CONVERSATION_ID,
                "approval_request_id": APPROVAL_ID,
                "approve": True
            }
        )

        assert response.status_code == 401

        mock_verify.assert_not_called()
        mock_claim.assert_not_called()
        mock_approve.assert_not_called()


# --------------------------------------------------
# 13. Successful authenticated MCP approval
# --------------------------------------------------

def test_authenticated_mcp_approval(client):

    token = create_token()

    mock_result = {
        "status": "completed",
        "conversation_id": CONVERSATION_ID,
        "response_id": "test-response",
        "response": "Outlook email successfully retrieved."
    }

    with (
        patch(
            "app.verify_conversation_owner",
            return_value=True
        ) as mock_verify,

        patch(
            "app.claim_approval",
            return_value=True
        ) as mock_claim,

        patch(
            "app.complete_approval",
            return_value=True
        ) as mock_complete,

        patch(
            "app.approve_mcp",
            return_value=mock_result
        ) as mock_approve
    ):

        response = client.post(
            "/api/approve",
            headers=auth_headers(token),
            json={
                "conversation_id": CONVERSATION_ID,
                "approval_request_id": APPROVAL_ID,
                "approve": True
            }
        )

        assert response.status_code == 200
        assert response.get_json() == mock_result

        mock_verify.assert_called_once_with(
            CONVERSATION_ID,
            USER_ID,
            entra_tenant_id
        )

        mock_claim.assert_called_once_with(
            CONVERSATION_ID,
            APPROVAL_ID,
            USER_ID,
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


# --------------------------------------------------
# 14. Authenticated MCP approval required
# --------------------------------------------------

def test_mcp_approval_required(client):

    token = create_token()

    mock_result = {
        "status": "approval_required",
        "conversation_id": CONVERSATION_ID,
        "response_id": "test-response",
        "approval_requests": [
            {
                "id": APPROVAL_ID,
                "type": "mcp_approval_request"
            }
        ]
    }

    with (
        patch(
            "app.create_conversation",
            return_value=CONVERSATION_ID
        ) as mock_create,

        patch(
            "app.register_conversation"
        ) as mock_register_conversation,

        patch(
            "app.register_approval"
        ) as mock_register_approval,

        patch(
            "app.ask_agent",
            return_value=mock_result
        ) as mock_agent
    ):

        response = client.post(
            "/api/chat",
            headers=auth_headers(token),
            json={
                "message": "Retrieve my Outlook emails."
            }
        )

        assert response.status_code == 202
        assert response.get_json() == mock_result

        mock_create.assert_called_once_with()

        mock_register_conversation.assert_called_once_with(
            CONVERSATION_ID,
            USER_ID,
            entra_tenant_id
        )

        mock_agent.assert_called_once_with(
            "Retrieve my Outlook emails.",
            CONVERSATION_ID
        )

        mock_register_approval.assert_called_once_with(
            CONVERSATION_ID,
            APPROVAL_ID
        )
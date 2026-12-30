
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


# Generate RSA keys for local JWT testing
PRIVATE_KEY = rsa.generate_private_key(
    public_exponent=65537,
    key_size=2048
)

PUBLIC_KEY = PRIVATE_KEY.public_key()


# Flask test client
@pytest.fixture
def client():

    app.config["TESTING"] = True

    with app.test_client() as client:
        yield client


# Mock Microsoft's JWKS signing key retrieval
@pytest.fixture(autouse=True)
def mock_jwks():

    with patch(
        "services.auth_service.jwks_client.get_signing_key_from_jwt",
        return_value=SimpleNamespace(key=PUBLIC_KEY)
    ):
        yield


# Generate a signed test JWT
def create_token(overrides=None, signing_key=None):

    now = int(time.time())

    claims = {
        "aud": entra_api_client_id,
        "iss": entra_issuer,
        "tid": entra_tenant_id,
        "azp": entra_client_id,
        "oid": "11111111-1111-4111-8111-111111111111",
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


# Construct the Authorization header
def auth_headers(token):

    return {
        "Authorization": f"Bearer {token}"
    }


# Test 1: Missing access token
def test_missing_token(client):

    response = client.post(
        "/api/chat",
        json={"message": "Test authentication"}
    )

    assert response.status_code == 401


# Test 2: Invalid access token
def test_invalid_token(client):

    response = client.post(
        "/api/chat",
        headers=auth_headers("invalid-token"),
        json={"message": "Test authentication"}
    )

    assert response.status_code == 401


# Test 3: Expired access token
def test_expired_token(client):

    now = int(time.time())

    token = create_token({
        "iat": now - 7200,
        "nbf": now - 7200,
        "exp": now - 3600
    })

    response = client.post(
        "/api/chat",
        headers=auth_headers(token),
        json={"message": "Test authentication"}
    )

    assert response.status_code == 401


# Test 4: Invalid digital signature
def test_invalid_signature(client):

    wrong_key = rsa.generate_private_key(
        public_exponent=65537,
        key_size=2048
    )

    token = create_token(signing_key=wrong_key)

    response = client.post(
        "/api/chat",
        headers=auth_headers(token),
        json={"message": "Test authentication"}
    )

    assert response.status_code == 401


# Test 5: Incorrect audience
def test_invalid_audience(client):

    token = create_token({
        "aud": "incorrect-api-client-id"
    })

    response = client.post(
        "/api/chat",
        headers=auth_headers(token),
        json={"message": "Test authentication"}
    )

    assert response.status_code == 401


# Test 6: Incorrect issuer
def test_invalid_issuer(client):

    token = create_token({
        "iss": "https://invalid-issuer.example.com"
    })

    response = client.post(
        "/api/chat",
        headers=auth_headers(token),
        json={"message": "Test authentication"}
    )

    assert response.status_code == 401


# Test 7: Incorrect tenant
def test_invalid_tenant(client):

    token = create_token({
        "tid": "incorrect-tenant-id"
    })

    response = client.post(
        "/api/chat",
        headers=auth_headers(token),
        json={"message": "Test authentication"}
    )

    assert response.status_code == 401


# Test 8: Unauthorised client application
def test_unauthorised_client(client):

    token = create_token({
        "azp": "incorrect-client-id"
    })

    response = client.post(
        "/api/chat",
        headers=auth_headers(token),
        json={"message": "Test authentication"}
    )

    assert response.status_code == 403


# Test 9: Missing required delegated scope
def test_missing_scope(client):

    token = create_token({
        "scp": ""
    })

    response = client.post(
        "/api/chat",
        headers=auth_headers(token),
        json={"message": "Test authentication"}
    )

    assert response.status_code == 403


# Test 10: Missing analyst role
def test_missing_analyst_role(client):

    token = create_token({
        "roles": []
    })

    response = client.post(
        "/api/chat",
        headers=auth_headers(token),
        json={"message": "Test authentication"}
    )

    assert response.status_code == 403


# Test 11: Successful authenticated chat
def test_authenticated_chat(client):

    token = create_token()

    mock_result = {
        "status": "completed",
        "response": "Check your VPN configuration."
    }

    with patch(
        "app.ask_agent",
        return_value=mock_result
    ) as mock_agent:

        response = client.post(
            "/api/chat",
            headers=auth_headers(token),
            json={
                "message": "My VPN keeps disconnecting."
            }
        )

        assert response.status_code == 200
        assert response.get_json() == mock_result

        mock_agent.assert_called_once_with(
            "My VPN keeps disconnecting."
        )


# Test 12: MCP approval without authentication
def test_unauthenticated_mcp_approval(client):

    with patch("app.approve_mcp") as mock_approve:

        response = client.post(
            "/api/approve",
            json={
                "conversation_id": "test-conversation",
                "approval_request_id": "test-approval",
                "approve": True
            }
        )

        assert response.status_code == 401
        mock_approve.assert_not_called()


# Test 13: Successful authenticated MCP approval
def test_authenticated_mcp_approval(client):

    token = create_token()

    mock_result = {
        "status": "completed",
        "response": "Outlook email successfully retrieved."
    }

    with patch(
        "app.approve_mcp",
        return_value=mock_result
    ) as mock_approve:

        response = client.post(
            "/api/approve",
            headers=auth_headers(token),
            json={
                "conversation_id": "test-conversation",
                "approval_request_id": "test-approval",
                "approve": True
            }
        )

        assert response.status_code == 200
        assert response.get_json() == mock_result

        mock_approve.assert_called_once_with(
            "test-conversation",
            "test-approval",
            True
        )


# Test 14: Authenticated MCP approval required
def test_mcp_approval_required(client):

    token = create_token()

    mock_result = {
        "status": "approval_required",
        "conversation_id": "test-conversation",
        "approval_request_id": "test-approval"
    }

    with patch(
        "app.ask_agent",
        return_value=mock_result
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

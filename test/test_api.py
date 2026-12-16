from unittest.mock import patch
from app import app


def test_rag_response():
    with app.test_client() as client:
        with patch("app.ask_agent") as mock_agent:
            mock_agent.return_value = {uv pip install pytest
                "status": "completed",
                "conversation_id": "conv_test",
                "response_id": "resp_test",
                "response": "Restart the VPN client."
            }

            response = client.post(
                "/api/chat",
                json={"message": "How do I fix VPN issues?"}
            )

            assert response.status_code == 200
            assert response.json["status"] == "completed"


def test_mcp_approval_required():
    with app.test_client() as client:
        with patch("app.ask_agent") as mock_agent:
            mock_agent.return_value = {
                "status": "approval_required",
                "conversation_id": "conv_test",
                "response_id": "resp_test",
                "approval_requests": [
                    {"id": "mcpr_test"}
                ]
            }

            response = client.post(
                "/api/chat",
                json={"message": "Search my OneDrive."}
            )

            assert response.status_code == 202
            assert response.json["status"] == "approval_required"


def test_mcp_approval():
    with app.test_client() as client:
        with patch("app.approve_mcp") as mock_approve:
            mock_approve.return_value = {
                "status": "completed",
                "response": "Document retrieved."
            }

            response = client.post(
                "/api/approve",
                json={
                    "conversation_id": "conv_test",
                    "approval_request_id": "mcpr_test",
                    "approve": True
                }
            )

            assert response.status_code == 200

            mock_approve.assert_called_once_with(
                "conv_test", "mcpr_test", True
            )


def test_mcp_rejection():
    with app.test_client() as client:
        with patch("app.approve_mcp") as mock_approve:
            mock_approve.return_value = {
                "status": "completed",
                "response": "Tool invocation rejected."
            }

            response = client.post(
                "/api/approve",
                json={
                    "conversation_id": "conv_test",
                    "approval_request_id": "mcpr_test",
                    "approve": False
                }
            )

            assert response.status_code == 200

            mock_approve.assert_called_once_with(
                "conv_test", "mcpr_test", False
            )


def test_empty_message():
    with app.test_client() as client:
        response = client.post(
            "/api/chat",
            json={"message": ""}
        )

        assert response.status_code == 400


def test_invalid_approval():
    with app.test_client() as client:
        response = client.post(
            "/api/approve",
            json={
                "conversation_id": "conv_test",
                "approval_request_id": "mcpr_test",
                "approve": "yes"
            }
        )

        assert response.status_code == 400


def test_missing_approval_id():
    with app.test_client() as client:
        response = client.post(
            "/api/approve",
            json={
                "conversation_id": "conv_test",
                "approve": True
            }
        )

        assert response.status_code == 400


def test_agent_failure():
    with app.test_client() as client:
        with patch("app.ask_agent") as mock_agent:
            mock_agent.side_effect = Exception("Agent error")

            response = client.post(
                "/api/chat",
                json={"message": "Test question"}
            )

            assert response.status_code == 500

from flask import Flask, request, jsonify, g

from services.agent_service import (
    create_conversation,
    ask_agent,
    approve_mcp
)

from services.auth_service import require_auth

from services.conversation_service import (
    register_conversation,
    verify_conversation_owner,
    register_approval,
    claim_approval,
    complete_approval
)

from config import analyst_role

app = Flask(__name__)

# health check endpoint
@app.route("/api/health", methods=["GET"])
def health():
    return jsonify({
        "status": "healthy",
        "service": "IT Helpdesk AI Agent API"
    }), 200

# Register pending MCP approval requests
def register_pending_approvals(result):

    if result["status"] == "approval_required":

        for approval in result["approval_requests"]:

            register_approval(
                result["conversation_id"],
                approval["id"]
            )


# Agent Chat Endpoint
@app.route("/api/chat", methods=["POST"])
@require_auth(analyst_role)
def chat():

    data = request.get_json(silent=True)

    if not isinstance(data, dict):
        return jsonify({
            "error": "A valid JSON object is required."
        }), 400

    user_message = data.get("message")
    conversation_id = data.get("conversation_id")

    if not isinstance(user_message, str) or not user_message.strip():
        return jsonify({
            "error": "The message field is required."
        }), 400

    if "conversation_id" in data:
        if (
            not isinstance(conversation_id, str)
            or not conversation_id.strip()
            or len(conversation_id) > 255
        ):
            return jsonify({
                "error": "Invalid conversation_id."
            }), 400

    # Retrieve authenticated user identity
    user_object_id = g.user["oid"]
    tenant_id = g.user["tid"]

    try:

        # Create and register a new conversation
        if conversation_id is None:

            conversation_id = create_conversation()

            register_conversation(
                conversation_id,
                user_object_id,
                tenant_id
            )

        # Verify ownership of an existing conversation
        else:

            if not verify_conversation_owner(
                conversation_id,
                user_object_id,
                tenant_id
            ):
                return jsonify({
                    "error": "Access denied to this conversation."
                }), 403

        # Submit the message to the Foundry agent
        result = ask_agent(
            user_message.strip(),
            conversation_id
        )

        # Register pending MCP approvals
        register_pending_approvals(result)

        if result["status"] == "approval_required":
            return jsonify(result), 202

        return jsonify(result), 200

    except Exception:

        app.logger.exception("Foundry agent request failed")

        return jsonify({
            "status": "error",
            "error": "Unable to process the agent request."
        }), 500


# MCP Approval Endpoint
@app.route("/api/approve", methods=["POST"])
@require_auth(analyst_role)
def approve():

    data = request.get_json(silent=True)

    if not isinstance(data, dict):
        return jsonify({
            "error": "A valid JSON object is required."
        }), 400

    conversation_id = data.get("conversation_id")
    approval_request_id = data.get("approval_request_id")
    approval_decision = data.get("approve")

    if (
        not isinstance(conversation_id, str)
        or not conversation_id.strip()
        or len(conversation_id) > 255
    ):
        return jsonify({
            "error": "Invalid conversation_id."
        }), 400

    if (
        not isinstance(approval_request_id, str)
        or not approval_request_id.strip()
        or len(approval_request_id) > 255
    ):
        return jsonify({
            "error": "Invalid approval_request_id."
        }), 400

    if not isinstance(approval_decision, bool):
        return jsonify({
            "error": "The approve field must be true or false."
        }), 400

    # Retrieve authenticated user identity
    user_object_id = g.user["oid"]
    tenant_id = g.user["tid"]

    approval_claimed = False

    try:

        # Verify conversation ownership
        if not verify_conversation_owner(
            conversation_id,
            user_object_id,
            tenant_id
        ):
            return jsonify({
                "error": "Access denied to this conversation."
            }), 403

        # Atomically claim the pending approval
        approval_claimed = claim_approval(
            conversation_id,
            approval_request_id,
            user_object_id,
            tenant_id
        )

        if not approval_claimed:
            return jsonify({
                "error": "Approval is invalid or no longer pending."
            }), 409

        # Submit the approval decision to Foundry
        result = approve_mcp(
            conversation_id,
            approval_request_id,
            approval_decision
        )

        # Determine the approval status
        if result["status"] in ("completed", "approval_required"):
            final_status = (
                "approved" if approval_decision else "rejected"
            )
        else:
            final_status = "failed"

        # Update approval status in Azure SQL
        if not complete_approval(
            conversation_id,
            approval_request_id,
            final_status
        ):
            raise RuntimeError("Unable to update approval status.")

        approval_claimed = False

        # Register any subsequent MCP approval requests
        register_pending_approvals(result)

        if result["status"] == "approval_required":
            return jsonify(result), 202

        return jsonify(result), 200

    except Exception:

        if approval_claimed:
            try:
                complete_approval(
                    conversation_id,
                    approval_request_id,
                    "failed"
                )
            except Exception:
                app.logger.exception(
                    "Unable to update failed approval status"
                )

        app.logger.exception("MCP approval request failed")

        return jsonify({
            "status": "error",
            "error": "Unable to process the MCP approval."
        }), 500


# Run Flask Application
if __name__ == "__main__":

    app.run(
        host="127.0.0.1",
        port=5000,
        debug=False
    )

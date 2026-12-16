from flask import Flask, request, jsonify

from services.agent_service import ask_agent, approve_mcp

app = Flask(__name__)


# Agent Chat Endpoint
@app.route("/api/chat", methods=["POST"])
def chat():

    data = request.get_json(silent=True)

    if not isinstance(data, dict):
        return jsonify({
            "error": "A valid JSON object is required."
        }), 400

    user_message = data.get("message")

    if not isinstance(user_message, str) or not user_message.strip():
        return jsonify({
            "error": "The message field is required."
        }), 400

    try:

        result = ask_agent(user_message.strip())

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
def approve():

    data = request.get_json(silent=True)

    if not isinstance(data, dict):
        return jsonify({
            "error": "A valid JSON object is required."
        }), 400

    conversation_id = data.get("conversation_id")
    approval_request_id = data.get("approval_request_id")
    approval_decision = data.get("approve")

    if not isinstance(conversation_id, str) or not conversation_id.strip():
        return jsonify({
            "error": "The conversation_id field is required."
        }), 400

    if not isinstance(approval_request_id, str) or not approval_request_id.strip():
        return jsonify({
            "error": "The approval_request_id field is required."
        }), 400

    if not isinstance(approval_decision, bool):
        return jsonify({
            "error": "The approve field must be true or false."
        }), 400

    try:

        result = approve_mcp(
            conversation_id,
            approval_request_id,
            approval_decision
        )

        if result["status"] == "approval_required":
            return jsonify(result), 202

        return jsonify(result), 200

    except Exception:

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
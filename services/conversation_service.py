
from contextlib import closing

from services.database_service import get_db_connection


def register_conversation(conversation_id, user_object_id, tenant_id):
    """Associate a new conversation with an authenticated user."""

    query = """
        INSERT INTO dbo.Conversations
        (ConversationID, UserObjectID, TenantID)
        VALUES (?, ?, ?)
    """

    with closing(get_db_connection()) as conn:
        cursor = conn.cursor()

        cursor.execute(
            query,
            conversation_id,
            user_object_id,
            tenant_id
        )

        conn.commit()


def verify_conversation_owner(conversation_id, user_object_id, tenant_id):
    """Check whether a conversation belongs to the authenticated user."""

    query = """
        SELECT 1
        FROM dbo.Conversations
        WHERE ConversationID = ?
          AND UserObjectID = ?
          AND TenantID = ?
    """

    with closing(get_db_connection()) as conn:
        cursor = conn.cursor()

        cursor.execute(
            query,
            conversation_id,
            user_object_id,
            tenant_id
        )

        return cursor.fetchone() is not None


def register_approval(conversation_id, approval_request_id):
    """Register a pending MCP approval request."""

    query = """
        INSERT INTO dbo.MCPApprovals
        (ConversationID, ApprovalRequestID, Status)
        VALUES (?, ?, 'pending')
    """

    with closing(get_db_connection()) as conn:
        cursor = conn.cursor()

        cursor.execute(
            query,
            conversation_id,
            approval_request_id
        )

        conn.commit()


def claim_approval(
    conversation_id,
    approval_request_id,
    user_object_id,
    tenant_id
):
    """Atomically claim an approval owned by the authenticated user."""

    query = """
        UPDATE a
        SET Status = 'processing'
        FROM dbo.MCPApprovals AS a
        INNER JOIN dbo.Conversations AS c
            ON a.ConversationID = c.ConversationID
        WHERE a.ConversationID = ?
          AND a.ApprovalRequestID = ?
          AND c.UserObjectID = ?
          AND c.TenantID = ?
          AND a.Status = 'pending'
    """

    with closing(get_db_connection()) as conn:
        cursor = conn.cursor()

        cursor.execute(
            query,
            conversation_id,
            approval_request_id,
            user_object_id,
            tenant_id
        )

        claimed = cursor.rowcount == 1

        conn.commit()

        return claimed


def complete_approval(
    conversation_id,
    approval_request_id,
    status
):
    """Update the final status of a claimed MCP approval."""

    if status not in ("approved", "rejected", "failed"):
        raise ValueError("Invalid approval status")

    query = """
        UPDATE dbo.MCPApprovals
        SET Status = ?,
            ProcessedAt = SYSUTCDATETIME()
        WHERE ConversationID = ?
          AND ApprovalRequestID = ?
          AND Status = 'processing'
    """

    with closing(get_db_connection()) as conn:
        cursor = conn.cursor()

        cursor.execute(
            query,
            status,
            conversation_id,
            approval_request_id
        )

        updated = cursor.rowcount == 1

        conn.commit()

        return updated


from functools import wraps

import jwt
from jwt import PyJWKClient
from flask import request, jsonify, g

from config import entra_tenant_id, entra_api_client_id, entra_client_id, required_scope, entra_issuer, entra_jwks_url

# Expected token issuer
#entra_issuer = f"https://login.microsoftonline.com/{entra_tenant_id}/v2.0"

# Microsoft public signing keys endpoint
#entra_jwks_url = f"https://login.microsoftonline.com/{entra_tenant_id}/discovery/v2.0/keys"

jwks_client = PyJWKClient(
    entra_jwks_url,
    cache_jwk_set=True,
    lifespan=300,
    timeout=5
)


def validate_token(token):
    """Validate an Entra ID JWT access token."""
    #Retrieve Microsoft's public key
    signing_key = jwks_client.get_signing_key_from_jwt(
        token
    )
    # Validate the JWT
    claims = jwt.decode(
        token,
        signing_key.key,
        algorithms=["RS256"],
        audience=entra_api_client_id,
        issuer=entra_issuer,
        options={
            "require": [
                "exp",
                "iat",
                "nbf",
                "iss",
                "aud",
                "tid",
                "oid"
            ]
        }
    )
   
    if claims.get("tid") != entra_tenant_id:
        raise jwt.InvalidTokenError("Invalid tenant")

    if claims.get("ver") != "2.0":
        raise jwt.InvalidTokenError("Invalid token version")

    return claims

# when this decorator is used, the function can pass arbitrary number 
# of positional argaments(roles)
def require_auth(*required_roles):
    """Enforce authentication and authorisation."""

    def decorator(func):

        @wraps(func)
        def wrapper(*args, **kwargs):

            auth_header = request.headers.get(
                "Authorization", ""
            )

            parts = auth_header.split()

            if (
                len(parts) != 2
                or parts[0].lower() != "bearer"
            ):
                return jsonify({
                    "error": "Missing or invalid Bearer token"
                }), 401, {
                    "WWW-Authenticate": "Bearer"
                }

            token = parts[1]

            # Authentication
            try:
                claims = validate_token(token)

            except jwt.ExpiredSignatureError:
                return jsonify({
                    "error": "Access token has expired"
                }), 401, {
                    "WWW-Authenticate": 'Bearer error="invalid_token"'
                }

            except jwt.exceptions.PyJWKClientConnectionError:
                return jsonify({
                    "error": "Authentication service unavailable"
                }), 503

            except jwt.PyJWTError:
                return jsonify({
                    "error": "Invalid access token"
                }), 401, {
                    "WWW-Authenticate": 'Bearer error="invalid_token"'
                }

            # Validate calling client
            if claims.get("azp") != entra_client_id:
                return jsonify({
                    "error": "Unauthorised client application"
                }), 403

            # Validate delegated permission
            scopes = claims.get("scp", "").split()

            if required_scope not in scopes:
                return jsonify({
                    "error": "Required scope is missing"
                }), 403

            # Role-based authorisation
            user_roles = claims.get("roles", [])

            if required_roles and not any(
                role in user_roles
                for role in required_roles
            ):
                return jsonify({
                    "error": "Insufficient permissions"
                }), 403

            # Store authenticated user information
            g.user = claims

            return func(*args, **kwargs)# executes the original Flask endpoint

        return wrapper

    return decorator

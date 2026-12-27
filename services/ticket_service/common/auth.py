
"""Stateless JWT auth and service-token authentication."""

import hmac

import jwt
from django.conf import settings
from rest_framework.authentication import (
    BaseAuthentication,
    get_authorization_header,
)
from rest_framework.exceptions import AuthenticationFailed
from rest_framework.permissions import BasePermission

from drf_spectacular.extensions import OpenApiAuthenticationExtension


class JWTAuthenticationScheme(OpenApiAuthenticationExtension):
    target_class = "common.auth.JWTAuthentication"
    name = "BearerAuth"

    def get_security_definition(self, auto_schema):
        return {
            "type": "http",
            "scheme": "bearer",
            "bearerFormat": "JWT",
        }


def normalize_role(role):
    return str(role or "").strip().lower().replace(" ", "_").replace("-", "_")


class TokenUser:
    is_authenticated = True

    def __init__(self, user_id, role, email):
        self.id, self.role, self.email = user_id, role, email


class JWTAuthentication(BaseAuthentication):
    def authenticate(self, request):
        parts = get_authorization_header(request).split()

        if not parts or parts[0].lower() != b"bearer":
            return None

        if len(parts) != 2:
            raise AuthenticationFailed("Malformed Authorization header.")

        try:
            claims = jwt.decode(
                parts[1],
                settings.JWT_SIGNING_KEY,
                algorithms=["HS256"],
                options={"require": ["exp"]},
            )
        except jwt.PyJWTError:
            raise AuthenticationFailed("Invalid or expired token.")

        if claims.get("token_type", "access") != "access":
            raise AuthenticationFailed(
                "An access token is required."
            )

        user_id = claims.get(settings.JWT_USER_ID_CLAIM)

        if not user_id:
            raise AuthenticationFailed("Token has no user id.")

        user = TokenUser(
            str(user_id),
            normalize_role(claims.get(settings.JWT_ROLE_CLAIM)),
            claims.get("email", ""),
        )

        return user, None

    def authenticate_header(self, request):
        return "Bearer"


def has_service_token(request):
    supplied = request.headers.get("X-Service-Token", "")
    return hmac.compare_digest(
        supplied.encode(),
        settings.SERVICE_TOKEN.encode(),
    )


class IsService(BasePermission):
    message = "Service credentials required."

    def has_permission(self, request, view):
        return has_service_token(request)


def HasRole(*roles):
    class _HasRole(BasePermission):
        message = "Your role is not allowed to do this."

        def has_permission(self, request, view):
            user = request.user
            return bool(
                user
                and user.is_authenticated
                and user.role in roles
            )

    return _HasRole

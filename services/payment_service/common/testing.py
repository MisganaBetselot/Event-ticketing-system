import time
import uuid

import jwt
from django.conf import settings


def bearer(role, user_id=None, email=""):
    claims = {"user_id": str(user_id or uuid.uuid4()), "role": role, "email": email,
              "token_type": "access", "exp": int(time.time()) + 600}
    return {"HTTP_AUTHORIZATION": "Bearer " + jwt.encode(claims, settings.JWT_SIGNING_KEY, "HS256")}


def service():
    return {"HTTP_X_SERVICE_TOKEN": settings.SERVICE_TOKEN}

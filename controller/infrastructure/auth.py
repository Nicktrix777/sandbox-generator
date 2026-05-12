import os
import jwt
from fastapi import HTTPException, Security
from fastapi.security import HTTPBearer, HTTPAuthorizationCredentials
from pydantic import BaseModel

class UserIdentity(BaseModel):
    user_id: str
    role: str

security = HTTPBearer()

def get_jwt_secret() -> str:
    return os.environ.get("JWT_SECRET", "super-secret-default-key-change-me")

def require_auth(credentials: HTTPAuthorizationCredentials = Security(security)) -> UserIdentity:
    token = credentials.credentials
    try:
        payload = jwt.decode(token, get_jwt_secret(), algorithms=["HS256"])
        return UserIdentity(
            user_id=payload.get("sub", "unknown"),
            role=payload.get("role", "user")
        )
    except jwt.ExpiredSignatureError:
        raise HTTPException(status_code=401, detail="Token has expired")
    except jwt.InvalidTokenError as e:
        raise HTTPException(status_code=401, detail=f"Invalid token: {str(e)}")

"""FastAPI authentication and role-based authorization dependencies."""

from typing import Any
from fastapi import Depends, Header, HTTPException, status

from app.database import db_session
from app.security import decode_access_token


def get_current_user(authorization: str | None = Header(default=None)) -> dict[str, Any]:
    """Extract and validate the bearer token and return the active user record."""
    if not authorization or not authorization.startswith("Bearer "):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Authentication required. Please log in.",
        )

    token = authorization.split(" ", 1)[1].strip()
    payload = decode_access_token(token)
    if not payload:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid or expired session. Please log in again.",
        )

    with db_session() as conn:
        user = conn.execute(
            "SELECT id, name, email, role, department FROM users WHERE id = ?",
            (payload["sub"],),
        ).fetchone()

    if not user:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="User account no longer exists.",
        )

    return dict(user)


def require_admin(user: dict[str, Any] = Depends(get_current_user)) -> dict[str, Any]:
    """Restrict endpoint access to administrator accounts."""
    if user["role"] != "admin":
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Administrator privileges are required for this action.",
        )
    return user

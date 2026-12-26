import hmac

from fastapi import Header, HTTPException, Request

from app.core.config import get_settings
from app.core.ratelimit import SlidingWindowLimiter

_failures = SlidingWindowLimiter(5, 300.0)


def client_ip(request: Request) -> str:
    """Rightmost X-Forwarded-For entry (added by the platform proxy; leftmost can be spoofed)."""
    xff = request.headers.get("x-forwarded-for")
    if xff:
        return xff.split(",")[-1].strip()
    return request.client.host if request.client else "unknown"


def require_admin(request: Request, authorization: str | None = Header(default=None)) -> None:
    s = get_settings()
    if not s.admin_enabled:
        raise HTTPException(503, "Admin area disabled: set ADMIN_SECRET (>= 24 characters).")
    ip = client_ip(request)
    if _failures.count(ip) >= 5:
        raise HTTPException(429, "Too many failed attempts. Try again later.")
    token = authorization[7:] if authorization and authorization.startswith("Bearer ") else ""
    if not hmac.compare_digest(token.encode(), s.admin_secret.encode()):
        _failures.allow(ip)
        raise HTTPException(401, "Invalid credentials.")

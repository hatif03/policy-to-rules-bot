"""
FastAPI dependencies for authentication.

Provides:
- Current user extraction from request
- Authentication requirement decorators
- Role-based access control
"""

from dataclasses import dataclass
from typing import Any, Callable, Optional

from fastapi import Depends, HTTPException, Request, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer

from config import get_logger, settings
from models.auth import AuthProvider, UserRole
from services.auth.session import Session, get_session_manager

logger = get_logger(__name__)

# Security scheme
security = HTTPBearer(auto_error=False)


@dataclass
class CurrentUser:
    """Current authenticated user context."""
    
    user_id: str
    email: Optional[str]
    name: Optional[str]
    role: UserRole
    provider: AuthProvider
    session_id: str
    
    # Session reference for token access
    _session: Optional[Session] = None
    
    @property
    def is_admin(self) -> bool:
        """Check if user has admin role."""
        return self.role == UserRole.ADMIN
    
    @property
    def is_analyst(self) -> bool:
        """Check if user has analyst role or higher."""
        return self.role in (UserRole.ADMIN, UserRole.ANALYST)
    
    @property
    def access_token(self) -> Optional[str]:
        """Get the user's access token."""
        return self._session.access_token if self._session else None
    
    def has_role(self, role: UserRole) -> bool:
        """Check if user has at least the specified role."""
        role_hierarchy = {
            UserRole.VIEWER: 0,
            UserRole.ANALYST: 1,
            UserRole.ADMIN: 2,
        }
        return role_hierarchy.get(self.role, 0) >= role_hierarchy.get(role, 0)
    
    @classmethod
    def from_session(cls, session: Session) -> "CurrentUser":
        """Create CurrentUser from session."""
        return cls(
            user_id=session.user_id,
            email=session.email,
            name=session.name,
            role=session.role,
            provider=session.provider,
            session_id=session.session_id,
            _session=session,
        )


def _extract_session_id(request: Request) -> Optional[str]:
    """
    Extract session ID from request.
    
    Checks:
    1. Authorization header (Bearer token as session ID)
    2. Cookie
    3. Query parameter (for SSE/WebSocket)
    """
    # Check Authorization header
    auth_header = request.headers.get("Authorization", "")
    if auth_header.startswith("Bearer "):
        return auth_header[7:]
    
    # Check cookie
    session_cookie = request.cookies.get(settings.session_cookie_name)
    if session_cookie:
        return session_cookie
    
    # Check query parameter (for SSE/WebSocket)
    session_param = request.query_params.get("session_id")
    if session_param:
        return session_param
    
    return None


async def get_current_user(
    request: Request,
    credentials: Optional[HTTPAuthorizationCredentials] = Depends(security),
) -> Optional[CurrentUser]:
    """
    Get the current authenticated user if any.
    
    This dependency does NOT raise an exception if the user is not authenticated.
    Use `require_authenticated` for protected endpoints.
    
    Args:
        request: FastAPI request
        credentials: Optional HTTP Bearer credentials
        
    Returns:
        CurrentUser if authenticated, None otherwise
    """
    session_manager = get_session_manager()
    
    # Extract session ID from request
    session_id = _extract_session_id(request)
    
    if not session_id:
        return None
    
    # Validate session
    is_valid, session = session_manager.validate_session(session_id)
    
    if not is_valid or not session:
        return None
    
    # Create current user context
    user = CurrentUser.from_session(session)
    
    # Log access
    logger.debug(
        "User authenticated",
        user_id=user.user_id[:8] + "...",
        role=user.role.value,
        path=request.url.path,
    )
    
    return user


async def require_authenticated(
    request: Request,
    current_user: Optional[CurrentUser] = Depends(get_current_user),
) -> CurrentUser:
    """
    Require authentication for an endpoint.
    
    Raises HTTP 401 if user is not authenticated.
    
    Args:
        request: FastAPI request
        current_user: Optional current user from dependency
        
    Returns:
        CurrentUser (always present if no exception raised)
        
    Raises:
        HTTPException: 401 if not authenticated
    """
    if current_user is None:
        logger.warning(
            "Unauthorized access attempt",
            path=request.url.path,
            method=request.method,
            client_ip=request.client.host if request.client else None,
        )
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Authentication required",
            headers={"WWW-Authenticate": "Bearer"},
        )
    
    return current_user


def require_role(required_role: UserRole) -> Callable[[CurrentUser], CurrentUser]:
    """
    Create a dependency that requires a specific role.
    
    Usage:
        @router.get("/admin-only")
        async def admin_endpoint(
            user: CurrentUser = Depends(require_role(UserRole.ADMIN))
        ):
            ...
    
    Args:
        required_role: Minimum required role
        
    Returns:
        Dependency function
    """
    async def role_checker(
        request: Request,
        current_user: CurrentUser = Depends(require_authenticated),
    ) -> CurrentUser:
        if not current_user.has_role(required_role):
            logger.warning(
                "Forbidden access attempt",
                user_id=current_user.user_id[:8] + "...",
                user_role=current_user.role.value,
                required_role=required_role.value,
                path=request.url.path,
            )
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail=f"Requires {required_role.value} role or higher",
            )
        return current_user
    
    return role_checker


# Convenience dependencies for common role requirements
RequireAdmin = Depends(require_role(UserRole.ADMIN))
RequireAnalyst = Depends(require_role(UserRole.ANALYST))
RequireViewer = Depends(require_role(UserRole.VIEWER))


async def get_optional_user(
    current_user: Optional[CurrentUser] = Depends(get_current_user),
) -> Optional[CurrentUser]:
    """
    Get optional user for endpoints that work for both authenticated and anonymous users.
    
    Args:
        current_user: Optional current user from dependency
        
    Returns:
        CurrentUser if authenticated, None otherwise
    """
    return current_user


class RoleChecker:
    """
    Class-based role checker for more complex authorization scenarios.
    
    Usage:
        admin_only = RoleChecker(UserRole.ADMIN)
        
        @router.get("/admin")
        async def admin_endpoint(user: CurrentUser = Depends(admin_only)):
            ...
    """
    
    def __init__(
        self,
        required_role: UserRole,
        allow_higher: bool = True,
    ):
        """
        Initialize role checker.
        
        Args:
            required_role: Required role
            allow_higher: Whether to allow higher roles (default True)
        """
        self.required_role = required_role
        self.allow_higher = allow_higher
    
    async def __call__(
        self,
        request: Request,
        current_user: CurrentUser = Depends(require_authenticated),
    ) -> CurrentUser:
        """Check user has required role."""
        has_permission = (
            current_user.has_role(self.required_role)
            if self.allow_higher
            else current_user.role == self.required_role
        )
        
        if not has_permission:
            logger.warning(
                "Role check failed",
                user_id=current_user.user_id[:8] + "...",
                user_role=current_user.role.value,
                required_role=self.required_role.value,
                path=request.url.path,
            )
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail=f"Requires {self.required_role.value} role",
            )
        
        return current_user


# Pre-configured role checkers
AdminRequired = RoleChecker(UserRole.ADMIN)
AnalystRequired = RoleChecker(UserRole.ANALYST)
ViewerRequired = RoleChecker(UserRole.VIEWER)


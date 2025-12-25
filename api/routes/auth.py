"""
Authentication API routes.

Provides endpoints for:
- OIDC login flow
- SAML 2.0 SSO flow
- Session management
- User info
- Logout
"""

from datetime import datetime
from typing import Optional

from fastapi import APIRouter, Cookie, Depends, Form, HTTPException, Query, Request, Response, status
from pydantic import BaseModel, Field

from config import get_logger, settings
from models.auth import (
    AuthProvider,
    CallbackRequest,
    CallbackResponse,
    LoginRequest,
    LoginResponse,
    LogoutRequest,
    LogoutResponse,
    UserInfo,
    UserRole,
)
from services.auth import (
    CurrentUser,
    get_current_user,
    require_authenticated,
)
from services.auth.oidc import OIDCProvider, get_oidc_provider
from services.auth.saml import SAMLProvider, get_saml_provider
from services.auth.session import SessionManager, get_session_manager

logger = get_logger(__name__)

router = APIRouter(prefix="/auth", tags=["authentication"])


# =============================================================================
# Request/Response Models
# =============================================================================


class MeResponse(BaseModel):
    """Current user information response."""
    
    user_id: str = Field(..., description="User ID")
    email: Optional[str] = Field(None, description="User email")
    name: Optional[str] = Field(None, description="User name")
    role: str = Field(..., description="User role")
    provider: str = Field(..., description="Authentication provider")
    session_expires_at: datetime = Field(..., description="Session expiration time")


class SessionInfoResponse(BaseModel):
    """Session information response."""
    
    session_id: str = Field(..., description="Session ID (truncated)")
    created_at: datetime = Field(..., description="Session creation time")
    expires_at: datetime = Field(..., description="Session expiration time")
    last_activity: datetime = Field(..., description="Last activity time")
    is_active: bool = Field(..., description="Whether session is active")


class SessionsResponse(BaseModel):
    """User sessions list response."""
    
    sessions: list[SessionInfoResponse] = Field(..., description="List of sessions")
    total: int = Field(..., description="Total number of sessions")


# =============================================================================
# Login Endpoints
# =============================================================================


@router.post("/login", response_model=LoginResponse)
async def login(
    request: Request,
    login_request: LoginRequest,
    oidc_provider: OIDCProvider = Depends(get_oidc_provider),
) -> LoginResponse:
    """
    Initiate authentication flow.
    
    Returns an authorization URL to redirect the user for authentication.
    """
    if login_request.provider == AuthProvider.OIDC:
        if not settings.oidc_enabled:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="OIDC authentication is not enabled",
            )
        
        # Generate authorization URL
        auth_url, state, _ = await oidc_provider.get_authorization_url(
            state=login_request.state,
            redirect_uri=login_request.redirect_uri or settings.oidc_redirect_uri,
            scopes=login_request.scopes,
        )
        
        logger.info(
            "Login initiated",
            provider="oidc",
            state=state[:8] + "...",
        )
        
        return LoginResponse(
            authorization_url=auth_url,
            state=state,
        )
    
    elif login_request.provider == AuthProvider.SAML:
        if not settings.saml_enabled:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="SAML authentication is not enabled",
            )
        
        saml_provider = get_saml_provider()
        
        # Generate SAML login URL
        login_url, request_id = await saml_provider.get_login_url(
            relay_state=login_request.state,
        )
        
        logger.info(
            "SAML login initiated",
            request_id=request_id[:8] + "...",
        )
        
        return LoginResponse(
            authorization_url=login_url,
            state=request_id,
        )
    
    else:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Unsupported authentication provider: {login_request.provider}",
        )


@router.get("/callback")
async def callback(
    request: Request,
    response: Response,
    code: str = Query(..., description="Authorization code"),
    state: str = Query(..., description="State parameter"),
    oidc_provider: OIDCProvider = Depends(get_oidc_provider),
    session_manager: SessionManager = Depends(get_session_manager),
) -> CallbackResponse:
    """
    Handle OAuth2/OIDC callback.
    
    Exchanges the authorization code for tokens and creates a session.
    """
    try:
        # Exchange code for tokens
        token = await oidc_provider.exchange_code(code, state)
        
        # Get user info
        userinfo = await oidc_provider.get_userinfo(token.access_token)
        
        # Determine user role
        role = UserRole.VIEWER
        if userinfo.roles:
            role_mapping = {
                "admin": UserRole.ADMIN,
                "analyst": UserRole.ANALYST,
                "viewer": UserRole.VIEWER,
            }
            for r in userinfo.roles:
                if r.lower() in role_mapping:
                    role = role_mapping[r.lower()]
                    break
        
        # Create session
        session = session_manager.create_session(
            user_id=userinfo.sub,
            email=userinfo.email,
            name=userinfo.name or userinfo.preferred_username,
            role=role,
            provider=AuthProvider.OIDC,
            access_token=token.access_token,
            refresh_token=token.refresh_token,
            id_token=token.id_token,
            user_agent=request.headers.get("User-Agent"),
            ip_address=request.client.host if request.client else None,
        )
        
        # Set session cookie
        response.set_cookie(
            key=settings.session_cookie_name,
            value=session.session_id,
            httponly=True,
            secure=settings.app_env == "production",
            samesite="lax",
            max_age=settings.session_duration_hours * 3600,
        )
        
        logger.info(
            "User authenticated via OIDC",
            user_id=userinfo.sub[:8] + "...",
            role=role.value,
        )
        
        return CallbackResponse(
            session_id=session.session_id,
            user=UserInfo(
                sub=userinfo.sub,
                email=userinfo.email,
                name=userinfo.name,
                given_name=userinfo.given_name,
                family_name=userinfo.family_name,
                preferred_username=userinfo.preferred_username,
                picture=userinfo.picture,
                roles=userinfo.roles,
                groups=userinfo.groups,
            ),
            expires_at=session.expires_at,
        )
        
    except ValueError as e:
        logger.warning("Authentication callback failed", error=str(e))
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=str(e),
        )
    except RuntimeError as e:
        logger.error("Authentication callback error", error=str(e))
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Authentication failed",
        )


# =============================================================================
# SAML Endpoints
# =============================================================================


@router.post("/saml/acs")
async def saml_acs(
    request: Request,
    response: Response,
    SAMLResponse: str = Form(..., description="Base64-encoded SAML response"),
    RelayState: Optional[str] = Form(None, description="Relay state"),
    saml_provider: SAMLProvider = Depends(get_saml_provider),
    session_manager: SessionManager = Depends(get_session_manager),
) -> CallbackResponse:
    """
    SAML Assertion Consumer Service endpoint.
    
    Receives and processes SAML assertions from the Identity Provider.
    """
    try:
        # Parse SAML response
        assertion = saml_provider.parse_response(SAMLResponse)
        
        # Determine user role from assertion attributes
        role = UserRole.VIEWER
        assertion_roles = assertion.get_roles()
        if assertion_roles:
            role_mapping = {
                "admin": UserRole.ADMIN,
                "analyst": UserRole.ANALYST,
                "viewer": UserRole.VIEWER,
            }
            for r in assertion_roles:
                if r.lower() in role_mapping:
                    role = role_mapping[r.lower()]
                    break
        
        # Create session
        session = session_manager.create_session(
            user_id=assertion.subject,
            email=assertion.get_email(),
            name=assertion.get_name(),
            role=role,
            provider=AuthProvider.SAML,
            user_agent=request.headers.get("User-Agent"),
            ip_address=request.client.host if request.client else None,
            extra_data={
                "session_index": assertion.session_index,
                "issuer": assertion.issuer,
            },
        )
        
        # Set session cookie
        response.set_cookie(
            key=settings.session_cookie_name,
            value=session.session_id,
            httponly=True,
            secure=settings.app_env == "production",
            samesite="lax",
            max_age=settings.session_duration_hours * 3600,
        )
        
        logger.info(
            "User authenticated via SAML",
            user_id=assertion.subject[:8] + "...",
            role=role.value,
        )
        
        return CallbackResponse(
            session_id=session.session_id,
            user=UserInfo(
                sub=assertion.subject,
                email=assertion.get_email(),
                name=assertion.get_name(),
                roles=assertion_roles,
            ),
            expires_at=session.expires_at,
        )
        
    except ValueError as e:
        logger.warning("SAML assertion validation failed", error=str(e))
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=str(e),
        )
    except Exception as e:
        logger.error("SAML authentication error", error=str(e))
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="SAML authentication failed",
        )


@router.get("/saml/metadata")
async def saml_metadata(
    saml_provider: SAMLProvider = Depends(get_saml_provider),
) -> Response:
    """
    Get SP metadata for IDP configuration.
    
    Returns XML metadata that can be used to configure the Identity Provider.
    """
    metadata = saml_provider.generate_sp_metadata()
    return Response(
        content=metadata,
        media_type="application/xml",
    )


@router.get("/saml/login")
async def saml_login(
    request: Request,
    relay_state: Optional[str] = Query(None, description="State to preserve across SSO"),
    saml_provider: SAMLProvider = Depends(get_saml_provider),
) -> Response:
    """
    Initiate SAML SSO login flow.
    
    Redirects the user to the Identity Provider for authentication.
    """
    if not settings.saml_enabled:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="SAML authentication is not enabled",
        )
    
    try:
        login_url, request_id = await saml_provider.get_login_url(
            relay_state=relay_state,
        )
        
        logger.info(
            "SAML SSO redirect",
            request_id=request_id[:8] + "...",
        )
        
        from fastapi.responses import RedirectResponse
        return RedirectResponse(url=login_url, status_code=302)
        
    except Exception as e:
        logger.error("SAML login initiation failed", error=str(e))
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Failed to initiate SAML login",
        )


# =============================================================================
# Session Endpoints
# =============================================================================


@router.get("/me", response_model=MeResponse)
async def get_me(
    current_user: CurrentUser = Depends(require_authenticated),
) -> MeResponse:
    """Get current authenticated user information."""
    return MeResponse(
        user_id=current_user.user_id,
        email=current_user.email,
        name=current_user.name,
        role=current_user.role.value,
        provider=current_user.provider.value,
        session_expires_at=current_user._session.expires_at if current_user._session else datetime.utcnow(),
    )


@router.get("/sessions", response_model=SessionsResponse)
async def get_sessions(
    current_user: CurrentUser = Depends(require_authenticated),
    session_manager: SessionManager = Depends(get_session_manager),
) -> SessionsResponse:
    """Get all sessions for the current user."""
    sessions = session_manager.get_user_sessions(current_user.user_id)
    
    session_infos = [
        SessionInfoResponse(
            session_id=s.session_id[:8] + "...",
            created_at=s.created_at,
            expires_at=s.expires_at,
            last_activity=s.last_activity,
            is_active=s.is_active(settings.session_max_idle_minutes),
        )
        for s in sessions
    ]
    
    return SessionsResponse(
        sessions=session_infos,
        total=len(session_infos),
    )


@router.post("/refresh")
async def refresh_session(
    response: Response,
    current_user: CurrentUser = Depends(require_authenticated),
    session_manager: SessionManager = Depends(get_session_manager),
    oidc_provider: OIDCProvider = Depends(get_oidc_provider),
) -> dict:
    """Refresh the current session and optionally refresh tokens."""
    session = current_user._session
    
    if not session:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="No active session",
        )
    
    # Try to refresh OIDC tokens if available
    new_access_token = None
    new_refresh_token = None
    
    if session.refresh_token and session.provider == AuthProvider.OIDC:
        try:
            new_token = await oidc_provider.refresh_token(session.refresh_token)
            new_access_token = new_token.access_token
            new_refresh_token = new_token.refresh_token or session.refresh_token
            
            logger.info(
                "Tokens refreshed",
                user_id=current_user.user_id[:8] + "...",
            )
        except RuntimeError:
            logger.warning(
                "Token refresh failed, extending session without new tokens",
                user_id=current_user.user_id[:8] + "...",
            )
    
    # Update session
    updated_session = session_manager.update_session(
        session_id=current_user.session_id,
        access_token=new_access_token,
        refresh_token=new_refresh_token,
        extend=True,
    )
    
    if updated_session:
        # Update session cookie
        response.set_cookie(
            key=settings.session_cookie_name,
            value=updated_session.session_id,
            httponly=True,
            secure=settings.app_env == "production",
            samesite="lax",
            max_age=settings.session_duration_hours * 3600,
        )
    
    return {
        "success": True,
        "message": "Session refreshed",
        "expires_at": updated_session.expires_at.isoformat() if updated_session else None,
    }


# =============================================================================
# Logout Endpoints
# =============================================================================


@router.post("/logout", response_model=LogoutResponse)
async def logout(
    request: Request,
    response: Response,
    logout_request: Optional[LogoutRequest] = None,
    current_user: Optional[CurrentUser] = Depends(get_current_user),
    session_manager: SessionManager = Depends(get_session_manager),
    oidc_provider: OIDCProvider = Depends(get_oidc_provider),
) -> LogoutResponse:
    """
    Logout the current user.
    
    Deletes the session and optionally returns the provider logout URL.
    """
    if not current_user:
        # Clear cookie anyway
        response.delete_cookie(settings.session_cookie_name)
        return LogoutResponse(
            success=True,
            message="Already logged out",
        )
    
    session = current_user._session
    
    # Delete session
    session_manager.delete_session(current_user.session_id)
    
    # Clear cookie
    response.delete_cookie(settings.session_cookie_name)
    
    # Get provider logout URL if applicable
    logout_url = None
    if session and session.provider == AuthProvider.OIDC and session.id_token:
        try:
            post_logout_uri = (
                logout_request.post_logout_redirect_uri
                if logout_request
                else None
            )
            logout_url = await oidc_provider.get_logout_url(
                id_token_hint=session.id_token,
                post_logout_redirect_uri=post_logout_uri,
            )
        except Exception as e:
            logger.warning("Failed to get logout URL", error=str(e))
    
    logger.info(
        "User logged out",
        user_id=current_user.user_id[:8] + "...",
    )
    
    return LogoutResponse(
        success=True,
        logout_url=logout_url,
        message="Successfully logged out",
    )


@router.post("/logout-all")
async def logout_all_sessions(
    response: Response,
    current_user: CurrentUser = Depends(require_authenticated),
    session_manager: SessionManager = Depends(get_session_manager),
) -> dict:
    """Logout from all sessions."""
    count = session_manager.delete_user_sessions(current_user.user_id)
    
    # Clear cookie
    response.delete_cookie(settings.session_cookie_name)
    
    logger.info(
        "All sessions logged out",
        user_id=current_user.user_id[:8] + "...",
        count=count,
    )
    
    return {
        "success": True,
        "message": f"Logged out from {count} session(s)",
        "sessions_deleted": count,
    }


# =============================================================================
# Utility Endpoints
# =============================================================================


@router.get("/providers")
async def get_auth_providers() -> dict:
    """Get available authentication providers."""
    providers = []
    
    if settings.oidc_enabled:
        providers.append({
            "id": "oidc",
            "name": "OpenID Connect",
            "enabled": True,
        })
    
    if settings.saml_enabled:
        providers.append({
            "id": "saml",
            "name": "SAML 2.0",
            "enabled": True,
        })
    
    return {
        "providers": providers,
        "default": "oidc" if settings.oidc_enabled else ("saml" if settings.saml_enabled else None),
    }


@router.get("/validate")
async def validate_session(
    current_user: Optional[CurrentUser] = Depends(get_current_user),
) -> dict:
    """Validate current session."""
    if current_user:
        return {
            "valid": True,
            "user_id": current_user.user_id[:8] + "...",
            "role": current_user.role.value,
        }
    
    return {
        "valid": False,
        "user_id": None,
        "role": None,
    }


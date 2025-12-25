"""
Authentication services for the application.

This module provides:
- OIDC authentication provider
- SAML 2.0 authentication provider
- Token validation and session management
- Role-based access control
"""

from services.auth.oidc import OIDCProvider, OIDCToken, OIDCUserInfo
from services.auth.saml import SAMLProvider, SAMLAssertion, SAMLIdentityProvider
from services.auth.session import SessionManager, Session
from services.auth.dependencies import (
    get_current_user,
    require_authenticated,
    require_role,
    CurrentUser,
)
from services.auth.rbac import (
    Permission,
    ResourceType,
    RBACManager,
    AuthorizationContext,
    AuthorizationResult,
    get_rbac_manager,
    require_permission,
    require_any_permission,
    require_all_permissions,
)

__all__ = [
    # OIDC
    "OIDCProvider",
    "OIDCToken",
    "OIDCUserInfo",
    # SAML
    "SAMLProvider",
    "SAMLAssertion",
    "SAMLIdentityProvider",
    # Session
    "SessionManager",
    "Session",
    # Dependencies
    "get_current_user",
    "require_authenticated",
    "require_role",
    "CurrentUser",
    # RBAC
    "Permission",
    "ResourceType",
    "RBACManager",
    "AuthorizationContext",
    "AuthorizationResult",
    "get_rbac_manager",
    "require_permission",
    "require_any_permission",
    "require_all_permissions",
]


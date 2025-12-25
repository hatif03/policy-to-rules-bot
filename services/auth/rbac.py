"""
Role-Based Access Control (RBAC) implementation.

Provides:
- Permission definitions
- Role-permission mappings
- Resource-based authorization
- Authorization decorators
"""

from dataclasses import dataclass, field
from enum import Enum
from typing import Any, Callable, Optional, TypeVar

from config import get_logger
from models.auth import UserRole

logger = get_logger(__name__)


class Permission(str, Enum):
    """Available permissions in the system."""
    
    # Document permissions
    DOCUMENT_READ = "document:read"
    DOCUMENT_UPLOAD = "document:upload"
    DOCUMENT_DELETE = "document:delete"
    DOCUMENT_MANAGE = "document:manage"
    
    # Extraction permissions
    EXTRACTION_READ = "extraction:read"
    EXTRACTION_EXECUTE = "extraction:execute"
    EXTRACTION_MANAGE = "extraction:manage"
    
    # Rule permissions
    RULE_READ = "rule:read"
    RULE_EDIT = "rule:edit"
    RULE_APPROVE = "rule:approve"
    RULE_DELETE = "rule:delete"
    
    # Generation permissions
    GENERATION_READ = "generation:read"
    GENERATION_EXECUTE = "generation:execute"
    GENERATION_EXPORT = "generation:export"
    
    # Simulation permissions
    SIMULATION_READ = "simulation:read"
    SIMULATION_EXECUTE = "simulation:execute"
    SIMULATION_MANAGE = "simulation:manage"
    
    # Ambiguity permissions
    AMBIGUITY_READ = "ambiguity:read"
    AMBIGUITY_RESOLVE = "ambiguity:resolve"
    
    # Admin permissions
    ADMIN_USERS = "admin:users"
    ADMIN_SETTINGS = "admin:settings"
    ADMIN_AUDIT = "admin:audit"
    ADMIN_ALL = "admin:all"


class ResourceType(str, Enum):
    """Resource types for authorization."""
    
    DOCUMENT = "document"
    EXTRACTION = "extraction"
    RULE = "rule"
    GENERATION = "generation"
    SIMULATION = "simulation"
    AMBIGUITY = "ambiguity"
    USER = "user"
    SYSTEM = "system"


# Role to permissions mapping
ROLE_PERMISSIONS: dict[UserRole, set[Permission]] = {
    UserRole.VIEWER: {
        Permission.DOCUMENT_READ,
        Permission.EXTRACTION_READ,
        Permission.RULE_READ,
        Permission.GENERATION_READ,
        Permission.SIMULATION_READ,
        Permission.AMBIGUITY_READ,
    },
    UserRole.ANALYST: {
        # Includes all viewer permissions
        Permission.DOCUMENT_READ,
        Permission.DOCUMENT_UPLOAD,
        Permission.EXTRACTION_READ,
        Permission.EXTRACTION_EXECUTE,
        Permission.RULE_READ,
        Permission.RULE_EDIT,
        Permission.GENERATION_READ,
        Permission.GENERATION_EXECUTE,
        Permission.GENERATION_EXPORT,
        Permission.SIMULATION_READ,
        Permission.SIMULATION_EXECUTE,
        Permission.AMBIGUITY_READ,
        Permission.AMBIGUITY_RESOLVE,
    },
    UserRole.ADMIN: {
        # All permissions
        Permission.DOCUMENT_READ,
        Permission.DOCUMENT_UPLOAD,
        Permission.DOCUMENT_DELETE,
        Permission.DOCUMENT_MANAGE,
        Permission.EXTRACTION_READ,
        Permission.EXTRACTION_EXECUTE,
        Permission.EXTRACTION_MANAGE,
        Permission.RULE_READ,
        Permission.RULE_EDIT,
        Permission.RULE_APPROVE,
        Permission.RULE_DELETE,
        Permission.GENERATION_READ,
        Permission.GENERATION_EXECUTE,
        Permission.GENERATION_EXPORT,
        Permission.SIMULATION_READ,
        Permission.SIMULATION_EXECUTE,
        Permission.SIMULATION_MANAGE,
        Permission.AMBIGUITY_READ,
        Permission.AMBIGUITY_RESOLVE,
        Permission.ADMIN_USERS,
        Permission.ADMIN_SETTINGS,
        Permission.ADMIN_AUDIT,
        Permission.ADMIN_ALL,
    },
}


@dataclass
class AuthorizationContext:
    """Context for authorization decisions."""
    
    user_id: str
    role: UserRole
    permissions: set[Permission] = field(default_factory=set)
    resource_type: Optional[ResourceType] = None
    resource_id: Optional[str] = None
    action: Optional[str] = None
    metadata: dict[str, Any] = field(default_factory=dict)
    
    def has_permission(self, permission: Permission) -> bool:
        """Check if context has a specific permission."""
        return permission in self.permissions
    
    def has_any_permission(self, *permissions: Permission) -> bool:
        """Check if context has any of the specified permissions."""
        return any(p in self.permissions for p in permissions)
    
    def has_all_permissions(self, *permissions: Permission) -> bool:
        """Check if context has all of the specified permissions."""
        return all(p in self.permissions for p in permissions)


@dataclass
class AuthorizationResult:
    """Result of an authorization check."""
    
    allowed: bool
    reason: Optional[str] = None
    required_permission: Optional[Permission] = None
    context: Optional[AuthorizationContext] = None


class RBACManager:
    """
    Manages Role-Based Access Control.
    
    Provides:
    - Permission checking
    - Role validation
    - Resource-level authorization
    """
    
    def __init__(
        self,
        role_permissions: Optional[dict[UserRole, set[Permission]]] = None,
    ):
        """
        Initialize RBAC manager.
        
        Args:
            role_permissions: Custom role-permission mapping (defaults to ROLE_PERMISSIONS)
        """
        self.role_permissions = role_permissions or ROLE_PERMISSIONS
        
        logger.info(
            "RBAC manager initialized",
            roles=list(self.role_permissions.keys()),
        )
    
    def get_permissions_for_role(self, role: UserRole) -> set[Permission]:
        """
        Get all permissions for a role.
        
        Args:
            role: User role
            
        Returns:
            Set of permissions
        """
        return self.role_permissions.get(role, set())
    
    def create_context(
        self,
        user_id: str,
        role: UserRole,
        resource_type: Optional[ResourceType] = None,
        resource_id: Optional[str] = None,
        action: Optional[str] = None,
        metadata: Optional[dict[str, Any]] = None,
    ) -> AuthorizationContext:
        """
        Create an authorization context.
        
        Args:
            user_id: User ID
            role: User role
            resource_type: Type of resource being accessed
            resource_id: ID of the resource
            action: Action being performed
            metadata: Additional context metadata
            
        Returns:
            AuthorizationContext
        """
        permissions = self.get_permissions_for_role(role)
        
        return AuthorizationContext(
            user_id=user_id,
            role=role,
            permissions=permissions,
            resource_type=resource_type,
            resource_id=resource_id,
            action=action,
            metadata=metadata or {},
        )
    
    def check_permission(
        self,
        role: UserRole,
        permission: Permission,
    ) -> AuthorizationResult:
        """
        Check if a role has a specific permission.
        
        Args:
            role: User role
            permission: Required permission
            
        Returns:
            AuthorizationResult
        """
        permissions = self.get_permissions_for_role(role)
        allowed = permission in permissions
        
        if allowed:
            return AuthorizationResult(
                allowed=True,
                required_permission=permission,
            )
        
        return AuthorizationResult(
            allowed=False,
            reason=f"Role '{role.value}' does not have permission '{permission.value}'",
            required_permission=permission,
        )
    
    def authorize(
        self,
        context: AuthorizationContext,
        required_permission: Permission,
    ) -> AuthorizationResult:
        """
        Authorize an action based on context and required permission.
        
        Args:
            context: Authorization context
            required_permission: Permission required for the action
            
        Returns:
            AuthorizationResult
        """
        if context.has_permission(required_permission):
            logger.debug(
                "Authorization granted",
                user_id=context.user_id[:8] + "..." if context.user_id else None,
                permission=required_permission.value,
            )
            return AuthorizationResult(
                allowed=True,
                required_permission=required_permission,
                context=context,
            )
        
        logger.warning(
            "Authorization denied",
            user_id=context.user_id[:8] + "..." if context.user_id else None,
            role=context.role.value,
            required_permission=required_permission.value,
        )
        
        return AuthorizationResult(
            allowed=False,
            reason=f"Missing permission: {required_permission.value}",
            required_permission=required_permission,
            context=context,
        )
    
    def authorize_resource(
        self,
        context: AuthorizationContext,
        required_permission: Permission,
        owner_id: Optional[str] = None,
        allow_owner: bool = True,
    ) -> AuthorizationResult:
        """
        Authorize access to a specific resource.
        
        Allows:
        - Users with the required permission
        - Resource owner (if allow_owner is True)
        
        Args:
            context: Authorization context
            required_permission: Permission required
            owner_id: Resource owner's user ID
            allow_owner: Whether to allow owner access regardless of permission
            
        Returns:
            AuthorizationResult
        """
        # Check if user is owner
        if allow_owner and owner_id and context.user_id == owner_id:
            logger.debug(
                "Authorization granted (owner)",
                user_id=context.user_id[:8] + "..." if context.user_id else None,
            )
            return AuthorizationResult(
                allowed=True,
                reason="Resource owner access",
                required_permission=required_permission,
                context=context,
            )
        
        # Fall back to permission check
        return self.authorize(context, required_permission)
    
    def can_access_document(
        self,
        context: AuthorizationContext,
        document_owner_id: Optional[str] = None,
        action: str = "read",
    ) -> AuthorizationResult:
        """
        Check if user can access a document.
        
        Args:
            context: Authorization context
            document_owner_id: Document owner's user ID
            action: Action (read, upload, delete, manage)
            
        Returns:
            AuthorizationResult
        """
        permission_map = {
            "read": Permission.DOCUMENT_READ,
            "upload": Permission.DOCUMENT_UPLOAD,
            "delete": Permission.DOCUMENT_DELETE,
            "manage": Permission.DOCUMENT_MANAGE,
        }
        
        required = permission_map.get(action, Permission.DOCUMENT_READ)
        return self.authorize_resource(context, required, document_owner_id)
    
    def can_execute_extraction(
        self,
        context: AuthorizationContext,
    ) -> AuthorizationResult:
        """Check if user can execute rule extraction."""
        return self.authorize(context, Permission.EXTRACTION_EXECUTE)
    
    def can_generate_artifacts(
        self,
        context: AuthorizationContext,
    ) -> AuthorizationResult:
        """Check if user can generate DMN/Drools artifacts."""
        return self.authorize(context, Permission.GENERATION_EXECUTE)
    
    def can_run_simulation(
        self,
        context: AuthorizationContext,
    ) -> AuthorizationResult:
        """Check if user can run simulations."""
        return self.authorize(context, Permission.SIMULATION_EXECUTE)
    
    def can_manage_users(
        self,
        context: AuthorizationContext,
    ) -> AuthorizationResult:
        """Check if user can manage other users."""
        return self.authorize(context, Permission.ADMIN_USERS)


# Global RBAC manager instance
_rbac_manager: Optional[RBACManager] = None


def get_rbac_manager() -> RBACManager:
    """Get or create the global RBAC manager instance."""
    global _rbac_manager
    
    if _rbac_manager is None:
        _rbac_manager = RBACManager()
    
    return _rbac_manager


# =============================================================================
# FastAPI Dependencies
# =============================================================================


from fastapi import Depends, HTTPException, Request, status
from services.auth.dependencies import CurrentUser, require_authenticated


def require_permission(permission: Permission) -> Callable:
    """
    Create a dependency that requires a specific permission.
    
    Usage:
        @router.post("/documents")
        async def upload_document(
            user: CurrentUser = Depends(require_permission(Permission.DOCUMENT_UPLOAD))
        ):
            ...
    
    Args:
        permission: Required permission
        
    Returns:
        Dependency function
    """
    async def permission_checker(
        request: Request,
        current_user: CurrentUser = Depends(require_authenticated),
        rbac: RBACManager = Depends(get_rbac_manager),
    ) -> CurrentUser:
        context = rbac.create_context(
            user_id=current_user.user_id,
            role=current_user.role,
        )
        
        result = rbac.authorize(context, permission)
        
        if not result.allowed:
            logger.warning(
                "Permission denied",
                user_id=current_user.user_id[:8] + "...",
                permission=permission.value,
                path=request.url.path,
            )
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail=result.reason or f"Missing permission: {permission.value}",
            )
        
        return current_user
    
    return permission_checker


def require_any_permission(*permissions: Permission) -> Callable:
    """
    Create a dependency that requires any of the specified permissions.
    
    Args:
        permissions: Permissions (user needs at least one)
        
    Returns:
        Dependency function
    """
    async def permission_checker(
        request: Request,
        current_user: CurrentUser = Depends(require_authenticated),
        rbac: RBACManager = Depends(get_rbac_manager),
    ) -> CurrentUser:
        context = rbac.create_context(
            user_id=current_user.user_id,
            role=current_user.role,
        )
        
        if context.has_any_permission(*permissions):
            return current_user
        
        permission_names = [p.value for p in permissions]
        logger.warning(
            "Permission denied",
            user_id=current_user.user_id[:8] + "...",
            required_permissions=permission_names,
            path=request.url.path,
        )
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail=f"Requires one of: {', '.join(permission_names)}",
        )
    
    return permission_checker


def require_all_permissions(*permissions: Permission) -> Callable:
    """
    Create a dependency that requires all of the specified permissions.
    
    Args:
        permissions: Permissions (user needs all)
        
    Returns:
        Dependency function
    """
    async def permission_checker(
        request: Request,
        current_user: CurrentUser = Depends(require_authenticated),
        rbac: RBACManager = Depends(get_rbac_manager),
    ) -> CurrentUser:
        context = rbac.create_context(
            user_id=current_user.user_id,
            role=current_user.role,
        )
        
        if context.has_all_permissions(*permissions):
            return current_user
        
        missing = [p.value for p in permissions if not context.has_permission(p)]
        logger.warning(
            "Permission denied - missing permissions",
            user_id=current_user.user_id[:8] + "...",
            missing_permissions=missing,
            path=request.url.path,
        )
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail=f"Missing permissions: {', '.join(missing)}",
        )
    
    return permission_checker


# Pre-configured permission checkers for common operations
RequireDocumentRead = Depends(require_permission(Permission.DOCUMENT_READ))
RequireDocumentUpload = Depends(require_permission(Permission.DOCUMENT_UPLOAD))
RequireExtractionExecute = Depends(require_permission(Permission.EXTRACTION_EXECUTE))
RequireGenerationExecute = Depends(require_permission(Permission.GENERATION_EXECUTE))
RequireSimulationExecute = Depends(require_permission(Permission.SIMULATION_EXECUTE))
RequireAdmin = Depends(require_permission(Permission.ADMIN_ALL))


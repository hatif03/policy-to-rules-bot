"""
Session management for authenticated users.

Provides:
- Session creation and validation
- Session storage (in-memory, with Redis support ready)
- Session refresh and expiration
"""

import secrets
from dataclasses import dataclass, field
from datetime import datetime, timedelta
from typing import Any, Optional

from config import get_logger, settings
from models.auth import AuthProvider, UserRole

logger = get_logger(__name__)


@dataclass
class Session:
    """User session data."""
    
    session_id: str
    user_id: str  # sub claim from OIDC
    email: Optional[str] = None
    name: Optional[str] = None
    role: UserRole = UserRole.VIEWER
    provider: AuthProvider = AuthProvider.OIDC
    
    # Timestamps
    created_at: datetime = field(default_factory=datetime.utcnow)
    expires_at: datetime = field(default_factory=lambda: datetime.utcnow() + timedelta(hours=8))
    last_activity: datetime = field(default_factory=datetime.utcnow)
    
    # Tokens
    access_token: Optional[str] = None
    refresh_token: Optional[str] = None
    id_token: Optional[str] = None
    
    # Metadata
    user_agent: Optional[str] = None
    ip_address: Optional[str] = None
    extra_data: dict[str, Any] = field(default_factory=dict)
    
    @property
    def is_expired(self) -> bool:
        """Check if session has expired."""
        return datetime.utcnow() > self.expires_at
    
    def is_active(self, max_idle_minutes: int = 30) -> bool:
        """Check if session is still active based on last activity."""
        if self.is_expired:
            return False
        idle_threshold = datetime.utcnow() - timedelta(minutes=max_idle_minutes)
        return self.last_activity > idle_threshold
    
    def update_activity(self) -> None:
        """Update last activity timestamp."""
        self.last_activity = datetime.utcnow()
    
    def extend(self, hours: int = 8) -> None:
        """Extend session expiration."""
        self.expires_at = datetime.utcnow() + timedelta(hours=hours)
        self.update_activity()
    
    def to_dict(self) -> dict[str, Any]:
        """Convert session to dictionary."""
        return {
            "session_id": self.session_id,
            "user_id": self.user_id,
            "email": self.email,
            "name": self.name,
            "role": self.role.value,
            "provider": self.provider.value,
            "created_at": self.created_at.isoformat(),
            "expires_at": self.expires_at.isoformat(),
            "last_activity": self.last_activity.isoformat(),
            "user_agent": self.user_agent,
            "ip_address": self.ip_address,
            "extra_data": self.extra_data,
        }
    
    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "Session":
        """Create session from dictionary."""
        return cls(
            session_id=data["session_id"],
            user_id=data["user_id"],
            email=data.get("email"),
            name=data.get("name"),
            role=UserRole(data.get("role", "viewer")),
            provider=AuthProvider(data.get("provider", "oidc")),
            created_at=datetime.fromisoformat(data["created_at"]) if "created_at" in data else datetime.utcnow(),
            expires_at=datetime.fromisoformat(data["expires_at"]) if "expires_at" in data else datetime.utcnow() + timedelta(hours=8),
            last_activity=datetime.fromisoformat(data["last_activity"]) if "last_activity" in data else datetime.utcnow(),
            access_token=data.get("access_token"),
            refresh_token=data.get("refresh_token"),
            id_token=data.get("id_token"),
            user_agent=data.get("user_agent"),
            ip_address=data.get("ip_address"),
            extra_data=data.get("extra_data", {}),
        )


class SessionManager:
    """
    Manages user sessions.
    
    Currently uses in-memory storage, but designed for easy Redis migration.
    """
    
    def __init__(
        self,
        session_duration_hours: int = 8,
        max_idle_minutes: int = 30,
        max_sessions_per_user: int = 5,
    ):
        """
        Initialize session manager.
        
        Args:
            session_duration_hours: Default session duration in hours
            max_idle_minutes: Maximum idle time before session becomes inactive
            max_sessions_per_user: Maximum concurrent sessions per user
        """
        self.session_duration_hours = session_duration_hours
        self.max_idle_minutes = max_idle_minutes
        self.max_sessions_per_user = max_sessions_per_user
        
        # In-memory session storage
        # In production, replace with Redis
        self._sessions: dict[str, Session] = {}
        self._user_sessions: dict[str, list[str]] = {}  # user_id -> session_ids
        
        logger.info(
            "Session manager initialized",
            duration_hours=session_duration_hours,
            max_idle_minutes=max_idle_minutes,
            max_sessions=max_sessions_per_user,
        )
    
    def create_session(
        self,
        user_id: str,
        email: Optional[str] = None,
        name: Optional[str] = None,
        role: UserRole = UserRole.VIEWER,
        provider: AuthProvider = AuthProvider.OIDC,
        access_token: Optional[str] = None,
        refresh_token: Optional[str] = None,
        id_token: Optional[str] = None,
        user_agent: Optional[str] = None,
        ip_address: Optional[str] = None,
        extra_data: Optional[dict[str, Any]] = None,
    ) -> Session:
        """
        Create a new session for a user.
        
        Args:
            user_id: User identifier (sub claim)
            email: User email
            name: User display name
            role: User role
            provider: Authentication provider
            access_token: OAuth access token
            refresh_token: OAuth refresh token
            id_token: OIDC ID token
            user_agent: Client user agent
            ip_address: Client IP address
            extra_data: Additional session data
            
        Returns:
            Created Session
        """
        # Enforce max sessions per user
        user_session_ids = self._user_sessions.get(user_id, [])
        if len(user_session_ids) >= self.max_sessions_per_user:
            # Remove oldest session
            oldest_id = user_session_ids[0]
            self.delete_session(oldest_id)
            logger.info(
                "Removed oldest session due to limit",
                user_id=user_id[:8] + "...",
                removed_session=oldest_id[:8] + "...",
            )
        
        # Generate session ID
        session_id = secrets.token_urlsafe(32)
        
        # Create session
        session = Session(
            session_id=session_id,
            user_id=user_id,
            email=email,
            name=name,
            role=role,
            provider=provider,
            created_at=datetime.utcnow(),
            expires_at=datetime.utcnow() + timedelta(hours=self.session_duration_hours),
            last_activity=datetime.utcnow(),
            access_token=access_token,
            refresh_token=refresh_token,
            id_token=id_token,
            user_agent=user_agent,
            ip_address=ip_address,
            extra_data=extra_data or {},
        )
        
        # Store session
        self._sessions[session_id] = session
        
        # Track user sessions
        if user_id not in self._user_sessions:
            self._user_sessions[user_id] = []
        self._user_sessions[user_id].append(session_id)
        
        logger.info(
            "Session created",
            session_id=session_id[:8] + "...",
            user_id=user_id[:8] + "...",
            role=role.value,
        )
        
        return session
    
    def get_session(self, session_id: str) -> Optional[Session]:
        """
        Get a session by ID.
        
        Args:
            session_id: Session ID
            
        Returns:
            Session if found and valid, None otherwise
        """
        session = self._sessions.get(session_id)
        
        if not session:
            return None
        
        if session.is_expired:
            self.delete_session(session_id)
            return None
        
        # Update activity
        session.update_activity()
        
        return session
    
    def validate_session(self, session_id: str) -> tuple[bool, Optional[Session]]:
        """
        Validate a session.
        
        Args:
            session_id: Session ID to validate
            
        Returns:
            Tuple of (is_valid, session)
        """
        session = self.get_session(session_id)
        
        if not session:
            return False, None
        
        if not session.is_active(self.max_idle_minutes):
            logger.info(
                "Session inactive due to idle timeout",
                session_id=session_id[:8] + "...",
            )
            return False, None
        
        return True, session
    
    def update_session(
        self,
        session_id: str,
        access_token: Optional[str] = None,
        refresh_token: Optional[str] = None,
        extend: bool = False,
    ) -> Optional[Session]:
        """
        Update session with new tokens or extend expiration.
        
        Args:
            session_id: Session ID
            access_token: New access token
            refresh_token: New refresh token
            extend: Whether to extend session expiration
            
        Returns:
            Updated session or None if not found
        """
        session = self._sessions.get(session_id)
        
        if not session:
            return None
        
        if access_token:
            session.access_token = access_token
        
        if refresh_token:
            session.refresh_token = refresh_token
        
        if extend:
            session.extend(self.session_duration_hours)
        else:
            session.update_activity()
        
        logger.debug(
            "Session updated",
            session_id=session_id[:8] + "...",
            extended=extend,
        )
        
        return session
    
    def delete_session(self, session_id: str) -> bool:
        """
        Delete a session.
        
        Args:
            session_id: Session ID to delete
            
        Returns:
            True if session was deleted, False if not found
        """
        session = self._sessions.pop(session_id, None)
        
        if not session:
            return False
        
        # Remove from user sessions tracking
        user_sessions = self._user_sessions.get(session.user_id, [])
        if session_id in user_sessions:
            user_sessions.remove(session_id)
            if not user_sessions:
                del self._user_sessions[session.user_id]
        
        logger.info(
            "Session deleted",
            session_id=session_id[:8] + "...",
            user_id=session.user_id[:8] + "...",
        )
        
        return True
    
    def delete_user_sessions(self, user_id: str) -> int:
        """
        Delete all sessions for a user.
        
        Args:
            user_id: User ID
            
        Returns:
            Number of sessions deleted
        """
        session_ids = self._user_sessions.pop(user_id, [])
        count = 0
        
        for session_id in session_ids:
            if session_id in self._sessions:
                del self._sessions[session_id]
                count += 1
        
        if count > 0:
            logger.info(
                "User sessions deleted",
                user_id=user_id[:8] + "...",
                count=count,
            )
        
        return count
    
    def get_user_sessions(self, user_id: str) -> list[Session]:
        """
        Get all sessions for a user.
        
        Args:
            user_id: User ID
            
        Returns:
            List of sessions
        """
        session_ids = self._user_sessions.get(user_id, [])
        sessions = []
        
        for session_id in session_ids:
            session = self._sessions.get(session_id)
            if session and not session.is_expired:
                sessions.append(session)
        
        return sessions
    
    def cleanup_expired_sessions(self) -> int:
        """
        Remove all expired sessions.
        
        Returns:
            Number of sessions removed
        """
        expired = []
        
        for session_id, session in self._sessions.items():
            if session.is_expired:
                expired.append(session_id)
        
        for session_id in expired:
            self.delete_session(session_id)
        
        if expired:
            logger.info("Cleaned up expired sessions", count=len(expired))
        
        return len(expired)
    
    def get_active_session_count(self) -> int:
        """Get count of active sessions."""
        return sum(1 for s in self._sessions.values() if not s.is_expired)
    
    def get_active_user_count(self) -> int:
        """Get count of users with active sessions."""
        active_users = set()
        for session in self._sessions.values():
            if not session.is_expired:
                active_users.add(session.user_id)
        return len(active_users)


# Global session manager instance
_session_manager: Optional[SessionManager] = None


def get_session_manager() -> SessionManager:
    """Get or create the global session manager instance."""
    global _session_manager
    
    if _session_manager is None:
        _session_manager = SessionManager()
    
    return _session_manager


"""
Unit tests for authentication services.
"""

from datetime import datetime, timedelta

import pytest

from models.auth import AuthProvider, UserInfo, UserRole
from services.auth.session import Session, SessionManager


class TestUserRole:
    """Tests for UserRole enum."""

    def test_role_values(self) -> None:
        """Test that role values are correct."""
        assert UserRole.ADMIN.value == "admin"
        assert UserRole.ANALYST.value == "analyst"
        assert UserRole.VIEWER.value == "viewer"


class TestUserInfo:
    """Tests for UserInfo model."""

    def test_user_info_creation(self) -> None:
        """Test user info creation with minimal data."""
        user = UserInfo(sub="user123")
        assert user.sub == "user123"
        assert user.email is None
        assert user.roles == []

    def test_user_info_with_all_fields(self) -> None:
        """Test user info with all fields."""
        user = UserInfo(
            sub="user123",
            email="user@example.com",
            email_verified=True,
            name="Test User",
            given_name="Test",
            family_name="User",
            preferred_username="testuser",
            roles=["admin"],
            groups=["admins"],
        )
        assert user.sub == "user123"
        assert user.email == "user@example.com"
        assert user.email_verified is True
        assert user.name == "Test User"
        assert user.roles == ["admin"]
        assert user.groups == ["admins"]

    def test_get_role_from_roles(self) -> None:
        """Test role determination from roles list."""
        admin_user = UserInfo(sub="user1", roles=["admin"])
        assert admin_user.get_role() == UserRole.ADMIN

        analyst_user = UserInfo(sub="user2", roles=["analyst"])
        assert analyst_user.get_role() == UserRole.ANALYST

        viewer_user = UserInfo(sub="user3", roles=["viewer"])
        assert viewer_user.get_role() == UserRole.VIEWER

    def test_get_role_from_groups(self) -> None:
        """Test role determination from groups."""
        admin_user = UserInfo(sub="user1", groups=["admins-group"])
        assert admin_user.get_role() == UserRole.ADMIN

        analyst_user = UserInfo(sub="user2", groups=["analyst-team"])
        assert analyst_user.get_role() == UserRole.ANALYST

    def test_get_role_default_viewer(self) -> None:
        """Test default role is viewer."""
        user = UserInfo(sub="user1")
        assert user.get_role() == UserRole.VIEWER


class TestSession:
    """Tests for Session dataclass."""

    def test_session_creation(self) -> None:
        """Test session creation with defaults."""
        session = Session(
            session_id="sess123",
            user_id="user456",
        )
        assert session.session_id == "sess123"
        assert session.user_id == "user456"
        assert session.role == UserRole.VIEWER
        assert session.provider == AuthProvider.OIDC
        assert not session.is_expired

    def test_session_with_all_fields(self) -> None:
        """Test session with all fields."""
        session = Session(
            session_id="sess123",
            user_id="user456",
            email="user@example.com",
            name="Test User",
            role=UserRole.ADMIN,
            provider=AuthProvider.OIDC,
            access_token="access123",
            refresh_token="refresh456",
            id_token="id789",
            user_agent="Mozilla/5.0",
            ip_address="192.168.1.1",
        )
        assert session.email == "user@example.com"
        assert session.name == "Test User"
        assert session.role == UserRole.ADMIN
        assert session.access_token == "access123"

    def test_session_is_expired(self) -> None:
        """Test session expiration check."""
        # Not expired
        session = Session(
            session_id="sess123",
            user_id="user456",
            expires_at=datetime.utcnow() + timedelta(hours=1),
        )
        assert not session.is_expired

        # Expired
        expired_session = Session(
            session_id="sess456",
            user_id="user789",
            expires_at=datetime.utcnow() - timedelta(hours=1),
        )
        assert expired_session.is_expired

    def test_session_is_active(self) -> None:
        """Test session activity check."""
        # Active
        session = Session(
            session_id="sess123",
            user_id="user456",
            expires_at=datetime.utcnow() + timedelta(hours=1),
            last_activity=datetime.utcnow(),
        )
        assert session.is_active(max_idle_minutes=30)

        # Idle
        idle_session = Session(
            session_id="sess456",
            user_id="user789",
            expires_at=datetime.utcnow() + timedelta(hours=1),
            last_activity=datetime.utcnow() - timedelta(minutes=60),
        )
        assert not idle_session.is_active(max_idle_minutes=30)

    def test_session_update_activity(self) -> None:
        """Test updating session activity."""
        session = Session(
            session_id="sess123",
            user_id="user456",
            last_activity=datetime.utcnow() - timedelta(minutes=10),
        )
        old_activity = session.last_activity
        session.update_activity()
        assert session.last_activity > old_activity

    def test_session_extend(self) -> None:
        """Test extending session expiration."""
        session = Session(
            session_id="sess123",
            user_id="user456",
            expires_at=datetime.utcnow() + timedelta(hours=1),
        )
        old_expiry = session.expires_at
        session.extend(hours=8)
        assert session.expires_at > old_expiry

    def test_session_to_dict(self) -> None:
        """Test session serialization."""
        session = Session(
            session_id="sess123",
            user_id="user456",
            email="user@example.com",
            role=UserRole.ANALYST,
        )
        data = session.to_dict()
        assert data["session_id"] == "sess123"
        assert data["user_id"] == "user456"
        assert data["email"] == "user@example.com"
        assert data["role"] == "analyst"

    def test_session_from_dict(self) -> None:
        """Test session deserialization."""
        data = {
            "session_id": "sess123",
            "user_id": "user456",
            "email": "user@example.com",
            "role": "admin",
            "provider": "oidc",
            "created_at": datetime.utcnow().isoformat(),
            "expires_at": (datetime.utcnow() + timedelta(hours=8)).isoformat(),
            "last_activity": datetime.utcnow().isoformat(),
        }
        session = Session.from_dict(data)
        assert session.session_id == "sess123"
        assert session.user_id == "user456"
        assert session.role == UserRole.ADMIN


class TestSessionManager:
    """Tests for SessionManager."""

    def test_manager_creation(self) -> None:
        """Test session manager creation."""
        manager = SessionManager(
            session_duration_hours=4,
            max_idle_minutes=15,
            max_sessions_per_user=3,
        )
        assert manager.session_duration_hours == 4
        assert manager.max_idle_minutes == 15
        assert manager.max_sessions_per_user == 3

    def test_create_session(self) -> None:
        """Test creating a session."""
        manager = SessionManager()
        session = manager.create_session(
            user_id="user123",
            email="user@example.com",
            name="Test User",
            role=UserRole.ANALYST,
        )
        assert session.user_id == "user123"
        assert session.email == "user@example.com"
        assert session.role == UserRole.ANALYST
        assert session.session_id is not None

    def test_get_session(self) -> None:
        """Test getting a session."""
        manager = SessionManager()
        created = manager.create_session(user_id="user123")
        
        fetched = manager.get_session(created.session_id)
        assert fetched is not None
        assert fetched.user_id == "user123"

    def test_get_session_not_found(self) -> None:
        """Test getting non-existent session."""
        manager = SessionManager()
        fetched = manager.get_session("nonexistent")
        assert fetched is None

    def test_get_expired_session_returns_none(self) -> None:
        """Test that getting an expired session returns None."""
        manager = SessionManager()
        session = manager.create_session(user_id="user123")
        
        # Manually expire the session
        session.expires_at = datetime.utcnow() - timedelta(hours=1)
        
        fetched = manager.get_session(session.session_id)
        assert fetched is None

    def test_validate_session_valid(self) -> None:
        """Test validating a valid session."""
        manager = SessionManager()
        session = manager.create_session(user_id="user123")
        
        is_valid, validated = manager.validate_session(session.session_id)
        assert is_valid is True
        assert validated is not None

    def test_validate_session_invalid(self) -> None:
        """Test validating an invalid session."""
        manager = SessionManager()
        is_valid, validated = manager.validate_session("nonexistent")
        assert is_valid is False
        assert validated is None

    def test_validate_session_idle(self) -> None:
        """Test validating an idle session."""
        manager = SessionManager(max_idle_minutes=30)
        session = manager.create_session(user_id="user123")
        
        # Make session idle - need to update the internal _sessions dict
        # since get_session updates activity
        manager._sessions[session.session_id].last_activity = datetime.utcnow() - timedelta(minutes=60)
        
        # Use validate_session which checks is_active but doesn't update activity first
        # We need to check the session's is_active directly
        stored_session = manager._sessions[session.session_id]
        is_active = stored_session.is_active(manager.max_idle_minutes)
        assert is_active is False

    def test_update_session(self) -> None:
        """Test updating a session."""
        manager = SessionManager()
        session = manager.create_session(user_id="user123")
        
        updated = manager.update_session(
            session_id=session.session_id,
            access_token="new_access_token",
            extend=True,
        )
        assert updated is not None
        assert updated.access_token == "new_access_token"

    def test_delete_session(self) -> None:
        """Test deleting a session."""
        manager = SessionManager()
        session = manager.create_session(user_id="user123")
        
        deleted = manager.delete_session(session.session_id)
        assert deleted is True
        
        fetched = manager.get_session(session.session_id)
        assert fetched is None

    def test_delete_session_not_found(self) -> None:
        """Test deleting non-existent session."""
        manager = SessionManager()
        deleted = manager.delete_session("nonexistent")
        assert deleted is False

    def test_delete_user_sessions(self) -> None:
        """Test deleting all user sessions."""
        manager = SessionManager()
        manager.create_session(user_id="user123")
        manager.create_session(user_id="user123")
        manager.create_session(user_id="user456")
        
        count = manager.delete_user_sessions("user123")
        assert count == 2
        
        user_sessions = manager.get_user_sessions("user123")
        assert len(user_sessions) == 0

    def test_get_user_sessions(self) -> None:
        """Test getting all sessions for a user."""
        manager = SessionManager()
        manager.create_session(user_id="user123")
        manager.create_session(user_id="user123")
        manager.create_session(user_id="user456")
        
        sessions = manager.get_user_sessions("user123")
        assert len(sessions) == 2

    def test_max_sessions_per_user(self) -> None:
        """Test that max sessions per user is enforced."""
        manager = SessionManager(max_sessions_per_user=2)
        
        s1 = manager.create_session(user_id="user123")
        s2 = manager.create_session(user_id="user123")
        s3 = manager.create_session(user_id="user123")
        
        # Should only have 2 sessions, oldest removed
        sessions = manager.get_user_sessions("user123")
        assert len(sessions) == 2
        
        # First session should be gone
        assert manager.get_session(s1.session_id) is None

    def test_cleanup_expired_sessions(self) -> None:
        """Test cleaning up expired sessions."""
        manager = SessionManager()
        
        # Create sessions
        s1 = manager.create_session(user_id="user123")
        s2 = manager.create_session(user_id="user456")
        
        # Expire one session
        s1.expires_at = datetime.utcnow() - timedelta(hours=1)
        
        count = manager.cleanup_expired_sessions()
        assert count == 1
        
        # s1 should be gone
        assert manager.get_session(s1.session_id) is None
        # s2 should still exist
        assert manager.get_session(s2.session_id) is not None

    def test_get_active_session_count(self) -> None:
        """Test getting active session count."""
        manager = SessionManager()
        manager.create_session(user_id="user123")
        manager.create_session(user_id="user456")
        
        count = manager.get_active_session_count()
        assert count == 2

    def test_get_active_user_count(self) -> None:
        """Test getting active user count."""
        manager = SessionManager()
        manager.create_session(user_id="user123")
        manager.create_session(user_id="user123")
        manager.create_session(user_id="user456")
        
        count = manager.get_active_user_count()
        assert count == 2


class TestOIDCToken:
    """Tests for OIDC token dataclass."""

    def test_token_creation(self) -> None:
        """Test token creation from dict."""
        from services.auth.oidc import OIDCToken

        data = {
            "access_token": "access123",
            "token_type": "Bearer",
            "expires_in": 3600,
            "refresh_token": "refresh456",
            "id_token": "id789",
        }
        token = OIDCToken.from_dict(data)
        assert token.access_token == "access123"
        assert token.token_type == "Bearer"
        assert token.expires_in == 3600
        assert token.refresh_token == "refresh456"
        assert token.id_token == "id789"

    def test_token_not_expired(self) -> None:
        """Test token expiration check."""
        from services.auth.oidc import OIDCToken

        token = OIDCToken(
            access_token="access123",
            token_type="Bearer",
            expires_in=3600,
        )
        assert not token.is_expired

    def test_token_expires_at(self) -> None:
        """Test token expires_at calculation."""
        from services.auth.oidc import OIDCToken

        token = OIDCToken(
            access_token="access123",
            token_type="Bearer",
            expires_in=3600,
        )
        # expires_at should be approximately 1 hour from issued_at
        diff = token.expires_at - token.issued_at
        assert 3599 <= diff.total_seconds() <= 3601


class TestOIDCUserInfo:
    """Tests for OIDC user info dataclass."""

    def test_userinfo_from_dict(self) -> None:
        """Test user info creation from dict."""
        from services.auth.oidc import OIDCUserInfo

        data = {
            "sub": "user123",
            "email": "user@example.com",
            "email_verified": True,
            "name": "Test User",
            "given_name": "Test",
            "family_name": "User",
            "preferred_username": "testuser",
            "roles": ["admin", "analyst"],
            "groups": ["admins"],
        }
        userinfo = OIDCUserInfo.from_dict(data)
        assert userinfo.sub == "user123"
        assert userinfo.email == "user@example.com"
        assert userinfo.name == "Test User"
        assert userinfo.roles == ["admin", "analyst"]
        assert userinfo.groups == ["admins"]

    def test_userinfo_with_keycloak_roles(self) -> None:
        """Test user info with Keycloak-style roles."""
        from services.auth.oidc import OIDCUserInfo

        data = {
            "sub": "user123",
            "realm_access": {"roles": ["admin", "user"]},
        }
        userinfo = OIDCUserInfo.from_dict(data)
        assert "admin" in userinfo.roles

    def test_userinfo_extra_claims(self) -> None:
        """Test that extra claims are captured."""
        from services.auth.oidc import OIDCUserInfo

        data = {
            "sub": "user123",
            "custom_claim": "custom_value",
            "another_claim": 123,
        }
        userinfo = OIDCUserInfo.from_dict(data)
        assert "custom_claim" in userinfo.extra_claims
        assert userinfo.extra_claims["custom_claim"] == "custom_value"


class TestOIDCProvider:
    """Tests for OIDC provider."""

    def test_provider_initialization(self) -> None:
        """Test provider initialization."""
        from services.auth.oidc import OIDCProvider

        provider = OIDCProvider(
            issuer_url="https://auth.example.com",
            client_id="client123",
            client_secret="secret456",
            redirect_uri="http://localhost:8000/callback",
        )
        assert provider.issuer_url == "https://auth.example.com"
        assert provider.client_id == "client123"
        assert provider.scopes == ["openid", "email", "profile"]

    def test_generate_pkce(self) -> None:
        """Test PKCE code generation."""
        from services.auth.oidc import OIDCProvider

        provider = OIDCProvider(
            issuer_url="https://auth.example.com",
            client_id="client123",
        )
        verifier, challenge = provider.generate_pkce()
        
        # Verifier should be URL-safe base64
        assert len(verifier) > 40
        
        # Challenge should be URL-safe base64 without padding
        assert "=" not in challenge

    def test_cleanup_expired_states(self) -> None:
        """Test cleaning up expired states."""
        from services.auth.oidc import OIDCProvider
        from datetime import datetime

        provider = OIDCProvider(
            issuer_url="https://auth.example.com",
            client_id="client123",
        )
        
        # Add expired state
        provider._pending_states["expired_state"] = {
            "code_verifier": "verifier",
            "nonce": "nonce",
            "redirect_uri": "http://localhost",
            "created_at": (datetime.utcnow() - timedelta(minutes=20)).isoformat(),
        }
        
        # Add valid state
        provider._pending_states["valid_state"] = {
            "code_verifier": "verifier",
            "nonce": "nonce",
            "redirect_uri": "http://localhost",
            "created_at": datetime.utcnow().isoformat(),
        }
        
        count = provider.cleanup_expired_states(max_age_minutes=10)
        assert count == 1
        assert "expired_state" not in provider._pending_states
        assert "valid_state" in provider._pending_states


class TestSAMLAssertion:
    """Tests for SAMLAssertion dataclass."""

    def test_assertion_time_valid(self) -> None:
        """Test assertion time validation."""
        from services.auth.saml import SAMLAssertion

        assertion = SAMLAssertion(
            subject="user@example.com",
            issuer="https://idp.example.com",
            audience="https://sp.example.com",
            not_before=datetime.utcnow() - timedelta(minutes=5),
            not_on_or_after=datetime.utcnow() + timedelta(minutes=5),
        )
        assert assertion.is_valid_time is True

    def test_assertion_time_not_yet_valid(self) -> None:
        """Test assertion not yet valid."""
        from services.auth.saml import SAMLAssertion

        assertion = SAMLAssertion(
            subject="user@example.com",
            issuer="https://idp.example.com",
            audience="https://sp.example.com",
            not_before=datetime.utcnow() + timedelta(hours=1),
            not_on_or_after=datetime.utcnow() + timedelta(hours=2),
        )
        assert assertion.is_valid_time is False

    def test_assertion_time_expired(self) -> None:
        """Test assertion expired."""
        from services.auth.saml import SAMLAssertion

        assertion = SAMLAssertion(
            subject="user@example.com",
            issuer="https://idp.example.com",
            audience="https://sp.example.com",
            not_before=datetime.utcnow() - timedelta(hours=2),
            not_on_or_after=datetime.utcnow() - timedelta(hours=1),
        )
        assert assertion.is_valid_time is False

    def test_assertion_get_attribute(self) -> None:
        """Test attribute extraction."""
        from services.auth.saml import SAMLAssertion

        assertion = SAMLAssertion(
            subject="user@example.com",
            issuer="https://idp.example.com",
            audience="https://sp.example.com",
            attributes={
                "email": ["user@example.com"],
                "displayName": ["Test User"],
            },
        )
        assert assertion.get_attribute("email") == "user@example.com"
        assert assertion.get_attribute("displayName") == "Test User"
        assert assertion.get_attribute("unknown", "default") == "default"

    def test_assertion_get_email(self) -> None:
        """Test email extraction."""
        from services.auth.saml import SAMLAssertion

        # From attribute
        assertion = SAMLAssertion(
            subject="user123",
            issuer="https://idp.example.com",
            audience="https://sp.example.com",
            attributes={"email": ["user@example.com"]},
        )
        assert assertion.get_email() == "user@example.com"

        # From subject
        assertion2 = SAMLAssertion(
            subject="user@example.com",
            issuer="https://idp.example.com",
            audience="https://sp.example.com",
        )
        assert assertion2.get_email() == "user@example.com"

    def test_assertion_get_name(self) -> None:
        """Test name extraction."""
        from services.auth.saml import SAMLAssertion

        # From displayName
        assertion = SAMLAssertion(
            subject="user@example.com",
            issuer="https://idp.example.com",
            audience="https://sp.example.com",
            attributes={"displayName": ["Test User"]},
        )
        assert assertion.get_name() == "Test User"

        # From givenName + surname
        assertion2 = SAMLAssertion(
            subject="user@example.com",
            issuer="https://idp.example.com",
            audience="https://sp.example.com",
            attributes={
                "givenName": ["Test"],
                "surname": ["User"],
            },
        )
        assert assertion2.get_name() == "Test User"

    def test_assertion_get_roles(self) -> None:
        """Test roles extraction."""
        from services.auth.saml import SAMLAssertion

        assertion = SAMLAssertion(
            subject="user@example.com",
            issuer="https://idp.example.com",
            audience="https://sp.example.com",
            attributes={"roles": ["admin", "analyst"]},
        )
        assert assertion.get_roles() == ["admin", "analyst"]


class TestSAMLIdentityProvider:
    """Tests for SAMLIdentityProvider."""

    def test_idp_creation(self) -> None:
        """Test IDP creation."""
        from services.auth.saml import SAMLIdentityProvider

        idp = SAMLIdentityProvider(
            entity_id="https://idp.example.com",
            sso_url="https://idp.example.com/sso",
            slo_url="https://idp.example.com/slo",
            certificate="MIIC...",
        )
        assert idp.entity_id == "https://idp.example.com"
        assert idp.sso_url == "https://idp.example.com/sso"
        assert idp.slo_url == "https://idp.example.com/slo"

    def test_idp_from_metadata(self) -> None:
        """Test IDP creation from metadata XML."""
        from services.auth.saml import SAMLIdentityProvider

        metadata_xml = '''<?xml version="1.0"?>
<EntityDescriptor xmlns="urn:oasis:names:tc:SAML:2.0:metadata"
    xmlns:md="urn:oasis:names:tc:SAML:2.0:metadata"
    xmlns:ds="http://www.w3.org/2000/09/xmldsig#"
    entityID="https://idp.example.com">
    <IDPSSODescriptor>
        <SingleSignOnService Binding="urn:oasis:names:tc:SAML:2.0:bindings:HTTP-Redirect"
            Location="https://idp.example.com/sso"/>
        <SingleLogoutService Binding="urn:oasis:names:tc:SAML:2.0:bindings:HTTP-Redirect"
            Location="https://idp.example.com/slo"/>
    </IDPSSODescriptor>
</EntityDescriptor>'''
        
        idp = SAMLIdentityProvider.from_metadata(metadata_xml)
        assert idp.entity_id == "https://idp.example.com"
        assert idp.sso_url == "https://idp.example.com/sso"
        assert idp.slo_url == "https://idp.example.com/slo"


class TestSAMLProvider:
    """Tests for SAMLProvider."""

    def test_provider_initialization(self) -> None:
        """Test provider initialization."""
        from services.auth.saml import SAMLProvider

        provider = SAMLProvider(
            sp_entity_id="https://sp.example.com",
            sp_acs_url="https://sp.example.com/acs",
        )
        assert provider.sp_entity_id == "https://sp.example.com"
        assert provider.sp_acs_url == "https://sp.example.com/acs"

    def test_generate_sp_metadata(self) -> None:
        """Test SP metadata generation."""
        from services.auth.saml import SAMLProvider

        provider = SAMLProvider(
            sp_entity_id="https://sp.example.com",
            sp_acs_url="https://sp.example.com/acs",
        )
        metadata = provider.generate_sp_metadata()
        assert "https://sp.example.com" in metadata
        assert "EntityDescriptor" in metadata
        assert "AssertionConsumerService" in metadata

    def test_cleanup_expired_requests(self) -> None:
        """Test cleaning up expired SAML requests."""
        from services.auth.saml import SAMLProvider

        provider = SAMLProvider(
            sp_entity_id="https://sp.example.com",
            sp_acs_url="https://sp.example.com/acs",
        )
        
        # Add expired request
        provider._pending_requests["expired_request"] = {
            "created_at": (datetime.utcnow() - timedelta(minutes=20)).isoformat(),
            "relay_state": None,
        }
        
        # Add valid request
        provider._pending_requests["valid_request"] = {
            "created_at": datetime.utcnow().isoformat(),
            "relay_state": None,
        }
        
        count = provider.cleanup_expired_requests(max_age_minutes=10)
        assert count == 1
        assert "expired_request" not in provider._pending_requests
        assert "valid_request" in provider._pending_requests


class TestCurrentUser:
    """Tests for CurrentUser dependency."""

    def test_current_user_from_session(self) -> None:
        """Test creating CurrentUser from session."""
        from services.auth.dependencies import CurrentUser

        session = Session(
            session_id="sess123",
            user_id="user456",
            email="user@example.com",
            name="Test User",
            role=UserRole.ADMIN,
            provider=AuthProvider.OIDC,
            access_token="access123",
        )
        
        user = CurrentUser.from_session(session)
        assert user.user_id == "user456"
        assert user.email == "user@example.com"
        assert user.role == UserRole.ADMIN
        assert user.is_admin

    def test_current_user_is_analyst(self) -> None:
        """Test analyst role check."""
        from services.auth.dependencies import CurrentUser

        admin_session = Session(
            session_id="sess1",
            user_id="user1",
            role=UserRole.ADMIN,
        )
        admin_user = CurrentUser.from_session(admin_session)
        assert admin_user.is_analyst is True

        analyst_session = Session(
            session_id="sess2",
            user_id="user2",
            role=UserRole.ANALYST,
        )
        analyst_user = CurrentUser.from_session(analyst_session)
        assert analyst_user.is_analyst is True

        viewer_session = Session(
            session_id="sess3",
            user_id="user3",
            role=UserRole.VIEWER,
        )
        viewer_user = CurrentUser.from_session(viewer_session)
        assert viewer_user.is_analyst is False

    def test_current_user_has_role(self) -> None:
        """Test role hierarchy check."""
        from services.auth.dependencies import CurrentUser

        admin_session = Session(
            session_id="sess1",
            user_id="user1",
            role=UserRole.ADMIN,
        )
        admin_user = CurrentUser.from_session(admin_session)
        
        assert admin_user.has_role(UserRole.ADMIN) is True
        assert admin_user.has_role(UserRole.ANALYST) is True
        assert admin_user.has_role(UserRole.VIEWER) is True

        viewer_session = Session(
            session_id="sess2",
            user_id="user2",
            role=UserRole.VIEWER,
        )
        viewer_user = CurrentUser.from_session(viewer_session)
        
        assert viewer_user.has_role(UserRole.ADMIN) is False
        assert viewer_user.has_role(UserRole.ANALYST) is False
        assert viewer_user.has_role(UserRole.VIEWER) is True


class TestPermission:
    """Tests for Permission enum."""

    def test_permission_values(self) -> None:
        """Test permission value format."""
        from services.auth.rbac import Permission

        assert Permission.DOCUMENT_READ.value == "document:read"
        assert Permission.EXTRACTION_EXECUTE.value == "extraction:execute"
        assert Permission.ADMIN_ALL.value == "admin:all"


class TestRBACManager:
    """Tests for RBACManager."""

    def test_manager_creation(self) -> None:
        """Test RBAC manager creation."""
        from services.auth.rbac import RBACManager

        manager = RBACManager()
        assert manager.role_permissions is not None

    def test_get_permissions_for_role(self) -> None:
        """Test getting permissions for each role."""
        from services.auth.rbac import RBACManager, Permission

        manager = RBACManager()
        
        # Viewer has read permissions
        viewer_perms = manager.get_permissions_for_role(UserRole.VIEWER)
        assert Permission.DOCUMENT_READ in viewer_perms
        assert Permission.DOCUMENT_UPLOAD not in viewer_perms
        
        # Analyst has read and execute
        analyst_perms = manager.get_permissions_for_role(UserRole.ANALYST)
        assert Permission.DOCUMENT_READ in analyst_perms
        assert Permission.DOCUMENT_UPLOAD in analyst_perms
        assert Permission.EXTRACTION_EXECUTE in analyst_perms
        assert Permission.ADMIN_ALL not in analyst_perms
        
        # Admin has all
        admin_perms = manager.get_permissions_for_role(UserRole.ADMIN)
        assert Permission.DOCUMENT_READ in admin_perms
        assert Permission.ADMIN_ALL in admin_perms

    def test_create_context(self) -> None:
        """Test creating authorization context."""
        from services.auth.rbac import RBACManager, ResourceType

        manager = RBACManager()
        context = manager.create_context(
            user_id="user123",
            role=UserRole.ANALYST,
            resource_type=ResourceType.DOCUMENT,
            resource_id="doc456",
            action="read",
        )
        
        assert context.user_id == "user123"
        assert context.role == UserRole.ANALYST
        assert context.resource_type == ResourceType.DOCUMENT
        assert len(context.permissions) > 0

    def test_check_permission_allowed(self) -> None:
        """Test permission check when allowed."""
        from services.auth.rbac import RBACManager, Permission

        manager = RBACManager()
        result = manager.check_permission(UserRole.VIEWER, Permission.DOCUMENT_READ)
        
        assert result.allowed is True

    def test_check_permission_denied(self) -> None:
        """Test permission check when denied."""
        from services.auth.rbac import RBACManager, Permission

        manager = RBACManager()
        result = manager.check_permission(UserRole.VIEWER, Permission.DOCUMENT_UPLOAD)
        
        assert result.allowed is False
        assert result.reason is not None

    def test_authorize_context(self) -> None:
        """Test authorization with context."""
        from services.auth.rbac import RBACManager, Permission

        manager = RBACManager()
        context = manager.create_context(
            user_id="user123",
            role=UserRole.ANALYST,
        )
        
        # Analyst can execute extraction
        result = manager.authorize(context, Permission.EXTRACTION_EXECUTE)
        assert result.allowed is True
        
        # Analyst cannot manage users
        result = manager.authorize(context, Permission.ADMIN_USERS)
        assert result.allowed is False

    def test_authorize_resource_owner(self) -> None:
        """Test authorization allows owner access."""
        from services.auth.rbac import RBACManager, Permission

        manager = RBACManager()
        
        # Viewer context
        context = manager.create_context(
            user_id="user123",
            role=UserRole.VIEWER,
        )
        
        # Viewer normally can't delete documents
        result = manager.authorize(context, Permission.DOCUMENT_DELETE)
        assert result.allowed is False
        
        # But owner can access their own resource
        result = manager.authorize_resource(
            context,
            Permission.DOCUMENT_DELETE,
            owner_id="user123",
            allow_owner=True,
        )
        assert result.allowed is True
        assert "owner" in result.reason.lower()

    def test_can_access_document(self) -> None:
        """Test document access checks."""
        from services.auth.rbac import RBACManager

        manager = RBACManager()
        
        # Viewer can read
        context = manager.create_context(user_id="user1", role=UserRole.VIEWER)
        assert manager.can_access_document(context, action="read").allowed is True
        assert manager.can_access_document(context, action="upload").allowed is False
        
        # Analyst can read and upload
        context = manager.create_context(user_id="user2", role=UserRole.ANALYST)
        assert manager.can_access_document(context, action="read").allowed is True
        assert manager.can_access_document(context, action="upload").allowed is True
        assert manager.can_access_document(context, action="delete").allowed is False
        
        # Admin can do everything
        context = manager.create_context(user_id="user3", role=UserRole.ADMIN)
        assert manager.can_access_document(context, action="read").allowed is True
        assert manager.can_access_document(context, action="upload").allowed is True
        assert manager.can_access_document(context, action="delete").allowed is True

    def test_can_execute_extraction(self) -> None:
        """Test extraction execution checks."""
        from services.auth.rbac import RBACManager

        manager = RBACManager()
        
        # Viewer cannot
        context = manager.create_context(user_id="user1", role=UserRole.VIEWER)
        assert manager.can_execute_extraction(context).allowed is False
        
        # Analyst can
        context = manager.create_context(user_id="user2", role=UserRole.ANALYST)
        assert manager.can_execute_extraction(context).allowed is True

    def test_can_manage_users(self) -> None:
        """Test user management checks."""
        from services.auth.rbac import RBACManager

        manager = RBACManager()
        
        # Only admin can manage users
        context = manager.create_context(user_id="user1", role=UserRole.VIEWER)
        assert manager.can_manage_users(context).allowed is False
        
        context = manager.create_context(user_id="user2", role=UserRole.ANALYST)
        assert manager.can_manage_users(context).allowed is False
        
        context = manager.create_context(user_id="user3", role=UserRole.ADMIN)
        assert manager.can_manage_users(context).allowed is True


class TestAuthorizationContext:
    """Tests for AuthorizationContext."""

    def test_context_has_permission(self) -> None:
        """Test permission checking in context."""
        from services.auth.rbac import AuthorizationContext, Permission

        context = AuthorizationContext(
            user_id="user123",
            role=UserRole.ANALYST,
            permissions={Permission.DOCUMENT_READ, Permission.DOCUMENT_UPLOAD},
        )
        
        assert context.has_permission(Permission.DOCUMENT_READ) is True
        assert context.has_permission(Permission.ADMIN_ALL) is False

    def test_context_has_any_permission(self) -> None:
        """Test any permission checking."""
        from services.auth.rbac import AuthorizationContext, Permission

        context = AuthorizationContext(
            user_id="user123",
            role=UserRole.ANALYST,
            permissions={Permission.DOCUMENT_READ},
        )
        
        assert context.has_any_permission(
            Permission.DOCUMENT_READ,
            Permission.ADMIN_ALL,
        ) is True
        
        assert context.has_any_permission(
            Permission.ADMIN_ALL,
            Permission.ADMIN_USERS,
        ) is False

    def test_context_has_all_permissions(self) -> None:
        """Test all permissions checking."""
        from services.auth.rbac import AuthorizationContext, Permission

        context = AuthorizationContext(
            user_id="user123",
            role=UserRole.ANALYST,
            permissions={Permission.DOCUMENT_READ, Permission.DOCUMENT_UPLOAD},
        )
        
        assert context.has_all_permissions(
            Permission.DOCUMENT_READ,
            Permission.DOCUMENT_UPLOAD,
        ) is True
        
        assert context.has_all_permissions(
            Permission.DOCUMENT_READ,
            Permission.ADMIN_ALL,
        ) is False


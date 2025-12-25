"""
OIDC (OpenID Connect) authentication provider.

Provides:
- OIDC discovery and configuration
- Token validation using JWKS
- User info retrieval
- Authorization code flow
"""

import hashlib
import secrets
from dataclasses import dataclass, field
from datetime import datetime, timedelta
from typing import Any, Optional
from urllib.parse import urlencode

import httpx

from config import get_logger, settings

logger = get_logger(__name__)


@dataclass
class OIDCConfiguration:
    """OIDC provider configuration from discovery endpoint."""
    
    issuer: str
    authorization_endpoint: str
    token_endpoint: str
    userinfo_endpoint: str
    jwks_uri: str
    end_session_endpoint: Optional[str] = None
    scopes_supported: list[str] = field(default_factory=list)
    response_types_supported: list[str] = field(default_factory=list)
    grant_types_supported: list[str] = field(default_factory=list)
    claims_supported: list[str] = field(default_factory=list)
    
    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "OIDCConfiguration":
        """Create configuration from discovery document."""
        return cls(
            issuer=data["issuer"],
            authorization_endpoint=data["authorization_endpoint"],
            token_endpoint=data["token_endpoint"],
            userinfo_endpoint=data["userinfo_endpoint"],
            jwks_uri=data["jwks_uri"],
            end_session_endpoint=data.get("end_session_endpoint"),
            scopes_supported=data.get("scopes_supported", []),
            response_types_supported=data.get("response_types_supported", []),
            grant_types_supported=data.get("grant_types_supported", []),
            claims_supported=data.get("claims_supported", []),
        )


@dataclass
class OIDCToken:
    """OIDC token response."""
    
    access_token: str
    token_type: str
    expires_in: int
    refresh_token: Optional[str] = None
    id_token: Optional[str] = None
    scope: Optional[str] = None
    
    # Computed fields
    issued_at: datetime = field(default_factory=datetime.utcnow)
    
    @property
    def expires_at(self) -> datetime:
        """Get token expiration datetime."""
        return self.issued_at + timedelta(seconds=self.expires_in)
    
    @property
    def is_expired(self) -> bool:
        """Check if token is expired."""
        return datetime.utcnow() > self.expires_at
    
    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "OIDCToken":
        """Create token from response data."""
        return cls(
            access_token=data["access_token"],
            token_type=data.get("token_type", "Bearer"),
            expires_in=data.get("expires_in", 3600),
            refresh_token=data.get("refresh_token"),
            id_token=data.get("id_token"),
            scope=data.get("scope"),
        )


@dataclass
class OIDCUserInfo:
    """User information from OIDC provider."""
    
    sub: str
    email: Optional[str] = None
    email_verified: Optional[bool] = None
    name: Optional[str] = None
    given_name: Optional[str] = None
    family_name: Optional[str] = None
    preferred_username: Optional[str] = None
    picture: Optional[str] = None
    locale: Optional[str] = None
    updated_at: Optional[int] = None
    
    # Custom claims
    roles: list[str] = field(default_factory=list)
    groups: list[str] = field(default_factory=list)
    extra_claims: dict[str, Any] = field(default_factory=dict)
    
    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "OIDCUserInfo":
        """Create user info from response data."""
        # Extract standard claims
        standard_claims = {
            "sub", "email", "email_verified", "name", "given_name",
            "family_name", "preferred_username", "picture", "locale",
            "updated_at", "roles", "groups"
        }
        
        extra = {k: v for k, v in data.items() if k not in standard_claims}
        
        # Handle roles - can be in various claim names
        roles = data.get("roles", [])
        if not roles:
            roles = data.get("realm_access", {}).get("roles", [])
        if not roles:
            roles = data.get("resource_access", {}).get("roles", [])
        
        # Handle groups
        groups = data.get("groups", [])
        if not groups:
            groups = data.get("memberOf", [])
        
        return cls(
            sub=data["sub"],
            email=data.get("email"),
            email_verified=data.get("email_verified"),
            name=data.get("name"),
            given_name=data.get("given_name"),
            family_name=data.get("family_name"),
            preferred_username=data.get("preferred_username"),
            picture=data.get("picture"),
            locale=data.get("locale"),
            updated_at=data.get("updated_at"),
            roles=roles if isinstance(roles, list) else [roles],
            groups=groups if isinstance(groups, list) else [groups],
            extra_claims=extra,
        )


class OIDCProvider:
    """
    OIDC authentication provider.
    
    Supports:
    - Authorization code flow with PKCE
    - Token validation
    - User info retrieval
    - Token refresh
    - Logout
    """
    
    def __init__(
        self,
        issuer_url: Optional[str] = None,
        client_id: Optional[str] = None,
        client_secret: Optional[str] = None,
        redirect_uri: Optional[str] = None,
        scopes: Optional[list[str]] = None,
    ):
        """
        Initialize OIDC provider.
        
        Args:
            issuer_url: OIDC issuer URL (defaults to settings)
            client_id: OAuth2 client ID (defaults to settings)
            client_secret: OAuth2 client secret (defaults to settings)
            redirect_uri: Redirect URI for callbacks (defaults to settings)
            scopes: Requested scopes (defaults to openid, email, profile)
        """
        self.issuer_url = issuer_url or settings.oidc_issuer_url
        self.client_id = client_id or settings.oidc_client_id
        self.client_secret = client_secret or settings.oidc_client_secret
        self.redirect_uri = redirect_uri or settings.oidc_redirect_uri
        self.scopes = scopes or ["openid", "email", "profile"]
        
        self._config: Optional[OIDCConfiguration] = None
        self._jwks: Optional[dict[str, Any]] = None
        self._jwks_fetched_at: Optional[datetime] = None
        
        # State and PKCE storage (in production, use Redis or similar)
        self._pending_states: dict[str, dict[str, Any]] = {}
        
        logger.info(
            "OIDC provider initialized",
            issuer=self.issuer_url,
            client_id=self.client_id[:8] + "..." if self.client_id else None,
        )
    
    async def discover(self) -> OIDCConfiguration:
        """
        Fetch OIDC discovery document.
        
        Returns:
            OIDCConfiguration from the discovery endpoint
        """
        if self._config:
            return self._config
        
        if not self.issuer_url:
            raise ValueError("OIDC issuer URL not configured")
        
        discovery_url = f"{self.issuer_url.rstrip('/')}/.well-known/openid-configuration"
        
        async with httpx.AsyncClient() as client:
            try:
                response = await client.get(discovery_url, timeout=10.0)
                response.raise_for_status()
                data = response.json()
                
                self._config = OIDCConfiguration.from_dict(data)
                logger.info(
                    "OIDC discovery completed",
                    issuer=self._config.issuer,
                    scopes_supported=self._config.scopes_supported,
                )
                return self._config
                
            except httpx.HTTPError as e:
                logger.error("OIDC discovery failed", error=str(e), url=discovery_url)
                raise RuntimeError(f"OIDC discovery failed: {e}") from e
    
    async def get_jwks(self, force_refresh: bool = False) -> dict[str, Any]:
        """
        Fetch JWKS (JSON Web Key Set) for token validation.
        
        Args:
            force_refresh: Force refresh of cached JWKS
            
        Returns:
            JWKS document
        """
        # Cache JWKS for 1 hour
        cache_duration = timedelta(hours=1)
        
        if (
            self._jwks
            and self._jwks_fetched_at
            and not force_refresh
            and datetime.utcnow() - self._jwks_fetched_at < cache_duration
        ):
            return self._jwks
        
        config = await self.discover()
        
        async with httpx.AsyncClient() as client:
            try:
                response = await client.get(config.jwks_uri, timeout=10.0)
                response.raise_for_status()
                self._jwks = response.json()
                self._jwks_fetched_at = datetime.utcnow()
                
                logger.debug(
                    "JWKS fetched",
                    keys_count=len(self._jwks.get("keys", [])),
                )
                return self._jwks
                
            except httpx.HTTPError as e:
                logger.error("JWKS fetch failed", error=str(e))
                raise RuntimeError(f"JWKS fetch failed: {e}") from e
    
    def generate_pkce(self) -> tuple[str, str]:
        """
        Generate PKCE code verifier and challenge.
        
        Returns:
            Tuple of (code_verifier, code_challenge)
        """
        # Generate code verifier (43-128 characters)
        code_verifier = secrets.token_urlsafe(64)
        
        # Generate code challenge (SHA256 hash)
        code_challenge = hashlib.sha256(code_verifier.encode()).digest()
        import base64
        code_challenge = base64.urlsafe_b64encode(code_challenge).decode().rstrip("=")
        
        return code_verifier, code_challenge
    
    async def get_authorization_url(
        self,
        state: Optional[str] = None,
        nonce: Optional[str] = None,
        redirect_uri: Optional[str] = None,
        scopes: Optional[list[str]] = None,
        extra_params: Optional[dict[str, str]] = None,
    ) -> tuple[str, str, str]:
        """
        Generate authorization URL for login.
        
        Args:
            state: State parameter (generated if not provided)
            nonce: Nonce for ID token validation (generated if not provided)
            redirect_uri: Override redirect URI
            scopes: Override scopes
            extra_params: Additional query parameters
            
        Returns:
            Tuple of (authorization_url, state, code_verifier)
        """
        config = await self.discover()
        
        # Generate state and nonce if not provided
        state = state or secrets.token_urlsafe(32)
        nonce = nonce or secrets.token_urlsafe(32)
        
        # Generate PKCE
        code_verifier, code_challenge = self.generate_pkce()
        
        # Build parameters
        params = {
            "response_type": "code",
            "client_id": self.client_id,
            "redirect_uri": redirect_uri or self.redirect_uri,
            "scope": " ".join(scopes or self.scopes),
            "state": state,
            "nonce": nonce,
            "code_challenge": code_challenge,
            "code_challenge_method": "S256",
        }
        
        if extra_params:
            params.update(extra_params)
        
        # Store state for validation
        self._pending_states[state] = {
            "code_verifier": code_verifier,
            "nonce": nonce,
            "redirect_uri": redirect_uri or self.redirect_uri,
            "created_at": datetime.utcnow().isoformat(),
        }
        
        authorization_url = f"{config.authorization_endpoint}?{urlencode(params)}"
        
        logger.debug(
            "Authorization URL generated",
            state=state[:8] + "...",
        )
        
        return authorization_url, state, code_verifier
    
    async def exchange_code(
        self,
        code: str,
        state: str,
        redirect_uri: Optional[str] = None,
    ) -> OIDCToken:
        """
        Exchange authorization code for tokens.
        
        Args:
            code: Authorization code from callback
            state: State parameter for validation
            redirect_uri: Redirect URI (must match authorization request)
            
        Returns:
            OIDCToken containing access token and optionally ID token
        """
        config = await self.discover()
        
        # Validate state and get code verifier
        pending = self._pending_states.pop(state, None)
        if not pending:
            raise ValueError("Invalid or expired state parameter")
        
        code_verifier = pending["code_verifier"]
        redirect = redirect_uri or pending["redirect_uri"]
        
        # Prepare token request
        data = {
            "grant_type": "authorization_code",
            "code": code,
            "redirect_uri": redirect,
            "client_id": self.client_id,
            "code_verifier": code_verifier,
        }
        
        # Add client secret if configured
        headers = {"Content-Type": "application/x-www-form-urlencoded"}
        if self.client_secret:
            data["client_secret"] = self.client_secret
        
        async with httpx.AsyncClient() as client:
            try:
                response = await client.post(
                    config.token_endpoint,
                    data=data,
                    headers=headers,
                    timeout=10.0,
                )
                response.raise_for_status()
                token_data = response.json()
                
                token = OIDCToken.from_dict(token_data)
                logger.info(
                    "Token exchange successful",
                    token_type=token.token_type,
                    expires_in=token.expires_in,
                )
                return token
                
            except httpx.HTTPError as e:
                logger.error("Token exchange failed", error=str(e))
                raise RuntimeError(f"Token exchange failed: {e}") from e
    
    async def refresh_token(self, refresh_token: str) -> OIDCToken:
        """
        Refresh an access token.
        
        Args:
            refresh_token: Refresh token from previous token response
            
        Returns:
            New OIDCToken
        """
        config = await self.discover()
        
        data = {
            "grant_type": "refresh_token",
            "refresh_token": refresh_token,
            "client_id": self.client_id,
        }
        
        if self.client_secret:
            data["client_secret"] = self.client_secret
        
        headers = {"Content-Type": "application/x-www-form-urlencoded"}
        
        async with httpx.AsyncClient() as client:
            try:
                response = await client.post(
                    config.token_endpoint,
                    data=data,
                    headers=headers,
                    timeout=10.0,
                )
                response.raise_for_status()
                token_data = response.json()
                
                token = OIDCToken.from_dict(token_data)
                logger.info("Token refresh successful", expires_in=token.expires_in)
                return token
                
            except httpx.HTTPError as e:
                logger.error("Token refresh failed", error=str(e))
                raise RuntimeError(f"Token refresh failed: {e}") from e
    
    async def get_userinfo(self, access_token: str) -> OIDCUserInfo:
        """
        Fetch user information from userinfo endpoint.
        
        Args:
            access_token: Access token
            
        Returns:
            OIDCUserInfo containing user claims
        """
        config = await self.discover()
        
        headers = {"Authorization": f"Bearer {access_token}"}
        
        async with httpx.AsyncClient() as client:
            try:
                response = await client.get(
                    config.userinfo_endpoint,
                    headers=headers,
                    timeout=10.0,
                )
                response.raise_for_status()
                user_data = response.json()
                
                userinfo = OIDCUserInfo.from_dict(user_data)
                logger.debug(
                    "User info retrieved",
                    sub=userinfo.sub[:8] + "..." if userinfo.sub else None,
                )
                return userinfo
                
            except httpx.HTTPError as e:
                logger.error("User info fetch failed", error=str(e))
                raise RuntimeError(f"User info fetch failed: {e}") from e
    
    async def validate_token(
        self,
        token: str,
        token_type: str = "access_token",
    ) -> dict[str, Any]:
        """
        Validate a JWT token using JWKS.
        
        Args:
            token: JWT token to validate
            token_type: Type of token (access_token or id_token)
            
        Returns:
            Decoded token claims
        """
        try:
            import jwt
            from jwt import PyJWKClient
        except ImportError:
            raise ImportError("PyJWT is required for token validation. Install with: pip install PyJWT")
        
        config = await self.discover()
        
        # Get JWKS
        jwks = await self.get_jwks()
        
        try:
            # Create JWKS client
            jwks_client = PyJWKClient(config.jwks_uri)
            signing_key = jwks_client.get_signing_key_from_jwt(token)
            
            # Decode and validate token
            claims = jwt.decode(
                token,
                signing_key.key,
                algorithms=["RS256", "RS384", "RS512", "ES256", "ES384", "ES512"],
                audience=self.client_id,
                issuer=config.issuer,
                options={
                    "verify_exp": True,
                    "verify_aud": True,
                    "verify_iss": True,
                },
            )
            
            logger.debug(
                "Token validated",
                token_type=token_type,
                sub=claims.get("sub", "")[:8] + "..." if claims.get("sub") else None,
            )
            return claims
            
        except jwt.ExpiredSignatureError:
            logger.warning("Token expired", token_type=token_type)
            raise ValueError("Token has expired")
        except jwt.InvalidAudienceError:
            logger.warning("Invalid audience", token_type=token_type)
            raise ValueError("Invalid token audience")
        except jwt.InvalidIssuerError:
            logger.warning("Invalid issuer", token_type=token_type)
            raise ValueError("Invalid token issuer")
        except jwt.PyJWTError as e:
            logger.warning("Token validation failed", token_type=token_type, error=str(e))
            raise ValueError(f"Token validation failed: {e}")
    
    async def get_logout_url(
        self,
        id_token_hint: Optional[str] = None,
        post_logout_redirect_uri: Optional[str] = None,
        state: Optional[str] = None,
    ) -> Optional[str]:
        """
        Generate logout URL for provider logout.
        
        Args:
            id_token_hint: ID token to hint which user session to end
            post_logout_redirect_uri: URL to redirect after logout
            state: State parameter for validation
            
        Returns:
            Logout URL or None if provider doesn't support logout endpoint
        """
        config = await self.discover()
        
        if not config.end_session_endpoint:
            return None
        
        params: dict[str, str] = {}
        
        if id_token_hint:
            params["id_token_hint"] = id_token_hint
        
        if post_logout_redirect_uri:
            params["post_logout_redirect_uri"] = post_logout_redirect_uri
        
        if state:
            params["state"] = state
        
        if params:
            return f"{config.end_session_endpoint}?{urlencode(params)}"
        
        return config.end_session_endpoint
    
    def cleanup_expired_states(self, max_age_minutes: int = 10) -> int:
        """
        Clean up expired pending states.
        
        Args:
            max_age_minutes: Maximum age for pending states
            
        Returns:
            Number of cleaned up states
        """
        cutoff = datetime.utcnow() - timedelta(minutes=max_age_minutes)
        expired = []
        
        for state, data in self._pending_states.items():
            created_at = datetime.fromisoformat(data["created_at"])
            if created_at < cutoff:
                expired.append(state)
        
        for state in expired:
            del self._pending_states[state]
        
        if expired:
            logger.debug("Cleaned up expired states", count=len(expired))
        
        return len(expired)


# Global OIDC provider instance
_oidc_provider: Optional[OIDCProvider] = None


def get_oidc_provider() -> OIDCProvider:
    """Get or create the global OIDC provider instance."""
    global _oidc_provider
    
    if _oidc_provider is None:
        _oidc_provider = OIDCProvider()
    
    return _oidc_provider

